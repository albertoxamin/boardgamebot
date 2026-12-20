"""Coffee Rush engine tests (FB-0304/0305/0306)."""
import os
import random
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import coffeerush as CR


def make_game(n=3, seed=1, npcs=()):
    g = CR.new_game(-100, 1, "Ada")
    for i in range(1, n):
        g["players"].append(CR.new_player(i + 1, f"P{i}"))
    for i in npcs:
        g["players"][i]["npc"] = True
    assert CR.start_game(g, rng=random.Random(seed)) is None
    return g


def place_all(g, cells):
    for cell in cells:
        idx = CR.actor_index(g)
        assert CR.apply_action(g, idx, f"place{cell}") is None


def started(n=3, seed=1, cells=(0, 5, 10, 15)):
    g = make_game(n, seed)
    place_all(g, cells[:len(g["placement"])])
    assert g["step"] == "move"
    return g


class DeckTests(unittest.TestCase):
    def test_deck_composition(self):
        self.assertEqual(len(CR.CARDS), 80)
        self.assertEqual(sum(c["specialty"] for c in CR.CARDS.values()),
                         30)
        # Empty last-column cells of rows 3-6 are not cards.
        for missing in (47, 59, 71, 83):
            self.assertNotIn(missing, CR.CARDS)
        deck = CR.build_deck(random.Random(3))
        self.assertEqual(sorted(deck), sorted(CR.CARDS))

    def test_known_cards(self):
        self.assertEqual(CR.CARDS[0]["name"], "Ristretto")
        self.assertEqual(CR.CARDS[0]["recipe"], ["coffee", "steam"])
        self.assertTrue(CR.CARDS[6]["specialty"])
        self.assertEqual(CR.CARDS[6]["recipe"],
                         ["coffee", "chocolate", "milk", "ice"])
        freddo = [c for c in CR.CARDS.values()
                  if c["name"] == "Caramel Caffe Freddo"]
        self.assertEqual(len(freddo), 6)
        for card in CR.CARDS.values():
            self.assertTrue(2 <= len(card["recipe"]) <= 4)
            for ing in card["recipe"]:
                self.assertIn(ing, CR.INGREDIENTS)


class SetupTests(unittest.TestCase):
    def test_setup_3p(self):
        g = make_game(3, seed=5)
        starter = g["starter"]
        for i, p in enumerate(g["players"]):
            self.assertEqual(len(p["orders"][0]),
                             2 if i == starter else 1)
            self.assertEqual(len(p["orders"][1]), 1)
            self.assertEqual(len(p["meeples"]), 1)
        self.assertEqual(len(g["deck"]), 80 - 7)
        # Placement anticlockwise from right of starter.
        self.assertEqual(g["placement"],
                         [(starter - 1) % 3, (starter - 2) % 3,
                          starter])

    def test_setup_4p(self):
        g = make_game(4, seed=5)
        self.assertEqual(len(g["deck"]), 80 - 9)
        self.assertEqual(len(g["placement"]), 4)
        self.assertEqual(g["placement"][0], (g["starter"] - 1) % 4)

    def test_setup_2p(self):
        g = make_game(2, seed=5)
        for p in g["players"]:
            self.assertEqual(len(p["meeples"]), 2)
        other = 1 - g["starter"]
        self.assertEqual(g["placement"],
                         [other, g["starter"], other, g["starter"]])

    def test_placement_no_shared_cell_and_ingredient(self):
        g = make_game(3, seed=5)
        idx = CR.actor_index(g)
        self.assertIsNone(CR.apply_action(g, idx, "place0"))  # ice
        idx2 = CR.actor_index(g)
        self.assertIsNotNone(CR.apply_action(g, idx2, "place0"))
        place_all(g, (5, 10))  # milk, milk
        self.assertEqual(g["step"], "move")
        self.assertEqual(g["current"], g["starter"])
        cups = [p["cups"][0] for p in g["players"]]
        self.assertIn(["ice"], cups)
        self.assertEqual(g["supply"]["ice"], 11)
        self.assertEqual(g["supply"]["milk"], 10)

    def test_placement_2p_two_cups(self):
        g = started(2, cells=(0, 3, 12, 15))
        for p in g["players"]:
            self.assertEqual(len(p["cups"][0]), 1)
            self.assertEqual(len(p["cups"][1]), 1)


