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

test('emulation controls are disabled when the channel is off',async()=>{
  const app=await setup();app.element('impairments').value='false';
  vm.runInContext('channelControls()',app.context);
  assert.equal(app.element('loss').disabled,true);assert.equal(app.element('delay').disabled,true);
  app.element('impairments').value='true';vm.runInContext('channelControls()',app.context);
  assert.equal(app.element('loss').disabled,false);assert.equal(app.element('delay').disabled,false);
});

test('English copy covers static Turkish content and preserves protocol labels',()=>{
  const context=vm.createContext({});vm.runInContext(fs.readFileSync('web/i18n.js','utf8'),context);
  const html=fs.readFileSync('web/index.html','utf8');
  for(const [,value] of html.matchAll(/>([^<>]+)</g)){
    const text=value.trim();if(!text||['Türkçe','GTÜ'].includes(text))continue;
    context.text=text;const en=vm.runInContext('translateText(text,"en")',context);
    assert.doesNotMatch(en,/[çğıöşüÇĞİÖŞÜ]/,text);
  }
  context.text='R1 → R3 · Engel (4,5) · ACK bekliyor';
  assert.equal(vm.runInContext('translateText(text,"en")',context),'R1 → R3 · Obstacle (4,5) · Awaiting ACK');
});

test('language switches restore original text and accessibility attributes',()=>{
  const text={nodeValue:'Başlat',parentElement:{tagName:'BUTTON'}};
  const attributes={'aria-label':'Oynatma hızı'};
  const element={hasAttribute:k=>k in attributes,getAttribute:k=>attributes[k],setAttribute:(k,v)=>attributes[k]=v};
  const root={querySelectorAll:()=>[element]};
  const context=vm.createContext({NodeFilter:{SHOW_TEXT:4},document:{body:root,documentElement:{},
    createTreeWalker:()=>{let i=0;return{nextNode:()=>i++===0?text:null};}}});
  vm.runInContext(fs.readFileSync('web/i18n.js','utf8'),context);
  vm.runInContext('chooseLanguage("en")',context);
  assert.equal(text.nodeValue,'Start');assert.equal(attributes['aria-label'],'Playback speed');
  vm.runInContext('applyLanguage();chooseLanguage("tr")',context);
  assert.equal(text.nodeValue,'Başlat');assert.equal(attributes['aria-label'],'Oynatma hızı');
  text.nodeValue='Duraklat';vm.runInContext('chooseLanguage("en")',context);assert.equal(text.nodeValue,'Pause');
});
test('loss details identify discoverer recipient cell and DATA versus ACK',async()=>{
  const app=await setup();
  app.context.lossEvent={kind:'loss',packet_kind:'data',robot:2,updates:[{id:17,source:0,cell:[4,7]}]};
  vm.runInContext('uiLanguage="en"',app.context);
  const data=vm.runInContext('eventDescription(lossEvent)',app.context);
  assert.match(data,/R1.*R3/);assert.match(data,/obstacle \(4, 7\)/);
  assert.match(data,/#17/);assert.match(data,/DATA lost/);assert.match(data,/did not receive/);
  app.context.lossEvent.packet_kind='ack';
  const ack=vm.runInContext('eventDescription(lossEvent)',app.context);
  assert.match(ack,/ACK lost/);assert.match(ack,/R3 received the update/);
  vm.runInContext('uiLanguage="tr"',app.context);
  assert.match(vm.runInContext('eventDescription(lossEvent)',app.context),/ACK/);
});
test('lost updates retain model output and a reason after removal from queue',async()=>{
  const app=await setup();
  app.context.stateWithLoss=structuredClone(fixture);
  app.context.stateWithLoss.loss_updates=[{id:23,source:0,recipient:2,cell:[4,7],last_loss_kind:'data',last_loss_tick:3,single_utility:0,single_score:0,evaluated_tick:8,decision_reason:'low_utility',expired:false,acked:false}];
  app.context.stateWithLoss.events=[{tick:3,kind:'loss',packet_kind:'data',robot:2,updates:[{id:23,source:0,cell:[4,7]}]}];
  vm.runInContext('uiLanguage="en";update(stateWithLoss)',app.context);
  assert.match(app.element('events').innerHTML,/0\.00000000/);
  assert.match(app.element('events').innerHTML,/Priority below/);
  assert.match(app.element('events').innerHTML,/#23/);
  assert.match(app.element('events').innerHTML,/DATA lost/);
  app.context.stateWithLoss.loss_updates[0].decision_reason='known';
  app.context.stateWithLoss.loss_updates[0].expired=true;
  vm.runInContext('update(stateWithLoss)',app.context);
  assert.match(app.element('events').innerHTML,/already knows/);
  vm.runInContext('uiLanguage="tr";update(stateWithLoss)',app.context);
  assert.match(app.element('events').innerHTML,/Güncel karar/);
});
test('clicking a loss opens its retry history and preserves it during live updates',async()=>{
  const app=await setup();
  const lost=structuredClone(fixture);
  lost.tick=8;
  lost.events=[{tick:3,kind:'loss',packet_kind:'data',robot:2,updates:[{id:23,source:0,cell:[4,7]}]}];
  lost.loss_updates=[{id:23,source:0,recipient:2,cell:[4,7],acked:true,single_utility:2,single_score:.001,evaluated_tick:7,
    history:[{tick:3,kind:'loss',packet_kind:'data',attempt:1},{tick:7,kind:'send',packet_kind:'data',attempt:2},{tick:8,kind:'delivery',packet_kind:'data',attempt:2}]}];
  app.context.lost=lost;
  vm.runInContext('uiLanguage="en";update(lost)',app.context);
  assert.match(app.element('events').innerHTML,/details class="loss-event"/);
  assert.match(app.element('events').innerHTML,/attempt 2: DATA sent/);
  assert.match(app.element('events').innerHTML,/DATA delivered to robot/);
  app.element('events').ontoggle({target:{dataset:{lossKey:'3-data-23'},open:true}});
  lost.tick=9;lost.events=[];
  vm.runInContext('update(lost)',app.context);
  assert.match(app.element('events').innerHTML,/open>/);
  assert.match(app.element('events').innerHTML,/ACK received/);
  lost.tick=0;
  vm.runInContext('update(lost)',app.context);
  assert.doesNotMatch(app.element('events').innerHTML,/loss-event/);
});
