"""Quellenabruf und Bildanbieter mit vollständig simuliertem HTTP."""
import base64
import json
from types import SimpleNamespace
import pytest
import requests
from backend.app.modules.hardware.application import research as module
from backend.app.modules.hardware.application.component_images import generate_image


def test_fetch_source_filters_html(monkeypatch,response_factory):
    monkeypatch.setattr(module,"public_url",lambda url:url)
    response=response_factory(raw=b"<p>Pumpe</p><script>hidden</script>",headers={"Content-Type":"text/html"})
    monkeypatch.setattr(requests,"get",lambda *args,**kwargs:response)
    assert module.fetch_source("https://example.org")["text"]=="Pumpe"


@pytest.mark.parametrize("mime,status,raw", [("application/pdf",200,b"bad"),
    ("text/plain",302,b"redirect"),("text/plain",200,b"x"*200_001)])
def test_fetch_source_rejects_bad_response(monkeypatch,response_factory,mime,status,raw):
    monkeypatch.setattr(module,"public_url",lambda url:url)
    response=response_factory(status=status,raw=raw,headers={"Content-Type":mime,"Location":"https://elsewhere.test"})
    monkeypatch.setattr(requests,"get",lambda *args,**kwargs:response)
    with pytest.raises(ValueError):module.fetch_source("https://example.org")


def test_research_with_explicit_sources(app,monkeypatch,response_factory):
    monkeypatch.setenv("AI_MODEL","test");monkeypatch.setenv("OPEN_ROUTER_API_KEY","fake")
    monkeypatch.setenv("AI_PROVIDER","openrouter")
    monkeypatch.setenv("AI_OPENROUTER_CHAT_URL","https://provider.test/chat")
    monkeypatch.setattr(module,"fetch_source",lambda url:{"url":url,"text":"Quelle"})
    response=response_factory({"choices":[{"message":{"content":json.dumps({"name":"Anlage","components":[{"name":"Pumpe"}]})}}]})
    monkeypatch.setattr(requests,"post",lambda *args,**kwargs:response)
    result=module.research({"name":"Test","sources":["https://example.org"]})
    assert result["sources"]==["https://example.org"]
    assert result["components"][0]["image_origin"].startswith("Kein Bild")
    from backend.database import db
    from backend.app.modules.auswertungen.models import AITrace, AITraceSpan, AIUsage
    trace = db.session.scalar(db.select(AITrace).where(
        AITrace.feature == "hardware_research"
    ))
    spans = db.session.scalars(db.select(AITraceSpan).where(
        AITraceSpan.trace_id == trace.trace_id
    )).all()
    usage = db.session.scalars(db.select(AIUsage)).all()
    assert trace.status == "success" and len(usage) == 1
    assert usage[0].trace_id == trace.trace_id
    assert all(item.ended_at is not None and item.trace_id == trace.trace_id
               for item in spans)
    assert any(item.name == "hardware_research.source.fetch" for item in spans)
    assert any(item.call_id == usage[0].call_id for item in spans)


@pytest.mark.parametrize("provider", ["openrouter","openai"])
def test_generate_image_decodes_real_png(app,monkeypatch,response_factory,png,provider):
    monkeypatch.setenv("OPEN_ROUTER_API_KEY","fake");monkeypatch.setenv("OPENAI_API_KEY","fake")
    monkeypatch.setenv(f"AI_{provider.upper()}_IMAGE_URL","https://provider.test/image")
    response=response_factory({"data":[{"b64_json":base64.b64encode(png).decode()}]})
    monkeypatch.setattr(requests,"post",lambda *args,**kwargs:response)
    assert generate_image({"name":"Pumpe","description":None},provider).startswith(b"\x89PNG")
    from backend.database import db
    from backend.app.modules.auswertungen.models import AITrace, AIUsage
    trace = db.session.scalar(db.select(AITrace).where(
        AITrace.feature == "hardware_component_image"
    ))
    from backend.app.modules.auswertungen.models import AITraceSpan
    spans = db.session.scalars(db.select(AITraceSpan).where(
        AITraceSpan.trace_id == trace.trace_id
    )).all()
    usage = db.session.scalars(db.select(AIUsage)).all()
    assert trace.status == "success" and len(usage) == 1
    assert usage[0].trace_id == trace.trace_id
    assert all(item.ended_at is not None and item.trace_id == trace.trace_id
               for item in spans)


@pytest.mark.parametrize("body,status", [({"error":{"message":"blocked"}},403), ({"data":[]},200)])
def test_generate_image_errors(app,monkeypatch,response_factory,body,status):
    monkeypatch.setenv("OPEN_ROUTER_API_KEY","fake")
    monkeypatch.setenv("AI_OPENROUTER_IMAGE_URL","https://provider.test/image")
    monkeypatch.setattr(requests,"post",lambda *args,**kwargs:response_factory(body,status))
    with pytest.raises(ValueError):generate_image({"name":"Pumpe"},"openrouter")
    from backend.database import db
    from backend.app.modules.auswertungen.models import AITrace
    trace = db.session.scalar(db.select(AITrace).where(
        AITrace.feature == "hardware_component_image"
    ))
    assert trace is not None and trace.status == "failed"
