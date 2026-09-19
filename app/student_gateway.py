"""Public student-only proxy. Teacher routes are never forwarded to the tunnel."""
import re
import asyncio
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.services.plantuml_renderer import render
from fastapi.responses import Response, HTMLResponse, JSONResponse

PUBLIC_ROUTES = {
    'GET': re.compile(r'^/(?:join/[a-f0-9]{32}|static/(?:student\.html|student\.js|styles\.css|code-display\.js)|api/rooms/[a-f0-9]{32})$'),
    'POST': re.compile(r'^/api/rooms/[a-f0-9]{32}/(?:join|events/[a-f0-9]{32}/answers)$'),
}


def create_gateway(transport=None):
    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(base_url='http://127.0.0.1:8000', transport=transport, timeout=20) as client:
            app.state.upstream = client
            yield

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:8000', 'http://127.0.0.1:8000'], allow_methods=['POST'], allow_headers=['Content-Type'])
    render_slots = asyncio.Semaphore(2)

    @app.post('/api/diagrams')
    async def diagram(request: Request):
        body = bytearray()
        async for part in request.stream():
            body.extend(part)
            if len(body) > 32000:
                return JSONResponse({'detail':'El ejemplo supera el tamaño permitido.'}, status_code=413)
        try:
            import json
            data = json.loads(body)
            code = data.get('code') if isinstance(data, dict) else None
            if not isinstance(code, str) or not code.strip():
                raise ValueError()
        except (ValueError, TypeError):
            return JSONResponse({'detail':'Se necesita el código del ejemplo.'}, status_code=422)
        try:
            async with render_slots:
                image = await asyncio.to_thread(render, code)
            return {'diagram_image':image, 'diagram_engine':'PlantUML'}
        except RuntimeError as exc:
            return JSONResponse({'detail':str(exc)}, status_code=503)

    @app.api_route('/{path:path}', methods=['GET','POST','PUT','DELETE','PATCH','OPTIONS','HEAD'])
    async def forward(path: str, request: Request):
        if path == '' and request.method == 'GET':
            return HTMLResponse('<!doctype html><html lang="es"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Classroom Copilot</title><h1>Sala de alumnos</h1><p>Ingresá mediante el enlace o QR que compartió tu profesor.</p></html>')
        rule = PUBLIC_ROUTES.get(request.method)
        if rule is None or not rule.fullmatch('/'+path):
            return JSONResponse({'detail':'Ruta no disponible en el acceso para alumnos.'}, status_code=404)
        body = bytearray()
        async for part in request.stream():
            body.extend(part)
            if len(body) > 16000:
                return JSONResponse({'detail':'Solicitud demasiado grande.'}, status_code=413)
        headers = {'Content-Type':request.headers.get('content-type','application/json')}
        token = request.headers.get('x-participant-token')
        if token:
            headers['X-Participant-Token'] = token
        try:
            upstream = await request.app.state.upstream.request(request.method, '/'+path, content=bytes(body), headers=headers)
        except httpx.HTTPError:
            return JSONResponse({'detail':'La clase no está disponible en este momento.'}, status_code=503)
        return Response(upstream.content, status_code=upstream.status_code,
                        headers={'Content-Type':upstream.headers.get('content-type','application/json'), 'Cache-Control':'no-store'})
    return app

app = create_gateway()
