'use strict';
const $ = id => document.getElementById(id);
let config, session, stream, recorder, captureTimer, analysisTimer;
let recording = false, busy = false, analyzing = false, stopping = false, queue = [];
let recorderPending = false, openingMic = false;
let currentSuggestion = null;
let commandRequest = null;
function error(message) { $('error').textContent = message; $('error').hidden = !message; }
function updateTranscriptionControls() {
  const classOpen = Boolean(session?.active) && !stopping;
  $('start-transcription').disabled = !classOpen || recording || recorderPending || openingMic;
  $('stop-transcription').disabled = !recording;
}
function status(text) { $('status').textContent = `● ${text}`; $('status').classList.toggle('listening', text === 'Listening'); }
async function api(path, options = {}) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) { const error = new Error(typeof data.detail === 'string' ? data.detail : 'Revisá los datos enviados.'); error.status = response.status; throw error; }
  return data;
}
const endpoint = suffix => `/api/sessions/${session.session_id}${suffix}`;
function element(tag, text, className) { const e = document.createElement(tag); e.textContent = text; if (className) e.className = className; return e; }
function render(s) {
  // An analysis response may predate a transcription received in the meantime.
  if (session?.session_id === s.session_id && session.chunks.length > s.chunks.length) {
    s = {...s, chunks:session.chunks, transcript:session.transcript};
  }
  session = s;
  $('agente-feedback').textContent = s.command_defer_until_chunks ? 'Orden de diagrama reconocida. Esperando el siguiente fragmento para completar el tema…' : s.command_buffer?.match(/\bagente\b/i) ? 'Escuché Agente. Completá la instrucción; estoy uniendo los fragmentos.' : s.bot_armed ? 'La siguiente transcripción será una instrucción. Hablá normalmente, sin decir «Agente».' : recording ? 'Escucha continua activa. Pulsá «Instruccionar Agente» y pronunciá la orden.' : 'Transcripción apagada. Podés iniciarla o escribir la instrucción.';
  renderCommands(s.voice_commands || []);
  void refreshRoom();
  const log = $('transcript'), atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 50;
  if (s.chunks.length) {
    log.replaceChildren(...s.chunks.map(c => element('p', c.transcript || '[Sin texto reconocido en este fragmento]', c.transcript ? '' : 'muted')));
    if (atBottom) log.scrollTop = log.scrollHeight;
  }
  $('chunk-count').textContent = `${s.chunks.length} fragmentos`;
  $('topic').textContent = s.analysis?.topic || 'Esperando la explicación';
  $('concepts').replaceChildren(...s.concepts.map(c => element('span', c, 'tag')));
  currentSuggestion = s.suggestion;
  $('suggestion-actions').hidden = !s.suggestion;
  if (s.suggestion) {
    $('suggestion').replaceChildren(element('h2', s.suggestion.topic), element('p', s.suggestion.reason, 'muted'));
    $('generate-other').hidden = s.suggestion.activity_type === 'quiz';
    $('generate-other').textContent = s.suggestion.activity_type === 'coding_exercise' ? 'Generar ejercicio' : 'Generar pregunta';
  } else $('suggestion').replaceChildren(element('h2', 'Escuchando las ideas'), element('p', 'La próxima sugerencia aparecerá cuando haya una oportunidad pedagógica.', 'muted'));
}
function pending() { $('pending-bar').hidden = queue.length === 0; $('pending').textContent = `${queue.length} fragmento(s) pendiente(s)`; $('retry').disabled = busy; }
async function drain() {
  if (busy) return;
  busy = true; pending();
  try {
    while (queue.length) {
      const chunk = queue[0], body = new FormData();
      body.append('audio', chunk.blob, 'chunk.' + (chunk.blob.type.includes('mp4') ? 'mp4' : 'webm'));
      body.append('chunk_id', chunk.id); body.append('timestamp', chunk.timestamp);
      const transcribed = await api(endpoint('/audio'), {method:'POST', body});
      if (!session.chunks.some(c => c.chunk_id === transcribed.chunk_id)) {
        render({...session, chunks:[...session.chunks, transcribed],
          transcript:[session.transcript, transcribed.transcript].filter(Boolean).join('\n')});
      }
      queue.shift(); pending();
      await processCommands();
    }
    error('');
  } catch (e) { error(e.message + ' El audio pendiente se conserva en esta pestaña.'); }
  finally { busy = false; pending(); }
  if (stopping && !recorderPending && !queue.length) await finishStop();
}
function recordChunk() {
  if (!recording) return;
  const mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm'].find(t => MediaRecorder.isTypeSupported(t));
  if (!mime) throw new Error('Este navegador no admite un formato de grabación compatible. Usá Chrome o Safari actualizado.');
  const parts = [], timestamp = new Date().toISOString();
  recorder = new MediaRecorder(stream, {mimeType:mime});
  recorder.ondataavailable = e => { if (e.data.size) parts.push(e.data); };
  recorder.onstop = () => {
    recorderPending = false;
    if (parts.length) queue.push({blob:new Blob(parts, {type:mime}), timestamp, id:crypto.randomUUID()});
    // Each recording is finalized: subsequent WebM chunks need their own headers.
    if (recording) { try { recordChunk(); } catch(e) { error(e.message); stopTranscription(); } }
    else stream?.getTracks().forEach(t => t.stop());
    updateTranscriptionControls(); pending(); void drain();
  };
  recorder.onerror = () => { error('La grabación falló. Volvé a iniciar la transcripción.'); stopTranscription(); };
  recorder.start();
  recorderPending = true;
  captureTimer = setTimeout(() => { if (recorder.state === 'recording') recorder.stop(); }, config.audio_chunk_seconds * 1000);
}
async function analyze() {
  if (analyzing || !session) return;
  analyzing = true;
  try { render(await api(endpoint('/analyze'), {method:'POST'})); }
  catch(e) { error(e.message); }
  finally { analyzing = false; }
}
$('setup').addEventListener('submit', async e => {
  e.preventDefault(); $('start').disabled = true; error('');
  try {
    config = await api('/api/config');
    if (!config.configured) throw new Error('Configurá OPENAI_API_KEY en .env y reiniciá el servidor.');
    session = await api('/api/sessions', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({subject:$('subject').value, planned_topic:$('planned-topic').value})});
    queue = []; stopping = false;
    $('transcript').replaceChildren(element('p', 'Clase iniciada. Pulsá «Iniciar transcripción» si querés usar el micrófono.', 'empty'));
    $('chunk-count').textContent = '0 fragmentos';
    $('preview-section').hidden = true; render(session);
    analysisTimer = setInterval(analyze, config.analysis_interval_seconds * 1000);
    $('subject').disabled = $('planned-topic').disabled = true; $('stop').disabled = false;
    $('capture-info').textContent = `Audio cada ${config.audio_chunk_seconds} s · análisis cada ${config.analysis_interval_seconds} s`;
    status('Clase activa'); updateTranscriptionControls();
  } catch(e) {
    error(e.message);
    $('start').disabled = false; status('Ready');
  }
});
async function startTranscription() {
  if (!session?.active || stopping || recording || recorderPending || openingMic) return;
  openingMic = true; error(''); updateTranscriptionControls();
  try {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) throw new Error('El micrófono requiere un navegador compatible en localhost o HTTPS.');
    const opened = await navigator.mediaDevices.getUserMedia({audio:true});
    // The class may have been stopped while the permission prompt was open.
    if (!session.active || stopping) { opened.getTracks().forEach(t => t.stop()); return; }
    stream = opened; recording = true; recordChunk();
    opened.getAudioTracks().forEach(track => track.addEventListener('ended', () => { if (recording && stream === opened) { error('El micrófono se desconectó.'); stopTranscription(); } }));
    status('Listening');
    $('agente-feedback').textContent = 'Escucha continua activa. Pulsá «Instruccionar Agente» y pronunciá la orden.';
  } catch(e) {
    recording = false; stream?.getTracks().forEach(t => t.stop());
    error(e.name === 'NotAllowedError' ? 'Permití el acceso al micrófono para transcribir.' : e.message);
  } finally { openingMic = false; updateTranscriptionControls(); }
}
// Ends microphone capture only; the class stays open.
function stopTranscription() {
  if (!recording) return;
  recording = false; clearTimeout(captureTimer);
  if (!stopping) {
    status('Clase activa');
    $('agente-feedback').textContent = 'Transcripción apagada. Podés iniciarla o escribir la instrucción.';
  }
  // onstop queues the last fragment, releases the microphone and uploads it.
  if (recorder?.state === 'recording') recorder.stop();
  else if (!recorderPending) { stream?.getTracks().forEach(t => t.stop()); void drain(); }
  updateTranscriptionControls();
}
function stopClass() {
  stopping = true; clearInterval(analysisTimer);
  $('stop').disabled = true; status('Enviando audio final');
  if (recording) stopTranscription();
  else if (!recorderPending) void drain();
  updateTranscriptionControls();
}
async function finishStop() {
  try { render(await api(endpoint('/stop'), {method:'POST'})); stopping = false; await processCommands(); await analyze(); status('Stopped'); updateTranscriptionControls(); $('start').disabled = false; $('subject').disabled = $('planned-topic').disabled = false; }
  catch(e) { error(e.message); $('pending-bar').hidden = false; $('pending').textContent = 'No se pudo cerrar la sesión.'; }
}
$('stop').onclick = stopClass;
$('start-transcription').onclick = startTranscription;
$('stop-transcription').onclick = stopTranscription;
$('retry').onclick = () => void drain();
$('dismiss').onclick = async () => { try { render(await api(endpoint('/dismiss-suggestion'), {method:'POST'})); } catch(e) { error(e.message); } };
async function generate(type) {
  $('generate').disabled = $('generate-other').disabled = $('dismiss').disabled = true;
  const original = $('generate').textContent; $('generate').textContent = 'Generando…';
  try {
    const a = await api(endpoint('/activities'), {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({type})});
    const preview = $('preview'); preview.replaceChildren(element('h2', a.title));
    if (a.type === 'quiz') a.questions.forEach((q, i) => {
      const block = element('div', '', 'question'); block.append(element('h3', `${i+1}. ${q.question}`));
      const options = document.createElement('ol'); options.type = 'A'; q.options.forEach(o => options.append(element('li', o))); block.append(options);
      const answer = document.createElement('details'); answer.append(element('summary', 'Ver respuesta y explicación'), element('p', `${String.fromCharCode(65 + q.correct_answer)}. ${q.explanation}`)); block.append(answer); preview.append(block);
    });
    else { preview.append(element('p', a.prompt, 'question')); const answer = document.createElement('details'); answer.append(element('summary', 'Ver respuesta esperada'), element('p', a.expected_answer)); preview.append(answer); }
    $('preview-section').hidden = false; render(await api(endpoint(''))); error('');
  } catch(e) { error(e.message); }
  finally { $('generate').textContent = original; $('generate').disabled = $('generate-other').disabled = $('dismiss').disabled = false; }
}
function renderCommands(commands) {
  const target = $('command-results');
  target.replaceChildren();
  for (const command of commands.filter(c => c.status !== 'completed')) {
    const block = element('div', '', 'question');
    block.append(element('h3', `${command.type === 'quiz' ? 'Quiz' : command.type === 'finish_event' ? 'Evento finalizado' : command.type === 'code_example' ? 'Ejemplo de código' : 'Información'}: ${command.topic}`));
    if (command.status === 'failed') {
      block.append(element('p', command.error));
      const retry = element('button', 'Reintentar comando', 'secondary');
      retry.onclick = async () => {
        retry.disabled = true;
        try { render(await api(endpoint(`/commands/${command.command_id}/retry`), {method:'POST'})); }
        catch(e) { error(e.message); retry.disabled = false; }
      };
      block.append(retry);
    } else block.append(element('p', command.status === 'completed' ? 'Disponible en el carrusel de eventos de la clase.' : 'Procesando comando…'));
    target.append(block);
  }
}
async function processCommands() {
  if (commandRequest) return commandRequest;
  $('command-status').textContent = 'Revisando comandos de voz…';
  commandRequest = (async () => {
    try {
      const updated = await api(endpoint('/commands'), {method:'POST'});
      render(updated);
      $('command-status').textContent = 'Las instrucciones escritas muestran su resultado junto al botón Enviar instrucción.';
    } catch(e) { $('command-status').textContent = e.message; }
    finally { commandRequest = null; }
  })();
  return commandRequest;
}
$('generate').onclick = () => generate('quiz');
$('generate-other').onclick = () => generate(currentSuggestion.activity_type);
window.addEventListener('beforeunload', e => { if(session?.active || queue.length || stopping) { e.preventDefault(); e.returnValue = ''; } });

