// 7 Wonders Duel Mini App (FB-0336).  Prefix sw (checked
// against every other game script/callback prefix: sw was
// free).  Board is the UI: tap an accessible pyramid card,
// then Build / Discard / Wonder / Prepare chips (<=4); Wonder
// mode highlights your unbuilt Wonders to tap.  Draft Wonders,
// Pantheon Divinities, Progress tokens and Senate Chambers are
// tapped on the board; other pending choices are chips.
// Card faces are the real printed cards (FB-0341), sliced
// from a Tabletop Simulator workshop mod; see SW_ART below.
const SW_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  sel: null, wonderMode: false, prevBoard: null, snapMem: {}};
const SW_REPLAY_MAX_MS = 9000;
const SW_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/sevenwondersduel/rulebook.pdf';
// FB-0337: tutorial videos + expansion rulebooks.
const SW_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=v6CQFd4Enf0';
const SW_HOW_TO_AGORA_URL = 'https://www.youtube.com/watch?v=6RGu0WhPhMA';
const SW_HOW_TO_PANTHEON_URL = 'https://www.youtube.com/watch?v=1wG34BYnd1U';
const SW_RULEBOOK_PANTHEON_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/sevenwondersduel/rulebook-pantheon.pdf';
const SW_RULEBOOK_AGORA_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/sevenwondersduel/rulebook-agora.pdf';
const SW_COLORS = {brown: '#8a5a33', grey: '#9aa0a6',
  blue: '#2f6fb2', green: '#3d8b4f', yellow: '#d9a514',
  red: '#b23a2f', purple: '#7a4a9e', temple: '#c8b280',
  white: '#e8e4da', black: '#333'};
const SW_MYTH = {greek: '🏺', phoenician: '🐚',
  mesopotamian: '🦁', egyptian: '🐈', roman: '🦅'};
