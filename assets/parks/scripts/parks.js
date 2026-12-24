// Parks (2nd edition) Mini App (FB-0331).  Prefix pk (verified
// unique across the shared page).  Board-is-UI: tap a trail site
// (hiker selector pills choose which hiker), tap Trail's End
// spaces, Park/Gear/Canteen cards and Campsite actions; only
// small choices (trade/photo resource, passion reward, end turn)
// stay as buttons.
const PK_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false, hiker: 0,
  prevBoard: null, snapMem: {}};
const PK_REPLAY_MAX_MS = 9000;
// FB-0331: tutorial Annalisa linked for the 🎥 How to play button.
const PK_HOW_TO_PLAY_URL =
  'https://www.youtube.com/watch?v=J8tr_h1S2EY';
const PK_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/parks/rulebook.pdf';
const PK_RES = [['mountain', '⛰️'], ['forest', '🌲'], ['sun', '☀️'],
  ['water', '💧'], ['wildlife', '🦬']];
const PK_SITE = {
  forest: ['🌲', 'Forest'], mountain: ['⛰️', 'Mountain'],
  sun: ['☀️☀️', '2 Sun'], water: ['💧💧', '2 Water'],
  die: ['🎲', 'Trail Die'], gear: ['🥾', 'Buy Gear'],
  photocanteen: ['📷🍶', 'Photo/Canteen'],
  trade: ['🔁🦬', 'Trade for Wildlife'],
  parks: ['🏞️', 'Parks']};
// sites.png 3x3 order.
const PK_SITE_POS = {parks: [0, 0], forest: [1, 0],
  mountain: [2, 0], sun: [0, 1], water: [1, 1], trade: [2, 1],
  photocanteen: [0, 2], die: [1, 2], gear: [2, 2]};

