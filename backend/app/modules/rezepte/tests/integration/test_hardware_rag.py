"""Hardware-RAG-Index und Übergabe an den Rezeptchat."""
from types import SimpleNamespace
from unittest.mock import patch

from backend.database import db
from backend.app.modules.hardware.infrastructure.persistence.models import (
    BrewingSystem, HardwareIndexJob,
)
from backend.app.modules.rezepte.api.system_messages import SystemMessage
from backend.app.modules.rezepte.application import rag


def test_hardware_changes_are_indexed_and_searchable(client, monkeypatch):
    """Indexiert Anlagenänderungen und liefert semantische Treffer mit Kontext."""
    system_response = client.post("/api/v1/hardware/systems", json={
        "name": "Kellerbrau 30",
        "manufacturer": "Sudwerk",
        "equipment_profile": {"max_kettle_l": "30", "efficiency_percent": "72"},
    })
    assert system_response.status_code == 201
    system_id = system_response.json["id"]
    component_response = client.post(
        f"/api/v1/hardware/systems/{system_id}/components",
        json={"name": "Maischekessel", "kind": "kettle", "description": "30-l-Kessel"},
    )
    assert component_response.status_code == 201
    job = db.session.get(HardwareIndexJob, system_id)
    assert job.revision == 2

    calls = []
    monkeypatch.setattr(rag, "embedding", lambda text: calls.append(text) or [0.1, 0.2])
    monkeypatch.setattr(rag, "ensure_collection", lambda *args: None)
    monkeypatch.setattr(rag, "qdrant", lambda *args, **kwargs: calls.append((args, kwargs)) or {})
    assert rag.hardware_index_batch() == 1
    db.session.refresh(job)
    assert job.processed_revision == 2
    indexed_text = calls[0]
    assert "Kellerbrau 30" in indexed_text
    assert "max_kettle_l" in indexed_text
    assert "Maischekessel" in indexed_text
    upsert = calls[1][0][2]
    assert upsert["points"][0]["payload"]["system_id"] == system_id

    monkeypatch.setattr(rag, "qdrant", lambda *args, **kwargs: {
        "result": {"points": [{
            "payload": {"system_id": system_id, "name": "Kellerbrau 30", "text": indexed_text},
            "score": 0.91,
        }]}
    })
    matches = rag.search_hardware("Welche Sudgröße passt?")
    assert matches[0]["name"] == "Kellerbrau 30"
    assert matches[0]["score"] == 0.91


def test_hardware_data_is_not_available_in_recipe_chat(client, monkeypatch):
    """Hardware index remains available to hardware module, not recipe chat."""
    from backend.app.modules.rezepte.api import brauknecht
    db.session.add(SystemMessage(step="chat", position=1, title="Equipment",
                                 source="retrieved_hardware", content="Anlage X", enabled=True))
    db.session.commit()
    monkeypatch.setattr(brauknecht, "search", lambda query: [])
    captured = {}

    class FakeController:
        def __init__(self, messages, **kwargs):
            captured["messages"] = messages
            captured["tools"] = kwargs.get("selected_tools")
            self.client = SimpleNamespace(last_payload={"messages": messages})

        def open_stream(self):
            return SimpleNamespace(close=lambda: None)

        def generate(self, upstream):
            yield b"data: [DONE]\n\n"

    with patch("backend.app.modules.rezepte.api.brauknecht.BrauknechtController", FakeController):
        response = client.post("/api/v1/rezepte/brauknecht", json={
            "messages": [{"role": "user", "content": "Welche Anlage?"}], "rag_enabled": True,
            "tools_enabled": True,
        })
        assert response.status_code == 200
        assert b"hardware_matches" not in response.data
    assert "Anlage X" not in str(captured["messages"])
    assert "find_suitable_brewing_systems" not in captured["tools"]
