# KI-Logging und Statistik-Dashboard

Die Dateien dieses Pakets im Projektstamm mit derselben Verzeichnisstruktur übernehmen.

## Datenbank erweitern

Vor dem Neustart des Backends einmal ausführen:

```bash
python -m backend.update_ai_dashboard
```

Alternativ erweitert `python -m backend.create_tables` die Tabelle ebenfalls. Die Migration ergänzt Spalten und einen Index, ohne bisherige Nutzungsdaten zu löschen. Backups der Datenbank bleiben empfehlenswert.

Danach Backend und Frontend neu starten und „Statistik“ öffnen. „Dashboard“ ist die Startseite; „Auswertungen“ zeigt die bestehende gefilterte Verbrauchsansicht. Das Dashboard ruft alle 15 Sekunden die Backend-API ab. Das ist Polling, kein Push.

## Erfasste Werte

Die Tabelle `ai_usage` enthält je Anbieteranfrage eine interne Aufrufkennung (`call_id`, im Dashboard `request_id`), UTC-Zeit (`created_at`), Vorgang (`module` / `operation`), `environment`, `model`, `prompt_version`, `status`, `error_type`, `attempts`, `latency_ms`, `input_tokens`, `output_tokens` und bekannte USD-Kosten (`cost_original` mit `currency='USD'`). Die vorhandene Spalte `request_id` bleibt die Anbieter-ID für Verbrauchsnachfragen.

`APP_ENV` bestimmt die Umgebung (sonst `FLASK_ENV`, sonst `local`). `AI_PROMPT_VERSION` setzt eine globale Prompt-Version; ein einzelner Aufruf kann `prompt_version=` an `request_ai` übergeben. Ohne Version erscheint `unversioned` im Log und `null` in der Datenbank. `attempts=1` bezeichnet genau einen HTTP-Versuch, weil der Wrapper nicht automatisch erneut sendet. Unbekannte Tokens oder Kosten bleiben `null`, nicht null Dollar. Ältere Datensätze erhalten keine erfundenen Metadaten.

KI-Ereignisse stehen zusätzlich rotierend in `backend/instance/logs/ai.log` (Flask-Instance-Pfad). Prompts, Antworten, URLs und API-Schlüssel werden nicht erfasst. Anbieter-Fehlertexte bleiben außerhalb des Logeintrags.
