import copy
import os
import random
import unittest
from unittest.mock import patch

import cafebaras as CB
import bot
import game_registry as GR
import web_assets

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def make_game(players=2, seed=7):
    g = CB.new_game(9, 1, "Alice")
    for i in range(2, players + 1):
        g["players"].append(CB.new_player(i, f"P{i}"))
    ev = []
    err = CB.start_game(g, ev, rng=random.Random(seed))
    assert err is None, err
    return g, ev


def set_cafe(p, cards, counter=400):
    p["counter"] = counter
    p["cafe"] = list(cards)


class DataTests(unittest.TestCase):
    def test_deck_is_83_cards_in_21_groups(self):
        self.assertEqual(len(CB.DECK_IDS), 83)
        self.assertEqual(len(CB.CAFE_DEFS), 21)
        ids = [cid for _key, group in CB.CAFE_GROUPS for cid in group]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(CB.DECK_IDS))
        self.assertNotIn(941, CB.CARD_KEYS)

    def test_every_cafe_card_has_a_representative_and_full_data(self):
        for key, ids in CB.CAFE_GROUPS:
            self.assertTrue(ids, key)
            d = CB.CAFE_DEFS[key]
            self.assertTrue(d["name"])
            self.assertIn(d["kind"], ("food", "decor"))
            self.assertIn(d["subtype"], CB.FOOD_TYPES + CB.DECOR_TYPES)
            self.assertGreaterEqual(d["cost"], 0)
            self.assertEqual(len(d["desires"]), 3)
            self.assertIn(d["decor"], CB.DECOR_TYPES)
            self.assertTrue(0 <= d["loved"] < 3)
            self.assertIsNotNone(CB.sprite_of(ids[0]))

    def test_counters_and_guests_are_complete(self):
        self.assertEqual(len(CB.COUNTERS), 4)
        self.assertEqual(len(CB.GUESTS), 12)
        for cid, c in CB.COUNTERS.items():
            self.assertIn(c["subtype"], ("coffee", "tea"))
            self.assertIsNotNone(CB.sprite_of(cid))
        for gid, guest in CB.GUESTS.items():
            self.assertTrue(guest["name"])
            self.assertTrue(guest["text"])
            self.assertIsNotNone(CB.sprite_of(gid))
        self.assertEqual(len(CB.EQUIPMENT), 8)


class SetupTests(unittest.TestCase):
    def test_player_count(self):
        g = CB.new_game(1, 1, "A")
        self.assertEqual(CB.start_game(g, []), "Need 2-4 players to start.")
        for i in range(2, 6):
            g["players"].append(CB.new_player(i, f"P{i}"))
        self.assertEqual(CB.start_game(g, []), "Need 2-4 players to start.")

    def test_setup_deals_hands_display_guests_and_counters(self):
        for n in (2, 3, 4):
            g, _ = make_game(n)
            self.assertEqual(g["phase"], "play")
            self.assertEqual(len(g["display"]), CB.DISPLAY_SIZE)
            self.assertEqual(len(g["guests"]), CB.GUEST_DISPLAY)
            self.assertEqual(len(g["deck"]), 83 - CB.DISPLAY_SIZE - n * CB.HAND_SIZE)
            self.assertEqual(len({p["counter"] for p in g["players"]}), n)
            for p in g["players"]:
                self.assertEqual(len(p["hand"]), CB.HAND_SIZE)
                self.assertEqual(p["coins"], 7)
                self.assertIn(p["counter"], CB.COUNTERS)

    def test_cafe_counts_include_counter(self):
        p = CB.new_player(1, "A")
        set_cafe(p, [836, 836, 923], counter=400)
        counts = CB.cafe_counts(p)
        self.assertEqual(counts["food"]["coffee"], 1)
        self.assertEqual(counts["food"]["sweet"], 2)
        self.assertEqual(counts["decor"]["rustic"], 1)
        self.assertEqual(counts["names"]["Cookie"], 2)
        no_counter = CB.cafe_counts(p, include_counter=False)
        self.assertEqual(no_counter["food"]["coffee"], 0)


