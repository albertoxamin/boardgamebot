// Carnuta Mini App (FB-0311 + FB-0320).  Prefix ca (checked
// against every other game script: cb=Café Baras, cc=Castle
// Combo, cr=Coffee Rush -- ca was free).
// Board is the UI: tap a market card to take it, a hand card to
// play it (Salt: tap the Salt, then tap the column it lands
// on), the reserve runes to take runes, a bonus token to take
// it, a hand card to discard it.  The only buttons are the
// flip/sickle/pass chips (<=5) plus lobby/guide controls.
const CA_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  saltSel: null, prevBoard: null, snapMem: {}};
const CA_REPLAY_MAX_MS = 9000;
// FB-0320: tutorial Annalisa linked for the 🎥 How to play button.
const CA_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=RmPbgdqa9yA';
const CA_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/carnuta/rulebook.pdf';
// Sprite sheets (BGA 260202-2035, verified visually):
// cards/cards-buy 6x2 (2025x1000): starter/day/night backs,
// mushroom skull berry / egg salt flower clover honey butterfly.
// Starting cards (cost 0) use the plain sheet, bought cards the
// buy sheet -- exactly BGA's .card.basic vs .card split.
// icons 10x2 (1828x348): mushroom skull berry butterfly honey
// clover flower egg salt points / square, sun-flip, sun-return,
// moon-flip, moon-return, padlock, sickle, ancestor, sun, moon.
// boards 2x2 (2024x1500): grey red / green blue druid boards.
// runes 2x1: sun, moon.
const CA_CARD_CELL = {starter: [0, 0], day: [1, 0], night: [2, 0],
  mushroom: [3, 0], skull: [4, 0], berry: [5, 0], egg: [0, 1],
  salt: [1, 1], flower: [2, 1], clover: [3, 1], honey: [4, 1],
  butterfly: [5, 1]};
const CA_ICON_CELL = {mushroom: [0, 0], skull: [1, 0],
  berry: [2, 0], butterfly: [3, 0], honey: [4, 0], clover: [5, 0],
  flower: [6, 0], egg: [7, 0], salt: [8, 0], points: [9, 0],
  square: [0, 1], SF: [1, 1], SR: [2, 1], MF: [3, 1], MR: [4, 1],
  padlock: [5, 1], sickle: [6, 1], ancestor: [7, 1],
  sun: [8, 1], moon: [9, 1]};
const CA_SHEETS = {
  cards: '/assets/carnuta/images/carnuta-cards.webp',
  buy: '/assets/carnuta/images/carnuta-cards-buy.webp',
  icons: '/assets/carnuta/images/carnuta-icons.webp',
  boards: '/assets/carnuta/images/carnuta-boards.webp',
  runes: '/assets/carnuta/images/carnuta-runes.webp',
};
const CA_INGREDIENTS = ['clover', 'flower', 'egg', 'honey',
  'skull', 'butterfly', 'berry', 'mushroom'];

