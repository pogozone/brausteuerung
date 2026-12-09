"""Ein Datensatz pro tatsächlicher Anfrage beim KI-Anbieter."""
from datetime import datetime, timezone
from backend.database import db


class AIUsage(db.Model):
    """Bewahrt Verbrauch und Kosten unabhängig vom Chatarchiv auf."""
    __tablename__ = "ai_usage"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, index=True,
                           default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    module = db.Column(db.String(60), nullable=False, index=True)
    operation = db.Column(db.String(60), nullable=False)
    conversation_id = db.Column(db.String(36), index=True)
    trace_id = db.Column(db.String(32), index=True)
    monitor_session_id = db.Column(db.String(32), index=True)
    provider = db.Column(db.String(40), nullable=False)
    model = db.Column(db.String(200), nullable=False)
    request_id = db.Column(db.String(200))  # Anbieter-ID für Verbrauchsnachfragen.
    call_id = db.Column(db.String(32), unique=True, index=True)
    environment = db.Column(db.String(40))
    prompt_version = db.Column(db.String(100))
    error_type = db.Column(db.String(100))
    attempts = db.Column(db.Integer)
    latency_ms = db.Column(db.Integer)
    http_status = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False, default="pending")
    input_tokens = db.Column(db.BigInteger)
    output_tokens = db.Column(db.BigInteger)
    total_tokens = db.Column(db.BigInteger)
    cost_original = db.Column(db.Numeric(24, 12))
    currency = db.Column(db.String(3))
    exchange_rate = db.Column(db.Numeric(18, 8))
    cost_eur = db.Column(db.Numeric(24, 12))
    cost_source = db.Column(db.String(30))
    usage_details = db.Column(db.JSON)


class AITrace(db.Model):
    """Beschreibt eine Nutzeraktion oder einen Hintergrundauftrag."""
    __tablename__ = "ai_traces"

    trace_id = db.Column(db.String(32), primary_key=True)
    feature = db.Column(db.String(100), nullable=False, index=True)
    started_at = db.Column(db.DateTime, nullable=False, index=True)
    ended_at = db.Column(db.DateTime)
    duration_ms = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False, default="pending")
    error_type = db.Column(db.String(100))
    attributes = db.Column(db.JSON)


class AITraceSpan(db.Model):
    """Geordneter Arbeitsschritt mit optionaler Elternspanne."""
    __tablename__ = "ai_trace_spans"

    span_id = db.Column(db.String(32), primary_key=True)
    trace_id = db.Column(db.String(32), nullable=False, index=True)
    parent_span_id = db.Column(db.String(32), index=True)
    name = db.Column(db.String(120), nullable=False)
    sequence = db.Column(db.Integer, nullable=False, default=0)
    started_at = db.Column(db.DateTime, nullable=False, index=True)
    ended_at = db.Column(db.DateTime)
    duration_ms = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False, default="pending")
    error_type = db.Column(db.String(100))
    attributes = db.Column(db.JSON)
    call_id = db.Column(db.String(32), index=True)
    request_id = db.Column(db.String(200))


class AIMonitorThreshold(db.Model):
    """Ein einzeln aktivierbarer Grenzwert für KI-Nutzungsdaten."""
    __tablename__ = "ai_monitor_thresholds"
    __table_args__ = (
        db.UniqueConstraint(
            "metric", "feature_key", "window", "window_seconds",
            name="uq_ai_monitor_threshold_scope",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    metric = db.Column(db.String(40), nullable=False, index=True)
    value = db.Column(db.Numeric(30, 12), nullable=False)
    feature = db.Column(db.String(100), nullable=False, default="*")
    feature_key = db.Column(db.String(32), nullable=False, default="*")
    window = db.Column(db.String(20), nullable=False, default="request")
    window_seconds = db.Column(db.Integer, nullable=False, default=0)
    minimum_requests = db.Column(db.Integer, nullable=False, default=1)
    enabled = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False)


class AIMonitorAlert(db.Model):
    """Ein Warnungsobjekt pro Grenzwert, Feature und UTC-Zeitfenster."""
    __tablename__ = "ai_monitor_alerts"
    __table_args__ = (
        db.UniqueConstraint(
            "threshold_id", "feature_key", "window_key",
            name="uq_ai_monitor_alert_window",
        ),
        db.Index("ix_ai_monitor_alert_triggered", "triggered_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    threshold_id = db.Column(
        db.Integer, db.ForeignKey("ai_monitor_thresholds.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    feature = db.Column(db.String(100), nullable=False)
    feature_key = db.Column(db.String(32), nullable=False)
    window_key = db.Column(db.String(80), nullable=False)
    period_start = db.Column(db.DateTime, nullable=False)
    period_end = db.Column(db.DateTime, nullable=False)
    value = db.Column(db.Numeric(30, 12), nullable=False)
    threshold_value = db.Column(db.Numeric(30, 12), nullable=False)
    unit = db.Column(db.String(24), nullable=False)
    measurement_complete = db.Column(db.Boolean, nullable=False, default=True)
    triggered_at = db.Column(db.DateTime, nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")
    usage_id = db.Column(db.Integer, db.ForeignKey("ai_usage.id", ondelete="SET NULL"))
    request_id = db.Column(db.String(200))
    trace_id = db.Column(db.String(32))


class AIMonitorAlertRecipient(db.Model):
    """Quittierung und Zustellung je zufälliger Browsersitzung."""
    __tablename__ = "ai_monitor_alert_recipients"

    alert_id = db.Column(
        db.Integer, db.ForeignKey("ai_monitor_alerts.id", ondelete="CASCADE"),
        primary_key=True,
    )
    browser_session_id = db.Column(db.String(32), primary_key=True)
    acknowledged_at = db.Column(db.DateTime)
