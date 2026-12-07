"""Stellt Auswertungen bereit und stößt fehlende Verbrauchsdaten automatisch an."""
from flask import Blueprint, request
from .service import overview, usage
from .auto_repair import schedule
from .recording import number
from backend.app.core.ai_config import exchange_rate, has_provider_key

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
        can_query = has_provider_key("openrouter")
        can_convert = bool(number(exchange_rate()))
        if (can_query and (totals["unknown_tokens"] or totals["unknown_original_costs"])) or (can_convert and totals["unknown_costs"]):
            result["repair_started"] = schedule()
        return result
    except ValueError as error:
        return {"error": str(error)}, 400
