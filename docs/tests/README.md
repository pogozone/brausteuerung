# Tests und Qualitätssicherung

Im Projektstamm die [virtuelle Umgebung](../installation.md) aktivieren. Der normale Testlauf benötigt keine laufenden Flask-Server.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest
```

`pytest.ini` umfasst `backend/app/modules`, `frontend/app/modules` und `tests`. Die zentralen Fixtures in `conftest.py` stellen unter anderem eine isolierte Anwendung, Testdaten und einen HTTP-Ersatz bereit. `pytest-socket` sperrt externe Netzwerkzugriffe im Standardlauf.

## Gezielte Diagnose

```sh
python -m pytest -m unit --no-cov
python -m pytest -m integration --no-cov
python -m pytest -m known_bug --runxfail --no-cov
```

`--no-cov` vermeidet bei Teilläufen die Bewertung des gesamten Projekts. Der letzte Befehl macht erwartete Fehler sichtbar und kann daher mit einem Fehlerstatus enden.

| Kennung | Erwartetes Verhalten | Testdatei |
| --- | --- | --- |
| BUG-R02 | Die Archivierungsroute nimmt die Rezept-ID entgegen und archiviert den Datensatz. | `backend/app/modules/rezepte/tests/integration/test_api.py` |
| BUG-F01 | Die Archivseite rendert das erwartete Template. | `frontend/app/modules/rezepte/tests/integration/test_pages.py` |

Die Fälle sind als `xfail(strict=True)` markiert. Besteht ein solcher Test unerwartet, schlägt der Lauf fehl. Nach bestätigter Korrektur die Markierungen entfernen und den Test als Regressionstest behalten.

## Berichte

Der Gesamtlauf verlangt 90 % kombinierte Zeilen- und Zweigabdeckung für Backend und Frontend. Der konfigurierte Grenzwert ist kein gemessenes Ergebnis. Maßgeblich sind die Berichte eines aktuellen Laufs.

- `reports/tests/htmlcov/index.html` zeigt die Abdeckung je Datei.
- `reports/tests/coverage.json` enthält maschinenlesbare Messwerte.
- `reports/tests/junit.xml` enthält die Testergebnisse.

Neue Tests im jeweiligen Modul unter `tests/unit/` oder `tests/integration/` ablegen. Die Fixtures `recipe_data` und `saved_recipe` liefern Rezeptdaten, `front` und `http_backend` unterstützen Frontendtests. Das eigenständige Experiment `test_brauknecht.py` im Projektstamm liegt außerhalb der konfigurierten Testpfade.
