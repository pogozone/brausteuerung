"""Grenzwerte für das KI-Monitoring prüfen, speichern und darstellen."""

import hashlib
import logging
import re
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import db

from .models import AIMonitorThreshold

logger = logging.getLogger(__name__)

_FEATURE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")

METRICS = {
    "attempts": ("Versuche pro Request", "Versuche"),
    "latency_ms": ("Laufzeit pro Request", "ms"),
    "cost_per_request_usd": ("Kosten pro Request", "USD"),
    "input_tokens": ("Eingabe-Tokens pro Request", "Tokens"),
    "output_tokens": ("Ausgabe-Tokens pro Request", "Tokens"),
    "total_tokens_per_request": ("Gesamttokens pro Request", "Tokens"),
    "total_tokens": ("Gesamttokens", "Tokens"),
    "cost_usd": ("Kumulierte Kosten", "USD"),
    "error_rate": ("Fehlerquote", "%"),
    "p95_latency_ms": ("p95-Laufzeit", "ms"),
}
REQUEST_METRICS = {
    "attempts",
    "latency_ms",
    "cost_per_request_usd",
    "input_tokens",
    "output_tokens",
    "total_tokens_per_request",
}
AGGREGATE_METRICS = {"total_tokens", "cost_usd"}
ROLLING_METRICS = {"error_rate", "p95_latency_ms"}
INTEGER_METRICS = {
    "attempts",
    "latency_ms",
    "input_tokens",
    "output_tokens",
    "total_tokens_per_request",
    "total_tokens",
}
DECIMAL_PLACES = {
    "cost_per_request_usd": 2,
    "cost_usd": 2,
    "error_rate": 2,
}


