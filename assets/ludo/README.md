# Ludo assets

Fetched 2026-12-25 from Board Game Arena (BGA has Ludo; no TTS
fallback needed).  Game page:
https://en.boardgamearena.com/gamepanel?game=ludo
(game id 1972, developed by ufm, available since 2025-01-05,
2-4 players, ~9 min).  Current release at fetch time:
**260220-1709**, theme assets under
https://x.boardgamearena.net/data/themereleases/current/games/ludo/260220-1709/
Raw downloads + client code are in `sources/ludo/bga/`
(see its README); this folder holds the served copies.
Nothing here is wired into bot.py/registry/HTML yet.

## Inventory (`images/`)

| file | size | dimensions | what |
|---|---|---|---|
| `board-2.png` | 5,802 B | 700x700 | 2-player board (green vs blue only) |
| `board-3.png` | 6,880 B | 700x700 | 3-player board (green/yellow/blue) |
| `board-4.png` | 7,768 B | 700x700 | full 4-player board |
| `dice.png` | 4,310 B | 840x120 | dice strip, 7 cells of 120px |
| `cover.jpg` | 19,472 B | 280x280 | box art (pawns + dice), q90 JPEG of BGA box |
| `title.webp` | 32,556 B | 800x800 | "Ludo" logo, transparent, resized from 2000x2000 |
| `banner.webp` | 19,562 B | 1200x346 | photo banner, resized from 1386x400 |
| `icon.png` | 3,964 B | 50x50 | BGA game icon |
| `pawn.svg` | 599 B | viewBox 100 | generated tintable pawn (see below) |

Total ~101 KB, well under 5 MB.  Boards/dice are the original
BGA PNGs byte-for-byte: they are already palette-optimised and
smaller than any WebP re-encode (lossless WebP was 19-28 KB per
board, q92 ~8-12 KB, vs 5.8-7.8 KB PNG).

Sources per file:

- boards + dice: `.../games/ludo/260220-1709/img/board_{2,3,4}.png`,
  `.../img/dice.png`
- cover: https://x.boardgamearena.net/data/gamemedia/ludo/box/en.png
  (280x280; Devin: copy to `assets/shared/images/covers/ludo.jpg`
  when registering the game)
- title: https://x.boardgamearena.net/data/gamemedia/ludo/title/en.png
- banner: https://x.boardgamearena.net/data/gamemedia/ludo/banner/default.jpg
- icon: https://x.boardgamearena.net/data/gamemedia/ludo/icon/default.png

## Board geometry (measured, from `ludo.js`/`ludo.css` in sources)

- 15x15 cross-track grid on the 700px board: cell = 700/15 =
  46.67px.  BGA places 45x45px cell divs at offsets
  1, 48, 95, 141, 188, 234, 281, 327, 374, ... px
  (left/top of column/row c is about `round(c*700/15)+1`).
- Four areas (corners): **1 = green top-left, 2 = yellow
  top-right, 3 = blue bottom-right, 4 = red bottom-left**.
  Board fill colours sampled from board-4.png: green `#00a400`,
  yellow `#ffc201`, blue `#028bfa`, red `#f11000` (the exact
  player-colour values are server-side on BGA; these are the
  printed board colours).
- Seat mapping by player count (BGA): 2p = areas 1+3 (green vs
  blue, `board-2.png`), 3p = areas 1+2+3 (`board-3.png`, no red),
  4p = all four (`board-4.png`).  **The track scales with player
  count on BGA**: each present area contributes 13 regular track
  spaces, so the loop is 26 / 39 / 52 spaces for 2 / 3 / 4
  players, and the absent arms/yards are simply not drawn.
  Devin decision: replicate BGA's scaled track, or always use
  `board-4.png` with the classic 52-space loop (2p = opposite
  colours).  All three boards are provided either way.
- Per area: `start_1..4` = the 2x2 white yard cells inside the
  coloured corner square; `regular_1..13` = that area's track
  segment; `home_1..5` = the coloured home column;
  `home_6` = the centre triangle (offset 276px from the edge,
  i.e. board centre).  Exact pixel offsets for every space are
  in `sources/ludo/bga/ludo.js` (the `s` object in `setup`).
- Entry (starting) space is `regular_9` of each area, the one
  coloured cell on the track: green (col 1, row 6), yellow
  (col 8, row 1), blue (col 13, row 8), red (col 6, row 13),
  0-based on the 15x15 grid.
- Tokens move clockwise.  Home columns: green row 7 cols 1-5,
  yellow col 7 rows 1-5, blue row 7 cols 13-9, red col 7
  rows 13-9, then centre.
- **Transparency trap:** white track/yard cells (and the absent
  quadrants on board-2/3) are transparent (alpha 0); the black
  surround of the yards is opaque.  Render the board on a white
  background (as BGA does) or flatten onto white first, or the
  white cells will show the page/felt colour through them.

## Pawns / tokens

BGA has **no pawn sprites**: tokens are CSS circles
(`.move_token` in `ludo.css`): 20x20px, `border-radius:50%`,
background = player colour, white bold 15px token number (1-4)
centred, `box-shadow:2px 2px 4px #000`; tokens sharing a space
are offset 6px horizontally each.  Replicate that, or use
`pawn.svg` (generated here, not BGA art): a single pawn shape
filling with `currentColor`, tint per player with the board
colours above.

## Dice

`dice.png` is 7 cells of 120x120: cell 0 = blank face,
cells 1-6 = faces 1-6.  BGA CSS: `background-size:700% 100%`,
`background-position:-<face>00% 0%`, displayed at 75x75px with
10px radius.  (One die per roll on BGA, despite the two dice
in the cover art.)

## Rules summary source

No rulebook PDF: Ludo is a traditional game (BGA lists year
1896, no publisher/designer), so there is no official rulebook
to save.  The rules source is BGA's summary on the game page
above (also https://en.doc.boardgamearena.com/Gamehelpludo).
In short, as BGA implements it:

- 4 tokens per player in the waiting area (yard).  Roll one
  d6 per turn; rolling a 6 grants an extra turn and lets you
  enter a token from the yard onto your starting space instead
  of moving.  Tokens move clockwise around the track.
- Landing on a space with other colours' tokens captures them
  back to their yard.  Coloured home columns are private to
  that colour and lead to the centre home space; entering home
  (exact roll, by default) removes the token.
- Extra turns are forfeited if no token can move.  Game ends
  when a player gets all 4 tokens home; score = tokens home,
  ties broken by tokens out of the yard, then total advanced
  spaces.
- BGA options/variants (all off/default unless chosen):
  Quick start (one token pre-placed at the starting space),
  Reduced starter limit (any roll exits the yard when you have
  no tokens out), No starter limit (any roll exits the yard),
  Safety spaces (shield spaces, incl. starting spaces, cannot
  be captured on), Capture bonus (extra turn per captured
  token), Home bonus (extra turn for entering home), Easier
  finish (no exact roll needed to enter home).
- Unknown from the client: the exact safety-space index
  (`safetySpace`/`startSpaceLocation` are server-side values;
  the shield is drawn on `regular_<safetySpace>` and on the
  starting space of each area).  Devin to pick/verify.

## Not fetched

BGA sound effects exist at
`.../games/ludo/260220-1709/img/ludo_{blockade,capture,fail,home,move,roll}.{mp3,ogg}`
(e.g. `ludo_roll.mp3`, 13,762 B) — left for whoever wires up
TV sounds; note `blockade` implies a blockade rule exists in
some form server-side even though the summary above doesn't
mention it.
