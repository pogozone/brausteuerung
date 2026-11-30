from datetime import date, datetime
from decimal import Decimal

from backend.database import db
from ...infrastructure.persistence.models import Recipe, RecipeVersion


def fields(obj):
    """Datenbankfelder in JSON-kompatible Werte umwandeln."""
    result = {}

    for column in obj.__table__.columns:
        value = getattr(obj, column.name)

        if isinstance(value, Decimal):
            value = str(value)
        elif isinstance(value, (datetime, date)):
            value = value.isoformat()

        result[column.name] = value

    return result


def get_recipe(recipe_id: int, version_number: int | None = None) -> dict:
    """Ein Rezept mit einer bestimmten oder seiner neuesten Version laden."""
    recipe = db.session.get(Recipe, recipe_id)

    if recipe is None:
        return {
            "error": {
                "code": "RECIPE_NOT_FOUND",
                "message": "Rezept nicht gefunden.",
            }
        }

    query = db.select(RecipeVersion).where(
        RecipeVersion.recipe_id == recipe_id
    )

    if version_number is not None:
        query = query.where(
            RecipeVersion.version_number == version_number
        )

    version = db.session.scalar(
        query.order_by(RecipeVersion.version_number.desc()).limit(1)
    )

    if version is None:
        return {
            "error": {
                "code": "VERSION_NOT_FOUND",
                "message": "Rezeptversion nicht gefunden.",
            }
        }

    version_data = fields(version)
    version_data["ingredients"] = [
        fields(ingredient)
        for ingredient in version.ingredients
    ]
    version_data["steps"] = []

    for step in version.steps:
        step_data = fields(step)
        step_data["additions"] = [
            fields(addition)
            for addition in step.additions
        ]
        version_data["steps"].append(step_data)

    return {
        "recipe": fields(recipe),
        "version": version_data,
    }