# Pergola assets (FB-0366)

Requested by Annalisa with a BGA table link
(https://boardgamearena.com/tableview?table=971974751 — needs a BGA
login from this VM, like Kelp/White Castle Duel).
BGA: https://en.boardgamearena.com/gamepanel?game=pergola ·
How to play: https://www.youtube.com/watch?v=mX-nqcoE4m4 ·
Official rulebook PDF:
https://files.rebel.pl/files/instrukcje/Pergola_rulebook.pdf
(the publisher host returned 403 from the build VM; `rulebook.pdf`
here is a summary of the official rules, cross-checked against the
rulebook text mirror at rulespal.com and the BGA game help page).
BGG numeric id was not verified, so no BGG link is claimed.

Designers Michał Gołąb Gołębiowski & Przemek Wojtkowiak, Rebel
Studio (2025), art Karolina Kijak. 1-4 players in the box; this
adaptation is 2-4 (solo variant not implemented).

## Sources

- Board Game Arena public release `pergola/261023-0759` (from the
  gamepanel version field): sprite sheets, client CSS (sprite
  grids, cascade stone positions, lily positions) and client JS
  (stone insects, action order, lily insect identities).
- Sheets in `images/` are the BGA files renamed `pergola-*.webp`:
  tools (992×1336, 16×4 cells — 63 tools + 1 empty), leaves
  (465×510, 5×6: colours × bee/bee+flutter/butterfly/
  butterfly+flutter/ladybug/ladybug+flutter), insects (3×1
  bee/butterfly/ladybug), hollyhocks (3×1 blue/red/yellow),
  magnolias (single/double), buttercups (2×1 small/large),
  lanterns (4×2 blue/pink/magenta/orange), honeypots (4×2
  lantern/ladybug/butterfly/leaves), pond, action boards,
  dragonflies large/medium (4×1 buttercup/magnolia/hollyhock/
  lavender), small dragonfly, lavender leaf/flower, frogs,
  birdhouses, player board (first of the 4 garden boards),
  background, score help, waterdrop, leaf board. Cover is the BGA
  box image (`data/gamemedia/pergola/box/en_280.png`) at 512×512.

## Verified vs reconstructed

Verified by viewing the sheets cell by cell: every tool's 2 printed
components. The decoded totals match the component supply exactly
(11 hollyhocks per colour, 10+10 buttercups, 19 lavender leaves,
14 double + 12 single magnolias, 4 lanterns of each type, 4 of each
insect on tools), which pins the decode. Also verified: leaf
composition, action order (Flutter, Bird Flight, Water Drip, Frog
Jump), cascade stone insects (client JS template), pond insect
lilies (2 ladybug, 4 butterfly, 6 bee; 1/3/5/7 dragonfly), all
scoring values (rulebook; note BGA help wrongly says hollyhock
sets 6/2/1 — rulebook says 6/3/1).

Reconstructed (server-side on BGA, not in public assets):
- Cascade stream graph: edges inferred from the board art and CSS
  stone positions (5 drips from start to bonus along any stream).
- Which dragonfly type sits on which bright lily: fixed as
  1=hollyhock, 3=magnolia, 5=buttercup, 7=lavender. Pond adjacency
  is ring + centre lily from the art.
- 3-player tool set = shovels + rakes + hoes (rulebook shows sets
  only as diagrams; 2p shovels+hoes and 4p all four confirmed by
  arithmetic: 15 turns each + 3 tools left over).
- Blue lantern decision is offered after enriching instead of at
  tool-pick time. Supply exhaustion skips the gain. A frog with no
  valid jump loses the action.
