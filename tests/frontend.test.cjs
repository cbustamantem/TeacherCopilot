const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

test('capture, failed upload, idempotent retry, final chunk and quiz preview', async () => {
  const elements = new Map();
  const make = () => ({textContent:'',value:'Java',hidden:false,disabled:false,children:[],classList:{toggle(){}},addEventListener(name,fn){this[name]=fn;},replaceChildren(...c){this.children=c;},append(...c){this.children.push(...c);}});
  const get = id => {if(!elements.has(id))elements.set(id,make());return elements.get(id);};
  const s = {session_id:'s1',active:true,chunks:[],concepts:[],transcript:'',suggestion:null};
  let recorder, stopped = false, fail = true, calls = [], nextId = 0, micOpens = 0;
  class Recorder {
    static isTypeSupported(){return true;}
    constructor(){recorder=this; this.state='inactive';}
    start(){this.state='recording';}
    stop(){this.state='inactive';this.ondataavailable({data:new Blob(['audio'])});this.onstop();}
  }
  const ctx = vm.createContext({document:{getElementById:get,createElement:make},window:{MediaRecorder:Recorder,addEventListener(){}},navigator:{mediaDevices:{getUserMedia:async()=>(micOpens++,{getTracks:()=>[{stop(){stopped=true;}}],getAudioTracks:()=>[]})}},MediaRecorder:Recorder,Blob,FormData,crypto:{randomUUID:()=>String(++nextId)},setTimeout:()=>1,clearTimeout(){},setInterval:()=>1,clearInterval(){},console,
    fetch:async(path,opts={})=>{
      let data = s, ok = true;
      if(path==='/api/config')data={configured:true,audio_chunk_seconds:5,analysis_interval_seconds:60};
      else if(path.endsWith('/commands/arm')) { s.bot_armed=true; }
      else if(path.endsWith('/audio')){
        calls.push(opts.body.get('chunk_id'));
        if(fail){ok=false;data={detail:'Temporal failure'};}
        else {s.chunks.push({chunk_id:opts.body.get('chunk_id'),transcript:'Herencia'});s.transcript+='Herencia';data=s.chunks.at(-1);}
      } else if(path.endsWith('/stop'))s.active=false;
      else if(path.endsWith('/activities'))data={type:'quiz',title:'Quiz',questions:Array.from({length:3},()=>({question:'¿Qué es herencia?',options:['A','B','C','D'],correct_answer:0,explanation:'Explicación'}))};
      return {ok,json:async()=>structuredClone(data)};
    }
  });
  vm.runInContext(fs.readFileSync('app/static/event-carousel.js','utf8'),ctx);
  vm.runInContext(fs.readFileSync('app/static/app.js','utf8'),ctx);
  await get('setup').submit({preventDefault(){}});
  assert.equal(get('status').textContent,'● Clase activa');
  assert.equal(micOpens, 0);
  assert.equal(recorder, undefined);
  assert.equal(get('start-transcription').disabled, false);
  assert.equal(get('stop-transcription').disabled, true);
  await get('start-transcription').onclick();
  assert.equal(get('status').textContent,'● Listening');
  assert.equal(get('stop-transcription').disabled, false);
  const continuousRecorder = recorder;
  await get('open-agente').onclick();
  assert.equal(recorder, continuousRecorder);
  assert.equal(recorder.state, 'recording');
  assert.equal(stopped, false);
  assert.equal(get('status').textContent,'● Listening');
  assert.match(get('agente-feedback').textContent, /siguiente transcripción/);
  recorder.stop();
  await new Promise(setImmediate);
  assert.match(get('error').textContent,/Temporal failure/);
  fail=false; get('retry').onclick(); await new Promise(setImmediate);
  assert.deepEqual(calls,['1','1']);
  assert.equal(get('transcript').children[0].textContent,'Herencia');
  assert.match(get('capture-info').textContent,/Audio cada 5 s/);
  get('stop-transcription').onclick();await new Promise(setImmediate);await new Promise(setImmediate);
  assert.equal(stopped,true);
  assert.equal(s.active,true);
  assert.equal(s.chunks.length,2);
  assert.equal(get('status').textContent,'● Clase activa');
  assert.equal(get('start-transcription').disabled, false);
  stopped = false;
  await get('start-transcription').onclick();
  get('stop').onclick();await new Promise(setImmediate);await new Promise(setImmediate);
  assert.equal(stopped,true);
  assert.equal(s.chunks.length,3);
  assert.equal(s.active,false);
  assert.equal(get('start-transcription').disabled, true);
  assert.equal(get('status').textContent,'● Stopped');
  await get('generate').onclick();
  assert.equal(get('preview-section').hidden,false);
  assert.equal(get('preview').children.length,4);
});
