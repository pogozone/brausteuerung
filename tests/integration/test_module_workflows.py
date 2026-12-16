"""Echte Web- und API-Aufrufe über den temporären Testtransport."""
import sys
import pytest
import requests
from backend.database import db
from backend import index_recipes as indexer
from backend.app.modules.rezepte.api import rag

RAG = '/api/v1/rezepte/rag'
ADMIN = '/rezepte/admin/'
MESSAGES = '/api/v1/rezepte/admin/system-messages'


def test_glossary_crud(front, http_backend):
    web = front.test_client()
    assert web.get('/glossary/').status_code == 200
    url = '/glossary/api'
    data = dict(term='  Würze ', description='Vor der Gärung')
    first = web.post(url, json=data)
    assert first.status_code == 201 and first.json['term'] == 'Würze'
    assert web.post(url, json=data).status_code == 409
    other = web.post(url, json=dict(term='Anstellen', description='Hefe zugeben'))
    assert [r['term'] for r in web.get(url).json['entries']] == ['Anstellen','Würze']
    assert web.get(url+'?q=hefe').json['entries'] == [other.json]
    path = url + '/' + str(other.json['id'])
    assert web.put(path, json=data).status_code == 409
    assert web.put(path, json={}).status_code == 400
    updated = web.put(path, json=dict(term='Hefe', description='Vergärt Zucker'))
    assert updated.json['term'] == 'Hefe'
    assert web.put(url+'/9999', json=data).status_code == 404
    for invalid in ([], {}, dict(term='x'*201,description='a'), dict(term='A',description=' ')):
        assert web.post(url, json=invalid).status_code == 400


def test_system_messages(front, http_backend, client, role):
    web = front.test_client()
    path = ADMIN+'system-messages/'
    data = dict(action='save', step='chat', source='text', title='Beispiel',
                position=12, content='Prüfe die Mengen', enabled='on')
    assert web.post(path,data=data).status_code == 303
    item = client.get(MESSAGES).json['messages'][0]
    assert item['enabled'] and item['position'] == 12
    assert 'Prüfe die Mengen' in web.get(path).text
    data.update(id=item['id'],content='Überarbeitet')
    assert web.post(path,data=data).status_code == 303
    assert 'Überarbeitet' in web.get(path).text
    assert web.post(path,data=dict(data,title='')).status_code == 400
    assert web.post(path,data=dict(action='delete')).status_code == 400
    assert web.post(path,data=dict(data,action='delete')).status_code == 303
    assert client.get(MESSAGES).json['messages'] == []
    assert client.put(MESSAGES+'/999',json={}).status_code == 404
    assert client.delete(MESSAGES+'/999').status_code == 404


def test_invalid_messages(client):
    valid = dict(step='chat', source='text',title='Name',position=1,content='Text',enabled=True)
    for change in (dict(step='?'),dict(position=0),dict(content=''),dict(enabled='on'),dict(title='')):
        assert client.post(MESSAGES,json=valid|change).status_code == 400
    assert client.post(MESSAGES,json=[]).status_code == 400
    assert client.get(MESSAGES+'/preview?step=bad').status_code == 400


def test_sampling_profiles(front, http_backend, role):
    web = front.test_client()
    path = ADMIN+'sampling/values/'
    assert web.get(path+'?role_id=abc').status_code == 400
    assert web.get(path+'?role_id=999').status_code == 404
    assert web.get(path).json['role_system']
    assert web.get(path+f'?role_id={role.id}').json['role_system']


def test_admin_network_failure(front, monkeypatch):
    def timeout(*args, **kwargs):
        raise requests.Timeout('Testausfall')
    for method in ('request','get','post','put'):
        monkeypatch.setattr(requests,method,timeout)
    web = front.test_client()
    for path in ('/glossary/api',ADMIN+'system-messages/', ADMIN+'sampling/',
                 ADMIN+'sampling/values/', '/rezepte/1/archivieren/'):
        assert web.get(path).status_code == 502
    assert web.post(ADMIN+'system-messages/',data={'action':'save'}).status_code == 400
    assert web.post(ADMIN+'sampling/',data={}).status_code == 400
    assert 'Testausfall' in web.get(ADMIN+'rag/').text


def test_rag_admin(front, http_backend, client, saved_recipe, monkeypatch):
    web = front.test_client()
    path = ADMIN+'rag/'
    db.session.query(indexer.RecipeIndexJob).delete()
    db.session.commit()
    assert client.get(RAG+'/status').json['missing'] == 1
    assert web.post(path).status_code == 200
    assert client.post(RAG+'/enqueue').json['queued'] == 0
    assert client.get(RAG+'/status').json['pending'] == 1
    assert client.post(RAG+'/search',json={'query':' '}).status_code == 400
    monkeypatch.setattr(rag,'search',lambda q: [])
    monkeypatch.setattr(rag,'search_hardware',lambda q: [])
    assert web.post(path,data={'query':'Malz'}).status_code == 200
    def unavailable(query):
        raise requests.Timeout('Testausfall')
    monkeypatch.setattr(rag,'search',unavailable)
    assert client.post(RAG+'/search',json={'query':'Malz'}).status_code == 503
    assert 'Testausfall' in web.post(path,data={'query':'Malz'}).text


