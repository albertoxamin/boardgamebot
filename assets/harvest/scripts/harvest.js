const HV_ = {chat_id: null, init: '', board: null, timer: null, sig: ''};
// FB-0241: same tutorial as the Telegram lobby button.
const HV_HOW_TO_PLAY_URL = 'https://youtu.be/ZIHu4NqatVs?si=Qac_vbYKaZ13Jple&t=87';
// FB-0245: official video, second lobby button (as in Telegram).
const HV_HOW_TO_PLAY_OFFICIAL_URL = 'https://qrco.de/beRZMd';

function hvLog(s) {
  const e = document.getElementById('hvLog');
  if (e) e.textContent += s + '\n';
}

function hvApi(path, opts) { return fetch(path, opts).then(r => r.json()); }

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
    vp: 'hv-vp', worker: 'hv-worker', tractor: 'hv-tractor'
  }[kind] || '';
  return cls ? `<span class="hv-icon ${cls}"></span>${n === undefined ? '' : n}` : '';
}

function hvSunTile(tile) {
  if (!tile) return '<span class="hv-sunblank">?</span>';
  const x = {1: 0, 2: 25, 3: 50, 4: 75, 5: 100, 6: 0, 7: 25, 8: 50, 9: 75, 10: 100}[tile.id] || 0;
  const y = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 33.3333, 7: 33.3333, 8: 33.3333, 9: 33.3333, 10: 66.6667}[tile.id] || 0;
  return `<span class="hv-sun" style="background-position:${x}% ${y}%"></span>`;
}

function hvCrop(cell) {
  if (!cell || cell.kind !== 'crop') return '';
  const map = {wheat: 'hv-crop1', strawberry: 'hv-crop2', pumpkin: 'hv-crop3', blueberry_bush: 'hv-crop4'};
  let out = `<span class="hv-icon ${map[cell.crop] || ''}" title="${escapeHtml(cell.crop)}"></span>`;
  if (cell.has_blueberry) out += '<span class="hv-berry">🫐</span>';
  return out;
}

const HV_CHARS = {1:['Mick the Badger','Savvy Supervisor'],2:['Floyd the Beaver','Ace Architect'],
  3:['Leland the Frog','Water Wrangler'],4:['Remi the Deer','Gregarious Gatherer'],
  5:['Rose the Woodpecker','Humble Handybird'],6:['River the Fox','Mischievous Merchant'],
  7:['Jaime the Bunny','Hasty Herald'],8:['Penny the Pig','Curious Cultivator']};

function hvCharCard(p) {
  // FB-0236: chars.jpg is 8 cards left-to-right (BGA background-size
  // 800% 119.0476%); games started before characters were dealt fall
  // back to seat order so the card is still visible.
  const id = p.character || ((p.index % 8) + 1);
  const info = p.character_info || {};
  const name = info.name || (HV_CHARS[id] || [])[0] || '';
  const ability = info.ability || (HV_CHARS[id] || [])[1] || '';
  const x = ((id - 1) / 7 * 100).toFixed(4);
  return `<div class="hv-charwrap"><div class="hv-char" role="img" aria-label="${escapeHtml(name)}" title="${escapeHtml(name + ' — ' + ability + (info.text ? ': ' + info.text : ''))}" style="background-position:${x}% 0"></div><div class="hv-charname">${escapeHtml(p.name)}<br>${escapeHtml(name)}</div></div>`;
}

