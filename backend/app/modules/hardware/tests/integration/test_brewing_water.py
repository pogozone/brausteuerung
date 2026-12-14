"""Water-limit persistence, migration, filtering, and tool selection."""
from sqlalchemy import text

from backend.database import db
from backend.app.modules.hardware.infrastructure.persistence.migrations.brewing_water import migrate
from backend.app.modules.rezepte.application.tool_dispatcher import ToolDispatcher
from backend.app.modules.rezepte.application.tools.brewing_water import (
    check_system_water, find_suitable_brewing_systems,
)


BASE = "/api/v1/hardware/systems"


def test_api_persists_water_limit_and_rejects_nonpositive(client):
    created = client.post(BASE, json={"name": "Klein", "equipment_profile": {
        "max_brewing_water_l": "80"}})
    assert created.status_code == 201
    system_id = created.json["id"]
    assert created.json["equipment_profile"]["max_brewing_water_l"] == "80.000"
    assert client.get(BASE).json["systems"][0]["equipment_profile"]["max_brewing_water_l"] == "80.000"
    for bad in ("0", "-1", "NaN", "text"):
        assert client.put(f"{BASE}/{system_id}", json={"name": "Klein", "equipment_profile": {
            "max_brewing_water_l": bad}}).status_code == 400
    assert client.put(f"{BASE}/{system_id}", json={"name": "Klein", "equipment_profile": {
        "max_brewing_water_l": "90"}}).json["equipment_profile"]["max_brewing_water_l"] == "90.000"


def test_migration_preserves_existing_rows_with_null(tmp_path):
    from sqlalchemy import create_engine
    engine = create_engine(f"sqlite:///{tmp_path / 'old.sqlite'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE equipment_profiles (system_id INTEGER PRIMARY KEY, max_mash_l NUMERIC(10,3))"))
        connection.execute(text("INSERT INTO equipment_profiles (system_id, max_mash_l) VALUES (7, 42)"))
    migrate(engine)
    migrate(engine)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT max_mash_l, max_brewing_water_l FROM equipment_profiles WHERE system_id=7")).one() == (42, None)
    engine.dispose()


def test_tool_filters_water_limit_and_exposes_only_matches(client):
    for name, limit in (("Passend", "80"), ("Zu klein", "79.999"), ("Unbekannt", None)):
        profile = {"max_brewing_water_l": limit} if limit else {}
        assert client.post(BASE, json={"name": name, "equipment_profile": profile}).status_code == 201
    result = find_suitable_brewing_systems(50, 30)
    assert result["brauwasser_gesamt_l"] == "80"
    assert [system["name"] for system in result["systems"]] == ["Passend"]
    assert ToolDispatcher.execute("find_suitable_brewing_systems", '{"mash_water_l":50,"sparge_water_l":30}')["systems"] == result["systems"]
    assert check_system_water(50, 30, "80") == "passend"
    assert check_system_water(50, 30, "2000") == "passend"  # An upper bound alone cannot exclude oversized equipment.
    assert check_system_water(50, 30, "79.999") == "ausgeschlossen"
    assert check_system_water(50, None, "80") == "nicht prüfbar"
    assert check_system_water(50, 30, None) == "nicht prüfbar"
    assert find_suitable_brewing_systems(50, -1)["status"] == "clarification_needed"
    assert find_suitable_brewing_systems(500, 300)["status"] == "no_matches"


def test_tool_definitions_respect_selection():
    assert [definition["function"]["name"] for definition in ToolDispatcher.definitions(["find_suitable_brewing_systems"])] == ["find_suitable_brewing_systems"]
    assert ToolDispatcher.definitions([]) == []


def test_frontend_water_field_and_detail(front, client, http_backend):
    browser = front.test_client()
    created = client.post(BASE, json={"name": "Wassertest", "equipment_profile": {
        "max_brewing_water_l": "80"}}).json
    editor = browser.get(f"/hardware/{created['id']}/bearbeiten/")
    assert editor.status_code == 200
    assert 'id="profile-max_brewing_water_l"' in editor.text
    detail = browser.get(f"/hardware/{created['id']}/")
    assert detail.status_code == 200
    assert "Maximale Menge Brauwasser" in detail.text
    assert "80.000 l" in detail.text


