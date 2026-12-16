"""Aggregiert Kennzahlen und Verbrauch mit portablen SQL-Abfragen."""
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from flask import current_app
from sqlalchemy import func, case, extract
from backend.database import db
from .models import AITrace, AITraceSpan, AIUsage
from .registry import STATISTICS


def overview():
    """Erkennt Modulverzeichnisse und tatsächlich registrierte Backend-APIs."""
    root = Path(__file__).resolve().parents[1]
    names = sorted(path.name for path in root.iterdir()
                   if path.is_dir() and (path / "__init__.py").exists())
    api_names = {rule.rule.split("/")[3] for rule in current_app.url_map.iter_rules()
                 if rule.rule.startswith("/api/v1/") and len(rule.rule.split("/")) > 3}
    return {
        "modules_present": len(names),
        "modules_with_api": len(set(names) & api_names),
        "modules": [{"name": name, "api_registered": name in api_names} for name in names],
        "statistics": {name: handler() for name, handler in STATISTICS.items()},
    }


def serialized(row):
    """Erhält unbekannte Summen als null und Geld als Dezimalstring."""
    return {key: str(value) if isinstance(value, Decimal) else value
            for key, value in row.items()}


def usage(arguments):
    """Filtert in UTC und gruppiert wahlweise nach Monat, Chat, Modul oder Modell."""
    group = arguments.get("group_by", "month")
    if group not in ("month", "chat", "module", "model", "operation"):
        raise ValueError("Ungültige Gruppierung.")
    try:
        limit = int(arguments.get("limit", 100))
        offset = int(arguments.get("offset", 0))
    except (ValueError, TypeError):
        raise ValueError("limit und offset müssen ganze Zahlen sein.") from None
    if not 1 <= limit <= 500 or offset < 0:
        raise ValueError("limit muss 1–500 sein; offset mindestens 0.")
    filters = []
    boundaries = {}
    for parameter, operator in (("from", "start"), ("to", "end")):
        value = arguments.get(parameter)
        if value:
            try:
                boundaries[operator] = datetime.combine(date.fromisoformat(value), datetime.min.time())
            except (ValueError, TypeError):
                raise ValueError("Datumsformat: YYYY-MM-DD; to ist exklusiv.") from None
    if "start" in boundaries:
        filters.append(AIUsage.created_at >= boundaries["start"])
    if "end" in boundaries:
        filters.append(AIUsage.created_at < boundaries["end"])
    if len(boundaries) == 2 and boundaries["start"] >= boundaries["end"]:
        raise ValueError("from muss vor to liegen.")
    for name in ("module", "model", "provider", "conversation_id"):
        if arguments.get(name):
            filters.append(getattr(AIUsage, name) == arguments[name])

    def count_if(condition, label):
        return func.coalesce(func.sum(case((condition, 1), else_=0)), 0).label(label)

    aggregates = [
        func.count(AIUsage.id).label("requests"),
        func.sum(AIUsage.input_tokens).label("input_tokens"),
        func.sum(AIUsage.output_tokens).label("output_tokens"),
        func.sum(AIUsage.total_tokens).label("total_tokens"),
        func.sum(AIUsage.cost_eur).label("cost_eur"),
        func.sum(case((AIUsage.currency == "USD", AIUsage.cost_original), else_=None)).label("cost_usd"),
        count_if(AIUsage.cost_original.is_(None), "unknown_original_costs"),
        count_if(AIUsage.total_tokens.is_(None), "unknown_tokens"),
        count_if(AIUsage.cost_eur.is_(None), "unknown_costs"),
        count_if(AIUsage.cost_source == "estimate", "estimated_costs"),
        count_if(AIUsage.status == "failed", "failed"),
        count_if(AIUsage.status == "aborted", "aborted"),
        count_if(AIUsage.status == "pending", "pending"),
    ]
    if group == "month":
        keys = [extract("year", AIUsage.created_at).label("year"),
                extract("month", AIUsage.created_at).label("month")]
        order = [key.desc() for key in keys]
    elif group == "model":
        keys = [AIUsage.provider.label("provider"), AIUsage.model.label("key")]
        order = keys
    else:
        field = "conversation_id" if group == "chat" else group
        keys = [getattr(AIUsage, field).label("key")]
        order = keys
    grouped = db.select(*keys, *aggregates).where(*filters).group_by(*keys)
    rows = db.session.execute(grouped.order_by(*order).offset(offset).limit(limit)).mappings()
    items = []
    for row in rows:
        item = serialized(dict(row))
        if group == "month":
            item["key"] = f"{int(item.pop('year')):04d}-{int(item.pop('month')):02d}"
        items.append(item)
    totals = db.session.execute(db.select(*aggregates).where(*filters)).mappings().one()
    group_count = db.session.scalar(db.select(func.count()).select_from(grouped.subquery()))
    return {"group_by": group, "timezone": "UTC", "to_exclusive": True,
            "totals": serialized(dict(totals)), "items": items,
            "groups": group_count, "limit": limit, "offset": offset}


