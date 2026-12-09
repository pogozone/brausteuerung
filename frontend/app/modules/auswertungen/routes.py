"""Lädt Auswertungsdaten ausschließlich über die Backend-API."""
import requests
from flask import current_app, render_template, request
from . import blueprint


@blueprint.get("/")
def index():
    """Zeigt das laufend aktualisierte KI-Dashboard."""
    return render_template('auswertungen/dashboard.html')


@blueprint.get("/dashboard-data")
def dashboard_data():
    """Leitet Dashboarddaten vom Backend weiter."""
    try:
        with requests.get(current_app.config['BACKEND_API_URL'].rstrip('/') + '/auswertungen/dashboard',
                          params={'hours': request.args.get('hours', '24')}, timeout=(5, 15)) as response:
            try:
                payload = response.json()
            except ValueError:
                current_app.logger.error(
                    "Dashboard-API lieferte keine JSON-Antwort (HTTP %s).",
                    response.status_code,
                )
                return {'error': 'Die Dashboard-API lieferte keine gültigen JSON-Daten.'}, 502
            if not isinstance(payload, dict):
                return {'error': 'Die Dashboard-API lieferte ein ungültiges Datenformat.'}, 502
            return payload, response.status_code
    except requests.RequestException:
        return {'error': 'Die Dashboard-API ist nicht erreichbar.'}, 502


@blueprint.get("/traces/")
def traces():
    """Zeigt kürzliche Ablauf-Traces aus dem Backend."""
    try:
        with requests.get(
            current_app.config['BACKEND_API_URL'].rstrip('/') + '/auswertungen/traces',
            timeout=(5, 15),
        ) as response:
            response.raise_for_status()
            payload = response.json()
    except (requests.RequestException, ValueError):
        return render_template(
            "auswertungen/traces.html", items=[], error="Die Trace-API ist nicht erreichbar."
        ), 502
    return render_template("auswertungen/traces.html", items=payload.get("items", []), error=None)


@blueprint.get("/traces/<trace_id>")
def trace_detail(trace_id):
    """Zeigt Spans und KI-Nutzungsdatensätze eines einzelnen Traces."""
    try:
        with requests.get(
            current_app.config['BACKEND_API_URL'].rstrip('/')
            + f'/auswertungen/traces/{trace_id}',
            timeout=(5, 15),
        ) as response:
            if response.status_code == 404:
                return render_template(
                    "auswertungen/trace_detail.html", result=None,
                    error="Trace nicht gefunden.",
                ), 404
            response.raise_for_status()
            result = response.json()
    except (requests.RequestException, ValueError):
        return render_template(
            "auswertungen/trace_detail.html", result=None,
            error="Die Trace-API ist nicht erreichbar.",
        ), 502
    parent_depth = {}
    for item in result.get("spans", []):
        item["depth"] = parent_depth.get(item.get("parent_span_id"), -1) + 1
        parent_depth[item["span_id"]] = item["depth"]
    return render_template("auswertungen/trace_detail.html", result=result, error=None)


@blueprint.get("/berichte/")
def reports():
    """Zeigt Bestandszahlen und die gefilterte Verbrauchstabelle."""
    params = {name: request.args[name] for name in
              ("from", "to", "module", "model", "provider", "conversation_id", "group_by", "offset")
              if request.args.get(name)}
    params["limit"] = 100
    overview, usage, error = {}, {}, None
    status = 200
    base = current_app.config["BACKEND_API_URL"].rstrip("/") + "/auswertungen"
    try:
        with requests.get(base + "/overview", timeout=(5, 15)) as response:
            response.raise_for_status()
            overview = response.json()
        with requests.get(base + "/usage", params=params, timeout=(5, 20)) as response:
            if response.status_code == 400:
                error = response.json().get("error", "Ungültige Filter.")
                status = 400
            else:
                response.raise_for_status()
                usage = response.json()
    except (requests.RequestException, ValueError):
        error = "Die Auswertungs-API ist nicht erreichbar oder liefert ungültige Daten."
        status = 502
    pagination = {}
    for direction, offset in (("previous", usage.get("offset", 0) - 100),
                              ("next", usage.get("offset", 0) + 100)):
        if offset >= 0 and offset < usage.get("groups", 0):
            pagination[direction] = dict(params, offset=offset)
    return render_template("auswertungen/index.html", overview=overview, usage=usage,
                           error=error, pagination=pagination), status
