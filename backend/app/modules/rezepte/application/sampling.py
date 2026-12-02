"""Sampling-Einstellungen für Rezeptchat und Rezeptumwandlung."""

from backend.database import db
from ..infrastructure.persistence.models import RecipeSampling

VALUES = [f"{index / 10:.1f}" for index in range(11)]
DEFAULTS = {"chat": ("0.7", "1.0"), "conversion": ("0.2", "1.0")}


def settings():
    """Liest beide Profile und verwendet Standardwerte für fehlende Datensätze."""
    result = {key: dict(zip(("temperature", "top_p"), values))
              for key, values in DEFAULTS.items()}
    for row in db.session.scalars(db.select(RecipeSampling)).all():
        if row.profile in result:
            result[row.profile] = {"temperature": row.temperature, "top_p": row.top_p}
    return result


def save(data):
    """Prüft die Select-Werte und speichert beide Profile gemeinsam."""
    if not isinstance(data, dict) or set(data) != set(DEFAULTS):
        raise ValueError("Beide Sampling-Profile sind erforderlich.")
    for profile in DEFAULTS:
        values = data[profile]
        if (not isinstance(values, dict) or set(values) != {"temperature", "top_p"}
                or any(value not in VALUES for value in values.values())):
            raise ValueError("Ungültiger Sampling-Wert; erlaubt sind 0.0 bis 1.0 in 0.1-Schritten.")
    for profile, values in data.items():
        row = db.session.get(RecipeSampling, profile)
        if row is None:
            row = RecipeSampling(profile=profile)
            db.session.add(row)
        row.temperature = values["temperature"]
        row.top_p = values["top_p"]
    db.session.commit()
    return settings()
