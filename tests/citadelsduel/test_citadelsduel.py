import copy
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", ".."))
import citadelsduel as CD


def started(seed=7):
    rng = random.Random(seed)
    g = CD.new_game(1, 1, "Alice")
    g["players"].append(CD.new_player(2, "Bob"))
    assert CD.start_game(g, rng) is None
    return g, rng


def past_setup(seed=7):
    g, rng = started(seed)
    for idx in (0, 1):
        opt = CD.pending_options(g)[0]["id"]
        assert CD.apply_action(g, idx, opt, rng) is None
    return g, rng


def to_resolve(g, rng, hands):
    """Force draft outcome: hands = [[...],[...]] (3 each)."""
    g["phase"] = "resolve"
    g["call"] = 0
    for i in range(2):
        g["players"][i]["hand"] = list(hands[i])
    CD._advance_call(g, rng)


class TestSetup(unittest.TestCase):
    def test_district_data(self):
        self.assertEqual(len(CD.DISTRICTS), 30)
        for color in ("noble", "religious", "commercial",
                      "military"):
            costs = sorted(d["cost"] for d in CD.DISTRICTS.values()
                           if d["color"] == color
                           and d["name"] not in
                           ("Noble House", "Religious House",
                            "Commercial House", "Military House"))
            self.assertEqual(costs, [1, 2, 3, 4], color)
        self.assertEqual(len(CD.BASIC), 16)
        self.assertEqual(len(CD.UNIQUE), 10)

    def test_setup(self):
        g, _ = started()
        self.assertEqual(len(g["city"]), 2)
        owners = sorted(c["owner"] for c in g["city"].values())
        self.assertEqual(owners, [0, 1])
        self.assertEqual([len(s) for s in g["row"]], [4] * 4)
        self.assertEqual(sorted(g["seats"]), [4, 5])
        golds = sorted(p["gold"] for p in g["players"])
        self.assertEqual(golds, [2, 4])
        total = g["supply"] + sum(p["gold"]
                                  for p in g["players"])
        self.assertEqual(total, CD.TOTAL_GOLD)
        for p in g["players"]:
            self.assertEqual(len(p["unique_draw"]), 3)

    def test_needs_two_players(self):
        g = CD.new_game(1, 1, "Solo")
        self.assertIsNotNone(CD.start_game(g))

    def test_unique_keep_two(self):
        g, rng = past_setup()
        self.assertEqual(g["phase"], "draft_keep")
        for p in g["players"]:
            self.assertEqual(len(p["unique"]), 2)
            self.assertEqual(len(p["hand"]), 4)


class TestDraft(unittest.TestCase):
    def test_draft_flow(self):
        g, rng = past_setup()
        dealt = [sorted(p["hand"]) for p in g["players"]]
        self.assertEqual(len(set(dealt[0] + dealt[1])), 8)
        for idx in (0, 1):
            opt = CD.pending_options(g)[0]["id"]
            self.assertIsNone(CD.apply_action(g, idx, opt, rng))
        self.assertEqual(g["phase"], "draft_discard")
        for p in g["players"]:
            self.assertEqual(len(p["hand"]), 4)
        for idx in (0, 1):
            opt = CD.pending_options(g)[0]["id"]
            self.assertIsNone(CD.apply_action(g, idx, opt, rng))
        for p in g["players"]:
            self.assertEqual(len(p["hand"]), 3)
        self.assertIn(g["phase"], ("resolve", "expansion"))

    def test_wrong_actor_rejected(self):
        g, rng = past_setup()
        opt = CD.pending_options(g)[0]["id"]
        self.assertIsNotNone(CD.apply_action(g, 1, opt, rng))


