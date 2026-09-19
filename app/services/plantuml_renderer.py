"""Render trusted PlantUML built from Java declarations, never execute model directives."""
import base64
import os
import re
import subprocess
from functools import lru_cache
from app.config import ROOT


def source_for(code):
    clean = re.sub(r'/\*[\s\S]*?\*/|//[^\n]*|"""[\s\S]*?"""|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', ' ', code)
    declarations = list(re.finditer(r'\b(class|interface|enum|record)\s+([A-Za-z_$][\w$]*)([^{};]*)\{', clean))
    lines = ['@startuml', 'skinparam backgroundColor #FAFCFB', 'skinparam classBackgroundColor #EDF5F1', 'skinparam classBorderColor #35796D', 'hide empty members']
    relations = []
    # Identifiers alone are copied, not raw code, comments or PlantUML instructions.
    for index, match in enumerate(declarations):
        kind, name, header = match.groups()
        kind = 'class' if kind == 'record' else kind
        lines.append(f'{kind} "{name}" as N{index}')
        header = re.sub(r'<[^<>]*>', '', header)
        for relation in re.finditer(r'\b(extends|implements)\s+([\w.,\s]+?)(?=\b(?:implements|permits)\b|$)', header):
            for parent in relation.group(2).split(','):
                parent = parent.strip().split('.')[-1]
                if re.fullmatch(r'[A-Za-z_$][\w$]*', parent):
                    relations.append((index, parent, relation.group(1)))
    indexes = {m.group(2): f'N{i}' for i,m in enumerate(declarations)}
    for child, parent, kind in relations:
        if parent not in indexes:
            alias = f'E{len(indexes)}'
            indexes[parent] = alias
            lines.append(f'class "{parent}" as {alias}')
        lines.append(f'{indexes[parent]} {"<|.." if kind == "implements" else "<|--"} N{child}')
    if not declarations:
        lines.append('note "El ejemplo no declara clases explícitas." as NoClasses')
    lines.append('@enduml')
    return '\n'.join(lines)


@lru_cache(maxsize=64)
def render(code):
    jar = ROOT / '.tools/plantuml.jar'
    if not jar.is_file():
        raise RuntimeError('Falta .tools/plantuml.jar. Instalá PlantUML para mostrar el diagrama.')
    env = {**os.environ, 'PLANTUML_SECURITY_PROFILE':'SECURE'}
    if os.path.isfile('/opt/homebrew/bin/dot'):
        env['GRAPHVIZ_DOT'] = '/opt/homebrew/bin/dot'
    try:
        result = subprocess.run(['java', '-Djava.awt.headless=true', '-jar', str(jar), '-tsvg', '-pipe', '-nometadata'],
                                input=source_for(code), text=True, capture_output=True, timeout=20, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError('No se pudo ejecutar PlantUML. Verificá Java y Graphviz.') from exc
    if result.returncode or '<svg' not in result.stdout:
        raise RuntimeError('PlantUML no pudo renderizar el diagrama de clases.')
    return 'data:image/svg+xml;base64,' + base64.b64encode(result.stdout.encode()).decode()


def attach(content):
    example = content if content['type'] == 'code_example' else (content.get('example_code') or content.get('example'))
    if isinstance(example, dict):
        try:
            example['diagram_image'] = render(example['code'])
            example['diagram_engine'] = 'PlantUML'
        except RuntimeError as exc:
            example['diagram_error'] = str(exc)
