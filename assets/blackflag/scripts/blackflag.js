const BFG = {user_id: 0, chat_id: null, board: null, timer: null, init: '', mode: null, replaying: false, prevBoard: null, snapMem: {}, retry: null};
// NPC replay ticks: one NPC turn is a handful of frames (flat 700ms
// ticks), but back-to-back NPCs plus pending defences between them
// can run well past 8. Cap the whole replay at this budget - the
// shared stepper shrinks the per-frame tick to fit (floor 300ms),
// keeping every play visible. Tune here.
const BF_REPLAY_MAX_MS = 5600;
const BF_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=hXee_G0-voc';

function bfLog(s) {
  const el = document.getElementById('bfLog');
  if (el) el.textContent += s + '\n';
}
function bfApi(path, opts) { return window.apiJson(path, opts); }
function bfChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('blackflag')) s = s.slice(9);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function bfSchedule() {
  if (BFG.retry) clearTimeout(BFG.retry);
  BFG.retry = setTimeout(bfLoad, window.retryMs(BFG));
}
// Never-blank loader (caricamento hardening, Solstis FB-0355
// pattern): any load failure shows a message and retries,
// instead of leaving an empty Mini App panel.
function bfLoadError() {
  if (!BFG.board) {
    document.getElementById('bfTurn').textContent =
      '🏴‍☠️ Black Flag — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  bfSchedule();
}
async function bfLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('blackflag') &&
      document.getElementById('blackflag').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away.
  document.getElementById('blackflag').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'blackflag'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('bfTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  BFG.user_id = tg.id;
  BFG.init = tg.init;
  if (!BFG.board) {
    document.getElementById('bfTurn').textContent =
      '🏴‍☠️ Black Flag — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = bfChatId(tg.start) || bfChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || bfChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await bfApi('/api/blackflag/mygames?init_data=' + encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) || mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await bfSelect(pick.chat_id);
    else if (pref) {
      const cr = await bfApi('/api/blackflag/create', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})
      });
      if (cr.game) await bfSelect(cr.game.chat_id);
      else bfLoadError();
    } else if (mineFailed) bfLoadError();
    else {
      document.getElementById('bfTurn').textContent = 'No Black Flag game yet — send /blackflag in a chat.';
    }
  } catch (e) { bfLoadError(); }
}
async function bfSelect(chatId) {
  BFG.chat_id = chatId;
  await bfRefresh();
  if (BFG.timer) clearInterval(BFG.timer);
  BFG.timer = setInterval(bfRefresh, 3000);
}
async function bfRefresh() {
  if (!BFG.chat_id || BFG.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(BFG.chat_id) + '&init_data=' + encodeURIComponent(BFG.init);
  let r;
  try { r = await bfApi('/api/blackflag/game' + q); }
  catch (e) { bfLoadError(); return; }
  if (r.game) {
    BFG.board = r.game;
    try { bfRender(); } catch (e) { bfLoadError(); }
  } else bfLoadError();
}
async function bfMove(action, extra) {
  if (BFG.replaying) return; // input locked while the NPC turn ticks through
  const body = Object.assign({chat_id: BFG.chat_id, action: action, init_data: BFG.init}, extra || {});
  const r = await bfApi('/api/blackflag/move', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  if (r.error) bfLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // Events log after the replay: the log would spoil the very
    // plays the ticks are showing.
    bfReplay(r.npc_replay, r.game, r.events || []);
    return;
  }
  if (r.events) r.events.forEach(e => bfLog(e));
  if (r.game) { BFG.board = r.game; BFG.mode = null; bfRender(); }
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; BFG.replaying locks input and suppresses the poll.
function bfReplay(frames, finalBoard, events) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { BFG.board = b; },
    render: bfRender,
    maxTotalMs: BF_REPLAY_MAX_MS,
    onStart: () => { BFG.replaying = true; BFG.mode = null; },
    onDone: () => {
      BFG.replaying = false;
      BFG.mode = null;
      events.forEach(e => bfLog(e));
    }
  });
}
function bfCard(card, clickable) {
  const sprite = card.sprite || [9, 9];
  const cls = 'bfcard' + (clickable ? ' bfclick' : '');
  // Card sheet is a 10x16 grid (background-size 1000% 1600%); cards use
  // the top-left 5x8 block. A % position aligns that point of the sheet
  // with the div, so steps are /(cols-1) and /(rows-1).
  return '<span class="' + cls + '" style="background-position:' + (sprite[0] * 100 / 9) + '% ' +
    (sprite[1] * 100 / 15) + '%"></span>';
}
// Card + a caption with its name and description: title tooltips never
// show on touch, so what a card does must be readable under the card
// itself (FB-0016).
function bfCardCell(card, clickable, attrs) {
  const cap = '<b>' + escapeHtml(card.name) + '</b><br>' + escapeHtml(card.text || '');
  return '<button type="button" class="bfcardwrap" data-bf-cid="' + card.id + '" ' +
    (clickable ? attrs : 'disabled') + '>' + bfCard(card, clickable) +
    '<span class="bfcap">' + cap + '</span></button>';
}
function bfShip(ship, clickable, attrs) {
  const sprite = ship.sprite || [9, 9];
  const cls = 'bfship' + (clickable ? ' bfclick' : '');
  // Ship sheet is 4 cols x 4 rows (background-size 400% 400%).
  const stats = 'Range ' + ship.range + ' · Cannons ' + ship.ammo + ' · Barrels ' + ship.barrels;
  return '<button type="button" class="bfshipwrap" ' + (clickable ? attrs : 'disabled') + '>' +
    '<span class="' + cls + '" data-bf-shipid="' + ship.id +
    '" style="background-position:' + (sprite[0] * 100 / 3) + '% ' +
    (sprite[1] * 100 / 3) + '%"></span><b>' + escapeHtml(ship.name) + '</b>' +
    '<span>' + stats + '</span></button>';
}
function bfPop(el, delay) {
  if (!el || FX.reduced() || !el.animate) return;
  el.animate([{opacity: 0, transform: 'scale(.55)'},
    {opacity: 1, transform: 'scale(1.12)', offset: .6},
    {opacity: 1, transform: 'scale(1)'}],
    {duration: 450, delay: delay || 0,
     easing: 'cubic-bezier(.2,1.4,.4,1)'});
}
function bfSeatSnap(seat, dest) {
  if (!seat || !dest) return null;
  const r = seat.rect, d = dest.getBoundingClientRect();
  return {rect: {left: r.left + 6, top: r.top + 6,
    width: d.width, height: d.height}, html: dest.outerHTML};
}

