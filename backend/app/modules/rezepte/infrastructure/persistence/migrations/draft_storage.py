from ..models import RecipeDraft


def migrate(engine):
    """Ergänzt die Entwurfstabelle. Bestehende Versionen behalten ihre Daten."""
    RecipeDraft.__table__.create(engine, checkfirst=True)
