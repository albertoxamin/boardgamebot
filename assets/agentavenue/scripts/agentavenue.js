const AA_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', selUp: null, discardMode: false,
  replaying: false, prevBoard: null, anim: false};
// FB-0279: tutorial Annalisa linked for the 🎥 How to play button.
const AA_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=BrNGWU092Dc';
// Row of each agent type in the BGA agents sheet (6 cols x 8 rows);
// row 6 col 1 is the card back, Mole is row 6 col 0, Sidekick row 7.
const AA_ROW = {codebreaker: 0, daredevil: 1, double: 2, enforcer: 3,
  saboteur: 4, sentinel: 5, mole: 6, sidekick: 7};
const AA_NAME = {codebreaker: 'Codebreaker', daredevil: 'Daredevil',
  double: 'Double Agent', enforcer: 'Enforcer', saboteur: 'Saboteur',
  sentinel: 'Sentinel', mole: 'Mole', sidekick: 'Sidekick'};
const AA_MOVES = {codebreaker: '0/0/✓ win', daredevil: '2/3/✕ lose',
  double: '-1/6/-1', enforcer: '1/2/3', saboteur: '-1/-1/-2',
  sentinel: '0/2/6', mole: '-3', sidekick: '4'};
// Centres of the 14 street spaces on the simple-mode board art,
// clockwise from the green home (space 0); blue home is space 7.
const AA_SPACE_POS = [
  [9.5, 50.5], [9.5, 31.5], [16, 11.5], [38.5, 8.5], [62.5, 8.5],
  [84.5, 11.5], [90.5, 31.5], [90.5, 50.5], [90.5, 69.5], [84.5, 88.5],
  [62.5, 91.5], [38.5, 91.5], [16, 88.5], [9.5, 69.5]];

