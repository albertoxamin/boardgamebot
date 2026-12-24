// Everbloom Mini App.  Prefix evb (checked free against every
// other game script).  Board is the UI: tap a chip in your tray,
// tap a glowing landmark where it lands, then tap the adjacent
// cards to add pollinators.  Grove / tile / habitat-card choices
// are tapped on the thing itself; only server-labelled leftovers
// (discard, wildlife, done) fall back to buttons.  Legality comes
// from pending_options -- the client never guesses rules.
const EVB_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  selChip: null, prevSnap: null, animSnap: null};
const EVB_REPLAY_MAX_MS = 9000;
const EVB_HOW_TO_PLAY_URL =
  'https://www.youtube.com/watch?v=rMU70ML8RHw';
const EVB_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/everbloom/rulebook.pdf';
// BGA sprite sheets (verified visually): hybrid cards 10x10
// (fronts id 1-50 in rows 0-4), event cards 8x5 (fronts id 1-20),
// bloom cards 13x2 (id 1-25 + back), landmarks 8x5 (idx 0-29 =
// landmarks 1,3..29 side a/b, 30 beehive, 31 first player),
// faction cards 1x6, chips 4x7 (one row per faction + rival),
// groves 5x1.  Every sheet is a literal /assets/... reference so
// asset serving picks it up.
const EVB_IMG = {
  hybrid: '/assets/everbloom/images/everbloom-hybrid.webp',
  events: '/assets/everbloom/images/everbloom-events.webp',
  bloom: '/assets/everbloom/images/everbloom-bloom.webp',
  landmarks: '/assets/everbloom/images/everbloom-landmarks.webp',
  boardA: '/assets/everbloom/images/everbloom-board-a.webp',
  boardB: '/assets/everbloom/images/everbloom-board-b.webp',
  groves: '/assets/everbloom/images/everbloom-groves.webp',
  chips: '/assets/everbloom/images/everbloom-chips.webp',
  factions: '/assets/everbloom/images/everbloom-factions.webp',
  rivalFactions:
    '/assets/everbloom/images/everbloom-rival-factions.webp',
  rivalActions:
    '/assets/everbloom/images/everbloom-rival-actions.webp',
  bloomBoard: '/assets/everbloom/images/everbloom-bloom-board.webp',
  habitatBoard:
    '/assets/everbloom/images/everbloom-habitat-board.webp',
};
const EVB_FACTIONS = ['Bats', 'Bees', 'Butterflies',
  'Hummingbirds', 'Lemurs', 'Lizards'];
const EVB_SEAT_COLORS = ['#3a3a44', '#d9a441', '#4a4ad8',
  '#d64550', '#8a8a8a', '#7ab648', '#e07bb0', '#4ab8c9'];
// Wilderness board art geometry (% centres, derived from the
// printed boardA spaces): 6 portrait card spaces in top/bottom
// rows, 6 landscape landmark spaces (N, W..E mid row, S); the W/E
// mid landmarks are the wildlife ends.
const EVB_SPACE_XY = [[25.9, 32.3], [49.6, 32.3], [73.7, 32.3],
  [25.9, 67.2], [49.6, 67.2], [73.7, 67.2]];
const EVB_LANDMARK_XY = [[49.6, 14.2], [13.4, 49.7], [37.6, 49.7],
  [61.3, 49.7], [85.8, 49.7], [49.6, 85.6]];
const EVB_SPACE_IDX = {N1: 0, N2: 1, N3: 2, N4: 2, S1: 3, S2: 4,
  S3: 5, S4: 5};
const EVB_LM_IDX = {T: 0, W: 1, ML: 2, C: 2, MR: 3, E: 4, B: 5};
const EVB_PHASE_LABEL = {setup: '🌱 Setup',
  wilderness: '🌿 Wilderness', migration: '🦋 Migration',
  pollination: '🐝 Pollination', game_end: '🏆 Final scores'};

