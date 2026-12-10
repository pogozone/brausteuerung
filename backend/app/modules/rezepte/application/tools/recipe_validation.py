from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import re

import yaml
from flask import current_app
from jsonschema import Draft4Validator

from ..boil_timing import UNRESOLVED


def validate_recipe(recipe: dict) -> dict:
    """Prüft unabhängige Felder auch dann weiter, wenn Teile des Rezepts fehlen."""
    schema_path = Path(current_app.config["SHARED_DIR"]) / "rezepte/schemas/recipe.form.schema.yaml"
    with schema_path.open(encoding="utf-8") as file:
        schema = yaml.safe_load(file)

    errors, warnings = [], []

    def issue(code, path, message, *, hint=False):
        (warnings if hint else errors).append({"code": code, "path": path, "message": message})

    def blank(value):
        return value is None or isinstance(value, str) and not value.strip()

    def fields(item, definition, path, context=""):
        normalized = {}
        for key, rule in definition["properties"].items():
            if rule.get("type") == "array":
                continue
            value = item.get(key)
            label = rule["title"]
            field_path = f"{path}.{key}"
            if blank(value):
                if key in definition.get("required", []):
                    issue("REQUIRED", field_path, f"{context}{label} fehlt.", hint=field_path != "root.name")
                continue
            if rule.get("type") == "integer" and isinstance(value, str) and re.fullmatch(r"[0-9]{1,10}", value):
                value = int(value)
            if rule.get("pattern", "").startswith("^") and type(value) in (int, float):
                value = str(value)
            if not Draft4Validator(rule).is_valid(value):
                message = f"{label} hat einen ungültigen Wert."
                if key in ("mash_water_l", "amount"):
                    message = f"{label} muss eine Dezimalzahl größer als null sein."
                elif key in ("sparge_water_l", "duration_minutes", "addition_after_minutes"):
                    message = f"{label} muss eine nicht negative Dezimalzahl sein."
                elif "percent" in key:
                    message = f"{label} muss zwischen 0 und 100 liegen."
                issue("SCHEMA_INVALID", field_path, context + message)
                continue
            normalized[key] = value
        return normalized

    def rows(item, key, definition, path):
        value = item.get(key)
        if value is None:
            return []
        if not isinstance(value, list):
            issue("SCHEMA_INVALID", path, "Hier wird eine Liste erwartet.")
            return []
        result = []
        seen = set()
        for index, row in enumerate(value):
            row_path = f"{path}.{index}"
            if not isinstance(row, dict):
                issue("SCHEMA_INVALID", row_path, "Hier wird ein Eintrag mit eigenen Feldern erwartet.")
                continue
            label = f"{definition['title']} {index + 1}"
            if isinstance(row.get("name"), str) and row["name"].strip():
                label += f" ({row['name']})"
            parsed = fields(row, definition, row_path, f"{label}: ")
            position = parsed.get("position")
            if position in seen:
                issue("DUPLICATE_POSITION", f"{row_path}.position", f"Die Position {position} kommt mehrfach vor.")
            if position is not None:
                seen.add(position)
            result.append((row_path, row, parsed))
        return result

    def number(item, key):
        return Decimal(item[key]) if key in item else None

    if not isinstance(recipe, dict):
        issue("SCHEMA_INVALID", "root", "Ein Rezeptobjekt wird erwartet.")
        return {"valid": False, "errors": errors, "warnings": warnings}

    targets = fields(recipe, schema, "root")
    if not blank(recipe.get("batch_volume_l")) and not Draft4Validator({
        "type": "string", "pattern": r"^(0|[1-9][0-9]{0,6})(\.[0-9]{1,3})?$",
        "not": {"pattern": r"^0(\.0+)?$"},
    }).is_valid(str(recipe["batch_volume_l"])):
        issue("SCHEMA_INVALID", "root.batch_volume_l", "Die Ausschlagmenge muss eine Dezimalzahl größer als null sein.")
    for key in ("mash_water_l", "sparge_water_l", "target_original_extract_plato",
                "target_final_extract_plato", "target_abv_percent", "target_bitterness_ibu",
                "target_color_ebc"):
        if blank(recipe.get(key)):
            issue("VALUE_UNKNOWN", f"root.{key}", f"{schema['properties'][key]['title']} fehlt.", hint=True)
    original = number(targets, "target_original_extract_plato")
    final = number(targets, "target_final_extract_plato")
    if original is not None and final is not None and final > original:
        issue("FINAL_EXTRACT_ABOVE_ORIGINAL", "root.target_final_extract_plato",
              f"Der Restextrakt ({final} °P) liegt über der Stammwürze ({original} °P).")
    alcohol = number(targets, "target_abv_percent")
    if original is not None and final == original and alcohol is not None and alcohol > 0:
        issue("ALCOHOL_WITHOUT_EXTRACT_DROP", "root.target_abv_percent",
              "Bei gleicher Stammwürze und gleichem Restextrakt passt ein positiver Zielalkoholgehalt nicht.")

    definitions = schema["definitions"]
    ingredients = rows(recipe, "ingredients", definitions["ingredient"], "root.ingredients")
    steps = rows(recipe, "steps", definitions["step"], "root.steps")
    if not ingredients and not recipe.get("ingredients"):
        issue("NO_INGREDIENTS", "root.ingredients", "Es sind noch keine Zutaten erfasst.", hint=True)
    if not steps and not recipe.get("steps"):
        issue("NO_STEPS", "root.steps", "Es sind noch keine Brauschritte erfasst.", hint=True)
    positions = Counter(item["position"] for _, _, item in ingredients if "position" in item)
    by_position = {item["position"]: item for _, _, item in ingredients if "position" in item}
    amounts = defaultdict(Decimal)

    for step_path, step, parsed in steps:
        duration = number(parsed, "duration_minutes")
        step_label = f"Brauschritt {parsed.get('position', int(step_path.split('.')[-1]) + 1)}"
        if parsed.get("name"):
            step_label += f" ({parsed['name']})"
        temperature = number(parsed, "temperature_c")
        if temperature is not None and temperature < Decimal("-273.15"):
            issue("TEMPERATURE_BELOW_ABSOLUTE_ZERO", f"{step_path}.temperature_c",
                  f"{step_label}: Die Temperatur liegt unter dem absoluten Nullpunkt.")
        if parsed.get("completion_type") == "duration" and blank(step.get("duration_minutes")):
            issue("DURATION_REQUIRED", f"{step_path}.duration_minutes",
                  f"{step_label} endet nach Zeitablauf. Die Schrittdauer fehlt.")
        if parsed.get("completion_type") == "measurement" and blank(step.get("completion_note")):
            issue("MEASUREMENT_CONDITION_UNKNOWN", f"{step_path}.completion_note",
                  f"{step_label} endet nach einer Messung. Die Abschlussbedingung fehlt.", hint=True)
        for path, addition, values in rows(step, "additions", definitions["addition"], f"{step_path}.additions"):
            position = values.get("ingredient_position")
            ingredient = by_position.get(position, {})
            addition_label = f"{step_label}, Zugabe {values.get('position', int(path.split('.')[-1]) + 1)}"
            if positions[position] == 1 and ingredient.get("name"):
                addition_label += f" ({ingredient['name']})"
            if position is not None and positions[position] == 0:
                issue("UNKNOWN_INGREDIENT", f"{path}.ingredient_position",
                      f"{addition_label} verweist auf die fehlende Zutat {position}.")
            elif positions[position] > 1:
                issue("AMBIGUOUS_INGREDIENT", f"{path}.ingredient_position",
                      f"{addition_label} verweist auf die mehrfach vergebene Zutatenposition {position}.")
            elif position is not None and "amount" in values:
                amounts[position] += number(values, "amount")

            after = number(values, "addition_after_minutes")
            time_path = f"{path}.addition_after_minutes"
            if (duration is None or after is None) and str(addition.get("notes") or "").startswith(UNRESOLVED):
                issue("UNRESOLVED_ADDITION_TIMING", time_path,
                      f"{addition_label}: Schrittdauer und Zugabezeitpunkt ab Schrittbeginn abgleichen.", hint=True)
            elif after is not None and duration is None and blank(step.get("duration_minutes")):
                issue("STEP_DURATION_UNKNOWN", f"{step_path}.duration_minutes",
                      f"{addition_label}: Ohne Schrittdauer lässt sich der Zugabezeitpunkt nicht einordnen.", hint=True)
            if after is not None and duration is not None and after > duration:
                issue("ADDITION_AFTER_END", time_path,
                      f"{addition_label}: Minute {after} ab Schrittbeginn liegt nach dem Schrittende bei Minute {duration}.")

    for path, _, item in ingredients:
        position = item.get("position")
        total = number(item, "amount")
        if positions[position] == 1 and total is not None and amounts[position] > total:
            issue("AMOUNT_EXCEEDED", f"{path}.amount",
                  f"Die Zugaben für {item.get('name', f'Zutat {position}')} ergeben {amounts[position]} "
                  f"{item.get('unit', '')}. Erfasst sind {total} {item.get('unit', '')}.")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "scope": "Plausibilität der erfassten Rezeptdaten.",
    }
