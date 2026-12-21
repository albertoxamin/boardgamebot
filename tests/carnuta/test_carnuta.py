"""Carnuta engine tests (FB-0311 + FB-0320)."""
import copy
import os
import random
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import carnuta as C

ROOT = os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))


def make_game(n=2, seed=7, npcs=()):
    g = C.new_game(-100, 42, "Ada")
    for i in range(1, n):
        g["players"].append(C.new_player(42 + i, f"P{i}"))
    for i in npcs:
        g["players"][i]["npc"] = True
    assert C.start_game(g, random.Random(seed)) is None
    return g


def find(ingredient, points=None, side=None):
    for cid, d in sorted(C.CARDS.items()):
        if d["ingredient"] != ingredient:
            continue
        if side and d["side"] != side:
            continue
        if points is not None and d["points"] != points:
            continue
        return cid
    raise AssertionError(f"no card for {ingredient} {points}")


def bare_game(n=2):
    g = make_game(n)
    g["current"] = 0
    g["ancestor"] = 0
    g["actions_left"] = 2
    g["step"] = "actions"
    for p in g["players"]:
        p["hand"] = []
        p["runes"] = ["sun", "sun", "moon", "moon", None, None]
        p["padlocks"] = 2
        p["sickles"] = 2
        p["bonus"] = []
    return g


class DeckTests(unittest.TestCase):
    def test_deck_composition(self):
        sides = Counter(d["side"] for d in C.CARDS.values())
        self.assertEqual(sides, {"starter": 8, "day": 36,
                                 "night": 36})
        for ing in C.INGREDIENTS:
            cards = [d for d in C.CARDS.values()
                     if d["ingredient"] == ing
                     and d["side"] != "starter"]
            self.assertEqual(len(cards), 8, ing)
            self.assertEqual(
                sum(1 for d in cards if d["value"] == 2), 1, ing)
        salts = [d for d in C.CARDS.values()
                 if d["ingredient"] == "salt"]
        self.assertEqual(len(salts), 8)
        self.assertEqual(Counter(d["side"] for d in salts),
                         {"day": 4, "night": 4})

    def test_mushroom_rulebook_patterns(self):
        mush = [d["points"] for d in C.CARDS.values()
                if d["ingredient"] == "mushroom"
                and d["side"] == "night"]
        self.assertIn([2], mush)
        self.assertIn([5], mush)
        self.assertIn([(["clover"], 1), (["flower"], 1)], mush)
        self.assertIn([(["mushroom"], 1)], mush)
        self.assertIn([(["berry"], 2)], mush)
        self.assertIn([(["skull", "honey"], 4)], mush)
        self.assertIn(
            [(["butterfly", "butterfly", "egg"], 6)], mush)
        self.assertIn([], mush)   # the double

    def test_starting_cards(self):
        for cid in C.STARTERS:
            d = C.CARDS[cid]
            self.assertEqual(d["cost"], [])
            self.assertEqual(len(d["points"]), 2)
        mush = C.CARDS[find("mushroom", side="starter")]
        self.assertEqual(mush["points"],
                         [(["clover"], 1), (["flower"], 1)])


class SetupTests(unittest.TestCase):
    def test_setup(self):
        for n, reserve in ((2, 1), (3, 2), (4, 3)):
            g = make_game(n, seed=n)
            self.assertEqual(g["reserve"],
                             {"sun": reserve, "moon": reserve})
            self.assertEqual(len(g["market"]["day"]), 4)
            self.assertEqual(len(g["market"]["night"]), 4)
            self.assertEqual(len(g["decks"]["day"]), 32)
            self.assertEqual(len(g["bonus_supply"]), 8)
            for p in g["players"]:
                self.assertEqual(len(p["tableau"]), 1)
                self.assertEqual(p["runes"][:4],
                                 ["sun", "sun", "moon", "moon"])
                self.assertEqual(p["padlocks"], 2)
                self.assertEqual(p["sickles"], 2)
                self.assertEqual(p["hand"], [])

    def test_player_counts(self):
        g = C.new_game(-1, 1, "Ada")
        self.assertIn("2-4", C.start_game(g, random.Random(1)))
        g = make_game(4)
        self.assertEqual(g["phase"], "play")


