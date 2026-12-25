# Catan assets (sourced 2026-12-25, assets only — no engine/UI yet)

Real art from **Board Game Arena's licensed CATAN** (slug `catan`, game id
1539, premium, on BGA since 2022-06-22), current release **`261216-1524`**
(found in the public game-panel/table page JSON: `"name":"catan", …
"version":"261216-1524"`). Theme assets for a release are public:

- Base: `https://x.boardgamearena.net/data/themereleases/current/games/catan/261216-1524/`
  (`catan.css` fetched and used for every grid below; `catan.js` 404s at that
  path and the game client itself needs a BGA login, so card *names* below are
  from the CSS classes + viewing the sheets, not from JS data.)
- Images: `…/261216-1524/img/<name>` — note BGA serves **WebP bytes under
  .png/.jpg names**; files here are renamed `.webp` (bytes unchanged, except
  box/banner/title, re-encoded/resized as noted). Re-encoding the sheets at
  WebP q85 was *larger* than BGA's originals, so originals are kept as-is.
- Box/banner/title: `https://x.boardgamearena.net/data/gamemedia/catan/…`
  (`box/en.png?h=1751536970`, `banner/default.jpg?h=1756312163`,
  `title/en.png?h=1751537020`).

BGA ships **two art sets** and both are included so the implementer can pick
(and delete the other): unprefixed = original/classic art (`gr_ori`),
`sixth-` = 6th-edition (2025) art (`gr_6th`, matches `box.webp`). Grids are
identical between sets except terrains (below). Total 5.80 MB incl. rulebook.

## Files

| file | px | bytes |
|---|---|---|
| `rulebook.pdf` | 16 pp | 3,661,594 |
| `images/arrow-ltr.webp` | 100x55 | 2,486 |
| `images/arrow-rotate.webp` | 100x100 | 5,110 |
| `images/arrow-rtl.webp` | 100x55 | 2,428 |
| `images/banner.webp` | 1386x400 | 108,708 |
| `images/box.webp` | 280x280 | 17,166 |
| `images/cards.webp` | 1612x2000 | 506,692 |
| `images/coastline.webp` | 642x400 | 18,892 |
| `images/dice.webp` | 700x300 | 25,334 |
| `images/harbors.webp` | 700x100 | 31,820 |
| `images/icons.webp` | 1600x1600 | 261,406 |
| `images/numbers.webp` | 600x60 | 15,386 |
| `images/pawn-clockwise.webp` | 128x128 | 1,068 |
| `images/robber.webp` | 145x236 | 8,722 |
| `images/sea-ports.webp` | 1066x120 | 26,690 |
| `images/sixth-cards.webp` | 1612x2000 | 177,216 |
| `images/sixth-coastline.webp` | 642x400 | 30,476 |
| `images/sixth-dice.webp` | 700x300 | 18,518 |
| `images/sixth-harbors.webp` | 700x100 | 23,784 |
| `images/sixth-icons.webp` | 1600x1600 | 258,338 |
| `images/sixth-numbers.webp` | 600x60 | 12,828 |
| `images/sixth-summary.webp` | 150x191 | 4,524 |
| `images/sixth-terrains.webp` | 2286x1321 | 307,492 |
| `images/summary.webp` | 150x191 | 3,212 |
| `images/terrains.webp` | 2000x1321 | 236,988 |
| `images/title.webp` | 1000x262 | 34,232 |

`box.webp` = cover art (6th-ed box, 280×280; copy to
`assets/shared/images/covers/catan.*` when wiring the registry — not done
here). `title.webp` = CATAN wordmark, alpha-cropped from 2000×2000 and
resized to 1000 wide. `banner.webp` = BGA banner art, WebP q82.

## Sprite grids (all verified by viewing + alpha-bbox per cell)

BGA CSS trick to know: `background-size:700% 400%` with
`background-position:-200% -100%` means **col 2, row 1** (negative % steps wrap
via background-repeat). Translate to px positions as usual:
`background-size:<dispW*cols> <dispH*rows>px`,
`background-position:-<col*dispW>px -<row*dispH>px`.

