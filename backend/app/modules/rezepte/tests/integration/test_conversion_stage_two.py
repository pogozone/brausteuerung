"""The two model calls can be inspected without creating a stored recipe."""
import json
from uuid import uuid4

from backend.database import db
from backend.app.modules.rezepte.application.brauknecht_client import BrauknechtClient
from backend.app.modules.rezepte.application.recipe_conversion import RecipeConversion
from backend.app.modules.rezepte.infrastructure.persistence.models import Recipe, RecipeVersion
from backend.app.modules.rezepte.api import brauknecht
from backend.app.modules.auswertungen.models import AITrace

BASE = "/api/v1/rezepte"


class Stream:
    def __init__(self, value):
        self.value = value
    def iter_lines(self, **kwargs):
        yield b"data: " + json.dumps({"choices": [{"delta": {"content": self.value},
            "finish_reason": "stop"}]}).encode()
        yield b"data: [DONE]"
    def close(self):
        pass


def test_summary_uses_full_history_and_conversion_receives_exact_summary(
        client, monkeypatch, recipe_data):
    captured = []
    def open_stream(self, messages, tools=None, operation="chat"):
        captured.append((operation, messages))
        self.last_payload = {"model": "test", "messages": messages,
                             "temperature": 0.4, "top_p": 0.8}
        return Stream("Vereinbart: Pale Ale" if operation == "summary"
                      else json.dumps(recipe_data))
    monkeypatch.setattr(BrauknechtClient, "open_stream", open_stream)
    workflow = str(uuid4())
    history = [{"role": "user", "content": "Erst Pils"},
               {"role": "assistant", "content": "Pils?"},
               {"role": "user", "content": "Korrektur: Pale Ale"},
               {"role": "assistant", "content": "Ein Pale Ale."},
               {"role": "user", "content": "Fasse den vereinbarten Stand zusammen."}]
    summary = client.post(BASE + "/brauknecht", json={"messages": history,
        "operation": "summary", "workflow_id": workflow, "rag_enabled": False,
        "tools_enabled": False, "role_enabled": False})
    assert summary.status_code == 200
    assert b"Vereinbart: Pale Ale" in summary.data
    assert [item["content"] for item in captured[0][1][-5:]] == [
        item["content"] for item in history]
    converted = client.post(BASE + "/brauknecht/recipe", json={
        "summary": "Vereinbart: Pale Ale", "role_enabled": False, "workflow_id": workflow})
    assert converted.status_code == 200
    assert converted.json["recipe"]["name"] == recipe_data["name"]
    assert converted.json["requests"][0]["payload"]["messages"] == captured[1][1]
    assert converted.json["workflow_id"] == workflow
    assert db.session.scalar(db.select(db.func.count(Recipe.id))) == 0
    assert db.session.scalar(db.select(db.func.count(RecipeVersion.id))) == 0


def test_schema_error_preserves_no_recipe(client, monkeypatch):
    monkeypatch.setattr(RecipeConversion, "_collect_response", staticmethod(
        lambda messages: '{"name":"Pils","description":"Ein untergäriges Bier mit Pilsner Malz.","mash_water_l":"nope"}'))
    response = client.post(BASE + "/brauknecht/recipe", json={"summary": "Pils"})
    assert response.status_code == 422
    assert "Schema" in response.json["error"]
    assert db.session.scalar(db.select(db.func.count(Recipe.id))) == 0


def test_style_and_description_survive_conversion(client, monkeypatch):
    monkeypatch.setattr(RecipeConversion, "_collect_response", staticmethod(
        lambda messages: json.dumps({"name": "Pilsprobe", "beer_style": "Hazy IPA",
                                     "ingredients": [{"name": "Pilsner", "position": 1,
                                                      "ingredient_type": "malt", "amount": "5", "unit": "kg"}]})))
    response = client.post(BASE + "/brauknecht/recipe", json={
        "summary": "Bierstil: German Pils\n5 kg Pilsner Malz."})
    assert response.status_code == 200
    assert response.json["recipe"]["beer_style"] == "5D German Pils"
    assert "Pilsner" in response.json["recipe"]["description"]
    assert response.json["warnings"] == []


def test_unrecognized_style_is_not_invented(client, monkeypatch):
    monkeypatch.setattr(RecipeConversion, "_collect_response", staticmethod(
        lambda messages: json.dumps({"name": "Experiment", "beer_style": "Space Pils",
                                     "description": "Ein Experiment mit unbekannter Stilzuordnung."})))
    response = client.post(BASE + "/brauknecht/recipe", json={"summary": "Experiment"})
    assert response.status_code == 200
    assert "beer_style" not in response.json["recipe"]
    assert response.json["warnings"]


def test_explicit_custom_style_is_preserved_instead_of_model_guess(client, monkeypatch):
    monkeypatch.setattr(RecipeConversion, "_collect_response", staticmethod(
        lambda messages: json.dumps({"name": "Honigbier", "beer_style": "German Pils",
                                     "description": "Ein Honigbier mit Akazienhonig und heller Schüttung."})))
    response = client.post(BASE + "/brauknecht/recipe", json={
        "summary": "Bierstil: Honigbier\nMit Akazienhonig."})
    assert response.status_code == 200
    assert response.json["recipe"]["beer_style"] == "Honigbier"
    assert "kein eindeutiger BJCP" in response.json["warnings"][0]


def test_editor_transfer_logs_outcome_without_saving_recipe(client):
    identifier = str(uuid4())
    assert client.post(BASE + "/brauknecht/recipe/editor-event", json={
        "workflow_id": identifier, "outcome": "accepted"}).status_code == 200
    trace = db.session.scalar(db.select(AITrace).where(AITrace.feature == "recipe_editor_transfer"))
    assert trace.status == "success"
    assert client.post(BASE + "/brauknecht/recipe/editor-event", json={
        "workflow_id": "invalid", "outcome": "accepted"}).status_code == 400
    assert db.session.scalar(db.select(db.func.count(Recipe.id))) == 0