class ActionTests(unittest.TestCase):
    def test_add_pays_and_moves_to_cafe_then_refill_advances(self):
        g, _ = make_game(2)
        p = g["players"][0]
        cid = min(p["hand"], key=CB.card_cost)
        cost = CB.card_cost(cid)
        before = p["coins"]
        ev = []
        self.assertIsNone(CB.add_card(g, 1, cid, ev))
        self.assertEqual(p["coins"], before - cost)
        self.assertIn(cid, p["cafe"])
        self.assertNotIn(cid, p["hand"])
        self.assertEqual(g["turn_stage"], "refill")
        self.assertIn("Refill", CB.add_card(g, 1, p["hand"][0], ev))
        need = CB.HAND_SIZE - len(p["hand"])
        self.assertIsNone(CB.refill(g, 1, list(range(need)), ev))
        self.assertEqual(len(p["hand"]), CB.HAND_SIZE)
        self.assertEqual(g["current"], 1)
        self.assertEqual(g["turn_stage"], "action")

    def test_cannot_add_unaffordable_or_foreign_card(self):
        g, _ = make_game(2)
        p = g["players"][0]
        p["coins"] = 0
        cid = max(p["hand"], key=CB.card_cost)
        self.assertIn("need", CB.add_card(g, 1, cid, []).lower())
        self.assertIn("not your turn", CB.add_card(g, 2, cid, []))

    def test_serve_pays_loved_per_symbol_and_regular(self):
        g, _ = make_game(2)
        p = g["players"][0]
        set_cafe(p, [821, 836, 836, 923, 902], counter=400)
        p["hand"] = [800]
        before = p["coins"]
        ev = []
        self.assertIsNone(CB.serve_card(g, 1, 800, ev))
        # Tinto: loved coffee (1) + snack (1) + sweet (1 of 3 symbols).
        self.assertEqual(p["coins"], before + 3)
        self.assertIn(800, p["regulars"])
        self.assertNotIn(800, p["hand"])
        self.assertTrue(any("Regular" in e for e in ev))

    def test_serve_without_all_desires_discards(self):
        g, _ = make_game(2)
        p = g["players"][0]
        set_cafe(p, [821, 836, 923], counter=402)
        p["hand"] = [800]
        ev = []
        self.assertIsNone(CB.serve_card(g, 1, 800, ev))
        self.assertEqual(p["regulars"], [])
        self.assertIn(800, g["discard"])

    def test_refill_can_take_fewer_only_when_display_short(self):
        g, _ = make_game(2)
        p = g["players"][0]
        CB.add_card(g, 1, min(p["hand"], key=CB.card_cost), [])
        self.assertIn("Take", CB.refill(g, 1, [], []))
        p2 = g["players"][0]
        g["display"] = g["display"][:1]
        self.assertIsNone(CB.refill(g, 1, [0], []))


class GuestTests(unittest.TestCase):
    def test_writer_ignores_counter(self):
        p = CB.new_player(1, "A")
        set_cafe(p, [], counter=400)  # coffee counter
        self.assertFalse(CB.guest_satisfied({"players": [p]}, p, 702))
        set_cafe(p, [836, 836, 836, 836])
        self.assertTrue(CB.guest_satisfied({"players": [p]}, p, 702))

    def test_opening_act_needs_two_different_performers(self):
        p = CB.new_player(1, "A")
        set_cafe(p, [917, 917])
        self.assertFalse(CB.guest_satisfied({"players": [p]}, p, 704))
        set_cafe(p, [917, 919])
        self.assertTrue(CB.guest_satisfied({"players": [p]}, p, 704))

    def test_sweet_tooth_and_slurper_allow_ties(self):
        a = CB.new_player(1, "A")
        b = CB.new_player(2, "B")
        set_cafe(a, [836])
        set_cafe(b, [836])
        self.assertTrue(CB.guest_satisfied({"players": [a, b]}, a, 709))
        set_cafe(b, [836, 836])
        self.assertFalse(CB.guest_satisfied({"players": [a, b]}, a, 709))
        set_cafe(a, [821])
        set_cafe(b, [821])
        self.assertTrue(CB.guest_satisfied({"players": [a, b]}, a, 710))

    def test_guest_and_regular_points(self):
        g, _ = make_game(2)
        p = g["players"][0]
        set_cafe(p, [836, 836, 836, 836])
        p["regulars"] = [800, 801]
        p["coins"] = 5
        g["guests"] = [702] + [700] * 4
        score = CB.score_player(g, p)
        self.assertEqual(score["regulars"], 8)
        self.assertEqual(score["guests"], 6)
        self.assertEqual(score["coins"], 2)
        self.assertEqual(score["total"], score["cafe"] + 8 + 6 + 2)


