const LDG={chat_id:null,init:'',board:null,timer:null};
// FB-0194: Lodge tutorial (same URL as the README link).
const LDG_HOW_TO_PLAY_URL='https://youtu.be/JrKc1YeEUyk?si=O-chYk1qCfnjd_LN';
const LD_ROOM_POS={1:[2,0],2:[3,0],3:[4,0],4:[0,1],5:[1,1]};
const LD_AMENITY_POS={1:[2,1],2:[3,1],3:[4,1],4:[0,2],5:[1,2],6:[2,2],7:[3,2],8:[4,2],9:[0,3],10:[1,3],11:[2,3],12:[3,3],13:[4,3],14:[0,4],15:[1,4],16:[2,4],17:[3,4],18:[4,4],19:[0,5],20:[1,5],21:[2,5],22:[3,5]};
const LD_GUEST_ROW={34:0,25:1,15:2,23:3,12:4,35:5,24:6,13:7,14:8,45:9};

function ldLog(s){const e=document.getElementById('ldLog');if(e)e.textContent+=s+'\n';}
function ldApi(path,opts){return fetch(path,opts).then(r=>r.json());}
function ldChatId(raw){let s=String(raw||'');if(s.startsWith('lodge'))s=s.slice(5);const n=parseInt(s,10);return isNaN(n)?0:n;}
async function ldLoad(){
 const tg=tgInit();
 if(!tg.id){document.getElementById('ldTurn').textContent='Open as Telegram Mini App via the bot link.';return;}
 LDG.init=tg.init;
 const qp=new URLSearchParams(location.search);
 const pref=ldChatId(tg.start)||ldChatId(qp.get('app'))||parseInt(qp.get('chat_id'),10)||ldChatId(tg.chat_instance);
 const r=await ldApi('/api/lodge/mygames?init_data='+encodeURIComponent(tg.init));
 const mine=r.games||[];
 let pick=mine.find(g=>g.chat_id===pref)||mine.find(g=>g.phase!=='game_end')||mine[0];
 if(!pick&&pref){
  // FB-0195: spectate the chat's game first (Fugu pattern) — without
  // this a spectator falls through to create and, after game_end,
  // spawns a brand-new game in the group.
  const spec=await ldApi('/api/lodge/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
  if(spec.ok)pick={chat_id:pref};
 }
 if(pick)ldSelect(pick.chat_id||pref);
 else if(pref){
  const cr=await ldApi('/api/lodge/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init,chat_id:pref})});
  if(cr.game)ldSelect(cr.game.chat_id||pref);else ldLog('⛔ '+(cr.error||'create failed'));
 }else document.getElementById('ldTurn').textContent='No Lodge game yet — send /lodge in a chat.';
}
async function ldSelect(chat_id){
 LDG.chat_id=chat_id;await ldRefresh();
 if(LDG.timer)clearInterval(LDG.timer);LDG.timer=setInterval(ldRefresh,3000);
}
async function ldRefresh(){
 if(!LDG.chat_id)return;
 const q='?chat_id='+encodeURIComponent(LDG.chat_id)+'&init_data='+encodeURIComponent(LDG.init);
 const r=await ldApi('/api/lodge/game'+q);
 if(r.game){LDG.board=r.game;ldRender();}
}
async function ldMove(action,extra){
 const body=Object.assign({chat_id:LDG.chat_id,action:action,init_data:LDG.init},extra||{});
 const r=await ldApi('/api/lodge/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 if(r.events)r.events.forEach(e=>ldLog(e));
 if(r.error)ldLog('⛔ '+r.error);
 if(r.game){LDG.board=r.game;ldRender();}
}
function ldTile(tile){
 if(!tile)return '<span class="ldempty"></span>';
 let name='Room',pos;
 if(tile>=900){const n=tile%100;pos=LD_AMENITY_POS[n]||[0,0];name='Amenity '+n;}
 else{const c=Math.floor(tile/100);pos=LD_ROOM_POS[c]||[0,0];
  name={1:'Purple',2:'Yellow',3:'Green',4:'Blue',5:'Red'}[c]+' room';}
 return '<span class="ldtile" title="'+escapeHtml(name)+'" style="background-position:-'+(pos[0]*34)+'px -'+(pos[1]*34)+'px"></span>';
}
function ldGuest(info){
 if(!info)return '';
 const pair=Math.floor(info.id/10),variant=info.id%10,row=LD_GUEST_ROW[pair];
 const sprite=(row===undefined)?'':('<span class="ldgsprite" style="background-position:-'+(variant*30)+'px -'+(row*22)+'px"></span>');
 return '<span class="ldguest">'+sprite+escapeHtml(info.colors_text||'')+' F'+info.floor+'</span>';
}
function ldButton(label,fn){
 const b=document.createElement('button');b.type='button';b.className='primary';b.textContent=label;
 b.addEventListener('click',fn);return b;
}
function ldRender(){
 const g=LDG.board;if(!g)return;
 const turn=document.getElementById('ldTurn'),display=document.getElementById('ldDisplay'),
  players=document.getElementById('ldPlayers'),actions=document.getElementById('ldActions'),
  join=document.getElementById('ldJoin'),npc=document.getElementById('ldNpc'),
  start=document.getElementById('ldStart'),rematch=document.getElementById('ldRematch'),
  howto=document.getElementById('ldHowTo');
 [join,npc,start,rematch,howto].forEach(el=>el.classList.add('hidden'));
 actions.innerHTML='';
 document.getElementById('ldLog').textContent=(g.log||[]).join('\n');
 const names=g.players.map((p,i)=>escapeHtml(p.name)+' <b>'+p.guest_total+'🚶</b> '+(p.score||0)+'🏆'+(i===g.actor?' · <b>turn</b>':'')).join(' · ');
 if(g.phase==='lobby')turn.innerHTML='🏔️ Lodge lobby — '+g.players.length+'/4 · '+names;
 else if(g.phase==='game_end')turn.innerHTML='🏆 '+escapeHtml((g.players[g.winner]||{}).name||'Winner')+' wins! · '+names;
 else turn.innerHTML='🏔️ Round '+g.round+(g.final?' (FINAL)':'')+(g.can_act?' · <b>your move</b>':'')+' · '+names;
 if(g.phase==='lobby'){display.innerHTML='';players.innerHTML='';}
 else {
  let html='<div class="ldlabel">🏗️ Rooms F1-F4</div>';
  (g.display.rooms||[]).forEach((row,i)=>{html+='<div class="ldrow">'+(row||[]).map(ldTile).join('')+'</div>';});
  html+='<div class="ldlabel">🚶 Guests</div>'+(g.display.guests||[]).map(ldGuest).join('');
  html+='<div class="ldlabel">🎁 Amenities</div>'+(g.display.amenities||[]).map(a=>ldTile(a.tile)).join('');
  html+='<div class="ldlabel">🛍️ Bags: rooms '+g.bags.rooms+' · guests '+g.bags.guests+' · amenities '+g.bags.amenities+'</div>';
  display.innerHTML=html;
  players.innerHTML=g.players.map((p,i)=>{
   let maxSlot=1;(p.floors||[]).forEach(cells=>(cells||[]).forEach(c=>{if(c.slot>maxSlot)maxSlot=c.slot;}));
   let ph='<div class="ldplayer"><b>'+escapeHtml(p.name)+'</b>'+(i===g.actor?' · <b>turn</b>':'')+
    ' · 🚶'+p.guest_total+' · floor bonus '+p.floor_bonus+' · amenity '+p.amenity_points+
    ' · 🏆'+p.score+' · 🔄'+p.refresh_tokens+' · valet '+ldGuest(p.valet)+'<div>';
   for(let f=0;f<4;f++){
    const bySlot={};(p.floors[f]||[]).forEach(c=>bySlot[c.slot]=c);
    ph+='<div class="ldrow"><span class="ldlabel" style="width:22px;margin:0">F'+(f+1)+'</span>';
    for(let s=0;s<=maxSlot;s++){
     const c=bySlot[s];
     if(!c)ph+='<span class="ldempty"></span>';
     else ph+='<span class="ldcell">'+ldTile(c.tile)+ldGuest(c.guest)+'</span>';
    }
    ph+='</div>';
   }
   ph+='</div></div>';return ph;
  }).join('');
 }
 if(g.phase==='lobby'){
  if(!g.is_player)join.classList.remove('hidden');
  npc.classList.remove('hidden');start.classList.remove('hidden');
  howto.classList.remove('hidden');return;
 }
 if(g.phase==='game_end'){rematch.classList.remove('hidden');return;}
 if(!g.can_act)return;
 (g.options||[]).forEach(o=>actions.appendChild(ldButton(o.label,()=>ldMove('move',{code:o.code}))));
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
