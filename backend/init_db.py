from pathlib import Path

from dotenv import load_dotenv

from backend.app import create_app
from backend.database import db

# Registriert die Rezepttabellen bei SQLAlchemy.
from backend.app.modules.rezepte.infrastructure.persistence import models as models


def main() -> None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    app = create_app()

    with app.app_context():
        print(f"Datenbank: {db.engine.url}")

        db.drop_all()
        print("Registrierte Tabellen gelöscht.")

        db.create_all()
        print("Tabellen anhand der aktuellen Models neu angelegt.")


if __name__ == "__main__":
    main()