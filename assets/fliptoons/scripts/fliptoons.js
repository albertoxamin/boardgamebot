// Fliptoons Mini App (synced, initData auto-login). Loaded by flip7.html router.

const FT_HOW_TO_PLAY_URL = 'https://youtu.be/BP-DW0KpinA?si=1nrdo7uzt6ANssLd';
const FLP={user_id:0,chat_id:null,board:null,timer:null,init:'',err:'',prevAll:null,replaying:false,prevBoard:null,retry:null};
// NPC replay ticks: one NPC market turn is ~3 frames (flat 700ms
// ticks), but horse discards, pendings and back-to-back NPCs can run
// past a dozen. Cap the whole replay at this budget - the shared
// stepper shrinks the per-frame tick to fit (floor 300ms). Tune here.
const FLP_REPLAY_MAX_MS=5600;
function ftCounts(b){let c={};(b.players||[]).forEach((p,i)=>{c['t:'+i+':fame']=p.fame;c['t:'+i+':deck']=p.deck;c['t:'+i+':discarded']=p.discarded;});return c;}
function ftLog(s){let e=document.getElementById('ftLog');if(e)e.textContent+=s+'\n';}
function ftApi(path, opts) { return window.apiJson(path, opts); }
function ftChatId(raw){let s=String(raw||'');if(s.startsWith('fliptoons'))s=s.slice(9);
 let n=parseInt(s,10);return isNaN(n)?0:n;}
