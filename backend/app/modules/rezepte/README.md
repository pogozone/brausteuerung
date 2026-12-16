# Rezepte · Backend

**Entwicklungsstand** · 🟢 Implementiert

- **Bereits vorhanden** – Rezepte versionieren, archivieren und an Anlagen anpassen.
- **Nächster Schritt** – Archivierte Rezepte über die Oberfläche wiederherstellen.

[Funktionsübersicht](../../../../README.md#funktionsumfang) · [Roadmap](../../../../docs/roadmap.md)

Die API verbindet Rezeptverwaltung, Chat und Versionsverwaltung mit der Anwendungslogik. In `application/` liegen unter anderem die Konvertierung, die Suche und die Anlagenanpassung. Die SQLAlchemy-Modelle und Migrationen liegen in `infrastructure/persistence/`.
