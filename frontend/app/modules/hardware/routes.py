"""Seitenrouten und JSON-Proxy für Brauanlagen und Komponenten."""
from flask import abort, render_template, request, Response, current_app
import requests
from . import blueprint
from .api.client import call


def get_system(system_id):
    """Lädt eine Brauanlage über die Hardware-API oder meldet einen Fehler."""
    data, status = call("GET", "/systems")
    if status != 200:
        abort(status)
    return next((item for item in data["systems"] if item["id"] == system_id), None)


@blueprint.get("/")
def index():
    """Zeigt die Liste vorhandener Brauanlagen."""
    data, status = call("GET", "/systems")
    if status != 200:
        abort(status)
    return render_template("hardware/list.html", systems=data["systems"])


@blueprint.get("/<int:system_id>/")
def detail(system_id):
    """Zeigt die technischen Daten einer Brauanlage und ihrer Komponenten."""
    system = get_system(system_id)
    if system is None:
        abort(404)
    return render_template("hardware/detail.html", system=system)


@blueprint.get("/erstellen/")
def create():
    """Öffnet eine leere Eingabemaske."""
    return render_template("hardware/index.html", system_id=None)


@blueprint.get("/<int:system_id>/bearbeiten/")
def edit(system_id):
    """Öffnet die Eingabemaske für eine vorhandene Brauanlage."""
    if get_system(system_id) is None:
        abort(404)
    return render_template("hardware/index.html", system_id=system_id)


@blueprint.get("/admin/")
def admin():
    """Zeigt die derzeit noch unbelegte Admin-Seite."""
    return render_template("hardware/admin.html")


@blueprint.post("/api/systems/<int:system_id>/documents")
def upload_document(system_id):
    """Leitet einen Datei-Upload an das Backend weiter."""
    file = request.files.get("file")
    if file is None:
        return {"error": "Datei fehlt."}, 400
    try:
        response = requests.post(current_app.config["BACKEND_API_URL"] + f"/hardware/systems/{system_id}/documents",
                                 files={"file": (file.filename, file.stream, file.mimetype)}, timeout=60)
        return response.json(), response.status_code
    except (requests.RequestException, ValueError) as exc:
        return {"error": f"Backend nicht erreichbar: {exc}"}, 502


@blueprint.post("/api/components/<int:component_id>/image")
def upload_component_image(component_id):
    """Leitet einen Komponentenbild-Upload an das Backend weiter."""
    file = request.files.get("file")
    if file is None:
        return {"error": "Bilddatei fehlt."}, 400
    try:
        response = requests.post(current_app.config["BACKEND_API_URL"] + f"/hardware/components/{component_id}/image",
                                 files={"file": (file.filename, file.stream, file.mimetype)}, timeout=60)
        return response.json(), response.status_code
    except (requests.RequestException, ValueError) as exc:
        return {"error": f"Backend nicht erreichbar: {exc}"}, 502


@blueprint.get("/component-images/<int:image_id>")
def component_image(image_id):
    """Zeigt ein Bild einer gespeicherten Komponente."""
    try:
        response = requests.get(current_app.config["BACKEND_API_URL"] + f"/hardware/component-images/{image_id}", timeout=30)
        if response.status_code != 200:
            abort(response.status_code)
        return Response(response.content, mimetype="image/png")
    except requests.RequestException:
        abort(502)


@blueprint.get("/documents/<int:document_id>")
def download_document(document_id):
    """Zeigt ein gespeichertes PDF oder Bild über das Backend an."""
    try:
        response = requests.get(current_app.config["BACKEND_API_URL"] + f"/hardware/documents/{document_id}", timeout=30)
        if response.status_code != 200:
            abort(response.status_code)
        return Response(response.content, mimetype=response.headers.get("Content-Type", "application/octet-stream"),
                        headers={"Content-Disposition": response.headers.get("Content-Disposition", "inline")})
    except requests.RequestException:
        abort(502)


@blueprint.route("/api/<path:path>", methods=["GET", "POST", "PUT"])
def api(path):
    """Reicht browserseitige JSON-Anfragen an das Backend weiter."""
    return call(request.method, "/" + path, request.get_json(silent=True))
