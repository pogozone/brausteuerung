from uuid import UUID

from flask import Blueprint, current_app, request
from flask.views import MethodView
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import db
from ..infrastructure.persistence.models import ArchivedChat


chat_archive_api = Blueprint("chat_archive_api", __name__)


def validate_messages(messages):
    if not isinstance(messages, list) or not messages:
        raise ValueError("Der Chatverlauf fehlt.")

    result = []

    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("Ungültige Nachricht im Chatverlauf.")

        role = message.get("role")
        content = message.get("content")

        if (
            role not in ("system", "user", "assistant")
            or not isinstance(content, str)
            or not content.strip()
        ):
            raise ValueError("Ungültige Rolle oder leerer Nachrichteninhalt.")

        result.append({"role": role, "content": content})

    if result[-1]["role"] != "user":
        raise ValueError(
            "Der letzte Request muss mit einer Benutzernachricht enden."
        )

    return result


def validate_runs(runs):
    if not isinstance(runs, list):
        raise ValueError("tool_runs muss eine Liste sein.")

    result = []

    for run in runs:
        if not isinstance(run, dict):
            raise ValueError("Jeder Protokolleintrag muss ein Objekt sein.")

        messages = validate_messages(run.get("messages"))
        response = run.get("response")
        events = run.get("events", [])

        if not isinstance(response, str) or not response.strip():
            raise ValueError("Im Protokoll fehlt eine KI-Antwort.")

        if not isinstance(events, list):
            raise ValueError("Tool-Ereignisse müssen als Liste vorliegen.")

        cleaned_events = []

        for event in events:
            if not isinstance(event, dict):
                raise ValueError("Ungültiges Tool-Ereignis.")

            state = event.get("state")
            name = event.get("name")

            if (
                state not in ("started", "finished")
                or not isinstance(name, str)
                or not name.strip()
            ):
                raise ValueError("Tool-Ereignis ohne gültigen Status oder Namen.")

            cleaned = {"state": state, "name": name}

            if state == "started":
                arguments = event.get("arguments")

                if not isinstance(arguments, str):
                    raise ValueError("Tool-Argumente müssen als Text vorliegen.")

                cleaned["arguments"] = arguments
            else:
                if "result" not in event:
                    raise ValueError("Das Tool-Ergebnis fehlt.")

                cleaned["result"] = event["result"]

            cleaned_events.append(cleaned)

        result.append({
            "messages": messages,
            "response": response,
            "events": cleaned_events,
        })

    return result


class ChatArchiveView(MethodView):
    def post(self):
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return {"error": "Ein JSON-Objekt wird erwartet."}, 400

        try:
            conversation_id = str(
                UUID(str(data.get("conversation_id", "")))
            )
        except ValueError:
            return {"error": "Eine gültige conversation_id ist erforderlich."}, 400

        tools_enabled = data.get("tools_enabled", False)

        if not isinstance(tools_enabled, bool):
            return {"error": "tools_enabled muss true oder false sein."}, 400

        try:
            messages = validate_messages(data.get("messages"))
            runs = validate_runs(data.get("tool_runs", []))
        except ValueError as error:
            return {"error": str(error)}, 400

        last_response = data.get("last_response")

        if not isinstance(last_response, str) or not last_response.strip():
            return {"error": "Die letzte KI-Antwort fehlt."}, 400

        first_question = next(
            (
                message["content"]
                for message in messages
                if message["role"] == "user"
            ),
            None,
        )

        if first_question is None:
            return {"error": "Der Chat enthält keine Benutzerfrage."}, 400

        if runs and (
            runs[-1]["messages"] != messages
            or runs[-1]["response"] != last_response
        ):
            return {
                "error": "Das Protokoll passt nicht zur letzten Chat-Anfrage."
            }, 400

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
                messages=[
                    *messages,
                    {"role": "assistant", "content": last_response},
                ],
                tools_enabled=tools_enabled,
                tool_runs=runs,
            )

            db.session.add(archive)
            db.session.commit()

            return self.result(archive, created=True)

        except IntegrityError:
            db.session.rollback()

            try:
                existing = find_archive()
            except SQLAlchemyError:
                db.session.rollback()
                current_app.logger.exception("Chatarchiv konnte nicht geprüft werden.")
                return {"error": "Der Chat konnte nicht archiviert werden."}, 500

            if existing is not None:
                return self.result(existing, created=False)

            return {"error": "Die Archivdaten verletzen eine Datenbankregel."}, 400

        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception("Chatarchiv konnte nicht gespeichert werden.")
            return {"error": "Der Chat konnte nicht archiviert werden."}, 500

    @staticmethod
    def result(archive, created):
        return {
            "message": (
                "Chat archiviert."
                if created
                else "Chat ist bereits archiviert."
            ),
            "archive_id": archive.id,
            "conversation_id": archive.conversation_id,
            "tools_enabled": archive.tools_enabled,
            "tool_runs_count": len(archive.tool_runs or []),
        }, 201 if created else 200


chat_archive_api.add_url_rule(
    "/brauknecht/archive",
    view_func=ChatArchiveView.as_view("archive"),
    strict_slashes=False,
)