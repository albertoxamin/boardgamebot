const LDG={chat_id:null,init:'',board:null,timer:null,sel:null,why:null,whyGuest:null,replaying:false,prevBoard:null,animNext:false,tileMem:{},guestMem:{}};
// NPC replay ticks: one Lodge NPC turn is ~3-4 frames (build, guests,
// end), but back-to-back NPCs run to ~11. Cap the whole replay at
// this budget - the shared stepper shrinks the per-frame tick to
// fit (floor 300ms), keeping every build/guest visible. Tune here.
const LDG_REPLAY_MAX_MS=5600;
// FB-0194: Lodge tutorial (same URL as the README link).
const LDG_HOW_TO_PLAY_URL='https://youtu.be/JrKc1YeEUyk?si=O-chYk1qCfnjd_LN';
// The 5x6 room sheet uses percentage offsets to fit narrow phones.
const LD_GUEST_W=45,LD_GUEST_H=33;
// FB-0208: blue/green were swapped — the sheet's [4,0] cell is a BLUE
// room and [0,1] is a GREEN room (verified cell by cell against
// lodge-rooms.webp; purple [2,0], yellow [3,0], red [1,1] were right).
// The engine names (3=green, 4=blue) match BGA's getColorName, so only
// this sprite-position map was wrong, not the labels.
const LD_ROOM_POS={1:[2,0],2:[3,0],3:[0,1],4:[4,0],5:[1,1]};
const LD_AMENITY_POS={1:[2,1],2:[3,1],3:[4,1],4:[0,2],5:[1,2],6:[2,2],7:[3,2],8:[4,2],9:[0,3],10:[1,3],11:[2,3],12:[3,3],13:[4,3],14:[0,4],15:[1,4],16:[2,4],17:[3,4],18:[4,4],19:[0,5],20:[1,5],21:[2,5],22:[3,5]};
const LD_GUEST_ROW={34:0,25:1,15:2,23:3,12:4,35:5,24:6,13:7,14:8,45:9};

