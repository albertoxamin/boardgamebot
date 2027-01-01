"""Pergola engine tests (FB-0366)."""
import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import pergola as PG  # noqa: E402


def started(n=2, seed=3, npc=False):
    g = PG.new_game(7, 42, "Ana")
    for i in range(n - 1):
        p = PG.new_player(-1 - i if npc else 43 + i, f"P{i}")
        if npc:
            p["npc"] = True
        g["players"].append(p)
    assert PG.start_game(g, rng=random.Random(seed)) is None
    return g


def play_first(g, steps=2000):
    for _ in range(steps):
        if g["phase"] == "game_end":
            return
        opts = PG.pending_options(g)
        assert opts, (g["stage"], g["queue"])
        err = PG.apply_action(g, g["current"], opts[0]["id"])
        assert err is None, err
    raise AssertionError("game did not finish")


def test_tool_components_match_supply():
    total = Counter()
    cells = []
    for tools in PG.TOOLS.values():
        for cell, comps in tools:
            cells.append(cell)
            total.update(comps)
    assert len(cells) == 63 and len(set(cells)) == 63
    assert 15 not in cells  # the one empty sprite cell
    for comp, count in total.items():
        assert count <= PG.SUPPLY[comp], comp
    # Exact matches decoded from the BGA tool sheet.
    assert total[PG.HB] == total[PG.HR] == total[PG.HY] == 11
    assert total[PG.BS] == total[PG.BL] == 10
    assert total[PG.LV] == 19
    assert total[PG.M2] == 14 and total[PG.M1] == 12
    for lantern in (PG.LN_BLUE, PG.LN_PINK, PG.LN_MAG, PG.LN_ORANGE):
        assert total[lantern] == 4


def test_setup_by_player_count():
    for n, tools in ((2, 33), (3, 48), (4, 63)):
        g = started(n)
        assert len(g["slots"]) == 4
        assert all(t["type"] == "shovel" for t in g["slots"])
        assert len(g["deck"]) == tools - 4
        assert [len(p) for p in g["leaf_piles"]] == [10, 10, 10]
        stack = 3 if n == 4 else 2
        assert all(len(s) == stack for s in g["pond"].values())
        assert g["pond"]["1"][0] == "large"


def test_start_requires_two():
    g = PG.new_game(7, 42, "Ana")
    assert PG.start_game(g)


def test_pick_tool_enrich_then_action_then_slide():
    g = started(2)
    slot_tool = g["slots"][1]
    opts = PG.pending_options(g)
    assert [o["id"] for o in opts] == ["tool:0", "tool:1", "tool:2",
                                       "tool:3"]
    assert PG.apply_action(g, 1, "tool:1")  # not your turn
    assert PG.apply_action(g, 0, "tool:9")  # bogus
    assert PG.apply_action(g, 0, "tool:1") is None
    assert g["picked_action"] == "bird"
    assert g["slots"][1] is None
    # Finish the turn with first options.
    guard = 0
    while g["current"] == 0 and g["phase"] == "playing" and guard < 50:
        guard += 1
        assert PG.apply_action(g, 0, PG.pending_options(g)[0]["id"]) \
            is None
    assert g["players"][0]["tools"] == 1
    assert g["current"] == 1
    # Tools slid right, new tool above flutter (slot 0).
    assert all(t is not None for t in g["slots"])
    assert slot_tool not in g["slots"]


def test_scoring_worked_example():
    p = PG.new_player(1, "Jane")
    p["hollyhock"] = {"blue": [True, True, False],
                      "red": [True, False],
                      "yellow": [False, False]}
    # levels: 3 colours, 3 colours, 1 colour -> 6+6+1
    p["magnolia"] = [{"type": "double", "level": 1, "ladybug": True},
                     {"type": "single", "level": 2, "ladybug": True},
                     {"type": "single", "level": 2, "ladybug": True},
                     {"type": "single", "level": 4, "ladybug": False},
                     {"type": "single", "level": 5, "ladybug": False}]
    p["buttercups"] = [{"size": "small", "bees": 1},
                       {"size": "large", "bees": 2},
                       {"size": "large", "bees": 1}]
    p["lavender_leaves"] = 4
    p["lavender_pairs"] = [{"bonus": "flower", "bees": 3},
                           {"bonus": "dragonfly", "bees": 0}]
    p["dragonflies"] = ["small", "medium", "large"]
    p["leaves"] = ["green", "green", "pink"]
    p["flying"] = {"butterfly": 1, "ladybug": 0, "bee": 0}
    p["honey"] = ["butterfly", "leaves"]
    p["cascade_bonuses"] = ["set", "honey"]
    p["lanterns"] = [{"type": "blue", "used": True}]
    s = PG.score_breakdown(p)
    assert s["hollyhock"] == 13
    assert s["butterfly"] == 1 + 2 + 1  # blue L1, blue L2, red L1
    assert s["magnolia"] == 1 + 1 + 1 + 2 + 3
    assert s["ladybug"] == 1 + 2 * 2  # one on L1, two on L2
    assert s["buttercup"] == 3
    assert s["bee"] == 2 + 4 + 8
    assert s["lavender"] == 8
    assert s["dragonfly"] == 1 + 3 + 5
    assert s["leaves"] == 2
    assert s["honey"] == 4 + 1  # 4 butterflies, 3 leaves // 2
    assert s["cascade"] == 3 + 4  # min(4,3,6) sets, 2 pots x2
    assert s["total"] == sum(v for k, v in s.items() if k != "total")


