from dotenv import load_dotenv
from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateColumn

from backend.app import create_app
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import (
    ArchivedChat,
)


def main():
    load_dotenv()
    app = create_app()

    with app.app_context():
        engine = db.engine
        table = ArchivedChat.__table__
        table.create(bind=engine, checkfirst=True)

        existing = {
            column["name"]
            for column in inspect(engine).get_columns(table.name)
        }

        table_name = engine.dialect.identifier_preparer.quote(table.name)

        with engine.begin() as connection:
            for name in ("tools_enabled", "tool_runs"):
                if name in existing:
                    print(f"{name}: bereits vorhanden.")
                    continue

                definition = str(
                    CreateColumn(table.c[name]).compile(
                        dialect=engine.dialect
                    )
                )

                connection.execute(
                    text(f"ALTER TABLE {table_name} ADD COLUMN {definition}")
                )

                print(f"{name}: ergänzt.")

        print("Chatarchiv aktualisiert. Vorhandene Daten bleiben erhalten.")


if __name__ == "__main__":
    main()