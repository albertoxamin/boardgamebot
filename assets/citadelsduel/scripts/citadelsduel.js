// Citadels Duel Mini App (FB-0333).  Prefix cd (checked free
// against game_registry.py callback prefixes and other game
// scripts).  Board is the UI: tap a row/Unique tile, then tap
// the ghost cell where it lands; tap characters to keep /
// discard / call; tap a district to guard, take, steal from,
// place gold on or loot it.  Chips only for skip/done/seats/
// gold/discount (<=5) plus lobby/guide controls.
const CD_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  srcSel: null, charSel: [], discount: false,
  prevBoard: null, snapMem: {}};
const CD_REPLAY_MAX_MS = 9000;
const CD_HOW_TO_PLAY_URL =
  'https://www.youtube.com/watch?v=mHgnjtbtsnE';
const CD_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/' +
  'assets/citadelsduel/rulebook.pdf';
// BGA sprites (release 261012-1718, verified visually):
// districts 8x8 (1920x1920): rows 0-3 white side, rows 4-7
// black side; characters 10x1 (2400x336): back + 1..9.
const CD_SHEETS = {
  districts: '/assets/citadelsduel/images/' +
    'citadelsduel-districts.webp',
  characters: '/assets/citadelsduel/images/' +
    'citadelsduel-characters.webp',
  guard: '/assets/citadelsduel/images/citadelsduel-guard.webp',
  gold: '/assets/citadelsduel/images/citadelsduel-gold.webp',
};

