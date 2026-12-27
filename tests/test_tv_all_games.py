"""TV mode for every game (2026-12-24): generic rooms reusing each
game's Mini App UI via the shim in assets/shared/flip7.html.

Guards:
- picker list == enabled list, every enabled game has dispatch
- no Telegram api() call for TV rooms (api rigged to explode)
- every enabled game: create -> join min by name -> lobby boards ->
  start -> spectator + phone boards JSON-safe, phase leaves lobby
- at least one real first move per game (discovered from the actor's
  own board, like the Mini App would offer, + per-game bodies)
- spectator privacy: no other player's hand/rack/legal cards in the
  viewer=None payload; a phone sees only its own private fields
"""
import copy
import json
import tempfile
import urllib.error
import urllib.request
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bot
import game_registry as GR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _boom(*a, **k):
    raise AssertionError("TV path must never send to Telegram")


def min_seats(key):
    spec = GR.GAMES_BY_KEY[key]
    return max(spec.min_players, bot.TV_MIN_PLAYERS.get(key, 0))


def started_room(key):
    """(state, code, joins) with min players seated and game started."""
    state = {}
    code, err = bot.tv_create(state, key)
    assert err is None, (key, err)
    joins = []
    for i in range(min_seats(key)):
        resp, err = bot.tv_join(state, code, f"P{i + 1}")
        assert err is None, (key, err)
        joins.append(resp)
    if key == "games":
        _, err = bot.tv_move(state, code, joins[0]["token"], "start")
    else:
        _, err = bot.tv_move(state, code, joins[0]["token"], "start",
                             body={"action": "start"})
    assert err is None, (key, "start", err)
    return state, code, joins


def actor_seat(state, code, joins):
    """Seat whose phone can act now (can_act, else actor/current)."""
    boards = [bot.tv_board(state, code, j["token"]) for j in joins]
    for i, b in enumerate(boards):
        if b.get("can_act"):
            return i, b
    for i, b in enumerate(boards):
        if b.get("actor") == i or b.get("current_index") == i \
                or b.get("current") == i:
            return i, b
    return 0, boards[0]


def first_move_candidates(key, b):
    """Move bodies the Mini App could send first, best first."""
    out = []
    for o in b.get("pending_options") or []:
        if isinstance(o, dict) and o.get("enabled", True) and "id" in o:
            out.append({"action": "act", "choice": o["id"]})
    pend = b.get("pending") or {}
    if isinstance(pend, dict):
        for o in pend.get("options") or []:
            if isinstance(o, dict) and "v" in o:
                out.append({"action": "choose", "choice": o["v"]})
    for o in b.get("options") or []:
        if not isinstance(o, dict):
            continue
        if o.get("action") and isinstance(o.get("params"), dict):
            out.append({"action": o["action"], **o["params"]})
        if o.get("code"):
            out.append({"action": "move", "code": o["code"]})
        if "id" in o:
            out.append({"action": "take", "id": o["id"]})
            out.append({"action": "act", "choice": o["id"]})
        if "source" in o and "color" in o:  # Azul draft option
            out.append({"action": "take", **o})
    table = {
        "sevenwonders": lambda: {"action": "act", "choice": b["choices"][0]["id"]},
        "odin": lambda: {"action": "play", "cards": [b["my_hand"][0]]},
        "leaves": lambda: {"action": "play", "value": b["my_hand"][0],
                           "count": 1},
        "spots": lambda: {"action": "trick", "tile": b["tiles"][0]["slug"]},
        "fliptoons": lambda: {"action": "hire", "slot": 0},
        "castlecombo": lambda: {"action": "buy", "iid":
                                b["rows"][str(b["messenger"])]["cards"][0]["iid"]},
        "artichokes": lambda: {"action": "harvest", "pos": 0},
        "fellowship": lambda: {"action": "choose",
                               "character": b["available"][0]},
        "tokaidoduo": lambda: {"action": "pick",
                               "char": b["legal"]["dice"][0]},
        "fadenfroh": lambda: {"action": "material", "kind": "thread"},
        "cafebaras": lambda: {"action": "add",
                              "card": b["legal"]["hand"][0]},
        "tornado": lambda: {"action": "pick", "boat": 0},
        "tinderblox": lambda: {"action": "place", "x": 0, "z": 0, "yaw": 0},
    }
    if key in table:
        try:
            out.append(table[key]())
        except Exception:
            pass
    if key == "fliptoons":
        out += [{"action": "hire", "slot": s} for s in (1, 2, 3)]
    for name in ("roll", "yield", "pass", "draw", "end", "auto",
                 "trick", "harvest", "refill", "flip", "hire", "buy",
                 "choose", "skip", "score", "act"):
        out.append({"action": name})
    # dedupe, keep order
    seen, uniq = set(), []
    for c in out:
        k = json.dumps(c, sort_keys=True, default=str)
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