function pkLog(s) {
  const e = document.getElementById('pkLog');
  if (e) e.textContent += s + '\n';
}
function pkApi(path, opts) { return window.apiJson(path, opts); }
function pkChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('parks')) s = s.slice('parks'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function pkOption(b, id) {
  return (b.pending_options || []).find(
    o => o.id === id && o.enabled !== false);
}
function pkCanAct(b) { return !!(b.can_act && !PK_.replaying); }
function pkCan(b, id) { return !!(pkCanAct(b) && pkOption(b, id)); }
function pkResIcons(list) {
  const map = {mountain: '⛰️', forest: '🌲', sun: '☀️',
    water: '💧', wildlife: '🦬', die: '🎲', canteen: '🍶',
    shutterbug: '🐞', photo: '📷', parks: '🏞️'};
  return (list || []).map(x => map[x] || x).join('');
}
// Sprite helpers: parkCards 11x6 (back first), gearCards 10x4
// (back first), passionCards 10x1, sites 3x3, campsites 1x8 rows,
// seasonBonus 3x4.
function pkParkStyle(cid) {
  const idx = cid + 1, col = idx % 11, row = Math.floor(idx / 11);
  return `background-position:${(col / 10 * 100).toFixed(2)}% ` +
    `${(row / 5 * 100).toFixed(2)}%`;
}
function pkGearStyle(gid) {
  const idx = gid + 1, col = idx % 10, row = Math.floor(idx / 10);
  return `background-position:${(col / 9 * 100).toFixed(2)}% ` +
    `${(row / 3 * 100).toFixed(2)}%`;
}
function pkPassionStyle(cid) {
  return `background-position:${(cid / 9 * 100).toFixed(2)}% 0`;
}
function pkSiteStyle(site) {
  const [col, row] = PK_SITE_POS[site] || [0, 0];
  return `background-position:${col * 50}% ${row * 50}%`;
}
function pkParkCard(b, cid, act, cls, badge) {
  const card = (b.parks || {})[String(cid)] || {};
  const click = act ? ` pk-clickable" data-pk-act="${escapeHtml(act)}` : '';
  return `<div class="pk-card pk-park ${cls || ''}${click}" ` +
    `data-pk-park="${cid}" ` +
    `style="${pkParkStyle(cid)}" title="${escapeHtml(card.name || '')} ` +
    `⭐${card.vp || ''} pay ${pkResIcons(card.cost)}` +
    `${card.instant && card.instant.length
      ? ' ⚡' + pkResIcons(card.instant) : ''}">` +
    (badge ? `<span class="pk-badge">${escapeHtml(badge)}</span>` : '') +
    '</div>';
}
function pkGearCard(b, gid, act, cls) {
  const card = (b.gear_cards || {})[String(gid)] || {};
  const click = act ? ` pk-clickable" data-pk-act="${escapeHtml(act)}` : '';
  return `<div class="pk-card pk-gear ${cls || ''}${click}" ` +
    `data-pk-gear="${gid}" ` +
    `style="${pkGearStyle(gid)}" title="${escapeHtml(card.name || '')} ` +
    `☀️${card.cost || ''}"></div>`;
}
function pkPassionCard(b, cid, act, cls) {
  const card = (b.passions || {})[String(cid)] || {};
  const click = act ? ` pk-clickable" data-pk-act="${escapeHtml(act)}` : '';
  return `<div class="pk-card pk-passion ${cls || ''}${click}" ` +
    `data-pk-passion="${cid}" ` +
    `style="${pkPassionStyle(cid)}" ` +
    `title="${escapeHtml(card.name || 'Passion')}"></div>`;
}

function pkTrail(b) {
  if (b.phase !== 'play') return '';
  const me = (b.players || [])[b.me || 0] || {};
  let html = '<div class="pk-season">🍂 ' +
    escapeHtml(b.season_name || '') + ' · season bonus: ' +
    escapeHtml((b.season_bonus || {}).label || '') + '</div>';
  if (pkCanAct(b) && b.step === 'move') {
    html += '<div class="pk-hikersel">' + [0, 1].map(h => {
      const pos = (me.hikers || [])[h];
      const dis = pos >= 9 ? ' disabled' : '';
      return `<button class="pk-hikerbtn${PK_.hiker === h
        ? ' pk-on' : ''}" data-pk-hiker="${h}"${dis}>` +
        `🥾 Hiker ${h + 1}${pos >= 9 ? ' 🏁' : ''}</button>`;
    }).join('') + '</div>';
  }
  html += '<div class="pk-trail">';
  html += '<div class="pk-site pk-trailhead"><div class="pk-siteicon">' +
    '🏕️</div><div class="pk-sitelabel">Trailhead</div>' +
    pkHikersAt(b, -1) + '</div>';
  (b.trail || []).forEach((site, pos) => {
    const actId = `move_${PK_.hiker}_${pos}`;
    const act = b.step === 'move' && pkCan(b, actId) ? actId : '';
    const wea = (b.weather || [])[pos];
    html += `<div class="pk-site${act ? ' pk-target pk-clickable' : ''}"` +
      (act ? ` data-pk-act="${act}"` : '') + '>' +
      `<div class="pk-siteart" style="${pkSiteStyle(site)}"></div>` +
      `<div class="pk-sitelabel">${PK_SITE[site][0]} ` +
      `${PK_SITE[site][1]}</div>` +
      '<div class="pk-sitemarks">' +
      (wea ? (wea === 'sun' ? '☀️' : '💧') : '') +
      ((b.tents || []).includes(pos) ? '⛺' : '') +
      (b.shutterbug_site === pos ? '🐞' : '') + '</div>' +
      pkHikersAt(b, pos) + '</div>';
  });
  html += '<div class="pk-trailend"><div class="pk-sitelabel">' +
    "🏁 Trail's End</div>" + ['parks', 'photo', 'gear'].map(end => {
      const actId = `end_${PK_.hiker}_${end}`;
      const act = b.step === 'move' && pkCan(b, actId) ? actId : '';
      const label = {parks: '🏞️ Parks', photo: '📷 Photo',
        gear: '🥾 Gear'}[end];
      const first = (b.trail_end_first || {})[end] ? '' : ' ⭐first';
      return `<button class="pk-endbtn${act ? ' pk-target' : ''}"` +
        (act ? ` data-pk-act="${act}"` : ' disabled') +
        `>${label}${first}</button>`;
    }).join('') + pkHikersAt(b, 9) + '</div>';
  html += '</div>';
  // Campsite tile while camping.
  if (b.campsite !== null && b.campsite !== undefined) {
    html += '<div class="pk-campsite" style="background-position:0 ' +
      `${(b.campsite / 7 * 100).toFixed(2)}%"></div>`;
    if (b.step === 'camp' && pkCanAct(b)) {
      html += '<div class="pk-actions-row">' +
        (b.pending_options || []).map(o =>
          `<button class="pk-actbtn" data-pk-act="${escapeHtml(o.id)}"` +
          (o.enabled === false ? ' disabled' : '') + '>' +
          escapeHtml(o.label) + '</button>').join('') + '</div>';
    }
  }
  return html;
}
function pkHikersAt(b, pos) {
  let marks = '';
  (b.players || []).forEach((p, i) => {
    (p.hikers || []).forEach((h, hi) => {
      if (h === pos) {
        marks += `<span class="pk-hiker pk-hiker-${i % 5}" ` +
          `data-pk-hmark="${i}:${hi}" ` +
          `title="${escapeHtml(p.name)}">🥾</span>`;
      }
    });
  });
  if (b.teddy) {
    (b.teddy.hikers || []).forEach((h, hi) => {
      if (h === pos) marks += '<span class="pk-hiker" ' +
        `data-pk-hmark="teddy:${hi}" title="Teddy">🧸</span>`;
    });
  }
  return marks ? `<div class="pk-hikers">${marks}</div>` : '';
}

function pkMarket(b) {
  if (b.phase !== 'play') return '';
  let html = '<div class="pk-market">';
  html += '<div class="pk-market-row"><span class="pk-mlabel">' +
    `🏞️ Parks (${b.parks_left || 0})</span>`;
  (b.parks_display || []).forEach((cid, i) => {
    if (cid === null || cid === undefined) {
      html += '<div class="pk-card pk-park pk-empty"></div>';
      return;
    }
    let act = '';
    if (b.step === 'parks' && pkCan(b, `visit_${i}`)) act = `visit_${i}`;
    else if (b.step === 'parks' && pkCan(b, `reserve_${i}`)) {
      act = `reserve_${i}`;
    }
    html += pkParkCard(b, cid, act, act ? 'pk-target' : '');
  });
  html += '</div><div class="pk-market-row"><span class="pk-mlabel">' +
    `🥾 Gear (${b.gear_left || 0})</span>`;
  (b.gear_market || []).forEach((gid, i) => {
    if (gid === null || gid === undefined) {
      html += '<div class="pk-card pk-gear pk-empty"></div>';
      return;
    }
    const act = b.step === 'gearbuy' && pkCan(b, `buy_${i}`)
      ? `buy_${i}` : '';
    html += pkGearCard(b, gid, act, act ? 'pk-target' : '');
  });
  html += '</div><div class="pk-market-row"><span class="pk-mlabel">' +
    '🍶 Canteens</span>';
  (b.canteen_display || []).forEach((tok, i) => {
    if (tok === null || tok === undefined) {
      html += '<div class="pk-canteen pk-empty"></div>';
      return;
    }
    const gain = ((b.canteen_tokens || {})[String(tok)] || {}).gain;
    const act = b.step === 'photocanteen' && pkCan(b, `canteen_${i}`)
      ? `canteen_${i}` : '';
    html += `<div class="pk-canteen${act ? ' pk-target pk-clickable' : ''}" data-pk-canteen="${tok}"` +
      (act ? ` data-pk-act="${act}"` : '') + '>🍶' +
      pkResIcons(gain) + '</div>';
  });
  html += '</div></div>';
  return html;
}

function pkPlayer(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="pk-player${actor ? ' pk-current' : ''}"` +
    ` data-pk-player="${i}">`;
  html += `<div class="pk-phead"><b>${actor ? '▶️ ' : ''}` +
    `${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="pk-pill">⭐ ${p.score}</span>` +
    `<span class="pk-pill">📷 ${p.photos}</span>` +
    `<span class="pk-pill">${p.campfire ? '🔥' : '🪵'}</span>` +
    (b.shutterbug_holder === i ? '<span class="pk-pill">🐞</span>' : '') +
    (b.first_hiker === i ? '<span class="pk-pill">🥾 First</span>' : '') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  html += '<div class="pk-res">' + PK_RES.map(([res, emoji]) =>
    `<span class="pk-resspan">${emoji}${(p.resources || {})[res] || 0}` +
    '</span>').join('') + '</div>';
  html += '<div class="pk-pcards">';
  if (p.passion !== null && p.passion !== undefined) {
    html += pkPassionCard(b, p.passion, '',
      p.passion_done ? 'pk-passion-done' : '');
  } else if (me && (p.passion_choices || []).length) {
    html += (p.passion_choices || []).map(cid => {
      const act = b.step === 'passions' && pkCan(b, `passion_${cid}`)
        ? `passion_${cid}` : '';
      return pkPassionCard(b, cid, act, act ? 'pk-target' : '');
    }).join('');
  }
  (p.visited || []).forEach(cid => {
    html += pkParkCard(b, cid, '', 'pk-card-sm');
  });
  (p.reserved || []).forEach((cid, slot) => {
    const act = actor && b.step === 'parks' && pkCan(b, `visitr_${slot}`)
      ? `visitr_${slot}` : '';
    html += pkParkCard(b, cid, act,
      'pk-card-sm pk-reserved' + (act ? ' pk-target' : ''), '🔖');
  });
  (p.gear || []).forEach(gid => {
    html += pkGearCard(b, gid, '', 'pk-card-sm');
  });
  html += '</div>';
  const canteens = (p.canteens || []).map((row, r) =>
    row.map(tok => tok === null || tok === undefined ? '▫️'
      : '🍶' + pkResIcons(
        ((b.canteen_tokens || {})[String(tok)] || {}).gain)).join('') +
    ((p.canteen_filled || [])[r] ? '💧' : '')).join(' · ');
  html += `<div class="pk-canteens" data-pk-canteens="${i}">` +
    `${canteens}</div>`;
  html += '</div>';
  return html;
}

function pkLobby(b) {
  const opts = b.options || {};
  const toggle = (key, label) =>
    `<button class="pk-toggle${opts[key] ? ' pk-on' : ''}" ` +
    `data-pk-toggle="${key}">${label}: ${opts[key] ? 'on' : 'off'}` +
    '</button>';
  return '<div class="pk-lobby"><p>Parks options (tap to toggle):</p>' +
    toggle('passion_choice', '💛 Choose Passion card (deal 2, keep 1)') +
    toggle('camping', '⛺ Campfire / camping mode') +
    toggle('teddy', '🧸 Teddy Ranger') +
    '<p>2-5 players, 3 seasons. Join, toggle, then start.</p></div>';
}

// Trail/market flights: hikers fly site->site, Park/Gear cards
// fly display->player, Passion flies choice->kept, canteen
// flies display->player row; display refills pop in (no deck
// rendered to fly from).  Diff prev vs new, never load/lobby.
function pkFlights(b, snaps) {
  const prev = PK_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const hikerMove = (key, was, now) => {
    if (was === undefined || was === now) return;
    FX.flyTo(document.querySelector(`[data-pk-hmark="${key}"]`),
             snaps['h:' + key]);
  };
  (b.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    (p.hikers || []).forEach((h, hi) =>
      hikerMove(i + ':' + hi, (q.hikers || [])[hi], h));
    const oldParks = new Set((q.visited || [])
      .concat(q.reserved || []));
    (p.visited || []).concat(p.reserved || [])
      .filter(cid => !oldParks.has(cid)).forEach(cid => {
        FX.flyTo(document.querySelector(
          `[data-pk-player="${i}"] [data-pk-park="${cid}"]`),
          snaps['p:' + cid]);
      });
    const oldGear = new Set(q.gear || []);
    (p.gear || []).filter(gid => !oldGear.has(gid))
      .forEach(gid => {
        FX.flyTo(document.querySelector(
          `[data-pk-player="${i}"] [data-pk-gear="${gid}"]`),
          snaps['g:' + gid]);
      });
    if (p.passion !== null && p.passion !== undefined &&
        p.passion !== q.passion) {
      FX.flyTo(document.querySelector(
        `[data-pk-player="${i}"] [data-pk-passion="${p.passion}"]`),
        snaps['pa:' + p.passion]);
    }
    const flat = rows => (rows || []).flat()
      .filter(t => t !== null && t !== undefined);
    const oldCant = new Set(flat(q.canteens));
    flat(p.canteens).filter(t => !oldCant.has(t)).forEach(tok => {
      FX.flyTo(document.querySelector(
        `[data-pk-canteens="${i}"]`), snaps['c:' + tok]);
    });
  });
  if (b.teddy && prev.teddy)
    (b.teddy.hikers || []).forEach((h, hi) =>
      hikerMove('teddy:' + hi, (prev.teddy.hikers || [])[hi], h));
  // Refills pop in.
  const popNew = (oldList, newList, attr) => {
    const old = new Set(oldList || []);
    (newList || []).forEach(v => {
      if (v === null || v === undefined || old.has(v)) return;
      const el = document.querySelector(
        `#pkMain [${attr}="${v}"]`);
      if (el) el.classList.add('pk-pop');
    });
  };
  popNew(prev.parks_display, b.parks_display, 'data-pk-park');
  popNew(prev.gear_market, b.gear_market, 'data-pk-gear');
  popNew(prev.canteen_display, b.canteen_display,
         'data-pk-canteen');
}

