"""Parks 2nd edition engine tests (FB-0331)."""
import itertools
import json
import os
import random
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import parks as P

ROOT = os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))


def make_game(n=2, seed=7, options=(), npcs=()):
    g = P.new_game(-100, 42, "Ada")
    for i in range(1, n):
        g["players"].append(P.new_player(42 + i, f"P{i}"))
    for name in options:
        assert P.set_option(g, name, True) is None
    for i in npcs:
        g["players"][i]["npc"] = True
    assert P.start_game(g, random.Random(seed)) is None
    return g


def bare_game(n=2, options=()):
    """Started game reset to a controlled move-step position."""
    g = make_game(n, options=options)
    g["step"] = "move"
    g["ctx"] = {}
    g["current"] = 0
    g["first_hiker"] = 0
    g["trail"] = ["forest", "mountain", "sun", "water", "parks",
                  "die", "gear", "photocanteen", "trade"]
    g["weather"] = [None] * 9
    g["shutterbug_site"] = 8
    g["shutterbug_holder"] = None
    g["tents"] = []
    g["trail_end_first"] = {"parks": False, "photo": False,
                            "gear": False}
    for p in g["players"]:
        p["hikers"] = [-1, -1]
        p["resources"] = {r: 0 for r in P.RESOURCES}
        p["gear"] = []
        p["visited"] = []
        p["reserved"] = []
        p["photos"] = 0
        p["canteens"] = [[None, None] for _ in range(3)]
        p["canteen_filled"] = [False] * 3
        p["campfire"] = False
        p["passion_done"] = False
        p["passion_bonus"] = None
    return g


def act(g, action, idx=0):
    err = P.apply_action(g, idx, action, random.Random(1))
    assert err is None, f"{action}: {err}"
    return g


def option_ids(g):
    return [o["id"] for o in P.pending_options(g)]


class TestData(unittest.TestCase):
    def test_card_counts(self):
        self.assertEqual(len(P.PARKS), 63)
        self.assertEqual(len(P.GEAR), 37)
        self.assertEqual(len(P.PASSIONS), 10)
        self.assertEqual(len(P.CANTEENS), 24)
        self.assertEqual(len(P.CAMPSITES), 8)
        self.assertTrue(all(len(s) == 4 for s in P.CAMPSITES))
        self.assertEqual(P.SEASONS, ("Spring", "Summer", "Fall"))
        names = [c["name"] for c in P.PARKS]
        self.assertEqual(len(names), len(set(names)))
        for card in P.PARKS:
            self.assertTrue(2 <= card["vp"] <= 7, card)
            self.assertTrue(all(r in P.RESOURCES
                                for r in card["cost"]), card)
        for gear in P.GEAR:
            self.assertIn(gear["cost"], (1, 2, 3), gear)

    def test_assets_and_links(self):
        for rel in ("assets/parks/rulebook.pdf",
                    "assets/parks/scripts/parks.js",
                    "assets/shared/images/covers/parks.jpg",
                    "assets/parks/images/parks-parkCards.webp",
                    "assets/parks/images/parks-gearCards.webp",
                    "assets/parks/images/parks-passionCards.webp",
                    "assets/parks/images/parks-sites.webp",
                    "assets/parks/images/parks-campsites.webp"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, rel)),
                            rel)
        with open(os.path.join(
                ROOT, "assets/parks/scripts/parks.js")) as fh:
            js = fh.read()
        # FB-0331 tutorial Annalisa linked.
        self.assertIn("youtube.com/watch?v=J8tr_h1S2EY", js)
        self.assertIn("assets/parks/rulebook.pdf", js)
        for route in ("/api/parks/mygames", "/api/parks/game",
                      "/api/parks/create", "/api/parks/move"):
            self.assertIn(route, js)
        # The three lobby toggles are in the Mini App lobby.
        for key in ("passion_choice", "camping", "teddy"):
            self.assertIn(key, js)


