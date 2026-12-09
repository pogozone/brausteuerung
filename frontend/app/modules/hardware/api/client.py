"""Kleiner HTTP-Client für das Hardware-Backend."""
import requests
from flask import current_app
from frontend.app.monitoring_session import monitoring_headers


def call(method, path, payload=None):
    """Leitet eine Anfrage weiter und gibt JSON samt HTTP-Status zurück."""
    try:
        response = requests.request(method, current_app.config["BACKEND_API_URL"] + "/hardware" + path,
                                    json=payload, headers=monitoring_headers(),
                                    timeout=240 if path == "/generate-component-image" else 60)
    except requests.RequestException as exc:
        return {"error": f"Hardware-Backend nicht erreichbar: {exc}"}, 502
    try:
        return response.json(), response.status_code
    except ValueError:
        current_app.logger.error("Hardware-Backend lieferte HTTP %s ohne JSON für %s %s: %s",
                                 response.status_code, method, path, response.text[:300])
        return {"error": f"Hardware-Backend meldet HTTP {response.status_code} ohne JSON-Antwort. "
                         "Bitte den Fehler im Backend-Terminal prüfen.",
                "backend_status": response.status_code}, 502
