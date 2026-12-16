"""Vorabfilter fuer Anlagenempfehlungen vor dem KI-Aufruf."""
import os
import logging
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import selectinload

from backend.database import db
from backend.app.modules.hardware.infrastructure.persistence.models import BrewingSystem
from backend.app.modules.rezepte.infrastructure.persistence.models import (
    RecipeIngredient,
    RecipeVersion,
)


NO_MATCH_MESSAGE = (
    "Für dieses Rezept wurde anhand der hinterlegten Volumenbereiche "
    "keine passende Anlage gefunden."
)

logger = logging.getLogger("backend.hardware_recommendation")


def _decimal(value):
    if value is None or isinstance(value, bool):
        raise InvalidOperation
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError, ValueError):
        raise InvalidOperation from None
    if not number.is_finite():
        raise InvalidOperation
    return number


def _positive_config(name, default):
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        raw = default
    try:
        number = _decimal(raw)
    except InvalidOperation:
        raise ValueError(f"Ungültige Konfiguration für {name}: {raw}") from None
    if number < 0:
        raise ValueError(f"Ungültige Konfiguration für {name}: {raw}")
    return number


def volume_assumptions():
    """Zentrale, konfigurierbare Annahmen fuer nicht im Rezept hinterlegte Verluste."""
    return {
        "grain_volume_l_per_kg": _positive_config(
            "GRAIN_VOLUME_L_PER_KG", "0.67"
        ),
        "grain_water_binding_l_per_kg": _positive_config(
            "GRAIN_WATER_BINDING_L_PER_KG", "1.0"
        ),
        "fallback_mash_loss_l": _positive_config(
            "FALLBACK_MASH_LOSS_L", "0.0"
        ),
        "fallback_trub_loss_l": _positive_config(
            "FALLBACK_TRUB_LOSS_L", "0.0"
        ),
    }


def is_hardware_recommendation(messages):
    """Erkennt eine konkrete Anfrage zur Auswahl einer Anlage fuer ein Rezept."""
    if not isinstance(messages, list):
        return False
    texts = [
        message.get("content", "")
        for message in messages
        if isinstance(message, dict)
        and message.get("role") == "user"
        and isinstance(message.get("content"), str)
    ]
    text = texts[-1].casefold() if texts else ""
    if "anlage" not in text and "brauanlage" not in text and "kessel" not in text:
        return False
    recommendation_terms = (
        "passt",
        "passende",
        "passend",
        "empfehl",
        "auswahl",
        "welche",
        "geeignet",
        "kann ich",
        "für dieses rezept",
        "für das rezept",
        "zu diesem rezept",
        "zum rezept",
    )
    return any(term in text for term in recommendation_terms)


def _recipe_ingredients(recipe):
    ingredients = recipe.get("ingredients") if isinstance(recipe, dict) else None
    if not isinstance(ingredients, list):
        return []
    result = []
    for ingredient in ingredients:
        if isinstance(ingredient, dict):
            result.append({
                "ingredient_type": ingredient.get("ingredient_type")
                or ingredient.get("type"),
                "amount": ingredient.get("amount"),
                "unit": ingredient.get("unit"),
            })
        elif isinstance(ingredient, RecipeIngredient):
            result.append({
                "ingredient_type": ingredient.ingredient_type,
                "amount": ingredient.amount,
                "unit": ingredient.unit,
            })
    return result


def grain_mass_kg(recipe):
    """Summiert die gesamte Malz-/Getreideschuettung in Kilogramm."""
    mass = Decimal("0")
    for ingredient in _recipe_ingredients(recipe):
        kind = str(ingredient.get("ingredient_type") or "").casefold()
        name = str(
            ingredient.get("name") or ingredient.get("ingredient_type") or ""
        ).casefold()
        if "malt" not in kind and "malz" not in kind and "grain" not in kind:
            if "malt" not in name and "malz" not in name and "grain" not in name:
                continue
        unit = str(ingredient.get("unit") or "").casefold()
        try:
            amount = _decimal(ingredient.get("amount"))
        except InvalidOperation:
            raise ValueError("Ungültige Schüttungsmenge im Rezept.") from None
        if amount < 0:
            raise ValueError("Ungültige Schüttungsmenge im Rezept.")
        if unit == "kg":
            mass += amount
        elif unit == "g":
            mass += amount / Decimal("1000")
        else:
            continue
    return mass


