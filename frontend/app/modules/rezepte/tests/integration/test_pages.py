"""Echte Frontendseiten und Backendrouten über einen transportierten Testclient."""
import pytest
from uuid import uuid4
from pathlib import Path
from backend.database import db


@pytest.mark.parametrize("path", ["/", "/rezepte/", "/rezepte/develop/",
    "/rezepte/develop/vergleich/", "/rezepte/chats/", "/rezepte/admin/role-system/", "/rezepte/form-schema/"])
def test_pages(front,http_backend,path):
    response=front.test_client().get(path)
    assert response.status_code in (200,302)


def test_recipe_candidates_endpoint_is_registered_and_develop_page_renders(front, http_backend, monkeypatch):
    from flask import url_for
    with front.test_request_context():
        assert url_for("rezepte.recipe_candidates") == "/rezepte/brauknecht/recipes/"
    page = front.test_client().get("/rezepte/develop/")
    assert page.status_code == 200
    assert 'data-recipes-url="/rezepte/brauknecht/recipes/"' in page.text
    assert 'data-tools-enabled' in page.text
    assert 'data-convert' in page.text
    assert 'data-event-url="/rezepte/brauknecht/recipe/editor-event/"' in page.text
    assert 'data-summarize' not in page.text
    assert 'data-view="split"' in page.text
    assert 'data-editor-save' in page.text


def test_detail_editor_and_versions(front,http_backend,saved_recipe,recipe_data):
    client=front.test_client();identifier=saved_recipe.id
    assert client.get(f"/rezepte/{identifier}/").status_code==200
    redirect=client.get(f"/rezepte/{identifier}/bearbeiten/")
    assert redirect.status_code==302 and "recipe_id=" in redirect.location
    loaded=client.get(f"/rezepte/develop/load/{identifier}/")
    assert loaded.status_code==200
    assert loaded.json["recipe"]["steps"][0]["additions"][0]["ingredient_position"]==1
    assert "id" not in loaded.json["recipe"]["ingredients"][0]
    assert client.get(f"/rezepte/{identifier}/versionen/").status_code==200
    assert client.post(f"/rezepte/develop/update/{identifier}/",json=recipe_data).status_code==200
    assert client.post(f"/rezepte/develop/version/{identifier}/",json=dict(recipe_data,steps=[])).status_code==201
    assert len(client.get(f"/rezepte/{identifier}/versionen/").json["versions"])==2
    assert client.post("/rezepte/develop/save/",json=dict(recipe_data,name="Neu")).status_code==201


@pytest.mark.parametrize("path", ["/rezepte/99999/", "/rezepte/develop/load/99999/", "/rezepte/99999/versionen/"])
def test_missing_recipe(front,http_backend,path):
    assert front.test_client().get(path).status_code==404


@pytest.mark.parametrize("path", ["/rezepte/develop/save/", "/rezepte/develop/update/1/", "/rezepte/develop/version/1/",
    "/rezepte/brauknecht/", "/rezepte/brauknecht/archive/", "/rezepte/brauknecht/recipe/"])
@pytest.mark.parametrize("data", [None, []])
def test_invalid_json_proxies(front,path,data):
    assert front.test_client().post(path,json=data).status_code==400


def test_role_forms_and_chat_archive(front,http_backend):
    client=front.test_client()
    result=client.post("/rezepte/admin/role-system/",data={"name":"Test","content":"Brauhelfer"})
    assert result.status_code==303
    assert client.get("/rezepte/admin/role-system/?edit=99999").status_code==404
    messages=[{"role":"user","content":"Brauen?"}]
    result=client.post("/rezepte/brauknecht/archive/",json={"conversation_id":str(uuid4()),"messages":messages,"last_response":"Ja"})
    assert result.status_code==201
    assert client.get(f"/rezepte/chats/{result.json['archive_id']}/").status_code==200
    assert client.get("/rezepte/chats/99999/").status_code==404


@pytest.mark.parametrize("path", ["/rezepte/", "/rezepte/chats/", "/rezepte/develop/load/1/", "/rezepte/1/versionen/", "/rezepte/admin/role-system/"])
def test_backend_unreachable(front,monkeypatch,path):
    import requests
    def fail(*args,**kwargs):raise requests.ConnectionError("offline")
    monkeypatch.setattr(requests.sessions.Session,"request",fail)
    assert front.test_client().get(path).status_code==502


