"""Point Salad engine tests (FB-0307)."""
import os
import random
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import pointsalad as PS


def make_game(n=2, seed=7, npcs=()):
    g = PS.new_game(-100, 42, "Ada")
    for i in range(1, n):
        g["players"].append(PS.new_player(42 + i, f"P{i}"))
    for i in npcs:
        g["players"][i]["npc"] = True
    assert PS.start_game(g, random.Random(seed)) is None
    return g


def card(veggie, index):
    return PS.VEGGIES.index(veggie) * 18 + (index - 1)


def counts(**kw):
    base = {veg: 0 for veg in PS.VEGGIES}
    base.update(kw)
    return base


class DeckTests(unittest.TestCase):
    def test_108_cards_18_per_veggie(self):
        self.assertEqual(len(PS.CARDS), 108)
        self.assertEqual(Counter(c["veggie"] for c in PS.CARDS.values()),
                         Counter({veg: 18 for veg in PS.VEGGIES}))
        for veg in PS.VEGGIES:
            indexes = sorted(c["index"] for c in PS.CARDS.values()
                             if c["veggie"] == veg)
            self.assertEqual(indexes, list(range(1, 19)))

    def test_scoring_conditions_are_unique(self):
        seen = {(c["kind"], str(c["params"]))
                for c in PS.CARDS.values()}
        self.assertEqual(len(seen), 108)

    def test_known_cards_from_bga_material(self):
        # Cabbage side: missing type; carrot pair; lettuce/carrot/
        # onion triplet.  Tomato side: complete set, most onions.
        self.assertEqual(PS.CARDS[card("cabbage", 1)]["kind"], "missing")
        self.assertEqual(PS.CARDS[card("cabbage", 13)]["params"],
                         [["carrot", "carrot"]])
        self.assertEqual(PS.CARDS[card("cabbage", 18)]["params"],
                         [["lettuce", "carrot", "onion"]])
        self.assertEqual(PS.CARDS[card("tomato", 1)]["kind"],
                         "complete_set")
        self.assertEqual(PS.CARDS[card("tomato", 3)]["params"],
                         ["onion"])
        self.assertEqual(PS.CARDS[card("pepper", 12)]["label"],
                         "4/🍃 -2/🍅 -2/🥬")