### terrains.webp — 7 cols × 4 rows, cell ≈285.7×330.3 (pointy-top hex)
`sixth-terrains.webp` is **8 cols** × 4 (cell ≈285.8×330.3), same layout plus
col 7. Hex aspect w/h ≈ 0.866.

| col | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 (sixth only) |
|---|---|---|---|---|---|---|---|---|
| terrain | Water | Desert | Forest (lumber) | Hills (brick) | Pasture (wool) | Mountain (ore) | Field (grain) | Gold |

Rows 0–3 = art variants 1–4 for Forest/Hills/Pasture/Mountain/Field (and Gold
in sixth); Water/Desert exist only in row 0. Cols 0–1 of rows 1–3 are
transparent (BGA: `cat_Invisible` = [0,1], `cat_Empty` = [0,3]; in sixth,
[0,3] is a white "?" hex). **No Gold hex in the original sheet** — BGA's
`.cat_Gold{-700%}` only resolves on the 8-col sixth sheet (Seafarers).

### cards.webp / sixth-cards.webp — 5 cols × 4 rows, cell 322.4×500
Card aspect 0.645 (BGA displays `--cardwidth × 1.5` height, slight stretch).
**Titles/rules text are NOT baked in** — BGA overlays HTML
(`.cat_card_title_zone` top ~4%, `.cat_card_text_zone` from ~62%); the
implementer must overlay name + text the same way. Resource cards (row 0)
are full art, no overlay needed.

- Row 0, resource cards: `[0]` grain, `[1]` brick, `[2]` lumber, `[3]` ore,
  `[4]` wool.
- Development cards (BGA ids from CSS; band colour: Knight purple,
  VP orange, Progress blue):
  - `10` Knight = [1,1]
  - `11`–`15` Victory Point = [0,2], [2,2], [3,1], [3,2], [4,1]
    (art, in that order: scholars/University, stone hall/Palace?,
    stave church/Chapel, Market, Library — names inferred from art).
    In `sixth-cards.webp` all five VP ids use the single face [3,1].
  - `20` = [2,1], `21` = [0,1], `22` = [1,2] — the 3 Progress types
    (Road Building / Year of Plenty / Monopoly; art: crane, harvest
    landscape, charter scroll in original; table scene, harvest, scroll in
    sixth — exact id↔name pairing inferred from art, verify if it matters).
  - Dev-card back = [4,2] (shield; red sunset in sixth).
  - [0,3] = island-map card back (tan hex back in sixth) — resource-card
    back; rest of row 3 is blank parchment.
- Counts (rulebook/BGA help): 25 dev = 14 Knight, 2+2+2 Progress, 5 VP;
  95 resource = 19 each.

### icons.webp / sixth-icons.webp — 8×8, cell 200×200
- Row 0: round resource/commodity tokens — lumber, brick, wool, grain, ore,
  paper, cloth, coin (last three are Cities & Knights commodities).
- Row 1: same eight as loose icons (`.icon_lumber` … `.icon_coin`).
- Row 2: [0] resource-card icon, [1] dev-card icon, [2] Largest Army
  (helmet), [3] Longest Road, [4] army-owner (green helmet), [5] road-owner,
  [6] metropolis (trade/yellow), [7] city wall (gold). Sixth row 2 differs
  slightly (army/road badges carry 2 VP seals, [7] = blocked ✗).
