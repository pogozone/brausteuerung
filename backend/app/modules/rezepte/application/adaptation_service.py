"""Validiert eine Vorschau erneut und übernimmt sie als Rezeptversion."""
import hashlib
import json
from copy import deepcopy
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from backend.database import db
from .adaptation import adapt, number
from .recipe_draft import project
from .tools.recipe_tools import editor_payload
from ..infrastructure.persistence.models import Recipe, RecipeVersion
from ..infrastructure.persistence.adaptation_model import RecipeOptimization
from backend.app.modules.hardware.infrastructure.persistence.models import BrewingSystem


def preparation(recipe_id, data):
    """Lädt ausschließlich Versionen des Rezepts und aktuelle Anlagenparameter."""
    if not isinstance(data, dict) or type(data.get("version_id")) is not int or not data["version_id"]:
        raise ValueError("Bitte eine Rezeptversion auswählen.")
    if type(data.get("system_id")) is not int or not data["system_id"]:
        raise ValueError("Bitte eine Brauanlage auswählen.")
    source = db.session.get(RecipeVersion, data["version_id"])
    system = db.session.get(BrewingSystem, data["system_id"])
    if source is None or source.recipe_id != recipe_id:
        raise ValueError("Die ausgewählte Rezeptversion wurde zu diesem Rezept nicht gefunden. Bitte die Seite neu laden.")
    if system is None:
        raise ValueError("Die ausgewählte Brauanlage wurde nicht gefunden. Bitte die Seite neu laden.")
    required = {"max_brewing_water_l": "maximale Brauwassermenge",
                "max_mash_l": "maximales Maischevolumen",
                "max_kettle_l": "maximales Kochvolumen"}
    missing = [label for key, label in required.items()
               if system.equipment_profile is None or getattr(system.equipment_profile, key) is None]
    if missing:
        raise ValueError(f"Bei der Brauanlage „{system.name}“ fehlt im Anlagenprofil: {', '.join(missing)}. Bitte die Werte in der Hardwareverwaltung ergänzen.")
    from .adaptation import require_adaptable
    require_adaptable(source)
    profile = {key: getattr(system.equipment_profile, key) for key in required}
    recipe = editor_payload(source.recipe, source)
    fingerprint = hashlib.sha256(json.dumps({"recipe": recipe, "profile": {k: str(v) for k, v in profile.items()}}, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
    return source, system, recipe, profile, fingerprint


def preview(recipe_id, data):
    source, system, recipe, profile, fingerprint = preparation(recipe_id, data)
    result = adapt({**recipe, "id": source.id}, profile, data.get("water_limit_l"))
    result.update(system_id=system.id, system_name=system.name, source_fingerprint=fingerprint,
                  version_id=source.id, recipe_name=recipe["name"])
    return result


def merge_amounts(result, edited):
    """Übernimmt nur Mengen; Struktur und Anlagenmetadaten stammen vom Server."""
    if not isinstance(edited, dict):
        raise ValueError("Die bearbeitete Vorschau fehlt.")
    for key in ("mash_water_l", "sparge_water_l", "brauwasser_gesamt_l"):
        if number(edited.get(key), key, True, allow_zero=key == "sparge_water_l") != Decimal(result[key]):
            raise ValueError("Die Wassermengen wurden geändert. Bitte die Anpassung neu berechnen.")
    ingredients = edited.get("ingredients")
    steps = edited.get("steps")
    if not isinstance(ingredients, list) or not isinstance(steps, list) or len(ingredients) != len(result["ingredients"]) or len(steps) != len(result["steps"]):
        raise ValueError("Zutaten oder Brauschritte wurden verändert. Bitte neu berechnen.")
    for original, change in zip(result["ingredients"], ingredients):
        if not isinstance(change, dict) or change.get("position") != original.get("position"):
            raise ValueError("Zutatenzuordnung wurde verändert.")
        original["amount"] = str(number(change.get("amount"), "Zutatenmenge", True))
    for original, change in zip(result["steps"], steps):
        if not isinstance(change, dict) or change.get("position") != original.get("position") or not isinstance(change.get("additions"), list) or len(change["additions"]) != len(original["additions"]):
            raise ValueError("Brauschritt oder Zugabe wurde verändert.")
        for addition, edited_addition in zip(original["additions"], change["additions"]):
            if not isinstance(edited_addition, dict) or edited_addition.get("position") != addition.get("position") or edited_addition.get("ingredient_position") != addition.get("ingredient_position"):
                raise ValueError("Zugabenzuordnung wurde verändert.")
            addition["amount"] = str(number(edited_addition.get("amount"), "Zugabemenge", True))
    totals = {item["position"]: Decimal(item["amount"]) for item in result["ingredients"]}
    used = {position: Decimal(0) for position in totals}
    for step in result["steps"]:
        for addition in step["additions"]:
            position = addition["ingredient_position"]
            if position not in used:
                raise ValueError("Eine Zugabe verweist auf eine unbekannte Zutat.")
            used[position] += Decimal(addition["amount"])
    if any(used[position] > amount for position, amount in totals.items()):
        raise ValueError("Die Zugaben überschreiten die Menge der zugehörigen Zutat.")
    return result


def create_version(recipe_id, data):
    """Prüft die Daten erneut und speichert Version und Herkunft in einer Transaktion."""
    if not isinstance(data, dict) or not isinstance(data.get("source_fingerprint"), str):
        raise ValueError("Eine aktuelle Anpassungsvorschau ist erforderlich.")
    recipe = db.session.scalar(db.select(Recipe).where(Recipe.id == recipe_id).with_for_update())
    if recipe is None:
        raise ValueError("Rezept nicht gefunden.")
    source, system, source_data, profile, fingerprint = preparation(recipe_id, data)
    if fingerprint != data["source_fingerprint"]:
        raise ValueError("Rezept oder Anlagenprofil hat sich geändert. Bitte neu berechnen.")
    result = merge_amounts(adapt({**source_data, "id": source.id}, profile, data.get("water_limit_l")), data.get("preview"))
    payload = deepcopy(source_data)
    payload["mash_water_l"] = result["mash_water_l"]
    payload["sparge_water_l"] = result["sparge_water_l"]
    payload["ingredients"] = result["ingredients"]
    payload["steps"] = result["steps"]
    version_number = (db.session.scalar(db.select(func.max(RecipeVersion.version_number)).where(RecipeVersion.recipe_id == recipe_id)) or 0) + 1
    payload["version_name"] = f"{recipe.display_name}.{version_number}"
    version = RecipeVersion(recipe=recipe, version_number=version_number, name=payload["version_name"], status="draft")
    project(version, payload)
    if version.draft.projection_error:
        raise ValueError(f"Angepasste Rezeptdaten sind ungültig: {version.draft.projection_error}")
    db.session.add(version)
    db.session.flush()
    db.session.add(RecipeOptimization(recipe_version_id=version.id, source_version_id=source.id,
        system_id=system.id, water_limit_l=Decimal(result["water_limit_l"]),
        mash_water_l=Decimal(result["mash_water_l"]), sparge_water_l=Decimal(result["sparge_water_l"])))
    from .rag import queue
    queue(version)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("Die Version wurde bereits angelegt. Bitte die Seite neu laden.") from None
    return {"recipe_id": recipe_id, "version_id": version.id, "version_number": version_number,
            "message": "Anpassung als Rezeptversion gespeichert."}
