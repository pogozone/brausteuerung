# Auswertungen installieren

Dieses ZIP enthält ausschließlich neue und geänderte Dateien gegenüber dem
Projektstand vom 30.11.2026 einschließlich Hardwaremodul und Quellen-Update.

1. Backend/Frontend stoppen; ZIP im Projektverzeichnis entpacken.
2. Im Projektverzeichnis `python -m backend.update_auswertungen` ausführen.
   Nur die neue Tabelle wird angelegt; keine vorhandenen Daten werden gelöscht.
3. In `.env` den eigenen Umrechnungskurs ergänzen: `AI_USD_TO_EUR=...`
   Einheit: EUR pro 1 USD. Ohne Kurs werden Eurobeträge als unbekannt angezeigt.
4. Backend und Frontend wie bisher neu starten.
5. Im Hauptmenü **Auswertungen** öffnen: `/auswertungen/`.

Kein Aufruf des vorhandenen destruktiven `init_db.py` erforderlich!

OpenRouter-Kosten werden aus Anbieterangaben übernommen. Für direktes OpenAI
können eigene Modellpreise in `shared/auswertungen/prices.yaml` hinterlegt werden;
diese Beträge sind Schätzungen. Ohne Tarif bleibt der Preis unbekannt.

Detaillierte Anleitung, API, Erweiterungen und Grenzen:
`backend/app/modules/auswertungen/README.md`.

Verbrauchserfassung startet ab Installation, nicht rückwirkend.
16 Offline-Integrationstests bestanden. Kein kostenpflichtiger Live-Anbietertest.
Testbefehl: `python -m unittest discover -s tests -p test_auswertungen.py -v`
