import copy
import json
import random
from collections import Counter
from unittest.mock import patch

import pytest

import bot
import catan as C


@pytest.fixture(autouse=True)
def seeded(monkeypatch):
    monkeypatch.setattr(C, "random", random.Random(42))


def game(n=3):
    g = C.new_game(7, 10, "Ada")
    g["players"].extend(C.new_player(10+i, f"P{i}") for i in range(1, n))
    assert C.start_game(g) is None
    return g


def turn(phase="play"):
    g = game()
    g.update(phase=phase, turn=0)
    return g


def act(g, choice, **data):
    assert C.move(g, C.actor(g), choice, data) is None


def reject(g, seat, choice, **data):
    before = copy.deepcopy(g)
    assert C.move(g, seat, choice, data)
    assert g == before


@pytest.mark.parametrize("n", [3, 4])
def test_island_and_setup(n):
    g = game(n)
    assert (len(g["buildings"]), len(g["roads"])) == (54, 72)
    assert len({v for e in C.PORTS for v in C.EDGES[e]}) == 18
    assert Counter(g["ports"]) == Counter(list(C.RESOURCES) + ["any"]*4)
    assert g["terrain"][g["robber"]] == "desert"
    assert Counter(g["deck"]) == dict(knight=14, roads=2, monopoly=2, plenty=2, point=5)
    red = [set(C.TILES[h]) for h, number in enumerate(g["numbers"]) if number in (6, 8)]
    assert len(set.union(*red)) == 24
    first = C.actor(g)
    order = [(first+i) % n for i in range(n)]
    for step, i in enumerate(order + order[::-1]):
        assert C.actor(g) == i
        choice = C.legal_actions(g)[0]
        reject(g, (i+1) % n, choice)
        act(g, choice)
        v = int(choice.split(":")[1])
        assert all(g["buildings"][w] is None for _, w in C.LINKS[v])
        assert set(C.legal_actions(g)) == {f"road:{e}" for e, _ in C.LINKS[v]}
        act(g, C.legal_actions(g)[0])
        expected = Counter(g["terrain"][h] for h in C.ADJACENT[v]
                           if h != g["robber"] and step >= n)
        assert Counter(g["players"][i]["hand"]) == expected
    assert C.actor(g) == first and g["phase"] == "roll"
    assert all(C.points(g, i) == 2 for i in range(n))


def test_production_city_robber_and_bank_shortages():
    g = turn("roll")
    g["numbers"] = [5] + [0]*18
    g["terrain"][0] = "grain"
    u, v = C.TILES[0][::3]
    g["buildings"][u] = 0
    g["cities"].append(u)
    g["buildings"][v] = 1
    g["robber"] = 0
    C._produce(g, 5)
    assert C.bank(g)["grain"] == 19
    g["robber"] = 1
    with patch.object(C.random, "randint", side_effect=[2, 3]):
        act(g, "roll")
    assert [p["hand"]["grain"] for p in g["players"]] == [2, 1, 0]
    g["players"][2]["hand"]["grain"] = 15
    C._produce(g, 5)
    assert C.bank(g)["grain"] == 1
    g["buildings"][v] = None
    C._produce(g, 5)
    assert g["players"][0]["hand"]["grain"] == 3
    assert C.bank(g)["grain"] == 0


def test_seven_discards_are_atomic_steal_only_from_neighbors():
    g = turn("roll")
    a, b, c = g["players"]
    a["hand"]["ore"] = 7
    b["hand"]["brick"] = 9
    c["hand"]["grain"] = 8
    g["robber"] = 1
    g["buildings"][C.TILES[0][0]] = 1
    with patch.object(C.random, "randint", side_effect=[3, 4]):
        act(g, "roll")
    assert C.actor(g) == 1
    reject(g, 0, "discard", give={"ore": 3})
    for invalid in [{"brick": 3}, {"brick": 4, "ore": -1}, {"ore": 4}, {"brick": 4.0}, []]:
        reject(g, 1, "discard", give=invalid)
    act(g, "discard", give={"brick": 4})
    assert C.actor(g) == 2
    act(g, "discard", give={"grain": 4})
    reject(g, 0, "robber:1")
    act(g, "robber:0")
    reject(g, 0, "steal:2")
    act(g, "steal:1")
    assert g["phase"] == "play"
    assert a["hand"]["brick"] == 1 and b["hand"]["brick"] == 4
    assert "brick" not in str(g["log"])


def test_ports_and_player_trade_terms():
    g = turn()
    a, b, _ = g["players"]
    a["hand"].update(ore=2, brick=3, wool=4)
    b["hand"]["grain"] = 2
    for r in ["ore", "any"]:
        e = C.PORTS[g["ports"].index(r)]
        g["buildings"][C.EDGES[e][0]] = 0
    assert C.rates(g, 0)["ore"] == 2 and C.rates(g, 1)["ore"] == 4
    act(g, "bank:brick:lumber")
    act(g, "bank:ore:lumber")
    assert a["hand"]["lumber"] == 2
    reject(g, 0, "offer", give={"wool": 1}, want={"wool": 2}, to=1)
    reject(g, 0, "offer", give={"wool": 5}, want={"grain": 1}, to=1)
    act(g, "offer", give={"wool": 1}, want={"grain": 3}, to=1)
    reject(g, 1, "accept")
    assert C.move(g, 0, "withdraw") is None
    act(g, "offer", give={"wool": 1, "lumber": 1}, want={"grain": 2}, to=1)
    reject(g, 2, "accept")
    reject(g, 0, "end")
    act(g, "accept")
    assert b["hand"]["wool"] == b["hand"]["lumber"] == 1
    assert a["hand"]["grain"] == 2 and C.actor(g) == 0


