"""FB-0358 TV mode prototype (Flip 7): plain-URL rooms, QR join,
phone identity tokens — and proof TV paths never touch Telegram.

Albert asked for a "tv" version: the screen shows the game board,
every player joins with a QR code and sees their hand on their
phone, URL not tied to Telegram.  Prototype game: Flip 7.
"""
import json
import os
import re
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bot
import game as G
import qr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _boom(*a, **k):
    raise AssertionError("TV path must never send to Telegram")


class TvTestCase(unittest.TestCase):
    def setUp(self):
        self.state = {}
        patchers = [patch.object(bot, name, _boom) for name in
                    ("send", "edit", "api", "send_board", "send_photo",
                     "send_document")]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

    def room(self, names=("Alice", "Bob", "Carol")):
        code, err = bot.tv_create(self.state)
        self.assertIsNone(err)
        joins = []
        for name in names:
            resp, err = bot.tv_join(self.state, code, name)
            self.assertIsNone(err)
            joins.append(resp)
        return code, joins

    def rig_deck(self, code, pop_order):
        """Replace the deck so draw() pops pop_order in sequence
        (padded with harmless number cards underneath)."""
        g = self.state["tv"][code]["flip7"]
        pad = [{"kind": "number", "value": v}
               for v in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12) * 4]
        g["deck"] = pad + list(reversed(pop_order))
        return g


