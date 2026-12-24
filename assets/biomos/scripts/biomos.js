// Biomos Mini App (FB-0313; tutorial/rulebook FB-0322).
// Board-is-UI: tap a pool token, tap the ghost slot on your ring
// where it lands (track insert / fixed space / Moon), tap the token
// a Planetary Event hits, tap a glowing biome card to claim it.
// Only the event choice and skip/cancel are buttons (<=5).
const BI_ = {chat_id: null, init: '', board: null, timer: null,
  pending: false, retry: null, sig: '', replaying: false,
  prevBoard: null, animNext: false, poolMem: {}};
const BI_REPLAY_MAX_MS = 7000;
const BI_HOW_TO_PLAY_URL = 'https://www.youtube.com/watch?v=8qznTUd4ONQ';
const BI_RULEBOOK_URL =
  'https://github.com/albertoxamin/boardgamebot/blob/main/assets/biomos/rulebook.pdf';
// BGA type order 1-5; planet boards forest/mountain/desert/glacier.
const BI_TERRAINS = ['ocean', 'desert', 'forest', 'mountain', 'glacier'];
const BI_PLANETS = ['forest', 'mountain', 'desert', 'glacier'];
const BI_EMOJI = {ocean: '🌊', desert: '🏜️', forest: '🌲',
  mountain: '⛰️', glacier: '🧊', joker: '⭐'};

function biLog(s) {
  const e = document.getElementById('biLog');
  if (e) e.textContent += s + '\n';
}
function biApi(path, opts) { return window.apiJson(path, opts); }
function biChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('biomos')) s = s.slice('biomos'.length);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function biOption(b, id) {
  return (b.pending_options || []).find(o => o.id === id && o.enabled !== false);
}
function biCanAct(b) { return !!(b.can_act && !BI_.replaying); }
function biCan(b, id) { return !!(biCanAct(b) && biOption(b, id)); }

// Terrain token disc from the BGA strip (5 cells).
function biToken(terrain, act, cls, title, data) {
  const idx = Math.max(0, BI_TERRAINS.indexOf(terrain));
  const click = act ? ` bi-clickable" data-bi-act="${escapeHtml(act)}` : '';
  return `<div class="bi-token ${cls || ''}${click}" ${data || ''} ` +
    `style="background-position:${(idx / 4 * 100).toFixed(2)}% 0" ` +
    `title="${escapeHtml(title || terrain || '')}"></div>`;
}
// Biome card from the BGA sheets: basic 15x2, giant 10x1.
function biCard(b, cid, act, cls, data) {
  if (cid === null || cid === undefined)
    return '<div class="bi-card bi-empty"></div>';
  const card = (b.cards || {})[String(cid)] || {};
  let style;
  if (cid > 100) {
    style = `background-image:url(/assets/biomos/images/biomos-giant.webp);` +
      `background-size:1000% 100%;` +
      `background-position:${((cid - 101) / 9 * 100).toFixed(2)}% 0`;
  } else {
    const col = (cid - 1) % 15, row = cid > 15 ? 1 : 0;
    style = `background-image:url(/assets/biomos/images/biomos-biomes.webp);` +
      `background-size:1500% 200%;` +
      `background-position:${(col / 14 * 100).toFixed(2)}% ${row * 100}%`;
  }
  const click = act ? ` bi-clickable" data-bi-act="${escapeHtml(act)}` : '';
  return `<div class="bi-card ${cls || ''}${click}" ${data || ''} style="${style}" ` +
    `title="${escapeHtml(card.label || '')}"></div>`;
}

// Ring geometry: 14 slots around an ellipse, fixed spaces first at
// top-right (as on the printed board), then the sliding track
// clockwise.  Returns [left%, top%] for slot i (0,1 fixed; 2..13
// track positions in order).
function biSlotPos(i) {
  const angle = (-52 + i * (360 / 14)) * Math.PI / 180;
  return [50 + 42 * Math.cos(angle), 50 + 40 * Math.sin(angle)];
}
function biGhostPos(trackInsert, trackLen) {
  // Ghost between track tokens trackInsert-1 and trackInsert.
  const a = biSlotPos(2 + trackInsert - 1), c = biSlotPos(2 + trackInsert);
  if (trackInsert === 0) return biSlotPos(2);
  if (trackInsert >= trackLen && trackLen > 0) return c;
  return [(a[0] + c[0]) / 2, (a[1] + c[1]) / 2];
}

