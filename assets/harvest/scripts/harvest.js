const HV_ = {chat_id: null, init: '', board: null, timer: null, sig: '',
             replaying: false, prevBoard: null, anim: false};
// NPC replay ticks: a typical NPC step-chain is ~3 frames (flat
// 700ms ticks), but a Fields placement chains plant/tend sub-choices
// and back-to-back NPCs run past 8 frames (up to ~19 with 3 NPCs).
// Solo Mayor Gairy ticks the same way (opening frame, then one per
// tile he reveals/blocks - typically 3-4 frames).
// Cap the whole replay at this budget - the shared stepper shrinks
// the per-frame tick to fit (floor 300ms), keeping every sunrise
// pick, wheelbarrow and farm step visible. Tune here.
const HV_REPLAY_MAX_MS = 5600;
// FB-0241: same tutorial as the Telegram lobby button.
const HV_HOW_TO_PLAY_URL = 'https://youtu.be/ZIHu4NqatVs?si=Qac_vbYKaZ13Jple&t=87';
// FB-0245: official video, second lobby button (as in Telegram).
const HV_HOW_TO_PLAY_OFFICIAL_URL = 'https://qrco.de/beRZMd';

function hvLog(s) {
  const e = document.getElementById('hvLog');
  if (e) e.textContent += s + '\n';
}

function hvApi(path, opts) { return window.apiJson(path, opts); }
function hvChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('harvest')) s = s.slice(7);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}

function hvIcon(kind, n) {
  const cls = {
    seed1: 'hv-seed1', seed2: 'hv-seed2', seed3: 'hv-seed3', seed4: 'hv-seed4',
    coins: 'hv-coin', fert: 'hv-fert', water: 'hv-water', bucket: 'hv-bucket',
    vp: 'hv-vp', worker: 'hv-worker', worker1: 'hv-worker1',
    worker2: 'hv-worker2', worker3: 'hv-worker3', worker4: 'hv-worker4',
    tractor: 'hv-tractor'
  }[kind] || '';
  return cls ? `<span class="hv-icon ${cls}"></span>${n === undefined ? '' : n}` : '';
}

// FB-0271: sunriseGairy.jpg is a 5x4 sheet — index 0 is the farm
// sunrise art, sunrise tiles 1-10 are indices 1-10, index 11 is
// "Hullo, pardon me!" (Mayor Gairy), and the 8 Gairy tiles are
// indices 12-19. (The old mapping was off by one tile.)
function hvSunSheetPos(art) {
  const col = (art || 0) % 5, row = Math.floor((art || 0) / 5);
  return `background-position:${col / 4 * 100}% ${(row / 3 * 100).toFixed(4)}%`;
}
function hvSunTile(tile, big, mark) {
  if (!tile) return '<span class="hv-sunblank">?</span>';
  return `<span class="hv-sun${big ? ' hv-sunbig' : ''}"` +
    (mark ? ` data-hv-mark="${mark}"` : '') +
    ` style="${hvSunSheetPos(tile.id)}"></span>`;
}
function hvGairyTile(tile) {
  return `<span class="hv-sun hv-sunbig" title="${escapeHtml(tile.label || '')}" style="${hvSunSheetPos(tile.art)}"></span>`;
}
// FB-0271: Mayor Gairy panel for solo games — his sunrise tile (turn
// order), wheelbarrows left, the Gairy tiles he revealed, and which
// spaces he has blocked.
function hvGairyPanel(b) {
  const ga = b.gairy;
  if (!ga) return '';
  const blocked = (ga.blocked || []).map(sid =>
    escapeHtml(HV_SPACE_SHORT[sid] || sid)).join(', ') || 'none yet';
  const revealed = (ga.revealed || []).map(hvGairyTile).join(' ');
  return `<div class="hv-gairy" data-hv-gairy="1"><span class="hv-sun hv-sunbig" title="Mayor Gairy" style="${hvSunSheetPos(11)}"></span>
    <div><b>🐮 Mayor Gairy</b> (solo) — sunrise ${ga.sunrise ? ga.sunrise.value : '?'} ${hvSunTile(ga.sunrise)}
    · 🚜 ${ga.wheelbarrows_left}/${ga.wheelbarrows_total || 6} left<br>
    <small>Blocked: ${blocked}</small>${revealed ? `<div class="hv-gairytiles">${revealed}</div>` : ''}</div></div>`;
}

// FB-0248: the available building tiles, as readable cards (and, in
// mini form, overlaid on the Workshop section of the board itself).
// When a build choice is pending the cards are tappable.
function hvWorkshopAct(b, i) {
  if (!b.can_act || HV_.replaying) return null;
  const opt = (b.pending_options || []).find(o =>
    (o.id === 'ws:build:' + i || o.id === 'rose:build:' + i) &&
    o.enabled !== false);
  return opt ? opt.id : null;
}

// FB-0249: real tile art from the BGA sheets Annalisa pointed to
// (buildings.jpg 10x4, marketTiles.jpg 10x6; icons already come
// from icons.png via .hv-icon).
function hvSheetPos(art, cols, rows) {
  const col = ((art || 0) % cols), row = Math.floor((art || 0) / cols);
  return `background-position:${(col / (cols - 1) * 100).toFixed(3)}% ${(row / (rows - 1) * 100).toFixed(3)}%`;
}

