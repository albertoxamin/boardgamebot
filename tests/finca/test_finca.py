import copy
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import finca as FI


def make(n=2, action=False, bonus=False, seed=7):
    g = FI.new_game(1, 1, "A")
    for i in range(1, n):
        g["players"].append(FI.new_player(i + 1, f"P{i}"))
    FI.set_option(g, "action_tiles", action)
    FI.set_option(g, "bonus_tiles", bonus)
    assert FI.start_game(g, rng=random.Random(seed)) is None
    return g


def place_all(g):
    while g["step"] == "place":
        idx = g["current"]
        assert FI.apply_action(g, idx, "place:0") is None
    return g


class TestFinca(unittest.TestCase):
    def test_tiles(self):
        self.assertEqual(len(FI.TILES), 42)
        for v in range(1, 7):
            self.assertEqual(
                sum(1 for t in FI.TILES.values()
                    if t["value"] == v), 7)
        self.assertEqual(len(FI.FINCA_TILES), 10)
        # Real BGA faces (FB-0344/FB-0345): 34 distinct
        # request sprites, finca sprites f1-f10 in order.
        self.assertEqual(
            len({t["sprite"] for t in FI.TILES.values()}), 34)
        self.assertEqual(FI.TILES[1]["sprite"], "r21")   # 1 fig
        self.assertEqual(FI.TILES[25]["req"], {"any": 4})
        self.assertEqual(FI.TILES[34]["req"], {"all": 1})
        self.assertEqual(
            [FI.finca_sprite(f) for f in FI.FINCA_TILES],
            [f"f{i}" for i in range(1, 11)])
        self.assertIn(["lemon", "fish"], FI.FINCA_TILES)

    def test_setup_by_players(self):
        for n, farmers, wooden, supply in (
                (2, 5, 4, 9), (3, 4, 5, 14),
                (4, 3, 6, 18), (5, 3, 7, 18)):
            g = make(n)
            self.assertEqual(len(g["blades"]), 12)
            for f in FI.FOODS:
                self.assertEqual(g["blades"].count(f), 2)
                self.assertEqual(g["supply"][f], supply)
            self.assertEqual(g["wooden_total"], wooden)
            self.assertEqual(g["carts_supply"], 2 * n)
            self.assertEqual(len(g["regions"]), 10)
            self.assertTrue(all(len(r["stack"]) == 4
                                for r in g["regions"]))
            place_all(g)
            self.assertEqual(sum(len(b) for b in g["farmers"]),
                             farmers * n)
            self.assertEqual(g["step"], "play")

    def test_lobby_toggles(self):
        g = FI.new_game(1, 1, "A")
        self.assertFalse(g["action_tiles"])
        self.assertFalse(g["bonus_tiles"])
        self.assertIsNone(FI.set_option(g, "action_tiles", True))
        self.assertIsNone(FI.set_option(g, "bonus_tiles", True))
        self.assertIsNotNone(FI.set_option(g, "nope", True))
        g["players"].append(FI.new_player(2, "B"))
        FI.start_game(g, rng=random.Random(1))
        self.assertEqual(g["players"][0]["actions"],
                         list(FI.ACTION_TILES))
        self.assertEqual(g["bonus_stack"], [7, 6, 5, 4, 3])
        self.assertIsNotNone(
            FI.set_option(g, "action_tiles", False))

    def test_move_collects_and_cart(self):
        g = place_all(make(2))
        idx = g["current"]
        # Put one farmer alone on blade 5; moving 1 crosses the
        # donkey line to blade 6.
        g["farmers"] = [[] for _ in range(12)]
        g["farmers"][5] = [idx]
        g["farmers"][6] = [1 - idx]
        before_carts = g["players"][idx]["carts"]
        food = g["blades"][6]
        before = g["players"][idx]["food"][food]
        self.assertIsNone(FI.apply_action(g, idx, "move:5"))
        self.assertEqual(g["players"][idx]["food"][food],
                         before + 2)
        self.assertEqual(g["players"][idx]["carts"],
                         before_carts + 1)
        self.assertNotEqual(g["current"], idx)

    def test_supply_exhaustion_returns_all(self):
        g = place_all(make(2))
        idx = g["current"]
        food = g["blades"][6]
        for p in g["players"]:
            p["food"][food] = 4
        g["supply"][food] = 1
        g["farmers"] = [[] for _ in range(12)]
        g["farmers"][5] = [idx]
        g["farmers"][6] = [1 - idx]
        FI.apply_action(g, idx, "move:5")
        self.assertEqual(g["players"][idx]["food"][food], 2)
        self.assertEqual(g["players"][1 - idx]["food"][food], 0)

    def test_delivery_and_finca_award(self):
        g = place_all(make(2))
        idx = g["current"]
        p = g["players"][idx]
        region = g["regions"][0]
        region["stack"] = [1]            # 1 fig
        region["finca"] = ["fig"]
        p["food"]["fig"] = 3
        p["carts"] = 1
        p["delivered"]["fig"] = 2
        opts = [o["id"] for o in FI.pending_options(g)]
        self.assertIn("deliver:0:-", opts)
        self.assertIsNone(
            FI.apply_action(g, idx, "deliver:0:-"))
        self.assertIn(1, p["tiles"])
        self.assertEqual(p["carts"], 0)
        self.assertTrue(region["closed"])
        self.assertEqual(p["fincas"], [["fig"]])
        self.assertEqual(FI.score(g, idx), 1 + 5)

    def test_delivery_capacity_six(self):
        g = place_all(make(2))
        idx = g["current"]
        p = g["players"][idx]
        for f in FI.FOODS:
            p["food"][f] = 9
        p["carts"] = 1
        # Two 4-food tiles cannot both fit in one cart of 6.
        g["regions"][0]["stack"] = [22, 22]
        g["regions"][1]["stack"] = [22, 22]
        FI.apply_action(g, idx, "deliver:0:-")
        opts = [o["id"] for o in FI.pending_options(g)]
        self.assertNotIn("deliver:1:-", opts)
        self.assertIn("finish", opts)

    def test_action_tiles(self):
        g = place_all(make(2, action=True))
        idx = g["current"]
        p = g["players"][idx]
        for f in FI.FOODS:
            p["food"][f] = 9
        p["carts"] = 0
        g["regions"][0]["stack"] = [22, 22]   # 4-food tile
        opts = [o["id"] for o in FI.pending_options(g)]
        self.assertIn("act:large", opts)
        self.assertIn("act:gust", opts)
        FI.apply_action(g, idx, "act:large")
        self.assertNotIn("large", p["actions"])
        FI.apply_action(g, idx, "deliver:0:-")
        self.assertEqual(p["carts"], 0)       # no cart spent
        if g["current"] == idx:
            FI.apply_action(g, idx, "finish")

    def test_discount_not_on_one(self):
        p = FI.new_player(1, "A")
        p["food"]["fig"] = 5
        self.assertEqual(FI.payments(p, 1, 6, True), [])
        self.assertTrue(FI.payments(p, 13, 6, True))  # 3 figs

    def test_bonus_set(self):
        g = place_all(make(2, bonus=True))
        idx = g["current"]
        p = g["players"][idx]
        p["tiles"] = [1, 8, 15, 22, 29]       # values 1-5
        region = g["regions"][0]
        region["stack"] = [34, 34]            # 1 of each, value 6
        for f in FI.FOODS:
            p["food"][f] = 9
        p["carts"] = 1
        opts = [o["id"] for o in FI.pending_options(g)
                if o["id"].startswith("deliver:0:")]
        self.assertTrue(opts)
        FI.apply_action(g, idx, opts[0])
        self.assertEqual(p["bonus"], [7])
        self.assertEqual(g["bonus_stack"], [6, 5, 4, 3])

    def test_game_end_last_wooden(self):
        g = place_all(make(2))
        idx = g["current"]
        p = g["players"][idx]
        g["wooden_left"] = 1
        region = g["regions"][0]
        region["stack"] = [1]
        region["finca"] = ["fig"]
        p["food"]["fig"] = 1
        p["carts"] = 1
        FI.apply_action(g, idx, "deliver:0:-")
        self.assertTrue(g["end_triggered"])
        if g["phase"] == "play":
            FI.apply_action(g, idx, "finish")
        self.assertEqual(g["phase"], "game_end")
        self.assertTrue(g["winners"])

    def test_illegal_action(self):
        g = make(2)
        self.assertIsNotNone(
            FI.apply_action(g, 1 - g["current"], "place:0"))
        self.assertIsNotNone(
            FI.apply_action(g, g["current"], "move:0"))

    def test_npc_full_games(self):
        for n in (2, 3, 4, 5):
            for action, bonus in ((False, False), (True, True)):
                g = make(n, action, bonus, seed=n)
                for p in g["players"]:
                    p["npc"] = True
                frames = []
                FI.autoplay_npcs(
                    g, rng=random.Random(3),
                    on_step=lambda gg: frames.append(
                        copy.deepcopy(gg["phase"])))
                self.assertEqual(g["phase"], "game_end")
                self.assertTrue(frames)
                state = FI.state_for_player(g, 0)
                self.assertEqual(state["phase"], "game_end")
                self.assertIn("Finca", FI.render_text(g))


if __name__ == "__main__":
    unittest.main()