function biPlanet(b, p, i) {
  const me = i === (b.me || 0) && b.is_player;
  const actor = b.phase === 'play' && i === b.actor;
  const mine = actor && biCanAct(b);
  const planetIdx = Math.max(0, BI_PLANETS.indexOf(p.planet));
  let html = `<div class="bi-player${actor ? ' bi-current' : ''}" data-bi-player="${i}">`;
  const sc = p.score || {};
  html += `<div class="bi-phead"><b>${actor ? '▶️ ' : ''}` +
    `${escapeHtml(p.name)}${p.npc ? ' 🤖' : ''}${me ? ' (you)' : ''}</b>` +
    `<span class="bi-pill">${BI_EMOJI[p.planet] || '🌍'} ${escapeHtml(p.planet || '')} planet</span>` +
    `<span class="bi-pill">⭐ ${sc.total || 0}</span>` +
    `<span class="bi-pill">🌿 ${sc.biomes || 0} · 🌙 ${sc.moon || 0} · 🪐 ${sc.planet || 0}</span>` +
    '</div>';
  if (b.phase === 'lobby') return html + '</div>';
  html += `<div class="bi-planet" style="background-position:${(planetIdx / 3 * 100).toFixed(2)}% 0">`;
  // Moon, top-left as printed.
  const moonAct = mine && biCan(b, 'moon') ? 'moon' : '';
  html += '<div class="bi-moonwrap" style="left:4%;top:4%">' +
    (p.moon ? biToken(p.moon, '', 'bi-moon', 'Moon: ' + p.moon,
        `data-bi-moon="${i}" data-bi-terrain="${escapeHtml(p.moon)}"`)
      : `<div class="bi-slot bi-moonslot${moonAct ? ' bi-ghost bi-clickable' : ''}"` +
        (moonAct ? ` data-bi-act="moon"` : '') +
        ' title="Moon space">🌙</div>') + '</div>';
  // Fixed spaces (slots 0-1) then track tokens (slots 2..).
  const ring = (p.fixed || []).concat(p.track || []);
  ring.forEach((tok, slot) => {
    const [x, y] = biSlotPos(slot);
    const fixed = slot < 2;
    if (tok) {
      let act = '';
      if (mine && b.step === 'moonmove' &&
          (b.moon_pick === null || b.moon_pick === undefined) &&
          biCan(b, 'pick' + slot)) act = 'pick' + slot;
      if (mine && b.step === 'event_target' && biCan(b, 'target' + slot))
        act = 'target' + slot;
      const picked = b.step === 'moonmove' && b.moon_pick === slot;
      html += `<div class="bi-slotwrap" style="left:${x}%;top:${y}%">` +
        biToken(tok, act,
          (fixed ? 'bi-fixedtok' : '') + (act ? ' bi-target' : '') +
          (picked ? ' bi-picked' : ''),
          tok + (fixed ? ' (fixed space)' : ''),
          `data-bi-ring="${i}:${slot}" data-bi-terrain="${escapeHtml(tok)}"`) +
        '</div>';
    } else if (fixed) {
      let act = '';
      if (mine && b.step === 'place' && biCan(b, 'fixed' + slot))
        act = 'fixed' + slot;
      if (mine && b.step === 'moonmove' &&
          b.moon_pick !== null && b.moon_pick !== undefined &&
          biCan(b, 'tofixed' + slot)) act = 'tofixed' + slot;
      html += `<div class="bi-slotwrap" style="left:${x}%;top:${y}%">` +
        `<div class="bi-slot bi-fixedslot${act ? ' bi-ghost bi-clickable' : ''}"` +
        (act ? ` data-bi-act="${act}"` : '') +
        ' title="Fixed space — tokens here can never slide">🔒</div></div>';
    }
  });
  // Ghost insert points in the sliding track.
  if (mine && (b.step === 'place' ||
      (b.step === 'moonmove' && b.moon_pick !== null &&
       b.moon_pick !== undefined))) {
    const prefix = b.step === 'place' ? 'track' : 'totrack';
    const trackLen = (p.track || []).length -
      (b.step === 'moonmove' && b.moon_pick >= 2 ? 1 : 0);
    for (let ins = 0; ins <= trackLen; ins++) {
      if (!biCan(b, prefix + ins)) continue;
      const [x, y] = biGhostPos(ins, (p.track || []).length);
      const ghostTok = b.step === 'place' ? b.selected
        : ring[b.moon_pick];
      html += `<div class="bi-slotwrap" style="left:${x}%;top:${y}%">` +
        biToken(ghostTok, prefix + ins, 'bi-ghosttok',
          'Slide it in here') + '</div>';
    }
  }
  html += '</div>';
  if ((p.biomes || []).length) {
    html += '<div class="bi-claimed">' +
      p.biomes.map(cid => biCard(b, cid, '', 'bi-card-sm',
        `data-bi-claimed="${cid}"`)).join('') +
      '</div>';
  }
  return html + '</div>';
}

