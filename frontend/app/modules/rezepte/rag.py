"""Zeigt Indexstatus und Testsuche im Adminbereich."""
import requests
from flask import current_app, render_template, request
from . import blueprint
from frontend.app.monitoring_session import monitoring_headers


@blueprint.route('/admin/rag/', methods=['GET', 'POST'])
def rag_admin():
    """Leitet administrative Indexbefehle an das Backend weiter."""
    url = current_app.config['BACKEND_API_URL'].rstrip('/') + '/rezepte/rag'
    error, result, hardware_result, query = None, None, None, request.form.get('query', '')
    try:
        if request.method == 'POST':
            action = 'search' if query else 'enqueue'
            response = requests.post(
                url + '/' + action, json={'query': query} if query else {},
                headers=monitoring_headers(), timeout=60,
            )
            if response.ok and query:
                body = response.json()
                result = body.get('matches', [])
                hardware_result = body.get('hardware_matches', [])
            elif not response.ok:
                error = response.json().get('error', 'Backendfehler')
        status_response = requests.get(url + '/status', timeout=10)
        status_response.raise_for_status()
        status = status_response.json()
    except (requests.RequestException, ValueError) as exc:
        error, status = str(exc), {
            'versions': '?', 'queued': '?', 'pending': '?', 'missing': '?',
            'hardware_systems': '?', 'hardware_queued': '?',
            'hardware_pending': '?', 'hardware_missing': '?',
        }
    return render_template('rezepte/rag.html', status=status, result=result,
                           hardware_result=hardware_result, query=query, error=error)
