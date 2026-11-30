"""Liefert Rezeptkennzahlen ohne Modellzugriff durch fremde Module."""
from sqlalchemy import func
from backend.database import db
from .infrastructure.persistence.models import Recipe, RecipeVersion


def get_statistics():
    """Zählt alle Rezepte, archivierte Rezepte und gespeicherte Versionen."""
    return {
        "recipes": db.session.scalar(db.select(func.count()).select_from(Recipe)),
        "archived_recipes": db.session.scalar(db.select(func.count()).select_from(Recipe).where(Recipe.archived.is_(True))),
        "versions": db.session.scalar(db.select(func.count()).select_from(RecipeVersion)),
    }
