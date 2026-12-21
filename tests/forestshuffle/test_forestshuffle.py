"""Forest Shuffle engine tests (FB-0308)."""
import copy
import os
import random
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import forestshuffle as F


def make_game(n=2, seed=7, npcs=()):
    g = F.new_game(-100, 42, "Ada")
    for i in range(1, n):
        g["players"].append(F.new_player(42 + i, f"P{i}"))
    for i in npcs:
        g["players"][i]["npc"] = True
    assert F.start_game(g, random.Random(seed)) is None
    return g


def find(species, half=None, symbol=None, exclude=()):
    """First card id with this species on the given half."""
    for cid in sorted(F.CARDS):
        if cid in exclude:
            continue
        for h, name in enumerate(F.card_species(cid)):
            if name != species:
                continue
            if half is not None and h != half:
                continue
            if symbol is not None \
                    and F.half_symbol(cid, h) != symbol:
                continue
            return cid, h
    raise AssertionError(f"no card for {species}")


def tree(species, slots=None):
    cid, _ = find(species)
    return {"card": cid, "sapling": False,
            "slots": {s: list((slots or {}).get(s, []))
                      for s in F.SLOTS}}


def sapling(cid=None):
    return {"card": cid or find("Birch")[0], "sapling": True,
            "slots": {s: [] for s in F.SLOTS}}


def dweller(species, symbol=None):
    cid, half = find(species, symbol=symbol)
    return [cid, half]


def bare_game(n=2):
    """Started game reset to a controlled position."""
    g = make_game(n)
    g["step"] = "choose"
    g["ctx"] = {}
    g["queue"] = []
    g["current"] = 0
    g["starter"] = 0
    g["winter"] = 0
    g["clearing"] = []
    g["box"] = []
    # A safe deck: no winters near the top (drawn from the end).
    g["deck"] = [cid for cid in sorted(F.CARDS)
                 if not F.is_winter(cid)][:60]
    for p in g["players"]:
        p["hand"] = []
        p["cave"] = []
        p["forest"] = []
    return g


def act(g, action, idx=0):
    err = F.apply_action(g, idx, action, random.Random(1))
    assert err is None, f"{action}: {err}"
    return g


def total_cards(g):
    total = len(g["deck"]) + len(g["clearing"]) + len(g["box"])
    for p in g["players"]:
        total += len(p["hand"]) + len(p["cave"]) + len(p["forest"])
        total += sum(len(t["slots"][s]) for t in p["forest"]
                     for s in F.SLOTS)
    return total


class TestData(unittest.TestCase):
    def test_deck_composition(self):
        self.assertEqual(len(F.CARDS), 161)
        kinds = Counter(F.card_type(cid) for cid in F.CARDS)
        self.assertEqual(kinds, {"Tree": 66, "vCard": 48,
                                 "hCard": 44, "wCard": 3})
        counts = Counter()
        for cid in F.CARDS:
            for name in F.card_species(cid):
                if name:
                    counts[name] += 1
        expected = {"Linden": 9, "Oak": 7, "Silver Fir": 6,
                    "Birch": 10, "Beech": 10, "Sycamore": 6,
                    "Douglas Fir": 7, "Horse Chestnut": 11,
                    "European Hare": 11, "Common Toad": 6,
                    "Mole": 2, "Gnat": 3, "Raccoon": 4,
                    "Brown Bear": 3, "Chanterelle": 2,
                    "Fly Agaric": 2, "Parasol Mushroom": 2,
                    "Penny Bun": 2, "Violet Carpenter Bee": 4,
                    "Fireflies": 4, "Fire Salamander": 3}
        for name, n in expected.items():
            self.assertEqual(counts[name], n, name)
        for name in counts:
            self.assertIn(name, F.SPECIES)

    def test_sprite_id_ranges(self):
        # vCards sheet cell i = id 161-i; hCards cell i = id 70+i.
        self.assertEqual(F.card_type(114), "vCard")
        self.assertEqual(F.card_type(161), "vCard")
        self.assertEqual(F.card_type(70), "hCard")
        self.assertEqual(F.card_type(113), "hCard")
        self.assertEqual(F.card_species(161),
                         ("Great Spotted Woodpecker", "Penny Bun"))
        self.assertEqual(F.card_species(70),
                         ("European Hare", "European Badger"))


