from fastapi import APIRouter, Request, BackgroundTasks
from app.api.commands import execute_pending
from app.models.schemas import SessionCreate, Session

router = APIRouter(prefix='/api/sessions')

@router.post('', response_model=Session, status_code=201)
async def create(data: SessionCreate, request: Request):
    session = request.app.state.store.add(data)
    request.app.state.rooms.create(session)
    return session

@router.get('/{session_id}', response_model=Session)
async def get(session_id: str, request: Request):
    return request.app.state.store.get(session_id)

@router.post('/{session_id}/stop', response_model=Session)
async def stop(session_id: str, request: Request, background_tasks: BackgroundTasks):
    store = request.app.state.store
    session = store.get(session_id)
    async with store.locks[session_id]:
        session.active = False
        request.app.state.voice_commands.detect(session, final=True)
        await execute_pending(request.app.state, session)
        request.app.state.rooms.finish(session_id)
        request.app.state.rooms.session_rooms[session_id]['active'] = False
        background_tasks.add_task(request.app.state.ambiguous.publish_all, session, request.app.state.rooms.session_rooms[session_id])
        return session
