const RVG_ = {chat_id: null, init: '', board: null, timer: null, pending: false, retry: null, sig: '', replaying: false, prevBoard: null, animNext: false, gemMem: {}};
// NPC replay ticks: one place-&-gather NPC turn is ~6 frames
// (opening + place/gem/one-or-second/tile/gather sub-steps, flat
// 700ms ticks), but back-to-back NPCs multiply it - a median ~11
// frames with 2 NPCs, ~21 with 4. Cap the whole replay at this
// budget - the shared stepper shrinks the per-frame tick to fit
// (floor 300ms), keeping every piece visible. Tune here.
const RVG_REPLAY_MAX_MS = 5600;
// FB-0240: same tutorial as the Telegram lobby button.
const RVG_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=Te14hvoJ0JQ';

const RVG_COLORS = ['white', 'purple', 'cobalt', 'turqoise', 'green', 'arctic', 'orange', 'yellow', 'black'];
const RVG_SHAPES = ['circle', 'oval', 'rhombus', 'pentagon', 'heart', 'triangle'];
const RVG_COLOR_INDEX = {white: 0, purple: 1, cobalt: 2, turqoise: 3, green: 4, arctic: 5, orange: 6, yellow: 7, black: 8};
const RVG_SHAPE_INDEX = {circle: 0, oval: 1, rhombus: 2, pentagon: 3, heart: 4, triangle: 5};
const RVG_SHAPE_SYMBOL = {circle: '●', oval: '⬭', rhombus: '◆', pentagon: '⬠', heart: '♥', triangle: '▲'};

function rvgLog(s) {
  const e = document.getElementById('rvLog');
  if (e) e.textContent += s + '\n';
}

function rvgApi(path, opts) { return window.apiJson(path, opts); }
function rvgChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('rivervalleyglassworks')) s = s.slice('rivervalleyglassworks'.length);
  else if (s.startsWith('rvg')) s = s.slice(3);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}

function rvgGemPos(piece) {
  const ci = RVG_COLOR_INDEX[piece.color];
  const si = RVG_SHAPE_INDEX[piece.shape];
  if (ci === undefined || si === undefined) return '';
  const idx = ci * 6 + si;
  const col = idx % 10;
  const row = Math.floor(idx / 10);
  return 'background-position:' + (col / 9 * 100).toFixed(3) + '% ' + (row / 5 * 100).toFixed(3) + '%';
}

function rvgGem(piece, act, data) {
  if (!piece) return '';
  const click = act ? ` rv-clickable" data-rv-act="${escapeHtml(act)}` : '';
  return `<span class="rv-gem${click}" ${data || ''} ` +
    `data-rv-gem="${escapeHtml(piece.color)}:${escapeHtml(piece.shape)}" ` +
    `style="${rvgGemPos(piece)}" title="${escapeHtml(piece.color)} ${escapeHtml(piece.shape)}"></span>`;
}

function rvgOptionEnabled(b, id) {
  // Frames say the NPC is to act (can_act, a human may play its
  // seat); the replay locks every board tap until it settles.
  return !!(!RVG_.replaying && b.is_player && b.can_act && (b.pending_options || []).some(
    o => o.id === id && o.enabled !== false));
}

