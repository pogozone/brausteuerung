"""Threshold evaluation and durable AI monitoring warnings."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import hashlib
import logging
import math
import re

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from time import sleep

from backend.database import db
from .models import (
    AIUsage,
    AIMonitorAlert,
    AIMonitorAlertRecipient,
    AIMonitorThreshold,
)

logger = logging.getLogger("backend.ai.monitoring")
_FEATURE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_COMPLETED = ("success", "failed", "aborted")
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
    "attempts", "latency_ms", "cost_per_request_usd",
    "input_tokens", "output_tokens", "total_tokens_per_request",
}
AGGREGATE_METRICS = {"total_tokens", "cost_usd"}
ROLLING_METRICS = {"error_rate", "p95_latency_ms"}
INTEGER_METRICS = {
    "attempts", "latency_ms", "input_tokens", "output_tokens",
    "total_tokens_per_request", "total_tokens",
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


def _now():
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


def _feature_key(feature):
    if feature == "*":
        return "*"
    return hashlib.sha256(feature.encode("utf-8")).hexdigest()[:32]


def _metric_name(metric):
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
        raise MonitorValidationError("Mindestanzahl muss eine ganze Zahl sein.", ["minimum_requests"]) from None
    if minimum_requests < 1 or minimum_requests > 1_000_000:
        raise MonitorValidationError("Mindestanzahl muss zwischen 1 und 1.000.000 liegen.",
                                     ["minimum_requests"])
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
        raise MonitorValidationError("Für dieses Zeitfenster ist keine Sekundenangabe nötig.",
                                     ["window_seconds"])
    if metric == "error_rate" and value > 100:
        raise MonitorValidationError("Die Fehlerquote darf höchstens 100 Prozent betragen.",
                                     ["value"])
    enabled_value = data.get("enabled", True)
    enabled = enabled_value if isinstance(enabled_value, bool) else str(enabled_value).lower() in (
        "1", "true", "on", "yes",
    )
    name = str(data.get("name") or _metric_name(metric)).strip()[:120]
    return {
        "name": name or _metric_name(metric),
        "metric": metric,
        "value": value,
        "feature": feature,
        "feature_key": _feature_key(feature),
        "window": window,
        "window_seconds": window_seconds,
        "minimum_requests": minimum_requests if metric in ROLLING_METRICS else 1,
        "enabled": enabled,
        "updated_at": _now(),
    }


def threshold_dict(row):
    return {
        "id": row.id,
        "name": row.name,
        "metric": row.metric,
        "metric_label": _metric_name(row.metric),
        "value": _display_decimal(row.value, row.metric),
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
                AIMonitorThreshold.metric, AIMonitorThreshold.feature,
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
            duplicate = session.scalar(select(AIMonitorThreshold.id).where(
                AIMonitorThreshold.metric == values["metric"],
                AIMonitorThreshold.feature_key == values["feature_key"],
                AIMonitorThreshold.window == values["window"],
                AIMonitorThreshold.window_seconds == values["window_seconds"],
                AIMonitorThreshold.id != (row.id if row else -1),
            ))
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


def _calendar_window(timestamp, window):
    if window == "hour":
        start = timestamp.replace(minute=0, second=0, microsecond=0)
        end = start + timedelta(hours=1)
    elif window == "day":
        start = timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
    elif window == "week":
        midnight = timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
        start = midnight - timedelta(days=timestamp.weekday())
        end = start + timedelta(days=7)
    elif window == "month":
        start = timestamp.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end = (start.replace(year=start.year + 1, month=1)
               if start.month == 12 else start.replace(month=start.month + 1))
    else:
        raise ValueError(f"Unbekanntes Kalenderfenster: {window}")
    return start, end


def _rolling_window(timestamp, seconds):
    epoch = datetime(1970, 1, 1)
    elapsed = (timestamp - epoch).total_seconds()
    start = epoch + timedelta(seconds=math.floor(elapsed / seconds) * seconds)
    return start, start + timedelta(seconds=seconds)


def _window(threshold, timestamp, usage_id):
    if threshold.metric in REQUEST_METRICS:
        start, end = _calendar_window(timestamp, "hour")
        key = f"request-hour:{start.isoformat()}"
        label = "Request-Messung, Warnungen je UTC-Stunde zusammengefasst"
    elif threshold.metric in AGGREGATE_METRICS:
        start, end = _calendar_window(timestamp, threshold.window)
        key = f"{threshold.window}:{start.isoformat()}"
        label = {
            "hour": "UTC-Kalenderstunde",
            "day": "UTC-Kalendertag",
            "week": "UTC-Kalenderwoche (Montag bis Montag)",
            "month": "UTC-Kalendermonat",
        }[threshold.window]
    else:
        bucket_start, _ = _rolling_window(timestamp, threshold.window_seconds)
        start = timestamp - timedelta(seconds=threshold.window_seconds)
        end = timestamp + timedelta(microseconds=1)
        key = f"rolling:{threshold.window_seconds}:{bucket_start.isoformat()}"
        label = f"UTC-Fenster von {threshold.window_seconds} Sekunden"
    if threshold.metric in REQUEST_METRICS and usage_id:
        label = "Request; gleiche Warnung wird innerhalb der UTC-Stunde aktualisiert"
    return start, end, key, label


def _feature_filter(feature):
    if feature == "*":
        return ()
    module, separator, operation = feature.partition("/")
    if not separator:
        return ()
    return (AIUsage.module == module, AIUsage.operation == operation)


def _measure(session, threshold, usage, feature, start, end):
    unit = METRICS[threshold.metric][1]
    if threshold.metric in REQUEST_METRICS or threshold.metric == "cost_per_request_usd":
        field = {
            "attempts": usage.attempts,
            "latency_ms": usage.latency_ms,
            "cost_per_request_usd": (
                usage.cost_original if usage.currency == "USD" else None
            ),
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "total_tokens_per_request": usage.total_tokens,
        }[threshold.metric]
        if field is None:
            return None
        return Decimal(str(field)), True, unit

    filters = [
        AIUsage.created_at >= start,
        AIUsage.created_at < end,
        AIUsage.status.in_(_COMPLETED),
        *_feature_filter(feature),
    ]
    rows = session.scalars(select(AIUsage).where(*filters)).all()
    if threshold.metric == "error_rate":
        if len(rows) < threshold.minimum_requests:
            return None
        failed = sum(row.status != "success" for row in rows)
        return Decimal(failed * 100) / Decimal(len(rows)), True, unit
    if threshold.metric == "p95_latency_ms":
        latencies = [row.latency_ms for row in rows if row.latency_ms is not None]
        if len(rows) < threshold.minimum_requests or len(latencies) != len(rows):
            return None
        latencies.sort()
        index = max(0, math.ceil(0.95 * len(latencies)) - 1)
        return Decimal(latencies[index]), True, unit
    if threshold.metric == "cost_usd":
        values = [row.cost_original for row in rows
                  if row.currency == "USD" and row.cost_original is not None]
        missing = len(values) != len(rows)
    else:
        values = [row.total_tokens for row in rows if row.total_tokens is not None]
        missing = len(values) != len(rows)
    if not values:
        return None
    measured = sum((Decimal(value) for value in values), Decimal(0))
    complete = not missing
    return measured, complete, unit


def _refresh_existing_alert(engine, threshold, feature, start, end, window_key,
                            value, complete, usage):
    with Session(engine) as session, session.begin():
        alert = session.scalar(
            select(AIMonitorAlert)
            .where(
                AIMonitorAlert.threshold_id == threshold.id,
                AIMonitorAlert.feature_key == _feature_key(feature),
                AIMonitorAlert.window_key == window_key,
            )
            .with_for_update()
        )
        if alert is None:
            return
        alert.value = value
        alert.threshold_value = threshold.value
        alert.measurement_complete = complete
        alert.updated_at = _now()
        alert.usage_id = usage.id
        alert.request_id = usage.call_id or usage.request_id
        alert.trace_id = usage.trace_id
        if complete:
            alert.status = "resolved"
        elif alert.status == "resolved":
            alert.status = "incomplete"


def _upsert_alert(engine, threshold, feature, start, end, window_key, value,
                  complete, usage, session_id):
    feature_key = _feature_key(feature)
    recipient_id = session_id or "*"
    for attempt in range(3):
        try:
            with Session(engine) as session, session.begin():
                alert = session.scalar(
                    select(AIMonitorAlert)
                    .where(
                        AIMonitorAlert.threshold_id == threshold.id,
                        AIMonitorAlert.feature_key == feature_key,
                        AIMonitorAlert.window_key == window_key,
                    )
                    .with_for_update()
                )
                now = _now()
                if alert is None:
                    alert = AIMonitorAlert(
                        threshold_id=threshold.id,
                        feature=feature,
                        feature_key=feature_key,
                        window_key=window_key,
                        period_start=start,
                        period_end=end,
                        value=value,
                        threshold_value=threshold.value,
                        unit=METRICS[threshold.metric][1],
                        measurement_complete=complete,
                        triggered_at=now,
                        updated_at=now,
                        status="active",
                        usage_id=usage.id,
                        request_id=usage.call_id or usage.request_id,
                        trace_id=usage.trace_id,
                    )
                    session.add(alert)
                    session.flush()
                else:
                    alert.value = value
                    alert.threshold_value = threshold.value
                    alert.measurement_complete = complete
                    alert.updated_at = now
                    alert.usage_id = usage.id
                    alert.request_id = usage.call_id or usage.request_id
                    alert.trace_id = usage.trace_id
                recipient = session.get(
                    AIMonitorAlertRecipient, (alert.id, recipient_id)
                )
                if recipient is None:
                    session.add(AIMonitorAlertRecipient(
                        alert_id=alert.id,
                        browser_session_id=recipient_id,
                    ))
                    session.flush()
                active_recipients = session.scalar(select(func.count()).select_from(
                    AIMonitorAlertRecipient
                ).where(
                    AIMonitorAlertRecipient.alert_id == alert.id,
                    AIMonitorAlertRecipient.acknowledged_at.is_(None),
                )) or 0
                alert.status = "active" if active_recipients else "acknowledged"
                return alert.id
        except IntegrityError:
            if attempt == 2:
                raise
        except OperationalError as error:
            if "locked" not in str(error).lower() or attempt == 2:
                raise
            sleep(0.02 * (attempt + 1))
    return None


def evaluate_usage(usage_id):
    """Best-effort: checks request and aggregate thresholds after usage persistence."""
    try:
        with Session(db.engine) as session:
            usage = session.get(AIUsage, usage_id)
            if usage is None or usage.status not in _COMPLETED:
                return
            thresholds = session.scalars(select(AIMonitorThreshold).where(
                AIMonitorThreshold.enabled.is_(True)
            )).all()
            feature = f"{usage.module}/{usage.operation}"[:100]
            for threshold in thresholds:
                if threshold.feature not in ("*", feature):
                    continue
                start, end, window_key, _ = _window(
                    threshold, usage.created_at, usage.id
                )
                scope = feature if threshold.metric in REQUEST_METRICS else threshold.feature
                measured = _measure(session, threshold, usage, scope, start, end)
                if measured is None:
                    continue
                value, complete, _ = measured
                if value < threshold.value:
                    if threshold.metric in AGGREGATE_METRICS:
                        _refresh_existing_alert(
                            db.engine, threshold, scope, start, end,
                            window_key, value, complete, usage,
                        )
                    continue
                _upsert_alert(
                    db.engine, threshold, scope, start, end, window_key, value,
                    complete, usage, usage.monitor_session_id,
                )
    except Exception:
        logger.exception("KI-Monitoring-Auswertung für Nutzungsdatensatz %s fehlgeschlagen.",
                         usage_id)


def _display_decimal(value, metric=None, unit=None):
    places = DECIMAL_PLACES.get(
        metric, 2 if unit in ("USD", "%") else 0
    )
    with localcontext() as context:
        context.prec = max(context.prec, len(value.as_tuple().digits) + 2)
        rounded = value.quantize(
            Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP
        )
    return format(rounded, f".{places}f")


def _alert_dict(alert, recipient_status, threshold):
    if alert.feature == "*":
        feature_label = "Alle Features"
    else:
        feature_label = alert.feature
    return {
        "id": alert.id,
        "threshold_id": alert.threshold_id,
        "threshold_name": threshold.name if threshold else "Entfernter Grenzwert",
        "metric": threshold.metric if threshold else None,
        "metric_label": _metric_name(threshold.metric) if threshold else alert.unit,
        "value": _display_decimal(
            alert.value, threshold.metric if threshold else None, alert.unit
        ),
        "threshold_value": _display_decimal(
            alert.threshold_value, threshold.metric if threshold else None,
            alert.unit,
        ),
        "unit": alert.unit,
        "feature": alert.feature,
        "feature_label": feature_label,
        "period_start": alert.period_start.isoformat() + "Z",
        "period_end": alert.period_end.isoformat() + "Z",
        "window_label": (
            _window(threshold, alert.period_start, alert.usage_id)[3]
            if threshold else "UTC-Zeitfenster"
        ),
        "triggered_at": alert.triggered_at.isoformat() + "Z",
        "updated_at": alert.updated_at.isoformat() + "Z",
        "status": recipient_status,
        "measurement_complete": alert.measurement_complete,
        "usage_id": alert.usage_id,
        "request_id": alert.request_id,
        "trace_id": alert.trace_id,
    }


def list_alerts(browser_session_id, *, active_only=False, limit=200):
    """Returns warnings delivered to this session or global background work."""
    if not browser_session_id:
        return []
    with Session(db.engine) as session:
        rows = session.execute(
            select(AIMonitorAlert, AIMonitorAlertRecipient)
            .join(
                AIMonitorAlertRecipient,
                AIMonitorAlertRecipient.alert_id == AIMonitorAlert.id,
            )
            .where(AIMonitorAlertRecipient.browser_session_id.in_(
                (browser_session_id, "*")
            ))
            .order_by(AIMonitorAlert.triggered_at.desc(), AIMonitorAlert.id.desc())
            .limit(limit * 2)
        ).all()
        selected = {}
        for alert, recipient in rows:
            status = (
                alert.status if alert.status in ("resolved", "incomplete")
                else "acknowledged" if recipient.acknowledged_at
                else "active"
            )
            previous = selected.get(alert.id)
            if previous is None or recipient.browser_session_id == browser_session_id:
                selected[alert.id] = (alert, status)
        result = []
        for alert, status in selected.values():
            if active_only and status != "active":
                continue
            threshold = session.get(AIMonitorThreshold, alert.threshold_id)
            result.append(_alert_dict(alert, status, threshold))
        return result[:limit]


def acknowledge_alert(alert_id, browser_session_id):
    """Acknowledges one delivered warning for only the current browser session."""
    if not browser_session_id:
        return False
    with Session(db.engine) as session, session.begin():
        alert = session.get(AIMonitorAlert, alert_id)
        if alert is None:
            return False
        if alert.status in ("resolved", "incomplete"):
            return True
        own = session.get(AIMonitorAlertRecipient, (alert_id, browser_session_id))
        global_recipient = session.get(AIMonitorAlertRecipient, (alert_id, "*"))
        if own is None and global_recipient is None:
            return False
        now = _now()
        if own is None:
            own = AIMonitorAlertRecipient(
                alert_id=alert_id,
                browser_session_id=browser_session_id,
                acknowledged_at=now,
            )
            session.add(own)
        elif own.acknowledged_at is None:
            own.acknowledged_at = now
        session.flush()
        active = session.scalar(select(func.count()).select_from(
            AIMonitorAlertRecipient
        ).where(
            AIMonitorAlertRecipient.alert_id == alert_id,
            AIMonitorAlertRecipient.acknowledged_at.is_(None),
        )) or 0
        alert.status = "active" if active else "acknowledged"
        alert.updated_at = now
        return True


def snapshot(browser_session_id):
    return {
        "thresholds": list_thresholds(),
        "alerts": list_alerts(browser_session_id),
        "timezone": "UTC",
        "calendar_week": "Monday 00:00 UTC through next Monday (exclusive)",
        "missing_costs": (
            "Unbekannte USD-Kosten werden nicht als 0 gezählt. "
            "Bei kumulierten Grenzen wird eine unvollständige Summe nur gewarnt, "
            "wenn die bekannten Kosten den Grenzwert bereits erreichen."
        ),
    }
