# Auswertungen · Frontend

**Entwicklungsstand** · 🟡 Teilweise implementiert

- **Bereits vorhanden** – KI-Aufrufe, Verbrauch, Laufzeiten und Warnungen auswerten. Ohne Anbieterbetrag oder passenden Tarif bleiben Kosten unbekannt.
- **Nächster Schritt** – Die Vollständigkeit der Kosten je Anbieter und Modell prüfen.

[Funktionsübersicht](../../../../README.md#funktionsumfang) · [Roadmap](../../../../docs/roadmap.md)

Flask/Jinja-Seite unter `/auswertungen/`, im bestehenden Tailwind-Stil.
Alle Fach- und Verbrauchsdaten werden ausschließlich von der Backend-API geladen.
Enthält Bestandskarten, Modulübersicht, Filter, Verbrauchstabelle und Seitennavigation.
Installation und Erweiterung: `backend/app/modules/auswertungen/README.md`.
