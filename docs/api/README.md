# Backend-API

Die folgenden Beispiele beziehen sich auf die lokale Basis `http://127.0.0.1:5001/api/v1`. Die [OpenAPI-Datei](openapi.yaml) ist noch eine Strukturvorlage mit leerem `paths`-Abschnitt. Die tatsächlich registrierten Routen lassen sich nach der [Einrichtung](../installation.md) mit `python -m flask --app backend.app:create_app routes` auflisten.

| Methode | Relativer Pfad | Zweck |
| --- | --- | --- |
| GET | `/rezepte` | Rezeptliste |
| GET | `/rezepte/{id}` | Einzelnes Rezept |
| POST | `/rezepte/delete/{id}` | Rezept archivieren und Suchindex zur Aktualisierung vormerken. Versionen bleiben gespeichert. |
| POST | `/rezepte/brauknecht` | Chat |
| GET | `/rezepte/rag/status` | Indexstand |
| POST | `/rezepte/rag/search` | Testsuche |
| GET | `/hardware/systems` | Brauanlagen |
| GET | `/glossary` | Glossareinträge |
| GET | `/auswertungen/traces` | Ablaufprotokolle |
| POST | `/rezepte/{id}/adaptations/preview` | Vorschau berechnen |
| POST | `/rezepte/{id}/adaptations/versions` | Angepasste Version anlegen |

## Vorschau ohne Speichern

Ein Beispiel für Rezept 7. Die IDs durch vorhandene Datensätze ersetzen. Version 12 muss zu Rezept 7 gehören. Die Wasservorgabe ist optional.

```http
POST /api/v1/rezepte/7/adaptations/preview HTTP/1.1
Host: 127.0.0.1:5001
Content-Type: application/json

{"version_id":12,"system_id":3,"water_limit_l":30}
```

Bei Erfolg enthält die Antwort unter anderem `water_factor`, `mash_water_l`, `sparge_water_l`, `warnings` und `source_fingerprint`. Bei ungültigen Eingaben liefert der Handler HTTP 400 mit einem `error`-Feld. Beispiel bei Überschreitung der Anlagengrenze:

```json
{"error":"Die gewählte Brauwassermenge übersteigt die Anlagengrenze."}
```
