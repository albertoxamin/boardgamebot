# Finca BGA sources (FB-0334, FB-0344, FB-0345)

Tables: https://boardgamearena.com/tableview?table=966533160
(original implementation) and
https://boardgamearena.com/tableview?table=966801409
(Annalisa, 2026-12-22, "try again extracting board and
component from here"; Alberto: if BGA assets can't be found,
find them from TTS).

The table page itself needs a logged-in BGA session (checked
2026-12-22: visitor account, "Log in to watch"), but the
table page names the game release, and the BGA theme assets
for that release are public.  Extracted 2026-12-22 from
release 251002-1138
(https://x.boardgamearena.net/data/themereleases/current/games/finca/251002-1138/):

- `finca.css`, `finca.js`, `modules/vue/{game,board_helper,game_steps}.js`
  — client code; the CSS names every sprite cell.
- `img/board.webp` — Mallorca board, 1300x641 (served as
  `assets/finca/images/board.webp`).
- `img/spritesheet.webp` — components, 1430x918: request
  tiles r1-r34 + back rx, finca tiles f1-f10 + back fx2,
  action tiles exp1-exp4 in 5 player colours, bonus tiles
  e3-e7, windmill blade wedges m_a/m_f/m_g/m_i/m_l/m_o,
  wheel, food tokens w_*/w_mini_*/r_*, farmers f_<colour>,
  donkey cart cards donkey/mini-donkey, wooden finca
  w-finca (served as `assets/finca/images/spritesheet.webp`).
- `img/title.webp`, `box.png` (280x280, from
  https://x.boardgamearena.net/data/gamemedia/finca/box/en.png,
  also used for assets/shared/images/covers/finca.jpg).

Food codes in sprite names: a=almond, f=fish, g=grape,
i=fig, l=lemon, o=orange.  Action tiles: exp1=Resource
Discount (x1 crate), exp2=Large Donkey Cart (MAX 10),
exp3=Double Move (wheel), exp4=Gust of Wind (wind vane,
no cart).  The 34 distinct request-tile faces and 10
finca-tile faces are encoded in finca.py (_TILE_FACES,
FINCA_TILES); per-face copy counts are server-side on BGA,
so duplicates keep 7 tiles per value 1-6.

TTS fallback was checked and not needed: Steam Workshop has
"Finca (improved)" (1825016061) and "Finca (Improved+)"
(2719160480), but comments report their image assets broken
since Dec 2024, and the BGA art above is the real thing.

Rules follow the attached 2024 Pandasaurus rulebook
(assets/finca/rulebook.pdf).
