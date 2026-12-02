from flask import Blueprint, request
from flask.views import MethodView
from sqlalchemy.exc import SQLAlchemyError

from backend.database import db
from ..infrastructure.persistence.models import ArchivedChat


chat_list_api = Blueprint("chat_list_api", __name__)


class ChatListView(MethodView):
    def get(self):
        rows = db.session.execute(
            db.select(
                ArchivedChat.id,
                ArchivedChat.title,
                ArchivedChat.archived_at,
                ArchivedChat.tools_enabled,
            ).order_by(
                ArchivedChat.archived_at.desc(),
                ArchivedChat.id.desc(),
            )
        ).all()

        return {
            "chats": [
                {
                    "id": row.id,
                    "title": row.title,
                    "archived_at": row.archived_at.isoformat(),
                    "tools_enabled": row.tools_enabled,
                }
                for row in rows
            ]
        }


class ChatDetailView(MethodView):
    """Liest einen archivierten Chat und ändert auf Wunsch seinen Titel."""

    def get(self, chat_id):
        """Liefert Nachrichten und Metadaten des Chats."""
        chat = db.session.get(ArchivedChat, chat_id)

        if chat is None:
            return {"error": "Chat nicht gefunden."}, 404

        return {
            "id": chat.id,
            "title": chat.title,
            "archived_at": chat.archived_at.isoformat(),
            "messages": chat.messages,
            "tools_enabled": chat.tools_enabled,
            "tool_runs": chat.tool_runs or [],
        }

    def patch(self, chat_id):
        """Speichert ausschließlich einen geprüften neuen Chat-Titel."""
        chat = db.session.get(ArchivedChat, chat_id)
        if chat is None:
            return {"error": "Chat nicht gefunden."}, 404
        data = request.get_json(silent=True)
        title = data.get("title") if isinstance(data, dict) else None
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 200:
            return {"error": "Der Titel muss 1 bis 200 Zeichen lang sein."}, 400
        chat.title = title.strip()
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            return {"error": "Der Titel konnte nicht gespeichert werden."}, 500
        return {"id": chat.id, "title": chat.title}

    def delete(self, chat_id):
        """Löscht einen bestätigten archivierten Chat aus der Datenbank."""
        chat = db.session.get(ArchivedChat, chat_id)
        if chat is None:
            return {"error": "Chat nicht gefunden."}, 404
        try:
            db.session.delete(chat)
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            return {"error": "Der Chat konnte nicht gelöscht werden."}, 500
        return "", 204


chat_list_api.add_url_rule(
    "/brauknecht/chats",
    view_func=ChatListView.as_view("list"),
    strict_slashes=False,
)

chat_list_api.add_url_rule(
    "/brauknecht/chats/<int:chat_id>",
    view_func=ChatDetailView.as_view("detail"),
    strict_slashes=False,
)
