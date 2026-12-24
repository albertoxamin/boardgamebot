"""FB-0302: Black Flag NPC seats play by themselves via autoplay_npcs,
including resolving their own pending defence decisions mid-resolution."""
import copy
import json
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import blackflag as bf


class BlackFlagNpcAutoplayTests(unittest.TestCase):
    def make_game(self, players=4, npc_seats=(1, 2, 3), seed=1):
        game = bf.new_game(7, 42, "Ada")
        game["seed"] = seed
        for index in range(1, players):
            self.assertIsNone(bf.join_game(game, 42 + index, f"P{index + 1}"))
        for index in npc_seats:
            game["players"][index]["npc"] = True
            game["players"][index]["user_id"] = -1 - index
            game["players"][index]["name"] = f"🤖 NPC {index}"
        events = []
        self.assertIsNone(bf.start_game(game, events))
        return game, events

    def assert_human_or_over(self, game, human=0):
        if game["phase"] == "playing":
            self.assertEqual(bf.actor(game), human,
                             f"control stuck on NPC actor {bf.actor(game)} "
                             f"pending={game.get('pending')}")

    def test_pass_available_with_nonempty_hand_and_no_defense(self):
        game, events = self.make_game()
        game["players"][0].update(captain=910, hand=[929])
        bf._start_pending(game, "shot", 1, 0, 1, 929, events)
        board = bf.board_json(game, 42)
        self.assertEqual(board["legal"]["defend"], [])
        self.assertTrue(board["legal"]["pass"])
        self.assertTrue(board["can_act"])
        self.assertFalse(bf.board_json(game, 999)["legal"]["pass"])
        self.assertIsNone(bf.apply_action(game, 0, "pass", {}, events))
        self.assertIsNone(game["pending"])

    def test_npc_turns_auto_resolve_and_return_to_human(self):
        game, _ = self.make_game()
        game["current"] = 1
        game["pending"] = None
        events = []
        # Autoplay must run every NPC turn/decision until the human is
        # the actor again.
        bf.autoplay_npcs(game, events, random.Random(3))
        self.assert_human_or_over(game)
        if game["phase"] == "playing":
            self.assertTrue(any("🤖 NPC" in event for event in events), events)
            self.assertTrue(game["log"], "NPC moves should reach the board log")

    def test_human_plus_three_npcs_game_finishes(self):
        game, events = self.make_game(seed=2)
        rng = random.Random(9)
        for _ in range(2000):
            bf.autoplay_npcs(game, events, rng)
            if game["phase"] != "playing":
                break
            self.assert_human_or_over(game)
            # Passive human: pass defence, take a ship if needed, end turn.
            if game.get("pending"):
                err = bf.apply_action(game, 0, "pass", {}, events)
            elif not game["players"][0]["ship"]:
                err = bf.apply_action(game, 0, "ship", {"choice": 0}, events)
            else:
                err = bf.apply_action(game, 0, "end", {}, events)
            self.assertIsNone(err)
        self.assertEqual(game["phase"], "game_end")
        self.assertTrue(game["winners"] or game["end_reason"])
        json.dumps(game)

    def test_all_npc_games_finish(self):
        for players, seed in [(4, 0), (4, 1), (4, 2), (6, 1), (8, 2)]:
            with self.subTest(players=players, seed=seed):
                game, events = self.make_game(
                    players=players, npc_seats=tuple(range(players)), seed=seed + 1)
                bf.autoplay_npcs(game, events, random.Random(seed))
                self.assertEqual(game["phase"], "game_end",
                                 f"turn={game['turn']} chest={game['chest']} "
                                 f"hourglass={game['hourglass']}")
                self.assertTrue(game["end_reason"])
                json.dumps(game)

    def pending_shot(self, damage=2, barrels=1, hand=(918,), source=929):
        game, events = self.make_game()
        npc = game["players"][1]
        npc["hand"] = list(hand)
        npc["barrels"] = barrels
        npc["equipment"] = []
        game["players"][0]["equipment"] = []
        game["current"] = 0
        game["pending"] = {"kind": "shot", "attacker": 0, "target": 1,
                           "damage": damage, "source": source}
        return game, events

    def test_npc_defends_against_sinking_shot_mid_resolution(self):
        game, events = self.pending_shot(damage=2, barrels=1, hand=(918,))
        bf.autoplay_npcs(game, events, random.Random(3))
        self.assertIsNone(game["pending"])
        self.assertEqual(game["players"][1]["barrels"], 1)
        self.assertNotIn(918, game["players"][1]["hand"])
        self.assert_human_or_over(game)

    def test_npc_saves_parley_on_small_hit(self):
        game, events = self.pending_shot(damage=1, barrels=4, hand=(918,), source=942)
        bf.autoplay_npcs(game, events, random.Random(3))
        self.assertIsNone(game["pending"])
        self.assertEqual(game["players"][1]["barrels"], 3)
        self.assertIn(918, game["players"][1]["hand"])

    def test_npc_counterbarrage_hands_pending_back_to_human(self):
        game, events = self.pending_shot(damage=2, barrels=1, hand=(919,))
        game["players"][0]["barrels"] = 1
        bf.autoplay_npcs(game, events, random.Random(3))
        # Counterbarrage cancels the shot and shoots the human attacker:
        # autoplay must stop with the human as pending target.
        self.assertIsNotNone(game["pending"])
        self.assertEqual(game["pending"]["target"], 0)
        self.assertEqual(bf.actor(game), 0)

    def test_npc_without_ship_takes_one_and_plays_turn(self):
        game, events = self.make_game()
        npc = game["players"][1]
        npc["ship"] = None
        npc["barrels"] = 0
        game["current"] = 1
        game["pending"] = None
        bf.autoplay_npcs(game, events, random.Random(3))
        self.assertIsNotNone(npc["ship"])
        self.assertGreater(npc["barrels"], 0)
        self.assert_human_or_over(game)

    def test_autoplay_on_step_frames_tick_through_npc_turns(self):
        # NPC replay ticks: on_step fires before the first NPC action
        # (NPC to act) and after each distinct action, across the
        # back-to-back NPC seats; the last frame is the final board.
        game, _ = self.make_game()
        game["current"] = 1
        game["pending"] = None
        frames = []
        bf.autoplay_npcs(
            game, [], random.Random(3),
            on_step=lambda g: frames.append(copy.deepcopy(bf.board_json(g, 42))))
        self.assertGreaterEqual(len(frames), 3, frames)
        self.assertEqual(frames[0]["actor"], 1)
        self.assertTrue(frames[0]["players"][1]["npc"])
        self.assertEqual(frames[-1], bf.board_json(game, 42))
        self.assertNotEqual(frames[0], frames[-1])
        # Snapshots: later mutation does not reach earlier frames.
        game["players"][1]["doubloons"] += 99
        self.assertNotEqual(frames[-1]["players"][1]["doubloons"],
                            game["players"][1]["doubloons"])

    def test_autoplay_on_step_no_frame_when_human_to_act(self):
        game, _ = self.make_game()
        game["current"] = 0
        game["pending"] = None
        frames = []
        bf.autoplay_npcs(game, [], random.Random(3),
                         on_step=lambda g: frames.append(g))
        self.assertEqual(frames, [])

    def test_autoplay_noop_in_lobby(self):
        game = bf.new_game(7, -1, "🤖 NPC")
        game["players"][0]["npc"] = True
        events = []
        bf.autoplay_npcs(game, events, random.Random(3))
        self.assertEqual(game["phase"], "lobby")
        self.assertEqual(events, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
