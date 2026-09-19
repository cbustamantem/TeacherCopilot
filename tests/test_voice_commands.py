from unittest.mock import AsyncMock
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.models.schemas import Session, Chunk, Information, now
from app.services.voice_commands import VoiceCommands


def add(session, text):
    session.chunks.append(Chunk(session_id=session.session_id,chunk_id=str(len(session.chunks)),timestamp=now(),transcript=text))


def test_commands_and_split_chunks():
    service = VoiceCommands(None)
    session = Session(subject='Java',planned_topic='Herencia')
    add(session,'La herencia permite reutilizar código.')
    service.detect(session)
    assert not session.voice_commands
    add(session,'Agente, genera un quiz de Herencia y')
    service.detect(session)
    assert not session.voice_commands
    add(session,'polimorfismo.')
    service.detect(session)
    assert session.voice_commands[0].topic == 'Herencia y polimorfismo'
    add(session,'Agente, muestra información acerca de Herencia y polimorfismo.')
    service.detect(session)
    assert session.voice_commands[1].type == 'information'
    service.detect(session)
    assert len(session.voice_commands) == 2


def test_action_split():
    service = VoiceCommands(None)
    session = Session(subject='Java',planned_topic='Herencia')
    add(session,'Agente, muestra información acerca de')
    service.detect(session)
    add(session,'Herencia y polimorfismo.')
    service.detect(session)
    assert session.voice_commands[0].topic == 'Herencia y polimorfismo'