class EndTests(unittest.TestCase):
    def test_regular_trigger_ends_after_others_get_a_turn(self):
        g, _ = make_game(3)
        p = g["players"][0]
        p["regulars"] = [800, 801, 802]
        CB._check_end_trigger(g, p)
        self.assertTrue(g["end_triggered"])
        CB._finish_turn(g, [])
        self.assertEqual(g["end_turns_left"], 2)
        self.assertEqual(g["phase"], "play")
        CB._finish_turn(g, [])
        self.assertEqual(g["end_turns_left"], 1)
        self.assertEqual(g["phase"], "play")
        CB._finish_turn(g, [])
        self.assertEqual(g["end_turns_left"], 0)
        self.assertEqual(g["phase"], "game_end")
        self.assertIsNotNone(g["winner"])

    def test_two_player_regular_target_is_four(self):
        g, _ = make_game(2)
        p = g["players"][0]
        p["regulars"] = [800, 801, 802]
        CB._check_end_trigger(g, p)
        self.assertFalse(g["end_triggered"])
        p["regulars"].append(803)
        CB._check_end_trigger(g, p)
        self.assertTrue(g["end_triggered"])

    def test_npc_autoplay_finishes_a_game(self):
        g, ev = make_game(3, seed=3)
        g["players"][1]["npc"] = True
        g["players"][2]["npc"] = True
        CB.autoplay_npcs(g, ev)
        for _ in range(400):
            if g["phase"] != "play":
                break
            if CB.current_player(g)["npc"]:
                CB.autoplay_npcs(g, ev)
                continue
            p = CB.current_player(g)
            legal = CB.legal_actions(g, p["user_id"])
            if legal["stage"] == "refill":
                CB.refill(g, p["user_id"], list(range(min(legal["needed"], len(g["display"])))), ev)
            else:
                choices = [c for c in p["hand"] if legal["add"].get(c, 99) <= p["coins"]]
                if choices:
                    CB.add_card(g, p["user_id"], choices[0], ev)
                else:
                    CB.serve_card(g, p["user_id"], p["hand"][0], ev)
                legal = CB.legal_actions(g, p["user_id"])
                if legal.get("stage") == "refill":
                    CB.refill(g, p["user_id"], list(range(min(legal["needed"], len(g["display"])))), ev)
        self.assertEqual(g["phase"], "game_end")
        self.assertIsNotNone(g["scores"])

    def test_autoplay_on_step_frames_tick_through_npc_turns(self):
        # NPC replay ticks: on_step fires before the first NPC action
        # (NPC to act) and after each Add/Serve/Refill, across the
        # back-to-back NPC seats; the last frame is the final board.
        g, ev = make_game(3, seed=3)
        g["players"][1]["npc"] = True
        g["players"][2]["npc"] = True
        g["current"] = 1
        frames = []
        CB.autoplay_npcs(
            g, ev,
            on_step=lambda gg: frames.append(copy.deepcopy(CB.board_json(gg, 1))))
        self.assertGreaterEqual(len(frames), 3, frames)
        self.assertEqual(frames[0]["current"], 1)
        self.assertTrue(frames[0]["players"][1]["npc"])
        self.assertEqual(frames[-1], CB.board_json(g, 1))
        self.assertNotEqual(frames[0], frames[-1])
        # Snapshots: later mutation does not reach earlier frames.
        g["players"][1]["coins"] += 99
        self.assertNotEqual(frames[-1]["players"][1]["coins"],
                            g["players"][1]["coins"])

    def test_autoplay_on_step_no_frame_when_human_to_act(self):
        g, ev = make_game(2, seed=3)
        g["players"][1]["npc"] = True
        g["current"] = 0
        frames = []
        CB.autoplay_npcs(g, ev, on_step=lambda gg: frames.append(gg))
        self.assertEqual(frames, [])


