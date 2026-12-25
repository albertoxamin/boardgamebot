# Ludo BGA sources

Game: https://en.boardgamearena.com/gamepanel?game=ludo
(id 1972, developed by ufm, 2-4 players).  The gamepanel page's
embedded game list names the current release; extracted
2026-12-25 from release 260220-1709
(https://x.boardgamearena.net/data/themereleases/current/games/ludo/260220-1709/):

- `ludo.css`, `ludo.js` — client code (minified).  The JS `s`
  object in `setup` gives pixel offsets (700x700 board) for
  every space: per area 1=green TL, 2=yellow TR, 3=blue BR,
  4=red BL, spaces `start_1..4`, `regular_1..13`,
  `home_1..6`.  Seat mapping 2p={1,3}, 3p={1,2,3}, 4p=all, so
  the track loop is 26/39/52 spaces.  Tokens are CSS circles
  in the player colour with a white number — no pawn sprites.
  Dice are a 7-cell strip (blank + 1-6).  Variants in client:
  starter_variant (reduced/no starter limit), home_bonus,
  capture_bonus, easier_finish, safety_space (shield spaces;
  exact index server-side).
- `img/board_2.png` / `board_3.png` / `board_4.png` — 700x700
  boards per player count; white cells transparent, black
  yard surround opaque.
- `img/dice.png` — 840x120, 7x 120px cells (blank, 1-6).
- `box.png` — 280x280 box art from
  https://x.boardgamearena.net/data/gamemedia/ludo/box/en.png
- `banner.jpg` — 1386x400 photo banner from
  https://x.boardgamearena.net/data/gamemedia/ludo/banner/default.jpg
  Title logo (2000x2000, gamemedia/ludo/title/en.png) and icon
  (50x50, gamemedia/ludo/icon/default.png) were not kept raw;
  resized served copies are in assets/ludo/images/.
- Sounds not fetched: img/ludo_{blockade,capture,fail,home,move,roll}.{mp3,ogg}
  under the same release path.

Served copies live in assets/ludo/images/ (see
assets/ludo/README.md for geometry, colours and rules).
No rulebook PDF exists (traditional game, 1896); rules follow
BGA's summary on the game page.
