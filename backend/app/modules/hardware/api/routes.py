"""REST-Endpunkte für Brauanlagen, Komponenten und Rechercheentwürfe."""
from flask import Blueprint, request, send_file, current_app
from sqlalchemy.exc import SQLAlchemyError
from pathlib import Path
from decimal import Decimal, InvalidOperation
import base64
import binascii
import os
import requests
from uuid import uuid4
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from backend.database import db
from ..infrastructure.persistence.models import BrewingSystem, BrewingSystemAddress, HardwareComponent, HardwareDocument, ComponentImage, EquipmentProfile
from backend.app.modules.rezepte.application.rag import queue_hardware
from ..application.component_images import png_bytes, generate_image, candidates, preview_sources
from ..application.research import research
from ..application.unicode_text import readable

hardware_api = Blueprint("hardware_api", __name__, url_prefix="/api/v1/hardware")
FIELDS = ("name", "manufacturer", "model", "description", "specifications", "sources")
PROFILE_FIELDS = ("efficiency_percent", "max_mash_l", "max_kettle_l", "max_brewing_water_l", "boiloff_l_per_hour", "trub_loss_l", "mash_loss_l")
ADDRESS_FIELDS = {"name": 200, "street": 200, "postal_code": 30, "city": 200, "country": 100, "phone": 100, "email": 254}


def serialize(item):
    """Wandelt eine Anlage oder Komponente in JSON um."""
    data = {key: getattr(item, key) for key in FIELDS}
    data["id"] = item.id
    if isinstance(item, BrewingSystem):
        data["equipment_profile"] = {key: str(getattr(item.equipment_profile, key)) if getattr(item.equipment_profile, key) is not None else "" for key in PROFILE_FIELDS} if item.equipment_profile else {}
        data["address"] = {key: getattr(item.address, key) or "" for key in ADDRESS_FIELDS} if item.address else {}
        data["components"] = [serialize(child) for child in item.components]
        data["documents"] = [{"id": doc.id, "filename": doc.filename, "mime_type": doc.mime_type} for doc in item.documents]
    else:
        data["system_id"] = item.system_id
        data["kind"] = item.kind
        data["image"] = ({"id": item.image.id, "origin": item.image.origin, "source": item.image.source} if item.image else None)
    return data


def validate(data, component=False):
    """Prüft Eingaben und übernimmt nur bekannte Felder."""
    if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not data["name"].strip():
        raise ValueError("Ein Name ist erforderlich.")
    values = {key: data[key] for key in FIELDS if key in data}
    values["name"] = data["name"].strip()
    if component and "kind" in data:
        values["kind"] = data["kind"]
    for key in ("specifications", "sources"):
        if key in values and not isinstance(values[key], dict if key == "specifications" else list):
            raise ValueError(f"{key} hat ein ungültiges Format.")
    for key in ("manufacturer", "model", "description", "kind"):
        if key in values and values[key] is not None and not isinstance(values[key], str):
            raise ValueError(f"{key} muss Text sein.")
    if not component and "address" in data:
        address = data["address"]
        if not isinstance(address, dict):
            raise ValueError("Die Standortadresse muss ein Objekt sein.")
        if set(address) - set(ADDRESS_FIELDS):
            raise ValueError("Die Standortadresse enthält unbekannte Felder.")
        for key, limit in ADDRESS_FIELDS.items():
            value = address.get(key, "")
            if not isinstance(value, str) or len(value.strip()) > limit:
                raise ValueError(f"Ungültiges Adressfeld: {key}.")
        values["address"] = {key: address.get(key, "").strip() for key in ADDRESS_FIELDS}
    if not component and "equipment_profile" in data:
        profile = data["equipment_profile"]
        if not isinstance(profile, dict) or set(profile) - set(PROFILE_FIELDS):
            raise ValueError("Ungültiges Anlagenprofil.")
        values["equipment_profile"] = {}
        for key in PROFILE_FIELDS:
            raw = profile.get(key)
            if raw in (None, ""):
                values["equipment_profile"][key] = None
                continue
            try:
                number = Decimal(str(raw))
            except InvalidOperation as exc:
                raise ValueError(f"Ungültiger Wert für {key}.") from exc
            if not number.is_finite() or number < 0 or (key == "efficiency_percent" and not 0 < number <= 100):
                raise ValueError(f"Ungültiger Wert für {key}.")
            if key in ("max_mash_l", "max_kettle_l", "max_brewing_water_l") and number <= 0:
                raise ValueError(f"{key} muss größer als null sein.")
            values["equipment_profile"][key] = number
    return readable(values)


