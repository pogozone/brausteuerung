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
            return current_app.response_class(response.content, status=response.status_code,
                                              mimetype='application/json')
    except requests.RequestException:
        return {'error': 'Die Dashboard-API ist nicht erreichbar.'}, 502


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
