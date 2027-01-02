const WIN=200;

const F7_HOW_TO_PLAY_URL = 'https://youtu.be/PZcjfZJwx4w?si=-CAUqXc0peWOL5x1';
let G=null;
let guideKey='games';
// Router: same Main Mini App serves both games. startapp=regicide<chat_id>
// (or ?app=regicide in private) shows Regicide, else Flip 7.
(function router(){
 try{let start=new URLSearchParams(location.search).get('app')||'';
  try{let p=new URLSearchParams(Telegram.WebApp.initData||''); start=start||p.get('start_param')||'';}catch(e){}
  if(String(start).startsWith('regicide')){document.getElementById('regicide').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='⚔️ Regicide';}
  else if(String(start).startsWith('odin')){document.getElementById('odin').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🛡️ Odin';}
  else if(String(start).startsWith('leaves')){document.getElementById('leaves').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🍃 13 Leaves';}
  else if(String(start).startsWith('lsd')){document.getElementById('lsd').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='😈 Summon Demons';}
  else if(String(start).startsWith('spots')){document.getElementById('spots').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🐶 Spots';}
  else if(String(start).startsWith('ludo')){document.getElementById('ludo').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🎲 Ludo';}
  else if(String(start).startsWith('yahtzee')){document.getElementById('yahtzee').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🎲 Yahtzee';}
  else if(String(start).startsWith('fliptoons')){document.getElementById('fliptoons').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🦋 Fliptoons';}
  else if(String(start).startsWith('tornado')){document.getElementById('tornado').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🛥️ Tornado Splash';}
   else if(String(start).startsWith('castlecombo')){document.getElementById('castlecombo').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏰 Castle Combo';}
   else if(String(start).startsWith('artichokes')){document.getElementById('artichokes').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🥬 Abandon All Artichokes';}
   else if(String(start).startsWith('fellowship')){document.getElementById('fellowship').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='💍 Fellowship of the Ring';}
   else if(String(start).startsWith('azul')){document.getElementById('azul').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🔷 Azul';}
    else if(String(start).startsWith('toybattle')){document.getElementById('toybattle').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🎯 Toy Battle';}
    else if(String(start).startsWith('tokaidoduo')){document.getElementById('tokaidoduo').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🗾 Tokaido Duo';}
     else if(String(start).startsWith('altay')){document.getElementById('altay').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏜️ Altay';}
     else if(String(start).startsWith('blackflag')){document.getElementById('blackflag').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏴‍☠️ Black Flag';}
      else if(String(start).startsWith('rumblenation')){document.getElementById('rumblenation').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='⚔️ Rumble Nation';}
       else if(String(start).startsWith('fadenfroh')){document.getElementById('fadenfroh').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🪡 Fadenfroh';}
       else if(String(start).startsWith('popcorn')){document.getElementById('popcorn').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🍿 Popcorn';}
       else if(String(start).startsWith('fugu')){document.getElementById('fugu').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🐡 Fugu';}
  else if(String(start).startsWith('lodge')){document.getElementById('lodge').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏔️ Lodge';}
  else if(String(start).startsWith('cafebaras')){document.getElementById('cafebaras').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='☕ Café Baras';}
  else if(String(start).startsWith('harvest')){document.getElementById('harvest').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🌾 Harvest';}
  else if(String(start).startsWith('rivervalleyglassworks')||String(start).startsWith('rvg')){document.getElementById('rivervalleyglassworks').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🫙 River Valley Glassworks';}
  else if(String(start).startsWith('knarr')){document.getElementById('knarr').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='⛵ Knarr';}
  else if(String(start).startsWith('agentavenue')){document.getElementById('agentavenue').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🕵️ Agent Avenue';}
  else if(String(start).startsWith('catan')){document.getElementById('catan').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='Catan';}
  else if(String(start).startsWith('solstis')){document.getElementById('solstis').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏔️ Solstis';}
  else if(String(start).startsWith('coffeerush')){document.getElementById('coffeerush').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='☕ Coffee Rush';}
  else if(String(start).startsWith('pointsalad')){document.getElementById('pointsalad').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🥗 Point Salad';}
  else if(String(start).startsWith('forestshuffle')){document.getElementById('forestshuffle').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🌲 Forest Shuffle';}
  else if(String(start).startsWith('potionexplosion')){document.getElementById('potionexplosion').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🧪 Potion Explosion';}
  else if(String(start).startsWith('thecrew')){document.getElementById('thecrew').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🚀 The Crew';}
  else if(String(start).startsWith('biomos')){document.getElementById('biomos').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🌍 Biomos';}
  else if(String(start).startsWith('carnuta')){document.getElementById('carnuta').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🧙 Carnuta';}
else if(String(start).startsWith('wanderingtowers')){document.getElementById('wanderingtowers').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏰 Wandering Towers';}
  else if(String(start).startsWith('resarcana')){document.getElementById('resarcana').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🔮 Res Arcana';}
  else if(String(start).startsWith('seasaltpaper')){document.getElementById('seasaltpaper').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🐚 Sea Salt and Paper';}
  else if(String(start).startsWith('reforest')){document.getElementById('reforest').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🌳 Reforest';}
  else if(String(start).startsWith('harmonies')){document.getElementById('harmonies').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🦁 Harmonies';}
  else if(String(start).startsWith('parks')){document.getElementById('parks').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏞️ Parks';}
  else if(String(start).startsWith('citadelsduel')){document.getElementById('citadelsduel').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏰 Citadels Duel';}
  else if(String(start).startsWith('finca')){document.getElementById('finca').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🫏 Finca';}
  else if(String(start).startsWith('loveletter')){document.getElementById('loveletter').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='💌 Love Letter';}
  else if(String(start).startsWith('sevenwondersduel')){document.getElementById('sevenwondersduel').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏛️ 7 Wonders Duel';}
  else if(String(start).startsWith('sevenwonders')){document.getElementById('sevenwonders').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏺 7 Wonders';}
  else if(String(start).startsWith('pixies')){document.getElementById('pixies').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🧚 Pixies';}
  else if(String(start).startsWith('shallowsea')){document.getElementById('shallowsea').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🐠 Shallow Sea';}
  else if(String(start).startsWith('everbloom')){document.getElementById('everbloom').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🌸 Everbloom';}
  else if(String(start).startsWith('rummikub')){document.getElementById('rummikub').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🧱 Rummikub';}
  else if(String(start).startsWith('tinderblox')){document.getElementById('tinderblox').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🔥 Tinderblox';}
  else if(String(start).startsWith('whitecastleduel')){document.getElementById('whitecastleduel').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🏯 White Castle Duel';}
  else if(String(start).startsWith('kelp')){document.getElementById('kelp').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🦈🐙 Kelp';}
  else if(String(start).startsWith('pergola')){document.getElementById('pergola').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🌿 Pergola';}
  else if(String(start).startsWith('sintra')){document.getElementById('sintra').classList.remove('hidden');document.getElementById('synced').classList.add('hidden');document.querySelector('h1').textContent='🪟 Azul: Sintra';}
         }catch(e){}

  let panelKeys={catan:'catan',regicide:'regicide',odin:'odin',leaves:'leaves',lsd:'lsd',spots:'spots',
    ludo:'ludo',
    yahtzee:'yahtzee',fliptoons:'fliptoons',castlecombo:'castlecombo',tornado:'tornado',
     artichokes:'artichokes',fellowship:'fellowship',azul:'azul',toybattle:'toybattle',tokaidoduo:'tokaidoduo',altay:'altay',blackflag:'blackflag',rumblenation:'rumblenation',fadenfroh:'fadenfroh',popcorn:'popcorn',fugu:'fugu',lodge:'lodge',cafebaras:'cafebaras',harvest:'harvest',rivervalleyglassworks:'rivervalleyglassworks',knarr:'knarr',agentavenue:'agentavenue',solstis:'solstis',coffeerush:'coffeerush',pointsalad:'pointsalad',forestshuffle:'forestshuffle',potionexplosion:'potionexplosion',thecrew:'thecrew',biomos:'biomos',carnuta:'carnuta',wanderingtowers:'wanderingtowers',resarcana:'resarcana',seasaltpaper:'seasaltpaper',reforest:'reforest',harmonies:'harmonies',parks:'parks',citadelsduel:'citadelsduel',finca:'finca',loveletter:'loveletter',sevenwondersduel:'sevenwondersduel',sevenwonders:'sevenwonders',pixies:'pixies',shallowsea:'shallowsea',everbloom:'everbloom',rummikub:'rummikub',tinderblox:'tinderblox',whitecastleduel:'whitecastleduel',kelp:'kelp',pergola:'pergola',sintra:'sintra'};
  for(let panel in panelKeys){let el=document.getElementById(panel);
    if(el&&!el.classList.contains('hidden')){guideKey=panelKeys[panel];break;}}
  // Skeuomorphism theme scope: Flip 7 only (no other panel shown).
  if(guideKey==='games')document.body.classList.add('f7-skeuo');
  let btn=document.getElementById('guideBtn');if(btn)btn.classList.remove('hidden');
  // Flip 7 is the one guide key that differs from its assets directory.
  let rb=document.getElementById('rulebookBtn');
  if(rb){let dir=guideKey==='games'?'flip7':guideKey;
   rb.href=guideKey==='ludo'?'https://en.doc.boardgamearena.com/Gamehelpludo':
     'https://github.com/albertoxamin/boardgamebot/blob/main/assets/'+dir+'/rulebook.pdf';
   rb.classList.remove('hidden');}
 })();
// Sticky dice trays and fixed action buttons must clear the actual
// header / action rows, including when long labels wrap on a phone.
(function layout(){
 if(!window.ResizeObserver)return;
 const header=document.querySelector('.app-header');
 const panel=document.getElementById(guideKey==='games'?'synced':guideKey);
 const actions=panel&&panel.querySelector('[id$="Actions"]');
 const observer=new ResizeObserver(()=>{
  const style=document.documentElement.style;
  style.setProperty('--header-height',header.offsetHeight+'px');
  if(actions)style.setProperty('--action-height',actions.querySelector('button')?actions.offsetHeight+'px':'0px');
 });
 observer.observe(header);
 if(actions)observer.observe(actions);
})();
(function guide(){
 let btn=document.getElementById('guideBtn'),box=document.getElementById('guideOverlay'),
     closeBtn=document.getElementById('guideClose'),title=document.getElementById('guideTitle'),
     body=document.getElementById('guideBody'),cache={};
 if(!btn||!box||!closeBtn||!title||!body)return;
 function hide(){box.close();box.classList.add('hidden');btn.focus({preventScroll:true});}
 async function load(){
  let key=guideKey;
  title.textContent='How to play';
  if(cache[key]){title.textContent='How to play — '+cache[key].name;body.innerHTML=cache[key].guide;return;}
  body.textContent='Loading…';
  try{
   let r=await window.apiJson('/api/guide?key='+encodeURIComponent(key),{cache:'no-store'});
   if(!r.ok)throw new Error('not found');
   cache[key]={name:r.name,guide:r.guide};
   title.textContent='How to play — '+r.name;
   body.innerHTML=r.guide;
  }catch(e){
   body.textContent='Could not load the guide. ';
   let retry=document.createElement('button');
   retry.className='primary';retry.textContent='Try again';
   retry.addEventListener('click',load);body.appendChild(retry);
  }
 }
 btn.addEventListener('click',()=>{
  box.classList.remove('hidden');box.showModal();body.scrollTop=0;load();
 });
 closeBtn.addEventListener('click',hide);
 box.addEventListener('click',e=>{if(e.target===box)hide();});
 box.addEventListener('cancel',e=>{e.preventDefault();hide();});
})();
function buildDeck(){let d=[{k:'n',v:0}];for(let n=1;n<=12;n++)for(let i=0;i<n;i++)d.push({k:'n',v:n});
['+2','+4','+6','+8','+10','x2'].forEach(m=>d.push({k:'m',v:m}));
['Freeze','Flip Three','Second Chance'].forEach(a=>{for(let i=0;i<3;i++)d.push({k:'a',v:a})});return d;}
function shuffle(a){for(let i=a.length-1;i>0;i--){let j=Math.floor(Math.random()*(i+1));[a[i],a[j]]=[a[j],a[i]];}return a;}
function log(s){let e=document.getElementById('log');if(e)e.textContent+=s+'\n';}
function save(){localStorage.setItem('flip7_save',JSON.stringify(G));}
function score(p){if(p.status==='busted')return 0;let t=p.numbers.reduce((a,b)=>a+b,0);
 if(p.mods.includes('x2'))t*=2; t+=p.mods.filter(m=>m[0]==='+').reduce((a,b)=>a+parseInt(b.slice(1)),0);
 if(p.numbers.length===7)t+=15; return t;}
function active(){return G.players.map((p,i)=>p.status==='active'?i:-1).filter(i=>i>=0);}
function draw(){if(!G.deck.length){if(!G.aside.length)return null;G.deck=G.aside;G.aside=[];shuffle(G.deck);log('🔀 Deck reshuffled');}return G.deck.pop();}
function cs(c){return c.k==='n'?String(c.v):c.v;}
function addName(){let n=document.getElementById('names');if(!n)return;let d=document.createElement('div');d.innerHTML='<input placeholder="Player '+(n.children.length+1)+'">';n.appendChild(d);}
function startGame(){
 const names=[...document.querySelectorAll('#names input')].map(i=>i.value.trim()).filter(Boolean);
 if(names.length<2){alert('Add at least 2 players');return;}
 G={players:names.map(n=>({name:n,total:0,numbers:[],mods:[],sc:false,status:'active'})),
    deck:shuffle(buildDeck()),aside:[],dealer:0,round:1,phase:'dealing',current:0,queue:[],pending:null,flip3:null,q:[]};
 document.getElementById('setup').classList.add('hidden');document.getElementById('game').classList.remove('hidden');
 G.queue=G.players.map((_,i)=>(G.dealer+i)%G.players.length); log('🎮 Flip 7 started - first to '+WIN); advance(); render();
}
function applyCard(idx,card,inFlip3){
 const p=G.players[idx];
 if(card.k==='n'){ if(p.numbers.includes(card.v)){
   if(p.sc){p.sc=false;G.aside.push(card);log('💛 '+p.name+"'s Second Chance saved them from duplicate "+card.v);return 'saved';}
   p.status='busted';log('💥 '+p.name+' BUSTED on second '+card.v+' - 0 pts');return 'bust';}
  p.numbers.push(card.v);log('🎴 '+p.name+' flips '+card.v);
  if(p.numbers.length===7){log('🃏 FLIP 7! '+p.name+' +15 - round ends');return 'flip7';} return 'ok';}
 if(card.k==='m'){p.mods.push(card.v);log('🎴 '+p.name+' flips modifier '+card.v);return 'ok';}
 if(inFlip3){ if(card.v==='Second Chance'){if(!p.sc){p.sc=true;log('🎴 '+p.name+' flips Second Chance (kept)');}else log('🎴 Second Chance for '+p.name+' discarded (already has one)');}
  else {G.flip3.deferred.push(card.v);log('🎴 '+p.name+' flips '+card.v+' - deferred');} return 'ok';}
 G.pending={action:card.v,chooser:p.name}; log('🎴 '+p.name+' flips '+card.v+' - choose who gets it:'); return 'action';
}
function eligible(a){return active().filter(i=>!(a==='Second Chance'&&G.players[i].sc));}
function resolveAction(t){const a=G.pending.action;G.pending=null;const p=G.players[t];
 if(a==='Freeze'){p.status='frozen';log('❄️ '+p.name+' FROZEN - banks and leaves');}
 else if(a==='Second Chance'){p.sc=true;log('💛 '+p.name+' keeps a Second Chance');}
 else if(a==='Flip Three'){if(p.status!=='active'){log('🎲 Flip Three fizzles');}else{G.flip3={target:t,remaining:3,deferred:[],resume:G.phase};log('🎲 '+p.name+' must Flip Three!');}}
 afterAction(); render();}
function afterAction(){
 if(G.q.length){G.pending={action:G.q.shift(),chooser:G.players[G.lastChooser].name};}
 else if(G.phase==='playing'){ if(!active().length)endRound(); else endTurn(); }
 else {G.phase='dealing'; advance();}
}
function endTurn(){let n=G.players.length;for(let k=1;k<=n;k++){let i=(G.current+k)%n;if(G.players[i].status==='active'){G.current=i;return;}} endRound();}
function advance(){
 while(true){
  if(G.pending){ if(!eligible(G.pending.action).length){log('🗑 '+G.pending.action+' discarded - nobody can take it');G.pending=null;afterAction();continue;} return; }
  if(G.flip3){ let card=draw(); let out=card?applyCard(G.flip3.target,card,true):'done';
   if(out==='bust'){G.flip3=null; if(!active().length)endRound(); else if(G.phase==='dealing')advance(); else endTurn(); return;}
   if(out==='flip7'){endRound();return;}
   G.flip3.remaining--; if(G.flip3.remaining>0)continue;
   G.lastChooser=G.flip3.target; G.q.push(...G.flip3.deferred); let resume=G.flip3.resume; G.flip3=null; G.phase=resume; afterAction(); return; }
  if(G.phase==='dealing'){
   if(!G.queue.length){G.phase='playing';G.current=active().includes(G.dealer)?G.dealer:active()[0]; if(G.current===undefined)endRound(); return;}
   let idx=G.queue.shift(); if(G.players[idx].status!=='active')continue;
   let card=draw(); let out=applyCard(idx,card,false);
   if(out==='action')return; if(out==='flip7'){endRound();return;} continue; }
  return; }
}
function doHit(){let idx=G.current;let card=draw();let out=applyCard(idx,card,false);
 if(out==='action'){} else if(out==='flip7')endRound(); else if(out==='bust'){if(!active().length)endRound();else endTurn();}
 else endTurn(); if(out!=='flip7'&&G.phase!=='round_end'&&G.phase!=='game_end')advance(); render();}
function doStay(){let p=G.players[G.current];
 if(!p.numbers.length&&!p.mods.length&&!p.sc){alert('No cards yet - must Hit');return;}
 p.status='stayed';log('✅ '+p.name+' stays and banks'); if(!active().length)endRound(); else endTurn(); render();}
function endRound(){G.phase='round_end';G.flip3=null;G.pending=null;G.q=[];
 G.players.forEach(p=>{let s=score(p);p.last=s;p.total+=s;log('• '+p.name+': ['+p.numbers.join(',')+'] mods ['+p.mods.join(',')+'] → +'+s+' (total '+p.total+')');});
 let top=Math.max(...G.players.map(p=>p.total));
 if(top>=WIN){let lead=G.players.filter(p=>p.total===top);
  if(lead.length===1){G.phase='game_end';log('🏆 '+lead[0].name+' wins with '+top+' points!');
   sendToBot({winner:lead[0].name,score:top,round:G.round});} else log('🤝 Tie at 200+ - keep playing!');}
 else log('Round '+G.round+' over. First to '+WIN+'.'); save();}
function nextRound(){G.players.forEach(p=>{p.numbers.forEach(v=>G.aside.push({k:'n',v}));p.mods.forEach(m=>G.aside.push({k:'m',v:m}));if(p.sc)G.aside.push({k:'a',v:'Second Chance'});p.numbers=[];p.mods=[];p.sc=false;p.status='active';});
 G.round++;G.dealer=(G.dealer+1)%G.players.length;G.queue=G.players.map((_,i)=>(G.dealer+i)%G.players.length);
 G.phase='dealing';log('Dealer rotates to '+G.players[G.dealer].name+'. Round '+G.round);advance();render();}
function sendToBot(o){try{if(window.Telegram&&Telegram.WebApp&&Telegram.WebApp.sendData)Telegram.WebApp.sendData(JSON.stringify(o));}catch(e){}}
function render(){ if(!G)return; save();
 document.getElementById('roundInfo').textContent='Round '+G.round+' · Dealer '+G.players[G.dealer].name+' · Deck '+G.deck.length+' · First to '+WIN;
 document.getElementById('board').innerHTML='<div class="seats">'+G.players.map((p,i)=>{
  let pile=[...p.numbers].sort((a,b)=>a-b).map(v=>cardImg('n',v)).join('')+[...p.mods].sort((a,b)=>(a==='x2'?Infinity:parseInt(a.slice(1)))-(b==='x2'?Infinity:parseInt(b.slice(1)))).map(m=>cardImg('m',m)).join('')+(p.sc?cardImg('a','Second Chance'):'')||'<span class="small">no cards</span>';
  return '<div class="seat '+(G.phase==='playing'&&i===G.current?'current ':'')+p.status+'"><div class="seat-head"><span><span class="avatar">'+escapeHtml(p.name.slice(0,1).toUpperCase())+'</span>'+escapeHtml(p.name)+'</span><span class="score">'+p.total+'</span></div><div class="pile">'+pile+'</div></div>';}).join('')+'</div>';
 let t=document.getElementById('turnText'),ab=document.getElementById('actionBox');
 document.getElementById('hitBtn').classList.toggle('hidden',G.phase!=='playing'||!!G.pending);
 document.getElementById('stayBtn').classList.toggle('hidden',G.phase!=='playing'||!!G.pending);
 document.getElementById('nextBtn').classList.toggle('hidden',G.phase!=='round_end');
 document.getElementById('newBtn').classList.toggle('hidden',G.phase!=='game_end');
 if(G.pending){t.textContent=G.pending.chooser+' - who gets '+G.pending.action+'?';
  ab.innerHTML=''; eligible(G.pending.action).forEach(i=>{let b=document.createElement('button');b.className='targetbtn';b.textContent='➡️ '+G.players[i].name;b.addEventListener('click',()=>resolveAction(i));ab.appendChild(b);});}
 else ab.innerHTML='';
 if(G.phase==='playing')t.textContent='👉 '+G.players[G.current].name+' - Hit or Stay?';
 if(G.phase==='round_end')t.textContent='Round scored! Next round when ready.';
 if(G.phase==='game_end')t.textContent='🏆 Game over!';
 if(G.phase==='dealing')t.textContent='Dealing…';}
function escapeHtml(s){return s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
try{if(window.Telegram&&Telegram.WebApp){Telegram.WebApp.ready();Telegram.WebApp.expand();}}catch(e){}
// addEventListener (no inline onclick): survives Cloudflare Rocket Loader
// (hot-seat UI removed - Mini App is synced-only now; guards keep old code harmless)
['hitBtn','stayBtn','nextBtn','newBtn','startBtn','addBtn','resetBtn'].forEach(id=>{
 let el=document.getElementById(id); if(!el)return;
 el.addEventListener('click',()=>{({hitBtn:doHit,stayBtn:doStay,nextBtn:nextRound,newBtn:()=>location.reload(),startBtn:startGame,addBtn:addName,resetBtn:()=>{localStorage.removeItem('flip7_save');location.reload();}})[id]();});});
let saved=localStorage.getItem('flip7_save');
if(saved){try{G=JSON.parse(saved);document.getElementById('setup').classList.add('hidden');document.getElementById('game').classList.remove('hidden');log('↩️ Restored saved game');render();}catch(e){}}

// ---------- Synced mode: live Telegram games via /api (Mini App auto-login) ----------
const SYNC={user_id:0,chat_id:null,board:null,timer:null,retry:null,name:'',init:'',prevPiles:{},prevStatus:{},prevAll:null,replaying:false,moving:false};
// NPC replay ticks: several NPCs hitting in a row can run long; cap
// the whole replay here (shared stepper shrinks the tick, floor
// 300ms). Tune here.
const F7_REPLAY_MAX_MS=5600;
function f7Scored(b){return b.phase==='game_end'||b.phase==='round_end';}
function f7Counts(b){let c={'f:deck':b.deck_count};(b.players||[]).forEach((p,i)=>{
 let hs=handScore(p);
 c['f:'+i+':total']=p.total;c['f:'+i+':hand']=hs;c['f:'+i+':handtotal']=f7Scored(b)?p.total:p.total+hs;});return c;}
function syncLog(s){document.getElementById('syncLog').textContent+=s+'\n';}
function tgInit(){try{let id=Telegram.WebApp.initData||'';
 let p=new URLSearchParams(id);let u=p.get('user');if(u){let o=JSON.parse(u);
  return {id:o.id,name:o.first_name||'',init:id,start:p.get('start_param')||'',chat_instance:p.get('chat_instance')||p.get('chat_type')||''};}}catch(e){} return {id:0,name:'',init:'',start:'',chat_instance:''};}
function api(path,opts){return window.apiJson(path,opts);}
function f7ChatId(raw){let s=String(raw||'');
 if(s.startsWith('flip7'))s=s.slice(5);
 let n=parseInt(s,10); return isNaN(n)?0:n;}
function f7Schedule(){if(SYNC.retry)clearTimeout(SYNC.retry);
 SYNC.retry=setTimeout(loadGames, window.retryMs(SYNC));}
// Never leave a blank panel (Solstis FB-0355 pattern): any Flip 7
// load failure shows a message and retries instead of an empty
// Mini App.  Only the synced (Flip 7) panel is touched -- the
// router's panel show/hide for other games is untouched, and
// loadGames itself no-ops while another game's panel is shown.
function f7LoadError(){
 if(!SYNC.board)document.getElementById('syncTurn').textContent=
  '🎴 Flip 7 — ⏳ caricamento… riprovo tra pochi secondi.';
 f7Schedule();}
async function loadGames(){
 let synced=document.getElementById('synced');
 if(synced&&synced.classList.contains('hidden'))return; // other game
 let tg=tgInit();
 if(!tg.id){document.getElementById('syncBoard').innerHTML='<div class="table lobby-note">Open this page as a Telegram Mini App from a game board in the group.</div>';return;}
 SYNC.user_id=tg.id; SYNC.name=tg.name; SYNC.init=tg.init;
 if(!SYNC.board)document.getElementById('syncTurn').textContent=
  '🎴 Flip 7 — ⏳ caricamento…';
 let qp=new URLSearchParams(location.search);
 let pref=f7ChatId(tg.start)||f7ChatId(qp.get('app'))||
  parseInt(qp.get('chat_id'),10)||f7ChatId(tg.chat_instance);
 // A failed mygames call must not blank the panel -- fall through
 // to the direct game/create lookup for this chat.
 let mine=[];
 try{let r=await api('/api/mygames?init_data='+encodeURIComponent(tg.init));
  mine=r.games||[];}catch(e){mine=[];}
 try{
  let pick=mine.find(g=>g.chat_id===pref);
  if(!pick && pref){ // spectate the chat's game if one exists
   let spec=await api('/api/game?chat_id='+encodeURIComponent(pref)+'&init_data='+encodeURIComponent(tg.init));
   if(spec.ok) pick={chat_id:pref};}
  if(!pick) pick=mine.find(g=>g.phase!=='game_end') || mine[0];
  if(pick) await selectGame(pick.chat_id||pref);
  else if(pref){ // no game in this chat yet: create it automatically (you are creator)
   let cr=await api('/api/create',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({init_data:tg.init})});
   if(cr.game) await selectGame(cr.game.chat_id||pref); else f7LoadError();
 } else {
  document.getElementById('syncTurn').textContent='';
  document.getElementById('syncBoard').innerHTML='<div class="table lobby-note">No game yet. Send /flip7 in Telegram, then open the Mini App from the board.</div>';
 }
 }catch(e){f7LoadError();}
}
async function selectGame(chat_id){if(!chat_id)return; SYNC.chat_id=chat_id;
 if(SYNC.timer)clearInterval(SYNC.timer); SYNC.timer=setInterval(refreshBoard,3000);
 await refreshBoard();}
async function refreshBoard(){ if(!SYNC.chat_id||SYNC.replaying||SYNC.moving)return;
 let r,previous=SYNC.board;
 try{r=await api('/api/game?chat_id='+encodeURIComponent(SYNC.chat_id)+'&init_data='+encodeURIComponent(SYNC.init));}
 catch(e){r=null;}
 if(SYNC.moving||SYNC.replaying||previous!==SYNC.board)return;
 if(!r||!r.ok||!r.game){f7LoadError();return;}
 if(previous&&JSON.stringify(previous)===JSON.stringify(r.game))return;
 SYNC.board=r.game;
 try{renderSync();}catch(e){SYNC.board=previous;f7LoadError();}}
// Flip 7 sprite: 7 cols x 4 rows (cell 130x204 at full size)
const F7_POS={'0':[0,0],'1':[1,0],'10':[2,0],'11':[3,0],'12':[4,0],'2':[5,0],'+8':[6,0],
 '3':[0,1],'4':[1,1],'5':[2,1],'6':[3,1],'7':[4,1],'8':[5,1],'Second Chance':[6,1],
 '9':[0,2],'back':[1,2],'+10':[2,2],'+2':[3,2],'+4':[4,2],'+6':[5,2],'Freeze':[6,2],
 'Flip Three':[0,3],'x2':[1,3]};
function newIdx(prev,keys){let pool=[...prev],out=new Set();keys.forEach((k,i)=>{let j=pool.indexOf(k);if(j>=0)pool.splice(j,1);else out.add(i);});return out;}
// Revenge sprite (BGA flipsevenwithavengeance): 7x4, cell 130x204.
// row0: 0(Zero) 1 10 11 12 13 Lucky13; row1: 2 3 4 5 6 7 Unlucky7;
// row2: 8 9 back -10 -2 -4 -6; row3: -8 ÷2 Discard FlipFour JustOneMore Steal Swap
const F7V_POS={'zero':[0,0],'1':[1,0],'10':[2,0],'11':[3,0],'12':[4,0],'13':[5,0],'lucky13':[6,0],
 '2':[0,1],'3':[1,1],'4':[2,1],'5':[3,1],'6':[4,1],'7':[5,1],'unlucky7':[6,1],
 '8':[0,2],'9':[1,2],'back':[2,2],'-10':[3,2],'-2':[4,2],'-4':[5,2],'-6':[6,2],
 '-8':[0,3],'÷2':[1,3],'Discard':[2,3],'Flip Four!':[3,3],'Just One More!':[4,3],'Steal':[5,3],'Swap':[6,3]};
const F7V_LABEL={'zero':'The Zero','unlucky7':'Unlucky 7','lucky13':'Lucky 13'};
function cardImg(kind,v,extra,mode,choice){let revenge=mode==='revenge';
 let pos=(revenge?F7V_POS:F7_POS)[String(v)]||(revenge?[2,2]:[1,2]);
 let label=F7V_LABEL[String(v)]||String(v);
 return '<div class="fcard'+(revenge?' revenge':'')+(extra?' '+extra:'')+'" title="'+escapeHtml(label)+'"'
  +(choice?' role="button" tabindex="0" data-choice="'+escapeHtml(choice)+'"':'')
  +' style="background-position:-'+(pos[0]*44)+'px -'+(pos[1]*69)+'px"></div>';}
function f7Tokens(p){ // face-up card tokens, mirroring game.py player_cards
 let specials=[...(p.specials||[])],tokens=[];
 [...p.numbers].sort((a,b)=>a-b).forEach(v=>{
  let sp=specials.find(x=>({zero:0,unlucky7:7,lucky13:13})[x]===v);
  if(sp){specials.splice(specials.indexOf(sp),1);tokens.push(sp);}
  else tokens.push('n'+v);});
 [...p.modifiers].sort((a,b)=>{
   let rank=m=>m==='x2'||m==='÷2'?999:parseInt(m);
   return rank(a)-rank(b);})
  .forEach(m=>tokens.push(m==='÷2'?'mdiv2':'m'+m));
 return tokens;}
function f7TokenFace(token){
 if(F7V_LABEL[token])return token;
 if(token[0]==='n')return token.slice(1);
 if(token==='mdiv2')return '÷2';
 if(token[0]==='m')return token.slice(1);
 return token;}
function handScore(p){ // hypothetical hand if stayed now; bust = 0
 if(p.status==='busted') return 0;
 let t=(p.numbers||[]).reduce((a,b)=>a+b,0),mods=p.modifiers||[];
 if((p.specials||[]).length||mods.some(m=>m[0]==='-'||m==='÷2')){
  if((p.specials||[]).includes('zero')&&p.numbers.length!==7)return 0;
  if(mods.includes('÷2'))t=Math.floor(t/2);
  t-=mods.filter(m=>m[0]==='-').reduce((a,m)=>a-parseInt(m),0);
  t=Math.max(0,t);
 }else{
  if(mods.includes('x2')) t*=2;
  t+=mods.filter(m=>m[0]==='+').reduce((a,b)=>a+parseInt(b.slice(1)),0);
 }
 if(p.numbers.length===7) t+=15;
 return t;}
function f7Player(p){
 let initial=Array.from(p.name.replace(/^🤖\s*/,''))[0]||'•';
 return '<span class="avatar" aria-hidden="true">'+escapeHtml(initial.toUpperCase())+'</span>'
  +'<span class="player-name">'+escapeHtml(p.name)+'</span>'
  +(p.user_id===SYNC.user_id?'<span class="badge you">You</span>':'');
}
function f7Lobby(b,seated){
 let n=b.players.length;
 let hint=!seated?'Join to take a seat.':n<2?'Invite a friend or send /join_npc in Telegram.':'Any seated player can start the game.';
 let fan=['4','7','10'].map(v=>cardImg('n',v,'',b.mode)).join('');
 let seats=b.players.map(p=>'<div class="seat seat-head">'+f7Player(p)+'</div>').join('');
 return '<div class="lobby-note"><div class="fan" aria-hidden="true">'+fan+'</div>'
  +'<b>Game lobby</b><div>'+hint+'</div></div>'
  +'<div class="roster-title">Players <b>'+n+'</b></div><div class="seats">'+seats+'</div>';
}
function seatHtml(p,i,b){
 let isDealer=b.dealer===p.name, isTurn=b.phase==='playing'&&i===b.current_index;
 let isFlipping=!!(b.flip3&&b.flip3.target_index===i), f3cards=p.flip3_cards||[], isFlip3=isFlipping||f3cards.length>0;
 let tokens=f7Tokens(p);
 let cards=tokens.map(t=>({v:f7TokenFace(t),token:t}));
 if(p.second_chance)cards.push({v:'Second Chance',token:'sc'});
 let pileKeys=cards.map(c=>c.token), newCards=newIdx(SYNC.prevPiles[p.user_id]||[],pileKeys); SYNC.prevPiles[p.user_id]=pileKeys;
 let f3pool=[...f3cards];
 let pa=b.pending_action, iAmChooser=!SYNC.replaying&&b.is_player!==false&&pa&&pa.chooser_id===SYNC.user_id;
 let options=(pa&&pa.step==='card'&&iAmChooser)?(pa.options||[]):[];
 let targetable=!!(pa&&pa.step!=='card'&&iAmChooser&&(pa.targets||[]).includes(i));
 let justStayed=p.status==='stayed'&&SYNC.prevStatus[p.user_id]&&SYNC.prevStatus[p.user_id]!=='stayed';
 SYNC.prevStatus[p.user_id]=p.status;
 let pile=cards.map((c,ci)=>{let cls=[]; if(newCards.has(ci))cls.push('card-in');
   // Stayed: last card turned 90deg, the classic table signal.
   if(p.status==='stayed'&&ci===cards.length-1){cls.push('stayed-card'); if(justStayed)cls.push('stay-turn');}
   let j=f3pool.indexOf(c.token); if(j<0)j=f3pool.indexOf(String(c.v));
   if(j>=0){cls.push('f3card'); f3pool.splice(j,1);}
   let choice=i+':'+c.token, clickable=options.some(o=>o[0]===i&&o[1]===c.token);
   if(clickable)cls.push('clickable');
   if(pa&&pa.first&&pa.first[0]===i&&pa.first[1]===c.token)cls.push('selected');
   return cardImg('n',c.v,cls.join(' '),b.mode,clickable?choice:null);}).join('')
  ||'<span class="small">No cards</span>';
 let statusBadge=p.status==='active'?'': '<span class="badge">'+p.status+'</span>';
 let scored=f7Scored(b),hand=handScore(p);
 return '<div class="seat '+(isFlip3?'flip3 ':'')+(isTurn?'current ':'')+(targetable?'targetable ':'')+p.status+'"'+(targetable?' role="button" tabindex="0" data-target="'+i+'" title="Tap to give them the card"':'')+'>'
  +'<div class="seat-head">'+f7Player(p)
  +(isDealer?'<span class="badge dealer">Dealer</span>':'')+(isTurn?'<span class="badge turn">Turn</span>':'')
  +(isFlip3?'<span class="badge flip3">'+(isFlipping?'Flipping '+b.flip3.remaining+'…':(b.mode==='revenge'?'Flip Four':'Flip Three'))+'</span>':'')+statusBadge
  +'<span class="score"><span data-fx-count="f:'+i+':total">'+p.total+'</span> pts</span></div>'
  +'<div class="pile">'+pile+'</div>'
  +(isFlip3&&!isFlipping?'<div class="small">🎲 Subjected to Flip '+(b.mode==='revenge'?'Four':'Three')+' this round — forced card(s) have a dashed outline</div>':'')
  +'<div class="small breakdown"><span>Hand <b data-fx-count="f:'+i+':hand">+'+hand+'</b> → '
  +(scored?'Final':'Total')+' <b data-fx-count="f:'+i+':handtotal">'+(scored?p.total:p.total+hand)+'</b></span>'
  +(!scored&&p.last_round!=null?'<span>Last round +'+p.last_round+'</span>':'')
  +'</div></div>';}
function renderSync(){
 let b=SYNC.board;if(!b)return;
 let lobby=b.phase==='lobby',revenge=b.mode==='revenge',cur=b.players[b.current_index];
 let seated=b.is_player!==false&&b.players.some(p=>p.user_id===SYNC.user_id);
 let myTurn=seated&&!SYNC.replaying&&b.phase==='playing'&&!b.pending_action&&cur&&cur.user_id===SYNC.user_id;
 let board=document.getElementById('syncBoard');
 document.querySelector('h1').textContent=revenge?'Flip 7 Revenge':'Flip 7';
 if(window.showFlip7Turn)window.showFlip7Turn(SYNC.replaying?null:b);
 if(lobby){
  board.innerHTML=f7Lobby(b,seated);
 }else{
  let seats=b.players.map((p,i)=>seatHtml(p,i,b)).join('');
  let winner=b.players.find(p=>p.user_id===b.winner_id);
  let spec=seated?'':'<div class="lobby-note">Spectating · View only</div>';
  let deckAnim=SYNC.prevAll&&b.deck_count<SYNC.prevAll.counts['f:deck']?'card-in':'';
  board.innerHTML=spec+(winner?'<div class="lobby-note"><b>'+escapeHtml(winner.name)+' wins!</b></div>':'')
   +'<div class="deckpile"><span>'+cardImg('n','back',deckAnim,b.mode)
   +'<span data-fx-count="f:deck">'+b.deck_count+'</span> left</span>'
   +'<b>Round '+b.round+'</b><span>Goal '+WIN+'</span></div>'
   +'<div class="seats">'+seats+'</div>';
 }
 let hit=document.getElementById('syncHit'),stay=document.getElementById('syncStay');
 let zero=cur&&(cur.specials||[]).includes('zero');
 let canStay=myTurn&&!zero&&(cur.numbers.length||cur.modifiers.length||cur.second_chance);
 hit.classList.toggle('hidden',!myTurn);
 stay.classList.toggle('hidden',!canStay);
 if(myTurn){
  hit.textContent=canStay?'Hit':zero?'Hit · The Zero forces it':'Hit · No cards yet';
  stay.textContent='Stay · +'+handScore(cur);
 }
 let start=document.getElementById('syncStart'),rev=document.getElementById('syncRevenge');
 start.classList.toggle('hidden',!(lobby&&seated));
 start.disabled=b.players.length<2;
 start.textContent=start.disabled?'Waiting for another player':'Start game';
 rev.classList.toggle('hidden',!(lobby&&seated));
 rev.setAttribute('aria-checked',String(revenge));
 document.getElementById('syncHowTo').classList.toggle('hidden',!lobby);
 document.getElementById('syncJoin').classList.toggle('hidden',!lobby||seated);
 document.getElementById('syncRematch').classList.toggle('hidden',b.phase!=='game_end');
 let t=document.getElementById('syncTurn'),pa=b.pending_action;
 let hint='';
 if(SYNC.replaying)hint='NPC is playing… Tap to skip.';
 else if(pa&&pa.chooser_id===SYNC.user_id&&pa.first)hint='Tap another player’s card to swap.';
 else if(pa&&pa.chooser_id===SYNC.user_id&&!window.showFlip7Turn)hint=pa.action+' — tap a '+(pa.step==='card'?'card':'player');
 else if(pa&&!seated)hint='Waiting for '+pa.action+' choice';
 else if(b.phase==='playing'&&!seated&&cur)hint=cur.name+'’s turn';
 else if(b.phase==='round_end')hint='Round scored!';
 if(t.textContent!==hint)t.textContent=hint;
 let counts=f7Counts(b);
 if(SYNC.prevAll)FX.bump(board,'data-fx-count',SYNC.prevAll.counts,counts);
 SYNC.prevAll={counts};
}
const syncBoard=document.getElementById('syncBoard');
syncBoard.addEventListener('click',e=>{
 let card=e.target.closest('[data-choice]'),seat=e.target.closest('[data-target]');
 if(card)move('action',card.dataset.choice);
 else if(seat)move('action',+seat.dataset.target);
});
syncBoard.addEventListener('keydown',e=>{
 if((e.key==='Enter'||e.key===' ')&&e.target.matches('[role="button"]')){
  e.preventDefault();if(!e.repeat)e.target.click();
 }
});
async function move(action,target){
 if(!SYNC.chat_id||SYNC.replaying||SYNC.moving)return;
 let panel=document.getElementById('synced'),r;
 SYNC.moving=true;panel.setAttribute('aria-busy','true');
 try{
  r=await api('/api/move',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({chat_id:SYNC.chat_id,action:action,target_index:target,init_data:SYNC.init})});
 }catch(e){
  syncLog('Could not confirm the move. Checking the board…');
 }finally{
  SYNC.moving=false;panel.removeAttribute('aria-busy');
 }
 if(!r)return refreshBoard();
 if(r.error)syncLog('Move not accepted: '+r.error);
 if(r.game&&r.npc_replay&&r.npc_replay.length>2){
  // Events log after the replay: they would spoil the very cards
  // the ticks are showing.
  f7Replay(r.npc_replay,r.game,r.events||[]);return;}
 if(r.events)r.events.forEach(e=>syncLog(e));
 if(r.game)SYNC.board=r.game;
 renderSync();
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turns; SYNC.replaying locks input and suppresses the poll.
function f7Replay(frames,finalBoard,events){
 window.NPC_REPLAY.play(frames,finalBoard,{
  setBoard:b=>{SYNC.board=b;},
  render:renderSync,
  maxTotalMs:F7_REPLAY_MAX_MS,
  onStart:()=>{SYNC.replaying=true;},
  onDone:()=>{SYNC.replaying=false;events.forEach(e=>syncLog(e));}});}
document.getElementById('syncHit').addEventListener('click',()=>move('hit'));
document.getElementById('syncStay').addEventListener('click',()=>move('stay'));
document.getElementById('syncJoin').addEventListener('click',()=>move('join'));
document.getElementById('syncStart').addEventListener('click',()=>move('start'));
let _revBtn=document.getElementById('syncRevenge');
if(_revBtn)_revBtn.addEventListener('click',()=>move('revenge'));
document.getElementById('syncHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(F7_HOW_TO_PLAY_URL);
    else window.open(F7_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(F7_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('syncRematch').addEventListener('click',()=>move('rematch'));
(function autoSync(){
  if(guideKey==='catan')return;
  if(guideKey==='ludo')return;
  if(guideKey==='sevenwonders')return;
 // Regicide/Odin/LSD/Spots modes are started by their own scripts (loaded after this file).
  if(document.getElementById('regicide').classList.contains('hidden')&&document.getElementById('odin').classList.contains('hidden')&&document.getElementById('leaves').classList.contains('hidden')&&document.getElementById('lsd').classList.contains('hidden')&&document.getElementById('spots').classList.contains('hidden')&&document.getElementById('yahtzee').classList.contains('hidden')&&document.getElementById('fliptoons').classList.contains('hidden')&&document.getElementById('tornado').classList.contains('hidden')&&document.getElementById('castlecombo').classList.contains('hidden')&&document.getElementById('artichokes').classList.contains('hidden')&&document.getElementById('azul').classList.contains('hidden')&&document.getElementById('toybattle').classList.contains('hidden')&&document.getElementById('tokaidoduo').classList.contains('hidden')&&document.getElementById('altay').classList.contains('hidden')&&document.getElementById('blackflag').classList.contains('hidden')&&document.getElementById('rumblenation').classList.contains('hidden')&&document.getElementById('fadenfroh').classList.contains('hidden')&&document.getElementById('popcorn').classList.contains('hidden')&&document.getElementById('fugu').classList.contains('hidden')&&document.getElementById('lodge').classList.contains('hidden')&&document.getElementById('cafebaras').classList.contains('hidden')&&document.getElementById('harvest').classList.contains('hidden')&&document.getElementById('rivervalleyglassworks').classList.contains('hidden')&&document.getElementById('knarr').classList.contains('hidden')&&document.getElementById('agentavenue').classList.contains('hidden')&&document.getElementById('solstis').classList.contains('hidden')&&document.getElementById('coffeerush').classList.contains('hidden')&&document.getElementById('pointsalad').classList.contains('hidden')&&document.getElementById('forestshuffle').classList.contains('hidden')&&document.getElementById('potionexplosion').classList.contains('hidden')&&document.getElementById('thecrew').classList.contains('hidden')&&document.getElementById('biomos').classList.contains('hidden')&&document.getElementById('carnuta').classList.contains('hidden')&&document.getElementById('wanderingtowers').classList.contains('hidden')&&document.getElementById('resarcana').classList.contains('hidden')&&document.getElementById('seasaltpaper').classList.contains('hidden')&&document.getElementById('reforest').classList.contains('hidden')&&document.getElementById('harmonies').classList.contains('hidden')&&document.getElementById('parks').classList.contains('hidden')&&document.getElementById('citadelsduel').classList.contains('hidden')&&document.getElementById('finca').classList.contains('hidden')&&document.getElementById('loveletter').classList.contains('hidden')&&document.getElementById('sevenwondersduel').classList.contains('hidden')&&document.getElementById('pixies').classList.contains('hidden')&&document.getElementById('shallowsea').classList.contains('hidden')&&document.getElementById('everbloom').classList.contains('hidden')&&document.getElementById('rummikub').classList.contains('hidden')&&document.getElementById('tinderblox').classList.contains('hidden')&&document.getElementById('whitecastleduel').classList.contains('hidden')&&document.getElementById('kelp').classList.contains('hidden')&&document.getElementById('pergola').classList.contains('hidden')&&document.getElementById('sintra').classList.contains('hidden')) loadGames();})();