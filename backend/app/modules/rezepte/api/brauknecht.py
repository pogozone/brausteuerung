import os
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
from ..application.tool_dispatcher import ToolDispatcher
from ..application.hardware_recommendation import is_hardware_recommendation
from backend.app.core.tracing import Trace, span


brauknecht_api = Blueprint("brauknecht_api", __name__)


@brauknecht_api.post("/brauknecht", strict_slashes=False)
def brauknecht():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Ein JSON-Objekt wird erwartet."}, 400

    tools_enabled = data.get("tools_enabled", False)

    if not isinstance(tools_enabled, bool):
        return {"error": "tools_enabled muss true oder false sein."}, 400
    selected_tools = data.get("selected_tools")
    if selected_tools is not None and (
        not isinstance(selected_tools, list)
        or any(not isinstance(name, str) or name not in ToolDispatcher.REGISTRY for name in selected_tools)
        or len(selected_tools) != len(set(selected_tools))
    ):
        return {"error": "selected_tools enthält ungültige oder doppelte Tools."}, 400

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

    last_user_text = validated_messages[-1]["content"].casefold()
    water_recommendation = (tools_enabled and
        (selected_tools is None or "find_suitable_brewing_systems" in selected_tools) and
        (is_hardware_recommendation(validated_messages) or
         ("hauptguss" in last_user_text and "nachguss" in last_user_text)))

    operation = data.get("operation", "chat")
    if operation not in ("chat", "summary"):
        return {"error": "Ungültige Aufrufart."}, 400
    rag_enabled = data.get("rag_enabled", True)
    if type(rag_enabled) is not bool:
        return {"error": "rag_enabled muss true oder false sein."}, 400
    trace = Trace(f"recipe_{operation}", {
        "operation": operation,
        "message_count": len(validated_messages),
        "input_chars": sum(len(message["content"]) for message in validated_messages),
    })
    hits, hardware_hits = [], []
    sources = set()
    try:
        with trace.activate():
            with span("chat.input", {
                "message_count": len(validated_messages),
                "input_chars": sum(len(message["content"]) for message in validated_messages),
            }):
                search_context = "\n".join(
                    f"{message['role']}: {message['content']}"
                    for message in validated_messages[-8:]
                )[-8000:]
            if operation == "chat" and rag_enabled:
                with span("rag.sources.load_sql"):
                    sources = set(db.session.scalars(db.select(SystemMessage.source).where(
                        SystemMessage.step == "chat", SystemMessage.enabled.is_(True),
                        SystemMessage.source.in_(("retrieved_recipes", "retrieved_hardware")),
                    )).all())
                if "retrieved_recipes" in sources:
                    hits = search(search_context)
                if "retrieved_hardware" in sources and not water_recommendation:
                    hardware_hits = search_hardware(search_context)
            with span("rag.context.build", {
                "hit_count": len(hits) + len(hardware_hits),
                "recipe_ids": [hit["recipe_id"] for hit in hits],
            }):
                recipe_context = "\n\n".join(
                    f"[Rezept {hit['recipe_id']}, Version {hit['version']}]\n{hit['text']}"
                    for hit in hits
                )
                hardware_context = "\n\n".join(
                    f"[Brauanlage {hit['name']}]\n{hit['text']}"
                    for hit in hardware_hits
                )
                if operation == "chat" and rag_enabled and not water_recommendation:
                    inventory_context = hardware_inventory_context()
                    hardware_context = "\n\n".join(
                        part for part in (inventory_context, hardware_context) if part
                    )
            with span("chat.prompt.build", {
                "prompt_version": os.getenv("AI_PROMPT_VERSION") or "unversioned",
                "message_count": len(validated_messages),
                "context_chars": len(recipe_context) + len(hardware_context),
            }):
                transmitted_messages = [
                    *configured_messages(operation, data.get("role_id"), recipe_context, hardware_context),
                    *validated_messages,
                ]
    except ValueError as exc:
        trace.finish("failed", type(exc).__name__)
        return {"error": str(exc)}, 400
    except (requests.RequestException, KeyError) as exc:
        trace.finish("failed", type(exc).__name__)
        return {"error": f"Kontextsuche nicht erreichbar: {exc}. Im Chat kann RAG vorübergehend deaktiviert werden."}, 503
    except Exception as exc:
        trace.finish("failed", type(exc).__name__)
        raise

    try:
        with trace.activate():
            with span("chat.controller.create", {"message_count": len(transmitted_messages)}):
                controller = BrauknechtController(
                    transmitted_messages,
                    tools_enabled=tools_enabled,
                    operation=operation,
                    selected_tools=selected_tools,
                )
    except Exception as exc:
        trace.finish("failed", type(exc).__name__)
        raise

    try:
        with trace.activate():
            with span("chat.model_request.open"):
                upstream = controller.open_stream()

    except ValueError as exc:
        trace.finish("failed", type(exc).__name__)
        return {"error": str(exc)}, 503

    except requests.HTTPError as exc:
        trace.finish("failed", type(exc).__name__)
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
        trace.finish("failed", type(exc).__name__)
        return {
            "error": "Verbindung zum KI-Anbieter fehlgeschlagen.",
            "reason": type(exc).__name__,
        }, 502
    except Exception as exc:
        trace.finish("failed", type(exc).__name__)
        raise

    def generate():
        status = "aborted"
        error_type = None
        try:
            with trace.activate():
                with span("chat.response.stream", {"message_count": len(transmitted_messages)}):
                    yield sse({
                        "matches": [{k: v for k, v in hit.items() if k != "text"} for hit in hits],
                        "hardware_matches": [{k: v for k, v in hit.items() if k != "text"} for hit in hardware_hits],
                    }, event="rag")
                    yield sse(controller.client.last_payload, event="request")
                    for chunk in controller.generate(upstream):
                        if b"data: [DONE]" in chunk:
                            status = "success"
                        yield chunk
                    if status != "success":
                        status = "failed"
        except GeneratorExit:
            status = "aborted"
            raise
        except Exception as exc:
            status = "failed"
            error_type = type(exc).__name__
            raise
        finally:
            try:
                upstream.close()
            finally:
                trace.finish(status, error_type)

    response = Response(
        stream_with_context(generate()),
        content_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

    def close_stream():
        try:
            upstream.close()
        finally:
            trace.finish("aborted")

    response.call_on_close(close_stream)
    return response