function biMarket(b) {
  if (b.phase === 'lobby') return '';
  let html = '<div class="bi-poolrow"><span class="bi-rowlabel">Pool</span>';
  (b.pool || []).forEach((tok, i) => {
    const act = biCan(b, 'take' + i) ? 'take' + i : '';
    html += biToken(tok, act, 'bi-pooltok' + (act ? ' bi-target' : ''),
      'Take ' + tok, `data-bi-pool="${escapeHtml(tok)}"`);
  });
  if (!(b.pool || []).length) html += '<span class="bi-none">refilling…</span>';
  html += `<span class="bi-pouch" title="Cosmic Pouch">👝 ${
    Object.values(b.pouch_counts || {}).reduce((a, c) => a + c, 0)}</span></div>`;
  const row = (kind, label) => {
    let h = `<div class="bi-cardrow"><span class="bi-rowlabel">${label}</span>`;
    (b[kind + '_market'] || []).forEach((cid, slot) => {
      const id = `claim_${kind}${slot}`;
      const act = b.step === 'biome' && biCan(b, id) ? id : '';
      const claimable = (b.claimable || []).includes(kind + slot);
      h += biCard(b, cid, act,
        (act ? 'bi-target' : '') + (claimable ? ' bi-claimable' : ''),
        `data-bi-market="${cid}" data-bi-mslot="${kind}${slot}"`);
    });
    return h + '</div>';
  };
  html += row('basic', '🌿') + row('giant', '🌋');
  return html;
}

