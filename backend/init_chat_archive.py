from dotenv import load_dotenv

from backend.app import create_app
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import (
    ArchivedChat,
)


def main() -> None:
    load_dotenv()
    app = create_app()

    with app.app_context():
        ArchivedChat.__table__.create(
            bind=db.engine,
            checkfirst=True,
        )
        print("Tabelle recipe_archived_chats ist vorhanden.")


if __name__ == "__main__":
    main()