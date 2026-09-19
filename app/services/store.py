import asyncio
from fastapi import HTTPException
from app.models.schemas import Session

class SessionStore:
    def __init__(self):
        self.sessions: dict[str, Session] = {}
        self.locks: dict[str, asyncio.Lock] = {}

    def add(self, data):
        session = Session(**data.model_dump())
        self.sessions[session.session_id] = session
        self.locks[session.session_id] = asyncio.Lock()
        return session

    def get(self, session_id):
        if session_id not in self.sessions:
            raise HTTPException(404, 'Sesión no encontrada; pudo perderse al reiniciar el servidor.')
        return self.sessions[session_id]
