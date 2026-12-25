import json
import random
from copy import deepcopy
from unittest.mock import patch

import pytest

import ludo as L


def started(n=2):
    g = L.new_game(7, 1, "A")
    g["players"].extend(L.new_player(i, str(i)) for i in range(2, n + 1))
    assert L.start_game(g) is None
    return g


def roll(g, value):
    with patch.object(L.random, "randint", return_value=value):
        assert L.apply_action(g, g["current_index"], "roll", []) is None


def test_lobby_and_invalid_actions_are_atomic():
    g = L.new_game(7, 1, "A")
    assert L.start_game(g)
    assert L.apply_action(g, 0, "roll", [])
    g = started()
    assert L.start_game(g)
    assert L.apply_action(g, 0, "move", [], 0)
    roll(g, 6)
    old = deepcopy(g)
    for seat, action, pawn in [(0, "roll", None), (1, "move", 1),
                               (0, "move", -1), (0, "move", 4),
                               (0, "move", False), (0, "move", "1")]:
        assert L.apply_action(g, seat, action, [], pawn)
        assert g == old


def test_miss_six_entry_extra_turn_and_move_instead_of_entry():
    g = started()
    roll(g, 5)
    assert g["current_index"] == 1 and not g["die"]
    roll(g, 6)
    assert L.apply_action(g, 1, "move", [], 2) is None
    assert g["players"][1]["pawns"] == [-1, -1, 0, -1]
    assert g["current_index"] == 1 and not g["die"]
    roll(g, 6)
    assert L.apply_action(g, 1, "move", [], 2) is None
    assert g["players"][1]["pawns"][2] == 6
    roll(g, 1)
    assert g["players"][1]["pawns"] == [-1, -1, 7, -1]
    assert g["current_index"] == 0 and g["die"] is None
    assert g["last_roll"] == {"seat": 1, "value": 1}


def test_only_legal_pawn_enters_captures_and_rolls_again():
    g = started()
    g["players"][0]["pawns"] = [55, -1, 56, 56]
    g["players"][1]["pawns"][0] = 26
    roll(g, 6)
    assert g["players"][0]["pawns"] == [55, 0, 56, 56]
    assert g["players"][1]["pawns"][0] == L.YARD
    assert g["current_index"] == 0 and g["die"] is None
    assert "captured 1" in g["log"][-1]
    roll(g, 1)
    assert g["die"] == 1
    assert [m["pawn"] for m in L.legal_moves(g)] == [0, 1]
    assert L.apply_action(g, 0, "move", [], 2)


@pytest.mark.parametrize("entries", [(8, 34), (8, 21, 34), (8, 21, 34, 47)])
def test_full_track_entry_capture_and_private_lanes(entries):
    g = started(len(entries))
    for seat, entry in enumerate(entries):
        assert [L.track_square(g, seat, d) for d in range(51)] == [
            (entry + d) % 52 for d in range(51)]
        assert L.track_square(g, seat, 51) is None
    assert L.FINISH == 56
    g["players"][0]["pawns"][0] = 0
    other = g["players"][1]["pawns"]
    distance = 26 if len(entries) == 2 else 39
    other[:] = [distance, distance, 51, -1]
    roll(g, 6)
    assert L.apply_action(g, 0, "move", [], 1) is None
    assert other == [-1, -1, 51, -1]
    assert g["players"][0]["pawns"][:2] == [0, 0]
    g["players"][0]["pawns"][0] = 50
    roll(g, 1)
    assert L.apply_action(g, 0, "move", [], 0) is None
    assert g["players"][0]["pawns"][0] == other[2] == 51


def test_exact_finish_forfeit_six_and_winner():
    g = started()
    end = L.FINISH
    g["players"][0]["pawns"] = [end] * 3 + [end - 1]
    roll(g, 6)
    assert g["current_index"] == 1 and not g["die"]
    roll(g, 3)
    roll(g, 1)
    assert g["phase"] == "game_end" and g["winner_id"] == 1
    assert L.score(g, g["players"][0]) == (4, 0, 0)
    assert L.apply_action(g, 0, "roll", [])


def test_ranking_tiebreaks():
    g = started()
    assert L.score(g, {"pawns": [-1, 0, 12, L.FINISH]}) == (1, 2, 12)


def test_play_on_skips_finishers_even_on_six_and_preserves_order():
    g = started(4)
    g["current_index"] = 2
    for p in g["players"]:
        p["pawns"] = [L.FINISH] * 3 + [L.FINISH - 6]
    roll(g, 6)
    assert g["phase"] == "play_on" and g["winner_id"] == 3
    assert g["current_index"] == 3 and g["die"] is None
    assert not L.legal_moves(g)
    g = json.loads(json.dumps(g))
    old = deepcopy(g)
    for action in ("roll", "move", "start"):
        assert L.apply_action(g, 3, action, [])
        assert g == old
    assert not L.apply_action(g, 1, "continue", [])
    assert g["phase"] == "playing"
    assert L.apply_action(g, 3, "end", [])
    assert L.apply_action(g, 2, "roll", [])
    roll(g, 6)
    assert g["current_index"] == 0 and g["phase"] == "playing"
    roll(g, 5)
    roll(g, 1)
    assert g["current_index"] == 0
    roll(g, 1)
    assert g["winner_id"] == 3 and g["phase"] == "game_end"
    assert [L.place(g, p) for p in g["players"]] == [3, 4, 1, 2]
    assert L.apply_action(g, 1, "continue", [])


def test_end_now_ranks_unfinished_players_by_score():
    g = started(4)
    g["players"][0]["pawns"] = [L.FINISH] * 3 + [L.FINISH - 1]
    g["players"][2]["pawns"][0] = 5
    assert L.apply_action(g, 0, "end", [])
    roll(g, 1)
    assert not L.apply_action(g, 0, "end", [])
    assert g["phase"] == "game_end" and g["winner_id"] == 1
    assert [L.place(g, p) for p in g["players"]] == [1, 3, 2, 3]


@pytest.mark.parametrize("n", [2, 3, 4])
def test_npcs_play_complete_serializable_games(n):
    g = started(n)
    for p in g["players"]:
        p["npc"] = True
    rng = random.Random(n)
    with patch.object(L.random, "randint", rng.randint):
        for _ in range(20):
            L.autoplay_npcs(g, [])
            g = json.loads(json.dumps(g))
            if g["phase"] == "game_end":
                break
    assert g["phase"] == "game_end"
    assert sorted(L.place(g, p) for p in g["players"]) == list(range(1, n + 1))
    assert next(p["user_id"] for p in g["players"] if p.get("place") == 1) == g["winner_id"]
    assert len(g["log"]) == 12
