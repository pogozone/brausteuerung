"""Chat access rules and transparent context estimates."""
from backend.app.modules.rezepte.application.context_usage import estimate_context
from backend.app.modules.rezepte.application.tool_dispatcher import ToolDispatcher
from backend.app.modules.rezepte.application import tool_dispatcher


def test_context_estimate_without_invented_limit(monkeypatch):
    monkeypatch.delenv("AI_CONTEXT_WINDOW_TOKENS", raising=False)
    data = estimate_context({"messages": [{"role": "system", "content": "Anweisung"},
        {"role": "system", "content": "[Rezept Lager]"},
        {"role": "user", "content": "Pils"},
        {"role": "tool", "content": "Ergebnis"}]})
    assert data["context_window_tokens"] is None
    assert data["context_usage_percent"] is None
    assert all(value > 0 for value in data["estimated_parts"].values())
    monkeypatch.setenv("AI_CONTEXT_WINDOW_TOKENS", "1000")
    assert estimate_context({"messages": []})["context_usage_percent"] == 0


def test_recipe_tools_cannot_escape_selection(monkeypatch):
    hit = {"recipe_id": 9, "version_id": 12, "name": "Pils", "version": 2,
           "score": 0.8, "text": "privater Rezepttext"}
    assert ToolDispatcher.execute("search_recipes", "{}", None)["error"]["code"] == "RAG_DISABLED"
    assert ToolDispatcher.execute("get_recipe_details", '{"version_id":13}', {12: hit})["error"]["code"] == "RECIPE_NOT_ALLOWED"
    assert ToolDispatcher.execute("search_recipes", "{}", {12: hit}) == [
        {key: value for key, value in hit.items() if key != "text"}]
    monkeypatch.setattr(tool_dispatcher, "get_recipe",
                        lambda recipe_id, version: {"recipe_id": recipe_id, "version": version})
    result = ToolDispatcher.execute("get_recipe_details", '{"version_id":12}', {12: hit})
    assert result["recipe"] == {"recipe_id": 9, "version": 2}
    assert result["source"]["name"] == "Pils"


def test_tool_followup_emits_request_and_usage(schema_app, monkeypatch):
    import json
    from backend.app.modules.rezepte.application.brauknecht_controller import BrauknechtController

    class Stream:
        def __init__(self, chunks):
            self.chunks = chunks
        def iter_lines(self, **kwargs):
            for chunk in self.chunks:
                yield b"data: " + (json.dumps(chunk).encode() if isinstance(chunk, dict) else chunk)
        def close(self):
            pass

    call = {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call-1",
        "function": {"name": "search_recipes", "arguments": "{}"}}]}, "finish_reason": "tool_calls"}]}
    final = {"choices": [{"delta": {"content": "Erledigt"}, "finish_reason": "stop"}]}
    streams = iter([Stream([call, b"[DONE]"]),
                    Stream([{"usage": {"prompt_tokens": 30, "completion_tokens": 5}, "choices": []}, final, b"[DONE]"])])
    controller = BrauknechtController([{"role": "user", "content": "Pils"}],
        tools_enabled=True, selected_tools=["search_recipes"], allowed_recipes={})
    def open_stream(*args, **kwargs):
        controller.client.last_payload = {"messages": controller.messages, "model": "test"}
        return next(streams)
    monkeypatch.setattr(controller.client, "open_stream", open_stream)
    events = b"".join(controller.generate(controller.open_stream())).decode()
    assert 'event: request' in events
    assert 'event: usage' in events
    assert '"completion_tokens": 5' in events
    assert '"name": "search_recipes"' in events
    assert events.endswith("data: [DONE]\n\n")