// Real card art (FB-0341): sprite sheets sliced from the
// Tabletop Simulator workshop mod 2115173088 (see
// sources/sevenwondersduel/tts/README.md).  Index into
// the sheet grid, row-major.
const SW_SHEETS = {
  cards: {file: 'sevenwondersduel-cards.webp', cols: 10, rows: 12},
  div: {file: 'sevenwondersduel-divinities.webp', cols: 9, rows: 2},
  wonders: {file: 'sevenwondersduel-wonders.webp', cols: 5, rows: 4},
  tokens: {file: 'sevenwondersduel-tokens.webp', cols: 6, rows: 4},
  decrees: {file: 'sevenwondersduel-decrees.webp', cols: 8, rows: 2},
};
const SW_ART = {
  cards: {lumber_yard: 0, logging_camp: 1, clay_pool: 2, clay_pit: 3, quarry: 4, stone_pit: 5, glassworks: 6, press: 7, guard_tower: 8, stable: 9, garrison: 10, palisade: 11, workshop: 12, apothecary: 13, scriptorium: 14, pharmacist: 15, theater: 16, altar: 17, baths: 18, stone_reserve: 19, clay_reserve: 20, wood_reserve: 21, tavern: 22, sawmill: 23, brickyard: 24, shelf_quarry: 25, glass_blower: 26, drying_room: 27, walls: 28, horse_breeders: 29, barracks: 30, archery_range: 31, parade_ground: 32, library: 33, dispensary: 34, school: 35, laboratory: 36, tribunal: 37, statue: 38, temple: 39, aqueduct: 40, rostrum: 41, forum: 42, caravansery: 43, customs_house: 44, brewery: 45, arsenal: 46, courthouse: 47, fortifications: 48, siege_workshop: 49, circus: 50, academy: 51, study: 52, university: 53, observatory: 54, palace: 55, town_hall: 56, obelisk: 57, gardens: 58, pantheon_card: 59, senate_card: 60, chamber_of_commerce: 61, port: 62, armory: 63, lighthouse: 64, arena: 65, merchants_guild: 66, shipowners_guild: 67, builders_guild: 68, magistrates_guild: 69, scientists_guild: 70, moneylenders_guild: 71, tacticians_guild: 72, grand_temple_greek: 73, grand_temple_phoenician: 74, grand_temple_mesopotamian: 75, grand_temple_egyptian: 76, grand_temple_roman: 77, politician_left_0: 78, politician_left_1: 79, politician_middle_0: 80, politician_middle_1: 81, politician_middle_2: 82, politician_right_0: 83, politician_right_1: 84, conspirator_0: 85, conspirator_1: 86, conspirator_2: 87, conspirator_3: 88, conspirator_4: 89, conspirator_5: 90, espionage: 91, broken_blue: 92, extortion: 93, steal_resource_card: 94, decree_move: 95, obscurantism: 96, senate_place: 97, free_structure: 98, sabotage: 99, broken_yellow: 100, treason: 101, turn_of_events: 102, half_coins: 103, coercion: 104, senate_remove: 105, senate_coins: 106, back_age1: 107, back_age2: 108, back_age3: 109, back_guild: 110, back_temple: 111, back_senator: 112, back_conspiracy: 113},
  div: {aphrodite: 0, hades: 1, zeus: 2, astarte: 3, baal: 4, tanit: 5, enki: 6, ishtar: 7, nisaba: 8, anubis: 9, isis: 10, ra: 11, mars: 12, minerva: 13, neptune: 14, gate: 15, back_divinity: 16},
  wonders: {appian_way: 0, circus_maximus: 1, colossus: 2, great_library: 3, great_lighthouse: 4, hanging_gardens: 5, mausoleum: 6, piraeus: 7, pyramids: 8, sphinx: 9, statue_of_zeus: 10, temple_of_artemis: 11, sanctuary: 12, divine_theater: 13, curia_julia: 14, knossos: 15, back_wonder: 16},
  tokens: {agriculture: 0, architecture: 1, economy: 2, law: 3, masonry: 4, mathematics: 5, philosophy: 6, strategy: 7, theology: 8, urbanism: 9, mysticism: 10, poliorcetics: 11, engineering: 12, corruption: 13, organized_crime: 14, myth_phoenician: 15, myth_egyptian: 16, myth_roman: 17, myth_greek: 18, myth_mesopotamian: 19, offering_3: 20, offering_4: 21, offering_2: 22},
  decrees: {ignore_yellow: 0, ignore_red: 1, ignore_green: 2, ignore_wonder: 3, coin_blue: 4, coin_green: 5, coin_yellow: 6, coin_red: 7, coin_wonder: 8, trade_discount_brown: 9, trade_discount_grey: 10, blue_plus2: 11, swords: 12, discard_plus2: 13, chain_steal: 14, conspirator_again: 15},
};

