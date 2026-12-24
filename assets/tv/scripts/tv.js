'use strict';
/* FB-0358 TV mode (Flip 7 prototype): plain-browser page, no
   Telegram initData.  The TV (?room=CODE&tv=1) shows the public
   board big + QR; a phone (?room=CODE) joins with a name, stores
   its identity token in localStorage and plays from there.
   Identity = token, so a refresh rejoins the same seat. */
const TV = {room: null, token: null, hostToken: null, tvMode: false, board: null,
            prevPiles: null, lastJson: '', sideSig: '', busy: false,
            connErr: false, timer: null, frameSrc: '', generation: 0,
            fitTimer: null, fitInfo: null, frameObserver: null,
            waitKey: '', turnExtra: '',
            prevStatus: null, prevNames: null, prevBustSeq: null,
            bustFx: {},
            bustNames: [], bustHoldUntil: 0, heldBoard: null,
            justStayed: [], prevSound: null, prevSoundGen: null,
            bustTimer: null};
/* Bust moment (Albert, 2026-12-24): when a player busts on TV
   the seat shakes under a big BUST stamp with the duplicate
   cards outlined; if that bust ends the round (all bust / last
   active player), the bust frame is held this long before the
   round-end scores (or a next round someone already tapped)
   replace it.  Client-only: game logic is never delayed. */
/* Mobile Chrome toolbar (Albert, 2026-12-24): the layout
   viewport can be taller than the visual viewport while the
   dynamic URL/bottom bar is showing, so a 100dvh column puts
   the bottom action sheet under the browser chrome, covered
   and untappable (root overflow:hidden means no scroll ever
   collapses the bar).  Track the visual viewport height in
   --vvh; the phone column/landing size to it instead. */
let tvVvLast = '';
function tvViewport() {
  const vv = window.visualViewport;
  const h = vv ? vv.height : window.innerHeight;
  const top = vv ? vv.offsetTop : 0;
  const key = h + '/' + top;
  if (key === tvVvLast) return;
  tvVvLast = key;
  const st = document.documentElement.style;
  st.setProperty('--vvh', h + 'px');
  st.setProperty('--vvtop', top + 'px');
}
if (window.visualViewport) {
  window.visualViewport.addEventListener('resize', tvViewport);
  window.visualViewport.addEventListener('scroll', tvViewport);
}
window.addEventListener('resize', tvViewport);
window.addEventListener('orientationchange', tvViewport);
tvViewport();
/* Chrome does not reliably fire visualViewport events for its
   own toolbar show/hide (and none at all on some loads with the
   bar already up), so also sync continuously; the key check
   makes this a no-op unless the box actually changed. */
(function tvViewportLoop() {
  tvViewport();
  requestAnimationFrame(tvViewportLoop);
})();

const TV_BUST_HOLD_MS = 2800;
const TV_BUST_FX_MS = 2600;

/* Sound effects (Albert, 2026-12-24): Flip 7 on the TV only —
   the TV is the speaker, phones stay silent.  Real recorded
   samples (Kenney CC0 packs, see assets/tv/sounds/CREDITS.md),
   preloaded as WebAudio buffers: card place/slide, bust sting
   (chips crash + descending pizzicato), stay chips, action
   alert, Flip 7 / round / win jingles.  Triggered from board
   diffs in tvRender (same diffing as the bust/stay
   animations), never on load or an unchanged poll.  Browsers
   block audio before a gesture, so the context unlocks on the
   first tap/keypress on the TV screen; the 🔊/🔇 toggle in
   the header persists in localStorage. */
const TV_SOUND_FILES = {
  card: ['card1', 'card2'], bust: ['bust'], stay: ['stay'],
  action: ['action'], freeze: ['freeze'], save: ['save'],
  flip7: ['flip7'], round: ['round'], win: ['win'],
  turn: ['turn'],
  /* Yahtzee / Rummikub / Spots (Albert, 2026-12-24): dice
     shake+throw, hold toggle, score scratch, Yahtzee steel
     fanfare, upper bonus; tile clacks, meld, pool draw,
     joker sparkle, round sax; die place, bury, spots bust,
     dog scored.  Win/turn shared with Flip 7. */
  roll: ['roll1', 'roll2'], hold: ['hold'], score: ['score'],
  yahtzee: ['yahtzee'], bonus: ['bonus'],
  tile: ['tile1', 'tile2'], meld: ['meld'], rkdraw: ['rkdraw'],
  joker: ['joker'], rkround: ['rkround'],
  place: ['place1', 'place2'], bury: ['bury'],
  spotsbust: ['spotsbust'], scored: ['scored'],
};
const TV_SOUND_GAMES = ['games', 'yahtzee', 'rummikub', 'spots'];
const TV_SOUND = {ctx: null, master: null, buffers: {},
                  raw: {}, cardFlip: 0,
                  on: localStorage.getItem('tv_sound') !== '0'};
window.__tvSounds = [];  // proof hook: {name, at} per effect
window.__tvSoundState = TV_SOUND;  // proof/sample-render hooks

/* Fetch the samples up front (TV only); decode needs the
   AudioContext, which needs a gesture, so decoding waits for
   unlock. */
function tvSoundPreload() {
  if (!TV.tvMode) return;
  Object.values(TV_SOUND_FILES).flat().forEach(name => {
    if (TV_SOUND.raw[name]) return;
    fetch('/assets/tv/sounds/' + name + '.mp3?v=1')
      .then(r => r.arrayBuffer())
      .then(buf => {
        TV_SOUND.raw[name] = buf;
        tvSoundDecode(name);
      }).catch(() => {});
  });
}
function tvSoundDecode(name) {
  if (!TV_SOUND.ctx || TV_SOUND.buffers[name] ||
      !TV_SOUND.raw[name]) return;
  TV_SOUND.ctx.decodeAudioData(TV_SOUND.raw[name].slice(0))
    .then(buf => { TV_SOUND.buffers[name] = buf; })
    .catch(() => {});
}

function tvSoundUnlock() {
  if (!TV.tvMode) return;
  if (!TV_SOUND.ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    TV_SOUND.ctx = new AC();
    const comp = TV_SOUND.ctx.createDynamicsCompressor();
    comp.threshold.value = -18;
    comp.connect(TV_SOUND.ctx.destination);
    TV_SOUND.master = TV_SOUND.ctx.createGain();
    TV_SOUND.master.gain.value = 0.9;
    TV_SOUND.master.connect(comp);
    tvSoundPreload();
    Object.keys(TV_SOUND.raw).forEach(tvSoundDecode);
  }
  if (TV_SOUND.ctx.state === 'suspended')
    TV_SOUND.ctx.resume().catch(() => {});
}
document.addEventListener('pointerdown', tvSoundUnlock);
document.addEventListener('keydown', tvSoundUnlock);

/* Wake lock (Albert, 2026-12-24): "Prevent tv from going to
   sleep?"  Screen Wake Lock API on the TV view (room with
   tv=1, plus the game picker on a wide/TV screen) so the big
   screen does not dim/sleep mid-game.  Phones never hold one
   (battery) — the phone is in someone's hand anyway.
   Browsers release the lock when the tab hides and may reject
   the request before a user gesture, so: request on load,
   retry on tap/keypress, re-acquire on visibility return and
   on a system 'release' while still in TV view (backing off
   so a browser that keeps releasing is not hammered).
   Unsupported TV browsers: no errors, indicator stays 🌙.
   Released when leaving the TV view (view toggle / pagehide). */
const TV_WAKE = {lock: null, pending: false, wanted: false,
                 stopped: false, quickReleases: 0, heldSince: 0,
                 supported: !!(navigator.wakeLock &&
                                navigator.wakeLock.request)};
window.__tvWakeState = TV_WAKE;  // proof hook

function tvWakeEligible() {
  if (TV.tvMode) return true;
  // Picker (no room yet) on a TV/wide screen: keep awake too.
  // The same picker on a phone: no.
  return !TV.room &&
    window.matchMedia('(min-width:1000px)').matches;
}

function tvWakeUi() {
  const show = tvWakeEligible();
  document.querySelectorAll('.wakebtn').forEach(btn => {
    btn.classList.toggle('hidden', !show);
    const active = !!TV_WAKE.lock;
    btn.textContent = active ? '☀️' : '🌙';
    btn.title = active ? 'Screen stays awake'
      : TV_WAKE.supported ? 'Tap to keep screen awake'
      : 'Wake lock not supported by this browser';
    btn.setAttribute('aria-label', btn.title);
    btn.classList.toggle('wake-off', !active);
  });
}

async function tvWakeAcquire() {
  // stopped: leaving the TV view (toggle/pagehide) — a stray
  // visibilitychange/pointerdown before unload must not
  // re-acquire.  pageshow (bfcache restore) clears it.
  if (TV_WAKE.stopped || !tvWakeEligible()) {
    tvWakeUi(); return;
  }
  TV_WAKE.wanted = true;
  if (TV_WAKE.lock || TV_WAKE.pending || !TV_WAKE.supported ||
      document.visibilityState !== 'visible') {
    tvWakeUi(); return;
  }
  TV_WAKE.pending = true;
  try {
    const lock = await navigator.wakeLock.request('screen');
    TV_WAKE.pending = false;
    if (!TV_WAKE.wanted || !tvWakeEligible()) {
      lock.release().catch(() => {});
      tvWakeUi(); return;
    }
    TV_WAKE.lock = lock;
    TV_WAKE.heldSince = Date.now();
    lock.addEventListener('release', () => {
      if (TV_WAKE.lock === lock) TV_WAKE.lock = null;
      tvWakeUi();
      if (!TV_WAKE.wanted || !tvWakeEligible() ||
          document.visibilityState !== 'visible') return;
      // System released it while still on the TV view:
      // re-acquire, backing off if it keeps happening.
      if (Date.now() - TV_WAKE.heldSince < 3000)
        TV_WAKE.quickReleases++;
      else TV_WAKE.quickReleases = 0;
      const delay = Math.min(
        1000 * Math.pow(2, TV_WAKE.quickReleases), 30000);
      setTimeout(tvWakeAcquire, delay);
    });
  } catch (e) {
    TV_WAKE.pending = false;
    // Rejected (no gesture yet / hidden / policy): the
    // pointerdown/keydown/visibility retries below cover it.
  }
  tvWakeUi();
}

