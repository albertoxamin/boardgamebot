import copy
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import kelp as KP


def started(seed=7):
    g = KP.new_game(7, 42, "Ada")
    g["players"].append(KP.new_player(43, "Bo"))
    assert KP.start_game(g, rng=random.Random(seed)) is None
    return g


def test_setup():
    g = started()
    assert [p["role"] for p in g["players"]] == ["octopus", "shark"]
    kinds = [b["kind"] for b in g["blocks"]]
    assert kinds.count("octopus") == 1
    assert kinds.count("shell") == 7
    assert sum(k in KP.TRAPS for k in kinds) == 1
    assert all(not b["revealed"] for b in g["blocks"])
    assert 1 in g["octo"]["hand"] and len(g["octo"]["hand"]) == 4
    assert sorted(g["shark"]["bag"]) == ["B"] * 7 + ["R"] + ["Y"] * 3
    assert len(g["shark"]["market"]) == 4
    assert g["shark_pos"] in KP.DENS
    assert KP.actor_index(g) == 0
    json.dumps(g)


def test_privacy():
    g = started()
    shark = KP.state_for_player(g, 1)
    assert all(b["kind"] == "hidden" for b in shark["blocks"])
    assert "hand" not in shark["octo"]
    spec = KP.state_for_player(g, 10 ** 9)
    assert all(b["kind"] == "hidden" for b in spec["blocks"])
    assert spec["pending_options"] == []
    assert spec["shark"]["bag"] is None
    octo = KP.state_for_player(g, 0)
    assert octo["octo"]["hand"]
    assert octo["pending_options"]


def test_octo_draw_and_discard():
    g = started()
    # discard a card, hide nothing (nothing revealed yet)
    opts = KP.pending_options(g)
    discard = next(o for o in opts if o["id"].startswith("discard:"))
    assert KP.apply_action(g, 0, discard["id"]) is None
    assert g["octo"]["actions_left"] == 1
    assert KP.apply_action(g, 0, "draw") is None
    # both actions spent -> shark turn with rolled pool
    assert g["phase"] == "shark"
    assert len(g["shark"]["pool"]) == 2
    assert KP.actor_index(g) == 1


def test_play_card_pays_reveal_cost():
    g = started()
    g["octo"]["hand"] = [2]  # Nimble Dodge, cost 1, swap
    assert KP.apply_action(g, 0, "play:0") is None
    assert g["task"]["kind"] == "pay"
    pay = KP.pending_options(g)[0]
    assert KP.apply_action(g, 0, pay["id"]) is None
    assert sum(b["revealed"] for b in g["blocks"]) == 1
    assert g["task"]["kind"] == "swap1"
    assert KP.apply_action(g, 0, "swap1:0") is None
    assert KP.apply_action(g, 0, "swap2:1") is None
    assert g["octo"]["actions_left"] == 1


def test_eat_and_food_win():
    g = started()
    # place octopus at 4, crab at 5, eat card in hand
    for b in g["blocks"]:
        b["kind"] = "shell"
        b["revealed"] = False
    g["blocks"][4]["kind"] = "octopus"
    g["blocks"][5]["kind"] = "food_crab"
    g["octo"]["hand"] = [19]
    g["octo"]["food_track"] = ["food_snail", "food_lobster",
                               "food_abalone"]
    assert KP.apply_action(g, 0, "play:0") is None
    assert g["phase"] == "game_end" and g["winner"] == "octopus"


def test_shark_move_search_energy():
    g = started()
    g["octo"]["actions_left"] = 1
    KP._octo_action_done(g)  # -> shark turn (draw+roll)
    assert g["task"]["kind"] == "shark_pre"
    assert KP.apply_action(g, 1, "to_move") is None
    moves = KP.pending_options(g)
    assert moves and all(o["id"].startswith("move:") for o in moves)
    assert KP.apply_action(g, 1, moves[0]["id"]) is None
    assert g["task"]["kind"] == "shark_search"
    assert KP.apply_action(g, 1, "search_done") is None
    # energy step or straight back to octopus
    if g["task"] and g["task"]["kind"] == "shark_energy":
        done = [o for o in KP.pending_options(g)
                if o["id"] == "energy_done"]
        if done:
            assert KP.apply_action(g, 1, "energy_done") is None
    assert g["phase"] in ("octo", "shark")