function swLog(s) {
  const e = document.getElementById('swLog');
  if (e) e.textContent += s + '\n';
}
function swApi(path, opts) { return window.apiJson(path, opts); }
function swChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('sevenwondersduel'))
    s = s.slice('sevenwondersduel'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function swOption(b, id) {
  return (b.pending_options || [])
    .find(o => o.id === id && o.enabled !== false);
}
function swCanAct(b) {
  if (SW_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null &&
    b.actor === b.me;
}
function swCan(b, id) {
  return !!(swCanAct(b) && swOption(b, id));
}
function swMeta(b, cid) { return (b.cards || {})[cid] || {}; }

// Inline sprite style for one cell of a sheet, or '' when the
// id has no real art (caller falls back to the CSS face).
function swArtStyle(sheet, id) {
  const sh = SW_SHEETS[sheet];
  const idx = (SW_ART[sheet] || {})[id];
  if (!sh || idx === undefined) return '';
  const col = idx % sh.cols;
  const row = Math.floor(idx / sh.cols);
  const x = sh.cols > 1 ? (col / (sh.cols - 1) * 100) : 0;
  const y = sh.rows > 1 ? (row / (sh.rows - 1) * 100) : 0;
  return `background-image:url(/assets/sevenwondersduel/images/` +
    `${sh.file});background-size:${sh.cols * 100}% ` +
    `${sh.rows * 100}%;background-position:${x.toFixed(3)}% ` +
    `${y.toFixed(3)}%`;
}
function swCard(b, cid, act, cls) {
  const m = swMeta(b, cid);
  const art = swArtStyle('cards', cid);
  const open = `<div class="sw-card ${cls || ''}${act ? ' sw-clickable' : ''}"` +
    ` data-sw-cid="${escapeHtml(cid)}" title="${escapeHtml(m.label || cid)}"` +
    (act ? ` data-sw-act="${escapeHtml(act)}"` : '');
  if (art) return open + ` style="${art}"></div>`;
  const col = SW_COLORS[m.color] || '#666';
  return open + '>' +
    `<div class="sw-band" style="background:${col}">` +
    `${escapeHtml(m.effect || '')}</div>` +
    `<div class="sw-cname">${escapeHtml(m.name || cid)}</div>` +
    `<div class="sw-ccost">${escapeHtml(m.cost_label || '')}</div>` +
    '</div>';
}
function swBack(token, cls, back) {
  let badge = '';
  if (token && token.kind === 'mythology')
    badge = '<span class="sw-badge sw-tokenart" style="' +
      swArtStyle('tokens', 'myth_' + token.myth) + '"></span>';
  if (token && token.kind === 'offering')
    badge = '<span class="sw-badge sw-tokenart" style="' +
      swArtStyle('tokens', 'offering_' + token.value) +
      '"></span>';
  const art = swArtStyle('cards', 'back_' + (back || 'age1'));
  if (art)
    return `<div class="sw-card sw-back ${cls || ''}" ` +
      `style="${art}">${badge}</div>`;
  return `<div class="sw-card sw-back ${cls || ''}">🏛️${badge}</div>`;
}

function swTrack(b) {
  let cells = '';
  for (let pos = -9; pos <= 9; pos++) {
    const zone = Math.abs(pos) >= 9 ? 'sw-cap'
      : Math.abs(pos) >= 6 ? 'sw-z10'
      : Math.abs(pos) >= 3 ? 'sw-z5'
      : Math.abs(pos) >= 1 ? 'sw-z2' : 'sw-z0';
    const token = (Math.abs(pos) === 3 || Math.abs(pos) === 6)
      ? b.military_tokens[pos > 0 ? '1' : '0']
        [Math.abs(pos) === 3 ? 'inner' : 'outer'] : false;
    cells += `<span class="sw-cell ${zone}">` +
      (pos === b.conflict ? '♟️'
        : pos === b.minerva ? '🦉'
        : Math.abs(pos) === 9 ? '🏰'
        : token ? '🪙' : '') + '</span>';
  }
  return `<div class="sw-track" title="Conflict pawn">${cells}</div>`;
}

function swProgress(b) {
  if (!(b.progress_board || []).length) return '';
  return '<div class="sw-progress">' + b.progress_board.map(t => {
    const act = swCan(b, 'pick_' + t) ? 'pick_' + t : '';
    return `<span class="sw-token${act ? ' sw-clickable sw-target' : ''}"` +
      (act ? ` data-sw-act="${act}"` : '') +
      ` title="${escapeHtml(b.progress_meta[t] || t)}">` +
      '<span class="sw-tokenart sw-progart" style="' +
      swArtStyle('tokens', t) + '"></span>' +
      escapeHtml((b.progress_meta[t] || t).split(' — ')[0]) +
      '</span>';
  }).join('') + '</div>';
}

function swPantheon(b) {
  if (!b.options.pantheon || b.phase === 'lobby') return '';
  const cells = (b.pantheon || []).map((sp, s) => {
    if (!sp) return '<div class="sw-div sw-empty">·</div>';
    let act = '';
    if (swCan(b, 'activate_' + s)) act = 'activate_' + s;
    else if (swCan(b, 'pick_' + s)) act = 'pick_' + s;
    const label = sp.card === 'gate' ? '🚪 Gate'
      : sp.face_up ? escapeHtml((sp.label || '').split(' — ')[0])
      : (SW_MYTH[sp.myth] || '✨') + ' ?';
    const artId = sp.card === 'gate' ? 'gate'
      : sp.face_up ? sp.card : 'back_divinity';
    const myCost = sp.costs ? sp.costs[b.me === 1 ? 1 : 0] : '';
    return `<div class="sw-div${act ? ' sw-clickable sw-target' : ''}"` +
      (act ? ` data-sw-act="${act}"` : '') +
      ` title="${escapeHtml(sp.label || 'Divinity')}">` +
      '<div class="sw-divart" style="' +
      swArtStyle('div', artId) + '"></div>' +
      `<div>${label}</div><div class="sw-divcost">${myCost}🪙</div></div>`;
  }).join('');
  return `<div class="sw-pantheon">${cells}</div>`;
}

function swSenate(b) {
  if (!b.options.agora || b.phase === 'lobby') return '';
  const cells = (b.senate || []).map((ch, i) => {
    let act = '';
    if (swCan(b, 'place_' + i)) act = 'place_' + i;
    else if (swCan(b, 'pick_' + i)) act = 'pick_' + i;
    const ctrl = ch.controller === null ? ''
      : ch.controller === b.me ? ' sw-mine' : ' sw-theirs';
    return `<div class="sw-chamber${ctrl}` +
      (act ? ' sw-clickable sw-target' : '') + '"' +
      (act ? ` data-sw-act="${act}"` : '') +
      ` title="${escapeHtml(ch.face_up
        ? (ch.decrees || []).join('; ') : 'Decree face down')}">` +
      `<div class="sw-chhead">${ch.section} · ${ch.vp}⭐</div>` +
      `<div>🔵${ch.cubes[0]} 🔴${ch.cubes[1]}</div>` +
      (ch.face_up
        ? '<div class="sw-decrees">' +
          (ch.decree_ids || []).map(d =>
            '<span class="sw-decreeart" style="' +
            swArtStyle('decrees', d) + '"></span>').join('') +
          '</div>' +
          `<div class="sw-decree">${escapeHtml(
            (ch.decrees || []).join(' + '))}</div>`
        : `<div class="sw-decree">📜 ${'?'.repeat(
            ch.decree_count || 1)}</div>`) +
      '</div>';
  }).join('');
  return `<div class="sw-senate">${cells}</div>`;
}

function swStructure(b) {
  if (b.phase === 'lobby' || b.step === 'draft') return '';
  let html = '<div class="sw-structure">';
  (b.structure || []).forEach((row, r) => {
    html += '<div class="sw-row">';
    row.forEach((slot, i) => {
      if (slot.taken) {
        html += '<div class="sw-card sw-gone"></div>';
        return;
      }
      if (!slot.face_up) {
        html += swBack(slot.token, '', slot.back);
        return;
      }
      const sel = SW_.sel && SW_.sel.r === r && SW_.sel.i === i;
      const act = slot.accessible && swCanAct(b) &&
        !b.pending_kind ? `sel_${r}_${i}` : '';
      html += swCard(b, slot.card, act,
        (slot.accessible ? 'sw-accessible' : 'sw-covered') +
        (sel ? ' sw-selected' : ''));
    });
    html += '</div>';
  });
  return html + '</div>';
}

function swLobby(b) {
  const options = b.options || {};
  return '<p class="sw-hint">' +
    (b.can_toggle ? 'Optional expansions' : 'Only the creator can change expansions') +
    '</p>' + ['pantheon', 'agora'].map(k =>
      `<button class="sw-chip${options[k] ? ' sw-on' : ''}"` +
      ` data-sw-act="toggle_${k}" aria-pressed="${!!options[k]}"` +
      (b.can_toggle ? '' : ' disabled') + '>' +
      (k === 'pantheon' ? 'Pantheon' : 'Agora') +
      (options[k] ? ' · On' : ' · Off') + '</button>').join('');
}

function swDraft(b) {
  if (b.step !== 'draft') return '';
  return '<div class="sw-draft">' + (b.draft_pool || []).map(w => {
    const m = (b.wonder_meta || {})[w] || {};
    const act = swCan(b, 'draft_' + w) ? 'draft_' + w : '';
    return `<div class="sw-wonder${act ? ' sw-clickable sw-target' : ''}" data-sw-wid="${escapeHtml(w)}"` +
      (act ? ` data-sw-act="${act}"` : '') +
      ` title="${escapeHtml(m.name || w)}">` +
      '<div class="sw-wart" style="' +
      swArtStyle('wonders', w) + '"></div>' +
      `<div class="sw-wname">🏛️ ${escapeHtml(m.name || w)}</div>` +
      `<div>${escapeHtml(m.cost_label || '')} · ${m.vp || 0}⭐</div></div>`;
  }).join('') + '</div>';
}

function swPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="sw-player${actor ? ' sw-current' : ''}" data-sw-player="${i}">`;
  html += '<div class="sw-phead">' +
    `<b>${actor ? '▶️ ' : ''}${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="sw-pill">⭐ ${p.score}</span>` +
    `<span class="sw-pill">🪙 ${p.coins}` +
    (p.astarte_coins ? `+${p.astarte_coins}✨` : '') + '</span>' +
    (p.science && p.science.length
      ? `<span class="sw-pill">🔬 ${p.science.length}/6</span>` : '') +
    (p.offerings && p.offerings.length
      ? `<span class="sw-pill">🎁 ${p.offerings.join(',')}</span>` : '') +
    (p.mythology_tokens && p.mythology_tokens.length
      ? `<span class="sw-pill">${p.mythology_tokens
          .map(m => SW_MYTH[m]).join('')}</span>` : '') +
    (p.conspiracies && p.conspiracies.length
      ? `<span class="sw-pill">🕵️ ${p.conspiracies
          .map(c => c.triggered ? '✔' : c.prepared ? '●' : '○')
          .join('')}</span>` : '') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  // Wonders: tap targets in Wonder mode.
  if ((p.wonders || []).length) {
    html += '<div class="sw-wonders">' + p.wonders.map(w => {
      let act = '';
      if (me && SW_.wonderMode && SW_.sel)
        act = `wonder_${SW_.sel.r}_${SW_.sel.i}_${w.id}`;
      const can = act && swCan(b, act);
      return `<span class="sw-wchip${w.built ? ' sw-built' : ''}` +
        (w.removed ? ' sw-removed' : '') +
        (can ? ' sw-clickable sw-target' : '') +
        `" data-sw-wid="${escapeHtml(w.id)}"` +
        (can ? ` data-sw-act="${act}"` : '') +
        ` title="${escapeHtml(w.name)} · ` +
        `${escapeHtml(w.cost_label)} · ${w.vp}⭐">` +
        '<span class="sw-wthumb" style="' +
        swArtStyle('wonders', w.id) + '"></span>' +
        `${w.built ? '✅' : w.removed ? '🚫' : '🏛️'} ` +
        `${escapeHtml(w.name.replace('The ', ''))}</span>`;
    }).join('') + '</div>';
  }
  // City grouped by colour, mini cards.
  const order = ['brown', 'grey', 'yellow', 'red', 'green',
    'blue', 'purple', 'temple', 'white', 'black'];
  const city = (p.city || []).slice().sort((a, c) =>
    order.indexOf(swMeta(b, a).color) -
    order.indexOf(swMeta(b, c).color));
  if (city.length)
    html += '<div class="sw-city">' + city.map(cid =>
      swCard(b, cid, '', 'sw-mini')).join('') + '</div>';
  if ((p.progress || []).length)
    html += '<div class="sw-prow">' + p.progress.map(t =>
      `<span class="sw-token" title="${escapeHtml(
        b.progress_meta[t] || t)}">` +
      '<span class="sw-tokenart sw-progart" style="' +
      swArtStyle('tokens', t) + '"></span>' + escapeHtml(
        (b.progress_meta[t] || t).split(' — ')[0]) + '</span>'
    ).join('') + '</div>';
  // Activated Divinities and Conspiracies, real faces where
  // the viewer may see them (own / triggered), back otherwise.
  if ((p.divinities || []).length)
    html += '<div class="sw-city">' + p.divinities.map(d =>
      '<span class="sw-divthumb" title="' + escapeHtml(
        (b.divinity_meta || {})[d] || d) + '" style="' +
      swArtStyle('div', d) + '"></span>').join('') + '</div>';
  if ((p.conspiracies || []).length)
    html += '<div class="sw-city">' + p.conspiracies.map(c =>
      '<span class="sw-card sw-mini" title="' + escapeHtml(
        c.label || 'Conspiracy') + '" style="' +
      swArtStyle('cards', c.id || 'back_conspiracy') + '">' +
      (c.triggered ? '<span class="sw-badge">✔</span>'
        : c.prepared ? '<span class="sw-badge">●</span>' : '') +
      '</span>').join('') + '</div>';
  return html + '</div>';
}

