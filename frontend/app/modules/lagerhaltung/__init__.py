"""Registriert das Frontend-Modul Lagerhaltung."""
from flask import Blueprint

blueprint = Blueprint(
    "lagerhaltung", __name__,
    url_prefix="/lagerhaltung",
    template_folder="templates",
    static_folder="static",
)

from . import routes as routes
