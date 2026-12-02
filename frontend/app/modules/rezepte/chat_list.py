import requests
from flask import current_app, render_template, request
from flask.views import MethodView


def load_chat_data(path):
    url = (
        current_app.config["BACKEND_API_URL"].rstrip("/")
        + "/rezepte/brauknecht/chats"
        + path
    )

    try:
        response = requests.get(url, timeout=(5, 15))

        if response.status_code == 404:
            return None, "Chat nicht gefunden.", 404

        response.raise_for_status()
        return response.json(), None, 200

    except (requests.RequestException, ValueError):
        return None, "Die Chats konnten nicht geladen werden.", 502


class ChatListView(MethodView):
    def get(self):
        data, error, status = load_chat_data("")

        return render_template(
            "rezepte/chats.html",
            chats=data["chats"] if data else [],
            error=error,
        ), status


class ChatDetailView(MethodView):
    """Zeigt einen Chat und leitet Titeländerungen an das Backend weiter."""

    def get(self, chat_id):
        """Lädt die Chat-Detailseite."""
        data, error, status = load_chat_data(f"/{chat_id}")

        return render_template(
            "rezepte/chat_detail.html",
            chat=data,
            error=error,
        ), status

    def delete(self, chat_id):
        """Leitet die bestätigte Löschanfrage an das Backend weiter."""
        url = current_app.config["BACKEND_API_URL"].rstrip("/") + f"/rezepte/brauknecht/chats/{chat_id}"
        try:
            response = requests.delete(url, timeout=(5, 15))
            if response.status_code == 204:
                return "", 204
            return response.json(), response.status_code
        except (requests.RequestException, ValueError):
            return {"error": "Der Chat konnte nicht gelöscht werden."}, 502

    def patch(self, chat_id):
        """Gibt das geprüfte Backend-Ergebnis an den Inline-Editor zurück."""
        url = current_app.config["BACKEND_API_URL"].rstrip("/") + f"/rezepte/brauknecht/chats/{chat_id}"
        try:
            response = requests.patch(url, json=request.get_json(silent=True), timeout=(5, 15))
            return response.json(), response.status_code
        except (requests.RequestException, ValueError):
            return {"error": "Der Chat-Titel konnte nicht gespeichert werden."}, 502
