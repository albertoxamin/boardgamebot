"""Res Arcana engine tests (FB-0314)."""
import json
import os
import random
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import resarcana as RA


def make_game(n=2, lux=False, pea=False, seed=7, npcs=()):
    g = RA.new_game(-100, 42, "Ada")
    for i in range(1, n):
        g["players"].append(RA.new_player(42 + i, f"P{i}"))
    for i in npcs:
        g["players"][i]["npc"] = True
    RA.set_option(g, "lux", lux)
    RA.set_option(g, "pea", pea)
    assert RA.start_game(g, random.Random(seed)) is None
    return g


def by_name(pool, name):
    for cid, c in pool.items():
        if c["name"] == name:
            return cid
    raise AssertionError(name)


def to_actions(g, seed=3):
    """Drive draft/mage/item with first options until actions."""
    rng = random.Random(seed)
    guard = 0
    while g["step"] != "actions":
        guard += 1
        assert guard < 200, g["step"]
        idx = RA.actor_index(g)
        opts = RA.pending_options(g)
        assert opts, g["step"]
        err = RA.apply_action(g, idx, opts[0]["id"], rng)
        assert err is None, (g["step"], opts[0]["id"], err)
    return g


class TestData(unittest.TestCase):
    def test_counts_per_expansion(self):
        for pool, base, lux, pea in (
                (RA.ARTIFACTS, 40, 12, 12), (RA.MAGES, 10, 4, 4),
                (RA.MONUMENTS, 10, 4, 4), (RA.PLACES, 10, 4, 4),
                (RA.ITEMS, 8, 2, 1)):
            counts = Counter(c["exp"] for c in pool.values())
            self.assertEqual(counts["base"], base, pool)
            self.assertEqual(counts["lux"], lux, pool)
            self.assertEqual(counts["pea"], pea, pool)
        self.assertEqual(len(RA.SCROLLS), 8)
        # Places are double-sided tiles: 5 base + 2 + 2.
        tiles = Counter(c["tile"] for c in RA.PLACES.values())
        self.assertEqual(len(tiles), 9)
        self.assertTrue(all(n == 2 for n in tiles.values()))

    def test_spot_costs_and_vp(self):
        fire = RA.card(by_name(RA.ARTIFACTS, "Fire Dragon"))
        self.assertEqual(fire["cost"], {"elan": 6})
        self.assertEqual(fire["vp"], 1)
        self.assertEqual(fire["types"], ["dragon"])
        ancient = RA.card(by_name(RA.ARTIFACTS, "Ancient Dragon"))
        self.assertEqual(ancient["cost"], {"death": 6, "life": 6})
        self.assertEqual(ancient["vp"], 2)
        pyramid = RA.card(by_name(RA.MONUMENTS, "Great Pyramid"))
        self.assertEqual((pyramid["cost"], pyramid["vp"]),
                         ({"gold": 4}, 3))
        coral = RA.card(by_name(RA.PLACES, "Coral Castle"))
        self.assertEqual(coral["cost"],
                         {"elan": 5, "life": 5, "calm": 5})
        self.assertEqual(coral["vp"], 3)
        # Sheet cells are unique within each expansion pool.
        for pool in (RA.ARTIFACTS, RA.MAGES, RA.MONUMENTS,
                     RA.PLACES, RA.ITEMS, RA.SCROLLS):
            cells = [(c["exp"], c["cell"]) for c in pool.values()]
            self.assertEqual(len(cells), len(set(cells)))


