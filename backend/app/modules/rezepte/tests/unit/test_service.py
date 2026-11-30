"""Validierung und Aufbau eines Rezeptgraphen ohne Datenbankzugriffe."""
from copy import deepcopy
from decimal import Decimal
import pytest
from backend.app.modules.rezepte.application.rezept_service import RecipeService as Service
from backend.app.modules.rezepte.application.recipe_conversion import RecipeConversion, ConversionError
from backend.app.modules.rezepte.application.tool_dispatcher import ToolDispatcher
from backend.app.modules.rezepte.application.tools.recipe_validation import validate_recipe
from backend.app.modules.rezepte.api.chat_archive import validate_messages, validate_runs


@pytest.mark.parametrize("value,expected", [(None,None),("  Pils  ","Pils"),("", "")])
def test_text_optional(value, expected):
    assert Service._text({"name":value}, "name") == expected


@pytest.mark.parametrize("value", [None, " ", 5, [], True])
def test_text_required_rejects_invalid(value):
    with pytest.raises(ValueError):
        Service._text({"name":value}, "name", required=True)


def test_text_limit():
    with pytest.raises(ValueError, match="Höchstens"):
        Service._text({"name":"long"}, "name", limit=3)


@pytest.mark.parametrize("value", [None, ""])
def test_volume_optional(value):
    assert Service._decimal({"v":value}, "v", positive=True) is None


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "abc", {}, True])
def test_decimal_rejects_non_numbers(value):
    with pytest.raises(ValueError):
        Service._decimal({"v":value}, "v")


@pytest.mark.parametrize("value,options", [(None,{"required":True}),("0",{"positive":True}),
                                         ("-1",{"minimum":0}),("101",{"maximum":100})])
def test_decimal_boundaries(value, options):
    with pytest.raises(ValueError):
        Service._decimal({"v":value}, "v", **options)


def test_decimal_exact():
    assert Service._decimal({"v":"0.1000"}, "v") == Decimal("0.1")


@pytest.mark.parametrize("value", [0,-1,True,"1",None,1.5])
def test_positions_reject_invalid_types(value):
    with pytest.raises(ValueError):
        Service._position({"position":value},set())


def test_positions_duplicate():
    seen=set()
    assert Service._position({"position":1},seen)==1
    with pytest.raises(ValueError):
        Service._position({"position":1},seen)


@pytest.mark.parametrize("change", [None, {"unit":"oz"}, {"amount":"0"}, {"alpha_acid_percent":"101"}, {"name":""}])
def test_ingredient_validation(recipe_data, change):
    item = recipe_data["ingredients"][0]
    if change is not None:
        item.update(change)
    with pytest.raises(ValueError):
        Service._ingredients([item if change is not None else None])


@pytest.mark.parametrize("change", [
    {"completion_type":"invalid"}, {"duration_minutes":None},
    {"additions":{}}, {"additions":[None]},
    {"additions":[{"position":1,"ingredient_position":99,"amount":"1"}]},
    {"additions":[{"position":1,"ingredient_position":1,"amount":"6"}]},
    {"additions":[{"position":1,"ingredient_position":1,"amount":"1","addition_after_minutes":"61"}]},
])
def test_step_validation(recipe_data, change):
    ingredients=Service._ingredients(recipe_data["ingredients"])
    recipe_data["steps"][0].update(change)
    with pytest.raises(ValueError):
        Service._steps(recipe_data["steps"],ingredients)


def test_graph_uses_same_ingredient_object(recipe_data):
    ingredients=Service._ingredients(recipe_data["ingredients"])
    steps=Service._steps(recipe_data["steps"],ingredients)
    assert steps[0].additions[0].ingredient is ingredients[1]
    assert steps[0].duration_minutes == Decimal("60")
    with pytest.raises(ValueError):
        Service._steps([None],ingredients)


@pytest.mark.parametrize("name,arguments,code", [
    ("missing","{}","UNKNOWN_TOOL"),("get_recipe",{},"INVALID_ARGUMENTS"),
    ("get_recipe","bad","INVALID_JSON"),("get_recipe","{}","INVALID_ARGUMENTS"),
    ("get_recipe",'{"recipe_id":true}',"INVALID_ARGUMENTS"),
    ("get_recipe",'{"recipe_id":1,"extra":2}',"INVALID_ARGUMENTS"),
])
def test_dispatch_rejects_unregistered_or_invalid(name,arguments,code):
    assert ToolDispatcher.execute(name,arguments)["error"]["code"]==code


