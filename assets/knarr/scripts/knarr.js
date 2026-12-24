const KN_ = {chat_id: null, init: '', board: null, timer: null, pending: false, retry: null, sig: '', replaying: false, prevBoard: null, snapMem: {}};
// NPC replay ticks: one NPC turn is ~4 frames (flat 700ms ticks),
// but back-to-back NPCs in a 4-player game run to ~10. Cap the
// whole replay at this budget - the shared stepper shrinks the
// per-frame tick to fit (floor 300ms), keeping every action
// visible. Tune here.
const KN_REPLAY_MAX_MS = 5600;
// FB-0277: tutorial Annalisa linked for the 🎥 How to play button.
const KN_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=vTdIdRR_vm0';
const KN_COLORS = {1: 'red', 2: 'yellow', 3: 'green', 4: 'blue', 5: 'purple'};
const KN_GAINS = {1: 'vp', 2: 'bracelet', 3: 'recruit', 4: 'reputation'};
const KN_GAIN_LABEL = {vp: '1 VP', bracelet: 'bracelet', recruit: 'recruit',
  reputation: 'reputation', draw: 'blind Viking'};

function knLog(s) {
  const e = document.getElementById('knLog');
  if (e) e.textContent += s + '\n';
}
function knApi(path, opts) { return window.apiJson(path, opts); }
function knChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('knarr')) s = s.slice('knarr'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function knOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
// Frames say the NPC is to act (a human may play its seat, so
// can_act is true); while a replay ticks through, input is locked.
function knCanAct(b) { return !!(b.can_act && !KN_.replaying); }
function knCan(b, id) { return !!(knCanAct(b) && knOption(b, id)); }

function knCard(card, act, cls) {
  if (!card) return '<div class="kn-card kn-empty"></div>';
  const idx = (card.color - 1) * 4 + card.gain;
  const click = act ? ` kn-clickable" data-kn-act="${escapeHtml(act)}` : '';
  return `<div class="kn-card ${cls || ''}${click}" data-kn-card="${card.color}_${card.gain}" ` +
    `style="background-position:${(idx / 20 * 100).toFixed(2)}% 0" ` +
    `title="${knCardDesc(card)}"></div>`;
}
// FB-0280: short description shown under each card (colour + the asset
// its icon gives when its column is recruited), mirroring the spots
// tiledesc / fellowship card-description pattern.
function knCardDesc(card) {
  if (!card) return 'empty';
  const color = KN_COLORS[card.color];
  return color.charAt(0).toUpperCase() + color.slice(1) +
    ' Viking — ' + KN_GAIN_LABEL[KN_GAINS[card.gain]];
}
function knCardWithDesc(card, act, cls) {
  return '<div class="kn-cardwrap">' + knCard(card, act, cls) +
    `<div class="kn-carddesc">${escapeHtml(knCardDesc(card))}</div></div>`;
}
// Crew cards overlap, so a description between them would break the
// column: list every card's asset, top to bottom, under the column.
function knCrewDesc(cards) {
  if (!cards.length) return '';
  const assets = cards.map(c => KN_GAIN_LABEL[KN_GAINS[c.gain]]).join(' + ');
  return `<div class="kn-carddesc kn-crewdesc" title="Column assets, top to bottom">${escapeHtml(assets)}</div>`;
}
function knCostWords(d) {
  const cost = d.cost || [];
  if (cost[0] === 'diff') return cost.length + ' different colours';
  if (cost[0] === 'same') return cost.length + ' same colour';
  return cost.map(c => KN_COLORS[c]).join(' + ');
}
function knTradeLabel(d) {
  return (d.trade || []).map(a => a ? KN_GAIN_LABEL[a] : '–').join(' / ');
}
function knDest(b, destId, act, cls) {
  const d = (b.destinations || {})[String(destId)];
  if (!d) return '';
  const row = d.type === 1 ? d.id : d.id - 20;
  const click = act ? ` kn-clickable" data-kn-act="${escapeHtml(act)}` : '';
  const cost = knCostLabel(d);
  const gain = knAssetsLabel(d.gain) || '—';
  const type = d.type === 1 ? 'Trading Lands' : 'Lands of Influence';
  const desc = `${type} — cost ${knCostWords(d)}, gain ${gain}, ` +
    `trade ${knTradeLabel(d)}`;
  return `<div class="kn-destwrap" data-kn-dest="${d.id}"><div class="kn-dest ${cls || ''}${click}" ` +
    `style="background-position:${d.type === 1 ? 0 : 100}% ${(row / 20 * 100).toFixed(2)}%" ` +
    `title="#${d.id}: ${desc}"></div>` +
    `<div class="kn-destlabel">#${d.id} ${cost} → ${gain}</div>` +
    `<div class="kn-carddesc">${escapeHtml(desc)}</div></div>`;
}
function knCostLabel(d) {
  const cost = d.cost || [];
  if (cost[0] === 'diff') return cost.length + ' different';
  if (cost[0] === 'same') return cost.length + ' same';
  return cost.map(c => `<span class="kn-color" style="background-position:${(c - 1) / 4 * 100}% 0" title="${KN_COLORS[c]}"></span>`).join('');
}
function knAssetsLabel(assets) {
  const parts = [];
  ['vp', 'bracelet', 'recruit', 'reputation', 'draw'].forEach(a => {
    const n = (assets || []).filter(x => x === a).length;
    if (n) parts.push(a === 'vp' && n > 1 ? n + ' VP'
      : KN_GAIN_LABEL[a] + (n > 1 ? ' ×' + n : ''));
  });
  return parts.join(', ');
}
function knIcon(asset) {
  const idx = {vp: 0, reputation: 1, bracelet: 2, recruit: 3, draw: 4}[asset];
  if (idx === undefined) return '';
  return `<span class="kn-icon" style="background-position:${idx / 8 * 100}% 0" title="${KN_GAIN_LABEL[asset]}"></span>`;
}

function knMain(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="kn-section">⛵ Trading Lands (A)</div><div class="kn-dests">';
  html += (b.dest_faceup['1'] || []).map(id =>
    knDest(b, id, knCan(b, 'explore' + id) ? 'explore' + id : '',
      knOption(b, 'explore' + id) ? '' : 'kn-dim')).join('');
  html += '</div><div class="kn-section">🏰 Lands of Influence (B)</div><div class="kn-dests">';
  html += (b.dest_faceup['2'] || []).map(id =>
    knDest(b, id, knCan(b, 'explore' + id) ? 'explore' + id : '',
      knOption(b, 'explore' + id) ? '' : 'kn-dim')).join('');
  html += '</div>';
  html += `<div class="kn-section">🧑 Board Vikings (deck ${b.deck_count})` +
    (b.step === 'recruit_pick' && knCanAct(b)
      ? ` — tap the Viking to take into hand (the ${KN_COLORS[b.recruit_color]} space is free, others cost 1 recruit)` : '') +
    '</div><div class="kn-boardrow">';
  html += (b.board || []).map((card, slot) =>
    `<div class="kn-slot"><div class="kn-slotlabel" style="background-position:${slot / 4 * 100}% 0"></div>` +
    knCardWithDesc(card, knCan(b, 'pick' + slot) ? 'pick' + slot : '',
      b.step === 'recruit_pick' && slot + 1 === b.recruit_color ? 'kn-target' : '') +
    '</div>').join('');
  html += '</div>';
  if (b.step === 'explore_pay' && b.pay) {
    const d = b.destinations[String(b.pay.dest)];
    html += KN_.replaying
      ? `<div class="kn-paybar">⛵ ${escapeHtml((b.players[b.current] || {}).name || 'NPC')} ` +
        `is paying for destination #${b.pay.dest} (cost ${knCostLabel(d)}), ` +
        `recruit tokens used: ${b.pay.recruits}.</div>`
      : `<div class="kn-paybar">⛵ Paying for destination #${b.pay.dest} ` +
        `(cost ${knCostLabel(d)}): tap your crew Vikings to select/deselect, ` +
        `recruit tokens used: ${b.pay.recruits}. Then confirm below.</div>`;
  }
  return html;
}

function knPlayer(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const selected = {};
  if (b.pay) (b.pay.selected || []).forEach(s => { selected[s[0] + '_' + s[1]] = true; });
  let crew = '<div class="kn-crew">';
  for (let color = 1; color <= 5; color++) {
    const cards = (p.crew || {})[String(color)] || [];
    crew += `<div class="kn-column" data-kn-col="${color}"><div class="kn-slotlabel" style="background-position:${(color - 1) / 4 * 100}% 0"></div>`;
    if (!cards.length) crew += '<div class="kn-card kn-empty kn-mini"></div>';
    crew += cards.map((card, j) => {
      const act = (me && b.step === 'explore_pay' && knCan(b, `pay${color}_${j}`))
        ? `pay${color}_${j}` : '';
      const cls = 'kn-mini' + (j ? ' kn-overlap' : '') +
        (selected[color + '_' + j] ? ' kn-selected' : '');
      return knCard(card, act, cls);
    }).join('');
    crew += knCrewDesc(cards) + '</div>';
  }
  crew += '</div>';
  const dests = (p.destinations || []).length
    ? '<div class="kn-owned">' + p.destinations.map(id => knDest(b, id, '', 'kn-destmini')).join('') + '</div>'
    : '';
  const hand = me && (p.hand || []).length
    ? '<div class="kn-section">🖐 Your hand — tap a Viking to recruit it</div><div class="kn-hand">' +
      p.hand.map((card, j) => knCardWithDesc(card, knCan(b, 'recruit' + j) ? 'recruit' + j : '')).join('') + '</div>'
    : `<div class="kn-line">🖐 Hand: ${p.hand_count} card${p.hand_count === 1 ? '' : 's'}</div>`;
  return `<div class="kn-player${b.phase === 'play' && i === b.current ? ' kn-current' : ''}" data-kn-player="${i}">` +
    `<div class="kn-phead"><b>${b.phase === 'play' && i === b.current ? '▶️ ' : ''}${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="kn-pill">${knIcon('vp')} ${p.score} VP</span>` +
    `<span class="kn-pill">${knIcon('reputation')} rep ${p.reputation} (+${p.reputation_vp}/turn)</span>` +
    `<span class="kn-pill">${knIcon('recruit')} ${p.recruits}</span>` +
    `<span class="kn-pill">${knIcon('bracelet')} ${p.bracelets}</span></div>` +
    dests +
    `<div class="kn-boat" style="background-position:0 ${(p.boat / 3 * 100).toFixed(2)}%" title="Ship — trade columns: –, recruit, –"></div>` +
    crew + hand + '</div>';
}

function knPop(el, delay) {
  if (!el || FX.reduced() || !el.animate) return;
  el.animate([{opacity: 0, transform: 'scale(.55)'},
    {opacity: 1, transform: 'scale(1.12)', offset: .6},
    {opacity: 1, transform: 'scale(1)'}],
    {duration: 450, delay: delay || 0,
     easing: 'cubic-bezier(.2,1.4,.4,1)'});
}
function knSeatSnap(seat, dest) {
  if (!seat || !dest) return null;
  const r = seat.rect, d = dest.getBoundingClientRect();
  return {rect: {left: r.left + 6, top: r.top + 6,
    width: d.width, height: d.height}, html: dest.outerHTML};
}

// Hand->board flights.  Viking cards have no id (colour+gain,
// duplicates exist), so this diffs counts per zone instead of
// tracking individual cards: hand -> crew column (recruit),
// board row -> hand (recruit pick), face-up destination ->
// owned row (explore), crew paid away shrinks into the seat
// head (no discard pile is rendered), a refilled board slot
// pops in.  Own move + each NPC replay frame; never
// load/lobby/poll (an unchanged poll diffs to nothing).  An
// NPC's hand is not rendered, so NPC recruits fly from their
// seat; a blind Viking into the crew does the same.
function knKey(c) { return c ? c.color + '_' + c.gain : ''; }
function knCounts(cards) {
  const m = {};
  (cards || []).forEach(c => { const k = knKey(c); m[k] = (m[k] || 0) + 1; });
  return m;
}
function knFlights(b, snaps, seats) {
  const prev = KN_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const me = b.me || 0;
  const prevMe = (prev.players || [])[me] || {};
  const myHandBefore = knCounts(prevMe.hand);
  const myHandAfter = knCounts(((b.players || [])[me] || {}).hand);
  const boardBefore = knCounts(prev.board);
  (b.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    // Crew columns: appended cards are the new recruits.
    for (let color = 1; color <= 5; color++) {
      const oldCol = (q.crew || {})[String(color)] || [];
      const newCol = (p.crew || {})[String(color)] || [];
      const els = document.querySelectorAll(
        `[data-kn-player="${i}"] [data-kn-col="${color}"] .kn-card`);
      for (let j = oldCol.length; j < newCol.length; j++) {
        const dest = els[j];
        if (!dest) continue;
        const key = knKey(newCol[j]);
        let snap = null;
        if (i === me && (myHandBefore[key] || 0) > (myHandAfter[key] || 0))
          snap = snaps['hand:' + key];
        if (!snap) snap = knSeatSnap(seats[i], dest);
        if (!FX.flyTo(dest, snap)) knPop(dest);
      }
      // Paid away for a destination: shrink into the seat head.
      const gone = knCounts(oldCol), kept = knCounts(newCol);
      Object.keys(gone).forEach(key => {
        for (let n = kept[key] || 0; n < gone[key]; n++) {
          const snap = snaps['crew:' + i + ':' + key];
          const head = document.querySelector(
            `[data-kn-player="${i}"] .kn-phead`);
          if (!snap || !head) continue;
          const dot = document.createElement('span');
          dot.style.cssText =
            'display:inline-block;width:2px;height:2px;vertical-align:middle';
          head.appendChild(dot);
          if (!FX.flyTo(dot, snap)) dot.remove();
          else setTimeout(() => dot.remove(), 700);
        }
      });
    }
    // Explored destinations fly from the face-up rows.
    const oldDests = new Set(q.destinations || []);
    (p.destinations || []).filter(id => !oldDests.has(id))
      .forEach(id => {
        const dest = document.querySelector(
          `[data-kn-player="${i}"] .kn-owned [data-kn-dest="${id}"]`);
        if (dest && !FX.flyTo(dest, snaps['dest:' + id])) knPop(dest);
      });
  });
  // Recruit pick: board row -> my hand; refilled slot pops in.
  Object.keys(myHandAfter).forEach(key => {
    if ((myHandAfter[key] || 0) <= (myHandBefore[key] || 0)) return;
    const els = document.querySelectorAll(
      `[data-kn-player="${me}"] .kn-hand [data-kn-card="${key}"]`);
    const dest = els[els.length - 1];
    if (!dest) return;
    const snap = boardBefore[key] ? snaps['board:' + key] : null;
    if (!FX.flyTo(dest, snap)) knPop(dest);
  });
  (b.board || []).forEach((card, slot) => {
    const was = (prev.board || [])[slot];
    if (!card || knKey(was) === knKey(card)) return;
    const els = document.querySelectorAll(
      '#knMain .kn-boardrow [data-kn-card]');
    if (els[slot]) knPop(els[slot]);
  });
}

