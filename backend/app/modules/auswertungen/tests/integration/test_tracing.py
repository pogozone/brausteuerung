"""Trace-Korrelation für Modellaufrufe, RAG und Streaming."""
import json

import requests

from backend.database import db
from backend.app.modules.auswertungen.models import AITrace, AITraceSpan, AIUsage
from backend.app.modules.auswertungen.monitoring import (
    list_alerts,
    save_threshold,
)
from backend.app.core import tracing
from backend.app.core.ai_http import request_ai
from backend.app.modules.rezepte.application import rag
from backend.app.modules.rezepte.infrastructure.persistence.models import RecipeIndexJob
from backend.app.modules.rezepte.api.system_messages import SystemMessage


def _json_response(response_factory, payload):
    return response_factory(payload)


def _stream_response(response_factory):
    lines = [
        {"id": "provider-call", "choices": [{"delta": {"content": "Antwort"}, "finish_reason": None}],
         "usage": {"prompt_tokens": 12, "completion_tokens": 3, "cost": 0.001}},
        {"choices": [{"delta": {}, "finish_reason": "stop"}]},
    ]
    raw = b"".join(
        b"data: " + json.dumps(line).encode() + b"\n\n" for line in lines
    ) + b"data: [DONE]\n\n"
    return response_factory(raw=raw, headers={"Content-Type": "text/event-stream"})


def _assert_complete_trace(trace_id):
    trace = db.session.get(AITrace, trace_id)
    spans = db.session.scalars(
        db.select(AITraceSpan).where(AITraceSpan.trace_id == trace_id)
    ).all()
    assert trace is not None and trace.ended_at is not None
    assert spans and all(item.ended_at is not None for item in spans)
    assert all(item.status != "pending" for item in spans)
    ids = {item.span_id for item in spans}
    assert all(item.parent_span_id is None or item.parent_span_id in ids for item in spans)
    assert all(item.trace_id == trace_id for item in spans)
    return trace, spans


def _configure_embedding(monkeypatch):
    monkeypatch.setenv("AI_OPENROUTER_EMBEDDING_URL", "https://provider.test/embed")
    monkeypatch.setenv("EMBEDDING_MODEL", "test-embedding-model")


def _send_chat(client, monkeypatch, response_factory, *, headers=None):
    monkeypatch.setenv("AI_OPENROUTER_CHAT_URL", "https://provider.test/chat")
    monkeypatch.setattr(
        requests, "post",
        lambda *args, **kwargs: _stream_response(response_factory),
    )
    return client.post("/api/v1/rezepte/brauknecht", json={
        "messages": [{"role": "user", "content": "Wie braue ich ein Pils?"}],
        "rag_enabled": False,
    }, headers=headers)


def test_chat_success_trace_and_single_usage_row(client, app, monkeypatch, response_factory):
    session_id = "1" * 32
    save_threshold({
        "metric": "attempts", "value": "1",
        "feature": "rezepte/chat", "window": "request",
    })
    response = _send_chat(
        client, monkeypatch, response_factory,
        headers={"X-AI-Monitor-Session": session_id},
    )
    assert response.status_code == 200 and b"Antwort" in response.data
    usages = db.session.scalars(db.select(AIUsage)).all()
    assert len(usages) == 1
    assert usages[0].status == "success" and usages[0].trace_id
    assert usages[0].monitor_session_id == session_id
    warnings = list_alerts(session_id)
    assert len(warnings) == 1 and warnings[0]["request_id"] == usages[0].call_id
    trace, spans = _assert_complete_trace(usages[0].trace_id)
    assert trace.feature == "recipe_chat"
    assert any(item.name == "chat.response.process" for item in spans)
    assert any(item.call_id == usages[0].call_id for item in spans)
    persisted_metadata = json.dumps([
        trace.attributes, *(item.attributes for item in spans),
    ])
    assert "Wie braue ich ein Pils?" not in persisted_metadata
    assert "Antwort" not in persisted_metadata


