from decimal import Decimal, InvalidOperation
from datetime import date, datetime

from flask import Blueprint, request
from sqlalchemy.exc import SQLAlchemyError, IntegrityError

from backend.app.modules.rezepte.application.rezept_service import RecipeService
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import (
    Recipe,
    RecipeIngredient,
    RecipeVersion,
)
from .sampling import sampling_api
from .role_system import role_system_api
from .brauknecht import brauknecht_api
from .chat_archive import chat_archive_api
from .recipe_conversion import recipe_conversion_api
from .chat_list import chat_list_api
from .recipe_versions import recipe_versions_api

rezepte_api = Blueprint(
    "rezepte_api",
    __name__,
    url_prefix="/api/v1/rezepte",
)
rezepte_api.register_blueprint(role_system_api)
rezepte_api.register_blueprint(sampling_api)
rezepte_api.register_blueprint(brauknecht_api)
rezepte_api.register_blueprint(chat_archive_api)
rezepte_api.register_blueprint(recipe_conversion_api)
rezepte_api.register_blueprint(chat_list_api)
rezepte_api.register_blueprint(recipe_versions_api)

@rezepte_api.route("", methods=["GET"])
def list_recipes():
    recipes = db.session.scalars(
        db.select(Recipe).order_by(Recipe.name)
    ).all()

    return {
        "recipes": [
            {
                "id": recipe.id,
                "name": recipe.name,
                "created_at": (
                    recipe.created_at.isoformat()
                    if recipe.created_at is not None
                    else None
                ),
            }
            for recipe in recipes
        ]
    }

@rezepte_api.get("/<int:recipe_id>")
def detail(recipe_id):
    recipe = db.session.get(Recipe, recipe_id)

    if recipe is None:
        return {"error": "Rezept nicht gefunden."}, 404

    def fields(obj):
        result = {}

        for column in obj.__table__.columns:
            value = getattr(obj, column.name)

            if isinstance(value, Decimal):
                value = str(value)
            elif isinstance(value, (datetime, date)):
                value = value.isoformat()

            result[column.name] = value

        return result

    data = fields(recipe)
    data["versions"] = []

    for version in recipe.versions:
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

        data["versions"].append(version_data)

    return data

@rezepte_api.route("/add", methods=["POST"])
def add_recipe():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Ein JSON-Objekt wird erwartet."}, 400

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return {"error": "Ein Rezeptname ist erforderlich."}, 400

    name.strip()

# """Verhindern, dass ein Rezept mit gleichem Namen erneut angelegt wird"""
# Bleibt zu Testzwecken erst einmal auskommentiert
#    existing_recipe = db.session.scalar(
#        db.select(Recipe).where(Recipe.name == name)
#    )
#
#    if existing_recipe is not None:
#        return {
#            "error": {
#                "code": "RECIPE_NAME_EXISTS",
#                "message": f'Ein Rezept mit dem Namen "{name}" existiert bereits.',
#            }
#        }, 409

    volume = None
    raw_volume = data.get("batch_volume_l")

    if raw_volume is not None and raw_volume != "":
        try:
            volume = Decimal(str(raw_volume))
        except InvalidOperation:
            return {"error": "Ungültige Ausschlagmenge."}, 400

        if not volume.is_finite() or volume <= 0:
            return {"error": "Die Ausschlagmenge muss größer als null sein."}, 400

    recipe = Recipe(name=name.strip())

    version = RecipeVersion(
        version_number=1,
        name=name.strip(),
        batch_volume_l=volume,
        status="draft",
    )

    recipe.versions.append(version)

    # ingredients
    ingredients = data.get("ingredients", [])

    if not isinstance(ingredients, list):
        return {"error": "ingredients muss eine Liste sein."}, 400

    for ingredient in ingredients:
        if not isinstance(ingredient, dict):
            return {"error": "Jede Zutat muss ein JSON-Objekt sein."}, 400

        try:
            amount = Decimal(str(ingredient.get("amount")))

            raw_alpha = ingredient.get("alpha_acid_percent")
            alpha = (
                Decimal(str(raw_alpha))
                if raw_alpha is not None
                else None
            )
        except InvalidOperation:
            return {"error": "Ungültige Menge oder Alphasäure."}, 400

        if not amount.is_finite() or amount <= 0:
            return {"error": "Die Zutatenmenge muss größer als null sein."}, 400

        if alpha is not None:
            if not alpha.is_finite() or not 0 <= alpha <= 100:
                return {"error": "Alphasäure muss zwischen 0 und 100 liegen."}, 400

        recipe_ingredient = RecipeIngredient(
            position=ingredient.get("position"),
            ingredient_type=ingredient.get("ingredient_type"),
            name=ingredient.get("name"),
            amount=amount,
            unit=ingredient.get("unit"),
            alpha_acid_percent=alpha,
            notes=ingredient.get("notes"),
        )

        version.ingredients.append(recipe_ingredient)
    try:
        db.session.add(recipe)
        db.session.commit()

    except IntegrityError:
        db.session.rollback()

        existing_recipe = db.session.scalar(
            db.select(Recipe).where(Recipe.name == name)
        )

        if existing_recipe is not None:
            return {
                "error": {
                    "code": "RECIPE_NAME_EXISTS",
                    "field": "name",
                    "message": (
                        f'Ein Rezept mit dem Namen "{name}" existiert bereits.'
                    ),
                }
            }, 409

        raise

    except SQLAlchemyError:
        db.session.rollback()
        raise

    return {
        "message": "Rezept angelegt",
        "recipe_id": recipe.id,
        "version_id": version.id,
        "name": version.name,
        "batch_volume_l": (
            str(version.batch_volume_l)
            if version.batch_volume_l is not None
            else None
        ),
    }, 201

@rezepte_api.route("/update/<int:recipe_id>", methods=["POST"])
def update_recipe(recipe_id):
    data = request.get_json(silent=True)
    return RecipeService.update(recipe_id, data)

@rezepte_api.route("/delete/<int:recipe_id>", methods=["POST"])
def delete_recipe():
    """not really delete but make it invisible in frontend"""
    return {"recipe": None}




"""
CRUD:
add_recipe
get_recipe
update_recipe
delete_recipe

list_recipes

add_ingredient
get_ingredient
update_ingredient
delete_ingredient

list_ingredients

tests
"""