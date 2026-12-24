// Rummikub Mini App.  Prefix rk (checked against every other
// game script -- rk was free; rumblenation is rb).
// Board is the UI: on your turn the table and your rack become
// a staging area -- tap tiles to select them (rack or table),
// tap a set to drop them in, tap the ghost to start a new set,
// tap your rack to take your own tiles back.  Done commits the
// whole staged table (server validates), Draw passes with a
// tile.  Nothing is sent until Done, so manipulation is free.
const RK_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null, snapMem: {}, stage: null, stageKey: '',
  selected: new Set(), sortMode: 'colour'};
const RK_REPLAY_MAX_MS = 9000;
const RK_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=v3_bbIA-W0U';
const RK_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/rummikub/rulebook.pdf';
const RK_COLORS = ['red', 'blue', 'black', 'orange'];

function rkLog(s) {
  const e = document.getElementById('rkLog');
  if (e) e.textContent += s + '\n';
}
function rkApi(path, opts) { return window.apiJson(path, opts); }
function rkChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('rummikub')) s = s.slice('rummikub'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function rkOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function rkCanAct(b) {
  if (RK_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function rkCan(b, id) { return !!(rkCanAct(b) && rkOption(b, id)); }

// --- set validation, mirroring rummikub.py -------------------
function rkGroupValue(tiles) {
  if (tiles.length < 3 || tiles.length > 4) return null;
  const real = tiles.filter(t => t.c !== 'joker');
  const nums = new Set(real.map(t => t.n));
  const cols = real.map(t => t.c);
  if (nums.size !== 1 || new Set(cols).size !== cols.length)
    return null;
  return [...nums][0] * tiles.length;
}
function rkRunValue(tiles) {
  if (tiles.length < 3) return null;
  const real = tiles.filter(t => t.c !== 'joker');
  const cols = new Set(real.map(t => t.c));
  const nums = real.map(t => t.n).sort((a, b) => a - b);
  if (cols.size !== 1 || new Set(nums).size !== nums.length)
    return null;
  if (nums[nums.length - 1] - nums[0] + 1 > tiles.length)
    return null;
  const loMin = Math.max(1, nums[nums.length - 1] - tiles.length + 1);
  const loMax = Math.min(nums[0], 14 - tiles.length);
  if (loMin > loMax) return null;
  let v = 0;
  for (let n = loMax; n < loMax + tiles.length; n++) v += n;
  return v;
}
function rkSetValue(tiles) {
  const vals = [rkGroupValue(tiles), rkRunValue(tiles)]
    .filter(v => v !== null);
  return vals.length ? Math.max(...vals) : null;
}
function rkSortSet(tiles) {
  const isRun = rkRunValue(tiles) !== null &&
    rkGroupValue(tiles) === null;
  if (!isRun)
    return [...tiles].sort((a, b) =>
      RK_COLORS.indexOf(a.c) - RK_COLORS.indexOf(b.c) || a.n - b.n);
  const real = tiles.filter(t => t.c !== 'joker')
    .sort((a, b) => a.n - b.n);
  const jokers = tiles.filter(t => t.c === 'joker');
  if (!real.length) return tiles;
  let lo = Math.max(1, Math.min(real[0].n, 14 - tiles.length));
  const have = {};
  real.forEach(t => { have[t.n] = t; });
  const out = [];
  let ji = 0;
  for (let n = lo; n < lo + tiles.length; n++)
    out.push(have[n] || jokers[ji++]);
  return out.concat(jokers.slice(ji));
}

// --- staging --------------------------------------------------
function rkTilesById(b) {
  const map = {};
  (b.table || []).forEach(s => s.forEach(t => { map[t.id] = t; }));
  const me = (b.players || [])[b.me];
  if (me) (me.rack || []).forEach(t => { map[t.id] = t; });
  return map;
}
function rkStageKey(b) {
  return b.round + ':' + b.actor + ':' +
    (b.table || []).flat().length + ':' +
    (((b.players || [])[b.me] || {}).rack || []).length;
}
function rkEnsureStage(b) {
  if (!rkCanAct(b) || b.phase !== 'play') {
    RK_.stage = null; RK_.selected.clear();
    return;
  }
  const key = rkStageKey(b);
  if (RK_.stage && RK_.stageKey === key) return;
  const me = (b.players || [])[b.me] || {};
  RK_.stage = {
    sets: (b.table || []).map(s => s.map(t => t.id)),
    rack: (me.rack || []).map(t => t.id),
    tableIds: new Set((b.table || []).flat().map(t => t.id)),
    rackIds: new Set((me.rack || []).map(t => t.id)),
  };
  RK_.stageKey = key;
  RK_.selected.clear();
}
function rkStageChanged() {
  RK_.sig = '';
  rkRender();
}
function rkMoveSelected(dest) {
  // dest: set index, 'new', or 'rack'
  const st = RK_.stage;
  if (!st || !RK_.selected.size) return;
  const sel = [...RK_.selected];
  if (dest === 'rack' &&
      sel.some(id => st.tableIds.has(id))) {
    rkLog('⛔ Table tiles must stay on the table.');
    return;
  }
  // Keep destination indices stable until the drop, even when moving
  // the last tile out of an earlier set.
  st.sets = st.sets.map(s => s.filter(id => !RK_.selected.has(id)));
  st.rack = st.rack.filter(id => !RK_.selected.has(id));
  if (dest === 'rack') st.rack.push(...sel);
  else if (dest === 'new') st.sets.push(sel);
  else st.sets[dest].push(...sel);
  st.sets = st.sets.filter(s => s.length);
  RK_.selected.clear();
  rkStageChanged();
}
function rkStageStatus(b) {
  const st = RK_.stage;
  const tiles = rkTilesById(b);
  const me = (b.players || [])[b.me] || {};
  let invalid = 0, meldValue = 0, played = 0;
  st.sets.forEach(s => {
    const ts = s.map(id => tiles[id]);
    const v = rkSetValue(ts);
    if (v === null || s.length < 3) invalid++;
    else if (s.some(id => st.rackIds.has(id))) meldValue += v;
    played += s.filter(id => st.rackIds.has(id)).length;
  });
  const missing = [...st.tableIds]
    .filter(id => !st.sets.flat().includes(id)).length;
  return {invalid, meldValue, played, missing,
    melded: !!me.melded,
    ok: !invalid && !missing && played > 0 &&
      (me.melded || meldValue >= 30)};
}

// --- rendering ------------------------------------------------
function rkTile(t, cls, editable) {
  const sel = RK_.selected.has(t.id) ? ' rk-sel' : '';
  const face = t.c === 'joker' ? '🃏' : t.n;
  const tag = editable ? 'button' : 'div';
  const label = t.c === 'joker' ? 'Joker' : t.c + ' ' + t.n;
  return `<${tag} class="rk-tile rk-${t.c}${sel} ${cls || ''}" ` +
    `data-rk-tid="${t.id}" title="${label}" ` +
    (editable ? `aria-label="${label}" aria-pressed="${!!sel}"` : '') +
    `><span>${face}</span></${tag}>`;
}
function rkBacks(count) {
  // Opponents' racks as a fan of tile backs (artichokes pattern).
  const n = Math.min(count, 14);
  let html = '<div class="rk-fan">';
  for (let i = 0; i < n; i++) {
    const mid = (n - 1) / 2;
    const rot = n > 1 ? (i - mid) * Math.min(7, 60 / n) : 0;
    const lift = Math.abs(i - mid) * 1.6;
    html += `<div class="rk-tile rk-back" style="` +
      `transform:rotate(${rot}deg) translateY(${lift}px);` +
      `margin-left:${i ? -14 : 0}px"></div>`;
  }
  return html + `<span class="rk-fancount">${count}</span></div>`;
}
function rkTable(b) {
  if (b.phase === 'lobby') return '';
  const tiles = rkTilesById(b);
  const staging = !!RK_.stage;
  const sets = staging ? RK_.stage.sets
    : (b.table || []).map(s => s.map(t => t.id));
  let html = '<div class="rk-table">';
  if (!sets.length && !staging)
    html += '<div class="rk-empty">Table is empty — ' +
      'first meld needs 30+.</div>';
  sets.forEach((s, si) => {
    const ts = rkSortSet(s.map(id => tiles[id]).filter(Boolean));
    const valid = rkSetValue(ts) !== null && s.length >= 3;
    const editable = staging && (b.players[b.me].melded || !RK_.stage.tableIds.has(s[0]));
    html += `<div class="rk-set${staging && !valid ? ' rk-bad' : ''}"` +
      (editable ? ` data-rk-set="${si}"` : '') + '>' +
      ts.map(t => rkTile(t, '', editable)).join('') +
      (editable && RK_.selected.size
        ? '<button class="rk-drop" aria-label="Add selected tiles to set">+</button>' : '') +
      '</div>';
  });
  if (staging)
    html += '<button class="rk-set rk-ghost" data-rk-set="new"' +
      (RK_.selected.size ? '>+ New set' : ' disabled>Select tiles first') +
      '</button>';
  return html + '</div>';
}
function rkPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="rk-player${actor ? ' rk-current' : ''}" ` +
    `data-rk-player="${i}">`;
  html += '<div class="rk-phead"><b>' + (actor ? '▶️ ' : '') +
    escapeHtml(p.name) + (p.npc ? ' 🤖' : '') +
    (me ? ' (you)' : '') + '</b>' +
    `<span class="rk-pill">${p.score} pts</span>` +
    (b.phase === 'play' && !p.melded
      ? '<span class="rk-pill">not melded</span>' : '') +
    (p.round_score !== null && p.round_score !== undefined
      ? `<span class="rk-pill">${p.round_score > 0 ? '+' : ''}` +
        `${p.round_score}</span>` : '') + '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  if (me && RK_.stage) {
    const tiles = rkTilesById(b);
    let rack = RK_.stage.rack.map(id => tiles[id]).filter(Boolean);
    rack = rkSortRack(rack);
    html += '<div class="rk-rack" data-rk-rack="1">' +
      (rack.length ? rack.map(t => rkTile(t, 'rk-racktile', true)).join('')
        : '<span class="rk-empty">rack empty!</span>') +
      (RK_.selected.size && [...RK_.selected].every(id => RK_.stage.rackIds.has(id))
        && [...RK_.selected].some(id => !RK_.stage.rack.includes(id))
        ? '<button class="rk-drop">Return to rack</button>' : '') + '</div>';
  } else if (me && (p.rack || []).length) {
    html += '<div class="rk-rack">' +
      rkSortRack(p.rack).map(t => rkTile(t, 'rk-racktile')).join('') +
      '</div>';
  } else if (p.rack_count) {
    html += rkBacks(p.rack_count);
  }
  return html + '</div>';
}
function rkSortRack(rack) {
  const byColour = (a, b) =>
    (RK_COLORS.indexOf(a.c) < 0 ? 4 : RK_COLORS.indexOf(a.c)) -
    (RK_COLORS.indexOf(b.c) < 0 ? 4 : RK_COLORS.indexOf(b.c)) ||
    a.n - b.n;
  const byNumber = (a, b) => (a.n || 99) - (b.n || 99) || byColour(a, b);
  return [...rack].sort(RK_.sortMode === 'number' ? byNumber : byColour);
}
function rkHint(b) {
  if (!RK_.stage) return '';
  if (RK_.selected.size)
    return RK_.selected.size + ' selected · tap + to add to a set or start a new one.';
  const st = rkStageStatus(b);
  if (st.invalid)
    return `⚠️ ${st.invalid} invalid set(s) — every set must be ` +
      'a run or group of 3+.';
  if (!st.melded && st.played && st.meldValue < 30)
    return `🧱 Initial meld: ${st.meldValue}/30 — add more tiles.`;
  if (st.ok)
    return `✅ ${st.played} tile(s) played` +
      (!st.melded ? `, meld ${st.meldValue}` : '') +
      ' — tap Done, or keep arranging.';
  return st.melded
    ? 'Select tiles from your rack or the table, or draw to pass.'
    : 'First meld: form sets worth 30+ from your rack only.';
}
function rkFlights(b, snaps, seats) {
  const prev = RK_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby' ||
      prev.round !== b.round) return;
  const prevTable = new Set((prev.table || []).flat().map(t => t.id));
  (b.table || []).flat().forEach(t => {
    if (prevTable.has(t.id)) return;
    const dest = document.querySelector(
      `.rk-table [data-rk-tid="${t.id}"]`);
    if (!dest) return;
    let snap = snaps[String(t.id)] || null;
    if (!snap && b.last_play && seats[b.last_play.player])
      snap = {rect: seats[b.last_play.player].rect,
              html: dest.outerHTML};
    if (!FX.flyTo(dest, snap)) dest.classList.add('rk-pop');
  });
}
function rkRender() {
  const b = RK_.board;
  if (!b) return;
  rkEnsureStage(b);
  const sig = JSON.stringify(b) + '|' + RK_.replaying + '|' +
    (RK_.stage ? JSON.stringify(RK_.stage.sets) +
      JSON.stringify(RK_.stage.rack) +
      [...RK_.selected].join(',') : '');
  if (sig === RK_.sig) return;
  RK_.sig = sig;
  Object.assign(RK_.snapMem, FX.snap('[data-rk-tid]', 'data-rk-tid'));
  const flightSnaps = RK_.snapMem;
  const flightSeats = FX.snap('[data-rk-player]', 'data-rk-player');
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🧱 Rummikub' +
    (RK_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (rkCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('rkTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="rk-end"><b>🏆 ' +
        escapeHtml(((b.players || [])
          .slice().sort((x, y) => y.score - x.score)[0] || {}).name || '') +
        ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="rk-end-line">${escapeHtml(pl.name)}: ` +
          `${pl.score} pts</div>`).join('') + '</div>'
      : b.phase === 'play' ? `Round ${b.round}/${b.rounds_total} · ${b.pool_count} tiles left` : '';
  document.getElementById('rkMain').innerHTML = rkTable(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('rkPlayers').innerHTML =
    b.phase === 'lobby' ? '' : order.map(i => rkPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    document.getElementById('rkTurn').innerHTML = seatLobby('rk', b, 2);
    document.getElementById('rkRounds').textContent =
      '🔁 Rounds: ' + b.rounds_total;
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (RK_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!rkCanAct(b)) {
    html = '<p>Waiting for ' + escapeHtml(cur) + '.</p>';
  } else {
    const st = rkStageStatus(b);
    html = '<p class="rk-hint">' + rkHint(b) + '</p>' +
      '<div class="rk-controls">' +
      `<button id="rkDone" ${st.ok ? '' : 'disabled'}>✅ Done</button>` +
      `<button id="rkDraw">${b.pool_count ? 'Draw' : 'Pass'}</button>` +
      '<button id="rkReset">Reset</button>' +
      `<button id="rkSort">Sort by ${RK_.sortMode === 'colour' ? 'number' : 'colour'}</button></div>`;
  }
  document.getElementById('rkActions').innerHTML = html;
  const log = document.getElementById('rkLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('rkJoin'); else hide('rkJoin');
  if (lobby && b.is_player) show('rkNpc'); else hide('rkNpc');
  if (lobby && b.is_player) show('rkRounds'); else hide('rkRounds');
  if (lobby && b.is_player) show('rkStart'); else hide('rkStart');
  if (b.phase === 'game_end' && !RK_.replaying) show('rkRematch');
  else hide('rkRematch');
  show('rkHowTo');
  show('rkRulebook');
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('rkDone', () => {
    if (RK_.stage)
      rkMove('act', {choice: 'play', table: RK_.stage.sets});
  });
  on('rkDraw', () => rkMove('act', {choice: 'draw'}));
  on('rkReset', () => { RK_.stage = null; RK_.stageKey = ''; rkStageChanged(); });
  on('rkSort', () => {
    RK_.sortMode = RK_.sortMode === 'colour' ? 'number' : 'colour';
    rkStageChanged();
  });
  rkFlights(b, flightSnaps, flightSeats);
  RK_.prevBoard = b;
}

async function rkMove(action, extra) {
  if (RK_.pending || RK_.replaying) return;
  RK_.pending = true;
  const body = Object.assign({chat_id: RK_.chat_id, action: action,
    init_data: RK_.init}, extra || {});
  let r;
  try {
    r = await rkApi('/api/rummikub/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { RK_.pending = false; rkLog('⛔ move failed'); return; }
  RK_.pending = false;
  if (r.error) rkLog('⛔ ' + r.error);
  RK_.stage = null; RK_.stageKey = ''; RK_.selected.clear();
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    rkReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { RK_.board = r.game || r.board; rkRender(); }
  else rkRefresh();
}
function rkReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { RK_.board = b; },
    render: rkRender,
    maxTotalMs: RK_REPLAY_MAX_MS,
    onStart: () => { RK_.replaying = true; },
    onDone: () => { RK_.replaying = false; }});
}
async function rkRefresh() {
  if (!RK_.chat_id || RK_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(RK_.chat_id) +
    '&init_data=' + encodeURIComponent(RK_.init);
  let r;
  try { r = await rkApi('/api/rummikub/game' + q); }
  catch (e) { rkLoadError(); return; }
  if (r.game) {
    RK_.board = r.game;
    try { rkRender(); } catch (e) { rkLoadError(); }
  } else rkLoadError();
}
function rkSchedule() {
  if (RK_.retry) clearTimeout(RK_.retry);
  RK_.retry = setTimeout(rkLoad, window.retryMs(RK_));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries.
function rkLoadError() {
  if (!RK_.board) {
    document.getElementById('rkTurn').textContent =
      '🧱 Rummikub — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  rkSchedule();
}
async function rkSelect(chat_id) {
  if (!chat_id) return;
  RK_.chat_id = chat_id;
  if (RK_.timer) clearInterval(RK_.timer);
  RK_.timer = setInterval(rkRefresh, 3000);
  await rkRefresh();
}
async function rkLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('rummikub') &&
      document.getElementById('rummikub').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router loaded, and
  // say we are loading straight away.
  document.getElementById('rummikub').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'rummikub'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('rkTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  RK_.init = tg.init;
  if (!RK_.board) {
    document.getElementById('rkTurn').textContent =
      '🧱 Rummikub — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = rkChatId(tg.start) || rkChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || rkChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await rkApi('/api/rummikub/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await rkSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await rkApi('/api/rummikub/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await rkSelect(pref);
      else {
        const cr = await rkApi('/api/rummikub/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await rkSelect(cr.game.chat_id || pref);
        else { rkLog('⛔ ' + (cr.error || 'create failed')); rkLoadError(); }
      }
    } else document.getElementById('rkTurn').textContent =
      'Send /rummikub in a chat to start.';
  } catch (e) { rkLoadError(); }
}
function rkOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function rkWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('rkJoin', () => rkMove('join'));
  on('rkNpc', () => rkMove('join_npc'));
  on('rkRounds', () => rkMove('rounds'));
  on('rkStart', () => rkMove('start'));
  on('rkRematch', () => rkMove('rematch'));
  on('rkHowTo', () => rkOpen(RK_HOW_TO_PLAY_URL));
  on('rkRulebook', () => rkOpen(RK_RULEBOOK_URL));
  ['rkMain', 'rkPlayers'].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener('click', ev => {
      if (!RK_.stage || RK_.pending || RK_.replaying) return;
      const tile = ev.target.closest('button[data-rk-tid]');
      const setEl = ev.target.closest('[data-rk-set]');
      const rackEl = ev.target.closest('[data-rk-rack]');
      if (tile && ev.target.closest('.rk-table, .rk-rack')) {
        const tid = parseInt(tile.dataset.rkTid, 10);
        if (RK_.selected.has(tid)) RK_.selected.delete(tid);
        else RK_.selected.add(tid);
        rkStageChanged();
        return;
      }
      if (setEl && RK_.selected.size) {
        const dest = setEl.dataset.rkSet;
        rkMoveSelected(dest === 'new' ? 'new' : parseInt(dest, 10));
        return;
      }
      if (rackEl && RK_.selected.size) rkMoveSelected('rack');
    });
  });
}
rkWire();
rkLoad();