class BoardJsonTests(unittest.TestCase):
    def test_private_hand_only_for_viewer(self):
        g, _ = make_game(2)
        board = CB.board_json(g, 1)
        self.assertEqual(len(board["hand_cards"]), 4)
        self.assertTrue(all(c["id"] in g["players"][0]["hand"] for c in board["hand_cards"]))
        self.assertEqual(len(board["players"][0]["hand"]), 4)
        self.assertIsNone(board["players"][1]["hand"])
        other = CB.board_json(g, 2)
        self.assertTrue(all(c["id"] in g["players"][1]["hand"] for c in other["hand_cards"]))

    def test_public_cafe_cards_include_art_key(self):
        g, _ = make_game(2)
        cid = g["display"][0]
        card = CB.card_public(cid)
        self.assertIn("key", card)
        self.assertIn(card["key"], CB.CAFE_DEFS)

    def test_wiring_board_wrapper(self):
        g, _ = make_game(2)
        board = bot.cafebaras_board_json(g, 1)
        self.assertEqual(board["key"], "cafebaras")
        self.assertEqual(board["chat_id"], 9)
        self.assertTrue(board["can_act"])
        self.assertIn("log", board)
        self.assertEqual(bot.RENDERERS["cafebaras"], bot.cafebaras_render)


class WiringTests(unittest.TestCase):
    def test_registry_and_guide(self):
        spec = GR.GAMES_BY_KEY["cafebaras"]
        self.assertEqual(spec.command, "/cafebaras")
        self.assertEqual(spec.callback_prefix, "cb")
        self.assertEqual((spec.min_players, spec.max_players), (2, 4))
        self.assertIn("/assets/cafebaras/scripts/cafebaras.js", bot.GAME_JS_FILES)
        self.assertEqual(bot.RULES_BY_KEY["cafebaras"], CB.RULES)
        self.assertEqual(bot.guide_payload("cafebaras")["name"], spec.name)

    def test_art_files_exist_and_are_referenced(self):
        assets = web_assets.referenced_assets()
        for key, ids in CB.CAFE_GROUPS:
            rel = f"cafebaras/images/cafe_{key}.webp"
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "assets", rel)), rel)
            self.assertIn(rel, assets)
        for gid in CB.GUESTS:
            rel = f"cafebaras/images/guest_{gid}.webp"
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "assets", rel)), rel)
            self.assertIn(rel, assets)
        for cid in CB.COUNTERS:
            rel = f"cafebaras/images/counter_{cid}.webp"
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "assets", rel)), rel)
            self.assertIn(rel, assets)
        cover = os.path.join(ROOT, "assets", "shared", "images", "covers", "cafebaras.jpg")
        self.assertTrue(os.path.isfile(cover))
        self.assertEqual(bot.cover_path("cafebaras"), cover)

    def test_api_add_and_refill(self):
        g, _ = make_game(2)
        state = {"cafebaras": {"9": g}}
        p = g["players"][0]
        cid = min(p["hand"], key=CB.card_cost)
        with patch.object(bot, "send_board", return_value={"ok": False}):
            events, err = bot.cafebaras_api_move(state, 9, 1, {"action": "add", "card": cid})
            self.assertIsNone(err)
            self.assertIn(cid, p["cafe"])
            events, err = bot.cafebaras_api_move(state, 9, 1, {"action": "refill"})
            self.assertIsNone(err)
        self.assertEqual(g["current"], 1)
        self.assertEqual(len(p["hand"]), CB.HAND_SIZE)

    def test_api_rejects_out_of_turn(self):
        g, _ = make_game(2)
        state = {"cafebaras": {"9": g}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.cafebaras_api_move(state, 9, 2, {"action": "refill"})
        self.assertEqual(err, "not your turn")


if __name__ == "__main__":
    unittest.main()
