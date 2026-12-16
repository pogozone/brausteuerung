from backend.app.modules.rezepte.infrastructure.persistence.migrations.draft_storage import migrate
from backend.app.modules.rezepte.infrastructure.persistence.models import RecipeDraft
from backend.database import db
from backend.app import create_app


def test_backend_start_migrates_existing_sqlite(app, saved_recipe):
    recipe_id = saved_recipe.id
    RecipeDraft.__table__.drop(db.engine)
    restarted = create_app()
    browser = restarted.test_client()
    assert browser.get(f"/api/v1/rezepte/{recipe_id}").status_code == 200
    assert browser.post("/api/v1/rezepte/add", json={"name": "Nach Neustart"}).status_code == 201
    with restarted.app_context():
        db.session.remove()
        db.engine.dispose()


def test_name_only_draft_can_be_created_loaded_and_edited(front, http_backend):
    browser = front.test_client()
    initial = {"name": "Nur ein Name"}
    response = browser.post("/rezepte/develop/save/", json=initial)
    assert response.status_code == 201
    recipe_id = response.json["recipe_id"]
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == {
        **initial, "version_name": "Nur ein Name"
    }
    assert "Rezept prüfen" in browser.get(f"/rezepte/develop/?recipe_id={recipe_id}").text

    updated = {"name": "Neuer Name", "description": "Erste Notiz"}
    assert browser.post(f"/rezepte/develop/update/{recipe_id}/", json=updated).status_code == 200
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == {
        **updated, "version_name": "Nur ein Name"
    }
    assert "Neuer Name" in browser.get(f"/rezepte/{recipe_id}/").text


def test_version_names_fall_back_and_survive_reload(front, http_backend):
    browser = front.test_client()
    created = browser.post("/rezepte/develop/save/", json={"name": "Pils", "version_name": ""})
    recipe_id = created.json["recipe_id"]
    assert created.json["version_name"] == "Pils"
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"]["version_name"] == "Pils"

    second = browser.post(f"/rezepte/develop/version/{recipe_id}/", json={
        "name": "Pils", "version_name": "Pils", "base_version_number": 1,
    })
    assert second.status_code == 201
    assert second.json["version_name"] == "Pils.2"
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"]["version_name"] == "Pils.2"

    explicit = browser.post(f"/rezepte/develop/version/{recipe_id}/", json={
        "name": "Pils", "version_name": "Probebrauung", "base_version_number": 2,
    })
    assert explicit.status_code == 201
    assert explicit.json["version_name"] == "Probebrauung"
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"]["version_name"] == "Probebrauung"

    cleared = browser.post(f"/rezepte/develop/update/{recipe_id}/", json={
        "name": "Pils", "version_name": "",
    })
    assert cleared.status_code == 200
    assert cleared.json["version_name"] == "Pils"
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"]["version_name"] == "Pils"


def test_rest_extract_is_editable_without_efficiency_hint(front, http_backend):
    browser = front.test_client()
    schema = browser.get("/rezepte/form-schema/").json
    assert schema["properties"]["target_final_extract_plato"]["title"] == "Scheinbarer Restextrakt in °P"
    assert "assumed_brewhouse_efficiency_percent" not in schema["properties"]
    saved = browser.post("/rezepte/develop/save/", json={"name": "Entwurf"})
    recipe_id = saved.json["recipe_id"]
    result = browser.post(f"/rezepte/develop/check/{recipe_id}/", json={"name": "Entwurf"}).json
    assert any(item["path"] == "root.target_final_extract_plato" for item in result["warnings"])
    assert all("assumed_brewhouse_efficiency_percent" not in item["path"]
               for item in result["warnings"] + result["errors"])


