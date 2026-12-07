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
