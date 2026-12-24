// Sea Salt and Paper Mini App (FB-0330).  Prefix ss (unique).
// Board-is-UI: tap the deck / discard tops to draw, tap hand
// cards to select a duo/trio/mermaids (auto-plays when the
// selection matches a server option), tap piles/cards/seats in
// sub-steps.  Only STOP / LAST CHANCE / End turn / Skip and the
// lobby toggles are buttons.
const SS_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  selected: [], discardPick: null, prevBoard: null, snapMem: {}};
const SS_REPLAY_MAX_MS = 7000;
// FB-0330: tutorial + rulebooks Annalisa attached.
const SS_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=oxz2BEAAaR8';
const SS_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/seasaltpaper/rulebook.pdf';
const SS_RULEBOOK_SALT_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/seasaltpaper/rulebook-extra-salt.pdf';
const SS_RULEBOOK_PEPPER_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/seasaltpaper/rulebook-extra-pepper.pdf';

function ssLog(s) {
  const e = document.getElementById('ssLog');
  if (e) e.textContent += s + '\n';
}
function ssApi(path, opts) { return window.apiJson(path, opts); }
function ssChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('seasaltpaper')) s = s.slice('seasaltpaper'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function ssOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function ssCanAct(b) { return !!(b.can_act && !SS_.replaying); }
function ssCan(b, id) { return !!(ssCanAct(b) && ssOption(b, id)); }

// BGA sheets: base 10x6, Extra Salt 8x1, events 1x12 landscape,
// card back single.  Cell coords come from the engine card data.
function ssCard(b, cid, act, cls, badge) {
  if (cid === null || cid === undefined)
    return `<div class="ss-card ss-empty ${cls || ''}"></div>`;
  const card = (b.cards || {})[String(cid)] || {};
  const salt = card.sheet === 'salt';
  const pos = salt
    ? `${(card.col / 7 * 100).toFixed(2)}% 0`
    : `${(card.col / 9 * 100).toFixed(2)}% ${(card.row / 5 * 100).toFixed(2)}%`;
  const click = act ? ` ss-clickable" data-ss-act="${escapeHtml(act)}` : '';
  const sel = SS_.selected.includes(cid) ? ' ss-selected' : '';
  return `<div class="ss-card ${salt ? 'ss-salt' : 'ss-base'} ${cls || ''}${sel}${click}" data-ss-cid="${cid}" ` +
    `style="background-position:${pos}" title="${escapeHtml(card.label || '')}">` +
    (badge ? `<span class="ss-badge">${escapeHtml(badge)}</span>` : '') +
    '</div>';
}
function ssBack(act, cls, badge) {
  const click = act ? ` ss-clickable" data-ss-act="${escapeHtml(act)}` : '';
  return `<div class="ss-card ss-back ${cls || ''}${click}" data-ss-back="1" title="Deck">` +
    (badge ? `<span class="ss-badge">${escapeHtml(badge)}</span>` : '') +
    '</div>';
}
function ssEventCard(b, idx, act, cls) {
  if (idx === null || idx === undefined) return '';
  const ev = (b.events_list || [])[idx] || {};
  const click = act ? ` ss-clickable" data-ss-act="${escapeHtml(act)}` : '';
  return `<div class="ss-event ${cls || ''}${click}" ` +
    `style="background-position:0 ${(idx / 11 * 100).toFixed(2)}%" ` +
    `title="${escapeHtml((ev.name || '') + ' — ' + (ev.text || ''))}">` +
    `<span class="ss-event-name">${escapeHtml(ev.name || '')}</span></div>`;
}

function ssCentre(b) {
  if (b.phase === 'lobby' || b.phase === 'game_end') return '';
  let html = '';
  if (b.round_event !== null && b.round_event !== undefined)
    html += '<div class="ss-centre">' + ssEventCard(b, b.round_event) + '</div>';
  html += '<div class="ss-centre">';
  const drawAct = ssCan(b, 'draw_deck') ? 'draw_deck'
    : ssCan(b, 'draw_restricted') ? 'draw_restricted' : '';
  html += ssBack(drawAct, drawAct ? 'ss-target' : '', String(b.deck_count));
  for (let i = 0; i < 2; i++) {
    const pile = (b.discards || [])[i] || {};
    let act = '';
    if (ssCan(b, 'take' + i)) act = 'take' + i;
    else if (ssCan(b, 'crab_pile' + i)) act = 'crab_pile' + i;
    else if (ssCan(b, 'angel' + i)) act = 'angel' + i;
    else if (b.step === 'discard_one' && SS_.discardPick !== null &&
             ssCan(b, `discard_${SS_.discardPick}_${i}`))
      act = `discard_${SS_.discardPick}_${i}`;
    html += ssCard(b, pile.top, act, act ? 'ss-target' : '',
      pile.count ? String(pile.count) : '');
  }
  html += '</div>';
  // Private sub-step cards (only sent to the acting viewer).
  const priv = b.private || {};
  if (b.step === 'discard_one' && priv.drawn) {
    html += '<div class="ss-hint">Tap the drawn card to discard, ' +
      'then tap a discard pile.</div><div class="ss-centre">' +
      priv.drawn.map(cid =>
        `<div data-ss-pick="${cid}">` +
        ssCard(b, cid, '', 'ss-target' +
          (SS_.discardPick === cid ? ' ss-selected' : '')) +
        '</div>').join('') + '</div>';
  }
  if (b.step === 'crab_pick' && priv.crab_cards) {
    html += '<div class="ss-hint">🦀 Tap a card from the pile to take it.</div>' +
      '<div class="ss-centre ss-wrap">' + priv.crab_cards.map(cid =>
        ssCard(b, cid, ssCan(b, 'crab_take_' + cid)
          ? 'crab_take_' + cid : '', 'ss-card-sm ss-target')).join('') +
      '</div>';
  }
  if (b.step === 'lobster_pick' && priv.lobster_cards) {
    html += '<div class="ss-hint">🦞 Tap one of the top five to keep.</div>' +
      '<div class="ss-centre ss-wrap">' + priv.lobster_cards.map(cid =>
        ssCard(b, cid, ssCan(b, 'lobster_take_' + cid)
          ? 'lobster_take_' + cid : '', 'ss-target')).join('') + '</div>';
  }
  if ((b.step === 'rodeo_own' || b.step === 'rodeo_theirs') && priv.peek) {
    const target = (b.players || [])[priv.peek_player] || {};
    html += `<div class="ss-hint">🤠 ${escapeHtml(target.name || '')}'s hand — ` +
      (b.step === 'rodeo_own'
        ? 'tap one of your cards below to swap.'
        : 'tap the card you take.') + '</div>' +
      '<div class="ss-centre ss-wrap">' + priv.peek.map(cid =>
        ssCard(b, cid,
          b.step === 'rodeo_theirs' && ssCan(b, 'swap_theirs_' + cid)
            ? 'swap_theirs_' + cid : '',
          'ss-card-sm' + (b.step === 'rodeo_theirs' ? ' ss-target' : '')))
        .join('') + '</div>';
  }
  if (b.event_choice) {
    html += '<div class="ss-hint">🌶️ Choose which event card to keep.</div>' +
      '<div class="ss-centre">' +
      ssEventCard(b, b.event_choice.new, ssCan(b, 'keep_new') ? 'keep_new' : '',
        'ss-target') + '</div>';
  }
  return html;
}

function ssPlayer(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="ss-player${actor ? ' ss-current' : ''}" data-ss-player="${i}">`;
  const targetAct = (ssCan(b, 'target' + i) ? 'target' + i : '');
  html += `<div class="ss-phead${targetAct ? ' ss-clickable ss-target-head" data-ss-act="' + targetAct : ''}">` +
    `<b>${actor ? '▶️ ' : ''}${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}` +
    `${me ? ' (you)' : ''}</b>` +
    `<span class="ss-pill">⭐ ${p.total}</span>` +
    (p.score !== undefined
      ? `<span class="ss-pill">🂠 ${p.score} pts</span>` : '') +
    (p.restricted ? '<span class="ss-pill">🪼 draw-only</span>' : '') +
    (p.protected ? '<span class="ss-pill">🛡️ protected</span>' : '') +
    (p.face_down_shell ? '<span class="ss-pill">🪸 immune</span>' : '') +
    (b.caller === i
      ? `<span class="ss-pill">${b.call_kind === 'stop' ? '🛑 STOP' : '🎲 LAST CHANCE'}</span>`
      : '') +
    '</div>';
  if (p.event !== null && p.event !== undefined)
    html += ssEventCard(b, p.event,
      b.event_choice && me && ssCan(b, 'keep_old') ? 'keep_old' : '',
      'ss-event-sm');
  if (b.phase === 'lobby') return html + '</div>';
  // Played groups (public); steal-pair targets in Water Rodeo.
  if ((p.played || []).length) {
    html += '<div class="ss-played">' + p.played.map((grp, gi) => {
      const act = ssCan(b, `stealpair_${i}_${gi}`)
        ? `stealpair_${i}_${gi}` : '';
      return `<span class="ss-group${act ? ' ss-clickable ss-target" data-ss-act="' + act : ''}">` +
        grp.map(cid => ssCard(b, cid, '', 'ss-card-sm')).join('') +
        '</span>';
    }).join('') + '</div>';
  }
  // Own / revealed hand; others as card backs.
  if (p.hand) {
    const myTurnPlay = me && actor && b.step === 'play' && ssCanAct(b);
    const rodeoOwn = me && actor && b.step === 'rodeo_own';
    html += '<div class="ss-hand">' + p.hand.map(cid => {
      if (rodeoOwn && ssCan(b, 'swap_own_' + cid))
        return ssCard(b, cid, 'swap_own_' + cid, 'ss-target');
      if (myTurnPlay)
        return `<div data-ss-select="${cid}">` +
          ssCard(b, cid, '', 'ss-clickable') + '</div>';
      return ssCard(b, cid, '', '');
    }).join('') + '</div>';
  } else if (p.hand_count) {
    html += '<div class="ss-hand">' +
      Array.from({length: p.hand_count}, () => ssBack('', 'ss-card-sm'))
        .join('') + '</div>';
  }
  return html + '</div>';
}

function ssHint(b) {
  if (b.phase === 'lobby') {
    const exp = b.expansions || {};
    return '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 4) + ' players, 2-4).' +
      (exp.extra_salt ? ' 🧂 Extra Salt on.' : '') +
      (exp.extra_pepper ? ' 🌶️ Extra Pepper on.' : '') + '</p>';
  }
  if (b.phase === 'game_end') return '';
  if (SS_.replaying) return '<p>🤖 NPC is playing… tap to skip</p>';
  if (!b.is_player)
    return '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  if (!ssCanAct(b)) return '<p>Waiting for the active player.</p>';
  const hints = {
    draw: 'Tap the deck to draw 2 and keep 1, or tap a discard top to take it.',
    discard_one: 'Tap the drawn card to discard, then a discard pile.',
    play: 'Tap two hand cards to play a duo (add a ⭐ starfish for a trio), ' +
      'then end your turn or call STOP / LAST CHANCE at 7+ pts.',
    crab_pile: '🦀 Tap a discard pile to search it.',
    crab_pick: '🦀 Tap a card to take it.',
    lobster_pick: '🦞 Tap one card to keep.',
    steal_target: '🦈 Tap a player to steal a random card from them.',
    rodeo_target: '🤠 Tap a player whose hand you look at.',
    rodeo_own: '🤠 Tap one of your cards to swap away.',
    rodeo_theirs: '🤠 Tap the card you take.',
    steal_pair: '🤠 Tap a played pair to steal it.',
    angelfish: '🐠 Both discard tops share a colour — tap one to take it.',
    event_choice: '🌶️ Tap the event card you keep.',
  };
  return `<p class="ss-hint">${hints[b.step] || ''} ` +
    `<span class="ss-left">Round ${b.round} · first to ${b.target}</span></p>`;
}

function ssPop(el, delay) {
  if (!el || FX.reduced() || !el.animate) return;
  el.animate([{opacity: 0, transform: 'scale(.55)'},
    {opacity: 1, transform: 'scale(1.12)', offset: .6},
    {opacity: 1, transform: 'scale(1)'}],
    {duration: 450, delay: delay || 0,
     easing: 'cubic-bezier(.2,1.4,.4,1)'});
}
function ssSeatSnap(seat, dest) {
  if (!seat || !dest) return null;
  const r = seat.rect, d = dest.getBoundingClientRect();
  return {rect: {left: r.left + 6, top: r.top + 6,
    width: d.width, height: d.height}, html: dest.outerHTML};
}

// Hand->board flights: hand -> played duo/trio, deck -> drawn
// pair, drawn -> hand / discard pile, discard top -> hand,
// played pair stolen across seats.  Zone diff prev vs new board
// (own move + each NPC replay frame; never load/lobby/poll -
// the sig guard returns on an unchanged poll).  An NPC's hand is
// not rendered, so NPC played cards fly from their seat and an
// NPC discard pops on the pile.  snapMem keeps source rects for
// cards that leave the DOM a step before landing (crab/lobster
// picks).  Pop-in where no source was ever rendered (steal).
function ssZones(b) {
  const z = {};
  (b.discards || []).forEach((pile, i) => {
    if (pile && pile.top !== null && pile.top !== undefined)
      z[pile.top] = 'discard:' + i;
  });
  const priv = b.private || {};
  (priv.drawn || []).forEach(cid => { z[cid] = 'drawn'; });
  (b.players || []).forEach((p, i) => {
    (p.played || []).forEach(grp =>
      (grp || []).forEach(cid => { z[cid] = 'played:' + i; }));
    if (p.hand) p.hand.forEach(cid => { z[cid] = 'hand:' + i; });
  });
  return z;
}
function ssFlights(b, snaps, seats, deckSnap) {
  const prev = SS_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const before = ssZones(prev), after = ssZones(b);
  Object.entries(after).forEach(([cid, zone]) => {
    if (before[cid] === zone) return;
    const seatIdx = zone.split(':')[1];
    const dest = document.querySelector(
      zone.startsWith('played:')
        ? `#ssPlayers [data-ss-player="${seatIdx}"] .ss-played [data-ss-cid="${cid}"]`
      : zone.startsWith('hand:')
        ? `#ssPlayers [data-ss-player="${seatIdx}"] .ss-hand [data-ss-cid="${cid}"]`
      : `#ssMain [data-ss-cid="${cid}"]`);
    if (!dest) return;
    let snap = snaps[cid];
    if (!snap && zone === 'drawn') snap = deckSnap;
    if (!snap && zone.startsWith('played:'))
      snap = ssSeatSnap(seats[seatIdx], dest);
    if (!FX.flyTo(dest, snap)) ssPop(dest);
  });
}

