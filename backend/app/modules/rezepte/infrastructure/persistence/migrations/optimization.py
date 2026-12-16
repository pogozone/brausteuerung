from ..adaptation_model import RecipeOptimization


def migrate(engine):
    """Ergänzt Herkunftsdaten, ohne bestehende Anpassungsentwürfe anzutasten."""
    RecipeOptimization.__table__.create(engine, checkfirst=True)
