from pathlib import Path

from dotenv import load_dotenv

from backend.app import create_app
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import SystemRole


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    app = create_app()

    with app.app_context():
        SystemRole.__table__.create(bind=db.engine, checkfirst=True)
        print("Role-System-Tabelle angelegt.")


if __name__ == "__main__":
    main()