function ftSchedule(){
 if(FLP.retry)clearTimeout(FLP.retry);
 FLP.retry=setTimeout(ftLoad, window.retryMs(FLP));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function ftLoadError(){
 if(!FLP.board){
  document.getElementById('ftTurn').textContent=
   '🦋 Fliptoons — ⏳ caricamento… riprovo tra pochi secondi.';
 }
 ftSchedule();
}
async function ftLoad(){
 let tg=tgInit();
 const route=String(tg.start||
  new URLSearchParams(location.search).get('app')||'');
 if(!route.startsWith('fliptoons')&&
     document.getElementById('fliptoons').classList.contains('hidden'))
  return;
 // Show our own panel even if a stale cached flip7.js router is
 // what loaded, and say we are loading straight away.
 document.getElementById('fliptoons').classList.remove('hidden');
 const synced=document.getElementById('synced');
 if(synced)synced.classList.add('hidden');
 document.body.classList.remove('f7-skeuo');
 try{guideKey='fliptoons';}catch(e){}
 let board=document.getElementById('ftBoard');
 if(!tg.id){board.innerHTML='<div class="table lobby-note">Open as Telegram Mini App via the bot\'s Fliptoons link.</div>';return;}
 FLP.user_id=tg.id; FLP.init=tg.init;
 if(!FLP.board){
  document.getElementById('ftTurn').textContent=
   '🦋 Fliptoons — ⏳ caricamento…';
 }
 // Trusted chat id comes only from the startapp/URL param ("fliptoons<chat>"),
 // never from chat_instance (that is not a chat id and used to spawn a stray
 // lobby, leaving the Mini App stuck on "1/4" while the real game lived elsewhere).
 let pref=ftChatId(tg.start)||ftChatId(new URLSearchParams(location.search).get('app'));
 // A failed mygames call must not blank the panel -- fall
 // through to the direct game/create lookup for this chat.
 let mine=[],mineFailed=false;
 try{
  let r=await ftApi('/api/fliptoons/mygames?init_data='+encodeURIComponent(tg.init));
  mine=r.games||[];
 }catch(e){mineFailed=true;}
 try{
  let cands=mine.slice().sort((a,b)=>((a.phase==='game_end')-(b.phase==='game_end')) ||
    ((b.players?b.players.length:0)-(a.players?a.players.length:0)));
  let pick=cands.find(g=>g.chat_id===pref)||cands[0];
  if(pick){await ftSelect(pick.chat_id);return;}
  if(!pref){
   if(mineFailed){ftLoadError();return;}
   board.innerHTML='<div class="table lobby-note">No Fliptoons game for you yet — send /fliptoons in a chat, then open its Mini App link.</div>';return;}
  let spec=await ftApi('/api/fliptoons/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
  if(spec.ok&&spec.game){await ftSelect(pref);return;}
  let cr=await ftApi('/api/fliptoons/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
  if(cr.game){await ftSelect(cr.game.chat_id);return;}
  FLP.err=cr.error||'could not create the game';
  ftLoadError();
 }catch(e){ftLoadError();}
}
async function ftSelect(chat_id){FLP.chat_id=chat_id; FLP.err=''; await ftRefresh();
 if(FLP.timer)clearInterval(FLP.timer); FLP.timer=setInterval(ftRefresh,3000);}
async function ftRefresh(){ if(!FLP.chat_id||FLP.replaying)return; // poll must not stomp a replay
 let r;
 try{
  r=await ftApi('/api/fliptoons/game?chat_id='+encodeURIComponent(FLP.chat_id)+'&init_data='+encodeURIComponent(FLP.init));
 }catch(e){ftLoadError();return;}
 try{
  if(r.ok){FLP.board=r.game; FLP.err=''; ftRender();}
  else if(FLP.board){FLP.err=r.error||'game not found'; ftRender();}
  else ftLoadError();
 }catch(e){ftLoadError();}}
async function ftMove(action,extra){
 if(FLP.replaying)return; // input locked while the NPC turn ticks through
 let body=Object.assign({chat_id:FLP.chat_id,action:action,init_data:FLP.init},extra||{});
 let r=await ftApi('/api/fliptoons/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 FLP.err=r.error||'';
 if(r.error){if(r.events)r.events.forEach(e=>ftLog(e)); ftLog('⛔ '+r.error);}
 else if(r.game&&r.npc_replay&&r.npc_replay.length>2){
  // Events log after the replay: the log would spoil the very
  // hires/choices the ticks are showing.
  ftReplay(r.npc_replay,r.game,r.events||[]);return;}
 else if(r.events)r.events.forEach(e=>ftLog(e));
 if(r.game)FLP.board=r.game;
 if(FLP.board)ftRender();}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; FLP.replaying locks input and suppresses the poll.
function ftReplay(frames,finalBoard,events){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{FLP.board=b;},
  render:ftRender,
  maxTotalMs:FLP_REPLAY_MAX_MS,
  onStart:()=>{FLP.replaying=true;},
  onDone:()=>{FLP.replaying=false;events.forEach(e=>ftLog(e));}});}
// BGA sprite sheet: 6 columns x 5 rows. Cells 0-4 are the starters in
// STARTER_NAMES order; toon rank r (1-25) sits at cell r+4 (ostrich=5 .. cow=29).
const FT_SHEET='/assets/fliptoons/images/fliptoons/fl-toon-cards.webp', FT_BACK='/assets/fliptoons/images/fliptoons/fl-toon-cards-back.webp';
// BGA-style card faces (mirrors the official BGA client renderer):
// - c: band colour (sampled from the sprite's flat name band; matches the
//   official BGA hexes, e.g. Camel #8385A0, Deer #00ADB3, Bear #A4644B)
// - k: copies in the deck, r: rank, f: printed fame
// - sp: special banner {i: icon, t: text, l: single|multi|threelines}
// - ab: ability box {s: XL|L|M|S, v: single|double, rows: [[segment,..],..]}
// Segments: [f:N] fame coin, [i:name] icon, <kw>IF</kw>/<kw>PER</kw> badge, <b>..</b> bold.
const FT_ICON_POS={coin:'0 0',dismiss:'10% 0','no-flip':'20% 0',adjacent:'30% 0','lower-row':'40% 0','upper-row':'50% 0','middle-column':'60% 0','move-row-above':'70% 0','hire-dismiss':'80% 0',hire:'90% 0','no-dismiss':'100% 0','cards-above':'0 100%','cards-below':'10% 100%','first-and-last':'20% 100%',fish:'30% 100%','stack-above':'40% 100%','no-return':'50% 100%','next-move-row-above':'60% 100%',na:'70% 100%'};
const FT_BGA={
"snail":{n:"Snail",c:"#818181",k:1,r:0,f:"2",ab:{s:"XL",v:"single",rows:[]}},
"caterpillar":{n:"Caterpillar",c:"#818181",k:2,r:0,f:"0",sp:{i:"dismiss",t:"COSTS [f:3] TO DISMISS INSTEAD OF [f:5]",l:"multi"},ab:{s:"M",v:"single",rows:[]}},
"dragonfly":{n:"Dragonfly",c:"#818181",k:1,r:0,f:"0",ab:{s:"XL",v:"double",rows:[["[f:+1]","<kw>PER</kw> unique <b>adjacent</b> card","[i:adjacent]"]]}},
"skunk":{n:"Skunk",c:"#818181",k:1,r:0,f:"0",ab:{s:"XL",v:"double",rows:[["<kw>IF</kw> you have the least fame after the Check Fame phase, <b>dismiss</b> a card in your grid for [f:0]"]]}},
"bee":{n:"Bee",c:"#818181",k:1,r:0,f:"1",ab:{s:"XL",v:"single",rows:[]}},
"ostrich":{n:"Ostrich",c:"#4A6172",k:3,r:1,f:"1",ab:{s:"XL",v:"double",rows:[["<b>Stack</b> the next revealed card on this card"]]}},
"eagle":{n:"Eagle",c:"#5C718E",k:2,r:2,f:"4",sp:{i:"no-flip",t:"CANNOT BE FLIPPED",l:"single"},ab:{s:"L",v:"double",rows:[["<b>Flip</b> the next placed card unless it [i:no-flip] (its ability does not activate)"]]}},
"donkey":{n:"Donkey",c:"#559074",k:2,r:3,f:"1",ab:{s:"XL",v:"double",rows:[["[f:+5]","<kw>IF</kw> in the lower row","[i:lower-row]"],["If so, <b>dismiss</b> this card after the Market phase"]]}},
"butterfly":{n:"Butterfly",c:"#C44B59",k:3,r:4,f:"2",sp:{i:"hire",t:"WHEN HIRED, YOU MAY DISMISS A CATERPILLAR",l:"multi"},ab:{s:"M",v:"single",rows:[]}},
"dog":{n:"Dog",c:"#8D7E91",k:4,r:5,f:"0",ab:{s:"XL",v:"double",rows:[["[f:+5]","<kw>IF</kw> there is at least one DOG in the market or any other player's <b>grid</b>"]]}},
"goat":{n:"Goat",c:"#89513F",k:2,r:6,f:"1",ab:{s:"XL",v:"double",rows:[["[f:+3]","<kw>IF</kw> in the upper row","[i:upper-row]"]]}},
"sheep":{n:"Sheep",c:"#D95642",k:2,r:7,f:"1",ab:{s:"XL",v:"double",rows:[["[f:+4]","<kw>IF</kw> in the middle column","[i:middle-column]"]]}},
"camel":{n:"Camel",c:"#8385A0",k:5,r:8,f:"2",ab:{s:"XL",v:"double",rows:[["[f:+2]","<kw>IF</kw> no other player or the market has more CAMELS than you"]]}},
"rabbit":{n:"Rabbit",c:"#AD6871",k:4,r:9,f:"3",sp:{i:"no-flip",t:"CANNOT BE FLIPPED",l:"single"},ab:{s:"L",v:"double",rows:[["<b>Stack</b> this card on top of the first RABBIT or face-down card in your grid, if possible"]]}},
"horse":{n:"Horse",c:"#B09668",k:2,r:10,f:"4",sp:{i:"hire",t:"WHEN HIRED, DISCARD ANY NUMBER OF CARDS IN THE MARKET AND REFILL",l:"threelines"},ab:{s:"S",v:"single",rows:[]}},
"snake":{n:"Snake",c:"#6F905E",k:2,r:11,f:"1",ab:{s:"XL",v:"double",rows:[["<b>Dismiss</b> the top card of your deck and <b>stack</b> the top card from the toon deck on this card"]]}},
"elephant":{n:"Elephant",c:"#787A8A",k:2,r:12,f:"7",sp:{i:"no-flip",t:"CANNOT BE FLIPPED",l:"single"},ab:{s:"L",v:"double",rows:[["<b>Flip</b> the previously placed card (unless it [i:no-flip])"]]}},
"rooster":{n:"Rooster",c:"#008A8C",k:2,r:13,f:"0",ab:{s:"XL",v:"double",rows:[["[f:+1]","<kw>PER</kw> card rank 13 or lower (including this card)"]]}},
"cat":{n:"Cat",c:"#AD6F3B",k:2,r:14,f:"1",sp:{i:"no-dismiss",t:"CANNOT BE DISMISSED",l:"single"},ab:{s:"L",v:"double",rows:[["[f:+1]","<kw>PER</kw> <b>Starting Card</b> in your <b>dismissed</b> Cards"]]}},
"alligator":{n:"Alligator",c:"#5D7953",k:2,r:15,f:"6",ab:{s:"XL",v:"double",rows:[["After the Market phase, dismiss one card <b>adjacent</b> to the right of this card"]]}},
"lion":{n:"Lion",c:"#AE6143",k:2,r:16,f:"3",ab:{s:"XL",v:"double",rows:[["[f:+4]","<kw>IF</kw> all adjacent cards are rank 16 or lower"]]}},
"monkey":{n:"Monkey",c:"#5B8F75",k:2,r:17,f:"3",ab:{s:"XL",v:"double",rows:[["[f:+3]","<kw>IF</kw> in the upper row","[i:upper-row]"],["If placed in the upper row, move this card to a row above"]]}},
"pig":{n:"Pig",c:"#A67376",k:1,r:18,f:"-1",sp:{i:"hire-dismiss",t:"WHEN HIRED OR DISMISSED, PLACE THIS CARD IN ANY DECK",l:"threelines"},ab:{s:"S",v:"single",rows:[]}},
"peacock":{n:"Peacock",c:"#008A8B",k:2,r:19,f:"5",sp:{i:"hire",t:"WHEN HIRED, GAIN [f:2] AND TAKE A BONUS MARKET ACTION",l:"multi"},ab:{s:"M",v:"single",rows:[]}},
"turkey":{n:"Turkey",c:"#A67077",k:2,r:20,f:"5",ab:{s:"XL",v:"double",rows:[["<b>Stack</b> this card on the previous placed card"]]}},
"bull":{n:"Bull",c:"#734436",k:1,r:21,f:"3",sp:{i:"no-flip",t:"CANNOT BE FLIPPED",l:"single"},ab:{s:"L",v:"double",rows:[["[f:+7]","<kw>IF</kw> one or more cards in your <b>grid</b> are face down"]]}},
"tiger":{n:"Tiger",c:"#B8443B",k:1,r:22,f:"3",sp:{i:"no-dismiss",t:"CANNOT BE DISMISSED",l:"single"},ab:{s:"L",v:"double",rows:[["[f:+1]","<kw>PER</kw> card in your dismissed cards"]]}},
"deer":{n:"Deer",c:"#00ADB3",k:1,r:23,f:"3",ab:{s:"XL",v:"double",rows:[["[f:+5]","<kw>IF</kw> each face-up card in your <b>grid</b> is unique"]]}},
"bear":{n:"Bear",c:"#A4644B",k:1,r:24,f:"1",ab:{s:"XL",v:"double",rows:[["[f:+1]","<kw>PER</kw> face-up card in your <b>grid</b>"]]}},
"cow":{n:"Cow",c:"#C59296",k:1,r:25,f:"=",ab:{s:"XL",v:"double",rows:[["Copy the fame of one <b>adjacent</b> card"]]}},
};
// Plain-text info derived from the face data (titles + market desc line).
function ftPlain(s){return s.replace(/\[(i|f):[^\]]+\]/g,'').replace(/<\/?(kw|b)>/g,'').replace(/\s+/g,' ').trim();}
const FT_CARDS={};
for(const k in FT_BGA){const b=FT_BGA[k],parts=[];
 if(b.sp)parts.push(ftPlain(b.sp.t));
 (b.ab&&b.ab.rows||[]).forEach(r=>{const t=ftPlain(r.join(' '));if(t)parts.push(t);});
 FT_CARDS[k]={n:b.n,r:b.r,f:b.f,d:parts.join(' · ')};}
function ftCardInfo(c){
 if(!c||c.fd)return null;
 return FT_CARDS[String(c.name||'').toLowerCase()]||null;
}
function ftIcon(name,sz,text){
 return '<span class="fticon" style="background-position:'+(FT_ICON_POS[name]||'0 0')+';--icsz:'+sz+'cqw;--iccs:'+(text&&String(text).length>1?0.6:0.8)+'">'+(text||'')+'</span>';
}
function ftCoin(v,sz){return ftIcon('coin',sz,v);}
function ftRich(s,isz){
 return s.replace(/\[i:([a-z-]+)\]/g,(m,n)=>ftIcon(n,isz))
  .replace(/\[f:([^\]]+)\]/g,(m,v)=>ftCoin(v,isz))
  .replace(/<kw>([^<]*)<\/kw>/g,'<span class="ftckw">$1</span>');
}
function ftFace(c){
 const b=FT_BGA[String(c.name||'').toLowerCase()]; if(!b)return '';
 let h='<div class="ftcface" style="--ftc:'+b.c+'">'
  +'<div class="ftcrank">'+b.r+'</div><div class="ftccount">'+b.k+'</div>'
  +'<div class="ftcname">'+escapeHtml(b.n)+'</div>';
 if(b.sp)h+='<div class="ftcspecial ftcl-'+b.sp.l+'">'+ftIcon(b.sp.i,10.1)
  +'<div class="ftcsdesc">'+ftRich(b.sp.t,10.1)+'</div>'+ftIcon(b.sp.i,10.1)+'</div>';
 const ab=b.ab, rows=ab.rows||[];
 h+='<div class="ftcab ftcs-'+ab.s+' ftcv-'+ab.v+'"><div class="ftcbase">'+ftCoin(b.f,16.9)+'</div>';
 if(rows.length){
  h+='<div class="ftcdw">'+rows.map(row=>{
   const w=row.length===1?'67.6cqw':row.length===2?'54cqw':'33.8cqw';
   return '<div class="ftcrow2">'+row.map(seg=>{
    const mi=seg.match(/^\[i:([a-z-]+)\]$/), mf=seg.match(/^\[f:([^\]]+)\]$/);
    if(mi)return '<div class="ftcblock ftcib">'+ftIcon(mi[1],13.5)+'</div>';
    if(mf)return '<div class="ftcblock ftcib">'+ftCoin(mf[1],13.5)+'</div>';
    return '<div class="ftcblock" style="max-width:'+w+'"><span class="ftct">'+ftRich(seg,13.5)+'</span></div>';
   }).join('')+'</div>';
  }).join('')+'</div>';
 }
 return h+'</div></div>';
}
// Shrink-to-fit pass (approximates BGA's bga-autofit on ability text).
function ftFit(root){
 if(!root||!root.querySelectorAll)return;
 root.querySelectorAll('.ftcblock,.ftcsdesc,.ftcname').forEach(el=>{
  el.style.fontSize='';
  let fs=parseFloat(getComputedStyle(el).fontSize)||8;
  for(let i=0;i<16;i++){
   if(el.scrollWidth<=el.clientWidth+1&&el.scrollHeight<=el.clientHeight+1)break;
   fs*=0.93;el.style.fontSize=fs+'px';
  }
 });
}
function ftCellIdx(c){
 if(!c)return -1;
 if(c.starter)return c.s;
 return c.r>=1?c.r+4:-1;
}
function ftArt(c){
 if(!c)return '';
 if(c.fd)return "background-image:url('"+FT_BACK+"');background-size:cover;background-position:center";
 let n=ftCellIdx(c); if(n<0)return '';
 return "background-image:url('"+FT_SHEET+"');background-size:600% 500%;background-position:"+((n%6)*20)+'% '+(Math.floor(n/6)*25)+'%';
}
 function ftCellBtns(st,act){
  // Buttons pinned under this stack: pending choose-options (skunk/butterfly,
  // matched by card id) and/or the regular dismiss action. Buried stack cards
  // are dismissable too, so list the whole stack (top card first).
  if(!st||!st.length||!act)return '';
  let out='';
  for(let i=st.length-1;i>=0;i--){let c=st[i];if(c.fd)continue;
   if(act.opt&&act.opt[String(c.id)]){let o=act.opt[String(c.id)];delete act.opt[String(c.id)];
    out+='<button class="ftdismiss" data-choose="'+escapeHtml(String(o.v))+'">🗑 '+escapeHtml(o.label)+'</button>';}
   else if(act.dis&&c.dismissable){
    out+='<button class="ftdismiss" data-dismiss="'+c.id+'"'+(c.dismiss_cost>act.budget?' disabled':'')+
     '>Dismiss '+(st.length>1?escapeHtml(c.name)+' ':'')+'('+c.dismiss_cost+')</button>';}
  }
  return out;
 }
  function ftCell(st,act){
  if(!st||!st.length)return '<div class="ftcellwrap"><div class="ftcell empty">·</div></div>';
  let top=st[st.length-1], cls='ftcell'+(top.fd?' fd':''), stack=st.length>1?'<span class="ftstack">×'+st.length+'</span>':'';
  return '<div class="ftcellwrap"><div class="'+cls+'" data-ft-cid="'+top.id+'" style="'+ftArt(top)+'" title="'+escapeHtml(top.name)+(top.fd?'':' ('+(FT_CARDS[String(top.name).toLowerCase()]||{}).d+')')+'">'+(top.fd?'':ftFace(top))+stack+'</div>'+ftCellBtns(st,act)+'</div>';
 }
 function ftGrid(p,act){
  act=act||{};
  let cells=p.grid.map(st=>ftCell(st,act));
  while(cells.length<6)cells.push('<div class="ftcellwrap"><div class="ftcell empty">·</div></div>');
  let h='<div class="ftgrid">'+cells.join('')+'</div>';
  (p.extra||[]).forEach(e=>{h+='<div class="ftrow-extra">+ '+e.cards.map(c=>{
   let btn=ftCellBtns([c],act);
   return '<span class="ftminiwrap"><span class="ftmini" data-ft-cid="'+c.id+'" style="'+ftArt(c)+'" title="'+escapeHtml(c.name)+(c.fd?'':' ('+c.fame+')')+'"></span>'+btn+'</span>';}).join('')+'</div>';});
  return h;
 }
 // Full-size card view (market cards are small; tap to inspect + read the text).
 function ftZoom(name,zslot){
  let b=FT_BGA[String(name||'').toLowerCase()]; if(!b)return;
  let info=FT_CARDS[String(name||'').toLowerCase()]||{d:''};
  let c={name:b.n,r:b.r};
  let si=['Caterpillar','Skunk','Dragonfly','Bee','Snail'].indexOf(b.n);
  if(b.r===0&&si>=0){c.starter=true;c.s=si;}
  let z=document.getElementById('ftZoom');
  z.innerHTML='<div class="ftzcard"><div class="ftmart" style="'+ftArt(c)+'">'+ftFace(c)+'</div></div>'+
   '<div class="ftzdesc">'+(info.d?'ℹ️ '+escapeHtml(info.d):'')+'</div>'+
   '<div class="small" style="margin-top:8px">tap anywhere to dismiss</div>';
  // Hire from inside the zoom when it's this player's market turn.
  let g=FLP.board;
  if(zslot!=null&&g&&g.can_act&&!FLP.replaying&&g.stage==='market'&&!g.pending){
   let m=(g.market||[]).find(x=>x.slot===parseInt(zslot));
   if(m&&m.card)z.insertAdjacentHTML('beforeend',
    '<button class="hit" data-zhire="'+m.slot+'"'+(m.price>g.players[g.actor].budget?' disabled':'')+
    '>Hire for '+m.price+' fame</button>');
  }
  z.classList.add('open');
  ftFit(z);
  let hb=z.querySelector('[data-zhire]');
  if(hb)hb.addEventListener('click',ev=>{ev.stopPropagation();ftZoomClose();ftMove('hire',{slot:parseInt(hb.dataset.zhire)});});
 }
 function ftZoomClose(){let z=document.getElementById('ftZoom');if(z){z.classList.remove('open');z.innerHTML='';}}
