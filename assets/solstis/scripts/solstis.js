const SO_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', selHand: null, selSpirit: null};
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
  moth: [14, 'Moth', '+1 per lit Fire']};

function soLog(s) {
  const e = document.getElementById('soLog');
  if (e) e.textContent += s + '\n';
}
function soApi(path, opts) { return fetch(path, opts).then(r => r.json()); }
function soChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('solstis')) s = s.slice('solstis'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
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

function soPanorama(b, p, i) {
  const mine = b.is_player && i === b.me;
  const rainbowTargets = {};
  if (mine && b.can_act && (b.step === 'rainbow' ||
      b.step === 'rainbow_move')) {
    (b.pending_options || []).forEach(o => {
      const m = o.id.match(/^rainbow(\d+)_(\d+)$/);
      if (m) rainbowTargets[m[1] + ',' + m[2]] = o.id;
    });
  }
  let cells = '';
  for (let r = 0; r < 6; r++) {
    for (let c = 0; c < 10; c++) {
      const valid = c >= SO_ROWS[r][1] && c <= SO_ROWS[r][2];
      if (!valid) { cells += '<div class="so-cell so-void"></div>'; continue; }
      const key = r + ',' + c;
      const occ = (p.panorama || {})[key];
      const target = rainbowTargets[key];
      cells += `<div class="so-cell${target ? ' so-target' : ''}" ` +
        `style="background-position:${(c / 9 * 100).toFixed(2)}% ` +
        `${(r / 5 * 100).toFixed(2)}%" ` +
        (target ? `data-so-act="${target}" ` : '') +
        `title="${SO_ROWS[r][0]} ${c + 1}">` +
        (occ === 'land' ? soTile({r: r, c: c}, 'so-placed')
          : occ === 'rainbow' ? soTile('rainbow', 'so-placed') : '') +
        '</div>';
    }
  }
  let spirits = '';
  (p.spirits || []).forEach(s => {
    spirits += `<div class="so-spirit-on" style="left:${(s.c + 1) * 10}%;` +
      `top:${((s.r + 1) / 6 * 100).toFixed(2)}%">` +
      soSpirit(s.type, 'so-spirit-fill') + '</div>';
  });
  // Square targets while choosing where a met Spirit sits.
  let squares = '';
  if (mine && b.can_act && SO_.selSpirit &&
      (b.step === 'spirit' || b.step === 'spirit_pick')) {
    (b.new_squares || []).forEach(sq => {
      squares += `<div class="so-square-target" ` +
        `style="left:${(sq[1] + 1) * 10}%;` +
        `top:${((sq[0] + 1) / 6 * 100).toFixed(2)}%" ` +
        `data-so-square="${sq[0]}_${sq[1]}" ` +
        'title="Place the Spirit here">✨</div>';
    });
  }
  return `<div class="so-panorama">${cells}${spirits}${squares}</div>`;
}

function soPlayer(b, p, i) {
  const mine = b.is_player && i === b.me;
  const s = p.score || {};
  let hand = '';
  if (mine && b.phase === 'play') {
    const myTurn = b.can_act &&
      (b.step === 'play' || b.step === 'deer');
    hand = '<div class="so-section">🖐 Your hand' +
      (b.can_act && b.step === 'play'
        ? (SO_.selHand === null
          ? ' — tap a tile, then tap a highlighted display tile to capture it'
          : ' — now tap a highlighted display tile to capture it')
        : b.can_act && b.step === 'deer'
          ? ' — 🦌 tap a tile to add it to your panorama' : '') +
      '</div><div class="so-hand">' +
      (p.hand || []).map((tile, j) => soTile(tile,
        (SO_.selHand === j ? 'so-selected' : '') +
        (myTurn ? ' so-clickable' : ' so-dim'),
        myTurn ? `data-so-hand="${j}"` : '')).join('') +
      '</div>';
  } else if (b.phase === 'play') {
    hand = `<div class="so-line">🖐 Hand: ${p.hand_count} tiles</div>`;
  }
  const spiritList = (p.spirits || []).map(x =>
    `<span class="so-spiritchip">${soSpirit(x.type, 'so-spirit-mini')}` +
    `${SO_SPIRIT[x.type][1]}: ${SO_SPIRIT[x.type][2]}</span>`).join('');
  return `<div class="so-player${b.phase === 'play' && i === b.actor
      ? ' so-current' : ''}">` +
    `<div class="so-phead"><b>${b.phase === 'play' && i === b.actor
        ? '▶️ ' : ''}${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}` +
    `${mine ? ' (you)' : ''}</b>` +
    (b.phase !== 'lobby'
      ? `<span class="so-pill">⭐ ${s.total}</span>` +
        `<span class="so-pill">🏔️ panorama ${s.biggest}</span>` +
        `<span class="so-pill">🔥 fires ${s.fires}/${s.fires_present}</span>` +
        `<span class="so-pill">✨ spirits ${s.spirits}</span>` : '') +
    '</div>' +
    (b.phase !== 'lobby' ? soPanorama(b, p, i) : '') +
    (spiritList ? `<div class="so-spiritlist">${spiritList}</div>` : '') +
    hand + '</div>';
}

function soBoard(b) {
  if (b.phase === 'lobby') return '';
  // Display stacks: face-up tile, with a peek of the tile under it.
  let display = '';
  (b.display || []).forEach((stack, d) => {
    let act = '';
    if (b.can_act && b.step === 'play' && SO_.selHand !== null &&
        soOption(b, `capture${SO_.selHand}_${d}`)) {
      act = `capture${SO_.selHand}_${d}`;
    } else if (b.can_act && b.step === 'second' &&
        soOption(b, `second_capture${d}`)) {
      act = `second_capture${d}`;
    } else if (b.can_act && b.step === 'beetle' &&
        soOption(b, `beetle${d}`)) {
      act = `beetle${d}`;
    }
    display += '<div class="so-stack">' +
      (stack.under ? soTile(null, 'so-under') : '') +
      soTile(stack.tile,
        act ? 'so-target so-clickable' : '',
        act ? `data-so-act="${act}"` : '') +
      '</div>';
  });
  let html = '<div class="so-section">🏔️ Display — capture by matching ' +
    'row colour or column number</div>' +
    `<div class="so-display">${display || '<span class="so-line">empty</span>'}</div>`;
  // Supplies: deck, rainbows, spirits.
  html += '<div class="so-supplies">' +
    `<div class="so-supply">${soTile(null, 'so-mini')}` +
    `<span>deck ${b.deck_count}</span></div>` +
    `<div class="so-supply">${soTile('rainbow', 'so-mini')}` +
    `<span>rainbows ${b.rainbow_supply}</span></div>` +
    '<div class="so-supply"><div class="so-spirit so-spirit-mini" ' +
    'style="background-position:0 0" title="Face-down Spirits"></div>' +
    `<span>spirits ${b.spirit_deck_count}</span></div>`;
  (b.spirit_faceup || []).forEach((type, i) => {
    const canTake = b.can_act && b.step === 'spirit' &&
      (b.pending_options || []).some(o =>
        o.id.startsWith(`spirit_faceup${i}_`));
    html += `<div class="so-supply">${soSpirit(type,
      canTake ? 'so-target so-clickable' : '',
      canTake ? `data-so-spirit="faceup${i}"` : '')}` +
      `<span>${SO_SPIRIT[type][1]}</span></div>`;
  });
  html += '</div>';
  if (b.step === 'second' && b.second_tile) {
    html += '<div class="so-section">🎲 Second-chance tile: ' +
      soTileName(b.second_tile) +
      ' — tap a highlighted display tile to capture it</div>' +
      `<div class="so-hand">${soTile(b.second_tile, 'so-selected')}</div>`;
  }
  if (b.step === 'spirit_pick' && (b.drawn_spirits || []).length) {
    html += '<div class="so-section">✨ Tap the Spirit you meet ' +
      '(the other stays face up)</div><div class="so-hand">' +
      b.drawn_spirits.map((type, i) => soSpirit(type,
        'so-target so-clickable', `data-so-spirit="pick${i}"`)).join('') +
      '</div>';
  }
  return html;
}

function soRender(force) {
  const b = SO_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + SO_.selHand + '|' +
    JSON.stringify(SO_.selSpirit);
  if (!force && sig === SO_.sig) return;
  SO_.sig = sig;
  const actor = (b.players[b.actor] || {}).name || '';
  document.getElementById('soTurn').innerHTML =
    '<b>🏔️ Solstis</b>' +
    (b.phase === 'play'
      ? (b.can_act ? ' — your turn' : ` — ${escapeHtml(actor)} to move`)
      : '');
  document.getElementById('soMain').innerHTML = soBoard(b);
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
      'squares and light the peak fires.</p>';
  } else if (b.phase === 'game_end') {
    html = '<b>🏆 ' + escapeHtml((b.winners || []).join(' & ')) +
      ' wins!</b>' + (b.scores || []).map((s, i) =>
        `<div class="so-line">${escapeHtml(b.players[i].name)}: ` +
        `${s.total} ⭐ (panorama ${s.biggest} + fires ${s.fires} + ` +
        `spirits ${s.spirits})</div>`).join('');
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!b.can_act) {
    html = '<p>Waiting for the other explorer…</p>';
  } else if (b.step === 'play') {
    if (SO_.selHand !== null && soOption(b, `play${SO_.selHand}`)) {
      html = `<button class="so-actbtn" data-so-act="play${SO_.selHand}">` +
        '🌈 Play it to the display — second chance</button>' +
        '<p class="so-hint">That tile captures nothing in the display. ' +
        'Play it there and draw a second-chance tile: capture with it ' +
        'if you can, otherwise take a Rainbow.</p>';
    } else {
      html = '<p class="so-hint">' +
        (SO_.selHand === null
          ? 'Tap a hand tile. It captures a display tile of the same ' +
            'row colour or column number; both go into your panorama.'
          : 'Tap a highlighted display tile to capture it, or tap ' +
            'another hand tile.') + '</p>';
    }
  } else if (b.step === 'second') {
    html = '<p class="so-hint">Tap a highlighted display tile to ' +
      'capture it with the second-chance tile.</p>';
  } else if (b.step === 'rainbow' || b.step === 'rainbow_move') {
    html = '<p class="so-hint">🌈 Tap a highlighted cell in your ' +
      'panorama to place the Rainbow there. Rainbows connect ' +
      'sections and fire paths but score nothing.</p>';
  } else if (b.step === 'spirit') {
    if (SO_.selSpirit) {
      html = '<p class="so-hint">✨ Tap a highlighted ✨ in your ' +
        'panorama — the Spirit sits in the middle of that square.</p>';
    } else {
      html = ((b.spirit_faceup || []).length
        ? '<p class="so-hint">✨ Tap a face-up Spirit above to meet ' +
          'it, or draw 2 face-down Spirits and meet 1 of them.</p>'
        : '<p class="so-hint">✨ Draw 2 face-down Spirits and meet ' +
          '1 of them; the other stays face up.</p>') +
        (soOption(b, 'spirit_draw')
          ? '<button class="so-actbtn" data-so-act="spirit_draw">' +
            '✨ Draw 2 Spirits</button>' : '');
    }
  } else if (b.step === 'spirit_pick') {
    html = '<p class="so-hint">' + (SO_.selSpirit
      ? '✨ Tap a highlighted ✨ in your panorama — the Spirit sits ' +
        'in the middle of that square.'
      : '✨ Tap one of the drawn Spirits above to meet it.') + '</p>';
  } else if (b.step === 'deer') {
    html = '<p class="so-hint">🦌 Tap a hand tile to add it to your ' +
      'panorama. You draw 2 tiles at the end of your turn.</p>';
  } else if (b.step === 'beetle') {
    html = '<p class="so-hint">🪲 Tap a highlighted display tile to ' +
      'add it to your panorama.</p>';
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
  if (b.phase === 'game_end') show('soRematch'); else hide('soRematch');
}

async function soMove(action, extra) {
  if (SO_.pending) return;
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
  if (r.game || r.board) { SO_.board = r.game || r.board; soRender(); }
  else soRefresh();
}
async function soRefresh() {
  if (!SO_.chat_id) return;
  const q = '?chat_id=' + encodeURIComponent(SO_.chat_id) +
    '&init_data=' + encodeURIComponent(SO_.init);
  let r;
  try { r = await soApi('/api/solstis/game' + q); }
  catch (e) { soSchedule(); return; }
  if (r.game) { SO_.board = r.game; soRender(); }
  else soSchedule();
}
function soSchedule() {
  if (SO_.retry) clearTimeout(SO_.retry);
  SO_.retry = setTimeout(soLoad, 5000);
}
async function soSelect(chat_id) {
  if (!chat_id) return;
  SO_.chat_id = chat_id;
  if (SO_.timer) clearInterval(SO_.timer);
  SO_.timer = setInterval(soRefresh, 3000);
  await soRefresh();
}
async function soLoad() {
  const tg = tgInit();
  if (!tg.id) {
    document.getElementById('soTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('solstis') &&
      document.getElementById('solstis').classList.contains('hidden'))
    return;
  SO_.init = tg.init;
  const qp = new URLSearchParams(location.search);
  const pref = soChatId(tg.start) || soChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || soChatId(tg.chat_instance);
  let r;
  try {
    r = await soApi('/api/solstis/mygames?init_data=' +
      encodeURIComponent(tg.init));
  } catch (e) { soSchedule(); return; }
  const mine = r.games || [];
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  if (pick) await soSelect(pick.chat_id || pref);
  else if (pref) {
    const spec = await soApi('/api/solstis/game?chat_id=' +
      encodeURIComponent(pref) + '&init_data=' +
      encodeURIComponent(tg.init));
    if (spec.ok) await soSelect(pref);
    else {
      const cr = await soApi('/api/solstis/create', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await soSelect(cr.game.chat_id || pref);
      else soLog('⛔ ' + (cr.error || 'create failed'));
    }
  } else document.getElementById('soTurn').textContent =
    'Send /solstis in a chat to start.';
}
function soSpiritTap(kind, i) {
  const b = SO_.board;
  if (!b || !b.can_act) return;
  const squares = b.new_squares || [];
  const prefix = kind === 'faceup' ? `spirit_faceup${i}` : `spirit_pick${i}`;
  if (squares.length === 1) {
    soMove('act', {choice: `${prefix}_${squares[0][0]}_${squares[0][1]}`});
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
  on('soRematch', () => soMove('rematch'));
  ['soMain', 'soPlayers', 'soActions'].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener('click', ev => {
      const square = ev.target.closest('[data-so-square]');
      if (square && SO_.selSpirit) {
        soMove('act', {choice: SO_.selSpirit.prefix + '_' +
          square.dataset.soSquare});
        return;
      }
      const spirit = ev.target.closest('[data-so-spirit]');
      if (spirit) {
        const m = spirit.dataset.soSpirit.match(/^(faceup|pick)(\d+)$/);
        if (m) soSpiritTap(m[1], parseInt(m[2], 10));
        return;
      }
      const hand = ev.target.closest('[data-so-hand]');
      if (hand) {
        const j = parseInt(hand.dataset.soHand, 10);
        const b = SO_.board;
        if (b && b.step === 'deer') {
          soMove('act', {choice: 'deer' + j});
        } else {
          SO_.selHand = SO_.selHand === j ? null : j;
          soRender(true);
        }
        return;
      }
      const target = ev.target.closest('[data-so-act]');
      if (target) soMove('act', {choice: target.dataset.soAct});
    });
  });
}
soWire();
soLoad();
