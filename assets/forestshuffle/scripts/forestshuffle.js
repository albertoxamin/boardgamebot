const FO_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null, snapMem: {}};
// NPC replay ticks: a Forest Shuffle NPC turn is several frames
// (payment toggles, placement, effects); cap the whole replay.
const FO_REPLAY_MAX_MS = 9000;
// FB-0317: tutorial Annalisa linked for the 🎥 How to play button.
const FO_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=JYMnMZNg7mw';
const FO_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/forestshuffle/rulebook.pdf';
// Sprite sheets (BGA 261030-1057, verified visually):
// trees 5x5 - Linden Oak SilverFir Birch Beech / Sycamore
// DouglasFir HorseChestnut Winter reference...; vCards 7x7 cell
// i (row-major) = card id 161-i, cell 48 = card back; hCards 7x7
// cell i = card id 70+i.  Dweller halves: species[0] is the
// top (vCard) / left (hCard) half, species[1] bottom / right.
const FO_TREE_CELL = {Linden: 0, Oak: 1, 'Silver Fir': 2, Birch: 3,
  Beech: 4, Sycamore: 5, 'Douglas Fir': 6, 'Horse Chestnut': 7};
const FO_SHEETS = {
  trees: '/assets/forestshuffle/images/forestshuffle-trees.webp',
  vcards: '/assets/forestshuffle/images/forestshuffle-vcards.webp',
  hcards: '/assets/forestshuffle/images/forestshuffle-hcards.webp',
  cave: '/assets/forestshuffle/images/forestshuffle-cave.webp',
};

