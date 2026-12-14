import requests
from flask import Blueprint, current_app, request
from flask.views import MethodView

from ..application.recipe_conversion import (
    ConversionError,
    RecipeConversion,
    conversion_request_log,
)
from ..application.style_catalog import canonical_style, styles
from uuid import UUID
from backend.app.core.tracing import traced_action
from backend.app.core.tracing import Trace


recipe_conversion_api = Blueprint("recipe_conversion_api", __name__)


class RecipeConversionView(MethodView):
    def post(self):
        data = request.get_json(silent=True)
        requests_sent = []
        summary = data.get("summary") if isinstance(data, dict) else None

        if not isinstance(summary, str) or not summary.strip():
            return {"error": "Eine Rezeptzusammenfassung ist erforderlich."}, 400

        try:
            role_id = data.get("role_id")
            if role_id is not None and type(role_id) is not int:
                return {"error": "Ungültige Role-System-ID."}, 400
            role_enabled = data.get("role_enabled", True)
            if type(role_enabled) is not bool:
                return {"error": "role_enabled muss true oder false sein."}, 400
            workflow_id = data.get("workflow_id")
            if workflow_id is not None:
                try:
                    workflow_id = str(UUID(workflow_id))
                except (ValueError, TypeError, AttributeError):
                    return {"error": "Ungültige Vorgangskennung."}, 400
            requests_sent = []
            token = conversion_request_log.set(requests_sent)
            try:
                with traced_action("recipe_conversion_workflow", {"workflow_id": workflow_id}):
                    recipe = RecipeConversion().convert(summary.strip(), role_id=role_id,
                                                       role_enabled=role_enabled)
            finally:
                conversion_request_log.reset(token)

        except ConversionError as exc:
            return {"error": str(exc), "requests": requests_sent}, 422

        except requests.RequestException:
            current_app.logger.exception(
                "Brauknecht: Verbindung bei Rezeptumwandlung fehlgeschlagen."
            )
            return {"error": "Der KI-Anbieter ist nicht erreichbar oder lehnt die Anfrage ab.",
                    "requests": requests_sent}, 502

        except (ValueError, OSError):
            current_app.logger.exception(
                "Brauknecht: Konfiguration der Rezeptumwandlung fehlerhaft."
            )
            return {"error": "Die Rezeptumwandlung ist nicht korrekt konfiguriert.",
                    "requests": requests_sent}, 503

        return {"recipe": recipe, "requests": requests_sent,
                "warnings": (["Bierstil nicht eindeutig zuordenbar; bitte im Editor festlegen."]
                             if not recipe.get("beer_style") else
                             ["Der ausdrücklich genannte Bierstil ist kein eindeutiger BJCP-2021-Eintrag; bitte prüfen."]
                             if not canonical_style(recipe["beer_style"], styles()) else []),
                "workflow_id": workflow_id}, 200


recipe_conversion_api.add_url_rule(
    "/brauknecht/recipe",
    view_func=RecipeConversionView.as_view("convert"),
    strict_slashes=False,
)


@recipe_conversion_api.post("/brauknecht/recipe/editor-event")
def editor_event():
    data = request.get_json(silent=True) or {}
    try:
        workflow_id = str(UUID(data.get("workflow_id", "")))
    except (ValueError, TypeError, AttributeError):
        return {"error": "Ungültige Vorgangskennung."}, 400
    outcome = data.get("outcome")
    if outcome not in ("accepted", "cancelled"):
        return {"error": "Ungültiger Übernahmestatus."}, 400
    trace = Trace("recipe_editor_transfer", {"workflow_id": workflow_id,
                                               "outcome": outcome})
    trace.finish("success" if outcome == "accepted" else "aborted")
    return {"logged": True}
