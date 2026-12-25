"""FB-0199: remove a player from a lobby via a Telegram button.

FB-0205: every lobby player gets their own ➖ button, named after the
player it removes — the button sits next to that player and one tap
removes only them, from this game's lobby only. Anyone (not just the
creator) may tap it. There is no picker step and no Cancel: the first
version had a single "➖ Remove player" button that opened a picker,
and Annalisa rejected it ("No, cambia qualcosa").
"""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bot

# (game key, callback prefix, keyboard function) for every game.
ALL_GAMES = [
    ("games", "f7", bot.keyboard),
    ("regicide", "rg", bot.rg_keyboard),
    ("odin", "od", bot.odin_keyboard),
    ("leaves", "lv", bot.leaves_keyboard),
    ("lsd", "lsd", bot.lsd_keyboard),
    ("spots", "spots", bot.spots_keyboard),
    ("ludo", "lu", bot.ludo_keyboard),
    ("yahtzee", "yz", bot.yahtzee_keyboard),
    ("fliptoons", "ft", bot.fliptoons_keyboard),
    ("castlecombo", "cc", bot.castlecombo_keyboard),
    ("tornado", "ts", bot.tornado_keyboard),
    ("artichokes", "at", bot.artichokes_keyboard),
    ("fellowship", "fotr", bot.fotr_keyboard),
    ("azul", "az", bot.azul_keyboard),
    ("toybattle", "tb", bot.toybattle_keyboard),
    ("tokaidoduo", "td", bot.tokaidoduo_keyboard),
    ("altay", "al", bot.altay_keyboard),
    ("blackflag", "bf", bot.blackflag_keyboard),
    ("rumblenation", "rn", bot.rumblenation_keyboard),
    ("fadenfroh", "ff", bot.fadenfroh_keyboard),
    ("popcorn", "pc", bot.popcorn_keyboard),
    ("fugu", "fg", bot.fugu_keyboard),
    ("lodge", "ldg", bot.lodge_keyboard),
    ("cafebaras", "cb", bot.cafebaras_keyboard),
    ("catan", "cat", bot.catan_keyboard),
]


def _cb(data, uid, chat_id=7, message_id=99):
    return {"id": "cb1", "from": {"id": uid, "first_name": "Tapper"},
            "message": {"message_id": message_id, "chat": {"id": chat_id}},
            "data": data}


def _flat(kb):
    return [b for row in kb for b in row]


def _lobby_game(key, chat_id=7, creator_id=42, creator_name="Ada"):
    """A fresh lobby; seats the creator too (Castle Combo's new_game
    leaves players empty — the /castlecombo command seats the creator)."""
    game = bot.GAME_MAKERS[key](chat_id, creator_id, creator_name)
    if not game["players"]:
        game["players"].append(bot.PLAYER_MAKERS[key](creator_id, creator_name))
    return game