def test_incomplete_draft_survives_reload_partial_update_and_version(front, http_backend):
    browser = front.test_client()
    draft = {
        "name": "Unvollständig",
        "mash_water_l": "-3.000",
        "ingredients": [{"name": "Malz", "amount": ""}, {"notes": "Noch offen", "unit": None}],
        "steps": [{"name": "Kochen", "duration_minutes": "", "additions": [
            {"ingredient_position": 99, "amount": "nach Gefühl"}, {},
        ]}, {}],
    }
    saved = browser.post("/rezepte/develop/save/", json=draft)
    assert saved.status_code == 201, saved.json
    recipe_id = saved.json["recipe_id"]
    draft["version_name"] = "Unvollständig"
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == draft
    detail = browser.get(f"/rezepte/{recipe_id}/")
    assert detail.status_code == 200
    assert "nach Gefühl" in detail.text and "Malz" in detail.text

    assert browser.post(f"/rezepte/develop/update/{recipe_id}/", json={"name": "Umbenannt"}).status_code == 200
    draft["name"] = "Umbenannt"
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == draft
    version = browser.post(f"/rezepte/develop/version/{recipe_id}/",
                           json={"name": draft["name"], "base_version_number": 1})
    assert version.status_code == 201, version.json
    draft["version_name"] = "Umbenannt.2"
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == draft
    stored = browser.get(f"/rezepte/{recipe_id}/versionen/").json["versions"]
    assert [item["version_number"] for item in stored] == [2, 1]


def test_check_collects_independent_findings_without_changing_draft(front, http_backend, recipe_data):
    browser = front.test_client()
    recipe_data.update(mash_water_l="20", sparge_water_l="10",
                       target_original_extract_plato="12", target_final_extract_plato="4")
    saved = browser.post("/rezepte/develop/save/", json=recipe_data)
    recipe_id = saved.json["recipe_id"]
    url = f"/rezepte/develop/check/{recipe_id}/"
    valid = browser.post(url, json=recipe_data).json
    assert valid["valid"] and not valid["errors"]

    recipe_data["mash_water_l"] = "-1"
    recipe_data["target_final_extract_plato"] = "15"
    recipe_data["steps"][0]["additions"][0].update(amount="6", addition_after_minutes="75")
    recipe_data["steps"].append({"name": "Fortsetzung"})
    assert browser.post(f"/rezepte/develop/update/{recipe_id}/", json=recipe_data).status_code == 200
    check = browser.post(url, json=recipe_data).json
    assert not check["valid"]
    assert {(item["code"], item["path"]) for item in check["errors"]} == {
        ("SCHEMA_INVALID", "root.mash_water_l"),
        ("FINAL_EXTRACT_ABOVE_ORIGINAL", "root.target_final_extract_plato"),
        ("ADDITION_AFTER_END", "root.steps.0.additions.0.addition_after_minutes"),
        ("AMOUNT_EXCEEDED", "root.ingredients.0.amount"),
    }
    assert any(item["path"] == "root.steps.1.step_type" for item in check["warnings"])
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == recipe_data
    recipe_data.update(mash_water_l="20", target_final_extract_plato="4")
    recipe_data["steps"][0]["additions"][0].update(amount="5", addition_after_minutes="60")
    assert browser.post(url, json=recipe_data).json["valid"]
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"]["mash_water_l"] == "-1"


def test_existing_version_and_adaptation_after_migration(client, saved_recipe, recipe_data):
    old_version = saved_recipe.versions[0]
    old_version.mash_water_l = 20
    old_version.sparge_water_l = 10
    db.session.commit()
    recipe_id, version_id = saved_recipe.id, old_version.id

    RecipeDraft.__table__.drop(db.engine)
    migrate(db.engine)
    migrate(db.engine)
    db.session.expire_all()

    base = f"/api/v1/rezepte/{recipe_id}"
    legacy = client.get(base).json["versions"][0]
    assert "draft" not in legacy
    assert legacy["steps"][0]["additions"][0]["amount"] == "5.0000"
    system = client.post("/api/v1/hardware/systems", json={
        "name": "Testkessel", "equipment_profile": {"max_mash_l": "45", "max_kettle_l": "60", "max_brewing_water_l": "36"},
    })
    assert system.status_code == 201
    settings = {
        "version_id": version_id, "system_id": system.json["id"],
        "water_limit_l": "36",
    }
    result = client.post(base + "/adaptations/preview", json=settings)
    assert result.status_code == 200, result.json
    assert result.json["ingredients"][0]["amount"] == "6.0000"

    recipe_data["ingredients"][0].pop("amount")
    assert client.post(f"/api/v1/rezepte/update/{recipe_id}", json=recipe_data).status_code == 200
    result = client.post(base + "/adaptations/preview", json=settings)
    assert result.status_code == 400
    assert "Gesamtmenge fehlt" in result.json["error"]
    assert client.get(base).json["versions"][0]["draft"]["ingredients"] == recipe_data["ingredients"]
