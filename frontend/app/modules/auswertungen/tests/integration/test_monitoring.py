from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from backend.database import db
from backend.app.modules.auswertungen.models import AIUsage, AIMonitorAlert
from backend.app.modules.auswertungen.monitoring import evaluate_usage, save_threshold
from frontend.app.formatting import german_datetime, german_number


def test_german_number_and_timestamp_formatting():
    assert german_number("1234.5", "USD") == "1.234,50"
    assert german_number("0.420000000000", "USD") == "0,42"
    assert german_number("120.000000", "Tokens") == "120"
    assert german_datetime("2026-12-09T09:05:06Z") == "09.12.2026, 09:05:06 UTC"


def test_monitoring_warning_is_delivered_acknowledged_and_remains_visible(
    front, client, http_backend,
):
    browser = front.test_client()
    page = browser.get("/auswertungen/monitoring/")
    assert page.status_code == 200
    assert b"data-ai-monitoring" in page.data
    cookie = browser.get_cookie("ai_monitor_session")
    assert cookie is not None
    session_id = cookie.value
    assert http_backend[0][2]["headers"]["X-AI-Monitor-Session"] == session_id

    save_threshold({
        "metric": "attempts",
        "value": "2",
        "feature": "rezepte/chat",
        "window": "request",
    })
    usage = AIUsage(
        module="rezepte",
        operation="chat",
        provider="openrouter",
        model="test-model",
        status="success",
        created_at=datetime(2026, 12, 9, 9),
        attempts=2,
        monitor_session_id=session_id,
        call_id=uuid4().hex,
        cost_original=Decimal("0.12"),
        currency="USD",
    )
    db.session.add(usage)
    db.session.commit()
    evaluate_usage(usage.id)

    pending = browser.get("/auswertungen/monitoring/pending")
    warning = pending.json["items"][0]
    assert warning["request_id"] == usage.call_id
    assert http_backend[-1][2]["headers"]["X-AI-Monitor-Session"] == session_id

    page = browser.get("/auswertungen/monitoring/")
    assert f'id="warning-{warning["id"]}"'.encode() in page.data
    assert f'/auswertungen/requests/{usage.call_id}'.encode() in page.data
    request_page = browser.get(f'/auswertungen/requests/{usage.call_id}')
    assert request_page.status_code == 200
    assert usage.call_id.encode() in request_page.data
    assert b"0,12 USD" in request_page.data
    assert b"09.12.2026, 09:00:00 UTC" in request_page.data
    acknowledged = browser.post(
        f'/auswertungen/monitoring/alerts/{warning["id"]}/ack'
    )
    assert acknowledged.status_code == 200
    assert browser.get("/auswertungen/monitoring/pending").json["items"] == []
    assert db.session.get(AIMonitorAlert, warning["id"]) is not None
    page = browser.get("/auswertungen/monitoring/")
    assert b"Quittiert" in page.data
