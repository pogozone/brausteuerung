"""Indexiert Rezeptversionen in Qdrant und sucht passende Vorlagen."""

import os
from uuid import NAMESPACE_URL, uuid5

import requests
from sqlalchemy.orm import selectinload

from backend.app.core.tracing import Trace, span, traced_action
from backend.app.modules.hardware.application.persistence import (
    queue_hardware as queue_hardware,
)
from backend.app.modules.hardware.application.search_documents import hardware_document
from backend.app.modules.hardware.application.search_documents import (
    hardware_inventory_context as hardware_inventory_context,
)
from backend.app.modules.hardware.infrastructure.persistence.models import (
    BrewingSystem,
    HardwareIndexJob,
)
from backend.database import db

from ..infrastructure.persistence.models import RecipeIndexJob, RecipeVersion
from .recipe_document import document
from .vector_client import embedding, qdrant, settings


def _run_index_job(feature, attributes, operation, *args):
    """Erfasst jeden Indexauftrag in einem eigenen Trace."""
    trace = Trace(feature, attributes)
    try:
        with trace.activate():
            with trace.span(f"{feature}.job", attributes):
                result = operation(*args)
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
        existing = qdrant("GET", f"/collections/{collection}", collection=collection)["result"][
            "config"
        ]["params"]["vectors"]
    except requests.HTTPError as error:
        if error.response is None or error.response.status_code != 404:
            raise
        qdrant(
            "PUT",
            f"/collections/{collection}",
            {"vectors": {"size": dimension, "distance": "Cosine"}},
            collection=collection,
        )
        return

    if existing.get("size") != dimension:
        raise ValueError(
            "Embeddingmodell und Qdrant-Collection haben unterschiedliche "
            "Vektormaße. Neue Collection konfigurieren und neu indexieren."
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


def _process_recipe_job(version_id: int, revision: int) -> None:
    with span("index.recipe.configuration"):
        _, collection, _ = settings()
    with span("index.recipe.load_sql", {"version_ids": [version_id]}):
        version = db.session.scalar(
            db.select(RecipeVersion)
            .options(
                selectinload(RecipeVersion.recipe),
                selectinload(RecipeVersion.ingredients),
                selectinload(RecipeVersion.steps),
            )
            .where(RecipeVersion.id == version_id)
        )
    if version and not version.recipe.archived:
        with span("index.recipe.document", {"version_ids": [version_id]}):
            content = document(version)
        with span("index.recipe.embedding", {"input_chars": len(content)}):
            vector = embedding(content)
        ensure_collection(len(vector))
        qdrant(
            "PUT",
            f"/collections/{collection}/points?wait=true",
            {
                "points": [
                    {
                        "id": version.id,
                        "vector": vector,
                        "payload": {
                            "recipe_id": version.recipe_id,
                            "version_number": version.version_number,
                        },
                    }
                ],
            },
        )
    else:
        try:
            qdrant(
                "POST",
                f"/collections/{collection}/points/delete?wait=true",
                {"points": [version_id]},
            )
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code != 404:
                raise

    with span("index.recipe.commit", {"version_ids": [version_id]}):
        db.session.query(RecipeIndexJob).filter_by(
            version_id=version_id,
            revision=revision,
        ).update(
            {"processed_revision": revision},
            synchronize_session=False,
        )
        db.session.commit()


def index_batch(limit=32):
    """Verarbeitet einen begrenzten Stapel und lässt Fehler zum erneuten Versuch stehen."""
    jobs = db.session.scalars(
        db.select(RecipeIndexJob)
        .where(RecipeIndexJob.revision > RecipeIndexJob.processed_revision)
        .order_by(RecipeIndexJob.version_id)
        .limit(limit)
    ).all()

    for job in jobs:
        revision = job.revision
        _run_index_job(
            "recipe_index",
            {
                "version_ids": [job.version_id],
                "revision": revision,
            },
            _process_recipe_job,
            job.version_id,
            revision,
        )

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
            "POST",
            f"/collections/{collection}/points/query",
            {
                "query": vector,
                "limit": limit * 2,
                "with_payload": False,
            },
        )["result"]["points"]
        with span(
            "rag.qdrant.results",
            {
                "hit_count": len(raw_hits),
                "recipe_ids": [hit["id"] for hit in raw_hits],
                "scores": [round(hit["score"], 6) for hit in raw_hits],
            },
        ):
            hits = raw_hits

        ids = [hit["id"] for hit in hits]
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
            known = {version.id: version for version in versions if not version.recipe.archived}

        with span(
            "rag.recipe_versions.filter",
            {
                "hit_count": len(hits),
                "filtered_count": len(known),
                "version_ids": list(known),
            },
        ):
            result = [
                {
                    "recipe_id": known[hit["id"]].recipe_id,
                    "version_id": hit["id"],
                    "name": known[hit["id"]].recipe.display_name,
                    "version": known[hit["id"]].version_number,
                    "score": round(hit["score"], 3),
                    "text": document(known[hit["id"]])[:6000],
                }
                for hit in hits
                if hit["id"] in known
            ][:limit]
        return result


