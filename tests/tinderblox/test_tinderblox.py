"""Tinderblox engine tests: deck, 3D setup geometry, deterministic
3D physics, keyframe replay, elimination, switch-hands jitter, NPC,
and generous timing bounds."""
import copy
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tinderblox as T  # noqa: E402


def started(players=2, seed=3, hard=False):
    g = T.new_game(1, 1, "Ada")
    for i in range(2, players + 1):
        g["players"].append(T.new_player(i, f"P{i}"))
    if hard:
        g["hard"] = True
    assert T.start_game(g, seed=seed) is None
    return g


def force_card(g, label, switch=False):
    for i, card in enumerate(T.DECK):
        if card["label"] == label and card["switch"] == switch:
            g["card"] = dict(copy.deepcopy(card), id=i)
            return g["card"]
    raise KeyError(label)


def yaw_of(quat):
    w, x, y, z = quat
    ax_x = 1 - 2 * (y * y + z * z)
    ax_z = 2 * (x * z - w * y)
    return math.degrees(math.atan2(-ax_z, ax_x))


def tower(nlogs, ncubes=0):
    """A manually stacked settled tower on the easy base."""
    g = started()
    bodies = list(g["bodies"])
    nid, y = 4, 0.42
    for i in range(nlogs):
        bodies.append({"id": nid, "kind": "log",
                       "pos": [0, y + 0.21, 0],
                       "quat": T.piece_quat(yaw=90 if i % 2 == 0 else 0)})
        nid += 1
        y += 0.42
    for i in range(ncubes):
        bodies.append({"id": nid,
                       "kind": "red" if i % 2 == 0 else "yellow",
                       "pos": [0.62 * (i % 3 - 1), y + 0.275,
                               0.62 * ((i // 3) % 2) - 0.31],
                       "quat": [1, 0, 0, 0]})
        nid += 1
    g["bodies"] = bodies
    g["next_body_id"] = nid
    return g


# ---------------------------------------------------------------- deck
def test_deck_composition_fits_supply():
    assert len(T.DECK) == 23
    sizes = [len(c["pieces"]) for c in T.DECK]
    assert sizes.count(1) == 12
    assert sizes.count(2) == 8
    assert sizes.count(3) == 3
    assert sum(1 for c in T.DECK if c["switch"]) == 4
    totals = T.deck_piece_totals()
    # 20 logs incl. 3 base logs, 10 red + 10 yellow cubes.
    assert totals == {"log": 17, "red": 10, "yellow": 10}
    for card in T.DECK:
        for piece in card["pieces"]:
            assert set(piece) == {"kind", "dx", "dy", "dz",
                                  "yaw", "pitch", "roll"}


def test_deck_arrangements_are_genuinely_3d():
    by_label = {}
    for card in T.DECK:
        by_label.setdefault(card["label"], card)
    crossed = by_label["2 logs crossed"]["pieces"]
    assert sorted(p["yaw"] for p in crossed) == [0.0, 90.0]
    side = by_label["red + yellow cube side by side"]["pieces"]
    assert sorted(p["dz"] for p in side) == [-0.30, 0.30]
    logs_side = by_label["2 logs side by side"]["pieces"]
    assert sorted(p["dz"] for p in logs_side) == [-0.30, 0.30]
    upright = by_label["1 log upright"]["pieces"]
    assert upright[0]["pitch"] == 90.0
    pyramid = by_label["3 cubes in a pyramid"]["pieces"]
    assert len({p["dy"] for p in pyramid}) == 2
    across = by_label["log across red and yellow cubes"]["pieces"]
    assert sorted(p["dx"] for p in across if p["kind"] != "log") \
        == [-0.85, 0.85]
    on_top = by_label["log + red cube on top"]["pieces"]
    assert on_top[1]["dy"] > on_top[0]["dy"]


def test_setup_easy_base_geometry():
    g = started()
    assert g["phase"] == "playing"
    assert len(g["bodies"]) == 3
    assert [b["pos"] for b in g["bodies"]] == [
        [0.0, 0.21, -0.55], [0.0, 0.21, 0.0], [0.0, 0.21, 0.55]]
    for body in g["bodies"]:
        assert body["kind"] == "log"
        assert body["base"] and body["ground_base"]
        assert body["home"] == body["pos"]
        assert abs(yaw_of(body["quat"])) < 0.01
    assert T.tower_top(g["bodies"]) == 0.42
    assert g["supply"] == {"log": 17, "red": 10, "yellow": 10}
    assert len(g["deck"]) == 22 and g["card"] is not None
    assert T.fallen_ids(g["bodies"]) == []


def test_setup_hard_base_geometry_and_centred_placement():
    easy, hard = started(), started(hard=True)
    ground = [b for b in hard["bodies"] if b.get("ground_base")]
    top_log = [b for b in hard["bodies"] if not b.get("ground_base")]
    assert [b["pos"] for b in ground] == [[0.0, 0.21, -0.55],
                                          [0.0, 0.21, 0.55]]
    assert len(top_log) == 1 and top_log[0]["base"]
    assert top_log[0]["pos"] == [0.0, 0.63, 0.0]
    assert abs(yaw_of(top_log[0]["quat"]) - 35.0) < 0.1
    assert T.tower_top(hard["bodies"]) > T.tower_top(easy["bodies"])
    assert T.fallen_ids(hard["bodies"]) == []
    # Centred first placement survives on the hard side too.
    force_card(hard, "1 log")
    events = []
    assert T.place(hard, 0, 0, 0, 0, events) is None
    assert hard["last_replay"]["fallen"] == []
    assert not hard["players"][0]["out"]


def test_start_requires_two_players():
    g = T.new_game(1, 1, "Ada")
    assert T.start_game(g, seed=1)
    g["players"].append(T.new_player(2, "Bob"))
    assert T.start_game(g, seed=1) is None
    assert T.start_game(g, seed=1)  # already started


def test_fallen_ids_rules():
    base = {"id": 1, "kind": "log", "pos": [0, 0.21, -0.55],
            "quat": [1, 0, 0, 0], "base": True, "ground_base": True,
            "home": [0, 0.21, -0.55]}
    assert T.fallen_ids([base]) == []
    shoved = dict(base, pos=[1.0, 0.21, -0.55])
    assert T.fallen_ids([shoved]) == [1]          # >0.9 from home
    tipped = dict(base, quat=T.piece_quat(pitch=90.0),
                  pos=[0, 1.2, -0.55])
    assert T.fallen_ids([tipped]) == [1]          # up-axis y < 0.5
    outside = {"id": 2, "kind": "red", "pos": [0, 1.0, 3.3],
               "quat": [1, 0, 0, 0]}
    assert T.fallen_ids([outside]) == [2]         # centre off card
    on_card = {"id": 3, "kind": "red", "pos": [2.0, 0.275, 2.0],
               "quat": [1, 0, 0, 0]}
    assert T.fallen_ids([on_card]) == [3]         # touching the card
    on_log = {"id": 4, "kind": "red", "pos": [0, 0.695, 0],
              "quat": [1, 0, 0, 0]}
    assert T.fallen_ids([on_log]) == []


# ------------------------------------------------------------- physics
def test_centred_log_across_base_settles_and_survives():
    g = started()
    force_card(g, "1 log")
    events = []
    assert T.place(g, 0, 0, 0, 90, events) is None
    assert g["last_replay"]["fallen"] == []
    assert len(g["bodies"]) == 4
    placed = g["bodies"][-1]
    assert abs(placed["pos"][0]) < 0.2
    assert abs(placed["pos"][2]) < 0.2
    assert abs(placed["pos"][1] - 0.63) < 0.05   # resting on base logs
    assert abs(abs(yaw_of(placed["quat"])) - 90.0) < 2.0
    assert g["current_index"] == 1


def test_cube_on_log_settles():
    g = started()
    force_card(g, "log + red cube on top")
    events = []
    assert T.place(g, 0, 0, 0, 0, events) is None
    assert g["last_replay"]["fallen"] == []
    log, cube = g["bodies"][-2], g["bodies"][-1]
    assert cube["kind"] == "red"
    assert cube["pos"][1] > log["pos"][1] + 0.4
    assert abs(cube["pos"][0]) < 0.2 and abs(cube["pos"][2]) < 0.2
    # A single cube centred on the middle base log also settles.
    g = started()
    force_card(g, "1 red cube")
    assert T.place(g, 0, 0, 0, 0, []) is None
    assert g["last_replay"]["fallen"] == []
    assert abs(g["bodies"][-1]["pos"][1] - 0.695) < 0.05


def test_off_edge_placement_falls_and_eliminates():
    g = started()
    force_card(g, "1 log")
    events = []
    assert T.place(g, 0, 2.8, 0, 0, events) is None
    assert g["last_replay"]["fallen"]
    assert g["players"][0]["out"]
    # 2-player game: the other player wins immediately.
    assert g["phase"] == "game_end"
    assert g["winners"] == [1]
    # Fallen log returned to supply.
    assert g["supply"]["log"] == 17
    # Final replay frame is trimmed to the survivors.
    replay = g["last_replay"]
    assert replay["survivor_ids"] == [b["id"] for b in g["bodies"]]
    assert len(replay["frames"][-1][1]) == len(g["bodies"])


def test_existing_piece_knocked_off_in_3d_eliminates_placer():
    g = started()
    force_card(g, "1 red cube")
    # An existing log cantilevered past the base logs' ends;
    # dropping a cube on its overhang tips it off the fire.
    g["bodies"].append({"id": 90, "kind": "log",
                        "pos": [1.3, 0.63, 0.0], "quat": [1, 0, 0, 0]})
    g["next_body_id"] = 91
    events = []
    assert T.place(g, 0, 2.2, 0, 0, events) is None
    assert 90 in g["last_replay"]["fallen"]
    assert g["players"][0]["out"]
    assert g["winners"] == [1]


def test_determinism_same_placement_identical_replay():
    results = []
    for _ in range(2):
        g = started(seed=9)
        force_card(g, "2 logs crossed")
        events = []
        assert T.place(g, 0, 0.3, -0.2, 25, events) is None
        results.append((copy.deepcopy(g["bodies"]),
                        copy.deepcopy(g["last_replay"]), events))
    assert results[0] == results[1]


def test_replay_keyframes_end_at_exact_settled_state():
    g = started()
    force_card(g, "log + red and yellow cubes on top")
    events = []
    assert T.place(g, 0, 0.2, -0.1, 15, events) is None
    replay = g["last_replay"]
    assert replay["id"] == 1
    assert set(replay) == {"id", "seat", "turn", "card", "bodies",
                           "survivor_ids", "frames", "fallen",
                           "jitter", "x", "z", "yaw"}
    assert replay["bodies"] == [{"id": b["id"], "kind": b["kind"]}
                                 for b in g["bodies"]]
    assert len(replay["frames"]) >= 2
    times = [f[0] for f in replay["frames"]]
    assert times == sorted(times)
    assert all(b - a <= 0.09 for a, b in zip(times, times[1:]))
    # Final frame = authoritative settled survivors, exactly.
    final = replay["frames"][-1][1]
    assert replay["survivor_ids"] == [b["id"] for b in g["bodies"]]
    for entry, body in zip(final, g["bodies"]):
        assert entry == body["pos"] + body["quat"]
    # Replay history keeps it for pollers who missed the turn.
    assert g["replay_history"][-1]["id"] == 1


def test_multi_piece_arrangements_drop_together():
    g = started()
    force_card(g, "3 cubes in a pyramid")
    events = []
    assert T.place(g, 0, 0, 0, 0, events) is None
    assert g["last_replay"]["fallen"] == []
    kinds = [b["kind"] for b in g["bodies"][3:]]
    assert sorted(kinds) == ["red", "red", "yellow"]
    assert g["supply"]["red"] == 8 and g["supply"]["yellow"] == 9
    # Crossed logs land crossed (one along x, one along z).
    g = started()
    force_card(g, "2 logs crossed")
    assert T.place(g, 0, 0, 0, 0, []) is None
    assert g["last_replay"]["fallen"] == []
    yaws = sorted(abs(yaw_of(b["quat"])) for b in g["bodies"][3:])
    assert yaws[0] < 2.0 and abs(yaws[1] - 90.0) < 2.0


def test_switch_hands_jitter_applied_and_deterministic():
    jitters = []
    for _ in range(2):
        g = started(seed=5)
        card = force_card(g, "1 log", switch=True)
        assert card["switch"]
        events = []
        assert T.place(g, 0, 0, 0, 0, events) is None
        jitter = g["last_replay"]["jitter"]
        jitters.append(jitter)
        assert set(jitter) == {"dx", "dz", "dyaw"}
        assert abs(jitter["dx"]) <= 0.22
        assert abs(jitter["dz"]) <= 0.22
        assert abs(jitter["dyaw"]) <= 7.0
        assert g["last_replay"]["x"] == round(jitter["dx"], 3)
        assert g["last_replay"]["z"] == round(jitter["dz"], 3)
        assert g["last_replay"]["yaw"] == round(jitter["dyaw"], 2)
        assert any("shake" in e.lower() for e in events)
    assert jitters[0] == jitters[1]
    assert jitters[0] and (jitters[0]["dx"] or jitters[0]["dz"]
                           or jitters[0]["dyaw"])


def test_validation_errors_do_not_mutate():
    g = started()
    force_card(g, "1 log")
    before = copy.deepcopy(g)
    events = []
    assert T.place(g, 1, 0, 0, 0, events)           # wrong turn
    assert T.place(g, 0, 99, 0, 0, events)          # x out of range
    assert T.place(g, 0, 0, -99, 0, events)         # z out of range
    assert T.place(g, 0, 0, 0, 91, events)          # yaw out of range
    assert T.place(g, 0, 0, 0, -91, events)
    assert T.place(g, 0, float("nan"), 0, 0, events)
    assert T.place(g, 0, 0, float("nan"), 0, events)
    assert T.place(g, 0, 0, 0, float("nan"), events)
    assert T.place(g, 0, float("inf"), 0, 0, events)
    assert T.place(g, 0, 0, float("-inf"), 0, events)
    assert T.place(g, 0, 0, 0, float("inf"), events)
    assert T.place(g, 9, 0, 0, 0, events)           # no such seat
    assert T.place(g, "0", 0, 0, 0, events)         # seat not an int
    assert g == before
    assert events == []
    # Supply shortage also leaves the state untouched.
    g["supply"]["log"] = 0
    before = copy.deepcopy(g)
    assert T.place(g, 0, 0, 0, 0, events)
    assert g == before


def test_deck_out_joint_win():
    g = started(players=3)
    g["deck"] = []
    force_card(g, "1 log")
    events = []
    assert T.place(g, 0, 0, 0, 90, events) is None
    assert g["phase"] == "game_end"
    assert sorted(g["winners"]) == [0, 1, 2]


def test_eliminated_player_skipped():
    g = started(players=3)
    force_card(g, "1 log")
    events = []
    assert T.place(g, 0, 2.8, 0, 0, events) is None  # Ada out
    assert g["players"][0]["out"]
    assert g["phase"] == "playing"
    assert g["current_index"] == 1
    # And the turn skips over an eliminated seat.
    g = started(players=3)
    g["players"][1]["out"] = True
    force_card(g, "1 log")
    assert T.place(g, 0, 0, 0, 90, []) is None
    assert g["current_index"] == 2


# ----------------------------------------------------------------- NPC
def test_npc_choose_returns_in_range_placement():
    g = tower(6)
    force_card(g, "2 logs crossed")
    x, z, yaw = T.npc_choose(g, 0)
    assert T.X_RANGE[0] <= x <= T.X_RANGE[1]
    assert T.Z_RANGE[0] <= z <= T.Z_RANGE[1]
    assert T.YAW_RANGE[0] <= yaw <= T.YAW_RANGE[1]


def test_npc_vs_npc_full_game_completes_bounded():
    g = T.new_game(1, 1, "NPC1")
    g["players"][0]["npc"] = True
    g["players"].append({**T.new_player(2, "NPC2"), "npc": True})
    assert T.start_game(g, seed=3) is None
    events = []
    start = time.time()
    T.autoplay_npcs(g, events)
    elapsed = time.time() - start
    assert g["phase"] == "game_end"
    assert g["winners"]
    assert g["replay_history"]  # NPC turns produced replays too
    assert all(r["frames"] for r in g["replay_history"])
    assert len(g["replay_history"]) <= 6
    # Generous bound: measured ~2-3s on this VM.
    assert elapsed < 30.0


def test_late_tower_placement_simulation_is_fast():
    # ~20-piece tower: placement sim must stay well under a couple
    # of seconds in pure Python (measured ~0.05s settled, ~0.2s
    # for a collapse on this VM; bound is deliberately generous).
    g = tower(12, ncubes=5)
    assert len(g["bodies"]) == 20
    force_card(g, "2 logs crossed")
    start = time.time()
    assert T.place(g, 0, 0, 0, 0, []) is None
    assert time.time() - start < 5.0
    # NPC candidate scan on the same tower is bounded too
    # (measured ~0.5-1.2s).
    g = tower(12, ncubes=5)
    force_card(g, "1 log")
    start = time.time()
    T.npc_choose(g, 0)
    assert time.time() - start < 10.0
