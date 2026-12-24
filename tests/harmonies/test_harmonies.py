"""Harmonies engine tests (FB-0328/0329)."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import harmonies as H


def make_game(n=2, seed=7, side="A", pulse=False, crescendo=False,
              npcs=()):
    g = H.new_game(-100, 42, "Ada")
    for i in range(1, n):
        g["players"].append(H.new_player(42 + i, f"P{i}"))
    for i in npcs:
        g["players"][i]["npc"] = True
    assert H.set_option(g, "crescendo", crescendo) is None
    assert H.set_option(g, "pulse", pulse) is None
    assert H.set_option(g, "side", side) is None
    assert H.start_game(g, random.Random(seed)) is None
    return g


def act(g, action):
    err = H.apply_action(g, H.actor_index(g), action,
                         rng=random.Random(1))
    assert err is None, f"{action}: {err}"


class LobbyTests(unittest.TestCase):
    def test_toggle_side_cycles_and_crescendo_gates_cd(self):
        g = H.new_game(-100, 42, "Ada")
        ids = [o["id"] for o in H.pending_options(g)]
        self.assertEqual(ids, ["toggle_side", "toggle_pulse",
                               "toggle_crescendo"])
        act_lobby = lambda a: H.apply_action(g, 0, a)
        self.assertIsNone(act_lobby("toggle_side"))
        self.assertEqual(g["side"], "B")
        self.assertIsNone(act_lobby("toggle_side"))
        self.assertEqual(g["side"], "A")  # C/D need Crescendo
        self.assertIsNone(act_lobby("toggle_crescendo"))
        for want in ("B", "C", "D", "A"):
            self.assertIsNone(act_lobby("toggle_side"))
            self.assertEqual(g["side"], want)
        self.assertIsNone(act_lobby("toggle_pulse"))
        self.assertTrue(g["pulse"])

    def test_turning_crescendo_off_resets_side_cd(self):
        g = H.new_game(-100, 42, "Ada")
        H.set_option(g, "side", "D")  # implies Crescendo
        self.assertTrue(g["crescendo"])
        H.set_option(g, "crescendo", False)
        self.assertEqual(g["side"], "A")

    def test_board_sizes(self):
        self.assertEqual({s: len(H.BOARDS[s]) for s in "ABCD"},
                         {"A": 23, "B": 25, "C": 26, "D": 25})
        self.assertNotIn((3, 0), H.BOARDS["C"])
        self.assertEqual([r for q, r in H.BOARDS["C"] if q == 3],
                         [-2, -1, 1, 2])

    def test_side_c_saved_pieces_follow_corrected_hex(self):
        g = make_game(side="C")
        p = g["players"][0]
        p["board"]["3,3"] = ["brown", "green"]
        p["cubes"]["3,3"] = 1
        p["whisper_cubes"]["3,3"] = 2
        g["players"][1]["sanctuaries"] = [{"cell": "3,3"}]
        H.migrate_side_c(g)
        H.migrate_side_c(g)
        self.assertEqual(p["board"], {"3,-2": ["brown", "green"]})
        self.assertEqual(p["cubes"], {"3,-2": 1})
        self.assertEqual(p["whisper_cubes"], {"3,-2": 2})
        self.assertEqual(g["players"][1]["sanctuaries"][0]["cell"], "3,-2")

    def test_completed_side_c_preserves_winning_field(self):
        g = make_game(side="C")
        g.update(phase="game_end", step="game_end", winner=0, winners=["Ada"])
        g["players"][0]["board"] = {"3,2": ["yellow"], "3,3": ["yellow"]}
        g["players"][1]["board"] = {"1,0": ["green"]}
        H.migrate_side_c(g)
        view = H.state_for_player(g, 0)
        self.assertEqual([p["score"] for p in view["players"]], [5, 1])
        self.assertEqual(view["winners"], ["Ada"])
        self.assertEqual(view["players"][0]["empty"], 24)
        self.assertIn("3,-2", view["players"][0]["board"])
        self.assertIn("3,3", g["players"][0]["board"])
        self.assertEqual(H.scores(g), [5, 1])


class SetupTests(unittest.TestCase):
    def test_base_setup(self):
        g = make_game(3)
        self.assertEqual(len(g["central"]), 5)
        self.assertTrue(all(len(s) == 3 for s in g["central"]))
        self.assertEqual(len(g["display"]), 5)
        self.assertEqual(len(g["deck"]), 32 - 5)
        total = len(g["bag"]) + 15
        self.assertEqual(total, sum(H.TOKEN_COUNTS.values()))
        self.assertEqual(g["sanc_display"], [])

    def test_expansions_add_cards_and_sanctuaries(self):
        g = make_game(2, pulse=True, crescendo=True)
        self.assertEqual(len(g["deck"]) + len(g["display"]), 32 + 10 + 10)
        self.assertEqual(len(g["sanc_display"]), 3)
        self.assertEqual(len(g["sanc_deck"]), 7)

    def test_solo_setup(self):
        g = make_game(1)
        self.assertTrue(g["solo"])
        self.assertEqual(len(g["central"]), 3)
        self.assertEqual(len(g["display"]), 3)


class TurnTests(unittest.TestCase):
    def test_take_place_end_turn_refills(self):
        g = make_game(2)
        idx = H.actor_index(g)
        act(g, "take0")
        self.assertEqual(len(g["turn"]["hand"]), 3)
        self.assertEqual(g["central"][0], [])
        # Cannot take twice, cannot end with tokens in hand.
        self.assertIsNotNone(H.apply_action(g, idx, "take1"))
        self.assertIsNotNone(H.apply_action(g, idx, "endturn"))
        while g["turn"]["hand"]:
            colour = g["turn"]["hand"][0]
            opts = [o["id"] for o in H.pending_options(g)
                    if o["id"].startswith(f"place_{colour}_")
                    or o["id"] == f"discard_{colour}"]
            self.assertTrue(opts)
            act(g, opts[0])
        act(g, "endturn")
        self.assertEqual(len(g["central"][0]), 3)  # refilled
        self.assertNotEqual(H.actor_index(g), idx)

    def test_not_your_turn_and_card_limit(self):
        g = make_game(2)
        other = 1 - H.actor_index(g)
        self.assertEqual(H.apply_action(g, other, "take0"),
                         "not your turn")
        p = H.current_player(g)
        p["cards"] = [{"id": i, "cubes_left": 1} for i in (1, 2, 3, 4)]
        self.assertIsNotNone(H.apply_action(
            g, H.actor_index(g), f"card{g['display'][0]}"))

    def test_stacking_rules(self):
        g = make_game(2)
        p = H.current_player(g)
        p["board"] = {"0,0": ["blue"], "0,1": ["gray", "gray", "gray"],
                      "0,2": ["brown", "brown"], "0,3": ["yellow"]}
        self.assertNotIn((0, 0), H.legal_cells(g, p, "gray"))
        self.assertNotIn((0, 1), H.legal_cells(g, p, "gray"))
        self.assertIn((0, 2), H.legal_cells(g, p, "green"))
        # Building = red on exactly one gray/brown/red token.
        self.assertNotIn((0, 2), H.legal_cells(g, p, "red"))
        p["board"]["1,0"] = ["brown"]
        self.assertIn((1, 0), H.legal_cells(g, p, "red"))
        self.assertNotIn((0, 3), H.legal_cells(g, p, "red"))
        p["cubes"] = {"0,4": 5}
        self.assertNotIn((0, 4), H.legal_cells(g, p, "blue"))


class HabitatTests(unittest.TestCase):
    def test_frog_cube_on_blue(self):
        g = make_game(2)
        p = H.current_player(g)
        p["board"] = {"0,0": ["green"], "1,0": ["blue"]}
        p["cards"] = [{"id": 5, "cubes_left": 5}]  # Frog pair
        self.assertIn((1, 0), H.habitat_targets(g, p, 5))
        act(g, "cube5_1_0")
        self.assertEqual(p["cubes"], {"1,0": 5})
        self.assertEqual(p["cards"][0]["cubes_left"], 4)
        # Same space cannot take a second cube from this card.
        self.assertNotIn((1, 0), H.habitat_targets(g, p, 5))

    def test_height_must_match_exactly(self):
        g = make_game(2)
        p = H.current_player(g)
        # Salmon needs gray height 3 next to blue; height 2 fails.
        p["board"] = {"0,0": ["gray", "gray"], "1,0": ["blue"]}
        self.assertEqual(H.habitat_targets(g, p, 3), [])
        p["board"]["0,0"].append("gray")
        self.assertIn((1, 0), H.habitat_targets(g, p, 3))

    def test_card_completion_moves_to_done(self):
        g = make_game(2)
        p = H.current_player(g)
        p["board"] = {"0,0": ["green"], "1,0": ["blue"]}
        p["cards"] = [{"id": 5, "cubes_left": 1}]
        act(g, "cube5_1_0")
        self.assertEqual(p["cards"], [])
        self.assertEqual(p["done_cards"][0]["id"], 5)
        self.assertEqual(H.score_breakdown(g, p)["animals"], 15)


class ScoringTests(unittest.TestCase):
    def breakdown(self, board, side="A"):
        g = make_game(2, side=side, crescendo=side in "CD")
        p = g["players"][0]
        p["board"] = board
        return H.score_breakdown(g, p)

    def test_trees_fields_buildings(self):
        parts = self.breakdown({
            "0,0": ["green"],                    # tree 1
            "0,1": ["brown", "green"],           # tree 3
            "0,2": ["brown", "brown", "green"],  # tree 7
            "0,3": ["yellow"], "0,4": ["yellow"],  # field group 5
            "2,-1": ["yellow"],                  # lone field 0
        })
        self.assertEqual(parts["trees"], 11)
        self.assertEqual(parts["fields"], 5)

    def test_building_needs_three_colours_around(self):
        board = {"0,1": ["brown", "red"], "0,0": ["blue"],
                 "0,2": ["yellow"], "1,0": ["green"]}
        self.assertEqual(self.breakdown(board)["buildings"], 5)
        del board["1,0"]
        self.assertEqual(self.breakdown(board)["buildings"], 0)

    def test_mountains_need_a_neighbour(self):
        board = {"0,0": ["gray", "gray", "gray"]}
        self.assertEqual(self.breakdown(board)["mountains"], 0)
        board["0,1"] = ["gray"]
        self.assertEqual(self.breakdown(board)["mountains"], 7 + 1)

    def test_river_longest_path(self):
        board = {f"{q},{-q // 2}": ["blue"] for q in range(4)}
        # (0,0)-(1,0)-(2,-1)-(3,-1): a path of 4 blues.
        board = {"0,0": ["blue"], "1,0": ["blue"],
                 "2,-1": ["blue"], "3,-1": ["blue"]}
        self.assertEqual(self.breakdown(board)["water"], 8)

    def test_islands_side_b(self):
        self.assertEqual(self.breakdown({}, side="B")["water"], 5)
        # A full blue column splits the board into two islands.
        board = {"3,-1": ["blue"], "3,0": ["blue"], "3,1": ["blue"]}
        self.assertEqual(self.breakdown(board, side="B")["water"], 10)


class CrescendoTests(unittest.TestCase):
    def test_sanctuary_claim_and_complete(self):
        g = make_game(2, crescendo=True)
        p = H.current_player(g)
        p["sanctuaries"] = [{"id": 63, "cell": None,
                             "complete": False}]  # gray, blue, blue
        g["turn"] = {"taken_space": 0,
                     "hand": ["gray", "blue", "blue"],
                     "took_card": False, "took_sanc": True,
                     "discarded_card": False}
        act(g, "place_gray_0_0")
        act(g, "place_blue_0_0")   # non-ordinary stack: claimed
        self.assertEqual(p["sanctuaries"][0]["cell"], "0,0")
        act(g, "place_blue_0_0")
        self.assertTrue(p["sanctuaries"][0]["complete"])

    def test_whisper_cube_scores(self):
        g = make_game(2, crescendo=True)
        p = g["players"][0]
        p["whisper_cubes"] = {"0,0": 53, "0,1": 54}
        p["cubes"] = {"0,1": 5}
        self.assertEqual(H.score_breakdown(g, p)["whispers"], 2 + 5)


class EndAndNpcTests(unittest.TestCase):
    def test_empty_pouch_triggers_final_round(self):
        g = make_game(2)
        g["bag"] = []
        g["central"][0] = []
        g["turn"]["taken_space"] = 0
        act(g, "endturn")
        self.assertTrue(g["final_round"])

    def test_state_for_player_hides_pouch_and_deck(self):
        g = make_game(2)
        actor = H.actor_index(g)
        view = H.state_for_player(g, actor)
        self.assertNotIn("bag", view)
        self.assertNotIn("deck", view)
        self.assertTrue(view["pending_options"])
        other = H.state_for_player(g, 1 - actor)
        self.assertEqual(other["pending_options"], [])

    def test_npc_solo_game_completes(self):
        g = make_game(1, npcs=(0,))
        frames = []
        H.autoplay_npcs(g, rng=random.Random(3),
                        on_step=lambda game: frames.append(1))
        self.assertEqual(g["phase"], "game_end")
        self.assertGreater(len(frames), 2)
        self.assertGreater(H.scores(g)[0], 0)


class MygamesTests(unittest.TestCase):
    def test_broken_saved_game_does_not_blank_mygames(self):
        # FB-0348: one corrupt saved game must not break the
        # mygames list (and blank the Mini App) for the others.
        import bot as BOT
        good = H.new_game(-100, 42, "Ada")
        broken = {"chat_id": -200, "players": [{"user_id": 42}]}
        state = {"harmonies": {"-200": broken, "-100": good}}
        games = BOT.harmonies_mygames(state, 42)
        self.assertEqual([g["chat_id"] for g in games], [-100])


if __name__ == "__main__":
    unittest.main()
