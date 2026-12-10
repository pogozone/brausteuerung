"""Optional Langfuse exporter for the application's durable trace spans."""
import atexit
from decimal import Decimal, InvalidOperation
import logging
import os
from threading import Lock

logger = logging.getLogger("backend.langfuse")
_flush_lock = Lock()
_flush_registered = set()


def get_langfuse_client():
    """Return the SDK singleton only when both project keys are configured."""
    if not os.getenv("LANGFUSE_PUBLIC_KEY") or not os.getenv("LANGFUSE_SECRET_KEY"):
        return None

    from langfuse import get_client

    client = get_client()
    with _flush_lock:
        identity = id(client)
        if identity not in _flush_registered:
            _flush_registered.add(identity)
            atexit.register(_flush_client, client)
    return client


def _flush_client(client):
    try:
        client.flush()
    except Exception:
        logger.exception("Langfuse-Telemetrie konnte beim Beenden nicht gesendet werden.")


def start_root_observation(client, trace_id, feature, attributes):
    details = root_observation_details(feature)
    metadata = {
        "feature": feature,
        "local_trace_id": trace_id,
        **attributes,
    }
    return client.start_observation(
        trace_context={"trace_id": trace_id},
        **details,
        input={"feature": feature},
        metadata=metadata,
    )


def start_child_observation(parent, trace_id, span_id, name, attributes):
    details = child_observation_details(name, attributes)
    observation_type = details["as_type"]
    metadata = {
        "local_trace_id": trace_id,
        "local_span_id": span_id,
        **attributes,
    }
    parameters = {
        key: attributes[key]
        for key in (
            "temperature",
            "top_p",
            "max_tokens",
            "frequency_penalty",
            "presence_penalty",
            "seed",
        )
        if key in attributes
    }
    arguments = {
        **details,
        "metadata": metadata,
        "input": {"metadata": attributes},
    }
    model = attributes.get("model")
    if observation_type in ("generation", "embedding") and model:
        arguments["model"] = model
    if observation_type in ("generation", "embedding") and parameters:
        arguments["model_parameters"] = parameters
    return parent.start_observation(**arguments)


def root_observation_details(feature):
    return {"name": feature.replace("_", "-"), "as_type": "span"}


def child_observation_details(name, attributes):
    return {
        "name": name.replace("_", "-"),
        "as_type": _observation_type(name, attributes),
    }


def finish_observation(
    observation, *, status, error_type, duration_ms, usage=None
):
    update = {
        "output": {"status": status, "duration_ms": duration_ms},
        "level": "ERROR" if status == "failed" else (
            "WARNING" if status == "aborted" else "DEFAULT"
        ),
    }
    if error_type:
        update["status_message"] = error_type

    metadata = {}
    usage_details = {}
    if usage:
        for key in ("call_id", "request_id", "prompt_version", "cost_source"):
            if usage.get(key) is not None:
                metadata[key] = usage[key]
        for field, key in (
            ("input_tokens", "input"),
            ("output_tokens", "output"),
            ("total_tokens", "total"),
        ):
            value = usage.get(field)
            if type(value) is int and value >= 0:
                usage_details[key] = value
    if metadata:
        update["metadata"] = metadata
    if usage_details:
        update["usage_details"] = usage_details

    cost = usage.get("cost_original") if usage else None
    if cost is not None and usage.get("currency") == "USD":
        try:
            amount = Decimal(str(cost))
            if amount.is_finite() and amount >= 0:
                update["cost_details"] = {"total": float(amount)}
        except (InvalidOperation, ValueError, TypeError):
            logger.warning("Ungültiger USD-Kostenwert für Langfuse übersprungen.")

    observation.update(**update)
    observation.end()


def _observation_type(name, attributes):
    normalized = name.casefold()
    if normalized == "ai.model_attempt":
        return "embedding" if attributes.get("kind") == "embedding" else "generation"
    if "embedding" in normalized:
        return "embedding"
    if any(token in normalized for token in ("qdrant", "retriev", "vector_search")):
        return "retriever"
    return "span"
