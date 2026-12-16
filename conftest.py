"""Gemeinsame Test-Fixtures; ausschließlich temporäre Daten und gesperrtes Netzwerk."""
import copy
import json
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
import pytest
import requests
from PIL import Image
from sqlalchemy import event

ROOT = Path(__file__).resolve().parent


def pytest_collection_modifyitems(items):
    """Ordnet Tests nach Verzeichnis automatisch ihrer Testart zu."""
    for item in items:
        kind = "unit" if "unit" in item.path.parts else "integration"
        item.add_marker(getattr(pytest.mark, kind))


@pytest.fixture
def app(tmp_path, monkeypatch):
    """Erstellt eine echte Backend-App mit eigener SQLite-Datei und Fremdschlüsseln."""
    monkeypatch.setenv("SQLALCHEMY_DATABASE_URI", "sqlite:///" + str(tmp_path / "test.db"))
    monkeypatch.setenv("BACKEND_API_URL", "http://backend.test/api/v1")
    monkeypatch.setenv("HARDWARE_DOCUMENT_DIR", str(tmp_path / "documents"))
    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    monkeypatch.setenv("AI_MODEL", "openai/test-model")
    monkeypatch.setenv("AI_IMAGE_MODEL", "test-image-model")
    monkeypatch.setenv("OPEN_ROUTER_API_KEY", "test-key-not-real")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("AI_USD_TO_EUR", "0.9")
    from backend.app import create_app
    from backend.database import db
    application = create_app()
    application.config.update(TESTING=True)
    with application.app_context():
        def foreign_keys(connection, _, proxy):
            connection.execute("PRAGMA foreign_keys=ON")
        event.listen(db.engine, "checkout", foreign_keys)
        db.create_all()
        yield application
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    """Liefert den echten Flask-Testclient des Backends."""
    return app.test_client()


@pytest.fixture
def front(app):
    """Erstellt das Frontend mit denselben gemeinsamen Definitionen."""
    from frontend.app import create_app
    application = create_app()
    application.config.update(TESTING=True, BACKEND_API_URL="http://backend.test/api/v1")
    return application


@pytest.fixture
def schema_app():
    """Stellt für reine Schema-Prüfungen nur die Flask-Konfiguration bereit."""
    from flask import Flask
    application = Flask("schema-tests")
    application.config["SHARED_DIR"] = ROOT / "shared"
    with application.app_context():
        yield application


@pytest.fixture
def recipe_data():
    """Liefert einen vollständigen Entwurf mit unabhängigen Zutaten und Zugaben."""
    return {
        "name": "Testpils", "version_name": "Testpils Entwurf",
        "ingredients": [{"position": 1, "ingredient_type": "malt", "name": "Pilsner",
                         "amount": "5", "unit": "kg"}],
        "steps": [{"position": 1, "name": "Maischen", "step_type": "mash",
                   "duration_minutes": "60", "completion_type": "duration",
                   "additions": [{"position": 1, "ingredient_position": 1,
                                  "amount": "5", "addition_after_minutes": "0"}]}],
    }


@pytest.fixture
def saved_recipe(app, recipe_data):
    """Speichert einen vollständigen Rezeptgraphen direkt über die Modelle."""
    from backend.database import db
    from backend.app.modules.rezepte.infrastructure.persistence.models import Recipe, RecipeVersion
    from backend.app.modules.rezepte.application.rezept_service import RecipeService
    recipe = Recipe(name=recipe_data["name"])
    version = RecipeVersion(name=recipe_data["version_name"], version_number=1, status="draft")
    recipe.versions.append(version)
    ingredients = RecipeService._ingredients(recipe_data["ingredients"])
    version.ingredients.extend(ingredients.values())
    version.steps.extend(RecipeService._steps(recipe_data["steps"], ingredients))
    db.session.add(recipe)
    db.session.commit()
    return recipe


@pytest.fixture
def role(app):
    """Legt eine aktive Testrolle an; lädt keine lokalen Systemprompts."""
    from backend.database import db
    from backend.app.modules.rezepte.infrastructure.persistence.models import SystemRole
    role = SystemRole(name="Testrolle", content="Antworte nachvollziehbar.", active=True, active_slot=1)
    db.session.add(role)
    db.session.commit()
    return role


@pytest.fixture
def png():
    """Erzeugt ein kleines echtes PNG für Upload- und Bildtests."""
    stream = BytesIO()
    Image.new("RGB", (200, 200), "white").save(stream, format="PNG")
    return stream.getvalue()


@pytest.fixture
def response_factory():
    """Erstellt requests.Response-Objekte ohne Netzverbindung."""
    def make(data=None, status=200, raw=None, headers=None):
        response = requests.Response()
        response.status_code = status
        response._content = raw if raw is not None else json.dumps(data).encode()
        response._content_consumed = True
        response.url = "http://backend.test/test"
        response.encoding = "utf-8"
        response.headers.update(headers or {"Content-Type": "application/json"})
        return response
    return make


@pytest.fixture
def http_backend(client, monkeypatch):
    """Verbindet Frontend-HTTP mit echter Backend-Route und echter temporärer DB."""
    calls = []
    def send(session, method, url, **kwargs):
        parsed = urlsplit(url)
        if parsed.hostname != "backend.test":
            raise AssertionError("Externer HTTP-Aufruf im Test: " + url)
        calls.append((method.upper(), parsed.path, kwargs))
        params = kwargs.get("params")
        data = kwargs.get("data")
        if kwargs.get("files"):
            data = dict(data or {})
            for name, file in kwargs["files"].items():
                filename, stream, *mime = file
                contents = stream.read() if hasattr(stream, "read") else stream
                data[name] = (BytesIO(contents), filename, mime[0] if mime else "application/octet-stream")
        result = client.open(parsed.path, method=method, query_string=params,
                             json=kwargs.get("json"), data=data,
                             headers=kwargs.get("headers"))
        response = requests.Response()
        response.status_code = result.status_code
        response.headers.update(result.headers)
        response._content = result.get_data()
        response._content_consumed = True
        response.url = url
        response.encoding = "utf-8"
        result.close()
        return response
    monkeypatch.setattr(requests.sessions.Session, "request", send)
    return calls
