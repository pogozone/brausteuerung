# Entwicklung

## Frontend-Vorschau

```sh
cd frontend
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
flask --app app:create_app run --port 5000
```

Die Modulstartseiten sind als Jinja-Gerüst verfügbar. Fachliche Funktionen und REST-Aufrufe sind noch nicht implementiert. Backend und Compose-Konfiguration sind weiterhin Platzhalter.
