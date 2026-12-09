"""Stellt Auswertungen bereit und stößt fehlende Verbrauchsdaten automatisch an."""
from flask import Blueprint, request
from .service import overview, usage, dashboard, trace_detail, trace_list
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


@blueprint.get("/dashboard")
def get_dashboard():
    """Liefert Kennzahlen für die periodisch aktualisierte Statistikseite."""
    try:
        return dashboard(int(request.args.get('hours', 24)))
    except (ValueError, TypeError):
        return {'error': 'Zeitraum: 24, 168 oder 720 Stunden.'}, 400


@blueprint.get("/traces")
def get_traces():
    """Lists recent action traces."""
    try:
        limit = int(request.args.get("limit", 100))
        offset = int(request.args.get("offset", 0))
        if not 1 <= limit <= 500 or offset < 0:
            raise ValueError
    except (ValueError, TypeError):
        return {"error": "limit muss 1–500 sein; offset mindestens 0."}, 400
    return {"items": trace_list(limit, offset), "limit": limit, "offset": offset}


@blueprint.get("/traces/<trace_id>")
def get_trace(trace_id):
    """Returns a trace and its ordered spans."""
    result = trace_detail(trace_id)
    return (result, 200) if result else ({"error": "Trace nicht gefunden."}, 404)
