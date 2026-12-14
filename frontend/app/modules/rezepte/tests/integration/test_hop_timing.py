import json
from decimal import Decimal

import pytest

from backend.app.modules.rezepte.application.brauknecht_client import BrauknechtClient
from backend.app.modules.rezepte.application.tools.recipe_validation import validate_recipe


def addition(minutes=None, *, position=1, remaining=None):
    value = {"position": position, "ingredient_position": 1, "amount": "10"}
    if minutes is not None:
        value["addition_after_minutes"] = minutes
    if remaining is not None:
        value["notes"] = f"{remaining} Minuten vor Kochende"
    return value


def boil(duration, *additions, position=8, instructions=""):
    return {
        "position": position,
        "name": "Hopfenkochen East Kent Goldings",
        "step_type": "boil",
        "duration_minutes": duration,
        "completion_type": "duration",
        "instructions": instructions,
        "additions": list(additions),
    }


@pytest.fixture
def convert(front, http_backend, monkeypatch):
    browser = front.test_client()

    def run(summary, *steps):
        recipe = {
            "name": "Bitter",
            "version_name": "Entwurf",
            "ingredients": [{"position": 1, "ingredient_type": "hop",
                             "name": "East Kent Goldings", "amount": "30", "unit": "g"}],
            "steps": list(steps),
        }

        class Stream:
            def iter_lines(self):
                chunk = {"choices": [{"delta": {"content": json.dumps(recipe)},
                                      "finish_reason": "stop"}]}
                yield b"data: " + json.dumps(chunk).encode()
                yield b"data: [DONE]"

            def close(self):
                pass

        def open_stream(self, messages, *, operation):
            assert operation == "recipe_conversion"
            assert messages[-3]["role"] == "system"
            assert "description" in messages[-3]["content"]
            assert "BJCP-2021" in messages[-3]["content"]
            assert messages[-2]["content"] == summary
            assert "75 im 90-Minuten-Schritt" in messages[-1]["content"]
            return Stream()

        monkeypatch.setattr(BrauknechtClient, "open_stream", open_stream)
        response = browser.post("/rezepte/brauknecht/recipe/", json={"summary": summary})
        assert response.status_code == 200, response.json
        return response.json["recipe"]

    return run


def test_legacy_hop_step_conversion_save_reload_and_render(convert, front):
    instructions = "East Kent Goldings 15 Minuten vor Kochende zugeben."
    recipe = convert(f"**Kochdauer: 90 Minuten**\n{instructions}",
                     boil("15", addition("75"), instructions=instructions))
    step = recipe["steps"][0]
    assert step["duration_minutes"] == "90"
    assert step["additions"][0]["addition_after_minutes"] == "75"
    assert validate_recipe(recipe)["valid"]

    browser = front.test_client()
    saved = browser.post("/rezepte/develop/save/", json=recipe)
    assert saved.status_code == 201, saved.json
    recipe_id = saved.json["recipe_id"]
    loaded = browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"]["steps"][0]
    assert Decimal(loaded["duration_minutes"]) == 90
    assert Decimal(loaded["additions"][0]["addition_after_minutes"]) == 75
    detail = browser.get(f"/rezepte/{recipe_id}/")
    assert detail.status_code == 200
    assert "Schrittdauer" in detail.text
    assert "90 min" in detail.text
    assert "Nach 75 min ab Schrittbeginn" in " ".join(detail.text.split())
    schema = browser.get("/rezepte/form-schema/").json
    assert "ab Schrittbeginn" in schema["definitions"]["addition"]["properties"]["addition_after_minutes"]["title"]


def test_multiple_hops_share_the_full_boil(convert):
    recipe = convert("90 Minuten kochen. Hopfen: 60, 15 und 0 Minuten vor Kochende.",
                     boil("90", addition(remaining=60),
                          addition(position=2, remaining=15), addition(position=3, remaining=0)))
    assert [item["addition_after_minutes"] for item in recipe["steps"][0]["additions"]] == [
        "30", "75", "90",
    ]
    assert validate_recipe(recipe)["valid"]


@pytest.mark.parametrize("heading", ["### Würzekochen (90 Min.)", "| Kochdauer | 90 Minuten |"])
def test_shared_late_hop_gives_use_explicit_duration_in_formatted_summary(convert, heading):
    recipe = convert(
        f"{heading}\nEine Hopfengabe 60 Minuten und zwei je 15 Minuten vor Kochende.",
        boil("15", addition("30", remaining=60),
             addition("75", position=2, remaining=15),
             addition("75", position=3, remaining=15)),
    )
    step = recipe["steps"][0]
    assert step["duration_minutes"] == "90"
    assert [hop["addition_after_minutes"] for hop in step["additions"]] == ["30", "75", "75"]
    assert validate_recipe(recipe)["valid"]


