"""Registriert das Frontend-Modul Hardware."""
from flask import Blueprint

blueprint = Blueprint(
    "hardware", __name__,
    url_prefix="/hardware",
    template_folder="templates",
    static_folder="static",
)

from . import routes as routes
