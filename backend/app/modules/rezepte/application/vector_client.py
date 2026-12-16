"""Zugriff auf Embeddings und Qdrant für beide Suchindizes."""

import os

import requests

from backend.app.core.ai_config import endpoint
from backend.app.core.ai_http import request_ai
from backend.app.core.tracing import span


def settings(collection: str | None = None) -> tuple[str, str, str]:
    """Liest die konfigurierten Endpunkte und das Embeddingmodell."""
    return (
        os.getenv("QDRANT_URL", "http://localhost:6333").rstrip("/"),
        collection or os.getenv("RAG_COLLECTION", "recipe_versions"),
        endpoint("embedding").model,
    )


def embedding(text: str) -> list[float]:
    """Erzeugt einen Vektor über die konfigurierte Embedding-API."""
    with span("rag.embedding", {"input_chars": len(text)}):
        response = request_ai(
            "embedding",
            module="rezepte",
            operation="embedding",
            payload={"input": text},
            timeout=45,
        )
        return response.json()["data"][0]["embedding"]


def qdrant(method: str, path: str, payload: dict | None = None, collection: str | None = None) -> dict:
    """Ruft Qdrant mit begrenzter Wartezeit und optionalem API-Schlüssel auf."""
    base, _, _ = settings(collection)
    key = os.getenv("QDRANT_API_KEY")
    with span(
        "rag.qdrant",
        {
            "method": method,
            "collection": collection or os.getenv("RAG_COLLECTION", "recipe_versions"),
            "point_count": len((payload or {}).get("points", [])),
        },
    ):
        response = requests.request(
            method,
            base + path,
            json=payload,
            headers={"api-key": key} if key else {},
            timeout=30,
        )
        response.raise_for_status()
        return response.json()
