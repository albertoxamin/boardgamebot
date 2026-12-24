// Regicide Mini App (synced, initData auto-login). Loaded by flip7.html router.

const RG_HOW_TO_PLAY_URL = 'https://youtu.be/l2MhBVsfxr0?si=KjuojBZisaPyrAoT';
const RG={user_id:0,chat_id:null,board:null,timer:null,init:'',selected:[],prevPlayed:[],prevHand:[],prevEnemyKey:'',prevDamage:0,prevCounts:{},prevAll:null,replaying:false};
// NPC replay ticks: one NPC turn is ~3 frames (play, then discard to
// cover the attack; flat 700ms ticks), but co-op chains run longer -
// a kill keeps the same NPC going, a Jester can hand straight to
// another NPC, and 3 back-to-back NPCs run a median ~7 frames, past
// 10. Cap the whole replay at this budget - the shared stepper
// shrinks the per-frame tick to fit (floor 300ms), keeping every
// card visible. Tune here.
const RG_REPLAY_MAX_MS=5600;
function rgHp(b){let e=b.enemy,max=e?(e.rank==='K'?40:e.rank==='Q'?30:20):0;return max-(b.enemy_damage||0);}
function rgCounts(b){let c={'g:castle':(b.castle||[]).length,'g:tavern':b.tavern_count,'g:discard':b.discard_count,'g:kills':b.kills,'g:hp':rgHp(b)};
 (b.players||[]).forEach((p,i)=>{c['r:'+i+':hand']=p.hand_count;});return c;}
