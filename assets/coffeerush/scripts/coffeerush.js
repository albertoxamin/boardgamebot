const CR_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  selIng: null, emptyArm: null, prevBoard: null, anim: false};
// NPC replay ticks: one NPC turn is ~6-10 frames (placement / steps /
// pours / completions), back-to-back NPCs more. Cap the whole replay
// at this budget - the shared stepper shrinks the per-frame tick to
// fit (floor 300ms), keeping every action visible.
const CR_REPLAY_MAX_MS = 7000;
// FB-0306: tutorial Annalisa linked for the 🎥 How to play button.
const CR_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=Vgdu9Ktm-SM';
// FB-0304: rulebook Annalisa attached, saved in assets.
const CR_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/coffeerush/rulebook.pdf';
const CR_COLORS = {red: '#e84393', blue: '#2563eb', green: '#16a34a',
  yellow: '#eab308'};
const CR_ING_ICON = {caramel: 0, milk: 1, water: 2, steam: 3, tea: 4,
  chocolate: 5, coffee: 6, ice: 7};
const CR_UPGRADES = ['Double Meeples ×2', 'Diagonal Movement',
  'Double Corners ×2', 'Double Specialties ×2'];

function crLog(s) {
  const e = document.getElementById('crLog');
  if (e) e.textContent += s + '\n';
}
function crApi(path, opts) { return window.apiJson(path, opts); }
function crChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('coffeerush')) s = s.slice('coffeerush'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function crOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
// Frames say the NPC is to act (a human may play its seat, so
// can_act is true); while a replay ticks through, input is locked.
function crCanAct(b) { return !!(b.can_act && !CR_.replaying); }
function crCan(b, id) { return !!(crCanAct(b) && crOption(b, id)); }
function crIng(ing, cls, mark) {
  const idx = CR_ING_ICON[ing];
  return `<span class="cr-ing ${cls || ''}" title="${ing}" ` +
    (mark ? `data-cr-mark="${mark}" ` : '') +
    `style="background-position:${(idx % 3) / 2 * 100}% ` +
    `${Math.floor(idx / 3) / 2 * 100}%"></span>`;
}
function crCard(b, cid, act, cls) {
  const card = (b.cards || {})[String(cid)] || {};
  const col = cid % 12, row = Math.floor(cid / 12);
  const click = act ? ` cr-clickable" data-cr-act="${escapeHtml(act)}` : '';
  const title = (card.name || 'Order') +
    (card.specialty ? ' ⭐ Specialty' : '') + ': ' +
    (card.recipe || []).join(' + ');
  return `<div class="cr-card ${cls || ''}${click}" data-cr-card="${cid}" ` +
    `style="background-position:${(col / 11 * 100).toFixed(2)}% ` +
    `${(row / 6 * 100).toFixed(2)}%" title="${escapeHtml(title)}"></div>`;
}

function crBoard(b) {
  if (b.phase === 'lobby') return '';
  // Holder centres in the 900px BGA board: left 112/283/454/625,
  // top 111/283/454/625, cell 164px - as percentages of the board.
  const lefts = [112, 283, 454, 625], tops = [111, 283, 454, 625];
  let html = '<div class="cr-boardwrap"><div class="cr-board">';
  for (let cell = 0; cell < 16; cell++) {
    const r = Math.floor(cell / 4), c = cell % 4;
    const act = crCan(b, 'place' + cell) ? 'place' + cell
      : crCan(b, 'step' + cell) ? 'step' + cell : '';
    const rush = act.startsWith('step') && b.moves >= 3;
    html += `<div class="cr-cell${act ? ' cr-target cr-clickable' : ''}` +
      `${rush ? ' cr-rushstep' : ''}" ` +
      `style="left:${lefts[c] / 9}%;top:${tops[r] / 9}%;` +
      `width:${164 / 9}%;height:${164 / 9}%" ` +
      (act ? `data-cr-act="${act}" ` : '') +
      `title="${(b.board || [])[cell] || ''}"></div>`;
  }
  (b.players || []).forEach((p, i) => {
    (p.meeples || []).forEach((cell, m) => {
      if (cell === null || cell === undefined) return;
      const r = Math.floor(cell / 4), c = cell % 4;
      const selectable = i === b.actor && crCan(b, 'select' + m);
      const selected = i === b.actor && b.step === 'move' &&
        b.meeple === m;
      html += `<div class="cr-meeple${selectable ? ' cr-clickable' : ''}` +
        `${selected ? ' cr-meeple-sel' : ''}" data-cr-meeple="${i}:${m}" ` +
        `style="left:${(lefts[c] + 82) / 9}%;top:${(tops[r] + 82) / 9}%;` +
        `background:${CR_COLORS[p.color] || '#888'}" ` +
        (selectable ? `data-cr-act="select${m}" ` : '') +
        `title="${escapeHtml(p.name)}">♟</div>`;
    });
  });
  html += '</div>';
  html += `<div class="cr-deck" data-cr-deck="1" title="Order deck">` +
    `<span>${b.deck_count}</span></div>`;
  html += `<div class="cr-token ${b.closed ? 'cr-closed' : 'cr-open'}" ` +
    `title="${b.closed ? 'CLOSED - finish the round' : 'OPEN'}"></div>`;
  html += '</div>';
  // Supply row.
  html += '<div class="cr-supply">' + Object.keys(CR_ING_ICON)
    .sort((x, y) => CR_ING_ICON[x] - CR_ING_ICON[y])
    .map(ing => `<span class="cr-supplyitem" data-cr-supply="${ing}">${crIng(ing)}` +
      `${(b.supply || {})[ing] ?? ''}</span>`).join('') +
    `<span class="cr-supplyitem"><span class="cr-rushtok"></span>` +
    `${b.rush_supply}</span></div>`;
  return html;
}

function crPlayer(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="cr-player${actor ? ' cr-current' : ''}" data-cr-player="${i}">`;
  html += `<div class="cr-phead"><span class="cr-dot" ` +
    `style="background:${CR_COLORS[p.color] || '#888'}"></span>` +
    `<b>${actor ? '▶️ ' : ''}${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}` +
    `${me ? ' (you)' : ''}</b>` +
    `<span class="cr-pill">⭐ ${p.score}</span>` +
    `<span class="cr-pill">🧾 ${p.completed_count}</span>` +
    `<span class="cr-pill">⚠️ ${p.penalties}</span>` +
    `<span class="cr-pill"><span class="cr-rushtok cr-rushtok-sm">` +
    `</span> ${p.rush}</span>` +
    (b.starter === i ? '<span class="cr-pill">🏁 starter</span>' : '') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  // Upgrade tiles.
  html += '<div class="cr-upgrades">' + CR_UPGRADES.map((label, u) => {
    const on = (p.upgrades || [])[u];
    const act = actor && crCan(b, 'upgrade' + u) ? 'upgrade' + u : '';
    return `<div class="cr-upgrade${on ? ' cr-upgrade-on' : ''}` +
      `${act ? ' cr-clickable cr-target' : ''}" data-cr-upgrade="${i}:${u}" ` +
      (act ? `data-cr-act="${act}" ` : '') +
      `title="${label}${on ? ' (active, +2)' : ''}">${label}` +
      `${on ? ' ✓' : ''}</div>`;
  }).join('') + '</div>';
  // Cups.
  html += '<div class="cr-cups">' + (p.cups || []).map((cup, ci) => {
    const pourHere = actor && b.step === 'pour' && CR_.selIng &&
      crCan(b, `pour_${CR_.selIng}_${ci}`);
    const emptyAct = actor && crCan(b, 'empty' + ci)
      ? 'empty' + ci : '';
    const ings = cup.map((ing, ii) => {
      const unpour = actor && crCan(b, `unpour_${ci}_${ing}`)
        ? `unpour_${ci}_${ing}` : '';
      const mark = `cup:${i}:${ci}:${ii}`;
      return unpour
        ? `<span class="cr-clickable" data-cr-act="${unpour}" ` +
          `title="Take ${ing} back">${crIng(ing, '', mark)}</span>`
        : crIng(ing, '', mark);
    }).join('');
    return `<div class="cr-cupwrap"><div class="cr-cup` +
      `${pourHere ? ' cr-target cr-clickable' : ''}" ` +
      (pourHere ? `data-cr-pourcup="${ci}" ` : '') +
      `title="Cup ${ci + 1}"><div class="cr-cupings">${ings}</div></div>` +
      (emptyAct
        ? `<button class="cr-emptybtn" data-cr-empty="${ci}">` +
          `${CR_.emptyArm === ci ? '🗑 Sure?' : '🗑 Empty'}</button>`
        : '') +
      '</div>';
  }).join('') + '</div>';
  // Orders by tab.
  html += '<div class="cr-orders">' + (p.orders || []).map((tab, t) =>
    `<div class="cr-tab"><div class="cr-tablabel">tab ${t + 1}</div>` +
    '<div class="cr-tabrow">' +
    (tab.length ? tab.map((cid, pos) => {
      // A completion is offered per cup; tapping the card completes
      // it with the first matching cup.
      const opt = (b.pending_options || []).find(o =>
        o.enabled !== false && actor &&
        new RegExp(`^complete\\d_${t}_${pos}$`).test(o.id));
      const act = opt && crCanAct(b) ? opt.id : '';
      return crCard(b, cid, act, act ? 'cr-target' : '');
    }).join('') : '<div class="cr-notab">—</div>') +
    '</div></div>').join('') + '</div>';
  if ((p.completed || []).length) {
    html += `<div class="cr-line" data-cr-completed="${i}">🧾 Completed: ` +
      p.completed.map(cid =>
        escapeHtml(((b.cards || {})[String(cid)] || {}).name || ''))
        .join(', ') + '</div>';
  }
  html += '</div>';
  return html;
}

