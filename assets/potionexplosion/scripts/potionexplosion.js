const PE_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false};
// FB-0318: tutorial Annalisa linked for the 🎥 How to play button.
const PE_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=3jDdSsfCTRQ';
// NPC replay ticks: one NPC turn is many frames (drink, pick, each
// allocation); cap the whole replay, the shared stepper shrinks
// the per-frame tick to fit (floor 300ms).
const PE_REPLAY_MAX_MS = 9000;
// BGA marbles.webp is 6 cells: red, black, blue, yellow, then the
// expansion green/white (unused). Potions sheet is 16x8 cells;
// recipe side row = tile/16, completed side row + 4.
const PE_MARBLE_COL = {red: 0, black: 1, blue: 2, yellow: 3};
const PE_COLOUR_LABEL = {red: 'Dragon Smoke (red)',
  blue: 'Unicorn Tears (blue)', black: 'Ogre Mucus (black)',
  yellow: 'Fairy Dandruff (yellow)'};

function peLog(s) {
  const e = document.getElementById('peLog');
  if (e) e.textContent += s + '\n';
}
function peApi(path, opts) { return fetch(path, opts).then(r => r.json()); }
function peChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('potionexplosion'))
    s = s.slice('potionexplosion'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function peOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function peCanAct(b) { return !!(b.can_act && !PE_.replaying); }
function peCan(b, id) { return !!(peCanAct(b) && peOption(b, id)); }
function peMarble(colour, cls, act) {
  const col = PE_MARBLE_COL[colour] || 0;
  const click = act ? ` pe-clickable" data-pe-act="${escapeHtml(act)}` : '';
  return `<span class="pe-marble ${cls || ''}${click}" ` +
    `style="background-position:${(col / 5 * 100).toFixed(2)}% 0" ` +
    `title="${escapeHtml(PE_COLOUR_LABEL[colour] || colour)}"></span>`;
}
function peRecipeText(tile) {
  return Object.entries(tile.recipe || {})
    .map(([c, n]) => `${n}× ${c}`).join(', ');
}
// One potion tile from the sprite sheet. filled = colours placed
// on its holes (brewing); completed uses the flipped cell.
function pePotion(b, uid, opts) {
  opts = opts || {};
  const tile = (b.potions || {})[String(uid)] || {};
  const cell = opts.completed ? (tile.completed_cell || [0, 4])
    : (tile.cell || [0, 0]);
  const click = opts.act
    ? ` pe-clickable" data-pe-act="${escapeHtml(opts.act)}` : '';
  let holes = '';
  if (!opts.completed && tile.hole_pos) {
    const filledByColour = {};
    (opts.filled || []).forEach(c => {
      filledByColour[c] = (filledByColour[c] || 0) + 1;
    });
    // Prismatic Joy can fill a hole with the wrong colour; show
    // spares on the first still-empty holes.
    const shown = tile.hole_pos.map(h => {
      if (filledByColour[h[0]] > 0) {
        filledByColour[h[0]]--;
        return h[0];
      }
      return null;
    });
    const spares = [];
    Object.entries(filledByColour).forEach(([c, n]) => {
      for (let i = 0; i < n; i++) spares.push(c);
    });
    shown.forEach((c, i) => { if (!c && spares.length) shown[i] = spares.shift(); });
    holes = tile.hole_pos.map((h, i) => shown[i]
      ? `<span class="pe-hole-marble" style="left:${(h[1] * 100).toFixed(1)}%;` +
        `top:${(h[2] * 100).toFixed(1)}%;` +
        `background-position:${((PE_MARBLE_COL[shown[i]] || 0) / 5 * 100).toFixed(2)}% 0"></span>`
      : '').join('');
  }
  const title = `${tile.name || 'Potion'} — ${tile.vp || '?'} VP, ` +
    `needs ${peRecipeText(tile)}. ${tile.power || ''}` +
    (opts.used ? ' (used)' : '');
  return `<div class="pe-potion ${opts.cls || ''}` +
    `${opts.used ? ' pe-used' : ''}${click}" ` +
    `style="background-position:${(cell[0] / 15 * 100).toFixed(3)}% ` +
    `${(cell[1] / 7 * 100).toFixed(3)}%" ` +
    `title="${escapeHtml(title)}">${holes}` +
    (opts.badge ? `<span class="pe-badge">${escapeHtml(opts.badge)}</span>` : '') +
    '</div>';
}

function peDispenser(b) {
  let html = '<div class="pe-dispenser">';
  (b.tracks || []).forEach((track, t) => {
    html += '<div class="pe-track">';
    // Render top first; index 0 is the bottom. The topmost (9th)
    // marble is the reserve and cannot be taken.
    for (let pos = track.length - 1; pos >= 0; pos--) {
      const id = `marble_${t}_${pos}`;
      const act = peCan(b, id) ? id : '';
      const reserve = pos >= 8;
      html += peMarble(track[pos],
        (act ? 'pe-target' : '') + (reserve ? ' pe-reserve' : ''), act);
    }
    html += `<div class="pe-track-label">${t + 1}</div></div>`;
  });
  html += '</div>';
  const tank = b.tank_counts || {};
  html += '<div class="pe-tank">Tank: ' +
    ['red', 'blue', 'black', 'yellow']
      .map(c => peMarble(c, 'pe-marble-sm') + '×' + (tank[c] || 0))
      .join(' ') +
    ` · 🧪 deck ${b.deck_count} · 🎖️ ${b.skill_supply} skill tokens` +
    (b.final_round ? ' · 🔔 final round!' : '') + '</div>';
  return html;
}

function peBoard(b) {
  if (b.phase === 'lobby' || b.phase === 'game_end') return '';
  if (b.phase === 'draft') {
    return '<div class="pe-draft">' + (b.draft_row || []).map(uid => {
      const id = 'draft_' + uid;
      const act = peCan(b, id) ? id : '';
      return pePotion(b, uid, {act, cls: act ? 'pe-target' : ''});
    }).join('') + '</div>';
  }
  let html = peDispenser(b);
  if ((b.hand || []).length) {
    html += '<div class="pe-hand">In hand: ' +
      b.hand.map(c => peMarble(c, 'pe-marble-sm')).join('') + '</div>';
  }
  return html;
}

function pePlayer(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const actor = b.phase !== 'lobby' && b.phase !== 'game_end' &&
    i === b.actor;
  let html = `<div class="pe-player${actor ? ' pe-current' : ''}">`;
  html += `<div class="pe-phead"><b>${actor ? '▶️ ' : ''}` +
    `${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="pe-pill">⭐ ${p.score}</span>` +
    (p.skills ? `<span class="pe-pill">🎖️×${p.skills}</span>` : '') +
    (p.helps ? `<span class="pe-pill">🆘×${p.helps}</span>` : '') +
    (b.starter === i ? '<span class="pe-pill">🏁 starter</span>' : '') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  // Burners: tap a brewing potion to allocate a hand marble onto
  // it (first matching alloc option), or a pool marble onto it
  // during Prismatic Joy.
  html += '<div class="pe-burners">' + (p.brewing || []).map((brew, burner) => {
    if (!brew) return '<div class="pe-potion pe-empty"></div>';
    let act = '';
    if (actor && peCanAct(b)) {
      const opt = (b.pending_options || []).find(o =>
        o.enabled !== false &&
        (o.id.endsWith('_' + burner) &&
         (o.id.startsWith('alloc_') || o.id.startsWith('prism_'))));
      if (opt) act = opt.id;
    }
    return pePotion(b, brew.uid,
      {filled: brew.filled, act, cls: act ? 'pe-target' : ''});
  }).join('') +
    '<div class="pe-pool"><div class="pe-pool-label">pool</div>' +
    ((p.pool || []).length
      ? p.pool.map(c => peMarble(c, 'pe-marble-sm')).join('')
      : '<span class="pe-none">—</span>') +
    '</div></div>';
  if ((p.completed || []).length) {
    html += '<div class="pe-completed">' + p.completed.map(c => {
      const id = 'drink_' + c.uid;
      const act = actor && peCan(b, id) ? id : '';
      return pePotion(b, c.uid, {completed: true, used: c.used, act,
        cls: 'pe-potion-sm' + (act ? ' pe-target' : '')});
    }).join('') + '</div>';
  }
  html += '</div>';
  return html;
}

function peHint(b) {
  if (b.phase === 'draft')
    return 'Tap a potion to draft it as a starting potion.';
  switch (b.step) {
    case 'pick':
      return 'Tap a marble to pick it — matching neighbours ' +
        'explode! You may drink a completed potion first.';
    case 'help':
      return 'Little Help (-2 VP): tap one marble to take it ' +
        '(no explosion), then you still pick as normal.';
    case 'allocate':
      return 'Tap a brewing potion to place a marble on it, ' +
        'or use the buttons for pool / tank.';
    case 'power': {
      const tile = b.power
        ? (b.potions || {})[String(b.power.uid)] : null;
      return tile ? `${tile.name}: ${tile.power}` : 'Use the potion.';
    }
    case 'finish':
      return 'You may drink a completed potion, or end your turn.';
    default:
      return '';
  }
}

function peRender() {
  const b = PE_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + PE_.replaying;
  if (sig === PE_.sig) return;
  PE_.sig = sig;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🧪 Potion Explosion' +
    (PE_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : (b.phase === 'play' || b.phase === 'draft') && cur
      ? (peCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('peTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="pe-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="pe-end-line">${escapeHtml(pl.name)}: ` +
          `⭐ ${pl.score}</div>`).join('') + '</div>'
      : '';
  document.getElementById('peMain').innerHTML = peBoard(b);
  document.getElementById('pePlayers').innerHTML =
    (b.players || []).map((p, i) => pePlayer(b, p, i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 4) + ' players, 2-4).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (PE_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!peCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = `<p class="pe-hint">${escapeHtml(peHint(b))}</p>`;
    // Board taps cover marbles/potions; the rest (help, pool/tank
    // allocation, power choices, confirm, end turn) are buttons.
    const boardIds = new Set();
    document.querySelectorAll(
      '#peMain [data-pe-act], #pePlayers [data-pe-act]')
      .forEach(el => boardIds.add(el.dataset.peAct));
    const buttons = (b.pending_options || []).filter(o =>
      o.enabled !== false && !boardIds.has(o.id) &&
      !o.id.startsWith('marble_') && !o.id.startsWith('draft_') &&
      !o.id.startsWith('drink_'));
    html += buttons.map(o =>
      `<button class="pe-actbtn" data-pe-act="${escapeHtml(o.id)}">` +
      `${escapeHtml(o.label)}</button>`).join('');
  }
  document.getElementById('peActions').innerHTML = html;
  const log = document.getElementById('peLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('peJoin'); else hide('peJoin');
  if (lobby && b.is_player) show('peNpc'); else hide('peNpc');
  if (lobby && b.is_player) show('peStart'); else hide('peStart');
  if (b.phase === 'game_end' && !PE_.replaying)
    show('peRematch');
  else hide('peRematch');
  show('peHowTo');
  show('peRulebook');
}

async function peMove(action, extra) {
  if (PE_.pending || PE_.replaying) return;
  PE_.pending = true;
  const body = Object.assign({chat_id: PE_.chat_id, action: action,
    init_data: PE_.init}, extra || {});
  let r;
  try {
    r = await peApi('/api/potionexplosion/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { PE_.pending = false; peLog('⛔ move failed'); return; }
  PE_.pending = false;
  if (r.error) peLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    peReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { PE_.board = r.game || r.board; peRender(); }
  else peRefresh();
}
function peReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { PE_.board = b; },
    render: peRender,
    maxTotalMs: PE_REPLAY_MAX_MS,
    onStart: () => { PE_.replaying = true; },
    onDone: () => { PE_.replaying = false; }});
}
async function peRefresh() {
  if (!PE_.chat_id || PE_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(PE_.chat_id) +
    '&init_data=' + encodeURIComponent(PE_.init);
  let r;
  try { r = await peApi('/api/potionexplosion/game' + q); }
  catch (e) { peSchedule(); return; }
  if (r.game) { PE_.board = r.game; peRender(); }
  else peSchedule();
}
function peSchedule() {
  if (PE_.retry) clearTimeout(PE_.retry);
  PE_.retry = setTimeout(peLoad, 5000);
}
async function peSelect(chat_id) {
  if (!chat_id) return;
  PE_.chat_id = chat_id;
  if (PE_.timer) clearInterval(PE_.timer);
  PE_.timer = setInterval(peRefresh, 3000);
  await peRefresh();
}
async function peLoad() {
  const tg = tgInit();
  if (!tg.id) {
    document.getElementById('peTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('potionexplosion') &&
      document.getElementById('potionexplosion').classList.contains('hidden'))
    return;
  PE_.init = tg.init;
  const qp = new URLSearchParams(location.search);
  const pref = peChatId(tg.start) || peChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || peChatId(tg.chat_instance);
  let r;
  try {
    r = await peApi('/api/potionexplosion/mygames?init_data=' +
      encodeURIComponent(tg.init));
  } catch (e) { peSchedule(); return; }
  const mine = r.games || [];
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  if (pick) await peSelect(pick.chat_id || pref);
  else if (pref) {
    const spec = await peApi('/api/potionexplosion/game?chat_id=' +
      encodeURIComponent(pref) + '&init_data=' +
      encodeURIComponent(tg.init));
    if (spec.ok) await peSelect(pref);
    else {
      const cr = await peApi('/api/potionexplosion/create',
        {method: 'POST',
         headers: {'Content-Type': 'application/json'},
         body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await peSelect(cr.game.chat_id || pref);
      else peLog('⛔ ' + (cr.error || 'create failed'));
    }
  } else document.getElementById('peTurn').textContent =
    'Send /potionexplosion in a chat to start.';
}
function peOpen(url) {
  if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
    Telegram.WebApp.openLink(url);
  else window.open(url, '_blank');
}
function peWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('peJoin', () => peMove('join'));
  on('peNpc', () => peMove('join_npc'));
  on('peStart', () => peMove('start'));
  on('peRematch', () => peMove('rematch'));
  on('peHowTo', () => peOpen(PE_HOW_TO_PLAY_URL));
  on('peRulebook', () => {
    const url = 'https://github.com/albertoxamin/boardgamebot/' +
      'blob/main/assets/potionexplosion/rulebook.pdf';
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  });
  ['peMain', 'pePlayers', 'peActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-pe-act]');
      if (target) peMove('act', {choice: target.dataset.peAct});
    });
  });
}
peWire();
peLoad();
