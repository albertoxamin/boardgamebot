// Res Arcana Mini App (FB-0314). Prefix `ra` (checked unique
// against the other game scripts sharing flip7.html).
// Board-is-UI: tap a pack card to draft it, a mage to choose it,
// a magic item to take it, a hand card to select it (then ▶ Play,
// or tap an essence in your pool to discard it for 2 of those /
// the Gold chip for 1 Gold), a monument/Place of Power to claim
// it, and one of your components to use a power (power chips
// appear under it when it has several). Lobby expansion toggles
// are big on/off buttons on the board (Annalisa's request).
const RA_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false, sel: null,
  selComp: null,
  prevBoard: null, snapMem: {}};
const RA_REPLAY_MAX_MS = 9000;
const RA_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/resarcana/rulebook.pdf';
const RA_RULEBOOK_LUX_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/resarcana/rulebook-lux.pdf';
const RA_RULEBOOK_PEA_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/resarcana/rulebook-perlae.pdf';
// BGA sheets (release 241224-1000, verified visually):
// artifacts 10x4 base / 10x2 expansions (cell 350x489),
// mages+monuments 10x1 base / 4x1 expansions (350x489),
// powerplaces 10x1 base / 4x1 expansions (400x560),
// magicitems 9x1 base (8 items + Passed) / 2x1 expansions
// (250x351), scrolls 9x1 (8 scrolls + back, 300x193).
const RA_SHEETS = {
  'artifact:base': ['/assets/resarcana/images/resarcana-artifacts.webp', 10, 4],
  'artifact:lux': ['/assets/resarcana/images/resarcana-artifacts_lux.webp', 10, 2],
  'artifact:pea': ['/assets/resarcana/images/resarcana-artifacts_pea.webp', 10, 2],
  'mage:base': ['/assets/resarcana/images/resarcana-mages.webp', 10, 1],
  'mage:lux': ['/assets/resarcana/images/resarcana-mages_lux.webp', 4, 1],
  'mage:pea': ['/assets/resarcana/images/resarcana-mages_pea.webp', 4, 1],
  'monument:base': ['/assets/resarcana/images/resarcana-monuments.webp', 10, 1],
  'monument:lux': ['/assets/resarcana/images/resarcana-monuments_lux.webp', 4, 1],
  'monument:pea': ['/assets/resarcana/images/resarcana-monuments_pea.webp', 4, 1],
  'place:base': ['/assets/resarcana/images/resarcana-powerplaces.webp', 10, 1],
  'place:lux': ['/assets/resarcana/images/resarcana-powerplaces_lux.webp', 4, 1],
  'place:pea': ['/assets/resarcana/images/resarcana-powerplaces_pea.webp', 4, 1],
  'item:base': ['/assets/resarcana/images/resarcana-magicitems.webp', 9, 1],
  'item:lux': ['/assets/resarcana/images/resarcana-magicitems_lux.webp', 2, 1],
  'item:pea': ['/assets/resarcana/images/resarcana-magicitems_pea.webp', 2, 1],
  'scroll:lux': ['/assets/resarcana/images/resarcana-scrolls.webp', 9, 1],
};
const RA_ESS = [['elan', '🔥'], ['life', '🌿'], ['calm', '💧'],
  ['death', '💀'], ['gold', '🟡'], ['pearl', '⚪']];

