// Pixies Mini App (FB-0338).  Prefix px (checked against every
// other game script / callback prefix -- px was free).
// Board is the UI: tap a revealed card to take it; when where it
// lands is a choice, tap the ghost slot / Giant space on your
// own grid (or tap the card face you want to keep face up).
// No action buttons in play; lobby/guide controls only.
const PX_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  sel: null, prevBoard: null, snapMem: {}};
const PX_REPLAY_MAX_MS = 9000;
// FB-0338: tutorial linked for the 🎥 How to play button.
const PX_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=Md3J335rZWM';
const PX_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/pixies/rulebook.pdf';
// Sprite sheets (BGA 261007-0758, verified visually, one row
// each, card 298x416): cards0 = 6 multicolour, cards1..4 = 16
// per colour (blue/green/yellow/red), flower = 14 Flower Power,
// giants = 14 Little Giants (7 column ⬇️ then 7 row ➡️).
const PX_SHEETS = {
  cards0: '/assets/pixies/images/pixies-cards0.webp',
  cards1: '/assets/pixies/images/pixies-cards1.webp',
  cards2: '/assets/pixies/images/pixies-cards2.webp',
  cards3: '/assets/pixies/images/pixies-cards3.webp',
  cards4: '/assets/pixies/images/pixies-cards4.webp',
  flower: '/assets/pixies/images/pixies-flower.webp',
  giants: '/assets/pixies/images/pixies-giants.webp',
  back: '/assets/pixies/images/pixies-back.webp',
};

