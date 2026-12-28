// Kelp Mini App (FB-0365).  Prefix kp.
// Board is the UI: tap blocks/zones/current spaces/cards/dice
// where they map to a pending option; the actions bar carries
// only the unmapped choices (draw, done, end turn...).
const KP_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null, snapMem: {}};
const KP_REPLAY_MAX_MS = 12000;
const KP_HOW_TO_PLAY_URL =
  'https://www.youtube.com/watch?v=RuPmCXLwj9I';
const KP_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/' +
  'assets/kelp/rulebook.pdf';
// Literal sheet paths: web_assets only serves referenced assets.
const KP_SHEETS = [
  '/assets/kelp/images/kelp-board.webp',
  '/assets/kelp/images/kelp-cards-octopus.webp',
  '/assets/kelp/images/kelp-cards-shark.webp',
  '/assets/kelp/images/kelp-blocks.webp',
  '/assets/kelp/images/kelp-growth.webp',
  '/assets/kelp/images/kelp-dice.webp',
  '/assets/kelp/images/kelp-sprites.webp',
  '/assets/kelp/images/kelp-bg.webp',
  '/assets/kelp/images/cover.jpg'];
// BGA sprite cells (release kelp/261228-1200, CSS grids):
// octopus cards 7x5 of 295x411, shark cards 7x4 of 206x318.
const KP_OCTO_CELL = {1:[4,0],2:[4,1],3:[0,2],4:[1,2],5:[3,2],
  6:[2,2],7:[4,2],8:[5,0],9:[2,3],10:[5,2],11:[5,1],12:[0,3],
  13:[6,1],14:[1,3],15:[2,4],16:[3,3],17:[4,3],18:[6,2],
  19:[5,3],20:[6,3],21:[0,4],22:[6,0]};
const KP_SHARK_CELL = {1:[0,0],2:[1,0],3:[2,0],4:[3,0],5:[0,1],
  6:[1,1],7:[2,1],8:[3,1],9:[4,0],10:[4,1],11:[0,2],12:[2,2],
  13:[1,2],14:[4,2],15:[3,2],16:[5,1],17:[5,0],18:[6,0],
  19:[5,2],20:[0,3],21:[6,1],22:[6,2],23:[1,3]};
const KP_DIE_CELL = {B:{1:[0,0],2:[1,0],3:[1,1],4:[2,0],5:[0,1],
    6:[2,1]},
  Y:{1:[0,2],2:[1,2],3:[2,2],4:[3,0],5:[3,1],6:[3,2]},
  R:{1:[2,3],2:[0,3],3:[4,1],4:[4,0],5:[1,3],6:[3,3]}};
const KP_DIE_EMOJI = {B: '🟦', Y: '🟨', R: '🟥'};

