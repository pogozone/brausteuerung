"""Locale-aware output formatting for statistics pages."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext


def german_number(value, unit=None, places=None):
    """Formats counts as integers and money/percentages to two decimal places."""
    if value is None:
        return "unbekannt"
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return str(value)
    if not number.is_finite():
        return str(value)
    if places is None:
        places = 2 if unit in ("USD", "EUR", "€", "%") else 0
    with localcontext() as context:
        context.prec = max(context.prec, len(number.as_tuple().digits) + 2)
        rounded = number.quantize(
            Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP
        )
    formatted = format(rounded, f",.{places}f")
    return formatted.replace(",", "\0").replace(".", ",").replace("\0", ".")


def german_datetime(value):
    """Formats timestamps in German day-month-year order and explicit UTC."""
    if value is None:
        return "unbekannt"
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )
    except (TypeError, ValueError):
        return str(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%d.%m.%Y, %H:%M:%S UTC")
