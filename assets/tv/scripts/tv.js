'use strict';
/* FB-0358 TV mode (Flip 7 prototype): plain-browser page, no
   Telegram initData.  The TV (?room=CODE&tv=1) shows the public
   board big + QR; a phone (?room=CODE) joins with a name, stores
   its identity token in localStorage and plays from there.
   Identity = token, so a refresh rejoins the same seat. */
const TV = {room: null, token: null, tvMode: false, board: null,
            prevPiles: null, lastJson: '', sideSig: '', busy: false,
            connErr: false, timer: null};

function tvEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c =>
    ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;',
      "'": '&#39;'}[c]));
}

/* Same timeout discipline as the Mini App's window.apiJson
   (FB-0353): abort after 8s, retry a GET once, never retry a POST
   (a move may have landed — the poll shows the new state).  This
   page is not part of flip7.html, so it carries its own wrapper. */
async function tvApi(path, opts) {
  opts = opts || {};
  const method = opts.method || 'GET';
  for (let attempt = 0; ; attempt++) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    try {
      const r = await fetch(path, Object.assign({}, opts,
        {signal: ctrl.signal, cache: 'no-store'}));
      clearTimeout(timer);
      const data = await r.json();
      data._status = r.status;
      return data;
    } catch (e) {
      clearTimeout(timer);
      if (method !== 'GET' || attempt >= 1) throw e;
      await new Promise(res => setTimeout(res, 1000));
    }
  }
}

function tvPost(path, body) {
  return tvApi(path, {method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body)});
}

/* Flip 7 sprite maps (7x4), mirrored from the Mini App script.
   background-size is 700% 400% in CSS, so positions are % and the
   card scales with --cw (TV big, phone compact). */
const TV_F7_POS = {'0': [0,0], '1': [1,0], '10': [2,0], '11': [3,0],
  '12': [4,0], '2': [5,0], '+8': [6,0], '3': [0,1], '4': [1,1],
  '5': [2,1], '6': [3,1], '7': [4,1], '8': [5,1],
  'Second Chance': [6,1], '9': [0,2], 'back': [1,2], '+10': [2,2],
  '+2': [3,2], '+4': [4,2], '+6': [5,2], 'Freeze': [6,2],
  'Flip Three': [0,3], 'x2': [1,3]};
const TV_F7V_POS = {'zero': [0,0], '1': [1,0], '10': [2,0], '11': [3,0],
  '12': [4,0], '13': [5,0], 'lucky13': [6,0], '2': [0,1], '3': [1,1],
  '4': [2,1], '5': [3,1], '6': [4,1], '7': [5,1], 'unlucky7': [6,1],
  '8': [0,2], '9': [1,2], 'back': [2,2], '-10': [3,2], '-2': [4,2],
  '-4': [5,2], '-6': [6,2], '-8': [0,3], '÷2': [1,3],
  'Discard': [2,3], 'Flip Four!': [3,3], 'Just One More!': [4,3],
  'Steal': [5,3], 'Swap': [6,3]};
const TV_F7V_LABEL = {'zero': 'The Zero', 'unlucky7': 'Unlucky 7',
                   'lucky13': 'Lucky 13'};

function tvCardHtml(face, mode, cls, choice) {
  const revenge = mode === 'revenge';
  const pos = (revenge ? TV_F7V_POS : TV_F7_POS)[String(face)] ||
              (revenge ? [2,2] : [1,2]);
  const label = TV_F7V_LABEL[String(face)] || String(face);
  return '<div class="fcard' + (revenge ? ' revenge' : '') +
    (cls ? ' ' + cls : '') + '" title="' + tvEsc(label) + '"' +
    (choice ? ' data-choice="' + tvEsc(choice) + '"' : '') +
    ' style="background-position:' + (pos[0] / 6 * 100) + '% ' +
    (pos[1] / 3 * 100) + '%"></div>';
}

