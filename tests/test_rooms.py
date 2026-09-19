from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.models.schemas import Quiz, Chunk, now


def test_room_quiz_and_results():
    app=create_app(Settings(openai_api_key='',_env_file=None))
    with TestClient(app) as client:
        sid=client.post('/api/sessions',json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        teacher=f'/api/sessions/{sid}'
        room=client.get(teacher+'/room').json()
        code=room['code']; path=f'/api/rooms/{code}'
        assert sid not in room['join_url']
        assert client.get(teacher+'/room/qr').headers['content-type']=='image/svg+xml'
        assert client.get('/join/'+code).status_code==200
        assert client.get(path).json()['events']==[]
        token=client.post(path+'/join',json={'name':'Ana'}).json()['participant_token']
        headers={'X-Participant-Token':token}
        session=app.state.store.get(sid)
        quiz=Quiz(title='Quiz',type='quiz',questions=[{'question':str(i),'options':['A','B','C','D'],'correct_answer':0,'explanation':'Porque A'} for i in range(3)])
        app.state.rooms.publish(session,quiz)
        public=client.get(path,headers=headers).json()
        assert 'correct_answer' not in str(public)
        assert 'explanation' not in str(public)
        assert 'session_id' not in public
        event=public['events'][0]['id']; url=path+'/events/'+event+'/answers'
        assert client.post(url,headers={'X-Participant-Token':'bad'},json={'choices':[0,0,1]}).status_code==403
        assert client.post(url,headers=headers,json={'choices':[0]}).status_code==422
        assert client.post(url,headers=headers,json={'choices':[0,0,1]}).status_code==200
        assert client.post(url,headers=headers,json={'choices':[0,0,0]}).status_code==200
        assert client.get(teacher+'/room').json()['events'][0]['responses']==1
        session.chunks.append(Chunk(session_id=sid,chunk_id='finish',timestamp=now(),transcript='finalizar evento'))
        result=client.post(teacher+'/commands')
        assert result.status_code==200
        insight=client.get(teacher+'/room').json()['events'][0]['insight']
        assert insight['average_percent']==66.7
        assert insight['participation_percent']==100
        assert client.post(url,headers=headers,json={'choices':[0,0,0]}).status_code==409
        assert client.get(path,headers=headers).json()['events'][0]['answered']
        assert 'insight' not in client.get(path).json()['events'][0]
        app.state.rooms.publish(session,quiz)
        result=client.post(teacher+'/room/finish').json()
        assert result['events'][-1]['insight']['responses']==0
        assert result['events'][-1]['insight']['average_percent'] is None
        client.post(teacher+'/stop')
        assert client.post(path+'/join',json={'name':'Nuevo'}).status_code==409


def test_final_reports_are_personal_and_include_true_false():
    from app.models.schemas import TrueFalseQuiz
    app=create_app(Settings(openai_api_key='',_env_file=None))
    with TestClient(app) as client:
        sid=client.post('/api/sessions',json={'subject':'Java','planned_topic':'Herencia'}).json()['session_id']
        teacher=f'/api/sessions/{sid}'
        code=client.get(teacher+'/room').json()['code']
        path=f'/api/rooms/{code}'
        ana=client.post(path+'/join',json={'name':'Ana'}).json()['participant_token']
        bob=client.post(path+'/join',json={'name':'Bob'}).json()['participant_token']
        session=app.state.store.get(sid)
        quiz=TrueFalseQuiz(title='Verdadero o falso',type='true_false',questions=[{'question':f'Afirmación {i}','correct_answer':1,'explanation':'Usá la regla de herencia.'} for i in range(3)])
        app.state.rooms.publish(session,quiz)
        event=client.get(path).json()['events'][0]
        assert event['activity']['questions'][0]['options']==['Falso','Verdadero']
        assert 'correct_answer' not in str(event)
        headers={'X-Participant-Token':ana}
        url=path+'/events/'+event['id']+'/answers'
        assert client.post(url,headers=headers,json={'choices':[2,1,1]}).status_code==422
        assert client.post(url,headers=headers,json={'choices':[0,1,1]}).status_code==200
        assert client.get(path,headers=headers).json()['report'] is None
        client.post(teacher+'/stop')
        report=client.get(path,headers=headers).json()['report']
        assert report['correct_answers']==2
        assert report['accuracy_percent']==66.7
        assert report['activities'][0]['questions'][0]['your_answer']=='Falso'
        assert report['activities'][0]['questions'][0]['helper'].startswith('Para repasar:')
        assert client.get(path).json()['report'] is None
        assert client.get(path,headers={'X-Participant-Token':'invalid'}).json()['report'] is None
        bob_report=client.get(path,headers={'X-Participant-Token':bob}).json()['report']
        assert bob_report['name']=='Bob'
        assert bob_report['answered_questions']==0
        assert bob_report['accuracy_percent'] is None
        class_report=client.get(teacher+'/room').json()['class_report']
        assert class_report['participation_percent']==50
        assert class_report['responding_students']==1
        assert len(class_report['students'])==2


def test_shared_code_example_visible_to_students_without_answers():
    from app.models.schemas import TrueFalseWithExample, CodeExample
    from app.services.rooms import Rooms
    from app.models.schemas import Session
    session=Session(subject='Java',planned_topic='Herencia')
    rooms=Rooms();room=rooms.create(session)
    activity=TrueFalseWithExample(title='Animales',type='true_false',example=CodeExample(title='Implementación',type='code_example',language='Java',code='class Animal {} class Perro extends Animal {}',explanation='Herencia',expected_output=''),questions=[{'question':str(i),'correct_answer':1,'explanation':'Solución'} for i in range(3)])
    rooms.publish(session,activity)
    public=rooms.public(room)['events'][0]['activity']
    assert 'class Perro extends Animal' in public['example']['code']
    assert 'correct_answer' not in str(public)
    assert rooms.teacher(session.session_id)['events'][0]['activity']['example']==public['example']
