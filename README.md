# Brausteuerung

Projektgerüst für eine modulare Brauereiverwaltung.

- Backend: Python/Flask, REST-API und JSON.
- Frontend: separate Flask-Anwendung mit Jinja, HTML, CSS und JavaScript.
- Jedes Modul kapselt Fachlogik, Datenzugriffe und REST-Schnittstellen; die Oberfläche besitzt einen eigenen Blueprint je Modul.
- Gemeinsame Templates: frontend/app/templates/. Moduleigene Templates: frontend/app/modules/<modul>/templates/<modul>/.
- Jedes Verzeichnis enthält eine kurze README.

Das Frontend kann die sieben Modulstartseiten rendern. Backend, fachliche Funktionen, Datenbanken und Deployment sind noch nicht implementiert. Startanleitung: docs/entwicklung.md.

## Rezeptsuche (RAG)

In der Projektwurzel starten:

```powershell
py.exe .\start_rag.py
```

Das Skript startet Qdrant über Docker Compose, legt fehlende SQL-Tabellen an, indexiert vorhandene Rezeptversionen und verarbeitet anschließend neue Änderungen. Es bleibt dafür geöffnet; mit Strg+C beenden. Beim nächsten Start macht es automatisch weiter. Docker Desktop muss installiert und gestartet sein. Die bestehende `.env` benötigt `SQLALCHEMY_DATABASE_URI` und `OPEN_ROUTER_API_KEY`. Das Frontend und Backend werden wie bisher gestartet.

Im Adminreiter „Rezeptsuche (RAG)“ sind Indexstand und Testsuche sichtbar. Im Chat lässt sich die Suche je Anfrage ausschalten. Die Nachricht, mit der Treffer an die KI gehen, ist unter „Systemnachrichten“ bearbeitbar.

Optional: `QDRANT_URL` (Standard `http://localhost:6333`), `RAG_COLLECTION` (Standard `recipe_versions`) und `EMBEDDING_MODEL` (Standard `openai/text-embedding-3-small`). Der Schlüssel braucht Zugriff auf das gewählte Embeddingmodell. Ein geändertes Embeddingmodell kann eine neue Collection und eine erneute Indexierung erfordern.
