# Board games Telegram Bot

Play Board games with friends in a Telegram group. Pure Python 3
stdlib (bot + engine), game state in a local JSON file. No npm/pip needed
to run the bot itself.

## 1. Create the bot (BotFather — the "new" API)

There is **no official HTTP BotFather API**. Bots are created two
programmatic ways, both via MTProto (a user login, `api_id`/`api_hash`
from https://my.telegram.org/apps), plus the manual chat:

| Path | How |
|---|---|
| **Managed bots (new)** | MTProto `bots.createBot` — a *user* creates a bot controlled by a manager bot that has `bot_can_manage_bots`. Requires an existing manager bot. Its token is then fetched with the Bot API `getManagedBotToken` (manager bot's token + managed bot's `user_id`); `replaceManagedBotToken` rotates it, `get/setManagedBotAccessSettings` control who may use it. `create_bot.py --managed` does this if `MANAGER_BOT_TOKEN` is set. |
| **Automate @BotFather** | MTProto user client sends `/newbot` to @BotFather and answers name/username (what `telegram-bot-manager`/GramJS does). **This is how `@flip7groupbot` was created** (api_id 56669, phone login + 2FA, token saved to `.env`). |

The managed-token endpoints **cannot** be used for a regular
BotFather-created bot: `getManagedBotToken` called with `@flip7groupbot`'s
own token returns an HTTP error (verified) — it requires a *manager* bot's
token and a managed bot's `user_id`. A regular bot already receives its
token in the BotFather chat.

Configuration of **either** kind of bot uses the bot's own token with the
Bot API `setMyName` / `setMyDescription` / `setMyShortDescription` /
`setMyCommands` endpoints (`create_bot.py --configure`, which registers the
27 commands in `COMMANDS` — one create command per game plus `/games`,
`/join_npc`, `/rules`, `/cancel`, `/start` and `/help`; verify with
`getMyCommands`) — no BotFather chat needed for that step.

`create_bot.py` implements both:

```bash
pip install telethon
export TELEGRAM_API_ID=... TELEGRAM_API_HASH=...   # my.telegram.org/apps
python3 create_bot.py --name "Boardgame Bot" --username flip7groupbot
# first run asks for your phone + login code; token is saved to .env
python3 create_bot.py --managed @YourManagerBot --name "Boardgame Bot" --username flip7groupbot
```

No credentials? It prints the manual steps: @BotFather → `/newbot` →
name → username (must end in `bot`) → copy token. Then set it in `.env`.

## 2. Run

Start the bot:

```bash
set -a; . ./.env; set +a     # or: export TELEGRAM_BOT_TOKEN=...
python3 bot.py
```

Then start the Cloudflare tunnel in a second process so the Mini App is
reachable over HTTPS (the bot serves the page/API on `:8080`):

```bash
# Live/named tunnel — TUNNEL_TOKEN from .env (hostname configured in Cloudflare)
set -a; . ./.env; set +a
./cloudflared-bin tunnel run --token "$TUNNEL_TOKEN"

# or a throwaway quick tunnel (prints a https://<random>.trycloudflare.com URL)
./cloudflared-bin tunnel --url http://localhost:8080
```

Keep both processes running (e.g. `watch.sh`, which restarts the bot and the
tunnel on new commits or crashes). Long-polls `getUpdates` (no webhook/server
needed). Only one process per token. State: `state.json` next to `bot.py`
(override `FLIP7_STATE`), written atomically after every update; restart-safe.

## 3. Play in a group

Add the bot to the group and make it **admin** (or @BotFather →
`/setprivacy` → Disable) so it can read commands etc.

```
/games              list the games you can start (with live chat status)
/<game>             create a lobby, e.g. /flip7 /azul /odin (also /<game>_join /<game>_start /<game>_rules)
/rules             how to play (reply to a board for that game's rules)
/cancel            reply to a game's board message to cancel that game
/start /help       show the help text (all games and commands)
/join_npc          add an NPC that plays by itself (Flip 7; other games: /<game>_join_npc)
```

Every game starts the same way: send its create command (or tap it in
`/games`), friends join with `/<game>_join` or the lobby's Join button, then
anyone taps Start (or `/<game>_start`). While a lobby has free seats it has
an "Add NPC" button (same as `/join_npc` and `/<game>_join_npc`) to seat
another NPC that plays by itself; NPCs get unique negative ids and
distinct names. Every lobby also has a "🎥 How to play" button linking to a
tutorial video, and a Mini App button that opens the game in the Telegram
Mini App (see below) — lobbies can be joined and started from there too.
Flip 7 also has the bot's own Hit/Stay buttons in chat.

Buttons enforce whose turn it is; action cards show target buttons to the
player who flipped them. Lobby boards are sent as the game's box-art photo
(board text as the caption, when it fits in the 1024-character caption limit)
and re-sent when the lobby changes. During play the board message is edited
in place when a move produces no events; when a turn does produce events
(e.g. a Flip 7 flip result) the board is re-sent as a fresh message and the
old one deleted, so the newest message always carries the buttons.

## Mini App (Telegram, synced)

`assets/shared/flip7.html` is the single Mini App shell for all games
(each game has its own view script under `assets/<game>/scripts/`). The bot
process itself serves the page + JSON API on `:8080` (`GET /api/games`,
`GET /api/game?chat_id=`, `POST /api/create`, `POST /api/move`, plus
per-game `/api/<game>/...` endpoints) sharing the *same* in-memory state as
Telegram polling, so Mini App and chat moves stay in sync (deck order never
exposed). Mini App `initData` is verified with the bot token (HMAC) to get
the user's id — **no user_id entry anywhere** (`/api/mygames` only returns
your games, `/api/game`/`/api/move` 403 without valid initData). Moves must
be by the current player/chooser, same as text buttons.

Any seated player can open **? → Flip the table**. The table tumbles in 3D
with explosions for 10 seconds, then returns to the live board. Tap **Back
to game** to skip it on your own screen. This reaction never makes a move,
pauses the game or changes the saved state.

There is no `/web` or `/play` command: the Mini App is opened from a board's
Mini App button or from `/games`. In groups the button is a plain URL to the
bot's Main Mini App direct link (`t.me/flip7groupbot?startapp=<chat_id>` for
Flip 7, `?startapp=<game><chat_id>` for the other games — BotFather: Bot
Settings → Configure Mini App → URL set; verified "Success! Mini App
settings updated"); in private chats it is a `web_app` button (`web_app`
inline buttons are private-chats-only — Telegram rejects them in groups with
`BUTTON_TYPE_INVALID`). Opening it in a group with no game yet auto-creates
one (you are the creator); friends tap *Join* in the lobby, anyone taps
*Start game*.
**Testing rule:** tests must use `FLIP7_STATE=/tmp/...` + a test port —
never the live `state.json` (a previous test overwrote it; `save_state`
now also keeps `state.json.bak`).
Card piles use generated SVG images (`assets/shared/images/cards/*.svg`, `web/make_cards.py` —
numbers colour-coded 0–12, modifiers, Freeze/Flip Three/Second Chance, deck back). JS is external with `data-cfasync="false"` and no inline
`onclick` handlers, because Cloudflare Rocket Loader (on `xamin.it`) rewrites
inline scripts/handlers and breaks them — verified served HTML contains no
Rocket-Loader-transformed scripts.