class TestSetup(unittest.TestCase):
    def test_removal_and_winter_placement(self):
        for n, removed in ((2, 30), (3, 20), (4, 10), (5, 0)):
            for seed in range(5):
                g = make_game(n, seed=seed)
                self.assertEqual(total_cards(g), 161)
                # Box holds exactly the removed unseen cards and
                # no winter card is ever removed or dealt.
                self.assertEqual(len(g["box"]), removed)
                self.assertFalse(any(F.is_winter(c)
                                     for c in g["box"]))
                for p in g["players"]:
                    self.assertEqual(len(p["hand"]), 6)
                    self.assertFalse(any(F.is_winter(c)
                                         for c in p["hand"]))
                winters = [i for i, c in enumerate(g["deck"])
                           if F.is_winter(c)]
                self.assertEqual(len(winters), 3)
                # All winters sit in the bottom third of the
                # remaining deck (deck drawn from the end, so
                # low indices are the bottom).
                third = (len(g["deck"]) + 6 * n) // 3
                self.assertTrue(all(i <= third + 1
                                    for i in winters),
                                (n, seed, winters, len(g["deck"])))

    def test_mulligan_offered_only_without_tree(self):
        g = bare_game()
        g["step"] = "mulligan"
        g["ctx"] = {"mulligan_queue": [1]}
        g["players"][1]["hand"] = [find("European Hare")[0]] * 1 \
            + [find("Gnat")[0]]
        self.assertEqual(F.actor_index(g), 1)
        ids = [o["id"] for o in F.pending_options(g)]
        self.assertEqual(ids, ["mulligan", "keep_hand"])
        act(g, "keep_hand", idx=1)
        self.assertEqual(g["step"], "choose")
        self.assertEqual(F.actor_index(g), 0)

    def test_mulligan_redraws_six(self):
        g = make_game(2, seed=3)
        # Force a mulligan decision for player 0.
        g["step"] = "mulligan"
        g["ctx"] = {"mulligan_queue": [0]}
        before = total_cards(g)
        act(g, "mulligan")
        self.assertEqual(len(g["players"][0]["hand"]), 6)
        self.assertEqual(total_cards(g), before)
        self.assertFalse(any(F.is_winter(c)
                             for c in g["players"][0]["hand"]))