class MonitorValidationError(ValueError):
    def __init__(self, message, fields=()):
        super().__init__(message)
        self.fields = list(fields)


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _decimal(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return result if result.is_finite() and result >= 0 else None


def _decimal_places(value):
    if value == 0:
        return 0
    exponent = value.as_tuple().exponent
    for digit in reversed(value.as_tuple().digits):
        if digit:
            break
        exponent += 1
    return max(0, -exponent)


def make_feature_key(feature):
    if feature == "*":
        return "*"
    return hashlib.sha256(feature.encode("utf-8")).hexdigest()[:32]


def metric_name(metric):
    return METRICS[metric][0]


def _parse_threshold(data):
    metric = data.get("metric")
    if not isinstance(metric, str) or metric not in METRICS:
        raise MonitorValidationError("Unbekannte Messgröße.", ["metric"])
    value = _decimal(data.get("value"))
    if value is None:
        raise MonitorValidationError("Der Grenzwert muss eine nicht-negative Zahl sein.", ["value"])
    if metric in INTEGER_METRICS and value != value.to_integral_value():
        raise MonitorValidationError(
            "Versuche, Laufzeiten in Millisekunden und Tokenzahlen müssen ganze Zahlen sein.",
            ["value"],
        )
    if value != 0 and value.adjusted() >= 18:
        raise MonitorValidationError(
            "Der Grenzwert darf höchstens 18 Stellen vor dem Komma haben.", ["value"]
        )
    max_decimal_places = DECIMAL_PLACES.get(metric, 0)
    if _decimal_places(value) > max_decimal_places:
        raise MonitorValidationError(
            f"Der Grenzwert darf höchstens {max_decimal_places} Nachkommastellen haben.",
            ["value"],
        )
    feature = str(data.get("feature") or "").strip() or "*"
    if feature != "*" and (len(feature) > 100 or not _FEATURE.fullmatch(feature)):
        raise MonitorValidationError(
            "Feature muss leer (global) oder im Format modul/vorgang angegeben werden.",
            ["feature"],
        )
    window = str(data.get("window") or "request")
    try:
        window_seconds = int(data.get("window_seconds") or 0)
    except (ValueError, TypeError):
        raise MonitorValidationError("Ungültige Fensterlänge.", ["window_seconds"]) from None
    try:
        minimum_requests = int(data.get("minimum_requests") or 1)
    except (ValueError, TypeError):
        raise MonitorValidationError(
            "Mindestanzahl muss eine ganze Zahl sein.", ["minimum_requests"]
        ) from None
    if minimum_requests < 1 or minimum_requests > 1_000_000:
        raise MonitorValidationError(
            "Mindestanzahl muss zwischen 1 und 1.000.000 liegen.", ["minimum_requests"]
        )
    if metric in REQUEST_METRICS and (window != "request" or window_seconds):
        raise MonitorValidationError("Diese Messgröße gilt pro Request.", ["window"])
    if metric in AGGREGATE_METRICS and window not in ("hour", "day", "week", "month"):
        raise MonitorValidationError("Wähle Stunde, Tag, Woche oder Monat.", ["window"])
    if metric in ROLLING_METRICS:
        if window != "rolling" or not 60 <= window_seconds <= 604800:
            raise MonitorValidationError(
                "Das UTC-Fenster muss zwischen 60 und 604.800 Sekunden liegen.",
                ["window_seconds"],
            )
    elif window_seconds:
        raise MonitorValidationError(
            "Für dieses Zeitfenster ist keine Sekundenangabe nötig.", ["window_seconds"]
        )
    if metric == "error_rate" and value > 100:
        raise MonitorValidationError("Die Fehlerquote darf höchstens 100 Prozent betragen.", ["value"])
    enabled_value = data.get("enabled", True)
    enabled = (
        enabled_value
        if isinstance(enabled_value, bool)
        else str(enabled_value).lower()
        in (
            "1",
            "true",
            "on",
            "yes",
        )
    )
    name = str(data.get("name") or metric_name(metric)).strip()[:120]
    return {
        "name": name or metric_name(metric),
        "metric": metric,
        "value": value,
        "feature": feature,
        "feature_key": make_feature_key(feature),
        "window": window,
        "window_seconds": window_seconds,
        "minimum_requests": minimum_requests if metric in ROLLING_METRICS else 1,
        "enabled": enabled,
        "updated_at": utc_now(),
    }


def threshold_dict(row):
    return {
        "id": row.id,
        "name": row.name,
        "metric": row.metric,
        "metric_label": metric_name(row.metric),
        "value": display_decimal(row.value, row.metric),
        "unit": METRICS[row.metric][1],
        "feature": None if row.feature == "*" else row.feature,
        "window": row.window,
        "window_seconds": row.window_seconds,
        "minimum_requests": row.minimum_requests,
        "enabled": row.enabled,
    }


def list_thresholds():
    with Session(db.engine) as session:
        rows = session.scalars(
            select(AIMonitorThreshold).order_by(
                AIMonitorThreshold.metric,
                AIMonitorThreshold.feature,
                AIMonitorThreshold.window,
            )
        ).all()
        return [threshold_dict(row) for row in rows]


def save_threshold(data):
    values = _parse_threshold(data)
    try:
        with Session(db.engine) as session, session.begin():
            identifier = data.get("id")
            row = None
            if identifier not in (None, ""):
                try:
                    identifier = int(identifier)
                except (ValueError, TypeError):
                    raise MonitorValidationError("Ungültige Grenzwert-ID.", ["id"]) from None
                row = session.get(AIMonitorThreshold, identifier)
                if row is None:
                    raise MonitorValidationError("Grenzwert nicht gefunden.", ["id"])
            duplicate = session.scalar(
                select(AIMonitorThreshold.id).where(
                    AIMonitorThreshold.metric == values["metric"],
                    AIMonitorThreshold.feature_key == values["feature_key"],
                    AIMonitorThreshold.window == values["window"],
                    AIMonitorThreshold.window_seconds == values["window_seconds"],
                    AIMonitorThreshold.id != (row.id if row else -1),
                )
            )
            if duplicate is not None:
                raise MonitorValidationError(
                    "Für diese Messgröße, dieses Feature und Zeitfenster gibt es bereits einen Grenzwert.",
                    ["metric", "feature", "window"],
                )
            if row is None:
                values["created_at"] = values["updated_at"]
                row = AIMonitorThreshold(**values)
                session.add(row)
            else:
                for key, value in values.items():
                    setattr(row, key, value)
            session.flush()
            result = threshold_dict(row)
        return result
    except IntegrityError as error:
        logger.exception("KI-Monitor-Grenzwert konnte nicht gespeichert werden.")
        raise MonitorValidationError("Der Grenzwert kollidiert mit einem parallelen Update.") from error


def display_decimal(value, metric=None, unit=None):
    places = DECIMAL_PLACES.get(metric, 2 if unit in ("USD", "%") else 0)
    with localcontext() as context:
        context.prec = max(context.prec, len(value.as_tuple().digits) + 2)
        rounded = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return format(rounded, f".{places}f")
