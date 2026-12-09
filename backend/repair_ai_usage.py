"""Ergänzt vorhandene Verbrauchseinträge; erzeugt keine neuen KI-Anfragen."""
import argparse
from pathlib import Path

import requests
from dotenv import load_dotenv
from sqlalchemy.orm import Session

from backend.app import create_app
from backend.database import db
from backend.app.modules.auswertungen.models import AIUsage
from backend.app.modules.auswertungen.recording import number
from backend.app.core.ai_config import exchange_rate, has_provider_key
from backend.app.core.ai_http import request_ai


def repair(limit=100):
    """Holt fehlende Anbieterwerte nach und ergänzt fehlende EUR-Beträge."""
    rate = number(exchange_rate())
    if rate == 0:
        rate = None
    key_available = has_provider_key("openrouter")
    changed, unresolved, no_id, no_rate, unavailable = 0, 0, 0, 0, 0
    changed_ids = []
    with Session(db.engine) as session:
        rows = session.scalars(db.select(AIUsage).where(AIUsage.operation != 'generation', db.or_(
            AIUsage.total_tokens.is_(None), AIUsage.cost_original.is_(None),
            AIUsage.cost_eur.is_(None),
        )).order_by(AIUsage.id).limit(limit)).all()
        for row in rows:
            updates = {}
            missing = row.input_tokens is None or row.output_tokens is None or row.cost_original is None
            if missing and row.provider == "openrouter" and row.request_id and key_available:
                try:
                    with request_ai("generation", provider="openrouter",
                                    params={"id": row.request_id}, timeout=(3, 5)) as response:
                        response.raise_for_status()
                        data = response.json().get("data")
                    if isinstance(data, dict) and data.get("id") == row.request_id:
                        for source, fallback, target in (("native_tokens_prompt", "tokens_prompt", "input_tokens"),
                                                         ("native_tokens_completion", "tokens_completion", "output_tokens")):
                            value = data.get(source)
                            if value is None:
                                value = data.get(fallback)
                            if getattr(row, target) is None and isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                                updates[target] = value
                        cost = number(data.get("total_cost"))
                        if row.cost_original is None and cost is not None:
                            updates.update(cost_original=cost, currency="USD", cost_source="provider")
                except (requests.RequestException, ValueError, TypeError, AttributeError):
                    unavailable += 1
            elif missing and row.provider == "openrouter" and (not row.request_id or not key_available):
                no_id += 1
            incoming = updates.get("input_tokens", row.input_tokens)
            outgoing = updates.get("output_tokens", row.output_tokens)
            if row.total_tokens is None and incoming is not None and outgoing is not None:
                updates["total_tokens"] = incoming + outgoing
            cost = updates.get("cost_original", row.cost_original)
            currency = updates.get("currency", row.currency)
            applied_rate = row.exchange_rate or rate
            if row.cost_eur is None and cost is not None and currency == "USD" and applied_rate:
                updates.update(cost_eur=cost * applied_rate, exchange_rate=applied_rate)
            if updates:
                session.execute(db.update(AIUsage).where(AIUsage.id == row.id).values(**updates))
                changed += 1
                changed_ids.append(row.id)
            else:
                unresolved += 1
                if row.cost_eur is None and (not cost or currency == "USD") and not applied_rate:
                    no_rate += 1
        session.commit()
    if changed_ids:
        from backend.app.modules.auswertungen.monitoring import evaluate_usage
        for usage_id in changed_ids:
            evaluate_usage(usage_id)
    return {"checked": len(rows), "changed": changed, "unchanged": unresolved,
            "without_request_id_or_key": no_id, "without_exchange_rate": no_rate,
            "provider_unavailable": unavailable}


def main():
    """Lädt die bestehende Projektkonfiguration und repariert maximal 100 Einträge."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000:
        parser.error("limit muss zwischen 1 und 1000 liegen.")
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    app = create_app()
    with app.app_context():
        result = repair(args.limit)
        print(f"Verbrauch geprüft: {result['checked']}; ergänzt: {result['changed']}.")
        if result["without_exchange_rate"]:
            print(f"Ohne EUR-Kurs: {result['without_exchange_rate']} Einträge. AI_USD_TO_EUR in .env setzen, wenn Eurobeträge gewünscht sind.")
        if result["without_request_id_or_key"]:
            print(f"Ohne Anfrage-ID oder API-Schlüssel: {result['without_request_id_or_key']} Einträge.")
        if result["provider_unavailable"]:
            print(f"Beim Anbieter derzeit nicht abrufbar: {result['provider_unavailable']} Einträge.")


if __name__ == "__main__":
    main()