class ActionTests(unittest.TestCase):
    def test_take_card_replaces_market(self):
        g = bare_game()
        cid = g["market"]["day"][0]
        deck_before = len(g["decks"]["day"])
        self.assertIsNone(C.apply_action(g, 0, f"take_{cid}",
                                         random.Random(1)))
        self.assertIn(cid, g["players"][0]["hand"])
        self.assertNotIn(cid, g["market"]["day"])
        self.assertEqual(len(g["decks"]["day"]), deck_before - 1)
        self.assertEqual(g["actions_left"], 1)
        self.assertEqual(g["current"], 0)

    def test_two_actions_then_next_player(self):
        g = bare_game()
        self.assertIsNone(C.apply_action(g, 0, "pass"))
        self.assertEqual(g["current"], 0)
        self.assertIsNone(C.apply_action(g, 0, "pass"))
        self.assertEqual(g["current"], 1)
        self.assertEqual(g["actions_left"], 2)
        self.assertIsNotNone(C.apply_action(g, 0, "pass"))

    def test_play_card_pays_flip_and_return(self):
        g = bare_game()
        cid = find("egg", points=[5])       # cost SR;SR
        g["players"][0]["hand"] = [cid]
        reserve = g["reserve"]["sun"]
        self.assertIsNone(C.apply_action(g, 0, f"play_{cid}"))
        p = g["players"][0]
        self.assertEqual(p["runes"].count("sun"), 0)
        self.assertEqual(g["reserve"]["sun"], reserve + 2)
        self.assertEqual(len(p["tableau"]), 2)
        self.assertEqual(p["tableau"][-1]["column"], "egg")

        g = bare_game()
        cid = find("honey", points=[(["mushroom"], 2)])
        g["players"][0]["hand"] = [cid]     # cost SF;SF
        self.assertIsNone(C.apply_action(g, 0, f"play_{cid}"))
        self.assertEqual(g["players"][0]["runes"][:4],
                         ["moon", "moon", "moon", "moon"])

    def test_cannot_pay(self):
        g = bare_game()
        cid = find("egg", points=[5])       # needs 2 Suns
        g["players"][0]["hand"] = [cid]
        g["players"][0]["runes"] = ["sun", "moon", "moon",
                                    "moon", None, None]
        ids = [o["id"] for o in C.pending_options(g)]
        self.assertNotIn(f"play_{cid}", ids)
        self.assertIsNotNone(
            C.apply_action(g, 0, f"play_{cid}"))

    def test_take_runes_one_type_fills_spaces(self):
        g = bare_game()
        p = g["players"][0]
        p["runes"] = ["sun", None, None, "moon", None, None]
        g["reserve"] = {"sun": 5, "moon": 5}
        self.assertIsNone(C.apply_action(g, 0, "runes_moon"))
        # Only the 2 unlocked empty spaces fill, all Moons.
        self.assertEqual(p["runes"],
                         ["sun", "moon", "moon", "moon",
                          None, None])
        self.assertEqual(g["reserve"]["moon"], 3)

    def test_take_runes_limited_by_reserve_and_padlock(self):
        g = bare_game()
        p = g["players"][0]
        p["runes"] = [None, None, None, None, None, None]
        g["reserve"] = {"sun": 2, "moon": 0}
        self.assertIsNone(C.apply_action(g, 0, "runes_sun"))
        self.assertEqual(p["runes"].count("sun"), 2)

    def test_flip_runes(self):
        g = bare_game()
        self.assertIsNone(C.apply_action(g, 0, "flip_moon"))
        self.assertEqual(g["players"][0]["runes"][:4],
                         ["moon"] * 4)
        ids = [o["id"] for o in C.pending_options(g)]
        self.assertNotIn("flip_moon", ids)
        self.assertIn("flip_sun", ids)

    def test_sickle_is_free_and_refreshes_row(self):
        g = bare_game()
        old = list(g["market"]["day"])
        self.assertIsNone(C.apply_action(g, 0, "sickle_day",
                                         random.Random(2)))
        self.assertEqual(g["actions_left"], 2)
        self.assertEqual(g["players"][0]["sickles"], 1)
        for cid in old:
            self.assertIn(cid, g["discards"]["day"])
        self.assertEqual(len(g["market"]["day"]), 4)

    def test_hand_limit_discard_step(self):
        g = bare_game()
        hand = [c for c in sorted(C.CARDS)
                if C.CARDS[c]["side"] == "day"][:4]
        g["players"][0]["hand"] = list(hand)
        C.apply_action(g, 0, "pass")
        C.apply_action(g, 0, "pass")
        self.assertEqual(g["step"], "discard")
        self.assertEqual(g["current"], 0)
        self.assertIsNone(
            C.apply_action(g, 0, f"discard_{hand[0]}"))
        self.assertEqual(len(g["players"][0]["hand"]), 3)
        self.assertEqual(g["current"], 1)

    def test_salt_needs_column_and_counts_there(self):
        g = bare_game()
        p = g["players"][0]
        p["tableau"] = [{"card": find("berry", points=[2]),
                         "column": "berry"}]
        salt = find("salt", side="night")   # cost MF;SF
        p["hand"] = [salt]
        ids = [o["id"] for o in C.pending_options(g)]
        self.assertIn(f"play_{salt}_berry", ids)
        self.assertNotIn(f"play_{salt}_clover", ids)
        self.assertIsNone(
            C.apply_action(g, 0, f"play_{salt}_berry"))
        self.assertEqual(C.ingredient_counts(p)["berry"], 2)

    def test_empty_deck_reshuffles_discard(self):
        g = bare_game()
        cid = g["market"]["day"][0]
        g["decks"]["day"] = []
        spare = find("clover", points=[2])
        g["discards"]["day"] = [spare]
        self.assertIsNone(C.apply_action(g, 0, f"take_{cid}",
                                         random.Random(1)))
        self.assertEqual(g["market"]["day"][0], spare)


