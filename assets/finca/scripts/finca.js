// Finca Mini App (FB-0334).  Prefix fi (checked against every
// other game script's callback/JS prefix -- fi was free).
// Board is the UI: tap a windmill blade to place/move/gust a
// farmer (a 👻 ghost marks where a move lands), tap a
// community to deliver its request tile, tap your action
// tiles to use them.  The only chips are finish/end and, when
// a delivery can be paid several ways, the payment choices.
const FI_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  regionSel: null};
const FI_REPLAY_MAX_MS = 9000;
// FB-0334: tutorial Annalisa linked for the 🎥 How to play button.
const FI_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=5gRZJLbiwms';
const FI_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/finca/rulebook.pdf';
const FI_FOODS = ['fig', 'almond', 'fish', 'orange', 'grape', 'lemon'];
const FI_EMOJI = {fig: '🍈', almond: '🌰', fish: '🐟',
  orange: '🍊', grape: '🍇', lemon: '🍋'};
const FI_ACTION = {double: '🔁 Double Move',
  gust: '🌬️ Gust of Wind', large: '🫏 Large Cart (10)',
  discount: '➖ Discount'};

function fiLog(s) {
  const e = document.getElementById('fiLog');
  if (e) e.textContent += s + '\n';
}
function fiApi(path, opts) { return fetch(path, opts).then(r => r.json()); }
function fiChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('finca')) s = s.slice('finca'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function fiOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function fiCanAct(b) {
  if (FI_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function fiCan(b, id) { return !!(fiCanAct(b) && fiOption(b, id)); }
function fiFoods(food) {
  return FI_FOODS.filter(f => (food || {})[f])
    .map(f => FI_EMOJI[f] + '×' + food[f]).join(' ') || '—';
}
function fiTile(b, tid) {
  const t = (b.tiles || {})[String(tid)] || {};
  return t.label || (tid ? '🎫' : '—');
}

// The windmill: 12 blades in a circle, donkey icons on the
// two dividing lines (after blades 6 and 12 in 1-based terms).
function fiWindmill(b) {
  if (b.phase === 'lobby') return '';
  const ghosts = {};
  (b.pending_options || []).forEach(o => {
    const m = o.id.match(/^move:(\d+)$/);
    if (m && fiCanAct(b)) {
      const src = parseInt(m[1], 10);
      const dest = (src + (b.farmers[src] || []).length) % 12;
      ghosts[dest] = true;
    }
  });
  let html = '<div class="fi-mill"><div class="fi-hub">🫏×' +
    b.carts_supply + '</div>';
  for (let i = 0; i < 12; i++) {
    const angle = i * 30 - 90;
    const x = 50 + 42 * Math.cos(angle * Math.PI / 180);
    const y = 50 + 42 * Math.sin(angle * Math.PI / 180);
    let act = '';
    ['place:', 'move:', 'gust:'].forEach(pre => {
      if (fiCan(b, pre + i)) act = pre + i;
    });
    const farmers = (b.farmers[i] || [])
      .map(pi => (b.players[pi] || {}).color || '⚪').join('');
    html += `<div class="fi-blade${act ? ' fi-clickable fi-target' : ''}` +
      `${ghosts[i] ? ' fi-ghost' : ''}" ` +
      (act ? `data-fi-act="${act}" ` : '') +
      `style="left:${x}%;top:${y}%" title="Blade ${i + 1}">` +
      `<span class="fi-blade-food">${FI_EMOJI[b.blades[i]]}</span>` +
      `<span class="fi-blade-farmers">${farmers}` +
      `${ghosts[i] ? '👻' : ''}</span></div>`;
    if (i === 5 || i === 11) {
      const a2 = (i + 0.5) * 30 - 90;
      const x2 = 50 + 50 * Math.cos(a2 * Math.PI / 180);
      const y2 = 50 + 50 * Math.sin(a2 * Math.PI / 180);
      html += `<span class="fi-donkey" style="left:${x2}%;top:${y2}%"` +
        ' title="Cross for a donkey cart">🫏</span>';
    }
  }
  return html + '</div>';
}

function fiRegions(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="fi-regions">';
  (b.regions || []).forEach((r, i) => {
    const opts = (b.pending_options || [])
      .filter(o => o.id.startsWith('deliver:' + i + ':'));
    const act = fiCanAct(b) && opts.length === 1 ? opts[0].id : '';
    const sel = fiCanAct(b) && opts.length > 1 ? 'sel:' + i : '';
    html += `<div class="fi-region${r.closed ? ' fi-closed' : ''}` +
      `${act || sel ? ' fi-clickable fi-target' : ''}` +
      `${FI_.regionSel === i ? ' fi-selected' : ''}" ` +
      (act || sel ? `data-fi-act="${act || sel}" ` : '') + '>' +
      `<b>${escapeHtml(r.name)}</b> ` +
      (r.closed ? '🏡'
        : `<span class="fi-tile">${escapeHtml(fiTile(b, r.top))}</span>` +
          ` <span class="fi-stack">×${r.stack_count}</span>` +
          `<div class="fi-finca">🏡 ${escapeHtml(r.finca_label || '')} 5⭐</div>`) +
      '</div>';
  });
  return html + '</div>';
}

function fiPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="fi-player${actor ? ' fi-current' : ''}">`;
  html += '<div class="fi-phead">' +
    `<b>${actor ? '▶️ ' : ''}${p.color} ${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="fi-pill">⭐ ${p.score}</span>` +
    `<span class="fi-pill">🫏×${p.carts}</span>` +
    `<span class="fi-pill">🎫×${(p.tiles || []).length}</span>` +
    `<span class="fi-pill">🏡×${(p.fincas || []).length}</span>` +
    (p.bonus || []).map(v =>
      `<span class="fi-pill">🎁${v}⭐</span>`).join('') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  html += `<div class="fi-food">${fiFoods(p.food)}</div>`;
  if ((p.tiles || []).length)
    html += '<div class="fi-tiles">' + p.tiles.map(t =>
      `<span class="fi-tile">${escapeHtml(fiTile(b, t))}</span>`)
      .join(' ') + '</div>';
  if (me && (p.actions || []).length) {
    html += '<div class="fi-actiontiles">' + p.actions.map(a => {
      const id = 'act:' + a;
      const act = fiCan(b, id) ? id : '';
      return `<span class="fi-actiontile${act ? ' fi-clickable fi-target' : ''}"` +
        (act ? ` data-fi-act="${act}"` : '') + '>' +
        FI_ACTION[a] + '</span>';
    }).join('') + '</div>';
  } else if ((p.actions || []).length) {
    html += `<div class="fi-food">🎴×${p.actions.length}</div>`;
  }
  return html + '</div>';
}

function fiHint(b) {
  if (!fiCanAct(b)) return '';
  if (b.step === 'place')
    return '🌾 First Harvest — tap a blade to place a farmer ' +
      'and take 1 food.';
  const mode = (b.turn || {}).mode;
  if (mode === 'gust')
    return '🌬️ Tap the blade your farmer gusts to.';
  if (mode === 'delivering')
    return '🫏 Tap communities to deliver (' +
      b.turn.capacity + ' food capacity left), then finish.';
  if (mode === 'moved')
    return '🔁 Tap Double Move to move again, or end your turn.';
  if (mode === 'extra_move')
    return '🔁 Tap one of your farmers\' blades to move again.';
  return '🫏 Tap a blade with your farmer to move it (👻 = ' +
    'where it lands), or a community to deliver.';
}

function fiRender() {
  const b = FI_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + FI_.replaying +
    '|' + FI_.regionSel;
  if (sig === FI_.sig) return;
  FI_.sig = sig;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🫏 Finca' +
    (FI_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (fiCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('fiTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="fi-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="fi-end-line">${pl.color} ` +
          `${escapeHtml(pl.name)}: ⭐ ${pl.score} · ` +
          `🎫×${(pl.tiles || []).length} · ` +
          `🏡×${(pl.fincas || []).length}</div>`
        ).join('') + '</div>'
      : (b.phase === 'play'
         ? '<div class="fi-status">🏡 wooden fincas left ' +
           b.wooden_left + '/' + b.wooden_total +
           (b.bonus_tiles
             ? ' · 🎁 bonus ' + (b.bonus_stack || []).join('/')
             : '') + '</div>'
         : '');
  document.getElementById('fiMain').innerHTML =
    fiWindmill(b) + fiRegions(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('fiPlayers').innerHTML =
    order.map(i => fiPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join, toggle the mini-expansions, and start ' +
      'when ready (' + (b.players || []).length + '/' +
      (b.max_players || 5) + ' players, 2-5).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (FI_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!fiCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="fi-hint">' + escapeHtml(fiHint(b)) + '</p>';
    // Payment choices for a selected community, then finish/end.
    if (FI_.regionSel !== null)
      (b.pending_options || [])
        .filter(o => o.id.startsWith('deliver:' + FI_.regionSel + ':'))
        .forEach(o => {
          html += `<button class="fi-actbtn" data-fi-act="${o.id}">` +
            escapeHtml(o.label) + '</button>';
        });
    ['finish', 'end'].forEach(id => {
      const o = fiOption(b, id);
      if (o) html += `<button class="fi-actbtn" data-fi-act="${id}">` +
        escapeHtml(o.label) + '</button>';
    });
  }
  document.getElementById('fiActions').innerHTML = html;
  const log = document.getElementById('fiLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('fiJoin'); else hide('fiJoin');
  if (lobby && b.is_player) show('fiNpc'); else hide('fiNpc');
  if (lobby && b.is_player) {
    show('fiStart'); show('fiOptAction'); show('fiOptBonus');
    const oa = document.getElementById('fiOptAction');
    if (oa) oa.textContent = '🎴 Action tiles mini-expansion: ' +
      (b.action_tiles ? '✅ on' : '⬜ off');
    const ob = document.getElementById('fiOptBonus');
    if (ob) ob.textContent = '🎁 Bonus tiles mini-expansion: ' +
      (b.bonus_tiles ? '✅ on' : '⬜ off');
  } else { hide('fiStart'); hide('fiOptAction'); hide('fiOptBonus'); }
  if (b.phase === 'game_end' && !FI_.replaying) show('fiRematch');
  else hide('fiRematch');
  show('fiHowTo');
  show('fiRulebook');
}

async function fiMove(action, extra) {
  if (FI_.pending || FI_.replaying) return;
  FI_.pending = true;
  const body = Object.assign({chat_id: FI_.chat_id, action: action,
    init_data: FI_.init}, extra || {});
  let r;
  try {
    r = await fiApi('/api/finca/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { FI_.pending = false; fiLog('⛔ move failed'); return; }
  FI_.pending = false;
  FI_.regionSel = null;
  if (r.error) fiLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    fiReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { FI_.board = r.game || r.board; fiRender(); }
  else fiRefresh();
}
function fiReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { FI_.board = b; },
    render: fiRender,
    maxTotalMs: FI_REPLAY_MAX_MS,
    onStart: () => { FI_.replaying = true; },
    onDone: () => { FI_.replaying = false; }});
}
async function fiRefresh() {
  if (!FI_.chat_id || FI_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(FI_.chat_id) +
    '&init_data=' + encodeURIComponent(FI_.init);
  let r;
  try { r = await fiApi('/api/finca/game' + q); }
  catch (e) { fiSchedule(); return; }
  if (r.game) { FI_.board = r.game; fiRender(); }
  else fiSchedule();
}
function fiSchedule() {
  if (FI_.retry) clearTimeout(FI_.retry);
  FI_.retry = setTimeout(fiLoad, 5000);
}
async function fiSelect(chat_id) {
  if (!chat_id) return;
  FI_.chat_id = chat_id;
  if (FI_.timer) clearInterval(FI_.timer);
  FI_.timer = setInterval(fiRefresh, 3000);
  await fiRefresh();
}
async function fiLoad() {
  const tg = tgInit();
  if (!tg.id) {
    document.getElementById('fiTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('finca') &&
      document.getElementById('finca').classList.contains('hidden'))
    return;
  FI_.init = tg.init;
  const qp = new URLSearchParams(location.search);
  const pref = fiChatId(tg.start) || fiChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || fiChatId(tg.chat_instance);
  let r;
  try {
    r = await fiApi('/api/finca/mygames?init_data=' +
      encodeURIComponent(tg.init));
  } catch (e) { fiSchedule(); return; }
  const mine = r.games || [];
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  if (pick) await fiSelect(pick.chat_id || pref);
  else if (pref) {
    const spec = await fiApi('/api/finca/game?chat_id=' +
      encodeURIComponent(pref) + '&init_data=' +
      encodeURIComponent(tg.init));
    if (spec.ok) await fiSelect(pref);
    else {
      const cr = await fiApi('/api/finca/create', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await fiSelect(cr.game.chat_id || pref);
      else fiLog('⛔ ' + (cr.error || 'create failed'));
    }
  } else document.getElementById('fiTurn').textContent =
    'Send /finca in a chat to start.';
}
function fiOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function fiWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('fiJoin', () => fiMove('join'));
  on('fiNpc', () => fiMove('join_npc'));
  on('fiStart', () => fiMove('start'));
  on('fiRematch', () => fiMove('rematch'));
  on('fiOptAction', () => fiMove('option',
    {option: 'action_tiles',
     value: !(FI_.board && FI_.board.action_tiles)}));
  on('fiOptBonus', () => fiMove('option',
    {option: 'bonus_tiles',
     value: !(FI_.board && FI_.board.bonus_tiles)}));
  on('fiHowTo', () => fiOpen(FI_HOW_TO_PLAY_URL));
  on('fiRulebook', () => fiOpen(FI_RULEBOOK_URL));
  ['fiMain', 'fiPlayers', 'fiActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-fi-act]');
      if (!target || target.disabled) return;
      const act = target.dataset.fiAct;
      if (act.startsWith('sel:')) {
        const r = parseInt(act.slice(4), 10);
        FI_.regionSel = FI_.regionSel === r ? null : r;
        FI_.sig = '';
        fiRender();
        return;
      }
      fiMove('act', {choice: act});
    });
  });
}
fiWire();
fiLoad();
