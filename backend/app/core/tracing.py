"""Dauerhafte, datensparsame Traces für KI- und RAG-Abläufe."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from datetime import datetime, timezone
import logging
from threading import Lock
from time import monotonic
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.database import db
from .langfuse_tracing import (
    child_observation_details,
    finish_observation,
    get_langfuse_client,
    root_observation_details,
    start_child_observation,
    start_root_observation,
)

logger = logging.getLogger("backend.tracing")
_active = ContextVar("ai_trace_span", default=None)
_SAFE_ATTRIBUTES = {
    "attempt", "collection", "context_chars", "error_type", "feature",
    "component_count", "document_count", "filtered_count", "hit_count",
    "image_count", "input_chars", "kind", "message_count", "message_roles",
    "max_tokens", "method", "model", "operation", "point_count", "prompt_version",
    "query_length", "recipe_ids", "revision", "scores", "status",
    "source_count", "source_index",
    "temperature", "top_p", "frequency_penalty", "presence_penalty",
    "seed", "version_ids",
}


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _attributes(values):
    """Persist only explicitly approved metadata, never arbitrary request data."""
    result = {}
    for key, value in (values or {}).items():
        if key not in _SAFE_ATTRIBUTES or value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            result[key] = value[:120] if isinstance(value, str) else value
        elif isinstance(value, (list, tuple)) and len(value) <= 100:
            result[key] = [
                item[:120] if isinstance(item, str) else item
                for item in value
                if isinstance(item, (str, int, float, bool))
            ]
    return result


def current_trace():
    active = _active.get()
    return active[0] if active else None


def current_span_id():
    active = _active.get()
    return active[1] if active else None


def current_span():
    active = _active.get()
    return active[2] if active and len(active) > 2 else None


def current_trace_id():
    trace = current_trace()
    return trace.trace_id if trace else None


def fail_current_span(error_type):
    active = _active.get()
    if active and len(active) > 2 and active[2] is not None:
        active[2].finish("failed", error_type)


class TraceSpan:
    def __init__(self, trace, name, attributes=None, parent_span_id=None):
        self.trace = trace
        self.span_id = uuid4().hex
        active = _active.get()
        self.parent_span_id = parent_span_id or (
            active[1] if active and active[0] is trace else trace.root_span_id
        )
        self.name = name
        self.attributes = _attributes(attributes)
        self.sequence = trace._next_sequence()
        self.started_at = _now()
        self._clock = monotonic()
        self._token = None
        self._finished = False
        self._deferred = False
        self.trace._write_span(
            span_id=self.span_id,
            trace_id=trace.trace_id,
            parent_span_id=self.parent_span_id,
            name=name,
            sequence=self.sequence,
            started_at=self.started_at,
            attributes={
                **self.attributes,
                "langfuse_observation": child_observation_details(
                    self.name, self.attributes
                ),
            },
            status="pending",
        )
        self.trace._start_langfuse_span(self)

    def __enter__(self):
        self._token = _active.set((self.trace, self.span_id, self))
        return self

    def __exit__(self, error_type, error, _):
        status = "success"
        if error_type:
            status = "aborted" if error_type.__name__ == "GeneratorExit" else "failed"
        if not self._deferred:
            self.finish(status, error_type.__name__ if status == "failed" else None)
        self.close_context()
        return False

    def close_context(self):
        if self._token is not None:
            _active.reset(self._token)
            self._token = None

    def finish(self, status="success", error_type=None):
        if self._finished:
            return
        self._finished = True
        duration_ms = round((monotonic() - self._clock) * 1000)
        self.trace._finish_span(self.span_id, status, duration_ms, error_type)
        self.trace._finish_langfuse_span(
            self.span_id, status, error_type, duration_ms
        )

    def defer_finish(self):
        """Keep streaming generation open until its response body is finalized."""
        self._deferred = True

    def revise(self, status, error_type=None):
        """Finalize a streaming model attempt after its response body completes."""
        self._deferred = False
        if not self._finished:
            self.finish(status, error_type)
            return
        duration_ms = round((monotonic() - self._clock) * 1000)
        self.trace._finish_span(self.span_id, status, duration_ms, error_type)
        self.trace._finish_langfuse_span(
            self.span_id, status, error_type, duration_ms
        )


class Trace:
    """Einen Nutzeraufruf oder Hintergrundauftrag samt Wurzelspan abbilden."""

    def __init__(self, feature, attributes=None):
        self.trace_id = uuid4().hex
        self.feature = feature
        self.attributes = _attributes(attributes)
        stored_attributes = {
            **self.attributes,
            "langfuse_observation": root_observation_details(feature),
        }
        self.started_at = _now()
        self._clock = monotonic()
        self._finished = False
        self._langfuse_client = None
        self._langfuse_observations = {}
        self.root_span_id = uuid4().hex
        self._sequence = 0
        self._sequence_lock = Lock()
        self._write(
            lambda session: session.add(self._trace_model()(
                trace_id=self.trace_id,
                feature=feature,
                started_at=self.started_at,
                status="pending",
                attributes=stored_attributes,
            ))
        )
        self._write_span(
            span_id=self.root_span_id,
            trace_id=self.trace_id,
            parent_span_id=None,
            name=feature,
            sequence=0,
            started_at=self.started_at,
            attributes=stored_attributes,
            status="pending",
        )
        self._start_langfuse_trace()

    @staticmethod
    def _trace_model():
        from backend.app.modules.auswertungen.models import AITrace
        return AITrace

    @staticmethod
    def _span_model():
        from backend.app.modules.auswertungen.models import AITraceSpan
        return AITraceSpan

    @staticmethod
    def _write(operation):
        try:
            with Session(db.engine) as session:
                operation(session)
                session.commit()
        except Exception:
            logger.exception("Trace-Telemetrie konnte nicht gespeichert werden.")

    def _write_span(self, **values):
        model = self._span_model()
        self._write(lambda session: session.add(model(**values)))

    def _finish_span(self, span_id, status, duration_ms, error_type=None):
        model = self._span_model()
        self._write(lambda session: session.query(model).filter_by(
            span_id=span_id
        ).update({
            "ended_at": _now(),
            "duration_ms": duration_ms,
            "status": status,
            "error_type": error_type,
        }, synchronize_session=False))

    def _start_langfuse_trace(self):
        try:
            self._langfuse_client = get_langfuse_client()
            if self._langfuse_client:
                root = start_root_observation(
                    self._langfuse_client,
                    self.trace_id,
                    self.feature,
                    self.attributes,
                )
                self._langfuse_observations[self.root_span_id] = root
        except Exception:
            logger.exception(
                "Langfuse-Trace konnte nicht gestartet werden: trace_id=%s",
                self.trace_id,
            )

    def _start_langfuse_span(self, span):
        parent = self._langfuse_observations.get(span.parent_span_id)
        if parent is None:
            return
        try:
            observation = start_child_observation(
                parent,
                self.trace_id,
                span.span_id,
                span.name,
                span.attributes,
            )
            self._langfuse_observations[span.span_id] = observation
        except Exception:
            logger.exception(
                "Langfuse-Span konnte nicht gestartet werden: trace_id=%s name=%s",
                self.trace_id,
                span.name,
            )

    def _usage_for_langfuse_span(self, span_id):
        try:
            from backend.app.modules.auswertungen.models import AIUsage

            with Session(db.engine) as session:
                trace_span = session.get(self._span_model(), span_id)
                if not trace_span or not trace_span.call_id:
                    return None
                usage = session.query(AIUsage).filter_by(
                    call_id=trace_span.call_id
                ).one_or_none()
                if not usage:
                    return {"call_id": trace_span.call_id}
                return {
                    "call_id": usage.call_id,
                    "request_id": usage.request_id,
                    "prompt_version": usage.prompt_version,
                    "cost_source": usage.cost_source,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "total_tokens": usage.total_tokens,
                    "cost_original": str(usage.cost_original)
                    if usage.cost_original is not None else None,
                    "currency": usage.currency,
                }
        except Exception:
            logger.exception(
                "KI-Verbrauch konnte nicht für Langfuse geladen werden: span_id=%s",
                span_id,
            )
            return None

    def _finish_langfuse_span(self, span_id, status, error_type, duration_ms):
        observation = self._langfuse_observations.get(span_id)
        if observation is None:
            return
        usage = self._usage_for_langfuse_span(span_id)
        try:
            finish_observation(
                observation,
                status=status,
                error_type=error_type,
                duration_ms=duration_ms,
                usage=usage,
            )
        except Exception:
            logger.exception(
                "Langfuse-Span konnte nicht abgeschlossen werden: trace_id=%s span_id=%s",
                self.trace_id,
                span_id,
            )

    def span(self, name, attributes=None, parent_span_id=None):
        return TraceSpan(self, name, attributes, parent_span_id)

    def _next_sequence(self):
        with self._sequence_lock:
            self._sequence += 1
            return self._sequence

    @contextmanager
    def activate(self):
        token = _active.set((self, self.root_span_id, None))
        try:
            yield self
        finally:
            _active.reset(token)

    def finish(self, status="success", error_type=None):
        if self._finished:
            return
        self._finished = True
        ended_at = _now()
        duration_ms = round((monotonic() - self._clock) * 1000)
        model = self._trace_model()
        self._write(lambda session: session.query(model).filter_by(
            trace_id=self.trace_id
        ).update({
            "ended_at": ended_at,
            "duration_ms": duration_ms,
            "status": status,
            "error_type": error_type,
        }, synchronize_session=False))
        self._finish_span(self.root_span_id, status, duration_ms, error_type)
        self._finish_langfuse_span(
            self.root_span_id, status, error_type, duration_ms
        )


@contextmanager
def traced_action(feature, attributes=None):
    """Reuse the active action trace or create one for standalone RAG calls."""
    trace = current_trace()
    owns_trace = trace is None
    trace = trace or Trace(feature, attributes)
    activation = trace.activate() if owns_trace else nullcontext(trace)
    with activation:
        try:
            with trace.span(f"{feature}.action", attributes):
                yield trace
        except Exception as error:
            if owns_trace:
                trace.finish("failed", type(error).__name__)
            raise
        else:
            if owns_trace:
                trace.finish("success")


@contextmanager
def span(name, attributes=None):
    trace = current_trace()
    if trace is None:
        yield None
    else:
        with trace.span(name, attributes) as active_span:
            yield active_span
