"""/turn reminder: ping whoever must act in this chat's games."""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bot
import game_registry as GR

# Games whose actor is derived in turn_actor_idx itself rather than
# from a pure board snapshot's "actor" field.
TURN_SPECIAL_KEYS = {"games", "regicide", "odin", "leaves", "lsd",
                     "spots", "yahtzee", "tornado", "fellowship",
                     "rivervalleyglassworks"}

OK = {"ok": True, "result": {"message_id": 1}}


def empty_state():
    return {key: {} for key in GR.GAME_KEYS}


def started_game(state, key, chat_id=7):
    """Seed a game at its minimum player count and start it."""
    spec = GR.GAMES_BY_KEY[key]
    g = bot.GAME_MAKERS[key](chat_id, 42, "Ada")
    state[key][str(chat_id)] = g
    uid = 100
    while len(g["players"]) < max(spec.min_players, 2):
        g["players"].append(bot.PLAYER_MAKERS[key](uid, f"P{uid}"))
        uid += 1
    name = {"games": "api_move", "regicide": "rg_api_move",
            "fellowship": "fotr_api_move",
            "rivervalleyglassworks": "rvg_api_move"}.get(
                key, f"{key}_api_move")
    with patch.object(bot, "send", return_value=OK), \
            patch.object(bot, "send_photo", return_value=OK), \
            patch.object(bot, "edit", return_value=OK), \
            patch.object(bot, "api", return_value=OK):
        if key == "games":
            _ev, err = bot.api_move(state, chat_id, 42, "start")
        else:
            _ev, err = getattr(bot, name)(state, chat_id, 42,
                                          {"action": "start"})
    assert err is None, (key, err)
    return g


class CoverageTests(unittest.TestCase):
    def test_every_game_has_turn_detection(self):
        covered = set(bot.TURN_BOARD_FNS) | TURN_SPECIAL_KEYS
        self.assertEqual(covered, set(GR.GAME_KEYS))

    def test_started_game_actor_found_for_every_game(self):
        state = empty_state()
        for spec in GR.GAME_SPECS:
            g = started_game(state, spec.key)
            idx = bot.turn_actor_idx(spec.key, g)
            self.assertIsNotNone(idx, f"{spec.key} phase={g.get('phase')}")
            self.assertTrue(0 <= idx < len(g["players"]), spec.key)


class TurnMessageTests(unittest.TestCase):
    def test_human_actor_is_pinged(self):
        state = empty_state()
        started_game(state, "solstis")
        msg = bot.turn_message(state, 7)
        self.assertIn("Solstis", msg)
        self.assertIn('tg://user?id=', msg)
        self.assertIn("your turn!", msg)

    def test_npc_turn_is_skipped(self):
        state = empty_state()
        g = started_game(state, "yahtzee")
        npc = bot.PLAYER_MAKERS["yahtzee"](-1, "🤖 NPC")
        npc["npc"] = True
        g["players"].append(npc)
        g["current_index"] = len(g["players"]) - 1
        msg = bot.turn_message(state, 7)
        self.assertIn("Nobody is waiting", msg)
        self.assertNotIn("tg://user", msg)

    def test_lobby_listed_not_pinged_and_finished_excluded(self):
        state = empty_state()
        lobby = bot.GAME_MAKERS["knarr"](7, 42, "Ada")
        state["knarr"]["7"] = lobby
        done = started_game(state, "solstis")
        done["phase"] = "game_end"
        msg = bot.turn_message(state, 7)
        self.assertIn("Nobody is waiting", msg)
        self.assertIn("Open lobbies", msg)
        self.assertIn("Knarr", msg)
        self.assertIn("/knarr_join", msg)
        self.assertIn("/knarr_start", msg)
        self.assertNotIn("Solstis", msg)
        self.assertNotIn("tg://user", msg)

    def test_multiple_games_one_line_each(self):
        state = empty_state()
        started_game(state, "solstis")
        started_game(state, "yahtzee")
        started_game(state, "azul")
        msg = bot.turn_message(state, 7)
        self.assertEqual(msg.count("your turn!"), 3)

    def test_no_games_here(self):
        msg = bot.turn_message(empty_state(), 7)
        self.assertIn("Nobody is waiting", msg)