class TestLobbyOptions(unittest.TestCase):
    def test_toggle_options_in_lobby_only(self):
        g = P.new_game(-1, 1, "Ada")
        self.assertEqual(
            option_ids(g),
            ["toggle_passion_choice", "toggle_camping",
             "toggle_teddy"])
        act(g, "toggle_passion_choice", 0)
        act(g, "toggle_camping", 0)
        act(g, "toggle_teddy", 0)
        self.assertEqual(g["options"], {"passion_choice": True,
                                        "camping": True,
                                        "teddy": True})
        act(g, "toggle_teddy", 0)
        self.assertFalse(g["options"]["teddy"])
        self.assertIsNotNone(P.set_option(g, "nope", True))
        g["players"].append(P.new_player(2, "Bo"))
        self.assertIsNone(P.start_game(g, random.Random(3)))
        self.assertIsNotNone(P.set_option(g, "camping", False))

    def test_random_passion_assignment(self):
        g = make_game(3)
        passions = [p["passion"] for p in g["players"]]
        self.assertTrue(all(p is not None for p in passions))
        self.assertEqual(len(set(passions)), 3)
        self.assertEqual(g["step"], "move")

    def test_passion_choice_deal_two_keep_one(self):
        g = make_game(2, options=("passion_choice",))
        self.assertEqual(g["step"], "passions")
        for p in g["players"]:
            self.assertEqual(len(p["passion_choices"]), 2)
            self.assertIsNone(p["passion"])
        dealt = [c for p in g["players"]
                 for c in p["passion_choices"]]
        self.assertEqual(len(set(dealt)), 4)
        # Choices are private in the board JSON.
        view = P.state_for_player(g, 0)
        self.assertEqual(len(view["players"][0]["passion_choices"]),
                         2)
        self.assertEqual(view["players"][1]["passion_choices"], [])
        first = g["current"]
        keep = g["players"][first]["passion_choices"][0]
        self.assertIsNotNone(P.apply_action(
            g, first, "passion_99", random.Random(1)))
        act(g, f"passion_{keep}", first)
        self.assertEqual(g["players"][first]["passion"], keep)
        second = g["current"]
        self.assertNotEqual(second, first)
        act(g, "passion_%d"
            % g["players"][second]["passion_choices"][1], second)
        self.assertEqual(g["step"], "move")

    def test_camping_setup(self):
        g = make_game(2, options=("camping",))
        self.assertEqual(len(g["campsite_stack"]), 3)
        self.assertEqual(sorted(g["tents"]), [2, 5, 7])
        g = make_game(2)
        self.assertEqual(g["campsite_stack"], [])
        self.assertEqual(g["tents"], [])

    def test_teddy_setup_holds_first_hiker(self):
        g = make_game(2, options=("teddy",))
        self.assertIsNotNone(g["teddy"])
        self.assertEqual(g["first_hiker"], "teddy")
        # Teddy has already taken his opening move.
        self.assertTrue(any(h > -1 for h in g["teddy"]["hikers"])
                        or g["teddy"]["discard"])
        view = P.state_for_player(g, 0)
        self.assertNotIn("deck", view["teddy"])


