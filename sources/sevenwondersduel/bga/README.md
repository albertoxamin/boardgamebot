# BGA source material (FB-0336)

Table: https://boardgamearena.com/tableview?table=966665112
Game slug: `sevenwondersduel`. The public table page confirms the
two expansion options: gameoption_105 "Expansion: Pantheon" and
gameoption_110 "Expansion: Agora" (the lobby toggles). No YouTube /
tutorial link appears in the table or game-panel HTML; FB-0337
later supplied three tutorial videos (base/Agora/Pantheon) and the
three rulebook PDFs, now wired as lobby buttons. BGG:
https://boardgamegeek.com/boardgame/173346/7-wonders-duel

Extracted from the public pages (2026-12-21):
- `box.png` — https://x.boardgamearena.net/data/gamemedia/sevenwondersduel/box/en_180.png?h=1651658789 (180×180; cover is this upscaled to 400×400)
- `banner.jpg` — https://x.boardgamearena.net/data/gamemedia/sevenwondersduel/banner/default.jpg?h=1654731320 (1386×400)

The game client itself (themereleases JS/CSS + card sprite sheets)
needs a BGA login: `https://boardgamearena.com/1/sevenwondersduel?table=966665112`
returns the login page and
`https://x.boardgamearena.net/data/themereleases/current/games/sevenwondersduel/sevenwondersduel.js`
404s without the release id. So card faces in the Mini App are
generated CSS faces (colour band + name + cost/effect icons), not
BGA sprites. If Albert opens the table logged in, the release id
from the page source would let us swap in the real sheets.

Update (FB-0341): the Mini App now uses real card faces sliced
from a Tabletop Simulator mod instead of generated CSS — see
`../tts/README.md`.
