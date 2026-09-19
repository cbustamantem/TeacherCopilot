import httpx
from fastapi.testclient import TestClient
from app.student_gateway import create_gateway


def test_public_gateway_only_forwards_student_routes():
    calls=[]
    def handle(request):
        calls.append(request)
        return httpx.Response(200,json={'ok':True})
    with TestClient(create_gateway(httpx.MockTransport(handle))) as client:
        assert client.get('/').status_code==200
        for path in ['/docs','/openapi.json','/api/config','/api/sessions','/static/app.js','/static/index.html','/api/sessions/secret/room']:
            assert client.get(path).status_code==404
        assert client.post('/api/sessions',json={}).status_code==404
        assert not calls
        code='a'*32
        assert client.get('/join/'+code).status_code==200
        assert client.get('/api/rooms/'+code,headers={'X-Participant-Token':'own-token'}).status_code==200
        assert calls[-1].headers['X-Participant-Token']=='own-token'
        assert client.post('/api/rooms/'+code+'/join',json={'name':'Ana'}).status_code==200
        assert client.post('/api/rooms/'+code+'/events/'+'b'*32+'/answers',json={'choices':[1,2,3]}).status_code==200
        assert client.post('/api/rooms/'+code+'/join',content=b'x'*16001).status_code==413


def test_diagram_endpoint_supports_existing_code_and_validates_body():
    from unittest.mock import patch
    with patch('app.student_gateway.render',return_value='data:image/svg+xml;base64,PHN2Zz4='):
        with TestClient(create_gateway(httpx.MockTransport(lambda r:httpx.Response(200)))) as client:
            response=client.post('/api/diagrams',json={'code':'class Animal {} class Perro extends Animal {}'},headers={'Origin':'http://localhost:8000'})
            assert response.status_code==200
            assert response.json()['diagram_engine']=='PlantUML'
            assert response.headers['access-control-allow-origin']=='http://localhost:8000'
            assert client.post('/api/diagrams',json={}).status_code==422
            assert client.post('/api/diagrams',content=b'x'*32001).status_code==413
            assert client.get('/api/sessions').status_code==404
