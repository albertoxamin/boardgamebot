// Spots Mini App (synced, initData auto-login). Loaded by flip7.html router.

const SPOTS_HOW_TO_PLAY_URL = 'https://youtu.be/I5c3HI46qpM?si=JeiYy8wfRDMUBAPG';
// FB-0177: the steps printed on each trick tile, transcribed from the real
// tile art in assets/spots/images/spots_tiles/ — shown under the tile so
// the small print is readable without squinting at the card.
const SP_TILE_DESC = {
  'beg': "Take 1 treat. THEN Take 1 more treat for each 🐾 on your dog cards.",
  'bolt': "Set aside 3-12 dice. THEN Roll 1 of these at a time. You may stop early if you have at least as many 🐾 as dice left to roll.",
  'chase': "Roll 1 die. You may repeat this trick as many times as you want, but each time roll 1 more die than you just did (2, 3, 4…).",
  'chew': "Double your treats. THEN Take 1 more treat.",
  'dig': "For each 🐾 on your dog cards, you may raise or lower any player's buried die by 1. (Lowering a 1 discards the die.) THEN Roll 2 dice.",
  'dogpile': "Roll 2 dice along with 1 more die taken from either your buried dice or dog cards. You may repeat this step as many times as you want.",
  'fetch': "Roll 8 dice. Choose a number you rolled, and place or bury all dice of that number. Discard the rest.",
  'gobble': "Take 7 treats. THEN Return 1 treat for each spot in your highest unfilled space.",
  'guard': "Name a number and roll 4 dice. Discard any dice greater than the number you named. Place or bury the rest.",
  'howl': "If you have fewer than 6 dog cards, draw the top card of the dog deck and add it to your pack. THEN Roll 1 die.",
  'hunt': "Roll 2 dice along with 1 more die for each 🐾 on your dog cards. Place or bury 2 of the dice. Discard the rest.",
  'play-dead': "Roll 1 die. THEN If you buried the die without busting, take 1 treat for each spot showing on the die.",
  'retrieve': "Take 1 die and set it to any number shown on the top card of the dog deck. Place or bury it. THEN Roll 2 dice.",
  'roll-over': "Roll all your buried dice and then place or rebury them. THEN You may roll 1 die.",
  'run': "Roll 3 dice. THEN You may roll 1 die. You may repeat this second step as many times as you want.",
  'scavenge': "Roll 4 dice. You may discard any dice lower than the total number of spots on all your buried dice. Place or bury the rest.",
  'search': "Roll 7 dice. If you can, place or bury a set of dice showing a total of exactly 8 spots. Discard the rest.",
  'sprint': "Roll 1 die for each of your dog cards that has an unfilled space. You may repeat this trick as many times as you want.",
  'stay': "Take 1 treat for each facedown trick tile other than this one.",
  'track': "Roll 3 dice. THEN If you spend treats to reroll the result, you may choose to reroll only some of the dice.",
  'trot': "You may move 1 die on your dog cards to any other space, changing the number if needed. THEN Roll 2 dice.",
  'walk': "Roll 2 dice. THEN You may roll 1 die."
};
function spTileName(slug) {
  return String(slug || '').split('-').map(w => w ? w[0].toUpperCase() + w.slice(1) : w).join(' ');
}
function spTileDesc(slug) { return SP_TILE_DESC[slug] || String(slug || ''); }
const SP={user_id:0,chat_id:null,board:null,timer:null,init:'',dieSel:null,rerollSel:new Set(),prev:null,flyInfo:null,replaying:false,prevBoard:null,anim:false};
// NPC replay ticks: a typical Spots NPC turn is ~5 frames (flat 700ms
// ticks), but repeat-trick chains and back-to-back NPCs can run past
// 20. Cap the whole replay at this budget - the shared stepper
// shrinks the per-frame tick to fit (floor 300ms), keeping every die
// visible. Tune here.
const SP_REPLAY_MAX_MS=5600;
function spCounts(b){let c={};(b.players||[]).forEach((p,i)=>{c['s:'+i+':score']=p.scored.length;c['s:'+i+':treats']=p.treats;});return c;}
function spOldRects(){let dice={},yards={},spots={};
 document.querySelectorAll('#spotsBoard .card .sdice[data-i]').forEach(el=>dice[el.dataset.i]=el.getBoundingClientRect());
 document.querySelectorAll('#spotsBoard .tyard[data-yard]').forEach(el=>yards[el.dataset.yard]=el.getBoundingClientRect());
 document.querySelectorAll('#spotsBoard .spotbox[data-dog][data-spot]').forEach(el=>spots[el.dataset.dog+':'+el.dataset.spot]=el.getBoundingClientRect());
 return {dice:dice,yards:yards,spots:spots};}
