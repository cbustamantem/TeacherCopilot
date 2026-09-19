'use strict';
const code = location.pathname.split('/').pop(), $ = id => document.getElementById(id);
let token = localStorage.getItem('room:'+code), signature = '';
function el(tag,text){const e=document.createElement(tag);e.textContent=text;return e;}
async function api(path,options={}){
  const r=await fetch('/api/rooms/'+code+path,{...options,headers:{'Content-Type':'application/json','X-Participant-Token':token||'',...options.headers}});
  const data=await r.json();if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:'No se pudo procesar la respuesta.');return data;
}
$('join-form').onsubmit=async e=>{e.preventDefault();try{const r=await api('/join',{method:'POST',body:JSON.stringify({name:$('student-name').value})});token=r.participant_token;localStorage.setItem('room:'+code,token);signature='';await refresh();}catch(e){$('student-error').textContent=e.message;}};
function renderEvent(event){
  const a=event.activity, card=el('section','');card.className='card';card.style.marginTop='20px';card.append(el('h2',a.title));
  if(a.type==='code_example'){card.append(el('p',a.language));window.CodeDisplay.append(card,a);card.append(el('p',a.explanation),el('h4','Salida esperada'),el('pre',a.expected_output));return card;}
  if(a.type==='information'){card.append(el('p',a.content),el('h3','Conceptos clave'));const concepts=document.createElement('ul');a.concepts.forEach(c=>concepts.append(el('li',c)));card.append(concepts,el('h3','Ejemplo'),el('p',a.example));if(a.example_code){window.CodeDisplay.append(card,a.example_code);card.append(el('p',a.example_code.explanation));}return card;}
  if(a.example){card.append(el('h3','Ejemplo de implementación'));window.CodeDisplay.append(card,a.example);card.append(el('p',a.example.explanation),el('h4','Salida esperada'),el('pre',a.example.expected_output));}
  if(event.closed){card.append(el('p',event.answered?'Actividad finalizada. Tu respuesta quedó registrada.':'Actividad finalizada.'));return card;}
  if(event.answered){card.append(el('p','Respuesta enviada. Esperá la próxima actividad.'));return card;}
  const form=document.createElement('form');
  if(['quiz','true_false'].includes(a.type))a.questions.forEach((q,i)=>{
    const field=document.createElement('fieldset');field.style.marginBottom='20px';field.append(el('legend',`${i+1}. ${q.question}`));
    q.options.forEach((option,j)=>{const label=el('label','');label.style.display='flex';label.style.padding='10px';const input=document.createElement('input');input.type='radio';input.name='q'+i;input.value=j;input.required=true;input.style.width='auto';label.append(input,el('span',option));field.append(label);});form.append(field);
  });else{form.append(el('p',a.prompt));const text=document.createElement('textarea');text.name='text';text.required=true;text.maxLength=10000;text.rows=8;text.style.width='100%';form.append(text);}
  const button=el('button','Enviar respuesta');form.append(button);
  form.onsubmit=async e=>{e.preventDefault();button.disabled=true;try{const data=new FormData(form);await api('/events/'+event.id+'/answers',{method:'POST',body:JSON.stringify(['quiz','true_false'].includes(a.type)?{choices:a.questions.map((_,i)=>Number(data.get('q'+i)))}:{text:data.get('text')})});signature='';await refresh();}catch(e){$('student-error').textContent=e.message;button.disabled=false;}};
  card.append(form);return card;
}
async function refresh(){
  try{const room=await api('');$('room-title').textContent=room.subject+' · '+room.topic;$('join-form').hidden=!!token||!room.active;$('waiting').hidden=!token;$('waiting-title').textContent=room.active?'Estás en la sala de espera':'La clase finalizó';
    if(room.report) renderReport(room.report);
    const next=JSON.stringify(room.events);if(token&&next!==signature){signature=next;$('student-events').replaceChildren(...room.events.map(renderEvent));}$('student-error').textContent='';
  }catch(e){$('student-error').textContent=e.message;}
}
void refresh();setInterval(refresh,2500);

function renderReport(report) {
  const target=$('student-report');target.hidden=false;target.replaceChildren(el('h2','Tu resumen de la clase'),el('p',`${report.name}: ${report.correct_answers} correctas de ${report.answered_questions} preguntas respondidas. ${report.total_questions-report.answered_questions} sin responder.`));
  if(report.accuracy_percent!==null)target.append(el('h3',`${report.accuracy_percent}% de aciertos en tus respuestas`));
  target.append(el('p',report.message));
  report.activities.forEach(activity=>{
    target.append(el('h3',activity.title));
    activity.questions.forEach(q=>{
      const section=el('div','');section.className='question';
      section.append(el('h4',q.question),el('p',q.your_answer===null?'Sin responder':q.correct?'✓ Respuesta correcta':'✗ Respuesta incorrecta'),el('p',`Tu respuesta: ${q.your_answer??'—'}`),el('p',`Respuesta correcta: ${q.correct_answer}`),el('p',q.helper));target.append(section);
    });
  });
}
