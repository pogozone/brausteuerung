# Auswertungen

Schreibgeschützte Statistiken und dauerhafte KI-Verbrauchserfassung.

## Installation

Das Update baut auf dem Projektarchiv vom 30.11.2026 mit Hardwaremodul
und dessen Quellen-Update auf. Das ZIP enthält nur neue/geänderte Dateien.
Dateien mit ihren relativen Pfaden in das Projektverzeichnis entpacken.

1. Backend und Frontend anhalten.
2. Aus dem Projektverzeichnis ausführen:

   ```powershell
   python -m backend.update_auswertungen
   ```

   Dieser Befehl erstellt nur `ai_usage`, sofern die Tabelle noch nicht existiert.
   Keine vorhandenen Tabellen oder Daten werden gelöscht. **Nicht `init_db`
   verwenden: das bestehende Script löscht Tabellen.**

3. Für persistente Ablauf-Traces zusätzlich das idempotente
   Datenbankupdate ausführen:

   ```powershell
   python -m backend.update_ai_tracing
   ```

   Es legt `ai_traces` und `ai_trace_spans` an und ergänzt `ai_usage.trace_id`.
   Bestehende Verbrauchsdatensätze bleiben unverändert und erhalten keinen
   rückwirkend erfundenen Trace.

4. Für Eurobeträge in der vorhandenen `.env` ergänzen:

   ```dotenv
   # EUR pro 1 USD. Eigenen Kurs eintragen; Beispielwert, kein aktueller Kurs!
   AI_USD_TO_EUR=0.90
   ```

   Ohne gültigen positiven Kurs bleiben die Eurobeträge unbekannt.
   Der beim Start einer Anbieteranfrage verwendete Kurs wird gespeichert.
   Ein späterer Kurswechsel verändert historische Beträge nicht.

5. Backend und Frontend wie bisher starten:

   ```powershell
   python -m flask --app backend.app:create_app run --debug --port 5001
   python -m flask --app frontend.app:create_app run --debug --port 5000
   ```

6. Navigation **Statistik → Traces**, URL `http://127.0.0.1:5000/auswertungen/traces/`.

Es sind keine zusätzlichen Python-Pakete erforderlich.

## Erfasste Daten

- Rezeptzahl einschließlich archivierter Rezepte, zusätzlich archivierte Anzahl.
- Anzahl sämtlicher gespeicherter Rezeptversionen.
- Modulverzeichnisse mit `__init__.py`, getrennt von Modulen mit registrierter
  `/api/v1/<modul>`-Route. Ein Verzeichnis allein bedeutet nicht fertig implementiert.
- Brauanlagen und Komponenten.
- Tokens und Kosten insgesamt und pro UTC-Monat, Chat, Modul, Modell oder Vorgang.
- Zeit-, Modul-, Modell-, Anbieter- und Chat-ID-Filter, paginierte Gruppenergebnisse.
- Jede tatsächliche KI-Anfrage zählt separat, einschließlich Tool-Folgerunden.
- Chat, Rezept-RAG-Suche, Rezeptumwandlung, Hardware-Recherche,
  Komponentenbildgenerierung sowie Rezept- und Hardware-Indexierungsaufträge
  erhalten Traces mit geordneten Spans. Nicht in einem Aktions-Trace aufgerufene
  KI-HTTP-Anfragen erhalten automatisch einen eigenen Trace. Wiederholte
  Provideranfragen werden je Versuch als eigene KI-Nutzungsdatensätze und
  Modellaufruf-Spans erfasst.
- Trace-Metadaten enthalten nur freigegebene Metadaten wie Längen, Modellparameter,
  Treffer-IDs und Scores. Texte, Prompts und Antworten werden nicht zusätzlich
  in Trace-Tabellen gespeichert.
- Chat und Zusammenfassungen im Chat, Rezeptumwandlung und Hardware-Recherche.
- Chat-IDs werden bei neuen Chat-Anfragen und Rezeptumwandlungen mitgesendet.
  Der normale Chat behält dieselbe UUID beim Navigieren bis zur Archivierung.
- Anfragen ohne UUID (z.B. bisheriges Vergleichstool und direkte API-Tests)
  erscheinen unter „Ohne Chatzuordnung“.

Es werden keine Prompts oder Chattexte zusätzlich in der Verbrauchstabelle gespeichert.
Alle Zeitangaben der API gelten in UTC. `from` ist inklusive, `to` exklusiv.

