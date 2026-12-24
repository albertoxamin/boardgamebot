const PS_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null};
// NPC replay ticks: one NPC turn is 3-4 frames (veggie pick, draft,
// flip/end), back-to-back NPCs more. Cap the whole replay at this
// budget - the shared stepper shrinks the per-frame tick to fit
// (floor 300ms), keeping every action visible.
const PS_REPLAY_MAX_MS = 7000;
// FB-0307: AEG rulebook saved in assets.
// FB-0316: tutorial Annalisa linked for the 🎥 How to play button.
const PS_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=yi3wODxl8RM';
const PS_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/pointsalad/rulebook.pdf';
// BGA order: cabbage, carrot, lettuce, onion, pepper, tomato. The
// icon sheet has the points star first, then the six veggies.
const PS_VEGGIES = ['cabbage', 'carrot', 'lettuce', 'onion', 'pepper',
  'tomato'];
const PS_VEG_LABEL = {cabbage: 'Cabbage', carrot: 'Carrot',
  lettuce: 'Lettuce', onion: 'Onion', pepper: 'Pepper',
  tomato: 'Tomato'};

function psLog(s) {
  const e = document.getElementById('psLog');
  if (e) e.textContent += s + '\n';
}
function psApi(path, opts) { return window.apiJson(path, opts); }
function psChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('pointsalad')) s = s.slice('pointsalad'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function psOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
// Frames say the NPC is to act (a human may play its seat, so
// can_act is true); while a replay ticks through, input is locked.
function psCanAct(b) { return !!(b.can_act && !PS_.replaying); }
function psCan(b, id) { return !!(psCanAct(b) && psOption(b, id)); }
function psIcon(veg) {
  const idx = PS_VEGGIES.indexOf(veg) + 1;
  return `<span class="ps-icon" title="${PS_VEG_LABEL[veg] || veg}" ` +
    `style="background-position:${(idx / 6 * 100).toFixed(2)}% 0"></span>`;
}
// Scoring face content, mirroring BGA's cards.ts renderers: icons
// and numbers on the plate, no prose where a symbol will do.
function psScoreHtml(card) {
  const p = card.params || [];
  const icon = psIcon;
  switch (card.kind) {
    case 'missing':
      return '<div class="ps-score"><span>5 /</span>' +
        '<span>Missing veggie type</span></div>';
    case 'any_triplet':
      return '<div class="ps-score"><span>5 /</span>' +
        '<span>Veggie type with at least 3</span></div>';
    case 'any_pair':
      return '<div class="ps-score"><span>3 /</span>' +
        '<span>Veggie type with at least 2</span></div>';
    case 'lowest_total':
      return '<div class="ps-score"><span>Lowest veggie ' +
        'total = 7</span></div>';
    case 'highest_total':
      return '<div class="ps-score"><span>Most total ' +
        'veggies = 10</span></div>';
    case 'complete_set':
      return '<div class="ps-score"><span class="ps-icons">' +
        icon('tomato') + icon('lettuce') + icon('carrot') + '</span>' +
        '<span>12 / Complete set</span>' +
        '<span class="ps-icons">' + icon('cabbage') + icon('pepper') +
        icon('onion') + '</span></div>';
    case 'even_odd':
      return '<div class="ps-score"><span class="ps-icons">' +
        icon(p[0]) + '</span><span>Even total = 7</span>' +
        '<span>Odd total = 3</span></div>';
    case 'most':
      return '<div class="ps-score"><span>Most ' + icon(p[0]) +
        ' = 10</span></div>';
    case 'least':
      return '<div class="ps-score"><span>Fewest ' + icon(p[0]) +
        ' = 7</span></div>';
    case 'per':
      return '<div class="ps-score">' + (p[0] || []).map(pair =>
        `<span>${pair[1] > 0 && pair !== p[0][0] ? '+' : ''}` +
        `${pair[1]} / ${icon(pair[0])}</span>`).join('') + '</div>';
    case 'pair':
      return '<div class="ps-score"><span class="ps-icons">' +
        (p[0] || []).map(icon).join('<span class="ps-plus">+</span>') +
        '</span><span>= 5</span></div>';
    case 'triplet':
      return '<div class="ps-score"><span class="ps-icons">' +
        (p[0] || []).map(icon).join('<span class="ps-plus">+</span>') +
        '</span><span>= 8</span></div>';
    default:
      return `<div class="ps-score"><span>${escapeHtml(card.label || '')}</span></div>`;
  }
}
// One card, point side up (plate + scoring) or veggie side up (the
// BGA strips carry one row per veggie).
function psCard(b, cid, side, act, cls, badge, attr) {
  const card = (b.cards || {})[String(cid)] || {};
  const vegIdx = Math.max(0, PS_VEGGIES.indexOf(card.veggie));
  const click = act ? ` ps-clickable" data-ps-act="${escapeHtml(act)}` : '';
  const title = side === 'point'
    ? (card.label || 'Point card') +
      ` (flip side: ${PS_VEG_LABEL[card.veggie] || ''})`
    : (PS_VEG_LABEL[card.veggie] || 'Veggie');
  return `<div class="ps-card ps-${side} ${cls || ''}${click}" ` +
    (attr ? attr + ' ' : '') +
    `style="background-position:0 ${(vegIdx / 5 * 100).toFixed(2)}%" ` +
    `title="${escapeHtml(title)}">` +
    (side === 'point' ? psScoreHtml(card)
      : `<span class="ps-vegname">${PS_VEG_LABEL[card.veggie] || ''}</span>`) +
    (badge ? `<span class="ps-badge">${escapeHtml(badge)}</span>` : '') +
    '</div>';
}

function psBoard(b) {
  if (b.phase === 'lobby' || b.phase === 'game_end') return '';
  const picked = (b.picked || []).map(s => s.join('_'));
  let html = '<div class="ps-market">';
  for (let col = 0; col < 3; col++) {
    html += '<div class="ps-column">';
    const pile = (b.piles || [])[col] || {};
    if (pile.top !== null && pile.top !== undefined) {
      const act = psCan(b, 'point' + col) ? 'point' + col : '';
      html += psCard(b, pile.top, 'point', act,
        act ? 'ps-target' : '', String(pile.count),
        `data-ps-cid="${pile.top}" data-ps-pile="${col}"`);
    } else {
      html += '<div class="ps-card ps-empty"></div>';
    }
    for (let row = 0; row < 2; row++) {
      const cid = ((b.market || [])[col] || [])[row];
      if (cid === null || cid === undefined) {
        html += '<div class="ps-card ps-empty"></div>';
        continue;
      }
      const id = `veg${col}_${row}`;
      const act = psCan(b, id) ? id : '';
      const sel = picked.includes(`${col}_${row}`);
      html += psCard(b, cid, 'veggie', act,
        (act ? 'ps-target' : '') + (sel ? ' ps-selected' : ''), '',
        `data-ps-cid="${cid}"`);
    }
    html += '</div>';
  }
  html += '</div>';
  return html;
}

function psPlayer(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="ps-player${actor ? ' ps-current' : ''}"` +
    ` data-ps-player="${i}">`;
  html += `<div class="ps-phead"><b>${actor ? '▶️ ' : ''}` +
    `${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="ps-pill">⭐ ${p.score}</span>` +
    (b.starter === i ? '<span class="ps-pill">🏁 starter</span>' : '') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  // Veggie stacks by type, with counts.
  const counts = p.counts || {};
  html += '<div class="ps-veggies">' + PS_VEGGIES
    .filter(veg => counts[veg])
    .map(veg => {
      const cid = (p.veggies || []).find(id =>
        ((b.cards || {})[String(id)] || {}).veggie === veg);
      return psCard(b, cid, 'veggie', '', 'ps-card-sm',
        '×' + counts[veg], `data-ps-stack="${i}:${veg}"`);
    }).join('') +
    ((p.veggies || []).length ? '' : '<span class="ps-none">no veggies yet</span>') +
    '</div>';
  // Point cards; in the flip step the actor's own cards are the
  // tap targets that flip them into veggies.
  if ((p.points || []).length) {
    html += '<div class="ps-points">' + p.points.map(cid => {
      const id = 'flip' + cid;
      const act = actor && b.step === 'flip' && psCan(b, id) ? id : '';
      const pts = (p.card_scores || {})[String(cid)];
      return psCard(b, cid, 'point', act,
        'ps-card-sm' + (act ? ' ps-target' : ''),
        pts === undefined ? '' : String(pts),
        `data-ps-cid="${cid}"`);
    }).join('') + '</div>';
  }
  html += '</div>';
  return html;
}

// Hand->board flights: zone diff prev vs new board.  Drafted
// point/veggie cards fly market -> the player's points/veggie
// stack, a flipped point card flies points -> veggie stack, and
// market refills fly from their pile (the refill card itself was
// face-down in the pile, so the clone wears the veggie face).
// A newly revealed pile top has no source: it pops in.  Never on
// load/lobby or an unchanged poll (sig guard + zone diff).
function psZones(b) {
  const z = {};
  (b.piles || []).forEach((pile, col) => {
    if (pile.top !== null && pile.top !== undefined)
      z[pile.top] = 'pile:' + col;
  });
  (b.market || []).forEach((column, col) =>
    (column || []).forEach((cid, row) => {
      if (cid !== null && cid !== undefined)
        z[cid] = 'market:' + col + ':' + row;
    }));
  (b.players || []).forEach((p, i) => {
    (p.points || []).forEach(cid => { z[cid] = 'points:' + i; });
    (p.veggies || []).forEach(cid => { z[cid] = 'veggies:' + i; });
  });
  return z;
}
function psFlights(b, snaps, piles, seats) {
  const prev = PS_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby'
      || (prev.players || []).length !== (b.players || []).length)
    return;
  const before = psZones(prev), after = psZones(b);
  Object.entries(after).forEach(([cid, zone]) => {
    const was = before[cid];
    if (was === zone) return;
    const kind = zone.split(':')[0];
    let dest = null;
    if (kind === 'veggies') {
      const veg = ((b.cards || {})[cid] || {}).veggie;
      dest = document.querySelector(
        `[data-ps-stack="${zone.split(':')[1]}:${veg}"]`);
    } else {
      dest = document.querySelector(`[data-ps-cid="${cid}"]`);
    }
    if (!dest) return;
    if (kind === 'pile') {  // newly revealed top: pop in
      dest.classList.add('ps-pop');
      return;
    }
    let snap = snaps[cid];
    if (!snap && kind === 'market') {
      const pile = piles[zone.split(':')[1]];
      if (pile) snap = {rect: pile.rect, html: dest.outerHTML};
    }
    if (!snap && (kind === 'points' || kind === 'veggies')) {
      const seat = seats[zone.split(':')[1]];
      if (seat) snap = {rect: seat.rect, html: dest.outerHTML};
    }
    if (snap) FX.flyTo(dest, snap);
    else dest.classList.add('ps-pop');
  });
}

function psRender() {
  const b = PS_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + PS_.replaying;
  if (sig === PS_.sig) return;
  PS_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  const flightSnaps = FX.snap('[data-ps-cid]', 'data-ps-cid');
  const flightPiles = FX.snap('[data-ps-pile]', 'data-ps-pile');
  const flightSeats = FX.snap('[data-ps-player]', 'data-ps-player');
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  // Turn rides on the page title; board top is for game end only.
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🥗 Point Salad' +
    (PS_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (psCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('psTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="ps-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="ps-end-line">${escapeHtml(pl.name)}: ` +
          `⭐ ${pl.score}</div>`).join('') + '</div>'
      : '';
  document.getElementById('psMain').innerHTML = psBoard(b);
  document.getElementById('psPlayers').innerHTML =
    (b.players || []).map((p, i) => psPlayer(b, p, i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 6) + ' players, 2-6).</p>';
  } else if (b.phase === 'game_end') {
    html = '';  // result banner is at the top (psTurn)
  } else if (PS_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!psCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else if (b.step === 'draft') {
    html = '<p class="ps-hint">' + ((b.picked || []).length
      ? 'Tap a second veggie — or tap the picked one to put it back.'
      : 'Tap a point card, or tap two veggies in the market.') +
      ` <span class="ps-left">${b.remaining} cards left</span></p>`;
  } else if (b.step === 'flip') {
    html = '<p class="ps-hint">You may flip one of your point ' +
      'cards into its veggie — tap it — or keep them all.</p>';
    if (psCan(b, 'endturn'))
      html += '<button class="ps-actbtn" data-ps-act="endturn">' +
        '✅ Keep point cards — end turn</button>';
  }
  document.getElementById('psActions').innerHTML = html;
  const log = document.getElementById('psLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('psJoin'); else hide('psJoin');
  if (lobby && b.is_player) show('psNpc'); else hide('psNpc');
  if (lobby && b.is_player) show('psStart'); else hide('psStart');
  if (b.phase === 'game_end' && !PS_.replaying)
    show('psRematch');
  else hide('psRematch');
  show('psHowTo');
  show('psRulebook');
  psFlights(b, flightSnaps, flightPiles, flightSeats);
  PS_.prevBoard = b;
}

async function psMove(action, extra) {
  if (PS_.pending || PS_.replaying) return; // locked while NPC ticks
  PS_.pending = true;
  const body = Object.assign({chat_id: PS_.chat_id, action: action,
    init_data: PS_.init}, extra || {});
  let r;
  try {
    r = await psApi('/api/pointsalad/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { PS_.pending = false; psLog('⛔ move failed'); return; }
  PS_.pending = false;
  if (r.error) psLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    psReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { PS_.board = r.game || r.board; psRender(); }
  else psRefresh();
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turns; PS_.replaying locks input and suppresses the poll.
function psReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { PS_.board = b; },
    render: psRender,
    maxTotalMs: PS_REPLAY_MAX_MS,
    onStart: () => { PS_.replaying = true; },
    onDone: () => { PS_.replaying = false; }});
}
async function psRefresh() {
  if (!PS_.chat_id || PS_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(PS_.chat_id) +
    '&init_data=' + encodeURIComponent(PS_.init);
  let r;
  try { r = await psApi('/api/pointsalad/game' + q); }
  catch (e) { psLoadError(); return; }
  if (r.game) {
    PS_.board = r.game;
    try { psRender(); } catch (e) { psLoadError(); }
  } else psLoadError();
}
function psSchedule() {
  if (PS_.retry) clearTimeout(PS_.retry);
  PS_.retry = setTimeout(psLoad, window.retryMs(PS_));
}
// Never-blank loader (Solstis FB-0355 pattern): any load failure
// shows a message and retries, instead of an empty Mini App.
function psLoadError() {
  if (!PS_.board) {
    document.getElementById('psTurn').textContent =
      '🥗 Point Salad — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  psSchedule();
}
async function psSelect(chat_id) {
  if (!chat_id) return;
  PS_.chat_id = chat_id;
  if (PS_.timer) clearInterval(PS_.timer);
  PS_.timer = setInterval(psRefresh, 3000);
  await psRefresh();
}
async function psLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('pointsalad') &&
      document.getElementById('pointsalad').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away -- a slow or
  // hanging first request must not leave a blank panel.
  document.getElementById('pointsalad').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'pointsalad'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('psTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  PS_.init = tg.init;
  if (!PS_.board) {
    document.getElementById('psTurn').textContent =
      '🥗 Point Salad — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = psChatId(tg.start) || psChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || psChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await psApi('/api/pointsalad/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await psSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await psApi('/api/pointsalad/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await psSelect(pref);
      else {
        const cr = await psApi('/api/pointsalad/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await psSelect(cr.game.chat_id || pref);
        else psLoadError();
      }
    } else document.getElementById('psTurn').textContent =
      'Send /pointsalad in a chat to start.';
  } catch (e) { psLoadError(); }
}
function psOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function psWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('psJoin', () => psMove('join'));
  on('psNpc', () => psMove('join_npc'));
  on('psStart', () => psMove('start'));
  on('psRematch', () => psMove('rematch'));
  on('psHowTo', () => psOpen(PS_HOW_TO_PLAY_URL));
  on('psRulebook', () => psOpen(PS_RULEBOOK_URL));
  ['psMain', 'psPlayers', 'psActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-ps-act]');
      if (target) psMove('act', {choice: target.dataset.psAct});
    });
  });
}
psWire();
psLoad();
