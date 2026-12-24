// Harmonies Mini App (FB-0328/0329). Prefix hm (checked unused).
// Board is the UI: tap a Central space to take its 3 tokens, tap a
// hand token then a highlighted hex to place it, tap a face-up
// Animal/Whisper card or Sanctuary to take it, tap your card then a
// highlighted hex to settle its cube. Only End turn / Discard /
// final-Sanctuary-cube are buttons. Styles are injected here so the
// shared page only needs the panel div + this script (see
// INTEGRATION-harmonies.md).
const HM_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  selColour: null, selCard: null, prevBoard: null,
  centralMem: {}};
const HM_REPLAY_MAX_MS = 9000;
// FB-0328/0329: tutorials Annalisa linked for the 🎥 buttons.
const HM_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=9KnVmcKEg7I';
const HM_HOW_TO_CRESCENDO_URL =
  'https://www.youtube.com/watch?v=7pVYzpq6Wh0';
const HM_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/harmonies/rulebook.pdf';
const HM_BOARD_IMG = {
  A: '/assets/harmonies/images/harmonies-board-a.webp',
  B: '/assets/harmonies/images/harmonies-board-b.webp',
  C: '/assets/harmonies/images/harmonies-board-c.webp',
  D: '/assets/harmonies/images/harmonies-board-d.webp'};
// Token sprite rows top-to-bottom (harmonies-tokens.webp, 131x756).
const HM_TOKEN_ROW = {blue: 0, brown: 1, green: 2, gray: 3,
  red: 4, yellow: 5};
const HM_EMOJI = {blue: '🔵', gray: '⚪', brown: '🟤', green: '🟢',
  yellow: '🟡', red: '🔴'};

function hmStyles() {
  if (document.getElementById('hmStyles')) return;
  const st = document.createElement('style');
  st.id = 'hmStyles';
  st.textContent = `
.hmboard{background:linear-gradient(rgba(238,246,222,.94),rgba(238,246,222,.94)),url(/assets/harmonies/images/harmonies-background.webp);background-size:cover;border:1px solid #6d8f4e;border-radius:12px;padding:10px;display:flex;flex-direction:column;gap:8px;color:#2c3d1e}
.hmturn:empty{display:none}
.hm-end{background:#fff8dc;border:2px solid #d9a441;border-radius:10px;padding:8px;text-align:center}
.hm-row{display:flex;gap:6px;flex-wrap:wrap;align-items:flex-start}
.hm-label{font-size:12px;font-weight:700;opacity:.75;width:100%}
.hm-central{display:flex;gap:6px;flex-wrap:wrap}
.hm-space{background:rgba(255,255,255,.65);border:2px solid #b7c99a;border-radius:12px;padding:5px;display:flex;gap:2px;min-width:64px;justify-content:center}
.hm-space.hm-target{border-color:#3f7d2c;box-shadow:0 0 0 2px #9ed07e;cursor:pointer}
.hm-space.hm-taken{opacity:.35}
.hm-token{width:34px;height:34px;border-radius:50%;background-image:url(/assets/harmonies/images/harmonies-tokens.webp);background-size:100% 600%;background-repeat:no-repeat;flex:none}
.hm-hand .hm-token{width:46px;height:46px;cursor:pointer}
.hm-hand .hm-token.hm-sel{outline:3px solid #3f7d2c;outline-offset:1px}
.hm-card{width:74px;aspect-ratio:300/516;border-radius:8px;background-image:url(/assets/harmonies/images/harmonies-cards.webp);background-size:1000% 700%;background-repeat:no-repeat;position:relative;flex:none;box-shadow:0 1px 4px rgba(0,0,0,.35)}
.hm-card.hm-sm{width:52px}
.hm-card.hm-target,.hm-sanc.hm-target{outline:3px solid #3f7d2c;cursor:pointer}
.hm-card.hm-sel{outline:3px solid #d9a441}
.hm-card.hm-done{filter:grayscale(.55);opacity:.75}
.hm-badge{position:absolute;right:-4px;top:-6px;background:#2c3d1e;color:#fff;border-radius:999px;font-size:11px;padding:1px 6px;font-weight:700}
.hm-swap{position:absolute;left:-4px;top:-6px;background:#fff;border:1px solid #6d8f4e;border-radius:999px;font-size:11px;padding:1px 5px;cursor:pointer}
.hm-sanc{width:74px;aspect-ratio:300/516;border-radius:8px;background-image:url(/assets/harmonies/images/harmonies-sanctuaries.webp);background-size:1000% 200%;background-repeat:no-repeat;position:relative;flex:none;box-shadow:0 1px 4px rgba(0,0,0,.35)}
.hm-player{background:rgba(255,255,255,.55);border:1px solid #b7c99a;border-radius:12px;padding:8px}
.hm-player.hm-current{border-color:#3f7d2c;box-shadow:0 0 0 2px #9ed07e}
.hm-phead{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.hm-pill{background:#eef6de;border:1px solid #b7c99a;border-radius:999px;font-size:12px;padding:1px 8px}
.hm-break{font-size:12px;opacity:.85}
.hm-hexwrap{position:relative;width:100%;max-width:430px;margin:4px auto;background-size:100% 100%;border-radius:10px}
.hm-hexwrap.hm-mini{max-width:215px}
.hm-hex{position:absolute;clip-path:polygon(25% 0,75% 0,100% 50%,75% 100%,25% 100%,0 50%);background:rgba(250,244,220,.82)}
.hm-hex.hm-dry{background:rgba(226,199,160,.9)}
.hm-hex.hm-legal{background:rgba(158,208,126,.95);cursor:pointer}
.hm-hex.hm-cube-target{background:rgba(255,214,120,.97);cursor:pointer}
.hm-hex .hm-stack{position:absolute;inset:0}
.hm-hex .hm-token{position:absolute;left:16%;width:68%;height:68%}
.hm-hex .hm-cube{position:absolute;right:6%;top:2%;font-size:15px;filter:drop-shadow(0 1px 1px rgba(0,0,0,.5))}
.hm-hexwrap.hm-mini .hm-cube{font-size:10px}
.hm-others{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.hm-actbtn{display:block;width:100%;margin:4px 0;padding:10px;border-radius:10px;border:1px solid #3f7d2c;background:#dff0c8;font-size:15px;cursor:pointer}
.hm-hint{margin:2px 0}
.hm-lobby-img{width:100%;max-width:430px;border-radius:10px;display:block;margin:auto}`;
  document.head.appendChild(st);
}