function swHint(b) {
  if (!swCanAct(b)) return '';
  if (b.step === 'draft') return '🏛️ Tap a Wonder to draft it.';
  if (b.pending_kind)
    return '👉 ' + (b.pending_why || 'Choose') + ' — tap on the board or a chip.';
  if (SW_.wonderMode) return '🏛️ Tap one of your Wonders to construct it.';
  if (SW_.sel) {
    const {r, i} = SW_.sel;
    const meta = swMeta(b, b.structure[r][i].card);
    return [meta.name, meta.effect, 'Tap again to deselect'].filter(Boolean).join(' · ');
  }
  return '🃏 Tap an accessible card' +
    (b.options.pantheon && b.age >= 2
      ? ', or a Divinity to activate it.' : '.');
}

// Options already reachable by tapping the board: draft Wonder
// cards, Pantheon spaces, Senate chambers, and -- once a
// structure card is tapped (sel_) -- its Build/Discard/Wonder/
// Prepare chips.  Rendering those chips for every accessible
// card up front flooded the board (FB-0336 proof screenshot).
// Offering-discount activations (activate_N_offV) stay as chips:
// the Pantheon tap itself only fires the base activation.
function swBoardOption(id) {
  return /^(draft_|activate_\d+$|place_\d+$)/.test(id) ||
    /^(build|discard|prepare)_\d+_\d+$/.test(id) ||
    /^wonder_\d+_\d+_/.test(id) ||
    (id.startsWith('pick_') && /^\d+$/.test(id.slice(5)));
}

