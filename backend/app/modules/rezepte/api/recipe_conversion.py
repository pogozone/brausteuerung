import requests
from flask import Blueprint, current_app, request
from flask.views import MethodView

from ..application.recipe_conversion import (
    ConversionError,
    RecipeConversion,
)


recipe_conversion_api = Blueprint("recipe_conversion_api", __name__)


class RecipeConversionView(MethodView):
    def post(self):
        data = request.get_json(silent=True)
        summary = data.get("summary") if isinstance(data, dict) else None

        if not isinstance(summary, str) or not summary.strip():
            return {"error": "Eine Rezeptzusammenfassung ist erforderlich."}, 400

        try:
            role_id = data.get("role_id")
            if role_id is not None and type(role_id) is not int:
                return {"error": "Ungültige Role-System-ID."}, 400
            recipe = RecipeConversion().convert(summary.strip(), role_id=role_id)

        except ConversionError as exc:
            return {"error": str(exc)}, 422

        except requests.RequestException:
            current_app.logger.exception(
                "Brauknecht: Verbindung bei Rezeptumwandlung fehlgeschlagen."
            )
            return {"error": "Der KI-Anbieter ist nicht erreichbar oder lehnt die Anfrage ab."}, 502

        except (ValueError, OSError):
            current_app.logger.exception(
                "Brauknecht: Konfiguration der Rezeptumwandlung fehlerhaft."
            )
            return {"error": "Die Rezeptumwandlung ist nicht korrekt konfiguriert."}, 503

        return {"recipe": recipe}, 200


recipe_conversion_api.add_url_rule(
    "/brauknecht/recipe",
    view_func=RecipeConversionView.as_view("convert"),
    strict_slashes=False,
)