class CreateJoinTests(TvTestCase):
    def test_create_room_code_shape_and_empty_lobby_board(self):
        code, err = bot.tv_create(self.state)
        self.assertIsNone(err)
        self.assertRegex(code, r"^[A-Z2-9]{5}$")
        self.assertFalse(set(code) & set("0O1IL"))
        board = bot.tv_board(self.state, code)
        self.assertEqual(board["phase"], "lobby")
        self.assertEqual(board["players"], [])
        self.assertIsNone(board["me"])
        self.assertIsNone(board["dealer"])
        self.assertTrue(board["join_open"])
        self.assertEqual(board["deck_count"], 94)
        self.assertNotIn("deck", board)  # deck order never exposed

    def test_create_rejects_unknown_games(self):
        # Behaviour intentionally changed 2026-12-24: TV mode was
        # generalised from the Flip 7 prototype to every game, so
        # azul creates a room now; unknown names still refuse.
        code, err = bot.tv_create(self.state, game="azul")
        self.assertIsNone(err)
        self.assertEqual(bot.tv_board(self.state, code)["game_key"],
                         "azul")
        code, err = bot.tv_create(self.state, game="not-a-game")
        self.assertIsNone(code)
        self.assertIn("unknown game", err)

    def test_join_three_and_token_rejoin_identity(self):
        code, joins = self.room()
        for i, resp in enumerate(joins):
            board = bot.tv_board(self.state, code, resp["token"])
            self.assertEqual(board["me"], i)
            self.assertEqual(board["players"][i]["name"],
                             ("Alice", "Bob", "Carol")[i])
            # Synthetic ids: positive, far above Telegram ids,
            # never negative (negative means NPC).
            self.assertGreater(resp["player_id"], 10 ** 12)
        # Invalid token = spectator, not an error leak.
        self.assertIsNone(bot.tv_board(self.state, code, "nope")["me"])
        self.assertIsNone(bot.tv_board(self.state, code)["me"])
        self.assertIsNone(bot.tv_board(self.state, "ZZZZZ"))

    def test_join_names_trimmed_deduped_capped(self):
        code, _ = bot.tv_create(self.state)
        a, _ = bot.tv_join(self.state, code, "  Sam   Smith ")
        b, _ = bot.tv_join(self.state, code, "sam smith")
        c, _ = bot.tv_join(self.state, code, "x" * 40)
        self.assertEqual(a["name"], "Sam Smith")
        self.assertEqual(b["name"], "sam smith 2")
        self.assertEqual(len(c["name"]), 24)
        resp, err = bot.tv_join(self.state, code, "   ")
        self.assertIsNone(resp)
        self.assertIn("name", err)
        resp, err = bot.tv_join(self.state, code, None)
        self.assertIsNone(resp)

    def test_join_name_with_markup_stored_raw_client_escapes(self):
        code, joins = self.room(names=("<script>alert(1)</script>",))
        board = bot.tv_board(self.state, code, joins[0]["token"])
        self.assertEqual(board["players"][0]["name"],
                         "<script>alert(1)</script>"[:24])
        with open(os.path.join(ROOT, "assets", "tv", "scripts",
                               "tv.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("tvEsc(p.name)", js)  # rendered escaped, always

    def test_join_after_start_refused_and_room_full(self):
        code, joins = self.room(names=tuple(f"P{i}" for i in range(6)))
        resp, err = bot.tv_join(self.state, code, "Seventh")
        self.assertIsNone(resp)
        self.assertIn("full", err)
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "start")
        self.assertIsNone(err)
        resp, err = bot.tv_join(self.state, code, "Late")
        self.assertIsNone(resp)
        self.assertIn("already started", err)

    def test_room_prune_and_cap(self):
        now = time.time()
        old, _ = bot.tv_create(self.state, now=now - 25 * 3600)
        code, err = bot.tv_create(self.state, now=now)
        self.assertIsNone(err)
        self.assertNotIn(old, self.state["tv"])  # pruned on create
        for i in range(bot.TV_MAX_ROOMS - 1):
            self.state["tv"][f"FAKE{i}"] = {"created": now}
        code, err = bot.tv_create(self.state, now=now)
        self.assertIsNone(code)
        self.assertIn("too many", err)


class MoveTests(TvTestCase):
    def test_start_requires_two_and_seated_player(self):
        code, joins = self.room(names=("Solo",))
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "start")
        self.assertIn("at least 2", err)
        _, err = bot.tv_move(self.state, code, "bogus-token", "start")
        self.assertIn("not seated", err)
        bot.tv_join(self.state, code, "Second")
        events, err = bot.tv_move(self.state, code,
                                  joins[0]["token"], "start")
        self.assertIsNone(err)
        # dealing = a dealt Second Chance choice is pending
        self.assertIn(bot.tv_board(self.state, code)["phase"],
                      ("playing", "dealing"))

    def test_only_current_player_can_hit_or_stay(self):
        code, joins = self.room()
        self.rig_deck(code, [{"kind": "number", "value": v}
                             for v in (3, 4, 5, 6, 7, 8)])
        bot.tv_move(self.state, code, joins[0]["token"], "start")
        board = bot.tv_board(self.state, code)
        self.assertEqual(board["current_index"], 0)
        _, err = bot.tv_move(self.state, code, joins[1]["token"], "hit")
        self.assertIn("Alice", err)
        _, err = bot.tv_move(self.state, code, joins[2]["token"],
                             "stay")
        self.assertIn("Alice", err)
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "stay")
        self.assertIsNone(err)
        # Wrong token cannot move at all.
        _, err = bot.tv_move(self.state, code, "wrong", "hit")
        self.assertIn("not seated", err)
        # Unknown actions are refused, join is not a move.
        _, err = bot.tv_move(self.state, code, joins[1]["token"],
                             "join")
        self.assertIn("unknown action", err)

    def test_pending_action_only_chooser_picks_valid_target(self):
        code, joins = self.room()
        self.rig_deck(code, [{"kind": "action", "value": "Freeze"},
                             {"kind": "number", "value": 5},
                             {"kind": "number", "value": 6}])
        bot.tv_move(self.state, code, joins[0]["token"], "start")
        board = bot.tv_board(self.state, code)
        self.assertEqual(board["pending_action"]["action"], "Freeze")
        # Bob is not the chooser.
        _, err = bot.tv_move(self.state, code, joins[1]["token"],
                             "action", 2)
        self.assertIn("chooser", err)
        # Invalid target refused.
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "action", 99)
        self.assertIn("invalid target", err)
        # Alice freezes Bob; dealing then finishes for Carol.
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "action", 1)
        self.assertIsNone(err)
        board = bot.tv_board(self.state, code)
        self.assertEqual(board["players"][1]["status"], "frozen")
        self.assertEqual(board["phase"], "playing")
        # Bob was frozen before his initial card, so Carol is dealt
        # the next card off the deck (the 5).
        self.assertEqual(board["players"][2]["numbers"], [5])

    def test_revenge_toggle_lobby_only(self):
        code, joins = self.room(names=("A", "B"))
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "revenge")
        self.assertIsNone(err)
        self.assertEqual(bot.tv_board(self.state, code)["mode"],
                         "revenge")
        bot.tv_move(self.state, code, joins[0]["token"], "start")
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "revenge")
        self.assertIn("lobby", err)

    def test_next_round_and_rematch_keeps_seats_and_tokens(self):
        code, joins = self.room(names=("A", "B"))
        bot.tv_move(self.state, code, joins[0]["token"], "start")
        g = self.state["tv"][code]["flip7"]
        # Rematch refused mid-game.
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "rematch")
        self.assertIn("not over", err)
        # Next round from round_end.
        g["phase"] = "round_end"
        _, err = bot.tv_move(self.state, code, joins[1]["token"],
                             "next")
        self.assertIsNone(err)
        self.assertEqual(bot.tv_board(self.state, code)["round"], 2)
        # Rematch after game_end: same seats, same tokens, lobby.
        g["players"][0]["total"] = 210
        g["phase"] = "game_end"
        g["winner_id"] = g["players"][0]["user_id"]
        ids_before = [p["user_id"] for p in g["players"]]
        _, err = bot.tv_move(self.state, code, joins[1]["token"],
                             "rematch")
        self.assertIsNone(err)
        board = bot.tv_board(self.state, code, joins[1]["token"])
        self.assertEqual(board["phase"], "lobby")
        self.assertEqual(board["me"], 1)  # token still seated
        self.assertEqual([p["user_id"] for p in board["players"]],
                         ids_before)
        self.assertEqual([p["total"] for p in board["players"]],
                         [0, 0])
        # And the same phones can start the rematch.
        _, err = bot.tv_move(self.state, code, joins[0]["token"],
                             "start")
        self.assertIsNone(err)

    def test_events_recorded_for_tv_line(self):
        code, joins = self.room(names=("A", "B"))
        bot.tv_move(self.state, code, joins[0]["token"], "start")
        events = bot.tv_board(self.state, code)["events"]
        self.assertTrue(any("joined" in e for e in events))
        self.assertTrue(any("started" in e for e in events))


