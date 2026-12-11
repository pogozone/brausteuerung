"""Rezept-, Versions-, Rollen- und Archiv-API gegen echte temporäre Datenbank."""
from copy import deepcopy
from uuid import uuid4
import pytest
from sqlalchemy.exc import IntegrityError
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import Recipe, RecipeVersion, SystemRole
from backend.app.modules.rezepte.application.tools.recipe_tools import get_recipe, fields

BASE="/api/v1/rezepte"


def test_sampling_api_normalizes_valid_values_and_reports_invalid_value(client):
    url = BASE + "/admin/sampling"
    response = client.put(url, json={
        "chat": {"temperature": "1", "top_p": "1.0"},
        "conversion": {"temperature": "0.10", "top_p": "0.8"},
    })
    assert response.status_code == 200
    assert response.json["profiles"]["chat"]["temperature"] == "1.0"
    assert response.json["profiles"]["conversion"]["temperature"] == "0.1"

    invalid = client.put(url, json={
        "chat": {"temperature": "1.05", "top_p": "0.8"},
        "conversion": {"temperature": "0.2", "top_p": "1"},
    })
    assert invalid.status_code == 400
    assert "chat_temperature=1.05" in invalid.json["error"]
    assert invalid.json["fields"] == ["chat_temperature"]


def test_list_detail_update_versions(client,saved_recipe,recipe_data):
    recipe_id=saved_recipe.id
    assert client.get(BASE).json["recipes"][0]["id"]==recipe_id
    detail=client.get(f"{BASE}/{recipe_id}").json
    assert detail["versions"][0]["ingredients"][0]["amount"]=="5.0000"
    assert len(detail["versions"][0]["steps"][0]["additions"])==1
    recipe_data["name"]="Geändert"
    assert client.post(f"{BASE}/update/{recipe_id}",json=recipe_data).status_code==200
    result=client.post(f"{BASE}/{recipe_id}/versions",json=dict(recipe_data,steps=[]))
    assert result.status_code==201
    assert result.json["version_number"]==2
    assert result.json["version_name"]=="Geändert.2"
    assert get_recipe(recipe_id)["version"]["version_number"]==2
    assert get_recipe(recipe_id,1)["version"]["version_number"]==1
    assert "error" in get_recipe(recipe_id,999)
    assert "error" in get_recipe(9999)
    assert fields(saved_recipe)["created_at"]


@pytest.mark.parametrize("data", [None, [], {}, {"name": " "},
    {"name": "Pils", "ingredients": {}}, {"name": "Pils", "ingredients": [None]},
])
def test_add_rejects_invalid(client,data):
    assert client.post(BASE+"/add",json=data).status_code==400


def test_add_optional_volume_duplicate_and_ingredients(client,recipe_data):
    result=client.post(BASE+"/add",json=recipe_data)
    assert result.status_code==201
    assert result.json["batch_volume_l"] is None
    assert client.post(BASE+"/add",json=recipe_data).status_code==201
    detail=client.get(f"{BASE}/{result.json['recipe_id']}").json
    assert detail["versions"][0]["ingredients"][0]["name"]=="Pilsner"


@pytest.mark.parametrize("data", [None,{}, {"ingredients":[],"steps":[]},
    {"name":"x","ingredients":[],"steps":{},}])
def test_update_invalid(client,saved_recipe,data):
    assert client.post(f"{BASE}/update/{saved_recipe.id}",json=data).status_code==400


def test_update_conflicts_and_missing_versions(client,saved_recipe,recipe_data):
    assert client.get(BASE+"/99999").status_code==404
    assert client.post(BASE+"/update/99999",json=recipe_data).status_code==404
    other=Recipe(name="Duplikat")
    db.session.add(other);db.session.commit()
    assert client.post(f"{BASE}/update/{other.id}",json=recipe_data).status_code==409
    data=deepcopy(recipe_data);data["name"]="Duplikat"
    assert client.post(f"{BASE}/update/{saved_recipe.id}",json=data).status_code==200
    saved_recipe.versions[0].status="released";db.session.commit()
    assert client.post(f"{BASE}/update/{saved_recipe.id}",json=recipe_data).status_code==409


@pytest.mark.parametrize("data,status", [(None,400),({},400),
    ({"ingredients":[],"steps":[],"base_version_number":True},400),
    ({"ingredients":[],"steps":[],"base_version_number":999},404)])
def test_version_invalid(client,saved_recipe,data,status):
    assert client.post(f"{BASE}/{saved_recipe.id}/versions",json=data).status_code==status


def test_named_version_and_missing_recipe(client,saved_recipe,recipe_data):
    recipe_data["version_name"]="Hopfenexperiment"
    result=client.post(f"{BASE}/{saved_recipe.id}/versions",json=dict(recipe_data,steps=[]))
    assert result.status_code==201 and result.json["version_name"]=="Hopfenexperiment"
    assert client.post(BASE+"/99999/versions",json=recipe_data).status_code==404