function tvTokensOf(p) {  // face-up card tokens, mirroring game.py
  const specials = [...(p.specials || [])], tokens = [];
  [...p.numbers].sort((a, b) => a - b).forEach(v => {
    const sp = specials.find(x =>
      ({zero: 0, unlucky7: 7, lucky13: 13})[x] === v);
    if (sp) { specials.splice(specials.indexOf(sp), 1); tokens.push(sp); }
    else tokens.push('n' + v);
  });
  [...p.modifiers].sort((a, b) => {
    const rank = m => (m === 'x2' || m === '÷2') ? 999 : parseInt(m);
    return rank(a) - rank(b);
  }).forEach(m => tokens.push(m === '÷2' ? 'mdiv2' : 'm' + m));
  return tokens;
}

function tvTokenFace(token) {
  if (TV_F7V_LABEL[token]) return token;
  if (token[0] === 'n') return token.slice(1);
  if (token === 'mdiv2') return '÷2';
  if (token[0] === 'm') return token.slice(1);
  return token;
}

function tvHandScore(p) {  // hypothetical hand if stayed now; bust = 0
  if (p.status === 'busted') return 0;
  let t = (p.numbers || []).reduce((a, b) => a + b, 0);
  const mods = p.modifiers || [];
  if ((p.specials || []).length ||
      mods.some(m => m[0] === '-' || m === '÷2')) {
    if ((p.specials || []).includes('zero') && p.numbers.length !== 7)
      return 0;
    if (mods.includes('÷2')) t = Math.floor(t / 2);
    t -= mods.filter(m => m[0] === '-')
             .reduce((a, m) => a - parseInt(m), 0);
    t = Math.max(0, t);
  } else {
    if (mods.includes('x2')) t *= 2;
    t += mods.filter(m => m[0] === '+')
             .reduce((a, m) => a + parseInt(m.slice(1)), 0);
  }
  if (p.numbers.length === 7) t += 15;
  return t;
}

function tvNewIdx(prev, keys) {  // multiset diff: indices of new cards
  const pool = [...prev], out = new Set();
  keys.forEach((k, i) => {
    const j = pool.indexOf(k);
    if (j >= 0) pool.splice(j, 1); else out.add(i);
  });
  return out;
}

function tvJoinUrl() {
  return location.origin + '/tv?room=' + TV.room;
}

function tvChooserIndex(b) {
  if (!b.pending_action) return null;
  const i = b.players.findIndex(
    p => p.user_id === b.pending_action.chooser_id);
  return i >= 0 ? i : null;
}

function tvSeatHtml(p, i, b) {
  const isTurn = b.phase === 'playing' && i === b.current_index;
  const isMe = !TV.tvMode && b.me === i;
  const pa = b.pending_action;
  const iAmChooser = pa && !TV.tvMode && b.me !== null &&
                     tvChooserIndex(b) === b.me;
  const targetable = iAmChooser && pa.step !== 'card' &&
                     (pa.targets || []).includes(i);
  const options = (iAmChooser && pa.step === 'card') ? (pa.options || [])
                                                     : [];
  const tokens = tvTokensOf(p);
  const cards = tokens.map(t => ({v: tvTokenFace(t), token: t}));
  if (p.second_chance) cards.push({v: 'Second Chance', token: 'sc'});
  const keys = cards.map(c => c.token);
  const fresh = TV.prevPiles
    ? tvNewIdx(TV.prevPiles[i] || [], keys) : new Set();
  const pile = cards.map((c, ci) => {
    const cls = [];
    if (fresh.has(ci)) cls.push('card-in');
    const choice = i + ':' + c.token;
    const clickable = options.some(o => o[0] === i && o[1] === c.token);
    if (clickable) cls.push('clickable');
    if (pa && pa.first && pa.first[0] === i && pa.first[1] === c.token)
      cls.push('selected');
    return tvCardHtml(c.v, b.mode, cls.join(' '),
                    clickable ? choice : null);
  }).join('') || '<span class="note">' +
    (b.phase === 'lobby' ? 'waiting…' : 'no cards') + '</span>';
  const flipping = b.flip3 && b.flip3.target_index === i;
  let badges = '';
  if (i === b.dealer_index) badges += '<span class="badge">🎩 Dealer</span>';
  if (isTurn) badges += '<span class="badge turn">▶ Turn</span>';
  if (isMe) badges += '<span class="badge">👤 You</span>';
  if (flipping) badges += '<span class="badge">🎲 Flipping ' +
    b.flip3.remaining + '…</span>';
  if (p.status !== 'active')
    badges += '<span class="badge">' + tvEsc(p.status) + '</span>';
  const hs = tvHandScore(p);
  const handline = b.phase === 'lobby' ? '' :
    '<div class="handline">Hand <b>' + hs + '</b> → total <b>' +
    (p.total + hs) + '</b>' +
    (p.status === 'busted' ? ' (bust: hand 0)' : '') +
    (p.last_round !== null && p.last_round !== undefined
      ? ' · last round +' + p.last_round : '') + '</div>';
  return '<section class="seat ' + tvEsc(p.status) +
    (isTurn ? ' current' : '') + (isMe ? ' me' : '') +
    (targetable ? ' targetable' : '') + '" data-seat="' + i + '">' +
    '<div class="seat-head"><span class="avatar">' +
    tvEsc((p.name || '?').slice(0, 1).toUpperCase()) + '</span>' +
    tvEsc(p.name) + badges +
    '<span class="score">' + p.total + '</span></div>' +
    '<div class="pile">' + pile + '</div>' + handline +
    '</section>';
}