function foLog(s) {
  const e = document.getElementById('foLog');
  if (e) e.textContent += s + '\n';
}
function foApi(path, opts) { return window.apiJson(path, opts); }
function foStatus(msg) {
  const e = document.getElementById('foTurn');
  if (e && !FO_.board) e.textContent = msg;
}
function foChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('forestshuffle')) s = s.slice('forestshuffle'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function foOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function foCanAct(b) {
  if (FO_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function foCan(b, id) { return !!(foCanAct(b) && foOption(b, id)); }
function foSpecies(b, name) { return (b.species || {})[name] || {}; }
function foCardName(b, cid) {
  const card = (b.cards || {})[String(cid)] || {};
  return (card.species || []).filter(Boolean).join(' / ') || 'Card';
}
// Full-card sprite style for a card id.
function foCardStyle(b, cid) {
  const card = (b.cards || {})[String(cid)] || {};
  let sheet = 'vcards', cell = 48, cols = 7, rows = 7;
  if (card.type === 'Tree') {
    sheet = 'trees'; cols = 5; rows = 5;
    cell = FO_TREE_CELL[(card.species || [])[0]] || 0;
  } else if (card.type === 'wCard') {
    sheet = 'trees'; cols = 5; rows = 5; cell = 8;
  } else if (card.type === 'hCard') {
    sheet = 'hcards'; cell = cid - 70;
  } else if (card.type === 'vCard') {
    cell = 161 - cid;
  }
  const col = cell % cols, row = Math.floor(cell / cols);
  return `background-image:url(${FO_SHEETS[sheet]});` +
    `background-size:${cols * 100}% ${rows * 100}%;` +
    `background-position:${(col / (cols - 1) * 100).toFixed(2)}% ` +
    `${(row / (rows - 1) * 100).toFixed(2)}%`;
}
function foBackStyle() {
  // vCards cell 48 (col 6, row 6) is the card back.
  return `background-image:url(${FO_SHEETS.vcards});` +
    'background-size:700% 700%;background-position:100% 100%';
}
// One dweller half, cropped from its card cell: a vCard half is
// the top/bottom half of the cell, an hCard half left/right.
function foHalfStyle(b, cid, half) {
  const card = (b.cards || {})[String(cid)] || {};
  if (card.type === 'hCard') {
    const cell = cid - 70, col = cell % 7, row = Math.floor(cell / 7);
    return `background-image:url(${FO_SHEETS.hcards});` +
      'background-size:1400% 700%;' +
      `background-position:${((col * 2 + half) / 13 * 100).toFixed(2)}% ` +
      `${(row / 6 * 100).toFixed(2)}%`;
  }
  const cell = 161 - cid, col = cell % 7, row = Math.floor(cell / 7);
  return `background-image:url(${FO_SHEETS.vcards});` +
    'background-size:700% 1400%;' +
    `background-position:${(col / 6 * 100).toFixed(2)}% ` +
    `${((row * 2 + half) / 13 * 100).toFixed(2)}%`;
}
function foActAttr(act) {
  return act ? ` fo-clickable" data-fo-act="${escapeHtml(act)}` : '';
}
// A full card; act makes it tappable, zones (dweller halves in
// hand) are tap targets overlaid on the halves.
function foCard(b, cid, act, cls, badge, zones) {
  return `<div class="fo-card ${cls || ''}${foActAttr(act)}" data-fo-cid="${cid}" ` +
    `style="${foCardStyle(b, cid)}" ` +
    `title="${escapeHtml(foCardName(b, cid))}">` +
    (zones || '') +
    (badge ? `<span class="fo-badge">${escapeHtml(badge)}</span>` : '') +
    '</div>';
}
function foZones(b, cid, actForHalf) {
  const card = (b.cards || {})[String(cid)] || {};
  if (card.type !== 'vCard' && card.type !== 'hCard') return '';
  const kind = card.type === 'vCard' ? 'v' : 'h';
  return [0, 1].map(half => {
    const act = actForHalf(half);
    if (!act) return '';
    const name = (card.species || [])[half] || '';
    return `<div class="fo-zone fo-zone-${kind}${half} fo-clickable" ` +
      `data-fo-act="${escapeHtml(act)}" ` +
      `title="Play ${escapeHtml(name)}"></div>`;
  }).join('');
}

function foBoard(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="fo-clearing">';
  const deckAct = foCan(b, 'draw_deck') ? 'draw_deck' : '';
  html += `<div class="fo-card fo-sz-clear` +
    `${deckAct ? ' fo-target' : ''}${foActAttr(deckAct)}" ` +
    `data-fo-deck="1" style="${foBackStyle()}" ` +
    `title="Draw from the deck">` +
    `<span class="fo-badge">${b.deck_count}</span></div>`;
  html += `<div class="fo-winter" title="Winter cards found">` +
    `❄️ ${b.winter}/3</div>`;
  (b.clearing || []).forEach(cid => {
    const id = 'draw_clearing_' + cid;
    const act = foCan(b, id) ? id : '';
    html += foCard(b, cid, act,
      'fo-sz-clear' + (act ? ' fo-target' : ''));
  });
  if (!(b.clearing || []).length)
    html += '<span class="fo-none">clearing empty</span>';
  return html + '</div>';
}

// One tree with its four dweller slots around it.  Legal
// placement slots (actor's own forest) render as tappable
// ghosts where the card would land.
function foTree(b, tree, ti, interactive) {
  const slotHtml = slot => {
    const occupants = (tree.slots || {})[slot] || [];
    const placeId = `place_${ti}_${slot}`;
    const ghost = interactive && foCan(b, placeId) ? placeId : '';
    let inner = '';
    if (occupants.length) {
      const [cid, half] = occupants[0];
      const names = occupants.map(([c, h]) =>
        ((b.cards || {})[String(c)] || {}).species[h]).join(', ');
      inner = `<div class="fo-half fo-half-${slot}" data-fo-cid="${cid}" data-fo-half="${half}" ` +
        `style="${foHalfStyle(b, cid, half)}" ` +
        `title="${escapeHtml(names)}">` +
        (occupants.length > 1
          ? `<span class="fo-badge">×${occupants.length}</span>` : '') +
        '</div>';
    }
    if (ghost)
      inner += `<div class="fo-ghost fo-ghost-${slot} fo-clickable" ` +
        `data-fo-act="${escapeHtml(ghost)}" ` +
        `title="Place here (${slot})">+</div>`;
    return `<div class="fo-slot fo-slot-${slot}">${inner}</div>`;
  };
  const treeCard = tree.sapling
    ? `<div class="fo-card fo-sz-tree" style="${foBackStyle()}" ` +
      'title="Tree sapling"><span class="fo-badge">🌱</span></div>'
    : foCard(b, tree.card, '', 'fo-sz-tree');
  return '<div class="fo-tree">' +
    slotHtml('top') + slotHtml('left') +
    `<div class="fo-slot fo-slot-tree">${treeCard}</div>` +
    slotHtml('right') + slotHtml('bottom') + '</div>';
}

function foHand(b, p) {
  const step = b.step;
  const ctx = b.ctx || {};
  let html = '<div class="fo-hand">';
  (p.hand || []).forEach(cid => {
    const card = (b.cards || {})[String(cid)] || {};
    let act = '', zones = '', cls = 'fo-sz-hand', sapling = '';
    if (foCanAct(b) && step === 'pay') {
      if (cid === ctx.cid) cls += ' fo-dim';
      else {
        act = foCan(b, 'pay_' + cid) ? 'pay_' + cid : '';
        if ((ctx.payment || []).includes(cid)) cls += ' fo-selected';
      }
    } else if (foCanAct(b) && step === 'raccoon') {
      act = foCan(b, 'cave_' + cid) ? 'cave_' + cid : '';
      const opt = foOption(b, 'cave_' + cid);
      if (opt && opt.label.startsWith('✅')) cls += ' fo-selected';
    } else if (foCanAct(b) &&
               ['choose', 'free', 'gnat', 'mole'].includes(step)) {
      const prefix = step === 'choose' ? 'play_'
        : step === 'mole' ? 'mole_' : 'free_';
      if (card.type === 'Tree') {
        const id = prefix + cid + '_0';
        act = foCan(b, id) ? id : '';
      } else {
        zones = foZones(b, cid, half => {
          const id = prefix + cid + '_' + half;
          return foCan(b, id) ? id : '';
        });
        if (zones) cls += ' fo-target';
      }
      const sapId = (step === 'mole' ? 'mole_sapling_' : 'sapling_') + cid;
      if (foCan(b, sapId))
        sapling = `<button class="fo-sapbtn" data-fo-act="${sapId}" ` +
          'title="Play face down as a sapling (free)">🌱</button>';
    }
    if (act) cls += ' fo-target';
    html += '<div class="fo-handcard">' +
      foCard(b, cid, act, cls, '', zones) +
      `<div class="fo-handname">${escapeHtml(foCardName(b, cid))}` +
      `${sapling}</div></div>`;
  });
  return html + '</div>';
}

function foPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="fo-player${actor ? ' fo-current' : ''}" data-fo-player="${i}">`;
  html += '<div class="fo-phead"><b>' +
    `${actor ? '▶️ ' : ''}${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="fo-pill">⭐ ${p.score}</span>` +
    `<span class="fo-pill">✋ ${p.hand_count}</span>` +
    `<span class="fo-pill">🕳️ ${p.cave_count}</span></div>`;
  if (b.phase === 'lobby') return html + '</div>';
  const interactive = me && foCanAct(b) && b.step === 'place';
  html += '<div class="fo-forest">' +
    ((p.forest || []).length
      ? p.forest.map((tree, ti) => foTree(b, tree, ti, interactive)).join('')
      : '<span class="fo-none">no trees yet</span>') + '</div>';
  if (me && (p.hand || []).length) html += foHand(b, p);
  return html + '</div>';
}

function foHint(b) {
  if (!foCanAct(b)) return '';
  const ctx = b.ctx || {};
  const ctxName = ctx.cid !== undefined
    ? foCardName(b, ctx.cid) : '';
  switch (b.step) {
    case 'mulligan':
      return 'No tree in hand — mulligan once, or keep it.';
    case 'choose':
      return 'Draw 2 (tap deck/clearing) or play 1 card ' +
        '(tap a hand card half; 🌱 = free sapling).';
    case 'drawing':
      return `Draw ${(ctx.remaining || 1)} more — tap the deck ` +
        'or a clearing card.';
    case 'pay':
      return `Pay ${(ctx.cost || 0) - (ctx.payment || []).length} ` +
        `more card(s) for ${ctxName} — tap hand cards ` +
        '(⭐ in the list = matching symbol for the bonus).';
    case 'place':
      return `Tap the ghost slot where ${ctxName} lands.`;
    case 'free':
      return 'Bonus: play a card free (tap its half) or skip.';
    case 'gnat':
      return 'Gnat: play any number of bats free, then Done.';
    case 'mole':
      return 'Mole: play more cards from your hand (paying ' +
        'their cost), then Done.';
    case 'raccoon':
      return 'Raccoon: tap hand cards to put in your cave; ' +
        'you draw that many replacements.';
    default:
      return '';
  }
}

// Hand->board flights: hand card -> tree/dweller slot,
// clearing/deck -> hand (draw), hand -> clearing (payment).
// Zone diff prev vs new board; NPC hand is not rendered, so NPC
// placements fly from their seat.  snapMem keeps source rects
// across the pay -> place steps (card leaves hand before landing).
function foZones(b) {
  const z = {};
  (b.clearing || []).forEach(cid => { z[cid] = 'clearing'; });
  (b.players || []).forEach((p, i) => {
    (p.hand || []).forEach(cid => { z[cid] = 'hand'; });
    (p.forest || []).forEach(tree => {
      if (tree.card !== undefined && tree.card !== null)
        z[tree.card] = 'forest:' + i;
      Object.values(tree.slots || {}).forEach(occ =>
        (occ || []).forEach(([cid]) => { z[cid] = 'forest:' + i; }));
    });
  });
  if (b.ctx && b.ctx.cid !== undefined && !(b.ctx.cid in z))
    z[b.ctx.cid] = 'ctx';
  return z;
}
function foFlights(b, snaps, seats, deckSnap) {
  const prev = FO_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const before = foZones(prev), after = foZones(b);
  Object.entries(after).forEach(([cid, zone]) => {
    const was = before[cid];
    if (was === zone) return;
    const dest = document.querySelector(
      zone === 'hand' ? `.fo-hand [data-fo-cid="${cid}"]`
      : zone === 'clearing'
        ? `.fo-clearing [data-fo-cid="${cid}"]`
      : `[data-fo-player="${zone.split(':')[1]}"] ` +
        `.fo-forest [data-fo-cid="${cid}"]`);
    if (!dest) return;
    let snap = snaps[cid];
    if (zone === 'hand' && was !== 'clearing') snap = deckSnap || snap;
    if (!snap && zone.startsWith('forest:')) {
      const seat = seats[zone.split(':')[1]];
      if (seat) snap = {rect: seat.rect, html: dest.outerHTML};
    }
    FX.flyTo(dest, snap);
  });
}

function foRender() {
  const b = FO_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + FO_.replaying;
  if (sig === FO_.sig) return;
  FO_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  Object.assign(FO_.snapMem, FX.snap('[data-fo-cid]', 'data-fo-cid'));
  const flightSnaps = FO_.snapMem;
  const flightSeats = FX.snap('[data-fo-player]', 'data-fo-player');
  const deckEl = document.querySelector('[data-fo-deck]');
  const deckSnap = deckEl ? FX.snapEl(deckEl) : null;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🌲 Forest Shuffle' +
    (FO_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (foCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('foTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="fo-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="fo-end-line">${escapeHtml(pl.name)}: ` +
          `⭐ ${pl.score} · 🕳️ ${pl.cave_count}</div>`).join('') +
        '</div>'
      : '';
  document.getElementById('foMain').innerHTML = foBoard(b);
  // Viewer's seat first so their forest/hand need no scrolling.
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('foPlayers').innerHTML =
    order.map(i => foPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 5) + ' players, 2-5).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (FO_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!foCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="fo-hint">' + escapeHtml(foHint(b)) + '</p>';
    // Board taps cover draw/play/pay/place/free/mole/cave; the
    // remaining options (confirm/cancel/skip/done/mulligan)
    // are buttons.
    const boardPrefixes = ['draw_', 'play_', 'sapling_', 'pay_',
      'place_', 'free_', 'mole_', 'cave_'];
    (b.pending_options || [])
      .filter(o => !boardPrefixes.some(pre => o.id.startsWith(pre)))
      .forEach(o => {
        html += `<button class="fo-actbtn" data-fo-act="${o.id}"` +
          (o.enabled === false ? ' disabled' : '') + '>' +
          escapeHtml(o.label) + '</button>';
      });
  }
  document.getElementById('foActions').innerHTML = html;
  const log = document.getElementById('foLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('foJoin'); else hide('foJoin');
  if (lobby && b.is_player) show('foNpc'); else hide('foNpc');
  if (lobby && b.is_player) show('foStart'); else hide('foStart');
  if (b.phase === 'game_end' && !FO_.replaying) show('foRematch');
  else hide('foRematch');
  show('foHowTo');
  show('foRulebook');
  foFlights(b, flightSnaps, flightSeats, deckSnap);
  FO_.prevBoard = b;
}

async function foMove(action, extra) {
  if (FO_.pending || FO_.replaying) return;
  FO_.pending = true;
  const body = Object.assign({chat_id: FO_.chat_id, action: action,
    init_data: FO_.init}, extra || {});
  let r;
  try {
    r = await foApi('/api/forestshuffle/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { FO_.pending = false; foLog('⛔ move failed'); return; }
  FO_.pending = false;
  if (r.error) foLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    foReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { FO_.board = r.game || r.board; foRender(); }
  else foRefresh();
}
function foReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { FO_.board = b; },
    render: foRender,
    maxTotalMs: FO_REPLAY_MAX_MS,
    onStart: () => { FO_.replaying = true; },
    onDone: () => { FO_.replaying = false; }});
}
async function foRefresh() {
  if (!FO_.chat_id || FO_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(FO_.chat_id) +
    '&init_data=' + encodeURIComponent(FO_.init);
  let r;
  try { r = await foApi('/api/forestshuffle/game' + q); }
  catch (e) { foLoadError(); return; }
  if (r.game) {
    FO_.board = r.game;
    try { foRender(); } catch (e) { foLoadError(); }
  } else foLoadError();
}
function foSchedule() {
  if (FO_.retry) clearTimeout(FO_.retry);
  FO_.retry = setTimeout(foLoad, window.retryMs(FO_));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function foLoadError() {
  foStatus('🌲 Forest Shuffle — ⏳ caricamento… riprovo tra pochi secondi.');
  foSchedule();
}
async function foSelect(chat_id) {
  if (!chat_id) return;
  FO_.chat_id = chat_id;
  if (FO_.timer) clearInterval(FO_.timer);
  FO_.timer = setInterval(foRefresh, 3000);
  await foRefresh();
}
async function foLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('forestshuffle') &&
      document.getElementById('forestshuffle').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request must not leave a blank panel.
  document.getElementById('forestshuffle').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'forestshuffle'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('foTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  FO_.init = tg.init;
  foStatus('🌲 Forest Shuffle — ⏳ caricamento…');
  const qp = new URLSearchParams(location.search);
  const pref = foChatId(tg.start) || foChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || foChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await foApi('/api/forestshuffle/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await foSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await foApi('/api/forestshuffle/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await foSelect(pref);
      else {
        const cr = await foApi('/api/forestshuffle/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await foSelect(cr.game.chat_id || pref);
        else foLoadError();
      }
    } else if (mineFailed) foLoadError();
    else document.getElementById('foTurn').textContent =
      'Send /forestshuffle in a chat to start.';
  } catch (e) { foLoadError(); }
}
function foOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function foWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('foJoin', () => foMove('join'));
  on('foNpc', () => foMove('join_npc'));
  on('foStart', () => foMove('start'));
  on('foRematch', () => foMove('rematch'));
  on('foHowTo', () => foOpen(FO_HOW_TO_PLAY_URL));
  on('foRulebook', () => foOpen(FO_RULEBOOK_URL));
  ['foMain', 'foPlayers', 'foActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-fo-act]');
      if (target && !target.disabled)
        foMove('act', {choice: target.dataset.foAct});
    });
  });
}
foWire();
foLoad();
