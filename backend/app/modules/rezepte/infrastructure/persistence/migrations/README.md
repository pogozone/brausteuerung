# migrations

## Rezeptentwürfe

Beim Backend-Start wird die Tabelle `recipe_drafts` in bestehenden lokalen
SQLite-Dateien automatisch ergänzt. `python -m backend.create_tables` führt
die Migration auch ausdrücklich in der konfigurierten Datenbank aus. Der
Befehl lässt sich wiederholt aufrufen.

Die Tabelle speichert den JSON-Entwurf pro Rezeptversion. Bestehende Versionen
werden aus ihren bisherigen Tabellen gelesen und erhalten erst bei einer
Speicherung einen JSON-Entwurf. Die bisherigen Spalten und Fremdschlüssel
bleiben verfügbar.

Versionierte Änderungen der moduleigenen Datenbankstruktur.
