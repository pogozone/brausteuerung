import json

from jsonschema import Draft202012Validator

from .tools.recipe_tools import get_recipe
from .tools.recipe_validation import validate_recipe
from .tools.brewing_water import find_suitable_brewing_systems


class ToolDispatcher:
    CHAT_TOOLS = ("search_recipes", "get_recipe_details")
    REGISTRY = {
        "search_recipes": {"handler": None, "definition": {"type": "function", "function": {
            "name": "search_recipes", "description": "Zeigt ausschließlich die vom Nutzer freigegebenen Rezepttreffer mit Herkunft an.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}}},
        "get_recipe_details": {"handler": None, "definition": {"type": "function", "function": {
            "name": "get_recipe_details", "description": "Lädt nur eine vom Nutzer freigegebene Rezeptversion mit Zutaten und Schritten.",
            "parameters": {"type": "object", "properties": {"version_id": {"type": "integer", "minimum": 1}},
                           "required": ["version_id"], "additionalProperties": False}}}},
        "find_suitable_brewing_systems": {
            "handler": find_suitable_brewing_systems,
            "definition": {"type": "function", "function": {
                "name": "find_suitable_brewing_systems",
                "description": "Prüft passende Brauanlagen anhand von Hauptguss plus Nachguss. Verwende ausschließlich eindeutige Mengen aus dem maßgeblichen Rezepttext; frage bei fehlenden oder widersprüchlichen Mengen nach. Empfiehl nur Anlagen aus dem Tool-Ergebnis. Die Prüfung des Maische- und Kochvolumens bleibt zusätzlich erforderlich.",
                "parameters": {"type": "object", "properties": {
                    "mash_water_l": {"type": "number", "exclusiveMinimum": 0, "description": "Hauptguss in Litern"},
                    "sparge_water_l": {"type": "number", "minimum": 0, "description": "Nachguss in Litern"},
                }, "required": ["mash_water_l", "sparge_water_l"], "additionalProperties": False},
            }},
        },
        "get_recipe": {
            "handler": get_recipe,
            "definition": {
                "type": "function",
                "function": {
                    "name": "get_recipe",
                    "description": (
                        "Lädt ein gespeichertes Braurezept einschließlich "
                        "Zutaten, Brauschritten und Zugaben. "
                        "Ohne version_number wird die neueste Version geladen."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "recipe_id": {
                                "type": "integer",
                                "minimum": 1,
                                "description": "Datenbank-ID des Rezepts.",
                            },
                            "version_number": {
                                "type": "integer",
                                "minimum": 1,
                                "description": (
                                    "Optional: Versionsnummer innerhalb "
                                    "des Rezepts, keine Datenbank-ID."
                                ),
                            },
                        },
                        "required": ["recipe_id"],
                        "additionalProperties": False,
                    },
                },
            },
        },

        "validate_recipe": {
            "handler": validate_recipe,
            "definition": {
                "type": "function",
                "function": {
                    "name": "validate_recipe",
                    "description": (
                        "Prüft einen Rezeptentwurf auf Schemafehler, "
                        "doppelte Positionen, unbekannte Zutatenverweise, "
                        "überschrittene Zutatenmengen und Zugaben nach "
                        "Schrittende. Verändert das Rezept nicht. "
                        "Übergebe den tatsächlichen Rezeptstand ohne "
                        "erfundene Ergänzungen. Erwartet das flache "
                        "Formularformat mit name, ingredients und steps; "
                        "Dezimalwerte als Strings. "
                        "ingredient_position verweist auf die Position "
                        "einer Zutat, nicht auf deren Datenbank-ID. "
                        "Fehlende optionale Angaben weglassen. "
                        "Keine braufachliche Gesamtbewertung."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "recipe": {
                                "type": "object",
                                "description": (
                                    "Rezept im Formularformat. "
                                    "Das vollständige Rezeptschema wird "
                                    "innerhalb des Tools geprüft."
                                ),
                            },
                        },
                        "required": ["recipe"],
                        "additionalProperties": False,
                    },
                },
            },
        },
    }

    @classmethod
    def definitions(cls, selected=None):
        return [
            tool["definition"]
            for name, tool in cls.REGISTRY.items() if selected is None or name in selected
        ]

    @classmethod
    def execute(cls, name, arguments, allowed_recipes=None):
        if not isinstance(name, str) or name not in cls.REGISTRY:
            return cls.error(
                "UNKNOWN_TOOL",
                "Dieses Tool ist nicht registriert.",
            )

        if not isinstance(arguments, str):
            return cls.error(
                "INVALID_ARGUMENTS",
                "Tool-Argumente müssen als JSON-Text vorliegen.",
            )

        try:
            values = json.loads(arguments)
        except ValueError:
            return cls.error(
                "INVALID_JSON",
                "Die Tool-Argumente enthalten kein gültiges JSON.",
            )

        tool = cls.REGISTRY[name]
        schema = tool["definition"]["function"]["parameters"]

        if not Draft202012Validator(schema).is_valid(values):
            return cls.error(
                "INVALID_ARGUMENTS",
                f"Die Argumente entsprechen nicht der Definition von {name}.",
            )

        if name in cls.CHAT_TOOLS:
            if allowed_recipes is None:
                return cls.error("RAG_DISABLED", "Rezept-RAG ist ausgeschaltet.")
            if name == "search_recipes":
                return [{key: value for key, value in hit.items() if key != "text"}
                        for hit in allowed_recipes.values()]
            hit = allowed_recipes.get(values["version_id"])
            if hit is None:
                return cls.error("RECIPE_NOT_ALLOWED", "Diese Rezeptversion wurde nicht freigegeben.")
            return {"source": {key: value for key, value in hit.items() if key != "text"},
                    "recipe": get_recipe(hit["recipe_id"], hit["version"])}
        return tool["handler"](**values)

    @staticmethod
    def error(code, message):
        return {
            "error": {
                "code": code,
                "message": message,
            }
        }
