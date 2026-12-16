"""Bereitet Anlagendaten für die Suche und die Bestandsübersicht auf."""

import json

from pypdf import PdfReader
from sqlalchemy.orm import selectinload

from backend.database import db

from ..infrastructure.persistence.models import BrewingSystem
from .media import document_dir
from .validation import PROFILE_FIELDS


def profile_values(profile) -> dict:
    return {
        key: str(getattr(profile, key)) for key in PROFILE_FIELDS if getattr(profile, key) is not None
    }


def component_text(component) -> str:
    values = {
        key: value
        for key, value in (
            ("Name", component.name),
            ("Typ", component.kind),
            ("Hersteller", component.manufacturer),
            ("Modell", component.model),
            ("Beschreibung", component.description),
        )
        if value
    }
    if component.specifications:
        values["Spezifikationen"] = component.specifications
    return json.dumps(values, ensure_ascii=False, default=str)


def hardware_document(system: BrewingSystem) -> str:
    """Verdichtet Anlagen-, Profil-, Komponenten- und PDF-Text für die Suche."""
    parts = [
        f"Brauanlage: {system.name}",
        f"Hersteller: {system.manufacturer}" if system.manufacturer else "",
        f"Modell: {system.model}" if system.model else "",
        f"Beschreibung: {system.description}" if system.description else "",
        f"Spezifikationen: {json.dumps(system.specifications or {}, ensure_ascii=False, default=str)}",
    ]
    if system.sources:
        parts.append(f"Quellen: {json.dumps(system.sources, ensure_ascii=False)}")
    profile = system.equipment_profile
    if profile:
        values = profile_values(profile)
        parts.append(f"Anlagenprofil: {json.dumps(values, ensure_ascii=False)}")

    for component in system.components:
        parts.append("Komponente: " + component_text(component))

    for document in system.documents:
        if document.mime_type != "application/pdf":
            continue
        reader = PdfReader(document_dir() / document.storage_name)
        extracted = " ".join(page.extract_text() or "" for page in reader.pages[:40])
        if extracted.strip():
            parts.append(f"PDF {document.filename}: {extracted[:6000]}")

    return "\n".join(part for part in parts if part)[:16000]


def hardware_inventory_context() -> str:
    """Liefert den vollständigen strukturierten Anlagenbestand als Chatkontext."""
    systems = db.session.scalars(
        db.select(BrewingSystem)
        .options(
            selectinload(BrewingSystem.components),
            selectinload(BrewingSystem.equipment_profile),
        )
        .order_by(BrewingSystem.name, BrewingSystem.id)
    ).all()
    if not systems:
        return "Aktueller vollständiger Hardwarebestand: keine Anlagen eingetragen."

    entries = ["Aktueller vollständiger Hardwarebestand:"]
    for system in systems:
        parts = [f"Anlage: {system.name}"]
        if system.manufacturer:
            parts.append(f"Hersteller: {system.manufacturer}")
        if system.model:
            parts.append(f"Modell: {system.model}")
        if system.description:
            parts.append(f"Beschreibung: {system.description}")
        if system.specifications:
            parts.append(
                f"Spezifikationen: {json.dumps(system.specifications, ensure_ascii=False, default=str)}"
            )
        profile = system.equipment_profile
        if profile:
            values = profile_values(profile)
            if values:
                parts.append(f"Anlagenprofil: {json.dumps(values, ensure_ascii=False)}")
        for component in system.components:
            parts.append("Komponente: " + component_text(component))
        entries.append("\n".join(parts))
    return "\n\n".join(entries)
