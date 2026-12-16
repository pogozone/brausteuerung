import os
import requests
from backend.app.core.ai_http import request_ai
from backend.app.core.ai_config import endpoint
from backend.app.core.tracing import span
from .sampling import settings


class BrauknechtClient:
    def open_stream(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        operation: str = "chat",
    ) -> requests.Response:
        payload = {
            "messages": messages,
            "stream": True,
        }

        profile = settings()["chat" if operation == "chat" else "conversion"]
        payload.update({key: float(value) for key, value in profile.items()})

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        target = endpoint("chat")
        self.last_payload = {**payload, "model": target.model,
                             "stream_options": {"include_usage": True}}
        if target.provider == "openrouter":
            self.last_payload["usage"] = {"include": True}
        with span("chat.model_request.build", {
            "model": target.model,
            "message_count": len(messages),
            "temperature": payload.get("temperature"),
            "top_p": payload.get("top_p"),
            "prompt_version": os.getenv("AI_PROMPT_VERSION") or "unversioned",
        }):
            response = request_ai("chat", module="rezepte", operation=operation,
                                  payload=payload, stream=True, timeout=(10, 120))

        try:
            response.raise_for_status()
        except requests.HTTPError:
            try:
                _ = response.content  # Fehlertext vor dem Schließen puffern.
            finally:
                response.close()
            raise

        return response