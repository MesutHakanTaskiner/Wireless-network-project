// DOM/canvas unit tests without controlling or installing a browser.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const fixture=JSON.parse(fs.readFileSync('tests/fixtures/state.json','utf8'));
const source=fs.readFileSync('web/app.js','utf8');

test('static JavaScript control IDs exist in the HTML document',()=>{
  const html=fs.readFileSync('web/index.html','utf8');
  for(const match of source.matchAll(/\$\('([^']+)'\)/g))assert.ok(html.includes(`id="${match[1]}"`),match[1]);
});

async function setup(){
  const elements=new Map(),requests=[],timers=[];
  function element(id){
    if(elements.has(id))return elements.get(id);
    const classes=new Set(id==='live'?['active']:[]),calls=[];
    const ctx=new Proxy({calls},{get:(target,name)=>name in target?target[name]:(...args)=>calls.push([name,...args]),set:(target,name,value)=>(target[name]=value,true)});
    const e={id,value:'',textContent:'',innerHTML:'',hidden:false,checked:false,disabled:false,style:{},dataset:{},width:0,height:0,
      classList:{toggle:(c,on)=>on?classes.add(c):classes.delete(c),contains:c=>classes.has(c)},
      addEventListener:(name,handler)=>{e['on'+name]=handler;},insertAdjacentHTML:()=>{},
      getContext:()=>ctx,getBoundingClientRect:()=>({width:900,height:510,left:0,top:0})};
    elements.set(id,e);return e;
  }
  const tabs=['live','experiments','guide'].map(id=>Object.assign(element('tab-'+id),{dataset:{tab:id}}));
  const views=['world','0','1','2'].map(id=>Object.assign(element('view-'+id),{dataset:{view:id}}));
  const cards=[0,1,2].map(id=>Object.assign(element('card-'+id),{dataset:{robot:String(id)}}));
  const context=vm.createContext({document:{getElementById:element,querySelectorAll:selector=>({
    '[data-tab]':tabs,'[data-view]':views,'.agent-card':cards,'.tab-content':['live','experiments','guide'].map(element)
  })[selector]||[]},window:{devicePixelRatio:1},performance:{now:()=>1000},
  requestAnimationFrame:()=>{},setTimeout:fn=>timers.push(fn),fetch:async(path,options)=>{
    requests.push({path,options});let response=structuredClone(fixture);
    if(options){const cmd=JSON.parse(options.body);if(cmd.action==='reset')response.config=cmd.config;}
    return {ok:true,json:async()=>response};
  }});
  vm.runInContext(source,context);
  await new Promise(setImmediate);
  return {context,element,requests,tabs,views,cards,timers};
}

test('initial state renders three robots and numeric telemetry',async()=>{
  const app=await setup();
  for(let i=0;i<3;i++)assert.match(app.element('r'+i+'pos').textContent,/\d+, \d+/);
  assert.match(app.element('connection').textContent,/UDP/);
  assert.ok(!app.element('bytes').innerHTML.includes('NaN'));
});
test('canvas draws exactly three agent circles without exceptions',async()=>{
  const app=await setup();vm.runInContext('draw(1200)',app.context);
  assert.equal(app.element('arena').getContext().calls.filter(c=>c[0]==='arc').length,3);
});
test('agent view selection updates knowledge view and focused card',async()=>{
  const app=await setup();app.cards[1].onclick();
  assert.ok(app.cards[1].classList.contains('focused'));
  assert.ok(app.views[2].classList.contains('selected'));
});
test('play and single-step buttons send the intended command',async()=>{
  const app=await setup();await app.element('play').onclick();await app.element('step').onclick();
  const actions=app.requests.filter(r=>r.options).map(r=>JSON.parse(r.options.body).action);
  assert.deepEqual(actions,['play','step']);
});
test('task type and impairment flag survive configuration reset',async()=>{
  const app=await setup();app.element('tasks').value='random';app.element('impairments').value='false';
  await app.element('reset').onclick();
  const body=JSON.parse(app.requests.at(-1).options.body);
  assert.equal(body.config.tasks,'random');assert.equal(body.config.impairments,false);
});
test('remote mode is visibly distinguished from local UDP',async()=>{
  const app=await setup();const remote=structuredClone(fixture);remote.remote={host:'192.0.2.10',port:9900,rpc_ms:5};
  app.context.remoteFixture=remote;vm.runInContext('update(remoteFixture)',app.context);
  assert.match(app.element('connection').textContent,/uzak UDP/);
  assert.match(app.element('scopeNote').textContent,/192\.0\.2\.10/);
});
test('untrusted event text is escaped before rendering',async()=>{
  const app=await setup();const bad=structuredClone(fixture);bad.events=[{tick:1,kind:'send',text:'<img src=x onerror=alert(1)>'}];
  app.context.bad=bad;vm.runInContext('update(bad)',app.context);
  assert.ok(!app.element('events').innerHTML.includes('<img'));
  assert.match(app.element('events').innerHTML,/&lt;img/);
});
test('a completed episode disables the play button',async()=>{
  const app=await setup();const done=structuredClone(fixture);done.done=true;done.robots.forEach(r=>r.completed=40);
  app.context.done=done;vm.runInContext('update(done)',app.context);
  assert.equal(app.element('play').disabled,true);assert.match(app.element('runStatus').textContent,/tamam/);
});