def test_command_failure_retry_and_idempotence():
    app = create_app(Settings(openai_api_key='',_env_file=None))
    execute = app.state.voice_commands.execute = AsyncMock(side_effect=HTTPException(502,'Fallo temporal'))
    with TestClient(app) as client:
        sid = client.post('/api/sessions',json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        session = app.state.store.get(sid)
        add(session,'Agente, muestra informacion acerca de Herencia y polimorfismo.')
        path = f'/api/sessions/{sid}/commands'
        result = client.post(path).json()
        command = result['voice_commands'][0]
        assert command['status'] == 'failed'
        client.post(path)
        assert execute.await_count == 1
        execute.side_effect = None
        execute.return_value = Information(title='Herencia',type='information',content='Explicación',concepts=['Herencia'],example='Ejemplo')
        result = client.post(path+'/'+command['command_id']+'/retry').json()
        assert result['voice_commands'][0]['status'] == 'completed'
        client.post(path)
        assert execute.await_count == 2


def test_wake_word_previous_chunk_and_no_reexecution():
    service = VoiceCommands(None)
    for instruction, kind in [
        ('generame un ejemplo en Java de Herencia y polimorfimo.', 'code_example'),
        ('genérame un ejemplo en Java de Herencia y polimorfismo.', 'code_example'),
        ('genera un quiz de Herencia.', 'quiz'),
        ('muestra información acerca de Herencia.', 'information'),
    ]:
        session = Session(subject='Java', planned_topic='Herencia')
        add(session, 'Agente,')
        service.detect(session)
        service.detect(session)
        assert not session.voice_commands
        add(session, instruction)
        service.detect(session)
        assert len(session.voice_commands) == 1
        assert session.voice_commands[0].type == kind
        if kind == 'code_example':
            assert session.voice_commands[0].language == 'Java'
        service.detect(session)
        add(session, 'Continuamos con la explicación.')
        service.detect(session)
        assert len(session.voice_commands) == 1


def test_example_split_instruction_and_missing_wake_word():
    service = VoiceCommands(None)
    session = Session(subject='Java', planned_topic='Herencia')
    add(session, 'Generame un ejemplo en Java de Herencia.')
    service.detect(session)
    assert not session.voice_commands
    add(session, 'Agente.')
    service.detect(session)
    add(session, 'Generame un ejemplo en Java de')
    service.detect(session)
    assert not session.voice_commands
    add(session, 'Herencia y polimorfismo.')
    service.detect(session)
    assert session.voice_commands[0].topic == 'Herencia y polimorfismo'


def test_code_example_generation_and_room_publication():
    import asyncio
    import json
    from types import SimpleNamespace
    from app.models.schemas import CodeExample
    result = CodeExample(title='Herencia', type='code_example', language='Java', code='public class Main {}', explanation='Ejemplo', expected_output='Sin salida')
    gateway = SimpleNamespace(structured=AsyncMock(return_value=result))
    app = create_app(Settings(openai_api_key='', _env_file=None))
    app.state.voice_commands = VoiceCommands(gateway)
    with TestClient(app) as client:
        sid = client.post('/api/sessions', json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        session = app.state.store.get(sid)
        add(session, 'Agente,')
        client.post(f'/api/sessions/{sid}/commands')
        add(session, 'Generame un ejemplo en Java de Herencia y polimorfismo.')
        response = client.post(f'/api/sessions/{sid}/commands')
        assert response.status_code == 200
        assert response.json()['voice_commands'][0]['result']['code'] == result.code
        args = gateway.structured.await_args.args
        assert args[2] is CodeExample
        assert json.loads(args[1])['requested_language'] == 'Java'
        code = client.get(f'/api/sessions/{sid}/room').json()['code']
        event = client.get(f'/api/rooms/{code}').json()['events'][0]
        assert event['activity']['type'] == 'code_example'
        assert event['activity']['code'] == result.code
        client.post(f'/api/sessions/{sid}/commands')
        assert gateway.structured.await_count == 1


def test_true_false_voice_command():
    service=VoiceCommands(None)
    session=Session(subject='Java',planned_topic='Herencia')
    add(session,'Agente, genera un quiz de verdadero o falso sobre Herencia.')
    service.detect(session)
    assert session.voice_commands[0].type=='true_false'
    assert session.voice_commands[0].topic=='Herencia'


def test_button_arms_next_transcription_without_wake_word():
    app=create_app(Settings(openai_api_key='',_env_file=None))
    app.state.voice_commands.execute=AsyncMock(return_value=Information(title='Herencia',type='information',content='Explicación',concepts=[],example='Ejemplo'))
    with TestClient(app) as client:
        sid=client.post('/api/sessions',json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        path=f'/api/sessions/{sid}'
        session=app.state.store.get(sid)
        add(session,'Explicación de la clase.')
        armed=client.post(path+'/commands/arm')
        assert armed.status_code==200
        assert armed.json()['bot_armed'] is True
        add(session,'Terminamos la explicación anterior. Muestra información acerca de')
        assert client.post(path+'/commands').json()['bot_armed'] is True
        add(session,'Herencia.')
        result=client.post(path+'/commands').json()
        assert result['bot_armed'] is False
        assert result['voice_commands'][0]['status']=='completed'
        assert result['voice_commands'][0]['topic']=='Herencia'
        assert session.transcript==''
        client.post(path+'/commands')
        assert app.state.voice_commands.execute.await_count==1
        client.post(path+'/stop')
        assert client.post(path+'/commands/arm').status_code==409


def test_exact_reported_diagram_transcription_three_chunks():
    service=VoiceCommands(None)
    session=Session(subject='Java',planned_topic='Herencia y polimorfismo')
    add(session,'agente')
    service.detect(session)
    assert not session.voice_commands
    assert 'agente' in session.command_buffer.lower()
    add(session,'Genera un diagrama de clases de un ejemplo de herencia.')
    service.detect(session)
    assert not session.voice_commands
    assert session.command_defer_until_chunks
    add(session,'polimorfismo')
    service.detect(session)
    assert len(session.voice_commands)==1
    command=session.voice_commands[0]
    assert command.type=='class_diagram'
    assert command.topic=='herencia polimorfismo'
    assert command.language=='Java'
    service.detect(session)
    assert len(session.voice_commands)==1


def test_diagram_flush_on_class_end_and_silence():
    for final in [True,False]:
        session=Session(subject='Java',planned_topic='Herencia')
        service=VoiceCommands(None)
        add(session,'Agente, genera un diagrama de clases sobre Herencia.')
        service.detect(session)
        if not final:
            add(session,'')
        service.detect(session,final=final)
        assert len(session.voice_commands)==1
        assert session.voice_commands[0].type=='class_diagram'


def test_text_command_without_bot_is_idempotent_and_preserves_audio_buffer():
    from uuid import uuid4
    from app.models.schemas import CodeExample
    app=create_app(Settings(openai_api_key='',_env_file=None))
    app.state.voice_commands.execute=AsyncMock(return_value=CodeExample(title='Herencia',type='code_example',language='Java',code='class A {} class B extends A {}',explanation='Herencia',expected_output=''))
    with TestClient(app) as client:
        sid=client.post('/api/sessions',json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        path=f'/api/sessions/{sid}'
        session=app.state.store.get(sid)
        session.command_buffer='Agente, muestra información acerca de'
        session.bot_armed=True
        data={'text':'Genera un diagrama de clases de herencia y polimorfismo','request_id':str(uuid4())}
        response=client.post(path+'/commands/text',json=data)
        assert response.status_code==200
        assert response.json()['voice_commands'][0]['type']=='class_diagram'
        assert response.json()['voice_commands'][0]['status']=='completed'
        assert session.command_buffer=='Agente, muestra información acerca de'
        assert session.bot_armed is True
        assert session.chunks==[]
        client.post(path+'/commands/text',json=data)
        assert app.state.voice_commands.execute.await_count==1
        invalid={'text':'algo que no es un comando','request_id':str(uuid4())}
        assert client.post(path+'/commands/text',json=invalid).status_code==422
        assert len(session.voice_commands)==1
        client.post(path+'/stop')
        assert client.post(path+'/commands/text',json={**data,'request_id':str(uuid4())}).status_code==409


def test_example_classes_in_java_variants():
    for text in [
        'Genera un ejemplo de Clases en Java, de herencia y polimorfismo',
        'Generame un ejemplo de clases en Java sobre herencia y polimorfismo',
        'Genérame un ejemplo con clases en Java, acerca de herencia y polimorfismo',
        'Genera un ejemplo en Java de herencia y polimorfismo',
    ]:
        service=VoiceCommands(None)
        session=Session(subject='Java',planned_topic='Herencia')
        add(session,'Agente, '+text)
        service.detect(session,final=True)
        assert len(session.voice_commands)==1
        command=session.voice_commands[0]
        assert command.type=='code_example'
        assert command.language=='Java'
        assert 'herencia y polimorfismo' in command.topic


def test_reported_text_publishes_example_to_teacher_and_student():
    from uuid import uuid4
    from app.models.schemas import CodeExample
    app=create_app(Settings(openai_api_key='',_env_file=None))
    code='class Animal {} class Perro extends Animal {}'
    app.state.voice_commands.execute=AsyncMock(return_value=CodeExample(title='Herencia y polimorfismo',type='code_example',language='Java',code=code,explanation='Ejemplo de clases.',expected_output=''))
    with TestClient(app) as client:
        sid=client.post('/api/sessions',json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        path=f'/api/sessions/{sid}'
        response=client.post(path+'/commands/text',json={'text':'Genera un ejemplo de Clases en Java, de herencia y polimorfismo','request_id':str(uuid4())})
        assert response.status_code==200
        assert response.json()['voice_commands'][0]['status']=='completed'
        teacher=client.get(path+'/room').json()
        assert teacher['events'][0]['activity']['code']==code
        student=client.get('/api/rooms/'+teacher['code']).json()
        assert student['events'][0]['activity']['code']==code


def test_false_true_event_with_java_example():
    service=VoiceCommands(None)
    session=Session(subject='Java',planned_topic='Herencia y polimorfismo')
    add(session,'Agente, Genera un evento de Falso y Verdadero con un ejemplo de uso de Herencia y Polimorfismo con clases en Java')
    service.detect(session,final=True)
    assert len(session.voice_commands)==1
    assert session.voice_commands[0].type=='true_false'
    assert 'clases en Java' in session.voice_commands[0].topic


def test_exact_false_true_event_showing_animals_example():
    service=VoiceCommands(None)
    session=Session(subject='Java',planned_topic='Herencia')
    add(session,'Agente, Genera un evento de Falso y Verdadero, mostrando un ejemplo de Herencia en Java usando Animales')
    service.detect(session,final=True)
    assert len(session.voice_commands)==1
    assert session.voice_commands[0].type=='true_false'
    assert session.voice_commands[0].topic=='un ejemplo de Herencia en Java usando Animales'


def test_true_false_implementation_requires_shared_example():
    import asyncio
    from types import SimpleNamespace
    from app.models.schemas import TrueFalseWithExample
    gateway=SimpleNamespace(structured=AsyncMock())
    service=VoiceCommands(gateway)
    session=Session(subject='Java',planned_topic='Herencia')
    add(session,'Agente, Genera un evento de Falso y Verdadero mostrando un ejemplo de implementacion en Java de Herencia y Polimorfismo usando animales')
    service.detect(session,final=True)
    assert len(session.voice_commands)==1
    asyncio.run(service.execute(session,session.voice_commands[0]))
    assert gateway.structured.await_args.args[2] is TrueFalseWithExample


def test_summary_command_with_concepts_and_example_published():
    from uuid import uuid4
    app=create_app(Settings(openai_api_key='',_env_file=None))
    app.state.voice_commands.execute=AsyncMock(return_value=Information(title='Resumen: Herencia y Polimorfismo',type='information',content='Resumen de la clase.',concepts=['Herencia: reutiliza comportamiento.','Polimorfismo: diferentes implementaciones.'],example='Animal y Perro.'))
    with TestClient(app) as client:
        sid=client.post('/api/sessions',json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        path=f'/api/sessions/{sid}'
        response=client.post(path+'/commands/text',json={'text':'Generame un resumen de herencia y polimorfismo','request_id':str(uuid4())})
        assert response.status_code==200
        assert response.json()['voice_commands'][0]['type']=='summary'
        teacher=client.get(path+'/room').json()
        activity=client.get('/api/rooms/'+teacher['code']).json()['events'][0]['activity']
        assert len(activity['concepts'])==2
        assert activity['example']=='Animal y Perro.'
