import json
from http.client import HTTPConnection
from unittest.mock import Mock
from urllib.parse import urlencode

import pytest

import bot
import sevenwonders as w


@pytest.fixture
def miniapp(monkeypatch):
    games = {}
    telegram = Mock(return_value={"ok": False})
    monkeypatch.setattr(bot, "api", telegram)
    monkeypatch.setattr(bot, "TOKEN", "test-token")
    monkeypatch.setattr(bot, "verify_init_data", lambda data: 42 if data else None)
    monkeypatch.setattr(bot, "WEB_PORT", 0)
    monkeypatch.setattr(bot, "save_state", lambda state: None)
    monkeypatch.setattr(bot, "_send_game_board", lambda *args: None)
    server = bot.start_web_server({"games": {}, "sevenwonders": games})

    def request(endpoint, chat_id=-42, start="", **params):
        init = urlencode({"user": json.dumps({"id": 42}), "start_param": start})
        params.update(chat_id=chat_id, init_data=init)
        path = "/api/sevenwonders/" + endpoint
        conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            if endpoint in ("move", "create"):
                conn.request("POST", path, json.dumps(params))
            else:
                conn.request("GET", path + "?" + urlencode(params))
            response = conn.getresponse()
            return response.status, json.load(response)
        finally:
            conn.close()

    try:
        yield games, telegram, request
    finally:
        server.shutdown()
        server.server_close()


def test_miniapp_writes_require_current_membership(miniapp):
    games, telegram, request = miniapp
    assert request("create", start="sevenwonders-42")[0] == 403
    telegram.assert_called_once_with("getChatMember", chat_id=-42, user_id=42)
    assert not games
    telegram.return_value = {"ok": True, "result": {"status": "left"}}
    game = games["-42"] = w.new_game(-42, 1, "Ada")
    for endpoint in ("create", "move"):
        status, data = request(endpoint, action="join")
        assert status == 403 and "game" not in data
    assert len(game["players"]) == 1
    game["phase"] = "game_end"
    assert request("move", action="rematch")[0] == 403
    assert game["phase"] == "game_end"
    telegram.return_value = {"ok": True, "result": {"status": "member"}}
    game["phase"] = "lobby"
    assert request("move", action="join")[0] == 200
    assert game["players"][-1]["user_id"] == 42
    assert request("create", start="sevenwonders-43")[0] == 200
    assert games["-43"]["created_by"] == 42


def test_miniapp_private_chat_is_only_for_owner(miniapp):
    games, telegram, request = miniapp
    assert request("create", start="sevenwonders7")[0] == 403
    assert request("create", start=f"sevenwonders{bot.TV_CHAT_ID_BASE}")[0] == 403
    assert request("create", chat_id=42)[0] == 200
    assert list(games) == ["42"]
    assert request("game", chat_id=42)[0] == 200
    assert request("game", chat_id=7)[0] == 403
    assert request("game", chat_id=bot.TV_CHAT_ID_BASE)[0] == 403
    telegram.assert_not_called()


def test_miniapp_group_spectator_access(miniapp):
    games, telegram, request = miniapp
    games["-42"] = draft()
    assert request("game")[0] == 403
    for member in ({"status": "left"}, {"status": "kicked"},
                   {"status": "restricted", "is_member": False}):
        telegram.return_value = {"ok": True, "result": member}
        status, data = request("game")
        assert status == 403 and "game" not in data
    for member in ({"status": "creator"}, {"status": "administrator"},
                   {"status": "member"}, {"status": "restricted", "is_member": True}):
        telegram.return_value = {"ok": True, "result": member}
        status, data = request("game")
        assert status == 200 and not data["game"]["my_hand"]
        assert not data["game"]["is_player"]