def test_model_representations_and_constraints(saved_recipe):
    version=saved_recipe.versions[0];ingredient=version.ingredients[0];step=version.steps[0]
    for item in (saved_recipe,version,ingredient,step,step.additions[0]):assert repr(item).startswith("<")
    assert version.created_at.tzinfo is None
    db.session.add(Recipe(name=saved_recipe.name))
    with pytest.raises(IntegrityError):db.session.commit()
    db.session.rollback()
    step.additions[0].recipe_version_id=999
    with pytest.raises(IntegrityError):db.session.commit()
    db.session.rollback()


def test_role_lifecycle_and_single_active(client,role):
    url=BASE+"/role-system"
    assert client.get(url+"/active").json["content"]==role.content
    assert client.post(url,json={"name":"Zweite","content":"Andere Rolle"}).status_code==200
    roles=client.get(url).json["roles"]
    second=next(r for r in roles if r["name"]=="Zweite")
    assert client.post(url,json={"id":second["id"],"action":"activate"}).status_code==200
    assert sum(r["active"] for r in client.get(url).json["roles"])==1
    assert client.post(url,json={"id":second["id"],"action":"deactivate"}).status_code==200
    assert client.post(url,json={"id":second["id"],"action":"delete"}).status_code==200
    assert client.post(url,json={"name":"Testrolle","content":"duplicate"}).status_code==409


@pytest.mark.parametrize("data,status", [(None,400),({"action":"bad"},400),
    ({"id":"1"},400),({"id":99999},404),({"action":"delete"},400),({"name":"","content":""},400)])
def test_role_invalid(client,data,status):
    assert client.post(BASE+"/role-system",json=data).status_code==status


def test_archive_roundtrip_and_idempotence(client):
    messages=[{"role":"system","content":"Brauhelfer"},{"role":"user","content":" Pils bitte "}]
    payload={"conversation_id":str(uuid4()),"messages":messages,"last_response":"Rezept",
             "tools_enabled":True,"tool_runs":[{"messages":messages,"response":"Rezept","events":[]}]}
    first=client.post(BASE+"/brauknecht/archive",json=payload)
    assert first.status_code==201
    second=client.post(BASE+"/brauknecht/archive",json=payload)
    assert second.status_code==200 and second.json["archive_id"]==first.json["archive_id"]
    assert len(client.get(BASE+"/brauknecht/chats").json["chats"])==1
    data=client.get(BASE+f"/brauknecht/chats/{first.json['archive_id']}").json
    assert data["messages"][-1]=={"role":"assistant","content":"Rezept"}
    assert data["tool_runs"][0]["response"]=="Rezept"
    assert client.get(BASE+"/brauknecht/chats/99999").status_code==404


@pytest.mark.parametrize("change", [{"conversation_id":"bad"},{"tools_enabled":"true"},
    {"last_response":""},{"messages":[]},{"tool_runs":{}},
    {"tool_runs":[{"messages":[{"role":"user","content":"andere Frage"}],"response":"x"}]}])
def test_archive_invalid(client,change):
    data={"conversation_id":str(uuid4()),"messages":[{"role":"user","content":"x"}],"last_response":"y"}
    data.update(change)
    assert client.post(BASE+"/brauknecht/archive",json=data).status_code==400


def test_add_must_preserve_complete_recipe(client,recipe_data):
    result=client.post(BASE+"/add",json=recipe_data)
    detail=client.get(BASE+f"/{result.json['recipe_id']}").json
    assert len(detail["versions"][0]["steps"])==len(recipe_data["steps"])


@pytest.mark.known_bug
@pytest.mark.xfail(strict=True, reason="BUG-R02: delete_recipe fehlt der Parameter recipe_id und archiviert nicht")
def test_archive_endpoint_must_mark_recipe(client,saved_recipe):
    result=client.post(BASE+f"/delete/{saved_recipe.id}")
    assert result.status_code==200
    db.session.expire_all()
    assert db.session.get(Recipe,saved_recipe.id).archived is True


def test_default_role_without_database_role(client):
    result=client.get(BASE+"/role-system/active")
    assert result.status_code==200 and result.json["role"]=="system"


def test_new_version_preserves_steps_and_additions(client,saved_recipe,recipe_data):
    result=client.post(f"{BASE}/{saved_recipe.id}/versions",json=recipe_data)
    assert result.status_code==201
    assert len(client.get(f"{BASE}/{saved_recipe.id}").json["versions"][-1]["steps"])==1


@pytest.mark.known_bug
@pytest.mark.xfail(strict=True, reason="BUG-R02: Handler ist noch ein Platzhalter und archiviert keinen Datensatz")
def test_archive_handler_changes_state(app,saved_recipe):
    """Prüft auch den Handlerkörper unabhängig vom fehlerhaften URL-Parameter."""
    from backend.app.modules.rezepte.api.routes import delete_recipe
    with app.test_request_context(f"{BASE}/delete/{saved_recipe.id}",method="POST"):
        delete_recipe()
    db.session.expire_all()
    assert db.session.get(Recipe,saved_recipe.id).archived is True
