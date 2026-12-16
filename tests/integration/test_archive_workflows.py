"""Archivierung, Validierung und Abgleich mit dem Suchindex."""
from uuid import uuid4

import pytest
import requests
from sqlalchemy.exc import SQLAlchemyError

from backend.database import db
from backend.app.modules.rezepte.application import rag

BASE = '/api/v1/rezepte'


def test_archive_reindexes_once(client, saved_recipe, monkeypatch):
    recipe_id = saved_recipe.id
    version_id = saved_recipe.versions[0].id
    path = f'{BASE}/delete/{recipe_id}'
    assert client.post(BASE+'/delete/999').status_code == 404
    assert client.post(path).json == dict(recipe_id=recipe_id, archived=True)
    job = db.session.get(rag.RecipeIndexJob,version_id)
    rev = job.revision
    assert client.post(path).status_code == 200 and job.revision == rev
    assert client.get(BASE).json['recipes'] == []
    assert client.get(f'{BASE}/{recipe_id}').json['versions'][0]['steps']
    calls = []
    monkeypatch.setattr(rag,'settings', lambda: ('', 'demo', 'model'))
    monkeypatch.setattr(rag,'qdrant',lambda *args: calls.append(args))
    assert rag.index_batch() == 1
    assert calls == [('POST','/collections/demo/points/delete?wait=true',{'points':[version_id]})]
    assert rag.index_batch() == 0


def test_archive_rollback(client, saved_recipe, monkeypatch):
    def fail(version):
        raise SQLAlchemyError('Indexfehler')
    monkeypatch.setattr(rag,'queue',fail)
    assert client.post(f'{BASE}/delete/{saved_recipe.id}').status_code == 500
    assert not saved_recipe.archived
    assert len(client.get(BASE).json['recipes']) == 1


def test_archive_tool_protocol(client):
    url = BASE+'/brauknecht/archive'
    messages = [dict(role='user',content='Mein Rezept')]
    events = [dict(state='started',name='search_recipes',arguments='{}'),
              dict(state='finished',name='search_recipes',result=[])]
    run = dict(messages=messages,response='Antwort',events=events)
    payload = dict(messages=messages,conversation_id=str(uuid4()),last_response='Antwort',
                   tools_enabled=True,tool_runs=[run])
    for invalid in ([], [0], [dict(role='assistant',content='x')], [dict(role='bad',content='x')]):
        assert client.post(url,json=dict(payload,messages=invalid)).status_code == 400
    for invalid in (None, {}, dict(run,response=''),dict(run,events={}),
                    *[dict(run,events=[evt]) for evt in (None,{},dict(events[0],arguments=1),
                                                        dict(state='finished',name='x'))]):
        assert client.post(url,json=dict(payload,tool_runs=[invalid])).status_code == 400
    result = client.post(url,json=payload)
    assert result.status_code == 201
    path = BASE+'/brauknecht/chats/'+str(result.json['archive_id'])
    assert client.get(path).json['tool_runs'][0]['events'] == events
    assert client.patch(path,json={'title':' '}).status_code == 400
    assert client.patch(path,json={'title':'  Neuer Titel '}).json['title'] == 'Neuer Titel'
    assert client.delete(path).status_code == 204
    assert client.delete(path).status_code == 404
    assert client.patch(path,json={}).status_code == 404


def test_vector_dimensions_and_creation(monkeypatch):
    monkeypatch.setattr(rag,'settings',lambda collection: ('','test','model'))
    calls = []
    def request(method,path,payload=None,**kwargs):
        calls.append((method,path,payload))
        if method == 'GET':
            response = requests.Response()
            response.status_code = 404
            raise requests.HTTPError(response=response)
    monkeypatch.setattr(rag,'qdrant',request)
    rag.ensure_collection(3)
    assert calls[-1] == ('PUT','/collections/test',{'vectors':{'size':3,'distance':'Cosine'}})
    monkeypatch.setattr(rag,'qdrant',lambda *a,**kw:{'result':{'config':{'params':{'vectors':{'size':4}}}}})
    with pytest.raises(ValueError,match='Vektormaße'):
        rag.ensure_collection(3)
