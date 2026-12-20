const PC={chat_id:null,init:'',board:null,timer:null,replaying:false};
const PC_HOW_TO_PLAY_URL='https://www.youtube.com/watch?v=XxEKn0NgP8E';

function pcLog(s){const e=document.getElementById('pcLog');if(e)e.textContent+=s+'\n';}
function pcApi(path,opts){return fetch(path,opts).then(r=>r.json());}
function pcChatId(raw){let s=String(raw||'');if(s.startsWith('popcorn'))s=s.slice(7);const n=parseInt(s,10);return isNaN(n)?0:n;}
async function pcLoad(){
 const tg=tgInit();
 if(!tg.id){document.getElementById('pcTurn').textContent='Open as Telegram Mini App via the bot link.';return;}
 PC.init=tg.init;
 const qp=new URLSearchParams(location.search);
 const pref=pcChatId(tg.start)||pcChatId(qp.get('app'))||parseInt(qp.get('chat_id'),10)||pcChatId(tg.chat_instance);
 let r;
 try{r=await pcApi('/api/popcorn/mygames?init_data='+encodeURIComponent(tg.init));}
 catch(e){pcLoadFail('mygames');return;}
 const mine=r.games||[];
 const pick=mine.find(g=>g.chat_id===pref)||mine.find(g=>g.phase!=='game_end')||mine[0];
 // FB-0166: pick.chat_id must exist (the board JSON carries it since the
 // server fix); fall back to pref so a missing id can never silently
 // select an undefined game and leave a blank board.
 if(pick)pcSelect(pick.chat_id||pref);
 else if(pref){
  let cr;
  try{cr=await pcApi('/api/popcorn/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});}
  catch(e){pcLoadFail('create');return;}
  if(cr.game)pcSelect(cr.game.chat_id||pref);else pcLog('⛔ '+(cr.error||'create failed'));
 }else document.getElementById('pcTurn').textContent='No Popcorn game yet — send /popcorn in a chat.';
}
function pcLoadFail(what){
 // FB-0165: a failed first load used to die silently and leave a blank
 // board. Say so on the board and retry — a transient server/tunnel
 // hiccup must not look like a dead Mini App.
 document.getElementById('pcTurn').textContent='⚠️ Couldn\'t load the Popcorn game — retrying…';
 pcLog('⛔ load failed ('+what+'), retrying in 5s');
 if(PC.retry)clearTimeout(PC.retry);
 PC.retry=setTimeout(pcLoad,5000);
}
async function pcSelect(chat_id){
 // FB-0166: without a chat id the refresh below used to ask the server
 // for chat_id=undefined, get no game and render nothing — silently.
 // Say so instead of installing a timer that can never show a board.
 if(!chat_id){document.getElementById('pcTurn').textContent='⚠️ Couldn\'t open the Popcorn game — reopen it from the chat.';return;}
 PC.chat_id=chat_id;
 // Install the refresh timer before the first refresh, so a failed first
 // load keeps retrying instead of dying silently with a blank board.
 if(PC.timer)clearInterval(PC.timer);PC.timer=setInterval(pcRefresh,3000);
 await pcRefresh();
}
async function pcRefresh(){
 if(!PC.chat_id||PC.replaying)return; // poll must not stomp a replay
 const q='?chat_id='+encodeURIComponent(PC.chat_id)+'&init_data='+encodeURIComponent(PC.init);
 let r;
 try{r=await pcApi('/api/popcorn/game'+q);}
 catch(e){pcLoadFail('game');return;}
 if(r.game){PC.board=r.game;pcRender();}
 else pcLoadFail('game');
}
async function pcMove(action,extra){
 if(PC.replaying)return; // input locked while the NPC turn ticks through
 const body=Object.assign({chat_id:PC.chat_id,action:action,init_data:PC.init},extra||{});
 let r;
 try{r=await pcApi('/api/popcorn/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
 catch(e){pcLog('⛔ move failed — check your connection and try again');return;}
 if(r.events)r.events.forEach(e=>pcLog(e));
 if(r.error)pcLog('⛔ '+r.error);
 if(r.game&&r.npc_replay&&r.npc_replay.length>2)pcReplay(r.npc_replay,r.game);
 else if(r.game){PC.board=r.game;pcRender();}
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; PC.replaying locks input and suppresses the poll.
function pcReplay(frames,finalBoard){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{PC.board=b;},
  render:pcRender,
  onStart:()=>{PC.replaying=true;},
  onDone:()=>{PC.replaying=false;}});
}
function pcColor(c){return ({red:'🔴',blue:'🔵',yellow:'🟡',green:'🟢',white:'⚪'}[c]||'·');}
// FB-0173: BGA sprite-sheet positions. background-size is cols*100% x
// rows*100%, so a cell's position is col/(cols-1) x row/(rows-1) in %.
function pcSpritePos(cols,rows,idx){
 const c=idx%cols,r=Math.floor(idx/cols);
 const x=cols>1?(c/(cols-1)*100):0,y=rows>1?(r/(rows-1)*100):0;
 return x.toFixed(2)+'% '+y.toFixed(2)+'%';
}
const PC_GUEST={blue:0,yellow:1,green:2,red:3,white:4};
// Seat centres (percent of the 168px theater tile) measured off
// POP_Theaters.png: 1 seat centred, 2 seats side by side, 3 seats
// one on top and two below.
const PC_SEATS={1:[[50,52]],2:[[27,52],[73,52]],3:[[50,31],[28,68],[72,68]]};
function pcMeeple(color,cls){
 const gi=PC_GUEST[color];if(gi===undefined)return '';
 return '<span class="pcmeeple '+(cls||'')+'" style="background-position:'+(gi/5*100)+'% 0"></span>';
}
function pcCard(c){
 const extra=(c.row==='premiers'?2:0),cost=(c.cost||0)+extra;
 // The card's "seats" is the theater size that triggers its showing
 // bonus (0 = no bonus) — show it only when there is one.
 const bonus=c.seats?(' · '+c.seats+'-seat bonus'):'';
 return '<span class="pcmovie"><span class="pcposter" style="background-position:'+pcSpritePos(6,9,c.id)+'" title="'+escapeHtml(c.title||'')+'"></span>'+
  '<small>'+escapeHtml(c.title||'')+' · $'+cost+bonus+'</small></span>';
}
function pcTileArt(t,small){
 // The starting theater has no tile art (it is printed on the cinema
 // board), but its seated Guests still need their meeples. Market tiles
 // carry their sheet index as id (board_json has no tile key there),
 // so fall back to id — otherwise the "Theaters for sale" row renders
 // blank placeholders.
 const seats=(PC_SEATS[t.size]||[]).map((xy,si)=>{
  const s=(t.seats||[])[si];
  if(!s||!s.guest)return '';
  const gi=PC_GUEST[s.guest];if(gi===undefined)return '';
  return '<span class="pcmeeple" style="left:'+xy[0]+'%;top:'+xy[1]+'%;background-position:'+(gi/5*100)+'% 0"></span>';
 }).join('');
 const idx=(t.tile!==null&&t.tile!==undefined)?t.tile:t.id;
 if(idx===null||idx===undefined)
  return '<span class="pctile pcstart'+(small?' pctile-sm':'')+'">'+seats+'</span>';
 return '<span class="pctile'+(small?' pctile-sm':'')+'" style="background-position:'+pcSpritePos(4,8,idx)+'">'+seats+'</span>';
}
function pcTheater(t,i){
 const poster=(typeof t.movie_id==='number')
  ?'<span class="pcposter pcposter-sm" style="background-position:'+pcSpritePos(6,9,t.movie_id)+'" title="'+escapeHtml(t.movie||'')+'"></span>':'';
 const cap='T'+(i+1)+' · '+t.size+'-seat'+(t.cost?' · $'+t.cost:'');
 return '<div class="pctheater">'+poster+pcTileArt(t)+'<span class="pccap">'+cap+'</span></div>';
}
function pcButton(label,fn){
 const b=document.createElement('button');b.type='button';b.className='primary';b.textContent=label;
 b.addEventListener('click',fn);return b;
}
function pcRender(){
 const g=PC.board;if(!g)return;
 const turn=document.getElementById('pcTurn'),market=document.getElementById('pcMarket'),
  players=document.getElementById('pcPlayers'),actions=document.getElementById('pcActions'),
  join=document.getElementById('pcJoin'),npc=document.getElementById('pcNpc'),
  start=document.getElementById('pcStart'),rematch=document.getElementById('pcRematch'),
  howto=document.getElementById('pcHowTo');
 [join,npc,start,rematch,howto].forEach(el=>el.classList.add('hidden'));
 actions.innerHTML='';
 document.getElementById('pcLog').textContent=(g.log||[]).join('\n');
 const names=g.players.map((p,i)=>escapeHtml(p.name)+' <b>'+p.popcorn+'🍿</b> $'+p.money+
  ' 📈'+p.audience+(i===g.actor?' · <b>turn</b>':'')).join(' · ');
 if(PC.replaying){
  const cur=(g.actor!==null&&g.players[g.actor])?g.players[g.actor]:null;
  const npc=(cur&&cur.npc)?cur.name:'🤖 NPC'; // final frame's actor is the human
  turn.innerHTML=escapeHtml(npc)+' is playing… tap to skip · 🍿 Round '+g.round+(g.final?' (FINAL)':'')+' · '+g.phase+' · '+names;
 }
 else if(g.phase==='lobby')turn.innerHTML='🍿 Popcorn lobby — '+g.players.length+'/4 · '+names;
 else if(g.phase==='game_end')turn.innerHTML='🏆 '+escapeHtml((g.players[g.winner]||{}).name||'Winner')+' wins! · '+names;
 else turn.innerHTML='🍿 Round '+g.round+(g.final?' (FINAL)':'')+' · '+g.phase+' · '+names+(g.can_act?' · <b>your move</b>':'');
 market.innerHTML=g.phase==='lobby'?'':'<div class="pclabel">🎞️ Features</div>'+
  (g.market.features||[]).map(c=>pcCard(Object.assign({row:'features'},c))).join('')+
  '<div class="pclabel">🌟 Premiers (+$2)</div>'+
  (g.market.premiers||[]).map(c=>pcCard(Object.assign({row:'premiers'},c))).join('')+
  '<div class="pclabel">🏛️ Theaters for sale</div>'+
  [1,2,3].map(s=>(g.market.tiles||{})[s]||[]).map(ts=>ts.map(t=>
   '<span class="pctilewrap">'+pcTileArt(t,true)+'<small>'+t.size+'-seat · $'+t.cost+'</small></span>').join('')).join('');
 players.innerHTML=g.phase==='lobby'?'':g.players.map((p,pi)=>{
  // Cinema board per player: orange, teal, pink, green (cells 0, 1, 4, 5).
  const boardCell=[0,1,4,5][pi%4];
  return '<div class="pcplayer" style="background-position:'+pcSpritePos(4,2,boardCell)+'"><b>'+escapeHtml(p.name)+'</b> · 🍿'+p.popcorn+' 💵'+p.money+
  ' 📈'+p.audience+' 🎟️'+p.bag_count+' 📣'+(p.ads_board||[]).length+
  ((p.ads_board||[]).length?'<span class="pcads" title="Advertising board"></span>':'')+
  ' 🏆'+(p.awards||[]).map(a=>'<span class="pcaward" style="background-position:'+pcSpritePos(3,9,a.id+1)+'" title="'+escapeHtml(a.name)+'"></span>').join('')+
  '<div>🚪 '+(p.exit||[]).map(c=>pcMeeple(c,'pcmeeple-sm')).join('')+'</div>'+
  '<div>'+(p.theaters||[]).map(pcTheater).join('')+'</div></div>';}).join('');
 if(g.phase==='lobby'){
  // Join is for non-players (a player is already in); showing it only to
  // players was inverted — same fix as Fadenfroh's Join button.
  if(!g.is_player)join.classList.remove('hidden');
  npc.classList.remove('hidden');start.classList.remove('hidden');howto.classList.remove('hidden');return;
 }
 if(g.phase==='game_end'){if(!PC.replaying)rematch.classList.remove('hidden');return;}
 if(!g.can_act||PC.replaying)return; // no buttons while the NPC ticks
 (g.options||[]).forEach(o=>actions.appendChild(pcButton(o.label,()=>pcMove('move',{code:o.code}))));
}
document.getElementById('pcJoin').addEventListener('click',()=>pcMove('join'));
document.getElementById('pcNpc').addEventListener('click',()=>pcMove('join_npc'));
document.getElementById('pcStart').addEventListener('click',()=>pcMove('start'));
document.getElementById('pcHowTo').addEventListener('click',()=>{
 try{
  if(window.Telegram&&Telegram.WebApp&&Telegram.WebApp.openLink)
   Telegram.WebApp.openLink(PC_HOW_TO_PLAY_URL);
  else window.open(PC_HOW_TO_PLAY_URL,'_blank');
 }catch(e){window.open(PC_HOW_TO_PLAY_URL,'_blank');}
});
document.getElementById('pcRematch').addEventListener('click',()=>pcMove('rematch'));
pcLoad();
