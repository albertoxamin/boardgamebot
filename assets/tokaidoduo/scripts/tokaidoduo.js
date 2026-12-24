const TDG = {user_id: 0, chat_id: null, board: null, timer: null, init: '', webVer: null, newVer: false, verAt: 0, replaying: false, prevBoard: null, anim: false};
// NPC replay ticks: one NPC pick is usually 2-4 frames (pick +
// destination/choice), but a sell chain answers one pending per ware
// (up to 6) plus pick/destination - ~10 frames. Cap the whole replay
// at this budget - the shared stepper shrinks the per-frame tick to
// fit (floor 300ms). Tune here.
const TD_REPLAY_MAX_MS = 5600;
const TD_HOW_TO_PLAY_URL = 'https://youtu.be/fOsKvq0FlaU?si=O9RLwyu3qvbCV7QT';

async function tdCheckVer() {
  // FB-0026 (Altay, same cause): the Mini App never reloads its own JS
  // while open, and the ?v= cache-buster on tokaidoduo.js had not been
  // bumped — so a fix could be live on the server while the player
  // still saw the old code with no hint why. Compare the page's ?v=
  // with the server's version (from /healthz) and say so.
  if (!TDG.webVer || TDG.newVer) return;
  if (Date.now() - TDG.verAt < 60000) return;
  TDG.verAt = Date.now();
  try {
    const r = await window.apiJson('/healthz');
    if (r.version && r.version !== TDG.webVer) {
      TDG.newVer = true;
      tdLog('🔄 New version available — close and reopen the Mini App to see the latest fixes.');
    }
  } catch (e) {}
}

