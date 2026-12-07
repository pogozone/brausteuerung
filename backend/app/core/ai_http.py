"""Gemeinsamer HTTP-Zugang für KI-Anfragen mit Verbrauchserfassung."""
import json
import requests
from backend.app.modules.auswertungen.recording import UsageRecorder
from .ai_config import endpoint
from .ai_logging import AIEvent


class TrackedResponse:
    """Reicht die Anbieterantwort durch und liest Usage ohne Textänderungen mit."""

    def __init__(self, response, recorder, event):
        """Verbindet HTTP-Antwort und Verbrauchsdatensatz."""
        self.response, self.recorder, self.event = response, recorder, event

    def __getattr__(self, name):
        """Erhält die bisher genutzten requests.Response-Eigenschaften."""
        return getattr(self.response, name)

    def iter_lines(self, *args, **kwargs):
        """Beobachtet SSE-Usage und schließt auch bei unterbrochenem Lesen ab."""
        status = "aborted"
        try:
            for line in self.response.iter_lines(*args, **kwargs):
                raw = line.decode("utf-8") if isinstance(line, bytes) else line
                if raw.startswith("data:"):
                    payload = raw[5:].strip()
                    if payload == "[DONE]":
                        # Vor yield speichern: der Aufrufer kann danach sofort abbrechen.
                        self.recorder.finish("success" if status != "failed" else "failed")
                        self.event.finish("success" if status != "failed" else "failed", status_code=self.response.status_code,
                                          error_type="ProviderError" if status == "failed" else None)
                    elif payload:
                        try:
                            chunk = json.loads(payload)
                            self.recorder.observe(chunk)
                            if isinstance(chunk, dict) and chunk.get("error"):
                                status = "failed"
                        except ValueError:
                            status = "failed"
                yield line
        except requests.RequestException as error:
            status = "failed"
            self.event.finish("failed", status_code=self.response.status_code,
                              error_type=type(error).__name__)
            raise
        finally:
            try:
                self.recorder.finish(status)
            finally:
                self.event.finish(status, status_code=self.response.status_code,
                                  error_type="ProviderError" if status == "failed" else None)
                self.response.close()

    def close(self):
        """Schließt idempotent, auch wenn der Stream nie gelesen wurde."""
        try:
            self.recorder.finish("aborted")
        finally:
            self.event.finish("aborted", status_code=self.response.status_code)
            self.response.close()


def post_ai(url, *, provider, module, operation, event=None, **kwargs):
    """Erfasst Streaming- und normale JSON-Anfragen aller Module."""
    payload = kwargs.get("json", {})
    event = event or AIEvent(kind='unknown', module=module, operation=operation,
                             provider=provider, model=payload.get('model'))
    try:
        recorder = UsageRecorder(module, operation, provider, payload.get("model", "unknown"))
        event.bind(recorder.id)
        response = requests.post(url, **kwargs)
        response.raise_for_status()
        if kwargs.get("stream"):
            return TrackedResponse(response, recorder, event)
        try:
            data = response.json()
            recorder.observe(data)
            state = "failed" if isinstance(data, dict) and data.get("error") else "success"
            recorder.finish(state)
            event.finish(state, status_code=response.status_code,
                         error_type="ProviderError" if state == "failed" else None)
        finally:
            response.close()
        return response
    except Exception as error:
        if "recorder" in locals():
            try:
                recorder.finish("failed")
            except Exception:
                pass
        event.finish("failed", status_code=response.status_code if "response" in locals() else None,
                     error_type=type(error).__name__)
        if "response" in locals():
            # Fehlerinhalt bleibt für die bisherige API-Fehlermeldung erhalten.
            try:
                response.content
            finally:
                response.close()
        raise


def request_ai(kind, *, module='system', operation=None, provider=None, payload=None, params=None, stream=False, timeout=45, prompt_version=None):
    """Sendet jeden Provideraufruf über den gemeinsamen Logging-Einstieg."""
    operation = operation or kind
    try:
        target = endpoint(kind, provider)
    except Exception as error:
        event = AIEvent(kind=kind, module=module, operation=operation, provider=provider, prompt_version=prompt_version)
        event.finish('failed', error_type=type(error).__name__)
        raise
    event = AIEvent(kind=kind, module=module, operation=operation,
                    provider=target.provider, model=target.model, prompt_version=prompt_version)
    headers = {'Authorization': f'Bearer {target.api_key}'}
    if kind == 'generation':
        try:
            recorder = UsageRecorder(module, operation, target.provider, target.model or 'generation')
            event.bind(recorder.id)
            response = requests.get(target.url, params=params, headers=headers, timeout=timeout)
            response.raise_for_status()
            recorder.finish('success')
            event.finish('success', status_code=response.status_code)
            return response
        except Exception as error:
            if 'recorder' in locals():
                recorder.finish('failed')
            event.finish('failed', status_code=response.status_code if 'response' in locals() else None,
                         error_type=type(error).__name__)
            raise
    body = dict(payload or {})
    body['model'] = target.model
    if kind == 'chat' and stream and target.provider == 'openrouter':
        body['usage'] = {'include': True}
    if kind == 'chat' and stream:
        body['stream_options'] = {'include_usage': True}
        headers['Accept'] = 'text/event-stream'
    return post_ai(target.url, provider=target.provider, module=module, operation=operation,
                   event=event, headers=headers, json=body, stream=stream, timeout=timeout)
