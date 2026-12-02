"""API zum Suchen, Anlegen und Bearbeiten von Glossarbegriffen."""
from flask import Blueprint, request
from sqlalchemy.exc import IntegrityError
from backend.database import db

api = Blueprint('glossary_api', __name__, url_prefix='/api/v1/glossary')


class GlossaryEntry(db.Model):
    """Speichert genau einen Begriff und seine Beschreibung."""
    __tablename__ = 'glossary_entries'
    id = db.Column(db.Integer, primary_key=True)
    term = db.Column(db.String(200), nullable=False, unique=True)
    description = db.Column(db.Text, nullable=False)


def as_dict(entry):
    """Liefert die für das Frontend benötigten Felder."""
    return {'id': entry.id, 'term': entry.term, 'description': entry.description}


def values():
    """Prüft die Daten eines Eintrags."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError('Ein JSON-Objekt wird erwartet.')
    term, description = data.get('term'), data.get('description')
    if not isinstance(term, str) or not term.strip() or len(term.strip()) > 200:
        raise ValueError('Ein Begriff mit höchstens 200 Zeichen ist erforderlich.')
    if not isinstance(description, str) or not description.strip():
        raise ValueError('Eine Beschreibung ist erforderlich.')
    return term.strip(), description.strip()


@api.get('')
def list_entries():
    """Sucht nach Begriff oder Beschreibung und sortiert nach Begriff."""
    query = db.select(GlossaryEntry)
    search = request.args.get('q', '').strip()
    if search:
        pattern = f'%{search}%'
        query = query.where(db.or_(GlossaryEntry.term.ilike(pattern), GlossaryEntry.description.ilike(pattern)))
    entries = db.session.scalars(query.order_by(db.func.lower(GlossaryEntry.term), GlossaryEntry.term)).all()
    return {'entries': [as_dict(entry) for entry in entries]}


@api.post('')
def create_entry():
    """Legt einen geprüften Glossarbegriff an."""
    try:
        term, description = values()
        entry = GlossaryEntry(term=term, description=description)
        db.session.add(entry)
        db.session.commit()
        return as_dict(entry), 201
    except ValueError as exc:
        return {'error': str(exc)}, 400
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Dieser Begriff ist bereits vorhanden.'}, 409


@api.put('/<int:entry_id>')
def update_entry(entry_id):
    """Ändert einen vorhandenen Glossarbegriff."""
    entry = db.session.get(GlossaryEntry, entry_id)
    if entry is None:
        return {'error': 'Begriff nicht gefunden.'}, 404
    try:
        entry.term, entry.description = values()
        db.session.commit()
        return as_dict(entry)
    except ValueError as exc:
        return {'error': str(exc)}, 400
    except IntegrityError:
        db.session.rollback()
        return {'error': 'Dieser Begriff ist bereits vorhanden.'}, 409
