// Azul Mini App (synced). Loaded by flip7.html router after leaves.js helpers.

const AZ_HOW_TO_PLAY_URL = 'https://youtu.be/byHjDCxF5WU?si=aTYP9yfTQMTcqRXY';
const AZ = {user_id: 0, chat_id: null, board: null, timer: null, init: '',
            pick: null, pickKey: '', replaying: false,
            prevBoard: null, animNext: false, srcMem: {}, retry: null};
// NPC replay ticks: one NPC turn is 3 frames (to-move, drafted,
// placed) at flat 700ms ticks, but back-to-back NPCs and a
// round-ending placement (placed / wall-tiled / next round dealt,
// then the NPC may draft again) run to ~7 frames in 2p and ~15 in
// 4p. Cap the whole replay at this budget - the shared stepper
// shrinks the per-frame tick to fit (floor 300ms). Tune here.
const AZ_REPLAY_MAX_MS = 5600;
const AZ_TILE_SRC = {
  blue: '/assets/azul/images/azul_assets/img/blue.svg',
  yellow: '/assets/azul/images/azul_assets/img/yellow.svg',
  red: '/assets/azul/images/azul_assets/img/red.svg',
  black: '/assets/azul/images/azul_assets/img/black.svg',
  white: '/assets/azul/images/azul_assets/img/cyan.svg',
  first: '/assets/azul/images/azul_assets/img/first-player.svg'
};

