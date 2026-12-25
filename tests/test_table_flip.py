"""The table flip travels with polls, not moves, board state or replay frames."""
import copy
import json
import time
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

import bot


@pytest.fixture
def table(monkeypatch):
    monkeypatch.setattr(bot, "WEB_PORT", 0)
    monkeypatch.setattr(bot, "verify_init_data", {"ada": 42, "sam": 43, "guest": 44}.get)
    clock = Mock(wraps=time)
    clock.monotonic.return_value = 100
    monkeypatch.setattr(bot, "time", clock)
    game = bot.G.new_game(7, 42, "Ada")
    game["players"].append(bot.G.new_player(43, "Sam"))
    state = {"games": {"7": game, "8": bot.G.new_game(8, 42, "Ada")}}
    server = bot.start_web_server(state)

    def request(path, body=None, status=200):
        data = json.dumps(body).encode() if body is not None else None
        try:
            response = urlopen(f"http://127.0.0.1:{server.server_port}/api/" + path, data, timeout=3)
        except HTTPError as e:
            response = e
        with response:
            assert response.status == status
            return json.load(response)

    try:
        yield state, request, clock
    finally:
        server.shutdown()
        server.server_close()


def test_table_flip_is_shared_temporary_and_does_not_move(table):
    state, request, clock = table
    body = {"key": "games", "chat_id": 7, "init_data": "ada"}
    poll = "game?chat_id=7&init_data=sam"
    before = copy.deepcopy(state)
    board = request(poll)["game"]
    for identity in ("invalid", "guest"):
        request("table-flip", dict(body, init_data=identity), 403)
    assert "table_flip" not in request(poll)
    flip = request("table-flip", body)["table_flip"]
    assert flip["name"] == "Ada" and flip["elapsed_ms"] == 0
    clock.monotonic.return_value += 4
    seen = request(poll)
    assert seen["game"] == board
    assert seen["table_flip"] == dict(flip, elapsed_ms=4000)
    assert "table_flip" not in request("game?chat_id=8&init_data=ada")
    assert request("table-flip", dict(body, init_data="sam"))["table_flip"] == seen["table_flip"]
    clock.monotonic.return_value += 6
    assert "table_flip" not in request(poll)
    assert request("table-flip", body)["table_flip"]["id"] != flip["id"]
    assert state == before
    state["games"]["7"] = bot.G.new_game(7, 42, "Ada")
    assert "table_flip" not in request(poll)


def test_tv_flip_needs_a_seat_in_that_room(table):
    state, request, _ = table
    room, _ = bot.tv_create(state, "azul")
    player, _ = bot.tv_join(state, room, "Sam")
    body = {"key": "azul", "room": room, "token": player["token"]}
    poll = "tv/game?room=" + room
    board = request(poll)["board"]
    before = copy.deepcopy(state)
    request("table-flip", dict(body, token=""), 403)
    request("table-flip", dict(body, key="games"), 403)
    flip = request("table-flip", body)["table_flip"]
    seen = request(poll)
    assert seen["table_flip"] == flip and seen["board"] == board
    assert state == before
