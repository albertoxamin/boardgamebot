const CBG={chat_id:null,init:'',board:null,timer:null,picks:[],sig:'',replaying:false,prevBoard:null,snapMem:{},sigFull:'',retry:null};
// NPC replay ticks: an NPC turn is ~3 frames (opening, Add/Serve,
// Refill) at the flat 700ms tick, and even three back-to-back NPCs
// stay around 7 frames, so no maxTotalMs cap is needed here.
// FB-0222: Café Baras tutorial (same URL as the Telegram lobby button).
const CB_HOW_TO_PLAY_URL='https://www.youtube.com/watch?v=hIMvhFyl2to';
const CB_ART={
 cafe:{
  tinto:'/assets/cafebaras/images/cafe_tinto.webp',
  leche:'/assets/cafebaras/images/cafe_leche.webp',
  yerba:'/assets/cafebaras/images/cafe_yerba.webp',
  black:'/assets/cafebaras/images/cafe_black.webp',
  herbal:'/assets/cafebaras/images/cafe_herbal.webp',
  fruit:'/assets/cafebaras/images/cafe_fruit.webp',
  limonada:'/assets/cafebaras/images/cafe_limonada.webp',
  smoothie:'/assets/cafebaras/images/cafe_smoothie.webp',
  cake:'/assets/cafebaras/images/cafe_cake.webp',
  cookie:'/assets/cafebaras/images/cafe_cookie.webp',
  empanada:'/assets/cafebaras/images/cafe_empanada.webp',
  sandwich:'/assets/cafebaras/images/cafe_sandwich.webp',
  bean:'/assets/cafebaras/images/cafe_bean.webp',
  quinoa:'/assets/cafebaras/images/cafe_quinoa.webp',
  arcade:'/assets/cafebaras/images/cafe_arcade.webp',
  cribbage:'/assets/cafebaras/images/cafe_cribbage.webp',
  live:'/assets/cafebaras/images/cafe_live.webp',
  dj:'/assets/cafebaras/images/cafe_dj.webp',
  armchair:'/assets/cafebaras/images/cafe_armchair.webp',
  table:'/assets/cafebaras/images/cafe_table.webp',
  lounge:'/assets/cafebaras/images/cafe_lounge.webp'
 },
 guest:{
  700:'/assets/cafebaras/images/guest_700.webp',701:'/assets/cafebaras/images/guest_701.webp',
  702:'/assets/cafebaras/images/guest_702.webp',703:'/assets/cafebaras/images/guest_703.webp',
  704:'/assets/cafebaras/images/guest_704.webp',705:'/assets/cafebaras/images/guest_705.webp',
  706:'/assets/cafebaras/images/guest_706.webp',707:'/assets/cafebaras/images/guest_707.webp',
  708:'/assets/cafebaras/images/guest_708.webp',709:'/assets/cafebaras/images/guest_709.webp',
  710:'/assets/cafebaras/images/guest_710.webp',711:'/assets/cafebaras/images/guest_711.webp'
 },
 counter:{
  400:'/assets/cafebaras/images/counter_400.webp',401:'/assets/cafebaras/images/counter_401.webp',
  402:'/assets/cafebaras/images/counter_402.webp',403:'/assets/cafebaras/images/counter_403.webp'
 }
};
const CB_FOOD={coffee:'☕',tea:'🍵',cold:'🥤',snack:'🥪',soup:'🍲',sweet:'🧁'};
const CB_DECOR={rustic:'🪵',retro:'📻',modern:'🛋️'};

