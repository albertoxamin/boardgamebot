# Tinderblox assets

Dexterity campfire stacking (Rob Sparks, Alley Cat Games), 2–6
players. No Board Game Arena version exists, so the art here is
drawn for this bot (solid-colour 3D logs/fire cubes in the Mini
App, PIL cover) rather than taken from BGA/TTS sprites. Steam
Workshop (Tabletop Simulator, app 286160) was searched directly
on 2026-12-27: exact search "tinderblox" returns 0 entries, so
no TTS mod exists to take art from.

- Rules reference: https://geekmom.com/2020/02/tinderblox/
- BGG: https://boardgamegeek.com/boardgame/295192/tinderblox
- `rulebook.pdf` is our own one-page summary of how the game works
  in this bot, not the publisher's rulebook.

## Deck caveat

The physical game has 23 instruction cards, 20 logs and 20 fire
cubes (red/yellow) plus tweezers, but the exact 23-card
distribution is not published in the sources available to us.
`tinderblox.py` therefore uses a plausible recreation — 12 single,
8 pair and 3 triple arrangements, 4 of them switch-hands — whose
piece totals exactly fit the supply (17 logs after the 3-log base,
10 red + 10 yellow cubes). It is not claimed to be the printed
deck; swap `DECK` in `tinderblox.py` if the real list surfaces.

## Physics + replay

Placement is server-authoritative: the Mini App sends x + z +
yaw, the engine (`tinderblox.py`) runs a deterministic
fixed-timestep 3D rigid-body simulation (box bodies with
quaternions, OBB SAT collision, impulse resolution with
friction, sleeping) and records keyframes every
80 ms as `last_replay` (plus a bounded `replay_history` so pollers
who missed intermediate NPC turns can catch up). Every client —
placer, opponents, spectators, TV — plays the keyframes back
identically once; final settled positions are the authoritative
state and the replay ends exactly there.

Switch-hands cards (non-dominant hand in the real game) become a
seeded tweezers shake: the server adds a small random x/z/yaw
offset, visible in the replay, and the UI warns before placing.

Rendering is an own lightweight WebGL renderer in
`scripts/tinderblox.js` (no Three.js): solid-colour shaded boxes
(wood-brown logs with lighter end caps, red/yellow fire cubes),
campfire-card ground with a stone ring, blob shadows, orbit
camera (drag elsewhere; drag the ghost to move it in the plane),
pinch/wheel zoom.

Setup is true 3D: easy side is 3 logs side by side parallel on
the campfire card; hard side is 2 parallel logs with the third
straddling across them at a 35° angle.