def test_recipe_rag_success_trace_contains_hits_and_sql_ids(
    app, monkeypatch, response_factory, saved_recipe
):
    _configure_embedding(monkeypatch)
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: _json_response(
        response_factory, {
            "data": [{"embedding": [0.1, 0.2]}],
            "usage": {"prompt_tokens": 8, "completion_tokens": 0, "cost": 0.0001},
        },
    ))
    monkeypatch.setattr(rag, "ensure_collection", lambda *args, **kwargs: None)
    version_id = saved_recipe.versions[0].id
    monkeypatch.setattr(requests, "request", lambda *args, **kwargs: response_factory({
        "result": {"points": [{"id": version_id, "score": 0.91}]},
    }))
    matches = rag.search("Ein helles, hopfenbetontes Bier")
    assert matches[0]["version_id"] == version_id
    usage = db.session.scalar(db.select(AIUsage))
    assert usage is not None and usage.trace_id
    trace, spans = _assert_complete_trace(usage.trace_id)
    assert trace.feature == "recipe_rag_search"
    assert {item.name for item in spans} >= {
        "rag.search.input", "rag.query_embedding", "rag.qdrant",
        "rag.qdrant.results", "rag.recipe_versions.load_sql",
        "rag.recipe_versions.filter",
    }
    results = next(item for item in spans if item.name == "rag.qdrant.results")
    assert results.attributes["recipe_ids"] == [version_id]
    assert results.attributes["scores"] == [0.91]


def test_chat_with_recipe_rag_uses_one_trace_for_embedding_and_chat(
    client, app, monkeypatch, response_factory, saved_recipe
):
    _configure_embedding(monkeypatch)
    monkeypatch.setenv("AI_OPENROUTER_CHAT_URL", "https://provider.test/chat")
    db.session.add(SystemMessage(
        step="chat", position=1, title="Rezepte", source="retrieved_recipes",
        content="Nutze passende Rezeptvergleiche.", enabled=True,
    ))
    db.session.commit()
    version_id = saved_recipe.versions[0].id

    def post(url, **kwargs):
        if "input" in kwargs.get("json", {}):
            return response_factory({
                "data": [{"embedding": [0.1, 0.2]}],
                "usage": {"prompt_tokens": 4, "completion_tokens": 0, "cost": 0.00001},
            })
        return _stream_response(response_factory)

    def qdrant(method, url, **kwargs):
        if method == "GET":
            return response_factory({
                "result": {"config": {"params": {"vectors": {"size": 2}}}},
            })
        return response_factory({
            "result": {"points": [{"id": version_id, "score": 0.87}]},
        })

    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(requests, "request", qdrant)
    response = client.post("/api/v1/rezepte/brauknecht", json={
        "messages": [{"role": "user", "content": "Plane ein passendes Bier"}],
        "rag_enabled": True,
    })
    assert response.status_code == 200 and b"Antwort" in response.data
    usage_rows = db.session.scalars(
        db.select(AIUsage).order_by(AIUsage.id)
    ).all()
    assert len(usage_rows) == 2
    trace_ids = {row.trace_id for row in usage_rows}
    assert len(trace_ids) == 1
    trace, spans = _assert_complete_trace(trace_ids.pop())
    assert trace.feature == "recipe_chat" and trace.status == "success"
    assert {item.name for item in spans} >= {
        "rag.query_embedding", "rag.qdrant.results",
        "rag.recipe_versions.load_sql", "rag.context.build",
        "chat.model_request.open", "chat.response.process",
    }


def test_embedding_failure_is_recorded_and_closes_all_spans(app, monkeypatch):
    _configure_embedding(monkeypatch)
    save_threshold({
        "metric": "attempts", "value": "2",
        "feature": "rezepte/embedding", "window": "request",
    })
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(
        requests.Timeout("not persisted")
    ))
    try:
        rag.search("query")
    except requests.Timeout:
        pass
    else:
        raise AssertionError("Embedding failure should propagate.")
    rows = db.session.scalars(db.select(AIUsage)).all()
    assert len(rows) == 2 and all(row.status == "failed" for row in rows)
    assert len({row.trace_id for row in rows}) == 1
    trace, spans = _assert_complete_trace(rows[0].trace_id)
    assert trace.status == "failed"
    assert sum(item.name == "ai.model_attempt" and item.status == "failed"
               for item in spans) == 2
    assert any(item.name == "rag.query_embedding" and item.status == "failed"
               for item in spans)
    warnings = list_alerts("1" * 32)
    assert len(warnings) == 1
    assert warnings[0]["request_id"] == rows[-1].call_id