class TelegramPathUnchangedTests(unittest.TestCase):
    """The _flip7_move extraction must keep Mini App behaviour:
    moves still render to the Telegram group board."""

    def test_api_move_still_renders_and_rematches(self):
        sent = []
        g = G.new_game(-100, 42, "Alice")
        g["players"].append(G.new_player(43, "Bob"))
        state = {"games": {"-100": g}}
        with patch.object(bot, "send_board",
                          lambda *a, **k: sent.append(a) or
                          {"ok": True, "result": {"message_id": 7}}), \
                patch.object(bot, "api", lambda *a, **k: {"ok": True}), \
                patch.object(bot, "edit", lambda *a, **k: {"ok": True}):
            events, err = bot.api_move(state, -100, 42, "revenge")
            self.assertIsNone(err)
            self.assertEqual(g["mode"], "revenge")
            events, err = bot.api_move(state, -100, 42, "start")
            self.assertIsNone(err)
            self.assertTrue(sent)  # group board posted
            g["phase"] = "game_end"
            events, err = bot.api_move(state, -100, 42, "rematch")
            self.assertIsNone(err)
            self.assertEqual(g["phase"], "lobby")
            self.assertEqual(g["mode"], "revenge")


class QrTests(unittest.TestCase):
    def test_structure_and_svg(self):
        version, mod = qr.encode("https://flip7.xamin.it/tv?room=ABCDE")
        self.assertEqual(version, 3)
        self.assertEqual(len(mod), 29)
        # Finder patterns: dark corners, light separators.
        self.assertTrue(mod[0][0] and mod[0][6] and mod[6][0])
        self.assertTrue(mod[0][28] and mod[28][0])
        self.assertFalse(mod[7][0] or mod[0][7])
        self.assertTrue(mod[29 - 8][8])  # dark module
        svg = qr.svg("https://flip7.xamin.it/tv?room=ABCDE")
        self.assertIn('viewBox="0 0 37 37"', svg)  # 29 + 4+4 quiet
        self.assertIn('fill="#ffffff"', svg)
        with self.assertRaises(ValueError):
            qr.encode("x" * 214)

    def test_format_info_and_payload_roundtrip(self):
        # Read the matrix back like a scanner: format bits -> mask,
        # unmask, extract codewords, deinterleave, parse payload.
        text = "https://flip7.xamin.it/tv?room=XYZ23"
        version, mod = qr.encode(text)
        size = len(mod)
        fmt = 0
        for i, (r, c) in enumerate(
                [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5),
                 (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8),
                 (2, 8), (1, 8), (0, 8)]):
            if mod[r][c]:
                fmt |= 1 << i
        data5 = (fmt ^ 0x5412) >> 10
        self.assertEqual(data5 >> 3, 0)  # EC level M indicator
        mask = data5 & 7
        func = [[False] * size for _ in range(size)]
        for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
            for dr in range(-1, 8):
                for dc in range(-1, 8):
                    r, c = top + dr, left + dc
                    if 0 <= r < size and 0 <= c < size:
                        func[r][c] = True
        for i in range(size):
            func[6][i] = func[i][6] = True
        for r in qr._ALIGNMENT[version]:
            for c in qr._ALIGNMENT[version]:
                if func[r][c]:
                    continue
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        func[r + dr][c + dc] = True
        for i in range(9):
            func[8][i] = func[i][8] = True
        for i in range(8):
            func[8][size - 1 - i] = func[size - 1 - i][8] = True
        bits, upward, col = [], True, size - 1
        while col > 0:
            if col == 6:
                col -= 1
            rows = range(size - 1, -1, -1) if upward else range(size)
            for r in rows:
                for c in (col, col - 1):
                    if func[r][c]:
                        continue
                    bit = 1 if mod[r][c] else 0
                    if qr._MASKS[mask](r, c):
                        bit ^= 1
                    bits.append(bit)
            upward, col = not upward, col - 2
        ec_len, groups = qr._EC_M[version]
        total = sum(n * (cw + ec_len) for n, cw in groups)
        cws = []
        for i in range(total):
            byte = 0
            for bit in bits[i * 8:(i + 1) * 8]:
                byte = (byte << 1) | bit
            cws.append(byte)
        blocks = []
        for count, cw in groups:
            blocks += [[0] * cw for _ in range(count)]
        idx = 0
        for i in range(max(len(b) for b in blocks)):
            for b in blocks:
                if i < len(b):
                    b[i] = cws[idx]
                    idx += 1
        data = [b for block in blocks for b in block]
        dbits = [(b >> i) & 1 for b in data for i in range(7, -1, -1)]

        def take(n):
            v = 0
            for _ in range(n):
                v = (v << 1) | dbits.pop(0)
            return v

        self.assertEqual(take(4), 0b0100)  # byte mode
        payload = bytes(take(8) for _ in range(take(8)))
        self.assertEqual(payload.decode(), text)

    def test_qr_svg_only_for_join_urls(self):
        self.assertIsNotNone(
            bot.tv_qr_svg("https://flip7.xamin.it/tv?room=ABCDE"))
        self.assertIsNotNone(
            bot.tv_qr_svg("http://127.0.0.1:8080/tv?room=ABCDE"))
        self.assertIsNone(bot.tv_qr_svg("https://evil.example/phish"))
        self.assertIsNone(bot.tv_qr_svg("https://x.it/tv?room=abc"))
        self.assertIsNone(bot.tv_qr_svg(None))

    @unittest.skipUnless(
        __import__("importlib").util.find_spec("zxingcpp"),
        "zxingcpp not installed (verified manually, FB-0358)")
    def test_qr_decodes_with_zxing(self):
        import zxingcpp
        from PIL import Image
        url = "https://flip7.xamin.it/tv?room=ABCDE"
        _v, mod = qr.encode(url)
        scale, border = 12, 4
        size = (len(mod) + border * 2) * scale
        img = Image.new("L", (size, size), 255)
        px = img.load()
        for r, row in enumerate(mod):
            for c, dark in enumerate(row):
                if dark:
                    for dy in range(scale):
                        for dx in range(scale):
                            px[(c + border) * scale + dx,
                               (r + border) * scale + dy] = 0
        got = [r.text for r in zxingcpp.read_barcodes(img)]
        self.assertEqual(got, [url])


