"""Biomos engine tests (FB-0313 / FB-0322)."""
import copy
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import biomos as B


def make_game(n=2, seed=7, npcs=False):
    rng = random.Random(seed)
    g = B.new_game(-100, 1, "Alice")
    for i in range(2, n + 1):
        g["players"].append(B.new_player(i, f"P{i}"))
    if npcs:
        for p in g["players"]:
            p["npc"] = True
    assert B.start_game(g, rng=rng) is None
    return g, rng


def test_card_data():
    assert len(B.CARDS) == 40
    basic = [c for c in B.CARDS.values() if c["kind"] == "basic"]
    giant = [c for c in B.CARDS.values() if c["kind"] == "giant"]
    assert len(basic) == 30 and len(giant) == 10
    assert sorted(c["points"] for c in basic) == (
        [3] * 10 + [5] * 10 + [7] * 10)
    assert all(c["points"] == 10 for c in giant)
    # Every pattern is a palindrome (ring direction is irrelevant).
    for c in B.CARDS.values():
        assert c["pattern"] == c["pattern"][::-1]
    # Spot-check transcriptions from the BGA sheets.
    assert B.CARDS[1]["pattern"] == ["glacier", "glacier"]
    assert B.CARDS[11]["pattern"] == ["forest", "mountain",
                                      "mountain", "forest"]
    assert B.CARDS[30]["pattern"] == ["ocean", "mountain",
                                      "mountain", "ocean"]
    assert B.CARDS[105]["pattern"] == ["desert"] * 4
    assert B.CARDS[110]["pattern"] == ["mountain", "mountain",
                                       "joker", "joker",
                                       "mountain", "mountain"]


def test_setup():
    g, _ = make_game(4)
    assert g["phase"] == "play" and g["step"] == "select"
    assert len(g["pool"]) == 5
    assert len(g["pouch"]) == 55
    assert len(g["basic_market"]) == 4 and len(g["basic_deck"]) == 26
    assert len(g["giant_market"]) == 4 and g["giant_unseen"] == 6
    assert sorted(p["planet"] for p in g["players"]) == sorted(B.PLANETS)
    tokens = g["pool"] + g["pouch"]
    for t in B.TERRAINS:
        assert tokens.count(t) == 12
    # Player count limits.
    g1 = B.new_game(1, 1, "Solo")
    assert B.start_game(g1) is not None
    g5, _ = make_game(4)
    g5["players"].append(B.new_player(9, "Extra"))
    g5["phase"] = "lobby"
    assert B.start_game(g5) is not None


def test_take_place_and_turn_order():
    g, rng = make_game(2)
    idx = g["current"]
    other = 1 - idx
    assert B.apply_action(g, other, "take0", rng=rng) == "not your turn"
    tok = g["pool"][0]
    assert B.apply_action(g, idx, "take0", rng=rng) is None
    assert g["step"] == "place" and g["selected"] == tok
    # Cancel returns the token to the pool.
    assert B.apply_action(g, idx, "cancel", rng=rng) is None
    assert tok in g["pool"] and g["step"] == "select"
    tok = g["pool"][0]
    assert B.apply_action(g, idx, "take0", rng=rng) is None
    assert B.apply_action(g, idx, "track0", rng=rng) is None
    # No event possible with one token, no biome: turn passes.
    assert g["current"] == other and g["step"] == "select"
    assert g["players"][idx]["track"] == [tok]


def test_sliding_track_keeps_order():
    g, rng = make_game(2)
    p = g["players"][g["current"]]
    p["track"] = ["ocean", "forest"]
    g["pool"] = ["desert"]
    assert B.apply_action(g, g["current"], "take0", rng=rng) is None
    assert B.apply_action(g, g["current"], "track1", rng=rng) is None
    assert p["track"] == ["ocean", "desert", "forest"]


def test_pattern_match_wrap_and_joker():
    p = B.new_player(1, "A")
    p["fixed"] = ["forest", None]
    p["track"] = ["mountain", "mountain"]
    # F M M ... wrap through the empty fixed space: no match yet.
    assert not B.pattern_matches(p, B.CARDS[11]["pattern"])
    p["fixed"] = ["forest", "forest"]
    # Ring F F M M: F-M-M-F wraps around the end.
    assert B.pattern_matches(p, B.CARDS[11]["pattern"])
    # Joker matches anything.
    p2 = B.new_player(2, "B")
    p2["track"] = ["glacier", "desert", "glacier"]
    assert B.pattern_matches(p2, B.CARDS[6]["pattern"])  # G * G
    assert not B.pattern_matches(p2, B.CARDS[7]["pattern"])  # D * D


def test_claim_biome_replaces_basic_not_giant():
    g, rng = make_game(2)
    idx = g["current"]
    p = g["players"][idx]
    p["track"] = ["glacier", "glacier"]
    g["basic_market"] = [1, 2, 3, 4]
    g["giant_market"] = [105, None, None, None]
    deck_before = len(g["basic_deck"])
    g["step"] = "biome"
    assert ("basic", 0, 1) in B.claimable(g, idx)
    assert B.apply_action(g, idx, "claim_basic0", rng=rng) is None
    assert p["biomes"] == [1]
    assert g["basic_market"][0] not in (None, 1)
    assert len(g["basic_deck"]) == deck_before - 1
    assert g["current"] != idx  # turn ended
    # Giant claim leaves the slot empty.
    g["current"] = idx
    g["step"] = "biome"
    p["track"] = ["desert"] * 4
    assert B.apply_action(g, idx, "claim_giant0", rng=rng) is None
    assert g["giant_market"][0] is None
    assert 105 in p["biomes"]


