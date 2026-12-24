const ATG = {user_id: 0, chat_id: null, board: null, timer: null, init: '', mode: null, msgs: [], webVer: null, newVer: false, verAt: 0, replaying: false, prevBoard: null, snapMem: {}, retry: null};
// NPC replay ticks: an Altay NPC turn is ~9 moves (median 10 frames),
// so flat 700ms ticks would run ~7s. Cap the whole replay at this
// budget instead - the shared stepper shrinks the per-frame tick to
// fit (floor 300ms), keeping every move visible. Tune here.
const AL_REPLAY_MAX_MS = 4900;
const AL_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=siN2PgEhtGA';
const AL_HOW_TO_PLAY_SEAFARERS_URL = 'https://youtu.be/uc2jhm9Bx8s?si=eE3gEtbIm8kgC2DF&t=344';

async function alCheckVer() {
  // FB-0026: the Mini App never reloads its own JS while open, and the
  // ?v= cache-buster on altay.js had not been bumped — so a fix could
  // be live on the server while the player still saw the old code with
  // no hint why. Compare the page's ?v= with the server's version
  // (from /healthz) and say so, instead of staying silent.
  if (!ATG.webVer || ATG.newVer) return;
  if (Date.now() - ATG.verAt < 60000) return;
  ATG.verAt = Date.now();
  try {
    const r = await window.apiJson('/healthz');
    if (r.version && r.version !== ATG.webVer) {
      ATG.newVer = true;
      alLog('🔄 New version available — close and reopen the Mini App to see the latest fixes.');
    }
  } catch (e) {}
}

