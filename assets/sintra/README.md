# Azul: Stained Glass of Sintra assets (game 57)

Michael Kiesling, art Chris Quilliams, Next Move / Plan B Games (2018).
2-4 players. BGA Premium, announced 2026-12-25 (gamepanel
`published_on 2026-12-25`, available since Dec 24):
https://en.boardgamearena.com/gamepanel?game=azulstainedglassofsintra
BGA help: https://en.doc.boardgamearena.com/Gamehelpazulstainedglassofsintra

## Sources / credits

- Board Game Arena public release
  `azulstainedglassofsintra/261214-1110` (slug + version from the
  gamepanel embedded JSON, game id 2937, premium): sprite sheets,
  client CSS (`azulstainedglassofsintra.css` at the release root)
  and client JS (`modules/js/Game.js`, which names the per-colour
  files). Base URL:
  `https://x.boardgamearena.net/data/themereleases/current/games/azulstainedglassofsintra/261214-1110/img/`
  fetched with a Mozilla user-agent. All art (c) Next Move Games /
  Board Game Arena; used here as in the other games in this repo.
- Cover: BGA gamemedia
  `https://x.boardgamearena.net/data/gamemedia/azulstainedglassofsintra/box/en_280.png`
  (280x280).
- `rulebook.pdf`: official English rulebook (6 pp, 2.7 MB) from
  https://cdn.1j1ju.com/medias/9f/65/7f-azul-stained-glass-of-sintra-rulebook.pdf
  Text-extracted and read in full; rules below are from it, cross-
  checked against the BGA help page and the printed board art
  (BGA help is imprecise on window scoring, see below).

## Files in `images/` (28)

Shared: `sintra-tiles.webp` (250x50), `sintra-factory.webp`
(250x250), `sintra-bag.webp` (128x128), `sintra-round-board.webp`
(258x338, round indicator + broken-glass track),
`sintra-first-player.svg`, `sintra-background-light.webp`
(553x231), `sintra-background-dark.webp` (2000x1533), `cover.png`.

Per player colour `<c>` in `5994a7` (blue), `ed3c4b` (red),
`e8c750` (yellow), `8c8b8a` (grey):
`sintra-board-a-<c>.webp` and `sintra-board-b-<c>.webp` (740x225,
palace wall only; the strips sit above it), `sintra-strips-<c>.webp`
(740x1070/1071), `sintra-glazier-<c>.webp` (92x136),
`sintra-cube-<c>.webp` (128x128, broken-glass marker).
BGA originals: `img/<c>/board-a.webp`, `board-b.webp`,
`strips.webp`, `glazier.webp`, `cube.webp`.

## Grid maps / layout (from BGA CSS, verified by viewing)

- Tiles sheet: 5 cells of 50x50, left to right = BGA colour ids
  1 white `#d8d9d7`, 2 yellow `#e1d454`, 3 teal `#4c8790`,
  4 pink/magenta `#9e2066`, 5 orange `#d26128`. Colour 0 is the
  first-player tile (`sintra-first-player.svg`). On BGA a tile is
  50x50 rotated 45 degrees (diamond).
- Strips sheet: 8 columns x 2 rows (`background-size: 800% 200%`;
  `--strip-number` 0-7 across, `--strip-side` 0 = top row,
  1 = bottom row). One strip cell is 92.5x535. Its 5 pattern
  spaces are 50x50 at left 21, tops 91/172/253/334/415.
- Player table 740x721: strips area 740x535 at top (8 slots of
  92.5), glazier row above it (top -56, height 68, glazier shown
  46x68), palace wall 740x225 at top 496 (overlaps strips by 39).
  Wall frame spaces 62x62 at left 22 in each 92.5 column, tops
  54 (top frame) and 132 (bottom frame).
- Round board 258x338: round spaces 46x46 at left 29, tops
  9/63.5/118/172.5/227/281.5 (rounds I-VI top to bottom, each
  labelled ":1"); broken-glass spaces at left 133, width 75,
  height 27, tops 21+30*i for i=0..9.
- Factory display 250x250; bag 128x128.

### Pattern strips decoded (top-to-bottom, W/Y/T/P/O = tile colours
1-5 above, J = grey joker, any colour)

Every colour has the same 16 faces (5 mono, 10 splits, 1 joker
face) but the front/back pairing and column order differ per
colour sheet. Column 8 side 0 is always the joker face. Use the
sheet matching the player's colour, strip identity = column.

```
5994a7 side0: PPPPP WWWWW TTPPP YYYYY OOTTT WTTTT POOOO WJOJP
5994a7 side1: PPWWW WWYYY TTTTT YYOOO OOOOO OWWWW YPPPP TYYYY
ed3c4b side0: OOOOO TTTTT YYOOO PPPPP WWYYY TYYYY OWWWW TJWJO
ed3c4b side1: OOTTT TTPPP YYYYY PPWWW WWWWW WTTTT POOOO YPPPP
e8c750 side0: YYYYY OOOOO WWYYY TTTTT PPWWW OWWWW YPPPP OJPJY
e8c750 side1: YYOOO OOTTT WWWWW TTPPP PPPPP POOOO TYYYY WTTTT
8c8b8a side0: PPPPP TTTTT OOTTT WWWWW YYOOO POOOO TYYYY PJYJT
8c8b8a side1: PPWWW TTPPP OOOOO WWYYY YYYYY YPPPP WTTTT OWWWW
```