const SUIT_COLOR={'♥':'#dc2626','♦':'#dc2626','♠':'#111827','♣':'#111827'};
function rgLog(s){let e=document.getElementById('rgLog');if(e)e.textContent+=s+'\n';}
const RG_COL={Jester:0,A:1,'2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,J:11,Q:12,K:13};
const RG_ROW={'♠':0,'♥':1,'♣':2,'♦':3};
function rgSprite(c,big,extra){
 let col=RG_COL[c.rank]||0, row=c.rank==='Jester'?0:(RG_ROW[c.suit]||0);
 let w=big?72:48, h=big?101:67;
 return '<div class="rcimg'+(big?' big':'')+(extra?' '+extra:'')+'" data-suit="'+c.suit+'" data-rank="'+c.rank+'" title="'+escapeHtml(c.rank+c.suit)+'" style="background-position:-'+(col*w)+'px -'+(row*h)+'px"></div>';}
function rgCard(c,selected,extra){
 return rgSprite(c,false,((extra?extra+' ':'')+(selected?'sel':''))||undefined);}
function rgNew(prev,keys){let pool=[...prev],out=new Set();keys.forEach((k,i)=>{let j=pool.indexOf(k);if(j>=0)pool.splice(j,1);else out.add(i);});return out;}
function rgApi(path, opts) { return window.apiJson(path, opts); }
async function rgLoad(){
 let tg=tgInit();
 const route=String(tg.start||new URLSearchParams(location.search).get('app')||'');
 if(!route.startsWith('regicide')&&document.getElementById('regicide').classList.contains('hidden'))return;
 // Never-blank loader (Solstis FB-0355 pattern): show our own panel
 // even if a stale cached flip7.js router is what loaded, and say we
 // are loading straight away.
 document.getElementById('regicide').classList.remove('hidden');
 const synced=document.getElementById('synced');
 if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 try{guideKey='regicide';}catch(e){}
 if(!tg.id){document.getElementById('rgBoard').innerHTML='<div class="table lobby-note">Open as Telegram Mini App via the bot\'s Regicide link.</div>';return;}
 RG.user_id=tg.id; RG.init=tg.init;
 if(!RG.board)document.getElementById('rgTurn').textContent='⚔️ Regicide — ⏳ caricamento…';
 let pref=parseInt(tg.start,10)||0; if(!pref && tg.chat_instance) pref=parseInt(tg.chat_instance,10)||0;
 if(tg.start && String(tg.start).startsWith('regicide')) pref=parseInt(String(tg.start).slice(8),10)||pref;
 // A failed mygames call must not blank the panel -- fall through to
 // the direct game/create lookup for this chat.
 let mine=[];
 try{const r=await rgApi('/api/regicide/mygames?init_data='+encodeURIComponent(tg.init));mine=r.games||[];}
 catch(e){mine=[];}
 try{
  let pick=mine.find(g=>g.chat_id===pref);
  if(!pick && pref){ // spectate the chat's game if one exists
   let spec=await rgApi('/api/regicide/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
   if(spec.ok) pick={chat_id:pref};}
  if(!pick) pick=mine.find(g=>!['won','lost'].includes(g.phase)) || mine[0];
  if(pick)await rgSelect(pick.chat_id);
  else if(pref){let cr=await rgApi('/api/regicide/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
   if(cr.game)await rgSelect(cr.game.chat_id);
   else{rgLog('⛔ '+(cr.error||'create failed'));rgLoadError();}}
  else{document.getElementById('rgTurn').textContent='';
   document.getElementById('rgBoard').innerHTML='<div class="table lobby-note">No Regicide game for you yet — send /regicide in a chat, then open its Mini App link.</div>';}
 }catch(e){rgLoadError();}
}
function rgSchedule(){
 if(RG.retry)clearTimeout(RG.retry);
 RG.retry=setTimeout(rgLoad, window.retryMs(RG));
}
// Any load failure shows a message and retries, never a blank panel.
function rgLoadError(){
 if(!RG.board)document.getElementById('rgTurn').textContent='⚔️ Regicide — ⏳ caricamento… riprovo tra pochi secondi.';
 rgSchedule();
}
async function rgSelect(chat_id){RG.chat_id=chat_id; await rgRefresh();
 if(RG.timer)clearInterval(RG.timer); RG.timer=setInterval(rgRefresh,3000);}
async function rgRefresh(){ if(!RG.chat_id||RG.replaying)return; // poll must not stomp a replay
 let r;
 try{r=await rgApi('/api/regicide/game?chat_id='+encodeURIComponent(RG.chat_id)+'&init_data='+encodeURIComponent(RG.init));}
 catch(e){rgLoadError();return;}
 if(r.ok){RG.board=r.game; try{rgRender();}catch(e){rgLoadError();}}
 else rgLoadError();}
async function rgMove(action,extra){
 if(RG.replaying)return; // input locked while the NPC turn ticks through
 let body=Object.assign({chat_id:RG.chat_id,action:action,init_data:RG.init},extra||{});
 let r=await rgApi('/api/regicide/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 if(r.error)rgLog('⛔ '+r.error);
 if(r.game&&r.npc_replay&&r.npc_replay.length>2){
  // Events log after the replay: the log would spoil the very plays,
  // discards and Jester choices the ticks are showing.
  rgReplay(r.npc_replay,r.game,r.events||[]);return;}
 if(r.events)r.events.forEach(e=>rgLog(e));
 if(r.game){RG.board=r.game; RG.selected=[]; rgRender();}}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; RG.replaying locks input and suppresses the poll.
function rgReplay(frames,finalBoard,events){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{RG.board=b;},
  render:rgRender,
  maxTotalMs:RG_REPLAY_MAX_MS,
  onStart:()=>{RG.replaying=true;RG.selected=[];},
  onDone:()=>{RG.replaying=false;RG.selected=[];
   (events||[]).forEach(e=>rgLog(e));}});}
function rgRender(){let b=RG.board; if(!b)return;
 if(tableLobby('rg',RG,2,4,rgMove))return;
 let old=RG.prevAll,oldCounts=old&&old.counts||{};
 RG.spectating=b.is_player===false&&(RG.replaying||!((b.players[b.current_index]||{}).npc));
 let e=b.enemy, atk=e?(e.rank==='K'?20:e.rank==='Q'?15:10):0, hp=e?(e.rank==='K'?40:e.rank==='Q'?30:20):0;
 let enemyKey=e?e.rank+e.suit:'';
 let enemyAnim=enemyKey!==RG.prevEnemyKey?'card-in':(e&&b.enemy_damage>RG.prevDamage?'hit-shake':'');
 let head=e? '<div class="deckpile" style="justify-content:flex-start;align-items:flex-start">'+rgSprite(e,true,enemyAnim)+'<div class="vstack" style="font-size:18px"><b>'+e.rank+e.suit+'</b><span>⚔️ '+b.effective_attack+'</span><span>❤️ <span data-fx-count="g:hp">'+(hp-b.enemy_damage)+'</span></span></div></div>'
  : (b.phase==='won'?'<div class="lobby-note">🏆 Team wins!</div>':b.phase==='lost'?'<div class="lobby-note">💀 Team loses.</div>':'');
  let castleBack='<div class="castle-tr"><div class="vstack"><b>Castle (<span data-fx-count="g:castle">'+(b.castle||[]).length+'</span>)</b>'+((b.castle||[]).length?'<span>Next: <b>'+b.castle[0]+'</b> '+(b.next_suits||[]).join('')+'</span>':'')+'<span class="small">Tavern <span data-fx-count="g:tavern">'+b.tavern_count+'</span></span><span class="small">Discard <span data-fx-count="g:discard">'+b.discard_count+'</span></span><span class="small">Kills <span data-fx-count="g:kills">'+b.kills+'</span>/12</span></div><div class="rcimg small" title="castle" style="background-position:0 -101px"></div></div>';
 let seats='<div class="seats reg-row">'+b.players.map((p,i)=>{
   let isTurn=['playing','discard'].includes(b.phase)&&i===b.current_index;
   let grew=p.hand_count>(RG.prevCounts[p.name]||0); let backs='<div class="handbacks">'+Array.from({length:Math.min(p.hand_count,10)},(_,bi)=>'<div class="rcimg'+(grew&&bi===Math.min(p.hand_count,10)-1?' card-in':'')+'" title="hand" style="background-position:0 -67px"></div>').join('')+'</div>';
   return '<div class="seat'+(isTurn?' current':'')+'"><div class="seat-head"><span><span class="avatar">'+escapeHtml(p.name.slice(0,1).toUpperCase())+'</span>'+escapeHtml(p.name)+'</span><span class="score"><span data-fx-count="r:'+i+':hand">'+p.hand_count+'</span></span></div>'+backs+(isTurn?'<div class="small"><b>▶ Turn</b></div>':'')+'</div>';}).join('')+'</div>';
 let playedKeys=(b.played||[]).map(c=>c.rank+c.suit), newPlayed=rgNew(RG.prevPlayed,playedKeys);
 document.getElementById('rgBoard').innerHTML='<div class="table" style="position:relative">'+(RG.spectating?'<div class="lobby-note">👁 Spectating — view only (join in Telegram to play)</div>':'')+'<div class="rg-battle">'+head
  +castleBack+'</div>'
  +((b.played||[]).length?'<div class="small">Played:</div><div class="pile">'+b.played.map((c,i)=>rgSprite(c,false,newPlayed.has(i)?'card-in':'')).join('')+'</div>':'')+seats+'</div>';
 RG.prevPlayed=playedKeys; RG.prevEnemyKey=enemyKey; RG.prevDamage=b.enemy_damage||0; RG.prevCounts=Object.fromEntries(b.players.map(p=>[p.name,p.hand_count]));
 // Hand (only mine, private)
 let hand=b.my_hand||[];
 let mh=document.getElementById('rgHand');
 let handKeys=hand.map(c=>c.rank+c.suit), newHand=rgNew(RG.prevHand,handKeys);
 if(RG.selected.some(i=>RG.prevHand[i]!==handKeys[i])||RG.prevPhase!==b.phase)RG.selected=[];
 RG.prevHand=handKeys; RG.prevPhase=b.phase;
 mh.innerHTML=RG.spectating?'<div class="small">👁 Spectating — hands are private</div>'
  : '<b>My hand ('+hand.length+'/'+b.hand_limit+')</b><div class="pile">'
  + hand.map((c,i)=>rgCard(c, RG.selected.includes(i), newHand.has(i)?'card-in':'')).join('') + '</div>';
 mh.querySelectorAll('.rcimg').forEach((el,i)=>el.addEventListener('click',()=>{
   if(RG.replaying||!['playing','discard'].includes(b.phase))return;
   if(RG.selected.includes(i)) RG.selected=RG.selected.filter(x=>x!==i); else RG.selected.push(i); rgRenderHandOnly();}));
 rgPreview();
 let cur=b.players[b.current_index];
 // Frames say the NPC is to act (a human may play its seat); the
 // replay locks input until it settles.
 let myTurn=(b.phase==='playing'&&cur&&(cur.user_id===RG.user_id||cur.npc)&&!RG.replaying);
 let myDiscard=(b.phase==='discard'&&b.players[b.current_index]&&(b.players[b.current_index].user_id===RG.user_id||b.players[b.current_index].npc)&&!RG.replaying);
 let emptyDiscard=myDiscard&&!hand.length;
 document.getElementById('rgDiscard').textContent=emptyDiscard?'🏳 Concede loss':'🗑 Discard selected';
 document.getElementById('rgPlay').classList.toggle('hidden',!myTurn);
 document.getElementById('rgYield').classList.toggle('hidden',!myTurn);
 document.getElementById('rgDiscard').classList.toggle('hidden',!myDiscard);
 document.getElementById('rgRematch').classList.toggle('hidden',!((b.phase==='won'||b.phase==='lost')&&!RG.replaying));
 let t=document.getElementById('rgTurn'),ab=document.getElementById('rgActions'); ab.innerHTML='';
 if(RG.replaying){let actor=b.players[b.phase==='jester_next'?b.jester_player:b.current_index];
  t.textContent=((actor&&actor.npc)?actor.name:'🤖 NPC')+' is playing… tap to skip';}
 else if(b.phase==='playing') t.textContent=myTurn?'👉 Your turn - select card(s) and Play, or Yield':'👉 '+b.players[b.current_index].name+"'s turn";
 else if(b.phase==='discard') t.textContent=emptyDiscard?'💀 No cards left to cover the attack - concede the loss':(myDiscard? '💥 Discard ≥'+b.discard_needed+' (done '+b.discard_total+') - select card(s), then Discard' : '💥 '+b.players[b.current_index].name+' is discarding');
 else if(b.phase==='jester_next'){
   const picker=b.players[b.jester_player], canPick=picker.user_id===RG.user_id||picker.npc;
   t.textContent=canPick?'🎯 Pick who goes next':picker.name+' is choosing the next player';
   if(canPick)b.players.forEach((p,i)=>{let btn=document.createElement('button');btn.className='targetbtn';btn.textContent='➡️ '+p.name;btn.addEventListener('click',()=>rgMove('jester_next',{target_index:i}));ab.appendChild(btn);});}
 else if(b.phase==='lost') t.textContent='Team defeated · '+b.kills+'/12 enemies beaten';
  else t.textContent='';
  if(old)FX.bump(document.getElementById('rgBoard'),'data-fx-count',oldCounts,rgCounts(b));
  RG.prevAll={counts:rgCounts(b)};
}
function rgPreview(){
 let b=RG.board, pv=document.getElementById('rgPreview');
 const play=document.getElementById('rgPlay');
 play.disabled=!RG.selected.length;
 document.getElementById('rgDiscard').disabled=!!b.my_hand.length&&!RG.selected.length;
 if(!b||!RG.selected.length){pv.style.display='none';pv.innerHTML='';return;}
 let cards=RG.selected.map(i=>b.my_hand[i]).filter(Boolean);
 let val=c=>c.rank==='Jester'?0:(['J','Q','K'].includes(c.rank)?({J:10,Q:15,K:20}[c.rank]):(c.rank==='A'?1:parseInt(c.rank)));
 let total=cards.reduce((a,c)=>a+val(c),0);
 if(b.phase==='discard'){
  let done=(b.discard_total||0)+total, need=b.discard_needed||0;
  pv.innerHTML='<b>Discard preview:</b><div class="vstack"><span>🗑 '+cards.map(c=>c.rank+c.suit).join(', ')+' = '+total+'</span><span>Total after: '+done+'/'+need+(done>=need?' ✅ covers the attack':' (still need '+(need-done)+' more)')+'</span></div>';
  pv.style.display='block'; return;}
 const aces=cards.filter(c=>c.rank==='A').length;
 if(cards.length>1 && (cards.some(c=>c.rank==='Jester') ||
    (aces ? aces!==1||cards.length!==2 : total>10||cards.some(c=>c.rank!==cards[0].rank)))){
   play.disabled=true;
   pv.textContent='Play one card, an Ace with one non-Ace, or equal ranks totalling up to 10. Play a Jester alone.';
   pv.style.display='block';return;
 }
 let e=b.enemy, immuneOff=b.immune_off||false;
 let suits=[...new Set(cards.filter(c=>c.rank!=='Jester').map(c=>c.suit))];
 let lines=[], blocked=[];
 if(cards.some(c=>c.rank==='Jester')){lines.push('🃏 Jester: cancels '+e.suit+' immunity, no damage, no enemy attack, pick next.');}
 else {
  for(let s of suits){ if(!immuneOff && e && s===e.suit){blocked.push(s+' blocked by '+e.rank+e.suit+' immunity'); continue;}
   if(s==='♥')lines.push('♥ Heal '+total+' from discard under Tavern');
   if(s==='♦')lines.push('♦ Draw '+total+' card(s)');
   if(s==='♠')lines.push('♠ Shield +'+total+' (enemy atk → '+Math.max(0,b.effective_attack-total)+')');
   if(s==='♣')lines.push('♣ Damage doubled'); }
  let dmg=(suits.includes('♣')&&!( !immuneOff && e && e.suit==='♣'))? total*2 : total;
  lines.push('⚔️ Damage '+dmg+' (enemy '+(b.enemy_damage+dmg)+'/'+(e?(e.rank==='K'?40:e.rank==='Q'?30:20):0)+')'+(b.enemy_damage+dmg>= (e?(e.rank==='K'?40:e.rank==='Q'?30:20):0) ? ' → DEFEATED' : ''));
 }
 pv.innerHTML='<b>Preview:</b><div class="vstack">'+lines.map(l=>'<span>'+l+'</span>').join('')+(blocked.length?'<span>⛔ Blocked: '+blocked.join(', ')+'</span>':'')+'</div>';
 pv.style.display='block';}
function rgRenderHandOnly(){
 document.querySelectorAll('#rgHand .rcimg').forEach((el,i)=>el.classList.toggle('sel',RG.selected.includes(i)));
 rgPreview();}
document.getElementById('rgPlay').addEventListener('click',()=>{
 if(!RG.selected.length){rgLog('Select a card first');return;}
 let cards=RG.selected.map(i=>RG.board.my_hand[i]);
 rgMove('play',{cards:cards});});
document.getElementById('rgYield').addEventListener('click',()=>rgMove('yield'));
document.getElementById('rgStart').addEventListener('click',()=>rgMove('start'));
document.getElementById('rgHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(RG_HOW_TO_PLAY_URL);
    else window.open(RG_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(RG_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('rgRematch').addEventListener('click',()=>rgMove('rematch'));
document.getElementById('rgDiscard').addEventListener('click',()=>{
 let cards=RG.selected.map(i=>RG.board.my_hand[i]);
 if(!cards.length&&!(RG.board.phase==='discard'&&!(RG.board.my_hand||[]).length)){rgLog('Select card(s) to discard');return;}
 rgMove('discard',{cards:cards});});
// Self-start; rgLoad's own guard returns unless the route names
// Regicide or the router already showed its panel.
rgLoad();
