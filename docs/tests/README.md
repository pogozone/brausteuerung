# Testkonzept und geprüfter Stand

## Ablage

Neue Tests liegen bei ihrem Modul unter `tests/unit/` oder `tests/integration/`.
Dateinamen beginnen mit `test_`. Gemeinsame Fixtures stehen in der Wurzeldatei
`conftest.py`; modulübergreifende Abläufe und Initialisierungsscripte unter
`tests/integration/`. Die bisherigen 22 Verbrauchstests unter
`tests/test_auswertungen.py` bleiben erhalten und werden mit ausgeführt.

`pytest.ini` legt Testsuche, Importmodus, Marker und Coverage fest.
Gleichnamige Testdateien verschiedener Module kollidieren dank Importlib-Modus nicht.
Eine Mindestabdeckung von 90 % (kombinierte Zeilen-/Zweigmetrik) gilt für Gesamtläufe.

## Umfang

- Backend: Rezepte, Zutaten, Schritte, Zugaben, Versionen, Rollen, Archive,
  Tool-Dispatcher, technische Validierung, KI-Streaming und Umwandlung.
- Hardware: Anlagen/Komponenten, Uploads, Dateien, PDF-Seiten, Bildzuschnitte,
  Bildanbieteradapter, Quellenprüfung und Recherche.
- Auswertungen: Zahlen/Kosten, Streaming-/JSON-Verbrauch, Gruppierungen, Filter,
  unbekannte Werte, Nachladen und Datenbankisolation.
- Frontend: Formulardatenumwandlung, echte Templates, Seiten, JSON-/Dateiproxys,
  Chat-Streaming, Backendfehler und Zusammenspiel mit den echten Backend-Routen.
- App-Factories, vorhandene Platzhalterseiten, sichere Tabellenscripte sowie das
  destruktive init_db ausschließlich in einer eigens erzeugten Testdatenbank.

Unit-Tests ersetzen HTTP-/DNS-Abhängigkeiten. Integrationstests verwenden echte
Flask-Routen, SQLAlchemy-Modelle, Dateiverarbeitung und temporäre SQLite-Dateien.
Für Frontend↔Backend-Tests wird nur der HTTP-Transport durch den Flask-Testclient
ersetzt; Backend-Verarbeitung und Datenbank bleiben real.

Standardmäßig sind sämtliche Netzwerk-Sockets durch pytest-socket gesperrt.
Tests erzeugen keine kostenpflichtigen KI-Anfragen und verwenden keine echten Keys.
Die Backend-Fixture setzt SQLALCHEMY_DATABASE_URI und Uploadverzeichnis auf
pytest-Temp-Verzeichnisse. SQLite-Fremdschlüssel sind ausdrücklich eingeschaltet.
Die eigenen Initialisierungstests ersetzen zudem die App-Factory und das Laden
der .env, bevor ein Script ausgeführt wird.

## Messung

Geprüft mit Python 3.12 unter Linux.

| Kennzahl | Ergebnis |
|---|---:|
| Bestandene Tests | 330 |
| Erwartete Fehlertests | 7 |
| Unterschiedliche bekannte Probleme | 6 |
| Erfasste Python-Funktionen und Methoden | 157 |
| Davon im Lauf ausgeführt | 157 |
| Ausgeführte Statements | 2340 / 2491 |
| Zeilenabdeckung | 93,94 % |
| Zweigabdeckung | 87,47 % |
| Kombinierte Coverage-Metrik | 92,49 % |

„Ausgeführt“ ist keine Behauptung, alle denkbaren Eingaben jeder Methode seien
geprüft. `methodenabdeckung.csv` nennt pro Funktion verbleibende nicht ausgeführte
Zeilen. Insbesondere seltene DB-Fehler, Konkurrenzsituationen und alle Kombinationen
der Anbieterantworten sind nicht vollständig abgedeckt.

Nicht enthalten: echte Browser-/JavaScript-DOM-Tests, MySQL-Lauf, reale
KI-Anbieteraufrufe und optische Beurteilung generierter Komponentenbilder.
Templates werden serverseitig gerendert; das ersetzt keinen Browsertest.

## Reproduzierte Probleme im vorhandenen Code

| ID | Fehler | Test |
|---|---|---|
| BUG-R01 | POST /add ignoriert übergebene Brauschritte und weitere Versionsfelder. | test_add_must_preserve_complete_recipe |
| BUG-R02 | delete_recipe nimmt recipe_id nicht entgegen; sein Körper archiviert ebenfalls nichts. | test_archive_endpoint_must_mark_recipe und test_archive_handler_changes_state |
| BUG-R03 | Ohne aktive Datenbankrolle sucht active() die Standardrolle am alten Modulpfad statt unter shared. | test_default_role_without_database_role |
| BUG-R04 | Versionsanlage mit Zutatenzugaben flusht Schritte vor ihrer Versionszuordnung; NOT NULL recipe_steps.recipe_version_id. | test_new_version_preserves_steps_and_additions |
| BUG-F01 | Die Archivierungsseite rendert das fehlende Template rezepte/archive.html. | test_archive_page_exists |
| BUG-H01 | Die Hardware-Recherche verwendet im geprüften Ausgangsstand requests.post statt post_ai und erfasst keinen Verbrauch. | AnalyticsTests.test_hardware_usage |

Diese Tests sind `xfail(strict=True)` markiert, weder gelöscht noch abgeschwächt.
Nach einer Behebung muss die betreffende Markierung entfernt werden. Mit
`--runxfail` kann jeder Fehler ungefiltert reproduziert werden. Die neuen Tests
ändern keine Geschäftslogik und spielen insbesondere keine ältere Hardwaredatei ein.

## Ausgangsdateien

Basis: `brausteuerung-kontext-20261130-185236(1).zip`, darüber das verfügbare
`brausteuerung-hardware-bilder-fuer-deinen-stand.zip`. Das ist der aktuell verfügbare
Quelltextstand; spätere lokale Änderungen können andere Ergebnisse liefern.

## Neue Funktionen testen

Eine passende `test_*.py` im jeweiligen Modul ergänzen. Unit-/Integration-Marker
werden aus dem Verzeichnis vergeben. Für Datenbanktests die Fixture `app` oder
`client` anfordern; für vollständige Rezepte `saved_recipe` und `recipe_data`.
Für Frontendtests `front` und `http_backend` verwenden. Unbeabsichtigte externe
Aufrufe scheitern, statt unbemerkt Kosten zu verursachen.
