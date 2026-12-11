"""KI-Protokoll, Tool-Schleife und Rezeptumwandlung ohne Anbieterzugriff."""
import json
from copy import deepcopy
import pytest
import requests
from backend.app.modules.rezepte.application.brauknecht_client import BrauknechtClient
from backend.app.modules.rezepte.application.brauknecht_controller import BrauknechtController, sse
from backend.app.modules.rezepte.application.recipe_conversion import RecipeConversion, ConversionError
from backend.app.modules.rezepte.application.sampling import DEFAULTS, save, settings


class Stream:
    """Kleiner SSE-Datenstrom mit überprüfbarem Schließen."""
    def __init__(self,chunks):
        self.chunks=chunks;self.closed=False
    def iter_lines(self,**kwargs):
        for chunk in self.chunks:
            yield b"data: "+(chunk.encode() if isinstance(chunk,str) else json.dumps(chunk).encode())
    def close(self):
        self.closed=True


def test_sse_encoding():
    result=sse({"text":"Ä"},event="tool")
    assert result.startswith(b"event: tool\ndata: ") and result.endswith(b"\n\n")
    assert json.loads(result.decode().split("data: ",1)[1])["text"]=="Ä"


@pytest.mark.parametrize("provider,model,key", [("unknown","test","x"),("openrouter","","x"),("openrouter","test","")])
def test_client_invalid_configuration(app,monkeypatch,provider,model,key):
    monkeypatch.setenv("AI_PROVIDER",provider);monkeypatch.setenv("AI_MODEL",model)
    monkeypatch.setenv("OPEN_ROUTER_API_KEY",key)
    with pytest.raises(ValueError):BrauknechtClient().open_stream([])


def test_controller_plain_stream(schema_app,monkeypatch):
    original=[{"role":"user","content":"Pils?"}]
    controller=BrauknechtController(original)
    original[0]["content"]="mutated"
    assert controller.messages[0]["content"]=="Pils?"
    stream=Stream([{"choices":[{"delta":{"content":"Hallo"},"finish_reason":"stop"}]},"[DONE]"])
    monkeypatch.setattr(controller.client,"open_stream",lambda *args,**kwargs:stream)
    result=b"".join(controller.generate(controller.open_stream()))
    assert b"Hallo" in result and b"[DONE]" in result and stream.closed


@pytest.mark.parametrize("chunks", [[],["bad-json"],
    [{"error":{"message":"failed"}}],
    [{"choices":[{"delta":{},"finish_reason":"length"}]},"[DONE]"]])
def test_controller_errors_do_not_signal_success(schema_app,chunks):
    result=b"".join(BrauknechtController([]).generate(Stream(chunks)))
    assert b"error" in result and b"[DONE]" not in result


def tool_chunk(name="validate_recipe",identifier="call-1"):
    return {"choices":[{"delta":{"tool_calls":[{"index":0,"id":identifier,
        "function":{"name":name,"arguments":'{"recipe":{}}'}}]},"finish_reason":"tool_calls"}]}


def test_tool_round_limits_and_disabled_dispatch(schema_app,monkeypatch):
    for enabled in (False,True):
        controller=BrauknechtController([],tools_enabled=enabled)
        controller.MAX_TOOL_ROUNDS=0
        result=b"".join(controller.generate(Stream([tool_chunk(),"[DONE]"])))
        assert b"error" in result
    controller=BrauknechtController([],tools_enabled=True)
    controller.MAX_TOOL_CALLS=0
    assert b"error" in b"".join(controller.generate(Stream([tool_chunk(),"[DONE]"])))
    controller=BrauknechtController([],tools_enabled=True)
    assert b"error" in b"".join(controller.generate(Stream([tool_chunk(identifier=""),"[DONE]"])))


def test_conversion_full_schema_path(app,recipe_data,monkeypatch):
    monkeypatch.setattr(RecipeConversion,"_collect_response",staticmethod(lambda messages:json.dumps(recipe_data)))
    assert RecipeConversion().convert("Zusammenfassung")["name"]==recipe_data["name"]
    from backend.database import db
    from backend.app.modules.auswertungen.models import AITrace, AITraceSpan
    trace = db.session.scalar(db.select(AITrace).where(
        AITrace.feature == "recipe_conversion"
    ))
    spans = db.session.scalars(db.select(AITraceSpan).where(
        AITraceSpan.trace_id == trace.trace_id
    )).all()
    assert trace.status == "success"
    assert all(item.ended_at is not None and item.trace_id == trace.trace_id
               for item in spans)
    span_ids = {item.span_id for item in spans}
    assert all(item.parent_span_id is None or item.parent_span_id in span_ids
               for item in spans)
    assert {item.name for item in spans} >= {
        "recipe_conversion.action", "recipe_conversion.schema.load",
        "recipe_conversion.prompt.build", "recipe_conversion.response.validate",
    }


