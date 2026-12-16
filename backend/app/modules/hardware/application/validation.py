"""Eingaberegeln für Brauanlagen, Standortadressen und Komponenten."""

from decimal import Decimal, InvalidOperation

from .unicode_text import readable

FIELDS = ("name", "manufacturer", "model", "description", "specifications", "sources")
PROFILE_FIELDS = (
    "efficiency_percent",
    "max_mash_l",
    "max_kettle_l",
    "max_brewing_water_l",
    "boiloff_l_per_hour",
    "trub_loss_l",
    "mash_loss_l",
)
ADDRESS_FIELDS = {
    "name": 200,
    "street": 200,
    "postal_code": 30,
    "city": 200,
    "country": 100,
    "phone": 100,
    "email": 254,
}


def validate(data: dict, component: bool = False) -> dict:
    """Prüft Eingaben und übernimmt nur bekannte Felder."""
    if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not data["name"].strip():
        raise ValueError("Ein Name ist erforderlich.")
    values = {key: data[key] for key in FIELDS if key in data}
    values["name"] = data["name"].strip()
    if component and "kind" in data:
        values["kind"] = data["kind"]
    for key in ("specifications", "sources"):
        if key in values and not isinstance(values[key], dict if key == "specifications" else list):
            raise ValueError(f"{key} hat ein ungültiges Format.")
    for key in ("manufacturer", "model", "description", "kind"):
        if key in values and values[key] is not None and not isinstance(values[key], str):
            raise ValueError(f"{key} muss Text sein.")
    if not component and "address" in data:
        address = data["address"]
        if not isinstance(address, dict):
            raise ValueError("Die Standortadresse muss ein Objekt sein.")
        if set(address) - set(ADDRESS_FIELDS):
            raise ValueError("Die Standortadresse enthält unbekannte Felder.")
        for key, limit in ADDRESS_FIELDS.items():
            value = address.get(key, "")
            if not isinstance(value, str) or len(value.strip()) > limit:
                raise ValueError(f"Ungültiges Adressfeld: {key}.")
        values["address"] = {key: address.get(key, "").strip() for key in ADDRESS_FIELDS}
    if not component and "equipment_profile" in data:
        profile = data["equipment_profile"]
        if not isinstance(profile, dict) or set(profile) - set(PROFILE_FIELDS):
            raise ValueError("Ungültiges Anlagenprofil.")
        values["equipment_profile"] = {}
        for key in PROFILE_FIELDS:
            raw = profile.get(key)
            if raw in (None, ""):
                values["equipment_profile"][key] = None
                continue
            try:
                number = Decimal(str(raw))
            except InvalidOperation as exc:
                raise ValueError(f"Ungültiger Wert für {key}.") from exc
            if (
                not number.is_finite()
                or number < 0
                or (key == "efficiency_percent" and not 0 < number <= 100)
            ):
                raise ValueError(f"Ungültiger Wert für {key}.")
            if key in ("max_mash_l", "max_kettle_l", "max_brewing_water_l") and number <= 0:
                raise ValueError(f"{key} muss größer als null sein.")
            values["equipment_profile"][key] = number
    return readable(values)