// FB-0252: tiles from games started before "art" existed have no art
// field and all rendered as tile 0 (the forest). Fall back by id.
const HV_BLD_ART = {b_silo: 10, b_jam: 27, b_patch: 26, b_berry: 7,
  b_well: 13, b_market: 3, b_green: 6, b_coop: 21};
const HV_MKT_ART = {m1: 7, m2: 16, m3: 10, m4: 14, m5: 4, m6: 50, m7: 2, m8: 0};
function hvBldArt(x) { return x.art != null ? x.art : (HV_BLD_ART[x.id] || 0); }

function hvWorkshopTiles(b, mini) {
  const tiles = (b.workshop || []).map((x, i) => {
    const act = hvWorkshopAct(b, i);
    const click = act ? ` hv-clickable" data-hv-act="${act}` : '';
    const art = `<div class="hv-bldart${mini ? ' hv-bldartmini' : ''}" data-hv-ws="${escapeHtml(x.id)}" style="${hvSheetPos(hvBldArt(x), 10, 4)}" role="img" aria-label="${escapeHtml(x.name)}"></div>`;
    if (mini) return `<div class="hv-wsmini${click}" title="${escapeHtml(x.name)} — ${escapeHtml(x.desc || '')}">${art}<div>${escapeHtml(x.name)} · ${x.cost}🪙 · ${x.vp}VP</div></div>`;
    return `<div class="hv-wstile${click}" title="${escapeHtml(x.desc || '')}">${art}<b>${escapeHtml(x.name)}</b><span>${x.cost}🪙 · ${x.vp}VP</span><small>${escapeHtml(x.desc || '')}</small>${act ? '<span class="hv-tap">👆 tap to build</span>' : ''}</div>`;
  });
  if (!mini) return tiles.join('') || '<span class="hv-hint">no building tiles left</span>';
  // FB-0252: Workshop section is a 3-row x 4-column grid (BGA
  // .hrv-buildingRow geometry); each building tile occupies one
  // square. Dealt 2 + 2 into the top two rows, rest empty squares.
  const slots = ['<div class="hv-wsempty"></div>', '<div class="hv-wsempty"></div>'];
  const cells = [];
  for (let i = 0; i < 12; i++) {
    const t = i < 2 ? tiles[i] : (i >= 4 && i < 6 ? tiles[i - 2] : null);
    cells.push(t || slots[0]);
  }
  return cells.join('');
}

// FB-0252: wheelbarrow markers on the board spaces where each player
// placed them. Coordinates are the BGA .hrv-spaceNN positions (% of
// the left/center/right board part), mapped to our action spaces.
const HV_SPACES = {
  gs_fert: ['left', 32.67, 20.15], gs_water: ['left', 22.80, 14.46],
  gs_seed: ['left', 15.50, 7.08],
  fields_3: ['center', 14.41, 39.38], fields_1: ['center', 11.11, 32.0],
  workshop: ['right', 39.51, 20.0],
  market_1: ['left', 27.05, 40.15], market_2: ['left', 51.37, 40.15],
  trading: ['center', 43.39, 79.23],
};
const HV_PCOLORS = ['#dc2626', '#2563eb', '#16a34a', '#ea580c'];
// FB-0257/FB-0258: place the wheelbarrow by tapping the action space
// on the board itself (glowing target with its label), not only via
// the detached buttons below.
const HV_SPACE_SHORT = {
  gs_fert: '🧪 +1 fert', gs_water: '💧 fill bucket', gs_seed: '🌱 buy seed',
  fields_3: '🌱 3 actions', fields_1: '🌱 1 action',
  workshop: '🔨 Workshop', market_1: '🧺 Market 1', market_2: '🧺 Market 2',
  trading: '🤝 Trading Post',
};
function hvSpaceTargets(b, part) {
  if (b.phase !== 'placement' || !b.can_act || HV_.replaying) return '';
  return (b.available_spaces || []).filter(o => {
    const pos = HV_SPACES[o.id];
    return pos && pos[0] === part;
  }).map(o => {
    const pos = HV_SPACES[o.id];
    return `<button class="hv-spacetarget" data-hv-space="${escapeHtml(o.id)}" style="left:${pos[1]}%;top:${pos[2]}%" title="${escapeHtml(o.label)}">🚜 ${escapeHtml(HV_SPACE_SHORT[o.id] || o.label)}</button>`;
  }).join('');
}
function hvWheelbarrows(b, part) {
  let out = '';
  Object.entries(b.occupancy || {}).forEach(([sid, occupants]) => {
    const pos = HV_SPACES[sid];
    if (!pos || pos[0] !== part) return;
    (occupants || []).forEach((pi, k) => {
      if (pi === 'gairy') {
        // FB-0271: Mayor Gairy's blocking wheelbarrow on the space.
        out += `<div class="hv-wb hv-wbgairy" data-hv-wb="${escapeHtml(sid)}:gairy" style="left:${pos[1] + k * 4}%;top:${pos[2]}%" title="Mayor Gairy blocked this space — ${escapeHtml(sid)}">🐮 Gairy</div>`;
        return;
      }
      const pl = (b.players || [])[pi] || {};
      out += `<div class="hv-wb" data-hv-wb="${escapeHtml(sid)}:${pi}" style="left:${pos[1] + k * 4}%;top:${pos[2]}%;background:${HV_PCOLORS[pi % 4]}" title="${escapeHtml(pl.name || '')} — ${escapeHtml(sid)}"><span class="hv-icon hv-worker${(pi % 4) + 1}"></span>${escapeHtml(pl.name || '')}</div>`;
    });
  });
  return out;
}

