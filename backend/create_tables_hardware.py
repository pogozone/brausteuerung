"""Legt fehlende Tabellen an, ohne vorhandene Daten zu löschen."""

from pathlib import Path
import sys

# Auch beim direkten Start muss das Projektverzeichnis importierbar sein.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

from backend.app import create_app
from backend.database import db


def main():
    """Registriert alle Modelle und ergänzt fehlende Tabellen."""
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    app = create_app()

    with app.app_context():
        db.create_all()
        print("Fehlende Tabellen angelegt.")


if __name__ == "__main__":
    main()