def test_dispatch_only_calls_registered_handler(monkeypatch):
    tool=deepcopy(ToolDispatcher.REGISTRY["get_recipe"])
    calls=[]
    tool["handler"]=lambda **kw: calls.append(kw) or {"loaded":True}
    monkeypatch.setitem(ToolDispatcher.REGISTRY,"get_recipe",tool)
    assert ToolDispatcher.execute("get_recipe",'{"recipe_id":1}') == {"loaded":True}
    assert calls==[{"recipe_id":1}]
    assert {d["function"]["name"] for d in ToolDispatcher.definitions()}==set(ToolDispatcher.REGISTRY)


@pytest.mark.parametrize("value", [None, [], [None], [{"role":"tool","content":"x"}],
                                  [{"role":"user","content":""}], [{"role":"assistant","content":"x"}]])
def test_archive_messages_invalid(value):
    with pytest.raises(ValueError):
        validate_messages(value)


def test_archive_runs_preserve_tool_results():
    messages=[{"role":"user","content":"Pils?"}]
    events=[{"state":"started","name":"get_recipe","arguments":"{}"},
            {"state":"finished","name":"get_recipe","result":{"id":1}}]
    run={"messages":messages,"response":"Ja.","events":events}
    assert validate_runs([run])==[run]


@pytest.mark.parametrize("run", [None, {"messages":[]},
    {"messages":[{"role":"user","content":"x"}],"response":""},
    {"messages":[{"role":"user","content":"x"}],"response":"x","events":[None]},
    {"messages":[{"role":"user","content":"x"}],"response":"x","events":[{"name":"x","state":"unknown"}]},
    {"messages":[{"role":"user","content":"x"}],"response":"x","events":[{"name":"x","state":"started","arguments":{}}]},
    {"messages":[{"role":"user","content":"x"}],"response":"x","events":[{"name":"x","state":"finished"}]},
])
def test_archive_runs_invalid(run):
    with pytest.raises(ValueError):
        validate_runs([run])
    with pytest.raises(ValueError):
        validate_runs(None)


@pytest.mark.parametrize("change,code", [
    ("required","REQUIRED"),("schema","SCHEMA_INVALID"),("amount","AMOUNT_EXCEEDED"),
    ("unknown","UNKNOWN_INGREDIENT"),("late","ADDITION_AFTER_END"),
    ("duplicate","DUPLICATE_POSITION"),("duration","DURATION_REQUIRED"),
])
def test_recipe_validator_error_codes(schema_app,recipe_data,change,code):
    if change=="required":recipe_data.pop("name")
    if change=="schema":recipe_data["ingredients"][0]["amount"]="NaN"
    if change=="amount":recipe_data["steps"][0]["additions"][0]["amount"]="5.0001"
    if change=="unknown":recipe_data["steps"][0]["additions"][0]["ingredient_position"]=99
    if change=="late":recipe_data["steps"][0]["additions"][0]["addition_after_minutes"]="60.01"
    if change=="duplicate":recipe_data["steps"].append(deepcopy(recipe_data["steps"][0]))
    if change=="duration":recipe_data["steps"][0].pop("duration_minutes")
    result=validate_recipe(recipe_data)
    assert not result["valid"]
    assert code in {e["code"] for e in result["errors"]}


def test_valid_optional_volume_and_empty_warnings(schema_app,recipe_data):
    assert validate_recipe(recipe_data)["valid"]
    result=validate_recipe({"name":"Pils","ingredients":[],"steps":[]})
    assert result["valid"]
    assert {w["code"] for w in result["warnings"]}=={"NO_INGREDIENTS","NO_STEPS"}


@pytest.mark.parametrize("change", ["ingredient","step","addition","reference"])
def test_conversion_rejects_ambiguous_positions(recipe_data,change):
    if change=="ingredient":recipe_data["ingredients"]*=2
    if change=="step":recipe_data["steps"]*=2
    if change=="addition":recipe_data["steps"][0]["additions"]*=2
    if change=="reference":recipe_data["steps"][0]["additions"][0]["ingredient_position"]=99
    with pytest.raises(ConversionError):
        RecipeConversion._check_positions(recipe_data)
