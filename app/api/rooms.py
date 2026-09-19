from io import BytesIO
from uuid import uuid4
import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Request, HTTPException, Header
from fastapi.responses import Response
from pydantic import BaseModel, Field, ConfigDict, StrictInt

router = APIRouter(prefix='/api')

class Join(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)

class Answer(BaseModel):
    choices: list[StrictInt] = Field(default_factory=list, max_length=3)
    text: str = Field(default='', max_length=10000)

@router.get('/sessions/{session_id}/room')
async def teacher(session_id: str, request: Request):
    state = request.app.state
    result = state.rooms.teacher(session_id)
    base = state.settings.public_base_url or str(request.base_url).rstrip('/')
    result['join_url'] = f"{base.rstrip('/')}/join/{result['code']}"
    return result

@router.get('/sessions/{session_id}/room/qr')
async def qr(session_id: str, request: Request):
    data = await teacher(session_id, request)
    output = BytesIO()
    qrcode.make(data['join_url'], image_factory=qrcode.image.svg.SvgPathImage).save(output)
    return Response(output.getvalue(), media_type='image/svg+xml')

@router.post('/sessions/{session_id}/room/finish')
async def finish(session_id: str, request: Request):
    state = request.app.state
    state.store.get(session_id)
    state.rooms.finish(session_id)
    return await teacher(session_id, request)

@router.post('/rooms/{code}/join')
async def join(code: str, data: Join, request: Request):
    room = request.app.state.rooms.get(code)
    if not room['active']:
        raise HTTPException(409, 'La clase finalizó.')
    token = uuid4().hex
    room['participants'][token] = data.name
    return {'participant_token':token}

@router.get('/rooms/{code}')
async def room(code: str, request: Request, x_participant_token: str | None = Header(default=None)):
    service = request.app.state.rooms
    return service.public(service.get(code), x_participant_token)

@router.post('/rooms/{code}/events/{event_id}/answers')
async def answer(code: str, event_id: str, data: Answer, request: Request, x_participant_token: str = Header(...)):
    room = request.app.state.rooms.get(code)
    if x_participant_token not in room['participants']:
        raise HTTPException(403, 'Ingresá a la sala para responder.')
    event = next((e for e in room['events'] if e['id'] == event_id), None)
    if event is None:
        raise HTTPException(404, 'Actividad no encontrada.')
    if event['closed'] or not room['active']:
        raise HTTPException(409, 'La actividad ya finalizó.')
    if x_participant_token in event['answers']:
        return {'accepted':True}
    kind = event['activity']['type']
    if kind in ('quiz', 'true_false'):
        if len(data.choices) != len(event['activity']['questions']) or any(c < 0 or c >= len(event['activity']['questions'][i]['options']) for i,c in enumerate(data.choices)):
            raise HTTPException(422, 'Respondé todas las preguntas con opciones válidas.')
    elif kind in ('coding_exercise','conceptual_question'):
        if not data.text.strip():
            raise HTTPException(422, 'Escribí una respuesta.')
    else:
        raise HTTPException(409, 'Esta actividad es solo informativa.')
    event['answers'][x_participant_token] = data.model_dump()
    return {'accepted':True}
