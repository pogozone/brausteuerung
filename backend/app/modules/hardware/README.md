# Hardware · Backend

**Entwicklungsstand** · 🟢 Implementiert

- **Bereits vorhanden** – Anlagenprofile, Komponenten und Dokumente verwalten und KI-Recherchen als Entwurf übernehmen.
- **Nächster Schritt** – Grenzfälle mit gemessenen Anlagendaten prüfen.

[Funktionsübersicht](../../../../README.md#funktionsumfang) · [Roadmap](../../../../docs/roadmap.md)

## Lesbare Umlaute in bestehenden Daten

Technische Angaben und Quellen werden als lesbarer UTF-8-JSON-Text gespeichert;
auch mehrfach maskierte `\\u00e4`-Folgen werden beim Speichern korrigiert.
Für bereits gespeicherte Anlagen und Komponenten einmal aus dem
Projektverzeichnis ausführen:

```powershell
py.exe -m backend.normalize_hardware_unicode
```

Das Skript stellt MySQL-Hardware-JSON-Spalten auf UTF-8-LONGTEXT um und schreibt
betroffene Werte neu. Unter SQLite genügt das Neuschreiben. Die Struktur der
JSON-Werte bleibt erhalten; es werden keine Datensätze gelöscht. Vor einer
Schemaänderung die Datenbank wie üblich sichern. Die neuen Modelle erwarten
die Umstellung bei MySQL vor dem nächsten Speichern von Hardwaredaten.

Die Standortadresse (Name/Firma, Straße, PLZ, Ort, Land, Telefon, Mail) liegt in `brewing_system_addresses`. Bestehende Anlagen bleiben unverändert; nach dem Einspielen `py.exe .\backend\create_tables.py` ausführen, um die neue Tabelle anzulegen. Die Felder sind optional und können in der Anlagenmaske ergänzt werden.

Brauanlagen (`brewing_systems`) enthalten beliebig viele Komponenten (`hardware_components`). Technische Daten sind als JSON-Objekt, Quellen als URL-Liste gespeichert. Beide Datensätze sind einzeln bearbeitbar.

Fehlende Tabellen ohne Datenverlust anlegen: `python -m backend.create_tables` (mit der vorhandenen `.env`). `backend/init_db.py` dagegen löscht alle Tabellen und ist dafür ungeeignet.

Die Oberfläche unter `/hardware/` bietet manuelle Eingabe und technische Spezifikationen als JSON. „KI-Recherche als Entwurf“ wertet Name, Hersteller, Modell, Beschreibung, technische Angaben, bis zu 20 öffentliche HTML- oder Text-URLs und gespeicherte Uploads gemeinsam aus. Sie verwendet die zentrale KI-Konfiguration aus der `.env` (siehe `.env.example`). Nicht erreichbare Quellen werden im Ergebnis gemeldet; die übrigen Angaben werden trotzdem verarbeitet. Es gibt keine automatische Wikipedia-Suche. Sämtliche technischen Angaben müssen vor dem Speichern geprüft werden. Die Recherche speichert den Entwurf nicht; die Quelle eines einzelnen Feldes wird nicht nachgewiesen.

## Dokumente

JPEG, PNG und PDF werden je Brauanlage in der Tabelle `hardware_documents` vermerkt; die Dateien liegen unter `backend/instance/hardware_documents` (oder in `HARDWARE_DOCUMENT_DIR`). Das Verzeichnis im Betrieb dauerhaft einbinden und mitsichern. Nach dem Update einmal `py.exe .\backend\create_tables.py` ausführen: Das legt nur fehlende Tabellen an. `pypdf` und `Pillow` über `pip install -r requirements.txt` installieren.

Uploads sind auf 8 MB pro Datei beschränkt. PDFs werden als Text ausgelesen; gescannte PDFs ohne Texterkennung liefern keinen verwertbaren Text. JPEG und PNG werden dem konfigurierten KI-Modell als Bilder übergeben, wofür das Modell Bildverarbeitung unterstützen muss. Bei einer neuen Anlage speichert der Upload die Stammdaten zuerst; die Recherche selbst speichert weiterhin keinen KI-Entwurf.

## Komponentenbilder

Für jede Komponente kann ein JPEG oder PNG hochgeladen und später ersetzt werden. Die Bilder werden als PNG im selben dauerhaft zu sichernden `HARDWARE_DOCUMENT_DIR` gespeichert; die Zuordnung erfolgt über die neue Tabelle `component_images`. Nach dem Einspielen `py.exe .\backend\create_tables.py` ausführen.

Die Recherche rendert PDF-Seiten (auch Vektorgrafiken) und lädt JPEG/PNG als Bildkandidaten. Im Entwurf und in der Bearbeitungsmaske einer gespeicherten Komponente kann eine Dokumentseite gewählt und der gewünschte Ausschnitt per Maus markiert werden. Im Komponentenformular steht außerdem „KI-Bild für diese Komponente erstellen“. Beide Aktionen zeigen zunächst eine Vorschau; erst „Komponente speichern“ übernimmt das Bild. Bis zu zwölf Kandidaten werden geprüft, maximal sechs Seiten je PDF. Ein Ausschnitt wird nur bei ausdrücklicher Zuordnung mit Konfidenz ≥ 0,9 verwendet. Auch hohe KI-Konfidenz ist keine Gewissheit; Zuordnung vor dem Speichern prüfen. Fehlt ein verlässlicher Ausschnitt, bleibt die Komponente zunächst ohne Bild. In der Bearbeitungsmaske kann für jede Komponente einzeln „KI-Bild erstellen“ gewählt werden. Ein fehlgeschlagener Bildaufruf wird genau einmal mit dem Fehlertext der API angezeigt; andere Komponenten bleiben bearbeitbar.

Für die Bild-API: `AI_IMAGE_PROVIDER` kann unabhängig von `AI_PROVIDER` auf `openai` oder `openrouter` gesetzt werden; `AI_IMAGE_MODEL` und die passende `AI_<PROVIDER>_IMAGE_URL` müssen in der `.env` stehen (siehe `.env.example`). Jeder einzeln ausgelöste Bildaufruf kann Kosten verursachen. Die gewählten Bildmodelle müssen beim API-Anbieter verfügbar sein. `pip install -r requirements.txt` ergänzt `PyMuPDF` für das Rendern von PDF-Seiten. Bildgenerierung und automatische Zuordnung sollten an deinen eigenen Dokumenten geprüft werden; automatisierte Tests verwenden simulierte API-Antworten.

Bei einem 404 der Bild-API den angezeigten API-Fehlertext und den Bildmodellnamen prüfen. OpenRouter unterscheidet zwischen einem unbekannten Modell, fehlendem aktivem Endpunkt und gefilterten Anbietern; die passende Modell-ID lässt sich im Bildmodell-Katalog prüfen. Ein 404 ist nicht automatisch ein Tippfehler in der URL.
