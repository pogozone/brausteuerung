import json

import requests
from flask import Blueprint, Response, current_app, request

from ..application.brauknecht_client import BrauknechtClient
from .role_system import active


brauknecht_api = Blueprint("brauknecht_api", __name__)


@brauknecht_api.post("/brauknecht", strict_slashes=False)
def brauknecht():
    data = request.get_json(silent=True)
    messages = data.get("messages") if isinstance(data, dict) else None

    if not isinstance(messages, list) or not messages:
        return {"error": "Mindestens eine Nachricht ist erforderlich."}, 400

    validated_messages = []

    for message in messages:
        if not isinstance(message, dict):
            return {"error": "Ungültige Nachricht."}, 400

        role = message.get("role")
        content = message.get("content")

        if (
            role not in ("user", "assistant")
            or not isinstance(content, str)
            or not content.strip()
        ):
            return {
                "error": (
                    "Nachrichten benötigen die Rolle user oder assistant "
                    "und einen nicht leeren content."
                )
            }, 400

        validated_messages.append({
            "role": role,
            "content": content.strip(),
        })

    if validated_messages[-1]["role"] != "user":
        return {"error": "Die letzte Nachricht muss von user stammen."}, 400

    # Dieselben Nachrichten werden an die KI und als Metadaten
    # an das Frontend übergeben.
    transmitted_messages = [
        active(),
        *validated_messages,
    ]

    try:
        upstream = BrauknechtClient().open_stream(transmitted_messages)

    except ValueError as exc:
        return {"error": str(exc)}, 503

    except requests.HTTPError as exc:
        provider_response = exc.response
        status = (
            provider_response.status_code
            if provider_response is not None
            else 502
        )
        message = f"KI-Anbieter antwortet mit HTTP {status}."

        if provider_response is not None:
            try:
                body = provider_response.json()
                provider_error = (
                    body.get("error") if isinstance(body, dict) else None
                )

                if isinstance(provider_error, dict):
                    detail = provider_error.get("message")
                    if isinstance(detail, str) and detail:
                        message = detail
                elif isinstance(provider_error, str) and provider_error:
                    message = provider_error

            except ValueError:
                pass

        current_app.logger.warning(
            "Brauknecht: HTTP %s: %s",
            status,
            message,
        )

        return {
            "error": message,
            "provider_status": status,
        }, 502

    except requests.RequestException as exc:
        current_app.logger.warning(
            "Brauknecht: Verbindungsfehler (%s)",
            type(exc).__name__,
        )

        return {
            "error": "Verbindung zum KI-Anbieter fehlgeschlagen.",
            "reason": type(exc).__name__,
        }, 502

    def generate():
        try:
            # Eigenes SSE-Ereignis für den tatsächlich gesendeten Request.
            payload = json.dumps(
                {"messages": transmitted_messages},
                ensure_ascii=False,
            )
            yield f"event: request\ndata: {payload}\n\n".encode("utf-8")

            # KI-Stream inklusive Leerzeilen und [DONE] weiterreichen.
            for line in upstream.iter_lines(chunk_size=1):
                yield line + b"\n"

        except requests.RequestException:
            payload = json.dumps(
                {
                    "error": {
                        "message": (
                            "Die Verbindung zum KI-Anbieter "
                            "wurde unterbrochen."
                        )
                    }
                },
                ensure_ascii=False,
            )
            yield f"data: {payload}\n\n".encode("utf-8")

        finally:
            upstream.close()

    response = Response(
        generate(),
        content_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

    response.call_on_close(upstream.close)
    return response