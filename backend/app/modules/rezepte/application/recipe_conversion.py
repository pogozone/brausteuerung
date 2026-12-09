import json
from pathlib import Path

import yaml
from flask import current_app
from jsonschema import Draft4Validator

from .brauknecht_client import BrauknechtClient
from ..api.system_messages import configured_messages
from backend.app.core.tracing import span, traced_action


class ConversionError(Exception):
    pass


class RecipeConversion:
    def convert(self, summary: str, role_id=None) -> dict:
        with traced_action("recipe_conversion", {"input_chars": len(summary)}):
            return self._convert(summary, role_id)

    def _convert(self, summary: str, role_id=None) -> dict:
        shared_dir = Path(current_app.config["SHARED_DIR"])

        schema_path = (
            shared_dir
            / "rezepte"
            / "schemas"
            / "recipe.form.schema.yaml"
        )

        with span("recipe_conversion.schema.load"):
            with schema_path.open(encoding="utf-8") as file:
                schema = yaml.safe_load(file)
            Draft4Validator.check_schema(schema)

        with span("recipe_conversion.prompt.build"):
            messages = [
                *configured_messages("conversion", role_id),
                {"role": "assistant", "content": summary},
                {"role": "user", "content": (
                    "Wandle das vorstehende Rezept in dieses Schema um:\n"
                    + json.dumps(schema, ensure_ascii=False)
                )},
            ]

        raw = self._collect_response(messages)

        with span("recipe_conversion.response.validate", {"context_chars": len(raw)}):
            try:
                recipe = json.loads(raw)
            except ValueError as exc:
                raise ConversionError(
                    "Die KI hat kein gültiges JSON geliefert. "
                    "Bitte die Umwandlung erneut versuchen."
                ) from exc

            if not isinstance(recipe, dict):
                raise ConversionError("Die KI hat kein Rezeptobjekt geliefert.")

            if "error" in recipe:
                message = recipe["error"]
                raise ConversionError(
                    message
                    if isinstance(message, str)
                    else "Die Rezeptangaben sind unvollständig."
                )

            errors = list(Draft4Validator(schema).iter_errors(recipe))

            if errors:
                paths = sorted({
                    ".".join(map(str, error.absolute_path)) or "Rezept"
                    for error in errors
                })

                raise ConversionError(
                    "Die KI-Antwort entspricht nicht dem Rezeptschema. "
                    "Betroffene Felder: " + ", ".join(paths)
                )

            if not isinstance(recipe.get("steps"), list) or not recipe["steps"]:
                raise ConversionError(
                    "Die KI hat keine Brauschritte geliefert. "
                    "Bitte den Rezeptstand mit den Brauschritten zusammenfassen "
                    "und erneut umwandeln."
                )

            self._check_positions(recipe)
        return recipe

    @staticmethod
    def _collect_response(messages: list[dict]) -> str:
        with span("recipe_conversion.response.process", {
            "message_count": len(messages),
        }):
            return RecipeConversion._collect_stream(messages)

    @staticmethod
    def _collect_stream(messages: list[dict]) -> str:
        response = BrauknechtClient().open_stream(messages, operation="recipe_conversion")
        fragments = []
        completed = False

        try:
            for line in response.iter_lines():
                if not line.startswith(b"data:"):
                    continue

                data = line[5:].strip()

                if data == b"[DONE]":
                    completed = True
                    break

                try:
                    chunk = json.loads(data)
                except ValueError as exc:
                    raise ConversionError(
                        "Die Antwort des KI-Anbieters ist ungültig."
                    ) from exc

                if not isinstance(chunk, dict):
                    raise ConversionError(
                        "Die Antwort des KI-Anbieters ist ungültig."
                    )

                if chunk.get("error"):
                    raise ConversionError(
                        "Der KI-Anbieter hat die Umwandlung abgebrochen."
                    )

                choices = chunk.get("choices") or []

                if choices:
                    choice = choices[0]

                    if choice.get("finish_reason") in (
                        "length",
                        "content_filter",
                        "error",
                    ):
                        raise ConversionError(
                            "Die KI konnte das Rezept nicht vollständig ausgeben."
                        )

                    content = choice.get("delta", {}).get("content")

                    if isinstance(content, str):
                        fragments.append(content)

        finally:
            response.close()

        if not completed or not fragments:
            raise ConversionError(
                "Die KI-Antwort wurde nicht vollständig empfangen."
            )

        return "".join(fragments)

    @staticmethod
    def _check_positions(recipe: dict) -> None:
        def positions(items, label):
            values = [item["position"] for item in items]

            if len(values) != len(set(values)):
                raise ConversionError(
                    f"Doppelte Positionen in {label}."
                )

            return set(values)

        ingredients = recipe.get("ingredients", [])
        steps = recipe.get("steps", [])

        ingredient_positions = positions(ingredients, "Zutaten")
        positions(steps, "Brauschritten")

        for step in steps:
            additions = step.get("additions", [])

            positions(
                additions,
                f"Zugaben von Schritt {step['position']}",
            )

            for addition in additions:
                if addition["ingredient_position"] not in ingredient_positions:
                    raise ConversionError(
                        f"Schritt {step['position']} verweist "
                        "auf eine nicht vorhandene Zutat."
                    )