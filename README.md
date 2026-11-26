# Brausteuerung

Projektgerüst für eine modulare Brauereiverwaltung.

- Backend: Python/Flask, REST-API und JSON.
- Frontend: separate Flask-Anwendung mit Jinja, HTML, CSS und JavaScript.
- Jedes Modul kapselt Fachlogik, Datenzugriffe und REST-Schnittstellen; die Oberfläche besitzt einen eigenen Blueprint je Modul.
- Gemeinsame Templates: frontend/app/templates/. Moduleigene Templates: frontend/app/modules/<modul>/templates/<modul>/.
- Jedes Verzeichnis enthält eine kurze README.

Das Frontend kann die sieben Modulstartseiten rendern. Backend, fachliche Funktionen, Datenbanken und Deployment sind noch nicht implementiert. Startanleitung: docs/entwicklung.md.