class TurnKeyboardTests(unittest.TestCase):
    """FB-0361: /turn carries Play buttons opening each game's Mini App."""

    def test_group_play_buttons_open_each_waiting_game(self):
        state = empty_state()
        started_game(state, "solstis")
        started_game(state, "yahtzee")
        with patch.object(bot, "WEB_URL", "https://example.test"):
            kb = bot.turn_keyboard(state, 7, "supergroup")
        self.assertEqual(len(kb), 2)
        texts = [row[0]["text"] for row in kb]
        self.assertTrue(any("Play" in t and "Solstis" in t for t in texts))
        self.assertTrue(any("Play" in t and "Yahtzee" in t for t in texts))
        urls = [row[0]["url"] for row in kb]
        self.assertTrue(any("startapp=solstis7" in u for u in urls))
        self.assertTrue(any("startapp=yahtzee7" in u for u in urls))

    def test_no_waiting_no_keyboard(self):
        with patch.object(bot, "WEB_URL", "https://example.test"):
            self.assertIsNone(bot.turn_keyboard(empty_state(), 7))

    def test_private_play_button_opens_own_game(self):
        state = empty_state()
        started_game(state, "yahtzee")  # Ada (42) to move in chat 7
        with patch.object(bot, "WEB_URL", "https://example.test"):
            kb = bot.turn_private_keyboard(state, 42)
            self.assertIsNone(bot.turn_private_keyboard(state, 999))
        self.assertEqual(len(kb), 1)
        self.assertIn("Yahtzee", kb[0][0]["text"])
        url = kb[0][0]["web_app"]["url"]
        self.assertIn("app=yahtzee", url)
        self.assertIn("chat_id=7", url)

    def test_group_dispatch_sends_keyboard(self):
        state = empty_state()
        started_game(state, "solstis")
        msg = {"chat": {"id": 7, "type": "supergroup"},
               "from": {"id": 42, "first_name": "Ada"}, "text": "/turn"}
        with patch.object(bot, "WEB_URL", "https://example.test"), \
                patch.object(bot, "send", return_value=OK) as send:
            bot.handle_command(state, msg)
        kb = send.call_args[0][2]
        self.assertIn("startapp=solstis7", kb[0][0]["url"])


class PrivateTurnTests(unittest.TestCase):
    def test_lists_only_senders_pending_turns(self):
        state = empty_state()
        g = started_game(state, "yahtzee")  # Ada (42) to move
        self.assertEqual(g["players"][bot.turn_actor_idx("yahtzee", g)]
                         ["user_id"], 42)
        msg = bot.turn_private_message(state, 42)
        self.assertIn("Yahtzee", msg)
        msg = bot.turn_private_message(state, 999)
        self.assertIn("No games are waiting on you", msg)


class DispatchTests(unittest.TestCase):
    def _msg(self, chat_type):
        return {"chat": {"id": 7, "type": chat_type},
                "from": {"id": 42, "first_name": "Ada"},
                "text": "/turn"}

    def test_group_dispatch_pings(self):
        state = empty_state()
        started_game(state, "solstis")
        with patch.object(bot, "send", return_value=OK) as send:
            bot.handle_command(state, self._msg("supergroup"))
        send.assert_called_once()
        self.assertIn("tg://user?id=", send.call_args[0][1])

    def test_private_dispatch_lists_own_turns(self):
        state = empty_state()
        started_game(state, "yahtzee")
        with patch.object(bot, "send", return_value=OK) as send:
            bot.handle_command(state, self._msg("private"))
        send.assert_called_once()
        self.assertIn("Games waiting on you", send.call_args[0][1])

    def test_help_lists_turn(self):
        self.assertIn("/turn", bot.HELP)


if __name__ == "__main__":
    unittest.main()
