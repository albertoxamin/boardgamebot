const PC={chat_id:null,init:'',board:null,timer:null,replaying:false,prevBoard:null,sig:''};
const PC_HOW_TO_PLAY_URL='https://www.youtube.com/watch?v=XxEKn0NgP8E';

function pcLog(s){const e=document.getElementById('pcLog');if(e)e.textContent+=s+'\n';}
function pcApi(path, opts) { return window.apiJson(path, opts); }
function pcChatId(raw){let s=String(raw||'');if(s.startsWith('popcorn'))s=s.slice(7);const n=parseInt(s,10);return isNaN(n)?0:n;}
async function pcLoad(){
 const tg=tgInit();
 const route=String(tg.start||new URLSearchParams(location.search).get('app')||'');
 if(!route.startsWith('popcorn')&&document.getElementById('popcorn').classList.contains('hidden'))return;
 // Never-blank loader (Solstis FB-0355 pattern): show our own panel
 // even if a stale cached flip7.js router is what loaded, and say we
 // are loading straight away.
 document.getElementById('popcorn').classList.remove('hidden');
 const synced=document.getElementById('synced');
 if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 try{guideKey='popcorn';}catch(e){}
 if(!tg.id){document.getElementById('pcTurn').textContent='Open as Telegram Mini App via the bot link.';return;}
 PC.init=tg.init;
 if(!PC.board)document.getElementById('pcTurn').textContent='🍿 Popcorn — ⏳ caricamento…';
 const qp=new URLSearchParams(location.search);
 const pref=pcChatId(tg.start)||pcChatId(qp.get('app'))||parseInt(qp.get('chat_id'),10)||pcChatId(tg.chat_instance);
 // A failed mygames call must not blank the panel -- fall through to
 // the direct create lookup for this chat.
 let mine=[];
 try{const r=await pcApi('/api/popcorn/mygames?init_data='+encodeURIComponent(tg.init));mine=r.games||[];}
 catch(e){mine=[];}
 const pick=mine.find(g=>g.chat_id===pref)||mine.find(g=>g.phase!=='game_end')||mine[0];
 // FB-0166: pick.chat_id must exist (the board JSON carries it since the
 // server fix); fall back to pref so a missing id can never silently
 // select an undefined game and leave a blank board.
 try{
  if(pick)await pcSelect(pick.chat_id||pref);
  else if(pref){
   const existing=await pcApi('/api/popcorn/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
   if(existing.game)return await pcSelect(pref);
   const cr=await pcApi('/api/popcorn/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
   if(cr.game)await pcSelect(cr.game.chat_id||pref);
   else{pcLog('⛔ '+(cr.error||'create failed'));pcLoadFail('create');}
  }else document.getElementById('pcTurn').textContent='No Popcorn game yet — send /popcorn in a chat.';
 }catch(e){pcLoadFail('load');}
}
function pcLoadFail(what){
 // FB-0165: a failed first load used to die silently and leave a blank
 // board. Say so on the board and retry — a transient server/tunnel
 // hiccup must not look like a dead Mini App.
 if(!PC.board)document.getElementById('pcTurn').textContent='🍿 Popcorn — ⏳ caricamento… riprovo tra pochi secondi.';
 pcLog('⛔ load failed ('+what+'), retrying in 5s');
 if(PC.retry)clearTimeout(PC.retry);
 PC.retry=setTimeout(pcLoad, window.retryMs(PC));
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
 if(PC.pending||PC.replaying)return;
 if(r.game){PC.board=r.game;try{pcRender();}catch(e){pcLoadFail('render');}}
 else pcLoadFail('game');
}
async function pcMove(action,extra){
 if(PC.pending||PC.replaying)return; // input locked while the NPC turn ticks through
 PC.pending=true;
 const body=Object.assign({chat_id:PC.chat_id,action:action,init_data:PC.init},extra||{});
 let r;
 try{r=await pcApi('/api/popcorn/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
 catch(e){pcLog('⛔ move failed — check your connection and try again');return;}
 finally{PC.pending=false;}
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
function pcMeeple(color,cls,attr){
 const gi=PC_GUEST[color];if(gi===undefined)return '';
 return '<span class="pcmeeple '+(cls||'')+'" '+(attr||'')+' style="background-position:'+(gi/5*100)+'% 0"></span>';
}
function pcCard(c,cost){
 // The card's "seats" is the theater size that triggers its showing
 // bonus (0 = no bonus) — show it only when there is one.
 const bonus=c.seats?(' · '+c.seats+'-seat bonus'):'';
 return '<span class="pcmovie" data-pc-movie="'+c.id+'"><span class="pcposter" style="background-position:'+pcSpritePos(6,9,c.id)+'" title="'+escapeHtml(c.title||'')+'"></span>'+
  '<small>'+escapeHtml(c.title||'')+' · $'+cost+bonus+'</small></span>';
}
function pcTileArt(t,small,pi,ti){
 // The starting theater has no tile art (it is printed on the cinema
 // board), but its seated Guests still need their meeples. Market tiles
 // carry their sheet index as id (board_json has no tile key there),
 // so fall back to id — otherwise the "Theaters for sale" row renders
 // blank placeholders.
 const seats=(PC_SEATS[t.size]||[]).map((xy,si)=>{
  const s=(t.seats||[])[si];
  if(!s||!s.guest)return '';
  const gi=PC_GUEST[s.guest];if(gi===undefined)return '';
  return '<span class="pcmeeple" data-pc-seat="'+pi+':'+ti+':'+si+'" data-pc-guest="'+s.guest+'" style="left:'+xy[0]+'%;top:'+xy[1]+'%;background-position:'+(gi/5*100)+'% 0"></span>';
 }).join('');
 const idx=(t.tile!==null&&t.tile!==undefined)?t.tile:t.id;
 if(idx===null||idx===undefined)
  return '<span class="pctile pcstart'+(small?' pctile-sm':'')+'">'+seats+'</span>';
 return '<span class="pctile'+(small?' pctile-sm':'')+'" data-pc-tile="'+idx+'" style="background-position:'+pcSpritePos(4,8,idx)+'">'+seats+'</span>';
}
function pcTheater(t,i,pi){
 const poster=(typeof t.movie_id==='number')
  ?'<span class="pcposter pcposter-sm" data-pc-movie="'+t.movie_id+'" style="background-position:'+pcSpritePos(6,9,t.movie_id)+'" title="'+escapeHtml(t.movie||'')+'"></span>':'';
 const cap='T'+(i+1)+' · '+t.size+'-seat'+(t.cost?' · $'+t.cost:'');
 return '<div class="pctheater">'+poster+pcTileArt(t,false,pi,i)+'<span class="pccap">'+cap+'</span></div>';
}
function pcButton(label,fn){
 const b=document.createElement('button');b.type='button';b.className='primary';b.textContent=label;
 b.addEventListener('click',fn);return b;
}
// Choose one offer on the market, then one of its server-provided destinations.
function pcMarket(g,market,actions){
 const actor=g.players[g.actor];
 const buying=g.is_player&&g.can_act&&!PC.replaying&&g.phase==='buy';
 let available=0;
 market.replaceChildren();
 function section(label){
  const title=document.createElement('div');
  title.className='pclabel';
  title.textContent=label;
  market.appendChild(title);
 }
 function offer(item,movie,art,cost){
  const choices=buying?g.options.filter(o=>movie
   ? o.action==='movie'&&o.params.movie===item.id
   : o.action==='theater'&&o.params.tile===item.id):[];
  if(!choices.length){market.insertAdjacentHTML('beforeend',art);return;}
  const button=pcButton('',()=>{
   const expanded=button.getAttribute('aria-expanded')==='true';
   market.querySelector('.pc-destinations')?.remove();
   market.querySelector('[aria-expanded="true"]')?.setAttribute('aria-expanded','false');
   if(expanded)return;
   button.setAttribute('aria-expanded','true');
   const panel=document.createElement('div');
   panel.className='pc-destinations';
   const title=document.createElement('strong');
   title.textContent=(movie?item.title:item.size+'-seat theater')+' · $'+cost;
   panel.appendChild(title);
   choices.forEach(o=>{
    const slot=o.params.slot,old=actor.theaters[slot];
    const label='T'+(slot+1)+' · '+(!old?.size?'Build here':movie?'Replace '+old.movie:'Replace '+old.size+'-seat');
    const bonus=movie&&old.size===item.seats&&item.bonus?.k==='money'
     ? Math.max(1,item.bonus.n||1):0;
    const balance=(bonus?' · +$'+bonus+' bonus':'')+' · $'+(actor.money-cost+bonus)+' left';
    panel.appendChild(pcButton(label+balance,()=>pcMove('move',{code:o.code})));
   });
   panel.appendChild(pcButton('Cancel',()=>{button.click();button.focus();}));
   // Keep the other offers in place when opening a row's choices.
   let end=button;
   while(end.nextElementSibling&&!end.nextElementSibling.classList.contains('pclabel')){
    end=end.nextElementSibling;
   }
   end.after(panel);
   panel.scrollIntoView({block:'nearest'});
  });
  button.className='pc-offer';
  button.setAttribute('aria-expanded','false');
  button.disabled=cost>actor.money;
  if(!button.disabled)available++;
  button.innerHTML=art;
  market.appendChild(button);
 }
 for(const row of ['features','premiers']){
  section(row==='features'?'🎞️ Features':'🌟 Premiers (includes $2 fee)');
  for(const c of g.market[row]||[]){
   const cost=c.cost+(row==='premiers'?2:0);
   offer(c,true,pcCard(c,cost),cost);
  }
 }
 section('🏛️ Theaters for sale');
 for(const size of [1,2,3]){
  for(const t of g.market.tiles[size]||[]){
   const art='<span class="pctilewrap">'+pcTileArt(t,true)+'<small>'+t.size+'-seat · $'+t.cost+'</small></span>';
   offer(t,false,art,t.cost);
  }
 }
 if(buying){
  const hint=document.createElement('div');
  hint.className='pc-hint';
  hint.textContent='$'+actor.money+' left · '+(available?
   'Choose a highlighted offer, then a theater.':'No purchases available.');
  actions.appendChild(hint);
 }
}
// Market->cinema flights: a bought movie flies market->theater
// poster, a bought theater tile flies market->cinema, guests
// fly bag->seat and seat->exit; market refills pop in.  Diff
// prev vs new board; sig guard stops poll re-renders.
function pcFlights(g,src){
 const prev=PC.prevBoard;
 if(!prev||prev.phase==='lobby'||g.phase==='lobby')return;
 const seatSnap=(i,dest)=>{
  const seat=src.seats[i];if(!seat||!dest)return null;
  return {rect:{left:seat.rect.left,top:seat.rect.top,
   width:34,height:38},html:dest.outerHTML};};
 g.players.forEach((p,pi)=>{
  const q=(prev.players||[])[pi]||{};
  const oldTiles=new Set((q.theaters||[])
   .map(t=>t.tile).filter(t=>t!==null&&t!==undefined));
  (p.theaters||[]).forEach((t,ti)=>{
   const qt=(q.theaters||[])[ti]||{};
   if(typeof t.movie_id==='number'&&t.movie_id!==qt.movie_id){
    const dest=document.querySelector(
     '[data-pc-player="'+pi+'"] [data-pc-movie="'+t.movie_id+'"]');
    FX.flyTo(dest,src.movies[t.movie_id]||seatSnap(pi,dest));
   }
   if(t.tile!==null&&t.tile!==undefined&&!oldTiles.has(t.tile)){
    const dest=document.querySelector(
     '[data-pc-player="'+pi+'"] [data-pc-tile="'+t.tile+'"]');
    FX.flyTo(dest,src.tiles[t.tile]||seatSnap(pi,dest));
   }
   (t.seats||[]).forEach((s,si)=>{
    const qs=((qt.seats||[])[si]||{});
    if(s&&s.guest&&s.guest!==qs.guest){
     const dest=document.querySelector(
      '[data-pc-seat="'+pi+':'+ti+':'+si+'"]');
     const queue=src.exit[s.guest]||[];
     FX.flyTo(dest,queue.length?queue.shift():seatSnap(pi,dest));
    }
   });
  });
  // Guests leaving to the exit fly from their seat.
  const count=(list,c)=>list.filter(x=>x===c).length;
  [...new Set(p.exit||[])].forEach(c=>{
   const before=count(q.exit||[],c),gained=count(p.exit||[],c)-before;
   const dests=document.querySelectorAll(
    '[data-pc-player="'+pi+'"] [data-pc-exit="'+c+'"]');
   for(let k=0;k<gained;k++){
    const dest=dests[before+k];if(!dest)continue;
    const queue=src.seated[c]||[];
    FX.flyTo(dest,queue.length?queue.shift():seatSnap(pi,dest));
   }
  });
 });
 const popNew=(oldList,newList,sel)=>{
  const old=new Set(oldList);
  newList.forEach(v=>{
   if(old.has(v))return;
   const el=document.querySelector(sel(v));
   if(el)el.classList.add('pc-pop');});};
 const marketIds=m=>((m.features||[]).concat(m.premiers||[]))
  .map(c=>c.id);
 const marketTiles=m=>[1,2,3]
  .flatMap(s=>((m.tiles||{})[s]||[]).map(t=>t.id));
 popNew(marketIds(prev.market||{}),marketIds(g.market||{}),
  id=>'#pcMarket [data-pc-movie="'+id+'"]');
 popNew(marketTiles(prev.market||{}),marketTiles(g.market||{}),
  id=>'#pcMarket [data-pc-tile="'+id+'"]');
}
function pcRender(){
 const g=PC.board;if(!g)return;
 const sig=JSON.stringify(g)+'|'+PC.replaying;
 if(sig===PC.sig)return;
 PC.sig=sig;
 if(renderSeatLobby('pc',g,PC.replaying)){PC.prevBoard=g;return;}
 const flightSrc={movies:FX.snap('#pcMarket [data-pc-movie]','data-pc-movie'),
  tiles:FX.snap('#pcMarket [data-pc-tile]','data-pc-tile'),
  seats:FX.snap('[data-pc-player]','data-pc-player'),
  exit:{},seated:{}};
 document.querySelectorAll('[data-pc-exit]').forEach(el=>{
  const c=el.getAttribute('data-pc-exit'),snap=FX.snapEl(el);
  if(snap)(flightSrc.exit[c]=flightSrc.exit[c]||[]).push(snap);});
 document.querySelectorAll('[data-pc-seat]').forEach(el=>{
  const c=el.getAttribute('data-pc-guest'),snap=FX.snapEl(el);
  if(c&&snap)(flightSrc.seated[c]=flightSrc.seated[c]||[]).push(snap);});
 const turn=document.getElementById('pcTurn'),market=document.getElementById('pcMarket'),
  players=document.getElementById('pcPlayers'),actions=document.getElementById('pcActions');
 actions.innerHTML='';
 document.getElementById('pcLog').textContent=(g.log||[]).join('\n');
 const names=g.players.map((p,i)=>escapeHtml(p.name)+' <b>'+p.popcorn+'🍿</b> $'+p.money+
  ' 📈'+p.audience+(i===g.actor?' · <b>turn</b>':'')).join(' · ');
 if(PC.replaying){
  const cur=(g.actor!==null&&g.players[g.actor])?g.players[g.actor]:null;
  const npc=(cur&&cur.npc)?cur.name:'🤖 NPC'; // final frame's actor is the human
  turn.innerHTML=escapeHtml(npc)+' is playing… tap to skip · 🍿 Round '+g.round+(g.final?' (FINAL)':'')+' · '+g.phase+' · '+names;
 }
 else if(g.phase==='game_end')turn.innerHTML='🏆 '+escapeHtml((g.players[g.winner]||{}).name||'Winner')+' wins! · '+names;
 else turn.innerHTML='🍿 Round '+g.round+(g.final?' (FINAL)':'')+' · '+g.phase+' · '+names+(!g.is_player?' · Spectating — view only':g.can_act?' · <b>your move</b>':'');
 pcMarket(g,market,actions);
 players.innerHTML=g.players.map((p,pi)=>{
  // Cinema board per player: orange, teal, pink, green (cells 0, 1, 4, 5).
  const boardCell=[0,1,4,5][pi%4];
  return '<div class="pcplayer" data-pc-player="'+pi+'" style="background-position:'+pcSpritePos(4,2,boardCell)+'"><b>'+escapeHtml(p.name)+'</b> · 🍿'+p.popcorn+' 💵'+p.money+
  ' 📈'+p.audience+' 🎟️'+p.bag_count+' 📣'+(p.ads_board||[]).length+
  ((p.ads_board||[]).length?'<span class="pcads" title="Advertising board"></span>':'')+
  ' 🏆'+(p.awards||[]).map(a=>'<span class="pcaward" style="background-position:'+pcSpritePos(3,9,a.id+1)+'" title="'+escapeHtml(a.name)+'"></span>').join('')+
  '<div>🚪 '+(p.exit||[]).map(c=>pcMeeple(c,'pcmeeple-sm','data-pc-exit="'+c+'"')).join('')+'</div>'+
  '<div>'+(p.theaters||[]).map((t,ti)=>pcTheater(t,ti,pi)).join('')+'</div></div>';}).join('');
 pcFlights(g,flightSrc);
 PC.prevBoard=g;
 if(g.phase==='game_end'||!g.is_player||!g.can_act||PC.replaying)return; // no buttons while the NPC ticks
 (g.options||[]).filter(o=>o.action!=='movie'&&o.action!=='theater').forEach(o=>
  actions.appendChild(pcButton(o.action==='done'?'Finish buying':o.label,()=>pcMove('move',{code:o.code}))));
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
