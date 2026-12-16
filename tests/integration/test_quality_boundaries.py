"""Grenzwerte, ungültige Eingaben und Teilausfälle im lokalen Betrieb."""
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from unittest.mock import Mock, MagicMock
from uuid import uuid4

import pytest
import requests
import yaml
from flask import Flask
from PIL import Image
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core import ai_http, langfuse_tracing
from backend.app.modules.auswertungen import monitoring
from backend.app.modules.hardware.api import routes as hardware
from backend.app.modules.rezepte.application import adaptation, rag
from backend.app.modules.rezepte.application.rezept_service import RecipeService
from backend.app.modules.rezepte.application.tools.recipe_validation import validate_recipe
from frontend.app import navigation
from frontend.app.formatting import german_datetime, german_number

STATS = '/api/v1/auswertungen'
SYSTEMS = '/api/v1/hardware/systems'


def test_threshold_validation_and_update(client):
    url = STATS + '/monitoring/thresholds'
    base = dict(metric='attempts', value=2)
    assert client.post(url, json=[]).status_code == 400
    for changes in (
        dict(metric='?'), dict(value='abc'), dict(value=-1), dict(value='1e18'),
        dict(feature='broken'), dict(window_seconds='?'), dict(minimum_requests='x'),
        dict(minimum_requests=-1), dict(window='day'), dict(metric='cost_usd'),
        dict(metric='cost_usd', window='day', window_seconds=20),
        dict(metric='error_rate', window='rolling', window_seconds=60, value=101),
        dict(id='?'), dict(id=999),
    ):
        result = client.post(url, json=base | changes)
        assert result.status_code == 400 and result.json['fields'], changes
    saved = client.post(url, json=base).json['item']
    result = client.post(url, json=dict(base,id=saved['id'],value=4,enabled=False))
    assert result.json['item']['enabled'] is False
    assert len(client.get(url).json['items']) == 1
    assert client.post(STATS+'/monitoring/alerts/999/ack').status_code == 404
    for suffix in ('/traces?limit=501','/traces?offset=-1','/dashboard?hours=bad'):
        assert client.get(STATS+suffix).status_code == 400


def test_calendar_rollover():
    start, end = monitoring._calendar_window(datetime(2026,12,31,23,59),'month')
    assert (start,end) == (datetime(2026,12,1),datetime(2027,1,1))
    with pytest.raises(ValueError):
        monitoring._calendar_window(start,'unknown')


def test_validation_multiple_findings(schema_app, recipe_data):
    assert not validate_recipe([])['valid']
    bad = dict(recipe_data, ingredients={}, steps=[True], target_abv_percent='101',
               batch_volume_l=0, sparge_water_l=-1)
    paths = {i['path'] for i in validate_recipe(bad)['errors']}
    assert {'root.ingredients','root.steps.0','root.batch_volume_l',
            'root.sparge_water_l','root.target_abv_percent'} <= paths
    recipe_data.update(target_original_extract_plato=12,target_final_extract_plato=12,
                       target_abv_percent=5)
    step = recipe_data['steps'][0]
    step.pop('duration_minutes')
    step.update(temperature_c='-300',position='1')
    recipe_data['ingredients'] *= 2
    step['additions'].append(dict(position=2,ingredient_position=99,amount=1))
    report = validate_recipe(recipe_data)
    codes = {i['code'] for i in report['errors'] + report['warnings']}
    assert {'DUPLICATE_POSITION','UNKNOWN_INGREDIENT','AMBIGUOUS_INGREDIENT',
            'DURATION_REQUIRED','ALCOHOL_WITHOUT_EXTRACT_DROP',
            'STEP_DURATION_UNKNOWN','TEMPERATURE_BELOW_ABSOLUTE_ZERO'} <= codes
    step['completion_type'] = 'measurement'
    assert any(i['code']=='MEASUREMENT_CONDITION_UNKNOWN'
               for i in validate_recipe(recipe_data)['warnings'])


