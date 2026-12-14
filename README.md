# Brausteuerung

## Brauwassergrenze und Chat-Tools

Im Anlagenprofil kann `max_brewing_water_l` als maximale Summe aus Hauptguss
und Nachguss hinterlegt werden. Bestehende Anlagen behalten ohne Eintrag `NULL`;
ihre Eignung ist anhand dieser Grenze nicht prüfbar. Die Rezeptanpassung weist
auf fehlende Grenzen hin und lehnt eine Überschreitung ab. Maische- und
Kochvolumen bleiben eigenständige Prüfungen.

Im Rezept-Chat lässt sich jedes Tool über Checkboxen auswählen. Das
Brauwasser-Tool erwartet Hauptguss und Nachguss als eindeutige Literangaben und
liefert ausschließlich Anlagen mit hinterlegter, nicht überschrittener Grenze.
Für allgemeine Hardwarefragen bleibt der Bestandskontext verfügbar.

Die Bedingung `Hauptguss + Nachguss <= max_brewing_water_l` ist ausschließlich
eine obere Grenze: Eine Anlage mit 2.000 l wird für 80 l Brauwasser dadurch
**nicht ausgeschlossen**. Dafür wäre zusätzlich eine minimale Sudgröße oder
ein zulässiger Betriebsbereich nötig.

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

Das Skript startet Qdrant über Docker Compose, legt fehlende SQL-Tabellen an, indexiert vorhandene Rezeptversionen und Brauanlagen und übernimmt anschließend neue Änderungen. Es bleibt dafür geöffnet; mit Strg+C beenden. Beim nächsten Start macht es automatisch weiter. Docker Desktop muss installiert und gestartet sein. Die bestehende `.env` benötigt `SQLALCHEMY_DATABASE_URI` und `OPEN_ROUTER_API_KEY`. Backend und Frontend werden weiterhin wie bisher gestartet.

Im Adminreiter „Rezeptsuche (RAG)“ sind Indexstand und Testsuche für Rezepte und Hardware sichtbar. Neben Rezepten werden Brauanlagen, Equipment-Profile, Komponenten und extrahierbarer PDF-Text in einem separaten Hardwareindex verwendet; gescannte PDFs und Bilder werden nicht per OCR ausgewertet. Im Chat lässt sich die Suche je Anfrage ausschalten. Die Nachrichten, mit denen Rezept- und Hardwaretreffer an die KI gehen, sind unter „Systemnachrichten“ getrennt konfigurierbar.

Optional: `QDRANT_URL` (Standard `http://localhost:6333`), `RAG_COLLECTION` (Standard `recipe_versions`) und `HARDWARE_RAG_COLLECTION` (Standard `hardware_assets`). Für RAG muss `EMBEDDING_MODEL` gesetzt sein; Standardwert ist `openai/text-embedding-3-small`. Der Schlüssel braucht Zugriff auf das gewählte Embeddingmodell. Ein geändertes Embeddingmodell kann neue Collections und eine erneute Indexierung erfordern.
