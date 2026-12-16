import json
import os
from pathlib import Path

from flask import Flask, redirect, url_for
from .config import Config
from .formatting import german_datetime, german_number
from .monitoring_session import register_monitoring_session

def create_app():
    app = Flask(__name__)
    app.json.ensure_ascii = False

    app.config["SHARED_DIR"] = (
        Path(__file__).resolve().parents[2] / "shared"
    )
    app.config["BREW_THEMES"] = json.loads(
        (app.config["SHARED_DIR"] / "themes.json").read_text(encoding="utf-8")
    )
    backend_api_url = os.getenv("BACKEND_API_URL")

    if not backend_api_url:
        raise RuntimeError("BACKEND_API_URL fehlt in der Konfiguration.")

    app.config["BACKEND_API_URL"] = backend_api_url.rstrip("/")

    app.config.from_object(Config)
    app.add_template_filter(german_datetime, "de_datetime")
    app.add_template_filter(german_number, "de_number")
    register_monitoring_session(app)
    from .modules.glossary import blueprint as glossary_blueprint
    app.register_blueprint(glossary_blueprint)
    from .modules.hardware import blueprint as hardware_blueprint
    app.register_blueprint(hardware_blueprint)
    from .modules.rezepte import blueprint as rezepte_blueprint
    app.register_blueprint(rezepte_blueprint)
    from .modules.steuerung import blueprint as steuerung_blueprint
    app.register_blueprint(steuerung_blueprint)
    from .modules.lagerhaltung import blueprint as lagerhaltung_blueprint
    app.register_blueprint(lagerhaltung_blueprint)
    from .modules.belegungsplanung import blueprint as belegungsplanung_blueprint
    app.register_blueprint(belegungsplanung_blueprint)
    from .modules.protokolle import blueprint as protokolle_blueprint
    app.register_blueprint(protokolle_blueprint)
    from .modules.benutzer import blueprint as benutzer_blueprint
    app.register_blueprint(benutzer_blueprint)

    from .modules.auswertungen import blueprint as auswertungen_blueprint
    app.register_blueprint(auswertungen_blueprint)

    from .navigation import load_navigation
    load_navigation(app)

    @app.get("/")
    def index():
        return redirect(url_for("rezepte.index"))

    return app
