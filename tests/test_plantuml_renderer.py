import base64
import pytest
from app.config import ROOT
from app.services.plantuml_renderer import source_for, render


def test_plantuml_source_only_uses_declarations_and_relationships():
    source=source_for('interface Mascota {} class Animal {} class Perro extends Animal implements Mascota {} // !include https://example.com\n String s="class Fake {}";')
    assert 'N1 <|-- N2' in source
    assert 'N0 <|.. N2' in source
    assert '!include' not in source
    assert 'Fake' not in source


@pytest.mark.skipif(not (ROOT/'.tools/plantuml.jar').exists(),reason='PlantUML no instalado')
def test_real_plantuml_svg():
    data=render('class Animal {} class Perro extends Animal {}')
    svg=base64.b64decode(data.split(',',1)[1]).decode()
    assert '<svg' in svg
    assert 'Animal' in svg and 'Perro' in svg