## Kosten und Vollständigkeit

OpenRouter: `usage.cost` wird als Anbieterbetrag in USD gespeichert.
Direktes OpenAI: `stream_options.include_usage` wird angefordert. Tokenangaben
allein liefern keinen Rechnungsbetrag. Optional kann ein passender eigener Tarif
in `shared/auswertungen/prices.yaml` eingetragen werden.

Tarifstruktur (Zahlen durch die Preise des eigenen Modells ersetzen):

```yaml
openai:
  gpt-MODELL:
    input: 1.0
    output: 2.0
    cached_input: 0.5
```

**Diese Zahlen sind nur Strukturbeispiele, keine Modellpreisempfehlung.**
Einheit: USD pro Million Tokens. Die exakte zurückgemeldete Modellkennung muss
übereinstimmen; Versionssuffixe sind relevant. Anbieterbeträge haben Vorrang.
Berechnete Kosten sind ausdrücklich Schätzungen. Cache-Lesetokens werden gesondert
berechnet; ohne dafür nötigen Tarif bleibt der Preis unbekannt. Bei Cache-Schreib-
oder Audio-Inputtokens wird nicht mit einem unvollständigen Tarif geschätzt.

Unbekannte Werte bleiben NULL. Null Euro wird nur bei bekanntem Nullbetrag und
vorhandenem Kurs gespeichert. Die Anzeige summiert bekannte Werte und nennt die
Anzahl fehlender Beträge/Tokenmeldungen. Summen mit Lücken sind keine Gesamtabrechnung.
Umsatzsteuer, Wechselkursgebühren und Aufladegebühren sind nicht enthalten.

Verbrauch wird ab Installation erfasst. Alte Chats können nicht exakt nachberechnet
werden. Bei abgebrochenen Streams kann die abschließende Usage fehlen; diese Lücke
wird angezeigt. Nach einem harten Prozessabbruch kann ein Eintrag `pending` bleiben.
Die Liste der letzten Aufrufe zeigt für erfolgreiche Aufrufe `none` als Fehlertyp
und `unversioned`, wenn kein Prompt-Version-Tag konfiguriert wurde. Historische
Einträge ohne Request-ID erhalten eine lokale Kennung `legacy-<Datensatz-ID>`;
ihre unbekannte Laufzeit wird als „nicht erfasst“ angezeigt und nicht geschätzt.
Fehlende OpenRouter-Werte werden bei bekannter Generation-ID über
`GET /api/v1/generation` nachgefragt. Bei verzögerter Verfügbarkeit erfolgt
eine weitere Nachprüfung 15 Sekunden später im Hintergrund; beim Öffnen der
Auswertung wird sie höchstens alle fünf Minuten erneut gestartet. Dafür ist
kein Skriptstart erforderlich. Ohne Anfrage-ID, Anbieterberechtigung oder
Wechselkurs bleiben die entsprechenden Werte unbekannt.
Jede Anwendung kann nur ihre eigenen über den gemeinsamen HTTP-Zugang laufenden
Anfragen erfassen, nicht den Gesamtverbrauch eines geteilten Fortbildungs-API-Keys.

Eine eigene kurze SQLAlchemy-Session erhält Verbrauchsdaten unabhängig vom Rollback
fachlicher Änderungen. Die Tabelle muss vor der ersten KI-Anfrage angelegt werden.
Schlägt ihr initiales Anlegen eines Eintrags fehl, beginnt keine Anbieteranfrage.
Scheitert das abschließende Update, bleibt der offene Eintrag erhalten und ein Fehler
wird serverseitig protokolliert; Chatantworten werden dadurch nicht verworfen.
Trace- und Span-Schreibvorgänge verwenden ebenfalls kurze, unabhängige Sessions.
Fehler der Trace-Telemetrie werden protokolliert und verändern den fachlichen
Aufruf nicht. Die Liste zeigt maximal 100 aktuelle Traces; ältere Datensätze
bleiben in SQL erhalten. Ein Client-Abbruch schließt den Aktions-Trace mit
`aborted`; nicht gestartete nachgelagerte Schritte werden nicht künstlich erzeugt.

## API