function rvgRiver(b) {
  const allowed = {};
  const acts = {};
  if (b.pending && b.pending.kind === 'pick_place') {
    (b.pending_options || []).forEach(o => {
      if (o.id[0] === 'p' && o.enabled !== false) {
        const i = parseInt(o.id.slice(1), 10);
        allowed[i] = 'rv-target';
        if (rvgOptionEnabled(b, o.id)) acts[i] = o.id;
      }
    });
  }
  if (b.pending && b.pending.kind === 'pick_take') {
    const place = b.pending.place;
    [place - 1, place + 1].forEach(i => {
      if (i >= 0 && i < (b.river || []).length) {
        allowed[i] = 'rv-adj';
        // FB-0246: tap the adjacent tile itself to gather from it.
        if (rvgOptionEnabled(b, 't' + i)) acts[i] = 't' + i;
      }
    });
  }
  // FB-0246: at turn start, tapping a river tile starts
  // place-&-gather (the lake tap below draws instead).
  if (b.pending && b.pending.kind === 'turn' &&
      rvgOptionEnabled(b, 'place')) {
    (b.river || []).forEach((t, i) => { acts[i] = 'place'; });
  }
  return (b.river || []).map((t, i) => {
    const si = RVG_SHAPE_INDEX[t.shape];
    const cls = allowed[i] || '';
    const act = acts[i] ? ` rv-clickable" data-rv-act="${acts[i]}` : '';
    // FB-0239: tile/board art via CSS classes, not inline dynamic URLs —
    // web_assets only serves assets referenced literally, so tile${si}.png
    // inline 404'd and the river tiles never showed their BGA art.
    return `<div class="rv-tile rv-tile${si} ${cls}${act}" data-rv-tile="${i}">
      <span class="rv-tilelabel">${i + 1}</span>
      <div class="rv-gems">${(t.gems || []).map((g, k) => rvgGem(g, null, `data-rv-rgem="${i}:${k}"`)).join('')}</div>
    </div>`;
  }).join('');
}

function rvgLake(b) {
  // FB-0246: tap the lake itself to draw from it.
  const act = (b.pending && b.pending.kind === 'turn' &&
               rvgOptionEnabled(b, 'draw'))
    ? ' rv-clickable" data-rv-act="draw' : '';
  return `<div class="rv-lakebox${act}" style="background-image:url(/assets/rivervalleyglassworks/lake.png)">
    <div class="rv-lakegems">${(b.lake || []).map((g, k) => rvgGem(g, null, `data-rv-lgem="${k}"`)).join('')}</div>
  </div>`;
}

// FB-0239: player boards are the real BGA board art
// (sources/rivervalleyglassworks/bga/img/img_board0-4.jpg, copied to
// assets/.../board0-4.jpg), one per player, with the glass sitting in
// the printed cells. FB-0243: the BGA CSS section offsets put the
// glass ~8% of the board height too high (over the score shields,
// above the printed indents), so the indent centres below are
// measured on the board art itself: first-column / top-row centre
// and pitch, as % of board width/height, per board.
const RVG_BOARD_CX = [43.3, 43.3, 43.0, 43.0, 43.4];
const RVG_BOARD_CY = [35.8, 34.8, 34.5, 34.0, 36.0];
const RVG_BOARD_PX = [8.05, 8.07, 8.05, 8.05, 8.07];
const RVG_BOARD_PY = [12.55, 12.55, 12.6, 12.6, 12.55];

function rvgGlassworks(p, i) {
  const bi = ((i % 5) + 5) % 5;
  let gems = '';
  for (let c = 0; c < 7; c++) {
    const col = p.glassworks[c] || {gems: []};
    (col.gems || []).forEach((gem, r) => {
      // .rv-boardgem is 4.7226% x 7.6754% (flip7.html); centre it
      // on the printed indent.
      const left = (RVG_BOARD_CX[bi] + c * RVG_BOARD_PX[bi] - 2.3613).toFixed(3);
      const top = (RVG_BOARD_CY[bi] + (4 - r) * RVG_BOARD_PY[bi] - 3.8377).toFixed(3);
      gems += `<span class="rv-gem rv-boardgem" data-rv-board="${i}:${c}:${r}" data-rv-gem="${escapeHtml(gem.color)}:${escapeHtml(gem.shape)}" style="left:${left}%;top:${top}%;${rvgGemPos(gem)}" title="${escapeHtml(gem.color)} ${escapeHtml(gem.shape)}"></span>`;
    });
  }
  const overflow = (p.overflow || []).length
    ? `<div class="rv-overflow">${(p.overflow || []).map((g, k) => rvgGem(g, null, `data-rv-overflow="${i}:${k}"`)).join('')}</div>` : '';
  return `<div class="rv-board rv-board${bi}">${gems}${overflow}</div>`;
}

