"""Skaliert einen Rezeptentwurf anhand geplanter Haupt- und Nachgüsse."""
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


def adapt(version, profile, mash_water, sparge_water):
    """Skaliert Zutaten nach geplantem Gesamtwasser und prüft sichere Grenzen."""
    original_mash = number(version.get("mash_water_l"), "Hauptguss im Ausgangsrezept", True)
    original_sparge = number(version.get("sparge_water_l"), "Nachguss im Ausgangsrezept", True, allow_zero=True)
    mash = number(mash_water, "Geplanter Hauptguss", True)
    sparge = number(sparge_water, "Geplanter Nachguss", True, allow_zero=True)
    from .tools.brewing_water import check_system_water
    water_check = check_system_water(mash, sparge, profile.get("max_brewing_water_l"))
    if water_check == "ausgeschlossen":
        raise ValueError("Hauptguss und Nachguss überschreiten die maximale Menge Brauwasser der Anlage.")
    if profile.get("max_mash_l") in (None, ""):
        raise ValueError("Für die Umrechnung fehlt das maximale Maischevolumen der Brauanlage. Bitte in der Hardware ergänzen.")
    if profile.get("max_kettle_l") in (None, ""):
        raise ValueError("Für die Umrechnung fehlt das maximale Kochvolumen der Brauanlage. Bitte in der Hardware ergänzen.")
    max_mash = number(profile["max_mash_l"], "Maximales Maischevolumen", True)
    max_kettle = number(profile["max_kettle_l"], "Maximales Kochvolumen", True)
    factor = (mash + sparge) / (original_mash + original_sparge)
    warnings = ["Mengen nach Gesamtwasser skaliert: Stammwürze und IBU sind Ziele, keine berechneten Zusagen."]
    if water_check == "nicht prüfbar":
        warnings.append("Brauwassergrenze nicht prüfbar: maximale Menge Brauwasser der Anlage ist nicht hinterlegt.")
    if mash >= max_mash:
        warnings.append("Hauptguss erreicht oder übersteigt bereits ohne Schüttung das maximale Maischevolumen.")
    else:
        warnings.append("Maischevolumen einschließlich Schüttung prüfen; die tatsächliche Verdrängung ist hier nicht bekannt.")
    if mash + sparge > max_kettle:
        warnings.append("Gesamtwasser übersteigt das Kochvolumen. Wie viel Würze tatsächlich vor dem Kochen ankommt, ist unbekannt; Kesselgrenze prüfen.")
    if original_mash * sparge != original_sparge * mash:
        warnings.append("Das Verhältnis von Hauptguss zu Nachguss weicht vom Ausgangsrezept ab.")
    if any("hop" in (i.get("ingredient_type") or "").lower() for i in version.get("ingredients", [])):
        warnings.append("Hopfen linear skaliert; IBU und Hopfenausnutzung am Brautag prüfen.")
    if any(any(word in (i.get("ingredient_type") or "").lower() for word in ("hefe", "yeast")) for i in version.get("ingredients", [])):
        warnings.append("Hefe linear skaliert; Anstellrate und Packungsgröße prüfen.")
    ingredients = []
    for ingredient in version.get("ingredients", []):
        item = dict(ingredient)
        item["amount"] = shown(number(item.get("amount"), "Zutatenmenge", True) * factor)
        ingredients.append(item)
    steps = []
    for step in version.get("steps", []):
        item = dict(step)
        item["additions"] = []
        for addition in step.get("additions", []):
            value = dict(addition)
            value["amount"] = shown(number(value.get("amount"), "Zugabemenge", True) * factor)
            item["additions"].append(value)
        steps.append(item)
    return {
        "source_version_id": version["id"], "mash_water_l": shown(mash),
        "sparge_water_l": shown(sparge), "water_factor": shown(factor),
        "brauwasser_gesamt_l": shown(mash + sparge), "water_check": water_check,
        "target_original_extract_plato": str(version.get("target_original_extract_plato")) if version.get("target_original_extract_plato") is not None else None,
        "target_bitterness_ibu": str(version.get("target_bitterness_ibu")) if version.get("target_bitterness_ibu") is not None else None,
        "ingredients": ingredients, "steps": steps, "warnings": warnings,
    }
