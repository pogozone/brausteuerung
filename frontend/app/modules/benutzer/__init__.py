"""Registriert das Frontend-Modul Benutzer."""
from flask import Blueprint

blueprint = Blueprint(
    "benutzer", __name__,
    url_prefix="/benutzer",
    template_folder="templates",
    static_folder="static",
)

from . import routes as routes
