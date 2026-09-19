import logging
from datetime import datetime
from fastapi import APIRouter, Request, UploadFile, File, Form, HTTPException
from app.models.schemas import Chunk, now

router = APIRouter(prefix='/api/sessions')
logger = logging.getLogger('uvicorn.error')
MIMES = {'audio/webm': 'webm', 'video/webm': 'webm', 'audio/mp4': 'mp4', 'audio/mpeg': 'mp3', 'audio/wav': 'wav', 'audio/x-wav': 'wav'}

@router.post('/{session_id}/audio', response_model=Chunk)
async def upload(session_id: str, request: Request, audio: UploadFile = File(...),
                 chunk_id: str = Form(..., min_length=1, max_length=100), timestamp: datetime = Form(...)):
    store = request.app.state.store
    session = store.get(session_id)
    mime = (audio.content_type or '').split(';')[0]
    if mime not in MIMES:
        raise HTTPException(415, 'Formato de audio no compatible.')
    data = await audio.read(20 * 1024 * 1024 + 1)
    await audio.close()
    if not data or len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, 'El audio está vacío o supera 20 MB.')
    if timestamp.tzinfo is None:
        raise HTTPException(422, 'El timestamp debe incluir zona horaria.')
    async with store.locks[session_id]:
        existing = next((c for c in session.chunks if c.chunk_id == chunk_id), None)
        if existing:
            return existing
        if not session.active:
            raise HTTPException(409, 'La sesión está detenida.')
        text = await request.app.state.transcription.transcribe(data, f'chunk.{MIMES[mime]}', mime)
        chunk = Chunk(session_id=session_id, chunk_id=chunk_id, timestamp=min(timestamp, now()), transcript=text)
        session.chunks.append(chunk)
        if text:
            session.transcript += ('\n' if session.transcript else '') + text
        logger.info(
            'Transcripción | sesión=%s | fragmento=%s | timestamp=%s | texto=%r',
            session_id, chunk_id, chunk.timestamp.isoformat(),
            text or '[sin texto reconocido]',
        )
        return chunk