function aaLog(s) {
  const e = document.getElementById('aaLog');
  if (e) e.textContent += s + '\n';
}
function aaApi(path, opts) { return window.apiJson(path, opts); }
function aaChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('agentavenue')) s = s.slice('agentavenue'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function aaOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
// Frames say the NPC is to act (a human may play its seat, so
// can_act is true); while a replay ticks through, input is locked.
function aaCanAct(b) { return !!(b.can_act && !AA_.replaying); }
function aaCan(b, id) { return !!(aaCanAct(b) && aaOption(b, id)); }

function aaCard(card, act, cls, handIdx, mark) {
  // card null = face-down back.
  const col = card ? (card.art || 0) : 1;
  const row = card ? AA_ROW[card.type] : 6;
  const click = act ? ` aa-clickable" data-aa-act="${escapeHtml(act)}` : '';
  const hand = handIdx !== undefined && handIdx !== null
    ? ` aa-clickable" data-aa-hand="${handIdx}` : '';
  const title = card
    ? `${AA_NAME[card.type]} — moves ${AA_MOVES[card.type]}`
    : 'Face-down agent';
  const key = card ? ` data-aa-card="${card.type}:${card.art || 0}"` : '';
  const mk = mark ? ` data-aa-mark="${mark}"` : '';
  return `<div class="aa-card ${cls || ''}${click}${hand}"${key}${mk} ` +
    `style="background-position:${(col / 5 * 100).toFixed(2)}% ` +
    `${(row / 7 * 100).toFixed(2)}%" title="${title}"></div>`;
}

function aaBoard(b) {
  if (b.phase === 'lobby') return '';
  let meeples = '';
  (b.players || []).forEach((p, i) => {
    const pos = AA_SPACE_POS[p.space % 14] || AA_SPACE_POS[0];
    const same = b.players.length === 2 &&
      b.players[0].space === b.players[1].space;
    const dx = same ? (i === 0 ? -14 : 14) : 0;
    meeples += `<div class="aa-meeple aa-meeple-${p.color}" ` +
      `data-aa-meeple="${i}" ` +
      `style="left:calc(${pos[0]}% + ${dx}px);top:${pos[1]}%" ` +
      `title="${escapeHtml(p.name)} — space ${p.space}"></div>`;
  });
  let html = `<div class="aa-street">${meeples}</div>`;
  // Offered pair + deck, in the middle of the table.
  html += '<div class="aa-offer">';
  if (b.offered) {
    const choose = b.step === 'choose' && aaCanAct(b);
    html += '<div class="aa-offerslot"><div class="aa-offerlabel">face up</div>' +
      aaCard(b.offered.up, choose ? 'choose_up' : '',
        choose ? 'aa-target' : '', null, 'offer-up') + '</div>';
    html += '<div class="aa-offerslot"><div class="aa-offerlabel">face down</div>' +
      aaCard(b.offered.down, choose ? 'choose_down' : '',
        choose ? 'aa-target' : '', null, 'offer-down') + '</div>';
  } else if (AA_.selUp !== null && b.is_player &&
             (b.players[b.me] || {}).hand) {
    const card = b.players[b.me].hand[AA_.selUp];
    html += '<div class="aa-offerslot"><div class="aa-offerlabel">face up</div>' +
      aaCard(card, '', 'aa-ghost') + '</div>' +
      '<div class="aa-offerslot"><div class="aa-offerlabel">face down</div>' +
      '<div class="aa-card aa-empty"></div></div>';
  }
  html += `<div class="aa-offerslot"><div class="aa-offerlabel">deck ${b.deck_count}</div>` +
    aaCard(null, '', 'aa-deck', null, 'deck') + '</div></div>';
  return html;
}

function aaPlayer(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const order = Object.keys(AA_ROW);
  const inPlay = (p.in_play || []).slice().sort(
    (x, y) => order.indexOf(x.type) - order.indexOf(y.type));
  const agents = inPlay.length
    ? '<div class="aa-agents">' +
      inPlay.map(c => aaCard(c, '', 'aa-mini')).join('') + '</div>'
    : '<div class="aa-line">No agents recruited yet</div>';
  let hand = '';
  if (me && b.phase === 'play') {
    const myTurn = aaCanAct(b) && b.step === 'play';
    hand = '<div class="aa-section">🖐 Your hand' +
      (myTurn
        ? (AA_.discardMode
          ? ' — tap a card to discard & redraw'
          : AA_.selUp === null
            ? ' — tap a card to play it FACE UP'
            : ' — now tap another card to play it FACE DOWN')
        : '') + '</div><div class="aa-hand">' +
      (p.hand || []).map((card, j) => aaCard(card, '',
        (AA_.selUp === j ? 'aa-selected' : '') +
        (myTurn ? '' : ' aa-dim'), myTurn ? j : null)).join('') +
      '</div>';
  } else {
    hand = `<div class="aa-line">🖐 Hand: ${p.hand_count} cards · ` +
      `🗑 discards left: ${p.discards_left}</div>`;
  }
  return `<div class="aa-player${b.phase === 'play' && i === b.actor ? ' aa-current' : ''}" data-aa-player="${i}">` +
    `<div class="aa-phead"><b>${b.phase === 'play' && i === b.actor ? '▶️ ' : ''}` +
    `<span class="aa-dot aa-dot-${p.color}"></span>${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    (b.phase !== 'lobby'
      ? `<span class="aa-pill">🏠 space ${p.space}</span>` +
        `<span class="aa-pill">🎯 ${p.gap} to catch</span>` : '') +
    '</div>' + agents + hand + '</div>';
}

// Meeple/card flights: the old transition:left/top on .aa-meeple
// was dead code (innerHTML rebuild - the element never persists),
// so slide via FX.flyTo FLIP: snap the meeple's previous rect
// before the rebuild, fly the clone to the new meeple element.
// Diff prev vs new board; only on own move + NPC replay frames
// (AA_.anim), never load/lobby/poll.
function aaCaptureSrc() {
  const queue = sel => {
    const m = {};
    document.querySelectorAll(sel).forEach(el => {
      const k = el.getAttribute('data-aa-card');
      const snap = FX.snapEl(el);
      if (k && snap) (m[k] = m[k] || []).push(snap);
    });
    return m;
  };
  return {meeples: FX.snap('[data-aa-meeple]', 'data-aa-meeple'),
    marks: FX.snap('[data-aa-mark]', 'data-aa-mark'),
    seats: FX.snap('[data-aa-player]', 'data-aa-player'),
    offer: queue('.aa-offer [data-aa-card]'),
    hand: queue('.aa-hand [data-aa-card]')};
}
function aaFlights(b, src) {
  const prev = AA_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  if ((prev.players || []).length !== (b.players || []).length) return;
  const take = (q, k) => (q[k] && q[k].length) ? q[k].shift() : null;
  // Meeples slide along the street.
  (b.players || []).forEach((p, i) => {
    if (p.space !== prev.players[i].space)
      FX.flyTo(document.querySelector(`[data-aa-meeple="${i}"]`),
        src.meeples[i], 700);
    // Recruited agents fly from the offered pair (the face-down
    // one reveals as it lands) into the player's agent row.
    const before = {};
    (prev.players[i].in_play || []).forEach(c => {
      const k = c.type + ':' + (c.art || 0);
      before[k] = (before[k] || 0) + 1;
    });
    const seen = {};
    (p.in_play || []).forEach(c => {
      const k = c.type + ':' + (c.art || 0);
      seen[k] = (seen[k] || 0) + 1;
      if (seen[k] <= (before[k] || 0)) return;
      const dest = document.querySelectorAll(
        `[data-aa-player="${i}"] .aa-agents [data-aa-card="${k}"]`)
        [seen[k] - 1];
      if (!dest) return;
      const snap = take(src.offer, k) || src.marks['offer-down'] ||
        src.marks.deck;
      FX.flyTo(dest, snap);
    });
  });
  // A fresh offered pair flies out: face-up from the actor's hand
  // (own move) or seat (NPC), face-down from the other hand card.
  if (!prev.offered && b.offered) {
    const up = b.offered.up;
    const upKey = up ? up.type + ':' + (up.art || 0) : null;
    const seat = src.seats[prev.actor];
    const fromSeat = dest => {
      if (!seat || !dest) return null;
      const d = dest.getBoundingClientRect();
      return {rect: {left: seat.rect.left + seat.rect.width / 2 -
        d.width / 2, top: seat.rect.top + seat.rect.height / 2 -
        d.height / 2, width: d.width, height: d.height},
        html: dest.outerHTML};
    };
    const upDest = document.querySelector('[data-aa-mark="offer-up"]');
    FX.flyTo(upDest, (upKey && take(src.hand, upKey)) ||
      fromSeat(upDest));
    const downDest = document.querySelector(
      '[data-aa-mark="offer-down"]');
    const spare = Object.values(src.hand).flat()[0];
    FX.flyTo(downDest, spare || fromSeat(downDest));
  }
}

function aaRender(force) {
  const b = AA_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + AA_.selUp + '|' +
    AA_.discardMode + '|' + AA_.replaying;
  if (!force && sig === AA_.sig) { AA_.anim = false; return; }
  AA_.sig = sig;
  const flightSrc = AA_.anim ? aaCaptureSrc() : null;
  const actorP = b.players[b.actor] || {};
  const actor = actorP.name || '';
  const npcName = actorP.npc ? actor : 'NPC';
  // Turn rides on the page title; board top is for game end only.
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🕵️ Agent Avenue' + (AA_.replaying
    ? ` — 🤖 ${npcName} is playing… tap to skip`
    : b.phase === 'play'
    ? (aaCanAct(b)
      ? (b.step === 'choose' ? ' — ▶️ recruit one'
        : ' — ▶️ your turn')
      : ` — ⏳ ${actor} to move`)
    : '');
  document.getElementById('aaTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="aa-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b></div>'
      : '';
  document.getElementById('aaMain').innerHTML = aaBoard(b);
  document.getElementById('aaPlayers').innerHTML =
    (b.players || []).map((p, i) => aaPlayer(b, p, i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/2 players). Simple mode: catch your neighbour, 3 Codebreakers ' +
      'win, 3 Daredevils lose.</p>';
  } else if (b.phase === 'game_end') {
    html = '';  // result banner is at the top (aaTurn)
  } else if (AA_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!aaCanAct(b)) {
    html = '<p>Waiting for the other spy…</p>';
  } else if (b.step === 'choose') {
    html = '<p class="aa-hint">Tap the face-up or the face-down card ' +
      'above to recruit it — your opponent gets the other one, then ' +
      'both meeples move.</p>';
  } else {
    const me = b.players[b.me] || {};
    if (me.discards_left > 0 && b.deck_count > 0) {
      html = `<button class="aa-actbtn${AA_.discardMode ? ' aa-mode-on' : ''}" ` +
        `data-aa-mode="discard">🗑 Discard & redraw ` +
        `(${me.discards_left} left)</button>`;
    }
    html += '<p class="aa-hint">' +
      (AA_.discardMode
        ? 'Tap a hand card to discard it face down and draw a new one.'
        : AA_.selUp === null
          ? 'Tap a hand card to play it face up, then another to play ' +
            'it face down (different names). Your opponent recruits ' +
            'one, you get the other.'
          : 'Face-up card chosen — tap a second card (different name) ' +
            'to play it face down, or tap the chosen card to undo.') +
      '</p>';
  }
  document.getElementById('aaActions').innerHTML = html;
  const log = document.getElementById('aaLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('aaJoin'); else hide('aaJoin');
  if (lobby && b.is_player && (b.players || []).length < 2) show('aaNpc');
  else hide('aaNpc');
  if (lobby && b.is_player) show('aaStart'); else hide('aaStart');
  if (b.phase === 'game_end' && !AA_.replaying) show('aaRematch');
  else hide('aaRematch');
  if (lobby) show('aaHowTo'); else hide('aaHowTo');
  if (flightSrc) aaFlights(b, flightSrc);
  AA_.prevBoard = b;
  AA_.anim = false;
}

async function aaMove(action, extra) {
  if (AA_.pending || AA_.replaying) return; // locked while NPC ticks
  AA_.pending = true;
  const body = Object.assign({chat_id: AA_.chat_id, action: action,
    init_data: AA_.init}, extra || {});
  let r;
  try {
    r = await aaApi('/api/agentavenue/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { AA_.pending = false; aaLog('⛔ move failed'); return; }
  AA_.pending = false;
  if (r.error) aaLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    aaReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) {
    AA_.anim = true; AA_.board = r.game || r.board; aaRender();
  }
  else aaRefresh();
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC decisions (recruit, then its own pair: 3-4 frames at the flat
// 700ms tick); AA_.replaying locks input and suppresses the poll.
// The board log is part of each frame, so it narrates as it ticks.
function aaReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { AA_.board = b; },
    render: () => { AA_.anim = true; aaRender(); },
    onStart: () => { AA_.replaying = true; AA_.selUp = null;
      AA_.discardMode = false; },
    onDone: () => { AA_.replaying = false; }});
}
async function aaRefresh() {
  if (!AA_.chat_id || AA_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(AA_.chat_id) +
    '&init_data=' + encodeURIComponent(AA_.init);
  let r;
  try { r = await aaApi('/api/agentavenue/game' + q); }
  catch (e) { aaLoadError(); return; }
  if (r.game) {
    AA_.board = r.game;
    try { aaRender(); }
    catch (e) { AA_.sig = ''; aaLoadError(); }
  } else aaLoadError();
}
function aaSchedule() {
  if (AA_.retry) clearTimeout(AA_.retry);
  AA_.retry = setTimeout(aaLoad, window.retryMs(AA_));
}
// Never-blank loader (caricamento hardening, Solstis FB-0355
// pattern): any load failure shows a message and retries,
// instead of leaving an empty Mini App panel.
function aaLoadError() {
  if (!AA_.board) {
    document.getElementById('aaTurn').textContent =
      '🕵️ Agent Avenue — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  aaSchedule();
}
async function aaSelect(chat_id) {
  if (!chat_id) return;
  AA_.chat_id = chat_id;
  if (AA_.timer) clearInterval(AA_.timer);
  AA_.timer = setInterval(aaRefresh, 3000);
  await aaRefresh();
}
async function aaLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('agentavenue') &&
      document.getElementById('agentavenue').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away.
  document.getElementById('agentavenue').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'agentavenue'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('aaTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  AA_.init = tg.init;
  if (!AA_.board) {
    document.getElementById('aaTurn').textContent =
      '🕵️ Agent Avenue — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = aaChatId(tg.start) || aaChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || aaChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await aaApi('/api/agentavenue/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
  if (pick) await aaSelect(pick.chat_id || pref);
  else if (pref) {
    const spec = await aaApi('/api/agentavenue/game?chat_id=' +
      encodeURIComponent(pref) + '&init_data=' +
      encodeURIComponent(tg.init));
    if (spec.ok) await aaSelect(pref);
    else {
      const cr = await aaApi('/api/agentavenue/create', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await aaSelect(cr.game.chat_id || pref);
      else aaLoadError();
    }
  } else if (mineFailed) aaLoadError();
  else document.getElementById('aaTurn').textContent =
    'Send /agentavenue in a chat to start.';
  } catch (e) { aaLoadError(); }
}
function aaHandTap(j) {
  const b = AA_.board;
  if (!b || !aaCanAct(b) || b.step !== 'play') return;
  if (AA_.discardMode) {
    AA_.discardMode = false;
    AA_.selUp = null;
    aaMove('act', {choice: 'discard' + j});
    return;
  }
  if (AA_.selUp === null) {
    AA_.selUp = j;
    aaRender(true);
    return;
  }
  if (AA_.selUp === j) {
    AA_.selUp = null;
    aaRender(true);
    return;
  }
  const hand = (b.players[b.me] || {}).hand || [];
  if (hand[AA_.selUp] && hand[j] &&
      hand[AA_.selUp].type === hand[j].type &&
      new Set(hand.map(c => c.type)).size > 1) {
    aaLog('⛔ The 2 cards must have different names.');
    return;
  }
  const choice = 'play' + AA_.selUp + '_' + j;
  AA_.selUp = null;
  aaMove('act', {choice: choice});
}
function aaWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('aaJoin', () => aaMove('join'));
  on('aaNpc', () => aaMove('join_npc'));
  on('aaStart', () => aaMove('start'));
  on('aaRematch', () => aaMove('rematch'));
  on('aaHowTo', () => {
    try {
      if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
        Telegram.WebApp.openLink(AA_HOW_TO_PLAY_URL);
      else window.open(AA_HOW_TO_PLAY_URL, '_blank');
    } catch (e) { window.open(AA_HOW_TO_PLAY_URL, '_blank'); }
  });
  ['aaMain', 'aaPlayers', 'aaActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const mode = ev.target.closest('[data-aa-mode]');
      if (mode) {
        AA_.discardMode = !AA_.discardMode;
        AA_.selUp = null;
        aaRender(true);
        return;
      }
      const hand = ev.target.closest('[data-aa-hand]');
      if (hand) { aaHandTap(parseInt(hand.dataset.aaHand, 10)); return; }
      const target = ev.target.closest('[data-aa-act]');
      if (target) aaMove('act', {choice: target.dataset.aaAct});
    });
  });
}
aaWire();
aaLoad();
