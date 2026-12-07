from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import db
from ..infrastructure.persistence.models import Recipe, RecipeVersion
from .rezept_service import RecipeService


class RecipeVersionService:
    @staticmethod
    def create(recipe_id, data):
        if not isinstance(data, dict):
            return {"error": "Ein JSON-Objekt wird erwartet."}, 400

        if not isinstance(data.get("ingredients"), list):
            return {"error": "Die Zutatenliste fehlt oder ist ungültig."}, 400

        if not isinstance(data.get("steps"), list):
            return {"error": "Die Schrittliste fehlt oder ist ungültig."}, 400

        base_number = data.get("base_version_number")

        if (
            base_number is not None
            and (type(base_number) is not int or base_number < 1)
        ):
            return {"error": "Die Ausgangsversion ist ungültig."}, 400

        try:
            version_name = RecipeService._text(
                data, "version_name", limit=200
            )

            fields = {
                "description": RecipeService._text(data, "description"),
                "beer_style": RecipeService._text(
                    data, "beer_style", limit=100
                ),
                "author_name": RecipeService._text(
                    data, "author_name", limit=200
                ),
                "change_note": RecipeService._text(data, "change_note"),
                "mash_water_l": RecipeService._decimal(data, "mash_water_l", positive=True),
                "sparge_water_l": RecipeService._decimal(data, "sparge_water_l", minimum=0),
                "target_final_extract_plato": RecipeService._decimal(
                    data, "target_final_extract_plato"
                ),
            }

            for field in (
                "target_original_extract_plato",
                "target_abv_percent",
                "assumed_brewhouse_efficiency_percent",
            ):
                fields[field] = RecipeService._decimal(
                    data, field, minimum=0, maximum=100
                )

            for field in ("target_bitterness_ibu", "target_color_ebc"):
                fields[field] = RecipeService._decimal(
                    data, field, minimum=0
                )

            ingredients = RecipeService._ingredients(data["ingredients"])
            steps = RecipeService._steps(data["steps"], ingredients)

        except ValueError as error:
            return {"error": str(error)}, 400

        try:
            recipe = db.session.scalar(
                db.select(Recipe)
                .where(Recipe.id == recipe_id)
                .with_for_update()
            )

            if recipe is None:
                db.session.rollback()
                return {"error": "Rezept nicht gefunden."}, 404

            source_query = db.select(RecipeVersion).where(
                RecipeVersion.recipe_id == recipe_id
            )

            if base_number is not None:
                source_query = source_query.where(
                    RecipeVersion.version_number == base_number
                )

            source = db.session.scalar(
                source_query
                .order_by(RecipeVersion.version_number.desc())
                .limit(1)
            )

            if source is None:
                db.session.rollback()
                return {"error": "Die Ausgangsversion wurde nicht gefunden."}, 404

            last_number = db.session.scalar(
                db.select(func.max(RecipeVersion.version_number)).where(
                    RecipeVersion.recipe_id == recipe_id
                )
            )

            automatic_name = (
                not version_name
                or version_name == source.name.strip()
            )

            version = RecipeVersion(
                recipe=recipe,
                version_number=(last_number or 0) + 1,
                name=recipe.name if automatic_name else version_name,
                status="draft",
                **fields,
            )

            db.session.add(version)

            # Die Datenbank-ID wird für den automatischen Namen benötigt.
            db.session.flush()

            if automatic_name:
                suffix = f".{version.version_number}"
                version.name = recipe.name[:200 - len(suffix)] + suffix

            version.ingredients.extend(ingredients.values())
            version.steps.extend(steps)

            from .rag import queue
            queue(version)
            db.session.commit()

            return {
                "message": "Neue Rezeptversion angelegt.",
                "recipe_id": recipe.id,
                "version_id": version.id,
                "version_number": version.version_number,
                "version_name": version.name,
                "name": recipe.name,
            }, 201

        except IntegrityError:
            db.session.rollback()
            return {
                "error": (
                    "Die Version konnte wegen eines Datenbankkonflikts "
                    "nicht angelegt werden. Bitte die Versionen neu laden."
                )
            }, 409

        except SQLAlchemyError:
            db.session.rollback()
            raise