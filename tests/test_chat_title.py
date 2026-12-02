"""Prüft die Titelbearbeitung archivierter Chats ohne externe Dienste."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from backend.app import create_app
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import ArchivedChat


class ChatTitleTests(unittest.TestCase):
    """Prüft Lesen, Validierung und Speichern des Chat-Titels."""

    def setUp(self):
        """Legt eine temporäre Datenbank mit einem archivierten Chat an."""
        self.temp = tempfile.TemporaryDirectory()
        self.environment = patch.dict(os.environ, {"SQLALCHEMY_DATABASE_URI": "sqlite:///" + str(Path(self.temp.name) / "test.db")})
        self.environment.start()
        self.app = create_app()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.chat = ArchivedChat(conversation_id=str(uuid4()), title="Alter Titel", messages=[{"role": "user", "content": "Hallo"}])
        db.session.add(self.chat)
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        """Entfernt nur die temporäre Testdatenbank."""
        db.session.remove()
        db.engine.dispose()
        self.context.pop()
        self.environment.stop()
        self.temp.cleanup()

    def test_title_update_preserves_chat(self):
        """Speichert den gekürzten Titel und behält die Nachrichten."""
        path = f"/api/v1/rezepte/brauknecht/chats/{self.chat.id}"
        response = self.client.patch(path, json={"title": "  Neuer Titel  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["title"], "Neuer Titel")
        self.assertEqual(self.client.get(path).json["messages"], [{"role": "user", "content": "Hallo"}])

    def test_invalid_or_missing_title(self):
        """Lehnt leere, zu lange und nicht vorhandene Chats ab."""
        path = f"/api/v1/rezepte/brauknecht/chats/{self.chat.id}"
        for value in ("   ", "x" * 201, 123):
            self.assertEqual(self.client.patch(path, json={"title": value}).status_code, 400)
        self.assertEqual(self.client.patch("/api/v1/rezepte/brauknecht/chats/999999", json={"title": "Neu"}).status_code, 404)
        self.assertEqual(self.client.get(path).json["title"], "Alter Titel")

    def test_frontend_forwards_title_only(self):
        """Leitet die Titeländerung an den Backend-Endpunkt weiter."""
        from frontend.app import create_app as create_frontend
        class Reply:
            """Stellt eine erfolgreiche Backend-Antwort dar."""
            status_code = 200

            def json(self):
                """Liefert den gespeicherten Titel."""
                return {"id": 1, "title": "Neuer Titel"}

        with patch.dict(os.environ, {"BACKEND_API_URL": "http://backend.test/api/v1"}):
            app = create_frontend()
        with patch("frontend.app.modules.rezepte.chat_list.requests.patch", return_value=Reply()) as request:
            response = app.test_client().patch("/rezepte/chats/1/", json={"title": "Neuer Titel"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["title"], "Neuer Titel")
        self.assertEqual(request.call_args.kwargs["json"], {"title": "Neuer Titel"})
