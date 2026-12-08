import os
import random
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import bot
import game_registry as GR
import harvest as H


def make_game(players=2, seed=7):
    g = H.new_game(77, 1, "Alice")
    for i in range(2, players + 1):
        g["players"].append(H.new_player(i, f"P{i}"))
    ev = []
    err = H.start_game(g, random.Random(seed))
    assert err is None, err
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
            self.assertEqual([p["wheelbarrows_left"] for p in g["players"]], [3] * n)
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
        with patch.object(bot, "send", return_value={"ok": True}):
            ev, err = bot.harvest_api_move(state, 55, 2, {"action": "join"})
            self.assertIsNone(err)
            self.assertEqual(len(g["players"]), 2)
            ev, err = bot.harvest_api_move(state, 55, 1, {"action": "start"})
            self.assertIsNone(err)
        board = bot.harvest_board_json(g, 1)
        self.assertIn("sunrise_options", board)
        pi = g["turn_order"][g["turn_index"]]
        if pi != 0:
            board = bot.harvest_board_json(g, 2)
        self.assertTrue(board["can_act"])
        idx = board["sunrise_options"][0]["index"]
        with patch.object(bot, "send", return_value={"ok": True}):
            ev, err = bot.harvest_api_move(state, 55, g["players"][pi]["user_id"],
                                           {"action": "pick_sunrise", "index": idx})
        self.assertIsNone(err)
        self.assertIn(g["phase"], ("sunrise", "placement", "pending"))

    def test_npc_lobby_and_npc_turn_control(self):
        state = {"harvest": {}}
        g = bot.HV.new_game(56, 1, "A")
        state["harvest"]["56"] = g
        with patch.object(bot, "send", return_value={"ok": True}):
            ev, err = bot.harvest_api_move(state, 56, 1, {"action": "npc"})
            self.assertIsNone(err)
            self.assertEqual(len(g["players"]), 2)
            self.assertTrue(g["players"][1]["npc"])
            ev, err = bot.harvest_api_move(state, 56, 1, {"action": "start"})
            self.assertIsNone(err)
        g["phase"] = "sunrise"
        g["turn_order"] = [1, 0]
        g["turn_index"] = 0
        board = bot.harvest_board_json(g, 1)
        self.assertTrue(board["can_act"])
        self.assertTrue(board["players"][1]["npc"])
        with patch.object(bot, "send", return_value={"ok": True}):
            ev, err = bot.harvest_api_move(state, 56, 1,
                                           {"action": "pick_sunrise", "index": 0})
        self.assertIsNone(err)
        self.assertIn(g["phase"], ("sunrise", "placement", "pending"))


if __name__ == "__main__":
    unittest.main()
