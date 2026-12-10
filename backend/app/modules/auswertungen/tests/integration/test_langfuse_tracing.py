from decimal import Decimal

from backend.app.core import tracing
from backend.app.core.ai_logging import AIEvent
from backend.app.core.langfuse_tracing import get_langfuse_client
from backend.app.modules.auswertungen.models import AITrace, AITraceSpan, AIUsage
from backend.database import db


class FakeObservation:
    def __init__(self, **arguments):
        self.arguments = arguments
        self.children = []
        self.updates = []
        self.ended = False

    def start_observation(self, **arguments):
        observation = FakeObservation(**arguments)
        self.children.append(observation)
        return observation

    def update(self, **values):
        self.updates.append(values)

    def end(self):
        self.ended = True


class FakeLangfuse:
    def __init__(self):
        self.root = None

    def start_observation(self, **arguments):
        self.root = FakeObservation(**arguments)
        return self.root


def test_langfuse_export_keeps_trace_tree_and_usage_link(front, monkeypatch):
    client = FakeLangfuse()
    monkeypatch.setattr(tracing, "get_langfuse_client", lambda: client)

    usage = AIUsage(
        module="rezepte",
        operation="chat",
        provider="openrouter",
        model="test-model",
        status="success",
        input_tokens=12,
        output_tokens=7,
        total_tokens=19,
        cost_original=Decimal("0.0042"),
        currency="USD",
    )
    db.session.add(usage)
    db.session.commit()

    trace = tracing.Trace("recipe_chat", {"kind": "chat"})
    with trace.activate():
        with trace.span(
            "rag.qdrant.search",
            {"hit_count": 1, "scores": [0.91], "query_length": 14},
        ):
            with trace.span(
                "ai.model_attempt",
                {
                    "attempt": 1,
                    "kind": "chat",
                    "model": "test-model",
                    "prompt_version": "v1",
                },
            ):
                event = AIEvent(
                    kind="chat",
                    module="rezepte",
                    operation="chat",
                    provider="openrouter",
                    model="test-model",
                    prompt_version="v1",
                )
                event.bind(usage.id)
    trace.finish()

    assert client.root.arguments["trace_context"]["trace_id"] == trace.trace_id
    retriever = client.root.children[0]
    generation = retriever.children[0]
    assert retriever.arguments["as_type"] == "retriever"
    assert generation.arguments["as_type"] == "generation"
    assert generation.arguments["model"] == "test-model"
    assert generation.updates[-1]["usage_details"] == {
        "input": 12,
        "output": 7,
        "total": 19,
    }
    assert generation.updates[-1]["cost_details"] == {"total": 0.0042}
    assert generation.updates[-1]["metadata"]["call_id"] == event.id
    assert generation.ended and retriever.ended and client.root.ended
    assert "prompt" not in repr(client.root.arguments).lower()

    db.session.expire_all()
    local_trace = db.session.get(AITrace, trace.trace_id)
    local_spans = db.session.query(AITraceSpan).filter_by(
        trace_id=trace.trace_id
    ).order_by(AITraceSpan.sequence).all()
    assert local_trace.attributes["langfuse_observation"] == {
        "name": "recipe-chat",
        "as_type": "span",
    }
    assert local_spans[1].attributes["langfuse_observation"] == {
        "name": "rag.qdrant.search",
        "as_type": "retriever",
    }
    assert local_spans[2].attributes["langfuse_observation"] == {
        "name": "ai.model-attempt",
        "as_type": "generation",
    }


def test_langfuse_failure_does_not_fail_application_trace(front, monkeypatch):
    class BrokenLangfuse:
        def start_observation(self, **_):
            raise RuntimeError("export unavailable")

    monkeypatch.setattr(
        tracing, "get_langfuse_client", lambda: BrokenLangfuse()
    )
    trace = tracing.Trace("recipe_chat")
    with trace.activate():
        with trace.span("rag.search", {"hit_count": 0}):
            pass
    trace.finish()


def test_langfuse_export_is_disabled_without_project_keys(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    assert get_langfuse_client() is None
