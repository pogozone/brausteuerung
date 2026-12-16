"""Gemeinsamer HTTP-Zugang für KI-Anfragen mit Verbrauchserfassung."""
import json
import logging
import os
import requests
from backend.app.modules.auswertungen.recording import UsageRecorder
from .ai_config import endpoint
from .ai_logging import AIEvent
from .tracing import Trace, current_span, current_span_id, current_trace, span

logger = logging.getLogger("backend.ai")


class TrackedResponse:
    """Reicht die Anbieterantwort durch und liest Usage ohne Textänderungen mit."""

    def __init__(self, response, recorder, event, trace=None, parent_span_id=None,
                 attempt_span=None):
        """Verbindet HTTP-Antwort und Verbrauchsdatensatz."""
        self.response, self.recorder, self.event = response, recorder, event
        self.trace, self.parent_span_id = trace, parent_span_id
        self.attempt_span = attempt_span
        self.owned_trace = None
        self.stream_span = None
        self.stream_finished = False

    def _begin_stream_span(self):
        if self.trace and self.stream_span is None:
            self.stream_span = self.trace.span(
                "ai.stream.process", parent_span_id=self.parent_span_id
            )
            self.stream_span.__enter__()

    def _finish_stream_span(self, status, error_type=None):
        if self.stream_finished:
            return
        self.stream_finished = True
        if self.stream_span:
            self.stream_span.finish(status, error_type)
            self.stream_span.close_context()
        if self.attempt_span:
            self.attempt_span.revise(status, error_type)
        if self.owned_trace:
            self.owned_trace.finish(status, error_type)

    def __getattr__(self, name):
        """Erhält die bisher genutzten requests.Response-Eigenschaften."""
        return getattr(self.response, name)

    def iter_lines(self, *args, **kwargs):
        """Beobachtet SSE-Usage und schließt auch bei unterbrochenem Lesen ab."""
        status = "aborted"
        stream_error_type = None
        self._begin_stream_span()
        try:
            for line in self.response.iter_lines(*args, **kwargs):
                raw = line.decode("utf-8") if isinstance(line, bytes) else line
                if raw.startswith("data:"):
                    payload = raw[5:].strip()
                    if payload == "[DONE]":
                        status = "success" if status != "failed" else "failed"
                        # Vor yield speichern: der Aufrufer kann danach sofort abbrechen.
                        if self.recorder:
                            self.recorder.finish(status)
                        self.event.finish(status, status_code=self.response.status_code,
                                          error_type="ProviderError" if status == "failed" else None)
                        self._finish_stream_span(status, "ProviderError" if status == "failed" else None)
                    elif payload:
                        try:
                            chunk = json.loads(payload)
                            if self.recorder:
                                self.recorder.observe(chunk)
                            if isinstance(chunk, dict) and chunk.get("error"):
                                status = "failed"
                        except ValueError:
                            status = "failed"
                yield line
        except requests.RequestException as error:
            status = "failed"
            stream_error_type = type(error).__name__
            self.event.finish("failed", status_code=self.response.status_code,
                              error_type=type(error).__name__)
            raise
        except Exception as error:
            status = "failed"
            stream_error_type = type(error).__name__
            self.event.finish("failed", status_code=self.response.status_code,
                              error_type=stream_error_type)
            raise
        finally:
            try:
                if self.recorder:
                    self.recorder.finish(status)
            finally:
                self.event.finish(status, status_code=self.response.status_code,
                                  error_type="ProviderError" if status == "failed" else None)
                self._finish_stream_span(
                    status, stream_error_type or (
                        "ProviderError" if status == "failed" else None
                    ),
                )
                self.response.close()

    def close(self):
        """Schließt idempotent, auch wenn der Stream nie gelesen wurde."""
        if self.stream_finished:
            self.response.close()
            return
        self._begin_stream_span()
        try:
            if self.recorder:
                self.recorder.finish("aborted")
        finally:
            self.event.finish("aborted", status_code=self.response.status_code)
            self._finish_stream_span("aborted")
            self.response.close()


def post_ai(url, *, provider, module, operation, event=None, **kwargs):
    """Erfasst Streaming- und normale JSON-Anfragen aller Module."""
    payload = kwargs.get("json", {})
    event = event or AIEvent(kind='unknown', module=module, operation=operation,
                             provider=provider, model=payload.get('model'))
    try:
        recorder = None
        try:
            recorder = UsageRecorder(module, operation, provider, payload.get("model", "unknown"))
            event.bind(recorder.id)
        except Exception:
            logger.exception("KI-Verbrauch konnte nicht initialisiert werden; Anfrage wird fortgesetzt.")
        response = requests.post(url, **kwargs)
        response.raise_for_status()
        if kwargs.get("stream"):
            attempt_span = current_span()
            if attempt_span:
                attempt_span.defer_finish()
            return TrackedResponse(
                response, recorder, event, current_trace(), current_span_id(),
                attempt_span,
            )
        try:
            data = response.json()
            if recorder:
                recorder.observe(data)
            state = "failed" if isinstance(data, dict) and data.get("error") else "success"
            if recorder:
                recorder.finish(state)
            event.finish(state, status_code=response.status_code,
                         error_type="ProviderError" if state == "failed" else None)
            response._ai_status = state
        finally:
            response.close()
        return response
    except Exception as error:
        if locals().get("recorder") is not None:
            try:
                recorder.finish("failed")
            except Exception:
                pass
        event.finish("failed", status_code=response.status_code if "response" in locals() else None,
                     error_type=type(error).__name__)
        if "response" in locals():
            # Fehlerinhalt bleibt für die bisherige API-Fehlermeldung erhalten.
            try:
                _ = response.content  # Fehlertext vor dem Schließen puffern.
            finally:
                response.close()
        raise


