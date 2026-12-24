const RNG = {chat_id: null, init: '', board: null, timer: null, card: null, me: 0, replaying: false, prevBoard: null};
// NPC replay ticks: one NPC turn is 2-3 frames (roll/reroll/deploy or
// a tactic), but up to three NPCs can act back to back (~10 frames).
// Cap the whole replay at this budget - the shared stepper shrinks
// the per-frame tick to fit (floor 300ms). Tune here.
const RN_REPLAY_MAX_MS = 5600;

const RN_HOW_TO_PLAY_URL = 'https://youtu.be/l89gewMT6uQ?si=W345viv6T7_pu5rg';

const RN_TACTIC_POS = {1: [737, 2], 2: [737, 280], 3: [942, 2], 4: [942, 280],
  5: [2, 722], 6: [412, 722], 7: [207, 722], 8: [617, 722], 9: [822, 722],
  10: [1147, 2], 11: [1147, 280], 12: [1147, 558]};
const RN_CASTLE_POS = {2: [2, 383], 3: [110, 383], 4: [218, 383], 5: [326, 383],
  6: [494, 2], 7: [218, 489], 8: [494, 320], 9: [110, 489], 10: [494, 108],
  11: [2, 489], 12: [494, 214]};
const RN_SOLDIER_POS = [399, 489, 387, 289, 387, 200, 472, 489];
// Player colours, in seat order: red, blue, orange, white. Each pair is the
// top-left of the small soldier meeple in rumblenation-tokens.webp (104px
// cells), measured off the sheet: red (399,489), blue (387,289),
// orange (387,200), white (472,489). FB-0066: the old array had only
// red/blue and the first entry (472,489) was actually the white meeple,
// so player 0's icon was white.
const RN_COLORS = ['red', 'blue', 'orange', 'white'];
const RN_DIE_POS = {1: [1, 1], 2: [78, 1], 3: [1, 78], 4: [78, 78], 5: [155, 1], 6: [155, 78]};

