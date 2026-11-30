"""Liefert Kennzahlen der Anlagenverwaltung."""
from sqlalchemy import func
from backend.database import db
from .infrastructure.persistence.models import BrewingSystem, HardwareComponent


def get_statistics():
    """Zählt Brauanlagen und Komponenten."""
    return {
        "systems": db.session.scalar(db.select(func.count()).select_from(BrewingSystem)),
        "components": db.session.scalar(db.select(func.count()).select_from(HardwareComponent)),
    }
