import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from app.models.schemas import Session, VoiceCommand
from app.services.voice_commands import VoiceCommands
from app.services.activity_generator import ActivityGenerator
from app.services.class_context import programming_language


def test_summary_inherits_java_and_title_without_repeating_language():
    session=Session(subject='Programación en Java',planned_topic='Herencia y Polimorfismo')
    gateway=SimpleNamespace(structured=AsyncMock())
    asyncio.run(VoiceCommands(gateway).execute(session,VoiceCommand(type='summary',topic='Herencia y Polimorfismo')))
    instructions,payload,_=gateway.structured.await_args.args
    data=json.loads(payload)
    assert data['requested_language']=='Java'
    assert data['class_title']=='Herencia y Polimorfismo'
    assert data['subject']=='Programación en Java'
    assert data['lecture_context']['programming_language']=='Java'
    assert isinstance(data['lecture_context'],dict)
    assert 'no lo repita' in instructions


def test_explicit_language_overrides_class_default():
    gateway=SimpleNamespace(structured=AsyncMock())
    session=Session(subject='Java',planned_topic='Herencia')
    asyncio.run(VoiceCommands(gateway).execute(session,VoiceCommand(type='code_example',topic='Herencia',language='Python')))
    assert json.loads(gateway.structured.await_args.args[1])['requested_language']=='Python'


def test_activity_generator_also_includes_class_title():
    gateway=SimpleNamespace(structured=AsyncMock())
    session=Session(subject='Java',planned_topic='Herencia')
    asyncio.run(ActivityGenerator(gateway).generate(session,'quiz'))
    assert json.loads(gateway.structured.await_args.args[1])['class_title']=='Herencia'
    assert programming_language(Session(subject='JavaScript',planned_topic='Clases'))=='JavaScript'
    assert programming_language(Session(subject='Historia',planned_topic='Roma')) is None
