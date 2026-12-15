const RVG_ = {chat_id: null, init: '', board: null, timer: null, pending: false, retry: null, sig: ''};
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

function rvgApi(path, opts) { return fetch(path, opts).then(r => r.json()); }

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

function rvgGem(piece) {
  if (!piece) return '';
  return `<span class="rv-gem" style="${rvgGemPos(piece)}" title="${escapeHtml(piece.color)} ${escapeHtml(piece.shape)}"></span>`;
}

function rvgRiver(b) {
  const allowed = {};
  if (b.pending && b.pending.kind === 'pick_place') {
    (b.pending_options || []).forEach(o => {
      if (o.id[0] === 'p' && o.enabled !== false) allowed[parseInt(o.id.slice(1), 10)] = 'rv-target';
    });
  }
  if (b.pending && b.pending.kind === 'pick_take') {
    const place = b.pending.place;
    if (place - 1 >= 0) allowed[place - 1] = 'rv-adj';
    if (place + 1 < (b.river || []).length) allowed[place + 1] = 'rv-adj';
  }
  return (b.river || []).map((t, i) => {
    const si = RVG_SHAPE_INDEX[t.shape];
    const cls = allowed[i] || '';
    // FB-0239: tile/board art via CSS classes, not inline dynamic URLs —
    // web_assets only serves assets referenced literally, so tile${si}.png
    // inline 404'd and the river tiles never showed their BGA art.
    return `<div class="rv-tile rv-tile${si} ${cls}">
      <span class="rv-tilelabel">${i + 1}</span>
      <div class="rv-gems">${(t.gems || []).map(rvgGem).join('')}</div>
    </div>`;
  }).join('');
}

