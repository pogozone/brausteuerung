"""Prüft die im Adminbereich konfigurierten Systemnachrichten."""
from backend.app import create_app
from backend.database import db
from backend.app.modules.rezepte.api import role_system
from backend.app.modules.rezepte.api.system_messages import SystemMessage, configured_messages


def test_system_messages_follow_admin_settings(monkeypatch):
    """Ordnet Texte und Rollen pro Schritt nach Aktivstatus und Position."""
    monkeypatch.setenv("SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:")
    monkeypatch.setattr(role_system, "selected_role", lambda role_id: {"role": "system", "content": "Braumeister"})
    app = create_app()
    app.testing = True
    with app.app_context():
        db.create_all()
        client = app.test_client()
        for item in (
            {"step": "chat", "position": 20, "title": "Wasser", "source": "text", "content": "Hauptguss und Nachguss vorschlagen", "enabled": True},
            {"step": "chat", "position": 10, "title": "Rolle", "source": "selected_role", "content": "", "enabled": True},
            {"step": "chat", "position": 30, "title": "Aus", "source": "text", "content": "Nicht senden", "enabled": False},
            {"step": "chat", "position": 40, "title": "Equipment", "source": "retrieved_hardware", "content": "Anlagenkontext", "enabled": True},
            {"step": "conversion", "position": 10, "title": "Umwandlung", "source": "text", "content": "Nur JSON", "enabled": True},
        ):
            assert client.post("/api/v1/rezepte/admin/system-messages", json=item).status_code == 201
        assert [message["content"] for message in configured_messages("chat")] == ["Braumeister", "Hauptguss und Nachguss vorschlagen"]
        assert configured_messages("chat", hardware_context="[Brauanlage Test]\n10 l Kessel")[-1]["content"] == "Anlagenkontext\n\n[Brauanlage Test]\n10 l Kessel"
        assert [message["content"] for message in configured_messages("conversion")] == ["Nur JSON"]
        assert configured_messages("summary") == []
        row = db.session.scalar(db.select(SystemMessage).where(SystemMessage.title == "Wasser"))
        changed = {"step": "summary", "position": 1, "title": "Wasser", "source": "text", "content": "Keine Zahlen erfinden", "enabled": True}
        assert client.put(f"/api/v1/rezepte/admin/system-messages/{row.id}", json=changed).status_code == 200
        assert [message["content"] for message in configured_messages("summary")] == ["Keine Zahlen erfinden"]
