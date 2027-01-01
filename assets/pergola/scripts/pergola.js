// Pergola Mini App (FB-0366).  Prefix pg.
// Board is the UI: tap a tool, a plant spot, a lily, a leaf pile
// or a cascade stone where it maps to a pending option; the
// actions bar carries only the unmapped choices (lanterns,
// honey pots, lavender bonus, flutter done...).
const PG_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null, snapMem: {}};
const PG_REPLAY_MAX_MS = 12000;
const PG_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=mX-nqcoE4m4';
const PG_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/' +
  'assets/pergola/rulebook.pdf';
// Literal sheet paths: web_assets only serves referenced assets.
const PG_SHEETS = [
  '/assets/pergola/images/pergola-tools.webp',
  '/assets/pergola/images/pergola-leaves.webp',
  '/assets/pergola/images/pergola-insects.webp',
  '/assets/pergola/images/pergola-hollyhocks.webp',
  '/assets/pergola/images/pergola-magnolias.webp',
  '/assets/pergola/images/pergola-buttercups.webp',
  '/assets/pergola/images/pergola-lanterns.webp',
  '/assets/pergola/images/pergola-honeypots.webp',
  '/assets/pergola/images/pergola-pond.webp',
  '/assets/pergola/images/pergola-actions.webp',
  '/assets/pergola/images/pergola-dragonflies-large.webp',
  '/assets/pergola/images/pergola-dragonflies-medium.webp',
  '/assets/pergola/images/pergola-dragonflies-small.webp',
  '/assets/pergola/images/pergola-lavender-leaf.webp',
  '/assets/pergola/images/pergola-lavender-flower.webp',
  '/assets/pergola/images/pergola-frogs.webp',
  '/assets/pergola/images/pergola-birdhouses.webp',
  '/assets/pergola/images/pergola-board.webp',
  '/assets/pergola/images/pergola-bg.webp',
  '/assets/pergola/images/pergola-score-help.webp',
  '/assets/pergola/images/pergola-waterdrop.webp',
  '/assets/pergola/images/pergola-leaf-board.webp',
  '/assets/pergola/images/cover.jpg'];
// BGA sprite grids (release pergola/261023-0759, CSS measured):
// tools 16x4, leaves 5x6, insects 3x1 (bee/butterfly/ladybug),
// hollyhocks 3x1 (blue/red/yellow), buttercups 2x1 (small/large),
// lanterns 4x2 (blue/pink/magenta/orange), honeypots 4x2
// (lantern/ladybug/butterfly/leaves), dragonflies 4x1
// (buttercup/magnolia/hollyhock/lavender).
const PG_ACTION_LABEL = {flutter: '🦋 Flutter', bird: '🐦 Bird flight',
  water: '💧 Water drip', frog: '🐸 Frog jump'};
const PG_INSECT_CELL = {bee: 0, butterfly: 1, ladybug: 2};
const PG_INSECT_EMOJI = {bee: '🐝', butterfly: '🦋', ladybug: '🐞'};
const PG_HOLLY_CELL = {blue: 0, red: 1, yellow: 2};
const PG_LANTERN_CELL = {blue: 0, pink: 1, magenta: 2, orange: 3};
const PG_HONEY_CELL = {lantern: 0, ladybug: 1, butterfly: 2, leaves: 3};
const PG_DRAGONFLY_CELL = {buttercup: 0, magnolia: 1, hollyhock: 2,
  lavender_leaf: 3};
const PG_LILY_POS = {1: [23, 25], 2: [54, 21], 3: [81, 34],
  4: [69, 65], 5: [38, 81], 6: [23, 55], 7: [49, 47]};
const PG_LILY_KIND = {1: 'hollyhock', 2: 'ladybug', 3: 'magnolia',
  4: 'butterfly', 5: 'buttercup', 6: 'bee', 7: 'lavender_leaf'};
const PG_STONE_POS = {1: [65, 149], 2: [109, 160], 3: [172, 129],
  4: [24, 222], 5: [82, 217], 6: [179, 195], 7: [126, 253],
  8: [209, 246], 9: [15, 283], 10: [155, 297], 11: [210, 288],
  12: [6, 357], 13: [90, 343], 14: [135, 338], 15: [220, 360]};