def test_index_backfill(app, saved_recipe, monkeypatch, capsys):
    db.session.query(indexer.RecipeIndexJob).delete()
    db.session.add(indexer.BrewingSystem(name='Testanlage'))
    db.session.commit()
    monkeypatch.setattr(indexer,'create_app',lambda:app)
    monkeypatch.setattr(indexer,'load_dotenv',lambda *_:None)
    monkeypatch.setattr(sys,'argv',['index_recipes','--backfill'])
    monkeypatch.setattr(indexer,'index_batch',lambda:1)
    monkeypatch.setattr(indexer,'hardware_index_batch',lambda:1)
    indexer.main()
    indexer.main()
    assert db.session.query(indexer.RecipeIndexJob).count() == 1
    assert db.session.query(indexer.HardwareIndexJob).count() == 1
    assert '1 Brauanlagen' in capsys.readouterr().out
    def fail():
        raise ValueError('Fehlende Konfiguration')
    monkeypatch.setattr(indexer,'index_batch',fail)
    with pytest.raises(ValueError,match='Konfiguration'):
        indexer.main()
    monkeypatch.setattr(sys,'argv',['index_recipes','--watch'])
    def stop(delay):
        assert delay == 5
        raise KeyboardInterrupt
    monkeypatch.setattr(indexer.time,'sleep',stop)
    with pytest.raises(KeyboardInterrupt):
        indexer.main()


def test_address_lifecycle(client):
    url = '/api/v1/hardware/systems'
    for address in ([], {'extra':1}, {'city':3}, {'phone':'1'*101}):
        assert client.post(url,json=dict(name='Sudhaus',address=address)).status_code == 400
    result = client.post(url,json=dict(name='Sudhaus',address={'city':' München '}))
    assert result.status_code == 201 and result.json['address']['city'] == 'München'
    path = f"{url}/{result.json['id']}"
    updated = client.put(path,json=dict(name='Sudhaus',address={'city':'Freising'}))
    assert updated.json['address']['city'] == 'Freising'
    assert client.put(path,json=dict(name='Sudhaus',address={})).json['address'] == {}


def test_background_repair_throttle(app, monkeypatch):
    from backend.app.modules.auswertungen import auto_repair
    from backend import repair_ai_usage
    from unittest.mock import Mock
    timer = Mock()
    runner = Mock(return_value=timer)
    repair = Mock(return_value={'changed':1})
    monkeypatch.setattr(auto_repair.threading, 'Timer', runner)
    monkeypatch.setattr(repair_ai_usage,'repair',repair)
    monkeypatch.setattr(auto_repair,'_last_run',-1000)
    monkeypatch.setattr(auto_repair,'_running',False)
    assert not auto_repair.schedule()
    monkeypatch.setattr(app,'testing',False)
    assert auto_repair.schedule(delay=1)
    timer.start.assert_called_once()
    assert not auto_repair.schedule()
    runner.call_args.args[1]()
    repair.assert_called_once_with(limit=200)
    assert not auto_repair._running and not auto_repair.schedule()
    monkeypatch.setattr(auto_repair,'_last_run',-1000)
    repair.side_effect = ValueError('Test')
    assert auto_repair.schedule()
    runner.call_args.args[1]()
    assert not auto_repair._running


def test_rejected_chat_input(client, monkeypatch):
    from backend.app.modules.rezepte.api import brauknecht
    path = '/api/v1/rezepte/brauknecht'
    data = {'messages':[{'role':'user','content':'Pils'}]}
    for change in (dict(operation='?'),dict(workflow_id='?'),dict(rag_enabled=0),
                   dict(role_enabled='off'),dict(selected_recipe_versions=[1,1]),
                   dict(selected_recipe_versions=[1]),dict(selected_tools=['bad'])):
        assert client.post(path,json=data|change).status_code == 400
    assert client.post(path+'/recipes',json={}).status_code == 400
    monkeypatch.setattr(brauknecht,'search',lambda _:[])
    assert client.post(path,json=dict(data,rag_enabled=True,selected_recipe_versions=[1])).status_code == 400
    def fail(_):
        raise requests.Timeout()
    monkeypatch.setattr(brauknecht,'search',fail)
    assert client.post(path+'/recipes',json=data).status_code == 503
    assert client.post(path,json=dict(data,rag_enabled=True)).status_code == 503


def test_chat_stream_proxy(front, monkeypatch):
    from unittest.mock import Mock
    web = front.test_client()
    path = '/rezepte/brauknecht/'
    response = Mock(ok=True)
    monkeypatch.setattr(requests,'post',lambda *a,**kw:response)
    response.iter_lines.return_value = iter([b'data: [DONE]',b''])
    assert web.post(path,json={}).data == b'data: [DONE]\n\n'
    response.close.assert_called()
    response.iter_lines.side_effect = requests.ConnectionError()
    assert b'unterbrochen' in web.post(path,json={}).data
    response.ok = False
    response.status_code = 429
    response.json.side_effect = ValueError()
    error = web.post(path,json={})
    assert error.status_code == 429 and '429' in error.json['error']
