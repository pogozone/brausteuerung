from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import db
from ..infrastructure.persistence.models import Recipe, RecipeVersion
from .recipe_draft import draft_payload, project, version_name
from .tools.recipe_tools import editor_payload


class RecipeVersionService:
    @staticmethod
    def create(recipe_id, data):
        if not isinstance(data, dict):
            return {"error": "Ein JSON-Objekt wird erwartet."}, 400

        base_number = data.get("base_version_number")

        if (
            base_number is not None
            and (type(base_number) is not int or base_number < 1)
        ):
            return {"error": "Die Ausgangsversion ist ungültig."}, 400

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

            try:
                payload = draft_payload(data, editor_payload(recipe, source))
            except ValueError as error:
                db.session.rollback()
                return {"error": str(error)}, 400

            number = (last_number or 0) + 1
            base_name = recipe.display_name
            requested = payload.get("version_name")
            if not isinstance(requested, str) or not requested.strip() or requested == version_name(
                source.draft.payload if source.draft else {}, source.name
            ):
                requested = f"{base_name}.{number}"
            payload["version_name"] = requested
            version = RecipeVersion(
                recipe=recipe, version_number=number,
                name=requested.replace("\x00", "")[:200], status="draft",
            )
            project(version, payload)
            db.session.add(version)
            db.session.flush()

            from .rag import queue
            queue(version)
            db.session.commit()

            return {
                "message": "Neue Rezeptversion angelegt.",
                "recipe_id": recipe.id,
                "version_id": version.id,
                "version_number": version.version_number,
                "version_name": requested,
                "name": payload["name"],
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
