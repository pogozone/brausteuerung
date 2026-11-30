import requests
from flask import current_app, render_template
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
    def get(self, chat_id):
        data, error, status = load_chat_data(f"/{chat_id}")

        return render_template(
            "rezepte/chat_detail.html",
            chat=data,
            error=error,
        ), status