def calculate_recipe_volumes(recipe):
    """Berechnet Maischevolumen und Vorkochmenge ohne Verdampfungsabzug."""
    if not isinstance(recipe, dict):
        raise ValueError("Für die Anlagenempfehlung fehlen Rezeptdaten.")
    try:
        mash_water = _decimal(recipe.get("mash_water_l"))
        sparge_water = _decimal(recipe.get("sparge_water_l"))
    except InvalidOperation:
        raise ValueError(
            "Für die Anlagenempfehlung fehlen gültige Hauptguss- oder Nachgusswerte."
        ) from None
    if mash_water <= 0 or sparge_water < 0:
        raise ValueError(
            "Für die Anlagenempfehlung fehlen gültige Hauptguss- oder Nachgusswerte."
        )

    assumptions = volume_assumptions()
    grain_mass = grain_mass_kg(recipe)
    mash_volume = (
        mash_water
        + grain_mass * assumptions["grain_volume_l_per_kg"]
    )
    preboil_volume = (
        mash_water
        + sparge_water
        - grain_mass * assumptions["grain_water_binding_l_per_kg"]
        - assumptions["fallback_mash_loss_l"]
        - assumptions["fallback_trub_loss_l"]
    )
    return {
        "mash_water_l": mash_water,
        "sparge_water_l": sparge_water,
        "grain_mass_kg": grain_mass,
        "mash_volume_l": mash_volume,
        "preboil_volume_l": preboil_volume,
        "assumptions": assumptions,
    }


def _valid_profile_decimal(profile, key):
    if profile is None:
        return None
    value = getattr(profile, key, None)
    if value is None:
        return None
    try:
        number = _decimal(value)
    except InvalidOperation:
        return None
    if number <= 0:
        return None
    return number


def in_selection_range(value, maximum):
    """Prueft 70 bis 115 Prozent inklusive beider Grenzen."""
    lower = maximum * Decimal("0.70")
    upper = maximum * Decimal("1.15")
    return lower <= value <= upper


def recipe_from_request(data):
    """Ermittelt ein konkretes Rezept aus request.recipe, recipe_id oder recipe_version_id."""
    if isinstance(data.get("recipe"), dict):
        return data["recipe"]

    version_id = data.get("recipe_version_id")
    if type(version_id) is int and version_id > 0:
        return db.session.get(RecipeVersion, version_id)

    recipe_id = data.get("recipe_id")
    if type(recipe_id) is int and recipe_id > 0:
        return db.session.scalar(
            db.select(RecipeVersion)
            .where(RecipeVersion.recipe_id == recipe_id)
            .order_by(RecipeVersion.version_number.desc())
            .limit(1)
        )
    return None


def _recipe_dict(recipe):
    if isinstance(recipe, dict):
        return recipe
    if isinstance(recipe, RecipeVersion):
        return {
            "mash_water_l": recipe.mash_water_l,
            "sparge_water_l": recipe.sparge_water_l,
            "ingredients": [
                {
                    "ingredient_type": item.ingredient_type,
                    "amount": item.amount,
                    "unit": item.unit,
                }
                for item in recipe.ingredients
            ],
        }
    return None