function rnLog(s) { const e = document.getElementById('rnLog'); if (e) e.textContent += s + '\n'; }
function rnApi(path, opts) { return window.apiJson(path, opts); }
function rnChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('rumblenation')) s = s.slice(12);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function rnSchedule() {
  if (RNG.retry) clearTimeout(RNG.retry);
  RNG.retry = setTimeout(rnLoad, window.retryMs(RNG));
}
// Never-blank loader: any load failure shows a message and
// retries, instead of an empty Mini App (FB-0355 pattern).
function rnLoadError() {
  if (!RNG.board) {
    document.getElementById('rnTurn').textContent =
      '⚔️ Rumble Nation — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  rnSchedule();
}
async function rnLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('rumblenation') &&
      document.getElementById('rumblenation').classList.contains('hidden'))
    return;
  // Never-blank loader (FB-0355 Solstis pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request used to leave a blank panel, no hint at all.
  document.getElementById('rumblenation').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'rumblenation'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('rnTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  RNG.init = tg.init;
  RNG.me = tg.id;
  if (!RNG.board) {
    document.getElementById('rnTurn').textContent =
      '⚔️ Rumble Nation — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = rnChatId(tg.start) || rnChatId(qp.get('app')) ||
               parseInt(qp.get('chat_id'), 10) || rnChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct create lookup for this chat.
  let mine = [];
  try {
    const r = await rnApi('/api/rumblenation/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await rnSelect(pick.chat_id);
    else if (pref) {
      const cr = await rnApi('/api/rumblenation/create', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})
      });
      if (cr.game) await rnSelect(cr.game.chat_id);
      else { rnLog('⛔ ' + (cr.error || 'create failed')); rnLoadError(); }
    } else {
      document.getElementById('rnTurn').textContent =
        'No Rumble Nation game yet — send /rumblenation in a chat.';
    }
  } catch (e) { rnLoadError(); }
}
async function rnSelect(chat_id) {
  RNG.chat_id = chat_id;
  await rnRefresh();
  if (RNG.timer) clearInterval(RNG.timer);
  RNG.timer = setInterval(rnRefresh, 3000);
}
async function rnRefresh() {
  if (!RNG.chat_id || RNG.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(RNG.chat_id) + '&init_data=' + encodeURIComponent(RNG.init);
  let r;
  try { r = await rnApi('/api/rumblenation/game' + q); }
  catch (e) { rnLoadError(); return; }
  if (r.game) {
    RNG.board = r.game;
    try { rnRender(); } catch (e) { rnLoadError(); }
  } else rnLoadError();
}
async function rnMove(action, extra) {
  if (RNG.replaying) return; // input locked while the NPC turn ticks through
  const body = Object.assign({chat_id: RNG.chat_id, action: action, init_data: RNG.init}, extra || {});
  const r = await rnApi('/api/rumblenation/move', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  if (r.error) rnLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // Events log after the replay: the log would spoil the very
    // deployments the ticks are showing.
    rnReplay(r.npc_replay, r.game, r.events || []);
    return;
  }
  if (r.events) r.events.forEach(e => rnLog(e));
  if (r.game) { RNG.board = r.game; RNG.card = null; rnRender(); }
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; RNG.replaying locks input and suppresses the poll.
function rnReplay(frames, finalBoard, events) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { RNG.board = b; },
    render: rnRender,
    maxTotalMs: RN_REPLAY_MAX_MS,
    onStart: () => { RNG.replaying = true; RNG.card = null; },
    onDone: () => {
      RNG.replaying = false;
      RNG.card = null;
      events.forEach(e => rnLog(e));
    }
  });
}
function rnSprite(sheet, pos, w, h, sheetW, sheetH) {
  return 'width:' + w + 'px;height:' + h + 'px;background-image:url(/assets/rumblenation/images/rumblenation-' +
    (sheet === 'card' ? 'cards' : sheet === 'token' ? 'tokens' : 'dice') +
    '.webp);background-size:' + Math.round(sheetW * (w / (sheet === 'card' ? 201 : sheet === 'token' ? 104 : 75))) +
    'px ' + Math.round(sheetH * (w / (sheet === 'card' ? 201 : sheet === 'token' ? 104 : 75))) +
    'px;background-position:' + (-pos[0] * (w / (sheet === 'card' ? 201 : sheet === 'token' ? 104 : 75))) +
    'px ' + (-pos[1] * (w / (sheet === 'card' ? 201 : sheet === 'token' ? 104 : 75))) + 'px';
}
function rnCard(c, playable) {
  const pos = RN_TACTIC_POS[c.id] || [2, 722];
  const selected = RNG.card === c.id;
  return '<div class="rncardwrap"><button type="button" data-rn-tactic="' + c.id + '" class="rncard btn' +
    (c.used_by !== null ? ' rnused' : '') + (selected ? ' rnselected' : '') +
    '" aria-pressed="' + selected + '" ' + (playable ? 'data-card="' + c.id + '"' : 'disabled') +
    ' style="' + rnSprite('card', pos, 64, 87, 1350, 998) +
    '" title="' + escapeHtml(c.name + ': ' + c.text) + '"></button>' +
    '<div class="rncardcap"><b>' + escapeHtml(c.name) + '</b><br>' +
    (c.used_by !== null ? 'Used · ' : '') + escapeHtml(c.text) + '</div></div>';
}
// FB-0094: the header line alone did not make it clear whose turn it
// is (one dense line, and the player rows carry no turn marker). A big
// banner with the current player's name in their colour sits above the
// header, and the current player's reserve row gets an amber border +
// glow + a turn badge. flip7.html is shared, so this CSS is injected
// by rumblenation.js itself.
function rnTurnStyle() {
  if (document.getElementById('rnTurnStyle')) return;
  const s = document.createElement('style');
  s.id = 'rnTurnStyle';
  s.textContent = '.rnturnbanner{display:flex;align-items:center;justify-content:center;' +
    'gap:6px;background:#1e293b;border:2px solid #f59e0b;border-radius:10px;' +
    'padding:8px 12px;margin:6px 0;font-size:18px;font-weight:900;text-align:center;' +
    'box-shadow:0 0 0 2px #f59e0b33,0 2px 10px #0008}' +
    '.rnturnbanner .rnturnname{font-size:20px}' +
    '.rnreserve.rnturn{border:2px solid #f59e0b;' +
    'box-shadow:0 0 0 2px #f59e0b55,0 0 12px #f59e0b66;background:#1e293b}' +
    '.rnturnbadge{display:inline-block;background:#f59e0b;color:#111;' +
    'border-radius:999px;padding:1px 8px;font-size:11px;font-weight:900}' +
    // FB-0101: one shared map — say so above the board, or the meeples of
    // every player on each castle read as soldiers landing on the other
    // player's map (the physical game has a map per player).
    '.rnsharednote{text-align:center;font-size:13px;color:#e2e8f0;' +
    'background:#0f172a;border:1px solid #334155;border-radius:8px;' +
    'padding:5px 8px;margin:0 0 6px}';
  if (document.head) document.head.appendChild(s);
}
function rnTurnBanner(g) {
  if (g.actor === null || g.actor === undefined) return '';
  const p = g.players[g.actor];
  if (!p) return '';
  if (RNG.replaying)
    return '<div class="rnturnbanner">🤖 <span class="rnturnname rn' + RN_COLORS[g.actor] +
      '">' + escapeHtml(p.name) + '</span> is playing… tap to skip</div>';
  const mine = p.user_id === RNG.me;
  return '<div class="rnturnbanner">👉 <span class="rnturnname rn' + RN_COLORS[g.actor] +
    '">' + escapeHtml(p.name) + '</span>' + (mine ? ' — your move' : '') + '</div>';
}
function rnReserve(g) {
  return '<div class="rnreserves">' + g.players.map((p, i) => {
    const pos = [RN_SOLDIER_POS[i * 2], RN_SOLDIER_POS[i * 2 + 1]];
    const active = g.actor === i;
    return '<span class="rnreserve' + (active ? ' rnturn' : '') + '"><span class="rnmeeple" data-rn-reserve="' + i + '" style="' +
      rnSprite('token', pos, 22, 22, 687, 593) + '"></span> <span class="rnname rn' +
      RN_COLORS[i] + '">' + escapeHtml(p.name) + '</span><span class="rnstock"><b>' + p.stock +
      '</b> in reserve</span>' +
      (active ? ' <span class="rnturnbadge">▶ ' +
        (p.user_id === RNG.me ? 'your turn' : 'turn') + '</span>' : '') + '</span>';
  }).join('') + '</div>';
}
// FB-0061 follow-up: the castle number tokens were fixed 44px while the
// region centres are %-based, so at phone width the closest pairs
// overlapped (Odawara-Inabayama are 32.8px apart at 360px wide,
// Kyo-Yoshida 39.5px — both under the 44px token). The token is nested
// inside .rnregion, so a CSS % would resolve against the region, not
// the board: size it in JS from the board width instead, 8% of the
// board capped at 44px (28px at 360px, 31px at 390px, 44px on desktop).
// rnRender runs every 3s, so a rotation re-measures. Falls back to 44px
// when the board is not measurable (hidden / not yet in the DOM).
function rnCastleDiam() {
  const el = document.getElementById('rnBoard');
  const w = el ? el.clientWidth : 0;
  if (!w) return 44;
  return Math.max(24, Math.min(44, Math.floor(Math.min(w, 680) * 0.08)));
}
function rnRegion(r, g, idx) {
  const castle = r.castle;
  const d = rnCastleDiam();
  const h = Math.round(d * 43 / 44);
  const tok = castle && RN_CASTLE_POS[castle]
    ? '<span class="rncastle" style="' + rnSprite('token', RN_CASTLE_POS[castle], d, h, 687, 593) + '"></span>'
    : '<span class="rncastle rnempty" style="width:' + d + 'px;height:' + h + 'px"></span>';
  let troops = '';
  for (let p = 0; p < g.players.length; p++) {
    const n = r.troops[p] + r.reinforce[p];
    if (!n) continue;
    const pos = [RN_SOLDIER_POS[p * 2], RN_SOLDIER_POS[p * 2 + 1]];
    troops += '<span class="rnmeeples" data-rn-group="' + idx + ':' + p + '" title="' + escapeHtml(g.players[p].name + ': ' + n) + '">' +
      '<span class="rnmeeple" data-rn-meeple="' + idx + ':' + p + '" style="' + rnSprite('token', pos, 22, 22, 687, 593) + '"></span>' +
      '<b class="rncount rn' + RN_COLORS[p] + '">' + n + '</b></span>';
  }
  return '<div class="rnregion" style="left:' + r.x + '%;top:' + r.y + '%" title="' +
    escapeHtml(r.name + ' (' + r.title + ') · castle ' + (castle || '—')) + '">' +
    tok + '<span class="rntroops">' + troops + '</span></div>';
}
// Hand->board flights: diff prev vs new troops per region.
// Deploy/tactic soldiers fly reserve -> region (or region ->
// region when a tactic moves them); soldiers sent back fly
// region -> reserve.  White reinforcements, a used tactic card
// and fresh dice have no rendered source, so they pop in.
// Capped so war resolution does not storm.  Never on
// load/lobby or an unchanged poll / card-select re-render.
function rnFlights(g, snaps, reserves) {
  const prev = RNG.prevBoard;
  if (!prev || prev.phase === 'lobby' || g.phase === 'lobby'
      || (prev.players || []).length !== (g.players || []).length)
    return;
  let flights = 0;
  const fly = (dest, snap) => {
    if (dest && snap && flights < 8 && FX.flyTo(dest, snap)) flights++;
    else if (dest) dest.classList.add('rn-pop');
  };
  Object.entries(g.regions || {}).forEach(([idx, r]) => {
    const q = (prev.regions || {})[idx];
    if (!q) return;
    (r.troops || []).forEach((n, p) => {
      const was = (q.troops || [])[p] || 0;
      if (n > was) {
        const dest = document.querySelector(
          `[data-rn-meeple="${idx}:${p}"]`);
        // Source: a region this player just lost soldiers from
        // (tactic move), else their reserve meeple.
        let snap = null;
        Object.entries(prev.regions || {}).forEach(([j, qr]) => {
          const now = ((g.regions[j] || {}).troops || [])[p] || 0;
          if (!snap && ((qr.troops || [])[p] || 0) > now)
            snap = snaps[j + ':' + p];
        });
        fly(dest, snap || reserves[p]);
      } else if (n < was
          && ((g.players[p] || {}).stock || 0)
             > ((prev.players[p] || {}).stock || 0)) {
        // Sent back to stock (Retreat/Rebel): fly home.
        fly(document.querySelector(`[data-rn-reserve="${p}"]`),
            snaps[idx + ':' + p]);
      }
      if (((r.reinforce || [])[p] || 0)
          > ((q.reinforce || [])[p] || 0)) {
        const grp = document.querySelector(
          `[data-rn-group="${idx}:${p}"]`);
        if (grp) grp.classList.add('rn-pop');
      }
    });
  });
  (g.tactics || []).forEach(c => {
    const was = (prev.tactics || []).find(x => x.id === c.id);
    if (was && was.used_by === null && c.used_by !== null) {
      const el = document.querySelector(`[data-rn-tactic="${c.id}"]`);
      if (el) el.classList.add('rn-pop');
    }
  });
  if ((g.dice || []).length
      && JSON.stringify(g.dice) !== JSON.stringify(prev.dice || [])) {
    document.querySelectorAll('[data-rn-die]').forEach((el, i) => {
      el.style.animationDelay = (i * 70) + 'ms';
      el.classList.add('rn-pop');
    });
  }
}
function rnRender() {
  const g = RNG.board;
  if (!g) return;
  rnTurnStyle();
  // Capture flight sources from the outgoing DOM.
  const flightSnaps = FX.snap('[data-rn-meeple]', 'data-rn-meeple');
  const flightReserves = FX.snap('[data-rn-reserve]', 'data-rn-reserve');
  const turn = document.getElementById('rnTurn');
  const board = document.getElementById('rnBoard');
  const actions = document.getElementById('rnActions');
  const join = document.getElementById('rnJoin');
  const start = document.getElementById('rnStart');
  const howto = document.getElementById('rnHowTo');
  const rematch = document.getElementById('rnRematch');
  const roll = document.getElementById('rnRoll');
  const reroll = document.getElementById('rnReroll');
  actions.before(roll, reroll);
  [join, start, howto, rematch, roll, reroll].forEach(el => el.classList.add('hidden'));
  actions.innerHTML = '';
  document.getElementById('rnLog').textContent = (g.log || []).join('\n');
  const names = g.players.map((p, i) => '<span class="rn' + RN_COLORS[i] + '">' +
    escapeHtml(p.name) + '</span> ' + p.score + ' pts · ' + p.stock + ' left · ⚔️' + p.sword).join(' vs ');
  // FB-0098: Annalisa asked to remove the dense header line below the
  // turn banner during play — the banner already says whose turn it
  // is, and the reserve rows show each player's soldiers. The header
  // stays at game end, where there is no banner.
  // (Turn number and points are still on the Telegram board.)
  turn.innerHTML = rnTurnBanner(g) + (
    RNG.replaying && g.phase === 'game_end' ? '🤖 NPC is playing… tap to skip' :
    g.phase === 'game_end' ? '🏆 ' + (g.winner === null ? 'Draw' :
      escapeHtml((g.players[g.winner] || {}).name || 'Winner') + ' wins!') + ' · ' + names :
    '');
  if (g.phase === 'lobby') {
    board.innerHTML = '';
    renderTableLobby(g, RNG.me, {turn, join, start, min: 2, max: 4,
      title: 'Rumble Nation lobby', art: 'rnlobby',
      intro: 'Deploy soldiers and compete for castles on one shared map.'});
    howto.classList.remove('hidden');
    RNG.prevBoard = g;
    return;
  }
  if (g.phase === 'game_end' && !RNG.replaying) rematch.classList.remove('hidden');
  let html = '';
  if (g.phase === 'action' || g.phase === 'select') html += rnReserve(g);
  // FB-0101: one shared map — label it, or every player's meeples on a
  // castle read as soldiers landing on the other player's map.
  html += '<div class="rnsharednote">🗺️ One shared map — every player\'s soldiers are on it, in their colour.</div>';
  html += '<div class="rnboard">';
  Object.entries(g.regions).forEach(([idx, r]) => { html += rnRegion(r, g, idx); });
  html += '</div>';
  if (g.dice.length) {
    html += '<div class="rndice">' + g.dice.map((d, i) => {
      return '<span data-rn-die="' + i + '" style="' + rnSprite('dice', RN_DIE_POS[d], 42, 42, 385, 385) + '"></span>';
    }).join('') + '</div>';
  }
  const canAct = g.can_act && !RNG.replaying;
  const playable = new Set(canAct && g.phase === 'action' ? g.options.map(o => o.card) : []);
  if (!playable.has(RNG.card)) RNG.card = null;
  html += '<div class="rncards">' + g.tactics.map(c => rnCard(c, playable.has(c.id))).join('') + '</div>';
  html += '<div class="rnlegend">🎲 The single die decides the soldiers: ' +
    '1–2 → 1 soldier · 3–4 → 2 soldiers · 5–6 → 3 soldiers</div>';
  board.innerHTML = html;
  // FB-0105: tactic cards are only selectable on your own turn — off-turn
  // tapping used to highlight a card even though no action buttons follow.
  // Frames say the NPC is to act (can_act is true: a human may play
  // its seat); the replay locks input until it settles.
  if (canAct) board.querySelectorAll('[data-card]').forEach(el => el.addEventListener('click', () => {
    const id = Number(el.dataset.card);
    RNG.card = RNG.card === id ? null : id;
    rnRender();
  }));
  rnFlights(g, flightSnaps, flightReserves);
  RNG.prevBoard = g;
  if (!canAct) return;
  if (g.phase === 'action') {
    const cards = RNG.card === null ? [] : g.options.filter(o => o.card === RNG.card);
    if (!cards.length) {
      if (playable.size) actions.innerHTML = '<div class="move-hint">Roll or choose a highlighted tactic.</div>';
      roll.classList.remove('hidden');
      actions.appendChild(roll);
    } else {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'primary'; b.textContent = '↩️ Pick another card';
      b.addEventListener('click', () => { RNG.card = null; rnRender(); });
      actions.appendChild(b);
    }
    cards.forEach(o => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'primary'; b.textContent = o.label;
      b.addEventListener('click', () => rnMove('tactic', {value: o.value}));
      actions.appendChild(b);
    });
  } else if (g.phase === 'select') {
    actions.innerHTML = '<div class="move-hint">Choose a deployment · Dice: ' + g.dice.join(' · ') + '</div>';
    g.deploy.forEach(o => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'primary';
      b.textContent = o.soldiers + (o.soldiers === 1 ? ' soldier' : ' soldiers') + ' → Castle ' + o.castle;
      b.addEventListener('click', () => rnMove('deploy', {die: o.die, castle: o.castle}));
      actions.appendChild(b);
    });
    if (g.rerolls) {
      reroll.classList.remove('hidden');
      actions.appendChild(reroll);
    }
  }
}
document.getElementById('rnJoin').addEventListener('click', () => rnMove('join'));
document.getElementById('rnStart').addEventListener('click', () => rnMove('start'));
document.getElementById('rnHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(RN_HOW_TO_PLAY_URL);
    else window.open(RN_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(RN_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('rnRematch').addEventListener('click', () => rnMove('rematch'));
document.getElementById('rnRoll').addEventListener('click', () => rnMove('roll'));
document.getElementById('rnReroll').addEventListener('click', () => rnMove('reroll'));
rnLoad();
