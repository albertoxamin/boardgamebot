(function sevenWonders() {
  const root = document.getElementById('sevenwonders');
  const query = new URLSearchParams(location.search);
  const tg = tgInit();
  const route = tg.start || query.get('app') || '';
  if (!/^sevenwonders(-?\d+)?$/.test(route) && root.classList.contains('hidden')) return;
  root.classList.remove('hidden');
  document.getElementById('synced').classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  document.title = '7 Wonders';
  guideKey = 'sevenwonders';
  const style = document.createElement('link');
  style.rel = 'stylesheet';
  style.href = '/assets/sevenwonders/scripts/sevenwonders.css' + '?v=1';
  document.head.appendChild(style);
  const turn = document.getElementById('w7Turn');
  const table = document.getElementById('w7Table');
  const error = document.getElementById('w7Error');
  const state = {chat: route.slice('sevenwonders'.length) || query.get('chat_id'),
    board: null, selected: null, pending: false, replaying: false, sig: '', generation: 0};
  const esc = s => escapeHtml(String(s));
  const names = {day:'Day', night:'Night', build:'Build', sell:'Sell · +3 coins',
    wonder:'Wonder', recover:'Build for free'};
  const effects = {science:'wild science', recover:'build a discard free',
    'first color':'first card of each color free', first:'first turn of each Age free',
    last:'last turn of each Age free', 'last card':'play the seventh card',
    wsoc:'one basic resource', gpf:'one manufactured good'};
  const bonus = {
    18:'Basic resources cost 1 from the right.', 19:'Basic resources cost 1 from the left.',
    20:'Manufactured goods cost 1 from either side.', 21:'Take 5 coins.',
    38:'1 coin per brown card here and next door.', 39:'2 coins per grey card here and next door.',
    55:'3 coins and 1 VP per stage.', 56:'2 coins and 2 VP per grey card.',
    57:'1 coin and 1 VP per brown card.', 58:'1 coin and 1 VP per yellow card.',
    64:'1 VP per neighbouring brown card.', 65:'2 VP per neighbouring grey card.',
    66:'1 VP per neighbouring yellow card.', 67:'1 VP per neighbouring green card.',
    68:'1 VP per neighbouring red card.', 69:'7 VP for finishing your Wonder.',
    70:'1 VP per brown, grey and purple card in your city.', 71:'Wild science symbol.',
    72:'1 VP per neighbouring blue card.', 73:'1 VP per stage here and next door.',
    75:'3 coins and 1 VP per red card.'
  };

  function resources(b, cost) {
    if (cost === '1') return '1 coin';
    return [...cost].map(r => b.resources[r]).join(' + ') || 'Free';
  }
  function effect(stage) {
    return [stage.vp && stage.vp+' VP', stage.coins && stage.coins+' coins',
      stage.shields && stage.shields+' shield(s)', effects[stage.effect]].filter(Boolean).join(' · ');
  }
  function wonder(id) {
    return `<div class="w7-board" style="background-position:0 ${id/13*100}%"></div>`;
  }
  function face(b, id) {
    const card = b.cards[id];
    return `<span class="w7-face" style="background-position:${id%10/9*100}% ${Math.floor(id/10)/7*100}%">` +
      `<b>${esc(card.name)}</b></span>`;
  }
  function back(age, i) {
    return `<i class="w7-back" data-source="${i}" style="background-position:${(age-1)*50}% 0"></i>`;
  }
  function token(col) {
    return `<i class="w7-token" style="background-position:${col*20}% 0"></i>`;
  }
  function lobby(b) {
    const n = b.players.length;
    return `<div class="table-lobby"><div class="table-status"><b>3–7 players</b><span>${n}/7 seats</span></div>` +
      '<div class="table-seats">' + b.players.map((p,i) =>
        `<span>${esc(p.name)}${i===b.me?' (you)':''}</span>`).join('') +
      '</div></div><div class="w7-intro">Choose a Wonder. Draft seven cards down to two, one pick at a time. Build the strongest city over three Ages.</div>' +
      (b.is_player ? `${n<7?'<button id="w7Npc" class="primary" data-action="join_npc">Add NPC</button>':''}` +
        `<button id="w7Start" class="primary" data-action="start" ${n<3?'disabled':''}>${n<3?'Need '+(3-n)+' more to start':'Start game'}</button>` :
        n<7 && !window.__TV ? '<button id="w7Join" class="primary" data-action="join">Join 7 Wonders</button>':'') +
      '<a id="w7HowTo" href="https://www.youtube.com/watch?v=QVLUu7qkLWI" target="_blank" rel="noopener">How to play ↗</a>';
  }
  function sides(b) {
    const p = b.players[b.me];
    return `<h3>${esc(p.wonder_name)} · Choose your side</h3><div class="w7-sides">` +
      b.choices.map(m => {
        const id = p.wonder + (m.kind==='night' ? 7 : 0);
        return `<button data-move="${m.id}">${wonder(id)}<strong>${names[m.kind]}</strong>` +
          `<small>${b.stages[id].map(effect).join(' → ')}</small></button>`;
      }).join('') + '</div>';
  }
  function payment(b, m) {
    if (!m.cost) return 'Free';
    const n = b.players.length;
    const neighbour = dir => esc(b.players[(b.me+dir+n)%n].name);
    const trade = [m.left && `${m.left} → ${neighbour(1)}`,
      m.right && `${m.right} → ${neighbour(-1)}`].filter(Boolean);
    return trade.length ? trade.join(' · ') : '1 coin';
  }
  function preview(b) {
    if (state.selected === null) return '';
    const id = b.my_hand[state.selected];
    const c = b.cards[id], p = b.players[b.me];
    const stage = b.stages[p.wonder][p.stages];
    const moves = b.choices.filter(m => m.card === id);
    const chain = c.chain.length ? ' · Free via ' + c.chain.map(esc).join(' or ') : '';
    let html = `<aside class="w7-preview"><div>${face(b,id)}<div><strong>${esc(c.name)}</strong>` +
      `<small>${bonus[id] || c.effect}</small><small>${resources(b,c.cost)}${chain}</small>`;
    if (b.phase !== 'recover') {
      if (!moves.some(m => m.kind==='build')) html += `<small class="w7-blocked">${p.city.includes(id)?'Already built':'Cannot afford building'}</small>`;
      if (stage) html += `<small>Stage ${p.stages+1}: ${resources(b,stage.cost)} → ${effect(stage)}</small>`;
    }
    html += '</div></div><div class="w7-options">';
    for (const kind of ['build','wonder','sell','recover']) {
      const plans = moves.filter(m => m.kind===kind);
      if (!plans.length) continue;
      if (plans.length > 1) {
        html += `<label>${names[kind]} trade<select data-plan="${kind}">` +
          plans.map(m => `<option value="${m.id}">${payment(b,m)}</option>`).join('') + '</select></label>';
      }
      html += `<button data-move="${plans[0].id}" data-kind="${kind}">${names[kind]}` +
        (plans.length===1 && ['build','wonder'].includes(kind) ? `<small>${payment(b,plans[0])}</small>`:'') + '</button>';
    }
    return html + '</div></aside>';
  }
  function hand(b) {
    const pickable = b.can_act && !state.pending && !state.replaying;
    return `<div class="w7-hand">` + b.my_hand.map((id,i) =>
      `<button type="button" data-hand="${i}" aria-pressed="${state.selected===i}" ${pickable?'':'disabled'}>` +
      face(b,id) + '</button>').join('') + '</div>' + (pickable ? preview(b) : '');
  }
  function city(b, i) {
    const p = b.players[i], mine = i === b.me, n = b.players.length;
    const total = Object.values(p.scores).reduce((a,x) => a+x,0);
    const side = !b.is_player ? '' : mine ? 'You' : i===(b.me+1)%n ? 'Left' : i===(b.me+n-1)%n ? 'Right' : '';
    const icons = {w:[7,1],s:[7,0],c:[8,0],o:[9,0],f:[8,1],g:[9,1],p:[9,2]};
    const goods = p.production.map(slot => '<span>' + [...slot].map(r => {
      const [x,y] = icons[r];
      return `<i class="w7-resource" aria-label="${b.resources[r]}" title="${b.resources[r]}" style="background-position:${-20*x}px ${-20*y}px"></i>`;
    }).join('/') + '</span>').join('');
    const built = b.stages[p.wonder].map((_,j) =>
      `<span data-stage="${i}-${j}" class="${j<p.stages?'w7-built':''}">${j<p.stages?'✓ ':''}${j+1}</span>`).join('');
    const played = p.city.map((id,j) =>
      `<span data-placed="${i}-${j}" title="${esc(b.cards[id].name)}">${face(b,id)}</span>`).join('');
    return `<section class="w7-city ${mine?'w7-mine':''}" data-city="${i}">` +
      `<header>${p.hand_count?back(b.age,i)+p.hand_count:''}<b>${esc(p.name)}${side?' · '+side:''}</b>` +
      `<span>${p.ready?'✓ ':''}${token(0)}${p.coins} <i class="w7-shield"></i>${p.shields}</span><strong>${total} VP</strong></header>` +
      `<div class="w7-goods">${goods}</div>` +
      `<div class="w7-land">${wonder(p.wonder)}<div>${built}</div></div>` +
      `<div class="w7-collection">${played}</div>` +
      `<div class="w7-tokens">${p.tokens.map(t => token({'-1':2,1:3,3:4,5:5}[t])).join('')}</div>` +
      (b.phase==='game_end' ? '<div class="w7-scores">' + Object.entries(p.scores).map(([k,v]) =>
        `<span>${k} <b>${v}</b></span>`).join('') + '</div>' : '') + '</section>';
  }

  function draw(b) {
    const prev = state.board;
    const sig = JSON.stringify([b,state.selected,state.replaying,state.pending]);
    if (sig===state.sig) return;
    const oldSeats = FX.snap('#sevenwonders [data-source]', 'data-source');
    const oldHand = [...root.querySelectorAll('[data-hand] .w7-face')].map(el => FX.snapEl(el));
    const plans = [...root.querySelectorAll('select')].map(s => s.value);
    root.setAttribute('aria-busy', String(state.pending || state.replaying));
    root.classList.toggle('w7-active', b.phase!=='lobby');
    const players = b.players;
    let html = '';
    if (b.phase==='lobby') {
      turn.textContent = 'Build a city · Second edition';
      html = lobby(b);
    } else {
      const waiting = (b.waiting||[]).map(i => players[i].name).join(', ');
      const hint = state.pending ? 'Sending pick…' : state.replaying ? 'NPCs choosing · tap to skip' :
        !b.can_act ? 'Waiting for '+waiting :
        b.phase==='recover' ? 'Choose a discard to build for free' :
        b.phase==='extra' ? 'Babylon · play your last card' :
        b.phase==='side' ? 'Day or Night?' : 'Tap a card to preview your pick';
      const step = b.turn===7 ? 'Extra turn' : `${b.turn}/6 · ${b.age===2?'Pass right':'Pass left'}`;
      turn.textContent = b.phase==='game_end' ? 'Victory · '+b.winners.map(i => players[i].name).join(' & ') :
        (b.age ? `Age ${['','I','II','III'][b.age]} · ${step}` : 'Choose your Wonder');
      if (!b.is_player && !window.__TV) html += '<div class="lobby-note">Spectating · view only</div>';
      if (b.phase!=='game_end') html += `<div class="w7-hint" role="status">${esc(hint)}</div>`;
      if (b.phase==='side') {
        if (b.can_act && !state.pending && !state.replaying) html += sides(b);
        html += '<div class="table-seats">' + players.map(p =>
          `<span>${esc(p.name)} · ${esc(p.wonder_name)} ${p.ready?'✓':''}</span>`).join('') + '</div>';
      } else {
        if (b.is_player && b.my_hand.length && (b.phase!=='recover'||b.can_act)) html += hand(b);
        if (b.phase==='game_end' && !window.__TV?.spectator) html += '<button id="w7Rematch" class="primary" data-action="rematch">Rematch</button>';
        const order = players.map((_,i) => (i+(b.me||0))%players.length);
        html += '<div class="w7-cities">' + order.map(i => city(b,i)).join('') + '</div>';
        if (b.log.length) html += '<div class="log">'+b.log.map(esc).join('<br>')+'</div>';
      }
    }
    table.innerHTML = html;
    for (const select of table.querySelectorAll('select')) {
      if ([...select.options].some(o => plans.includes(o.value))) select.value = plans.find(v => [...select.options].some(o => o.value===v));
    }
    if (prev && prev.age && b.age && !FX.reduced()) {
      players.forEach((p,i) => {
        const old = prev.players[i];
        if (!old) return;
        const find = s => root.querySelector(s);
        for (let j=old.city.length; j<p.city.length; j++) {
          const src = i===b.me ? oldHand[prev.my_hand.indexOf(p.city[j])] : oldSeats[i];
          FX.flyTo(find(`[data-placed="${i}-${j}"] .w7-face`),src);
        }
        if (p.stages>old.stages) FX.flyTo(find(`[data-stage="${i}-${old.stages}"]`),oldSeats[i]);
        if (p.coins!==old.coins || p.city.length!==old.city.length || p.tokens.length!==old.tokens.length)
          find(`[data-city="${i}"] header`).classList.add('w7-pulse');
      });
    }
    state.board = b;
    state.sig = sig;
  }
  function request(action, extra={}) {
    const path = action==='move' ? '/api/sevenwonders/move' : '/api/sevenwonders/create';
    return window.apiJson(path, {method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({init_data:tg.init,chat_id:state.chat,...extra})});
  }
  async function move(action, choice) {
    if (state.pending || state.replaying) return;
    const before = state.board;
    state.pending = true;
    state.generation++;
    state.selected = null;
    error.textContent = '';
    if (choice) {
      const optimistic = JSON.parse(JSON.stringify(before));
      optimistic.can_act = false;
      optimistic.players[before.me].ready = true;
      draw(optimistic);
    }
    try {
      const r = await request('move',{action,choice});
      if (!r.ok || !r.game) throw Error(r.error || 'Could not submit move');
      state.pending = false;
      if (r.npc_replay && r.npc_replay.length>2) {
        let frame;
        window.NPC_REPLAY.play(r.npc_replay,r.game,{
          maxTotalMs:2100, setBoard:b=>{frame=b;}, render:()=>draw(frame),
          onStart:()=>{state.replaying=true;}, onDone:()=>{state.replaying=false;}
        });
      } else draw(r.game);
    } catch (e) {
      state.pending = false;
      draw(before);
      error.textContent = e.message+' · checking the table…';
      refresh();
    }
  }
  root.addEventListener('click', e => {
    const btn = e.target.closest('button');
    if (!btn || state.pending || state.replaying) return;
    const d = btn.dataset;
    if (d.action) return move(d.action);
    if (d.move) {
      const plan = d.kind && root.querySelector(`[data-plan="${d.kind}"]`);
      return move('act',plan ? plan.value : d.move);
    }
    if (d.hand!==undefined) {
      state.selected = state.selected===+d.hand ? null : +d.hand;
      draw(state.board);
      root.querySelector('.w7-preview')?.scrollIntoView({block:'nearest'});
    }
  });
  async function refresh() {
    clearTimeout(state.timer);
    const generation = state.generation;
    let delay = 3000;
    try {
      if (state.pending || state.replaying) return;
      const auth = 'init_data='+encodeURIComponent(tg.init);
      if (!state.chat) {
        let games = [];
        try { games = (await window.apiJson('/api/sevenwonders/mygames?'+auth)).games || []; }
        catch (_) { /* fall back to direct lookup */ }
        state.chat = (games.find(g => g.phase!=='game_end') || games[0])?.chat_id || tg.id;
      }
      const r = await window.apiJson('/api/sevenwonders/game?chat_id='+encodeURIComponent(state.chat)+'&'+auth);
      if (generation!==state.generation) return;
      if (r.error) {
        state.board = state.selected = null;
        state.sig = '';
        table.replaceChildren();
        error.textContent = '';
        turn.textContent = r.error + ' · retrying…';
        delay = 10000;
        return;
      }
      if (!r.game && !state.board && !window.__TV) {
        const created = await request('create');
        if (!created.game) throw Error(created.error);
        draw(created.game);
      } else if (r.game) {
        if (error.textContent.startsWith('Connection lost')) error.textContent = '';
        if (state.board && (r.game.phase!==state.board.phase || r.game.turn!==state.board.turn || !r.game.can_act)) state.selected=null;
        draw(r.game);
      } else throw Error(r.error);
    } catch (_) {
      if (!state.board) turn.textContent = '7 Wonders · caricamento… riprovo tra pochi secondi';
      else error.textContent = 'Connection lost · retrying…';
      delay = window.retryMs(state);
    } finally {
      clearTimeout(state.timer);
      state.timer = setTimeout(refresh,delay);
    }
  }
  turn.textContent = tg.id ? '7 Wonders · caricamento…' : 'Open this board in Telegram.';
  if (tg.id) refresh();
})();
