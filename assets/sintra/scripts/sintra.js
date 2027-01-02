// Azul: Stained Glass of Sintra Mini App. Prefix si.
// Board is the UI: tap a colour group in a factory/centre to take
// it, tap your strip to place, tap a pane on the completed strip to
// keep it. Actions bar: glazier reset + lobby side toggle only.
const SI_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null, snapMem: {}};
const SI_REPLAY_MAX_MS = 12000;
const SI_HOW_TO_PLAY_URL =
  'https://en.doc.boardgamearena.com/Gamehelpazulstainedglassofsintra';
const SI_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/' +
  'assets/sintra/rulebook.pdf';
// Literal sheet paths: web_assets only serves referenced assets.
const SI_SHEETS = [
  '/assets/sintra/images/sintra-tiles.webp',
  '/assets/sintra/images/sintra-factory.webp',
  '/assets/sintra/images/sintra-bag.webp',
  '/assets/sintra/images/sintra-round-board.webp',
  '/assets/sintra/images/sintra-first-player.svg',
  '/assets/sintra/images/sintra-background-light.webp',
  '/assets/sintra/images/sintra-background-dark.webp',
  '/assets/sintra/images/cover.png',
  '/assets/sintra/images/sintra-board-a-5994a7.webp',
  '/assets/sintra/images/sintra-board-b-5994a7.webp',
  '/assets/sintra/images/sintra-strips-5994a7.webp',
  '/assets/sintra/images/sintra-glazier-5994a7.webp',
  '/assets/sintra/images/sintra-cube-5994a7.webp',
  '/assets/sintra/images/sintra-board-a-ed3c4b.webp',
  '/assets/sintra/images/sintra-board-b-ed3c4b.webp',
  '/assets/sintra/images/sintra-strips-ed3c4b.webp',
  '/assets/sintra/images/sintra-glazier-ed3c4b.webp',
  '/assets/sintra/images/sintra-cube-ed3c4b.webp',
  '/assets/sintra/images/sintra-board-a-e8c750.webp',
  '/assets/sintra/images/sintra-board-b-e8c750.webp',
  '/assets/sintra/images/sintra-strips-e8c750.webp',
  '/assets/sintra/images/sintra-glazier-e8c750.webp',
  '/assets/sintra/images/sintra-cube-e8c750.webp',
  '/assets/sintra/images/sintra-board-a-8c8b8a.webp',
  '/assets/sintra/images/sintra-board-b-8c8b8a.webp',
  '/assets/sintra/images/sintra-strips-8c8b8a.webp',
  '/assets/sintra/images/sintra-glazier-8c8b8a.webp',
  '/assets/sintra/images/sintra-cube-8c8b8a.webp'];
const SI_CELL = {white: 0, yellow: 1, teal: 2, pink: 3, orange: 4};
const SI_EMOJI = {white: '⚪', yellow: '🟡', teal: '🔵', pink: '🟣',
  orange: '🟠'};

