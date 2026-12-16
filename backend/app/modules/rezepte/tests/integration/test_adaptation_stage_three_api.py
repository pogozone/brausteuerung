from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import RecipeVersion
from backend.app.modules.rezepte.infrastructure.persistence.adaptation_model import RecipeOptimization
from backend.app.modules.rezepte.infrastructure.persistence.migrations.optimization import migrate


def setup(client, recipe_data):
    recipe_data.update(mash_water_l="20", sparge_water_l="10")
    created = client.post("/api/v1/rezepte/add", json=recipe_data).json
    system = client.post("/api/v1/hardware/systems", json={"name": "Testanlage", "equipment_profile": {
        "max_brewing_water_l": "60", "max_mash_l": "45", "max_kettle_l": "50"}}).json
    return created["recipe_id"], created["version_id"], system["id"]


def test_preview_version_update_and_legacy_listing(client, recipe_data):
    recipe_id, version_id, system_id = setup(client, recipe_data)
    base = f"/api/v1/rezepte/{recipe_id}/adaptations"
    args = {"version_id": version_id, "system_id": system_id}
    preview = client.post(base + "/preview", json=args)
    assert preview.status_code == 200, preview.json
    assert len(client.get(f"/api/v1/rezepte/{recipe_id}").json["versions"]) == 1
    assert preview.json["brauwasser_gesamt_l"] == "60.000"
    assert client.get(base).json["adaptations"] == []
    result = client.post(base + "/versions", json={**args, "source_fingerprint": preview.json["source_fingerprint"],
        "water_limit_l": "60", "preview": preview.json})
    assert result.status_code == 201, result.json
    detail = client.get(f"/api/v1/rezepte/{recipe_id}").json["versions"]
    assert len(detail) == 2
    assert detail[0]["mash_water_l"] == "20.000"
    assert detail[1]["optimization"]["valid"] is True
    assert detail[1]["optimization"]["system_name"] == "Testanlage"
    assert detail[1]["steps"][0]["additions"][0]["amount"] == "10.0000"
    assert db.session.get(RecipeOptimization, result.json["version_id"]).source_version_id == version_id
    assert client.post(f"/api/v1/rezepte/update/{recipe_id}", json={"name": "Testpils", "description": "Neu"}).status_code == 200
    assert client.get(f"/api/v1/rezepte/{recipe_id}").json["versions"][-1]["optimization"]["valid"] is True
    assert client.post(f"/api/v1/rezepte/update/{recipe_id}", json={"name": "Testpils", "sparge_water_l": "19"}).status_code == 200
    assert client.get(f"/api/v1/rezepte/{recipe_id}").json["versions"][-1]["optimization"]["valid"] is False


def test_rechecks_profile_and_rejects_modified_preview(client, recipe_data):
    recipe_id, version_id, system_id = setup(client, recipe_data)
    base = f"/api/v1/rezepte/{recipe_id}/adaptations"
    args = {"version_id": version_id, "system_id": system_id}
    preview = client.post(base + "/preview", json=args).json
    attempt = {**args, "source_fingerprint": preview["source_fingerprint"], "water_limit_l": "60", "preview": preview}
    altered = {**preview, "mash_water_l": "41"}
    assert client.post(base + "/versions", json={**attempt, "preview": altered}).status_code == 400
    system = db.session.get(__import__("backend.app.modules.hardware.infrastructure.persistence.models", fromlist=["BrewingSystem"]).BrewingSystem, system_id)
    system.equipment_profile.max_brewing_water_l = 50
    db.session.commit()
    assert client.post(base + "/versions", json=attempt).status_code == 400
    assert db.session.query(RecipeVersion).filter_by(recipe_id=recipe_id).count() == 1


def test_optimization_migration_keeps_existing_versions(client, recipe_data):
    recipe_id, _, _ = setup(client, recipe_data)
    RecipeOptimization.__table__.drop(db.engine)
    migrate(db.engine)
    migrate(db.engine)
    assert len(client.get(f"/api/v1/rezepte/{recipe_id}").json["versions"]) == 1


def test_missing_profile_names_exact_fields(client, recipe_data):
    recipe_id, version_id, _ = setup(client, recipe_data)
    url = f"/api/v1/rezepte/{recipe_id}/adaptations/preview"
    no_profile = client.post("/api/v1/hardware/systems", json={"name": "Ohne Profil"}).json["id"]
    response = client.post(url, json={"version_id": version_id, "system_id": no_profile})
    assert response.status_code == 400
    assert "Ohne Profil" in response.json["error"]
    for label in ("maximale Brauwassermenge", "maximales Maischevolumen", "maximales Kochvolumen"):
        assert label in response.json["error"]
    incomplete = client.post("/api/v1/hardware/systems", json={"name": "Teilprofil", "equipment_profile": {
        "max_brewing_water_l": "60", "max_kettle_l": "50"}}).json["id"]
    response = client.post(url, json={"version_id": version_id, "system_id": incomplete})
    assert "maximales Maischevolumen" in response.json["error"]
    assert "maximale Brauwassermenge" not in response.json["error"]
    assert "maximales Kochvolumen" not in response.json["error"]


def test_missing_selection_and_deleted_records_are_distinct(client, recipe_data):
    recipe_id, version_id, system_id = setup(client, recipe_data)
    url = f"/api/v1/rezepte/{recipe_id}/adaptations/preview"
    for data, phrase in [({"system_id": system_id}, "Rezeptversion auswählen"),
                         ({"version_id": version_id}, "Brauanlage auswählen"),
                         ({"version_id": 987654, "system_id": system_id}, "Rezeptversion wurde"),
                         ({"version_id": version_id, "system_id": 987654}, "Brauanlage wurde")]:
        response = client.post(url, json=data)
        assert response.status_code == 400
        assert phrase in response.json["error"]