def test_building_costs_and_distance():
    g = turn()
    hand = g["players"][0]["hand"]
    hand.update(dict.fromkeys(C.RESOURCES, 3))
    g["buildings"][0] = 0
    reject(g, 0, "road:17")
    act(g, "road:0")
    reject(g, 0, "settle:1")
    act(g, "road:1")
    act(g, "settle:2")
    act(g, "city:2")
    assert C.points(g, 0) == 3
    assert sum(hand.values()) == 2 and hand["wool"] == 2


def test_longest_road_cycle_fork_and_interruption():
    g = turn()
    for e in range(6):
        g["roads"][e] = 0
    assert C.longest_road(g, 0) == 6
    g["roads"][5] = None
    branch = next(e for e, _ in C.LINKS[2] if e >= 6)
    g["roads"][branch] = 0
    assert C.longest_road(g, 0) == 5
    g["longest"] = 0
    C._build(g, 1, "settle", 2)
    assert C.longest_road(g, 0) == 3
    assert g["longest"] is None
    assert f"road:{branch}" not in C._roads(g, 1)
    for p, length in zip(g["players"], [5, 5, 4]):
        p["length"] = length
    C._award(g, "longest", "length", 5)
    assert g["longest"] is None
    g["longest"] = 1
    C._award(g, "longest", "length", 5)
    assert g["longest"] == 1


def test_development_timing_army_and_free_roads():
    g = turn("roll")
    p = g["players"][0]
    p.update(cards=["knight", "roads"], knights=2)
    act(g, "knight")
    assert g["army"] == 0 and C.points(g, 0) == 2
    act(g, C.legal_actions(g)[0])
    assert g["phase"] == "roll"
    g["buildings"][0] = 0
    reject(g, 0, "roads")
    g.update(played=False)
    act(g, "roads")
    act(g, "road:0")
    act(g, "road:1")
    assert g["phase"] == "roll" and not any(p["hand"].values())
    g.update(phase="play", played=False)
    p["hand"].update(ore=1, grain=1, wool=1)
    g["deck"] = ["monopoly"]
    act(g, "buy")
    reject(g, 0, "monopoly:ore")
    act(g, "end")
    assert p["cards"] == ["monopoly"] and not p["bought"]
    g["turn"] = 0
    g["players"][1]["hand"]["ore"] = 5
    act(g, "monopoly:ore")
    assert p["hand"]["ore"] == 5 and not g["players"][1]["hand"]["ore"]
    p["cards"] = ["plenty"]
    g["played"] = False
    g["players"][2]["hand"]["wool"] = 18
    reject(g, 0, "plenty:wool:wool")
    act(g, "plenty:wool:ore")
    assert p["hand"]["ore"] == 6 and p["hand"]["wool"] == 1


def test_hidden_points_and_immediate_win_on_purchase():
    g = turn()
    g["buildings"][:4] = [0]*4
    g["cities"] = list(range(4))
    p = g["players"][0]
    p["cards"] = ["point"]
    p["hand"].update(ore=1, grain=1, wool=1)
    g["deck"] = ["point"]
    assert C.board_json(g, 10)["players"][0]["points"] == 9
    for viewer in [None, 11, 99]:
        b = C.board_json(g, viewer)
        assert b["players"][0]["points"] == 8
        assert not b.get("cards") and not b["options"] and "deck" not in b
        assert all("hand" not in player for player in b["players"])
    act(g, "buy")
    assert g["phase"] == "game_end" and g["winner"] == 0
    assert C.board_json(g)["players"][0]["points"] == 10
    reject(g, 0, "end")


@pytest.mark.parametrize("n", [3, 4])
def test_npc_games_survive_save_and_reach_victory(n):
    g = game(n)
    for step in range(1200):
        if g["phase"] == "game_end":
            break
        if step % 20 == 0:
            g = json.loads(json.dumps(g))
        assert C.npc_move(g) is None
        assert all(0 <= count <= 19 for count in C.bank(g).values())
        assert all(min(p["hand"].values()) >= 0 for p in g["players"])
    assert g["phase"] == "game_end"
    assert C.points(g, g["winner"], True) >= 10


def test_bot_lobby_autoplay_replay_and_stale_action():
    state = {"games": {}}
    with patch.object(bot, "send_board", return_value={"ok": False}):
        for cmd in ["/catan", "/catan_join_npc", "/catan_join_npc"]:
            bot.handle_command(state, {"chat": {"id": 7, "type": "group"},
                                       "from": {"id": 10, "first_name": "A&B"}, "text": cmd})
        g = state["catan"]["7"]
        replay = []
        assert bot.catan_api_move(state, 7, 10, {"action": "start"}, replay)[1] is None
        assert C.actor(g) == 0
        assert replay and all(not frame.get("options") for frame in replay[:-1])
        body = dict(action="act", choice=C.legal_actions(g)[0], revision=0)
        assert bot.catan_api_move(state, 7, 10, body)[1]
        assert g["phase"] == "setup"
        body["revision"] = g["revision"]
        assert bot.catan_api_move(state, 7, 10, body)[1] is None
        assert g["phase"] == "setup_road"
