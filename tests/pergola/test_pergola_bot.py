"""Pergola bot wiring: registry, board JSON, API/chat/callback
moves, NPC autoplay, /turn, TV. Everything in Pergola is public,
so chat buttons may carry real labels."""
import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bot  # noqa: E402
import game_registry as GR  # noqa: E402
import pergola as PG  # noqa: E402


@pytest.fixture
def state(monkeypatch):
    random.seed(11)
    for name in ("send_board", "send", "answer_cb"):
        monkeypatch.setattr(bot, name, lambda *a, **kw: {"ok": False})
    monkeypatch.setattr(bot, "save_state", lambda *a, **kw: None)
    return {"games": {}, "pergola": {}}


def command(state, text, uid=42):
    bot.handle_command(state, {"chat": {"id": 7, "type": "group"},
                               "from": {"id": uid,
                                        "first_name": f"P{uid}"},
                               "text": text})


def started(state, npc=False):
    command(state, "/pergola")
    if npc:
        command(state, "/pergola_join_npc")
    else:
        command(state, "/pergola_join", 43)
    command(state, "/pergola_start")
    return bot.pergola_get(state, 7)


def test_registry_and_generic_wiring():
    spec = GR.GAMES_BY_KEY["pergola"]
    assert (spec.min_players, spec.max_players) == (2, 4)
    assert spec.callback_prefix == "pg"
    assert bot.RENDERERS["pergola"] is bot.pergola_render
    assert bot.RULES_BY_KEY["pergola"] == PG.RULES
    assert "pergola" in bot.NPC_PLAYERS
    assert "pergola" in bot.PLAYER_MAKERS
    assert "pergola" in bot.GAME_MAKERS
    assert bot.TURN_BOARD_FNS["pergola"] is bot._pergola_board_json
    assert "pergola" in bot.TV_ENABLED_KEYS
    assert "mX-nqcoE4m4" in bot.PERGOLA_HOW_TO_PLAY_URL


def test_chat_lobby_and_cancel(state):
    command(state, "/pergola")
    g = bot.pergola_get(state, 7)
    assert g["phase"] == "lobby"
    kb = [b.get("callback_data") for row in bot.pergola_keyboard(g)
          for b in row]
    assert "pg:join:7" in kb and "pg:npc:7" in kb and "pg:start:7" in kb
    urls = [b.get("url", "") for row in bot.pergola_keyboard(g)
            for b in row]
    assert any("mX-nqcoE4m4" in u for u in urls)
    command(state, "/pergola_cancel", 43)  # not creator
    assert bot.pergola_get(state, 7) is g
    command(state, "/pergola_cancel")
    assert not bot.pergola_get(state, 7)


def test_board_json_options_only_for_actor(state):
    g = started(state)
    actor_board = bot.pergola_board_json(g, 42)
    assert actor_board["can_act"] and actor_board["pending_options"]
    other_board = bot.pergola_board_json(g, 43)
    assert other_board["pending_options"] == []
    spectator = bot.pergola_board_json(g, 99)
    assert spectator["pending_options"] == []
    assert spectator["is_player"] is False
    json.dumps(spectator)


def test_api_npc_game_to_end_and_rematch(state):
    command(state, "/pergola")
    ev, err = bot.pergola_api_move(state, 7, 42, {"action": "join_npc"})
    assert err is None
    ev, err = bot.pergola_api_move(state, 7, 42, {"action": "start"})
    assert err is None
    g = bot.pergola_get(state, 7)
    for _ in range(900):
        if g["phase"] == "game_end":
            break
        actor = PG.actor_index(g)
        uid = g["players"][actor]["user_id"]
        if uid < 0:
            bot.pergola_render(g, [])
            continue
        opts = PG.pending_options(g)
        assert opts
        ev, err = bot.pergola_api_move(
            state, 7, uid, {"action": "act", "choice": opts[0]["id"]})
        assert err is None, err
    assert g["phase"] == "game_end"
    ev, err = bot.pergola_api_move(state, 7, 42, {"action": "rematch"})
    assert err is None


def test_api_validation(state):
    g = started(state)
    ev, err = bot.pergola_api_move(state, 7, 43,
                                   {"action": "act", "choice": "tool:0"})
    assert err  # not P43's turn
    ev, err = bot.pergola_api_move(state, 7, 42,
                                   {"action": "act", "choice": "bogus"})
    assert err


def test_callback_join_start_act(state):
    command(state, "/pergola")
    for data, uid in (("pg:join:7", 43), ("pg:start:7", 42)):
        bot.handle_callback(state, {
            "id": "1", "data": data,
            "from": {"id": uid, "first_name": f"P{uid}"},
            "message": {"chat": {"id": 7, "type": "group"},
                        "message_id": 5}})
    g = bot.pergola_get(state, 7)
    assert g["phase"] == "playing"
    opt = PG.pending_options(g)[0]["id"]
    bot.handle_callback(state, {
        "id": "2", "data": f"pg:act:7:{opt}",
        "from": {"id": 42, "first_name": "P42"},
        "message": {"chat": {"id": 7, "type": "group"},
                    "message_id": 5}})
    assert g["stage"] == "turn" or g["current"] == 1


def test_turn_actor(state):
    g = started(state)
    assert bot.turn_actor_idx("pergola", g) == 0
