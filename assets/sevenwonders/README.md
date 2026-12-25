# 7 Wonders (base game, 2nd edition) — assets

Fetched 2026-12-25 for the Devin implementation. Base game only: no
Leaders / Cities / Armada / Edifice art is included (expansion boards
were cropped out of the BGA board sheet; see below), and
`assets/sevenwondersduel/` was not touched.

## Source / credits

- Board Game Arena, game slug `sevenwonders`, release **260728-2331**
  (from https://en.boardgamearena.com/gamepanel?game=sevenwonders):
  - `https://x.boardgamearena.net/data/themereleases/current/games/sevenwonders/260728-2331/img/cards.jpg`
  - `.../img/boards.jpg`, `.../img/cardback.png`, `.../img/icons.png`,
    `.../img/shield_big.png`, `.../img/tree.jpg`
  - `.../sevenwonders.css` and `.../modules/js/Game.js` (+ imports)
    were read to measure the grids; not redistributed here.
  - Cover/banner: `https://x.boardgamearena.net/data/gamemedia/sevenwonders/box/en.png`
    and `.../banner/default.jpg`
- 7 Wonders is by Antoine Bauza, published by Repos Production
  (2nd edition 2020). Artwork remains © Repos Production / the
  artists; these files are the BGA client sprites, re-encoded.
- `rulebook.pdf` — official English 2nd-edition base-game rulebook,
  8 pages, 1,198,528 bytes, fetched from the Meepletron mirror
  (https://www.meepletron.com/api/rulebooks/f0e38969-dc41-4f54-b269-739230fa0fb8/pdf);
  no publisher-direct PDF URL was found. Text verified: Day/Night
  boards, 148 Age cards (49/49/50), 78 coins (54×1, 24×3),
  48 military tokens.
- BGG: https://boardgamegeek.com/boardgame/68448/7-wonders —
  verified as the 7 Wonders entry (direct fetch 403s / XML API 401s
  from this VM; search results and BGG mirrors confirm id 68448,
  Antoine Bauza, 2010, Repos Production).
- How to play (YouTube oEmbed verified 2026-12-25):
  "7 Wonders (Second Edition) - How To Play" by Watch It Played,
  https://www.youtube.com/watch?v=QVLUu7qkLWI

## Inventory (images/, total ≈1.55 MB; + rulebook ≈2.75 MB)

| File | Size | Dimensions | Notes |
| --- | --- | --- | --- |
| sevenwonders-cards.webp | 1,146,410 | 2550×3144 | card sprite sheet, WebP q78 |
| sevenwonders-boards.webp | 230,958 | 450×3122 | wonder boards, base 14 rows only, q80 |
| sevenwonders-chains.webp | 117,254 | 1444×1416 | BGA chain-tree chart (names blank), q78 |
| sevenwonders-icons.png | 24,094 | 300×220 | original BGA icon sheet, alpha |
| sevenwonders-cover.webp | 17,764 | 280×280 | box art, q85 |
| sevenwonders-banner.webp | 13,268 | 1386×400 | BGA banner (blurred landscape), q80 |
| sevenwonders-cardbacks.webp | 10,196 | 354×184 | Age I/II/III backs, alpha, q90 |
| sevenwonders-tokens.webp | 5,500 | 288×48 | extracted coin/military tokens, alpha |
| sevenwonders-shield.png | 4,070 | 120×126 | military shield, alpha |

## Grid maps (all measured from the images + BGA CSS/JS)

### Cards — `sevenwonders-cards.webp`
10 cols × 8 rows, cell **255×393** (BGA displays it scaled to
1280×1600, cell 128×200; `backx=(img%10)*128`,
`backy=floor(img/10)*200`). Indices 0–76 filled, 77–79 empty.
One cell per unique card type; duplicates for player counts share a
cell, and Age II grey cards reuse the Age I grey cells (9–11).
**Card names and minimum-player numbers are NOT printed on the
sheet** — BGA overlays them from server data; the cream strip at the
top of each cell is the name band. Overlay names in the Mini App.

Index = row×10+col:

```
Age I:   0 Stone Pit      1 Clay Pool     2 Ore Vein      3 Tree Farm
         4 Excavation     5 Clay Pit      6 Timber Yard   7 Forest Cave
         8 Mine           9 Loom         10 Glassworks   11 Press
        12 Barracks      13 Stockade     14 Guard Tower  15 Apothecary
        16 Scriptorium   17 Workshop     18 East Trading Post
        19 West Trading Post             20 Marketplace  21 Tavern
        22 Theater       23 Well         24 Altar        25 Baths
        74 Lumber Yard   (appended at the end of the sheet)
Age II: 26 Sawmill       27 Quarry       28 Brickyard    29 Foundry
        30 Stables       31 Walls        32 Archery Range
        33 Training Ground               34 Laboratory   35 School
        36 Dispensary    37 Library      38 Vineyard     39 Bazar
        40 Forum         41 Caravansery  42 Courthouse   43 Statue
        44 Temple        45 Aqueduct     (+ grey 9/10/11 reused)
Age III:46 Circus        47 Arsenal      48 Fortifications
        49 Siege Workshop                50 Observatory  51 Academy
        52 University    53 Lodge        54 Study        55 Arena
        56 Chamber of Commerce           57 Haven        58 Lighthouse
        59 Pantheon (8 VP on the art)    60 Gardens      61 Palace (7 VP)
        62 Town Hall     63 Senate
Guilds: 64 Workers       65 Craftsmens   66 Traders      67 Philosophers
        68 Spies         69 Decorators   70 Shipowners   71 Scientists
        72 Magistrates   73 Builders
        75 Ludus (Age III yellow)        76 Castrum (Age III red)
```

77 unique types = Age I 27 + Age II 20 new (grey reused) + Age III 30.
This is the 2nd-edition set: Well (not Pawnshop), Decorators Guild
(not Strategists), plus Ludus and Castrum.

### Wonder boards — `sevenwonders-boards.webp`
1 col × 14 rows, cell **450×223**, cropped from the top of BGA's
450×4906 sheet (22 rows; rows 15–22 are Ur/Carthage/Abu Simbel/Roma
expansion boards and were excluded). Day side = A, Night = B:

```
 0 Giza Day        1 Babylon Day     2 Olympia Day    3 Rhodos Day
 4 Ephesos Day     5 Alexandria Day  6 Halikarnassos Day
 7 Giza Night      8 Babylon Night   9 Olympia Night 10 Rhodos Night
11 Ephesos Night  12 Alexandria Night 13 Halikarnassos Night
```

(BGA `data-wonder` ids 1–7 = Day rows, 8–14 = Night rows, in this
order.) Starting resource is printed top-left; stage costs/effects
along the bottom. Names are printed on the boards.

### Card backs — `sevenwonders-cardbacks.webp`
3 cols × 1 row, cell **118×184**: col 0 = Age I, 1 = Age II, 2 = Age III.

### Tokens — `sevenwonders-tokens.webp`
6 cols × 1 row, cell **48×48** (extracted from `icons.png`, centred,
alpha): 0 = coin 1, 1 = coin 3, 2 = military −1, 3 = military +1,
4 = military +3, 5 = military +5. Source boxes in icons.png:
coin1 (0,0,30,30), coin3 (120,61,158,99), −1 (59,0,90,30),
+1 (150,120,180,150), +3 (150,30,180,60), +5 (150,0,180,30).

### Icons — `sevenwonders-icons.png` (300×220, irregular layout)
Useful 30×30 cells (x,y of top-left, from BGA CSS `.sicon*`):
coin (0,0), defeat −1 (60,0), stone (210,0), clay (240,0),
ore (270,0), wood (210,30), cloth (240,30), glass (270,30),
shield (240,60), papyrus (270,60), military +5 (150,0), +3 (150,30),
+1 (150,120). Science symbols are around (210–290, 140–210).
Black −2/−3/−5 cells at y=90 are Cities debt tokens — not base game.
