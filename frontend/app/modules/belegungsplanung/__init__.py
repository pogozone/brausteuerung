"""Registriert das Frontend-Modul Belegungsplanung."""
from flask import Blueprint

blueprint = Blueprint(
    "belegungsplanung", __name__,
    url_prefix="/belegungsplanung",
    template_folder="templates",
    static_folder="static",
)

from . import routes as routes
