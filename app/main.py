from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.config import Settings, ROOT
from app.api import sessions, audio, analysis, commands, rooms, ambiguous
from app.services.ambiguous import AmbiguousPublisher
from app.services.store import SessionStore
from app.services.rooms import Rooms
from app.services.voice_commands import VoiceCommands
from app.services.openai_gateway import OpenAIGateway
from app.services.transcription import TranscriptionService
from app.services.lecture_analyzer import LectureAnalyzer
from app.services.activity_generator import ActivityGenerator


def create_app(settings=None):
    settings = settings or Settings()
    gateway = OpenAIGateway(settings)

    @asynccontextmanager
    async def lifespan(app):
        yield
        if gateway.client:
            await gateway.client.close()

    app = FastAPI(title='Classroom Copilot', lifespan=lifespan)
    app.state.settings = settings
    app.state.ambiguous = AmbiguousPublisher(settings)
    app.state.store = SessionStore()
    app.state.rooms = Rooms()
    app.state.transcription = TranscriptionService(gateway)
    app.state.analyzer = LectureAnalyzer(gateway)
    app.state.generator = ActivityGenerator(gateway)
    app.state.voice_commands = VoiceCommands(gateway)
    for router in (sessions.router, audio.router, analysis.router, commands.router, rooms.router, ambiguous.router):
        app.include_router(router)
    app.mount('/static', StaticFiles(directory=ROOT / 'app/static'), name='static')

    @app.get('/')
    async def index():
        return FileResponse(ROOT / 'app/static/index.html')

    @app.get('/join/{code}')
    async def student(code: str):
        return FileResponse(ROOT / 'app/static/student.html')

    @app.get('/api/config')
    async def config():
        return {'audio_chunk_seconds': settings.audio_chunk_seconds,
                'analysis_interval_seconds': settings.analysis_interval_seconds,
                'configured': bool(settings.openai_api_key)}

    return app

app = create_app()
