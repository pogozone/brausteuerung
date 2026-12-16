"""Berechnet eine Anlagenanpassung ohne unbelegte Verlustannahmen."""
from decimal import Decimal, InvalidOperation


def number(value, label, required=False, allow_zero=False):
    """Prüft einen endlichen Planwert ohne verdeckte Standardannahmen."""
    if value in (None, ""):
        if required:
            raise ValueError(f"{label} fehlt.")
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError) as exc:
        raise ValueError(f"{label} muss eine Zahl sein.") from exc
    if not result.is_finite() or result < 0 or (result == 0 and not allow_zero):
        raise ValueError(f"{label} muss {'mindestens null' if allow_zero else 'größer als null'} sein.")
    return result


def require_adaptable(version):
    """Prüft die Daten, die bei der Anlagenanpassung weiterverwendet werden."""
    from .tools.recipe_tools import editor_payload
    from .tools.recipe_validation import validate_recipe

    data = editor_payload(version.recipe, version)
    number(data.get("mash_water_l"), "Hauptguss im Ausgangsrezept", True)
    number(data.get("sparge_water_l"), "Nachguss im Ausgangsrezept", True, allow_zero=True)
    if not data.get("ingredients"):
        raise ValueError("Für die Anlagenanpassung fehlt mindestens eine Zutat mit Menge und Einheit.")
    findings = validate_recipe(data)
    required_prefixes = ("root.ingredients.", "root.steps.")
    relevant_warnings = [item for item in findings["warnings"] if item["code"] == "REQUIRED"]
    for issue in (*findings["errors"], *relevant_warnings):
        if issue["path"].startswith(required_prefixes) or issue["path"] in {
            "root.mash_water_l", "root.sparge_water_l",
        }:
            raise ValueError(issue["message"])
    if version.draft and version.draft.projection_error:
        raise ValueError(f"Anlagenanpassung benötigt auswertbare Rezeptdaten. {version.draft.projection_error}")


def shown(value):
    """Formatiert geplante Mengen mit drei Nachkommastellen."""
    return str(value.quantize(Decimal("0.001")))


def scaled_amount(value, factor):
    """Hält die vier Stellen der Zutaten- und Zugabenspalten ein."""
    amount = (number(value, "Menge", True) * factor).quantize(Decimal("0.0001"))
    if amount <= 0:
        raise ValueError("Eine skalierte Zutat oder Zugabe würde auf null gerundet. Bitte eine größere Brauwassermenge wählen.")
    return str(amount)


def water_limit(profile, requested=None):
    """Nutzt standardmäßig das gesamte verfügbare Brauwasser."""
    actual = number(profile.get("max_brewing_water_l"), "Maximale Brauwassermenge der Anlage", True)
    selected = number(requested, "Gewählte Brauwassermenge") if requested not in (None, "") else actual
    if selected > actual:
        raise ValueError("Die gewählte Brauwassermenge übersteigt die Anlagengrenze.")
    return selected


def adapt(version, profile, requested_limit=None):
    """Skaliert die Güsse im Ausgangsverhältnis auf die gewählte Wassermenge."""
    original_mash = number(version.get("mash_water_l"), "Hauptguss im Ausgangsrezept", True)
    original_sparge = number(version.get("sparge_water_l"), "Nachguss im Ausgangsrezept", True, allow_zero=True)
    total = water_limit(profile, requested_limit)
    max_mash = number(profile.get("max_mash_l"), "Maximales Maischevolumen", True)
    max_kettle = number(profile.get("max_kettle_l"), "Maximales Kochvolumen", True)
    factor = total / (original_mash + original_sparge)
    mash = (original_mash * factor).quantize(Decimal("0.001"))
    sparge = total - mash
    if mash >= max_mash:
        raise ValueError("Der Hauptguss erreicht das maximale Maischevolumen bereits ohne Schüttung. Eine sichere Aufteilung ist ohne Verdrängungsdaten nicht berechenbar; bitte eine niedrigere Brauwassermenge wählen.")
    warnings = ["Hauptguss/Nachguss im Verhältnis des Ausgangsrezepts skaliert; Stammwürze, IBU und EBC bleiben Zielwerte.",
                "Maischevolumen mit Schüttung nicht sicher prüfbar: Verdrängung der Zutaten ist unbekannt.",
                "Kochkesselgrenze nicht sicher prüfbar: Wasserbindung, Totraum und Verluste sind unbekannt; tatsächliches Kochvolumen vor Ort prüfen."]
    if any("hop" in (i.get("ingredient_type") or "").lower() for i in version.get("ingredients", [])):
        warnings.append("Hopfen linear skaliert; IBU und Hopfenausnutzung am Brautag prüfen.")
    if any(any(word in (i.get("ingredient_type") or "").lower() for word in ("hefe", "yeast")) for i in version.get("ingredients", [])):
        warnings.append("Hefe linear skaliert; Anstellrate und Packungsgröße prüfen.")
    ingredients = []
    for ingredient in version.get("ingredients", []):
        item = dict(ingredient)
        item["amount"] = scaled_amount(item.get("amount"), factor)
        ingredients.append(item)
    steps = []
    for step in version.get("steps", []):
        item = dict(step)
        item["additions"] = []
        for addition in step.get("additions", []):
            value = dict(addition)
            value["amount"] = scaled_amount(value.get("amount"), factor)
            item["additions"].append(value)
        steps.append(item)
    return {
        "source_version_id": version["id"], "mash_water_l": shown(mash),
        "sparge_water_l": shown(sparge), "water_factor": shown(factor),
        "brauwasser_gesamt_l": shown(total), "water_limit_l": shown(total), "water_check": "innerhalb der Brauwassergrenze",
        "target_original_extract_plato": str(version.get("target_original_extract_plato")) if version.get("target_original_extract_plato") is not None else None,
        "target_bitterness_ibu": str(version.get("target_bitterness_ibu")) if version.get("target_bitterness_ibu") is not None else None,
        "ingredients": ingredients, "steps": steps, "warnings": warnings,
    }