def test_chat_request_does_not_send_excluded_hardware(client, role, monkeypatch):
    import json
    from backend.app.modules.rezepte.application import brauknecht_controller
    from backend.app.modules.rezepte.api import brauknecht

    for name, limit in (("Passend", "80"), ("Zu klein", "60")):
        client.post(BASE, json={"name": name, "equipment_profile": {
            "max_brewing_water_l": limit}})
    monkeypatch.setattr(brauknecht, "search", lambda *_: [])
    monkeypatch.setattr(brauknecht, "search_hardware", lambda *_: [{
        "name": "Zu klein", "text": "Zu klein"}])
    captured = []

    class Stream:
        def iter_lines(self, **_):
            yield b'data: ' + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}]}).encode()
            yield b'data: [DONE]'
        def close(self):
            pass

    def open_stream(self, messages, tools=None, operation=None):
        captured.append((messages, tools))
        self.last_payload = {"messages": messages, "tools": tools}
        return Stream()

    monkeypatch.setattr(brauknecht_controller.BrauknechtClient, "open_stream", open_stream)
    response = client.post("/api/v1/rezepte/brauknecht", json={
        "messages": [{"role": "user", "content": "Welche Anlage passt für Hauptguss 50 l und Nachguss 30 l?"}],
        "tools_enabled": True, "selected_tools": ["find_suitable_brewing_systems"],
    })
    assert response.status_code == 200
    assert b"[DONE]" in response.data
    assert "Zu klein" not in json.dumps(captured[0][0])
    assert [tool["function"]["name"] for tool in captured[0][1]] == ["find_suitable_brewing_systems"]
    general = client.post("/api/v1/rezepte/brauknecht", json={
        "messages": [{"role": "user", "content": "Welche Hardware habe ich insgesamt?"}],
        "tools_enabled": False,
    })
    assert general.status_code == 200
    assert b"[DONE]" in general.data
    assert "Zu klein" in json.dumps(captured[-1][0])


def test_selected_tool_runs_and_followup_contains_only_eligible_system(client, role, monkeypatch):
    import json
    from backend.app.modules.rezepte.application import brauknecht_controller

    for name, limit in (("Passend", "80"), ("Zu klein", "60")):
        client.post(BASE, json={"name": name, "equipment_profile": {
            "max_brewing_water_l": limit}})
    sent = []

    class Stream:
        def __init__(self, chunks):
            self.chunks = chunks
        def iter_lines(self, **_):
            for chunk in self.chunks:
                yield b"data: " + (json.dumps(chunk).encode() if isinstance(chunk, dict) else chunk)
        def close(self):
            pass

    def open_stream(self, messages, tools=None, operation=None):
        sent.append(json.loads(json.dumps(messages)))
        self.last_payload = {"messages": messages, "tools": tools}
        if len(sent) == 1:
            return Stream([{"choices": [{"delta": {"tool_calls": [{
                "index": 0, "id": "call-water", "function": {
                    "name": "find_suitable_brewing_systems",
                    "arguments": '{"mash_water_l":50,"sparge_water_l":30}',
                }}]}, "finish_reason": "tool_calls"}]}, b"[DONE]"])
        return Stream([{"choices": [{"delta": {"content": "Passend"}, "finish_reason": "stop"}]}, b"[DONE]"])

    monkeypatch.setattr(brauknecht_controller.BrauknechtClient, "open_stream", open_stream)
    response = client.post("/api/v1/rezepte/brauknecht", json={
        "messages": [{"role": "user", "content": "Welche Anlage passt für Hauptguss 50 und Nachguss 30?"}],
        "tools_enabled": True, "selected_tools": ["find_suitable_brewing_systems"], "rag_enabled": False,
    })
    assert response.status_code == 200 and b"[DONE]" in response.data
    assert len(sent) == 2
    result = json.loads(sent[1][-1]["content"])
    assert result["brauwasser_gesamt_l"] == "80"
    assert [system["name"] for system in result["systems"]] == ["Passend"]
    assert "Zu klein" not in json.dumps(sent[1])
