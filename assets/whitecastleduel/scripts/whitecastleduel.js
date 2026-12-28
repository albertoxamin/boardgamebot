// White Castle Duel Mini App (FB-0364).  Prefix wcd.
// Board is the UI: tap a Location to place/take a Lantern token
// (colour chips pick which token), tap the adjacent Activation
// tile / Influence deck to perform that action, tap Garden
// columns, yards, market cards, draft cards and your own
// Influence cards (Improve) where they map to a pending option.
// The actions bar carries only the unmapped choices (Well,
// Trade, payments, skip...).
const WCD_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  colour: null, swapSel: null, prevBoard: null, snapMem: {}};
const WCD_REPLAY_MAX_MS = 12000;
const WCD_HOW_TO_PLAY_URL =
  'https://www.youtube.com/watch?v=Orq8zcmgAwk';
const WCD_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/' +
  'assets/whitecastleduel/rulebook.pdf';
// BGA sprites (release 261126-1112, grids verified in SPEC):
// influence 4x3, lantern 5x3, starting 3x2, activation 6x1,
// location 3x1 (white/red/black), garden 8x2 (stone/plant),
// yard 4x2 (elite/basic), climbing 6x2 (light/grey),
// merchandise 3x2 (common/luxury), tokens/seals/courtiers 3x1/2x1.
const WCD_IMG = '/assets/whitecastleduel/images/whitecastleduel-';
// Literal sheet paths: web_assets only serves referenced assets.
const WCD_SHEETS = [
  '/assets/whitecastleduel/images/whitecastleduel-weapon-card-fronts.webp',
  '/assets/whitecastleduel/images/whitecastleduel-weapon-card-backs.webp',
  '/assets/whitecastleduel/images/whitecastleduel-flag-card-fronts.webp',
  '/assets/whitecastleduel/images/whitecastleduel-flag-card-backs.webp',
  '/assets/whitecastleduel/images/whitecastleduel-origami-card-fronts.webp',
  '/assets/whitecastleduel/images/whitecastleduel-origami-card-backs.webp',
  '/assets/whitecastleduel/images/whitecastleduel-lantern-card-fronts.webp',
  '/assets/whitecastleduel/images/whitecastleduel-starting-resource-card-fronts.webp',
  '/assets/whitecastleduel/images/whitecastleduel-activation-tiles.webp',
  '/assets/whitecastleduel/images/whitecastleduel-location-tiles.webp',
  '/assets/whitecastleduel/images/whitecastleduel-garden-tiles.webp',
  '/assets/whitecastleduel/images/whitecastleduel-yard-tiles.webp',
  '/assets/whitecastleduel/images/whitecastleduel-climbing-tiles.webp',
  '/assets/whitecastleduel/images/whitecastleduel-merchandise-tiles.webp',
  '/assets/whitecastleduel/images/whitecastleduel-lantern-token.webp',
  '/assets/whitecastleduel/images/whitecastleduel-clan-seals.webp',
  '/assets/whitecastleduel/images/whitecastleduel-courtiers.webp',
  '/assets/whitecastleduel/images/whitecastleduel-board-left.webp',
  '/assets/whitecastleduel/images/whitecastleduel-board-right.webp'];
const WCD_COLS = ['white', 'red', 'black'];
const WCD_COL_EMOJI = {white: '⚪', red: '🔴', black: '⚫'};
const WCD_ACT = {1: '🌉 Garden', 2: '🔄 Improve ×2', 3: '⛵ Trade',
  4: '🏯 Courtier', 5: '🏋️ Training', 6: '🏮 Lantern'};

