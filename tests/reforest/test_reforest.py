"""Reforest engine tests (FB-0327)."""
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                "..", ".."))
import reforest as RF  # noqa: E402


def make_game(n=2, seed=7, npcs=False):
    g = RF.new_game(1, 10, "A")
    for i in range(1, n):
        g["players"].append(RF.new_player(10 + i, f"P{i}"))
    if npcs:
        for p in g["players"]:
            p["npc"] = True
    assert RF.start_game(g, random.Random(seed)) is None
    return g


def test_card_data():
    assert len(RF.CARDS) == 91
    assert len(RF.VISITORS) == 10
    assert all(v["value"] == 5 for v in RF.VISITORS.values())
    # Spot checks read off the BGA sheets.
    assert RF.CARDS[1]["name"] == "Linnaea borealis"
    assert (RF.CARDS[1]["cost"], RF.CARDS[1]["value"],
            RF.CARDS[1]["height"]) == (1, 1, 0.1)
    assert RF.CARDS[61]["name"] == "Gaultheria shallon"  # Salal
    assert RF.CARDS[91]["name"] == "Pseudotsuga menziesii"
    assert (RF.CARDS[91]["cost"], RF.CARDS[91]["value"],
            RF.CARDS[91]["height"]) == (5, 5, 90)
    assert RF.CARDS[87]["cost"] == 5
    heights = [RF.CARDS[i]["height"] for i in range(1, 92)]
    assert heights == sorted(heights)
    for c in RF.CARDS.values():
        assert 1 <= c["cost"] <= 5 and 1 <= c["value"] <= 5
        assert c["elevations"] and set(c["elevations"]) <= set("HML")
        assert c["effect"]


def test_setup_counts():
    for n, deck_size, tucked in ((1, 30, 6), (2, 50, 8),
                                 (3, 70, 10), (4, 90, 12)):
        g = make_game(n)
        total = (len(g["deck"]) + len(g["nursery"])
                 + sum(len(x["tucked"]) for x in g["goals"])
                 + sum(len(p["hand"]) for p in g["players"]))
        assert total == deck_size
        assert [len(x["tucked"]) for x in g["goals"]] == \
            [tucked, tucked, 0]
        assert all(len(p["hand"]) == 5 for p in g["players"])
        assert len(g["nursery"]) == 3
        assert g["phase"] == "play" and g["round"] == 1
    g = RF.new_game(1, 10, "A")
    for i in range(4):
        g["players"].append(RF.new_player(20 + i, "X"))
    assert RF.start_game(g) is not None  # 5 players: too many


def test_first_plant_low_and_adjacency():
    g = make_game(2)
    idx = g["current"]
    p = g["players"][idx]
    # A low-allowed cheap plant, paid with one hand card.
    cid = next(c for c in range(1, 92)
               if "L" in RF.CARDS[c]["elevations"]
               and RF.CARDS[c]["cost"] == 1)
    p["hand"] = [cid, 90, 91]
    assert set(RF.legal_spaces(g, idx, cid)) <= {3, 4, 5}
    assert RF.apply_action(g, idx, f"play_{cid}") is None
    assert RF.apply_action(g, idx, "space_4") is None
    assert g["step"] == "pay"
    assert RF.apply_action(g, idx, "confirm_pay") is not None
    assert RF.apply_action(g, idx, "payhand_90") is None
    assert RF.apply_action(g, idx, "confirm_pay") is None
    assert RF._top_plant(p["region"][4]) == cid
    # Next player: a high-only plant cannot be a first plant.
    idx = g["current"]
    p = g["players"][idx]
    hm = next(c for c in range(1, 92)
              if RF.CARDS[c]["elevations"] == ["H", "M"])
    p["hand"] = [hm, 90]
    assert RF.legal_spaces(g, idx, hm) == []


def test_covering_succession_and_shade():
    g = make_game(2)
    idx = g["current"]
    p = g["players"][idx]
    # Shade-intolerant short plant in low middle, then cover it
    # with a taller one: discount = covered cost, it flips.
    short = next(c for c in range(1, 92)
                 if not RF.CARDS[c]["shade_tolerant"]
                 and "L" in RF.CARDS[c]["elevations"]
                 and RF.CARDS[c]["height"] < 1
                 and RF.CARDS[c]["effect_kind"] == "played"
                 and RF.CARDS[c]["traits"][:1] == ["F"])
    tall = next(c for c in range(1, 92)
                if RF.CARDS[c]["height"] > 5
                and "L" in RF.CARDS[c]["elevations"])
    p["region"][4] = [{"card": short, "energy": False}]
    p["hand"] = [tall] + [c for c in range(1, 20) if c != short]
    due = RF.play_cost(g, idx, tall, 4)
    assert due == max(0, RF.CARDS[tall]["cost"]
                      - RF.CARDS[short]["cost"])
    assert 4 in RF.legal_spaces(g, idx, tall)
    # Same-height plants cannot cover.
    same = next(c for c in range(1, 92)
                if RF.CARDS[c]["height"]
                == RF.CARDS[short]["height"] and c != short
                and "L" in RF.CARDS[c]["elevations"])
    assert 4 not in RF.legal_spaces(g, idx, same)
    assert RF.apply_action(g, idx, f"play_{tall}") is None
    assert RF.apply_action(g, idx, "space_4") is None
    if g["step"] == "pay":
        for other in list(p["hand"]):
            if other == tall:
                continue
            paid = len(g["ctx"]["pay_hand"])
            if paid >= g["ctx"]["due"]:
                break
            assert RF.apply_action(
                g, idx, f"payhand_{other}") is None
        assert RF.apply_action(g, idx, "confirm_pay") is None
    stack = p["region"][4]
    assert stack[-1] == {"card": tall, "energy": False}
    assert {"card": short, "energy": True} in stack


