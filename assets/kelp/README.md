# Kelp assets (FB-0365)

Requested by Annalisa. BGG:
https://boardgamegeek.com/boardgame/374595/kelp-shark-vs-octopus ·
How to play: https://www.youtube.com/watch?v=RuPmCXLwj9I ·
Rulebook: https://desktopgames.com.ua/games/8565/kelp_rules_eng.pdf

## Sources

- EN rulebook PDF v0.9.2 (20 pp), text-extracted and read page by
  page. `rulebook.pdf` here is rebuilt from 110 dpi page renders
  (3.3 MB instead of the original 29 MB; no ghostscript on the VM).
- Board Game Arena public release `kelp/261228-1200` (found via the
  gamepanel version field): sprite sheets + CSS (grids, cell maps)
  and the public client JS modules under `modules/js/` (effect
  vocabulary / state flow; card name/effect refs themselves are
  server-sent `gamedatas.refs`, not in the public JS). The BGA
  table Annalisa linked (969847003) redirects to login from this
  VM, so the public release was used instead, like White Castle
  Duel.
- Sheets in `images/` are the BGA files renamed `kelp-*.webp`
  (bytes are WebP despite the original .png/.jpg names):
  board (1200×1555, zone values 2+/4+/5+ and the 20 current
  spaces measured off the art), octopus cards (7×5 cells of
  295×411: 26 cards + 6 confrontation + back), shark cards
  (7×4 cells of 206×318: 23 cards + back), blocks (6×4 of
  100×140), growth tiles (3×3 of 220×164), dice (5×4 of 75×75,
  blue/yellow/red), css_sprites (shark, bags, hand-size tokens),
  bg. Cover cropped from the board art.

## Verified vs reconstructed

Verified from rulebook + printed art: all core rules (Octopus
2 actions, reveal costs, draw/discard+hide, swap/shuffle, Learn
gains, Eat adjacency + food effects, traps, double shell counts
2; Shark bag 7B/3Y/1R, Currents placement + decreasing chains,
mandatory move/no U-turn, search/strike zone values, Growth
tiles 3 dice each with the 4 printed abilities, stored Energy
3 slots / must-spend / one die to Hunger, market refill +
reduce-a-die, confrontation colour match + trash pair, 7 Hunger
= exhausted, FAQ edge cases), every card's type/colour and
reveal cost (octopus sheet), every Shark card's Energy cost and
dice granted (shark sheet), food/trap identities and effects.

Also verified: starter leaf icon = ids 1–6; Learn/Move/Hide/Eat
piles = ids 7–10/11–14/15–18/19–22 (Eat order Crab, Lobster,
Snail, Abalone); green ids 23–26 are the Adapt expansion and are
unused (Bites likewise). Named cards pinned by rulebook photos:
Nimble Dodge (2), Sneaking By (3), Sharp Senses (9, Learn 2 with
one gained card to hand), In Plain Sight (15). Shark art pairs
pinned by rulebook photos: Swift (4,6), Daring (7,8), Observant
(9,13), Reactive (10,17), Vigilant (12,15). Confrontation
escapes verified (rulebook photos + client JS): Fight = move
Shark to a chosen den, Flight = hide Octopus and optionally
shuffle it with 1 other hidden block, Flinch = swap Octopus
with an adjacent block. The client JS effect vocabulary
(swap adjacent, trap-swap, shuffle 2, shuffle 3 with centre /
Octopus preselected, double swap, hide variants, Learn specials)
is implemented where the mapping is pinned or strongly implied
by name/cost.

Reconstructed (documented gap): exact per-id name/effect text
for the remaining Octopus cards and the unpinned Shark cards
lives in BGA server refs / translation data and is not public.
Those effects are rebuilt from the rulebook clarifications
(Fast Learning, Taking Chances, Cloud of Ink, Sudden Evasion;
Shark Aggressive/Agile/Hostile/Hungry/Relentless/Ruthless)
scaled by printed cost/type, with plausible names where the
rulebook doesn't name the card. The Shark sheet has 23 cards
while the base game has 20 — which 3 are expansion-era is not
verified, so all 23 are in the deck. The current-space movement
graph is reconstructed from the board path lines. Growth-tile
dice return to the bag as blue (slot colours aren't tracked).
First seated player is the Octopus (lobby order = role choice).
