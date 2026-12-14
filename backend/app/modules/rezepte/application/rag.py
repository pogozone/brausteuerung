"""Indexiert Rezeptversionen in Qdrant und sucht passende Vorlagen."""

import json
import os
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import requests
from flask import current_app
from pypdf import PdfReader
from sqlalchemy.orm import selectinload

from backend.app.core.ai_config import endpoint
from backend.app.core.ai_http import request_ai
from backend.app.core.tracing import Trace, span, traced_action
from backend.database import db
from ..infrastructure.persistence.models import RecipeIndexJob, RecipeVersion
from backend.app.modules.hardware.infrastructure.persistence.models import (
    BrewingSystem, HardwareIndexJob,
)


def settings(collection=None):
    """Liest die konfigurierten Endpunkte und das Embeddingmodell."""
    return (
        os.getenv('QDRANT_URL', 'http://localhost:6333').rstrip('/'),
        collection or os.getenv('RAG_COLLECTION', 'recipe_versions'),
        endpoint('embedding').model,
    )


def document(version):
    """Verdichtet ein Rezept einschließlich Wasser, Zutaten und Brauschritten."""
    if version.draft is not None:
        return json.dumps(version.draft.payload, ensure_ascii=False)[:16000]
    values = [
        ('Rezept', version.recipe.display_name),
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
    with span("rag.embedding", {"input_chars": len(text)}):
        response = request_ai(
            'embedding',
            module='rezepte',
            operation='embedding',
            payload={'input': text},
            timeout=45,
        )
        return response.json()['data'][0]['embedding']


def qdrant(method, path, payload=None, collection=None):
    """Ruft Qdrant mit begrenzter Wartezeit und optionalem API-Schlüssel auf."""
    base, _, _ = settings(collection)
    key = os.getenv('QDRANT_API_KEY')
    with span("rag.qdrant", {
        "method": method,
        "collection": collection or os.getenv('RAG_COLLECTION', 'recipe_versions'),
        "point_count": len((payload or {}).get("points", [])),
    }):
        response = requests.request(
            method,
            base + path,
            json=payload,
            headers={'api-key': key} if key else {},
            timeout=30,
        )
        response.raise_for_status()
        return response.json()


def _run_index_job(feature, attributes, operation):
    """Gives every background indexing job an independent durable trace."""
    trace = Trace(feature, attributes)
    try:
        with trace.activate():
            with trace.span(f"{feature}.job", attributes):
                result = operation()
    except Exception as error:
        db.session.rollback()
        trace.finish("failed", type(error).__name__)
        raise
    trace.finish("success")
    return result


def ensure_collection(dimension, collection=None):
    """Legt eine Cosine-Collection an und verhindert inkompatible Vektormaße."""
    _, collection, _ = settings(collection)
    try:
        existing = qdrant(
            'GET', f'/collections/{collection}', collection=collection
        )['result']['config']['params']['vectors']
    except requests.HTTPError as error:
        if error.response is None or error.response.status_code != 404:
            raise
        qdrant(
            'PUT',
            f'/collections/{collection}',
            {'vectors': {'size': dimension, 'distance': 'Cosine'}},
            collection=collection,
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

    for job in jobs:
        revision = job.revision
        def process_recipe_job():
            with span("index.recipe.configuration"):
                _, collection, _ = settings()
            with span("index.recipe.load_sql", {"version_ids": [job.version_id]}):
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
                with span("index.recipe.document", {"version_ids": [job.version_id]}):
                    content = document(version)
                with span("index.recipe.embedding", {"input_chars": len(content)}):
                    vector = embedding(content)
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

            with span("index.recipe.commit", {"version_ids": [job.version_id]}):
                db.session.query(RecipeIndexJob).filter_by(
                    version_id=job.version_id,
                    revision=revision,
                ).update(
                    {'processed_revision': revision},
                    synchronize_session=False,
                )
                db.session.commit()

        _run_index_job("recipe_index", {
            "version_ids": [job.version_id], "revision": revision,
        }, process_recipe_job)

    return len(jobs)


def search(text, limit=5):
    """Findet Vektortreffer und lädt aktuelle Rezeptdaten aus der SQL-Datenbank."""
    with traced_action("recipe_rag_search", {"query_length": len(text)}):
        with span("rag.search.input", {"query_length": len(text)}):
            query = text[:8000]
        with span("rag.query_embedding", {"input_chars": len(query)}):
            vector = embedding(query)
        ensure_collection(len(vector))
        _, collection, _ = settings()
        raw_hits = qdrant(
            'POST',
            f'/collections/{collection}/points/query',
            {
                'query': vector,
                'limit': limit * 2,
                'with_payload': False,
            },
        )['result']['points']
        with span("rag.qdrant.results", {
            "hit_count": len(raw_hits),
            "recipe_ids": [hit["id"] for hit in raw_hits],
            "scores": [round(hit["score"], 6) for hit in raw_hits],
        }):
            hits = raw_hits

        ids = [hit['id'] for hit in hits]
        with span("rag.recipe_versions.load_sql", {"version_ids": ids}):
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

        with span("rag.recipe_versions.filter", {
            "hit_count": len(hits), "filtered_count": len(known),
            "version_ids": list(known),
        }):
            result = [
                {
                    'recipe_id': known[hit['id']].recipe_id,
                    'version_id': hit['id'],
                    'name': known[hit['id']].recipe.display_name,
                    'version': known[hit['id']].version_number,
                    'score': round(hit['score'], 3),
                    'text': document(known[hit['id']])[:6000],
                }
                for hit in hits
                if hit['id'] in known
            ][:limit]
        return result


def hardware_collection():
    """Liefert den separaten Indexnamen für Brauanlagen."""
    return os.getenv('HARDWARE_RAG_COLLECTION', 'hardware_assets')


def queue_hardware(system_id):
    """Markiert eine Anlage nach Änderungen zur erneuten Indexierung."""
    job = db.session.get(HardwareIndexJob, system_id)
    if job is None:
        db.session.add(HardwareIndexJob(system_id=system_id, revision=1, processed_revision=0))
    else:
        job.revision += 1


def hardware_document(system):
    """Verdichtet Anlagen-, Profil-, Komponenten- und PDF-Text für die Suche."""
    parts = [
        f"Brauanlage: {system.name}",
        f"Hersteller: {system.manufacturer}" if system.manufacturer else "",
        f"Modell: {system.model}" if system.model else "",
        f"Beschreibung: {system.description}" if system.description else "",
        f"Spezifikationen: {json.dumps(system.specifications or {}, ensure_ascii=False, default=str)}",
    ]
    if system.sources:
        parts.append(f"Quellen: {json.dumps(system.sources, ensure_ascii=False)}")
    profile = system.equipment_profile
    if profile:
        values = {
            key: str(getattr(profile, key))
            for key in ("efficiency_percent", "max_mash_l", "max_kettle_l", "max_brewing_water_l",
                        "boiloff_l_per_hour", "trub_loss_l", "mash_loss_l")
            if getattr(profile, key) is not None
        }
        parts.append(f"Anlagenprofil: {json.dumps(values, ensure_ascii=False)}")

    for component in system.components:
        values = {
            key: value for key, value in (
                ("Name", component.name), ("Typ", component.kind),
                ("Hersteller", component.manufacturer), ("Modell", component.model),
                ("Beschreibung", component.description),
            ) if value
        }
        if component.specifications:
            values["Spezifikationen"] = component.specifications
        parts.append("Komponente: " + json.dumps(values, ensure_ascii=False, default=str))

    directory = Path(os.getenv(
        "HARDWARE_DOCUMENT_DIR",
        str(Path(current_app.instance_path) / "hardware_documents"),
    ))
    for document in system.documents:
        if document.mime_type != "application/pdf":
            continue
        reader = PdfReader(os.path.join(directory, document.storage_name))
        extracted = " ".join(page.extract_text() or "" for page in reader.pages[:40])
        if extracted.strip():
            parts.append(f"PDF {document.filename}: {extracted[:6000]}")

    return "\n".join(part for part in parts if part)[:16000]


def hardware_inventory_context():
    """Liefert den vollständigen strukturierten Anlagenbestand als Chatkontext."""
    systems = db.session.scalars(
        db.select(BrewingSystem)
        .options(
            selectinload(BrewingSystem.components),
            selectinload(BrewingSystem.equipment_profile),
        )
        .order_by(BrewingSystem.name, BrewingSystem.id)
    ).all()
    if not systems:
        return "Aktueller vollständiger Hardwarebestand: keine Anlagen eingetragen."

    entries = ["Aktueller vollständiger Hardwarebestand:"]
    for system in systems:
        parts = [f"Anlage: {system.name}"]
        if system.manufacturer:
            parts.append(f"Hersteller: {system.manufacturer}")
        if system.model:
            parts.append(f"Modell: {system.model}")
        if system.description:
            parts.append(f"Beschreibung: {system.description}")
        if system.specifications:
            parts.append(
                f"Spezifikationen: {json.dumps(system.specifications, ensure_ascii=False, default=str)}"
            )
        profile = system.equipment_profile
        if profile:
            values = {
                key: str(getattr(profile, key))
                for key in ("efficiency_percent", "max_mash_l", "max_kettle_l", "max_brewing_water_l",
                            "boiloff_l_per_hour", "trub_loss_l", "mash_loss_l")
                if getattr(profile, key) is not None
            }
            if values:
                parts.append(f"Anlagenprofil: {json.dumps(values, ensure_ascii=False)}")
        for component in system.components:
            values = {
                key: value for key, value in (
                    ("Name", component.name), ("Typ", component.kind),
                    ("Hersteller", component.manufacturer), ("Modell", component.model),
                    ("Beschreibung", component.description),
                ) if value
            }
            if component.specifications:
                values["Spezifikationen"] = component.specifications
            parts.append(f"Komponente: {json.dumps(values, ensure_ascii=False, default=str)}")
        entries.append("\n".join(parts))
    return "\n\n".join(entries)


def hardware_index_batch(limit=16):
    """Indexiert ausstehende Brauanlagen und entfernt gelöschte Anlagenpunkte."""
    collection = hardware_collection()
    jobs = db.session.scalars(
        db.select(HardwareIndexJob)
        .where(HardwareIndexJob.revision > HardwareIndexJob.processed_revision)
        .order_by(HardwareIndexJob.system_id)
        .limit(limit)
    ).all()

    for job in jobs:
        revision = job.revision
        def process_hardware_job():
            with span("index.hardware.load_sql", {"version_ids": [job.system_id]}):
                system = db.session.scalar(
                    db.select(BrewingSystem)
                    .options(
                        selectinload(BrewingSystem.components),
                        selectinload(BrewingSystem.documents),
                        selectinload(BrewingSystem.equipment_profile),
                    )
                    .where(BrewingSystem.id == job.system_id)
                )
            point_id = str(uuid5(
                NAMESPACE_URL, f"brausteuerung:hardware:{job.system_id}"
            ))
            if system is None:
                try:
                    qdrant("POST", f"/collections/{collection}/points/delete?wait=true",
                           {"points": [point_id]}, collection=collection)
                except requests.HTTPError as error:
                    if error.response is None or error.response.status_code != 404:
                        raise
            else:
                with span("index.hardware.document", {"version_ids": [job.system_id]}):
                    content = hardware_document(system)
                with span("index.hardware.embedding", {"input_chars": len(content)}):
                    vector = embedding(content)
                ensure_collection(len(vector), collection)
                qdrant(
                    "PUT", f"/collections/{collection}/points?wait=true",
                    {"points": [{
                        "id": point_id,
                        "vector": vector,
                        "payload": {
                            "system_id": system.id,
                            "name": system.name,
                            "text": content,
                        },
                    }]},
                    collection=collection,
                )

            with span("index.hardware.commit", {"version_ids": [job.system_id]}):
                db.session.query(HardwareIndexJob).filter_by(
                    system_id=job.system_id, revision=revision,
                ).update({"processed_revision": revision}, synchronize_session=False)
                db.session.commit()

        _run_index_job("hardware_index", {
            "version_ids": [job.system_id], "revision": revision,
        }, process_hardware_job)
    return len(jobs)


def search_hardware(text, limit=5):
    """Findet Anlagen mit ähnlichem Equipment- und Dokumentkontext."""
    with traced_action("hardware_rag_search", {"query_length": len(text)}):
        with span("rag.hardware_indexed.load_sql"):
            indexed = db.session.scalar(
                db.select(HardwareIndexJob.system_id)
                .where(
                    HardwareIndexJob.revision == HardwareIndexJob.processed_revision,
                    HardwareIndexJob.processed_revision > 0,
                )
                .limit(1)
            )
        if indexed is None:
            return []
        collection = hardware_collection()
        with span("rag.query_embedding", {"input_chars": min(len(text), 8000)}):
            vector = embedding(text[:8000])
        ensure_collection(len(vector), collection)
        hits = qdrant(
            "POST", f"/collections/{collection}/points/query",
            {"query": vector, "limit": limit, "with_payload": True},
            collection=collection,
        )["result"]["points"]
        with span("rag.hardware_qdrant.results", {
            "hit_count": len(hits),
            "recipe_ids": [hit.get("payload", {}).get("system_id")
                           for hit in hits if isinstance(hit.get("payload"), dict)],
            "scores": [round(hit["score"], 6) for hit in hits],
        }):
            return [
                {
                    "system_id": hit["payload"]["system_id"],
                    "name": hit["payload"]["name"],
                    "score": round(hit["score"], 3),
                    "text": hit["payload"]["text"],
                }
                for hit in hits if isinstance(hit.get("payload"), dict)
            ]