class TvAllGamesTestCase(unittest.TestCase):
    def setUp(self):
        p = patch.object(bot, "api", _boom)
        p.start()
        self.addCleanup(p.stop)


class PickerAndDispatchTests(TvAllGamesTestCase):
    def test_picker_equals_enabled(self):
        payload = bot.tv_games_payload()
        self.assertEqual([g["key"] for g in payload],
                         list(bot.TV_ENABLED_KEYS))
        for g in payload:
            spec = GR.GAMES_BY_KEY[g["key"]]
            self.assertEqual(g["web_module"], spec.web_module)
            self.assertEqual(g["max_players"], spec.max_players)
            self.assertEqual(g["min_players"], min_seats(g["key"]))

    def test_every_enabled_game_has_dispatch(self):
        for key in bot.TV_ENABLED_KEYS:
            self.assertTrue(callable(bot._tv_board_fn(key)), key)
            self.assertTrue(callable(bot._tv_api_move_fn(key)), key)
            self.assertIn(key, bot.GAME_MAKERS)
            self.assertIn(key, bot.PLAYER_MAKERS)
            self.assertIn(key, bot.RENDERERS)
            self.assertIn(key, bot.NPC_PLAYERS)

    def test_excluded_games_refuse_and_stay_off_picker(self):
        picker = {g["key"] for g in bot.tv_games_payload()}
        for key, reason in bot.TV_EXCLUDED.items():
            self.assertNotIn(key, picker)
            self.assertTrue(reason)
            code, err = bot.tv_create({}, key)
            self.assertIsNone(code)
            self.assertTrue(err)

    def test_tv_chat_id_range(self):
        self.assertTrue(bot.is_tv_chat_id(bot.TV_CHAT_ID_BASE))
        self.assertTrue(bot.is_tv_chat_id(bot.TV_CHAT_ID_LIMIT - 1))
        self.assertFalse(bot.is_tv_chat_id(bot.TV_CHAT_ID_LIMIT))
        self.assertFalse(bot.is_tv_chat_id(-1004393094474))
        self.assertFalse(bot.is_tv_chat_id(0))


class EveryGameStartsTests(TvAllGamesTestCase):
    def test_create_join_start_boards(self):
        for key in bot.TV_ENABLED_KEYS:
            with self.subTest(game=key):
                state = {}
                code, err = bot.tv_create(state, key)
                self.assertIsNone(err)
                empty = bot.tv_board(state, code)
                json.dumps(empty)
                self.assertEqual(empty["game_key"], key)
                joins = []
                for i in range(min_seats(key)):
                    resp, err = bot.tv_join(state, code, f"P{i + 1}")
                    self.assertIsNone(err)
                    joins.append(resp)
                    json.dumps(bot.tv_board(state, code))
                    json.dumps(bot.tv_board(state, code, resp["token"]))
                # names survive (seated server-side, not via init_data)
                lobby = bot.tv_board(state, code)
                names = [p.get("name") for p in lobby.get("players") or []]
                self.assertEqual(names[:len(joins)],
                                 [f"P{i + 1}" for i in range(len(joins))])
                if key == "games":
                    _, err = bot.tv_move(state, code, joins[0]["token"],
                                         "start")
                else:
                    _, err = bot.tv_move(state, code, joins[0]["token"],
                                         "start", body={"action": "start"})
                self.assertIsNone(err)
                spec_board = bot.tv_board(state, code)
                phone = bot.tv_board(state, code, joins[0]["token"])
                json.dumps(spec_board)
                json.dumps(phone)
                self.assertNotEqual(spec_board.get("phase"), "lobby")
                self.assertFalse(spec_board.get("can_act"))
                self.assertEqual(phone.get("me"), 0)

    def test_first_real_move(self):
        for key in bot.TV_ENABLED_KEYS:
            if key == "games":
                continue  # Flip 7 moves covered by test_tv_fb0358
            with self.subTest(game=key):
                state, code, joins = started_room(key)
                seat, board = actor_seat(state, code, joins)
                moved = False
                for body in first_move_candidates(key, board):
                    trial = copy.deepcopy(state)
                    before = json.dumps(bot.tv_board(trial, code),
                                        sort_keys=True, default=str)
                    events, err = bot.tv_move(
                        trial, code, joins[seat]["token"],
                        body.get("action"), body=copy.deepcopy(body))
                    if err:
                        continue
                    after = json.dumps(bot.tv_board(trial, code),
                                       sort_keys=True, default=str)
                    if events or after != before:
                        moved = True
                        break
                self.assertTrue(moved, f"{key}: no first move worked")


