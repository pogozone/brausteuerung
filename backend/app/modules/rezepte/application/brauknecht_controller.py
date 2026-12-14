import json
from copy import deepcopy

import requests
from flask import current_app
from sqlalchemy.exc import SQLAlchemyError

from backend.database import db
from backend.app.core.tracing import fail_current_span, span
from .brauknecht_client import BrauknechtClient
from .tool_dispatcher import ToolDispatcher
from .context_usage import estimate_context


def sse(data, event=None):
    prefix = f"event: {event}\n" if event else ""
    payload = json.dumps(data, ensure_ascii=False)
    return f"{prefix}data: {payload}\n\n".encode("utf-8")


class BrauknechtController:
    MAX_TOOL_ROUNDS = 4
    MAX_TOOL_CALLS = 8

    def __init__(self, messages, tools_enabled=False, operation="chat", selected_tools=None, allowed_recipes=None):
        self.messages = deepcopy(messages)
        self.operation = operation
        self.allowed_recipes = allowed_recipes
        self.tools = (
            ToolDispatcher.definitions(selected_tools)
            if tools_enabled
            else None
        )
        self.client = BrauknechtClient()

    def open_stream(self):
        # Vor dem Start der Flask-Antwort öffnen:
        # Verbindungsfehler können dadurch noch als HTTP-Fehler zurückkommen.
        return self.client.open_stream(self.messages, tools=self.tools, operation=self.operation)

    def generate(self, upstream):
        with span("chat.response.process"):
            yield from self._generate(upstream)

    def _generate(self, upstream):
        tool_count = 0

        try:
            for round_number in range(self.MAX_TOOL_ROUNDS + 1):
                calls = {}
                content_parts = []
                finished = False
                finish_reason = None

                try:
                    for line in upstream.iter_lines(chunk_size=1):
                        if not line.startswith(b"data:"):
                            continue

                        raw = line[5:].strip()

                        if raw == b"[DONE]":
                            finished = True
                            break

                        chunk = json.loads(raw)

                        if chunk.get("error"):
                            raise RuntimeError(
                                "Der KI-Anbieter hat die Antwort abgebrochen."
                            )

                        choices = chunk.get("choices") or []
                        if chunk.get("usage"):
                            usage = chunk["usage"]
                            context = estimate_context(self.client.last_payload)
                            reported = usage.get("prompt_tokens") if isinstance(usage, dict) else None
                            yield sse({"provider": usage, "context_window_tokens": context["context_window_tokens"],
                                       "context_usage_percent": round(reported * 100 / context["context_window_tokens"], 1)
                                       if isinstance(reported, int) and context["context_window_tokens"] else None,
                                       "source": "provider"}, event="usage")
                        if not choices:
                            continue

                        choice = choices[0]
                        finish_reason = (
                            choice.get("finish_reason") or finish_reason
                        )
                        delta = choice.get("delta") or {}

                        content = delta.get("content")

                        if isinstance(content, str) and content:
                            content_parts.append(content)

                            # Dasselbe Textformat wie im bisherigen Stream.
                            yield sse({
                                "choices": [{
                                    "delta": {"content": content}
                                }]
                            })

                        for fragment in delta.get("tool_calls") or []:
                            index = fragment["index"]

                            call = calls.setdefault(index, {
                                "id": "",
                                "type": "function",
                                "function": {
                                    "name": "",
                                    "arguments": "",
                                },
                            })

                            if fragment.get("id"):
                                call["id"] = fragment["id"]

                            function = fragment.get("function") or {}
                            call["function"]["name"] += function.get("name") or ""
                            call["function"]["arguments"] += (
                                function.get("arguments") or ""
                            )
                finally:
                    upstream.close()

                if not finished:
                    raise RuntimeError(
                        "Der KI-Stream wurde nicht vollständig empfangen."
                    )

                if finish_reason in ("length", "content_filter", "error"):
                    raise RuntimeError(
                        "Die KI konnte die Antwort nicht vollständig erstellen."
                    )

                if not calls:
                    yield b"data: [DONE]\n\n"
                    return

                if not self.tools:
                    raise RuntimeError(
                        "Das Modell hat einen nicht freigegebenen Tool-Aufruf angefordert."
                    )

                if round_number >= self.MAX_TOOL_ROUNDS:
                    raise RuntimeError(
                        "Die maximale Anzahl an Tool-Runden wurde erreicht."
                    )

                tool_calls = [calls[index] for index in sorted(calls)]

                if tool_count + len(tool_calls) > self.MAX_TOOL_CALLS:
                    raise RuntimeError(
                        "Die maximale Anzahl an Tool-Aufrufen wurde erreicht."
                    )

                ids = [call["id"] for call in tool_calls]

                if not all(ids) or len(ids) != len(set(ids)):
                    raise RuntimeError(
                        "Der KI-Anbieter hat ungültige Tool-Aufrufe geliefert."
                    )

                self.messages.append({
                    "role": "assistant",
                    "content": "".join(content_parts) or None,
                    "tool_calls": tool_calls,
                })

                for call in tool_calls:
                    function = call["function"]
                    if function["name"] not in {
                        definition["function"]["name"] for definition in self.tools
                    }:
                        raise RuntimeError("Das Modell hat ein nicht ausgewähltes Tool aufgerufen.")
                    tool_count += 1

                    yield sse({
                        "state": "started",
                        "name": function["name"],
                        "arguments": function["arguments"],
                    }, event="tool")

                    result = ToolDispatcher.execute(
                        function["name"],
                        function["arguments"],
                        allowed_recipes=self.allowed_recipes,
                    )

                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(result, ensure_ascii=False),
                    })

                    yield sse({
                        "state": "finished",
                        "name": function["name"],
                        "result": result,
                    }, event="tool")

                # Mit den Tool-Ergebnissen erneut das Modell aufrufen.
                upstream = self.open_stream()
                yield sse({"payload": self.client.last_payload,
                           "context": estimate_context(self.client.last_payload)}, event="request")

        except SQLAlchemyError:
            fail_current_span("SQLAlchemyError")
            db.session.rollback()
            current_app.logger.exception("Brauknecht: Datenbankfehler im Tool.")

            yield sse({
                "error": {
                    "message": "Die Rezeptdaten konnten nicht geladen werden."
                }
            })

        except requests.RequestException:
            fail_current_span("RequestException")
            current_app.logger.warning(
                "Brauknecht: KI-Verbindung im Tool-Ablauf fehlgeschlagen."
            )

            yield sse({
                "error": {
                    "message": "Die Verbindung zum KI-Anbieter ist fehlgeschlagen."
                }
            })

        except (RuntimeError, ValueError, KeyError, TypeError) as exc:
            fail_current_span(type(exc).__name__)
            current_app.logger.warning(
                "Brauknecht: Tool-Ablauf abgebrochen: %s", exc
            )

            yield sse({
                "error": {
                    "message": (
                        str(exc)
                        if isinstance(exc, RuntimeError)
                        else "Die KI-Antwort konnte nicht verarbeitet werden."
                    )
                }
            })
