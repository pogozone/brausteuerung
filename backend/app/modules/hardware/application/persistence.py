"""Speichert die Anlagendaten und koordiniert Bildwechsel mit dem SQL-Commit."""

from backend.database import db

from ..infrastructure.persistence.models import (
    BrewingSystemAddress,
    ComponentImage,
    EquipmentProfile,
    HardwareDocument,
    HardwareIndexJob,
)
from .media import DOCUMENT_TYPES, discard, image_bytes, store, verify_document
from .unicode_text import readable
from .validation import validate


def apply_fields(item, values: dict, component: bool) -> None:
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


def persist(item, data: dict, *, component: bool, enqueue) -> None:
    values = validate(data, component)
    picture = data.get("image_data") if component else None
    apply_fields(item, values, component)
    db.session.add(item)
    db.session.flush()
    enqueue(item.system_id if component else item.id)
    if picture is None:
        db.session.commit()
    else:
        replace_picture(item, picture, data.get("image_origin", "Upload"), data.get("image_source"))


def replace_picture(item, data: bytes | str, origin="Upload", source=None) -> None:
    """Speichert ein Bild einmal und entfernt erst nach dem Commit den Vorgänger."""
    picture = image_bytes(data)
    old = item.image.storage_name if item.image else None
    name = store(picture, ".png")
    try:
        if item.image is None:
            item.image = ComponentImage(
                storage_name=name, origin=readable(origin), source=readable(source)
            )
        else:
            item.image.storage_name = name
            item.image.origin = readable(origin)
            item.image.source = readable(source)
        db.session.commit()
    except Exception:
        discard(name)
        raise
    discard(old)


def queue_hardware(system_id: int) -> None:
    """Markiert eine Anlage nach Änderungen zur erneuten Indexierung."""
    job = db.session.get(HardwareIndexJob, system_id)
    if job is None:
        db.session.add(HardwareIndexJob(system_id=system_id, revision=1, processed_revision=0))
    else:
        job.revision += 1


def save_document(
    system_id: int, filename: str, suffix: str, contents: bytes, enqueue
) -> HardwareDocument:
    """Hält Datei, Datenbankzeile und Indexauftrag zusammen."""
    verify_document(contents, suffix)
    name = store(contents, suffix)
    try:
        doc = HardwareDocument(
            system_id=system_id,
            storage_name=name,
            filename=readable(filename[:255]),
            mime_type=DOCUMENT_TYPES[suffix],
        )
        db.session.add(doc)
        enqueue(system_id)
        db.session.commit()
    except Exception:
        discard(name)
        raise
    return doc
