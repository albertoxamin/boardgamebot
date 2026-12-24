// Love Letter Mini App (FB-0335).  Prefix ll (checked against
// every other game script: lv=13 Leaves -- ll was free).
// Board is the UI: tap a card in your hand to play it, tap a
// player's seat to target them, tap a card face in the
// reference strip to make a Guard guess, tap hand cards to
// keep / bottom them for the Chancellor.
const LL_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null, snapMem: {}};
const LL_REPLAY_MAX_MS = 9000;
// FB-0335: tutorial Annalisa linked for the 🎥 How to play button.
const LL_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=WAiI7G3QdOU';
const LL_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/loveletter/rulebook.pdf';
// BGA sheet (release 261119-1938, cards.jpg 1465x1200, cell
// 293x400, 5x3), verified visually + from .bg-card__N_ CSS:
// row0 Guard Priest Handmaid Countess Spy,
// row1 Prince Chancellor King Princess back, row2 Baron.
const LL_CELL = {1: [0, 0], 2: [1, 0], 4: [2, 0], 8: [3, 0],
  0: [4, 0], 5: [0, 1], 6: [1, 1], 7: [2, 1], 9: [3, 1],
  back: [4, 1], 3: [0, 2]};
const LL_SHEET = '/assets/loveletter/images/loveletter-cards.webp';
const LL_EMOJI = {0: '🕵️', 1: '🛡️', 2: '🙏', 3: '🎩', 4: '🧹',
  5: '🤴', 6: '📜', 7: '👑', 8: '🌹', 9: '👸'};