function alRenderLog() {
  const e = document.getElementById('ayLog');
  if (!e) return;
  const server = ((ATG.board && ATG.board.log) || []).join('\n');
  const mine = ATG.msgs.join('\n');
  e.textContent = server + (server && mine ? '\n' : '') + mine;
}
function alLog(s) {
  // FB-0022: client-side messages must survive the 3s refresh — alRender
  // used to overwrite ayLog with the server log, wiping every error
  // (e.g. "You cannot afford that card.") within seconds, so the four
  // action buttons looked dead. Keep them in ATG.msgs and re-render.
  ATG.msgs.push(s);
  if (ATG.msgs.length > 8) ATG.msgs.shift();
  alRenderLog();
}
function alApi(path, opts) { return window.apiJson(path, opts); }
function alChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('altay')) s = s.slice(5);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function alSchedule() {
  if (ATG.retry) clearTimeout(ATG.retry);
  ATG.retry = setTimeout(alLoad, window.retryMs(ATG));
}
// Never-blank loader (caricamento hardening, Solstis FB-0355
// pattern): any load failure shows a message and retries,
// instead of leaving an empty Mini App panel.
function alLoadError() {
  if (!ATG.board) {
    document.getElementById('ayTurn').textContent =
      '🏜️ Altay — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  alSchedule();
}
async function alLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('altay') &&
      document.getElementById('altay').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away.
  document.getElementById('altay').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'altay'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('ayTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  ATG.user_id = tg.id;
  ATG.init = tg.init;
  if (!ATG.board) {
    document.getElementById('ayTurn').textContent =
      '🏜️ Altay — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  ATG.webVer = parseInt(qp.get('v'), 10) || null;
  const pref = alChatId(tg.start) || alChatId(qp.get('app')) ||
               parseInt(qp.get('chat_id'), 10) || alChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await alApi('/api/altay/mygames?init_data=' + encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) || mine.find(g => g.phase !== 'over') || mine[0];
  try {
    if (pick) await alSelect(pick.chat_id);
    else if (pref) {
      const cr = await alApi('/api/altay/create', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})
      });
      if (cr.game) await alSelect(cr.game.chat_id);
      else alLoadError();
    } else if (mineFailed) alLoadError();
    else {
      document.getElementById('ayTurn').textContent = 'No Altay game yet — send /altay in a chat.';
    }
  } catch (e) { alLoadError(); }
}
async function alSelect(chat_id) {
  ATG.chat_id = chat_id;
  await alRefresh();
  if (ATG.timer) clearInterval(ATG.timer);
  ATG.timer = setInterval(alRefresh, 3000);
}
async function alRefresh() {
  if (!ATG.chat_id || ATG.replaying) return; // poll must not stomp a replay
  alCheckVer();
  const q = '?chat_id=' + encodeURIComponent(ATG.chat_id) + '&init_data=' + encodeURIComponent(ATG.init);
  let r;
  try { r = await alApi('/api/altay/game' + q); }
  catch (e) { alLoadError(); return; }
  if (r.game) {
    ATG.board = r.game;
    try { alRender(); } catch (e) { alLoadError(); }
  } else alLoadError();
}
async function alMove(action, extra) {
  if (ATG.replaying) return; // input locked while the NPC turn ticks through
  const body = Object.assign({chat_id: ATG.chat_id, action: action, init_data: ATG.init}, extra || {});
  const r = await alApi('/api/altay/move', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  if (r.error) alLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    ATG.mode = null;
    alReplay(r.npc_replay, r.game, r.events || []);
  } else {
    if (r.events) r.events.forEach(e => alLog(e));
    if (r.game) { ATG.board = r.game; ATG.mode = null; alRender(); }
  }
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; ATG.replaying locks input and suppresses the poll.
// Event lines are logged at the end so the log doesn't spoil the
// ticks; the frames' own board log grows move by move meanwhile.
function alReplay(frames, finalBoard, events) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { ATG.board = b; },
    render: alRender,
    maxTotalMs: AL_REPLAY_MAX_MS,
    onStart: () => { ATG.replaying = true; },
    onDone: () => { ATG.replaying = false; events.forEach(e => alLog(e)); }});
}
function alFactionStyle(faction) {
  // FB-0023: altay-tokens.webp holds the 4 faction settlement icons in
  // FACTION_ORDER (295px each, 1180px wide) — a 4-column sheet, so
  // background-size is 400% and the positions are 0/33.3/66.7/100%.
  // The old 600% / 20% steps sliced icons in half (Elvenfolk showed
  // half a yellow city + half a green tree; Smallfolk showed the red
  // towers instead of the blue stones).
  const order = ['EARTHFOLK', 'ELVENFOLK', 'FIREFOLK', 'SMALLFOLK'];
  const idx = Math.max(0, order.indexOf(faction));
  return 'background-position:' + (idx * 100 / 3) + '% 0';
}
function alResources(p) {
  const icons = ATG.board.resource_icons || {};
  return Object.entries(p.resources || {}).filter(([, n]) => n)
    .map(([k, n]) => (icons[k] || '') + ' ' + n).join('  ');
}
function alCard(card, clickable, attrs) {
  const sea = !!(ATG.board && ATG.board.seafarers);
  // FB-0056: the Seafarers actions sheet is 11 cols x 19 rows, not
  // 10 x 18 — the old 1000%/1800% background sliced every card across
  // its neighbours, so several pictures showed in one card. The base
  // sheet stays 10 x 15.
  const x = Number((card.sprite || [0, 0])[0]) * 100 / (sea ? 10 : 9);
  const y = Number((card.sprite || [0, 0])[1]) * 100 / (sea ? 18 : 14);
  const cls = 'atcard' + (clickable ? ' atclick' : '');
  const extra = attrs || '';
  // Art inline (not just the #altay-scoped CSS) so an FX.flyTo
  // clone appended to <body> still shows the card face.
  const art = sea
    ? 'background-image:url(/assets/altay/images/altay-seafarers-actions.webp);background-size:1100% 1900%;'
    : 'background-image:url(/assets/altay/images/altay-actions.webp);background-size:1000% 1500%;';
  return '<div class="' + cls + '" style="width:62px;height:87px;' + art +
    'background-position:' + x + '% ' + y +
    '%" title="' + escapeHtml(card.name + ' — ' + (card.text || '')) + '" ' + extra + '></div>';
}
// Card + a caption with its name and effect text: title tooltips never
// show on touch, so the effect must be readable on the card itself
// (FB-0013). `who` optionally prefixes the caption with the player.
function alCardCell(card, clickable, attrs, who, price) {
  const cap = (who ? escapeHtml(who) + ' · ' : '') + '<b>' + escapeHtml(card.name) +
    '</b><br>' + (price ? '<strong>' + escapeHtml(price) + '</strong><br>' : '') + escapeHtml(card.text || '');
  // FB-0022: the tap target is the whole card incl. its caption — the
  // data-* attribute used to sit on the card image only, so tapping the
  // name/effect text under it did nothing.
  return '<div class="atcardwrap" data-al-cid="' + escapeHtml(card.id) +
    '" style="width:74px;display:flex;flex-direction:column;' +
    'align-items:center;gap:2px" ' + (attrs || '') + '>' +
    alCard(card, clickable) +
    '<div class="atcap" style="font-size:12px;line-height:1.3;' +
    'text-align:center;color:#cbd5e1;word-break:break-word">' +
    cap + '</div></div>';
}
function alAch(ach, index) {
  const sea = !!(ATG.board && ATG.board.seafarers);
  // FB-0056: the Seafarers achievements sheet is 12 cols x 3 rows —
  // the old 4-row divisor (400% background) sliced each achievement
  // across two rows. Both sheets have 3 rows, so the row divisor is 2.
  const x = Number((ach.sprite || [0, 0])[0]) * 100 / (sea ? 11 : 10);
  const y = Number((ach.sprite || [0, 0])[1]) * 100 / 2;
  const done = ach.done[index];
  const active = ach.active[index];
  const clickable = ATG.board.can_act && !ATG.replaying && !done && (!ach.active[0] || active);
  const cls = 'atach' + (done ? ' atdone' : '') + (active ? ' atactive' : '') + (clickable ? ' atclick' : '');
  const cost = Object.entries(ach.cost).map(([k, n]) => (ATG.board.resource_icons[k] || k) + n).join(' ');
  // FB-0020: description under each achievement card — title tooltips
  // never show on touch, so name, cost, VP and effect must be readable
  // on the card itself (same pattern as alCardCell, FB-0013/FB-0016).
  // Wonders have no fixed VP (vp is null) — their text scores them.
  const vpText = ach.vp === null || ach.vp === undefined ? '★ VP' : ach.vp + ' VP';
  const cap = '<b>' + escapeHtml(ach.name) + '</b><br>' +
    escapeHtml(cost + ' · ' + vpText) + '<br>' + escapeHtml(ach.text);
  // FB-0022: data-ach on the whole tile incl. its caption, like the
  // market/hand cards — tapping the description text must work too.
  return '<div class="atachwrap" data-ach="' + escapeHtml(ach.id) + '"><div class="' + cls + '" style="background-position:' + x + '% ' + y +
    '%" title="' + escapeHtml(ach.name + ' (' + cost + ', ' + vpText + ') — ' + ach.text) +
    '"></div>' +
    '<div class="atcap">' + cap + '</div></div>';
}
function alRegion(region, g) {
  const builds = (g.legal.build || []).map(String).includes(String(region.id));
  const attacks = (g.legal.attack || []).some(o => String(o.region) === String(region.id));
  const canBuild = g.can_act && !ATG.replaying && ATG.mode === 'build' && builds;
  const canAttack = g.can_act && !ATG.replaying && ATG.mode === 'attack' && attacks;
  const cls = 'atregion' + (canBuild ? ' atbuild' : '') + (canAttack ? ' atattack' : '');
  let html = '<div class="' + cls + '" style="top:' + region.pos[1] + '%;left:' + region.pos[0] +
    '%" data-region="' + region.id + '" title="' + escapeHtml(region.name + ' — ' + region.type) + '">';
  if (region.marker) {
    // FB-0057: altay-markers.webp is one red shield per value (3 cells),
    // so the column is (value-1)*100/2 % — the old /6 sliced the sheet
    // across its neighbours and every chip showed two half-tokens mashed
    // together. The number is printed on the shield, so no text on top.
    const col = Math.min(2, Math.max(0, region.marker.value - 1));
    html += '<span class="atmarkerchip" data-al-marker="1" style="background-position:' + (col * 100 / 2) +
      '% 0"></span>';
  }
  if (region.vp) html += '<span class="atvp" style="top:-9px;left:70%">★' + region.vp + '</span>';
  if (region.settlements.length) {
    // FB-0023: settlements are the faction's token icon from
    // altay-tokens.webp (via alFactionStyle), not a plain coloured
    // square — the icon is what identifies the settlement on the map.
    html += '<span class="atsettles">' + region.settlements.map(s =>
      '<span class="atsettle" data-al-settle="' + s.owner +
      // Art inline so the FX.flyTo clone shows the token too.
      '" style="display:inline-block;width:20px;height:26px;' +
      'background-image:url(/assets/altay/images/altay-tokens.webp);' +
      'background-size:400% 100%;' + alFactionStyle(s.faction) +
      '"></span>').join('') + '</span>';
  }
  return html + '</div>';
}
function alSeaBadges(g) {
  if (!g.seafarers) return '';
  const me = g.players[g.me] || {};
  // FB-0057: the badges used to be long pills ('🌊 A · 🚢0 · 👥0') sitting
  // on top of region circles (A over 6/13, B over 20) — the open water
  // is too small for pills that wide. Shorter text, smaller pill, and
  // both badges in open water, clear of every circle and VP star.
  return (g.sea_zones || []).map(zone => {
    const pos = (g.sea_anchors || {})[zone] || [50, 50];
    const ships = (me.ships || {})[zone] || 0;
    const crew = (me.ship_crews || {})[zone] || 0;
    return '<span class="atsea" style="top:' + pos[1] + '%;left:' + pos[0] +
      '%">' + zone + ' 🚢' + ships + ' 👥' + crew + '</span>';
  }).join('');
}
function alHandIndex(id) {
  const me = (ATG.board && ATG.board.players[ATG.board.me]) || {};
  return (me.hand || []).findIndex(c => c.id === id);
}
// FB-0022: why Build/Attack cannot be used right now — the player
// starts every turn with 0 resources, 0 builds and 0 swords (end_turn
// discards them), so these actions only become possible after playing
// hand cards. The Mini App used to stay silent, which read as "the
// buttons do not work".
function alWhy(mode) {
  const g = ATG.board;
  const me = (g && g.players[g.me]) || {};
  const res = me.resources || {};
  if (mode === 'build') {
    if (!(me.builds > 0)) return '🏠 Build needs a build first — play a card like Village from your hand.';
    if ((res.food || 0) < 2) return '🏠 Build costs 2 food — play a card that produces food first.';
    return '🏠 Build: no territory you can build on right now.';
  }
  if (mode === 'attack') {
    if (!(me.swords > 0)) return '⚔️ Attack needs a sword first — play a card like Warrior from your hand.';
    return '⚔️ Attack: no territory in reach right now.';
  }
  return '';
}
function alPop(el, delay) {
  if (!el || FX.reduced() || !el.animate) return;
  el.animate([{opacity: 0, transform: 'scale(.55)'},
    {opacity: 1, transform: 'scale(1.12)', offset: .6},
    {opacity: 1, transform: 'scale(1)'}],
    {duration: 450, delay: delay || 0,
     easing: 'cubic-bezier(.2,1.4,.4,1)'});
}
function alSeatSnap(seat, dest) {
  if (!seat || !dest) return null;
  const r = seat.rect, d = dest.getBoundingClientRect();
  return {rect: {left: r.left + 6, top: r.top + 6,
    width: d.width, height: d.height}, html: dest.outerHTML};
}

