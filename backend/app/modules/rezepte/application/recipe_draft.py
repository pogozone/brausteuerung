import json
import re

from backend.database import db
from ..infrastructure.persistence.models import RecipeDraft, RecipeVersion


VERSION_FIELDS = (
    "description", "beer_style", "author_name", "change_note", "batch_volume_l",
    "mash_water_l", "sparge_water_l", "target_final_extract_plato",
    "target_original_extract_plato", "target_abv_percent", "target_bitterness_ibu",
    "target_color_ebc", "assumed_brewhouse_efficiency_percent",
)


def draft_payload(data, previous=None):
    """Prüft die JSON-Struktur, die der Editor verlustfrei bearbeiten kann."""
    if not isinstance(data, dict):
        raise ValueError("Ein JSON-Objekt wird erwartet.")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Bitte einen Rezeptnamen eingeben.")

    def rows(obj, key):
        items = obj.get(key)
        if items is None:
            return []
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise ValueError(f"{key}: Eine Liste von JSON-Objekten wird erwartet.")
        return items

    payload = {**(previous or {}), **data}
    payload.pop("base_version_number", None)
    rows(payload, "ingredients")
    for step in rows(payload, "steps"):
        rows(step, "additions")
    try:
        json.dumps(payload, allow_nan=False)
    except ValueError as exc:
        raise ValueError("Die Eingabe enthält einen nicht speicherbaren JSON-Zahlenwert.") from exc
    return payload


def version_name(payload, fallback):
    name = payload.get("version_name")
    return name if isinstance(name, str) and name.strip() else fallback


def project(version, payload):
    """Pflegt die relationale Darstellung für bestehende datenabhängige Funktionen."""
    from .rezept_service import RecipeService

    if version.draft is None:
        version.draft = RecipeDraft(payload=payload)
    else:
        version.draft.payload = payload

    version.steps.clear()
    version.ingredients.clear()
    if version.id is not None:
        db.session.flush()
    # Nur Werte abbilden, die in die bisherigen SQL-Spalten passen.
    # Der JSON-Entwurf enthält weiterhin die vollständigen Originaleingaben.
    for key in VERSION_FIELDS:
        column = RecipeVersion.__table__.columns[key]
        kind = column.type
        try:
            if hasattr(kind, "precision"):
                value = RecipeService._decimal(
                    payload, key, positive=key in {"batch_volume_l", "mash_water_l"},
                    minimum=0 if key == "sparge_water_l" else None,
                )
            else:
                value = RecipeService._text(payload, key, limit=kind.length)
            check_sql_value(column, value)
        except ValueError:
            value = None
        setattr(version, key, value)

    try:
        ingredients = RecipeService._ingredients([sql_row(item) for item in payload.get("ingredients") or []])
        steps = RecipeService._steps([sql_row(item) for item in payload.get("steps") or []], ingredients)
        rows = [*ingredients.values(), *steps]
        rows.extend(addition for step in steps for addition in step.additions)
        for row in rows:
            for column in row.__table__.columns:
                check_sql_value(column, getattr(row, column.name))
    except (ValueError, TypeError) as error:
        version.draft.projection_error = str(error)
        return

    version.draft.projection_error = None
    version.ingredients.extend(ingredients.values())
    version.steps.extend(steps)


def check_sql_value(column, value):
    kind = column.type
    if hasattr(kind, "precision") and value:
        digits = value.as_tuple()
        significant = len("".join(map(str, digits.digits)).rstrip("0"))
        places = -digits.exponent - (len(digits.digits) - significant)
        if places > kind.scale or value.adjusted() >= kind.precision - kind.scale:
            raise ValueError(f"{column.name}: Wert passt nicht in das Zahlenformat.")
    if column.name == "position" and value is not None and value > 2147483647:
        raise ValueError("Positionsnummer ist zu groß.")
    if isinstance(value, str) and "\x00" in value:
        raise ValueError(f"{column.name}: Ungültiges Textzeichen.")


def sql_row(row):
    value = {key: item for key, item in row.items() if item is not None}
    for key in ("position", "ingredient_position"):
        item = value.get(key)
        if isinstance(item, str) and re.fullmatch(r"[1-9][0-9]{0,9}", item):
            value[key] = int(item)
    if not value.get("completion_type"):
        value.pop("completion_type", None)
    if "additions" in value:
        value["additions"] = [sql_row(item) for item in value["additions"]]
    return value
