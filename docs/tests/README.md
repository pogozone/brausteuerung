# Tests und Qualitätssicherung

Im Projektstamm die [virtuelle Umgebung](../installation.md) aktivieren. Der Reglertest startet die mit den Testpaketen installierte Node.js-Laufzeit direkt. Eine globale Installation ist überflüssig. Der vollständige Lauf wurde mit Python 3.12 und Node.js 24 geprüft. Flask-Server, Docker und echte Provider-Schlüssel sind für die Tests entbehrlich.

```sh
python -m pip install --require-hashes -r requirements-dev.txt
python -m pytest
```

`pytest.ini` umfasst `backend/app/modules`, `frontend/app/modules` und `tests`. Die zentralen Fixtures in `conftest.py` stellen unter anderem eine isolierte Anwendung, Testdaten und einen HTTP-Ersatz bereit. `pytest-socket` sperrt externe Netzwerkzugriffe im Standardlauf.

## Gezielte Diagnose

```sh
python -m pytest -m unit --no-cov
python -m pytest -m integration --no-cov
python -m pytest -k archive --no-cov
```

`--no-cov` vermeidet bei Teilläufen die Bewertung des gesamten Projekts. Der letzte Befehl wählt die Tests zur Rezept- und Chatarchivierung aus.

## Regressionstests

Die früher als BUG-R02 und BUG-F01 markierten Fälle laufen als reguläre Tests. Die Archivierung blendet das Rezept in der aktiven Liste aus und behält die gespeicherten Versionen. Die Rezeptsuche filtert archivierte Versionen bereits vor der nächsten Indexaktualisierung.

- `tests/integration/test_archive_workflows.py` prüft Wiederholungen, Rollback, Suchindex und Chatprotokolle.
- `tests/integration/test_module_workflows.py` prüft unter anderem Glossar, Anlagenadressen, Systemnachrichten, Konfiguration, Datenübertragung und Indexaufbau.
- Für die Rezept- und Hardwaretests gelten getrennte Zuständigkeiten. Der Rezeptchat lehnt das Anlagenwerkzeug ab. Das Werkzeug selbst wird mit Anlagendaten direkt getestet.

## Automatisierung

`.github/workflows/pytest.yml` installiert die festgeschriebenen Pakete bei Push und Pull Request, prüft die Umgebung und führt die vollständige Suite unter Linux aus. GitHub Actions hält die Testberichte sieben Tage vor. Die lokalen Befehle funktionieren unabhängig von GitHub.

## Berichte

Der Gesamtlauf verlangt 90 % kombinierte Zeilen- und Zweigabdeckung für Backend und Frontend. Der konfigurierte Grenzwert ist kein gemessenes Ergebnis. Maßgeblich sind die Berichte eines aktuellen Laufs.

- `reports/tests/htmlcov/index.html` zeigt die Abdeckung je Datei.
- `reports/tests/coverage.json` enthält maschinenlesbare Messwerte.
- `reports/tests/junit.xml` enthält die Testergebnisse.

Neue Tests im jeweiligen Modul unter `tests/unit/` oder `tests/integration/` ablegen. Die Fixtures `recipe_data` und `saved_recipe` liefern Rezeptdaten, `front` und `http_backend` unterstützen Frontendtests. Das eigenständige Experiment `test_brauknecht.py` im Projektstamm liegt außerhalb der konfigurierten Testpfade.

## Abweichungen zwischen Rechnern

Nach einem vollständigen Lauf im Projektstamm zeigt `python compare_coverage.py` pro Datei die Summe der abgedeckten und möglichen Anweisungen und Verzweigungen. Die Referenz in `docs/tests/coverage-reference.json` stammt aus einem Linux-Lauf. Abweichende Quellstände, zusätzliche Dateien und unterschiedliche Ausführungspfade können das Ergebnis verändern. Die Ausgabe ist eine Diagnose und ändert weder Messdaten noch den Grenzwert.

Unter Windows lässt sich der Vergleich auch ohne Aktivierung der virtuellen Umgebung ausführen.

```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe compare_coverage.py
```
