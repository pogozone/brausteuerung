"""Existing roles inherit the browser default until a design is assigned."""
from sqlalchemy import inspect
from sqlalchemy.exc import DBAPIError


def migrate(engine):
    table = "recipe_system_roles"

    def installed():
        return any(column["name"] == "theme" for column in inspect(engine).get_columns(table))

    if not inspect(engine).has_table(table) or installed():
        return
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE recipe_system_roles ADD COLUMN theme VARCHAR(24) NULL")
    except DBAPIError:
        # Another worker may have finished the same migration.
        if not installed():
            raise
