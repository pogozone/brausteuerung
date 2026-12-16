# Entwicklung und Demodurchlauf

Die [Installation](installation.md) beschreibt den Einzelstart der Flask-Prozesse und den Gesamtstart mit Qdrant. Für die folgenden Prüfungen eine separate Demo-Datenbank verwenden.

## Eigene Entwicklungsleistung und KI

Ich konzipiere die Anwendung aus Sicht des Brauers und entscheide, welche fachlichen Regeln die Software durchsetzen muss. Dabei bewerte ich auch technische Vorschläge von ChatGPT. Ein Ziel der Weiterbildung ist für mich herauszufinden, wie zuverlässig sich KI-generierte Lösungen anhand konkreter Anwendungsfälle prüfen lassen.

### Eine Entscheidung aus der Braupraxis

Die Ausschlagmenge hängt unter anderem von Verdampfung und Verlusten auf der jeweiligen Anlage ab. Für die Planung kenne ich dagegen die Wassermengen im Rezept und die Obergrenze der Zielanlage. Deshalb habe ich festgelegt, dass die Anpassung das Verhältnis von Haupt- und Nachguss erhält und die Wassergrenze einhält. Eine gespeicherte Anpassung soll außerdem als eigene Version mit dem Ausgangsrezept vergleichbar bleiben.

### Zusammenarbeit mit ChatGPT

Ich beschreibe den gewünschten Ablauf, gebe Beispieldaten vor und lege fest, woran ich eine korrekte Lösung erkenne. ChatGPT erstellt und überarbeitet auf dieser Grundlage unter anderem Anwendungscode, Unit- und Integrationstests sowie Dokumentation. Bei Fehlern nutze ich Testausgaben und Beobachtungen aus der Oberfläche, um mit ChatGPT die Ursache einzugrenzen und Korrekturen zu erarbeiten.

Für die fachliche Prüfung rechne ich das erwartete Ergebnis unabhängig vom Programm vor. Beim Wechsel von 80 auf 30 Liter muss die Vorschau aus 8 kg Malz genau 3 kg machen. Ebenso wichtig ist der Gegenfall. Eine Vorgabe von 31 Litern überschreitet die Anlagengrenze und muss abgewiesen werden. Der folgende Demodurchlauf prüft beide Fälle und den Erhalt der Ausgangsversion.

### KI in der Anwendung

Im [Rezeptchat](architektur.md#vom-chat-zum-rezept) kann ein Sprachmodell ausgewählte Rezepte als Kontext nutzen und aus dem Gespräch einen strukturierten Entwurf erzeugen. Die Anwendung prüft dessen Struktur. Ob Zutaten und Brauschritte fachlich zusammenpassen, beurteilt der Brauer im Editor. Die anschließende Mengenanpassung an die Anlage folgt festen [Berechnungsregeln](modulkommunikation.md).

## Die Anpassung reproduzierbar prüfen

1. In der Hardwareverwaltung eine Testanlage mit 30 l maximalem Brauwasser, 35 l Maischevolumen und 40 l Kochvolumen anlegen.
2. Eine Rezeptversion mit 50 l Hauptguss, 30 l Nachguss, 8 kg Pilsner Malz und einem vollständigen Maischeplan vorbereiten. Bei einem KI-Entwurf diese Angaben nach der Umwandlung im Editor kontrollieren.
3. In der Anpassung diese Version und die Testanlage auswählen. Die Vorschau ohne kleinere Wasservorgabe berechnen. Erwartet werden Faktor 0,375, 18,75 l Hauptguss, 11,25 l Nachguss und 3 kg Pilsner Malz.
4. Eine Vorgabe von 31 l muss an der 30-l-Grenze scheitern. Die [API](api/README.md) erlaubt dieselbe Prüfung unabhängig von der Oberfläche.
5. Die gültige Vorschau erneut berechnen, als Version speichern und beide Versionen vergleichen. Die Ausgangsversion soll ihre ursprünglichen Mengen behalten.

## Den Beitrag der KI zeigen

Mit vorhandenen, indexierten Rezepten dieselbe Anfrage einmal mit und einmal ohne Rezeptsuche stellen. Beispielsweise „Entwirf ein trockenes IPA mit Hüll Melon und nenne verwendete Vorlagen.“ Die ausgewählten Quellen und die übernommenen Mengen prüfen. Im Anschluss die Aufrufe in den Auswertungen vergleichen. Unterschiede im Antworttext allein belegen keinen Abruf aus dem Index.

## Änderungen absichern

Bei Änderungen an Mengen die [Berechnungsregeln](modulkommunikation.md) prüfen. Für neue Fehlerfälle zuerst einen Test mit konkreter Eingabe und erwartetem Ergebnis ergänzen. Anschließend den [Gesamtlauf](tests/README.md) ausführen. `pack_context.py` dient dem Quelltextexport. Die exportierten Dateien ersetzen keine Sicherung der Datenbank oder der lokalen Konfiguration.

## Paketversionen pflegen

Die Abhängigkeiten ausschließlich in der zentralen `pyproject.toml` bearbeiten. Die beiden gleichnamigen Unterdateien definieren keine eigenständigen Installationen. Laufzeitpakete stehen in `project.dependencies`, Testwerkzeuge in `dependency-groups.dev` und der optionale MySQL-Treiber in `project.optional-dependencies.mysql`.

Nach Änderungen im Projektstamm mit uv (erstellt mit 0.13.15) die Auflösung und alle drei pip-Exporte aktualisieren.

```sh
uv lock
uv export --locked --no-dev -o requirements.txt
uv export --locked -o requirements-dev.txt
uv export --locked --no-dev --extra mysql -o requirements-mysql.txt
uv lock --check
uv sync --locked
uv run --locked python -m pytest
```

Die Lockdatei und die generierten Exporte zusammen einchecken. Die SHA-256-Werte sichern den Paketinhalt ab. Für ein gezieltes Update zuerst `uv lock --upgrade-package PAKETNAME` ausführen und danach die Exporte und Prüfungen wiederholen. Die Python-Version und Systemprogramme wie Docker werden separat installiert.