# Keys that must never carry another player's private cards to a
# spectator (or to a non-owner phone).  Public-by-design fields
# (played cards, market, counts) are not listed.
PRIVATE_PLAYER_KEYS = ("hand", "rack", "demon_hand", "my_hand")


class SpectatorPrivacyTests(TvAllGamesTestCase):
    def test_spectator_sees_no_private_hands(self):
        for key in bot.TV_ENABLED_KEYS:
            with self.subTest(game=key):
                state, code, joins = started_room(key)
                spec = bot.tv_board(state, code)
                self.assertIn(spec.get("my_hand"), (None, []), key)
                self.assertIn(spec.get("my_demon_hand"), (None, []), key)
                self.assertIn(spec.get("current_legal"), (None, []), key)
                self.assertIn(spec.get("pending_hand"), (None, []), key)
                for p in spec.get("players") or []:
                    if not isinstance(p, dict) or p.get("jarvis"):
                        continue  # JARVIS hand is face-up by design
                    for k in PRIVATE_PLAYER_KEYS:
                        if k in p:
                            self.assertIn(p[k], (None, [], 0),
                                          f"{key} spectator {k}={p[k]!r}")
                # phone 0 must not see player 1's private fields
                phone = bot.tv_board(state, code, joins[0]["token"])
                players = phone.get("players") or []
                if len(players) > 1 and isinstance(players[1], dict):
                    for k in PRIVATE_PLAYER_KEYS:
                        if k in players[1]:
                            self.assertIn(
                                players[1][k], (None, [], 0),
                                f"{key} phone sees opponent {k}")


class AuditLeakTests(TvAllGamesTestCase):
    """Spectator leaks found by the 2026-12-24 three-batch audit."""

    def test_actor_options_stripped_for_spectator(self):
        for key in ("thecrew", "resarcana", "reforest", "parks",
                    "sevenwondersduel", "popcorn", "lodge",
                    "agentavenue", "blackflag"):
            with self.subTest(game=key):
                state, code, joins = started_room(key)
                spec = bot.tv_board(state, code)
                self.assertEqual(spec.get("pending_options") or [], [])
                if isinstance(spec.get("options"), list):
                    self.assertEqual(spec["options"], [])
                self.assertEqual(spec.get("legal") or {}, {})

    def test_blackflag_hidden_roles(self):
        state, code, joins = started_room("blackflag")
        spec = bot.tv_board(state, code)
        for p in spec["players"]:
            if p["role"]["hidden"]:
                self.assertIsNone(p["role"]["id"])
                self.assertIsNone(p["role"]["team"])
            self.assertEqual(p["hand"], [])

    def test_fadenfroh_supply_and_harvest_choices(self):
        state, code, joins = started_room("fadenfroh")
        for p in bot.tv_board(state, code)["players"]:
            self.assertEqual(p["supply"], [])
        state, code, joins = started_room("harvest")
        spec = bot.tv_board(state, code)
        for p in spec["players"]:
            self.assertEqual(p["character_choices"], [])
            self.assertEqual(p["farmhouse_choices"], [])

    def test_altay_fellowship_lsd_fliptoons(self):
        state, code, joins = started_room("altay")
        for p in bot.tv_board(state, code)["players"]:
            self.assertEqual(p["hand"], [])
        state, code, joins = started_room("fellowship")
        spec = bot.tv_board(state, code)
        self.assertEqual(spec.get("current_legal") or [], [])
        self.assertEqual(spec.get("pending_hand") or [], [])


