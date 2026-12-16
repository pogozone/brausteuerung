import os
import json
from pathlib import Path

from flask import Flask
from sqlalchemy import inspect

from backend.database import db
from .core.ai_logging import configure_ai_logging
from .modules.rezepte.api.routes import rezepte_api
from .modules.rezepte.infrastructure.persistence.migrations.role_theme import migrate as migrate_role_theme
from .modules.rezepte.infrastructure.persistence.migrations.draft_storage import migrate
from .modules.rezepte.infrastructure.persistence.migrations.optimization import migrate as migrate_optimization
from .modules.hardware.infrastructure.persistence.migrations.brewing_water import migrate as migrate_brewing_water
from .modules.hardware.api.routes import hardware_api
from .modules.glossary.routes import api as glossary_api
from .modules.auswertungen.routes import blueprint as auswertungen_api


def create_app() -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False

    app.config["SHARED_DIR"] = (
        Path(__file__).resolve().parents[2] / "shared"
    )
    app.config["BREW_THEMES"] = json.loads(
        (app.config["SHARED_DIR"] / "themes.json").read_text(encoding="utf-8")
    )

    app.url_map.strict_slashes = False

    instance_path = app.instance_path
    if instance_path is None:
        raise RuntimeError("Das Flask-Instance-Verzeichnis fehlt.")

    Path(instance_path).mkdir(parents=True, exist_ok=True)
    configure_ai_logging(instance_path)

    database_uri = os.getenv("SQLALCHEMY_DATABASE_URI")
    if not database_uri:
        raise RuntimeError("SQLALCHEMY_DATABASE_URI fehlt.")

    app.config["SQLALCHEMY_DATABASE_URI"] = database_uri
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"json_serializer": lambda value: json.dumps(value, ensure_ascii=False)}
    db.init_app(app)

    with app.app_context():
        engine = db.engine
        migrate_brewing_water(engine)
        migrate_role_theme(engine)
        if inspect(engine).has_table("recipe_versions"):
            migrate_optimization(engine)
        database = engine.url.database
        if (
            engine.dialect.name == "sqlite"
            and database
            and Path(database).is_file()
            and inspect(engine).has_table("recipe_versions")
        ):
            migrate(engine)

    app.register_blueprint(rezepte_api)
    app.register_blueprint(hardware_api)
    app.register_blueprint(glossary_api)
    app.register_blueprint(auswertungen_api)

    @app.get("/")
    def index():
        return {
            "name": "Brausteuerung Backend",
            "api": "/api/v1",
        }

    return app
