"""Real Flask chat endpoint with mocked AI and recipe index."""
import json
from backend.app.modules.rezepte.api import brauknecht as route
from backend.app.modules.rezepte.api.system_messages import SystemMessage
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import SystemRole

BASE = "/api/v1/rezepte/brauknecht"
HIT = {"recipe_id": 4, "version_id": 7, "name": "Pils", "version": 2,
       "score": 0.8, "text": "8 kg Pilsner"}


class Stream:
    def iter_lines(self, **kwargs):
        yield b'data: {"choices":[{"delta":{"content":"Antwort"},"finish_reason":"stop"}]}'
        yield b'data: [DONE]'
    def close(self):
        pass


def test_chat_role_rag_and_history(client, monkeypatch):
    db.session.add_all([
        SystemMessage(step="chat", position=1, title="Rolle", source="selected_role", content="", enabled=True),
        SystemMessage(step="chat", position=2, title="Rezept", source="retrieved_recipes", content="Vergleich:", enabled=True),
        SystemMessage(step="chat", position=3, title="Equipment", source="retrieved_hardware", content="Anlage X", enabled=True),
    ])
    db.session.commit()
    monkeypatch.setattr(route, "search", lambda query: [HIT])
    def open_stream(self):
        self.client.last_payload = {"messages": self.messages, "model": "test"}
        return Stream()
    monkeypatch.setattr(route.BrauknechtController, "open_stream", open_stream)
    from backend.app.modules.rezepte.api import role_system
    monkeypatch.setattr(role_system, "selected_role", lambda role_id: {"role": "system", "content": "Braumeister"})
    messages = [{"role": "user", "content": "Erste Idee"},
                {"role": "assistant", "content": "Rückfrage"},
                {"role": "user", "content": "Aktuelle Entscheidung"}]
    preview = client.post(BASE + "/recipes", json={"messages": messages})
    assert preview.status_code == 200 and preview.json["matches"][0]["version_id"] == 7
    payload = {"messages": messages, "rag_enabled": True, "role_enabled": False,
               "selected_recipe_versions": [7], "tools_enabled": True}
    response = client.post(BASE, json=payload)
    assert response.status_code == 200
    events = response.data.decode()
    request_event = next(json.loads(line[6:]) for line in events.splitlines()
                         if line.startswith("data: ") and '"payload"' in line)
    contents = [item["content"] for item in request_event["payload"]["messages"]]
    assert contents[-3:] == [item["content"] for item in messages]
    assert "8 kg Pilsner" in " ".join(contents)
    assert "Braumeister" not in contents and "Anlage X" not in " ".join(contents)
    assert request_event["context"]["context_window_tokens"] is None
    denied = client.post(BASE, json={**payload, "selected_recipe_versions": [8]})
    assert denied.status_code == 400
    off = client.post(BASE, json={**payload, "rag_enabled": False,
                                   "selected_recipe_versions": []})
    assert off.status_code == 200
    assert "8 kg Pilsner" not in off.data.decode()
    assert client.post(BASE, json={**payload, "selected_tools": ["find_suitable_brewing_systems"]}).status_code == 400


def test_recipe_tool_switches_are_independent(client, monkeypatch):
    monkeypatch.setattr(route, "search", lambda query: [HIT])
    def open_stream(self):
        self.client.last_payload = {"messages": self.messages,
                                    "tools": self.tools or [], "model": "test"}
        return Stream()
    monkeypatch.setattr(route.BrauknechtController, "open_stream", open_stream)
    payload = {"messages": [{"role": "user", "content": "Pils"}],
               "rag_enabled": True, "role_enabled": False,
               "selected_recipe_versions": [7]}
    for enabled, selected, expected in (
        (False, ["search_recipes"], []),
        (True, [], []),
        (True, ["search_recipes"], ["search_recipes"]),
        (True, ["get_recipe_details"], ["get_recipe_details"]),
        (True, list(route.ToolDispatcher.CHAT_TOOLS), list(route.ToolDispatcher.CHAT_TOOLS)),
    ):
        response = client.post(BASE, json={**payload, "tools_enabled": enabled,
                                            "selected_tools": selected})
        assert response.status_code == 200
        event = next(json.loads(line[6:]) for line in response.data.decode().splitlines()
                     if line.startswith("data: ") and '"payload"' in line)
        assert [item["function"]["name"] for item in event["payload"]["tools"]] == expected

    disabled = client.post(BASE, json={**payload, "tools_enabled": True,
        "selected_tools": ["get_recipe_details"], "selected_recipe_versions": [],
        "rag_enabled": False})
    assert disabled.status_code == 200
    event = next(json.loads(line[6:]) for line in disabled.data.decode().splitlines()
                 if line.startswith("data: ") and '"payload"' in line)
    assert not event["payload"]["tools"]


def test_selected_system_role_reaches_model_without_admin_message(client, monkeypatch):
    """Existing databases may have no selected_role entry at all."""
    role = SystemRole(name="Sorgfältiger Brauer", content="Frage vor jeder Schätzung nach.",
                      active=False)
    db.session.add(role)
    db.session.commit()
    def open_stream(self):
        self.client.last_payload = {"messages": self.messages, "model": "test"}
        return Stream()
    monkeypatch.setattr(route.BrauknechtController, "open_stream", open_stream)
    request_data = {"messages": [{"role": "user", "content": "Ein Pils bitte"}],
                    "rag_enabled": False, "tools_enabled": False, "role_id": role.id}
    enabled = client.post(BASE, json={**request_data, "role_enabled": True})
    assert enabled.status_code == 200
    assert "Frage vor jeder Schätzung nach." in enabled.data.decode()
    disabled = client.post(BASE, json={**request_data, "role_enabled": False})
    assert disabled.status_code == 200
    assert "Frage vor jeder Schätzung nach." not in disabled.data.decode()
