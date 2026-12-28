"""White Castle Duel engine tests (FB-0364)."""
import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import whitecastleduel as W  # noqa: E402


def started(seed=3):
    random.seed(seed)
    g = W.new_game(7, 42, "Ada")
    g["players"].append(W.new_player(43, "Bo"))
    assert W.start_game(g) is None
    return g


def drafted(seed=3):
    g = started(seed)
    while g["phase"] == "draft":
        idx = W.actor_index(g)
        opt = W.pending_options(g)[0]
        assert W.apply_action(g, idx, opt["id"]) is None
    return g


def opts(g):
    return [o["id"] for o in W.pending_options(g) if o["enabled"]]


def test_setup_and_draft_order():
    g = started()
    assert g["phase"] == "draft"
    # Non-starter picks first.
    assert W.actor_index(g) == 1 - g["starter"]
    assert len(g["draft"]["offer"]) == 3
    assert [len(d) for d in g["decks"]] == [12, 12, 12]
    assert sorted(c["type"] for d in g["decks"] for c in d) == \
        ["flag"] * 12 + ["origami"] * 12 + ["weapon"] * 12
    assert len(g["lantern_market"]) == 3
    assert len(g["lantern_deck"]) == 12
    assert sorted(g["activation"]) == [1, 2, 3, 4, 5, 6]
    assert sorted(l["colour"] for l in g["locations"]) == \
        ["black", "black", "red", "red", "white", "white"]
    assert len(set(g["garden_tiles"])) == 6
    first = W.actor_index(g)
    cid = g["draft"]["offer"][0]
    assert W.apply_action(g, first, f"draft:{cid}") is None
    colour = W.STARTING[cid][0]
    assert g["players"][first]["lantern_cards"][colour]
    assert W.actor_index(g) == g["starter"]
    assert W.apply_action(g, g["starter"],
                          W.pending_options(g)[0]["id"]) is None
    assert g["phase"] == "play"
    assert W.actor_index(g) == g["starter"]
    assert g["round"] == "outgoing"
    json.dumps(g)


def test_token_colour_rules_and_covered_reward():
    g = drafted()
    idx = W.actor_index(g)
    if g["stage"] == "change":
        assert W.apply_action(g, idx, "change:skip") is None
    # Empty location: token colour must differ from printed colour.
    for oid in opts(g):
        if oid.startswith("place:"):
            _, li, colour = oid.split(":")
            assert colour != g["locations"][int(li)]["colour"]
    # Place on an empty location: gain covered (printed) colour.
    place = next(o for o in opts(g) if o.startswith("place:"))
    _, li, _colour = place.split(":")
    covered = g["locations"][int(li)]["colour"]
    res = W.BASE_REWARD[covered]
    before = g["players"][idx]["resources"][res]
    assert W.apply_action(g, idx, place) is None
    assert g["players"][idx]["resources"][res] == before + 1
    assert g["stage"] == "actions"
    assert len(g["adjacent"]) == 2
    # Adjacency matches the castle layout.
    assert [tuple(a[1]) for a in g["adjacent"]] == \
        list(W.ADJACENCY[int(li)])


def test_occupied_stack_colour_constraint():
    g = drafted()
    loc = g["locations"][0]
    loc["stack"] = [{"player": 1, "colour": "red"}]
    idx = W.actor_index(g)
    g["stage"] = "token"
    g["queue"] = []
    places = [o for o in opts(g) if o.startswith("place:0:")]
    assert places and all(not o.endswith(":red") for o in places)
    # Covered colour is the token covered, not the printed colour.
    res = W.BASE_REWARD["red"]
    before = g["players"][idx]["resources"][res]
    assert W.apply_action(g, idx, places[0]) is None
    assert g["players"][idx]["resources"][res] == before + 1


def test_change_tile_swap_once_before_token():
    g = drafted()
    idx = W.actor_index(g)
    g["players"][idx]["change"] = 1
    g["stage"] = "change"
    before = list(g["activation"])
    assert W.apply_action(g, idx, "change:0:1") is None
    assert g["activation"][0] == before[1]
    assert g["activation"][1] == before[0]
    assert g["players"][idx]["change"] == 0
    assert g["stage"] == "token"
    assert not any(o.startswith("change:") for o in opts(g))


def test_well_for_skipped_adjacent_action():
    g = drafted()
    idx = W.actor_index(g)
    g["stage"] = "actions"
    g["queue"] = []
    g["adjacent"] = [["left", ["act", 0]], ["right", ["act", 1]]]
    g["activation"][0] = 1  # garden, unaffordable with 0 food
    g["players"][idx]["resources"]["food"] = 0
    assert W.apply_action(g, idx, "adjacent:left") is None
    # Garden unavailable -> Well benefit task.
    assert g["queue"][0]["kind"] == "well"
    before = g["players"][idx]["points"]
    assert W.apply_action(g, idx, "well:fan") is None
    assert g["players"][idx]["points"] == before + 1


