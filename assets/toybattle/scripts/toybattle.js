const TBG = {user_id: 0, chat_id: null, board: null, timer: null, retry: null, init: '', selected: null, replaying: false, prevBoard: null, animNext: false, rackMem: {}};
// NPC replay ticks: a plain NPC placement/draw is 2 frames (no
// replay); ticks only show when a pending chain follows (captain
// extra placement, jumbo, recall), typically 3-5 frames - flat
// 700ms pacing, no cap needed.
const TB_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=O2HjOQUFAio';
// Troop special abilities, worded from the Toy Battle rules (same strings
// as TROOP_ABILITIES in toybattle.py). Used until the board JSON serves
// troop_abilities (see tbAbility); keep the two in sync.
const TB_ABILITIES = {
  1: 'Draw 2 troops', 2: 'Place 1 extra troop', 3: 'Discard an adjacent enemy troop',
  4: 'Ignores connection', 5: 'Discard a random enemy rack troop', 6: 'Draw 1 troop',
  7: 'No special ability', 8: 'Joker: covers any enemy troop, can be covered by any troop'
};
function tbAbility(type) {
  const m = (TBG.board && TBG.board.troop_abilities) || TB_ABILITIES;
  return m[type] || m[String(type)] || '';
}

function tbLog(s) {
  const e = document.getElementById('tbLog');
  if (e) e.textContent += s + '\n';
}
// FB-0095/FB-0096: styling lives here, not in flip7.html (shared file).
// Turn banner, current-player badge, recent-moves box, wait note.
function tbInjectStyle() {
  if (document.getElementById('tbStyle')) return;
  const st = document.createElement('style');
  st.id = 'tbStyle';
  st.textContent = '.tbbanner{font-size:18px;font-weight:800;border-radius:10px;padding:9px 12px;' +
    'margin-bottom:8px;text-align:center}.tbbanner.tbmyturn{background:#14532d;color:#dcfce7;' +
    'border:2px solid #22c55e}.tbbanner.tbnpc{background:#3b0764;color:#f3e8ff;border:2px solid #a855f7}' +
    '.tbbanner.tbwait{background:#1e293b;color:#cbd5e1;border:2px solid #475569}' +
    '.tbturnbadge{display:inline-block;font-size:11px;font-weight:800;border-radius:999px;' +
    'padding:1px 8px;margin-left:6px;background:#f59e0b;color:#111;vertical-align:middle}' +
    '.tbturnbadge.tbmine{background:#22c55e;color:#052e16}' +
    '.tbrecent{background:#0f172a99;border:1px solid #334155;border-radius:10px;padding:7px 10px;' +
    'margin-bottom:8px;font-size:13px;line-height:1.45}.tbrecent b{display:block;font-size:12px;' +
    'color:#94a3b8;margin-bottom:2px}.tbackrow.tbnotmine .tbrack{opacity:.55}' +
    '.tbwaitnote{font-size:12px;font-weight:700;color:#fbbf24;margin-top:5px}' +
    '.tbpendinghint{font-size:13px;font-weight:700;color:#fbbf24;margin:6px 0;line-height:1.4}';
  document.head.appendChild(st);
}
// The viewer is the actor only when the current/pending player is them.
// NOTE: bot.py sets can_act true while the NPC acts too (anyone may play
// for the NPC), so can_act alone must NOT gate the viewer's rack —
// otherwise during the NPC's turn the viewer can "select" their own toys
// and the app tries to place the NPC's troop at that index (FB-0096c).
function tbIsMyTurn(g) {
  const a = g.actor;
  // Frames say the NPC is to act (a human may play its seat), and
  // the final frame already names the viewer; the replay locks
  // input until it settles either way.
  return a !== null && a !== undefined && g.players[a] &&
         g.players[a].user_id === TBG.user_id && !TBG.replaying;
}
function tbApi(path, opts) { return window.apiJson(path, opts); }
function tbChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('toybattle')) s = s.slice(9);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function tbSchedule() {
  if (TBG.retry) clearTimeout(TBG.retry);
  TBG.retry = setTimeout(tbLoad, window.retryMs(TBG));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries instead of an empty Mini App.
function tbLoadError() {
  if (!TBG.board) {
    document.getElementById('tbTurn').textContent =
      '🎯 Toy Battle — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  tbSchedule();
}
async function tbLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('toybattle') &&
      document.getElementById('toybattle').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away.
  document.getElementById('toybattle').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'toybattle'; } catch (e) {}
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🎯 Toy Battle';
  if (!tg.id) {
    document.getElementById('tbTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  TBG.user_id = tg.id;
  TBG.init = tg.init;
  if (!TBG.board) {
    document.getElementById('tbTurn').textContent =
      '🎯 Toy Battle — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = tbChatId(tg.start) || tbChatId(qp.get('app')) ||
               parseInt(qp.get('chat_id'), 10) || tbChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct create lookup for this chat (create returns the
  // existing game when one is already running there).
  let mine = [];
  try {
    const r = await tbApi('/api/toybattle/mygames?init_data=' + encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) || mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await tbSelect(pick.chat_id || pref);
    else if (pref) {
      const cr = await tbApi('/api/toybattle/create', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})
      });
      if (cr.game) await tbSelect(cr.game.chat_id || pref);
      else tbLoadError();
    } else {
      document.getElementById('tbTurn').textContent = 'No Toy Battle game yet — send /toybattle in a chat.';
    }
  } catch (e) { tbLoadError(); }
}
async function tbSelect(chat_id) {
  if (!chat_id) return;
  TBG.chat_id = chat_id;
  if (TBG.timer) clearInterval(TBG.timer);
  TBG.timer = setInterval(tbRefresh, 3000);
  await tbRefresh();
}
async function tbRefresh() {
  if (!TBG.chat_id || TBG.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(TBG.chat_id) + '&init_data=' + encodeURIComponent(TBG.init);
  let r;
  try { r = await tbApi('/api/toybattle/game' + q); }
  catch (e) { tbLoadError(); return; }
  if (r.game) {
    TBG.board = r.game;
    try { tbRender(); } catch (e) { tbLoadError(); }
  } else tbLoadError();
}
async function tbMove(action, extra) {
  if (TBG.replaying) return; // input locked while the NPC turn ticks through
  const body = Object.assign({chat_id: TBG.chat_id, action: action, init_data: TBG.init}, extra || {});
  let r;
  try {
    r = await tbApi('/api/toybattle/move', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
    });
  } catch (e) { tbLog('⛔ move failed'); return; }
  if (r.error) tbLog('⛔ ' + r.error);
  if (r.game) TBG.animNext = true; // own move / replay frames animate
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // Events log after the replay: the log would spoil the very
    // placements the ticks are showing.
    tbReplay(r.npc_replay, r.game, r.events || []);
    return;
  }
  if (r.events) r.events.forEach(e => tbLog(e));
  if (r.game) { TBG.board = r.game; TBG.selected = null; tbRender(); }
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; TBG.replaying locks input and suppresses the poll.
function tbReplay(frames, finalBoard, events) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { TBG.board = b; },
    render: tbRender,
    onStart: () => { TBG.replaying = true; TBG.animNext = true; TBG.selected = null; },
    onDone: () => {
      TBG.replaying = false;
      TBG.selected = null;
      events.forEach(e => tbLog(e));
    }
  });
}
function tbTile(type, owner, extraClass, data) {
  const col = ((Number(type) || 1) - 1) % 12;
  const row = Number(owner) === 1 ? 100 : 0;
  const name = escapeHtml(TBG.board.troop_names[type] || type);
  const ab = escapeHtml(tbAbility(type));
  return '<span class="tbtile ' + (extraClass || '') + '" ' + (data || '') + ' style="background-position:' +
         (col / 11 * 100) + '% ' + row + '%" title="' + name + (ab ? ' — ' + ab : '') +
         '"></span>';
}
function tbBase(b, data, g) {
  const top = data.top;
  const legal = g.legal && Object.values(g.legal).some(list => list.map(String).includes(String(b)));
  // FB-0180: during a jumbo/recall pending the option values are the
  // target bases — those glow and are tappable on the board too.
  const pendTargets = (g.pending && (g.pending.kind === 'jumbo' || g.pending.kind === 'recall'))
    ? (g.options || []).map(o => String(o.value)) : [];
  const isTarget = pendTargets.includes(String(b));
  const placeable = TBG.selected !== null &&
    (g.legal[String(TBG.selected)] || []).map(String).includes(String(b));
  const cls = 'tbbase' + (legal || isTarget ? ' tblegal' : '') + (data.special ? ' tbspecial' : '') +
              (placeable || isTarget ? ' tbplaceable' : '');
  let inner = '';
  if (top) inner = tbTile(top.type, top.owner, 'tbonboard', 'data-tb-top="' + b + '"') +
    (data.height > 1 ? '<span class="tbheight">' + data.height + '</span>' : '');
  else inner = '<span class="tbemptybase">' + (data.special ? '★' : '') + '</span>';
  if (String(b) === '1' || String(b) === '41') inner += '<span class="tbhq">HQ ' + b + '</span>';
  else inner += '<span class="tbbasenum">' + b + '</span>';
  const sel = placeable ? ' tbselected' : '';
  return '<div class="' + cls + sel + '" style="top:' + data.top_pos + '%;left:' + data.left_pos +
         '%" data-base="' + b + '" title="Base ' + b + (placeable ? ' — tap to place here' : '') +
         (isTarget ? ' — tap to choose this base' : '') + '">' + inner + '</div>';
}
function tbMedal(m, data) {
  // assets/toybattle/images/toybattle-medals.webp has two frames: gold star (claimed medal)
  // and an empty slot. Any claimed medal shows the star; the owner's
  // colour ring tells whose it is. Unclaimed spots show the empty slot.
  const owner = data.owner;
  const claimed = owner !== null && owner !== undefined;
  const bg = claimed ? 'background-position:0 0' : 'background-position:100% 0';
  const cls = 'tbmedal' + (claimed ? ' tbclaimed tb' + (Number(owner) === 0 ? 'blue' : 'red')
                                   : ' tbunclaimed');
  return '<span class="' + cls + '" data-tb-medal="' + m + '" style="top:' + data.top + '%;left:' + data.left + '%;' + bg +
         '" title="Medal ' + m + ': ' + (claimed ? 'claimed by ' +
         escapeHtml((TBG.board.players[owner] || {}).name || '') : 'unclaimed') + '"></span>';
}
function tbRack(p, me, g, idx) {
  const tiles = [];
  const n = Math.max(8, p.rack_count);
  const myTurn = tbIsMyTurn(g);
  for (let i = 0; i < n; i++) {
    const type = p.rack[i];
    // FB-0096 (c): only the viewer's own turn makes their toys tappable.
    // During the NPC's turn (incl. its pending choice) the rack is plain
    // display — no buttons, no tap-to-place.
    // FB-0180: a captain pending ("place 1 extra troop") is the viewer's
    // turn too — the rack stays tappable so the extra troop is picked by
    // tapping it, then tapping a glowing base, instead of a wall of
    // "Place X → N" buttons. g.legal is served during the pending and
    // matches the captain option values (idx-base).
    const captain = g.pending && g.pending.kind === 'captain';
    const can = me && myTurn && (!g.pending || captain) && (g.legal[String(i)] || []).length;
    if (type === undefined) tiles.push('<span class="tback"></span>');
    else if (!me) tiles.push('<span class="track"><span class="tback"></span></span>');
    else {
      const sel = TBG.selected === i ? ' tbselected' : '';
      const inner = can
        ? '<button type="button" class="track" data-index="' + i + '" title="' +
          escapeHtml(g.troop_names[type] || type) + ' — ' + escapeHtml(tbAbility(type)) + '">' +
          tbTile(type, idx) + '</button>'
        : '<span class="track">' + tbTile(type, idx) + '</span>';
      tiles.push('<span class="tbtoy' + sel + '" data-tb-rack="' + idx + ':' + type + '">' + inner +
        '<span class="tbtoyname">' + escapeHtml(g.troop_names[type] || type) + '</span>' +
        '<span class="tbtoyability">' + escapeHtml(tbAbility(type)) + '</span></span>');
    }
  }
  return tiles.join('');
}
// Rack -> base flights: a placed troop flies from the viewer's
// rack (or, for the NPC whose rack types are hidden, from its
// rack row) onto its base; drawn troops pop into the rack, a
// recalled troop flies back, a discarded one flashes its base.
// Diff prev vs new board, sources captured before the rebuild
// (Harmonies pattern).  Only own-move and NPC-replay renders
// animate -- never load, lobby or poll.
function tbCaptureSrc() {
  const rack = {};
  document.querySelectorAll('[data-tb-rack]').forEach(el => {
    const k = el.getAttribute('data-tb-rack');
    const snap = FX.snapEl(el.querySelector('.tbtile') || el);
    if (snap) {
      (rack[k] = rack[k] || []).push(snap);
      TBG.rackMem[k] = snap;
    }
  });
  return {rack: rack,
    tops: FX.snap('[data-tb-top]', 'data-tb-top'),
    rows: FX.snap('[data-tb-rackrow]', 'data-tb-rackrow')};
}
function tbFlights(g, src) {
  const prev = TBG.prevBoard;
  if (!prev || prev.phase === 'lobby' || g.phase === 'lobby') return;
  const pop = el => {
    if (el && !FX.reduced()) el.classList.add('tb-pop');
  };
  const flash = el => {
    if (el && !FX.reduced()) el.classList.add('tb-flash');
  };
  Object.entries(g.bases || {}).forEach(([b, d]) => {
    const q = (prev.bases || {})[b] || {};
    const top = d.top, qTop = q.top;
    const same = top && qTop && top.type === qTop.type &&
      top.owner === qTop.owner && d.height === q.height;
    if (top && !same) {
      const el = document.querySelector(`[data-tb-top="${b}"]`);
      const queue = src.rack[top.owner + ':' + top.type] || [];
      let snap = queue.length ? queue.shift()
        : TBG.rackMem[top.owner + ':' + top.type];
      if (!snap && src.rows[top.owner] && el)
        snap = {rect: src.rows[top.owner].rect, html: el.outerHTML};
      if (el && !FX.flyTo(el, snap)) pop(el);
    } else if (qTop && (!top || d.height < q.height)) {
      // Jumbo discard / recall: the base flashes where it left.
      flash(document.querySelector(`[data-base="${b}"]`));
    }
  });
  (g.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    if ((p.rack_count || 0) <= (q.rack_count || 0)) return;
    // Rack grew: draw pops in; a recall flies back from its base.
    const before = {};
    (q.rack || []).forEach(t => { before[t] = (before[t] || 0) + 1; });
    let shown = 0;
    (p.rack || []).forEach(type => {
      if (before[type] > 0) { before[type]--; return; }
      shown++;
      const els = document.querySelectorAll(
        `[data-tb-rack="${i}:${type}"]`);
      const el = els[els.length - 1];
      if (!el) return;
      const recalled = Object.entries(prev.bases || {}).find(
        ([b, d]) => d.top && d.top.owner === i &&
          d.top.type === type &&
          (((g.bases || {})[b] || {}).height || 0) < d.height);
      const snap = recalled ? src.tops[recalled[0]] : null;
      if (!snap || !FX.flyTo(el.querySelector('.tbtile') || el, snap))
        pop(el);
    });
    if (!shown)
      pop(document.querySelector(`[data-tb-rackrow="${i}"]`));
  });
  Object.entries(g.medal_spots || {}).forEach(([m, d]) => {
    const q = (prev.medal_spots || {})[m] || {};
    if (d.owner !== null && d.owner !== undefined &&
        d.owner !== q.owner)
      pop(document.querySelector(`[data-tb-medal="${m}"]`));
  });
}
function tbFinish(g, animate, src) {
  if (animate) tbFlights(g, src);
  TBG.prevBoard = g;
  if (!TBG.replaying) TBG.animNext = false;
}