class BonusAndEndTests(unittest.TestCase):
    def _grow_to(self, g, size):
        p = g["players"][0]
        p["tableau"] = [{"card": find("clover", points=[2]),
                         "column": "clover"}] * (size - 1)
        cid = find("flower", points=[2])    # SF;SF, payable
        p["hand"] = [cid]
        p["runes"] = ["sun", "sun", "moon", "moon", None, None]
        return cid

    def test_padlock_unlock_at_4_and_8(self):
        for size in (4, 8):
            g = bare_game()
            cid = self._grow_to(g, size)
            before = g["players"][0]["padlocks"]
            self.assertIsNone(C.apply_action(g, 0, f"play_{cid}"))
            self.assertEqual(g["players"][0]["padlocks"],
                             before - 1)

    def test_bonus_token_at_6_and_10(self):
        for size in (6, 10):
            g = bare_game()
            cid = self._grow_to(g, size)
            self.assertIsNone(C.apply_action(g, 0, f"play_{cid}"))
            self.assertEqual(g["step"], "bonus")
            ids = [o["id"] for o in C.pending_options(g)]
            self.assertIn("bonus_egg", ids)
            self.assertIsNone(C.apply_action(g, 0, "bonus_egg"))
            self.assertEqual(g["players"][0]["bonus"], ["egg"])
            self.assertNotIn("egg", g["bonus_supply"])
            self.assertEqual(
                C.ingredient_counts(g["players"][0])["egg"], 1)
            # One action remains in the turn.
            self.assertEqual(g["current"], 0)
            self.assertEqual(g["actions_left"], 1)

    def test_bonus_on_last_action_ends_turn(self):
        g = bare_game()
        cid = self._grow_to(g, 6)
        C.apply_action(g, 0, "pass")
        self.assertIsNone(C.apply_action(g, 0, f"play_{cid}"))
        self.assertEqual(g["step"], "bonus")
        self.assertIsNone(C.apply_action(g, 0, "bonus_egg"))
        self.assertEqual(g["current"], 1)

    def test_eleventh_card_triggers_final_rounds(self):
        g = bare_game(3)
        g["ancestor"] = 0
        g["current"] = 1
        p = g["players"][1]
        p["tableau"] = [{"card": find("clover", points=[2]),
                         "column": "clover"}] * 10
        cid = find("flower", points=[2])
        p["hand"] = [cid]
        p["runes"] = ["sun", "sun", "moon", "moon", None, None]
        self.assertIsNone(C.apply_action(g, 1, f"play_{cid}"))
        self.assertTrue(g["end_triggered"])
        # Finish round (player 2), then a final turn each (3):
        # 4 turns after this one.
        self.assertEqual(g["turns_left"], 4)
        # Pass out the rest of the game.
        guard = 0
        while g["phase"] == "play" and guard < 50:
            guard += 1
            step = g["step"]
            if step == "bonus":
                C.apply_action(g, g["current"],
                               "bonus_" + g["bonus_supply"][0])
            elif step == "discard":
                hand = g["players"][g["current"]]["hand"]
                C.apply_action(g, g["current"],
                               f"discard_{hand[0]}")
            else:
                C.apply_action(g, g["current"], "pass")
        self.assertEqual(g["phase"], "game_end")
        self.assertTrue(g["winners"])