function tvWakeRelease() {
  TV_WAKE.wanted = false;
  TV_WAKE.stopped = true;
  const lock = TV_WAKE.lock;
  TV_WAKE.lock = null;
  if (lock) lock.release().catch(() => {});
  tvWakeUi();
}

function tvWakeInit() {
  tvWakeUi();
  tvWakeAcquire();
  const retry = () => {
    TV_WAKE.quickReleases = 0;
    tvWakeAcquire();
  };
  document.addEventListener('pointerdown', retry);
  document.addEventListener('keydown', retry);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') retry();
    else tvWakeUi();
  });
  window.addEventListener('resize', () => {
    tvWakeUi();
    tvWakeAcquire();
  });
  window.addEventListener('pagehide', tvWakeRelease);
  window.addEventListener('pageshow', () => {
    TV_WAKE.stopped = false;
    tvWakeAcquire();
  });
  document.querySelectorAll('.wakebtn').forEach(btn =>
    btn.addEventListener('click', retry));
}

function tvSoundToggleUi(b) {
  const btn = document.getElementById('soundbtn');
  if (!btn) return;
  const show = TV.tvMode && b &&
    (!b.game_key || TV_SOUND_GAMES.includes(b.game_key));
  btn.classList.toggle('hidden', !show);
  btn.textContent = TV_SOUND.on ? '🔊' : '🔇';
  btn.title = TV_SOUND.on ? 'Sound on' : 'Sound off';
  btn.setAttribute('aria-label', btn.title);
}

function tvPlaySound(name, delayMs) {
  if (!TV.tvMode || !TV_SOUND.on || !TV_SOUND.ctx ||
      TV_SOUND.ctx.state !== 'running') return;
  const files = TV_SOUND_FILES[name] || [name];
  const file = files.length > 1
    ? files[TV_SOUND.cardFlip++ % files.length] : files[0];
  const buf = TV_SOUND.buffers[file];
  if (!buf) return;  // still decoding; skip rather than queue
  const src = TV_SOUND.ctx.createBufferSource();
  src.buffer = buf;
  src.connect(TV_SOUND.master);
  src.start(TV_SOUND.ctx.currentTime + (delayMs || 0) / 1000);
  window.__tvSounds.push({name: name, file: file, at: Date.now()});
  if (window.__tvSounds.length > 200) window.__tvSounds.shift();
}

/* Board summary for sound diffing. */
function tvSoundSummary(b) {
  const snap = b.round_end_snapshot;
  return {
    names: (b.players || []).map(p => p.name),
    phase: b.phase, round: b.round,
    current: b.current_index,
    winner: b.winner_id,
    snapRound: snap ? snap.round : null,
    snapSeven: !!(snap && snap.players.some(
      p => (p.numbers || []).length >= 7)),
    pending: b.pending_action
      ? b.pending_action.action + '|' +
        b.pending_action.chooser_id : null,
    players: (b.players || []).map(p => ({
      status: p.status,
      cards: (p.numbers || []).length +
        (p.modifiers || []).length +
        (p.specials || []).length + (p.second_chance ? 1 : 0),
      numbers: (p.numbers || []).length,
      second: !!p.second_chance,
    })),
  };
}

/* Diff prev -> b and play the matching effects.  Priority
   keeps one clear sound per moment: win/flip7/bust over the
   card snap that caused them; a batch of new cards (deal,
   Flip Three, NPC moves landing in one poll) staggers. */
function tvSoundDiff(prev, b) {
  if (!prev || !TV.tvMode) return;
  const cur = tvSoundSummary(b);
  if (prev.names.length !== cur.names.length ||
      prev.names.some((n, i) => n !== cur.names[i])) return;
  const newSnap = cur.snapRound !== null &&
    cur.snapRound !== prev.snapRound &&
    (b.round > cur.snapRound || b.phase === 'game_end' ||
     b.phase === 'round_end');
  const won = b.phase === 'game_end' &&
    prev.phase !== 'game_end';
  const flip7 = (newSnap && cur.snapSeven) ||
    cur.players.some((p, i) => p.numbers >= 7 &&
                     prev.players[i].numbers < 7);
  const bust = cur.players.some((p, i) =>
    p.status === 'busted' && prev.players[i].status !== 'busted');
  const stayed = cur.players.some((p, i) =>
    p.status === 'stayed' && prev.players[i].status !== 'stayed');
  const frozen = cur.players.some((p, i) =>
    p.status === 'frozen' && prev.players[i].status !== 'frozen');
  const saved = cur.players.some((p, i) =>
    !p.second && prev.players[i].second &&
    p.status !== 'busted' && prev.phase === 'playing' &&
    b.phase === 'playing' && !newSnap);
  const action = cur.pending && cur.pending !== prev.pending;
  let added = 0;
  cur.players.forEach((p, i) => {
    added += Math.max(0, p.cards - prev.players[i].cards);
  });
  let delay = 0;
  if (flip7) { tvPlaySound('flip7'); delay = 750; }
  if (won) { tvPlaySound('win', delay); return; }
  if (bust) { tvPlaySound('bust'); return; }
  if (newSnap && !flip7) {
    tvPlaySound('round'); delay = 550;
  } else if (action) {
    tvPlaySound('action'); return;
  } else if (frozen) {
    tvPlaySound('freeze'); return;
  } else if (saved) {
    tvPlaySound('save'); return;
  } else if (stayed && !newSnap) {
    tvPlaySound('stay'); return;
  }
  /* After a bust hold the new round is already dealt (piles
     shrank vs the snapshot) — still snap the deal. */
  if (prev.phase === 'bust_hold' &&
      (b.phase === 'playing' || b.phase === 'dealing'))
    added = Math.max(added, cur.players.length);
  if (added > 0) {
    const n = Math.min(added, 5);
    for (let i = 0; i < n; i++)
      tvPlaySound('card', delay + i * 170);
    return;
  }
  if (!delay && b.phase === 'playing' && !cur.pending &&
      cur.current !== prev.current &&
      prev.phase === 'playing')
    tvPlaySound('turn');
}

/* Generic-game sound diffing (Yahtzee/Rummikub/Spots): same
   discipline as Flip 7 — board-summary diffs in tvRender,
   never on load or an unchanged poll, one clear moment at a
   time with short staggers for batches (NPC turns landing in
   one poll).  Summaries use only the public spectator board. */
function tvSoundNamesSame(prev, cur) {
  return prev.names.length === cur.names.length &&
    prev.names.every((n, i) => n === cur.names[i]);
}

const TV_YZ_UPPER = ['ones', 'twos', 'threes', 'fours',
                     'fives', 'sixes'];
function tvYahtzeeSummary(b) {
  const t = b.turn || {};
  return {
    names: (b.players || []).map(p => p.name),
    phase: b.phase, current: b.current_index,
    rolls: t.rolls || 0,
    dice: (t.dice || []).join(','),
    keep: (t.keep || []).map(k => k ? 1 : 0).join(''),
    players: (b.players || []).map(p => ({
      filled: p.filled || 0,
      yahtzeeBox: (p.scores || {}).yahtzee,
      yahtzeeBonus: p.yahtzee_bonus || 0,
      upper: TV_YZ_UPPER.reduce(
        (s, k) => s + ((p.scores || {})[k] || 0), 0),
    })),
  };
}
function tvYahtzeeSoundDiff(prev, b) {
  if (!prev) return;
  const cur = tvYahtzeeSummary(b);
  if (!tvSoundNamesSame(prev, cur) || prev.phase === 'lobby')
    return;
  const won = b.phase === 'game_end' && prev.phase !== 'game_end';
  let scored = -1, yahtzee = false, bonus = false;
  cur.players.forEach((p, i) => {
    if (p.filled > prev.players[i].filled) {
      scored = i;
      if ((p.yahtzeeBox === 50 &&
           prev.players[i].yahtzeeBox !== 50) ||
          p.yahtzeeBonus > prev.players[i].yahtzeeBonus)
        yahtzee = true;
      if (p.upper >= 63 && prev.players[i].upper < 63)
        bonus = true;
    }
  });
  let delay = 0;
  if (yahtzee) { tvPlaySound('yahtzee'); delay = 900; }
  if (won) { tvPlaySound('win', delay); return; }
  if (scored >= 0) {
    if (!yahtzee) tvPlaySound('score');
    if (bonus) tvPlaySound('bonus', yahtzee ? delay : 550);
    return;
  }
  if (b.phase !== 'playing') return;
  if (cur.current === prev.current && cur.rolls > prev.rolls) {
    tvPlaySound('roll');
    return;
  }
  if (cur.current === prev.current && cur.rolls > 0 &&
      cur.rolls === prev.rolls && cur.dice === prev.dice &&
      cur.keep !== prev.keep) {
    tvPlaySound('hold');
    return;
  }
  if (cur.current !== prev.current && prev.phase === 'playing')
    tvPlaySound('turn');
}