function azLog(s) { const e = document.getElementById('azLog'); if (e) e.textContent += s + '\n'; }
function azApi(path, opts) { return window.apiJson(path, opts); }
function azChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('azul')) s = s.slice(4);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function azSchedule() {
  if (AZ.retry) clearTimeout(AZ.retry);
  AZ.retry = setTimeout(azLoad, window.retryMs(AZ));
}
// Never-blank loader (caricamento hardening, Solstis FB-0355
// pattern): any load failure shows a message and retries,
// instead of leaving an empty Mini App panel.
function azLoadError() {
  if (!AZ.board) {
    document.getElementById('azTurn').textContent =
      '🔷 Azul — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  azSchedule();
}
async function azLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('azul') &&
      document.getElementById('azul').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away.
  document.getElementById('azul').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'azul'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('azTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  AZ.user_id = tg.id;
  AZ.init = tg.init;
  if (!AZ.board) {
    document.getElementById('azTurn').textContent =
      '🔷 Azul — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = azChatId(tg.start) || azChatId(qp.get('app')) ||
               parseInt(qp.get('chat_id'), 10) || azChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await azApi('/api/azul/mygames?init_data=' + encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) || mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await azSelect(pick.chat_id);
    else if (pref) {
      const cr = await azApi('/api/azul/create', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})
      });
      if (cr.game) await azSelect(cr.game.chat_id);
      else azLoadError();
    } else if (mineFailed) azLoadError();
    else {
      document.getElementById('azTurn').textContent = 'No Azul game yet — send /azul in a chat.';
    }
  } catch (e) { azLoadError(); }
}
async function azSelect(chat_id) {
  AZ.chat_id = chat_id;
  await azRefresh();
  if (AZ.timer) clearInterval(AZ.timer);
  AZ.timer = setInterval(azRefresh, 3000);
}
async function azRefresh() {
  if (!AZ.chat_id || AZ.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(AZ.chat_id) + '&init_data=' + encodeURIComponent(AZ.init);
  let r;
  try { r = await azApi('/api/azul/game' + q); }
  catch (e) { azLoadError(); return; }
  if (r.game) {
    AZ.board = r.game;
    try { azRender(); } catch (e) { azLoadError(); }
  } else azLoadError();
}
async function azMove(action, extra) {
  if (AZ.replaying) return; // input locked while the NPC turn ticks through
  const body = Object.assign({chat_id: AZ.chat_id, action: action, init_data: AZ.init}, extra || {});
  const r = await azApi('/api/azul/move', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  if (r.error) azLog('⛔ ' + r.error);
  if (r.game) AZ.animNext = true; // own move / replay frames animate
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // Events log after the replay: the log would spoil the very
    // draft/placement the ticks are showing.
    azReplay(r.npc_replay, r.game, r.events || []);
    return;
  }
  if (r.events) r.events.forEach(e => azLog(e));
  if (r.game) { AZ.board = r.game; azRender(); }
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; AZ.replaying locks input and suppresses the poll.
function azReplay(frames, finalBoard, events) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { AZ.board = b; },
    render: azRender,
    maxTotalMs: AZ_REPLAY_MAX_MS,
    onStart: () => { AZ.replaying = true; AZ.animNext = true; AZ.pick = null; },
    onDone: () => { AZ.replaying = false;
                    (events || []).forEach(e => azLog(e)); }
  });
}
function azTile(t) {
  if (!t) return '';
  const src = AZ_TILE_SRC[t] || AZ_TILE_SRC.white;
  return '<img class="aztile" src="' + src + '" alt="' + escapeHtml(t) +
         '" title="' + escapeHtml(t) + '">';
}
function azPickColors(b, source, index) {
  return b.options.filter(o => o.source === source && o.index === index).map(o => o.color);
}
function azPickTile(t, source, index) {
  return '<button class="aztilepick" data-az-color="' + escapeHtml(t) +
         '" data-az-src="' + source + '" data-az-index="' + index +
         '" title="Take ' + escapeHtml(t) + '">' + azTile(t) + '</button>';
}
function azSourceLabel(source, index) {
  return source === 'center' ? 'center' : 'factory ' + (index + 1);
}
// Printed board geometry (playerboard1.webp is 740x484). Cell rects measured
// from the board art: pattern lines and wall share 5 rows, the wall sits
// right of the gold arrows, the floor line is the 7 arched slots below
// (interiors y 400-480 — the old 345-425 band floated tiles above the
// arches, over the penalty numbers).
// Tiles are placed over the printed slots, like BGA does, so they land
// exactly on the art instead of floating over a darkened backdrop.
const AZ_BW = 740, AZ_BH = 484;
const AZ_COLS = [8, 77, 146, 215, 284, 353];
const AZ_WALL_X = [387, 456, 525, 593, 661, 731];
const AZ_ROWS = [5, 76, 143, 213, 282, 351];
const AZ_FLOOR_X = [8, 61, 114, 167, 220, 273, 326, 379];
const AZ_FLOOR_Y = [400, 480];
function azPos(x0, y0, x1, y1, tile, extraCls, destKey) {
  const left = ((x0 + 3) / AZ_BW * 100).toFixed(2);
  const top = ((y0 + 3) / AZ_BH * 100).toFixed(2);
  const w = ((x1 - x0 - 6) / AZ_BW * 100).toFixed(2);
  const h = ((y1 - y0 - 6) / AZ_BH * 100).toFixed(2);
  return '<span class="azpos' + (extraCls ? ' ' + extraCls : '') + '"' +
         (destKey ? ' data-az-dest="' + destKey + '"' : '') +
         ' style="left:' + left + '%;top:' + top +
         '%;width:' + w + '%;height:' + h + '%">' + azTile(tile) + '</span>';
}
function azZone(x0, y0, x1, y1, row, label) {
  const left = (x0 / AZ_BW * 100).toFixed(2);
  const top = (y0 / AZ_BH * 100).toFixed(2);
  const w = ((x1 - x0) / AZ_BW * 100).toFixed(2);
  const h = ((y1 - y0) / AZ_BH * 100).toFixed(2);
  return '<button class="azzone" data-az-row="' + row + '" title="' + escapeHtml(label || '') +
         '" style="left:' + left + '%;top:' + top + '%;width:' + w + '%;height:' + h + '%">' +
         (label ? '<span class="azzonelabel">' + escapeHtml(label) + '</span>' : '') + '</button>';
}
function azPlayer(p, b, idx) {
  let tiles = '';
  // Pattern lines: tiles fill each row from the right, against the wall.
  p.pattern.forEach((line, i) => {
    line.forEach((t, j) => {
      const c = 4 - j;
      tiles += azPos(AZ_COLS[c], AZ_ROWS[i], AZ_COLS[c + 1], AZ_ROWS[i + 1], t,
                     '', 'pat:' + idx + ':' + i + ':' + j);
    });
  });
  for (let r = 0; r < 5; r++) for (let c = 0; c < 5; c++) {
    const t = p.wall[r][c];
    if (t) tiles += azPos(AZ_WALL_X[c], AZ_ROWS[r], AZ_WALL_X[c + 1], AZ_ROWS[r + 1], t,
                          '', 'wall:' + idx + ':' + r + ':' + c);
  }
  p.floor.forEach((t, j) => {
    // Floor slots are taller than wide; keep the tile square, centred
    // in the slot instead of stretching it to fill the arch.
    const x0 = AZ_FLOOR_X[j], x1 = AZ_FLOOR_X[j + 1];
    const side = x1 - x0 - 6;
    const y0 = AZ_FLOOR_Y[0] + (AZ_FLOOR_Y[1] - AZ_FLOOR_Y[0] - side) / 2 - 3;
    tiles += azPos(x0, y0, x1, y0 + side + 6, t, '', 'floor:' + idx + ':' + j);
  });
  // Tap-to-place: when this player has just picked tiles, the legal
  // pattern lines and the floor line become tappable on their own
  // board, with ghost tiles showing exactly where the pick would land
  // — no Line/Floor buttons. Other players' boards stay view-only.
  // NB: when the current player is the NPC you play for them (the
  // server sets can_act), so the zones go on the current player's
  // board — not only when its user_id is yours. FB-0161: on the NPC's
  // turn the "tap a highlighted line" hint showed but no line was
  // highlighted, because the NPC's user_id never matches the viewer.
  // During an NPC replay the frames say the NPC is to act (can_act
  // set, pending held) but the NPC is placing by itself: no ghost
  // rows and no tap zones - the picked tiles show in the hint line
  // and land on the pattern line next frame.
  const placing = b.can_act && b.pending && idx === b.current && !AZ.replaying;
  if (placing) {
    const pend = b.pending;
    const rows = pend.rows || [];
    const floorSpace = Math.max(0, AZ_FLOOR_X.length - 1 - p.floor.length - (pend.marker ? 1 : 0));
    rows.forEach(r => {
      const line = p.pattern[r];
      const free = (r + 1) - line.length;
      const ghosts = Math.max(0, Math.min(pend.tiles.length, free));
      for (let k = 0; k < ghosts; k++) {
        const c = 4 - line.length - k;
        tiles += azPos(AZ_COLS[c], AZ_ROWS[r], AZ_COLS[c + 1], AZ_ROWS[r + 1],
                       pend.color, 'azghost');
      }
      const spill = pend.tiles.length - ghosts;
      const floor = Math.min(spill, floorSpace);
      const lid = spill - floor;
      const overflow = floor && lid ? floor + ' floor, ' + lid + ' lid' :
                       floor ? floor + ' to floor' : lid + ' to lid';
      tiles += azZone(AZ_COLS[0], AZ_ROWS[r], AZ_COLS[5], AZ_ROWS[r + 1], r,
                      'Line ' + (r + 1) + (spill ? ' · ' + overflow : ''));
    });
    tiles += azZone(AZ_FLOOR_X[0], AZ_FLOOR_Y[0],
                    AZ_FLOOR_X[AZ_FLOOR_X.length - 1] + 53, AZ_FLOOR_Y[1], -1,
                    '🧹 Floor');
  }
  return '<div class="azplayer' + (p.is_current ? ' azcurrent' : '') +
    '" data-az-player="' + idx + '">' +
    '<div class="azhead"><span>' + escapeHtml(p.name) + (p.npc ? ' 🤖' : '') +
    (p.winner ? ' 🏆' : '') +
    (p.is_current && b.phase === 'draft' ? ' <span class="azturnbadge">Turn</span>' : '') +
    '</span><span class="azscore">' + p.score + ' pts</span></div>' +
    '<div class="azboard">' + tiles + '</div></div>';
}
function azPendingTiles(b) {
  return b.pending.tiles.map((t, i) =>
      '<span data-az-pend="' + i + '">' + azTile(t) + '</span>').join('') +
    (b.pending.marker
      ? '<span data-az-pend="marker">' + azTile('first') + '</span>' : '');
}

