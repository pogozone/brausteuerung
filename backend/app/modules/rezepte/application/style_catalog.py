"""Offline BJCP 2021 names corresponding to Beer Style Compendium's BJCP edition."""
import json
import re
import unicodedata
from pathlib import Path

from flask import current_app


def styles():
    location = Path(current_app.config["SHARED_DIR"]) / "rezepte" / "styles" / "bjcp_2021.json"
    with location.open(encoding="utf-8") as source:
        return json.load(source)["styles"]


def normalize(value):
    plain = unicodedata.normalize("NFKD", value.casefold())
    return re.sub(r"\s+", " ", "".join(char for char in plain if not unicodedata.combining(char))).strip()


def canonical_style(value, catalog):
    if not isinstance(value, str) or not value.strip():
        return None
    requested = normalize(value)
    matches = [f"{item['code']} {item['name']}" for item in catalog
               if requested in (normalize(item["code"]), normalize(item["name"]),
                                normalize(f"{item['code']} {item['name']}"))]
    return matches[0] if len(matches) == 1 else None


def labelled_style(summary):
    for line in summary.splitlines():
        match = re.match(r"^\s*(?:\*\*)?(?:bierstil|beer style|stil)\s*:(?:\*\*)?\s*(.*?)\s*$", line, re.I)
        if match:
            value = match.group(1).strip(" *")
            if value and normalize(value) not in {"offen", "unbekannt", "noch offen", "nicht festgelegt"}:
                return value[:100]
    return None


def explicit_style(summary, catalog):
    return canonical_style(labelled_style(summary), catalog)


def description_for(recipe, summary):
    description = recipe.get("description")
    if isinstance(description, str) and len(description.strip()) >= 20:
        return description.strip()
    name = recipe["name"].strip()
    ingredients = [item.get("name", "").strip() for item in recipe.get("ingredients", [])
                   if isinstance(item, dict) and isinstance(item.get("name"), str)
                   and item["name"].strip()]
    if ingredients:
        style = recipe.get("beer_style")
        first = f"{name} ist ein {style} mit " if style else f"{name} ist ein Bierentwurf mit "
        result = first + ", ".join(dict.fromkeys(ingredients[:8])) + "."
        targets = [("Stammwürze", "target_original_extract_plato", "°P"),
                   ("Bittere", "target_bitterness_ibu", "IBU")]
        given = [f"{label} {recipe[key]} {unit}" for label, key, unit in targets
                 if recipe.get(key) not in (None, "")]
        return result + ((" Geplante Werte: " + ", ".join(given) + ".") if given else
                         " Weitere sensorische Merkmale sind noch nicht festgelegt.")
    prose = re.sub(r"\s+", " ", summary).strip()
    if len(prose) >= 30:
        return prose[:800]
    raise ValueError("Für dieses Rezept fehlt eine belastbare Bierbeschreibung. Bitte im Chat ergänzen.")
