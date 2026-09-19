"""Explicit teacher publication to Ambiguous Documents."""
import asyncio
import re
import json
from app.services.rooms import Rooms
import httpx
from fastapi import HTTPException
from app.services.plantuml_renderer import source_for


def api_document(document):
    """The live OpenAPI contract requires Markdown, not an array of blocks."""
    parts = []
    for block in document['content']:
        text = block['text']
        if block['type'] == 'heading':
            parts.append('#' * block.get('level', 2) + ' ' + text)
        else:
            # Preserve literal code, angle brackets and transcripts on import.
            fence = '`' * max(3, 1 + max((len(m.group()) for m in re.finditer(r'`+', text)), default=0))
            parts.append(f'{fence}text\n{text}\n{fence}')
    return {**document, 'content':'\n\n'.join(parts)}


def document_for(session, activity):
    blocks = []
    def paragraph(text):
        if text:
            blocks.append({'type': 'paragraph', 'text': str(text)})
    def heading(text):
        blocks.append({'type': 'heading', 'level': 2, 'text': text})
    paragraph(f'Materia: {session.subject}\nClase: {session.planned_topic}')
    paragraph(activity.get('content') or activity.get('prompt'))
    for concept in activity.get('concepts', []):
        paragraph(concept)
    example = activity if activity['type'] == 'code_example' else activity.get('example_code') or activity.get('example')
    if isinstance(example, dict):
        heading('Ejemplo de implementación')
        paragraph(example.get('explanation'))
        paragraph(example.get('code'))
        paragraph(example.get('expected_output'))
        heading('Diagrama de clases — fuente PlantUML')
        paragraph(source_for(example.get('code', '')))
    elif example:
        heading('Ejemplo')
        paragraph(example)
    for index, question in enumerate(activity.get('questions', []), 1):
        heading(f"{index}. {question['question']}")
        for option in question.get('options', ['Falso', 'Verdadero']):
            paragraph(option)
    return {'type': 'doc', 'title': activity['title'], 'content': blocks}


def class_document_for(session, room):
    blocks = []
    def section(title, text):
        blocks.append({'type':'heading', 'level':2, 'text':title})
        if not isinstance(text, str):
            text = json.dumps(text, ensure_ascii=False, indent=2)
        blocks.append({'type':'paragraph', 'text':text or 'Sin contenido registrado.'})
    section('Datos de la clase', f'Materia: {session.subject}\nTítulo: {session.planned_topic}')
    section('Resumen', session.summary)
    section('Conceptos', session.concepts)
    section('Transcripción completa', session.transcript)
    section('Transcripción por fragmentos', [
        {'fecha':c.timestamp.isoformat(), 'texto':c.transcript} for c in session.chunks])
    if session.analysis:
        section('Análisis de la clase', session.analysis.model_dump(mode='json'))
    section('Instrucciones del profesor', [
        {'tipo':c.type, 'tema':c.topic, 'lenguaje':c.language, 'estado':c.status}
        for c in session.voice_commands])
    for index, event in enumerate(room['events'], 1):
        activity = event['activity']
        section(f"Evento {index}: {activity['title']}", f"Tipo: {activity['type']}")
        blocks.extend(document_for(session, activity)['content'])
        if activity.get('questions'):
            section('Soluciones y explicaciones', activity['questions'])
        if activity.get('expected_answer'):
            section('Respuesta esperada', activity['expected_answer'])
        section('Respuestas de alumnos', [
            {'alumno':room['participants'].get(token, 'Alumno'), **answer}
            for token, answer in event['answers'].items()])
        section('Resultados del evento', event['insight'])
    reports = Rooms()
    section('Participación y resultados del grupo', reports.class_report(room))
    for token, name in room['participants'].items():
        section(f'Informe individual: {name}', reports.student_report(room, token))
    return {'type':'doc', 'title':f'Clase completa — {session.planned_topic}', 'content':blocks}


class AmbiguousPublisher:
    def __init__(self, settings, transport=None):
        self.key = settings.ambiguous_api_key
        self.transport = transport
        self.locks = {}

    async def publish_all(self, session, room):
        await self.publish_class(session, room)
        for event in list(room['events']):
            event['ambiguous_status'] = 'publishing'
            try:
                await self.publish(session, event)
            except HTTPException as exc:
                event['ambiguous_status'] = 'failed'
                event['ambiguous_error'] = exc.detail
            else:
                event['ambiguous_status'] = 'published'
                event.pop('ambiguous_error', None)

    async def publish_class(self, session, room):
        record = room.setdefault('ambiguous_class', {'id':'class-' + session.session_id})
        record['ambiguous_status'] = 'publishing'
        try:
            await self.publish(session, record, class_document_for(session, room))
        except HTTPException as exc:
            record['ambiguous_status'] = 'failed'
            record['ambiguous_error'] = exc.detail
        return record

    async def publish(self, session, event, document=None):
        async with self.locks.setdefault(event['id'], asyncio.Lock()):
            if event.get('ambiguous_document'):
                event['ambiguous_status'] = 'published'
                return event['ambiguous_document']
            if not self.key:
                raise HTTPException(503, 'Configurá AMBIGUOUS_API_KEY en .env y reiniciá el servicio para publicar.')
            try:
                async with httpx.AsyncClient(timeout=30, transport=self.transport) as client:
                    response = await client.post('https://app.ambiguous.ai/api/documents',
                        headers={'Authorization': f'Bearer {self.key}'},
                        json=api_document(document if document is not None else document_for(session, event['activity'])))
                if response.status_code in (401, 403):
                    raise HTTPException(502, 'Ambiguous rechazó la clave o sus permisos para crear documentos.')
                if response.is_error:
                    raise HTTPException(502, f'Ambiguous rechazó la publicación (HTTP {response.status_code}). Revisá el formato del documento o los límites del servicio.')
                document_id = response.json()['id']
                if not isinstance(document_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', document_id):
                    raise ValueError('Invalid document id')
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                raise HTTPException(502, 'No se pudo confirmar la publicación. Revisá tus documentos en Ambiguous antes de reintentar.') from None
            result = {'id': document_id, 'url': f'https://app.ambiguous.ai/docs/{document_id}'}
            event['ambiguous_status'] = 'published'
            event.pop('ambiguous_error', None)
            event['ambiguous_document'] = result
            return result