function hvMarketTiles(b) {
  return (b.market_row || []).map(x =>
    `<div class="hv-mkttile"><div class="hv-mktart" style="${hvSheetPos(x.art != null ? x.art : (HV_MKT_ART[x.id] || 0), 10, 6)}" role="img" aria-label="${escapeHtml(x.label || '')}"></div><span>${escapeHtml(x.label || '')}</span></div>`
  ).join('') || '<span class="hv-hint">no market tiles</span>';
}

function hvCrop(cell) {
  if (!cell || cell.kind !== 'crop' || cell.anchor === false) return '';
  // FB-0265: wheat occupies 3 vertical x 1 horizontal squares,
  // drawn once from its anchor with the icons.png wheat symbol
  // (hv-crop1) stretched over the three squares.
  if (cell.crop === 'wheat')
    return '<span class="hv-icon hv-wheattile" title="wheat (3x1)"></span>';
  // FB-0270: blueberry bush = the bush tile from icons.png
  // (BGA .hrv-icon-bush), 1 vertical x 2 horizontal squares;
  // tended berries (hv-crop3) sit on top of it. Pumpkin is the
  // 2x2 hv-crop4 tile (the two were swapped before).
  if (cell.crop === 'blueberry_bush') {
    let out = '<span class="hv-icon hv-bushtile" title="blueberry bush (1x2)"></span>';
    if (cell.has_blueberry)
      out += '<span class="hv-icon hv-berrytile" title="blueberries"></span>';
    return out;
  }
  if (cell.crop === 'pumpkin')
    return '<span class="hv-icon hv-pumpkintile" title="pumpkin (2x2)"></span>';
  return `<span class="hv-icon hv-crop2" title="${escapeHtml(cell.crop)}"></span>`;
}

// FB-0250: [name, ability, ability description] — the description is
// written under the character tile, not just in the tooltip.
const HV_CHARS = {1:['Mick the Badger','Savvy Supervisor','Extra Field Action any time you take Field Actions (once per turn).'],
  2:['Floyd the Beaver','Ace Architect','Never pay coin costs to build Buildings.'],
  3:['Leland the Frog','Water Wrangler','Bucket starts on the 6 space instead of the 3 space.'],
  4:['Remi the Deer','Gregarious Gatherer','Gain the non-coin Sunrise benefit again (or +1 coin).'],
  5:['Rose the Woodpecker','Humble Handybird','At sunrise: clear land (no die), upgrade bucket, or build.'],
  6:['River the Fox','Mischievous Merchant','Pay coin costs with fertilizer/water/coins in any mix.'],
  7:['Jaime the Bunny','Hasty Herald','Extra wheelbarrow; sunrise tiles give 1 fewer coin.'],
  8:['Penny the Pig','Curious Cultivator','All crops cost 1 fewer fertilizer to plant (min 0).']};
// FB-0276/FB-0267: farmhouse tile sunrise effects, written under
// the tile during the setup choice.
const HV_FARMHOUSES = {1:'remove a forest tile, reveal its building into the workshop',
  2:'bucket capacity +1 (water unchanged)', 3:'+2 coins',
  4:'build from the workshop at row cost (3/2/1) or +1 coin',
  5:'roll the forest die twice',
  6:'gain a wheat seed, then upgrade a seed',
  7:'pay 1 coin for +1 water, or +2 fertilizer',
  8:'one field action (plant, tend, or harvest)'};

function hvCharCard(p) {
  // FB-0236: chars.jpg is 8 cards left-to-right (BGA background-size
  // 800% 119.0476%). FB-0276: no character until setup — each player
  // is dealt 2 character cards at the start and chooses 1, so the
  // lobby shows a placeholder, never a seat-order fallback.
  if (!p.character)
    return `<div class="hv-charwrap"><div class="hv-char hv-charblank" role="img" aria-label="Character to choose">🎴</div><div class="hv-charname">${escapeHtml(p.name)}<br>Character to choose</div><div class="hv-charability">At the start you are dealt 2 character cards and choose 1.</div></div>`;
  const id = p.character;
  const info = p.character_info || {};
  const name = info.name || (HV_CHARS[id] || [])[0] || '';
  const ability = info.ability || (HV_CHARS[id] || [])[1] || '';
  const text = info.text || (HV_CHARS[id] || [])[2] || '';
  const x = ((id - 1) / 7 * 100).toFixed(4);
  return `<div class="hv-charwrap"><div class="hv-char" role="img" aria-label="${escapeHtml(name)}" title="${escapeHtml(name + ' — ' + ability + (text ? ': ' + text : ''))}" style="background-position:${x}% 0"></div><div class="hv-charname">${escapeHtml(p.name)}<br>${escapeHtml(name)}</div><div class="hv-charability"><b>${escapeHtml(ability)}</b><br>${escapeHtml(text)}</div></div>`;
}