// Pool -> ring/moon flights and market -> claimed biome flights
// (Harmonies pattern: diff prev vs new board, per-terrain source
// queues captured before the rebuild; the pool token leaves the
// DOM at the select step, so its snap is remembered in poolMem
// for the place step).  Only own-move and NPC-replay renders
// animate -- never load, lobby or poll.
function biCaptureSrc() {
  const pool = {};
  document.querySelectorAll('[data-bi-pool]').forEach(el => {
    const t = el.getAttribute('data-bi-pool');
    const snap = FX.snapEl(el);
    if (snap) {
      (pool[t] = pool[t] || []).push(snap);
      BI_.poolMem[t] = snap;
    }
  });
  return {pool: pool,
    ring: FX.snap('[data-bi-ring]', 'data-bi-ring'),
    moon: FX.snap('[data-bi-moon]', 'data-bi-moon'),
    market: FX.snap('[data-bi-market]', 'data-bi-market'),
    seats: FX.snap('[data-bi-player]', 'data-bi-player')};
}
function biFlights(b, src) {
  const prev = BI_.prevBoard;
  if (!prev || prev.phase === 'lobby' || b.phase === 'lobby') return;
  const pop = el => {
    if (el && !FX.reduced()) el.classList.add('bi-pop');
  };
  const fly = (el, snap, i) => {
    if (!el) return;
    if (!snap && src.seats[i])
      snap = {rect: src.seats[i].rect, html: el.outerHTML};
    if (!FX.flyTo(el, snap)) pop(el);
  };
  const poolSnap = t => {
    const q = src.pool[t] || [];
    return q.length ? q.shift() : BI_.poolMem[t];
  };
  (b.players || []).forEach((p, i) => {
    const q = (prev.players || [])[i] || {};
    // Sources: ring/moon slots that lost their token (moonmove /
    // event), queued per terrain.
    const lost = {};
    const noteLost = (terrain, snap) => {
      if (terrain && snap) (lost[terrain] = lost[terrain] || []).push(snap);
    };
    const qRing = (q.fixed || []).concat(q.track || []);
    const ring = (p.fixed || []).concat(p.track || []);
    // Track insert/removal shifts slots; find the splice point so
    // only the moved token animates, not every shifted neighbour.
    const qTrack = q.track || [], track = p.track || [];
    let splice = -1;
    if (track.length !== qTrack.length) {
      splice = 0;
      while (splice < Math.min(track.length, qTrack.length) &&
             track[splice] === qTrack[splice]) splice++;
    }
    if (q.moon && q.moon !== p.moon) noteLost(q.moon, src.moon[i]);
    (q.fixed || []).forEach((tok, slot) => {
      if (tok && tok !== (p.fixed || [])[slot])
        noteLost(tok, src.ring[i + ':' + slot]);
    });
    if (splice >= 0 && track.length < qTrack.length)
      noteLost(qTrack[splice], src.ring[i + ':' + (2 + splice)]);
    else if (splice < 0)
      qTrack.forEach((tok, k) => {
        if (tok && tok !== track[k])
          noteLost(tok, src.ring[i + ':' + (2 + k)]);
      });
    const srcFor = t => {
      const lq = lost[t] || [];
      return lq.length ? lq.shift() : poolSnap(t);
    };
    if (p.moon && p.moon !== q.moon)
      fly(document.querySelector(`[data-bi-moon="${i}"]`),
          srcFor(p.moon), i);
    (p.fixed || []).forEach((tok, slot) => {
      if (tok && tok !== (q.fixed || [])[slot])
        fly(document.querySelector(`[data-bi-ring="${i}:${slot}"]`),
            srcFor(tok), i);
    });
    if (splice >= 0 && track.length > qTrack.length) {
      const slot = 2 + splice;
      fly(document.querySelector(`[data-bi-ring="${i}:${slot}"]`),
          srcFor(track[splice]), i);
    } else if (splice < 0) {
      track.forEach((tok, k) => {
        if (tok && tok !== qTrack[k])
          fly(document.querySelector(
            `[data-bi-ring="${i}:${2 + k}"]`), srcFor(tok), i);
      });
    }
    // Claimed biome flies from the market row.
    const oldBiomes = new Set(q.biomes || []);
    (p.biomes || []).filter(cid => !oldBiomes.has(cid))
      .forEach(cid => fly(
        document.querySelector(`[data-bi-claimed="${cid}"]`),
        src.market[cid], i));
  });
  // Market refill and pool refill pop in.
  ['basic', 'giant'].forEach(kind => {
    (b[kind + '_market'] || []).forEach((cid, slot) => {
      if (cid !== null && cid !== undefined &&
          cid !== (prev[kind + '_market'] || [])[slot])
        pop(document.querySelector(
          `[data-bi-mslot="${kind}${slot}"]`));
    });
  });
  const gained = (b.pool || []).length - (prev.pool || []).length;
  if (gained > 0) {
    const toks = document.querySelectorAll('[data-bi-pool]');
    for (let k = Math.max(0, toks.length - gained);
         k < toks.length; k++) pop(toks[k]);
  }
  // Select step: the chosen token's ghosts pop to show the choice.
  if (prev.step === 'select' && b.step === 'place')
    document.querySelectorAll('.bi-ghosttok').forEach(pop);
}