function tvRummikubSummary(b) {
  const table = b.table || [];
  const lp = b.last_play || null;
  return {
    names: (b.players || []).map(p => p.name),
    phase: b.phase, round: b.round, current: b.current_index,
    pool: b.pool_count,
    tableTiles: table.reduce((s, set) => s + set.length, 0),
    tableJokers: table.flat().filter(t => t.c === 'joker').length,
    melded: (b.players || []).map(p => !!p.melded),
    racks: (b.players || []).map(p => p.rack_count),
    lastPlay: lp ? lp.player + ':' + (lp.tiles || []).join(',')
                 : '',
    lastTiles: lp ? (lp.tiles || []).length : 0,
    /* Engine event lines ride in `log` (the TV shell owns
       board.events for room events). */
    events: b.log || [],
  };
}
function tvRummikubSoundDiff(prev, b) {
  if (!prev) return;
  const cur = tvRummikubSummary(b);
  if (!tvSoundNamesSame(prev, cur) || prev.phase === 'lobby' ||
      cur.round < prev.round)
    return;
  const won = b.phase === 'game_end' && prev.phase !== 'game_end';
  const newRound = cur.round > prev.round;
  const played = cur.lastPlay !== prev.lastPlay &&
    cur.lastTiles > 0;
  const drew = cur.lastPlay !== prev.lastPlay &&
    cur.lastTiles === 0 && cur.pool < prev.pool;
  /* NPC turns can land several plays in one poll: last_play
     only names the last, the table delta counts them all. */
  let placed = Math.max(played ? cur.lastTiles : 0,
                        cur.tableTiles - prev.tableTiles, 0);
  /* Round end re-deals and clears last_play/table, hiding the
     final play; the public event line still names it. */
  if (!placed && cur.events.some(
        e => e.includes('empties their rack') &&
             !prev.events.includes(e)))
    placed = 2;
  let delay = 0;
  if (placed > 0) {
    const n = Math.min(placed, 5);
    for (let i = 0; i < n; i++)
      tvPlaySound('tile', i * 130);
    delay = n * 130 + 120;
    const joker = cur.tableJokers > prev.tableJokers;
    const meld = cur.melded.some(
      (m, i) => m && !prev.melded[i]);
    if (joker) { tvPlaySound('joker', delay); delay += 350; }
    else if (meld) { tvPlaySound('meld', delay); delay += 450; }
  } else if (drew) {
    tvPlaySound('rkdraw');
    delay = 400;
  }
  if (won) { tvPlaySound('win', delay); return; }
  if (newRound) { tvPlaySound('rkround', delay); return; }
  if (!delay && b.phase === 'play' &&
      cur.current !== prev.current && prev.phase === 'play')
    tvPlaySound('turn');
}

function tvSpotsSummary(b) {
  const placedOf = p => (p.dogs || []).reduce(
    (s, d) => s + Object.keys(d.placed || {}).length, 0);
  return {
    names: (b.players || []).map(p => p.name),
    phase: b.phase, current: b.current_index,
    lastRoll: (b.last_roll || []).join(','),
    trick: b.trick ? b.trick.tile : null,
    players: (b.players || []).map(p => ({
      placed: placedOf(p),
      yard: (p.yard || []).length,
      scored: (p.scored || []).length,
    })),
  };
}
function tvSpotsSoundDiff(prev, b) {
  if (!prev) return;
  const cur = tvSpotsSummary(b);
  if (!tvSoundNamesSame(prev, cur) || prev.phase === 'lobby')
    return;
  const won = b.phase === 'game_end' && prev.phase !== 'game_end';
  const sum = (s, k) => s.players.reduce((a, p) => a + p[k], 0);
  const scoredUp = sum(cur, 'scored') > sum(prev, 'scored');
  /* Bust: a player's dice on dogs + yard wiped to zero with
     no dog scored and the turn passed on.  Scoring also
     clears placed dice, but scored goes up then. */
  const bust = !scoredUp && cur.players.some((p, i) =>
    p.placed + p.yard === 0 &&
    prev.players[i].placed + prev.players[i].yard > 0) &&
    cur.current !== prev.current;
  if (bust) { tvPlaySound('spotsbust'); return; }
  let delay = 0;
  if (cur.lastRoll && cur.lastRoll !== prev.lastRoll) {
    tvPlaySound('roll');
    delay = 700;
  }
  const placedUp = Math.max(
    0, sum(cur, 'placed') - sum(prev, 'placed'));
  const yardUp = Math.max(0, sum(cur, 'yard') - sum(prev, 'yard'));
  if (placedUp > 0) {
    const n = Math.min(placedUp, 4);
    for (let i = 0; i < n; i++)
      tvPlaySound('place', delay + i * 150);
    delay += n * 150 + 100;
  }
  if (yardUp > 0) {
    tvPlaySound('bury', delay);
    delay += 300;
  }
  if (scoredUp) {
    tvPlaySound('scored', delay);
    delay += 750;
  }
  if (won) { tvPlaySound('win', delay); return; }
  if (!delay && b.phase === 'playing' &&
      cur.current !== prev.current && prev.phase === 'playing')
    tvPlaySound('turn');
}

const TV_SOUND_DIFFS = {
  yahtzee: [tvYahtzeeSummary, tvYahtzeeSoundDiff],
  rummikub: [tvRummikubSummary, tvRummikubSoundDiff],
  spots: [tvSpotsSummary, tvSpotsSoundDiff],
};

function tvEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c =>
    ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;',
      "'": '&#39;'}[c]));
}

/* Same timeout discipline as the Mini App's window.apiJson
   (FB-0353): abort after 8s, retry a GET once, never retry a POST
   (a move may have landed — the poll shows the new state).  This
   page is not part of flip7.html, so it carries its own wrapper. */
async function tvApi(path, opts) {
  opts = opts || {};
  const method = opts.method || 'GET';
  for (let attempt = 0; ; attempt++) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    try {
      const r = await fetch(path, Object.assign({}, opts,
        {signal: ctrl.signal, cache: 'no-store'}));
      clearTimeout(timer);
      const data = await r.json();
      data._status = r.status;
      return data;
    } catch (e) {
      clearTimeout(timer);
      if (method !== 'GET' || attempt >= 1) throw e;
      await new Promise(res => setTimeout(res, 1000));
    }
  }
}

function tvPost(path, body) {
  return tvApi(path, {method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body)});
}

/* Flip 7 sprite maps (7x4), mirrored from the Mini App script.
   background-size is 700% 400% in CSS, so positions are % and the
   card scales with --cw (TV big, phone compact). */
const TV_F7_POS = {'0': [0,0], '1': [1,0], '10': [2,0], '11': [3,0],
  '12': [4,0], '2': [5,0], '+8': [6,0], '3': [0,1], '4': [1,1],
  '5': [2,1], '6': [3,1], '7': [4,1], '8': [5,1],
  'Second Chance': [6,1], '9': [0,2], 'back': [1,2], '+10': [2,2],
  '+2': [3,2], '+4': [4,2], '+6': [5,2], 'Freeze': [6,2],
  'Flip Three': [0,3], 'x2': [1,3]};
const TV_F7V_POS = {'zero': [0,0], '1': [1,0], '10': [2,0], '11': [3,0],
  '12': [4,0], '13': [5,0], 'lucky13': [6,0], '2': [0,1], '3': [1,1],
  '4': [2,1], '5': [3,1], '6': [4,1], '7': [5,1], 'unlucky7': [6,1],
  '8': [0,2], '9': [1,2], 'back': [2,2], '-10': [3,2], '-2': [4,2],
  '-4': [5,2], '-6': [6,2], '-8': [0,3], '÷2': [1,3],
  'Discard': [2,3], 'Flip Four!': [3,3], 'Just One More!': [4,3],
  'Steal': [5,3], 'Swap': [6,3]};
const TV_F7V_LABEL = {'zero': 'The Zero', 'unlucky7': 'Unlucky 7',
                   'lucky13': 'Lucky 13'};

function tvCardHtml(face, mode, cls, choice) {
  const revenge = mode === 'revenge';
  const pos = (revenge ? TV_F7V_POS : TV_F7_POS)[String(face)] ||
              (revenge ? [2,2] : [1,2]);
  const label = TV_F7V_LABEL[String(face)] || String(face);
  return '<div class="fcard' + (revenge ? ' revenge' : '') +
    (cls ? ' ' + cls : '') + '" title="' + tvEsc(label) + '"' +
    (choice ? ' data-choice="' + tvEsc(choice) + '"' : '') +
    ' style="background-position:' + (pos[0] / 6 * 100) + '% ' +
    (pos[1] / 3 * 100) + '%"></div>';
}

function tvTokensOf(p) {  // face-up card tokens, mirroring game.py
  const specials = [...(p.specials || [])], tokens = [];
  [...p.numbers].sort((a, b) => a - b).forEach(v => {
    const sp = specials.find(x =>
      ({zero: 0, unlucky7: 7, lucky13: 13})[x] === v);
    if (sp) { specials.splice(specials.indexOf(sp), 1); tokens.push(sp); }
    else tokens.push('n' + v);
  });
  [...p.modifiers].sort((a, b) => {
    const rank = m => (m === 'x2' || m === '÷2') ? 999 : parseInt(m);
    return rank(a) - rank(b);
  }).forEach(m => tokens.push(m === '÷2' ? 'mdiv2' : 'm' + m));
  return tokens;
}

function tvTokenFace(token) {
  if (TV_F7V_LABEL[token]) return token;
  if (token[0] === 'n') return token.slice(1);
  if (token === 'mdiv2') return '÷2';
  if (token[0] === 'm') return token.slice(1);
  return token;
}

function tvHandScore(p) {  // hypothetical hand if stayed now; bust = 0
  if (p.status === 'busted') return 0;
  let t = (p.numbers || []).reduce((a, b) => a + b, 0);
  const mods = p.modifiers || [];
  if ((p.specials || []).length ||
      mods.some(m => m[0] === '-' || m === '÷2')) {
    if ((p.specials || []).includes('zero') && p.numbers.length !== 7)
      return 0;
    if (mods.includes('÷2')) t = Math.floor(t / 2);
    t -= mods.filter(m => m[0] === '-')
             .reduce((a, m) => a - parseInt(m), 0);
    t = Math.max(0, t);
  } else {
    if (mods.includes('x2')) t *= 2;
    t += mods.filter(m => m[0] === '+')
             .reduce((a, m) => a + parseInt(m.slice(1)), 0);
  }
  if (p.numbers.length === 7) t += 15;
  return t;
}

function tvNewIdx(prev, keys) {  // multiset diff: indices of new cards
  const pool = [...prev], out = new Set();
  keys.forEach((k, i) => {
    const j = pool.indexOf(k);
    if (j >= 0) pool.splice(j, 1); else out.add(i);
  });
  return out;
}

function tvJoinUrl() {
  return location.origin + '/tv?room=' + TV.room;
}

/* TV screen layout (Albert, 2026-12-24): a TV does not scroll.
   Lobby = QR side panel big; once started the side panel hides
   and the board maximises into the full viewport box, scaled to
   fit width AND height (centred).  Phone view never fits/scales:
   it scrolls and controls as before. */
