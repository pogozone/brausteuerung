"""Lädt und validiert die Navigation aller Frontendmodule aus YAML."""
from pathlib import Path

import yaml
from flask import make_response, render_template, request

MODULES = Path(__file__).resolve().parent / 'modules'


def load_navigation(app):
    """Prüft Menüziele einmal beim Start und stellt sie jedem Template bereit."""
    configs = {}
    for path in sorted(MODULES.glob('*/navigation.yaml')):
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
        module = path.parent.name
        if not isinstance(data, dict) or not isinstance(data.get('main'), dict):
            raise ValueError(f'Ungültige Navigation: {path}')
        main = data['main']
        if not isinstance(main.get('label'), str) or not isinstance(main.get('endpoint'), str):
            raise ValueError(f'Hauptnavigation unvollständig: {path}')
        sections = data.get('sections', [])
        if not isinstance(sections, list):
            raise ValueError(f'Abschnitte müssen eine Liste sein: {path}')
        for entry in [main, *sections, *(feature for section in sections for feature in section.get('features', []))]:
            endpoint = entry.get('endpoint')
            if endpoint not in app.view_functions or not endpoint.startswith(module + '.'):
                raise ValueError(f'Unbekannter Menü-Endpunkt {endpoint} in {path}')
            if not isinstance(entry.get('label'), str) or not entry['label'].strip():
                raise ValueError(f'Menüeintrag ohne Beschriftung in {path}')
        routes = data.get('routes', {})
        if not isinstance(routes, dict):
            raise ValueError(f'Ungültige Routen in {path}')
        for endpoint, selection in routes.items():
            if endpoint not in app.view_functions or not endpoint.startswith(module + '.'):
                raise ValueError(f'Unbekannte Route {endpoint} in {path}')
            if not isinstance(selection, dict):
                raise ValueError(f'Ungültige Routenzuordnung {endpoint} in {path}')
            section = next((item for item in sections if item.get('id') == selection.get('section')), None)
            if selection.get('section') and section is None:
                raise ValueError(f'Unbekannter Modulbereich in {endpoint}: {path}')
            if selection.get('feature') and not any(item.get('id') == selection['feature']
                                                    for item in (section or {}).get('features', [])):
                raise ValueError(f'Unbekanntes Feature in {endpoint}: {path}')
        configs[module] = data

    page_endpoints = {endpoint for data in configs.values() for endpoint in data.get('routes', {})}

    @app.after_request
    def keep_navigation_on_page_errors(response):
        """Erhält den Seitenrahmen auch bei einem fehlgeschlagenen Backend-Aufruf."""
        if (request.method == 'GET' and request.endpoint in page_endpoints
                and response.status_code >= 400
                and (response.is_json or b'aria-label="Hauptnavigation"' not in response.get_data())):
            data = response.get_json(silent=True) if response.is_json else None
            message = data.get('error') if isinstance(data, dict) else (
                'Die Seite konnte nicht geladen werden.' if response.mimetype == 'text/html'
                and '<html' in response.get_data(as_text=True).lower()
                else response.get_data(as_text=True))
            message = message if isinstance(message, str) and message else 'Die Seite konnte nicht geladen werden.'
            return make_response(render_template('page_error.html', message=message), response.status_code)
        return response

    @app.context_processor
    def navigation_context():
        current = request.endpoint or ''
        module = current.split('.', 1)[0]
        config = configs.get(module)
        selection = config.get('routes', {}).get(current, {}) if config else {}
        section = next((entry for entry in config.get('sections', [])
                        if entry.get('id') == selection.get('section')), None) if config else None
        feature = next((entry for entry in section.get('features', [])
                        if entry.get('id') == selection.get('feature')), None) if section else None
        main_items = [dict(item['main'], module=name) for name, item in configs.items()
                      if item['main'].get('visible', True)]
        main_items.sort(key=lambda entry: (entry.get('order', 100), entry['label']))
        return {'nav_main': main_items, 'nav_module': config,
                'nav_section': section, 'nav_feature': feature,
                'nav_title': selection.get('title') or (feature or section or (config or {}).get('main', {})).get('label'),
                'nav_module_title': selection.get('module_title') or (section or (config or {}).get('main', {})).get('label')}
