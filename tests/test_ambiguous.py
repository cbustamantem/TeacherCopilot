import httpx
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.services.ambiguous import document_for


def setup(key='test-key'):
    app = create_app(Settings(openai_api_key='', ambiguous_api_key=key, _env_file=None))
    client = TestClient(app)
    sid = client.post('/api/sessions', json={'subject':'Java', 'planned_topic':'Herencia'}).json()['session_id']
    room = app.state.rooms.session_rooms[sid]
    event = {'id':'event1', 'activity':{'type':'information', 'title':'Resumen', 'content':'Herencia', 'concepts':['Clase'], 'example':'Animal'}, 'closed':False, 'answers':{}, 'insight':None}
    room['events'].append(event)
    return app, client, sid, event


def test_stop_publishes_and_retry_does_not_duplicate():
    app, client, sid, event = setup()
    requests = []
    def remote(request):
        import json
        assert isinstance(json.loads(request.content)['content'], str)
        requests.append(request)
        assert request.headers['authorization'] == 'Bearer test-key'
        return httpx.Response(201, json={'id':'doc_123'})
    app.state.ambiguous.transport = httpx.MockTransport(remote)
    assert client.post(f'/api/sessions/{sid}/stop').status_code == 200
    assert event['ambiguous_status'] == 'published'
    assert client.post(f'/api/sessions/{sid}/events/event1/ambiguous').json()['url'].endswith('/docs/doc_123')
    assert len(requests) == 2
    assert 'ambiguous_document' not in client.get('/api/rooms/'+app.state.rooms.session_rooms[sid]['code']).json()['events'][0]


def test_failure_does_not_prevent_class_ending_and_can_retry():
    app, client, sid, event = setup()
    app.state.ambiguous.transport = httpx.MockTransport(lambda r: httpx.Response(401, text='secret'))
    assert client.post(f'/api/sessions/{sid}/stop').status_code == 200
    assert not app.state.store.get(sid).active
    assert event['ambiguous_status'] == 'failed'
    assert 'secret' not in event['ambiguous_error']
    app.state.ambiguous.transport = httpx.MockTransport(lambda r: httpx.Response(201, json={'id':'doc_ok'}))
    assert client.post(f'/api/sessions/{sid}/events/event1/ambiguous').status_code == 200


def test_missing_key_and_missing_event():
    app, client, sid, event = setup('')
    assert client.post(f'/api/sessions/{sid}/stop').status_code == 200
    assert 'AMBIGUOUS_API_KEY' in event['ambiguous_error']
    assert client.post(f'/api/sessions/{sid}/events/missing/ambiguous').status_code == 404


def test_document_includes_context_code_and_plantuml_without_answers():
    app, client, sid, event = setup()
    activity = {'type':'quiz','title':'Animales','example':{'code':'class Perro extends Animal {}'}, 'questions':[{'question':'¿Hereda?', 'options':['No','Sí'], 'correct_answer':1,'explanation':'privado'}]}
    document = str(document_for(app.state.store.get(sid), activity))
    assert 'Java' in document and 'Herencia' in document and '@startuml' in document
    assert 'Perro' in document and 'privado' not in document and 'correct_answer' not in document


def test_complete_class_export_contains_transcript_answers_and_reports_without_tokens():
    import json
    app, client, sid, event = setup()
    room = app.state.rooms.session_rooms[sid]
    room['participants']['private-token'] = 'Ana'
    event['activity'] = {'type':'true_false', 'title':'Herencia', 'questions':[
        {'question':'¿Hereda?', 'options':['Falso','Verdadero'], 'correct_answer':1, 'explanation':'Sí, extiende Animal.'}]}
    event['answers']['private-token'] = {'choices':[1], 'text':''}
    app.state.store.get(sid).transcript = 'Hoy hablamos de herencia en Java.'
    documents = []
    def remote(request):
        documents.append(json.loads(request.content))
        return httpx.Response(201, json={'id':f'doc_{len(documents)}'})
    app.state.ambiguous.transport = httpx.MockTransport(remote)
    assert client.post(f'/api/sessions/{sid}/stop').status_code == 200
    full = json.dumps(documents[0], ensure_ascii=False)
    assert 'Hoy hablamos de herencia en Java.' in full
    assert 'Ana' in full and 'Sí, extiende Animal.' in full
    assert 'Informe individual' in full and 'Resultados del evento' in full
    assert 'private-token' not in full and 'test-key' not in full
    assert client.post(f'/api/sessions/{sid}/ambiguous').json()['ambiguous_document']['id'] == 'doc_1'
    assert len(documents) == 2
    assert client.get(f'/api/sessions/{sid}/room').json()['ambiguous_class']['ambiguous_status'] == 'published'
