"""Prüft, dass neue und bearbeitete Rezepte ihre Schritte behalten."""
import tempfile
from pathlib import Path

from backend.app import create_app
from backend.database import db


def test_create_and_update_persist_steps(monkeypatch):
    """Speichert Schritte samt Zugaben und liest sie nach jedem Commit erneut."""
    with tempfile.TemporaryDirectory() as folder:
        monkeypatch.setenv("SQLALCHEMY_DATABASE_URI", f"sqlite:///{Path(folder) / 'recipes.db'}")
        app = create_app()
        app.testing = True
        with app.app_context():
            db.create_all()
            client = app.test_client()
            recipe = {
                "name": "Schritt-Test", "version_name": "Erste Version",
                "mash_water_l": "20", "sparge_water_l": "10",
                "ingredients": [{"position": 1, "ingredient_type": "malt", "name": "Pilsner",
                                 "amount": "4", "unit": "kg"}],
                "steps": [{"position": 1, "name": "Maischen", "step_type": "mash",
                           "duration_minutes": "60", "completion_type": "duration",
                           "additions": [{"position": 1, "ingredient_position": 1, "amount": "4"}]}],
            }
            created = client.post("/api/v1/rezepte/add", json=recipe)
            assert created.status_code == 201, created.json
            recipe_id = created.json["recipe_id"]
            detail = client.get(f"/api/v1/rezepte/{recipe_id}").json
            assert detail["versions"][0]["steps"][0]["name"] == "Maischen"
            assert len(detail["versions"][0]["steps"][0]["additions"]) == 1

            recipe["steps"][0]["name"] = "Einmaischen"
            updated = client.post(f"/api/v1/rezepte/update/{recipe_id}", json=recipe)
            assert updated.status_code == 200, updated.json
            detail = client.get(f"/api/v1/rezepte/{recipe_id}").json
            assert detail["versions"][0]["steps"][0]["name"] == "Einmaischen"
            assert len(detail["versions"][0]["steps"][0]["additions"]) == 1