def test_recipe_value_limits():
    for value, kwargs in [(None,dict(required=True)),('abc',{}),('NaN',{}),
                          (0,dict(positive=True)),(-1,dict(minimum=0)),(101,dict(maximum=100))]:
        with pytest.raises(ValueError,match='amount'):
            RecipeService._decimal({'amount':value},'amount',**kwargs)
    for name in (12,'  ','too long'):
        with pytest.raises(ValueError,match='name'):
            RecipeService._text({'name':name},'name',required=True,limit=4)
    for position in (1,False):
        with pytest.raises(ValueError):
            RecipeService._position({'position':position},{1})
    for value in (None,'abc',-1,'Infinity'):
        with pytest.raises(ValueError):
            adaptation.number(value,'Wasser',True)
    assert adaptation.number(None,'Wasser') is None
    with pytest.raises(ValueError,match='null gerundet'):
        adaptation.scaled_amount('0.01', Decimal('0.00001'))


def test_sampling_invalid_types(client):
    path = '/api/v1/rezepte/admin/sampling'
    for invalid in ({},dict(chat={},conversion={})):
        assert client.put(path,json=invalid).status_code == 400
    before = client.get(path).json['profiles']
    for value in (True, [], 'NaN','bad', '1.1','0.001'):
        data = dict(before,chat=dict(before['chat'],top_p=value))
        assert client.put(path,json=data).status_code == 400
    assert client.get(path).json['profiles'] == before


def test_inventory_and_failed_upload(client,monkeypatch):
    assert 'keine Anlagen' in rag.hardware_inventory_context()
    data = dict(name='Kessel',manufacturer='Werk',model='A1',description='Pilot',
                specifications={'Farbe':'Grün'},equipment_profile={'max_kettle_l':30})
    identifier = client.post(SYSTEMS,json=data).json['id']
    url = f'{SYSTEMS}/{identifier}'
    component = dict(name='Pumpe',kind='pump',specifications={'Typ':'Kreisel'})
    assert client.post(url+'/components',json=component).status_code == 201
    text = rag.hardware_inventory_context()
    for term in ('Kessel','Werk','A1','Pilot','Grün','Pumpe','Kreisel','max_kettle_l'):
        assert term in text
    assert client.get(SYSTEMS+'/999/image-candidates').status_code == 404
    assert client.get(url+'/image-candidates').json == {'images':[]}
    assert client.post(url+'/documents').status_code == 400
    image = BytesIO()
    Image.new('RGB',(3,3)).save(image,'PNG')
    def send(name):
        return client.post(url+'/documents',data={'file':(BytesIO(image.getvalue()),name)})
    assert send('wrong.jpg').status_code == 400
    monkeypatch.setattr(hardware,'queue_hardware',Mock(side_effect=SQLAlchemyError()))
    assert send('correct.png').status_code == 500
    assert not list(hardware.document_dir().glob('*.png'))
    monkeypatch.setattr(hardware,'candidates',Mock(side_effect=OSError('Test')))
    assert client.get(url+'/image-candidates').status_code == 400
    path = '/api/v1/hardware/research'
    assert client.post(path,json={}).status_code == 400
    monkeypatch.setattr(hardware,'research',Mock(side_effect=RuntimeError('Test')))
    assert client.post(path,json=data).status_code == 500


def test_navigation_rejects_bad_configuration(tmp_path,monkeypatch):
    app = Flask('test')
    app.view_functions['demo.page'] = lambda: ''
    monkeypatch.setattr(navigation,'MODULES',tmp_path)
    folder = tmp_path/'demo'
    folder.mkdir()
    main = dict(endpoint='demo.page',label='Test')
    for data in ({},dict(main={}),dict(main=main,sections={}),
                 dict(main=dict(main,endpoint='wrong')),dict(main=dict(main,label='')),
                 dict(main=main,routes=[]),dict(main=main,routes={'wrong':{}}),
                 *[dict(main=main,routes={'demo.page':v}) for v in (1,{'section':'x'},{'feature':'y'})]):
        (folder/'navigation.yaml').write_text(yaml.safe_dump(data),encoding='utf-8')
        with pytest.raises(ValueError):
            navigation.load_navigation(app)


