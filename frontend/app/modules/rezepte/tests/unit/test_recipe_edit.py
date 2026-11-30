"""Formulardaten werden ohne Flask, Netzwerk oder Datenbank umgewandelt."""
from frontend.app.modules.rezepte.recipe_edit import RecipeEditView


def test_form_fields_refs_arrays_and_nulls():
    schema={"type":"object","properties":{
        "name":{"type":"string"},"ingredients":{"type":"array","items":{"$ref":"#/definitions/ingredient"}}},
        "definitions":{"ingredient":{"type":"object","properties":{"name":{"type":"string"},"amount":{"type":"string"}}}}}
    data={"id":99,"name":"Pils","ingredients":[{"id":1,"name":"Malz","amount":"5"},{"name":"Hopfen","amount":None}]}
    result=RecipeEditView.form_data(data,schema,schema)
    assert result=={"name":"Pils","ingredients":[{"name":"Malz","amount":"5"},{"name":"Hopfen"}]}
    assert data["ingredients"][0]["id"]==1