function llLog(s) {
  const e = document.getElementById('llLog');
  if (e) e.textContent += s + '\n';
}
function llApi(path, opts) { return window.apiJson(path, opts); }
function llChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('loveletter')) s = s.slice('loveletter'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function llOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function llCanAct(b) {
  if (LL_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function llCan(b, id) { return !!(llCanAct(b) && llOption(b, id)); }
function llSprite(cell) {
  return `background-image:url(${LL_SHEET});` +
    'background-size:500% 300%;' +
    `background-position:${cell[0] / 4 * 100}% ${cell[1] / 2 * 100}%;`;
}
function llCard(b, value, cls, tag) {
  const m = (b.cards || {})[String(value)] || {};
  return `<span class="ll-card ${cls}" ${tag || ''} ` +
    `style="${llSprite(LL_CELL[value] || LL_CELL.back)}" ` +
    `title="${escapeHtml(value + ' ' + m.name)}"></span>`;
}
function llBack(count, cls, tag) {
  return `<div class="ll-card ${cls || ''}" ${tag || ''} ` +
    `style="${llSprite(LL_CELL.back)}" title="deck">` +
    (count !== undefined
      ? `<span class="ll-badge">${count}</span>` : '') + '</div>';
}

// Centre: deck, face-up burn (2p), and the reference strip of
// every card face with copies still unseen -- during a Guard
// guess, show named choices instead of miniature faces.
function llMain(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="ll-centre"><div class="ll-row">' +
    llBack(b.deck_count, 'll-sz-deck', 'data-ll-deck="1"') +
    '<div class="ll-centre-note">Round ' + b.round +
    '<br>first to ' + b.tokens_to_win + ' ❤️</div>';
  (b.faceup_burn || []).forEach(v => {
    html += llCard(b, v, 'll-sz-deck ll-dim');
  });
  html += '</div>';
  if ((b.last_reveal || []).length && b.round_winners) {
    html += '<div class="ll-reveal">🌙 Last round: ' +
      b.last_reveal.map(r => escapeHtml(r.name) + ' ' +
        (r.card === null ? '—'
          : LL_EMOJI[r.card] + ' ' + r.card)).join(' · ') +
      (b.round_winners.length
        ? ' → 💌 ' + escapeHtml(b.round_winners.join(', '))
        : '') + '</div>';
  }
  (b.peeks || []).forEach(pk => {
    html += '<div class="ll-peek">👁 You saw ' +
      escapeHtml(pk.target_name) + ' holds ' +
      llCard(b, pk.card, 'll-sz-peek') + ' ' + pk.card + ' ' +
      escapeHtml(((b.cards || {})[String(pk.card)] || {}).name || '') +
      '</div>';
  });
  // Reference strip / Guard guess board.
  const seen = {};
  (b.players || []).forEach(p => (p.discard || [])
    .forEach(v => { seen[v] = (seen[v] || 0) + 1; }));
  (b.faceup_burn || []).forEach(v => { seen[v] = (seen[v] || 0) + 1; });
  const me = (b.players || [])[b.me];
  if (me) (me.hand || []).forEach(v => { seen[v] = (seen[v] || 0) + 1; });
  const guessing = llCanAct(b) && b.step === 'guard';
  html += '<div class="ll-ref-label">Copies not yet accounted for</div>' +
    `<div class="ll-ref${guessing ? ' ll-guesses' : ''}">`;
  for (let v = 0; v <= 9; v++) {
    const m = (b.cards || {})[String(v)] || {};
    const left = Math.max(0, (m.copies || 0) - (seen[v] || 0));
    const act = llCan(b, 'guess_' + v) ? 'guess_' + v : '';
    if (guessing) {
      if (act) html += `<button data-ll-act="${act}">` +
        `<b>${v} · ${escapeHtml(m.name)}</b> ×${left}</button>`;
    } else {
      html += `<span class="ll-refcell${left ? '' : ' ll-dim'}">` +
        llCard(b, v, 'll-sz-ref') +
        `<span class="ll-refcount">×${left}</span></span>`;
    }
  }
  return html + '</div></div>';
}

function llPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  const targetAct = llCan(b, 'target_' + i) ? 'target_' + i : '';
  let html = `<div class="ll-player${actor ? ' ll-current' : ''}` +
    `${p.in_round ? '' : ' ll-out'}` +
    `${targetAct ? ' ll-clickable ll-target-seat" data-ll-act="' +
      targetAct : ''}" data-ll-player="${i}">`;
  html += '<div class="ll-phead"><b>' + (actor ? '▶️ ' : '') +
    escapeHtml(p.name) + (p.npc ? ' 🤖' : '') +
    (me ? ' (you)' : '') + '</b>' +
    `<span class="ll-pill">❤️ ${p.tokens}/${b.tokens_to_win}</span>` +
    (p.protected ? '<span class="ll-pill">🧹 protected</span>' : '') +
    (!p.in_round && b.phase !== 'lobby'
      ? '<span class="ll-pill">💔 out</span>' : '') + '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  // Public discard pile, in order.
  if ((p.discard || []).length) {
    html += '<div class="ll-discards">' +
      p.discard.map((v, k) => llCard(b, v, 'll-sz-discard',
        'data-ll-discard="' + i + ':' + k + '"')).join('') +
      '</div>';
  }
  // Own hand face up (tap to play/keep/bottom); others' backs.
  if (me && (p.hand || []).length) {
    html += '<div class="ll-hand ll-own">' + p.hand.map((v, k) => {
      const m = b.cards[v];
      let act = '', cls = '';
      if (b.step === 'play') act = llCan(b, 'play_' + k) ? 'play_' + k : '';
      else if (b.step === 'chancellor_keep')
        act = llCan(b, 'keep_' + k) ? 'keep_' + k : '';
      else if (b.step === 'chancellor_bottom') {
        act = llCan(b, 'bottom_' + k) ? 'bottom_' + k : '';
        if (k === 0) cls += ' ll-kept';
      }
      if (act) cls += ' ll-target';
      else if (llCanAct(b) && b.step === 'play') cls += ' ll-dim';
      const tag = act ? 'button' : 'div';
      return `<${tag} class="ll-choice ${cls}"` +
        (act ? ` data-ll-act="${act}"` : '') + '>' +
        llCard(b, v, 'll-sz-hand',
          'data-ll-cid="hand:' + v + '" data-ll-hand="' + v + ':' + k + '"') +
        `<span><b>${v} · ${escapeHtml(m.name)}</b>` +
        `${escapeHtml(m.text)}</span></${tag}>`;
    }).join('') + '</div>';
  } else if (p.hand_count) {
    html += '<div class="ll-hand">' +
      llBack(undefined, 'll-sz-hand ll-dim').repeat(
        Math.min(p.hand_count, 3)) + '</div>';
  }
  return html + '</div>';
}

function llHint(b) {
  if (!llCanAct(b)) return '';
  const card = b.pending_card;
  if (b.step === 'play') {
    if (b.pending_options.length === 1)
      return 'You must play the Countess with a King or Prince.';
    return 'Tap a card in your hand to play it.';
  }
  if (b.step === 'target')
    return LL_EMOJI[card] + ' Tap the player to target with ' +
      ((b.cards || {})[String(card)] || {}).name + '.';
  if (b.step === 'guard') {
    const t = (b.players || [])[b.pending_target] || {};
    return '🛡️ Guess the card ' +
      escapeHtml(t.name || '') + ' holds (not Guard).';
  }
  if (b.step === 'chancellor_keep')
    return '📜 Tap the one card to keep.';
  if (b.step === 'chancellor_bottom')
    return '📜 Tap which card goes to the very bottom first.';
  return '';
}

// Hand->board flights: a card appended to a discard pile flies
// from the discarder's hand (own hand is face-up; others fly
// from their seat), and a card gained into the viewer's hand
// flies from the deck (King swap: from the target's seat).
// Cards are values with duplicates, so discards diff by list
// suffix and hand gains by multiset.  snapMem keeps the played
// card's hand rect across the target/guard steps.  Never on
// load/lobby/new round (prevBoard/round guards) or an
// unchanged poll (sig guard in llRender).
function llFlights(b, snaps, seats, deckSnap) {
  const prev = LL_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby' ||
      prev.round !== b.round) return;
  const prevMe = (prev.players || [])[prev.me] || {};
  (b.players || []).forEach((p, i) => {
    const pd = ((prev.players || [])[i] || {}).discard || [];
    const nd = p.discard || [];
    if (nd.length <= pd.length ||
        !pd.every((v, k) => nd[k] === v)) return;
    for (let k = pd.length; k < nd.length; k++) {
      const v = nd[k];
      const dest = document.querySelector(
        '[data-ll-discard="' + i + ':' + k + '"]');
      if (!dest) continue;
      let snap = null;
      if (i === b.me && ((prevMe.hand || []).includes(v) ||
          prev.pending_card === v))
        snap = snaps['hand:' + v] || null;
      if (!snap && seats[i])
        snap = {rect: seats[i].rect, html: dest.outerHTML};
      if (!FX.flyTo(dest, snap)) dest.classList.add('ll-pop');
    }
  });
  const me = (b.players || [])[b.me] || {};
  const before = [...(prevMe.hand || [])];
  (me.hand || []).forEach((v, k) => {
    const at = before.indexOf(v);
    if (at >= 0) { before.splice(at, 1); return; }
    const dest = document.querySelector(
      '[data-ll-hand="' + v + ':' + k + '"]');
    if (!dest) return;
    let snap = deckSnap;
    if (prev.pending_card === 7 && prev.pending_target !== null &&
        prev.pending_target !== undefined && seats[prev.pending_target])
      snap = {rect: seats[prev.pending_target].rect,
              html: dest.outerHTML};
    if (!FX.flyTo(dest, snap)) dest.classList.add('ll-pop');
  });
  if ((b.peeks || []).length > (prev.peeks || []).length) {
    const els = document.querySelectorAll('.ll-peek');
    if (els.length) els[els.length - 1].classList.add('ll-pop');
  }
}

function llRender() {
  const b = LL_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + LL_.replaying;
  if (sig === LL_.sig) return;
  LL_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  Object.assign(LL_.snapMem, FX.snap('[data-ll-cid]', 'data-ll-cid'));
  const flightSnaps = LL_.snapMem;
  const flightSeats = FX.snap('[data-ll-player]', 'data-ll-player');
  const deckEl = document.querySelector('[data-ll-deck]');
  const deckSnap = deckEl ? FX.snapEl(deckEl) : null;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '💌 Love Letter' +
    (LL_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (llCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  const lobby = b.phase === 'lobby';
  const seats = renderTableControls('ll', b, LL_.replaying);
  document.getElementById('llTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="ll-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) +
        ' wins the Princess\'s heart!</b>' +
        (b.players || []).map(pl =>
          `<div class="ll-end-line">${escapeHtml(pl.name)}: ` +
          `❤️ ${pl.tokens}</div>`).join('') + '</div>'
      : seats;
  document.getElementById('llMain').innerHTML = llMain(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('llPlayers').innerHTML = lobby ? '' :
    order.map(i => llPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (lobby || b.phase === 'game_end') {
    html = '';
  } else if (LL_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!llCanAct(b)) {
    const meP = (b.players || [])[b.me] || {};
    html = '<p>' + (meP.in_round === false
      ? '💔 You are out this round — watching.'
      : 'Waiting for the active player.') + '</p>';
  } else {
    html = '<p class="ll-hint">' + llHint(b) + '</p>';
  }
  document.getElementById('llActions').innerHTML = html;
  const log = document.getElementById('llLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  if (b.phase === 'game_end' && !LL_.replaying) show('llRematch');
  else hide('llRematch');
  show('llHowTo');
  show('llRulebook');
  llFlights(b, flightSnaps, flightSeats, deckSnap);
  LL_.prevBoard = b;
}

async function llMove(action, extra) {
  if (LL_.pending || LL_.replaying) return;
  LL_.pending = true;
  const body = Object.assign({chat_id: LL_.chat_id, action: action,
    init_data: LL_.init}, extra || {});
  let r;
  try {
    r = await llApi('/api/loveletter/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { LL_.pending = false; llLog('⛔ move failed'); return; }
  LL_.pending = false;
  if (r.error) llLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    llReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { LL_.board = r.game || r.board; llRender(); }
  else llRefresh();
}
function llReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { LL_.board = b; },
    render: llRender,
    maxTotalMs: LL_REPLAY_MAX_MS,
    onStart: () => { LL_.replaying = true; },
    onDone: () => { LL_.replaying = false; }});
}
async function llRefresh() {
  if (!LL_.chat_id || LL_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(LL_.chat_id) +
    '&init_data=' + encodeURIComponent(LL_.init);
  let r;
  try { r = await llApi('/api/loveletter/game' + q); }
  catch (e) { llLoadError(); return; }
  if (r.game) {
    LL_.board = r.game;
    try { llRender(); } catch (e) { llLoadError(); }
  } else llLoadError();
}
function llSchedule() {
  if (LL_.retry) clearTimeout(LL_.retry);
  LL_.retry = setTimeout(llLoad, window.retryMs(LL_));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries.
function llLoadError() {
  if (!LL_.board) {
    document.getElementById('llTurn').textContent =
      '💌 Love Letter — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  llSchedule();
}
async function llSelect(chat_id) {
  if (!chat_id) return;
  LL_.chat_id = chat_id;
  if (LL_.timer) clearInterval(LL_.timer);
  LL_.timer = setInterval(llRefresh, 3000);
  await llRefresh();
}
async function llLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('loveletter') &&
      document.getElementById('loveletter').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router loaded, and
  // say we are loading straight away.
  document.getElementById('loveletter').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'loveletter'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('llTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  LL_.init = tg.init;
  if (!LL_.board) {
    document.getElementById('llTurn').textContent =
      '💌 Love Letter — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = llChatId(tg.start) || llChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || llChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await llApi('/api/loveletter/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await llSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await llApi('/api/loveletter/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await llSelect(pref);
      else {
        const cr = await llApi('/api/loveletter/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await llSelect(cr.game.chat_id || pref);
        else { llLog('⛔ ' + (cr.error || 'create failed')); llLoadError(); }
      }
    } else document.getElementById('llTurn').textContent =
      'Send /loveletter in a chat to start.';
  } catch (e) { llLoadError(); }
}
function llOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function llWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('llJoin', () => llMove('join'));
  on('llNpc', () => llMove('join_npc'));
  on('llStart', () => llMove('start'));
  on('llRematch', () => llMove('rematch'));
  on('llHowTo', () => llOpen(LL_HOW_TO_PLAY_URL));
  on('llRulebook', () => llOpen(LL_RULEBOOK_URL));
  ['llMain', 'llPlayers', 'llActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-ll-act]');
      if (!target || target.disabled) return;
      llMove('act', {choice: target.dataset.llAct});
    });
  });
}
llWire();
llLoad();