def test_qdrant_failure_is_a_failed_child_span(app, monkeypatch, response_factory):
    _configure_embedding(monkeypatch)
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: response_factory({
        "data": [{"embedding": [0.1]}],
        "usage": {"prompt_tokens": 2, "completion_tokens": 0},
    }))
    monkeypatch.setattr(rag, "ensure_collection", lambda *args, **kwargs: None)
    monkeypatch.setattr(requests, "request", lambda *args, **kwargs: (_ for _ in ()).throw(
        requests.ConnectionError("not persisted")
    ))
    try:
        rag.search("query")
    except requests.ConnectionError:
        pass
    else:
        raise AssertionError("Qdrant failure should propagate.")
    usage = db.session.scalar(db.select(AIUsage))
    trace, spans = _assert_complete_trace(usage.trace_id)
    assert trace.status == "failed"
    assert any(item.name == "rag.qdrant" and item.status == "failed" for item in spans)


def test_embedding_retry_records_each_provider_attempt(app, monkeypatch, response_factory):
    _configure_embedding(monkeypatch)
    save_threshold({
        "metric": "attempts", "value": "2",
        "feature": "rezepte/embedding", "window": "request",
    })
    calls = []

    def request(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise requests.Timeout("not persisted")
        return response_factory({
            "data": [{"embedding": [0.1]}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 0},
        })

    monkeypatch.setattr(requests, "post", request)
    monkeypatch.setattr(rag, "ensure_collection", lambda *args, **kwargs: None)
    monkeypatch.setattr(requests, "request", lambda *args, **kwargs: response_factory({
        "result": {"points": []},
    }))
    assert rag.search("query") == []
    rows = db.session.scalars(db.select(AIUsage).order_by(AIUsage.id)).all()
    assert len(rows) == 2 and [row.status for row in rows] == ["failed", "success"]
    assert [row.attempts for row in rows] == [1, 2]
    assert len({row.call_id for row in rows}) == 2
    trace_id = rows[0].trace_id
    assert rows[1].trace_id == trace_id
    _, spans = _assert_complete_trace(trace_id)
    assert [item.status for item in spans if item.name == "ai.model_attempt"] == [
        "failed", "success"
    ]
    warnings = list_alerts("1" * 32)
    assert len(warnings) == 1
    assert warnings[0]["request_id"] == rows[-1].call_id


def test_stream_client_abort_finishes_trace_as_aborted(client, app, monkeypatch, response_factory):
    monkeypatch.setenv("AI_OPENROUTER_CHAT_URL", "https://provider.test/chat")
    save_threshold({
        "metric": "attempts", "value": "1",
        "feature": "rezepte/chat", "window": "request",
    })
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: _stream_response(response_factory))
    response = client.post("/api/v1/rezepte/brauknecht", json={
        "messages": [{"role": "user", "content": "Pils"}],
        "rag_enabled": False,
    }, buffered=False)
    next(response.response)
    response.close()
    usage = db.session.scalar(db.select(AIUsage))
    trace, spans = _assert_complete_trace(usage.trace_id)
    assert trace.status == "aborted"
    assert usage.status == "aborted"
    assert any(item.name == "ai.stream.process" and item.status == "aborted"
               for item in spans)
    assert any(item.name == "ai.model_attempt" and item.status == "aborted"
               for item in spans)
    warnings = list_alerts("1" * 32)
    assert len(warnings) == 1
    assert warnings[0]["request_id"] == usage.call_id


