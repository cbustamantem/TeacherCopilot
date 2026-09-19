const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const ctx=vm.createContext({window:{}});
vm.runInContext(fs.readFileSync('app/static/command-corrections.js','utf8'),ctx);
test('suggests supported diagram syntax while preserving the exact topic',()=>{
  assert.equal(ctx.window.CommandCorrections.suggest('Genera un ejemplo diagrama de Herencia y Polimorfismo'),'Genera un diagrama de clases de Herencia y Polimorfismo');
  assert.equal(ctx.window.CommandCorrections.suggest('Genera un ejemplo de un diagrama de Herencia y Polimorfismo?'),'Genera un diagrama de clases de Herencia y Polimorfismo');
  assert.equal(ctx.window.CommandCorrections.suggest('No sé qué pedir'),null);
});

test('a rejected command waits for OK before sending the corrected instruction',async()=>{
  const elements=new Map();
  const make=()=>({textContent:'',value:'',hidden:true,disabled:false,children:[],classList:{toggle(){}},append(...c){this.children.push(...c);},replaceChildren(...c){this.children=c;},addEventListener(name,fn){this[name]=fn;},setAttribute(){}});
  const get=id=>{if(!elements.has(id))elements.set(id,make());return elements.get(id);};
  const sent=[];
  const session={session_id:'s',active:true,chunks:[],transcript:'',concepts:[],voice_commands:[]};
  const context=vm.createContext({window:{addEventListener(){}},document:{getElementById:get,createElement:make},setInterval(){},crypto:{randomUUID:()=>String(sent.length)},fetch:async(path,options={})=>{
    if(path.endsWith('/commands/text')){
      const body=JSON.parse(options.body);sent.push(body);
      if(sent.length===1)return {ok:false,status:422,json:async()=>({detail:'No reconocí la instrucción.'})};
      return {ok:true,json:async()=>({...session,voice_commands:[{command_id:body.request_id,status:'completed'}]})};
    }
    return {ok:true,json:async()=>({})};
  }});
  for(const file of ['event-carousel.js','command-corrections.js','app.js'])vm.runInContext(fs.readFileSync('app/static/'+file,'utf8'),context);
  vm.runInContext('session = '+JSON.stringify(session),context);
  get('text-agente').value='Genera un evento Falso y Verdadero utilizando un ejemplo de Herencia';
  await get('text-agente-form').submit({preventDefault(){}});
  assert.equal(sent.length,1);
  assert.equal(get('command-correction').hidden,false);
  let confirmed;
  get('text-agente-form').requestSubmit=()=>{confirmed=get('text-agente-form').submit({preventDefault(){}});};
  get('confirm-correction').onclick();await confirmed;
  assert.equal(sent.length,2);
  assert.equal(sent[1].text,'Genera un quiz de verdadero o falso sobre un ejemplo de Herencia');
});

test('corrects the exact false/true event without losing the requested example',()=>{
  assert.equal(ctx.window.CommandCorrections.suggest('Genera un evento Falso y Verdadero utilizando un ejemplo de Herencia'),'Genera un quiz de verdadero o falso sobre un ejemplo de Herencia');
});
