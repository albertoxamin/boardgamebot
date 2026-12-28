"""White Castle Duel bot wiring: registry, board JSON privacy,
API/chat/callback moves, NPC autoplay + replay, /turn, TV."""
import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bot  # noqa: E402
import game_registry as GR  # noqa: E402
import whitecastleduel as W  # noqa: E402


@pytest.fixture
def state(monkeypatch):
    random.seed(11)
    for name in ("send_board", "send", "answer_cb"):
        monkeypatch.setattr(bot, name, lambda *a, **kw: {"ok": False})
    monkeypatch.setattr(bot, "save_state", lambda *a, **kw: None)
    return {"games": {}, "whitecastleduel": {}}


def command(state, text, uid=42):
    bot.handle_command(state, {"chat": {"id": 7, "type": "group"},
                               "from": {"id": uid,
                                        "first_name": f"P{uid}"},
                               "text": text})


def started(state, npc=False):
    command(state, "/whitecastleduel")
    if npc:
        command(state, "/whitecastleduel_join_npc")
    else:
        command(state, "/whitecastleduel_join", 43)
    command(state, "/whitecastleduel_start")
    return bot.whitecastleduel_get(state, 7)


def test_registry_and_generic_wiring():
    spec = GR.GAMES_BY_KEY["whitecastleduel"]
    assert (spec.min_players, spec.max_players) == (2, 2)
    assert spec.callback_prefix == "wcd"
    assert bot.RENDERERS["whitecastleduel"] is bot.whitecastleduel_render
    assert bot.RULES_BY_KEY["whitecastleduel"] == W.RULES
    assert "whitecastleduel" in bot.NPC_PLAYERS
    assert "whitecastleduel" in bot.PLAYER_MAKERS
    assert "whitecastleduel" in bot.GAME_MAKERS
    assert bot.TURN_BOARD_FNS["whitecastleduel"] is \
        bot._whitecastleduel_board_json
    assert "whitecastleduel" in bot.TV_ENABLED_KEYS


def test_chat_lobby_and_cancel(state):
    command(state, "/whitecastleduel")
    g = bot.whitecastleduel_get(state, 7)
    assert g["phase"] == "lobby"
    kb = [b.get("callback_data") for row in bot.whitecastleduel_keyboard(g)
          for b in row]
    assert "wcd:join:7" in kb and "wcd:npc:7" in kb and "wcd:start:7" in kb
    command(state, "/whitecastleduel_cancel", 43)  # not creator
    assert bot.whitecastleduel_get(state, 7) is g
    command(state, "/whitecastleduel_cancel")
    assert not bot.whitecastleduel_get(state, 7)


def test_board_json_privacy(state):
    g = started(state)
    actor = W.actor_index(g)
    uid = g["players"][actor]["user_id"]
    board = bot.whitecastleduel_board_json(g, uid)
    assert board["chat_id"] == 7 and board["actor"] == actor
    assert board["can_act"] and board["pending_options"]
    for deck in board["decks"]:
        assert set(deck) == {"top", "count"}  # no deck order
    assert "lantern_deck" not in board
    json.dumps(board)
    spectator = bot.whitecastleduel_board_json(g, 99)
    assert not spectator["is_player"] and not spectator["can_act"]
    assert spectator["pending_options"] == []


def test_api_join_npc_start_act_rematch(state):
    command(state, "/whitecastleduel")
    ev, err = bot.whitecastleduel_api_move(state, 7, 42,
                                           {"action": "join_npc"})
    assert err is None
    replay = []
    ev, err = bot.whitecastleduel_api_move(
        state, 7, 42, {"action": "start"}, replay=replay)
    assert err is None
    g = bot.whitecastleduel_get(state, 7)
    # Draft: whoever must pick, human acts through the API; the NPC
    # answers by itself (replay frames when it moved).
    guard = 0
    while g["phase"] in ("draft", "play") and guard < 400:
        guard += 1
        idx = W.actor_index(g)
        if g["players"][idx].get("npc"):
            bot.whitecastleduel_render(g, [])
            continue
        opt = W.pending_options(g)[0]
        replay = []
        ev, err = bot.whitecastleduel_api_move(
            state, 7, 42, {"action": "act", "choice": opt["id"]},
            replay=replay)
        assert err is None, (opt, err)
    assert g["phase"] == "game_end"
    assert g["winners"]
    ev, err = bot.whitecastleduel_api_move(state, 7, 99,
                                           {"action": "rematch"})
    assert err is None
    assert g["phase"] == "lobby"
    assert [p["user_id"] for p in g["players"]][0] == 42


def test_api_validation(state):
    ev, err = bot.whitecastleduel_api_move(state, 7, 42,
                                           {"action": "start"})
    assert err
    g = started(state)
    actor = W.actor_index(g)
    other = g["players"][1 - actor]["user_id"]
    ev, err = bot.whitecastleduel_api_move(
        state, 7, other, {"action": "act", "choice": "draft:1"})
    assert err == "not your turn"


def test_callback_join_start_act(state, monkeypatch):
    command(state, "/whitecastleduel")
    g = bot.whitecastleduel_get(state, 7)

    def cb(data, uid):
        bot.handle_callback(state, {
            "id": "1", "data": data,
            "from": {"id": uid, "first_name": f"P{uid}"},
            "message": {"chat": {"id": 7, "type": "group"},
                        "message_id": 5}})
    cb("wcd:join:7", 43)
    assert len(g["players"]) == 2
    cb("wcd:start:7", 42)
    assert g["phase"] == "draft"
    idx = W.actor_index(g)
    uid = g["players"][idx]["user_id"]
    opt = W.pending_options(g)[0]
    cb(f"wcd:act:7:{opt['id']}", uid)
    assert W.actor_index(g) != idx or g["phase"] == "play"


def test_chat_act_and_turn(state):
    g = started(state)
    idx = W.actor_index(g)
    uid = g["players"][idx]["user_id"]
    assert bot.turn_actor_idx("whitecastleduel", g) == idx
    opt = W.pending_options(g)[0]
    command(state, f"/whitecastleduel_act {opt['id']}", uid)
    assert W.actor_index(g) != idx or g["phase"] == "play"
    command(state, "/whitecastleduel_rules", uid)


def test_tv_room(state):
    # TV generic path: board fn + rematch without Telegram sends.
    g = started(state, npc=True)
    board = bot._whitecastleduel_board_json(g, None)
    assert board["chat_id"] == 7
    assert "whitecastleduel" in bot.TV_ENABLED_KEYS
