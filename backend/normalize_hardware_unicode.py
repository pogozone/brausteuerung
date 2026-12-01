"""Korrigiert bereits gespeicherte wörtliche Unicode-Escapes in Hardwaredaten."""
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
from sqlalchemy import inspect
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from backend.app import create_app
from backend.database import db
from backend.app.modules.hardware.application.unicode_text import readable, ESCAPE
from backend.app.modules.hardware.infrastructure.persistence.models import (
    BrewingSystem, HardwareComponent, HardwareDocument, ComponentImage,
)


def ensure_text_columns():
    """Wandelt MySQL-JSON-Spalten in lesbare UTF-8-Textspalten um."""
    if db.engine.dialect.name != "mysql":
        return 0
    changed = 0
    with db.engine.begin() as connection:
        inspector = inspect(connection)
        for model in (BrewingSystem, HardwareComponent):
            columns = {column["name"]: column["type"] for column in inspector.get_columns(model.__tablename__)}
            for name in ("specifications", "sources"):
                if "JSON" in str(columns[name]).upper():
                    connection.execute(db.text(
                        f"ALTER TABLE `{model.__tablename__}` MODIFY COLUMN `{name}` LONGTEXT CHARACTER SET utf8mb4 NOT NULL"
                    ))
                    changed += 1
    return changed


def normalize():
    """Aktualisiert nur Felder mit tatsächlichen Escape-Folgen in einer Transaktion."""
    ensure_text_columns()
    changed = 0
    with Session(db.engine) as session:
        fields_by_model = {
            BrewingSystem: ("name", "manufacturer", "model", "description", "specifications", "sources"),
            HardwareComponent: ("name", "kind", "manufacturer", "model", "description", "specifications", "sources"),
            HardwareDocument: ("filename",),
            ComponentImage: ("origin", "source"),
        }
        for model, fields in fields_by_model.items():
            for item in session.scalars(db.select(model)).all():
                raw = None
                if model in (BrewingSystem, HardwareComponent):
                    raw = session.execute(db.text(
                        f"SELECT specifications, sources FROM {model.__tablename__} WHERE id=:id"
                    ), {"id": item.id}).one()
                dirty = False
                for field in fields:
                    old = getattr(item, field)
                    new = readable(old)
                    if new != old:
                        setattr(item, field, new)
                        dirty = True
                    if field in ("specifications", "sources"):
                        raw_value = raw[0 if field == "specifications" else 1]
                        if new != old or isinstance(raw_value, str) and ESCAPE.search(raw_value):
                            flag_modified(item, field)
                            dirty = True
                changed += dirty
        session.commit()
    return changed


def main():
    """Lädt die Projektkonfiguration und bereinigt die vorhandene Datenbank."""
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    with create_app().app_context():
        print(f"Unicode korrigiert: {normalize()} Hardware-Datensätze.")


if __name__ == "__main__":
    main()
