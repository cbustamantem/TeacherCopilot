'use strict';
// All source text is inserted as text nodes, never interpreted as HTML or SVG.
window.CodeDisplay = (() => {
  const diagramRequests = new Map();
  async function diagramImage(source) {
    if (!diagramRequests.has(source)) {
      const endpoint = location.port === '8000' && ['localhost','127.0.0.1'].includes(location.hostname) ? `${location.protocol}//${location.hostname}:8001/api/diagrams` : '/api/diagrams';
      const pending = fetch(endpoint, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({code:source})})
        .then(async response => { const result = await response.json(); if (!response.ok) throw new Error(result.detail || 'No se pudo generar el diagrama.'); return result.diagram_image; });
      diagramRequests.set(source, pending);
      pending.catch(() => diagramRequests.delete(source));
    }
    return diagramRequests.get(source);
  }
  const keywords = new Set('abstract assert boolean break byte case catch char class const continue default do double else enum extends final finally float for if implements import instanceof int interface long native new package private protected public record return short static strictfp super switch synchronized this throw throws transient try var void volatile while yield sealed permits non-sealed true false null'.split(' '));
  function highlighted(source) {
    const pre = document.createElement('pre'), code = document.createElement('code');
    const tokens = source.match(/\/\*[\s\S]*?\*\/|\/\/[^\n]*|"""[\s\S]*?"""|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|@[\w.]+|\b\d+(?:\.\d+)?[fFdDlL]?\b|\b[A-Za-z_$][\w$]*\b|[^\w\s]|\s+|./g) || [];
    for (const token of tokens) {
      const span = document.createElement('span'); span.textContent = token;
      if (/^\/[/\*]/.test(token)) span.className = 'syntax-comment';
      else if (/^["']/.test(token)) span.className = 'syntax-string';
      else if (keywords.has(token)) span.className = 'syntax-keyword';
      else if (/^\d/.test(token)) span.className = 'syntax-number';
      else if (/^@/.test(token)) span.className = 'syntax-annotation';
      else if (/^[A-Z]/.test(token)) span.className = 'syntax-type';
      code.append(span);
    }
    pre.append(code); return pre;
  }
  function classes(source) {
    // Ignore comments and literals so example text cannot create fictitious classes.
    const clean = source.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*|"""[\s\S]*?"""|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/g, ' ');
    const nodes = [];
    for (const match of clean.matchAll(/\b(class|interface|enum|record)\s+(\w+)([^{};]*)\{/g)) {
      const header = match[3].replace(/<[^<>]*>/g, '');
      const parents = [];
      for (const relation of header.matchAll(/\b(extends|implements)\s+([\w.,\s]+?)(?=\b(?:implements|permits)\b|$)/g)) {
        relation[2].split(',').forEach(name => {
          const parent = name.trim().split('.').pop();
          if (parent) parents.push({name:parent, kind:relation[1]});
        });
      }
      nodes.push({name:match[2],kind:match[1],parents});
    }
    return nodes;
  }
  function diagram(source) {
    const nodes = classes(source);
    if (!nodes.length) return null;
    const ns = 'http://www.w3.org/2000/svg';
    function svgEl(tag, attributes = {}, text) {
      const e = document.createElementNS(ns, tag);
      for (const [key,value] of Object.entries(attributes)) e.setAttribute(key,String(value));
      if (text !== undefined) e.textContent = text;
      return e;
    }
    const width = 640, height = nodes.length * 100 + 35;
    const svg = svgEl('svg', {viewBox:`0 0 ${width} ${height}`, role:'img', 'aria-label':'Diagrama de clases: herencia e implementación'});
    svg.append(svgEl('title', {}, 'Clases del ejemplo y sus relaciones'));
    const centers = new Map(nodes.map((node,i) => [node.name, 50+i*100]));
    // Arrows point to the parent. Each relationship gets its own outer lane.
    let lane = 0;
    for (const node of nodes) for (const parent of node.parents) {
      if (!centers.has(parent.name)) continue;
      const y1 = centers.get(node.name), y2 = centers.get(parent.name), x = 420 + (lane++ % 6)*30;
      svg.append(svgEl('path', {d:`M 390 ${y1} H ${x} V ${y2} H 402`,fill:'none',stroke:'#35796d','stroke-width':2,...(parent.kind==='implements'?{'stroke-dasharray':'6 4'}:{})}));
      svg.append(svgEl('path', {d:`M 390 ${y2} L 402 ${y2-6} L 402 ${y2+6} Z`,fill:'white',stroke:'#35796d','stroke-width':2}));
    }
    nodes.forEach(node => {
      const y = centers.get(node.name);
      svg.append(svgEl('rect',{x:30,y:y-30,width:360,height:65,rx:8,fill:'#edf5f1',stroke:'#65988b'}));
      svg.append(svgEl('text',{x:48,y:y-8,fill:'#52736d','font-size':12},node.kind));
      svg.append(svgEl('text',{x:48,y:y+16,fill:'#182e36','font-size':17,'font-family':'monospace'},node.name));
    });
    const figure = document.createElement('figure');figure.className='class-diagram';
    const caption = document.createElement('figcaption');caption.textContent='Guía de clases · flecha hacia la clase padre · línea punteada: implementación. Se muestran declaraciones y relaciones explícitas del ejemplo.';
    figure.append(svg,caption);return figure;
  }
  function append(target, example) {
    target.append(highlighted(example.code));
    const figure = document.createElement('figure'); figure.className = 'class-diagram';
    function show(image) {
      const img = document.createElement('img'); img.src = image;
      img.alt = 'Diagrama de clases generado con PlantUML'; img.style.maxWidth = '100%';
      const caption = document.createElement('figcaption'); caption.textContent = 'Diagrama de clases · PlantUML · herencia e implementación';
      figure.replaceChildren(img, caption);
    }
    if (example.diagram_image) show(example.diagram_image);
    else {
      const message = document.createElement('p'); message.textContent = 'Generando diagrama con PlantUML…';
      figure.append(message);
      const load = () => diagramImage(example.code).then(show).catch(error => {
        message.textContent = error.message;
        const retry = document.createElement('button'); retry.type = 'button'; retry.textContent = 'Reintentar diagrama';
        retry.onclick = () => { figure.replaceChildren(message); message.textContent = 'Generando diagrama con PlantUML…'; load(); };
        figure.replaceChildren(message, retry);
      });
      load();
    }
    target.append(figure);
  }
  return {append, classes, highlighted, diagram};
})();
