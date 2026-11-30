# Tests starten

Dieses Update ergänzt modulbezogene Python-Unit- und Integrationstests.
Es enthält ausschließlich neue/geänderte Dateien, keine Datenbanken oder Zugangsdaten.
Die Geschäftslogik wird nicht verändert. `backend/__init__.py` und
`frontend/__init__.py` kennzeichnen die Pakete eindeutig für pytest und verhindern
doppelte SQLAlchemy-Modellimporte bei der Testsuche.

## Installation

ZIP im Projektverzeichnis entpacken, dann dort:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

Es müssen keine Flask-Server laufen. Keine Datenbankmigration erforderlich.
Das Projekt wird nicht mit `pip install .` installiert; die bestehende pyproject.toml
wird nicht geändert.

## Einzelne Testarten

```powershell
python -m pytest -m unit --no-cov
python -m pytest -m integration --no-cov
python -m pytest backend/app/modules/rezepte/tests --no-cov
python -m pytest frontend/app/modules/hardware/tests --no-cov
```

`--no-cov` bei Teilmengen verhindert, dass die globale 90-Prozent-Schwelle
auf absichtlich nur teilweise ausgeführten Code angewendet wird.

## Ergebnis lesen

- PASSED: geprüftes Verhalten erfüllt die Erwartung.
- FAILED: unerwartete Abweichung.
- XFAIL: reproduzierter, ausdrücklich dokumentierter Fehler im Ausgangsstand.
- XPASS(strict): Ein als defekt markiertes Verhalten funktioniert inzwischen.
  pytest schlägt dann fehl, damit die Markierung geprüft und entfernt wird.

Der dokumentierte Lauf: 330 bestanden, 7 XFAIL für 6 bekannte Probleme.
Das ist ausdrücklich kein vollständig fehlerfreier Anwendungsstand.

Berichte nach einem vollständigen Lauf:

- `reports/tests/htmlcov/index.html`: klickbare Codeabdeckung.
- `reports/tests/coverage.json`: maschinenlesbare Messdaten.
- `reports/tests/junit.xml`: Testresultate, auch für CI.
- `docs/tests/methodenabdeckung.csv`: mitgelieferte Methodenübersicht des geprüften Stands.

Um die bekannten Fehler als echte Fehlschläge erneut auszulösen:

```powershell
python -m pytest -m known_bug --runxfail --no-cov
```

Ausführliche Einordnung und Fehlerliste: `docs/tests/README.md`.
