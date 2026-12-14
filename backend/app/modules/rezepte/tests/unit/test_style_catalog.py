import pytest
import json
from backend.app.modules.rezepte.application.recipe_conversion import RecipeConversion
from backend.app.modules.rezepte.application.style_catalog import (
    styles, canonical_style, explicit_style, description_for,
)


def test_catalog_is_complete_and_matches_known_styles(schema_app):
    catalog = styles()
    assert len(catalog) == 128
    assert canonical_style("German Pils", catalog) == "5D German Pils"
    assert canonical_style("31B Alternative Sugar Beer", catalog) == "31B Alternative Sugar Beer"
    assert canonical_style("Pils", catalog) is None
    assert explicit_style("Bierstil: Hazy IPA\nBeschreibung: tropisch", catalog) == "21C Hazy IPA"
    assert explicit_style("**Bierstil:** German Pils", catalog) == "5D German Pils"


def test_description_preserves_facts_and_rejects_empty_recipe():
    recipe = {"name": "Hopfenbier", "ingredients": [{"name": "Pilsner"}, {"name": "Cascade"}]}
    description = description_for(recipe, "")
    assert "Pilsner" in description and "Cascade" in description
    assert description_for({**recipe, "description": "Ein malziges und fruchtiges Bier."}, "") == "Ein malziges und fruchtiges Bier."
    with pytest.raises(ValueError, match="Bierbeschreibung"):
        description_for({"name": "Unklar"}, "kurz")


def test_conversion_requests_description_and_catalog_styles(app, monkeypatch):
    seen = []
    def answer(messages):
        seen.extend(messages)
        return json.dumps({"name": "Lager", "description": "Ein malzbetontes helles Lagerbier.",
                           "beer_style": "4A Munich Helles"})
    monkeypatch.setattr(RecipeConversion, "_collect_response", staticmethod(answer))
    result = RecipeConversion().convert("Ein helles Lager mit malzbetontem Charakter.")
    assert result["description"] == "Ein malzbetontes helles Lagerbier."
    assert result["beer_style"] == "4A Munich Helles"
    prompt = " ".join(message["content"] for message in seen)
    assert "description" in prompt
    assert "4A Munich Helles" in prompt and "31B Alternative Sugar Beer" in prompt
