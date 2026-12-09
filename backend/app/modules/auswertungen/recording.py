"""Speichert Anbieterangaben in einer eigenen, kurzen DB-Transaktion."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID
import yaml
import requests
from flask import current_app, has_request_context, request
from sqlalchemy.orm import Session
from backend.database import db
from .models import AIUsage
from backend.app.core.tracing import current_trace_id
from backend.app.core.ai_config import exchange_rate, has_provider_key


def number(value):
    """Liest ausschließlich endliche, nicht negative Dezimalwerte."""
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and result >= 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def conversation_id():
    """Übernimmt eine optionale Chat-ID, ohne Chattexte zu speichern."""
    if not has_request_context():
        return None
    data = request.get_json(silent=True)
    try:
        return str(UUID(str(data.get("conversation_id")))) if isinstance(data, dict) else None
    except (ValueError, TypeError, AttributeError):
        return None


def monitoring_session_id():
    """Reads only the opaque high-entropy browser token forwarded by the frontend."""
    if not has_request_context():
        return None
    value = request.headers.get("X-AI-Monitor-Session", "")
    return value if len(value) == 32 and all(
        character in "0123456789abcdef" for character in value
    ) else None


class UsageRecorder:
    """Erfasst genau eine Anbieteranfrage samt abschließender Verbrauchsmeldung."""

    def __init__(self, module, operation, provider, model):
        """Legt vor dem Netzwerkaufruf einen offenen Datensatz an."""
        self.app = current_app._get_current_object()
        self.engine = db.engine
        self.shared_dir = Path(self.app.config["SHARED_DIR"])
        self.rate = number(exchange_rate())
        if self.rate == 0:
            self.rate = None
        self.finished = False
        self.data = {}
        with Session(self.engine) as session:
            row = AIUsage(module=module, operation=operation, provider=provider,
                          model=model, conversation_id=conversation_id(),
                          trace_id=current_trace_id(),
                          monitor_session_id=monitoring_session_id(),
                          status="pending")
            session.add(row)
            session.commit()
            self.id = row.id
        self.provider, self.model = provider, model

    def observe(self, data):
        """Merkt die letzte kumulative Usage-Meldung; summiert keine Chunks."""
        if not isinstance(data, dict):
            return
        if data.get("id"):
            self.data["request_id"] = str(data["id"])[:200]
        if data.get("model"):
            self.model = str(data["model"])[:200]
        usage = data.get("usage")
        if not isinstance(usage, dict) and isinstance(data.get("response"), dict):
            usage = data["response"].get("usage")
        if isinstance(usage, dict) and usage:
            self.data.setdefault("usage_details", {}).update(usage)

    def recover(self):
        """Liest fehlende OpenRouter-Abrechnungsdaten über die bekannte Generation-ID."""
        usage = self.data.get("usage_details", {})
        complete = all(usage.get(key) is not None for key in
                       ("prompt_tokens", "completion_tokens", "cost"))
        identifier = self.data.get("request_id")
        key_available = has_provider_key("openrouter")
        if self.provider != "openrouter" or complete or not identifier or not key_available:
            return False
        try:
            from backend.app.core.ai_http import request_ai
            with request_ai("generation", provider="openrouter",
                            params={"id": identifier}, timeout=(3, 5)) as response:
                response.raise_for_status()
                generation = response.json().get("data")
            if not isinstance(generation, dict):
                return False
            if generation.get("id") != identifier:
                self.app.logger.warning("OpenRouter-Verbrauch: falsche Generation-ID.")
                return False
            recovered = {}
            # Native Tokenzahlen entsprechen dem jeweiligen Modelltokenizer.
            for source, fallback, target in (("native_tokens_prompt", "tokens_prompt", "prompt_tokens"),
                                             ("native_tokens_completion", "tokens_completion", "completion_tokens")):
                value = generation.get(source)
                if value is None:
                    value = generation.get(fallback)
                if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                    if usage.get(target) is None:
                        recovered[target] = value
            if number(generation.get("total_cost")) is not None and usage.get("cost") is None:
                recovered["cost"] = generation["total_cost"]
            if not recovered:
                return False
            self.observe({"usage": recovered})
            self.data["usage_details"]["recovered_from_generation"] = True
            return True
        except (requests.RequestException, ValueError, TypeError, AttributeError):
            self.app.logger.warning("OpenRouter-Verbrauch noch nicht abrufbar: %s", identifier)
            return False

    def costs(self, usage, input_tokens, output_tokens):
        """Bevorzugt gemeldete Kosten; schätzt nur mit expliziter Preisliste."""
        cost = number(usage.get("cost")) if self.provider == "openrouter" else None
        if cost is not None:
            return cost, "provider"
        if input_tokens is None or output_tokens is None:
            return None, None
        path = self.shared_dir / "auswertungen" / "prices.yaml"
        prices = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        tariff = prices.get(self.provider, {}).get(self.model)
        if not isinstance(tariff, dict):
            return None, None
        incoming, outgoing = number(tariff.get("input")), number(tariff.get("output"))
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        if not isinstance(cached, int) or not 0 <= cached <= input_tokens:
            return None, None
        cache_price = number(tariff.get("cached_input")) if cached else incoming
        # Cache-Schreibkosten und andere Tokenarten benötigen eigene Tarife.
        details = usage.get("prompt_tokens_details") or {}
        if details.get("cache_write_tokens") or details.get("audio_tokens"):
            return None, None
        if any(value is None for value in (incoming, outgoing, cache_price)):
            return None, None
        return ((input_tokens - cached) * incoming + cached * cache_price
                + output_tokens * outgoing) / Decimal(1_000_000), "estimate"

    def finish(self, status):
        """Schreibt einmalig das Ergebnis, auch nach Abbruch oder Fehler."""
        if self.finished:
            return
        self.recover()
        usage = self.data.get("usage_details", {})
        def tokens(key):
            aliases = {"prompt_tokens": "input_tokens", "completion_tokens": "output_tokens"}
            value = usage.get(key, usage.get(aliases.get(key)))
            return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
        incoming, outgoing, total = (tokens(key) for key in
                                    ("prompt_tokens", "completion_tokens", "total_tokens"))
        if total is None and incoming is not None and outgoing is not None:
            total = incoming + outgoing
        try:
            cost, source = self.costs(usage, incoming, outgoing)
        except (OSError, ValueError, TypeError, AttributeError, yaml.YAMLError):
            self.app.logger.exception("KI-Preisliste konnte nicht ausgewertet werden.")
            cost, source = None, None
        values = dict(self.data, status=status, model=self.model, input_tokens=incoming,
                      output_tokens=outgoing, total_tokens=total, cost_original=cost,
                      currency="USD" if cost is not None else None, cost_source=source,
                      exchange_rate=self.rate,
                      cost_eur=cost * self.rate if cost is not None and self.rate else None)
        try:
            with Session(self.engine) as session:
                session.execute(db.update(AIUsage).where(AIUsage.id == self.id).values(**values))
                session.commit()
            self.finished = True
            if self.provider == "openrouter" and self.data.get("request_id") and (incoming is None or outgoing is None or cost is None):
                from .auto_repair import schedule
                schedule(delay=15)
        except Exception:
            # Die Antwort bleibt nutzbar; der offene Datensatz zeigt die Erfassungslücke.
            self.app.logger.exception("KI-Verbrauch konnte nicht abgeschlossen werden: %s", self.id)
