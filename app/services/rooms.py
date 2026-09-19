from uuid import uuid4
from fastapi import HTTPException
from app.services.plantuml_renderer import attach

class Rooms:
    def __init__(self):
        self.rooms = {}
        self.session_rooms = {}

    def create(self, session):
        room = {'code':uuid4().hex, 'session_id':session.session_id, 'subject':session.subject,
                'topic':session.planned_topic, 'participants':{}, 'events':[], 'active':True}
        self.rooms[room['code']] = room
        self.session_rooms[session.session_id] = room
        return room

    def get(self, code):
        if code not in self.rooms:
            raise HTTPException(404, 'Sala no encontrada. Puede haberse reiniciado el servidor.')
        return self.rooms[code]

    def publish(self, session, activity):
        room = self.session_rooms.get(session.session_id)
        if not room:
            return
        content = activity.model_dump()
        attach(content)
        self.finish(session.session_id)
        if content['type'] == 'true_false':
            for question in content['questions']:
                question['options'] = ['Falso', 'Verdadero']
        room['events'].append({'id':uuid4().hex, 'activity':content, 'closed':False, 'answers':{}, 'insight':None})

    def finish(self, session_id):
        room = self.session_rooms.get(session_id)
        if not room or not room['events']:
            return None
        event = room['events'][-1]
        if event['closed']:
            return event['insight']
        event['closed'] = True
        answers = list(event['answers'].values())
        activity = event['activity']
        insight = {'title':activity['title'], 'participants':len(room['participants']),
                   'responses':len(answers), 'participation_percent':round(100*len(answers)/len(room['participants']),1) if room['participants'] else 0,
                   'questions':[], 'average_percent':None, 'recommendation':'No hubo respuestas; no es posible evaluar la comprensión.'}
        if activity['type'] in ('quiz', 'true_false') and answers:
            for index, q in enumerate(activity['questions']):
                counts = [sum(a['choices'][index] == option for a in answers) for option in range(len(q['options']))]
                correct = counts[q['correct_answer']]
                insight['questions'].append({'question':q['question'], 'options':q['options'], 'counts':counts,
                    'correct_answer':q['correct_answer'], 'correct_percent':round(100*correct/len(answers),1)})
            insight['average_percent'] = round(sum(q['correct_percent'] for q in insight['questions'])/len(activity['questions']),1)
            weakest = min(insight['questions'], key=lambda q:q['correct_percent'])
            insight['recommendation'] = ('Reforzar: '+weakest['question']) if weakest['correct_percent'] < 70 else 'El grupo que respondió demuestra buena comprensión. Podés avanzar con una aplicación del tema.'
        elif activity['type'] in ('coding_exercise','conceptual_question'):
            insight['written_answers'] = [{'name':room['participants'][token], 'text':a['text']} for token,a in event['answers'].items()]
            insight['recommendation'] = 'Revisá las respuestas abiertas; no se asignó una calificación automática.'
        elif activity['type'] in ('information', 'code_example'):
            insight['recommendation'] = 'Se compartió material informativo; este evento no solicita respuestas.'
        event['insight'] = insight
        return insight

    def public(self, room, participant=None):
        events = []
        for event in room['events']:
            activity = dict(event['activity'])
            if activity['type'] in ('quiz', 'true_false'):
                activity['questions'] = [{'question':q['question'], 'options':q['options']} for q in activity['questions']]
            activity.pop('expected_answer', None)
            events.append({'id':event['id'], 'activity':activity, 'closed':event['closed'], 'answered':participant in event['answers']})
        return {'subject':room['subject'], 'topic':room['topic'], 'active':room['active'], 'events':events,
                'report':self.student_report(room, participant) if not room['active'] and participant in room['participants'] else None}

    def teacher(self, session_id):
        room = self.session_rooms.get(session_id)
        if not room:
            raise HTTPException(404, 'Sala no encontrada.')
        return {'ambiguous_class':room.get('ambiguous_class'), 'code':room['code'], 'participants':len(room['participants']), 'active':room['active'],
                'class_report':self.class_report(room) if not room['active'] else None,
                'events':[{'id':e['id'], 'title':e['activity']['title'], 'closed':e['closed'],
                           'ambiguous_status':e.get('ambiguous_status'), 'ambiguous_error':e.get('ambiguous_error'), 'ambiguous_document':e.get('ambiguous_document'), 'responses':len(e['answers']), 'activity':e['activity'], 'insight':e['insight']} for e in room['events']]}

    def student_report(self, room, participant):
        activities = []
        total = correct = answered = 0
        for event in room['events']:
            activity = event['activity']
            if activity['type'] not in ('quiz', 'true_false'):
                continue
            answer = event['answers'].get(participant)
            questions = []
            for index, question in enumerate(activity['questions']):
                choice = answer['choices'][index] if answer else None
                is_correct = choice == question['correct_answer'] if choice is not None else False
                total += 1
                correct += int(is_correct)
                answered += int(choice is not None)
                questions.append({'question':question['question'], 'your_answer':question['options'][choice] if choice is not None else None,
                    'correct_answer':question['options'][question['correct_answer']], 'correct':is_correct,
                    'explanation':question['explanation'],
                    'helper':('Buen trabajo: '+question['explanation']) if is_correct else ('Para repasar: '+question['explanation'])})
            activities.append({'title':activity['title'], 'answered':answer is not None, 'questions':questions})
        return {'name':room['participants'][participant], 'activities':activities, 'total_questions':total,
                'answered_questions':answered, 'correct_answers':correct,
                'accuracy_percent':round(100*correct/answered,1) if answered else None,
                'message':'Revisá las explicaciones de tus errores y las actividades que no respondiste.' if answered else 'No registraste respuestas evaluables. Usá las explicaciones como guía de repaso.'}

    def class_report(self, room):
        assessable = [e for e in room['events'] if e['activity']['type'] in ('quiz','true_false','conceptual_question','coding_exercise')]
        students = []
        for token, name in room['participants'].items():
            report = self.student_report(room, token)
            submitted = sum(token in e['answers'] for e in assessable)
            students.append({'name':name, 'submitted_activities':submitted, 'available_activities':len(assessable),
                'participation_percent':round(100*submitted/len(assessable),1) if assessable else None,
                'accuracy_percent':report['accuracy_percent'], 'correct_answers':report['correct_answers'],
                'answered_questions':report['answered_questions']})
        responding = sum(s['submitted_activities'] > 0 for s in students)
        correct = sum(s['correct_answers'] for s in students)
        answered = sum(s['answered_questions'] for s in students)
        return {'students':students, 'participants':len(students), 'responding_students':responding,
                'participation_percent':round(100*responding/len(students),1) if students else 0,
                'accuracy_percent':round(100*correct/answered,1) if answered else None,
                'note':'Participación: alumnos con al menos una respuesta. Aciertos: solo preguntas respondidas. Las actividades disponibles incluyen toda la clase, incluso las anteriores al ingreso del alumno.'}
