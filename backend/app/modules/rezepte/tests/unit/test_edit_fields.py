"""Prüft die Felder, die beim Bearbeiten eines Rezeptes erscheinen."""
from pathlib import Path
import yaml
from frontend.app.modules.rezepte.recipe_edit import RecipeEditView


def test_empty_target_fields_remain_editable():
    """Übernimmt auch leere Zielwerte als sichtbare Formulareingaben."""
    schema = yaml.safe_load((Path(__file__).resolve().parents[6] / "shared/rezepte/schemas/recipe.form.schema.yaml").read_text(encoding="utf-8"))
    data = {"name": "Test", "ingredients": [], "steps": []}
    for name, field in schema["properties"].items():
        if field.get("type") == "string" and data.get(name) is None:
            data[name] = ""
    result = RecipeEditView.form_data(data, schema, schema)
    fields = ("mash_water_l", "sparge_water_l", "target_original_extract_plato",
              "target_final_extract_plato", "target_abv_percent", "target_bitterness_ibu",
              "target_color_ebc")
    assert all(field in result for field in fields)
    assert "assumed_brewhouse_efficiency_percent" not in schema["properties"]
