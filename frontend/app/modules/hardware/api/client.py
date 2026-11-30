"""Kleiner HTTP-Client für das Hardware-Backend."""
import requests
from flask import current_app


def call(method, path, payload=None):
    """Leitet eine Anfrage weiter und gibt JSON samt HTTP-Status zurück."""
    try:
        response = requests.request(method, current_app.config["BACKEND_API_URL"] + "/hardware" + path,
                                    json=payload, timeout=240 if path == "/generate-component-image" else 60)
        return response.json(), response.status_code
    except (requests.RequestException, ValueError) as exc:
        return {"error": f"Backend nicht erreichbar: {exc}"}, 502