function siLog(s) {
  const e = document.getElementById('siLog');
  if (e) e.textContent += s + '\n';
}
function siApi(path, opts) { return window.apiJson(path, opts); }
function siChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('sintra')) s = s.slice(6);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function siOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id);
}
function siCanAct(b) {
  if (SI_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.actor !== null && b.actor !== undefined && b.actor === b.me;
}
function siActAttr(act) {
  return act ? ' si-clickable" data-si-act="' + escapeHtml(act) : '';
}
function siPane(color, cls, fly) {
  return `<span class="si-pane ${cls || ''}"` +
    (fly ? ` data-si-fly="${fly}"` : '') +
    ` title="${color}" style="background-image:` +
    `url(/assets/sintra/images/sintra-tiles.webp);` +
    `background-size:500% 100%;background-position:` +
    `${SI_CELL[color] * 25}% 0"></span>`;
}

function siFactories(b) {
  const group = (tiles, source, index) => {
    const counts = {};
    tiles.forEach(t => { counts[t] = (counts[t] || 0) + 1; });
    return Object.keys(counts).map(color => {
      const id = source === 'center' ? 'take:c:' + color
        : `take:f:${index}:${color}`;
      const act = siCanAct(b) && siOption(b, id) ? id : '';
      return `<span class="si-group${siActAttr(act)}" ` +
        `data-si-fly="src:${source}:${index}:${color}" ` +
        `title="Take ${counts[color]}× ${color}">` +
        siPane(color).repeat(counts[color]) + '</span>';
    }).join('');
  };
  const facs = (b.factories || []).map((f, i) =>
    `<div class="si-factory" title="Factory ${i + 1}">` +
    (f.length ? group(f, 'factory', i)
              : '<span class="si-dim">empty</span>') + '</div>').join('');
  const center = (b.marker_center
    ? '<span class="si-marker" title="Starting tile">⭐</span>' : '') +
    group(b.center || [], 'center', 0);
  const rc = (b.round_colors || [])[b.round - 1];
  const rounds = (b.round_colors || []).map((c, i) =>
    `<span class="si-round${i === b.round - 1 ? ' si-round-now' : ''}"` +
    ` title="Round ${i + 1} bonus: ${c}">${siPane(c, 'si-pane-sm')}` +
    `<small>${['I', 'II', 'III', 'IV', 'V', 'VI'][i]}</small></span>`)
    .join('');
  return `<div class="si-rowlab">🏭 Factories · 🎯 centre · ` +
    `bonus ${rc ? SI_EMOJI[rc] + ' ' + rc : ''} · bag ${b.bag}</div>` +
    `<div class="si-factories">${facs}</div>` +
    `<div class="si-center">${center || '<span class="si-dim">centre empty</span>'}</div>` +
    `<div class="si-rounds">${rounds}</div>`;
}

function siPlayer(b, p, pi, big) {
  const isActor = b.actor === pi;
  const head = `<div class="si-head">${isActor ? '▶️ ' : ''}` +
    `<b>${escapeHtml(p.name)}</b> · ${p.score} pts · ` +
    `💥 broken ${p.broken_value}</div>`;
  if (!big) {
    const wins = p.windows.map(w =>
      w.map(x => x ? SI_EMOJI[x] : '·').join('')).join(' ');
    return `<div class="si-player si-small">${head}` +
      `<div class="si-dim">🪟 ${wins}</div></div>`;
  }
  const strips = p.strips.map((s, slot) => {
    const glazier = p.glazier === slot
      ? `<img class="si-glazier" alt="glazier" src=` +
        `"/assets/sintra/images/sintra-glazier-${p.seat}.webp">` : '';
    if (!s)
      return `<div class="si-stripwrap">${glazier}` +
        `<div class="si-strip si-strip-gone"></div></div>`;
    const placeId = 'place:' + slot;
    const placeAct = isActor && siCanAct(b) && siOption(b, placeId)
      ? placeId : '';
    const panes = s.panes.map((pane, i) => {
      if (!pane) return '';
      const keepId = 'keep:' + i;
      const keepAct = isActor && siCanAct(b) && b.pending &&
        b.pending.stage === 'keep' && b.pending.slot === slot &&
        siOption(b, keepId) ? keepId : '';
      const top = [91, 172, 253, 334, 415][i] / 535 * 100;
      return `<span class="si-strip-pane${siActAttr(keepAct)}" ` +
        `style="top:${top.toFixed(1)}%">` +
        siPane(pane, '', `pane:${pi}:${slot}:${i}`) + '</span>';
    }).join('');
    const opt = siOption(b, placeId);
    const ghost = placeAct && opt
      ? `<span class="si-ghost">+${opt.placed}` +
        `${opt.broken ? ' 💥' + opt.broken : ''}</span>` : '';
    return `<div class="si-stripwrap">${glazier}` +
      `<div class="si-strip${siActAttr(placeAct)}" ` +
      `title="Window ${slot + 1} (${b.window_values[slot]} pts)" ` +
      `style="background-image:url(/assets/sintra/images/` +
      `sintra-strips-${p.seat}.webp);background-size:800% 200%;` +
      `background-position:${(s.col / 7 * 100).toFixed(2)}% ` +
      `${s.side * 100}%">${panes}${ghost}</div></div>`;
  }).join('');
  const windows = p.windows.map((w, slot) =>
    `<div class="si-window" title="Window ${slot + 1}: ` +
    `${b.window_values[slot]} pts">` +
    w.map((x, i) => x
      ? siPane(x, 'si-pane-win', `win:${pi}:${slot}:${i}`)
      : '<span class="si-frame"></span>').join('') +
    `<small>${b.window_values[slot]}</small></div>`).join('');
  return `<div class="si-player">${head}` +
    `<div class="si-strips">${strips}</div>` +
    `<div class="si-wall" style="background-image:url(/assets/sintra/` +
    `images/sintra-board-${b.side}-${p.seat}.webp)">` +
    `<div class="si-windows">${windows}</div></div></div>`;
}

function siActions(b) {
  if (b.phase === 'lobby')
    return `<button class="si-actbtn" id="siSide">🪟 Palace side ` +
      `${(b.side || 'a').toUpperCase()} — tap to switch</button>`;
  if (b.phase === 'game_end') return '';
  if (SI_.replaying) return '<p>🤖 NPC is playing… tap to skip</p>';
  if (b.is_player === false)
    return '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  if (!siCanAct(b)) return '<p>Waiting for the other glaziers.</p>';
  const pend = b.pending;
  let hint = 'Tap a colour in a factory or the centre.';
  if (pend && pend.stage === 'place')
    hint = `Tap a strip at/right of your glazier for ` +
      `${pend.count}× ${SI_EMOJI[pend.color]}.`;
  if (pend && pend.stage === 'keep')
    hint = 'Strip complete! Tap the pane to keep in the window.';
  let html = `<div class="si-hint">${hint}</div>`;
  (b.pending_options || []).filter(o => o.kind === 'reset' || o.id === 'place:-1')
    .forEach(o => {
      html += `<button class="si-actbtn" data-si-act="${o.id}">` +
        escapeHtml(o.label) + '</button>';
    });
  return html;
}

function siPieceKeys(b) {
  const keys = new Set();
  (b.players || []).forEach((p, pi) => {
    p.strips.forEach((s, slot) => {
      if (s) s.panes.forEach((pane, i) => {
        if (pane) keys.add(`pane:${pi}:${slot}:${i}`);
      });
    });
    p.windows.forEach((w, slot) => w.forEach((x, i) => {
      if (x) keys.add(`win:${pi}:${slot}:${i}`);
    }));
  });
  return keys;
}
function siFlights(b, snaps) {
  const prev = SI_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const prevKeys = siPieceKeys(prev);
  const srcKeys = Object.keys(snaps).filter(k => k.startsWith('src:'));
  document.querySelectorAll('#sintra [data-si-fly]').forEach(el => {
    const key = el.dataset.siFly;
    if (key.startsWith('src:') || prevKeys.has(key)) return;
    // New pane on a strip/window: fly from its factory/centre group,
    // or from the strip when it was kept into the window.
    let snap = null;
    if (key.startsWith('win:')) {
      const slot = key.split(':')[2];
      snap = snaps[`pane:${key.split(':')[1]}:${slot}:0`] ||
        snaps[srcKeys[0]];
    } else {
      const color = b.pending && b.pending.color;
      snap = snaps[srcKeys.find(k => k.endsWith(':' + color))] ||
        snaps[srcKeys[0]];
    }
    if (!snap || !FX.flyTo(el, snap)) el.classList.add('si-pop');
  });
}

function siRender() {
  const b = SI_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + SI_.replaying;
  if (sig === SI_.sig) return;
  SI_.sig = sig;
  Object.assign(SI_.snapMem, FX.snap('[data-si-fly]', 'data-si-fly'));
  const flightSnaps = SI_.snapMem;
  const curP = (b.players || [])[b.actor] || {};
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🪟 Azul: Sintra' +
    (SI_.replaying
      ? ` — 🤖 ${curP.name || 'NPC'} is playing… tap to skip`
      : b.phase === 'game_end' || b.phase === 'lobby' ? ''
      : curP.name
      ? (siCanAct(b) ? ' — ▶️ your move'
                     : ` — ⏳ ${curP.name} to move`)
      : '');
  const lobby = b.phase === 'lobby';
  const seats = renderTableControls('si', b, SI_.replaying, 2);
  let endBanner = '';
  if (b.phase === 'game_end') {
    const order = (b.players || []).map((p, i) => i)
      .sort((x, y) => b.players[y].score - b.players[x].score);
    endBanner = '<div class="si-end"><b>🏆 ' +
      order.map(i => `${escapeHtml(b.players[i].name)} ` +
        `${b.players[i].score}`).join(' · ') + '</b></div>';
  }
  document.getElementById('siTurn').innerHTML =
    endBanner + seats + (lobby || b.phase === 'game_end' ? '' :
      `<div class="si-roundline">Round ${b.round}/6 · side ` +
      `${(b.side || 'a').toUpperCase()}</div>`);
  if (lobby) {
    document.getElementById('siMain').innerHTML =
      '<div class="si-cover"></div>';
  } else {
    const me = b.me || 0;
    const order = (b.players || []).map((p, i) => i)
      .sort((x, y) => (x === b.actor ? -1 : y === b.actor ? 1
                       : x === me ? -1 : y === me ? 1 : x - y));
    document.getElementById('siMain').innerHTML =
      siFactories(b) + order.map(i =>
        siPlayer(b, b.players[i], i, i === b.actor || i === me)).join('');
  }
  document.getElementById('siActions').innerHTML = siActions(b);
  const sideBtn = document.getElementById('siSide');
  if (sideBtn) sideBtn.addEventListener('click', () => siMove('side'));
  const log = document.getElementById('siLog');
  if (log) log.innerHTML = (b.log || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => {
    const e = document.getElementById(id);
    if (e) e.classList.remove('hidden');
  };
  const hide = id => {
    const e = document.getElementById(id);
    if (e) e.classList.add('hidden');
  };
  if (b.phase === 'game_end' && !SI_.replaying) show('siRematch');
  else hide('siRematch');
  show('siHowTo');
  show('siRulebook');
  siFlights(b, flightSnaps);
  SI_.prevBoard = b;
}
async function siMove(action, extra) {
  if (SI_.pending || SI_.replaying) return;
  SI_.pending = true;
  const body = Object.assign({chat_id: SI_.chat_id,
    action: action, init_data: SI_.init}, extra || {});
  let r;
  try {
    r = await siApi('/api/sintra/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) {
    SI_.pending = false;
    siLog('⛔ move failed');
    return;
  }
  SI_.pending = false;
  if (r.error) siLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    siReplay(r.npc_replay, r.game);
    return;
  }
  if (r.game || r.board) {
    SI_.board = r.game || r.board;
    siRender();
  } else siRefresh();
}
function siReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { SI_.board = b; },
    render: siRender,
    maxTotalMs: SI_REPLAY_MAX_MS,
    onStart: () => { SI_.replaying = true; },
    onDone: () => { SI_.replaying = false; }});
}
async function siRefresh() {
  if (!SI_.chat_id || SI_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(SI_.chat_id) +
    '&init_data=' + encodeURIComponent(SI_.init);
  let r;
  try {
    r = await siApi('/api/sintra/game' + q);
  } catch (e) { siLoadError(); return; }
  if (r.game) {
    SI_.board = r.game;
    try { siRender(); } catch (e) { siLoadError(); }
  } else siLoadError();
}
function siSchedule() {
  if (SI_.retry) clearTimeout(SI_.retry);
  SI_.retry = setTimeout(siLoad, window.retryMs(SI_));
}
// Never leave a blank panel: any load failure shows a message
// and retries (Solstis FB-0355 pattern).
function siLoadError() {
  if (!SI_.board) {
    document.getElementById('siTurn').textContent =
      '🪟 Sintra — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  siSchedule();
}
async function siSelect(chat_id) {
  if (!chat_id) return;
  SI_.chat_id = chat_id;
  if (SI_.timer) clearInterval(SI_.timer);
  SI_.timer = setInterval(siRefresh, 3000);
  await siRefresh();
}
async function siLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('sintra') &&
      document.getElementById('sintra').classList.contains('hidden'))
    return;
  // Never-blank loader (Solstis FB-0355 pattern).
  document.getElementById('sintra').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'sintra'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('siTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  SI_.init = tg.init;
  if (!SI_.board) {
    document.getElementById('siTurn').textContent =
      '🪟 Sintra — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = siChatId(tg.start) || siChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || siChatId(tg.chat_instance);
  let mine = [], mineFailed = false;
  try {
    const r = await siApi('/api/sintra/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await siSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await siApi('/api/sintra/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await siSelect(pref);
      else {
        const cr = await siApi('/api/sintra/create',
          {method: 'POST',
           headers: {'Content-Type': 'application/json'},
           body: JSON.stringify({init_data: tg.init,
                                 chat_id: pref})});
        if (cr.game) await siSelect(cr.game.chat_id || pref);
        else siLoadError();
      }
    } else if (mineFailed) siLoadError();
    else document.getElementById('siTurn').textContent =
      'Send /sintra in a chat to start.';
  } catch (e) { siLoadError(); }
}
function siOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp &&
        Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function siWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('siJoin', () => siMove('join'));
  on('siNpc', () => siMove('join_npc'));
  on('siStart', () => siMove('start'));
  on('siRematch', () => siMove('rematch'));
  on('siHowTo', () => siOpen(SI_HOW_TO_PLAY_URL));
  on('siRulebook', () => siOpen(SI_RULEBOOK_URL));
  ['siMain', 'siActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-si-act]');
      if (!target || target.disabled) return;
      siMove('act', {choice: target.dataset.siAct});
    });
  });
}
siWire();
siLoad();
