# Architektur

Ein Flask-Backend stellt die REST-API unter /api/v1 bereit. Datenaustausch erfolgt in JSON, auch zwischen Backend-Modulen. Jedes Backend-Modul besitzt seine eigene Datenhaltung.

Eine getrennte Flask-Weboberfläche rendert HTML mit Jinja. Ihre moduleigenen Blueprints registrieren templates/ und static/ relativ zum jeweiligen Modul. Gemeinsame Vorlagen liegen in frontend/app/templates/.

Frontend-Seitenrouten liefern HTML; die fachliche Backend-API liefert JSON. Frontend-Code greift ausschließlich über REST auf fachliche Daten zu. Browser-JavaScript kann ergänzend die REST-API verwenden. Hardwaretreiber verwenden die erforderlichen Geräteprotokolle.

Die Steuerung führt Braupläne unabhängig von Webanfragen aus. Backend-Fachfunktionen, API-Clients, Datenhaltung und Steuerungsruntime sind im Gerüst noch Platzhalter.