def test_formatting_fallbacks():
    assert german_number(None)=='unbekannt'
    for value in ('NaN','∞'):
        assert german_number(value)==value
    assert german_datetime(None)=='unbekannt'
    assert german_datetime('unknown')=='unknown'
    assert german_datetime(datetime(2026,12,1)).startswith('01.12.2026')


def test_chat_proxy(front,client,http_backend,role):
    web = front.test_client()
    assert web.get('/rezepte/brauknecht/roles/').json['roles']
    assert web.post('/rezepte/brauknecht/recipes/',json={}).status_code==400
    result = client.post('/api/v1/rezepte/brauknecht/archive',json={
        'conversation_id':str(uuid4()),'messages':[dict(role='user',content='x')],'last_response':'y'})
    url = f"/rezepte/chats/{result.json['archive_id']}/"
    assert web.patch(url,json={'title':'Update'}).json['title']=='Update'
    assert web.delete(url).status_code==204
    assert web.delete(url).status_code==404


def test_proxy_timeouts(front,monkeypatch):
    web = front.test_client()
    for method in ('get','post','patch','delete','request'):
        monkeypatch.setattr(requests,method,Mock(side_effect=requests.Timeout()))
    for suffix in ('dashboard-data','traces/','traces/abc','requests/test','monitoring/pending'):
        assert web.get('/auswertungen/'+suffix).status_code==502
    assert web.get('/rezepte/brauknecht/roles/').status_code==502
    assert web.post('/rezepte/brauknecht/recipes/',json={}).status_code==502
    for method in (web.patch,web.delete):
        assert method('/rezepte/chats/1/').status_code==502


def test_bad_monitoring_payloads(front,monkeypatch):
    web = front.test_client()
    response = MagicMock(status_code=200)
    response.__enter__.return_value = response
    for method in ('get','request'):
        monkeypatch.setattr(requests,method,Mock(return_value=response))
    for endpoint in ('dashboard-data','monitoring/pending'):
        response.json.side_effect = [[],ValueError()]
        for _ in range(2):
            assert web.get('/auswertungen/'+endpoint).status_code==502


def test_stream_failure_accounting():
    for error in (requests.Timeout(),RuntimeError()):
        response = Mock(status_code=200)
        response.iter_lines.side_effect = error
        recorder = Mock()
        stream = ai_http.TrackedResponse(response,recorder,Mock())
        with pytest.raises(type(error)):
            list(stream.iter_lines())
        recorder.finish.assert_called_with('failed')
    response = Mock(status_code=200)
    response.iter_lines.return_value = [b'data: {', b'data: [DONE]']
    recorder = Mock()
    list(ai_http.TrackedResponse(response,recorder,Mock()).iter_lines())
    recorder.finish.assert_called_with('failed')


def test_langfuse_flush_registered_once(monkeypatch):
    import langfuse
    client = Mock()
    register = Mock()
    monkeypatch.setattr(langfuse_tracing,'_flush_registered',set())
    monkeypatch.setattr(langfuse_tracing.atexit,'register',register)
    monkeypatch.setattr(langfuse,'get_client',lambda:client)
    for key in ('PUBLIC','SECRET'):
        monkeypatch.setenv('LANGFUSE_'+key+'_KEY','test')
    assert langfuse_tracing.get_langfuse_client() is client
    assert langfuse_tracing.get_langfuse_client() is client
    register.assert_called_once_with(langfuse_tracing._flush_client,client)
    langfuse_tracing._flush_client(client)
    client.flush.side_effect = RuntimeError()
    langfuse_tracing._flush_client(client)
    assert client.flush.call_count==2
