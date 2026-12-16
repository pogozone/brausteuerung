"""Statistikoberfläche verwendet reale SQL-Auswertung und Backend-API."""
from decimal import Decimal
from datetime import datetime, timezone
import requests
from backend.database import db
from backend.app.modules.auswertungen.models import AITrace, AITraceSpan, AIUsage


def test_usage_visible_through_frontend(front,http_backend,saved_recipe):
    db.session.add(AIUsage(module="rezepte",operation="chat",provider="openrouter",model="test",status="success",
        input_tokens=100,output_tokens=50,total_tokens=150,cost_original=Decimal("0.002"),currency="USD",cost_eur=Decimal("0.0018")))
    db.session.commit()
    response=front.test_client().get("/auswertungen/berichte/")
    assert response.status_code==200
    assert "150" in response.text and "0,002000 USD" in response.text and "0,001800 €" in response.text


def test_invalid_filter_visible(front,http_backend):
    response=front.test_client().get("/auswertungen/berichte/?from=wrong")
    assert response.status_code==400 and 'role="alert"' in response.text


def test_trace_list_and_detail_use_statistics_navigation(front, http_backend):
    trace_id = "a" * 32
    span_id = "b" * 32
    db.session.add(AITrace(
        trace_id=trace_id, feature="recipe_chat",
        started_at=datetime.now(timezone.utc).replace(tzinfo=None),
        status="success", duration_ms=25,
    ))
    db.session.add(AITraceSpan(
        span_id=span_id, trace_id=trace_id, name="chat.response.process",
        started_at=datetime.now(timezone.utc).replace(tzinfo=None),
        status="success", duration_ms=10,
        attributes={"message_count": 1},
    ))
    db.session.add(AIUsage(
        module="rezepte", operation="chat", provider="openrouter",
        model="test-model", status="success", trace_id=trace_id,
        input_tokens=3, output_tokens=2, total_tokens=5,
        cost_original=Decimal("0.001"), currency="USD",
    ))
    db.session.commit()
    client = front.test_client()
    listing = client.get("/auswertungen/traces/")
    assert listing.status_code == 200 and trace_id in listing.text
    assert "Hardware" in listing.text and "Rezeptumwandlung" in listing.text
    assert f"/auswertungen/traces/{trace_id}" in listing.text
    detail = client.get(f"/auswertungen/traces/{trace_id}")
    assert detail.status_code == 200
    assert "chat.response.process" in detail.text and "message_count" in detail.text
    assert "Was bedeuten Trace, Span, Generation und Event?" in detail.text


def test_dashboard_usage_records_have_trace_links(front, http_backend):
    response = front.test_client().get("/auswertungen/")
    assert response.status_code == 200
    assert 'data-trace-prefix="/auswertungen/traces/"' in response.text
    script = front.test_client().get("/auswertungen/static/js/dashboard.js")
    assert script.status_code == 200 and "x.trace_id" in script.text


def test_dashboard_proxy_returns_json_for_html_backend_error(front, monkeypatch, response_factory):
    upstream = response_factory(
        raw=b"<!doctype html><title>Not Found</title>",
        status=404,
        headers={"Content-Type": "text/html"},
    )
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: upstream)
    response = front.test_client().get("/auswertungen/dashboard-data")
    assert response.status_code == 502 and response.is_json
    assert "JSON" in response.json["error"]