/* New cards fly from the deck pile to their seat (hand→board
   standard); pop-in (.card-in) where there is no deck on screen.
   Diffed only — a poll re-render with the same board never
   re-animates, and the first render animates nothing. */
function tvFlyNewCards(deckRect) {
  if (!deckRect) return;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.querySelectorAll('#board .card-in').forEach(el => {
    const dest = el.getBoundingClientRect();
    if (!dest.width) return;
    const clone = el.cloneNode();
    clone.classList.remove('card-in');
    clone.classList.add('fxflight');
    clone.style.left = deckRect.left + 'px';
    clone.style.top = deckRect.top + 'px';
    clone.style.width = deckRect.width + 'px';
    clone.style.height = deckRect.height + 'px';
    document.body.appendChild(clone);
    el.style.visibility = 'hidden';
    requestAnimationFrame(() => {
      clone.style.transform = 'translate(' +
        (dest.left - deckRect.left) + 'px,' +
        (dest.top - deckRect.top) + 'px) scale(' +
        (dest.width / deckRect.width) + ')';
      clone.style.transformOrigin = 'top left';
    });
    setTimeout(() => {
      clone.remove();
      el.style.visibility = '';
    }, 600);
  });
}

function tvRenderBoard(b) {
  const json = JSON.stringify(b);
  if (json === TV.lastJson) return;  // unchanged poll: no flicker
  const deckEl = document.querySelector('#board .deckpile .fcard');
  const deckRect = deckEl ? deckEl.getBoundingClientRect() : null;
  TV.lastJson = json;
  let html = '';
  if (b.phase === 'game_end') {
    const w = b.players.find(p => p.user_id === b.winner_id);
    html += '<div class="banner">🏆 ' + tvEsc(w ? w.name : '?') +
            ' wins!</div>';
  } else if (b.phase === 'round_end') {
    html += '<div class="banner">Round scored!</div>';
  } else if (b.phase === 'lobby') {
    html += '<div class="banner">🪑 Lobby — ' + b.players.length +
      '/' + b.max_players + ' seated' +
      (b.mode === 'revenge' ? ' · 😈 Revenge' : '') + '</div>';
  }
  if (b.phase !== 'lobby') {
    html += '<div class="deckpile">' + tvCardHtml('back', b.mode) +
      '<div><b>Deck</b> ×' + b.deck_count + '<br><span class="note">' +
      'Round ' + b.round + ' · Dealer ' + tvEsc(b.dealer || '—') +
      ' · first to 200</span></div></div>';
  }
  html += '<div class="seats' +
    (b.phase === 'lobby' ? ' lobby' : '') + '">' +
    b.players.map((p, i) => tvSeatHtml(p, i, b)).join('') + '</div>';
  if (!b.players.length)
    html += '<div class="banner">📱 Scan the QR code to join!</div>';
  document.getElementById('board').innerHTML = html;
  TV.prevPiles = b.players.map(p => {
    const t = tvTokensOf(p);
    if (p.second_chance) t.push('sc');
    return t;
  });
  tvFlyNewCards(deckRect);
}

