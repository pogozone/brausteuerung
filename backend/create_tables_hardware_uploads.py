"""Legt fehlende Datenbanktabellen an, ohne vorhandene Daten zu löschen."""

import sys
from pathlib import Path

# Ermöglicht den direkten Aufruf: py.exe .\backend\create_tables.py
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

from backend.app import create_app
from backend.database import db


def main():
    """Lädt die Konfiguration und legt fehlende Tabellen an."""
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    app = create_app()
    with app.app_context():
        db.create_all()
        print("Fehlende Tabellen angelegt.")


if __name__ == "__main__":
    main()