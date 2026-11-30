import json

from jsonschema import Draft202012Validator

from .tools.recipe_tools import get_recipe
from .tools.recipe_validation import validate_recipe


class ToolDispatcher:
    REGISTRY = {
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
    def definitions(cls):
        return [
            tool["definition"]
            for tool in cls.REGISTRY.values()
        ]

    @classmethod
    def execute(cls, name, arguments):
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

        return tool["handler"](**values)

    @staticmethod
    def error(code, message):
        return {
            "error": {
                "code": code,
                "message": message,
            }
        }