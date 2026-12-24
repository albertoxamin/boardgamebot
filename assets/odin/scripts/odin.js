// Odin Mini App (synced, initData auto-login). Loaded by flip7.html router.

const ODIN_HOW_TO_PLAY_URL = 'https://youtu.be/c4Mufd5xY3Q?si=KmjD-GRMoGB2_Wve';
const OD={user_id:0,chat_id:null,board:null,timer:null,init:'',selected:[],pickupSel:null,prevTable:[],prevHand:[],prev:null,flyCards:null,replaying:false};
// NPC replay ticks: one NPC answering is ~2-3 frames (flat 700ms
// ticks), but back-to-back NPCs at a 6-player table run a median ~7
// frames and past 14 (respond + pickup each, a hand can end and the
// next be dealt mid-chain). Cap the whole replay at this budget -
// the shared stepper shrinks the per-frame tick to fit (floor
// 300ms), keeping every card visible. Tune here.
const OD_REPLAY_MAX_MS=5600;
function odCounts(b){let c={};(b.players||[]).forEach((p,i)=>{c['o:'+i+':score']=p.score;c['o:'+i+':hand']=p.hand_count;});return c;}
function odOldRects(){let cards={},seats={},table=null;
 document.querySelectorAll('#odHand .ocard[data-rank][data-suit],#odBoard .ocard[data-rank][data-suit]').forEach(el=>{cards[el.dataset.rank+el.dataset.suit]={rect:el.getBoundingClientRect(),html:el.outerHTML};});
 let t=document.querySelector('#odBoard .odtable .ocard');if(t)table=t.getBoundingClientRect();
 document.querySelectorAll('#odBoard .seat[data-seat]').forEach(el=>seats[el.dataset.seat]=el.getBoundingClientRect());
 return {cards:cards,seats:seats,table:table};}
// BGA sprite: 10 cols x 6 rows (sheet 1813x2048, cell ~181x341); cols 1-9, rows = colours in order below. Col 9: empty except [9,5] Grumpy Goat bonus (unused).
const OD_SUIT_ORDER={blue:0,red:1,pink:2,green:3,black:4,orange:5};
function odLog(s){let e=document.getElementById('odLog');if(e)e.textContent+=s+'\n';}
function odCard(c,selected,extra,big){
 let col=c.rank-1, row=OD_SUIT_ORDER[c.suit]||0, w=big?72:58, h=big?135:109;
 return '<div class="ocard'+(big?' big':'')+(selected?' sel':'')+(extra?' '+extra:'')
  +'" data-suit="'+c.suit+'" data-rank="'+c.rank+'" title="'+c.rank+' '+c.suit+'" style="background-position:-'+(col*w)+'px -'+(row*h)+'px"></div>';}
