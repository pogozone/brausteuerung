# Designs und Systemrollen

## Einrichtung

Das Paket baut auf dem zentralen Design-System auf. Vor dem Update die Datenbank sichern. Die Dateien vom Projektstamm aus übernehmen und zuerst Backend, dann Frontend neu starten. Beim Backendstart ergänzt die Anwendung bei Bedarf die optionale Spalte `recipe_system_roles.theme` (VARCHAR mit 24 Zeichen). Für die Änderung braucht das Datenbankkonto die Berechtigung ALTER. Ein Neuaufbau der Datenbank ist überflüssig.

## Auswahl

1. Oben rechts im Kopfbereich das persönliche Standarddesign wählen. Die Einstellung gilt für diesen Browser. Zu Beginn ist Bernstein eingestellt.
2. Unter **Rezepte → Admin → Role System** eine Rolle anlegen oder bearbeiten. Die Farbfelder zeigen eine Vorschau für die aktuelle Seite. „Vorschau beenden“ stellt die vorherige Ansicht wieder her. Die Auswahl im Formular bleibt zum Speichern bestehen.
3. **Speichern** übernimmt die Zuordnung für die Rolle in der Datenbank. **Aktivieren** legt die aktive Rolle für Chats ohne eigene Auswahl fest.
4. In der Rezeptentwicklung „Systemrolle verwenden“ einschalten und die Rolle auswählen. Die Oberfläche wechselt sofort. Der Rollenwechsel gilt ab der nächsten Anfrage. Der bisherige Gesprächsverlauf bleibt erhalten.

Eine explizite Chat-Auswahl hat Vorrang vor der aktiven Rolle. Fehlt die gewählte Rolle, gilt die aktive Rolle. Bei ausgeschalteten Systemrollen oder einer Rolle ohne Zuordnung greift das persönliche Standarddesign. Wer die feste Zuordnung entfernen möchte, wählt im Rollenformular „Standarddesign“ und speichert. Die Auswahl „Bernstein“ legt dagegen Bernstein fest.

| Design | Beispiel |
| --- | --- |
| Bernstein | Helles, Export |
| Hopfengrün | West Coast IPA |
| Kupfer | Wiener Lager |
| Dunkelbier | Münchner Dunkel, Schwarzbier |
| Stout Dark Mode | Irish Dry Stout, Porter |

## Beispielrolle zum Kopieren

**Name** · Irish Dry Stout & Porter

**Design** · Stout Dark Mode

**System Content**

> Du bist mein Braupartner für Irish Dry Stout, Porter und kräftige Stouts. Kläre zuerst, ob ich ein trockenes, schlankes Bier in Richtung Guinness Draught oder einen volleren, schokoladigen Porter möchte. Frage nach Hauptguss, Nachguss und den verfügbaren Malzen, sofern ich diese Angaben noch nicht gemacht habe. Erkläre kurz, wie Röstgerste, Schokoladenmalz und Basismalz den Geschmack beeinflussen. Berücksichtige die Balance zwischen Röstbittere, Hopfenbittere und Restextrakt. Kennzeichne Schätzwerte und nenne deine Annahmen. Erstelle ein eigenständiges Rezept und stelle es als Annäherung an das gewünschte Geschmacksprofil dar.

Die Anwendung legt diese Beispielrolle nicht automatisch an.

## Technik

Alle fünf Paletten stehen in `frontend/app/static/css/theme.css`. Die Namen und zulässigen Schlüssel liegen in `shared/themes.json`. Die Datenbank speichert nur den Schlüssel oder NULL. Die Designauswahl verändert weder die Systemnachricht noch die Modellparameter. Außerhalb des Chats liefert die Designabfrage ausschließlich Rollen-ID, Aktivstatus und Design. Der Browser verwendet die letzte bekannte Auswahl, bis die aktuelle Zuordnung vorliegt.