function pkRender() {
  const b = PK_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + PK_.replaying + '|' + PK_.hiker;
  if (sig === PK_.sig) return;
  PK_.sig = sig;
  [['[data-pk-park]', 'data-pk-park', 'p:'],
   ['[data-pk-gear]', 'data-pk-gear', 'g:'],
   ['[data-pk-passion]', 'data-pk-passion', 'pa:'],
   ['[data-pk-hmark]', 'data-pk-hmark', 'h:'],
   ['[data-pk-canteen]', 'data-pk-canteen', 'c:']
  ].forEach(([sel, attr, pre]) => {
    Object.entries(FX.snap(sel, attr)).forEach(([k, v]) => {
      PK_.snapMem[pre + k] = v;
    });
  });
  const flightSnaps = PK_.snapMem;
  const curP = b.players[b.actor] || {};
  const myHikers = ((b.players || [])[b.me || 0] || {}).hikers || [];
  if (myHikers[PK_.hiker] >= 9 && myHikers[1 - PK_.hiker] < 9) {
    PK_.hiker = 1 - PK_.hiker;
  }
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🏞️ Parks' +
    (PK_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (pkCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('pkTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="pk-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="pk-end-line">${escapeHtml(pl.name)}: ` +
          `⭐ ${pl.score}</div>`).join('') + '</div>'
      : '';
  document.getElementById('pkMain').innerHTML =
    (b.phase === 'lobby' ? pkLobby(b) : pkTrail(b) + pkMarket(b));
  document.getElementById('pkPlayers').innerHTML =
    (b.players || []).map((p, i) => pkPlayer(b, p, i)).join('') +
    (b.teddy ? '<div class="pk-player">🧸 <b>Ranger Teddy</b>' +
      (b.shutterbug_holder === 'teddy' ? ' 🐞' : '') +
      (b.first_hiker === 'teddy' ? ' 🥾 First' : '') + '</div>' : '');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 5) + ' players, 2-5).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (PK_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!pkCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    const hints = {
      passions: 'Tap the Passion card you want to keep.',
      passion_reward: 'Passion complete! Choose your reward.',
      move: 'Tap a trail site (or Trail\'s End) for the ' +
        'selected hiker.',
      camp: '⛺ Tent! Visit the site as normal, or take a ' +
        'Campsite action.',
      parks: 'Tap a Park to visit it (or reserve one), then Done.',
      gearbuy: 'Tap a Gear card to buy it.',
      photocanteen: 'Take a Photo or gain a Canteen.',
      trade: 'Trade 1 resource for 🦬 Wildlife.',
      after: 'Use Gear / Shutterbug, or end your turn.'};
    html = '<p class="pk-hint">' +
      escapeHtml(hints[b.step] || '') + '</p>';
    // Small choices stay as buttons; board taps cover the rest.
    const boardActs = /^(move_|end_|visit|buy_\d|canteen_\d|passion_\d|camp_)/;
    const btns = (b.pending_options || []).filter(o =>
      !boardActs.test(o.id));
    html += '<div class="pk-actions-row">' + btns.map(o =>
      `<button class="pk-actbtn" data-pk-act="${escapeHtml(o.id)}"` +
      (o.enabled === false ? ' disabled' : '') + '>' +
      escapeHtml(o.label) + '</button>').join('') + '</div>';
  }
  document.getElementById('pkActions').innerHTML = html;
  const log = document.getElementById('pkLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('pkJoin'); else hide('pkJoin');
  if (lobby && b.is_player) show('pkNpc'); else hide('pkNpc');
  if (lobby && b.is_player) show('pkStart'); else hide('pkStart');
  if (b.phase === 'game_end' && !PK_.replaying) show('pkRematch');
  else hide('pkRematch');
  show('pkHowTo');
  show('pkRulebook');
  pkFlights(b, flightSnaps);
  PK_.prevBoard = b;
}

