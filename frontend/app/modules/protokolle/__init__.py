"""Registriert das Frontend-Modul Protokolle."""
from flask import Blueprint

blueprint = Blueprint(
    "protokolle", __name__,
    url_prefix="/protokolle",
    template_folder="templates",
    static_folder="static",
)

from . import routes as routes