function odNew(prev,keys){let pool=[...prev],out=new Set();keys.forEach((k,i)=>{let j=pool.indexOf(k);if(j>=0)pool.splice(j,1);else out.add(i);});return out;}
function odSetValue(cards){return parseInt(cards.map(c=>c.rank).sort((a,b)=>b-a).join(''),10);}
function odMono(cards){return cards.length>0&&(cards.every(c=>c.suit===cards[0].suit)||cards.every(c=>c.rank===cards[0].rank));}
function odApi(path, opts) { return window.apiJson(path, opts); }
function odSchedule(){
 if(OD.retry)clearTimeout(OD.retry);
 OD.retry=setTimeout(odLoad, window.retryMs(OD));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries.
function odLoadError(){
 if(!OD.board)document.getElementById('odTurn').textContent=
  '🛡️ Odin — ⏳ caricamento… riprovo tra pochi secondi.';
 odSchedule();
}
async function odLoad(){
 let tg=tgInit();
 let route=String(tg.start||new URLSearchParams(location.search).get('app')||'');
 if(!route.startsWith('odin')&&
     document.getElementById('odin').classList.contains('hidden'))return;
 // Never-blank loader: show our own panel even if a stale cached
 // flip7.js router loaded, and say we are loading straight away.
 document.getElementById('odin').classList.remove('hidden');
 let synced=document.getElementById('synced');
 if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 try{guideKey='odin';}catch(e){}
 if(!tg.id){document.getElementById('odBoard').innerHTML='<div class="table lobby-note">Open as Telegram Mini App via the bot\'s Odin link.</div>';return;}
 OD.user_id=tg.id; OD.init=tg.init;
 if(!OD.board)document.getElementById('odTurn').textContent=
  '🛡️ Odin — ⏳ caricamento…';
 let pref=parseInt(tg.start,10)||0; if(!pref && tg.chat_instance) pref=parseInt(tg.chat_instance,10)||0;
 if(tg.start && String(tg.start).startsWith('odin')) pref=parseInt(String(tg.start).slice(4),10)||pref;
 if(!pref){let qp=new URLSearchParams(location.search);
  pref=parseInt(String(qp.get('app')||'').replace(/^odin/,''),10)||parseInt(qp.get('chat_id'),10)||0;}
 // A failed mygames call must not blank the panel -- fall through
 // to the direct game/create lookup for this chat.
 let mine=[];
 try{
  let r=await odApi('/api/odin/mygames?init_data='+encodeURIComponent(tg.init));
  mine=r.games||[];
 }catch(e){mine=[];}
 let pick=mine.find(g=>g.chat_id===pref);
 try{
 if(!pick && pref){ // spectate the chat's game if one exists
  let spec=await odApi('/api/odin/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
  if(spec.ok) pick={chat_id:pref};}
 if(!pick) pick=mine.find(g=>g.phase!=='game_end') || mine[0];
 if(pick) await odSelect(pick.chat_id);
 else if(pref){let cr=await odApi('/api/odin/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
  if(cr.game) await odSelect(cr.game.chat_id);
  else{odLog('⛔ '+(cr.error||'create failed'));odLoadError();}}
 else document.getElementById('odBoard').innerHTML='<div class="table lobby-note">No Odin game for you yet — send /odin in a chat, then open its Mini App link.</div>';
 }catch(e){odLoadError();}
}
async function odSelect(chat_id){if(!chat_id){odLoadError();return;} OD.chat_id=chat_id; await odRefresh();
 if(OD.timer)clearInterval(OD.timer); OD.timer=setInterval(odRefresh,3000);}
async function odRefresh(){ if(!OD.chat_id||OD.replaying)return; // poll must not stomp a replay
 let r;
 try{r=await odApi('/api/odin/game?chat_id='+encodeURIComponent(OD.chat_id)+'&init_data='+encodeURIComponent(OD.init));}
 catch(e){odLoadError();return;}
 if(r.ok&&r.game){OD.board=r.game; try{odRender();}catch(e){odLoadError();}}
 else odLoadError();}
async function odMove(action,extra){
 if(OD.replaying)return; // input locked while the NPC turn ticks through
 let body=Object.assign({chat_id:OD.chat_id,action:action,init_data:OD.init},extra||{});
 let r=await odApi('/api/odin/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 if(r.error){odLog('⛔ '+r.error);OD.flyCards=null;}
 if(r.game&&r.npc_replay&&r.npc_replay.length>2){
  // Events log after the replay: the log would spoil the very plays
  // and pickups the ticks are showing.
  odReplay(r.npc_replay,r.game,r.events||[]);return;}
 if(r.events)r.events.forEach(e=>odLog(e));
 if(r.game){OD.board=r.game; OD.selected=[]; OD.pickupSel=null; odRender();}}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; OD.replaying locks input and suppresses the poll.
function odReplay(frames,finalBoard,events){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{OD.board=b;},
  render:odRender,
  maxTotalMs:OD_REPLAY_MAX_MS,
  onStart:()=>{OD.replaying=true;OD.selected=[];OD.pickupSel=null;},
  onDone:()=>{OD.replaying=false;OD.selected=[];OD.pickupSel=null;
   (events||[]).forEach(e=>odLog(e));}});}
function odRender(){let b=OD.board; if(!b)return;
 if(tableLobby('od',OD,2,6,odMove))return;
 let old=OD.prev,oldCounts=old&&old.counts||{},rects=odOldRects();
 OD.spectating=b.is_player===false&&(OD.replaying||(!((b.players[b.current_index]||{}).npc)&&!((b.players[b.pickup_player]||{}).npc)));
 let tableKeys=(b.table||[]).map(c=>c.rank+c.suit), newTable=odNew(OD.prevTable,tableKeys); OD.prevTable=tableKeys;
 let tableHtml=b.table&&b.table.length
  ? '<div class="odtable">'+b.table.map((c,i)=>odCard(c,false,newTable.has(i)?'card-in':'',true)).join('')
    +'<div class="vstack"><span class="odvalue">'+b.table_value+'</span><span class="small">'+(b.phase==='pickup'?'previous set':'to beat')+'</span></div></div>'
  : '<div class="small">Table empty — leader plays 1 card'+(b.phase==='playing'?'':'')+'</div>';
 let pendingHtml=(b.pending_play&&b.pending_play.length)
  ? '<div class="small">Just played:</div><div class="pile">'+b.pending_play.map(c=>odCard(c,false,'',true)).join('')+'</div>' : '';
 let seats='<div class="seats reg-row">'+b.players.map((p,i)=>{
   let isTurn=(b.phase==='playing'&&i===b.current_index)||(b.phase==='pickup'&&i===b.pickup_player);
   let backs='<div class="handbacks">'+Array.from({length:Math.min(p.hand_count,10)},()=>'<img class="ocard" src="/assets/shared/images/cards/odin_back.svg" alt="hand">').join('')+'</div>';
    return '<div class="seat'+(isTurn?' current':'')+'" data-seat="'+i+'"><div class="seat-head"><span><span class="avatar">'+escapeHtml(p.name.slice(0,1).toUpperCase())+'</span>'+escapeHtml(p.name)+'</span><span class="score"><span data-fx-count="o:'+i+':score">'+p.score+'</span> · <span data-fx-count="o:'+i+':hand">'+p.hand_count+'</span>🃏</span></div>'+backs
    +(isTurn?'<div class="small"><b>▶ Turn</b></div>':'')+'</div>';}).join('')+'</div>';
 document.getElementById('odBoard').innerHTML='<div class="table" style="position:relative">'+(OD.spectating?'<div class="lobby-note">👁 Spectating — view only (join in Telegram to play)</div>':'')+tableHtml+pendingHtml+seats+'</div>';
 // My hand (only mine, private), sorted by suit then rank for grouping sets
 let hand=[...(b.my_hand||[])].sort((x,y)=>((OD_SUIT_ORDER[x.suit]??99)-(OD_SUIT_ORDER[y.suit]??99))||(x.rank-y.rank));
 OD.handSorted=hand;
 let handKeys=hand.map(c=>c.rank+c.suit), newHand=odNew(OD.prevHand,handKeys); OD.prevHand=handKeys;
 OD.selected=OD.selected.filter(k=>handKeys.includes(k)); // prune stale picks (hand changed)
 let mh=document.getElementById('odHand');
 mh.innerHTML=OD.spectating?'<div class="small">👁 Spectating — hands are private</div>'
  : '<b>My hand ('+hand.length+')</b><div class="pile">'
  + hand.map((c,i)=>odCard(c,OD.selected.includes(c.rank+c.suit),newHand.has(i)?'card-in':'')).join('') + '</div>';
 mh.querySelectorAll('.ocard').forEach(el=>el.addEventListener('click',()=>{
   if(OD.replaying||b.phase!=='playing')return;
   let k=el.dataset.rank+el.dataset.suit;
   if(OD.selected.includes(k)) OD.selected=OD.selected.filter(x=>x!==k); else OD.selected.push(k); odRenderHandOnly();}));
 odPreview();
 let cur=b.players[b.current_index];
 // Frames say the NPC is to act (a human may play its seat); the
 // replay locks input until it settles.
 let myTurn=(b.phase==='playing'&&cur&&(cur.user_id===OD.user_id||cur.npc)&&!OD.replaying);
 let myPickup=(b.phase==='pickup'&&b.pickup_player!==null&&b.players[b.pickup_player]&&(b.players[b.pickup_player].user_id===OD.user_id||b.players[b.pickup_player].npc)&&!OD.replaying);
 document.getElementById('odPlay').classList.toggle('hidden',!myTurn);
 document.getElementById('odPass').classList.toggle('hidden',!(myTurn&&b.table&&b.table.length));
 const pickup=document.getElementById('odPickup');
 pickup.classList.toggle('hidden',!myPickup);
 document.getElementById('odRematch').classList.toggle('hidden',!(b.phase==='game_end'&&!OD.replaying));
 // Pickup selection: table set cards are tappable only for the picker
 let tb=document.getElementById('odBoard');
 if(!myPickup||!b.table.some(c=>c.rank===OD.pickupSel?.rank&&c.suit===OD.pickupSel.suit))OD.pickupSel=null;
 const options=tb.querySelectorAll('.odtable .ocard');
 function showPickup(){
   const card=OD.pickupSel;
   pickup.disabled=!card;
   pickup.textContent=card?'Take '+card.rank+' '+card.suit:'Select a card above';
   options.forEach(el=>el.classList.toggle('sel',!!card&&el.dataset.suit===card.suit&&+el.dataset.rank===card.rank));
 }
 showPickup();
 if(myPickup)options.forEach(el=>el.addEventListener('click',()=>{
   OD.pickupSel={suit:el.dataset.suit,rank:parseInt(el.dataset.rank)};
   showPickup();}));
 let t=document.getElementById('odTurn'),ab=document.getElementById('odActions'); ab.innerHTML='';
 if(OD.replaying){let actor=b.players[b.phase==='pickup'?b.pickup_player:b.current_index];
  t.textContent=((actor&&actor.npc)?actor.name:'🤖 NPC')+' is playing… tap to skip';}
 else if(b.phase==='playing') t.textContent=myTurn?(b.table.length?
   'Beat '+b.table_value+' with '+b.table.length+' or '+(b.table.length+1)+' cards, or pass':
   'Lead one card'+(hand.length>1&&odMono(hand)?' or your whole hand':'')):'👉 '+cur.name+"'s turn";
 else if(b.phase==='pickup') t.textContent=myPickup? '✋ You played - tap 1 card from the previous set to take' : '✋ '+b.players[b.pickup_player].name+' is taking a card';
 else if(b.phase==='game_end') t.textContent='🏆 '+b.winners.map(i=>b.players[i].name).join(' & ')+' reached 0!';
  else t.textContent='';
  let fresh=odCounts(b);
  if(old){
   FX.bump(document.getElementById('odBoard'),'data-fx-count',oldCounts,fresh);
   (OD.flyCards||[]).forEach(k=>{let snap=rects.cards[k],el=document.querySelector('#odBoard .ocard[data-rank="'+k[0]+'"][data-suit="'+k.slice(1)+'"]');
    if(snap&&el)FX.tile(snap.html,snap.rect,el.getBoundingClientRect(),.4);});
   if(old.phase==='pickup'&&b.phase==='playing'&&b.current_index!=null){let seat=document.querySelector('#odBoard .seat[data-seat="'+b.current_index+'"]');
    if(seat&&rects.table)FX.fly('/assets/shared/images/cards/odin_back.svg',rects.table,seat.getBoundingClientRect(),.3);}
  }
  OD.prev={counts:fresh,phase:b.phase}; OD.flyCards=null;
}
function odPreview(){
 let b=OD.board, pv=document.getElementById('odPreview'), pb=document.getElementById('odPlay');
 if(!b||!OD.selected.length){pv.style.display='none';pv.innerHTML=''; if(pb)pb.disabled=true; return;}
 let cards=(OD.handSorted||[]).filter(c=>OD.selected.includes(c.rank+c.suit));
 if(!cards.length){pv.style.display='none';pv.innerHTML=''; if(pb)pb.disabled=true; return;}
 let hand=OD.handSorted||[], val=odSetValue(cards), lines=[], ok=true;
 if(!b.table||!b.table.length){
   if(cards.length===1) lines.push('🃏 Lead with '+val);
   else if(cards.length===hand.length&&odMono(hand)) lines.push('🃏 Lead all ('+cards.length+') - goes out, hand ends');
   else {ok=false; lines.push('⛔ Lead must be 1 card'+(odMono(hand)?' or all '+hand.length+' (single colour/number)':''));}
 } else {
   if(cards.length!==b.table.length&&cards.length!==b.table.length+1){ok=false; lines.push('⛔ Play '+b.table.length+' or '+(b.table.length+1)+' cards');}
   if(cards.length>=2&&!odMono(cards)){ok=false; lines.push('⛔ A set of 2+ must share a colour or a number');}
   if(val<=b.table_value){ok=false; lines.push('⛔ Must beat '+b.table_value+' (yours: '+val+')');}
   if(ok) lines.push('⚔️ Set value '+val+' beats '+b.table_value);
 }
 if(ok){
   if(cards.length===hand.length) lines.push('🏁 Goes out! Hand ends - no pickup, scores now');
   else if(!b.table||!b.table.length) lines.push('Lead: no pickup');
   else lines.push('Then take 1 card from the previous set');
 }
 pv.innerHTML='<b>Preview:</b><div class="vstack">'+lines.map(l=>'<span>'+l+'</span>').join('')+'</div>';
 pv.style.display='block';
 if(pb)pb.disabled=!ok;}
function odRenderHandOnly(){
 document.querySelectorAll('#odHand .ocard').forEach(el=>el.classList.toggle('sel',OD.selected.includes(el.dataset.rank+el.dataset.suit)));
 odPreview();}
document.getElementById('odPlay').addEventListener('click',()=>{
 let cards=(OD.handSorted||[]).filter(c=>OD.selected.includes(c.rank+c.suit));
  if(!cards.length){odLog('Select a card first');return;}
  OD.flyCards=cards.map(c=>c.rank+c.suit); odMove('play',{cards:cards});});
document.getElementById('odPass').addEventListener('click',()=>odMove('pass'));
document.getElementById('odStart').addEventListener('click',()=>odMove('start'));
document.getElementById('odHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(ODIN_HOW_TO_PLAY_URL);
    else window.open(ODIN_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(ODIN_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('odRematch').addEventListener('click',()=>odMove('rematch'));
document.getElementById('odPickup').addEventListener('click',()=>{
 if(!OD.pickupSel){odLog('Tap 1 card from the previous set first');return;}
 odMove('pickup',{card:OD.pickupSel});});
// Unconditional: odLoad's route guard decides, so a stale cached
// router that left the panel hidden can't stop the loader.
odLoad();
