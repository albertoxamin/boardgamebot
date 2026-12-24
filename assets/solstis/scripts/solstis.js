// FB-0292/FB-0293: tutorials Annalisa linked for the 🎥 buttons.
const SO_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=25ajzBg0urA';
const SO_HOW_TO_PLAY_FIREFLY_URL =
  'https://youtu.be/Y4eAy_7EBvQ?si=irPxSQQEjg6cnu2Q&t=30';
// FB-0295: Firefly expansion rulebook Annalisa sent, saved in assets.
const SO_FIREFLY_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/solstis/firefly-rulebook.pdf';
const SO_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', selHand: null, selSpirit: null,
  prev: null, fresh: null, animating: false, replaying: false};
// NPC replay ticks: a typical NPC turn is 2-3 frames (flat 700ms
// ticks), but Spirit/Marmot chains can run to ~9. Cap the whole
// replay at this budget - the shared stepper shrinks the per-frame
// tick to fit (floor 300ms), keeping every placement visible.
const SO_REPLAY_MAX_MS = 5600;
// Panorama rows top to bottom: [colour, first col, last col].
const SO_ROWS = [['purple', 3, 6], ['pink', 2, 7], ['blue', 1, 8],
  ['green', 0, 9], ['orange', 0, 9], ['red', 0, 9]];
// Spirit type -> [sheet cell (20x1), name, effect].
const SO_SPIRIT = {
  fish: [1, 'Fish', 'place a Rainbow'],
  deer: [2, 'Deer', 'add a hand tile, draw 2 at end of turn'],
  eagle: [3, 'Eagle', 'add the top Land tile'],
  bear: [4, 'Bear', 'draw a Land tile'],
  fly: [5, 'Fly', "steal a random tile from opponent's hand"],
  beetle: [6, 'Beetle', 'add a face-up display tile'],
  marmot: [7, 'Marmot', 'play another full turn'],
  bee: [8, 'Bee', '+1 per plain Spirit'],
  ladybug: [9, 'Ladybug', '+1 per unlit Fire'],
  wolf: [10, 'Wolf', '+1 per separate section'],
  squirrel: [11, 'Squirrel', 'add your hand tiles at game end'],
  bird: [12, 'Bird', '+1 per other blue Spirit'],
  frog: [13, 'Frog', '+1 per Rainbow'],
  moth: [14, 'Moth', '+1 per lit Fire'],
  evil: [15, 'Evil Spirit', 'pass it on when you meet another Spirit'],
  cow: [16, 'Holy Cow', '+1 per Land tile in your second-biggest section'],
  phoenix: [17, 'Phoenix', '+1 per Firefly'],
  viper: [18, 'Viper', "take an isolated Land tile from your opponent"],
  fox: [19, 'Fox', 'choose the tile your opponent must play next turn']};

