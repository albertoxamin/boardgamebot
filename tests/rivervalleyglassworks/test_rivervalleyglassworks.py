import os
import random
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import bot
import game_registry as GR
import rivervalleyglassworks as RV


def make_game(players=2, seed=7):
    g = RV.new_game(77, 1, "Alice")
    for i in range(2, players + 1):
        g["players"].append(RV.new_player(i, f"P{i}"))
    err = RV.start_game(g, random.Random(seed))
    assert err is None, err
    return g


def autoplay(players, seed):
    g = make_game(players, seed)
    rng = random.Random(seed)
    steps = 0
    while g["phase"] != "game_end":
        steps += 1
        assert steps < 50000, (players, seed, g["phase"])
        pnd = g["pending"]
        assert pnd is not None, (players, seed, g["phase"])
        opts = [o for o in RV.pending_options(g) if o["enabled"]]
        assert opts, (players, seed, pnd)
        err = RV.apply_action(g, pnd["player"], opts[0]["id"], rng)
        assert err is None, (players, seed, pnd, opts[0], err)
    return g


def _fill_column(p, col, color, height):
    p["glassworks"][col]["color"] = color
    p["glassworks"][col]["gems"] = [{"color": color, "shape": "circle"}] * height


class SetupTests(unittest.TestCase):
    def test_start_player_counts(self):
        for n in (2, 3, 4, 5):
            g = make_game(n)
            self.assertEqual(g["phase"], "pending")
            self.assertEqual(len(g["players"]), n)
            self.assertEqual(len(g["river"]), RV.RIVER_LEN)
            self.assertEqual(sorted(t["shape"] for t in g["river"]), sorted(RV.SHAPES))
            self.assertEqual(len(g["lake"]), RV.LAKE_SIZE)
            self.assertEqual([len(p["satchel"]) for p in g["players"]], [RV.SATCHEL_START] * n)
            total = len(g["bag"]) + len(g["lake"]) + sum(
                len(t["gems"]) for t in g["river"]) + sum(
                len(p["satchel"]) for p in g["players"])
            expected = sum(RV.PIECE_COUNTS.values())
            if n < 5:
                expected -= RV.PIECE_COUNTS["black"]
            self.assertEqual(total, expected)

    def test_start_errors(self):
        g = RV.new_game(1, 1, "A")
        g["players"] = [RV.new_player(1, "A")]
        self.assertIn("at least", RV.start_game(g))
        g["players"] = [RV.new_player(i, f"P{i}") for i in range(1, 7)]
        self.assertIn("Too many", RV.start_game(g))

    def test_black_only_with_five_players(self):
        g = make_game(4, 1)
        colors = {pc["color"] for pc in g["bag"]}
        self.assertNotIn("black", colors)
        self.assertIn("black", set(RV.COLORS))


class ScoringTests(unittest.TestCase):
    def test_rows_columns_overflow(self):
        p = RV.new_player(1, "A")
        for col in range(5):
            _fill_column(p, col, RV.COLORS[col], 5)
        _fill_column(p, 5, RV.COLORS[5], 2)
        p["overflow"] = [{"color": "white", "shape": "circle"}] * 2
        detail = RV._score_player(p)
        self.assertEqual(detail["rows"], 16 + 16 + 11 + 11 + 11)
        self.assertEqual(detail["columns"], 5 * 1 + 5 * 2)
        self.assertEqual(detail["overflow"], -6)
        self.assertEqual(detail["total"], 65 + 15 - 6)

    def test_column_tie_goes_leftmost(self):
        p = RV.new_player(1, "A")
        _fill_column(p, 0, "white", 3)
        _fill_column(p, 1, "purple", 3)
        _fill_column(p, 2, "cobalt", 1)
        detail = RV._score_player(p)
        self.assertEqual(detail["columns"], 3 * 1 + 3 * 2)


class RiverTests(unittest.TestCase):
    def test_slide_moves_taken_tile_to_start_and_refills_from_next(self):
        g = make_game(2, 3)
        g["bag"] = [{"color": "white", "shape": "circle"}] * 20
        original = [t["shape"] for t in g["river"]]
        stones_next = g["river"][0]["stones"]
        RV._slide_and_refill(g, 2)
        self.assertEqual(g["river"][0]["shape"], original[2])
        self.assertEqual(g["river"][0]["gems"][0]["color"], "white")
        self.assertEqual(len(g["river"][0]["gems"]), stones_next)
        self.assertEqual([t["shape"] for t in g["river"][1:]], [original[0], original[1]] + original[3:])