def test_buy_influence_currency_and_optional_scroll():
    g = drafted()
    idx = W.actor_index(g)
    p = g["players"][idx]
    g["decks"][0] = [{"type": "flag", "id": 10}]  # 2 coins, Well x2
    g["stage"] = "actions"
    g["adjacent"] = [["left", ["deck", 0]], ["right", ["act", 0]]]
    g["queue"] = []
    p["coins"], p["seals"] = 2, 5
    assert W.apply_action(g, idx, "adjacent:left") is None
    buy_opts = [o for o in opts(g) if o.startswith("buy:")]
    assert buy_opts == ["buy:0:2"]  # Flag cards: coins only
    assert W.apply_action(g, idx, "buy:0:2") is None
    assert p["coins"] == 0 and p["seals"] == 5
    assert p["influence"][-1]["id"] == 10
    # Scroll optional; skipping grants no Well.
    assert "scroll:do" in opts(g) and "scroll:skip" in opts(g)
    assert W.apply_action(g, idx, "scroll:skip") is None
    assert not g["queue"]


def test_empty_deck_adjacency_is_well():
    g = drafted()
    idx = W.actor_index(g)
    g["decks"][1] = []
    g["stage"] = "actions"
    g["adjacent"] = [["left", ["deck", 1]], ["right", ["act", 0]]]
    g["queue"] = []
    assert W.apply_action(g, idx, "adjacent:left") is None
    assert g["queue"][0]["kind"] == "well"


def _force_action(g, name, discount=0):
    idx = W.actor_index(g)
    g["stage"] = "actions"
    g["adjacent"] = [["left", ["act", 0]]]  # keep turn from ending
    g["queue"] = [{"kind": "action", "name": name,
                   "discount": discount, "on_skip": "well"}]
    return idx


def test_garden_training_courtier_trade_lantern_improve():
    g = drafted()
    idx = _force_action(g, "garden")
    p = g["players"][idx]
    p["resources"]["food"] = 2
    assert W.apply_action(g, idx, "garden:0") is None
    assert p["resources"]["food"] == 0
    assert g["garden_seals"][0][0] == idx
    while g["queue"]:
        assert W.apply_action(g, idx, opts(g)[0]) is None

    idx = _force_action(g, "training")
    p["resources"]["iron"] = 5
    assert W.apply_action(g, idx, "training:elite") is None
    assert g["yard"]["elite"]["seals"] == [idx]
    assert g["queue"][0]["kind"] == "choice"
    assert W.apply_action(g, idx, "choice:1") is None
    while g["queue"]:
        assert W.apply_action(g, idx, opts(g)[0]) is None

    idx = _force_action(g, "courtier")
    p["resources"]["pearl"] = 5
    court = [o for o in opts(g) if o.startswith("courtier:")]
    assert any(":left:" in o for o in court)
    assert any(":right:" in o for o in court)
    assert W.apply_action(g, idx, "courtier:left:2") is None
    assert p["path"] == "left"
    assert g["players"][1 - idx]["path"] == "right"
    assert p["courtier"] == 2
    while g["queue"]:
        assert W.apply_action(g, idx, opts(g)[0]) is None
    # No move beyond step 7.
    p["courtier"] = 7
    p["resources"]["pearl"] = 7
    _force_action(g, "courtier")
    assert not [o for o in opts(g) if o.startswith("courtier:")]

    g["queue"] = []
    idx = _force_action(g, "trade")
    p["resources"] = {"food": 2, "iron": 0, "pearl": 0}
    assert "trade:common" in opts(g)
    assert W.apply_action(g, idx, "trade:common") is None
    assert W.apply_action(g, idx, "payres:food") is None
    assert W.apply_action(g, idx, "payres:food") is None
    assert len(p["merchandise"]) == 1

    idx = _force_action(g, "lantern")
    before = p["resources"]["food"]
    assert W.apply_action(g, idx, "lantern:red") is None
    assert p["resources"]["food"] == before + 1

    p["influence"] = [{"type": "flag", "id": 7, "improved": False},
                      {"type": "flag", "id": 8, "improved": False}]
    idx = _force_action(g, "improve")
    assert W.apply_action(g, idx, "improve:go") is None
    assert W.apply_action(g, idx, "improve:0") is None
    assert W.apply_action(g, idx, "improve:1") is None
    assert all(c["improved"] for c in p["influence"])


def test_discount_and_lantern_card_market_refill():
    g = drafted()
    idx = _force_action(g, "garden", discount=1)
    p = g["players"][idx]
    p["resources"]["food"] = 1  # stone column 2-1
    assert "garden:0" in opts(g)
    market_before = list(g["lantern_market"])
    deck_before = list(g["lantern_deck"])
    g["queue"] = [{"kind": "lantern_card", "activate": False}]
    assert W.apply_action(g, idx, "lanterncard:0") is None
    assert g["lantern_market"] == market_before[1:] + [deck_before[0]]