function rvgPlayer(p, b, i) {
  const sc = p.score || {};
  return `<div class="rv-player ${b.is_player && i === b.me ? 'rv-mine' : ''} ${i === b.current ? 'rv-active' : ''}" data-rv-player="${i}">
    <div class="rv-handlabel">${i === b.first_player ? '<img class="rv-firstplayer" src="/assets/rivervalleyglassworks/first-player.png" alt="First player" title="First player"> ' : ''}${escapeHtml(p.name)}'s hand (${p.satchel.length}/5)${p.npc ? ' 🤖' : ''}</div>
    <div class="rv-hand">${(p.satchel || []).map((gem, gi) =>
      // FB-0246: tap a hand piece to choose it (pick_gem/pick_second),
      // so the whole turn can be played on the board.
      rvgGem(gem, i === b.me && rvgOptionEnabled(b, 'g' + gi)
        ? 'g' + gi : null, `data-rv-hand="${i}:${gi}"`)).join('') || '<span class="rv-hint">empty</span>'}</div>
    <div class="rv-handlabel">${escapeHtml(p.name)}'s glassworks</div>
    ${rvgGlassworks(p, i)}
    <div class="rv-line">Glass on board: ${p.inventory}/17 · Overflow: ${(p.overflow || []).length} × -3 · Score so far: ${sc.total || 0} (rows ${sc.rows || 0} + cols ${sc.columns || 0})</div>
  </div>`;
}