class RemovePlayerHelpersTests(unittest.TestCase):
    def test_can_remove_player_needs_lobby_with_two_players(self):
        game = bot.G.new_game(7, 42, "Ada")
        self.assertFalse(bot.can_remove_player(game))
        bot.add_npc("games", game)
        self.assertTrue(bot.can_remove_player(game))
        game["phase"] = "playing"
        self.assertFalse(bot.can_remove_player(game))

    def test_remove_rows_name_one_button_per_player(self):
        # FB-0205: one ➖ row per player, named after the player it
        # removes — no generic button, no picker, no Cancel.
        game = bot.G.new_game(7, 42, "Ada")
        bot.add_npc("games", game)
        bot.add_npc("games", game)
        rows = bot.remove_player_rows("f7", game)
        self.assertEqual([b["callback_data"] for row in rows for b in row],
                         ["f7:rm:42", "f7:rm:-1", "f7:rm:-2"])
        self.assertEqual([b["text"] for row in rows for b in row],
                         ["➖ Ada", "➖ 🤖 NPC", "➖ 🤖 NPC 2"])

    def test_remove_player_from_lobby_removes_the_right_player(self):
        game = bot.G.new_game(7, 42, "Ada")
        bot.add_npc("games", game)
        bot.add_npc("games", game)
        name, err = bot.remove_player_from_lobby(game, -1)
        self.assertIsNone(err)
        self.assertEqual(name, "🤖 NPC")
        self.assertEqual([p["user_id"] for p in game["players"]], [42, -2])

    def test_remove_last_player_is_refused(self):
        game = bot.G.new_game(7, 42, "Ada")
        name, err = bot.remove_player_from_lobby(game, 42)
        self.assertIsNone(name)
        self.assertIn("last player", err)
        self.assertEqual(len(game["players"]), 1)

    def test_remove_unknown_player_is_refused(self):
        game = bot.G.new_game(7, 42, "Ada")
        bot.add_npc("games", game)
        name, err = bot.remove_player_from_lobby(game, 12345)
        self.assertIsNone(name)
        self.assertIn("not in the lobby", err)
        self.assertEqual(len(game["players"]), 2)

    def test_remove_after_start_is_refused(self):
        game = bot.G.new_game(7, 42, "Ada")
        bot.add_npc("games", game)
        game["phase"] = "playing"
        name, err = bot.remove_player_from_lobby(game, -1)
        self.assertIsNone(name)
        self.assertIn("already started", err)
        self.assertEqual(len(game["players"]), 2)

    def test_remove_creator_reassigns_to_first_remaining_player(self):
        # Lodge tracks its creator; removing them must keep /cancel working.
        game = bot.LG.new_game(7, 42, "Ada")
        bot.add_npc("lodge", game)
        self.assertEqual(game["created_by"], 42)
        name, err = bot.remove_player_from_lobby(game, 42)
        self.assertIsNone(err)
        self.assertEqual(name, "Ada")
        self.assertEqual(game["created_by"], -1)
        self.assertEqual([p["user_id"] for p in game["players"]], [-1])

    def test_remove_non_creator_leaves_creator_alone(self):
        game = bot.LG.new_game(7, 42, "Ada")
        bot.add_npc("lodge", game)
        name, err = bot.remove_player_from_lobby(game, -1)
        self.assertIsNone(err)
        self.assertEqual(game["created_by"], 42)


class RemovePlayerKeyboardTests(unittest.TestCase):
    def test_every_lobby_keyboard_offers_one_remove_button_per_player(self):
        for key, prefix, kb_fn in ALL_GAMES:
            with self.subTest(game=key):
                game = _lobby_game(key)
                flat = _flat(kb_fn(game))
                # One player: no remove button at all (last player stays).
                self.assertNotIn(f"{prefix}:rm:42",
                                 [b.get("callback_data") for b in flat])
                self.assertFalse(
                    [b for b in flat if b.get("callback_data") == f"{prefix}:rm"],
                    key)
                bot.add_npc(key, game)
                flat = _flat(kb_fn(game))
                remove = [b for b in flat
                          if (b.get("callback_data") or "").startswith(f"{prefix}:rm:")]
                # One ➖ button per player, each named after its player.
                self.assertEqual(
                    [(b["callback_data"], b["text"]) for b in remove],
                    [(f"{prefix}:rm:42", "➖ Ada"),
                     (f"{prefix}:rm:-1", "➖ 🤖 NPC")], key)


