"""Chat-Streaming und Umwandlung durch Frontend und Backend zusammen prüfen."""
import pytest
from uuid import uuid4
from backend.app.modules.rezepte.application.brauknecht_client import BrauknechtClient
from backend.app.modules.rezepte.application.recipe_conversion import RecipeConversion


class Stream:
    """Simuliert ausschließlich den externen KI-Anbieter."""
    def iter_lines(self,**kwargs):
        yield b'data: {"choices":[{"delta":{"content":"Hallo Brauer"},"finish_reason":"stop"}]}'
        yield b'data: [DONE]'
    def close(self):pass


def test_editor_event_reaches_backend(front, http_backend):
    result = front.test_client().post("/rezepte/brauknecht/recipe/editor-event/",
        json={"workflow_id": str(uuid4()), "outcome": "accepted"})
    assert result.status_code == 200 and result.json["logged"] is True


def test_stream_through_both_apps(front,http_backend,role,monkeypatch):
    def open_stream(self, messages, *args, **kwargs):
        self.last_payload = {"messages": messages}
        return Stream()

    monkeypatch.setattr(BrauknechtClient, "open_stream", open_stream)
    result=front.test_client().post("/rezepte/brauknecht/",json={"messages":[{"role":"user","content":"Pils?"}]})
    assert result.status_code==200
    assert b"Hallo Brauer" in result.data and b"[DONE]" in result.data
    result.close()


def test_conversion_through_both_apps(front,http_backend,monkeypatch,recipe_data):
    monkeypatch.setattr(RecipeConversion,"convert",lambda *args, **kwargs: recipe_data)
    result=front.test_client().post("/rezepte/brauknecht/recipe/",json={"summary":"Pils"})
    assert result.status_code==200 and result.json["recipe"]["name"]=="Testpils"


def test_role_form_validation_is_displayed(front,http_backend):
    response=front.test_client().post("/rezepte/admin/role-system/",data={"name":"","content":""})
    assert response.status_code==200 and "erforderlich" in response.text


@pytest.mark.parametrize("path", ["/rezepte/develop/save/", "/rezepte/develop/update/1/", "/rezepte/develop/version/1/",
    "/rezepte/brauknecht/archive/", "/rezepte/brauknecht/recipe/"])
def test_bad_backend_json_is_reported(front,monkeypatch,response_factory,path):
    import requests
    monkeypatch.setattr(requests,"post",lambda *args,**kwargs:response_factory(raw=b"<html>Error</html>",status=500))
    result=front.test_client().post(path,json={"name":"Pils","summary":"Pils"})
    assert result.status_code==502


@pytest.mark.parametrize("path", ["/rezepte/develop/load/1/", "/rezepte/1/versionen/"])
def test_bad_backend_json_on_read(front,monkeypatch,response_factory,path):
    import requests
    monkeypatch.setattr(requests,"get",lambda *args,**kwargs:response_factory(raw=b"not-json"))
    assert front.test_client().get(path).status_code==502