async function pkMove(action, extra) {
  if (PK_.pending || PK_.replaying) return;
  PK_.pending = true;
  const body = Object.assign({chat_id: PK_.chat_id, action: action,
    init_data: PK_.init}, extra || {});
  let r;
  try {
    r = await pkApi('/api/parks/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { PK_.pending = false; pkLog('⛔ move failed'); return; }
  PK_.pending = false;
  if (r.error) pkLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    pkReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { PK_.board = r.game || r.board; pkRender(); }
  else pkRefresh();
}
function pkReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { PK_.board = b; },
    render: pkRender,
    maxTotalMs: PK_REPLAY_MAX_MS,
    onStart: () => { PK_.replaying = true; },
    onDone: () => { PK_.replaying = false; }});
}
async function pkRefresh() {
  if (!PK_.chat_id || PK_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(PK_.chat_id) +
    '&init_data=' + encodeURIComponent(PK_.init);
  let r;
  try { r = await pkApi('/api/parks/game' + q); }
  catch (e) { pkLoadError(); return; }
  if (r.game) {
    PK_.board = r.game;
    try { pkRender(); } catch (e) { pkLoadError(); }
  } else pkLoadError();
}
function pkSchedule() {
  if (PK_.retry) clearTimeout(PK_.retry);
  PK_.retry = setTimeout(pkLoad, window.retryMs(PK_));
}
// Never-blank loader (Solstis FB-0355 pattern): any load failure
// shows a message and retries, instead of an empty Mini App.
function pkLoadError() {
  if (!PK_.board) {
    document.getElementById('pkTurn').textContent =
      '🏞️ Parks — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  pkSchedule();
}
async function pkSelect(chat_id) {
  if (!chat_id) return;
  PK_.chat_id = chat_id;
  if (PK_.timer) clearInterval(PK_.timer);
  PK_.timer = setInterval(pkRefresh, 3000);
  await pkRefresh();
}
async function pkLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('parks') &&
      document.getElementById('parks').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away -- a slow or
  // hanging first request must not leave a blank panel.
  document.getElementById('parks').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'parks'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('pkTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  PK_.init = tg.init;
  if (!PK_.board) {
    document.getElementById('pkTurn').textContent =
      '🏞️ Parks — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = pkChatId(tg.start) || pkChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || pkChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await pkApi('/api/parks/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await pkSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await pkApi('/api/parks/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await pkSelect(pref);
      else {
        const cr = await pkApi('/api/parks/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await pkSelect(cr.game.chat_id || pref);
        else pkLoadError();
      }
    } else document.getElementById('pkTurn').textContent =
      'Send /parks in a chat to start.';
  } catch (e) { pkLoadError(); }
}
function pkOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink) {
      Telegram.WebApp.openLink(url);
    } else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function pkWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('pkJoin', () => pkMove('join'));
  on('pkNpc', () => pkMove('join_npc'));
  on('pkStart', () => pkMove('start'));
  on('pkRematch', () => pkMove('rematch'));
  on('pkHowTo', () => pkOpen(PK_HOW_TO_PLAY_URL));
  on('pkRulebook', () => pkOpen(PK_RULEBOOK_URL));
  ['pkMain', 'pkPlayers', 'pkActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const toggle = ev.target.closest('[data-pk-toggle]');
      if (toggle) { pkMove(toggle.dataset.pkToggle); return; }
      const hiker = ev.target.closest('[data-pk-hiker]');
      if (hiker) {
        PK_.hiker = parseInt(hiker.dataset.pkHiker, 10);
        PK_.sig = '';
        pkRender();
        return;
      }
      const target = ev.target.closest('[data-pk-act]');
      if (target && !target.disabled) {
        pkMove('act', {choice: target.dataset.pkAct});
      }
    });
  });
}
pkWire();
pkLoad();