function tvApplyScreenClass(b) {
  const started = TV.tvMode && b && b.phase !== 'lobby';
  document.body.classList.toggle('tv-screen', TV.tvMode);
  document.body.classList.toggle('tv-started', !!started);
  document.body.classList.toggle('tv-lobby', TV.tvMode && !started);
  // Same theme key as the picker, including direct QR joins.
  document.body.dataset.game = (b && b.game_key) || 'games';
  document.body.classList.toggle('tv-generic',
    !!(b && b.game_key && b.game_key !== 'games'));
}

function tvScheduleFit() {
  if (!TV.tvMode) return;
  clearTimeout(TV.fitTimer);
  TV.fitTimer = setTimeout(tvFit, 60);
}

/* Measure the iframe's real content box (same-origin): widest /
   lowest non-fixed child of body, plus body padding.  scrollHeight
   alone cannot shrink below the iframe's own height. */
function tvFrameContentSize(frame) {
  const doc = frame.contentDocument;
  if (!doc || !doc.body) return null;
  const win = frame.contentWindow;
  if (win && (win.scrollX || win.scrollY)) win.scrollTo(0, 0);
  let w = 0, h = 0;
  for (const el of doc.body.children) {
    const pos = win.getComputedStyle(el).position;
    if (pos === 'fixed') continue;  // overlays/popups, not board
    if (!el.offsetWidth && !el.offsetHeight) continue;
    // Layout box, not getBoundingClientRect: rects include
    // animation transforms (placement pop/bump overshoot), so
    // measuring them refits mid-animation and the board
    // shrinks then zooms back (Albert, 2026-12-24).
    let x = 0, y = 0, node = el;
    while (node && node !== doc.body) {
      x += node.offsetLeft || 0;
      y += node.offsetTop || 0;
      node = node.offsetParent;
    }
    w = Math.max(w, x + el.offsetWidth);
    h = Math.max(h, y + el.offsetHeight);
  }
  if (!h) h = doc.documentElement.scrollHeight;
  return {w: Math.ceil(w) + 12, h: Math.ceil(h) + 12};
}

function tvFit() {
  if (!TV.tvMode) return;
  const boardEl = document.getElementById('board');
  if (!boardEl || boardEl.classList.contains('hidden')) return;
  const availW = boardEl.clientWidth, availH = boardEl.clientHeight;
  if (!availW || !availH) return;
  // Logical layout width: wide enough that boards use the TV's
  // width (grids spread out, height drops), capped so text does
  // not get tiny when scaled; scale then maximises into the box.
  const logicalW = Math.max(860, Math.min(1500, availW));
  const frame = document.getElementById('gameframe');
  const inner = document.getElementById('fitinner');
  let el = null, contentW = logicalW, contentH = 0;
  if (frame) {
    frame.style.width = logicalW + 'px';
    const size = tvFrameContentSize(frame);
    if (!size) { tvScheduleFit(); return; }
    contentW = Math.max(logicalW, size.w);
    contentH = size.h;
    frame.style.height = contentH + 'px';
    el = frame;
  } else if (inner) {
    inner.style.width = logicalW + 'px';
    // Layout height, NOT scrollHeight: transformed animation
    // overflow (bust stamp scale(2.6), seat shake, card-in)
    // inflates scrollHeight mid-animation and the board would
    // shrink then zoom back (Albert, 2026-12-24).
    contentH = inner.offsetHeight + 6;
    el = inner;
  } else {
    return;
  }
  if (!contentH) { tvScheduleFit(); return; }
  const scale = Math.min(availW / contentW, availH / contentH);
  const x = Math.max(0, (availW - contentW * scale) / 2);
  const y = Math.max(0, (availH - contentH * scale) / 2);
  const transform = 'translate(' + x.toFixed(1) + 'px,' +
    y.toFixed(1) + 'px) scale(' + scale.toFixed(4) + ')';
  if (el.style.transform !== transform)
    el.style.transform = transform;
  TV.fitInfo = {scale: scale, contentW: contentW,
                contentH: contentH, availW: availW, availH: availH,
                phase: TV.board ? TV.board.phase : null};
  window.__tvFit = TV.fitInfo;  // proof/assertion hook
}

function tvChooserIndex(b) {
  if (!b.pending_action) return null;
  const i = b.players.findIndex(
    p => p.user_id === b.pending_action.chooser_id);
  return i >= 0 ? i : null;
}

function tvSeatHtml(p, i, b) {
  const isTurn = b.phase === 'playing' && i === b.current_index;
  const isMe = !TV.tvMode && b.me === i;
  const pa = b.pending_action;
  const iAmChooser = pa && !TV.tvMode && b.me !== null &&
                     tvChooserIndex(b) === b.me;
  const targetable = iAmChooser && pa.step !== 'card' &&
                     (pa.targets || []).includes(i);
  const options = (iAmChooser && pa.step === 'card') ? (pa.options || [])
                                                     : [];
  const tokens = tvTokensOf(p);
  const cards = tokens.map(t => ({v: tvTokenFace(t), token: t}));
  if (p.second_chance) cards.push({v: 'Second Chance', token: 'sc'});
  const keys = cards.map(c => c.token);
  const fresh = TV.prevPiles
    ? tvNewIdx(TV.prevPiles[i] || [], keys) : new Set();
  const bustFx = p.status === 'busted' &&
                 (TV.bustFx[i] || 0) > Date.now();
  // Both copies of the duplicated number stay in the pile
  // (game.py) — outline them while the bust effect runs.
  const dupFaces = new Set();
  if (bustFx) {
    const counts = {};
    (p.numbers || []).forEach(v => { counts[v] = (counts[v] || 0) + 1; });
    Object.keys(counts).forEach(v => {
      if (counts[v] > 1) {
        dupFaces.add(String(v));
        const sp = ({'0': 'zero', '7': 'unlucky7',
                     '13': 'lucky13'})[v];
        if (sp) dupFaces.add(sp);
      }
    });
  }
  const pile = cards.map((c, ci) => {
    const cls = [];
    if (fresh.has(ci)) cls.push('card-in');
    // Stayed: last card turned 90deg, the classic table signal.
    if (p.status === 'stayed' && ci === cards.length - 1) {
      cls.push('stayed-card');
      if ((TV.justStayed || []).includes(i)) cls.push('stay-turn');
    }
    if (dupFaces.has(String(c.v))) cls.push('dup-fx');
    const choice = i + ':' + c.token;
    const clickable = options.some(o => o[0] === i && o[1] === c.token);
    if (clickable) cls.push('clickable');
    if (pa && pa.first && pa.first[0] === i && pa.first[1] === c.token)
      cls.push('selected');
    return tvCardHtml(c.v, b.mode, cls.join(' '),
                    clickable ? choice : null);
  }).join('') || '<span class="note">' +
    (b.phase === 'lobby' ? 'waiting…' : 'no cards') + '</span>';
  const flipping = b.flip3 && b.flip3.target_index === i;
  let badges = '';
  if (i === b.dealer_index) badges += '<span class="badge">🎩 Dealer</span>';
  if (isTurn) badges += '<span class="badge turn">▶ Turn</span>';
  if (isMe) badges += '<span class="badge">👤 You</span>';
  if (flipping) badges += '<span class="badge">🎲 Flipping ' +
    b.flip3.remaining + '…</span>';
  if (p.status !== 'active')
    badges += '<span class="badge">' + tvEsc(p.status) + '</span>';
  const hs = tvHandScore(p);
  const handline = b.phase === 'lobby' ? '' :
    '<div class="handline">Hand <b>' + hs + '</b> → total <b>' +
    (p.total + hs) + '</b>' +
    (p.status === 'busted' ? ' (bust: hand 0)' : '') +
    (p.last_round !== null && p.last_round !== undefined
      ? ' · last round +' + p.last_round : '') + '</div>';
  return '<section class="seat ' + tvEsc(p.status) +
    (isTurn ? ' current' : '') + (isMe ? ' me' : '') +
    (bustFx ? ' bust-fx' : '') +
    (targetable ? ' targetable' : '') + '" data-seat="' + i + '">' +
    (bustFx ? '<div class="bust-stamp">💥 BUST</div>' : '') +
    '<div class="seat-head"><span class="avatar">' +
    tvEsc((p.name || '?').slice(0, 1).toUpperCase()) + '</span>' +
    tvEsc(p.name) + badges +
    '<span class="score">' + p.total + '</span></div>' +
    '<div class="pile">' + pile + '</div>' + handline +
    '</section>';
}

/* New cards fly from the deck pile to their seat (hand→board
   standard); pop-in (.card-in) where there is no deck on screen.
   Diffed only — a poll re-render with the same board never
   re-animates, and the first render animates nothing. */
function tvFlyNewCards(deckRect) {
  if (!deckRect) return;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.querySelectorAll('#board .card-in').forEach(el => {
    const dest = el.getBoundingClientRect();
    if (!dest.width) return;
    const clone = el.cloneNode();
    clone.classList.remove('card-in');
    clone.classList.add('fxflight');
    clone.style.position = 'fixed';  // never a layout flex item
    clone.style.left = deckRect.left + 'px';
    clone.style.top = deckRect.top + 'px';
    clone.style.width = deckRect.width + 'px';
    clone.style.height = deckRect.height + 'px';
    document.body.appendChild(clone);
    el.style.visibility = 'hidden';
    requestAnimationFrame(() => {
      clone.style.transform = 'translate(' +
        (dest.left - deckRect.left) + 'px,' +
        (dest.top - deckRect.top) + 'px) scale(' +
        (dest.width / deckRect.width) + ')';
      clone.style.transformOrigin = 'top left';
    });
    setTimeout(() => {
      clone.remove();
      el.style.visibility = '';
    }, 600);
  });
}