def usage_detail(request_key):
    """Returns safe metadata for one AI request, without prompts or response text."""
    row = db.session.scalar(db.select(AIUsage).where(AIUsage.call_id == request_key))
    if row is None:
        row = db.session.scalar(
            db.select(AIUsage).where(AIUsage.request_id == request_key)
        )
    if row is None and request_key.isdecimal():
        row = db.session.get(AIUsage, int(request_key))
    if row is None:
        return None
    return {
        "request_id": row.call_id or row.request_id or f"legacy-{row.id}",
        "created_at": row.created_at.isoformat() + "Z",
        "feature": f"{row.module}/{row.operation}",
        "provider": row.provider,
        "model": row.model,
        "prompt_version": row.prompt_version or "unversioned",
        "status": row.status,
        "error_type": row.error_type,
        "attempts": row.attempts,
        "latency_ms": row.latency_ms,
        "input_tokens": row.input_tokens,
        "output_tokens": row.output_tokens,
        "total_tokens": row.total_tokens,
        "cost_usd": (
            str(row.cost_original)
            if row.currency == "USD" and row.cost_original is not None
            else None
        ),
        "trace_id": row.trace_id,
    }


def dashboard(hours=24):
    """Liefert aktuelle KI-Kennzahlen und die letzten Aufrufe ohne Promptdaten."""
    from datetime import timedelta
    if hours not in (24, 168, 720):
        raise ValueError('Zeitraum muss 24, 168 oder 720 Stunden betragen.')
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=hours)
    condition = AIUsage.created_at >= since
    totals = db.session.execute(db.select(
        func.count(AIUsage.id).label('requests'),
        func.coalesce(func.sum(case((AIUsage.status == 'success', 1), else_=0)), 0).label('success'),
        func.coalesce(func.sum(case((AIUsage.status == 'failed', 1), else_=0)), 0).label('failed'),
        func.coalesce(func.sum(case((AIUsage.status == 'pending', 1), else_=0)), 0).label('pending'),
        func.sum(AIUsage.input_tokens).label('input_tokens'),
        func.sum(AIUsage.output_tokens).label('output_tokens'),
        func.sum(case((AIUsage.currency == 'USD', AIUsage.cost_original), else_=None)).label('cost_usd'),
        func.avg(AIUsage.latency_ms).label('avg_latency_ms'),
    ).where(condition)).mappings().one()
    features = db.session.execute(db.select(
        AIUsage.module, AIUsage.operation, func.count(AIUsage.id).label('requests'),
        func.coalesce(func.sum(case((AIUsage.status == 'failed', 1), else_=0)), 0).label('failed'),
        func.sum(case((AIUsage.currency == 'USD', AIUsage.cost_original), else_=None)).label('cost_usd'),
    ).where(condition).group_by(AIUsage.module, AIUsage.operation)
        .order_by(func.count(AIUsage.id).desc()).limit(20)).mappings().all()
    day = func.date(AIUsage.created_at)
    trend = db.session.execute(db.select(
        day.label('day'), func.count(AIUsage.id).label('requests'),
        func.coalesce(func.sum(case((AIUsage.status == 'failed', 1), else_=0)), 0).label('failed'),
    ).where(condition).group_by(day).order_by(day)).mappings().all()
    recent = db.session.scalars(db.select(AIUsage).where(condition)
                                .order_by(AIUsage.created_at.desc(), AIUsage.id.desc()).limit(50)).all()
    return {
        'hours': hours, 'generated_at': datetime.now(UTC).replace(tzinfo=None).isoformat() + 'Z',
        'totals': serialized(dict(totals)),
        'features': [serialized(dict(row)) for row in features],
        'trend': [serialized(dict(row)) for row in trend],
        'recent': [{
            'request_id': row.call_id or row.request_id or f'legacy-{row.id}',
            'time': row.created_at.isoformat() + 'Z',
            'feature': f'{row.module}/{row.operation}',
            'environment': row.environment or 'unbekannt',
            'model': row.model, 'prompt_version': row.prompt_version or 'unversioned',
            'status': row.status,
            'error_type': row.error_type or (
                'none' if row.status in ('success', 'aborted') else 'unbekannt'),
            'attempts': row.attempts if row.attempts is not None else 1,
            'latency_ms': row.latency_ms,
            'input_tokens': row.input_tokens, 'output_tokens': row.output_tokens,
            'cost_usd': str(row.cost_original) if row.currency == 'USD' and row.cost_original is not None else None,
            'trace_id': row.trace_id,
        } for row in recent],
    }


