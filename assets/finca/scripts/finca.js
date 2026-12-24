// Finca Mini App (FB-0334, real BGA board/components
// FB-0344/FB-0345).  Prefix fi (checked against every other
// game script's callback/JS prefix -- fi was free).
// Board is the UI: tap a windmill blade (real blade wedges
// on the BGA wheel) to place/move/gust a farmer (a 👻 ghost
// marks where a move lands), tap a community on the Mallorca
// board to deliver its request tile, tap your action tiles
// to use them.  The only chips are finish/end and, when a
// delivery can be paid several ways, the payment choices.
// Art: assets/finca/images/board.webp (1300x641) and
// spritesheet.webp (1430x918), BGA release 251002-1138.
const FI_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  regionSel: null, prevBoard: null};
const FI_REPLAY_MAX_MS = 9000;
// FB-0334: tutorial Annalisa linked for the 🎥 How to play button.
const FI_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=5gRZJLbiwms';
const FI_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/finca/rulebook.pdf';
const FI_FOODS = ['fig', 'almond', 'fish', 'orange', 'grape', 'lemon'];
const FI_EMOJI = {fig: '🍈', almond: '🌰', fish: '🐟',
  orange: '🍊', grape: '🍇', lemon: '🍋'};
const FI_ACTION = {double: '🔁 Double Move',
  gust: '🌬️ Gust of Wind', large: '🫏 Large Cart (10)',
  discount: '➖ Discount'};
const FI_FOOD_CODE = {fig: 'i', almond: 'a', fish: 'f',
  orange: 'o', grape: 'g', lemon: 'l'};
const FI_ACTION_SPRITE = {double: 'exp3', gust: 'exp4',
  large: 'exp2', discount: 'exp1'};
// Sprite cells [x, y, w, h] in spritesheet.webp, from the
// BGA client CSS (sources/finca/bga/finca.css).
const FI_SPRITES = {donkey:[0,0,160,227],e3:[160,0,110,108],e4:[270,0,110,108],e5:[380,0,110,108],e6:[490,0,110,108],e7:[600,0,110,108],exp1_blue:[710,0,80,80],exp1_green:[790,0,80,80],exp1_pink:[870,0,80,80],exp1_purple:[710,80,80,80],exp1_yellow:[790,80,80,80],exp2_blue:[870,80,80,80],exp2_green:[160,160,80,80],exp2_pink:[240,160,80,80],exp2_purple:[320,160,80,80],exp2_yellow:[400,160,80,80],exp3_blue:[480,160,80,80],exp3_green:[560,160,80,80],exp3_pink:[640,160,80,80],exp3_purple:[720,160,80,80],exp3_yellow:[800,160,80,80],exp4_blue:[0,240,80,80],exp4_green:[80,240,80,80],exp4_pink:[160,240,80,80],exp4_purple:[240,240,80,80],exp4_yellow:[320,240,80,80],f1:[880,160,65,65],f10:[880,225,65,65],f2:[400,290,65,65],f3:[465,290,65,65],f4:[530,290,65,65],f5:[595,290,65,65],f6:[660,290,65,65],f7:[725,290,65,65],f8:[790,290,65,65],f9:[855,290,65,65],f_blue:[0,355,56,56],f_green:[56,355,56,56],f_pink:[112,355,56,56],f_purple:[168,355,56,56],f_yellow:[224,355,56,56],fx2:[280,355,65,65],m_a:[345,355,130,209],m_f:[475,355,130,209],m_g:[605,355,130,209],m_i:[735,355,130,209],m_l:[0,564,130,209],m_o:[130,564,130,209],'mini-donkey':[865,355,80,113],r1:[0,468,90,90],r10:[90,468,90,90],r11:[180,468,90,90],r12:[865,468,90,90],r13:[865,558,90,90],r14:[260,648,90,90],r15:[350,648,90,90],r16:[440,648,90,90],r17:[530,648,90,90],r18:[620,648,90,90],r19:[710,648,90,90],r2:[800,648,90,90],r20:[260,738,90,90],r21:[350,738,90,90],r22:[440,738,90,90],r23:[530,738,90,90],r24:[620,738,90,90],r25:[710,738,90,90],r26:[800,738,90,90],r27:[0,828,90,90],r28:[90,828,90,90],r29:[180,828,90,90],r3:[270,828,90,90],r30:[360,828,90,90],r31:[450,828,90,90],r32:[540,828,90,90],r33:[630,828,90,90],r34:[720,828,90,90],r4:[810,828,90,90],r5:[950,0,90,90],r6:[950,90,90,90],r7:[945,180,90,90],r8:[945,270,90,90],r9:[945,360,90,90],r_a:[270,450,32,32],r_donkey:[302,450,32,32],r_f:[955,450,32,32],r_g:[987,450,32,32],r_i:[270,482,32,32],r_l:[302,482,32,32],r_o:[955,482,32,32],rx:[955,514,90,90],'w-finca':[955,604,50,50],w_a:[890,654,46,46],w_f:[936,654,46,46],w_g:[982,654,46,46],w_i:[890,700,46,46],w_l:[936,700,46,46],w_mini_a:[1019,450,23,23],w_mini_f:[1019,473,23,23],w_mini_g:[260,604,23,23],w_mini_i:[283,604,23,23],w_mini_l:[306,604,23,23],w_mini_o:[329,604,23,23],w_o:[982,700,46,46],wheel:[1040,0,390,390]};
const FI_SHEET_W = 1430, FI_SHEET_H = 918;
// Region request-tile centres on board.webp, % of board size,
// at each community's banner/house (engine REGIONS order).
const FI_REGION_POS = [[32, 41], [37, 61], [60, 81], [69, 57],
  [87, 44], [78, 17], [59, 14], [66, 33], [47, 36], [13, 41]];