function biRender() {
  const b = BI_.board;
  if (!b) return;
  const sig = JSON.stringify(b) + '|' + BI_.replaying;
  if (sig === BI_.sig) {
    if (!BI_.replaying) BI_.animNext = false;
    return;
  }
  BI_.sig = sig;
  const animate = BI_.animNext || BI_.replaying;
  const flightSrc = animate ? biCaptureSrc() : null;
  const curP = b.players[b.actor] || {};
  const cur = curP.name || '';
  const npcName = curP.npc ? cur : 'NPC';
  const h1 = document.querySelector('h1');
  if (h1) h1.textContent = '🌍 Biomos' +
    (BI_.replaying
      ? ` — 🤖 ${npcName} is playing… tap to skip`
      : b.phase === 'play' && cur
      ? (biCanAct(b) ? ' — ▶️ your move' : ` — ⏳ ${cur} to move`)
      : '');
  document.getElementById('biTurn').innerHTML =
    b.phase === 'game_end'
      ? '<div class="bi-end"><b>🏆 ' +
        escapeHtml((b.winners || []).join(', ')) + ' wins!</b>' +
        (b.players || []).map((pl, i) => {
          const f = (b.final || [])[i] || pl.score || {};
          return `<div class="bi-end-line">${escapeHtml(pl.name)}: ⭐ ${f.total}` +
            ` (🌿 ${f.biomes} · 🌙 ${f.moon} · 🪐 ${f.planet})</div>`;
        }).join('') + '</div>'
      : '';
  document.getElementById('biMain').innerHTML = biMarket(b);
  document.getElementById('biPlayers').innerHTML =
    (b.players || []).map((p, i) => biPlanet(b, p, i)).join('');
  let html = '';
  const btn = (id, label) => biCan(b, id)
    ? `<button class="bi-actbtn" data-bi-act="${id}">${label}</button>` : '';
  if (b.phase === 'lobby') {
    html = '<p>Join and start when ready (' + (b.players || []).length +
      '/' + (b.max_players || 4) + ' players, 2-4).</p>';
  } else if (b.phase === 'game_end') {
    html = '';
  } else if (BI_.replaying) {
    html = '<p>🤖 ' + escapeHtml(npcName) + ' is playing… tap to skip</p>';
  } else if (!b.is_player) {
    html = '<p class="lobby-note">👁 Spectating — view only (join in Telegram to play)</p>';
  } else if (!biCanAct(b)) {
    html = '<p>Waiting for the active player.</p>';
  } else if (b.step === 'select') {
    html = '<p class="bi-hint">Tap a terrain token in the pool.</p>';
  } else if (b.step === 'place') {
    html = `<p class="bi-hint">Tap where the ${BI_EMOJI[b.selected] || ''} ` +
      `${escapeHtml(b.selected || '')} lands — a ghost in your track, ` +
      'a 🔒 fixed space, or your 🌙 Moon.</p>' +
      btn('cancel', '↩️ Choose another token');
  } else if (b.step === 'moonmove') {
    html = (b.moon_pick === null || b.moon_pick === undefined)
      ? '<p class="bi-hint">🌙 Moon formed! Tap one ring token to move it, or skip.</p>' +
        btn('skipmove', '✅ Don\'t move a token')
      : '<p class="bi-hint">Tap the ghost where that token goes.</p>' +
        btn('cancelmove', '↩️ Pick a different token');
  } else if (b.step === 'event') {
    html = '<p class="bi-hint">Trigger one Planetary Event?</p>' +
      [1, 2, 3, 4].map(no => {
        const opt = biOption(b, 'event' + no);
        return opt ? btn('event' + no, escapeHtml(opt.label)) : '';
      }).join('') + btn('noevent', '✅ No event');
  } else if (b.step === 'event_target') {
    html = '<p class="bi-hint">Tap the token the event hits.</p>' +
      btn('cancelevent', '↩️ Different event');
  } else if (b.step === 'biome') {
    html = '<p class="bi-hint">Tap a glowing biome card to claim it (one per turn).</p>' +
      btn('skipbiome', '✅ Claim none — end turn');
  }
  document.getElementById('biActions').innerHTML = html;
  const log = document.getElementById('biLog');
  if (log) log.innerHTML = (b.log || []).map(x => escapeHtml(x)).join('<br>');
  const show = id => { const e = document.getElementById(id); if (e) e.classList.remove('hidden'); };
  const hide = id => { const e = document.getElementById(id); if (e) e.classList.add('hidden'); };
  const lobby = b.phase === 'lobby';
  if (lobby && !b.is_player) show('biJoin'); else hide('biJoin');
  if (lobby && b.is_player) show('biNpc'); else hide('biNpc');
  if (lobby && b.is_player) show('biStart'); else hide('biStart');
  if (b.phase === 'game_end' && !BI_.replaying) show('biRematch');
  else hide('biRematch');
  show('biHowTo');
  show('biRulebook');
  if (animate) biFlights(b, flightSrc);
  BI_.prevBoard = b;
  if (!BI_.replaying) BI_.animNext = false;
}

