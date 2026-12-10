import json
from pathlib import Path

import yaml
from flask import current_app
from jsonschema import Draft4Validator

from .brauknecht_client import BrauknechtClient
from .boil_timing import TIMING_RULES, reconcile_boil_timing
from .recipe_draft import draft_payload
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
            for definition in schema["definitions"].values():
                definition.pop("required", None)
            Draft4Validator.check_schema(schema)

        with span("recipe_conversion.prompt.build"):
            messages = [
                *configured_messages("conversion", role_id),
                {"role": "system", "content": (
                    "Die Ausgabe ist ein speicherbarer Rezeptentwurf. Nur ein nicht leerer "
                    "Rezeptname ist erforderlich. Gib vorhandene Angaben auch dann aus, wenn "
                    "Zutaten, Mengen oder Brauschritte fehlen. Lass unbekannte Angaben weg."
                )},
                {"role": "assistant", "content": summary},
                {"role": "user", "content": (
                    "Wandle das vorstehende Rezept in einen Entwurf um. Nur der Rezeptname "
                    "ist erforderlich. Gib auch unvollständige Schritte und Zutaten aus.\n"
                    + TIMING_RULES + "\n"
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

            try:
                recipe = draft_payload(recipe)
            except ValueError as exc:
                raise ConversionError(str(exc)) from exc

            if recipe.get("steps") and Draft4Validator(schema).is_valid(recipe):
                reconcile_boil_timing(recipe, summary)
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
