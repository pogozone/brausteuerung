"""Registriert das Frontend-Modul Steuerung."""
from flask import Blueprint

blueprint = Blueprint(
    "steuerung", __name__,
    url_prefix="/steuerung",
    template_folder="templates",
    static_folder="static",
)

from . import routes as routes
