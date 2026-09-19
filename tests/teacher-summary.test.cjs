const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
function setup(){
  const elements=new Map(),codeCalls=[];
  const make=()=>({textContent:'',className:'',children:[],classList:{toggle(){}},append(...c){this.children.push(...c);},replaceChildren(...c){this.children=c;},setAttribute(){},addEventListener(){}});
  const get=id=>{if(!elements.has(id))elements.set(id,make());return elements.get(id);};
  const ctx=vm.createContext({window:{addEventListener(){},CodeDisplay:{append(target,example){assert.equal(typeof example.code,'string');codeCalls.push(example);}}},document:{getElementById:get,createElement:make},setInterval(){}});
  for(const file of ['event-carousel.js','app.js'])vm.runInContext(fs.readFileSync('app/static/'+file,'utf8'),ctx);
  return {ctx,codeCalls};
}
function texts(node){return [node.textContent,...node.children.flatMap(texts)].join(' ');}
test('teacher summary renders a prose example without treating it as source code',()=>{
  const {ctx,codeCalls}=setup();
  const event={title:'Resumen de Herencia',closed:false,responses:0,activity:{type:'information',content:'Explicación de herencia y polimorfismo.',concepts:['Herencia: reutilización.'],example:'Animal es la clase base de Perro.',example_code:null}};
  ctx.event=event;
  const card=vm.runInContext('renderEventCard(event)',ctx);
  assert.match(texts(card),/Explicación de herencia/);
  assert.match(texts(card),/Animal es la clase base/);
  assert.equal(codeCalls.length,0);
  event.activity.example_code={code:'class Animal {}',language:'Java',explanation:'Ejemplo'};
  vm.runInContext('renderEventCard(event)',ctx);
  assert.equal(codeCalls.length,1);
});