// Hand->board flights: hand -> equipment list (equipment
// played), ship row -> seat (ship taken), played/defence card
// shrinks into the board centre (no discard pile is rendered),
// deck -> hand on a draw.  Count diff prev vs new board (card
// ids repeat across copies); own move + each NPC replay frame,
// never load/lobby/poll (an unchanged poll diffs to nothing).
// Only the actor's hand is rendered, so a card leaving an
// unrendered hand (boarding steal etc.) cannot fly; equipment
// gained that way flies from the seat.  A refilled ship row
// and a new pending attack pop in.
function bfIdCounts(cards) {
  const m = {};
  (cards || []).forEach(c => { if (c) m[c.id] = (m[c.id] || 0) + 1; });
  return m;
}
function bfFlights(g, snaps, seats, deckSnap) {
  const prev = BFG.prevBoard;
  if (!prev || prev.phase === 'lobby' || g.phase === 'lobby') return;
  const board = document.getElementById('bfBoard');
  (g.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    // Equipment gained flies from the hand (or the seat).
    const eqBefore = bfIdCounts(q.equipment);
    const eqSeen = {};
    (p.equipment || []).forEach(c => {
      eqSeen[c.id] = (eqSeen[c.id] || 0) + 1;
      if (eqSeen[c.id] <= (eqBefore[c.id] || 0)) return;
      const els = document.querySelectorAll(
        `[data-bf-player="${i}"] [data-bf-eq="${c.id}"]`);
      const dest = els[els.length - 1];
      if (!dest) return;
      const snap = snaps['hand:' + c.id] || bfSeatSnap(seats[i], dest);
      if (!FX.flyTo(dest, snap)) bfPop(dest);
    });
    // Ship taken flies from the ship row into the seat.
    const shipId = p.ship && p.ship.id;
    if (shipId && shipId !== (q.ship && q.ship.id)) {
      const dest = document.querySelector(`[data-bf-shipname="${i}"]`);
      const snap = snaps['ship:' + shipId] ||
        (dest && bfSeatSnap(seats[i], dest));
      if (dest && !FX.flyTo(dest, snap)) bfPop(dest);
    }
    // Cards leaving a rendered hand (played/defended/discarded),
    // other than equipment that landed above, shrink to centre.
    const handBefore = bfIdCounts(q.hand);
    const handAfter = bfIdCounts(p.hand);
    const eqGained = {};
    Object.keys(eqSeen).forEach(id => {
      eqGained[id] = Math.max(0, eqSeen[id] - (eqBefore[id] || 0));
    });
    Object.keys(handBefore).forEach(id => {
      const left = handBefore[id] - (handAfter[id] || 0) -
        (eqGained[id] || 0);
      for (let n = 0; n < left; n++) {
        const snap = snaps['hand:' + id];
        if (!snap || !board) continue;
        const dot = document.createElement('span');
        dot.style.cssText =
          'display:inline-block;width:2px;height:2px;vertical-align:middle';
        board.appendChild(dot);
        if (!FX.flyTo(dot, snap)) dot.remove();
        else setTimeout(() => dot.remove(), 700);
      }
    });
  });
  // Drawn into the rendered hand flies from the deck pill; a
  // card gained without the deck shrinking (steal) pops in.
  const actor = (g.legal || {}).actor;
  const prevActorHand = bfIdCounts(
    ((prev.players || [])[actor] || {}).hand);
  const handSeen = {};
  document.querySelectorAll('#bfHand [data-bf-cid]').forEach(el => {
    const id = el.getAttribute('data-bf-cid');
    handSeen[id] = (handSeen[id] || 0) + 1;
    if (handSeen[id] <= (prevActorHand[id] || 0)) return;
    const snap = deckSnap && g.deck_count < prev.deck_count
      ? {rect: deckSnap.rect, html: el.outerHTML} : null;
    if (!FX.flyTo(el, snap)) bfPop(el);
  });
  // Refilled ship row / new pending attack pop in.
  const rowBefore = new Set((prev.ship_row || []).map(s => s && s.id));
  (g.ship_row || []).forEach(s => {
    if (!s || rowBefore.has(s.id)) return;
    const dest = document.querySelector(
      `#bfBoard [data-bf-shipid="${s.id}"]`);
    if (dest) bfPop(dest);
  });
  if (g.pending && !prev.pending) {
    const el = document.querySelector('[data-bf-pending]');
    if (el) bfPop(el);
  }
}