// Hand->board flights: hand -> played-this-turn row, played
// row -> inventory/discard at end of turn, market -> discard
// when bought, reserve -> region when a settlement is built
// (or captured).  New hand cards (draw), refilled market cards,
// conquest markers and completed achievements pop in.
// Count diff prev vs new board (card ids repeat across copies);
// own move + each NPC replay frame, never load/lobby/poll (an
// unchanged poll diffs to nothing).  An NPC's hand is not
// rendered, so NPC played cards fly from their seat.
function alIdCounts(cards) {
  const m = {};
  (cards || []).forEach(c => { if (c) m[c.id] = (m[c.id] || 0) + 1; });
  return m;
}
function alFlyAway(snap, target, delay) {
  if (!snap || !target) return;
  const go = () => {
    const dot = document.createElement('span');
    dot.style.cssText =
      'display:inline-block;width:2px;height:2px;vertical-align:middle';
    target.appendChild(dot);
    if (!FX.flyTo(dot, snap)) dot.remove();
    else setTimeout(() => dot.remove(), 700);
  };
  if (delay) setTimeout(go, delay); else go();
}
function alFlights(g, snaps, seats) {
  const prev = ATG.prevBoard;
  if (!prev || prev.phase === 'lobby' || g.phase === 'lobby') return;
  const inv = document.getElementById('ayInv');
  // Played row is rendered in player order; index into it.
  const playedEls = document.querySelectorAll('#ayInv [data-al-cid]');
  const flat = [];
  (g.players || []).forEach((p, i) =>
    (p.played || []).forEach(c => flat.push([i, c])));
  const prevPlayed = (prev.players || []).map(p => alIdCounts(p.played));
  const seen = {};
  flat.forEach(([i, c], idx) => {
    const k = i + ':' + c.id;
    seen[k] = (seen[k] || 0) + 1;
    if (seen[k] <= ((prevPlayed[i] || {})[c.id] || 0)) return;
    const dest = playedEls[idx];
    if (!dest) return;
    let snap = i === g.me ? snaps['hand:' + c.id] : null;
    if (!snap) snap = alSeatSnap(seats[i], dest);
    if (!FX.flyTo(dest, snap)) alPop(dest);
  });
  (prev.players || []).forEach((q, i) => {
    const now = alIdCounts(((g.players || [])[i] || {}).played);
    Object.keys(prevPlayed[i]).forEach(id => {
      for (let n = now[id] || 0; n < prevPlayed[i][id]; n++)
        alFlyAway(snaps['played:' + id], inv, n * 90);
    });
    // Bought from the market: flies to the discard/inventory.
    const oldBought = new Set(q.bought || []);
    (((g.players || [])[i] || {}).bought || [])
      .filter(id => !oldBought.has(id))
      .forEach(id => alFlyAway(snaps['market:' + id], inv));
  });
  // Drawn into my hand / refilled market: pop in, staggered.
  const me = g.players[g.me] || {}, prevMe = prev.players[prev.me] || {};
  const handBefore = alIdCounts(prevMe.hand);
  const handSeen = {};
  let delay = 0;
  document.querySelectorAll('#ayHand [data-al-cid]').forEach(el => {
    const id = el.getAttribute('data-al-cid');
    handSeen[id] = (handSeen[id] || 0) + 1;
    if (handSeen[id] > (handBefore[id] || 0))
      alPop(el, (delay += 70));
  });
  const marketBefore = new Set((prev.market || []).map(c => c && c.id));
  (g.market || []).forEach(c => {
    if (!c || marketBefore.has(c.id)) return;
    const dest = document.querySelector(
      `#ayMarket [data-al-cid="${c.id}"]`);
    if (dest) alPop(dest);
  });
  // Settlements built/captured and conquest markers.
  (g.regions || []).forEach((r, ri) => {
    const q = (prev.regions || [])[ri] || {};
    const countBy = list => {
      const m = {};
      (list || []).forEach(s => { m[s.owner] = (m[s.owner] || 0) + 1; });
      return m;
    };
    const was = countBy(q.settlements), now = countBy(r.settlements);
    const regionEl = document.querySelector(
      `#ayBoard [data-region="${r.id}"]`);
    if (!regionEl) return;
    Object.keys(now).forEach(owner => {
      if (now[owner] <= (was[owner] || 0)) return;
      const els = regionEl.querySelectorAll(
        `[data-al-settle="${owner}"]`);
      const dest = els[els.length - 1];
      if (dest && !FX.flyTo(dest, alSeatSnap(seats[owner], dest)))
        alPop(dest);
    });
    if (r.marker && (!q.marker || q.marker.value !== r.marker.value)) {
      const chip = regionEl.querySelector('[data-al-marker]');
      if (chip) alPop(chip);
    }
  });
  // Achievement completed by the viewer pops.
  (g.achievements || []).forEach((a, ai) => {
    const q = (prev.achievements || [])[ai] || {};
    const idx = g.me === null || g.me === undefined ? 0 : g.me;
    if (!(a.done || [])[idx] || (q.done || [])[idx]) return;
    const dest = document.querySelector(`#ayAch [data-ach="${a.id}"]`);
    if (dest) alPop(dest);
  });
}

