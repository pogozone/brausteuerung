"""Legt ausschließlich die neue Verbrauchstabelle an; löscht keine Daten."""
from pathlib import Path
from dotenv import load_dotenv
from backend.app import create_app
from backend.database import db
from backend.app.modules.auswertungen.models import AIUsage


def main():
    """Verwendet dieselbe Konfiguration wie der Backend-Server."""
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    app = create_app()
    with app.app_context():
        AIUsage.__table__.create(db.engine, checkfirst=True)
        print("Tabelle ai_usage vorhanden. Bestehende Daten bleiben erhalten.")


if __name__ == "__main__":
    main()
