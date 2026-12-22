import os
import random
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import bot
import game_registry as GR
import harvest as H


def finish_setup(g, seed=7):
    """FB-0276: keep the first dealt character + farmhouse each."""
    rng = random.Random(seed)
    while g["phase"] == "setup":
        pi = g["pending"]["player"]
        err = H.apply_action(g, pi, H.pending_options(g)[0]["id"], rng)
        assert err is None, err
    return g


def make_game(players=2, seed=7):
    g = H.new_game(77, 1, "Alice")
    for i in range(2, players + 1):
        g["players"].append(H.new_player(i, f"P{i}"))
    ev = []
    err = H.start_game(g, random.Random(seed))
    assert err is None, err
    finish_setup(g, seed)
    return g, ev


def autoplay(players, seed):
    g, _ = make_game(players, seed)
    rng = random.Random(seed)
    steps = 0
    while g["phase"] != "game_end":
        steps += 1
        assert steps < 20000, (players, seed, g["phase"])
        if g["phase"] == "sunrise":
            pi = g["turn_order"][g["turn_index"]]
            opts = H.sunrise_options(g, pi)
            assert opts, (players, seed, "no sunrise")
            err = H.pick_sunrise(g, pi, 0, rng)
        elif g["phase"] == "placement":
            pi = g["turn_order"][g["turn_index"]]
            opts = H.available_spaces(g, pi)
            assert opts, (players, seed, "no spaces")
            err = H.place_wheelbarrow(g, pi, opts[0]["id"], rng)
        elif g["phase"] == "pending":
            pnd = g["pending"]
            opts = [o for o in H.pending_options(g) if o["enabled"]]
            assert opts, (players, seed, pnd)
            err = H.apply_action(g, pnd["player"], opts[0]["id"], rng)
        else:
            raise AssertionError((players, seed, g["phase"]))
        assert err is None, (players, seed, g["phase"], err)
    return g


class SetupTests(unittest.TestCase):
    def test_start_player_counts(self):
        for n in (1, 2, 3, 4):
            g, _ = make_game(n)
            self.assertEqual(g["phase"], "sunrise")
            self.assertEqual(len(g["players"]), n)
            self.assertEqual(len(g["market_row"]), 2)
            self.assertEqual(len(g["sunrise_display"]), max(2, n + 1))
            # 3 wheelbarrows each, 4 for Jaime the Bunny (FB-0236).
            self.assertEqual([p["wheelbarrows_left"] for p in g["players"]],
                             [H._wheelbarrows(p) for p in g["players"]])
        g = H.new_game(1, 1, "A")
        g["players"] = []
        self.assertEqual(H.start_game(g), "Need at least 1 player.")
        g["players"] = [H.new_player(i, f"P{i}") for i in range(1, 6)]
        self.assertEqual(H.start_game(g), "Too many players.")

    def test_sunrise_pick_swaps_tiles_and_applies_bonus(self):
        g, _ = make_game(2, 1)
        pi = g["turn_order"][g["turn_index"]]
        before = g["players"][pi]["sunrise"]
        chosen = g["sunrise_display"][0]
        coins = g["players"][pi]["coins"]
        # Bucket farmhouse (auto) + non-Rose character: no pending.
        g["players"][pi]["farmhouse"] = 2
        g["players"][pi]["character"] = 1
        self.assertIsNone(H.pick_sunrise(g, pi, 0))
        self.assertEqual(g["players"][pi]["sunrise"], chosen)
        self.assertEqual(g["sunrise_display"][0], before)
        bonus = chosen["ability"].get("coins", 0)
        self.assertEqual(g["players"][pi]["coins"], coins + bonus)
        self.assertEqual(H.pick_sunrise(g, pi, 0), "Not your turn.")


class ActionTests(unittest.TestCase):
    def test_each_player_uses_a_space_once_per_round(self):
        g, _ = make_game(2, 3)
        p = g["players"][0]
        g["phase"] = "placement"
        g["turn_order"] = [0, 1]
        g["turn_index"] = 0
        self.assertTrue(H._space_open(g, "market_1", 0))
        self.assertIn("market_1", [o["id"] for o in H.available_spaces(g, 0)])
        g["occupancy"] = {"market_1": [0]}
        self.assertFalse(H._space_open(g, "market_1", 0))
        self.assertTrue(H._space_open(g, "market_1", 1))
        self.assertNotIn("market_1", [o["id"] for o in H.available_spaces(g, 0)])

    def test_fields_three_cost_scales_with_round(self):
        g, _ = make_game(1, 2)
        g["phase"] = "placement"
        g["turn_order"] = [0]
        g["turn_index"] = 0
        g["round"] = 3
        g["players"][0]["coins"] = 2
        self.assertNotIn("fields_3", [o["id"] for o in H.available_spaces(g, 0)])
        g["players"][0]["coins"] = 3
        self.assertIn("fields_3", [o["id"] for o in H.available_spaces(g, 0)])
        self.assertIsNone(H.place_wheelbarrow(g, 0, "fields_3"))
        self.assertEqual(g["players"][0]["coins"], 0)
        self.assertEqual(g["pending"]["kind"], "fields")

    def test_fields_three_creates_three_actions(self):
        g, _ = make_game(1, 4)
        p = g["players"][0]
        g["phase"] = "placement"
        g["turn_order"] = [0]
        g["turn_index"] = 0
        g["round"] = 1
        p["coins"] = 5
        self.assertIsNone(H.place_wheelbarrow(g, 0, "fields_3"))
        self.assertEqual(g["pending"]["actions_left"], 3)
        self.assertIsNone(H.apply_action(g, 0, "done"))
        self.assertLessEqual(p["wheelbarrows_left"], 3)

    def test_buildings_and_unharvested_crops_score(self):
        p = H.new_player(1, "A")
        p["buildings"] = [dict(H.BUILDINGS[0])]
        p["board"][0][0] = H._crop_tile("wheat")
        p["board"][0][1] = H._crop_tile("pumpkin")
        p["board"][0][2] = H._crop_tile("blueberry_bush", blueberry=True)
        p["coins"] = 4
        p["vp_tokens"] = 2
        base = 6 + 1 + 1 + 3 + 2 + 2
        self.assertEqual(H._score_player(p), base)