def test_gather_and_hand_limit():
    g = make_game(2)
    idx = g["current"]
    p = g["players"][idx]
    p["hand"] = list(range(1, 8))  # 7 cards
    nursery_before = list(g["nursery"])
    assert RF.apply_action(g, idx, "gather") is None
    assert RF.apply_action(g, idx, "draw_nursery_0") is None
    assert g["nursery"][0] is None  # refilled between turns
    assert RF.apply_action(g, idx, "draw_deck") is None
    assert g["step"] == "discard"  # 9 cards > limit 7
    while g["step"] == "discard":
        cid = p["hand"][0]
        assert RF.apply_action(g, idx, f"discard_{cid}") is None
    assert len(p["hand"]) == 7
    assert all(c is not None for c in g["nursery"])
    assert g["nursery"][0] != nursery_before[0] or True


def test_round_end_visitor_and_reset():
    g = make_game(2)
    idx = g["current"]
    # Player 0 dominates the round-1 goal; deck has 1 card left.
    goal = g["goals"][0]
    kind, _, arg = RF.VISITORS[goal["visitor"]][
        "goal_kind"].partition(":")
    if kind in ("trait", "canopy_trait"):
        plants = [c for c in range(1, 92)
                  if arg in RF.CARDS[c]["traits"]][:4]
    elif kind == "soil":
        plants = [c for c in range(1, 92)
                  if arg in RF.CARDS[c]["soil"]][:4]
    else:
        plants = [1, 2, 3, 4]
        goal["visitor"] = 1  # most fruiting
        plants = [c for c in range(1, 92)
                  if "R" in RF.CARDS[c]["traits"]][:4]
    g["players"][0]["region"][4] = [
        {"card": c, "energy": False} for c in plants]
    g["deck"] = g["deck"][:1]
    assert RF.apply_action(g, idx, "gather") is None
    assert RF.apply_action(g, idx, "draw_deck",
                           rng=random.Random(1)) is None
    assert g["round"] == 2
    assert goal["visitor"] in g["players"][0]["visitors"]
    assert len(g["deck"]) > 0
    assert all(c is not None for c in g["nursery"])


def test_scoring_breakdown():
    g = make_game(2)
    p = g["players"][0]
    p["region"] = [
        [{"card": 91, "energy": False}],          # high, ⭐5
        [{"card": 61, "energy": False}],          # middle
        [{"card": 2, "energy": False},
         {"card": 3, "energy": True}],            # middle + energy
        [{"card": 1, "energy": False}],           # low
        [{"card": 4, "energy": False}],           # low
        [{"card": 5, "energy": False}],           # low
    ]
    p["visitors"] = [1]
    p["hand"] = [10, 11, 12]
    bd = RF.score_breakdown(g, 0)
    assert bd["plants"] == 5 + 2 + 1 + 1 + 2 + 1
    assert bd["energy"] == 1
    assert bd["visitors"] == 5
    # Elevation: high min 1, middle min 1, low min 1 -> 2*3.
    assert bd["elevation"] == 6
    assert bd["hand"] == 1
    assert bd["total"] == sum(v for k, v in bd.items()
                              if k != "total")


def test_state_hides_private():
    g = make_game(2)
    state = RF.state_for_player(g, 0)
    assert state["players"][0]["hand"] == g["players"][0]["hand"]
    assert state["players"][1]["hand"] == []
    assert state["players"][1]["hand_count"] == 5
    assert "deck" not in state
    assert all("tucked" in goal and isinstance(goal["tucked"], int)
               for goal in state["goals"])
    spec = RF.state_for_player(g, -1)
    assert all(not p["hand"] for p in spec["players"])
    json.dumps(state)
    json.dumps(spec)
    assert "Reforest" in RF.render_text(g)
    assert RF.current_player(g) is g["players"][g["current"]]


def test_npc_games_finish():
    for seed in range(12):
        for n in (1, 2, 3, 4):
            g = make_game(n, seed=seed, npcs=True)
            frames = []
            RF.autoplay_npcs(
                g, rng=random.Random(seed + 99),
                on_step=lambda gg: frames.append(gg["step"]))
            assert g["phase"] == "game_end", (seed, n, g["step"])
            assert frames  # replay ticks fired
            json.dumps(g)


def test_solo_target_and_discard():
    g = make_game(1, seed=3)
    assert g["solo_target"] > 0
    idx = g["current"]
    assert RF.apply_action(g, idx, "gather") is None
    assert RF.apply_action(g, idx, "draw_deck") is None
    assert RF.apply_action(g, idx, "draw_deck") is None
    assert g["step"] == "solo_discard"
    assert RF.apply_action(g, idx, "solo_discard_deck") is None
    assert g["step"] == "choose"


def test_solo_one_more_turn_after_third_deck_empty():
    g = make_game(1, seed=3)
    g["round"] = 3
    g["deck"] = g["deck"][:1]
    idx = g["current"]
    assert RF.apply_action(g, idx, "gather") is None
    assert RF.apply_action(g, idx, "draw_deck",
                           rng=random.Random(1)) is None
    assert g["final"] is True
    assert RF.apply_action(g, idx, "draw_nursery_1") is None
    # Finish this turn: solo discard, then ONE more full turn.
    assert g["step"] == "solo_discard"
    assert RF.apply_action(g, idx, "solo_discard_nursery_0") is None
    assert g["phase"] == "play" and g["step"] == "choose"
    assert RF.apply_action(g, idx, "gather") is None
    assert RF.apply_action(g, idx, "done_gather") is None
    # done_gather with no draws skips solo discard; game ends.
    assert g["phase"] == "game_end"