class ActionTests(unittest.TestCase):
    def _set_turn(self, g, pi=0):
        g["phase"] = "pending"
        g["turn_order"] = list(range(len(g["players"])))
        g["turn_index"] = pi
        g["pending"] = {"kind": "turn", "player": pi}

    def test_single_glass_must_match_tile_shape(self):
        g = make_game(2, 1)
        self._set_turn(g)
        g["players"][0]["satchel"] = [{"color": "white", "shape": "circle"}]
        self.assertIsNone(RV.apply_action(g, 0, "place"))
        self.assertIsNone(RV.apply_action(g, 0, "g0"))
        self.assertIsNone(RV.apply_action(g, 0, "one"))
        bad = next(i for i, t in enumerate(g["river"]) if t["shape"] != "circle")
        self.assertIn("matching-shape", RV.apply_action(g, 0, f"p{bad}"))
        good = next(i for i, t in enumerate(g["river"]) if t["shape"] == "circle")
        self.assertIsNone(RV.apply_action(g, 0, f"p{good}"))

    def test_two_same_shape_is_wild_on_any_tile(self):
        g = make_game(2, 1)
        self._set_turn(g)
        g["players"][0]["satchel"] = [
            {"color": "white", "shape": "circle"},
            {"color": "purple", "shape": "circle"},
        ]
        self.assertIsNone(RV.apply_action(g, 0, "place"))
        self.assertIsNone(RV.apply_action(g, 0, "g0"))
        self.assertIsNone(RV.apply_action(g, 0, "g1"))
        opts = RV.pending_options(g)
        tiles = [o["id"] for o in opts if o["id"].startswith("p")]
        self.assertEqual(len(tiles), RV.RIVER_LEN)
        target = next(i for i, t in enumerate(g["river"]) if t["shape"] != "circle")
        self.assertIsNone(RV.apply_action(g, 0, f"p{target}"))
        adj = target - 1 if target > 0 else target + 1
        self.assertIsNone(RV.apply_action(g, 0, f"t{adj}"))

    def test_gather_requires_adjacent_tile(self):
        g = make_game(2, 1)
        self._set_turn(g)
        g["players"][0]["satchel"] = [{"color": "white", "shape": "circle"}]
        RV.apply_action(g, 0, "place")
        RV.apply_action(g, 0, "g0")
        RV.apply_action(g, 0, "one")
        tile = next(i for i, t in enumerate(g["river"]) if t["shape"] == "circle")
        RV.apply_action(g, 0, f"p{tile}")
        far = (tile + 2) % RV.RIVER_LEN
        if abs(far - tile) != 1:
            self.assertIn("adjacent", RV.apply_action(g, 0, f"t{far}"))

    def test_draw_fills_satchel_and_overflows(self):
        g = make_game(2, 1)
        self._set_turn(g)
        p = g["players"][0]
        p["satchel"] = [{"color": "white", "shape": "circle"}] * 4
        p["overflow"] = []
        before_lake = len(g["lake"])
        self.assertIsNone(RV.apply_action(g, 0, "draw"))
        self.assertEqual(len(p["satchel"]), RV.SATCHEL_MAX)
        self.assertEqual(len(p["overflow"]), 4 - (RV.SATCHEL_MAX - 4))
        self.assertEqual(len(g["lake"]), before_lake)

    def test_trigger_refills_satchels_to_three(self):
        g = make_game(3, 1)
        p = g["players"][0]
        for _ in range(RV.TRIGGER_POINTS):
            p["glassworks"][0]["gems"].append({"color": "white", "shape": "circle"})
        p["glassworks"][0]["color"] = "white"
        for q in g["players"]:
            q["satchel"] = []
        RV._check_trigger(g, 0)
        self.assertTrue(g["triggered"])
        self.assertEqual(g["trigger_round"], g["round"])
        for q in g["players"]:
            self.assertGreaterEqual(len(q["satchel"]), RV.SATCHEL_START)

    def test_one_final_round_after_trigger(self):
        g = make_game(2, 1)
        g["bag"] = [{"color": "white", "shape": "circle"}] * 30
        g["triggered"] = True
        g["trigger_round"] = 1
        g["round"] = 2
        g["turn_index"] = len(g["turn_order"]) - 1
        g["pending"] = {"kind": "turn", "player": g["turn_order"][0]}
        RV._next_turn(g)
        self.assertEqual(g["phase"], "game_end")
        self.assertTrue(g["scores"])


class AutoplayTests(unittest.TestCase):
    def test_games_finish_for_all_player_counts(self):
        for players in (2, 3, 4, 5):
            for seed in range(6):
                g = autoplay(players, seed)
                self.assertEqual(g["phase"], "game_end")
                self.assertEqual(len(g["scores"]), players)


