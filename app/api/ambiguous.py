from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/sessions')


@router.post('/{session_id}/events/{event_id}/ambiguous')
async def publish(session_id: str, event_id: str, request: Request):
    state = request.app.state
    session = state.store.get(session_id)
    room = state.rooms.session_rooms.get(session_id)
    event = next((e for e in room['events'] if e['id'] == event_id), None) if room else None
    if event is None:
        raise HTTPException(404, 'Evento no encontrado.')
    return await state.ambiguous.publish(session, event)


@router.post('/{session_id}/ambiguous')
async def publish_class(session_id: str, request: Request):
    state = request.app.state
    session = state.store.get(session_id)
    if session.active:
        raise HTTPException(409, 'Finalizá la clase antes de publicar el informe completo.')
    return await state.ambiguous.publish_class(session, state.rooms.session_rooms[session_id])