def test_current_chain_decreasing():
    g = started()
    g["shark_pos"] = 8
    g["shark_dir_from"] = None
    g["currents"] = {"9": {"colour": "B", "value": 5},
                     "10": {"colour": "B", "value": 3}}
    moves = KP._legal_moves(g)
    assert 11 in moves  # chain 5 -> 3 over both currents
    g["currents"]["10"]["value"] = 6
    moves = KP._legal_moves(g)
    assert 11 not in moves  # increasing chain illegal


def test_confrontation_match_and_escape():
    g = started()
    g["phase"] = "conf_octo"
    g["task"] = None
    g["conf_pending_hunger"] = True
    assert KP.apply_action(g, 0, "conf:red") is None
    # shark view must not leak the choice
    assert "red" not in json.dumps(
        KP.state_for_player(g, 1)["hint"])
    assert KP.apply_action(g, 1, "conf:yellow") is None
    assert g["phase"] != "game_end"
    assert "red" not in g["octo"]["conf"]
    assert len(g["shark"]["hunger"]) == 1
    # Fight escape: Octopus chooses the den on the board.
    assert g["task"]["kind"] == "conf_escape"
    assert KP.actor_index(g) == 0
    den = KP.DENS[-1]
    assert KP.apply_action(g, 0, f"escape_den:{den}") is None
    assert g["shark_pos"] == den
    # match wins
    g2 = started()
    g2["phase"] = "conf_octo"
    g2["task"] = None
    KP.apply_action(g2, 0, "conf:grey")
    KP.apply_action(g2, 1, "conf:grey")
    assert g2["winner"] == "shark"


def test_hunger_exhaustion():
    g = started()
    g["shark"]["hunger"] = ["R"] * 6
    assert KP._hunger_add(g, "R") is True
    assert g["winner"] == "octopus"


def test_illegal_action_rejected():
    g = started()
    assert KP.apply_action(g, 1, "draw") is not None
    assert KP.apply_action(g, 0, "nonsense") is not None


def test_npc_full_games():
    for seed in range(30):
        g = KP.new_game(7, -1, "NPC1")
        g["players"].append(KP.new_player(-2, "NPC2"))
        for p in g["players"]:
            p["is_npc"] = True
        r = random.Random(seed)
        KP.start_game(g, rng=r)
        KP.autoplay_npcs(g, rng=r, max_steps=3000)
        assert g["phase"] == "game_end", seed
        assert g["winner"] in ("octopus", "shark")
        json.dumps(g)
        copy.deepcopy(g)


def test_verified_shark_art_pairs():
    pairs = [(4, 6, "Swift"), (7, 8, "Daring"),
             (9, 13, "Observant"), (10, 17, "Reactive"),
             (12, 15, "Vigilant")]
    for a, b, name in pairs:
        assert KP.SHARK_CARDS[a]["name"] == name
        assert KP.SHARK_CARDS[b]["name"] == name


def test_flight_and_flinch_escapes():
    # Flight: hide + shuffle with one other hidden block.
    g = started()
    g["phase"] = "conf_octo"
    g["task"] = None
    octo_z = next(z for z, b in enumerate(g["blocks"])
                  if b["kind"] == "octopus")
    g["blocks"][octo_z]["revealed"] = True
    assert KP.apply_action(g, 0, "conf:yellow") is None
    assert KP.apply_action(g, 1, "conf:red") is None
    other = next(z for z in range(9) if z != octo_z)
    assert KP.apply_action(g, 0, f"escape_shuffle:{other}") is None
    assert not g["blocks"][octo_z]["revealed"]
    assert not g["blocks"][other]["revealed"]
    assert sorted(b["kind"] for b in g["blocks"]).count("octopus") == 1
    # Flinch: swap Octopus with an adjacent block.
    g = started()
    g["phase"] = "conf_octo"
    g["task"] = None
    octo_z = next(z for z, b in enumerate(g["blocks"])
                  if b["kind"] == "octopus")
    adj = KP.ZONE_ADJ[octo_z][0]
    assert KP.apply_action(g, 0, "conf:grey") is None
    assert KP.apply_action(g, 1, "conf:red") is None
    assert KP.apply_action(g, 0, f"escape_swap:{adj}") is None
    assert g["blocks"][adj]["kind"] == "octopus"