def test_moon_formation_and_move():
    g, rng = make_game(2)
    idx = g["current"]
    p = g["players"][idx]
    p["track"] = ["ocean", "forest", "desert"]
    g["pool"] = ["forest"]
    assert B.apply_action(g, idx, "take0", rng=rng) is None
    assert B.apply_action(g, idx, "moon", rng=rng) is None
    assert p["moon"] == "forest" and g["step"] == "moonmove"
    # Move the ocean (ring index 2) into a fixed space.
    assert B.apply_action(g, idx, "pick2", rng=rng) is None
    assert B.apply_action(g, idx, "tofixed0", rng=rng) is None
    assert p["fixed"][0] == "ocean"
    assert p["track"] == ["forest", "desert"]
    # Moon bonus: 3 per matching ring token.
    assert B.score_breakdown(g, idx)["moon"] == 3


def test_planetary_events():
    g, rng = make_game(2)
    idx = g["current"]
    p = g["players"][idx]
    # Irrigate: desert next to ocean -> forest (pouch swap).
    p["track"] = ["ocean", "desert"]
    g["pouch"] = ["forest", "glacier"]
    assert B.event_targets(g, idx, 1) == [3]  # ring: fixed,fixed,O,D
    g["step"] = "event"
    assert B.apply_action(g, idx, "event1", rng=rng) is None
    assert B.apply_action(g, idx, "target3", rng=rng) is None
    assert p["track"] == ["ocean", "forest"]
    assert sorted(g["pouch"]) == ["desert", "glacier"]
    # Event impossible when the pouch lacks the replacement.
    p["track"] = ["ocean", "desert"]
    g["pouch"] = ["glacier"]
    g["current"] = idx
    assert B.event_targets(g, idx, 1) == []
    # Expand desert onto an adjacent token.
    p["track"] = ["desert", "mountain"]
    g["pouch"] = ["desert"]
    assert B.event_targets(g, idx, 3) == [3]
    # Freeze ocean next to mountain; break glacier is random.
    p["track"] = ["mountain", "ocean", "glacier"]
    g["pouch"] = ["glacier", "forest"]
    assert B.event_targets(g, idx, 2) == [3]
    assert B.event_targets(g, idx, 4) == [4]
    g["step"] = "event"
    assert B.apply_action(g, idx, "event4", rng=rng) is None
    assert B.apply_action(g, idx, "target4", rng=rng) is None
    assert p["track"][2] in ("glacier", "forest")
    assert len(g["pouch"]) == 2  # old glacier went back


def test_pool_refill():
    g, rng = make_game(2)
    g["pool"] = ["ocean"]
    idx = g["current"]
    assert B.apply_action(g, idx, "take0", rng=rng) is None
    assert B.apply_action(g, idx, "track0", rng=rng) is None
    assert len(g["pool"]) == 5  # new round drawn from the pouch


def test_scoring_and_tiebreak():
    g, _ = make_game(2)
    p = g["players"][0]
    p["planet"] = "forest"
    p["fixed"] = ["forest", "ocean"]
    p["track"] = ["forest", "desert", "forest"]
    p["moon"] = "forest"
    p["biomes"] = [3, 105]  # 3 + 10
    bd = B.score_breakdown(g, 0)
    assert bd["biomes"] == 13
    assert bd["moon"] == 9       # 3 forests x 3
    assert bd["planet"] == 6     # forest planet: 2 per forest
    assert bd["total"] == 28
    assert bd["types"] == 3
    q = g["players"][1]
    q["planet"] = "desert"
    q["track"] = ["desert", "forest"]
    bd2 = B.score_breakdown(g, 1)
    assert bd2["planet"] == 2    # 1 forest + 1 desert (planet type)


def test_full_npc_games():
    for n in (2, 3, 4):
        for seed in range(3):
            g, rng = make_game(n, seed=seed * 10 + n, npcs=True)
            frames = []
            B.autoplay_npcs(g, rng=rng,
                            on_step=lambda gg: frames.append(
                                copy.deepcopy(gg["step"])))
            assert g["phase"] == "game_end", (n, seed)
            assert len(frames) > 2
            for p in g["players"]:
                assert B.board_full(p)
            totals = B.scores(g)
            assert max(totals) >= 30
            assert g["winners"]
            # Token conservation: boards + pool + pouch = 60.
            on_boards = sum(15 for _ in g["players"])
            assert on_boards + len(g["pool"]) + len(g["pouch"]) == 60


def test_state_for_player_hides_pouch():
    g, _ = make_game(3)
    view = B.state_for_player(g, 0)
    assert "pouch" not in view and "basic_deck" not in view
    assert sum(view["pouch_counts"].values()) == len(g["pouch"])
    assert view["basic_deck_left"] == 26
    assert view["pending_options"]
    assert B.render_text(g)
    lobby = B.new_game(1, 1, "A")
    assert "lobby" in B.render_text(lobby)
