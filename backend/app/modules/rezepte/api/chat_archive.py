from uuid import UUID

from flask import Blueprint, current_app, request
from flask.views import MethodView
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import db
from ..infrastructure.persistence.models import ArchivedChat


chat_archive_api = Blueprint("chat_archive_api", __name__)


class ChatArchiveView(MethodView):
    def post(self):
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return {"error": "Ein JSON-Objekt wird erwartet."}, 400

        # Eine feste Kennung pro Gespräch verhindert doppelte Archive.
        try:
            conversation_id = str(UUID(str(data.get("conversation_id", ""))))
        except ValueError:
            return {"error": "Eine gültige conversation_id ist erforderlich."}, 400

        messages = data.get("messages")
        last_response = data.get("last_response")

        if not isinstance(messages, list) or not messages:
            return {"error": "Der Chatverlauf fehlt."}, 400

        if not isinstance(last_response, str) or not last_response.strip():
            return {"error": "Die letzte KI-Antwort fehlt."}, 400

        validated_messages = []

        for message in messages:
            if not isinstance(message, dict):
                return {"error": "Ungültige Nachricht im Chatverlauf."}, 400

            role = message.get("role")
            content = message.get("content")

            if (
                role not in ("system", "user", "assistant")
                or not isinstance(content, str)
                or not content.strip()
            ):
                return {"error": "Ungültige Rolle oder leerer Nachrichteninhalt."}, 400

            validated_messages.append({
                "role": role,
                "content": content,
            })

        first_question = next(
            (
                message["content"]
                for message in validated_messages
                if message["role"] == "user"
            ),
            None,
        )

        if first_question is None or validated_messages[-1]["role"] != "user":
            return {
                "error": "Der letzte Request muss mit einer Benutzernachricht enden."
            }, 400

        validated_messages.append({
            "role": "assistant",
            "content": last_response,
        })

        def find_archive():
            return db.session.scalar(
                db.select(ArchivedChat).where(
                    ArchivedChat.conversation_id == conversation_id
                )
            )

        try:
            existing = find_archive()

            if existing is not None:
                return self.result(existing, created=False)

            archive = ArchivedChat(
                conversation_id=conversation_id,
                title=" ".join(first_question.split())[:200],
                messages=validated_messages,
            )

            db.session.add(archive)
            db.session.commit()

            return self.result(archive, created=True)

        except IntegrityError:
            db.session.rollback()

            # Auch gleichzeitige, doppelte Anfragen erzeugen nur ein Archiv.
            existing = find_archive()

            if existing is not None:
                return self.result(existing, created=False)

            current_app.logger.exception("Chatarchiv konnte nicht gespeichert werden.")
            return {"error": "Der Chat konnte nicht archiviert werden."}, 500

        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Chatarchiv konnte nicht gespeichert werden.")
            return {"error": "Der Chat konnte nicht archiviert werden."}, 500

    @staticmethod
    def result(archive, created):
        return {
            "message": "Chat archiviert." if created else "Chat ist bereits archiviert.",
            "archive_id": archive.id,
            "conversation_id": archive.conversation_id,
        }, 201 if created else 200


chat_archive_api.add_url_rule(
    "/brauknecht/archive",
    view_func=ChatArchiveView.as_view("archive"),
    strict_slashes=False,
)