class TestCharacters(unittest.TestCase):
    def test_assassin(self):
        g, rng = past_setup()
        to_resolve(g, rng, [[1], [5]])
        self.assertEqual(g["actor"], 0)
        self.assertIsNone(CD.apply_action(g, 0, "call:5", rng))
        self.assertEqual(g["players"][1]["hand"], [])

    def test_thief_steals_three(self):
        g, rng = past_setup()
        g["players"][1]["gold"] = 5
        g["players"][0]["gold"] = 0
        g["seats"] = [9, 0]
        to_resolve(g, rng, [[2], [9]])
        self.assertIsNone(CD.apply_action(g, 0, "call:9", rng))
        for _ in range(3):
            self.assertIsNone(
                CD.apply_action(g, 0, "steal:pile", rng))
        self.assertEqual(g["players"][0]["gold"], 6)  # 3 stolen + 3 Expansion
        self.assertEqual(g["players"][1]["gold"], 2)

    def test_king_seats_and_guard_gold(self):
        g, rng = past_setup()
        g["city"] = {"0,0": {"id": 5, "owner": 0, "gold": 0},
                      "1,0": {"id": 2, "owner": 1, "gold": 0}}
        g["seats"] = [4, 5]
        to_resolve(g, rng, [[3], []])
        self.assertEqual(g["seats"], [6, 3])  # 1 + 1 Noble
        self.assertIsNone(CD.apply_action(g, 0, "guard:0,0", rng))
        self.assertEqual(g["guard"], "0,0")
        self.assertEqual(g["city"]["0,0"]["gold"], 1)

    def test_merchant(self):
        g, rng = past_setup()
        g["city"] = {"0,0": {"id": 13, "owner": 0, "gold": 0},
                      "1,0": {"id": 2, "owner": 1, "gold": 0}}
        before = g["players"][0]["gold"]
        to_resolve(g, rng, [[5], []])
        self.assertEqual(g["players"][0]["gold"], before + 3)
        self.assertIsNone(CD.apply_action(g, 0, "place:0,0", rng))
        self.assertEqual(g["city"]["0,0"]["gold"], 1)

    def test_diplomat_takes_for_seats(self):
        g, rng = past_setup()
        g["city"] = {"0,0": {"id": 1, "owner": 0, "gold": 0},
                      "1,0": {"id": 8, "owner": 1, "gold": 1}}
        g["seats"] = [5, 4]  # Villa value 1+1=2
        to_resolve(g, rng, [[7], []])
        self.assertIsNone(CD.apply_action(g, 0, "take:1,0", rng))
        self.assertEqual(g["city"]["1,0"]["owner"], 0)
        self.assertEqual(g["seats"], [3, 6])

    def test_warlord_discount_and_guard_protection(self):
        g, rng = past_setup()
        g["city"] = {"0,0": {"id": 17, "owner": 0, "gold": 0},
                      "1,0": {"id": 8, "owner": 1, "gold": 0},
                      "2,0": {"id": 6, "owner": 1, "gold": 0}}
        g["players"][0]["gold"] = 0  # Barracks: value1-1=0
        g["guard"] = "2,0"           # protects 1,0 and 2,0
        to_resolve(g, rng, [[8], []])
        opts = [o["id"] for o in CD.pending_options(g)]
        self.assertNotIn("take:1,0", opts)
        g["guard"] = None
        g["pending"] = {"kind": "character", "char": 8}
        self.assertIsNone(CD.apply_action(g, 0, "take:1,0", rng))
        self.assertEqual(g["city"]["1,0"]["owner"], 0)

    def test_queen_auto(self):
        g, rng = past_setup()
        g["city"] = {"0,0": {"id": 5, "owner": 0, "gold": 0},
                      "1,0": {"id": 9, "owner": 0, "gold": 0},
                      "2,0": {"id": 2, "owner": 1, "gold": 0}}
        g["seats"] = [4, 5]
        to_resolve(g, rng, [[9], []])
        self.assertEqual(g["seats"], [6, 3])  # noble+religious
        self.assertEqual(g["phase"], "expansion")