class TestLobbyAndSetup(unittest.TestCase):
    def test_lobby_toggles(self):
        g = RA.new_game(-1, 1, "Ada")
        opts = {o["id"]: o["label"] for o in RA.pending_options(g)}
        self.assertIn("off", opts["toggle_lux"])
        self.assertIsNone(RA.apply_action(g, 0, "toggle_lux"))
        self.assertTrue(g["expansions"]["lux"])
        self.assertIsNone(RA.apply_action(g, 0, "toggle_pea"))
        self.assertTrue(g["expansions"]["pea"])
        self.assertEqual(RA.victory_target(g), 13)

    def test_five_players_needs_expansion(self):
        g = RA.new_game(-1, 1, "Ada")
        for i in range(4):
            g["players"].append(RA.new_player(2 + i, f"P{i}"))
        self.assertIn("expansion", RA.start_game(g, random.Random(1)))
        RA.set_option(g, "lux", True)
        self.assertIsNone(RA.start_game(g, random.Random(1)))
        self.assertEqual(len(g["places_up"]), 7)
        self.assertEqual(len(g["monuments_up"])
                         + len(g["monument_deck"]), 14)

    def test_setup_counts_by_toggle(self):
        base = make_game(2)
        self.assertEqual(len(base["places_up"]), 5)
        self.assertEqual(len(base["monuments_up"])
                         + len(base["monument_deck"]), 10)
        self.assertEqual(len(base["items_supply"]), 8)
        self.assertEqual(base["scrolls_supply"], [])
        self.assertTrue(all(c.startswith("artifact:base:")
                            for p in base["players"]
                            for c in p["pack"]))
        lux = make_game(3, lux=True)
        self.assertEqual(len(lux["places_up"]), 5)
        self.assertEqual(len(lux["monuments_up"])
                         + len(lux["monument_deck"]), 10)
        self.assertEqual(len(lux["scrolls_supply"]), 8)
        self.assertEqual(len(lux["items_supply"]), 10)
        pea = make_game(2, pea=True)
        self.assertEqual(len(pea["places_up"]), 4)
        self.assertEqual(len(pea["monuments_up"])
                         + len(pea["monument_deck"]), 7)
        self.assertEqual(pea["players"][0]["pool"]["pearl"], 1)

    def test_draft_mage_item_flow(self):
        g = to_actions(make_game(3, lux=True, pea=True))
        for p in g["players"]:
            self.assertEqual(len(p["hand"]) + len(p["deck"]), 8)
            self.assertEqual(len(p["hand"]), 3)
            self.assertIsNotNone(p["mage"])
            self.assertIsNotNone(p["item"])
            # 1 of each essence + 1 pearl + round-1 collect.
            self.assertGreaterEqual(sum(p["pool"].values()), 6)
        self.assertEqual(g["actor"], g["first"])