class SetupTests(unittest.TestCase):
    def test_setup_per_player_count(self):
        for n, per_veggie in PS.PER_VEGGIE.items():
            g = make_game(n, seed=n)
            total = per_veggie * 6
            self.assertEqual(PS.remaining(g), total)
            self.assertEqual([len(p) for p in g["piles"]],
                             [total // 3 - 2] * 3)
            market = [cid for _, _, cid in PS.market_cards(g)]
            self.assertEqual(len(market), 6)
            held = market + [cid for pile in g["piles"] for cid in pile]
            self.assertEqual(len(set(held)), total)
            self.assertEqual(
                Counter(PS.CARDS[cid]["veggie"] for cid in held),
                Counter({veg: per_veggie for veg in PS.VEGGIES}))
            self.assertEqual(g["phase"], "play")
            self.assertEqual(g["step"], "draft")
            self.assertEqual(g["current"], g["starter"])

    def test_start_rejects_wrong_player_counts(self):
        g = PS.new_game(-100, 42, "Ada")
        self.assertIsNotNone(PS.start_game(g))
        for i in range(6):
            g["players"].append(PS.new_player(50 + i, f"P{i}"))
        self.assertIsNotNone(PS.start_game(g))


class DraftTests(unittest.TestCase):
    def test_take_point_card_then_flip_step(self):
        g = make_game(2)
        idx = g["current"]
        top = g["piles"][1][-1]
        self.assertIsNone(PS.apply_action(g, idx, "point1",
                                          rng=random.Random(1)))
        self.assertEqual(g["players"][idx]["points"], [top])
        self.assertEqual(g["step"], "flip")
        self.assertIsNone(PS.apply_action(g, idx, "endturn"))
        self.assertEqual(g["current"], 1 - idx)
        self.assertEqual(g["step"], "draft")

    def test_take_two_veggies_refills_market(self):
        g = make_game(3)
        idx = g["current"]
        before = PS.remaining(g)
        first = g["market"][0][0]
        second = g["market"][2][1]
        self.assertIsNone(PS.apply_action(g, idx, "veg0_0"))
        self.assertEqual(g["picked"], [[0, 0]])
        # Cannot switch to a point card after picking a veggie.
        self.assertIsNotNone(PS.apply_action(g, idx, "point0"))
        self.assertIsNone(PS.apply_action(g, idx, "veg2_1",
                                          rng=random.Random(2)))
        self.assertEqual(sorted(g["players"][idx]["veggies"]),
                         sorted([first, second]))
        self.assertEqual(len(PS.market_cards(g)), 6)
        self.assertEqual(PS.remaining(g), before - 2)

    def test_unpick_veggie(self):
        g = make_game(2)
        idx = g["current"]
        PS.apply_action(g, idx, "veg1_0")
        PS.apply_action(g, idx, "veg1_0")
        self.assertEqual(g["picked"], [])
        self.assertIsNone(PS.apply_action(g, idx, "point0"))

    def test_wrong_player_and_bad_actions_rejected(self):
        g = make_game(2)
        other = 1 - g["current"]
        self.assertIsNotNone(PS.apply_action(g, other, "point0"))
        self.assertIsNotNone(PS.apply_action(g, g["current"], "veg9_9"))
        self.assertIsNotNone(PS.apply_action(g, g["current"], "flip0"))
        self.assertIsNotNone(PS.apply_action(g, g["current"], "endturn"))

    def test_flip_point_card_into_veggie(self):
        g = make_game(2)
        idx = g["current"]
        cid = card("tomato", 3)  # most onions, tomato on the back
        g["players"][idx]["points"] = [cid]
        PS.apply_action(g, idx, "point0")
        self.assertEqual(g["step"], "flip")
        self.assertIsNone(PS.apply_action(g, idx, f"flip{cid}"))
        self.assertNotIn(cid, g["players"][idx]["points"])
        self.assertIn(cid, g["players"][idx]["veggies"])
        self.assertEqual(PS.player_counts(g, idx)["tomato"], 1)
        self.assertEqual(g["current"], 1 - idx)

    def test_no_flip_step_without_point_cards(self):
        g = make_game(2)
        idx = g["current"]
        PS.apply_action(g, idx, "veg0_0")
        PS.apply_action(g, idx, "veg0_1", rng=random.Random(3))
        self.assertEqual(g["current"], 1 - idx)
        self.assertEqual(g["step"], "draft")

    def test_last_market_veggie_taken_singly(self):
        g = make_game(2)
        idx = g["current"]
        g["piles"] = [[], [], []]
        g["market"] = [[card("carrot", 1), None], [None, None],
                       [None, None]]
        self.assertIsNone(PS.apply_action(g, idx, "veg0_0"))
        self.assertEqual(g["players"][idx]["veggies"],
                         [card("carrot", 1)])
        self.assertEqual(g["phase"], "game_end")


class RefillTests(unittest.TestCase):
    def test_empty_pile_split_from_largest_bottom_half(self):
        g = make_game(2)
        idx = g["current"]
        g["piles"] = [[card("cabbage", 1)],
                      [card("carrot", i) for i in range(1, 9)],
                      [card("lettuce", i) for i in range(1, 5)]]
        top_before = g["piles"][1][-1]
        # Taking the last card of pile 0 splits pile 1 (8 cards):
        # its bottom 4 move over, its top stays.
        PS.apply_action(g, idx, "point0", rng=random.Random(4))
        self.assertEqual(g["piles"][0],
                         [card("carrot", i) for i in range(1, 5)])
        self.assertEqual(g["piles"][1],
                         [card("carrot", i) for i in range(5, 9)])
        self.assertEqual(g["piles"][1][-1], top_before)

    def test_no_split_when_largest_pile_has_one_card(self):
        g = make_game(2)
        idx = g["current"]
        g["piles"] = [[card("cabbage", 1)], [card("carrot", 1)], []]
        g["market"] = [[card("onion", 1), card("onion", 2)],
                       [card("pepper", 1), card("pepper", 2)],
                       [card("tomato", 1), card("tomato", 2)]]
        PS.apply_action(g, idx, "point0", rng=random.Random(4))
        self.assertEqual(g["piles"][0], [])
        self.assertEqual(g["piles"][1], [card("carrot", 1)])

    def test_market_refill_uses_column_pile(self):
        g = make_game(2)
        idx = g["current"]
        g["piles"] = [[card("cabbage", 1)], [card("carrot", 1)],
                      [card("lettuce", 1), card("lettuce", 2)]]
        g["market"] = [[card("onion", 1), card("onion", 2)],
                       [card("pepper", 1), card("pepper", 2)],
                       [card("tomato", 1), card("tomato", 2)]]
        PS.apply_action(g, idx, "veg2_0")
        PS.apply_action(g, idx, "veg2_1", rng=random.Random(5))
        # Column 2 refilled from its own pile (top first).
        self.assertEqual(g["market"][2],
                         [card("lettuce", 2), card("lettuce", 1)])


class ScoringTests(unittest.TestCase):
    def test_per_veggie_combinations(self):
        # 3/carrot -2/onion with 5 carrots, 3 onions = 9 (rulebook).
        cid = card("cabbage", 8)
        self.assertEqual(
            PS.score_card(cid, counts(carrot=5, onion=3)), 9)
        # 4/lettuce -2/tomato -2/cabbage.
        cid = card("pepper", 12)
        self.assertEqual(PS.score_card(
            cid, counts(lettuce=3, tomato=2, cabbage=1)), 6)
        # 2/onion alone.
        self.assertEqual(PS.score_card(card("tomato", 5),
                                       counts(onion=4)), 8)

    def test_pairs_and_triplets(self):
        self.assertEqual(PS.score_card(card("cabbage", 13),
                                       counts(carrot=5)), 10)
        self.assertEqual(PS.score_card(card("cabbage", 14),
                                       counts(lettuce=3, onion=2)), 10)
        self.assertEqual(PS.score_card(card("cabbage", 16),
                                       counts(carrot=7)), 16)
        # Rulebook example: tomato+lettuce+carrot sets.
        self.assertEqual(PS.score_card(
            card("pepper", 18),
            counts(tomato=2, lettuce=3, carrot=5)), 16)

    def test_specials(self):
        self.assertEqual(PS.score_card(
            card("cabbage", 1), counts(carrot=2, tomato=1)), 20)
        self.assertEqual(PS.score_card(
            card("carrot", 1),
            counts(carrot=5, lettuce=3, onion=3, tomato=2)), 15)
        self.assertEqual(PS.score_card(
            card("onion", 1),
            counts(carrot=5, lettuce=3, onion=1, tomato=2)), 9)
        self.assertEqual(PS.score_card(
            card("tomato", 1),
            counts(cabbage=2, carrot=3, lettuce=2, onion=4,
                   pepper=2, tomato=5)), 24)
        self.assertEqual(PS.score_card(card("tomato", 1),
                                       counts(carrot=9)), 0)

    def test_even_odd(self):
        cid = card("cabbage", 2)  # even/odd carrots
        self.assertEqual(PS.score_card(cid, counts()), 0)
        self.assertEqual(PS.score_card(cid, counts(carrot=4)), 7)
        self.assertEqual(PS.score_card(cid, counts(carrot=3)), 3)

    def test_most_and_fewest_include_ties_and_zero(self):
        most_onions = card("tomato", 3)
        self.assertEqual(PS.score_card(
            most_onions, counts(onion=5),
            [counts(onion=5), counts(onion=3)]), 10)
        self.assertEqual(PS.score_card(
            most_onions, counts(onion=5), [counts(onion=6)]), 0)
        fewest_onions = card("tomato", 4)
        self.assertEqual(PS.score_card(
            fewest_onions, counts(), [counts(onion=2)]), 7)
        self.assertEqual(PS.score_card(
            fewest_onions, counts(onion=1), [counts()]), 0)

    def test_total_comparisons(self):
        lowest = card("lettuce", 1)
        highest = card("pepper", 1)
        mine = counts(carrot=3)
        self.assertEqual(PS.score_card(lowest, mine,
                                       [counts(carrot=3)]), 7)
        self.assertEqual(PS.score_card(lowest, mine,
                                       [counts(carrot=2)]), 0)
        self.assertEqual(PS.score_card(highest, mine,
                                       [counts(carrot=3)]), 10)
        self.assertEqual(PS.score_card(highest, mine,
                                       [counts(carrot=4)]), 0)

    def test_rulebook_example_total(self):
        # 5 carrots, 2 tomatoes, 3 lettuce, 3 onions, 1 cabbage and
        # the five rulebook point cards score 60 in total.
        g = make_game(2)
        p = g["players"][0]
        p["veggies"] = ([card("carrot", i) for i in range(1, 6)]
                        + [card("tomato", 1), card("tomato", 2)]
                        + [card("lettuce", i) for i in range(1, 4)]
                        + [card("onion", i) for i in range(1, 4)]
                        + [card("cabbage", 1)])
        p["points"] = [card("pepper", 18),   # tomato+lettuce+carrot
                       card("cabbage", 13),  # carrot pairs
                       card("cabbage", 8),   # 3/carrot -2/onion
                       card("tomato", 3),    # most onions
                       card("carrot", 1)]    # type with at least 3
        g["players"][1]["veggies"] = [card("onion", 5)]
        self.assertEqual(PS.score(g, 0), 60)

    def test_tie_goes_to_later_in_turn_order(self):
        g = make_game(3)
        g["starter"] = 1
        for p in g["players"]:
            p["points"] = []
            p["veggies"] = []
        winners, winner = PS._winners(g)
        # All tied on 0: turn order 1, 2, 0 - player 0 played last.
        self.assertEqual(winner, 0)
        self.assertEqual(winners, ["Ada"])


class NpcTests(unittest.TestCase):
    def test_npc_full_games_all_player_counts(self):
        for n in range(2, 7):
            for seed in range(5):
                g = make_game(n, seed=seed,
                              npcs=tuple(range(n)))
                PS.autoplay_npcs(g, rng=random.Random(seed + 100))
                self.assertEqual(g["phase"], "game_end", (n, seed))
                held = sum(len(p["points"]) + len(p["veggies"])
                           for p in g["players"])
                self.assertEqual(held, PS.PER_VEGGIE[n] * 6)
                self.assertEqual(len(g["winners"]), 1)

    def test_npc_replay_frames(self):
        g = make_game(2, npcs=(1,))
        g["starter"] = g["current"] = 0
        # Human drafts a point card and ends; NPC turn ticks.
        PS.apply_action(g, 0, "point0", rng=random.Random(1))
        PS.apply_action(g, 0, "endturn")
        frames = []
        PS.autoplay_npcs(
            g, rng=random.Random(2),
            on_step=lambda gg: frames.append(
                PS.state_for_player(gg, 0)))
        self.assertGreaterEqual(len(frames), 3)
        self.assertEqual(frames[0]["actor"], 1)
        self.assertEqual(frames[-1]["actor"], 0)

    def test_state_for_player_hides_pile_order(self):
        g = make_game(4)
        board = PS.state_for_player(g, 0)
        visible = set(board["cards"])
        for pile in g["piles"]:
            for cid in pile[:-1]:
                self.assertNotIn(str(cid), visible)
            self.assertIn(str(pile[-1]), visible)
        self.assertEqual([p["count"] for p in board["piles"]],
                         [len(p) for p in g["piles"]])
        self.assertTrue(board["pending_options"])


if __name__ == "__main__":
    unittest.main()
