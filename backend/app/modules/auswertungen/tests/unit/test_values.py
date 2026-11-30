"""Zahlen und reine Kostenrechnung ohne Datenbankzugriffe."""
from decimal import Decimal
from uuid import uuid4
import pytest
from backend.app.modules.auswertungen.recording import number, conversation_id, UsageRecorder
from backend.app.modules.auswertungen.service import serialized


@pytest.mark.parametrize("value", [None,"bad","NaN","Infinity","-1",{},True])
def test_invalid_number(value):
    assert number(value) is None


@pytest.mark.parametrize("value", ["0","1.123456",1])
def test_exact_number(value):
    assert number(value)==Decimal(str(value))


def test_serialized_preserves_null_and_decimal():
    assert serialized({"cost":Decimal("0.0001"),"tokens":None})=={"cost":"0.0001","tokens":None}


def test_conversation_id_validation(schema_app):
    assert conversation_id() is None
    identifier=str(uuid4())
    with schema_app.test_request_context(json={"conversation_id":identifier}):assert conversation_id()==identifier
    with schema_app.test_request_context(json={"conversation_id":"bad"}):assert conversation_id() is None


def test_cost_zero_and_unconfigured_tariff(tmp_path):
    recorder=UsageRecorder.__new__(UsageRecorder)
    recorder.provider="openrouter";recorder.model="test";recorder.shared_dir=tmp_path
    assert recorder.costs({"cost":0},100,20)==(Decimal(0),"provider")
    assert recorder.costs({},None,20)==(None,None)