function cbLog(s){const e=document.getElementById('cbLog');if(e)e.textContent+=s+'\n';}
function cbApi(path, opts) { return window.apiJson(path, opts); }
function cbChatId(raw){let s=String(raw||'');if(s.startsWith('cafebaras'))s=s.slice(9);const n=parseInt(s,10);return isNaN(n)?0:n;}
function cbArt(c){
 if(!c)return '';
 if(c.kind==='guest')return CB_ART.guest[c.id]||'';
 if(c.kind==='counter')return CB_ART.counter[c.id]||'';
 return CB_ART.cafe[c.key]||'';
}
function cbCoin(n){return (n>=0?'+':'')+n+'\u{1F4B0}';}
function cbDesires(c){
 const loved=c.loved;
 return (c.desires||[]).map((t,i)=>'<span class="'+(i===loved?'':'off')+'" title="'+(i===loved?'Loved ':'')+t+'">'+
  (CB_FOOD[t]||'?')+(i===loved?'❤':'')+'</span>').join('');
}
function cbCard(c,opts){
 if(!c)return '';
 opts=opts||{};
 let extra='';
 if(opts.cost!==undefined)extra+='<span class="cbbadge">'+opts.cost+'\u{1F4B0}</span>';
 if(opts.score!==undefined)extra+='<span class="cbbadge">'+opts.score+'\u2B50</span>';
 let decor=c.decor?('<span class="cbbadge">'+(CB_DECOR[c.decor]||'')+' '+(c.decor||'')+'</span>'):'';
 let html='<div class="cbcard '+(opts.cls||'')+'" data-card="'+c.id+'" title="'+escapeHtml(c.name||'')+'">'+
  '<img loading="lazy" src="'+cbArt(c)+'" alt="">'+
  '<div class="cbmeta"><div class="cbname">'+escapeHtml(c.name||'')+'</div>'+
  '<div class="cbbadges">'+extra+decor+'</div>';
 if(c.desires&&c.desires.length)html+='<div class="cbdes">'+cbDesires(c)+'</div>';
 if(opts.note)html+='<div class="cbtxt">'+escapeHtml(opts.note)+'</div>';
 html+='</div></div>';
 return html;
}
function cbMini(c){
 if(!c)return '';
 return '<div class="cbcard cbmini" data-card="'+c.id+'" title="'+escapeHtml(c.name||'')+'"><img loading="lazy" src="'+cbArt(c)+'" alt="">'+
  '<div class="cbmeta"><div class="cbname">'+escapeHtml((c.name||'').split(' ')[0])+'</div></div></div>';
}
function cbButton(label,fn,cls){
 const b=document.createElement('button');b.type='button';b.className=cls||'primary';b.textContent=label;
 b.addEventListener('click',fn);return b;
}
function cbSchedule(){
 if(CBG.retry)clearTimeout(CBG.retry);
 CBG.retry=setTimeout(cbLoad, window.retryMs(CBG));
}
// Never-blank loader (caricamento hardening, Solstis FB-0355
// pattern): any load failure shows a message and retries,
// instead of leaving an empty Mini App panel.
function cbLoadError(){
 if(!CBG.board)document.getElementById('cbTurn').textContent=
  '☕ Café Baras — ⏳ caricamento… riprovo tra pochi secondi.';
 cbSchedule();
}
async function cbLoad(){
 const tg=tgInit();
 const route=String(tg.start||new URLSearchParams(location.search).get('app')||'');
 if(!route.startsWith('cafebaras')&&document.getElementById('cafebaras').classList.contains('hidden'))return;
 // Show our own panel even if a stale cached flip7.js router is
 // what loaded, and say we are loading straight away.
 document.getElementById('cafebaras').classList.remove('hidden');
 const synced=document.getElementById('synced');
 if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 try{guideKey='cafebaras';}catch(e){}
 if(!tg.id){document.getElementById('cbTurn').textContent='Open as Telegram Mini App via the bot link.';return;}
 CBG.init=tg.init;
 if(!CBG.board)document.getElementById('cbTurn').textContent=
  '☕ Café Baras — ⏳ caricamento…';
 const qp=new URLSearchParams(location.search);
 const pref=cbChatId(tg.start)||cbChatId(qp.get('app'))||parseInt(qp.get('chat_id'),10)||cbChatId(tg.chat_instance);
 // A failed mygames call must not blank the panel -- fall
 // through to the direct create lookup for this chat.
 let mine=[],mineFailed=false;
 try{
  const r=await cbApi('/api/cafebaras/mygames?init_data='+encodeURIComponent(tg.init));
  mine=r.games||[];
 }catch(e){mine=[];mineFailed=true;}
 const pick=mine.find(g=>g.chat_id===pref)||mine.find(g=>g.phase!=='game_end')||mine[0];
 try{
  if(pick)await cbSelect(pick.chat_id);
  else if(pref){
   const cr=await cbApi('/api/cafebaras/create',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({init_data:tg.init,chat_id:pref})});
   if(cr.game)await cbSelect(cr.game.chat_id);else cbLoadError();
  }else if(mineFailed)cbLoadError();
  else document.getElementById('cbTurn').textContent='No Café Baras game yet — send /cafebaras in a chat.';
 }catch(e){cbLoadError();}
}
async function cbSelect(chat_id){
 CBG.chat_id=chat_id;await cbRefresh();
 if(CBG.timer)clearInterval(CBG.timer);CBG.timer=setInterval(cbRefresh,3000);
}
async function cbRefresh(){
 if(!CBG.chat_id||CBG.replaying)return; // poll must not stomp a replay
 const q='?chat_id='+encodeURIComponent(CBG.chat_id)+'&init_data='+encodeURIComponent(CBG.init);
 let r;
 try{r=await cbApi('/api/cafebaras/game'+q);}
 catch(e){cbLoadError();return;}
 if(r.game){CBG.board=r.game;
  try{cbRender();}catch(e){cbLoadError();}}
 else cbLoadError();
}
async function cbMove(action,extra){
 if(CBG.replaying||CBG.pending)return;
 CBG.pending=true;
 const body=Object.assign({chat_id:CBG.chat_id,action:action,init_data:CBG.init},extra||{});
 let r;
 try{
  r=await cbApi('/api/cafebaras/move',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify(body)});
 }catch(e){cbLog('Move failed. Try again.');return;}
 finally{CBG.pending=false;}
 if(r.error)cbLog('⛔ '+r.error);
 if(r.game&&r.npc_replay&&r.npc_replay.length>2){
  // Events log after the replay: the log would spoil the very
  // Add/Serve/Refill the ticks are showing.
  cbReplay(r.npc_replay,r.game,r.events||[]);return;}
 if(r.events)r.events.forEach(e=>cbLog(e));
 if(r.game){CBG.board=r.game;cbRender();}
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; CBG.replaying locks input and suppresses the poll.
function cbReplay(frames,finalBoard,events){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{CBG.board=b;},
  render:cbRender,
  onStart:()=>{CBG.replaying=true;CBG.picks=[];},
  onDone:()=>{CBG.replaying=false;CBG.picks=[];
   events.forEach(e=>cbLog(e));}});}
