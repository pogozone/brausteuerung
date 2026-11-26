"""HTML-Seitenrouten; keine fachliche Backend-Logik."""
from flask import render_template
from . import blueprint

@blueprint.get("/")
def index():
    return render_template("belegungsplanung/index.html")