class AutoplayTests(unittest.TestCase):
    def test_games_finish_for_all_player_counts(self):
        for players in (1, 2, 3, 4):
            for seed in range(8):
                g = autoplay(players, seed)
                self.assertEqual(g["phase"], "game_end")
                self.assertTrue(g["scores"])
                self.assertEqual(len(g["scores"]), players)



class GairyTests(unittest.TestCase):
    """FB-0271/FB-0272: Mayor Gairy solo automa (solo rulebook in
    assets/harvest/solo-rulebook.pdf)."""

    def test_solo_game_gets_gairy_multiplayer_does_not(self):
        g, _ = make_game(1, 3)
        self.assertIsNotNone(g["gairy"])
        self.assertEqual(g["gairy"]["wheelbarrows_left"], 6)
        self.assertEqual(len(g["gairy"]["deck"]), 8)
        # His sunrise tile is his own: not in the display, not the
        # player's, and the player cannot pick it.
        self.assertNotIn(g["gairy"]["sunrise"]["id"],
                         [t["id"] for t in g["sunrise_display"]])
        self.assertNotEqual(g["gairy"]["sunrise"]["id"],
                            g["players"][0]["sunrise"]["id"])
        for n in (2, 3, 4):
            g, _ = make_game(n, 3)
            self.assertIsNone(g["gairy"])

    def test_gairy_tiles_block_by_arrow(self):
        g, _ = make_game(1, 3)
        g["occupancy"] = {}
        by_id = {t["id"]: t for t in H.GAIRY_TILES}
        self.assertEqual(H._gairy_target(g, by_id["g_fields_up"]),
                         "fields_3")
        self.assertEqual(H._gairy_target(g, by_id["g_fields_down"]),
                         "fields_1")
        self.assertEqual(H._gairy_target(g, by_id["g_market_left"]),
                         "market_1")
        self.assertEqual(H._gairy_target(g, by_id["g_market_right"]),
                         "market_2")
        self.assertEqual(H._gairy_target(g, by_id["g_workshop_up"]),
                         "workshop")
        # Highest open space: with the top store space taken, the
        # next one down is blocked.
        g["occupancy"] = {"gs_seed": [0]}
        self.assertEqual(H._gairy_target(g, by_id["g_store_up1"]),
                         "gs_water")
        # A full section has no target (replacement tile is drawn).
        g["occupancy"] = {"workshop": ["gairy"]}
        self.assertIsNone(H._gairy_target(g, by_id["g_workshop_down"]))

    def test_blocked_space_closed_trading_always_open(self):
        g, _ = make_game(1, 3)
        g["phase"] = "placement"
        g["turn_order"] = [0]
        g["turn_index"] = 0
        g["occupancy"] = {"fields_3": ["gairy"], "trading": [0]}
        self.assertFalse(H._space_open(g, "fields_3", 0))
        self.assertNotIn("fields_3",
                         [o["id"] for o in H.available_spaces(g, 0)])
        # Always-open: even after using it, Jaime's extra wheelbarrow
        # (or a fully blocked board) can still go to the Trading Post.
        self.assertTrue(H._space_open(g, "trading", 0))
        self.assertIn("trading",
                      [o["id"] for o in H.available_spaces(g, 0)])

    def test_gairy_turn_blocks_two_and_workshop_reveals(self):
        g, _ = make_game(1, 3)
        g["occupancy"] = {}
        by_id = {t["id"]: dict(t) for t in H.GAIRY_TILES}
        # Deck pops from the end: workshop first, then fields.
        g["gairy"]["deck"] = [by_id["g_fields_up"],
                              by_id["g_workshop_up"]]
        g["gairy"]["revealed"] = []
        before = [b["id"] for b in g["workshop"][:4]]
        H._gairy_turn(g, random.Random(1))
        self.assertEqual(g["gairy"]["blocked"],
                         ["workshop", "fields_3"])
        self.assertEqual(g["gairy"]["wheelbarrows_left"], 4)
        self.assertEqual(g["occupancy"]["workshop"], ["gairy"])
        # Workshop visit revealed a new building into the display.
        self.assertNotEqual([b["id"] for b in g["workshop"][:4]], before)

    def _solo_gairy_game(self):
        """Deterministic solo game at sunrise: Gairy's tile (2) is
        lower than the 9 the player will pick, so he blocks first;
        his deck pops Workshop, Fields, Market, General Store."""
        g, _ = make_game(1, 11)
        g["players"][0]["character"] = 1
        g["players"][0]["farmhouse"] = 3  # +2 coins, no pending
        g["players"][0]["sunrise"] = dict(H.SUNRISE_TILES[6])   # 7
        g["sunrise_display"] = [dict(H.SUNRISE_TILES[8]),       # 9
                                dict(H.SUNRISE_TILES[9])]       # 10
        g["gairy"]["sunrise"] = dict(H.SUNRISE_TILES[1])        # 2
        by_id = {t["id"]: dict(t) for t in H.GAIRY_TILES}
        g["gairy"]["deck"] = [by_id["g_fields_down"],
                              by_id["g_market_left"],
                              by_id["g_store_up1"],
                              by_id["g_market_right"],
                              by_id["g_fields_up"],
                              by_id["g_workshop_up"]]
        g["gairy"]["revealed"] = []
        g["gairy"]["blocked"] = []
        g["occupancy"] = {}
        g["events"] = ["solo"]
        return g

    def test_gairy_replay_frames_opening_then_each_block(self):
        # Replay ticks: Gairy resolves inside the human's move, so
        # the move response ticks opening -> block -> workshop
        # reveal -> block (sunrise pick), then opening -> block ->
        # block (placement). Last frame == game; frames are
        # snapshots, not views.
        import copy
        g = self._solo_gairy_game()
        state = {"harvest": {"99": g}}
        g["chat_id"] = 99
        with patch.object(bot, "send_board",
                          return_value={"ok": False}):
            replay = []
            ev, err = bot.harvest_api_move(
                state, 99, 1, {"action": "pick_sunrise", "index": 0},
                replay=replay)
            self.assertIsNone(err)
            self.assertEqual(
                [f["gairy"]["blocked"] for f in replay],
                [[], ["workshop"], ["workshop"],
                 ["workshop", "fields_3"]])
            self.assertEqual(
                [[t["id"] for t in f["gairy"]["revealed"]]
                 for f in replay],
                [[], ["g_workshop_up"], ["g_workshop_up"],
                 ["g_workshop_up", "g_fields_up"]])
            # The workshop building reveal is its own frame: the
            # display changes only between frames 1 and 2.
            ws = [[b["id"] for b in f["workshop"]] for f in replay]
            self.assertEqual(ws[0], ws[1])
            self.assertNotEqual(ws[1], ws[2])
            self.assertEqual(ws[2], ws[3])
            self.assertTrue(all(f["phase"] == "placement"
                                for f in replay))
            board = bot._harvest_board_json(g, 1)
            self.assertEqual(replay[-1], board)
            resp = bot._attach_replay({"game": board},
                                      list(replay), board)
            self.assertEqual(len(resp["npc_replay"]), 4)
            # Snapshot isolation: later play cannot reach back.
            frozen = copy.deepcopy(replay)
            replay2 = []
            ev, err = bot.harvest_api_move(
                state, 99, 1,
                {"action": "place", "space_id": "gs_fert"},
                replay=replay2)
            self.assertIsNone(err)
            self.assertEqual(replay, frozen)
            self.assertEqual(
                [f["gairy"]["blocked"] for f in replay2],
                [["workshop", "fields_3"],
                 ["workshop", "fields_3", "market_2"],
                 ["workshop", "fields_3", "market_2", "gs_seed"]])
            # Opening frame already shows the player's wheelbarrow.
            self.assertEqual(replay2[0]["occupancy"]["gs_fert"], [0])
            self.assertEqual(replay2[-1],
                             bot._harvest_board_json(g, 1))
        # Client: shared stepper, Gairy named in the replay banner.
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        js = open(os.path.join(
            root, "assets/harvest/scripts/harvest.js")).read()
        self.assertIn("window.NPC_REPLAY.play", js)
        self.assertIn("r.npc_replay.length > 2", js)
        self.assertIn("HV_REPLAY_MAX_MS = 5600", js)
        self.assertIn("maxTotalMs: HV_REPLAY_MAX_MS", js)
        self.assertIn("'🐮 Mayor Gairy'", js)
        self.assertIn("is blocking action spaces", js)
        self.assertIn("HV_.replaying", js)

    def test_gairy_replay_frames_pending_and_round_end(self):
        # A pending choice that completes the placement (buy-seed
        # pass) ticks Gairy the same way; when his blocks end the
        # round, the sunset state is appended as the final frame
        # so the blocks are seen before they clear.
        g = self._solo_gairy_game()
        state = {"harvest": {"99": g}}
        g["chat_id"] = 99
        g["phase"] = "placement"
        g["turn_order"] = [0]
        g["turn_index"] = 0
        g["players"][0]["wheelbarrows_left"] = 2
        g["players"][0]["coins"] = 5
        with patch.object(bot, "send_board",
                          return_value={"ok": False}):
            replay = []
            ev, err = bot.harvest_api_move(
                state, 99, 1, {"action": "place",
                               "space_id": "gs_seed"}, replay=replay)
            self.assertIsNone(err)
            self.assertEqual(replay, [])  # pending: Gairy not yet
            self.assertEqual(g["pending"]["kind"], "buy_seed")
            ev, err = bot.harvest_api_move(
                state, 99, 1, {"action": "act", "choice": "pass"},
                replay=replay)
            self.assertIsNone(err)
            self.assertEqual(
                [f["gairy"]["blocked"] for f in replay],
                [[], ["workshop"], ["workshop"],
                 ["workshop", "fields_3"]])
            # Last wheelbarrow: Gairy blocks, then sunset clears
            # him and round 2 sunrise opens in the appended frame.
            self.assertEqual(g["players"][0]["wheelbarrows_left"], 1)
            replay = []
            ev, err = bot.harvest_api_move(
                state, 99, 1, {"action": "place",
                               "space_id": "gs_water"}, replay=replay)
            self.assertIsNone(err)
            self.assertEqual(g["phase"], "sunrise")
            self.assertEqual(g["round"], 2)
            board = bot._harvest_board_json(g, 1)
            resp = bot._attach_replay({"game": board}, replay, board)
            frames = resp["npc_replay"]
            self.assertEqual(frames[-1], board)
            self.assertEqual(frames[-1]["gairy"]["blocked"], [])
            # General Store up: gs_seed/gs_water hold the player's
            # wheelbarrows, so he blocks gs_fert instead.
            self.assertEqual(
                frames[-2]["gairy"]["blocked"],
                ["workshop", "fields_3", "market_2", "gs_fert"])
            self.assertGreater(len(frames), 2)

    def test_gairy_replay_outcome_unchanged(self):
        # A full scripted solo game ends byte-identical with and
        # without on_step frames; no move produces a strobe of
        # replacement-draw frames.
        import copy
        import json

        def play(with_frames):
            g = H.new_game(5, 1, "A")
            self.assertIsNone(H.start_game(g, random.Random(3)))
            rng = random.Random(3)
            frames = []
            snap = (lambda gg: frames.append(copy.deepcopy(gg))
                    ) if with_frames else None
            steps = 0
            while g["phase"] != "game_end" and steps < 500:
                steps += 1
                before = len(frames)
                if g["phase"] == "sunrise":
                    pi = g["turn_order"][g["turn_index"]]
                    err = H.pick_sunrise(g, pi, 0, rng, on_step=snap)
                elif g["phase"] == "placement":
                    opts = H.available_spaces(g, 0)
                    err = H.place_wheelbarrow(
                        g, 0, opts[0]["id"], rng, on_step=snap)
                else:
                    opts = [o for o in H.pending_options(g)
                            if o["enabled"]]
                    err = H.apply_action(
                        g, g["pending"]["player"], opts[0]["id"],
                        rng, on_step=snap)
                self.assertIsNone(err, (g["phase"], err))
                self.assertLessEqual(len(frames) - before, 5)
            self.assertEqual(g["phase"], "game_end")
            return g, frames

        with_g, frames = play(True)
        without_g, no_frames = play(False)
        self.assertGreater(len(frames), 20)
        self.assertEqual(no_frames, [])
        self.assertEqual(json.dumps(with_g, sort_keys=True),
                         json.dumps(without_g, sort_keys=True))

    def test_solo_round_interleaves_and_resets(self):
        # A full solo game finishes with Gairy blocking each round,
        # and his state is exposed for the Mini App.
        for seed in range(6):
            g = autoplay(1, seed)
            self.assertEqual(g["phase"], "game_end")
            self.assertTrue(any("Mayor Gairy" in e
                                for e in g["events"]))
            state = H.state_for_player(g, 0)
            self.assertIsNotNone(state["gairy"])
            self.assertIn("blocked", state["gairy"])
            self.assertIn("Mayor Gairy", H.render_text(g))
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        self.assertTrue(os.path.exists(os.path.join(
            root, "assets/harvest/solo-rulebook.pdf")))
        js = open(os.path.join(
            root, "assets/harvest/scripts/harvest.js")).read()
        self.assertIn("hvGairyPanel", js)
        self.assertIn("Mayor Gairy", js)
        self.assertIn("hv-wbgairy", js)
        html = open(os.path.join(
            root, "assets/shared/flip7.html")).read()
        self.assertIn(".hv-gairy{", html)
        self.assertIn("harvest.js?v=22", html)

