def test_adaptation_page_and_editor_link(front, http_backend, client, recipe_data):
    recipe_data.update(mash_water_l="20", sparge_water_l="10")
    created = client.post("/api/v1/rezepte/add", json=recipe_data).json
    system = client.post("/api/v1/hardware/systems", json={"name": "Testanlage", "equipment_profile": {
        "max_brewing_water_l": "60", "max_mash_l": "45", "max_kettle_l": "50"}}).json
    recipe_id = created["recipe_id"]
    browser = front.test_client()
    page = browser.get(f"/rezepte/{recipe_id}/anpassen/")
    assert page.status_code == 200
    assert b'data-water="60.000"' in page.data
    assert b'id="source-mash"' in page.data and b'data-mash="20"' in page.data
    assert b'id="source-sparge"' in page.data and b'data-sparge="10"' in page.data
    assert b'id="calculate-adaptation"' in page.data and b'type="button"' in page.data
    assert b'adapt.js?v=3-2' in page.data
    assert browser.get('/rezepte/static/js/adapt.js?v=3-2').status_code == 200
    assert "Als Rezeptversion übernehmen" in page.text
    args = {"version_id": created["version_id"], "system_id": system["id"]}
    preview = browser.post(f"/rezepte/{recipe_id}/adaptations/preview", json=args).json
    assert preview["brauwasser_gesamt_l"] == "60.000"
    result = browser.post(f"/rezepte/{recipe_id}/adaptations/versions", json={**args,
        "source_fingerprint": preview["source_fingerprint"], "water_limit_l": "60", "preview": preview})
    assert result.status_code == 201
    detail = browser.get(f"/rezepte/{recipe_id}/")
    assert "Optimiert für Testanlage" in detail.text
    editor = browser.get(f"/rezepte/develop/load/{recipe_id}/")
    assert editor.json["version_number"] == 2
    assert editor.json["recipe"]["mash_water_l"] == "40.000"