function rvgLake(b) {
  return `<div class="rv-lakebox" style="background-image:url(/assets/rivervalleyglassworks/lake.png)">
    <div class="rv-lakegems">${(b.lake || []).map(rvgGem).join('')}</div>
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
      gems += `<span class="rv-gem rv-boardgem" style="left:${left}%;top:${top}%;${rvgGemPos(gem)}" title="${escapeHtml(gem.color)} ${escapeHtml(gem.shape)}"></span>`;
    });
  }
  const overflow = (p.overflow || []).length
    ? `<div class="rv-overflow">${(p.overflow || []).map(rvgGem).join('')}</div>` : '';
  return `<div class="rv-board rv-board${bi}">${gems}${overflow}</div>`;
}

function rvgPlayer(p, b, i) {
  const sc = p.score || {};
  return `<div class="rv-player ${i === b.current ? 'rv-active' : ''}">
    <div class="rv-handlabel">${escapeHtml(p.name)}'s hand (max 5)${p.npc ? ' 🤖' : ''}</div>
    <div class="rv-hand">${(p.satchel || []).map(rvgGem).join('') || '<span class="rv-hint">empty</span>'}</div>
    <div class="rv-handlabel">${escapeHtml(p.name)}'s glassworks</div>
    ${rvgGlassworks(p, i)}
    <div class="rv-line">Glass on board: ${p.inventory}/17 · Overflow: ${(p.overflow || []).length} × -3 · Score so far: ${sc.total || 0} (rows ${sc.rows || 0} + cols ${sc.columns || 0})</div>
  </div>`;
}

function rvgRender() {
  const b = RVG_.board;
  if (!b) return;
  // FB-0228: the 3s poll re-rendered the whole board (river tiles,
  // lake, glassworks) even when nothing changed — that repaint is the
  // flicker. Skip the render when the board is identical (Artichokes
  // sig pattern).
  const sig = JSON.stringify(b);
  if (sig === RVG_.sig) return;
  RVG_.sig = sig;
  const turn = document.getElementById('rvTurn');
  const me = b.me || 0;
  const cur = (b.current !== null && b.current !== undefined) ? (b.players[b.current] || {}).name : '';
  turn.innerHTML = `<b>🫙 River Valley Glassworks</b> — round ${b.round || 1}` +
    (b.triggered ? ' — <span class="rv-trig">end triggered</span>' : '') +
    (cur ? ` — ${b.can_act ? 'your move' : escapeHtml(cur)}` : '');

  const main = document.getElementById('rvMain');
  // FB-0239: river tiles flow into the lake in one strip, as on BGA.
  main.innerHTML = `<div class="rv-water"><div class="rv-tiles">${rvgRiver(b)}</div>${rvgLake(b)}</div>`;

  const players = document.getElementById('rvPlayers');
  players.innerHTML = (b.players || []).map((p, i) => rvgPlayer(p, b, i)).join('');

  const actions = document.getElementById('rvActions');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length + '/' + (b.max_players || 5) + ').</p>';
  } else if (b.phase === 'game_end') {
    html = '<b>🏁 Game over</b><br>' + (b.scores || []).map((s, i) =>
      `${i === 0 ? '🥇 ' : ''}${escapeHtml(s.name)}: ${s.score} (rows ${s.rows} + cols ${s.columns} ${s.overflow})`).join('<br>');
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!b.can_act) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = (b.pending_options || []).filter(o => o.enabled !== false).map(o =>
      `<button id="rvAct" data-act="${escapeHtml(o.id)}">${escapeHtml(o.label)}</button>`).join('');
  }
  actions.innerHTML = html;

  const log = document.getElementById('rvLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');

  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('rvJoin'); else hide('rvJoin');
  if (lobby && b.is_player) show('rvNpc'); else hide('rvNpc');
  if (lobby && b.is_player) show('rvStart'); else hide('rvStart');
  if (b.phase === 'game_end') show('rvRematch'); else hide('rvRematch');
  if (lobby) show('rvHowTo'); else hide('rvHowTo');
}

async function rvgMove(action, extra) {
  if (RVG_.pending) return;
  RVG_.pending = true;
  const body = Object.assign({chat_id: RVG_.chat_id, action: action, init_data: RVG_.init}, extra || {});
  let r;
  try { r = await rvgApi('/api/rivervalleyglassworks/move', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}); }
  catch (e) { RVG_.pending = false; rvgLog('⛔ move failed'); return; }
  RVG_.pending = false;
  if (r.error) rvgLog('⛔ ' + r.error);
  if (r.game || r.board) { RVG_.board = r.game || r.board; rvgRender(); }
  else rvgRefresh();
}

async function rvgRefresh() {
  if (!RVG_.chat_id) return;
  const q = '?chat_id=' + encodeURIComponent(RVG_.chat_id) + '&init_data=' + encodeURIComponent(RVG_.init);
  let r;
  try { r = await rvgApi('/api/rivervalleyglassworks/game' + q); }
  catch (e) { rvgSchedule(); return; }
  if (r.game) { RVG_.board = r.game; rvgRender(); }
  else rvgSchedule();
}

function rvgSchedule() {
  if (RVG_.retry) clearTimeout(RVG_.retry);
  RVG_.retry = setTimeout(rvgLoad, 5000);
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
  if (!tg.id) {
    document.getElementById('rvTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  // FB-0226: only load when this game's panel is the routed one (Café
  // Baras pattern) — otherwise opening e.g. Flip 7 (startapp=<chat>)
  // would fall through to creating an RVG game in that chat.
  const route = String(tg.start || new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('rvg') && !route.startsWith('rivervalleyglassworks') &&
      document.getElementById('rivervalleyglassworks').classList.contains('hidden')) return;
  RVG_.init = tg.init;
  const qp = new URLSearchParams(location.search);
  const pref = rvgChatId(tg.start) || rvgChatId(qp.get('app')) || parseInt(qp.get('chat_id'), 10) || rvgChatId(tg.chat_instance);
  let r;
  try { r = await rvgApi('/api/rivervalleyglassworks/mygames?init_data=' + encodeURIComponent(tg.init)); }
  catch (e) { rvgSchedule(); return; }
  const mine = r.games || [];
  const pick = mine.find(g => g.chat_id === pref) || mine.find(g => g.phase !== 'game_end') || mine[0];
  if (pick) await rvgSelect(pick.chat_id || pref);
  else if (pref) {
    const spec = await rvgApi('/api/rivervalleyglassworks/game?chat_id=' + encodeURIComponent(pref) + '&init_data=' + encodeURIComponent(tg.init));
    if (spec.ok) await rvgSelect(pref);
    else {
      const cr = await rvgApi('/api/rivervalleyglassworks/create', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await rvgSelect(cr.game.chat_id || pref);
      else rvgLog('⛔ ' + (cr.error || 'create failed'));
    }
  } else document.getElementById('rvTurn').textContent = 'Send /rvg in a chat to start.';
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
    if (btn.id === 'rvAct') rvgMove('act', {choice: btn.dataset.act});
  });
}

rvgWire();
rvgLoad();
