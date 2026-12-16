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


def test_recipe_chat_rejects_hardware_tool(client, role):
    response = client.post("/api/v1/rezepte/brauknecht", json={
        "messages": [{"role": "user", "content": "Welche Anlage passt?"}],
        "tools_enabled": True, "selected_tools": ["find_suitable_brewing_systems"],
    })
    assert response.status_code == 400
    assert "Rezept-Chat" in response.json["error"]


def test_water_tool_returns_only_eligible_system(client):
    import json
    for name, limit in (("Passend", "80"), ("Zu klein", "60")):
        assert client.post(BASE, json={"name": name, "equipment_profile": {
            "max_brewing_water_l": limit}}).status_code == 201
    result = ToolDispatcher.execute("find_suitable_brewing_systems",
                                    json.dumps({"mash_water_l":50,"sparge_water_l":30}))
    assert result["brauwasser_gesamt_l"] == "80"
    assert [system["name"] for system in result["systems"]] == ["Passend"]
    assert "Zu klein" not in json.dumps(result)