class WiringTests(unittest.TestCase):
    def test_registry_and_bot_wiring(self):
        spec = GR.GAMES_BY_KEY["rivervalleyglassworks"]
        self.assertEqual(spec.command, "/rvg")
        self.assertEqual(spec.join_command, "/rvg_join")
        self.assertEqual((spec.min_players, spec.max_players), (2, 5))
        self.assertEqual(spec.callback_prefix, "rv")
        self.assertEqual(spec.web_module, "rivervalleyglassworks")
        self.assertIn("rivervalleyglassworks.js", spec.static_assets)
        self.assertIs(bot.RENDERERS["rivervalleyglassworks"], bot.rvg_render)
        self.assertIs(bot.RULES_BY_KEY["rivervalleyglassworks"], bot.RVG_RULES)
        self.assertIn("rivervalleyglassworks", bot.NPC_PLAYERS)
        self.assertIn("rivervalleyglassworks", bot.PLAYER_MAKERS)
        self.assertIn("rivervalleyglassworks", bot.GAME_MAKERS)
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.assertTrue(os.path.isfile(os.path.join(
            root, "assets", "rivervalleyglassworks", "scripts", "rivervalleyglassworks.js")))
        self.assertTrue(os.path.isfile(os.path.join(
            root, "assets", "rivervalleyglassworks", "rulebook.pdf")))

    def test_panel_and_script_present(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        html = open(os.path.join(root, "assets", "shared", "flip7.html"), encoding="utf-8").read()
        self.assertIn('id="rivervalleyglassworks"', html)
        self.assertIn('id="rvRematch"', html)
        self.assertIn("/assets/rivervalleyglassworks/scripts/rivervalleyglassworks.js", html)
        router = open(os.path.join(root, "assets", "shared", "scripts", "flip7.js"), encoding="utf-8").read()
        self.assertIn("rivervalleyglassworks", router)
        self.assertIn("startsWith('rvg')", router)

    def test_board_json_and_api_actions(self):
        state = {"rivervalleyglassworks": {}}
        self.assertEqual(bot.rvg_api_move(state, 55, 2, {"action": "act"})[1],
                         "no River Valley Glassworks game in that chat")
        g = bot.RV.new_game(55, 1, "A")
        state["rivervalleyglassworks"]["55"] = g
        with patch.object(bot, "send_board", return_value={"ok": False}):
            ev, err = bot.rvg_api_move(state, 55, 2, {"action": "join"})
            self.assertIsNone(err)
            self.assertEqual(len(g["players"]), 2)
            ev, err = bot.rvg_api_move(state, 55, 1, {"action": "start"})
            self.assertIsNone(err)
        board = bot.rvg_board_json(g, 1)
        self.assertTrue(board["can_act"])
        self.assertTrue(board["pending_options"])
        choice = next(o["id"] for o in board["pending_options"] if o["enabled"])
        with patch.object(bot, "send_board", return_value={"ok": False}):
            ev, err = bot.rvg_api_move(state, 55, 1, {"action": "act", "choice": choice})
        self.assertIsNone(err)

    def test_board_keyboard_has_web_app_link(self):
        # FB-0226: lobby / in-play / game-end boards all carry the Mini
        # App link, like every other game.
        g = bot.RV.new_game(-100, 1, "A")
        g["chat_type"] = "supergroup"
        with patch.object(bot, "WEB_URL", "https://example.test/flip7.html"):
            flat = [b for row in bot.rvg_keyboard(g) for b in row]
            self.assertTrue(any(b.get("url", "").startswith(
                "https://t.me/flip7groupbot?startapp=rvg-100") for b in flat), flat)
            self.assertTrue(any(b.get("callback_data") == "rv:join:-100" for b in flat))
            self.assertTrue(any(b.get("callback_data") == "rv:start:-100" for b in flat))
            bot.add_npc("rivervalleyglassworks", g)
            self.assertIsNone(bot.RV.start_game(g))
            flat = [b for row in bot.rvg_keyboard(g) for b in row]
            self.assertTrue(any("startapp=rvg-100" in b.get("url", "") for b in flat), flat)
            g["phase"] = "game_end"
            flat = [b for row in bot.rvg_keyboard(g) for b in row]
            self.assertTrue(any("startapp=rvg-100" in b.get("url", "") for b in flat), flat)
            self.assertTrue(any(b.get("callback_data") == "rv:rematch:-100" for b in flat))

    def test_render_posts_board_in_chat_not_dm(self):
        g = bot.RV.new_game(-100, 1, "A")
        g["chat_type"] = "supergroup"
        g["board_message_id"] = 41
        with patch.object(bot, "WEB_URL", "https://example.test/flip7.html"), \
                patch.object(bot, "send_board",
                             return_value={"ok": True, "result": {"message_id": 42}}) as sb, \
                patch.object(bot, "send") as send, \
                patch.object(bot, "api", return_value={"ok": True}) as api:
            bot.rvg_render(g, ["🫙 River Valley Glassworks game created by A!"])
        self.assertEqual(sb.call_args[0][1], "rivervalleyglassworks")
        self.assertIn("River Valley Glassworks lobby", sb.call_args[0][2])
        send.assert_not_called()
        self.assertEqual(g["board_message_id"], 42)
        api.assert_called_once_with("deleteMessage", chat_id=-100, message_id=41)

    def test_npc_plays_by_itself(self):
        # FB-0230: the NPC must play on its own.
        for n in (2, 5):
            for seed in range(6):
                g = RV.new_game(1, -1, "NPC")
                g["players"][0]["npc"] = True
                for i in range(1, n):
                    pl = RV.new_player(-1 - i, f"NPC{i}")
                    pl["npc"] = True
                    g["players"].append(pl)
                self.assertIsNone(RV.start_game(g, random.Random(seed)))
                RV.autoplay_npcs(g, [], random.Random(seed))
                self.assertEqual(g["phase"], "game_end", (n, seed))

    def test_npc_replay_frames_on_step(self):
        # Replay ticks: on_step fires before the first NPC action and
        # after each place-&-gather sub-step, so the Mini App can tick
        # through the glass landing piece by piece; no frame at all
        # when a human is to act.
        import copy
        g = RV.new_game(1, 1, "Human")
        pl = RV.new_player(-2, "NPC")
        pl["npc"] = True
        g["players"].append(pl)
        self.assertIsNone(RV.start_game(g, random.Random(0)))
        frames = []
        # Human to act: autoplay is a no-op, no opening frame.
        g["turn_order"] = [0, 1]
        g["turn_index"] = 0
        g["pending"] = {"kind": "turn", "player": 0}
        RV.autoplay_npcs(g, [], rng=random.Random(0),
                         on_step=lambda gg: frames.append(copy.deepcopy(gg)))
        self.assertEqual(frames, [])
        g["turn_order"] = [1, 0]
        g["turn_index"] = 0
        g["pending"] = {"kind": "turn", "player": 1}
        RV.autoplay_npcs(g, [], rng=random.Random(0),
                         on_step=lambda gg: frames.append(copy.deepcopy(gg)))
        self.assertEqual([f["pending"]["kind"] for f in frames],
                         ["turn", "pick_gem", "pick_second",
                          "pick_place", "pick_take", "turn"])
        # Opening frame: NPC to act; last frame is the final state,
        # back with the human.
        self.assertEqual(frames[0]["pending"]["player"], 1)
        self.assertEqual(frames[-1], g)
        self.assertEqual(frames[-1]["pending"]["player"], 0)
        # Frames are snapshots: later mutation does not rewrite them.
        g["river"][0]["gems"].append({"color": "white", "shape": "circle"})
        self.assertNotEqual(frames[0]["river"][0]["gems"],
                            g["river"][0]["gems"])

    def test_no_flicker_sig_guard_and_rulebook(self):
        # FB-0228: poll re-render guard. FB-0231: rulebook in assets
        # (the generic rulebook button links assets/<game>/rulebook.pdf).
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        js = open(os.path.join(root, "assets", "rivervalleyglassworks",
                               "scripts", "rivervalleyglassworks.js"),
                  encoding="utf-8").read()
        self.assertIn("RVG_.sig", js)
        self.assertIn("sig === RVG_.sig", js)
        rb = os.path.join(root, "assets", "rivervalleyglassworks", "rulebook.pdf")
        self.assertTrue(os.path.getsize(rb) > 1000000)

    def test_miniapp_uses_bga_board_and_tile_art(self):
        # FB-0239: like the BGA table in Annalisa's photo — each player
        # gets their real board art (board0-4.jpg from
        # sources/rivervalleyglassworks/bga/img) with glass in the
        # printed cells, hand above the board, river flowing into the
        # lake. Art must be referenced literally in CSS: web_assets
        # only serves literally-referenced files, so the old inline
        # tile<N>.png URLs 404'd.
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        html = open(os.path.join(root, "assets", "shared", "flip7.html"),
                    encoding="utf-8").read()
        js = open(os.path.join(root, "assets", "rivervalleyglassworks",
                               "scripts", "rivervalleyglassworks.js"),
                  encoding="utf-8").read()
        import web_assets
        for i in range(5):
            self.assertIn(f".rv-board{i}{{background-image:url("
                          f"/assets/rivervalleyglassworks/board{i}.jpg)}}", html)
            self.assertTrue(web_assets.resolve(
                f"/assets/rivervalleyglassworks/board{i}.jpg"))
        for i in range(6):
            self.assertIn(f".rv-tile{i}{{background-image:url("
                          f"/assets/rivervalleyglassworks/tile{i}.png)}}", html)
            self.assertTrue(web_assets.resolve(
                f"/assets/rivervalleyglassworks/tile{i}.png"))
        self.assertIn("rv-board${bi}", js)
        self.assertIn("RVG_BOARD_CY", js)
        self.assertIn("rv-water", js)
        # FB-0242: .hvboard/.cbboard display:flex must not override
        # .hidden (the Harvest strip showed on the RVG page).
        self.assertIn(".hvboard.hidden,.cbboard.hidden,.knboard.hidden,.aaboard.hidden{display:none}", html)
        # FB-0243: glass centred on the printed indents (measured
        # centres), not the BGA section offsets that sat too high.
        self.assertIn("RVG_BOARD_CY = [35.8, 34.8, 34.5, 34.0, 36.0]", js)
        self.assertNotIn("RVG_BOARD_TOP", js)
        self.assertIn("rivervalleyglassworks.js?v=12", html)
        # FB-0262: first-player marker next to the name.
        self.assertIn('rv-firstplayer', js)
        self.assertIn('first-player.png', js)
        self.assertGreaterEqual(bot.WEB_VER, 200)
        # FB-0246: glass centred on the river tiles (not low), bigger,
        # hover-zoom, and river/lake/hand taps play the turn.
        self.assertIn(".rv-gems{position:absolute;left:7%;right:7%;"
                      "top:50%;transform:translateY(-50%)", html)
        self.assertNotIn("bottom:14%", html)
        self.assertIn(".rv-gems .rv-gem{width:23%;height:auto;"
                      "aspect-ratio:1}", html)
        self.assertIn(".rv-gems .rv-gem:hover", html)
        self.assertIn("transform:scale(1.9)", html)
        self.assertIn("data-rv-act", js)
        self.assertIn("acts[i] = 'place'", js)
        self.assertIn('data-rv-act="draw', js)
        self.assertIn("acts[i] = 't' + i", js)

    def test_lobby_how_to_play_button(self):
        # FB-0240: lobby message (and Mini App lobby) link the tutorial.
        g = bot.RV.new_game(-1004393094474, 1, "Alice")
        flat = [b for row in bot.rvg_keyboard(g) for b in row]
        howto = [b for b in flat if b.get("text") == "🎥 How to play"]
        self.assertEqual(len(howto), 1)
        self.assertEqual(howto[0].get("url"), bot.RVG_HOW_TO_PLAY_URL)
        self.assertIn("youtube.com/watch?v=Te14hvoJ0JQ", howto[0]["url"])
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        js = open(os.path.join(root, "assets", "rivervalleyglassworks",
                               "scripts", "rivervalleyglassworks.js"),
                  encoding="utf-8").read()
        html = open(os.path.join(root, "assets", "shared", "flip7.html"),
                    encoding="utf-8").read()
        self.assertIn("RVG_HOW_TO_PLAY_URL", js)
        self.assertIn("youtube.com/watch?v=Te14hvoJ0JQ", js)
        self.assertIn('id="rvHowTo"', html)

    def test_npc_lobby_and_npc_turn_control(self):
        state = {"rivervalleyglassworks": {}}
        g = bot.RV.new_game(56, 1, "A")
        state["rivervalleyglassworks"]["56"] = g
        with patch.object(bot, "send_board", return_value={"ok": False}):
            ev, err = bot.rvg_api_move(state, 56, 1, {"action": "npc"})
            self.assertIsNone(err)
            self.assertEqual(len(g["players"]), 2)
            self.assertTrue(g["players"][1]["npc"])
            ev, err = bot.rvg_api_move(state, 56, 1, {"action": "start"})
            self.assertIsNone(err)
        g["turn_order"] = [1, 0]
        g["turn_index"] = 0
        g["pending"] = {"kind": "turn", "player": 1}
        # FB-0230: polling the board unsticks the NPC turn — it plays
        # by itself and hands over to the human.
        with patch.object(bot, "send_board", return_value={"ok": False}):
            board = bot.rvg_board_json(g, 1)
        self.assertTrue(board["players"][1]["npc"])
        self.assertEqual(g["pending"]["player"], 0)
        self.assertTrue(board["can_act"])


if __name__ == "__main__":
    unittest.main()
