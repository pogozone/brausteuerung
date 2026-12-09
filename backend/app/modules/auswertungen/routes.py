"""Stellt Auswertungen bereit und stößt fehlende Verbrauchsdaten automatisch an."""
from flask import Blueprint, request
from .service import overview, usage, usage_detail, dashboard, trace_detail, trace_list
from .auto_repair import schedule
from .recording import number
from .recording import monitoring_session_id
from backend.app.core.ai_config import exchange_rate, has_provider_key
from .monitoring import (
    MonitorValidationError,
    acknowledge_alert,
    list_alerts,
    list_thresholds,
    save_threshold,
    snapshot,
)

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


@blueprint.get("/usage/<path:request_key>")
def get_usage_detail(request_key):
    result = usage_detail(request_key)
    return (result, 200) if result else ({"error": "KI-Anfrage nicht gefunden."}, 404)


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


@blueprint.get("/monitoring")
def get_monitoring():
    return snapshot(monitoring_session_id())


@blueprint.get("/monitoring/alerts/pending")
def get_pending_monitoring_alerts():
    return {"items": list_alerts(monitoring_session_id(), active_only=True)}


@blueprint.post("/monitoring/alerts/<int:alert_id>/ack")
def acknowledge_monitoring_alert(alert_id):
    if not acknowledge_alert(alert_id, monitoring_session_id()):
        return {"error": "Warnung nicht gefunden oder nicht für diese Sitzung freigegeben."}, 404
    return {"acknowledged": True}


@blueprint.get("/monitoring/thresholds")
def get_monitoring_thresholds():
    return {"items": list_thresholds()}


@blueprint.post("/monitoring/thresholds")
def save_monitoring_threshold():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Ein JSON-Objekt wird erwartet."}, 400
    try:
        return {"item": save_threshold(data)}
    except MonitorValidationError as error:
        return {"error": str(error), "fields": error.fields}, 400
