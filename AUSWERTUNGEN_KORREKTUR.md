# Korrektur der Verbrauchserfassung

Basiert auf dem hochgeladenen Stand `brausteuerung-kontext-20261130-184234.zip`.
Enthält ausschließlich neue/geänderte Dateien gegenüber genau diesem Stand.

## Installation

1. Backend und Frontend stoppen. ZIP im Projektverzeichnis entpacken.
2. Bei Bedarf die neue Tabelle sicherstellen:
   `python -m backend.update_auswertungen`
   Keine Tabellen werden gelöscht. Keine weiteren Spalten nötig.
3. Für Eurobeträge eigenen Kurs in `.env` ergänzen: `AI_USD_TO_EUR=...`
   Einheit EUR pro USD. Dollarbeträge sind auch ohne diesen Kurs sichtbar.
4. Optional bestehende unvollständige Einträge ergänzen:
   `python -m backend.repair_ai_usage`
   Dabei werden nur Metadaten gelesen und fehlende Werte ergänzt.
5. Backend und Frontend neu starten. Eine neue KI-Anfrage durchführen.
6. Auswertungen öffnen, alte Filter ggf. zurücksetzen.

## Behoben

- Aktuelle Hardware-Recherche verwendet wieder die Verbrauchserfassung.
- OpenRouter-Streams fordern Usage ausdrücklich an.
- Fehlende OpenRouter-Token/Kostenwerte werden bei bekannter Generation-ID
  einmal über die Metadaten-API nachgeladen.
- Getrennte Usage-Chunks verlieren keine vorher gelieferten Tokenzahlen mehr.
- Fehlendes abschließendes DB-Update kann beim Schließen erneut versucht werden.
- Dollarbeträge werden separat ausgewertet und angezeigt, auch ohne Eurokurs.
- Fehlende Daten werden in der Oberfläche erklärt.

Alte Aufrufe ohne Verbrauchseintrag und Anfrage-ID lassen sich nicht nachträglich
aus Chattext abrechnen. Metadatenabfragen können durch Key-Berechtigungen oder
verzögerte Bereitstellung scheitern; dann bleiben die Werte unbekannt.
Bei fehlendem historischen Kurs benutzt das Reparaturscript für noch fehlende
Eurobeträge den aktuell konfigurierten Kurs. Bekannte Werte bleiben erhalten.

22 Offline-Integrationstests bestanden, einschließlich aktueller Hardware-Recherche,
Chat-Streaming, Tool-Runden, Reparatur und HTML-Anzeige. Keine Live-Anbieterprüfung.

Testbefehl:
`python -m unittest discover -s tests -p test_auswertungen.py -v`
