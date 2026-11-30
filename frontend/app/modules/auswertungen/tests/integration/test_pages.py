"""Statistikoberfläche verwendet reale SQL-Auswertung und Backend-API."""
from decimal import Decimal
from backend.database import db
from backend.app.modules.auswertungen.models import AIUsage


def test_usage_visible_through_frontend(front,http_backend,saved_recipe):
    db.session.add(AIUsage(module="rezepte",operation="chat",provider="openrouter",model="test",status="success",
        input_tokens=100,output_tokens=50,total_tokens=150,cost_original=Decimal("0.002"),currency="USD",cost_eur=Decimal("0.0018")))
    db.session.commit()
    response=front.test_client().get("/auswertungen/")
    assert response.status_code==200
    assert "150" in response.text and "0.002000 USD" in response.text and "0.001800 €" in response.text


def test_invalid_filter_visible(front,http_backend):
    response=front.test_client().get("/auswertungen/?from=wrong")
    assert response.status_code==400 and 'role="alert"' in response.text