function hvFarm(p, me) {
  let cells = '';
  for (let r = 0; r < 4; r++) {
    for (let c = 0; c < 4; c++) {
      const cell = (p.board && p.board[r] && p.board[r][c]) || {};
      const kind = cell.kind || 'empty';
      const label = cell.name || kind;
      // FB-0238: sit each tile exactly on a printed plot of the
      // player-board art. BGA cell geometry (sources/harvest/bga/
      // harvest.css .hrv-x*/.hrv-y*/.hrv-cell): 6x6 plots starting at
      // left 16.1972%/top 8.7179%, step 11.3099%/13.7265%, cell
      // 10.9859% x 13.3333%. Our 4x4 board maps onto the centred
      // columns 1-4, rows 0-3, so tiles overlap the printed squares
      // instead of floating off-centre across them.
      const left = (27.5070 + c * 11.3099).toFixed(4);
      const top = (8.7179 + r * 13.7265).toFixed(4);
      cells += `<div class="hv-plot hv-${kind}" style="left:${left}%;top:${top}%" title="${escapeHtml(label)}">${hvCrop(cell)}${kind === 'forest' ? '🌲' : kind === 'building' ? '🏠' : ''}</div>`;
    }
  }
  const farmClass = 'hv-farm hv-farm' + (p.index >= 0 && p.index < 4 ? String(p.index + 1) : '1');
  return `<div class="${farmClass}"><div class="hv-farmname">${escapeHtml(p.name)}</div>${cells}</div>`;
}

function hvRender() {
  const b = HV_.board;
  if (!b) return;
  // Same anti-flicker guard as RVG (FB-0228): don't repaint the whole
  // board on every 3s poll when nothing changed.
  const sig = JSON.stringify(b);
  if (sig === HV_.sig) return;
  HV_.sig = sig;
  const turn = document.getElementById('hvTurn');
  const me = b.me || 0;
  const you = b.players && b.players[me];
  turn.innerHTML = `<b>🌾 Harvest</b> — round ${b.round || 1}/4 — ${escapeHtml(b.phase || '')}` +
    (b.current !== null && b.current !== undefined ? ` — ${b.can_act ? 'your move' : escapeHtml((b.players[b.current] || {}).name || 'other player')}` : '');

  const players = document.getElementById('hvPlayers');
  players.innerHTML = (b.players || []).map((p, i) => {
    const sun = hvSunTile(p.sunrise);
    const s = p.summary || {};
    return `<div class="hv-player ${i === b.current ? 'hv-active' : ''}">
      <b>${escapeHtml(p.name)}</b> ${sun}
      <div class="hv-res">${hvIcon('coins', p.coins)} ${hvIcon('fert', p.fertilizer)} ${hvIcon('water', p.water)}/${p.bucket_cap} ${hvIcon('vp', p.score)}
        🌾${s.wheat || 0} 🍓${s.strawberry || 0} 🎃${s.pumpkin || 0} 🫐${s.blueberry_bush || 0}</div>
      <div class="hv-seeds">${Object.entries(p.seeds || {}).filter(e => e[1]).map(e => hvIcon('seed' + ({wheat: 1, strawberry: 2, blueberry_bush: 3, pumpkin: 4}[e[0]] || 1), e[1])).join(' ')}</div>
    </div>`;
  }).join('');

  const board = document.getElementById('hvBoard');
  const sunrow = (b.sunrise_display || []).map(t => hvSunTile(t)).join(' ');
  const market = (b.market_row || []).map(t => `<span class="hv-market">${escapeHtml(t.label || '')}</span>`).join(' ');
  const buildings = (b.workshop || []).map(x => `<span class="hv-building">${escapeHtml(x.name)} (${x.cost})</span>`).join(' ');
  board.innerHTML = `<div class="hv-chars">${(b.players || []).map(p => hvCharCard(p)).join('')}</div>
    <div class="hv-boardstrip"><img src="/assets/harvest/images/harvest-board-left.jpg" alt="General Store"><img src="/assets/harvest/images/harvest-board-center.jpg" alt="Fields"><img src="/assets/harvest/images/harvest-board-right.jpg" alt="Workshop"></div>
    <div class="hv-marketrow"><b>Sunrise display:</b> ${sunrow || '—'} <b>Market:</b> ${market || '—'}</div>
    <div class="hv-workshop"><b>Workshop:</b> ${buildings || '—'}</div>
    <div class="hv-farms">${(b.players || []).map(p => hvFarm(p, me)).join('')}</div>`;

  const actions = document.getElementById('hvActions');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready.</p>';
  } else if (b.phase === 'game_end') {
    html = '<b>Game over</b><br>' + (b.scores || []).map(s => `${escapeHtml(s.name)}: ${s.score}${s.band ? ' — ' + escapeHtml(s.band) : ''}`).join('<br>');
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!b.can_act) {
    html = '<p>Waiting for the active player.</p>';
  } else if (b.phase === 'sunrise') {
    html = (b.sunrise_options || []).map(o => `<button id="hvSun${o.index}">Pick sunrise ${o.value} — ${escapeHtml(o.label)}</button>`).join('');
  } else if (b.phase === 'placement') {
    html = (b.available_spaces || []).map(o => `<button id="hvPlace" data-space="${escapeHtml(o.id)}">${escapeHtml(o.label)}</button>`).join('');
  } else if (b.phase === 'pending') {
    html = '<p>' + escapeHtml((b.pending || {}).kind || '') + '</p>' +
      (b.pending_options || []).filter(o => o.enabled).map(o => `<button id="hvAct" data-act="${escapeHtml(o.id)}">${escapeHtml(o.label)}</button>`).join('');
  }
  actions.innerHTML = html;

  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('hvJoin'); else hide('hvJoin');
  if (lobby && b.is_player) show('hvNpc'); else hide('hvNpc');
  if (lobby && b.is_player) show('hvStart'); else hide('hvStart');
  if (b.phase === 'game_end') show('hvRematch'); else hide('hvRematch');
  if (lobby) show('hvHowTo'); else hide('hvHowTo');
  if (lobby) show('hvHowToOfficial'); else hide('hvHowToOfficial');
  const log = document.getElementById('hvLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
}