function tbRender() {
  const g = TBG.board;
  if (!g) return;
  const animate = TBG.animNext || TBG.replaying;
  const flightSrc = animate ? tbCaptureSrc() : null;
  tbInjectStyle();
  const turn = document.getElementById('tbTurn');
  const board = document.getElementById('tbBoard');
  const actions = document.getElementById('tbActions');
  const join = document.getElementById('tbJoin');
  const start = document.getElementById('tbStart');
  const howto = document.getElementById('tbHowTo');
  const rematch = document.getElementById('tbRematch');
  const draw = document.getElementById('tbDraw');
  // Keep the wired button when clearing the previous turn's action bar.
  actions.before(draw);
  [join, start, howto, rematch, draw].forEach(el => el.classList.add('hidden'));
  actions.innerHTML = '';
  document.getElementById('tbLog').textContent = (g.log || []).join('\n');
  // FB-0095: who is to move, stated plainly. can_act is also true while
  // the NPC acts (anyone may play for it), so the old header said
  // "your move" on the NPC's turn too — that was the confusion.
  const actorP = (g.actor !== null && g.actor !== undefined) ? g.players[g.actor] : null;
  const myTurn = tbIsMyTurn(g);
  const npcTurn = !!(actorP && actorP.npc);
  const actorName = actorP ? actorP.name : '';
  // A selection made on my turn must not survive into someone else's
  // turn (the poll refreshes every 3s): it would offer 📍 Base buttons
  // for the other player's legal spots.
  if (!myTurn) TBG.selected = null;
  const names = g.players.map(p => escapeHtml(p.name) + (p.npc ? ' 🤖' : '') +
    ' <b class="tb' + (p.color === 'red' ? 'red' : 'blue') + '">' + p.medals + '/' + g.medal_target + ' 🏅</b>').join(' vs ');
  const turnSuffix = g.phase === 'play'
    ? (TBG.replaying ? ' · <b>🤖 ' + escapeHtml(npcTurn ? actorName : 'NPC') +
         ' is playing… tap to skip</b>' :
       myTurn ? '' : npcTurn ? ' · <b>NPC\'s turn</b>' :
       ' · <b>' + escapeHtml(actorName) + '\'s turn</b>')
    : '';
  turn.innerHTML =
                   g.phase === 'game_end' && TBG.replaying ? '🤖 NPC is playing… tap to skip · ' + names :
                   g.phase === 'game_end' ? '🏆 ' + (g.winner === null ? 'Draw' :
                     escapeHtml((g.players[g.winner] || {}).name || 'Winner') + ' wins!') + ' · ' + names :
                   '🎯 Turn ' + g.turn + ' · ' + names + turnSuffix;
  // Prominent turn banner + recent moves (FB-0095, FB-0096 b): the log at
  // the bottom is easy to miss, so the last moves and whose turn it is
  // sit above the board instead.
  let banner = document.getElementById('tbBanner');
  if (!banner) {
    banner = document.createElement('div');
    banner.id = 'tbBanner';
    turn.parentNode.insertBefore(banner, turn.nextSibling);
  }
  let recent = document.getElementById('tbRecent');
  if (!recent) {
    recent = document.createElement('div');
    recent.id = 'tbRecent';
    banner.parentNode.insertBefore(recent, banner.nextSibling);
  }
  if (g.phase === 'play') {
    if (TBG.replaying) {
      banner.className = 'tbbanner tbnpc';
      banner.textContent = '🤖 ' + (npcTurn ? actorName : 'NPC') +
        ' is playing… tap to skip';
    } else if (myTurn) {
      banner.className = 'tbbanner tbmyturn';
      banner.textContent = '👉 Tocca a te — your move!';
    } else if (npcTurn) {
      banner.className = 'tbbanner tbnpc';
      // FB-0179: the NPC plays by itself now, so its turn resolves on
      // the server — this banner only flashes while the board refreshes.
      banner.textContent = '🤖 Tocca a NPC — sta giocando da solo…';
    } else {
      banner.className = 'tbbanner tbwait';
      banner.textContent = '⏳ Tocca a ' + actorName + ' — aspetta il tuo turno';
    }
    banner.classList.remove('hidden');
    const last = (g.log || []).slice(-3);
    recent.className = 'tbrecent';
    recent.innerHTML = last.length
      ? '<b>📜 Ultime mosse</b>' + last.map(e => '<div>' + escapeHtml(e) + '</div>').join('')
      : '';
    recent.classList.toggle('hidden', !last.length);
  } else {
    banner.classList.add('hidden');
    recent.classList.add('hidden');
  }
  if (g.phase === 'lobby') {
    board.innerHTML = '';
    renderTableLobby(g, TBG.user_id, {turn, join, start, min: 2, max: 2,
      title: 'Toy Battle lobby', art: 'tblobby',
      intro: 'Take the enemy HQ or collect seven medals.'});
    howto.classList.remove('hidden');
    tbFinish(g, animate, flightSrc);
    return;
  }
  if (g.phase === 'game_end' && !TBG.replaying) rematch.classList.remove('hidden');
  {
    let html = '<div class="tbboard">';
    Object.entries(g.bases).forEach(([b, d]) => { html += tbBase(b, d, g); });
    Object.entries(g.medal_spots).forEach(([m, d]) => { html += tbMedal(m, d); });
    html += '</div><div class="tbracks">';
    g.players.forEach((p, i) => {
      const isMe = p.user_id === TBG.user_id;
      // FB-0095: a badge on the current player's row, not just the thin
      // amber border (.tbcurrent) that was easy to miss.
      const badge = p.is_current
        ? '<span class="tbturnbadge' + (isMe && myTurn ? ' tbmine' : '') + '">' +
          (isMe && myTurn ? '👉 TOCCA A TE' : npcTurn && p.npc ? '🤖 TURNO NPC' : '▶️ DI TURNO') + '</span>'
        : '';
      const rowCls = 'tbackrow' + (p.is_current ? ' tbcurrent' : '') +
                     (isMe && !myTurn && g.phase === 'play' ? ' tbnotmine' : '');
      html += '<div class="' + rowCls + '" data-tb-player="' + i + '">' +
              '<div class="tbhead">' + (i === 0 ? '🔵 ' : '🔴 ') + escapeHtml(p.name) +
              (p.npc ? ' 🤖' : '') + ' · 🎒' + p.rack_count + ' · 📦' + p.reserve +
              ' · 🗑' + p.discard + badge + '</div><div class="tbrack" data-tb-rackrow="' + i + '">' + tbRack(p, isMe, g, i) + '</div>' +
              // FB-0096 (c): say so on the viewer's own row while waiting,
              // including during the NPC's pending choice.
              (isMe && !myTurn && g.phase === 'play'
                ? '<div class="tbwaitnote">⏳ Aspetta il tuo turno — i tuoi giocattoli non si possono selezionare ora</div>'
                : '') +
              '</div>';
    });
    html += '</div>';
    board.innerHTML = html;
    board.querySelectorAll('[data-index]').forEach(el => el.addEventListener('click', () => {
      TBG.selected = Number(el.dataset.index); tbRender();
    }));
    // Tap-to-place (FB-0090): with a troop selected, tapping a legal base
    // on the board places it there. FB-0180: the same tap resolves a
    // pending choice — captain sends choose "idx-base", jumbo/recall send
    // choose with the tapped base — so no option wall is needed.
    board.querySelectorAll('[data-base]').forEach(el => el.addEventListener('click', () => {
      if (!myTurn) return;
      const base = Number(el.dataset.base);
      if (g.pending) {
        if (g.pending.kind === 'captain') {
          if (TBG.selected === null) return;
          if ((g.legal[String(TBG.selected)] || []).map(Number).includes(base))
            tbMove('choose', {value: TBG.selected + '-' + base});
        } else if (g.pending.kind === 'jumbo' || g.pending.kind === 'recall') {
          if ((g.options || []).map(o => String(o.value)).includes(String(base)))
            tbMove('choose', {value: String(base)});
        }
        return;
      }
      if (TBG.selected === null) return;
      if ((g.legal[String(TBG.selected)] || []).map(Number).includes(base))
        tbMove('place', {index: TBG.selected, base: base});
    }));
    if (g.pending && TBG.replaying) {
      // The NPC is answering its own choice; show who, no buttons
      // (the Skip button below must not offer to skip for it).
      const hint = document.createElement('div');
      hint.className = 'tbpendinghint';
      hint.textContent = '⏳ ' + (actorName || '🤖 NPC') +
        ' to choose… 🤖 NPC is playing… tap to skip';
      actions.appendChild(hint);
    } else if (g.pending && myTurn) {
      // FB-0180: no wall of "Place X → N" buttons — the choice is made by
      // tapping on the board (troop, then glowing base for captain; the
      // target troop's base for jumbo/recall). Only Skip stays a button.
      const hint = document.createElement('div');
      hint.className = 'tbpendinghint';
      if (g.pending.kind === 'captain')
        hint.textContent = '🎩 Cap\'N: piazza una truppa extra — tocca un tuo giocattolo, poi una base luminosa. / Tap a troop, then a glowing base.';
      else if (g.pending.kind === 'jumbo')
        hint.textContent = '🦣 Jumbo: tocca una truppa nemica adiacente da scartare. / Tap an adjacent enemy troop to discard it.';
      else if (g.pending.kind === 'recall')
        hint.textContent = '🏰 Base speciale: tocca una tua truppa da riprendere in mano. / Tap one of your troops to take it back.';
      actions.appendChild(hint);
      if (g.pending.kind === 'captain' && myTurn && TBG.selected !== null) {
        const back = document.createElement('button');
        back.type = 'button';
        back.className = 'tbopt';
        back.textContent = '↩️ Pick another troop';
        back.addEventListener('click', () => { TBG.selected = null; tbRender(); });
        actions.appendChild(back);
      }
      const skip = document.createElement('button');
      skip.type = 'button';
      skip.className = 'primary';
      skip.textContent = 'Skip';
      skip.addEventListener('click', () => tbMove('choose', {value: 'skip'}));
      actions.appendChild(skip);
    } else if (myTurn && g.can_act) {
      const count = Math.min(2, actorP.reserve, g.rack_limit - actorP.rack_count);
      if (TBG.selected === null) {
        const rack = board.querySelector('[data-tb-rackrow="' + g.actor + '"]');
        if (rack.querySelector('[data-index]')) {
          const pick = document.createElement('button');
          pick.type = 'button';
          pick.className = 'primary';
          pick.textContent = 'Choose a troop';
          pick.addEventListener('click', () => rack.scrollIntoView({block: 'center'}));
          actions.appendChild(pick);
        }
        draw.disabled = count <= 0;
        draw.textContent = count > 0 ? 'Draw ' + count + (count === 1 ? ' troop' : ' troops') :
          actorP.reserve ? 'Rack full' : 'Reserve empty';
        draw.classList.remove('hidden');
        actions.appendChild(draw);
      } else if ((g.legal[String(TBG.selected)] || []).length) {
        const hint = document.createElement('div');
        hint.className = 'move-hint';
        hint.textContent = g.troop_names[actorP.rack[TBG.selected]] + ' · Tap a glowing base or choose below.';
        actions.appendChild(hint);
        const back = document.createElement('button');
        back.type = 'button';
        back.className = 'tbopt';
        back.textContent = '↩️ Pick another troop';
        back.addEventListener('click', () => { TBG.selected = null; tbRender(); });
        actions.appendChild(back);
        g.legal[String(TBG.selected)].forEach(base => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'tbopt';
          b.textContent = '📍 Base ' + base;
          b.addEventListener('click', () => tbMove('place', {index: TBG.selected, base: base}));
          actions.appendChild(b);
        });
      }
    }
  }
  tbFinish(g, animate, flightSrc);
}
document.getElementById('tbJoin').addEventListener('click', () => tbMove('join'));
document.getElementById('tbStart').addEventListener('click', () => tbMove('start'));
document.getElementById('tbHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(TB_HOW_TO_PLAY_URL);
    else window.open(TB_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(TB_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('tbRematch').addEventListener('click', () => tbMove('rematch'));
document.getElementById('tbDraw').addEventListener('click', () => tbMove('draw'));
tbLoad();