function hvFarm(p, idx) {
  let cells = '';
  for (let r = 0; r < 6; r++) {
    for (let c = 0; c < 6; c++) {
      const cell = (p.board && p.board[r] && p.board[r][c]) || {};
      const kind = cell.kind || 'empty';
      const label = cell.name || kind;
      // FB-0238: sit each tile exactly on a printed plot of the
      // player-board art. BGA cell geometry (sources/harvest/bga/
      // harvest.css .hrv-x*/.hrv-y*/.hrv-cell): 6x6 plots starting at
      // left 16.1972%/top 8.7179%, step 11.3099%/13.7265%, cell
      // 10.9859% x 13.3333% — the engine board is the full 6x6
      // (FB-0268), so no tile is drawn over another tile.
      const left = (16.1972 + c * 11.3099).toFixed(4);
      const top = (8.7179 + r * 13.7265).toFixed(4);
      // FB-0251: forest tile = first tile of buildings.jpg (art 0).
      // FB-0254/FB-0268: like a building tile it occupies exactly
      // its 2x2 engine footprint, drawn once from the anchor.
      const forest = kind === 'forest' && cell.anchor !== false
        ? `<div class="hv-forestart" style="${hvSheetPos(0, 10, 4)};left:0;top:0" role="img" aria-label="Forest"></div>` : '';
      // FB-0252: a building occupies 4 squares (2x2) on the personal
      // board — draw its real tile art spanning them from the anchor.
      const bld = kind === 'building' && cell.anchor
        ? `<div class="hv-bldfarm" style="${hvSheetPos(HV_BLD_ART[cell.building_id] || 0, 10, 4)}" role="img" aria-label="${escapeHtml(label)}"></div>` : '';
      cells += `<div class="hv-plot hv-${kind}" data-hv-plot="${idx}:${r}:${c}" style="left:${left}%;top:${top}%" title="${escapeHtml(label)}">${hvCrop(cell)}${forest}${bld}</div>`;
    }
  }
  const farmClass = 'hv-farm hv-farm' + (p.index >= 0 && p.index < 4 ? String(p.index + 1) : '1');
  // FB-0255: farmhouse tile (first row of icons.png) in its space on
  // the farm board (BGA .hrv-icon-farmhouse position). FB-0276: it
  // is chosen at setup from 2 dealt tiles — before that, its space
  // stays empty (no seat-order fallback).
  const fh = p.farmhouse;
  const fhx = fh ? ((fh - 1) * 14.2857142857).toFixed(4) : 0;
  const farmhouse = fh ? `<div class="hv-farmhouse" role="img" aria-label="Farmhouse tile" title="Farmhouse tile" style="background-position:${fhx}% 0"></div>` : '';
  // FB-0274/FB-0275: track markers on the printed tracks, as on
  // BGA (sources/harvest/bga/harvest.css .hrv-icon[data-val]):
  // fertilizer symbol on the left track at the fertilizer level,
  // water drop on the right track at the water level, and the
  // bucket one space above the bucket capacity. The summary below
  // still shows the numbers too.
  const trackTop = v => (88.5 - Math.max(0, Math.min(10, v || 0)) * 8.277778).toFixed(4);
  const tracks =
    `<span class="hv-icon hv-fert hv-track hv-trackfert" role="img" aria-label="Fertilizer ${p.fertilizer || 0}" title="Fertilizer ${p.fertilizer || 0}/${p.max_fertilizer || 9}" style="top:${trackTop(p.fertilizer)}%"></span>` +
    `<span class="hv-icon hv-water hv-track hv-trackwater" role="img" aria-label="Water ${p.water || 0}" title="Water ${p.water || 0}/${p.bucket_cap || 3}" style="top:${trackTop(p.water)}%"></span>` +
    `<span class="hv-icon hv-bucket hv-track hv-trackbucket" role="img" aria-label="Bucket capacity ${p.bucket_cap || 3}" title="Bucket capacity ${p.bucket_cap || 3}" style="top:${trackTop((p.bucket_cap || 3) + 1)}%"></span>`;
  return `<div class="${farmClass}"><div class="hv-farmname">${escapeHtml(p.name)}</div>${cells}${farmhouse}${tracks}</div>`;
}