### Printed values (verified on board + round-board art)

- Palace window scores, columns 1-8 left to right:
  **4, 3, 3, 2, 2, 1, 1, 2** (same on side A and B, all colours
  spot-checked blue + red).
- Side A ornaments sit between column pairs (1,2), (3,4), (5,6),
  (7,8); side B has no ornaments (marked "B" instead of "A").
- Broken-glass track, positions 0-9 top to bottom:
  **0, -1, -2, -4, -5, -8, -10, -12, -15, -18**.

## Rules summary (official rulebook)

Components: 9 factory displays, 4 palace boards, 32 pattern
strips (8/player), 4 glaziers, 8 markers, 100 pane pieces
(20 per colour x5), scoring board, starting-player tile, bag,
glass tower (discard).

Setup: factories orange side up, 5/7/9 for 2/3/4 players.
Everyone uses the same palace side (A or B; only final scoring
differs). Each player shuffles their 8 double-sided strips and
places one at random above each of the 8 windows; side is random
except the joker strip, which must start joker-side **down**
(i.e. side 1 up, per the sheets above). Glazier above the
leftmost strip. Score markers at 0, broken-glass markers on the
top (0) space. Round indicator: one pane of each of the 5
colours shuffled onto spaces II-VI, then one random pane from
the bag on space I (so round colours are a permutation of the
5 colours for rounds II-VI, round I is a random 6th draw;
94 panes remain in the bag). Starting player fills each factory
with 4 panes from the bag.

Rounds: exactly 6. Starting player puts the starting tile in
the centre and takes the first turn; clockwise until factories
and centre are both empty. On a turn, either:

A) Advance a pattern:
   1. Pick **all** panes of one colour from one factory (rest
      of that factory slides to centre) or from the centre.
      First centre-pick of the round also takes the starting
      tile and moves 1 down the broken-glass track.
   2. Place them on **one** strip at or to the right of the
      glazier (move glazier there first; never left). Each pane
      goes on an empty space of its colour (joker spaces take
      any colour); spaces need not fill in order. Excess panes
      break: 1 broken-glass step each, panes to the tower. If
      no reachable strip has a matching space, all break; but
      if some reachable strip has at least one matching space
      you must use a strip with a matching space (you may pick
      a strip that fits fewer, breaking the rest).
   3. If that strip is now full (5/5), in order:
      a. Colour bonus: +1 per pane on the strip matching the
         round indicator's top (current round) colour.
      b. Keep 1 of the 5 panes, tower the other 4, put the kept
         pane in the window below: top frame space if empty,
         then flip the strip to its other side (glazier stays);
         if top frame already filled, bottom frame space, then
         remove the strip from the game (glazier stays above
         the empty slot). Kept colour matters only on side B.
      c. Score that window: its printed value plus the printed
         values of every window **to its right holding 1 or 2
         panes** (rulebook wording; BGA help's "completed
         windows to the right" is wrong/imprecise).
B) Move glazier back above the leftmost **strip** (not an empty
   slot) — whole turn, no panes. Illegal if already there.

Broken glass: each step down the track; reaching the bottom
(-18) space immediately loses 18 points and the marker returns
to the top (apply steps one at a time, so further breakage in
the same turn continues down from the top).

End of round: remove the top round-indicator pane to the tower;
starting player refills factories with 4 each from the bag,
refilling the bag from the tower if it empties (if still short,
some factories start under-filled). Glaziers and part-filled
strips stay as they are between rounds.

End of game (after round 6), final scoring in order:
1. +1 per full 3 panes left on your strips (floor(total/3)).
2. Lose the points shown beside your broken-glass marker.
3. Side A: per ornament, count filled frame spaces among the
   4 around it (both spaces of both adjacent windows):
   4 -> 10, 3 -> 6, 2 -> 3, 0-1 -> 0.
   Side B: (number of completed windows, both frame spaces
   filled) x (panes of one chosen colour on your windows),
   chosen to maximise.
Most points wins; tie broken by fewer points lost to broken
glass (total, including any -18 resets), then shared victory.

## Implementation notes / open choices

- BGA offers board side as a table option (`boardSide` a/b in
  the client); default side on BGA not verified from public
  assets — pick A as default, B as option, or offer both.
- Strip placement/side randomisation and the joker-side-down
  start are server-side on BGA; the decode above pins the faces.
- No private information anywhere: all hands/strips/windows are
  public, so no chat-leak surface. NPC needs the usual
  take-or-reset choice; resetting is a real tempo decision.