// Satchel <-> river/lake/glassworks flights: the placed piece
// flies hand -> river tile, gathered pieces fly tile/lake ->
// satchel, and at turn end the satchel empties into the
// glassworks.  Gems are fungible per colour:shape, so sources
// are per-key queues captured before the rebuild and matched
// against zone multiset diffs (Harmonies pattern).  Only
// own-move and NPC-replay renders animate -- never load, lobby
// or poll.
function rvgKey(gem) { return gem.color + ':' + gem.shape; }
function rvgQueue(sel) {
  const m = {};
  document.querySelectorAll(sel).forEach(el => {
    const k = el.getAttribute('data-rv-gem');
    const snap = FX.snapEl(el);
    if (k && snap) {
      (m[k] = m[k] || []).push(snap);
      RVG_.gemMem[k] = snap;
    }
  });
  return m;
}
function rvgCaptureSrc() {
  const hands = {};
  document.querySelectorAll('[data-rv-hand]').forEach(el => {
    const i = el.getAttribute('data-rv-hand').split(':')[0];
    const k = el.getAttribute('data-rv-gem');
    const snap = FX.snapEl(el);
    if (snap) {
      hands[i] = hands[i] || {};
      (hands[i][k] = hands[i][k] || []).push(snap);
      RVG_.gemMem[k] = snap;
    }
  });
  return {hands: hands, river: rvgQueue('[data-rv-rgem]'),
    lake: rvgQueue('[data-rv-lgem]'),
    seats: FX.snap('[data-rv-player]', 'data-rv-player')};
}
function rvgDiff(before, after) {
  // {gained: [keys], lost: [keys]} multiset diff of gem lists.
  const counts = {};
  (before || []).forEach(g => {
    const k = rvgKey(g); counts[k] = (counts[k] || 0) + 1;
  });
  const gained = [];
  (after || []).forEach(g => {
    const k = rvgKey(g);
    if (counts[k] > 0) counts[k]--; else gained.push(k);
  });
  const lost = [];
  Object.entries(counts).forEach(([k, n]) => {
    for (let i = 0; i < n; i++) lost.push(k);
  });
  return {gained: gained, lost: lost};
}
function rvgFlights(b, src) {
  const prev = RVG_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const pop = el => {
    if (el && !FX.reduced()) el.classList.add('rv-pop');
  };
  const take = (queue, k) => {
    const q = (queue || {})[k] || [];
    return q.length ? q.shift() : null;
  };
  const fly = (el, snap, i) => {
    if (!el) return;
    if (!snap && i !== undefined && src.seats[i])
      snap = {rect: src.seats[i].rect, html: el.outerHTML};
    if (!FX.flyTo(el, snap)) pop(el);
  };
  const actor = prev.current !== null && prev.current !== undefined
    ? prev.current : b.current;
  const satchel = (b.players || []).map((p, i) =>
    rvgDiff(((prev.players || [])[i] || {}).satchel, p.satchel));
  // Placed on the river: satchel losses that appear on a tile.
  const placed = {};
  ((satchel[actor] || {}).lost || []).forEach(k => {
    placed[k] = (placed[k] || 0) + 1;
  });
  (b.river || []).forEach((t, ti) => {
    const d = rvgDiff(((prev.river || [])[ti] || {}).gems, t.gems);
    d.gained.forEach(k => {
      const els = [...document.querySelectorAll(
        `[data-rv-tile="${ti}"] [data-rv-gem="${k}"]`)];
      const el = els[els.length - 1];
      if (placed[k] > 0) {
        placed[k]--;
        fly(el, take(src.hands[actor], k) || RVG_.gemMem[k], actor);
      } else pop(el); // refill
    });
  });
  // Lake refill pops; gathered/drawn pieces fly to the satchel.
  const lakeDiff = rvgDiff(prev.lake, b.lake);
  (b.players || []).forEach((p, i) => {
    satchel[i].gained.forEach(k => {
      const els = [...document.querySelectorAll(
        `[data-rv-hand^="${i}:"][data-rv-gem="${k}"]`)];
      fly(els[els.length - 1],
          take(src.river, k) || take(src.lake, k) || RVG_.gemMem[k],
          i);
    });
    // Glassworks + overflow: satchel empties onto the board.
    (p.glassworks || []).forEach((col, c) => {
      const qCol = (((prev.players || [])[i] || {})
        .glassworks || [])[c] || {};
      const before = (qCol.gems || []).length;
      (col.gems || []).forEach((gem, r) => {
        if (r < before) return;
        const k = rvgKey(gem);
        fly(document.querySelector(`[data-rv-board="${i}:${c}:${r}"]`),
            take(src.hands[i], k) || RVG_.gemMem[k], i);
      });
    });
    const qOver = ((prev.players || [])[i] || {}).overflow || [];
    (p.overflow || []).forEach((gem, k2) => {
      if (k2 < qOver.length) return;
      const k = rvgKey(gem);
      fly(document.querySelector(`[data-rv-overflow="${i}:${k2}"]`),
          take(src.hands[i], k) || RVG_.gemMem[k], i);
    });
  });
  lakeDiff.gained.forEach(k => {
    const els = [...document.querySelectorAll(
      `[data-rv-lgem][data-rv-gem="${k}"]`)];
    pop(els[els.length - 1]);
  });
}