function pxLog(s) {
  const e = document.getElementById('pxLog');
  if (e) e.textContent += s + '\n';
}
function pxApi(path, opts) { return window.apiJson(path, opts); }
function pxChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('pixies')) s = s.slice('pixies'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function pxOptionsFor(b, cid) {
  return (b.pending_options || []).filter(o =>
    o.enabled !== false && o.id.split('_')[1] === String(cid));
}
function pxCanAct(b) {
  if (PX_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function pxMeta(b, cid) { return (b.cards || {})[String(cid)] || {}; }
function pxFace(b, cid, cls, act) {
  const m = pxMeta(b, cid);
  const size = m.sheet_size || 1;
  const x = size > 1 ? (m.pos / (size - 1) * 100).toFixed(2) : 0;
  const giantCls = m.giant
    ? (m.giant.direction === 'col' ? ' px-giant-col' : ' px-giant-row')
    : '';
  const tag = act ? 'button' : 'div';
  return `<${tag} class="px-card ${cls || ''}${giantCls}` +
    (act ? ' px-clickable" data-px-act="' + escapeHtml(act) : '') +
    `" data-px-cid="${cid}" ` +
    `style="background-image:url(${PX_SHEETS[m.sheet] || PX_SHEETS.back});` +
    `background-size:${size * 100}% 100%;background-position:${x}% 0"` +
    ` title="${escapeHtml(m.label || 'Pixie')}"></${tag}>`;
}
function pxBack(cls, act, badge, cid) {
  return `<div class="px-card px-back ${cls || ''}` +
    (act ? ' px-clickable" data-px-act="' + escapeHtml(act) : '') +
    '"' + (cid !== undefined && cid !== null
      ? ` data-px-cid="${cid}"` : '') +
    ` style="background-image:url(${PX_SHEETS.back});` +
    `background-size:100% 100%" title="Facedown">` +
    (badge !== undefined && badge !== null
      ? `<span class="px-badge">${badge}</span>` : '') + '</div>';
}

// Option id -> where it lands on my grid, for ghost targets:
// {kind:'slot'|'col'|'row'|'keep', index, id}
function pxTargets(b) {
  if (PX_.sel === null || !pxCanAct(b)) return [];
  return pxOptionsFor(b, PX_.sel).map(o => {
    const variant = o.id.split('_')[2] || '';
    if (variant.startsWith('down'))
      return {kind: 'slot', index: parseInt(variant.slice(4), 10),
              id: o.id, ghost: 'back'};
    if (variant.startsWith('col') || variant.startsWith('row'))
      return {kind: variant.slice(0, 3),
              index: parseInt(variant.slice(3), 10), id: o.id,
              ghost: 'card'};
    if (variant === 'new' || variant === 'old')
      return {kind: 'keep', index: variant, id: o.id};
    return {kind: 'slot', index: (pxMeta(b, PX_.sel).number || 1) - 1,
            id: o.id, ghost: 'card'};
  });
}

function pxDisplay(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="px-display">' +
    pxBack('px-sz-display px-deck', '', b.deck_count);
  (b.display || []).forEach(cid => {
    const opts = pxCanAct(b) ? pxOptionsFor(b, cid) : [];
    const act = opts.length ? 'sel_' + cid : '';
    html += pxFace(b, cid, 'px-sz-display' +
      (PX_.sel === cid ? ' px-selected' : '') +
      (opts.length ? ' px-target' : ''), act);
  });
  html += '</div>';
  // Keep-face-up choice: tap the face you want on top.
  const keeps = pxTargets(b).filter(t => t.kind === 'keep');
  if (keeps.length) {
    const me = b.players[b.me] || {};
    const num = pxMeta(b, PX_.sel).number;
    const old = ((me.grid || [])[num - 1] || {}).up;
    html += '<div class="px-keep"><span>Keep face up:</span>' +
      '<span>New' + pxFace(b, PX_.sel, 'px-sz-display px-target',
             keeps.find(t => t.index === 'new').id) + '</span>' +
      (old !== null && old !== undefined
        ? '<span>Yours' + pxFace(b, old, 'px-sz-display px-target',
                 keeps.find(t => t.index === 'old').id) + '</span>' : '') +
      '</div>';
  }
  return html;
}

function pxSlot(b, p, i, targets, mine) {
  const s = (p.grid || [])[i] || {};
  const t = mine ? targets.find(x => x.kind === 'slot' &&
                                 x.index === i) : null;
  let inner = '';
  if (s.up !== null && s.up !== undefined) {
    inner = (s.under !== null && s.under !== undefined
      ? pxBack('px-sz-grid px-under', '', null, s.under) : '') +
      pxFace(b, s.up, 'px-sz-grid');
    if (s.under !== null && s.under !== undefined)
      inner += '<span class="px-validated" title="Validated">✓</span>';
  } else if (s.under !== null && s.under !== undefined) {
    inner = pxBack('px-sz-grid', '', null, s.under);
  } else if (t && t.ghost === 'back') {
    inner = pxBack('px-sz-grid px-ghost');
  } else if (t) {
    inner = pxFace(b, PX_.sel, 'px-sz-grid px-ghost');
  } else {
    inner = `<div class="px-card px-sz-grid px-empty">${i + 1}</div>`;
  }
  const tag = t ? 'button' : 'div';
  return `<${tag} class="px-slot${t ? ' px-clickable px-target' : ''}"` +
    (t ? ` data-px-act="${escapeHtml(t.id)}"` : '') +
    ` title="Space ${i + 1}">${inner}</${tag}>`;
}

function pxGiantSpace(b, p, direction, i, targets, mine) {
  const cid = ((p.giants || {})[direction] || [])[i];
  const t = mine ? targets.find(x => x.kind === direction &&
                                 x.index === i) : null;
  let inner;
  if (cid !== null && cid !== undefined)
    inner = pxFace(b, cid, 'px-sz-grid');
  else if (t)
    inner = pxFace(b, PX_.sel, 'px-sz-grid px-ghost');
  else
    inner = `<div class="px-card px-sz-grid px-empty px-giant-empty">` +
      (direction === 'col' ? '⬇️' : '➡️') + '</div>';
  const tag = t ? 'button' : 'div';
  return `<${tag} class="px-slot${t ? ' px-clickable px-target' : ''}"` +
    (t ? ` data-px-act="${escapeHtml(t.id)}"` : '') +
    ` title="Giant ${direction === 'col' ? 'column' : 'row'} ${i + 1}">` +
    inner + `</${tag}>`;
}

function pxPlayer(b, p, i) {
  const mine = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  const targets = mine ? pxTargets(b) : [];
  const bd = p.breakdown || {};
  let html = `<div class="px-player${actor ? ' px-current' : ''}"` +
    ` data-px-player="${i}">`;
  html += '<div class="px-phead">' +
    `<b>${actor ? '▶️ ' : ''}${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${mine ? ' (you)' : ''}</b>` +
    `<span class="px-pill">⭐ ${p.total}` +
    ((p.round_scores || []).length
      ? ` (${p.round_scores.join('+')})` : '') + '</span>' +
    (b.phase === 'play'
      ? `<span class="px-pill" title="This round so far">🧚 ` +
        `${bd.total ?? 0} · ✓${bd.validated ?? 0} 🌀${bd.spirals ?? 0}` +
        ` ✕${bd.crosses ?? 0} zone ${bd.zone ?? 0}` +
        (bd.facedown ? ` 🂠${bd.facedown}` : '') +
        (bd.giants ? ` 🧌${bd.giants}` : '') + '</span>' : '') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  const giants = !!b.little_giants;
  html += `<div class="px-grid${giants ? ' px-grid-giants' : ''}">`;
  if (giants) {
    html += '<div class="px-slot px-corner"></div>' +
      [0, 1, 2].map(c => pxGiantSpace(b, p, 'col', c, targets, mine))
        .join('');
  }
  for (let r = 0; r < 3; r++) {
    if (giants) html += pxGiantSpace(b, p, 'row', r, targets, mine);
    for (let c = 0; c < 3; c++)
      html += pxSlot(b, p, r * 3 + c, targets, mine);
  }
  return html + '</div></div>';
}

function pxHint(b) {
  if (!pxCanAct(b)) return '';
  if (PX_.sel === null)
    return '🧚 Tap a revealed card to take it.';
  const targets = pxTargets(b);
  if (targets.some(t => t.kind === 'keep'))
    return '🧚 Tap the card you want to keep face up — ' +
      'the other goes underneath (validated!).';
  if (targets.some(t => t.kind === 'col' || t.kind === 'row'))
    return '🧌 Tap the Giant space it guards.';
  return '🂠 Tap the empty space it lands on, facedown.';
}

// Draft->grid flights: display card flies to the grid/Giant
// space it lands on; refills/deals fly in from the deck back.
// Diff prev vs new board, never load/lobby/poll.
function pxZones(b) {
  const z = {};
  (b.display || []).forEach(cid => { z[cid] = 'display'; });
  (b.players || []).forEach((p, i) => {
    (p.grid || []).forEach(s => {
      if (s.up !== null && s.up !== undefined) z[s.up] = 'grid:' + i;
      if (s.under !== null && s.under !== undefined)
        z[s.under] = 'grid:' + i;
    });
    ['col', 'row'].forEach(d =>
      ((p.giants || {})[d] || []).forEach(cid => {
        if (cid !== null && cid !== undefined) z[cid] = 'grid:' + i;
      }));
  });
  return z;
}
function pxFlights(b, snaps, deckSnap) {
  const prev = PX_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const before = pxZones(prev), after = pxZones(b);
  Object.entries(after).forEach(([cid, zone]) => {
    const was = before[cid];
    if (was === zone) return;
    if (zone.startsWith('grid:') && was === 'display') {
      const dest = document.querySelector(
        `[data-px-player="${zone.split(':')[1]}"] ` +
        `[data-px-cid="${cid}"]`);
      FX.flyTo(dest, snaps[cid]);
    } else if (zone === 'display' && was !== 'display') {
      const dest = document.querySelector(
        `#pxMain .px-display [data-px-cid="${cid}"]`);
      if (!FX.flyTo(dest, deckSnap) && dest)
        dest.classList.add('px-pop');
    }
  });
}

function pxRender() {
  const b = PX_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + PX_.replaying +
    '|' + PX_.sel;
  if (sig === PX_.sig) return;
  PX_.sig = sig;
  Object.assign(PX_.snapMem,
    FX.snap('#pxMain .px-display [data-px-cid]', 'data-px-cid'));
  const flightSnaps = PX_.snapMem;
  const deckEl = document.querySelector('.px-deck');
  const deckSnap = deckEl ? FX.snapEl(deckEl) : null;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🧚 Pixies' +
    (b.phase === 'play' ? ` · round ${b.round}/${b.rounds}` : '') +
    (PX_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (pxCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('pxTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="px-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="px-end-line">${escapeHtml(pl.name)}: ` +
          `⭐ ${pl.total} (${(pl.round_scores || []).join(' + ')})</div>`
        ).join('') + '</div>'
      : (b.last_round && b.phase === 'play'
         ? '<div class="px-final">🧚 Round ' + b.last_round.round +
           ' scored: ' + (b.players || []).map((pl, i) =>
             escapeHtml(pl.name) + ' ' +
             ((b.last_round.breakdowns || [])[i] || {}).total + '⭐')
             .join(' · ') + '</div>'
         : '');
  document.getElementById('pxMain').innerHTML = pxDisplay(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('pxPlayers').innerHTML =
    b.phase === 'lobby' ? '' : order.map(i => pxPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    document.getElementById('pxTurn').innerHTML = seatLobby('px', b, 2);
    html = '<p>Each expansion allows a sixth player.</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (PX_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!pxCanAct(b)) {
    html = '<p>Waiting for ' + escapeHtml(cur) + '.</p>';
  } else {
    html = '<p class="px-hint">' + escapeHtml(pxHint(b)) + '</p>';
  }
  document.getElementById('pxActions').innerHTML = html;
  const log = document.getElementById('pxLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('pxJoin'); else hide('pxJoin');
  if (lobby && b.is_player) show('pxNpc'); else hide('pxNpc');
  if (lobby && b.is_player) show('pxStart'); else hide('pxStart');
  if (lobby && b.is_player) {
    show('pxFlower'); show('pxGiants');
    const f = document.getElementById('pxFlower');
    f.setAttribute('aria-pressed', String(!!b.flower_power));
    f.textContent = '🌸 Flower Power: ' + (b.flower_power ? 'On' : 'Off');
    const gg = document.getElementById('pxGiants');
    gg.setAttribute('aria-pressed', String(!!b.little_giants));
    gg.textContent = '🧌 Little Giants: ' + (b.little_giants ? 'On' : 'Off');
  } else { hide('pxFlower'); hide('pxGiants'); }
  if (b.phase === 'game_end' && !PX_.replaying) show('pxRematch');
  else hide('pxRematch');
  show('pxHowTo');
  show('pxRulebook');
  pxFlights(b, flightSnaps, deckSnap);
  PX_.prevBoard = b;
}

async function pxMove(action, extra) {
  if (PX_.pending || PX_.replaying) return;
  PX_.pending = true;
  const body = Object.assign({chat_id: PX_.chat_id, action: action,
    init_data: PX_.init}, extra || {});
  let r;
  try {
    r = await pxApi('/api/pixies/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { PX_.pending = false; pxLog('⛔ move failed'); return; }
  PX_.pending = false;
  PX_.sel = null;
  if (r.error) pxLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    pxReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { PX_.board = r.game || r.board; pxRender(); }
  else pxRefresh();
}
function pxReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { PX_.board = b; },
    render: pxRender,
    maxTotalMs: PX_REPLAY_MAX_MS,
    onStart: () => { PX_.replaying = true; },
    onDone: () => { PX_.replaying = false; }});
}
async function pxRefresh() {
  if (!PX_.chat_id || PX_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(PX_.chat_id) +
    '&init_data=' + encodeURIComponent(PX_.init);
  let r;
  try { r = await pxApi('/api/pixies/game' + q); }
  catch (e) { pxLoadError(); return; }
  if (r.game) {
    PX_.board = r.game;
    try { pxRender(); } catch (e) { pxLoadError(); }
  } else pxLoadError();
}
function pxSchedule() {
  if (PX_.retry) clearTimeout(PX_.retry);
  PX_.retry = setTimeout(pxLoad, window.retryMs(PX_));
}
// Never-blank loader (Solstis FB-0355 pattern): any load failure
// shows a message and retries, instead of an empty Mini App.
function pxLoadError() {
  if (!PX_.board) {
    document.getElementById('pxTurn').textContent =
      '🧚 Pixies — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  pxSchedule();
}
async function pxSelect(chat_id) {
  if (!chat_id) return;
  PX_.chat_id = chat_id;
  if (PX_.timer) clearInterval(PX_.timer);
  PX_.timer = setInterval(pxRefresh, 3000);
  await pxRefresh();
}
async function pxLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('pixies') &&
      document.getElementById('pixies').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away -- a slow or
  // hanging first request must not leave a blank panel.
  document.getElementById('pixies').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'pixies'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('pxTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  PX_.init = tg.init;
  if (!PX_.board) {
    document.getElementById('pxTurn').textContent =
      '🧚 Pixies — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = pxChatId(tg.start) || pxChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || pxChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await pxApi('/api/pixies/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await pxSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await pxApi('/api/pixies/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await pxSelect(pref);
      else {
        const cr = await pxApi('/api/pixies/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await pxSelect(cr.game.chat_id || pref);
        else pxLoadError();
      }
    } else document.getElementById('pxTurn').textContent =
      'Send /pixies in a chat to start.';
  } catch (e) { pxLoadError(); }
}
function pxOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function pxWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('pxJoin', () => pxMove('join'));
  on('pxNpc', () => pxMove('join_npc'));
  on('pxStart', () => pxMove('start'));
  on('pxRematch', () => pxMove('rematch'));
  on('pxFlower', () => pxMove('toggle_flower'));
  on('pxGiants', () => pxMove('toggle_giants'));
  on('pxHowTo', () => pxOpen(PX_HOW_TO_PLAY_URL));
  on('pxRulebook', () => pxOpen(PX_RULEBOOK_URL));
  ['pxMain', 'pxPlayers', 'pxActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-px-act]');
      if (!target || target.disabled) return;
      const act = target.dataset.pxAct;
      if (act.startsWith('sel_')) {
        const cid = parseInt(act.slice('sel_'.length), 10);
        const opts = pxOptionsFor(PX_.board, cid);
        // One way to place it: tap takes it straight away.
        if (opts.length === 1) { pxMove('act', {choice: opts[0].id}); return; }
        PX_.sel = PX_.sel === cid ? null : cid;
        PX_.sig = '';
        pxRender();
        return;
      }
      pxMove('act', {choice: act});
    });
  });
}
pxWire();
pxLoad();
