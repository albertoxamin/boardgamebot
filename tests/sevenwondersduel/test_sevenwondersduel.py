"""7 Wonders Duel engine tests (FB-0336).

Run: python3 -m unittest discover -s tests/sevenwondersduel
"""
import json
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", ".."))
import sevenwondersduel as SW


def make_game(pantheon=False, agora=False, seed=7, npc=False):
    rng = random.Random(seed)
    g = SW.new_game(-100, 1, "Alice")
    g["players"].append(SW.new_player(2, "Bob"))
    g["options"] = {"pantheon": pantheon, "agora": agora}
    if npc:
        for p in g["players"]:
            p["npc"] = True
    err = SW.start_game(g, rng=rng)
    assert err is None, err
    return g, rng


def draft_all(g, rng):
    while g["step"] == "draft" or g["queue"]:
        idx = SW.actor_index(g)
        opts = SW.pending_options(g)
        assert opts, "no options during draft"
        err = SW.apply_action(g, idx, opts[0]["id"], rng=rng)
        assert err is None, err


class TestData(unittest.TestCase):
    def test_deck_sizes(self):
        for age, n in ((1, 23), (2, 23), (3, 20)):
            cards = [c for c, d in SW.CARDS.items()
                     if d["age"] == age and d["color"] not in
                     ("purple", "temple")]
            self.assertEqual(len(cards), n, age)
        self.assertEqual(len(SW.GUILDS), 7)
        self.assertEqual(len(SW.GRAND_TEMPLES), 5)
        self.assertEqual(len(SW.SENATORS), 13)
        self.assertEqual(len(SW.CONSPIRACIES), 16)
        self.assertEqual(len(SW.WONDERS), 16)
        self.assertEqual(len(SW.DIVINITIES), 15)
        self.assertEqual(len(SW.DECREES), 16)

    def test_science_pairs(self):
        syms = {}
        for d in SW.CARDS.values():
            if d.get("science"):
                syms.setdefault(d["science"], 0)
                syms[d["science"]] += 1
        self.assertEqual(sorted(syms.values()), [2] * 6)

    def test_chains_resolve(self):
        outs = {d["chain_out"] for d in SW.CARDS.values()
                if d.get("chain_out")}
        for cid, d in SW.CARDS.items():
            if d.get("chain_in"):
                self.assertIn(d["chain_in"], outs, cid)


class TestSetup(unittest.TestCase):
    def test_draft_and_age1(self):
        g, rng = make_game()
        draft_all(g, rng)
        self.assertEqual(g["age"], 1)
        self.assertEqual([len(p["wonders"]) for p in g["players"]],
                         [4, 4])
        widths = [len(r) for r in g["structure"]]
        self.assertEqual(widths, [2, 3, 4, 5, 6])
        self.assertEqual(len(SW._accessible_slots(g)), 6)
        self.assertEqual(len(g["progress_board"]), 5)
        self.assertEqual([p["coins"] for p in g["players"]],
                         [7, 7])

    def test_agora_structure_bigger(self):
        g, rng = make_game(agora=True)
        draft_all(g, rng)
        self.assertEqual([len(r) for r in g["structure"]],
                         [3, 4, 5, 6, 7])
        self.assertEqual(len(g["senate"]), 6)
        senators = sum(1 for row in g["structure"] for s in row
                       if SW.CARDS[s["card"]].get("senator"))
        self.assertLessEqual(senators, 5)

    def test_pantheon_tokens(self):
        g, rng = make_game(pantheon=True)
        draft_all(g, rng)
        tokens = [s["token"] for row in g["structure"] for s in row
                  if s["token"]]
        self.assertEqual(len(tokens), 5)
        self.assertTrue(all(t["kind"] == "mythology"
                            for t in tokens))

    def test_lobby_toggles(self):
        g = SW.new_game(-1, 1, "Alice")
        self.assertIsNone(SW.toggle_option(g, "pantheon", 1))
        self.assertTrue(g["options"]["pantheon"])
        self.assertIsNotNone(SW.toggle_option(g, "agora", 2))
        self.assertFalse(g["options"]["agora"])