// Hand->board flights: pyramid card -> city, drafted Wonder ->
// player wonders.  Diff prev vs new board; source snaps are
// captured before the rebuild (snapMem keeps them a step longer).
function swFlights(b, snaps) {
  const prev = SW_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  (b.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    const oldCity = new Set(q.city || []);
    (p.city || []).filter(cid => !oldCity.has(cid)).forEach(cid => {
      const dest = document.querySelector(
        `#swPlayers [data-sw-player="${i}"] .sw-city [data-sw-cid="${cid}"]`);
      FX.flyTo(dest, snaps['c:' + cid]);
    });
    const oldW = new Set((q.wonders || []).map(w => w.id));
    (p.wonders || []).filter(w => !oldW.has(w.id)).forEach(w => {
      const dest = document.querySelector(
        `#swPlayers [data-sw-player="${i}"] [data-sw-wid="${w.id}"]`);
      FX.flyTo(dest, snaps['w:' + w.id]);
    });
  });
}

function swRender() {
  const b = SW_.board;
  if (!b) return;
  if (SW_.sel && (!swCanAct(b) || b.pending_kind ||
      !swOption(b, `discard_${SW_.sel.r}_${SW_.sel.i}`))) {
    SW_.sel = null;
    SW_.wonderMode = false;
  }
  const sig = JSON.stringify(b) + '|' + SW_.replaying + '|' +
    JSON.stringify(SW_.sel) + '|' + SW_.wonderMode;
  if (sig === SW_.sig) return;
  SW_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  Object.assign(SW_.snapMem,
    Object.fromEntries(Object.entries(
      FX.snap('#swMain [data-sw-cid]', 'data-sw-cid'))
      .map(([k, v]) => ['c:' + k, v])),
    Object.fromEntries(Object.entries(
      FX.snap('#swMain [data-sw-wid]', 'data-sw-wid'))
      .map(([k, v]) => ['w:' + k, v])));
  const flightSnaps = SW_.snapMem;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🏛️ 7 Wonders Duel' +
    (SW_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (swCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  const lobby = b.phase === 'lobby';
  const seats = renderTableControls('sw', b, SW_.replaying);
  document.getElementById('swTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="sw-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins — ' +
        escapeHtml(b.win_reason || '') + '</b>' +
        (b.players || []).map(pl =>
          `<div>${escapeHtml(pl.name)}: ⭐ ${pl.score}</div>`
        ).join('') + '</div>'
      : seats;
  document.getElementById('swMain').innerHTML = lobby ? swLobby(b) :
    swDraft(b) + swTrack(b) + swProgress(b) +
    swPantheon(b) + swStructure(b) + swSenate(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('swPlayers').innerHTML = lobby ? '' :
    order.map(i => swPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (lobby || b.phase === 'game_end') {
    html = '';
  } else if (SW_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!swCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="sw-hint">' + escapeHtml(swHint(b)) + '</p>';
    if (SW_.sel && !b.pending_kind) {
      const {r, i} = SW_.sel;
      const chips = [];
      if (swOption(b, `build_${r}_${i}`))
        chips.push([`build_${r}_${i}`,
          swOption(b, `build_${r}_${i}`).label]);
      const discard = swOption(b, `discard_${r}_${i}`);
      chips.push([discard.id, discard.label]);
      const wonderOpts = (b.pending_options || []).filter(o =>
        o.id.startsWith(`wonder_${r}_${i}_`));
      if (wonderOpts.length)
        chips.push(['wondermode', '🏛️ Construct a Wonder…']);
      if (swOption(b, `prepare_${r}_${i}`))
        chips.push([`prepare_${r}_${i}`, '🕵️ Prepare Conspiracy']);
      html += chips.map(([id, label]) =>
        `<button class="sw-chip" data-sw-act="${id}">` +
        escapeHtml(label) + '</button>').join('');
    } else {
      // Pending choices + triggers + offering activations.
      (b.pending_options || [])
        .filter(o => !swBoardOption(o.id))
        .forEach(o => {
          html += `<button class="sw-chip" data-sw-act="${o.id}"` +
            (o.enabled === false ? ' disabled' : '') + '>' +
            escapeHtml(o.label) + '</button>';
        });
    }
  }
  document.getElementById('swActions').innerHTML = html;
  const log = document.getElementById('swLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id);
    if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id);
    if (e) e.classList.add('hidden'); };
  if (b.phase === 'game_end' && !SW_.replaying) show('swRematch');
  else hide('swRematch');
  show('swRulebook');
  show('swHowTo');
  // Expansion tutorials/rulebooks in the lobby (FB-0337);
  // during play only the base pair stays, to save space.
  if (lobby) {
    show('swHowToPantheon'); show('swHowToAgora');
    show('swRulebookPantheon'); show('swRulebookAgora');
  } else {
    hide('swHowToPantheon'); hide('swHowToAgora');
    hide('swRulebookPantheon'); hide('swRulebookAgora');
  }
  swFlights(b, flightSnaps);
  SW_.prevBoard = b;
}

async function swMove(action, extra) {
  if (SW_.pending || SW_.replaying) return;
  SW_.pending = true;
  const body = Object.assign({chat_id: SW_.chat_id,
    action: action, init_data: SW_.init}, extra || {});
  let r;
  try {
    r = await swApi('/api/sevenwondersduel/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { SW_.pending = false; swLog('⛔ move failed'); return; }
  SW_.pending = false;
  SW_.sel = null;
  SW_.wonderMode = false;
  if (r.error) swLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    swReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { SW_.board = r.game || r.board; swRender(); }
  else swRefresh();
}
function swReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { SW_.board = b; },
    render: swRender,
    maxTotalMs: SW_REPLAY_MAX_MS,
    onStart: () => { SW_.replaying = true; },
    onDone: () => { SW_.replaying = false; }});
}
async function swRefresh() {
  if (!SW_.chat_id || SW_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(SW_.chat_id) +
    '&init_data=' + encodeURIComponent(SW_.init);
  let r;
  try { r = await swApi('/api/sevenwondersduel/game' + q); }
  catch (e) { swLoadError(); return; }
  if (r.game) {
    SW_.board = r.game;
    try { swRender(); } catch (e) { swLoadError(); }
  } else swLoadError();
}
function swSchedule() {
  if (SW_.retry) clearTimeout(SW_.retry);
  SW_.retry = setTimeout(swLoad, window.retryMs(SW_));
}
// Never-blank loader: any load failure shows a message and
// retries, instead of an empty Mini App (FB-0355 pattern).
function swLoadError() {
  if (!SW_.board) {
    document.getElementById('swTurn').textContent =
      '🏛️ 7 Wonders Duel — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  swSchedule();
}
async function swSelect(chat_id) {
  if (!chat_id) return;
  SW_.chat_id = chat_id;
  if (SW_.timer) clearInterval(SW_.timer);
  SW_.timer = setInterval(swRefresh, 3000);
  await swRefresh();
}
async function swLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('sevenwondersduel') &&
      document.getElementById('sevenwondersduel').classList.contains('hidden'))
    return;
  // Never-blank loader (FB-0355 Solstis pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request used to leave a blank panel, no hint at all.
  document.getElementById('sevenwondersduel').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'sevenwondersduel'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('swTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  SW_.init = tg.init;
  if (!SW_.board) {
    document.getElementById('swTurn').textContent =
      '🏛️ 7 Wonders Duel — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = swChatId(tg.start) || swChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || swChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await swApi('/api/sevenwondersduel/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await swSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await swApi('/api/sevenwondersduel/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await swSelect(pref);
      else {
        const cr = await swApi('/api/sevenwondersduel/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await swSelect(cr.game.chat_id || pref);
        else { swLog('⛔ ' + (cr.error || 'create failed')); swLoadError(); }
      }
    } else document.getElementById('swTurn').textContent =
      'Send /sevenwondersduel in a chat to start.';
  } catch (e) { swLoadError(); }
}
function swOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp &&
        Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function swWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('swJoin', () => swMove('join'));
  on('swNpc', () => swMove('join_npc'));
  on('swStart', () => swMove('start'));
  on('swRematch', () => swMove('rematch'));
  on('swRulebook', () => swOpen(SW_RULEBOOK_URL));
  on('swHowTo', () => swOpen(SW_HOW_TO_PLAY_URL));
  on('swHowToPantheon', () => swOpen(SW_HOW_TO_PANTHEON_URL));
  on('swHowToAgora', () => swOpen(SW_HOW_TO_AGORA_URL));
  on('swRulebookPantheon', () => swOpen(SW_RULEBOOK_PANTHEON_URL));
  on('swRulebookAgora', () => swOpen(SW_RULEBOOK_AGORA_URL));
  ['swMain', 'swPlayers', 'swActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-sw-act]');
      if (!target || target.disabled) return;
      const act = target.dataset.swAct;
      if (act.startsWith('sel_')) {
        const [, r, i] = act.split('_').map(Number);
        SW_.sel = SW_.sel && SW_.sel.r === r && SW_.sel.i === i
          ? null : {r, i};
        SW_.wonderMode = false;
        SW_.sig = '';
        swRender();
        return;
      }
      if (act === 'wondermode') {
        SW_.wonderMode = true;
        SW_.sig = '';
        swRender();
        return;
      }
      if (act.startsWith('toggle_')) {
        swMove(act);
        return;
      }
      swMove('act', {choice: act});
    });
  });
}
swWire();
swLoad();