class TestSetupAndTrail(unittest.TestCase):
    def test_player_count(self):
        g = P.new_game(-1, 1, "Ada")
        self.assertIsNotNone(P.start_game(g, random.Random(1)))
        for i in range(5):
            g["players"].append(P.new_player(10 + i, f"P{i}"))
        self.assertIsNotNone(P.start_game(g, random.Random(1)))

    def test_season_setup(self):
        g = make_game(4)
        self.assertEqual(len(g["trail"]), 9)
        self.assertEqual(g["trail"][4], "parks")
        self.assertEqual(sorted(g["trail"]),
                         sorted(["forest", "mountain", "sun",
                                 "water", "die", "gear",
                                 "photocanteen", "trade", "parks"]))
        self.assertIsNone(g["weather"][0])
        self.assertEqual([g["weather"][i] for i in range(1, 9)],
                         ["sun", "water"] * 4)
        self.assertTrue(0 <= g["shutterbug_site"] < 9)
        # Campfire starts lit only with 4-5 players.
        self.assertTrue(all(p["campfire"] for p in g["players"]))
        self.assertFalse(any(p["campfire"]
                             for p in make_game(2)["players"]))
        for p in g["players"]:
            self.assertIsNotNone(p["canteens"][0][0])

    def test_move_gains_site_weather_and_shutterbug(self):
        g = bare_game()
        g["weather"][0] = "sun"
        g["shutterbug_site"] = 0
        act(g, "move_0_0")
        p = g["players"][0]
        self.assertEqual(p["resources"]["forest"], 1)
        self.assertEqual(p["resources"]["sun"], 1)
        self.assertIsNone(g["weather"][0])
        self.assertEqual(g["shutterbug_holder"], 0)
        self.assertEqual(g["current"], 1)
        self.assertEqual(g["step"], "move")

    def test_occupied_site_needs_campfire(self):
        g = bare_game()
        g["players"][1]["hikers"] = [0, -1]
        self.assertNotIn("move_0_0", option_ids(g))
        self.assertIsNotNone(P.apply_action(
            g, 0, "move_0_0", random.Random(1)))
        g["players"][0]["campfire"] = True
        self.assertIn("move_0_0", option_ids(g))
        act(g, "move_0_0")
        self.assertFalse(g["players"][0]["campfire"])

    def test_last_player_goes_straight_to_trail_end(self):
        g = bare_game()
        g["players"][1]["hikers"] = [9, 9]
        ids = option_ids(g)
        self.assertTrue(ids)
        self.assertTrue(all(i.startswith("end_") for i in ids))

    def test_not_your_turn(self):
        g = bare_game()
        self.assertIsNotNone(P.apply_action(
            g, 1, "move_0_0", random.Random(1)))

    def test_trail_end_first_bonuses(self):
        g = bare_game()
        act(g, "end_0_parks")
        self.assertEqual(g["first_hiker"], 0)
        self.assertEqual(g["step"], "parks")
        act(g, "done_parks")
        # Second player first to Photo gains Wildlife, then pays
        # the cheapest resource (the Wildlife) for the photo.
        g["current"] = 1
        act(g, "end_0_photo", 1)
        self.assertEqual(g["players"][1]["photos"], 1)
        self.assertTrue(g["players"][1]["wildlife_photo"])
        g["current"] = 0
        act(g, "end_1_gear")
        self.assertEqual(g["players"][0]["resources"]["sun"], 1)
        self.assertEqual(g["step"], "gearbuy")
        act(g, "skip_gear")


class TestSites(unittest.TestCase):
    def test_water_fills_canteen_row(self):
        g = bare_game()
        tok = next(i for i, c in enumerate(P.CANTEENS)
                   if c["gain"] == ["sun", "sun"])
        g["players"][0]["canteens"][0][0] = tok
        act(g, "move_0_3")  # 2 Water site
        p = g["players"][0]
        self.assertTrue(p["canteen_filled"][0])
        self.assertEqual(p["resources"]["sun"], 2)
        self.assertEqual(p["resources"]["water"], 1)

    def test_trade_for_wildlife(self):
        g = bare_game()
        g["players"][0]["resources"]["sun"] = 1
        act(g, "move_0_8")
        self.assertEqual(g["step"], "trade")
        act(g, "trade_sun")
        self.assertEqual(g["players"][0]["resources"]["wildlife"],
                         1)
        self.assertEqual(g["players"][0]["resources"]["sun"], 0)

    def test_photo_or_canteen(self):
        g = bare_game()
        g["players"][0]["resources"]["wildlife"] = 1
        act(g, "move_0_7")
        self.assertEqual(g["step"], "photocanteen")
        act(g, "photo_wildlife")
        self.assertEqual(g["players"][0]["photos"], 1)
        self.assertTrue(g["players"][0]["wildlife_photo"])
        g = bare_game()
        act(g, "move_0_7")
        tok = g["canteen_display"][0]
        act(g, "canteen_0")
        self.assertIn(tok, [t for row in
                            g["players"][0]["canteens"]
                            for t in row])

    def test_buy_gear_with_sun(self):
        g = bare_game()
        gid = next(i for i, x in enumerate(P.GEAR)
                   if x["cost"] == 1)
        g["gear_market"] = [gid, None, None]
        g["players"][0]["resources"]["sun"] = 1
        act(g, "move_0_6")
        self.assertEqual(g["step"], "gearbuy")
        act(g, "buy_0")
        self.assertIn(gid, g["players"][0]["gear"])
        self.assertEqual(g["players"][0]["resources"]["sun"], 0)

    def test_backpack_limit(self):
        g = bare_game()
        g["players"][0]["resources"]["sun"] = 13
        act(g, "move_0_0")
        self.assertLessEqual(
            sum(g["players"][0]["resources"].values()), 12)