def test_frog_dragonfly_requirement_and_once_per_type():
    g = started(2)
    p = g["players"][0]
    p["hollyhock"]["blue"] = [False] * 4
    g["stage"] = "turn"
    g["queue"] = [{"kind": "action", "action": "frog"}]
    ids = [o["id"] for o in PG.pending_options(g)]
    assert "frog:1" in ids       # hollyhock lily, requirement met
    assert "frog:3" not in ids   # magnolia lily, not met
    assert PG.apply_action(g, 0, "frog:1") is None
    assert p["dragonflies"] == ["large"]
    assert p["dragonfly_types"] == ["hollyhock"]
    # Jump away and back: no second hollyhock dragonfly.
    g["current"] = 0
    g["stage"] = "turn"
    g["queue"] = [{"kind": "action", "action": "frog"}]
    assert PG.apply_action(g, 0, "frog:2") is None  # ladybug lily
    # place the ladybug (flying is last option)
    assert PG.apply_action(g, 0, "place:flying") is None
    g["current"] = 0
    g["stage"] = "turn"
    g["queue"] = [{"kind": "action", "action": "frog"}]
    assert PG.apply_action(g, 0, "frog:1") is None
    assert p["dragonflies"] == ["large"]


def test_frog_stuck_passes():
    g = started(2)
    p = g["players"][0]
    p["frog"] = 2  # neighbours are all dragonfly lilies
    g["stage"] = "turn"
    g["queue"] = [{"kind": "action", "action": "frog"}]
    assert [o["id"] for o in PG.pending_options(g)] == ["frog:pass"]
    assert PG.apply_action(g, 0, "frog:pass") is None


def test_water_drip_to_bonus():
    g = started(2)
    p = g["players"][0]
    p["drops"] = [12, 0]
    g["stage"] = "turn"
    g["queue"] = [{"kind": "action", "action": "water"}]
    assert PG.apply_action(g, 0, "water:0:bonus") is None
    assert p["drops"][0] == "bonus"
    # insect choice, placement, then bonus choice
    assert PG.apply_action(g, 0, "insect:bee") is None
    assert PG.apply_action(g, 0, "place:flying") is None
    assert PG.apply_action(g, 0, "bonus:set") is None
    assert p["cascade_bonuses"] == ["set"]


def test_lavender_pair_and_honey_pot():
    g = started(2)
    p = g["players"][0]
    g["stage"] = "turn"
    g["queue"] = [{"kind": "gain", "comp": PG.LV, "no_lantern": False},
                  {"kind": "gain", "comp": PG.LV, "no_lantern": False}]
    PG._advance(g)
    assert p["lavender_leaves"] == 2
    assert PG.pending_options(g)[0]["id"] == "lavender:flower"
    assert PG.apply_action(g, 0, "lavender:dragonfly") is None
    assert p["dragonflies"] == ["small"]
    g["current"] = 0
    g["stage"] = "turn"
    # Honey: 4 bees on buttercups fills the first pot.
    p["buttercups"] = [{"size": "large", "bees": 2},
                       {"size": "large", "bees": 2}]
    g["queue"] = [{"kind": "gain", "comp": PG.BEE, "no_lantern": True}]
    PG._advance(g)
    assert PG.apply_action(g, 0, "place:flying") is None
    assert PG.pending_options(g)[0]["id"].startswith("honey:")
    assert PG.apply_action(g, 0, "honey:leaves") is None
    assert p["honey"] == ["leaves"]


def test_magnolia_buds():
    g = started(2)
    p = g["players"][0]
    g["stage"] = "turn"
    g["queue"] = [{"kind": "gain", "comp": PG.M2, "no_lantern": False}]
    PG._advance(g)
    assert [m["level"] for m in p["magnolia"]] == [1]
    assert p["buds"] == [2, 2]
    g["current"] = 0
    g["stage"] = "turn"
    g["queue"] = [{"kind": "gain", "comp": PG.M1, "no_lantern": False}]
    PG._advance(g)  # only one bud level: auto-placed
    assert [m["level"] for m in p["magnolia"]] == [1, 2]
    assert p["buds"] == [2, 3]


def test_state_for_player_options_only_for_actor():
    g = started(3)
    actor = PG.state_for_player(g, 0)
    other = PG.state_for_player(g, 1)
    spectator = PG.state_for_player(g, 10 ** 9)
    assert actor["pending_options"]
    assert other["pending_options"] == []
    assert spectator["pending_options"] == []
    json.dumps(spectator)
    assert "🌿" in PG.render_text(g)


def test_full_games_first_options_and_npc():
    for n in (2, 3, 4):
        g = started(n, seed=n)
        play_first(g)
        assert all(p["tools"] == 15 for p in g["players"])
        assert g["scores"] and len(g["scores"]) == n
    for n in (2, 3, 4):
        for seed in range(3):
            g = started(n, seed=seed, npc=True)
            g["players"][0]["npc"] = True
            steps = PG.autoplay_npcs(g, rng=random.Random(seed))
            assert g["phase"] == "game_end", (n, seed, steps)
            assert all(0 < s["total"] < 200 for s in g["scores"])
