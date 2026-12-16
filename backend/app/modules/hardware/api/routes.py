"""REST-Endpunkte für Brauanlagen, Komponenten und Rechercheentwürfe."""

import base64
from pathlib import Path

import requests
from flask import Blueprint, current_app, request, send_file
from sqlalchemy.exc import SQLAlchemyError

from backend.database import db

from ..application.component_images import candidates, generate_image, preview_sources
from ..application.media import DOCUMENT_TYPES, IMAGE_TYPES, MAX_BYTES, document_dir
from ..application.media import image_bytes as image_bytes
from ..application.persistence import (
    persist,
    queue_hardware,
    replace_picture,
    save_document,
)
from ..application.research import research
from ..application.validation import ADDRESS_FIELDS, FIELDS, PROFILE_FIELDS
from ..application.validation import validate as validate
from ..infrastructure.persistence.models import (
    BrewingSystem,
    ComponentImage,
    HardwareComponent,
    HardwareDocument,
)

hardware_api = Blueprint("hardware_api", __name__, url_prefix="/api/v1/hardware")


def serialize(item):
    """Wandelt eine Anlage oder Komponente in JSON um."""
    data = {key: getattr(item, key) for key in FIELDS}
    data["id"] = item.id
    if isinstance(item, BrewingSystem):
        data["equipment_profile"] = (
            {
                key: str(getattr(item.equipment_profile, key))
                if getattr(item.equipment_profile, key) is not None
                else ""
                for key in PROFILE_FIELDS
            }
            if item.equipment_profile
            else {}
        )
        data["address"] = (
            {key: getattr(item.address, key) or "" for key in ADDRESS_FIELDS} if item.address else {}
        )
        data["components"] = [serialize(child) for child in item.components]
        data["documents"] = [
            {"id": doc.id, "filename": doc.filename, "mime_type": doc.mime_type}
            for doc in item.documents
        ]
    else:
        data["system_id"] = item.system_id
        data["kind"] = item.kind
        data["image"] = (
            {"id": item.image.id, "origin": item.image.origin, "source": item.image.source}
            if item.image
            else None
        )
    return data


def save(item, data, component=False):
    """Übersetzt Speicherfehler in die bisherige API-Antwort."""
    try:
        persist(item, data, component=component, enqueue=queue_hardware)
    except (ValueError, SQLAlchemyError, OSError) as exc:
        db.session.rollback()
        return {"error": str(exc)}, 400
    return serialize(item)


@hardware_api.get("/systems")
def list_systems():
    """Listet Brauanlagen mit ihren Komponenten."""
    return {
        "systems": [
            serialize(item)
            for item in db.session.scalars(db.select(BrewingSystem).order_by(BrewingSystem.name)).all()
        ]
    }


@hardware_api.post("/systems")
def add_system():
    """Legt eine manuell eingegebene oder bestätigte Anlage an."""
    result = save(BrewingSystem(), request.get_json(silent=True))
    return result if isinstance(result, tuple) else (result, 201)


@hardware_api.put("/systems/<int:system_id>")
def update_system(system_id):
    """Bearbeitet eine bestehende Brauanlage."""
    item = db.session.get(BrewingSystem, system_id)
    return (
        save(item, request.get_json(silent=True)) if item else ({"error": "Anlage nicht gefunden."}, 404)
    )


@hardware_api.post("/systems/<int:system_id>/components")
def add_component(system_id):
    """Ordnet einer bestehenden Brauanlage eine Komponente zu."""
    if not db.session.get(BrewingSystem, system_id):
        return {"error": "Anlage nicht gefunden."}, 404
    result = save(HardwareComponent(system_id=system_id), request.get_json(silent=True), True)
    return result if isinstance(result, tuple) else (result, 201)


@hardware_api.put("/components/<int:component_id>")
def update_component(component_id):
    """Bearbeitet eine vorhandene Komponente."""
    item = db.session.get(HardwareComponent, component_id)
    return (
        save(item, request.get_json(silent=True), True)
        if item
        else ({"error": "Komponente nicht gefunden."}, 404)
    )


@hardware_api.post("/components/<int:component_id>/image")
def upload_component_image(component_id):
    """Lädt ein Komponentenbild hoch oder ersetzt das bisherige Bild."""
    item = db.session.get(HardwareComponent, component_id)
    if item is None:
        return {"error": "Komponente nicht gefunden."}, 404
    upload = request.files.get("file")
    if upload is None or not upload.filename or Path(upload.filename).suffix.lower() not in IMAGE_TYPES:
        return {"error": "Bitte ein JPEG oder PNG hochladen."}, 400
    try:
        replace_picture(item, upload.stream.read(MAX_BYTES + 1))
    except (ValueError, SQLAlchemyError, OSError) as exc:
        db.session.rollback()
        return {"error": str(exc)}, 400
    return serialize(item)


