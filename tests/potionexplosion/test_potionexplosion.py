"""Potion Explosion engine tests (FB-0309)."""
import random
from collections import Counter

import potionexplosion as pe

R, B, K, Y = pe.COLOURS


def make_game(n=2, seed=1, npc=False):
    rng = random.Random(seed)
    g = pe.new_game(42, 100, "Alice")
    for i in range(1, n):
        g["players"].append(pe.new_player(100 + i, f"P{i}"))
    if npc:
        for p in g["players"]:
            p["npc"] = True
    assert pe.start_game(g, rng=rng) is None
    return g, rng


def play_game(g, idx=0):
    """Skip the draft: give everyone two potions, start play."""
    g["phase"] = "play"
    for p in g["players"]:
        for burner in range(2):
            if p["brewing"][burner] is None:
                p["brewing"][burner] = {
                    "uid": g["draft_row"].pop(), "filled": []}
    pe._begin_turn(g, idx)
    return g


def tile_uid(type_key, recipe_index=0, copy=0):
    ti = pe.TYPE_KEYS.index(type_key)
    return copy * 32 + ti * 4 + recipe_index


# ------------------------------------------------------------ deck

def test_tile_catalogue():
    assert len(pe.TILES) == 32
    assert Counter(t["type"] for t in pe.TILES.values()) == {
        key: 4 for key in pe.TYPE_KEYS}
    for tid, tile in pe.TILES.items():
        assert sum(tile["recipe"].values()) == tile["holes"]
        assert len(tile["hole_pos"]) == tile["holes"]
        assert Counter(h[0] for h in tile["hole_pos"]) == \
            Counter(tile["recipe"])
        assert tile["cell"] == [tid % 16, tid // 16]
        assert tile["completed_cell"] == [tid % 16, tid // 16 + 4]


def test_sprite_recipes():
    # Read off potions.webp; two differ from a common listing.
    abyssal = [pe.TILES[i] for i in range(0, 4)]
    assert [(t["vp"], t["recipe"]) for t in abyssal] == [
        (4, {R: 2, B: 2}), (6, {B: 2, K: 1, Y: 2}),
        (8, {R: 4, Y: 2}), (10, {B: 2, K: 4, Y: 1})]
    sands = [pe.TILES[i] for i in range(20, 24)]
    assert sands[1]["vp"] == 4
    assert sands[1]["recipe"] == {R: 1, B: 2, Y: 2}


def test_setup_deck_and_dispenser():
    for n in (2, 3, 4):
        g, _ = make_game(n, seed=n)
        assert len(g["types"]) == 6
        tiles = g["deck"] + g["draft_row"]
        assert len(tiles) == 48
        # Two copies of each of the 24 chosen tiles.
        assert Counter(t % 32 for t in tiles) == {
            tid: 2 for tid in {t % 32 for t in tiles}}
        assert {pe.tile_of(t)["type"] for t in tiles} == \
            set(g["types"])
        assert len(g["draft_row"]) == 5
        assert [len(t) for t in g["tracks"]] == [9] * 5
        assert pe.marble_total(g) == 80
        assert Counter(c for track in g["tracks"] for c in track) \
            + Counter(g["tank"]) == {c: 20 for c in pe.COLOURS}
        assert g["skill_supply"] == n + 2


def test_snake_draft():
    g, rng = make_game(3, seed=7)
    order = []
    while g["phase"] == "draft":
        order.append(g["current"])
        uid = g["draft_row"][0]
        assert pe.apply_action(g, g["current"],
                               f"draft_{uid}", rng=rng) is None
    starter = g["starter"]
    forward = [(starter + i) % 3 for i in range(3)]
    assert order == forward + forward[::-1]
    assert g["phase"] == "play" and g["current"] == starter
    for p in g["players"]:
        assert all(b is not None for b in p["brewing"])


# -------------------------------------------------------- explosions

def test_explosion_single_pair():
    track = [R, B, Y, B, K]
    taken, exploded = pe.explode(track, 2)
    assert taken == [Y] and exploded == [B, B]
    assert track == [R, K]


def test_explosion_connected_groups():
    track = [B, B, R, Y, B, B, B, K]
    taken, exploded = pe.explode(track, 3)
    assert taken == [Y]
    # Below the gap sits R, above it B: no match, no explosion.
    assert exploded == []


def test_explosion_groups_both_sides():
    track = [K, B, B, Y, B, B, B, R]
    taken, exploded = pe.explode(track, 3)
    assert exploded == [B, B, B, B, B]
    assert track == [K, R]


def test_explosion_chain():
    # Pick Y: B/B explode, then R/R collide and explode, then
    # K/K collide and explode.
    track = [K, R, B, Y, B, R, K, Y]
    taken, exploded = pe.explode(track, 3)
    assert taken == [Y]
    assert exploded == [B, B, R, R, K, K]
    assert track == [Y]


def test_explosion_no_match_and_edges():
    track = [R, B, K, Y]
    taken, exploded = pe.explode(track, 0)
    assert (taken, exploded, track) == ([R], [], [B, K, Y])
    track = [R, B, K, Y]
    taken, exploded = pe.explode(track, 3)
    assert (taken, exploded, track) == ([Y], [], [R, B, K])


def test_pick_refills_track_and_reserve_not_takeable():
    g, rng = make_game(2, seed=3)
    play_game(g)
    g["tracks"][0] = [R] * 9
    opts = {o["id"] for o in pe.pending_options(g)}
    assert "marble_0_7" in opts and "marble_0_8" not in opts
    assert pe.apply_action(g, 0, "marble_0_8", rng=rng)
    assert pe.apply_action(g, 0, "marble_0_0", rng=rng) is None
    assert len(g["tracks"][0]) == 9  # refilled from the tank
    assert pe.marble_total(g) == 80


# -------------------------------------------------------- allocation

def test_allocation_must_fill_holes_then_pool_then_tank():
    g, rng = make_game(2, seed=4)
    play_game(g)
    p = g["players"][0]
    p["brewing"] = [{"uid": tile_uid("wisdom", 0), "filled": []},
                    None]  # needs 2R 2Y
    p["pool"] = [B, B]
    g["step"] = "allocate"
    g["hand"] = [R, B, K]
    opts = {o["id"] for o in pe.pending_options(g)}
    assert "alloc_red_0" in opts and "alloc_red_pool" not in opts
    assert "alloc_blue_pool" in opts and "alloc_black_pool" in opts
    assert pe.apply_action(g, 0, "alloc_red_pool", rng=rng)
    assert pe.apply_action(g, 0, "alloc_red_0", rng=rng) is None
    assert pe.apply_action(g, 0, "alloc_blue_pool", rng=rng) is None
    assert p["pool"] == [B, B, B]
    # Pool full: black can only return to the tank.
    opts = {o["id"] for o in pe.pending_options(g)}
    assert opts == {"alloc_black_tank"}
    tank_before = len(g["tank"])
    assert pe.apply_action(g, 0, "alloc_black_tank", rng=rng) is None
    assert len(g["tank"]) == tank_before + 1


def test_completion_flips_and_draws_replacement_at_end():
    g, rng = make_game(2, seed=5)
    play_game(g)
    p = g["players"][0]
    uid = tile_uid("prismatic", 0)  # 3 VP, 2R 1B 1Y
    p["brewing"] = [{"uid": uid, "filled": [R, R, B]},
                    {"uid": tile_uid("sands", 0), "filled": []}]
    g["step"] = "allocate"
    g["after_alloc"] = "end"
    g["hand"] = [Y]
    deck_before = len(g["deck"])
    assert pe.apply_action(g, 0, "alloc_yellow_0", rng=rng) is None
    assert p["completed"] == [{"uid": uid, "used": False}]
    # The fresh potion may be drunk before the turn ends.
    assert g["step"] == "finish"
    assert pe.apply_action(g, 0, "endturn", rng=rng) is None
    assert p["brewing"][0] is not None  # replacement drawn
    assert p["brewing"][0]["filled"] == []
    assert len(g["deck"]) == deck_before - 1
    assert g["current"] == 1 and g["step"] == "pick"


def test_little_help_once_no_explosion():
    g, rng = make_game(2, seed=6)
    play_game(g)
    g["tracks"][0] = [B, Y, B, R, R, R, R, R, R]
    assert pe.apply_action(g, 0, "help", rng=rng) is None
    assert g["step"] == "help"
    assert pe.apply_action(g, 0, "marble_0_1", rng=rng) is None
    assert g["hand"] == [Y]  # no explosion from help
    assert g["players"][0]["helps"] == 1
    # Allocate it away, back to pick; help is spent.
    g["players"][0]["brewing"] = [None, None]
    g["players"][0]["pool"] = [B, B, B]
    assert pe.apply_action(g, 0, "alloc_yellow_tank",
                           rng=rng) is None
    assert g["step"] == "pick"
    assert pe.apply_action(g, 0, "help", rng=rng)
    assert pe.score(g, 0) == -2


# ------------------------------------------------------------ powers

def drink_setup(type_key, seed=8):
    g, rng = make_game(2, seed=seed)
    play_game(g)
    uid = tile_uid(type_key, 0)
    g["players"][0]["completed"] = [{"uid": uid, "used": False}]
    return g, rng, uid


def test_power_abyssal():
    g, rng, uid = drink_setup("abyssal")
    g["tracks"] = [[R] + [K] * 8, [R] + [K] * 8, [B] + [K] * 8,
                   [Y] + [K] * 8, [K] * 9]
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    assert g["step"] == "power"
    assert pe.apply_action(g, 0, "abyssal_0", rng=rng) is None
    # Same colour again / same track again are not offered.
    opts = {o["id"] for o in pe.pending_options(g)}
    assert "abyssal_0" not in opts and "abyssal_1" not in opts
    assert pe.apply_action(g, 0, "abyssal_2", rng=rng) is None
    assert pe.apply_action(g, 0, "power_confirm", rng=rng) is None
    assert sorted(g["hand"]) == [B, R]
    assert g["step"] == "allocate"
    assert pe.marble_total(g) == 80


def test_power_balm():
    g, rng, uid = drink_setup("balm")
    g["tracks"][0] = [R, B, B, B, K, Y, R, K, Y]
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    assert pe.apply_action(g, 0, "balm_0_1", rng=rng) is None
    assert g["hand"] == [B, B, B]
    assert pe.marble_total(g) == 80


def test_power_elixir():
    g, rng, uid = drink_setup("elixir")
    g["players"][1]["pool"] = [R, Y]
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    assert pe.apply_action(g, 0, "steal_1", rng=rng) is None
    assert sorted(g["hand"]) == [R, Y]
    assert g["players"][1]["pool"] == []


def test_power_filter():
    g, rng, uid = drink_setup("filter")
    g["tracks"][0] = [R, B, R, R, K, R, Y, R, R]  # 6 red
    g["tank"] = [B] * 35  # refills cannot redraw red
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    assert pe.apply_action(g, 0, "filter_0_red", rng=rng) is None
    assert g["tracks"][0].count(R) == 1  # up to 5 discarded
    assert g["tank"].count(R) == 5
    assert g["step"] == "pick"  # no marbles gained


def test_power_magnetical():
    g, rng, uid = drink_setup("magnetical")
    g["tracks"][0] = [R, R, B, K, Y, R, B, K, Y]
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    opts = {o["id"] for o in pe.pending_options(g)}
    assert "magnet_0_0" not in opts  # same colour pair
    assert "magnet_0_1" in opts
    assert pe.apply_action(g, 0, "magnet_0_1", rng=rng) is None
    assert g["hand"] == [R, B]


def test_power_prismatic():
    g, rng, uid = drink_setup("prismatic")
    p = g["players"][0]
    p["brewing"] = [{"uid": tile_uid("wisdom", 0), "filled": [R]},
                    None]  # needs 2R 2Y, one red placed
    p["pool"] = [B, K, Y]
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    # Any pool marble on any hole, regardless of colour.
    assert pe.apply_action(g, 0, "prism_blue_0", rng=rng) is None
    assert pe.apply_action(g, 0, "prism_black_0", rng=rng) is None
    assert p["pool"] == [Y]
    assert pe.apply_action(g, 0, "power_confirm", rng=rng) is None
    assert g["step"] == "pick"


def test_power_wisdom():
    g, rng, uid = drink_setup("wisdom")
    g["tracks"][2] = [B, Y, B, R, R, R, R, R, R]
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    assert pe.apply_action(g, 0, "marble_2_1", rng=rng) is None
    assert g["hand"] == [Y]  # no explosion


def test_power_sands():
    g, rng, uid = drink_setup("sands")
    other = tile_uid("wisdom", 0)
    g["players"][0]["completed"].append(
        {"uid": other, "used": True})
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    opts = {o["id"] for o in pe.pending_options(g)}
    assert opts == {f"reactivate_{other}"}  # not itself
    assert pe.apply_action(g, 0, f"reactivate_{other}",
                           rng=rng) is None
    entry = next(c for c in g["players"][0]["completed"]
                 if c["uid"] == other)
    assert entry["used"] is False
    assert g["step"] == "pick"


def test_power_fizzles_without_targets():
    g, rng, uid = drink_setup("elixir")
    g["players"][1]["pool"] = []
    assert pe.apply_action(g, 0, f"drink_{uid}", rng=rng) is None
    assert g["step"] == "pick"  # wasted, but no soft-lock
    assert g["players"][0]["completed"][0]["used"] is True


# ---------------------------------------------- skills and game end

def test_skill_tokens_and_final_round():
    g, rng = make_game(2, seed=9)
    play_game(g)
    g["starter"] = 0
    g["skill_supply"] = 1
    p = g["players"][0]
    # Two Abyssal completed; completing a third earns the last
    # skill token and triggers the final round.
    p["completed"] = [{"uid": tile_uid("abyssal", 0), "used": True},
                      {"uid": tile_uid("abyssal", 1), "used": True}]
    p["brewing"] = [{"uid": tile_uid("abyssal", 2),
                     "filled": [R, R, R, R, Y]}, None]
    g["step"] = "allocate"
    g["after_alloc"] = "end"
    g["hand"] = [Y]
    assert pe.apply_action(g, 0, "alloc_yellow_0", rng=rng) is None
    assert p["skills"] == 1 and g["skill_supply"] == 0
    assert g["final_round"] is True
    # Player 1 still gets a turn, then the game ends before the
    # starter plays again.
    assert pe.apply_action(g, 0, "endturn", rng=rng) is None
    assert g["current"] == 1 and g["phase"] == "play"
    g["tracks"][0] = [R] * 9
    g["players"][1]["brewing"] = [None, None]
    g["players"][1]["pool"] = [B, B, B]
    assert pe.apply_action(g, 1, "marble_0_0", rng=rng) is None
    assert pe.apply_action(g, 1, "alloc_red_tank", rng=rng) is None
    assert g["phase"] == "game_end"
    assert g["winners"] == ["Alice"]


def test_skill_five_different_types():
    g, rng = make_game(2, seed=10)
    play_game(g)
    p = g["players"][0]
    p["completed"] = [
        {"uid": tile_uid(key, 0), "used": True}
        for key in ("abyssal", "balm", "elixir", "filter")]
    p["brewing"] = [{"uid": tile_uid("wisdom", 0),
                     "filled": [R, R, Y]}, None]
    g["step"] = "allocate"
    g["after_alloc"] = "end"
    g["hand"] = [Y]
    supply = g["skill_supply"]
    assert pe.apply_action(g, 0, "alloc_yellow_0", rng=rng) is None
    assert p["skills"] == 1 and g["skill_supply"] == supply - 1
    # Each achievement only once.
    assert p["ach_diff"] is True and p["ach_same"] is False


def test_scoring():
    g, _ = make_game(2, seed=11)
    play_game(g)
    p = g["players"][0]
    p["completed"] = [{"uid": tile_uid("wisdom", 3), "used": False},
                      {"uid": tile_uid("sands", 0), "used": True}]
    p["skills"] = 2
    p["helps"] = 1
    assert pe.score(g, 0) == 11 + 3 + 8 - 2


def test_state_for_player_shape():
    g, rng = make_game(3, seed=12)
    while g["phase"] == "draft":
        pe.apply_action(g, g["current"],
                        f"draft_{g['draft_row'][0]}", rng=rng)
    state = pe.state_for_player(g, 0)
    for key in ("chat_id", "phase", "step", "current", "actor",
                "tracks", "tank_counts", "players",
                "skill_supply", "pending_options", "winners",
                "events", "potions", "draft_row", "hand"):
        assert key in state
    assert state["potions"]
    for meta in state["potions"].values():
        assert {"name", "vp", "recipe", "cell",
                "completed_cell", "hole_pos", "power"} <= set(meta)
    assert "deck" not in state and "tank" not in state
    assert pe.render_text(g)


# ------------------------------------------------------------ NPCs

def test_npc_full_games():
    for n in (2, 3, 4):
        for seed in range(4):
            g, rng = make_game(n, seed=seed * 10 + n, npc=True)
            frames = [0]
            pe.autoplay_npcs(
                g, rng=rng,
                on_step=lambda game: frames.__setitem__(
                    0, frames[0] + 1))
            assert g["phase"] == "game_end", (n, seed, g["step"])
            assert pe.marble_total(g) == 80
            assert g["winners"]
            assert frames[0] > 20  # replay ticks fired
            totals = pe.scores(g)
            assert max(totals) == totals[
                [p["name"] for p in g["players"]].index(
                    g["winners"][0])]
