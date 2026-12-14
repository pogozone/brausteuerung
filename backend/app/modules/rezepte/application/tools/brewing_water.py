"""Deterministic water-limit check for chat tool calls and recipe previews."""
from decimal import Decimal, InvalidOperation

from backend.database import db
from backend.app.modules.hardware.infrastructure.persistence.models import BrewingSystem


def checked_water_total(mash_water_l, sparge_water_l):
    values = []
    for label, raw, allow_zero in (
        ("Hauptguss", mash_water_l, False),
        ("Nachguss", sparge_water_l, True),
    ):
        if raw is None or raw == "" or isinstance(raw, bool):
            raise ValueError(f"{label} fehlt oder ist ungültig.")
        try:
            value = Decimal(str(raw).replace(",", "."))
        except (InvalidOperation, ValueError):
            raise ValueError(f"{label} muss eine Zahl in Litern sein.") from None
        if not value.is_finite() or value < 0 or (value == 0 and not allow_zero):
            raise ValueError(f"{label} muss {'mindestens null' if allow_zero else 'größer als null'} sein.")
        values.append(value)
    return sum(values)


def check_system_water(mash_water_l, sparge_water_l, max_brewing_water_l):
    """Return a three-state result: suitable, excluded, or not checkable."""
    try:
        total = checked_water_total(mash_water_l, sparge_water_l)
    except ValueError:
        return "nicht prüfbar"
    if max_brewing_water_l is None:
        return "nicht prüfbar"
    try:
        limit = Decimal(str(max_brewing_water_l))
    except InvalidOperation:
        return "nicht prüfbar"
    if not limit.is_finite() or limit <= 0:
        return "nicht prüfbar"
    return "passend" if total <= limit else "ausgeschlossen"


def find_suitable_brewing_systems(mash_water_l, sparge_water_l):
    """The model supplies recipe values; SQL supplies authoritative limits."""
    try:
        total = checked_water_total(mash_water_l, sparge_water_l)
    except ValueError as exc:
        return {"status": "clarification_needed", "message": str(exc), "systems": []}

    systems = db.session.scalars(db.select(BrewingSystem).order_by(BrewingSystem.name)).all()
    matches = []
    unchecked = 0
    for system in systems:
        limit = getattr(system.equipment_profile, "max_brewing_water_l", None)
        check = check_system_water(mash_water_l, sparge_water_l, limit)
        if check == "nicht prüfbar":
            unchecked += 1
        if check == "passend":
            matches.append({
                "id": system.id,
                "name": system.name,
                "manufacturer": system.manufacturer,
                "model": system.model,
                "max_brewing_water_l": str(limit),
            })
    return {
        "status": "success" if matches else "no_matches",
        "message": "Passende Anlagen gefunden." if matches else (
            "Für dieses Rezept wurde anhand der hinterlegten Brauwassergrenzen keine passende Anlage gefunden."
            + (" Für Anlagen ohne Brauwassergrenze ist die Eignung nicht prüfbar." if unchecked else "")
        ),
        "mash_water_l": str(Decimal(str(mash_water_l).replace(",", "."))),
        "sparge_water_l": str(Decimal(str(sparge_water_l).replace(",", "."))),
        "brauwasser_gesamt_l": str(total),
        "systems": matches,
    }
