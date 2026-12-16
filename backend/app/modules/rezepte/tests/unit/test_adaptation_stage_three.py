from decimal import Decimal

import pytest

from backend.app.modules.rezepte.application.adaptation import adapt, water_limit
from backend.app.modules.rezepte.application.adaptation_service import merge_amounts


def sample():
    return {"id": 1, "mash_water_l": "20", "sparge_water_l": "10",
            "ingredients": [{"position": 1, "name": "Malz", "amount": "5", "unit": "kg"}],
            "steps": [{"position": 1, "name": "Rast", "additions": [{"position": 1, "ingredient_position": 1, "amount": "5"}]}]}


def profile():
    return {"max_brewing_water_l": "60", "max_mash_l": "45", "max_kettle_l": "50"}


def test_uses_full_limit_and_scales_additions():
    result = adapt(sample(), profile())
    assert (result["mash_water_l"], result["sparge_water_l"]) == ("40.000", "20.000")
    assert result["ingredients"][0]["amount"] == "10.0000"
    assert result["steps"][0]["additions"][0]["amount"] == "10.0000"
    assert any("Kochkesselgrenze nicht sicher" in warning for warning in result["warnings"])


def test_lower_limit_and_rounding():
    result = adapt(sample(), profile(), "41")
    assert Decimal(result["mash_water_l"]) + Decimal(result["sparge_water_l"]) == Decimal("41")
    assert water_limit(profile(), "41") == Decimal("41")


@pytest.mark.parametrize("value", ["61", "0", "NaN", "Infinity", "-1"])
def test_rejects_bad_limit(value):
    with pytest.raises(ValueError):
        adapt(sample(), profile(), value)


def test_mash_water_alone_reaches_kettle():
    with pytest.raises(ValueError, match="Maischevolumen"):
        adapt(sample(), {**profile(), "max_mash_l": "40"})


def test_rejects_tampered_water_and_assignments():
    result = adapt(sample(), profile())
    with pytest.raises(ValueError, match="Wassermengen"):
        merge_amounts(adapt(sample(), profile()), {**result, "mash_water_l": "41"})
    changed = {**result, "steps": [{**result["steps"][0], "additions": [{"position": 1, "ingredient_position": 9, "amount": "10"}]}]}
    with pytest.raises(ValueError, match="Zugabenzuordnung"):
        merge_amounts(adapt(sample(), profile()), changed)
    too_little = {**result, "ingredients": [{**result["ingredients"][0], "amount": "1"}]}
    with pytest.raises(ValueError, match="Zugaben überschreiten"):
        merge_amounts(adapt(sample(), profile()), too_little)