function ssRender() {
  const b = SS_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + SS_.replaying + '|' +
    SS_.selected.join(',') + '|' + SS_.discardPick;
  if (sig === SS_.sig) return;
  SS_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  Object.assign(SS_.snapMem, FX.snap('[data-ss-cid]', 'data-ss-cid'));
  const flightSnaps = SS_.snapMem;
  const flightSeats = FX.snap('[data-ss-player]', 'data-ss-player');
  const deckEl = document.querySelector('#ssMain [data-ss-back]');
  const deckSnap = deckEl ? FX.snapEl(deckEl) : null;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🐚 Sea Salt and Paper' +
    (SS_.replaying ? ' — 🤖 NPC is playing… tap to skip'
      : b.phase === 'play' && cur
        ? (ssCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
        : '');
  document.getElementById('ssTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="ss-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="ss-end-line">${escapeHtml(pl.name)}: ⭐ ${pl.total}</div>`)
          .join('') + '</div>'
      : '';
  document.getElementById('ssMain').innerHTML = ssCentre(b);
  document.getElementById('ssPlayers').innerHTML =
    (b.players || []).map((p, i) => ssPlayer(b, p, i)).join('');
  let html = ssHint(b);
  if (b.phase === 'play' && ssCanAct(b)) {
    const buttons = [
      ['stop', '🛑 STOP'], ['lastchance', '🎲 LAST CHANCE'],
      ['play_mermaids', '🧜 Place mermaids — win!'],
      ['skip', '⏭️ Skip'], ['endturn', '✅ End turn']];
    html += buttons.filter(([id]) => ssCan(b, id)).map(([id, label]) =>
      `<button class="ss-actbtn" data-ss-act="${id}">${label}</button>`)
      .join('');
    // Coral Reef shell: tap-to-place needs a mode button first.
    const shellOpts = (b.pending_options || [])
      .filter(o => o.id.startsWith('shell_down_'));
    if (shellOpts.length)
      html += shellOpts.map(o =>
        `<button class="ss-actbtn" data-ss-act="${o.id}">🪸 Shell face down (immune)</button>`)
        .join('');
  }
  if (b.phase === 'lobby' && b.is_player) {
    const exp = b.expansions || {};
    html += `<button class="ss-toggle${exp.extra_salt ? ' ss-on' : ''}" ` +
      `data-ss-move="extra_salt">🧂 Extra Salt: ${exp.extra_salt ? 'on' : 'off'}</button>` +
      `<button class="ss-toggle${exp.extra_pepper ? ' ss-on' : ''}" ` +
      `data-ss-move="extra_pepper">🌶️ Extra Pepper: ${exp.extra_pepper ? 'on' : 'off'}</button>`;
  }
  if ((b.last_breakdown || []).length && b.phase !== 'lobby') {
    html += '<div class="ss-breakdown">Last round: ' +
      b.last_breakdown.map(r =>
        `${escapeHtml(r.name)} ${r.card_score} pts` +
        (r.bonus ? ` +${r.bonus} colour` : '') +
        ` → +${r.gained}`).join(' · ') + '</div>';
  }
  document.getElementById('ssActions').innerHTML = html;
  const log = document.getElementById('ssLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('ssJoin'); else hide('ssJoin');
  if (lobby && b.is_player) show('ssNpc'); else hide('ssNpc');
  if (lobby && b.is_player) show('ssStart'); else hide('ssStart');
  if (b.phase === 'game_end' && !SS_.replaying) show('ssRematch');
  else hide('ssRematch');
  show('ssHowTo'); show('ssRulebook');
  show('ssRulebookSalt'); show('ssRulebookPepper');
  ssFlights(b, flightSnaps, flightSeats, deckSnap);
  SS_.prevBoard = b;
}

// Hand-card selection: when the selected set exactly matches a
// duo/trio option, play it.
function ssSelectCard(cid) {
  const b = SS_.board;
  if (!b || !ssCanAct(b) || b.step !== 'play') return;
  const at = SS_.selected.indexOf(cid);
  if (at >= 0) SS_.selected.splice(at, 1);
  else SS_.selected.push(cid);
  const sel = SS_.selected;
  const opts = (b.pending_options || []).map(o => o.id);
  const match = opts.find(id => {
    const parts = id.split('_');
    if (parts[0] !== 'play' && parts[0] !== 'trio') return false;
    const ids = parts.slice(1).map(Number);
    return ids.length === sel.length &&
      ids.every(x => sel.includes(x));
  });
  if (match) {
    SS_.selected = [];
    ssMove('act', {choice: match});
    return;
  }
  if (sel.length >= 3) SS_.selected = [cid];
  SS_.sig = '';
  ssRender();
}

async function ssMove(action, extra) {
  if (SS_.pending || SS_.replaying) return;
  SS_.pending = true;
  const body = Object.assign({chat_id: SS_.chat_id, action: action,
    init_data: SS_.init}, extra || {});
  let r;
  try {
    r = await ssApi('/api/seasaltpaper/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { SS_.pending = false; ssLog('⛔ move failed'); return; }
  SS_.pending = false;
  SS_.selected = [];
  SS_.discardPick = null;
  if (r.error) ssLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    ssReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { SS_.board = r.game || r.board; ssRender(); }
  else ssRefresh();
}
function ssReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { SS_.board = b; },
    render: ssRender,
    maxTotalMs: SS_REPLAY_MAX_MS,
    onStart: () => { SS_.replaying = true; },
    onDone: () => { SS_.replaying = false; }});
}
async function ssRefresh() {
  if (!SS_.chat_id || SS_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(SS_.chat_id) +
    '&init_data=' + encodeURIComponent(SS_.init);
  let r;
  try { r = await ssApi('/api/seasaltpaper/game' + q); }
  catch (e) { ssLoadError(); return; }
  if (r.game) {
    SS_.board = r.game;
    try { ssRender(); } catch (e) { ssLoadError(); }
  } else ssLoadError();
}
function ssSchedule() {
  if (SS_.retry) clearTimeout(SS_.retry);
  SS_.retry = setTimeout(ssLoad, window.retryMs(SS_));
}
// Never-blank loader: any load failure shows a message and
// retries, instead of an empty Mini App (FB-0355 pattern).
function ssLoadError() {
  if (!SS_.board) {
    document.getElementById('ssTurn').textContent =
      '🐚 Sea Salt and Paper — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  ssSchedule();
}
async function ssSelect(chat_id) {
  if (!chat_id) return;
  SS_.chat_id = chat_id;
  if (SS_.timer) clearInterval(SS_.timer);
  SS_.timer = setInterval(ssRefresh, 3000);
  await ssRefresh();
}
async function ssLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('seasaltpaper') &&
      document.getElementById('seasaltpaper').classList.contains('hidden'))
    return;
  // Never-blank loader (FB-0355 Solstis pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request used to leave a blank panel, no hint at all.
  document.getElementById('seasaltpaper').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'seasaltpaper'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('ssTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  SS_.init = tg.init;
  if (!SS_.board) {
    document.getElementById('ssTurn').textContent =
      '🐚 Sea Salt and Paper — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = ssChatId(tg.start) || ssChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || ssChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await ssApi('/api/seasaltpaper/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await ssSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await ssApi('/api/seasaltpaper/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await ssSelect(pref);
      else {
        const cr = await ssApi('/api/seasaltpaper/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await ssSelect(cr.game.chat_id || pref);
        else { ssLog('⛔ ' + (cr.error || 'create failed')); ssLoadError(); }
      }
    } else document.getElementById('ssTurn').textContent =
      'Send /seasaltpaper in a chat to start.';
  } catch (e) { ssLoadError(); }
}
function ssOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function ssWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('ssJoin', () => ssMove('join'));
  on('ssNpc', () => ssMove('join_npc'));
  on('ssStart', () => ssMove('start'));
  on('ssRematch', () => ssMove('rematch'));
  on('ssHowTo', () => ssOpen(SS_HOW_TO_PLAY_URL));
  on('ssRulebook', () => ssOpen(SS_RULEBOOK_URL));
  on('ssRulebookSalt', () => ssOpen(SS_RULEBOOK_SALT_URL));
  on('ssRulebookPepper', () => ssOpen(SS_RULEBOOK_PEPPER_URL));
  ['ssMain', 'ssPlayers', 'ssActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const pick = ev.target.closest('[data-ss-pick]');
      if (pick) {
        SS_.discardPick = Number(pick.dataset.ssPick);
        SS_.sig = ''; ssRender(); return;
      }
      const sel = ev.target.closest('[data-ss-select]');
      if (sel) { ssSelectCard(Number(sel.dataset.ssSelect)); return; }
      const move = ev.target.closest('[data-ss-move]');
      if (move) { ssMove(move.dataset.ssMove); return; }
      const target = ev.target.closest('[data-ss-act]');
      if (target) ssMove('act', {choice: target.dataset.ssAct});
    });
  });
}
ssWire();
ssLoad();