function hmLog(s) {
  const e = document.getElementById('hmLog');
  if (e) e.textContent += s + '\n';
}
function hmApi(path, opts) { return window.apiJson(path, opts); }
function hmChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('harmonies')) s = s.slice('harmonies'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function hmOption(b, id) {
  return (b.pending_options || []).find(
    o => o.id === id && o.enabled !== false);
}
function hmCanAct(b) { return !!(b.can_act && !HM_.replaying); }
function hmCan(b, id) { return !!(hmCanAct(b) && hmOption(b, id)); }
function hmToken(colour, cls, act) {
  const row = HM_TOKEN_ROW[colour] || 0;
  return `<span class="hm-token ${cls || ''}" title="${colour}" ` +
    `data-hm-token="${colour}" ` +
    (act ? `data-hm-colour="${colour}" ` : '') +
    `style="background-position:0 ${(row / 5 * 100).toFixed(1)}%"></span>`;
}
// BGA card sheet: 10 per row, index = id - 1 (animalCards.jpg).
function hmCard(b, cid, cls, act, badge, extra) {
  const idx = cid - 1, col = idx % 10, row = Math.floor(idx / 10);
  const data = (b.cards || {})[String(cid)] || {};
  return `<div class="hm-card ${cls || ''}" data-hm-cid="${cid}" ` +
    (act ? `data-hm-act="${escapeHtml(act)}" ` : '') +
    `title="${escapeHtml(data.name || ('Card ' + cid))}" ` +
    `style="background-position:${(col / 9 * 100).toFixed(2)}% ` +
    `${(row / 6 * 100).toFixed(2)}%">` +
    (badge ? `<span class="hm-badge">${escapeHtml(badge)}</span>` : '') +
    (extra || '') + '</div>';
}
// Sanctuary sheet: in-progress/completed pairs, index 2*(id-63)+done.
function hmSanc(b, sid, complete, cls, act) {
  const idx = 2 * (sid - 63) + (complete ? 1 : 0);
  const col = idx % 10, row = Math.floor(idx / 10);
  const data = (b.sanctuary_data || {})[String(sid)] || {};
  return `<div class="hm-sanc ${cls || ''}" ` +
    (act ? `data-hm-act="${escapeHtml(act)}" ` : '') +
    `title="${escapeHtml(data.name || 'Sanctuary')}" ` +
    `style="background-position:${(col / 9 * 100).toFixed(2)}% ` +
    `${row * 100}%"></div>`;
}

// Hex board: flat-top axial layout x=.75q, y=.866*(r+q/2), drawn
// over the BGA personal-board art for the side.
function hmHexBoard(b, p, opts) {
  const pIdx = (opts && opts.player) || 0;
  opts = opts || {};
  const cells = b.cells || [];
  if (!cells.length) return '';
  const pos = cells.map(c => ({q: c.q, r: c.r, dry: c.dry,
    x: 0.75 * c.q, y: 0.866 * (c.r + c.q / 2)}));
  const minX = Math.min(...pos.map(c => c.x));
  const minY = Math.min(...pos.map(c => c.y));
  const totW = Math.max(...pos.map(c => c.x)) - minX + 1;
  const totH = Math.max(...pos.map(c => c.y)) - minY + 0.866;
  const legal = opts.legal || {};       // "q,r" -> action id
  const cubeT = opts.cubeTargets || {}; // "q,r" -> action id
  let html = `<div class="hm-hexwrap${opts.mini ? ' hm-mini' : ''}" ` +
    `style="aspect-ratio:${totW.toFixed(3)}/${totH.toFixed(3)};` +
    `background-image:url(${HM_BOARD_IMG[b.side] || HM_BOARD_IMG.A})">`;
  for (const c of pos) {
    const key = c.q + ',' + c.r;
    const stack = (p.board || {})[key] || [];
    const act = cubeT[key] || legal[key] || '';
    const cls = cubeT[key] ? ' hm-cube-target'
      : legal[key] ? ' hm-legal' : c.dry ? ' hm-dry' : '';
    html += `<div class="hm-hex${cls}" ` +
      (act ? `data-hm-act="${escapeHtml(act)}" ` : '') +
      `style="left:${((c.x - minX) / totW * 100).toFixed(2)}%;` +
      `top:${((c.y - minY) / totH * 100).toFixed(2)}%;` +
      `width:${(100 / totW).toFixed(2)}%;` +
      `height:${(0.866 / totH * 100).toFixed(2)}%">` +
      '<span class="hm-stack">' +
      stack.map((colour, i) => {
        const row = HM_TOKEN_ROW[colour] || 0;
        return `<span class="hm-token" data-hm-token="${colour}" ` +
          `data-hm-stack="${pIdx}:${key}:${i}" style="bottom:` +
          `${(i * 17).toFixed(0)}%;background-position:0 ` +
          `${(row / 5 * 100).toFixed(1)}%"></span>`;
      }).join('') + '</span>' +
      ((p.cubes || {})[key] ? '<span class="hm-cube">🧊</span>' : '') +
      ((p.whisper_cubes || {})[key]
        ? '<span class="hm-cube">🤫</span>' : '') +
      '</div>';
  }
  return html + '</div>';
}

function hmBreakdown(p) {
  const x = p.breakdown || {};
  let s = `🌲${x.trees || 0} ⛰️${x.mountains || 0} ` +
    `🌼${x.fields || 0} 🏠${x.buildings || 0} 💧${x.water || 0} ` +
    `🦁${x.animals || 0}`;
  if (x.whispers) s += ` 🤫${x.whispers}`;
  if (x.sanctuaries) s += ` 🏛️${x.sanctuaries}`;
  return s;
}

function hmPlayerCards(b, p, mine) {
  let html = '';
  const cards = (p.cards || []).concat(p.done_cards || []);
  if (cards.length) {
    html += '<div class="hm-row">' + cards.map(entry => {
      const data = (b.cards || {})[String(entry.id)] || {};
      const placed = (data.cubes || 0) - entry.cubes_left;
      const sel = mine && HM_.selCard === entry.id;
      const hasCube = mine && (b.pending_options || []).some(
        o => o.id.startsWith('cube' + entry.id + '_'));
      return `<span data-hm-card="${entry.id}">` +
        hmCard(b, entry.id,
          'hm-sm' + (entry.cubes_left ? '' : ' hm-done') +
          (sel ? ' hm-sel' : hasCube ? ' hm-target' : ''),
          '', `🧊${placed}/${data.cubes || '?'}`) + '</span>';
    }).join('') + '</div>';
  }
  if ((p.sanctuaries || []).length) {
    html += '<div class="hm-row">' + p.sanctuaries.map(entry =>
      hmSanc(b, entry.id, entry.complete, '')).join('') + '</div>';
  }
  return html;
}

function hmMain(b) {
  if (b.phase === 'lobby') {
    return `<img class="hm-lobby-img" alt="Harmonies board side ` +
      `${escapeHtml(b.side || 'A')}" ` +
      `src="${HM_BOARD_IMG[b.side] || HM_BOARD_IMG.A}">` +
      `<p class="hm-hint">Board side <b>${escapeHtml(b.side || 'A')}` +
      `</b>${b.pulse ? ' · 💗 Pulse' : ''}` +
      `${b.crescendo ? ' · 🎼 Crescendo' : ''} — ` +
      `${(b.players || []).length}/${b.max_players || 4} players ` +
      `(1-4; solo works too).</p>`;
  }
  if (b.phase === 'game_end') return '';
  let html = '<div class="hm-row"><span class="hm-label">' +
    `Central board · pouch ${b.bag_count}` +
    (b.final_round ? ' · 🏁 final round' : '') + '</span>' +
    '<div class="hm-central">' +
    (b.central || []).map((space, i) => {
      const act = hmCan(b, 'take' + i) ? 'take' + i : '';
      return `<div class="hm-space${act ? ' hm-target' : ''}` +
        `${space.length ? '' : ' hm-taken'}" ` +
        (act ? `data-hm-act="${act}"` : '') + '>' +
        (space.length ? space.map(c => hmToken(c)).join('')
                      : '<span>—</span>') + '</div>';
    }).join('') + '</div></div>';
  const hand = (b.turn || {}).hand || [];
  if (hand.length && hmCanAct(b)) {
    html += '<div class="hm-row hm-hand"><span class="hm-label">' +
      'Your tokens — tap one, then a highlighted hex</span>' +
      hand.map(c => hmToken(c,
        HM_.selColour === c ? 'hm-sel' : '', true)).join('') + '</div>';
  }
  if ((b.display || []).length) {
    html += '<div class="hm-row"><span class="hm-label">' +
      `Animals${b.crescendo ? ' & Whispers' : ''} · deck ` +
      `${b.deck_count}</span>` +
      b.display.map(cid => {
        const act = hmCan(b, 'card' + cid) ? 'card' + cid : '';
        const swap = hmCan(b, 'swap' + cid)
          ? `<button class="hm-swap" data-hm-act="swap${cid}" ` +
            'title="Discard from display (solo)">🔄</button>' : '';
        return hmCard(b, cid, act ? 'hm-target' : '', act, '', swap);
      }).join('') + '</div>';
  }
  if ((b.sanc_display || []).length) {
    html += '<div class="hm-row"><span class="hm-label">' +
      'Sanctuaries</span>' +
      b.sanc_display.map(sid => {
        const act = hmCan(b, 'sanc' + sid) ? 'sanc' + sid : '';
        return hmSanc(b, sid, false, act ? 'hm-target' : '', act);
      }).join('') + '</div>';
  }
  return html;
}

function hmPlayers(b) {
  const players = b.players || [];
  if (!players.length) return '';
  const meIdx = b.is_player ? (b.me || 0) : b.actor;
  // Legal hexes / cube targets for the actor's own board.
  const legal = {}, cubeT = {};
  if (hmCanAct(b) && b.phase === 'play') {
    for (const o of b.pending_options || []) {
      let m = o.id.match(/^place_([a-z]+)_(-?\d+)_(-?\d+)$/);
      if (m && m[1] === HM_.selColour) legal[m[2] + ',' + m[3]] = o.id;
      m = o.id.match(/^cube(\d+)_(-?\d+)_(-?\d+)$/);
      if (m && (HM_.selCard === null ||
                HM_.selCard === parseInt(m[1], 10))) {
        const key = m[2] + ',' + m[3];
        if (HM_.selCard !== null || !(key in cubeT)) cubeT[key] = o.id;
        else cubeT[key] = '';  // ambiguous: select a card first
      }
    }
    for (const k of Object.keys(cubeT)) if (!cubeT[k]) delete cubeT[k];
    // A selected card's cube wins over token placement on its hex.
    if (HM_.selCard !== null)
      for (const k of Object.keys(cubeT)) delete legal[k];
  }
  const render = (p, i, mini) => {
    const actor = b.phase === 'play' && i === b.actor;
    const mine = i === meIdx && b.is_player;
    let html = `<div class="hm-player${actor ? ' hm-current' : ''}" data-hm-player="${i}">` +
      `<div class="hm-phead"><b>${actor ? '▶️ ' : ''}` +
      `${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}` +
      `${mine ? ' (you)' : ''}</b>` +
      `<span class="hm-pill">⭐ ${p.score}</span>` +
      `<span class="hm-pill">🧊 ${p.cubes_placed}</span>` +
      (b.starter === i ? '<span class="hm-pill">🏁</span>' : '') +
      `</div><div class="hm-break">${hmBreakdown(p)} · ` +
      `${p.empty} empty</div>`;
    if (b.phase !== 'lobby')
      html += hmHexBoard(b, p, {mini: mini, player: i,
        legal: actor && i === meIdx ? legal : {},
        cubeTargets: actor && i === meIdx ? cubeT : {}});
    html += hmPlayerCards(b, p, actor && i === meIdx && hmCanAct(b));
    return html + '</div>';
  };
  let html = '';
  if (meIdx !== null && meIdx !== undefined && players[meIdx])
    html += render(players[meIdx], meIdx, false);
  const others = players.map((p, i) => [p, i])
    .filter(([, i]) => i !== meIdx);
  if (others.length)
    html += '<div class="hm-others">' +
      others.map(([p, i]) => render(p, i, true)).join('') + '</div>';
  return html;
}

function hmActions(b) {
  if (b.phase === 'lobby') {
    if (!b.is_player)
      return '<p class="lobby-note">👁 Spectating — join to play</p>';
    return (b.pending_options || []).map(o =>
      `<button class="hm-actbtn" data-hm-act="${escapeHtml(o.id)}">` +
      `${escapeHtml(o.label)}</button>`).join('');
  }
  if (b.phase === 'game_end' || HM_.replaying) return '';
  if (!b.is_player)
    return '<p class="lobby-note">👁 Spectating — view only ' +
      '(join in Telegram to play)</p>';
  if (!hmCanAct(b)) return '<p class="hm-hint">Waiting…</p>';
  const turn = b.turn || {};
  let hint;
  if (turn.taken_space === null || turn.taken_space === undefined)
    hint = 'Tap a Central space to take its 3 tokens' +
      (hmOption(b, 'card' + (b.display || [])[0])
        ? ' — or take a card first.' : '.');
  else if ((turn.hand || []).length)
    hint = 'Place your tokens on the highlighted hexes' +
      ' (cards and cubes can go in between).';
  else
    hint = 'Take a card / settle cubes if you like, then end turn.';
  let html = `<p class="hm-hint">${hint}</p>`;
  for (const o of b.pending_options || []) {
    if (o.id === 'endturn' || o.id.startsWith('discard_') ||
        o.id.startsWith('sanc_cube'))
      html += `<button class="hm-actbtn" data-hm-act="` +
        `${escapeHtml(o.id)}">${escapeHtml(o.label)}</button>`;
  }
  return html;
}

// Pool->board flights: Central space -> hand (take), hand ->
// hex stack (place; NPC placements fly from the remembered
// Central token, else their seat), display card -> player cards.
// Diff prev vs new board; tokens are fungible, so sources are
// per-colour queues captured before the rebuild.
function hmFlights(b, src) {
  const prev = HM_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const take = (queue, colour) => {
    const q = queue[colour] || [];
    return q.length ? q.shift() : null;
  };
  // Placements: stack grew -> top token flies in.
  (b.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    Object.entries(p.board || {}).forEach(([key, stack]) => {
      const before = ((q.board || {})[key] || []).length;
      for (let idx = before; idx < stack.length; idx++) {
        const colour = stack[idx];
        const dest = document.querySelector(
          `[data-hm-stack="${i}:${key}:${idx}"]`);
        if (!dest) continue;
        let snap = take(src.hand, colour) ||
          take(src.central, colour) || HM_.centralMem[colour];
        if (!snap) {
          const seat = src.seats[i];
          if (seat) snap = {rect: seat.rect, html: dest.outerHTML};
        }
        FX.flyTo(dest, snap);
      }
    });
    // Card taken from display.
    const oldCards = new Set(((q.cards || [])
      .concat(q.done_cards || [])).map(e => e.id));
    (p.cards || []).filter(e => !oldCards.has(e.id)).forEach(e => {
      const dest = document.querySelector(
        `[data-hm-player="${i}"] [data-hm-card="${e.id}"] .hm-card`);
      FX.flyTo(dest, src.display[e.id]);
    });
  });
  // Take: hand grew -> tokens fly Central -> hand.
  const prevHand = (prev.turn || {}).hand || [];
  const hand = (b.turn || {}).hand || [];
  if (hand.length > prevHand.length) {
    const counts = {};
    prevHand.forEach(c => { counts[c] = (counts[c] || 0) + 1; });
    const dests = [...document.querySelectorAll(
      '.hm-hand [data-hm-token]')];
    hand.forEach((colour, idx) => {
      if (counts[colour] > 0) { counts[colour]--; return; }
      FX.flyTo(dests[idx], take(src.central, colour));
    });
  }
}
function hmCaptureSrc() {
  const queue = sel => {
    const m = {};
    document.querySelectorAll(sel).forEach(el => {
      const c = el.getAttribute('data-hm-token');
      const snap = FX.snapEl(el);
      if (c && snap) (m[c] = m[c] || []).push(snap);
    });
    return m;
  };
  const central = queue('.hm-central [data-hm-token]');
  Object.entries(central).forEach(([c, q]) => {
    if (q.length) HM_.centralMem[c] = q[0];
  });
  return {central: central,
    hand: queue('.hm-hand [data-hm-token]'),
    display: FX.snap('#hmMain [data-hm-cid]', 'data-hm-cid'),
    seats: FX.snap('[data-hm-player]', 'data-hm-player')};
}

