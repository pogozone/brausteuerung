"""Zeigt Indexstatus und Testsuche im Adminbereich."""
import requests
from flask import current_app, render_template, request
from . import blueprint


@blueprint.route('/admin/rag/', methods=['GET', 'POST'])
def rag_admin():
    """Leitet administrative Indexbefehle an das Backend weiter."""
    url = current_app.config['BACKEND_API_URL'].rstrip('/') + '/rezepte/rag'
    error, result, query = None, None, request.form.get('query', '')
    try:
        if request.method == 'POST':
            action = 'search' if query else 'enqueue'
            response = requests.post(url + '/' + action, json={'query': query} if query else {}, timeout=60)
            if response.ok and query:
                result = response.json().get('matches', [])
            elif not response.ok:
                error = response.json().get('error', 'Backendfehler')
        status_response = requests.get(url + '/status', timeout=10)
        status_response.raise_for_status()
        status = status_response.json()
    except (requests.RequestException, ValueError) as exc:
        error, status = str(exc), {'versions': '?', 'queued': '?', 'pending': '?', 'missing': '?'}
    return render_template('rezepte/rag.html', status=status, result=result, query=query, error=error)
