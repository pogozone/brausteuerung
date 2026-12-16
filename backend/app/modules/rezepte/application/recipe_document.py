"""Erzeugt den durchsuchbaren Text einer Rezeptversion."""

import json


def document(version):
    """Verdichtet ein Rezept einschließlich Wasser, Zutaten und Brauschritten."""
    if version.draft is not None:
        return json.dumps(version.draft.payload, ensure_ascii=False)[:16000]
    values = [
        ("Rezept", version.recipe.display_name),
        ("Version", version.name),
        ("Stil", version.beer_style),
        ("Beschreibung", version.description),
        ("Hauptguss l", version.mash_water_l),
        ("Nachguss l", version.sparge_water_l),
        ("Stammwürze °P", version.target_original_extract_plato),
        ("IBU", version.target_bitterness_ibu),
        ("EBC", version.target_color_ebc),
    ]
    lines = [f"{key}: {value}" for key, value in values if value is not None]
    lines += [
        f"Zutat: {item.name}, {item.amount} {item.unit}, {item.ingredient_type}"
        for item in version.ingredients
    ]
    lines += [
        f"Schritt: {step.name}, {step.temperature_c or ''} °C, "
        f"{step.duration_minutes or ''} min, {step.instructions or ''}"
        for step in version.steps
    ]
    return "\n".join(lines)[:16000]
