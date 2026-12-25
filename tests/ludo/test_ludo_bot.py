import json
from urllib.error import HTTPError
from urllib.request import urlopen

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
    monkeypatch.setattr(ludo.random, "randint", lambda *_: 2)
    command(state, "/ludo_roll")
    assert g["players"][0]["pawns"][2] == 8
    assert bot.ludo_keyboard(g)[0][0]["callback_data"] == "lu:roll"
    assert g["current_index"] == 1
    command(state, "/ludo_cancel", 43)
    assert bot.ludo_get(state, 7) is g
    command(state, "/ludo_cancel")
    assert not bot.ludo_get(state, 7)


def test_group_first_choice_wins_and_only_seated_players_choose(state, monkeypatch):
    boards = []
    monkeypatch.setattr(bot, "_send_game_board", lambda g, key, text, kb: boards.append(text))
    command(state, "/ludo")
    command(state, "/ludo_join", 43)
    command(state, "/ludo_join", 44)
    command(state, "/ludo_start")
    g = bot.ludo_get(state, 7)
    g["players"][0]["pawns"] = [56, 56, 56, 55]
    monkeypatch.setattr(ludo.random, "randint", lambda *_: 1)
    command(state, "/ludo_roll")
    assert "/ludo_continue" in boards[-1] and "/ludo_roll" not in boards[-1]
    assert [b["callback_data"] for b in bot.ludo_keyboard(g)[0]] == ["lu:continue", "lu:end"]
    assert not bot.ludo_board_json(g, 99)["can_act"]
    assert bot.ludo_board_json(g, 44)["can_act"]
    for action in ("continue", "end"):
        assert bot.ludo_api_move(state, 7, 99, {"action": action})[1]
    assert bot.ludo_api_move(state, 7, 42, {"action": "rematch"})[1]
    assert g["phase"] == "play_on"
    bot.handle_callback(state, {"from": {"id": 44}, "id": "cb",
                                "message": {"chat": {"id": 7}}, "data": "lu:continue"})
    command(state, "/ludo_end", 43)
    assert g["phase"] == "playing" and g["current_index"] == 1
    assert not bot.ludo_board_json(g, 42)["can_act"]
    g["players"][1]["pawns"] = [56, 56, 56, 55]
    command(state, "/ludo_roll", 43)
    assert g["phase"] == "game_end" and g["winner_id"] == 42
    assert "#1</b> Green · P42" in boards[-1] and "#2</b> Yellow · P43" in boards[-1]
    command(state, "/ludo_rematch")
    assert g["winner_id"] is None and all("place" not in p for p in g["players"])


def test_npcs_wait_for_choice_then_complete_remaining_places(state, monkeypatch):
    command(state, "/ludo")
    command(state, "/ludo_join_npc")
    command(state, "/ludo_join_npc")
    command(state, "/ludo_start")
    g = bot.ludo_get(state, 7)
    for p in g["players"]:
        p["pawns"] = [56, 56, 56, 55]
    monkeypatch.setattr(ludo.random, "randint", lambda *_: 1)
    command(state, "/ludo_roll")
    assert bot.ludo_board_json(g, 42)["phase"] == "play_on"
    assert g["players"][1]["pawns"][-1] == 55
    replay = []
    assert not bot.ludo_api_move(state, 7, 42, {"action": "continue"}, replay)[1]
    assert replay[-1]["phase"] == "game_end" and replay[-1]["winner_id"] == 42
    assert [p["place"] for p in replay[-1]["players"]] == [1, 2, 3]


def test_long_npc_finish_keeps_replay_short(state, monkeypatch):
    command(state, "/ludo")
    for _ in range(3):
        command(state, "/ludo_join_npc")
    command(state, "/ludo_start")
    g = bot.ludo_get(state, 7)
    g["players"][0]["pawns"] = [56, 56, 56, 55]
    monkeypatch.setattr(ludo.random, "randint", lambda *_: 1)
    command(state, "/ludo_roll")
    monkeypatch.setattr(ludo.random, "randint", ludo.random.Random(7).randint)
    replay = []
    events, err = bot.ludo_api_move(state, 7, 42, {"action": "continue"}, replay)
    assert not err and len(events) > 100
    assert len(replay) <= 17
    assert replay[-1] == bot.ludo_board_json(g, 42)
    assert g["phase"] == "game_end"


