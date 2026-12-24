// Yahtzee Mini App (synced, initData auto-login). Loaded by flip7.html router.
const YZ_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=XeJdf0E3YTE';
const YZ={user_id:0,chat_id:null,board:null,timer:null,retry:null,init:'',reroll:[false,false,false,false,false],prevDice:[],prevAll:null,replaying:false};
function yzCounts(b){let c={};(b.players||[]).forEach((p,i)=>{c['y:'+i+':total']=p.total;c['y:'+i+':filled']=p.filled;});return c;}
const YZ_UPPER=['ones','twos','threes','fours','fives','sixes'];
// Skeuomorphism theme: pip layouts on a 3x3 grid (cell indexes).
const YZ_PIPS={1:[4],2:[0,8],3:[0,4,8],4:[0,2,6,8],5:[0,2,4,6,8],6:[0,2,3,5,6,8]};
function yzPips(d){let on=YZ_PIPS[d]||[];let s='';for(let i=0;i<9;i++)s+=on.includes(i)?'<i></i>':'<span></span>';return s;}
function yzLog(s){let e=document.getElementById('yzLog');if(e)e.textContent+=s+'\n';}
function yzApi(path, opts) { return window.apiJson(path, opts); }
function yzChatId(raw){
 let s=String(raw||'');
 if(s.startsWith('yahtzee'))s=s.slice(7);
 let n=parseInt(s,10);
 return isNaN(n)?0:n;
}
function yzSchedule(){
 if(YZ.retry)clearTimeout(YZ.retry);
 YZ.retry=setTimeout(yzLoad, window.retryMs(YZ));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries instead of an empty Mini App.
function yzLoadError(){
 if(!YZ.board)document.getElementById('yzTurn').textContent=
  '🎲 Yahtzee — ⏳ caricamento… riprovo tra pochi secondi.';
 yzSchedule();
}
function yzNew(prev,keys){let pool=[...prev],out=new Set();keys.forEach((k,i)=>{let j=pool.indexOf(k);if(j>=0)pool.splice(j,1);else out.add(i);});return out;}
async function yzLoad(){
 let tg=tgInit();
 let qp=new URLSearchParams(location.search);
 let route=String(tg.start||qp.get('app')||'');
 if(!route.startsWith('yahtzee') &&
    document.getElementById('yahtzee').classList.contains('hidden'))return;
 // Show our own panel even if a stale cached flip7.js router is
 // what loaded, and say we are loading straight away.
 document.getElementById('yahtzee').classList.remove('hidden');
 let synced=document.getElementById('synced');
 if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 document.body.classList.add('yz-skeuo'); // theme scope: Yahtzee only
 try{guideKey='yahtzee';}catch(e){}
 let h1=document.querySelector('h1');
 if(h1&&!YZ.board)h1.textContent='🎲 Yahtzee';
 if(!tg.id){document.getElementById('yzBoard').innerHTML='<div class="table lobby-note">Open as Telegram Mini App via the bot\'s Yahtzee link.</div>';return;}
 YZ.user_id=tg.id; YZ.init=tg.init;
 if(!YZ.board)document.getElementById('yzTurn').textContent=
  '🎲 Yahtzee — ⏳ caricamento…';
 let pref=yzChatId(tg.start)||yzChatId(qp.get('app'))||
  parseInt(qp.get('chat_id'),10)||yzChatId(tg.chat_instance);
 // A failed mygames call must not blank the panel -- fall through
 // to the direct game/create lookup for this chat.
 let mine=[];
 try{
  let r=await yzApi('/api/yahtzee/mygames?init_data='+encodeURIComponent(tg.init));
  mine=r.games||[];
 }catch(e){mine=[];}
 try{
  let pick=mine.find(g=>g.chat_id===pref);
  if(!pick && pref){let spec=await yzApi('/api/yahtzee/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
   if(spec.ok) pick={chat_id:pref};}
  if(!pick) pick=mine.find(g=>g.phase!=='game_end') || mine[0];
  if(pick) await yzSelect(pick.chat_id||pref);
  else if(pref){let cr=await yzApi('/api/yahtzee/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
   if(cr.game) await yzSelect(cr.game.chat_id||pref); else yzLoadError();}
  else document.getElementById('yzBoard').innerHTML='<div class="table lobby-note">No Yahtzee game for you yet — send /yahtzee in a chat, then open its Mini App link.</div>';
 }catch(e){yzLoadError();}
}
async function yzSelect(chat_id){if(!chat_id)return; YZ.chat_id=chat_id;
 if(YZ.timer)clearInterval(YZ.timer); YZ.timer=setInterval(yzRefresh,3000);
 await yzRefresh();}
async function yzRefresh(){ if(!YZ.chat_id||YZ.replaying)return; // poll must not stomp a replay
 let r;
 try{r=await yzApi('/api/yahtzee/game?chat_id='+encodeURIComponent(YZ.chat_id)+'&init_data='+encodeURIComponent(YZ.init));}
 catch(e){yzLoadError();return;}
 if(r.ok&&r.game){let prev=YZ.board; YZ.board=r.game;
  let a=prev&&prev.turn, c=r.game.turn;
  if(!a||!c||a.rolls!==c.rolls||prev.current_index!==r.game.current_index) YZ.reroll=[false,false,false,false,false];
  try{yzRender();}catch(e){yzLoadError();}}
 else yzLoadError();}
async function yzMove(action,extra){
 if(YZ.replaying)return; // input locked while the NPC turn ticks through
 let body=Object.assign({chat_id:YZ.chat_id,action:action,init_data:YZ.init},extra||{});
 let r;
 try{r=await yzApi('/api/yahtzee/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
 catch(e){yzLog('⛔ move failed');return;}
 if(r.events)r.events.forEach(e=>yzLog(e)); if(r.error)yzLog('⛔ '+r.error);
 if(r.game&&r.npc_replay&&r.npc_replay.length>1) yzReplay(r.npc_replay,r.game);
 else if(r.game){YZ.board=r.game; YZ.reroll=[false,false,false,false,false]; yzRender();}}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; YZ.replaying locks input and suppresses the poll.
function yzReplay(frames,finalBoard){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{YZ.board=b;},
  render:yzRender,
  onStart:()=>{YZ.replaying=true; YZ.reroll=[false,false,false,false,false];},
  onDone:()=>{YZ.replaying=false; YZ.reroll=[false,false,false,false,false];}});
}
function yzRender(){
 let b=YZ.board; if(!b)return;
 if(tableLobby('yz',YZ,2,6,yzMove))return;
 let old=YZ.prevAll,oldCounts=old&&old.counts||{};
 let t=b.turn||null, cur=b.players[b.current_index]||null;
 let myTurnRaw=(b.phase==='playing'&&cur&&(cur.user_id===YZ.user_id||cur.npc));
 let myTurn=myTurnRaw&&!YZ.replaying; // replay locks input, title still reads true
 let spect=b.is_player===false&&!myTurnRaw;
 let diceKeys=(t&&t.dice?t.dice:[]).map(String), newDice=yzNew(YZ.prevDice,diceKeys); YZ.prevDice=diceKeys;
 const canReroll=myTurn&&t&&t.rolls>0&&t.rolls<3;
 if(!canReroll||newDice.size)YZ.reroll.fill(false);
 let showKeep=YZ.replaying||(cur&&cur.npc); // NPC hold selection, gold-ringed dice
 let diceHtml='';
 if(t&&t.dice&&t.dice.length){
  // Gold ring = kept: NPC holds during replay, and on your turn every
  // die you have not marked for reroll.
  let kept=i=>!YZ.reroll[i]&&((showKeep&&t.keep&&t.keep[i])||(myTurn&&t.rolls>=1));
  const tag=canReroll?'button':'div';
  diceHtml='<div class="ydice">'+t.dice.map((d,i)=>
    '<'+tag+' class="ydie'+(YZ.reroll[i]?' reroll':'')+(kept(i)?' kept':'')+(newDice.has(i)?' card-in':'')+'" data-i="'+i+'" aria-label="die '+d+'"'+(canReroll?' aria-pressed="'+YZ.reroll[i]+'"':'')+'>'+yzPips(d)+'</'+tag+'>').join('')+'</div>'
    +'<div class="small">'+(YZ.replaying?'🤖 NPC is playing… tap to skip':'Roll '+t.rolls+'/3'+
       (!myTurn?'':canReroll?' · Tap dice to reroll or score below':' · Choose a score below'))+'</div>';
 } else if(YZ.replaying){ diceHtml='<div class="small">🤖 NPC is playing… tap to skip</div>'; }
 else if(myTurn){ diceHtml='<div class="small">Tap Roll to start your turn.</div>'; }
 const sheets=b.players.map((p,i)=>yzScorecard(p,i,b));
 if(b.phase==='playing')sheets.unshift(...sheets.splice(b.current_index,1));
 let cards=sheets.join('');
 let specBar=spect?'<div class="lobby-note">👁 Spectating — view only (join in Telegram to play)</div>':'';
 const focused=document.activeElement;
 const focusTarget=focused?.matches('#yzDice button.ydie')?'#yzDice button[data-i="'+focused.dataset.i+'"]':
  focused?.matches('#yzBoard button.yscore')?'#yzBoard button[data-cat="'+focused.dataset.cat+'"]':null;
 document.getElementById('yzDice').innerHTML=diceHtml;
 document.getElementById('yzBoard').innerHTML='<div class="table">'+specBar+cards+'</div>';
 if(focusTarget)document.querySelector(focusTarget)?.focus({preventScroll:true});
 // Action buttons
 let roll=document.getElementById('yzRoll'), rem=document.getElementById('yzRematch');
 roll.classList.toggle('hidden',!(myTurn&&t&&t.rolls<3));
 if(t&&t.rolls>0){
  let n=YZ.reroll.filter(Boolean).length;
  roll.textContent='🎲 Reroll '+n+' · Keep '+(5-n);
  roll.disabled=(n===0);
 } else { roll.textContent='🎲 Roll dice'; roll.disabled=false; }
 rem.classList.toggle('hidden',!(b.phase==='game_end'));
 // Turn rides on the page title; yzTurn is lobby hint / game end only.
 let turn=document.getElementById('yzTurn');
 let h1=document.querySelector('h1');
 if(h1)h1.textContent='🎲 Yahtzee'+(b.phase==='playing'
  ?' — '+((cur&&cur.user_id===YZ.user_id)?'👉 Your turn':'👉 '+(cur?cur.name:'?')+"'s turn"):'');
 if(b.phase==='game_end'){
  let win=(b.winners||[]).map(i=>b.players[i]?b.players[i].name:'?');
  turn.innerHTML='<div class="yz-end"><b>🏆 '+escapeHtml(win.join(' & '))+
   (win.length===1?' wins!':' win!')+'</b>'+
   b.players.map(p=>'<div class="yz-end-line">'+escapeHtml(p.name)+': '+p.total+'</div>').join('')+'</div>';
 } else turn.innerHTML='';
 // Tap a die to mark it for reroll (unmarked dice are kept)
 document.querySelectorAll('#yzDice button.ydie').forEach(el=>el.addEventListener('click',()=>{
  let i=parseInt(el.dataset.i); YZ.reroll[i]=!YZ.reroll[i]; yzRender();}));
 // Score taps on current player's open boxes
 if(myTurn&&t&&t.rolls>=1){
   document.querySelectorAll('#yzBoard button.yscore').forEach(el=>el.addEventListener('click',()=>{
    yzMove('score',{category:el.dataset.cat});}));
  }
  if(old)FX.bump(document.getElementById('yzBoard'),'data-fx-count',oldCounts,yzCounts(b));
  YZ.prevAll={counts:yzCounts(b)};
}
function yzScorecard(p,i,b){
 let isCur=(b.phase==='playing'&&i===b.current_index);
 let myTurn=isCur&&(p.user_id===YZ.user_id||p.npc)&&!YZ.replaying;
 let upper=0;
 YZ_UPPER.forEach(k=>{let v=p.scores[k]; if(v!=null)upper+=v;});
 let cell=(c)=>{
  let v=p.scores[c.key], used=(v!==null&&v!==undefined);
  let pts=(!used&&myTurn&&b.dice_scores)?(b.dice_scores[c.key]||0):null;
  if(pts!==null)return '<button class="yscore free" data-cat="'+c.key+'">'+c.label+'<b class="pts">'+pts+'</b></button>';
  return '<div class="yscore'+(used?' used':'')+'">'+c.label+'<b>'+(used?v:'–')+'</b></div>';
 };
 return '<div class="yscard'+(isCur?' current':'')+'"><div class="yshead"><span>'+escapeHtml(p.name)+(p.npc?' 🤖':'')+'</span><span class="score"><span data-fx-count="y:'+i+':total">'+p.total+'</span></span></div>'
  +'<div class="ysgrid">'+b.categories.map(cell).join('')+'</div>'
  +'<div class="small">Upper '+upper+'/63'+(upper>=63?' · +35 ✓':'')+' · Yahtzee bonus +'+(p.yahtzee_bonus||0)+' · <span data-fx-count="y:'+i+':filled">'+p.filled+'</span>/13 filled</div></div>';
}
document.getElementById('yzRoll').addEventListener('click',()=>yzMove('roll',{keep:YZ.reroll.map(x=>!x)}));
document.getElementById('yzStart').addEventListener('click',()=>yzMove('start'));
document.getElementById('yzHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(YZ_HOW_TO_PLAY_URL);
    else window.open(YZ_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(YZ_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('yzRematch').addEventListener('click',()=>yzMove('rematch'));
// Self-start: yzLoad's own route/panel guard decides, so a stale
// cached router that never unhid our panel can't blank us.
yzLoad();