class TestTurns(unittest.TestCase):
    def test_draw_two_one_at_a_time(self):
        g = bare_game()
        clearing_card = find("Oak")[0]
        g["clearing"] = [clearing_card]
        act(g, f"draw_clearing_{clearing_card}")
        self.assertEqual(g["step"], "drawing")
        self.assertIn(clearing_card, g["players"][0]["hand"])
        act(g, "draw_deck")
        self.assertEqual(g["current"], 1)
        self.assertEqual(len(g["players"][0]["hand"]), 2)

    def test_hand_limit_draw(self):
        g = bare_game()
        g["players"][0]["hand"] = list(range(1, 10))  # 9 cards
        act(g, "draw_deck")
        self.assertEqual(len(g["players"][0]["hand"]), 10)
        self.assertEqual(g["current"], 1)  # only one drawn
        g["current"] = 0
        ids = [o["id"] for o in F.pending_options(g)]
        self.assertNotIn("draw_deck", ids)

    def test_play_tree_pays_and_reveals(self):
        g = bare_game()
        beech, _ = find("Beech")          # cost 1, receive 1
        pay = find("European Hare")[0]
        g["players"][0]["hand"] = [beech, pay]
        deck_top = g["deck"][-1]
        act(g, f"play_{beech}_0")
        self.assertEqual(g["step"], "pay")
        act(g, f"pay_{pay}")
        act(g, "confirm_pay")
        p = g["players"][0]
        self.assertEqual(len(p["forest"]), 1)
        self.assertIn(pay, g["clearing"])
        self.assertIn(deck_top, g["clearing"])  # revealed
        self.assertEqual(len(p["hand"]), 1)     # Beech effect
        self.assertEqual(g["current"], 1)

    def test_sapling_free_no_reveal(self):
        g = bare_game()
        cid = find("Wolf")[0]
        g["players"][0]["hand"] = [cid]
        deck_before = len(g["deck"])
        act(g, f"sapling_{cid}")
        p = g["players"][0]
        self.assertTrue(p["forest"][0]["sapling"])
        self.assertEqual(len(g["deck"]), deck_before)
        self.assertEqual(g["clearing"], [])
        self.assertEqual(g["current"], 1)

    def test_dweller_needs_tree_and_slot(self):
        g = bare_game()
        hare, half = find("European Hare")
        g["players"][0]["hand"] = [hare]
        self.assertTrue(F.apply_action(
            g, 0, f"play_{hare}_{half}", random.Random(1)))
        g["players"][0]["forest"] = [tree("Oak")]
        act(g, f"play_{hare}_{half}")   # cost 0 -> place step
        self.assertEqual(g["step"], "place")
        slot = F._slot_for(hare, half)
        act(g, f"place_0_{slot}")
        self.assertEqual(
            g["players"][0]["forest"][0]["slots"][slot],
            [[hare, half]])

    def test_hare_sharing_and_toad_pair_limit(self):
        g = bare_game()
        hares = [cid for cid in sorted(F.CARDS)
                 if "European Hare" in F.card_species(cid)][:3]
        g["players"][0]["forest"] = [tree("Oak")]
        g["players"][0]["hand"] = list(hares)
        for cid in hares:
            half = F.card_species(cid).index("European Hare")
            g["current"] = 0
            g["step"] = "choose"
            act(g, f"play_{cid}_{half}")
            act(g, f"place_0_{F._slot_for(cid, half)}")
        slots = g["players"][0]["forest"][0]["slots"]
        self.assertEqual(sum(len(v) for v in slots.values()), 3)
        # Toads: two may share, a third may not join the pair.
        toads = [cid for cid in sorted(F.CARDS)
                 if "Common Toad" in F.card_species(cid)][:3]
        g2 = bare_game()
        g2["players"][0]["forest"] = [tree("Oak")]
        g2["players"][0]["hand"] = list(toads)
        placed_slots = []
        for cid in toads[:2]:
            half = F.card_species(cid).index("Common Toad")
            g2["current"] = 0
            g2["step"] = "choose"
            act(g2, f"play_{cid}_{half}")
            placements = F._legal_placements(
                g2["players"][0], cid, half)
            ti, slot = placements[0]
            placed_slots.append(slot)
            act(g2, f"place_{ti}_{slot}")
        third = toads[2]
        half = F.card_species(third).index("Common Toad")
        placements = F._legal_placements(
            g2["players"][0], third, half)
        self.assertNotIn((0, placed_slots[0]), placements)

    def test_clearing_wipe_at_ten(self):
        g = bare_game()
        g["clearing"] = list(range(20, 29))  # 9 cards
        birch, _ = find("Birch")             # cost 0 tree
        pay = None
        g["players"][0]["hand"] = [birch]
        act(g, f"play_{birch}_0")  # reveals 1 -> clearing 10
        self.assertEqual(g["clearing"], [])
        self.assertEqual(len(g["box"]), 10)

    def test_winter_draw_and_third_ends(self):
        g = bare_game()
        winters = [c for c in F.CARDS if F.is_winter(c)]
        g["deck"] = [find("Birch")[0], find("Oak")[0], winters[0]]
        act(g, "draw_deck")  # winter set aside, replacement drawn
        self.assertEqual(g["winter"], 1)
        self.assertEqual(len(g["players"][0]["hand"]), 1)
        self.assertEqual(g["step"], "drawing")
        g2 = bare_game()
        g2["winter"] = 2
        g2["deck"] = [find("Oak")[0], winters[2]]
        act(g2, "draw_deck")
        self.assertEqual(g2["phase"], "game_end")
        self.assertTrue(g2["winners"])

    def test_bonus_only_when_all_payment_matches(self):
        # Hedgehog (cost 1, bonus receive 1): matching payment
        # draws an extra card, non-matching does not.
        for matching in (True, False):
            g = bare_game()
            hedge, half = find("Hedgehog")
            symbol = F.half_symbol(hedge, half)
            pay = None
            for cid in sorted(F.CARDS):
                if cid == hedge:
                    continue
                if (symbol in F.card_symbols(cid)) == matching:
                    pay = cid
                    break
            g["players"][0]["forest"] = [tree("Oak")]
            g["players"][0]["hand"] = [hedge, pay]
            act(g, f"play_{hedge}_{half}")
            act(g, f"pay_{pay}")
            act(g, "confirm_pay")
            act(g, f"place_0_{F._slot_for(hedge, half)}")
            self.assertEqual(len(g["players"][0]["hand"]),
                             1 if matching else 0)


