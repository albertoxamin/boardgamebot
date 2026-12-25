"""Shallow Sea engine tests (FB-0351)."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import shallowsea as SH


def started(mode="normal", setup="first", players=2, seed=7):
    g = SH.new_game(1, 1, "A")
    g["mode"] = mode
    g["setup"] = setup
    for i in range(2, players + 1):
        g["players"].append(SH.new_player(i, chr(64 + i)))
    assert SH.start_game(g, random.Random(seed)) is None
    return g


def draft_all(g):
    while g["phase"] == "draft":
        opts = SH.pending_options(g)
        assert opts
        assert SH.apply_action(g, g["current"], opts[0]["id"],
                               random.Random(1)) is None
    return g


class DataTests(unittest.TestCase):
    def test_coral_composition(self):
        self.assertEqual(len(SH.CORALS), 76)
        for color in SH.COLORS:
            tiles = [c for c in SH.CORALS if c["color"] == color]
            self.assertEqual(len(tiles), 19)
            self.assertEqual(
                sorted((c["vp"], sum(1 for t in c["tabs"] if t))
                       for c in tiles),
                [(5, 2)] * 5 + [(7, 3)] * 9 + [(9, 4)] * 5)

    def test_sealife_table(self):
        self.assertEqual(len(SH.SEALIFE), 22)
        self.assertEqual([s[0] for s in SH.SEALIFE],
                         [f"{c}{n}" for c in "ABCDE"
                          for n in range(1, 5)] + ["F1", "F2"])
        by_code = {s[0]: s for s in SH.SEALIFE}
        self.assertEqual(by_code["A1"][4:], (3, "A", 3, 10))
        self.assertEqual(by_code["C4"][2:4], ("fish", True))
        self.assertEqual(by_code["F2"][4:], (4, "any", 1, 6))

    def test_board_geometry(self):
        self.assertEqual(len(SH.SPACES), 22)
        self.assertEqual(len(SH.INNER), 10)
        self.assertEqual(len(SH.OUTER), 12)
        rows = {}
        for x, y in SH.SPACES:
            rows.setdefault(y, []).append(x)
        self.assertEqual([len(rows[y]) for y in range(5)],
                         [4, 5, 4, 5, 4])
        self.assertEqual(len({x for x, _y in SH.SPACES}), 9)
        # Every bubble touches at least one space; 35 bubbles.
        self.assertEqual(len(SH.BUBBLES), 35)
        for b in SH.BUBBLES:
            self.assertTrue(SH.bubble_spaces(b))


class SetupTests(unittest.TestCase):
    def test_first_game_normal(self):
        g = started("normal", "first")
        self.assertEqual(g["sealife_types"], SH.FIRST_GAME_NORMAL)
        self.assertEqual(g["ecosystem"], {"orange": 1, "blue": 2})
        self.assertEqual([len(g["pools"][k]) for k in
                          ("coral", "fish", "sealife")], [5, 5, 5])
        # 2p: 2 copies x 10 types, 14 fish per colour.
        self.assertEqual(len(g["pouches"]["sealife"]), 20 - 5)
        self.assertEqual(len(g["pouches"]["fish"]), 56 - 5)
        self.assertEqual(len(g["pouches"]["coral"]), 76 - 5)

    def test_first_game_family(self):
        g = started("family", "first")
        self.assertEqual(g["sealife_types"],
                         ["A1", "A3", "C1", "C3", "C4",
                          "D1", "D3", "E1", "E3", "F1"])
        self.assertEqual(g["ecosystem"],
                         {"orange": None, "blue": None})

    def test_random_setup_follows_guide(self):
        for seed in range(20):
            g = started("normal", "random", seed=seed)
            types = g["sealife_types"]
            self.assertEqual(len(types), 10)
            self.assertEqual(len(set(types)), 10)
            for cls, cap in SH.CLASS_CAPS.items():
                n = sum(1 for t in types if t[0] == cls)
                self.assertLessEqual(n, cap)
                if cls == "F":
                    self.assertEqual(n, 1)
            self.assertIn(g["ecosystem"]["orange"], range(1, 8))
            self.assertIn(g["ecosystem"]["blue"], range(1, 8))

    def test_family_random_has_no_ecosystem(self):
        g = started("family", "random")
        self.assertEqual(g["ecosystem"],
                         {"orange": None, "blue": None})

    def test_lobby_toggles(self):
        g = SH.new_game(1, 1, "A")
        self.assertEqual((g["mode"], g["setup"]),
                         ("normal", "random"))
        self.assertIsNone(SH.toggle_option(g, "mode"))
        self.assertEqual(g["mode"], "family")
        self.assertIsNone(SH.toggle_option(g, "setup"))
        self.assertEqual(g["setup"], "first")
        self.assertIsNone(SH.toggle_option(g, "mode"))
        self.assertEqual(g["mode"], "normal")

    def test_player_counts(self):
        g = started(players=1)
        self.assertTrue(g["solo"])
        g = SH.new_game(1, 1, "A")
        for i in range(2, 7):
            g["players"].append(SH.new_player(i, str(i)))
        self.assertIsNotNone(SH.start_game(g, random.Random(1)))


class PlayTests(unittest.TestCase):
    def test_draft_reverse_order_then_first_player(self):
        g = started(players=3)
        self.assertEqual(g["draft_order"], [2, 1, 0])
        self.assertEqual(g["current"], 2)
        draft_all(g)
        self.assertEqual(g["phase"], "play")
        self.assertEqual(g["current"], 0)
        for p in g["players"]:
            self.assertEqual(len(p["tiles"]), 1)
            self.assertEqual(p["shells"], 2)
        self.assertTrue(all(g["pools"]["sealife"]))

    def test_pairing_enforced_and_free_pick_costs_shell(self):
        g = draft_all(started())
        err = SH.apply_action(g, 0, "pick_coral_0_1", random.Random(1))
        self.assertIn("not paired", err)
        self.assertIsNone(SH.apply_action(
            g, 0, "freepick_coral_0_1", random.Random(1)))
        self.assertEqual(g["players"][0]["shells"], 1)
        self.assertEqual(g["turn"]["step"], "place")

    def test_placement_neighbouring_and_bubble(self):
        g = draft_all(started())
        p = g["players"][0]
        home = int(next(iter(p["tiles"])))
        far = next(s for s in range(22)
                   if s not in SH._legal_tile_spaces(p))
        SH.apply_action(g, 0, "pick_coral_0_0", random.Random(1))
        self.assertIsNotNone(SH.apply_action(
            g, 0, f"tile_{far}_0", random.Random(1)))
        space = SH._legal_tile_spaces(p)[0]
        self.assertIsNone(SH.apply_action(
            g, 0, f"tile_{space}_0", random.Random(1)))
        bubble = SH._legal_bubbles(p)[0]
        self.assertIsNone(SH.apply_action(
            g, 0, f"fish_{bubble[0] + 10}_{bubble[1] + 10}",
            random.Random(1)))
        self.assertIn(g["turn"]["step"], ("complete", "done"))
        self.assertEqual(len(p["tiles"]), 2)
        self.assertEqual(len(p["fish"]), 1)

    def test_refresh_costs_and_free_refresh(self):
        g = draft_all(started())
        g["pools"]["fish"] = ["red"] * 4 + ["green"]
        self.assertEqual(SH._refresh_cost(g, "fish"), 0)
        shells = g["players"][0]["shells"]
        self.assertIsNone(SH.apply_action(
            g, 0, "refresh_fish", random.Random(2)))
        self.assertEqual(g["players"][0]["shells"], shells)
        self.assertIsNone(SH.apply_action(
            g, 0, "refresh_coral", random.Random(2)))
        self.assertEqual(g["players"][0]["shells"], shells - 1)

    def test_coral_completion_keeps_chosen_fish(self):
        g = draft_all(started())
        p = g["players"][0]
        p["tiles"] = {}
        p["fish"] = {}
        # Coral 0: yellow 5VP, tabs N=yellow E=red.
        p["tiles"]["11"] = {"kind": "coral", "id": 0, "rot": 0,
                            "done": False, "fish": None}
        bubbles = SH.space_bubbles(11)
        p["fish"][f"{bubbles[0][0]},{bubbles[0][1]}"] = "yellow"
        p["fish"][f"{bubbles[1][0]},{bubbles[1][1]}"] = "red"
        self.assertEqual(SH.completable(g, 0), [11])
        g["turn"] = {"step": "complete", "picked": None,
                     "placed_tile": True, "placed_fish": True,
                     "return_step": "done"}
        shells = p["shells"]
        self.assertIsNone(SH.apply_action(
            g, 0, f"complete_11_{bubbles[1][0] + 10}_"
                  f"{bubbles[1][1] + 10}", random.Random(1)))
        tile = p["tiles"]["11"]
        self.assertTrue(tile["done"])
        self.assertEqual(tile["fish"], "red")
        self.assertEqual(p["shells"], shells + 1)
        self.assertEqual(len(p["fish"]), 1)   # yellow stays a bubble
        self.assertEqual(g["turn"]["step"], "done")

    def test_move_fish_costs_two_shells(self):
        g = draft_all(started())
        p = g["players"][0]
        home = int(next(iter(p["tiles"])))
        bubble = SH.space_bubbles(home)[0]
        p["fish"][f"{bubble[0]},{bubble[1]}"] = "red"
        dst = next(b for b in SH._legal_bubbles(p) if b != bubble)
        self.assertIsNone(SH.apply_action(
            g, 0, f"move_{bubble[0] + 10}_{bubble[1] + 10}_"
                  f"{dst[0] + 10}_{dst[1] + 10}", random.Random(1)))
        self.assertEqual(p["shells"], 0)
        self.assertIn(f"{dst[0]},{dst[1]}", p["fish"])

    def test_sealife_pool_refills_with_coral_when_empty(self):
        g = draft_all(started())
        g["pouches"]["sealife"] = []
        g["pools"]["sealife"][0] = None
        SH._refill(g, random.Random(1))
        self.assertEqual(g["pools"]["sealife"][0]["kind"], "coral")
        err = SH.apply_action(g, 0, "refresh_sealife",
                              random.Random(1))
        self.assertIn("no longer be refreshed", err)


class ScoringTests(unittest.TestCase):
    def board(self, mode="normal", orange=1, blue=2):
        g = started(mode, "first")
        g["phase"] = "play"
        if mode == "normal":
            g["ecosystem"] = {"orange": orange, "blue": blue}
        p = g["players"][0]
        p["tiles"] = {}
        p["fish"] = {}
        return g, p

    def coral(self, p, space, color="yellow", vp=5, fish="yellow",
              done=True):
        cid = next(i for i, c in enumerate(SH.CORALS)
                   if c["color"] == color and c["vp"] == vp)
        p["tiles"][str(space)] = {"kind": "coral", "id": cid,
                                  "rot": 0, "done": done, "fish": fish}

    def sealife(self, p, space, code, done=True, rot=0):
        p["tiles"][str(space)] = {
            "kind": "sealife", "id": SH.SEALIFE_BY_CODE[code],
            "rot": rot, "done": done, "fish": None}

    def test_family_scores_tiles_only(self):
        g, p = self.board("family")
        self.coral(p, 11)
        self.sealife(p, 10, "A1")
        bubble = SH.space_bubbles(11)[0]
        p["fish"][f"{bubble[0]},{bubble[1]}"] = "red"
        bd = SH.score_breakdown(g, 0)
        self.assertEqual(bd["tiles"], 5 + 10)
        self.assertEqual(bd["total"], 15)

    def test_normal_scoring_categories(self):
        g, p = self.board("normal", orange=1, blue=2)
        self.coral(p, 11)                      # inner, fish matches
        self.sealife(p, 10, "A1")              # inner completed
        self.sealife(p, 12, "A1")              # same type again
        bubble = SH.space_bubbles(11)[2]
        p["fish"][f"{bubble[0]},{bubble[1]}"] = "red"
        bd = SH.score_breakdown(g, 0)
        self.assertEqual(bd["orange"], 2)      # Cryptic Coloration
        self.assertEqual(bd["blue"], 6)        # Bountiful Caves x2
        self.assertEqual(bd["differing"], 2)   # one differing type
        self.assertEqual(bd["incomplete_fish"], 1)

    def test_incomplete_sealife_partial_vp(self):
        g, p = self.board("family")
        # A1 at 11 (x=5,y=2): designated NW/NE/SW spaces.
        self.sealife(p, 11, "A1", done=False)
        x, y = SH.SPACES[11]
        for dx, dy in ((-1, -1), (1, -1)):
            space = SH.SPACE_INDEX[(x + dx, y + dy)]
            self.coral(p, space, color="red", fish="red")
        bd = SH.score_breakdown(g, 0)
        # 2 red Coral in designated spaces: 2 x 3 partial + 2x5 coral.
        self.assertEqual(bd["tiles"], 6 + 10)
        self.assertEqual(SH.completable(g, 0), [])

    def test_ecosystem_cards(self):
        # Coral Duo / Trios / Symphony / Mismatched.
        g, p = self.board("normal", orange=2, blue=1)
        for i, space in enumerate((0, 1, 2, 3)):
            self.coral(p, space, color="red", fish="red")
        self.assertEqual(SH._ecosystem_score(g, p, "orange"), 6)
        g["ecosystem"]["orange"] = 7
        self.assertEqual(SH._ecosystem_score(g, p, "orange"), 4)
        g["ecosystem"]["orange"] = 3
        self.assertEqual(SH._ecosystem_score(g, p, "orange"), 12)
        g["ecosystem"]["orange"] = 4
        self.assertEqual(SH._ecosystem_score(g, p, "orange"), 0)
        # Spotlight: columns with exactly one completed Sealife.
        g["ecosystem"]["blue"] = 4
        self.sealife(p, 11, "C1")
        self.assertEqual(SH._ecosystem_score(g, p, "blue"), 2)

    def test_solo_lionfish_penalty_and_payment(self):
        g = started(players=1)
        draft_all(g)
        p = g["players"][0]
        p["shells"] = 0
        self.assertIsNone(SH.apply_action(
            g, 0, "refresh_coral_l1", random.Random(1)))
        self.assertEqual(p["lionfish"], 1)
        p["lionfish"] = 6
        self.assertEqual(SH.score_breakdown(g, 0)["lionfish"], -8)


class NpcTests(unittest.TestCase):
    def test_npc_full_game(self):
        g = started(players=2)
        for p in g["players"]:
            p["npc"] = True
        SH.autoplay_npcs(g, rng=random.Random(3))
        self.assertEqual(g["phase"], "game_end")
        self.assertEqual([len(p["tiles"]) for p in g["players"]],
                         [18, 18])
        self.assertTrue(g["winners"])
        self.assertEqual(len(g["scores"]), 2)

    def test_state_for_player_hides_pouches(self):
        g = draft_all(started())
        view = SH.state_for_player(g, 0)
        self.assertNotIn("pouches", view)
        self.assertEqual(set(view["pouch_counts"]),
                         {"coral", "fish", "sealife"})
        self.assertEqual(view["ecosystem"]["orange"]["name"],
                         "Cryptic Coloration")


class MiniAppLoadTests(unittest.TestCase):
    def test_broken_saved_game_does_not_blank_mygames(self):
        # FB-0352: one corrupt saved game must not break the
        # mygames list (and blank the Mini App) for the others.
        import bot as BOT
        good = SH.new_game(-100, 42, "Ada")
        broken = {"chat_id": -200, "players": [{"user_id": 42}]}
        state = {"shallowsea": {"-200": broken, "-100": good}}
        games = BOT.shallowsea_mygames(state, 42)
        self.assertEqual([g["chat_id"] for g in games], [-100])

    def test_loader_unhides_own_panel_and_never_blanks(self):
        # FB-0352: a stale cached flip7.js router has no
        # shallowsea branch, so shallowsea.js must unhide its
        # own panel; load failures show a retry message.
        import os
        root = os.path.join(os.path.dirname(__file__), "..", "..")
        js = open(os.path.join(
            root, "assets", "shallowsea", "scripts",
            "shallowsea.js")).read()
        self.assertIn(
            "getElementById('shallowsea').classList.remove('hidden')",
            js)
        self.assertIn("shLoadError", js)
        html = open(os.path.join(
            root, "assets", "shared", "flip7.html")).read()
        self.assertIn("flip7.js?v=61", html)
        self.assertIn("shallowsea.js?v=7", html)
        # FB-0353: a hung request (deploy/tunnel restart) must
        # abort so the loader retries instead of sitting on
        # 'caricamento…' forever.  Since 2026-12-23 that lives in
        # the shared window.apiJson (flip7.html), not shApi.
        self.assertIn("window.apiJson", js)
        self.assertIn("AbortController", html)
        self.assertIn("ctl.abort()", html)
        # Placement animations: diff-based, reduced-motion safe.
        self.assertIn("shAnimDiff", js)
        self.assertIn("@keyframes shTileIn", html)
        self.assertIn("prefers-reduced-motion", html)


if __name__ == "__main__":
    unittest.main()
