import os

import requests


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

    def open_stream(self, messages: list[dict]) -> requests.Response:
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

        response = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            json={
                "model": model,
                "messages": messages,
                "stream": True,
            },
            stream=True,
            timeout=(10, 120),
        )

        try:
            response.raise_for_status()
        except requests.HTTPError:
            try:
                # Fehlerantwort vor dem Schließen vollständig einlesen.
                response.content
            finally:
                response.close()
            raise

        return response