function soLog(s) {
  const e = document.getElementById('soLog');
  if (e) e.textContent += s + '\n';
}
function soApi(path, opts) { return window.apiJson(path, opts); }
function soChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('solstis')) s = s.slice('solstis'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
// Frames say the NPC is to act (a human may play its seat, so
// can_act is true); while a replay ticks through, input is locked.
function soCanAct(b) { return !!(b.can_act && !SO_.replaying); }
function soOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function soTileName(t) {
  return t ? SO_ROWS[t.r][0] + ' ' + (t.c + 1) : '';
}
// Land tile from the 10x6 sheet; tile null = back (0,0),
// 'rainbow' = cell (0,1).
function soTile(tile, cls, attrs) {
  let r = 0, c = 0, title = 'Face-down Land tile';
  if (tile === 'rainbow') { c = 1; title = 'Rainbow tile'; }
  else if (tile) { r = tile.r; c = tile.c; title = soTileName(tile); }
  return `<div class="so-tile ${cls || ''}" ${attrs || ''} ` +
    `style="background-position:${(c / 9 * 100).toFixed(2)}% ` +
    `${(r / 5 * 100).toFixed(2)}%" title="${title}"></div>`;
}
function soSpirit(type, cls, attrs) {
  const s = SO_SPIRIT[type];
  if (!s) return '';
  return `<div class="so-spirit ${cls || ''}" ${attrs || ''} ` +
    `style="background-position:${(s[0] / 19 * 100).toFixed(2)}% 0" ` +
    `title="${s[1]} — ${s[2]}"></div>`;
}

// Snapshot of everything that can newly appear, so a re-render can
// animate only what just changed (placed/revealed/drawn tiles and
// Spirits) instead of replaying on every poll or selection tap.
function soSnapshot(b) {
  const placed = new Set(), spirits = new Set();
  (b.players || []).forEach((p, i) => {
    Object.keys(p.panorama || {}).forEach(k =>
      placed.add(i + ':' + k + ':' + p.panorama[k]));
    (p.spirits || []).forEach(s =>
      spirits.add(i + ':' + s.type + ':' + s.r + ',' + s.c));
  });
  const me = b.is_player ? (b.players[b.me] || {}) : {};
  return {placed: placed, spirits: spirits,
    display: new Set((b.display || []).map(s =>
      s.tile.r + ',' + s.tile.c)),
    hand: new Set((me.hand || []).map(t => t.r + ',' + t.c)),
    faceup: new Set(b.spirit_faceup || []),
    second: b.second_tile ? b.second_tile.r + ',' + b.second_tile.c : null,
    drawn: new Set(b.drawn_spirits || [])};
}
function soFresh(kind, key) {
  return !!(SO_.fresh && SO_.fresh[kind] && SO_.fresh[kind].has(key));
}

function soPanorama(b, p, i) {
  const mine = b.is_player && i === b.me;
  const rainbowTargets = {};
  if (mine && soCanAct(b) && (b.step === 'rainbow' ||
      b.step === 'rainbow_move')) {
    (b.pending_options || []).forEach(o => {
      const m = o.id.match(/^rainbow(\d+)_(\d+)$/);
      if (m) rainbowTargets[m[1] + ',' + m[2]] = o.id;
    });
  }
  // Viper / Evil placement targets live on the opponent's board.
  const oppBoard = soCanAct(b) && !mine && b.is_player;
  let extraTargets = {};
  if (oppBoard && b.step === 'viper') {
    (b.pending_options || []).forEach(o => {
      const m = o.id.match(/^viper(\d+)_(\d+)$/);
      if (m) extraTargets[m[1] + ',' + m[2]] = o.id;
    });
  } else if (oppBoard && b.step === 'evil_place') {
    (b.pending_options || []).forEach(o => {
      const m = o.id.match(/^evil_place(\d+)_(\d+)$/);
      if (m) extraTargets[m[1] + ',' + m[2]] = o.id;
    });
  }
  let cells = '';
  for (let r = 0; r < 6; r++) {
    for (let c = 0; c < 10; c++) {
      const valid = c >= SO_ROWS[r][1] && c <= SO_ROWS[r][2];
      if (!valid) { cells += '<div class="so-cell so-void"></div>'; continue; }
      const key = r + ',' + c;
      const occ = (p.panorama || {})[key];
      const target = rainbowTargets[key] || extraTargets[key];
      // FB-0300: a filled cell must be fully opaque -- the empty
      // cell's faded background (opacity .55 in flip7.html) was
      // also fading the placed tile inside it.
      cells += `<div class="so-cell${occ ? ' so-filled' : ''}` +
        `${target ? ' so-target' : ''}" ` +
        `style="background-position:${(c / 9 * 100).toFixed(2)}% ` +
        `${(r / 5 * 100).toFixed(2)}%" ` +
        (target ? `data-so-act="${target}" ` : '') +
        `title="${SO_ROWS[r][0]} ${c + 1}">` +
        (occ ? soTile(occ === 'land' ? {r: r, c: c} : 'rainbow',
          'so-placed' + (soFresh('placed', i + ':' + key + ':' + occ)
            ? ' so-anim-in' : '')) : '') +
        '</div>';
    }
  }
  let spirits = '';
  (p.fireflies || []).forEach(f => {
    spirits += `<div class="so-firefly-on" ` +
      `style="left:${(f[1] + 1) * 10}%;` +
      `top:${((f[0] + 1) / 6 * 100).toFixed(2)}%" ` +
      'title="Firefly — 1 ⭐ if connected to the bottom row; ' +
      '4 Fireflies win at once"></div>';
  });
  if (p.evil_cell) {
    spirits += `<div class="so-evil-on" ` +
      `style="left:${(p.evil_cell[1] + 0.5) * 10}%;` +
      `top:${((p.evil_cell[0] + 0.5) / 6 * 100).toFixed(2)}%" ` +
      'title="Evil Spirit — this cell is blocked; a Land tile ' +
      'gained for it is discarded">' +
      soSpirit('evil', 'so-spirit-fill') + '</div>';
  }
  (p.spirits || []).forEach(s => {
    spirits += `<div class="so-spirit-on${soFresh('spirits',
        i + ':' + s.type + ':' + s.r + ',' + s.c) ? ' so-anim-in' : ''}" ` +
      `style="left:${(s.c + 1) * 10}%;` +
      `top:${((s.r + 1) / 6 * 100).toFixed(2)}%">` +
      soSpirit(s.type, 'so-spirit-fill') + '</div>';
  });
  // The completed 2x2 square(s) pulse with a ✨ in the middle as
  // soon as a Spirit can be met (FB-0285: it was invisible until
  // after picking a Spirit, so the encounter was easy to miss).
  // Once a Spirit is selected they become the placement targets.
  let squares = '';
  if (mine && soCanAct(b) &&
      (b.step === 'spirit' || b.step === 'spirit_pick')) {
    (b.new_squares || []).forEach(sq => {
      squares += `<div class="so-square-target` +
        (SO_.selSpirit ? '' : ' so-square-done') + `" ` +
        `style="left:${(sq[1] + 1) * 10}%;` +
        `top:${((sq[0] + 1) / 6 * 100).toFixed(2)}%" ` +
        (SO_.selSpirit ? `data-so-square="${sq[0]}_${sq[1]}" ` : '') +
        'title="' + (SO_.selSpirit ? 'Place the Spirit here'
          : 'You completed this 2×2 square — meet a Spirit, ' +
            'it sits here') + '">✨</div>';
    });
  }
  return `<div class="so-panorama" data-so-pano="${i}">` +
    `${cells}${spirits}${squares}</div>`;
}

function soPlayer(b, p, i) {
  const mine = b.is_player && i === b.me;
  const s = p.score || {};
  let hand = '';
  if (mine && b.phase === 'play') {
    const myTurn = soCanAct(b) &&
      (b.step === 'play' || b.step === 'deer');
    const forced = p.forced && b.step === 'play';
    hand = '<div class="so-section">🖐 Your hand</div>' +
      (forced ? '<div class="so-line">🦊 You must play the ' +
        'highlighted tile this turn.</div>' : '') +
      '<div class="so-hand">' +
      (p.hand || []).map((tile, j) => {
        const isForced = forced && tile.r === p.forced.r &&
          tile.c === p.forced.c;
        const usable = myTurn && (!forced || isForced ||
          b.step === 'deer');
        return soTile(tile,
          (SO_.selHand === j ? 'so-selected' : '') +
          (isForced ? ' so-target' : '') +
          (usable ? ' so-clickable' : ' so-dim') +
          (soFresh('hand', tile.r + ',' + tile.c)
            ? ' so-anim-draw' : ''),
          usable ? `data-so-hand="${j}"` : '');
      }).join('') +
      '</div>';
  } else if (b.phase === 'play') {
    hand = `<div class="so-line">🖐 Hand: ${p.hand_count} tiles</div>`;
  }
  const coverPick = soCanAct(b) && b.step === 'evil_cover' &&
    b.evil_holder === i;
  const spiritList = (p.spirits || []).map((x, j) =>
    `<span class="so-spiritchip${x.covered ? ' so-covered' : ''}` +
    `${coverPick ? ' so-target so-clickable' : ''}"` +
    (coverPick ? ` data-so-act="evil_cover${j}"` : '') +
    `>${soSpirit(x.type, 'so-spirit-mini')}` +
    `${SO_SPIRIT[x.type][1]}: ${SO_SPIRIT[x.type][2]}` +
    `${x.covered ? soSpirit('evil', 'so-spirit-mini') +
      ' covered — earns nothing' : ''}</span>`
    ).join('') +
    (p.evil ? `<span class="so-spiritchip">${soSpirit('evil',
      'so-spirit-mini')}Evil Spirit — meet another Spirit to ` +
      'pass it on</span>' : '') +
    ((p.fireflies || []).length
      ? `<span class="so-spiritchip"><span class="so-firefly-icon"></span> Fireflies ` +
        `${p.fireflies.length}/4</span>` : '');
  return `<div class="so-player${b.phase === 'play' && i === b.actor
      ? ' so-current' : ''}">` +
    `<div class="so-phead"><b>${b.phase === 'play' && i === b.actor
        ? '▶️ ' : ''}${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}` +
    `${mine ? ' (you)' : ''}</b>` +
    (b.phase !== 'lobby'
      ? `<span class="so-pill" title="total = panorama + lit fires ` +
        `+ spirits">⭐ ${s.total} · 🏔️ ${s.biggest} · ` +
        `🔥 ${s.fires}/${s.fires_present} · ✨ ${s.spirits}` +
        `${s.fireflies ? ` · <span class="so-firefly-icon"></span> ${s.firefly_points}/${s.fireflies}` : ''}</span>`
      : '') +
    '</div>' +
    (b.phase !== 'lobby' ? soPanorama(b, p, i) : '') +
    (spiritList ? `<div class="so-spiritlist">${spiritList}</div>` : '') +
    hand + '</div>';
}

function soBoard(b) {
  if (b.phase !== 'play') return '';
  // Display stacks: face-up tile, with a peek of the tile under it.
  let display = '';
  (b.display || []).forEach((stack, d) => {
    let act = '';
    if (soCanAct(b) && b.step === 'play' && SO_.selHand !== null &&
        soOption(b, `capture${SO_.selHand}_${d}`)) {
      act = `capture${SO_.selHand}_${d}`;
    } else if (soCanAct(b) && b.step === 'second' &&
        soOption(b, `second_capture${d}`)) {
      act = `second_capture${d}`;
    } else if (soCanAct(b) && b.step === 'beetle' &&
        soOption(b, `beetle${d}`)) {
      act = `beetle${d}`;
    }
    display += '<div class="so-stack">' +
      (stack.under ? soTile(null, 'so-under') : '') +
      soTile(stack.tile,
        (act ? 'so-target so-clickable' : '') +
        (soFresh('display', stack.tile.r + ',' + stack.tile.c)
          ? ' so-anim-flip' : ''),
        act ? `data-so-act="${act}"` : '') +
      '</div>';
  });
  // No-match play lives on the board: a pulsing ghost slot at the
  // end of the display row, where the tile will land. Tap it to
  // play the selected tile there and draw a second-chance tile.
  const ghost = soCanAct(b) && b.step === 'play' &&
    SO_.selHand !== null && soOption(b, `play${SO_.selHand}`) &&
    b.players[b.me] && b.players[b.me].hand[SO_.selHand];
  if (ghost) {
    display += '<div class="so-stack so-ghost so-clickable" ' +
      `data-so-act="play${SO_.selHand}" ` +
      'title="Play it here — second chance">' +
      soTile(b.players[b.me].hand[SO_.selHand], 'so-ghost-tile') +
      '<div class="so-ghost-label">🌈 play here<br>second chance</div>' +
      '</div>';
  }
  let html = '<div class="so-section">🏔️ Display</div>' +
    `<div class="so-display">${display || '<span class="so-line">empty</span>'}</div>`;
  // Supplies: deck, rainbows, spirits.
  html += '<div class="so-supplies">' +
    `<div class="so-supply">${soTile(null, 'so-mini')}` +
    `<span>deck ${b.deck_count}</span></div>` +
    `<div class="so-supply">${soTile('rainbow', 'so-mini',
      'data-so-rainbow-supply="1"')}` +
    `<span>rainbows ${b.rainbow_supply}</span></div>` +
    // The face-down Spirit pile itself is the draw control while a
    // 2x2 encounter is pending: tap it to draw 2 and meet 1.
    (soCanAct(b) && b.step === 'spirit' && soOption(b, 'spirit_draw')
      ? '<div class="so-supply"><div class="so-spirit ' +
        'so-spirit-mini so-target so-clickable" ' +
        'style="background-position:0 0" data-so-act="spirit_draw" ' +
        'title="Draw 2 Spirits and meet 1"></div>' +
        `<span>✨ tap to draw 2 (${b.spirit_deck_count})</span></div>`
      : '<div class="so-supply"><div class="so-spirit ' +
        'so-spirit-mini" style="background-position:0 0" ' +
        'title="Face-down Spirits"></div>' +
        `<span>spirits ${b.spirit_deck_count}</span></div>`);
  if (b.firefly) {
    html += '<div class="so-supply"><div class="so-firefly-supply" ' +
      'title="Firefly tokens — extra 2×2 squares host one; ' +
      '4 win at once"></div>' +
      `<span>fireflies ${b.firefly_supply}</span></div>`;
  }
  (b.spirit_faceup || []).forEach((type, i) => {
    const canTake = soCanAct(b) && b.step === 'spirit' &&
      (b.pending_options || []).some(o =>
        o.id.startsWith(`spirit_faceup${i}_`));
    // FB-0296: name + effect under each Spirit on offer, so the
    // choice does not rely on a hover tooltip.
    html += `<div class="so-supply so-spirit-choice"` +
      (canTake ? ` data-so-spirit="faceup${i}"` : '') + '>' +
      soSpirit(type,
        (canTake ? 'so-target so-clickable' : '') +
        (soFresh('faceup', type) ? ' so-anim-in' : ''),
        canTake ? `data-so-spirit="faceup${i}"` : '') +
      `<span class="so-spirit-desc"><b>${SO_SPIRIT[type][1]}</b>` +
      `<br>${SO_SPIRIT[type][2]}</span></div>`;
  });
  html += '</div>';
  if (b.step === 'second' && b.second_tile) {
    html += '<div class="so-section">🎲 Second-chance tile</div>' +
      '<div class="so-hand">' + soTile(b.second_tile,
        'so-selected' + (SO_.fresh && SO_.fresh.second ===
          b.second_tile.r + ',' + b.second_tile.c ? ' so-anim-flip' : ''),
        'data-so-second="1"') + '</div>';
  }
  if (b.step === 'fox' && (b.opp_hand || []).length) {
    html += '<div class="so-section">🦊 Opponent hand — tap the ' +
      'tile they must play next turn</div><div class="so-hand">' +
      b.opp_hand.map((tile, i) => soTile(tile,
        'so-target so-clickable', `data-so-act="fox${i}"`)).join('') +
      '</div>';
  }
  if (b.step === 'spirit_pick' && (b.drawn_spirits || []).length) {
    // FB-0296: description under each drawn Spirit.
    html += '<div class="so-section">✨ Spirits drawn</div>' +
      '<div class="so-hand">' +
      b.drawn_spirits.map((type, i) =>
        `<div class="so-spirit-choice" data-so-spirit="pick${i}">` +
        soSpirit(type,
          'so-target so-clickable' +
          (soFresh('drawn', type) ? ' so-anim-flip' : ''),
          `data-so-spirit="pick${i}"`) +
        `<span class="so-spirit-desc"><b>${SO_SPIRIT[type][1]}</b>` +
        `<br>${SO_SPIRIT[type][2]}</span></div>`).join('') +
      '</div>';
  }
  return html;
}

// The one instruction line, shown once at the top under the turn
// banner. Section headings stay short labels so nothing repeats.
function soHint(b) {
  if (b.phase !== 'play' || !b.is_player || !soCanAct(b)) return '';
  let t = '';
  if (b.step === 'play') {
    if (SO_.selHand !== null && soOption(b, `play${SO_.selHand}`)) {
      t = '🌈 That tile captures nothing — nothing matches the display. ' +
        'Tap the ghost slot at the end of the display ' +
        'row to play it there and draw a second-chance tile: ' +
        'capture with it if you can, otherwise take a Rainbow.';
    } else if (SO_.selHand === null) {
      const noMatch = !(b.pending_options || []).some(o =>
        o.id.startsWith('capture'));
      t = noMatch
        ? 'Nothing in your hand matches the display: tap a tile ' +
          'to play it there for a second chance.'
        : 'Tap a hand tile, then a highlighted display tile to ' +
          'capture it (same row colour or column number).';
    } else {
      t = 'Tap a highlighted display tile to capture it, or tap ' +
        'another hand tile.';
    }
  } else if (b.step === 'second') {
    t = 'Tap a highlighted display tile to capture it with the ' +
      'second-chance tile.';
  } else if (b.step === 'rainbow' || b.step === 'rainbow_move') {
    t = '🌈 Tap a highlighted cell in your panorama to place ' +
      'the Rainbow there. Rainbows connect sections and fire ' +
      'paths but score nothing.';
  } else if (b.step === 'spirit') {
    t = SO_.selSpirit
      ? '✨ Tap a highlighted ✨ in your panorama — the Spirit ' +
        'sits in the middle of that square.'
      : '✨ You completed a 2×2 square — you meet a Spirit (one ' +
        'per turn). ' + ((b.spirit_faceup || []).length
          ? 'Tap a face-up Spirit below, or the face-down pile ' +
            'to draw 2 and meet 1.'
          : 'Tap the face-down Spirit pile below to draw 2 and ' +
            'meet 1; the other stays face up.');
  } else if (b.step === 'spirit_pick') {
    t = SO_.selSpirit
      ? '✨ Tap a highlighted ✨ in your panorama — the Spirit ' +
        'sits in the middle of that square.'
      : '✨ Tap one of the drawn Spirits below to meet it; the ' +
        'other stays face up.';
  } else if (b.step === 'deer') {
    t = '🦌 Tap a hand tile to add it to your panorama. You ' +
      'draw 2 tiles at the end of your turn.';
  } else if (b.step === 'beetle') {
    t = '🪲 Tap a highlighted display tile to add it to your ' +
      'panorama.';
  } else if (b.step === 'viper') {
    t = '🐍 Tap an isolated Land tile in your opponent\'s ' +
      'panorama to take it into yours.';
  } else if (b.step === 'fox') {
    t = '🦊 Your opponent reveals their hand — tap the tile ' +
      'they must play on their next turn.';
  } else if (b.step === 'evil_place') {
    t = '👹 Tap a highlighted cell in your opponent\'s ' +
      'panorama — the Evil Spirit blocks it until they meet ' +
      'a new Spirit and send it back.';
  } else if (b.step === 'evil_cover') {
    t = '👹 The Evil Spirit covers one of their Spirits — ' +
      'tap the Spirit it should cover (it will earn nothing).';
  }
  return t ? `<p class="so-hint">${t}</p>` : '';
}

function soRender(force) {
  const b = SO_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + SO_.selHand + '|' +
    JSON.stringify(SO_.selSpirit) + '|' + SO_.replaying;
  if (!force && sig === SO_.sig) return;
  SO_.sig = sig;
  // Diff against the previous board: only newly appeared tiles and
  // Spirits animate. First render and selection-only re-renders
  // (same board) animate nothing.
  const snap = soSnapshot(b);
  if (SO_.prev) {
    SO_.fresh = {second: snap.second !== SO_.prev.second
      ? snap.second : null};
    ['placed', 'spirits', 'display', 'hand', 'faceup', 'drawn']
      .forEach(k => {
        SO_.fresh[k] = new Set([...snap[k]].filter(
          x => !SO_.prev[k].has(x)));
      });
  } else SO_.fresh = null;
  SO_.prev = snap;
  const actorP = b.players[b.actor] || {};
  const actor = actorP.name || '';
  const npcName = actorP.npc ? actor : 'NPC';
  // Whose turn it is rides on the page title, saving a banner row;
  // the board top is only for the game-end result.
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🏔️ Solstis' + (SO_.replaying
    ? ` — 🤖 ${npcName} is playing… tap to skip`
    : b.phase === 'play'
    ? (soCanAct(b) ? ' — ▶️ your turn' : ` — ⏳ ${actor} to move`) : '');
  document.getElementById('soTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="so-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(' & ')) + ' wins!</b>' +
        (b.scores || []).map((sc, i) =>
          `<div class="so-end-line">${escapeHtml(b.players[i].name)}: ` +
          `${sc.total} ⭐ · 🏔️ ${sc.biggest} · 🔥 ${sc.fires} · ` +
          `✨ ${sc.spirits}` +
          `${sc.fireflies ? ` · <span class="so-firefly-icon"></span> ${sc.firefly_points}` : ''}` +
          '</div>').join('') + '</div>'
      : '';
  document.getElementById('soMain').innerHTML = soHint(b) + soBoard(b);
  const order = (b.players || []).map((p, i) => i);
  if (b.is_player && order.length === 2) order.sort((x, y) =>
    (x === b.me ? -1 : 1) - (y === b.me ? -1 : 1));
  document.getElementById('soPlayers').innerHTML =
    order.map(i => soPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/2 players). Capture display tiles by matching row colour or ' +
      'column number, rebuild the mountain, meet Spirits on 2×2 ' +
      'squares and light the peak fires.</p>' +
      '<p><span class="so-firefly-icon"></span> Firefly expansion: <b>' + (b.firefly ? 'on' : 'off') +
      '</b> · <span class="so-evil-icon"></span> Evil Spirit: <b>' +
      (b.evil_spirit ? 'on' : 'off') +
      '</b> — toggle below before starting.</p>';
  } else if (SO_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.phase === 'play' && !b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (b.phase === 'play' && !soCanAct(b)) {
    html = '<p>Waiting for the other explorer…</p>';
  }
  document.getElementById('soActions').innerHTML = html;
  const log = document.getElementById('soLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('soJoin'); else hide('soJoin');
  if (lobby && b.is_player && (b.players || []).length < 2) show('soNpc');
  else hide('soNpc');
  if (lobby && b.is_player) show('soStart'); else hide('soStart');
  const ff = document.getElementById('soFirefly');
  const ev = document.getElementById('soEvil');
  if (ff) {
    ff.innerHTML = '<span class="so-firefly-icon"></span> Fireflies: ' +
      (b.firefly ? 'on' : 'off');
    if (lobby && b.is_player) show('soFirefly');
    else hide('soFirefly');
  }
  if (ev) {
    ev.innerHTML = '<span class="so-evil-icon"></span> Evil Spirit: ' +
      (b.evil_spirit ? 'on' : 'off');
    if (lobby && b.is_player) show('soEvil'); else hide('soEvil');
  }
  if (b.phase === 'game_end' && !SO_.replaying) show('soRematch');
  else hide('soRematch');
  if (lobby) {
    show('soHowTo'); show('soHowToFirefly');
  } else {
    hide('soHowTo'); hide('soHowToFirefly');
  }
  // FB-0297: Firefly rulebook stays available for the whole game,
  // not only in the lobby.
  show('soFireflyRulebook');
}

// Fly a clone of `el` to `dest` (a DOMRect-like) so a capture is
// seen travelling into the panorama instead of teleporting.
function soFly(el, dest) {
  if (!el || !dest) return;
  const src = el.getBoundingClientRect();
  if (!src.width) return;
  const clone = el.cloneNode(true);
  clone.removeAttribute('data-so-act');
  clone.removeAttribute('data-so-hand');
  clone.className = clone.className.replace(/so-(selected|target|clickable|anim-\w+)/g, '') + ' so-fly';
  clone.style.cssText += ';position:fixed;left:' + src.left + 'px;top:' +
    src.top + 'px;width:' + src.width + 'px;height:' + src.height +
    'px;margin:0;z-index:9998;pointer-events:none;' +
    'transform-origin:top left;transition:transform .55s ' +
    'cubic-bezier(.3,.7,.3,1),opacity .55s;box-shadow:0 8px 20px #000a';
  document.body.appendChild(clone);
  requestAnimationFrame(() => {
    clone.style.transform = 'translate(' + (dest.left - src.left) +
      'px,' + (dest.top - src.top) + 'px) scale(' +
      (dest.width / src.width) + ',' + (dest.height / src.height) + ')';
  });
  setTimeout(() => clone.remove(), 620);
}
function soCellRect(tile) {
  const b = SO_.board;
  const pano = document.querySelector(
    `[data-so-pano="${b ? b.me : 0}"]`);
  if (!pano || !tile) return null;
  const r = pano.getBoundingClientRect();
  const w = r.width / 10, h = r.height / 6;
  return {left: r.left + tile.c * w, top: r.top + tile.r * h,
    width: w, height: h};
}
// Animate the tiles involved in `choice`, then send the move.
function soAnimatedMove(choice, clickedEl) {
  const b = SO_.board;
  if (SO_.animating || SO_.pending || SO_.replaying) return;
  const flights = [];
  const handEl = j => document.querySelector(`[data-so-hand="${j}"]`);
  const dispEl = d => document.querySelectorAll(
    '.so-display .so-stack')[d];
  const dispTileEl = d => {
    const s = dispEl(d);
    return s ? s.querySelector('.so-tile:not(.so-under)') : null;
  };
  const myHand = (b && b.players[b.me] || {}).hand || [];
  let m;
  if ((m = choice.match(/^capture(\d+)_(\d+)$/))) {
    flights.push([handEl(m[1]), soCellRect(myHand[m[1]])]);
    flights.push([dispTileEl(m[2]),
      soCellRect((b.display[m[2]] || {}).tile)]);
  } else if ((m = choice.match(/^play(\d+)$/))) {
    const ghost = document.querySelector('.so-ghost');
    flights.push([handEl(m[1]),
      ghost ? ghost.getBoundingClientRect() : null]);
  } else if ((m = choice.match(/^second_capture(\d+)$/))) {
    flights.push([document.querySelector('[data-so-second]'),
      soCellRect(b.second_tile)]);
    flights.push([dispTileEl(m[1]),
      soCellRect((b.display[m[1]] || {}).tile)]);
  } else if ((m = choice.match(/^deer(\d+)$/))) {
    flights.push([handEl(m[1]), soCellRect(myHand[m[1]])]);
  } else if ((m = choice.match(/^beetle(\d+)$/))) {
    flights.push([dispTileEl(m[1]),
      soCellRect((b.display[m[1]] || {}).tile)]);
  } else if ((m = choice.match(/^rainbow(\d+)_(\d+)$/))) {
    flights.push([document.querySelector('[data-so-rainbow-supply]'),
      soCellRect({r: +m[1], c: +m[2]})]);
  } else if ((m = choice.match(/^spirit_(?:faceup|pick)\d+_(\d+)_(\d+)$/))) {
    const pano = document.querySelector(`[data-so-pano="${b.me}"]`);
    if (pano && clickedEl) {
      const r = pano.getBoundingClientRect();
      flights.push([clickedEl, {
        left: r.left + (+m[2] + 0.6) * r.width / 10,
        top: r.top + (+m[1] + 0.55) * r.height / 6,
        width: r.width * 0.085, height: r.width * 0.085 * 200 / 116}]);
    }
  }
  const real = flights.filter(f => f[0] && f[1]);
  if (!real.length) { soMove('act', {choice: choice}); return; }
  SO_.animating = true;
  real.forEach(f => soFly(f[0], f[1]));
  setTimeout(() => {
    SO_.animating = false;
    soMove('act', {choice: choice});
  }, 580);
}

async function soMove(action, extra) {
  if (SO_.demo) return; // demo board is read-only
  if (SO_.pending || SO_.replaying) return; // locked while NPC ticks
  SO_.pending = true;
  const body = Object.assign({chat_id: SO_.chat_id, action: action,
    init_data: SO_.init}, extra || {});
  let r;
  try {
    r = await soApi('/api/solstis/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { SO_.pending = false; soLog('⛔ move failed'); return; }
  SO_.pending = false;
  if (r.error) soLog('⛔ ' + r.error);
  SO_.selHand = null;
  SO_.selSpirit = null;
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    soReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { SO_.board = r.game || r.board; soRender(); }
  else soRefresh();
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; SO_.replaying locks input and suppresses the poll.
// The board log is part of each frame, so it narrates as it ticks,
// and the fresh-tile diff animates each placement as it lands.
function soReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { SO_.board = b; },
    render: soRender,
    maxTotalMs: SO_REPLAY_MAX_MS,
    onStart: () => { SO_.replaying = true; SO_.selHand = null;
      SO_.selSpirit = null; },
    onDone: () => { SO_.replaying = false; }});
}
async function soRefresh() {
  if (!SO_.chat_id || SO_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(SO_.chat_id) +
    '&init_data=' + encodeURIComponent(SO_.init);
  let r;
  try { r = await soApi('/api/solstis/game' + q); }
  catch (e) { soLoadError(); return; }
  if (r.game) {
    SO_.board = r.game;
    try { soRender(); } catch (e) { soLoadError(); }
  } else soLoadError();
}
function soSchedule() {
  if (SO_.retry) clearTimeout(SO_.retry);
  SO_.retry = setTimeout(soLoad, window.retryMs(SO_));
}
// FB-0355: never leave a blank panel (Annalisa's photo: title and an
// empty bar, nothing else). Any load failure shows a message and
// retries, instead of an empty Mini App -- same hardening Shallow
// Sea got in FB-0352, which Solstis never received.
function soLoadError() {
  if (!SO_.board) {
    document.getElementById('soTurn').textContent =
      '🏔️ Solstis — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  soSchedule();
}
async function soSelect(chat_id) {
  if (!chat_id) return;
  SO_.chat_id = chat_id;
  if (SO_.timer) clearInterval(SO_.timer);
  SO_.timer = setInterval(soRefresh, 3000);
  await soRefresh();
}
// 2026-12-24: mygames/game/create already return the full board, so
// rendering it directly saves the second sequential round trip
// soSelect used to make on every open (~130 ms at 100 ms latency).
function soSelectBoard(board) {
  if (!board) { soLoadError(); return; }
  SO_.chat_id = board.chat_id;
  if (SO_.timer) clearInterval(SO_.timer);
  if (!SO_.demo) SO_.timer = setInterval(soRefresh, 3000);
  SO_.board = board;
  window.__boardAt = performance.now();
  try { soRender(); } catch (e) { soLoadError(); }
}
async function soLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('solstis') &&
      document.getElementById('solstis').classList.contains('hidden'))
    return;
  // FB-0355: show our own panel even if a stale cached flip7.js
  // router is what loaded, and say we are loading straight away --
  // a slow or hanging first request used to leave the empty bar
  // from Annalisa's photo, with no hint anything was happening.
  document.getElementById('solstis').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'solstis'; } catch (e) {}
  if (new URLSearchParams(location.search).get('demo') === '1') {
    // Demo board (no Telegram signature): seeded dummy game from
    // /api/solstis/demo, read-only, for load-time checks in a plain
    // browser.  Real games still need signed initData below.
    SO_.demo = true;
    document.getElementById('soTurn').textContent =
      '🏔️ Solstis demo — ⏳ caricamento…';
    try {
      const r = await soApi('/api/solstis/demo');
      if (r.game) { soSelectBoard(r.game); return; }
    } catch (e) { /* fall through to retry */ }
    soLoadError();
    return;
  }
  if (!tg.id) {
    document.getElementById('soTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  SO_.init = tg.init;
  if (!SO_.board) {
    document.getElementById('soTurn').textContent =
      '🏔️ Solstis — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = soChatId(tg.start) || soChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || soChatId(tg.chat_instance);
  // FB-0355: a failed mygames call must not blank the panel --
  // fall through to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await soApi('/api/solstis/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) soSelectBoard(pick);
    else if (pref) {
      const spec = await soApi('/api/solstis/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok && spec.game) soSelectBoard(spec.game);
      else {
        const cr = await soApi('/api/solstis/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) soSelectBoard(cr.game);
        else soLoadError();
      }
    } else document.getElementById('soTurn').textContent =
      'Send /solstis in a chat to start.';
  } catch (e) { soLoadError(); }
}
function soSpiritTap(kind, i, el) {
  const b = SO_.board;
  if (!b || !soCanAct(b)) return;
  const squares = b.new_squares || [];
  const prefix = kind === 'faceup' ? `spirit_faceup${i}` : `spirit_pick${i}`;
  if (squares.length === 1) {
    soAnimatedMove(`${prefix}_${squares[0][0]}_${squares[0][1]}`, el);
  } else {
    SO_.selSpirit = {prefix: prefix};
    soRender(true);
  }
}
function soWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('soJoin', () => soMove('join'));
  on('soNpc', () => soMove('join_npc'));
  on('soStart', () => soMove('start'));
  on('soFirefly', () => soMove('firefly'));
  on('soEvil', () => soMove('evil'));
  on('soRematch', () => soMove('rematch'));
  const soOpen = url => () => {
    try {
      if (window.Telegram && Telegram.WebApp &&
          Telegram.WebApp.openLink)
        Telegram.WebApp.openLink(url);
      else window.open(url, '_blank');
    } catch (e) { window.open(url, '_blank'); }
  };
  on('soHowTo', soOpen(SO_HOW_TO_PLAY_URL));
  on('soHowToFirefly', soOpen(SO_HOW_TO_PLAY_FIREFLY_URL));
  on('soFireflyRulebook', soOpen(SO_FIREFLY_RULEBOOK_URL));
  ['soMain', 'soPlayers', 'soActions'].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener('click', ev => {
      const square = ev.target.closest('[data-so-square]');
      if (square && SO_.selSpirit) {
        const kind = SO_.selSpirit.prefix.replace('spirit_', '');
        soAnimatedMove(SO_.selSpirit.prefix + '_' +
          square.dataset.soSquare,
          document.querySelector(`[data-so-spirit="${kind}"]`));
        return;
      }
      const spirit = ev.target.closest('[data-so-spirit]');
      if (spirit) {
        const m = spirit.dataset.soSpirit.match(/^(faceup|pick)(\d+)$/);
        const tile = spirit.classList.contains('so-spirit')
          ? spirit : spirit.querySelector('.so-spirit') || spirit;
        if (m) soSpiritTap(m[1], parseInt(m[2], 10), tile);
        return;
      }
      const hand = ev.target.closest('[data-so-hand]');
      if (hand) {
        const j = parseInt(hand.dataset.soHand, 10);
        const b = SO_.board;
        if (b && b.step === 'deer') {
          soAnimatedMove('deer' + j, hand);
        } else {
          SO_.selHand = SO_.selHand === j ? null : j;
          soRender(true);
        }
        return;
      }
      const target = ev.target.closest('[data-so-act]');
      if (target) soAnimatedMove(target.dataset.soAct, target);
    });
  });
}
soWire();
soLoad();
