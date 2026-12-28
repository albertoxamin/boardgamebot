"""Kelp bot wiring: registry, board JSON privacy, API/chat/
callback moves, NPC autoplay, /turn, TV."""
import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bot  # noqa: E402
import game_registry as GR  # noqa: E402
import kelp as KP  # noqa: E402


@pytest.fixture
def state(monkeypatch):
    random.seed(11)
    for name in ("send_board", "send", "answer_cb"):
        monkeypatch.setattr(bot, name, lambda *a, **kw: {"ok": False})
    monkeypatch.setattr(bot, "save_state", lambda *a, **kw: None)
    return {"games": {}, "kelp": {}}


def command(state, text, uid=42):
    bot.handle_command(state, {"chat": {"id": 7, "type": "group"},
                               "from": {"id": uid,
                                        "first_name": f"P{uid}"},
                               "text": text})


def started(state, npc=False):
    command(state, "/kelp")
    if npc:
        command(state, "/kelp_join_npc")
    else:
        command(state, "/kelp_join", 43)
    command(state, "/kelp_start")
    return bot.kelp_get(state, 7)


def test_registry_and_generic_wiring():
    spec = GR.GAMES_BY_KEY["kelp"]
    assert (spec.min_players, spec.max_players) == (2, 2)
    assert spec.callback_prefix == "kp"
    assert bot.RENDERERS["kelp"] is bot.kelp_render
    assert bot.RULES_BY_KEY["kelp"] == KP.RULES
    assert "kelp" in bot.NPC_PLAYERS
    assert "kelp" in bot.PLAYER_MAKERS
    assert "kelp" in bot.GAME_MAKERS
    assert bot.TURN_BOARD_FNS["kelp"] is bot._kelp_board_json
    assert "kelp" in bot.TV_ENABLED_KEYS
    assert "RuPmCXLwj9I" in bot.KELP_HOW_TO_PLAY_URL


def test_chat_lobby_and_cancel(state):
    command(state, "/kelp")
    g = bot.kelp_get(state, 7)
    assert g["phase"] == "lobby"
    kb = [b.get("callback_data") for row in bot.kelp_keyboard(g)
          for b in row]
    assert "kp:join:7" in kb and "kp:npc:7" in kb and "kp:start:7" in kb
    urls = [b.get("url", "") for row in bot.kelp_keyboard(g) for b in row]
    assert any("RuPmCXLwj9I" in u for u in urls)
    command(state, "/kelp_cancel", 43)  # not creator
    assert bot.kelp_get(state, 7) is g
    command(state, "/kelp_cancel")
    assert not bot.kelp_get(state, 7)


def test_board_json_privacy(state):
    g = started(state)
    # octopus (42) to move; shark (43) must not see hidden blocks
    shark_board = bot.kelp_board_json(g, 43)
    assert all(b["kind"] == "hidden" for b in shark_board["blocks"])
    assert "hand" not in shark_board["octo"]
    assert shark_board["pending_options"] == []
    octo_board = bot.kelp_board_json(g, 42)
    assert octo_board["can_act"] and octo_board["pending_options"]
    assert octo_board["octo"]["hand"]
    spectator = bot.kelp_board_json(g, 99)
    assert spectator["pending_options"] == []
    assert all(b["kind"] == "hidden" for b in spectator["blocks"])
    json.dumps(spectator)


def test_api_npc_game_to_end_and_rematch(state):
    command(state, "/kelp")
    ev, err = bot.kelp_api_move(state, 7, 42, {"action": "join_npc"})
    assert err is None
    ev, err = bot.kelp_api_move(state, 7, 42, {"action": "start"})
    assert err is None
    g = bot.kelp_get(state, 7)
    # human octopus plays first options; NPC shark autoplays
    for _ in range(600):
        if g["phase"] == "game_end":
            break
        actor = KP.actor_index(g)
        uid = g["players"][actor]["user_id"]
        if uid < 0:
            bot.kelp_render(g, [])
            continue
        opts = KP.pending_options(g)
        assert opts
        ev, err = bot.kelp_api_move(
            state, 7, uid, {"action": "act", "choice": opts[0]["id"]})
        assert err is None, err
    assert g["phase"] == "game_end"
    ev, err = bot.kelp_api_move(state, 7, 42, {"action": "rematch"})
    assert err is None


def test_api_validation(state):
    g = started(state)
    ev, err = bot.kelp_api_move(state, 7, 43,
                                {"action": "act", "choice": "draw"})
    assert err  # not shark's turn
    ev, err = bot.kelp_api_move(state, 7, 42,
                                {"action": "act", "choice": "bogus"})
    assert err


def test_callback_join_start_act(state):
    command(state, "/kelp")
    for data, uid in (("kp:join:7", 43), ("kp:start:7", 42)):
        bot.handle_callback(state, {
            "id": "1", "data": data,
            "from": {"id": uid, "first_name": f"P{uid}"},
            "message": {"chat": {"id": 7, "type": "group"},
                        "message_id": 5}})
    g = bot.kelp_get(state, 7)
    assert g["phase"] == "octo"
    opt = KP.pending_options(g)[0]["id"]
    bot.handle_callback(state, {
        "id": "2", "data": f"kp:act:7:{opt}",
        "from": {"id": 42, "first_name": "P42"},
        "message": {"chat": {"id": 7, "type": "group"},
                    "message_id": 5}})


def test_turn_actor(state):
    g = started(state)
    assert bot.turn_actor_idx("kelp", g) == 0
