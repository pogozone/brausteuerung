# Datenmodell

Die folgende Übersicht zeigt die fachlichen Beziehungen der Rezeptdaten. Sie lässt technische Schlüssel und weitere Felder aus.

```mermaid
erDiagram
    Recipe ||--o{ RecipeVersion : besitzt
    RecipeVersion ||--o| RecipeDraft : enthaelt
    RecipeVersion ||--o{ RecipeStep : umfasst
    RecipeVersion ||--o{ RecipeIngredient : verwendet
    RecipeStep ||--o{ IngredientAddition : erhaelt
    RecipeIngredient ||--o{ IngredientAddition : verteilt
```

Eine Zutat beschreibt die Gesamtmenge einer Rezeptversion. Eine Zugabe ordnet einen Anteil einem Schritt zu. So kann dieselbe Hopfensorte beim Kochen und im Whirlpool vorkommen. Beim Skalieren müssen Gesamtmenge und einzelne Zugaben gemeinsam angepasst werden.

`RecipeDraft` hält den Entwurf zur Version. Die Projektion überführt ihn in auswertbare Datensätze. Bei einem Projektionsfehler kann die Anlagenanpassung blockiert sein, obwohl der Entwurf im Editor sichtbar ist.

## Anlagen und Versionen

`BrewingSystem` steht für die Anlage. `EquipmentProfile` hält technische Grenzwerte. Komponenten, Bilder und Dokumente haben eigene Modelle. `max_brewing_water_l` darf bei der Erfassung leer bleiben. Die Anpassung benötigt dieses Feld sowie `max_mash_l` und `max_kettle_l`.

`RecipeOptimization` dokumentiert den Anlagenbezug einer optimierten Version. Die Vorschau bildet aus Ausgangsrezept und Profil einen Fingerabdruck. Der Speichervorgang kann dadurch geänderte Ausgangsdaten erkennen.

## Quellcode

- [Rezeptmodelle](../backend/app/modules/rezepte/infrastructure/persistence/models.py)
- [Anlagenbezug](../backend/app/modules/rezepte/infrastructure/persistence/adaptation_model.py)
- [Hardwaremodelle](../backend/app/modules/hardware/infrastructure/persistence/models.py)

`RecipeIndexJob` und `HardwareIndexJob` koordinieren die Aktualisierung der Suchindizes. Die SQL-Daten bleiben die Grundlage für die fachliche Bearbeitung.
