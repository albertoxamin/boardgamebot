// Shallow Sea Mini App (FB-0351).  Prefix sh (checked against every
// other game script -- ss was Sea Salt and Paper, sh was free).
// Board is the UI: tap a Tile + Fish in the pools, tap the ghost
// space / bubble where they land, tap a glowing Tile to complete it
// (then tap the Fish that stays on a Coral).  Lobby toggles choose
// Game mode Normal/Family and Random/First Game setup.
const SH_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  selTile: null, selFish: null, selBubble: null, selComplete: null,
  rot: 0, lion: 0, prevSnap: null, anim: null};
const SH_REPLAY_MAX_MS = 9000;
const SH_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=hCP9PgfgWh0';
const SH_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/shallowsea/rulebook.pdf';
// BGA sprites (release 261218-1130, verified visually): coral
// front/back 10x8, sealife front/back 6x4, ecosystem cards 5x3
// (orange 1-7, blue 1-7, lionfish), meeples 5x1 (red/yellow/green/
// purple fish + seashell).
const SH_IMG = {
  coralFront: '/assets/shallowsea/images/shallowsea-coral-front.webp',
  coralBack: '/assets/shallowsea/images/shallowsea-coral-back.webp',
  sealifeFront: '/assets/shallowsea/images/shallowsea-sealife-front.webp',
  sealifeBack: '/assets/shallowsea/images/shallowsea-sealife-back.webp',
  cards: '/assets/shallowsea/images/shallowsea-cards-front.webp',
  meeples: '/assets/shallowsea/images/shallowsea-meeples.webp',
  ocean: '/assets/shallowsea/images/shallowsea-ocean.webp',
};
const SH_FISH_POS = {red: 0, yellow: 1, green: 2, purple: 3};
const SH_FISH_EMOJI = {red: '🔴', yellow: '🟡', green: '🟢',
  purple: '🟣'};

