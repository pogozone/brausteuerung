import json
from pathlib import Path

import yaml
from flask import current_app
from jsonschema import Draft4Validator
from contextvars import ContextVar

from .brauknecht_client import BrauknechtClient
from .boil_timing import TIMING_RULES, reconcile_boil_timing
from .recipe_draft import draft_payload
from ..api.system_messages import configured_messages
from ..api.role_system import selected_role
from backend.app.core.tracing import span, traced_action
from .context_usage import estimate_context
from .style_catalog import styles, canonical_style, explicit_style, labelled_style, description_for


conversion_request_log = ContextVar("conversion_request_log", default=None)


class ConversionError(Exception):
    pass


class RecipeConversion:
    def convert(self, summary: str, role_id=None, role_enabled=True) -> dict:
        with traced_action("recipe_conversion", {"input_chars": len(summary)}):
            return self._convert(summary, role_id, role_enabled)

    def _convert(self, summary: str, role_id=None, role_enabled=True) -> dict:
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
            catalog = styles()

        with span("recipe_conversion.prompt.build"):
            messages = [
                *([selected_role(role_id)] if role_enabled else []),
                *configured_messages("conversion", role_id, role_enabled=False),
                {"role": "system", "content": (
                    "Erstelle einen speicherbaren Rezeptentwurf mit name und description. "
                    "description beschreibt das konkrete Bier in 2–4 Sätzen: belegte Zutaten, "
                    "beabsichtigter Charakter und bekannte Zielwerte; erfinde keine Aromen oder Messwerte. "
                    "Ordne beer_style wenn möglich einem der folgenden BJCP-2021-Stile "
                    "(Beer Style Compendium) zu und übernimm exakt Code und Stilname. "
                    "Respektiere einen ausdrücklich vereinbarten Bierstil. "
                    "Bei Unsicherheit lass beer_style weg. Stilbereiche sind keine Rezeptzielwerte. "
                    "Bekannte Zutaten und Schritte bleiben erhalten, auch wenn Angaben fehlen.\n"
                    + "Zulässige Stile: " + "; ".join(
                        f"{item['code']} {item['name']}" for item in catalog)
                )},
                {"role": "assistant", "content": summary},
                {"role": "user", "content": (
                    "Wandle das vorstehende Rezept in einen Entwurf mit description um. "
                    "Trage beer_style nur bei eindeutiger Zuordnung ein. "
                    "Gib auch unvollständige Schritte und Zutaten aus.\n"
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

            # The user's explicit, recognized style wins over a model suggestion.
            stated = explicit_style(summary, catalog)
            raw_stated = labelled_style(summary)
            chosen = stated or raw_stated or canonical_style(recipe.get("beer_style"), catalog)
            if chosen:
                recipe["beer_style"] = chosen
            else:
                recipe.pop("beer_style", None)
            try:
                recipe["description"] = description_for(recipe, summary)
            except ValueError as exc:
                raise ConversionError(str(exc)) from exc

            validator = Draft4Validator(schema)
            errors = sorted(validator.iter_errors(recipe), key=lambda error: list(map(str, error.path)))
            if errors:
                detail = "; ".join(f"{'.'.join(map(str, error.path)) or 'Rezept'}: {error.message}"
                                   for error in errors[:5])
                raise ConversionError("Rezept-Schema verletzt: " + detail)
            if recipe.get("steps"):
                reconcile_boil_timing(recipe, summary)
                errors = list(validator.iter_errors(recipe))
                if errors:
                    raise ConversionError("Rezept-Schema nach Prüfung verletzt: " + errors[0].message)
        return recipe

    @staticmethod
    def _collect_response(messages: list[dict]) -> str:
        with span("recipe_conversion.response.process", {
            "message_count": len(messages),
        }):
            return RecipeConversion._collect_stream(messages)

    @staticmethod
    def _collect_stream(messages: list[dict]) -> str:
        client = BrauknechtClient()
        response = client.open_stream(messages, operation="recipe_conversion")
        log = conversion_request_log.get()
        if log is not None and hasattr(client, "last_payload"):
            log.append({"payload": client.last_payload, "context": estimate_context(client.last_payload)})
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

                if log is not None and chunk.get("usage"):
                    log[-1]["usage"] = chunk["usage"]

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