class LobbySemanticsTests(TvAllGamesTestCase):
    def test_change_game_rebuilds_seats_for_each_engine(self):
        state = {}
        code, _ = bot.tv_create(state, "regicide")
        room = state["tv"][code]
        player, _ = bot.tv_join(state, code, "Ada")
        self.assertIsNone(bot.add_npc("regicide", room["g"]))
        for key in bot.TV_ENABLED_KEYS:
            with self.subTest(key=key):
                err = bot.tv_host_action(state, {
                    "room": code, "host_token": room["host_token"],
                    "action": "change", "game": key})
                self.assertIsNone(err)
                board = bot.tv_board(state, code, player["token"])
                self.assertEqual(board["game_key"], key)
                self.assertEqual(board["me"], 0)
                self.assertEqual(board["lobby_ids"], [player["player_id"], -1])
                self.assertTrue(bot._is_npc(bot._tv_game(room)["players"][1]))
                self.assertEqual(bot._tv_game(room)["created_by"], player["player_id"])

    def test_change_capacity_and_last_player_removal(self):
        state = {}
        code, _ = bot.tv_create(state)
        room = state["tv"][code]
        host = {"room": code, "host_token": room["host_token"]}
        seats = [bot.tv_join(state, code, name)[0] for name in ("A", "B", "C")]
        for game in ("unknown", "toybattle"):
            self.assertIsNotNone(bot.tv_host_action(state, dict(
                host, action="change", game=game)))
        self.assertEqual(bot.tv_board(state, code)["game_key"], "games")
        for seat in seats:
            remove = dict(host, action="remove", player_id=seat["player_id"])
            self.assertIsNone(bot.tv_host_action(state, remove))
            self.assertIsNotNone(bot.tv_host_action(state, remove))
            self.assertNotIn(seat["token"], room["tokens"])
        self.assertFalse(bot.tv_board(state, code)["players"])
        self.assertEqual(room["flip7"]["created_by"], 0)

    def test_npc_fill_and_start_spots_blackflag(self):
        for key, npcs in (("spots", 1), ("blackflag", 3)):
            if key not in bot.TV_ENABLED_KEYS:
                continue
            state = {}
            code, err = bot.tv_create(state, key)
            self.assertIsNone(err)
            resp, err = bot.tv_join(state, code, "Solo")
            self.assertIsNone(err)
            for _ in range(npcs):
                _, err = bot.tv_move(state, code, resp["token"], "npc",
                                     body={"action": "npc"})
                self.assertIsNone(err, (key, err))
            _, err = bot.tv_move(state, code, resp["token"], "start",
                                 body={"action": "start"})
            self.assertIsNone(err, (key, err))
            self.assertNotEqual(bot.tv_board(state, code)["phase"],
                                "lobby")

    def test_rematch_from_phone_azul(self):
        state, code, joins = started_room("azul")
        room = state["tv"][code]
        room["g"]["phase"] = "game_end"
        _, err = bot.tv_move(state, code, joins[1]["token"], "rematch",
                             body={"action": "rematch"})
        self.assertIsNone(err)
        board = bot.tv_board(state, code)
        self.assertEqual(board["phase"], "lobby")
        self.assertEqual(len(board["players"]), len(joins))
        _, err = bot.tv_move(state, code, joins[0]["token"], "start",
                             body={"action": "start"})
        self.assertIsNone(err)
        self.assertEqual(bot.tv_board(state, code)["phase"], "draft")

    def test_bad_token_cannot_move_or_see_hand(self):
        state, code, joins = started_room("loveletter")
        _, err = bot.tv_move(state, code, "bogus-token", "start",
                             body={"action": "start"})
        self.assertTrue(err)
        board = bot.tv_board(state, code, "bogus-token")
        self.assertIsNone(board["me"])
        for p in board["players"]:
            self.assertEqual(p.get("hand") or [], [])


