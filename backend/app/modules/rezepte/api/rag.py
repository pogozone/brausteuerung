"""Stellt Status und Testsuche des Rezeptindex bereit."""
from flask import Blueprint, request
from backend.database import db
from ..infrastructure.persistence.models import RecipeIndexJob, RecipeVersion
from ..application.rag import search

rag_api = Blueprint('rag_api', __name__, url_prefix='/rag')


@rag_api.get('/status')
def status():
    """Zeigt Warteschlange und nicht vorgemerkte Versionen an."""
    jobs = db.session.scalar(db.select(db.func.count()).select_from(RecipeIndexJob))
    pending = db.session.scalar(db.select(db.func.count()).select_from(RecipeIndexJob)
                                .where(RecipeIndexJob.revision > RecipeIndexJob.processed_revision))
    versions = db.session.scalar(db.select(db.func.count()).select_from(RecipeVersion))
    return {'versions': versions, 'queued': jobs, 'pending': pending, 'missing': versions - jobs}


@rag_api.post('/search')
def test_search():
    """Sucht Vergleichsrezepte für eine kurze Testfrage."""
    data = request.get_json(silent=True) or {}
    query = data.get('query')
    if not isinstance(query, str) or not query.strip():
        return {'error': 'Suchtext fehlt.'}, 400
    try:
        return {'matches': search(query.strip())}
    except Exception as error:
        return {'error': f'Rezeptsuche fehlgeschlagen: {error}'}, 503


@rag_api.post('/enqueue')
def enqueue():
    """Stellt höchstens 500 bisher fehlende Versionen je Aufruf bereit."""
    ids = db.session.scalars(db.select(RecipeVersion.id).outerjoin(RecipeIndexJob)
                             .where(RecipeIndexJob.version_id.is_(None))
                             .order_by(RecipeVersion.id).limit(500)).all()
    db.session.add_all(RecipeIndexJob(version_id=version_id, revision=1, processed_revision=0) for version_id in ids)
    db.session.commit()
    return {'queued': len(ids), 'more': len(ids) == 500}