let roomSignature = '';
async function refreshRoom() {
  if (!session) return;
  try {
    const room = await api(endpoint('/room'));
    if (!room.code) return;
    $('teacher-room').hidden = false;
    $('room-link').href = room.join_url; $('room-link').textContent = room.join_url;
    $('room-qr').src = endpoint('/room/qr');
    $('room-participants').textContent = `${room.participants} alumnos en la sala · ${room.events.at(-1)?.responses || 0} respuestas en el último evento`;
    $('finish-event').disabled = !room.events.length || room.events.at(-1).closed;
    renderClassReport(room.class_report, room.ambiguous_class);
    const signature = JSON.stringify(room.events);
    if (signature === roomSignature) return;
    eventCarousel.update(room.events);
    roomSignature = signature;
  } catch(e) { $('room-participants').textContent = e.message; }
}
$('finish-event').onclick = async () => {
  $('finish-event').disabled = true;
  try { await api(endpoint('/room/finish'), {method:'POST'}); await refreshRoom(); }
  catch(e) { error(e.message); $('finish-event').disabled = false; }
};
setInterval(refreshRoom, 2500);

function renderEventCard(event) {
  const card = element('article', '', 'event-card');
  card.append(element('span', event.closed ? 'FINALIZADO' : 'EN CURSO', 'eyebrow'), element('h2', event.title));
  const publish = element('button', event.ambiguous_document ? 'Publicado en Ambiguous' : 'Publicar en Ambiguous');
  const publication = element('p', event.ambiguous_error || (event.ambiguous_status === 'publishing' ? 'Publicando en Ambiguous…' : 'Se publicará automáticamente al finalizar la clase.'), 'muted');
  const publishPath = session ? endpoint(`/events/${event.id}/ambiguous`) : null;
  publish.disabled = !publishPath;
  function showDocument(doc) {
    publish.disabled = true; publish.textContent = 'Publicado en Ambiguous';
    const link = element('a', 'Abrir documento en Ambiguous');
    link.href = doc.url; link.target = '_blank'; link.rel = 'noopener noreferrer';
    publication.replaceChildren(link);
  }
  if (event.ambiguous_document) showDocument(event.ambiguous_document);
  publish.onclick = async () => {
    publish.disabled = true; publication.textContent = 'Publicando documento…';
    try { showDocument(await api(publishPath, {method:'POST'})); }
    catch (e) { publication.textContent = e.status === 404 ? 'La integración necesita reiniciar el servidor para activarse.' : e.message; publish.disabled = false; }
  };
  card.append(publish, publication);
  const a = event.activity;
  if (a?.example && typeof a.example === 'object' && typeof a.example.code === 'string') {
    card.append(element('h3', 'Ejemplo de implementación'));
    window.CodeDisplay.append(card, a.example);
    card.append(element('p', a.example.explanation), element('h4', 'Salida esperada'), element('pre', a.example.expected_output));
  }
  if (a?.type === 'code_example') {
    window.CodeDisplay.append(card, a);
    card.append(element('p', a.explanation), element('h4', 'Salida esperada'), element('pre', a.expected_output));
  } else if (a?.type === 'information') {
    card.append(element('p', a.content), element('h3', 'Conceptos clave'));
    const concepts=document.createElement('ul');a.concepts.forEach(c=>concepts.append(element('li',c)));
    card.append(concepts, element('h3','Ejemplo'),element('p',a.example));
    if(a.example_code){window.CodeDisplay.append(card,a.example_code);card.append(element('p',a.example_code.explanation));}
  } else if (['quiz','true_false'].includes(a?.type)) {
    a.questions.forEach((q,index) => {
      card.append(element('h3', `${index+1}. ${q.question}`));
      const options = document.createElement('ol'); options.type = 'A';
      q.options.forEach(option => options.append(element('li', option)));
      const answer = document.createElement('details');
      answer.append(element('summary', 'Ver respuesta y explicación'), element('p', `${String.fromCharCode(65+q.correct_answer)}. ${q.explanation}`));
      card.append(options, answer);
    });
  } else if (a) card.append(element('p', a.prompt), element('p', a.expected_answer));
  if (event.insight) {
    const i = event.insight;
    card.append(element('h3', 'Resultados'), element('p', `${i.responses} de ${i.participants} participantes respondieron (${i.participation_percent}%).`));
    if (i.average_percent !== null) card.append(element('h3', `Aciertos promedio: ${i.average_percent}%`));
    i.questions.forEach(q => {
      card.append(element('h4', `${q.question} · ${q.correct_percent}% de aciertos`));
      const list = document.createElement('ul');
      q.options.forEach((option,index) => list.append(element('li', `${option}: ${q.counts[index]} respuestas${index===q.correct_answer?' · correcta':''}`)));
      card.append(list);
    });
    (i.written_answers || []).forEach(answer => card.append(element('p', `${answer.name}: ${answer.text}`)));
    card.append(element('p', i.recommendation));
  } else card.append(element('p', `${event.responses} respuestas recibidas. Los resultados aparecen al finalizar este evento.`, 'muted'));
  return card;
}
const eventCarousel = new window.EventCarousel($('room-insights'), renderEventCard);