function rvgRender() {
  const b = RVG_.board;
  if (!b) return;
  // FB-0228: the 3s poll re-rendered the whole board (river tiles,
  // lake, glassworks) even when nothing changed — that repaint is the
  // flicker. Skip the render when the board is identical (Artichokes
  // sig pattern).
  const sig = JSON.stringify(b) + '|' + RVG_.replaying;
  if (sig === RVG_.sig) {
    if (!RVG_.replaying) RVG_.animNext = false;
    return;
  }
  RVG_.sig = sig;
  if (renderSeatLobby('rv', b, RVG_.replaying)) {
    RVG_.prevBoard = b;
    return;
  }
  const animate = RVG_.animNext || RVG_.replaying;
  const flightSrc = animate ? rvgCaptureSrc() : null;
  const turn = document.getElementById('rvTurn');
  const cur = (b.current !== null && b.current !== undefined) ? (b.players[b.current] || {}).name : '';
  turn.innerHTML = `Round ${b.round || 1}` +
    (b.triggered ? ' — <span class="rv-trig">end triggered</span>' : '') +
    (RVG_.replaying
      ? ` — ${escapeHtml(cur || '🤖 NPC')} is playing… tap to skip`
      : (cur ? ` — ${b.can_act && b.is_player ? 'your move' : escapeHtml(cur)}` : ''));

  const main = document.getElementById('rvMain');
  // FB-0239: river tiles flow into the lake in one strip, as on BGA.
  main.innerHTML = `<div class="rv-water"><div class="rv-tiles">${rvgRiver(b)}</div>${rvgLake(b)}</div>`;

  const players = document.getElementById('rvPlayers');
  players.innerHTML = (b.players || []).map((p, i) => rvgPlayer(p, b, i)).join('');

  const actions = document.getElementById('rvActions');
  let html = '';
  if (b.phase === 'game_end') {
    html = '<b>🏁 Game over</b><br>' + (b.scores || []).map((s, i) =>
      `${i === 0 ? '🥇 ' : ''}${escapeHtml(s.name)}: ${s.score} (rows ${s.rows} + cols ${s.columns} ${s.overflow})`).join('<br>');
  } else if (RVG_.replaying) {
    // The NPC is answering its own choice; show who, no buttons.
    html = '<p>🤖 ' + escapeHtml(cur || 'NPC') + ' is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!b.can_act) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    const kind = b.pending?.kind;
    const prompts = {
      turn: b.players[b.me].satchel.length ? 'Tap the river to place glass or the lake to draw.' : 'Your hand is empty. Tap the lake to draw.',
      pick_gem: 'Choose a piece from your hand.',
      pick_second: 'Place one piece or add a match to use any tile.',
      pick_place: 'Choose a gold tile to place your glass.',
      pick_take: 'Choose a blue neighbour to gather its glass.'
    };
    const draw = Math.min(4, b.lake.length);
    const overflow = Math.max(0, b.players[b.me].satchel.length + draw - 5);
    html = '<p>' + prompts[kind] + '</p>' +
      (b.pending_options || []).filter(o => o.enabled !== false).map(o => {
        const label = o.id !== 'draw' ? o.label : 'Draw ' + draw + ' from the lake' +
          (overflow ? ' · ' + overflow + ' overflow (−' + overflow * 3 + ' points)' : '');
        return `<button data-act="${escapeHtml(o.id)}">${escapeHtml(label)}</button>`;
      }).join('');
  }
  actions.innerHTML = html;

  const log = document.getElementById('rvLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');

  if (animate) rvgFlights(b, flightSrc);
  RVG_.prevBoard = b;
  if (!RVG_.replaying) RVG_.animNext = false;
}

async function rvgMove(action, extra) {
  if (RVG_.pending || RVG_.replaying) return; // input locked while the NPC turn ticks through
  RVG_.pending = true;
  const body = Object.assign({chat_id: RVG_.chat_id, action: action, init_data: RVG_.init}, extra || {});
  let r;
  try { r = await rvgApi('/api/rivervalleyglassworks/move', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}); }
  catch (e) { RVG_.pending = false; rvgLog('⛔ move failed'); return; }
  RVG_.pending = false;
  if (r.error) rvgLog('⛔ ' + r.error);
  if (r.game) RVG_.animNext = true; // own move / replay frames animate
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // No event deferral needed: the log rides inside each frame's
    // board, growing as the NPC acts, so it cannot spoil ahead.
    rvgReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { RVG_.board = r.game || r.board; rvgRender(); }
  else rvgRefresh();
}

// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; RVG_.replaying locks input and suppresses the poll.
function rvgReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { RVG_.board = b; },
    render: rvgRender,
    maxTotalMs: RVG_REPLAY_MAX_MS,
    // The sig guard would skip the first frame if it matched the
    // pre-move board, and - worse - the final render (same board as
    // the last frame, but buttons must come back). Reset it at both
    // ends of the replay.
    onStart: () => { RVG_.replaying = true; RVG_.animNext = true; RVG_.sig = ''; },
    onDone: () => { RVG_.replaying = false; RVG_.sig = ''; }});
}