class TestBuilding(unittest.TestCase):
    def test_build_bonus_and_grid(self):
        g, rng = past_setup()
        g["city"] = {"0,0": {"id": 5, "owner": 0, "gold": 0},
                      "1,1": {"id": 6, "owner": 1, "gold": 0}}
        g["row"] = [[7], [], [], []]  # Palace, noble, cost 4
        g["players"][0]["gold"] = 4
        g["phase"] = "expansion"
        g["expansion_leader"] = 0
        g["actor"] = 0
        g["pending"] = {"kind": "expansion", "stage": "leader"}
        # Adjacent to both noble districts -> +2 bonus gold.
        self.assertIsNone(
            CD.apply_action(g, 0, "build:row0:0,1", rng))
        self.assertEqual(g["city"]["0,1"]["gold"], 2)
        self.assertEqual(g["players"][0]["gold"], 0)

    def test_grid_bounding_box(self):
        g, _ = past_setup()
        g["city"] = {f"{x},0": {"id": 5, "owner": 0, "gold": 0}
                     for x in range(4)}
        legal = CD._legal_cells(g)
        self.assertNotIn("4,0", legal)
        self.assertNotIn("-1,0", legal)
        self.assertIn("0,1", legal)

    def test_architect_two_builds_one_discount(self):
        g, rng = past_setup()
        g["city"] = {"0,0": {"id": 1, "owner": 0, "gold": 0},
                      "1,0": {"id": 2, "owner": 1, "gold": 0}}
        g["row"] = [[15], [20], [], []]  # Tavern1, Watchtower1
        g["players"][0]["gold"] = 1
        to_resolve(g, rng, [[6], []])
        self.assertIsNone(
            CD.apply_action(g, 0, "build:row0:0,1:d", rng))
        self.assertIsNone(
            CD.apply_action(g, 0, "build:row1:1,1", rng))
        self.assertEqual(len(g["city"]), 4)
        # 1 - 0 (discounted) - 1, then Expansion leader +3.
        self.assertEqual(g["players"][0]["gold"], 3)

    def test_unique_capitol(self):
        g, rng = past_setup()
        g["players"][0]["unique"] = [22]
        g["players"][0]["gold"] = 2
        g["seats"] = [4, 5]
        g["phase"] = "expansion"
        g["expansion_leader"] = 0
        g["actor"] = 0
        g["pending"] = {"kind": "expansion", "stage": "leader"}
        cell = CD._legal_cells(g)[0]
        self.assertIsNone(CD.apply_action(
            g, 0, f"build:uniq22:{cell}", rng))
        self.assertEqual(g["seats"], [6, 3])


class TestEndAndNpc(unittest.TestCase):
    def test_scoring(self):
        g, _ = past_setup()
        g["city"] = {"0,0": {"id": 7, "owner": 0, "gold": 2},
                      "1,0": {"id": 8, "owner": 1, "gold": 0}}
        g["seats"] = [5, 4]
        self.assertEqual(CD.score(g, 0), 4 + 2 + 2)
        self.assertEqual(CD.score(g, 1), 1 + 0 + 2)

    def test_state_hides_opponent(self):
        g, _ = past_setup()
        view = CD.state_for_player(g, 0)
        self.assertIn("hand", view["players"][0])
        self.assertNotIn("hand", view["players"][1])
        self.assertNotIn("unique", view["players"][1])
        self.assertTrue(all("top" in s for s in view["row"]))

    def test_npc_full_games(self):
        for seed in range(6):
            rng = random.Random(seed)
            g = CD.new_game(1, 1, "A")
            g["players"].append(CD.new_player(2, "B"))
            for p in g["players"]:
                p["npc"] = True
            self.assertIsNone(CD.start_game(g, rng))
            CD.autoplay_npcs(g, rng=rng)
            self.assertEqual(g["phase"], "game_end", seed)
            self.assertEqual(len(g["city"]), 16)
            total = (g["supply"]
                     + sum(p["gold"] for p in g["players"])
                     + sum(c["gold"] for c in g["city"].values()))
            self.assertEqual(total, CD.TOTAL_GOLD)
            self.assertEqual(sum(g["seats"]), 9)
            self.assertTrue(g["winners"])

    def test_serialisable(self):
        import json
        g, _ = past_setup()
        json.dumps(g)
        json.dumps(CD.state_for_player(g, 0))


if __name__ == "__main__":
    unittest.main()