// Factory/centre -> picked row -> pattern line/floor flights, and
// pattern -> wall at round-end tiling (Harmonies pattern: diff
// prev vs new board, per-colour source queues captured before the
// rebuild).  Only own-move and NPC-replay renders animate
// (AZ.animNext / AZ.replaying) -- never load, lobby or poll.
function azQueue(sel) {
  const m = {};
  document.querySelectorAll(sel).forEach(el => {
    const img = el.querySelector('.aztile') || el;
    const c = img.getAttribute && img.getAttribute('alt');
    const snap = FX.snapEl(el);
    if (c && snap) (m[c] = m[c] || []).push(snap);
  });
  return m;
}
function azCaptureSrc() {
  const factory = azQueue('#azBoard .azfac:not(.azcenter) .aztile');
  const centre = azQueue('#azBoard .azcenter [data-az-centre]');
  Object.entries(factory).forEach(([c, q]) => {
    if (q.length) AZ.srcMem[c] = q[0];
  });
  Object.entries(centre).forEach(([c, q]) => {
    if (q.length && !AZ.srcMem[c]) AZ.srcMem[c] = q[0];
  });
  return {factory: factory, centre: centre,
    pending: azQueue('#azOpts [data-az-pend]'),
    cells: FX.snap('[data-az-dest]', 'data-az-dest'),
    seats: FX.snap('[data-az-player]', 'data-az-player')};
}
function azFlights(b, src) {
  const prev = AZ.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const take = (queue, c) => {
    const q = queue[c] || [];
    return q.length ? q.shift() : null;
  };
  const dest = key => document.querySelector(
    '[data-az-dest="' + key + '"]');
  const fly = (el, c, i) => {
    if (!el) return;
    let snap = take(src.pending, c) || take(src.factory, c) ||
      take(src.centre, c) || AZ.srcMem[c];
    // The picked row sits below every board, often off-screen:
    // start the clone at the actor's board header instead so the
    // placement flight is visible arriving.
    if (snap && snap.rect.top > window.innerHeight && src.seats[i])
      snap = {rect: {left: src.seats[i].rect.left + 10,
                     top: src.seats[i].rect.top + 10,
                     width: 22, height: 22},
              html: snap.html};
    if (!snap && src.seats[i])
      snap = {rect: src.seats[i].rect, html: el.outerHTML};
    if (!FX.flyTo(el, snap) && !FX.reduced())
      el.classList.add('az-pop');
  };
  // Draft: a pending pick appeared -- its tiles fly in from the
  // factory/centre they were taken from; the factory leftovers
  // that slid into the centre fly there too.
  if (!prev.pending && b.pending) {
    const facLoss = {};
    (prev.factories || []).forEach((f, fi) => {
      const before = {};
      (f.tiles || []).forEach(t => { before[t] = (before[t] || 0) + 1; });
      (((b.factories || [])[fi] || {}).tiles || [])
        .forEach(t => { before[t]--; });
      Object.entries(before).forEach(([t, n]) => {
        if (n > 0) facLoss[t] = (facLoss[t] || 0) + n;
      });
    });
    const fromFac = facLoss[b.pending.color] > 0;
    b.pending.tiles.forEach((t, i) => {
      const el = document.querySelector('[data-az-pend="' + i + '"]');
      const snap = fromFac ? take(src.factory, t)
                           : take(src.centre, t);
      if (el && !FX.flyTo(el, snap || AZ.srcMem[t]) && !FX.reduced())
        el.classList.add('az-pop');
    });
    if (b.pending.marker) {
      const el = document.querySelector('[data-az-pend="marker"]');
      if (el) FX.flyTo(el, take(src.centre, 'first'));
    }
    const prevCentre = {};
    ((prev.center || {}).tiles || [])
      .forEach(t => { prevCentre[t] = (prevCentre[t] || 0) + 1; });
    ((b.center || {}).tiles || []).forEach((t, ci) => {
      if (prevCentre[t] > 0) { prevCentre[t]--; return; }
      const el = document.querySelector(
        '[data-az-centre="' + ci + '"]');
      if (el) FX.flyTo(el, take(src.factory, t) || AZ.srcMem[t]);
    });
  }
  // Placement + wall tiling, per player.
  (b.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    (p.pattern || []).forEach((line, r) => {
      const before = ((q.pattern || [])[r] || []).length;
      for (let j = before; j < line.length; j++)
        fly(dest('pat:' + i + ':' + r + ':' + j), line[j], i);
    });
    const floorBefore = (q.floor || []).length;
    (p.floor || []).forEach((t, j) => {
      if (j >= floorBefore) fly(dest('floor:' + i + ':' + j), t, i);
    });
    (p.wall || []).forEach((row, r) => {
      row.forEach((t, c) => {
        if (!t || ((q.wall || [])[r] || [])[c]) return;
        const el = dest('wall:' + i + ':' + r + ':' + c);
        const qLine = (q.pattern || [])[r] || [];
        const snap = src.cells['pat:' + i + ':' + r + ':' +
                               (qLine.length - 1)];
        if (el && !FX.flyTo(el, snap) && !FX.reduced())
          el.classList.add('az-pop');
      });
    });
  });
  // New round dealt: factory tiles pop in (no source to fly from).
  if (b.round !== prev.round && !FX.reduced())
    document.querySelectorAll('#azBoard .azfac .aztile')
      .forEach(el => el.classList.add('az-pop'));
}
function azFinish(b, animate, src) {
  if (animate) azFlights(b, src);
  AZ.prevBoard = b;
  if (!AZ.replaying) AZ.animNext = false;
}

