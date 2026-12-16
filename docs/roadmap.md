# Entwicklungsstand und Ausblick

Stand 16. Dezember 2026 · [Statusdefinitionen und Funktionsübersicht](../README.md#funktionsumfang)

## Bestehende Funktionen und bekannte Einschränkungen

| Bereich | Heute nutzbar | Grenze |
| --- | --- | --- |
| Rezepte | Chat, Editor, Versionierung und Archivierung | Die Oberfläche bietet keine Wiederherstellung archivierter Rezepte. |
| Anlagenplanung | Mengen skalieren und Profilgrenzen prüfen | Die Vorschau beruht auf den hinterlegten Werten. Sie liefert keine Messwerte eines realen Suds. |
| Hardware | Profile, Komponenten, Bilder, Dokumente und Recherche | Technische Angaben aus der KI-Recherche müssen vor der Übernahme geprüft werden. |
| Rezeptchat | Quellen auswählen und Werkzeugaufrufe zulassen | Ein formal gültiger Entwurf kann fachliche Fehler enthalten. |
| Suche | Getrennte Rezept- und Hardwareindizes | Die semantische Suche benötigt Qdrant und einen aktuellen Index. |
| Auswertungen | Verbrauch, Traces, Kosten und Warnungen | Ohne Anbieterbetrag oder geeigneten Tarif bleibt der Preis unbekannt. Unbekannte Beträge zählen nicht als null. |
| Glossar | Begriffe suchen, anlegen und bearbeiten | Die inhaltliche Pflege erfolgt manuell. |

## Nächste Entwicklungsschritte

### Funktionen erweitern und prüfen

1. Die Wiederherstellung archivierter Rezepte in der Oberfläche ermöglichen und die Suche nach der Wiederherstellung prüfen.
2. Die [Anlagenanpassung](entwicklung.md#die-anpassung-reproduzierbar-prüfen) mit realen Profilen und Grenzwerten überprüfen.
3. Die Trefferqualität mit festen Beispielfragen und erwarteten Quellen bewerten.
4. Kosten und Tokenangaben je Anbieter mit dessen Abrechnung abgleichen und Lücken dokumentieren.
5. Glossareinträge fachlich prüfen und ergänzen.

### Vor einer öffentlichen Vorstellung

1. Den lokalen Start unter Windows und den Gesamtstart mit Docker und konfigurierten KI-Diensten prüfen.
2. Den [Demodurchlauf](entwicklung.md) mit anonymisierten Daten durchführen und Screenshots der überprüften Schritte ergänzen.
3. Testergebnisse automatisch erzeugen und den API-Vertrag vervollständigen.
4. Vor einer Veröffentlichung Zugänge, Beispielinhalte, Nutzungsrechte und Git-Historie prüfen.

## Langfristige Entwicklungsziele

Die fünf vorbereiteten Module besitzen jeweils ein Backend-Paket und eine Hinweisseite im Frontend. Für die folgenden Ziele gibt es keine verbindlichen Veröffentlichungstermine.

| Bereich | Status | Ziel |
| --- | --- | --- |
| Lagerhaltung | 🔵 Vorbereitet | Rohstoffe und Chargen verwalten und den Verbrauch je Sud erfassen. |
| Belegungsplanung | 🔵 Vorbereitet | Brautermine und Behälterbelegungen planen und zeitliche Konflikte erkennen. |
| Sudprotokolle | 🔵 Vorbereitet | Messwerte, Arbeitsschritte und Abweichungen für jeden Sud dokumentieren. |
| Benutzerverwaltung | 🔵 Vorbereitet | Benutzerkonten anlegen und Zugriffsrechte vergeben. |
| Brausteuerung | 🔵 Vorbereitet | Braupläne ausführen, Geräte ansprechen und den Anlagenstatus anzeigen. |
| Geräteanbindung | ⚪ Geplant | Pumpen und Heizungen an realen Anlagen ansteuern |
