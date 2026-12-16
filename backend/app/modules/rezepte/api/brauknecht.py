import os
from uuid import UUID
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
from .role_system import selected_role
from backend.database import db
from ..application.rag import search
from ..application.tool_dispatcher import ToolDispatcher
from backend.app.core.tracing import Trace, span
from ..application.context_usage import estimate_context


brauknecht_api = Blueprint("brauknecht_api", __name__)


@brauknecht_api.post("/brauknecht/recipes")
def recipe_candidates():
    """Returns candidates without putting their contents into the model request."""
    data = request.get_json(silent=True) or {}
    messages = data.get("messages")
    if not isinstance(messages, list) or not messages or any(
        not isinstance(item, dict) or item.get("role") not in ("user", "assistant")
        or not isinstance(item.get("content"), str) for item in messages
    ):
        return {"error": "Ungültiger Chatverlauf."}, 400
    try:
        hits = search("\n".join(
            f"{item['role']}: {item['content']}" for item in messages[-8:]
        )[-8000:])
    except requests.RequestException:
        return {"error": "Rezeptsuche nicht erreichbar."}, 503
    return {"matches": [{key: value for key, value in hit.items() if key != "text"}
                        for hit in hits]}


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

    operation = data.get("operation", "chat")
    if operation not in ("chat", "summary"):
        return {"error": "Ungültige Aufrufart."}, 400
    workflow_id = data.get("workflow_id")
    if workflow_id is not None:
        try:
            workflow_id = str(UUID(workflow_id))
        except (ValueError, TypeError, AttributeError):
            return {"error": "Ungültige Vorgangskennung."}, 400
    rag_enabled = data.get("rag_enabled", False)
    if type(rag_enabled) is not bool:
        return {"error": "rag_enabled muss true oder false sein."}, 400
    role_enabled = data.get("role_enabled", True)
    if type(role_enabled) is not bool:
        return {"error": "role_enabled muss true oder false sein."}, 400
    selected_versions = data.get("selected_recipe_versions", [])
    if (not isinstance(selected_versions, list) or
            any(type(value) is not int or value < 1 for value in selected_versions) or
            len(set(selected_versions)) != len(selected_versions)):
        return {"error": "Ungültige Rezeptauswahl."}, 400
    if not rag_enabled and selected_versions:
        return {"error": "Bei ausgeschaltetem RAG dürfen keine Rezepte gewählt sein."}, 400
    if selected_tools is None:
        selected_tools = list(ToolDispatcher.CHAT_TOOLS) if tools_enabled else []
    if any(name not in ToolDispatcher.CHAT_TOOLS for name in selected_tools):
        return {"error": "Dieses Tool gehört nicht zum Rezept-Chat."}, 400
    if not rag_enabled and any(name in ToolDispatcher.CHAT_TOOLS for name in selected_tools):
        selected_tools = []
    trace = Trace(f"recipe_{operation}", {
        "operation": operation,
        "workflow_id": workflow_id,
        "message_count": len(validated_messages),
        "input_chars": sum(len(message["content"]) for message in validated_messages),
    })
    hits = []
    try:
        with trace.activate():
            search_context = "\n".join(
                f"{message['role']}: {message['content']}"
                for message in validated_messages[-8:]
            )[-8000:]
            if rag_enabled:
                hits = search(search_context)
            with span("rag.context.build", {"selected": len(selected_versions)}):
                available = {hit["version_id"]: hit for hit in hits}
                if any(version_id not in available for version_id in selected_versions):
                    raise ValueError("Die Rezeptauswahl ist veraltet. Treffer bitte aktualisieren.")
                allowed = {version_id: available[version_id] for version_id in selected_versions}
                recipe_context = "\n\n".join(
                    f"[Rezept {hit['name']}, Version {hit['version']}, ID {hit['version_id']}]\n{hit['text']}"
                    for hit in allowed.values()
                )
            transmitted_messages = [
                *([selected_role(data.get("role_id"))]
                  if operation == "summary" and role_enabled else []),
                *configured_messages(operation, data.get("role_id"), recipe_context,
                                     role_enabled=role_enabled and operation != "summary"),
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
                    allowed_recipes=allowed if rag_enabled else None,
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
                        "selected_versions": selected_versions,
                    }, event="rag")
                    yield sse({"workflow_id": workflow_id, "payload": controller.client.last_payload,
                               "context": estimate_context(controller.client.last_payload)}, event="request")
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