function tvRenderBoard(b) {
  const json = JSON.stringify(b);
  if (json === TV.lastJson) {  // unchanged poll: no flicker
    tvScheduleFit();
    return;
  }
  const deckEl = document.querySelector('#board .deckpile .fcard');
  const deckRect = deckEl ? deckEl.getBoundingClientRect() : null;
  TV.lastJson = json;
  let html = '';
  if (b.phase === 'bust_hold') {
    html += '<div class="banner bust-banner">💥 ' +
      (b.bust_all ? 'EVERYONE BUSTED!'
                  : tvEsc(TV.bustNames.join(' & ')) + ' BUSTED!') +
      '</div>';
  } else if (b.phase === 'game_end') {
    const w = b.players.find(p => p.user_id === b.winner_id);
    html += '<div class="banner">🏆 ' + tvEsc(w ? w.name : '?') +
            ' wins!</div>';
  } else if (b.phase === 'round_end') {
    html += '<div class="banner">Round scored!</div>';
  } else if (b.phase === 'lobby') {
    html += '<div class="banner">🪑 Lobby — ' + b.players.length +
      '/' + b.max_players + ' seated' +
      (b.mode === 'revenge' ? ' · 😈 Revenge' : '') + '</div>';
  }
  if (b.phase !== 'lobby') {
    html += '<div class="deckpile">' + tvCardHtml('back', b.mode) +
      '<div><b>Deck</b> ×' + b.deck_count + '<br><span class="note">' +
      'Round ' + b.round + ' · Dealer ' + tvEsc(b.dealer || '—') +
      ' · first to 200</span></div></div>';
  }
  html += '<div class="seats' +
    (b.phase === 'lobby' ? ' lobby' : '') + '">' +
    b.players.map((p, i) => tvSeatHtml(p, i, b)).join('') + '</div>';
  if (!b.players.length)
    html += '<div class="banner">📱 Scan the QR code to join!</div>';
  // #fitinner is the TV fit-scale target; plain wrapper on phone.
  document.getElementById('board').innerHTML =
    '<div id="fitinner">' + html + '</div>';
  tvFit();
  TV.prevPiles = b.players.map(p => {
    const t = tvTokensOf(p);
    if (p.second_chance) t.push('sc');
    return t;
  });
  tvFlyNewCards(deckRect);
}

function tvRenderHeader(b) {
  document.getElementById('title').textContent =
    b.mode === 'revenge' ? '📺 Flip 7 Revenge' : '📺 Flip 7';
  const chip = document.getElementById('roomchip');
  chip.textContent = 'Room ' + TV.room;
  chip.classList.remove('hidden');
  const t = document.getElementById('turn');
  const pa = b.pending_action;
  if (b.flip3) {
    const tgt = b.players[b.flip3.target_index];
    t.textContent = '🎲 ' + (tgt ? tgt.name : '?') + ' is flipping…';
  } else if (pa) {
    const ci = tvChooserIndex(b);
    const who = ci !== null ? b.players[ci].name : '?';
    t.textContent = (!TV.tvMode && b.me !== null && ci === b.me)
      ? '❓ ' + pa.action + ': tap ' +
        (pa.step === 'card' ? 'a card' : 'a player')
      : '❓ ' + who + ' is resolving ' + pa.action + ' — choosing ' +
        (pa.step === 'card' ? 'a card' : 'a player');
  } else if (b.phase === 'playing') {
    const cur = b.players[b.current_index];
    t.textContent = !TV.tvMode && b.me === b.current_index
      ? '👉 Your turn — Hit or Stay?'
      : '👉 ' + (cur ? cur.name : '?') + "'s turn";
  } else if (b.phase === 'lobby') {
    t.textContent = b.players.length < 2
      ? '🪑 Waiting for players…' : '🪑 Ready — anyone can start';
  } else if (b.phase === 'bust_hold') {
    t.textContent = '💥 ' + TV.bustNames.join(' & ') +
      ' busted — 0 this round';
  } else if (b.phase === 'round_end') {
    t.textContent = '✅ Round scored';
  } else if (b.phase === 'game_end') {
    t.textContent = '🏆 Game over';
  } else {
    t.textContent = '';
  }
  const ev = (b.events || []).slice(TV.tvMode ? -1 : -3);
  document.getElementById('events').innerHTML =
    (TV.connErr
      ? '<div>⏳ caricamento… riprovo tra pochi secondi.</div>' : '') +
    ev.map(e => '<div>' + tvEsc(e) + '</div>').join('');
}

function tvRenderSide(b) {
  const me = b.me !== null && !TV.tvMode;
  const myTurn = me && b.phase === 'playing' && !b.pending_action &&
                 b.current_index === b.me;
  const cur = b.players[b.current_index];
  const zeroForced = !!(cur && (cur.specials || []).includes('zero'));
  const sig = [b.phase, b.me, TV.tvMode, b.join_open, b.players.length,
               myTurn, zeroForced, b.mode, TV.busy,
               b.pending_action ? b.pending_action.action : ''].join('|');
  if (sig === TV.sideSig) return;
  TV.sideSig = sig;
  const side = document.getElementById('side');
  const nameInput = document.getElementById('nameinput');
  const typedName = nameInput ? nameInput.value : '';
  const hadFocus = nameInput && document.activeElement === nameInput;
  side.classList.toggle('small', b.phase !== 'lobby');
  let html = '';
  if (b.phase === 'lobby')
    html += '<h2>📱 Scan to join</h2>';
  html += '<img id="qr" alt="QR code to join room ' + tvEsc(TV.room) +
    '" src="/api/tv/qr?u=' + encodeURIComponent(tvJoinUrl()) + '">' +
    '<div id="code">' + tvEsc(TV.room) + '</div>' +
    '<div id="joinurl">' + tvEsc(tvJoinUrl()) + '</div>' +
    '<div id="sideerr" role="alert"></div><div id="controls">';
  if (me && b.phase === 'lobby') {
    html += '<button id="startbtn" type="button"' +
      (b.players.length < 2 || TV.busy ? ' disabled' : '') +
      '>▶️ Start game (' + b.players.length + ' players)</button>' +
      '<button id="revengebtn" class="ghost" type="button"' +
      (TV.busy ? ' disabled' : '') + '>' +
      (b.mode === 'revenge' ? '😈 Revenge: ON (tap for classic)'
                            : '😈 Revenge: off (tap for With a Vengeance)') +
      '</button>';
  } else if (myTurn) {
    html += '<div class="row"><button id="hitbtn" type="button"' +
      (TV.busy ? ' disabled' : '') + '>🎴 Hit' +
      (zeroForced ? ' (The Zero forces it)' : '') + '</button>' +
      (zeroForced ? '' :
        '<button id="staybtn" type="button"' +
        (TV.busy ? ' disabled' : '') + '>✅ Stay</button>') +
      '</div>';
  } else if (me && b.phase === 'round_end') {
    html += '<button id="nextbtn" type="button"' +
      (TV.busy ? ' disabled' : '') + '>▶️ Next round</button>';
  } else if (me && b.phase === 'game_end') {
    html += '<button id="rematchbtn" type="button"' +
      (TV.busy ? ' disabled' : '') + '>🔄 Rematch</button>';
  } else if (!me && b.me === null && b.join_open && !TV.tvMode) {
    html += '<input id="nameinput" type="text" maxlength="24" ' +
      'placeholder="Your name" autocomplete="name" value="' +
      tvEsc(typedName || localStorage.getItem('tv_name') || '') + '">' +
      '<button id="joinroom" type="button"' +
      (TV.busy ? ' disabled' : '') + '>🙋 Join game</button>';
  } else if (!TV.tvMode && b.me === null && !b.join_open &&
             b.phase !== 'lobby') {
    html += '<p class="note">👁 Spectating — view only. ' +
      'Joining opens again in the next lobby.</p>';
  } else if (me && b.pending_action &&
             tvChooserIndex(b) === b.me) {
    html += '<p class="note">❓ Tap ' +
      (b.pending_action.step === 'card' ? 'a card on the board'
                                        : 'a player on the board') +
      ' for <b>' + tvEsc(b.pending_action.action) + '</b>.</p>';
  }
  html += '</div>';
  html += '<button class="toggle" id="viewtoggle" type="button">' +
    (TV.tvMode
      ? (b.me !== null ? '🎮 Back to my seat'
                       : '🎮 Join as a player on this screen')
      : '📺 This screen is the TV') + '</button>';
  side.innerHTML = html;
  if (hadFocus) {
    const ni = document.getElementById('nameinput');
    if (ni) { ni.focus(); ni.setSelectionRange(ni.value.length,
                                                ni.value.length); }
  }
}

/* Generic games: board = existing Mini App page in an iframe
   (shim in flip7.html fakes Telegram identity + rewrites its
   /api/<game>/* calls to /api/tv/*).  TV spectator gets no token
   (public board only, pointer-events off); a seated phone gets
   its token/pid/name so its private hand renders there. */
function tvFrameSrc(b) {
  const seated = !TV.tvMode && b.me !== null && TV.token;
  let src = '/?app=' + encodeURIComponent(b.web_module + b.chat_id) +
    '&tvroom=' + encodeURIComponent(TV.room) +
    '&tvgame=' + encodeURIComponent(b.game_key);
  if (seated) {
    const me = b.players[b.me] || {};
    src += '&tvtoken=' + encodeURIComponent(TV.token) +
      '&tvpid=' + encodeURIComponent(me.user_id || '') +
      '&tvname=' + encodeURIComponent(me.name || '');
  } else {
    src += '&tvspec=1';
  }
  return src;
}

