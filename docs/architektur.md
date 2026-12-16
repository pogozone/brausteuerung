# Architektur

Die Weboberfläche und die fachliche API laufen in getrennten Python-Prozessen. Ein dritter Prozess aktualisiert die Suchindizes. Die Fachmodule im Backend teilen sich die SQLAlchemy-Instanz aus `backend/database.py`.

```mermaid
flowchart TD
    Browser -->|HTML und Formulare| UI["Flask-Frontend · 5000"]
    UI -->|HTTP| API["Flask-Backend · 5001"]
    API --> SQL[("SQL-Datenbank")]
    API -->|Ähnlichkeitssuche| Q[("Qdrant · 6333")]
    API -->|Chat und Werkzeuge| AI["KI-Dienste"]
    Worker["RAG-Indexer"] -->|Indexaufträge| SQL
    Worker -->|Embeddings anfordern| AI
    Worker -->|Vektoren schreiben| Q
```

## Verantwortlichkeiten

| Einstieg | Aufgabe |
| --- | --- |
| `frontend/app/__init__.py` | Registriert Blueprints, Formatierungsfilter und die Monitoring-Sitzung. |
| `backend/app/__init__.py` | Initialisiert Datenbank und API-Blueprints für Rezepte, Hardware, Glossar und Auswertungen. |
| `backend/app/modules/rezepte/application/` | Koordiniert Chat, Konvertierung, Suche und Anpassung. |
| `backend/app/modules/hardware/` | Verwaltet Anlagen, Profile, Komponenten, Bilder und Dokumente. |
| `backend/app/core/` | Bündelt Providerkonfiguration, HTTP-Aufrufe, Logging und Tracing. |
| `start_rag.py` | Startet Qdrant und die laufende Indexierung. |

Eine wichtige Kopplung liegt in der Rezeptsuche. Sie liest Hardwaremodelle direkt aus der gemeinsamen Persistenz. Änderungen am Anlagenprofil können daher auch die Suche betreffen. Die [Modulkommunikation](modulkommunikation.md) beschreibt die Übergänge im Detail.

Die [Übersicht der Zuständigkeiten](codequalitaet.md) ordnet Dateispeicherung, Indexierung und Monitoring den jeweiligen Modulen zu.
