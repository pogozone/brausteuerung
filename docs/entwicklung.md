# Entwicklung und Demodurchlauf

Die [Installation](installation.md) beschreibt den Einzelstart der Flask-Prozesse und den Gesamtstart mit Qdrant. Für die folgenden Prüfungen eine separate Demo-Datenbank verwenden.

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