class FrontendWiringTests(unittest.TestCase):
    def test_every_enabled_game_has_a_tv_theme(self):
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        for key in bot.TV_ENABLED_KEYS:
            self.assertIn(f'[data-game="{key}"]{{', html)

    def test_tv_page_picker_and_frame(self):
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        js = open(os.path.join(ROOT, "assets/tv/scripts/tv.js")).read()
        self.assertIn('id="picker"', html)
        self.assertIn("data-cfasync=\"false\"", html)
        self.assertIn("/api/tv/games", js)
        self.assertIn("tvRenderGeneric", js)
        self.assertIn("tvspec=1", js)
        self.assertIn("tvtoken=", js)

    def test_tv_started_hides_qr_and_fits_one_screen(self):
        # Albert 2026-12-24: after starting, hide the QR and
        # maximise; a TV does not scroll, whole board on screen.
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        js = open(os.path.join(ROOT, "assets/tv/scripts/tv.js")).read()
        self.assertIn("tv.js?v=17", html)
        # Fixed one-screen TV layout, side panel gone once started
        # (returns in lobby: class is phase-driven in tv.js).
        self.assertIn("body.tv-screen{height:100dvh;overflow:hidden",
                      html)
        self.assertIn("body.tv-started #side{display:none}", html)
        self.assertIn("body.tv-lobby #qr", html)
        self.assertIn("tvApplyScreenClass", js)
        self.assertIn("b.phase !== 'lobby'", js)
        # Fit scaling: measure + transform, refit on resize and on
        # iframe content mutation; phone view never fits.
        for needle in ("function tvFit()", "tvFrameContentSize",
                       "MutationObserver(tvScheduleFit)",
                       "addEventListener('resize', tvScheduleFit)",
                       "if (!TV.tvMode) return;"):
            self.assertIn(needle, js)
        # Spectator shim: parent fit replaces zoom, tall stacked
        # player boards go side by side on TV.
        shared = open(os.path.join(
            ROOT, "assets/shared/flip7.html")).read()
        self.assertNotIn("body.tv-spectator{zoom:", shared)
        for needle in ("body.tv-spectator #azBoard{display:grid",
                       "body.tv-spectator #shPlayers{display:grid",
                       "body.tv-spectator .ftplayers{display:grid",
                       "body.tv-spectator #tdBoard{display:grid"):
            self.assertIn(needle, shared)

    def test_tv_single_title_seamless_frame(self):
        # Albert 2026-12-24: title appeared twice (TV header + the
        # Mini App h1 inside the iframe) and the framed board read
        # as a window inside a window.  One title only: the shim
        # hides the inner h1 in both TV views (scoped to the TV
        # body classes, so the Telegram Mini App is unchanged),
        # Harvest/RVG turn-line name <b> too; the frame loses its
        # radius and the page uses the game's theme. Unique h1 suffixes (Knarr
        # final round, Pixies round x/y, Coffee Rush closed) move
        # to the TV header turn line.
        shared = open(os.path.join(
            ROOT, "assets/shared/flip7.html")).read()
        for needle in (
                "'body.tv-spectator .app-header,body.tv-phone .app-header h1"
                "{display:none!important}'",
                "body.tv-spectator #hvTurn>b",
                "body.tv-phone #rvTurn>b"):
            self.assertIn(needle, shared)
        # Hiding is TV-scoped only: no bare h1 display rule added.
        self.assertNotIn("\nh1{display:none", shared)
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        self.assertIn("#gameframe{width:100%", html)
        self.assertIn("border:0;background:transparent", html)
        self.assertIn("body{background:var(--table,", html)
        self.assertIn("body.tv-started.tv-generic #layout{padding:0}",
                      html)
        js = open(os.path.join(ROOT, "assets/tv/scripts/tv.js")).read()
        self.assertIn("classList.toggle('tv-generic'", js)
        for needle in ("b.final_round", "b.rounds && b.round",
                       "b.closed", "b.tv_actor"):
            self.assertIn(needle, js)
        bot = open(os.path.join(ROOT, "bot.py")).read()
        self.assertIn('board["tv_actor"] = _actor', bot)

    def test_shim_in_shared_page(self):
        html = open(os.path.join(ROOT, "assets/shared/flip7.html")).read()
        self.assertIn("window.__TV", html)
        self.assertIn("tvroom", html)
        self.assertIn("/api/tv/game", html)
        self.assertIn("/api/tv/move", html)
        # shim scripts opt out of Rocket Loader
        for m in __import__("re").finditer(
                r"<script[^>]*>(?:(?!</script>).)*__TV(?:(?!</script>).)*</script>",
                html, __import__("re").S):
            self.assertIn('data-cfasync="false"', m.group(0)[:200])