def filter_suitable_systems(recipe):
    """Filtert Anlagen anhand der hinterlegten Maximalvolumen."""
    recipe = _recipe_dict(recipe)
    volumes = calculate_recipe_volumes(recipe)
    systems = db.session.scalars(
        db.select(BrewingSystem)
        .options(
            selectinload(BrewingSystem.components),
            selectinload(BrewingSystem.equipment_profile),
        )
        .order_by(BrewingSystem.name, BrewingSystem.id)
    ).all()

    suitable = []
    for system in systems:
        profile = system.equipment_profile
        max_mash = _valid_profile_decimal(profile, "max_mash_l")
        max_kettle = _valid_profile_decimal(profile, "max_kettle_l")
        max_water = _valid_profile_decimal(profile, "max_brewing_water_l")
        if max_water is None or volumes["mash_water_l"] + volumes["sparge_water_l"] > max_water:
            continue
        if max_mash is None or max_kettle is None:
            continue
        if not in_selection_range(volumes["mash_volume_l"], max_mash):
            continue
        assumptions = volumes["assumptions"]
        mash_loss = assumptions["fallback_mash_loss_l"]
        trub_loss = assumptions["fallback_trub_loss_l"]
        if profile is not None:
            if getattr(profile, "mash_loss_l", None) is not None:
                try:
                    mash_loss = _decimal(getattr(profile, "mash_loss_l"))
                    if mash_loss < 0:
                        mash_loss = assumptions["fallback_mash_loss_l"]
                except InvalidOperation:
                    mash_loss = assumptions["fallback_mash_loss_l"]
            if getattr(profile, "trub_loss_l", None) is not None:
                try:
                    trub_loss = _decimal(getattr(profile, "trub_loss_l"))
                    if trub_loss < 0:
                        trub_loss = assumptions["fallback_trub_loss_l"]
                except InvalidOperation:
                    trub_loss = assumptions["fallback_trub_loss_l"]
        preboil_volume = (
            volumes["mash_water_l"]
            + volumes["sparge_water_l"]
            - volumes["grain_mass_kg"]
            * assumptions["grain_water_binding_l_per_kg"]
            - mash_loss
            - trub_loss
        )
        if not in_selection_range(preboil_volume, max_kettle):
            continue
        suitable.append(system)
    return suitable, volumes


def find_suitable_brewing_systems(
    mash_water_l,
    sparge_water_l,
    grain_kg,
):
    """Validiert Tool-Mengen und liefert nur passende Anlagenprofile."""
    values = {}
    for name, value in (
        ("mash_water_l", mash_water_l),
        ("sparge_water_l", sparge_water_l),
        ("grain_kg", grain_kg),
    ):
        if isinstance(value, bool):
            raise ValueError(f"{name} muss eine Zahl sein.")
        try:
            number = _decimal(value)
        except InvalidOperation:
            raise ValueError(f"{name} muss eine Zahl sein.") from None
        if not number.is_finite():
            raise ValueError(f"{name} muss eine endliche Zahl sein.")
        values[name] = number

    if values["mash_water_l"] <= 0:
        raise ValueError("Hauptguss muss größer als null sein.")
    if values["sparge_water_l"] < 0:
        raise ValueError("Nachguss darf nicht negativ sein.")
    if values["grain_kg"] <= 0:
        raise ValueError("Die Gesamtschüttung muss größer als null sein.")

    synthetic_recipe = {
        "mash_water_l": str(values["mash_water_l"]),
        "sparge_water_l": str(values["sparge_water_l"]),
        "ingredients": [{
            "ingredient_type": "malt",
            "amount": str(values["grain_kg"]),
            "unit": "kg",
        }],
    }
    suitable, volumes = filter_suitable_systems(synthetic_recipe)
    if volumes["preboil_volume_l"] <= 0:
        return {
            "status": "clarification_needed",
            "message": (
                "Die Angaben ergeben keine positive Vorkochmenge. "
                "Bitte Hauptguss, Nachguss und Gesamtschüttung prüfen."
            ),
            "mash_water_l": str(values["mash_water_l"]),
            "sparge_water_l": str(values["sparge_water_l"]),
            "grain_kg": str(values["grain_kg"]),
            "assumptions": volumes["assumptions"],
            "systems": [],
        }

    assumptions = volumes["assumptions"]
    logger.info(
        "Anlagentool-Berechnung: mash_water_l=%s sparge_water_l=%s grain_kg=%s "
        "mash_volume_l=%s preboil_volume_l=%s",
        values["mash_water_l"],
        values["sparge_water_l"],
        values["grain_kg"],
        volumes["mash_volume_l"],
        volumes["preboil_volume_l"],
    )
    result_systems = []
    for system in suitable:
        profile = system.equipment_profile
        component_items = [
            {
                "name": component.name,
                "type": component.kind,
                "manufacturer": component.manufacturer,
                "model": component.model,
            }
            for component in system.components
        ]
        result_systems.append({
            "name": system.name,
            "manufacturer": system.manufacturer,
            "model": system.model,
            "max_mash_l": str(profile.max_mash_l),
            "max_kettle_l": str(profile.max_kettle_l),
            "max_brewing_water_l": str(profile.max_brewing_water_l),
            "efficiency_percent": (
                str(profile.efficiency_percent)
                if profile.efficiency_percent is not None else None
            ),
            "components": component_items,
        })

    if not result_systems:
        status = "no_matches"
        message = NO_MATCH_MESSAGE
    else:
        status = "success"
        message = "Passende Anlagen gefunden."
    return {
        "status": status,
        "message": message,
        "mash_water_l": str(values["mash_water_l"]),
        "sparge_water_l": str(values["sparge_water_l"]),
        "grain_kg": str(values["grain_kg"]),
        "mash_volume_l": str(volumes["mash_volume_l"]),
        "preboil_volume_l": str(volumes["preboil_volume_l"]),
        "assumptions": {
            key: str(value)
            for key, value in assumptions.items()
        },
        "systems": result_systems,
    }