const PG_STONE_INSECT = {1: 'butterfly', 2: 'butterfly', 3: 'bee',
  4: 'ladybug', 5: 'bee', 6: 'ladybug', 7: 'bee', 8: 'butterfly',
  9: 'bee', 10: 'ladybug', 11: 'ladybug', 12: 'butterfly',
  13: 'ladybug', 14: 'ladybug', 15: 'bee'};

function pgLog(s) {
  const e = document.getElementById('pgLog');
  if (e) e.textContent += s + '\n';
}
function pgApi(path, opts) { return window.apiJson(path, opts); }
function pgChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('pergola')) s = s.slice(7);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function pgOption(b, id) {
  return (b.pending_options || [])
    .find(o => o.id === id && o.enabled !== false);
}
function pgCanAct(b) {
  if (PG_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.actor !== null && b.actor !== undefined && b.actor === b.me;
}
function pgSprite(url, col, row, cols, rows) {
  return `background-image:url(${url});background-repeat:no-repeat;` +
    `background-size:${cols * 100}% ${rows * 100}%;` +
    `background-position:${cols > 1 ? (col / (cols - 1) * 100)
      .toFixed(2) : 0}% ` +
    `${rows > 1 ? (row / (rows - 1) * 100).toFixed(2) : 0}%`;
}
function pgActAttr(act) {
  return act ? ' pg-clickable" data-pg-act="' + escapeHtml(act) : '';
}
// Which option does tapping this garden spot mean?
function pgSpotAct(b, spot, insect) {
  if (!pgCanAct(b)) return '';
  if (pgOption(b, 'place:' + spot)) return 'place:' + spot;
  if (pgOption(b, 'flutter:dst:' + spot)) return 'flutter:dst:' + spot;
  const src = 'flutter:src:' + insect + ':' + spot;
  if (pgOption(b, src)) return src;
  return '';
}
function pgInsect(insect, cls) {
  return `<span class="pg-insect ${cls || ''}" style="` +
    pgSprite('/assets/pergola/images/pergola-insects.webp',
      PG_INSECT_CELL[insect], 0, 3, 1) + '"></span>';
}

function pgSlots(b) {
  const slots = (b.slots || []).map((tool, i) => {
    const action = PG_ACTION_LABEL[(b.actions || [])[i]] || '';
    if (!tool)
      return `<div class="pg-slot pg-slot-empty">` +
        `<div class="pg-tool"></div>` +
        `<div class="pg-actionlab">${action}</div></div>`;
    const act = pgCanAct(b) && pgOption(b, 'tool:' + i)
      ? 'tool:' + i : '';
    const col = tool.cell % 16, row = Math.floor(tool.cell / 16);
    return `<div class="pg-slot${pgActAttr(act)}" ` +
      `data-pg-fly="tool:${tool.cell}" ` +
      `title="${escapeHtml(tool.type)}: ` +
      `${escapeHtml((tool.comps || []).join(' + '))}">` +
      `<div class="pg-tool" style="` +
      pgSprite('/assets/pergola/images/pergola-tools.webp',
        col, row, 16, 4) + '"></div>' +
      `<div class="pg-actionlab">${action}</div></div>`;
  }).join('');
  return `<div class="pg-rowlab">🛠️ Pick a tool ` +
    `<span class="pg-dim">(${b.deck_count} in holder)</span></div>` +
    `<div class="pg-slots">${slots}</div>`;
}

function pgPond(b) {
  const lilies = [1, 2, 3, 4, 5, 6, 7].map(lily => {
    const kind = PG_LILY_KIND[lily];
    const act = pgCanAct(b) && pgOption(b, 'frog:' + lily)
      ? 'frog:' + lily : '';
    let inner = '';
    const stack = (b.pond || {})[String(lily)] || [];
    if (stack.length) {
      const size = stack[0];
      inner += `<span class="pg-dragonfly" style="` +
        pgSprite('/assets/pergola/images/pergola-dragonflies-' +
          size + '.webp', PG_DRAGONFLY_CELL[kind], 0, 4, 1) +
        `" title="${size} dragonfly — needs ≥4 ${kind}"></span>` +
        `<span class="pg-stackn">×${stack.length}</span>`;
    } else if (PG_INSECT_EMOJI[kind]) {
      inner += `<span class="pg-lilyinsect">` +
        `${PG_INSECT_EMOJI[kind]}</span>`;
    }
    const frogs = (b.players || [])
      .map((p, i) => p.frog === lily
        ? `<span class="pg-frog" title="${escapeHtml(p.name)}">🐸` +
          `${escapeHtml((p.name || '?')[0])}</span>` : '')
      .join('');
    return `<div class="pg-lily${pgActAttr(act)}" ` +
      `style="left:${PG_LILY_POS[lily][0]}%;top:${PG_LILY_POS[lily][1]}%">` +
      inner + frogs + '</div>';
  }).join('');
  const piles = (b.leaf_piles || []).map((pile, i) => {
    const act = pgCanAct(b) && pgOption(b, 'leaf:' + i)
      ? 'leaf:' + i : '';
    if (!pile.top)
      return `<div class="pg-leafpile pg-dim">🍂 empty</div>`;
    const leaf = pile.top;
    return `<div class="pg-leafpile${pgActAttr(act)}" ` +
      `data-pg-fly="leaf:${i}:${leaf.color}:${leaf.insect}" ` +
      `title="${leaf.color} leaf → ${leaf.insect}` +
      `${leaf.flutter ? ' + flutter' : ''} (${pile.count} in pile)">` +
      `<div class="pg-leaf" style="` +
      pgSprite('/assets/pergola/images/pergola-leaves.webp',
        leaf.cell[0], leaf.cell[1], 5, 6) + '"></div>' +
      `<div class="pg-dim">×${pile.count}</div></div>`;
  }).join('');
  return `<div class="pg-pondwrap">` +
    `<div class="pg-pond">${lilies}</div>` +
    `<div class="pg-leaves"><div class="pg-rowlab">🐦 Leaf piles</div>` +
    piles + '</div></div>';
}

function pgGarden(b, p, pi, big) {
  const isActor = b.actor === pi;
  const spotAct = (spot, insect) => isActor ? pgSpotAct(b, spot, insect)
    : '';
  // Hollyhock columns, tallest first visually (column-reverse in CSS).
  const holly = ['blue', 'red', 'yellow'].map(color => {
    const col = (p.hollyhock || {})[color] || [];
    const flowers = col.map((taken, i) => {
      const spot = `holly:${color}:${i}`;
      const act = spotAct(spot, 'butterfly');
      return `<div class="pg-flower${pgActAttr(act)}" ` +
        `data-pg-fly="holly:${pi}:${color}:${i}" ` +
        `title="${color} hollyhock level ${i + 1}" style="` +
        pgSprite('/assets/pergola/images/pergola-hollyhocks.webp',
          PG_HOLLY_CELL[color], 0, 3, 1) + '">' +
        (taken ? pgInsect('butterfly', 'pg-onplant') : '') + '</div>';
    }).join('');
    return `<div class="pg-column"><div class="pg-colstack">${flowers}` +
      `</div><div class="pg-dim">${color} ${col.length}</div></div>`;
  }).join('');
  // Magnolia tree by level + bud ghosts.
  const maxLevel = Math.max(1, ...(p.magnolia || [])
    .map(m => m.level), ...(p.buds || []));
  let magRows = '';
  for (let level = maxLevel; level >= 1; level--) {
    const nodes = (p.magnolia || []).map((m, i) => ({m, i}))
      .filter(x => x.m.level === level).map(({m, i}) => {
        const act = spotAct('mag:' + i, 'ladybug');
        const style = m.type === 'double'
          ? 'background-image:url(/assets/pergola/images/' +
            'pergola-magnolias.webp);background-repeat:no-repeat;' +
            'background-size:200% 100%;background-position:50% 0'
          : pgSprite('/assets/pergola/images/pergola-magnolias.webp',
              0, 0, 4, 1);
        return `<div class="pg-mag pg-mag-${m.type}${pgActAttr(act)}" ` +
          `data-pg-fly="mag:${pi}:${i}" ` +
          `title="magnolia level ${level} (${m.type})" ` +
          `style="${style}">` +
          (m.ladybug ? pgInsect('ladybug', 'pg-onplant') : '') +
          '</div>';
      }).join('');
    const buds = isActor && pgCanAct(b)
      ? (p.buds || []).filter(lv => lv === level).length : 0;
    const budAct = isActor && pgOption(b, 'bud:' + level)
      ? 'bud:' + level : '';
    const ghosts = budAct
      ? `<div class="pg-bud${pgActAttr(budAct)}" ` +
        `title="Grow the magnolia here (level ${level})">🌸?</div>`
      : '';
    magRows += `<div class="pg-magrow"><span class="pg-dim">L${level}` +
      `</span>${nodes}${ghosts}` +
      (buds && !budAct ? `<span class="pg-dim">·${buds} bud</span>` : '') +
      '</div>';
  }
  const cups = (p.buttercups || []).map((cup, i) => {
    const act = spotAct('cup:' + i, 'bee');
    return `<div class="pg-cup${pgActAttr(act)}" ` +
      `data-pg-fly="cup:${pi}:${i}" ` +
      `title="${cup.size} buttercup, ${cup.bees} bees" style="` +
      pgSprite('/assets/pergola/images/pergola-buttercups.webp',
        cup.size === 'small' ? 0 : 1, 0, 2, 1) + '">' +
      '🐝'.repeat(cup.bees) + '</div>';
  }).join('');
  const pairs = (p.lavender_pairs || []).map((pair, i) => {
    const act = spotAct('lav:' + i, 'bee');
    const bonus = pair.bonus === 'flower'
      ? `<span class="pg-lavflower" style="background-image:` +
        `url(/assets/pergola/images/pergola-lavender-flower.webp)">` +
        `${'🐝'.repeat(pair.bees)}</span>`
      : pair.bonus === 'dragonfly'
        ? `<span class="pg-smalldragon" style="background-image:` +
          `url(/assets/pergola/images/pergola-dragonflies-small.webp)">` +
          `</span>`
        : '<span class="pg-dim">?</span>';
    return `<span class="pg-pair${pgActAttr(act)}" ` +
      `data-pg-fly="lav:${pi}:${i}" title="lavender pair">` +
      `<span class="pg-lavleaf"></span>${bonus}` +
      `<span class="pg-lavleaf pg-flip"></span></span>`;
  }).join('');
  const unpaired = (p.lavender_leaves || 0) % 2
    ? '<span class="pg-pair"><span class="pg-lavleaf"></span></span>'
    : '';
  const flying = Object.keys(PG_INSECT_EMOJI).map(ins => {
    const n = (p.flying || {})[ins] || 0;
    if (!n) return '';
    const act = isActor ? pgSpotAct(b, 'flying', ins) : '';
    // place:flying is a button choice; flutter source taps here.
    const srcAct = act && act.startsWith('flutter:src:') ? act : '';
    return `<span class="pg-chip${pgActAttr(srcAct)}">` +
      `${PG_INSECT_EMOJI[ins]} flying ×${n}</span>`;
  }).join('');
  const lanterns = (p.lanterns || []).map((l, i) =>
    `<span class="pg-lantern${l.used ? ' pg-used' : ''}" ` +
    `data-pg-fly="lantern:${pi}:${i}" ` +
    `title="${l.type} lantern${l.used ? ' (used)' : ''}" style="` +
    pgSprite('/assets/pergola/images/pergola-lanterns.webp',
      PG_LANTERN_CELL[l.type], l.used ? 1 : 0, 4, 2) + '"></span>')
    .join('');
  const honey = ['lantern', 'ladybug', 'butterfly', 'leaves']
    .map(type => {
      const filled = (p.honey || []).includes(type);
      return `<span class="pg-honey${filled ? '' : ' pg-unfilled'}" ` +
        `title="honey pot: ${type}${filled ? ' (filled)' : ''}" style="` +
        pgSprite('/assets/pergola/images/pergola-honeypots.webp',
          PG_HONEY_CELL[type], filled ? 1 : 0, 4, 2) + '"></span>';
    }).join('');
  const leaves = (p.leaves || []).map(color =>
    `<span class="pg-leafchip pg-leaf-${color}" ` +
    `title="${color} leaf">🍃</span>`).join('');
  const dragonflies = (p.dragonflies || []).map(size =>
    `<span class="pg-chip" title="${size} dragonfly">🪽 ${size}</span>`)
    .join('');
  const score = (p.score || {}).total || 0;
  const head = `<div class="pg-gardenhead">${isActor ? '▶️ ' : ''}` +
    `<b>${escapeHtml(p.name)}</b> · ${score} pts · ` +
    `🛠️ ${p.tools}/15</div>`;
  if (!big) {
    const ins = p.insects || {};
    return `<div class="pg-garden pg-garden-small">${head}` +
      `<div class="pg-dim">🌺 ${['blue', 'red', 'yellow']
        .map(c => (p.hollyhock[c] || []).length).join('/')} · ` +
      `🌸 ${(p.magnolia || []).length} · ` +
      `🩷💙 ${(p.buttercups || []).length} · ` +
      `🌿 ${p.lavender_leaves} · 🦋${ins.butterfly || 0} ` +
      `🐞${ins.ladybug || 0} 🐝${ins.bee || 0} · ` +
      `🪽 ${(p.dragonflies || []).length} · ` +
      `🍯 ${(p.honey || []).length}</div></div>`;
  }
  return `<div class="pg-garden">${head}` +
    `<div class="pg-zones">` +
    `<div class="pg-zone"><div class="pg-rowlab">🌺 Hollyhocks</div>` +
    `<div class="pg-columns">${holly}</div></div>` +
    `<div class="pg-zone"><div class="pg-rowlab">🌸 Magnolia</div>` +
    `${magRows || '<div class="pg-dim">no magnolia yet</div>'}</div>` +
    `<div class="pg-zone"><div class="pg-rowlab">🩷💙 Buttercups</div>` +
    `<div class="pg-row">${cups || '<span class="pg-dim">none</span>'}` +
    `</div><div class="pg-rowlab">🌿 Lavender</div>` +
    `<div class="pg-row">${pairs}${unpaired}` +
    `${!(pairs || unpaired) ? '<span class="pg-dim">none</span>' : ''}` +
    `</div></div>` +
    `<div class="pg-zone"><div class="pg-rowlab">💧 Cascade</div>` +
    pgCascade(b, p, pi) + '</div></div>' +
    `<div class="pg-row">${flying}${lanterns}${honey}${leaves}` +
    `${dragonflies}</div></div>`;
}

function pgCascade(b, p, pi) {
  const isActor = b.actor === pi;
  const stones = Object.keys(PG_STONE_POS).map(key => {
    const stone = Number(key);
    const [x, y] = PG_STONE_POS[stone];
    let act = '';
    if (isActor && pgCanAct(b)) {
      for (const drop of [0, 1]) {
        const id = `water:${drop}:${stone}`;
        if (pgOption(b, id)) { act = id; break; }
      }
    }
    const drops = (p.drops || []).filter(d => d === stone).length;
    return `<div class="pg-stone${pgActAttr(act)}" ` +
      `style="left:${(x / 260 * 100).toFixed(1)}%;` +
      `top:${((y - 105) / 285 * 100).toFixed(1)}%" ` +
      `title="stone ${stone}: ${PG_STONE_INSECT[stone]}">` +
      `${PG_INSECT_EMOJI[PG_STONE_INSECT[stone]]}` +
      `${drops ? '<span class="pg-drop">💧</span>' : ''}</div>`;
  }).join('');
  let bonusAct = '';
  if (isActor && pgCanAct(b)) {
    for (const drop of [0, 1]) {
      const id = `water:${drop}:bonus`;
      if (pgOption(b, id)) { bonusAct = id; break; }
    }
  }
  const bottom = (p.drops || []).filter(d => d === 'bonus').length;
  const bonuses = (p.cascade_bonuses || []).join(', ');
  return `<div class="pg-cascade">${stones}` +
    `<div class="pg-stone pg-bonusstone${pgActAttr(bonusAct)}" ` +
    `style="left:50%;top:96%" title="cascade bottom: bonus">` +
    `🏁${bottom ? '💧'.repeat(bottom) : ''}</div></div>` +
    (bonuses ? `<div class="pg-dim">bonus: ${escapeHtml(bonuses)}</div>`
             : '');
}

// Options already tappable on the board (not repeated as buttons).
function pgMapped(id) {
  return /^(tool:\d|leaf:\d|frog:\d|water:\d|place:(holly|mag|cup|lav):|flutter:(src|dst):|bud:\d)/.test(id);
}
function pgActions(b) {
  if (b.phase === 'lobby' || b.phase === 'game_end') return '';
  if (PG_.replaying) return '<p>🤖 NPC is playing… tap to skip</p>';
  if (b.is_player === false)
    return '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  if (!pgCanAct(b)) return '<p>Waiting for the other gardeners.</p>';
  let html = '';  // hint lives once, in pgTurn
  (b.pending_options || []).filter(o => !pgMapped(o.id))
    .forEach(o => {
      html += `<button class="pg-actbtn" data-pg-act="${o.id}"` +
        (o.enabled === false ? ' disabled' : '') + '>' +
        escapeHtml(o.label) + '</button>';
    });
  return html;
}

function pgPieceKeys(b) {
  const keys = new Set();
  (b.players || []).forEach((p, pi) => {
    ['blue', 'red', 'yellow'].forEach(color =>
      (p.hollyhock[color] || []).forEach((_, i) =>
        keys.add(`holly:${pi}:${color}:${i}`)));
    (p.magnolia || []).forEach((_, i) => keys.add(`mag:${pi}:${i}`));
    (p.buttercups || []).forEach((_, i) => keys.add(`cup:${pi}:${i}`));
    (p.lavender_pairs || []).forEach((_, i) =>
      keys.add(`lav:${pi}:${i}`));
    (p.lanterns || []).forEach((_, i) =>
      keys.add(`lantern:${pi}:${i}`));
  });
  return keys;
}
function pgFlights(b, snaps) {
  const prev = PG_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const prevKeys = pgPieceKeys(prev);
  // Source: the tool that just left a slot, else any slot tool.
  const prevTools = (prev.slots || []).filter(Boolean)
    .map(t => 'tool:' + t.cell);
  const nowTools = new Set((b.slots || []).filter(Boolean)
    .map(t => 'tool:' + t.cell));
  const goneTool = prevTools.find(k => !nowTools.has(k));
  const sourceSnap = (goneTool && snaps[goneTool]) ||
    snaps[prevTools[0]];
  document.querySelectorAll('#pergola [data-pg-fly]').forEach(el => {
    const key = el.dataset.pgFly;
    if (key.startsWith('tool:') || key.startsWith('leaf:')) {
      if (!snaps[key]) el.classList.add('pg-pop');
      return;
    }
    if (prevKeys.has(key)) return;
    // New piece in a garden: fly it from the picked tool / pool.
    if (!sourceSnap || !FX.flyTo(el, sourceSnap))
      el.classList.add('pg-pop');
  });
}

function pgRender() {
  const b = PG_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + PG_.replaying;
  if (sig === PG_.sig) return;
  PG_.sig = sig;
  Object.assign(PG_.snapMem, FX.snap('[data-pg-fly]', 'data-pg-fly'));
  const flightSnaps = PG_.snapMem;
  const curP = (b.players || [])[b.actor] || {};
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🌿 Pergola' +
    (PG_.replaying
      ? ` — 🤖 ${curP.name || 'NPC'} is playing… tap to skip`
      : b.phase === 'game_end' || b.phase === 'lobby' ? ''
      : curP.name
      ? (pgCanAct(b) ? ' — ▶️ your move'
                     : ` — ⏳ ${curP.name} to move`)
      : '');
  const lobby = b.phase === 'lobby';
  const seats = renderTableControls('pg', b, PG_.replaying, 2);
  let endBanner = '';
  if (b.phase === 'game_end') {
    const order = (b.players || []).map((p, i) => i)
      .sort((x, y) => (b.players[y].score.total -
                       b.players[x].score.total));
    endBanner = '<div class="pg-end"><b>🏆 ' +
      order.map(i => `${escapeHtml(b.players[i].name)} ` +
        `${b.players[i].score.total}`).join(' · ') + '</b></div>';
  }
  document.getElementById('pgTurn').innerHTML =
    endBanner + seats + (lobby || b.phase === 'game_end' ? '' :
      `<div class="pg-round">${escapeHtml(b.hint || '')}</div>`);
  if (lobby) {
    document.getElementById('pgMain').innerHTML =
      '<div class="pg-cover"></div>';
  } else {
    const me = b.me || 0;
    const order = (b.players || []).map((p, i) => i)
      .sort((x, y) => (x === b.actor ? -1 : y === b.actor ? 1
                       : x === me ? -1 : y === me ? 1 : x - y));
    const gardens = order.map(i =>
      pgGarden(b, b.players[i], i, i === b.actor || i === me)).join('');
    document.getElementById('pgMain').innerHTML =
      pgSlots(b) + gardens + pgPond(b) +
      '<div class="pg-scorehelp"></div>';
  }
  document.getElementById('pgActions').innerHTML = pgActions(b);
  const log = document.getElementById('pgLog');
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
  if (b.phase === 'game_end' && !PG_.replaying) show('pgRematch');
  else hide('pgRematch');
  show('pgHowTo');
  show('pgRulebook');
  pgFlights(b, flightSnaps);
  PG_.prevBoard = b;
}
async function pgMove(action, extra) {
  if (PG_.pending || PG_.replaying) return;
  PG_.pending = true;
  const body = Object.assign({chat_id: PG_.chat_id,
    action: action, init_data: PG_.init}, extra || {});
  let r;
  try {
    r = await pgApi('/api/pergola/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) {
    PG_.pending = false;
    pgLog('⛔ move failed');
    return;
  }
  PG_.pending = false;
  if (r.error) pgLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    pgReplay(r.npc_replay, r.game);
    return;
  }
  if (r.game || r.board) {
    PG_.board = r.game || r.board;
    pgRender();
  } else pgRefresh();
}
function pgReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { PG_.board = b; },
    render: pgRender,
    maxTotalMs: PG_REPLAY_MAX_MS,
    onStart: () => { PG_.replaying = true; },
    onDone: () => { PG_.replaying = false; }});
}
async function pgRefresh() {
  if (!PG_.chat_id || PG_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(PG_.chat_id) +
    '&init_data=' + encodeURIComponent(PG_.init);
  let r;
  try {
    r = await pgApi('/api/pergola/game' + q);
  } catch (e) { pgLoadError(); return; }
  if (r.game) {
    PG_.board = r.game;
    try { pgRender(); } catch (e) { pgLoadError(); }
  } else pgLoadError();
}
function pgSchedule() {
  if (PG_.retry) clearTimeout(PG_.retry);
  PG_.retry = setTimeout(pgLoad, window.retryMs(PG_));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function pgLoadError() {
  if (!PG_.board) {
    document.getElementById('pgTurn').textContent =
      '🌿 Pergola — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  pgSchedule();
}
async function pgSelect(chat_id) {
  if (!chat_id) return;
  PG_.chat_id = chat_id;
  if (PG_.timer) clearInterval(PG_.timer);
  PG_.timer = setInterval(pgRefresh, 3000);
  await pgRefresh();
}
async function pgLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('pergola') &&
      document.getElementById('pergola').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern).
  document.getElementById('pergola').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'pergola'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('pgTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  PG_.init = tg.init;
  if (!PG_.board) {
    document.getElementById('pgTurn').textContent =
      '🌿 Pergola — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = pgChatId(tg.start) || pgChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || pgChatId(tg.chat_instance);
  let mine = [], mineFailed = false;
  try {
    const r = await pgApi('/api/pergola/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await pgSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await pgApi('/api/pergola/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await pgSelect(pref);
      else {
        const cr = await pgApi('/api/pergola/create',
          {method: 'POST',
           headers: {'Content-Type': 'application/json'},
           body: JSON.stringify({init_data: tg.init,
                                 chat_id: pref})});
        if (cr.game) await pgSelect(cr.game.chat_id || pref);
        else pgLoadError();
      }
    } else if (mineFailed) pgLoadError();
    else document.getElementById('pgTurn').textContent =
      'Send /pergola in a chat to start.';
  } catch (e) { pgLoadError(); }
}
function pgOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp &&
        Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function pgWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('pgJoin', () => pgMove('join'));
  on('pgNpc', () => pgMove('join_npc'));
  on('pgStart', () => pgMove('start'));
  on('pgRematch', () => pgMove('rematch'));
  on('pgHowTo', () => pgOpen(PG_HOW_TO_PLAY_URL));
  on('pgRulebook', () => pgOpen(PG_RULEBOOK_URL));
  ['pgMain', 'pgActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-pg-act]');
      if (!target || target.disabled) return;
      pgMove('act', {choice: target.dataset.pgAct});
    });
  });
}
pgWire();
pgLoad();
