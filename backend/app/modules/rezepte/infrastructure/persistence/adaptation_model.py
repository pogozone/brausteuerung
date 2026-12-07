"""Speichert geprüfte Anpassungsentwürfe getrennt vom Originalrezept."""
from backend.database import db
from backend.app.modules.hardware.infrastructure.persistence.models import ReadableJSON


class RecipeAdaptation(db.Model):
    """Verbindet Rezeptversion, Anlage und bearbeitbaren Berechnungsstand."""
    __tablename__ = "recipe_adaptations"
    id = db.Column(db.Integer, primary_key=True)
    recipe_version_id = db.Column(db.Integer, db.ForeignKey("recipe_versions.id"), nullable=False)
    system_id = db.Column(db.Integer, db.ForeignKey("brewing_systems.id"), nullable=False)
    data = db.Column(ReadableJSON(), nullable=False)
