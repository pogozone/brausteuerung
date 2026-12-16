# Brausteuerung

**KI-gestützte Rezeptentwicklung und Anlagenverwaltung für kleine Brauereien**  
Prototyp in Entwicklung · Stand 16. Dezember 2026

Wie lässt sich ein erprobtes Bier auf einer kleineren Anlage brauen? Brausteuerung verbindet einen Rezeptassistenten mit versionierten Rezepten und technischen Anlagenprofilen. Der Assistent „Brauknecht“ hilft beim Entwurf. Die Anwendung prüft die Struktur des Rezepts und berechnet die Mengen für die Zielanlage.

## Vom Gespräch zur Rezeptversion

1. **Entwerfen.** Im Chat einen Bierstil und die gewünschten Aromen beschreiben. Bei Bedarf vorhandene Rezepte oder Anlagendaten über die semantische Suche einbeziehen.
2. **Prüfen.** Den Gesprächsstand in ein strukturiertes Rezept umwandeln. Im JSON-Editor Hauptguss, Nachguss, Zutaten, Zugaben und Rastzeiten kontrollieren.
3. **Anpassen.** Eine gespeicherte Version und ein Anlagenprofil auswählen. Mengen und Warnungen in der Vorschau prüfen und das Ergebnis als eigene Version speichern.
4. **Nachvollziehen.** In den Auswertungen KI-Aufrufe, Verbrauch, Kosten und Laufzeiten untersuchen. Die verfügbaren Messwerte hängen vom Anbieter ab.

### Beispiel aus der Braupraxis

Ein Rezept verwendet 50 l Hauptguss und 30 l Nachguss. Bei 30 l verfügbarem Brauwasser beträgt der Faktor 30 / 80 = 0,375. Aus 8 kg Malz werden 3 kg. Das ursprüngliche Gussverhältnis ergibt **18,75 l Hauptguss und 11,25 l Nachguss**. Wer auf der kleinen Anlage mit 20 l und 10 l arbeitet, muss die Aufteilung gesondert prüfen.

Die Berechnung erhält Zielwerte wie Stammwürze und Bittere. Ob die Anlage sie erreicht, hängt unter anderem von Ausbeute und Hopfenausnutzung ab. Die direkte Gerätesteuerung ist [geplant](docs/roadmap.md).

## Lokal ausprobieren

Für einen ersten Rundgang Python ab 3.12 einrichten, die Pakete installieren und die Vorlage `.env.example` bei einer Neuinstallation als `.env` kopieren. Mit `python start_app.py --local` starten beide Webdienste mit der lokalen SQLite-Datenbank. Die [Installationsanleitung](docs/installation.md) beschreibt die Einrichtung unter Windows und Linux sowie den optionalen Betrieb mit KI und Qdrant.

Nach vollständiger Konfiguration startet `python start_app.py` die Dienste. Die Oberfläche läuft auf [Port 5000](http://127.0.0.1:5000/), das Backend auf [Port 5001](http://127.0.0.1:5001/).

## Technik und Dokumentation

Zwei Flask-Anwendungen verbinden eine Jinja- und JavaScript-Oberfläche mit einer REST-API. SQLAlchemy verwaltet die Fachdaten. Qdrant liefert ähnliche Dokumente für die KI. Für die Ablaufverfolgung steht optional Langfuse zur Verfügung.

- [Architektur und Datenfluss](docs/architektur.md) · [Datenmodell](docs/datenmodell.md) · [API](docs/api/README.md)
- [KI, Werkzeuge und Rezeptsuche](docs/ki-integration.md) · [Architekturentscheidungen](docs/decisions/README.md)
- [Entwicklung](docs/entwicklung.md) · [Tests](docs/tests/README.md) · [Änderungen](CHANGELOG.md)
