"""Echte Frontendseiten und Backendrouten über einen transportierten Testclient."""
import pytest
from uuid import uuid4
from backend.database import db


@pytest.mark.parametrize("path", ["/", "/rezepte/", "/rezepte/develop/",
    "/rezepte/develop/vergleich/", "/rezepte/chats/", "/rezepte/admin/role-system/", "/rezepte/form-schema/"])
def test_pages(front,http_backend,path):
    response=front.test_client().get(path)
    assert response.status_code in (200,302)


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


@pytest.mark.known_bug
@pytest.mark.xfail(strict=True, reason="BUG-F01: Template rezepte/archive.html fehlt")
def test_archive_page_exists(front):
    assert front.test_client().get("/rezepte/1/archivieren/").status_code==200