async function hvMove(action, extra) {
  if (HV_.pending) return;
  HV_.pending = true;
  const body = Object.assign({chat_id: HV_.chat_id, action: action, init_data: HV_.init}, extra || {});
  let r;
  try { r = await hvApi('/api/harvest/move', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}); }
  catch (e) { HV_.pending = false; hvLog('⛔ move failed'); return; }
  HV_.pending = false;
  if (r.error) hvLog('⛔ ' + r.error);
  if (r.game || r.board) { HV_.board = r.game || r.board; hvRender(); }
  else hvRefresh();
}

async function hvRefresh() {
  if (!HV_.chat_id) return;
  const q = '?chat_id=' + encodeURIComponent(HV_.chat_id) + '&init_data=' + encodeURIComponent(HV_.init);
  let r;
  try { r = await hvApi('/api/harvest/game' + q); }
  catch (e) { hvSchedule(); return; }
  if (r.game) { HV_.board = r.game; hvRender(); }
  else hvSchedule();
}

function hvSchedule() {
  if (HV_.retry) clearTimeout(HV_.retry);
  HV_.retry = setTimeout(hvLoad, 5000);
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
  if (!tg.id) {
    document.getElementById('hvTurn').textContent = 'Open as Telegram Mini App via the bot link.';
    return;
  }
  // FB-0227: only load when this game's panel is the routed one (Café
  // Baras pattern) — otherwise opening e.g. Flip 7 (startapp=<chat>)
  // would fall through to creating a Harvest game in that chat.
  const route = String(tg.start || new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('harvest') && document.getElementById('harvest').classList.contains('hidden')) return;
  HV_.init = tg.init;
  const qp = new URLSearchParams(location.search);
  const pref = hvChatId(tg.start) || hvChatId(qp.get('app')) || parseInt(qp.get('chat_id'), 10) || hvChatId(tg.chat_instance);
  let r;
  try { r = await hvApi('/api/harvest/mygames?init_data=' + encodeURIComponent(tg.init)); }
  catch (e) { hvSchedule(); return; }
  const mine = r.games || [];
  const pick = mine.find(g => g.chat_id === pref) || mine.find(g => g.phase !== 'game_end') || mine[0];
  if (pick) await hvSelect(pick.chat_id || pref);
  else if (pref) {
    const spec = await hvApi('/api/harvest/game?chat_id=' + encodeURIComponent(pref) + '&init_data=' + encodeURIComponent(tg.init));
    if (spec.ok) await hvSelect(pref);
    else {
      const cr = await hvApi('/api/harvest/create', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await hvSelect(cr.game.chat_id || pref);
      else hvLog('⛔ ' + (cr.error || 'create failed'));
    }
  } else document.getElementById('hvTurn').textContent = 'Send /harvest in a chat to start.';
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
