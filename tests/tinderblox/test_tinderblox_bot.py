"""Tinderblox bot wiring: registry, board JSON privacy, API/chat/
callback moves, NPC autoplay + replay, /turn, TV."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bot  # noqa: E402
import game_registry as GR  # noqa: E402
import tinderblox as T  # noqa: E402


@pytest.fixture
def state(monkeypatch):
    for name in ("send_board", "send", "answer_cb"):
        monkeypatch.setattr(bot, name, lambda *a, **kw: {"ok": False})
    monkeypatch.setattr(bot, "save_state", lambda *a, **kw: None)
    return {"games": {}, "tinderblox": {}}


def command(state, text, uid=42):
    bot.handle_command(state, {"chat": {"id": 7, "type": "group"},
                               "from": {"id": uid,
                                        "first_name": f"P{uid}"},
                               "text": text})


def started(state, npc=False):
    command(state, "/tinderblox")
    if npc:
        command(state, "/tinderblox_join_npc")
    else:
        command(state, "/tinderblox_join", 43)
    command(state, "/tinderblox_start")
    return bot.tinderblox_get(state, 7)


def test_registry_and_generic_wiring():
    spec = GR.GAMES_BY_KEY["tinderblox"]
    assert (spec.min_players, spec.max_players) == (2, 6)
    assert spec.callback_prefix == "tib"
    assert bot.RENDERERS["tinderblox"] is bot.tinderblox_render
    assert bot.RULES_BY_KEY["tinderblox"] == T.RULES
    assert "tinderblox" in bot.NPC_PLAYERS
    assert "tinderblox" in bot.PLAYER_MAKERS
    assert "tinderblox" in bot.GAME_MAKERS
    assert bot.TURN_BOARD_FNS["tinderblox"] is \
        bot._tinderblox_board_json
    assert "tinderblox" in bot.TV_ENABLED_KEYS


def test_chat_lobby_hard_toggle_and_cancel(state):
    command(state, "/tinderblox")
    g = bot.tinderblox_get(state, 7)
    assert g["phase"] == "lobby" and not g["hard"]
    command(state, "/tinderblox_hard", 43)
    assert g["hard"]
    kb = [b.get("callback_data") for row in bot.tinderblox_keyboard(g)
          for b in row]
    assert "tib:join" in kb and "tib:npc" in kb and "tib:start" in kb
    command(state, "/tinderblox_cancel", 43)   # not the creator
    assert bot.tinderblox_get(state, 7) is g
    command(state, "/tinderblox_cancel")
    assert not bot.tinderblox_get(state, 7)


def test_board_json_public_only(state):
    g = started(state)
    board = bot.tinderblox_board_json(g, 42)
    assert board["can_act"] and board["actor"] == 0
    assert board["card"] and board["deck_left"] == 22
    assert len(board["bodies"]) == 3
    # Deck order and seed never leave the server.
    assert "deck" not in board and "seed" not in board
    json.dumps(board)
    spectator = bot.tinderblox_board_json(g, 99)
    assert not spectator["is_player"] and not spectator["can_act"]
    assert spectator["me"] is None


def test_api_place_produces_replay_and_npc_answers(state):
    g = started(state, npc=True)
    replay = []
    events, err = bot.tinderblox_api_move(
        state, 7, 42, {"action": "place", "x": 0, "z": 0, "yaw": 0},
        replay=replay)
    assert err is None
    board = bot.tinderblox_board_json(g, 42)
    # Human placement + NPC placement both recorded for replay.
    ids = [r["id"] for r in board["replays"]]
    assert ids == sorted(ids) and len(ids) >= 2
    assert board["last_replay"]["frames"]
    assert replay  # snapshots for the mover's client
    assert board["actor"] == 0 or g["phase"] == "game_end"


def test_api_validation_and_join_rules(state):
    g = started(state)
    # Not your turn.
    _, err = bot.tinderblox_api_move(
        state, 7, 43, {"action": "place", "x": 0, "z": 0, "yaw": 0})
    assert err
    # Out of the drop zone.
    _, err = bot.tinderblox_api_move(
        state, 7, 42, {"action": "place", "x": 99, "z": 0, "yaw": 0})
    assert err
    # Join after start refused; unknown action refused.
    _, err = bot.tinderblox_api_move(state, 7, 44, {"action": "join"})
    assert err
    _, err = bot.tinderblox_api_move(state, 7, 42, {"action": "bogus"})
    assert err
    assert len(g["bodies"]) == 3


def test_callback_join_and_start(state):
    command(state, "/tinderblox")
    for uid, data in ((43, "tib:join"), (42, "tib:start")):
        bot.handle_callback(state, {"from": {"id": uid,
                                            "first_name": f"P{uid}"},
                                    "id": "cb",
                                    "message": {"chat": {"id": 7}},
                                    "data": data})
    g = bot.tinderblox_get(state, 7)
    assert len(g["players"]) == 2 and g["phase"] == "playing"


def test_chat_place_fallback(state):
    g = started(state)
    command(state, "/tinderblox_place 0 0 0")
    assert g["last_replay"] is not None
    assert g["current_index"] == 1 or g["phase"] == "game_end"


def test_turn_actor(state):
    g = started(state)
    assert bot.turn_actor_idx("tinderblox", g) == 0


def test_rematch_preserves_hard_option(state):
    command(state, "/tinderblox")
    command(state, "/tinderblox_hard")
    command(state, "/tinderblox_join", 43)
    command(state, "/tinderblox_start")
    g = bot.tinderblox_get(state, 7)
    g["phase"] = "game_end"
    g["winners"] = [0]
    events, err = bot.tinderblox_api_move(
        state, 7, 42, {"action": "rematch"})
    assert err is None
    g2 = bot.tinderblox_get(state, 7)
    assert g2["phase"] == "lobby" and g2["hard"]
    assert len(g2["players"]) == 2


def test_tv_room_place_and_spectator(state):
    code, err = bot.tv_create(state, "tinderblox")
    assert err is None
    joins = []
    for name in ("Ada", "Bob"):
        resp, err = bot.tv_join(state, code, name)
        assert err is None
        joins.append(resp)
    _, err = bot.tv_move(state, code, joins[0]["token"], "start",
                         body={"action": "start"})
    assert err is None
    spectator = bot.tv_board(state, code)
    assert spectator["phase"] == "playing"
    assert not spectator.get("can_act")
    assert "seed" not in spectator and "deck" not in spectator
    _, err = bot.tv_move(state, code, joins[0]["token"], "place",
                         body={"action": "place", "x": 0, "z": 0, "yaw": 0})
    assert err is None
    board = bot.tv_board(state, code)
    assert board["last_replay"]["frames"]
    json.dumps(board)
