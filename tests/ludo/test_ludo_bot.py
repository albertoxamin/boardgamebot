import pytest

import bot
import ludo


@pytest.fixture
def state(monkeypatch):
    for name in ("send_board", "send", "answer_cb"):
        monkeypatch.setattr(bot, name, lambda *a, **kw: {"ok": False})
    return {"games": {}, "ludo": {}}


def command(state, text, uid=42):
    bot.handle_command(state, {"chat": {"id": 7, "type": "group"},
                               "from": {"id": uid, "first_name": f"P{uid}"},
                               "text": text})


def test_group_commands_and_buttons(state, monkeypatch):
    command(state, "/ludo")
    g = bot.ludo_get(state, 7)
    command(state, "/ludo_join", 43)
    command(state, "/ludo_start", 43)
    monkeypatch.setattr(ludo.random, "randint", lambda *_: 6)
    command(state, "/ludo_roll", 43)
    assert g["die"] is None
    command(state, "/ludo_roll")
    assert g["die"] == 6
    button = bot.ludo_keyboard(g)[0][2]
    bot.handle_callback(state, {"from": {"id": 42}, "id": "cb",
                                "message": {"chat": {"id": 7}},
                                "data": button["callback_data"]})
    assert g["players"][0]["pawns"] == [-1, -1, 0, -1]
    command(state, "/ludo_roll")
    command(state, "/ludo_move 3")
    assert g["players"][0]["pawns"][2] == 6
    command(state, "/ludo_cancel", 43)
    assert bot.ludo_get(state, 7) is g
    command(state, "/ludo_cancel")
    assert not bot.ludo_get(state, 7)


def test_api_permissions_npc_replay_and_rematch(state, monkeypatch):
    command(state, "/ludo")
    g = bot.ludo_get(state, 7)
    command(state, "/ludo_join_npc", 99)
    assert g["players"][1]["npc"]
    assert bot.ludo_api_move(state, 7, 99, {"action": "start"})[1]
    assert not bot.ludo_api_move(state, 7, 42, {"action": "start"})[1]
    rolls = iter([2, 6, 1])
    monkeypatch.setattr(ludo.random, "randint", lambda *_: next(rolls))
    replay = []
    assert not bot.ludo_api_move(state, 7, 42, {"action": "roll"}, replay)[1]
    assert replay[0]["actor"] == 1
    assert replay[1]["die"] == 6
    assert replay[1]["players"][1]["pawns"][0] == -1
    assert replay[2]["players"][1]["pawns"][0] == 0
    assert replay[-1] == bot.ludo_board_json(g, 42)
    assert replay[-1]["can_act"]
    assert not bot.ludo_board_json(g, 99)["can_act"]
    end = ludo.finish(g)
    g["players"][0]["pawns"] = [end] * 3 + [end - 1]
    g["die"] = 1
    assert not bot.ludo_board_json(g, 99)["moves"]
    assert not bot.ludo_api_move(state, 7, 42, {"action": "move", "pawn": 3})[1]
    assert g["phase"] == "game_end"
    assert not bot.ludo_api_move(state, 7, 99, {"action": "rematch"})[1]
    assert [p["user_id"] for p in g["players"] if not p.get("npc")] == [42]
    assert g["phase"] == "lobby"
    assert g["players"][1]["npc"]
    assert all(p["pawns"] == [-1] * 4 for p in g["players"])