function fiSprStyle(name) {
  const c = FI_SPRITES[name];
  if (!c) return '';
  const [x, y, w, h] = c;
  return 'background-image:url(/assets/finca/images/spritesheet.webp);' +
    'background-repeat:no-repeat;' +
    'background-size:' + (FI_SHEET_W / w * 100) + '% ' +
    (FI_SHEET_H / h * 100) + '%;background-position:' +
    (FI_SHEET_W > w ? x / (FI_SHEET_W - w) * 100 : 0) + '% ' +
    (FI_SHEET_H > h ? y / (FI_SHEET_H - h) * 100 : 0) + '%;' +
    'aspect-ratio:' + w + '/' + h + ';';
}
function fiSpr(name, cls, title) {
  return '<span class="fi-spr ' + (cls || '') + '" style="' +
    fiSprStyle(name) + '"' +
    (title ? ' title="' + escapeHtml(title) + '"' : '') +
    '></span>';
}

function fiLog(s) {
  const e = document.getElementById('fiLog');
  if (e) e.textContent += s + '\n';
}
function fiApi(path, opts) { return window.apiJson(path, opts); }
function fiChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('finca')) s = s.slice('finca'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function fiOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function fiCanAct(b) {
  if (FI_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function fiCan(b, id) { return !!(fiCanAct(b) && fiOption(b, id)); }
function fiFoods(food) {
  const parts = FI_FOODS.filter(f => (food || {})[f]).map(f =>
    '<span class="fi-fooditem" data-fi-food="' + f + '">' +
    fiSpr('w_' + FI_FOOD_CODE[f], 'fi-food-spr', f) +
    '<b>×' + food[f] + '</b></span>');
  return parts.join(' ') || '—';
}

function fiTile(b, tid) {
  const t = (b.tiles || {})[String(tid)] || {};
  return t.label || (tid ? '🎫' : '—');
}

// The windmill: 12 blades in a circle, donkey icons on the
// two dividing lines (after blades 6 and 12 in 1-based terms).
// The windmill: BGA wheel sprite with the 12 real blade
// wedges (m_<food>) rotated around it.  Blade i sits at
// 15+i*30 degrees so the wheel's donkey-cart diameter lines
// up with the dividing lines after blades 5 and 11.
function fiWindmill(b) {
  if (b.phase === 'lobby') return '';
  const ghosts = {};
  (b.pending_options || []).forEach(o => {
    const m = o.id.match(/^move:(\d+)$/);
    if (m && fiCanAct(b)) {
      const src = parseInt(m[1], 10);
      const dest = (src + (b.farmers[src] || []).length) % 12;
      ghosts[dest] = true;
    }
  });
  let html = '<div class="fi-mill" style="' +
    fiSprStyle('wheel') + '">';
  for (let i = 0; i < 12; i++) {
    const angle = 15 + i * 30;
    let act = '';
    ['place:', 'move:', 'gust:'].forEach(pre => {
      if (fiCan(b, pre + i)) act = pre + i;
    });
    html += `<div class="fi-blade${act ? ' fi-clickable fi-target' : ''}` +
      `${ghosts[i] ? ' fi-ghost' : ''}" ` +
      (act ? `data-fi-act="${act}" ` : '') +
      `style="transform:translate(-50%,0) rotate(${angle - 90}deg);` +
      fiSprStyle('m_' + FI_FOOD_CODE[b.blades[i]]) +
      `" title="Blade ${i + 1}: ${b.blades[i]}"></div>`;
    // Farmers standing on this blade, around its outer end.
    const rad = angle * Math.PI / 180;
    (b.farmers[i] || []).forEach((pi, k) => {
      const off = (k - ((b.farmers[i].length - 1) / 2)) * 7;
      const x = 50 + 40 * Math.cos(rad) -
        off * Math.sin(rad) * 0.55;
      const y = 50 + 40 * Math.sin(rad) +
        off * Math.cos(rad) * 0.55;
      const color = (b.players[pi] || {}).color_name || 'blue';
      html += '<span class="fi-farmer" data-fi-farmer="' + pi +
        '" data-fi-blade="' + i + '" style="left:' + x +
        '%;top:' + y + '%;' + fiSprStyle('f_' + color) +
        '" title="' + escapeHtml((b.players[pi] || {}).name || '') +
        '"></span>';
    });
    if (ghosts[i]) {
      const x = 50 + 46 * Math.cos(rad);
      const y = 50 + 46 * Math.sin(rad);
      html += '<span class="fi-ghostmark" style="left:' + x +
        '%;top:' + y + '%">👻</span>';
    }
  }
  html += '<div class="fi-hub">' +
    fiSpr('mini-donkey', 'fi-hub-donkey', 'donkey carts') +
    '<b>×' + b.carts_supply + '</b></div>';
  return html + '</div>';
}

// Mallorca board (board.webp) with each community's real
// request tile and finca tile on its banner; tap to deliver.
function fiRegions(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="fi-map">';
  (b.regions || []).forEach((r, i) => {
    const opts = (b.pending_options || [])
      .filter(o => o.id.startsWith('deliver:' + i + ':'));
    const act = fiCanAct(b) && opts.length === 1 ? opts[0].id : '';
    const sel = fiCanAct(b) && opts.length > 1 ? 'sel:' + i : '';
    const [x, y] = FI_REGION_POS[i] || [50, 50];
    const top = (b.tiles || {})[String(r.top)] || {};
    html += `<div class="fi-region${r.closed ? ' fi-closed' : ''}` +
      `${act || sel ? ' fi-clickable fi-target' : ''}` +
      `${FI_.regionSel === i ? ' fi-selected' : ''}" ` +
      (act || sel ? `data-fi-act="${act || sel}" ` : '') +
      `style="--region-x:${x}%;--region-y:${y}%" ` +
      `title="${escapeHtml(r.name)}` +
      (r.closed ? ' — closed'
        : ': ' + escapeHtml(top.label || '') +
          ' (stack ×' + r.stack_count + '), finca ' +
          escapeHtml(r.finca_label || '')) + '">';
    if (r.closed) {
      html += fiSpr('w-finca', 'fi-wooden', r.name + ' closed');
    } else {
      html += '<span class="fi-req" data-fi-tile="' + r.top +
        '" style="' +
        fiSprStyle(top.sprite || 'rx') + '"></span>' +
        '<span class="fi-stack">×' + r.stack_count + '</span>' +
        '<span class="fi-finca-spr" data-fi-finca-src="' +
        escapeHtml(r.finca_sprite || 'fx2') + '" style="' +
        fiSprStyle(r.finca_sprite || 'fx2') + '"></span>';
    }
    html += '<span class="fi-region-name">' +
      escapeHtml(r.name) + '</span></div>';
  });
  return html + '</div>';
}

function fiPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="fi-player${actor ? ' fi-current' : ''}"` +
    ` data-fi-player="${i}">`;
  html += '<div class="fi-phead">' +
    fiSpr('f_' + (p.color_name || 'blue'), 'fi-pfarmer') +
    `<b>${actor ? '▶️ ' : ''}${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="fi-pill">⭐ ${p.score}</span>` +
    '<span class="fi-pill fi-cartpill">' +
    fiSpr('mini-donkey', 'fi-cart-spr', 'donkey carts') +
    '×' + p.carts + '</span>' +
    (p.bonus || []).map(v =>
      '<span class="fi-bonus" title="bonus ' + v + '" style="' +
      fiSprStyle('e' + v) + '"></span>').join('') +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  html += `<div class="fi-food">${fiFoods(p.food)}</div>`;
  if ((p.tiles || []).length || (p.finca_sprites || []).length)
    html += '<div class="fi-tiles">' + (p.tiles || []).map(t => {
      const tile = (b.tiles || {})[String(t)] || {};
      return '<span class="fi-req-small" data-fi-tile="' + t +
        '" title="' +
        escapeHtml(tile.label || '') + '" style="' +
        fiSprStyle(tile.sprite || 'rx') + '"></span>';
    }).join('') + (p.finca_sprites || []).map(sp =>
      '<span class="fi-finca-small" data-fi-finca="' +
      escapeHtml(sp) + '" title="finca 5⭐" style="' +
      fiSprStyle(sp) + '"></span>').join('') + '</div>';
  if (me && (p.actions || []).length) {
    html += '<div class="fi-actiontiles">' + p.actions.map(a => {
      const id = 'act:' + a;
      const act = fiCan(b, id) ? id : '';
      return `<span class="fi-actiontile${act ? ' fi-clickable fi-target' : ''}"` +
        (act ? ` data-fi-act="${act}"` : '') + '>' +
        fiSpr(FI_ACTION_SPRITE[a] + '_' + (p.color_name || 'blue'),
              'fi-action-spr') +
        escapeHtml(FI_ACTION[a]) + '</span>';
    }).join('') + '</div>';
  } else if ((p.actions || []).length) {
    html += '<div class="fi-actiontiles">' + p.actions.map(a =>
      fiSpr(FI_ACTION_SPRITE[a] + '_' + (p.color_name || 'blue'),
            'fi-action-spr', FI_ACTION[a])).join('') + '</div>';
  }
  return html + '</div>';
}

// A text alternative to the overlapping map and wheel targets on phones.
function fiMoves(b) {
  if (!fiCanAct(b)) return '';
  const moves = (b.pending_options || []).filter(o => o.enabled !== false &&
    /^(move|place|gust|deliver):/.test(o.id));
  if (!moves.length) return '';
  return '<details class="fi-moves">' +
    `<summary>Show available moves (${moves.length})</summary>` +
    moves.map(o => `<button class="fi-actbtn" data-fi-act="${escapeHtml(o.id)}">` +
      escapeHtml(o.label) + '</button>').join('') + '</details>';
}

function fiHint(b) {
  if (!fiCanAct(b)) return '';
  if (FI_.regionSel !== null)
    return 'Choose how to pay for ' + b.regions[FI_.regionSel].name + '.';
  if (b.step === 'place')
    return '🌾 First Harvest — tap a blade to place a farmer ' +
      'and take 1 food.';
  const mode = (b.turn || {}).mode;
  if (mode === 'gust')
    return '🌬️ Tap the blade your farmer gusts to.';
  if (mode === 'delivering')
    return '🫏 Tap communities to deliver (' +
      b.turn.capacity + ' food capacity left), then finish.';
  if (mode === 'moved')
    return '🔁 Tap Double Move to move again, or end your turn.';
  if (mode === 'extra_move')
    return '🔁 Tap one of your farmers\' blades to move again.';
  return '🫏 Tap a blade with your farmer to move it (👻 = ' +
    'where it lands), or a community to deliver.';
}

// Windmill->farm flights: a farmer flies blade->blade (or from
// their seat when first placed), a delivered request tile flies
// community->player, a won finca flies region->player, and
// gained food pops in the player's store.  Diff prev vs new
// board, never load/lobby/poll.
function fiFlights(b, src) {
  const prev = FI_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const count = (list, v) => (list || []).filter(x => x === v).length;
  // Farmers: sources are blades where that player lost one.
  (b.players || []).forEach((p, pi) => {
    const sources = [];
    for (let blade = 0; blade < 12; blade++) {
      const lost = count((prev.farmers || [])[blade], pi) -
        count((b.farmers || [])[blade], pi);
      for (let k = 0; k < lost; k++) {
        const q = src.farmers[pi + ':' + blade] || [];
        if (q.length) sources.push(q.shift());
      }
    }
    for (let blade = 0; blade < 12; blade++) {
      const before = count((prev.farmers || [])[blade], pi);
      const gained = count((b.farmers || [])[blade], pi) - before;
      const dests = document.querySelectorAll(
        `[data-fi-farmer="${pi}"][data-fi-blade="${blade}"]`);
      for (let k = 0; k < gained; k++) {
        const dest = dests[before + k];
        if (!dest) continue;
        let snap = sources.shift();
        if (!snap && src.seats[pi])
          snap = {rect: src.seats[pi].rect, html: dest.outerHTML};
        FX.flyTo(dest, snap);
      }
    }
    // Delivered tiles / won fincas / gained food.
    const q = (prev.players || [])[pi] || {};
    const flyNew = (oldList, newList, attr, snaps) => {
      const seen = {};
      (newList || []).forEach(v => {
        const nth = seen[v] || 0;
        seen[v] = nth + 1;
        if (nth < count(oldList, v)) return;
        const dest = document.querySelectorAll(
          `[data-fi-player="${pi}"] [${attr}="${v}"]`)[nth];
        if (!dest) return;
        let snap = snaps[v];
        if (!snap && src.seats[pi])
          snap = {rect: src.seats[pi].rect, html: dest.outerHTML};
        FX.flyTo(dest, snap);
      });
    };
    flyNew(q.tiles, p.tiles, 'data-fi-tile', src.tiles);
    flyNew(q.finca_sprites, p.finca_sprites, 'data-fi-finca',
           src.fincaSrc);
    FI_FOODS.forEach(f => {
      if (((p.food || {})[f] || 0) > ((q.food || {})[f] || 0)) {
        const el = document.querySelector(
          `[data-fi-player="${pi}"] [data-fi-food="${f}"]`);
        if (el) el.classList.add('fi-pop');
      }
    });
  });
}

function fiRender() {
  const b = FI_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + FI_.replaying +
    '|' + FI_.regionSel;
  if (sig === FI_.sig) return;
  FI_.sig = sig;
  const flightSrc = {farmers: {},
    tiles: FX.snap('#fiMain [data-fi-tile]', 'data-fi-tile'),
    fincaSrc: FX.snap('[data-fi-finca-src]', 'data-fi-finca-src'),
    seats: FX.snap('[data-fi-player]', 'data-fi-player')};
  document.querySelectorAll('[data-fi-farmer]').forEach(el => {
    const key = el.getAttribute('data-fi-farmer') + ':' +
      el.getAttribute('data-fi-blade');
    const snap = FX.snapEl(el);
    if (snap) (flightSrc.farmers[key] =
      flightSrc.farmers[key] || []).push(snap);
  });
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🫏 Finca' +
    (FI_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (fiCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  const lobby = b.phase === 'lobby';
  const seats = renderTableControls('fi', b, FI_.replaying);
  document.getElementById('fiTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="fi-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="fi-end-line">${pl.color} ` +
          `${escapeHtml(pl.name)}: ⭐ ${pl.score} · ` +
          `🎫×${(pl.tiles || []).length} · ` +
          `🏡×${(pl.fincas || []).length}</div>`
        ).join('') + '</div>'
      : (b.phase === 'play'
         ? '<div class="fi-status">🏡 wooden fincas left ' +
           b.wooden_left + '/' + b.wooden_total +
           (b.bonus_tiles
             ? ' · 🎁 bonus ' + (b.bonus_stack || []).join('/')
             : '') + '</div>'
         : seats);
  document.getElementById('fiMain').innerHTML =
    fiMoves(b) + fiWindmill(b) + fiRegions(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('fiPlayers').innerHTML = lobby ? '' :
    order.map(i => fiPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (lobby || b.phase === 'game_end') {
    html = '';
  } else if (FI_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!fiCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="fi-hint">' + escapeHtml(fiHint(b)) + '</p>';
    // Payment choices for a selected community, then finish/end.
    if (FI_.regionSel !== null)
      (b.pending_options || [])
        .filter(o => o.id.startsWith('deliver:' + FI_.regionSel + ':'))
        .forEach(o => {
          html += `<button class="fi-actbtn" data-fi-act="${o.id}">` +
            escapeHtml(o.label) + '</button>';
        });
    ['finish', 'end'].forEach(id => {
      const o = fiOption(b, id);
      if (o) html += `<button class="fi-actbtn" data-fi-act="${id}">` +
        escapeHtml(o.label) + '</button>';
    });
  }
  document.getElementById('fiActions').innerHTML = html;
  const log = document.getElementById('fiLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  if (lobby && b.is_player) {
    show('fiOptAction'); show('fiOptBonus');
    const oa = document.getElementById('fiOptAction');
    if (oa) oa.textContent = '🎴 Action tiles mini-expansion: ' +
      (b.action_tiles ? '✅ on' : '⬜ off');
    const ob = document.getElementById('fiOptBonus');
    if (ob) ob.textContent = '🎁 Bonus tiles mini-expansion: ' +
      (b.bonus_tiles ? '✅ on' : '⬜ off');
  } else { hide('fiOptAction'); hide('fiOptBonus'); }
  if (b.phase === 'game_end' && !FI_.replaying) show('fiRematch');
  else hide('fiRematch');
  show('fiHowTo');
  show('fiRulebook');
  fiFlights(b, flightSrc);
  FI_.prevBoard = b;
}

async function fiMove(action, extra) {
  if (FI_.pending || FI_.replaying) return;
  FI_.pending = true;
  const body = Object.assign({chat_id: FI_.chat_id, action: action,
    init_data: FI_.init}, extra || {});
  let r;
  try {
    r = await fiApi('/api/finca/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { FI_.pending = false; fiLog('⛔ move failed'); return; }
  FI_.pending = false;
  FI_.regionSel = null;
  if (r.error) fiLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    fiReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { FI_.board = r.game || r.board; fiRender(); }
  else fiRefresh();
}
function fiReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { FI_.board = b; },
    render: fiRender,
    maxTotalMs: FI_REPLAY_MAX_MS,
    onStart: () => { FI_.replaying = true; },
    onDone: () => { FI_.replaying = false; }});
}
async function fiRefresh() {
  if (!FI_.chat_id || FI_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(FI_.chat_id) +
    '&init_data=' + encodeURIComponent(FI_.init);
  let r;
  try { r = await fiApi('/api/finca/game' + q); }
  catch (e) { fiLoadError(); return; }
  if (r.game) {
    FI_.board = r.game;
    try { fiRender(); } catch (e) { fiLoadError(); }
  } else fiLoadError();
}
function fiSchedule() {
  if (FI_.retry) clearTimeout(FI_.retry);
  FI_.retry = setTimeout(fiLoad, window.retryMs(FI_));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function fiLoadError() {
  if (!FI_.board) {
    document.getElementById('fiTurn').textContent =
      '🫏 Finca — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  fiSchedule();
}
async function fiSelect(chat_id) {
  if (!chat_id) return;
  FI_.chat_id = chat_id;
  if (FI_.timer) clearInterval(FI_.timer);
  FI_.timer = setInterval(fiRefresh, 3000);
  await fiRefresh();
}
async function fiLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('finca') &&
      document.getElementById('finca').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request must not leave a blank panel.
  document.getElementById('finca').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'finca'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('fiTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  FI_.init = tg.init;
  if (!FI_.board) {
    document.getElementById('fiTurn').textContent =
      '🫏 Finca — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = fiChatId(tg.start) || fiChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || fiChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await fiApi('/api/finca/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await fiSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await fiApi('/api/finca/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await fiSelect(pref);
      else {
        const cr = await fiApi('/api/finca/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await fiSelect(cr.game.chat_id || pref);
        else fiLoadError();
      }
    } else if (mineFailed) fiLoadError();
    else document.getElementById('fiTurn').textContent =
      'Send /finca in a chat to start.';
  } catch (e) { fiLoadError(); }
}
function fiOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function fiWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('fiJoin', () => fiMove('join'));
  on('fiNpc', () => fiMove('join_npc'));
  on('fiStart', () => fiMove('start'));
  on('fiRematch', () => fiMove('rematch'));
  on('fiOptAction', () => fiMove('option',
    {option: 'action_tiles',
     value: !(FI_.board && FI_.board.action_tiles)}));
  on('fiOptBonus', () => fiMove('option',
    {option: 'bonus_tiles',
     value: !(FI_.board && FI_.board.bonus_tiles)}));
  on('fiHowTo', () => fiOpen(FI_HOW_TO_PLAY_URL));
  on('fiRulebook', () => fiOpen(FI_RULEBOOK_URL));
  ['fiMain', 'fiPlayers', 'fiActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-fi-act]');
      if (!target || target.disabled) return;
      const act = target.dataset.fiAct;
      if (act.startsWith('sel:')) {
        const r = parseInt(act.slice(4), 10);
        FI_.regionSel = FI_.regionSel === r ? null : r;
        FI_.sig = '';
        fiRender();
        return;
      }
      fiMove('act', {choice: act});
    });
  });
}
fiWire();
fiLoad();
