"""Rummikub engine tests: set validity, initial meld,
manipulation legality, jokers, scoring, NPC, privacy."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rummikub as RK  # noqa: E402


def T(c, n, i):
    return {"id": i, "c": c, "n": n}


def game_with(rack_a, table=None, melded_a=True, rack_b=None):
    g = RK.new_game(1, 1, "Ada")
    g["players"].append(RK.new_player(2, "Bob"))
    g["phase"] = "play"
    g["round"] = 1
    g["rounds_total"] = 1
    g["pool"] = [T("red", 1, 900)]
    g["table"] = table or []
    g["players"][0]["rack"] = rack_a
    g["players"][0]["melded"] = melded_a
    g["players"][1]["rack"] = rack_b or [T("blue", 2, 901)]
    g["players"][1]["melded"] = True
    g["current_index"] = 0
    return g


# ---------------------------------------------------------- validity
def test_pool_composition():
    pool = RK.build_pool(random.Random(1))
    assert len(pool) == 106
    assert sum(1 for t in pool if t["c"] == "joker") == 2
    from collections import Counter
    counts = Counter((t["c"], t["n"]) for t in pool
                     if t["c"] != "joker")
    assert set(counts.values()) == {2}
    assert len({t["id"] for t in pool}) == 106


def test_group_and_run_validity():
    assert RK.is_valid_set([T("red", 7, 1), T("blue", 7, 2),
                            T("black", 7, 3)])
    assert not RK.is_valid_set([T("red", 7, 1), T("red", 7, 2),
                                T("black", 7, 3)])  # dup colour
    assert not RK.is_valid_set([T("red", 7, 1), T("blue", 7, 2),
                                T("black", 7, 3),
                                T("orange", 7, 4),
                                T("joker", 0, 5)])  # group of 5
    assert RK.is_valid_set([T("red", 3, 1), T("red", 4, 2),
                            T("red", 5, 3), T("red", 6, 4)])
    assert not RK.is_valid_set([T("red", 3, 1), T("red", 5, 2),
                                T("red", 6, 3)])  # gap
    assert not RK.is_valid_set([T("red", 12, 1), T("red", 13, 2),
                                T("red", 1, 3)])  # no wrap
    assert not RK.is_valid_set([T("red", 3, 1), T("red", 3, 2),
                                T("red", 4, 3)])  # dup in run
    assert not RK.is_valid_set([T("red", 3, 1), T("red", 4, 2)])


def test_joker_values():
    # joker fills a run gap
    assert RK.set_value([T("red", 3, 1), T("joker", 0, 2),
                         T("red", 5, 3)]) == 12
    # joker extends high for meld value
    assert RK.set_value([T("red", 11, 1), T("red", 12, 2),
                         T("joker", 0, 3)]) == 36
    # but cannot extend past 13
    assert RK.set_value([T("red", 12, 1), T("red", 13, 2),
                         T("joker", 0, 3)]) == 36  # 11-12-13
    # group with joker
    assert RK.set_value([T("red", 9, 1), T("blue", 9, 2),
                         T("joker", 0, 3)]) == 27
    assert RK.rack_value([T("joker", 0, 1), T("red", 5, 2)]) == 35


# ---------------------------------------------------------- meld
def test_initial_meld_30():
    rack = [T("red", 10, 1), T("red", 11, 2), T("red", 12, 3),
            T("blue", 2, 4)]
    g = game_with(rack, melded_a=False)
    assert RK.apply_action(g, 0, {"type": "play",
                                  "table": [[1, 2, 3]]}) is None
    assert g["players"][0]["melded"]
    assert len(g["players"][0]["rack"]) == 1


def test_initial_meld_under_30_rejected():
    rack = [T("red", 3, 1), T("red", 4, 2), T("red", 5, 3)]
    g = game_with(rack, melded_a=False)
    err = RK.apply_action(g, 0, {"type": "play",
                                 "table": [[1, 2, 3]]})
    assert err and "30" in err
    assert len(g["players"][0]["rack"]) == 3  # unchanged


def test_initial_meld_cannot_touch_table():
    table = [[T("blue", 7, 10), T("black", 7, 11),
              T("orange", 7, 12)]]
    rack = [T("red", 7, 1), T("red", 10, 2), T("red", 11, 3),
            T("red", 12, 4)]
    g = game_with(rack, table=table, melded_a=False)
    err = RK.apply_action(g, 0, {"type": "play",
                                 "table": [[10, 11, 12, 1],
                                           [2, 3, 4]]})
    assert err and "initial meld" in err


# ---------------------------------------------------------- manipulation
def test_manipulation_split_run():
    # table run 3-8 red; rack blue/black 5 -> split off red 5
    table = [[T("red", n, 10 + n) for n in range(3, 9)]]
    rack = [T("blue", 5, 1), T("black", 5, 2), T("orange", 1, 3)]
    g = game_with(rack, table=table)
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [13, 14],          # red 3,4 -- invalid alone
        [16, 17, 18],      # red 6,7,8
        [15, 1, 2],        # group of 5s
    ]})
    assert err  # 3-4 leftover invalid
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [13, 14, 15, 16],  # red 3-6
        [17, 18],          # invalid
        [1, 2],
    ]})
    assert err
    # legal: keep 3-4-5... use rack tiles differently:
    # run 3-4-5-6-7-8 -> 3-4-5 + 6-7-8, group needs red5: no.
    # Instead add group with stolen 8? blue/black 8 not held.
    # Legal split: [3,4,5] [6,7,8] plus nothing from rack is
    # not a play; so this rack cannot manipulate legally here.
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [13, 14, 15], [16, 17, 18]]})
    assert err and "at least one" in err


def test_manipulation_steal_from_group_of_four():
    table = [[T("red", 9, 10), T("blue", 9, 11),
              T("black", 9, 12), T("orange", 9, 13)]]
    rack = [T("red", 10, 1), T("red", 11, 2), T("blue", 1, 3)]
    g = game_with(rack, table=table)
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [11, 12, 13],      # group of 9s minus red
        [10, 1, 2],        # red run 9-10-11
    ]})
    assert err is None
    assert len(g["players"][0]["rack"]) == 1


def test_table_tile_cannot_go_to_rack():
    table = [[T("red", 9, 10), T("blue", 9, 11),
              T("black", 9, 12), T("orange", 9, 13)]]
    rack = [T("red", 10, 1), T("red", 11, 2)]
    g = game_with(rack, table=table)
    # dropping a table tile into the rack is rejected below
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [10, 11, 12, 13], [1, 2]]})
    assert err  # set of 2 invalid
    g = game_with([T("orange", 10, 1), T("orange", 11, 2)],
                  table=table)
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [10, 11, 12], [13, 1, 2]]})  # orange 9-10-11 legal!
    assert err is None
    g = game_with(rack, table=table)
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [11, 12, 13]]})  # red 9 vanished to rack
    assert err and "stay on the table" in err


def test_joker_replacement_must_reuse():
    table = [[T("red", 5, 10), T("joker", 0, 11),
              T("red", 7, 12)]]
    rack = [T("red", 6, 1), T("blue", 6, 2), T("black", 6, 3),
            T("orange", 2, 4)]
    g = game_with(rack, table=table)
    # replace joker with red 6, joker joins group of 6s
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [10, 1, 12], [2, 3, 11]]})
    assert err is None
    # keeping the joker in rack is rejected
    g = game_with(rack, table=table)
    err = RK.apply_action(g, 0, {"type": "play", "table": [
        [10, 1, 12], [2, 3, 1]]})
    assert err  # dup tile / joker missing


def test_draw_and_turn_order():
    g = game_with([T("red", 3, 1)])
    assert RK.apply_action(g, 1, "draw")  # not Bob's turn
    assert RK.apply_action(g, 0, "draw") is None
    assert len(g["players"][0]["rack"]) == 2
    assert g["current_index"] == 1


# ---------------------------------------------------------- scoring
def test_round_end_scoring():
    rack = [T("red", 10, 1), T("red", 11, 2), T("red", 12, 3)]
    g = game_with(rack, rack_b=[T("joker", 0, 50), T("blue", 5, 51)])
    err = RK.apply_action(g, 0, {"type": "play",
                                 "table": [[1, 2, 3]]})
    assert err is None
    assert g["phase"] == "game_end"  # rounds_total=1
    assert g["players"][1]["score"] == -35
    assert g["players"][0]["score"] == 35
    assert g["winner"] == 0


def test_stalemate_scoring():
    g = game_with([T("red", 3, 1)],
                  rack_b=[T("blue", 10, 50), T("blue", 11, 51)])
    g["pool"] = []
    assert RK.apply_action(g, 0, "draw") is None  # pass
    assert RK.apply_action(g, 1, "draw") is None  # pass -> end
    assert g["phase"] == "game_end"
    # Ada rack 3, Bob 21: Bob loses 18, Ada gains 18
    assert g["players"][0]["score"] == 18
    assert g["players"][1]["score"] == -18


def test_multi_round_flow():
    g = RK.new_game(1, 1, "Ada")
    g["players"].append(RK.new_player(2, "Bob"))
    g["rounds_total"] = 3
    assert RK.start_game(g, random.Random(3)) is None
    assert g["round"] == 1
    assert all(len(p["rack"]) == 14 for p in g["players"])
    assert len(g["pool"]) == 106 - 28


# ---------------------------------------------------------- NPC
def test_npc_melds_and_plays():
    # NPC with an obvious 30+ meld must play it, not draw
    rack = [T("red", 10, 1), T("red", 11, 2), T("red", 12, 3),
            T("blue", 1, 4)]
    g = game_with([T("blue", 2, 90)], rack_b=rack)
    g["players"][1]["melded"] = False
    g["current_index"] = 1
    act = RK.npc_action(g, 1)
    assert act["type"] == "play"
    assert RK.apply_action(g, 1, act) is None
    assert g["players"][1]["melded"]


def test_npc_manipulates():
    table = [[T("red", 9, 10), T("blue", 9, 11),
              T("black", 9, 12), T("orange", 9, 13)]]
    rack = [T("red", 10, 1), T("red", 11, 2), T("blue", 1, 3)]
    g = game_with([T("blue", 2, 90)], table=table, rack_b=rack)
    g["current_index"] = 1
    act = RK.npc_action(g, 1)
    assert act["type"] == "play"
    assert RK.apply_action(g, 1, act) is None
    assert len(g["players"][1]["rack"]) == 1


def test_npc_full_game():
    rng = random.Random(11)
    g = RK.new_game(1, 1, "Ada")
    g["players"].append(RK.new_player(2, "Bob"))
    for p in g["players"]:
        p["npc"] = True
    g["rounds_total"] = 1
    assert RK.start_game(g, rng) is None
    RK.autoplay_npcs(g, rng=rng)
    assert g["phase"] == "game_end"
    assert sum(p["score"] for p in g["players"]) == 0


def test_autoplay_on_step_contract():
    rng = random.Random(5)
    g = RK.new_game(1, 1, "Ada")
    g["players"].append(RK.new_player(2, "Bob"))
    g["players"][1]["npc"] = True
    assert RK.start_game(g, rng) is None
    g["current_index"] = 1
    steps = []
    RK.autoplay_npcs(g, rng=rng,
                     on_step=lambda gg: steps.append(gg["phase"]))
    assert len(steps) >= 2  # before first + after


# ---------------------------------------------------------- privacy
def test_state_privacy():
    g = game_with([T("red", 3, 1), T("red", 4, 2)],
                  rack_b=[T("blue", 9, 50)])
    mine = RK.state_for_player(g, 0)
    assert len(mine["players"][0]["rack"]) == 2
    assert "rack" not in mine["players"][1]
    assert mine["players"][1]["rack_count"] == 1
    spec = RK.state_for_player(g, 10 ** 9)
    assert all("rack" not in p for p in spec["players"])
    assert spec["actor"] == 0


def test_pending_options():
    g = game_with([T("red", 3, 1)], melded_a=False)
    opts = RK.pending_options(g)
    assert [o["id"] for o in opts] == ["draw", "play"]
    g["phase"] = "lobby"
    assert RK.pending_options(g) == []
