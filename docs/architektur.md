# Architektur der Brausteuerung

[Systemübersicht](#systemübersicht) · [KI-Aufrufe](#vom-chat-zum-rezept) · [Rezeptanpassung](#anpassung-an-die-brauanlage) · [Einstieg in den Code](#verantwortlichkeiten)

## Systemübersicht

[![Browser und Flask-Prozesse greifen über das Backend auf Datenhaltung und KI-Dienste zu. Der Indexer läuft separat.](diagrams/system-architecture.svg)](diagrams/system-architecture.svg)

[SVG öffnen](diagrams/system-architecture.svg) · [Mermaid-Quelle](diagrams/system-architecture.mmd)

Die Pfeile zeigen, welche Komponente einen Vorgang anstößt. Die Antwort läuft über dieselbe Verbindung zurück. Die Weboberfläche und die API sind getrennte Flask-Prozesse. Der Indexer nutzt die Backend-Module in einem eigenen Prozess.

| Betriebsart | Beteiligte Komponenten |
| --- | --- |
| Lokaler Start mit `python start_app.py --local` | Frontend, Backend, konfigurierte SQL-Datenbank und lokale Dateiablage. Bereits konfigurierte KI-Anbieter bleiben erreichbar. |
| Gesamtstart mit `python start_app.py` | Zusätzlich Qdrant über Docker Compose und der Indexer. Die Indexierung benötigt einen konfigurierten Embedding-Anbieter. |
| Optionaler Trace-Export | Langfuse kann Ablaufdaten empfangen. Die lokale Erfassung von Aufrufen und Verbrauch ist davon unabhängig. |

**Warum ein eigener Indexer?** Eine neue Rezeptversion soll direkt nach dem Speichern in der Liste erscheinen. Die Anwendung schreibt die Version und den Indexauftrag in derselben SQL-Transaktion. Der Indexer erzeugt anschließend das Embedding und aktualisiert Qdrant. Bis dieser Schritt abgeschlossen ist, kann die Version in der semantischen Suche noch fehlen.

Für Hardware liest der Indexer zusätzlich auswertbaren PDF-Text aus der Dateiablage. Die Datenbank enthält die Metadaten und Zuordnung der Dokumente. Bei einer Sicherung gehören daher Datenbank und Dateiablage zusammen.

## Vom Chat zum Rezept

[![Ein Chat kann freigegebene Rezeptwerkzeuge nutzen. Zwei weitere Modellaufrufe erzeugen die Zusammenfassung und den strukturierten Entwurf.](diagrams/ai-architecture.svg)](diagrams/ai-architecture.svg)

[SVG öffnen](diagrams/ai-architecture.svg) · [Mermaid-Quelle](diagrams/ai-architecture.mmd)

1. **Kontext festlegen.** Die Oberfläche sendet den Gesprächsverlauf und die Auswahl des Nutzers. Bei aktiver Rezeptsuche ermittelt das Backend ähnliche Versionen über Qdrant und lädt aktuelle Daten aus SQL. Es prüft, ob die ausgewählten Versionen noch zu den Treffern gehören. Der Hardwareindex bleibt getrennt.
2. **Antwort erzeugen.** Der Chat streamt die Modellantwort über Server-Sent Events. Fordert das Modell ein freigegebenes Werkzeug an, prüft der Dispatcher die Argumente und liefert das Ergebnis für den nächsten Modellaufruf. Der Controller begrenzt eine Anfrage auf vier Werkzeugrunden und acht Werkzeugaufrufe.
3. **Gespräch zusammenfassen.** Erst die Aktion „In Rezept umwandeln“ veranlasst einen eigenen Modellaufruf. Für diese Zusammenfassung deaktiviert die Anwendung die Rezeptsuche und die Werkzeuge.
4. **Struktur erzeugen.** Ein weiterer Modellaufruf überführt die Zusammenfassung in Rezeptdaten. Das Backend berücksichtigt den Bierstilkatalog, validiert gegen das JSON-Schema und gleicht die Kochzeiten ab. Nach einem Schemafehler bleibt der bisherige Editorinhalt erhalten.
5. **Übernahme prüfen.** Bei ungespeicherten Änderungen fragt die Oberfläche vor dem Ersetzen nach. Erst das manuelle Speichern legt die Rezeptdaten in SQL ab.

Die violetten Modellschritte bezeichnen getrennte Aufgaben. Sie können denselben Anbieter und dasselbe Modell verwenden. Die zentrale KI-Anbindung erfasst die einzelnen Anfragen, Laufzeiten und verfügbaren Verbrauchsdaten. Die [KI-Konfiguration](ki-integration.md) beschreibt die Anbieterwahl.

## Anpassung an die Brauanlage

[![Eine gespeicherte Rezeptversion und ein Anlagenprofil führen über Berechnung, Vorschau und erneute Prüfung zu einer neuen Version. Gestrichelte Schritte sind geplant.](diagrams/recipe-workflow.svg)](diagrams/recipe-workflow.svg)

[SVG öffnen](diagrams/recipe-workflow.svg) · [Mermaid-Quelle](diagrams/recipe-workflow.mmd)

Ein Rezept kann direkt im Editor entstehen oder aus dem Chat kommen. Für die Anpassung zählt die gewählte gespeicherte Version. Die Berechnung läuft ohne Modellaufruf.

| Schritt | Entscheidung der Anwendung |
| --- | --- |
| Eingaben prüfen | Gehört die Version zum Rezept? Sind Brauwasser-, Maische- und Kochgrenze im Profil hinterlegt? Sind Zutaten und Güsse auswertbar? |
| Mengen skalieren | Standardmäßig gilt die maximale Brauwassermenge. Eine kleinere Vorgabe ist möglich. Der Faktor erhält das ursprüngliche Verhältnis von Haupt- und Nachguss. |
| Vorschau prüfen | Der Brauer kann Zutaten und Zugaben anpassen. Fehlende Angaben zu Verdrängung, Wasserbindung und Verlusten begrenzen die Aussagekraft der Volumenprüfung. |
| Speichern | Der Service lädt die Ausgangsdaten erneut und vergleicht ihren Fingerabdruck mit der Vorschau. Bei Änderungen verlangt er eine Neuberechnung. Er prüft die Zuordnung und Summen der Zugaben und speichert eine eigene Version mit Anlagenbezug. |

**Beispiel:** Sinkt die Brauwassergrenze nach der Vorschau von 30 auf 25 Liter, ist die Vorschau veraltet. Das Backend verwirft den Speicherversuch. Die Ausgangsversion bleibt erhalten.

Die gestrichelten Kästen zeigen die beabsichtigte Weiterentwicklung zu Brauplan, Gerätesteuerung und Sudprotokoll. Der implementierte Ablauf endet mit der gespeicherten Rezeptversion. Weitere Einzelheiten stehen in der [Roadmap](roadmap.md).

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

## Diagramme bearbeiten

Zu jedem Diagramm gehören eine Mermaid-Datei für Knoten und Verbindungen und eine für die Dokumentation gesetzte SVG-Datei. Bei Änderungen beide Fassungen pflegen. Die SVGs sind eigenständig und benötigen weder externe Schriftdateien noch JavaScript. Mermaid ordnet die Elemente beim Rendern automatisch an, daher kann die Darstellung abweichen.