function evbLog(s) {
  const e = document.getElementById('evbLog');
  if (e) e.textContent += s + '\n';
}
function evbApi(path, opts) { return window.apiJson(path, opts); }
function evbChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('everbloom')) s = s.slice('everbloom'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function evbCanAct(b) {
  if (EVB_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase !== 'lobby' && b.phase !== 'game_end'
    && b.actor !== null && b.actor !== undefined
    && b.actor === b.me;
}
function evbOpts(b) {
  // Enabled pending options, by id.  Board taps are only offered
  // for ids the server currently lists as enabled.
  const m = {};
  (b.pending_options || []).forEach(o => {
    if (o && o.id && o.enabled !== false) m[o.id] = o;
  });
  return m;
}
function evbFactionIdx(p) {
  const i = EVB_FACTIONS.findIndex(f =>
    f.toLowerCase() === String((p && p.faction) || '')
      .toLowerCase());
  return i;
}
function evbSeatColor(b, seat) {
  const i = evbFactionIdx((b.players || [])[seat]);
  return EVB_SEAT_COLORS[(i >= 0 ? i : seat)
    % EVB_SEAT_COLORS.length];
}
function evbSprite(img, cols, rows, idx) {
  const col = ((idx % cols) + cols) % cols;
  const row = Math.min(rows - 1, Math.max(0,
    Math.floor(idx / cols)));
  const px = cols > 1 ? col / (cols - 1) * 100 : 0;
  const py = rows > 1 ? row / (rows - 1) * 100 : 0;
  return `background-image:url(${img});` +
    `background-size:${cols * 100}% ${rows * 100}%;` +
    `background-position:${px}% ${py}%`;
}
function evbCardStyle(card) {
  const id = Number(card && card.id) || 1;
  const kind = String((card && card.kind) || '').toLowerCase();
  const back = card && card.pollinated ? 1 : 0;
  if (kind.includes('wildlife'))
    return evbSprite(EVB_IMG.events, 8, 5, 4 + back * 20);
  if (kind.includes('event') || (card && card.event))
    return evbSprite(EVB_IMG.events, 8, 5,
      (id > 100 ? id - 101 : id - 1) + back * 20);
  return evbSprite(EVB_IMG.hybrid, 10, 10, id - 1 + back * 50);
}
function evbCardTitle(card) {
  if (!card) return '';
  const bits = [card.name || ('Card ' + card.id)];
  const biomes = card.biomes || (card.biome ? [card.biome] : []);
  if (biomes.length) bits.push(biomes.join('/'));
  if (card.cost !== undefined && card.cost !== null)
    bits.push('cost ' + card.cost);
  if (card.nectar) bits.push('🍯 ' + card.nectar);
  if (card.ability) bits.push(card.ability);
  if (card.pollinated) bits.push('pollinated ✓');
  return bits.join(' · ');
}
function evbChipStyle(b, seat, value) {
  // Chips sheet: one row per faction, columns 1/2/3/4 (Lizards
  // 1/2/3/5); a factionless seat (rival) uses the last row.
  const fi = evbFactionIdx((b.players || [])[seat]);
  const row = fi >= 0 ? fi : 6;
  const col = value >= 5 ? 3 : Math.max(0, (Number(value) || 1) - 1);
  return evbSprite(EVB_IMG.chips, 4, 7, row * 4 + col);
}
function evbGroveIdx(biome) {
  // Groves sheet order: forest, desert, aquatic, tundra, jungle.
  const s = String(biome || '').toLowerCase();
  if (/desert/.test(s)) return 1;
  if (/aquatic/.test(s)) return 2;
  if (/tundra/.test(s)) return 3;
  if (/jungle/.test(s)) return 4;
  return 0; // forest
}
function evbBiomeEmoji(biome) {
  return ['🌲', '🏜️', '🌊', '❄️', '🌴'][evbGroveIdx(biome)];
}

// Animation diff: snapshot the visible board and compare with the
// previous render, so only newly placed chips / pollinators /
// cards animate -- never on initial load, in the lobby, or on a
// poll / selection re-render of an unchanged board.  NPC replay
// frames diff frame-to-frame, so each NPC step animates as it
// lands.  Flights go hand/tray/board -> destination via FX.
function evbSnapshot(b) {
  const snap = {phase: b.phase, spaces: {}, landmarks: {},
    habitat: {}, bloom: []};
  (b.spaces || []).forEach(sp => {
    snap.spaces[sp.pos] = {
      card: sp.card ? sp.card.kind + ':' + sp.card.id : '',
      pol: Object.assign({}, sp.pollinators || {})};
  });
  (b.landmarks || []).forEach(lm => {
    snap.landmarks[lm.pos] = (lm.chips || [])
      .map(c => c.seat + ':' + c.value);
  });
  (b.players || []).forEach((p, i) => {
    snap.habitat[i] = [];
    Object.values(p.habitat || {}).forEach(cards =>
      (cards || []).forEach(c => snap.habitat[i].push(c.id)));
  });
  snap.bloom = (b.bloom_cards || []).map(c => c.id);
  return snap;
}
function evbAnimDiff(b) {
  const anim = {chips: [], pols: [], cards: [], habitat: [],
    bloom: []};
  const prev = EVB_.prevSnap;
  const snap = evbSnapshot(b);
  EVB_.animSnap = snap;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby')
    return anim;
  Object.entries(snap.landmarks).forEach(([pos, chips]) => {
    const before = (prev.landmarks || {})[pos] || [];
    chips.forEach(c => {
      if (!before.includes(c)) anim.chips.push(pos + ':' + c);
    });
  });
  Object.entries(snap.spaces).forEach(([pos, sp]) => {
    const before = (prev.spaces || {})[pos] || {card: '', pol: {}};
    if (sp.card && sp.card !== before.card)
      anim.cards.push(String(pos));
    Object.entries(sp.pol).forEach(([seat, n]) => {
      if ((before.pol || {})[seat] !== n)
        anim.pols.push(pos + ':' + seat);
    });
  });
  Object.entries(snap.habitat).forEach(([seat, ids]) => {
    const before = (prev.habitat || {})[seat] || [];
    ids.forEach(id => {
      if (!before.includes(id)) anim.habitat.push(seat + ':' + id);
    });
  });
  snap.bloom.forEach(id => {
    if (!(prev.bloom || []).includes(id)) anim.bloom.push(id);
  });
  return anim;
}
function evbFly(anim, snaps) {
  if (!anim || (window.FX && FX.reduced())) return;
  let flights = 0;
  const fly = (dest, snap) => {
    if (!dest) return;
    if (snap && flights < 8 && FX.flyTo(dest, snap)) flights++;
    else dest.classList.add('evb-pop');
  };
  const dest = key => document.querySelector(
    `[data-evb-dest="${key}"]`);
  anim.chips.forEach(key => {
    const [, seat, value] = key.split(':');
    fly(dest('chip:' + key),
      snaps['tray:' + value] || snaps['seat:' + seat]);
  });
  anim.pols.forEach(key => {
    const seat = key.split(':')[1];
    fly(dest('pol:' + key), snaps['seat:' + seat]);
  });
  anim.cards.forEach(pos => fly(dest('space:' + pos), null));
  anim.habitat.forEach(key => {
    const [seat, id] = key.split(':');
    fly(dest('hab:' + key),
      snaps['card:' + id] || snaps['seat:' + seat]);
  });
  anim.bloom.forEach(id => fly(dest('bloom:' + id), null));
}

function evbBoard(b, opts) {
  const can = evbCanAct(b);
  const placeTargets = new Set();
  if (can && EVB_.selChip !== null) {
    Object.keys(opts).forEach(id => {
      const m = id.match(/^place:([^:]+):(.+)$/);
      if (m && String(m[1]) === String(EVB_.selChip))
        placeTargets.add(String(m[2]));
    });
  }
  const boardImg = (b.players || []).length >= 4
    ? EVB_IMG.boardB : EVB_IMG.boardA;
  let html = `<div class="evb-wild" style="background-image:` +
    `url(${boardImg})">`;
  (b.spaces || []).forEach((sp, i) => {
    const pos = sp.pos !== undefined ? sp.pos : i;
    const [x, y] = EVB_SPACE_XY[EVB_SPACE_IDX[pos] ?? i % 6] || [50, 50];
    const addId = 'add:' + pos;
    const tappable = can && !!opts[addId];
    html += `<div class="evb-space${tappable
        ? ' evb-target evb-clickable' : ''}" ` +
      `style="left:${x}%;top:${y}%"` +
      (tappable ? ` data-evb-act="opt:${addId}"` : '') + '>';
    if (sp.card) {
      html += `<div class="evb-card" data-evb-src="card:` +
        `${sp.card.id}" data-evb-dest="space:${pos}" ` +
        `style="${evbCardStyle(sp.card)}" ` +
        `title="${escapeHtml(evbCardTitle(sp.card))}"></div>`;
      if (sp.stack > 1)
        html += `<span class="evb-stack">×${sp.stack}</span>`;
      if (sp.card.pollinated)
        html += '<span class="evb-pollinated">✓</span>';
    } else {
      html += '<div class="evb-card evb-empty"></div>';
    }
    const badges = Object.entries(sp.pollinators || {})
      .filter(([, n]) => n > 0)
      .map(([seat, n]) =>
        `<span class="evb-pol" data-evb-dest="pol:${pos}:` +
        `${seat}" style="background:${evbSeatColor(b, seat)}" ` +
        `title="${escapeHtml(((b.players || [])[seat] || {})
          .name || '')} pollinators">🐝${n}</span>`).join('');
    if (badges) html += `<div class="evb-pols">${badges}</div>`;
    html += '</div>';
  });
  (b.landmarks || []).forEach((lm, i) => {
    const pos = lm.pos !== undefined ? lm.pos : i;
    const [x, y] = EVB_LANDMARK_XY[EVB_LM_IDX[pos] ?? i % 6] || [50, 50];
    const isTarget = placeTargets.has(String(pos));
    const placeId = 'place:' + EVB_.selChip + ':' + pos;
    const idNum = Number(lm.id) || 1;
    const idx = idNum % 2 === 1
      ? (idNum - 1) + (String(lm.side).toLowerCase() === 'b'
        ? 1 : 0)
      : idNum - 1;
    html += `<div class="evb-landmark${isTarget
        ? ' evb-target evb-clickable' : ''}` +
      `${lm.frozen ? ' evb-frozen' : ''}" ` +
      `style="left:${x}%;top:${y}%"` +
      (isTarget ? ` data-evb-act="opt:${placeId}"` : '') + '>' +
      `<div class="evb-lm-art" style="` +
      `${evbSprite(EVB_IMG.landmarks, 8, 5, idx)}"></div>`;
    if (lm.beehive) {
      html += `<div class="evb-beehive" style="` +
        `${evbSprite(EVB_IMG.landmarks, 8, 5, 30)}" ` +
        `title="Beehive"></div>`;
    }
    if (lm.wildlife)
      html += '<span class="evb-wildlife" title="Wildlife">🐾</span>';
    if (lm.frozen)
      html += '<span class="evb-frost" title="Frozen">❄️</span>';
    if (isTarget && EVB_.selChip !== null) {
      html += `<div class="evb-chip evb-ghost-chip" style="` +
        `${evbChipStyle(b, b.me, EVB_.selChip)}"></div>`;
    }
    const chips = (lm.chips || []).map(c =>
      `<div class="evb-chip evb-lm-chip" data-evb-dest="chip:` +
      `${pos}:${c.seat}:${c.value}" style="` +
      `${evbChipStyle(b, c.seat, c.value)}" title="` +
      `${escapeHtml(((b.players || [])[c.seat] || {}).name || '')}` +
      ` chip ${c.value}"></div>`).join('');
    if (chips) html += `<div class="evb-lm-chips">${chips}</div>`;
    html += '</div>';
  });
  html += '</div>';
  // Bloom cards row under the wilderness.
  if ((b.bloom_cards || []).length) {
    html += '<div class="evb-bloomrow" style="background-image:' +
      `url(${EVB_IMG.bloomBoard})">` +
      b.bloom_cards.map(c =>
        `<div class="evb-bloomcard" data-evb-dest="bloom:${c.id}" ` +
        `style="${evbSprite(EVB_IMG.bloom, 13, 2,
          (Number(c.id) || 1) - 1)}" title="` +
        `${escapeHtml(c.text || '')}">` +
        (c.roses ? `<span class="evb-roses">🌹${c.roses}</span>`
          : '') + '</div>').join('') + '</div>';
  }
  return html;
}

function evbPlayer(b, p, i, opts) {
  const mine = i === b.me && b.is_player !== false;
  const actor = b.phase !== 'lobby' && b.phase !== 'game_end'
    && i === b.actor;
  const can = mine && evbCanAct(b);
  const fi = evbFactionIdx(p);
  let html = `<div class="evb-player${actor ? ' evb-current' : ''}"` +
    ` style="--evb-seat:${evbSeatColor(b, i)}">`;
  html += '<div class="evb-phead" data-evb-src="seat:' + i + '">';
  if (p.faction) {
    const sheet = fi >= 0 ? EVB_IMG.factions
      : EVB_IMG.rivalFactions;
    html += `<div class="evb-faction" style="` +
      `${evbSprite(sheet, 1, 6, fi >= 0 ? fi : 0)}" ` +
      `title="${escapeHtml(p.faction)}"></div>`;
  }
  html += `<b>${actor ? '▶️ ' : ''}${escapeHtml(p.name || '')}` +
    `${p.npc ? ' 🤖' : ''}${mine ? ' (you)' : ''}</b>`;
  if (b.phase !== 'lobby') {
    html += `<span class="evb-pill">⭐ ${p.score || 0}</span>` +
      `<span class="evb-pill">🌸 ${p.bloom || 0}</span>` +
      `<span class="evb-pill">🍯 ${p.nectar_count || 0}</span>` +
      `<span class="evb-pill">🐝 ${p.supply || 0}</span>`;
  }
  html += '</div>';
  // Chip tray: mine is the tap-to-select hand, others are info.
  const chips = p.chips_left || [];
  if (chips.length && b.phase !== 'lobby') {
    html += `<div class="evb-tray${mine ? ' evb-tray-mine' : ''}">` +
      chips.map(v => {
        const selectable = can && Object.keys(opts).some(id =>
          id.startsWith('place:' + v + ':'));
        const sel = mine && String(EVB_.selChip) === String(v);
        return `<div class="evb-chip${selectable
            ? ' evb-clickable' : ''}${sel ? ' evb-selected' : ''}"` +
          (mine ? ` data-evb-src="tray:${v}"` : '') +
          ` style="${evbChipStyle(b, i, v)}"` +
          (selectable ? ` data-evb-act="selchip:${v}"` : '') +
          ` title="Chip ${v}"></div>`;
      }).join('') + '</div>';
  }
  // Groves + habitat columns per biome (tap targets when the
  // server offers grove:/biome:/tile:/pollinate: for them).
  const biomes = [...new Set([...Object.keys(p.groves || {}),
    ...Object.keys(p.habitat || {}),
    ...Object.keys(p.tiles || {})])];
  if (biomes.length && b.phase !== 'lobby') {
    html += '<div class="evb-habitat" style="background-image:' +
      `url(${EVB_IMG.habitatBoard})">` +
      biomes.map(biome => {
        const groveId = 'grove:' + biome;
        const biomeId = 'biome:' + biome;
        const headAct = can && opts[groveId] ? groveId
          : can && opts[biomeId] ? biomeId : '';
        const n = (p.groves || {})[biome] || 0;
        const letter = (p.tiles || {})[biome];
        const tileId = letter ? 'tile:' + letter : '';
        let col = '<div class="evb-biome">';
        col += `<div class="evb-biome-head${headAct
            ? ' evb-target evb-clickable' : ''}"` +
          (headAct ? ` data-evb-act="opt:${headAct}"` : '') +
          ` title="${escapeHtml(biome)}">` +
          `<span class="evb-grove" style="` +
          `${evbSprite(EVB_IMG.groves, 5, 1, evbGroveIdx(biome))}` +
          `"></span><span>${evbBiomeEmoji(biome)}` +
          `${n ? ' ×' + n : ''}</span>` +
          (letter
            ? `<span class="evb-tile${can && opts[tileId]
                ? ' evb-target evb-clickable' : ''}"` +
              (can && opts[tileId]
                ? ` data-evb-act="opt:${tileId}"` : '') +
              ` title="Tile ${escapeHtml(letter)}">` +
              `${escapeHtml(letter)}</span>` : '') +
          '</div>';
        col += '<div class="evb-hab-cards">' +
          ((p.habitat || {})[biome] || []).map(c => {
            const polId = 'pollinate:' + c.id;
            const tappable = can && !!opts[polId];
            return `<div class="evb-hab-card${tappable
                ? ' evb-target evb-clickable' : ''}" ` +
              `data-evb-dest="hab:${i}:${c.id}" ` +
              `style="${evbCardStyle(c)}"` +
              (tappable ? ` data-evb-act="opt:${polId}"` : '') +
              ` title="${escapeHtml(evbCardTitle(c))}">` +
              (c.pollinated
                ? '<span class="evb-pollinated">✓</span>' : '') +
              '</div>';
          }).join('') + '</div></div>';
        return col;
      }).join('') + '</div>';
  }
  return html + '</div>';
}

function evbHint(b, opts) {
  if (b.hint) return b.hint;
  if (!evbCanAct(b)) return '';
  const ids = Object.keys(opts);
  if (ids.some(id => id.startsWith('place:')))
    return EVB_.selChip !== null
      ? '🪨 Tap a glowing landmark to place your chip.'
      : '🪨 Tap a chip in your tray, then a landmark.';
  if (ids.some(id => id.startsWith('add:')))
    return '🐝 Tap a glowing card to add a pollinator.';
  if (ids.some(id => id.startsWith('pollinate:')))
    return '🌸 Tap a glowing habitat card to pollinate it.';
  if (ids.some(id => id.startsWith('grove:')))
    return '🌳 Tap a glowing grove.';
  if (ids.some(id => id.startsWith('discard:')))
    return '🃏 Choose a card to discard.';
  return '👉 Your move.';
}
// Options already reachable by tapping the board / tray / habitat
// never also become buttons; the rest (discard, wildlife, done,
// anything new) render once, server-labelled.
function evbFallbackOpts(b, opts) {
  if (!evbCanAct(b)) return [];
  return Object.values(opts).filter(o => {
    const id = o.id;
    if (id.startsWith('add:') || id.startsWith('pollinate:')
        || id.startsWith('grove:') || id.startsWith('biome:')
        || id.startsWith('tile:')) return false;
    if (id.startsWith('place:')) {
      // Reachable once its chip is selected; if that chip is not
      // in my tray (shouldn't happen) keep the button as rescue.
      const chip = id.split(':')[1];
      const mine = (b.players || [])[b.me] || {};
      return !(mine.chips_left || [])
        .some(v => String(v) === String(chip));
    }
    return true;
  });
}

function evbRender() {
  const b = EVB_.board;
  if (!b) return;
  const opts = evbOpts(b);
  // A selected chip that is no longer placeable clears itself.
  if (EVB_.selChip !== null && !Object.keys(opts).some(id =>
      id.startsWith('place:' + EVB_.selChip + ':')))
    EVB_.selChip = null;
  const sig = JSON.stringify(b) + '|' + EVB_.replaying + '|'
    + EVB_.selChip;
  if (sig === EVB_.sig) return;
  const anim = evbAnimDiff(b);
  const snaps = window.FX
    ? FX.snap('[data-evb-src]', 'data-evb-src') : {};
  const curP = (b.players || [])[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🌸 Everbloom' +
    (EVB_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase !== 'lobby' && b.phase !== 'game_end' && cur
      ? (evbCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  // Result at the very top on game_end; otherwise one compact
  // phase/round line (the hint lives in the actions area).
  document.getElementById('evbTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="evb-end"><b>🏆 ' +
        escapeHtml(((b.players || []).find(p =>
          p.user_id === b.winner_id) || {}).name
          || 'Game over') + ' wins!</b>' +
        [...(b.players || [])]
          .sort((x, y) => (y.score || 0) - (x.score || 0))
          .map(p => `<div class="evb-end-line">` +
            `${escapeHtml(p.name || '')}` +
            `${p.faction ? ' (' + escapeHtml(p.faction) + ')' : ''}` +
            `: ⭐ ${p.score || 0} · 🌸 ${p.bloom || 0} · ` +
            `🍯 ${p.nectar_count || 0}</div>`).join('') + '</div>'
      : b.phase === 'lobby' ? ''
      : `<div class="evb-phaseline">${EVB_PHASE_LABEL[b.phase]
          || escapeHtml(b.phase || '')}` +
        `${b.round ? ' · round ' + b.round : ''}</div>`;
  document.getElementById('evbMain').innerHTML =
    b.phase === 'lobby' ? '' : evbBoard(b, opts);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('evbPlayers').innerHTML =
    order.map(i => evbPlayer(b, b.players[i], i, opts)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' +
      (b.players || []).length + '/' + (b.max_players || 4) +
      ' players).<br>' +
      '👹 <b>Rival</b>: ' + escapeHtml(b.rival || 'off') + '.<br>' +
      '🏡 <b>Habitat tiles</b>: ' + escapeHtml(b.habitat || 'day') +
      '.<br>' +
      '🎨 <b>Landmarks</b>: ' + escapeHtml(b.theme || 'first') + '.'
      + '</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (EVB_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!evbCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="evb-hint">' +
      escapeHtml(evbHint(b, opts)) + '</p>' +
      evbFallbackOpts(b, opts).map(o =>
        `<button class="evb-chip-btn" data-evb-act="opt:` +
        `${escapeHtml(o.id)}">${escapeHtml(o.label || o.id)}` +
        `</button>`).join('');
  }
  document.getElementById('evbActions').innerHTML = html;
  const log = document.getElementById('evbLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id);
    if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id);
    if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('evbJoin'); else hide('evbJoin');
  if (lobby && b.is_player) show('evbNpc'); else hide('evbNpc');
  if (lobby && b.is_player) show('evbStart'); else hide('evbStart');
  if (lobby && b.is_player) {
    show('evbRival'); show('evbHabitat'); show('evbTheme');
    const set = (id, text) => {
      const e = document.getElementById(id);
      if (e) e.textContent = text;
    };
    set('evbRival', '👹 Rival: ' + (b.rival || 'off'));
    set('evbHabitat', '🏡 Habitat: ' + (b.habitat || 'day'));
    set('evbTheme', '🎨 Landmarks: ' + (b.theme || 'first'));
  } else { hide('evbRival'); hide('evbHabitat'); hide('evbTheme'); }
  if (b.phase === 'game_end' && !EVB_.replaying)
    show('evbRematch');
  else hide('evbRematch');
  show('evbHowTo');
  show('evbRulebook');
  EVB_.sig = sig;
  EVB_.prevSnap = EVB_.animSnap;
  evbFly(anim, snaps);
}

async function evbMove(action, extra) {
  if (EVB_.pending || EVB_.replaying) return;
  EVB_.pending = true;
  const body = Object.assign({chat_id: EVB_.chat_id,
    action: action, init_data: EVB_.init}, extra || {});
  let r;
  try {
    r = await evbApi('/api/everbloom/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { EVB_.pending = false; evbLog('⛔ move failed'); return; }
  EVB_.pending = false;
  EVB_.selChip = null;
  if (r.error) evbLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    evbReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) {
    EVB_.board = r.game || r.board; evbRender();
  } else evbRefresh();
}
function evbAct(choice) { evbMove('act', {choice: choice}); }
function evbReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { EVB_.board = b; },
    render: evbRender,
    maxTotalMs: EVB_REPLAY_MAX_MS,
    onStart: () => { EVB_.replaying = true; },
    onDone: () => { EVB_.replaying = false; }});
}
async function evbRefresh() {
  if (!EVB_.chat_id || EVB_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(EVB_.chat_id) +
    '&init_data=' + encodeURIComponent(EVB_.init);
  let r;
  try { r = await evbApi('/api/everbloom/game' + q); }
  catch (e) { evbLoadError(); return; }
  if (r.game) {
    EVB_.board = r.game;
    try { evbRender(); } catch (e) { evbLoadError(); }
  } else evbLoadError();
}
function evbSchedule() {
  if (EVB_.retry) clearTimeout(EVB_.retry);
  EVB_.retry = setTimeout(evbLoad, window.retryMs(EVB_));
}
// Never leave a blank panel: any load failure shows a message
// and retries, instead of an empty Mini App.
function evbLoadError() {
  if (!EVB_.board) {
    document.getElementById('evbTurn').textContent =
      '🌸 Everbloom — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  evbSchedule();
}
async function evbSelect(chat_id) {
  if (!chat_id) return;
  EVB_.chat_id = chat_id;
  if (EVB_.timer) clearInterval(EVB_.timer);
  EVB_.timer = setInterval(evbRefresh, 3000);
  await evbRefresh();
}
async function evbLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('everbloom') &&
      document.getElementById('everbloom').classList
        .contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js (router
  // without the everbloom branch) is what loaded.
  document.getElementById('everbloom').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'everbloom'; } catch (e) {}
  const rb = document.getElementById('rulebookBtn');
  if (rb) rb.href = EVB_RULEBOOK_URL;
  if (!tg.id) {
    document.getElementById('evbTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  EVB_.init = tg.init;
  if (!EVB_.board) {
    document.getElementById('evbTurn').textContent =
      '🌸 Everbloom — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = evbChatId(tg.start) || evbChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || evbChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await evbApi('/api/everbloom/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await evbSelect(pick.chat_id || pref);
    else if (pref) {
      // Spectate branch: an existing game in this chat is shown
      // view-only; only create when there is none.
      const spec = await evbApi('/api/everbloom/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await evbSelect(pref);
      else {
        const cr = await evbApi('/api/everbloom/create',
          {method: 'POST',
           headers: {'Content-Type': 'application/json'},
           body: JSON.stringify({init_data: tg.init,
             chat_id: pref})});
        if (cr.game) await evbSelect(cr.game.chat_id || pref);
        else evbLoadError();
      }
    } else document.getElementById('evbTurn').textContent =
      'Send /everbloom in a chat to start.';
  } catch (e) { evbLoadError(); }
}
function evbOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function evbHandle(act) {
  if (act.startsWith('selchip:')) {
    const v = act.slice('selchip:'.length);
    EVB_.selChip = String(EVB_.selChip) === v ? null : v;
    EVB_.sig = '';
    evbRender();
  } else if (act.startsWith('opt:')) {
    evbAct(act.slice('opt:'.length));
  }
}
function evbWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('evbJoin', () => evbMove('join'));
  on('evbNpc', () => evbMove('npc'));
  on('evbRival', () => evbMove('toggle_rival'));
  on('evbHabitat', () => evbMove('toggle_habitat'));
  on('evbTheme', () => evbMove('toggle_theme'));
  on('evbStart', () => evbMove('start'));
  on('evbRematch', () => evbMove('rematch'));
  on('evbHowTo', () => evbOpen(EVB_HOW_TO_PLAY_URL));
  on('evbRulebook', () => evbOpen(EVB_RULEBOOK_URL));
  ['evbMain', 'evbPlayers', 'evbActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-evb-act]');
      if (!target || target.disabled) return;
      evbHandle(target.dataset.evbAct);
    });
  });
}
evbWire();
evbLoad();