function tvRenderGeneric(b) {
  document.getElementById('title').textContent = b.game_name;
  const chip = document.getElementById('roomchip');
  chip.textContent = 'Room ' + TV.room;
  chip.classList.remove('hidden');
  const t = document.getElementById('turn');
  const actorIdx = (b.actor !== null && b.actor !== undefined)
    ? b.actor : b.tv_actor;
  const actor = (actorIdx !== null && actorIdx !== undefined)
    ? b.players[actorIdx] : null;
  if (b.phase === 'lobby') {
    t.textContent = b.players.length < b.min_players
      ? '🪑 Waiting for players (' + b.players.length + '/' +
        b.min_players + ' minimum)…'
      : '🪑 Ready — start from a phone';
  } else if (!TV.tvMode && b.me !== null && actorIdx === b.me) {
    t.textContent = '👉 Your turn';
  } else if (actor) {
    t.textContent = '👉 ' + actor.name + "'s turn";
  } else if (String(b.phase).includes('end') ||
             b.phase === 'won' || b.phase === 'lost') {
    t.textContent = '🏆 Game over';
  } else {
    t.textContent = '';
  }
  // The inner Mini App h1 is hidden in TV views (one title only);
  // carry the few non-turn suffixes it used to show here instead.
  if (b.phase !== 'lobby' && t.textContent) {
    const extra = [];
    if (b.final_round) extra.push('final round!');
    if (b.rounds && b.round)
      extra.push('round ' + b.round + '/' + b.rounds);
    if (b.closed) extra.push('closed — finish the round');
    if (extra.length) {
      TV.turnExtra = extra.join(' · ');  // waitbar sub-line
      t.textContent += ' · ' + TV.turnExtra;
    }
  }
  const ev = (b.events || []).slice(TV.tvMode ? -1 : -3);
  document.getElementById('events').innerHTML =
    (TV.connErr
      ? '<div>⏳ caricamento… riprovo tra pochi secondi.</div>' : '') +
    ev.map(e => '<div>' + tvEsc(e) + '</div>').join('');
  // Iframe board: recreate only when identity/game changes
  // (join, view toggle) — polls must not reload the game UI.
  const src = tvFrameSrc(b);
  const boardEl = document.getElementById('board');
  if (src !== TV.frameSrc) {
    TV.frameSrc = src;
    if (TV.frameObserver) { TV.frameObserver.disconnect();
                            TV.frameObserver = null; }
    boardEl.innerHTML = '<iframe id="gameframe" title="' +
      tvEsc(b.game_name) + ' board" src="' + tvEsc(src) + '"></iframe>';
    const fresh = document.getElementById('gameframe');
    if (fresh) fresh.addEventListener('load', () => {
      // Refit when the game UI inside changes (poll renders,
      // images landing) — debounced in tvScheduleFit, and the
      // transform only changes when the scale really does.
      try {
        const doc = fresh.contentDocument;
        if (doc && doc.body && TV.tvMode) {
          TV.frameObserver = new MutationObserver(tvScheduleFit);
          TV.frameObserver.observe(doc.body,
            {childList: true, subtree: true, attributes: true,
             attributeFilter: ['style', 'class']});
          doc.addEventListener('load', tvScheduleFit, true);
        }
      } catch (e) { /* same-origin; poll refit still covers us */ }
      tvFit();
    });
  }
  const frame = document.getElementById('gameframe');
  if (frame)
    frame.classList.toggle('spectator', TV.tvMode || b.me === null);
  tvRenderSideGeneric(b);
  tvScheduleFit();
}

function tvRenderSideGeneric(b) {
  const me = b.me !== null && !TV.tvMode;
  const names = b.players.map(p => p.name).join(',');
  const sig = ['generic', b.phase, b.me, TV.tvMode, b.join_open,
               names, TV.busy].join('|');
  if (sig === TV.sideSig) return;
  TV.sideSig = sig;
  const side = document.getElementById('side');
  const nameInput = document.getElementById('nameinput');
  const typedName = nameInput ? nameInput.value : '';
  const hadFocus = nameInput && document.activeElement === nameInput;
  side.classList.toggle('small', b.phase !== 'lobby');
  let html = '';
  if (b.phase === 'lobby')
    html += '<h2>📱 Scan to join</h2>';
  html += '<img id="qr" alt="QR code to join room ' + tvEsc(TV.room) +
    '" src="/api/tv/qr?u=' + encodeURIComponent(tvJoinUrl()) + '">' +
    '<div id="code">' + tvEsc(TV.room) + '</div>' +
    '<div id="joinurl">' + tvEsc(tvJoinUrl()) + '</div>';
  if (b.players.length)
    html += '<ul id="joined">' + b.players.map((p, i) =>
      '<li>' + tvEsc(p.name) +
      (p.npc ? ' 🤖' : '') +
      (!TV.tvMode && b.me === i ? ' (you)' : '') + '</li>').join('') +
      '</ul>';
  html += '<div id="sideerr" role="alert"></div><div id="controls">';
  if (!me && b.me === null && b.join_open && !TV.tvMode) {
    html += '<input id="nameinput" type="text" maxlength="24" ' +
      'placeholder="Your name" autocomplete="name" value="' +
      tvEsc(typedName || localStorage.getItem('tv_name') || '') + '">' +
      '<button id="joinroom" type="button"' +
      (TV.busy ? ' disabled' : '') + '>🙋 Join game</button>';
  } else if (me && b.phase === 'lobby') {
    html += '<p class="note">▶️ Start, options and NPCs are in the ' +
      'game lobby below.</p>';
    if (b.players.length < b.max_players)
      html += '<button id="npcbtn" class="ghost" type="button"' +
        (TV.busy ? ' disabled' : '') +
        '>🤖 Add NPC (plays by itself)</button>';
  } else if (!TV.tvMode && b.me === null && !b.join_open &&
             b.phase !== 'lobby') {
    html += '<p class="note">👁 Spectating — view only. ' +
      'Joining opens again in the next lobby.</p>';
  }
  html += '</div>';
  html += '<button class="toggle" id="viewtoggle" type="button">' +
    (TV.tvMode
      ? (b.me !== null ? '🎮 Back to my seat'
                       : '🎮 Join as a player on this screen')
      : '📺 This screen is the TV') + '</button>';
  side.innerHTML = html;
  if (hadFocus) {
    const ni = document.getElementById('nameinput');
    if (ni) { ni.focus(); ni.setSelectionRange(ni.value.length,
                                                ni.value.length); }
  }
}

/* Waiting-on bar (Albert, 2026-12-24).  Server normalises who
   must act (tv_waiting: actor + kind + pending card/label);
   derive locally as fallback for older payloads.  Phone: YOUR
   TURN is unmissable (pulsing banner, edge glow, title, vibrate
   on the transition into your turn); otherwise calm "waiting on
   X".  TV: big waiting-on + the pending Flip 7 card large. */
function tvWaitingOf(b) {
  if (b.tv_waiting) return b.tv_waiting;
  if (!b.players || !b.players.length || b.phase === 'lobby')
    return null;
  if (b.game_key === 'games' || !b.game_key) {
    if (b.pending_action)
      return {actor: tvChooserIndex(b), kind: 'choice',
              card: b.pending_action.action,
              step: b.pending_action.step || 'target'};
    if (b.flip3)
      return {actor: b.flip3.target_index, kind: 'flip',
              card: b.mode === 'revenge' ? 'Flip Four!' : 'Flip Three',
              remaining: b.flip3.remaining};
    if (b.phase !== 'playing') return null;
    return {actor: b.current_index, kind: 'turn'};
  }
  const idx = (b.actor !== null && b.actor !== undefined)
    ? b.actor : b.tv_actor;
  return (idx === null || idx === undefined)
    ? null : {actor: idx, kind: 'turn'};
}

function tvRenderWaiting(b) {
  const bar = document.getElementById('waitbar');
  const w = tvWaitingOf(b);
  const who = w && w.actor !== null && w.actor !== undefined
    ? b.players[w.actor] : null;
  if (!w || !who) {
    bar.classList.add('hidden');
    bar.innerHTML = '';
    document.body.classList.remove('wait-on', 'my-turn');
    TV.waitKey = '';
    return;
  }
  const mine = !TV.tvMode && b.me !== null && w.actor === b.me &&
               w.kind !== 'flip';
  const key = [w.actor, w.kind, w.card || w.label || ''].join('|');
  if (mine && TV.waitKey !== key && navigator.vibrate) {
    try { navigator.vibrate([90, 50, 90]); } catch (e) { /* no-op */ }
  }
  TV.waitKey = key;
  document.body.classList.add('wait-on');
  document.body.classList.toggle('my-turn', mine);
  let headline, sub = '';
  if (w.kind === 'flip') {
    headline = mine || (!TV.tvMode && b.me === w.actor)
      ? '🎲 You are flipping…' : '🎲 ' + who.name + ' is flipping…';
    sub = (w.card || '') +
      (w.remaining ? ' · ' + w.remaining + ' to go' : '');
  } else if (mine) {
    headline = '👉 YOUR TURN';
    sub = w.kind === 'choice'
      ? (w.card ? w.card + ' — ' : '') +
        (w.step === 'card' ? 'tap a card' : 'tap a player')
      : (b.game_key === 'games' || !b.game_key
          ? 'Hit or Stay?' : 'Play from your phone');
  } else {
    headline = '⏳ Waiting on ' + who.name;
    sub = w.kind === 'choice'
      ? (w.card
          ? w.card + ' — choosing ' +
            (w.step === 'card' ? 'a card' : 'who gets it')
          : (w.label || 'choosing…'))
      : '';
  }
  if (TV.turnExtra)
    sub = sub ? sub + ' · ' + TV.turnExtra : TV.turnExtra;
  const cardHtml = (w.card && (b.game_key === 'games' || !b.game_key))
    ? '<div class="waitcard">' +
      tvCardHtml(w.card, b.mode, 'card-in') + '</div>' : '';
  const html = cardHtml + '<div><div class="wait-who">' +
    tvEsc(headline) + '</div>' +
    (sub ? '<div class="wait-sub">' + tvEsc(sub) + '</div>' : '') +
    '</div>';
  if (bar.innerHTML !== html) bar.innerHTML = html;
  bar.classList.remove('hidden');
  const base = 'TV mode — ' + (b.game_name || 'Flip 7') +
               ' · Room ' + TV.room;
  const title = mine ? '👉 Your turn · Room ' + TV.room : base;
  if (document.title !== title) document.title = title;
  window.__tvWaiting = {actor: w.actor, kind: w.kind,
                        card: w.card || null, mine: mine,
                        headline: headline};  // proof hook
}

