'use strict';
const $ = id => document.getElementById(id);
const colors = ['#b7eb70','#52cdda','#b89aff'];
const names = {puzzlelink:'PuzzleLink-R',fifo:'FIFO',single:'Single utility',pair_fixed:'Pair + fixed'};
let state = null, view = 'world', previousPositions = [], receivedAt = 0, pending = false, results = null, drawing = null, wasExperimentRunning = false;
let openLossEvent = null;
$('events').addEventListener('toggle', event => {
  const key = event.target.dataset?.lossKey;
  if (!key) return;
  if (event.target.open) openLossEvent = state.events.find(item => lossKey(item) === key) || openLossEvent;
  else if (openLossEvent && lossKey(openLossEvent) === key) openLossEvent = null;
}, true);
const n = (v,d=0) => Number(v||0).toLocaleString(typeof uiLanguage!=='undefined'&&uiLanguage==='en'?'en-US':'tr-TR',{maximumFractionDigits:d,minimumFractionDigits:d});
function localize(){if(typeof applyLanguage==='function')applyLanguage();}
function channelControls(){
  const off=$('impairments').value==='false';
  $('loss').disabled=off;$('delay').disabled=off;
}
const esc = s => String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function toast(message){$('toast').textContent=message;$('toast').hidden=false;localize();setTimeout(()=>$('toast').hidden=true,6000);}
async function api(path,options){const response=await fetch(path,options);const data=await response.json();if(!response.ok)throw new Error(data.error||`HTTP ${response.status}`);return data;}
async function command(action,extra={}){try{const next=await api('/api/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,...extra})});update(next);}catch(e){toast(e.message);}}
function config(){return {seed:Number($('seed').value),layout:$('layout').value,method:$('method').value,loss:Number($('loss').value)/100,delay:Number($('delay').value),budget:Number($('budget').value),max_ticks:150,tasks:$('tasks').value,navigation:$('navigation').value,impairments:$('impairments').value==='true'};}
function syncConfig(c){for(const id of ['seed','layout','method','delay','budget','tasks','navigation'])$(id).value=c[id] ?? (id==='navigation'?'astar':'');$('impairments').value=String(c.impairments);$('loss').value=c.loss*100;$('lossValue').textContent=n(c.loss*100)+'%';}
for(const id of ['seed','layout','method','loss','delay','budget','tasks','navigation','impairments'])$(id).addEventListener('input',()=>{pending=true;$('pending').hidden=false;$('lossValue').textContent=$('loss').value+'%';channelControls();localize();});
$('reset').onclick=async()=>{await command('reset',{config:config()});if(state&&Object.entries(config()).every(([k,v])=>state.config[k]===v)){pending=false;$('pending').hidden=true;}};
$('play').onclick=()=>command(state?.running?'pause':'play');$('step').onclick=()=>command('step');$('speed').onchange=()=>command('speed',{speed:Number($('speed').value)});
document.querySelectorAll('[data-tab]').forEach(button=>button.onclick=()=>{document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b===button));document.querySelectorAll('.tab-content').forEach(p=>p.classList.toggle('active',p.id===button.dataset.tab));if(button.dataset.tab==='experiments')loadResults();});
function setView(v){view=String(v);document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('selected',b.dataset.view===view));document.querySelectorAll('.agent-card').forEach(b=>b.classList.toggle('focused',String(b.dataset.robot)===view));}
document.querySelectorAll('[data-view]').forEach(button=>button.onclick=()=>setView(button.dataset.view));
for(let i=0;i<3;i++){$('agentCards').insertAdjacentHTML('beforeend',`<article class="agent-card" data-robot="${i}" style="--agent:${colors[i]}" tabindex="0" role="button" aria-label="Robot ${i+1} bilgi haritasını göster"><div class="agent-header"><div class="agent-name"><span class="agent-icon">R${i+1}</span>Robot ${String(i+1).padStart(2,'0')}</div><span class="agent-state" id="r${i}state">HAZIR</span></div><div class="agent-body"><canvas class="mini-map" id="mini${i}" width="138" height="138" aria-label="Robot ${i+1} yerel haritası"></canvas><div class="agent-stats"><div>Konum <b id="r${i}pos">—</b></div><div>Rota <b id="r${i}route">—</b></div><div>Alınan <b id="r${i}received">0</b></div><div>Kanal kaybı <b id="r${i}loss">—</b></div></div></div><div class="agent-progress"><i id="r${i}progress" style="width:0"></i></div></article>`);}
document.querySelectorAll('.agent-card').forEach(card=>{card.onclick=()=>setView(view===card.dataset.robot?'world':card.dataset.robot);card.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();card.click();}};});
function update(s){if(s.tick===0)openLossEvent=null;if(!state){syncConfig(s.config);$('speed').value=s.speed;}previousPositions=state&&s.tick>=state.tick?state.robots.map(r=>r.pos):s.robots.map(r=>r.pos);receivedAt=performance.now();state=s;
const m=s.metrics, complete=s.robots.filter(r=>r.completed!==null).length;
channelControls();
$('navigationInfo').hidden=s.config.navigation!=='ppo';$('navigationInfo').textContent='PPO hareketleri seçer. Çizilen rota ve iletişim faydası A* referansını kullanır. Model canlı oturumda yeniden eğitilmez.';
$('transportMode').textContent=s.remote?'REMOTE UDP':'LOCAL UDP';
$('networkSummary').textContent=(s.config.impairments?`Benzetim AÇIK: temel kayıp %${n(s.config.loss*100)}, ${s.config.delay} adım gecikme. Bu değerler yazılımsaldır.`:'Benzetim KAPALI: kayıp ve gecikme uygulanmıyor. Yalnızca gerçek ağ koşulları geçerli.')+` Benzetilen DATA kaybı: ${m.data_lost||0} · ACK kaybı: ${m.ack_lost||0} · Toplam DATA gönderimi: ${m.data_packets||0}`;
$('connection').textContent=s.remote?'Bağlı · uzak UDP planlayıcı':'Bağlı · UDP loopback';$('connection').style.color=colors[0];
if(s.remote){$('scopeNote').textContent=`Uzak planlayıcı: ${s.remote.host}:${s.remote.port}. Kontrol RTT + hesaplama ${n(s.remote.rpc_ms,1)} ms. DATA/ACK gerçek UDP, kontrol trafiği ayrı ölçülür. Benzetim ${s.config.impairments?'açık':'kapalı'}.`;}
$('completion').innerHTML=`${complete} <em>/ 3</em>`;$('completionDetail').textContent=complete===3?'Tüm ajanlar hedefe ulaştı':`${3-complete} ajan görevde`;
$('bytes').innerHTML=`${n(m.bytes_total/1024,1)} <em>KB</em>`;$('byteDetail').textContent=`Veri ${n((m.data_bytes||0)/1024,1)} · ACK ${n((m.ack_bytes||0)/1024,1)} · Durum ${n((m.state_bytes||0)/1024,1)} KB`;
$('retries').textContent=n(m.retransmissions);$('pairDetail').textContent=`${n(m.pair_actions)} çift mesaj kararı`;$('latency').innerHTML=`${n(m.decision_ms_mean,2)} <em>ms</em>`;
$('tick').textContent=`ADIM ${String(s.tick).padStart(3,'0')}`;$('timeLabel').textContent=`${s.tick} / ${s.config.max_ticks}`;$('tickProgress').style.width=`${s.tick/s.config.max_ticks*100}%`;
$('runStatus').textContent=s.done?(complete===3?'Görevler tamamlandı':'Adım sınırına ulaşıldı'):s.running?'Simülasyon çalışıyor':'Duraklatıldı';$('play').textContent=s.running?'Ⅱ Duraklat':s.done?'✓ Tamamlandı':'▶ Başlat';$('play').disabled=s.done;
$('action').textContent=s.action;$('tokens').textContent=n(s.tokens)+' B';$('ports').textContent=s.udp_ports.join(' / ');$('queueCount').textContent=`${s.queue.length} BEKLEYEN`;
$('worldLabel').textContent=`${s.size} × ${s.size} · ${({warehouse:'Depo',maze:'Labirent',scattered:'Dağınık'})[s.config.layout]}`;
for(const r of s.robots){const id=r.id;$(`r${id}state`).textContent=r.completed!==null?'TAMAMLANDI':s.tick?'HAREKETTE':'HAZIR';$(`r${id}pos`).textContent=`${r.pos[0]}, ${r.pos[1]}`;$(`r${id}route`).textContent=r.completed!==null?`${r.completed} adımda bitti`:`${Math.max(0,r.route.length-1)} hücre`;$(`r${id}received`).textContent=r.received+' güncelleme';$(`r${id}loss`).textContent=n(r.loss*100,1)+'%';$(`r${id}progress`).style.width=`${r.completed!==null?100:Math.min(95,r.trail.length/(r.trail.length+r.route.length)*100)}%`;drawMini(r,s.size);}
$('queueRows').innerHTML=s.queue.slice(-12).reverse().map(m=>`<tr><td class="mono">#${String(m.id).padStart(3,'0')}</td><td><span style="color:${colors[m.source]}">R${m.source+1}</span> → <span style="color:${colors[m.recipient]}">R${m.recipient+1}</span></td><td>Engel (${m.cell.join(',')})</td><td>${s.tick-m.created} adım</td><td>${m.attempts}/4</td><td style="color:${m.attempts?'#ffb479':'#96a7bd'}">${m.attempts?'ACK bekliyor':'Yeni'}</td></tr>`).join('')||'<tr><td colspan="6" class="empty">Bekleyen mesaj yok. Ajanlar keşfettikçe gözlemler burada görünür.</td></tr>';
const labels={send:'DATA',loss:'KAYIP',ack:'ACK',delivery:'TESLİM',error:'HATA'};
const visibleEvents=s.events.slice(-14).reverse();
if(openLossEvent && !visibleEvents.some(e=>lossKey(e)===lossKey(openLossEvent)))visibleEvents.unshift(openLossEvent);
$('events').innerHTML=visibleEvents.map(e=>{
  const content=`<span>${String(e.tick).padStart(3,'0')}</span><span class="event-type">${labels[e.kind]||esc(e.kind)}</span><span>${esc(eventDescription(e))}</span>`;
  if(e.kind!=='loss'||!e.updates?.length)return `<div class="event ${esc(e.kind)}">${content}</div>`;
  const key=lossKey(e),opened=openLossEvent&&lossKey(openLossEvent)===key;
  return `<details class="loss-event" data-loss-key="${esc(key)}" ${opened?'open':''}><summary class="event loss">${content}</summary><div class="loss-history">${lossHistory(e,s)}</div></details>`;
}).join('')||'<div class="empty">İletişim günlüğü hazır. Simülasyonu başlatın.</div>';
$('modelInfo').textContent=`${n(s.model.train_samples)} eğitim örneği · doğrulama MAE ${n(s.model.validation_mae_steps,2)} adım · sıfır tahmin MAE ${n(s.model.zero_predictor_mae,2)}`;
$('runExperiment').textContent=s.remote?'Yerel karşılaştırmayı çalıştır':'Karşılaştırmayı çalıştır';const ex=s.experiment;$('runExperiment').disabled=ex.running;$('experimentProgress').hidden=!ex.running&&!ex.error;if(ex.running)$('experimentProgress').textContent=`Deney sürüyor: ${ex.finished} / ${ex.total} çalıştırma. Canlı laboratuvarı kullanmaya devam edebilirsiniz.`;if(ex.error)$('experimentProgress').textContent='Deney hatası: '+ex.error;
if(wasExperimentRunning&&!ex.running&&!ex.error)loadResults();wasExperimentRunning=ex.running;
localize();
}
function lossDecisionDetails(event, s) {
  const en = typeof uiLanguage !== 'undefined' && uiLanguage === 'en';
  const reasons = en
    ? {waiting_state:'Waiting for robot state', timeout:'Waiting for retry timeout', completed:'Recipient finished', expired:'Observation expired', attempt_limit:'Four attempts exhausted', known:'Recipient already knows this cell', eligible:'Eligible', low_utility:'Priority below send threshold (0.00001)', budget:'Insufficient remaining budget', sent:'Sent; awaiting confirmation'}
    : {waiting_state:'Robot durumu bekleniyor', timeout:'Tekrar zaman aşımı bekleniyor', completed:'Alıcı hedefe ulaştı', expired:'Gözlemin süresi doldu', attempt_limit:'Dört deneme hakkı tükendi', known:'Alıcı bu hücreyi zaten biliyor', eligible:'Gönderime uygun', low_utility:'Öncelik gönderim eşiğinin altında (0.00001)', budget:'Kalan bütçe yetersiz', sent:'Gönderildi; onay bekleniyor'};
  return event.updates.map(update => {
    const m = (s?.loss_updates || []).find(message => message.id === update.id);
    if (!m) return '';
    const reason = m.acked ? (en ? 'ACK received' : 'ACK alındı') : reasons[m.decision_reason] || '—';
    const utility = m.single_utility == null ? (s.config.method === 'fifo' ? 'FIFO' : '—') : n(m.single_utility,4);
    const score = m.single_score == null ? '—' : Number(m.single_score).toFixed(8);
    return en
      ? `#${m.id}: latest single utility ${utility} steps; priority ${score}; evaluated tick ${m.evaluated_tick ?? '—'}. Current decision: ${reason}.`
      : `#${m.id}: son tekli fayda ${utility} adım; öncelik ${score}; değerlendirme adımı ${m.evaluated_tick ?? '—'}. Güncel karar: ${reason}.`;
  }).filter(Boolean).join(' ');
}
function lossKey(event) {
  return `${event.tick}-${event.packet_kind}-${(event.updates||[]).map(update=>update.id).join('-')}`;
}
function lossHistory(event,s) {
  const en=typeof uiLanguage!=='undefined'&&uiLanguage==='en';
  const labels=en
    ? {send:'DATA sent',delivery:'DATA delivered to robot',ack:'ACK received by scheduler'}
    : {send:'DATA gönderildi',delivery:'DATA robota teslim edildi',ack:'ACK planlayıcıya ulaştı'};
  return event.updates.map(update=>{
    const message=(s.loss_updates||[]).find(m=>m.id===update.id);
    if(!message)return '';
    const entries=(message.history||[]).map(item=>{
      const label=item.kind==='loss' ? `${item.packet_kind.toUpperCase()} ${en?'lost':'kayboldu'}` : labels[item.kind]||item.kind;
      return `<li>${en?'Tick':'Adım'} ${item.tick} · ${en?'attempt':'deneme'} ${item.attempt}: ${esc(label)}</li>`;
    }).join('');
    return `<p><b>#${message.id} · R${message.source+1} → R${message.recipient+1} · (${esc(message.cell.join(', '))})</b></p><ol>${entries}</ol><p>${esc(lossDecisionDetails({...event,updates:[update]},s))}</p>`;
  }).join('');
}
function eventDescription(event, s=state) {
  if (!event.packet_kind || !event.updates?.length) return event.text;
  const en = uiLanguage === 'en';
  const recipient = 'R' + (event.robot + 1);
  const details = event.updates.map(update =>
    `R${update.source + 1} → ${recipient} · ${en ? 'obstacle' : 'engel'} (${update.cell.join(', ')}) · #${update.id}`
  ).join(' | ');
  if (event.kind === 'loss') {
    const outcome = event.packet_kind === 'ack'
      ? (en ? `ACK lost: ${recipient} received the update; confirmation to the scheduler was dropped.` : `ACK kaybı: ${recipient} bilgiyi aldı; planlayıcıya dönen onay düştü.`)
      : (en ? `DATA lost: ${recipient} did not receive this attempt.` : `DATA kaybı: Bu denemede bilgi ${recipient} robotuna ulaşmadı.`);
    return details + ' — ' + outcome + (en ? ' Emulated drop. ' : ' Benzetilen kayıp. ') + lossDecisionDetails(event,s);
  }
  const outcomes = en
    ? {send: 'DATA sent; awaiting delivery confirmation.', delivery: 'DATA received; robot map updated.', ack: 'ACK received by scheduler; delivery confirmed.'}
    : {send: 'DATA gönderildi; teslim onayı bekleniyor.', delivery: 'DATA alındı; robot haritası güncellendi.', ack: 'ACK planlayıcıya ulaştı; teslim onaylandı.'};
  return details + ' — ' + outcomes[event.kind];
}
function drawMini(r,size){const c=$('mini'+r.id),ctx=c.getContext('2d'),u=c.width/size;ctx.fillStyle='#0e1722';ctx.fillRect(0,0,c.width,c.height);for(const [x,y,v] of r.known){ctx.fillStyle=v?'#61748a':'#26364a';ctx.fillRect(x*u,y*u,u-.5,u-.5);}ctx.fillStyle=colors[r.id];ctx.fillRect(r.pos[0]*u-1,r.pos[1]*u-1,u+2,u+2);ctx.strokeStyle=colors[r.id];ctx.strokeRect(r.goal[0]*u,r.goal[1]*u,u,u);}
function draw(now){requestAnimationFrame(draw);if(!state||!$('live').classList.contains('active'))return;const canvas=$('arena'),rect=canvas.getBoundingClientRect(),ratio=window.devicePixelRatio||1;if(rect.width<1)return;if(canvas.width!==Math.round(rect.width*ratio)||canvas.height!==Math.round(rect.height*ratio)){canvas.width=Math.round(rect.width*ratio);canvas.height=Math.round(rect.height*ratio);}const ctx=canvas.getContext('2d');ctx.setTransform(ratio,0,0,ratio,0,0);const w=rect.width,h=rect.height,sz=state.size,u=Math.min((w-30)/sz,(h-48)/sz),ox=(w-u*sz)/2,oy=(h-u*sz)/2-3;drawing={u,ox,oy};ctx.fillStyle='#101925';ctx.fillRect(0,0,w,h);const focused=view==='world'?null:state.robots[Number(view)],known=focused?new Map(focused.known.map(([x,y,v])=>[`${x},${y}`,v])):null,wallSet=new Set(state.walls.map(p=>p.join(',')));
for(let x=0;x<sz;x++)for(let y=0;y<sz;y++){const key=`${x},${y}`,visible=!known||known.has(key),blocked=known?known.get(key):wallSet.has(key);ctx.fillStyle=!visible?'#172334':blocked?'#3c5068':'#1c2a3b';ctx.fillRect(ox+x*u+1,oy+y*u+1,u-2,u-2);if(blocked&&visible){ctx.fillStyle='#4d637c';ctx.fillRect(ox+x*u+2,oy+y*u+2,u-4,2);}}
const t=Math.min(1,(now-receivedAt)/180);
for(const r of state.robots){const c=colors[r.id];ctx.globalAlpha=focused&&focused.id!==r.id?.25:1;const point=p=>[ox+(p[0]+.5)*u,oy+(p[1]+.5)*u];if($('sensor').checked){ctx.fillStyle=c+'10';for(let x=0;x<sz;x++)for(let y=0;y<sz;y++)if(Math.abs(x-r.pos[0])+Math.abs(y-r.pos[1])<=2)ctx.fillRect(ox+x*u,oy+y*u,u,u);}
ctx.strokeStyle=c+'35';ctx.lineWidth=2;ctx.setLineDash([]);ctx.beginPath();r.trail.forEach((p,i)=>{const [x,y]=point(p);i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();ctx.strokeStyle=c+'a0';ctx.lineWidth=1.4;ctx.setLineDash([4,4]);ctx.beginPath();r.route.forEach((p,i)=>{const [x,y]=point(p);i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();ctx.setLineDash([]);
const [gx,gy]=point(r.goal);ctx.save();ctx.translate(gx,gy);ctx.rotate(Math.PI/4);ctx.strokeStyle=c;ctx.lineWidth=1.5;ctx.strokeRect(-u*.3,-u*.3,u*.6,u*.6);ctx.restore();
const prev=previousPositions[r.id]||r.pos;const [rx,ry]=point([prev[0]+(r.pos[0]-prev[0])*t,prev[1]+(r.pos[1]-prev[1])*t]);const offset=r.id===1?-u*.12:r.id===2?u*.12:0;ctx.shadowColor=c;ctx.shadowBlur=12;ctx.fillStyle=c;ctx.beginPath();ctx.arc(rx+offset,ry+offset,u*.37,0,Math.PI*2);ctx.fill();ctx.shadowBlur=0;ctx.fillStyle='#14201b';ctx.font=`bold ${Math.max(9,u*.43)}px Segoe UI`;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(String(r.id+1),rx+offset,ry+offset+.5);ctx.globalAlpha=1;
}
const recent=state.events.filter(e=>e.cells&&state.tick-e.tick<2);for(const e of recent){ctx.strokeStyle=e.kind==='loss'?'#ffb479':colors[e.robot];ctx.lineWidth=2;for(const p of e.cells){ctx.strokeRect(ox+p[0]*u-1,oy+p[1]*u-1,u+2,u+2);}}
}
$('arena').onmousemove=e=>{if(!drawing||!state)return;const rect=$('arena').getBoundingClientRect();const x=Math.floor((e.clientX-rect.left-drawing.ox)/drawing.u),y=Math.floor((e.clientY-rect.top-drawing.oy)/drawing.u);if(x>=0&&x<state.size&&y>=0&&y<state.size){const wall=state.walls.some(p=>p[0]===x&&p[1]===y);const knows=state.robots.filter(r=>r.known.some(p=>p[0]===x&&p[1]===y)).map(r=>'R'+(r.id+1));$('cellInfo').textContent=`(${x}, ${y}) · ${wall?'Engel':'Geçilebilir'} · Bilen: ${knows.join(', ')||'henüz keşfedilmedi'}`;localize();}};
async function poll(){try{update(await api('/api/state'));}catch(e){$('connection').textContent='Sunucuya ulaşılamıyor';$('connection').style.color='#ffb479';localize();}setTimeout(poll,250);}
async function loadResults(){try{results=await api('/api/results');renderResults();}catch(e){toast(e.message);}}
function renderResults(){const entries=Object.entries(results.summary||{});$('resultRows').innerHTML=entries.map(([key,r])=>`<tr class="${key==='puzzlelink'?'highlight':''}"><td>${esc(r.label)}<div class="subtle">${r.n} çalıştırma</div></td><td>${n(r.completion_rate*100,1)}%</td><td>${n(r.penalized_completion_time,2)}</td><td>${n(r.bytes_total/1024,1)}</td><td>${n(((r.data_bytes||0)+(r.ack_bytes||0))/1024,1)}</td><td>${n(r.retransmissions,1)}</td><td>${n(r.decision_ms_mean,2)}</td></tr>`).join('')||'<tr><td colspan="7" class="empty">Henüz deney yok. İlk karşılaştırmayı çalıştırın.</td></tr>';
for(const [id,metric,scale] of [['timeBars','penalized_completion_time',1],['byteBars','bytes_total',1024]]){const max=Math.max(1,...entries.map(([,r])=>r[metric]));$(id).innerHTML=entries.map(([key,r],i)=>`<div class="bar-item"><span>${names[key]}</span><div class="bar-track"><div class="bar-fill" style="width:${r[metric]/max*100}%;background:${key==='puzzlelink'?colors[0]:['#7992ae','#52cdda','#b89aff'][i%3]}"></div></div><b>${n(r[metric]/scale,1)}</b></div>`).join('');}
const p=results.summary?.puzzlelink;if(p){const ci=p.penalized_completion_time_delta_ci95;$('interpretation').innerHTML=`<p>PuzzleLink-R, eşleştirilmiş FIFO koşullarının <b>${p.faster_than_fifo_cases}</b> tanesinde daha hızlı, <b>${p.slower_than_fifo_cases}</b> tanesinde daha yavaş tamamladı.</p><p>FIFO’ya göre ortalama görev süresi farkı: <b>${n(p.penalized_completion_time_delta_fifo,2)} adım</b>. Seed düzeyinde %95 bootstrap aralığı: [${n(ci[0],2)}, ${n(ci[1],2)}]. Negatif fark daha kısa görev süresidir.</p><p>${results.metadata.n_runs} yerel UDP çalıştırması, ${results.metadata.independent_map_seeds} bağımsız map seed’i. Durum raporları toplam aktarımın önemli bir kısmını oluşturabilir. Bu sonuçlar gerçek Wi-Fi performansı olarak yorumlanamaz.</p>`;}localize();}
$('runExperiment').onclick=()=>command('experiment');
if(typeof chooseLanguage==='function'){
  $('language').value=uiLanguage;
  $('language').onchange=()=>{chooseLanguage($('language').value);if(state)update(state);if(results)renderResults();};
  for(const id of ['method','layout','tasks','impairments','seed','loss','delay','budget']){
    $(id).title='Bu alanın ayrıntılı açıklaması aşağıdaki başlangıç rehberindedir.';
  }
  localize();
}
poll();requestAnimationFrame(draw);
