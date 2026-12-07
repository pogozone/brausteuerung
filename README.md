# Brausteuerung

Projektgerüst für eine modulare Brauereiverwaltung.

- Backend: Python/Flask, REST-API und JSON.
- Frontend: separate Flask-Anwendung mit Jinja, HTML, CSS und JavaScript.
- Jedes Modul kapselt Fachlogik, Datenzugriffe und REST-Schnittstellen; die Oberfläche besitzt einen eigenen Blueprint je Modul.
- Gemeinsame Templates: frontend/app/templates/. Moduleigene Templates: frontend/app/modules/<modul>/templates/<modul>/.
- Jedes Verzeichnis enthält eine kurze README.

Das Frontend kann die sieben Modulstartseiten rendern. Backend, fachliche Funktionen, Datenbanken und Deployment sind noch nicht implementiert. Startanleitung: docs/entwicklung.md.

## KI-Provider und Rezeptsuche (RAG)

Alle Providerzugänge stehen in der `.env` der Projektwurzel. Die vollständige Liste steht in `.env.example`; die benötigten Zeilen daraus in die bestehende `.env` übernehmen und Schlüssel und Modellnamen ergänzen. Es werden nur die für die gewählten Provider und Aufrufarten benötigten URLs und Schlüssel geprüft. Die Anwendung liest sie ausschließlich in `backend/app/core/ai_config.py`; sämtliche KI-Anfragen (Chat, Hardware, Bilder, Embeddings und Verbrauchsnachfragen) verwenden `backend/app/core/ai_http.py`. Hardware-Quellen und die Qdrant-Datenbank sind keine KI-Provider.

In der Projektwurzel RAG mit einem Befehl starten:

```powershell
py.exe .\start_rag.py
```

Das Skript startet Qdrant über Docker Compose, legt fehlende SQL-Tabellen an, indexiert vorhandene Rezeptversionen und verarbeitet anschließend neue Änderungen. Docker Desktop muss installiert und gestartet sein. Backend und Frontend werden weiterhin wie bisher gestartet. Qdrant kann über `QDRANT_URL`, `RAG_COLLECTION` und `QDRANT_API_KEY` separat konfiguriert werden. Im Adminreiter „Rezeptsuche (RAG)“ gibt es Indexstand und Testsuche. Bei einem Wechsel des Embeddingmodells kann eine neue Collection mit erneuter Indexierung nötig sein.