function spLog(s){let e=document.getElementById('spotsLog');if(e)e.textContent+=s+'\n';}
const DOG_ORDER=["leif-mudge-bucky","bristles","sundrop-nori","goliath","gumbo","bongo","pebble","wilbur","eloise","cabbage-taters-ham","honcho","ursula","mayor","burt","wolfgang","raya","doog","tolene","rogue","nutmeg","xerxes","rupert","louise","missy-maam","mirabelle","lil-beth","pierogi-gyota-momo","handsome","frankie","zipper","bitsy","gretchen"];
function spDogImg(dog,scored){
 let col=DOG_ORDER.indexOf(dog.slug); if(col<0)col=0;
 let row=Math.floor(col/8); col=col%8;
 return '<div class="sdog'+(scored?' scored':'')+'" style="background-position:-'+(col*96)+'px -'+(row*68)+'px" title="'+escapeHtml(dog.name)+'"></div>';}
function spApi(path, opts) { return window.apiJson(path, opts); }
// Never-blank loader (FB-0355 Solstis pattern): any load
// failure shows caricamento/riprovo and retries instead of
// leaving a blank panel.
function spSchedule(){if(SP.retry)clearTimeout(SP.retry);SP.retry=setTimeout(spLoad, window.retryMs(SP));}
function spLoadError(){if(!SP.board)document.getElementById('spotsTurn').textContent='🐶 Spots — ⏳ caricamento… riprovo tra pochi secondi.';spSchedule();}
async function spLoad(){
 let tg=tgInit();
 let route=String(tg.start||new URLSearchParams(location.search).get('app')||'');
 if(!route.startsWith('spots')&&document.getElementById('spots').classList.contains('hidden'))return;
 // Show our own panel even if a stale cached flip7.js router is
 // what loaded, and say we are loading straight away.
 document.getElementById('spots').classList.remove('hidden');
 let synced=document.getElementById('synced'); if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 try{guideKey='spots';}catch(e){}
 if(!tg.id){document.getElementById('spotsBoard').innerHTML='<div class="table lobby-note">Open as Telegram Mini App via the bot\'s Spots link.</div>';return;}
 SP.user_id=tg.id; SP.init=tg.init;
 if(!SP.board)document.getElementById('spotsTurn').textContent='🐶 Spots — ⏳ caricamento…';
 // A failed mygames call must not blank the panel -- fall through
 // to the direct game/create lookup for this chat.
 let mine=[];
 try{let r=await spApi('/api/spots/mygames?init_data='+encodeURIComponent(tg.init)); mine=r.games||[];}catch(e){mine=[];}
 let pref=parseInt(tg.start,10)||0; if(!pref && tg.chat_instance) pref=parseInt(tg.chat_instance,10)||0;
 if(tg.start && String(tg.start).startsWith('spots')) pref=parseInt(String(tg.start).slice(5),10)||pref;
 let appParam=new URLSearchParams(location.search).get('app');
 if(!pref && appParam){let a=String(appParam); pref=parseInt(a.startsWith('spots')?a.slice(5):a,10)||pref;}
 try{
  let pick=mine.find(g=>g.chat_id===pref);
  if(!pick && pref){let spec=await spApi('/api/spots/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
   if(spec.ok) pick={chat_id:pref};}
  if(!pick) pick=mine.find(g=>g.phase!=='game_end') || mine[0];
  if(pick) await spSelect(pick.chat_id);
  else if(pref){let cr=await spApi('/api/spots/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
   if(cr.game) await spSelect(cr.game.chat_id); else {spLog('⛔ '+(cr.error||'create failed'));spLoadError();}}
  else document.getElementById('spotsBoard').innerHTML='<div class="table lobby-note">No Spots game for you yet — send /spots in a chat, then open its Mini App link.</div>';
 }catch(e){spLoadError();}
}
async function spSelect(chat_id){SP.chat_id=chat_id; await spRefresh();
 if(SP.timer)clearInterval(SP.timer); SP.timer=setInterval(spRefresh,3000);}
async function spRefresh(){ if(!SP.chat_id||SP.replaying)return; // poll must not stomp a replay
 let r; try{r=await spApi('/api/spots/game?chat_id='+encodeURIComponent(SP.chat_id)+'&init_data='+encodeURIComponent(SP.init));}catch(e){spLoadError();return;}
 if(r.ok){SP.board=r.game; try{spRender();}catch(e){spLoadError();}} else spLoadError();}
function spLogEvents(events,game){
 (events||[]).forEach(e=>{spLog(e);let m=/🃏 Draws (.+?)\./.exec(e);
  if(m){let d=((game&&game.players)||[]).flatMap(p=>p.dogs||[]).find(x=>x.name===m[1]);
   if(d)FX.popup('<div class="small">🐕 New dog!</div>'+spDogImg(d,false)+'<b>'+escapeHtml(d.name)+'</b>');}});}
async function spMove(action,extra){
 if(SP.replaying)return; // input locked while the NPC turn ticks through
 let body=Object.assign({chat_id:SP.chat_id,action:action,init_data:SP.init},extra||{});
 let r=await spApi('/api/spots/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(r.error){spLog('⛔ '+r.error);SP.flyInfo=null;}
  if(r.game&&r.npc_replay&&r.npc_replay.length>2){
   // Events log after the replay: the log (and the new-dog popup)
   // would spoil the very placements the ticks are showing.
   spReplay(r.npc_replay,r.game,r.events||[],action);return;}
  spLogEvents(r.events,r.game);
  if(r.game){SP.anim=true; SP.board=r.game; SP.dieSel=(action==='place'&&r.game.trick&&r.game.trick.dice&&r.game.trick.dice.length)?0:null; SP.rerollSel=new Set(); spRender();}}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; SP.replaying locks input and suppresses the poll.
function spReplay(frames,finalBoard,events,action){
 SP.flyInfo=null;
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{SP.board=b;},
  render:()=>{SP.anim=true; spRender();},
  maxTotalMs:SP_REPLAY_MAX_MS,
  onStart:()=>{SP.replaying=true;SP.dieSel=null;SP.rerollSel=new Set();},
  onDone:()=>{SP.replaying=false;
   SP.dieSel=(action==='place'&&finalBoard.trick&&finalBoard.trick.dice&&finalBoard.trick.dice.length)?0:null;
   SP.rerollSel=new Set();spLogEvents(events,finalBoard);}});}
// Die flights via prev-board diff: every newly placed/buried
// die flies FX.flyTo from the dice pool to its dog spot/yard -
// own move and each NPC replay frame alike (before, only the
// human's own tap flew, via flyInfo). New/scored dogs pop.
// Only own move + replay frames (SP.anim), never load/lobby/poll.
function spFlights(b,rects){
 let prev=SP.prevBoard;
 if(!prev||prev.phase==='lobby'||b.phase==='lobby')return;
 if((prev.players||[]).length!==(b.players||[]).length)return;
 // Pool dice before the rebuild, queued by face value.
 let pool={};
 ((prev.trick&&prev.trick.dice)||[]).forEach((v,i)=>{
  let r=rects.dice[String(i)];
  if(r)(pool[v]=pool[v]||[]).push(r);});
 let takePool=v=>(pool[v]&&pool[v].length)?pool[v].shift():null;
 let dieSnap=(rect,v)=>rect?{rect:rect,
  html:'<img class="sdice" src="/assets/spots/images/spots_dice/'+v+'.png" alt="die '+v+'">'}:null;
 (b.players||[]).forEach((p,i)=>{
  let q=prev.players[i];
  let prevDogs={};
  [...(q.dogs||[]),...(q.scored||[])].forEach(d=>prevDogs[d.iid]=d);
  [...(p.dogs||[]),...(p.scored||[])].forEach(d=>{
   let was=prevDogs[d.iid];
   let wrap=document.querySelector('[data-sp-dog="'+d.iid+'"]');
   if(!was){if(wrap)wrap.classList.add('sp-anim-pop');return;}
   if((q.dogs||[]).some(x=>x.iid===d.iid)&&
      (p.scored||[]).some(x=>x.iid===d.iid)&&wrap)
    wrap.classList.add('sp-anim-pop');
   Object.entries(d.placed||{}).forEach(([si,v])=>{
    if((was.placed||{})[si]!==undefined)return;
    let box=document.querySelector('#spotsBoard .spotbox[data-dog="'+
     d.iid+'"][data-spot="'+si+'"]');
    let dest=box&&box.querySelector('img');
    if(!dest)return;
    let from=takePool(v)||rects.yards[String(i)];
    FX.flyTo(dest,dieSnap(from,v));
   });
  });
  // Buried dice: yard grew -> the new dice fly pool -> yard.
  let before={};
  (q.yard||[]).forEach(v=>before[v]=(before[v]||0)+1);
  let yardImgs=document.querySelectorAll(
   '#spotsBoard .tyard[data-yard="'+i+'"] .yardice img');
  let seen={},destIdx=(q.yard||[]).length;
  (p.yard||[]).forEach(v=>{
   seen[v]=(seen[v]||0)+1;
   if(seen[v]<=(before[v]||0))return;
   let dest=yardImgs[destIdx++];
   if(dest)FX.flyTo(dest,dieSnap(takePool(v),v));
  });
 });
}
function spRender(){let b=SP.board; if(!b)return;
 let old=SP.prev,oldCounts=old&&old.counts||{},rects=spOldRects();
 let me=b.players.find(p=>p.user_id===SP.user_id);
 let cur=b.players[b.current_index];
 SP.spectating=b.is_player===false&&!(cur&&cur.npc);
 // Frames say the NPC is to act (a human may play its seat); the
 // replay locks input until it settles.
 let myTurn=(b.phase==='playing'&&cur&&(cur.user_id===SP.user_id||cur.npc)&&!b.pending&&!SP.replaying);
 let tiles='<div class="small"><b>Trick tiles</b> (tap one to do it — hover to enlarge, steps under each card)</div><div>'
  + b.tiles.map(t=>'<span class="tilewrap"><span class="tiley'+(t.faceup?'':' tilety')+'" data-slug="'+t.slug+'" title="'+escapeHtml(spTileName(t.slug)+' — '+spTileDesc(t.slug))+'"><img src="/assets/spots/images/spots_tiles/'+t.slug+'.jpg?v=2" alt="'+escapeHtml(t.slug)+'">'+(t.treat_on?'<div class="tiletreats">'+Array.from({length:t.treat_on},()=>'<img class="treatic" src="/assets/spots/images/treat.png" alt="treat">').join('')+'</div>':'')+'</span><span class="tiledesc"><b>'+escapeHtml(spTileName(t.slug))+'</b> — '+escapeHtml(spTileDesc(t.slug))+'</span></span>').join('') + '</div>';
 let seats=b.players.map((p,i)=>{
   let isTurn=b.current_index===i&&b.phase==='playing';
   return '<div class="lsdseat'+(isTurn?' current':'')+'" data-sp-seat="'+i+'"><div class="seat-head"><span><span class="avatar">'+escapeHtml(p.name.slice(0,1).toUpperCase())+'</span>'+escapeHtml(p.name)+'</span><span class="score"><span data-fx-count="s:'+i+':score">'+p.scored.length+'</span>/6🏅 · <span data-fx-count="s:'+i+':treats">'+p.treats+'</span>🦴</span></div>'
    +'<div style="display:flex;gap:8px;align-items:flex-start"><div class="tyard" data-yard="'+i+'" style="background-position:-'+(i*84)+'px 0" title="yard (buried dice)"><div class="yardice">'+(p.yard.length?p.yard.map(v=>'<img class="sdice" src="/assets/spots/images/spots_dice/'+v+'.png" alt="buried die '+v+'" title="buried die '+v+'" style="width:22px;height:23px">').join(''):'<span class="small" style="color:#fff">empty</span>')+'</div></div><div class="small">Yard total: '+p.yard.reduce((a,c)=>a+c,0)+' / bust at 8+</div></div>'
    +'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:4px">'
    + [...p.dogs, ...p.scored].sort((a,b)=>(a.pack??99)-(b.pack??99)).map(d=>{
        let isScored=p.scored.includes(d);
        return '<div style="flex:0 0 100px;'+(isScored?'opacity:.65':'')+'" data-sp-dog="'+d.iid+'" title="'+escapeHtml(d.name)+(isScored?' (scored)':'')+'">'+spDogImg(d,isScored)
        +(isScored?'':'<div>'+d.spots.map((s,si)=>{let filled=(d.placed||{})[si]!==undefined;
          return '<span class="spotbox'+(filled?' filled':'')+'" data-dog="'+d.iid+'" data-spot="'+si+'">'+(filled?'<img src="/assets/spots/images/spots_dice/'+d.placed[si]+'.png" alt="die '+d.placed[si]+'" style="width:24px;height:24px">':s)+'</span>';}).join('')+'</div>')+'</div>';}).join('')+'</div>'
    +(isTurn?'<div class="small"><b>▶ Turn</b></div>':'')+'</div>';}).join('');
 let pend=b.pending;
 let poolHtml='';
 let myPool=!!(me&&b.current_index===b.players.indexOf(me));
 if(pend&&pend.kind==='place'&&(myPool||SP.replaying)){
   // During a replay the pool is read-only: the NPC's dice leave it
   // one by one, no buttons, nothing to tap.
   let dice=(b.trick?b.trick.dice:[]);
   poolHtml='<div class="card" style="border-color:#f59e0b"><div class="small"><b>🎲 Dice to place:</b> '
    +(SP.replaying?escapeHtml((b.players[pend.player]||{}).name||'🤖 NPC')+' is placing…'
      :'tap a die, then tap a matching spot on a dog or your yard'+(b.trick&&b.trick.tile==='search'?' — place dice totalling exactly 8, then Done':''))
    +'</div><div>'
    + dice.map((v,i)=>'<img class="sdice'+(!SP.replaying&&SP.dieSel===i?' sel':'')+'" data-i="'+i+'" src="/assets/spots/images/spots_dice/'+v+'.png" alt="die '+v+'" title="die showing '+v+'">').join('')+'</div>'
    + (!SP.replaying&&SP.dieSel!==null&&dice[SP.dieSel]!==undefined&&me.yard.reduce((a,c)=>a+c,0)+dice[SP.dieSel]>7
       ?'<div class="small" style="color:#fca5a5">⚠️ Burying this die busts you (yard '+me.yard.reduce((a,c)=>a+c,0)+' + '+dice[SP.dieSel]+' = '+(me.yard.reduce((a,c)=>a+c,0)+dice[SP.dieSel])+')</div>':'')
    + (SP.replaying?'':'<button class="lsdchoice" id="spBury">⛏ Bury selected die in yard</button>'
    + (me.treats>0?'<button class="lsdchoice" id="spReroll">🎲 Reroll'+(b.trick&&b.trick.tile==='track'?' selected':' all')+' (1 treat)</button>':'')
    + (b.trick&&b.trick.tile==='search'?'<button class="lsdchoice" id="spDone">✅ Done (discard rest)</button>':''))
    +'</div>';
 }
 let lastRollHtml=b.last_roll?'<div class="small"><b>Last roll:</b> '+b.last_roll.map(v=>'<img class="sdice" src="/assets/spots/images/spots_dice/'+v+'.png" alt="die '+v+'" style="width:30px;height:32px">').join('')+'</div>':'';
 let scoreBtnHtml=(myTurn&&!b.trick&&(me?me.dogs.some(d=>Object.keys(d.placed||{}).length===d.spots.length):false))
   ?'<button class="hit" id="spScoreDyn" style="margin:6px 0">🏅 Score dogs</button>':'';
 let choiceHtml='';
 if(pend&&pend.kind!=='place'&&SP.replaying){
   // The NPC is answering its own choice; show who, no buttons.
   let pendPlayer=b.players[pend.player];
   choiceHtml='<div class="card"><b>⏳ '+(pendPlayer?escapeHtml(pendPlayer.name):'🤖 NPC')+' to choose…</b>'
    +'<div class="small">🤖 NPC is playing… tap to skip</div></div>';
 }else if(pend&&pend.kind!=='place'){
   let pendPlayer=b.players[pend.player];
   choiceHtml='<div class="card"><b>⏳ '+(pendPlayer?escapeHtml(pendPlayer.name):'')+' to choose:</b>'
    +(pend.options_detail||[]).map(o=>'<button class="lsdchoice" data-choice="'+escapeHtml(JSON.stringify(o.choice))+'">'
      +(pend.kind==='choose_number'&&Number.isInteger(o.choice)&&o.choice>=1&&o.choice<=6
         ?'<img class="sdice" src="/assets/spots/images/spots_dice/'+o.choice+'.png" alt="die '+o.choice+'" style="width:34px;height:36px;vertical-align:middle"> '+o.label
         :escapeHtml(o.label))+'</button>').join('')+'</div>';
 }
 let actionsBar=(poolHtml||choiceHtml||scoreBtnHtml)?'<div class="spots-actions">'+poolHtml+choiceHtml+scoreBtnHtml+'</div>':'';
 document.getElementById('spotsBoard').innerHTML='<div class="table" style="position:relative">'
  +(SP.spectating?'<div class="lobby-note">👁 Spectating — view only (join in Telegram to play)</div>':'')
  +actionsBar+lastRollHtml+tiles+seats+'</div>';
 let sdBtn=document.getElementById('spScoreDyn');
 if(sdBtn)sdBtn.addEventListener('click',()=>spMove('score'));
 document.querySelectorAll('.spots-actions [data-choice]').forEach(btn=>btn.addEventListener('click',()=>{
   let c=btn.dataset.choice; try{c=JSON.parse(c);}catch(e){}
   spMove('choice',{choice:c});}));
 // Trick tiles tap (choose a trick)
 if(myTurn && !b.trick){
   document.querySelectorAll('#spotsBoard .tiley').forEach(el=>{
     if(!el.classList.contains('tilety')) el.addEventListener('click',()=>spMove('trick',{tile:el.dataset.slug}));
   });
 }
 // Dice pool handlers (pool tray is inside the board, at the top)
 if(pend&&pend.kind==='place'&&myPool&&!SP.replaying){
   document.querySelectorAll('.card .sdice').forEach(el=>el.addEventListener('click',()=>{
     let i=parseInt(el.dataset.i);
     if(b.trick&&b.trick.tile==='track'){SP.rerollSel.has(i)?SP.rerollSel.delete(i):SP.rerollSel.add(i); el.classList.toggle('sel');}
     else {SP.dieSel=SP.dieSel===i?null:i; spRender();}
   }));
   let buryBtn=document.getElementById('spBury');
   if(buryBtn)buryBtn.addEventListener('click',()=>{if(SP.dieSel===null){spLog('Select a die first');return;} SP.flyInfo={die:(b.trick?b.trick.dice:[])[SP.dieSel],diePos:SP.dieSel,player:b.players.indexOf(me),kind:'yard'}; spMove('place',{die_pos:SP.dieSel,target:['yard']});});
   let rrBtn=document.getElementById('spReroll');
   if(rrBtn)rrBtn.addEventListener('click',()=>spMove('reroll',{indices:b.trick&&b.trick.tile==='track'?[...SP.rerollSel]:null}));
   let dnBtn=document.getElementById('spDone');
   if(dnBtn)dnBtn.addEventListener('click',()=>spMove('choice',{choice:'done'}));
   // yard tap = bury
   document.querySelectorAll('#spotsBoard .tyard').forEach(el=>el.addEventListener('click',()=>{
     if(parseInt(el.dataset.yard)!==b.players.indexOf(me))return; // only your own yard
     if(SP.dieSel===null){spLog('Select a die first');return;}
     SP.flyInfo={die:(b.trick?b.trick.dice:[])[SP.dieSel],diePos:SP.dieSel,player:b.players.indexOf(me),kind:'yard'}; spMove('place',{die_pos:SP.dieSel,target:['yard']});
   }));
   // dog spot taps
   document.querySelectorAll('#spotsBoard .spotbox').forEach(el=>el.addEventListener('click',()=>{
     let diePos=SP.dieSel;
     if(diePos===null||(b.trick?b.trick.dice:[])[diePos]===undefined){
       let dog=b.players.flatMap(p=>p.dogs).find(d=>d.iid===parseInt(el.dataset.dog));
       let need=dog?dog.spots[parseInt(el.dataset.spot)]:null;
       diePos=(b.trick?b.trick.dice:[]).findIndex(v=>v===need);
       if(diePos<0){spLog('No rolled die matches that spot ('+need+')');return;}
     }
     SP.flyInfo={die:(b.trick?b.trick.dice:[])[diePos],diePos:diePos,dog:parseInt(el.dataset.dog),spot:parseInt(el.dataset.spot),kind:'dog'}; spMove('place',{die_pos:diePos,target:['dog',parseInt(el.dataset.dog),parseInt(el.dataset.spot)]});
   }));
 }
  let fresh=spCounts(b);
  if(old)FX.bump(document.getElementById('spotsBoard'),'data-fx-count',oldCounts,fresh);
  // Die flights come from the prev-board diff (spFlights) for
  // own + NPC placements; flyInfo is kept only as tap bookkeeping.
  if(SP.anim)spFlights(b,rects);
  SP.flyInfo=null; SP.prev={counts:fresh};
  SP.prevBoard=b; SP.anim=false;
  document.getElementById('spotsScore').classList.add('hidden'); // score action lives in the top strip now
 document.getElementById('spotsStart').classList.toggle('hidden',!(b.phase==='lobby'&&b.players.some(p=>p.user_id===SP.user_id)));
 document.getElementById('spotsHowTo').classList.toggle('hidden', b.phase !== 'lobby');
 document.getElementById('spotsRematch').classList.toggle('hidden',!(b.phase==='game_end'&&!SP.replaying));
 let t=document.getElementById('spotsTurn');
 if(SP.replaying){let actor=b.players[pend?pend.player:b.current_index];
  t.textContent=((actor&&actor.npc)?actor.name:'🤖 NPC')+' is playing… tap to skip';}
 else if(b.phase==='playing') t.textContent=pend? '👉 '+((b.players[pend.player]||{}).name||'?')+' to choose' : (myTurn?'👉 Your turn - choose a trick or Score':'👉 '+b.players[b.current_index].name+"'s turn");
 else if(b.phase==='lobby') t.textContent='🪑 Lobby - anyone taps Start';
 else if(b.phase==='game_end') t.textContent='🏆 Game over!';
 else t.textContent='';
}
function nameOf(b,uid){let p=b.players.find(p=>p.user_id===uid);return p?p.name:'?';}
document.getElementById('spotsScore').addEventListener('click',()=>spMove('score'));
document.getElementById('spotsStart').addEventListener('click',()=>spMove('start'));
document.getElementById('spotsHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(SPOTS_HOW_TO_PLAY_URL);
    else window.open(SPOTS_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(SPOTS_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('spotsRematch').addEventListener('click',()=>spMove('rematch'));
// Self-start even if a stale router hid the panel; the
// route guard in spLoad keeps other games from loading. Router selected Spots mode.
spLoad(); // guard inside: route/panel decides