function renderClassReport(report, publication) {
  const target=$('class-report');target.replaceChildren();
  if(!report)return;
  target.append(element('h2','Resumen final de la clase'),element('p',`${report.responding_students} de ${report.participants} alumnos participaron (${report.participation_percent}%).`));
  if(report.accuracy_percent!==null)target.append(element('h3',`Aciertos del grupo: ${report.accuracy_percent}%`));
  if (publication) {
    if (publication.ambiguous_document) {
      const link=element('a','Abrir clase completa en Ambiguous');
      link.href=publication.ambiguous_document.url;link.target='_blank';link.rel='noopener noreferrer';target.append(link);
    } else {
      target.append(element('p',publication.ambiguous_error || 'Guardando clase completa en Ambiguous…'));
      if(publication.ambiguous_status==='failed') {
        const retry=element('button','Reintentar guardar clase completa');
        const path=endpoint('/ambiguous');
        retry.onclick=async()=>{retry.disabled=true;try{await api(path,{method:'POST'});await refreshRoom();}catch(e){error(e.message);retry.disabled=false;}};
        target.append(retry);
      }
    }
  }
  const table=document.createElement('table');table.className='participation-table';
  const head=document.createElement('tr');['Alumno','Actividades respondidas','Participación','Aciertos'].forEach(t=>head.append(element('th',t)));table.append(head);
  report.students.forEach(s=>{const row=document.createElement('tr');[s.name,`${s.submitted_activities} / ${s.available_activities}`,s.participation_percent===null?'Sin actividades':`${s.participation_percent}%`,s.accuracy_percent===null?'Sin respuestas evaluables':`${s.accuracy_percent}%`].forEach(t=>row.append(element('td',t)));table.append(row);});
  target.append(table,element('p',report.note,'muted'));
}

