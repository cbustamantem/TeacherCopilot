import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from openai import APIConnectionError
import httpx
from pydantic import ValidationError
from app.config import Settings
from app.main import create_app
from app.models.schemas import Analysis, Quiz, WrittenActivity, Chunk, now
from app.services.lecture_analyzer import context_for
from app.services.openai_gateway import OpenAIGateway

@pytest.fixture
def setup():
    app = create_app(Settings(openai_api_key='', _env_file=None))
    app.state.transcription.transcribe = AsyncMock(return_value='La herencia permite reutilizar comportamiento. Un método puede sobrescribirse.')
    app.state.analyzer.analyze = AsyncMock(return_value=Analysis(topic='Herencia', concepts=['herencia', 'sobrescritura'], summary='Se explicó herencia y sobrescritura.', should_suggest_activity=True, activity_type='quiz', reason='Se completó una explicación.', confidence=.9))
    app.state.generator.generate = AsyncMock(return_value=Quiz(title='Herencia', type='quiz', questions=[{'question':f'Pregunta {i}', 'options':['A','B','C','D'], 'correct_answer':1, 'explanation':'Contenido de la clase.'} for i in range(3)]))
    with TestClient(app) as client:
        sid = client.post('/api/sessions', json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        yield app, client, f'/api/sessions/{sid}'


def upload(client, path, chunk_id='1', content=b'audio'):
    return client.post(path+'/audio', files={'audio':('chunk.webm',content,'audio/webm')}, data={'chunk_id':chunk_id,'timestamp':now().isoformat()})


def test_full_flow(setup):
    app, client, path = setup
    assert client.get('/').status_code == 200
    assert client.get('/static/app.js').status_code == 200
    assert 'openai_api_key' not in client.get('/api/config').json()
    assert upload(client,path).status_code == 200
    assert upload(client,path).status_code == 200
    assert app.state.transcription.transcribe.await_count == 1
    session = client.post(path+'/analyze').json()
    assert session['concepts'] == ['herencia','sobrescritura']
    assert session['suggestion']['activity_type'] == 'quiz'
    result = client.post(path+'/activities', json={'type':'quiz'})
    assert result.status_code == 200
    assert len(result.json()['questions']) == 3
    assert client.get(path).json()['suggestion'] is None
    assert client.post(path+'/stop').json()['active'] is False
    assert upload(client,path,'2').status_code == 409


def test_dismiss_and_analysis_throttling(setup):
    app, client, path = setup
    upload(client,path)
    client.post(path+'/analyze')
    assert client.post(path+'/dismiss-suggestion').json()['suggestion'] is None
    upload(client,path,'2')
    client.post(path+'/analyze')
    assert app.state.analyzer.analyze.await_count == 1
    session = app.state.store.get(path.split('/')[-1])
    session.last_analysis_at = now() - timedelta(seconds=61)
    assert client.post(path+'/analyze').json()['suggestion'] is None


def test_failures_preserve_session_and_retry(setup):
    app, client, path = setup
    app.state.transcription.transcribe.side_effect = HTTPException(502,'Falló OpenAI')
    assert upload(client,path).status_code == 502
    assert client.get(path).json()['chunks'] == []
    app.state.transcription.transcribe.side_effect = None
    assert upload(client,path).status_code == 200
    app.state.analyzer.analyze.side_effect = HTTPException(502,'Falló OpenAI')
    assert client.post(path+'/analyze').status_code == 502
    assert client.get(path).json()['transcript']
    assert client.get(path).json()['last_analysis_at'] is None
    app.state.generator.generate.side_effect = HTTPException(502,'Falló OpenAI')
    assert client.post(path+'/activities',json={'type':'quiz'}).status_code == 502
    assert client.get(path).status_code == 200


def test_validation(setup):
    _, client, path = setup
    assert client.post('/api/sessions',json={'subject':'  ','planned_topic':'X'}).status_code == 422
    assert client.get('/api/sessions/missing').status_code == 404
    assert upload(client,path,content=b'').status_code == 413
    assert client.post(path+'/audio',files={'audio':('a.txt',b'hi','text/plain')},data={'chunk_id':'x','timestamp':now().isoformat()}).status_code == 415
    assert client.post(path+'/activities',json={'type':'quiz'}).status_code == 409
    assert client.post(path+'/activities',json={'type':'poll'}).status_code == 422
    assert client.post(path+'/analyze').json()['analysis'] is None


def test_context_keeps_old_unsummarized_content(setup):
    app, _, path = setup
    s = app.state.store.get(path.split('/')[-1])
    s.summary = 'Resumen anterior'
    s.chunks = [Chunk(session_id=s.session_id,chunk_id='old',timestamp=now()-timedelta(minutes=8),transcript='Contenido pendiente'),Chunk(session_id=s.session_id,chunk_id='new',timestamp=now(),transcript='Contenido reciente')]
    context = json.loads(context_for(s))
    assert context['recent_transcript'] == ['Contenido reciente']
    assert context['not_yet_summarized'] == ['Contenido pendiente','Contenido reciente']
    assert context['accumulated_summary'] == 'Resumen anterior'


def test_schema_rejects_invalid_quiz():
    with pytest.raises(ValidationError):
        Quiz(title='X',type='quiz',questions=[])
    with pytest.raises(ValidationError):
        Analysis(topic='X',concepts=[],summary='',should_suggest_activity=True,activity_type=None,reason='',confidence=.9)

@pytest.mark.parametrize('kind',['conceptual_question','coding_exercise'])
def test_written_activities(setup,kind):
    app,client,path = setup
    upload(client,path)
    app.state.generator.generate.return_value = WrittenActivity(title='Actividad',type=kind,prompt='Explicá la herencia',expected_answer='Reutilización')
    response = client.post(path+'/activities',json={'type':kind})
    assert response.status_code == 200
    assert response.json()['type'] == kind


def test_missing_key_is_actionable():
    with TestClient(create_app(Settings(openai_api_key='',_env_file=None))) as client:
        sid = client.post('/api/sessions',json={'subject':'X','planned_topic':'Y'}).json()['session_id']
        response = upload(client,f'/api/sessions/{sid}')
        assert response.status_code == 503
        assert 'OPENAI_API_KEY' in response.json()['detail']


def test_sdk_errors_and_refusal():
    gateway = OpenAIGateway(Settings(openai_api_key='',_env_file=None))
    parse = AsyncMock(return_value=SimpleNamespace(output_parsed=None))
    gateway.client = SimpleNamespace(responses=SimpleNamespace(parse=parse))
    with pytest.raises(HTTPException) as e:
        asyncio.run(gateway.structured('instructions','context',Analysis))
    assert e.value.status_code == 502
    parse.side_effect = APIConnectionError(request=httpx.Request('POST','https://api.openai.com'))
    with pytest.raises(HTTPException) as e:
        asyncio.run(gateway.structured('instructions','context',Analysis))
    assert e.value.status_code == 502
