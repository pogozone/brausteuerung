"""Registriert die Glossarseite und ihre statischen Dateien."""
from flask import Blueprint

blueprint = Blueprint('glossary', __name__, url_prefix='/glossary', template_folder='templates', static_folder='static')

from . import routes as routes
