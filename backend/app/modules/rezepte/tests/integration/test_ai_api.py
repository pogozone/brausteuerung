"""API-Fehler und Statuscodes ohne kostenpflichtige KI-Anfragen."""
import pytest
import requests
from backend.app.modules.rezepte.application.brauknecht_controller import BrauknechtController
from backend.app.modules.rezepte.application.recipe_conversion import RecipeConversion, ConversionError

BASE="/api/v1/rezepte/brauknecht"


@pytest.mark.parametrize("data", [None,[],{}, {"tools_enabled":"true"}, {"messages":[None]},
    {"messages":[{"role":"system","content":"x"}]}, {"messages":[{"role":"user","content":""}]},
    {"messages":[{"role":"assistant","content":"x"}]}])
def test_chat_invalid_inputs(client,data):
    assert client.post(BASE,json=data).status_code==400


@pytest.mark.parametrize("error,status", [(ValueError("config"),503),(requests.Timeout("offline"),502)])
def test_chat_open_failure(client,role,monkeypatch,error,status):
    def fail(*args):raise error
    monkeypatch.setattr(BrauknechtController,"open_stream",fail)
    assert client.post(BASE,json={"messages":[{"role":"user","content":"Pils"}]}).status_code==status


def test_chat_provider_http_error(client,role,monkeypatch,response_factory):
    error=requests.HTTPError(response=response_factory({"error":{"message":"blocked"}},404))
    def fail(*args):raise error
    monkeypatch.setattr(BrauknechtController,"open_stream",fail)
    response=client.post(BASE,json={"messages":[{"role":"user","content":"Pils"}]})
    assert response.status_code==502 and response.json["provider_status"]==404
    assert response.json["error"]=="blocked"


@pytest.mark.parametrize("error,status", [(ConversionError("bad recipe"),422),
    (ValueError("configuration"),503),(requests.Timeout("offline"),502)])
def test_conversion_api_errors(client,monkeypatch,error,status):
    def fail(*args,**kwargs):raise error
    monkeypatch.setattr(RecipeConversion,"convert",fail)
    assert client.post(BASE+"/recipe",json={"summary":"Pils"}).status_code==status


def test_conversion_api_success_and_missing_summary(client,recipe_data,monkeypatch):
    monkeypatch.setattr(RecipeConversion,"convert",lambda *args,**kwargs:recipe_data)
    assert client.post(BASE+"/recipe",json={"summary":"Pils"}).json["recipe"]["name"]=="Testpils"
    assert client.post(BASE+"/recipe",json={"summary":""}).status_code==400