class HttpGenericTests(TvAllGamesTestCase):
    def setUp(self):
        super().setUp()
        self.state = {}
        tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        tmp.close()
        self.addCleanup(os.unlink, tmp.name)
        for target, value in (("STATE_FILE", tmp.name), ("WEB_PORT", 0)):
            p = patch.object(bot, target, value)
            p.start()
            self.addCleanup(p.stop)
        self.srv = bot.start_web_server(self.state)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def req(self, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            self.base + path, data=data,
            headers={"Content-Type": "application/json"} if data else {})
        try:
            with urllib.request.urlopen(request, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_host_only_changes_removal_and_cancellation(self):
        _, created = self.req("/api/tv/create", {"game": "games"})
        code = created["room"]
        host = {"room": code, "host_token": created["host_token"]}
        first, second = [self.req("/api/tv/join", {"room": code, "name": name})[1]
                         for name in ("Ada", "Bea")]
        for public in (created["board"], created["join_path"], first,
                       self.req(f"/api/tv/game?room={code}")[1]):
            self.assertNotIn(host["host_token"], json.dumps(public))
        path = "/api/tv/host"
        for token in (None, first["token"], "bad"):
            self.assertEqual(self.req(path, dict(host, action="cancel", host_token=token))[0], 400)
        self.assertEqual(self.req(path, dict(host, action="remove",
                                             player_id=first["player_id"]))[0], 200)
        self.assertEqual(self.state["tv"][code]["flip7"]["created_by"], second["player_id"])
        self.assertEqual(self.req(path, dict(host, action="change", game="regicide"))[0], 200)
        self.assertEqual(self.req("/api/tv/join", {"room": code, "name": "Cal"})[0], 200)
        move = {"room": code, "action": "start", "token": second["token"]}
        self.assertEqual(self.req("/api/tv/move", dict(move, token=first["token"]))[0], 400)
        self.assertEqual(self.req("/api/tv/move", dict(move, tv_game_key="games"))[0], 400)
        self.assertEqual(self.req("/api/tv/move", move)[0], 200)
        self.assertEqual(self.req(path, dict(host, action="change", game="spots"))[0], 400)
        self.assertEqual(self.req(path, dict(host, action="remove",
                                             player_id=second["player_id"]))[0], 400)
        self.assertEqual(self.req(path, dict(host, action="cancel"))[0], 200)
        self.assertEqual(self.req(f"/api/tv/game?room={code}")[0], 404)

    def test_picker_create_join_start_private_hand(self):
        status, payload = self.req("/api/tv/games")
        self.assertEqual(status, 200)
        self.assertEqual([g["key"] for g in payload["games"]],
                         list(bot.TV_ENABLED_KEYS))
        status, created = self.req("/api/tv/create",
                                   {"game": "loveletter"})
        self.assertEqual(status, 200)
        code = created["room"]
        self.assertEqual(created["game_key"], "loveletter")
        joins = []
        for name in ("Alice", "Bob"):
            status, resp = self.req("/api/tv/join",
                                    {"room": code, "name": name})
            self.assertEqual(status, 200)
            joins.append(resp)
        status, resp = self.req("/api/tv/move", {
            "room": code, "token": joins[0]["token"],
            "action": "start"})
        self.assertEqual(status, 200)
        # TV spectator: no hand anywhere
        status, spec = self.req(f"/api/tv/game?room={code}")
        self.assertEqual(status, 200)
        for p in spec["board"]["players"]:
            self.assertEqual(p.get("hand") or [], [])
        self.assertEqual(spec["games"], [])  # spectator: no mygames
        # phone: own hand only, games alias for the Mini App loader
        status, phone = self.req(
            f"/api/tv/game?room={code}&token={joins[0]['token']}")
        self.assertEqual(phone["board"]["me"], 0)
        self.assertTrue(phone["games"])
        hands = [p.get("hand") or [] for p in phone["board"]["players"]]
        self.assertEqual(sum(1 for h in hands if h), 1)


if __name__ == "__main__":
    unittest.main()
