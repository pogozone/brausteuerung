"""Registriert die Auswertungsseite als eigenständiges Frontend-Modul."""
from flask import Blueprint

blueprint = Blueprint("auswertungen", __name__, url_prefix="/auswertungen",
                      template_folder="templates", static_folder="static")
from . import routes as routes
