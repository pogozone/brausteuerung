"""Flask-Weboberfläche mit moduleigenen Jinja-Blueprints."""
from flask import Flask, redirect, url_for
from .config import Config

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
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

    @app.get("/")
    def index():
        return redirect(url_for("rezepte.index"))

    return app