function cbRefillCount(g){
 const need=g.legal.needed ?? Math.max(0,4-g.players[g.actor].hand_count);
 return Math.min(need,g.display.length);
}
function cbTogglePick(i){
 const g=CBG.board;if(!g||!g.can_act||CBG.replaying||CBG.pending||g.turn_stage!=='refill')return;
 const need=cbRefillCount(g);
 const at=CBG.picks.indexOf(i);
 if(at>=0)CBG.picks.splice(at,1);
 else if(need===1)CBG.picks=[i];
 else if(CBG.picks.length<need)CBG.picks.push(i);
 cbRender();
}
function cbDisplayCard(c,i,selectable){
 const picked=CBG.picks.indexOf(i)>=0;
 const score=(c.score&&c.score.kind==='fixed')?c.score.value:undefined;
 const note=(c.ability&&c.ability.kind!=='none')?('Action: '+c.ability.kind.replace(/_/g,' ')):'';
 const card=cbCard(c,{cost:c.cost,score:score,cls:picked?'pick':'',note:note});
 return selectable?'<button class="cbpick" data-slot="'+i+'" aria-pressed="'+picked+'">'+card+'</button>':card;
}
// Display/hand->café flights: an Added card flies hand->gallery
// (NPC hand unrendered: from their seat), a served guest flies
// hand->regulars, refilled hand cards fly display->hand, and
// display refills pop in (no deck rendered).  Diff prev vs new
// board; the full sig guard stops poll re-renders animating.
function cbFlights(g,snaps,seats){
 const prev=CBG.prevBoard;
 if(!prev||prev.phase!=='play'||g.phase!=='play')return;
 const count=(list,id)=>(list||[]).filter(c=>c.id===id).length;
 g.players.forEach((p,i)=>{
  const q=(prev.players||[])[i]||{};
  const old=(q.cafe||[]).concat(q.regulars||[]);
  const seen={};
  (p.cafe||[]).concat(p.regulars||[]).forEach(c=>{
   const nth=seen[c.id]||0;seen[c.id]=nth+1;
   if(nth<count(old,c.id))return;
   const dest=document.querySelectorAll(
    '[data-cb-player="'+i+'"] .cbgallery [data-card="'+c.id+'"]')[nth];
   if(!dest)return;
   let snap=snaps[c.id];
   if(!snap&&seats[i])snap={rect:seats[i].rect,html:dest.outerHTML};
   FX.flyTo(dest,snap);
  });
 });
 const oldHand=new Set((prev.hand_cards||[]).map(c=>c.id));
 (g.hand_cards||[]).filter(c=>!oldHand.has(c.id)).forEach(c=>{
  FX.flyTo(document.querySelector(
   '#cbPlayers .cbhand [data-card="'+c.id+'"]'),snaps[c.id]);
 });
 const oldDisp=new Set((prev.display||[]).map(c=>c.id));
 (g.display||[]).filter(c=>!oldDisp.has(c.id)).forEach(c=>{
  const el=document.querySelector(
   '#cbDisplay [data-card="'+c.id+'"]');
  if(el)el.classList.add('cb-pop');
 });
}
function cbRender(){
 const g=CBG.board;if(!g)return;
 const sigFull=JSON.stringify(g)+'|'+CBG.replaying+'|'+CBG.picks.join(',');
 if(sigFull===CBG.sigFull)return;
 CBG.sigFull=sigFull;
 Object.assign(CBG.snapMem,
  FX.snap('#cbDisplay [data-card]','data-card'),
  FX.snap('#cbGuests [data-card]','data-card'),
  FX.snap('#cbPlayers .cbhand [data-card]','data-card'));
 const flightSnaps=CBG.snapMem;
 const flightSeats=FX.snap('[data-cb-player]','data-cb-player');
 const turn=document.getElementById('cbTurn'),disp=document.getElementById('cbDisplay'),
  guests=document.getElementById('cbGuests'),players=document.getElementById('cbPlayers'),
  actions=document.getElementById('cbActions'),join=document.getElementById('cbJoin'),
  npc=document.getElementById('cbNpc'),start=document.getElementById('cbStart'),
  rematch=document.getElementById('cbRematch'),log=document.getElementById('cbLog'),
  howto=document.getElementById('cbHowTo');
 [join,npc,start,rematch,howto].forEach(el=>el.classList.add('hidden'));
 actions.innerHTML='';log.textContent=(g.log||[]).join('\n');
 const sig=(g.current||'')+'|'+g.turn_stage+'|'+(g.display||[]).map(c=>c.id).join(',');
 if(sig!==CBG.sig){CBG.sig=sig;CBG.picks=[];}
 // Frames say the NPC is to act (a human may play its seat, so
 // can_act is true); the replay locks input until it settles.
 const canAct=g.can_act&&!CBG.replaying;
 const names=g.players.map((p,i)=>escapeHtml(p.name)+' · '+p.coins+'\u{1F4B0} · ⭐'+(p.regulars||[]).length+
  (i===g.actor?' · <b>turn</b>':'')).join(' · ');
 if(CBG.replaying){const actor=g.players[g.actor];
  turn.textContent=((actor&&actor.npc)?actor.name:'🤖 NPC')+' is playing… tap to skip';}
 else if(g.phase==='lobby')turn.innerHTML=seatLobby('cb',g,2);
 else if(g.phase==='game_end')turn.innerHTML='🏆 Final scores · '+names;
 else if(!canAct)turn.textContent='Waiting for '+g.players[g.actor].name;
 else turn.textContent=g.turn_stage==='refill'?'Choose cards to refill':
  g.turn_stage==='extra_add'?'Add another card or skip':'Add to your café or serve a customer';
 if(g.phase==='lobby'){disp.innerHTML='';guests.innerHTML='';players.innerHTML='';
  if(!g.is_player)join.classList.remove('hidden');
  else {npc.classList.remove('hidden');start.classList.remove('hidden');}
  howto.classList.remove('hidden');CBG.prevBoard=g;return;}
 if(g.phase==='game_end'){
  let h='<div class="cbsec">Final scores</div><div class="cbscore">';
  const rows=g.players.map((p,i)=>({p,i,s:(g.scores||{})[p.user_id]||{total:0}})).sort((a,b)=>b.s.total-a.s.total);
  rows.forEach(({p,i,s})=>{const win=(g.winner||[]).includes(p.user_id);
   h+='<div>'+(win?'👑 ':'')+escapeHtml(p.name)+': <b>'+s.total+'</b> — café '+s.cafe+
    ' + regulars '+s.regulars+' + guests '+s.guests+' + coins '+s.coins+'</div>';});
  h+='</div>';disp.innerHTML=h;guests.innerHTML='';players.innerHTML='';
  if(!CBG.replaying)rematch.classList.remove('hidden');CBG.prevBoard=g;return;}
 let dh='<div class="cbsec">🃏 Display</div><div class="cbrow">';
 (g.display||[]).forEach((c,i)=>{dh+=cbDisplayCard(c,i,canAct&&g.turn_stage==='refill');});
 dh+='</div>';disp.innerHTML=dh;
 let gh='<div class="cbsec">⭐ Special Guests — 6 points each at game end</div><div class="cbrow">';
 (g.guests||[]).forEach(c=>{gh+='<div class="cbguest" data-card="'+c.id+'"><img loading="lazy" src="'+cbArt(c)+'" alt="">'+
  '<div><div class="cbname">'+escapeHtml(c.name)+'</div><div class="cbtxt">'+escapeHtml(c.text||'')+'</div></div></div>';});
 gh+='</div>';guests.innerHTML=gh;
 players.innerHTML=g.players.map((p,i)=>{
  const counts=p.counts||{food:{},decor:{}};
  const food=Object.entries(counts.food||{}).filter(([k,v])=>v).map(([k,v])=>CB_FOOD[k]+v).join(' ');
  const dec=Object.entries(counts.decor||{}).filter(([k,v])=>v).map(([k,v])=>CB_DECOR[k]+v).join(' ');
  let h='<div class="cbplayer '+(i===g.actor?'turn':'')+'" data-cb-player="'+i+'"><div class="cbname">'+escapeHtml(p.name)+
   (p.npc?' 🤖':'')+' — '+p.coins+'\u{1F4B0} · ⭐'+(p.regulars||[]).length+' · 🖐'+p.hand_count+'</div>'+
   '<div class="cbtxt">'+[food,dec].filter(Boolean).join(' · ')+'</div>'+
   '<div class="cbgallery">'+cbMini(p.counter)+(p.cafe||[]).map(cbMini).join('')+
   (p.regulars||[]).map(c=>cbCard(c,{score:4,cls:'cbmini'})).join('')+'</div>';
  if(i===g.actor&&canAct&&g.turn_stage!=='refill'){
   h+='<div class="cbsec">Your hand</div><div class="cbrow">';
   (g.hand_cards||[]).forEach(c=>{
    const addCost=(g.legal&&g.legal.add&&g.legal.add[c.id]!=null)?g.legal.add[c.id]:c.cost;
    const coins=(g.legal&&g.legal.serve&&g.legal.serve[c.id]!=null)?g.legal.serve[c.id]:0;
    const score=(c.score&&c.score.kind==='fixed')?c.score.value:undefined;
    h+='<div class="cbhand">'+cbCard(c,{cost:addCost,score:score})+
     '<div class="cbactions"><button class="primary" data-add="'+c.id+'"'+
     (addCost>p.coins?' disabled':'')+'>Add · −'+addCost+'\u{1F4B0}</button>'+
     (g.turn_stage==='action'?'<button class="primary" data-serve="'+c.id+'">Serve · +'+coins+'\u{1F4B0}</button>':'')+
     '</div></div>';
   });
   h+='</div>';
  }
  h+='</div>';return h;
 }).join('');
 if(canAct&&g.turn_stage==='refill'){
  const need=cbRefillCount(g);
  const confirm=cbButton('Confirm refill ('+CBG.picks.length+'/'+need+')',
   ()=>cbMove('refill',{display:CBG.picks.slice()}));
  confirm.disabled=CBG.picks.length!==need;
  actions.appendChild(confirm);
  if(need)actions.appendChild(cbButton('Auto take '+need,()=>cbMove('refill',{})));
 } else if(canAct&&g.turn_stage==='extra_add'){
  actions.appendChild(cbButton('🖐️ Skip extra Add',()=>cbMove('refill',{})));
 }
 cbFlights(g,flightSnaps,flightSeats);
 CBG.prevBoard=g;
}
document.getElementById('cbJoin').addEventListener('click',()=>cbMove('join'));
document.getElementById('cbNpc').addEventListener('click',()=>cbMove('join_npc'));
document.getElementById('cbStart').addEventListener('click',()=>cbMove('start'));
document.getElementById('cbHowTo').addEventListener('click',()=>{
 try{
  if(window.Telegram&&Telegram.WebApp&&Telegram.WebApp.openLink)
   Telegram.WebApp.openLink(CB_HOW_TO_PLAY_URL);
  else window.open(CB_HOW_TO_PLAY_URL,'_blank');
 }catch(e){window.open(CB_HOW_TO_PLAY_URL,'_blank');}
});
document.getElementById('cbRematch').addEventListener('click',()=>cbMove('rematch'));
document.addEventListener('click',e=>{
 if(CBG.replaying||!e.target.closest)return;
 const addEl=e.target.closest('[data-add]');
 if(addEl){cbMove('add',{card:parseInt(addEl.getAttribute('data-add'),10)});return;}
 const serveEl=e.target.closest('[data-serve]');
 if(serveEl){cbMove('serve',{card:parseInt(serveEl.getAttribute('data-serve'),10)});return;}
 const slot=e.target.closest('#cbDisplay [data-slot]');
 if(slot&&CBG.board&&CBG.board.turn_stage==='refill'){cbTogglePick(parseInt(slot.getAttribute('data-slot'),10));}
});
cbLoad();