class MovementTests(unittest.TestCase):
    def test_adjacency_and_collect(self):
        g = started(3)
        idx = g["current"]
        pos = g["players"][idx]["meeples"][0]
        far = (pos + 6) % 16
        if CR._adjacent(pos, far, False):
            far = (pos + 10) % 16
        self.assertIsNotNone(CR.apply_action(g, idx, f"step{far}"))
        target = CR.ORTH[pos][0]
        self.assertIsNone(CR.apply_action(g, idx, f"step{target}"))
        self.assertEqual(g["gained"], [CR.BOARD[target]])
        self.assertEqual(g["moves"], 1)

    def test_diagonal_needs_upgrade(self):
        g = started(3, cells=(5, 0, 15))
        idx = g["current"]
        g["players"][idx]["meeples"][0] = 5
        self.assertIsNotNone(CR.apply_action(g, idx, "step10"))
        g["players"][idx]["upgrades"][1] = True
        self.assertIsNone(CR.apply_action(g, idx, "step10"))

    def test_cannot_end_on_occupied_but_can_pass(self):
        g = started(3, cells=(0, 1, 15))
        idx = g["current"]
        # Put current on 0, another meeple on 1.
        for i, p in enumerate(g["players"]):
            p["meeples"][0] = 15 if i != idx else 0
        other = (idx + 1) % 3
        g["players"][other]["meeples"][0] = 1
        self.assertIsNone(CR.apply_action(g, idx, "step1"))  # pass over
        self.assertIsNotNone(CR.apply_action(g, idx, "endmove"))
        self.assertIsNone(CR.apply_action(g, idx, "step2"))
        self.assertIsNone(CR.apply_action(g, idx, "endmove"))

    def test_rush_extra_steps_and_undo(self):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["meeples"][0] = 0
        for cell in (1, 2, 3):
            self.assertIsNone(CR.apply_action(g, idx, f"step{cell}"))
        self.assertIsNotNone(CR.apply_action(g, idx, "step7"))
        p["rush"] = 2
        g["rush_supply"] -= 2
        self.assertIsNone(CR.apply_action(g, idx, "step7"))
        self.assertEqual(p["rush"], 1)
        self.assertIsNone(CR.apply_action(g, idx, "undo"))
        self.assertEqual(p["rush"], 2)
        self.assertEqual(p["meeples"][0], 3)
        self.assertEqual(g["moves"], 3)

    def test_must_move_at_least_one(self):
        g = started(3)
        self.assertIsNotNone(
            CR.apply_action(g, g["current"], "endmove"))

    def test_multiplier_stacking(self):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["meeples"][0] = 1  # caramel is cell 1... move to corner 0
        p["upgrades"] = [True, False, True, True]
        other = (idx + 1) % 3
        g["players"][other]["meeples"][0] = 0  # ice corner, occupied
        # Double Meeples x Double Corners = 4 ice (ice is not a
        # specialty ingredient, so no third double).
        self.assertIsNone(CR.apply_action(g, idx, "step0"))
        self.assertEqual(g["gained"], ["ice"] * 4)
        # Specialty double: caramel cell 1.
        self.assertIsNone(CR.apply_action(g, idx, "step1"))
        self.assertEqual(g["gained"][4:], ["caramel"] * 2)

    def test_supply_limit(self):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["meeples"][0] = 1
        p["upgrades"][2] = True  # double corners
        g["supply"]["ice"] = 1
        self.assertIsNone(CR.apply_action(g, idx, "step0"))
        self.assertEqual(g["gained"], ["ice"])
        self.assertEqual(g["supply"]["ice"], 0)


class PourTests(unittest.TestCase):
    def to_pour(self):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["meeples"][0] = 0
        p["cups"] = [["coffee"], [], []]
        self.assertIsNone(CR.apply_action(g, idx, "step1"))  # caramel
        self.assertIsNone(CR.apply_action(g, idx, "endmove"))
        self.assertEqual(g["step"], "pour")
        return g, idx, p

    def test_pour_and_unpour(self):
        g, idx, p = self.to_pour()
        self.assertIsNone(CR.apply_action(g, idx, "pour_caramel_1"))
        self.assertEqual(p["cups"][1], ["caramel"])
        self.assertIsNone(CR.apply_action(g, idx, "unpour_1_caramel"))
        self.assertEqual(g["gained"], ["caramel"])
        # Ingredients already in a cup cannot be taken back.
        self.assertIsNotNone(CR.apply_action(g, idx, "unpour_0_coffee"))

    def test_empty_cup_and_return_rest(self):
        g, idx, p = self.to_pour()
        coffee_supply = g["supply"]["coffee"]
        self.assertIsNone(CR.apply_action(g, idx, "empty0"))
        self.assertEqual(p["cups"][0], [])
        self.assertEqual(g["supply"]["coffee"], coffee_supply + 1)
        caramel_supply = g["supply"]["caramel"]
        self.assertIsNone(CR.apply_action(g, idx, "pourdone"))
        self.assertEqual(g["supply"]["caramel"], caramel_supply + 1)


