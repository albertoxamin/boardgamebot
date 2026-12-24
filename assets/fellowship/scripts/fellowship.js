// Fellowship Mini App (synced). Loaded by flip7.html router.
const FTR = {user_id: 0, chat_id: null, board: null, timer: null, init: '', target: null, sig: '', replaying: false, prevBoard: null, retry: null};
// NPC replay ticks: trick plays tick at 700ms; character selection and
// setup with several NPCs can run long, so cap the whole replay here
// (shared stepper shrinks the tick to fit, floor 300ms). Tune here.
const FTR_REPLAY_MAX_MS = 5600;
const FTR_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=0WdRKisfgH4';
const FTR_CARD_SHEET = '/assets/fellowship/images/fellowship_cards/cards.jpg';
const FTR_CHAR_SHEETS = {
  early: '/assets/fellowship/images/fellowship_cards/characters-early.jpg',
  late: '/assets/fellowship/images/fellowship_cards/characters-late.jpg',
  legolas: '/assets/fellowship/images/fellowship_cards/characters-legolas.jpg'
};
const FTR_CHAR_GRIDS = {early: {w: 5, h: 5}, late: {w: 10, h: 4}, legolas: {w: 10, h: 4}};
const FTR_CARD_SUITS = {
  H: {name: 'Hill', row: 1}, M: {name: 'Mountain', row: 0},
  F: {name: 'Forest', row: 2}, S: {name: 'Shadow', row: 3}, R: {name: 'Ring', row: 4}
};
const FTR_CHAR_ART = {
  frodo: {sheet: 'early', id: 900, name: 'Frodo'},
  bilbo: {sheet: 'early', id: 901, name: 'Bilbo'},
  gandalf: {sheet: 'early', id: 905, name: 'Gandalf'},
  pippin: {sheet: 'early', id: 906, name: 'Pippin'},
  sam: {sheet: 'early', id: 907, name: 'Sam'},
  merry: {sheet: 'early', id: 902, name: 'Merry'},
  gildor: {sheet: 'late', id: 17903, name: 'Gildor Inglorion'},
  maggot: {sheet: 'early', id: 908, name: 'Farmer Maggot'},
  fatty: {sheet: 'early', id: 904, name: 'Fatty Bolger'},
  tom: {sheet: 'late', id: 17909, name: 'Tom Bombadil'},
  goldberry: {sheet: 'early', id: 911, name: 'Goldberry'},
  underhill: {sheet: 'early', id: 913, name: 'Mr. Underhill'},
  barliman: {sheet: 'early', id: 912, name: 'Barliman Butterbur'},
  strider: {sheet: 'early', id: 910, name: 'Strider'},
  aragorn: {sheet: 'early', id: 919, name: 'Aragorn'},
  legolas: {sheet: 'legolas', id: 2826, name: 'Legolas'},
  gimli: {sheet: 'late', id: 4438, name: 'Gimli son of Glóin'},
  boromir: {sheet: 'early', id: 921, name: 'Boromir'},
  bill: {sheet: 'late', id: 17915, name: 'Bill the Pony'},
  glorfindel: {sheet: 'late', id: 17914, name: 'Glorfindel'},
  elrond: {sheet: 'late', id: 17918, name: 'Elrond'},
  gollum: {name: 'Gollum'},
  arwen: {sheet: 'late', id: 17917, name: 'Arwen'},
  gloin: {sheet: 'late', id: 17916, name: 'Glóin'},
  shadowfax: {sheet: 'early', id: 923, name: 'Shadowfax'},
  radagast: {sheet: 'late', id: 17922, name: 'Radagast'},
  galadriel: {sheet: 'late', id: 17931, name: 'Galadriel'},
  celeborn: {sheet: 'late', id: 17930, name: 'Celeborn'}
};

