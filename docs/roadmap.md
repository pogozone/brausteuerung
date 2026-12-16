# Entwicklungsstand und Ausblick

Stand 16. Dezember 2026. Die Übersicht beschreibt den Quellcode des Prototyps. Sie enthält keine Zusagen zu Veröffentlichungsterminen.

| Bereich | Vorhanden | Offene Punkte |
| --- | --- | --- |
| Rezepte | Chat, Umwandlung, Editor, Rezeptversionen und Anpassung | [Archivierungsfälle](tests/README.md) abschließen und den vollständigen Ablauf prüfen |
| Hardware | Anlagenprofile, Komponenten, Bilder, Dokumente und Recherche | Reale Profilwerte und Grenzfälle an Testanlagen prüfen |
| Suche | Getrennte Rezept- und Hardwareindizes | Trefferqualität anhand wiederholbarer Beispielfragen bewerten |
| Auswertungen | Verbrauch, Kosten, Traces und Monitoring | Vollständigkeit je Anbieter überprüfen |
| Glossar | Eigene API und Weboberfläche | Fachinhalte laufend pflegen |

## Vor einer öffentlichen Vorstellung

1. Den lokalen Start unter Windows und den Gesamtstart mit Docker und konfigurierten KI-Diensten prüfen.
2. Den [Demodurchlauf](entwicklung.md) mit anonymisierten Daten durchführen und Screenshots der überprüften Schritte ergänzen.
3. Testergebnisse automatisch erzeugen und den API-Vertrag vervollständigen.
4. Vor einer Veröffentlichung Zugänge, Beispielinhalte, Nutzungsrechte und Git-Historie prüfen.

## Weiterer Ausbau

Für Belegungsplanung, Lagerhaltung, Benutzerverwaltung, Protokolle und Steuerung existieren Modulstrukturen. Die direkte Ausführung von Brauplänen auf realen Geräten bleibt ein eigenes Entwicklungsziel. Die aktuelle Oberfläche ist für lokale Entwicklungs- und Demonstrationszwecke vorgesehen.
