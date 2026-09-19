"""Shared course context for every model request."""
import re

CLASS_CONTEXT_INSTRUCTIONS = (
    'Interpretá el pedido dentro de la materia (subject) y el título/tema de la clase '
    '(class_title, planned_topic). Conservá ese contexto aunque el profesor no lo repita. '
    'Usá programming_language como lenguaje predeterminado de los ejemplos de programación; '
    'si la clase es Java, herencia y polimorfismo se explican en Java, no en otro lenguaje. '
    'Un lenguaje solicitado explícitamente en el comando tiene prioridad. '
    'No preguntes por información que ya figura en el contexto de clase. '
)


def programming_language(session):
    configured = session.subject + ' ' + session.planned_topic
    for name, pattern in [('JavaScript',r'\bjavascript\b'),('TypeScript',r'\btypescript\b'),
                          ('Java',r'\bjava\b'),('Python',r'\bpython\b'),('C#',r'(?<!\w)c#(?!\w)'),
                          ('C++',r'(?<!\w)c\+\+(?!\w)'),('Kotlin',r'\bkotlin\b')]:
        if re.search(pattern, configured, re.I):
            return name
    return None


def class_context(session):
    return {'class_title':session.planned_topic, 'subject':session.subject,
            'planned_topic':session.planned_topic, 'programming_language':programming_language(session)}