class TestEffects(unittest.TestCase):
    def _play_dweller(self, g, species, hand_extra=(), symbol=None):
        cid, half = find(species, symbol=symbol)
        g["players"][0]["hand"] = [cid] + list(hand_extra)
        act(g, f"play_{cid}_{half}")
        if g["step"] == "pay":
            cost = F.species_cost(species)
            for pay in list(g["players"][0]["hand"]):
                if pay != cid and cost:
                    act(g, f"pay_{pay}")
                    cost -= 1
            act(g, "confirm_pay")
        if g["step"] == "place":
            ti, slot = F._legal_placements(
                g["players"][0], cid, half)[0]
            act(g, f"place_{ti}_{slot}")
        return cid, half

    def test_extra_turn_jay(self):
        g = bare_game()
        g["players"][0]["forest"] = [tree("Oak")]
        self._play_dweller(g, "Eurasian Jay",
                           hand_extra=[find("Birch")[0]])
        self.assertEqual(g["current"], 0)  # another turn
        self.assertEqual(g["step"], "choose")

    def test_free_play_bonus_no_own_effect(self):
        # Badger bonus (matching payment): play a paw free; the
        # free Beech Marten must not trigger its receive effect.
        g = bare_game()
        g["players"][0]["forest"] = [tree("Oak")]
        badger, half = find("European Badger")
        symbol = F.half_symbol(badger, half)
        pay = next(c for c in sorted(F.CARDS)
                   if c != badger and symbol in F.card_symbols(c))
        marten, mhalf = find("Beech Marten")
        g["players"][0]["hand"] = [badger, pay, marten]
        act(g, f"play_{badger}_{half}")
        act(g, f"pay_{pay}")
        act(g, "confirm_pay")
        ti, slot = F._legal_placements(
            g["players"][0], badger, half)[0]
        act(g, f"place_{ti}_{slot}")
        self.assertEqual(g["step"], "free")
        act(g, f"free_{marten}_{mhalf}")
        ti, slot = F._legal_placements(
            g["players"][0], marten, mhalf)[0]
        act(g, f"place_{ti}_{slot}")
        self.assertEqual(g["players"][0]["hand"], [])  # no receive
        self.assertEqual(g["current"], 1)

    def test_gnat_bats_free(self):
        g = bare_game()
        g["players"][0]["forest"] = [tree("Oak"), tree("Birch")]
        bat, bhalf = find("Barbastelle Bat")
        self._play_dweller(g, "Gnat", hand_extra=[bat])
        self.assertEqual(g["step"], "gnat")
        act(g, f"free_{bat}_{bhalf}")
        ti, slot = F._legal_placements(
            g["players"][0], bat, bhalf)[0]
        act(g, f"place_{ti}_{slot}")
        # No bats left: the Gnat step auto-advances, turn ends.
        self.assertEqual(g["current"], 1)

    def test_mole_plays_more_paying(self):
        g = bare_game()
        g["players"][0]["forest"] = [tree("Oak")]
        birch = find("Birch")[0]
        pays = [find("European Hare")[0], find("Gnat")[0],
                find("Squeaker")[0]]
        self._play_dweller(g, "Mole", hand_extra=pays + [birch])
        self.assertEqual(g["step"], "mole")
        act(g, f"mole_{birch}_0")  # free tree, receive 1 effect
        self.assertEqual(g["step"], "mole")
        act(g, "done_mole")
        self.assertEqual(g["current"], 1)
        self.assertEqual(len(g["players"][0]["forest"]), 2)

    def test_raccoon_cave_swap(self):
        g = bare_game()
        g["players"][0]["forest"] = [tree("Oak")]
        junk = [find("European Hare")[0], find("Gnat")[0]]
        self._play_dweller(
            g, "Raccoon",
            hand_extra=junk + [find("Birch")[0]])
        self.assertEqual(g["step"], "raccoon")
        for cid in junk:
            if cid in g["players"][0]["hand"]:
                act(g, f"cave_{cid}")
        act(g, "confirm_raccoon")
        self.assertEqual(len(g["players"][0]["cave"]),
                         len([c for c in junk
                              if c in g["players"][0]["cave"]]))
        self.assertEqual(g["current"], 1)

    def test_brown_bear_scoops_clearing_after_payment(self):
        g = bare_game()
        g["players"][0]["forest"] = [tree("Oak")]
        g["clearing"] = [find("Linden")[0], find("Sycamore")[0]]
        pays = [find("European Hare")[0], find("Gnat")[0],
                find("Squeaker")[0]]
        self._play_dweller(g, "Brown Bear", hand_extra=pays)
        # Clearing (2) + payment (3) all land in the cave.
        self.assertEqual(len(g["players"][0]["cave"]), 5)
        self.assertEqual(g["clearing"], [])

    def test_mushroom_triggers(self):
        # Fly Agaric in forest: playing a paw card draws 1.
        g = bare_game()
        fly = dweller("Fly Agaric")
        g["players"][0]["forest"] = [
            tree("Oak", {"bottom": [fly]}), tree("Birch")]
        hare, half = find("European Hare")  # paw, cost 0
        g["players"][0]["hand"] = [hare]
        act(g, f"play_{hare}_{half}")
        ti, slot = F._legal_placements(
            g["players"][0], hare, half)[0]
        act(g, f"place_{ti}_{slot}")
        self.assertEqual(len(g["players"][0]["hand"]), 1)
        # Chanterelle: playing a real tree draws 1; a sapling
        # does not.
        for sapling_play in (False, True):
            g = bare_game()
            chant = dweller("Chanterelle")
            g["players"][0]["forest"] = [
                tree("Oak", {"bottom": [chant]})]
            birch = find("Birch")[0]  # cost 0, receive 1 itself
            g["players"][0]["hand"] = [birch]
            act(g, f"sapling_{birch}" if sapling_play
                else f"play_{birch}_0")
            self.assertEqual(len(g["players"][0]["hand"]),
                             0 if sapling_play else 2)
        # Parasol (below) / Penny Bun (atop).
        for mushroom, slot_name in (("Parasol Mushroom", "bottom"),
                                    ("Penny Bun", "top")):
            g = bare_game()
            g["players"][0]["forest"] = [
                tree("Oak", {"bottom": [dweller(mushroom)]})
                if slot_name == "top" else
                tree("Oak", {"top": [dweller(mushroom)]})]
            # Play a vCard half into the triggering slot.
            cid, half = next(
                (c, h) for c in sorted(F.CARDS)
                for h in (0, 1)
                if F.card_type(c) == "vCard"
                and F._slot_for(c, h) == slot_name
                and F.species_cost(F.half_name(c, h)) == 0
                and F.half_name(c, h) != mushroom)
            g["players"][0]["hand"] = [cid]
            act(g, f"play_{cid}_{half}")
            act(g, f"place_0_{slot_name}")
            self.assertEqual(len(g["players"][0]["hand"]), 1,
                             mushroom)


