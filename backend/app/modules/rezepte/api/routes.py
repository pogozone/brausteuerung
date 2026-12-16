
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
        db.select(Recipe).where(Recipe.archived.is_(False)).order_by(Recipe.name)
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
def delete_recipe(recipe_id):
    """Blendet das Rezept aus und aktualisiert den Suchindex atomar."""
    from ..application.rag import queue
    recipe = db.session.get(Recipe, recipe_id)
    if recipe is None:
        return {"error": "Rezept nicht gefunden."}, 404
    if not recipe.archived:
        try:
            recipe.archived = True
            for version in recipe.versions:
                queue(version)
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            return {"error": "Archivierung fehlgeschlagen."}, 500
    return {"recipe_id": recipe_id, "archived": True}


@rezepte_api.post('/<int:recipe_id>/adaptations/preview')
def preview_adaptation(recipe_id):
    """Berechnet eine Vorschau ohne neue Version."""
    from flask import current_app
    from ..application.adaptation_service import preview
    current_app.logger.info("Anlagenanpassung Vorschau beginnt rezept=%s", recipe_id)
    try:
        result = preview(recipe_id, request.get_json(silent=True))
    except (ValueError, TypeError) as exc:
        current_app.logger.warning("Anlagenanpassung Vorschau fehlgeschlagen rezept=%s: %s", recipe_id, exc)
        db.session.rollback()
        return {'error': str(exc)}, 400
    current_app.logger.info("Anlagenanpassung Vorschau erfolgreich rezept=%s version=%s anlage=%s", recipe_id, result['version_id'], result['system_id'])
    return result


@rezepte_api.post('/<int:recipe_id>/adaptations/versions')
def create_adapted_version(recipe_id):
    """Erzeugt genau eine bearbeitbare Version aus einer aktuellen Vorschau."""
    from flask import current_app
    from ..application.adaptation_service import create_version
    current_app.logger.info("Anlagenanpassung Übernahme beginnt rezept=%s", recipe_id)
    try:
        result = create_version(recipe_id, request.get_json(silent=True))
    except (ValueError, TypeError) as exc:
        db.session.rollback()
        current_app.logger.warning("Anlagenanpassung Übernahme fehlgeschlagen rezept=%s: %s", recipe_id, exc)
        return {'error': str(exc)}, 400
    current_app.logger.info("Anlagenanpassung Übernahme erfolgreich rezept=%s version=%s anlage=%s", recipe_id, result['version_id'], request.json.get('system_id'))
    return result, 201


@rezepte_api.post('/<int:recipe_id>/adaptations')
def save_adaptation(recipe_id):
    """Alte Anpassungsentwürfe bleiben lesbar; neue werden als Version gespeichert."""
    return {'error': 'Neue Anpassungen bitte als Rezeptversion übernehmen.'}, 410


@rezepte_api.get('/<int:recipe_id>/adaptations')
def list_adaptations(recipe_id):
    """Liefert gespeicherte Entwürfe zu einem Rezept."""
    from backend.app.modules.rezepte.infrastructure.persistence.adaptation_model import RecipeAdaptation
    if db.session.get(Recipe, recipe_id) is None:
        return {'error': 'Rezept nicht gefunden.'}, 404
    records = db.session.scalars(db.select(RecipeAdaptation).join(RecipeVersion).where(RecipeVersion.recipe_id == recipe_id).order_by(RecipeAdaptation.id.desc())).all()
    return {'adaptations': [{'id': row.id, 'data': row.data} for row in records]}
