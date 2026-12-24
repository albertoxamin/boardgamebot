const TC_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  commMode: false, prevBoard: null, snapMem: {}};
// NPC replay ticks: shared stepper, cap the whole replay here.
const TC_REPLAY_MAX_MS = 7000;
// FB-0319: tutorial Annalisa linked for the 🎥 How to play button.
const TC_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=AaVok8IfM_s';
// FB-0326: rulebook Annalisa attached, saved in assets.  It is the
// Mission Deep Sea rulebook - Deep Sea is now a lobby mode
// alongside Planet Nine, so the PDF matches that mode.
const TC_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/thecrew/rulebook.pdf';
const TC_SUITS = ['blue', 'green', 'pink', 'yellow'];

function tcLog(s) {
  const e = document.getElementById('tcLog');
  if (e) e.textContent += s + '\n';
}
function tcApi(path, opts) { return window.apiJson(path, opts); }
function tcChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('thecrew')) s = s.slice('thecrew'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function tcOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function tcCanAct(b) { return !!(b.can_act && !TC_.replaying); }
// Turn actions only for the actor seat (or the commander, when
// JARVIS is to act); communication is gated separately on
// comm_options, since anyone may communicate before a trick.
function tcCan(b, id) {
  const actorP = b.players[b.actor] || {};
  return !!(tcCanAct(b) && tcOption(b, id) &&
    (b.me === b.actor || actorP.jarvis || actorP.npc));
}
function tcSuit(card) { return card >= 36 ? 'rocket' : TC_SUITS[Math.floor(card / 9)]; }
function tcValue(card) { return card >= 36 ? card - 35 : card % 9 + 1; }
function tcLabel(card) { return tcSuit(card) + ' ' + tcValue(card); }
// BGA sheets are 11x4: cols 1-9 = values, col 10 = rocket (row =
// value-1), col 11 = back; rows = blue/green/pink/yellow.
function tcPos(card) {
  if (card === null || card === undefined) return '100% 0%';
  const col = card >= 36 ? 9 : card % 9;
  const row = card >= 36 ? card - 36 : Math.floor(card / 9);
  return (col / 10 * 100) + '% ' + (row / 3 * 100) + '%';
}
function tcCard(card, act, cls, tag) {
  const click = act ? ' tc-clickable" data-tc-act="' + escapeHtml(act) : '';
  return '<div class="tc-card ' + (cls || '') + click +
    '" ' + (tag || '') + ' style="background-position:' + tcPos(card) + '" title="' +
    (card === null || card === undefined ? 'card back'
      : escapeHtml(tcLabel(card))) + '"></div>';
}
function tcIsDs(b) { return b && b.mode === 'deepsea'; }
function tcDsTask(task, act, tag) {
  const click = act ? ' tc-clickable" data-tc-act="' + escapeHtml(act) : '';
  return '<div class="tc-dstask' + (task.done ? ' tc-done' : '') + click +
    '" ' + (tag || '') + ' title="' + escapeHtml(task.text || '') + '"' +
    ' style="width:104px;min-height:64px;background:linear-gradient(160deg,#0b3556,#06223c);' +
    'border:1px solid #3d7ea6;border-radius:8px;padding:5px 6px;flex:none;position:relative;' +
    'box-shadow:0 1px 4px #0009;color:#eaf6ff;font-size:12px;line-height:1.25">' +
    '<span style="position:absolute;right:4px;top:3px;background:#ffd166;color:#06223c;' +
    'border-radius:8px;padding:0 6px;font-weight:800" title="difficulty">' +
    escapeHtml(String(task.difficulty)) + '</span>' +
    '<div style="padding-right:22px">' + escapeHtml(task.text || '') + '</div>' +
    (task.prediction !== null && task.prediction !== undefined
      ? '<div>🔮 predicted ' + task.prediction + '</div>' : '') +
    (task.done ? '<span class="tc-check">✓</span>' : '') + '</div>';
}
function tcTask(task, act, tag) {
  const tok = task.token
    ? '<span class="tc-token" style="background-position:' +
      tcTokenPos(task.token) + '" title="order token ' +
      escapeHtml(task.token) + '"></span>' : '';
  const click = act ? ' tc-clickable" data-tc-act="' + escapeHtml(act) : '';
  return '<div class="tc-task' + (task.done ? ' tc-done' : '') + click +
    '" ' + (tag || '') + ' style="background-position:' + tcPos(task.card) + '" title="Task: win ' +
    escapeHtml(tcLabel(task.card)) + '">' + tok +
    (task.done ? '<span class="tc-check">✓</span>' : '') + '</div>';
}
// Sprites sheet 11x3: row 0 = order tokens 1-5, Ω, >, >>, >>>, >>>>.
function tcTokenPos(token) {
  const col = {'1': 0, '2': 1, '3': 2, '4': 3, '5': 4, 'omega': 5,
    '>': 6, '>>': 7, '>>>': 8, '>>>>': 9}[token];
  return ((col === undefined ? 10 : col) / 10 * 100) + '% 0%';
}

function tcMain(b) {
  const ds = tcIsDs(b);
  if (b.phase === 'lobby') {
    let html = '<div class="tc-mission">' + (ds ? '🌊 Mission Deep Sea' : '🚀 Planet Nine') +
      ' — Mission ' + b.mission + ' — ' +
      escapeHtml(b.mission_text || '') + '</div>';
    if (b.is_player) {
      html += '<div class="tc-hint">Mode:</div><div class="tc-missions">' +
        '<button class="tc-actbtn' + (!ds ? ' tc-chip-on' : '') +
        '" data-tc-act="mode_planetnine">🚀 Planet Nine</button>' +
        '<button class="tc-actbtn' + (ds ? ' tc-chip-on' : '') +
        '" data-tc-act="mode_deepsea">🌊 Mission Deep Sea</button></div>' +
        '<div class="tc-hint">Tap a mission to start there:</div>' +
        '<div class="tc-missions">' +
        Array.from({length: b.max_mission || (ds ? 32 : 15)}, (_, i) => i + 1).map(m =>
          '<button class="tc-chip' + (m === b.mission ? ' tc-chip-on' : '') +
          '" data-tc-act="mission' + m + '">' + m + '</button>').join('') +
        '</div>';
    }
    return html;
  }
  let html = '<div class="tc-mission">' + (ds ? '🌊 Deep Sea mission ' : '🚀 Mission ') +
    b.mission + ' (attempt ' + (b.attempts + 1) + ') — ' +
    escapeHtml(b.mission_text || '') +
    (ds && b.difficulty ? ' · 🎯 difficulty ' + (b.difficulty_drawn || 0) +
      '/' + b.difficulty : '') +
    (ds && b.comm_mode && b.comm_mode !== 'normal'
      ? ' · 📡 ' + escapeHtml(b.comm_mode) : '') +
    (ds && b.sonar_pool !== null && b.sonar_pool !== undefined
      ? ' · sonar tokens left: ' + b.sonar_pool : '') + '</div>';
  if ((b.unassigned || []).length) {
    html += '<div class="tc-zone"><div class="tc-zlabel">Tasks to take' +
      (b.step === 'tasks' ? ' — ' +
        escapeHtml((b.players[b.actor] || {}).name || '') + ' picks' : '') +
      '</div><div class="tc-row">' +
      b.unassigned.map(t => ds
        ? tcDsTask(t, tcCan(b, 'dstask' + t.id) ? 'dstask' + t.id : '',
            'data-tc-cid="dstask' + t.id + '" data-tc-zone="unassigned"')
        : tcTask(t, tcCan(b, 'task' + t.card) ? 'task' + t.card : '',
            'data-tc-cid="task' + t.card + '" data-tc-zone="unassigned"')).join('') +
      '</div></div>';
  }
  html += '<div class="tc-zone tc-trick"><div class="tc-zlabel">Trick ' +
    Math.min(b.trick_no + 1, b.total_tricks || b.trick_no + 1) +
    (b.total_tricks ? '/' + b.total_tricks : '') + '</div>' +
    '<div class="tc-row">' +
    ((b.trick || []).length
      ? b.trick.map(t => '<div class="tc-trickcard">' +
          tcCard(t.card, '', 'tc-card-lg',
            'data-tc-cid="' + t.card + '" data-tc-zone="trick"') +
          '<div class="tc-tname">' +
          escapeHtml((b.players[t.player] || {}).name || '') +
          '</div></div>').join('')
      : '<div class="tc-none">' +
        (b.step === 'trick'
          ? escapeHtml((b.players[b.leader] || {}).name || '') + ' to lead'
          : '—') + '</div>') +
    '</div></div>';
  if ((b.last_trick || []).length && !(b.trick || []).length) {
    html += '<div class="tc-zone"><div class="tc-zlabel">Last trick — won by ' +
      escapeHtml((b.players[b.last_winner] || {}).name || '') +
      '</div><div class="tc-row">' +
      b.last_trick.map(t => tcCard(t.card, '', 'tc-card-sm',
        'data-tc-cid="' + t.card + '" data-tc-zone="last"')).join('') +
      '</div></div>';
  }
  return html;
}

function tcPlayer(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const actor = b.phase === 'play' && i === b.actor;
  let html = '<div class="tc-player' + (actor ? ' tc-current' : '') +
    '" data-tc-player="' + i + '">';
  html += '<div class="tc-phead"><b>' + (actor ? '▶️ ' : '') +
    escapeHtml(p.name) + (p.npc ? ' 🤖' : '') + (me ? ' (you)' : '') +
    '</b>' +
    (p.commander ? '<span class="tc-pill">👨‍🚀 ' +
      (tcIsDs(b) ? 'captain' : 'commander') + '</span>' : '') +
    (p.sick ? '<span class="tc-pill">🤒 sick — win no trick</span>' : '') +
    (p.no_comm ? '<span class="tc-pill">🔇 no comms</span>' : '') +
    '<span class="tc-pill">🃏 ' + p.hand_count + '</span>' +
    '<span class="tc-pill">🏆 ' + p.tricks_won + ' tricks</span>' +
    (p.comm_used && !p.comm ? '<span class="tc-pill">📡 used</span>' : '') +
    '</div>';
  if ((p.tasks || []).length) {
    html += '<div class="tc-row">' +
      p.tasks.map(t => tcIsDs(b)
        ? tcDsTask(t, '', 'data-tc-cid="dstask' + t.id +
            '" data-tc-zone="tasks"')
        : tcTask(t, '', 'data-tc-cid="task' + t.card +
            '" data-tc-zone="tasks"')).join('') + '</div>';
  }
  if (p.comm) {
    html += '<div class="tc-commrow">📡 ' +
      tcCard(p.comm.card, '', 'tc-card-sm',
        'data-tc-comm="' + i + '"') +
      '<span class="tc-pill">' +
      (b.dead_zone ? 'dead zone — token in the middle'
        : tcIsDs(b) && b.comm_mode === 'currents'
        ? 'currents — no sonar token on the card'
        : tcIsDs(b)
        ? 'sonar ' + ({highest: 'at the top', only: 'in the middle',
            lowest: 'at the bottom'}[p.comm.kind] || p.comm.kind) +
          ' — ' + p.comm.kind + ' ' + tcSuit(p.comm.card)
        : p.comm.kind + ' ' + tcSuit(p.comm.card)) + '</span></div>';
  }
  // Hand: viewer's own (tappable), JARVIS face-up (tappable by the
  // commander on JARVIS's turn), everyone else card backs.
  const commCards = me && TC_.commMode
    ? (b.comm_options || []).map(o => o.card) : [];
  if (p.hand) {
    html += '<div class="tc-row tc-hand">' + p.hand.map(card => {
      if (commCards.includes(card))
        return tcCard(card, 'comm' + card, 'tc-target',
          'data-tc-cid="' + card + '" data-tc-zone="hand"');
      const act = actor && tcCan(b, 'play' + card) ? 'play' + card : '';
      const dim = actor && b.step === 'trick' && !act && tcCanAct(b)
        ? ' tc-dim' : '';
      return tcCard(card, act, (act ? 'tc-target' : '') + dim,
        'data-tc-cid="' + card + '" data-tc-zone="hand"');
    }).join('') + '</div>';
    if (p.jarvis && p.hidden_count) {
      html += '<div class="tc-hint">+ ' + p.hidden_count +
        ' face-down under the row</div>';
    }
  } else if (b.phase !== 'lobby') {
    html += '<div class="tc-row tc-backs">' +
      Array.from({length: p.hand_count},
        () => tcCard(null, '', 'tc-card-sm')).join('') + '</div>';
  }
  return html + '</div>';
}

// Hand->board flights: hand -> trick, trick -> last-trick row,
// unassigned task -> player's tasks, distress pass into a hand.
// Zone diff prev vs new board; other crew hands are backs, so
// their plays fly from their seat.  Task done / comm revealed
// pop in place.  Never on load/lobby (prevBoard null / lobby)
// or an unchanged poll (sig guard in tcRender).
function tcZones(b) {
  const z = {};
  (b.unassigned || []).forEach(t => {
    z[tcIsDs(b) ? 'dstask' + t.id : 'task' + t.card] = 'unassigned';
  });
  (b.players || []).forEach((p, i) => {
    (p.tasks || []).forEach(t => {
      z[tcIsDs(b) ? 'dstask' + t.id : 'task' + t.card] = 'tasks:' + i;
    });
    (p.hand || []).forEach(c => { z[c] = 'hand:' + i; });
  });
  (b.last_trick || []).forEach(t => { z[t.card] = 'last:' + t.player; });
  (b.trick || []).forEach(t => { z[t.card] = 'trick:' + t.player; });
  return z;
}
function tcFlights(b, snaps, seats) {
  const prev = TC_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const before = tcZones(prev), after = tcZones(b);
  Object.entries(after).forEach(([cid, zone]) => {
    const was = before[cid];
    if (was === zone) return;
    const kind = zone.split(':')[0];
    if (kind === 'tasks' && was !== 'unassigned') return;
    if (kind === 'last' && !(was || '').startsWith('trick')) return;
    if (kind === 'hand' && prev.step !== 'distress' &&
        !(was || '').startsWith('hand')) return;
    if (kind === 'unassigned') return;
    const dest = document.querySelector(
      '[data-tc-zone="' + kind + '"][data-tc-cid="' + cid + '"]');
    if (!dest) return;
    // Snap only when the card was somewhere last frame (ids
    // recycle each mission; a stale snap would fly from nowhere).
    let snap = was !== undefined ? snaps[cid] : null;
    if (!snap && (kind === 'trick' || kind === 'last')) {
      const seat = seats[zone.split(':')[1]];
      if (seat) snap = {rect: seat.rect, html: dest.outerHTML};
    }
    if (!FX.flyTo(dest, snap)) dest.classList.add('tc-pop');
  });
  (b.players || []).forEach((p, i) => {
    const pp = (prev.players || [])[i] || {};
    (p.tasks || []).forEach(t => {
      const key = tcIsDs(b) ? 'dstask' + t.id : 'task' + t.card;
      const was = (pp.tasks || []).find(x =>
        (tcIsDs(b) ? 'dstask' + x.id : 'task' + x.card) === key);
      if (t.done && was && !was.done) {
        const el = document.querySelector(
          '[data-tc-zone="tasks"][data-tc-cid="' + key + '"]');
        if (el) el.classList.add('tc-pop');
      }
    });
    if (p.comm && !(pp.comm && pp.comm.card === p.comm.card)) {
      const el = document.querySelector('[data-tc-comm="' + i + '"]');
      if (el) el.classList.add('tc-pop');
    }
  });
}

function tcRender() {
  const b = TC_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + TC_.replaying + '|' + TC_.commMode;
  if (sig === TC_.sig) return;
  TC_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  Object.assign(TC_.snapMem, FX.snap('[data-tc-cid]', 'data-tc-cid'));
  const flightSnaps = TC_.snapMem;
  const flightSeats = FX.snap('[data-tc-player]', 'data-tc-player');
  if (!(b.comm_options || []).length) TC_.commMode = false;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = (tcIsDs(b) ? '🌊 The Crew: Deep Sea' : '🚀 The Crew') +
    (TC_.replaying
      ? ' — 🤖 ' + (curP.npc ? cur : 'NPC') + ' is playing… tap to skip'
      : b.phase === 'play' && cur
      ? (tcCanAct(b) ? ' — ▶️ your move' : ' — ⏳ ' + cur + ' to move')
      : '');
  const end = b.phase === 'game_end'
    ? '<div class="tc-end"><b>🏆 Campaign complete — ' +
      (tcIsDs(b) ? 'Mu found!' : 'Planet Nine found!') + '</b>' +
      '<div>' + escapeHtml((b.winners || []).join(', ')) + '</div></div>'
    : b.step === 'mission_end' && b.result
    ? '<div class="tc-end' + (b.result.success ? '' : ' tc-end-fail') +
      '"><b>' + (b.result.success ? '✅' : '💥') + ' ' +
      escapeHtml(b.result.reason || '') + '</b></div>'
    : '';
  document.getElementById('tcTurn').innerHTML = end;
  document.getElementById('tcMain').innerHTML = tcMain(b);
  document.getElementById('tcPlayers').innerHTML =
    (b.players || []).map((p, i) => tcPlayer(b, p, i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 5) + ' players, 2-5; 2 players get ' +
      (tcIsDs(b) ? 'Tonoja' : 'JARVIS') + ').</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (TC_.replaying) {
    html = '<p>🤖 NPC is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (b.step === 'mission_end') {
    const opt = (b.pending_options || [])[0];
    html = '<p class="tc-hint">' +
      (b.result && b.result.success
        ? 'Mission complete! Onwards, crew.'
        : 'Mission failed — shuffle up and try again.') + '</p>' +
      (opt && tcCan(b, opt.id)
        ? '<button class="tc-actbtn" data-tc-act="' + opt.id + '">' +
          escapeHtml(opt.label) + '</button>'
        : '<p>Waiting for the ' + (tcIsDs(b) ? 'captain' : 'commander') + '.</p>');
  } else if (b.step === 'appoint') {
    html = '<p class="tc-hint">Commander: tap who ' +
      (b.mission === 5 ? 'is sick (must win no trick)'
        : 'may not communicate') + '.</p>' +
      (tcCanAct(b)
        ? (b.pending_options || []).map(o =>
            '<button class="tc-actbtn" data-tc-act="' + o.id + '">' +
            escapeHtml(o.label) + '</button>').join('')
        : '<p>Waiting for the ' + (tcIsDs(b) ? 'captain' : 'commander') + '.</p>');
  } else if (b.step === 'assign_all') {
    html = '<p class="tc-hint">Captain: tap who takes all the tasks.</p>' +
      (tcCanAct(b)
        ? (b.pending_options || []).filter(o => o.enabled !== false).map(o =>
            '<button class="tc-actbtn" data-tc-act="' + o.id + '">' +
            escapeHtml(o.label) + '</button>').join('')
        : '<p>Waiting for the captain.</p>');
  } else if (b.step === 'predict') {
    html = '<p class="tc-hint">' + (tcCanAct(b)
      ? '🔮 Predict exactly how many tricks you will win.'
      : 'Waiting for ' + escapeHtml(cur) + ' to predict.') + '</p>' +
      (tcCanAct(b)
        ? (b.pending_options || []).map(o =>
            '<button class="tc-actbtn" data-tc-act="' + o.id + '">' +
            escapeHtml(o.label.replace(/^.*predicts /, '')) + '</button>').join('')
        : '');
  } else if (b.step === 'tasks') {
    html = '<p class="tc-hint">' + (tcCanAct(b)
      ? 'Tap a task card above to take it.'
      : 'Waiting for ' + escapeHtml(cur) + ' to pick a task.') + '</p>';
    if (tcCan(b, 'taskpass')) {
      html += '<button class="tc-actbtn" data-tc-act="taskpass">' +
        '⏭️ Pass (fewer tasks than crew)</button>';
    }
  } else if (b.step === 'distress') {
    html = '<p class="tc-hint">' + (tcCanAct(b)
      ? '🆘 Tap a card in your hand to pass it to your neighbour (no rockets).'
      : '🆘 Waiting for ' + escapeHtml(cur) + ' to pass a card.') + '</p>';
    if (tcCanAct(b)) {
      html += '<div class="tc-row">' + (b.players[b.me].hand || [])
        .filter(c => c < 36)
        .map(c => tcCard(c, 'pass' + c, 'tc-target')).join('') + '</div>';
    }
  } else if (b.step === 'trick') {
    html = '<p class="tc-hint">' + (tcCanAct(b)
      ? ((b.trick || []).length
          ? 'Tap a card to play — follow suit if you can.'
          : 'You lead the trick — tap a card.')
      : 'Waiting for ' + escapeHtml(cur) + '.') + '</p>';
    if (tcCan(b, 'distress_left')) {
      html += '<button class="tc-actbtn" data-tc-act="distress_left">' +
        '🆘 Distress: pass left</button>' +
        '<button class="tc-actbtn" data-tc-act="distress_right">' +
        '🆘 Distress: pass right</button>';
    }
  }
  if ((b.comm_options || []).length && b.is_player && !TC_.replaying) {
    html += '<button class="tc-actbtn' + (TC_.commMode ? ' tc-chip-on' : '') +
      '" data-tc-comm="1">📡 ' +
      (TC_.commMode ? 'Tap a highlighted card to reveal it'
        : tcIsDs(b) ? 'Sonar communication'
        : 'Communicate (once per mission)') + '</button>';
  }
  document.getElementById('tcActions').innerHTML = html;
  const log = document.getElementById('tcLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('tcJoin'); else hide('tcJoin');
  if (lobby && b.is_player) show('tcNpc'); else hide('tcNpc');
  if (lobby && b.is_player) show('tcStart'); else hide('tcStart');
  if (b.phase === 'game_end' && b.is_player && !TC_.replaying)
    show('tcRematch');
  else hide('tcRematch');
  if (lobby) show('tcHowTo'); else hide('tcHowTo');
  show('tcRulebook');
  tcFlights(b, flightSnaps, flightSeats);
  TC_.prevBoard = b;
}

async function tcMove(action, extra) {
  if (TC_.pending || TC_.replaying) return;
  TC_.pending = true;
  const body = Object.assign({chat_id: TC_.chat_id, action: action,
    init_data: TC_.init}, extra || {});
  let r;
  try {
    r = await tcApi('/api/thecrew/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { TC_.pending = false; tcLog('⛔ move failed'); return; }
  TC_.pending = false;
  TC_.commMode = false;
  if (r.error) tcLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    tcReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { TC_.board = r.game || r.board; tcRender(); }
  else tcRefresh();
}
function tcReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { TC_.board = b; },
    render: tcRender,
    maxTotalMs: TC_REPLAY_MAX_MS,
    onStart: () => { TC_.replaying = true; },
    onDone: () => { TC_.replaying = false; }});
}
async function tcRefresh() {
  if (!TC_.chat_id || TC_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(TC_.chat_id) +
    '&init_data=' + encodeURIComponent(TC_.init);
  let r;
  try { r = await tcApi('/api/thecrew/game' + q); }
  catch (e) { tcLoadError(); return; }
  if (r.game) {
    TC_.board = r.game;
    try { tcRender(); } catch (e) { tcLoadError(); }
  } else tcLoadError();
}
function tcSchedule() {
  if (TC_.retry) clearTimeout(TC_.retry);
  TC_.retry = setTimeout(tcLoad, window.retryMs(TC_));
}
// Never-blank loader: any load failure shows a message and
// retries, instead of an empty Mini App (FB-0355 pattern).
function tcLoadError() {
  if (!TC_.board) {
    document.getElementById('tcTurn').textContent =
      '🚀 The Crew — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  tcSchedule();
}
async function tcSelect(chat_id) {
  if (!chat_id) return;
  TC_.chat_id = chat_id;
  if (TC_.timer) clearInterval(TC_.timer);
  TC_.timer = setInterval(tcRefresh, 3000);
  await tcRefresh();
}
async function tcLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('thecrew') &&
      document.getElementById('thecrew').classList.contains('hidden'))
    return;
  // Never-blank loader (FB-0355 Solstis pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request used to leave a blank panel, no hint at all.
  document.getElementById('thecrew').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'thecrew'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('tcTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  TC_.init = tg.init;
  if (!TC_.board) {
    document.getElementById('tcTurn').textContent =
      '🚀 The Crew — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = tcChatId(tg.start) || tcChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || tcChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await tcApi('/api/thecrew/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await tcSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await tcApi('/api/thecrew/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await tcSelect(pref);
      else {
        const cr = await tcApi('/api/thecrew/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await tcSelect(cr.game.chat_id || pref);
        else { tcLog('⛔ ' + (cr.error || 'create failed')); tcLoadError(); }
      }
    } else document.getElementById('tcTurn').textContent =
      'Send /thecrew in a chat to start.';
  } catch (e) { tcLoadError(); }
}
function tcOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function tcWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('tcJoin', () => tcMove('join'));
  on('tcNpc', () => tcMove('join_npc'));
  on('tcStart', () => tcMove('start'));
  on('tcRematch', () => tcMove('rematch'));
  on('tcHowTo', () => tcOpen(TC_HOW_TO_PLAY_URL));
  on('tcRulebook', () => tcOpen(TC_RULEBOOK_URL));
  ['tcMain', 'tcPlayers', 'tcActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const commBtn = ev.target.closest('[data-tc-comm]');
      if (commBtn) {
        TC_.commMode = !TC_.commMode;
        TC_.sig = '';
        tcRender();
        return;
      }
      const target = ev.target.closest('[data-tc-act]');
      if (target) tcMove('act', {choice: target.dataset.tcAct});
    });
  });
}
tcWire();
tcLoad();