function bfRender() {
  const g = BFG.board;
  if (!g) return;
  // Capture flight sources before the containers are cleared.
  const scoped = (sel, attr, prefix) => Object.fromEntries(
    Object.entries(FX.snap(sel, attr)).map(([k, v]) => [prefix + k, v]));
  Object.assign(BFG.snapMem,
    scoped('#bfHand [data-bf-cid]', 'data-bf-cid', 'hand:'),
    scoped('#bfBoard [data-bf-shipid]', 'data-bf-shipid', 'ship:'));
  const flightSnaps = BFG.snapMem;
  const flightSeats = FX.snap('[data-bf-player]', 'data-bf-player');
  const deckEl = document.querySelector('[data-bf-deck]');
  const deckSnap = deckEl ? FX.snapEl(deckEl) : null;
  const turn = document.getElementById('bfTurn');
  const players = document.getElementById('bfPlayers');
  const board = document.getElementById('bfBoard');
  const hand = document.getElementById('bfHand');
  const actions = document.getElementById('bfActions');
  const join = document.getElementById('bfJoin');
  const npc = document.getElementById('bfNpc');
  const start = document.getElementById('bfStart');
  const howto = document.getElementById('bfHowTo');
  const rematch = document.getElementById('bfRematch');
  [join, npc, start, howto, rematch].forEach(el => el.classList.add('hidden'));
  [board, hand, actions, players].forEach(el => { el.innerHTML = ''; });
  document.getElementById('bfLog').textContent = (g.log || []).join('\n');
  // Frames say the NPC is to act (a human may play its seat, so
  // can_act is true); the replay locks input until it settles.
  const canAct = g.can_act && g.me === g.actor && !BFG.replaying;
  if (!canAct || g.pending) BFG.mode = null;
  if (g.phase === 'lobby') {
    renderTableLobby(g, BFG.user_id, {turn, join, start, npc, min: 4, max: g.max_players || 8,
      title: 'Black Flag lobby', art: 'bflobby',
      intro: 'Choose a ship and keep your role secret.'});
    howto.classList.remove('hidden');
    BFG.prevBoard = g;
    return;
  }
  const names = g.players.map(p => escapeHtml(p.name) + (p.npc ? ' 🤖' : '') +
    ' <span class="bfpill">' + p.barrels + '/' + p.max_barrels + '</span>').join(' · ');
  if (BFG.replaying) {
    const actor = g.players[g.actor];
    turn.textContent = ((actor && actor.npc) ? actor.name : '🤖 NPC') +
      ' is playing… tap to skip';
  } else {
    turn.innerHTML =
      g.phase === 'game_end' ? '🏆 ' + escapeHtml((g.winner_names || []).join(', ') || 'Draw') + ' · ' + names :
      '🏴‍☠️ Turn ' + (g.turn + 1) + ' · Chest ' + g.chest + ' · Flags ±' + g.flags +
      ' · Hourglass ' + g.hourglass + (canAct ? '' : ' · ' + escapeHtml(g.players[g.actor].name) + ' to act') +
      (!g.is_player ? ' · Spectating' : '');
  }
  players.innerHTML = g.players.map((p, i) => '<div class="bfplayer' +
    (i === g.actor && g.phase !== 'lobby' ? ' bfcurrent' : '') +
    '" data-bf-player="' + i + '">' +
    '<b>' + escapeHtml(p.name) + '</b>' + (i === g.me ? ' · You' : p.npc ? ' 🤖' : '') +
    '<span class="bfrole">' + escapeHtml((p.role && p.role.name) || 'Hidden') + '</span><br>' +
    escapeHtml((p.captain && p.captain.name) || '?') + ' / ' +
    '<span data-bf-shipname="' + i + '" style="display:inline-block">' +
    escapeHtml((p.ship && p.ship.name) || 'adrift') + '</span><br>' +
    '🛡 ' + p.barrels + '/' + p.max_barrels + ' · 💰 ' + p.doubloons + ' · 🃏 ' + p.hand_count +
    ' · ⚙️ ' + p.equipment.map(c =>
      '<span data-bf-eq="' + c.id + '" style="display:inline-block">' +
      escapeHtml(c.name) + '</span>').join(', ') + '</div>').join('');
  if (g.phase === 'game_end') {
    board.innerHTML = '<div class="bflobby">🏁 ' + escapeHtml(g.end_reason || 'Game over') + '<br>' +
      'Winner: ' + escapeHtml((g.winner_names || []).join(', ') || 'nobody') + '</div>';
    if (!BFG.replaying) rematch.classList.remove('hidden');
    BFG.prevBoard = g;
    return;
  }
  const legal = g.legal || {};
  const choosingShip = canAct && legal.ships.length > 0;
  let html = '<div class="bfrow"><div class="bflabel">' +
    (choosingShip ? 'Choose your ship' : 'Ship row') + '</div>';
  html += g.ship_row.map((s, i) =>
    bfShip(s, choosingShip && legal.ships.includes(i), 'data-ship="' + i + '"')).join('');
  if (choosingShip && legal.ships.includes('deck'))
    html += '<button class="primary" data-ship="deck">Draw a random ship</button>';
  html += '<span class="bfpill" data-bf-deck="1">🃏 Deck ' + g.deck_count + '</span>';
  html += '<span class="bfpill">🚢 Fleet ' + g.ship_deck_count + '</span></div>';
  if (g.pending) {
    const target = g.players[g.pending.target];
    html += '<div class="bfpending" data-bf-pending="1">⚔️ ' + escapeHtml(g.players[g.pending.attacker].name) + ' → ' +
      escapeHtml(target.name) + ' · ' + escapeHtml(g.pending.kind) +
      (BFG.replaying ? ' · ⏳ ' + escapeHtml(target.name) + ' to choose…' : '') + '</div>';
  }
  board.innerHTML = html;
  board.querySelectorAll('[data-ship]').forEach(el => el.addEventListener('click', () => {
    if (!canAct) return;
    bfMove('ship', {choice: el.dataset.ship});
  }));
  const me = g.players[g.me];
  const handCards = g.players[legal.actor].hand;
  if (me) {
    const playable = g.pending ? legal.defend : legal.hand;
    const label = canAct && g.pending ? (playable.length ? 'Choose a defense or pass' : 'No defense available · Pass to continue') :
      me.hand.length ? 'Your hand' : 'Your hand is empty';
    hand.innerHTML = '<div class="bflabel">' + label + '</div>' +
      me.hand.map((c, i) => bfCardCell(c, canAct && playable.includes(i),
        g.pending ? 'data-defend="' + i + '"' : 'data-hand="' + i + '"')).join('');
  }
  hand.querySelectorAll('[data-hand]').forEach(el => el.addEventListener('click', () => {
    if (!canAct) return;
    const index = Number(el.dataset.hand);
    if ((g.target_cards || []).includes(handCards[index].id)) {
      BFG.mode = index;
      bfRender();
    } else {
      bfMove('play', {index: index});
    }
  }));
  hand.querySelectorAll('[data-defend]').forEach(el => el.addEventListener('click', () => {
    if (!canAct) return;
    bfMove('defend', {index: Number(el.dataset.defend)});
  }));
  const mk = (label, fn, disabled) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'primary';
    b.textContent = label;
    b.disabled = !!disabled;
    b.addEventListener('click', fn);
    return b;
  };
  if (BFG.mode !== null && handCards[BFG.mode]) {
    const hint = document.createElement('div');
    hint.className = 'move-hint';
    hint.textContent = handCards[BFG.mode].name + (legal.targets.length ? ' · Choose a target' : ' · No targets available');
    actions.appendChild(hint);
    hand.querySelector('[data-hand="' + BFG.mode + '"]').setAttribute('aria-pressed', 'true');
    legal.targets.forEach(target => actions.appendChild(mk(g.players[target].name,
      () => bfMove('play', {index: BFG.mode, target: target}), !canAct)));
    actions.appendChild(mk('↩️ Back', () => { BFG.mode = null; bfRender(); }, BFG.replaying));
  } else if (canAct) {
    if (legal.pass) {
      const hint = document.createElement('div');
      hint.className = 'move-hint';
      hint.textContent = g.players[g.pending.attacker].name + ' · ' + g.pending.kind +
        (legal.defend.length ? ' · Choose a defense or pass' : ' · No defense available');
      actions.appendChild(hint);
      actions.appendChild(mk('Pass defense', () => bfMove('pass')));
    }
    if (legal.ability) actions.appendChild(mk('🔥 Extra Shot', () => bfMove('ability'), !canAct));
    if (legal.end) actions.appendChild(mk('✅ End turn', () => bfMove('end'), !canAct));
  }
  bfFlights(g, flightSnaps, flightSeats, deckSnap);
  BFG.prevBoard = g;
}
document.getElementById('bfJoin').addEventListener('click', () => bfMove('join'));
document.getElementById('bfNpc').addEventListener('click', () => bfMove('npc'));
document.getElementById('bfStart').addEventListener('click', () => bfMove('start'));
document.getElementById('bfHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(BF_HOW_TO_PLAY_URL);
    else window.open(BF_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(BF_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('bfRematch').addEventListener('click', () => bfMove('rematch'));
bfLoad();
