from decimal import Decimal, InvalidOperation

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.database import db
from backend.app.modules.rezepte.infrastructure.persistence.models import (
    Recipe,
    RecipeIngredient,
    RecipeStep,
    IngredientAddition,
)


class RecipeService:
    @staticmethod
    def update(recipe_id, data):
        if not isinstance(data, dict):
            return {"error": "Ein JSON-Objekt wird erwartet."}, 400

        recipe = db.session.get(Recipe, recipe_id)

        if recipe is None:
            return {"error": "Rezept nicht gefunden."}, 404

        version = max(
            recipe.versions,
            key=lambda item: item.version_number,
            default=None,
        )

        if version is None:
            return {"error": "Das Rezept besitzt keine Version."}, 409

        if version.status != "draft":
            return {
                "error": "Die neueste Rezeptversion ist bereits freigegeben."
            }, 409

        if not isinstance(data.get("ingredients"), list):
            return {"error": "Die Zutatenliste fehlt oder ist ungültig."}, 400

        if not isinstance(data.get("steps"), list):
            return {"error": "Die Schrittliste fehlt oder ist ungültig."}, 400

        try:
            name = RecipeService._text(data, "name", required=True, limit=200)
            version_name = RecipeService._text(data, "version_name", limit=200)

            fields = {
                "description": RecipeService._text(data, "description"),
                "beer_style": RecipeService._text(data, "beer_style", limit=100),
                "author_name": RecipeService._text(data, "author_name", limit=200),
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
            version.steps.clear()
            version.ingredients.clear()
            db.session.flush()

            recipe.name = name

            if version_name:
                version.name = version_name

            for field, value in fields.items():
                setattr(version, field, value)

            version.ingredients.extend(ingredients.values())
            version.steps.extend(steps)

            from .rag import queue
            queue(version)
            db.session.commit()

        except IntegrityError:
            db.session.rollback()

            duplicate = db.session.scalar(
                db.select(Recipe).where(
                    Recipe.name == name,
                    Recipe.id != recipe_id,
                )
            )

            if duplicate is not None:
                return {
                    "error": {
                        "code": "RECIPE_NAME_EXISTS",
                        "field": "name",
                        "message": (
                            f'Ein Rezept mit dem Namen "{name}" existiert bereits.'
                        ),
                    }
                }, 409

            return {
                "error": "Die Rezeptdaten verletzen eine Datenbankregel."
            }, 400

        except SQLAlchemyError:
            db.session.rollback()
            raise

        return {
            "message": "Rezept aktualisiert",
            "recipe_id": recipe.id,
            "version_id": version.id,
            "name": recipe.name,
            "version_name": version.name,
        }, 200

    @staticmethod
    def _ingredients(items):
        ingredients = {}
        positions = set()

        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Jede Zutat muss ein JSON-Objekt sein.")

            position = RecipeService._position(item, positions)
            unit = RecipeService._text(item, "unit", required=True)

            if unit not in {"kg", "g", "l", "ml", "piece"}:
                raise ValueError(f"Unzulässige Einheit: {unit}.")

            ingredients[position] = RecipeIngredient(
                position=position,
                ingredient_type=RecipeService._text(
                    item, "ingredient_type", required=True, limit=30
                ),
                name=RecipeService._text(
                    item, "name", required=True, limit=200
                ),
                amount=RecipeService._decimal(
                    item, "amount", required=True, positive=True
                ),
                unit=unit,
                alpha_acid_percent=RecipeService._decimal(
                    item, "alpha_acid_percent", minimum=0, maximum=100
                ),
                notes=RecipeService._text(item, "notes"),
            )

        return ingredients

    @staticmethod
    def _steps(items, ingredients):
        steps = []
        positions = set()
        used_amounts = {
            position: Decimal("0")
            for position in ingredients
        }

        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Jeder Schritt muss ein JSON-Objekt sein.")

            position = RecipeService._position(item, positions)
            completion_type = item.get("completion_type", "manual")

            if completion_type not in {"manual", "duration", "measurement"}:
                raise ValueError("Unzulässige Abschlussbedingung.")

            duration = RecipeService._decimal(
                item, "duration_minutes", minimum=0
            )

            if completion_type == "duration" and duration is None:
                raise ValueError(
                    "Ein zeitgesteuerter Schritt benötigt eine Dauer."
                )

            step = RecipeStep(
                position=position,
                name=RecipeService._text(
                    item, "name", required=True, limit=200
                ),
                step_type=RecipeService._text(
                    item, "step_type", required=True, limit=30
                ),
                temperature_c=RecipeService._decimal(item, "temperature_c"),
                duration_minutes=duration,
                completion_type=completion_type,
                completion_note=RecipeService._text(item, "completion_note"),
                instructions=RecipeService._text(item, "instructions"),
            )

            additions = item.get("additions", [])

            if not isinstance(additions, list):
                raise ValueError("Zugaben müssen als Liste vorliegen.")

            addition_positions = set()

            for addition in additions:
                if not isinstance(addition, dict):
                    raise ValueError("Jede Zugabe muss ein JSON-Objekt sein.")

                addition_position = RecipeService._position(
                    addition, addition_positions
                )
                ingredient_position = addition.get("ingredient_position")

                if (
                    type(ingredient_position) is not int
                    or ingredient_position not in ingredients
                ):
                    raise ValueError(
                        "Eine Zugabe verweist auf eine unbekannte Zutat."
                    )

                ingredient = ingredients[ingredient_position]
                amount = RecipeService._decimal(
                    addition, "amount", required=True, positive=True
                )
                after = RecipeService._decimal(
                    addition, "addition_after_minutes", minimum=0
                )

                if (
                    after is not None
                    and duration is not None
                    and after > duration
                ):
                    raise ValueError(
                        "Eine Zugabe liegt nach dem Ende ihres Schrittes."
                    )

                used_amounts[ingredient_position] += amount

                if used_amounts[ingredient_position] > ingredient.amount:
                    raise ValueError(
                        f"Die Zugaben für {ingredient.name} "
                        "überschreiten die Gesamtmenge."
                    )

                step.additions.append(
                    IngredientAddition(
                        position=addition_position,
                        ingredient=ingredient,
                        amount=amount,
                        addition_after_minutes=after,
                        notes=RecipeService._text(addition, "notes"),
                    )
                )

            steps.append(step)

        return steps

    @staticmethod
    def _text(data, key, required=False, limit=None):
        value = data.get(key)

        if value is None and not required:
            return None

        if not isinstance(value, str):
            raise ValueError(f"{key}: Ein Text wird erwartet.")

        value = value.strip()

        if required and not value:
            raise ValueError(f"{key}: Eine Angabe ist erforderlich.")

        if limit is not None and len(value) > limit:
            raise ValueError(f"{key}: Höchstens {limit} Zeichen erlaubt.")

        return value

    @staticmethod
    def _decimal(
        data,
        key,
        required=False,
        positive=False,
        minimum=None,
        maximum=None,
    ):
        raw = data.get(key)

        if raw is None or raw == "":
            if required:
                raise ValueError(f"{key}: Eine Zahl ist erforderlich.")
            return None

        try:
            value = Decimal(str(raw))
        except InvalidOperation:
            raise ValueError(f"{key}: Ungültige Zahl.") from None

        if not value.is_finite():
            raise ValueError(f"{key}: Ungültige Zahl.")

        if positive and value <= 0:
            raise ValueError(f"{key}: Muss größer als null sein.")

        if minimum is not None and value < minimum:
            raise ValueError(f"{key}: Muss mindestens {minimum} sein.")

        if maximum is not None and value > maximum:
            raise ValueError(f"{key}: Darf höchstens {maximum} sein.")

        return value

    @staticmethod
    def _position(data, seen):
        value = data.get("position")

        if type(value) is not int or value < 1:
            raise ValueError("position: Eine positive ganze Zahl wird erwartet.")

        if value in seen:
            raise ValueError(f"Die Position {value} kommt mehrfach vor.")

        seen.add(value)
        return value