function tvRenderHeader(b) {
  document.getElementById('title').textContent =
    b.mode === 'revenge' ? '📺 Flip 7 Revenge' : '📺 Flip 7';
  const chip = document.getElementById('roomchip');
  chip.textContent = 'Room ' + TV.room;
  chip.classList.remove('hidden');
  const t = document.getElementById('turn');
  const pa = b.pending_action;
  if (b.flip3) {
    const tgt = b.players[b.flip3.target_index];
    t.textContent = '🎲 ' + (tgt ? tgt.name : '?') + ' is flipping…';
  } else if (pa) {
    const ci = tvChooserIndex(b);
    const who = ci !== null ? b.players[ci].name : '?';
    t.textContent = (!TV.tvMode && b.me !== null && ci === b.me)
      ? '❓ ' + pa.action + ': tap ' +
        (pa.step === 'card' ? 'a card' : 'a player')
      : '❓ ' + who + ' chooses who gets ' + pa.action;
  } else if (b.phase === 'playing') {
    const cur = b.players[b.current_index];
    t.textContent = !TV.tvMode && b.me === b.current_index
      ? '👉 Your turn — Hit or Stay?'
      : '👉 ' + (cur ? cur.name : '?') + "'s turn";
  } else if (b.phase === 'lobby') {
    t.textContent = b.players.length < 2
      ? '🪑 Waiting for players…' : '🪑 Ready — anyone can start';
  } else if (b.phase === 'round_end') {
    t.textContent = '✅ Round scored';
  } else if (b.phase === 'game_end') {
    t.textContent = '🏆 Game over';
  } else {
    t.textContent = '';
  }
  const ev = (b.events || []).slice(-3);
  document.getElementById('events').innerHTML =
    (TV.connErr
      ? '<div>⏳ caricamento… riprovo tra pochi secondi.</div>' : '') +
    ev.map(e => '<div>' + tvEsc(e) + '</div>').join('');
}

