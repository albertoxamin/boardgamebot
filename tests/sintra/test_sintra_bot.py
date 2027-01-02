"""Sintra bot wiring: registry, board JSON, API/chat/callback
moves, NPC autoplay, /turn, TV. Everything in Sintra is public,
so chat buttons may carry real labels."""
import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bot  # noqa: E402
import game_registry as GR  # noqa: E402
import sintra as SI  # noqa: E402


@pytest.fixture
def state(monkeypatch):
    random.seed(11)
    for name in ("send_board", "send", "answer_cb"):
        monkeypatch.setattr(bot, name, lambda *a, **kw: {"ok": False})
    monkeypatch.setattr(bot, "save_state", lambda *a, **kw: None)
    return {"games": {}, "sintra": {}}


def command(state, text, uid=42):
    bot.handle_command(state, {"chat": {"id": 7, "type": "group"},
                               "from": {"id": uid,
                                        "first_name": f"P{uid}"},
                               "text": text})


def started(state, npc=False):
    command(state, "/sintra")
    if npc:
        command(state, "/sintra_join_npc")
    else:
        command(state, "/sintra_join", 43)
    command(state, "/sintra_start")
    return bot.sintra_get(state, 7)


def test_registry_and_generic_wiring():
    spec = GR.GAMES_BY_KEY["sintra"]
    assert (spec.min_players, spec.max_players) == (2, 4)
    assert spec.callback_prefix == "si"
    assert bot.RENDERERS["sintra"] is bot.sintra_render
    assert bot.RULES_BY_KEY["sintra"] == SI.RULES
    assert "sintra" in bot.NPC_PLAYERS
    assert "sintra" in bot.PLAYER_MAKERS
    assert "sintra" in bot.GAME_MAKERS
    assert bot.TURN_BOARD_FNS["sintra"] is bot._sintra_board_json
    assert "sintra" in bot.TV_ENABLED_KEYS
    assert "mX-nqcoE4m4" in bot.PERGOLA_HOW_TO_PLAY_URL


def test_chat_lobby_and_cancel(state):
    command(state, "/sintra")
    g = bot.sintra_get(state, 7)
    assert g["phase"] == "lobby"
    kb = [b.get("callback_data") for row in bot.sintra_keyboard(g)
          for b in row]
    assert "si:join:7" in kb and "si:npc:7" in kb and "si:start:7" in kb
    urls = [b.get("url", "") for row in bot.sintra_keyboard(g)
            for b in row]
    assert any("Gamehelpazulstainedglassofsintra" in u for u in urls)
    command(state, "/sintra_cancel", 43)  # not creator
    assert bot.sintra_get(state, 7) is g
    command(state, "/sintra_cancel")
    assert not bot.sintra_get(state, 7)


def test_board_json_options_only_for_actor(state):
    g = started(state)
    actor_board = bot.sintra_board_json(g, 42)
    assert actor_board["can_act"] and actor_board["pending_options"]
    other_board = bot.sintra_board_json(g, 43)
    assert other_board["pending_options"] == []
    spectator = bot.sintra_board_json(g, 99)
    assert spectator["pending_options"] == []
    assert spectator["is_player"] is False
    json.dumps(spectator)


def test_api_npc_game_to_end_and_rematch(state):
    command(state, "/sintra")
    ev, err = bot.sintra_api_move(state, 7, 42, {"action": "join_npc"})
    assert err is None
    ev, err = bot.sintra_api_move(state, 7, 42, {"action": "start"})
    assert err is None
    g = bot.sintra_get(state, 7)
    for _ in range(900):
        if g["phase"] == "game_end":
            break
        actor = SI.actor_index(g)
        uid = g["players"][actor]["user_id"]
        if uid < 0:
            bot.sintra_render(g, [])
            continue
        opts = SI.pending_options(g)
        assert opts
        ev, err = bot.sintra_api_move(
            state, 7, uid, {"action": "act", "choice": opts[0]["id"]})
        assert err is None, err
    assert g["phase"] == "game_end"
    ev, err = bot.sintra_api_move(state, 7, 42, {"action": "rematch"})
    assert err is None


def test_api_validation(state):
    g = started(state)
    ev, err = bot.sintra_api_move(state, 7, 43,
                                   {"action": "act", "choice": "reset"})
    assert err  # not P43's turn
    ev, err = bot.sintra_api_move(state, 7, 42,
                                   {"action": "act", "choice": "bogus"})
    assert err


def test_callback_join_start_act(state):
    command(state, "/sintra")
    for data, uid in (("si:join:7", 43), ("si:start:7", 42)):
        bot.handle_callback(state, {
            "id": "1", "data": data,
            "from": {"id": uid, "first_name": f"P{uid}"},
            "message": {"chat": {"id": 7, "type": "group"},
                        "message_id": 5}})
    g = bot.sintra_get(state, 7)
    assert g["phase"] == "draft"
    opt = SI.pending_options(g)[0]["id"]
    bot.handle_callback(state, {
        "id": "2", "data": f"si:act:7:{opt}",
        "from": {"id": 42, "first_name": "P42"},
        "message": {"chat": {"id": 7, "type": "group"},
                    "message_id": 5}})
    assert g["pending"] is not None or g["current"] == 1


def test_turn_actor(state):
    g = started(state)
    assert bot.turn_actor_idx("sintra", g) == 0