function hmRender() {
  const b = HM_.board;
  if (!b) return;
  hmStyles();
  // Keep the hand selection valid as tokens come and go.
  const hand = (b.turn || {}).hand || [];
  if (!hand.includes(HM_.selColour))
    HM_.selColour = hand[0] || null;
  const sig = JSON.stringify(b) + '|' + HM_.replaying + '|' +
    HM_.selColour + '|' + HM_.selCard;
  if (sig === HM_.sig) return;
  const flightSrc = hmCaptureSrc();
  // FB-0348: only remember the sig once rendering succeeded, so a
  // failed render can retry instead of staying blank.
  const curP = (b.players || [])[b.actor] || {};
  const cur = curP.name || '';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🦁 Harmonies' +
    (HM_.replaying ? ` — 🤖 ${curP.npc ? cur : 'NPC'} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (hmCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('hmTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="hm-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.suns !== null && b.suns !== undefined
          ? `<div>${b.suns} ☀️</div>` : '') +
        (b.players || []).map(pl =>
          `<div>${escapeHtml(pl.name)}: ⭐ ${pl.score} ` +
          `<span class="hm-break">(${hmBreakdown(pl)})</span></div>`
        ).join('') + '</div>'
      : '';
  document.getElementById('hmMain').innerHTML = hmMain(b);
  document.getElementById('hmPlayers').innerHTML = hmPlayers(b);
  document.getElementById('hmActions').innerHTML = hmActions(b);
  const log = document.getElementById('hmLog');
  if (log) log.innerHTML = (b.log || []).map(
    x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id);
    if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id);
    if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('hmJoin'); else hide('hmJoin');
  if (lobby && b.is_player &&
      (b.players || []).length < (b.max_players || 4))
    show('hmNpc'); else hide('hmNpc');
  if (lobby && b.is_player) show('hmStart'); else hide('hmStart');
  if (b.phase === 'game_end' && !HM_.replaying && b.is_player)
    show('hmRematch'); else hide('hmRematch');
  show('hmHowTo'); show('hmHowToCrescendo'); show('hmRulebook');
  HM_.sig = sig;
  hmFlights(b, flightSrc);
  HM_.prevBoard = b;
}

async function hmMove(action, extra) {
  if (HM_.pending || HM_.replaying) return;
  HM_.pending = true;
  const body = Object.assign({chat_id: HM_.chat_id, action: action,
    init_data: HM_.init}, extra || {});
  let r;
  try {
    r = await hmApi('/api/harmonies/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { HM_.pending = false; hmLog('⛔ move failed'); return; }
  HM_.pending = false;
  if (r.error) hmLog('⛔ ' + r.error);
  else HM_.selCard = null;
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    hmReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { HM_.board = r.game || r.board; hmRender(); }
  else hmRefresh();
}
function hmReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { HM_.board = b; },
    render: hmRender,
    maxTotalMs: HM_REPLAY_MAX_MS,
    onStart: () => { HM_.replaying = true; },
    onDone: () => { HM_.replaying = false; }});
}
async function hmRefresh() {
  if (!HM_.chat_id || HM_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(HM_.chat_id) +
    '&init_data=' + encodeURIComponent(HM_.init);
  let r;
  try { r = await hmApi('/api/harmonies/game' + q); }
  catch (e) { hmLoadError(); return; }
  if (r.game) {
    HM_.board = r.game;
    try { hmRender(); } catch (e) { hmLoadError(); }
  } else hmLoadError();
}
function hmSchedule() {
  if (HM_.retry) clearTimeout(HM_.retry);
  HM_.retry = setTimeout(hmLoad, window.retryMs(HM_));
}
// FB-0348: never leave a blank panel. Any load failure shows a
// message and retries, instead of an empty Mini App.
function hmLoadError() {
  if (!HM_.board) {
    hmStyles();
    document.getElementById('hmTurn').textContent =
      '🦁 Harmonies — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  hmSchedule();
}
async function hmSelect(chat_id) {
  if (!chat_id) return;
  HM_.chat_id = chat_id;
  if (HM_.timer) clearInterval(HM_.timer);
  HM_.timer = setInterval(hmRefresh, 3000);
  await hmRefresh();
}
async function hmLoad() {
  const tg = tgInit();
  if (!tg.id) {
    document.getElementById('hmTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('harmonies') &&
      document.getElementById('harmonies').classList.contains('hidden'))
    return;
  HM_.init = tg.init;
  if (!HM_.board) {
    hmStyles();
    document.getElementById('hmTurn').textContent =
      '🦁 Harmonies — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = hmChatId(tg.start) || hmChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || hmChatId(tg.chat_instance);
  // FB-0348: a failed mygames call (e.g. one broken saved game)
  // must not blank the panel — fall through to the direct
  // game/create lookup for this chat, and retry on failure.
  let mine = [];
  try {
    const r = await hmApi('/api/harmonies/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await hmSelect(pick.chat_id || pref);
    else if (pref) {
      const spec = await hmApi('/api/harmonies/game?chat_id=' +
        encodeURIComponent(pref) + '&init_data=' +
        encodeURIComponent(tg.init));
      if (spec.ok) await hmSelect(pref);
      else {
        const cr = await hmApi('/api/harmonies/create', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({init_data: tg.init, chat_id: pref})});
        if (cr.game) await hmSelect(cr.game.chat_id || pref);
        else hmLoadError();
      }
    } else document.getElementById('hmTurn').textContent =
      'Send /harmonies in a chat to start.';
  } catch (e) { hmLoadError(); }
}
function hmOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function hmWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('hmJoin', () => hmMove('join'));
  on('hmNpc', () => hmMove('join_npc'));
  on('hmStart', () => hmMove('start'));
  on('hmRematch', () => hmMove('rematch'));
  on('hmHowTo', () => hmOpen(HM_HOW_TO_PLAY_URL));
  on('hmHowToCrescendo', () => hmOpen(HM_HOW_TO_CRESCENDO_URL));
  on('hmRulebook', () => hmOpen(HM_RULEBOOK_URL));
  ['hmMain', 'hmPlayers', 'hmActions'].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    el.addEventListener('click', ev => {
      const colour = ev.target.closest('[data-hm-colour]');
      if (colour) {
        HM_.selColour = colour.dataset.hmColour;
        HM_.selCard = null;
        hmRender();
        return;
      }
      const cardEl = ev.target.closest('[data-hm-card]');
      const actEl = ev.target.closest('[data-hm-act]');
      if (cardEl && (!actEl || cardEl.contains(actEl) === false)) {
        const cid = parseInt(cardEl.dataset.hmCard, 10);
        HM_.selCard = HM_.selCard === cid ? null : cid;
        hmRender();
        return;
      }
      if (actEl) hmMove('act', {choice: actEl.dataset.hmAct});
    });
  });
}
hmWire();
hmLoad();