function tvRenderSide(b) {
  const me = b.me !== null && !TV.tvMode;
  const myTurn = me && b.phase === 'playing' && !b.pending_action &&
                 b.current_index === b.me;
  const cur = b.players[b.current_index];
  const zeroForced = !!(cur && (cur.specials || []).includes('zero'));
  const sig = [b.phase, b.me, TV.tvMode, b.join_open, b.players.length,
               myTurn, zeroForced, b.mode, TV.busy,
               b.pending_action ? b.pending_action.action : ''].join('|');
  if (sig === TV.sideSig) return;
  TV.sideSig = sig;
  const side = document.getElementById('side');
  const nameInput = document.getElementById('nameinput');
  const typedName = nameInput ? nameInput.value : '';
  const hadFocus = nameInput && document.activeElement === nameInput;
  side.classList.toggle('small', b.phase !== 'lobby');
  let html = '';
  if (b.phase === 'lobby')
    html += '<h2>📱 Scan to join</h2>';
  html += '<img id="qr" alt="QR code to join room ' + tvEsc(TV.room) +
    '" src="/api/tv/qr?u=' + encodeURIComponent(tvJoinUrl()) + '">' +
    '<div id="code">' + tvEsc(TV.room) + '</div>' +
    '<div id="joinurl">' + tvEsc(tvJoinUrl()) + '</div>' +
    '<div id="sideerr" role="alert"></div><div id="controls">';
  if (me && b.phase === 'lobby') {
    html += '<button id="startbtn" type="button"' +
      (b.players.length < 2 || TV.busy ? ' disabled' : '') +
      '>▶️ Start game (' + b.players.length + ' players)</button>' +
      '<button id="revengebtn" class="ghost" type="button"' +
      (TV.busy ? ' disabled' : '') + '>' +
      (b.mode === 'revenge' ? '😈 Revenge: ON (tap for classic)'
                            : '😈 Revenge: off (tap for With a Vengeance)') +
      '</button>';
  } else if (myTurn) {
    html += '<div class="row"><button id="hitbtn" type="button"' +
      (TV.busy ? ' disabled' : '') + '>🎴 Hit' +
      (zeroForced ? ' (The Zero forces it)' : '') + '</button>' +
      (zeroForced ? '' :
        '<button id="staybtn" type="button"' +
        (TV.busy ? ' disabled' : '') + '>✅ Stay</button>') +
      '</div>';
  } else if (me && b.phase === 'round_end') {
    html += '<button id="nextbtn" type="button"' +
      (TV.busy ? ' disabled' : '') + '>▶️ Next round</button>';
  } else if (me && b.phase === 'game_end') {
    html += '<button id="rematchbtn" type="button"' +
      (TV.busy ? ' disabled' : '') + '>🔄 Rematch</button>';
  } else if (!me && b.me === null && b.join_open && !TV.tvMode) {
    html += '<input id="nameinput" type="text" maxlength="24" ' +
      'placeholder="Your name" autocomplete="name" value="' +
      tvEsc(typedName || localStorage.getItem('tv_name') || '') + '">' +
      '<button id="joinroom" type="button"' +
      (TV.busy ? ' disabled' : '') + '>🙋 Join game</button>';
  } else if (!TV.tvMode && b.me === null && !b.join_open &&
             b.phase !== 'lobby') {
    html += '<p class="note">👁 Spectating — view only. ' +
      'Joining opens again in the next lobby.</p>';
  } else if (me && b.pending_action &&
             tvChooserIndex(b) === b.me) {
    html += '<p class="note">❓ Tap ' +
      (b.pending_action.step === 'card' ? 'a card on the board'
                                        : 'a player on the board') +
      ' for <b>' + tvEsc(b.pending_action.action) + '</b>.</p>';
  }
  html += '</div>';
  html += '<button class="toggle" id="viewtoggle" type="button">' +
    (TV.tvMode
      ? (b.me !== null ? '🎮 Back to my seat'
                       : '🎮 Join as a player on this screen')
      : '📺 This screen is the TV') + '</button>';
  side.innerHTML = html;
  if (hadFocus) {
    const ni = document.getElementById('nameinput');
    if (ni) { ni.focus(); ni.setSelectionRange(ni.value.length,
                                                ni.value.length); }
  }
}

function tvRender(b) {
  TV.board = b;
  tvRenderHeader(b);
  tvRenderBoard(b);
  tvRenderSide(b);
}

function tvSideError(msg) {
  const el = document.getElementById('sideerr');
  if (el) el.textContent = msg ? '⛔ ' + msg : '';
}

async function tvLoad() {
  try {
    const r = await tvApi('/api/tv/game?room=' +
      encodeURIComponent(TV.room) +
      (TV.token ? '&token=' + encodeURIComponent(TV.token) : ''));
    if (r._status === 404) {
      clearInterval(TV.timer);
      document.getElementById('board').innerHTML =
        '<div class="banner">⛔ Room ' + tvEsc(TV.room) +
        ' not found — it may have expired.</div>' +
        '<button id="backbtn" type="button">📺 Create a new room</button>';
      document.getElementById('side').innerHTML = '';
      document.getElementById('turn').textContent = '';
      return;
    }
    if (!r.ok || !r.board) throw new Error(r.error || 'load failed');
    TV.connErr = false;
    tvRender(r.board);
  } catch (e) {
    TV.connErr = true;
    if (!TV.board) {
      document.getElementById('turn').textContent =
        '⏳ caricamento… riprovo tra pochi secondi.';
    } else {
      tvRenderHeader(TV.board);
    }
  }
}

async function tvMove(action, target) {
  if (TV.busy || !TV.token) return;
  TV.busy = true;
  TV.sideSig = '';
  if (TV.board) tvRenderSide(TV.board);
  try {
    const r = await tvPost('/api/tv/move', {room: TV.room,
      token: TV.token, action: action, target_index: target});
    if (r.board) tvRender(r.board);
    if (r.error) tvSideError(r.error);
  } catch (e) {
    tvSideError('move failed — check connection, the board will refresh');
  } finally {
    TV.busy = false;
    TV.sideSig = '';
    if (TV.board) tvRenderSide(TV.board);
    tvLoad();
  }
}