class TestPlay(unittest.TestCase):
    def bare(self, n=2, **kw):
        g = to_actions(make_game(n, **kw))
        for p in g["players"]:
            p["hand"] = []
            p["components"] = []
            p["pool"] = {e: 0 for e in RA.ESSENCES}
        g["current"] = g["actor"] = 0
        return g

    def test_play_and_discard(self):
        g = self.bare()
        p = g["players"][0]
        shard = by_name(RA.ARTIFACTS, "Magical Shard")  # cost 0
        p["hand"] = [shard]
        self.assertIsNone(RA.apply_action(g, 0, f"play_{shard}",
                                          random.Random(1)))
        self.assertIn(shard, p["components"])
        self.assertEqual(g["actor"], 1)
        # Discard for gold / 2 essences.
        g["current"] = g["actor"] = 0
        p["hand"] = [shard]
        p["components"] = []
        self.assertIsNone(RA.apply_action(
            g, 0, f"discard_{shard}_gold", random.Random(1)))
        self.assertEqual(p["pool"]["gold"], 1)
        g["current"] = g["actor"] = 0
        p["hand"] = [shard]
        self.assertIsNone(RA.apply_action(
            g, 0, f"discard_{shard}_calm", random.Random(1)))
        self.assertEqual(p["pool"]["calm"], 2)

    def test_claim_monument_and_place(self):
        g = self.bare()
        p = g["players"][0]
        p["pool"]["gold"] = 4
        up = g["monuments_up"][0]
        self.assertIsNone(RA.apply_action(g, 0, "monument_0",
                                          random.Random(1)))
        self.assertIn(up, p["components"])
        self.assertEqual(p["pool"]["gold"], 0)
        self.assertEqual(RA.score(g, 0), RA.card(up)["vp"])
        # Place of Power: give exactly its cost.
        g["current"] = g["actor"] = 0
        place = g["places_up"][0]
        for ess, n in RA.card(place)["cost"].items():
            p["pool"][ess] = n
        self.assertIsNone(RA.apply_action(g, 0, f"place_{place}",
                                          random.Random(1)))
        self.assertIn(place, p["components"])

    def test_power_and_life_loss(self):
        g = self.bare()
        p, rival = g["players"]
        bow = by_name(RA.ARTIFACTS, "Elvish Bow")
        p["components"] = [bow]
        rival["pool"]["life"] = 1
        rival["pool"]["calm"] = 3
        # Power 0: all rivals lose 1 life.
        self.assertIsNone(RA.apply_action(
            g, 0, f"power_{bow}_0", random.Random(1)))
        self.assertEqual(rival["pool"]["life"], 0)
        self.assertTrue(p["turned"][bow])

    def test_pass_first_player_and_round(self):
        g = self.bare()
        rng = random.Random(1)
        self.assertIsNone(RA.apply_action(g, 0, "pass", rng))
        self.assertEqual(g["step"], "pass_item")
        self.assertEqual(g["first"], 0)
        item = RA.pending_options(g)[0]["id"]
        self.assertIsNone(RA.apply_action(g, 0, item, rng))
        self.assertTrue(g["players"][0]["passed"])
        self.assertEqual(g["actor"], 1)
        self.assertIsNone(RA.apply_action(g, 1, "pass", rng))
        item = RA.pending_options(g)[0]["id"]
        self.assertIsNone(RA.apply_action(g, 1, item, rng))
        # Both passed -> victory check -> round 2 collect.
        self.assertEqual(g["phase"], "play")
        self.assertEqual(g["round"], 2)
        self.assertFalse(any(p["passed"] for p in g["players"]))

    def test_victory_and_tiebreak(self):
        g = self.bare()
        pyramid = by_name(RA.MONUMENTS, "Great Pyramid")
        coral = by_name(RA.PLACES, "Coral Castle")
        g["players"][0]["components"] = [pyramid, coral, pyramid,
                                        coral]  # 12 VP
        g["players"][1]["components"] = [pyramid, coral, pyramid,
                                        coral]
        g["players"][0]["pool"]["gold"] = 1  # gold counts double
        self.assertTrue(RA._victory_check(g, random.Random(1)))
        self.assertEqual(g["phase"], "game_end")
        self.assertEqual(g["winners"], ["Ada"])

    def test_pearl_vp_and_convert(self):
        g = self.bare(pea=True)
        p = g["players"][0]
        p["pool"]["pearl"] = 2
        self.assertEqual(RA.score(g, 0), 2)
        self.assertIsNone(RA.apply_action(
            g, 0, "convert_pearl_gold", random.Random(1)))
        self.assertEqual(p["pool"]["gold"], 1)
        self.assertEqual(g["actor"], 0)  # free action


class TestPrivacyAndNpc(unittest.TestCase):
    def test_state_for_player_hides_hands(self):
        g = make_game(2)
        view = RA.state_for_player(g, 0)
        self.assertTrue(view["players"][0]["pack"])
        self.assertEqual(view["players"][1]["pack"], [])
        self.assertEqual(view["players"][1]["mage_choices"], [])
        json.dumps(view)
        json.dumps(g)
        g2 = to_actions(make_game(2))
        view = RA.state_for_player(g2, 1)
        self.assertEqual(view["players"][0]["hand"], [])
        self.assertEqual(view["players"][0]["hand_count"], 3)
        self.assertEqual(len(view["players"][1]["hand"]), 3)

    def test_npc_finishes_games(self):
        for lux, pea, n in ((False, False, 2), (True, True, 4)):
            g = make_game(n, lux=lux, pea=pea, seed=5,
                          npcs=tuple(range(n)))
            frames = []
            RA.autoplay_npcs(g, rng=random.Random(9),
                             on_step=lambda game: frames.append(1))
            self.assertEqual(g["phase"], "game_end", (lux, pea))
            self.assertTrue(g["winners"])
            self.assertGreater(len(frames), 10)
            self.assertGreaterEqual(max(RA.scores(g)), 7)


if __name__ == "__main__":
    unittest.main()