// Placement flights: wheelbarrows fly from the player's summary
// (Gairy's from his panel) onto the action space, sunrise tiles
// fly from the display to the taker, buildings fly from the
// Workshop onto the farm plot, crops pop as planted. Diff prev
// vs new board; only own move + NPC/Gairy replay frames
// (HV_.anim), never load/lobby/poll.
function hvCaptureSrc() {
  return {seats: FX.snap('[data-hv-player]', 'data-hv-player'),
    gairy: FX.snap('[data-hv-gairy]', 'data-hv-gairy')['1'],
    sun: FX.snap('[data-hv-mark]', 'data-hv-mark'),
    ws: FX.snap('[data-hv-ws]', 'data-hv-ws')};
}
function hvFlights(b, src) {
  const prev = HV_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  if ((prev.players || []).length !== (b.players || []).length) return;
  // Wheelbarrows placed on action spaces.
  Object.entries(b.occupancy || {}).forEach(([sid, occupants]) => {
    const before = new Set((prev.occupancy || {})[sid] || []);
    (occupants || []).forEach(pi => {
      if (before.has(pi)) return;
      const dest = document.querySelector(
        `[data-hv-wb="${sid}:${pi}"]`);
      if (!dest) return;
      const seat = pi === 'gairy' ? src.gairy : src.seats[pi];
      if (seat) {
        const d = dest.getBoundingClientRect();
        FX.flyTo(dest, {rect: {
          left: seat.rect.left + seat.rect.width / 2 - d.width / 2,
          top: seat.rect.top + seat.rect.height / 2 - d.height / 2,
          width: d.width, height: d.height},
          html: dest.outerHTML});
      }
    });
  });
  (b.players || []).forEach((p, i) => {
    const q = prev.players[i];
    // Sunrise tile taken from the display.
    const sunKey = t => t ? String(t.value !== undefined
      ? t.value : t.id) : null;
    if (p.sunrise && sunKey(p.sunrise) !== sunKey(q.sunrise)) {
      const dest = document.querySelector(
        `[data-hv-mark="sun-dest:${i}"]`);
      FX.flyTo(dest, src.sun['sun:' + sunKey(p.sunrise)]);
    }
    // Farm plots: building built / crop planted / berries tended.
    for (let r = 0; r < 6; r++) {
      for (let c = 0; c < 6; c++) {
        const cell = (p.board && p.board[r] && p.board[r][c]) || {};
        const was = (q.board && q.board[r] && q.board[r][c]) || {};
        if (cell.anchor === false) continue;
        const dest = document.querySelector(
          `[data-hv-plot="${i}:${r}:${c}"]`);
        if (!dest) continue;
        if (cell.kind === 'building' && was.kind !== 'building') {
          const tile = src.ws[cell.building_id];
          if (tile) FX.flyTo(dest,
            {rect: tile.rect, html: dest.outerHTML});
          else dest.classList.add('hv-anim-pop');
        } else if (cell.kind === 'crop' && was.kind !== 'crop') {
          dest.classList.add('hv-anim-pop');
        } else if (cell.has_blueberry && !was.has_blueberry) {
          dest.classList.add('hv-anim-pop');
        }
      }
    }
  });
}

