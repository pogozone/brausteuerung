# Brausteuerung

**KI-gestützte Brauereiverwaltung mit Rezeptentwicklung und Anlagenanpassung**

Der Prototyp unterstützt kleine Brauereien bei der Planung. Langfristiges Ziel ist die automatisierte Steuerung des Brauprozesses.

Prototyp in Entwicklung · Stand 16. Dezember 2026 · Python ab 3.12

[Praxisbeispiel](#vom-rezeptentwurf-zur-zielanlage) · [Schnellstart](#schnellstart) · [Architektur](docs/architektur.md) · [Tests](docs/tests/README.md) · [Roadmap](docs/roadmap.md)

## Warum Brausteuerung?

Ein Sud gelingt auf der großen Anlage. Für den nächsten Versuch steht nur eine kleinere bereit. Wie viel Malz brauche ich jetzt? Passt die Maische in den Kessel? Und welche Rezeptfassung habe ich beim letzten Mal eigentlich gebraut?

Brausteuerung verbindet die Rezeptentwicklung mit den technischen Daten der verfügbaren Anlagen. Der KI-Assistent **Brauknecht** hilft beim Entwurf und bezieht auf Wunsch frühere Rezepte ein. Die Anwendung prüft Zutaten und Brauschritte, berechnet eine Anpassung und speichert sie als eigene Version. Das Ausgangsrezept bleibt erhalten.

## Vom Rezeptentwurf zur Zielanlage

1. **Bier entwerfen.** Im Chat beispielsweise ein trockenes IPA mit Hüll Melon entwickeln. Bei aktivierter Rezeptsuche passende Vorlagen einzeln für den Gesprächskontext freigeben.
2. **Rezept übernehmen.** Den letzten Gesprächsstand zusammenfassen und in strukturierte Rezeptdaten umwandeln. Im JSON-Editor Zutaten, Zugabezeitpunkte, Wassermengen und Rasten prüfen.
3. **Zielanlage wählen.** Eine gespeicherte Rezeptversion mit einem Anlagenprofil kombinieren. Die Vorschau zeigt die skalierten Mengen und weist auf offene Prüfungen hin.
4. **Variante speichern.** Die Anpassung als neue Version mit Anlagenbezug übernehmen und mit dem Ausgangsrezept vergleichen.

### Beispielrechnung mit 30 Litern Brauwasser

Das Ausgangsrezept benötigt insgesamt 80 Liter Wasser. Für die Zielanlage stehen 30 Liter zur Verfügung. Die Anwendung berechnet den Faktor **30 / 80 = 0,375** und behält das Verhältnis von Haupt- zu Nachguss bei.

| Größe | Ausgangsrezept | Angepasste Version |
| --- | ---: | ---: |
| Hauptguss | 50 l | 18,75 l |
| Nachguss | 30 l | 11,25 l |
| Brauwasser gesamt | 80 l | 30 l |
| Pilsner Malz | 8 kg | 3 kg |

Wer auf der kleinen Anlage üblicherweise mit 20 l Hauptguss und 10 l Nachguss arbeitet, erkennt an der Vorschau, wo eine manuelle Entscheidung nötig ist. Die Wassersumme stimmt in beiden Fällen. Die Aufteilung verändert jedoch die Maischedicke.

Die maximale Brauwassermenge ist eine feste Obergrenze. Erreicht der Hauptguss allein bereits das Maischelimit, bricht die Berechnung ab. Für das tatsächliche Maische- und Kochvolumen fehlen je nach Anlage Angaben zur Verdrängung durch die Schüttung, zur Wasserbindung und zu Verlusten. Diese Größen müssen vor Ort geprüft werden. Stammwürze, Bittere und Farbe bleiben Zielwerte.

[Den Ablauf mit Beispieldaten nachvollziehen](docs/entwicklung.md) · [Berechnungsregeln und Datenfluss](docs/modulkommunikation.md)

## Funktionsumfang

Der Status beschreibt den Stand im lokalen Prototyp. Er sagt nichts über die Produktionsreife aus.

| Status | Bedeutung |
| --- | --- |
| 🟢 Implementiert | Die beschriebene Funktion ist im Prototyp nutzbar. |
| 🟡 Teilweise implementiert | Die Funktion ist mit den genannten Einschränkungen nutzbar. |
| 🔵 Vorbereitet | Modulstruktur und Hinweisseite existieren. Die beschriebene Fachfunktion steht noch aus. |
| ⚪ Geplant | Die Funktion ist als Entwicklungsziel beschrieben. |

| Bereich | Status | Funktion oder Ziel |
| --- | --- | --- |
| Rezeptverwaltung | 🟢 Implementiert | Erstellen, bearbeiten, versionieren und archivieren |
| Anlagenanpassung | 🟢 Implementiert | Mengen berechnen, Grenzen prüfen und eine neue Version speichern |
| Brauknecht | 🟢 Implementiert | Chats speichern, Rollen und Modellparameter wählen und Entwürfe im Editor prüfen |
| Semantische Suche und RAG | 🟢 Implementiert | Rezepte und Hardware getrennt indexieren und durchsuchen, ausgewählte Rezepte im Chat nutzen |
| Tool Calling | 🟢 Implementiert | Im Chat freigegebene Rezeptversionen per Werkzeugaufruf abrufen |
| Hardwareverwaltung | 🟢 Implementiert | Anlagen, Standorte, Profile, Komponenten, Bilder und PDFs verwalten |
| KI-Recherche | 🟢 Implementiert | Hardwaredaten als bearbeitbaren Entwurf übernehmen |
| Glossar | 🟢 Implementiert | Fachbegriffe anlegen, bearbeiten und suchen |
| KI-Monitoring | 🟢 Implementiert | Anfragen, Tokenverbrauch und Laufzeiten prüfen, Grenzwerte und Warnungen verwalten |
| Kostenübersicht | 🟡 Teilweise implementiert | Anbieterbeträge und Schätzungen anzeigen. Fehlende Preise können Summen unvollständig machen |
| Wiederherstellung | ⚪ Geplant | Archivierte Rezepte über die Oberfläche zurückholen |
| Lagerhaltung | 🔵 Vorbereitet | Rohstoffe und Chargen verwalten und den Verbrauch je Sud erfassen. |
| Belegungsplanung | 🔵 Vorbereitet | Brautermine und Behälterbelegungen planen und zeitliche Konflikte erkennen. |
| Sudprotokolle | 🔵 Vorbereitet | Messwerte, Arbeitsschritte und Abweichungen für jeden Sud dokumentieren. |
| Benutzerverwaltung | 🔵 Vorbereitet | Benutzerkonten anlegen und Zugriffsrechte vergeben. |
| Brausteuerung | 🔵 Vorbereitet | Braupläne ausführen, Geräte ansprechen und den Anlagenstatus anzeigen. |
| Geräteanbindung | ⚪ Geplant | Pumpen und Heizungen an realen Anlagen ansteuern |

Die [Roadmap](docs/roadmap.md) erläutert Einschränkungen und nächste Schritte. Die [Installation](docs/installation.md) beschreibt die Voraussetzungen für KI und Vektorsuche.

## Architektur und Technologien

Zwei Flask-Anwendungen teilen sich die Arbeit. Das Frontend rendert die Seiten und leitet fachliche Anfragen an das Backend weiter. Das Backend stellt die REST-API unter `/api/v1` bereit, validiert Eingaben und verwaltet die Fachdaten. Ein separater Prozess aktualisiert bei Bedarf die Suchindizes.

[![Systemübersicht mit Weboberfläche, Backend, Datenhaltung, KI-Diensten und Indexer](docs/diagrams/system-architecture.svg)](docs/diagrams/system-architecture.svg)

[KI-Aufrufe vom Chat zum Rezept](docs/architektur.md#vom-chat-zum-rezept) · [Anpassung an die Brauanlage](docs/architektur.md#anpassung-an-die-brauanlage) · [Bearbeitbare Übersicht](docs/diagrams/system-architecture.mmd)

| Aufgabe | Technologien |
| --- | --- |
| Weboberfläche | Flask, Jinja, JavaScript, HTML, CSS |
| Backend und Validierung | Python, Flask, REST, JSON Schema |
| Datenhaltung | SQLAlchemy, SQLite für den lokalen Einstieg, optional MySQL über PyMySQL |
| KI und Suche | OpenRouter, OpenAI, Embeddings, Qdrant |
| Betrieb und Diagnose | Docker Compose für Qdrant, lokale Traces, optional Langfuse |
| Qualitätssicherung | pytest, pytest-cov, pytest-socket, Ruff, GitHub Actions |

[Architektur und Datenfluss](docs/architektur.md) · [Datenmodell](docs/datenmodell.md) · [API-Beispiele](docs/api/README.md) · [Architekturentscheidungen](docs/decisions/README.md)

### Wie die KI eingebunden ist

- **Kontextauswahl (RAG).** Die semantische Suche schlägt ähnliche Rezeptversionen vor. Der Nutzer entscheidet, welche Treffer das Modell erhält. Der Hardwareindex steht für die separate administrative Suche bereit.
- **Werkzeugaufrufe (Tool Calling).** Im Rezeptchat kann das Modell freigegebene Treffer auflisten und Details einzelner Versionen abrufen. Die Anwendung kontrolliert den Zugriff auf diese Daten.
- **Strukturierte Ausgabe.** Die Umwandlung erzeugt einen Rezeptentwurf. Zusätzlich zur Schemaprüfung kontrolliert die Fachlogik beispielsweise, ob die Summe der Zugaben die verfügbare Menge einer Zutat überschreitet.
- **Nachvollziehbarkeit.** Traces verbinden Verarbeitungsschritte mit Modellanfragen. Die Auswertungen zeigen verfügbare Token- und Kostenangaben. Fehlende Anbieterangaben können die Summen unvollständig machen.

[Anbieter, Modelle und Suchindizes konfigurieren](docs/ki-integration.md) · [Erfahrungen mit lokalen Sprachmodellen](docs/evaluation.md)

## Schnellstart

Für einen ersten Rundgang genügen Python ab 3.12 und SQLite. Die folgenden Befehle gelten für eine **Neuinstallation im Projektstamm**. Sie legen eine lokale `.env` nur an, wenn noch keine existiert.

Bei einer bestehenden Installation zuerst `SQLALCHEMY_DATABASE_URI` prüfen und die Datenbank sichern. Auch der lokale Start verwendet die konfigurierte Datenbank und kann Tabellen anlegen oder bestehende Schemata aktualisieren.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt
if (!(Test-Path .env)) {
    @(
        'SQLALCHEMY_DATABASE_URI=sqlite:///brausteuerung-demo.sqlite3'
        'BACKEND_API_URL=http://127.0.0.1:5001/api/v1'
    ) | Set-Content -Encoding ascii .env
}
.\.venv\Scripts\python.exe .\start_app.py --local
```

### Linux

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
if [ ! -e .env ]; then
    printf '%s\n' 'SQLALCHEMY_DATABASE_URI=sqlite:///brausteuerung-demo.sqlite3' \
        'BACKEND_API_URL=http://127.0.0.1:5001/api/v1' > .env
fi
.venv/bin/python start_app.py --local
```

Die Beispiele verwenden Python 3.12. Bei einer neueren Version den ersten Befehl entsprechend anpassen.

Die [Weboberfläche](http://127.0.0.1:5000/) zeigt zunächst eine leere Rezeptliste. Unter [Hardware](http://127.0.0.1:5000/hardware/) lässt sich die erste Anlage anlegen. Der [Backend-Status](http://127.0.0.1:5001/) liefert eine JSON-Antwort. **Strg+C** beendet beide Webdienste.

### Betrieb mit KI und Qdrant

Der Schalter `--local` startet die Webdienste ohne Docker und Indexer. Bereits konfigurierte KI-Anbieter bleiben erreichbar. Für den Gesamtstart Docker Compose bereitstellen und die [KI-Konfiguration](docs/ki-integration.md) einschließlich Embedding-Modell ergänzen. Anschließend die lokalen Dienste beenden und in der aktivierten virtuellen Umgebung starten:

```sh
python start_app.py
```

Dieser Befehl startet zusätzlich Qdrant und den Indexer. Qdrant läuft nach Strg+C weiter und lässt sich mit `docker compose stop qdrant` anhalten.

**Daten und Kosten:** Bereits die Indexierung kann Rezept- und Dokumentinhalte an einen externen Anbieter übertragen und Kosten verursachen. Für Vorführungen eignen sich eigene Beispieldaten. Zugangsdaten gehören ausschließlich in die lokale Konfiguration.

[Ausführliche Installation mit pip oder uv](docs/installation.md)

## Qualitätssicherung

Im Linux-Referenzlauf vom 16. Dezember 2026 bestanden **423 Tests und vier Untertests**. Die kombinierte Abdeckung von Anweisungen und Verzweigungen betrug **94,04 %**. Der vollständige Testlauf verlangt mindestens 90 %.

Die Tests verwenden temporäre Datenbanken und simulierte Anbieterantworten. Sie prüfen unter anderem die Erhaltung der Ausgangsversion bei der Rezeptanpassung, das Verhalten bei unterbrochenen KI-Antworten und die Konsistenz zwischen Bilddateien und Datenbank nach Speicherfehlern.

In der aktivierten virtuellen Umgebung:

```sh
python -m pip install --require-hashes -r requirements-dev.txt
python -m pytest -q
python compare_coverage.py
```

Der letzte Befehl vergleicht den lokalen Bericht mit den [Referenzwerten](docs/tests/coverage-reference.json). Der HTML-Bericht liegt nach dem Testlauf unter `reports/tests/htmlcov/index.html`.

[Testkonzept](docs/tests/README.md) · [Codequalität und Zuständigkeiten](docs/codequalitaet.md)

## Projekt und Entwicklung

Ich bin Christian Woldt und entwickle Brausteuerung im Rahmen der Weiterbildung *AI for Developers*. Aus meiner Braupraxis kommt eine zentrale Anforderung des Projekts. Wenn ich ein Rezept auf eine kleinere Anlage übertrage, muss ich vor dem Brauen wissen, wie viel Wasser ich einsetzen kann. Deshalb bilden Haupt- und Nachguss die Grundlage für die Umrechnung.

Ich lege die fachlichen Regeln und Prüfkriterien fest, bewerte technische Lösungswege und entscheide, welche Änderungen ich übernehme. Mit ChatGPT erarbeite ich Lösungsansätze und lasse Code, automatisierte Tests und Dokumentation erstellen und überarbeiten. Auch bei der Fehlersuche setze ich ChatGPT ein.

[Wie ich mit KI entwickle und Ergebnisse prüfe](docs/entwicklung.md#eigene-entwicklungsleistung-und-ki) · [Dokumentationsübersicht](docs/README.md) · [Demodurchlauf](docs/entwicklung.md#die-anpassung-reproduzierbar-prüfen) · [Änderungsprotokoll](CHANGELOG.md) · [Roadmap](docs/roadmap.md)
