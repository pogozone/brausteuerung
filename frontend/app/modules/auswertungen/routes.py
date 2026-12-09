"""Lädt Auswertungsdaten ausschließlich über die Backend-API."""
from urllib.parse import quote

import requests
from flask import current_app, render_template, request
from . import blueprint
from frontend.app.monitoring_session import monitoring_headers


def _monitoring_request(method, path, *, payload=None):
    try:
        with requests.request(
            method,
            current_app.config["BACKEND_API_URL"].rstrip("/") + path,
            json=payload,
            headers=monitoring_headers(),
            timeout=(5, 15),
        ) as response:
            try:
                body = response.json()
            except ValueError:
                current_app.logger.error(
                    "KI-Monitoring-API lieferte HTTP %s ohne JSON.",
                    response.status_code,
                )
                return {"error": "Die Monitoring-API lieferte keine gültigen JSON-Daten."}, 502
            if not isinstance(body, dict):
                return {"error": "Die Monitoring-API lieferte ein ungültiges Datenformat."}, 502
            return body, response.status_code
    except requests.RequestException:
        current_app.logger.exception("KI-Monitoring-API nicht erreichbar.")
        return {"error": "Die Monitoring-API ist nicht erreichbar."}, 502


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


@blueprint.get("/requests/<path:request_id>")
def request_detail(request_id):
    """Shows safe metadata for a request without exposing prompt or response text."""
    try:
        with requests.get(
            current_app.config["BACKEND_API_URL"].rstrip("/")
            + f"/auswertungen/usage/{quote(request_id, safe='')}",
            timeout=(5, 15),
        ) as response:
            if response.status_code == 404:
                return render_template(
                    "auswertungen/request_detail.html", item=None,
                    error="KI-Anfrage nicht gefunden.",
                ), 404
            response.raise_for_status()
            item = response.json()
    except (requests.RequestException, ValueError):
        return render_template(
            "auswertungen/request_detail.html", item=None,
            error="Die Anfrage-API ist nicht erreichbar.",
        ), 502
    return render_template(
        "auswertungen/request_detail.html", item=item, error=None,
    )


@blueprint.get("/monitoring/")
def monitoring_page():
    body, status = _monitoring_request("GET", "/auswertungen/monitoring")
    if status >= 400:
        return render_template(
            "auswertungen/monitoring.html",
            thresholds=[], alerts=[], snapshot={}, error=body.get("error"),
        ), status
    return render_template(
        "auswertungen/monitoring.html",
        thresholds=body.get("thresholds", []),
        alerts=body.get("alerts", []),
        snapshot=body,
        error=None,
    )


@blueprint.get("/monitoring/pending")
def monitoring_pending():
    body, status = _monitoring_request(
        "GET", "/auswertungen/monitoring/alerts/pending"
    )
    return body, status


@blueprint.post("/monitoring/alerts/<int:alert_id>/ack")
def monitoring_alert_ack(alert_id):
    body, status = _monitoring_request(
        "POST", f"/auswertungen/monitoring/alerts/{alert_id}/ack"
    )
    return body, status


@blueprint.post("/monitoring/thresholds")
def monitoring_threshold_save():
    body, status = _monitoring_request(
        "POST", "/auswertungen/monitoring/thresholds",
        payload=request.get_json(silent=True),
    )
    return body, status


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