class ProcessTests(unittest.TestCase):
    def to_process(self, specialty=False):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        # Ristretto (0) = coffee+steam; Iced Black Tea (9) specialty.
        cid = 9 if specialty else 0
        p["orders"] = [[cid], [], [], []]
        p["cups"] = [list(CR.CARDS[cid]["recipe"]), [], []]
        p["meeples"][0] = 0
        self.assertIsNone(CR.apply_action(g, idx, "step1"))
        self.assertIsNone(CR.apply_action(g, idx, "endmove"))
        self.assertIsNone(CR.apply_action(g, idx, "pourdone"))
        self.assertEqual(g["step"], "process")
        return g, idx, p

    def test_exact_match_completion(self):
        g, idx, p = self.to_process()
        self.assertIsNone(CR.apply_action(g, idx, "complete0_0_0"))
        self.assertEqual(p["completed"], [0])
        self.assertEqual(p["cups"][0], [])
        # Turn ended: flow of time + next player.
        self.assertEqual(g["current"], (idx + 1) % 3)

    def test_specialty_gives_rush(self):
        g, idx, p = self.to_process(specialty=True)
        self.assertIsNone(CR.apply_action(g, idx, "complete0_0_0"))
        self.assertEqual(p["rush"], 1)

    def test_too_many_orders_next_two(self):
        g, idx, p = self.to_process()
        before = [len(g["players"][(idx + k) % 3]["orders"][0])
                  for k in (1, 2)]
        deck_before = len(g["deck"])
        self.assertIsNone(CR.apply_action(g, idx, "complete0_0_0"))
        after = [len(g["players"][(idx + k) % 3]["orders"][0])
                 for k in (1, 2)]
        self.assertEqual(after, [before[0] + 1, before[1] + 1])
        self.assertEqual(len(g["deck"]), deck_before - 2)

    def test_too_many_orders_deck_out_closes(self):
        g, idx, p = self.to_process()
        g["deck"] = [1]  # only one card left for two recipients
        self.assertIsNone(CR.apply_action(g, idx, "complete0_0_0"))
        self.assertTrue(g["closed"])
        # Left player took it first.
        self.assertIn(1, g["players"][(idx + 1) % 3]["orders"][0])

    def test_no_completion_without_exact_match(self):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["orders"] = [[0], [], [], []]
        p["cups"] = [["coffee"], [], []]  # missing steam
        p["meeples"][0] = 0
        CR.apply_action(g, idx, "step1")
        CR.apply_action(g, idx, "endmove")
        CR.apply_action(g, idx, "pourdone")
        # No process step: turn already ended.
        self.assertEqual(g["current"], (idx + 1) % 3)
        self.assertEqual(p["completed"], [])