def filtered_hardware_context(systems, volumes=None):
    """Erzeugt nur den fuer passende Anlagen nötigen Kontext."""
    if not systems:
        return ""
    entries = ["Gefilterte passende Brauanlagen fuer dieses Rezept:"]
    for system in systems:
        profile = system.equipment_profile
        parts = [f"Anlage: {system.name}"]
        if system.manufacturer:
            parts.append(f"Hersteller: {system.manufacturer}")
        if system.model:
            parts.append(f"Modell: {system.model}")
        if profile:
            for key, label in (
                ("efficiency_percent", "Effizienz Prozent"),
                ("max_mash_l", "Max. Maischevolumen l"),
                ("max_kettle_l", "Max. Kesselvolumen l"),
                ("max_brewing_water_l", "Max. Brauwasser l"),
                ("boiloff_l_per_hour", "Verdampfung l/h"),
                ("trub_loss_l", "Trub-/Läuterverlust l"),
                ("mash_loss_l", "Maischeverlust l"),
            ):
                value = getattr(profile, key, None)
                if value is not None:
                    parts.append(f"{label}: {value}")
            assumptions = volumes["assumptions"] if volumes else volume_assumptions()
            mash_loss = assumptions["fallback_mash_loss_l"]
            trub_loss = assumptions["fallback_trub_loss_l"]
            try:
                if getattr(profile, "mash_loss_l", None) is not None:
                    mash_loss = _decimal(profile.mash_loss_l)
                if getattr(profile, "trub_loss_l", None) is not None:
                    trub_loss = _decimal(profile.trub_loss_l)
            except InvalidOperation:
                pass
            if volumes:
                system_preboil = (
                    volumes["mash_water_l"]
                    + volumes["sparge_water_l"]
                    - volumes["grain_mass_kg"]
                    * assumptions["grain_water_binding_l_per_kg"]
                    - mash_loss
                    - trub_loss
                )
                parts.append(
                    f"Geschätzte Vorkochmenge für diese Anlage: {system_preboil} l"
                )
        for component in system.components:
            values = [
                component.name,
                component.kind,
                component.manufacturer,
                component.model,
            ]
            parts.append(
                "Komponente: "
                + ", ".join(str(value) for value in values if value)
            )
        entries.append("\n".join(parts))
    if volumes:
        entries.append(
            "Auswahlmengen aus dem maßgeblichen Rezepttext: "
            f"Hauptguss {volumes['mash_water_l']} l, "
            f"Nachguss {volumes['sparge_water_l']} l, "
            f"Schüttung {volumes['grain_mass_kg']} kg. "
            f"Geschätztes Maischevolumen {volumes['mash_volume_l']} l, "
            f"Vorkochmenge {volumes['preboil_volume_l']} l. "
            "Verdampfung wurde nicht von der Vorkochmenge abgezogen. "
            "Verlustannahmen: "
            f"Maischeverlust {volumes['assumptions']['fallback_mash_loss_l']} l, "
            f"Läuter-/Trubverlust {volumes['assumptions']['fallback_trub_loss_l']} l, "
            f"Wasserbindung {volumes['assumptions']['grain_water_binding_l_per_kg']} l/kg."
        )
    return "\n\n".join(entries)