$('open-agente').onclick = async () => {
  if (!session?.active || !recording) { $('agente-feedback').textContent = 'Primero iniciá la clase y la transcripción.'; return; }
  $('open-agente').disabled = true;
  $('agente-feedback').textContent = 'Preparando la siguiente transcripción como instrucción…';
  try {
    render(await api(endpoint('/commands/arm'), {method:'POST'}));
  } catch(e) { $('agente-feedback').textContent = e.message; }
  finally { $('open-agente').disabled = false; }
};

let textAttempt = null;
let correctionPending = false;
$('text-agente-form').addEventListener('submit', async e => {
  e.preventDefault();
  if (!session?.active) { $('text-agente-feedback').textContent = 'Primero iniciá una clase.'; return; }
  const text = $('text-agente').value.trim();
  if (!text) return;
  if (!textAttempt || textAttempt.text !== text || textAttempt.sessionId !== session.session_id) textAttempt = {text, request_id:crypto.randomUUID(), sessionId:session.session_id};
  const attempt = textAttempt;
  $('command-correction').hidden = true; correctionPending = false;
  $('send-text-agente').disabled = true; $('confirm-correction').disabled = true;
  $('text-agente-feedback').textContent = 'Ejecutando instrucción…';
  try {
    const updated = await api(endpoint('/commands/text'), {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({text:attempt.text, request_id:attempt.request_id})});
    const command = updated.voice_commands.find(c => c.command_id === attempt.request_id);
    render(updated);
    $('text-agente-feedback').textContent = command?.status === 'failed' ? command.error+' Podés usar Reintentar comando.' : 'Instrucción ejecutada. El resultado está en los eventos de la clase.';
    if ($('text-agente').value.trim() === attempt.text) $('text-agente').value = '';
    textAttempt = null;
  } catch(e) {
    $('text-agente-feedback').textContent = e.message;
    if (e.status === 422 && $('text-agente').value.trim() === attempt.text) {
      const suggestion = window.CommandCorrections.suggest(attempt.text);
      $('corrected-command').value = suggestion || attempt.text;
      $('command-correction').hidden = false; correctionPending = true;
      $('text-agente-feedback').textContent = suggestion ? 'No reconocí la redacción original. Confirmá la propuesta con OK para ejecutarla.' : 'No reconocí esa instrucción. Editala abajo y confirmá con OK.';
    }
  }
  finally { $('send-text-agente').disabled = false; $('confirm-correction').disabled = false; }
});

$('confirm-correction').onclick = () => {
  if (!correctionPending) return;
  const corrected = $('corrected-command').value.trim();
  if (!corrected) { $('text-agente-feedback').textContent = 'Escribí una instrucción antes de confirmar.'; return; }
  if (corrected === textAttempt?.text) { $('text-agente-feedback').textContent = 'La instrucción sigue igual que la que fue rechazada. Editala antes de confirmar con OK.'; return; }
  $('text-agente').value = corrected; textAttempt = null;
  $('text-agente-form').requestSubmit();
};
$('cancel-correction').onclick = () => { correctionPending = false; $('command-correction').hidden = true; };
$('text-agente').addEventListener('input', () => { correctionPending = false; $('command-correction').hidden = true; });