def test_explicit_boil_segments_keep_local_offsets(convert):
    recipe = convert("Kochdauer: 90 Minuten. Erster Abschnitt 60 Minuten, zweiter 30 Minuten.",
                     boil("60", addition("30", remaining=60)),
                     boil("30", addition("15", remaining=15), position=9))
    assert [(step["duration_minutes"], step["additions"][0]["addition_after_minutes"])
            for step in recipe["steps"]] == [("60", "30"), ("30", "15")]
    assert validate_recipe(recipe)["valid"]


@pytest.mark.parametrize("summary", [
    "East Kent Goldings 15 Minuten vor Kochende zugeben.",
    "East Kent Goldings zugeben und 15 Minuten kochen.",
    "Kochdauer: 90 Minuten oder Kochdauer: 60 Minuten. Hopfen 15 Minuten vor Kochende.",
])
def test_unknown_or_ambiguous_duration_requires_a_decision(convert, front, summary):
    recipe = convert(summary, boil("15", addition("75", remaining=15)))
    step = recipe["steps"][0]
    hop = step["additions"][0]
    assert "duration_minutes" not in step
    assert "addition_after_minutes" not in hop
    assert "15 Minuten vor Kochende" in hop["notes"]
    error, = (item for item in validate_recipe(recipe)["warnings"]
              if item["code"] == "UNRESOLVED_ADDITION_TIMING")
    assert error["code"] == "UNRESOLVED_ADDITION_TIMING"
    assert error["path"] == "root.steps.0.additions.0.addition_after_minutes"
    browser = front.test_client()
    saved = browser.post("/rezepte/develop/save/", json=recipe)
    assert saved.status_code == 201, saved.json
    recipe_id = saved.json["recipe_id"]
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == recipe

    step.update(duration_minutes="90", completion_type="duration")
    hop["addition_after_minutes"] = "75"
    assert validate_recipe(recipe)["valid"]
    updated = browser.post(f"/rezepte/develop/update/{recipe_id}/", json=recipe)
    assert updated.status_code == 200
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == recipe



def test_late_addition_is_only_reported_by_explicit_check(convert, front):
    recipe = convert("East Kent Goldings", boil("15", addition("75")))
    browser = front.test_client()
    saved = browser.post("/rezepte/develop/save/", json=recipe)
    assert saved.status_code == 201, saved.json
    recipe_id = saved.json["recipe_id"]
    checked = browser.post(f"/rezepte/develop/check/{recipe_id}/", json=recipe)
    assert checked.status_code == 200
    error, = checked.json["errors"]
    assert error["code"] == "ADDITION_AFTER_END"
    assert error["path"] == "root.steps.0.additions.0.addition_after_minutes"
    assert "Hopfenkochen East Kent Goldings" in error["message"]
    assert "Zugabe 1" in error["message"]
    assert "Minute 75 ab Schrittbeginn" in error["message"] and "Minute 15" in error["message"]
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == recipe


def test_conflicting_in_range_offset_requires_a_decision(convert):
    recipe = convert("Kochdauer: 90 Minuten. Hopfen 15 Minuten vor Kochende.",
                     boil("90", addition("15")))
    hop = recipe["steps"][0]["additions"][0]
    assert "addition_after_minutes" not in hop
    assert "15 Minuten vor Kochende" in hop["notes"]
    assert "KI-Vorschlag: 15 min ab Schrittbeginn" in hop["notes"]
    error, = (item for item in validate_recipe(recipe)["warnings"]
              if item["code"] == "UNRESOLVED_ADDITION_TIMING")
    assert error["code"] == "UNRESOLVED_ADDITION_TIMING"


def test_incomplete_ai_conversion_can_be_saved_as_new_version(convert, front):
    recipe = convert("Ein Bitter. Der Ablauf wird später ergänzt.", {"instructions": "Noch offen"})
    assert recipe["steps"] == [{"instructions": "Noch offen"}]
    browser = front.test_client()
    saved = browser.post("/rezepte/develop/save/", json=recipe)
    assert saved.status_code == 201, saved.json
    recipe_id = saved.json["recipe_id"]
    version = browser.post(f"/rezepte/develop/version/{recipe_id}/", json=recipe)
    assert version.status_code == 201, version.json
    assert version.json["version_name"] == f'{recipe["name"]}.2'
    assert browser.get(f"/rezepte/develop/load/{recipe_id}/").json["recipe"] == {
        **recipe, "version_name": version.json["version_name"]
    }