function wcdLog(s) {
  const e = document.getElementById('wcdLog');
  if (e) e.textContent += s + '\n';
}
function wcdApi(path, opts) { return window.apiJson(path, opts); }
function wcdChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('whitecastleduel')) s = s.slice(15);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function wcdOption(b, id) {
  return (b.pending_options || [])
    .find(o => o.id === id && o.enabled !== false);
}
function wcdCanAct(b) {
  if (WCD_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.actor !== null && b.actor !== undefined &&
    b.actor === b.me;
}
function wcdSprite(sheet, col, row, cols, rows) {
  return `background-image:url(${WCD_IMG}${sheet}.webp);` +
    `background-size:${cols * 100}% ${rows * 100}%;` +
    `background-position:${cols > 1 ? (col / (cols - 1) * 100)
      .toFixed(2) : 0}% ` +
    `${rows > 1 ? (row / (rows - 1) * 100).toFixed(2) : 0}%`;
}
function wcdCardCell(id, cols) {
  return [(id - 1) % cols, Math.floor((id - 1) / cols)];
}
function wcdInfluence(card, act, cls, flyKey) {
  const sheet = card.type + '-card-' +
    (card.improved ? 'backs' : 'fronts');
  const cell = wcdCardCell(card.id, 4);
  return `<div class="wcd-card ${cls || ''}` +
    (act ? ' wcd-clickable" data-wcd-act="' + escapeHtml(act) : '') +
    `" ${flyKey ? `data-wcd-fly="${flyKey}"` : ''} ` +
    `style="${wcdSprite(sheet, cell[0], cell[1], 4, 3)}" ` +
    `title="${card.type} #${card.id}${card.improved ? ' (improved)' : ''}">` +
    '</div>';
}
function wcdLanternCard(entry, act) {
  // Lantern card ids 1-15 on the 5x3 fronts sheet; starting cards
  // flipped into a Lantern Area show as a labelled chip instead.
  if (entry.kind === 'starting')
    return `<div class="wcd-chip" title="Starting card ${entry.id}">` +
      `${WCD_COL_EMOJI[entry.reward === 'coin' ? 'white' : 'red']}` +
      `${entry.reward === 'coin' ? '🪙' : '🔱'}</div>`;
  const cell = wcdCardCell(entry.id, 5);
  return `<div class="wcd-card wcd-lcard` +
    (act ? ' wcd-clickable" data-wcd-act="' + escapeHtml(act) : '') +
    `" data-wcd-fly="lc:${entry.id}" ` +
    `style="${wcdSprite('lantern-card-fronts', cell[0], cell[1], 5, 3)}" ` +
    `title="Lantern card: ${entry.reward}"></div>`;
}
function wcdToken(colour, player) {
  const col = WCD_COLS.indexOf(colour);
  return `<div class="wcd-token wcd-p${player}" ` +
    `style="${wcdSprite('lantern-token', col, 0, 3, 1)}" ` +
    `title="${colour} lantern token"></div>`;
}
function wcdSeal(player) {
  return `<div class="wcd-seal" ` +
    `style="${wcdSprite('clan-seals', player, 0, 2, 1)}"></div>`;
}

// Which pending option does tapping this board element mean?
function wcdLocAct(b, li) {
  if (!wcdCanAct(b)) return '';
  if (wcdOption(b, 'take:' + li)) return 'take:' + li;
  const places = (b.pending_options || []).filter(o =>
    o.id.startsWith('place:' + li + ':'));
  if (!places.length) return '';
  const want = places.find(o =>
    o.id === 'place:' + li + ':' + WCD_.colour);
  return (want || places[0]).id;
}
function wcdActTileAct(b, slot) {
  if (!wcdCanAct(b)) return '';
  // Adjacent action choice: side whose tile is this slot.
  for (const [side, [kind, n]] of (b.adjacent || []))
    if (kind === 'act' && n === slot &&
        wcdOption(b, 'adjacent:' + side))
      return 'adjacent:' + side;
  // Change-tile swap: tap two activation tiles.
  if ((b.pending_options || []).some(o => o.id.startsWith('change:') &&
      o.id !== 'change:skip'))
    return 'swap:' + slot;
  return '';
}
function wcdDeckAct(b, deck) {
  if (!wcdCanAct(b)) return '';
  for (const [side, [kind, n]] of (b.adjacent || []))
    if (kind === 'deck' && n === deck &&
        wcdOption(b, 'adjacent:' + side))
      return 'adjacent:' + side;
  const buys = (b.pending_options || []).filter(o =>
    o.id.startsWith('buy:' + deck + ':'));
  return buys.length ? buys[0].id : '';
}

function wcdCastle(b) {
  if (!b.locations || !b.locations.length) return '';
  const act = slot => {
    const tile = b.activation[slot];
    const a = wcdActTileAct(b, slot);
    return `<div class="wcd-cell wcd-acttile` +
      (a ? ' wcd-clickable" data-wcd-act="' + a : '') +
      (WCD_.swapSel === slot ? ' wcd-selected' : '') +
      `" style="${wcdSprite('activation-tiles', tile - 1, 0, 6, 1)}" ` +
      `title="${WCD_ACT[tile]}"><span class="wcd-celllab">` +
      `${WCD_ACT[tile]}</span></div>`;
  };
  const loc = li => {
    const l = b.locations[li];
    const a = wcdLocAct(b, li);
    const stack = l.stack.map(t => wcdToken(t.colour, t.player))
      .join('');
    return `<div class="wcd-cell wcd-loc` +
      (a ? ' wcd-clickable" data-wcd-act="' + a : '') +
      `" style="${wcdSprite('location-tiles',
        WCD_COLS.indexOf(l.colour), 0, 3, 1)}" ` +
      `title="Location ${li + 1} (${l.colour})">` +
      `<div class="wcd-stack">${stack}</div></div>`;
  };
  const deck = d => {
    const dk = b.decks[d];
    const a = wcdDeckAct(b, d);
    if (!dk.top)
      return `<div class="wcd-cell wcd-deck wcd-empty` +
        (a ? ' wcd-clickable" data-wcd-act="' + a : '') +
        `">⛲<span class="wcd-celllab">Well</span></div>`;
    const cell = wcdCardCell(dk.top.id, 4);
    return `<div class="wcd-cell wcd-deck` +
      (a ? ' wcd-clickable" data-wcd-act="' + a : '') +
      `" data-wcd-fly="deck:${d}" ` +
      `style="${wcdSprite(dk.top.type + '-card-fronts',
        cell[0], cell[1], 4, 3)}" ` +
      `title="Deck ${d + 1}: ${dk.top.type} #${dk.top.id}">` +
      `<span class="wcd-badge">${dk.count}</span></div>`;
  };
  const empty = '<div class="wcd-cell wcd-blank"></div>';
  return '<div class="wcd-castle">' +
    empty + empty + act(0) + loc(0) + act(1) + empty + empty +
    empty + act(2) + loc(1) + deck(0) + loc(2) + act(3) + empty +
    deck(1) + loc(3) + act(4) + loc(4) + act(5) + loc(5) + deck(2) +
    '</div>';
}

function wcdDraft(b) {
  if (b.phase !== 'draft' || !b.draft) return '';
  const cards = b.draft.offer.map(cid => {
    const cell = wcdCardCell(cid, 3);
    const a = wcdCanAct(b) && wcdOption(b, 'draft:' + cid)
      ? 'draft:' + cid : '';
    return `<div class="wcd-card wcd-draftcard` +
      (a ? ' wcd-clickable" data-wcd-act="' + a : '') +
      `" style="${wcdSprite('starting-resource-card-fronts',
        cell[0], cell[1], 3, 2)}" title="Starting card ${cid}"></div>`;
  }).join('');
  return `<div class="wcd-rowlab">🎴 Starting Resource draft</div>` +
    `<div class="wcd-row">${cards}</div>`;
}

function wcdMarket(b) {
  if (!b.lantern_market || b.phase === 'lobby') return '';
  const cards = b.lantern_market.map((cid, i) => {
    const cell = wcdCardCell(cid, 5);
    const a = wcdCanAct(b) && wcdOption(b, 'lanterncard:' + i)
      ? 'lanterncard:' + i : '';
    return `<div class="wcd-card wcd-lcard` +
      (a ? ' wcd-clickable" data-wcd-act="' + a : '') +
      `" data-wcd-fly="market:${cid}" ` +
      `style="${wcdSprite('lantern-card-fronts', cell[0], cell[1], 5, 3)}" ` +
      `title="Lantern card"></div>`;
  }).join('');
  const merch = ['common', 'luxury'].map(kind => {
    const m = (b.merchandise || {})[kind] || {};
    if (!m.top)
      return `<div class="wcd-tile wcd-empty">⛵ ${kind} gone</div>`;
    return `<div class="wcd-tile" style="${wcdSprite(
      'merchandise-tiles', m.top - 1, kind === 'luxury' ? 1 : 0, 3, 2)}" ` +
      `title="${kind} merchandise">` +
      `<span class="wcd-badge">${m.count}</span></div>`;
  }).join('');
  return `<div class="wcd-rowlab">🏮 Lantern market ` +
    `(${b.lantern_deck_count} in deck) · ⛵ Merchandise</div>` +
    `<div class="wcd-row">${cards}${merch}</div>`;
}

function wcdGardensYards(b) {
  if (!b.garden_tiles || !b.garden_tiles.length) return '';
  const bottom = ['🚩', '⚔️ katana', '🦢 white', '🚩🚩',
    '🪖 kabuto', '🦢🦢 white'];
  const cols = b.garden_tiles.map((tile, col) => {
    const a = wcdCanAct(b) && wcdOption(b, 'garden:' + col)
      ? 'garden:' + col : '';
    const seals = b.garden_seals[col].map(s =>
      s === null ? '<div class="wcd-slot"></div>' : wcdSeal(s)).join('');
    return `<div class="wcd-gcol` +
      (a ? ' wcd-clickable" data-wcd-act="' + a : '') + `">` +
      `<div class="wcd-tile" style="${wcdSprite('garden-tiles',
        tile - 1, col < 3 ? 0 : 1, 8, 2)}" ` +
      `title="Garden column ${col + 1} (${col < 3 ? '2🍚 stone' : '5🍚 plant'})"></div>` +
      `<div class="wcd-row wcd-seals">${seals}</div>` +
      `<div class="wcd-bottom">${bottom[col]}</div></div>`;
  }).join('');
  const yards = ['basic', 'elite'].map(kind => {
    const y = b.yard[kind];
    const a = wcdCanAct(b) && wcdOption(b, 'training:' + kind)
      ? 'training:' + kind : '';
    const seals = y.seals.map(s => wcdSeal(s)).join('');
    return `<div class="wcd-yard` +
      (a ? ' wcd-clickable" data-wcd-act="' + a : '') + `">` +
      `<div class="wcd-yardtile" style="${wcdSprite('yard-tiles',
        y.tile - 1, kind === 'elite' ? 0 : 1, 4, 2)}" ` +
      `title="${kind} yard"></div>` +
      `<div class="wcd-row wcd-seals">${seals}</div>` +
      `<div class="wcd-bottom">${kind === 'basic' ? '🏋️ Basic 2⚙️ (5)' : '🏋️ Elite 5⚙️ (3)'}</div></div>`;
  }).join('');
  return '<div class="wcd-rowlab">🌉 Gardens · 🏋️ Training yards</div>' +
    `<div class="wcd-gardens">${cols}</div>` +
    `<div class="wcd-row wcd-yards">${yards}</div>`;
}

function wcdClimbing(b) {
  if (!b.climbing || !b.climbing.left) return '';
  const paths = ['left', 'right'].map(path => {
    const tiles = b.climbing[path].map((t, i) =>
      `<div class="wcd-climbtile" style="${wcdSprite('climbing-tiles',
        t.tile - 1, t.side === 'grey' ? 1 : 0, 6, 2)}" ` +
      `title="${path} path steps ${i * 3 + 1}-${i * 3 + 3}"></div>`)
      .join('');
    const courtiers = b.players.map((p, i) =>
      p.path === path
        ? `<span class="wcd-courtier">` +
          `<span class="wcd-courtierimg" style="${wcdSprite(
            'courtiers', i, 0, 2, 1)}"></span>${escapeHtml(p.name)} ` +
          `step ${p.courtier}/7</span>` : '').join('');
    const a = wcdCanAct(b) &&
      (wcdOption(b, `courtier:${path}:1`) ||
       wcdOption(b, `courtier:${path}:2`))
      ? (wcdOption(b, `courtier:${path}:1`)
        ? `courtier:${path}:1` : `courtier:${path}:2`) : '';
    return `<div class="wcd-path` +
      (a ? ' wcd-clickable" data-wcd-act="' + a : '') + `">` +
      `<div class="wcd-bottom">${path === 'left' ? '⬅️' : '➡️'} ${path} path</div>` +
      `<div class="wcd-row">${tiles}</div>${courtiers}</div>`;
  }).join('');
  return '<div class="wcd-rowlab">🏯 Social Climbing</div>' +
    `<div class="wcd-row wcd-paths">${paths}</div>`;
}

function wcdPlayers(b) {
  return (b.players || []).map((p, i) => {
    const r = p.resources;
    const cards = p.influence.map((card, ci) => {
      const a = wcdCanAct(b) && b.me === i &&
        wcdOption(b, 'improve:' + ci) ? 'improve:' + ci : '';
      return wcdInfluence(card, a, '', `inf:${i}:${card.type}:${card.id}`);
    }).join('');
    const lanterns = WCD_COLS.map(c =>
      `<span class="wcd-larea">${WCD_COL_EMOJI[c]}×${p.lantern_tokens[c]}` +
      p.lantern_cards[c].map(e => wcdLanternCard(e)).join('') +
      '</span>').join('');
    const merch = p.merchandise.map(m =>
      `<div class="wcd-tile wcd-mini" style="${wcdSprite(
        'merchandise-tiles', m.id - 1, m.kind === 'luxury' ? 1 : 0,
        3, 2)}" title="${m.kind} merchandise"></div>`).join('');
    return `<div class="wcd-player wcd-p${i}` +
      (b.actor === i ? ' wcd-turn' : '') +
      `" data-wcd-player="${i}">` +
      `<div class="wcd-phead"><b>${escapeHtml(p.name)}</b>` +
      `${p.npc ? ' 🤖' : ''} 🪭${p.points} 🍚${r.food} ⚙️${r.iron} ` +
      `🦪${r.pearl} 🪙${p.coins} 🔱${p.seals} 🔀${p.change} ` +
      `🏯${p.courtier}/7 · seals left ${p.clan_seals}</div>` +
      `<div class="wcd-row">${lanterns}</div>` +
      (cards || merch
        ? `<div class="wcd-row">${cards}${merch}</div>` : '') +
      '</div>';
  }).join('');
}

// Options already tappable on the board (not repeated as buttons).
function wcdMapped(id) {
  return /^(place:|take:|draft:|lanterncard:|garden:|training:|adjacent:|improve:\d|change:\d)/.test(id);
}
function wcdActions(b) {
  if (b.phase === 'lobby' || b.phase === 'game_end') return '';
  if (WCD_.replaying) return '<p>🤖 NPC is playing… tap to skip</p>';
  if (b.is_player === false)
    return '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  if (!wcdCanAct(b)) return '<p>Waiting for the other player.</p>';
  let html = '<p class="wcd-hint">' + escapeHtml(b.hint || '') + '</p>';
  // Lantern-token colour chips while placing.
  const places = (b.pending_options || []).filter(o =>
    o.id.startsWith('place:'));
  if (places.length) {
    const colours = [...new Set(places.map(o => o.id.split(':')[2]))];
    if (!colours.includes(WCD_.colour)) WCD_.colour = colours[0];
    html += '<div class="wcd-row">' + colours.map(c =>
      `<button class="wcd-actbtn${WCD_.colour === c ? ' wcd-selected' : ''}" ` +
      `data-wcd-act="colour:${c}">${WCD_COL_EMOJI[c]} ${c} token</button>`)
      .join('') + '</div>';
  }
  (b.pending_options || []).filter(o => !wcdMapped(o.id))
    .forEach(o => {
      html += `<button class="wcd-actbtn" data-wcd-act="${o.id}"` +
        (o.enabled === false ? ' disabled' : '') + '>' +
        escapeHtml(o.label) + '</button>';
    });
  return html;
}

function wcdFlights(b, snaps, seats) {
  const prev = WCD_.prevBoard;
  if (!prev || prev.phase === 'lobby') return;
  const seen = new Set();
  (prev.players || []).forEach((p, i) => {
    p.influence.forEach(c => seen.add(`inf:${i}:${c.type}:${c.id}`));
    WCD_COLS.forEach(col => p.lantern_cards[col].forEach(e => {
      if (e.kind === 'lantern') seen.add('lc:' + e.id);
    }));
  });
  document.querySelectorAll('#whitecastleduel [data-wcd-fly]')
    .forEach(el => {
      const key = el.dataset.wcdFly;
      if (key.startsWith('deck:') || key.startsWith('market:') ||
          seen.has(key))
        return;
      // New card: fly from a deck/market snap if we have one,
      // else from the owner's seat, else pop in.
      const src = snaps['deck:0'] || snaps['deck:1'] ||
        snaps['deck:2'] || Object.values(snaps)
          .find(s => s && s.html && s.html.includes('lcard'));
      const owner = key.startsWith('inf:') ? key.split(':')[1] : null;
      const snap = src || (owner !== null ? seats[owner] : null);
      if (!snap || !FX.flyTo(el, snap)) el.classList.add('wcd-pop');
    });
}

function wcdRender() {
  const b = WCD_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + WCD_.replaying + '|' +
    WCD_.colour + '|' + WCD_.swapSel;
  if (sig === WCD_.sig) return;
  WCD_.sig = sig;
  Object.assign(WCD_.snapMem, FX.snap('[data-wcd-fly]', 'data-wcd-fly'));
  const flightSnaps = WCD_.snapMem;
  const flightSeats = FX.snap('[data-wcd-player]', 'data-wcd-player');
  const curP = (b.players || [])[b.actor] || {};
  const cur = curP.name || '';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🏯 White Castle Duel' +
    (WCD_.replaying
      ? ` — 🤖 ${curP.npc ? cur : 'NPC'} is playing… tap to skip`
      : b.phase === 'game_end' ? ''
      : b.phase !== 'lobby' && cur
      ? (wcdCanAct(b) ? ' — ▶️ your move'
                     : ` — ⏳ ${cur} to move`)
      : '');
  const lobby = b.phase === 'lobby';
  const seats = renderTableControls('wcd', b, WCD_.replaying);
  document.getElementById('wcdTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="wcd-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) +
        ' wins!</b>' + (b.players || []).map((pl, i) => {
          const s = (b.scores || [])[i] || {};
          return `<div>${escapeHtml(pl.name)}: ⭐ ${s.total} ` +
            `(🪭${s.in_game} 🚩${s.flags} ⚔️${s.katana} ` +
            `🪖${s.kabuto} 🦢${s.cranes} leftover ${s.leftover})</div>`;
        }).join('') + '</div>'
      : seats + (lobby ? '' :
        `<div class="wcd-round">${b.round === 'return' ? '↩️ Return' : '↪️ Outgoing'} round · turns ${b.turns_taken[0]}–${b.turns_taken[1]}</div>`);
  document.getElementById('wcdMain').innerHTML = lobby ? '' :
    wcdDraft(b) + wcdCastle(b) + wcdMarket(b) +
    wcdGardensYards(b) + wcdClimbing(b) + wcdPlayers(b);
  document.getElementById('wcdActions').innerHTML = wcdActions(b);
  const log = document.getElementById('wcdLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => {
    const e = document.getElementById(id);
    if (e) e.classList.remove('hidden');
  };
  const hide = id => {
    const e = document.getElementById(id);
    if (e) e.classList.add('hidden');
  };
  if (b.phase === 'game_end' && !WCD_.replaying)
    show('wcdRematch');
  else hide('wcdRematch');
  show('wcdHowTo');
  show('wcdRulebook');
  wcdFlights(b, flightSnaps, flightSeats);
  WCD_.prevBoard = b;
}
async function wcdMove(action, extra) {
  if (WCD_.pending || WCD_.replaying) return;
  WCD_.pending = true;
  const body = Object.assign({chat_id: WCD_.chat_id,
    action: action, init_data: WCD_.init}, extra || {});
  let r;
  try {
    r = await wcdApi('/api/whitecastleduel/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) {
    WCD_.pending = false;
    wcdLog('⛔ move failed');
    return;
  }
  WCD_.pending = false;
  WCD_.swapSel = null;
  if (r.error) wcdLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    wcdReplay(r.npc_replay, r.game);
    return;
  }
  if (r.game || r.board) {
    WCD_.board = r.game || r.board;
    wcdRender();
  } else wcdRefresh();
}
function wcdReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { WCD_.board = b; },
    render: wcdRender,
    maxTotalMs: WCD_REPLAY_MAX_MS,
    onStart: () => { WCD_.replaying = true; },
    onDone: () => { WCD_.replaying = false; }});
}
async function wcdRefresh() {
  if (!WCD_.chat_id || WCD_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(WCD_.chat_id) +
    '&init_data=' + encodeURIComponent(WCD_.init);
  let r;
  try {
    r = await wcdApi('/api/whitecastleduel/game' + q);
  } catch (e) { wcdLoadError(); return; }
  if (r.game) {
    WCD_.board = r.game;
    try { wcdRender(); } catch (e) { wcdLoadError(); }
  } else wcdLoadError();
}
function wcdSchedule() {
  if (WCD_.retry) clearTimeout(WCD_.retry);
  WCD_.retry = setTimeout(wcdLoad, window.retryMs(WCD_));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function wcdLoadError() {
  if (!WCD_.board) {
    document.getElementById('wcdTurn').textContent =
      '🏯 White Castle Duel — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  wcdSchedule();
}
async function wcdSelect(chat_id) {
  if (!chat_id) return;
  WCD_.chat_id = chat_id;
  if (WCD_.timer) clearInterval(WCD_.timer);
  WCD_.timer = setInterval(wcdRefresh, 3000);
  await wcdRefresh();
}
async function wcdLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('whitecastleduel') &&
      document.getElementById('whitecastleduel').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern).
  document.getElementById('whitecastleduel').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'whitecastleduel'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('wcdTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  WCD_.init = tg.init;
  if (!WCD_.board) {
    document.getElementById('wcdTurn').textContent =
      '🏯 White Castle Duel — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = wcdChatId(tg.start) || wcdChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || wcdChatId(tg.chat_instance);
  let mine = [], mineFailed = false;
  try {
    const r = await wcdApi('/api/whitecastleduel/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await wcdSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await wcdApi('/api/whitecastleduel/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await wcdSelect(pref);
      else {
        const cr = await wcdApi('/api/whitecastleduel/create',
          {method: 'POST',
           headers: {'Content-Type': 'application/json'},
           body: JSON.stringify({init_data: tg.init,
                                 chat_id: pref})});
        if (cr.game) await wcdSelect(cr.game.chat_id || pref);
        else wcdLoadError();
      }
    } else if (mineFailed) wcdLoadError();
    else document.getElementById('wcdTurn').textContent =
      'Send /whitecastleduel in a chat to start.';
  } catch (e) { wcdLoadError(); }
}
function wcdOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp &&
        Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function wcdWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('wcdJoin', () => wcdMove('join'));
  on('wcdNpc', () => wcdMove('join_npc'));
  on('wcdStart', () => wcdMove('start'));
  on('wcdRematch', () => wcdMove('rematch'));
  on('wcdHowTo', () => wcdOpen(WCD_HOW_TO_PLAY_URL));
  on('wcdRulebook', () => wcdOpen(WCD_RULEBOOK_URL));
  ['wcdMain', 'wcdActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-wcd-act]');
      if (!target || target.disabled) return;
      const act = target.dataset.wcdAct;
      if (act.startsWith('colour:')) {
        WCD_.colour = act.slice(7);
        WCD_.sig = '';
        wcdRender();
        return;
      }
      if (act.startsWith('swap:')) {
        const slot = Number(act.slice(5));
        if (WCD_.swapSel === null || WCD_.swapSel === slot) {
          WCD_.swapSel = WCD_.swapSel === slot ? null : slot;
          WCD_.sig = '';
          wcdRender();
          return;
        }
        const i = Math.min(WCD_.swapSel, slot);
        const j = Math.max(WCD_.swapSel, slot);
        WCD_.swapSel = null;
        wcdMove('act', {choice: `change:${i}:${j}`});
        return;
      }
      wcdMove('act', {choice: act});
    });
  });
}
wcdWire();
wcdLoad();
