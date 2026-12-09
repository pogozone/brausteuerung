"""Stellt Status und Testsuche des Rezeptindex bereit."""
from flask import Blueprint, request
from backend.database import db
from ..infrastructure.persistence.models import RecipeIndexJob, RecipeVersion
from backend.app.modules.hardware.infrastructure.persistence.models import (
    BrewingSystem, HardwareIndexJob,
)
from ..application.rag import search, search_hardware
from backend.app.core.tracing import Trace, span

rag_api = Blueprint('rag_api', __name__, url_prefix='/rag')


@rag_api.get('/status')
def status():
    """Zeigt Warteschlange und nicht vorgemerkte Versionen an."""
    jobs = db.session.scalar(db.select(db.func.count()).select_from(RecipeIndexJob))
    pending = db.session.scalar(db.select(db.func.count()).select_from(RecipeIndexJob)
                                .where(RecipeIndexJob.revision > RecipeIndexJob.processed_revision))
    versions = db.session.scalar(db.select(db.func.count()).select_from(RecipeVersion))
    systems = db.session.scalar(db.select(db.func.count()).select_from(BrewingSystem))
    hardware_jobs = db.session.scalar(db.select(db.func.count()).select_from(HardwareIndexJob))
    hardware_pending = db.session.scalar(db.select(db.func.count()).select_from(HardwareIndexJob)
                                         .where(HardwareIndexJob.revision > HardwareIndexJob.processed_revision))
    return {
        'versions': versions, 'queued': jobs, 'pending': pending, 'missing': versions - jobs,
        'hardware_systems': systems, 'hardware_queued': hardware_jobs,
        'hardware_pending': hardware_pending, 'hardware_missing': max(0, systems - hardware_jobs),
    }


@rag_api.post('/search')
def test_search():
    """Sucht Vergleichsrezepte für eine kurze Testfrage."""
    data = request.get_json(silent=True) or {}
    query = data.get('query')
    if not isinstance(query, str) or not query.strip():
        return {'error': 'Suchtext fehlt.'}, 400
    trace = Trace("recipe_rag_search_request", {"query_length": len(query.strip())})
    try:
        with trace.activate():
            with span("rag.search.input", {"query_length": len(query.strip())}):
                matches = search(query.strip())
                hardware_matches = search_hardware(query.strip())
        trace.finish("success")
        return {'matches': matches, 'hardware_matches': hardware_matches}
    except Exception as error:
        trace.finish("failed", type(error).__name__)
        return {'error': f'Rezeptsuche fehlgeschlagen: {error}'}, 503


@rag_api.post('/enqueue')
def enqueue():
    """Stellt höchstens 500 bisher fehlende Versionen je Aufruf bereit."""
    ids = db.session.scalars(db.select(RecipeVersion.id).outerjoin(RecipeIndexJob)
                             .where(RecipeIndexJob.version_id.is_(None))
                             .order_by(RecipeVersion.id).limit(500)).all()
    db.session.add_all(RecipeIndexJob(version_id=version_id, revision=1, processed_revision=0) for version_id in ids)
    system_ids = db.session.scalars(db.select(BrewingSystem.id).outerjoin(
        HardwareIndexJob, BrewingSystem.id == HardwareIndexJob.system_id)
                                    .where(HardwareIndexJob.system_id.is_(None))
                                    .order_by(BrewingSystem.id).limit(500)).all()
    db.session.add_all(HardwareIndexJob(system_id=system_id, revision=1, processed_revision=0)
                       for system_id in system_ids)
    db.session.commit()
    return {
        'queued': len(ids), 'more': len(ids) == 500,
        'hardware_queued': len(system_ids), 'hardware_more': len(system_ids) == 500,
    }