class TestParksAction(unittest.TestCase):
    def test_reserve_then_no_visit_same_action(self):
        g = bare_game()
        cid = g["parks_display"][0]
        act(g, "move_0_4")
        self.assertEqual(g["step"], "parks")
        act(g, "reserve_0")
        self.assertIn(cid, g["players"][0]["reserved"])
        self.assertEqual(g["current"], 1)

    def test_visit_pays_wildlife_wild_but_not_for_wildlife(self):
        g = bare_game()
        # Katmai costs Water + Wildlife: Wildlife must be paid
        # with Wildlife, Water may be paid with Wildlife too.
        katmai = next(c["id"] for c in P.PARKS
                      if c["name"] == "Katmai")
        g["parks_display"] = [katmai, None, None]
        g["players"][0]["resources"].update(
            {"water": 1, "sun": 5})
        act(g, "move_0_4")
        self.assertNotIn("visit_0", option_ids(g))
        act(g, "done_parks")
        g = bare_game()
        g["parks_display"] = [katmai, None, None]
        g["players"][0]["resources"].update({"wildlife": 2})
        act(g, "move_0_4")
        act(g, "visit_0")
        self.assertIn(katmai, g["players"][0]["visited"])
        self.assertEqual(g["players"][0]["resources"]["wildlife"],
                         0)
        # Still in the Parks action: may visit more, then Done.
        self.assertEqual(g["step"], "parks")
        act(g, "done_parks")
        self.assertEqual(g["current"], 1)

    def test_instant_park_pays_out(self):
        g = bare_game()
        cid = next(c["id"] for c in P.PARKS
                   if c["instant"] == ["wildlife"])
        g["players"][0]["resources"] = {
            r: 9 for r in P.RESOURCES}
        g["parks_display"] = [cid, None, None]
        before = g["players"][0]["resources"]["wildlife"]
        act(g, "move_0_4")
        act(g, "visit_0")
        cost_wild = P.PARKS[cid]["cost"].count("wildlife")
        self.assertEqual(
            g["players"][0]["resources"]["wildlife"],
            before - cost_wild + 1)


class TestPassionReward(unittest.TestCase):
    def test_collecting_reward_choice(self):
        g = bare_game()
        collecting = next(p["id"] for p in P.PASSIONS
                          if p["name"] == "Collecting")
        g["players"][0]["passion"] = collecting
        g["players"][0]["gear"] = [0]
        gid = next(i for i, x in enumerate(P.GEAR)
                   if x["cost"] == 1)
        g["gear_market"] = [gid, None, None]
        g["players"][0]["resources"]["sun"] = 1
        act(g, "move_0_6")
        act(g, "buy_0")
        self.assertEqual(g["step"], "passion_reward")
        self.assertEqual(option_ids(g),
                         ["passion_gear", "passion_vp"])
        act(g, "passion_vp")
        self.assertTrue(g["players"][0]["passion_done"])
        self.assertEqual(g["players"][0]["passion_bonus"], "vp")
        self.assertEqual(g["current"], 1)  # turn ended

    def test_deferred_passion_offered_at_turn_start(self):
        # Passion completed outside the owner's action (season
        # bonus) must not be lost.
        g = bare_game()
        collecting = next(p["id"] for p in P.PASSIONS
                          if p["name"] == "Collecting")
        g["players"][1]["passion"] = collecting
        g["players"][1]["gear"] = [0, 1]
        act(g, "move_0_0")  # Ada hikes; turn passes to P1
        self.assertEqual(g["current"], 1)
        self.assertEqual(g["step"], "passion_reward")
        act(g, "passion_gear", 1)
        self.assertEqual(g["step"], "move")
        self.assertEqual(g["current"], 1)


