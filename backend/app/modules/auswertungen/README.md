# Auswertungen · Backend

**Entwicklungsstand** · 🟡 Teilweise implementiert

- **Bereits vorhanden** – KI-Aufrufe, Verbrauch, Laufzeiten und Warnungen auswerten. Ohne Anbieterbetrag oder passenden Tarif bleiben Kosten unbekannt.
- **Nächster Schritt** – Die Vollständigkeit der Kosten je Anbieter und Modell prüfen.

[Funktionsübersicht](../../../../README.md#funktionsumfang) · [Roadmap](../../../../docs/roadmap.md)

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

4. Für KI-Monitoring-Grenzwerte, Warnungen und die Browser-Sitzungszuordnung
   zusätzlich das idempotente Datenbankupdate ausführen:

   ```powershell
   python -m backend.update_ai_monitoring
   ```

   Es legt die Tabellen für Grenzwerte, Warnungsinstanzen und Quittierungen an
   und ergänzt `ai_usage.monitor_session_id`. Bestehende Verbrauchsdaten bleiben
   erhalten.

5. Für Eurobeträge in der vorhandenen `.env` ergänzen:

   ```dotenv
   # EUR pro 1 USD. Eigenen Kurs eintragen; Beispielwert, kein aktueller Kurs!
   AI_USD_TO_EUR=0.90
   ```

   Ohne gültigen positiven Kurs bleiben die Eurobeträge unbekannt.
   Der beim Start einer Anbieteranfrage verwendete Kurs wird gespeichert.
   Ein späterer Kurswechsel verändert historische Beträge nicht.

6. Backend und Frontend wie bisher starten:

   ```powershell
   python -m flask --app backend.app:create_app run --debug --port 5001
   python -m flask --app frontend.app:create_app run --debug --port 5000
   ```

7. Navigation **Statistik → KI-Monitoring**, URL
   `http://127.0.0.1:5000/auswertungen/monitoring/`.

Für Statistik und Monitoring sind keine weiteren Python-Pakete erforderlich.
Der optionale Langfuse-Export verwendet das in `requirements.txt` und
`pyproject.toml` aufgeführte SDK.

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

## KI-Monitoring

Nach Abschluss eines KI-Aufrufs werden aktive Grenzwerte gegen den gespeicherten
`ai_usage`-Datensatz geprüft. Retries zählen als einzelne Anbieteranfragen; für
Anzahl der Versuche pro logischem Aufruf wird der bestehende `attempts`-Wert
verwendet. Fehler beim Auswerten oder Speichern des Monitorings werden
serverseitig protokolliert und beeinflussen die KI-Antwort nicht. Nachträglich
ergänzte Token- und Kostendaten lösen eine erneute Auswertung aus.

Geldbeträge werden als `Decimal`/SQL-`NUMERIC` in USD verglichen. Unbekannte
Request-Kosten lösen keine Request-Kostenwarnung aus. Aggregierte Kosten zählen
bekannte Beträge; wenn diese den Grenzwert bereits erreichen, kann eine Warnung
mit Kennzeichnung „mindestens“ entstehen. Liegt die bekannte Summe darunter,
wird bei fehlenden Kosten nicht gewarnt. Token-Aggregate verhalten sich analog.
Tokenzahlen, Versuche und Millisekunden müssen als ganze Zahlen angegeben
werden. Fehlerquoten und sämtliche Geldgrenzwerte akzeptieren höchstens 2
Nachkommastellen; gespeicherte Kostenmessungen behalten ihre volle Decimal-
Präzision. Der Alarm löst jeweils bei Messwert ≥ Grenzwert aus.
In Statistik- und Monitoring-Ansichten werden Geldbeträge und Prozentwerte mit
zwei Nachkommastellen, Zählwerte und Millisekunden ohne Nachkommastellen
angezeigt. Geld wird deutsch gruppiert (z. B. `1.234,56 USD`); fehlende Kosten
bleiben „unbekannt“. Zeitstempel erscheinen einheitlich als
`TT.MM.JJJJ, HH:mm:ss UTC`. Diese reine Anzeigeformatierung verändert weder
gespeicherte Messwerte noch Grenzwertvergleiche; API-Dezimalwerte bleiben
maschinenlesbar mit Dezimalpunkt.

Alle Zeitfenster verwenden naive UTC-Zeitstempel in SQL und UTC bei der
Auswertung. Kalenderstunden, -tage und -monate beginnen am jeweiligen UTC-
Kalenderanfang; Kalenderwochen laufen Montag 00:00 UTC bis zum nächsten Montag
exklusiv. Fehlerquote und p95 verwenden gleitende Fenster von 60 bis 604.800
Sekunden und brauchen die konfigurierbare Mindestzahl an Requests. Request-
Warnungen werden pro Grenzwert, Feature und UTC-Stunde zusammengefasst, um
wiederholte Modale zu vermeiden; der aktuelle Messwert und Request-Bezug dieser
Warnung werden aktualisiert.

Das Frontend erzeugt eine zufällige 128-Bit-Kennung in einem HttpOnly-,
SameSite-Lax-Cookie und fragt offene Warnungen alle fünf Sekunden ab. Mehrere
Warnungen werden geordnet in einer Modal-Warteschlange gezeigt. Quittieren
schließt nur das Modal für diese Browsersitzung; die Warnung bleibt dauerhaft
auf der Seite **Statistik → KI-Monitoring** sichtbar. Wird eine vollständig
bekannte, korrigierte Aggregatsumme wieder unterschwellig, wird die Warnung als
„Entschärft“ markiert statt gelöscht. Unvollständige Summen werden nicht als
entschärft gewertet; wird eine zuvor entschärfte Messung wieder unvollständig,
bleibt die Warnung mit diesem Status sichtbar, aber löst ohne bestätigte
Grenzwertüberschreitung kein Modal aus. Warnungen aus Hintergrundaufrufen ohne
Browserkennung erhalten einen globalen Empfänger und werden allen abfragenden
Browser-Sitzungen zugestellt.

Die Anwendung hat derzeit kein angemeldetes Benutzer- oder Rollenmodell.
Grenzwerte und vorhandene Statistikdaten sind daher nicht rollenbasiert
abgeschirmt; die Warnungszustellung ist nur auf Browser-Sitzungsebene begrenzt.
Die Session-Kennung ist keine Authentifizierung und darf nicht als solche
verwendet werden.

## Langfuse-Tracing

Optional kann die bestehende, dauerhafte Trace-/Span-Hierarchie zusätzlich an
Langfuse gesendet werden. Installiert ist der aktuelle Python-SDK-Major v5;
die Integration wird erst aktiviert, wenn `LANGFUSE_PUBLIC_KEY` und
`LANGFUSE_SECRET_KEY` gesetzt sind. `LANGFUSE_BASE_URL` kann für andere
Langfuse-Regionen oder Self-hosting angepasst werden. Die App startet ohne
Langfuse-Schlüssel unverändert und benötigt keine Migration.

Jeder vorhandene lokale Trace wird mit derselben 32-stelligen `trace_id` als
Langfuse-Trace übertragen. Lokale Spans werden mit ihrer bestehenden
Verschachtelung und Reihenfolge exportiert; Modellversuche erscheinen als
`generation`-, Embedding-Aufrufe als `embedding`- und Qdrant-/Retrieval-Schritte
als `retriever`-Beobachtungen. Vorhandene Token- und USD-Kostendaten kommen aus
`ai_usage`, verknüpft über die bestehende `call_id`; es wird keine zweite
Nutzungsquelle eingeführt.

Die Übertragung nutzt den asynchronen SDK-Exporter und beeinflusst den
KI-Aufruf nicht. SDK-Fehler werden protokolliert, aber nicht an Nutzer
weitergegeben. Bei Prozessende werden gepufferte Ereignisse best-effort
geflusht. Es werden nur die bereits freigegebenen Span-Metadaten übertragen;
Nutzereingaben, Prompts, Rezepttexte und Antworten werden weder als Input noch
als Output an Langfuse gesendet. Fehlende Token- oder Kostendaten bleiben
unbekannt; Kosten werden nur für bekannte USD-Beträge explizit übermittelt.
Die Langfuse-spezifische Zuordnung aus normalisiertem Beobachtungsnamen und
Beobachtungstyp wird zusätzlich in den vorhandenen JSON-Attributen der Traces
und Spans lokal abgelegt. Weitere übertragene Felder sind bereits durch Trace-
und Span-Spalten, Attribute oder den verknüpften `ai_usage`-Datensatz abgedeckt;
es entsteht keine zweite Nutzungsquelle und keine zusätzliche Migration.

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
GET /api/v1/auswertungen/usage/<call_id>
GET /api/v1/auswertungen/monitoring
GET /api/v1/auswertungen/monitoring/alerts/pending
POST /api/v1/auswertungen/monitoring/alerts/<alert_id>/ack
GET /api/v1/auswertungen/monitoring/thresholds
POST /api/v1/auswertungen/monitoring/thresholds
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
python -m pytest --no-cov backend/app/modules/auswertungen/tests frontend/app/modules/auswertungen/tests -q
```

Die Statistik- und Monitoring-Modultests verwenden temporäres SQLite und
gemockte Anbieterantworten; sie erzeugen keine echten KI-Aufrufe oder
Anbietergebühren. Sie prüfen unter anderem Flask-Routen, Frontend-Rendering,
Grenzwertberechnung, verspätete Nutzungsdaten, parallele Warnungserzeugung,
Retries und Streaming-Abbruch. Ein Live-Anbietertest und ein MySQL-Lauf sind
nicht enthalten.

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
