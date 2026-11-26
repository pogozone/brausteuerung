"""Registriert das Frontend-Modul Rezepte."""
from flask import Blueprint

blueprint = Blueprint(
    "rezepte", __name__,
    url_prefix="/rezepte",
    template_folder="templates",
    static_folder="static",
)

from . import routes