async function biMove(action, extra) {
  if (BI_.pending || BI_.replaying) return;
  BI_.pending = true;
  const body = Object.assign({chat_id: BI_.chat_id, action: action,
    init_data: BI_.init}, extra || {});
  let r;
  try {
    r = await biApi('/api/biomos/move', {method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)});
  } catch (e) { BI_.pending = false; biLog('⛔ move failed'); return; }
  BI_.pending = false;
  if (r.error) biLog('⛔ ' + r.error);
  if (r.game) BI_.animNext = true; // own move / replay frames animate
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    biReplay(r.npc_replay, r.game); return;
  }
  if (r.game || r.board) { BI_.board = r.game || r.board; biRender(); }
  else biRefresh();
}
function biReplay(frames, finalBoard) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { BI_.board = b; },
    render: biRender,
    maxTotalMs: BI_REPLAY_MAX_MS,
    onStart: () => { BI_.replaying = true; BI_.animNext = true; },
    onDone: () => { BI_.replaying = false; }});
}
async function biRefresh() {
  if (!BI_.chat_id || BI_.replaying) return;
  const q = '?chat_id=' + encodeURIComponent(BI_.chat_id) +
    '&init_data=' + encodeURIComponent(BI_.init);
  let r;
  try { r = await biApi('/api/biomos/game' + q); }
  catch (e) { biLoadError(); return; }
  if (r.game) {
    BI_.board = r.game;
    try { biRender(); }
    catch (e) { BI_.sig = ''; biLoadError(); }
  } else biLoadError();
}
function biSchedule() {
  if (BI_.retry) clearTimeout(BI_.retry);
  BI_.retry = setTimeout(biLoad, window.retryMs(BI_));
}
// Never-blank loader (caricamento hardening, Solstis FB-0355
// pattern): any load failure shows a message and retries,
// instead of leaving an empty Mini App panel.
function biLoadError() {
  if (!BI_.board) {
    document.getElementById('biTurn').textContent =
      '🌍 Biomos — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  biSchedule();
}
async function biSelect(chat_id) {
  if (!chat_id) return;
  BI_.chat_id = chat_id;
  if (BI_.timer) clearInterval(BI_.timer);
  BI_.timer = setInterval(biRefresh, 3000);
  await biRefresh();
}
async function biLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('biomos') &&
      document.getElementById('biomos').classList.contains('hidden'))
    return;
  // Show our own panel even if a stale cached flip7.js router is
  // what loaded, and say we are loading straight away.
  document.getElementById('biomos').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'biomos'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('biTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  BI_.init = tg.init;
  if (!BI_.board) {
    document.getElementById('biTurn').textContent =
      '🌍 Biomos — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  const pref = biChatId(tg.start) || biChatId(qp.get('app')) ||
    parseInt(qp.get('chat_id'), 10) || biChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall
  // through to the direct game/create lookup for this chat.
  let mine = [], mineFailed = false;
  try {
    const r = await biApi('/api/biomos/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; mineFailed = true; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
  if (pick) await biSelect(pick.chat_id || pref);
  else if (pref) {
    const spec = await biApi('/api/biomos/game?chat_id=' +
      encodeURIComponent(pref) + '&init_data=' +
      encodeURIComponent(tg.init));
    if (spec.ok) await biSelect(pref);
    else {
      const cr = await biApi('/api/biomos/create', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})});
      if (cr.game) await biSelect(cr.game.chat_id || pref);
      else biLoadError();
    }
  } else if (mineFailed) biLoadError();
  else document.getElementById('biTurn').textContent =
    'Send /biomos in a chat to start.';
  } catch (e) { biLoadError(); }
}
function biOpen(url) {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(url);
    else window.open(url, '_blank');
  } catch (e) { window.open(url, '_blank'); }
}
function biWire() {
  const on = (id, fn) => {
    const e = document.getElementById(id);
    if (e) e.addEventListener('click', fn);
  };
  on('biJoin', () => biMove('join'));
  on('biNpc', () => biMove('join_npc'));
  on('biStart', () => biMove('start'));
  on('biRematch', () => biMove('rematch'));
  on('biHowTo', () => biOpen(BI_HOW_TO_PLAY_URL));
  on('biRulebook', () => biOpen(BI_RULEBOOK_URL));
  ['biMain', 'biPlayers', 'biActions'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', ev => {
      const target = ev.target.closest('[data-bi-act]');
      if (target) biMove('act', {choice: target.dataset.biAct});
    });
  });
}
biWire();
biLoad();
