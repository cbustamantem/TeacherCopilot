import asyncio
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict
from fastapi import APIRouter, Request, HTTPException
from app.models.schemas import Session, Chunk, now

router = APIRouter(prefix='/api/sessions')

@router.post('/{session_id}/commands', response_model=Session)
async def process(session_id: str, request: Request):
    state = request.app.state
    session = state.store.get(session_id)
    async with state.store.locks[session_id]:
        state.voice_commands.detect(session, final=not session.active)
        await execute_pending(state, session)
        return session

async def execute_pending(state, session):
    session_id = session.session_id
    for command in session.voice_commands:
        if command.status != 'pending':
            continue
        try:
            if command.type == 'finish_event':
                state.rooms.finish(session_id)
            else:
                command.result = await state.voice_commands.execute(session, command)
                await asyncio.to_thread(state.rooms.publish, session, command.result)
            command.status = 'completed'
            if command.type in ('quiz', 'true_false'):
                session.activity = command.result
        except HTTPException as exc:
            command.status = 'failed'
            command.error = str(exc.detail)

@router.post('/{session_id}/commands/{command_id}/retry', response_model=Session)
async def retry(session_id: str, command_id: str, request: Request):
    state = request.app.state
    session = state.store.get(session_id)
    async with state.store.locks[session_id]:
        command = next((c for c in session.voice_commands if c.command_id == command_id), None)
        if command is None:
            raise HTTPException(404, 'Comando no encontrado.')
        if command.status == 'failed':
            command.status = 'pending'
            command.error = None
    return await process(session_id, request)


@router.post('/{session_id}/commands/arm', response_model=Session)
async def arm(session_id: str, request: Request):
    state = request.app.state
    session = state.store.get(session_id)
    async with state.store.locks[session_id]:
        if not session.active:
            raise HTTPException(409, 'Iniciá una clase para comandar al Agente.')
        # Only future transcriptions supply the instruction for the button.
        state.voice_commands.detect(session)
        session.bot_armed = True
        session.command_buffer = 'Agente, '
        session.command_defer_until_chunks = 0
        return session



class TextCommand(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=1500)
    request_id: UUID

@router.post('/{session_id}/commands/text', response_model=Session)
async def text_command(session_id: str, data: TextCommand, request: Request):
    state = request.app.state
    session = state.store.get(session_id)
    async with state.store.locks[session_id]:
        if any(c.command_id == str(data.request_id) for c in session.voice_commands):
            return session
        if not session.active:
            raise HTTPException(409, 'Iniciá una clase para enviar instrucciones.')
        # Text is an explicit command; keep it separate from microphone context.
        candidate = Session(subject=session.subject, planned_topic=session.planned_topic)
        text = data.text if data.text.lower().startswith('agente') else 'Agente, '+data.text
        candidate.chunks.append(Chunk(session_id=session_id, chunk_id=str(data.request_id), timestamp=now(), transcript=text))
        state.voice_commands.detect(candidate, final=True)
        if len(candidate.voice_commands) != 1:
            raise HTTPException(422, 'No reconocí la instrucción. Podés escribir: Genera un ejemplo de clases en Java, de herencia y polimorfismo; Genera un evento de Falso y Verdadero, mostrando un ejemplo de Herencia en Java usando Animales; Genera un quiz de…; Muestra información acerca de…; Genera un diagrama de clases de…; Generame un resumen de herencia y polimorfismo; o Finalizar evento.')
        command = candidate.voice_commands[0]
        command.command_id = str(data.request_id)
        session.voice_commands.append(command)
        await execute_pending(state, session)
        return session
