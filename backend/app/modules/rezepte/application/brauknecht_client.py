import os

import requests
from backend.app.core.ai_http import post_ai
from .sampling import settings


class BrauknechtClient:
    PROVIDERS = {
        "openrouter": (
            "https://openrouter.ai/api/v1/chat/completions",
            "OPEN_ROUTER_API_KEY",
        ),
        "openai": (
            "https://api.openai.com/v1/chat/completions",
            "OPENAI_API_KEY",
        ),
    }

    def open_stream(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        operation: str = "chat",
    ) -> requests.Response:
        provider = os.getenv("AI_PROVIDER", "openrouter").strip().lower()
        model = os.getenv("AI_MODEL", "").strip()

        if provider not in self.PROVIDERS:
            raise ValueError("Unbekannter AI_PROVIDER.")

        url, key_variable = self.PROVIDERS[provider]
        api_key = os.getenv(key_variable, "").strip()

        if not api_key:
            raise ValueError(f"{key_variable} ist nicht konfiguriert.")

        if not model:
            raise ValueError("AI_MODEL ist nicht konfiguriert.")

        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
        }

        profile = settings()["chat" if operation == "chat" else "conversion"]
        payload.update({key: float(value) for key, value in profile.items()})

        # Auch kompatible Gateways können eine ausdrückliche Anforderung benötigen.
        payload["stream_options"] = {"include_usage": True}
        if provider == "openrouter":
            payload["usage"] = {"include": True}

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        self.last_payload = payload.copy()
        response = post_ai(
            url, provider=provider, module="rezepte", operation=operation,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            json=payload,
            stream=True,
            timeout=(10, 120),
        )

        try:
            response.raise_for_status()
        except requests.HTTPError:
            try:
                response.content
            finally:
                response.close()
            raise

        return response