function shLog(s) {
  const e = document.getElementById('shLog');
  if (e) e.textContent += s + '\n';
}
function shApi(path, opts) {
  // FB-0353: never hang on 'caricamento…' -- a request opened
  // during a deploy/tunnel restart can pend forever, and without
  // a timeout the retry in shLoadError never runs.  Abort after
  // 8s so the loader falls through / retries and recovers alone
  // (same pattern as Forest Shuffle, FB-0340).
  const ctl = window.AbortController ? new AbortController() : null;
  const timer = ctl ? setTimeout(() => ctl.abort(), 8000) : null;
  const o = Object.assign({}, opts || {},
    ctl ? {signal: ctl.signal} : {});
  return fetch(path, o).then(r => r.json())
    .finally(() => { if (timer) clearTimeout(timer); });
}
function shChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('shallowsea')) s = s.slice('shallowsea'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function shCanAct(b) {
  if (SH_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return (b.phase === 'draft' || b.phase === 'play')
    && b.actor !== null && b.actor === b.me;
}
function shTileStyle(tile) {
  // Returns background CSS for a pool/board tile sprite cell.
  if (tile.kind === 'coral') {
    const col = tile.id % 10, row = Math.floor(tile.id / 10);
    return `background-image:url(${tile.done ? SH_IMG.coralBack
      : SH_IMG.coralFront});background-size:1000% 800%;` +
      `background-position:${col / 9 * 100}% ${row / 7 * 100}%`;
  }
  const col = tile.id % 6, row = Math.floor(tile.id / 6);
  return `background-image:url(${tile.done ? SH_IMG.sealifeBack
    : SH_IMG.sealifeFront});background-size:600% 400%;` +
    `background-position:${col / 5 * 100}% ${row / 3 * 100}%`;
}
function shTileLabel(b, tile) {
  if (tile.kind === 'coral') {
    const c = (b.corals || [])[tile.id] || {};
    const tabs = (c.tabs || []).map(t =>
      t ? SH_FISH_EMOJI[t] : '·').join('');
    return `${SH_FISH_EMOJI[c.color] || ''} Coral ${c.vp}VP [${tabs}]`;
  }
  const s = (b.sealife || [])[tile.id] || {};
  return `${s.code} ${s.name} (${s.vp}VP, partial ${s.partial}*)`;
}
function shFishHtml(color, cls, act) {
  const pos = SH_FISH_POS[color] / 4 * 100;
  return `<div class="sh-fish ${cls || ''}` +
    (act ? ' sh-clickable" data-sh-act="' + escapeHtml(act) : '') +
    `" style="background-image:url(${SH_IMG.meeples});` +
    `background-size:500% 100%;background-position:${pos}% 0"` +
    ` title="${color} Fish"></div>`;
}
function shSpaceXY(b, space) {
  // Aligned to the printed Ocean board art (rows 4/5/4/5/4).
  const [x, y] = b.spaces[space];
  return [12 + x * 9.0, 23 + y * 14.2];
}
function shBubbleXY(bx, by) {
  return [12 + bx * 9.0, 23 + by * 14.2];
}
function shLegalSpaces(b, p) {
  const occupied = new Set(Object.keys(p.tiles || {}).map(Number));
  if (!occupied.size) return b.spaces.map((_, i) => i);
  const out = new Set();
  occupied.forEach(s => {
    const [x, y] = b.spaces[s];
    [[1, -1], [1, 1], [-1, 1], [-1, -1], [2, 0], [-2, 0],
     [0, 2], [0, -2]].forEach(([dx, dy]) => {
      const i = b.spaces.findIndex(([sx, sy]) =>
        sx === x + dx && sy === y + dy);
      if (i >= 0 && !occupied.has(i)) out.add(i);
    });
  });
  return [...out];
}
function shLegalBubbles(b, p) {
  const out = new Set();
  Object.keys(p.tiles || {}).forEach(s => {
    const [x, y] = b.spaces[Number(s)];
    [[0, -1], [1, 0], [0, 1], [-1, 0]].forEach(([dx, dy]) => {
      const key = (x + dx) + ',' + (y + dy);
      if (!(p.fish || {})[key]) out.add(key);
    });
  });
  return [...out];
}

// Animation diff: snapshot the visible board and compare with the
// previous render, so only newly placed/completed/refilled elements
// animate -- never on initial load, in the lobby, or on a poll /
// selection re-render of an unchanged board.  NPC replay frames diff
// frame-to-frame, so each NPC step animates as it lands.
function shSnapshot(b) {
  const snap = {phase: b.phase, players: [], pools: {}};
  (b.players || []).forEach(p => {
    const tiles = {};
    Object.entries(p.tiles || {}).forEach(([s, t]) => {
      tiles[s] = t.kind + ':' + t.id + ':' + (t.done ? 1 : 0)
        + ':' + (t.fish || '');
    });
    snap.players.push({tiles: tiles, fish: Object.assign({},
      p.fish || {}), total: (p.breakdown || {}).total || 0,
      shells: p.shells || 0});
  });
  ['coral', 'sealife'].forEach(pool => {
    snap.pools[pool] = ((b.pools || {})[pool] || [])
      .map(t => t ? t.kind + ':' + t.id : '');
  });
  snap.pools.fish = ((b.pools || {}).fish || []).map(c => c || '');
  return snap;
}
function shAnimDiff(b) {
  const anim = {tiles: new Set(), done: new Set(),
    coralFish: new Set(), bubbles: new Set(), poolTiles: new Set(),
    poolFish: new Set(), pills: new Set(), shells: new Set()};
  const prev = SH_.prevSnap;
  const snap = shSnapshot(b);
  SH_.animSnap = snap;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby'
      || prev.players.length !== snap.players.length)
    return anim;
  snap.players.forEach((p, i) => {
    const q = prev.players[i];
    Object.entries(p.tiles).forEach(([s, v]) => {
      const key = i + ':' + s;
      if (!(s in q.tiles)) anim.tiles.add(key);
      else if (q.tiles[s].split(':')[2] === '0'
          && v.split(':')[2] === '1') anim.done.add(key);
      if (v.split(':')[3]
          && (!(s in q.tiles) || !q.tiles[s].split(':')[3]))
        anim.coralFish.add(key);
    });
    Object.entries(p.fish).forEach(([key, color]) => {
      if (q.fish[key] !== color) anim.bubbles.add(i + ':' + key);
    });
    if (p.total !== q.total) anim.pills.add(i);
    if (p.shells !== q.shells) anim.shells.add(i);
  });
  ['coral', 'sealife'].forEach(pool => {
    snap.pools[pool].forEach((v, idx) => {
      if (v && v !== (prev.pools[pool] || [])[idx])
        anim.poolTiles.add(pool + ':' + idx);
    });
  });
  snap.pools.fish.forEach((v, idx) => {
    if (v && v !== (prev.pools.fish || [])[idx])
      anim.poolFish.add(idx);
  });
  return anim;
}

function shPools(b) {
  if (b.phase === 'lobby' || b.phase === 'game_end') return '';
  const can = shCanAct(b);
  const refreshBtn = pool => {
    if (!can || b.step !== 'select') return '<span></span>';
    const cost = (b.refresh_costs || {})[pool];
    const blocked = pool === 'sealife' && (b.pools.sealife || [])
      .some(t => t && t.kind === 'coral');
    return `<button class="sh-refresh" data-sh-act="refresh_${pool}"` +
      (blocked ? ' disabled' : '') +
      ` title="Refresh ${pool} pool">🔄${cost === 0 ? ' free'
        : ' 1🐚'}</button>`;
  };
  let html = '<div class="sh-pools">';
  const row = (pool, cells) => {
    html += `<div class="sh-poolrow">${refreshBtn(pool)}` +
      cells.join('') + '</div>';
  };
  row('coral', (b.pools.coral || []).map((t, i) => t
    ? `<div class="sh-pooltile${SH_.anim.poolTiles.has('coral:' + i)
        ? ' sh-anim-pool' : ''}${can && b.step === 'select'
        ? ' sh-clickable' : ''}${SH_.selTile
        && SH_.selTile.pool === 'coral' && SH_.selTile.idx === i
        ? ' sh-selected' : ''}" style="${shTileStyle(t)}"` +
      (can && b.step === 'select'
        ? ` data-sh-act="seltile_coral_${i}"` : '') +
      ` title="${escapeHtml(shTileLabel(b, t))}"></div>`
    : '<div class="sh-pooltile sh-empty"></div>'));
  row('fish', (b.pools.fish || []).map((c, i) => c
    ? `<div class="sh-poolfish">${shFishHtml(c,
        (SH_.anim.poolFish.has(i) ? 'sh-anim-pool ' : '') +
        (can && b.step === 'select' ? 'sh-clickable' : '') +
        (SH_.selFish === i ? ' sh-selected' : ''),
        can && b.step === 'select' ? 'selfish_' + i : '')}</div>`
    : '<div class="sh-poolfish"></div>'));
  row('sealife', (b.pools.sealife || []).map((t, i) => t
    ? `<div class="sh-pooltile${SH_.anim.poolTiles.has('sealife:' + i)
        ? ' sh-anim-pool' : ''}${can && (b.step === 'select'
        || b.phase === 'draft') ? ' sh-clickable' : ''}${SH_.selTile
        && SH_.selTile.pool === 'sealife' && SH_.selTile.idx === i
        ? ' sh-selected' : ''}" style="${shTileStyle(t)}"` +
      (can && (b.step === 'select' || b.phase === 'draft')
        ? ` data-sh-act="seltile_sealife_${i}"` : '') +
      ` title="${escapeHtml(shTileLabel(b, t))}"></div>`
    : '<div class="sh-pooltile sh-empty"></div>'));
  html += '</div>';
  const eco = b.ecosystem || {};
  const cards = [];
  if (eco.orange) cards.push(['orange', eco.orange]);
  if (eco.blue) cards.push(['blue', eco.blue]);
  if (b.solo) cards.push(['lionfish',
    {num: 0, name: 'Lionfish (solo)',
     desc: 'Pay Seashell costs with Fish instead; -2 VP per Fish '
       + 'past the first two.'}]);
  if (cards.length) {
    html += '<div class="sh-eco">' + cards.map(([which, card]) => {
      const idx = which === 'orange' ? card.num - 1
        : which === 'blue' ? 7 + card.num - 1 : 14;
      const col = idx % 5, rowI = Math.floor(idx / 5);
      return `<div class="sh-ecocard" title="${escapeHtml(
        card.name + ': ' + card.desc)}" style="background-image:` +
        `url(${SH_IMG.cards});background-size:500% 300%;` +
        `background-position:${col / 4 * 100}% ${rowI / 2 * 100}%">` +
        `</div><div class="sh-ecotext"><b>${which === 'orange'
          ? '🟠' : which === 'blue' ? '🔵' : '🦁'} ${escapeHtml(
          card.name)}</b><br>${escapeHtml(card.desc)}</div>`;
    }).join('') + '</div>';
  }
  return html;
}

function shOcean(b, p, i) {
  const mine = i === b.me && b.is_player !== false;
  const can = mine && shCanAct(b);
  const completable = can && b.step === 'complete'
    ? (b.completable || []) : [];
  let targets = [];
  let ghostTile = null;
  if (can && b.phase === 'draft' && SH_.selTile) {
    targets = shLegalSpaces(b, p);
    ghostTile = (b.pools.sealife || [])[SH_.selTile.idx];
  } else if (can && b.step === 'place' && !b.placed_tile
      && b.picked) {
    targets = shLegalSpaces(b, p);
    ghostTile = b.picked.tile;
  }
  const bubbleTargets = can && b.step === 'place' && !b.placed_fish
    ? shLegalBubbles(b, p) : [];
  let html = `<div class="sh-ocean" style="background-image:` +
    `url(${SH_IMG.ocean})">`;
  b.spaces.forEach((_, s) => {
    const [x, y] = shSpaceXY(b, s);
    const tile = (p.tiles || {})[String(s)];
    const isTarget = targets.includes(s);
    const isCompletable = completable.includes(s);
    let inner = '';
    if (tile) {
      const akey = i + ':' + s;
      inner = `<div class="sh-tile${SH_.anim.tiles.has(akey)
          ? ' sh-anim-tile' : ''}${SH_.anim.done.has(akey)
          ? ' sh-anim-done' : ''}" style="${shTileStyle(tile)};` +
        `transform:rotate(${(tile.rot || 0) * 90}deg)" title="` +
        `${escapeHtml(shTileLabel(b, tile))}"></div>`;
      if (tile.fish) inner += shFishHtml(tile.fish, 'sh-oncoral'
        + (SH_.anim.coralFish.has(akey) ? ' sh-anim-fish' : ''));
    } else if (isTarget && ghostTile) {
      inner = `<div class="sh-tile sh-ghost" style="` +
        `${shTileStyle(ghostTile)};transform:rotate(${SH_.rot * 90}` +
        `deg)"></div>`;
    }
    const act = isTarget
      ? (b.phase === 'draft' ? `draftspace_${s}` : `tile_${s}`)
      : isCompletable ? `complete_${s}` : '';
    html += `<div class="sh-space${SH_.anim.done.has(i + ':' + s)
        ? ' sh-anim-flash' : ''}${isTarget ? ' sh-target' : ''}` +
      `${isCompletable ? ' sh-completable' : ''}` +
      `${SH_.selComplete === s ? ' sh-selected' : ''}` +
      `${act ? ' sh-clickable' : ''}" style="left:${x}%;top:${y}%"` +
      (act ? ` data-sh-act="${act}"` : '') + `>${inner}</div>`;
  });
  Object.entries(p.fish || {}).forEach(([key, color]) => {
    const [bx, by] = key.split(',').map(Number);
    const [x, y] = shBubbleXY(bx, by);
    let act = '';
    if (can && SH_.selComplete !== null
        && completable.includes(SH_.selComplete)) {
      act = `completefish_${bx + 10}_${by + 10}`;
    } else if (can && (b.step === 'select' || b.step === 'done')) {
      act = `selbubble_${bx + 10}_${by + 10}`;
    }
    html += `<div class="sh-bubble${SH_.selBubble === key
      ? ' sh-selected' : ''}" style="left:${x}%;top:${y}%">` +
      shFishHtml(color, (act ? 'sh-clickable ' : '')
        + (SH_.anim.bubbles.has(i + ':' + key)
          ? 'sh-anim-fish' : ''), act) + '</div>';
  });
  bubbleTargets.forEach(key => {
    const [bx, by] = key.split(',').map(Number);
    const [x, y] = shBubbleXY(bx, by);
    html += `<div class="sh-bubble sh-bubbletarget sh-clickable"` +
      ` style="left:${x}%;top:${y}%" data-sh-act="fish_${bx + 10}_` +
      `${by + 10}" title="Place Fish here">🫧</div>`;
  });
  if (can && SH_.selBubble && (b.step === 'select'
      || b.step === 'done')) {
    shLegalBubbles(b, p).forEach(key => {
      const [bx, by] = key.split(',').map(Number);
      const [x, y] = shBubbleXY(bx, by);
      html += `<div class="sh-bubble sh-bubbletarget sh-clickable"` +
        ` style="left:${x}%;top:${y}%" data-sh-act="movefish_` +
        `${bx + 10}_${by + 10}" title="Move Fish here (2🐚)">🫧</div>`;
    });
  }
  return html + '</div>';
}

function shPlayer(b, p, i) {
  const mine = i === b.me && b.is_player !== false;
  const actor = (b.phase === 'draft' || b.phase === 'play')
    && i === b.actor;
  const bd = p.breakdown || {};
  let html = `<div class="sh-player${actor ? ' sh-current' : ''}">`;
  html += '<div class="sh-phead">' +
    `<b>${actor ? '▶️ ' : ''}${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${mine ? ' (you)' : ''}</b>` +
    `<span class="sh-pill">${p.tile_count || 0}/18 Tiles</span>` +
    `<span class="sh-pill${SH_.anim.shells.has(i)
        ? ' sh-anim-pill' : ''}">${'🐚'.repeat(p.shells || 0)
        || '0🐚'}` +
    `</span>` +
    (b.solo ? `<span class="sh-pill">🦁 ${p.lionfish || 0}</span>`
      : '') +
    (b.phase !== 'lobby'
      ? `<span class="sh-pill${SH_.anim.pills.has(i)
          ? ' sh-anim-pill' : ''}" title="Tiles ${bd.tiles || 0} · ` +
        `🟠 ${bd.orange || 0} · 🔵 ${bd.blue || 0} · differing ` +
        `${bd.differing || 0} · Fish ${bd.incomplete_fish || 0}">` +
        `~${bd.total || 0} VP</span>` : '') +
    '</div>';
  if (b.phase !== 'lobby') html += shOcean(b, p, i);
  return html + '</div>';
}

function shHint(b) {
  if (!shCanAct(b)) return '';
  const me = b.players[b.me] || {};
  if (b.phase === 'draft')
    return SH_.selTile
      ? '🐠 Tap a ghost space for your starting Sealife (🔄 rotates).'
      : '🐠 Tap a Sealife Tile in the pool to draft it.';
  if (b.step === 'select') {
    if (SH_.selBubble)
      return '🐚🐚 Tap a bubble to move that Fish there.';
    if (SH_.selTile && SH_.selFish === null)
      return '🐟 Now tap the Fish to take with it.';
    if (!SH_.selTile && SH_.selFish !== null)
      return '🪸 Now tap the Coral or Sealife Tile to take with it.';
    return '🪸 Tap a paired Tile + Fish (1🐚: refresh a pool or '
      + 'free-pick any pair; tap your Fish to move it for 2🐚).';
  }
  if (b.step === 'place') {
    const what = [];
    if (!b.placed_tile) what.push('the Tile on a ghost space');
    if (!b.placed_fish) what.push('the Fish on a bubble 🫧');
    return '👉 Place ' + what.join(' and ') + ' (🔄 rotates Tile).';
  }
  if (b.step === 'complete')
    return SH_.selComplete !== null
      ? '🐟 Tap the Fish that stays on the completed Coral.'
      : '✅ Tap a glowing Tile to complete it (+1🐚).';
  if (b.step === 'done')
    return '⏭ End your turn, or tap your Fish to move it (2🐚).';
  return '';
}

function shRender() {
  const b = SH_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + SH_.replaying + '|'
    + JSON.stringify([SH_.selTile, SH_.selFish, SH_.selBubble,
      SH_.selComplete, SH_.rot, SH_.lion]);
  if (sig === SH_.sig) return;
  SH_.anim = shAnimDiff(b);
  // FB-0352: only remember the sig once rendering succeeded, so a
  // failed render can retry instead of staying blank.
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🐠 Shallow Sea' +
    (SH_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : (b.phase === 'draft' || b.phase === 'play') && cur
      ? (shCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('shTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="sh-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map((pl, i) => {
          const bd = (b.breakdowns || [])[i] || {};
          return `<div class="sh-end-line">${escapeHtml(pl.name)}: ` +
            `${bd.total} VP (Tiles ${bd.tiles} · 🟠 ${bd.orange} · ` +
            `🔵 ${bd.blue} · differing ${bd.differing} · Fish ` +
            `${bd.incomplete_fish}${bd.lionfish
              ? ' · 🦁 ' + bd.lionfish : ''})</div>`;
        }).join('') + '</div>'
      : '';
  document.getElementById('shMain').innerHTML = shPools(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('shPlayers').innerHTML =
    order.map(i => shPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' +
      (b.players || []).length + '/' + (b.max_players || 4) +
      ' players, 1-' + (b.max_players || 4) + ').<br>' +
      (b.mode === 'normal'
        ? '🎮 <b>Normal</b>: the full game, with Ecosystem Cards '
          + 'and all scoring categories.'
        : '🎮 <b>Family</b>: no Ecosystem Cards; only Tile VP '
          + 'are scored (no differing-Sealife or Incomplete Fish '
          + 'VP).') + '<br>' +
      (b.setup === 'random'
        ? '🗺️ <b>Random Game Setup</b>: 10 random Sealife types '
          + '(Setup Guide) with a random Orange and Blue Ecosystem '
          + 'Card.'
        : '🗺️ <b>First Game Setup</b>: ' +
          (b.mode === 'family'
            ? 'Sealife A1, A3, C1, C3, C4, D1, D3, E1, E3, F1.'
            : 'Sealife A1, A4, B1, C2, C4, D1, D4, E1, E4, F2 '
              + 'with Cryptic Coloration (Orange #01) and '
              + 'Bountiful Caves (Blue #02).')) + '</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (SH_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!shCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="sh-hint">' + escapeHtml(shHint(b)) + '</p>';
    if (b.step === 'select' && SH_.selTile && SH_.selFish !== null
        && SH_.selTile.idx !== SH_.selFish) {
      html += '<button class="sh-chip" data-sh-act="freepick">' +
        '🐚 Free pick this pair (1🐚)</button>';
    }
    if (b.solo && (b.step === 'select' || b.step === 'done')) {
      html += `<button class="sh-chip" data-sh-act="lion">` +
        `🦁 Lionfish payment: ${SH_.lion} Fish</button>`;
    }
  }
  document.getElementById('shActions').innerHTML = html;
  const log = document.getElementById('shLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id);
    if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id);
    if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('shJoin'); else hide('shJoin');
  if (lobby && b.is_player) show('shNpc'); else hide('shNpc');
  if (lobby && b.is_player) show('shStart'); else hide('shStart');
  if (lobby && b.is_player) {
    show('shMode'); show('shSetup');
    const m = document.getElementById('shMode');
    if (m) m.textContent = b.mode === 'normal'
      ? '🎮 Game mode: Normal (full game + Ecosystem Cards)'
      : '🎮 Game mode: Family (no Ecosystem, Tile VP only)';
    const s = document.getElementById('shSetup');
    if (s) s.textContent = b.setup === 'random'
      ? '🗺️ Setup: Random (10 random Sealife + Ecosystem)'
      : '🗺️ Setup: First Game (recommended Sealife set)';
  } else { hide('shMode'); hide('shSetup'); }
  if (b.phase === 'game_end' && !SH_.replaying && b.is_player)
    show('shRematch');
  else hide('shRematch');
  const canRotate = shCanAct(b) && (b.phase === 'draft'
    || (b.step === 'place' && !b.placed_tile));
  if (canRotate) show('shRotate'); else hide('shRotate');
  if (shCanAct(b) && b.step === 'done') show('shEnd');
  else hide('shEnd');
  show('shHowTo');
  show('shRulebook');
  SH_.sig = sig;
  SH_.prevSnap = SH_.animSnap;
}

function shLionSuffix(cost) {
  const lion = Math.min(SH_.lion, cost);
  return lion ? '_l' + lion : '';
}
async function shMove(action, extra) {
  if (SH_.pending || SH_.replaying) return;
  SH_.pending = true;
  const body = Object.assign({chat_id: SH_.chat_id, action: action,
    init_data: SH_.init}, extra || {});
  let r;
  try {
    r = await shApi('/api/shallowsea/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { SH_.pending = false; shLog('⛔ move failed'); return; }
  SH_.pending = false;
  SH_.selTile = SH_.selFish = SH_.selBubble = SH_.selComplete = null;
  if (r.error) shLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    shReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { SH_.board = r.game || r.board; shRender(); }
  else shRefresh();
}
function shAct(choice) { shMove('act', {choice: choice}); }
function shReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { SH_.board = b; },
    render: shRender,
    maxTotalMs: SH_REPLAY_MAX_MS,
    onStart: () => { SH_.replaying = true; },
    onDone: () => { SH_.replaying = false; }});
}
async function shRefresh() {
  if (!SH_.chat_id || SH_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(SH_.chat_id) +
    '&init_data=' + encodeURIComponent(SH_.init);
  let r;
  try { r = await shApi('/api/shallowsea/game' + q); }
  catch (e) { shLoadError(); return; }
  if (r.game) {
    SH_.board = r.game;
    try { shRender(); } catch (e) { shLoadError(); }
  } else shLoadError();
}
function shSchedule() {
  if (SH_.retry) clearTimeout(SH_.retry);
  SH_.retry = setTimeout(shLoad, 5000);
}
// FB-0352: never leave a blank panel. Any load failure shows a
// message and retries, instead of an empty Mini App.
function shLoadError() {
  if (!SH_.board) {
    document.getElementById('shTurn').textContent =
      '🐠 Shallow Sea — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  shSchedule();
}
async function shSelect(chat_id) {
  if (!chat_id) return;
  SH_.chat_id = chat_id;
  if (SH_.timer) clearInterval(SH_.timer);
  SH_.timer = setInterval(shRefresh, 3000);
  await shRefresh();
}
async function shLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('shallowsea') &&
      document.getElementById('shallowsea').classList
        .contains('hidden'))
    return;
  // FB-0352: show our own panel even if a stale cached flip7.js
  // (router without the shallowsea branch) is what loaded -- that
  // left the panel hidden and the Mini App looking empty.
  document.getElementById('shallowsea').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'shallowsea'; } catch (e) {}
  const rb = document.getElementById('rulebookBtn');
  if (rb) rb.href = SH_RULEBOOK_URL;
  if (!tg.id) {
    document.getElementById('shTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  SH_.init = tg.init;
  if (!SH_.board) {
    document.getElementById('shTurn').textContent =
      '🐠 Shallow Sea — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = shChatId(tg.start) || shChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || shChatId(tg.chat_instance);
  // FB-0352: a failed mygames call must not blank the panel --
  // fall through to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await shApi('/api/shallowsea/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await shSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await shApi('/api/shallowsea/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await shSelect(pref);
      else {
        const cr = await shApi('/api/shallowsea/create',
          {method: 'POST',
           headers: {'Content-Type': 'application/json'},
           body: JSON.stringify({init_data: tg.init,
             chat_id: pref})});
        if (cr.game) await shSelect(cr.game.chat_id || pref);
        else shLoadError();
      }
    } else document.getElementById('shTurn').textContent =
      'Send /shallowsea in a chat to start.';
  } catch (e) { shLoadError(); }
}
function shOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function shHandle(act) {
  const b = SH_.board;
  if (!b) return;
  const parts = act.split('_');
  if (parts[0] === 'seltile') {
    const sel = {pool: parts[1], idx: Number(parts[2])};
    SH_.selTile = SH_.selTile && SH_.selTile.pool === sel.pool
      && SH_.selTile.idx === sel.idx ? null : sel;
    SH_.selBubble = null;
    if (b.step === 'select' && SH_.selTile && SH_.selFish !== null
        && SH_.selTile.idx === SH_.selFish) {
      shAct(`pick_${sel.pool}_${sel.idx}_${SH_.selFish}`);
      return;
    }
  } else if (parts[0] === 'selfish') {
    const idx = Number(parts[1]);
    SH_.selFish = SH_.selFish === idx ? null : idx;
    SH_.selBubble = null;
    if (SH_.selTile && SH_.selFish !== null
        && SH_.selTile.idx === SH_.selFish) {
      shAct(`pick_${SH_.selTile.pool}_${SH_.selTile.idx}_` +
        `${SH_.selFish}`);
      return;
    }
  } else if (act === 'freepick') {
    shAct(`freepick_${SH_.selTile.pool}_${SH_.selTile.idx}_` +
      `${SH_.selFish}` + shLionSuffix(1));
    return;
  } else if (parts[0] === 'refresh') {
    const cost = (b.refresh_costs || {})[parts[1]] || 0;
    shAct(act + shLionSuffix(cost));
    return;
  } else if (parts[0] === 'draftspace') {
    shAct(`draft_${SH_.selTile.idx}_${parts[1]}_${SH_.rot}`);
    return;
  } else if (parts[0] === 'tile') {
    shAct(`tile_${parts[1]}_${SH_.rot}`);
    return;
  } else if (parts[0] === 'fish') {
    shAct(act);
    return;
  } else if (parts[0] === 'complete') {
    const space = Number(parts[1]);
    const tile = ((b.players[b.me] || {}).tiles || {})[String(space)];
    if (tile && tile.kind === 'coral') {
      SH_.selComplete = SH_.selComplete === space ? null : space;
    } else {
      shAct(act);
      return;
    }
  } else if (parts[0] === 'completefish') {
    shAct(`complete_${SH_.selComplete}_${parts[1]}_${parts[2]}`);
    return;
  } else if (parts[0] === 'selbubble') {
    const key = (Number(parts[1]) - 10) + ',' + (Number(parts[2]) - 10);
    SH_.selBubble = SH_.selBubble === key ? null : key;
    SH_.selTile = SH_.selFish = null;
  } else if (parts[0] === 'movefish') {
    const [bx, by] = SH_.selBubble.split(',').map(Number);
    shAct(`move_${bx + 10}_${by + 10}_${parts[1]}_${parts[2]}` +
      shLionSuffix(2));
    return;
  } else if (act === 'lion') {
    SH_.lion = (SH_.lion + 1) % 3;
  } else {
    return;
  }
  SH_.sig = '';
  shRender();
}
function shWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('shJoin', () => shMove('join'));
  on('shNpc', () => shMove('join_npc'));
  on('shStart', () => shMove('start'));
  on('shRematch', () => shMove('rematch'));
  on('shMode', () => shMove('toggle_mode'));
  on('shSetup', () => shMove('toggle_setup'));
  on('shRotate', () => {
    SH_.rot = (SH_.rot + 1) % 4;
    SH_.sig = '';
    shRender();
  });
  on('shEnd', () => shAct('end'));
  on('shHowTo', () => shOpen(SH_HOW_TO_PLAY_URL));
  on('shRulebook', () => shOpen(SH_RULEBOOK_URL));
  ['shMain', 'shPlayers', 'shActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-sh-act]');
      if (!target || target.disabled) return;
      shHandle(target.dataset.shAct);
    });
  });
}
shWire();
shLoad();
