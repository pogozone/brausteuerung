"""Gemeinsamer HTTP-Zugang für KI-Anfragen mit Verbrauchserfassung."""
import json
import requests
from backend.app.modules.auswertungen.recording import UsageRecorder
from .ai_config import endpoint


class TrackedResponse:
    """Reicht die Anbieterantwort durch und liest Usage ohne Textänderungen mit."""

    def __init__(self, response, recorder):
        """Verbindet HTTP-Antwort und Verbrauchsdatensatz."""
        self.response, self.recorder = response, recorder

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
                    elif payload:
                        try:
                            chunk = json.loads(payload)
                            self.recorder.observe(chunk)
                            if isinstance(chunk, dict) and chunk.get("error"):
                                status = "failed"
                        except ValueError:
                            status = "failed"
                yield line
        except requests.RequestException:
            status = "failed"
            raise
        finally:
            self.recorder.finish(status)
            self.response.close()

    def close(self):
        """Schließt idempotent, auch wenn der Stream nie gelesen wurde."""
        self.recorder.finish("aborted")
        self.response.close()


def post_ai(url, *, provider, module, operation, **kwargs):
    """Erfasst Streaming- und normale JSON-Anfragen aller Module."""
    payload = kwargs.get("json", {})
    recorder = UsageRecorder(module, operation, provider, payload.get("model", "unknown"))
    try:
        response = requests.post(url, **kwargs)
        response.raise_for_status()
        if kwargs.get("stream"):
            return TrackedResponse(response, recorder)
        try:
            data = response.json()
            recorder.observe(data)
            recorder.finish("failed" if isinstance(data, dict) and data.get("error") else "success")
        finally:
            response.close()
        return response
    except Exception:
        recorder.finish("failed")
        if "response" in locals():
            # Fehlerinhalt bleibt für die bisherige API-Fehlermeldung erhalten.
            try:
                response.content
            finally:
                response.close()
        raise


def request_ai(kind, *, module='system', operation=None, provider=None, payload=None, params=None, stream=False, timeout=45):
    """Sendet alle Provideranfragen über einen gemeinsamen HTTP-Einstiegspunkt."""
    target = endpoint(kind, provider)
    headers = {'Authorization': f'Bearer {target.api_key}'}
    if kind == 'generation':
        response = requests.get(target.url, params=params, headers=headers, timeout=timeout)
        response.raise_for_status()
        return response
    body = dict(payload or {})
    body['model'] = target.model
    if kind == 'chat' and stream and target.provider == 'openrouter':
        body['usage'] = {'include': True}
    if kind == 'chat' and stream:
        body['stream_options'] = {'include_usage': True}
        headers['Accept'] = 'text/event-stream'
    return post_ai(target.url, provider=target.provider, module=module, operation=operation or kind,
                   headers=headers, json=body, stream=stream, timeout=timeout)