class TestEconomy(unittest.TestCase):
    def test_trading_price(self):
        g, rng = make_game()
        draft_all(g, rng)
        # Bob produces 2 stone (brown); Alice buys stone at 4.
        g["players"][1]["city"] = ["shelf_quarry"]
        g["players"][0]["coins"] = 20
        cost = SW.build_cost(g, 0, cid="aqueduct")  # 3 stone
        self.assertEqual(cost, (12, 12, False))

    def test_reserve_discount_and_chain(self):
        g, rng = make_game()
        draft_all(g, rng)
        g["players"][0]["city"] = ["stone_reserve", "baths"]
        g["players"][0]["coins"] = 20
        # Chain: Baths -> Aqueduct free.
        self.assertEqual(SW.build_cost(g, 0, cid="aqueduct"),
                         (0, 0, True))
        # Reserve: stone at 1 coin.
        cost = SW.build_cost(g, 0, cid="walls")  # 2 stone
        self.assertEqual(cost[0], 2)

    def test_choice_production(self):
        g, rng = make_game()
        draft_all(g, rng)
        g["players"][0]["city"] = ["caravansery"]
        g["players"][0]["coins"] = 0
        # Stable costs 1 wood: choice production covers it.
        self.assertEqual(SW.build_cost(g, 0, cid="stable"),
                         (0, 0, False))

    def test_discard_gain(self):
        g, rng = make_game()
        draft_all(g, rng)
        g["players"][0]["city"] = ["tavern", "brewery"]
        self.assertEqual(SW._discard_gain(g, 0), 4)


class TestMilitaryScience(unittest.TestCase):
    def test_military_token_and_supremacy(self):
        g, rng = make_game()
        draft_all(g, rng)
        g["players"][1]["coins"] = 10
        SW.move_conflict(g, 0, 3, rng)   # enters 5VP zone
        self.assertEqual(g["players"][1]["coins"], 8)
        SW.move_conflict(g, 0, 3, rng)   # enters 10VP zone
        self.assertEqual(g["players"][1]["coins"], 3)
        SW.move_conflict(g, 0, 3, rng)   # capital
        self.assertEqual(g["phase"], "game_end")
        self.assertEqual(g["winners"], [g["players"][0]["name"]])

    def test_science_pair_and_supremacy(self):
        g, rng = make_game()
        draft_all(g, rng)
        p = g["players"][0]
        p["city"] = ["apothecary", "school"]     # wheel pair
        SW._check_science(g, 0)
        self.assertTrue(g["queue"])
        self.assertEqual(g["queue"][0]["kind"], "progress_choice")
        g["queue"] = []
        p["city"] += ["workshop", "scriptorium", "pharmacist",
                      "academy", "university"]
        SW._check_science(g, 0)
        self.assertEqual(g["phase"], "game_end")
        self.assertIn("scientific", g["win_reason"])


class TestFullGames(unittest.TestCase):
    def test_npc_games_all_expansion_combos(self):
        for pantheon in (False, True):
            for agora in (False, True):
                for seed in range(4):
                    g, rng = make_game(pantheon, agora,
                                       seed=seed * 13 + 1,
                                       npc=True)
                    SW.autoplay_npcs(g, rng=rng)
                    self.assertEqual(
                        g["phase"], "game_end",
                        (pantheon, agora, seed, g["step"],
                         g["queue"]))
                    json.dumps(g)
                    json.dumps(SW.state_for_player(g, 0))

    def test_hidden_information(self):
        g, rng = make_game(pantheon=True, agora=True)
        draft_all(g, rng)
        st = SW.state_for_player(g, 0)
        for row in st["structure"]:
            for slot in row:
                if not slot["face_up"]:
                    self.assertIsNone(slot["card"])
        # Opponent conspiracies hidden.
        g["players"][1]["conspiracies"] = [
            {"id": "sabotage", "prepared": True,
             "triggered": False}]
        st = SW.state_for_player(g, 0)
        self.assertIsNone(
            st["players"][1]["conspiracies"][0]["id"])
        st = SW.state_for_player(g, 1)
        self.assertEqual(
            st["players"][1]["conspiracies"][0]["id"], "sabotage")

    def test_wrong_turn_rejected(self):
        g, rng = make_game()
        idx = SW.actor_index(g)
        opt = SW.pending_options(g)[0]["id"]
        self.assertIsNotNone(
            SW.apply_action(g, 1 - idx, opt, rng=rng))
        self.assertIsNotNone(
            SW.apply_action(g, idx, "build_9_9", rng=rng))


class TestScoring(unittest.TestCase):
    def test_breakdown(self):
        g, rng = make_game()
        draft_all(g, rng)
        p = g["players"][0]
        p["city"] = ["theater", "tavern"]
        p["coins"] = 9
        g["conflict"] = 4        # 5 VP zone for player 0
        bd = SW.score_breakdown(g, 0)
        self.assertEqual(bd["military"], 5)
        self.assertEqual(bd["buildings"], 3)
        self.assertEqual(bd["treasury"], 3)

    def test_guild_and_temple_scoring(self):
        g, rng = make_game(pantheon=True)
        draft_all(g, rng)
        p = g["players"][0]
        p["city"] = ["grand_temple_greek", "grand_temple_roman"]
        self.assertEqual(
            SW.score_breakdown(g, 0)["temples"], 12)


if __name__ == "__main__":
    unittest.main()