class TestScoring(unittest.TestCase):
    def score_forest(self, forest, cave=0, other=None):
        g = bare_game()
        g["players"][0]["forest"] = forest
        g["players"][0]["cave"] = list(range(cave))
        if other is not None:
            g["players"][1]["forest"] = other
        return F.score(g, 0)

    def test_trees_and_cave(self):
        self.assertEqual(self.score_forest([tree("Birch")]), 1)
        self.assertEqual(self.score_forest([tree("Douglas Fir")]), 5)
        self.assertEqual(self.score_forest([], cave=3), 3)
        # Linden majority (tie counts) 3 each vs 1 each.
        self.assertEqual(self.score_forest(
            [tree("Linden"), tree("Linden")],
            other=[tree("Linden")]), 6)
        self.assertEqual(self.score_forest(
            [tree("Linden")],
            other=[tree("Linden"), tree("Linden")]), 1)
        # Beech threshold, Horse Chestnut set.
        self.assertEqual(self.score_forest(
            [tree("Beech")] * 3), 0)
        self.assertEqual(self.score_forest(
            [tree("Beech")] * 4), 20)
        for n, pts in ((1, 1), (2, 4), (3, 9), (7, 49), (9, 49)):
            self.assertEqual(self.score_forest(
                [tree("Horse Chestnut")] * n), pts)
        # Sycamore counts saplings; Silver Fir per attached.
        self.assertEqual(self.score_forest(
            [tree("Sycamore"), sapling(), sapling()]), 3)
        fir = tree("Silver Fir", {
            "top": [dweller("Moss")],
            "left": [dweller("European Hare"),
                     dweller("European Hare")]})
        self.assertEqual(self.score_forest([fir]),
                         2 * 3 + 2 * 2)  # fir + hares n each

    def test_all_eight_species(self):
        forest = [tree(name) for name in F.TREE_SPECIES]
        # Oak 10 + Linden 3 (most) + Birch 1 + Douglas 5 +
        # Sycamore 8 + Horse Chestnut 1; Beech/Silver Fir 0.
        self.assertEqual(self.score_forest(forest), 28)
        forest[1] = tree("Oak", {"bottom": [dweller(
            "Wild Strawberries")]})
        self.assertEqual(self.score_forest(forest), 38)

    def test_bee_adjustments(self):
        bee = dweller("Violet Carpenter Bee")
        # 3 Beeches + bee on one = counts as 4 for the threshold.
        forest = [tree("Beech", {"left": [bee]}),
                  tree("Beech"), tree("Beech")]
        self.assertEqual(self.score_forest(forest), 15)
        # 2 Horse Chestnuts + bee scores as 3.
        forest = [tree("Horse Chestnut", {"left": [bee]}),
                  tree("Horse Chestnut")]
        self.assertEqual(self.score_forest(forest), 9)
        # Bee helps Moss reach 10 trees.
        forest = [tree("Birch", {"left": [bee]})] \
            + [sapling() for _ in range(8)]
        forest[1] = tree("Oak", {"bottom": [dweller("Moss")]})
        self.assertEqual(self.score_forest(forest),
                         1 + 10)  # birch + moss

    def test_sets(self):
        def with_dwellers(names):
            slots = {}
            forest = []
            pool = list(names)
            while pool:
                chunk, pool = pool[:4], pool[4:]
                slot_map = {}
                for slot, name in zip(
                        ("top", "bottom", "left", "right"), chunk):
                    slot_map[slot] = [dweller(name)]
                forest.append(tree("Birch", slot_map))
            return forest
        butterflies = ["Camberwell Beauty", "Large Tortoiseshell",
                       "Peacock Butterfly", "Purple Emperor",
                       "Silver-Washed Fritillary"]
        for n, pts in ((1, 0), (2, 3), (3, 6), (4, 12), (5, 20)):
            forest = with_dwellers(butterflies[:n])
            self.assertEqual(self.score_forest(forest),
                             pts + len(forest), n)
        # Two sets: 5 different + 2 different = 20 + 3.
        forest = with_dwellers(butterflies + butterflies[:2])
        self.assertEqual(self.score_forest(forest),
                         23 + len(forest))
        for n, pts in ((1, 0), (2, 10), (3, 15), (4, 20)):
            forest = with_dwellers(["Fireflies"] * n)
            self.assertEqual(self.score_forest(forest),
                             pts + len(forest), n)
        for n, pts in ((1, 5), (2, 15), (3, 25)):
            forest = with_dwellers(["Fire Salamander"] * n)
            self.assertEqual(self.score_forest(forest),
                             pts + len(forest), n)

    def test_hares_toads_bats(self):
        hares = [dweller("European Hare") for _ in range(5)]
        forest = [tree("Birch", {"left": hares})]
        self.assertEqual(self.score_forest(forest), 1 + 25)
        toads = [dweller("Common Toad"), dweller("Common Toad")]
        forest = [tree("Birch", {"bottom": toads})]
        self.assertEqual(self.score_forest(forest), 1 + 10)
        forest = [tree("Birch", {"bottom": toads[:1]})]
        self.assertEqual(self.score_forest(forest), 1)
        bats = ["Barbastelle Bat", "Bechstein's Bat",
                "Greater Horseshoe Bat"]
        forest = [tree("Birch", {"left": [dweller(bats[0])],
                                 "right": [dweller(bats[1])]}),
                  tree("Birch", {"left": [dweller(bats[2])]})]
        self.assertEqual(self.score_forest(forest), 2 + 15)
        forest = [tree("Birch", {"left": [dweller(bats[0])],
                                 "right": [dweller(bats[1])]})]
        self.assertEqual(self.score_forest(forest), 1)

    def test_conditional_and_per_tag(self):
        # Chaffinch on Beech, Red Squirrel on Oak, dormouse+bat.
        forest = [tree("Beech", {"top": [dweller("Chaffinch")]}),
                  tree("Oak", {"top": [dweller("Red Squirrel")],
                               "left": [dweller(
                                   "European Fat Dormouse")],
                               "right": [dweller(
                                   "Barbastelle Bat")]})]
        self.assertEqual(self.score_forest(forest), 5 + 5 + 15)
        # Lynx needs Roe Deer; Wild Boar needs Squeaker.
        forest = [tree("Birch", {"left": [dweller("Lynx")],
                                 "right": [dweller("Wild Boar")]})]
        self.assertEqual(self.score_forest(forest), 1)
        forest = [tree("Birch", {"left": [dweller("Lynx")],
                                 "right": [dweller("Roe Deer",
                                                    symbol="Birch")]}),
                  tree("Birch", {"left": [dweller("Wild Boar")],
                                 "right": [dweller("Squeaker")]})]
        # lynx 10 + roe 3*(2 birch trees + own symbol) + boar 10
        # + squeaker 1 + birches 2
        self.assertEqual(self.score_forest(forest),
                         10 + 9 + 10 + 1 + 2)
        # Per-tag: Goshawk 3/bird (2 birds), Bullfinch 2/insect
        # (no insects here).
        forest = [tree("Birch", {"top": [dweller("Goshawk")],
                                 "bottom": [dweller("Bullfinch")]})]
        self.assertEqual(self.score_forest(forest), 1 + 6)
        # Beech Marten per fully occupied tree.
        full = tree("Birch", {
            "top": [dweller("Moss")],
            "bottom": [dweller("Moss")],
            "left": [dweller("European Hare")],
            "right": [dweller("Squeaker")]})
        forest = [full,
                  tree("Birch", {"left": [dweller("Beech Marten")]})]
        # birches 2 + squeaker 1 + hare 1 + marten 5
        self.assertEqual(self.score_forest(forest), 9)
        # Woodpecker most trees (saplings included, tie ok).
        forest = [tree("Birch", {"top": [dweller(
            "Great Spotted Woodpecker")]}), sapling()]
        self.assertEqual(self.score_forest(
            forest, other=[tree("Birch"), tree("Birch")]), 1 + 10)