- Rows 3–6: player pieces, two colours per row, each
  **road (horizontal bar — rotate to edge angle) / settlement (house) /
  city (L-shape)**:
  row 3 red + orange, row 4 white + blue, row 5 brown + pink,
  row 6 purple + green. (BGA code calls the city `.cat_town`/`icon_city`
  and the settlement `icon_town` — don't swap them.)
  Col 6 of rows 3/4 = metropolis politics (blue) / science (green);
  [6,5] = merchant pawn (purple cone), [6,6] = pirate/barbarian ship,
  [7,3] = VP-cards icon.
- Row 7: city-wall diamonds per colour: red, orange, white, blue, brown,
  pink, purple, green.
- Road/piece colours (BGA CSS): red `#fb3439`, orange `#eda540`,
  blue `#3893c3`, white `#ffffff`, brown `#873d32`, purple `#9b3feb`,
  pink `#e42beb`, green `#6ac055`. Base game needs 4 colours
  (red/orange/white/blue on BGA); 8 are on the sheet.

### numbers.webp — 10×1, cell 60×60
`2 3 4 5 6 8 9 10 11 12` left to right, pips included, 6/8 red. (18 tokens:
2 and 12 once, the rest twice; no 7.)

### harbors.webp — 7×1, cell 100×100 (base-game ports, ship sails)
`[0]` wool 2:1, `[1]` grain 2:1, `[2]` brick 2:1, `[3]` lumber 2:1,
`[4]` ore 2:1, `[5]` ? 3:1, `[6]` ? 4:1.
`sea-ports.webp` (1066×120, 7 cells ≈152.3×120) is the Seafarers arch-token
version: `[0]` 3:1, `[1]` brick, `[2]` lumber, `[3]` wool, `[4]` grain,
`[5]` ore (all 2:1), `[6]` ? — included as alternate port art.

### dice.webp — 7 cols × 3 rows, cell 100×100
Pips only on transparency (BGA puts them on a coloured rounded square):
col 0 = blank/fill, cols 1–6 = faces 1–6. Row 0 = die 1 (yellow pips),
row 1 = die 2 (red pips), row 2 = C&K event die (ship, ship, ship,
yellow/blue/green castle at cols 1–6).

### Single images
- `robber.webp` 145×236 grey robber pawn (alpha).
- `coastline.webp` 642×400 = 1×2 sea-frame edge pieces (row 0 = "2p",
  row 1 = "1p" in BGA CSS).
- `summary.webp` 150×191 blank parchment panel — BGA overlays building-cost
  text/icons on it; it is **not** a ready-made cost card.
- `pawn-clockwise.webp`, `arrow-ltr/rtl/rotate.webp` — trade/turn UI icons.

## Rulebook, video, BGG

- `rulebook.pdf` = official **CATAN Game Rules & Almanac (2020, 3–4 players,
  16 pp)** from catan.com:
  `https://www.catan.com/sites/default/files/2021-06/catan_base_rules_2020_200707.pdf`
  (index: https://www.catan.com/understand-catan/game-rules). The current
  2025 6th-edition rulebook
  (`…/2025-03/CN3081 CATAN–The Game Rulebook secure (1).pdf`, 12 pp) is
  11.65 MB — over the size budget, so the untouched official 2020 PDF is
  shipped instead; base rules are the same.
- How-to-play (oEmbed-verified 2026-12-25): **Watch It Played, "Catan -
  How To Play"** — https://www.youtube.com/watch?v=oiQ6SgBzfqY
  (alt: Charles Tertiens, "Catan - How to Play",
  https://www.youtube.com/watch?v=MAXTm-rIYDw).
- BGG: https://boardgamegeek.com/boardgame/13/catan (id 13 confirmed via
  search index; BGG itself 403s curl with a Cloudflare check. Note BGA's
  internal `bgg_id:325` is not the BGG id.)
- BGA help (rules summary incl. dev-card counts, Friendly Robber/Easy Start
  variants): https://en.doc.boardgamearena.com/Gamehelpcatan
- TTS fallback was not needed (BGA art is complete for the base game); the
  known Steam Workshop mod is "The Settlers of Catan" / "The Scripts of
  Catan" if scans are ever wanted.

## Not included (available at the same BGA release if expansions follow)

Cities & Knights: `img/ck_progress_cards.jpg` (5×6), `ck_cardbacks.jpg`,
`ck_knights.png`, `ck_barbarians.png`, `ck_citylvls.jpg` (+ `sixth_ck_*`).
Seafarers: `img/ships.png` (6×8, ships per colour/direction),
`sea_wonders.webp`, `sixth_cat_icons.webp` sea tokens. 5–6 player art is the
`sixth_*` set already included. Event art `event_0104.png` skipped.
