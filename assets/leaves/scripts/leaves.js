// Leaves Mini App (synced). Loaded by flip7.html router.

const LV_HOW_TO_PLAY_URL = 'https://youtu.be/s_pJ2p1Zjew?si=nIVNTKu1QTiW4j6S';
const LV={user_id:0,chat_id:null,board:null,timer:null,init:'',sel:[],replaying:false,prevBoard:null};
const LV_COLS=7, LV_ROWS=2;
const LV_TILE_W=330, LV_TILE_H=518;
function lvLog(s){let e=document.getElementById('lvLog');if(e)e.textContent+=s+'\n';}
function lvCardBg(val, big){
  let w=big?80:56, h=big?126:88;
  let scaleX=w/LV_TILE_W, scaleY=h/LV_TILE_H;
  let bgW=LV_COLS*LV_TILE_W*scaleX, bgH=LV_ROWS*LV_TILE_H*scaleY;
  let col, row;
  if(val==='back'){ row=1; col=6; }
  else {
    let v=parseInt(val);
    if(v>=1&&v<=7){ row=0; col=v-1; }
    else if(v>=8&&v<=13){ row=1; col=v-8; }
    else { row=1; col=6; }
  }
  let px=-(col*LV_TILE_W*scaleX), py=-(row*LV_TILE_H*scaleY);
  return {style:`width:${w}px;height:${h}px;background-image:url(/assets/leaves/images/13leaves.png);background-size:${bgW}px ${bgH}px;background-position:${px}px ${py}px;border-radius:6px;box-shadow:1px 2px 3px #0008;flex:none;cursor:pointer`};
}
function lvCardEl(val, selected, big, disabled, top, attr){
  let b=lvCardBg(val,big);
  let cls='lvcard'+(selected?' sel':'')+(big?' big':'')+(disabled?' dim':'');
  let stack=top==null?'':`position:absolute;left:0;top:${top}px;z-index:${top+1};`;
  return `<div class="${cls}" title="${val}"${attr?' '+attr:''} style="${stack}${b.style}"></div>`;
}
function lvRowStack(s,i,canPass){
  let count=Math.max(1,Math.min(3,parseInt(s.count,10)||1));
  let extra=(parseInt(s.count,10)||1)-count;
  let offset=22, height=88+(count-1)*offset, cards='';
  for(let k=0;k<count;k++) cards+=lvCardEl(s.value,false,false,false,k*offset,
    k===count-1?`data-lv-rowcard="${i}"`:'');
  return `<div class="lvrow-item${LV.take===i?' sel':''}"${canPass?` onclick="lvPassFrom(${i})"`:''} title="${s.count} × ${s.value}">`+
    `<div class="lvstack" style="width:56px;height:${height}px">${cards}</div>`+
    `<div class="small">×${s.count}<br>#${i+1}${extra>0?'<br>+'+extra:''}</div></div>`;
}
function lvChatId(raw){let s=String(raw||'');if(s.startsWith('leaves'))s=s.slice(6);
 let n=parseInt(s,10);return isNaN(n)?0:n;}