function tdLog(s) {
  const e = document.getElementById('tdLog');
  if (e) e.textContent += s + '\n';
}
function tdApi(path, opts) { return window.apiJson(path, opts); }
function tdChatId(raw) {
  let s = String(raw || '');
  if (s.startsWith('tokaidoduo')) s = s.slice(10);
  const n = parseInt(s, 10);
  return isNaN(n) ? 0 : n;
}
function tdSchedule() {
  if (TDG.retry) clearTimeout(TDG.retry);
  TDG.retry = setTimeout(tdLoad, window.retryMs(TDG));
}
// Never-blank loader: any load failure shows a message and
// retries, instead of an empty Mini App (FB-0355 pattern).
function tdLoadError() {
  if (!TDG.board) {
    document.getElementById('tdTurn').textContent =
      '🗾 Tokaido Duo — ⏳ caricamento… riprovo tra pochi secondi.';
  }
  tdSchedule();
}
async function tdLoad() {
  const tg = tgInit();
  const route = String(tg.start ||
    new URLSearchParams(location.search).get('app') || '');
  if (!route.startsWith('tokaidoduo') &&
      document.getElementById('tokaidoduo').classList.contains('hidden'))
    return;
  // Never-blank loader (FB-0355 Solstis pattern): show our own
  // panel even if a stale cached flip7.js router is what loaded,
  // and say we are loading straight away -- a slow or failing
  // first request used to leave a blank panel, no hint at all.
  document.getElementById('tokaidoduo').classList.remove('hidden');
  const synced = document.getElementById('synced');
  if (synced) synced.classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  try { guideKey = 'tokaidoduo'; } catch (e) {}
  if (!tg.id) {
    document.getElementById('tdTurn').textContent =
      'Open as Telegram Mini App via the bot link.';
    return;
  }
  TDG.init = tg.init;
  TDG.user_id = tg.id;
  if (!TDG.board) {
    document.getElementById('tdTurn').textContent =
      '🗾 Tokaido Duo — ⏳ caricamento…';
  }
  const qp = new URLSearchParams(location.search);
  TDG.webVer = parseInt(qp.get('v'), 10) || null;
  const pref = tdChatId(tg.start) || tdChatId(qp.get('app')) ||
               parseInt(qp.get('chat_id'), 10) || tdChatId(tg.chat_instance);
  // A failed mygames call must not blank the panel -- fall through
  // to the direct create lookup for this chat.
  let mine = [];
  try {
    const r = await tdApi('/api/tokaidoduo/mygames?init_data=' +
      encodeURIComponent(tg.init));
    mine = r.games || [];
  } catch (e) { mine = []; }
  const pick = mine.find(g => g.chat_id === pref) ||
    mine.find(g => g.phase !== 'game_end') || mine[0];
  try {
    if (pick) await tdSelect(pick.chat_id);
    else if (pref) {
      const cr = await tdApi('/api/tokaidoduo/create', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({init_data: tg.init, chat_id: pref})
      });
      if (cr.game) await tdSelect(cr.game.chat_id);
      else { tdLog('⛔ ' + (cr.error || 'create failed')); tdLoadError(); }
    } else {
      document.getElementById('tdTurn').textContent =
        'No Tokaido Duo game yet — send /tokaidoduo in a chat.';
    }
  } catch (e) { tdLoadError(); }
}
async function tdSelect(chat_id) {
  TDG.chat_id = chat_id;
  await tdRefresh();
  if (TDG.timer) clearInterval(TDG.timer);
  TDG.timer = setInterval(tdRefresh, 3000);
}
async function tdRefresh() {
  if (!TDG.chat_id || TDG.replaying) return; // poll must not stomp a replay
  tdCheckVer();
  const q = '?chat_id=' + encodeURIComponent(TDG.chat_id) + '&init_data=' + encodeURIComponent(TDG.init);
  let r;
  try { r = await tdApi('/api/tokaidoduo/game' + q); }
  catch (e) { tdLoadError(); return; }
  if (r.game) {
    TDG.board = r.game;
    try { tdRender(); } catch (e) { tdLoadError(); }
  } else tdLoadError();
}
async function tdMove(action, extra) {
  if (TDG.replaying) return; // input locked while the NPC turn ticks through
  const body = Object.assign({chat_id: TDG.chat_id, action: action, init_data: TDG.init}, extra || {});
  const r = await tdApi('/api/tokaidoduo/move', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  if (r.error) tdLog('⛔ ' + r.error);
  if (r.game && r.npc_replay && r.npc_replay.length > 2) {
    // Events log after the replay: the log would spoil the very
    // moves the ticks are showing.
    tdReplay(r.npc_replay, r.game, r.events || []);
    return;
  }
  if (r.events) r.events.forEach(e => tdLog(e));
  if (r.game) { TDG.anim = true; TDG.board = r.game; tdRender(); }
}
// NPC replay ticks: shared stepper (assets/shared/scripts/
// npc-replay.js) ticks through the server's board snapshots of the
// NPC turn; TDG.replaying locks input and suppresses the poll.
function tdReplay(frames, finalBoard, events) {
  window.NPC_REPLAY.play(frames, finalBoard, {
    setBoard: b => { TDG.board = b; },
    render: () => { TDG.anim = true; tdRender(); },
    maxTotalMs: TD_REPLAY_MAX_MS,
    onStart: () => { TDG.replaying = true; },
    onDone: () => {
      TDG.replaying = false;
      events.forEach(e => tdLog(e));
    }
  });
}
function tdStationPos(g, i) {
  // FB-0042: the Pilgrim meeple must sit exactly on the drawn station
  // it stands on. The ellipse below was a guess and missed the drawn
  // medallions by up to ~15% of the board — the ring is not an ellipse,
  // it bulges around the four villages and dips to the big Hot Spring
  // circle — so the pawn floated off the stations. Positions are now
  // measured off tokaidoduo-board.webp and served as station_pos (see
  // STATION_POS in tokaidoduo.py); the ellipse stays only as a fallback
  // for a board JSON that predates it.
  const sp = (g && g.station_pos) || null;
  if (sp && sp[i]) return sp[i];
  const a = (45 + i * (360 / 37)) * Math.PI / 180;
  return [52 + 40 * Math.sin(a), 50 - 36 * Math.cos(a)];
}
function tdMeeple(x, y, color, char, title, mark) {
  // FB-0031: the marker is the BGA character meeple from
  // tokaidoduo-meeples.webp (spriteMeeples.png: pilgrim / merchant /
  // artist down the columns, purple row on top, green row below), so
  // the marker already is the player's colour (FB-0027) — the ring
  // and halo just make it unmissable (see .tdmeeple in flip7.html).
  return '<span class="tdmeeple td' + color + ' td' + char + '"' +
         (mark ? ' data-td-meeple="' + mark + '"' : '') +
         ' style="top:' + y.toFixed(1) +
         '%;left:' + x.toFixed(1) + '%;" title="' + escapeHtml(title) + '"></span>';
}
// FB-0033: spriteDes.jpg is 6 die faces x 3 dice (40px each): the
// Merchant die (1/2/3/1/2/3) on the orange row, the Artist die
// (1/2/3/1/1/2) on the gold row, the Pilgrim die (1/2/3/4/2/3) on the
// pink row. Show the rolled face on the pick-die button, next to
// e.g. "merchant (2)".
const TD_DIE_ROW = {merchant: 0, artist: 1, pilgrim: 2};
const TD_DIE_COL = {1: 0, 2: 1, 3: 2, 4: 3};
function tdDieFace(ch, value) {
  const col = TD_DIE_COL[value] || 0;
  const row = TD_DIE_ROW[ch] || 0;
  return '<span class="tddie" style="background-position:' + (col * 20) + '% ' + (row * 50) +
    '%;" title="' + escapeHtml(ch + ' ' + value) + '"></span>';
}
// FB-0034: the player boards (spritePlateauxJoueurs.png, 862x213 each:
// top half = first seat, bottom half = second). Marker positions are
// image pixels on the half-board, measured off the BGA art:
// culture dots on the Artist track, commerce on the gold row, temple
// lanterns (3x3), garden circles (x1-x6), painting slots (the numbered
// boxes on the Artist track, see TD_PAINT_SLOT below).
// FB-0051: the gold-row x values were re-measured — the FB-0034 ones
// used a 55px pitch while the printed numerals sit on a ~47px pitch,
// so the marker drifted up to 52px right of its numeral (the slab at
// commerce 18 floated between 11 and 18). The new x values are the
// measured centres of the printed numerals 5/11/18/26/35/45 (0 is one
// pitch left of 5); y=196 puts the slab on the gold scallop below its
// numeral, where the numerals stay readable (at y=168 the 20px slab
// covered its numeral).
const TD_CULTURE_POS = {0: [35, 58], 2: [62, 58], 4: [112, 58], 7: [165, 58],
  10: [30, 118], 14: [80, 118], 18: [135, 118], 23: [185, 118],
  28: [55, 180], 34: [110, 180], 40: [160, 180]};
const TD_GOLD_POS = {0: [266, 196], 5: [313, 196], 11: [361, 196], 18: [406, 196],
  26: [453, 196], 35: [501, 196], 45: [546, 196]};
const TD_LANTERN_X = [602, 645, 687], TD_LANTERN_Y = [58, 118, 178];
const TD_GARDEN_X = 735, TD_GARDEN_Y = [28, 60, 92, 123, 155, 185];
// FB-0049: the painting slots ARE the numbered boxes on the Artist
// track — verified against live BGA tables. The 10 slots read left to
// right, top to bottom as 2/4/7, 10/14/18/23, 28/34/40 (3-4-3): the
// same centres as the culture dots, since the culture score is the
// value of the highest gifted painting. The grey squares with the
// bundle icon in the middle of the board are NOT painting slots —
// they are the Merchant's ware slots (see TD_WARE_SLOT_* below).
// FB-0034's TD_PAINT_X/Y (a 5x2 grid in the middle of the board)
// put the paintings ~50px left of their slots, floating in the
// Merchant's part of the board — that is what Annalisa reported.
const TD_PAINT_SLOT = [2, 4, 7, 10, 14, 18, 23, 28, 34, 40]
  .map(v => TD_CULTURE_POS[v]);
function tdMark(x, y, col, title, mark) {
  return '<span class="tdmark td' + col + '"' +
    (mark ? ' data-td-mark="' + mark + '"' : '') +
    ' style="left:' + (x / 862 * 100).toFixed(1) +
    '%;top:' + (y / 213 * 100).toFixed(1) + '%;" title="' + escapeHtml(title) + '"></span>';
}
// FB-0048: the coin tokens on the player's own board — the real BGA
// 1-coin art from spritePieces.png (tokaidoduo-pieces.webp, panel 1, as
// tdCoin() uses inline). FB-0054 (invoke): Annalisa reported the coins
// were too small ("solo i soldi troppo piccolo") — the 20px tokens
// rendered as ~8px on a phone. They are now 28px (TD_COIN_D), in a
// tight row with an 18px pitch (TD_COIN_PITCH), so the
// coins overlap slightly and read as a pile, like the coin piles on
// the main board. Measured off the board art: the row sits at y=136
// on the printed "10 coin -> gold" conversion (icons y 125-155,
// x 278-385) — the pile covers the printed coin/arrow and the gold
// pill peeks out above it, which is how a pile of real coins would
// sit there; the conversion rule is also in the bot's help text.
// The row runs x 272-416 + 14px half-size = ends x 430, so it stays
// clear of "The" (starts x~437) and "Merchant" below it stays fully
// readable, and it ends above the gold numerals (tops y 168). The
// first coin's left edge (x 258) just touches the Artist's robe
// (right edge x~263 at y~140) — verified by render, it reads as the
// coin in front of the robe. The gold slabs are NOT in this pile:
// per FB-0051 a slab marks the player's position on the Merchant's
// score tracker (the gold row, see tdSeatBoard) and stays 20px, so a
// bigger slab would not cover its numeral. tdSeatBoard already
// receives the player's coins and gold, and the summary line under
// the board keeps the exact numbers. Up to 9 coins in the row (10
// auto-convert to a slab — _convert_coins runs after every coin gain
// and the 6th slab ends the game — so a second row cannot occur in
// a rendered game; the row offset below is defensive only).
const TD_COIN_X0 = 272, TD_COIN_Y0 = 136, TD_COIN_D = 28, TD_COIN_PITCH = 18, TD_COIN_PER_ROW = 9;
// FB-0050: the merchandise tokens (spriteJetonsMarchandise.jpg,
// tokaidoduo-marchandise.webp): 4 panels, left to right — pottery
// (sake bottle), doll, fan, kimono. They sit in the Merchant's 6
// printed ware slots — the light-grey octagonal squares with the
// bundle icon at the top-left of the Merchant section (3 columns x 2
// rows, centres measured off the BGA art) — in inventory order, top
// row first. The row above the Merchant character used before was
// wrong: those slots are the wares' home on BGA.
const TD_MARCH_IDX = {pottery: 0, doll: 1, fan: 2, kimono: 3};
const TD_WARE_SLOT_X = [329, 384, 439], TD_WARE_SLOT_Y = [45, 98];
// FB-0052: the three dashed slots at the top of the player's own
// board — one per character, measured off the BGA art (the same
// centres in both halves of spritePlateauxJoueurs.png): the Artist's
// above "The Artist" (x 236-270), the Merchant's above the stall
// (x 522-556), the Pilgrim's above the hat (x 811-843); all y 16-64,
// ~33x48px. A Wave a player holds sits in its character's slot, the
// way the face-up tiles sit in the dashed slots on the main board
// (FB-0029) — until now a held Wave only appeared as a text line
// under the board, so Annalisa could not see it on the board.
const TD_WAVE_SLOT = {artist: [253, 40], merchant: [539, 41], pilgrim: [827, 41]};
function tdBoardCoin(idx, x, y, title, pile) {
  return '<span class="tdboardcoin' + (pile ? ' tdpile' : '') + '" style="left:' + (x / 862 * 100).toFixed(1) +
    '%;top:' + (y / 213 * 100).toFixed(1) +
    '%;background-position-x:' + (idx * 50) +
    '%;" title="' + escapeHtml(title) + '"></span>';
}
function tdSeatBoard(g, p, col, pidx) {
  let s = '';
  const cu = TD_CULTURE_POS[p.culture];
  if (cu) s += tdMark(cu[0], cu[1], col, 'Culture ' + p.culture,
    pidx + ':culture');
  // FB-0051: the 10-coin token (gold slab) marks the position on the
  // Merchant's score tracker — the gold row. The commerce score is
  // exactly the gold-slab count mapped to points (0/5/11/18/26/35/45),
  // so the slab token replaces the plain dot here; the culture dot
  // above stays as it is.
  const go = TD_GOLD_POS[p.commerce];
  if (go) s += tdBoardCoin(2, go[0], go[1], 'Commerce ' + p.commerce +
    ' — ' + (p.gold || 0) + ' gold slab' + ((p.gold || 0) === 1 ? '' : 's'));
  for (let t = 1; t <= Math.min(p.temple, 9); t++) {
    s += tdMark(TD_LANTERN_X[(t - 1) % 3], TD_LANTERN_Y[Math.floor((t - 1) / 3)],
      col, 'Temple ' + t + '/9', pidx + ':temple:' + t);
  }
  for (let gd = 1; gd <= Math.min(p.garden, 6); gd++) {
    s += tdMark(TD_GARDEN_X, TD_GARDEN_Y[gd - 1], col, 'Garden x' + gd,
      pidx + ':garden:' + gd);
  }
  // FB-0049: the paintings sit in the numbered boxes of the Artist
  // track (TD_PAINT_SLOT, reading order = the order the tiles are
  // revealed and gifted). A gifted painting leaves the board on BGA —
  // its slot shows its number again — so gifted tiles are not drawn:
  // that also keeps the culture dot (which marks the highest gifted
  // slot, or 0) from ever landing on a tile.
  p.paintings.forEach((t, idx2) => {
    if (idx2 >= 10 || t.gifted) return;
    const slot = TD_PAINT_SLOT[idx2];
    if (!slot) return;
    s += tdPaintSlot(col, t, slot[0], slot[1], pidx + ':paint:' + idx2);
  });
  let ci = 0;
  const coins = Math.max(0, p.coins || 0);
  for (let k = 0; k < coins; k++, ci++) {
    s += tdBoardCoin(1, TD_COIN_X0 + (ci % TD_COIN_PER_ROW) * TD_COIN_PITCH,
      TD_COIN_Y0 + Math.floor(ci / TD_COIN_PER_ROW) * TD_COIN_D,
      'Coin ' + (k + 1) + ' of ' + coins, true);
  }
  // FB-0050: the Wares the player holds, as the real BGA merchandise
  // tokens from spriteJetonsMarchandise.jpg
  // (tokaidoduo-marchandise.webp: 4 panels — pottery, doll, fan,
  // kimono), in the Merchant's 6 printed ware slots (3x2, top row
  // first), one token per Ware in the inventory.
  (p.wares || []).forEach((w, idx) => {
    if (idx >= 6) return;
    const mi = TD_MARCH_IDX[w];
    if (mi === undefined) return;
    s += '<span class="tdwareslot" data-td-ware="' + pidx + ':' + w +
      '" style="left:' +
      (TD_WARE_SLOT_X[idx % 3] / 862 * 100).toFixed(1) +
      '%;top:' + (TD_WARE_SLOT_Y[Math.floor(idx / 3)] / 213 * 100).toFixed(1) +
      '%;background-position-x:' + (mi * 100 / 3).toFixed(2) +
      '%;" title="' + escapeHtml(w) + '"></span>';
  });
  // FB-0052: a held Wave token sits in its character's printed
  // dashed slot (TD_WAVE_SLOT) on the player's own board — pilgrim /
  // merchant / artist each above their character — using the same
  // BGA wave art and panel index as the face-up tiles on the main
  // board (TD_WAVE_IDX). No token while that character's Wave is
  // not held: the empty dashed slot stays visible.
  ['pilgrim', 'merchant', 'artist'].forEach(ch => {
    const side = (p.waves || {})[ch];
    if (!side) return;
    const idx = (TD_WAVE_IDX[ch] || {})[side];
    const slot = TD_WAVE_SLOT[ch];
    if (idx === undefined || !slot) return;
    s += '<span class="tdwavep tdwave' + idx + '" data-td-wave="' +
      pidx + ':' + ch + '" style="left:' +
      (slot[0] / 862 * 100).toFixed(1) + '%;top:' +
      (slot[1] / 213 * 100).toFixed(1) +
      '%;" title="' + escapeHtml(ch + ': ' + tdWaveText(g, ch, side)) + '"></span>';
  });
  return s;
}
// FB-0045: the painting tokens are the real BGA art from
// spriteOeuvres.jpg (tokaidoduo-paintings.webp): 10 panels, one per
// player colour x (brush back + 4 icons), left to right — purple brush,
// bamboo, moon, mountain, waterfall, then the same five in green.
// A revealed tile shows its icon in the player's colour, an unrevealed
// one shows the brush back. (A gifted tile leaves the board on BGA —
// see FB-0049 — so there is no gifted rendering here.)
const TD_PAINT_IDX = {purple: {bamboo: 1, moon: 2, mountain: 3, waterfall: 4},
  green: {bamboo: 6, moon: 7, mountain: 8, waterfall: 9}};
const TD_PAINT_BACK = {purple: 0, green: 5};
function tdPaintSlot(col, t, sx, sy, mark) {
  // FB-0049: a gifted painting leaves the board on BGA (its slot shows
  // its number again), so tdSeatBoard never calls this for one — no
  // gifted branch here. A revealed tile shows its icon in the
  // player's colour, an unrevealed one shows the brush back.
  const idx = t.revealed ? (TD_PAINT_IDX[col] || {})[t.icon]
    : TD_PAINT_BACK[col];
  if (idx === undefined) return '';
  const title = t.revealed ? t.icon : 'painting (face down)';
  return '<span class="tdpaintslot"' +
    (mark ? ' data-td-mark="' + mark + '"' : '') +
    ' style="left:' + (sx / 862 * 100).toFixed(1) + '%;top:' + (sy / 213 * 100).toFixed(1) +
    '%;background-position-x:' + (idx * 100 / 9).toFixed(2) +
    '%;" title="' + escapeHtml(title) + '"></span>';
}
// Index of each Wave side in the tokaidoduo-waves.webp sprite strip
// (spriteVagues.jpg, left to right): pilgrim hasty/tranquil, merchant
// crafty/robust, artist proficient/inspired.
// FB-0044: the commerce tokens are the real BGA art from
// spriteJetonCommerce.jpg (tokaidoduo-commerce.webp): 6 panels, one
// per boutique offer, left to right — pottery 4, pottery 3, fan 3,
// fan 2, doll 3, kimono 4 — replacing the ware emoji wherever a Ware
// appears. A held Ware has no price, so it uses its ware's first
// panel (the coins on it are decorative there).
const TD_WARE_TOKEN = {pottery: {4: 0, 3: 1}, fan: {3: 2, 2: 3}, doll: {3: 4}, kimono: {4: 5}};
const TD_WARE_FIRST = {pottery: 0, fan: 2, doll: 4, kimono: 5};
function tdWare(ware, price) {
  const idx = price === undefined ? TD_WARE_FIRST[ware]
    : ((TD_WARE_TOKEN[ware] || {})[price]);
  if (idx === undefined) return escapeHtml(ware || '');
  return '<span class="tdware" style="background-position-x:' + (idx * 20) +
    '%;" title="' + escapeHtml(ware) + '"></span>';
}
const TD_WAVE_IDX = {pilgrim: {hasty: 0, tranquil: 1}, merchant: {crafty: 2, robust: 3},
  artist: {proficient: 4, inspired: 5}};
// FB-0046: the Hot Spring token, the 1 coin and the 10-coin gold slab
// are the real BGA art from spritePieces.png (tokaidoduo-pieces.webp):
// 3 panels, left to right — hot spring, 1 coin, gold slab. tdCoin()
// replaces the coin emoji wherever a coin amount appears in the Mini
// App, tdGold() the money-bag emoji for gold slabs (10 coins each); the Hot Spring
// token on the board uses panel 0 via .tdhotspring in flip7.html.
// Telegram text keeps the emoji.
function tdPiece(idx, title) {
  return '<span class="tdpiece" style="background-position-x:' + (idx * 50) +
    '%;" title="' + escapeHtml(title || '') + '"></span>';
}
function tdCoin() { return tdPiece(1, 'coin'); }
function tdGold() { return tdPiece(2, 'gold slab (10 coins)'); }
// Pending kinds where the meeple has not moved yet, so the die pick
// can still be cancelled (FB-0030).
const TD_CANCELLABLE = ['pilgrim_wave', 'merchant_dest', 'artist_dest'];
// Coastal town locations on the portrait board, so the boutique list
// is readable without memorising town codes.
const TD_TOWN_WHERE = {c_0: 'top right', c_4: 'right', c_9: 'lower right',
  c_13: 'bottom right', c_18: 'bottom left', c_23: 'lower left',
  c_27: 'left', c_31: 'top left'};
function tdWaveText(g, ch, side) {
  if (!side) return '—';
  return ((g.wave_info || {})[ch] || {})[side] || side;
}
function tdSellLines(g, p) {
  const counts = {};
  p.wares.forEach(w => { counts[w] = (counts[w] || 0) + 1; });
  return Object.entries(counts).map(([w, n]) => {
    const offers = Object.entries(g.boutiques || {}).filter(([, b]) => b.ware === w)
      .map(([t, b]) => {
        let per = b.price + (p.waves.merchant === 'crafty' ? 1 : 0);
        return t + ' ' + per + ' ' + tdCoin() + (p.merchant_pos === t ? ' ★ here' : '');
      });
    return tdWare(w) + w + (n > 1 ? ' ×' + n : '') + ' → ' + offers.join(' / ');
  });
}
// Meeple flights: Pilgrim/Merchant/Artist slide via FX.flyTo
// FLIP from their previous rect (innerHTML rebuild - no element
// persists to transition). Wares fly boutique -> ware slot,
// Waves fly board slot -> player board, new track marks pop.
// Diff prev vs new board; only own move + NPC replay frames
// (TDG.anim), never load/lobby/poll.
function tdCaptureSrc() {
  return {meeples: FX.snap('[data-td-meeple]', 'data-td-meeple'),
    bout: FX.snap('[data-td-bout]', 'data-td-bout'),
    wavetok: FX.snap('[data-td-wavetok]', 'data-td-wavetok')};
}
function tdFlights(g, src) {
  const prev = TDG.prevBoard;
  if (!prev || prev.phase === 'lobby' || g.phase === 'lobby') return;
  if ((prev.players || []).length !== (g.players || []).length) return;
  const pop = sel => {
    const el = document.querySelector(sel);
    if (el) el.classList.add('td-anim-pop');
  };
  g.players.forEach((p, pi) => {
    const q = prev.players[pi];
    [['pilgrim', p.pilgrim_pos, q.pilgrim_pos],
     ['merchant', p.merchant_pos, q.merchant_pos],
     ['artist', p.artist_zone, q.artist_zone]].forEach(
      ([ch, now, was]) => {
        if (now !== was)
          FX.flyTo(document.querySelector(
            `[data-td-meeple="${pi}:${ch}"]`),
            src.meeples[pi + ':' + ch], 650);
      });
    // Wares gained fly in from their boutique pill.
    const count = list => {
      const m = {};
      (list || []).forEach(w => { m[w] = (m[w] || 0) + 1; });
      return m;
    };
    const before = count(q.wares), seen = {};
    (p.wares || []).forEach(w => {
      seen[w] = (seen[w] || 0) + 1;
      if (seen[w] <= (before[w] || 0)) return;
      const dest = document.querySelectorAll(
        `[data-td-ware="${pi}:${w}"]`)[seen[w] - 1];
      if (!dest) return;
      const town = Object.entries(prev.boutiques || {})
        .find(([, bt]) => bt.ware === w);
      const from = (town && src.bout[town[0]]) ||
        src.meeples[pi + ':merchant'];
      if (from) FX.flyTo(dest,
        {rect: from.rect, html: dest.outerHTML});
    });
    // Wave taken flies from its board slot to the player board.
    ['pilgrim', 'merchant', 'artist'].forEach(ch => {
      if (p.waves[ch] && p.waves[ch] !== q.waves[ch])
        FX.flyTo(document.querySelector(
          `[data-td-wave="${pi}:${ch}"]`), src.wavetok[ch]);
    });
    // New temple/garden marks and revealed paintings pop.
    for (let t = (q.temple || 0) + 1; t <= Math.min(p.temple, 9); t++)
      pop(`[data-td-mark="${pi}:temple:${t}"]`);
    for (let t = (q.garden || 0) + 1; t <= Math.min(p.garden, 6); t++)
      pop(`[data-td-mark="${pi}:garden:${t}"]`);
    if (p.culture !== q.culture) pop(`[data-td-mark="${pi}:culture"]`);
    (p.paintings || []).forEach((t, pj) => {
      const was = (q.paintings || [])[pj] || {};
      if (t.revealed && !was.revealed && !t.gifted)
        pop(`[data-td-mark="${pi}:paint:${pj}"]`);
    });
  });
}

function tdRender() {
  const g = TDG.board;
  if (!g) return;
  const flightSrc = TDG.anim ? tdCaptureSrc() : null;
  const turn = document.getElementById('tdTurn');
  const board = document.getElementById('tdBoard');
  const actions = document.getElementById('tdActions');
  const join = document.getElementById('tdJoin');
  const start = document.getElementById('tdStart');
  const howto = document.getElementById('tdHowTo');
  const rematch = document.getElementById('tdRematch');
  [join, start, howto, rematch].forEach(el => el.classList.add('hidden'));
  actions.innerHTML = '';
  document.getElementById('tdLog').textContent = (g.log || []).join('\n');
  const names = g.players.map(p => escapeHtml(p.name) + (p.npc ? ' 🤖' : '') +
    ' <b>' + (p.faith + p.commerce + p.culture) + ' pts</b>').join(' vs ');
  if (g.phase === 'lobby') {
    board.innerHTML = '';
    renderTableLobby(g, TDG.user_id, {turn, join, start, min: 2, max: 2,
      title: 'Tokaido Duo lobby', art: 'tdlobby',
      intro: 'Guide your Pilgrim, Merchant and Artist around Shikoku.'});
    howto.classList.remove('hidden');
    TDG.prevBoard = g;
    TDG.anim = false;
    return;
  }
  const dice = ['pilgrim', 'merchant', 'artist'].map(ch =>
    (g.char_emoji[ch] || '') + ' ' + (g.dice[ch] !== undefined ? g.dice[ch] : '?') +
    (g.dice_taken.includes(ch) ? ' ✓' : '')).join(' · ');
  // Frames say the NPC is to act (can_act is true: a human may play
  // its seat); the replay locks input until it settles.
  const canAct = g.can_act && !TDG.replaying;
  const actorP = (g.actor !== null && g.actor !== undefined) ? g.players[g.actor] : null;
  turn.innerHTML = TDG.replaying
    ? '🤖 ' + escapeHtml(actorP ? actorP.name : 'NPC') + ' is playing… tap to skip · ' + names
    : g.phase === 'game_end'
    ? '🏆 ' + (g.winner === null ? 'Shared victory!' :
        escapeHtml((g.players[g.winner] || {}).name || 'Winner') + ' wins!') + ' · ' + names
    : '🗾 Round ' + g.round + ' · 🎲 ' + dice + ' · ' + names +
      (canAct ? '' : ' · ' + escapeHtml(actorP.name) + ' to act') + (!g.is_player ? ' · Spectating' : '');
  if (TDG.newVer) turn.innerHTML += ' · 🔄 <b>New version — reopen the Mini App</b>';
  if (g.phase === 'game_end' && !TDG.replaying) rematch.classList.remove('hidden');
  let html = '<div class="tdboard">';
  // meeples: pilgrim on the ring, merchant on towns, artist in zones.
  // FB-0024: when a Merchant or a Pilgrim is at a boutique, its marker
  // sits exactly on the boutique symbol (TOWN_POS) — not offset towards
  // the wrapped-package symbol at the board edge (PACKAGE_POS, where
  // the boutique pill already sits). A Pilgrim on a coastal station is
  // at that town's boutique, so it uses the same symbol. If one
  // player's Merchant and Pilgrim share a boutique, split them sideways
  // so both markers stay visible on the boutique symbol.
  // FB-0047: two Artists may share a zone (artist_destinations has no
  // exclusion, unlike Pilgrim/Merchant) — without an offset the second
  // meeple lands exactly on the first and one artist disappears.
  // Split them sideways too, so both stay visible in the zone.
  g.players.forEach((p, i) => {
    const col = p.color === 'purple' ? 'purple' : 'green';
    const mTown = (g.town_pos || {})[p.merchant_pos];
    const pTownName = 'c_' + p.pilgrim_pos;
    const pTown = (g.town_pos || {})[pTownName];
    const together = !!(mTown && pTown && p.merchant_pos === pTownName);
    const sameZone = g.players.length > 1 && g.players[1 - i] &&
      g.players[1 - i].artist_zone === p.artist_zone;
    const [sx, sy] = pTown || tdStationPos(g, p.pilgrim_pos);
    html += tdMeeple(sx + (together ? 3 : 0), sy, col, 'pilgrim', p.name + ' Pilgrim @ station ' + p.pilgrim_pos + ' (' + (g.stations[p.pilgrim_pos] || '') + ')', i + ':pilgrim');
    if (mTown) html += tdMeeple(mTown[0] - (together ? 3 : 0), mTown[1], col, 'merchant', p.name + ' Merchant @ ' + p.merchant_pos, i + ':merchant');
    const zp = (g.zone_pos || [])[p.artist_zone];
    if (zp) html += tdMeeple(zp[0] + (sameZone ? (i === 0 ? -2 : 2) : 0), zp[1] + 3, col, 'artist', p.name + ' Artist @ ' + ((g.zones[p.artist_zone] || {}).name || ''), i + ':artist');
  });
  // FB-0028 / FB-0040 / FB-0041: the Hot Spring token itself, on the
  // board — always. It sits on its drawn place: the large dashed
  // hot-spring circle at the bottom-left of the board art
  // (board 789x1600: centre ~x=105, y=1303 -> 13.3%, 81.4%), not in
  // the middle of the board — Annalisa asked for it exactly there.
  // FB-0046: the token is the real BGA art from spritePieces.png
  // (tokaidoduo-pieces.webp, panel 0) via .tdhotspring in flip7.html,
  // not the hotspring.jpg art used before.
  // Grey ring while unclaimed ('nobody holds it yet'), holder's
  // colour ring once a Pilgrim visits a Hot Spring and takes it.
  const hp = (g.hot_spring !== null && g.hot_spring !== undefined)
    ? g.players[g.hot_spring] : null;
  html += '<span class="tdhotspring' + (hp ? ' td' + (hp.color === 'purple' ? 'purple' : 'green') : ' tdnone') +
    '" style="top:81.4%;left:13.3%;" title="♨️ Hot Spring token — ' + (hp
      ? 'held by ' + escapeHtml(hp.name) + ' (the other player does not have it)'
      : 'nobody holds it yet — visit a Hot Spring to take it') + '"></span>';
  // FB-0029: the face-up Wave tiles as real tokens on the board, in
  // the three dashed slots at the top (one per character, wave_pos),
  // using the BGA art from spriteVagues.jpg (tokaidoduo-waves.webp).
  // A tile leaves its slot when a player takes it. The full ability
  // text stays in the card under the board (and in the title tooltip).
  (g.waves_board || []).forEach(w => {
    const pos = (g.wave_pos || {})[w.char];
    const idx = (TD_WAVE_IDX[w.char] || {})[w.side];
    if (!pos || idx === undefined) return;
    html += '<span class="tdwavetok tdwave' + idx + '" data-td-wavetok="' + w.char + '" style="top:' + pos[1].toFixed(1) +
      '%;left:' + pos[0].toFixed(1) + '%;" title="' +
      escapeHtml(w.char + ': ' + tdWaveText(g, w.char, w.side)) + '"></span>';
  });
  // FB-0014: each boutique pill sits exactly over its town's wrapped
  // package symbol at the board edge (package_pos), not offset inwards.
  Object.entries(g.boutiques || {}).forEach(([t, b]) => {
    const pp = (g.package_pos || {})[t] || (g.town_pos || {})[t];
    if (!pp) return;
    html += '<span class="tdbout" data-td-bout="' + t + '" style="top:' + pp[1].toFixed(1) + '%;left:' + pp[0].toFixed(1) +
      '%;" title="Boutique ' + t + ': ' + b.ware + ' · ' + b.price + ' coins">' +
      tdWare(b.ware, b.price) + b.price + ' ' + tdCoin() + '</span>';
  });
  // FB-0015: tap the board to move — when a move choice is pending,
  // highlight every legal destination on the board (station, town or
  // zone) so the player can tap it instead of hunting for the button.
  if (g.pending && canAct) {
    (g.options || []).forEach(o => {
      let pos = null;
      if (g.pending.kind === 'pilgrim_wave' && o.station !== undefined && o.station !== null) pos = tdStationPos(g, o.station);
      else if (g.pending.kind === 'merchant_dest' && String(o.value).indexOf('dest:') === 0) pos = (g.town_pos || {})[String(o.value).slice(5)];
      else if (g.pending.kind === 'artist_dest' && String(o.value).indexOf('dest:') === 0) pos = (g.zone_pos || [])[Number(String(o.value).slice(5))];
      if (!pos) return;
      html += '<span class="tdtap" style="top:' + pos[1].toFixed(1) + '%;left:' + pos[0].toFixed(1) +
        '%;" data-tap="' + escapeHtml(o.value) + '" title="' + escapeHtml(o.label) + '"></span>';
    });
  }
  html += '</div>';
  // boutiques + waves on board, right under the board (not buried below
  // the seats): what each town buys, where it is, whose Merchant is there,
  // and what each face-up Wave tile does.
  const bouts = Object.entries(g.boutiques || {}).map(([t, b]) => {
    const here = g.players.filter(pp => pp.merchant_pos === t).map(pp => pp.name);
    return '<b>' + t + '</b> (' + (TD_TOWN_WHERE[t] || t) + ') ' +
      tdWare(b.ware, b.price) + b.ware + ' · ' + b.price + ' ' + tdCoin() +
      (here.length ? ' — ' + here.map(escapeHtml).join(', ') + ' here' : '');
  }).join('<br>');
  const wavesOnBoard = (g.waves_board || []).map(w =>
    w.char + ': ' + tdWaveText(g, w.char, w.side)).join('<br>');
  html += '<div class="card small">🏘️ <b>Boutiques</b> — sell a Ware at its town:<br>' + bouts +
    '<br>🌊 <b>Waves on board</b>:<br>' + (wavesOnBoard || 'none') +
    '<br>♨️ Hot Spring: ' + (g.hot_spring !== null && g.hot_spring !== undefined ? 'held by ' + escapeHtml((g.players[g.hot_spring] || {}).name || '') : 'nobody holds it yet') +
    (g.end_triggered ? '<br>🏁 End triggered: ' + escapeHtml(g.end_reason || '') + ' — finish this round.' : '') + '</div>';
  // player seats
  // player seats: each seat IS the BGA player board (FB-0034) — the
  // top half of spritePlateauxJoueurs.png for the first seat, the
  // bottom half for the second — with the player's markers on its
  // printed tracks (culture, commerce, temple lanterns, garden
  // circles, painting slots). Wares, sell lines and Waves stay as
  // text under the board, with the exact numbers in the summary line.
  html += '<div class="seats">';
  g.players.forEach((p, i) => {
    const me = p.user_id === TDG.user_id;
    const col = p.color === 'purple' ? 'purple' : 'green';
    const counts = {};
    p.wares.forEach(w => { counts[w] = (counts[w] || 0) + 1; });
    const waresTxt = Object.entries(counts).map(([w, n]) =>
      tdWare(w) + w + (n > 1 ? ' ×' + n : '')).join(', ') || 'no Wares';
    const sellTxt = tdSellLines(g, p).join('<br>') || '—';
    html += '<div class="seat' + (p.is_current ? ' current' : '') + '"><div class="seat-head"><span>' +
      (p.color === 'purple' ? '🟣 ' : '🟢 ') + escapeHtml(p.name) + (p.npc ? ' 🤖' : '') +
      (me ? ' (you)' : '') + '</span><span class="score">' +
      (p.faith + p.commerce + p.culture) + ' pts</span></div>' +
      '<div class="tdpboard' + (i === 1 ? ' pb1' : '') + '">' + tdSeatBoard(g, p, col, i) + '</div>' +
      '<div class="small">⛩️ ' + p.temple + '×🌳 ' + p.garden + ' = ' + p.faith +
      ' · ' + tdGold() + ' ' + p.gold + ' slabs = ' + p.commerce +
      ' · 🎨 ' + p.gifted + '/10 = ' + p.culture +
      ' · ' + tdCoin() + ' ' + p.coins + '</div>' +
      '<div class="small">🎒 ' + waresTxt + '</div>' +
      '<div class="small">🛍️ Sell:<br>' + sellTxt + '</div>' +
      '<div class="small">🌊 Waves: ' + ['pilgrim', 'merchant', 'artist'].map(ch =>
        ch + ': ' + tdWaveText(g, ch, p.waves[ch])).join(' · ') + '</div></div>';
  });
  html += '</div>';
  board.innerHTML = html;
  if (flightSrc) tdFlights(g, flightSrc);
  TDG.prevBoard = g;
  TDG.anim = false;
  board.querySelectorAll('[data-tap]').forEach(el => el.addEventListener('click', () => {
    tdMove('choose', {value: el.dataset.tap});
  }));
  // actions
  if (g.phase === 'game_end') return;
  if (g.pending && TDG.replaying) {
    // The NPC is answering its own choice; show who, no buttons.
    const hint = document.createElement('div');
    hint.className = 'small';
    hint.textContent = '⏳ ' + ((g.players[g.pending.by] || {}).name || '🤖 NPC') +
      ' to choose… 🤖 NPC is playing… tap to skip';
    actions.appendChild(hint);
  } else if (g.pending && canAct) {
    const prompts = {hotspring: 'Choose a Hot Spring benefit', wave_take: 'Choose a Wave tile',
      keep_wares: 'Choose a Ware to return', sell: 'Choose what to sell', artist_action: 'Choose an Artist action'};
    const hint = document.createElement('div');
    hint.className = 'move-hint';
    hint.textContent = board.querySelector('[data-tap]')
      ? 'Tap a glowing destination on the map or choose below.'
      : prompts[g.pending.kind] || 'Choose your next move';
    actions.appendChild(hint);
    (g.options || []).forEach(o => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'primary';
      b.textContent = o.label;
      b.addEventListener('click', () => tdMove('choose', {value: o.value}));
      actions.appendChild(b);
    });
    // FB-0030: while the meeple has not moved yet, offer to cancel the
    // die pick — the die goes back in the pool and the player picks again.
    if (canAct && TD_CANCELLABLE.includes(g.pending.kind)) {
      const c = document.createElement('button');
      c.type = 'button';
      c.className = 'stay';
      c.textContent = '↩️ Cancel move';
      c.addEventListener('click', () => tdMove('cancel', {}));
      actions.appendChild(c);
    }
  } else if (canAct) {
    actions.innerHTML = '<div class="move-hint">Pick a die to move that character.</div>';
    (g.legal.dice || []).forEach(ch => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'hit';
      b.innerHTML = tdDieFace(ch, g.dice[ch]) +
        escapeHtml((g.char_emoji[ch] || '') + ' ' + ch + ' (' + g.dice[ch] + ')');
      b.addEventListener('click', () => tdMove('pick', {char: ch}));
      actions.appendChild(b);
    });
  }
}
document.getElementById('tdJoin').addEventListener('click', () => tdMove('join'));
document.getElementById('tdStart').addEventListener('click', () => tdMove('start'));
document.getElementById('tdHowTo').addEventListener('click', () => {
  try {
    if (window.Telegram && Telegram.WebApp && Telegram.WebApp.openLink)
      Telegram.WebApp.openLink(TD_HOW_TO_PLAY_URL);
    else window.open(TD_HOW_TO_PLAY_URL, '_blank');
  } catch (e) { window.open(TD_HOW_TO_PLAY_URL, '_blank'); }
});
document.getElementById('tdRematch').addEventListener('click', () => tdMove('rematch'));
tdLoad();
