from pathlib import Path

import requests
import yaml
from flask import current_app
from flask.views import MethodView


class RecipeEditView(MethodView):
    def get(self, recipe_id):
        url = (
            current_app.config["BACKEND_API_URL"].rstrip("/")
            + f"/rezepte/{recipe_id}"
        )

        try:
            response = requests.get(url, timeout=(5, 15))
        except requests.RequestException:
            return {"error": "Das Backend ist nicht erreichbar."}, 502

        if response.status_code == 404:
            return {"error": "Das Rezept wurde nicht gefunden."}, 404

        if not response.ok:
            return {"error": "Das Rezept konnte nicht geladen werden."}, 502

        try:
            recipe = response.json()
        except ValueError:
            return {"error": "Das Backend hat kein gültiges JSON geliefert."}, 502

        versions = recipe.get("versions", [])

        if not versions:
            return {"error": "Das Rezept enthält keine Version."}, 422

        version = max(
            versions,
            key=lambda item: item["version_number"],
        )
        if "draft" in version:
            return {
                "recipe_id": recipe["id"],
                "version_number": version["version_number"],
                "recipe": version["draft"],
            }

        schema_path = (
            Path(current_app.config["SHARED_DIR"])
            / "rezepte"
            / "schemas"
            / "recipe.form.schema.yaml"
        )

        with schema_path.open(encoding="utf-8") as file:
            schema = yaml.safe_load(file)

        # Die API verwendet für den Versionsnamen ebenfalls "name".
        data = {
            **version,
            "name": recipe["name"],
            "version_name": version["name"],
        }

        # Alle skalaren Formularfelder auch bei älteren oder leeren Datensätzen anzeigen.
        for name, field in schema.get("properties", {}).items():
            if field.get("type") == "string" and data.get(name) is None:
                data[name] = ""

        # Zugaben bei Bedarf von Datenbank-IDs auf Zutatenpositionen abbilden.
        ingredient_positions = {
            ingredient["id"]: ingredient["position"]
            for ingredient in version.get("ingredients", [])
        }

        for step in data.get("steps", []):
            for addition in step.get("additions", []):
                if "ingredient_position" not in addition:
                    ingredient_id = addition.get("recipe_ingredient_id")

                    if ingredient_id not in ingredient_positions:
                        return {
                            "error": "Eine Zutatenzugabe konnte keiner Zutat zugeordnet werden."
                        }, 422

                    addition["ingredient_position"] = (
                        ingredient_positions[ingredient_id]
                    )

        return {
            "recipe_id": recipe["id"],
            "version_number": version["version_number"],
            "recipe": self.form_data(data, schema, schema),
        }

    @classmethod
    def form_data(cls, value, definition, schema):
        """Nur Formularfelder übernehmen; unbekannte und null-Felder weglassen."""
        if "$ref" in definition:
            reference = schema

            for part in definition["$ref"].removeprefix("#/").split("/"):
                reference = reference[part]

            definition = reference

        if definition.get("type") == "object":
            return {
                name: cls.form_data(value[name], field, schema)
                for name, field in definition.get("properties", {}).items()
                if name in value and value[name] is not None
            }

        if definition.get("type") == "array":
            return [
                cls.form_data(item, definition["items"], schema)
                for item in value
            ]

        return value