function tvRenderNow(b) {
  if (TV.board && TV.board.game_key !== b.game_key) {
    TV.sideSig = TV.lastJson = TV.frameSrc = '';
    if (TV.frameObserver) TV.frameObserver.disconnect();
    TV.frameObserver = null;
    hostDialog.close();
  }
  TV.board = b;
  TV.turnExtra = '';
  tvApplyScreenClass(b);
  if (TV.hostToken) tvRenderHost(b);
  if (b.game_key && b.game_key !== 'games') {
    tvRenderGeneric(b);
  } else {
    tvRenderHeader(b);
    tvRenderBoard(b);
    tvRenderSide(b);
  }
  tvRenderWaiting(b);
  tvScheduleFit();
}

/* Strip an expired bust effect from the live DOM (an unchanged
   poll never re-renders, so the class would otherwise stick). */
function tvClearBustFx() {
  const live = Object.values(TV.bustFx)
    .some(t => t > Date.now());
  if (live) {  // a later bust restarted the effect
    setTimeout(tvClearBustFx, 400);
    return;
  }
  document.querySelectorAll('#board .seat.bust-fx').forEach(el => {
    el.classList.remove('bust-fx');
    const stamp = el.querySelector('.bust-stamp');
    if (stamp) stamp.remove();
  });
  document.querySelectorAll('#board .fcard.dup-fx')
    .forEach(el => el.classList.remove('dup-fx'));
  window.__tvBust = null;  // proof hook
}

function tvRender(b) {
  const flip7 = !b.game_key || b.game_key === 'games';
  tvSoundToggleUi(b);
  if (!flip7) {
    TV.prevStatus = null;
    TV.prevNames = null;
    TV.justStayed = [];
    TV.prevSound = null;
    const snd = TV_SOUND_DIFFS[b.game_key];
    if (snd && TV.tvMode) {
      const prev = TV.prevSoundGen &&
        TV.prevSoundGen.key === b.game_key
        ? TV.prevSoundGen.summary : null;
      snd[1](prev, b);
      TV.prevSoundGen = {key: b.game_key, summary: snd[0](b)};
    } else {
      TV.prevSoundGen = null;
    }
    tvRenderNow(b);
    return;
  }
  TV.prevSoundGen = null;
  // Inside a bust hold: queue the newest board (poll, or a next
  // round tapped on a phone) and keep showing the bust frame.
  if (TV.bustHoldUntil > Date.now()) {
    TV.board = b;
    TV.heldBoard = b;
    return;
  }
  const names = (b.players || []).map(p => p.name);
  const sameSeats = TV.prevStatus &&
    TV.prevStatus.length === names.length &&
    TV.prevNames.every((n, i) => n === names[i]);
  const seq = b.bust_seq || 0;
  const seqJumped = TV.prevBustSeq !== null && seq > TV.prevBustSeq;
  const snap = b.round_end_snapshot;
  // Round-ending bust: the engine already dealt the next round
  // (or ended the game), so the bust is only in the snapshot.
  const roundBust = seqJumped && snap && snap.seq === seq &&
    (b.round > snap.round || b.phase === 'game_end') &&
    snap.players.length === names.length;
  TV.prevBustSeq = seq;
  if (roundBust) {
    const seats = snap.players.map((p, i) => i).filter(i =>
      snap.players[i].status === 'busted' &&
      snap.players[i].bust_seq === seq);
    const stamp = seats.length ? seats
      : snap.players.map((p, i) => i).filter(i =>
          snap.players[i].status === 'busted');
    TV.prevStatus = snap.players.map(p => p.status);
    TV.prevNames = names;
    /* Bust sound with the stamp; prevSound becomes the held
       snapshot so the post-hold board diffs against it (win
       fanfare / next-round deal, no duplicate bust). */
    if (TV.prevSound) tvPlaySound('bust');
    TV.prevSound = tvSoundSummary({
      players: snap.players, phase: 'bust_hold',
      round: snap.round, current_index: b.current_index,
      winner_id: null, pending_action: null,
      round_end_snapshot: snap});
    TV.bustNames = stamp.map(i => names[i]);
    window.__tvBust = {seats: stamp, names: TV.bustNames,
                       held: false, all: !!snap.all_busted};
    if (!TV.tvMode) {  // phone: no hold, controls stay live
      if (b.me !== null && stamp.includes(b.me) &&
          navigator.vibrate) {
        try { navigator.vibrate([160, 60, 160]); }
        catch (e) { /* no-op */ }
      }
      tvRenderNow(b);
      return;
    }
    const expiry = Date.now() + TV_BUST_FX_MS;
    stamp.forEach(i => { TV.bustFx[i] = expiry; });
    setTimeout(tvClearBustFx, TV_BUST_FX_MS + 60);
    const hold = JSON.parse(JSON.stringify(b));
    hold.phase = 'bust_hold';
    hold.round = snap.round;
    hold.dealer = snap.dealer || hold.dealer;
    if (snap.dealer_index !== undefined)
      hold.dealer_index = snap.dealer_index;
    hold.deck_count = snap.deck_count;
    hold.events = [];
    hold.bust_all = !!snap.all_busted;
    hold.pending_action = null;
    hold.flip3 = null;
    delete hold.tv_waiting;
    hold.players = b.players.map((p, i) => Object.assign({}, p, {
      status: snap.players[i].status,
      numbers: snap.players[i].numbers,
      modifiers: snap.players[i].modifiers,
      specials: snap.players[i].specials,
      second_chance: snap.players[i].second_chance,
      total: snap.players[i].total_before,
      last_round: null, flip3_cards: [],
    }));
    TV.heldBoard = b;
    TV.bustHoldUntil = Date.now() + TV_BUST_HOLD_MS;
    window.__tvBust.held = true;
    clearTimeout(TV.bustTimer);
    TV.bustTimer = setTimeout(() => {
      TV.bustHoldUntil = 0;
      const next = TV.heldBoard;
      TV.heldBoard = null;
      if (next) tvRender(next);
    }, TV_BUST_HOLD_MS);
    TV.lastJson = '';  // held frame must render even if queued
    tvRenderNow(hold);
    TV.board = b;  // polls/moves queue against the real board
    return;
  }
  const newly = sameSeats
    ? b.players.map((p, i) => i).filter(i =>
        b.players[i].status === 'busted' &&
        TV.prevStatus[i] !== 'busted')
    : [];
  TV.justStayed = sameSeats
    ? b.players.map((p, i) => i).filter(i =>
        b.players[i].status === 'stayed' &&
        TV.prevStatus[i] !== 'stayed')
    : [];
  TV.prevStatus = (b.players || []).map(p => p.status);
  TV.prevNames = names;
  if (newly.length) {
    const expiry = Date.now() + TV_BUST_FX_MS;
    newly.forEach(i => { TV.bustFx[i] = expiry; });
    TV.bustNames = newly.map(i => b.players[i].name);
    window.__tvBust = {seats: newly, names: TV.bustNames,
                       held: false};  // proof hook
    if (!TV.tvMode && b.me !== null && newly.includes(b.me) &&
        navigator.vibrate) {
      try { navigator.vibrate([160, 60, 160]); } catch (e) { /* no-op */ }
    }
    setTimeout(tvClearBustFx, TV_BUST_FX_MS + 60);
  }
  tvSoundDiff(TV.prevSound, b);
  TV.prevSound = tvSoundSummary(b);
  tvRenderNow(b);
}

function tvSideError(msg) {
  const el = document.getElementById('sideerr');
  if (el) el.textContent = msg ? '⛔ ' + msg : '';
}

async function tvLoad() {
  const token = TV.token;
  const generation = TV.generation;
  try {
    const r = await tvApi('/api/tv/game?room=' +
      encodeURIComponent(TV.room) +
      (TV.token ? '&token=' + encodeURIComponent(TV.token) : ''));
    if (generation !== TV.generation || token !== TV.token) return;
    if (r._status === 404) {
      TV.generation++;
      clearInterval(TV.timer);
      clearTimeout(TV.bustTimer);
      hostDialog.close();
      document.getElementById('hosttools').classList.add('hidden');
      document.getElementById('events').textContent = '';
      sessionStorage.removeItem('tv_host_' + TV.room);
      localStorage.removeItem('tv_token_' + TV.room);
      document.getElementById('board').innerHTML =
        '<div class="banner" role="status">Room ' + tvEsc(TV.room) +
        ' was cancelled or has expired.</div>' +
        '<button id="backbtn" type="button">Create a new room</button>';
      document.getElementById('side').innerHTML = '';
      document.getElementById('side').classList.add('hidden');
      document.getElementById('turn').textContent = '';
      document.getElementById('waitbar').classList.add('hidden');
      document.body.classList.remove('wait-on', 'my-turn');
      return;
    }
    if (!r.ok || !r.board) throw new Error(r.error || 'load failed');
    if (token && r.board.me === null) {
      localStorage.removeItem('tv_token_' + TV.room);
      TV.token = null;
    }
    TV.connErr = false;
    tvRender(r.board);
    TV.generation++;
  } catch (e) {
    if (generation !== TV.generation || token !== TV.token) return;
    TV.connErr = true;
    if (!TV.board) {
      document.getElementById('turn').textContent =
        '⏳ caricamento… riprovo tra pochi secondi.';
    } else {
      tvRenderHeader(TV.board);
    }
  }
}

async function tvMove(action, target) {
  if (TV.busy || !TV.token) return;
  TV.busy = true;
  TV.sideSig = '';
  if (TV.board) tvRender(TV.board);
  try {
    const r = await tvPost('/api/tv/move', {room: TV.room,
      token: TV.token, tv_game_key: TV.board.game_key,
      action: action, target_index: target});
    if (r.board) tvRender(r.board);
    if (r.error) tvSideError(r.error);
  } catch (e) {
    tvSideError('move failed — check connection, the board will refresh');
  } finally {
    TV.busy = false;
    TV.sideSig = '';
    if (TV.board) tvRender(TV.board);
    tvLoad();
  }
}

