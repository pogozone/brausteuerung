
from uuid import uuid4

from flask import Blueprint, request
from sqlalchemy.exc import SQLAlchemyError

from backend.app.modules.rezepte.application.rezept_service import RecipeService
from ..application.recipe_draft import draft_payload, project, version_name
from ..application.tools.recipe_tools import fields, version_fields
from ..application.tools.recipe_validation import validate_recipe
from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import (
    Recipe,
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
                "name": recipe.display_name,
                "created_at": (
                    recipe.created_at.isoformat()
                    if recipe.created_at is not None
                    else None
                ),
            }
            for recipe in sorted(recipes, key=lambda item: item.display_name.casefold())
        ]
    }

@rezepte_api.get("/<int:recipe_id>")
def detail(recipe_id):
    recipe = db.session.get(Recipe, recipe_id)

    if recipe is None:
        return {"error": "Rezept nicht gefunden."}, 404

    data = fields(recipe)
    data["name"] = recipe.display_name
    data["versions"] = [version_fields(version) for version in recipe.versions]
    return data


@rezepte_api.post("/add")
def add_recipe():
    try:
        payload = draft_payload(request.get_json(silent=True))
    except ValueError as error:
        return {"error": str(error)}, 400

    # Der bisherige eindeutige SQL-Schlüssel bleibt für Altbestände erhalten.
    # Der sichtbare Name des Entwurfs wird vollständig im JSON gespeichert.
    recipe = Recipe(name=f"recipe-{uuid4()}")
    name = version_name(payload, payload["name"])
    payload["version_name"] = name
    version = RecipeVersion(version_number=1, name=name.replace("\x00", "")[:200], status="draft")
    recipe.versions.append(version)
    try:
        project(version, payload)
        db.session.add(recipe)
        db.session.flush()
        from ..application.rag import queue
        queue(version)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        raise

    return {"message": "Rezept angelegt", "recipe_id": recipe.id,
            "version_id": version.id, "name": payload["name"],
            "version_name": name, "batch_volume_l": payload.get("batch_volume_l")}, 201


@rezepte_api.post("/<int:recipe_id>/check")
def check_recipe(recipe_id):
    recipe = db.session.get(Recipe, recipe_id)
    if recipe is None:
        return {"error": "Rezept nicht gefunden."}, 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return {"error": "Ein JSON-Objekt wird erwartet."}, 400
    return validate_recipe(payload)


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
    from backend.app.modules.rezepte.application.adaptation import adapt, require_adaptable
    payload = request.get_json(silent=True) or {}
    version = db.session.get(RecipeVersion, payload.get('version_id')) if isinstance(payload.get('version_id'), int) else None
    system = db.session.get(BrewingSystem, payload.get('system_id')) if isinstance(payload.get('system_id'), int) else None
    if version is None or version.recipe_id != recipe_id or system is None:
        return {'error': 'Rezeptversion oder Brauanlage nicht gefunden.'}, 404
    if system.equipment_profile is None:
        profile = {}
    else:
        profile = {column.name: getattr(system.equipment_profile, column.name) for column in system.equipment_profile.__table__.columns if column.name != 'system_id'}
    try:
        require_adaptable(version)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    source = {'id': version.id, 'mash_water_l': version.mash_water_l, 'sparge_water_l': version.sparge_water_l, 'target_original_extract_plato': version.target_original_extract_plato, 'target_bitterness_ibu': version.target_bitterness_ibu,
              'ingredients': [{'id': item.id, 'name': item.name, 'ingredient_type': item.ingredient_type, 'amount': item.amount, 'unit': item.unit} for item in version.ingredients],
              'steps': [{'name': step.name, 'step_type': step.step_type, 'temperature_c': str(step.temperature_c) if step.temperature_c is not None else None,
                         'duration_minutes': str(step.duration_minutes) if step.duration_minutes is not None else None,
                         'instructions': step.instructions,
                         'additions': [{'recipe_ingredient_id': addition.recipe_ingredient_id, 'amount': addition.amount,
                                        'addition_after_minutes': str(addition.addition_after_minutes) if addition.addition_after_minutes is not None else None}
                                       for addition in step.additions]} for step in version.steps]}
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
    from backend.app.modules.rezepte.application.adaptation import number, require_adaptable
    data = request.get_json(silent=True) or {}
    version = db.session.get(RecipeVersion, data.get('source_version_id')) if isinstance(data.get('source_version_id'), int) else None
    system = db.session.get(BrewingSystem, data.get('system_id')) if isinstance(data.get('system_id'), int) else None
    if version is None or version.recipe_id != recipe_id or system is None:
        return {'error': 'Rezeptversion oder Brauanlage nicht gefunden.'}, 404
    try:
        require_adaptable(version)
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