def trace_list(limit=100, offset=0):
    """Returns recent traces with rolled-up data from the canonical usage rows."""
    traces = db.session.scalars(
        db.select(AITrace)
        .order_by(AITrace.started_at.desc(), AITrace.trace_id)
        .offset(offset)
        .limit(limit)
    ).all()
    ids = [row.trace_id for row in traces]
    aggregates = {}
    if ids:
        rows = db.session.execute(db.select(
            AIUsage.trace_id,
            func.min(AIUsage.model).label("model"),
            func.sum(AIUsage.input_tokens).label("input_tokens"),
            func.sum(AIUsage.output_tokens).label("output_tokens"),
            func.sum(AIUsage.total_tokens).label("total_tokens"),
            func.sum(case(
                (AIUsage.currency == "USD", AIUsage.cost_original), else_=None
            )).label("cost_usd"),
        ).where(AIUsage.trace_id.in_(ids)).group_by(AIUsage.trace_id)).mappings()
        aggregates = {row["trace_id"]: serialized(dict(row)) for row in rows}

    return [{
        "trace_id": trace.trace_id,
        "time": trace.started_at.isoformat() + "Z",
        "feature": trace.feature,
        "status": trace.status,
        "duration_ms": trace.duration_ms,
        "error_type": trace.error_type,
        **aggregates.get(trace.trace_id, {}),
    } for trace in traces]


def trace_detail(trace_id):
    """Returns one trace and its spans in chronological order."""
    trace = db.session.get(AITrace, trace_id)
    if trace is None:
        return None
    spans = db.session.scalars(
        db.select(AITraceSpan)
        .where(AITraceSpan.trace_id == trace_id)
        .order_by(AITraceSpan.sequence, AITraceSpan.started_at)
    ).all()
    usages = db.session.scalars(
        db.select(AIUsage)
        .where(AIUsage.trace_id == trace_id)
        .order_by(AIUsage.created_at, AIUsage.id)
    ).all()
    models = sorted({item.model for item in usages if item.model})
    return {
        "trace": {
            "trace_id": trace.trace_id,
            "feature": trace.feature,
            "status": trace.status,
            "started_at": trace.started_at.isoformat() + "Z",
            "ended_at": trace.ended_at.isoformat() + "Z" if trace.ended_at else None,
            "duration_ms": trace.duration_ms,
            "error_type": trace.error_type,
            "model": models[0] if len(models) == 1 else ", ".join(models) if models else None,
            "attributes": trace.attributes or {},
        },
        "spans": [{
            "span_id": item.span_id,
            "parent_span_id": item.parent_span_id,
            "name": item.name,
            "started_at": item.started_at.isoformat() + "Z",
            "ended_at": item.ended_at.isoformat() + "Z" if item.ended_at else None,
            "duration_ms": item.duration_ms,
            "status": item.status,
            "error_type": item.error_type,
            "attributes": item.attributes or {},
            "call_id": item.call_id,
            "request_id": item.request_id,
        } for item in spans],
        "usage": [{
            "call_id": item.call_id,
            "provider_request_id": item.request_id,
            "model": item.model,
            "prompt_version": item.prompt_version,
            "attempts": item.attempts,
            "status": item.status,
            "latency_ms": item.latency_ms,
            "input_tokens": item.input_tokens,
            "output_tokens": item.output_tokens,
            "cost_usd": str(item.cost_original)
            if item.currency == "USD" and item.cost_original is not None else None,
        } for item in usages],
    }
