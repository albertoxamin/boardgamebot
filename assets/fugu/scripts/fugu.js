const FG_ = {chat_id: null, init: '', board: null, timer: null, sel: null, confirmPass: false, anchor: false, replaying: false};
// NPC replay ticks: one NPC swap is a single frame, but back-to-back
// NPCs (or an NPC playing on after the humans pass) can run to dozens
// of swaps. Cap the whole replay at this budget - the shared stepper
// shrinks the per-frame tick to fit (floor 300ms). Tune here.
const FG_REPLAY_MAX_MS = 5600;
// FB-0185: Fugu how-to-play video tutorial (Annalisa's link).
const FG_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=cIjUJmWhCTM';
// Fugu Mini App: the board is the UI (Albert's rule, FB-0126). Tap a
// centre card, then tap a slot in your own row — the legal slots light
// up green with a ghost of where the card lands, and the slots where
// the card cannot go show grayed out at 0.8 alpha (FB-0188). One small
// mode switch (number-side / anchor) while placing; Pass is the only
// other control.
function fgLog(s) { const e = document.getElementById('fgLog'); if (e) e.textContent += s + '\n'; }
function fgApi(path, opts) { return window.apiJson(path, opts); }
function fgChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('fugu')) s = s.slice(4);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
async function fgLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('fugu') &&
      document.getElementById('fugu').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router loaded, and
  // say we are loading straight away.
  document.getElementById('fugu').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'fugu'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('fgTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  FG_.init = tg.init;
  if (!FG_.board) {
    document.getElementById('fgTurn').textContent =
      '🐡 Fugu — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = fgChatId(tg.start) || fgChatId(qp.get('app')) ||
               parseInt(qp.get('chat_id'), 10) || fgChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await fgApi('/api/fugu/mygames?init_data=' + encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  let pick = mine.find(g => g.chat_id === pref) || mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
  if (!pick && pref) {
    // Spectate the chat's game if one exists (Flip 7 / Odin pattern) —
    // without this a spectator falls through to create and, after
    // game_end, spawns a brand-new game in the group.
    const spec = await fgApi('/api/fugu/game?chat_id=' + encodeURIComponent(pref) +
      '&init_data=' + encodeURIComponent(tg.init));
    if (spec.ok) pick = {chat_id: pref};
  }
  if (pick) await fgSelect(pick.chat_id || pref);
  else if (pref) {
    const cr = await fgApi('/api/fugu/create', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({init_data: tg.init, chat_id: pref})});
    if (cr.game) await fgSelect(cr.game.chat_id || pref);
    else { fgLog('⛔ ' + (cr.error || 'create failed')); fgLoadFail('create'); }
  } else {
    document.getElementById('fgTurn').textContent = 'No Fugu game yet — send /fugu in a chat.';
  }
  } catch (e) { fgLoadFail('load'); }
}
function fgLoadFail(what) {
  if (!FG_.board) {
    document.getElementById('fgTurn').textContent =
      '🐡 Fugu — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  fgLog('⛔ load failed (' + what + '), retrying in 5s');
  if (FG_.retry) clearTimeout(FG_.retry);
  FG_.retry = setTimeout(fgLoad, window.retryMs(FG_));
}
async function fgSelect(chat_id) {
  if (!chat_id) {
    document.getElementById('fgTurn').textContent = '⚠️ Couldn\'t open the Fugu game — reopen it from the chat.';
    return;
  }
  FG_.chat_id = chat_id;
  if (FG_.timer) clearInterval(FG_.timer);
  FG_.timer = setInterval(fgRefresh, 3000);
  await fgRefresh();
}
async function fgRefresh() {
  if (!FG_.chat_id || FG_.pending || FG_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(FG_.chat_id) + '&init_data=' + encodeURIComponent(FG_.init);
  let r;
  try { r = await fgApi('/api/fugu/game' + q); }
  catch (e) { fgLoadFail('game'); return; }
  if (r.game && !FG_.pending && !FG_.replaying) {
    FG_.board = r.game;
    try { fgRender(); } catch (e) { fgLoadFail('render'); }
  } else if (!r.game) fgLoadFail('game');
}
async function fgMove(action, extra) {
  // Optimistic update: one move in flight at a time — input locks while
  // the server answers, and the board shows the move at once instead of
  // waiting for the round trip.
  if (FG_.pending || FG_.replaying) return; // locked while NPC ticks play
  const g = FG_.board;
  const body = Object.assign({chat_id: FG_.chat_id, action: action, init_data: FG_.init}, extra || {});
  if (action === 'swap' && g && g.can_act && FG_.sel !== null) {
    // Show the placed card face-up immediately; the centre slot shows a
    // card back until the server reveals what was underneath (the number
    // is hidden from the client, so it cannot be predicted).
    const ci = extra.center, slot = extra.slot, anchor = !!extra.anchor;
    const opt = JSON.parse(JSON.stringify(g));
    opt.players[g.actor].row[slot] = {down: false, n: g.center[ci], anchor: anchor};
    opt.center[ci] = null;
    FG_.pending = {ci: ci, slot: slot, pi: g.actor};
    FG_.anchor = false;
    FG_.board = opt;
    FG_.sel = null;
    fgRender();
  } else if (action === 'pass') {
    FG_.pending = {pass: true};
    fgRender();
  }
  let r;
  try {
    r = await fgApi('/api/fugu/move', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) {
    FG_.pending = null; FG_.anim = null;
    fgLog('⛔ move failed — check your connection and try again');
    fgRefresh(); // roll back to the authoritative board
    return;
  }
  if (r.error) {
    if (r.events) r.events.forEach(e => fgLog(e));
    FG_.pending = null; FG_.anim = null;
    fgLog('⛔ ' + r.error);
    fgRefresh(); // roll back
    return;
  }
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // Events log after the replay: the log would spoil the very swaps
    // the ticks are showing.
    fgReplay(r.npc_replay, r.game, r.events || []);
    return;
  }
  if (r.events) r.events.forEach(e => fgLog(e));
  if (r.game) {
    // Keep the pop/flip animation on the authoritative board briefly,
    // then clear it so the 3s poll does not replay it forever.
    const anim = FG_.pending && !FG_.pending.pass
      ? {ci: FG_.pending.ci, slot: FG_.pending.slot, pi: FG_.pending.pi} : null;
    FG_.pending = null;
    FG_.board = r.game; FG_.sel = null;
    if (anim) {
      FG_.anim = anim;
      setTimeout(() => { FG_.anim = null; fgRender(); }, 800);
    }
    fgRender();
  }
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC swaps; FG_.replaying locks input and suppresses the poll.
function fgReplay(frames, finalBoard, events) {
  FG_.pending = null; FG_.anim = null; FG_.sel = null;
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { FG_.board = b; },
    render: fgRender,
    maxTotalMs: FG_REPLAY_MAX_MS,
    onStart: () => { FG_.replaying = true; },
    onDone: () => {
      FG_.replaying = false;
      events.forEach(e => fgLog(e));
    }});
}
// Sprite sheet: 10 cols x 8 rows, cell 284x550. background-size is
// cols*100% x rows*100%, so a cell's position is col/(cols-1) x
// row/(rows-1) in % (same helper pattern as popcorn.js).
function fgSpritePos(col, row) {
  return (col / 9 * 100).toFixed(2) + '% ' + (row / 7 * 100).toFixed(2) + '%';
}
function fgCardHtml(n, cls) {
  const col = (n - 1) % 10, row = Math.floor((n - 1) / 10);
  return '<span class="fgcard ' + (cls || '') + '" style="background-position:' +
    fgSpritePos(col, row) + '" title="' + n + '"></span>';
}
function fgBackHtml(cls) {
  return '<span class="fgcard fgback ' + (cls || '') + '" style="background-position:' +
    fgSpritePos(6, 7) + '"></span>';
}
function fgBreakdown(b) {
  if (!b) return '';
  return '🐠' + b.banner + ' 🐡' + b.puffer + ' 🐙' + b.octopus +
    ' 🪸' + b.coral + ' ⚓' + b.anchor + ' = <b>' + b.total + '</b>';
}
function fgRender() {
  const g = FG_.board;
  if (!g) return;
  const turn = document.getElementById('fgTurn'), centre = document.getElementById('fgCentre'),
    players = document.getElementById('fgPlayers'), actions = document.getElementById('fgActions');
  if (renderSeatLobby('fg', g, FG_.replaying)) {
    FG_.sel = null;
    FG_.anchor = false;
    FG_.confirmPass = false;
    return;
  }
  actions.innerHTML = '';
  document.getElementById('fgLog').textContent = (g.log || []).join('\n');
  const me = g.players[g.actor];
  // FB-0182: say it is the NPC's turn instead of "your move" — can_act is
  // also true while the NPC acts, the same FB-0095 trap as Toy Battle.
  const npcTurn = !!(me && me.npc);
  const canPlay = g.can_act && !npcTurn && !FG_.pending && !FG_.replaying;
  if (!canPlay) FG_.confirmPass = false;
  const picking = canPlay && !FG_.confirmPass;
  const names = g.players.map((p, i) =>
    escapeHtml(p.name) + ' <b>' + p.score + '</b>' +
    (p.passed ? ' (done)' : '')).join(' · ');
  if (g.phase === 'game_end') {
    const winners = (g.winners || []).map(w => escapeHtml(g.players.find(p => p.user_id === w)?.name || '')).join(', ');
    turn.innerHTML = '🏆 ' + winners + ' win' + ((g.winners || []).length > 1 ? '!' : 's!') + ' · ' + names;
  } else {
    turn.innerHTML = names + (FG_.replaying ?
      ' · <b>' + (npcTurn ? escapeHtml(me.name) : '🤖 NPC') + ' is playing… tap to skip</b>' :
      npcTurn ? ' · <b>🤖 NPC\'s turn — playing by itself…</b>' :
      g.can_act ? ' · <b>your move</b>' :
      (me ? ' · ' + escapeHtml(me.name) + '\'s turn' : '')) +
      ((FG_.pending && FG_.pending.pass) ? ' · ⏳ Passing…' : '');
  }
  if (!g.is_player) {
    turn.innerHTML += '<br><span class="lobby-note">👁 Spectating — view only (join in Telegram to play)</span>';
  }
  // Centre display: tap a card to select it.
  centre.innerHTML =
    '<div class="fglabel">🎯 Centre' + (picking ? ' — tap a card, then a slot in your row' : '') + '</div>' +
    g.center.map((n, ci) => {
      const legal = (g.legal && g.legal[ci]) || [];
      const noFit = picking && !FG_.anchor && legal.length === 0 && !g.can_anchor;
      // Optimistic render: the centre slot is a shimmering card back
      // until the server reveals what was underneath; the revealed card
      // flips in once the authoritative board arrives.
      const isReveal = FG_.anim && FG_.anim.ci === ci;
      const card = (n === null || n === undefined)
        ? fgBackHtml('fgcentrecard fgpending-centre')
        : fgCardHtml(n, 'fgcentrecard' + (picking ? ' fgtap' : '') + (isReveal ? ' fgreveal' : ''));
      const tag = picking ? 'button' : 'span';
      const label = picking ? ' aria-label="Card ' + n + '" aria-pressed="' + (FG_.sel === ci) + '"' : '';
      return '<' + tag + label + ' class="fgcentrewrap' + (FG_.sel === ci ? ' fgsel' : '') + (noFit ? ' fgunplaceable' : '') + '" data-ci="' + ci + '">' +
        card + '</' + tag + '>';
    }).join('');
  centre.querySelectorAll('.fgcentrewrap').forEach(wrap => {
    wrap.addEventListener('click', () => {
      const ci = parseInt(wrap.dataset.ci, 10);
      if (!picking) return;
      FG_.sel = FG_.sel === ci ? null : ci;
      fgRender();
    });
  });
  // Player rows: 18 slots each; face-down slots are tappable on your turn.
  players.innerHTML = g.players.map((p, pi) => {
    // Frames say the NPC is to act (a human may play its seat) and the
    // last frame may already be the viewer's turn; the replay locks
    // input until it settles.
    const isMe = pi === g.actor && picking;
    const legal = isMe && FG_.sel !== null && !FG_.anchor ? ((g.legal && g.legal[FG_.sel]) || []) : [];
    const anchorable = isMe && FG_.sel !== null && FG_.anchor && g.can_anchor;
    const row = p.row.map((s, si) => {
      let inner;
      if (!s.down) {
        // FB-0182: the row cards are 34px wide and their printed numbers
        // are unreadable — but the numbers decide where the next card
        // fits (ascending order), so each face-up card wears its number.
        // Optimistic: the just-placed card pops in and its slot glows.
        const isMoved = ((FG_.pending && FG_.pending.slot === si && pi === FG_.pending.pi) ||
          (FG_.anim && FG_.anim.slot === si && pi === FG_.anim.pi));
        inner = fgCardHtml(s.n, 'fgrowcard' + (s.anchor ? ' fganchor' : '') + (isMoved ? ' fgjustmoved' : '')) +
          '<span class="fgnumbadge">' + s.n + '</span>';
      } else {
        const ok = legal.includes(si) || anchorable;
        // FB-0188: while a card is selected, the slots where it cannot
        // go show grayed out (0.8 alpha) next to the green legal ones —
        // only on my own row, and never in anchor mode, where every
        // face-down slot is placeable.
        const illegal = isMe && FG_.sel !== null && !ok;
        inner = fgBackHtml('fgrowcard' + (ok ? ' fglegal' : '') +
          (illegal ? ' fgillegal' : '')) +
          (ok && FG_.sel !== null ? '<span class="fgghost" style="background-position:' +
            fgSpritePos((g.center[FG_.sel] - 1) % 10, Math.floor((g.center[FG_.sel] - 1) / 10)) + '"></span>' : '');
      }
      const isMovedSlot = ((FG_.pending && FG_.pending.slot === si && pi === FG_.pending.pi) ||
        (FG_.anim && FG_.anim.slot === si && pi === FG_.anim.pi));
      const playable = s.down && (legal.includes(si) || anchorable);
      const tag = playable ? 'button' : 'span';
      const label = playable ? ' aria-label="Place in slot ' + (si + 1) + '"' : '';
      return '<' + tag + label + ' class="fgslot' + (isMovedSlot ? ' fgmovedslot' : '') + '" data-si="' + si + '">' + inner + '</' + tag + '>';
    }).join('');
    return '<div class="fgplayer' + (pi === g.actor && g.phase === 'play' ? ' fgcurrent' : '') + '">' +
      '<div class="fgseat"><b>' + escapeHtml(p.name) + '</b>' +
      (p.passed ? ' (done)' : '') + ' · ' + fgBreakdown(p.breakdown) + '</div>' +
      '<div class="fgrow" data-pi="' + pi + '">' + row + '</div></div>';
  }).join('');
  players.querySelectorAll('.fgrow').forEach(rowEl => {
    const pi = parseInt(rowEl.dataset.pi, 10);
    if (pi !== g.actor || !picking || FG_.sel === null) return;
    rowEl.querySelectorAll('.fgslot').forEach(slotEl => {
      slotEl.addEventListener('click', () => {
        const si = parseInt(slotEl.dataset.si, 10);
        if (!g.players[pi].row[si].down) return; // only face-down slots
        if (FG_.anchor && !g.can_anchor) return;
        const legal = FG_.anchor ? true : ((g.legal && g.legal[FG_.sel]) || []).includes(si);
        if (!legal) return;
        fgMove('swap', {center: FG_.sel, slot: si, anchor: FG_.anchor});
      });
    });
  });
  if (g.phase === 'game_end' || FG_.replaying) return; // no mode switch / Pass while ticks play
  if (!g.can_act || npcTurn) return;
  const hint = document.createElement('span');
  hint.className = 'fghint';
  hint.setAttribute('role', 'status');
  actions.appendChild(hint);
  if (FG_.pending) {
    hint.textContent = FG_.pending.pass ? 'Passing…' : 'Placing card…';
    return;
  }
  const control = (label, onClick) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'primary';
    button.textContent = label;
    button.addEventListener('click', onClick);
    actions.appendChild(button);
    return button;
  };
  if (FG_.confirmPass) {
    hint.textContent = 'Pass for the rest of the game? You won’t take any more turns.';
    control('Keep playing', () => { FG_.confirmPass = false; fgRender(); });
    control('Pass for good', () => {
      FG_.confirmPass = false;
      fgMove('pass');
    }).classList.add('fg-confirm');
    return;
  }
  const penalty = (me.breakdown?.anchors || 0) + 1;
  const mode = control(FG_.anchor ? 'Use numbers' : 'Anchor (−' + penalty + ')', () => {
    FG_.anchor = !FG_.anchor;
    fgRender();
  });
  mode.disabled = !g.can_anchor;
  mode.setAttribute('aria-pressed', String(FG_.anchor));
  control('Pass', () => { FG_.confirmPass = true; fgRender(); });
  if (FG_.sel === null) {
    hint.textContent = FG_.anchor ? 'Anchor mode · Pick a card to place in any empty slot.'
      : g.can_anchor ? 'Number mode · Keep your row in ascending order.'
      : 'Place your first card number-side up to unlock anchors.';
  } else {
    const n = (g.legal[FG_.sel] || []).length;
    const card = g.center[FG_.sel];
    hint.textContent = FG_.anchor ? 'Anchor ' + card + ' in any green slot (−' + penalty + (penalty === 1 ? ' point).' : ' points).')
      : n ? card + ' fits in ' + n + ' slot' + (n > 1 ? 's' : '') + ' · Tap a green slot.'
      : 'No fit for ' + card + '. Pick another card or use an anchor.';
  }
}
document.getElementById('fgJoin').addEventListener('click', () => fgMove('join'));
document.getElementById('fgNpc').addEventListener('click', () => fgMove('join_npc'));
document.getElementById('fgStart').addEventListener('click', () => fgMove('start'));
document.getElementById('fgHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(FG_HOW_TO_PLAY_URL);
    else window.open(FG_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(FG_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('fgRematch').addEventListener('click', () => fgMove('rematch'));
fgLoad();