function hvRender() {
  const b = HV_.board;
  if (!b) return;
  // Same anti-flicker guard as RVG (FB-0228): don't repaint the whole
  // board on every 3s poll when nothing changed.
  const sig = JSON.stringify(b);
  if (sig === HV_.sig) { HV_.anim = false; return; }
  HV_.sig = sig;
  const flightSrc = HV_.anim ? hvCaptureSrc() : null;
  const turn = document.getElementById('hvTurn');
  const me = b.me || 0;
  const you = b.players && b.players[me];
  // Replay frames say the NPC is to act (can_act is set - a human may
  // play its seat); name the NPC instead of offering the move. The
  // pending player is the actor during a pending choice.
  const hvActorIdx = (b.pending && b.pending.player !== undefined)
    ? b.pending.player : b.current;
  const hvActor = (b.players || [])[hvActorIdx];
  // Solo replay frames are Mayor Gairy's (he resolves inside the
  // human's move, so the human is still "current"); name him, not
  // a generic NPC. Multiplayer boards have no gairy panel.
  const hvActorName = b.gairy ? '🐮 Mayor Gairy'
    : ((hvActor && hvActor.npc) ? hvActor.name : '🤖 NPC');
  turn.innerHTML = HV_.replaying
    ? `<b>🌾 Harvest</b> — round ${b.round || 1}/4 — ${escapeHtml(b.phase || '')} — ${escapeHtml(hvActorName)} is playing… tap to skip`
    : `<b>🌾 Harvest</b> — round ${b.round || 1}/4 — ${escapeHtml(b.phase || '')}` +
    (b.current !== null && b.current !== undefined ? ` — ${b.can_act ? 'your move' : escapeHtml((b.players[b.current] || {}).name || 'other player')}` : '');

  const players = document.getElementById('hvPlayers');
  players.innerHTML = (b.players || []).map((p, i) => {
    const sun = hvSunTile(p.sunrise, false, 'sun-dest:' + i);
    const s = p.summary || {};
    // FB-0253: summary like BGA's player board — character portrait,
    // sunrise tile, wheelbarrows left/total, fertilizer /9, water
    // /bucket, coins, VP, and every seed type with its count.
    const cid = p.character || 0; // FB-0276: chosen at setup from 2 dealt
    const cinfo = p.character_info || {};
    const cname = cinfo.name || (HV_CHARS[cid] || [])[0] || 'Character to choose';
    // FB-0256: summary portrait = character icon from the second
    // row of chars.jpg (BGA .hrv-thumbnail geometry), not the card.
    const cx = cid ? ((cid - 1) * 12.9310344828).toFixed(4) : 0;
    const seeds = [['wheat', 1], ['strawberry', 2], ['blueberry_bush', 3],
                   ['pumpkin', 4]]
      .map(([k, n]) => hvIcon('seed' + n, (p.seeds || {})[k] || 0)).join(' ');
    return `<div class="hv-player ${i === b.current ? 'hv-active' : ''}" data-hv-player="${i}">
      <div class="hv-sumhead">${cid ? `<div class="hv-charmini" role="img" aria-label="${escapeHtml(cname)}" title="${escapeHtml(cname)}" style="background-position:${cx}% 100%"></div>` : '<div class="hv-charmini hv-charminiblank" role="img" aria-label="Character to choose">🎴</div>'}
      <div><b>${escapeHtml(p.name)}</b><br><small>${escapeHtml(cname)}</small></div> ${sun}</div>
      <div class="hv-res">${hvIcon('worker' + ((i % 4) + 1), p.wheelbarrows_left)}/${p.wheelbarrows_total || 3}
        ${hvIcon('fert', p.fertilizer)}/${p.max_fertilizer || 9}
        ${hvIcon('water', p.water)}/${p.bucket_cap}
        ${hvIcon('coins', p.coins)} ${hvIcon('vp', p.score)}</div>
      <div class="hv-seeds">${seeds}
        <span title="crops in field">🌾${s.wheat || 0} 🍓${s.strawberry || 0} 🎃${s.pumpkin || 0} 🫐${s.blueberry_bush || 0}</span></div>
    </div>`;
  }).join('');

  const board = document.getElementById('hvBoard');
  const sunrow = (b.sunrise_display || []).map(t =>
    hvSunTile(t, false,
      'sun:' + (t.value !== undefined ? t.value : t.id))).join(' ');
  // FB-0248: building tiles ON the Workshop section of the board
  // (overlay on the right board part) and as readable cards below —
  // before, they were tiny text chips under the board and the
  // Workshop section looked empty.
  board.innerHTML = `<div class="hv-chars">${(b.players || []).map(p => hvCharCard(p)).join('')}</div>${hvGairyPanel(b)}
    <div class="hv-boardstrip"><div class="hv-boardpart"><img src="/assets/harvest/images/harvest-board-left.jpg" alt="General Store">${hvWheelbarrows(b, 'left')}${hvSpaceTargets(b, 'left')}</div><div class="hv-boardpart"><img src="/assets/harvest/images/harvest-board-center.jpg" alt="Fields">${hvWheelbarrows(b, 'center')}${hvSpaceTargets(b, 'center')}</div><div class="hv-boardpart"><img src="/assets/harvest/images/harvest-board-right.jpg" alt="Workshop">${hvWheelbarrows(b, 'right')}${hvSpaceTargets(b, 'right')}<div class="hv-wsoverlay">${hvWorkshopTiles(b, true)}</div></div></div>
    <div class="hv-marketrow"><b>🌅 Sunrise display:</b> ${sunrow || '—'}<div><b>🧺 Farmer's Market tiles:</b><div class="hv-wsrow">${hvMarketTiles(b)}</div></div></div>
    <div class="hv-workshop"><b>🔨 Workshop — available building tiles:</b><div class="hv-wsrow">${hvWorkshopTiles(b, false)}</div></div>
    <div class="hv-farms">${(b.players || []).map((p, i) => hvFarm(p, i)).join('')}</div>`;

  const actions = document.getElementById('hvActions');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready.</p>';
  } else if (b.phase === 'game_end') {
    html = '<b>Game over</b><br>' + (b.scores || []).map(s => `${escapeHtml(s.name)}: ${s.score}${s.band ? ' — ' + escapeHtml(s.band) : ''}`).join('<br>');
  } else if (HV_.replaying) {
    // The NPC is answering its own sunrise/placement/pending choice;
    // show who is doing what, no buttons (the frame's can_act and
    // your own setup choices must not offer a move mid-replay).
    const doing = b.gairy ? 'is blocking action spaces…'
      : ({setup: 'is choosing their character/farmhouse…',
          sunrise: 'is choosing a sunrise tile…',
          placement: 'is placing a wheelbarrow…',
          pending: 'is choosing…'}[b.phase] || 'is playing…');
    html = `<div class="hv-prompt">${escapeHtml(hvActorName)} ${doing}</div>`;
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!b.can_act) {
    html = '<p>Waiting for the active player.</p>';
  } else if (b.phase === 'setup') {
    // FB-0276: setup draft — tap 1 of your 2 character cards, then
    // 1 of your 2 farmhouse tiles (the cards/tiles themselves are
    // the buttons, with what they do written under them).
    const kind = (b.pending || {}).kind || '';
    if (kind === 'setup_character') {
      html = '<div class="hv-prompt">🎴 Setup — you were dealt 2 character cards: tap the one you want to play (the other returns to the box):</div><div class="hv-setuprow">' +
        ((you && you.character_choices) || []).map(cid => {
          const c = HV_CHARS[cid] || [];
          const x = ((cid - 1) / 7 * 100).toFixed(4);
          return `<button class="hv-choice hv-setupchoice" id="hvAct" data-act="setup:char:${cid}"><span class="hv-char" role="img" aria-label="${escapeHtml(c[0] || '')}" style="background-position:${x}% 0"></span><b>${escapeHtml(c[0] || '')}</b><span>${escapeHtml(c[1] || '')} — ${escapeHtml(c[2] || '')}</span><span class="hv-tap">👆 tap to choose</span></button>`;
        }).join('') + '</div>';
    } else {
      html = '<div class="hv-prompt">🏡 Setup — you were dealt 2 farmhouse tiles: tap the one for your farm board (50-point side down; the other returns to the box):</div><div class="hv-setuprow">' +
        ((you && you.farmhouse_choices) || []).map(fh => {
          const x = ((fh - 1) * 14.2857142857).toFixed(4);
          return `<button class="hv-choice hv-setupchoice" id="hvAct" data-act="setup:fh:${fh}"><span class="hv-fhtile" role="img" aria-label="Farmhouse tile" style="background-position:${x}% 0"></span><b>Farmhouse tile</b><span>At sunrise: ${escapeHtml(HV_FARMHOUSES[fh] || '')}</span><span class="hv-tap">👆 tap to choose</span></button>`;
        }).join('') + '</div>';
    }
  } else if (b.phase === 'sunrise') {
    // FB-0247: choosing was bare text buttons detached from the
    // tiles. Now a clear prompt + the sunrise tiles themselves as
    // big tappable cards (value + what you gain).
    html = '<div class="hv-prompt">🌅 Your turn — tap a sunrise tile to take it (you gain what it shows, and it sets your turn order):</div>' +
      (b.sunrise_options || []).map(o => {
        const tile = (b.sunrise_display || [])[o.index];
        return `<button class="hv-choice hv-sunchoice" id="hvSun${o.index}">${hvSunTile(tile, true)}<b>Sunrise ${o.value}</b><span>${escapeHtml(o.label)}</span></button>`;
      }).join('');
  } else if (b.phase === 'placement') {
    const icons = {general_store: '🏪', fields: '🌱', workshop: '🔨',
                   market: '🧺', trading: '🤝'};
    html = '<div class="hv-prompt">🚜 Your turn — tap a glowing action space on the board to place your wheelbarrow there (or use the buttons):</div>' +
      (b.available_spaces || []).map(o =>
        `<button class="hv-choice" id="hvPlace" data-space="${escapeHtml(o.id)}"><b>${icons[o.kind] || '🚜'} ${escapeHtml(o.label)}</b></button>`).join('');
  } else if (b.phase === 'pending') {
    const kind = (b.pending || {}).kind || '';
    const prompts = {
      workshop: '🔨 Workshop — tap a building tile on the board above to build it, or choose:',
      rose: '🌹 Sunrise action — tap a building tile above to build it, or choose:',
      buy_seed: '🏪 General Store — tap a seed to buy it:',
      fields: '🌱 Fields — what do you want to do?',
      fields_bonus: '🌱 Fields — take your bonus:',
      plant_pick: '🌱 Tap a seed to plant it:',
      plant_plot: '🌱 Tap a plot on your farm (or a button) to plant there — wheat takes 3 vertical squares:',
      tend_pick: '💧 Tap a crop to tend it:',
      clear_forest: '🪓 Tap a forest to clear it:',
      build_pick_plot: '🏠 Tap where the building goes (2×2):',
      trading_pay: '🤝 Trading Post — how do you pay?',
      fh_build: '🏡 Farmhouse — build from the Workshop at the row cost, or take 1 coin:',
      fh_upgrade: '🏡 Farmhouse — you gained a wheat seed; upgrade a seed:',
      fh_choice: '🏡 Farmhouse — pay 1 coin for +1 water, or take +2 fertilizer:',
      fh_field: '🏡 Farmhouse — take one field action:',
    };
    html = `<div class="hv-prompt">${escapeHtml(prompts[kind] || '👆 Choose an action:')}</div>` +
      (b.pending_options || []).filter(o => o.enabled).map(o => `<button class="hv-choice" id="hvAct" data-act="${escapeHtml(o.id)}"><b>${escapeHtml(o.label)}</b></button>`).join('');
  }
  actions.innerHTML = html;

  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player && !HV_.replaying) show('hvJoin'); else hide('hvJoin');
  if (lobby && b.is_player && !HV_.replaying) show('hvNpc'); else hide('hvNpc');
  if (lobby && b.is_player && !HV_.replaying) show('hvStart'); else hide('hvStart');
  if (b.phase === 'game_end' && !HV_.replaying) show('hvRematch'); else hide('hvRematch');
  if (lobby && !HV_.replaying) show('hvHowTo'); else hide('hvHowTo');
  if (lobby && !HV_.replaying) show('hvHowToOfficial'); else hide('hvHowToOfficial');
  const log = document.getElementById('hvLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
  if (flightSrc) hvFlights(b, flightSrc);
  HV_.prevBoard = b;
  HV_.anim = false;
}

