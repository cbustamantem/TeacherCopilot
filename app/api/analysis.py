import asyncio
from datetime import timedelta
from fastapi import APIRouter, Request, HTTPException
from app.models.schemas import ActivityRequest, Session, now

router = APIRouter(prefix='/api/sessions')

@router.post('/{session_id}/analyze', response_model=Session)
async def analyze(session_id: str, request: Request):
    state = request.app.state
    session = state.store.get(session_id)
    async with state.store.locks[session_id]:
        interval = timedelta(seconds=state.settings.analysis_interval_seconds)
        if not session.transcript or session.analyzed_chunks == len(session.chunks):
            return session
        if session.last_analysis_at and now() - session.last_analysis_at < interval:
            return session
        result = await state.analyzer.analyze(session)
        session.analysis = result
        session.summary = result.summary
        session.concepts = result.concepts
        session.analyzed_chunks = len(session.chunks)
        session.last_analysis_at = now()
        if (result.should_suggest_activity and session.suggestion is None
                and (session.last_suggestion_at is None or now() - session.last_suggestion_at >= interval * 2)):
            session.suggestion = result
            session.last_suggested_activity = result
            session.last_suggestion_at = now()
        return session

@router.post('/{session_id}/activities')
async def generate(session_id: str, data: ActivityRequest, request: Request):
    state = request.app.state
    session = state.store.get(session_id)
    async with state.store.locks[session_id]:
        if not session.transcript:
            raise HTTPException(409, 'Primero se necesita contenido transcrito de la clase.')
        activity = await state.generator.generate(session, data.type)
        if activity.type != data.type:
            raise HTTPException(502, 'OpenAI devolvió otro tipo de actividad. Reintentá.')
        session.activity = activity
        await asyncio.to_thread(state.rooms.publish, session, activity)
        session.suggestion = None
        session.last_suggestion_at = now()
        return activity

@router.post('/{session_id}/dismiss-suggestion', response_model=Session)
async def dismiss(session_id: str, request: Request):
    store = request.app.state.store
    session = store.get(session_id)
    async with store.locks[session_id]:
        session.suggestion = None
        session.last_suggestion_at = now()
        return session
