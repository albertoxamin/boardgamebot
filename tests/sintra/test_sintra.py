import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import sintra as SI


def game(n=2, side="a", seed=1):
    g = SI.new_game(1, 10, "A")
    g["side"] = side
    for i in range(1, n):
        g["players"].append(SI.new_player(10 + i, f"P{i}"))
    assert SI.start_game(g, random.Random(seed)) is None
    return g


class SintraTests(unittest.TestCase):
    def test_setup(self):
        for n, facs in ((2, 5), (3, 7), (4, 9)):
            g = game(n)
            self.assertEqual(len(g["factories"]), facs)
            self.assertTrue(all(len(f) == 4 for f in g["factories"]))
            self.assertEqual(len(g["round_colors"]), 6)
            self.assertEqual(sorted(g["round_colors"][1:]),
                             sorted(SI.COLORS))
            total = (len(g["bag"]) + sum(len(f) for f in g["factories"])
                     + 6)
            self.assertEqual(total, 100)
            for p in g["players"]:
                self.assertEqual(len(p["strips"]), 8)
                joker = [s for s in p["strips"] if s["col"] == 7][0]
                self.assertEqual(joker["side"], 1)  # joker side down

    def test_take_place_and_glazier_never_left(self):
        g = game()
        opt = next(o for o in SI.pending_options(g)
                   if o["kind"] == "take")
        self.assertIsNone(SI.apply_action(g, 0, opt["id"]))
        places = [o for o in SI.pending_options(g)
                  if o["kind"] == "place"]
        self.assertTrue(places)
        self.assertIsNone(SI.apply_action(g, 0, places[-1]["id"]))
        self.assertEqual(g["players"][0]["glazier"], places[-1]["slot"])
        self.assertEqual(g["current"], 1)

    def test_reset_glazier(self):
        g = game()
        g["players"][0]["glazier"] = 5
        self.assertIsNone(SI.apply_action(g, 0, "reset"))
        self.assertEqual(g["players"][0]["glazier"], 0)
        self.assertEqual(g["current"], 1)
        # Illegal when already leftmost.
        g["current"] = 0
        self.assertIsNotNone(SI.apply_action(g, 0, "reset"))

    def test_centre_take_marker_and_broken(self):
        g = game()
        g["center"] = ["teal", "teal"]
        self.assertIsNone(SI.apply_action(g, 0, "take:c:teal"))
        self.assertEqual(g["first_player"], 0)
        self.assertEqual(g["players"][0]["broken"], 1)
        self.assertFalse(g["marker_center"])

    def test_complete_strip_scoring_and_flip(self):
        g = game()
        p = g["players"][0]
        # Slot 2 strip: 4 panes placed, one matching space empty.
        strip = p["strips"][2]
        spaces = SI.strip_spaces(p["seat"], strip["col"], strip["side"])
        color = next(c for c in SI.COLORS if c in spaces)
        strip["panes"] = [color if sp in (color, "joker") else "white"
                          for sp in spaces]
        empty = next(i for i, sp in enumerate(spaces)
                     if sp in (color, "joker"))
        strip["panes"][empty] = None
        # A window to the right already holds a pane: +its value.
        p["windows"][5][0] = "pink"
        g["round_colors"][0] = color
        g["center"] = [color]
        self.assertIsNone(SI.apply_action(g, 0, f"take:c:{color}"))
        self.assertIsNone(SI.apply_action(g, 0, "place:2"))
        self.assertEqual(g["pending"]["stage"], "keep")
        before = p["score"]
        keep = SI.pending_options(g)[0]
        self.assertIsNone(SI.apply_action(g, 0, keep["id"]))
        bonus = sum(1 for sp in spaces if sp in (color, "joker"))
        # panes matching round colour = filled matching spaces
        expected = bonus + SI.WINDOW_VALUES[2] + SI.WINDOW_VALUES[5]
        self.assertEqual(p["score"] - before, expected)
        self.assertIsNotNone(p["windows"][2][0])
        self.assertEqual(p["strips"][2]["panes"], [None] * 5)  # flipped

    def test_second_completion_removes_strip(self):
        g = game()
        p = g["players"][0]
        p["windows"][0][0] = "pink"
        strip = p["strips"][0]
        spaces = SI.strip_spaces(p["seat"], strip["col"], strip["side"])
        color = next(c for c in SI.COLORS if c in spaces)
        strip["panes"] = [color if sp in (color, "joker") else "white"
                          for sp in spaces]
        strip["panes"][next(i for i, sp in enumerate(spaces)
                            if sp in (color, "joker"))] = None
        g["center"] = [color]
        SI.apply_action(g, 0, f"take:c:{color}")
        SI.apply_action(g, 0, "place:0")
        SI.apply_action(g, 0, SI.pending_options(g)[0]["id"])
        self.assertIsNone(p["strips"][0])
        self.assertIsNotNone(p["windows"][0][1])

    def test_broken_bottom_resets(self):
        g = game()
        p = g["players"][0]
        p["broken"] = 8
        p["score"] = 50
        SI._break(g, 0, 3)
        self.assertEqual(p["score"], 32)
        self.assertEqual(p["broken"], 2)  # 8->9 reset, then 2 more
        self.assertEqual(p["broken_lost"], 18)

    def test_final_scoring_sides(self):
        for side in ("a", "b"):
            g = game(side=side)
            p = g["players"][0]
            p["windows"] = [["teal", "teal"], ["teal", "pink"]] + \
                [[None, None]] * 6
            pts, _ = SI._final_bonus(g, p)
            if side == "a":
                # Ornament 1: 4 filled -> 10; others 0.
                self.assertEqual(pts, 10)
            else:
                # 2 completed windows x 3 teal = 6.
                self.assertEqual(pts, 6)

    def test_npc_full_games(self):
        for n in (2, 3, 4):
            for side in ("a", "b"):
                for seed in range(10):
                    g = game(n, side, seed)
                    for p in g["players"]:
                        p["npc"] = True
                    SI.autoplay_npcs(g, rng=random.Random(seed))
                    self.assertEqual(g["phase"], "game_end")
                    total = (len(g["bag"]) + len(g["tower"])
                             + sum(len(f) for f in g["factories"])
                             + len(g["center"])
                             + sum(1 for p in g["players"]
                                   for s in p["strips"] if s
                                   for x in s["panes"] if x)
                             + sum(1 for p in g["players"]
                                   for w in p["windows"] for x in w if x))
                    self.assertEqual(total, 100)

    def test_options_actor_only(self):
        g = game()
        self.assertTrue(SI.state_for_player(g, 10)["pending_options"])
        self.assertEqual(SI.state_for_player(g, 11)["pending_options"],
                         [])
        self.assertEqual(SI.state_for_player(g, 999)["pending_options"],
                         [])


if __name__ == "__main__":
    unittest.main()