async function tvJoinRoom() {
  const input = document.getElementById('nameinput');
  const name = input ? input.value.trim() : '';
  if (!name) { tvSideError('enter a name first'); return; }
  TV.busy = true;
  try {
    const r = await tvPost('/api/tv/join', {room: TV.room, name: name});
    if (!r.ok) { tvSideError(r.error || 'join failed'); return; }
    TV.token = r.token;
    localStorage.setItem('tv_token_' + TV.room, r.token);
    localStorage.setItem('tv_name', r.name);
    TV.sideSig = '';
    if (r.board) tvRender(r.board);
  } catch (e) {
    tvSideError('join failed — check connection and try again');
  } finally {
    TV.busy = false;
    TV.sideSig = '';
    if (TV.board) tvRender(TV.board);
  }
}

function tvInitRoom() {
  document.getElementById('landing').classList.add('hidden');
  document.querySelector('header').classList.remove('hidden');
  document.getElementById('events').classList.remove('hidden');
  const layout = document.getElementById('layout');
  layout.classList.remove('hidden');
  document.getElementById('turn').textContent = '⏳ caricamento…';
  tvLoad();
  TV.timer = setInterval(tvLoad, 1600);
}

function tvGameTiles(list, board) {
  const plain = n => n.replace(/^[^\p{L}\p{N}]+/u, '');
  const games = [...list].sort((a, b) =>
    (a.key === 'games' ? -1 : b.key === 'games' ? 1
      : plain(a.name).localeCompare(plain(b.name))));
  return games.map(g => {
    const name = plain(g.name);
    const icon = g.name.slice(0, g.name.length - name.length).trim();
    const seats = g.min_players === g.max_players
      ? g.max_players : g.min_players + '–' + g.max_players;
    const unavailable = board && (board.game_key === g.key || board.players.length > g.max_players);
    return '<button type="button" data-game="' + tvEsc(g.key) + '"' +
      (unavailable ? ' disabled' : '') + '>' +
      '<span class="symbol" aria-hidden="true">' + tvEsc(icon) + '</span>' +
      '<span class="game-name">' + tvEsc(name) + '</span>' +
      '<span class="meta">' + tvEsc(seats) + ' players</span></button>';
  }).join('');
}

const hostDialog = document.getElementById('hostdialog');
const hostBody = document.getElementById('hostbody');
const hostError = document.getElementById('hosterror');
let hostGames;

function tvRenderHost(b) {
  const lobby = b.phase === 'lobby';
  document.getElementById('hosttools').classList.remove('hidden');
  document.getElementById('changegame').hidden = !lobby;
  const players = document.getElementById('playersbtn');
  players.hidden = !lobby;
  players.textContent = 'Players (' + b.players.length + ')';
  if (!hostDialog.open || hostDialog.dataset.action === 'cancelgame') return;
  if (!lobby) { hostDialog.close(); return; }
  const seats = JSON.stringify(b.lobby_ids);
  if (hostBody.dataset.seats === seats) return;
  if (hostDialog.dataset.action === 'playersbtn') {
    hostBody.innerHTML = '<p>Room ' + tvEsc(TV.room) + ' · ' + b.players.length +
      ' of ' + b.max_players + ' seats filled</p>' +
      b.players.map((p, i) => '<div class="hostrow"><strong>' + tvEsc(p.name) +
        '</strong><button type="button" data-remove="' + b.lobby_ids[i] +
        '" aria-label="Remove ' + tvEsc(p.name) + '">Remove</button></div>').join('');
  } else if (hostGames) {
    hostBody.innerHTML = '<p>Keep this room and everyone seated. Game options reset. ' +
      'For smaller games, remove players first.</p><div id="othergames">' +
      tvGameTiles(hostGames, b) + '</div>';
  } else return;
  hostBody.dataset.seats = seats;
}

document.getElementById('hosttools').addEventListener('click', async e => {
  const button = e.target.closest('button');
  if (!button || TV.busy) return;
  hostDialog.dataset.action = button.id;
  document.getElementById('hosttitle').textContent =
    button.id === 'playersbtn' ? 'Players' : button.textContent;
  hostError.textContent = '';
  hostBody.textContent = '';
  delete hostBody.dataset.seats;
  hostDialog.showModal();
  if (button.id === 'cancelgame') {
    hostBody.innerHTML = '<p>This closes the room for everyone. Progress cannot be restored.</p>' +
      '<button id="confirmcancel" type="button">Yes, cancel game</button>';
    return;
  }
  if (button.id === 'changegame' && !hostGames) {
    hostBody.textContent = 'Loading games…';
    try {
      const r = await tvApi('/api/tv/games');
      if (!r.ok) throw new Error();
      hostGames = r.games;
    } catch (err) {
      if (hostDialog.dataset.action === 'changegame')
        hostBody.textContent = 'Could not load games. Go back and try again.';
      return;
    }
  }
  tvRenderHost(TV.board);
});

hostBody.addEventListener('click', async e => {
  const button = e.target.closest('button');
  if (!button || TV.busy) return;
  const body = {room: TV.room, host_token: TV.hostToken};
  if (button.dataset.game) {
    body.action = 'change';
    body.game = button.dataset.game;
  } else if (button.dataset.remove) {
    body.action = 'remove';
    body.player_id = Number(button.dataset.remove);
  } else if (button.id === 'confirmcancel') {
    body.action = 'cancel';
  } else return;
  TV.busy = true;
  try {
    const r = await tvPost('/api/tv/host', body);
    if (!r.ok) { hostError.textContent = r.error; return; }
    TV.generation++;
    if (body.action === 'cancel') {
      sessionStorage.removeItem('tv_host_' + TV.room);
      localStorage.removeItem('tv_token_' + TV.room);
      location.replace(location.pathname);
      return;
    }
    hostDialog.close();
    await tvLoad();
  } catch (err) {
    hostError.textContent = 'Could not reach the room. Check the connection and try again.';
  } finally {
    TV.busy = false;
  }
});

function tvInitLanding() {
  document.body.classList.remove('tv-screen', 'tv-started',
                                 'tv-lobby', 'wait-on', 'my-turn');
  document.getElementById('waitbar').classList.add('hidden');
  document.getElementById('layout').classList.add('hidden');
  document.querySelector('header').classList.add('hidden');
  const ev = document.getElementById('events');
  ev.innerHTML = '';
  ev.classList.add('hidden');  // else its min-height scrolls picker
  const landing = document.getElementById('landing');
  landing.classList.remove('hidden');
  document.getElementById('turn').textContent = '';
  // Game picker: every TV-enabled game from the server (the
  // list is the enabled set — guard-tested), Flip 7 first, then
  // alphabetical.  Big targets for a TV remote / touch screen.
  const picker = document.getElementById('picker');
  const loadPicker = async () => {
    try {
      const r = await tvApi('/api/tv/games');
      if (!r.ok || !r.games) throw new Error('no games');
      picker.innerHTML = tvGameTiles(r.games);
    } catch (e) {
      picker.innerHTML = '<p class="note">⏳ caricamento… ' +
        'riprovo tra pochi secondi.</p>';
      setTimeout(loadPicker, 2000);
    }
  };
  loadPicker();
  picker.addEventListener('click', async e => {
    const btn = e.target.closest('button[data-game]');
    if (!btn || TV.busy) return;
    TV.busy = true;
    const err = document.getElementById('err');
    err.textContent = '';
    try {
      const r = await tvPost('/api/tv/create',
                             {game: btn.dataset.game});
      if (!r.ok) throw new Error(r.error || 'create failed');
      sessionStorage.setItem('tv_host_' + r.room, r.host_token);
      location.search = '?room=' + r.room + '&tv=1';
    } catch (e2) {
      err.textContent = '⛔ Could not create a room — riprovo? ' +
        'Check the connection and tap again.';
    } finally {
      TV.busy = false;
    }
  });
  const go = () => {
    const code = document.getElementById('codeinput').value
      .trim().toUpperCase();
    if (code.length === 5) location.search = '?room=' + code;
    else document.getElementById('err').textContent =
      '⛔ Room codes are 5 characters.';
  };
  document.getElementById('joinbtn').addEventListener('click', go);
  document.getElementById('codeinput').addEventListener('keydown', e => {
    if (e.key === 'Enter') go();
  });
}

document.getElementById('soundbtn').addEventListener('click', () => {
  TV_SOUND.on = !TV_SOUND.on;
  localStorage.setItem('tv_sound', TV_SOUND.on ? '1' : '0');
  tvSoundUnlock();
  tvSoundToggleUi(TV.board);
  if (TV_SOUND.on) tvPlaySound('stay');  // audible confirmation
});
document.getElementById('side').addEventListener('click', e => {
  const id = e.target.id;
  if (id === 'startbtn') tvMove('start');
  else if (id === 'revengebtn') tvMove('revenge');
  else if (id === 'hitbtn') tvMove('hit');
  else if (id === 'staybtn') tvMove('stay');
  else if (id === 'nextbtn') tvMove('next');
  else if (id === 'rematchbtn') tvMove('rematch');
  else if (id === 'joinroom') tvJoinRoom();
  else if (id === 'npcbtn') tvMove('npc');
  else if (id === 'viewtoggle') {
    tvWakeRelease();  // leaving TV view: let the screen sleep
    location.search = '?room=' + TV.room + (TV.tvMode ? '' : '&tv=1');
  }
});
document.getElementById('board').addEventListener('click', e => {
  if (e.target.id === 'backbtn') { location.search = ''; return; }
  const card = e.target.closest('[data-choice]');
  if (card) { tvMove('action', card.dataset.choice); return; }
  const seat = e.target.closest('.seat.targetable');
  if (seat) tvMove('action', parseInt(seat.dataset.seat, 10));
});
document.getElementById('side').addEventListener('keydown', e => {
  if (e.target.id === 'nameinput' && e.key === 'Enter') tvJoinRoom();
});
window.addEventListener('resize', tvScheduleFit);

(function tvMain() {
  const q = new URLSearchParams(location.search);
  const room = (q.get('room') || '').trim().toUpperCase();
  TV.tvMode = q.get('tv') === '1';
  tvSoundPreload();
  if (/^[A-Z2-9]{5}$/.test(room)) {
    TV.room = room;
    if (TV.tvMode) TV.hostToken = sessionStorage.getItem('tv_host_' + room);
    TV.token = localStorage.getItem('tv_token_' + room);
    tvInitRoom();
  } else {
    tvInitLanding();
  }
  tvWakeInit();
})();
