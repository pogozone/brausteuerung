"""Normale Anbieterantworten und Datenbankerfassung ohne Netzverbindung."""
import pytest
import requests
from backend.database import db
from backend.app.core.ai_http import post_ai
from backend.app.modules.auswertungen.models import AIUsage


def test_non_streaming_provider_usage(app,monkeypatch,response_factory):
    response=response_factory({"usage":{"prompt_tokens":100,"completion_tokens":20,"cost":0.01}})
    monkeypatch.setattr(requests,"post",lambda *args,**kwargs:response)
    result=post_ai("https://provider.test",provider="openrouter",module="hardware",operation="research",json={"model":"test"})
    assert result.json()["usage"]["prompt_tokens"]==100
    row=db.session.scalar(db.select(AIUsage))
    assert row.total_tokens==120 and row.cost_eur is not None


@pytest.mark.parametrize("raw,status", [(b"bad-json",200),(b"error",403)])
def test_non_streaming_errors_are_recorded(app,monkeypatch,response_factory,raw,status):
    monkeypatch.setattr(requests,"post",lambda *args,**kwargs:response_factory(raw=raw,status=status))
    with pytest.raises((ValueError,requests.HTTPError)):
        post_ai("https://provider.test",provider="openrouter",module="hardware",operation="research",json={"model":"test"})
    assert db.session.scalar(db.select(AIUsage)).status=="failed"