class RemovePlayerCallbackTests(unittest.TestCase):
    def _patched(self):
        api_calls = []

        def fake_api(method, **params):
            api_calls.append((method, params))
            return {"ok": True, "result": {"message_id": 5}}

        boards = []

        def fake_board(g, game, text, kb=None):
            boards.append((game, text, kb))
            return {"ok": True, "result": {"message_id": 5}}

        return (patch.object(bot, "api", side_effect=fake_api),
                patch.object(bot, "send_board", side_effect=fake_board),
                api_calls, boards)

    def test_rm_id_removes_the_right_player_and_rerenders(self):
        game = bot.FG.new_game(7, 42, "Ada")
        bot.add_npc("fugu", game)
        bot.add_npc("fugu", game)
        state = {"fugu": {"7": game}}
        api_patch, board_patch, api_calls, boards = self._patched()
        with api_patch, board_patch:
            # A stranger (not the creator, not a player) may remove.
            bot.handle_callback(state, _cb("fg:rm:-1", 999))
        self.assertEqual([p["user_id"] for p in game["players"]], [42, -2])
        self.assertTrue(boards)
        self.assertIn("removed from the lobby", boards[-1][1])
        # The re-rendered lobby no longer offers the removed player —
        # but still offers one ➖ button for each remaining player.
        flat = _flat(boards[-1][2])
        self.assertNotIn("fg:rm:-1", [b.get("callback_data") for b in flat])
        self.assertIn("fg:rm:42", [b.get("callback_data") for b in flat])
        self.assertIn("fg:rm:-2", [b.get("callback_data") for b in flat])

    def test_rm_id_removes_an_npc(self):
        game = bot.G.new_game(7, 42, "Ada")
        bot.add_npc("games", game)
        state = {"games": {"7": game}}
        api_patch, board_patch, api_calls, boards = self._patched()
        with api_patch, board_patch:
            bot.handle_callback(state, _cb("f7:rm:-1", 42))
        self.assertEqual([p["user_id"] for p in game["players"]], [42])

    def test_rm_last_player_refused_via_callback(self):
        game = bot.G.new_game(7, 42, "Ada")
        state = {"games": {"7": game}}
        api_patch, board_patch, api_calls, boards = self._patched()
        with api_patch, board_patch:
            bot.handle_callback(state, _cb("f7:rm:42", 42))
        self.assertEqual(len(game["players"]), 1)
        answers = [p for m, p in api_calls if m == "answerCallbackQuery"]
        self.assertTrue(any("last player" in p.get("text", "") for p in answers))

    def test_rm_after_start_is_refused(self):
        game = bot.AZ.new_game(7, 42, "Ada")
        bot.add_npc("azul", game)
        game["phase"] = "playing"
        state = {"azul": {"7": game}}
        api_patch, board_patch, api_calls, boards = self._patched()
        with api_patch, board_patch:
            bot.handle_callback(state, _cb("az:rm:-1", 999))
        self.assertEqual(len(game["players"]), 2)
        answers = [p for m, p in api_calls if m == "answerCallbackQuery"]
        self.assertTrue(any("already started" in p.get("text", "") for p in answers))

    def test_rm_works_in_the_live_spots_branch(self):
        # Spots has a second, unreachable "spots:" block; the live one must
        # handle rm.
        game = bot.SP.new_game(7, 42, "Ada")
        bot.add_npc("spots", game)
        state = {"spots": {"7": game}}
        api_patch, board_patch, api_calls, boards = self._patched()
        with api_patch, board_patch:
            bot.handle_callback(state, _cb("spots:rm:-1", 999))
        self.assertEqual([p["user_id"] for p in game["players"]], [42])

    def test_rm_works_for_leaves_and_fellowship(self):
        for key, prefix, maker in [
                ("leaves", "lv", bot.LEAVES_MODULE.new_game),
                ("fellowship", "fotr", bot.FTR.new_game)]:
            with self.subTest(game=key):
                game = maker(7, 42, "Ada")
                bot.add_npc(key, game)
                state = {key: {"7": game}}
                api_patch, board_patch, api_calls, boards = self._patched()
                with api_patch, board_patch, patch.object(bot, "save_state"):
                    bot.handle_callback(state, _cb(f"{prefix}:rm:-1", 999))
                self.assertEqual([p["user_id"] for p in game["players"]], [42])

    def test_rm_creator_reassigns_via_callback(self):
        game = bot.LG.new_game(7, 42, "Ada")
        bot.add_npc("lodge", game)
        state = {"lodge": {"7": game}}
        api_patch, board_patch, api_calls, boards = self._patched()
        with api_patch, board_patch:
            bot.handle_callback(state, _cb("ldg:rm:42", 999))
        self.assertEqual([p["user_id"] for p in game["players"]], [-1])
        self.assertEqual(game["created_by"], -1)


if __name__ == "__main__":
    unittest.main()