function ldLog(s){const e=document.getElementById('ldLog');if(e)e.textContent+=s+'\n';}
function ldApi(path, opts) { return window.apiJson(path, opts); }
function ldChatId(raw){let s=String(raw||'');if(s.startsWith('lodge'))s=s.slice(5);const n=parseInt(s,10);return isNaN(n)?0:n;}
function ldSchedule(){
 if(LDG.retry)clearTimeout(LDG.retry);
 LDG.retry=setTimeout(ldLoad, window.retryMs(LDG));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries.
function ldLoadError(){
 if(!LDG.board)document.getElementById('ldTurn').textContent=
  '🏔️ Lodge — ⏳ caricamento… riprovo tra pochi secondi.';
 ldSchedule();
}
async function ldLoad(){
 const tg=tgInit();
 const route=String(tg.start||new URLSearchParams(location.search).get('app')||'');
 if(!route.startsWith('lodge')&&
     document.getElementById('lodge').classList.contains('hidden'))return;
 // Never-blank loader: show our own panel even if a stale cached
 // flip7.js router loaded, and say we are loading straight away.
 document.getElementById('lodge').classList.remove('hidden');
 const synced=document.getElementById('synced');
 if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 try{guideKey='lodge';}catch(e){}
 if(!tg.id){document.getElementById('ldTurn').textContent='Open as Telegram Mini App via the bot link.';return;}
 LDG.init=tg.init;
 if(!LDG.board)document.getElementById('ldTurn').textContent=
  '🏔️ Lodge — ⏳ caricamento…';
 const qp=new URLSearchParams(location.search);
 const pref=ldChatId(tg.start)||ldChatId(qp.get('app'))||parseInt(qp.get('chat_id'),10)||ldChatId(tg.chat_instance);
 // A failed mygames call must not blank the panel -- fall through
 // to the direct game/create lookup for this chat.
 let mine=[];
 try{
  const r=await ldApi('/api/lodge/mygames?init_data='+encodeURIComponent(tg.init));
  mine=r.games||[];
 }catch(e){mine=[];}
 let pick=mine.find(g=>g.chat_id===pref)||mine.find(g=>g.phase!=='game_end')||mine[0];
 try{
 if(!pick&&pref){
  // FB-0195: spectate the chat's game first (Fugu pattern) — without
  // this a spectator falls through to create and, after game_end,
  // spawns a brand-new game in the group.
  const spec=await ldApi('/api/lodge/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
  if(spec.ok)pick={chat_id:pref};
 }
 if(pick)await ldSelect(pick.chat_id||pref);
 else if(pref){
  const cr=await ldApi('/api/lodge/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
  if(cr.game)await ldSelect(cr.game.chat_id||pref);
  else{ldLog('⛔ '+(cr.error||'create failed'));ldLoadError();}
 }else document.getElementById('ldTurn').textContent='No Lodge game yet — send /lodge in a chat.';
 }catch(e){ldLoadError();}
}
async function ldSelect(chat_id){
 if(!chat_id){ldLoadError();return;}
 LDG.chat_id=chat_id;await ldRefresh();
 if(LDG.timer)clearInterval(LDG.timer);LDG.timer=setInterval(ldRefresh,3000);
}
async function ldRefresh(){
 if(!LDG.chat_id||LDG.replaying)return; // poll must not stomp a replay
 const q='?chat_id='+encodeURIComponent(LDG.chat_id)+'&init_data='+encodeURIComponent(LDG.init);
 let r;
 try{r=await ldApi('/api/lodge/game'+q);}
 catch(e){ldLoadError();return;}
 if(r.game){LDG.board=r.game;try{ldRender();}catch(e){ldLoadError();}}
 else ldLoadError();
}
async function ldMove(action,extra){
 if(LDG.replaying)return; // input locked while the NPC turn ticks through
 LDG.why=null;LDG.whyGuest=null;
 const body=Object.assign({chat_id:LDG.chat_id,action:action,init_data:LDG.init},extra||{});
 const r=await ldApi('/api/lodge/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 if(r.error)ldLog('⛔ '+r.error);
 if(r.game)LDG.animNext=true; // own move / replay frames animate
 if(r.game&&r.npc_replay&&r.npc_replay.length>2){
  // Events log after the replay: the log would spoil the very
  // builds/guests the ticks are showing.
  ldReplay(r.npc_replay,r.game,r.events||[]);return;}
 if(r.events)r.events.forEach(e=>ldLog(e));
 if(r.game){LDG.board=r.game;ldRender();}
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; LDG.replaying locks input and suppresses the poll.
function ldReplay(frames,finalBoard,events){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{LDG.board=b;},
  render:ldRender,
  maxTotalMs:LDG_REPLAY_MAX_MS,
  onStart:()=>{LDG.replaying=true;LDG.animNext=true;LDG.sel=null;LDG.why=null;LDG.whyGuest=null;},
  onDone:()=>{LDG.replaying=false;
   (events||[]).forEach(e=>ldLog(e));}});}
function ldAmenityInfo(n){
 // FB-0204: amenity names/VP/effect text come from the catalog the
 // board JSON already carries (board.amenity_catalog).
 const cat=(LDG.board&&LDG.board.amenity_catalog)||[];
 for(let i=0;i<cat.length;i++)if(cat[i].id===n)return cat[i];
 return null;
}
// FB-0204: tiles show their description underneath, always, and grow
// on hover (see .ldtile:hover in flip7.html). `tile` is a tile number
// or a board_json object (display room dict, amenity_info dict, or
// player cell dict); `floor` is the floor the tile sits on, when known.
// Before this fix the display rooms were passed as objects and every
// one rendered the same [0,0] sprite — the color was never read.
// `opts` (FB-0203) is an optional {cls, attrs} for the wrap span —
// tap-to-build marks tappable display tiles with it.
function ldTile(tile,floor,opts){
 if(tile===null||tile===undefined)return '<span class="ldempty"></span>';
 const t=(typeof tile==='object')?tile:null;
 const num=t?t.tile:tile;
 if(!num)return '<span class="ldempty"></span>';
 let name='Room',pos,desc='';
 if(num>=900){
  const n=num%100;
  const info=(t&&t.amenity)||(t&&t.name?t:null)||ldAmenityInfo(n);
  pos=LD_AMENITY_POS[n]||[0,0];
  name=info?info.name:('Amenity '+n);
  desc=escapeHtml(name)+' · '+(info?info.vp:'?')+' VP'+(info&&info.text?'<br>'+escapeHtml(info.text):'');
 }else{
  const c=(t&&t.color)||Math.floor(num/100);
  pos=LD_ROOM_POS[c]||[0,0];
  const cname=(t&&t.color_name)||({1:'Purple',2:'Yellow',3:'Green',4:'Blue',5:'Red'}[c]);
  const cicon=(t&&t.color_icon)||'';
  name=cname+' room';
  // FB-0207: no "· F<n>" here — the floor is the row's label now (see
  // ldRender), so the caption stays one line ("🟣 purple") and never
  // wraps into the next tile's caption.
  desc=escapeHtml((cicon?cicon+' ':'')+cname);
 }
 // FB-0207: amenities get the wider .ldamen wrap (name · VP + effect
 // text need the room), rooms keep the narrow wrap.
 const amenCls=(num>=900)?' ldamen':'';
 return '<span class="ldtilewrap'+amenCls+(opts&&opts.cls?' '+opts.cls:'')+'"'+(opts&&opts.attrs?' '+opts.attrs:'')+'><span class="ldtile" title="'+escapeHtml(name)+'" style="background-position:'+(pos[0]*25)+'% '+(pos[1]*20)+'%"></span><span class="ldtiledesc">'+desc+'</span></span>';
}
function ldGuest(info,opts){
 if(!info)return '';
 const pair=Math.floor(info.id/10),variant=info.id%10,row=LD_GUEST_ROW[pair];
 const sprite=(row===undefined)?'':('<span class="ldgsprite" style="background-position:-'+(variant*LD_GUEST_W)+'px -'+(row*LD_GUEST_H)+'px"></span>');
 // FB-0212: show the preference AND its value ("F2 (+2)") — Annalisa
 // read "F2" as a placement requirement, but the rulebook (p.8) makes
 // it a preference: any matching room works, +2 only on floor 2.
 return '<span class="ldguest'+(opts&&opts.cls?' '+opts.cls:'')+'"'+(opts&&opts.attrs?' '+opts.attrs:'')+'>'+sprite+escapeHtml(info.colors_text||'')+' F'+info.floor+' (+'+info.floor+')</span>';
}
// FB-0209: the ski lift board (sources/lodge/bga/lifts.webp, shipped
// as assets/lodge/images/lodge-lifts.webp) was never rendered —
// Annalisa asked why the lifts aren't on the board. BGA shows the
// same strip next to the room display, with the First Player Token on
// it; the token belongs to g.first_player (board_json now carries it).
// FB-0211: she voted the first version "not fixed" and sent the BGA
// table as reference — on BGA the strip is the LEFT COLUMN of the room
// grid, one chair per floor row, not a block above it. So ldLift is
// the column; ldRender puts it beside the rows (see .ldroomgrid).
// FB-0213: the strip natively has level 4 at the top and 1 at the
// bottom, which now matches the rows (F4 top, F1 bottom) — no flip.
function ldLift(g){
 const fp=(g.players||[])[g.first_player||0];
 const name=fp?escapeHtml(fp.name):'—';
 return '<div class="ldlift"><span class="ldliftboard" title="Ski Lift — one chair per floor"></span>'+
  '<span class="ldliftinfo">🚡 Ski Lift<br>🎿 First player: '+name+'</span></div>';
}
// FB-0219: the elevator door for one floor, as the first cell of
// that floor's row. FB-0217 put the elevator in a strip beside the
// grid; Annalisa circled slot 0 — the engine's elevator slot
// (lodge.py: "The elevator is slot 0") — and asked for the elevator
// to appear in that first column of cells. The sheet's right half
// holds the four doors, 4 at the top to 1 at the bottom, matching
// the F4-on-top rows; the inline background-position picks the
// floor's quarter (see .ldelevatorcell in flip7.html for the scale).
function ldElevatorCell(floor){
 return '<span class="ldelevatorcell" title="🛗 Elevator — rooms build to its right" style="background-position:-48px -'+((4-floor)*64)+'px"></span>';
}
// FB-0203: tap-to-build / tap-to-place (Albert's UX rule: the board is
// the UI, not buttons — more than ~5 buttons means the design is
// wrong). The board JSON already sends structured options, so the
// grouping happens here in JS, no engine change. Selection lives in
// LDG.sel: {kind:'build', tile} or {kind:'guest', source, guest};
// ghosts are that selection's legal destination slots in the actor's
// lodge. Build options group by tile; guest options group by
// source:guest id. Everything else (refresh, End turn) stays a button.
function ldGroupOptions(g){
 const build={},guests={},other=[];
 (g.options||[]).forEach(o=>{
  if(o.action==='build_room'||o.action==='build_amenity'){
   (build[o.params.tile]=build[o.params.tile]||[]).push(o);
  }else if(o.action==='place_guest'){
   const k=o.params.source+':'+o.params.guest;
   (guests[k]=guests[k]||[]).push(o);
  }else other.push(o);
 });
 return {build:build,guests:guests,other:other};
}
function ldTargetsForSel(groups){
 const s=LDG.sel;if(!s)return [];
 if(s.kind==='build')return groups.build[s.tile]||[];
 return groups.guests[s.source+':'+s.guest]||[];
}
function ldValidateSel(groups){
 // The 3 s refresh re-renders from the server board; drop a selection
 // whose options are gone (e.g. the move already landed).
 if(LDG.sel&&ldTargetsForSel(groups).length===0)LDG.sel=null;
}
function ldTapTileOpts(groups,tile){
 if(tile===null||tile===undefined)return null;
 const mark='data-ld-dtile="'+tile+'"';
 if(!groups||!groups.build[tile])return {attrs:mark};
 const sel=LDG.sel&&LDG.sel.kind==='build'&&LDG.sel.tile===tile;
 return {cls:'ldtap'+(sel?' ldsel':''),attrs:'data-ldtile="'+tile+'" '+mark};
}
function ldTapGuestOpts(groups,source,gid){
 if(gid===null||gid===undefined)return null;
 const mark='data-ld-guest="'+source+':'+gid+'"';
 if(!groups||LDG.replaying)return {attrs:mark};
 if(groups.guests[source+':'+gid]){
  const sel=LDG.sel&&LDG.sel.kind==='guest'&&LDG.sel.source===source&&LDG.sel.guest===gid;
  return {cls:'ldtap'+(sel?' ldsel':''),attrs:'data-ldguest="'+source+':'+gid+'" '+mark};
 }
 // FB-0210: before building, no place_guest option exists, so guests
 // rendered with no data-ldguest at all — tapping one did nothing and
 // Annalisa reported she couldn't click guests to place them. The
 // rulebook is explicit (build a room/amenity first, THEN you may place
 // guests), so keep guests tappable pre-build and explain the order on
 // tap instead of leaving them dead. Spectators/non-actors get null
 // here because can_act is false for them.
 const b=LDG.board;
 if(!b||!b.can_act||!b.turn)return {attrs:mark};
 if(!b.turn.built)
  return {cls:'ldtap',attrs:'data-ldguest="'+source+':'+gid+'" data-ldwhy="build" '+mark};
 // FB-0214: after building, a guest with no legal rooms did the same
 // thing — no data-ldguest, dead tap, no explanation — and Annalisa
 // reported she couldn't place the guest during her turn even though
 // she had built. A guest needs two empty adjacent rooms of its two
 // colours, and from one starting room plus one built room most guests
 // don't fit (in 200 simulated fresh games, no guest fit at all in
 // 68%). Keep it tappable and explain what pair it needs on tap.
 return {cls:'ldtap',attrs:'data-ldguest="'+source+':'+gid+'" data-ldwhy="notargets" '+mark};
}
function ldButton(label,fn){
 const b=document.createElement('button');b.type='button';b.className='primary';b.textContent=label;
 b.addEventListener('click',fn);return b;
}
// Display -> lodge flights: built room/amenity tile and placed
// guest fly from the display (or valet) into the lodge cell;
// display refills pop in.  Diff prev vs new board with sources
// captured before the rebuild (Harmonies pattern).  Only own-move
// and NPC-replay renders animate -- never load, lobby or poll.
function ldCaptureSrc(){
 const tiles=FX.snap('[data-ld-dtile]','data-ld-dtile');
 Object.entries(tiles).forEach(([t,snap])=>{LDG.tileMem[t]=snap;});
 const guests={};
 document.querySelectorAll('[data-ld-guest]').forEach(el=>{
  const gid=el.getAttribute('data-ld-guest').split(':')[1];
  const snap=FX.snapEl(el);
  if(snap&&!(gid in guests)){guests[gid]=snap;LDG.guestMem[gid]=snap;}});
 return {tiles:tiles,guests:guests,
  seats:FX.snap('[data-ld-player]','data-ld-player')};
}
function ldFlights(g,src){
 const prev=LDG.prevBoard;
 if(!prev||prev.phase==='lobby'||g.phase==='lobby')return;
 const pop=el=>{if(el&&!FX.reduced())el.classList.add('ld-pop');};
 const fly=(el,snap,i)=>{
  if(!el)return;
  if(!snap&&src.seats[i])snap={rect:src.seats[i].rect,html:el.outerHTML};
  if(!FX.flyTo(el,snap))pop(el);};
 const cellMap=p=>{
  const m={};
  (p.floors||[]).forEach((cells,f)=>(cells||[]).forEach(c=>{
   m[(f+1)+':'+c.slot]=c;}));
  return m;};
 (g.players||[]).forEach((p,i)=>{
  const q=(prev.players||[])[i]||{};
  const before=cellMap(q);
  Object.entries(cellMap(p)).forEach(([key,c])=>{
   const old=before[key];
   if(!old||old.tile!==c.tile)
    fly(document.querySelector('[data-ld-cell="'+i+':'+key+'"]'),
        src.tiles[c.tile]||LDG.tileMem[c.tile],i);
   else if(c.guest&&(!old.guest||old.guest.id!==c.guest.id))
    fly(document.querySelector('[data-ld-cellguest="'+i+':'+key+'"]'),
        src.guests[c.guest.id]||LDG.guestMem[c.guest.id],i);
  });
  // A guest taken into the valet flies there from the display.
  if(p.valet&&(!q.valet||q.valet.id!==p.valet.id))
   fly(document.querySelector('[data-ld-valet="'+i+'"] .ldguest'),
       src.guests[p.valet.id],i);
 });
 // Display refill (build/refresh) pops in.
 const oldTiles=new Set();
 ((prev.display||{}).rooms||[]).forEach(row=>(row||[])
  .forEach(r=>{if(r)oldTiles.add(r.tile);}));
 ((prev.display||{}).amenities||[])
  .forEach(a=>{if(a)oldTiles.add(a.tile);});
 document.querySelectorAll('[data-ld-dtile]').forEach(el=>{
  if(!oldTiles.has(parseInt(el.getAttribute('data-ld-dtile'),10)))
   pop(el);});
 const oldGuests=new Set(((prev.display||{}).guests||[])
  .filter(Boolean).map(gu=>gu.id));
 document.querySelectorAll('#ldDisplay [data-ld-guest]').forEach(el=>{
  const gid=parseInt(el.getAttribute('data-ld-guest').split(':')[1],10);
  if(!oldGuests.has(gid))pop(el);});
}
function ldFinish(g,animate,src){
 if(animate)ldFlights(g,src);
 LDG.prevBoard=g;
 if(!LDG.replaying)LDG.animNext=false;
}
function ldRender(){
 const g=LDG.board;if(!g)return;
 const animate=LDG.animNext||LDG.replaying;
 const flightSrc=animate?ldCaptureSrc():null;
 // Frames say the NPC is to act (can_act is true: a human may play
 // its seat); while replaying there are no options at all - no tap
 // targets, ghosts or buttons - until the ticks settle.
 const groups=LDG.replaying?{build:{},guests:{},other:[]}:ldGroupOptions(g);
 ldValidateSel(groups);
 // FB-0210: once the player has built, the "build first" explanation
 // no longer applies — guests are tappable for real now.
 if(LDG.why==='build-first'&&g.turn&&g.turn.built)LDG.why=null;
 // FB-0214: drop a stale "this guest doesn't fit" explanation once
 // the guest gains legal rooms (a new build/refresh) or leaves the
 // display/valet (a refresh swapped it out).
 if(LDG.why==='no-targets'&&LDG.whyGuest){
  const wg=LDG.whyGuest;
  const has=(groups.guests[wg.source+':'+wg.guest]||[]).length>0;
  const vid=((g.players[g.actor]||{}).valet||{}).id;
  const gone=wg.source==='valet'
   ?vid!==wg.guest
   :!(g.display.guests||[]).some(gu=>gu&&gu.id===wg.guest);
  if(has||gone){LDG.why=null;LDG.whyGuest=null;}
 }
 const turn=document.getElementById('ldTurn'),display=document.getElementById('ldDisplay'),
  players=document.getElementById('ldPlayers'),actions=document.getElementById('ldActions'),
  join=document.getElementById('ldJoin'),npc=document.getElementById('ldNpc'),
  start=document.getElementById('ldStart'),rematch=document.getElementById('ldRematch'),
  howto=document.getElementById('ldHowTo');
 [join,npc,start,rematch,howto].forEach(el=>el.classList.add('hidden'));
 actions.innerHTML='';
 document.getElementById('ldLog').textContent=(g.log||[]).join('\n');
 const names=g.players.map((p,i)=>escapeHtml(p.name)+' <b>'+p.guest_total+'🚶</b> '+(p.score||0)+'🏆'+(i===g.actor?' · <b>turn</b>':'')).join(' · ');
 if(LDG.replaying){const actor=g.players[g.actor];
  turn.innerHTML=escapeHtml((actor&&actor.npc)?actor.name:'🤖 NPC')+' is playing… tap to skip';}
 else if(g.phase==='lobby')turn.innerHTML=seatLobby('ld',g,1);
 else if(g.phase==='game_end')turn.innerHTML='🏆 '+escapeHtml((g.players[g.winner]||{}).name||'Winner')+' wins! · '+names;
 else turn.innerHTML='🏔️ Round '+g.round+(g.final?' (FINAL)':'')+(g.can_act?' · <b>your move</b>':'')+' · '+names;
 if(g.phase==='lobby'){display.innerHTML='';players.innerHTML='';}
 else {
  // FB-0207: one floor per full-width row, labelled F1-F4 at its start
  // — before this the four rows flowed side by side in the flex
  // .lddisplay and all 16 tiles squeezed into one strip.
  // FB-0211: the lift column sits to the LEFT of the rows, as on BGA
  // (ldroomgrid), one chair per floor row.
  // FB-0213: F1 is the LOWEST floor — rows run F4 at the top down to
  // F1 at the bottom, as on BGA (the video had them upside down).
  // The floor label stays tied to the row's index in display.rooms.
  let html='<div class="ldlabel">🏗️ Rooms</div><div class="ldroomgrid">'+ldLift(g)+'<div class="ldrows">';
  (g.display.rooms||[]).map((row,i)=>[row,i+1]).reverse().forEach(pair=>{const row=pair[0],fl=pair[1];html+='<div class="ldrow"><span class="ldlabel" style="width:22px;margin:0">F'+fl+'</span>'+(row||[]).map(r=>ldTile(r,fl,ldTapTileOpts(groups,r&&r.tile))).join('')+'</div>';});
  html+='</div></div>';
  html+='<div class="ldlabel">🚶 Guests</div>'+(g.display.guests||[]).map(gu=>ldGuest(gu,ldTapGuestOpts(groups,'display',gu&&gu.id))).join('');
  html+='<div class="ldlabel">🎁 Amenities</div>'+(g.display.amenities||[]).map(a=>ldTile(a,undefined,ldTapTileOpts(groups,a&&a.tile))).join('');
  html+='<div class="ldlabel">🛍️ Bags: rooms '+g.bags.rooms+' · guests '+g.bags.guests+' · amenities '+g.bags.amenities+'</div>';
  display.innerHTML=html;
  players.innerHTML=g.players.map((p,i)=>{
   let maxSlot=1;(p.floors||[]).forEach(cells=>(cells||[]).forEach(c=>{if(c.slot>maxSlot)maxSlot=c.slot;}));
   // FB-0203: the actor's legal destinations for the current selection.
   const myTargets=(i===g.actor)?ldTargetsForSel(groups):[];
   const targetByKey={};myTargets.forEach(o=>{targetByKey[o.params.floor+':'+o.params.slot]=o.code;});
   let ph='<div class="ldplayer" data-ld-player="'+i+'"><b>'+escapeHtml(p.name)+'</b>'+(i===g.actor?' · <b>turn</b>':'')+
    ' · 🚶'+p.guest_total+' · floor bonus '+p.floor_bonus+' · amenity '+p.amenity_points+
    ' · 🏆'+p.score+' · 🔄'+p.refresh_tokens+' · valet <span data-ld-valet="'+i+'">'+ldGuest(p.valet,(i===g.actor)?ldTapGuestOpts(groups,'valet',p.valet&&p.valet.id):{attrs:'data-ld-guest="valet:'+(p.valet&&p.valet.id)+'"'})+'</span><div>';
   // FB-0213: the lodge is a tower — F1 at the bottom, F4 at the top
   // (the video had F1 on top). Iterate floors top-down so the first
   // rendered row is F4 and the last is F1, as on BGA.
   // FB-0219: the elevator is the first cell of each floor row
   // (ldElevatorCell, slot 0) — rooms build only to its right.
   ph+='<div class="ldrows">';
   for(let f=3;f>=0;f--){
    const bySlot={};(p.floors[f]||[]).forEach(c=>bySlot[c.slot]=c);
    // A build slot can sit one past the row's last cell (e.g. F1 S2
    // extends the ground floor), so the row stretches to cover it.
    let rowMax=maxSlot;
    myTargets.forEach(o=>{if(o.params.floor===f+1&&o.params.slot>rowMax)rowMax=o.params.slot;});
    ph+='<div class="ldrow"><span class="ldlabel" style="width:22px;margin:0">F'+(f+1)+'</span>';
    for(let s=0;s<=rowMax;s++){
     // Slot 0 is the elevator (engine: slot 0, rooms at 1+) — it is
     // never a room and never a build target, so it always renders
     // the door for this floor instead of an empty cell.
     if(s===0){ph+=ldElevatorCell(f+1);continue;}
     const c=bySlot[s];
     const code=targetByKey[(f+1)+':'+s];
     if(!c)ph+=code?'<span class="ldempty ldghost" data-ldcode="'+code+'"></span>':'<span class="ldempty"></span>';
     else ph+='<span class="ldcell'+(code?' ldghost" data-ldcode="'+code:'')+'" data-ld-cell="'+i+':'+(f+1)+':'+s+'">'+ldTile(c,f+1)+ldGuest(c.guest,c.guest?{attrs:'data-ld-cellguest="'+i+':'+(f+1)+':'+s+'"'}:null)+'</span>';
    }
    ph+='</div>';
   }
   ph+='</div>';
   ph+='</div></div>';return ph;
  }).join('');
  // FB-0203: tap a display tile/guest to select it, tap a ghost slot
  // in your lodge to place it. Spectators and non-actors get no
  // data-ldtile / data-ldguest / .ldghost at all (groups is empty for
  // them), so nothing here is tappable for them.
  display.querySelectorAll('[data-ldtile]').forEach(el=>{
   el.addEventListener('click',()=>{
    const tile=parseInt(el.dataset.ldtile,10);
    LDG.why=null;LDG.whyGuest=null;
    LDG.sel=(LDG.sel&&LDG.sel.kind==='build'&&LDG.sel.tile===tile)?null:{kind:'build',tile:tile};
    ldRender();
   });
  });
  document.querySelectorAll('#ldDisplay [data-ldguest], #ldPlayers [data-ldguest]').forEach(el=>{
   el.addEventListener('click',()=>{
    const parts=el.dataset.ldguest.split(':');
    const source=parts[0],guest=parseInt(parts[1],10);
    const targets=groups.guests[source+':'+guest]||[];
    if(targets.length){
     // A guest with legal slots: select it (tap again to cancel).
     LDG.why=null;LDG.whyGuest=null;
     LDG.sel=(LDG.sel&&LDG.sel.kind==='guest'&&LDG.sel.source===source&&LDG.sel.guest===guest)?null:{kind:'guest',source:source,guest:guest};
    }else if(el.dataset.ldwhy==='build'){
     // FB-0210: pre-build tap — no slots yet, so explain the order
     // instead of silently doing nothing.
     LDG.why='build-first';LDG.whyGuest=null;
    }else if(el.dataset.ldwhy==='notargets'){
     // FB-0214: built, but this guest has no legal rooms — explain
     // what pair of rooms it needs instead of a dead tap.
     LDG.why='no-targets';LDG.whyGuest={source:source,guest:guest};
    }else return;
    ldRender();
   });
  });
  players.querySelectorAll('.ldghost').forEach(el=>{
   el.addEventListener('click',()=>{
    const code=el.dataset.ldcode;
    LDG.sel=null;
    ldMove('move',{code:code});
   });
  });
 }
 if(g.phase==='lobby'){
  if(!LDG.replaying){
   if(!g.is_player)join.classList.remove('hidden');
   else {npc.classList.remove('hidden');start.classList.remove('hidden');}
   howto.classList.remove('hidden');}
  ldFinish(g,animate,flightSrc);
  return;
 }
 if(g.phase==='game_end'){if(!LDG.replaying)rematch.classList.remove('hidden');
  ldFinish(g,animate,flightSrc);return;}
 if(!g.can_act||LDG.replaying){ldFinish(g,animate,flightSrc);return;}
 // FB-0203: build and guest-placement options are tap-to-place on the
 // board now, not buttons — only refresh and End turn stay here.
 const hint=document.createElement('div');hint.className='ldhint';
 if(LDG.why==='build-first')hint.textContent='👆 First build a room or amenity — then you can place guests.';
 else if(LDG.why==='no-targets'&&LDG.whyGuest){
  // FB-0214: name the pair this guest needs, so the player sees why
  // it won't place — the guest's colours are in colors_text.
  const wg=LDG.whyGuest;
  const selg=(wg.source==='valet'?(g.players[g.actor]||{}).valet:(g.display.guests||[]).find(gu=>gu&&gu.id===wg.guest));
  hint.textContent=selg?('👆 This guest '+selg.colors_text+' needs two empty rooms side by side, one of each of its colours — your lodge doesn\'t have that pair yet.'):'👆 This guest has nowhere to go right now.';
 }
 else if(LDG.sel&&LDG.sel.kind==='build')hint.textContent='👆 Tap a glowing slot in your lodge to build there.';
 else if(LDG.sel&&LDG.sel.kind==='guest'){
  // FB-0212: state the preference out loud — the guest prefers its
  // floor (+N there) but any matching room works (rulebook p.8).
  const selg=(LDG.sel.source==='valet'?(g.players[g.actor]||{}).valet:(g.display.guests||[]).find(gu=>gu&&gu.id===LDG.sel.guest));
  const fl=selg?selg.floor:null;
  hint.textContent=fl?('👆 Tap a glowing room to place the guest — prefers F'+fl+' (+'+fl+' bonus there; any matching room works).'):'👆 Tap a glowing room to place the guest — tap the guest again to cancel.';
 }
 else if(Object.keys(groups.build).length)hint.textContent='👆 Tap a room or amenity above to build it — then you can place a guest.';
 else if(Object.keys(groups.guests).length)hint.textContent='👆 Tap a guest above (or your valet), then tap a room it can visit.';
 else if(g.turn&&g.turn.built)hint.textContent='No guest fits your rooms right now — a guest needs two empty adjacent rooms of its colours.';
 if(hint.textContent)actions.appendChild(hint);
 if(LDG.sel){
  const targets=players.querySelectorAll('.ldghost');
  if(targets.length)actions.appendChild(ldButton('Show spots ('+targets.length+')',
   ()=>targets[0].scrollIntoView({block:'center',inline:'nearest'})));
  actions.appendChild(ldButton('Cancel selection',()=>{
   LDG.sel=null;LDG.why=null;LDG.whyGuest=null;ldRender();
  }));
 }else{
  const refresh=groups.other.filter(o=>o.action==='refresh_rooms');
  if(refresh.length){
   const row=document.createElement('div');
   row.className='ldrefresh';
   row.textContent='Refresh rooms ('+g.players[g.actor].refresh_tokens+' left)';
   refresh.forEach(o=>{
    const button=ldButton('F'+o.params.floor,()=>ldMove('move',{code:o.code}));
    button.setAttribute('aria-label',o.label);
    row.appendChild(button);
   });
   actions.appendChild(row);
  }
  groups.other.filter(o=>o.action!=='refresh_rooms').forEach(o=>
   actions.appendChild(ldButton(o.label,()=>ldMove('move',{code:o.code}))));
 }
 ldFinish(g,animate,flightSrc);
}
document.getElementById('ldJoin').addEventListener('click',()=>ldMove('join'));
document.getElementById('ldNpc').addEventListener('click',()=>ldMove('join_npc'));
document.getElementById('ldStart').addEventListener('click',()=>ldMove('start'));
document.getElementById('ldHowTo').addEventListener('click',()=>{
 try{
  if(window.Telegram&&Telegram.WebApp&&Telegram.WebApp.openLink)
   Telegram.WebApp.openLink(LDG_HOW_TO_PLAY_URL);
  else window.open(LDG_HOW_TO_PLAY_URL,'_blank');
 }catch(e){window.open(LDG_HOW_TO_PLAY_URL,'_blank');}
});
document.getElementById('ldRematch').addEventListener('click',()=>ldMove('rematch'));
ldLoad();
