"""Stellt Auswertungen bereit und stößt fehlende Verbrauchsdaten automatisch an."""
import os
from flask import Blueprint, request
from .service import overview, usage
from .auto_repair import schedule
from .recording import number

blueprint = Blueprint("auswertungen_api", __name__, url_prefix="/api/v1/auswertungen")


@blueprint.get("/overview")
def get_overview():
    """Liefert Modul- und Bestandszahlen."""
    return overview()


@blueprint.get("/usage")
def get_usage():
    """Liefert gefilterte Verbrauchssummen und paginierte Gruppen."""
    try:
        result = usage(request.args)
        totals = result["totals"]
        can_query = bool(os.getenv("OPEN_ROUTER_API_KEY", "").strip())
        can_convert = bool(number(os.getenv("AI_USD_TO_EUR")))
        if (can_query and (totals["unknown_tokens"] or totals["unknown_original_costs"])) or (can_convert and totals["unknown_costs"]):
            result["repair_started"] = schedule()
        return result
    except ValueError as error:
        return {"error": str(error)}, 400