def test_miniapp_mygames_filters_former_members(miniapp):
    games, telegram, request = miniapp
    games["-42"] = w.new_game(-42, 42, "Ada")
    games["42"] = w.new_game(42, 42, "Ada")
    games["-43"] = w.new_game(-43, 1, "Bob")
    telegram.return_value = {"ok": True, "result": {"status": "member"}}
    assert {g["chat_id"] for g in request("mygames")[1]["games"]} == {-42, 42}
    telegram.assert_called_once_with("getChatMember", chat_id=-42, user_id=42)
    telegram.return_value = {"ok": True, "result": {"status": "left"}}
    assert [g["chat_id"] for g in request("mygames")[1]["games"]] == [42]
    assert request("game")[0] == 403


def table(n=3):
    g = w.new_game(-42, 1, "Ada")
    for uid in range(2, n + 1):
        g["players"].append(w.new_player(uid, f"P{uid}"))
    assert w.start_game(g) is None
    return g


def draft():
    g = table()
    for i, p in enumerate(g["players"]):
        p["wonder"] = i
        assert not w.play(g, i, "day")
    return g


def choose(g, seat, kind, card=None):
    m = next(m for m in w.legal_moves(g, seat)
             if m["kind"] == kind and (card is None or m["card"] == card))
    assert not w.play(g, seat, m["id"])
    return m


@pytest.mark.parametrize("n", range(3, 8))
def test_decks_and_full_game(n):
    for age in range(1, 4):
        cards = w.deck(age, n)
        assert len(cards) == 7 * n
        guilds = [c for c in cards if w.CARDS[c].color == "purple"]
        assert len(set(guilds)) == len(guilds) == (n + 2 if age == 3 else 0)
    g = table(n)
    assert len({p["wonder"] for p in g["players"]}) == n
    for p in g["players"]:
        p["npc"] = True
    w.autoplay_npcs(g)
    assert g["phase"] == "game_end" and g["age"] == 3 and g["winners"]
    assert not w.waiting(g)
    count = len(g["discard"])
    for p in g["players"]:
        assert not p["hand"] and not p["pick"] and p["coins"] >= 0
        assert len(set(p["city"])) == len(p["city"])
        count += p["stages"] + len(p["city"])
    assert count == 21 * n
    assert g == json.loads(json.dumps(g))


@pytest.mark.parametrize("age,source", [(1, 2), (2, 1), (3, 2)])
def test_sealed_draft_and_passing(age, source):
    g = draft()
    g["age"] = age
    for i, p in enumerate(g["players"]):
        p["hand"] = [i, i+3, i+6]
    pick = choose(g, 0, "sell")
    assert w.play(g, 0, pick["id"])
    assert g["players"][0]["coins"] == 3 and not g["discard"]
    assert w.waiting(g) == [1, 2]
    public = w.board_json(g)
    assert not public["my_hand"] and not public["choices"] and not public["cards"]
    assert all("pick" not in p and "hand" not in p for p in public["players"])
    phone = w.board_json(g, 2)
    assert phone["my_hand"] == [1, 4, 7] and set(phone["cards"]) == {"1", "4", "7"}
    choose(g, 1, "sell")
    choose(g, 2, "sell")
    assert g["players"][0]["hand"] == [source+3, source+6]
    assert g["players"][0]["coins"] == 6
    assert w.play(g, 0, pick["id"])


def test_trade_options_discounts_private_production_and_chains():
    g = draft()
    p, left, right = g["players"]
    left["city"] = [40]
    right["city"] = [74, 9]
    assert w.payments(g, 0, "w") == [(0, 2, 0), (2, 0, 0)]
    assert w.payments(g, 0, "g") == []  # Forum isn't for sale
    p.update(city=[19, 20, 25], hand=[45, 25, 13])
    assert w.payments(g, 0, "wf") == [(1, 1, 0), (0, 3, 0)]
    assert not any(m["kind"] == "build" and m["card"] == 25 for m in w.legal_moves(g, 0))
    assert not next(m for m in w.legal_moves(g, 0) if m["card"] == 45 and m["kind"] == "build")["cost"]
    assert choose(g, 0, "build", 13)["left"] == 1
    choose(g, 1, "sell")
    choose(g, 2, "sell")
    assert [p["coins"] for p in g["players"]] == [2, 7, 6]


