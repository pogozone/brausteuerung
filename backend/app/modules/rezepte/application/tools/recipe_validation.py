from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import yaml
from flask import current_app
from jsonschema import Draft4Validator


def validate_recipe(recipe: dict) -> dict:
    errors = []
    warnings = []

    def issue(target, code, path, message):
        target.append({
            "code": code,
            "path": path,
            "message": message,
        })

    def result():
        return {
            "valid": not errors,
            "errors": errors,
            "warnings": warnings,
            "scope": (
                "Formularschema und technische Konsistenz; "
                "keine braufachliche Gesamtbewertung."
            ),
        }

    schema_path = (
        Path(current_app.config["SHARED_DIR"])
        / "rezepte"
        / "schemas"
        / "recipe.form.schema.yaml"
    )

    with schema_path.open(encoding="utf-8") as file:
        schema = yaml.safe_load(file)

    Draft4Validator.check_schema(schema)

    # Zunächst Datentypen, Pflichtfelder und Werteformate prüfen.
    for error in Draft4Validator(schema).iter_errors(recipe):
        path = ".".join([
            "root",
            *map(str, error.absolute_path),
        ])

        if error.validator == "required" and isinstance(error.instance, dict):
            for key in error.validator_value:
                if key not in error.instance:
                    issue(
                        errors,
                        "REQUIRED",
                        f"{path}.{key}",
                        "Eine Pflichtangabe fehlt.",
                    )
        else:
            issue(
                errors,
                "SCHEMA_INVALID",
                path,
                "Die Angabe entspricht nicht dem Rezeptschema.",
            )

    # Weitere Prüfungen benötigen strukturell gültige Daten.
    if errors:
        return result()

    ingredients = recipe.get("ingredients", [])
    steps = recipe.get("steps", [])

    def check_positions(items, path):
        seen = set()

        for index, item in enumerate(items):
            position = item["position"]

            if position in seen:
                issue(
                    errors,
                    "DUPLICATE_POSITION",
                    f"{path}.{index}.position",
                    f"Die Position {position} kommt mehrfach vor.",
                )

            seen.add(position)

    check_positions(ingredients, "root.ingredients")
    check_positions(steps, "root.steps")

    by_position = {
        ingredient["position"]: ingredient
        for ingredient in ingredients
    }

    duplicate_ingredients = len(by_position) != len(ingredients)
    amounts = defaultdict(Decimal)

    for index, step in enumerate(steps):
        path = f"root.steps.{index}"

        duration = (
            Decimal(step["duration_minutes"])
            if "duration_minutes" in step
            else None
        )

        if (
            step.get("completion_type", "manual") == "duration"
            and duration is None
        ):
            issue(
                errors,
                "DURATION_REQUIRED",
                f"{path}.duration_minutes",
                "Ein zeitgesteuerter Schritt benötigt eine Dauer.",
            )

        additions = step.get("additions", [])
        check_positions(additions, f"{path}.additions")

        for addition_index, addition in enumerate(additions):
            addition_path = f"{path}.additions.{addition_index}"
            position = addition["ingredient_position"]

            if position not in by_position:
                issue(
                    errors,
                    "UNKNOWN_INGREDIENT",
                    f"{addition_path}.ingredient_position",
                    f"Die Zutat mit Position {position} existiert nicht.",
                )
            elif not duplicate_ingredients:
                amounts[position] += Decimal(addition["amount"])

            after = (
                Decimal(addition["addition_after_minutes"])
                if "addition_after_minutes" in addition
                else None
            )

            if (
                after is not None
                and duration is not None
                and after > duration
            ):
                issue(
                    errors,
                    "ADDITION_AFTER_END",
                    f"{addition_path}.addition_after_minutes",
                    f"Die Zugabe nach {after} Minuten liegt nach "
                    f"dem Schrittende bei {duration} Minuten.",
                )

    # Bei doppelten Zutatenpositionen wäre die Zuordnung mehrdeutig.
    if not duplicate_ingredients:
        for index, ingredient in enumerate(ingredients):
            used = amounts[ingredient["position"]]
            total = Decimal(ingredient["amount"])

            if used > total:
                issue(
                    errors,
                    "AMOUNT_EXCEEDED",
                    f"root.ingredients.{index}.amount",
                    f"Die Zugaben für {ingredient['name']} ergeben "
                    f"{used} {ingredient['unit']}; erfasst sind nur "
                    f"{total} {ingredient['unit']}.",
                )

    if not ingredients:
        issue(
            warnings,
            "NO_INGREDIENTS",
            "root.ingredients",
            "Es sind noch keine Zutaten erfasst.",
        )

    if not steps:
        issue(
            warnings,
            "NO_STEPS",
            "root.steps",
            "Es sind noch keine Brauschritte erfasst.",
        )

    return result()