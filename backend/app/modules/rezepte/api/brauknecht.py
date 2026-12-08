import requests
from flask import (
    Blueprint,
    Response,
    current_app,
    request,
    stream_with_context,
)

from ..application.brauknecht_controller import (
    BrauknechtController,
    sse,
)
from .system_messages import SystemMessage, configured_messages
from backend.database import db
from ..application.rag import hardware_inventory_context, search, search_hardware


brauknecht_api = Blueprint("brauknecht_api", __name__)


@brauknecht_api.post("/brauknecht", strict_slashes=False)
def brauknecht():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Ein JSON-Objekt wird erwartet."}, 400

    tools_enabled = data.get("tools_enabled", False)

    if not isinstance(tools_enabled, bool):
        return {"error": "tools_enabled muss true oder false sein."}, 400

    messages = data.get("messages")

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

    operation = data.get("operation", "chat")
    if operation not in ("chat", "summary"):
        return {"error": "Ungültige Aufrufart."}, 400
    rag_enabled = data.get("rag_enabled", True)
    if type(rag_enabled) is not bool:
        return {"error": "rag_enabled muss true oder false sein."}, 400
    hits, hardware_hits = [], []
    sources = set()
    try:
        search_context = "\n".join(
            f"{message['role']}: {message['content']}"
            for message in validated_messages[-8:]
        )[-8000:]
        if operation == "chat" and rag_enabled:
            sources = set(db.session.scalars(db.select(SystemMessage.source).where(
                SystemMessage.step == "chat", SystemMessage.enabled.is_(True),
                SystemMessage.source.in_(("retrieved_recipes", "retrieved_hardware")),
            )).all())
            if "retrieved_recipes" in sources:
                hits = search(search_context)
            if "retrieved_hardware" in sources:
                hardware_hits = search_hardware(search_context)
        recipe_context = "\n\n".join(
            f"[Rezept {hit['recipe_id']}, Version {hit['version']}]\n{hit['text']}"
            for hit in hits
        )
        hardware_context = "\n\n".join(
            f"[Brauanlage {hit['name']}]\n{hit['text']}"
            for hit in hardware_hits
        )
        if operation == "chat" and rag_enabled:
            inventory_context = hardware_inventory_context()
            hardware_context = "\n\n".join(
                part for part in (inventory_context, hardware_context) if part
            )
        transmitted_messages = [
            *configured_messages(operation, data.get("role_id"), recipe_context, hardware_context),
            *validated_messages,
        ]
    except ValueError as exc:
        return {"error": str(exc)}, 400
    except (requests.RequestException, KeyError) as exc:
        return {"error": f"Kontextsuche nicht erreichbar: {exc}. Im Chat kann RAG vorübergehend deaktiviert werden."}, 503

    controller = BrauknechtController(
        transmitted_messages,
        tools_enabled=tools_enabled,
        operation=operation,
    )

    try:
        upstream = controller.open_stream()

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
            "Brauknecht: HTTP %s: %s", status, message
        )

        return {
            "error": message,
            "provider_status": status,
        }, 502

    except requests.RequestException as exc:
        return {
            "error": "Verbindung zum KI-Anbieter fehlgeschlagen.",
            "reason": type(exc).__name__,
        }, 502

    def generate():
        yield sse({
            "matches": [{k: v for k, v in hit.items() if k != "text"} for hit in hits],
            "hardware_matches": [{k: v for k, v in hit.items() if k != "text"} for hit in hardware_hits],
        }, event="rag")
        yield sse(controller.client.last_payload, event="request")

        yield from controller.generate(upstream)

    response = Response(
        stream_with_context(generate()),
        content_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

    response.call_on_close(upstream.close)
    return response