def test_reply_cancel_requires_ludo_creator(state, monkeypatch):
    monkeypatch.setattr(bot, "save_state", lambda *_: None)
    command(state, "/ludo")
    game = bot.ludo_get(state, 7)
    game["board_message_id"] = 123
    reply = {"chat": {"id": 7, "type": "group"}, "text": "/cancel",
             "reply_to_message": {"message_id": 123}}
    bot.handle_command(state, {**reply, "from": {"id": 43}})
    assert bot.ludo_get(state, 7) is game
    bot.handle_command(state, {**reply, "from": {"id": 42}})
    assert bot.ludo_get(state, 7) is None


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
    end = ludo.FINISH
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


@pytest.mark.parametrize("status,member,allowed", [
    ("creator", None, True), ("administrator", None, True), ("member", None, True),
    ("restricted", True, True), ("restricted", False, False), ("left", None, False),
    ("kicked", None, False), (None, None, None),
])
def test_ludo_membership(monkeypatch, status, member, allowed):
    def api(method, **params):
        assert method == "getChatMember"
        assert params == {"chat_id": -7, "user_id": 42}
        return {"ok": bool(status), "result": {"status": status, "is_member": member}}

    monkeypatch.setattr(bot, "api", api)
    assert bot.ludo_chat_access(-7, 42) is allowed
    assert bot.ludo_chat_access(42, 42)
    assert not bot.ludo_chat_access(43, 42)
    assert not bot.ludo_chat_access(bot.TV_CHAT_ID_BASE, 42)


def test_miniapp_requires_membership_before_read_or_write(state, monkeypatch):
    monkeypatch.setattr(bot, "WEB_PORT", 0)
    monkeypatch.setattr(bot, "save_state", lambda *_: None)
    monkeypatch.setattr(bot, "verify_init_data", lambda _: 42)
    monkeypatch.setattr(bot, "init_user", lambda _: (42, "Ada", "ludo-7", ""))
    status = "left"
    monkeypatch.setattr(bot, "api", lambda *a, **kw: {"ok": bool(status), "result": {"status": status}})
    server = bot.start_web_server(state)

    def request(path, **body):
        url = f"http://127.0.0.1:{server.server_port}/api/ludo/{path}"
        with urlopen(url, json.dumps(body).encode() if body else None, timeout=5) as response:
            return json.load(response)

    try:
        with pytest.raises(HTTPError, match="403"):
            request("create", chat_id=-7)
        assert not state["ludo"]
        game = state["ludo"]["-7"] = ludo.new_game(-7, 99, "Host")
        with pytest.raises(HTTPError, match="403") as denied:
            request("game?chat_id=-7")
        assert not json.load(denied.value)["retry"]
        status = None
        with pytest.raises(HTTPError, match="403") as unavailable:
            request("game?chat_id=-7")
        assert json.load(unavailable.value)["retry"]
        status = "left"
        for action in ("join", "npc", "rematch"):
            with pytest.raises(HTTPError, match="403"):
                request("move", action=action, chat_id=-7)
        assert len(game["players"]) == 1
        status = "member"
        assert request("game?chat_id=-7")["game"]["phase"] == "lobby"
        assert request("move", action="join", chat_id=-7)["ok"]
        assert len(request("mygames")["games"]) == 1
        status = "left"
        assert request("mygames")["games"] == []
        with pytest.raises(HTTPError, match="403"):
            request("move", action="start", chat_id=-7)
        assert game["phase"] == "lobby"
    finally:
        server.shutdown()
        server.server_close()
