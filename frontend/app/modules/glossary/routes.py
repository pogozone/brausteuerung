"""Seitenroute und Backend-Proxy des Glossars."""
from flask import current_app, render_template, request
import requests
from . import blueprint


@blueprint.get('/')
def index():
    """Zeigt Suche, alphabetische Liste und Eingabemaske."""
    return render_template('glossary/index.html')


@blueprint.route('/api', methods=['GET', 'POST'])
@blueprint.route('/api/<int:entry_id>', methods=['PUT'])
def proxy(entry_id=None):
    """Leitet Glossaranfragen an das Backend weiter."""
    url = current_app.config['BACKEND_API_URL'].rstrip('/') + '/glossary'
    if entry_id is not None:
        url += f'/{entry_id}'
    try:
        response = requests.request(request.method, url, params={'q': request.args.get('q', '')} if request.method == 'GET' else None,
                                    json=request.get_json(silent=True) if request.method != 'GET' else None, timeout=15)
        return response.json(), response.status_code
    except (requests.RequestException, ValueError):
        return {'error': 'Glossar-API nicht erreichbar.'}, 502