class FlowTests(unittest.TestCase):
    def end_turn_no_completion(self, g, idx):
        p = g["players"][idx]
        p["cups"] = [[], [], []]
        p["meeples"][0] = 0
        # Keep other meeples out of the way.
        for i, q in enumerate(g["players"]):
            if i != idx:
                q["meeples"] = [15] * len(q["meeples"])
        g["step"] = "move"
        g["current"] = idx
        CR._reset_turn(g)
        assert CR.apply_action(g, idx, "step1") is None
        assert CR.apply_action(g, idx, "endmove") is None
        assert CR.apply_action(g, idx, "pourdone") is None

    def test_flow_of_time_penalties_and_rush(self):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["orders"] = [[1], [2], [3], [4, 5]]
        self.end_turn_no_completion(g, idx)
        self.assertEqual(p["penalties"], 2)
        self.assertEqual(p["rush"], 2)
        self.assertEqual(p["orders"], [[], [1], [2], [3]])

    def test_five_penalties_close_and_equal_turns(self):
        g = started(3, cells=(0, 6, 15))
        starter = g["starter"]
        # Starter reaches 5 penalties: others still get their turn,
        # game ends after player right of starter.
        p = g["players"][starter]
        p["penalties"] = 4
        p["orders"] = [[], [], [], [4]]
        self.end_turn_no_completion(g, starter)
        self.assertTrue(g["closed"])
        self.assertEqual(g["phase"], "play")
        self.assertEqual(g["current"], (starter + 1) % 3)
        for k in (1, 2):
            idx = (starter + k) % 3
            g["players"][idx]["orders"] = [[], [], [], []]
            self.end_turn_no_completion(g, idx)
        self.assertEqual(g["phase"], "game_end")
        self.assertTrue(g["winners"])

    def test_right_of_starter_trigger_ends_immediately(self):
        g = started(3, cells=(0, 6, 15))
        last = (g["starter"] - 1) % 3
        p = g["players"][last]
        p["penalties"] = 5
        p["orders"] = [[], [], [], [4]]
        self.end_turn_no_completion(g, last)
        self.assertEqual(g["phase"], "game_end")

    def test_2p_flow_draws_and_too_many_other_only(self):
        g = started(2, cells=(0, 3, 12, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["orders"] = [[0], [], [], []]
        p["cups"] = [["coffee", "steam"], [], []]
        other_before = len(g["players"][1 - idx]["orders"][0])
        p["meeples"] = [0, 5]
        g["players"][1 - idx]["meeples"] = [10, 15]
        CR.apply_action(g, idx, "step1")
        CR.apply_action(g, idx, "endmove")
        CR.apply_action(g, idx, "pourdone")
        self.assertEqual(g["step"], "process")
        CR.apply_action(g, idx, "complete0_0_0")
        # Other player drew 1 (Too Many Orders); own tab 1 refilled
        # by the 2p Flow of Time draw.
        self.assertEqual(len(g["players"][1 - idx]["orders"][0]),
                         other_before + 1)
        self.assertEqual(len(p["orders"][0]), 1)

    def test_2p_flow_draw_depleting_deck_closes(self):
        g = started(2, cells=(0, 3, 12, 15))
        idx = g["current"]
        g["deck"] = [7]
        g["players"][idx]["orders"] = [[], [], [], []]
        # Move one meeple and end the turn with no completions.
        g["players"][idx]["meeples"] = [0, 5]
        g["players"][1 - idx]["meeples"] = [10, 15]
        g["players"][idx]["cups"] = [[], [], []]
        CR.apply_action(g, idx, "step1")
        CR.apply_action(g, idx, "endmove")
        CR.apply_action(g, idx, "pourdone")
        self.assertTrue(g["closed"])
        self.assertEqual(len(g["players"][idx]["orders"][0]), 1)


class UpgradeTests(unittest.TestCase):
    def test_activation_cost_and_repeat(self):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["completed"] = [0, 1, 2]
        self.assertIsNone(CR.apply_action(g, idx, "upgrade1"))
        self.assertTrue(p["upgrades"][1])
        self.assertEqual(p["completed"], [])
        self.assertEqual(len(g["discard"]), 3)
        # Cannot activate again without 3 more completed.
        self.assertIsNotNone(CR.apply_action(g, idx, "upgrade0"))
        p["completed"] = [3, 4, 5]
        self.assertIsNone(CR.apply_action(g, idx, "upgrade0"))
        self.assertTrue(p["upgrades"][0])

    def test_no_activation_after_moving(self):
        g = started(3, cells=(0, 6, 15))
        idx = g["current"]
        p = g["players"][idx]
        p["completed"] = [0, 1, 2]
        p["meeples"][0] = 0
        CR.apply_action(g, idx, "step1")
        self.assertIsNotNone(CR.apply_action(g, idx, "upgrade1"))


class ScoringTests(unittest.TestCase):
    def test_score_and_tiebreaks(self):
        g = make_game(3, seed=2)
        a, b, c = g["players"]
        a["completed"] = [0, 1, 2]
        a["upgrades"] = [True, False, False, False]
        a["penalties"] = 1
        self.assertEqual(CR.score(a), 3 + 2 - 1)
        b["completed"] = [0, 1, 2, 3]
        b["rush"] = 5
        c["completed"] = [0, 1, 2, 3]
        c["rush"] = 2
        # a=4, b=4, c=4: most completed b/c, then most Rush b.
        self.assertEqual(CR._winners(g), [b["name"]])
        c["rush"] = 5
        self.assertEqual(sorted(CR._winners(g)),
                         sorted([b["name"], c["name"]]))


class NpcTests(unittest.TestCase):
    def test_npc_full_game_2p(self):
        g = make_game(2, seed=11, npcs=(0, 1))
        CR.autoplay_npcs(g, rng=random.Random(11))
        self.assertEqual(g["phase"], "game_end")
        self.assertTrue(g["winners"])

    def test_npc_full_game_4p(self):
        g = make_game(4, seed=12, npcs=(0, 1, 2, 3))
        CR.autoplay_npcs(g, rng=random.Random(12))
        self.assertEqual(g["phase"], "game_end")
        self.assertTrue(g["winners"])

    def test_npc_replay_frames(self):
        g = make_game(2, seed=13, npcs=(0, 1))
        frames = []
        CR.autoplay_npcs(g, rng=random.Random(13),
                         on_step=lambda game: frames.append(
                             CR.state_for_player(game, -1)))
        self.assertGreater(len(frames), 10)
        self.assertEqual(frames[-1]["phase"], "game_end")

    def test_state_for_player_shape(self):
        g = started(3)
        board = CR.state_for_player(g, 0)
        self.assertEqual(board["phase"], "play")
        self.assertEqual(len(board["players"]), 3)
        self.assertTrue(board["pending_options"])
        self.assertIn("cards", board)


if __name__ == "__main__":
    unittest.main()
