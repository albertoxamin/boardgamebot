"""Love Letter engine tests (FB-0335)."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", ".."))
import loveletter as LL


def make_game(n=3, seed=1):
    g = LL.new_game(-1, 100, "A")
    for i in range(1, n):
        g["players"].append(LL.new_player(100 + i, chr(65 + i)))
    assert LL.start_game(g, rng=random.Random(seed)) is None
    return g


def rig(g, hands, deck, current=0, discards=None, tokens=None,
        protected=None, burned=None, faceup=None):
    """Force a mid-round position; current player has 2 cards."""
    g["phase"] = "play"
    g["step"] = "play"
    g["current"] = current
    g["deck"] = list(deck)          # pop() draws from the end
    g["burned"] = list(burned if burned is not None else [1])
    g["faceup_burn"] = list(faceup or [])
    g["peeks"] = []
    g["pending_card"] = None
    g["pending_target"] = None
    for i, p in enumerate(g["players"]):
        p["hand"] = list(hands[i])
        p["discard"] = list((discards or {}).get(i, []))
        p["tokens"] = (tokens or {}).get(i, 0)
        p["in_round"] = True
        p["protected"] = bool((protected or {}).get(i))
    return g


def act(g, choice):
    err = LL.apply_action(g, g["current"], choice,
                          rng=random.Random(7))
    assert err is None, (choice, err)
    return g


class TestDeckAndSetup(unittest.TestCase):
    def test_deck_composition(self):
        deck = LL.full_deck()
        self.assertEqual(len(deck), 21)
        for v, (_, copies, _) in LL.CARDS.items():
            self.assertEqual(deck.count(v), copies, v)

    def test_setup_counts(self):
        for n, faceup in ((2, 3), (3, 0), (6, 0)):
            g = make_game(n)
            self.assertEqual(len(g["burned"]), 1)
            self.assertEqual(len(g["faceup_burn"]), faceup)
            # starter drew: 2 cards, others 1
            self.assertEqual(len(g["players"][0]["hand"]), 2)
            for p in g["players"][1:]:
                self.assertEqual(len(p["hand"]), 1)
            total = (len(g["deck"]) + 1 + faceup
                     + sum(len(p["hand"]) for p in g["players"]))
            self.assertEqual(total, 21)

    def test_tokens_to_win(self):
        self.assertEqual(LL.TOKENS_TO_WIN,
                         {2: 6, 3: 5, 4: 4, 5: 3, 6: 3})

    def test_start_needs_two(self):
        g = LL.new_game(-1, 1, "A")
        self.assertIsNotNone(LL.start_game(g))


class TestPlayRules(unittest.TestCase):
    def test_countess_forced_with_king_or_prince(self):
        for other in (7, 5):
            g = rig(make_game(3), [[8, other], [2], [3]], [1, 1])
            ids = [o["id"] for o in LL.pending_options(g)]
            self.assertEqual(ids, ["play_0"])
        g = rig(make_game(3), [[8, 2], [2], [3]], [1, 1])
        self.assertEqual(len(LL.pending_options(g)), 2)

    def test_playing_princess_knocks_out(self):
        g = rig(make_game(3), [[9, 2], [3], [4]], [1, 1, 1])
        act(g, "play_0")
        self.assertFalse(g["players"][0]["in_round"])
        self.assertEqual(g["players"][0]["discard"], [9, 2])
        self.assertEqual(g["current"], 1)
        self.assertEqual(len(g["players"][1]["hand"]), 2)

    def test_handmaid_protects_until_next_turn(self):
        g = rig(make_game(3), [[4, 2], [1], [5]], [1, 6, 6, 3])
        act(g, "play_0")                    # A protected
        self.assertTrue(g["players"][0]["protected"])
        act(g, "play_0")                    # B plays Guard
        targets = [o["id"] for o in LL.pending_options(g)]
        self.assertEqual(targets, ["target_2"])   # A not offered
        act(g, "target_2")
        act(g, "guess_9")                   # wrong, C stays
        self.assertEqual(g["current"], 2)
        act(g, "play_0")                    # C Prince -> A? no,
        # A still protected during C's turn
        targets = [o["id"] for o in LL.pending_options(g)]
        self.assertNotIn("target_0", targets)
        act(g, "target_2")                  # Prince self
        self.assertEqual(g["current"], 0)
        self.assertFalse(g["players"][0]["protected"])

    def test_no_target_no_effect(self):
        g = rig(make_game(2), [[2, 3], [4]], [1, 1],
                protected={1: True})
        act(g, "play_0")                    # Priest, B protected
        self.assertEqual(g["current"], 1)
        self.assertEqual(g["peeks"], [])

    def test_wrong_actor_and_bad_choice_rejected(self):
        g = make_game(3)
        self.assertIsNotNone(LL.apply_action(g, 1, "play_0"))
        self.assertIsNotNone(LL.apply_action(g, 0, "guess_9"))
        self.assertIsNotNone(LL.apply_action(g, 0, "nonsense"))


class TestCardEffects(unittest.TestCase):
    def test_guard_hit_and_miss_and_no_guard_guess(self):
        g = rig(make_game(3), [[1, 2], [9], [3]], [4, 4, 4])
        act(g, "play_0"); act(g, "target_1")
        guesses = [o["id"] for o in LL.pending_options(g)]
        self.assertNotIn("guess_1", guesses)
        self.assertIn("guess_0", guesses)
        act(g, "guess_9")
        self.assertFalse(g["players"][1]["in_round"])
        self.assertEqual(g["players"][1]["discard"], [9])

        g = rig(make_game(3), [[1, 2], [3], [4]], [4, 4, 4])
        act(g, "play_0"); act(g, "target_1"); act(g, "guess_9")
        self.assertTrue(g["players"][1]["in_round"])

    def test_priest_peek_is_private(self):
        g = rig(make_game(3), [[2, 3], [9], [4]], [4, 4, 4])
        act(g, "play_0"); act(g, "target_1")
        mine = LL.state_for_player(g, 0)
        theirs = LL.state_for_player(g, 1)
        spec = LL.state_for_player(g, -1)
        self.assertEqual(mine["peeks"][0]["card"], 9)
        self.assertEqual(theirs["peeks"], [])
        self.assertEqual(spec["peeks"], [])
        self.assertEqual(spec["players"][1]["hand"], [])
        self.assertNotIn("9 Princess", " ".join(g["events"]))

    def test_baron_lower_out_tie_nothing(self):
        g = rig(make_game(3), [[3, 8], [2], [4]], [4, 4, 4])
        act(g, "play_0"); act(g, "target_1")
        self.assertFalse(g["players"][1]["in_round"])
        g = rig(make_game(3), [[3, 2], [2], [4]], [4, 4, 4])
        act(g, "play_0"); act(g, "target_1")
        self.assertTrue(all(p["in_round"] for p in g["players"]))
        g = rig(make_game(3), [[3, 2], [9], [4]], [4, 4, 4])
        act(g, "play_0"); act(g, "target_1")
        self.assertFalse(g["players"][0]["in_round"])

    def test_prince_self_princess_and_burned_draw(self):
        g = rig(make_game(3), [[5, 9], [2], [3]], [4, 4])
        act(g, "play_0"); act(g, "target_0")
        self.assertFalse(g["players"][0]["in_round"])
        # empty deck: target draws the burned card
        g = rig(make_game(3), [[5, 2], [3], [4]], [],
                burned=[6])
        act(g, "play_0"); act(g, "target_1")
        # deck now empty -> showdown, B's burned 6 wins the round
        self.assertEqual(g["players"][1]["tokens"], 1)
        self.assertEqual(g["round"], 2)

    def test_king_trades(self):
        g = rig(make_game(3), [[7, 2], [9], [4]], [4, 4, 4])
        act(g, "play_0"); act(g, "target_1")
        self.assertEqual(g["players"][0]["hand"], [9])
        self.assertEqual(g["players"][1]["hand"], [2, 4])  # +draw

    def test_chancellor_keep_and_bottom_order(self):
        # deck pop order: 9 then 6 drawn; hand [2, 9, 6]
        g = rig(make_game(3), [[6, 2], [3], [4]], [1, 6, 9])
        act(g, "play_0")
        self.assertEqual(g["players"][0]["hand"], [2, 9, 6])
        self.assertEqual(g["step"], "chancellor_keep")
        act(g, "keep_1")                    # keep Princess
        self.assertEqual(g["step"], "chancellor_bottom")
        ids = [o["id"] for o in LL.pending_options(g)]
        self.assertEqual(ids, ["bottom_1", "bottom_2"])
        act(g, "bottom_2")                  # 6 bottom-most, then 2
        self.assertEqual(g["players"][0]["hand"], [9])
        self.assertEqual(g["deck"], [6, 2])  # B drew the 1

    def test_chancellor_short_deck(self):
        g = rig(make_game(3), [[6, 2], [3], [4]], [9])
        act(g, "play_0")
        self.assertEqual(g["players"][0]["hand"], [2, 9])
        act(g, "keep_1")
        self.assertEqual(g["deck"], [])  # B drew the bottomed 2
        self.assertEqual(g["players"][1]["hand"], [3, 2])
        self.assertEqual(g["current"], 1)
        g = rig(make_game(3), [[6, 2], [3], [4]], [])
        act(g, "play_0")                    # deck empty: round
        # ends in showdown after the Chancellor fizzles
        self.assertEqual(g["round"], 2)


class TestRoundAndGameEnd(unittest.TestCase):
    def test_last_standing_and_spy_token(self):
        g = rig(make_game(3), [[1, 2], [9], [3]], [4, 4],
                discards={0: [0], 2: []})
        g["players"][2]["in_round"] = False
        g["players"][2]["hand"] = []
        act(g, "play_0"); act(g, "target_1"); act(g, "guess_9")
        # A wins round (+1) and sole surviving Spy (+1)
        self.assertEqual(g["players"][0]["tokens"], 2)
        self.assertEqual(g["round"], 2)

    def test_spy_no_token_if_two_survive(self):
        # Both A and B discarded a Spy and both survive: no bonus.
        g = rig(make_game(3), [[0, 2], [9], [3]], [],
                discards={1: [0]})
        act(g, "play_0")                    # A plays Spy, showdown
        self.assertEqual(g["players"][0]["tokens"], 0)
        self.assertEqual(g["players"][1]["tokens"], 1)  # round only

    def test_showdown_highest_and_discard_tiebreak(self):
        # A plays Spy, deck empties -> showdown B 9 vs C 3 vs A 2
        g = rig(make_game(3), [[0, 2], [9], [3]], [])
        act(g, "play_0")
        self.assertEqual(g["players"][1]["tokens"], 1)
        self.assertEqual(g["round"], 2)
        self.assertEqual(g["current"], 1)   # winner starts
        # tied hands: discard sum decides
        g = rig(make_game(3), [[0, 8], [8], [3]], [],
                discards={0: [6, 5], 1: [1]})
        act(g, "play_0")
        # round win + sole surviving Spy bonus
        self.assertEqual(g["players"][0]["tokens"], 2)
        self.assertEqual(g["players"][1]["tokens"], 0)
        # still tied: shared token
        g = rig(make_game(3), [[0, 8], [8], [3]], [],
                discards={0: [1], 1: [1]})
        act(g, "play_0")
        self.assertEqual(g["players"][0]["tokens"], 2)  # +Spy
        self.assertEqual(g["players"][1]["tokens"], 1)

    def test_game_end_at_token_target(self):
        g = rig(make_game(2), [[1, 2], [9]], [4, 4],
                tokens={0: 5})
        act(g, "play_0"); act(g, "target_1"); act(g, "guess_9")
        self.assertEqual(g["phase"], "game_end")
        self.assertEqual(g["winners"], ["A"])


class TestPrivacyAndNpc(unittest.TestCase):
    def test_state_hides_hands_and_deck(self):
        g = make_game(4)
        for viewer in range(4):
            s = LL.state_for_player(g, viewer)
            for i, p in enumerate(s["players"]):
                if i == viewer:
                    self.assertTrue(p["hand"])
                else:
                    self.assertEqual(p["hand"], [])
                    self.assertEqual(p["hand_count"],
                                     len(g["players"][i]["hand"]))
            self.assertNotIn("deck", s)
            self.assertNotIn("burned", s)
        spec = LL.state_for_player(g, -1)
        self.assertTrue(all(not p["hand"] for p in spec["players"]))
        self.assertEqual(spec["pending_options"], [])

    def test_npc_full_games_finish(self):
        for n in (2, 3, 6):
            for seed in range(5):
                g = LL.new_game(-1, 1, "H")
                for i in range(1, n):
                    p = LL.new_player(-100 - i, f"NPC{i}")
                    p["npc"] = True
                    g["players"].append(p)
                g["players"][0]["npc"] = True
                LL.start_game(g, rng=random.Random(seed))
                LL.autoplay_npcs(g, rng=random.Random(seed + 99))
                self.assertEqual(g["phase"], "game_end",
                                 (n, seed, g["round"]))
                self.assertEqual(len(g["winners"]), 1)

    def test_render_text_no_hidden_cards(self):
        g = rig(make_game(3), [[2, 9], [8], [3]], [4, 4])
        text = LL.render_text(g)
        self.assertIn("Love Letter", text)
        self.assertNotIn("Princess", text)


if __name__ == "__main__":
    unittest.main()
