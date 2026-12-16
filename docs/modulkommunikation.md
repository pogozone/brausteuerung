# Modulkommunikation

## Rezept an eine Anlage anpassen

```mermaid
sequenceDiagram
    participant UI as Oberfläche
    participant API as Rezept-API
    participant S as Anpassungsservice
    participant DB as SQL
    UI->>API: Rezeptversion und Zielanlage
    API->>S: preview
    S->>DB: Version und Profil laden
    DB-->>S: Ausgangsdaten
    S->>S: Voraussetzungen prüfen und Mengen skalieren
    S-->>UI: Vorschau über die API
    UI->>API: Version speichern
    API->>S: create_version
    S->>DB: Neue Version mit Anlagenbezug
```

Unter `backend/app/modules/rezepte/application/` lädt `adaptation_service.py` die Daten und koordiniert das Speichern. `adaptation.py` enthält die Berechnung.

- Erforderlich sind ein positiver Hauptguss, ein Nachguss ab null und auswertbare Zutaten mit Mengen und Einheiten.
- Das Profil benötigt positive Werte für Brauwasser, Maische- und Kochvolumen. Ohne kleinere Vorgabe gilt die maximale Brauwassermenge. Eine Überschreitung führt zum Abbruch.
- Der Faktor ergibt sich aus gewähltem Brauwasser geteilt durch die Summe der ursprünglichen Güsse. Der Hauptguss wird auf drei Nachkommastellen gerundet. Der Nachguss ergibt sich aus der Differenz. Mengen werden auf vier Nachkommastellen skaliert.
- Erreicht der Hauptguss allein die Maischegrenze, bricht die Berechnung ab. Bei geringeren Mengen bleibt die Verdrängung durch die Schüttung offen. Auch das tatsächliche Kochvolumen erfordert eine Kontrolle vor Ort.

## Vom gespeicherten Rezept zum Suchtreffer

Indexaufträge verbinden die SQL-Daten mit dem Indexer. Dieser liest die Inhalte, fordert Embeddings an und aktualisiert Qdrant. Eine neu gespeicherte Version kann deshalb in der Liste erscheinen, bevor die Suche sie findet. Bei fehlenden Treffern zuerst den Indexstand und dann die verwendete Collection prüfen.

## Vom KI-Aufruf zur Auswertung

`core/ai_config.py` bestimmt das Ziel, `core/ai_http.py` übernimmt den Transport. Die Dateien liegen unter `backend/app/`. Die Auswertungen verarbeiten Nutzungsdaten. Traces zeigen einzelne Verarbeitungsschritte. Ein erfolgreicher HTTP-Aufruf allein belegt weder vollständige Kostenangaben noch ein fachlich gültiges Rezept.