function ftrEsc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function ftrLog(s) { let e = document.getElementById('ftrLog'); if (e) e.textContent += s + '\n'; }
function ftrChatFrom(s) { let m = String(s || '').match(/(-?\d+)/); return m ? parseInt(m[1], 10) : 0; }
function ftrInit() {
  const tg = window.Telegram && window.Telegram.WebApp;
  if (tg) tg.ready();
  const q = new URLSearchParams(location.search);
  let start = q.get('app') || '';
  try {
    const p = new URLSearchParams(tg && tg.initData || '');
    start = start || p.get('start_param') || '';
  } catch (e) {}
  return {
    id: tg && tg.initDataUnsafe && tg.initDataUnsafe.user ? tg.initDataUnsafe.user.id : 0,
    init: tg && tg.initData ? tg.initData : '',
    start: start,
    chat_instance: tg && tg.initDataUnsafe ? String(tg.initDataUnsafe.chat_instance || '') : ''
  };
}
function ftrSpriteStyle(sheet, w, h, index) {
  let col = index % w;
  let row = Math.floor(index / w);
  let x = w > 1 ? col * 100 / (w - 1) : 0;
  let y = h > 1 ? row * 100 / (h - 1) : 0;
  return `background-image:url(${sheet});background-size:${w * 100}% ${h * 100}%;` +
    `background-position:${x}% ${y}%`;
}
function ftrCardName(code) {
  let text = String(code || '');
  let info = FTR_CARD_SUITS[text[0]];
  return info ? `${text.slice(1)} - ${info.name}` : text;
}
// FB-0174: what the card is, shown under it in the hand. Fellowship cards
// have no printed text beyond rank + suit; the One Ring is the exception.
function ftrCardDesc(code) {
  if (code === 'R1') return '1 - Ring · the One Ring, wins any trick';
  return ftrCardName(code);
}
function ftrCardWithDesc(code, dim, click, attr) {
  return `<span class="ftr-cardwrap">${ftrCard(code, dim, click, attr)}<span class="ftr-carddesc">${ftrEsc(ftrCardDesc(code))}</span></span>`;
}
function ftrCard(code, dim, click, attr) {
  let text = String(code || '');
  let info = FTR_CARD_SUITS[text[0]];
  let label = ftrCardName(code);
  let style = info ? ftrSpriteStyle(FTR_CARD_SHEET, 8, 5, info.row * 8 + parseInt(text.slice(1), 10) - 1) : '';
  let cls = 'ftr-card' + (dim ? ' dim' : '') + (click ? ' click' : '');
  let tag = click ? 'button' : 'span';
  return `<${tag} class="${cls}" style="${style}" title="${ftrEsc(label)}" aria-label="${ftrEsc(label)}" ${attr || ''} ${click || ''}></${tag}>`;
}
function ftrCharArt(key) {
  return FTR_CHAR_ART[key] || {name: key ? String(key) : '?'};
}
function ftrCharName(key) {
  return ftrCharArt(key).name;
}
function ftrChar(key, cls, click, dataAttr) {
  let art = ftrCharArt(key);
  let extra = cls ? ' ' + cls : '';
  let attr = click ? ` onclick="${click}"` : '';
  if (dataAttr) attr += ' ' + dataAttr;
  if (!art.sheet) {
    return `<span class="ftr-char fallback${extra}" title="${ftrEsc(art.name)}"${attr}>${ftrEsc(art.name)}</span>`;
  }
  let grid = FTR_CHAR_GRIDS[art.sheet];
  let style = ftrSpriteStyle(FTR_CHAR_SHEETS[art.sheet], grid.w, grid.h, art.id % 100);
  return `<span class="ftr-char${extra}" style="${style}" title="${ftrEsc(art.name)}" aria-label="${ftrEsc(art.name)}"${attr}></span>`;
}
// FB-0176: the description of a character card is its goal — the text on
// the card. Falls back to the name when the goal is not known yet.
function ftrCharDesc(key, goal) {
  return goal || ftrCharName(key);
}
function ftrCharWithDesc(key, cls, click, goal) {
  return `<span class="ftr-charwrap">${ftrChar(key, cls, click)}<span class="ftr-chardesc">${ftrEsc(ftrCharDesc(key, goal))}</span></span>`;
}
function ftrSchedule() {
  if (FTR.retry) clearTimeout(FTR.retry);
  FTR.retry = setTimeout(ftrLoad, window.retryMs(FTR));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function ftrLoadError() {
  if (!FTR.board) {
    document.getElementById('ftrTurn').textContent =
      '💍 Fellowship of the Ring — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  ftrSchedule();
}
async function ftrLoad() {
  let tg = ftrInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('fellowship') &&
      document.getElementById('fellowship').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away.
  document.getElementById('fellowship').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'fellowship'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('ftrBoard').innerHTML = '<div class="table lobby-note">Open as Telegram Mini App via the bot link.</div>';
    return;
  }
  FTR.user_id = tg.id; FTR.init = tg.init;
  if (!FTR.board) {
    document.getElementById('ftrTurn').textContent =
      '💍 Fellowship of the Ring — ⏳ caricamento…';
  }
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    let r = await window.apiJson('/api/fellowship/mygames?init_data=' + encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  let pref = ftrChatFrom(tg.start) || ftrChatFrom(tg.chat_instance);
  try {
  let pick = mine.find(g => String(g.chat_id) === String(pref)) ||
    mine.find(g => g.phase !== 'game_end' && g.phase !== 'chapter_end') || mine[0];
  if (pick) await ftrSelect(pick.chat_id);
  else if (pref) {
    // FB-0192: spectate the chat's game first (Castle Combo / Regicide
    // pattern). Without this a spectator falls through to create —
    // which after game_end spawns a brand-new game, wiping the finished
    // one instead of showing it with its Rematch button.
    let spec = await window.apiJson('/api/fellowship/game?chat_id=' + encodeURIComponent(pref) +
      '&init_data=' + encodeURIComponent(tg.init));
    if (spec.ok) { await ftrSelect(pref); return; }
    let cr = await window.apiJson('/api/fellowship/create', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({init_data: tg.init, chat_id: pref})
    });
    if (cr.game) await ftrSelect(cr.game.chat_id);
    else ftrLoadError();
  } else if (mineFailed) {
    ftrLoadError();
  } else {
    document.getElementById('ftrBoard').innerHTML = '<div class="table lobby-note">No Fellowship game yet — send /fotr in a chat.</div>';
  }
  } catch (e) { ftrLoadError(); }
}
async function ftrSelect(chat_id) {
  FTR.chat_id = chat_id;
  FTR.sig = '';
  await ftrRefresh();
  if (FTR.timer) clearInterval(FTR.timer);
  FTR.timer = setInterval(ftrRefresh, 3000);
}
async function ftrRefresh() {
  if (!FTR.chat_id || FTR.replaying) return; // poll must not stomp a replay
  let r;
  try {
    r = await window.apiJson('/api/fellowship/game?chat_id=' + encodeURIComponent(FTR.chat_id) +
      '&init_data=' + encodeURIComponent(FTR.init));
  } catch (e) { ftrLoadError(); return; }
  if (r.ok && r.game) {
    let sig = JSON.stringify(r.game);
    if (sig === FTR.sig) return;
    FTR.sig = sig;
    FTR.board = r.game;
    // Clear sig on render failure so the retry re-renders
    // instead of deduping itself into a blank panel.
    try { ftrRender(); } catch (e) { FTR.sig = ''; ftrLoadError(); }
  } else ftrLoadError();
}
async function ftrMove(action, extra) {
  if (FTR.replaying) return; // input locked while the NPC turn ticks through
  let body = Object.assign({chat_id: FTR.chat_id, action: action, init_data: FTR.init}, extra || {});
  let r = await window.apiJson('/api/fellowship/move', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  if (r.error) ftrLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // Events log after the replay: they would spoil the very plays
    // the ticks are showing.
    ftrReplay(r.npc_replay, r.game, r.events || []);
    return;
  }
  if (r.events) r.events.forEach(e => ftrLog(e.replace(/<[^>]+>/g, '')));
  if (r.game) {
    FTR.sig = JSON.stringify(r.game);
    FTR.board = r.game;
    FTR.target = null;
    ftrRender();
  }
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC resolution; FTR.replaying locks input and suppresses the poll.
function ftrReplay(frames, finalBoard, events) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { FTR.board = b; },
    render: ftrRender,
    maxTotalMs: FTR_REPLAY_MAX_MS,
    onStart: () => { FTR.replaying = true; FTR.target = null; },
    onDone: () => {
      FTR.replaying = false;
      FTR.sig = JSON.stringify(finalBoard);
      events.forEach(e => ftrLog(e.replace(/<[^>]+>/g, '')));
    }
  });
}
// Hand->board flights: diff prev vs new board.  A played card
// flies hand -> trick (from the seat when that hand is not
// rendered, e.g. an NPC's); when the trick clears, its cards
// fly to the winner's seat.  A chosen character flies from the
// choice row to its seat; setup exchange cards fly hand -> the
// gaining seat, and a card arriving in the viewer's hand pops
// in.  Never on load/lobby, an unchanged poll, or a target
// re-render (all diff-empty).
function ftrSeatSnap(seat, dest) {
  if (!seat || !dest) return null;
  let r = dest.getBoundingClientRect(), s = seat.rect;
  return {rect: {left: s.left + s.width / 2 - r.width / 2,
    top: s.top + s.height / 2 - r.height / 2,
    width: r.width, height: r.height}, html: dest.outerHTML};
}
function ftrFlights(b, snaps) {
  const prev = FTR.prevBoard;
  if (!prev || b.phase === 'lobby'
      || (prev.players || []).length !== (b.players || []).length)
    return;
  let flights = 0;
  const fly = (dest, snap) => {
    if (dest && snap && flights < 6 && FX.flyTo(dest, snap)) flights++;
    else if (dest) dest.classList.add('ftr-pop');
  };
  const prevPlays = (prev.trick && prev.trick.plays) || [];
  const plays = (b.trick && b.trick.plays) || [];
  const sameTrick = b.trick_no === prev.trick_no;
  // Trick collection: prev trick cleared and someone's won
  // count / trick wins grew.
  if (prevPlays.length && (!plays.length || !sameTrick)) {
    let winner = null;
    (b.players || []).forEach((p, i) => {
      const q = (prev.players || [])[i] || {};
      if (winner === null
          && ((p.won_count || 0) > (q.won_count || 0)
              || (p.tricks || 0) > (q.tricks || 0)))
        winner = i;
    });
    if (winner !== null) {
      const dest = document.querySelector(
        `[data-ftr-seatcount="${winner}"]`);
      prevPlays.forEach(pl =>
        fly(dest, snaps.trick[pl.player + ':' + pl.card]));
    }
  }
  // New plays into the trick.
  const seen = new Set(sameTrick
    ? prevPlays.map(pl => pl.player + ':' + pl.card) : []);
  plays.forEach(pl => {
    const key = pl.player + ':' + pl.card;
    if (seen.has(key)) return;
    const dest = document.querySelector(`[data-ftr-trick="${key}"]`);
    if (!dest) return;
    let snap = (pl.player === b.viewer_index
        || (prev.players[pl.player] || {}).npc)
      ? snaps.hand[pl.card] : null;
    if (!snap) snap = ftrSeatSnap(snaps.seats[pl.player], dest);
    fly(dest, snap);
  });
  // Character chosen: choice row -> seat portrait.
  (b.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    if (p.character && !q.character) {
      const dest = document.querySelector(`[data-ftr-char="${i}"]`);
      if (dest) fly(dest, snaps.choices[p.character]);
    }
  });
  // Setup exchange: viewer's hand loses a card to the player
  // whose hand count grew; a card arriving pops in.
  const myIdx = b.viewer_index;
  if (myIdx != null && prev.phase === 'setup') {
    const before = ((prev.players || [])[myIdx] || {}).hand || [];
    const after = ((b.players || [])[myIdx] || {}).hand || [];
    const lost = before.filter(c => !after.includes(c));
    const gained = after.filter(c => !before.includes(c));
    if (lost.length === 1 && !gained.length) {
      let gainer = null;
      (b.players || []).forEach((p, i) => {
        if (gainer === null && i !== myIdx
            && (p.hand_count || 0)
               > (((prev.players || [])[i] || {}).hand_count || 0))
          gainer = i;
      });
      if (gainer !== null)
        fly(document.querySelector(
          `[data-ftr-seatcount="${gainer}"]`), snaps.hand[lost[0]]);
    } else if (gained.length === 1 && !lost.length) {
      const dest = document.querySelector(
        `[data-ftr-hand="${gained[0]}"]`);
      if (dest) dest.classList.add('ftr-pop');
    }
  }
}
function ftrRender() {
  let b = FTR.board;
  if (!b) return;
  // Capture flight sources from the outgoing DOM.
  const flightSnaps = {
    hand: FX.snap('[data-ftr-hand]', 'data-ftr-hand'),
    trick: FX.snap('[data-ftr-trick]', 'data-ftr-trick'),
    seats: FX.snap('[data-ftr-seat]', 'data-ftr-seat'),
    choices: FX.snap('[data-ftr-choice]', 'data-ftr-choice')};
  let myIdx = b.viewer_index;
  let pendingActor = b.pending && b.players[b.pending.actor];
  // Frames say the NPC is to act (a human may play its seat); the
  // replay locks input until it settles.
  let isPendingMine = !FTR.replaying && !!pendingActor && (pendingActor.npc || pendingActor.user_id === FTR.user_id);
  let myChoice = !FTR.replaying && b.phase === 'choosing' && b.current != null &&
    (b.current === myIdx || b.players[b.current].npc);
  let canPlay = !FTR.replaying && b.phase === 'playing' && !b.pending && myIdx != null && b.current === myIdx;
  let exchangeOut = isPendingMine && b.pending.kind === 'exchange_out';
  if (!exchangeOut || !b.pending.targets.includes(FTR.target)) FTR.target = null;
  let turnText = '';
  if (b.phase === 'lobby') turnText = 'Lobby · ' + b.players.length + '/4 players' +
    (b.players.length < 2 ? ' — invite one more player in Telegram' : ' — ready to start');
  else if (myChoice) turnText = 'Your choice · Pick a character';
  else if (b.phase === 'choosing') turnText = b.current != null && b.players[b.current] ?
    '🎭 ' + (b.players[b.current].npc ? '🤖 NPC' : ftrEsc(b.players[b.current].name)) + ' chooses a character' : '🎭 Choosing';
  else if (pendingActor && !isPendingMine) turnText = 'Waiting for ' + ftrEsc(pendingActor.name);
  else if (exchangeOut) turnText = FTR.target == null ? 'Exchange · Choose a player first' :
    'Tap a card to give to ' + ftrEsc(b.players[FTR.target].name);
  else if (b.phase === 'setup') turnText = isPendingMine ? 'Exchange · Tap a card to pass back' : 'Setting up';
  else if (isPendingMine && b.pending.kind === 'ring_choice') turnText = 'Claim this trick with the One Ring?';
  else if (canPlay) turnText = 'Your turn · ' + (b.trick?.suit ? 'Follow ' + ftrEsc(b.trick.suit) + ' if possible' : 'Lead a card');
  else if (b.phase === 'playing') turnText = b.current != null && b.players[b.current] ?
    '👉 ' + (b.players[b.current].npc ? '🤖 NPC' : ftrEsc(b.players[b.current].name)) + "'s turn" : '🃏 Playing';
  else turnText = '🏁 ' + ftrEsc(b.result || b.phase);
  if (FTR.replaying) turnText = '🤖 NPC is playing… tap to skip';
  document.getElementById('ftrTurn').innerHTML = turnText;
  document.getElementById('ftrTurn').classList.toggle('can-act', myChoice || canPlay || isPendingMine);

  let head = `<b>Chapter ${b.chapter}: ${ftrEsc(b.chapter_title)}</b> · round ${b.round} · ${ftrEsc(b.victory)}` +
    `<div class="small">Lost: ${ftrEsc(b.lost || 'taken')} · Rings: ${b.ring_broken ? 'BROKEN' : 'sealed'}</div>`;
  let seats = '<div class="seats ftr-seats">' + (b.players || []).map((p, i) => {
    let cls = 'seat' + ((b.pending ? b.pending.actor : b.current) === i ? ' current' : '');
    let g = (b.goals || []).find(x => x.player === i);
    let goal = g ? (g.ok ? '✅' : '❌') : '';
    let portrait = p.character ? `<span data-ftr-char="${i}">` +
      ftrCharWithDesc(p.character, 'small tap', `ftrShowArt('${p.character}')`, g ? g.goal : '') + '</span>' : '';
    return `<div class="${cls}" data-ftr-seat="${i}"><div class="seat-head"><span>${p.npc ? '🤖 ' : ''}${ftrEsc(p.name)}${i === b.ring_holder ? ' 💍' : ''}</span><span class="score" data-ftr-seatcount="${i}">${p.hand_count}</span></div>` +
      `<div class="ftr-seat-body">${portrait}<div class="small">${p.tricks} tricks<br>${p.won_count} cards ${goal}</div></div></div>`;
  }).join('') + '</div>';
  let trickHtml = '';
  if (b.trick && b.trick.plays && b.trick.plays.length) {
    trickHtml = '<div class="table"><div class="small">Trick ' + b.trick_no + ' · lead ' +
      ftrEsc(b.trick.suit || '?') + '</div><div>' + b.trick.plays.map(pl =>
        ftrEsc((b.players[pl.player] || {}).name || '?') + ': ' +
        ftrCard(pl.card, false, '', `data-ftr-trick="${pl.player}:${pl.card}"`)).join(' ') + '</div></div>';
  }
  document.getElementById('ftrBoard').innerHTML = '<div class="card">' + head + seats + trickHtml + '</div>';

  let actions = '';
  if (myChoice) {
    actions += '<div class="ftr-choices">' + (b.available || []).map(c =>
      `<button class="primary ftr-choice" onclick="ftrMove('choose',{character:'${c}'})">${ftrChar(c, 'small', '', `data-ftr-choice="${c}"`)}${ftrEsc(ftrCharName(c))}</button>`).join('') + '</div>';
  }
  if (exchangeOut) {
    actions += b.pending.targets.map(t =>
      `<button class="${FTR.target === t ? 'hit' : 'stay'}" aria-pressed="${FTR.target === t}" onclick="ftrTarget(${t})">${ftrEsc(b.players[t].name)}</button>`).join('');
  }
  document.getElementById('ftrActions').innerHTML = actions;

  let handHtml = '';
  if (myIdx != null && (b.players[myIdx] || {}).hand && b.players[myIdx].hand.length) {
    let hand = b.players[myIdx].hand;
    let legal = b.my_legal || [];
    let canExchange = isPendingMine && b.pending.actor === myIdx &&
      ((exchangeOut && FTR.target != null) || b.pending.kind === 'exchange_in');
    handHtml = '<b>My hand (' + hand.length + ')</b>' + (canPlay ? ' · ' + legal.length + ' playable' : '') + '<div class="pile">' + hand.map(c => {
      let clickable = (canPlay && legal.includes(c)) || (canExchange && !(myIdx === b.ring_holder && c === 'R1'));
      let attr = clickable ? `onclick="ftrCardClick('${c}')"` : `onclick="ftrShowCard('${c}')"`;
      return ftrCardWithDesc(c, !clickable, attr, `data-ftr-hand="${c}"`);
    }).join('') + '</div>';
  } else if (!FTR.replaying && b.current_is_npc && (b.current_legal || []).length) {
    handHtml = '<div class="small">🤖 NPC legal cards (anyone may tap):</div><div class="pile">' +
      (b.current_legal || []).map(c => ftrCardWithDesc(c, false, `onclick="ftrMove('play',{card:'${c}'})"`, `data-ftr-hand="${c}"`)).join('') + '</div>';
  } else if (!FTR.replaying && b.pending_hand && b.pending_hand.length) {
    handHtml = '<div class="small">🤖 NPC exchange hand (anyone may tap):</div><div class="pile">' +
      b.pending_hand.map(c => ftrCardWithDesc(c, false, `onclick="ftrNpcExchange('${c}')"`, `data-ftr-hand="${c}"`)).join('') + '</div>';
  }
  document.getElementById('ftrHand').innerHTML = handHtml;

  let show = (id, on) => { let e = document.getElementById(id); if (e) e.classList.toggle('hidden', !on); };
  show('ftrJoin', b.phase === 'lobby' && b.is_player === false);
  show('ftrStart', b.phase === 'lobby' && b.is_player);
  document.getElementById('ftrStart').disabled = b.players.length < 2;
  show('ftrHowTo', b.phase === 'lobby');
  show('ftrRingYes', b.phase === 'playing' && b.pending && b.pending.kind === 'ring_choice' && isPendingMine);
  show('ftrRingNo', b.phase === 'playing' && b.pending && b.pending.kind === 'ring_choice' && isPendingMine);
  show('ftrRetry', b.phase === 'round_end' || b.phase === 'chapter_end');
  show('ftrRestart', b.phase === 'round_end' || b.phase === 'chapter_end');
  show('ftrNext', b.phase === 'chapter_end');
  // FB-0192: like the Telegram "New game" button, Rematch shows at
  // chapter_end and game_end — to everyone, not just players.
  show('ftrRematch', b.phase === 'chapter_end' || b.phase === 'game_end');
  ftrFlights(b, flightSnaps);
  FTR.prevBoard = b;
}
window.ftrTarget = function (t) { FTR.target = t; ftrRender(); };
window.ftrShowArt = function (key) {
  let box = document.getElementById('ftrLightbox');
  let card = document.getElementById('ftrLightboxCard');
  if (!box || !card) return;
  // FB-0176: show the character's goal under the enlarged card, like ftrShowCard does.
  let goal = FTR.board && (FTR.board.goals || []).find(x => x.character === key);
  card.innerHTML = ftrChar(key, 'full') +
    `<div class="small">${ftrEsc(ftrCharDesc(key, goal && goal.goal))}</div>`;
  box.classList.remove('hidden');
};
// FB-0174: tap a card you cannot play right now to see it enlarged
// (on touch there is no hover; playable cards play on tap instead).
window.ftrShowCard = function (code) {
  let box = document.getElementById('ftrLightbox');
  let card = document.getElementById('ftrLightboxCard');
  if (!box || !card) return;
  let text = String(code || '');
  let info = FTR_CARD_SUITS[text[0]];
  let style = info ? ftrSpriteStyle(FTR_CARD_SHEET, 8, 5, info.row * 8 + parseInt(text.slice(1), 10) - 1) : '';
  card.innerHTML = `<span class="ftr-card big" style="${style}" aria-label="${ftrEsc(ftrCardDesc(code))}"></span>` +
    `<div class="small">${ftrEsc(ftrCardDesc(code))}</div>`;
  box.classList.remove('hidden');
};
window.ftrCloseArt = function () {
  let box = document.getElementById('ftrLightbox');
  if (box) box.classList.add('hidden');
};
window.ftrMove = ftrMove;
window.ftrCardClick = function (c) {
  let b = FTR.board;
  if (!b) return;
  if (b.phase === 'setup' && b.pending && b.pending.kind === 'exchange_out') {
    ftrMove('out', {card: c, target: FTR.target});
  } else if (b.phase === 'setup' && b.pending && b.pending.kind === 'exchange_in') {
    ftrMove('back', {card: c});
  } else if (b.phase === 'playing') {
    ftrMove('play', {card: c});
  }
};
window.ftrNpcExchange = function (c) {
  let b = FTR.board;
  if (!b || !b.pending) return;
  if (b.pending.kind === 'exchange_out') ftrMove('out', {card: c, target: FTR.target != null ? FTR.target : b.pending.targets[0]});
  else if (b.pending.kind === 'exchange_in') ftrMove('back', {card: c});
};
document.getElementById('ftrJoin').addEventListener('click', () => ftrMove('join'));
document.getElementById('ftrStart').addEventListener('click', () => ftrMove('start'));
document.getElementById('ftrHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(FTR_HOW_TO_PLAY_URL);
    else window.open(FTR_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(FTR_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('ftrRingYes').addEventListener('click', () => ftrMove('ring', {use: true}));
document.getElementById('ftrRingNo').addEventListener('click', () => ftrMove('ring', {use: false}));
document.getElementById('ftrRetry').addEventListener('click', () => ftrMove('retry'));
document.getElementById('ftrRestart').addEventListener('click', () => ftrMove('restart'));
document.getElementById('ftrNext').addEventListener('click', () => ftrMove('next'));
document.getElementById('ftrRematch').addEventListener('click', () => ftrMove('rematch'));
ftrLoad(); // guard inside: route/panel decides (stale-router safe)
