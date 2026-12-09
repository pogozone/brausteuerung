import requests
from flask import current_app, request
from flask.views import MethodView
from frontend.app.monitoring_session import monitoring_headers


class RecipeConversionView(MethodView):
    def post(self):
        data = request.get_json(silent=True)
        summary = data.get("summary") if isinstance(data, dict) else None

        if not isinstance(summary, str) or not summary.strip():
            return {"error": "Eine Rezeptzusammenfassung ist erforderlich."}, 400

        url = (
            current_app.config["BACKEND_API_URL"].rstrip("/")
            + "/rezepte/brauknecht/recipe"
        )

        try:
            response = requests.post(
                url,
                json={"summary": summary.strip(), "conversation_id": data.get("conversation_id"), "role_id": data.get("role_id")},
                headers=monitoring_headers(),
                timeout=(10, 180),
            )
        except requests.RequestException:
            return {
                "error": "Die Rezeptumwandlung konnte nicht erreicht oder abgeschlossen werden."
            }, 502

        try:
            result = response.json()
        except ValueError:
            return {"error": "Das Backend hat keine gültige JSON-Antwort geliefert."}, 502

        return result, response.status_code