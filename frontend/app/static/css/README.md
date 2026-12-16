# Zentrales Design

Das Standarddesign heißt Bernstein. Um das Erscheinungsbild aller Seiten zu ändern, die Variablen in `theme.css` bearbeiten und im Browser neu laden. Die Basisvorlage lädt die lokalen Styles über Flask. Der laufende Server benötigt weder einen Tailwind-Dienst noch Node.js.

| Bereich | Variablen in theme.css |
| --- | --- |
| Marke | `--primary`, `--primary-hover`, `--on-primary`, `--accent`, `--accent-strong`, `--accent-soft`, `--accent-active`, `--accent-edge`, `--focus` |
| Flächen und Text | `--color-white`, `--color-slate-50` bis `--color-slate-950` |
| Fehler und Hinweise | `--color-red-*`, `--color-amber-*` |
| Typografie | `--font-sans`, `--font-mono`, `--body-size`, `--text-*`, `--font-weight-*` |
| Raster und Rahmen | `--spacing`, `--container-*`, `--line`, `--radius-*` |
| Komponenten | `--button-*`, `--panel-*`, `--field-*`, `--dialog-*`, `--nav-*`, `--switch-*`, `--table-*` |
| Effekte | `--shadow-*`, `--motion`, `--lift`, `--press-scale`, `--default-transition-duration` |

Für eine andere Primärfarbe auch Hover- und Textfarbe auf Kontrast prüfen. Der Rezepteditor und die Schalter verwenden dieselben Akzente. Die Bewegungspräferenz des Betriebssystems bleibt berücksichtigt.

## Aufbau

- `base.css` gestaltet Navigation, Flächen, Dialoge, Tabellen und Formulare. Für Hauptaktionen `action-primary`, für umschaltbare Ansichten `action-toggle` mit `aria-pressed` verwenden.
- `switch.css` gestaltet Checkboxen mit `ui-switch`. `interactions.css` regelt Fokus und Bewegung, `busy.css` das Wartemodal.
- `modules.css` enthält Regeln für Bildausschnitt, Trace-Einzüge und Balken. `json_editor.css` und `recipe_validation.css` lädt nur die Rezeptentwicklung.
- JavaScript übergibt die berechneten Zahlenwerte `--field-columns` und `--request-share`. Die Darstellung bestimmen die Stylesheets.
- Seitenstruktur und responsive Anordnung bleiben im Markup. Neue Komponenten und andere Layouts können Änderungen an Templates und Komponentenregeln erfordern.

## Installation mit oder ohne vorheriges Bernstein-Paket

Nach dem Entpacken im Projektstamm einmal `python cleanup_legacy_css.py` ausführen. Das Skript entfernt die drei abgelösten Stylesheets und die alte CSS-Verzeichnisbeschreibung nur bei bekanntem Inhalt. Abweichende Dateien bitte vor dem manuellen Entfernen vergleichen.

## Lokale Hilfsklassen aktualisieren

`utilities.css` ist fertig erzeugt. Nur bei neuen Tailwind-Klassen in Templates oder JavaScript ist ein neuer Build nötig. Klassen immer vollständig ausschreiben. Aus dem Projektstamm mit Node.js und npm ausführen.

```sh
npm install --no-save --package-lock=false tailwindcss@4.3.5 @tailwindcss/cli@4.3.5
npx --no-install tailwindcss -i frontend/app/static/css/tailwind.input.css -o frontend/app/static/css/utilities.css
```

Die erzeugte Datei mit einchecken. Die Klasse für das Layout einer Seite kann in der Vorlage stehen. Farbwerte und neue Komponentenregeln gehören in dieses Verzeichnis.

## Rollendesigns

Die fünf Paletten stehen in `theme.css`. Bernstein ist die Grundlage, vier Varianten überschreiben die Variablen über `data-theme` am HTML-Element. Das [Handbuch zu Rollendesigns](../../../../docs/rollendesigns.md) erläutert Prioritäten, Speicherung und Vorschau.