def test_caps_and_convert():
    g = drafted()
    idx = W.actor_index(g)
    p = g["players"][idx]
    p["coins"], p["seals"] = 8, 2  # storage full
    g["queue"] = [{"kind": "immediate",
                   "effect": {"e": "gain_coin", "n": 3}}]
    W.pending_options(g)
    assert p["coins"] == 8  # excess lost
    p["change"] = 2
    g["queue"] = [{"kind": "immediate",
                   "effect": {"e": "change", "n": 1}}]
    W.pending_options(g)
    assert p["change"] == 2
    p["resources"]["food"] = 7
    g["queue"] = [{"kind": "immediate",
                   "effect": {"e": "gain_res", "res": "food", "n": 2}}]
    W.pending_options(g)
    assert p["resources"]["food"] == 7
    # Anytime 2 seals -> 1 resource.
    g["queue"] = []
    g["stage"] = "token"
    p["seals"] = 3
    assert "convert:iron" in opts(g)
    assert W.apply_action(g, idx, "convert:iron") is None
    assert p["seals"] == 1


def test_scoring_worked_example():
    g = drafted()
    p = g["players"][0]
    p["points"] = 6
    p["coins"], p["seals"] = 3, 2
    p["resources"] = {"food": 0, "iron": 0, "pearl": 3}
    p["courtier"] = 4  # level x2
    p["influence"] = (
        [{"type": "flag", "id": 7, "improved": True},
         {"type": "flag", "id": 8, "improved": True}] +      # 6 flags
        [{"type": "weapon", "id": 9, "improved": True},      # 2 katana
         {"type": "weapon", "id": 5, "improved": True},      # 1 kabuto
         {"type": "weapon", "id": 6, "improved": True}] +    # 1 kabuto
        [{"type": "origami", "id": 7, "improved": True},
         {"type": "origami", "id": 8, "improved": True},
         {"type": "origami", "id": 1, "improved": True}])    # 5 blue
    g["garden_seals"] = [[None, None]] * 6
    g["garden_seals"] = [[None, None] for _ in range(6)]
    g["garden_seals"][2][0] = 0   # 1 white crane
    g["garden_seals"][5][0] = 0   # 2 white cranes
    p["merchandise"] = [{"kind": "luxury", "id": 1}]  # 2 white cranes
    g["yard"]["basic"]["seals"] = [0, 0]
    g["yard"]["elite"]["seals"] = [0]
    s = W.score_breakdown(g, 0)
    assert s["in_game"] == 6
    assert s["flags"] == 12       # 6 x2
    assert s["katana"] == 4       # 2 x2 basic
    assert s["kabuto"] == 8       # 2 x (2 + 2x1)
    assert s["cranes"] == 25      # 5 blue x 5 white
    assert s["leftover"] == 2     # 1 money + 1 pearl
    assert s["total"] == 57


def test_tiebreaks():
    g = drafted()
    for p in g["players"]:
        p["points"] = 10
        p["coins"] = p["seals"] = 0
        p["resources"] = {r: 0 for r in W.RESOURCES}
        p["influence"] = []
        p["merchandise"] = []
    g["garden_seals"] = [[None, None] for _ in range(6)]
    g["yard"]["basic"]["seals"] = []
    g["yard"]["elite"]["seals"] = []
    g["players"][0]["courtier"] = 0
    g["players"][1]["courtier"] = 0
    g["garden_seals"][0][0] = 1  # Bo: +1 flag icon but level 0, seal tiebreak
    W._final_scoring(g)
    assert g["winners"] == ["Bo"]
    g["garden_seals"][0][0] = None
    g["players"][0]["courtier"] = 2
    W._final_scoring(g)
    assert g["winners"] == ["Ada"]
    g["players"][1]["courtier"] = 2
    W._final_scoring(g)
    assert sorted(g["winners"]) == ["Ada", "Bo"]


def test_privacy_spectator():
    g = drafted()
    board = W.state_for_player(g, 10 ** 9)
    assert board["pending_options"] == []
    for deck in board["decks"]:
        assert set(deck) == {"top", "count"}
    assert "lantern_deck" not in board
    for merch in board["merchandise"].values():
        assert set(merch) == {"top", "count"}
    json.dumps(board)


@pytest.mark.parametrize("seed", range(6))
def test_npc_full_games(seed):
    random.seed(seed)
    g = W.new_game(7, 42, "Ada")
    g["players"].append(W.new_player(43, "NPC"))
    g["players"][0]["npc"] = True
    g["players"][1]["npc"] = True
    assert W.start_game(g) is None
    steps = []
    W.autoplay_npcs(g, on_step=lambda gg: steps.append(1))
    assert g["phase"] == "game_end"
    assert g["winners"]
    assert len(steps) > 50
    json.dumps(g)
