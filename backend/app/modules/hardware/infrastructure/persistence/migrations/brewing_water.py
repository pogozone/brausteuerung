"""Add the nullable water limit without inventing values for existing systems."""
from sqlalchemy import inspect, text


def migrate(engine):
    inspector = inspect(engine)
    if not inspector.has_table("equipment_profiles"):
        return
    if "max_brewing_water_l" in {
        column["name"] for column in inspector.get_columns("equipment_profiles")
    }:
        return
    with engine.begin() as connection:
        connection.execute(text(
            "ALTER TABLE equipment_profiles "
            "ADD COLUMN max_brewing_water_l NUMERIC(10, 3) NULL"
        ))
