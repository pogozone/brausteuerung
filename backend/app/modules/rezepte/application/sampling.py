"""Sampling-Einstellungen für Rezeptchat und Rezeptumwandlung."""

from decimal import Decimal, InvalidOperation

from backend.database import db
from ..infrastructure.persistence.models import RecipeSampling

VALUES = [f"{index / 10:.1f}" for index in range(11)]
DEFAULTS = {"chat": ("0.7", "1.0"), "conversion": ("0.2", "1.0")}


class SamplingValidationError(ValueError):
    """Validierungsfehler mit konkreten Feldern und eingegebenen Werten."""

    def __init__(self, message, fields=()):
        super().__init__(message)
        self.fields = list(fields)


def _canonical_sampling_value(value):
    if not isinstance(value, (str, int, float)):
        raise InvalidOperation
    if isinstance(value, bool):
        raise InvalidOperation
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise InvalidOperation from None
    if not number.is_finite() or number < 0 or number > 1:
        raise InvalidOperation
    if number * 10 != (number * 10).to_integral_value():
        raise InvalidOperation
    return format(number.quantize(Decimal("0.1")), "f")


def settings():
    """Liest beide Profile und verwendet Standardwerte für fehlende Datensätze."""
    result = {key: dict(zip(("temperature", "top_p"), values))
              for key, values in DEFAULTS.items()}
    for row in db.session.scalars(db.select(RecipeSampling)).all():
        if row.profile in result:
            result[row.profile] = {"temperature": row.temperature, "top_p": row.top_p}
    return result


def save(data):
    """Prüft die Range-Werte und speichert beide Profile gemeinsam."""
    if not isinstance(data, dict) or set(data) != set(DEFAULTS):
        raise ValueError("Beide Sampling-Profile sind erforderlich.")
    normalized = {}
    invalid = []
    for profile in DEFAULTS:
        values = data[profile]
        if not isinstance(values, dict) or set(values) != {"temperature", "top_p"}:
            raise SamplingValidationError(
                "Für jeden Sampling-Wert sind Temperature und Top-P erforderlich.",
                [f"{profile}_temperature", f"{profile}_top_p"],
            )
        normalized[profile] = {}
        for key, value in values.items():
            try:
                normalized[profile][key] = _canonical_sampling_value(value)
            except InvalidOperation:
                invalid.append(
                    f"{profile}_{key}={value if value is not None else 'leer'}"
                )
    if invalid:
        raise SamplingValidationError(
            "Ungültiger Sampling-Wert: "
            + ", ".join(invalid)
            + ". Erlaubt sind Werte von 0.0 bis 1.0 in 0.1-Schritten.",
            [item.rsplit("=", 1)[0] for item in invalid],
        )
    for profile, values in normalized.items():
        row = db.session.get(RecipeSampling, profile)
        if row is None:
            row = RecipeSampling(profile=profile)
            db.session.add(row)
        row.temperature = values["temperature"]
        row.top_p = values["top_p"]
    db.session.commit()
    return settings()
