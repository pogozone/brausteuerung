from datetime import date, datetime
from decimal import Decimal

from backend.database import db
from ...infrastructure.persistence.models import Recipe, RecipeVersion
from ..recipe_draft import VERSION_FIELDS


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


def editor_payload(recipe, version):
    if version.draft is not None:
        payload = version.draft.payload
        if not isinstance(payload.get("version_name"), str) or not payload["version_name"].strip():
            return {**payload, "version_name": version.name}
        return payload

    data = fields(version)
    positions = {item.id: item.position for item in version.ingredients}
    payload = {key: data[key] for key in VERSION_FIELDS if data[key] is not None}
    payload.update(name=recipe.display_name, version_name=version.name)
    payload["ingredients"] = [
        {key: value for key, value in fields(item).items()
         if key not in {"id", "recipe_version_id"} and value is not None}
        for item in version.ingredients
    ]
    payload["steps"] = []
    for step in version.steps:
        row = {key: value for key, value in fields(step).items()
               if key not in {"id", "recipe_version_id"} and value is not None}
        row["additions"] = [
            {**{key: value for key, value in fields(item).items()
                if key not in {"id", "recipe_version_id", "step_id", "recipe_ingredient_id"}
                and value is not None},
             "ingredient_position": positions.get(item.recipe_ingredient_id)}
            for item in step.additions
        ]
        payload["steps"].append(row)
    return payload


def version_fields(version):
    data = fields(version)
    from ...infrastructure.persistence.adaptation_model import RecipeOptimization
    optimization = db.session.get(RecipeOptimization, version.id) if version.id is not None else None
    data["optimization"] = None
    if optimization:
        def same(value, expected):
            try:
                return value is not None and Decimal(str(value)) == expected
            except Exception:
                return False
        current = editor_payload(version.recipe, version)
        valid = same(current.get("mash_water_l"), optimization.mash_water_l) and same(current.get("sparge_water_l"), optimization.sparge_water_l)
        data["optimization"] = {
            "source_version_id": optimization.source_version_id,
            "system_id": optimization.system_id,
            "system_name": optimization.system.name,
            "water_limit_l": str(optimization.water_limit_l),
            "valid": valid,
        }
    data["ingredients"] = [fields(item) for item in version.ingredients]
    data["steps"] = [
        {**fields(step), "additions": [fields(item) for item in step.additions]}
        for step in version.steps
    ]
    if version.draft is not None:
        data["draft"] = version.draft.payload
    return data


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

    return {
        "recipe": {**fields(recipe), "name": recipe.display_name},
        "version": version_fields(version),
    }
