import os, random, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
import everbloom as EV


def started(humans=2, npcs=0, rival="off", seed=7):
    rng = random.Random(seed)
    g = EV.new_game(1, 42, "Ada", rng)
    g["rival"] = rival
    for i in range(humans - 1):
        g["players"].append(EV.new_player(100 + i, f"Human{i}"))
    for i in range(npcs):
        p = EV.new_player(-1 - i, f"NPC{i}")
        p["npc"] = True
        g["players"].append(p)
    assert EV.start_game(g, rng) is None
    return g, rng


def drive(g, rng):
    for p in g["players"]:
        p["npc"] = True
    EV.autoplay_npcs(g, rng=rng)
    return g


class DataTests(unittest.TestCase):
    def test_hybrid_table(self):
        cards = [EV.hybrid_card(n) for n in range(1, 51)]
        for biome in ("aquatic", "forest", "desert", "tundra", "jungle"):
            self.assertEqual(
                sum(1 for c in cards if c["biome"] == biome), 10)
        self.assertEqual(sum(1 for c in cards if c["cost"] == 0), 5)
        self.assertTrue(all(c["nectar"] == (2 if c["cost"] == 0 else c["cost"])
                            for c in cards))

    def test_events_and_bloom(self):
        self.assertEqual(len(EV._EVENTS), 20)
        self.assertEqual(len(EV.BLOOM), 25)
        self.assertEqual(len(EV.RIVAL_CARDS), 18)


class SetupTests(unittest.TestCase):
    def test_solo_adds_rival(self):
        g, _ = started(humans=1)
        self.assertEqual(len(g["players"]), 2)
        self.assertTrue(g["players"][1]["rival"])
        self.assertEqual(g["rival"], "normal")

    def test_two_player_rival_optional(self):
        g, _ = started(humans=2, rival="hard")
        self.assertEqual(len(g["players"]), 3)

    def test_toggle_lobby_only(self):
        g = EV.new_game(1, 42, "Ada")
        self.assertIsNone(EV.toggle_option(g, "rival"))
        self.assertEqual(g["rival"], "normal")
        g2, _ = started()
        self.assertIsNotNone(EV.toggle_option(g2, "rival"))

    def test_draft_then_wilderness(self):
        g, rng = started()
        self.assertEqual(g["phase"], "setup")
        while g["phase"] == "setup":
            actor = g["actor"]
            opts = EV.pending_options(g)
            self.assertTrue(opts)
            self.assertIsNone(
                EV.apply_action(g, actor, opts[0]["id"], rng))
        self.assertEqual(g["phase"], "wilderness")
        self.assertIsNotNone(EV.current_player(g))


class PlayTests(unittest.TestCase):
    def test_illegal_actor_and_action(self):
        g, rng = started()
        actor = g["actor"]
        other = 1 - actor
        self.assertIsNotNone(EV.apply_action(
            g, other, EV.pending_options(g)[0]["id"], rng))
        self.assertIsNotNone(EV.apply_action(g, actor, "bogus", rng))

    def test_full_games_reach_end(self):
        for humans, npcs, rival in [(1, 0, "normal"), (1, 0, "hard"),
                                    (2, 0, "hard"), (2, 2, "off"),
                                    (1, 3, "off")]:
            g, rng = started(humans=max(humans, 1), npcs=npcs,
                             rival=rival, seed=humans * 10 + npcs)
            drive(g, rng)
            self.assertEqual(g["phase"], "game_end", (humans, npcs, rival))
            self.assertIsNotNone(g["winner_id"])

    def test_privacy(self):
        g, rng = started()
        drive(g, rng)
        spec = EV.state_for_player(g, 10 ** 9)
        for entry in spec["players"]:
            self.assertNotIn("nectar_cards", entry)
            self.assertNotIn("draft", entry)
        mine = EV.state_for_player(g, 0)
        self.assertIn("nectar_cards", mine["players"][0])
        self.assertNotIn("nectar_cards", mine["players"][1])

    def test_npc_replay_frames(self):
        g, rng = started(humans=1, npcs=1)
        frames = []
        for p in g["players"]:
            p["npc"] = True
        EV.autoplay_npcs(g, rng=rng, on_step=lambda gg: frames.append(1))
        self.assertGreater(len(frames), 5)
        self.assertEqual(g["phase"], "game_end")


if __name__ == "__main__":
    unittest.main()