def test_wild_resource_is_one_slot_and_income_counts_simultaneous_builds():
    g = draft()
    p, q, r = g["players"]
    p.update(city=[41], hand=[38, 9])
    assert not w.payments(g, 0, "oo")
    q["hand"] = [74, 14]
    r["hand"] = [0, 10]
    for i in range(3):
        choose(g, i, "build")
    assert p["coins"] == 5


def test_halikarnassos_and_babylon_sixth_turn():
    g = draft()
    g["turn"] = 6
    p, q, r = g["players"]
    p.update(wonder=13, city=[28], hand=[1, 2])
    q.update(wonder=8, stages=1, hand=[3, 4])
    r.update(hand=[5, 21])
    choose(g, 0, "wonder")
    choose(g, 1, "sell")
    choose(g, 2, "sell")
    assert g["phase"] == "recover" and w.waiting(g) == [0]
    assert not w.board_json(g, 2)["choices"]
    assert set(w.board_json(g, 1)["my_hand"]) == {2, 3, 5, 21}
    choose(g, 0, "recover", 21)
    assert p["coins"] == 8 and p["stages"] == 1 and 21 not in g["discard"]
    assert g["phase"] == "extra" and w.waiting(g) == [1] and q["hand"] == [4]
    choose(g, 1, "sell")
    assert g["age"] == 2 and g["turn"] == 1 and len(q["hand"]) == 7


def test_scoring_and_wild_science():
    g = draft()
    p, q, r = g["players"]
    p.update(city=[15, 16, 71, 22, 64, 65, 55, 58], tokens=[5, -1], coins=7, stages=2)
    q["city"] = [0, 9]
    r["city"] = [2, 10]
    assert w.score(g, 0) == dict(wonder=8, science=10, military=4, treasure=2,
                                 guilds=6, civic=3, commerce=4)


def test_final_conflicts_and_treasury_tiebreak():
    g = draft()
    g.update(age=3, turn=6)
    for i, p in enumerate(g["players"]):
        p.update(city=[12] if i != 2 else [], coins=3+i, hand=[i, i+4])
        choose(g, i, "sell")
    assert [p["tokens"] for p in g["players"]] == [[5], [5], [-1, -1]]
    assert g["winners"] == [1]


def test_tv_phones_and_spectator(monkeypatch):
    monkeypatch.setattr(bot, "api", lambda *a, **kw: pytest.fail("Telegram call"))
    state = {}
    room, err = bot.tv_create(state, "sevenwonders")
    assert not err
    tokens = [bot.tv_join(state, room, name)[0]["token"] for name in ("Ada", "Bob", "Cal")]

    def move(token, action, **kw):
        assert not bot.tv_move(state, room, token, action, body=dict(action=action, **kw))[1]

    move(tokens[0], "start")
    for i, token in enumerate(tokens):
        assert bot.tv_board(state, room, token)["tv_actor"] == i
        move(token, "act", choice="day")
    for token in tokens:
        b = bot.tv_board(state, room, token)
        assert len(b["my_hand"]) == 7
        move(token, "act", choice=next(m["id"] for m in b["choices"] if m["kind"] == "sell"))
        tv = bot.tv_board(state, room)
        assert not tv["my_hand"] and not tv["choices"] and not tv["cards"]
    assert tv["turn"] == 2