@hardware_api.get("/component-images/<int:image_id>")
def get_component_image(image_id):
    """Liefert ein gespeichertes Komponentenbild als PNG aus."""
    image = db.session.get(ComponentImage, image_id)
    if image is None:
        return {"error": "Bild nicht gefunden."}, 404
    return send_file(document_dir() / image.storage_name, mimetype="image/png")


@hardware_api.post("/systems/<int:system_id>/documents")
def upload_document(system_id):
    """Prüft und speichert ein Bild oder PDF bei einer bestehenden Brauanlage."""
    if not db.session.get(BrewingSystem, system_id):
        return {"error": "Anlage nicht gefunden."}, 404
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return {"error": "Eine Datei fehlt."}, 400
    suffix = Path(upload.filename).suffix.lower()
    if suffix not in DOCUMENT_TYPES:
        return {"error": "Nur JPEG, PNG oder PDF erlaubt."}, 400
    try:
        contents = upload.stream.read(MAX_BYTES + 1)
        doc = save_document(system_id, Path(upload.filename).name, suffix, contents, queue_hardware)
    except ValueError as exc:
        db.session.rollback()
        return {"error": str(exc)}, 400
    except (OSError, SQLAlchemyError):
        db.session.rollback()
        current_app.logger.exception("Dokument konnte nicht gespeichert werden")
        return {"error": "Datei konnte nicht gespeichert werden."}, 500
    return {"id": doc.id, "filename": doc.filename, "mime_type": doc.mime_type}, 201


@hardware_api.get("/documents/<int:document_id>")
def download_document(document_id):
    """Liefert ein gespeichertes Dokument mit geprüftem MIME-Typ aus."""
    doc = db.session.get(HardwareDocument, document_id)
    if doc is None:
        return {"error": "Dokument nicht gefunden."}, 404
    return send_file(
        document_dir() / doc.storage_name,
        mimetype=doc.mime_type,
        download_name=doc.filename,
        as_attachment=False,
    )


@hardware_api.get("/systems/<int:system_id>/image-candidates")
def system_image_candidates(system_id):
    """Liefert Bildseiten der gespeicherten Anlagen-Dokumente zur manuellen Zuordnung."""
    system = db.session.get(BrewingSystem, system_id)
    if system is None:
        return {"error": "Anlage nicht gefunden."}, 404
    try:
        return {"images": preview_sources(candidates(system.documents, document_dir()))}
    except (OSError, ValueError) as exc:
        return {"error": f"Dokumentbilder konnten nicht geladen werden: {exc}"}, 400


@hardware_api.post("/research")
def draft():
    """Erzeugt einen prüfbaren Entwurf, ohne ihn zu speichern."""
    data = request.get_json(silent=True) or {}
    if not any(
        isinstance(data.get(key), str) and data[key].strip() for key in ("name", "manufacturer", "model")
    ):
        return {
            "error": {
                "message": "Name, Hersteller, Modell oder ein Suchbegriff fehlen.",
                "fields": ["name", "manufacturer", "model"],
            }
        }, 400
    try:
        system_id = data.get("system_id")
        if system_id is not None and not db.session.get(BrewingSystem, system_id):
            return {"error": "Anlage nicht gefunden."}, 404
        documents = (
            db.session.scalars(
                db.select(HardwareDocument).where(HardwareDocument.system_id == system_id)
            ).all()
            if system_id
            else []
        )
        return {"draft": research(data, documents, document_dir())}
    except ValueError as exc:
        return {"error": str(exc)}, 400
    except Exception as exc:
        current_app.logger.exception("Hardware-Recherche fehlgeschlagen")
        return {
            "error": f"Hardware-Recherche intern fehlgeschlagen ({type(exc).__name__}). "
            "Details stehen im Backend-Terminal."
        }, 500


@hardware_api.post("/generate-component-image")
def generate_component_image():
    """Erstellt auf ausdrücklichen Aufruf genau ein Bild für eine Komponente."""
    payload = request.get_json(silent=True)
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("name"), str)
        or not payload["name"].strip()
    ):
        return {"error": "Ein Komponentenname fehlt."}, 400
    try:
        picture = generate_image(payload, None)
        return {
            "image_data": "data:image/png;base64," + base64.b64encode(picture).decode(),
            "image_origin": "KI-generierte Illustration – nicht maßstabsgetreu",
        }
    except (ValueError, requests.RequestException) as exc:
        return {"error": str(exc)}, 502