class TestStateAndNpc(unittest.TestCase):
    def test_state_privacy(self):
        g = make_game(3, seed=11)
        g["step"] = "choose"
        g["ctx"] = {}
        state = F.state_for_player(g, 0)
        self.assertEqual(state["players"][0]["hand"],
                         g["players"][0]["hand"])
        for i in (1, 2):
            self.assertEqual(state["players"][i]["hand"], [])
            self.assertEqual(state["players"][i]["hand_count"], 6)
        self.assertEqual(state["deck_count"], len(g["deck"]))
        self.assertNotIn("deck", state)
        # Options name hand cards: only the actor sees them.
        actor = F.actor_index(g)
        other = (actor + 1) % 3
        self.assertTrue(F.state_for_player(g, actor)
                        ["pending_options"])
        self.assertEqual(F.state_for_player(g, other)
                         ["pending_options"], [])
        self.assertIn("species", state)
        self.assertIn("winter", state)
        self.assertIn("clearing", state)

    def test_npc_full_games(self):
        for n in (2, 3, 4, 5):
            for seed in range(4):
                g = make_game(n, seed=seed, npcs=range(n))
                frames = []
                F.autoplay_npcs(
                    g, rng=random.Random(seed + 100),
                    on_step=lambda game: frames.append(
                        copy.deepcopy(game["step"])))
                self.assertEqual(g["phase"], "game_end", (n, seed))
                self.assertEqual(total_cards(g), 161)
                self.assertTrue(frames)
                self.assertTrue(g["winners"])

    def test_every_reachable_state_has_options(self):
        # Random legal play must never strand the actor.
        rng = random.Random(5)
        g = make_game(3, seed=5)
        for _ in range(4000):
            if g["phase"] != "play":
                break
            opts = [o for o in F.pending_options(g)
                    if o["enabled"]]
            self.assertTrue(opts, g["step"])
            err = F.apply_action(g, F.actor_index(g),
                                 rng.choice(opts)["id"], rng)
            self.assertIsNone(err)
        self.assertEqual(g["phase"], "game_end")
        self.assertEqual(total_cards(g), 161)


if __name__ == "__main__":
    unittest.main()