class WiringTests(unittest.TestCase):
    def test_registry_and_bot_wiring(self):
        spec = GR.GAMES_BY_KEY["harvest"]
        self.assertEqual(spec.command, "/harvest")
        self.assertEqual((spec.min_players, spec.max_players), (1, 4))
        self.assertEqual(spec.callback_prefix, "hv")
        self.assertEqual(spec.web_module, "harvest")
        self.assertIn("harvest.js", spec.static_assets)
        self.assertIs(bot.RENDERERS["harvest"], bot.harvest_render)
        self.assertIs(bot.RULES_BY_KEY["harvest"], bot.HARVEST_RULES)
        self.assertEqual(bot.PLAYER_MAKERS["harvest"](5, "E"), bot.HV.new_player(5, "E"))
        self.assertIn("harvest", bot.NPC_PLAYERS)
        self.assertTrue(os.path.isfile(os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            "assets", "harvest", "scripts", "harvest.js")))

    def test_board_json_and_api_actions(self):
        state = {"harvest": {}}
        self.assertEqual(bot.harvest_api_move(state, 55, 2, {"action": "create"})[1],
                         "no Harvest game in that chat")
        g = bot.HV.new_game(55, 1, "A")
        state["harvest"]["55"] = g
        with patch.object(bot, "send_board", return_value={"ok": False}):
            ev, err = bot.harvest_api_move(state, 55, 2, {"action": "join"})
            self.assertIsNone(err)
            self.assertEqual(len(g["players"]), 2)
            ev, err = bot.harvest_api_move(state, 55, 1, {"action": "start"})
            self.assertIsNone(err)
            # FB-0276: setup draft first, via the same act route.
            self.assertEqual(g["phase"], "setup")
            while g["phase"] == "setup":
                pi = g["pending"]["player"]
                choice = H.pending_options(g)[0]["id"]
                ev, err = bot.harvest_api_move(
                    state, 55, g["players"][pi]["user_id"],
                    {"action": "act", "choice": choice})
                self.assertIsNone(err)
            self.assertEqual(g["phase"], "sunrise")
        board = bot.harvest_board_json(g, 1)
        self.assertIn("sunrise_options", board)
        pi = g["turn_order"][g["turn_index"]]
        if pi != 0:
            board = bot.harvest_board_json(g, 2)
        self.assertTrue(board["can_act"])
        idx = board["sunrise_options"][0]["index"]
        with patch.object(bot, "send_board", return_value={"ok": False}):
            ev, err = bot.harvest_api_move(state, 55, g["players"][pi]["user_id"],
                                           {"action": "pick_sunrise", "index": idx})
        self.assertIsNone(err)
        self.assertIn(g["phase"], ("sunrise", "placement", "pending"))

    def test_board_keyboard_has_web_app_link(self):
        # FB-0227: lobby / in-play / game-end boards all carry the Mini
        # App link, like every other game.
        g = bot.HV.new_game(-100, 1, "A")
        g["chat_type"] = "supergroup"
        with patch.object(bot, "WEB_URL", "https://example.test/flip7.html"):
            kb = bot.harvest_keyboard(g)
            flat = [b for row in kb for b in row]
            self.assertTrue(any(b.get("url", "").startswith(
                "https://t.me/flip7groupbot?startapp=harvest-100") for b in flat), flat)
            self.assertTrue(any(b.get("callback_data") == "hv:join:-100" for b in flat))
            self.assertTrue(any(b.get("callback_data") == "hv:start:-100" for b in flat))
            bot.add_npc("harvest", g)
            self.assertIsNone(bot.HV.start_game(g))
            flat = [b for row in bot.harvest_keyboard(g) for b in row]
            self.assertTrue(any("startapp=harvest-100" in b.get("url", "") for b in flat), flat)
            g["phase"] = "game_end"
            flat = [b for row in bot.harvest_keyboard(g) for b in row]
            self.assertTrue(any("startapp=harvest-100" in b.get("url", "") for b in flat), flat)
            self.assertTrue(any(b.get("callback_data") == "hv:rematch:-100" for b in flat))

    def test_render_posts_board_in_chat_not_dm(self):
        g = bot.HV.new_game(-100, 1, "A")
        g["chat_type"] = "supergroup"
        g["board_message_id"] = 41
        with patch.object(bot, "WEB_URL", "https://example.test/flip7.html"), \
                patch.object(bot, "send_board",
                             return_value={"ok": True, "result": {"message_id": 42}}) as sb, \
                patch.object(bot, "send") as send, \
                patch.object(bot, "api", return_value={"ok": True}) as api:
            bot.harvest_render(g, ["🌾 Harvest game created by A!"])
        self.assertEqual(sb.call_args[0][1], "harvest")
        self.assertIn("Harvest lobby", sb.call_args[0][2])
        send.assert_not_called()
        self.assertEqual(g["board_message_id"], 42)
        api.assert_called_once_with("deleteMessage", chat_id=-100, message_id=41)

    def test_npc_plays_by_itself(self):
        # FB-0230: the NPC must play on its own, not wait for a human
        # to control it.
        for n in (1, 2, 4):
            for seed in range(6):
                g = H.new_game(1, -1, "NPC")
                g["players"][0]["npc"] = True
                for i in range(1, n):
                    pl = H.new_player(-1 - i, f"NPC{i}")
                    pl["npc"] = True
                    g["players"].append(pl)
                self.assertIsNone(H.start_game(g, random.Random(seed)))
                H.autoplay_npcs(g, [], random.Random(seed))
                self.assertEqual(g["phase"], "game_end", (n, seed))

    def test_npc_replay_frames_sunrise_steps(self):
        # Replay ticks: opening NPC-to-move frame, then one frame per
        # NPC step (setup choices, sunrise pick) until the human must
        # act; no frames at all when a human is to act.
        import copy
        g = H.new_game(1, 1, "Alice")
        npc = H.new_player(2, "NPC")
        npc["npc"] = True
        g["players"].append(npc)
        self.assertIsNone(H.start_game(g, random.Random(7)))
        # Setup order is seat order: human first, so no frames yet.
        frames = []
        H.autoplay_npcs(g, [], random.Random(7),
                        on_step=lambda gg: frames.append(copy.deepcopy(gg)))
        self.assertEqual(frames, [])
        # Human makes both setup choices; the NPC's setup + sunrise
        # steps then tick through in one autoplay run.
        rng = random.Random(7)
        while g["phase"] == "setup" and g["pending"]["player"] == 0:
            choice = H.pending_options(g)[0]["id"]
            self.assertIsNone(H.apply_action(g, 0, choice, rng))
        H.autoplay_npcs(g, [], rng,
                        on_step=lambda gg: frames.append(copy.deepcopy(gg)))
        self.assertGreaterEqual(len(frames), 3)
        # First frame: NPC to act, nothing done yet.
        self.assertEqual(frames[0]["phase"], "setup")
        self.assertEqual(frames[0]["pending"]["player"], 1)
        self.assertTrue(frames[0]["players"][1]["npc"])
        self.assertFalse(frames[0]["players"][1].get("character"))
        # A later frame shows the NPC's character chosen, and the
        # sunrise pick lands before the human is to act.
        self.assertTrue(any(f["players"][1].get("character")
                            for f in frames[1:]))
        self.assertEqual(frames[-1], g,
                         "last frame must equal the final state")
        cur = H.current_player(g)
        self.assertIsNotNone(cur)
        self.assertFalse(cur.get("npc"))
        # Snapshots: later mutation does not reach back into frames.
        g["players"][1]["coins"] = 999
        self.assertNotEqual(frames[-1]["players"][1]["coins"], 999)
        self.assertNotEqual(frames[0]["players"][1]["coins"], 999)

    def test_npc_lobby_and_npc_turn_control(self):
        state = {"harvest": {}}
        g = bot.HV.new_game(56, 1, "A")
        state["harvest"]["56"] = g
        with patch.object(bot, "send_board", return_value={"ok": False}):
            ev, err = bot.harvest_api_move(state, 56, 1, {"action": "npc"})
            self.assertIsNone(err)
            self.assertEqual(len(g["players"]), 2)
            self.assertTrue(g["players"][1]["npc"])
            ev, err = bot.harvest_api_move(state, 56, 1, {"action": "start"})
            self.assertIsNone(err)
            while g["phase"] == "setup":
                pi = g["pending"]["player"]
                choice = H.pending_options(g)[0]["id"]
                ev, err = bot.harvest_api_move(
                    state, 56, g["players"][pi]["user_id"],
                    {"action": "act", "choice": choice})
                self.assertIsNone(err)
        g["phase"] = "sunrise"
        g["turn_order"] = [1, 0]
        g["turn_index"] = 0
        # FB-0230: polling the board unsticks the NPC turn — it picks
        # its sunrise tile by itself and hands over to the human.
        with patch.object(bot, "send_board", return_value={"ok": False}):
            board = bot.harvest_board_json(g, 1)
        self.assertTrue(board["players"][1]["npc"])
        self.assertEqual(g["turn_order"][g["turn_index"]], 0)
        self.assertTrue(board["can_act"])


    def test_characters_dealt_and_abilities(self):
        # FB-0233..FB-0236: character cards dealt distinct, shown in
        # board JSON, abilities applied.
        g, _ = make_game(2, 3)
        chars = [p["character"] for p in g["players"]]
        self.assertEqual(len(set(chars)), 2)
        self.assertTrue(all(c in H.CHARACTERS for c in chars))
        st = H.state_for_player(g, 0)
        self.assertEqual(st["players"][0]["character"], chars[0])
        self.assertIn("name", st["players"][0]["character_info"])
        # FB-0250: ability description written under the tile.
        self.assertTrue(st["players"][0]["character_info"]["text"])
        # FB-0252: old workshop/market tiles without art get it by id.
        g["workshop"] = [{"id": "b_berry", "name": "Berry Barn",
                          "cost": 5, "vp": 5}]
        g["market_row"] = [{"id": "m7", "label": "+3 coins"}]
        st = H.state_for_player(g, 0)
        self.assertEqual(st["workshop"][0]["art"], 7)
        self.assertEqual(st["market_row"][0]["art"], 2)
        self.assertEqual(st["players"][0]["max_fertilizer"], 9)
        self.assertIn("wheelbarrows_total", st["players"][0])
        # FB-0255: farmhouse tiles dealt distinct.
        fhs = [p["farmhouse"] for p in g["players"]]
        self.assertEqual(len(set(fhs)), 2)
        self.assertTrue(all(1 <= f <= 8 for f in fhs))
        self.assertEqual(st["players"][0]["farmhouse"], fhs[0])
        # FB-0261: building may not overlap building/forest/crop.
        bp = {"board": [[{"kind": "empty"}] * 4 for _ in range(4)]}
        self.assertTrue(H._can_build_at(bp, 0, 0))
        for kind in ("building", "forest", "crop"):
            bp["board"][1][1] = {"kind": kind}
            self.assertFalse(H._can_build_at(bp, 0, 0), kind)
            bp["board"][1][1] = {"kind": "empty"}
        # FB-0255: farmhouse sunrise effects (from the icons).
        fp = {"farmhouse": 3, "coins": 0, "fertilizer": 0, "water": 0,
              "bucket_cap": 3, "seeds": {"wheat": 1, "strawberry": 0,
              "blueberry_bush": 0, "pumpkin": 0},
              "board": [[{"kind": "forest"}] + [{"kind": "empty"}] * 3
                        for _ in range(4)], "forests_cleared": 0}
        H._apply_farmhouse(g, fp)
        self.assertEqual(fp["coins"], 2)
        fp["farmhouse"] = 1
        H._apply_farmhouse(g, fp)
        self.assertEqual(fp["board"][0][0]["kind"], "empty")
        fp["farmhouse"] = 6
        # FB-0267: gain a wheat seed first, then choose a seed to
        # upgrade (pending), so strawberry is not upgraded yet.
        self.assertEqual(H._apply_farmhouse(g, fp), "fh_upgrade")
        self.assertEqual(fp["seeds"]["wheat"], 2)
        self.assertEqual(fp["seeds"]["strawberry"], 0)
        # FB-0269: forest die faces — fertilizer x2, coin x2,
        # strawberry x1, wheat x1.
        self.assertEqual(H.FOREST_DIE.count({"fertilizer": 1}), 2)
        self.assertEqual(H.FOREST_DIE.count({"coins": 1}), 2)
        self.assertEqual(H.FOREST_DIE.count({"seed": "strawberry"}), 1)
        self.assertEqual(H.FOREST_DIE.count({"seed": "wheat"}), 1)
        # FB-0268: 6x6 board, forest tiles occupy a full 2x2
        # footprint and wheat cannot overlap them or the house.
        nb = H._new_board()
        self.assertEqual((len(nb), len(nb[0])), (6, 6))
        np_ = {"board": nb}
        # FB-0276: 6 face-down building (forest) tiles cover the
        # right-hand 4x6; only the brown 2x4 fields + house remain.
        self.assertEqual(H._board_summary(np_)["forest"], 6)
        self.assertEqual(H.START_FORESTS,
                         [(0, 2), (0, 4), (2, 2), (2, 4), (4, 2), (4, 4)])
        self.assertFalse(H._can_plant_at(np_, "wheat", 0, 4))  # forest
        self.assertFalse(H._can_plant_at(np_, "wheat", 0, 2))  # forest
        self.assertFalse(H._can_plant_at(np_, "wheat", 3, 0))  # house
        self.assertTrue(H._can_plant_at(np_, "wheat", 0, 0))
        self.assertTrue(H._can_plant_at(np_, "wheat", 0, 1))
        self.assertFalse(H._can_plant_at(np_, "wheat", 3, 5))  # forest
        H._clear_forest_at(np_, 1, 5)
        self.assertTrue(all(nb[r][c]["kind"] == "empty"
                            for r in (0, 1) for c in (4, 5)))
        self.assertEqual(H._board_summary(np_)["forest"], 5)
        # FB-0267: choice farmhouse tiles become pendings.
        for fh, kind in ((4, "fh_build"), (7, "fh_choice"), (8, "fh_field")):
            fp["farmhouse"] = fh
            self.assertEqual(H._apply_farmhouse(g, fp), kind)
        # FB-0265: wheat occupies 3 vertical x 1 horizontal squares,
        # counted once; it cannot be planted where it does not fit.
        wp = {"name": "Ada", "board": [[{"kind": "empty"}] * 4 for _ in range(4)],
              "coins": 0, "fertilizer": 0, "vp_tokens": 0, "buildings": []}
        self.assertTrue(H._can_plant_at(wp, "wheat", 0, 0))
        self.assertTrue(H._can_plant_at(wp, "wheat", 1, 3))
        self.assertFalse(H._can_plant_at(wp, "wheat", 2, 0))
        wp["board"][1][0] = {"kind": "forest"}
        self.assertFalse(H._can_plant_at(wp, "wheat", 0, 0))
        wp["board"][1][0] = {"kind": "empty"}
        H._place_crop(wp, "wheat", 0, 1)
        self.assertEqual([wp["board"][r][1]["kind"] for r in range(4)],
                         ["crop", "crop", "crop", "empty"])
        self.assertEqual(H._count_crop_tiles(wp, "wheat"), 1)
        self.assertEqual(H._board_summary(wp)["wheat"], 1)
        H._do_harvest(g, wp)
        self.assertEqual(wp["vp_tokens"], 1)
        self.assertEqual(wp["fertilizer"], 1)
        self.assertTrue(all(c["kind"] == "empty"
                            for row in wp["board"] for c in row))
        # FB-0270: blueberry bush occupies 1 vertical x 2 horizontal
        # squares, cannot overlap another tile, and stays on the
        # board (both squares) after its berries are harvested.
        bp = H.new_player(9, "Bea")
        self.assertTrue(H._can_plant_at(bp, "blueberry_bush", 0, 0))
        self.assertFalse(H._can_plant_at(bp, "blueberry_bush", 0, 5))
        self.assertFalse(H._can_plant_at(bp, "blueberry_bush", 0, 3))
        H._place_crop(bp, "blueberry_bush", 0, 0)
        self.assertEqual(bp["board"][0][1]["crop"], "blueberry_bush")
        self.assertFalse(H._can_plant_at(bp, "strawberry", 0, 1))
        self.assertEqual(H._count_crop_tiles(bp, "blueberry_bush"), 1)
        bp["board"][0][0]["has_blueberry"] = True
        H._do_harvest(g, bp)
        self.assertEqual(bp["board"][0][0]["kind"], "crop")
        self.assertEqual(bp["board"][0][1]["kind"], "crop")
        self.assertFalse(bp["board"][0][0]["has_blueberry"])
        # Pumpkin is the 2x2 crop (BGA shape 40-43).
        self.assertFalse(H._can_plant_at(bp, "pumpkin", 0, 0))
        self.assertTrue(H._can_plant_at(bp, "pumpkin", 2, 0))
        # Penny plants for 1 fewer fertilizer; Floyd builds free;
        # River pays coin costs with fertilizer/water; Jaime has an
        # extra wheelbarrow; Leland's bucket starts at 6.
        penny = {"character": 8}
        self.assertEqual(H._plant_fert(penny, "wheat"), 0)
        self.assertEqual(H._plant_fert(penny, "pumpkin"), 2)
        self.assertEqual(H._building_cost({"character": 2}, {"cost": 5}), 0)
        river = {"character": 6, "coins": 1, "fertilizer": 2, "water": 1}
        self.assertTrue(H._pay_coins(river, 3))
        self.assertEqual((river["coins"], river["fertilizer"]), (0, 0))
        self.assertEqual(H._wheelbarrows({"character": 7}), 4)

    def test_rose_sunrise_action_resumes_sunrise(self):
        g = H.new_game(1, 1, "A")
        g["players"].append(H.new_player(2, "B"))
        self.assertIsNone(H.start_game(g, random.Random(5)))
        finish_setup(g, 5)
        # Force Rose onto whoever picks first.
        first = g["turn_order"][0]
        g["players"][first]["character"] = 5
        g["players"][first]["farmhouse"] = 3  # coins, not bucket
        self.assertIsNone(H.pick_sunrise(g, first, 0, random.Random(5)))
        self.assertEqual(g["phase"], "pending")
        self.assertEqual(g["pending"]["kind"], "rose")
        self.assertIsNone(H.apply_action(g, first, "rose:bucket",
                                         random.Random(5)))
        self.assertEqual(g["players"][first]["bucket_cap"], 4)
        self.assertEqual(g["phase"], "sunrise")
        self.assertEqual(g["turn_index"], 1)

    def test_miniapp_shows_personal_boards_and_characters(self):
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        js = open(os.path.join(
            root, "assets/harvest/scripts/harvest.js")).read()
        html = open(os.path.join(root, "assets/shared/flip7.html")).read()
        # FB-0234 root cause: hvFarm emitted only hv-farmN, missing the
        # base hv-farm class that carries the player-board layout.
        self.assertIn("'hv-farm hv-farm'", js)
        self.assertIn('hv-charability', js)
        self.assertIn('.hv-charability{', html)
        # FB-0251: forest = first buildings.jpg tile (art 0).
        self.assertIn('hv-forestart', js)
        self.assertIn('hvSheetPos(0, 10, 4)', js)
        self.assertIn('.hv-forestart{', html)
        # FB-0252: wheelbarrow markers, 3x4 workshop grid, art
        # fallback by id, building art spanning 2x2 on the farm.
        self.assertIn('hvWheelbarrows', js)
        self.assertIn('HV_BLD_ART', js)
        self.assertIn('hv-bldfarm', js)
        self.assertIn('grid-template-columns:repeat(4,1fr)', html)
        self.assertIn('grid-template-rows:repeat(3,1fr)', html)
        self.assertIn('.hv-wb{', html)
        # FB-0253: BGA-style player summary.
        self.assertIn('hv-charmini', js)
        self.assertIn('wheelbarrows_total', js)
        self.assertIn('.hv-charmini{', html)
        # FB-0254: forest tile spans 2x2 like a building.
        self.assertIn('.hv-forestart{position:absolute;width:203%', html)
        # FB-0255/0256: farmhouse tile on farm board; summary icon
        # from chars.jpg second row.
        self.assertIn('hv-farmhouse', js)
        self.assertIn('.hv-farmhouse{', html)
        self.assertIn('background-size:3000% 625%', html)
        # FB-0257/FB-0258: tappable action spaces on the board.
        self.assertIn('hvSpaceTargets', js)
        self.assertIn('data-hv-space', js)
        self.assertIn('.hv-spacetarget{', html)
        # FB-0259/0260: coloured wheelbarrows, hover-zoom card.
        self.assertIn('hv-worker1', js)
        self.assertIn('.hv-worker4{', html)
        self.assertIn('.hv-char:hover{transform:scale(1.9)', html)
        # FB-0265: wheat tile 3x1 with the icons.png wheat symbol.
        self.assertIn('hv-wheattile', js)
        self.assertIn('.hv-wheattile{', html)
        self.assertIn("hvCharCard", js)
        self.assertIn("harvest-chars.jpg", html)
        # FB-0238: tiles must sit exactly on the printed plots (BGA
        # cell geometry), not in a padded 4x4 grid floating over them.
        self.assertIn("16.1972 + c * 11.3099", js)
        self.assertIn("8.7179 + r * 13.7265", js)
        self.assertIn(".hv-plot{position:absolute;width:10.9859%;"
                      "height:13.3333%", html)
        self.assertNotIn("padding:16% 10% 8% 12%", html)
        self.assertIn("harvest.js?v=22", html)
        readme = open(os.path.join(root, "README.md")).read()
        self.assertIn("River Valley Glassworks (1-5 players)", readme)
        self.assertIn("boardgame/407297/river-valley-glassworks", readme)

    def test_setup_draft_and_track_markers(self):
        # FB-0276: no character in the lobby; at the start each
        # player is dealt 2 character cards + 2 farmhouse tiles
        # (all distinct), chooses 1 of each, the others return to
        # the box, then round 1 sunrise begins. 6 forest tiles lie
        # face-down on every farm board.
        seen = set()
        for seed in range(20):
            g = H.new_game(1, 1, "A", random.Random(seed))
            self.assertIsNone(g["players"][0]["character"])
            for i in (2, 3, 4):
                g["players"].append(H.new_player(i, f"P{i}"))
            self.assertIsNone(H.start_game(g, random.Random(seed)))
            self.assertEqual(g["phase"], "setup")
            dealt_c = [c for p in g["players"]
                       for c in p["character_choices"]]
            dealt_f = [f for p in g["players"]
                       for f in p["farmhouse_choices"]]
            self.assertEqual(sorted(dealt_c), list(range(1, 9)))
            self.assertEqual(sorted(dealt_f), list(range(1, 9)))
            seen.add(tuple(g["players"][0]["character_choices"]))
            # Choices are private in board JSON.
            st = H.state_for_player(g, 0)
            self.assertEqual(len(st["players"][0]["character_choices"]), 2)
            self.assertEqual(st["players"][1]["character_choices"], [])
            self.assertEqual(st["current"], 0)
            # Choose the SECOND dealt card/tile each time.
            rng = random.Random(seed)
            while g["phase"] == "setup":
                pi = g["pending"]["player"]
                opts = H.pending_options(g)
                self.assertEqual(len(opts), 2)
                self.assertIsNone(
                    H.apply_action(g, pi, opts[1]["id"], rng))
            self.assertEqual(g["phase"], "sunrise")
            chars = [p["character"] for p in g["players"]]
            fhs = [p["farmhouse"] for p in g["players"]]
            self.assertEqual(len(set(chars)), 4)
            self.assertEqual(len(set(fhs)), 4)
            for p in g["players"]:
                self.assertEqual(p["character_choices"], [])
                self.assertEqual(p["farmhouse_choices"], [])
                self.assertEqual(H._board_summary(p)["forest"], 6)
        self.assertGreater(len(seen), 4)
        # An undealt choice is rejected; NPCs choose by themselves.
        g = H.new_game(1, 1, "A")
        g["players"][0]["npc"] = True
        g["players"].append(H.new_player(2, "B"))
        self.assertIsNone(H.start_game(g, random.Random(1)))
        dealt = list(g["players"][0]["character_choices"])
        undealt = next(c for c in H.CHARACTERS if c not in dealt)
        self.assertIn("not dealt", H.apply_action(
            g, 0, f"setup:char:{undealt}"))
        H.autoplay_npcs(g, [])
        # NPC chose by itself; now the human's setup turn.
        self.assertEqual(g["phase"], "setup")
        self.assertEqual(g["pending"]["player"], 1)
        self.assertIn(g["players"][0]["character"], dealt)
        self.assertIsNotNone(g["players"][0]["farmhouse"])
        # FB-0274/FB-0275: fertiliser/water/bucket markers on the
        # printed tracks (BGA data-val geometry), summary kept.
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        js = open(os.path.join(
            root, "assets/harvest/scripts/harvest.js")).read()
        html = open(os.path.join(root, "assets/shared/flip7.html")).read()
        self.assertIn("hv-trackfert", js)
        self.assertIn("hv-trackwater", js)
        self.assertIn("hv-trackbucket", js)
        self.assertIn("88.5 - Math.max(0, Math.min(10", js)
        self.assertIn("(p.bucket_cap || 3) + 1", js)
        self.assertNotIn("p.character || ((p.index", js)
        self.assertNotIn("p.character || ((i % 8)", js)
        self.assertIn(".hv-icon.hv-trackfert{left:2.25%", html)
        self.assertIn(".hv-icon.hv-trackwater{right:2.8%", html)
        self.assertIn(".hv-icon.hv-trackbucket{right:1.9%", html)

    def test_lobby_how_to_play_button(self):
        # FB-0241: lobby message (and Mini App lobby) link the tutorial.
        import bot
        g = bot.HV.new_game(-1004393094474, 1, "Alice")
        flat = [b for row in bot.harvest_keyboard(g) for b in row]
        howto = [b for b in flat if b.get("text") == "🎥 How to play"]
        self.assertEqual(len(howto), 1)
        self.assertEqual(howto[0].get("url"), bot.HV_HOW_TO_PLAY_URL)
        self.assertIn("youtu.be/ZIHu4NqatVs", howto[0]["url"])
        self.assertIn("&t=87", howto[0]["url"])
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        js = open(os.path.join(root, "assets/harvest/scripts/harvest.js")).read()
        html = open(os.path.join(root, "assets/shared/flip7.html")).read()
        self.assertIn("HV_HOW_TO_PLAY_URL", js)
        self.assertIn("youtu.be/ZIHu4NqatVs", js)
        self.assertIn('id="hvHowTo"', html)
        # FB-0245: second lobby button, official video.
        official = [b for b in flat
                    if b.get("text") == "🎥 How to play - OFFICIAL"]
        self.assertEqual(len(official), 1)
        self.assertEqual(official[0].get("url"),
                         "https://qrco.de/beRZMd")
        self.assertEqual(official[0].get("url"),
                         bot.HV_HOW_TO_PLAY_OFFICIAL_URL)
        self.assertIn("HV_HOW_TO_PLAY_OFFICIAL_URL", js)
        self.assertIn("qrco.de/beRZMd", js)
        self.assertIn('id="hvHowToOfficial"', html)
        self.assertIn("🎥 How to play - OFFICIAL", html)
        self.assertGreaterEqual(bot.WEB_VER, 200)
        # FB-0247: action choice = prompt + big tappable tile cards,
        # not bare text buttons. FB-0248: workshop building tiles on
        # the Workshop board section + readable cards, tappable to build.
        self.assertIn("hv-prompt", js)
        self.assertIn("tap a sunrise tile", js)
        self.assertIn("hv-sunchoice", js)
        self.assertIn("hvWorkshopTiles", js)
        self.assertIn("hv-wsoverlay", js)
        self.assertIn("available building tiles", js)
        self.assertIn("data-hv-act", js)
        self.assertIn(".hv-wsoverlay{position:absolute", html)
        self.assertIn(".hv-wstile{", html)
        self.assertIn(".hv-choice{", html)
        # FB-0249: real BGA tile sheets for workshop + market
        # (icons already from icons.png); names match printed tiles.
        self.assertIn("harvest-buildings.jpg", html)
        self.assertIn("harvest-marketTiles.jpg", html)
        self.assertIn("harvest-icons.png", html)
        self.assertIn("hvMarketTiles", js)
        self.assertIn("hvSheetPos", js)
        import harvest as HV
        self.assertTrue(all("art" in x for x in HV.BUILDINGS))
        self.assertTrue(all("art" in x for x in HV.MARKET_TILES))
        self.assertIn("Bakery", [x["name"] for x in HV.BUILDINGS])

    def test_sunbig_and_track_markers_not_overridden(self):
        # Same specificity-tie class as FB-0301, reverse order:
        # .hv-sunbig (118x52) came before the later .hv-sun (59x26),
        # so sunrise-choice / Mayor Gairy art rendered half size on
        # desktop; the .hv-track* percentage sizes came before the
        # later fixed-pixel .hv-fert/.hv-water/.hv-bucket icon rules,
        # so farm track markers were too wide on phone.  Compound
        # selectors outrank the later single-class rules; the phone
        # media rule is compound too so 92x40 still wins there.
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        html = open(os.path.join(root, "assets/shared/flip7.html")).read()
        self.assertIn(".hv-sun.hv-sunbig{height:52px;width:118px", html)
        self.assertIn(".hv-sun.hv-sunbig{height:40px;width:92px}", html)
        self.assertIn(".hv-icon.hv-trackfert{left:2.25%", html)
        self.assertIn(".hv-icon.hv-trackwater{right:2.8%", html)
        self.assertIn(".hv-icon.hv-trackbucket{right:1.9%", html)
        self.assertNotIn("\n.hv-sunbig{", html)
        self.assertNotIn("\n.hv-trackfert{", html)
        self.assertNotIn("\n.hv-trackwater{", html)
        self.assertNotIn("\n.hv-trackbucket{", html)


if __name__ == "__main__":
    unittest.main()