def image_bytes(data):
    """Prüft ein hochgeladenes oder erzeugtes Bild und normalisiert es als PNG."""
    if isinstance(data, str):
        prefix = "data:image/png;base64,"
        if not data.startswith(prefix):
            raise ValueError("Komponentenbild muss PNG sein.")
        try:
            data = base64.b64decode(data[len(prefix):], validate=True)
        except binascii.Error as exc:
            raise ValueError("Ungültige Bilddaten.") from exc
    if not isinstance(data, bytes) or not data or len(data) > 8_000_000:
        raise ValueError("Bild fehlt oder ist größer als 8 MB.")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in ("PNG", "JPEG") or image.width * image.height > 25_000_000:
                raise ValueError("Nur JPEG/PNG bis 25 Megapixel erlaubt.")
            return png_bytes(image)
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Bild ist beschädigt oder zu groß.") from exc


def attach_image(item, data, origin="Upload", source=None):
    """Schreibt ein Komponentenbild und verknüpft es mit dem Datensatz."""
    picture = image_bytes(data)
    name = uuid4().hex + ".png"
    (document_dir() / name).write_bytes(picture)
    old = item.image.storage_name if item.image else None
    if item.image is None:
        item.image = ComponentImage(storage_name=name, origin=readable(origin), source=readable(source))
    else:
        item.image.storage_name, item.image.origin, item.image.source = name, readable(origin), readable(source)
    return name, old


def save(item, data, component=False):
    """Prüft und speichert Anlage oder Komponente samt optionalem Bild."""
    written = old = None
    try:
        values = validate(data, component)
        picture = data.get("image_data") if component else None
        if picture is not None:
            image_bytes(picture)
        address = values.pop("address", None)
        profile = values.pop("equipment_profile", None)
        for key, value in values.items():
            setattr(item, key, value)
        if address is not None:
            if any(address.values()):
                if item.address is None:
                    item.address = BrewingSystemAddress()
                for key, value in address.items():
                    setattr(item.address, key, value)
            elif item.address is not None:
                item.address = None
        if profile is not None and not component:
            if any(value is not None for value in profile.values()):
                if item.equipment_profile is None:
                    item.equipment_profile = EquipmentProfile()
                for key, value in profile.items():
                    setattr(item.equipment_profile, key, value)
            elif item.equipment_profile is not None:
                item.equipment_profile = None
        db.session.add(item)
        if picture is not None:
            written, old = attach_image(item, picture, data.get("image_origin", "Upload"), data.get("image_source"))
        db.session.flush()
        queue_hardware(item.system_id if component else item.id)
        db.session.commit()
        if old:
            (document_dir() / old).unlink(missing_ok=True)
        return serialize(item)
    except (ValueError, SQLAlchemyError, OSError) as exc:
        db.session.rollback()
        if written:
            (document_dir() / written).unlink(missing_ok=True)
        return {"error": str(exc)}, 400


@hardware_api.get("/systems")
def list_systems():
    """Listet Brauanlagen mit ihren Komponenten."""
    return {"systems": [serialize(item) for item in db.session.scalars(db.select(BrewingSystem).order_by(BrewingSystem.name)).all()]}


@hardware_api.post("/systems")
def add_system():
    """Legt eine manuell eingegebene oder bestätigte Anlage an."""
    result = save(BrewingSystem(), request.get_json(silent=True))
    return result if isinstance(result, tuple) else (result, 201)


@hardware_api.put("/systems/<int:system_id>")
def update_system(system_id):
    """Bearbeitet eine bestehende Brauanlage."""
    item = db.session.get(BrewingSystem, system_id)
    return save(item, request.get_json(silent=True)) if item else ({"error": "Anlage nicht gefunden."}, 404)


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
    return save(item, request.get_json(silent=True), True) if item else ({"error": "Komponente nicht gefunden."}, 404)


@hardware_api.post("/components/<int:component_id>/image")
def upload_component_image(component_id):
    """Lädt ein Komponentenbild hoch oder ersetzt das bisherige Bild."""
    item = db.session.get(HardwareComponent, component_id)
    if item is None:
        return {"error": "Komponente nicht gefunden."}, 404
    upload = request.files.get("file")
    if upload is None or not upload.filename or Path(upload.filename).suffix.lower() not in (".jpg", ".jpeg", ".png"):
        return {"error": "Bitte ein JPEG oder PNG hochladen."}, 400
    written = old = None
    try:
        written, old = attach_image(item, upload.stream.read(8_000_001))
        db.session.commit()
        if old:
            (document_dir() / old).unlink(missing_ok=True)
        return serialize(item)
    except (ValueError, SQLAlchemyError, OSError) as exc:
        db.session.rollback()
        if written:
            (document_dir() / written).unlink(missing_ok=True)
        return {"error": str(exc)}, 400