async function hvMove(action, extra) {
  if (HV_.pending || HV_.replaying) return; // locked while NPC ticks through
  HV_.pending = true;
  const body = Object.assign({chat_id: HV_.chat_id, action: action, init_data: HV_.init}, extra || {});
  let r;
  try { r = await hvApi('/api/harvest/move', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}); }
  catch (e) { HV_.pending = false; hvLog('⛔ move failed'); return; }
  HV_.pending = false;
  if (r.error) hvLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // No event log to defer: each frame's board log is as of that
    // step, so it narrates the ticks without spoiling the next one.
    hvReplay(r.npc_replay, r.game);
    return;
  }
  if (r.game || r.board) {
    HV_.anim = true; HV_.board = r.game || r.board; hvRender();
  }
  else hvRefresh();
}

// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC steps; HV_.replaying locks input and suppresses the poll.
// sig is cleared per frame and on done: hvRender's anti-flicker
// guard would otherwise skip the final repaint (final board ==
// last frame) and leave the "NPC is playing" line and locked UI up.
function hvReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { HV_.board = b; HV_.sig = ''; },
    render: () => { HV_.anim = true; hvRender(); },
    maxTotalMs: HV_REPLAY_MAX_MS,
    onStart: () => { HV_.replaying = true; },
    onDone: () => { HV_.replaying = false; HV_.sig = ''; }
  });
}