@pytest.mark.parametrize("path", ["/rezepte/develop/save/", "/rezepte/develop/update/1/", "/rezepte/develop/version/1/",
    "/rezepte/brauknecht/archive/", "/rezepte/brauknecht/recipe/"])
def test_post_backend_unreachable(front,monkeypatch,path,recipe_data):
    import requests
    def fail(*args,**kwargs):raise requests.ConnectionError("offline")
    monkeypatch.setattr(requests.sessions.Session,"request",fail)
    data=dict(recipe_data,summary="Pils")
    assert front.test_client().post(path,json=data).status_code==502


def test_editor_rejects_missing_versions(front,monkeypatch,response_factory):
    import requests
    monkeypatch.setattr(requests,"get",lambda *args,**kwargs:response_factory({"id":1,"name":"x","versions":[]}))
    assert front.test_client().get("/rezepte/develop/load/1/").status_code==422


def test_archive_page_exists(front, http_backend, saved_recipe):
    web = front.test_client()
    path = f"/rezepte/{saved_recipe.id}/archivieren/"
    page = web.get(path)
    assert page.status_code == 200 and saved_recipe.display_name in page.text
    assert web.post(path).status_code == 400
    assert not saved_recipe.archived
    assert web.post(path, data={"confirm":"yes"}).status_code == 303
    db.session.refresh(saved_recipe)
    assert saved_recipe.archived and saved_recipe.versions
    assert saved_recipe.display_name not in web.get("/rezepte/").text
    assert web.get("/rezepte/99999/archivieren/").status_code == 404


def test_sampling_sliders_load_and_save_independent_profiles(front, http_backend):
    client = front.test_client()
    page = client.get("/rezepte/admin/sampling/")
    assert page.status_code == 200
    assert 'type="range"' in page.text
    assert 'id="chat_temperature"' in page.text
    assert 'id="chat_top_p"' in page.text
    assert 'id="conversion_temperature"' in page.text
    assert 'id="conversion_top_p"' in page.text
    assert 'value="0.7"' in page.text
    assert 'value="0.2"' in page.text
    assert 'step="0.1"' in page.text

    response = client.post("/rezepte/admin/sampling/", data={
        "chat_temperature": "0.4",
        "chat_top_p": "0.8",
        "conversion_temperature": "0.3",
        "conversion_top_p": "0.6",
    })
    assert response.status_code == 303

    page = client.get("/rezepte/admin/sampling/")
    assert 'id="chat_temperature"'.encode() in page.data
    assert 'value="0.4"' in page.text
    assert 'value="0.8"' in page.text
    assert 'value="0.3"' in page.text
    assert 'value="0.6"' in page.text
    assert 'data-sampling-output="chat_temperature"' in page.text
    assert 'data-sampling-output="conversion_top_p"' in page.text

def test_sampling_invalid_value_reports_field_and_entered_value(front, http_backend):
    response = front.test_client().post("/rezepte/admin/sampling/", data={
        "chat_temperature": "1.05",
        "chat_top_p": "1",
        "conversion_temperature": "0.2",
        "conversion_top_p": "1.0",
    })
    assert response.status_code == 400
    assert "chat_temperature=1.05" in response.text
    assert 'data-fields="chat_temperature"' in response.text
    assert 'value="1.05"' in response.text


def test_sampling_sliders_update_output_immediately():
    from nodejs_wheel.executable import call_node
    script_path = (
        Path(__file__).resolve().parents[2]
        / "static"
        / "js"
        / "sampling.js"
    )
    node_script = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
const range = {
    id: "chat_temperature",
    value: "0.7",
    listeners: {},
    addEventListener(name, callback) { this.listeners[name] = callback; },
};
const output = {textContent: ""};
const document = {
    readyState: "complete",
    querySelector(selector) {
        return selector.includes("chat_temperature") ? output : null;
    },
    querySelectorAll() { return [range]; },
    addEventListener() {},
};
const window = {};
vm.runInNewContext(source, {document, window});
window.SamplingSliders.initialize(document);
range.value = "0.4";
range.listeners.input();
if (output.textContent !== "0.4") throw new Error("Live-Anzeige wurde nicht aktualisiert");
"""
    result = call_node(
        "-e", node_script, str(script_path),
        return_completed_process=True,
        timeout=20,
        encoding="utf-8",
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