def _request_ai(kind, *, module='system', operation=None, provider=None, payload=None,
                params=None, stream=False, timeout=45, prompt_version=None,
                max_attempts=2):
    """Sendet jeden Provideraufruf über den gemeinsamen Logging-Einstieg."""
    operation = operation or kind
    if type(max_attempts) is not int or not 1 <= max_attempts <= 5:
        raise ValueError("max_attempts muss zwischen 1 und 5 liegen.")
    try:
        target = endpoint(kind, provider)
    except Exception as error:
        event = AIEvent(kind=kind, module=module, operation=operation, provider=provider,
                        prompt_version=prompt_version)
        event.finish('failed', error_type=type(error).__name__)
        raise

    with span("ai.request.build", {
        "kind": kind, "operation": operation, "model": target.model,
        "prompt_version": prompt_version or os.getenv("AI_PROMPT_VERSION") or "unversioned",
        **{key: (payload or {}).get(key) for key in (
            "temperature", "top_p", "max_tokens", "frequency_penalty",
            "presence_penalty", "seed",
        )},
    }):
        body = dict(payload or {})
        body['model'] = target.model
        if kind == 'chat' and stream and target.provider == 'openrouter':
            body['usage'] = {'include': True}
        if kind == 'chat' and stream:
            body['stream_options'] = {'include_usage': True}
        headers = {'Authorization': f'Bearer {target.api_key}'}
        if kind == 'chat' and stream:
            headers['Accept'] = 'text/event-stream'

    for attempt in range(1, max_attempts + 1):
        try:
            with span("ai.model_attempt", {
                "attempt": attempt, "kind": kind, "model": target.model,
            }):
                event = AIEvent(kind=kind, module=module, operation=operation,
                                provider=target.provider, model=target.model,
                                prompt_version=prompt_version, attempts=attempt)
                if kind == 'generation':
                    recorder = None
                    try:
                        recorder = UsageRecorder(
                            module, operation, target.provider, target.model or 'generation'
                        )
                        event.bind(recorder.id)
                    except Exception:
                        logger.exception(
                            "KI-Verbrauch konnte nicht initialisiert werden; Anfrage wird fortgesetzt."
                        )
                    try:
                        response = requests.get(
                            target.url, params=params, headers=headers, timeout=timeout
                        )
                        response.raise_for_status()
                        if recorder:
                            recorder.finish('success')
                        event.finish('success', status_code=response.status_code)
                        response._ai_status = "success"
                        return response
                    except Exception as error:
                        if recorder:
                            recorder.finish('failed')
                        event.finish(
                            'failed',
                            status_code=response.status_code if 'response' in locals() else None,
                            error_type=type(error).__name__,
                        )
                        raise
                return post_ai(
                    target.url, provider=target.provider, module=module,
                    operation=operation, event=event, headers=headers, json=body,
                    stream=stream, timeout=timeout,
                )
        except requests.RequestException as error:
            retryable = (
                isinstance(error, (requests.ConnectionError, requests.Timeout))
                or isinstance(error, requests.HTTPError)
                and error.response is not None
                and error.response.status_code >= 500
            )
            if not retryable or attempt == max_attempts:
                raise


def request_ai(kind, *, module='system', operation=None, provider=None, payload=None,
               params=None, stream=False, timeout=45, prompt_version=None,
               max_attempts=2):
    """Uses the active action trace or creates a root for standalone AI calls."""
    operation = operation or kind
    active = current_trace()
    if active:
        return _request_ai(
            kind, module=module, operation=operation, provider=provider,
            payload=payload, params=params, stream=stream, timeout=timeout,
            prompt_version=prompt_version, max_attempts=max_attempts,
        )

    trace = Trace(f"{module}_{operation}", {
        "kind": kind, "operation": operation,
    })
    try:
        with trace.activate():
            result = _request_ai(
                kind, module=module, operation=operation, provider=provider,
                payload=payload, params=params, stream=stream, timeout=timeout,
                prompt_version=prompt_version, max_attempts=max_attempts,
            )
    except Exception as error:
        trace.finish("failed", type(error).__name__)
        raise

    if isinstance(result, TrackedResponse):
        result.owned_trace = trace
    else:
        trace.finish(getattr(result, "_ai_status", "success"))
    return result