function kpLog(s) {
  const e = document.getElementById('kpLog');
  if (e) e.textContent += s + '\n';
}
function kpApi(path, opts) { return window.apiJson(path, opts); }
function kpChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('kelp')) s = s.slice(4);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function kpOption(b, id) {
  return (b.pending_options || [])
    .find(o => o.id === id && o.enabled !== false);
}
function kpCanAct(b) {
  if (KP_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.actor !== null && b.actor !== undefined &&
    b.actor === b.me;
}
function kpSprite(url, col, row, cols, rows) {
  return `background-image:url(${url});` +
    `background-size:${cols * 100}% ${rows * 100}%;` +
    `background-position:${cols > 1 ? (col / (cols - 1) * 100)
      .toFixed(2) : 0}% ` +
    `${rows > 1 ? (row / (rows - 1) * 100).toFixed(2) : 0}%`;
}
function kpCard(card, act, flyKey) {
  const isShark = card.dice !== undefined && card.kind === null;
  const cell = isShark ? KP_SHARK_CELL[card.id]
    : KP_OCTO_CELL[card.id];
  const url = isShark ? '/assets/kelp/images/kelp-cards-shark.webp'
    : '/assets/kelp/images/kelp-cards-octopus.webp';
  const cols = 7, rows = isShark ? 4 : 5;
  const dice = (card.dice || '').split('')
    .map(c => KP_DIE_EMOJI[c] || '').join('');
  return `<div class="kp-card` +
    (act ? ' kp-clickable" data-kp-act="' + escapeHtml(act) : '') +
    `" ${flyKey ? `data-kp-fly="${flyKey}"` : ''} ` +
    `title="${escapeHtml(card.name)}: ${escapeHtml(card.text)}">` +
    `<div class="kp-cardart" style="${cell ?
      kpSprite(url, cell[0], cell[1], cols, rows) : ''}"></div>` +
    `<div class="kp-cardtext"><b>${escapeHtml(card.name)}</b> ` +
    `<span class="kp-cost">${isShark ? '⚡' + card.cost
      : '👁' + card.cost}</span>${dice}<br>` +
    `${escapeHtml(card.text)}</div></div>`;
}
function kpDie(d, act) {
  const cell = (KP_DIE_CELL[d.colour] || {})[d.value];
  return `<div class="kp-die` +
    (act ? ' kp-clickable" data-kp-act="' + escapeHtml(act) : '') +
    `" data-kp-fly="die:${d.colour}${d.value}" ` +
    `style="${cell ? kpSprite('/assets/kelp/images/kelp-dice.webp',
      cell[0], cell[1], 5, 4) : ''}" ` +
    `title="${d.colour} die ${d.value}"></div>`;
}

// Which option does tapping zone z / space p mean?
function kpZoneAct(b, z) {
  if (!kpCanAct(b)) return '';
  for (const pre of ['pay:', 'swap1:', 'swap2:', 'shuf:', 'place:',
                     'hide:', 'learn_place:', 'trap_swap:',
                     'escape_shuffle:', 'escape_swap:'])
    if (kpOption(b, pre + z)) return pre + z;
  const searches = (b.pending_options || []).filter(o =>
    o.id.startsWith('search:') && o.id.endsWith(':' + z));
  if (searches.length) return searches[0].id;
  return '';
}
function kpSpaceAct(b, p) {
  if (!kpCanAct(b)) return '';
  if (kpOption(b, 'move:' + p)) return 'move:' + p;
  if (kpOption(b, 'trap_den:' + p)) return 'trap_den:' + p;
  if (kpOption(b, 'trap_current:' + p)) return 'trap_current:' + p;
  if (kpOption(b, 'escape_den:' + p)) return 'escape_den:' + p;
  const currents = (b.pending_options || []).filter(o =>
    o.id.startsWith('current:') && o.id.endsWith(':' + p));
  if (currents.length) return currents[0].id;
  return '';
}

function kpBoard(b) {
  if (!b.blocks || !b.blocks.length) return '';
  const zones = b.blocks.map(blk => {
    const z = blk.zone;
    const a = kpZoneAct(b, z);
    const label = blk.empty ? '⬜'
      : blk.kind === 'hidden' ? '🪵'
      : blk.emoji;
    return `<div class="kp-zone kp-zone-${b.zone_kinds[z]}` +
      (blk.revealed ? ' kp-revealed' : '') +
      (a ? ' kp-clickable" data-kp-act="' + a : '') +
      `" data-kp-fly="block:${z}:${blk.kind}:${blk.revealed}" ` +
      `title="Zone ${z + 1} (${b.zone_kinds[z]}, ${b.zone_values[z]}+)` +
      `${blk.label ? ' ' + escapeHtml(blk.label) : ''}">` +
      `<span class="kp-block">${label}</span>` +
      `<span class="kp-zval">${b.zone_values[z]}+</span></div>`;
  }).join('');
  const spaces = (b.spaces || []).map((sp, p) => {
    const a = kpSpaceAct(b, p);
    const cur = (b.currents || {})[String(p)];
    const shark = b.shark_pos === p;
    // board art is 1200x1555; show the forest crop (y 60..1180)
    const left = (sp.x / 1200 * 100).toFixed(1);
    const top = ((sp.y - 60) / 1120 * 100).toFixed(1);
    return `<div class="kp-space` + (shark ? ' kp-sharkhere' : '') +
      (a ? ' kp-clickable" data-kp-act="' + a : '') +
      `" style="left:${left}%;top:${top}%" ` +
      `title="Current space ${p + 1}${cur ? ' 🌊' + cur.value : ''}">` +
      (shark ? '🦈' : cur ? '🌊' + cur.value : '·') + '</div>';
  }).join('');
  return `<div class="kp-forest"><div class="kp-zones">${zones}</div>` +
    spaces + '</div>';
}

function kpTracks(b) {
  if (!b.octo || !b.shark) return '';
  const o = b.octo, s = b.shark;
  const growth = s.growth.map((n, i) =>
    `<span class="kp-chip" title="Growth ${i + 1}">🌱${i + 1}:` +
    `${s.growth_done[i] ? '✔' : n + '/3'}</span>`).join('');
  return '<div class="kp-tracks">' +
    `<span class="kp-chip">🍽 Food ${o.food_track.length}/4</span>` +
    `<span class="kp-chip">🦈 Hunger ${s.hunger.length}/7</span>` +
    growth +
    `<span class="kp-chip">🎲 Bag ${s.bag_count}</span>` +
    `<span class="kp-chip">🐙 Hand ${o.hand_count}/${o.hand_size} · ` +
    `deck ${o.draw_count}</span>` +
    `<span class="kp-chip">⚔️ 🐙${o.conf.length} 🦈${s.conf.length}</span>` +
    '</div>';
}

function kpPools(b) {
  if (!b.shark) return '';
  const s = b.shark;
  let html = '';
  if (s.pool && s.pool.length)
    html += '<div class="kp-rowlab">🎲 Shark pool</div>' +
      '<div class="kp-row">' + s.pool.map((d, i) => {
        const a = kpCanAct(b) && kpOption(b, 'reroll:' + i)
          ? 'reroll:' + i : '';
        return kpDie(d, a);
      }).join('') + '</div>';
  if (s.energy && s.energy.length)
    html += '<div class="kp-rowlab">⚡ Stored Energy</div>' +
      '<div class="kp-row">' +
      s.energy.map(d => kpDie(d, '')).join('') + '</div>';
  if (s.market && s.market.length && b.phase !== 'lobby')
    html += '<div class="kp-rowlab">🦈 Shark card market</div>' +
      '<div class="kp-row">' + s.market.map((card, i) => {
        const a = kpCanAct(b) && kpOption(b, 'buy:' + i)
          ? 'buy:' + i : '';
        return kpCard(card, a, 'market:' + card.id);
      }).join('') + '</div>';
  if (s.cards && s.cards.length)
    html += '<div class="kp-rowlab">🦈 Shark cards in hand</div>' +
      '<div class="kp-row">' + s.cards.map((card, i) => {
        const a = kpCanAct(b) && kpOption(b, 'sharkcard:' + i)
          ? 'sharkcard:' + i : '';
        return kpCard(card, a, 'sharkcard:' + card.id);
      }).join('') + '</div>';
  return html;
}

function kpHand(b) {
  if (!b.octo) return '';
  let html = '';
  if (b.octo.hand && b.octo.hand.length)
    html += '<div class="kp-rowlab">🐙 Your Octopus hand</div>' +
      '<div class="kp-row">' + b.octo.hand.map((card, i) => {
        const a = kpCanAct(b) && kpOption(b, 'play:' + i)
          ? 'play:' + i : '';
        return kpCard(card, a, 'hand:' + card.id);
      }).join('') + '</div>';
  const piles = b.octo.piles || {};
  html += '<div class="kp-rowlab">📚 Learn piles: ' +
    Object.keys(piles).map(k => {
      const a = kpCanAct(b) && kpOption(b, 'learn_card:' + k)
        ? 'learn_card:' + k : '';
      return `<span class="kp-chip` +
        (a ? ' kp-clickable" data-kp-act="' + a : '') +
        `">${k} ×${piles[k]}</span>`;
    }).join(' ') + '</div>';
  if (b.octo.eat_top)
    html += '<div class="kp-row">🍽 Next Eat: ' +
      kpCard(b.octo.eat_top, '', '') + '</div>';
  return html;
}

// Options already tappable on the board (not repeated as buttons).
function kpMapped(id) {
  return /^(pay:|swap1:|swap2:|shuf:|place:|hide:\d|learn_place:|trap_swap:|escape_shuffle:|escape_swap:|escape_den:|search:\d|move:\d|current:|trap_den:|trap_current:|play:\d|buy:\d|sharkcard:\d|learn_card:|reroll:\d)/.test(id);
}
function kpActions(b) {
  if (b.phase === 'lobby' || b.phase === 'game_end') return '';
  if (KP_.replaying) return '<p>🤖 NPC is playing… tap to skip</p>';
  if (b.is_player === false)
    return '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  if (!kpCanAct(b)) return '<p>Waiting for the other player.</p>';
  let html = '<p class="kp-hint">' + escapeHtml(b.hint || '') + '</p>';
  (b.pending_options || []).filter(o => !kpMapped(o.id))
    .forEach(o => {
      html += `<button class="kp-actbtn" data-kp-act="${o.id}"` +
        (o.enabled === false ? ' disabled' : '') + '>' +
        escapeHtml(o.label) + '</button>';
    });
  return html;
}

function kpFlights(b, snaps, seats) {
  const prev = KP_.prevBoard;
  if (!prev || prev.phase === 'lobby') return;
  const prevBlocks = {};
  (prev.blocks || []).forEach(blk => {
    prevBlocks[blk.zone] = blk.kind + ':' + blk.revealed;
  });
  document.querySelectorAll('#kelp [data-kp-fly]').forEach(el => {
    const key = el.dataset.kpFly;
    if (key.startsWith('block:')) {
      const parts = key.split(':');
      const z = parts[1];
      if (prevBlocks[z] === parts[2] + ':' + parts[3]) return;
      // swapped/shuffled/revealed block: fly from its old zone if
      // the same kind was elsewhere, else pop in place.
      const from = Object.keys(prevBlocks).find(oz =>
        oz !== z && prevBlocks[oz].startsWith(parts[2] + ':'));
      const snap = from !== undefined
        ? snaps['block:' + from + ':' + prevBlocks[from]] : null;
      if (!snap || !FX.flyTo(el, snap)) el.classList.add('kp-pop');
      return;
    }
    if (key.startsWith('market:')) return;
    const seen = JSON.stringify(prev).includes(
      '"' + key.split(':')[1] + '"');
    if (!seen) el.classList.add('kp-pop');
  });
  // Shark marker slides via pop on the new space.
  if (prev.shark_pos !== b.shark_pos) {
    const el = document.querySelector('#kelp .kp-sharkhere');
    if (el) el.classList.add('kp-pop');
  }
}

function kpRender() {
  const b = KP_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + KP_.replaying;
  if (sig === KP_.sig) return;
  KP_.sig = sig;
  Object.assign(KP_.snapMem, FX.snap('[data-kp-fly]', 'data-kp-fly'));
  const flightSnaps = KP_.snapMem;
  const flightSeats = FX.snap('[data-kp-player]', 'data-kp-player');
  const curP = (b.players || [])[b.actor] || {};
  const cur = curP.name || '';
  const roleEmoji = curP.role === 'octopus' ? '🐙'
    : curP.role === 'shark' ? '🦈' : '';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🦈🐙 Kelp' +
    (KP_.replaying
      ? ` — 🤖 ${curP.npc ? cur : 'NPC'} is playing… tap to skip`
      : b.phase === 'game_end' ? ''
      : b.phase !== 'lobby' && cur
      ? (kpCanAct(b) ? ` — ▶️ your move ${roleEmoji}`
                     : ` — ⏳ ${roleEmoji} ${cur} to move`)
      : '');
  const lobby = b.phase === 'lobby';
  const seats = renderTableControls('kp', b, KP_.replaying);
  document.getElementById('kpTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="kp-end"><b>🏆 ' +
        escapeHtml(b.win_reason || 'Game over') + '</b></div>'
      : seats + (lobby ? '' :
        `<div class="kp-round">Turn ${b.turn} · ` +
        (b.players || []).map(p =>
          `${p.role === 'octopus' ? '🐙' : '🦈'} ` +
          escapeHtml(p.name)).join(' vs ') + '</div>');
  document.getElementById('kpMain').innerHTML = lobby ? '' :
    kpTracks(b) + kpBoard(b) + kpHand(b) + kpPools(b);
  document.getElementById('kpActions').innerHTML = kpActions(b);
  const log = document.getElementById('kpLog');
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
  if (b.phase === 'game_end' && !KP_.replaying) show('kpRematch');
  else hide('kpRematch');
  show('kpHowTo');
  show('kpRulebook');
  kpFlights(b, flightSnaps, flightSeats);
  KP_.prevBoard = b;
}
async function kpMove(action, extra) {
  if (KP_.pending || KP_.replaying) return;
  KP_.pending = true;
  const body = Object.assign({chat_id: KP_.chat_id,
    action: action, init_data: KP_.init}, extra || {});
  let r;
  try {
    r = await kpApi('/api/kelp/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) {
    KP_.pending = false;
    kpLog('⛔ move failed');
    return;
  }
  KP_.pending = false;
  if (r.error) kpLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    kpReplay(r.npc_replay, r.game);
    return;
  }
  if (r.game || r.board) {
    KP_.board = r.game || r.board;
    kpRender();
  } else kpRefresh();
}
function kpReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { KP_.board = b; },
    render: kpRender,
    maxTotalMs: KP_REPLAY_MAX_MS,
    onStart: () => { KP_.replaying = true; },
    onDone: () => { KP_.replaying = false; }});
}
async function kpRefresh() {
  if (!KP_.chat_id || KP_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(KP_.chat_id) +
    '&init_data=' + encodeURIComponent(KP_.init);
  let r;
  try {
    r = await kpApi('/api/kelp/game' + q);
  } catch (e) { kpLoadError(); return; }
  if (r.game) {
    KP_.board = r.game;
    try { kpRender(); } catch (e) { kpLoadError(); }
  } else kpLoadError();
}
function kpSchedule() {
  if (KP_.retry) clearTimeout(KP_.retry);
  KP_.retry = setTimeout(kpLoad, window.retryMs(KP_));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function kpLoadError() {
  if (!KP_.board) {
    document.getElementById('kpTurn').textContent =
      '🦈🐙 Kelp — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  kpSchedule();
}
async function kpSelect(chat_id) {
  if (!chat_id) return;
  KP_.chat_id = chat_id;
  if (KP_.timer) clearInterval(KP_.timer);
  KP_.timer = setInterval(kpRefresh, 3000);
  await kpRefresh();
}
async function kpLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('kelp') &&
      document.getElementById('kelp').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern).
  document.getElementById('kelp').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'kelp'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('kpTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  KP_.init = tg.init;
  if (!KP_.board) {
    document.getElementById('kpTurn').textContent =
      '🦈🐙 Kelp — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = kpChatId(tg.start) || kpChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || kpChatId(tg.chat_instance);
  let mine = [], mineFailed = false;
  try {
    const r = await kpApi('/api/kelp/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await kpSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await kpApi('/api/kelp/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await kpSelect(pref);
      else {
        const cr = await kpApi('/api/kelp/create',
          {method: 'POST',
           headers: {'Content-Type': 'application/json'},
           body: JSON.stringify({init_data: tg.init,
                                 chat_id: pref})});
        if (cr.game) await kpSelect(cr.game.chat_id || pref);
        else kpLoadError();
      }
    } else if (mineFailed) kpLoadError();
    else document.getElementById('kpTurn').textContent =
      'Send /kelp in a chat to start.';
  } catch (e) { kpLoadError(); }
}
function kpOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp &&
        Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function kpWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('kpJoin', () => kpMove('join'));
  on('kpNpc', () => kpMove('join_npc'));
  on('kpStart', () => kpMove('start'));
  on('kpRematch', () => kpMove('rematch'));
  on('kpHowTo', () => kpOpen(KP_HOW_TO_PLAY_URL));
  on('kpRulebook', () => kpOpen(KP_RULEBOOK_URL));
  ['kpMain', 'kpActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-kp-act]');
      if (!target || target.disabled) return;
      kpMove('act', {choice: target.dataset.kpAct});
    });
  });
}
kpWire();
kpLoad();