class HttpTests(TvTestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.NamedTemporaryFile(
            suffix=".json", delete=False)
        tmp.close()
        self.addCleanup(os.unlink, tmp.name)
        for target, value in (("STATE_FILE", tmp.name),
                              ("WEB_PORT", 0)):
            p = patch.object(bot, target, value)
            p.start()
            self.addCleanup(p.stop)
        self.srv = bot.start_web_server(self.state)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def req(self, path, body=None):
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + path, data=data,
                                         headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_tv_page_script_and_full_flow(self):
        status, _h, body = self.req("/tv")
        self.assertEqual(status, 200)
        html = body.decode()
        self.assertIn('data-cfasync="false"', html)
        self.assertIn("/assets/tv/scripts/tv.js?v=", html)
        self.assertNotIn("onclick", html)
        self.assertNotIn("telegram.org", html)  # no Telegram at all
        status, _h, body = self.req("/assets/tv/scripts/tv.js?v=1")
        self.assertEqual(status, 200)
        js = body.decode()
        # Never-blank markers (test_wiring scans every scripts/ dir).
        for needle in ("caricamento", "riprovo",
                       "classList.remove('hidden')", "AbortController"):
            self.assertIn(needle, js)
        self.assertNotIn("onclick", js)

        status, _h, body = self.req("/api/tv/create",
                                    {"game": "flip7"})
        self.assertEqual(status, 200)
        created = json.loads(body)
        code = created["room"]
        self.assertEqual(created["join_path"], f"/tv?room={code}")

        status, _h, body = self.req(
            f"/api/tv/game?room={code}")
        payload = json.loads(body)
        self.assertTrue(payload["ok"])
        self.assertIsNone(payload["me"])
        self.assertEqual(payload["board"]["players"], [])

        joins = []
        for name in ("Alice", "Bob"):
            status, _h, body = self.req("/api/tv/join",
                                        {"room": code, "name": name})
            self.assertEqual(status, 200)
            joins.append(json.loads(body))
        status, _h, body = self.req("/api/tv/move", {
            "room": code, "token": joins[0]["token"],
            "action": "start"})
        self.assertEqual(status, 200)
        self.assertIn(json.loads(body)["board"]["phase"],
                      ("playing", "dealing"))

        status, headers, body = self.req(
            "/api/tv/qr?u=" + urllib.request.quote(
                f"https://flip7.xamin.it/tv?room={code}", safe=""))
        self.assertEqual(status, 200)
        self.assertIn("image/svg+xml", headers.get("Content-Type"))
        self.assertIn(b"<svg", body)
        status, _h, _b = self.req("/api/tv/qr?u=https://evil.example/")
        self.assertEqual(status, 400)
        status, _h, _b = self.req("/api/tv/game?room=ZZZZZ")
        self.assertEqual(status, 404)


class StatePersistenceTests(unittest.TestCase):
    def test_load_state_keeps_tv_rooms(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False) as f:
            json.dump({"tv": {"ABCDE": {"game": "flip7",
                                        "created": 1,
                                        "flip7": {"players": []},
                                        "tokens": {}}}}, f)
            path = f.name
        self.addCleanup(os.unlink, path)
        with patch.object(bot, "STATE_FILE", path):
            state = bot.load_state()
        self.assertIn("ABCDE", state["tv"])
        with patch.object(bot, "STATE_FILE", path + ".missing"):
            state = bot.load_state()
        self.assertEqual(state["tv"], {})


class WaitingTests(TvTestCase):
    """Albert 2026-12-24: whose turn / which card is being waited
    on, normalised as tv_waiting for the phone banner + TV bar."""

    def test_lobby_waits_on_nobody(self):
        code, _joins = self.room()
        board = bot.tv_board(self.state, code)
        self.assertIsNone(board["tv_waiting"])

    def test_turn_waiting_names_current_player(self):
        code, joins = self.room()
        self.rig_deck(code, [{"kind": "number", "value": v}
                             for v in (3, 4, 5, 6, 7, 8)])
        bot.tv_move(self.state, code, joins[0]["token"], "start")
        board = bot.tv_board(self.state, code)
        self.assertEqual(board["tv_waiting"],
                         {"actor": 0, "kind": "turn"})
        self.assertEqual(board["tv_actor"], 0)

    def test_pending_choice_waits_on_chooser_with_card(self):
        code, joins = self.room()
        self.rig_deck(code, [{"kind": "action", "value": "Freeze"},
                             {"kind": "number", "value": 5},
                             {"kind": "number", "value": 6}])
        bot.tv_move(self.state, code, joins[0]["token"], "start")
        board = bot.tv_board(self.state, code)
        self.assertEqual(board["tv_waiting"]["kind"], "choice")
        self.assertEqual(board["tv_waiting"]["card"], "Freeze")
        self.assertEqual(board["tv_waiting"]["actor"], 0)
        self.assertEqual(board["tv_actor"], 0)

    def test_flip3_waiting_shows_card_and_target(self):
        board = {"phase": "playing", "mode": "revenge",
                 "pending_action": None,
                 "flip3": {"target_index": 2, "remaining": 3}}
        g = {"players": [{}, {}, {}]}
        self.assertEqual(bot._tv_waiting("games", g, board, 0),
                         {"actor": 2, "kind": "flip",
                          "card": "Flip Four!", "remaining": 3})

    def test_generic_pending_prompt_and_end_phase(self):
        g = {"players": [{}, {}]}
        board = {"phase": "playing",
                 "pending": {"prompt": "Pick a tile"}}
        self.assertEqual(bot._tv_waiting("azul", g, board, 1),
                         {"actor": 1, "kind": "choice",
                          "label": "Pick a tile"})
        board = {"phase": "game_end", "pending": None}
        self.assertIsNone(bot._tv_waiting("azul", g, board, 1))

    def test_waitbar_wiring(self):
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        self.assertIn('id="waitbar"', html)
        self.assertIn("body.my-turn #waitbar", html)
        self.assertIn("tv.js?v=15", html)
        js = open(os.path.join(
            ROOT, "assets/tv/scripts/tv.js")).read()
        for needle in ("tvRenderWaiting", "navigator.vibrate",
                       "YOUR TURN", "Waiting on", "tv_waiting"):
            self.assertIn(needle, js)

    def test_phone_reachability_wiring(self):
        # Albert 2026-12-24: no "this screen is the TV" block on
        # the phone; actions in a bottom sheet / fixed bar.
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        for needle in ("body:not(.tv-screen) #viewtoggle"
                       "{display:none}",
                       "body:not(.tv-screen) #side{order:1",
                       "#side.small:has(> #controls:empty)"):
            self.assertIn(needle, html)
        shim = open(os.path.join(
            ROOT, "assets/shared/flip7.html")).read()
        for needle in ('body.tv-phone [id$="Actions"]:has(button)'
                       '{position:fixed;',
                       'body.tv-phone [id$="Start"]'):
            self.assertIn(needle, shim)

    def test_bust_effect_wiring(self):
        # Albert 2026-12-24: bust seat effect, held a few
        # seconds on TV when the bust ends the round.
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        for needle in (".seat.bust-fx", ".bust-stamp",
                       ".fcard.dup-fx", "bust-banner"):
            self.assertIn(needle, html)
        js = open(os.path.join(
            ROOT, "assets/tv/scripts/tv.js")).read()
        for needle in ("TV_BUST_HOLD_MS", "bust_hold", "bust_all",
                       "prevStatus", "EVERYONE BUSTED"):
            self.assertIn(needle, js)

    def test_stayed_card_rotated_wiring(self):
        # Albert 2026-12-24: when someone stays, their last card
        # is flipped 90deg (TV, phone and Mini App alike).
        tv_html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        self.assertIn(".fcard.stayed-card{transform:rotate(90deg)",
                      tv_html)
        self.assertIn(".fcard.stay-turn", tv_html)
        tv_js = open(os.path.join(
            ROOT, "assets/tv/scripts/tv.js")).read()
        self.assertIn("stayed-card", tv_js)
        self.assertIn("justStayed", tv_js)
        app_html = open(os.path.join(
            ROOT, "assets/shared/flip7.html")).read()
        self.assertIn(".fcard.stayed-card{transform:rotate(90deg)",
                      app_html)
        app_js = open(os.path.join(
            ROOT, "assets/shared/scripts/flip7.js")).read()
        self.assertIn("stayed-card", app_js)
        self.assertIn("justStayed", app_js)

    def test_flip7_sound_wiring(self):
        # Albert 2026-12-24: sound effects on the TV for Flip 7,
        # recorded Kenney CC0 samples, toggle persisted, phones
        # silent.
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        self.assertIn('id="soundbtn"', html)
        self.assertIn("tv.js?v=15", html)
        js = open(os.path.join(
            ROOT, "assets/tv/scripts/tv.js")).read()
        for needle in ("TV_SOUND_FILES", "tvSoundDiff",
                       "/assets/tv/sounds/", "decodeAudioData",
                       "tvSoundUnlock", "localStorage.getItem"
                       "('tv_sound')",
                       "if (!TV.tvMode || !TV_SOUND.on"):
            self.assertIn(needle, js)
        for fx in ("card", "bust", "stay", "action", "freeze",
                   "save", "flip7", "round", "win", "turn"):
            self.assertIn(fx + ":", js)
        sounds = os.path.join(ROOT, "assets/tv/sounds")
        for name in ("card1", "card2", "bust", "stay", "action",
                     "freeze", "save", "flip7", "round", "win",
                     "turn"):
            self.assertTrue(os.path.isfile(
                os.path.join(sounds, name + ".mp3")), name)
        self.assertTrue(os.path.isfile(
            os.path.join(sounds, "CREDITS.md")))

    def test_yahtzee_rummikub_spots_sound_wiring(self):
        # Albert 2026-12-24: TV sounds for Yahtzee, Rummikub
        # and Spots too, same sampled CC0 mechanics as Flip 7.
        js = open(os.path.join(
            ROOT, "assets/tv/scripts/tv.js")).read()
        for needle in ("TV_SOUND_GAMES", "TV_SOUND_DIFFS",
                       "tvYahtzeeSoundDiff",
                       "tvRummikubSoundDiff",
                       "tvSpotsSoundDiff", "prevSoundGen"):
            self.assertIn(needle, js)
        for fx in ("roll", "hold", "score", "yahtzee", "bonus",
                   "tile", "meld", "rkdraw", "joker", "rkround",
                   "place", "bury", "spotsbust", "scored"):
            self.assertIn(fx + ":", js)
        sounds = os.path.join(ROOT, "assets/tv/sounds")
        for name in ("roll1", "roll2", "hold", "score",
                     "yahtzee", "bonus", "tile1", "tile2",
                     "meld", "rkdraw", "joker", "rkround",
                     "place1", "place2", "bury", "spotsbust",
                     "scored"):
            self.assertTrue(os.path.isfile(
                os.path.join(sounds, name + ".mp3")), name)
        credits = open(os.path.join(sounds, "CREDITS.md")).read()
        for needle in ("dice-shake", "dice-throw", "chip-lay",
                       "jingles_STEEL02", "CC0"):
            self.assertIn(needle, credits)

    def test_tv_modern_skeuomorphism_wiring(self):
        # Albert 2026-12-24: TV app carries the same modern
        # skeuomorphism as the Mini App — Flip 7 gradient
        # poster/sticker/gloss-pill language on the shell and
        # Flip 7 board, per-game themes (Yahtzee felt/paper)
        # untouched inside the generic iframe.
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        for needle in (
                "linear-gradient(160deg,#4c1d95 0%,#7c3aed 30%,"
                "#db2777 68%,#f97316 100%)",
                "--deep:#1e1b4b",
                ".seat{background:linear-gradient(180deg,#fff,#eef2ff)",
                "box-shadow:0 0 0 4px #a3e635",
                ".pile .fcard.stayed-card{transform:rotate(90deg)}",
                "#hitbtn{color:#fff",
                "body.tv-generic{background:",
                "#312e81 42%,#0f172a 100%)"):
            self.assertIn(needle, html)
        # Same palette as the Mini App theme it mirrors.
        app = open(os.path.join(
            ROOT, "assets/shared/flip7.html")).read()
        self.assertIn("body.f7-skeuo", app)
        self.assertIn("#4c1d95 0%,#7c3aed 30%,#db2777 68%,"
                      "#f97316 100%", app)
        # Yahtzee keeps its own theme in the TV iframe: the
        # loader adds the scope class regardless of Telegram.
        yz = open(os.path.join(
            ROOT, "assets/yahtzee/scripts/yahtzee.js")).read()
        self.assertIn("classList.add('yz-skeuo')", yz)
        self.assertIn("body.yz-skeuo", app)


    def test_animation_zoom_wiring(self):
        # Albert 2026-12-24: "During animations the screen
        # becomes small and then it zooms back in".  The skeuo
        # layer's .fcard{position:relative} overrode
        # .fxflight{position:fixed} (same specificity, later),
        # so fly clones became flex items of the TV column and
        # stole board height; the fit measure also used
        # scrollHeight/rects, which animation transforms
        # inflate.  Guard all three.
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        self.assertIn(".fcard.fxflight{position:fixed", html)
        js = open(os.path.join(
            ROOT, "assets/tv/scripts/tv.js")).read()
        self.assertIn("clone.style.position = 'fixed'", js)
        self.assertIn("contentH = inner.offsetHeight", js)
        self.assertNotIn("contentH = inner.scrollHeight", js)
        self.assertIn("el.offsetWidth", js)

    def test_wake_lock_wiring(self):
        # Albert 2026-12-24: "Prevent tv from going to sleep?"
        # Screen Wake Lock on the TV view (+ wide picker),
        # never on phones; re-acquire on visibility return and
        # system release; release when leaving the TV view;
        # ☀️/🌙 indicator in header and picker.
        html = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        for needle in ('id="wakebtn"', 'id="wakebtn-landing"',
                       'class="wakebtn hidden"', "tv.js?v=15"):
            self.assertIn(needle, html)
        js = open(os.path.join(
            ROOT, "assets/tv/scripts/tv.js")).read()
        for needle in ("navigator.wakeLock.request('screen')",
                       "function tvWakeEligible()",
                       "if (TV.tvMode) return true;",
                       "(min-width:1000px)",
                       "function tvWakeAcquire()",
                       "function tvWakeRelease()",
                       "addEventListener('release'",
                       "addEventListener('visibilitychange'",
                       "addEventListener('pagehide', tvWakeRelease)",
                       "addEventListener('pageshow'",
                       "tvWakeRelease();  // leaving TV view",
                       "tvWakeInit();",
                       "Screen stays awake",
                       "Tap to keep screen awake",
                       "Wake lock not supported"):
            self.assertIn(needle, js)

    def test_mobile_chrome_visual_viewport_wiring(self):
        # Albert 2026-12-24: mobile Chrome bottom actions
        # covered by the dynamic toolbar — phone column and
        # fixed bars must size/lift by the visual viewport.
        tv = open(os.path.join(ROOT, "assets/tv/tv.html")).read()
        self.assertIn("viewport-fit=cover", tv)
        self.assertIn("height:var(--vvh,100dvh)", tv)
        # body{min-height:100vh} (large viewport) must not
        # override --vvh: that left buttons half covered.
        self.assertIn("min-height:0;position:fixed", tv)
        self.assertIn("top:var(--vvtop,0px)", tv)
        js = open(os.path.join(
            ROOT, "assets/tv/scripts/tv.js")).read()
        self.assertIn("visualViewport", js)
        self.assertIn("'--vvh'", js)
        self.assertIn("'--vvtop'", js)
        self.assertIn("requestAnimationFrame(tvViewportLoop)", js)
        app = open(os.path.join(
            ROOT, "assets/shared/flip7.html")).read()
        self.assertIn("viewport-fit=cover", app)
        self.assertIn("bottom:var(--vvgap,0px)", app)
        self.assertIn("'--vvgap'", app)


class LobbyExpiryTests(unittest.TestCase):
    """Albert: TV lobbies auto-delete after 30 min inactivity.
    Activity = create/join/successful move; polls don't count.
    In-progress games are kept; finished rooms expire too."""

    T0 = 1_000_000.0

    def _lobby(self, state=None, game="flip7"):
        state = {} if state is None else state
        code, err = bot.tv_create(state, game, now=self.T0)
        self.assertIsNone(err)
        return state, code

    def test_lobby_kept_at_29min_deleted_at_31min(self):
        state, code = self._lobby()
        self.assertIsNotNone(
            bot.tv_board(state, code, now=self.T0 + 29 * 60))
        self.assertIsNone(
            bot.tv_board(state, code, now=self.T0 + 31 * 60))
        self.assertNotIn(code, state["tv"])

    def test_poll_does_not_reset_timer(self):
        state, code = self._lobby()
        for m in (10, 20, 29):
            self.assertIsNotNone(
                bot.tv_board(state, code, now=self.T0 + m * 60))
        self.assertIsNone(
            bot.tv_board(state, code, now=self.T0 + 31 * 60))

    def test_join_resets_timer(self):
        state, code = self._lobby()
        resp, err = bot.tv_join(state, code, "Ada",
                                now=self.T0 + 29 * 60)
        self.assertIsNone(err)
        self.assertIsNotNone(
            bot.tv_board(state, code, now=self.T0 + 58 * 60))
        self.assertIsNone(
            bot.tv_board(state, code, now=self.T0 + 60 * 60))

    def test_expired_code_join_and_move_clean_error(self):
        state, code = self._lobby()
        resp, err = bot.tv_join(state, code, "Ada",
                                now=self.T0 + 31 * 60)
        self.assertIsNone(resp)
        self.assertEqual(err, "room not found")
        events, err = bot.tv_move(state, code, "tok", "start",
                                  now=self.T0 + 31 * 60)
        self.assertEqual(err, "room not found")

    def test_in_progress_kept_finished_expires(self):
        state, code = self._lobby()
        joins = [bot.tv_join(state, code, n, now=self.T0)[0]
                 for n in ("Ada", "Bob", "Cid")]
        _, err = bot.tv_move(state, code, joins[0]["token"],
                             "start", now=self.T0)
        self.assertIsNone(err)
        # Mid-game, idle way past 30 min: kept.
        self.assertIsNotNone(
            bot.tv_board(state, code, now=self.T0 + 5 * 3600))
        # Finished + 31 min idle since last activity: deleted.
        g = state["tv"][code]["flip7"]
        g["phase"] = "game_end"
        state["tv"][code]["active"] = self.T0
        self.assertIsNone(
            bot.tv_board(state, code, now=self.T0 + 31 * 60))

    def test_generic_game_lobby_expires(self):
        state, code = self._lobby(game="azul")
        self.assertIsNone(
            bot.tv_board(state, code, now=self.T0 + 31 * 60))

    def test_legacy_room_without_active_uses_created(self):
        state, code = self._lobby()
        del state["tv"][code]["active"]  # pre-feature persisted room
        self.assertIsNone(
            bot.tv_board(state, code, now=self.T0 + 31 * 60))

    def test_create_sweeps_stale_lobbies(self):
        state, code = self._lobby()
        bot.tv_create(state, "flip7", now=self.T0 + 31 * 60)
        self.assertNotIn(code, state["tv"])
        self.assertEqual(len(state["tv"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