function caLog(s) {
  const e = document.getElementById('caLog');
  if (e) e.textContent += s + '\n';
}
function caApi(path, opts) { return window.apiJson(path, opts); }
function caChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('carnuta')) s = s.slice('carnuta'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function caOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function caCanAct(b) {
  if (CA_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function caCan(b, id) { return !!(caCanAct(b) && caOption(b, id)); }
function caSprite(sheet, cell, cols, rows) {
  return `background-image:url(${sheet});` +
    `background-size:${cols * 100}% ${rows * 100}%;` +
    `background-position:${(cell[0] / (cols - 1) * 100).toFixed(2)}% ` +
    `${rows > 1 ? (cell[1] / (rows - 1) * 100).toFixed(2) : 0}%`;
}
function caIcon(name, cls) {
  const cell = CA_ICON_CELL[name] || [0, 0];
  return `<span class="ca-icon ${cls || ''}" ` +
    `style="${caSprite(CA_SHEETS.icons, cell, 10, 2)}"></span>`;
}
function caCardMeta(b, cid) {
  return (b.cards || {})[String(cid)] || {};
}
// One card face, mirroring BGA's makeCard: rune cost icons on
// top, ingredient reminder bottom-left (twice for a double),
// points bottom-right.
function caCard(b, cid, act, cls, tag) {
  const m = caCardMeta(b, cid);
  const cell = CA_CARD_CELL[m.ingredient] || [0, 0];
  const sheet = m.side === 'starter' ? CA_SHEETS.cards : CA_SHEETS.buy;
  let html = `<div class="ca-card ${cls || ''}` +
    (act ? ' ca-clickable" data-ca-act="' + escapeHtml(act) : '') +
    `" ${tag || ''} style="${caSprite(sheet, cell, 6, 2)}" ` +
    `title="${escapeHtml(m.label || 'Card')}">`;
  if ((m.cost || []).length)
    html += '<div class="ca-cost">' +
      m.cost.map(c => caIcon(c, 'ca-icon-cost')).join('') + '</div>';
  const reminder = `<span class="ca-reminder">${caIcon('square')}` +
    `${caIcon(m.ingredient, 'ca-icon-in')}</span>`;
  html += '<div class="ca-reminders">' +
    reminder.repeat(m.value === 2 ? 2 : 1) + '</div>';
  let pts = '';
  (m.points || []).forEach(e => {
    if (typeof e === 'number')
      pts += `<span class="ca-pts">${caIcon('points')}` +
        `<b>${e}</b></span>`;
    else
      pts += '<span class="ca-pts">' +
        e[0].map(a => caIcon(a, 'ca-icon-pt')).join('') +
        `${caIcon('points')}<b>${e[1]}</b></span>`;
  });
  if (pts) html += `<div class="ca-points">${pts}</div>`;
  return html + '</div>';
}
function caBack(side, count, cls, tag) {
  const cell = CA_CARD_CELL[side] || [0, 0];
  return `<div class="ca-card ${cls || ''}" ${tag || ''} ` +
    `style="${caSprite(CA_SHEETS.cards, cell, 6, 2)}" ` +
    `title="${side} deck">` +
    `<span class="ca-badge">${count}</span></div>`;
}
function caRune(face, act, cls) {
  const cell = face === 'sun' ? [0, 0] : [1, 0];
  return `<span class="ca-rune ${cls || ''}` +
    (act ? ' ca-clickable" data-ca-act="' + escapeHtml(act) : '') +
    `" style="${caSprite(CA_SHEETS.runes, cell, 2, 1)}" ` +
    `title="${face} rune"></span>`;
}

function caMarket(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="ca-market">';
  ['day', 'night'].forEach(side => {
    html += '<div class="ca-row">' +
      caBack(side, (b.deck_counts || {})[side] || 0, 'ca-sz-market',
        'data-ca-deck="' + side + '"');
    (b.market[side] || []).forEach(cid => {
      if (cid === null || cid === undefined) {
        html += '<div class="ca-card ca-sz-market ca-empty"></div>';
        return;
      }
      const id = 'take_' + cid;
      const act = caCan(b, id) ? id : '';
      html += caCard(b, cid, act,
        'ca-sz-market' + (act ? ' ca-target' : ''),
        'data-ca-cid="' + cid + '" data-ca-zone="market"');
    });
    html += '</div>';
  });
  // Rune reserve + bonus tokens: tap to take.
  html += '<div class="ca-reserve">';
  ['sun', 'moon'].forEach(face => {
    const id = 'runes_' + face;
    const act = caCan(b, id) ? id : '';
    const n = (b.reserve || {})[face] || 0;
    html += `<span class="ca-reserve-pile${act ? ' ca-target' : ''}" ` +
      `title="Take ${face} runes">` +
      (n ? caRune(face, act).repeat(Math.min(n, 3))
         : caRune(face, '', 'ca-dim')) +
      `<span class="ca-badge">${n}</span></span>`;
  });
  (b.bonus_supply || []).forEach(ing => {
    const id = 'bonus_' + ing;
    const act = caCan(b, id) ? id : '';
    html += `<span class="ca-token${act ? ' ca-clickable ca-target' : ''}"` +
      (act ? ` data-ca-act="${id}"` : '') +
      ` title="Bonus ${ing}">${caIcon('square')}` +
      `${caIcon(ing, 'ca-icon-in')}</span>`;
  });
  return html + '</div></div>';
}

// A player's potion: one column per ingredient, cards stacked
// so reminder + points stay visible (latest on top).  When a
// Salt is selected in hand, columns become tap targets.
function caTableau(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  let html = '<div class="ca-tableau">';
  CA_INGREDIENTS.forEach(ing => {
    const entries = (p.tableau || []).filter(e => e.column === ing);
    if (!entries.length) return;
    let act = '';
    if (me && CA_.saltSel !== null)
      act = caCan(b, `play_${CA_.saltSel}_${ing}`)
        ? `play_${CA_.saltSel}_${ing}` : '';
    html += `<div class="ca-column${act ? ' ca-clickable ca-target' : ''}"` +
      (act ? ` data-ca-act="${act}" title="Salt lands here"` : '') +
      '>' + entries.map((e, k) =>
        caCard(b, e.card, '',
          'ca-sz-tableau' + (k ? ' ca-stacked' : ''),
          'data-ca-cid="' + e.card + '" data-ca-zone="tableau"')
        ).join('') +
      `<div class="ca-colcount">${caIcon(ing, 'ca-icon-pt')}` +
      `×${(p.counts || {})[ing] || 0}` +
      ((p.score_by || {})[ing]
        ? ` · ${(p.score_by || {})[ing]}⭐` : '') +
      '</div></div>';
  });
  return html + '</div>';
}

function caHand(b, p) {
  let html = '<div class="ca-hand">';
  (p.hand || []).forEach(cid => {
    const m = caCardMeta(b, cid);
    let act = '', cls = 'ca-sz-hand';
    if (caCanAct(b) && b.step === 'discard') {
      act = caCan(b, 'discard_' + cid) ? 'discard_' + cid : '';
    } else if (caCanAct(b) && b.step === 'actions') {
      if (m.ingredient === 'salt') {
        // Tap Salt to select it, then tap its column.
        if ((b.pending_options || []).some(o =>
            o.id.startsWith('play_' + cid + '_'))) {
          act = 'salt_' + cid;
          if (CA_.saltSel === cid) cls += ' ca-selected';
        }
      } else {
        act = caCan(b, 'play_' + cid) ? 'play_' + cid : '';
      }
    }
    if (act) cls += ' ca-target';
    html += caCard(b, cid, act, cls,
      'data-ca-cid="' + cid + '" data-ca-zone="hand"');
  });
  // Other players' hands are card backs.
  if (!(p.hand || []).length && p.hand_count)
    html += caBack('starter', p.hand_count, 'ca-sz-hand ca-dim');
  return html + '</div>';
}

function caPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  const boardCell = [[0, 0], [1, 0], [0, 1], [1, 1]][i % 4];
  let html = `<div class="ca-player${actor ? ' ca-current' : ''}"` +
    ` data-ca-player="${i}">`;
  html += '<div class="ca-phead">' +
    `<span class="ca-boardart" style="` +
    `${caSprite(CA_SHEETS.boards, boardCell, 2, 2)}"></span>` +
    `<b>${actor ? '▶️ ' : ''}${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}` +
    `${i === b.ancestor ? ' 🧙' : ''}</b>` +
    `<span class="ca-pill">⭐ ${p.score}</span>` +
    `<span class="ca-pill">🧪 ${(p.tableau || []).length}/11</span>` +
    `<span class="ca-pill">✋ ${p.hand_count}</span>` +
    `<span class="ca-pill">🌾 ${p.sickles}</span>` +
    (p.bonus || []).map(ing =>
      `<span class="ca-pill" title="bonus ${ing}">🎁` +
      `${caIcon(ing, 'ca-icon-pt')}</span>`).join('') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  // Rune board: six spaces, padlocks on the locked ones.
  html += '<div class="ca-runes" data-ca-runes="' + i + '">';
  (p.runes || []).forEach((r, s) => {
    if (s >= 6 - (p.padlocks || 0))
      html += `<span class="ca-slot" title="Padlocked">` +
        `${caIcon('padlock')}</span>`;
    else if (r) html += caRune(r, '');
    else html += '<span class="ca-slot ca-empty-slot"></span>';
  });
  html += '</div>';
  html += caTableau(b, p, i);
  if (me || p.hand_count) html += caHand(b, p);
  return html + '</div>';
}

function caHint(b) {
  if (!caCanAct(b)) return '';
  if (b.step === 'bonus')
    return '🎁 Tap a Bonus Ingredient token in the centre.';
  if (b.step === 'discard')
    return '🗑 Tap hand cards to discard down to 3.';
  if (CA_.saltSel !== null)
    return '🧂 Tap the column the Salt lands on.';
  return `🧙 ${b.actions_left} action(s) left — tap a centre ` +
    'card to take it, a hand card to play it, or the reserve ' +
    'runes to take runes.';
}

// Hand->board flights: market -> hand (take), hand -> tableau
// column (play, Salt included), deck -> market (refill).
// Zone diff prev vs new board; other hands are backs, so NPC
// plays fly from their seat (an NPC take shows as the refill).
// Discards leave to an unrendered pile, so they just vanish.
// Rune gains pop the rune board.  Never on load/lobby
// (prevBoard null / lobby) or an unchanged poll (sig guard).
function caZones(b) {
  const z = {};
  ['day', 'night'].forEach(side =>
    ((b.market || {})[side] || []).forEach(cid => {
      if (cid !== null && cid !== undefined) z[cid] = 'market:' + side;
    }));
  (b.players || []).forEach((p, i) => {
    (p.hand || []).forEach(cid => { z[cid] = 'hand:' + i; });
    (p.tableau || []).forEach(e => { z[e.card] = 'tableau:' + i; });
  });
  return z;
}
function caFlights(b, snaps, seats, decks) {
  const prev = CA_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const before = caZones(prev), after = caZones(b);
  Object.entries(after).forEach(([cid, zone]) => {
    const was = before[cid];
    if (was === zone) return;
    const kind = zone.split(':')[0];
    if (kind === 'hand' && !(was || '').startsWith('market')) return;
    const dest = document.querySelector(
      '[data-ca-zone="' + kind + '"][data-ca-cid="' + cid + '"]');
    if (!dest) return;
    let snap = was !== undefined ? snaps[cid] : null;
    if (kind === 'market' && was === undefined)
      snap = decks[zone.split(':')[1]] || null;
    if (!snap && kind === 'tableau') {
      const seat = seats[zone.split(':')[1]];
      if (seat) snap = {rect: seat.rect, html: dest.outerHTML};
    }
    if (!FX.flyTo(dest, snap)) dest.classList.add('ca-pop');
  });
  (b.players || []).forEach((p, i) => {
    const pp = (prev.players || [])[i] || {};
    const filled = q => (q.runes || []).filter(Boolean).length;
    if (filled(p) > filled(pp)) {
      const el = document.querySelector('[data-ca-runes="' + i + '"]');
      if (el) el.classList.add('ca-pop');
    }
  });
}

function caRender() {
  const b = CA_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + CA_.replaying +
    '|' + CA_.saltSel;
  if (sig === CA_.sig) return;
  CA_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  Object.assign(CA_.snapMem, FX.snap('[data-ca-cid]', 'data-ca-cid'));
  const flightSnaps = CA_.snapMem;
  const flightSeats = FX.snap('[data-ca-player]', 'data-ca-player');
  const flightDecks = FX.snap('[data-ca-deck]', 'data-ca-deck');
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🧙 Carnuta' +
    (CA_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (caCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('caTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="ca-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="ca-end-line">${escapeHtml(pl.name)}: ` +
          `⭐ ${pl.score} · 🧪 ${(pl.tableau || []).length} cards</div>`
        ).join('') + '</div>'
      : (b.end_triggered && b.phase === 'play'
         ? '<div class="ca-final">🧙 11th card played — ' +
           'finish the round, then one final turn each!</div>'
         : '');
  document.getElementById('caMain').innerHTML = caMarket(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('caPlayers').innerHTML =
    order.map(i => caPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' +
      (b.players || []).length + '/' + (b.max_players || 4) +
      ' players, 2-4).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (CA_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!caCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="ca-hint">' + escapeHtml(caHint(b)) + '</p>';
    // Board taps cover take/play/runes/bonus/discard; only the
    // flip, sickle and pass actions are chips (<=5).
    (b.pending_options || [])
      .filter(o => ['flip_', 'sickle_'].some(pre =>
                o.id.startsWith(pre)) || o.id === 'pass')
      .forEach(o => {
        html += `<button class="ca-actbtn" data-ca-act="${o.id}"` +
          (o.enabled === false ? ' disabled' : '') + '>' +
          escapeHtml(o.label) + '</button>';
      });
  }
  document.getElementById('caActions').innerHTML = html;
  const log = document.getElementById('caLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('caJoin'); else hide('caJoin');
  if (lobby && b.is_player) show('caNpc'); else hide('caNpc');
  if (lobby && b.is_player) show('caStart'); else hide('caStart');
  if (b.phase === 'game_end' && !CA_.replaying) show('caRematch');
  else hide('caRematch');
  show('caHowTo');
  show('caRulebook');
  caFlights(b, flightSnaps, flightSeats, flightDecks);
  CA_.prevBoard = b;
}

async function caMove(action, extra) {
  if (CA_.pending || CA_.replaying) return;
  CA_.pending = true;
  const body = Object.assign({chat_id: CA_.chat_id, action: action,
    init_data: CA_.init}, extra || {});
  let r;
  try {
    r = await caApi('/api/carnuta/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { CA_.pending = false; caLog('⛔ move failed'); return; }
  CA_.pending = false;
  CA_.saltSel = null;
  if (r.error) caLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    caReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { CA_.board = r.game || r.board; caRender(); }
  else caRefresh();
}
function caReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { CA_.board = b; },
    render: caRender,
    maxTotalMs: CA_REPLAY_MAX_MS,
    onStart: () => { CA_.replaying = true; },
    onDone: () => { CA_.replaying = false; }});
}
async function caRefresh() {
  if (!CA_.chat_id || CA_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(CA_.chat_id) +
    '&init_data=' + encodeURIComponent(CA_.init);
  let r;
  try { r = await caApi('/api/carnuta/game' + q); }
  catch (e) { caLoadError(); return; }
  if (r.game) {
    CA_.board = r.game;
    try { caRender(); }
    catch (e) { CA_.sig = ''; caLoadError(); }
  } else caLoadError();
}
function caSchedule() {
  if (CA_.retry) clearTimeout(CA_.retry);
  CA_.retry = setTimeout(caLoad, window.retryMs(CA_));
}
// Never-blank loader (caricamento hardening, Solstis FB-0355
// pattern): any load failure shows a message and retries,
// instead of leaving an empty Mini App panel.
function caLoadError() {
  if (!CA_.board) {
    document.getElementById('caTurn').textContent =
      '🧙 Carnuta — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  caSchedule();
}
async function caSelect(chat_id) {
  if (!chat_id) return;
  CA_.chat_id = chat_id;
  if (CA_.timer) clearInterval(CA_.timer);
  CA_.timer = setInterval(caRefresh, 3000);
  await caRefresh();
}
async function caLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('carnuta') &&
      document.getElementById('carnuta').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away.
  document.getElementById('carnuta').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'carnuta'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('caTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  CA_.init = tg.init;
  if (!CA_.board) {
    document.getElementById('caTurn').textContent =
      '🧙 Carnuta — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = caChatId(tg.start) || caChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || caChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await caApi('/api/carnuta/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
  if (pick) await caSelect(pick.chat_id || pref);
  else if (pref) {
    const spec = await caApi('/api/carnuta/game?chat_id=' +
      encodeURIComponent(pref) + '&init_data=' +
      encodeURIComponent(tg.init));
    if (spec.ok) await caSelect(pref);
    else {
      const cr = await caApi('/api/carnuta/create', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await caSelect(cr.game.chat_id || pref);
      else caLoadError();
    }
  } else if (mineFailed) caLoadError();
  else document.getElementById('caTurn').textContent =
    'Send /carnuta in a chat to start.';
  } catch (e) { caLoadError(); }
}
function caOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function caWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('caJoin', () => caMove('join'));
  on('caNpc', () => caMove('join_npc'));
  on('caStart', () => caMove('start'));
  on('caRematch', () => caMove('rematch'));
  on('caHowTo', () => caOpen(CA_HOW_TO_PLAY_URL));
  on('caRulebook', () => caOpen(CA_RULEBOOK_URL));
  ['caMain', 'caPlayers', 'caActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-ca-act]');
      if (!target || target.disabled) return;
      const act = target.dataset.caAct;
      if (act.startsWith('salt_')) {
        const cid = parseInt(act.slice('salt_'.length), 10);
        CA_.saltSel = CA_.saltSel === cid ? null : cid;
        CA_.sig = '';
        caRender();
        return;
      }
      caMove('act', {choice: act});
    });
  });
}
caWire();
caLoad();