// Meeple/card flights: the old transition:left/top on .cr-meeple
// was dead code (innerHTML rebuild), so slide via FX.flyTo FLIP
// from the meeple's previous rect. Diff prev vs new board; only
// own move + NPC replay frames (CR_.anim), never load/lobby/poll.
function crCaptureSrc() {
  return {meeples: FX.snap('[data-cr-meeple]', 'data-cr-meeple'),
    seats: FX.snap('[data-cr-player]', 'data-cr-player'),
    supply: FX.snap('[data-cr-supply]', 'data-cr-supply'),
    deck: FX.snap('[data-cr-deck]', 'data-cr-deck')['1']};
}
function crFlights(b, src) {
  const prev = CR_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  if ((prev.players || []).length !== (b.players || []).length) return;
  (b.players || []).forEach((p, i) => {
    const q = prev.players[i];
    // Meeples step cell to cell; a fresh placement flies in
    // from the player's seat.
    (p.meeples || []).forEach((cell, m) => {
      const before = (q.meeples || [])[m];
      if (cell === null || cell === undefined || cell === before)
        return;
      const dest = document.querySelector(
        `[data-cr-meeple="${i}:${m}"]`);
      if (!dest) return;
      let snap = (before !== null && before !== undefined)
        ? src.meeples[i + ':' + m] : null;
      if (!snap && src.seats[i]) {
        const d = dest.getBoundingClientRect();
        const s = src.seats[i].rect;
        snap = {rect: {left: s.left + s.width / 2 - d.width / 2,
          top: s.top + s.height / 2 - d.height / 2,
          width: d.width, height: d.height},
          html: dest.outerHTML};
      }
      FX.flyTo(dest, snap, 450);
    });
    // Ingredients poured into cups fly from the supply row.
    (p.cups || []).forEach((cup, ci) => {
      const before = ((q.cups || [])[ci] || []).length;
      for (let ii = before; ii < cup.length; ii++) {
        const dest = document.querySelector(
          `[data-cr-mark="cup:${i}:${ci}:${ii}"]`);
        const sup = src.supply[cup[ii]];
        if (dest && sup)
          FX.flyTo(dest, {rect: sup.rect, html: dest.outerHTML});
      }
    });
    // New order cards fly in from the deck.
    const oldCards = new Set((q.orders || []).flat());
    (p.orders || []).flat().filter(cid => !oldCards.has(cid))
      .forEach(cid => {
        const dest = document.querySelector(
          `[data-cr-player="${i}"] [data-cr-card="${cid}"]`);
        if (dest && src.deck)
          FX.flyTo(dest, {rect: src.deck.rect,
            html: dest.outerHTML});
      });
    // Upgrades switching on and completions pop.
    (p.upgrades || []).forEach((on, u) => {
      if (on && !(q.upgrades || [])[u]) {
        const el = document.querySelector(
          `[data-cr-upgrade="${i}:${u}"]`);
        if (el) el.classList.add('cr-anim-pop');
      }
    });
    if ((p.completed || []).length > (q.completed || []).length) {
      const el = document.querySelector(`[data-cr-completed="${i}"]`);
      if (el) el.classList.add('cr-anim-pop');
    }
  });
}