class ScoringTests(unittest.TestCase):
    def test_rulebook_eric_example(self):
        # Rulebook p.7: Honey M:2, Clover double + bonus,
        # Egg C:2 + flat5 (Flower card underneath is the Egg
        # column's flat 5 in the text), Mushroom C:1+F:1,
        # Berry flat2 + Salt + M/C:4, Butterfly flat2 + B/C:4
        # + U:1, bonus Butterfly.  Total 40.
        g = bare_game()
        p = g["players"][0]
        p["tableau"] = [
            {"card": find("honey", points=[(["mushroom"], 2)]),
             "column": "honey"},
            {"card": find("clover", points=[]),
             "column": "clover"},
            {"card": find("egg", points=[(["clover"], 2)]),
             "column": "egg"},
            {"card": find("egg", points=[5]), "column": "egg"},
            {"card": find("mushroom", side="starter"),
             "column": "mushroom"},
            {"card": find("berry", points=[2]),
             "column": "berry"},
            {"card": find("salt", side="night"),
             "column": "berry"},
            {"card": find("berry",
                          points=[(["mushroom", "clover"], 4)]),
             "column": "berry"},
            {"card": find("butterfly", points=[2]),
             "column": "butterfly"},
            {"card": find("butterfly",
                          points=[(["berry", "clover"], 4)]),
             "column": "butterfly"},
            {"card": find("butterfly",
                          points=[(["butterfly"], 1)]),
             "column": "butterfly"},
        ]
        p["bonus"] = ["clover", "butterfly"]
        counts = C.ingredient_counts(p)
        self.assertEqual(counts["clover"], 3)    # double + bonus
        self.assertEqual(counts["berry"], 3)     # 2 + Salt
        self.assertEqual(counts["butterfly"], 4)  # 3 + bonus
        by = C.score_by_ingredient(p)
        self.assertEqual(by["honey"], 2)         # 2 x 1 Mushroom
        self.assertEqual(by["egg"], 11)          # 2x3 Clover + 5
        self.assertEqual(by["mushroom"], 3)      # 3 Clover, 0 Flower
        self.assertEqual(by["berry"], 6)         # 2 + 0 + 4x1 set
        self.assertEqual(by["butterfly"], 18)    # 2 + 4x3 + 1x4
        self.assertEqual(sum(by.values()), 40)   # rulebook total

    def test_set_with_repeated_ingredient(self):
        cid = find("mushroom",
                   points=[(["butterfly", "butterfly", "egg"], 6)])
        counts = {ing: 0 for ing in C.INGREDIENTS}
        counts["butterfly"] = 5
        counts["egg"] = 1
        self.assertEqual(C.card_points(cid, counts), 6)
        counts["egg"] = 3
        self.assertEqual(C.card_points(cid, counts), 12)

    def test_tie_break_single_ingredient(self):
        g = bare_game()
        for p, cid in zip(g["players"],
                          (find("egg", points=[5]),
                           find("berry", points=[2]))):
            p["tableau"] = [{"card": cid,
                             "column":
                             C.CARDS[cid]["ingredient"]}]
        g["players"][1]["tableau"].append(
            {"card": find("clover", points=[2]),
             "column": "clover"})
        g["players"][1]["tableau"].append(
            {"card": find("flower", points=[2]),
             "column": "flower"})
        # 5 vs 2+2+... make totals equal: 5 vs 2+2+1(starting?)
        g["players"][1]["bonus"] = []
        self.assertEqual(C.scores(g)[0], 5)
        # Player 1 has 6; trim by swapping a flat-2 for a double.
        g["players"][1]["tableau"][2] = {
            "card": find("flower", points=[]), "column": "flower"}
        g["players"][1]["tableau"].append(
            {"card": find("honey", points=[2]), "column": "honey"})
        # totals: 5 vs 2+2+0+2=6 -> still not tied; drop one.
        g["players"][1]["tableau"].pop(1)
        self.assertEqual(C.scores(g), [5, 4])
        g["players"][1]["tableau"].append(
            {"card": find("skull", points=[2]), "column": "skull"})
        # 5 vs 6... use a 1-point self card instead.
        g["players"][1]["tableau"][-1] = {
            "card": find("skull", points=[(["skull"], 1)]),
            "column": "skull"}
        self.assertEqual(C.scores(g), [5, 5])
        # Best single ingredient: 5 (Egg) vs 2 -> Ada wins.
        self.assertEqual(C._winners(g), ["Ada"])