async function hvRefresh() {
  if (!HV_.chat_id || HV_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(HV_.chat_id) + '&init_data=' + encodeURIComponent(HV_.init);
  let r;
  try { r = await hvApi('/api/harvest/game' + q); }
  catch (e) { hvLoadError(); return; }
  if (r.game) {
    HV_.board = r.game;
    try { hvRender(); } catch (e) { hvLoadError(); }
  } else hvLoadError();
}

function hvSchedule() {
  if (HV_.retry) clearTimeout(HV_.retry);
  HV_.retry = setTimeout(hvLoad, window.retryMs(HV_));
}
// Never leave a blank panel (Solstis FB-0355 pattern): any load
// failure shows a message and retries.
function hvLoadError() {
  if (!HV_.board) {
    document.getElementById('hvTurn').textContent =
      '🌾 Harvest — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  hvSchedule();
}

async function hvSelect(chat_id) {
  if (!chat_id) return;
  HV_.chat_id = chat_id;
  if (HV_.timer) clearInterval(HV_.timer);
  HV_.timer = setInterval(hvRefresh, 3000);
  await hvRefresh();
}

async function hvLoad() {
  const tg = tgInit();
  // FB-0227: only load when this game's panel is the routed one (Café
  // Baras pattern) — otherwise opening e.g. Flip 7 (startapp=<chat>)
  // would fall through to creating a Harvest game in that chat.
  const route = String(tg.start || new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('harvest') && document.getElementById('harvest').classList.contains('hidden')) return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router loaded, and
  // say we are loading straight away.
  document.getElementById('harvest').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'harvest'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('hvTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  HV_.init = tg.init;
  if (!HV_.board) {
    document.getElementById('hvTurn').textContent =
      '🌾 Harvest — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = hvChatId(tg.start) || hvChatId(qp.get('app')) || parseInt(qp.get('chat_id'), 10) || hvChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await hvApi('/api/harvest/mygames?init_data=' + encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) || mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await hvSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await hvApi('/api/harvest/game?chat_id=' + encodeURIComponent(pref) + '&init_data=' + encodeURIComponent(tg.init));
      if (spec.ok) await hvSelect(pref);
      else {
        const cr = await hvApi('/api/harvest/create', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await hvSelect(cr.game.chat_id || pref);
        else { hvLog('⛔ ' + (cr.error || 'create failed')); hvLoadError(); }
      }
    } else document.getElementById('hvTurn').textContent = 'Send /harvest in a chat to start.';
  } catch (e) { hvLoadError(); }
}

function hvWire() {
  const join = document.getElementById('hvJoin');
  if (join) join.addEventListener('click', () => hvMove('join'));
  const npc = document.getElementById('hvNpc');
  if (npc) npc.addEventListener('click', () => hvMove('join_npc'));
  const start = document.getElementById('hvStart');
  if (start) start.addEventListener('click', () => hvMove('start'));
  const rematch = document.getElementById('hvRematch');
  if (rematch) rematch.addEventListener('click', () => hvMove('rematch'));
  const openHowTo = url => () => {
    try {
      if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
        Telegram.WebApp.openLink(url);
      else window.open(url, '_blank');
    } catch (e) { window.open(url, '_blank'); }
  };
  const howto = document.getElementById('hvHowTo');
  if (howto) howto.addEventListener('click', openHowTo(HV_HOW_TO_PLAY_URL));
  const howtoOfficial = document.getElementById('hvHowToOfficial');
  if (howtoOfficial) howtoOfficial.addEventListener(
    'click', openHowTo(HV_HOW_TO_PLAY_OFFICIAL_URL));
  // FB-0248: tap a workshop building tile on the board to build it.
  const board = document.getElementById('hvBoard');
  if (board) board.addEventListener('click', ev => {
    const space = ev.target.closest('[data-hv-space]');
    if (space) { hvMove('place', {space_id: space.dataset.hvSpace}); return; }
    const target = ev.target.closest('[data-hv-act]');
    if (target) hvMove('act', {choice: target.dataset.hvAct});
  });
  const actions = document.getElementById('hvActions');
  if (actions) actions.addEventListener('click', ev => {
    const btn = ev.target.closest('button');
    if (!btn) return;
    if (btn.id.startsWith('hvSun')) hvMove('pick_sunrise', {index: parseInt(btn.id.slice(5), 10)});
    else if (btn.id === 'hvPlace') hvMove('place', {space_id: btn.dataset.space});
    else if (btn.id === 'hvAct') hvMove('act', {choice: btn.dataset.act});
  });
}

hvWire();
hvLoad();
