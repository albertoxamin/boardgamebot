# White Castle Duel assets (FB-0364)

Requested by Annalisa. BGG:
https://boardgamegeek.com/boardgame/438936/the-white-castle-duel ·
How to play: https://www.youtube.com/watch?v=Orq8zcmgAwk ·
Rulebook: https://devirinvestments.s3.eu-west-1.amazonaws.com/media/8436607949947-Rules-EN-1.pdf

## Sources

- Devir EN rulebook PDF (24 pp, image-only), read visually page by
  page. `rulebook.pdf` here is rebuilt from 110 dpi page renders
  (3.2 MB instead of the original 17 MB; no ghostscript on the VM).
- Board Game Arena public release `thewhitecastleduel/261126-1112`:
  sprite sheets + CSS (grids, slot coordinates). The BGA table
  Annalisa linked (969872651) returned 403 from this VM
  (login/approval-gated), so the public release was used instead;
  the client JS 404s at the release path, so all card/tile data was
  read off the sprite art cell by cell.
- Sheets in `images/` are the BGA files renamed
  `whitecastleduel-*.webp` (bytes are WebP despite the original
  .png/.jpg names): influence fronts+backs ×3 (4×3), lantern fronts
  (5×3), starting-resource fronts (3×2), activation tiles (6×1),
  location tiles (3×1, order white/red/black — verified visually),
  garden tiles (8×2, stone/plant rows), yard tiles (4×2,
  elite/basic rows), climbing tiles (6×2, light/grey rows),
  merchandise (3×2, common/luxury rows), board-left/right,
  lantern-token (white/red/black), clan-seals (blue/yellow),
  courtiers. Cover cropped from the castle board art.

## Assumptions / gaps

- Random setup only; the first-game printed layout (rulebook p.5
  photo) was not decoded.
- Social Climbing reward order within a tile: bottom box first
  (not verified against a live table).
- Courtier step 7 (printed top) grants no landing reward
  (unknown); moves beyond step 7 are illegal.
- Coins + Daimyo Seals storage cap 10: excess gains are lost
  instead of prompting to discard stored items to make room.
- Garden/Training/Courtier with no space or Clan Seals left is
  unavailable (Well benefit for a main adjacent action).
- Emergency anti-soft-lock: if no legal Lantern-token placement
  exists in the Outgoing round, a placement ignoring the colour
  rule is offered (not expected to occur).
