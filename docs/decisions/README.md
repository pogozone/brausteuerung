# Architekturentscheidungen

Diese Übersicht erläutert den aktuellen Entwurf anhand seiner Auswirkungen auf Betrieb und Weiterentwicklung.

## 1. Getrennte Weboberfläche und API

Flask rendert die Seiten mit Jinja. Die fachlichen Anfragen laufen über eine eigene HTTP-API. Dadurch lässt sich etwa die Berechnung einer Vorschau ohne Browser prüfen. Im Gegenzug müssen beide Prozesse erreichbar sein und Fehler über die HTTP-Grenze verständlich weitergeben.

## 2. Strukturierte Übernahme aus dem Chat

Ein Chat kann mehrere verworfene Rezeptvarianten enthalten. Die Zusammenfassung verdichtet den zuletzt gewählten Stand. Die Umwandlung erzeugt daraus einen prüfbaren Entwurf. Das zusätzliche Modellgespräch kostet Zeit und Tokens. Der Editor ermöglicht die Kontrolle vor dem Speichern.

## 3. Berechnung anhand des Brauwassers

Haupt- und Nachguss sind vor dem Brautag bekannt. Die tatsächliche Ausschlagmenge hängt zusätzlich von Verlusten ab. Die Berechnung verwendet deshalb die Wassersumme und erhält das Verhältnis beider Güsse. Der [Beispielfall](../../README.md) zeigt, wann dabei eine manuelle Prüfung nötig wird.

## 4. Getrennte Suchindizes

Rezeptversionen liefern Vergleichsrezepte, Hardwaredokumente liefern Angaben zu einer Anlage. Zwei Collections erlauben die getrennte Auswahl und Auswertung der Quellen. Dafür benötigt der lokale Gesamtbetrieb einen Indexer und eine Vektordatenbank. Bei kleinen Beständen lässt sich der Nutzen anhand derselben Frage mit und ohne Treffer vergleichen.
