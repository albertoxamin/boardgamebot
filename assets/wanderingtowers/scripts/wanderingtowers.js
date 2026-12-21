// Wandering Towers Mini App (FB-0312 + FB-0321).  Prefix wt
// (verified unique across assets/*/scripts/*.js).  Board is the
// UI: tap a hand card, then tap the wizard/tower on the board
// (ghost ring shows where it lands); tap a spell disc to cast.
// Buttons only for side/reroll/skip/cancel/push/end-turn.
// Art: BGA release 260130-2046 (sources/wanderingtowers/bga/):
// moves1 10 cells (card ids 1-10), moves2 13 cells (ids 11-23),
// towers 3 cells (Ravenskeep / raven / normal), spells 8 cells
// (0 = back, 1-7 = spells), wizards/potions 6 colour cells
// (green orange purple red blue yellow), die 6 cells; board = 4 BGA landscape
// tiles assembled per BGA CSS transforms.
const WT_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false};
const WT_REPLAY_MAX_MS = 9000;
const WT_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/wanderingtowers/rulebook.pdf';
const WT_HOW_TO_URL = 'https://www.youtube.com/watch?v=4sy4BIMQkok';
const WT_FILES = {
  moves1: '/assets/wanderingtowers/images/wanderingtowers-moves1.webp',
  moves2: '/assets/wanderingtowers/images/wanderingtowers-moves2.webp',
  cardback: '/assets/wanderingtowers/images/wanderingtowers-cardback.webp',
  towers: '/assets/wanderingtowers/images/wanderingtowers-towers.webp',
  spells: '/assets/wanderingtowers/images/wanderingtowers-spells.webp',
  wizards: '/assets/wanderingtowers/images/wanderingtowers-wizards.webp',
  'potions-full': '/assets/wanderingtowers/images/wanderingtowers-potions-full.webp',
  'potions-empty': '/assets/wanderingtowers/images/wanderingtowers-potions-empty.webp',
  die: '/assets/wanderingtowers/images/wanderingtowers-die.webp',
  shield: '/assets/wanderingtowers/images/wanderingtowers-shield.webp',
  board: '/assets/wanderingtowers/images/wanderingtowers-board.webp',
};
// Space positions (% of board), from BGA CSS space 1-16 coords
// (spaceWidth units / 5.87), clockwise from the top-left corner.
// Our space 0 (Ravenskeep start) sits at BGA space 1's position.
const WT_POS = [
  [11.9, 11.9], [23.9, 0], [40.9, 0], [58.8, 0],
  [70.7, 11.9], [83.0, 23.9], [83.0, 41.2], [83.0, 58.8],
  [70.7, 70.7], [58.8, 82.6], [40.9, 82.6], [23.9, 82.6],
  [11.9, 70.7], [-0.9, 58.8], [-0.9, 41.8], [-0.9, 24.7],
];