function lvApi(path, opts) { return window.apiJson(path, opts); }
function tgInit(){const tg=window.Telegram&&window.Telegram.WebApp; if(tg)tg.ready(); const p=new URLSearchParams(location.search); let init=tg&&tg.initData?tg.initData:''; let start=p.get('app')||p.get('tgWebAppStartParam')||''; try{let q=new URLSearchParams(init); start=start||q.get('start_param')||'';}catch(e){} return {id:tg&&tg.initDataUnsafe&&tg.initDataUnsafe.user?tg.initDataUnsafe.user.id:0,init:init,start:start,chat_instance:(tg&&tg.initDataUnsafe?String(tg.initDataUnsafe.chat_instance||''):''),tg:tg};}
function escapeHtml(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function lvSchedule(){
  if(LV.retry)clearTimeout(LV.retry);
  LV.retry=setTimeout(lvLoad, window.retryMs(LV));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries.
function lvLoadError(){
  if(!LV.board)document.getElementById('lvTurn').textContent=
    '🍃 13 Leaves — ⏳ caricamento… riprovo tra pochi secondi.';
  lvSchedule();
}
async function lvLoad(){
  let tg=tgInit();
  let route=String(tg.start||new URLSearchParams(location.search).get('app')||'');
  if(!route.startsWith('leaves')&&
      document.getElementById('leaves').classList.contains('hidden'))return;
  // Never-blank loader: show our own panel even if a stale cached
  // flip7.js router loaded, and say we are loading straight away.
  document.getElementById('leaves').classList.remove('hidden');
  let synced=document.getElementById('synced');
  if(synced)synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try{guideKey='leaves';}catch(e){}
  if(!tg.id){document.getElementById('lvBoard').innerHTML='<div class="table lobby-note">Open as Telegram Mini App via the bot link.</div>';return;}
  LV.user_id=tg.id; LV.init=tg.init;
  if(!LV.board)document.getElementById('lvTurn').textContent=
    '🍃 13 Leaves — ⏳ caricamento…';
  let qp=new URLSearchParams(location.search);
  let pref=lvChatId(tg.start)||lvChatId(qp.get('app'))||parseInt(qp.get('chat_id'),10)||0;
  if(!pref && tg.chat_instance) pref=parseInt(tg.chat_instance,10)||0;
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine=[];
  try{
    let r=await lvApi('/api/leaves/mygames?init_data='+encodeURIComponent(tg.init));
    mine=r.games||[];
  }catch(e){mine=[];}
  let pick=mine.find(g=>g.chat_id===pref);
  try{
  if(!pick&&pref){
    // FB-0192: spectate the chat's game first (Castle Combo / Regicide pattern) — without this a spectator falls through to create, which after game_end spawns a brand-new game instead of showing the finished one with its Rematch button.
    let spec=await lvApi('/api/leaves/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
    if(spec.ok&&spec.game)pick={chat_id:pref};
  }
  if(!pick)pick=mine.find(g=>g.phase!=='game_end')||mine[0];
  if(pick) await lvSelect(pick.chat_id);
  else if(pref){
    let cr=await lvApi('/api/leaves/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
    if(cr.game) await lvSelect(cr.game.chat_id);
    else{lvLog('⛔ '+(cr.error||'create failed'));lvLoadError();}}
  else document.getElementById('lvBoard').innerHTML='<div class="table lobby-note">No Leaves game for you yet — send /leaves in a chat.</div>';
  }catch(e){lvLoadError();}
}
async function lvSelect(chat_id){if(!chat_id){lvLoadError();return;} LV.chat_id=chat_id; await lvRefresh(); if(LV.timer)clearInterval(LV.timer); LV.timer=setInterval(lvRefresh,3000);}
async function lvRefresh(){if(!LV.chat_id||LV.replaying)return; // poll must not stomp a replay
 let r;
 try{r=await lvApi('/api/leaves/game?chat_id='+encodeURIComponent(LV.chat_id)+'&init_data='+encodeURIComponent(LV.init));}
 catch(e){lvLoadError();return;}
 if(r.ok&&r.game){LV.board=r.game; try{lvRender();}catch(e){lvLoadError();}}
 else lvLoadError();}
async function lvMove(action,extra){
  if(LV.replaying)return; // input locked while the NPC turn ticks through
  let body=Object.assign({chat_id:LV.chat_id,action:action,init_data:LV.init},extra||{});
  let r=await lvApi('/api/leaves/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(r.error)lvLog('⛔ '+r.error);
  if(r.game&&r.npc_replay&&r.npc_replay.length>2){
    // Events log after the replay: the log would spoil the very
    // plays/passes the ticks are showing. A single NPC is 2 frames
    // (opening + its move) and never replays; back-to-back NPCs do.
    lvReplay(r.npc_replay,r.game,r.events||[]);return;}
  if(r.events)r.events.forEach(e=>lvLog(e));
  if(r.game){LV.board=r.game; LV.sel=[]; lvRender();}
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turns at the flat 700ms pace (at most ~6 frames: one per
// consecutive NPC plus the opening); LV.replaying locks input and
// suppresses the poll.
function lvReplay(frames,finalBoard,events){
  window.NPC_REPLAY.play(frames,finalBoard,{
    setBoard:b=>{LV.board=b;},
    render:lvRender,
    onStart:()=>{LV.replaying=true;LV.sel=[];},
    onDone:()=>{LV.replaying=false;LV.sel=[];
      (events||[]).forEach(e=>lvLog(e));}});}
// Hand->board flights: diff prev vs new row/hand.  A play grows
// the row (new end stack or cards added to an end stack): the
// card flies from the viewer's hand, or from the NPC's seat (its
// hand is not rendered).  A pass shrinks the row by one: the
// taken card flies from its stack to the taker's hand/seat.
// Row discard + new lead changes the total by more, so it never
// animates.  Never on load/lobby or an unchanged poll.
function lvSeatSnap(seat, dest){
  if(!seat||!dest)return null;
  let r=dest.getBoundingClientRect(), s=seat.rect;
  return {rect:{left:s.left+s.width/2-r.width/2,
    top:s.top+s.height/2-r.height/2,width:r.width,height:r.height},
    html:dest.outerHTML};
}
function lvFlights(b, snaps){
  const prev=LV.prevBoard;
  if(!prev||prev.phase!=='playing'
     ||(b.phase!=='playing'&&b.phase!=='game_end')
     ||(prev.players||[]).length!==(b.players||[]).length)return;
  const total=row=>(row||[]).reduce((n,s)=>n+(s.count||0),0);
  const byValue=row=>{let m={};(row||[]).forEach((s,i)=>{
    m[s.value]={count:s.count,idx:i};});return m;};
  const before=byValue(prev.row), after=byValue(b.row);
  const actor=prev.current_index;
  const myIdx=(b.players||[]).findIndex(p=>p.user_id===LV.user_id);
  if(total(b.row)>total(prev.row)){
    // Play: the stack that appeared or grew.
    (b.row||[]).forEach((s,j)=>{
      const was=before[s.value];
      if(was&&was.count>=s.count)return;
      const dest=document.querySelector(`[data-lv-rowcard="${j}"]`);
      if(!dest)return;
      let snap=(actor===myIdx)?snaps.hand[s.value]:null;
      if(!snap)snap=lvSeatSnap(snaps.seats[actor],dest);
      if(snap)FX.flyTo(dest,snap);else dest.classList.add('lv-pop');
    });
  }else if(total(b.row)===total(prev.row)-1){
    // Pass: the stack that shrank or vanished was taken from.
    Object.entries(before).forEach(([value,was])=>{
      const now=after[value];
      if(now&&now.count>=was.count)return;
      const snap=snaps.row[was.idx];
      if(!snap)return;
      const gained=(b.my_hand||[]).filter(v=>String(v)===value).length
        >(prev.my_hand||[]).filter(v=>String(v)===value).length;
      let dest=gained
        ?document.querySelector(`[data-lv-hand="${value}"]`)
        :document.querySelector(`[data-lv-seatcount="${actor}"]`);
      if(dest)FX.flyTo(dest,snap);
    });
  }
}
function lvRender(){
  let b=LV.board; if(!b)return;
  if(tableLobby('lv',LV,3,6,lvMove))return;
  // Capture flight sources from the outgoing DOM.
  const flightSnaps={hand:FX.snap('[data-lv-hand]','data-lv-hand'),
    row:FX.snap('[data-lv-rowcard]','data-lv-rowcard'),
    seats:FX.snap('[data-lv-seat]','data-lv-seat')};
  // Frames say the NPC is to act (a human may play its seat); the
  // replay locks input until it settles.
  let isMyTurn = b.phase==='playing' && b.current_index>=0 && b.players[b.current_index] && (b.players[b.current_index].user_id===LV.user_id || b.players[b.current_index].npc) && !LV.replaying;
  // row
  const left=b.row[0], right=b.row[b.row.length-1];
  if(!isMyTurn||LV.prevBoard?.row[LV.take]?.value!==b.row[LV.take]?.value)LV.take=null;
  if(LV.sel.some(i=>LV.prevBoard?.my_hand[i]!==b.my_hand[i]))LV.sel=[];
  const ends=left?`Left: ${left.count}+ cards ≤ ${left.value} · Right: ${right.count}+ cards ≥ ${right.value}`:'Lead any set of equal cards';
  let rowHtml='<b>'+ends+'</b><div class="lvrow">'+b.row.map((s,i)=>lvRowStack(s,i,isMyTurn)).join('')+'</div>';
  // players
  let seats = '<div class="seats reg-row">'+(b.players||[]).map((p,i)=>{
    let turn=(b.phase==='playing'&&i===b.current_index)?' current':'';
    let passed=(b.passed_ids||[]).includes(p.user_id)?' (passed)':'';
    return `<div class="seat${turn}" data-lv-seat="${i}"><div class="seat-head"><span>${escapeHtml(p.name)}${passed}</span><span class="score" data-lv-seatcount="${i}">${p.hand_count}</span></div></div>`;
  }).join('')+'</div>';
  document.getElementById('lvBoard').innerHTML = '<div class="table">'+rowHtml+seats+'</div>';
  // my hand
  let hand=b.my_hand||[];
  let picked=LV.sel.length?hand[LV.sel[0]]:null;
  let mh=document.getElementById('lvHand');
  if(!b.is_player){ mh.innerHTML='<div class="small">👁 Spectating</div>'; }
  else {
    let hint=picked===null?'select equal cards':'tap again to deselect';
    mh.innerHTML='<b>My hand ('+hand.length+') — '+hint+'</b><div class="pile">'+hand.map((v,i)=>{
      let selected=LV.sel.includes(i);
      let disabled=LV.replaying||(picked!==null&&v!==picked&&!selected);
      return `<div onclick="${disabled?'':'lvPick('+i+')'}">${lvCardEl(v,selected,false,disabled,null,`data-lv-hand="${v}"`)}</div>`;
    }).join('')+'</div>';
  }
  const size=LV.sel.length;
  const legal=size&&(!left||(picked<=left.value&&size>=left.count)||(picked>=right.value&&size>=right.count));
  const play=document.getElementById('lvPlay'), pass=document.getElementById('lvPass');
  play.disabled=!legal;
  play.textContent=size?`Play ${size} × ${picked}`:'Play cards';
  pass.disabled=!b.row[LV.take];
  pass.textContent=pass.disabled?'Pass · pick stack':'Pass · take a '+b.row[LV.take].value;
  let t=document.getElementById('lvTurn');
  if(LV.replaying){let actor=b.players[b.current_index];
    t.textContent=((actor&&actor.npc)?actor.name:'🤖 NPC')+' is playing… tap to skip';}
  else if(b.phase==='playing') t.textContent=!isMyTurn?b.players[b.current_index].name+"'s turn":
    !left?'Select cards to lead':!pass.disabled?'Pass to take one card and sit out this round':
    size&&!legal?'Match the count and value limits at either end':'Play at either end or select a stack to pass';
  else if(b.phase==='game_end') t.textContent='🏆 Winner: '+b.players.find(p=>p.user_id===b.winner_id)?.name;
  else t.textContent='';
  // FB-0192: anyone may start a new game once this one is over.
  document.getElementById('lvRematch').classList.toggle('hidden', b.phase!=='game_end'||LV.replaying);
  play.classList.toggle('hidden',!isMyTurn);
  pass.classList.toggle('hidden',!isMyTurn||!left);
  lvFlights(b,flightSnaps);
  LV.prevBoard=b;
}
window.lvPick=function(i){
  if(LV.replaying)return;
  let hand=(LV.board&&LV.board.my_hand)||[];
  if(i<0||i>=hand.length)return;
  LV.take=null;
  let at=LV.sel.indexOf(i);
  if(at>=0){LV.sel.splice(at,1);lvRender();return;}
  if(LV.sel.length&&hand[LV.sel[0]]!==hand[i]){lvLog('one card value at a time — deselect first');return;}
  LV.sel.push(i);
  lvRender();
};
window.lvPassFrom=function(i){
  LV.take=LV.take===i?null:i;
  LV.sel=[];
  lvRender();
};
document.getElementById('lvPlay').addEventListener('click',()=>{
  let hand=(LV.board&&LV.board.my_hand)||[];
  if(!LV.sel.length){lvLog('tap the cards you want to play first');return;}
  let values=LV.sel.map(i=>hand[i]);
  if(values.some(v=>v===undefined)){LV.sel=[];lvRender();lvLog('selection expired; tap cards again');return;}
  let value=values[0];
  if(values.some(v=>v!==value)){lvLog('select cards of the same value only');return;}
  lvMove('play',{value:value,count:values.length});
});
document.getElementById('lvPass').addEventListener('click',()=>lvMove('pass',{take_index:LV.take}));
document.getElementById('lvStart').addEventListener('click',()=>lvMove('start'));
document.getElementById('lvRematch').addEventListener('click',()=>lvMove('rematch'));
document.getElementById('lvHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(LV_HOW_TO_PLAY_URL);
    else window.open(LV_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(LV_HOW_TO_PLAY_URL, '_blank'); }
});
// Unconditional: lvLoad's route guard decides, so a stale cached
// router that left the panel hidden can't stop the loader.
lvLoad();
