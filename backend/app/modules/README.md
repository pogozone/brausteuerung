# Backend-Module

[Funktionsübersicht](../../../README.md#funktionsumfang) · [Roadmap](../../../docs/roadmap.md)

| Modul | Status |
| --- | --- |
| [Rezepte](rezepte/README.md) | 🟢 Implementiert |
| [Hardware](hardware/README.md) | 🟢 Implementiert |
| [Glossar](glossary/README.md) | 🟢 Implementiert |
| [Auswertungen](auswertungen/README.md) | 🟡 Teilweise implementiert |
| [Lagerhaltung](lagerhaltung/README.md) | 🔵 Vorbereitet |
| [Belegungsplanung](belegungsplanung/README.md) | 🔵 Vorbereitet |
| [Sudprotokolle](protokolle/README.md) | 🔵 Vorbereitet |
| [Benutzerverwaltung](benutzer/README.md) | 🔵 Vorbereitet |
| [Brausteuerung](steuerung/README.md) | 🔵 Vorbereitet |

Die App-Factory registriert Rezepte, Hardware, Glossar und Auswertungen. Rezepte und Hardware nutzen gemeinsame SQLAlchemy-Daten. Die Anlagenanpassung liest das aktuelle Profil direkt aus dem Hardwaremodell.

Für Steuerung, Lagerhaltung, Benutzerverwaltung, Belegungsplanung und Protokolle bestehen Paketnamen und Beschreibungen der geplanten Funktionen. Die zugehörigen Frontend-Routen zeigen den Entwicklungsstand.
