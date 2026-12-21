"""Wandering Towers engine tests (FB-0312 + FB-0321)."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import wanderingtowers as WT


def make_game(n=2, seed=3):
    g = WT.new_game(1, 10, "A")
    for i in range(1, n):
        g["players"].append(WT.new_player(10 + i, f"P{i}"))
    assert WT.start_game(g, rng=random.Random(seed)) is None
    return g


def test_deck_is_90_over_23_faces():
    assert sum(WT.DECK_COUNTS.values()) == 90
    assert sorted(WT.CARDS) == list(range(1, 24))
    assert WT.CARDS[1] == (None, 1)
    assert WT.CARDS[10] == (5, None)
    assert WT.CARDS[11] == (1, 1)
    assert WT.CARDS[18] == (1, 5)
    assert WT.CARDS[19] == ("die", "die")
    assert WT.CARDS[23] == (None, "die2")


def test_setup_counts_and_placement():
    for n in range(2, 7):
        g = make_game(n, seed=n)
        assert len(g["deck"]) + 3 * n == 90
        assert all(len(p["hand"]) == 3 for p in g["players"])
        assert [p["flasks_empty"] for p in g["players"]] == \
            [WT.POTIONS_BY_COUNT[n]] * n
        assert len(g["wizards"]) == n * WT.WIZARDS_BY_COUNT[n]
        assert len(g["spells"]) == 3
        assert g["ravenskeep"]["space"] == 0
        assert [(t["space"], t["raven"]) for t in g["towers"]] == \
            [(s, s % 2 == 1) for s in range(1, 10)]
        # Wizards fill ghost-light towers in order, all visible.
        placed = [len(WT.top_wizards(g, s)) for s in range(16)]
        total = n * WT.WIZARDS_BY_COUNT[n]
        expect, left = [], total
        for space in range(16):
            take = min(WT.GHOST_LIGHTS[space], left) \
                if 1 <= space <= 9 else 0
            expect.append(take)
            left -= take
        assert placed == expect
        json.dumps(g)  # serialisable


def test_start_rejects_wrong_player_count():
    g = WT.new_game(1, 10, "A")
    assert WT.start_game(g) is not None
    for i in range(6):
        g["players"].append(WT.new_player(20 + i, f"X{i}"))
    assert WT.start_game(g) is not None


def _force_turn(g, idx=0, hand=(1, 1, 1)):
    g["current"] = idx
    g["cards_played"] = 0
    g["spell_cast"] = False
    g["step"] = "play"
    g["ctx"] = None
    g["players"][idx]["hand"] = list(hand)


def test_wizard_move_and_two_cards_then_refill():
    g = make_game(2)
    _force_turn(g, 0)
    mine = [w for w in g["wizards"] if w["player"] == 0
            and WT.top_wizards(g, w["space"])][0]
    start = mine["space"]
    assert WT.apply_action(g, 0, "play0") is None
    assert g["step"] == "target"
    assert WT.apply_action(g, 0, f"wiz{mine['id']}") is None
    assert mine["space"] == (start + 1) % 16
    assert g["step"] == "play" and g["cards_played"] == 1
    # Second card, then spell-or-end, then refill + next player.
    other = [w for w in g["wizards"] if w["player"] == 0
             and w in WT.top_wizards(g, w["space"])][0]
    assert WT.apply_action(g, 0, "play0") is None
    assert WT.apply_action(g, 0, f"wiz{other['id']}") is None
    assert g["step"] == "spell_or_end"
    assert WT.apply_action(g, 0, "endturn") is None
    assert g["current"] == 1
    assert len(g["players"][0]["hand"]) == 3
    assert g["turns_taken"][0] == 1


def test_tower_move_imprisons_and_fills_flask():
    g = make_game(2)
    _force_turn(g, 0, hand=(6, 1, 1))  # tower 1
    # Tower on space 1 (3 wizards atop) moves to space 2,
    # imprisoning space 2's visible wizards.
    victims = WT.top_wizards(g, 2)
    assert victims
    empty_before = g["players"][0]["flasks_empty"]
    assert WT.apply_action(g, 0, "play0") is None
    assert WT.apply_action(g, 0, "tower1_0") is None
    assert WT.top_wizards(g, 2) != victims
    assert all(w in WT.hidden_wizards(g, 2) for w in victims)
    assert g["players"][0]["flasks_empty"] == empty_before - 1
    assert g["players"][0]["flasks_full"] == 1
    # Carried wizards ride on top; space 1 is now empty.
    assert len(WT.top_wizards(g, 2)) == 3
    assert WT.tower_count(g, 1) == 0


def test_tower_cannot_land_on_ravenskeep_but_can_carry_it():
    g = make_game(2)
    # Tower 1 space before Ravenskeep (space 0): space 15.
    g["towers"][0]["space"] = 15
    assert (15, 0) not in WT.legal_tower_moves(g, 1)
    # A tower under Ravenskeep carries it along.
    g["towers"][0]["space"] = 0
    g["towers"][0]["tier"] = 0
    assert (0, 0) in WT.legal_tower_moves(g, 1)
    WT._move_tower(g, 0, 0, 0, 1)
    assert g["ravenskeep"]["space"] == 1


def test_wizard_enters_keep_advances_it_and_ends_turn():
    g = make_game(2)
    _force_turn(g, 0, hand=(1, 1, 1))
    mine = [w for w in g["wizards"] if w["player"] == 0][0]
    # Put the wizard on space 15, visible; Ravenskeep at 0,
    # raven tower top at space 1 has wizards, space 3 raven
    # tower also occupied, space 4 is a raven space with a
    # wizard atop its tower... clear tops to make space 1 the
    # next raven top with no wizards.
    for w in g["wizards"]:
        if w is not mine and w["space"] in (1, 3):
            w["space"] = 10
            w["level"] = 0
    mine["space"] = 15
    mine["level"] = 0
    assert WT.apply_action(g, 0, "play0") is None
    assert WT.apply_action(g, 0, f"wiz{mine['id']}") is None
    assert mine["space"] == -1
    assert g["ravenskeep"]["space"] == 1
    # Turn ended immediately despite a second card unplayed.
    assert g["current"] == 1
    assert len(g["players"][0]["hand"]) == 3


def test_push_discards_hand():
    g = make_game(2)
    _force_turn(g, 0)
    assert WT.apply_action(g, 0, "push") is None
    assert g["step"] == "push_target"
    assert WT.apply_action(g, 0, "cancel") is None
    assert g["step"] == "play"
    assert WT.apply_action(g, 0, "push") is None
    assert WT.apply_action(g, 0, "tower9_0") is None
    assert g["players"][0]["hand"] == []
    assert g["step"] == "spell_or_end"
    assert WT.apply_action(g, 0, "endturn") is None
    assert len(g["players"][0]["hand"]) == 3


def test_die_and_reroll_and_both_die_side_choice():
    g = make_game(2)
    _force_turn(g, 0, hand=(23, 19, 1))  # wizard die2, both die
    rng = random.Random(5)
    assert WT.apply_action(g, 0, "play0", rng=rng) is None
    assert g["step"] == "target" and g["ctx"]["rerolls"] == 1
    first = g["ctx"]["value"]
    assert 1 <= first <= 6
    assert WT.apply_action(g, 0, "reroll", rng=rng) is None
    assert g["ctx"]["rerolls"] == 0
    assert "reroll" not in {o["id"] for o in WT.pending_options(g)}
    assert "cancel" not in {o["id"] for o in WT.pending_options(g)}
    target = [o["id"] for o in WT.pending_options(g)
              if o["id"].startswith("wiz")][0]
    assert WT.apply_action(g, 0, target, rng=rng) is None
    # Both-die: roll first, then choose the side.
    assert WT.apply_action(g, 0, "play0", rng=rng) is None
    assert g["step"] == "side"
    assert "cancel" not in {o["id"] for o in WT.pending_options(g)}
    assert WT.apply_action(g, 0, "side_tower", rng=rng) is None
    assert g["step"] == "target" and g["ctx"]["side"] == "tower"


def test_spells_advance_free_swap_nudge():
    g = make_game(2)
    _force_turn(g, 0)
    g["spells"] = [1, 6, 7]
    g["players"][0]["flasks_full"] = 5
    g["players"][0]["flasks_empty"] = 1
    # Advance any wizard (even an opponent's).
    theirs = [w for w in g["wizards"] if w["player"] == 1][0]
    start = theirs["space"]
    assert WT.apply_action(g, 0, "spell1") is None
    assert WT.apply_action(g, 0, f"wiz{theirs['id']}") is None
    assert theirs["space"] == (start + 1) % 16
    assert g["players"][0]["flasks_full"] == 3
    assert g["spell_cast"] is True
    # Only one spell per turn.
    assert "spell6" not in {o["id"] for o in WT.pending_options(g)}

    # Free a Wizard: every tower is offered (no leak); the
    # right tower frees, a wrong one wastes the spell.
    g2 = make_game(2)
    _force_turn(g2, 0)
    g2["spells"] = [7]
    g2["players"][0]["flasks_full"] = 2
    mine = [w for w in g2["wizards"] if w["player"] == 0][0]
    mine["space"] = 2
    mine["level"] = 0  # under the tower on space 2
    assert WT.apply_action(g2, 0, "spell7") is None
    offered = {o["id"] for o in WT.pending_options(g2)}
    assert "tower2_0" in offered and "tower5_0" in offered
    assert WT.apply_action(g2, 0, "tower2_0") is None
    assert mine in WT.top_wizards(g2, 2)

    # Swap top towers, riders included.
    g3 = make_game(2)
    _force_turn(g3, 0)
    g3["spells"] = [6]
    g3["players"][0]["flasks_full"] = 2
    riders1 = WT.top_wizards(g3, 1)
    assert WT.apply_action(g3, 0, "spell6") is None
    assert WT.apply_action(g3, 0, "tower1_0") is None
    assert g3["step"] == "spell_swap2"
    assert WT.apply_action(g3, 0, "tower3_0") is None
    assert WT.towers_at(g3, 3)[0]["id"] == 0
    assert all(w["space"] == 3 for w in riders1)

    # Nudge Ravenskeep to the next empty top.
    g4 = make_game(2)
    _force_turn(g4, 0)
    g4["spells"] = [5]
    g4["players"][0]["flasks_full"] = 2
    assert WT.apply_action(g4, 0, "spell5") is None
    assert WT.apply_action(g4, 0, "dir_ccw") is None
    assert g4["ravenskeep"]["space"] == 15


def test_final_round_equal_turns_and_tiebreak():
    g = make_game(2)
    g["starter"] = 0
    # Player 0 already achieved both; player 1 has not.
    for w in g["wizards"]:
        if w["player"] == 0:
            w["space"] = -1
    g["players"][0]["flasks_empty"] = 0
    g["players"][0]["flasks_full"] = 2
    _force_turn(g, 0)
    g["cards_played"] = 2
    g["step"] = "spell_or_end"
    assert WT.apply_action(g, 0, "endturn") is None
    assert g["final_round"] is True
    assert g["phase"] == "play" and g["current"] == 1
    _force_turn(g, 1)
    g["cards_played"] = 2
    g["step"] = "spell_or_end"
    assert WT.apply_action(g, 1, "endturn") is None
    assert g["phase"] == "game_end"
    assert g["winners"] == ["A"]


def test_hidden_info_filtering():
    g = make_game(2)
    # Imprison a wizard of player 1 under space 2's tower.
    victim = [w for w in g["wizards"] if w["player"] == 1][0]
    victim["space"] = 2
    victim["level"] = 0
    board = WT.state_for_player(g, 0)
    space2 = board["spaces"][2]
    assert victim["id"] not in {w["id"] for w in space2["wizards"]}
    assert space2["hidden_count"] >= 1
    # Other hands are counts only; own hand is visible.
    assert board["players"][1]["hand"] == []
    assert board["players"][1]["hand_count"] == 3
    assert len(board["players"][0]["hand"]) == 3
    # Spectator sees no hand and no options.
    spec = WT.state_for_player(g, -1)
    assert all(p["hand"] == [] for p in spec["players"])
    assert spec["pending_options"] == []
    # Non-actor sees no pending options.
    other = WT.state_for_player(g, 1 - g["current"])
    assert other["pending_options"] == []
    json.dumps(board)


def test_illegal_actions_rejected():
    g = make_game(2)
    assert WT.apply_action(g, 1 - g["current"], "play0") is not None
    assert WT.apply_action(g, g["current"], "nonsense") is not None
    assert WT.apply_action(g, g["current"], "endturn") is not None


def test_npc_games_finish_all_counts():
    for n in range(2, 7):
        g = make_game(n, seed=n + 10)
        for p in g["players"]:
            p["npc"] = True
        frames = []
        WT.autoplay_npcs(g, rng=random.Random(1),
                         on_step=lambda game: frames.append(
                             WT.state_for_player(game, -1)))
        assert g["phase"] == "game_end", n
        assert len(set(g["turns_taken"])) == 1
        assert g["winners"]
        assert len(frames) > 2
        json.dumps(frames[-1])


def test_render_text_lobby_and_play():
    g = WT.new_game(1, 10, "A")
    assert "lobby" in WT.render_text(g)
    g = make_game(2)
    text = WT.render_text(g)
    assert "Ravenskeep" in text and "🧪" in text
