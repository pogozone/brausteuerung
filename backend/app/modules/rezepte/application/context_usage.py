"""Conservative, labelled estimates for chat request context size."""
import json
import os


def estimate_context(payload):
    messages = payload.get("messages", [])
    groups = {"system": 0, "chat": 0, "rag": 0, "tools": 0}
    for message in messages:
        content = json.dumps(message, ensure_ascii=False)
        if message.get("role") == "tool":
            key = "tools"
        elif message.get("role") == "system":
            key = "rag" if "[Rezept " in content else "system"
        else:
            key = "chat"
        groups[key] += (len(content) + 3) // 4
    tool_specs = ((len(json.dumps(payload["tools"], ensure_ascii=False)) + 3) // 4
                  if payload.get("tools") else 0)
    groups["tools"] += tool_specs
    raw = os.getenv("AI_CONTEXT_WINDOW_TOKENS", "").strip()
    limit = int(raw) if raw.isdigit() and int(raw) > 0 else None
    total = sum(groups.values())
    return {"input_tokens": total, "source": "estimated_chars_div_4",
            "context_window_tokens": limit,
            "context_usage_percent": round(total * 100 / limit, 1) if limit else None,
            "estimated_parts": groups}
