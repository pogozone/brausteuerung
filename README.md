# Brausteuerung

Projektgerüst für eine modulare Brauereiverwaltung.

- Backend: Python/Flask, REST-API und JSON.
- Frontend: separate Flask-Anwendung mit Jinja, HTML, CSS und JavaScript.
- Jedes Modul kapselt Fachlogik, Datenzugriffe und REST-Schnittstellen; die Oberfläche besitzt einen eigenen Blueprint je Modul.
- Gemeinsame Templates: frontend/app/templates/. Moduleigene Templates: frontend/app/modules/<modul>/templates/<modul>/.
- Jedes Verzeichnis enthält eine kurze README.

Das Frontend kann die sieben Modulstartseiten rendern. Backend, fachliche Funktionen, Datenbanken und Deployment sind noch nicht implementiert. Startanleitung: docs/entwicklung.md.

## KI-Provider

Alle Providerzugänge stehen in der `.env` der Projektwurzel. Die vollständige Liste steht in `.env.example`; die benötigten Zeilen daraus in die bestehende `.env` übernehmen und Schlüssel und Modellnamen ergänzen. Es werden nur die für die gewählten Provider und Aufrufarten benötigten URLs und Schlüssel geprüft. Die Anwendung liest sie ausschließlich in `backend/app/core/ai_config.py`; sämtliche KI-Anfragen (Chat, Hardware, Bilder, Embeddings und Verbrauchsnachfragen) verwenden `backend/app/core/ai_http.py`. Hardware-Quellen und die Qdrant-Datenbank sind keine KI-Provider.

## Rezeptsuche (RAG)

In der Projektwurzel RAG mit einem Befehl starten:

```powershell
py.exe .\start_rag.py
```

Das Skript startet Qdrant über Docker Compose, legt fehlende SQL-Tabellen an, indexiert vorhandene Rezeptversionen und verarbeitet anschließend neue Änderungen. Docker Desktop muss installiert und gestartet sein. Backend und Frontend werden weiterhin wie bisher gestartet. Qdrant kann über `QDRANT_URL`, `RAG_COLLECTION` und `QDRANT_API_KEY` separat konfiguriert werden. Im Adminreiter „Rezeptsuche (RAG)“ gibt es Indexstand und Testsuche. Bei einem Wechsel des Embeddingmodells kann eine neue Collection mit erneuter Indexierung nötig sein.
Das Skript startet Qdrant über Docker Compose, legt fehlende SQL-Tabellen an, indexiert vorhandene Rezeptversionen und verarbeitet anschließend neue Änderungen. Es bleibt dafür geöffnet; mit Strg+C beenden. Beim nächsten Start macht es automatisch weiter. Docker Desktop muss installiert und gestartet sein. Die bestehende `.env` benötigt `SQLALCHEMY_DATABASE_URI` und `OPEN_ROUTER_API_KEY`. Das Frontend und Backend werden wie bisher gestartet.

Im Adminreiter „Rezeptsuche (RAG)“ sind Indexstand und Testsuche sichtbar. Im Chat lässt sich die Suche je Anfrage ausschalten. Die Nachricht, mit der Treffer an die KI gehen, ist unter „Systemnachrichten“ bearbeitbar.

Optional: `QDRANT_URL` (Standard `http://localhost:6333`), `RAG_COLLECTION` (Standard `recipe_versions`) und `EMBEDDING_MODEL` (Standard `openai/text-embedding-3-small`). Der Schlüssel braucht Zugriff auf das gewählte Embeddingmodell. Ein geändertes Embeddingmodell kann eine neue Collection und eine erneute Indexierung erfordern.