**Serving it:** the bot serves the Mini App itself on `:8080`, so the live
setup is just the Cloudflare Tunnel (tunnel ID and `TUNNEL_TOKEN` in the
server's `.env`, never committed) forwarding the tunnel hostname to
`http://localhost:8080`, with `FLIP7_WEB_URL` set in `.env` to that HTTPS
URL. (Host this yourself: create a tunnel with `cloudflared tunnel create`,
point its hostname at `localhost:8080`, and set `FLIP7_WEB_URL` to that
HTTPS URL.) Telegram requires HTTPS for Mini Apps, so a plain
`http://localhost` URL won't open in-client. `web/server.py` is only a
static-file server for local testing of the page — it does not serve the
`/api/*` endpoints, so synced play through it does not work.

**Legacy Telegram HTML5 Game:** `FLIP7_GAME_URL` +
`FLIP7_GAME_SHORT_NAME` are still read (register a short name in @BotFather
via `/newgame`), and the bot still answers `game_short_name` callbacks with
the game URL — but nothing sends a game message any more (there is no
`/play` command), so this path is currently unused.
## TV mode (all games, FB-0358)

A plain URL, **not tied to Telegram**: open `/tv` on the TV (e.g.
`https://flip7.xamin.it/tv`), pick a game, and the screen shows the
public board big with a QR code and a 5-character room code. Each
player scans the QR on their phone, enters a name (no Telegram
account), and plays from the phone — private hands stay on the
phone, the TV only ever shows the spectator board (`viewer=None`).
The first joiner is the creator and starts from their phone; lobby
options, NPC fill and rematch work as in the Mini App. Identity is a
token stored on the phone, so a refresh rejoins the same seat;
joining closes once the game starts (latecomers spectate). Rooms
live in `state["tv"]`, expire after 24 h, and never send Telegram
messages (synthetic chat ids in a reserved range are guarded in
`api()`/`send()`/`send_board()` and friends).

The TV tab that created the room can **Change game** or remove seats
under **Players** before play starts. Switching keeps the QR code, room
code, players and NPCs but resets game options. Remove extra seats before
choosing a smaller game. **Cancel game** closes the room for everyone
after confirmation, even during play. These controls use a separate
host token kept in the creating tab, never the shared join link.

All games are enabled: 🎴 Flip 7, ⚔️ Regicide, 🛡️ Odin,
🍃 13 Leaves, 😈 Let's Summon Demons, 🐶 Spots, 🎲 Ludo, 🎲 Yahtzee,
🦋 Fliptoons, 🏰 Castle Combo, 🛥️ Tornado Splash,
🥬 Abandon All Artichokes, 💍 Fellowship of the Ring, 🔷 Azul,
🎯 Toy Battle, 🗾 Tokaido Duo, 🏜️ Altay, 🏴‍☠️ Black Flag,
⚔️ Rumble Nation, 🪡 Fadenfroh, 🍿 Popcorn, 🐡 Fugu, 🏔️ Lodge,
☕ Café Baras, 🌾 Harvest, 🫙 River Valley Glassworks, ⛵ Knarr,
🕵️ Agent Avenue, 🏝 Catan, 🏔️ Solstis, ☕ Coffee Rush, 🥗 Point Salad,
🌲 Forest Shuffle, 🧪 Potion Explosion, 🚀 The Crew, 🌍 Biomos,
🧙 Carnuta, 🏰 Wandering Towers, 🔮 Res Arcana,
🐚 Sea Salt and Paper, 🌳 Reforest, 🦁 Harmonies, 🏞️ Parks,
🏰 Citadels Duel, 🫏 Finca, 💌 Love Letter, 🏺 7 Wonders, 🏛️ 7 Wonders Duel,
🧚 Pixies, 🐠 Shallow Sea, 🌸 Everbloom, 🧱 Rummikub, 🔥 Tinderblox,
🏯 White Castle Duel, 🦈🐙 Kelp, 🌿 Pergola, 🪟 Azul: Sintra. Player caps come from the registry
(Spots needs 2 in TV: its engine minimum, despite a 1-player
catalog entry).

Flip 7 keeps its custom TV board; every other game reuses its
existing Mini App UI untouched — the TV page embeds the shared Mini
App page in an iframe (spectator on the TV, seated player on the
phone) with a small shim (`window.__TV` in
`assets/shared/flip7.html`) that fakes the Telegram WebApp identity
and rewrites `apiJson` calls to `/api/tv/*` with room+token. The QR
code is generated locally (`qr.py`, stdlib-only byte-mode encoder,
EC level M — no external QR service), and the join URL is built
from the page's own origin so it works on any host.
Page: `assets/tv/tv.html` + `assets/tv/scripts/tv.js`;
API: `POST /api/tv/create|join|move|host`,
`GET /api/tv/game|games|qr`.
Tests: `tests/test_tv_fb0358.py`, `tests/test_tv_all_games.py`
(picker/dispatch, start + first move + spectator privacy per game).

## Flip 7 (2-6 players)

BGG: https://boardgamegeek.com/boardgame/420087/flip-7

Sources: official rulebook (bghub.org/r/flip7.pdf), Asmodee "How to Play
Flip 7", The Ludarium academy guide. The official rulebook is stored in
`assets/flip7/rulebook.pdf`.

- **Deck (94):** numbers `0×1, 1×1, 2×2 … 12×12` (79) · modifiers
  `+2 +4 +6 +8 +10 x2` (6) · actions `3× Freeze, Flip Three, Second Chance` (9).
- **Round:** dealer deals 1 face-up card to each player (actions are
  resolved as they are dealt). Then players in turn order choose
  **Hit** (flip another card) or **Stay** (bank points, sit out; needs ≥1 card).
- **Bust:** a second number card matching one you already have → out, **0 pts**.
  Modifiers/actions can never bust and don't count toward 7.
- **Flip 7:** 7 unique numbers → round ends immediately, **+15 bonus**.
- **Scoring:** sum numbers → `x2` doubles the *numbers only* → add `+` modifiers → +15 if Flip 7.
- **Actions** (the player who flips it picks any *active* player):
  - *Freeze* – that player banks and leaves the round.
  - *Flip Three* – that player flips the next 3 cards; stops on bust/Flip 7.
    A Second Chance works during it; Freeze/Flip Three drawn during it are
    deferred until after the 3 cards (and only used if not busted).
  - *Second Chance* – keep 1 max; on a later duplicate, discard both and stay in.
- **Between rounds:** round cards are set aside (not reshuffled), dealer
  rotates; discards are only reshuffled when the deck runs out. **First to
  200** wins; a tie at 200+ plays extra rounds until one unique winner.

*Bot adaptations:* cards are public/face-up (as in the physical game, so the
group sees every flip); minimum 2 players to start (official game is 3+ —
`/flip7_start` just needs 2); deferred Freeze/Flip Three are chosen by the
Flip-Three player; a Freeze during the initial deal removes that player
from the rest of the initial deal.

Text commands: `/flip7` (create), `/flip7_join`, `/flip7_join_npc`,
`/flip7_start`, `/flip7_rules`, `/cancel` (reply to the board, creator).

### 😈 Flip 7 Revenge (With a Vengeance, FB-0303)

`/flip7revenge` creates a Revenge lobby (or toggle 😈 in a Flip 7 lobby /
Mini App; `/flip7_revenge` / `/flip7_classic`). Deck 108: numbers
`1×1 … 13×13` with **The Zero** (score 0 unless Flip 7, must keep hitting),
**Unlucky 7** (discard all your other cards when you receive it) and
**Lucky 13** (may hold a second 13, both count toward Flip 7) replacing one
copy each; modifiers `-2 -4 -6 -8 -10 ÷2` played on any non-busted player
(stayed players are not safe); actions `2× Just One More!, Flip Four!,
Steal, Swap, Discard`. The drawer assigns Just One More / Flip Four /
Steal / a modifier to a player (a Steal assignee taps the card they take);
Swap/Discard cards are tapped on the board by the drawer. Swap/Steal can
bust (both sides of a Swap); Flip Four defers actions/modifiers until
after the 4. Scoring: sum → `÷2` halves (floor) → subtract modifiers
(floor 0) → +15 Flip 7. Card art: BGA `flipsevenwithavengeance` sprite
sheet (`assets/flip7/images/flip7-revenge-cards.webp`, 7×4). Brutal Mode
is not implemented. Engine: `game.py` (`mode="revenge"`) +
`tests/test_flip7_revenge_fb0303.py`.
Mini App: board button = `?startapp=<chat_id>` (same Main Mini App).
Engine: `game.py` + `tests/test_game.py`.

A full 3-player game was also simulated end-to-end (hits/stays/actions/
round rotation → a winner at 200+ in 13 rounds) with the Telegram layer
mocked out.

## Regicide (2-4 players)

BGG: https://boardgamegeek.com/boardgame/307002/regicide

Co-op vs 12 royals (J 10/20, Q 15/30, K 20/40), 2–4 players, hand limit 7/6/5.
The official rulebook is stored in `assets/regicide/rulebook.pdf`.
Text commands (distinct from Flip 7): `/regicide` (create, also auto-creates from the
Mini App), `/regicide_join`, `/regicide_start` (anyone), `/regicide_play 7h` (played card
becomes public; combos/Ace-pairs/joker via Mini App private hand UI), `/regicide_yield`,
`/regicide_discard 4s`, `/regicide_rules`, `/regicide_cancel` (creator). Hands are private:
boards show only hand counts, the API returns only *your* hand (`/api/regicide/mygames`,
`/api/regicide/game`, `POST /api/regicide/move` + `/api/regicide/create`, initData-only).
Mini App: Flip 7 board button = `?startapp=<chat>` (Flip 7 view), Regicide board button =
`?startapp=regicide<chat>` — same Main Mini App, page routes by `start_param`. Engine:
`regicide.py` + `test_regicide.py` (setup counts, combo validation, exact-kill, discard/lose,
jester/yield).

## Odin (2-6 players)

BGG: https://boardgamegeek.com/boardgame/406854/odin

Odin (Helvetiq), 2–6 players. A card-shedding game: lead with a set of
same-colour or same-number cards whose digits, sorted high to low, form a
number that beats the table — then take one card from the previous set.
Everyone starts at 15 points and loses 1 per card left in hand at the end
of each hand; first to 0 wins. The official rulebook is stored in
`assets/odin/rulebook.pdf`.
Text commands: `/odin` (create), `/odin_join`, `/odin_join_npc`,
`/odin_start`, `/odin_play <cards>`, `/odin_pickup <card>`, `/odin_pass`,
`/odin_score`, `/odin_cancel` (creator), `/odin_rules`. Mini App: board
button = `?startapp=odin<chat>` (same Main Mini App, routed by
`start_param`). Engine: `odin.py` + `tests/odin/test_odin.py` (setup and
deck, set values, lead/response rules, pickup and passing, going out and
scoring).

## 13 Leaves (3-6 players)

BGG: https://boardgamegeek.com/boardgame/434442/13-leaves

13 Leaves, 3–6 players. Shed your hand by playing sets onto the ends of the
row: the first lead plays any set of the same value, then you play onto the
left or right end — at least as many cards as that end stack, with a value
below the lowest (left) or above the highest (right). First to empty your
hand wins. The lobby shows the game's box art
(`assets/leaves/images/leaves-cover.jpg`).
Text commands: `/leaves` (create), `/leaves_join`, `/leaves_join_npc`,
`/leaves_start`, `/leaves_play <value> <count>` (e.g. `/leaves_play 5 2`),
`/leaves_pass`, `/leaves_cancel` (creator), `/leaves_rules`. Mini App:
board button = `?startapp=leaves<chat>` (same Main Mini App, routed by
`start_param`). Engine: `game_modules/leaves.py` +
`tests/leaves/test_leaves.py` (deck and deal, lead and play, stack
extension, passing, win on empty hand).

## Let's Summon Demons (2-5 players)

BGG: https://boardgamegeek.com/boardgame/325829/lets-summon-demons

Let's Summon Demons (Cryptozoic, 2021), 2–5 players. Roll 2d6 to activate
everyone's matching cards, buy Block cards for souls, and summon demons by
discarding Block cards — first to 3 summoned demons AND 10 souls wins.
The official rulebook is stored in `assets/lsd/rulebook.pdf`.
Text commands: `/lsd` (create), `/lsd_join`, `/lsd_join_npc`, `/lsd_start`,
`/lsd_roll`, `/lsd_buy <1-5>`, `/lsd_summon <demon> <sacrifices...>`,
`/lsd_end`, `/lsd_score`, `/lsd_cancel` (creator), `/lsd_rules`. Mini App:
board button = `?startapp=lsd<chat>` (same Main Mini App, routed by
`start_param`). Engine: `lsd.py` + `tests/lsd/test_lsd.py` (setup, roll
activations, buy and summon, win check).

## Spots (1-4 players)

BGG: https://boardgamegeek.com/boardgame/372559/spots

Spots (CMYK), 1–4 players. A push-your-luck dog dice game: do tricks to roll
dice and fill the spots on your dog cards, then score completed dogs — first
to 6 scored wins. Bury too many dice in your yard (over 7) and you bust,
losing the dice on your unscored dogs. The official rulebook is stored in
`assets/spots/rulebook.pdf`.
Text commands: `/spots` (create), `/spots_join`, `/spots_join_npc`,
`/spots_start`, `/spots_trick <tile>`, `/spots_place <die#> <dog> <spot#>`
(or `/spots_place <die#> yard`), `/spots_reroll`, `/spots_score`,
`/spots_cancel` (creator), `/spots_rules`. Mini App: board button =
`?startapp=spots<chat>` (same Main Mini App, routed by `start_param`).
Engine: `spots.py` + `tests/spots/test_spots.py` (setup, tricks/placement
and bust, scoring and auto-score, reroll and win).

## Ludo (2–4 players)

Use `/ludo`, `/ludo_join` or `/ludo_join_npc`, then `/ludo_start`.
Roll with `/ludo_roll` or tap the die in the Mini App. If only one pawn can
move, it moves automatically. If several can move, use `/ludo_move 1` (1–4)
or tap a highlighted pawn.
In three- and four-player games, the first winner keeps first place. Any
seated player can choose **Keep playing** (`/ludo_continue`) to race for the
remaining places or **End now** (`/ludo_end`) to rank everyone else by score.
The first choice counts. Finished players skip turns, and the game ends
when only one player remains. Two-player games end immediately on a win.
`/ludo_rules`, `/ludo_cancel` (creator) and `/ludo_rematch` are also available.

The Mini App allows your own private chat or verified group membership.
Telegram only guarantees [membership checks](https://core.telegram.org/bots/api#getchatmember)
when the bot is a group administrator. If verification fails, use chat commands.

All player counts use the full 52-space board, including unused arms.
Two players start opposite each other (green and blue). Six lets you enter
or move, then roll again. Land on opponents to capture them. Reach
the centre by exact roll with all four pawns to win. See
[art credits](assets/ludo/CREDITS.md).

## Yahtzee (2-6 players)

BGG: https://boardgamegeek.com/boardgame/2243/yahtzee

Classic Yahtzee, 2–6 players: roll 5 dice up to 3 times (keep any dice
between rolls), then fill one of 13 boxes. Upper section 63+ earns a +35
bonus; Yahtzee is 50 and each extra Yahtzee after that is +100. Game ends
when everyone has filled all 13 boxes; highest total wins. The official
rulebook is stored in `assets/yahtzee/rulebook.pdf`.
Text commands: `/yahtzee` (create), `/yahtzee_join`, `/yahtzee_start`,
`/yahtzee_roll [positions to keep]` (e.g. `/yahtzee_roll 1 3 5`),
`/yahtzee_score <category>` (or tap the buttons), `/yahtzee_rules`,
`/yahtzee_cancel` (creator), `/yahtzee_join_npc`.
Mini App: board button = `?startapp=yahtzee<chat>` (same Main Mini App,
routed by `start_param`). Engine: `yahtzee.py` + `test_yahtzee.py` (score
table, upper bonus, extra-Yahtzee bonus, full game to end).

## Fliptoons (2-4 players)

BGG: https://boardgamegeek.com/boardgame/449185/fliptoons

Fliptoons Season 1, 2–4 players. Each round you flip cards into a 3×2
grid, score its fame, then take 2 market actions (hire a market card, or
dismiss one of your own face-up cards). Hired cards go on top of your deck
for the next round. Reaching 30 fame triggers the Final Flip; most fame at
the end wins (Critic's Choice gives +3 to the leader). The official
rulebook is stored in `assets/fliptoons/rulebook.pdf`.
Text commands: `/fliptoons` (create), `/fliptoons_join`,
`/fliptoons_start`, `/fliptoons_hire <1-5>`, `/fliptoons_dismiss <card>`,
`/fliptoons_skip`, `/fliptoons_choose <option>` (for pending abilities),
`/fliptoons_rules`, `/fliptoons_cancel` (creator), `/fliptoons_join_npc`.
Mini App: board button = `?startapp=fliptoons<chat>` (same Main Mini App,
routed by `start_param`). Engine: `fliptoons.py` + `test_fliptoons.py`
(full card abilities, market, final flip).

## Castle Combo (2-5 players)

BGG: https://boardgamegeek.com/boardgame/416851/castle-combo

Castle Combo (Grégory Grard & Mathieu Roussel, 2024), 2–5 players. Recruit
characters from the Castle and Village markets into a 3×3 tableau: each
card grants an immediate ability and scores from shields, sets, positions
and stored gold, and the Messenger pawn decides which row you may buy from.
Most points wins. The official rulebook is stored in
`assets/castlecombo/rulebook.pdf`.
Text commands: `/castlecombo` (create), `/castlecombo_join`,
`/castlecombo_join_npc`, `/castlecombo_start`, `/castlecombo_buy <card id>`,
`/castlecombo_flip <card id>`, `/castlecombo_move`, `/castlecombo_renew`,
`/castlecombo_choose <value>`, `/castlecombo_cancel` (creator),
`/castlecombo_rules`. Mini App: board button =
`?startapp=castlecombo<chat>` (same Main Mini App, routed by `start_param`).
Engine: `castlecombo.py` + `tests/castlecombo/test_castlecombo.py` (deck and
start, messenger, placement, costs and discounts, buy and pending choices).

## Tornado Splash (2-5 players)

BGG: https://boardgamegeek.com/boardgame/444648/tornado-splash

Tornado Splash (Arclight Games, 2025), 2–5 players. Each racer picks one of
6 jet skis (each with its own 20-card deck of straight/curve cards worth 1–2
spaces; boats differ in Speed/Handling stars and weight). Every round:
rank racers by proximity to the finish (ties → lighter boat), replenish
hands (1st draws to 4, last to 6, others 5; an empty deck returns your
played cards earliest-first), then play cards in rank order — max 3 spaces
per round, or 4 with the once-per-race boost. Passing a checkpoint requires
a curve card that turn; stopping exactly on it is free. The first racer to
reach or cross the finish wins, and the race runs until all but one are
finished. An optional Grand Prix runs 3 races over 4 courses with 5/3/2/0
points by finish. The official rulebook is stored in
`assets/tornado/rulebook.pdf`.
Text commands: `/tornado` (create), `/tornado_join`, `/tornado_start [gp]`,
`/tornado_pick <1-6>`, `/tornado_auto`, `/tornado_hand`, `/tornado_play
<card#...> [b]`, `/tornado_wait [card#...]`, `/tornado_next` (next GP race),
`/tornado_rules`, `/tornado_cancel` (creator), `/tornado_join_npc`.
Mini App: board button = `?startapp=tornado<chat>` (same Main Mini App,
routed by `start_param`). Engine: `tornado.py` + `test_tornado.py`.

## Abandon All Artichokes (2-4 players)

BGG: https://boardgamegeek.com/boardgame/302260

Abandon All Artichokes (Gamewright), 2–4 players. Everyone starts with 10
Artichokes in hand; a turn refills the 5-card Garden Row, harvests one row
card, plays any number of vegetable powers, then discards and redraws 5.
The turn auto-skips once the last vegetable is played (pending choices resolve first).
The Garden Stack holds 6 copies of each of the 10 vegetables; when 4+ of the
same vegetable appear in the row, that kind is reshuffled into the stack and
the row is refilled. Vegetables let you swap, draw, force discards, reveal
opponents' hands, and more. You win at the end of your turn only when the
refill leaves your hand with no Artichokes. The official rulebook is stored
in `assets/artichokes/rulebook.pdf`.
Text commands: `/artichokes` (create), `/artichokes_join`,
`/artichokes_join_npc`, `/artichokes_start`, `/artichokes_harvest <1-5>`,
`/artichokes_skip`, `/artichokes_play <card id or name>`, `/artichokes_end`,
`/artichokes_choose <value>`, `/artichokes_pass <card ids>`,
`/artichokes_rules`, `/artichokes_cancel` (creator), `/artichokes_rematch`.
Mini App: board button = `?startapp=artichokes<chat>` (same Main Mini App,
routed by `start_param`). Engine: `artichokes.py` + `test_artichokes.py`.

## Fellowship of the Ring (2-4 players)

BGG: https://boardgamegeek.com/boardgame/429293/the-fellowship-of-the-ring-trick-taking-game

The Lord of the Rings: The Fellowship of the Ring Trick-Taking Game
(Office Dog / Asmodee), 2–4 players, 18 chapters. Private hands, follow the
lead suit, Rings sealed until broken, and the 1 of Rings may claim a trick.
Each character has its own goal; the round is won only when all chosen
characters succeed. Chapters 1, 2 and 13 follow the published rules closely;
chapters 3–18 use simplified/approximated rosters and goals because the
printed chapter cards are not all available in digital form. The 2-player
mode also simplifies the printed "pyramid" hand into a normal two-handed game
(the One Ring is moved into a player's hand when it would be undealt). The
official rulebook is stored in `assets/fellowship/rulebook.pdf`.

Source reference: `sources/fellowship_of_the_ring_tts_scripted.tts`, a scripted
Tabletop Simulator mod save (v13.3) downloaded from
`https://cdn.steamusercontent.com/ugc/16687564503860619417/1E3511BEE3071CC159ABF49A2ECF013D501BDA2F/`.
The Mini App uses card and character art extracted from that save's sprite
sheets into `assets/fellowship/images/fellowship_cards/`; playable card names and character names
are taken from the save's card nicknames.

Text commands: `/fotr` (create), `/fotr_join`, `/fotr_join_npc`,
`/fotr_start [chapter]`, `/fotr_chapter <1-18>`, `/fotr_choose <key>`,
`/fotr_exchange <card> [target]`, `/fotr_back <card>`, `/fotr_play <card>`,
`/fotr_ring yes|no`, `/fotr_retry`, `/fotr_restart`, `/fotr_next`,
`/fotr_rules`, `/fotr_cancel` (creator). Mini App: board button =
`?startapp=fellowship<chat>` (same Main Mini App, routed by `start_param`).
Engine: `fellowship.py` + `test_fellowship.py`.

## Azul (2-4 players)

BGG: https://boardgamegeek.com/boardgame/230802/azul

Azul (Michael Kiesling, 2017), 2–4 players. Each round 5/7/9 factory displays
(2/3/4 players) are filled with four tiles; on your turn you take every tile
of one colour from a factory (the rest slide into the centre) or from the
centre (also taking the ⭐ first-player marker; a centre holding only ⭐ is not a
pick). Tiles go onto one of your pattern
lines (1–5 spaces, one colour per line, never a colour already on that wall
row); overflow lands on the floor line, whose seven spaces cost
-1,-1,-2,-2,-2,-3,-3 at the end of the round. Full lines tile the wall and
score the connected row + column groups; the game ends after the round in
which anyone completes a wall row, then +2/row, +7/column, +10/colour set
decide the winner (ties break on completed rows). The official rulebook is
stored in `assets/azul/rulebook.pdf`.

Text commands: `/azul` (create), `/azul_join`, `/azul_join_npc`,
`/azul_start`, `/azul_take <factory N|center> <colour>`,
`/azul_place <1-5|floor>`, `/azul_rules`, `/azul_cancel` (creator),
`/azul_rematch`. Mini App: board button =
`?startapp=azul<chat>` (same Main Mini App, routed by `start_param`).
Engine: `azul.py` + `test_azul.py` (drafting, wall scoring/floor penalties,
final bonuses, full-game simulation).

## Toy Battle (2 players)

BGG: https://boardgamegeek.com/boardgame/434654/toy-battle

Toy Battle (Repos Production, 2024), 2 players on the Castle Field board.
Each player has 20 troops (3 each of 8 types, 4 removed unseen); the first
player draws 3, then 4. A turn is either **draw 2** (rack limit 8) or **place
1 troop**. A troop needs a continuous line of your troops from your HQ (the
enemy HQ still needs connection); you may stack on your own troops freely,
and on an enemy troop only with a higher number. Kwak is a joker for enemy
troops. Effects: Skully draw 2, Cap'N place 1 extra, Jumbo discard an adjacent
enemy troop, Hook ignore connection for bases, XB-42 discard a random enemy
rack troop, Star draw 1, Roxy none. Special bases return one of your troops to
your rack. Surround a region to permanently claim its medals; capture the
enemy HQ or reach 7 medals to win. Racks are private. The official rulebook
is stored in `assets/toybattle/rulebook.pdf`.

Board/troop/medal art is extracted from the BGA game client and the Castle
Field layout comes from the BGA tutorial data. Text commands: `/toybattle`
(create), `/toybattle_join`, `/toybattle_join_npc`, `/toybattle_start`,
`/toybattle_draw`, `/toybattle_place <troop#> <base>`,
`/toybattle_choose <value>`, `/toybattle_rules`, `/toybattle_cancel` (creator),
`/toybattle_rematch`. Mini App: board button = `?startapp=toybattle<chat>`
(same Main Mini App, routed by `start_param`). Engine: `toybattle.py` +
`test_toybattle.py`.

## Tokaido Duo (2 players)

BGG: https://boardgamegeek.com/boardgame/363183/tokaido-duo

Tokaido Duo (Antoine Bauza, Funforge/Stonemaier, 2022), 2 players. Each
player controls a Pilgrim, a Merchant and an Artist. Each round the first
picker rolls 3 dice (Pilgrim 1/2/3/4/2/3, Merchant 1/2/3/1/2/3, Artist
1/2/3/1/1/2) and the draft is 1-2-1, first picker alternating. A chosen
character must move the exact die value. Pilgrim: clockwise around the
37-station ring (8 Coastal, 13 Temple, 7 Garden, 5 Hot Spring, 4 Seashore);
Temple x Garden = Faith, Temple 9 or Garden 6 ends the game. Merchant:
along Trade routes between 4 Mountain towns (draw 4/3/3/2 Wares) and 8
Coastal towns (sell for the Boutique price); 10 coins = 1 gold slab, 6th
slab ends the game, Commerce = 0/5/11/18/26/35/45. Artist: through 8 zones
(Paint or Gift a Painting); Culture = 0/2/4/7/10/14/18/23/28/34/40 for
0-10 Paintings gifted, 10th gift ends the game. Wave tiles (Hasty/Tranquil,
Crafty/Robust, Proficient/Inspired) and the Hot Spring token (repeat a move)
come from Seashore / Hot Spring stations.

Dice, Culture table, Boutique set (Pottery-3/4, Fan-3/2, Doll-3 x2,
Kimono-4 x2), ring order and zone adjacency were verified from a live BGA
table (spectated, no login) and the BGA sprite sheets, release 261120-2009;
the sprites are kept in `sources/tokaidoduo/bga/`. The official rulebook
is stored in `assets/tokaidoduo/rulebook.pdf`. Text commands:
`/tokaidoduo` (create), `/tokaidoduo_join`, `/tokaidoduo_join_npc`,
`/tokaidoduo_start`, `/tokaidoduo_pick <pilgrim|merchant|artist>`,
`/tokaidoduo_choose <value>`, `/tokaidoduo_rules`, `/tokaidoduo_cancel`
(creator), `/tokaidoduo_rematch`. Mini App: board button =
`?startapp=tokaidoduo<chat>` (same Main Mini App, routed by `start_param`).
Engine: `tokaidoduo.py` + `test_tokaidoduo.py`.

## Altay (2-4 players)

BGG: https://boardgamegeek.com/boardgame/334537/altay-dawn-of-civilization

A compact 2–4 player version of *Altay: Dawn of Civilization* (Simone Luciani,
2023). Factions keep their BGA starting decks; each turn you play action cards
to produce resources, acquire market cards, build settlements, fight Conquest
Markers or opponents, and invest in one achievement at a time. Final scoring
counts achievements, VP cards, settlements, VP markers, captured settlements,
and Conquest Markers (1 VP per three). Board, action-card, achievement-card,
marker and token art is extracted from the BGA client at version
`261121-1937`. The official rulebook and the Seafarers expansion rulebook
are stored in `assets/altay/rulebook.pdf` and
`assets/altay/seafarers-rulebook.pdf`.

The lobby includes a simplified BGA-compatible **Seafarers** option: two sea
zones and two island territories (conquest markers 3 and 2), 3 ships and 3
crews per player, ships/crews support for sea travel, sea-launched attacks,
coins as VP, Astronomy/Lighthouse achievements, Explorer/Sailor/Shipwright
cards, and one trade per turn (3 identical or 2 different resources for 1).
The Forgotten Sea board and Waterfolk are not implemented.

Text commands: `/altay`, `/altay_join`, `/altay_join_npc`,
`/altay_faction <name>`, `/altay_seafarers <on|off>` (creator, lobby),
`/altay_start`, `/altay_play <card#>`, `/altay_buy <card>`,
`/altay_build <territory>`, `/altay_attack <territory>`,
`/altay_develop <id>`, `/altay_trade <give[:count] ...> <receive>`,
`/altay_end`, `/altay_score`, `/altay_rules`, `/altay_cancel` (creator),
`/altay_rematch`. Mini App: board button = `?startapp=altay<chat>` (same Main
Mini App, routed by `start_param`). Engine: `altay.py` + `tests/altay/test_altay.py`.

## Black Flag! (4-8 players)

BGG: https://boardgamegeek.com/boardgame/472803/black-flag

A simplified digital version of *Black Flag!* (Emiliano Sciarra, 2026). Everyone gets a Captain, its Ship, a hidden Role and 4
cards (6th-8th players get 5); the Admiral is revealed. On your turn take a
Ship if you have none, draw 2, play any number of cards, then keep at most 5.
Shots hit within your Ship's Range; Sails add 1 to your effective distance,
while Telescope/Map add Range. Sailor and Parley can be played out of turn to
stop a Shot. Sinking a Ship moves the Treasure Chest toward the enemy flag,
discards its Equipment and earns the sinker a Doubloon. A Privateer/Pirate
with 4 Doubloons wins immediately, a nation wins when the Chest reaches its
flag, and an empty Hourglass forces a revealed symbol answer or elimination.
Some card and ship abilities are deliberately simplified; this is a
playable approximation, not a full rules conversion.

Card, Captain, Ship and board art is extracted from the Tabletop Simulator
component sheets into `assets/blackflag/images/blackflag-cards.webp`, `assets/blackflag/images/blackflag-ships.webp`,
`assets/blackflag/images/blackflag-board.webp` and `assets/blackflag/images/blackflag-cardback.webp`. The official rulebook is
stored in `assets/blackflag/rulebook.pdf`. Text commands:
`/blackflag`, `/blackflag_join`, `/blackflag_join_npc`, `/blackflag_start`,
`/blackflag_ship <row|deck>`, `/blackflag_play <card#> [target#]`,
`/blackflag_defend <card#>`, `/blackflag_pass`, `/blackflag_end`,
`/blackflag_ability`, `/blackflag_rules`, `/blackflag_cancel` (creator),
`/blackflag_rematch`. Mini App: board button = `?startapp=blackflag<chat>`
(same Main Mini App, routed by `start_param`). Engine: `blackflag.py`; tests
live in `tests/test_wiring.py`.

## Rumble Nation (2-4 players)

BGG: https://boardgamegeek.com/boardgame/266722/rumble-nation

A simplified 2–4 player digital version of *Rumble Nation* (S Renegade Games,
2022). Eleven castles (values 2-12) are shuffled face down. On your turn roll
3 dice, optionally reroll them all, then place each die's points as soldiers
in any area. Tactic cards can move/copy soldiers or swap dice before placing.
When every castle is revealed, wars are resolved from castle 2 to 12: the
player with the most soldiers plus reinforcements in adjacent areas wins the
castle; ties go to the higher sword chip. The winner sends reinforcements to
adjacent unresolved areas where they still have soldiers, and takes the
sword chip when winning castle 12. Most castles wins (tie: higher sword).
The 11th castle and half the sword chips are removed for 2 players, and only
3 tactic cards are in play.

Board, card, dice and token art is extracted from Board Game Arena into
`assets/rumblenation/images/rumblenation-board.webp`, `assets/rumblenation/images/rumblenation-cards.webp`,
`assets/rumblenation/images/rumblenation-dice.webp` and `assets/rumblenation/images/rumblenation-tokens.webp`. The official rulebook
is stored in `assets/rumblenation/rulebook.pdf`. Text commands:
`/rumblenation`, `/rumblenation_join`, `/rumblenation_join_npc`,
`/rumblenation_start`, `/rumblenation_roll`, `/rumblenation_reroll`,
`/rumblenation_deploy <die> <castle>`, `/rumblenation_tactic <option>`,
`/rumblenation_rules`, `/rumblenation_cancel` (creator),
`/rumblenation_rematch`. Mini App: board button = `?startapp=rumblenation<chat>`
(same Main Mini App, routed by `start_param`). Engine: `rumblenation.py`; tests in
`tests/rumblenation/test_rumblenation.py`.

## Fadenfroh (1-4 players)

BGG: https://boardgamegeek.com/boardgame/475685/fadenfroh

In Fadenfroh, you place fabric cards in your display. You receive victory points for the colors and symbols on the fabric cards in your display. When and for what exactly you receive victory points depends on the scoring cards of the current round.

However, your opponents are competing with you for fabric cards and useful materials. So, every round you have to decide anew: How long can I take materials before someone snatches up the ideal fabric cards?

Whoever has the most victory points at the end of the game wins! A solo mode
is included: start alone to play the rulebook's 1-player variant, rated by
total VP.

In this digital version of *Fadenfroh* (1 More Time Games): five rounds of drafting
fabric from a market of offers, threads, needles and the thimble. Players trade
three threads to draw and keep one card, stitch cards into three overlapping
rows (covering at least one placed half), and score rotating berry, animal,
flower and colour goals. Feather circles score for every active goal each
round; round five adds a B/C goal choice, remaining material and hoop points.
Ties are broken by the higher starting number. Solo games follow the rulebook
solo variant: a reveal after each shopping turn trims the market, passing
takes up to 2 adjacent cards, and the final VP total is rated 100+/130+/150+.
The engine resolves embroidery sequentially after the market for simpler bot play.

Fabric, scoring, starting-card, material and token art is extracted from Board
Game Arena into `assets/fadenfroh/images/fadenfroh-*.webp` (raw sheets also kept in
`sources/fadenfroh/bga/`). The official rulebook and scoring card overview are
stored in `assets/fadenfroh/rulebook.pdf` and
`assets/fadenfroh/scoring-overview.pdf`. Text commands: `/fadenfroh`,
`/fadenfroh_join`, `/fadenfroh_join_npc`, `/fadenfroh_start`,
`/fadenfroh_material <thread|needle|thimble>`, `/fadenfroh_pass <offer>` (solo: `<card#> [<card#>]`),
`/fadenfroh_keep <1-3>`, `/fadenfroh_place <card> <row> <left|right> <1|2> [needle]`,
`/fadenfroh_discard <cards>`, `/fadenfroh_bonus <B|C>`, `/fadenfroh_rules`,
`/fadenfroh_cancel` (creator) and `/fadenfroh_rematch`. Mini App: board button =
`?startapp=fadenfroh<chat>`. Engine: `fadenfroh.py`; tests in
`tests/fadenfroh/test_fadenfroh.py`.

## Popcorn (2-4 players)

BGG: https://boardgamegeek.com/boardgame/430563/popcorn

A digital version of *Popcorn* (Iello, 2024) — a bag-building game where
players buy movies, build theaters, advertise and seat Guests from a hidden
bag for Popcorn, money, theater trophies and awards. Nine rounds end with the
final Guest card; each theater's favorite color scores its trophies, and
unseated Guests in the exit become Primers for the next round. Ties are broken
by archived movies. Rules were checked against the
[official rulebook](https://iellogames.com/wp-content/uploads/2024/12/Popcorn_Rulebook_EN_V1_Light.pdf)
(stored in `assets/popcorn/rulebook.pdf` and `sources/popcorn/rulebook.pdf`)
and the [BGA rules summary](https://en.doc.boardgamearena.com/Gamehelppopcorn).
Board/cover art was extracted from [the BGA table](https://boardgamearena.com/tableview?table=953855470)
into `assets/popcorn/images/popcorn-board.webp`,
`assets/shared/images/covers/popcorn.jpg` and `sources/popcorn/bga/`.

Text commands: `/popcorn`, `/popcorn_join`, `/popcorn_join_npc`,
`/popcorn_start`, `/popcorn_move <button-code>`, `/popcorn_rules`,
`/popcorn_cancel` (creator) and `/popcorn_rematch`. Mini App: board button =
`?startapp=popcorn<chat>`. Engine: `popcorn.py`; tests in
`tests/popcorn/test_popcorn.py`.

## Fugu (2-4 players)

BGG: https://boardgamegeek.com/boardgame/466239/fugu

A digital version of *Fugu* (Helvetiq) — build a reef row of 18
face-down cards, taking a card from the shared centre display each turn
and slotting it face-up into your row in ascending numerical order,
revealing the card it replaced. Bannerfish score in groups, pufferfish
want isolation, octopuses want coral neighbours and corals score in
colour sets; cards that can't fit the order can be rotated into anchors
at an end-game penalty. Art was extracted from the BGA table into
`assets/fugu/`, the cover at `assets/shared/images/covers/fugu.jpg`,
and the rulebook is saved at `assets/fugu/rulebook.pdf`.

Text commands: `/fugu`, `/fugu_join`, `/fugu_join_npc`, `/fugu_start`,
`/fugu_swap`, `/fugu_pass`, `/fugu_rules`, `/fugu_cancel` (creator) and
`/fugu_rematch`. Mini App: board button = `?startapp=fugu<chat>`.
Engine: `fugu.py`; tests in `tests/fugu/test_fugu.py`.

## Lodge (1-4 players)

BGG: https://boardgamegeek.com/boardgame/452300

A digital version of Lodge — a tile-placement game where players build a mountain lodge floor by floor and fill its rooms with guests. Each turn you must add one room (on its matching floor) or one amenity, then optionally place guests from the display and your valet. Guests score 2 points plus a floor bonus, and completed amenities add their listed VP. The end is triggered by a player reaching 12 guests or the room bag emptying; everyone then finishes the same number of turns. Ties go to the later player in turn order. Rules were checked against the BGA implementation and the official rulebook. Board art was extracted from the BGA table into assets/lodge/images/, assets/shared/images/covers/lodge.png and sources/lodge/bga/.

Text commands: /lodge, /lodge_join, /lodge_join_npc, /lodge_start, /lodge_move <button-code>, /lodge_rules, /lodge_cancel (creator) and /lodge_rematch. Mini App: board button = ?startapp=lodge<chat>. Engine: lodge.py; tests in tests/lodge/test_lodge.py.

## Café Baras (2-4 players)

BGG: https://boardgamegeek.com/boardgame/406498/cafe-baras

A digital version of *Café Baras* — a capybara café card game. Each card is
dual-purpose: add its café side (paying Coins for a food or decor symbol and
its action) or serve its customer side (gain Coins for satisfied food desires).
A customer becomes a Regular when all three food desires and the preferred
decor are present. The first player to 3 Regulars (4 in a two-player game), or
the second deck reshuffle, triggers the end; everyone else gets one more turn.
Final score adds café-card values, 4 per Regular, 6 per satisfied Special Guest
and 1 per two Coins.

The cards were extracted from [the Tabletop Simulator workshop mod](https://steamcommunity.com/sharedfiles/filedetails/?id=3182017757),
which ships card art only. Names, copy counts and card grouping were OCR'd from
the sheets; costs, scores, customer desires and Special Guest criteria are
completed best-effort and documented in `cafebaras.py` (the engine is the
source of truth). The official rulebook is stored in
`assets/cafebaras/rulebook.pdf`; card tops, guests, counters, background and
cover art live in `assets/cafebaras/images/`,
`assets/shared/images/covers/cafebaras.jpg` and `sources/cafebaras/`.

Text commands: `/cafebaras`, `/cafebaras_join`, `/cafebaras_join_npc`,
`/cafebaras_start`, `/cafebaras_add <card-id>`, `/cafebaras_serve <card-id>`,
`/cafebaras_refill <slots|auto>`, `/cafebaras_hand`, `/cafebaras_rules`,
`/cafebaras_cancel` (creator) and `/cafebaras_rematch`. Mini App: board button =
`?startapp=cafebaras<chat>`. Engine: `cafebaras.py`; tests in
`tests/cafebaras/test_cafebaras.py`.

## Harvest (1-4 players)

BGG: https://boardgamegeek.com/boardgame/395623/harvest

A digital adaptation of *Harvest* (Keymaster Games, 2024; reimplementing the
2017 Tasty Minstrel game) — a worker-placement farming game. Each of four
rounds starts with a sunrise-tile draft for turn order and small bonuses, then
players place three wheelbarrows across the General Store, Fields, Workshop,
Farmer's Market and Trading Post. Plant and tend crops, harvest them for points
and coins, clear forests, and build workshop buildings that score at the end.
Solo play is against Mayor Gairy, the Interrupting Cow automa: he is dealt his own sunrise tile each round and reveals Gairy tiles to block action spaces with his 6 wheelbarrows, and your score is compared to the solo bands (solo rulebook saved in `assets/harvest/solo-rulebook.pdf`). Rules were checked against
the [BGA rules summary](https://en.doc.boardgamearena.com/Gamehelpharvest).
Board, player-farm, sunrise, market, building, crop and character art was
extracted from [the BGA table](https://boardgamearena.com/tableview?table=959323716)
into `assets/harvest/images/harvest-*.png|jpg`,
`assets/shared/images/covers/harvest.jpg` and `sources/harvest/bga/`.

Text commands: `/harvest`, `/harvest_join`, `/harvest_join_npc`, `/harvest_start`,
`/harvest_pick <n>`, `/harvest_place <space>`, `/harvest_act <choice>`,
`/harvest_rules`, `/harvest_cancel` (creator) and `/harvest_rematch`.
Mini App: board button = `?startapp=harvest<chat>`. Engine: `harvest.py`;
tests in `tests/harvest/test_harvest.py`.

## River Valley Glassworks (1-5 players)

BGG: https://boardgamegeek.com/boardgame/407297/river-valley-glassworks

A digital adaptation of *River Valley Glassworks* (Allplay, 2024) — a
river-drafting, tableau-building game. On your turn either **place & gather**
(place 1 glass from your satchel on the river tile with the matching corner
shape, or 2 same-shape glass on any tile as a wild, then gather all glass from
an adjacent river tile) or **draw** 4 from the lake. The emptied river tile
moves to the start of the river, the river flows toward the lake, and the tile
refills from the stones printed on the next tile. Gathered glass fills your
glassworks grid: new colors take the next empty column left-to-right, matching
colors stack bottom-to-top, and anything that will not fit goes to overflow.
The first player to 17 glass triggers the end: finish the round, everyone
plays one more turn, then score contiguous rows, the two tallest columns and
overflow (-3 each). Art (glass sprites, river tiles, lake) and the rulebook
were extracted from [the BGA table](https://boardgamearena.com/tableview?table=959723815)
into `assets/rivervalleyglassworks/`, the cover at
`assets/shared/images/covers/rivervalleyglassworks.jpg`, and BGA sources at
`sources/rivervalleyglassworks/bga/`.

Rules notes: solo play (the physical game supports 1-5) is not implemented.
The river tiles print 1-2 setup stones but those counts are baked into the BGA
tile art and not exposed by the client, so `RIVER_STONES` in
`rivervalleyglassworks.py` is a documented placeholder that is easy to correct.
Glass shape is assigned deterministically (`SHAPES[i % 6]`) because the BGA
client exposes color counts but not per-color shape counts.

Text commands: `/rvg`, `/rvg_join`, `/rvg_join_npc`, `/rvg_start`,
`/rvg_act <action_id>`, `/rvg_rules`, `/rvg_cancel` (creator) and
`/rvg_rematch`. Mini App: board button = `?startapp=rvg<chat>` (private chats
use `?app=rivervalleyglassworks`). Engine: `rivervalleyglassworks.py`; tests
in `tests/rivervalleyglassworks/test_rivervalleyglassworks.py`.

## Knarr (2-4 players)

BGG: https://boardgamegeek.com/boardgame/379629/knarr

A digital adaptation of *Knarr* — recruit Vikings into
colour columns (taking the asset at the top of every card in the column,
then the board Viking from the matching colour space), explore Trading
Lands / Lands of Influence by discarding crew Vikings, and trade silver
bracelets for the assets in your ship/destination trade columns.
Reputation scores VP at the start of your turn; first to 40 VP triggers
the final round. Card/destination/boat art was extracted into
`assets/knarr/`, the cover at `assets/shared/images/covers/knarr.jpg`, BGA sources
at `sources/knarr/bga/`, and the rulebook is saved at
`assets/knarr/rulebook.pdf`.

Rules notes: normal ship side only (advanced side and the Artifact
variant are not implemented yet); Viking deck composition by player
count follows the BGA help page distribution table.

Text commands: `/knarr`, `/knarr_join`, `/knarr_join_npc`, `/knarr_start`,
`/knarr_act <action_id>`, `/knarr_rules`, `/knarr_cancel` (creator) and
`/knarr_rematch`. Mini App: board button = `?startapp=knarr<chat>`
(private chats use `?app=knarr`). Engine: `knarr.py`; tests in
`tests/knarr/test_knarr.py`.

## Agent Avenue (2 players)

BGG: https://boardgamegeek.com/boardgame/422732/agent-avenue

A digital version of *Agent Avenue* (Nerdlab Games, 2024) — retired
spies racing to catch their neighbour. Each turn you offer two agent
cards, one face-up and one face-down; your opponent recruits one and you
take the other, then both meeples move on the 14-space street by how
many of that agent you now hold. Catch your opponent's meeple to win,
recruit three Codebreakers to win instantly, three Daredevils loses.
Card/board art was extracted from the BGA table into
`assets/agentavenue/`, the cover at
`assets/shared/images/covers/agentavenue.jpg`, BGA sources at
`sources/agentavenue/bga/`, and the rulebook is saved at
`assets/agentavenue/rulebook.pdf`.

Text commands: `/agentavenue`, `/agentavenue_join`,
`/agentavenue_join_npc`, `/agentavenue_start`, `/agentavenue_act`,
`/agentavenue_rules`, `/agentavenue_cancel` (creator) and
`/agentavenue_rematch`. Mini App: board button =
`?startapp=agentavenue<chat>`. Engine: `agentavenue.py`; tests in
`tests/agentavenue/test_agentavenue.py`.

## Catan (3–4 players)

Create a lobby with `/catan`, then use `/catan_join`, `/catan_join_npc` and
`/catan_start`. Open the Mini App to select a highlighted intersection or
edge and confirm placement. The starting seat is drawn at random. Place
two settlements and roads in snake order, then roll and trade/build in
any order. Trade offers go to one player at a time and can be withdrawn.
Use `/catan_rules` for scoring and costs, `/catan_cancel` to cancel as
creator, and `/catan_rematch` to play again. TV shows the public island;
phones show each player's private cards.

Uses the base [rules](assets/catan/rulebook.pdf) and supplied
[sixth-edition art](assets/catan/CREDITS.md).

## Solstis (2 players)

BGG: https://boardgamegeek.com/boardgame/411255/solstis

A digital adaptation of *Solstis* (Bruno Cathala & Corentin Lebrat,
Lumberjacks Studio, 2024) — capture Land tiles from the display by
matching row colour or column number, rebuild the 48-tile mountain
panorama (purple 4-7, pink 3-8, blue 2-9, green/orange/red 1-10),
place Rainbows on a failed second chance, meet Spirits on 2x2
squares (plain Spirits act at once, blue Spirits score at the end)
and light the 9 peak fires by connecting them to the bottom row.
Tile/spirit art was extracted into `assets/solstis/`, the cover at
`assets/shared/images/covers/solstis.jpg`, BGA sources at
`sources/solstis/bga/`, and a self-written rules summary at
`assets/solstis/rulebook.pdf`.

Rules notes: the Evil Spirit and the Firefly expansion are
lobby toggles (🌟 Fireflies / 👹 Evil Spirit buttons in the
Telegram lobby and the Mini App, or `/solstis_firefly <on|off>`
and `/solstis_evil <on|off>`). Fireflies add the Holy
Cow, Phoenix, Viper and Fox spirits plus a Firefly token on
every extra 2×2 square completed in a turn (connected to the
bottom row = 1 ⭐, 4 Fireflies win at once). The Evil Spirit
on its own follows the base rules (drawn = keep both, pass it
on your next Spirit, at the end it covers one of your Spirits
chosen by the opponent); with Fireflies it follows the
expansion rules (placed on the opponent's panorama blocking
that cell, sent back after its host meets a Spirit, no
end-game penalty). Solo mode is not implemented — the NPC
plays the second seat. Hands are private, so the
Telegram board carries no capture buttons (they would reveal which
hand tile matches which display tile); play by tapping tiles in
the Mini App.

Text commands: `/solstis`, `/solstis_join`, `/solstis_join_npc`,
`/solstis_firefly <on|off>`, `/solstis_evil <on|off>`,
`/solstis_start`, `/solstis_act <action_id>`, `/solstis_rules`,
`/solstis_cancel` (creator) and `/solstis_rematch`. Mini
App: board button = `?startapp=solstis<chat>` (private chats use
`?app=solstis`). Engine: `solstis.py`; tests in
`tests/solstis/test_solstis.py`.

## Coffee Rush (2-4 players)

BGG: https://boardgamegeek.com/boardgame/377061/coffee-rush

A digital adaptation of *Coffee Rush* (Euijin Han, Korea
Boardgames, 2023) — move your meeple on the 4x4 ingredient board
collecting ingredients, pour them into your 3 cups and complete
orders whose recipe exactly matches a cup before they slide off
tabs 1-4 into penalties. Completing orders makes the next two
players draw new ones (Too Many Orders); Specialty Menu orders and
penalties give Rush tokens, which buy extra steps. Discard 3
completed orders to activate an upgrade (Double Meeples, Diagonal
Movement, Double Corners, Double Specialties; effects stack). The
café closes when the 80-card order deck runs out or someone reaches
5 penalties; finish the round, then score completed +1, upgrade
+2, penalty -1. Card/board art was extracted from BGA into
`assets/coffeerush/`, the cover at
`assets/shared/images/covers/coffeerush.jpg`, BGA sources at
`sources/coffeerush/bga/`, and the rulebook is saved at
`assets/coffeerush/rulebook.pdf`.

Rules notes: the 2-player rules are implemented (2 meeples each,
placed alternately from the non-starter, move one per turn, Double
Meeples counts your own meeple, Too Many Orders only hits the other
player, Flow of Time also draws 1 onto tab 1). The optional
Ristretto/Espresso starting-card variant is not used. Completed
cards discarded to activate an upgrade no longer count at scoring.

Text commands: `/coffeerush`, `/coffeerush_join`,
`/coffeerush_join_npc`, `/coffeerush_start`,
`/coffeerush_act <action_id>`, `/coffeerush_rules`,
`/coffeerush_cancel` (creator) and `/coffeerush_rematch`. Mini App:
board button = `?startapp=coffeerush<chat>` (private chats use
`?app=coffeerush`). Engine: `coffeerush.py`; tests in
`tests/coffeerush/test_coffeerush.py`.

## Point Salad (2-6 players)

BGG: https://boardgamegeek.com/boardgame/274960/point-salad

A digital adaptation of *Point Salad* (Molly Johnson, Robert
Melvin & Shawn Stankewich, Flatout Games / AEG, 2019) — draft
1 point card or 2 veggies each turn, flip point cards into veggies,
and score every point card against your whole salad. The 108
double-sided cards (18 each of cabbage, carrot, lettuce, onion,
pepper, tomato, each with a unique scoring condition) and the
card/icon art were extracted from BGA into
`assets/pointsalad/`, the cover at
`assets/shared/images/covers/pointsalad.jpg`, BGA sources at
`sources/pointsalad/bga/`, and the AEG rulebook is saved at
`assets/pointsalad/rulebook.pdf`.

Rules notes: setup uses 6/9/12/15/18 cards per veggie for
2/3/4/5/6 players in 3 equal piles with a 2x3 market; an empty
pile is replaced by the bottom half of the largest pile; the
optional flip happens after drafting (as on BGA, but always offered
when you hold a point card — BGA's "ask to flip" preference is not
implemented); most/fewest ties score, fewest includes 0, even/odd
totals score 7/3 (0 for none); score ties go to the player later
in turn order. Live scores are shown (BGA's default visible
scoring).

Text commands: `/pointsalad`, `/pointsalad_join`,
`/pointsalad_join_npc`, `/pointsalad_start`,
`/pointsalad_act <action_id>`, `/pointsalad_rules`,
`/pointsalad_cancel` (creator) and `/pointsalad_rematch`. Mini App:
board button = `?startapp=pointsalad<chat>` (private chats use
`?app=pointsalad`). Engine: `pointsalad.py`; tests in
`tests/pointsalad/test_pointsalad.py`.

## Forest Shuffle (2-5 players)

BGG: https://boardgamegeek.com/boardgame/391163/forest-shuffle

A digital adaptation of *Forest Shuffle* (Kosch, Lookout Games,
2023) — draw 2 cards or play 1, paying its cost into the clearing;
trees take forest dwellers on their four sides (split cards show
one half), bonuses trigger when every payment card matches the
tree symbol, and the third winter card ends the game. The 161-card
deck (66 trees, 48 top/bottom and 44 left/right split cards, 3
winter), species data and card/board art were extracted from BGA
into `assets/forestshuffle/`, the cover at
`assets/shared/images/covers/forestshuffle.jpg`, BGA sources at
`sources/forestshuffle/bga/`, and the rulebook is saved at
`assets/forestshuffle/rulebook.pdf`.

Rules notes: base game only (no Alpine/Woodland Edge); removal
30/20/10/0 unseen for 2/3/4/5 players, winters in the bottom
third, mulligan once with no tree, free face-down saplings, hare
sharing / toad pairs, clearing wiped at 10+ at turn end, all
species effects/bonuses and appendix scoring (butterfly/firefly/
salamander/horse-chestnut sets, Violet Carpenter Bee adjustments,
cave 1/card; ties go to most cave cards). Live scores are shown.

Text commands: `/forestshuffle`, `/forestshuffle_join`,
`/forestshuffle_join_npc`, `/forestshuffle_start`,
`/forestshuffle_act <action_id>`, `/forestshuffle_rules`,
`/forestshuffle_cancel` (creator) and `/forestshuffle_rematch`.
Mini App: board button = `?startapp=forestshuffle<chat>` (private
chats use `?app=forestshuffle`). Engine: `forestshuffle.py`;
tests in `tests/forestshuffle/test_forestshuffle.py`.

## Potion Explosion (2-4 players)

BGG: https://boardgamegeek.com/boardgame/180974/potion-explosion

A digital adaptation of *Potion Explosion* (Stefano Castelli,
Andrea Crespi & Lorenzo Silva, Horrible Guild, 2015) — take a
marble from the 5-track dispenser, chain explosions when matching
colours collide, fill potion recipes, drink completed potions for
their powers, and earn Skill tokens (3 of a kind / 5 different).
The 64 potion tiles (8 kinds, 4 recipes each in 2 copies; 6 kinds
per game), marbles and dispenser art were extracted from BGA into
`assets/potionexplosion/`, the cover at
`assets/shared/images/covers/potionexplosion.jpg`, BGA sources at
`sources/potionexplosion/bga/`, and the rulebook is saved at
`assets/potionexplosion/rulebook.pdf`.

Rules notes: snake-draft 2 starting potions from a face-up row of
5; tracks are 9 high with the top marble not takeable; Little Help
once per turn for -2 VP; pool holds 3; replacements are drawn at
end of turn; Skill supply is players+2 and emptying it finishes
the round; score = potion VP + 4/skill - 2/help, shared-win ties.
Two recipes follow the BGA sprite where listings differ (Abyssal
Draft 4 VP = 2 red + 2 blue; Sands of Time 4 VP = 1 red + 2 blue
+ 2 yellow).

Text commands: `/potionexplosion`, `/potionexplosion_join`,
`/potionexplosion_join_npc`, `/potionexplosion_start`,
`/potionexplosion_act <action_id>`, `/potionexplosion_rules`,
`/potionexplosion_cancel` (creator) and `/potionexplosion_rematch`.
Mini App: board button = `?startapp=potionexplosion<chat>`
(private chats use `?app=potionexplosion`). Engine:
`potionexplosion.py`; tests in
`tests/potionexplosion/test_potionexplosion.py`.


## Citadels Duel (2 players)

BGG: https://boardgamegeek.com/boardgame/462402/citadels-duel

A digital adaptation of *Citadels Duel* (Guillaume Montiage &
Manuel Rozoy, after Bruno Faidutti's *Citadels*, Z-Man, 2026)
— draft characters (keep 2, pass 2, discard 1), resolve them
1-9 (Assassin to Queen), then Expansion, building ONE shared
4x4 city where each tile's side shows who controls it. Art
was extracted from BGA into
`assets/citadelsduel/`, the cover at
`assets/shared/images/covers/citadelsduel.jpg`, BGA sources at
`sources/citadelsduel/bga/`, and the rulebook is saved at
`assets/citadelsduel/rulebook.pdf`.

Rules notes: district costs read off the BGA sprite (each
colour 1-2-3-4, Houses 1); draft/unique choices are made
sequentially (hidden) instead of simultaneously; an Expansion
council-seat tie goes to whoever did not lead last time
(rulebook silent); School of Magic counts as the colour that
helps most in each check.

Text commands: `/citadelsduel`, `/citadelsduel_join`,
`/citadelsduel_join_npc`, `/citadelsduel_start`,
`/citadelsduel_act <action_id>`, `/citadelsduel_rules`,
`/citadelsduel_cancel` (creator) and `/citadelsduel_rematch`.
Mini App: board button = `?startapp=citadelsduel<chat>`
(private chats use `?app=citadelsduel`). Engine:
`citadelsduel.py`; tests in
`tests/citadelsduel/test_citadelsduel.py`.

## Finca (2-5 players)

BGG: https://boardgamegeek.com/boardgame/40628/finca

A digital adaptation of *Finca* (Wolfgang Sentker & Ralf zur
Linde, 2024 Pandasaurus edition) — First Harvest placement on
the 12-blade windmill, then move a farmer clockwise as many
blades as farmers share its blade (collecting foods and
donkey carts) or deliver up to 6 foods to Mallorca's
communities; emptying a community awards its 5-point finca
tile by delivered majority, and the last wooden finca ends
the game. Lobby toggles switch the two mini-expansions:
Action Tiles (Double Move, Gust of Wind, Large Donkey Cart,
Resource Discount) and Bonus Tiles (1-6 set bonus). The
Mallorca board and every component (request/finca/action/
bonus tiles, windmill blades and wheel, food tokens,
farmers, donkey carts) are the real BGA art, extracted from
the public theme assets for release 251002-1138 into
`sources/finca/bga/`, served from `assets/finca/images/`;
the cover is at `assets/shared/images/covers/finca.jpg`, and
the rulebook is saved at `assets/finca/rulebook.pdf`.

Rules notes: the 34 distinct request-tile faces and 10
finca-tile faces are read off the BGA spritesheet exactly;
per-face copy counts are server-side on BGA, so duplicates
keep 7 request tiles per value 1-6 (42 total). Majority
counts use the tile's printed foods.

Text commands: `/finca`, `/finca_join`, `/finca_join_npc`,
`/finca_start`, `/finca_act <action_id>`, `/finca_cancel`,
`/finca_rules` and `/finca_rematch`.
Mini App: board button = `?startapp=finca<chat>` (private
chats use `?app=finca`). Engine: `finca.py`;
tests in `tests/finca/test_finca.py`.

## Love Letter (2-6 players)

BGG: https://boardgamegeek.com/boardgame/277085/love-letter

A digital adaptation of *Love Letter* (Seiji Kanai, 2019 Z-Man
edition) — hold one secret card, draw and play one each turn,
and be the last suitor standing or hold the card closest to
the Princess when the deck runs out. Spy/Guard/Priest/Baron/
Handmaid/Prince/Chancellor/King/Countess/Princess, favour
tokens to 6/5/4/3/3 by player count. Card art was extracted
from BGA into `assets/loveletter/`, the
cover at `assets/shared/images/covers/loveletter.jpg`, BGA
sources at `sources/loveletter/bga/`, and the rulebook is
saved at `assets/loveletter/rulebook.pdf` (Premium Edition
PDF; the implemented game is the 2019 2-6 player edition).

Text commands: `/loveletter`, `/loveletter_join`,
`/loveletter_join_npc`, `/loveletter_start`,
`/loveletter_act <action_id>`, `/loveletter_cancel` (creator),
`/loveletter_rules` and `/loveletter_rematch`.
Mini App: board button = `?startapp=loveletter<chat>` (private
chats use `?app=loveletter`). Engine: `loveletter.py`;
tests in `tests/loveletter/test_loveletter.py`.

## 7 Wonders (3–7 players)

Second-edition base game by Antoine Bauza (Repos Production), distinct from
7 Wonders Duel. Create with `/sevenwonders`, invite with `/sevenwonders_join`,
fill seats with `/sevenwonders_join_npc`, then `/sevenwonders_start`. Each player
chooses a Day or Night board and drafts privately in the Mini App or on their
TV room phone. Tap a card to preview building, trading, constructing the next
Wonder stage or selling. Choices resolve together. After three Ages, compare
scores, breaking ties by coins. Use `/sevenwonders_rules`, `/sevenwonders_rematch`
or `/sevenwonders_cancel`. Only the game creator can cancel, including by
replying `/cancel` to the board. If Telegram confirms the creator has left
the group, a group admin can cancel instead. See [art credits](assets/sevenwonders/README.md)
and the [rulebook](assets/sevenwonders/rulebook.pdf).

The Telegram Mini App checks group membership before showing or changing a
7 Wonders table. Make the bot a group administrator for reliable
[membership checks](https://core.telegram.org/bots/api#getchatmember).
TV rooms use their own room codes and seats.

## 7 Wonders Duel (2 players)

BGG: https://boardgamegeek.com/boardgame/173346/7-wonders-duel

A digital adaptation of *7 Wonders Duel* (Antoine Bauza &
Bruno Cathala, Repos Production, 2015) with lobby toggles for
the **Pantheon** and **Agora** expansions: Wonder draft, three
Age structures, trading, chains, Progress tokens, military /
scientific supremacy or civilian victory — plus Divinities and
Grand Temples (Pantheon) and Senators, Conspiracies, Decrees
and political supremacy (Agora). Material was extracted from BGA into
`assets/sevenwondersduel/` and
`sources/sevenwondersduel/bga/`; the BGA client/card sprites
need a login, so Mini App card faces are the real cards sliced
from a Tabletop Simulator mod (FB-0341; provenance and build
script in `sources/sevenwondersduel/tts/`). Cover
at `assets/shared/images/covers/sevenwondersduel.jpg`, official
rulebooks at `assets/sevenwondersduel/rulebook.pdf`,
`rulebook-pantheon.pdf` and `rulebook-agora.pdf`, with 🎥 How to
play tutorials for the base game and both expansions in the
lobby.

Rules notes: card list/chains/guilds/progress/divinities/
decrees/conspiracies follow the published rules. Printed-only
numbers we could not reach (some Wonder costs, Pantheon space
costs, Grand Temple cost, Senator/Decree composition, Chamber
VP layout) are documented approximations in
`sevenwondersduel.py`'s docstring.

Text commands: `/sevenwondersduel`, `/sevenwondersduel_join`,
`/sevenwondersduel_join_npc`, `/sevenwondersduel_pantheon`,
`/sevenwondersduel_agora` (lobby toggles, creator only),
`/sevenwondersduel_start`, `/sevenwondersduel_act <action_id>`,
`/sevenwondersduel_rules`, `/sevenwondersduel_cancel` (creator)
and `/sevenwondersduel_rematch`.
Mini App: board button = `?startapp=sevenwondersduel<chat>`
(private chats use `?app=sevenwondersduel`). Engine:
`sevenwondersduel.py`; tests in
`tests/sevenwondersduel/test_sevenwondersduel.py`.

## Pixies (2-5 players, 2-6 with an expansion)

BGG: https://boardgamegeek.com/boardgame/411875/pixies

A digital adaptation of *Pixies* (Johannes Goupy, Bombyx, 2024)
with the Flower Power and Piccoli Giganti (Little Giants)
expansions as lobby toggles — draft revealed cards into your
3x3 area by number, validate by stacking, and score spirals,
crosses and your largest colour zone over 3 rounds. Card art
was extracted from BGA into
`assets/pixies/`, the cover at
`assets/shared/images/covers/pixies.jpg`, BGA sources at
`sources/pixies/bga/`, and the rulebook is saved at
`assets/pixies/rulebook.pdf`.

Text commands: `/pixies`, `/pixies_join`, `/pixies_join_npc`,
`/pixies_flower`, `/pixies_giants`, `/pixies_start`,
`/pixies_act <action_id>`, `/pixies_rules`, `/pixies_cancel`
(creator) and `/pixies_rematch`. Mini App: board button =
`?startapp=pixies<chat>` (private chats use `?app=pixies`).
Engine: `pixies.py`; tests in `tests/pixies/test_pixies.py`.

## Shallow Sea (1-4 players)

BGG: https://boardgamegeek.com/boardgame/428440/shallow-sea

A digital adaptation of *Shallow Sea* (c.w yeom, Bad Comet, 2025) —
draft a starting Sealife Tile, then 17 turns of taking a paired
Tile + Fish from the pools, placing them in your 22-space Ocean and
completing Coral/Sealife Tiles for Seashells. Lobby buttons choose
the Game mode — Normal (the full game, with Ecosystem Cards and all
scoring categories) or Family (no Ecosystem Cards; only Tile VPs
are scored) — and the setup — Random (10 random Sealife Tile types
following the Sealife Tiles Setup Guide, with a random Orange and
Blue Ecosystem Card) or First Game (Sealife A1, A4, B1, C2, C4, D1,
D4, E1, E4, F2 with Cryptic Coloration (Orange #01) and Bountiful
Caves (Blue #02); in Family mode the First Game Sealife set is A1,
A3, C1, C3, C4, D1, D3, E1, E3, F1). Solo play uses the Lionfish
Card. Tile/card art was extracted from BGA into
`assets/shallowsea/`, the cover at
`assets/shared/images/covers/shallowsea.jpg`, BGA sources at
`sources/shallowsea/bga/`, and the rulebook is saved at
`assets/shallowsea/rulebook.pdf`.

Text commands: `/shallowsea`, `/shallowsea_join`,
`/shallowsea_join_npc`, `/shallowsea_mode`, `/shallowsea_setup`
(lobby toggles), `/shallowsea_start`, `/shallowsea_act <action_id>`,
`/shallowsea_rules`, `/shallowsea_cancel` (creator) and
`/shallowsea_rematch`. Mini App: board button =
`?startapp=shallowsea<chat>` (private chats use `?app=shallowsea`).
Engine: `shallowsea.py`; tests in
`tests/shallowsea/test_shallowsea.py`.

## Everbloom (1-4 players)

BGG: https://boardgamegeek.com/boardgame/369897/everbloom

A digital adaptation of *Everbloom* — grow your habitat over the
rounds: discard and place chips on landmarks, add to spaces, form
groves by biome, pollinate Bloom cards and attract wildlife.
Lobby buttons choose the Rival (Off / Normal / Hard — a solo start
auto-adds the Rival seat), the Habitat (Day / Night) and the Theme
(First Game / Natural / Duel). Tile/card art is in
`assets/everbloom/`, the cover at
`assets/shared/images/covers/everbloom.jpg`, and the rulebook is
saved at `assets/everbloom/rulebook.pdf`. The lobby's 🎥 How to
play button links the "Everbloom Live Playthrough" video
(Nerdvana Games).

Text commands: `/everbloom`, `/everbloom_join`,
`/everbloom_join_npc`, `/everbloom_rival`, `/everbloom_habitat`,
`/everbloom_theme` (lobby toggles), `/everbloom_start`,
`/everbloom_act <action_id>`, `/everbloom_rules`,
`/everbloom_cancel` (creator) and `/everbloom_rematch`. Mini App:
board button = `?startapp=everbloom<chat>` (private chats use
`?app=everbloom`). Engine: `everbloom.py`; tests in
`tests/everbloom/test_everbloom.py`.


## Rummikub (2-4 players)

BGG: https://boardgamegeek.com/boardgame/811/rummikub

Tile rummy with the standard Sabra rules (official Lemada
rulebook at `assets/rummikub/rulebook.pdf`; BGA has no
Rummikub — its Machiavelli is the card version without
jokers or the 30-point meld — so tiles are CSS-drawn and the
cover is at `assets/shared/images/covers/rummikub.jpg`).
106 tiles, racks of 14, initial meld 30+ from the rack alone,
then free table manipulation: in the Mini App your turn is a
staging area — tap tiles to select, tap a set or the ghost to
place them, Done commits the whole table (server-validated),
Draw passes with a tile. Jokers are wild (30 if left on the
rack); a replaced joker must be re-used the same turn. Round
winner gains the losers' remaining tile values; pool-empty
stalemate goes to the lowest rack. Lobby option
`/rummikub_rounds` cycles 1/3/5 rounds, cumulative score.
The NPC solves melds/manipulation with an exact-cover search.
The lobby's 🎥 How to play button links "HOW TO PLAY
RUMMIKUB" by Tabletop Duo.

Text commands: `/rummikub`, `/rummikub_join`,
`/rummikub_join_npc`, `/rummikub_rounds` (lobby toggle),
`/rummikub_start`, `/rummikub_act draw` (playing tiles needs
the Mini App staging board), `/rummikub_rules`,
`/rummikub_cancel` (creator) and `/rummikub_rematch`. Mini
App: board button = `?startapp=rummikub<chat>` (private chats
use `?app=rummikub`). Engine: `rummikub.py`; tests in
`tests/rummikub/test_rummikub.py`.

## Tinderblox (2-6 players)

BGG: https://boardgamegeek.com/boardgame/295192/tinderblox ·
How to play: https://geekmom.com/2020/02/tinderblox/

Dexterity campfire stacking (Rob Sparks, Alley Cat Games): reveal
an instruction card showing 1-3 logs/fire cubes in an arrangement
and stack exactly those pieces on the fire with tweezers — never
directly on the campfire card. Multi-piece cards are placed in one
go. If any piece, new or existing, falls off the fire, the placer
is eliminated and the fallen pieces return to the supply; last
player remaining wins, and if the deck runs out the remaining
players win together. No BGA version exists, so the campfire is
drawn (solid-colour 3D logs/cubes, cover at
`assets/shared/images/covers/tinderblox.jpg`) and `rulebook.pdf`
is our own summary.

Placement is the physics: in the Mini App you drag the ghost
arrangement across the horizontal plane above the 3D campfire
(drag elsewhere to orbit the camera), rotate its yaw, and tap
Place. The server runs a deterministic 3D rigid-body simulation
(box bodies with quaternions, gravity, friction, tumbling,
settling) at placement time, records keyframes, and every
screen — placer, opponents, spectators, TV — replays the
identical settle in 3D (own lightweight WebGL renderer, no
Three.js). Switch-hands cards (non-dominant hand in the real
game) become a seeded tweezers shake: a small random x/z/yaw
offset the UI warns about before you place. The lobby
`/tinderblox_hard` toggle flips the campfire card to its hard
side (two parallel base logs, third straddling across them at an
angle). The NPC
scans candidate placements through the same physics sim and picks
a stable one, with occasional tweezers slip.

Deck caveat: the exact 23-card distribution is not published in
the sources available to us, so the deck is a plausible recreation
(12 single / 8 pair / 3 triple arrangements, 4 switch-hands) whose
piece totals fit the physical supply (20 logs, 20 fire cubes) —
not claimed to be the printed deck. See `assets/tinderblox/README.md`.

Text commands: `/tinderblox`, `/tinderblox_join`,
`/tinderblox_join_npc`, `/tinderblox_hard` (lobby toggle),
`/tinderblox_start`, `/tinderblox_place x z yaw` (placement is
Mini-App-first; chat coordinates are the fallback),
`/tinderblox_rules`, `/tinderblox_cancel` (creator) and
`/tinderblox_rematch`. Mini App: board button =
`?startapp=tinderblox<chat>` (private chats use
`?app=tinderblox`). Engine: `tinderblox.py`; tests in
`tests/tinderblox/test_tinderblox.py`.

## White Castle Duel (2 players)

BGG: https://boardgamegeek.com/boardgame/438936/the-white-castle-duel ·
How to play: https://www.youtube.com/watch?v=Orq8zcmgAwk

A digital adaptation of *The White Castle Duel* (Sheila Santos &
Israel Cendrero, Devir, 2025), requested by Annalisa (FB-0364):
2 rounds (Outgoing, then Return) of 6 turns each. Place (then
take back) Lantern tokens on the castle Locations — token colour
must differ from the printed lantern / every stacked token — gain
the Lantern reward of the colour you just covered, then perform
the two adjacent actions (Activation tile or Influence deck) in
either order; each skipped action becomes a Well benefit.
Gardens, Training yards, the Courtier's Social Climbing path,
Trade, Lantern activation and Improving Influence cards feed the
multiplier scoring (flags × Courtier level, katana/kabuto × yard
seals, blue × white cranes). Starting Resource draft: the
non-starting player picks first. NPC supported (heuristic search
over the public state). Assets from the BGA public release
(`thewhitecastleduel/261126-1112`; the linked table was 403) in
`assets/whitecastleduel/`, cover at
`assets/shared/images/covers/whitecastleduel.jpg`, rulebook at
`assets/whitecastleduel/rulebook.pdf`. Assumptions (random setup
only, climbing bottom-box-first, step-7 reward, storage-cap
simplification) in `assets/whitecastleduel/README.md`.

Text commands: `/whitecastleduel`, `/whitecastleduel_join`,
`/whitecastleduel_join_npc`, `/whitecastleduel_start`,
`/whitecastleduel_act <action_id>`, `/whitecastleduel_rules`,
`/whitecastleduel_cancel` (creator) and `/whitecastleduel_rematch`.
Mini App: board button = `?startapp=whitecastleduel<chat>`
(private chats use `?app=whitecastleduel`). Engine:
`whitecastleduel.py`; tests in
`tests/whitecastleduel/test_whitecastleduel.py`.

## Kelp (2 players)

BGG: https://boardgamegeek.com/boardgame/374595/kelp-shark-vs-octopus ·
How to play: https://www.youtube.com/watch?v=RuPmCXLwj9I

A digital adaptation of *Kelp: Shark vs Octopus* (Carl Robinson,
Wonderbow Games), requested by Annalisa (FB-0365): asymmetric
hidden-block duel. First seated is the 🐙 Octopus (2 actions:
play cards paying by revealing blocks, draw, or discard+hide;
Move/Hide/Learn/Eat cards, food blocks, traps; wins by eating
all 4 foods or exhausting the Shark), second is the 🦈 Shark
(dice bag of blue Currents / yellow Search / red Strike, swim
the current-space graph chaining Currents in decreasing order,
search/strike adjacent zones at zone value 2+/4+/5+, Growth
tiles, stored Energy buys Shark cards; wins only by striking
the Octopus and matching its secret confrontation colour).
NPC supported either seat. Assets from the BGA public release
(`kelp/261228-1200`; the linked table needs login) in
`assets/kelp/`, cover at `assets/shared/images/covers/kelp.jpg`,
rulebook at `assets/kelp/rulebook.pdf`. Card name/effect text is
a BGA overlay (not in the art), so individual card effects are
reconstructed from the rulebook clarifications + printed
cost/type/dice — see `assets/kelp/README.md`.

Text commands: `/kelp`, `/kelp_join`, `/kelp_join_npc`,
`/kelp_start`, `/kelp_act <action_id>`, `/kelp_rules`,
`/kelp_cancel` (creator) and `/kelp_rematch`.
Mini App: board button = `?startapp=kelp<chat>`
(private chats use `?app=kelp`). Engine: `kelp.py`; tests in
`tests/kelp/test_kelp.py`.

## Pergola (2-4 players)

How to play: https://www.youtube.com/watch?v=mX-nqcoE4m4 ·
BGA: https://en.boardgamearena.com/gamepanel?game=pergola

A digital adaptation of *Pergola* (Michał Gołąb Gołębiowski &
Przemek Wojtkowiak, Rebel Studio 2025), requested by Annalisa in
FB-0366 with a BGA table link. 15 turns each: pick one of the 4
tools above the action board, gain the 2 components printed on it
(hollyhocks, magnolias, buttercups, lavender, lanterns, insects),
then perform the action under it — Insect Flutter, Bird Flight,
Water Drip down your cascade, or Frog Jump on the pond for
insects/dragonflies. Honey pots fill at 4/7/9 bees on buttercups;
lanterns are one-time bonuses. Everything is public information.
NPC gardeners play by themselves. Art is the public BGA release
(`pergola/261023-0759`; the linked table needs login) in
`assets/pergola/`, cover at
`assets/shared/images/covers/pergola.jpg`, rules summary at
`assets/pergola/rulebook.pdf` (official PDF host returned 403).
Solo variant not implemented; cascade graph / dragonfly-lily
assignment / 3-player tool set reconstructed — see
`assets/pergola/README.md`.

Text commands: `/pergola`, `/pergola_join`, `/pergola_join_npc`,
`/pergola_start`, `/pergola_act <action_id>`, `/pergola_rules`,
`/pergola_cancel` (creator) and `/pergola_rematch`.
Mini App: board button = `?startapp=pergola<chat>`
(private chats use `?app=pergola`). Engine: `pergola.py`; tests in
`tests/pergola/test_pergola.py`.

## Azul: Stained Glass of Sintra (2-4 players)

BGA: https://en.boardgamearena.com/gamepanel?game=azulstainedglassofsintra

A digital adaptation of *Azul: Stained Glass of Sintra* (Michael
Kiesling, Next Move / Plan B 2018), game 57. Six rounds of factory
drafting: take all panes of one colour, place them on a pattern
strip at or right of your glazier (excess break), or spend the turn
moving the glazier back left. Completing a strip scores the round
colour bonus and the window plus windows to its right, keeping one
pane in the palace window. Palace side A (ornaments) by default,
side B (completed windows × one colour) via `/sintra_side b` in the
lobby. Everything is public information. NPC glaziers play by
themselves. Art is the public BGA release
(`azulstainedglassofsintra/261214-1110`) in `assets/sintra/`, cover
at `assets/shared/images/covers/sintra.jpg`, official rulebook at
`assets/sintra/rulebook.pdf`; strip decode in
`assets/sintra/README.md`.

Text commands: `/sintra`, `/sintra_join`, `/sintra_join_npc`,
`/sintra_side a|b`, `/sintra_start`, `/sintra_act <action_id>`,
`/sintra_rules`, `/sintra_cancel` (creator) and `/sintra_rematch`.
Mini App: board button = `?startapp=sintra<chat>`
(private chats use `?app=sintra`). Engine: `sintra.py`; tests in
`tests/sintra/test_sintra.py`.

## The Crew (2-5 players)

BGG: https://boardgamegeek.com/boardgame/284083/the-crew-the-quest-for-planet-nine

A digital adaptation of *The Crew: The Quest for Planet Nine*
(Thomas Sing, Kosmos, 2019) — co-operative trick-taking missions
with limited communication: win tricks to complete your task
cards in the order the tokens demand, signal one card per mission
(highest/lowest/only of its suit), and use the distress signal
when a mission looks impossible. 2 players get JARVIS, a third
open hand the commander plays. Missions 1-15 of the logbook are
implemented. Card/task art was extracted from BGA into `assets/thecrew/`,
the cover at
`assets/shared/images/covers/thecrew.jpg`, BGA sources at
`sources/thecrew/bga/`, and the rulebook is saved at
`assets/thecrew/rulebook.pdf`.

Rules notes: missions 1-15 only (the campaign ends after mission
15); order tokens, communication and the distress signal follow
the logbook. Note the attached rulebook PDF is the *Mission Deep
Sea* rulebook — core rules
are shared with Planet Nine, but its missions differ.

Text commands: `/thecrew`, `/thecrew_join`, `/thecrew_join_npc`,
`/thecrew_start`, `/thecrew_act <action_id>`, `/thecrew_rules`,
`/thecrew_cancel` (creator) and `/thecrew_rematch`. Mini App:
board button = `?startapp=thecrew<chat>` (private chats use
`?app=thecrew`). Engine: `thecrew.py`; tests in
`tests/thecrew/test_thecrew.py`.

## Biomos (2-4 players)

BGG: https://boardgamegeek.com/boardgame/362700/biomos

A digital adaptation of *Biomos* (Gricha German, Subverti / North
Star Games, 2023) — draft terrain tokens from a shared pool of 5,
slide them into your planet's ring (12-token track + 2 fixed
spaces + Moon), trigger Planetary Events, and claim basic/giant
biome cards whose exact terrain sequence appears around your ring.
Card patterns/points and art were extracted from BGA into `assets/biomos/`,
the cover at
`assets/shared/images/covers/biomos.jpg`, BGA sources at
`sources/biomos/bga/`, and the North Star rulebook is saved at
`assets/biomos/rulebook.pdf`.

Rules notes: Standard mode only (Family mode and solo Black Hole
not implemented); planet boards dealt at random; claimed biomes
stay face up; the BGA giant deck has 10 cards (the North Star
rulebook says 9 + Black Hole) and the BGA 10 are used. Scoring:
biome points + 3 per ring token matching your Moon + planet bonus
(1 per forest, plus 1 per planet-type token; forest planet 2 per
forest); ties go to the most different terrain types. Live score
breakdowns are shown.

Text commands: `/biomos`, `/biomos_join`, `/biomos_join_npc`,
`/biomos_start`, `/biomos_act <action_id>`, `/biomos_rules`,
`/biomos_cancel` (creator) and `/biomos_rematch`. Mini App:
board button = `?startapp=biomos<chat>` (private chats use
`?app=biomos`). Engine: `biomos.py`; tests in
`tests/biomos/test_biomos.py`.

## Carnuta (2-4 players)

BGG: https://boardgamegeek.com/boardgame/457386/carnuta

A digital adaptation of *Carnuta* (Yohan Goh, Hope S. Hwang &
Gary Kim, Repos Production, 2026) — two actions a turn (take a
card, play a card paying Sun/Moon runes, take runes, flip
runes), Padlocks unlock at 4/8 cards, bonus ingredients at
6/10, and an 11th card triggers the final round. Card/board
art was extracted from BGA into
`assets/carnuta/`, the cover at
`assets/shared/images/covers/carnuta.jpg`, BGA sources at
`sources/carnuta/bga/`, and the rulebook is saved at
`assets/carnuta/rulebook.pdf`.

Rules notes: BGA keeps the exact card library server-side, so
the 72-card deck is rebuilt from the rulebook (each ingredient
has the 7 scoring patterns listed for Mushroom plus a double;
4 Salt per Day/Night deck; starting cards score 1 per each of
two ingredients). Sickles refresh a row for free; hand limit 3
at end of turn; ties go to the best single ingredient.

Text commands: `/carnuta`, `/carnuta_join`,
`/carnuta_join_npc`, `/carnuta_start`,
`/carnuta_act <action_id>`, `/carnuta_rules`,
`/carnuta_cancel` (creator) and `/carnuta_rematch`.
Mini App: board button = `?startapp=carnuta<chat>` (private
chats use `?app=carnuta`). Engine: `carnuta.py`;
tests in `tests/carnuta/test_carnuta.py`.

## Wandering Towers (2-6 players)

BGG: https://boardgamegeek.com/boardgame/355483/wandering-towers

A digital adaptation of *Wandering Towers* (Wolfgang Kramer &
Michael Kiesling, Abacusspiele / Capstone, 2022) — play 2 movement
cards a turn to move your visible wizards or any tower around the
16-space ring, imprison wizards under landing towers to fill your
potion bottles, cast spells, and get every wizard into Ravenskeep.
Card/tower/spell/wizard/potion art and the landscape tiles were
extracted from BGA into
`assets/wanderingtowers/`, the cover at
`assets/shared/images/covers/wanderingtowers.jpg`, BGA sources at
`sources/wanderingtowers/bga/`, and the Capstone rulebook is saved
at `assets/wanderingtowers/rulebook.pdf`.

Rules notes: wizards/potions 5/6, 4/5, 4/5, 3/4, 3/4 for 2-6
players; covered wizards are hidden (memory element — the board
JSON sends only visible wizards and per-space hidden counts);
3 random spells of the 7 implemented (Piggyback, a reaction spell
also absent on BGA, is omitted; solo/co-op/team variants are not
implemented); the 90-card deck composition is a balanced
approximation over BGA's 23 card faces, as neither the rulebook
nor the BGA client publishes it.

Text commands: `/wanderingtowers`, `/wanderingtowers_join`,
`/wanderingtowers_join_npc`, `/wanderingtowers_start`,
`/wanderingtowers_act <action_id>`, `/wanderingtowers_rules`,
`/wanderingtowers_cancel` (creator) and `/wanderingtowers_rematch`.
Mini App: board button = `?startapp=wanderingtowers<chat>` (private
chats use `?app=wanderingtowers`). Engine: `wanderingtowers.py`;
tests in `tests/wanderingtowers/test_wanderingtowers.py`.

## Res Arcana (2-4 players, 2-5 with an expansion)

BGG: https://boardgamegeek.com/boardgame/262712/res-arcana

A digital adaptation of *Res Arcana* (Thomas Lehmann, Sand Castle
Games, 2019) with the *Lux et Tenebrae* and *Perlae Imperii*
expansions as lobby toggles — draft 8 artifacts, choose a mage,
collect essences each round and take one action per turn (play an
artifact, claim a monument or Place of Power, discard, use a
power, pass) racing to 10 VP (13 with Perlae; pearls are worth
1 VP each). Card data and art were extracted from BGA into
`assets/resarcana/`, the cover at
`assets/shared/images/covers/resarcana.jpg`, BGA sources at
`sources/resarcana/bga/`, and the three rulebooks are saved at
`assets/resarcana/rulebook.pdf`, `rulebook-lux.pdf` and
`rulebook-perlae.pdf`.

Rules notes: the draft is sequentialised one picker at a time;
"any essence" payments, choice collects and React powers resolve
automatically; a Pearl pays as any 1 essence (or convert it for
1 Gold / 2 essences); stored essences collect automatically.
See the `resarcana.py` docstring for the full simplification list.

Text commands: `/resarcana`, `/resarcana_join`,
`/resarcana_join_npc`, `/resarcana_lux`, `/resarcana_perlae`,
`/resarcana_start`, `/resarcana_act <action_id>`,
`/resarcana_rules`, `/resarcana_cancel` (creator) and
`/resarcana_rematch`. Mini App: board button =
`?startapp=resarcana<chat>` (private chats use `?app=resarcana`).
Engine: `resarcana.py`; tests in
`tests/resarcana/test_resarcana.py`.

## Sea Salt and Paper (2-4 players)

BGG: https://boardgamegeek.com/boardgame/367220/sea-salt-and-paper

A digital adaptation of *Sea Salt and Paper* (Bruno Cathala &
Théo Rivière, Bombyx, 2022) with the *Extra Salt* and *Extra
Pepper* expansions as lobby toggles — draw from the deck or a
discard pile, play origami duos for effects (crab, boat, fish,
swimmer+shark), collect shells/octopuses/penguins/sailors and
mermaids, and call STOP or LAST CHANCE at 7+ points, racing to
40/35/30 points (placing all 4 mermaids wins instantly).
Card data and art were extracted from BGA
into `assets/seasaltpaper/`, the cover at
`assets/shared/images/covers/seasaltpaper.jpg`, BGA sources at
`sources/seasaltpaper/bga/`, and the three rulebooks are saved at
`assets/seasaltpaper/rulebook.pdf`, `rulebook-extra-salt.pdf` and
`rulebook-extra-pepper.pdf`.

Rules notes: a boat duo's extra turn follows the current play
phase; the Hermit Crab takes a chosen card from each discard
pile; a face-down Coral Reef shell scores nothing. See the
`seasaltpaper.py` docstring for the full simplification list.

Text commands: `/seasaltpaper`, `/seasaltpaper_join`,
`/seasaltpaper_join_npc`, `/seasaltpaper_salt`,
`/seasaltpaper_pepper`, `/seasaltpaper_start`,
`/seasaltpaper_act <action_id>`, `/seasaltpaper_rules`,
`/seasaltpaper_cancel` (creator) and `/seasaltpaper_rematch`.
Mini App: board button = `?startapp=seasaltpaper<chat>` (private
chats use `?app=seasaltpaper`). Engine: `seasaltpaper.py`; tests
in `tests/seasaltpaper/test_seasaltpaper.py`.

## Reforest (1-4 players)

BGG: https://boardgamegeek.com/boardgame/387276/reforest

A digital adaptation of *Reforest: Plants of the Pacific Northwest
Coast* (Sebastien Bernier-Wong, Firestarter Games, 2024) — gather
plants or play one into your 6-space region (high 1 / middle 2 /
low 3), covering shorter plants for a succession discount;
shade-intolerant covered plants become stored energy. Three
rounds end when the plant deck empties and award an animal
visitor to the best habitat. The 91 plant and 10 visitor cards
and art were extracted from BGA into
`assets/reforest/`, the cover at
`assets/shared/images/covers/reforest.jpg`, BGA sources at
`sources/reforest/bga/`, and the rulebook is saved at
`assets/reforest/rulebook.pdf`. Solo mode included (beat the
total value of your 30 plants; one extra turn after the deck
empties the third time).

Rules notes: BGA keeps plant common names, effect texts and
visitor goals server-side (the sprite effect band is blank), so
plants are named by their printed latin name and each effect
band gets a generic effect of the same kind (white when played,
green passive, pink reaction, blue gather, brown when covered,
yellow canopy scoring); visitor goals are assigned by animal.
Effects auto-resolve. The optional 5-card event module is not
implemented.

Text commands: `/reforest`, `/reforest_join`,
`/reforest_join_npc`, `/reforest_start`,
`/reforest_act <action_id>`, `/reforest_rules`,
`/reforest_cancel` (creator) and `/reforest_rematch`.
Mini App: board button = `?startapp=reforest<chat>` (private
chats use `?app=reforest`). Engine: `reforest.py`; tests in
`tests/reforest/test_reforest.py`.

## Harmonies (1-4 players)

BGG: https://boardgamegeek.com/boardgame/414317/harmonies

A digital adaptation of *Harmonies* (Johan Benvenuto, Libellud,
2024) with the *Pulse* and *Crescendo* expansions as lobby
toggles — take the 3 tokens from a Central space and stack them
on your hex board (water, mountain, trunk/tree, field, building),
take Animal cards and place cubes when a habitat matches, and
score landscapes plus completed cards. Lobby options: board side
(A/B, plus C/D with Crescendo), Pulse and Crescendo (Crescendo
switches Sanctuaries + Whispers + boards C/D on together). Solo
mode included. Card data and art were extracted from BGA into
`assets/harmonies/`, the cover at
`assets/shared/images/covers/harmonies.jpg`, BGA sources at
`sources/harmonies/bga/`, and the rulebook is saved at
`assets/harmonies/rulebook.pdf`.

Rules notes: Nature's Spirit cards are not implemented; see the
`harmonies.py` docstring for the full simplification list.

Text commands: `/harmonies`, `/harmonies_join`,
`/harmonies_join_npc`, `/harmonies_side`, `/harmonies_pulse`,
`/harmonies_crescendo`, `/harmonies_start`,
`/harmonies_act <action_id>`, `/harmonies_rules`,
`/harmonies_cancel` (creator) and `/harmonies_rematch`.
Mini App: board button = `?startapp=harmonies<chat>` (private
chats use `?app=harmonies`). Engine: `harmonies.py`; tests in
`tests/harmonies/test_harmonies.py`.

## Parks (1-5 players)

BGG: https://boardgamegeek.com/boardgame/437306/parks-second-edition

A digital adaptation of *Parks* 2nd edition (Henry Audubon,
Keymaster Games, 2025) — two hikers each hike the trail over
three seasons, gathering Sun/Water/Forest/Mountain, buying Gear,
filling Canteens, taking Photos and visiting National Parks;
complete your Passion card for a bonus. Lobby options: choose
your Passion card (deal 2, keep 1) instead of random assignment,
camping mode (Campsite actions) and the Teddy Ranger automa.
Card data and art were extracted from BGA
into `assets/parks/`, the cover at
`assets/shared/images/covers/parks.jpg`, BGA sources at
`sources/parks/bga/`, and the rulebook is saved at
`assets/parks/rulebook.pdf`.

Rules notes: canteen-token benefits are a representative set
(the token faces are not on any BGA sheet), payments auto-resolve
cheapest-first, and solo/volunteer projects are not implemented;
see the `parks.py` docstring for the full simplification list.

Text commands: `/parks`, `/parks_join`, `/parks_join_npc`,
`/parks_passion`, `/parks_camping`, `/parks_teddy`,
`/parks_start`, `/parks_act <action_id>`, `/parks_rules`,
`/parks_cancel` (creator) and `/parks_rematch`.
Mini App: board button = `?startapp=parks<chat>` (private chats
use `?app=parks`). Engine: `parks.py`; tests in
`tests/parks/test_parks.py`.

## Files

- `game.py` – pure engine: deck, scoring, bust/Flip 7, actions, rounds.
- `azul.py` – pure engine: factories, pattern lines, wall scoring, final bonuses.
- `toybattle.py` – pure engine: Castle Field bases, stacks/connection, troop powers, medals, HQ win.
- `tokaidoduo.py` – pure engine: 37-station Pilgrim ring, Merchant trade routes, Artist zones, 1-2-1 dice draft, Wave tiles, Hot Spring, scoring.
- `altay.py` – pure engine: faction decks, production, market, settlement building, combat, achievements, final scoring, Seafarers ships/crews/routes/trade.
- `blackflag.py` – pure engine: Captains, Ships, hidden Roles, card combat, Treasure Chest, Doubloons, Hourglass and win checks.
- `fadenfroh.py` – pure engine: market drafting, three embroidered rows, 16 scoring cards, feather/hoop bonuses and final choice.
- `popcorn.py` – pure engine: bag-building movie market, theaters, seating, awards, audience draw and final scoring.
- `lodge.py` – pure engine: lodge building, guest placement, room/guest refresh, amenities and scoring.
- `cafebaras.py` – pure engine: dual-purpose café/customer cards, display refill, Regulars, Special Guests and scoring.
- `harvest.py` – pure engine: sunrise draft, wheelbarrow placement, crops, markets, workshop buildings and scoring.
- `rivervalleyglassworks.py` – pure engine: satchel/lake drafting, river place-and-gather, glassworks fill, overflow and scoring.
- `knarr.py` – pure engine: Viking recruiting columns, destination exploration, bracelet trading, reputation and the 40 VP end.
- `agentavenue.py` – pure engine: offer/recruit agent cards, meeple chase on the 14-space street, Codebreaker/Daredevil ends.
- `solstis.py` – pure engine: tile capture, panorama, rainbows, spirits, fires and scoring.
- `coffeerush.py` – pure engine: ingredient board, cups, order tabs, upgrades, Rush tokens and scoring.
- `pointsalad.py` – pure engine: 108 double-sided cards, 3 piles + veggie market, flipping and scoring.
- `forestshuffle.py` – pure engine: 161-card deck, trees/dwellers, effects/bonuses, appendix scoring.
- `potionexplosion.py` – pure engine: marble dispenser/explosions, 64 potion tiles, powers, Skill tokens.
- `citadelsduel.py` – pure engine: character draft, shared 4x4 city, council seats, King's Guard.
- `finca.py` – pure engine: windmill harvest/delivery, finca majorities, action/bonus mini-expansions.
- `loveletter.py` – pure engine: 21-card 2019 deck, favour tokens, private hands/peeks.
- `sevenwondersduel.py` – pure engine: Wonder draft, Age structures, trading/chains, Pantheon Divinities, Agora Senate/Conspiracies.
- `pixies.py` – pure engine: 70-card draft into a 3x3 grid, validated/spiral/zone scoring, Flower Power + Little Giants.
- `shallowsea.py` – pure engine: paired Tile + Fish drafting, 22-space Ocean, Coral/Sealife completion, Normal/Family modes.
- `everbloom.py` – pure engine: habitat building, landmark chips, Bloom cards, wildlife, Rival/Habitat/Theme options.
- `rummikub.py` – pure engine: tile sets, initial meld, table manipulation, exact-cover NPC solver.
- `tinderblox.py` – pure engine: deterministic 3D rigid-body physics (OBB/SAT/impulses, quaternions), keyframe replay, deck, NPC placement scan.
- `whitecastleduel.py` – pure engine: lantern-token castle, adjacent actions, task-queue nested effects, multiplier scoring, NPC.
- `kelp.py` – pure engine: asymmetric Octopus/Shark, hidden blocks, dice bag, Currents graph, confrontation, NPC.
- `pergola.py` – pure engine: tool drafting, garden placement, flutter/bird/water/frog actions, lanterns, honey pots, scoring, NPC.
- `sintra.py` – pure engine: factory drafting, glazier strips, window scoring, broken glass, side A/B finals, NPC.
- `thecrew.py` – pure engine: co-op trick-taking, missions 1-15, tasks/order tokens, communication, JARVIS.
- `biomos.py` – pure engine: terrain-token draft, sliding ring, Planetary Events, biome claims, scoring.
- `carnuta.py` – pure engine: 72-card Day/Night decks, Sun/Moon runes, Padlock/bonus track, ingredient scoring.
- `resarcana.py` – pure engine: Res Arcana + Lux/Perlae toggles, draft, essences, powers, scrolls, pearls.
- `seasaltpaper.py` – pure engine: Sea Salt and Paper + Extra Salt/Pepper toggles, duos, STOP/LAST CHANCE, event cards.
- `reforest.py` – pure engine: Reforest plants/visitors, regions, succession, solo mode.
- `harmonies.py` – pure engine: Harmonies token stacking, Animal cards, Pulse/Crescendo toggles, solo mode.
- `parks.py` – pure engine: Parks 2nd edition trail/seasons, Passion/camping/Teddy toggles.
- `yahtzee.py` – pure engine: dice, scorecard, turns, scoring.
- `fliptoons.py` – pure engine: deck, grid, abilities, market, final flip.
- `tornado.py` – pure engine: boats, decks, courses, ranks, movement, Grand Prix.
- `artichokes.py` – pure engine: garden stack/row, harvesting, all vegetable powers, win check.
- `fellowship.py` – pure engine: 37-card deck, chapter rosters/goals, setup exchanges, trick play, One Ring.
- `regicide.py` – pure engine: co-op vs 12 royals, combos, jester, yield.
- `odin.py` – pure engine: card shedding, set numbers, pickup, points race to 0.
- `game_modules/leaves.py` – pure engine: 13 Leaves set shedding onto row ends.
- `lsd.py` – pure engine: Let's Summon Demons dice activations, souls, demons.
- `spots.py` – pure engine: Spots dog dice, tricks, buried dice, bust.
- `castlecombo.py` – pure engine: Castle Combo 3×3 tableau, messenger, shields, sets.
- `game_registry.py` – the game catalog: one spec per game (commands, players, covers, Mini App routing).
- `web_assets.py` – Mini App static assets served by the bot.
- `bot.py` – Telegram polling, inline keyboards, commands, JSON state.
- `create_bot.py` – BotFather self-creation (MTProto, see above).
- `tests/test_game.py` – unit tests: `python3 -m pytest tests/test_game.py`
- `tests/regicide/test_regicide.py` – Regicide engine tests: `python3 -m pytest tests/regicide/test_regicide.py`
- `tests/odin/test_odin.py` – Odin engine tests: `python3 -m pytest tests/odin/test_odin.py`
- `tests/leaves/test_leaves.py` – 13 Leaves engine tests: `python3 -m pytest tests/leaves/test_leaves.py`
- `tests/lsd/test_lsd.py` – Let's Summon Demons engine tests: `python3 -m pytest tests/lsd/test_lsd.py`
- `tests/spots/test_spots.py` – Spots engine tests: `python3 -m pytest tests/spots/test_spots.py`
- `tests/azul/test_azul.py` – Azul engine tests: `python3 -m pytest tests/azul/test_azul.py`
- `tests/castlecombo/test_castlecombo.py` – Castle Combo engine tests: `python3 -m pytest tests/castlecombo/test_castlecombo.py`
- `tests/yahtzee/test_yahtzee.py` – Yahtzee unit tests: `python3 -m pytest tests/yahtzee/test_yahtzee.py`
- `tests/fliptoons/test_fliptoons.py` – Fliptoons unit tests: `python3 -m pytest tests/fliptoons/test_fliptoons.py`
- `tests/tornado/test_tornado.py` – Tornado Splash unit tests: `python3 -m pytest tests/tornado/test_tornado.py`
- `tests/artichokes/test_artichokes.py` – Abandon All Artichokes unit tests: `python3 -m pytest tests/artichokes/test_artichokes.py`
- `tests/fellowship/test_fellowship.py` – Fellowship engine tests: `python3 -m pytest tests/fellowship/test_fellowship.py`
- `tests/toybattle/test_toybattle.py` – Toy Battle engine tests: `python3 -m pytest tests/toybattle/test_toybattle.py`
- `tests/tokaidoduo/test_tokaidoduo.py` – Tokaido Duo engine tests: `python3 -m pytest tests/tokaidoduo/test_tokaidoduo.py`
- `tests/altay/test_altay.py` – Altay engine tests: `python3 -m pytest tests/altay/test_altay.py`
- `tests/test_wiring.py` – registry, bot wiring and Black Flag engine tests: `python3 -m pytest tests/test_wiring.py`
- `tests/rumblenation/test_rumblenation.py` – Rumble Nation engine tests: `python3 -m pytest tests/rumblenation/test_rumblenation.py`
- `tests/fadenfroh/test_fadenfroh.py` – Fadenfroh engine tests: `python3 -m pytest tests/fadenfroh/test_fadenfroh.py`
- `tests/popcorn/test_popcorn.py` – Popcorn engine tests: `python3 -m pytest tests/popcorn/test_popcorn.py`
- `tests/lodge/test_lodge.py` – Lodge engine tests: `python3 -m pytest tests/lodge/test_lodge.py`
- `tests/cafebaras/test_cafebaras.py` – Café Baras engine tests: `python3 -m pytest tests/cafebaras/test_cafebaras.py`
- `tests/harvest/test_harvest.py` – Harvest engine/autoplay/wiring tests: `python3 -m pytest tests/harvest/test_harvest.py`
- `tests/rivervalleyglassworks/test_rivervalleyglassworks.py` – River Valley Glassworks engine/autoplay/wiring tests: `python3 -m pytest tests/rivervalleyglassworks/test_rivervalleyglassworks.py`
- `tests/knarr/test_knarr.py` – Knarr engine tests: `python3 -m pytest tests/knarr/test_knarr.py`
- `tests/agentavenue/test_agentavenue.py` – Agent Avenue engine tests: `python3 -m pytest tests/agentavenue/test_agentavenue.py`
- `tests/solstis/test_solstis.py` – Solstis engine tests: `python3 -m pytest tests/solstis/test_solstis.py`
- `tests/coffeerush/test_coffeerush.py` – Coffee Rush engine tests: `python3 -m pytest tests/coffeerush/test_coffeerush.py`
- `tests/pointsalad/test_pointsalad.py` – Point Salad engine tests: `python3 -m pytest tests/pointsalad/test_pointsalad.py`
- `tests/forestshuffle/test_forestshuffle.py` – Forest Shuffle engine tests: `python3 -m pytest tests/forestshuffle/test_forestshuffle.py`
- `tests/potionexplosion/test_potionexplosion.py` – Potion Explosion engine tests: `python3 -m pytest tests/potionexplosion/test_potionexplosion.py`
- `tests/citadelsduel/test_citadelsduel.py` – Citadels Duel engine tests: `python3 -m unittest discover -s tests/citadelsduel`
- `tests/finca/test_finca.py` – Finca engine tests: `python3 -m unittest discover -s tests/finca`
- `tests/loveletter/test_loveletter.py` – Love Letter engine tests.
- `tests/sevenwondersduel/test_sevenwondersduel.py` – 7 Wonders Duel engine tests: `python3 -m unittest discover -s tests/sevenwondersduel`
- `tests/pixies/test_pixies.py` – Pixies engine tests: `python3 -m unittest discover -s tests/pixies`
- `tests/shallowsea/test_shallowsea.py` – Shallow Sea engine tests: `python3 -m unittest discover -s tests/shallowsea`
- `tests/everbloom/test_everbloom.py` – Everbloom engine tests: `python3 -m unittest discover -s tests/everbloom`
- `tests/rummikub/test_rummikub.py` – Rummikub engine tests: meld/manipulation/jokers/scoring/NPC/privacy.
- `tests/tinderblox/test_tinderblox.py` – Tinderblox engine tests: deck/setup/physics determinism/replay/elimination/NPC.
- `tests/tinderblox/test_tinderblox_bot.py` – Tinderblox bot wiring: board JSON privacy, API/chat/callback, /turn, TV.
- `tests/whitecastleduel/test_whitecastleduel.py` – White Castle Duel engine tests: draft, token colour rules, covered-colour reward, actions, scoring worked example, NPC games.
- `tests/whitecastleduel/test_whitecastleduel_bot.py` – White Castle Duel bot wiring: board JSON privacy, API/chat/callback, /turn, TV.
- `tests/kelp/test_kelp.py` – Kelp engine tests: setup/privacy, Octopus actions, Shark dice/move/search, confrontation, NPC games.
- `tests/kelp/test_kelp_bot.py` – Kelp bot wiring: board JSON privacy, API/chat/callback, /turn, TV.
- `tests/pergola/test_pergola.py` – Pergola engine tests: tool/supply totals, setup, scoring example, frog/water/lavender/honey/magnolia, NPC games.
- `tests/pergola/test_pergola_bot.py` – Pergola bot wiring: board JSON, API/chat/callback, /turn, TV.
- `tests/sintra/test_sintra.py` – Sintra engine tests: setup, glazier placement, strip completion, broken glass, finals, NPC games.
- `tests/sintra/test_sintra_bot.py` – Sintra bot wiring: board JSON, API/chat/callback, /turn, TV.
- `tests/thecrew/test_thecrew.py` – The Crew engine tests: `python3 -m pytest tests/thecrew/test_thecrew.py`
- `tests/biomos/test_biomos.py` – Biomos engine tests: `python3 -m pytest tests/biomos/test_biomos.py`
- `tests/carnuta/test_carnuta.py` – Carnuta engine tests: `python3 -m unittest discover -s tests/carnuta`
- `tests/wanderingtowers/test_wanderingtowers.py` – Wandering Towers engine tests: `python3 -m pytest tests/wanderingtowers/test_wanderingtowers.py`
- `tests/resarcana/test_resarcana.py` – Res Arcana engine tests.
- `tests/seasaltpaper/test_seasaltpaper.py` – Sea Salt and Paper engine tests.
- `tests/reforest/test_reforest.py` – Reforest engine tests: `python3 -m pytest tests/reforest/test_reforest.py`
- `tests/harmonies/test_harmonies.py` – Harmonies engine tests.
- `tests/parks/test_parks.py` – Parks engine tests.
- `assets/shared/flip7.html` – Mini App shell for all games (synced; one page, per-game view scripts)
- `assets/shallowsea/scripts/shallowsea.js` – Shallow Sea Mini App view (synced)
- `assets/everbloom/scripts/everbloom.js` – Everbloom Mini App view (synced)
- `assets/rummikub/scripts/rummikub.js` – Rummikub Mini App view (synced, staging board)
- `assets/tinderblox/scripts/tinderblox.js` – Tinderblox Mini App view (own WebGL 3D campfire, orbit camera, drag ghost, physics replay)
- `assets/whitecastleduel/scripts/whitecastleduel.js` – White Castle Duel Mini App view (tappable castle Locations/decks/tiles, BGA sprites)
- `assets/whitecastleduel/images/whitecastleduel-*.webp` and `assets/shared/images/covers/whitecastleduel.jpg` – BGA sprite sheets and cover
- `assets/whitecastleduel/rulebook.pdf` – Devir EN rulebook (rebuilt from page renders, 3.2 MB)
- `assets/kelp/scripts/kelp.js` – Kelp Mini App view (tappable forest zones/current spaces/cards, BGA sprites)
- `assets/kelp/images/kelp-*.webp` and `assets/shared/images/covers/kelp.jpg` – BGA board/card/block/dice sheets and cover
- `assets/kelp/rulebook.pdf` – EN rulebook v0.9.2 (rebuilt from page renders, 3.3 MB)
- `assets/pergola/scripts/pergola.js` – Pergola Mini App view (tappable tools/lilies/leaf piles/garden spots/cascade stones, BGA sprites)
- `assets/pergola/images/pergola-*.webp` and `assets/shared/images/covers/pergola.jpg` – BGA tool/leaf/insect/plant/pond sheets and cover
- `assets/pergola/rulebook.pdf` – rules summary (official Rebel PDF host returned 403)
- `assets/sintra/scripts/sintra.js` – Sintra Mini App view (tappable factories/strips/panes, BGA sprites)
- `assets/sintra/images/sintra-*.webp` and `assets/shared/images/covers/sintra.jpg` – BGA tiles/factories/strips/boards/glaziers and cover
- `assets/sintra/rulebook.pdf` – official English rulebook
- `assets/yahtzee/scripts/yahtzee.js` – Yahtzee Mini App view (synced)
- `assets/regicide/scripts/regicide.js` – Regicide Mini App view (synced, viewer-filtered hands)
- `assets/odin/scripts/odin.js` – Odin Mini App view (synced)
- `assets/leaves/scripts/leaves.js` – 13 Leaves Mini App view (synced)
- `assets/lsd/scripts/lsd.js` – Let's Summon Demons Mini App view (synced)
- `assets/spots/scripts/spots.js` – Spots Mini App view (synced)
- `assets/castlecombo/scripts/castlecombo.js` (+ `castlecombo-faces.js`) – Castle Combo Mini App view (synced)
- `assets/fliptoons/scripts/fliptoons.js` – Fliptoons Mini App view (synced)
- `assets/tornado/scripts/tornado.js` – Tornado Splash Mini App view (synced)
- `assets/artichokes/scripts/artichokes.js` – Abandon All Artichokes Mini App view (synced)
- `assets/fellowship/scripts/fellowship.js` – Fellowship Mini App view (synced, viewer-filtered hands)
- `assets/fellowship/images/fellowship_cards/` – Fellowship card/character sprite sheets from the TTS save
- `assets/azul/scripts/azul.js` – Azul Mini App view (synced)
- `assets/toybattle/scripts/toybattle.js` – Toy Battle Mini App view (synced, viewer-filtered racks)
- `assets/toybattle/images/toybattle-board.webp`, `assets/toybattle/images/toybattle-tiles.webp`, `assets/toybattle/images/toybattle-medals.webp` – BGA-extracted Toy Battle art
- `assets/tokaidoduo/scripts/tokaidoduo.js` – Tokaido Duo Mini App view (synced, board + seats)
- `assets/tokaidoduo/images/tokaidoduo-board.webp` – BGA board art for Tokaido Duo
- `assets/altay/scripts/altay.js` – Altay Mini App view (synced, viewer-filtered hands)
- `assets/altay/images/altay-board.webp`, `assets/altay/images/altay-actions.webp`, `assets/altay/images/altay-achievements.webp`, `assets/altay/images/altay-markers.webp`, `assets/altay/images/altay-tokens.webp` – BGA-extracted Altay art
- `assets/altay/images/altay-seafarers-*.webp` – BGA Seafarers action/achievement/token/ship art served directly as WEBP
- `assets/blackflag/scripts/blackflag.js` – Black Flag Mini App view (synced, viewer-filtered hands)
- `assets/blackflag/images/blackflag-cards.webp`, `assets/blackflag/images/blackflag-ships.webp`, `assets/blackflag/images/blackflag-board.webp`, `assets/blackflag/images/blackflag-cardback.webp` – TTS-extracted Black Flag art
- `assets/rumblenation/scripts/rumblenation.js` – Rumble Nation Mini App view (synced, real BGA sprites)
- `assets/rumblenation/images/rumblenation-board.webp`, `assets/rumblenation/images/rumblenation-cards.webp`, `assets/rumblenation/images/rumblenation-dice.webp`, `assets/rumblenation/images/rumblenation-tokens.webp` – BGA-extracted Rumble Nation art
- `assets/fadenfroh/scripts/fadenfroh.js` – Fadenfroh Mini App view (synced, viewer-filtered hands and BGA sprites)
- `assets/fadenfroh/images/fadenfroh-*.webp` and `sources/fadenfroh/bga/` – BGA-extracted Fadenfroh fabric, scoring, starting-card and token art
- `assets/popcorn/scripts/popcorn.js` – Popcorn Mini App view (synced, bot-driven board)
- `assets/popcorn/images/popcorn-board.webp` and `assets/shared/images/covers/popcorn.jpg` – BGA-extracted Popcorn board and cover art
- `assets/lodge/scripts/lodge.js` – Lodge Mini App view (synced, BGA sprites and build/guest buttons)
- `assets/lodge/images/lodge-*.webp` and `assets/shared/images/covers/lodge.png` – BGA-extracted Lodge rooms, guests, tokens, lifts, background and cover art
- `assets/cafebaras/scripts/cafebaras.js` – Café Baras Mini App view (synced, viewer-filtered hands, café/guest art)
- `assets/cafebaras/images/cafe_*.webp`, `guest_*.webp`, `counter_*.webp` and `assets/shared/images/covers/cafebaras.jpg` – TTS-extracted Café Baras card-top, guest and counter art; the lobby cover is the official box art. `assets/cafebaras/rulebook.pdf` – official Café Baras rulebook
- `assets/harvest/scripts/harvest.js` – Harvest Mini App view (board, farms, sunrise/market/workshop, action buttons)
- `assets/harvest/images/harvest-*.png|jpg` and `assets/shared/images/covers/harvest.jpg` – BGA-extracted Harvest boards, farm boards, sprites and cover
- `assets/harvest/rulebook.pdf` and `sources/harvest/rulebook.pdf` – quick Harvest rules PDF
- `sources/harvest/bga/` – BGA Harvest CSS/JS modules and original extracted art
- `assets/rivervalleyglassworks/scripts/rivervalleyglassworks.js` – River Valley Glassworks Mini App view (river, lake, glassworks grid, action buttons)
- `assets/rivervalleyglassworks/{tiles,tile0..5,lake}.png` and `assets/shared/images/covers/rivervalleyglassworks.jpg` – BGA-extracted glass sprites, river tiles, lake and cover
- `assets/rivervalleyglassworks/rulebook.pdf` – River Valley Glassworks rulebook
- `sources/rivervalleyglassworks/bga/` – BGA River Valley Glassworks CSS/JS modules and original extracted art
- `assets/knarr/scripts/knarr.js` – Knarr Mini App view (destinations, board Vikings, crew columns, ship, hand)
- `assets/knarr/images/knarr-*.jpg|png` and `assets/shared/images/covers/knarr.jpg` – BGA-extracted Knarr cards, destinations, boats, board, icons and cover
- `assets/knarr/rulebook.pdf` – Knarr rulebook
- `sources/knarr/bga/` – BGA Knarr CSS and original extracted art
- `assets/agentavenue/scripts/agentavenue.js` – Agent Avenue Mini App view (street board with meeples, offered pair, recruited agents, hand)
- `assets/agentavenue/images/agentavenue-*.webp` and `assets/shared/images/covers/agentavenue.jpg` – BGA-extracted Agent Avenue agents, boards, black market, meeples and cover
- `assets/agentavenue/rulebook.pdf` – Agent Avenue rulebook
- `sources/agentavenue/bga/` – BGA Agent Avenue CSS/JS and original extracted art
- `sources/cafebaras/tts-mod-3182017757/` – Café Baras TTS mod, decoded assets, OCR/build scripts and rulebook
- `sources/popcorn/bga/` – BGA Popcorn box/banner/display screenshots
- `sources/lodge/bga/` – BGA Lodge sprite sheets and client modules
- `assets/popcorn/rulebook.pdf` and `sources/popcorn/rulebook.pdf` – official Popcorn rulebook
- `sources/tokaidoduo/bga/` – BGA sprite sheets for Tokaido Duo (dice, wares, waves, paintings, boutiques, character boards)
- `assets/artichokes/images/artichokes_cards/` – BGA card art (0–9 vegetables, 10–14 Artichokes, 15 Rhubarb, 16 back)
- `assets/shared/images/covers/*.{jpg,png}` – box art shown as the lobby photo for each game (13 Leaves' cover lives in `assets/leaves/images/leaves-cover.jpg`)
- `web/server.py` – static-file server for local testing of the Mini App page only (no `/api/*`, so no synced play; the live Mini App is served by `bot.py` itself on `:8080`)
- `state.json` – created at runtime (per-chat games, decks, scores).

## Tests

```bash
python3 -m pytest tests/    # full suite (pytest; tests live in tests/, per game)
```
