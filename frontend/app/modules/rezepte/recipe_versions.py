import requests
from flask import current_app
from flask.views import MethodView


class RecipeVersionsView(MethodView):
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
            return {"error": "Die Versionen konnten nicht geladen werden."}, 502

        try:
            recipe = response.json()

            versions = [
                {
                    "id": version["id"],
                    "version_number": version["version_number"],
                    "name": version["name"],
                    "status": version["status"],
                    "created_at": version.get("created_at"),
                }
                for version in recipe.get("versions", [])
            ]

            versions.sort(
                key=lambda version: version["version_number"],
                reverse=True,
            )

        except (ValueError, KeyError, TypeError, AttributeError):
            return {"error": "Das Backend hat ungültige Rezeptdaten geliefert."}, 502

        return {
            "recipe_name": recipe["name"],
            "versions": versions,
        }