function azRender() {
  const b = AZ.board;
  if (!b) return;
  const animate = AZ.animNext || AZ.replaying;
  const flightSrc = animate ? azCaptureSrc() : null;
  const turn = document.getElementById('azTurn');
  const board = document.getElementById('azBoard');
  const opts = document.getElementById('azOpts');
  const actions = document.getElementById('azActions');
  const join = document.getElementById('azJoin');
  const start = document.getElementById('azStart');
  const rematch = document.getElementById('azRematch');
  const howto = document.getElementById('azHowTo');
  const banner = document.getElementById('azTurnBanner');
  const pickKey = [b.phase, b.round, b.current, b.pending ? 'p' : 'd', b.can_act].join(':');
  if (AZ.pickKey !== pickKey) { AZ.pick = null; AZ.pickKey = pickKey; }
  [join, start, howto, rematch].forEach(el => el.classList.add('hidden'));
  opts.innerHTML = '';
  actions.innerHTML = '';
  // Turn rides on the page title; the banner row is game-end only.
  const h1 = document.querySelector('h1');
  if (b.phase === 'lobby') {
    if (h1) { h1.textContent = '🔷 Azul'; h1.classList.remove('azmyturn'); }
    turn.textContent = 'Lobby — ' + b.players.length + '/4 players';
    banner.classList.add('hidden');
    board.innerHTML = '<div class="table azlobby lobby-note">' +
      (b.players.length < 2 ? 'Invite one more player in Telegram to start.' : 'Ready to start') + '</div>' +
      b.players.map(p => '<div class="azplayer"><div class="azhead">' + escapeHtml(p.name) + '</div></div>').join('');
    if (!b.is_player && !AZ.replaying) join.classList.remove('hidden');
    start.disabled = b.players.length < 2;
    if (b.is_player && !AZ.replaying) start.classList.remove('hidden');
    if (!AZ.replaying) howto.classList.remove('hidden');
    azFinish(b, animate, flightSrc);
    return;
  }
  const head = '🔷 Round ' + b.round + ' · bag ' + b.bag + ' · lid ' + b.lid +
    ' · first: ' + (b.players[b.first_player] ? b.players[b.first_player].name : '?');
  if (b.phase === 'game_end') {
    if (h1) { h1.textContent = '🔷 Azul'; h1.classList.remove('azmyturn'); }
    turn.textContent = head;
    const winNames = (b.winners || []).map(i => b.players[i] ? b.players[i].name : '?');
    banner.className = 'azturnbanner azwin';
    banner.textContent = '🏆 ' + winNames.join(' & ') +
      (winNames.length === 1 ? ' wins the game!' : ' win the game!');
    board.innerHTML = b.players.map((p, i) => azPlayer(p, b, i)).join('');
    if (!AZ.replaying) rematch.classList.remove('hidden');
    azFinish(b, animate, flightSrc);
    return;
  }
  const cur = b.players[b.current];
  // Whose turn it is rides on the page title (Albert's rule, like
  // Solstis/Knarr) — the old big banner row is gone. Your own turn
  // keeps the 👉 and turns the title green (azmyturn) so it stays
  // hard to miss; the turn badge on the current board remains.
  turn.textContent = head;
  banner.classList.add('hidden');
  const mine = !!(cur && cur.user_id === AZ.user_id) && !AZ.replaying;
  if (h1) {
    // Replay frames say the NPC is to act (a human may play its
    // seat); the title names the NPC instead of offering the turn.
    h1.textContent = AZ.replaying
      ? '🔷 Azul — ' + ((cur && cur.npc) ? cur.name : '🤖 NPC') +
        ' is playing… tap to skip'
      : '🔷 Azul — ' + (mine ? '👉 Your turn!'
      : cur ? '⏳ ' + cur.name + "'s turn" +
              (cur.npc && b.can_act ? ' — you play for them' : '')
      : '⏳ Waiting…');
    h1.classList.toggle('azmyturn', mine);
  }
  const picking = b.can_act && !b.pending && !AZ.replaying;
  const facs = b.factories.map(f => {
    const avail = azPickColors(b, 'factory', f.index);
    const sel = picking && AZ.pick && AZ.pick.source === 'factory' && AZ.pick.index === f.index;
    const cls = 'azfac' + (picking && avail.length ? ' azpick' : '') + (sel ? ' azsel' : '');
    const tiles = f.tiles.map(t => sel && avail.indexOf(t) >= 0
      ? azPickTile(t, 'factory', f.index) : azTile(t)).join('');
    return '<div class="' + cls + '" data-az-src="factory" data-az-index="' + f.index + '">' + tiles + '</div>';
  }).join('');
  const centerAvail = azPickColors(b, 'center', 0);
  const centerSel = picking && AZ.pick && AZ.pick.source === 'center';
  const centerCls = 'azfac azcenter' + (picking && centerAvail.length ? ' azpick' : '') +
    (centerSel ? ' azsel' : '');
  const centerTiles = (b.center.marker
      ? '<span data-az-centre="marker">' + azTile('first') + '</span>' : '') +
    b.center.tiles.map((t, ci) => '<span data-az-centre="' + ci + '">' +
      (centerSel && centerAvail.indexOf(t) >= 0
        ? azPickTile(t, 'center', 0) : azTile(t)) + '</span>').join('');
  const centerHtml = '<div class="' + centerCls + '" data-az-src="center" data-az-index="0">' +
    (centerTiles || '<span class="small">empty</span>') + '</div>';
  board.innerHTML = '<div class="table aztable"><div class="small">FACTORIES</div><div>' + (facs || '<span class="small">empty</span>') +
    '</div><div class="small" style="margin-top:8px">CENTER</div>' + centerHtml + '</div>' +
    b.players.map((p, i) => azPlayer(p, b, i)).join('');
  if (AZ.replaying && b.pending) {
    // The NPC drafted these tiles and is placing them itself; show
    // who picked what, no tap hint and no ghost rows.
    opts.innerHTML = '<div class="small">' +
      escapeHtml(cur ? cur.name : '🤖 NPC') + ' picked: ' +
      azPendingTiles(b) + ' — placing…</div>';
  } else if (b.can_act && b.pending && !AZ.replaying) {
    // No Line/Floor buttons: tap a highlighted line (or the floor line)
    // on your own board — the ghosts show where the tiles land.
    opts.innerHTML = '<div>Place ' + azPendingTiles(b) +
      '<div class="small">Tap a highlighted line. Floor tiles cost points.' +
      (b.pending.marker ? ' The marker goes to the floor.' : '') + '</div></div>';
  } else if (b.can_act && !AZ.replaying) {
    if (AZ.pick) {
      const {source, index} = AZ.pick;
      const choices = b.options.filter(o => o.source === source && o.index === index);
      opts.innerHTML = '<b>Take from ' + azSourceLabel(source, index) + '</b>' +
        '<button class="stay" data-az-clear>Cancel</button>' +
        (source === 'center' && b.center.marker ? '<div class="small">Includes the first-player marker (floor penalty).</div>' : '') +
        '<div class="azcolors">' + choices.map(o =>
          '<button class="azopt" data-az-color="' + escapeHtml(o.color) + '">' +
          azTile(o.color) + o.count + ' ' + escapeHtml(o.color) + '</button>').join('') + '</div>';
    } else {
      opts.innerHTML = '<b>Choose a factory or the center</b><div class="small">Then take all tiles of one color.</div>';
    }
  }
  azFinish(b, animate, flightSrc);
}
(function azStart() {
  if (!document.getElementById('azBoard')) return;
  document.getElementById('azOpts').addEventListener('click', e => {
    if (AZ.replaying) return;
    const clear = e.target.closest('[data-az-clear]');
    if (clear) { AZ.pick = null; azRender(); return; }
    const btn = e.target.closest('[data-az-color]');
    if (btn && AZ.pick) {
      const {source, index} = AZ.pick;
      AZ.pick = null;
      azMove('take', {source, index, color: btn.dataset.azColor});
    }
  });
  document.getElementById('azBoard').addEventListener('click', e => {
    if (AZ.replaying) return; // the skipping tap is the stepper's
    // Tap a highlighted pattern line / floor line on your board to place.
    const row = e.target.closest('[data-az-row]');
    if (row) {
      azMove('place', {row: parseInt(row.dataset.azRow, 10)});
      return;
    }
    const tile = e.target.closest('[data-az-color]');
    if (tile) {
      AZ.pick = null;
      azMove('take', {source: tile.dataset.azSrc, index: parseInt(tile.dataset.azIndex, 10),
                      color: tile.dataset.azColor});
      return;
    }
    const card = e.target.closest('[data-az-src]');
    if (!card || !AZ.board || !AZ.board.can_act || AZ.board.pending) return;
    const source = card.dataset.azSrc;
    const index = parseInt(card.dataset.azIndex, 10);
    if (!azPickColors(AZ.board, source, index).length) return;
    // Tap the selected factory/center again to cancel the pick.
    if (AZ.pick && AZ.pick.source === source && AZ.pick.index === index) {
      AZ.pick = null;
      azRender();
      return;
    }
    AZ.pick = {source: source, index: index};
    azRender();
  });
  document.getElementById('azJoin').addEventListener('click', () => azMove('join'));
  document.getElementById('azStart').addEventListener('click', () => azMove('start'));
document.getElementById('azHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(AZ_HOW_TO_PLAY_URL);
    else window.open(AZ_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(AZ_HOW_TO_PLAY_URL, '_blank'); }
});
  document.getElementById('azRematch').addEventListener('click', () => azMove('rematch'));
  azLoad(); // route guard inside: a stale cached router may
  // have left the Azul panel hidden, so don't gate on visibility
})();
