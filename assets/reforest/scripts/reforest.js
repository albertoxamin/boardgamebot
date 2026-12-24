const RF_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null, snapMem: {}};
const RF_REPLAY_MAX_MS = 9000;
// FB-0327: tutorial Annalisa linked for the 🎥 How to play button.
const RF_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=4JURx7RLZa8';
const RF_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/reforest/rulebook.pdf';
// Sprite sheets (BGA 260210-1342, verified visually): plants
// 1-48 and 49-91 in 8x6 grids (cell 461x644), visitors 1-10 in
// an 8x2 grid.  The art's effect band is blank (BGA overlays the
// text), so the effect is rendered over the band here.
const RF_SHEETS = {
  plants0: '/assets/reforest/images/reforest-plants-0.webp',
  plants1: '/assets/reforest/images/reforest-plants-1.webp',
  visitors: '/assets/reforest/images/reforest-visitors.webp',
  plantBack: '/assets/reforest/images/reforest-plant-back.webp',
  visitorBack: '/assets/reforest/images/reforest-visitor-back.webp',
};
const RF_SPACE_ELEV = ['H', 'M', 'M', 'L', 'L', 'L'];
const RF_TRAIT = {F: '🌼', R: '🍒', E: '🌲', C: '🌰'};

function rfLog(s) {
  const e = document.getElementById('rfLog');
  if (e) e.textContent += s + '\n';
}
function rfApi(path, opts) { return window.apiJson(path, opts); }
function rfChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('reforest')) s = s.slice('reforest'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function rfOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function rfCanAct(b) {
  if (RF_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function rfCan(b, id) { return !!(rfCanAct(b) && rfOption(b, id)); }
function rfCard(b, cid) { return (b.cards || {})[String(cid)] || {}; }
function rfVisitor(b, vid) {
  return (b.visitor_cards || {})[String(vid)] || {};
}
function rfPlantStyle(cid) {
  const i = (cid - 1) % 48, col = i % 8, row = Math.floor(i / 8);
  const sheet = cid <= 48 ? RF_SHEETS.plants0 : RF_SHEETS.plants1;
  return `background-image:url(${sheet});background-size:800% 600%;` +
    `background-position:${(col / 7 * 100).toFixed(2)}% ` +
    `${(row / 5 * 100).toFixed(2)}%`;
}
function rfVisitorStyle(vid) {
  const i = vid - 1, col = i % 8, row = Math.floor(i / 8);
  return `background-image:url(${RF_SHEETS.visitors});` +
    'background-size:800% 200%;' +
    `background-position:${(col / 7 * 100).toFixed(2)}% ` +
    `${row * 100}%`;
}
function rfActAttr(act) {
  return act ? ` rf-clickable" data-rf-act="${escapeHtml(act)}` : '';
}
// One plant card with its effect overlaid on the blank band.
function rfPlantCard(b, cid, act, cls, badge) {
  const c = rfCard(b, cid);
  const traits = (c.traits || []).map(t => RF_TRAIT[t] || '').join('');
  const title = `${c.name || 'Plant'} — cost ${c.cost}` +
    `${c.cost_star ? '*' : ''}, ⭐${c.value}, ${c.height}m ${traits}. ` +
    `${c.effect || ''}`;
  return `<div class="rf-card ${cls || ''}${rfActAttr(act)}" ` +
    `data-rf-cid="${cid}" ` +
    `style="${rfPlantStyle(cid)}" title="${escapeHtml(title)}">` +
    `<div class="rf-effect rf-effect-${c.effect_kind || 'played'}">` +
    `${escapeHtml(c.effect || '')}</div>` +
    (badge ? `<span class="rf-badge">${escapeHtml(badge)}</span>` : '') +
    '</div>';
}
function rfBackCard(act, cls, badge, visitor) {
  const img = visitor ? RF_SHEETS.visitorBack : RF_SHEETS.plantBack;
  return `<div class="rf-card ${cls || ''}${rfActAttr(act)}" ` +
    `style="background-image:url(${img});background-size:cover" ` +
    `title="${visitor ? 'Visitor deck' : 'Plant deck'}">` +
    (badge ? `<span class="rf-badge">${escapeHtml(badge)}</span>` : '') +
    '</div>';
}
function rfVisitorCard(b, vid, cls, badge) {
  const v = rfVisitor(b, vid);
  const title = `${v.name || 'Visitor'} (⭐${v.value || 5}) — ` +
    `${v.goal || ''}`;
  return `<div class="rf-card ${cls || ''}" data-rf-vid="${vid}" ` +
    `style="${rfVisitorStyle(vid)}" title="${escapeHtml(title)}">` +
    `<div class="rf-visitor-name">${escapeHtml(v.name || '')}</div>` +
    `<div class="rf-visitor-goal">${escapeHtml(v.goal || '')}</div>` +
    (badge ? `<span class="rf-badge">${escapeHtml(badge)}</span>` : '') +
    '</div>';
}

function rfBoard(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="rf-top">';
  // Round-end visitors, left to right.
  html += '<div class="rf-goals">';
  (b.goals || []).forEach(goal => {
    html += rfVisitorCard(b, goal.visitor, 'rf-sz-goal',
      `R${goal.round}` + (goal.tucked ? ` · 🂠${goal.tucked}` : ''));
  });
  if (!(b.goals || []).length)
    html += '<span class="rf-none">no visitors left</span>';
  html += '</div><div class="rf-nursery">';
  // Deck: tap to gather from it (choose -> gather -> draw).
  const deckAct = rfCan(b, 'draw_deck') ? 'draw_deck'
    : rfCan(b, 'gather') ? 'rf_gather_deck' : '';
  html += rfBackCard(deckAct,
    'rf-sz-nursery rf-deck' + (deckAct ? ' rf-target' : ''),
    String(b.deck_count));
  (b.nursery || []).forEach((cid, i) => {
    if (cid === null || cid === undefined) {
      html += '<div class="rf-card rf-sz-nursery rf-empty"></div>';
      return;
    }
    const act = rfCan(b, 'draw_nursery_' + i)
      ? 'draw_nursery_' + i
      : rfCan(b, 'solo_discard_nursery_' + i)
        ? 'solo_discard_nursery_' + i
        : rfCan(b, 'gather') ? 'rf_gather_nursery_' + i : '';
    html += rfPlantCard(b, cid, act,
      'rf-sz-nursery' + (act ? ' rf-target' : ''));
  });
  html += `<div class="rf-round">🍂 Round ${b.round}/3` +
    (b.final ? ' · final lap' : '') +
    `<br>🗑 ${b.discard_count}</div>`;
  return html + '</div></div>';
}

// One region space: the stack fanned so understory strips and
// stored energy stay visible, top plant full-size.
function rfSpace(b, p, space, interactive, pi) {
  const stack = (p.region || [])[space] || [];
  const placeId = 'space_' + space;
  const ghost = interactive && rfCan(b, placeId) ? placeId : '';
  let inner = '';
  stack.forEach((entry, i) => {
    const top = i === stack.length - 1;
    const offset = `top:${i * 16}px;z-index:${i}`;
    if (entry.energy) {
      const payId = `payenergy_${space}_${i}`;
      const act = interactive && rfCan(b, payId) ? payId : '';
      const paid = ((b.ctx || {}).pay_energy || [])
        .some(x => x[0] === space && x[1] === i);
      inner += `<div class="rf-stackcard" style="${offset}">` +
        rfBackCard(act, 'rf-sz-region' + (act ? ' rf-target' : '') +
          (paid ? ' rf-selected' : ''), '🔋')
          .replace('class="rf-card',
            `data-rf-energy="${pi}:${space}:${i}" class="rf-card`) +
        '</div>';
    } else {
      inner += `<div class="rf-stackcard" style="${offset}">` +
        rfPlantCard(b, entry.card, '',
          'rf-sz-region' + (top ? '' : ' rf-understory')) +
        '</div>';
    }
  });
  if (ghost)
    inner += `<div class="rf-ghost rf-clickable" ` +
      `data-rf-act="${ghost}" style="z-index:20" ` +
      `title="Plant here">🌱</div>`;
  if (!stack.length && !ghost)
    inner += '<div class="rf-card rf-sz-region rf-empty"></div>';
  const height = 84 + Math.max(0, stack.length - 1) * 16;
  return `<div class="rf-space" style="height:${height}px">` +
    inner + '</div>';
}

function rfRegion(b, p, interactive, pi) {
  const rows = [[0], [1, 2], [3, 4, 5]];
  const labels = ['⛰️', '🏔️', '🌿'];
  return '<div class="rf-region">' + rows.map((row, r) =>
    `<div class="rf-row"><span class="rf-rowlabel">${labels[r]}</span>` +
    row.map(space => rfSpace(b, p, space, interactive, pi))
      .join('') +
    '</div>').join('') + '</div>';
}

function rfHand(b, p) {
  let html = '<div class="rf-hand">';
  (p.hand || []).forEach(cid => {
    const c = rfCard(b, cid);
    let act = '', cls = 'rf-sz-hand';
    if (rfCanAct(b)) {
      if (b.step === 'choose' && rfCan(b, 'play_' + cid))
        act = 'play_' + cid;
      else if (b.step === 'pay' && rfCan(b, 'payhand_' + cid)) {
        act = 'payhand_' + cid;
        if (((b.ctx || {}).pay_hand || []).includes(cid))
          cls += ' rf-selected';
        if ((b.ctx || {}).cid === cid) cls += ' rf-dim';
      } else if (b.step === 'discard' && rfCan(b, 'discard_' + cid))
        act = 'discard_' + cid;
      else if (b.step === 'place' && (b.ctx || {}).cid === cid)
        cls += ' rf-selected';
    }
    if (act) cls += ' rf-target';
    html += '<div class="rf-handcard">' +
      rfPlantCard(b, cid, act, cls) +
      `<div class="rf-handname">${escapeHtml(c.name || '')}</div></div>`;
  });
  return html + '</div>';
}

function rfPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="rf-player${actor ? ' rf-current' : ''}"` +
    ` data-rf-player="${i}">`;
  const bd = p.breakdown || {};
  html += '<div class="rf-phead"><b>' +
    `${actor ? '▶️ ' : ''}${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="rf-pill" title="plants ${bd.plants} + scoring ` +
    `${bd.scoring} + energy ${bd.energy} + visitors ` +
    `${bd.visitors} + elevation ${bd.elevation} + hand ` +
    `${bd.hand}">⭐ ${p.score}</span>` +
    `<span class="rf-pill">✋ ${p.hand_count}</span></div>`;
  if (b.phase === 'lobby') return html + '</div>';
  const interactive = me && rfCanAct(b) &&
    ['place', 'pay'].includes(b.step);
  html += rfRegion(b, p, interactive, i);
  if ((p.visitors || []).length)
    html += '<div class="rf-visitors">' +
      p.visitors.map(vid => rfVisitorCard(b, vid, 'rf-sz-visitor'))
        .join('') + '</div>';
  if (me && (p.hand || []).length) html += rfHand(b, p);
  return html + '</div>';
}

function rfHint(b) {
  if (!rfCanAct(b)) return '';
  const ctx = b.ctx || {};
  const name = ctx.cid !== undefined
    ? (rfCard(b, ctx.cid).name || '') : '';
  switch (b.step) {
    case 'choose':
      return 'Gather 2 (tap the deck or nursery) or play a ' +
        'plant (tap a hand card).';
    case 'gather':
      return `Gather ${ctx.left || 0} more — tap the deck or ` +
        'a nursery plant, or Done.';
    case 'solo_discard':
      return 'Solo: discard a nursery plant (tap it) or the ' +
        'top of the deck.';
    case 'place':
      return `Tap the 🌱 space where ${name} grows.`;
    case 'pay': {
      const paid = (ctx.pay_hand || []).length +
        (ctx.pay_energy || []).length;
      return `Pay ${ctx.due - paid} more for ${name} — tap ` +
        'hand cards or 🔋 stored energy, then Plant it.';
    }
    case 'discard':
      return 'Discard down to 7 cards — tap a hand card.';
    default:
      return '';
  }
}

// Nursery/hand->region flights: gathered plants fly nursery->
// hand (deck->hand from the deck back), planted plants fly
// hand->region space (NPC hand unrendered: from their seat),
// visitors fly goals->player, nursery refills fly from the
// deck, stored energy pops.  Diff prev vs new board.
function rfZones(b) {
  const z = {};
  (b.nursery || []).forEach(cid => {
    if (cid !== null && cid !== undefined) z[cid] = 'nursery';
  });
  (b.players || []).forEach((p, i) => {
    (p.hand || []).forEach(cid => { z[cid] = 'hand:' + i; });
    (p.region || []).forEach(stack =>
      (stack || []).forEach(e => {
        if (e.card !== undefined) z[e.card] = 'region:' + i;
      }));
  });
  return z;
}
function rfFlights(b, snaps, deckSnap, seats) {
  const prev = RF_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const before = rfZones(prev), after = rfZones(b);
  Object.entries(after).forEach(([cid, zone]) => {
    const was = before[cid];
    if (was === zone) return;
    const i = zone.split(':')[1];
    const dest = document.querySelector(
      zone === 'nursery' ? `.rf-nursery [data-rf-cid="${cid}"]`
      : zone.startsWith('hand:')
        ? `[data-rf-player="${i}"] .rf-hand [data-rf-cid="${cid}"]`
      : `[data-rf-player="${i}"] .rf-region [data-rf-cid="${cid}"]`);
    if (!dest) return;
    let snap = snaps[cid];
    if (was === undefined) snap = deckSnap || snap;
    if (!snap && zone.startsWith('region:') && seats[i])
      snap = {rect: seats[i].rect, html: dest.outerHTML};
    if (!FX.flyTo(dest, snap)) dest.classList.add('rf-pop');
  });
  (b.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    const oldV = new Set(q.visitors || []);
    (p.visitors || []).filter(v => !oldV.has(v)).forEach(vid => {
      FX.flyTo(document.querySelector(
        `[data-rf-player="${i}"] [data-rf-vid="${vid}"]`),
        snaps['v:' + vid]);
    });
    // Stored energy newly tucked under a plant pops in.
    (p.region || []).forEach((stack, space) => {
      const oldStack = (q.region || [])[space] || [];
      (stack || []).forEach((e, idx) => {
        if (e.energy && !(oldStack[idx] || {}).energy) {
          const el = document.querySelector(
            `[data-rf-energy="${i}:${space}:${idx}"]`);
          if (el) el.classList.add('rf-pop');
        }
      });
    });
  });
}

function rfRender() {
  const b = RF_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + RF_.replaying;
  if (sig === RF_.sig) return;
  RF_.sig = sig;
  Object.assign(RF_.snapMem, FX.snap('[data-rf-cid]', 'data-rf-cid'));
  Object.entries(FX.snap('.rf-goals [data-rf-vid]', 'data-rf-vid'))
    .forEach(([k, v]) => { RF_.snapMem['v:' + k] = v; });
  const flightSnaps = RF_.snapMem;
  const deckEl = document.querySelector('.rf-deck');
  const deckSnap = deckEl ? FX.snapEl(deckEl) : null;
  const flightSeats = FX.snap('[data-rf-player]', 'data-rf-player');
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🌳 Reforest' +
    (RF_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (rfCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('rfTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="rf-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ') ||
          'The forest') + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="rf-end-line">${escapeHtml(pl.name)}: ` +
          `⭐ ${pl.score}</div>`).join('') +
        (b.solo_target ? `<div class="rf-end-line">Solo ` +
          `target: ${b.solo_target}</div>` : '') +
        '</div>'
      : '';
  document.getElementById('rfMain').innerHTML = rfBoard(b);
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('rfPlayers').innerHTML =
    order.map(i => rfPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 4) + ' players, 1-4).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (RF_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!rfCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else {
    html = '<p class="rf-hint">' + escapeHtml(rfHint(b)) + '</p>';
    // Board taps cover gather/play/place/pay/discard; only
    // done/confirm/cancel remain as buttons (<=3).
    ['done_gather', 'confirm_pay', 'cancel',
     'solo_discard_deck'].forEach(id => {
      const opt = (b.pending_options || []).find(o => o.id === id);
      if (opt)
        html += `<button class="rf-actbtn" data-rf-act="${id}"` +
          (opt.enabled === false ? ' disabled' : '') + '>' +
          escapeHtml(opt.label) + '</button>';
    });
  }
  document.getElementById('rfActions').innerHTML = html;
  const log = document.getElementById('rfLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('rfJoin'); else hide('rfJoin');
  if (lobby && b.is_player) show('rfNpc'); else hide('rfNpc');
  if (lobby && b.is_player) show('rfStart'); else hide('rfStart');
  if (b.phase === 'game_end' && !RF_.replaying) show('rfRematch');
  else hide('rfRematch');
  show('rfHowTo');
  show('rfRulebook');
  rfFlights(b, flightSnaps, deckSnap, flightSeats);
  RF_.prevBoard = b;
}

async function rfMove(action, extra) {
  if (RF_.pending || RF_.replaying) return;
  RF_.pending = true;
  const body = Object.assign({chat_id: RF_.chat_id, action: action,
    init_data: RF_.init}, extra || {});
  let r;
  try {
    r = await rfApi('/api/reforest/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { RF_.pending = false; rfLog('⛔ move failed'); return; }
  RF_.pending = false;
  if (r.error) rfLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    rfReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { RF_.board = r.game || r.board; rfRender(); }
  else rfRefresh();
}
async function rfGatherDeck() {
  await rfMove('act', {choice: 'gather'});
  if (RF_.board && RF_.board.step === 'gather')
    await rfMove('act', {choice: 'draw_deck'});
}
async function rfGatherNursery(slot) {
  await rfMove('act', {choice: 'gather'});
  if (RF_.board && RF_.board.step === 'gather')
    await rfMove('act', {choice: 'draw_nursery_' + slot});
}
function rfReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { RF_.board = b; },
    render: rfRender,
    maxTotalMs: RF_REPLAY_MAX_MS,
    onStart: () => { RF_.replaying = true; },
    onDone: () => { RF_.replaying = false; }});
}
async function rfRefresh() {
  if (!RF_.chat_id || RF_.replaying) return; // poll must not stomp a replay
  const q = '?chat_id=' + encodeURIComponent(RF_.chat_id) +
    '&init_data=' + encodeURIComponent(RF_.init);
  let r;
  try { r = await rfApi('/api/reforest/game' + q); }
  catch (e) { rfLoadError(); return; }
  if (r.game) {
    RF_.board = r.game;
    try { rfRender(); } catch (e) { rfLoadError(); }
  } else rfLoadError();
}
function rfSchedule() {
  if (RF_.retry) clearTimeout(RF_.retry);
  RF_.retry = setTimeout(rfLoad, window.retryMs(RF_));
}
// Never-blank loader (Solstis FB-0355 pattern): any load failure
// shows a message and retries, instead of an empty Mini App.
function rfLoadError() {
  if (!RF_.board) {
    document.getElementById('rfTurn').textContent =
      '🌳 Reforest — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  rfSchedule();
}
async function rfSelect(chat_id) {
  if (!chat_id) return;
  RF_.chat_id = chat_id;
  if (RF_.timer) clearInterval(RF_.timer);
  RF_.timer = setInterval(rfRefresh, 3000);
  await rfRefresh();
}
async function rfLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('reforest') &&
      document.getElementById('reforest').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away -- a slow or
  // hanging first request must not leave a blank panel.
  document.getElementById('reforest').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'reforest'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('rfTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  RF_.init = tg.init;
  if (!RF_.board) {
    document.getElementById('rfTurn').textContent =
      '🌳 Reforest — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = rfChatId(tg.start) || rfChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || rfChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct game/create lookup for this chat.
  let mine = [];
  try {
    const r = await rfApi('/api/reforest/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await rfSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await rfApi('/api/reforest/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await rfSelect(pref);
      else {
        const cr = await rfApi('/api/reforest/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await rfSelect(cr.game.chat_id || pref);
        else rfLoadError();
      }
    } else document.getElementById('rfTurn').textContent =
      'Send /reforest in a chat to start.';
  } catch (e) { rfLoadError(); }
}
function rfOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function rfWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('rfJoin', () => rfMove('join'));
  on('rfNpc', () => rfMove('join_npc'));
  on('rfStart', () => rfMove('start'));
  on('rfRematch', () => rfMove('rematch'));
  on('rfHowTo', () => rfOpen(RF_HOW_TO_PLAY_URL));
  on('rfRulebook', () => rfOpen(RF_RULEBOOK_URL));
  ['rfMain', 'rfPlayers', 'rfActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-rf-act]');
      if (!target || target.disabled) return;
      if (target.dataset.rfAct === 'rf_gather_deck') rfGatherDeck();
      else if (target.dataset.rfAct.startsWith('rf_gather_nursery_'))
        rfGatherNursery(target.dataset.rfAct.slice(18));
      else rfMove('act', {choice: target.dataset.rfAct});
    });
  });
}
rfWire();
rfLoad();