class PrivacyAndNpcTests(unittest.TestCase):
    def test_state_hides_other_hands_and_decks(self):
        g = make_game(3, seed=5)
        g["players"][1]["hand"] = [g["decks"]["day"][0]]
        g["players"][0]["hand"] = [g["decks"]["night"][0]]
        view = C.state_for_player(g, 0)
        self.assertEqual(view["players"][0]["hand"],
                         g["players"][0]["hand"])
        self.assertEqual(view["players"][1]["hand"], [])
        self.assertEqual(view["players"][1]["hand_count"], 1)
        hidden = g["players"][1]["hand"][0]
        self.assertNotIn(str(hidden), view["cards"])
        self.assertNotIn("decks", view)
        spectator = C.state_for_player(g, -1)
        self.assertEqual(spectator["players"][0]["hand"], [])
        self.assertEqual(spectator["pending_options"], [])

    def test_pending_options_only_for_actor(self):
        g = make_game(2, seed=5)
        actor = C.actor_index(g)
        self.assertTrue(
            C.state_for_player(g, actor)["pending_options"])
        self.assertEqual(
            C.state_for_player(g, 1 - actor)["pending_options"],
            [])

    def test_npc_autoplay_finishes(self):
        for n in (2, 3, 4):
            g = make_game(n, seed=11 + n, npcs=range(n))
            frames = []
            C.autoplay_npcs(
                g, rng=random.Random(3),
                on_step=lambda gg: frames.append(
                    copy.deepcopy(gg["phase"])))
            self.assertEqual(g["phase"], "game_end", n)
            self.assertTrue(g["winners"])
            self.assertGreater(len(frames), 10)
            for p in g["players"]:
                self.assertGreaterEqual(len(p["tableau"]), 8)
            self.assertTrue(any(len(p["tableau"]) >= 11
                                for p in g["players"]))

    def test_npc_stops_at_human(self):
        g = make_game(2, seed=9, npcs=(0, 1))
        g["players"][1]["npc"] = False
        g["current"] = 0
        g["ancestor"] = 0
        C.autoplay_npcs(g, rng=random.Random(1))
        self.assertEqual(g["phase"], "play")
        self.assertEqual(g["current"], 1)

    def test_render_text(self):
        g = C.new_game(-1, 1, "Ada")
        self.assertIn("lobby", C.render_text(g))
        g = make_game(2)
        text = C.render_text(g)
        self.assertIn("Carnuta", text)
        self.assertIn("reserve", text)


class AssetTests(unittest.TestCase):
    def test_js_urls_and_prefix(self):
        js_path = os.path.join(
            ROOT, "assets/carnuta/scripts/carnuta.js")
        with open(js_path) as fh:
            js = fh.read()
        for url in ("/api/carnuta/mygames", "/api/carnuta/game",
                    "/api/carnuta/create", "/api/carnuta/move",
                    "https://www.youtube.com/watch?v=RmPbgdqa9yA",
                    "assets/carnuta/rulebook.pdf",
                    "/assets/carnuta/images/carnuta-cards.webp",
                    "/assets/carnuta/images/carnuta-cards-buy.webp",
                    "/assets/carnuta/images/carnuta-icons.webp",
                    "/assets/carnuta/images/carnuta-boards.webp",
                    "/assets/carnuta/images/carnuta-runes.webp"):
            self.assertIn(url, js)
        self.assertIn("function caRender", js)
        self.assertIn("👁 Spectating", js)
        self.assertIn("NPC_REPLAY", js)

    def test_asset_files_exist(self):
        for rel in ("assets/carnuta/rulebook.pdf",
                    "assets/carnuta/images/carnuta-cards.webp",
                    "assets/carnuta/images/carnuta-cards-buy.webp",
                    "assets/carnuta/images/carnuta-icons.webp",
                    "assets/carnuta/images/carnuta-boards.webp",
                    "assets/carnuta/images/carnuta-runes.webp",
                    "assets/shared/images/covers/carnuta.jpg"):
            path = os.path.join(ROOT, rel)
            self.assertTrue(os.path.getsize(path) > 1000, rel)
        with open(os.path.join(
                ROOT, "assets/carnuta/rulebook.pdf"), "rb") as fh:
            self.assertEqual(fh.read(4), b"%PDF")


if __name__ == "__main__":
    unittest.main()