@pytest.mark.parametrize("text", ["not-json","[]",'{"error":"Unvollständig"}','{"name":"x","ingredients":"bad"}'])
def test_conversion_rejects_bad_answers(app,monkeypatch,text):
    monkeypatch.setattr(RecipeConversion,"_collect_response",staticmethod(lambda messages:text))
    with pytest.raises(ConversionError):RecipeConversion().convert("Zusammenfassung")


@pytest.mark.parametrize("chunks", [[],["not-json"],[[]],[{"error":{"message":"bad"}}],
    [{"choices":[{"delta":{},"finish_reason":"length"}]},"[DONE]"]])
def test_conversion_stream_errors(app,monkeypatch,chunks):
    stream=Stream(chunks)
    monkeypatch.setattr(BrauknechtClient,"open_stream",lambda *args,**kwargs:stream)
    with pytest.raises(ConversionError):RecipeConversion._collect_response([])
    assert stream.closed


def test_sampling_profiles_load_defaults_and_save_independently(app):
    assert settings() == {
        "chat": {"temperature": "0.7", "top_p": "1.0"},
        "conversion": {"temperature": "0.2", "top_p": "1.0"},
    }

    saved = save({
        "chat": {"temperature": "0.4", "top_p": "0.8"},
        "conversion": {"temperature": "0.3", "top_p": "0.6"},
    })
    assert saved == {
        "chat": {"temperature": "0.4", "top_p": "0.8"},
        "conversion": {"temperature": "0.3", "top_p": "0.6"},
    }
    assert DEFAULTS == {"chat": ("0.7", "1.0"), "conversion": ("0.2", "1.0")}
    assert settings() == saved


def test_sampling_accepts_one_as_one_decimal_and_normalizes_storage(app):
    saved = save({
        "chat": {"temperature": "1", "top_p": "1.0"},
        "conversion": {"temperature": "0.10", "top_p": "1"},
    })
    assert saved["chat"] == {"temperature": "1.0", "top_p": "1.0"}
    assert saved["conversion"] == {"temperature": "0.1", "top_p": "1.0"}


@pytest.mark.parametrize("invalid_profile", [
    {"chat": {"temperature": "1.1", "top_p": "1.0"},
     "conversion": {"temperature": "0.2", "top_p": "1.0"}},
    {"chat": {"temperature": "0.7", "top_p": "1.0"},
     "conversion": {"temperature": "0.2", "top_p": "1.05"}},
])
def test_sampling_save_rejects_values_outside_existing_range(app, invalid_profile):
    with pytest.raises(ValueError) as caught:
        save(invalid_profile)
    assert getattr(caught.value, "fields", [])
    assert "1.1" in str(caught.value) or "1.05" in str(caught.value)


def test_chat_and_conversion_sampling_are_passed_to_request_payload(app, monkeypatch):
    from requests import Response

    save({
        "chat": {"temperature": "0.4", "top_p": "0.8"},
        "conversion": {"temperature": "0.3", "top_p": "0.6"},
    })
    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    monkeypatch.setenv("AI_MODEL", "test-model")
    monkeypatch.setenv("OPEN_ROUTER_API_KEY", "test-key")
    monkeypatch.setenv(
        "AI_OPENROUTER_CHAT_URL",
        "https://openrouter.test/api/v1/chat/completions",
    )

    calls = []

    def fake_request_ai(*args, **kwargs):
        calls.append(kwargs["payload"])
        response = Response()
        response.status_code = 200
        return response

    from backend.app.modules.rezepte.application import brauknecht_client
    monkeypatch.setattr(brauknecht_client, "request_ai", fake_request_ai)
    client = BrauknechtClient()
    client.open_stream([{"role": "user", "content": "Pils"}], operation="chat")
    client.open_stream([{"role": "user", "content": "Pils"}], operation="conversion")

    assert calls[0]["temperature"] == 0.4
    assert calls[0]["top_p"] == 0.8
    assert calls[1]["temperature"] == 0.3
    assert calls[1]["top_p"] == 0.6
