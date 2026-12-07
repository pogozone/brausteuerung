"""Indexiert Rezeptversionen in Qdrant und sucht passende Vorlagen."""

import os

import requests
from sqlalchemy.orm import selectinload

from backend.app.core.ai_config import endpoint
from backend.app.core.ai_http import request_ai
from backend.database import db
from ..infrastructure.persistence.models import RecipeIndexJob, RecipeVersion


def settings():
    """Liest die konfigurierten Endpunkte und das Embeddingmodell."""
    return (
        os.getenv('QDRANT_URL', 'http://localhost:6333').rstrip('/'),
        os.getenv('RAG_COLLECTION', 'recipe_versions'),
        endpoint('embedding').model,
    )


def document(version):
    """Verdichtet ein Rezept einschließlich Wasser, Zutaten und Brauschritten."""
    values = [
        ('Rezept', version.recipe.name),
        ('Version', version.name),
        ('Stil', version.beer_style),
        ('Beschreibung', version.description),
        ('Hauptguss l', version.mash_water_l),
        ('Nachguss l', version.sparge_water_l),
        ('Stammwürze °P', version.target_original_extract_plato),
        ('IBU', version.target_bitterness_ibu),
        ('EBC', version.target_color_ebc),
    ]
    lines = [f'{key}: {value}' for key, value in values if value is not None]
    lines += [
        f'Zutat: {item.name}, {item.amount} {item.unit}, {item.ingredient_type}'
        for item in version.ingredients
    ]
    lines += [
        f'Schritt: {step.name}, {step.temperature_c or ""} °C, '
        f'{step.duration_minutes or ""} min, {step.instructions or ""}'
        for step in version.steps
    ]
    return '\n'.join(lines)[:16000]


def embedding(text):
    """Erzeugt einen Vektor über die konfigurierte Embedding-API."""
    response = request_ai(
        'embedding',
        module='rezepte',
        operation='embedding',
        payload={'input': text},
        timeout=45,
    )
    return response.json()['data'][0]['embedding']


def qdrant(method, path, payload=None):
    """Ruft Qdrant mit begrenzter Wartezeit und optionalem API-Schlüssel auf."""
    base, _, _ = settings()
    key = os.getenv('QDRANT_API_KEY')
    response = requests.request(
        method,
        base + path,
        json=payload,
        headers={'api-key': key} if key else {},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def ensure_collection(dimension):
    """Legt eine Cosine-Collection an und verhindert inkompatible Vektormaße."""
    _, collection, _ = settings()
    try:
        existing = qdrant(
            'GET', f'/collections/{collection}'
        )['result']['config']['params']['vectors']
    except requests.HTTPError as error:
        if error.response is None or error.response.status_code != 404:
            raise
        qdrant(
            'PUT',
            f'/collections/{collection}',
            {'vectors': {'size': dimension, 'distance': 'Cosine'}},
        )
        return

    if existing.get('size') != dimension:
        raise ValueError(
            'Embeddingmodell und Qdrant-Collection haben unterschiedliche '
            'Vektormaße. Neue Collection konfigurieren und neu indexieren.'
        )


def queue(version):
    """Markiert eine Version in derselben Transaktion wie ihre Rezeptänderung."""
    job = db.session.get(RecipeIndexJob, version.id)
    if job is None:
        db.session.add(
            RecipeIndexJob(
                version_id=version.id,
                revision=1,
                processed_revision=0,
            )
        )
    else:
        job.revision += 1


def index_batch(limit=32):
    """Verarbeitet einen begrenzten Stapel und lässt Fehler zum erneuten Versuch stehen."""
    jobs = db.session.scalars(
        db.select(RecipeIndexJob)
        .where(
            RecipeIndexJob.revision > RecipeIndexJob.processed_revision
        )
        .order_by(RecipeIndexJob.version_id)
        .limit(limit)
    ).all()

    _, collection, _ = settings()

    for job in jobs:
        revision = job.revision
        version = db.session.scalar(
            db.select(RecipeVersion)
            .options(
                selectinload(RecipeVersion.recipe),
                selectinload(RecipeVersion.ingredients),
                selectinload(RecipeVersion.steps),
            )
            .where(RecipeVersion.id == job.version_id)
        )

        if version and not version.recipe.archived:
            vector = embedding(document(version))
            ensure_collection(len(vector))
            qdrant(
                'PUT',
                f'/collections/{collection}/points?wait=true',
                {
                    'points': [{
                        'id': version.id,
                        'vector': vector,
                        'payload': {
                            'recipe_id': version.recipe_id,
                            'version_number': version.version_number,
                        },
                    }],
                },
            )
        else:
            try:
                qdrant(
                    'POST',
                    f'/collections/{collection}/points/delete?wait=true',
                    {'points': [job.version_id]},
                )
            except requests.HTTPError as error:
                if error.response is None or error.response.status_code != 404:
                    raise

        db.session.query(RecipeIndexJob).filter_by(
            version_id=job.version_id,
            revision=revision,
        ).update(
            {'processed_revision': revision},
            synchronize_session=False,
        )
        db.session.commit()

    return len(jobs)


def search(text, limit=5):
    """Findet Vektortreffer und lädt aktuelle Rezeptdaten aus der SQL-Datenbank."""
    vector = embedding(text[:8000])
    ensure_collection(len(vector))
    _, collection, _ = settings()

    hits = qdrant(
        'POST',
        f'/collections/{collection}/points/query',
        {
            'query': vector,
            'limit': limit * 2,
            'with_payload': False,
        },
    )['result']['points']

    ids = [hit['id'] for hit in hits]
    versions = db.session.scalars(
        db.select(RecipeVersion)
        .options(
            selectinload(RecipeVersion.recipe),
            selectinload(RecipeVersion.ingredients),
            selectinload(RecipeVersion.steps),
        )
        .where(RecipeVersion.id.in_(ids))
    ).all()

    known = {
        version.id: version
        for version in versions
        if not version.recipe.archived
    }

    return [
        {
            'recipe_id': known[hit['id']].recipe_id,
            'version_id': hit['id'],
            'name': known[hit['id']].recipe.name,
            'version': known[hit['id']].version_number,
            'score': round(hit['score'], 3),
            'text': document(known[hit['id']])[:6000],
        }
        for hit in hits
        if hit['id'] in known
    ][:limit]