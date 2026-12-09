"""Thresholds are evaluated against persisted AI usage and delivered per browser."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from backend.database import db
from backend.app.modules.auswertungen.models import (
    AIUsage,
    AIMonitorAlert,
    AIMonitorAlertRecipient,
)
from backend.app.modules.auswertungen.monitoring import (
    MonitorValidationError,
    _calendar_window,
    acknowledge_alert,
    evaluate_usage,
    list_alerts,
    save_threshold,
)
from backend.app.modules.auswertungen.service import usage_detail


SESSION = "1" * 32


def _assert_value(alert, value):
    assert Decimal(alert["value"]) == Decimal(value)


def _threshold(metric, value, **extra):
    values = {
        "metric": metric,
        "value": str(value),
        "feature": "rezepte/chat",
        "window": "request",
    }
    values.update(extra)
    return save_threshold(values)


def _usage(**extra):
    values = {
        "module": "rezepte",
        "operation": "chat",
        "provider": "openrouter",
        "model": "test-model",
        "status": "success",
        "created_at": datetime(2026, 12, 9, 9, 0, 0),
        "attempts": 1,
        "latency_ms": 100,
        "input_tokens": 10,
        "output_tokens": 5,
        "total_tokens": 15,
        "monitor_session_id": SESSION,
        "call_id": uuid4().hex,
        "cost_original": Decimal("0.12"),
        "currency": "USD",
    }
    values.update(extra)
    row = AIUsage(**values)
    db.session.add(row)
    db.session.commit()
    return row


@pytest.mark.parametrize(("metric", "value", "fields"), [
    ("attempts", "2", {"attempts": 2}),
    ("latency_ms", "100", {"latency_ms": 100}),
    ("cost_per_request_usd", "0.12", {"cost_original": Decimal("0.12")}),
    ("input_tokens", "10", {"input_tokens": 10}),
    ("output_tokens", "5", {"output_tokens": 5}),
    ("total_tokens_per_request", "15", {"total_tokens": 15}),
])
def test_request_thresholds_fire_at_boundary_and_deduplicate(app, metric, value, fields):
    _threshold(metric, value)
    row = _usage(**fields)
    evaluate_usage(row.id)
    evaluate_usage(row.id)
    alerts = list_alerts(SESSION)
    assert len(alerts) == 1
    _assert_value(alerts[0], value)
    assert alerts[0]["status"] == "active"


def test_request_alert_updates_measurement_without_repeating_modal(app):
    _threshold("attempts", "2")
    first = _usage(attempts=2)
    evaluate_usage(first.id)
    later = _usage(attempts=4)
    evaluate_usage(later.id)
    alerts = list_alerts(SESSION)
    assert len(alerts) == 1
    _assert_value(alerts[0], "4")
    assert alerts[0]["request_id"] == later.call_id


def test_rolling_error_rate_and_p95_obey_minimum_requests(app):
    _threshold(
        "error_rate", "50", window="rolling", window_seconds=300,
        minimum_requests=2,
    )
    _threshold(
        "p95_latency_ms", "190", window="rolling", window_seconds=300,
        minimum_requests=2,
    )
    failed = _usage(
        status="failed", latency_ms=100,
        created_at=datetime(2026, 12, 9, 9, 1, 0),
    )
    evaluate_usage(failed.id)
    assert list_alerts(SESSION) == []
    success = _usage(
        latency_ms=200,
        created_at=datetime(2026, 12, 9, 9, 5, 30),
    )
    evaluate_usage(success.id)
    alerts = list_alerts(SESSION)
    assert {item["metric"] for item in alerts} == {"error_rate", "p95_latency_ms"}
    assert {Decimal(item["value"]) for item in alerts} == {
        Decimal("50"), Decimal("200")
    }


def test_aggregate_cost_uses_exact_usd_and_unknown_costs_are_not_zero(app):
    _threshold("cost_usd", "0.5", feature="", window="day")
    known = _usage(cost_original=Decimal("0.20"))
    missing = _usage(cost_original=None, currency=None)
    evaluate_usage(known.id)
    evaluate_usage(missing.id)
    assert list_alerts(SESSION) == []

    db.session.execute(db.update(AIUsage).where(AIUsage.id == missing.id).values(
        cost_original=Decimal("0.30"), currency="USD",
    ))
    db.session.commit()
    evaluate_usage(missing.id)
    alerts = list_alerts(SESSION)
    assert len(alerts) == 1
    assert alerts[0]["value"] == "0.50"
    assert alerts[0]["measurement_complete"] is True


@pytest.mark.parametrize("window", ["hour", "day", "week", "month"])
def test_aggregate_cost_thresholds_fire_at_calendar_window_boundary(app, window):
    _threshold("cost_usd", "0.12", feature="", window=window)
    row = _usage()
    evaluate_usage(row.id)
    alerts = list_alerts(SESSION)
    assert len(alerts) == 1
    assert alerts[0]["value"] == "0.12"
    assert alerts[0]["window_label"].startswith("UTC-Kalender")


def test_known_cost_lower_bound_can_alert_but_is_marked_incomplete(app):
    _threshold("cost_usd", "0.3", feature="", window="day")
    known = _usage(cost_original=Decimal("0.30"))
    _usage(cost_original=None, currency=None)
    evaluate_usage(known.id)
    alert = list_alerts(SESSION)[0]
    _assert_value(alert, "0.30")
    assert alert["measurement_complete"] is False


def test_downward_cost_correction_resolves_but_keeps_existing_warning(app):
    _threshold("cost_usd", "0.3", feature="", window="day")
    row = _usage(cost_original=Decimal("0.40"))
    evaluate_usage(row.id)
    warning = list_alerts(SESSION)[0]
    assert warning["status"] == "active"

    db.session.execute(db.update(AIUsage).where(AIUsage.id == row.id).values(
        cost_original=Decimal("0.20"),
    ))
    db.session.commit()
    evaluate_usage(row.id)

    warning = list_alerts(SESSION)[0]
    assert warning["status"] == "resolved"
    assert Decimal(warning["value"]) == Decimal("0.20")
    assert list_alerts(SESSION, active_only=True) == []
    assert db.session.get(AIMonitorAlert, warning["id"]) is not None


def test_missing_cost_after_resolution_marks_existing_warning_incomplete(app):
    _threshold("cost_usd", "0.3", feature="", window="day")
    row = _usage(cost_original=Decimal("0.40"))
    evaluate_usage(row.id)
    warning_id = list_alerts(SESSION)[0]["id"]

    db.session.execute(db.update(AIUsage).where(AIUsage.id == row.id).values(
        cost_original=Decimal("0.20"),
    ))
    db.session.commit()
    evaluate_usage(row.id)
    assert list_alerts(SESSION)[0]["status"] == "resolved"

    missing = _usage(cost_original=None, currency=None)
    evaluate_usage(missing.id)
    warning = list_alerts(SESSION)[0]
    assert warning["id"] == warning_id
    assert warning["status"] == "incomplete"
    assert warning["measurement_complete"] is False
    assert Decimal(warning["value"]) == Decimal("0.20")


def test_request_cost_threshold_does_not_treat_missing_cost_as_zero(app):
    _threshold("cost_per_request_usd", "0")
    row = _usage(cost_original=None, currency=None)
    evaluate_usage(row.id)
    assert list_alerts(SESSION) == []


def test_late_token_usage_is_re_evaluated_and_failed_or_aborted_requests_are_counted(app):
    _threshold("total_tokens", "15", feature="", window="day")
    pending = _usage(total_tokens=None, input_tokens=None, output_tokens=None)
    evaluate_usage(pending.id)
    assert list_alerts(SESSION) == []

    db.session.execute(db.update(AIUsage).where(AIUsage.id == pending.id).values(
        input_tokens=10, output_tokens=5, total_tokens=15,
    ))
    db.session.commit()
    evaluate_usage(pending.id)
    _assert_value(list_alerts(SESSION)[0], "15")

    _threshold("attempts", "2")
    for status in ("failed", "aborted"):
        row = _usage(status=status, attempts=2)
        evaluate_usage(row.id)
        assert any(alert["request_id"] == row.call_id for alert in list_alerts(SESSION))


def test_late_provider_usage_repair_re_evaluates_monitoring(app, monkeypatch):
    from backend import repair_ai_usage

    _threshold("total_tokens", "15", feature="", window="day")
    row = AIUsage(
        module="rezepte",
        operation="chat",
        provider="openrouter",
        model="test-model",
        status="success",
        created_at=datetime(2026, 12, 9, 9),
        monitor_session_id=SESSION,
        call_id=uuid4().hex,
        request_id="provider-request",
    )
    db.session.add(row)
    db.session.commit()

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def raise_for_status(self):
            pass

        def json(self):
            return {"data": {
                "id": "provider-request",
                "native_tokens_prompt": 10,
                "native_tokens_completion": 5,
                "total_cost": "0.12",
            }}

    monkeypatch.setattr(repair_ai_usage, "has_provider_key", lambda _: True)
    monkeypatch.setattr(repair_ai_usage, "request_ai", lambda *args, **kwargs: Response())
    result = repair_ai_usage.repair()
    assert result["changed"] == 1
    db.session.refresh(row)
    assert row.total_tokens == 15
    assert row.cost_original == Decimal("0.12")
    assert list_alerts(SESSION)[0]["value"] == "15"


def test_calendar_windows_are_utc_and_week_starts_monday():
    timestamp = datetime(2026, 1, 1, 12, 34, 56)
    assert _calendar_window(timestamp, "hour") == (
        datetime(2026, 1, 1, 12), datetime(2026, 1, 1, 13)
    )
    assert _calendar_window(timestamp, "day") == (
        datetime(2026, 1, 1), datetime(2026, 1, 2)
    )
    assert _calendar_window(timestamp, "week") == (
        datetime(2025, 12, 29), datetime(2026, 1, 5)
    )
    assert _calendar_window(timestamp, "month") == (
        datetime(2026, 1, 1), datetime(2026, 2, 1)
    )


def test_acknowledgement_is_session_scoped_and_keeps_warning(app):
    _threshold("attempts", "1")
    row = _usage()
    evaluate_usage(row.id)
    warning = list_alerts(SESSION)[0]
    assert list_alerts("2" * 32) == []
    assert acknowledge_alert(warning["id"], "2" * 32) is False
    assert acknowledge_alert(warning["id"], SESSION) is True
    assert list_alerts(SESSION)[0]["status"] == "acknowledged"
    assert list_alerts(SESSION, active_only=True) == []
    assert db.session.scalar(db.select(AIMonitorAlert).where(
        AIMonitorAlert.id == warning["id"]
    )) is not None
    assert db.session.scalar(db.select(AIMonitorAlertRecipient).where(
        AIMonitorAlertRecipient.alert_id == warning["id"],
        AIMonitorAlertRecipient.browser_session_id == SESSION,
    )).acknowledged_at is not None


def test_request_detail_exposes_usage_metadata_without_content(app):
    row = _usage()
    result = usage_detail(row.call_id)
    assert result["request_id"] == row.call_id
    assert result["cost_usd"] == str(row.cost_original)
    assert result["feature"] == "rezepte/chat"
    assert "prompt" not in result and "response" not in result
    assert usage_detail("missing-request") is None


def test_concurrent_evaluation_keeps_one_warning_instance(app):
    threshold = _threshold("attempts", "1")
    row = _usage()
    usage_id = row.id

    def run():
        with app.app_context():
            evaluate_usage(usage_id)

    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(lambda _: run(), range(4)))
    assert db.session.scalar(db.select(db.func.count()).select_from(
        AIMonitorAlert
    ).where(AIMonitorAlert.threshold_id == threshold["id"])) == 1


def test_threshold_validation_rejects_bad_windows_and_duplicate_scope(app):
    with pytest.raises(MonitorValidationError):
        _threshold("p95_latency_ms", "100", window="rolling", window_seconds=10)
    _threshold("attempts", "2")
    with pytest.raises(MonitorValidationError):
        _threshold("attempts", "3")


@pytest.mark.parametrize("metric", [
    "attempts", "latency_ms", "input_tokens", "output_tokens",
    "total_tokens_per_request", "total_tokens",
])
def test_count_and_duration_thresholds_must_be_integers(app, metric):
    with pytest.raises(MonitorValidationError, match="ganze Zahlen"):
        _threshold(metric, "2.00000056004", feature="", window=(
            "day" if metric == "total_tokens" else "request"
        ))


def test_decimal_threshold_precision_is_metric_specific(app):
    saved = _threshold(
        "cost_per_request_usd", "0.01", feature="",
    )
    assert Decimal(saved["value"]) == Decimal("0.01")
    trailing_zero = _threshold(
        "cost_usd", "1.2300", feature="", window="day",
    )
    assert Decimal(trailing_zero["value"]) == Decimal("1.23")
    with pytest.raises(MonitorValidationError, match="2 Nachkommastellen"):
        _threshold("cost_per_request_usd", "0.001")
    with pytest.raises(MonitorValidationError, match="2 Nachkommastellen"):
        _threshold("cost_usd", "1.231", feature="", window="day")

    rate = _threshold(
        "error_rate", "0.33", feature="",
        window="rolling", window_seconds=300, minimum_requests=1_000_000,
    )
    assert Decimal(rate["value"]) == Decimal("0.33")
    with pytest.raises(MonitorValidationError, match="2 Nachkommastellen"):
        _threshold("error_rate", "0.001", window="rolling", window_seconds=300)
