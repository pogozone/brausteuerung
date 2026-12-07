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
from .rag import rag_api
from .sampling import sampling_api
from .system_messages import system_messages_api
from .role_system import role_system_api
from .brauknecht import brauknecht_api
from .chat_archive import chat_archive_api
from .recipe_conversion import recipe_conversion_api
from .chat_list import chat_list_api
from .recipe_versions import recipe_versions_api
from backend.app.modules.rezepte.infrastructure.persistence.adaptation_model import RecipeAdaptation

rezepte_api = Blueprint(
    "rezepte_api",
    __name__,
    url_prefix="/api/v1/rezepte",
)
rezepte_api.register_blueprint(rag_api)
rezepte_api.register_blueprint(role_system_api)
rezepte_api.register_blueprint(sampling_api)
rezepte_api.register_blueprint(system_messages_api)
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
    """Legt ein Rezept mit Zutaten, Brauschritten und Zugaben gemeinsam an."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Ein JSON-Objekt wird erwartet."}, 400
    if not isinstance(data.get("ingredients"), list) or not isinstance(data.get("steps"), list):
        return {"error": "Zutaten und Brauschritte müssen Listen sein."}, 400

    try:
        name = RecipeService._text(data, "name", required=True, limit=200)
        version_name = RecipeService._text(data, "version_name", limit=200) or name
        version = RecipeVersion(
            version_number=1,
            name=version_name,
            status="draft",
            description=RecipeService._text(data, "description"),
            beer_style=RecipeService._text(data, "beer_style", limit=100),
            author_name=RecipeService._text(data, "author_name", limit=200),
            change_note=RecipeService._text(data, "change_note"),
            mash_water_l=RecipeService._decimal(data, "mash_water_l", positive=True),
            sparge_water_l=RecipeService._decimal(data, "sparge_water_l", minimum=0),
            target_final_extract_plato=RecipeService._decimal(data, "target_final_extract_plato"),
            target_original_extract_plato=RecipeService._decimal(data, "target_original_extract_plato", minimum=0, maximum=100),
            target_abv_percent=RecipeService._decimal(data, "target_abv_percent", minimum=0, maximum=100),
            target_bitterness_ibu=RecipeService._decimal(data, "target_bitterness_ibu", minimum=0),
            target_color_ebc=RecipeService._decimal(data, "target_color_ebc", minimum=0),
            assumed_brewhouse_efficiency_percent=RecipeService._decimal(data, "assumed_brewhouse_efficiency_percent", minimum=0, maximum=100),
        )
        ingredients = RecipeService._ingredients(data["ingredients"])
        steps = RecipeService._steps(data["steps"], ingredients)
    except ValueError as exc:
        return {"error": str(exc)}, 400

    recipe = Recipe(name=name)
    recipe.versions.append(version)
    version.ingredients.extend(ingredients.values())
    version.steps.extend(steps)
    try:
        db.session.add(recipe)
        from ..application.rag import queue
        db.session.flush()
        queue(version)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if db.session.scalar(db.select(Recipe).where(Recipe.name == name)):
            return {"error": {"code": "RECIPE_NAME_EXISTS", "field": "name",
                              "message": f'Ein Rezept mit dem Namen "{name}" existiert bereits.'}}, 409
        return {"error": "Die Rezeptdaten verletzen eine Datenbankregel."}, 400
    except SQLAlchemyError:
        db.session.rollback()
        raise

    return {"message": "Rezept angelegt", "recipe_id": recipe.id,
            "version_id": version.id, "name": version.name}, 201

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

@rezepte_api.post('/<int:recipe_id>/adaptations/preview')
def preview_adaptation(recipe_id):
    """Berechnet einen Entwurf ohne das Originalrezept zu verändern."""
    from backend.app.modules.hardware.infrastructure.persistence.models import BrewingSystem
    from backend.app.modules.rezepte.application.adaptation import adapt
    payload = request.get_json(silent=True) or {}
    version = db.session.get(RecipeVersion, payload.get('version_id')) if isinstance(payload.get('version_id'), int) else None
    system = db.session.get(BrewingSystem, payload.get('system_id')) if isinstance(payload.get('system_id'), int) else None
    if version is None or version.recipe_id != recipe_id or system is None:
        return {'error': 'Rezeptversion oder Brauanlage nicht gefunden.'}, 404
    if system.equipment_profile is None:
        profile = {}
    else:
        profile = {column.name: getattr(system.equipment_profile, column.name) for column in system.equipment_profile.__table__.columns if column.name != 'system_id'}
    source = {'id': version.id, 'mash_water_l': version.mash_water_l, 'sparge_water_l': version.sparge_water_l, 'target_original_extract_plato': version.target_original_extract_plato, 'target_bitterness_ibu': version.target_bitterness_ibu,
              'ingredients': [{'id': item.id, 'name': item.name, 'ingredient_type': item.ingredient_type, 'amount': item.amount, 'unit': item.unit} for item in version.ingredients],
              'steps': [{'name': step.name, 'step_type': step.step_type, 'temperature_c': str(step.temperature_c) if step.temperature_c is not None else None,
                         'duration_minutes': str(step.duration_minutes) if step.duration_minutes is not None else None,
                         'instructions': step.instructions,
                         'additions': [{'recipe_ingredient_id': addition.recipe_ingredient_id, 'amount': addition.amount} for addition in step.additions]} for step in version.steps]}
    try:
        result = adapt(source, profile, payload.get('mash_water_l'), payload.get('sparge_water_l'))
    except ValueError as exc:
        return {'error': str(exc)}, 400
    result['system_id'] = system.id
    result['system_name'] = system.name
    return result


@rezepte_api.post('/<int:recipe_id>/adaptations')
def save_adaptation(recipe_id):
    """Speichert den vom Nutzer bearbeiteten Anpassungsentwurf."""
    from backend.app.modules.hardware.infrastructure.persistence.models import BrewingSystem
    from backend.app.modules.rezepte.infrastructure.persistence.adaptation_model import RecipeAdaptation
    from backend.app.modules.rezepte.application.adaptation import number
    data = request.get_json(silent=True) or {}
    version = db.session.get(RecipeVersion, data.get('source_version_id')) if isinstance(data.get('source_version_id'), int) else None
    system = db.session.get(BrewingSystem, data.get('system_id')) if isinstance(data.get('system_id'), int) else None
    if version is None or version.recipe_id != recipe_id or system is None:
        return {'error': 'Rezeptversion oder Brauanlage nicht gefunden.'}, 404
    try:
        number(data.get('mash_water_l'), 'Hauptguss', True)
        number(data.get('sparge_water_l'), 'Nachguss', True, allow_zero=True)
        if not isinstance(data.get('ingredients'), list) or not isinstance(data.get('steps'), list):
            raise ValueError('Zutaten oder Schritte fehlen.')
        if {item.get('id') for item in data['ingredients']} != {item.id for item in version.ingredients}:
            raise ValueError('Zutatenliste stimmt nicht mit der Rezeptversion überein.')
        for item in data['ingredients']:
            number(item.get('amount'), 'Zutatenmenge', True)
        if len(data['steps']) != len(version.steps):
            raise ValueError('Brauschritte stimmen nicht mit der Rezeptversion überein.')
        expected = {(step.name, addition.recipe_ingredient_id) for step in version.steps for addition in step.additions}
        actual = {(step.get('name'), addition.get('recipe_ingredient_id')) for step in data['steps'] for addition in step.get('additions', [])}
        if expected != actual:
            raise ValueError('Zugaben stimmen nicht mit der Rezeptversion überein.')
        for step in data['steps']:
            for addition in step.get('additions', []):
                number(addition.get('amount'), 'Zugabemenge', True)
    except (ValueError, TypeError) as exc:
        return {'error': str(exc)}, 400
    record = RecipeAdaptation(recipe_version_id=version.id, system_id=system.id, data=data)
    db.session.add(record)
    db.session.commit()
    return {'id': record.id, 'message': 'Anpassungsentwurf gespeichert.'}, 201


@rezepte_api.get('/<int:recipe_id>/adaptations')
def list_adaptations(recipe_id):
    """Liefert gespeicherte Entwürfe zu einem Rezept."""
    from backend.app.modules.rezepte.infrastructure.persistence.adaptation_model import RecipeAdaptation
    if db.session.get(Recipe, recipe_id) is None:
        return {'error': 'Rezept nicht gefunden.'}, 404
    records = db.session.scalars(db.select(RecipeAdaptation).join(RecipeVersion).where(RecipeVersion.recipe_id == recipe_id).order_by(RecipeAdaptation.id.desc())).all()
    return {'adaptations': [{'id': row.id, 'data': row.data} for row in records]}