function raLog(s) {
  const e = document.getElementById('raLog');
  if (e) e.textContent += s + '\n';
}
function raApi(path, opts) { return window.apiJson(path, opts); }
function raChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('resarcana')) s = s.slice('resarcana'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function raOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function raCanAct(b) {
  if (RA_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function raCan(b, id) { return !!(raCanAct(b) && raOption(b, id)); }
function raCard(b, cid) { return (b.cards || {})[String(cid)] || {}; }
function raCardStyle(b, cid) {
  const c = raCard(b, cid);
  const sheet = RA_SHEETS[c.kind + ':' + c.exp] ||
    RA_SHEETS['artifact:base'];
  const [url, cols, rows] = sheet;
  const cell = c.cell || 0;
  const col = cell % cols, row = Math.floor(cell / cols);
  return 'background-image:url(' + url + ');background-size:' +
    (cols * 100) + '% ' +
    (rows * 100) + '%;background-position:' +
    (cols > 1 ? (col / (cols - 1) * 100).toFixed(2) : 0) + '% ' +
    (rows > 1 ? (row / (rows - 1) * 100).toFixed(2) : 0) + '%';
}
// One card face; act makes it tappable, badge overlays a label.
function raCardHtml(b, cid, act, cls, badge) {
  const c = raCard(b, cid);
  return '<div class="ra-card ' + (cls || '') +
    (act ? ' ra-clickable" data-ra-act="' + escapeHtml(act) : '') +
    '" data-ra-cid="' + cid + '" style="' + raCardStyle(b, cid) +
    '" title="' +
    escapeHtml(c.name || '') + '">' +
    (badge ? '<span class="ra-badge">' + escapeHtml(badge) + '</span>' : '') +
    '</div>';
}
function raPoolHtml(b, p, i) {
  const mine = i === b.me && b.is_player !== false;
  let html = '<span class="ra-pool">';
  RA_ESS.forEach(([ess, emoji]) => {
    const n = (p.pool || {})[ess] || 0;
    if (!n && ess === 'pearl' && !(b.expansions || {}).pea) return;
    // With a hand card selected, tapping an essence discards it
    // for 2 of those (Gold chip: 1 Gold).
    let act = '';
    if (mine && RA_.sel && raCanAct(b)) {
      const id = 'discard_' + RA_.sel + '_' + ess;
      if (raOption(b, id)) act = id;
    }
    html += '<span class="ra-ess' + (act ? ' ra-clickable ra-target' : '') +
      '"' + (act ? ' data-ra-act="' + escapeHtml(act) + '"' : '') +
      ' title="' + ess + '">' + emoji + n + '</span>';
  });
  return html + '</span>';
}
function raOnBadge(p, cid) {
  const on = (p.on || {})[cid] || {};
  const bits = RA_ESS.filter(([e]) => on[e])
    .map(([e, emoji]) => emoji + on[e]);
  return bits.join(' ');
}

function raBoard(b) {
  if (b.phase === 'lobby') {
    const exp = b.expansions || {};
    const toggle = (key, label) =>
      '<button class="ra-toggle' + (exp[key] ? ' ra-on' : '') +
      '" data-ra-toggle="' + key + '">' + label + ': ' +
      (exp[key] ? 'ON ✅' : 'off') + '</button>';
    return '<div class="ra-lobby"><p>Expansions (tap to toggle):</p>' +
      toggle('lux', '🌗 Lux et Tenebrae') +
      toggle('pea', '⚪ Perlae Imperii') +
      '<p class="ra-note">Lux: demons, scrolls, 5th player. ' +
      'Perlae: pearls (1 VP each), race to 13 VP.</p></div>';
  }
  let html = '<div class="ra-centre">';
  (b.places_up || []).forEach(cid => {
    const act = raCan(b, 'place_' + cid) ? 'place_' + cid : '';
    html += raCardHtml(b, cid, act, 'ra-sz-place' + (act ? ' ra-target' : ''));
  });
  html += '</div><div class="ra-centre">';
  (b.monuments_up || []).forEach((cid, slot) => {
    const act = raCan(b, 'monument_' + slot) ? 'monument_' + slot : '';
    html += raCardHtml(b, cid, act, 'ra-sz-card' + (act ? ' ra-target' : ''));
  });
  if (b.monument_deck_count) {
    const act = raCan(b, 'monument_top') ? 'monument_top' : '';
    html += '<div class="ra-card ra-sz-card ra-back' +
      (act ? ' ra-clickable ra-target" data-ra-act="monument_top' : '') +
      '" title="Claim top monument (4 Gold, blind)">' +
      '<span class="ra-badge">🏛️ ' + b.monument_deck_count + '</span></div>';
  }
  html += '</div>';
  if ((b.items_supply || []).length &&
      ['item', 'pass_item'].includes(b.step)) {
    html += '<div class="ra-centre">';
    b.items_supply.forEach(cid => {
      const act = raCan(b, 'item_' + cid) ? 'item_' + cid : '';
      html += raCardHtml(b, cid, act, 'ra-sz-card' + (act ? ' ra-target' : ''));
    });
    html += '</div>';
  }
  if ((b.scrolls_supply || []).length) {
    html += '<div class="ra-scrolls">📜 ' + b.scrolls_supply.map(cid =>
      escapeHtml(raCard(b, cid).name || '')).join(' · ') + '</div>';
  }
  return html;
}

function raPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  let html = '<div class="ra-player' + (actor ? ' ra-current' : '') +
    '" data-ra-player="' + i + '">';
  html += '<div class="ra-phead"><b>' + (actor ? '▶️ ' : '') +
    escapeHtml(p.name) + (p.npc ? ' 🤖' : '') + (me ? ' (you)' : '') +
    (i === b.first ? ' 👑' : '') + (p.passed ? ' ⏭️' : '') + '</b>' +
    '<span class="ra-pill">⭐ ' + p.score + '/' + b.target + '</span>' +
    raPoolHtml(b, p, i) +
    '<span class="ra-pill">✋ ' + p.hand_count + ' 🂠 ' +
    p.deck_count + '</span></div>';
  if (b.phase === 'lobby') return html + '</div>';
  // Mage + item + components + scrolls.
  html += '<div class="ra-comps">';
  const comp = (cid, cls) => {
    const turned = (p.turned || []).includes(cid);
    let act = '';
    if (me && raCanAct(b) && b.step === 'actions') {
      const powers = (b.pending_options || []).filter(o =>
        o.id.startsWith('power_' + cid + '_'));
      if (powers.length === 1) act = powers[0].id;
      else if (powers.length > 1) act = 'selcomp_' + cid;
    }
    html += raCardHtml(b, cid, act,
      (cls || 'ra-sz-card') + (turned ? ' ra-turned' : '') +
      (act ? ' ra-target' : ''), raOnBadge(p, cid));
  };
  if (p.mage) comp(p.mage, 'ra-sz-mage');
  if (p.item) comp(p.item, 'ra-sz-card');
  (p.components || []).forEach(cid => comp(cid));
  (p.scrolls || []).forEach(cid => comp(cid, 'ra-sz-scroll'));
  html += '</div>';
  // Power chips for the selected component.
  if (me && RA_.selComp && raCanAct(b)) {
    const powers = (b.pending_options || []).filter(o =>
      o.id.startsWith('power_' + RA_.selComp + '_'));
    if (powers.length) {
      html += '<div class="ra-powers">' + powers.map(o =>
        '<button class="ra-chip" data-ra-act="' + escapeHtml(o.id) +
        '">' + escapeHtml(o.label) + '</button>').join('') + '</div>';
    }
  }
  // Own private zones: draft pack, mage choices, hand.
  if (me && b.step === 'draft' && (p.pack || []).length) {
    html += '<div class="ra-hand">' + p.pack.map(cid => {
      const act = raCan(b, 'draft_' + cid) ? 'draft_' + cid : '';
      return raCardHtml(b, cid, act,
        'ra-sz-hand' + (act ? ' ra-target' : ''));
    }).join('') + '</div>';
  }
  if (me && b.step === 'mage' && (p.mage_choices || []).length) {
    html += '<div class="ra-hand">' + p.mage_choices.map(cid => {
      const act = raCan(b, 'mage_' + cid) ? 'mage_' + cid : '';
      return raCardHtml(b, cid, act,
        'ra-sz-hand' + (act ? ' ra-target' : ''));
    }).join('') + '</div>';
  }
  if (me && (p.hand || []).length) {
    html += '<div class="ra-hand">' + p.hand.map(cid => {
      const sel = RA_.sel === cid;
      const act = raCanAct(b) && b.step === 'actions'
        ? 'sel_' + cid : '';
      return raCardHtml(b, cid, act,
        'ra-sz-hand' + (sel ? ' ra-selected' : ' ra-target'));
    }).join('') + '</div>';
    if (RA_.sel && raCanAct(b) && b.step === 'actions') {
      const play = raOption(b, 'play_' + RA_.sel);
      html += '<div class="ra-powers">' +
        (play ? '<button class="ra-chip ra-play" data-ra-act="' +
          escapeHtml(play.id) + '">' + escapeHtml(play.label) +
          '</button>' : '<span class="ra-note">Cannot afford it — ' +
          'tap an essence above to discard it for essences.</span>') +
        '</div>';
    }
  }
  return html + '</div>';
}

function raHint(b) {
  if (!raCanAct(b)) return '';
  switch (b.step) {
    case 'draft': return 'Tap a card in your pack to draft it.';
    case 'mage': return 'Tap the mage you want to be.';
    case 'item': return 'Tap a magic item to take it.';
    case 'pass_item': return 'You passed — tap a magic item to swap to (or keep yours in your tableau).';
    case 'actions': return 'Tap a hand card to play/discard it, a monument or Place of Power to claim it, or one of your components to use a power.';
    default: return '';
  }
}

function raPop(el, delay) {
  if (!el || FX.reduced() || !el.animate) return;
  el.animate([{opacity: 0, transform: 'scale(.55)'},
    {opacity: 1, transform: 'scale(1.12)', offset: .6},
    {opacity: 1, transform: 'scale(1)'}],
    {duration: 450, delay: delay || 0,
     easing: 'cubic-bezier(.2,1.4,.4,1)'});
}
function raSeatSnap(seat, dest) {
  if (!seat || !dest) return null;
  const r = seat.rect, d = dest.getBoundingClientRect();
  return {rect: {left: r.left + 6, top: r.top + 6,
    width: d.width, height: d.height}, html: dest.outerHTML};
}

// Hand->board flights: hand -> components (play), pack -> hand
// (draft), mage choice -> components, monument/Place/item
// supply -> components (and a swapped-out item back to supply),
// hand -> essence pool (discard for essences: the clone shrinks
// into the pool, there is no discard pile on the board).
// Zone diff prev vs new board; own move + each NPC replay frame,
// never load/lobby/poll (sig guard).  NPC hands are hidden, so
// an NPC's played artifact flies from their seat; a card drawn
// from the deck pops into the hand.
function raZones(b) {
  const z = {};
  (b.places_up || []).forEach(cid => { z[cid] = 'centre'; });
  (b.monuments_up || []).forEach(cid => { z[cid] = 'centre'; });
  (b.items_supply || []).forEach(cid => { z[cid] = 'centre'; });
  (b.players || []).forEach((p, i) => {
    if (p.mage) z[p.mage] = 'comp:' + i;
    if (p.item) z[p.item] = 'comp:' + i;
    (p.components || []).forEach(cid => { z[cid] = 'comp:' + i; });
    (p.scrolls || []).forEach(cid => { z[cid] = 'comp:' + i; });
    (p.pack || []).forEach(cid => { z[cid] = 'pack:' + i; });
    (p.mage_choices || []).forEach(cid => { z[cid] = 'magepick:' + i; });
    (p.hand || []).forEach(cid => { z[cid] = 'hand:' + i; });
  });
  return z;
}
function raFlights(b, snaps, seats) {
  const prev = RA_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const before = raZones(prev), after = raZones(b);
  let popDelay = 0;
  Object.entries(after).forEach(([cid, zone]) => {
    if (before[cid] === zone) return;
    const seatIdx = zone.split(':')[1];
    const dest = document.querySelector(
      zone.startsWith('comp:')
        ? `#raPlayers [data-ra-player="${seatIdx}"] .ra-comps [data-ra-cid="${cid}"]`
      : zone === 'centre' ? `#raMain [data-ra-cid="${cid}"]`
      : `#raPlayers [data-ra-player="${seatIdx}"] .ra-hand [data-ra-cid="${cid}"]`);
    if (!dest) return;
    let snap = snaps[cid];
    if (!snap && zone.startsWith('comp:'))
      snap = raSeatSnap(seats[seatIdx], dest);
    if (!FX.flyTo(dest, snap)) raPop(dest, (popDelay += 70));
  });
  // Discarded for essences: in a hand before, nowhere now.
  Object.entries(before).forEach(([cid, zone]) => {
    if (!zone.startsWith('hand:') || cid in after) return;
    const snap = snaps[cid];
    const pool = document.querySelector(
      `#raPlayers [data-ra-player="${zone.split(':')[1]}"] .ra-pool`);
    if (!snap || !pool) return;
    const dot = document.createElement('span');
    dot.style.cssText =
      'display:inline-block;width:2px;height:2px;vertical-align:middle';
    pool.appendChild(dot);
    if (!FX.flyTo(dot, snap)) dot.remove();
    else setTimeout(() => dot.remove(), 700);
  });
}

function raRender() {
  const b = RA_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + RA_.replaying + '|' +
    RA_.sel + '|' + RA_.selComp;
  if (sig === RA_.sig) return;
  RA_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  Object.assign(RA_.snapMem, FX.snap('[data-ra-cid]', 'data-ra-cid'));
  const flightSnaps = RA_.snapMem;
  const flightSeats = FX.snap('[data-ra-player]', 'data-ra-player');
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🔮 Res Arcana' +
    (RA_.replaying ? ' — 🤖 ' + (curP.npc ? cur : 'NPC') +
      ' is playing… tap to skip'
      : b.phase === 'play' && cur
        ? (raCanAct(b) ? ' — ▶️ your move' : ' — ⏳ ' + cur + ' to move')
        : '');
  document.getElementById('raTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="ra-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          '<div class="ra-end-line">' + escapeHtml(pl.name) +
          ': ⭐ ' + pl.score + '</div>').join('') + '</div>'
      : '';
  document.getElementById('raMain').innerHTML = raBoard(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('raPlayers').innerHTML =
    order.map(i => raPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 5) + ' players, 2-4, or 2-5 with an expansion).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (RA_.replaying) {
    html = '<p>🤖 NPC is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!raCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="ra-hint">' + escapeHtml(raHint(b)) + '</p>';
    // Board taps cover draft/mage/item/play/discard/claim/power;
    // only pass + pearl conversion stay as buttons (≤5).
    (b.pending_options || [])
      .filter(o => o.id === 'pass' ||
        o.id.startsWith('convert_pearl_'))
      .slice(0, 5)
      .forEach(o => {
        html += '<button class="ra-actbtn" data-ra-act="' +
          escapeHtml(o.id) + '"' +
          (o.enabled === false ? ' disabled' : '') + '>' +
          escapeHtml(o.label) + '</button>';
      });
  }
  document.getElementById('raActions').innerHTML = html;
  const log = document.getElementById('raLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('raJoin'); else hide('raJoin');
  if (lobby && b.is_player) show('raNpc'); else hide('raNpc');
  if (lobby && b.is_player) show('raStart'); else hide('raStart');
  if (b.phase === 'game_end' && !RA_.replaying) show('raRematch');
  else hide('raRematch');
  show('raRulebook'); show('raRulebookLux'); show('raRulebookPea');
  raFlights(b, flightSnaps, flightSeats);
  RA_.prevBoard = b;
}

async function raMove(action, extra) {
  if (RA_.pending || RA_.replaying) return;
  RA_.pending = true;
  const body = Object.assign({chat_id: RA_.chat_id, action: action,
    init_data: RA_.init}, extra || {});
  let r;
  try {
    r = await raApi('/api/resarcana/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { RA_.pending = false; raLog('⛔ move failed'); return; }
  RA_.pending = false;
  if (r.error) raLog('⛔ ' + r.error);
  RA_.sel = null; RA_.selComp = null;
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    raReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { RA_.board = r.game || r.board; raRender(); }
  else raRefresh();
}
function raReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { RA_.board = b; },
    render: raRender,
    maxTotalMs: RA_REPLAY_MAX_MS,
    onStart: () => { RA_.replaying = true; },
    onDone: () => { RA_.replaying = false; }});
}
async function raRefresh() {
  if (!RA_.chat_id || RA_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(RA_.chat_id) +
    '&init_data=' + encodeURIComponent(RA_.init);
  let r;
  try { r = await raApi('/api/resarcana/game' + q); }
  catch (e) { raLoadError(); return; }
  if (r.game) {
    RA_.board = r.game;
    try { raRender(); } catch (e) { raLoadError(); }
  } else raLoadError();
}
function raSchedule() {
  if (RA_.retry) clearTimeout(RA_.retry);
  RA_.retry = setTimeout(raLoad, window.retryMs(RA_));
}
// Never-blank loader (Solstis FB-0355 pattern): any load failure
// shows a message and retries, instead of an empty Mini App.
function raLoadError() {
  if (!RA_.board) {
    document.getElementById('raTurn').textContent =
      '🔮 Res Arcana — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  raSchedule();
}
async function raSelect(chat_id) {
  if (!chat_id) return;
  RA_.chat_id = chat_id;
  if (RA_.timer) clearInterval(RA_.timer);
  RA_.timer = setInterval(raRefresh, 3000);
  await raRefresh();
}
async function raLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('resarcana') &&
      document.getElementById('resarcana').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away -- a slow or
  // hanging first request must not leave a blank panel.
  document.getElementById('resarcana').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'resarcana'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('raTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  RA_.init = tg.init;
  if (!RA_.board) {
    document.getElementById('raTurn').textContent =
      '🔮 Res Arcana — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = raChatId(tg.start) || raChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || raChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await raApi('/api/resarcana/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await raSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await raApi('/api/resarcana/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await raSelect(pref);
      else {
        const cr = await raApi('/api/resarcana/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await raSelect(cr.game.chat_id || pref);
        else raLoadError();
      }
    } else document.getElementById('raTurn').textContent =
      'Send /resarcana in a chat to start.';
  } catch (e) { raLoadError(); }
}
function raOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function raWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('raJoin', () => raMove('join'));
  on('raNpc', () => raMove('join_npc'));
  on('raStart', () => raMove('start'));
  on('raRematch', () => raMove('rematch'));
  on('raRulebook', () => raOpen(RA_RULEBOOK_URL));
  on('raRulebookLux', () => raOpen(RA_RULEBOOK_LUX_URL));
  on('raRulebookPea', () => raOpen(RA_RULEBOOK_PEA_URL));
  ['raMain', 'raPlayers', 'raActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const toggle = ev.target.closest('[data-ra-toggle]');
      if (toggle) { raMove(toggle.dataset.raToggle); return; }
      const target = ev.target.closest('[data-ra-act]');
      if (!target || target.disabled) return;
      const act = target.dataset.raAct;
      if (act.startsWith('sel_')) {
        RA_.sel = RA_.sel === act.slice(4) ? null : act.slice(4);
        RA_.sig = ''; raRender(); return;
      }
      if (act.startsWith('selcomp_')) {
        RA_.selComp = RA_.selComp === act.slice(8) ? null : act.slice(8);
        RA_.sig = ''; raRender(); return;
      }
      raMove('act', {choice: act});
    });
  });
}
raWire();
raLoad();