async function tvJoinRoom() {
  const input = document.getElementById('nameinput');
  const name = input ? input.value.trim() : '';
  if (!name) { tvSideError('enter a name first'); return; }
  TV.busy = true;
  try {
    const r = await tvPost('/api/tv/join', {room: TV.room, name: name});
    if (!r.ok) { tvSideError(r.error || 'join failed'); return; }
    TV.token = r.token;
    localStorage.setItem('tv_token_' + TV.room, r.token);
    localStorage.setItem('tv_name', r.name);
    TV.sideSig = '';
    if (r.board) tvRender(r.board);
  } catch (e) {
    tvSideError('join failed — check connection and try again');
  } finally {
    TV.busy = false;
    TV.sideSig = '';
    if (TV.board) tvRenderSide(TV.board);
  }
}

function tvInitRoom() {
  document.getElementById('landing').classList.add('hidden');
  document.querySelector('header').classList.remove('hidden');
  const layout = document.getElementById('layout');
  layout.classList.remove('hidden');
  document.getElementById('turn').textContent = '⏳ caricamento…';
  tvLoad();
  TV.timer = setInterval(tvLoad, 1600);
}

function tvInitLanding() {
  document.getElementById('layout').classList.add('hidden');
  document.querySelector('header').classList.add('hidden');
  document.getElementById('events').innerHTML = '';
  const landing = document.getElementById('landing');
  landing.classList.remove('hidden');
  document.getElementById('turn').textContent = '';
  document.getElementById('createbtn').addEventListener('click',
    async () => {
      const err = document.getElementById('err');
      err.textContent = '';
      try {
        const r = await tvPost('/api/tv/create', {game: 'flip7'});
        if (!r.ok) throw new Error(r.error || 'create failed');
        location.search = '?room=' + r.room + '&tv=1';
      } catch (e) {
        err.textContent = '⛔ Could not create a room — riprovo? ' +
          'Check the connection and tap again.';
      }
    });
  const go = () => {
    const code = document.getElementById('codeinput').value
      .trim().toUpperCase();
    if (code.length === 5) location.search = '?room=' + code;
    else document.getElementById('err').textContent =
      '⛔ Room codes are 5 characters.';
  };
  document.getElementById('joinbtn').addEventListener('click', go);
  document.getElementById('codeinput').addEventListener('keydown', e => {
    if (e.key === 'Enter') go();
  });
}

document.getElementById('side').addEventListener('click', e => {
  const id = e.target.id;
  if (id === 'startbtn') tvMove('start');
  else if (id === 'revengebtn') tvMove('revenge');
  else if (id === 'hitbtn') tvMove('hit');
  else if (id === 'staybtn') tvMove('stay');
  else if (id === 'nextbtn') tvMove('next');
  else if (id === 'rematchbtn') tvMove('rematch');
  else if (id === 'joinroom') tvJoinRoom();
  else if (id === 'viewtoggle') {
    location.search = '?room=' + TV.room + (TV.tvMode ? '' : '&tv=1');
  }
});
document.getElementById('board').addEventListener('click', e => {
  if (e.target.id === 'backbtn') { location.search = ''; return; }
  const card = e.target.closest('[data-choice]');
  if (card) { tvMove('action', card.dataset.choice); return; }
  const seat = e.target.closest('.seat.targetable');
  if (seat) tvMove('action', parseInt(seat.dataset.seat, 10));
});
document.getElementById('side').addEventListener('keydown', e => {
  if (e.target.id === 'nameinput' && e.key === 'Enter') tvJoinRoom();
});

(function tvMain() {
  const q = new URLSearchParams(location.search);
  const room = (q.get('room') || '').trim().toUpperCase();
  TV.tvMode = q.get('tv') === '1';
  if (/^[A-Z2-9]{5}$/.test(room)) {
    TV.room = room;
    TV.token = localStorage.getItem('tv_token_' + room);
    tvInitRoom();
  } else {
    tvInitLanding();
  }
})();
