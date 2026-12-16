# Codequalität und Zuständigkeiten

Stand 16. Dezember 2026. Die Pfade in der Tabelle beginnen unter `backend/app/modules/`.

| Bei einer Änderung an … | Einstieg |
| --- | --- |
| HTTP-Status, JSON-Antwort und Dateidownload | `hardware/api/routes.py` |
| Pflichtfeldern, Adressen und technischen Grenzen | `hardware/application/validation.py` |
| Dateiformaten, Größenlimits und Dateisystem | `hardware/application/media.py` |
| Speichern, Bildwechsel und Indexaufträgen | `hardware/application/persistence.py` |
| Suchtext für Anlagen, Komponenten und PDFs | `hardware/application/search_documents.py` |
| Suchtext für eine Rezeptversion | `rezepte/application/recipe_document.py` |
| Embedding-Anfragen und Qdrant-HTTP-Aufrufen | `rezepte/application/vector_client.py` |
| Indexstapeln, Revisionsprüfung und Trefferfilterung | `rezepte/application/rag.py` |
| Grenzwerten, Einheiten und Speicherung der Regeln | `auswertungen/thresholds.py` |
| Zeitfenstern, Messung und Zustellung der Warnungen | `auswertungen/monitoring.py` |

## Bildwechsel und Fehlerfälle

Das Speichern eines neuen Bilds umfasst Dateisystem und SQL-Datenbank. Beide können unabhängig voneinander Fehler melden.

1. Das Medienmodul prüft und normalisiert das Bild einmal. Es schreibt eine neue Datei mit eigenem Namen. Bei einem Schreibfehler versucht es, die unvollständige Datei zu entfernen.
2. Die Anwendung verknüpft die neue Datei mit der Komponente und bestätigt die SQL-Transaktion. Bei einem Fehler entfernt sie die neue Datei und die API setzt die Transaktion zurück.
3. Erst nach erfolgreichem Commit wird das alte Bild entfernt. Ist die alte Datei etwa unter Windows gesperrt, protokolliert die Anwendung eine Warnung. Der neue Verweis bleibt gültig.

Bei einem Prozessabbruch oder einer gesperrten Datei können ungenutzte Bilder zurückbleiben. Vor einer manuellen Bereinigung die gespeicherten Dateinamen mit der Datenbank abgleichen.

## Suchindex

Die Hardwareverwaltung merkt Änderungen in derselben SQL-Transaktion für den Indexer vor. Der Indexer übergibt ID und Revision ausdrücklich an die Verarbeitung des jeweiligen Auftrags. Er markiert einen Auftrag nur dann als verarbeitet, wenn die Revision noch übereinstimmt. Bei einer zwischenzeitlichen Änderung bleibt die neue Revision offen.

Die Hardwareverwaltung kann ohne Aufruf der Rezeptsuche speichern. Die Suche liest weiterhin die gemeinsamen SQLAlchemy-Modelle der Anlagen. Die vorhandenen Importpfade für die aufrufenden Module bleiben verfügbar.

## Fachliche Grenzen

Die aktive Rezeptanpassung verwendet `rezepte/application/adaptation.py`. Die Prüfung des maximalen Kochvolumens verlangt einen positiven Profilwert. Das tatsächliche Kochvolumen bleibt ohne zuverlässige Verlustdaten offen.

Für `rezepte/application/hardware_recommendation.py` fand sich im untersuchten Python-Code kein externer Aufrufer. Das Modul arbeitet mit zusätzlichen Volumenannahmen. Die aktive Werkzeugregistrierung verwendet `rezepte/application/tools/brewing_water.py`. Beide Berechnungen bleiben getrennt. Vor einem Entfernen der älteren Empfehlung müssen auch externe Skripte berücksichtigt werden.

## Prüfung vor Änderungen

Im Projektstamm mit aktivierter Entwicklungsumgebung ausführen.

```sh
python -m pytest -q tests/integration/test_storage_and_index.py --no-cov
python -m pytest -q
```

Der erste Lauf prüft gesperrte Vorgängerdateien, Commit-Fehler, abgebrochene Schreibvorgänge und getrennte Indexaufträge. Die Qualitätsgrenze gilt für den zweiten Lauf. Weitere Einzelheiten stehen im [Testkonzept](tests/README.md).

Die statische Prüfung lässt sich mit uv unabhängig von der Laufzeitumgebung ausführen.

```sh
uvx ruff@0.17.7 check . --select E9,F,B006,B007,B008,B012,B014,B018,B023,B904
```

Die Auswahl umfasst unter anderem undefinierte Namen, ungenutzte Imports, veränderliche Standardargumente, Schleifenvariablen in verschachtelten Funktionen und fehlende Fehlerverkettung. Die Imports zur Registrierung der Flask-Routen sind bewusst explizit ausgewiesen.