function cdLog(s) {
  const e = document.getElementById('cdLog');
  if (e) e.textContent += s + '\n';
}
function cdApi(path, opts) { return window.apiJson(path, opts); }
function cdChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('citadelsduel')) s = s.slice(12);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function cdOption(b, id) {
  return (b.pending_options || [])
    .find(o => o.id === id && o.enabled !== false);
}
function cdCanAct(b) {
  if (CD_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.actor !== null && b.actor !== undefined &&
    b.actor === b.me;
}
function cdSprite(sheet, cell, cols, rows) {
  return `background-image:url(${sheet});` +
    `background-size:${cols * 100}% ${rows * 100}%;` +
    `background-position:${(cell[0] / (cols - 1) * 100)
      .toFixed(2)}% ` +
    `${rows > 1 ? (cell[1] / (rows - 1) * 100).toFixed(2) : 0}%`;
}
function cdMeta(b, did) {
  return (b.districts || {})[String(did)] || {};
}
// One district tile; owner 0=white side, 1=black side.
function cdTile(b, did, owner, act, cls, badge, tag) {
  const m = cdMeta(b, did);
  const cell = m.cell || [0, 0];
  const pos = [cell[0], cell[1] + (owner === 1 ? 4 : 0)];
  return `<div class="cd-tile ${cls || ''}` +
    (act ? ' cd-clickable" data-cd-act="' + escapeHtml(act)
         : '') +
    `" ${tag || ''} style="${cdSprite(CD_SHEETS.districts, pos, 8, 8)}" ` +
    `title="${escapeHtml(m.name || '')} · ${m.cost}🪙` +
    `${m.text ? ' · ' + escapeHtml(m.text) : ''}">` +
    (badge ? `<span class="cd-badge">${badge}</span>` : '') +
    '</div>';
}
function cdChar(b, num, act, cls) {
  const m = (b.characters || {})[String(num)] || {};
  return `<div class="cd-char ${cls || ''}` +
    (act ? ' cd-clickable" data-cd-act="' + escapeHtml(act)
         : '') +
    `" style="${cdSprite(CD_SHEETS.characters, [num, 0], 10, 1)}" ` +
    `title="${num}. ${escapeHtml(m.name || '')} — ` +
    `${escapeHtml(m.text || '')}"></div>`;
}
// Option id acting on a city cell, if any (guard/take/steal/
// place/loot), else ''.
function cdCellAct(b, key) {
  if (!cdCanAct(b)) return '';
  const hit = (b.pending_options || []).find(o =>
    ['guard:', 'take:', 'steal:', 'place:', 'loot:']
      .some(pre => o.id === pre + key));
  return hit ? hit.id : '';
}
function cdBuildAct(b, src, key) {
  if (!cdCanAct(b) || !src) return '';
  const plain = `build:${src}:${key}`;
  const disc = plain + ':d';
  if (CD_.discount && cdOption(b, disc)) return disc;
  if (cdOption(b, plain)) return plain;
  if (cdOption(b, disc)) return disc;
  return '';
}
function cdCity(b) {
  if (b.phase === 'lobby') return '';
  const keys = Object.keys(b.city || {});
  const legal = b.legal_cells || [];
  const all = keys.concat(
    CD_.srcSel ? legal : []);
  if (!all.length) return '';
  const pts = all.map(k => k.split(',').map(Number));
  const minX = Math.min(...pts.map(p => p[0]));
  const maxX = Math.max(...pts.map(p => p[0]));
  const minY = Math.min(...pts.map(p => p[1]));
  const maxY = Math.max(...pts.map(p => p[1]));
  let html = '<div class="cd-city" style="grid-template-' +
    `columns:repeat(${maxX - minX + 1},1fr)">`;
  for (let y = minY; y <= maxY; y++) {
    for (let x = minX; x <= maxX; x++) {
      const key = x + ',' + y;
      const cell = (b.city || {})[key];
      if (cell) {
        const act = cdCellAct(b, key);
        let badge = cell.gold ? '🪙' + cell.gold : '';
        html += '<div class="cd-cell">' +
          cdTile(b, cell.id, cell.owner, act,
                 act ? 'cd-target' : '', badge,
                 'data-cd-city="' + key + '"') +
          (b.guard === key
            ? `<span class="cd-guard" data-cd-cid="guard" ` +
              `style="background-` +
              `image:url(${CD_SHEETS.guard})" ` +
              'title="King\'s Guard"></span>' : '') +
          '</div>';
      } else if (CD_.srcSel && legal.includes(key)) {
        const act = cdBuildAct(b, CD_.srcSel, key);
        html += act
          ? `<div class="cd-cell cd-ghost cd-clickable" ` +
            `data-cd-act="${escapeHtml(act)}" ` +
            'title="Build here">🏗</div>'
          : '<div class="cd-cell cd-ghost cd-dim">✕</div>';
      } else {
        html += '<div class="cd-cell cd-empty"></div>';
      }
    }
  }
  return html + '</div>';
}
function cdRow(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="cd-rowlab">District row · tap, ' +
    'then tap a ghost cell</div><div class="cd-row">';
  (b.row || []).forEach((stack, i) => {
    if (!stack.top) {
      html += '<div class="cd-tile cd-sz-row cd-emptytile">' +
        '</div>';
      return;
    }
    const src = 'row' + i;
    const buildable = cdCanAct(b) && (b.pending_options || [])
      .some(o => o.id.startsWith('build:' + src + ':'));
    html += cdTile(b, stack.top, b.me === 1 ? 1 : 0,
      buildable ? 'src:' + src : '',
      'cd-sz-row' + (buildable ? ' cd-target' : '') +
      (CD_.srcSel === src ? ' cd-selected' : ''),
      '×' + stack.count,
      'data-cd-cid="row:' + stack.top + '" data-cd-rowtile="' + i + '"');
  });
  html += '</div>';
  const me = (b.players || [])[b.me] || {};
  if ((me.unique || []).length || (me.unique_draw || []).length) {
    const draw = b.phase === 'setup_unique';
    html += '<div class="cd-rowlab">' +
      (draw ? 'Your Unique districts — tap 2 to keep'
            : 'Your Unique districts') +
      '</div><div class="cd-row">';
    (draw ? me.unique_draw : me.unique).forEach(did => {
      const src = 'uniq' + did;
      let act = '', cls = 'cd-sz-row';
      if (draw && cdCanAct(b)) {
        act = 'uniqsel:' + did;
        if (CD_.charSel.includes(did)) cls += ' cd-selected';
        else cls += ' cd-target';
      } else if (cdCanAct(b) && (b.pending_options || [])
          .some(o => o.id.startsWith('build:' + src + ':'))) {
        act = 'src:' + src;
        cls += ' cd-target' +
          (CD_.srcSel === src ? ' cd-selected' : '');
      }
      html += cdTile(b, did, b.me === 1 ? 1 : 0, act, cls, '',
        'data-cd-cid="uniq:' + did + '" data-cd-zone="' +
        (draw ? 'unique_draw' : 'unique') + '"');
    });
    html += '</div>';
  }
  return html;
}
function cdHand(b) {
  const me = (b.players || [])[b.me] || {};
  if (!(me.hand || []).length) return '';
  let html = '<div class="cd-rowlab">Your characters</div>' +
    '<div class="cd-row">';
  me.hand.forEach(num => {
    let act = '', cls = '';
    if (cdCanAct(b) && b.phase === 'draft_keep') {
      act = 'charsel:' + num;
      cls = CD_.charSel.includes(num)
        ? 'cd-selected' : 'cd-target';
    } else if (cdCanAct(b) && b.phase === 'draft_discard' &&
               cdOption(b, 'discard:' + num)) {
      act = 'discard:' + num;
      cls = 'cd-target';
    }
    if (b.phase === 'resolve' && b.call === num)
      cls += ' cd-selected';
    html += cdChar(b, num, act, cls);
  });
  return html + '</div>';
}
function cdCallStrip(b) {
  if (!cdCanAct(b) || b.pending_kind !== 'character') return '';
  const calls = (b.pending_options || [])
    .filter(o => o.id.startsWith('call:'));
  if (!calls.length) return '';
  return '<div class="cd-rowlab">Tap the character to call' +
    '</div><div class="cd-row cd-callrow">' +
    calls.map(o => cdChar(b, Number(o.id.slice(5)), o.id,
                          'cd-target cd-sz-small')).join('') +
    '</div>';
}
function cdPlayers(b) {
  return '<div class="cd-players">' + (b.players || [])
    .map((p, i) => {
      const turn = b.actor === i &&
        !['lobby', 'game_end'].includes(b.phase);
      return `<span class="cd-pill${turn ? ' cd-turn' : ''}"` +
        ` data-cd-player="${i}">` +
        `${i === 0 ? '⚪' : '⚫'} ${turn ? '▶️ ' : ''}` +
        `${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}` +
        `${i === b.me && b.is_player ? ' (you)' : ''} ` +
        `🪙${p.gold} 🪑${p.seats} ⭐${p.score} ` +
        `🏘${p.districts} 🃏${p.hand_count}</span>`;
    }).join('') +
    `<span class="cd-pill">🏦 ${b.supply}🪙</span></div>`;
}
function cdHint(b) {
  if (!cdCanAct(b)) return '';
  if (b.phase === 'setup_unique')
    return 'Tap 2 Unique districts to keep, then confirm.';
  if (b.phase === 'draft_keep')
    return 'Tap 2 characters to keep (pass the other 2).';
  if (b.phase === 'draft_discard')
    return 'Tap a character to discard it face down.';
  const kind = b.pending_kind;
  if (kind === 'character' && b.call === 1)
    return '🗡 Assassin: tap a character to call.';
  if (kind === 'character' && b.call === 2)
    return '🥷 Thief: tap a character to call.';
  if (kind === 'steal')
    return '🥷 Tap their pile chip or a district to steal 1🪙.';
  if (kind === 'guard')
    return "🛡 Tap a district for the King's Guard.";
  if (kind === 'merchant')
    return '🪙 Tap up to 2 of your Commercial districts.';
  if (kind === 'build' || b.phase === 'expansion')
    return CD_.srcSel
      ? '🏗 Tap a ghost cell to build there.'
      : '🏗 Tap a district in the row (or your Unique) ' +
        'to build it.';
  if (kind === 'character' && b.call === 7)
    return '📜 Tap a district to take it, or gain seats.';
  if (kind === 'character' && b.call === 8)
    return '⚔️ Tap a district to take it or guard it.';
  if (kind === 'armory') return '🛡 Move the Guard here?';
  if (kind === 'thieves')
    return "🥷 Tap an unprotected district to loot it.";
  if (kind === 'wish') return '🌠 Pay 1🪙 to build again?';
  return '';
}
// Hand->board flights: district row / Unique -> new city cell
// (build), row -> Unique (take), King's Guard -> its new cell.
// Diff prev vs new board; an NPC building from their hidden
// Unique flies from their seat pill.  Row refills and gold
// changes pop in place.  Character draft keep/discard has no
// rendered destination, so it does not animate.  Never on
// load/lobby (prevBoard null / lobby) or an unchanged poll
// (sig guard in cdRender).
function cdFlights(b, snaps, seats) {
  const prev = CD_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const prevCity = prev.city || {}, city = b.city || {};
  const prevMe = (prev.players || [])[prev.me] || {};
  const me = (b.players || [])[b.me] || {};
  const prevRowTops = (prev.row || []).map(s => s.top);
  Object.entries(city).forEach(([key, cell]) => {
    const dest = document.querySelector(
      '[data-cd-city="' + key + '"]');
    if (!dest) return;
    if (!(key in prevCity)) {
      let snap = null;
      if ((prevMe.unique || []).includes(cell.id) &&
          !(me.unique || []).includes(cell.id))
        snap = snaps['uniq:' + cell.id] || null;
      if (!snap && prevRowTops.includes(cell.id))
        snap = snaps['row:' + cell.id] || null;
      if (!snap && cell.owner !== b.me && seats[cell.owner])
        snap = {rect: seats[cell.owner].rect, html: dest.outerHTML};
      if (!FX.flyTo(dest, snap)) dest.classList.add('cd-pop');
    } else if ((prevCity[key].gold || 0) !== (cell.gold || 0)) {
      dest.classList.add('cd-pop');
    }
  });
  (me.unique || []).forEach(did => {
    if ((prevMe.unique || []).includes(did)) return;
    const dest = document.querySelector(
      '[data-cd-zone="unique"][data-cd-cid="uniq:' + did + '"]');
    if (!dest) return;
    let snap = null;
    if ((prevMe.unique_draw || []).includes(did))
      snap = snaps['uniq:' + did] || null;
    else if (prevRowTops.includes(did))
      snap = snaps['row:' + did] || null;
    if (!FX.flyTo(dest, snap)) dest.classList.add('cd-pop');
  });
  (b.row || []).forEach((stack, i) => {
    const was = (prev.row || [])[i] || {};
    if (was.top && stack.top && was.top !== stack.top &&
        stack.count < was.count) {
      const el = document.querySelector(
        '[data-cd-rowtile="' + i + '"]');
      if (el) el.classList.add('cd-pop');
    }
  });
  if (b.guard && prev.guard !== b.guard) {
    const dest = document.querySelector('[data-cd-cid="guard"]');
    if (dest && !FX.flyTo(dest, prev.guard ? snaps.guard : null))
      dest.classList.add('cd-pop');
  }
}

function cdRender() {
  const b = CD_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + CD_.replaying + '|' +
    CD_.srcSel + '|' + CD_.charSel.join(',') + '|' +
    CD_.discount;
  if (sig === CD_.sig) return;
  CD_.sig = sig;
  // Capture flight sources from the outgoing DOM.
  Object.assign(CD_.snapMem, FX.snap('[data-cd-cid]', 'data-cd-cid'));
  const flightSnaps = CD_.snapMem;
  const flightSeats = FX.snap('[data-cd-player]', 'data-cd-player');
  const curP = (b.players || [])[b.actor] || {};
  const cur = curP.name || '';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🏰 Citadels Duel' +
    (CD_.replaying
      ? ` — 🤖 ${curP.npc ? cur : 'NPC'} is playing… tap to skip`
      : b.phase === 'game_end' ? ''
      : b.phase !== 'lobby' && cur
      ? (cdCanAct(b) ? ' — ▶️ your move'
                     : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('cdTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="cd-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) +
        ' wins!</b>' + (b.players || []).map(pl =>
          `<div>${escapeHtml(pl.name)}: ⭐ ${pl.score} · ` +
          `🪙 ${pl.gold} · 🪑 ${pl.seats}</div>`).join('') +
        '</div>'
      : '';
  document.getElementById('cdMain').innerHTML =
    cdPlayers(b) + cdCity(b) + cdRow(b) + cdHand(b) +
    cdCallStrip(b);
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' +
      (b.players || []).length + '/2 players).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (CD_.replaying) {
    html = '<p>🤖 NPC is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!cdCanAct(b)) {
    html = '<p>Waiting for the other player.</p>';
  } else {
    html = '<p class="cd-hint">' + escapeHtml(cdHint(b)) +
      '</p>';
    // Confirm chips for the two tap-2 selections.
    if (b.phase === 'draft_keep' && CD_.charSel.length === 2) {
      const id = 'keep:' + [...CD_.charSel]
        .sort((x, y) => x - y).join(',');
      if (cdOption(b, id))
        html += `<button class="cd-actbtn" data-cd-act="${id}">` +
          '✅ Keep these 2</button>';
    }
    if (b.phase === 'setup_unique' &&
        CD_.charSel.length === 2) {
      const id = 'keepuniq:' + [...CD_.charSel]
        .sort((x, y) => x - y).join(',');
      if (cdOption(b, id))
        html += `<button class="cd-actbtn" data-cd-act="${id}">` +
          '✅ Keep these 2</button>';
    }
    // Architect discount toggle, only when it can apply.
    if ((b.pending_options || [])
        .some(o => o.id.endsWith(':d')))
      html += '<button class="cd-actbtn" data-cd-act="disc">' +
        (CD_.discount ? '🏷 Discount: ON' : '🏷 Discount: off') +
        '</button>';
    (b.pending_options || [])
      .filter(o => ['skip', 'done', 'seats', 'gold2', 'wish',
                    'guardhere', 'steal:pile'].includes(o.id))
      .forEach(o => {
        html += `<button class="cd-actbtn" data-cd-act="${o.id}"` +
          (o.enabled === false ? ' disabled' : '') + '>' +
          escapeHtml(o.label) + '</button>';
      });
  }
  document.getElementById('cdActions').innerHTML = html;
  const log = document.getElementById('cdLog');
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
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('cdJoin'); else hide('cdJoin');
  if (lobby && b.is_player &&
      (b.players || []).length < 2) show('cdNpc');
  else hide('cdNpc');
  if (lobby && b.is_player) show('cdStart'); else hide('cdStart');
  if (b.phase === 'game_end' && !CD_.replaying)
    show('cdRematch');
  else hide('cdRematch');
  show('cdHowTo');
  show('cdRulebook');
  cdFlights(b, flightSnaps, flightSeats);
  CD_.prevBoard = b;
}
async function cdMove(action, extra) {
  if (CD_.pending || CD_.replaying) return;
  CD_.pending = true;
  const body = Object.assign({chat_id: CD_.chat_id,
    action: action, init_data: CD_.init}, extra || {});
  let r;
  try {
    r = await cdApi('/api/citadelsduel/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) {
    CD_.pending = false;
    cdLog('⛔ move failed');
    return;
  }
  CD_.pending = false;
  CD_.srcSel = null;
  CD_.charSel = [];
  if (r.error) cdLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    cdReplay(r.npc_replay, r.game);
    return;
  }
  if (r.game || r.board) {
    CD_.board = r.game || r.board;
    cdRender();
  } else cdRefresh();
}
function cdReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { CD_.board = b; },
    render: cdRender,
    maxTotalMs: CD_REPLAY_MAX_MS,
    onStart: () => { CD_.replaying = true; },
    onDone: () => { CD_.replaying = false; }});
}
async function cdRefresh() {
  if (!CD_.chat_id || CD_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(CD_.chat_id) +
    '&init_data=' + encodeURIComponent(CD_.init);
  let r;
  try {
    r = await cdApi('/api/citadelsduel/game' + q);
  } catch (e) { cdLoadError(); return; }
  if (r.game) {
    CD_.board = r.game;
    try { cdRender(); } catch (e) { cdLoadError(); }
  } else cdLoadError();
}
function cdSchedule() {
  if (CD_.retry) clearTimeout(CD_.retry);
  CD_.retry = setTimeout(cdLoad, window.retryMs(CD_));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function cdLoadError() {
  if (!CD_.board) {
    document.getElementById('cdTurn').textContent =
      '🏰 Citadels Duel — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  cdSchedule();
}
async function cdSelect(chat_id) {
  if (!chat_id) return;
  CD_.chat_id = chat_id;
  if (CD_.timer) clearInterval(CD_.timer);
  CD_.timer = setInterval(cdRefresh, 3000);
  await cdRefresh();
}
async function cdLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('citadelsduel') &&
      document.getElementById('citadelsduel').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request must not leave a blank panel.
  document.getElementById('citadelsduel').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'citadelsduel'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('cdTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  CD_.init = tg.init;
  if (!CD_.board) {
    document.getElementById('cdTurn').textContent =
      '🏰 Citadels Duel — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = cdChatId(tg.start) || cdChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || cdChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await cdApi('/api/citadelsduel/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await cdSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await cdApi('/api/citadelsduel/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await cdSelect(pref);
      else {
        const cr = await cdApi('/api/citadelsduel/create',
          {method: 'POST',
           headers: {'Content-Type': 'application/json'},
           body: JSON.stringify({init_data: tg.init,
                                 chat_id: pref})});
        if (cr.game) await cdSelect(cr.game.chat_id || pref);
        else cdLoadError();
      }
    } else if (mineFailed) cdLoadError();
    else document.getElementById('cdTurn').textContent =
      'Send /citadelsduel in a chat to start.';
  } catch (e) { cdLoadError(); }
}
function cdOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp &&
        Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function cdWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('cdJoin', () => cdMove('join'));
  on('cdNpc', () => cdMove('join_npc'));
  on('cdStart', () => cdMove('start'));
  on('cdRematch', () => cdMove('rematch'));
  on('cdHowTo', () => cdOpen(CD_HOW_TO_PLAY_URL));
  on('cdRulebook', () => cdOpen(CD_RULEBOOK_URL));
  ['cdMain', 'cdActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-cd-act]');
      if (!target || target.disabled) return;
      const act = target.dataset.cdAct;
      if (act.startsWith('src:')) {
        const src = act.slice(4);
        CD_.srcSel = CD_.srcSel === src ? null : src;
        CD_.sig = '';
        cdRender();
        return;
      }
      if (act.startsWith('charsel:') ||
          act.startsWith('uniqsel:')) {
        const num = Number(act.split(':')[1]);
        CD_.charSel = CD_.charSel.includes(num)
          ? CD_.charSel.filter(n => n !== num)
          : [...CD_.charSel.slice(-1), num];
        CD_.sig = '';
        cdRender();
        return;
      }
      if (act === 'disc') {
        CD_.discount = !CD_.discount;
        CD_.sig = '';
        cdRender();
        return;
      }
      cdMove('act', {choice: act});
    });
  });
}
cdWire();
cdLoad();