@hardware_api.get("/component-images/<int:image_id>")
def get_component_image(image_id):
    """Liefert ein gespeichertes Komponentenbild als PNG aus."""
    image = db.session.get(ComponentImage, image_id)
    if image is None:
        return {"error": "Bild nicht gefunden."}, 404
    return send_file(document_dir() / image.storage_name, mimetype="image/png")


def document_dir():
    """Ermittelt das dauerhafte Verzeichnis für Hardware-Dokumente."""
    path = Path(os.getenv("HARDWARE_DOCUMENT_DIR", str(Path(current_app.instance_path) / "hardware_documents")))
    path.mkdir(parents=True, exist_ok=True)
    return path


@hardware_api.post("/systems/<int:system_id>/documents")
def upload_document(system_id):
    """Prüft und speichert ein Bild oder PDF bei einer bestehenden Brauanlage."""
    if not db.session.get(BrewingSystem, system_id):
        return {"error": "Anlage nicht gefunden."}, 404
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return {"error": "Eine Datei fehlt."}, 400
    suffix = Path(upload.filename).suffix.lower()
    allowed = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".pdf": "application/pdf"}
    if suffix not in allowed:
        return {"error": "Nur JPEG, PNG oder PDF erlaubt."}, 400
    contents = upload.stream.read(8_000_001)
    if not contents or len(contents) > 8_000_000:
        return {"error": "Datei leer oder größer als 8 MB."}, 400
    try:
        if suffix == ".pdf":
            PdfReader(BytesIO(contents))
        else:
            with Image.open(BytesIO(contents)) as image:
                if image.format != ("PNG" if suffix == ".png" else "JPEG"):
                    raise ValueError("Bildformat passt nicht zur Dateiendung.")
                image.verify()
    except Exception as exc:
        return {"error": f"Ungültige Bild- oder PDF-Datei: {exc}"}, 400
    name = uuid4().hex + suffix
    path = document_dir() / name
    path.write_bytes(contents)
    doc = HardwareDocument(system_id=system_id, storage_name=name,
                           filename=readable(Path(upload.filename).name[:255]), mime_type=allowed[suffix])
    try:
        db.session.add(doc)
        queue_hardware(system_id)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        path.unlink(missing_ok=True)
        return {"error": "Datei konnte nicht gespeichert werden."}, 500
    return {"id": doc.id, "filename": doc.filename, "mime_type": doc.mime_type}, 201


@hardware_api.get("/documents/<int:document_id>")
def download_document(document_id):
    """Liefert ein gespeichertes Dokument mit geprüftem MIME-Typ aus."""
    doc = db.session.get(HardwareDocument, document_id)
    if doc is None:
        return {"error": "Dokument nicht gefunden."}, 404
    return send_file(document_dir() / doc.storage_name, mimetype=doc.mime_type,
                     download_name=doc.filename, as_attachment=False)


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
    if not any(isinstance(data.get(key), str) and data[key].strip() for key in ("name", "manufacturer", "model")):
        return {"error": {"message": "Name, Hersteller, Modell oder ein Suchbegriff fehlen.",
                          "fields": ["name", "manufacturer", "model"]}}, 400
    try:
        system_id = data.get("system_id")
        if system_id is not None and not db.session.get(BrewingSystem, system_id):
            return {"error": "Anlage nicht gefunden."}, 404
        documents = db.session.scalars(db.select(HardwareDocument).where(HardwareDocument.system_id == system_id)).all() if system_id else []
        return {"draft": research(data, documents, document_dir())}
    except ValueError as exc:
        return {"error": str(exc)}, 400
    except Exception as exc:
        current_app.logger.exception("Hardware-Recherche fehlgeschlagen")
        return {"error": f"Hardware-Recherche intern fehlgeschlagen ({type(exc).__name__}). "
                         "Details stehen im Backend-Terminal."}, 500


@hardware_api.post("/generate-component-image")
def generate_component_image():
    """Erstellt auf ausdrücklichen Aufruf genau ein Bild für eine Komponente."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("name"), str) or not payload["name"].strip():
        return {"error": "Ein Komponentenname fehlt."}, 400
    try:
        picture = generate_image(payload, None)
        return {"image_data": "data:image/png;base64," + base64.b64encode(picture).decode(),
                "image_origin": "KI-generierte Illustration – nicht maßstabsgetreu"}
    except (ValueError, requests.RequestException) as exc:
        return {"error": str(exc)}, 502
