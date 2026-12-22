# Shallow Sea BGA sources (FB-0351)

Table: https://boardgamearena.com/tableview?table=966944489
(Annalisa, 2026-12-22).  The table page names the game release;
the BGA theme assets for that release are public.  Extracted
2026-12-22 from release 261218-1130
(https://x.boardgamearena.net/data/themereleases/current/games/shallowsea/261218-1130/):

- `shallowsea.css`, `modules/js/Game.js` — client code; the CSS
  names every sprite cell (Coral data-type-arg 0-75 in sheet order,
  Sealife A1-F2, Ecosystem Orange/Blue 1-7 + Lionfish, meeple
  colours Red/Yellow/Green/Purple/Seashell).  There is no top-level
  `shallowsea.js` (404); the client is the ES module above.  Board
  space/bubble coordinates are server-side (`gamedatas.board`), so
  the Ocean geometry was derived from the board art + rulebook
  (22 spaces in 4/5/4/5/4 rows, 10 inner / 12 outer, 9 columns).
- `img/ss-coral-tiles-front.png` / `-back.png` — 2000x1600, 10x8
  cells of 200px, 76 Coral Tiles (per colour 5x 5VP, 9x 7VP,
  5x 9VP).  Corner Fish colours in `shallowsea.py` were sampled
  from the front sheet's N/E/S/W tabs.
- `img/ss-sealife-tiles-front.png` / `-back.png` — 1200x800, 6x4
  cells, 22 Sealife types A1-F2 in reading order; requirement,
  partial VP and completed VP read off the front tiles.
- `img/ss-cards-front.jpg` — 1500x1257, 5x3 Ecosystem Cards
  (Orange #01-07, Blue #01-07, Lionfish); `ss-cards-back.jpg`
  900x419 backs.
- `img/ss-meeples.png` — 600x74, Fish in 4 colours + Seashell.
- `img/ss-ocean-board.png` — 1400x875 Ocean board;
  `ss-background.png`, pouches, scorepad, name background, VP icon.
- `box.png` — 280x280 box art from
  https://x.boardgamearena.net/data/gamemedia/shallowsea/box/en.png,
  also used for assets/shared/images/covers/shallowsea.jpg.

Served copies (WebP re-encodes) live in assets/shallowsea/images/.
Rules follow the official English rulebook saved at
assets/shallowsea/rulebook.pdf (Google Drive file
1Oa386UarFzrau1pLMARc7Sb8QNAGy5nt, per FB-0351).