// FB-0097 + FB-0099: the official double-sided reference card (from the TTS
// mod), consultable throughout the whole game. One side is ICONS (what the
// ability icons mean), the other is HOW TO PLAY (the turn structure).
// FB-0103 + FB-0104: Annalisa wants each side on its own button — pressing
// Icons shows only the icons card, and the HOW TO PLAY card opens from its
// own "HOW TO PLAY - reference card" button. No more tap-to-flip: each
// button opens exactly the card it names, tap outside to dismiss.
function ftRefCard(which){
  let z=document.getElementById('ftZoom');
  let sides={
    icons:{src:'/assets/fliptoons/images/fliptoons/fl-reference-icons.webp',alt:'Icons reference card',cap:'📇 ICONS — what the ability icons on the cards mean.'},
    howto:{src:'/assets/fliptoons/images/fliptoons/fl-reference-howto.webp',alt:'How to play reference card',cap:'📇 HOW TO PLAY — Flip, Check Fame, Market, Cleanup.'}
  };
  let s=sides[which]||sides.icons;
  z.innerHTML='<div class="ftzcard"><img src="'+s.src+'" alt="'+s.alt+'" style="width:100%;border-radius:6px;display:block"></div>'+
   '<div class="ftzdesc">'+s.cap+' Tap outside to dismiss.</div>';
  z.classList.add('open');
}
function ftRefIcons(){ftRefCard('icons');}
function ftRefHowTo(){ftRefCard('howto');}
// Hand->board flights: zone diff prev vs new board by card id.
// A hire flies market -> the hirer's deck; a flip reveal flies
// from the owner's deck label into its grid cell; a stack/move
// flies cell -> cell; a dismiss flies grid -> discarded label.
// Market refills (toon deck is not rendered) and face-down ->
// face-up flips pop in.  Cleanup sends the whole grid back to
// the deck at once, so mass grid exits never animate.  Never on
// load/lobby or an unchanged poll.  FX.bump counts stay as-is.
function ftZones(b){
 let z={};
 (b.market||[]).forEach(m=>{if(m.card)z[m.card.id]={zone:'market',fd:!!m.card.fd};});
 (b.players||[]).forEach((p,i)=>{
  (p.grid||[]).forEach((st,cell)=>(st||[]).forEach(c=>{
   z[c.id]={zone:'grid:'+i+':'+cell,fd:!!c.fd};}));
  (p.extra||[]).forEach(e=>(e.cards||[]).forEach(c=>{
   z[c.id]={zone:'extra:'+i,fd:!!c.fd};}));
 });
 return z;
}
function ftFlights(b,snaps){
 const prev=FLP.prevBoard;
 if(!prev||prev.phase==='lobby'||b.phase==='lobby'
    ||(prev.players||[]).length!==(b.players||[]).length)return;
 const before=ftZones(prev),after=ftZones(b);
 let flights=0;
 const fly=(dest,snap)=>{
  if(dest&&snap&&flights<6&&FX.flyTo(dest,snap))flights++;
  else if(dest)dest.classList.add('ft-pop');
 };
 const countUp=(key,was)=>{ // player whose deck/discarded grew
  let idx=null;
  (b.players||[]).forEach((p,i)=>{
   if(idx===null&&p[key]>(((prev.players||[])[i]||{})[key]||0))idx=i;});
  return idx===null?was:idx;
 };
 Object.entries(after).forEach(([cid,info])=>{
  const was=before[cid];
  if(was&&was.zone===info.zone){
   if(was.fd&&!info.fd){ // flipped face-up in place: pop
    const dest=document.querySelector(`[data-ft-cid="${cid}"]`);
    if(dest)dest.classList.add('ft-pop');
   }
   return;
  }
  if(info.zone==='market'){ // refill from the toon deck: pop in
   const dest=document.querySelector(`[data-ft-mid="${cid}"]`);
   if(dest)dest.classList.add('ft-pop');
   return;
  }
  const dest=document.querySelector(`[data-ft-cid="${cid}"]`);
  if(!dest)return; // buried under a stack: nothing rendered
  let snap=snaps[cid];
  if(!snap){ // flip reveal: from the owner's deck label
   const owner=info.zone.split(':')[1];
   const deck=document.querySelector(`[data-ft-deck="${owner}"]`);
   if(deck){let r=deck.getBoundingClientRect();
    snap={rect:{left:r.left+r.width/2-22,top:r.top+r.height/2-31,
      width:44,height:62},html:dest.outerHTML};}
  }
  fly(dest,snap);
 });
 const goneGrid=Object.entries(before)
  .filter(([cid,info])=>!after[cid]&&info.zone.startsWith('grid:'));
 Object.entries(before).forEach(([cid,info])=>{
  if(after[cid])return;
  if(info.zone==='market'){ // hired into a deck
   const owner=countUp('deck',prev.actor);
   if(owner===null||owner===undefined)return;
   fly(document.querySelector(`[data-ft-deck="${owner}"]`),
       snaps[cid]);
  }else if(info.zone.startsWith('grid:')&&goneGrid.length<=2){
   const owner=Number(info.zone.split(':')[1]);
   if(((b.players[owner]||{}).discarded||0)
      >(((prev.players||[])[owner]||{}).discarded||0))
    fly(document.querySelector(`[data-ft-discarded="${owner}"]`),
        snaps[cid]);
  }
 });
}
function ftRender(){
 let b=FLP.board; if(!b)return;
 // Capture flight sources from the outgoing DOM.
 const flightSnaps=Object.assign(
  FX.snap('[data-ft-cid]','data-ft-cid'),
  FX.snap('[data-ft-mid]','data-ft-mid'));
 let old=FLP.prevAll,oldCounts=old&&old.counts||{};
 let t=document.getElementById('ftTurn'), board=document.getElementById('ftBoard');
 let cur=b.actor!=null?b.players[b.actor]:null;
 let isActor=b.actor!=null&&(cur.user_id===FLP.user_id||cur.npc);
 // Frames say the NPC is to act (a human may play its seat); the
 // replay locks input until it settles.
 let myMarket=b.can_act&&!FLP.replaying&&b.stage==='market'&&!b.pending;
 t.classList.toggle('can-act',b.can_act&&!FLP.replaying);
 let parts=[];
 if(b.phase==='lobby'){
  t.textContent='🪑 Lobby - '+b.players.length+'/4 players';
  parts.push('<div class="table"><div class="small">Players</div>'+b.players.map(p=>'<div>'+escapeHtml(p.name)+(p.npc?' 🤖':'')+(p.user_id===FLP.user_id?' (you)':'')+'</div>').join('')+
   '<div class="lobby-note">'+(b.players.length<2?'Invite one more player in Telegram to start.':'Ready to start')+'</div></div>');
 } else if(b.phase==='game_end'){
  t.textContent='🏆 Game over!';
  if(b.winner!=null){let w=b.players[b.winner]; parts.push('<div class="table lobby-note">Winner: <b>'+escapeHtml(w.name)+'</b> with '+w.fame+' fame!</div>');}
  else parts.push('<div class="table lobby-note">It\'s a draw!</div>');
 } else {
  t.textContent=FLP.replaying?((cur&&cur.npc?cur.name:'🤖 NPC')+' is playing… tap to skip')
   :isActor?(b.pending?'Your choice':(myMarket?'Your market turn · '+cur.budget+' fame to spend':'⏳ Resolving flips…')):(cur?'Waiting for '+cur.name:'⏳ Resolving flips…');
   if(b.pending){
    let pp=b.pending.player!=null?b.players[b.pending.player]:null;
    let mine=pp&&(pp.user_id===FLP.user_id||pp.npc);
    // During a replay the pending is read-only: who + prompt, no buttons.
    if(!mine||FLP.replaying)parts.push('<div class="table"><div class="lobby-note">'+escapeHtml(b.pending.prompt)+
     (pp?' <i>(waiting for '+escapeHtml(pp.name)+')</i>':'')+'</div></div>');
    // mine: prompt + buttons move into that player's seat, below their cards
   }
  parts.push('<div class="table"><b>Market · Round '+b.round+'</b> · Goal: '+b.target+' fame'+
   '<div class="small">Tap a card to inspect it. Prices are in fame.</div><div class="ftmarket">'+
   b.market.map(m=>{
    return '<div class="ftmcard"><div class="price">'+m.price+'</div>'+
    (m.card?'<div class="ftmart" style="'+ftArt(m.card)+'" data-ft-mid="'+m.card.id+'" data-zoom="'+escapeHtml(m.card.name)+'" data-zslot="'+m.slot+'" title="'+escapeHtml(m.card.name)+'">'+ftFace(m.card)+'</div>':'<div class="ftmart empty">—</div>')+
    (m.card&&myMarket?'<button class="hit" data-hire="'+m.slot+'" aria-label="Hire '+escapeHtml(m.card.name)+
     ' for '+m.price+' fame"'+(m.price>cur.budget?' disabled':'')+'>Hire</button>':'')+'</div>';}).join('')+'</div></div>');
  let ph='<div class="table"><div class="ftplayers">';
  b.players.forEach((p,i)=>{
   let badges=(i===b.first?'<img class="ftbadge" src="/assets/fliptoons/images/fliptoons/fl-first-player.webp" title="First player" alt="first player">':'')+
    (b.critic_holder===i?'<img class="ftbadge" src="/assets/fliptoons/images/fliptoons/fl-critics-choice.webp" title="Critics\' Choice" alt="critics choice">':'');
   // Per-card actions: dismiss on my market turn; pending choose-options pinned
   // under the matching card (skunk/butterfly), leftovers stay below the grid.
   let minePend=b.pending&&b.pending.player===i&&(p.user_id===FLP.user_id||p.npc)&&!FLP.replaying;
   let act=null;
   if(i===b.actor&&myMarket){
    let count=p.deck+p.grid.flat().length+p.extra.reduce((n,e)=>n+e.cards.length,0);
    act={dis:count>=4,budget:p.budget};
   }
   if(minePend){act=act||{};act.opt={};b.pending.options.forEach(o=>{act.opt[String(o.v)]=o;});}
   let grid=ftGrid(p,act);
   let unmatched=minePend?b.pending.options.filter(o=>act.opt[String(o.v)]!==undefined):[];
   ph+='<div class="ftpc'+(p.is_current?' current':'')+'" data-ft-seat="'+i+'"><div style="display:flex;justify-content:space-between"><b>'+escapeHtml(p.name)+(p.npc?' 🤖':'')+'</b>'+badges+'<span class="score"><span data-fx-count="t:'+i+':fame">'+p.fame+'</span></span></div>'+
    '<div class="small"><span data-ft-deck="'+i+'">deck <span data-fx-count="t:'+i+':deck">'+p.deck+'</span></span> · <span data-ft-discarded="'+i+'">discarded <span data-fx-count="t:'+i+':discarded">'+p.discarded+'</span></span>'+(p.is_current&&b.stage==='market'?' · budget '+p.budget:'')+'</div>'+grid+
    (minePend?'<div class="ftprompt">'+escapeHtml(b.pending.prompt)+'</div>'+
     (unmatched.length?'<div class="ftopts">'+unmatched.map(o=>'<button class="hit" data-choose="'+escapeHtml(String(o.v))+'">'+escapeHtml(o.label)+'</button>').join('')+'</div>':''):'')+
    '</div>';
  });
  ph+='</div></div>'; parts.push(ph);
 }
 if(FLP.err)parts.unshift('<div class="table lobby-note">⛔ '+escapeHtml(FLP.err)+'</div>');
 board.innerHTML=parts.join('');
 if(myMarket){
  board.querySelector('.ftmarket').insertAdjacentHTML('afterend','<button class="stay" id="ftSkip">End market turn</button>');
  document.getElementById('ftSkip').addEventListener('click',()=>ftMove('skip'));
 }
 ftFit(board);
 document.getElementById('ftJoin').classList.toggle('hidden',!(b.phase==='lobby'&&!b.is_player&&!FLP.replaying));
 document.getElementById('ftStart').classList.toggle('hidden',!(b.phase==='lobby'&&b.is_player&&!FLP.replaying));
 document.getElementById('ftStart').disabled=b.players.length<2;
 document.getElementById('ftHowTo').classList.toggle('hidden', b.phase !== 'lobby');
 document.getElementById('ftRematch').classList.toggle('hidden',!(b.phase==='game_end'&&!FLP.replaying));
 board.querySelectorAll('[data-hire]').forEach(el=>el.addEventListener('click',()=>ftMove('hire',{slot:parseInt(el.dataset.hire)})));
 board.querySelectorAll('[data-zoom]').forEach(el=>el.addEventListener('click',()=>ftZoom(el.dataset.zoom,el.dataset.zslot)));
 board.querySelectorAll('[data-choose]').forEach(el=>el.addEventListener('click',()=>ftMove('choose',{choice:el.dataset.choose})));
  board.querySelectorAll('[data-dismiss]').forEach(el=>el.addEventListener('click',()=>ftMove('dismiss',{iid:parseInt(el.dataset.dismiss)})));
  if(old)FX.bump(board,'data-fx-count',oldCounts,ftCounts(b));
  FLP.prevAll={counts:ftCounts(b)};
  ftFlights(b,flightSnaps);
  FLP.prevBoard=b;
}
document.getElementById('ftJoin').addEventListener('click',()=>ftMove('join'));
document.getElementById('ftStart').addEventListener('click',()=>ftMove('start'));
document.getElementById('ftHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(FT_HOW_TO_PLAY_URL);
    else window.open(FT_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(FT_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('ftZoom').addEventListener('click',ftZoomClose);
document.getElementById('ftRefIcons').addEventListener('click',ftRefIcons);
document.getElementById('ftRefHowTo').addEventListener('click',ftRefHowTo);
document.getElementById('ftRematch').addEventListener('click',()=>ftMove('rematch'));
ftLoad(); // guard inside: route/panel decides (stale-router safe)