def test_reply_cancel_requires_creator(monkeypatch):
    game = draft()
    game["board_message_id"] = 70
    state = {"games": {}, "sevenwonders": {"-42": game}}
    send, save = Mock(), Mock()
    monkeypatch.setattr(bot, "send", send)
    monkeypatch.setattr(bot, "save_state", save)
    telegram = Mock(return_value={"ok": True, "result": {"status": "member"}})
    monkeypatch.setattr(bot, "api", telegram)

    def cancel(uid):
        bot.handle_command(state, {"chat": {"id": -42, "type": "supergroup"},
                                   "from": {"id": uid}, "text": "/cancel",
                                   "reply_to_message": {"message_id": 70}})

    cancel(2)
    send.assert_called_once_with(-42, bot.creator_cancel_message(game))
    save.assert_not_called()
    assert state["sevenwonders"]["-42"] is game
    cancel(1)
    assert not state["sevenwonders"]
    save.assert_called_once_with(state)
    telegram.assert_called_once_with("getChatMember", chat_id=-42, user_id=2)


@pytest.mark.parametrize("command", ["/cancel", "/sevenwonders_cancel"])
@pytest.mark.parametrize("requester,creator,allowed", [
    ("administrator", {"status": "left"}, True),
    ("creator", {"status": "kicked"}, True),
    ("administrator", {"status": "restricted", "is_member": False}, True),
    ("member", {"status": "left"}, False),
    ("administrator", {"status": "member"}, False),
    ("administrator", {"status": "restricted", "is_member": True}, False),
    ("administrator", {"status": "restricted"}, False),
    ("administrator", None, False),
    (None, {"status": "left"}, False),
])
def test_admin_cancel_after_creator_departure(monkeypatch, command, requester, creator, allowed):
    game = draft()
    game["board_message_id"] = 70
    state = {"games": {}, "sevenwonders": {"-42": game}}

    def telegram(method, chat_id, user_id):
        assert method == "getChatMember" and chat_id == -42
        member = {1: creator, 9: {"status": requester} if requester else None}[user_id]
        return {"ok": member is not None, "result": member}

    monkeypatch.setattr(bot, "api", telegram)
    monkeypatch.setattr(bot, "send", Mock())
    monkeypatch.setattr(bot, "save_state", Mock())
    msg = {"chat": {"id": -42, "type": "supergroup"}, "from": {"id": 9}, "text": command}
    if command == "/cancel":
        msg["reply_to_message"] = {"message_id": 70}
    bot.handle_command(state, msg)
    assert ("-42" not in state["sevenwonders"]) == allowed


def test_telegram_lobby_reminders_and_rematch(monkeypatch):
    state = {"games": {}}
    monkeypatch.setattr(bot, "api", Mock(return_value={"ok": False}))
    monkeypatch.setattr(bot, "_send_game_board", lambda *a: None)
    monkeypatch.setattr(bot, "answer_cb", lambda *a: None)
    monkeypatch.setattr(bot, "send", lambda *a: None)
    chat = {"id": -42, "type": "supergroup"}

    def command(uid, suffix=""):
        bot.handle_command(state, {"chat": chat, "text": "/sevenwonders" + suffix,
                                   "from": {"id": uid, "first_name": f"P{uid}"}})

    command(1)
    command(2, "_join")
    bot.handle_callback(state, {"id": "a", "from": {"id": 1}, "message": {"chat": chat},
                                "data": "w7:npc"})
    command(1, "_start")
    g = state["sevenwonders"]["-42"]
    assert g["phase"] == "side" and w.waiting(g) == [0, 1]
    assert "7 Wonders" in bot.turn_private_message(state, 2)
    assert not bot.sevenwonders_api_move(state, -42, 2, {"action": "act", "choice": "day"})[1]
    assert "7 Wonders" not in bot.turn_private_message(state, 2)
    assert "7 Wonders" in bot.turn_private_message(state, 1)
    g["phase"] = "game_end"
    command(3, "_rematch")
    assert g["phase"] == "lobby" and len(g["players"]) == 3 and g["players"][2]["npc"]
    command(2, "_cancel")
    assert "-42" in state["sevenwonders"]
    command(1, "_cancel")
    assert "-42" not in state["sevenwonders"]