function knRender() {
  const b = KN_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + KN_.replaying;
  if (sig === KN_.sig) return;
  KN_.sig = sig;
  // Capture flight sources from the outgoing DOM (zone-scoped:
  // the same colour+gain can sit in hand, board row and crew).
  const scoped = (sel, prefix) => Object.fromEntries(
    Object.entries(FX.snap(sel, 'data-kn-card'))
      .map(([k, v]) => [prefix + k, v]));
  Object.assign(KN_.snapMem,
    scoped('#knPlayers .kn-hand [data-kn-card]', 'hand:'),
    scoped('#knMain .kn-boardrow [data-kn-card]', 'board:'),
    Object.fromEntries(Object.entries(
      FX.snap('#knMain [data-kn-dest]', 'data-kn-dest'))
      .map(([k, v]) => ['dest:' + k, v])));
  document.querySelectorAll('[data-kn-player]').forEach(pl => {
    const i = pl.getAttribute('data-kn-player');
    pl.querySelectorAll('.kn-crew [data-kn-card]').forEach(el => {
      const k = 'crew:' + i + ':' + el.getAttribute('data-kn-card');
      const s = FX.snapEl(el);
      if (s) KN_.snapMem[k] = s;
    });
  });
  const flightSnaps = KN_.snapMem;
  const flightSeats = FX.snap('[data-kn-player]', 'data-kn-player');
  const curP = b.players[b.current] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  // Turn rides on the page title; board top is for game end only.
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '⛵ Knarr' +
    (KN_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (knCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '') + (b.final_round && !KN_.replaying
        ? ' · final round!' : '');
  document.getElementById('knTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="kn-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="kn-end-line">${escapeHtml(pl.name)}: ` +
          `${pl.score} VP</div>`).join('') + '</div>'
      : '';
  document.getElementById('knMain').innerHTML = knMain(b);
  document.getElementById('knPlayers').innerHTML =
    (b.players || []).map((p, i) => knPlayer(b, p, i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length + '/' + (b.max_players || 4) + ' players, 2-4).</p>';
  } else if (b.phase === 'game_end') {
    html = '';  // result banner is at the top (knTurn)
  } else if (KN_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!knCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    // Board taps cover recruit/explore/pick/pay; buttons are only the
    // trade/end/confirm choices that have no board surface.
    const keep = id => id.startsWith('trade') || id === 'end' ||
      id === 'payconfirm' || id === 'paycancel' ||
      id === 'payrecruit' || id === 'payunrecruit';
    html = (b.pending_options || []).filter(o => o.enabled !== false && keep(o.id))
      .map(o => `<button class="kn-actbtn" data-kn-act="${escapeHtml(o.id)}">${escapeHtml(o.label)}</button>`).join('');
    if (b.step === 'main')
      html += '<p class="kn-hint">Tap a Viking in your hand to recruit, or a destination to explore. Trade is optional, once, before or after your action.</p>';
  }
  document.getElementById('knActions').innerHTML = html;
  const log = document.getElementById('knLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('knJoin'); else hide('knJoin');
  if (lobby && b.is_player) show('knNpc'); else hide('knNpc');
  if (lobby && b.is_player) show('knStart'); else hide('knStart');
  if (b.phase === 'game_end' && !KN_.replaying) show('knRematch');
  else hide('knRematch');
  if (lobby) show('knHowTo'); else hide('knHowTo');
  knFlights(b, flightSnaps, flightSeats);
  KN_.prevBoard = b;
}

async function knMove(action, extra) {
  if (KN_.pending || KN_.replaying) return; // locked while NPC ticks
  KN_.pending = true;
  const body = Object.assign({chat_id: KN_.chat_id, action: action, init_data: KN_.init}, extra || {});
  let r;
  try { r = await knApi('/api/knarr/move', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}); }
  catch (e) { KN_.pending = false; knLog('⛔ move failed'); return; }
  KN_.pending = false;
  if (r.error) knLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    knReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { KN_.board = r.game || r.board; knRender(); }
  else knRefresh();
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turns; KN_.replaying locks input and suppresses the poll.
// The board log is part of each frame, so it narrates as it ticks.
function knReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { KN_.board = b; },
    render: knRender,
    maxTotalMs: KN_REPLAY_MAX_MS,
    onStart: () => { KN_.replaying = true; },
    onDone: () => { KN_.replaying = false; }});
}
async function knRefresh() {
  if (!KN_.chat_id || KN_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(KN_.chat_id) + '&init_data=' + encodeURIComponent(KN_.init);
  let r;
  try { r = await knApi('/api/knarr/game' + q); }
  catch (e) { knLoadError(); return; }
  if (r.game) {
    KN_.board = r.game;
    try { knRender(); } catch (e) { knLoadError(); }
  } else knLoadError();
}
function knSchedule() {
  if (KN_.retry) clearTimeout(KN_.retry);
  KN_.retry = setTimeout(knLoad, window.retryMs(KN_));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries.
function knLoadError() {
  if (!KN_.board) {
    document.getElementById('knTurn').textContent =
      '⛵ Knarr — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  knSchedule();
}
async function knSelect(chat_id) {
  if (!chat_id) return;
  KN_.chat_id = chat_id;
  if (KN_.timer) clearInterval(KN_.timer);
  KN_.timer = setInterval(knRefresh, 3000);
  await knRefresh();
}
async function knLoad() {
  const tg = tgInit();
  const route = String(tg.start || new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('knarr') &&
      document.getElementById('knarr').classList.contains('hidden')) return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router loaded, and
  // say we are loading straight away.
  document.getElementById('knarr').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'knarr'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('knTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  KN_.init = tg.init;
  if (!KN_.board) {
    document.getElementById('knTurn').textContent =
      '⛵ Knarr — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = knChatId(tg.start) || knChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || knChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await knApi('/api/knarr/mygames?init_data=' + encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await knSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await knApi('/api/knarr/game?chat_id=' + encodeURIComponent(pref) +
        '&init_data=' + encodeURIComponent(tg.init));
      if (spec.ok) await knSelect(pref);
      else {
        const cr = await knApi('/api/knarr/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await knSelect(cr.game.chat_id || pref);
        else { knLog('⛔ ' + (cr.error || 'create failed')); knLoadError(); }
      }
    } else document.getElementById('knTurn').textContent = 'Send /knarr in a chat to start.';
  } catch (e) { knLoadError(); }
}
function knWire() {
  const on = (id, fn) => { const e = document.getElementById(id); if (e) e.addEventListener('click', fn); };
  on('knJoin', () => knMove('join'));
  on('knNpc', () => knMove('join_npc'));
  on('knStart', () => knMove('start'));
  on('knRematch', () => knMove('rematch'));
  on('knHowTo', () => {
    try {
      if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
        Telegram.WebApp.openLink(KN_HOW_TO_PLAY_URL);
      else window.open(KN_HOW_TO_PLAY_URL, '_blank');
    } catch (e) { window.open(KN_HOW_TO_PLAY_URL, '_blank'); }
  });
  ['knMain', 'knPlayers', 'knActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-kn-act]');
      if (target) knMove('act', {choice: target.dataset.knAct});
    });
  });
}
knWire();
knLoad();
