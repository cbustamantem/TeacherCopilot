const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
function setup(){
  const make=tag=>({tag,children:[],attributes:{},textContent:'',append(...children){this.children.push(...children);},setAttribute(k,v){this.attributes[k]=v;}});
  const context=vm.createContext({window:{},document:{createElement:make,createElementNS:(_,tag)=>make(tag)}});
  vm.runInContext(fs.readFileSync('app/static/code-display.js','utf8'),context);
  return {display:context.window.CodeDisplay,make};
}
test('Java highlighting preserves source and treats HTML as text',()=>{
  const {display}=setup();
  const source='public class Main { String value = "<script>alert(1)</script>"; // comentario\n int n = 42; }';
  const code=display.highlighted(source).children[0];
  assert.equal(code.children.map(s=>s.textContent).join(''),source);
  assert.ok(code.children.some(s=>s.className==='syntax-keyword'));
  assert.ok(code.children.some(s=>s.className==='syntax-string'));
  assert.ok(code.children.some(s=>s.className==='syntax-comment'));
});
test('SVG shows multiple classes with inheritance and implementation',()=>{
  const {display}=setup();
  const source='interface Animal {} class Dog extends Base implements Animal {} class Base {} // class Fake {}';
  const nodes=display.classes(source);
  assert.equal(nodes.length,3);
  assert.equal(nodes[1].parents[0].name,'Base');
  assert.equal(nodes[1].parents[1].kind,'implements');
  const graphic=display.diagram(source);
  assert.equal(graphic.children[0].tag,'svg');
  assert.equal(graphic.children[0].children.filter(n=>n.tag==='rect').length,3);
  assert.ok(graphic.children[0].children.some(n=>n.attributes['stroke-dasharray']));
  assert.ok(display.diagram('class Main {}'));
  assert.equal(display.diagram('// sin clases'),null);
});
