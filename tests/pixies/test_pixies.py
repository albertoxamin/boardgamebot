"""Pixies engine tests (FB-0338).

Run: python3 -m unittest discover -s tests/pixies
"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", ".."))
import pixies as PX


def game(n=3, fp=False, lg=False, seed=1):
    g = PX.new_game(1, 1, "A", flower_power=fp, little_giants=lg)
    for i in range(2, n + 1):
        g["players"].append(PX.new_player(i, chr(64 + i)))
    assert PX.start_game(g, random.Random(seed)) is None
    return g


def find(kind=None, number=None, colors=None, effect=None):
    for cid, d in PX.CARDS.items():
        if kind and d["kind"] != kind:
            continue
        if number is not None and d["number"] != number:
            continue
        if colors is not None and d["colors"] != colors:
            continue
        if effect and (not d["giant"]
                       or d["giant"]["effect"] != effect):
            continue
        return cid
    raise AssertionError("card not found")


class DeckTests(unittest.TestCase):
    def test_deck_sizes(self):
        self.assertEqual(
            sum(1 for d in PX.CARDS.values()
                if d["kind"] == "base"), 70)
        self.assertEqual(
            sum(1 for d in PX.CARDS.values()
                if d["kind"] == "flower"), 14)
        self.assertEqual(
            sum(1 for d in PX.CARDS.values()
                if d["kind"] == "giant"), 14)
        for fp, lg, want in [(0, 0, 70), (1, 0, 84), (0, 1, 84),
                             (1, 1, 98)]:
            g = PX.new_game(1, 1, "A", flower_power=fp,
                            little_giants=lg)
            self.assertEqual(len(PX._deck_ids(g)), want)

    def test_max_players(self):
        g = PX.new_game(1, 1, "A")
        self.assertEqual(PX.max_players(g), 5)
        self.assertIsNone(PX.toggle_option(g, "flower_power"))
        self.assertEqual(PX.max_players(g), 6)
        self.assertIsNone(PX.toggle_option(g, "flower_power"))
        self.assertIsNone(PX.toggle_option(g, "little_giants"))
        self.assertEqual(PX.max_players(g), 6)

    def test_toggle_off_blocked_with_six_players(self):
        g = PX.new_game(1, 1, "A", flower_power=True)
        for i in range(2, 7):
            g["players"].append(PX.new_player(i, chr(64 + i)))
        self.assertIsNotNone(PX.toggle_option(g, "flower_power"))
        self.assertTrue(g["flower_power"])


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.g = game(3)
        self.g["current"] = 0
        self.g["queue"] = [0, 1, 2]

    def test_place_in_number_space(self):
        cid = find("base", 5, [1])
        self.g["display"] = [cid]
        self.assertIn(f"take_{cid}",
                      [o["id"] for o in PX.pending_options(self.g)])
        self.assertIsNone(PX.apply_action(self.g, 0, f"take_{cid}"))
        slot = self.g["players"][0]["grid"][4]
        self.assertEqual(slot["up"], cid)
        self.assertIsNone(slot["under"])

    def test_duplicate_number_choice(self):
        old = find("base", 5, [1])
        new = find("base", 5, [2])
        self.g["players"][0]["grid"][4]["up"] = old
        self.g["display"] = [new]
        ids = [o["id"] for o in PX.pending_options(self.g)]
        self.assertIn(f"take_{new}_new", ids)
        self.assertIn(f"take_{new}_old", ids)
        self.assertIsNone(
            PX.apply_action(self.g, 0, f"take_{new}_old"))
        slot = self.g["players"][0]["grid"][4]
        self.assertEqual((slot["up"], slot["under"]), (old, new))

    def test_validated_number_goes_facedown(self):
        slot = self.g["players"][0]["grid"][4]
        slot["up"] = find("base", 5, [1])
        slot["under"] = find("base", 2, [1])
        cid = find("base", 5, [3])
        self.g["display"] = [cid]
        ids = [o["id"] for o in PX.pending_options(self.g)]
        self.assertTrue(ids)
        self.assertTrue(all("_down" in i for i in ids))
        self.assertIsNone(
            PX.apply_action(self.g, 0, f"take_{cid}_down0"))
        self.assertEqual(
            self.g["players"][0]["grid"][0]["under"], cid)

    def test_facedown_covered_validates(self):
        cid = find("base", 1, [1])
        self.g["players"][0]["grid"][0]["under"] = find("base", 9, [4])
        self.g["display"] = [cid]
        self.assertIsNone(PX.apply_action(self.g, 0, f"take_{cid}"))
        self.assertEqual(PX.score_breakdown(self.g, 0)["validated"],
                         1)

    def test_giant_placement_and_fourth_facedown(self):
        g = game(3, lg=True)
        g["current"] = 0
        g["queue"] = [0, 1, 2]
        col_giants = [c for c, d in PX.CARDS.items()
                      if d["giant"]
                      and d["giant"]["direction"] == "col"]
        g["players"][0]["giants"]["col"] = col_giants[:3]
        g["display"] = [col_giants[3]]
        ids = [o["id"] for o in PX.pending_options(g)]
        self.assertTrue(all("_down" in i for i in ids))
        row_giant = find("giant", effect="cancel")
        g["display"] = [row_giant]
        ids = [o["id"] for o in PX.pending_options(g)]
        self.assertEqual(
            sorted(ids),
            [f"take_{row_giant}_row{i}" for i in range(3)])


class ScoringTests(unittest.TestCase):
    def test_validated_spirals_crosses_zone(self):
        g = game(2)
        p = g["players"][0]
        # Blue 1 (6 spirals) validated, blue 2 (4 spirals),
        # blue 5 special (1 spiral per blue faceup = 3 blues).
        p["grid"][0] = {"up": find("base", 1, [1]),
                        "under": find("base", 9, [4])}
        p["grid"][1] = {"up": find("base", 2, [1]), "under": None}
        # the 4-spiral blue 2 is the first blue 2 in sheet order
        p["grid"][4] = {"up": [c for c, d in PX.CARDS.items()
                               if d["colors"] == [1]
                               and d["spiral_per"] == 1][0],
                        "under": None}
        b = PX.score_breakdown(g, 0)
        self.assertEqual(b["validated"], 1)
        self.assertEqual(b["spirals"], 6 + 4 + 3)
        self.assertEqual(b["crosses"], 0)
        # 1-2-5 are orthogonally connected blues: zone 3 x 2.
        self.assertEqual(b["zone_size"], 3)
        self.assertEqual(b["zone"], 6)

    def test_zone_needs_two_and_no_diagonals(self):
        g = game(2)
        p = g["players"][0]
        p["grid"][0]["up"] = find("base", 1, [2])
        p["grid"][4]["up"] = find("base", 5, [2])
        self.assertEqual(PX.score_breakdown(g, 0)["zone"], 0)

    def test_multicolour_counts_everywhere(self):
        g = game(2)
        p = g["players"][0]
        p["grid"][0]["up"] = find("base", 2, [0])
        p["grid"][1]["up"] = find("base", 2, [1])
        b = PX.score_breakdown(g, 0)
        self.assertEqual(b["zone_size"], 2)
        self.assertEqual(b["zone_colour"], 1)

    def test_flower_power_facedown_and_cross_per(self):
        g = game(2, fp=True)
        p = g["players"][0]
        # Flower 1 (green/yellow, 3 spirals per facedown).
        p["grid"][0]["up"] = 101
        p["grid"][1]["under"] = find("base", 9, [4])
        p["grid"][2]["under"] = find("base", 8, [4])
        b = PX.score_breakdown(g, 0)
        self.assertEqual(b["facedown"], 10)
        self.assertEqual(b["spirals"], 6)
        # Flower 7 (green/blue, 6 spirals, cross per yellow):
        # itself is not yellow; the 101 above is.
        p["grid"][1] = {"up": 108, "under": None}
        b = PX.score_breakdown(g, 0)
        self.assertEqual(b["crosses"], 1)

    def test_giant_effects(self):
        g = game(2, lg=True)
        p = g["players"][0]
        # Column 1 validated-Giant (green, 3 per validated):
        p["giants"]["col"][0] = 201
        p["grid"][0] = {"up": find("base", 1, [1]),
                        "under": find("base", 9, [4])}
        p["grid"][3] = {"up": find("base", 4, [1]), "under": None}
        # Row 1 colour Giant (yellow, 2 per yellow incl. itself):
        p["giants"]["row"][0] = 208
        p["grid"][1]["up"] = find("base", 2, [3])
        b = PX.score_breakdown(g, 0)
        self.assertEqual(b["giants"], 3 + 2 * 2)

    def test_giant_cancel_crosses(self):
        g = game(2, lg=True)
        p = g["players"][0]
        p["giants"]["row"][0] = find("giant", effect="cancel")
        # Blue 9 with 6 crosses sits in row 1.
        p["grid"][0]["up"] = [c for c, d in PX.CARDS.items()
                              if d["crosses"] == 6][0]
        self.assertEqual(PX.score_breakdown(g, 0)["crosses"], 0)


class FlowTests(unittest.TestCase):
    def test_two_player_reveals_four(self):
        g = game(2)
        self.assertEqual(len(g["display"]), 4)
        self.assertEqual(len(g["queue"]), 4)

    def test_last_picker_starts_next_turn(self):
        g = game(3)
        rng = random.Random(3)
        first = g["first"]
        for _ in range(3):
            opts = PX.pending_options(g)
            self.assertIsNone(PX.apply_action(
                g, PX.actor_index(g), opts[0]["id"], rng=rng))
        self.assertEqual(g["first"], (first + 2) % 3)
        self.assertEqual(g["current"], g["first"])

    def test_full_games_all_expansions(self):
        for fp, lg in [(0, 0), (1, 0), (0, 1), (1, 1)]:
            for n in (2, 3, 5, 6):
                if n > (6 if fp or lg else 5):
                    continue
                g = game(n, fp=bool(fp), lg=bool(lg), seed=n)
                rng = random.Random(7)
                steps = 0
                while g["phase"] == "play" and steps < 5000:
                    opts = PX.pending_options(g)
                    self.assertTrue(opts)
                    err = PX.apply_action(
                        g, PX.actor_index(g),
                        rng.choice(opts)["id"], rng=rng)
                    self.assertIsNone(err)
                    steps += 1
                self.assertEqual(g["phase"], "game_end")
                self.assertTrue(all(
                    len(p["round_scores"]) == 3
                    for p in g["players"]))
                self.assertTrue(all(
                    p["total"] == sum(p["round_scores"])
                    for p in g["players"]))

    def test_npc_game(self):
        g = game(3, fp=True, lg=True)
        for p in g["players"]:
            p["npc"] = True
        PX.autoplay_npcs(g, rng=random.Random(5))
        self.assertEqual(g["phase"], "game_end")
        self.assertTrue(g["winners"])

    def test_state_for_player_hides_deck(self):
        g = game(3, lg=True)
        state = PX.state_for_player(g, 0)
        self.assertNotIn("deck", state)
        self.assertEqual(state["deck_count"], len(g["deck"]))
        self.assertTrue(state["pending_options"]
                        or PX.actor_index(g) != 0)


if __name__ == "__main__":
    unittest.main()
