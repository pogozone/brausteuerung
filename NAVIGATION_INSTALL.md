# Zentrale Frontend-Navigation

Alle Dateien aus diesem ZIP unter Beibehaltung der Verzeichnisstruktur in das Projekt übernehmen und das Frontend neu starten. `PyYAML` steht bereits in `requirements.txt`.

Jedes Frontendmodul hat `navigation.yaml` mit `main` (Hauptnavigation), optionalen `sections` (Modulnavigation und deren `features`) sowie `routes` (Zuordnung von Seiten zu aktivem Abschnitt, Feature und Titel). `visible: false` blendet noch nicht entwickelte Module in der Hauptnavigation aus, ihre Seiten bleiben direkt erreichbar.

Die Basistemplate-Datei rendert Header/Hauptnavigation, Modulnavigation, Modultitel, Featurenavigation, Feature-Titel und erst dann den Seiteninhalt. Der Loader validiert Menü-Endpunkte beim App-Start und bricht bei falsch benannten Routen mit einer konkreten Fehlermeldung ab.

Die früheren Dateien `frontend/app/templates/components/navigation.html`, `frontend/app/modules/rezepte/templates/rezepte/components/nav_admin.html`, `nav_lists.html` und `frontend/app/modules/auswertungen/templates/auswertungen/components/nav_statistics.html` werden nicht mehr verwendet. Sie dürfen nach Übernahme gelöscht werden; ihre bloße Existenz erzeugt keine Menüs.

## Fehlerseiten

Auch wenn eine UI-Seite wegen einer nicht erreichbaren Backend-API JSON oder bloßen Text mit HTTP 4xx/5xx zurückgibt, setzt das Frontend den Status und die Fehlermeldung in den normalen Seitenrahmen. API-Proxy-Endpunkte bleiben JSON. Geprüft mit `PYTHONPATH=. python -m unittest discover -s tests -p test_frontend_navigation.py` im Projektverzeichnis.
