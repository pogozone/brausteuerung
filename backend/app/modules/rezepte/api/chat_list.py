from flask import Blueprint
from flask.views import MethodView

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
    def get(self, chat_id):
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