def test_recipe_indexing_has_an_independent_trace(
    app, monkeypatch, response_factory, saved_recipe
):
    _configure_embedding(monkeypatch)
    version_id = saved_recipe.versions[0].id
    db.session.add(RecipeIndexJob(
        version_id=version_id, revision=1, processed_revision=0,
    ))
    db.session.commit()
    monkeypatch.setattr(rag, "embedding", lambda text: [0.2, 0.4])
    monkeypatch.setattr(rag, "ensure_collection", lambda *args, **kwargs: None)
    monkeypatch.setattr(requests, "request", lambda *args, **kwargs: response_factory({}))
    assert rag.index_batch() == 1
    trace = db.session.scalar(
        db.select(AITrace).where(AITrace.feature == "recipe_index")
    )
    trace, spans = _assert_complete_trace(trace.trace_id)
    assert trace.status == "success"
    assert {item.name for item in spans} >= {
        "recipe_index.job", "index.recipe.load_sql",
        "index.recipe.document", "rag.qdrant", "index.recipe.commit",
    }


def test_index_embedding_error_finishes_trace_without_marking_job_done(
    app, monkeypatch, saved_recipe
):
    _configure_embedding(monkeypatch)
    version_id = saved_recipe.versions[0].id
    job = RecipeIndexJob(version_id=version_id, revision=1, processed_revision=0)
    db.session.add(job)
    db.session.commit()

    def fail(_):
        raise RuntimeError("index error")

    monkeypatch.setattr(rag, "embedding", fail)
    try:
        rag.index_batch()
    except RuntimeError:
        pass
    else:
        raise AssertionError("Index embedding failure should propagate.")
    db.session.refresh(job)
    assert job.processed_revision == 0
    trace = db.session.scalar(
        db.select(AITrace).where(AITrace.feature == "recipe_index")
    )
    trace, spans = _assert_complete_trace(trace.trace_id)
    assert trace.status == "failed"
    assert any(item.name == "index.recipe.embedding" and item.status == "failed"
               for item in spans)


def test_trace_list_and_detail_api(client, app, monkeypatch, response_factory):
    response = _send_chat(client, monkeypatch, response_factory)
    assert response.status_code == 200 and b"Antwort" in response.data
    usage = db.session.scalar(db.select(AIUsage))
    listing = client.get("/api/v1/auswertungen/traces")
    assert listing.status_code == 200
    assert listing.json["items"][0]["trace_id"] == usage.trace_id
    assert listing.json["items"][0]["model"] == usage.model
    assert listing.json["items"][0]["total_tokens"] == usage.total_tokens
    assert listing.json["items"][0]["cost_usd"] == str(usage.cost_original)
    details = client.get(f"/api/v1/auswertungen/traces/{usage.trace_id}")
    assert details.status_code == 200
    assert details.json["usage"][0]["call_id"] == usage.call_id


def test_trace_storage_failure_does_not_fail_action(app, monkeypatch):
    def fail_session(*_):
        raise RuntimeError("telemetry storage unavailable")

    monkeypatch.setattr(tracing, "Session", fail_session)
    trace = tracing.Trace("trace_storage_test")
    with trace.activate():
        with tracing.span("action.work"):
            pass
    trace.finish("success")
    assert trace._finished


def test_standalone_ai_request_creates_its_own_trace(app, monkeypatch, response_factory):
    monkeypatch.setenv("AI_OPENROUTER_CHAT_URL", "https://provider.test/chat")
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: response_factory({
        "choices": [{"message": {"content": "ok"}}],
        "usage": {"prompt_tokens": 2, "completion_tokens": 1},
    }))
    request_ai("chat", module="hardware", operation="standalone_test", payload={
        "messages": [{"role": "user", "content": "not stored"}],
    })
    usage = db.session.scalar(db.select(AIUsage))
    trace, spans = _assert_complete_trace(usage.trace_id)
    assert trace.feature == "hardware_standalone_test"
    assert usage.status == "success"
    assert any(item.call_id == usage.call_id for item in spans)