async function rvgRefresh() {
  if (!RVG_.chat_id || RVG_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(RVG_.chat_id) + '&init_data=' + encodeURIComponent(RVG_.init);
  let r;
  try { r = await rvgApi('/api/rivervalleyglassworks/game' + q); }
  catch (e) { rvgLoadError(); return; }
  if (r.game) {
    RVG_.board = r.game;
    try { rvgRender(); } catch (e) { rvgLoadError(); }
  } else rvgLoadError();
}

function rvgSchedule() {
  if (RVG_.retry) clearTimeout(RVG_.retry);
  RVG_.retry = setTimeout(rvgLoad, window.retryMs(RVG_));
}
// Never-blank loader: any load failure shows a message and
// retries, instead of an empty Mini App (FB-0355 pattern).
function rvgLoadError() {
  if (!RVG_.board) {
    document.getElementById('rvTurn').textContent =
      '🫙 River Valley Glassworks — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  rvgSchedule();
}

async function rvgSelect(chat_id) {
  if (!chat_id) return;
  RVG_.chat_id = chat_id;
  if (RVG_.timer) clearInterval(RVG_.timer);
  RVG_.timer = setInterval(rvgRefresh, 3000);
  await rvgRefresh();
}

async function rvgLoad() {
  const tg = tgInit();
  // FB-0226: only load when this game's panel is the routed one (Café
  // Baras pattern) — otherwise opening e.g. Flip 7 (startapp=<chat>)
  // would fall through to creating an RVG game in that chat.
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('rvg') && !route.startsWith('rivervalleyglassworks') &&
      document.getElementById('rivervalleyglassworks').classList.contains('hidden'))
    return;
  // Never-blank loader (FB-0355 Solstis pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request used to leave a blank panel, no hint at all.
  document.getElementById('rivervalleyglassworks').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'rivervalleyglassworks'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('rvTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  RVG_.init = tg.init;
  if (!RVG_.board) {
    document.getElementById('rvTurn').textContent =
      '🫙 River Valley Glassworks — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = rvgChatId(tg.start) || rvgChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || rvgChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await rvgApi('/api/rivervalleyglassworks/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await rvgSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await rvgApi('/api/rivervalleyglassworks/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await rvgSelect(pref);
      else {
        const cr = await rvgApi('/api/rivervalleyglassworks/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await rvgSelect(cr.game.chat_id || pref);
        else { rvgLog('⛔ ' + (cr.error || 'create failed')); rvgLoadError(); }
      }
    } else document.getElementById('rvTurn').textContent =
      'Send /rvg in a chat to start.';
  } catch (e) { rvgLoadError(); }
}

function rvgWire() {
  const join = document.getElementById('rvJoin');
  if (join) join.addEventListener('click', () => rvgMove('join'));
  const npc = document.getElementById('rvNpc');
  if (npc) npc.addEventListener('click', () => rvgMove('join_npc'));
  const start = document.getElementById('rvStart');
  if (start) start.addEventListener('click', () => rvgMove('start'));
  const rematch = document.getElementById('rvRematch');
  if (rematch) rematch.addEventListener('click', () => rvgMove('rematch'));
  const howto = document.getElementById('rvHowTo');
  if (howto) howto.addEventListener('click', () => {
    try {
      if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
        Telegram.WebApp.openLink(RVG_HOW_TO_PLAY_URL);
      else window.open(RVG_HOW_TO_PLAY_URL, '_blank');
    } catch (e) { window.open(RVG_HOW_TO_PLAY_URL, '_blank'); }
  });
  const actions = document.getElementById('rvActions');
  if (actions) actions.addEventListener('click', ev => {
    const btn = ev.target.closest('button');
    if (!btn) return;
    if (btn.dataset.act) rvgMove('act', {choice: btn.dataset.act});
  });
  // FB-0246: board taps — river tile, lake, hand piece.
  ['rvMain', 'rvPlayers'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-rv-act]');
      if (target) rvgMove('act', {choice: target.dataset.rvAct});
    });
  });
}

rvgWire();
rvgLoad();
