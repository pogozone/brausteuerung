import requests
from flask import current_app, request
from flask.views import MethodView


class RecipeVersionView(MethodView):
    def post(self, recipe_id):
        data = request.get_json(silent=True)

        if not isinstance(data, dict):
            return {"error": "Ein JSON-Objekt wird erwartet."}, 400

        url = (
            current_app.config["BACKEND_API_URL"].rstrip("/")
            + f"/rezepte/{recipe_id}/versions"
        )

        try:
            response = requests.post(
                url,
                json=data,
                timeout=(5, 30),
            )
        except requests.RequestException:
            return {
                "error": (
                    "Die Speicherung konnte nicht bestätigt werden. "
                    "Bitte vor erneutem Speichern die Versionsliste prüfen."
                )
            }, 502

        try:
            return response.json(), response.status_code
        except ValueError:
            return {
                "error": (
                    "Das Backend hat keine gültige JSON-Antwort geliefert. "
                    "Bitte die Versionsliste prüfen."
                )
            }, 502