def hardware_collection():
    """Liefert den separaten Indexnamen für Brauanlagen."""
    return os.getenv("HARDWARE_RAG_COLLECTION", "hardware_assets")


def _process_hardware_job(system_id: int, revision: int, collection: str) -> None:
    with span("index.hardware.load_sql", {"version_ids": [system_id]}):
        system = db.session.scalar(
            db.select(BrewingSystem)
            .options(
                selectinload(BrewingSystem.components),
                selectinload(BrewingSystem.documents),
                selectinload(BrewingSystem.equipment_profile),
            )
            .where(BrewingSystem.id == system_id)
        )
    point_id = str(uuid5(NAMESPACE_URL, f"brausteuerung:hardware:{system_id}"))
    if system is None:
        try:
            qdrant(
                "POST",
                f"/collections/{collection}/points/delete?wait=true",
                {"points": [point_id]},
                collection=collection,
            )
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code != 404:
                raise
    else:
        with span("index.hardware.document", {"version_ids": [system_id]}):
            content = hardware_document(system)
        with span("index.hardware.embedding", {"input_chars": len(content)}):
            vector = embedding(content)
        ensure_collection(len(vector), collection)
        qdrant(
            "PUT",
            f"/collections/{collection}/points?wait=true",
            {
                "points": [
                    {
                        "id": point_id,
                        "vector": vector,
                        "payload": {
                            "system_id": system.id,
                            "name": system.name,
                            "text": content,
                        },
                    }
                ]
            },
            collection=collection,
        )

    with span("index.hardware.commit", {"version_ids": [system_id]}):
        db.session.query(HardwareIndexJob).filter_by(
            system_id=system_id,
            revision=revision,
        ).update({"processed_revision": revision}, synchronize_session=False)
        db.session.commit()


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
        _run_index_job(
            "hardware_index",
            {
                "version_ids": [job.system_id],
                "revision": revision,
            },
            _process_hardware_job,
            job.system_id,
            revision,
            collection,
        )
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
            "POST",
            f"/collections/{collection}/points/query",
            {"query": vector, "limit": limit, "with_payload": True},
            collection=collection,
        )["result"]["points"]
        with span(
            "rag.hardware_qdrant.results",
            {
                "hit_count": len(hits),
                "recipe_ids": [
                    hit.get("payload", {}).get("system_id")
                    for hit in hits
                    if isinstance(hit.get("payload"), dict)
                ],
                "scores": [round(hit["score"], 6) for hit in hits],
            },
        ):
            return [
                {
                    "system_id": hit["payload"]["system_id"],
                    "name": hit["payload"]["name"],
                    "score": round(hit["score"], 3),
                    "text": hit["payload"]["text"],
                }
                for hit in hits
                if isinstance(hit.get("payload"), dict)
            ]