class TestCampingAndTeddy(unittest.TestCase):
    def test_campsite_action(self):
        g = bare_game(options=("camping",))
        g["tents"] = [0]
        side = next(i for i, s in enumerate(P.CAMPSITES)
                    if s[0][1] == () and s[0][2] == ("wildlife",))
        g["campsite_stack"] = [side]
        g["campsite_taken"] = [False] * 4
        act(g, "move_0_0")
        self.assertEqual(g["step"], "camp")
        self.assertIn("camp_0", option_ids(g))
        self.assertIn("camp_normal", option_ids(g))
        act(g, "camp_0")
        self.assertEqual(g["players"][0]["resources"]["wildlife"],
                         1)
        self.assertTrue(g["campsite_taken"][0])
        self.assertNotIn(0, g["tents"])

    def test_teddy_blocks_and_discards(self):
        g = bare_game(options=("teddy",))
        g["teddy"] = {"hikers": [0, -1],
                      "end_choice": [None, None],
                      "deck": [["front", "next", "parks"]],
                      "discard": []}
        # Teddy's hiker occupies site 0.
        self.assertNotIn("move_0_0", option_ids(g))
        g["teddy_due"] = True
        P._maybe_teddy(g, random.Random(1))
        self.assertEqual(g["teddy"]["hikers"][0], 1)


class TestScoringAndViews(unittest.TestCase):
    def test_final_photo_bonus_and_first_hiker(self):
        g = bare_game()
        g["players"][0]["photos"] = 5
        g["players"][1]["photos"] = 3
        g["first_hiker"] = 0
        self.assertEqual(P.score(g, 0, final=True), 5 + 3 + 1)
        self.assertEqual(P.score(g, 1, final=True), 3)
        g["players"].append(P.new_player(99, "Cy"))
        g["players"][2]["photos"] = 1
        # 3 players: most photos 4, second 2.
        self.assertEqual(P.score(g, 0, final=True), 5 + 4 + 1)
        self.assertEqual(P.score(g, 1, final=True), 3 + 2)

    def test_state_hides_decks(self):
        g = make_game(2, options=("teddy", "camping"))
        view = P.state_for_player(g, 0)
        blob = json.dumps(view)
        for hidden in ("parks_deck", "gear_deck", "canteen_deck",
                       "campsite_stack"):
            self.assertNotIn(hidden, view)
        self.assertIn("parks_left", view)
        json.dumps(g)  # state stays serialisable
        self.assertIn("Parks", P.render_text(g))
        self.assertIn("Parks", P.RULES)
        for cmd in ("/parks_passion", "/parks_camping",
                    "/parks_teddy"):
            self.assertIn(cmd, P.RULES)


class TestFullGames(unittest.TestCase):
    def test_npc_games_finish_all_option_combos(self):
        for opts in itertools.product([False, True], repeat=3):
            names = [n for n, v in zip(
                ("passion_choice", "camping", "teddy"), opts) if v]
            g = make_game(3, seed=11, options=names,
                          npcs=(0, 1, 2))
            P.autoplay_npcs(g, rng=random.Random(5))
            self.assertEqual(g["phase"], "game_end", names)
            self.assertTrue(g["winners"])
            json.dumps(P.state_for_player(g, 0))
            P.render_text(g)

    def test_npc_game_five_players(self):
        g = make_game(5, seed=2,
                      options=("passion_choice", "camping",
                               "teddy"),
                      npcs=(0, 1, 2, 3, 4))
        frames = []
        P.autoplay_npcs(g, rng=random.Random(9),
                        on_step=lambda s: frames.append(1))
        self.assertEqual(g["phase"], "game_end")
        self.assertGreater(len(frames), 10)


if __name__ == "__main__":
    unittest.main()