```text
GET /api/v1/auswertungen/overview
GET /api/v1/auswertungen/usage
GET /api/v1/auswertungen/usage?group_by=month
GET /api/v1/auswertungen/usage?group_by=chat
GET /api/v1/auswertungen/usage?group_by=model&module=rezepte
GET /api/v1/auswertungen/usage?from=2026-11-01&to=2026-12-01
GET /api/v1/auswertungen/usage?conversation_id=<UUID>
GET /api/v1/auswertungen/traces
GET /api/v1/auswertungen/traces/<trace_id>
```

Weitere Parameter: `provider`, `model`, `module`, `limit` (1–500, Standard 100),
`offset` (ab 0). `totals` umfasst sämtliche zum Filter passenden Anfragen,
unabhängig von der aktuellen Gruppenseite. Geld wird als Dezimalstring übertragen.

## Erweiterung

1. Im jeweiligen Modul eine `statistics.py` mit `get_statistics()` anlegen.
2. Die Funktion in `auswertungen/registry.py` unter dem Modulnamen registrieren.
3. Neue Kennzahlen erscheinen in der API und im aufklappbaren Bereich
   „Alle Modulkennzahlen“. Prominente Karten lassen sich zusätzlich im Template ergänzen.
4. Weitere KI-Anbindungen verwenden `backend.app.core.ai_http.post_ai` mit
   `provider`, `module` und `operation`. Streaming-Antworten müssen gelesen und
   in einem `finally` geschlossen werden. Kein blindes Monkeypatching von requests.

## Tests

```powershell
python -m unittest discover -s tests -p test_auswertungen.py -v
```

22 Offline-Integrationstests gegen temporäres SQLite. Gemockte Netzwerkantworten,
keine echten API-Anfragen und keine Anbietergebühren. Geprüft werden echte
Flask-Routen, Frontend-Rendering und die bestehenden KI-Aufrufpfade.
Kein Live-Anbietertest und kein MySQL-Lauf enthalten.

## Dokumentationsgrundlage

- https://openrouter.ai/docs/cookbook/administration/usage-accounting
- https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create

## Korrektur vom 30.11.2026 (Projektstand 18:42)

Die aktuelle Hardware-Recherche mit PDF-/Bildunterstützung war nicht mehr an den
gemeinsamen HTTP-Zugang angeschlossen. Diese Verbindung ist wiederhergestellt;
Bildauswahl, Bildausschnitte und deutsche Komponentenbeschreibungen bleiben erhalten.
OpenRouter-Streams fordern Usage ausdrücklich an. Die Parameter werden von aktuellen
OpenRouter-Endpunkten gegebenenfalls ignoriert, helfen aber kompatiblen Gateways.
Fehlende native Tokenzahlen und Kosten können über die bekannte Generation-ID
nachgeladen werden. Getrennte Usage-Chunks werden zusammengeführt.

Die Auswertung zeigt USD separat von EUR. Fehlender Eurokurs versteckt damit keine
bereits vorhandenen Dollarkosten mehr. EUR bleibt ohne gültigen Kurs unbekannt.

Optional: vorhandene unvollständige Einträge sofort nachprüfen (keine neuen Modellanfragen):

```powershell
python -m backend.repair_ai_usage
```

Standardmäßig werden maximal 100 Einträge betrachtet, alternativ `--limit 1000`.
Bekannte Beträge und Tokens werden nicht überschrieben. Fehlende EUR-Beträge
verwenden einen bereits gespeicherten Kurs, andernfalls den jetzt konfigurierten
Kurs aus `.env`. Das ist keine Rekonstruktion des historischen Wechselkurses.
Vorhandene Statuswerte werden beim Nachladen nicht geändert. Die Ausgabe nennt
die Anzahl ohne Wechselkurs, ohne Anfrage-ID bzw. Schlüssel und aktuell beim
Anbieter nicht abrufbare Einträge. Die PDF-Verarbeitung importiert `pymupdf`
anstelle der veralteten `fitz`-API.
Nicht erfasste Hardwareaufrufe ohne gespeicherte Anfrage-ID sind nicht rekonstruierbar.
Ein geteilter Key kann den Zugriff auf Generation-Metadaten verweigern.

Quelle für die Metadaten-Nachabfrage:
https://openrouter.ai/docs/api/api-reference/generations/get-generation

22 Offline-Tests bestanden; kein Live-Aufruf mit dem Fortbildungs-Key möglich.
