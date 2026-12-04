"""FB-0225: /flip7 must start a new game when the previous one is over.

Annalisa reported "/flip7 non fa partire la partita di flip7": with a
finished game still in state, /flip7 just called render(g), which edits
the old board message in place — no new message, no new lobby, so from
the chat it looked like the command did nothing. (She could tell the
difference: /cafebaras opened a lobby right away, because that game had
been cancelled first and no game existed.)

Fix: /flip7 on a finished (game_end) game now runs the rematch — a fresh
lobby with the same players, sent as a new board message — exactly like
the 🔄 New game button. A game still in progress is untouched: /flip7
keeps showing its board.
"""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bot
import game as G

CHAT_ID = 7
ANNALISA_ID = 122649743
ALBERT_ID = 260266092


def _msg(uid, name, text):
    return {"chat": {"id": CHAT_ID, "type": "supergroup"},
            "from": {"id": uid, "first_name": name},
            "text": text}


def _finished_game():
    g = G.new_game(CHAT_ID, ALBERT_ID, "Alberto Xamin")
    g["players"].append(G.new_player(ANNALISA_ID, "Annalisa"))
    g["phase"] = "game_end"
    g["winner_id"] = ALBERT_ID
    g["board_message_id"] = 55
    return g


class Flip7CommandTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.patches = [
            patch.object(bot, "send",
                         lambda *a, **k: self.calls.append(("send", a, k)) or {"ok": True}),
            patch.object(bot, "send_board",
                         lambda *a, **k: self.calls.append(("send_board", a, k)) or
                         {"ok": True, "result": {"message_id": 123}}),
            patch.object(bot, "edit",
                         lambda *a, **k: self.calls.append(("edit", a, k)) or {"ok": True}),
            patch.object(bot, "api",
                         lambda *a, **k: self.calls.append(("api", a, k)) or {"ok": True}),
            patch.object(bot, "save_state", lambda *a, **k: None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_flip7_on_finished_game_opens_fresh_lobby(self):
        state = {"games": {str(CHAT_ID): _finished_game()}}
        bot.handle_command(state, _msg(ANNALISA_ID, "Annalisa", "/flip7"))
        g = state["games"][str(CHAT_ID)]
        self.assertEqual(g["phase"], "lobby")
        self.assertEqual([p["user_id"] for p in g["players"]],
                         [ALBERT_ID, ANNALISA_ID])
        # A fresh board message went out (not a silent in-place edit of
        # the old finished board), and the old one was deleted.
        kinds = [c[0] for c in self.calls]
        self.assertIn("send_board", kinds)
        self.assertNotIn("edit", kinds)
        board_text = self.calls[kinds.index("send_board")][1][2]
        self.assertIn("Rematch", board_text)
        self.assertIn("lobby", board_text)

    def test_flip7_on_finished_game_works_for_anyone(self):
        # FB-0190: anyone in the chat may start the new game, not just a
        # player of the finished one.
        state = {"games": {str(CHAT_ID): _finished_game()}}
        bot.handle_command(state, _msg(777, "Spectator", "/flip7"))
        self.assertEqual(state["games"][str(CHAT_ID)]["phase"], "lobby")

    def test_flip7_on_game_in_progress_still_shows_board(self):
        g = G.new_game(CHAT_ID, ALBERT_ID, "Alberto Xamin")
        g["players"].append(G.new_player(ANNALISA_ID, "Annalisa"))
        g["phase"] = "playing"
        g["board_message_id"] = 55
        state = {"games": {str(CHAT_ID): g}}
        bot.handle_command(state, _msg(ANNALISA_ID, "Annalisa", "/flip7"))
        self.assertEqual(state["games"][str(CHAT_ID)]["phase"], "playing")
        kinds = [c[0] for c in self.calls]
        self.assertIn("edit", kinds)
        self.assertNotIn("send_board", kinds)

    def test_flip7_with_no_game_creates_lobby(self):
        state = {"games": {}}
        bot.handle_command(state, _msg(ANNALISA_ID, "Annalisa", "/flip7"))
        g = state["games"][str(CHAT_ID)]
        self.assertEqual(g["phase"], "lobby")
        self.assertEqual([p["user_id"] for p in g["players"]], [ANNALISA_ID])


if __name__ == "__main__":
    unittest.main()
