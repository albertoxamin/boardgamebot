// Tornado Splash Mini App (synced, initData auto-login). Loaded by flip7.html router.

const TS_HOW_TO_PLAY_URL = 'https://youtu.be/7iSZihL0nWw?si=5o_WTg3LRXG2ALzg';
const TSV={user_id:0,chat_id:null,board:null,timer:null,init:'',sel:new Set(),boost:false,prevKey:'',prevAll:null,replaying:false,prevBoard:null,anim:false};
// NPC replay ticks: one NPC turn is a single frame (boat pick, card
// play or wait), so a replay only happens with back-to-back NPCs -
// up to 4 in a 5-racer game, and more when the human has finished
// and the NPCs race on alone. Cap the whole replay at this budget -
// the shared stepper shrinks the per-frame tick to fit (floor
// 300ms). Tune here.
const TS_REPLAY_MAX_MS=5600;
function tsCounts(b){let c={};(b.players||[]).forEach((p,i)=>{c['s:'+i+':hand']=p.hand_count;c['s:'+i+':pos']=p.pos;c['s:'+i+':points']=p.points;});return c;}
function tsLog(s){let e=document.getElementById('tsLog');if(e)e.textContent+=s+'\n';}
function tsApi(path, opts) { return window.apiJson(path, opts); }
// The scanned running-card faces have no printed values, so this mapping of the
// engine's four card types onto four of the five faces is arbitrary (and the
// printed value is shown as a badge on top of the art).
const TS_CARD_ART={s1:'running_1_wide.png',s2:'running_2_wide.png',c1:'running_3_wide.png',c2:'running_4_wide.png'};
function tsCard(c){
 let key=(c.kind==='c'?'c':'s')+c.spaces;
 let src='/assets/tornado/images/tornado_cards/'+(TS_CARD_ART[key]||'running_5_wide.png');
 return '<img src="'+src+'" alt=""><span class="tscardbadge">'+(c.kind==='c'?'🌊':'➡️')+c.spaces+'</span>';
}
// FB-0171: what the card does, shown under it in the hand — the badge
// only says curve/straight + spaces, not what a curve is for.
function tsCardDesc(c){
 let n=c.spaces===1?'1 space':c.spaces+' spaces';
 return c.kind==='c' ? 'Curve · '+n+' — turns at checkpoints' : 'Straight · '+n;
}
// Never-blank loader (FB-0355 Solstis pattern): any load
// failure shows caricamento/riprovo and retries instead of
// leaving a blank panel.
function tsSchedule(){if(TSV.retry)clearTimeout(TSV.retry);TSV.retry=setTimeout(tsLoad, window.retryMs(TSV));}
function tsLoadError(){if(!TSV.board)document.getElementById('tsTurn').textContent='🛥️ Tornado Splash — ⏳ caricamento… riprovo tra pochi secondi.';tsSchedule();}
async function tsLoad(){
 let tg=tgInit();
 let route=String(tg.start||new URLSearchParams(location.search).get('app')||'');
 if(!route.startsWith('tornado')&&document.getElementById('tornado').classList.contains('hidden'))return;
 // Show our own panel even if a stale cached flip7.js router is
 // what loaded, and say we are loading straight away.
 document.getElementById('tornado').classList.remove('hidden');
 let synced=document.getElementById('synced'); if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 try{guideKey='tornado';}catch(e){}
 if(!tg.id){document.getElementById('tsBoard').innerHTML='<div class="table lobby-note">Open as Telegram Mini App via the bot\'s Tornado Splash link.</div>';return;}
 TSV.user_id=tg.id; TSV.init=tg.init;
 if(!TSV.board)document.getElementById('tsTurn').textContent='🛥️ Tornado Splash — ⏳ caricamento…';
 // A failed mygames call must not blank the panel -- fall through
 // to the direct game/create lookup for this chat.
 let mine=[];
 try{let r=await tsApi('/api/tornado/mygames?init_data='+encodeURIComponent(tg.init)); mine=r.games||[];}catch(e){mine=[];}
 let pref=parseInt(tg.start,10)||0; if(!pref && tg.chat_instance) pref=parseInt(tg.chat_instance,10)||0;
 if(tg.start && String(tg.start).startsWith('tornado')) pref=parseInt(String(tg.start).slice(7),10)||pref;
 let appParam=new URLSearchParams(location.search).get('app');
 if(!pref && appParam){let a=String(appParam); pref=parseInt(a.startsWith('tornado')?a.slice(7):a,10)||pref;}
 try{
  let pick=mine.find(g=>g.chat_id===pref);
  if(!pick && pref){let spec=await tsApi('/api/tornado/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
   if(spec.ok) pick={chat_id:pref};}
  if(!pick) pick=mine.find(g=>g.phase!=='game_end'&&g.phase!=='race_end') || mine[0];
  if(pick) await tsSelect(pick.chat_id);
  else if(pref){let cr=await tsApi('/api/tornado/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
   if(cr.game) await tsSelect(cr.game.chat_id); else {tsLog('⛔ '+(cr.error||'create failed'));tsLoadError();}}
  else document.getElementById('tsBoard').innerHTML='<div class="table lobby-note">No Tornado Splash game for you yet — send /tornado in a chat, then open its Mini App link.</div>';
 }catch(e){tsLoadError();}
}
async function tsSelect(chat_id){TSV.chat_id=chat_id; await tsRefresh();
 if(TSV.timer)clearInterval(TSV.timer); TSV.timer=setInterval(tsRefresh,3000);}
async function tsRefresh(){ if(!TSV.chat_id||TSV.replaying)return; // poll must not stomp a replay
 let r; try{r=await tsApi('/api/tornado/game?chat_id='+encodeURIComponent(TSV.chat_id)+'&init_data='+encodeURIComponent(TSV.init));}catch(e){tsLoadError();return;}
 if(r.ok){
  if(JSON.stringify(r.game)===JSON.stringify(TSV.prevBoard))return;
  TSV.board=r.game; tsCleanSel(); try{tsRender();}catch(e){tsLoadError();}
 } else tsLoadError();}
async function tsMove(action,extra){
 if(TSV.replaying)return; // input locked while the NPC turn ticks through
 let body=Object.assign({chat_id:TSV.chat_id,action:action,init_data:TSV.init},extra||{});
 let r=await tsApi('/api/tornado/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 if(r.error)tsLog('⛔ '+r.error);
 if(r.game&&r.npc_replay&&r.npc_replay.length>2){
  // Events log after the replay: the log would spoil the very
  // moves the ticks are showing.
  tsReplay(r.npc_replay,r.game,r.events||[]);return;}
 if(r.events)r.events.forEach(e=>tsLog(e));
 if(r.game){TSV.anim=true; TSV.board=r.game; TSV.sel=new Set(); tsCleanSel(); tsRender();}}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turns; TSV.replaying locks input and suppresses the poll.
function tsReplay(frames,finalBoard,events){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{TSV.board=b;},
  render:()=>{TSV.anim=true; tsRender();},
  maxTotalMs:TS_REPLAY_MAX_MS,
  onStart:()=>{TSV.replaying=true;TSV.sel=new Set();TSV.boost=false;},
  onDone:()=>{TSV.replaying=false;TSV.sel=new Set();tsCleanSel();
   events.forEach(e=>tsLog(e));}});}
function tsCleanSel(){
 let b=TSV.board; if(!b)return;
 let n=(b.my_hand||[]).length;
 [...TSV.sel].forEach(i=>{if(i<0||i>=n)TSV.sel.delete(i);});
 if(!tsMyTurn(b))TSV.sel.clear();
 if(!b.my_boost_available||!tsMyTurn(b))TSV.boost=false;
}
function tsMyTurn(b){
 let cur=b.current_index!=null?b.players[b.current_index]:null;
 // Frames say the NPC is to act (a human may play its seat); the
 // replay locks input until it settles.
 return b.phase==='playing'&&cur&&(cur.user_id===TSV.user_id||cur.npc)&&!TSV.replaying;
}
// Boat flights: a boat marker on each track slides via
// FX.flyTo FLIP from its previous rect when the racer moves
// (the fill bar alone jump-cut on the innerHTML rebuild);
// a picked boat flies from the picker to the racer row, drawn
// hand cards pop. Diff prev vs new board; only own move + NPC
// replay frames (TSV.anim), never load/lobby/poll.
function tsCaptureSrc(){
 return {marks:FX.snap('[data-ts-boatmark]','data-ts-boatmark'),
  boats:FX.snap('#tsActions [data-boat]','data-boat')};
}
function tsFlights(b,src){
 let prev=TSV.prevBoard;
 if(!prev||prev.phase==='lobby'||b.phase==='lobby')return;
 if((prev.players||[]).length!==(b.players||[]).length)return;
 (b.players||[]).forEach((p,i)=>{
  let q=prev.players[i];
  if(p.pos!==q.pos)
   FX.flyTo(document.querySelector('[data-ts-boatmark="'+i+'"]'),
    src.marks[i],650);
  if(p.boat!=null&&q.boat==null){
   let dest=document.querySelector('[data-ts-boatname="'+i+'"]');
   let from=src.boats[p.boat];
   if(dest&&from){let d=dest.getBoundingClientRect();
    FX.flyTo(dest,{rect:{left:from.rect.left+from.rect.width/2-d.width/2,
     top:from.rect.top+from.rect.height/2-d.height/2,
     width:d.width,height:d.height},html:dest.outerHTML});}
  }
 });
 // Cards drawn into my hand pop (only my hand is visible).
 let count=list=>{let m={};(list||[]).forEach(c=>{
  let k=c.kind+':'+c.spaces;m[k]=(m[k]||0)+1;});return m;};
 let before=count(prev.my_hand),seen={};
 (b.my_hand||[]).forEach(c=>{
  let k=c.kind+':'+c.spaces;seen[k]=(seen[k]||0)+1;
  if(seen[k]<=(before[k]||0))return;
  let el=document.querySelectorAll('[data-ts-card="'+k+'"]')[seen[k]-1];
  if(el)el.classList.add('ts-anim-pop');
 });
}
function tsRender(){
 let b=TSV.board; if(!b)return;
 let flightSrc=TSV.anim?tsCaptureSrc():null;
 let old=TSV.prevAll,oldCounts=old&&old.counts||{};
 let me=b.my_index!=null?b.players[b.my_index]:null;
 let cur=b.current_index!=null?b.players[b.current_index]:null;
 let myTurn=tsMyTurn(b);
 let picker=b.picker_index!=null?b.players[b.picker_index]:null;
 let canPick=me&&picker&&picker.user_id===TSV.user_id&&!TSV.replaying;
 let sel=[...TSV.sel];
 let total=sel.reduce((a,i)=>a+((b.my_hand[i]||{}).spaces||0),0);
 let cap=(b.my_max_move||3)+(TSV.boost?1:0);
 let crossing=me&&b.course.checkpoints.find(cp=>me.pos<=cp.space&&cp.space<me.pos+total);
 let warning='';
 if(total>cap)warning='Over the limit by '+(total-cap)+'. Remove a card'+
  (b.my_boost_available&&!TSV.boost&&total===cap+1?' or use Boost.':'.');
 else if(crossing&&!sel.some(i=>b.my_hand[i].kind==='c'))
  warning='Include a curve to pass checkpoint '+crossing.space+', or discard and wait.';
 let spect=b.is_player===false;
 let specBar=spect?'<div class="lobby-note">👁 Spectating — view only (join in Telegram to play)</div>':'';
 // ---- turn line ----
 let turn=document.getElementById('tsTurn');
 turn.classList.toggle('can-act',!!(canPick||myTurn));
 if(TSV.replaying){
  let actor=b.phase==='picking'&&b.picker_index!=null?b.players[b.picker_index]:cur;
  turn.textContent='🤖 '+((actor&&actor.npc)?actor.name:'NPC')+' is playing… tap to skip';
 } else if(b.phase==='lobby') turn.textContent='Lobby · '+b.players.length+'/'+b.max_players+' racers'+
  (b.players.length<2?' — invite a friend'+(b.can_add_npc?' or add an NPC':''):' — ready to race');
 else if(b.phase==='picking'){
  turn.textContent=canPick?'Your pick · Choose a boat':(picker?picker.name+' is picking a boat':'Boat selection');
 } else if(b.phase==='playing'){
  turn.textContent=(myTurn?'👉 Your turn':'👉 '+(cur?cur.name:'?')+"'s turn")
   +' · round '+b.round+(b.gp?' · race '+b.race_number+'/'+b.total_races:'');
 } else if(b.phase==='race_end'){
  turn.textContent=b.gp?'🏁 Race '+b.race_number+' done':'🏁 Race over!';
 } else if(b.phase==='game_end'){
  let wn=(b.winners||[]).map(u=>{let p=b.players.find(x=>x.user_id===u);return p?p.name:'?';}).join(' & ');
  turn.textContent='🏆 Grand Prix over — '+wn;
 } else turn.textContent='';
 // ---- track + racers ----
 let order=b.phase==='playing'?b.rank_order:b.players.map((_,i)=>i);
 let rows=order.map(i=>{
  let p=b.players[i];
  let pct=Math.min(100,Math.round(100*p.pos/b.course.length));
  let cps=b.course.checkpoints.map(cp=>'<span class="tscp" style="left:'+Math.round(100*cp.space/b.course.length)+'%"></span>').join('');
  let cls='tsracer'+(i===b.current_index&&b.phase==='playing'?' current':'')+(i===b.my_index?' me':'');
  let right=(p.finished?'🏁 '+p.finish_rank+'/'+b.players.length:'')+(b.gp?' · <span data-fx-count="s:'+i+':points">'+p.points+'</span> pts':'')+' · 🃏<span data-fx-count="s:'+i+':hand">'+p.hand_count+'</span>';
  return '<div class="'+cls+'" data-ts-racer="'+i+'"><div class="tsrhead"><span>'+escapeHtml(p.name)+(p.npc?' 🤖':'')+(p.boost_used?'':' ⚡')+'</span><span>'+right+'</span></div>'
   +'<div class="tstrack"><div class="tsfill" style="width:'+pct+'%"></div>'+cps
   +'<span class="tsboatmark" data-ts-boatmark="'+i+'" style="left:'+pct+'%">🛥️</span></div>'
   +'<div class="small"><span data-ts-boatname="'+i+'">'+(p.boat_name||'no boat yet')+'</span> · space <span data-fx-count="s:'+i+':pos">'+p.pos+'</span>/'+b.course.length+' · checkpoints '+b.course.checkpoints.map(c=>c.space+c.dir[0]).join(' ')+'</div></div>';
 }).join('');
 let head='<div class="tsbar"><b>🌊 '+escapeHtml(b.course.name)+'</b> <span class="small">'+b.course.length+' spaces</span></div>';
 document.getElementById('tsBoard').innerHTML=specBar+head+rows;
 // ---- hand ----
 let handHtml='';
 if(b.phase==='playing'&&me){
  handHtml='<div class="tshand">'+(b.my_hand.length?b.my_hand.map((c,i)=>
   '<button class="tscardwrap" data-i="'+i+'" aria-pressed="'+TSV.sel.has(i)+'"'+(myTurn?'':' disabled')+'>'+
   '<span class="tscard'+(TSV.sel.has(i)?' sel':'')+'" data-ts-card="'+c.kind+':'+c.spaces+'">'+tsCard(c)+'</span>'+
   '<span class="tscarddesc">'+tsCardDesc(c)+'</span></button>').join(''):'<span class="small">Empty hand</span>')+'</div>'
   +(myTurn?'<div class="tsselection" role="status">'+total+' / '+cap+' spaces · '+
    (warning?'<strong>'+warning+'</strong>':total?'Move to space '+Math.min(me.pos+total,b.course.length):'Select cards or wait')+'</div>':'');
 }
 document.getElementById('tsHand').innerHTML=handHtml;
 // ---- boat picker ----
 let pickHtml='';
 if(b.phase==='picking'){
  let taken=new Set(b.players.filter(p=>p.boat!=null).map(p=>p.boat));
  pickHtml='<div class="tsboats">'+b.boats.map(x=>{
   let dis=taken.has(x.index)||!canPick;
   return '<button class="tsboat'+(taken.has(x.index)?' taken':'')+'" data-boat="'+x.index+'"'+(dis?' disabled':'')+'>'
    +'<img class="tsboatimg" src="/assets/tornado/images/tornado_cards/number_'+(x.index+1)+'.png" alt="">'
    +x.name
    +'<span class="small">Speed '+x.speed+' · Handling '+x.handling+'</span><span class="small">Weight '+x.weight+'</span></button>';
  }).join('')+'</div>';
 }
 document.getElementById('tsActions').innerHTML=pickHtml;
 // ---- buttons ----
 let $=id=>document.getElementById(id);
 $('tsJoin').classList.toggle('hidden',!(b.phase==='lobby'&&!b.is_player));
 // FB-0168: add an NPC from the Mini App lobby, like the chat lobby does.
 $('tsNpc').classList.toggle('hidden',!(b.phase==='lobby'&&b.is_player&&b.can_add_npc));
 $('tsStart').classList.toggle('hidden',!(b.phase==='lobby'&&b.is_player));
 $('tsStart').disabled=b.players.length<2;
 $('tsHowTo').classList.toggle('hidden', b.phase !== 'lobby');
 $('tsGp').classList.toggle('hidden',!(b.phase==='lobby'&&b.is_player&&b.players.length>=2));
 $('tsAuto').classList.toggle('hidden',!(b.phase==='picking'&&b.is_player&&!TSV.replaying));
 $('tsPlay').classList.toggle('hidden',!(myTurn&&b.is_player));
 $('tsPlay').disabled=!total||sel.length>cap||!!warning;
 $('tsPlay').textContent='🛥️ Play '+sel.length+' card'+(sel.length===1?'':'s')+' ('+total+')';
 $('tsBoost').classList.toggle('hidden',!(myTurn&&b.is_player&&b.my_boost_available));
 $('tsBoost').textContent=TSV.boost?'⚡ Boost on':'⚡ Boost +1';
 $('tsBoost').setAttribute('aria-pressed',String(TSV.boost));
 $('tsWait').classList.toggle('hidden',!(myTurn&&b.is_player));
 $('tsDiscard').classList.toggle('hidden',!(myTurn&&b.is_player&&sel.length>0));
 $('tsDiscard').textContent='🗑 Discard '+sel.length+' & wait';
 $('tsNext').classList.toggle('hidden',!(b.phase==='race_end'&&b.gp&&b.is_player&&!TSV.replaying));
 $('tsRematch').classList.toggle('hidden',!((b.phase==='game_end'||(b.phase==='race_end'&&!b.gp))&&!TSV.replaying));
 // ---- taps ----
 if(myTurn&&me){
  document.querySelectorAll('#tsHand .tscardwrap').forEach(el=>el.addEventListener('click',()=>{
   let i=parseInt(el.dataset.i); if(TSV.sel.has(i))TSV.sel.delete(i); else TSV.sel.add(i); tsRender();}));
 }
  if(b.phase==='picking'){
   document.querySelectorAll('#tsActions .tsboat').forEach(el=>el.addEventListener('click',()=>{
    if(el.disabled)return; tsMove('pick',{boat:parseInt(el.dataset.boat)});}));
  }
  if(old)FX.bump(document.getElementById('tsBoard'),'data-fx-count',oldCounts,tsCounts(b));
  TSV.prevAll={counts:tsCounts(b)};
  if(flightSrc)tsFlights(b,flightSrc);
  TSV.prevBoard=b;
  TSV.anim=false;
}
document.getElementById('tsJoin').addEventListener('click',()=>tsMove('join'));
document.getElementById('tsNpc').addEventListener('click',()=>tsMove('join_npc'));
document.getElementById('tsStart').addEventListener('click',()=>tsMove('start',{gp:false}));
document.getElementById('tsHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(TS_HOW_TO_PLAY_URL);
    else window.open(TS_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(TS_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('tsGp').addEventListener('click',()=>tsMove('start',{gp:true}));
document.getElementById('tsAuto').addEventListener('click',()=>tsMove('auto'));
document.getElementById('tsPlay').addEventListener('click',()=>tsMove('play',{cards:[...TSV.sel],boost:TSV.boost}));
document.getElementById('tsBoost').addEventListener('click',()=>{TSV.boost=!TSV.boost; tsRender();});
document.getElementById('tsWait').addEventListener('click',()=>tsMove('wait'));
document.getElementById('tsDiscard').addEventListener('click',()=>tsMove('wait',{discard:[...TSV.sel]}));
document.getElementById('tsNext').addEventListener('click',()=>tsMove('next'));
document.getElementById('tsRematch').addEventListener('click',()=>tsMove('rematch'));
// Self-start even if a stale router hid the panel; the
// route guard in tsLoad keeps other games from loading. Router selected Tornado Splash mode.
tsLoad(); // guard inside: route/panel decides