function crRender() {
  const b = CR_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + CR_.replaying + '|' +
    CR_.selIng + '|' + CR_.emptyArm;
  if (sig === CR_.sig) { CR_.anim = false; return; }
  CR_.sig = sig;
  const flightSrc = CR_.anim ? crCaptureSrc() : null;
  if (b.step !== 'pour') { CR_.selIng = null; CR_.emptyArm = null; }
  if (CR_.selIng && !(b.gained || []).includes(CR_.selIng))
    CR_.selIng = null;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  // Turn rides on the page title; board top is for game end only.
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '☕ Coffee Rush' +
    (CR_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (crCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '') + (b.closed && !CR_.replaying && b.phase === 'play'
        ? ' · 🔒 CLOSED' : '');
  document.getElementById('crTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="cr-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="cr-end-line">${escapeHtml(pl.name)}: ` +
          `⭐ ${pl.score} (🧾 ${pl.completed_count}, ` +
          `⬆️ ${(pl.upgrades || []).filter(Boolean).length}, ` +
          `⚠️ ${pl.penalties})</div>`).join('') + '</div>'
      : '';
  document.getElementById('crMain').innerHTML = crBoard(b);
  renderTableSeats('cr', b, crPlayer);
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Move around the board, fill cups and serve orders before they expire.</p>';
  } else if (b.phase === 'game_end') {
    html = '';  // result banner is at the top (crTurn)
  } else if (CR_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!crCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else if (b.step === 'place') {
    html = '<p class="cr-hint">Tap a cell to place your meeple — ' +
      'you will take its ingredient into a cup.</p>';
  } else if (b.step === 'move') {
    const p = b.players[b.actor] || {};
    const next = !b.moves ? 'Tap an adjacent cell to move.'
      : !crCan(b, 'endmove') ? 'Occupied. Move on or undo.'
      : b.moves < 3 ? 'Move again or finish.'
      : p.rush ? 'Each extra step costs 1 Rush.' : 'Finish or undo a step.';
    html = '<p class="cr-hint">' +
      `<b>${b.moves} steps · ${p.rush} Rush</b> ${next}` +
      ((b.gained || []).length
        ? ' Gained: ' + b.gained.map(ing => crIng(ing)).join('') : '') +
      '</p>';
    if (crCan(b, 'undo'))
      html += '<button class="cr-actbtn" data-cr-act="undo">↩️ Undo step</button>';
    if (crCan(b, 'endmove'))
      html += '<button class="cr-actbtn" data-cr-act="endmove">✅ Done moving</button>';
  } else if (b.step === 'pour') {
    html = '<p class="cr-hint">' + (CR_.selIng
      ? 'Choose a cup for ' + escapeHtml(CR_.selIng) + '. Tap the ingredient again to cancel.'
      : (b.gained || []).length
      ? 'Choose an ingredient, then a cup.'
      : 'All poured. Tap an ingredient in a cup to undo.') + '</p>';
    html += '<div class="cr-gained">' +
      [...new Set(b.gained || [])].map(ing =>
        `<button class="cr-ingbtn${CR_.selIng === ing ? ' cr-sel' : ''}" ` +
        `aria-pressed="${CR_.selIng === ing}" data-cr-ing="${ing}">` +
        `${crIng(ing)} ${escapeHtml(ing)} ×` +
        `${(b.gained || []).filter(x => x === ing).length}</button>`
      ).join('') + '</div>';
    if (crCan(b, 'pourdone'))
      html += '<button class="cr-actbtn" data-cr-act="pourdone">' +
        '✅ Done pouring' +
        ((b.gained || []).length ? ' (return the rest)' : '') +
        '</button>';
  } else if (b.step === 'process') {
    html = '<p class="cr-hint">' + ((b.pending_options || []).some(o =>
      o.id.startsWith('complete') && o.enabled !== false)
      ? 'Tap a highlighted order to serve it with its matching cup.'
      : 'No matching orders. End your turn.') + '</p>';
    if (crCan(b, 'processdone'))
      html += '<button class="cr-actbtn" data-cr-act="processdone">' +
        '✅ Done — end turn</button>';
  }
  document.getElementById('crActions').innerHTML = html;
  const log = document.getElementById('crLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (b.phase === 'game_end' && b.is_player && !CR_.replaying)
    show('crRematch');
  else hide('crRematch');
  if (lobby) show('crHowTo'); else hide('crHowTo');
  show('crRulebook');
  if (flightSrc) crFlights(b, flightSrc);
  CR_.prevBoard = b;
  CR_.anim = false;
}

async function crMove(action, extra) {
  if (CR_.pending || CR_.replaying) return; // locked while NPC ticks
  CR_.pending = true;
  const body = Object.assign({chat_id: CR_.chat_id, action: action,
    init_data: CR_.init}, extra || {});
  let r;
  try {
    r = await crApi('/api/coffeerush/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { CR_.pending = false; crLog('⛔ move failed'); return; }
  CR_.pending = false;
  CR_.emptyArm = null;
  if (r.error) crLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    crReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) {
    CR_.anim = true; CR_.board = r.game || r.board; crRender();
  }
  else crRefresh();
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turns; CR_.replaying locks input and suppresses the poll.
function crReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { CR_.board = b; },
    render: () => { CR_.anim = true; crRender(); },
    maxTotalMs: CR_REPLAY_MAX_MS,
    onStart: () => { CR_.replaying = true; },
    onDone: () => { CR_.replaying = false; }});
}
async function crRefresh() {
  if (!CR_.chat_id || CR_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(CR_.chat_id) +
    '&init_data=' + encodeURIComponent(CR_.init);
  let r;
  try { r = await crApi('/api/coffeerush/game' + q); }
  catch (e) { crLoadError(); return; }
  if (r.game) {
    CR_.board = r.game;
    try { crRender(); } catch (e) { crLoadError(); }
  } else crLoadError();
}
function crSchedule() {
  if (CR_.retry) clearTimeout(CR_.retry);
  CR_.retry = setTimeout(crLoad, window.retryMs(CR_));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function crLoadError() {
  if (!CR_.board) {
    document.getElementById('crTurn').textContent =
      '☕ Coffee Rush — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  crSchedule();
}
async function crSelect(chat_id) {
  if (!chat_id) return;
  CR_.chat_id = chat_id;
  if (CR_.timer) clearInterval(CR_.timer);
  CR_.timer = setInterval(crRefresh, 3000);
  await crRefresh();
}
async function crLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('coffeerush') &&
      document.getElementById('coffeerush').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request must not leave a blank panel.
  document.getElementById('coffeerush').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'coffeerush'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('crTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  CR_.init = tg.init;
  if (!CR_.board) {
    document.getElementById('crTurn').textContent =
      '☕ Coffee Rush — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = crChatId(tg.start) || crChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || crChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await crApi('/api/coffeerush/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await crSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await crApi('/api/coffeerush/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await crSelect(pref);
      else {
        const cr = await crApi('/api/coffeerush/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await crSelect(cr.game.chat_id || pref);
        else crLoadError();
      }
    } else if (mineFailed) crLoadError();
    else document.getElementById('crTurn').textContent =
      'Send /coffeerush in a chat to start.';
  } catch (e) { crLoadError(); }
}
function crOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function crWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('crJoin', () => crMove('join'));
  on('crNpc', () => crMove('join_npc'));
  on('crStart', () => crMove('start'));
  on('crRematch', () => crMove('rematch'));
  on('crHowTo', () => crOpen(CR_HOW_TO_PLAY_URL));
  on('crRulebook', () => crOpen(CR_RULEBOOK_URL));
  ['crMain', 'crPlayers', 'crActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const ingBtn = ev.target.closest('[data-cr-ing]');
      if (ingBtn) {
        CR_.selIng = CR_.selIng === ingBtn.dataset.crIng
          ? null : ingBtn.dataset.crIng;
        CR_.sig = '';
        crRender();
        return;
      }
      const pourCup = ev.target.closest('[data-cr-pourcup]');
      if (pourCup && CR_.selIng) {
        crMove('act', {choice: `pour_${CR_.selIng}_` +
          pourCup.dataset.crPourcup});
        return;
      }
      const emptyBtn = ev.target.closest('[data-cr-empty]');
      if (emptyBtn) {
        const cup = parseInt(emptyBtn.dataset.crEmpty, 10);
        if (CR_.emptyArm === cup) {
          CR_.emptyArm = null;
          crMove('act', {choice: 'empty' + cup});
        } else {
          CR_.emptyArm = cup;
          CR_.sig = '';
          crRender();
        }
        return;
      }
      const target = ev.target.closest('[data-cr-act]');
      if (target) crMove('act', {choice: target.dataset.crAct});
    });
  });
}
crWire();
crLoad();
