# Weboberfläche

Die Flask-Anwendung auf Port 5000 rendert Jinja-Templates und bindet JavaScript für interaktive Arbeitsschritte ein. Sie erreicht die fachliche API über `BACKEND_API_URL`. Neben JSON werden je nach Funktion auch Dateien und gestreamte Antworten übertragen.

- `app/__init__.py` registriert Blueprints, Filter und Monitoring.
- `app/templates/` enthält gemeinsame Vorlagen.
- `app/modules/` bündelt die Seiten und modulspezifischen Ressourcen.

[Lokaler Start](../docs/installation.md) · [Teststrategie](../docs/tests/README.md)