function alRender() {
  const g = ATG.board;
  if (!g) return;
  // Capture flight sources before the containers are cleared.
  const scoped = (sel, prefix) => Object.fromEntries(
    Object.entries(FX.snap(sel, 'data-al-cid'))
      .map(([k, v]) => [prefix + k, v]));
  Object.assign(ATG.snapMem,
    scoped('#ayHand [data-al-cid]', 'hand:'),
    scoped('#ayMarket [data-al-cid]', 'market:'),
    scoped('#ayInv [data-al-cid]', 'played:'));
  const flightSnaps = ATG.snapMem;
  const flightSeats = FX.snap('[data-al-player]', 'data-al-player');
  const turn = document.getElementById('ayTurn');
  const players = document.getElementById('ayPlayers');
  const board = document.getElementById('ayBoard');
  const inv = document.getElementById('ayInv');
  const hand = document.getElementById('ayHand');
  const actions = document.getElementById('ayActions');
  const market = document.getElementById('ayMarket');
  const achievements = document.getElementById('ayAch');
  const join = document.getElementById('ayJoin');
  const npc = document.getElementById('ayNpc');
  const sea = document.getElementById('aySea');
  const start = document.getElementById('ayStart');
  const howto = document.getElementById('ayHowTo');
  const howtoSea = document.getElementById('ayHowToSea');
  const rematch = document.getElementById('ayRematch');
  document.getElementById('altay').classList.toggle('atseaon', !!g.seafarers);
  [join, npc, sea, start, howto, howtoSea, rematch].forEach(el => el.classList.add('hidden'));
  [board, inv, hand, actions, market, achievements].forEach(el => { el.innerHTML = ''; });
  alRenderLog();
  if (g.phase === 'lobby') {
    players.innerHTML = '';
    renderTableLobby(g, ATG.user_id, {turn, join, start, npc, min: 2, max: g.max_players || 4,
      title: 'Altay lobby', art: 'atlobby',
      intro: 'Build settlements and develop your civilization.' + (g.seafarers ? ' Seafarers is on: ships, crews and islands.' : '')});
    if (g.me === 0) {
      sea.textContent = '🌊 Seafarers: ' + (g.seafarers ? 'on' : 'off');
      sea.classList.remove('hidden');
    }
    howto.classList.remove('hidden');
    howtoSea.classList.remove('hidden');
    ATG.prevBoard = g;
    return;
  }
  const names = g.players.map(p => escapeHtml(p.name) + (p.npc ? ' 🤖' : '') +
    ' <b style="color:' + p.color + '">' + p.score + ' VP</b>').join(' · ');
  // Frames say can_act (the actor is the NPC, whom a human may play
  // for); the replay locks input until it settles.
  const canAct = g.can_act && g.actor === g.me && !ATG.replaying;
  if (!canAct) ATG.mode = null;
  if (ATG.replaying) {
    const cur = g.players[g.current];
    const npc = (cur && cur.npc) ? cur.name : '🤖 NPC'; // final frame's actor is the human
    turn.innerHTML = escapeHtml(npc) + ' is playing… tap to skip · 🏜️ Turn ' +
      (g.turn + 1) + ' · ' + names;
  } else {
    turn.innerHTML =
      g.phase === 'over' ? '🏆 ' + (g.winner === null ? 'Draw' :
        escapeHtml((g.players[g.winner] || {}).name || 'Winner') + ' wins!') + ' · ' + names :
      '🏜️ Turn ' + (g.turn + 1) + (canAct ? '' : ' · ' + escapeHtml(g.players[g.actor].name) + ' to act') +
      (!g.is_player ? ' · Spectating' : '');
  }
  if (ATG.newVer) turn.innerHTML += ' · 🔄 <b>New version — reopen the Mini App</b>';
  players.innerHTML = g.players.map((p, i) => '<div class="atplayer' +
    (i === g.actor ? ' atcurrent' : '') +
    '" data-al-player="' + i + '">' +
    '<span class="atfaction" style="' + alFactionStyle(p.faction) + '"></span>' +
    '<b>' + escapeHtml(p.name) + '</b>' + (i === g.me ? ' · You' : p.npc ? ' · NPC' : '') +
    ' · ' + escapeHtml(p.faction_name) + ' · ' + p.score + ' VP<br>' +
    '<span class="atres">' + alResources(p) + '</span> · 🃏 ' + p.hand_count +
    ' · 🏠 ' + p.reserve + ' · ⚔️ ' + p.captured + ' · 🎯 ' + p.markers + '<br>' +
    (g.seafarers ? '<span class="atfleet">🪙 ' + (p.coins || 0) + ' ships ' +
      (g.sea_zones || []).map(z => z + ':' + ((p.ships || {})[z] || 0)).join(' ') +
      ' · supply ' + (p.ship_supply || 0) + ' · crews ' + (p.crews || 0) + '</span><br>' : '') +
    '📜 ' + escapeHtml(p.achievement || 'no active achievement') + '</div>').join('');
  if (g.phase === 'over' && !ATG.replaying) rematch.classList.remove('hidden');
  board.innerHTML = '<div class="atboard">' + g.regions.map(r => alRegion(r, g)).join('') +
    alSeaBadges(g) + '</div>';
  board.querySelectorAll('[data-region]').forEach(el => el.addEventListener('click', () => {
    const region = Number(el.dataset.region);
    if (ATG.mode === 'build' && (g.legal.build || []).map(String).includes(String(region))) {
      alMove('build', {region: region});
    } else if (ATG.mode === 'attack' && (g.legal.attack || []).some(o => o.region === region)) {
      alMove('attack', {region: region});
    } else if (ATG.mode === 'build' || ATG.mode === 'attack') {
      // FB-0022: tapping a territory that is not a legal target used to
      // do nothing at all — say why instead of looking broken.
      alLog(alWhy(ATG.mode));
    }
  }));
  const me = g.players[g.me] || {hand: [], resources: {}};
  // FB-0013: a labelled inventory for the viewer — all resources even
  // when zero, plus reserve, swords, builds and markers — and the cards
  // played this turn, each with its effect text.
  if (g.me !== null && g.me !== undefined && g.players[g.me]) {
    const res = Object.entries(me.resources || {}).map(([k, n]) =>
      (g.resource_icons[k] || k) + ' ' + n).join('  ');
    inv.innerHTML = '<div class="atlabel">🎒 Your inventory</div><div class="atinv">' +
      '<span class="atres">' + res + '</span><br>' +
      '🏠 ' + me.reserve + ' settlements in reserve · ⚔️ ' + me.swords + ' swords · ' +
      '🏠 ' + me.builds + ' builds · 🎯 ' + me.markers + ' conquest markers · ' +
      '🃏 deck ' + me.deck_count + ' · 🗑️ discard ' + me.discard_count +
      (g.seafarers ? '<br><span class="atfleet">🪙 ' + (me.coins || 0) + ' coins · 🚢 supply ' +
        (me.ship_supply || 0) + ' · 👥 crews ' + (me.crews || 0) +
        (g.sea_zones || []).map(z => ' · sea ' + z + ': ' + ((me.ships || {})[z] || 0) +
          '/' + ((me.ship_crews || {})[z] || 0)).join('') + '</span>' : '') + '</div>';
  }
  const played = g.players.filter(p => (p.played || []).length);
  if (played.length) {
    inv.innerHTML += '<div class="atlabel">Played this turn — what each card did</div>' +
      '<div class="atrow">' + played.map(p =>
        p.played.map(c => alCardCell(c, false, '', p.name)).join('')).join('') + '</div>';
  }
  if (g.is_player) hand.innerHTML = '<div class="atlabel">Your hand · ' + me.hand.length + '</div>' +
    me.hand.map((c, i) => alCardCell(c, canAct, canAct ? 'data-hand="' + i + '"' : '')).join('');
  hand.querySelectorAll('[data-hand]').forEach(el => el.addEventListener('click', () => {
    alMove('play', {index: Number(el.dataset.hand)});
  }));
  const mkBtn = (label, mode) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'atbtn';
    b.textContent = label;
    b.setAttribute('aria-pressed', String(ATG.mode === mode));
    b.addEventListener('click', () => {
      // FB-0022: tapping Build/Attack with nothing available used to do
      // nothing at all — explain what is missing instead.
      if (ATG.mode !== mode) {
        const legal = mode === 'build' ? (g.legal.build || []) : (g.legal.attack || []);
        if (!legal.length) {
          const reason = alWhy(mode);
          actions.querySelector('.athint').textContent = reason;
          alLog(reason);
          return;
        }
      }
      ATG.mode = ATG.mode === mode ? null : mode; alRender();
      if (ATG.mode) board.scrollIntoView({block: 'center'});
    });
    return b;
  };
  // FB-0022: Buy, Build, Attack and Develop all need what hand cards
  // give you — resources, builds, swords — and end_turn discards all
  // of them, so at the start of every turn the four buttons look dead
  // unless you play cards first. Say so right next to the buttons.
  if (canAct) {
    actions.appendChild(mkBtn('Build', 'build'));
    actions.appendChild(mkBtn('Attack', 'attack'));
    const end = document.createElement('button');
    end.type = 'button';
    end.className = 'atbtn';
    end.textContent = 'End turn';
    end.addEventListener('click', () => alMove('end'));
    actions.appendChild(end);
    const res = Object.values(me.resources || {}).reduce((a, n) => a + n, 0);
    const hint = document.createElement('div');
    hint.className = 'athint';
    hint.setAttribute('role', 'status');
    hint.textContent = ATG.mode ? 'Tap a highlighted territory to ' + ATG.mode + ' or tap the action again to cancel.' :
      (me.builds > 0 || me.swords > 0 || res > 0)
      ? 'Builds ' + me.builds + ' · Swords ' + me.swords + ' · Resources ' + res
      : 'To gain resources, builds or swords, play cards from your hand first.';
    actions.appendChild(hint);
  }
  // Real achievements: Engineering (trash 1 card to draw 1) and
  // Mathematics (discard 1 card to draw 1) are usable once per turn.
  if (canAct && !me.tech_used) {
    const usable = (me.achievements || []).filter(a => a === 'engineering' || a === 'mathematics');
    if (usable.length && (me.hand || []).length) {
      const row = document.createElement('div');
      row.className = 'atrow';
      row.innerHTML = '<select>' + me.hand.map((c, i) =>
        '<option value="' + i + '">' + escapeHtml(c.name) + '</option>').join('') + '</select>';
      usable.forEach(a => {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'atbtn';
        b.textContent = a === 'engineering' ? '🗑️ Use Engineering' : '♻️ Use Mathematics';
        b.addEventListener('click', () => alMove('use', {
          achievement: a, card: Number(row.querySelector('select').value)}));
        row.appendChild(b);
      });
      actions.appendChild(row);
    }
  }
  if (g.seafarers && canAct) {
    const seaRow = document.createElement('div');
    seaRow.className = 'atrow';
    const shipwright = alHandIndex('shipwright');
    (g.ship_placements || []).forEach(zone => {
      if (shipwright < 0) return;
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'atbtn'; b.textContent = '🚢 Place ship ' + zone;
      b.addEventListener('click', () => alMove('play', {index: shipwright, params: {zone: zone}}));
      seaRow.appendChild(b);
    });
    const sailor = alHandIndex('sailor');
    if (sailor >= 0) {
      (g.sea_zones || []).forEach(zone => {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'atbtn'; b.textContent = '👥 Crew ' + zone;
        b.addEventListener('click', () => alMove('play', {
          index: sailor, params: {action: 'crew', zone: zone}}));
        seaRow.appendChild(b);
      });
      for (const [from, to] of [['A', 'B'], ['B', 'A']]) {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'atbtn'; b.textContent = '➡️ Ship ' + from + '→' + to;
        b.addEventListener('click', () => alMove('play', {
          index: sailor, params: {action: 'move', from: from, to: to}}));
        seaRow.appendChild(b);
      }
    }
    const explorer = alHandIndex('explorer');
    const islands = (g.regions || []).filter(r => r.id >= 25 && !r.marker && !(r.settlements || []).length);
    if (explorer >= 0 && islands.length) {
      const wrap = document.createElement('span');
      wrap.innerHTML = '<select id="ayResettle">' + islands.map(r =>
        '<option value="' + r.id + '">🏝️ ' + escapeHtml(r.name) + '</option>').join('') + '</select>';
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'atbtn'; b.textContent = '🧭 Resettle';
      b.addEventListener('click', () => alMove('play', {
        index: explorer, params: {action: 'resettle', region: Number(wrap.querySelector('select').value)}}));
      seaRow.appendChild(wrap);
      seaRow.appendChild(b);
    }
    if (seaRow.children.length) actions.appendChild(seaRow);
    const opts = Object.keys(g.resources || {}).map(k =>
      '<option value="' + escapeHtml(k) + '">' + escapeHtml(g.resource_icons[k] || k) + '</option>').join('');
    const trade = document.createElement('div');
    trade.className = 'attrade';
    trade.innerHTML = '🔄 Trade <select id="ayGive1">' + opts + '</select>' +
      '<select id="ayGive2"><option value="">3 of one</option>' + opts + '</select>' +
      ' for <select id="ayReceive">' + opts + '</select>' +
      '<button type="button" id="ayTradeGo"' + (me.traded ? ' disabled' : '') + '>Trade</button>';
    actions.appendChild(trade);
    trade.querySelector('#ayTradeGo').addEventListener('click', () => {
      const first = trade.querySelector('#ayGive1').value;
      const second = trade.querySelector('#ayGive2').value;
      const give = second ? {[first]: 1, [second]: 1} : {[first]: 3};
      alMove('trade', {give: give, receive: trade.querySelector('#ayReceive').value});
    });
  }
  market.innerHTML = '<div class="atlabel">Market · One of each per turn</div>' + (g.market || []).map(c => {
    const affordable = Object.entries(c.cost || {}).every(([k, n]) => (me.resources[k] || 0) >= n);
    const bought = (me.bought || []).includes(c.id);
    const clickable = canAct && affordable && !bought;
    const cost = Object.entries(c.cost || {}).map(([k, n]) => (g.resource_icons[k] || k) + n).join(' ');
    return alCardCell(c, clickable, clickable ? 'data-buy="' + escapeHtml(c.id) + '"' : '', null,
      bought ? 'Bought' : cost || 'Free');
  }).join('');
  market.querySelectorAll('[data-buy]').forEach(el => el.addEventListener('click', () => {
    if (!canAct) return;
    alMove('buy', {card: el.dataset.buy});
  }));
  achievements.innerHTML = '<div class="atlabel">Achievements' + (canAct ? ' · Tap to invest one resource' : '') + '</div>' +
    (g.achievements || []).map(a => alAch(a, g.me === null ? 0 : g.me)).join('');
  achievements.querySelectorAll('[data-ach]').forEach(el => el.addEventListener('click', () => {
    if (!canAct) return;
    alMove('develop', {achievement: el.dataset.ach});
  }));
  alFlights(g, flightSnaps, flightSeats);
  ATG.prevBoard = g;
}
document.getElementById('ayJoin').addEventListener('click', () => alMove('join'));
document.getElementById('ayNpc').addEventListener('click', () => alMove('npc'));
document.getElementById('aySea').addEventListener('click', () =>
  alMove('seafarers', {enabled: !(ATG.board && ATG.board.seafarers)}));
document.getElementById('ayStart').addEventListener('click', () => alMove('start'));
document.getElementById('ayHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(AL_HOW_TO_PLAY_URL);
    else window.open(AL_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(AL_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('ayHowToSea').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(AL_HOW_TO_PLAY_SEAFARERS_URL);
    else window.open(AL_HOW_TO_PLAY_SEAFARERS_URL, '_blank');
  } catch (e) { window.open(AL_HOW_TO_PLAY_SEAFARERS_URL, '_blank'); }
});
document.getElementById('ayRematch').addEventListener('click', () => alMove('rematch'));
alLoad();