function wtLog(s) {
  const e = document.getElementById('wtLog');
  if (e) e.textContent += s + '\n';
}
function wtApi(path, opts) { return fetch(path, opts).then(r => r.json()); }
function wtChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('wanderingtowers')) s = s.slice('wanderingtowers'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function wtOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function wtCanAct(b) {
  if (WT_.replaying) return false;
  if (b.can_act !== undefined) return !!b.can_act;
  return b.phase === 'play' && b.actor !== null && b.actor === b.me;
}
function wtCan(b, id) { return !!(wtCanAct(b) && wtOption(b, id)); }
// Sprite strip style: cell of cols, single row.
function wtStrip(file, cell, cols) {
  return `background-image:url(${WT_FILES[file]});` +
    `background-size:${cols * 100}% 100%;` +
    `background-position:${cols > 1 ? (cell / (cols - 1) * 100).toFixed(2) : 0}% 0`;
}
function wtCardStyle(cid) {
  return cid <= 10 ? wtStrip('moves1', cid - 1, 10)
                   : wtStrip('moves2', cid - 11, 13);
}
function wtActAttr(act) {
  return act ? ` wt-clickable" data-wt-act="${escapeHtml(act)}` : '';
}
// Destination space for the current selection, for ghost rings.
function wtDest(b, fromSpace) {
  const ctx = b.ctx || {};
  let dist = null;
  if (b.step === 'target') dist = ctx.value;
  else if (b.step === 'push_target') dist = 1;
  else if (b.step === 'spell_target') {
    if (ctx.spell === 1 || ctx.spell === 3) dist = ctx.spell === 1 ? 1 : 2;
    if (ctx.spell === 2 || ctx.spell === 4) dist = ctx.spell === 2 ? -1 : -2;
  }
  if (dist === null || dist === undefined) return null;
  return ((fromSpace + dist) % 16 + 16) % 16;
}
function wtGhosts(b) {
  // {space: true} destinations of every legal board target.
  const out = {};
  (b.pending_options || []).forEach(o => {
    let from = null;
    if (o.id.startsWith('wiz')) {
      const wid = parseInt(o.id.slice(3), 10);
      (b.spaces || []).forEach(sp => {
        if ((sp.wizards || []).some(w => w.id === wid)) from = sp.space;
      });
    } else if (o.id.startsWith('tower')) {
      from = parseInt(o.id.slice(5).split('_')[0], 10);
    }
    if (from !== null) {
      const dest = wtDest(b, from);
      if (dest !== null) out[dest] = true;
    }
  });
  return out;
}

function wtSpace(b, sp, ghosts) {
  const [x, y] = WT_POS[sp.space];
  let html = `<div class="wt-space" style="left:${x}%;top:${y}%">`;
  if (sp.raven_space)
    html += `<div class="wt-shield" style="${wtStrip('shield', 0, 1)}" ` +
      'title="Raven space"></div>';
  if (sp.ghost_lights)
    html += `<div class="wt-lights">${'🔵'.repeat(sp.ghost_lights)}</div>`;
  // Tower stack, bottom tier first, each disc offset up a touch
  // so every tier stays tappable when it is a legal target.
  const tiers = (sp.towers || []).slice();
  tiers.forEach(t => {
    const id = `tower${sp.space}_${t.tier}`;
    const act = wtCan(b, id) ? id : '';
    html += `<div class="wt-tower${act ? ' wt-target' : ''}${wtActAttr(act)}" ` +
      `style="${wtStrip('towers', t.raven ? 1 : 2, 3)};` +
      `bottom:${t.tier * 9}%" ` +
      `title="${t.raven ? 'Raven tower' : 'Tower'} — space ${sp.space + 1}` +
      `${tiers.length > 1 ? `, tier ${t.tier + 1}` : ''}"></div>`;
  });
  if (sp.ravenskeep)
    html += `<div class="wt-tower wt-keep" ` +
      `style="${wtStrip('towers', 0, 3)};bottom:${tiers.length * 9}%" ` +
      `title="Ravenskeep — space ${sp.space + 1}"></div>`;
  if ((sp.wizards || []).length) {
    html += '<div class="wt-wizards">' + sp.wizards.map(w => {
      const id = 'wiz' + w.id;
      const act = wtCan(b, id) ? id : '';
      const owner = (b.players || [])[w.player] || {};
      return `<div class="wt-wizard${act ? ' wt-target' : ''}${wtActAttr(act)}" ` +
        `style="${wtStrip('wizards', w.colour, 6)}" ` +
        `title="${escapeHtml(owner.name || '')}'s wizard — space ${sp.space + 1}"></div>`;
    }).join('') + '</div>';
  }
  if (sp.hidden_count)
    html += `<div class="wt-hidden" title="Imprisoned wizards under ` +
      `the tower (identities are memory!)">🔒${sp.hidden_count}</div>`;
  if (ghosts[sp.space])
    html += '<div class="wt-ghost" title="Lands here"></div>';
  html += `<div class="wt-spacenum">${sp.space + 1}</div></div>`;
  return html;
}

function wtCentre(b) {
  let html = '<div class="wt-centre">';
  html += '<div class="wt-spells">' + (b.spells || []).map(sp => {
    const id = 'spell' + sp.id;
    const act = wtCan(b, id) ? id : '';
    return `<div class="wt-spell${act ? ' wt-target' : ''}${wtActAttr(act)}" ` +
      `style="${wtStrip('spells', sp.id, 8)}" ` +
      `title="${escapeHtml(sp.name)} (${sp.cost}🧪) — ${escapeHtml(sp.text)}">` +
      `<span class="wt-badge">${sp.cost}🧪</span></div>`;
  }).join('') + '</div>';
  html += '<div class="wt-piles">';
  html += `<div class="wt-card wt-card-sm" style="${wtStrip('cardback', 0, 1)}" ` +
    `title="Movement deck"><span class="wt-badge">${b.deck_count}</span></div>`;
  if (b.discard_top)
    html += `<div class="wt-card wt-card-sm" style="${wtCardStyle(b.discard_top)}" ` +
      'title="Discard pile top"></div>';
  if (b.die)
    html += `<div class="wt-die" style="${wtStrip('die', b.die - 1, 6)}" ` +
      `title="Die: ${b.die}"></div>`;
  html += '</div>';
  if (b.final_round && b.phase === 'play')
    html += '<div class="wt-final">🏁 Final round!</div>';
  return html + '</div>';
}

function wtBoard(b) {
  if (b.phase === 'lobby') return '';
  const ghosts = wtCanAct(b) ? wtGhosts(b) : {};
  let html = '<div class="wt-board">';
  html += wtCentre(b);
  html += (b.spaces || []).map(sp => wtSpace(b, sp, ghosts)).join('');
  return html + '</div>';
}

function wtHand(b, p) {
  const ctx = b.ctx || {};
  let html = '<div class="wt-hand">';
  (p.hand || []).forEach((cid, i) => {
    const id = 'play' + i;
    const act = wtCan(b, id) ? id : '';
    const sel = ctx.hand_idx === i &&
      ['side', 'target'].includes(b.step);
    html += `<div class="wt-card${act ? ' wt-target' : ''}` +
      `${sel ? ' wt-selected' : ''}${wtActAttr(act)}" ` +
      `style="${wtCardStyle(cid)}" ` +
      `title="${escapeHtml(((b.cards || {})[String(cid)] || {}).label || '')}">` +
      '</div>';
  });
  return html + '</div>';
}

function wtPlayer(b, p, i) {
  const me = i === b.me && b.is_player !== false;
  const actor = b.phase === 'play' && i === b.actor;
  let html = `<div class="wt-player${actor ? ' wt-current' : ''}">`;
  html += '<div class="wt-phead">' +
    `<span class="wt-wizard wt-wizard-sm" ` +
    `style="${wtStrip('wizards', p.colour, 6)}"></span><b>` +
    `${actor ? '▶️ ' : ''}${escapeHtml(p.name)}` +
    `${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="wt-pill">🐦‍⬛ ${p.in_keep}/${p.wizard_total}</span>` +
    `<span class="wt-pill">🧪 ${p.flasks_full} full · ` +
    `${p.flasks_empty} empty</span>` +
    `<span class="wt-pill">🃏 ${p.hand_count}</span></div>`;
  // Potion bottles: full then empty, in the player's colour.
  if (b.phase !== 'lobby') {
    html += '<div class="wt-flasks">';
    for (let k = 0; k < p.flasks_full; k++)
      html += `<span class="wt-flask" style="${wtStrip('potions-full', p.colour, 6)}"></span>`;
    for (let k = 0; k < p.flasks_empty; k++)
      html += `<span class="wt-flask" style="${wtStrip('potions-empty', p.colour, 6)}"></span>`;
    html += '</div>';
  }
  if (me && (p.hand || []).length) html += wtHand(b, p);
  return html + '</div>';
}

function wtHint(b) {
  if (!wtCanAct(b)) return '';
  const ctx = b.ctx || {};
  switch (b.step) {
    case 'play':
      return `Play movement card ${b.cards_played + 1} of 2 — tap a ` +
        'card in your hand' +
        (b.spell_cast ? '.' : ', or tap a spell disc to cast it.');
    case 'side':
      return 'Move a wizard or a tower with this card?';
    case 'target':
      return ctx.side === 'wizard'
        ? `Tap one of your wizards to move it ${ctx.value} space(s) ` +
          'clockwise (ring = where it lands).'
        : `Tap a tower to move it ${ctx.value} space(s) clockwise ` +
          '(ring = where it lands; landing on wizards imprisons ' +
          'them and fills a bottle).';
    case 'push_target':
      return 'Tap a tower to push it 1 space (your hand is discarded).';
    case 'spell_target':
      if (ctx.spell === 5) return 'Nudge Ravenskeep which way?';
      if (ctx.spell === 6) return 'Swap a Tower: tap the first top tower.';
      if (ctx.spell === 7)
        return 'Free a Wizard: tap the tower yours is hiding under ' +
          '(from memory — wrong tower wastes the spell!).';
      return 'Tap the spell target on the board.';
    case 'spell_swap2':
      return 'Swap a Tower: tap the second top tower.';
    case 'spell_or_end':
      return b.spell_cast ? 'End your turn.'
        : 'You may still cast a spell (tap its disc), then end your turn.';
    default:
      return '';
  }
}

function wtRender() {
  const b = WT_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + WT_.replaying;
  if (sig === WT_.sig) return;
  WT_.sig = sig;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🏰 Wandering Towers' +
    (WT_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (wtCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('wtTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="wt-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map(pl =>
          `<div class="wt-end-line">${escapeHtml(pl.name)}: ` +
          `🐦‍⬛ ${pl.in_keep}/${pl.wizard_total} · ` +
          `🧪 ${pl.flasks_full} full / ${pl.flasks_empty} empty</div>`
        ).join('') + '</div>'
      : '';
  document.getElementById('wtMain').innerHTML = wtBoard(b);
  // Viewer's seat first so their hand needs no scrolling.
  const order = (b.players || []).map((p, i) => i)
    .sort((x, y) => (x === b.me ? -1 : y === b.me ? 1 : x - y));
  document.getElementById('wtPlayers').innerHTML =
    order.map(i => wtPlayer(b, b.players[i], i)).join('');
  let html = '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 6) + ' players, 2-6).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (WT_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) +
      ' is playing… tap to skip</p>';
  } else if (b.is_player === false) {
    html = '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  } else if (!wtCanAct(b)) {
    html = '<p>Waiting for the active player. ' +
      'Remember where your imprisoned wizards are! 🔒</p>';
  } else {
    html = '<p class="wt-hint">' + escapeHtml(wtHint(b)) + '</p>';
    // Board taps cover cards/wizards/towers/spells; the rest
    // (side, reroll, skip, cancel, push, direction, end turn)
    // are buttons — never more than a handful.
    const boardPrefixes = ['play', 'wiz', 'tower', 'spell'];
    (b.pending_options || [])
      .filter(o => !boardPrefixes.some(pre => o.id.startsWith(pre)))
      .forEach(o => {
        html += `<button class="wt-actbtn" data-wt-act="${o.id}"` +
          (o.enabled === false ? ' disabled' : '') + '>' +
          escapeHtml(o.label) + '</button>';
      });
  }
  document.getElementById('wtActions').innerHTML = html;
  const log = document.getElementById('wtLog');
  if (log) log.innerHTML = (b.log || b.events || [])
    .map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('wtJoin'); else hide('wtJoin');
  if (lobby && b.is_player) show('wtNpc'); else hide('wtNpc');
  if (lobby && b.is_player) show('wtStart'); else hide('wtStart');
  if (b.phase === 'game_end' && !WT_.replaying) show('wtRematch');
  else hide('wtRematch');
  show('wtHowTo');
  show('wtRulebook');
}

async function wtMove(action, extra) {
  if (WT_.pending || WT_.replaying) return;
  WT_.pending = true;
  const body = Object.assign({chat_id: WT_.chat_id, action: action,
    init_data: WT_.init}, extra || {});
  let r;
  try {
    r = await wtApi('/api/wanderingtowers/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { WT_.pending = false; wtLog('⛔ move failed'); return; }
  WT_.pending = false;
  if (r.error) wtLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    wtReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { WT_.board = r.game || r.board; wtRender(); }
  else wtRefresh();
}
function wtReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { WT_.board = b; },
    render: wtRender,
    maxTotalMs: WT_REPLAY_MAX_MS,
    onStart: () => { WT_.replaying = true; },
    onDone: () => { WT_.replaying = false; }});
}
async function wtRefresh() {
  if (!WT_.chat_id || WT_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(WT_.chat_id) +
    '&init_data=' + encodeURIComponent(WT_.init);
  let r;
  try { r = await wtApi('/api/wanderingtowers/game' + q); }
  catch (e) { wtSchedule(); return; }
  if (r.game) { WT_.board = r.game; wtRender(); }
  else wtSchedule();
}
function wtSchedule() {
  if (WT_.retry) clearTimeout(WT_.retry);
  WT_.retry = setTimeout(wtLoad, 5000);
}
async function wtSelect(chat_id) {
  if (!chat_id) return;
  WT_.chat_id = chat_id;
  if (WT_.timer) clearInterval(WT_.timer);
  WT_.timer = setInterval(wtRefresh, 3000);
  await wtRefresh();
}
async function wtLoad() {
  const tg = tgInit();
  if (!tg.id) {
    document.getElementById('wtTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('wanderingtowers') &&
      document.getElementById('wanderingtowers').classList.contains('hidden'))
    return;
  WT_.init = tg.init;
  const qp = new URLSearchParams(location.search);
  const pref = wtChatId(tg.start) || wtChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || wtChatId(tg.chat_instance);
  let r;
  try {
    r = await wtApi('/api/wanderingtowers/mygames?init_data=' +
      encodeURIComponent(tg.init));
  } catch (e) { wtSchedule(); return; }
  const mine = r.games || [];
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  if (pick) await wtSelect(pick.chat_id || pref);
  else if (pref) {
    // Spectate first: only create when no game exists there.
    const spec = await wtApi('/api/wanderingtowers/game?chat_id=' +
      encodeURIComponent(pref) + '&init_data=' +
      encodeURIComponent(tg.init));
    if (spec.ok) await wtSelect(pref);
    else {
      const cr = await wtApi('/api/wanderingtowers/create', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await wtSelect(cr.game.chat_id || pref);
      else wtLog('⛔ ' + (cr.error || 'create failed'));
    }
  } else document.getElementById('wtTurn').textContent =
    'Send /wanderingtowers in a chat to start.';
}
function wtOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function wtWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('wtJoin', () => wtMove('join'));
  on('wtNpc', () => wtMove('join_npc'));
  on('wtStart', () => wtMove('start'));
  on('wtRematch', () => wtMove('rematch'));
  on('wtHowTo', () => wtOpen(WT_HOW_TO_URL));
  on('wtRulebook', () => wtOpen(WT_RULEBOOK_URL));
  ['wtMain', 'wtPlayers', 'wtActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-wt-act]');
      if (target && !target.disabled)
        wtMove('act', {choice: target.dataset.wtAct});
    });
  });
}
wtWire();
wtLoad();
