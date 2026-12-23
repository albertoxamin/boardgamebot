"""Engine tests for Azul. Run: python3 test_azul.py (or pytest test_azul.py)."""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import azul as A


def mk(n=2, seed=4):
    random.seed(seed)
    g = A.new_game(-100, 1, "Ada")
    for i in range(2, n + 1):
        g["players"].append(A.new_player(i, "P" + str(i)))
    ev = []
    assert A.start_game(g, ev) is None
    return g, ev


def test_bag_and_setup():
    bag = A.build_bag()
    assert len(bag) == 100
    for c in A.COLORS:
        assert bag.count(c) == 20
    for players, factories, bag in ((2, 5, 80), (3, 7, 72), (4, 9, 64)):
        g, ev = mk(players)
        assert g["phase"] == "draft" and g["round"] == 1
        assert len(g["factories"]) == factories
        assert all(len(f) == 4 for f in g["factories"])
        assert len(g["bag"]) == bag and g["marker_center"] is True
        assert g["current"] == 0 and g["center"] == []
        json.dumps(g)


def test_take_from_factory_slides_rest_to_center():
    g, ev = mk()
    g["factories"][0] = ["red", "red", "blue", "yellow"]
    before = list(g["center"])
    assert A.take_tiles(g, 0, "factory", 0, "red", ev) is None
    assert g["pending"]["tiles"] == ["red", "red"]
    assert g["factories"][0] == []
    assert g["center"] == before + ["blue", "yellow"]
    assert "place the tiles you just picked first" in A.take_tiles(g, 1, "factory", 1, "blue", ev)
    assert A.place_tiles(g, 0, 0, ev) is None
    assert "not your turn" in A.take_tiles(g, 0, "factory", 1, "blue", ev)
    assert g["current"] == 1


def test_pattern_lines_and_overflow():
    g, ev = mk()
    g["pending"] = {"by": 0, "color": "blue", "tiles": ["blue"] * 3,
                    "marker": False, "source": "factory", "source_index": 0}
    assert A.place_tiles(g, 0, 0, ev) is None
    p = g["players"][0]
    assert p["pattern"][0] == ["blue"]
    assert p["floor"] == ["blue", "blue"]
    g["pending"] = {"by": 0, "color": "red", "tiles": ["red"],
                    "marker": False, "source": "factory", "source_index": 0}
    assert "already holds blue" in A.place_tiles(g, 0, 0, ev)
    assert A.place_tiles(g, 0, 1, ev) is None
    assert len(g["players"][0]["pattern"][1]) == 1
    # full floor: extras are discarded to the lid (7 spaces total)
    g["pending"] = {"by": 0, "color": "red", "tiles": ["red"] * 5,
                    "marker": False, "source": "factory", "source_index": 0}
    assert A.place_tiles(g, 0, -1, ev) is None
    assert len(g["players"][0]["floor"]) == 7


def test_marker_counts_toward_floor_limit():
    g, ev = mk()
    p = g["players"][0]
    g["pending"] = {"by": 0, "color": "red", "tiles": ["red"] * 7,
                    "marker": True, "source": "center", "source_index": 0}
    assert A.place_tiles(g, 0, -1, ev) is None
    assert len(p["floor"]) == len(A.FLOOR_PENALTIES)
    assert p["floor"].count(A.MARKER) == 1
    assert p["floor"].count("red") == 6
    assert g["lid"].count("red") == 1


def test_wall_colors_block_pattern_rows():
    g, ev = mk()
    p = g["players"][0]
    c = A.wall_column(2, "yellow")
    p["wall"][2][c] = "yellow"
    assert 2 not in A.rows_for(g, 0, "yellow")
    g["pending"] = {"by": 0, "color": "yellow", "tiles": ["yellow"],
                    "marker": False, "source": "factory", "source_index": 0}
    assert "already on wall row 3" in A.place_tiles(g, 0, 2, ev)


def test_center_marker_rules():
    g, ev = mk()
    g["center"] = []
    g["factories"] = [["red"] if i == 1 else [] for i in range(len(g["factories"]))]
    assert A.take_options(g) == [{"source": "factory", "index": 1,
                                   "color": "red", "count": 1}]
    assert "not available there" in A.take_tiles(g, 0, "center", 0, A.MARKER, ev)
    g["factories"] = [[] for _ in g["factories"]]
    assert A.take_options(g) == []
    # taking a colour from the centre also takes the marker
    g["marker_center"] = True
    g["center"] = ["blue", "blue", "yellow"]
    assert A.take_tiles(g, 0, "center", 0, "blue", ev) is None
    assert g["pending"]["tiles"] == ["blue", "blue"]
    assert g["pending"]["marker"] is True
    assert g["center"] == ["yellow"] and not g["marker_center"]


def test_marker_left_in_center_keeps_first_player():
    g, ev = mk()
    g["factories"] = [[] for _ in g["factories"]]
    g["center"] = []
    g["pending"] = {"by": 0, "color": "blue", "tiles": ["blue"],
                    "marker": False, "source": "factory", "source_index": 0}
    assert A.place_tiles(g, 0, 0, ev) is None
    assert g["round"] == 2 and g["marker_center"] is True
    assert g["first_player"] == 0 and g["current"] == 0


def test_wall_tiling_scoring():
    g, ev = mk()
    p = g["players"][0]
    # row 0: place blue next to an existing blue -> horizontal group of 2
    p["wall"][0][1] = "blue"
    p["pattern"][0] = ["blue"]
    # row 1: isolated yellow -> 1 point
    p["pattern"][1] = ["yellow"] * 2
    # row 2: red with a red above it in column 3 -> vertical group of 2
    p["wall"][1][4] = "red"
    p["pattern"][2] = ["red"] * 3
    g["factories"] = [[] for _ in range(9)]
    g["center"] = []
    g["marker_center"] = False
    A._resolve_round(g, ev)
    assert p["score"] == 2 + 1 + 2, (p["score"], ev)
    assert p["pattern"] == [[] for _ in range(5)]
    assert p["wall"][0][0] == "blue"
    assert p["wall"][1][A.wall_column(1, "yellow")] == "yellow"
    assert p["wall"][2][4] == "red"
    assert p["last_round"] == 5
    assert g["phase"] == "draft" and g["round"] == 2


def test_floor_penalty_and_clamp():
    g, ev = mk()
    p = g["players"][0]
    g["factories"] = [[] for _ in range(9)]
    g["center"] = []
    g["marker_center"] = False
    p["floor"] = [A.MARKER] + ["red"] * 6  # -14 total
    p["score"] = 5
    A._resolve_round(g, ev)
    assert p["score"] == 0 and p["floor"] == []
    assert g["first_player"] == 0
    p2 = g["players"][1]
    p2["floor"] = ["blue"]
    p2["score"] = 10
    A._resolve_round(g, ev)
    assert p2["score"] == 9 and g["first_player"] == 0


def test_end_game_bonuses_and_tiebreak():
    g, ev = mk()
    for p in g["players"]:
        p["wall"] = [[A.COLORS[A.WALL[r][c]] for c in range(5)] for r in range(5)]
    g["players"][1]["wall"][2][2] = None  # fewer sets, still full rows? no -> fewer rows
    A._end_game(g, ev)
    assert g["phase"] == "game_end"
    assert g["players"][0]["score"] == 5 * 2 + 5 * 7 + 5 * 10
    assert g["winners"] == [0] and g["winner_id"] == 1, (g["winners"], ev)
    # tie -> shared win (remove same tile from both)
    g2, ev2 = mk()
    for p in g2["players"]:
        p["wall"] = [[A.COLORS[A.WALL[r][c]] for c in range(5)] for r in range(5)]
        p["wall"][0][0] = None
    A._end_game(g2, ev2)
    assert g2["winner_id"] is None and len(g2["winners"]) == 2


def test_full_game_simulation():
    g, ev = mk(3, seed=13)
    turns = 0
    while g["phase"] == "draft" and turns < 2000:
        idx = g["current"]
        opts = A.take_options(g)
        assert opts, (g["round"], ev[-5:])
        best = max(opts, key=lambda o: (o["color"] != A.MARKER,
                                        o["count"] * len(A.rows_for(g, idx, o["color"]))))
        assert A.take_tiles(g, idx, best["source"], best["index"], best["color"], ev) is None
        color = best["color"]
        rows = A.rows_for(g, idx, color) if color in A.COLORS else []
        row = rows[-1] if rows else -1
        assert A.place_tiles(g, idx, row, ev) is None
        turns += 1
    assert g["phase"] == "game_end", (turns, ev[-10:])
    assert g["winners"] and 2 <= g["round"] <= 20
    assert len(set(g["winners"])) == len(g["winners"])
    assert any(p["score"] > 0 for p in g["players"])
    assert "🔷" in A.board_lines(g)
    json.dumps(g)


def test_factory_cards_are_small():
    """FB-0001: 'le factories sono troppo grandi su azul' — factories
    must be compact 2x2 cards with small tiles, and the table must
    size to its content instead of a fixed tall aspect ratio."""
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html"), encoding="utf-8").read()
    assert ".azfac .aztile{width:20px;height:20px}" in html
    assert "grid-template-columns:repeat(2,20px)" in html
    assert ".azfac.azcenter{display:inline-block" in html
    aztable = html.split(".aztable{")[1].split("}")[0]
    assert "aspect-ratio" not in aztable



# ---------------- NPC autoplay (FB-0302) ----------------

def _npc_actor_is_npc(g):
    return g["phase"] == "draft" and bool(g["players"][g["current"]].get("npc"))


def test_npc_turn_auto_resolves_to_human():
    g, ev = mk(2, seed=3)
    g["players"][1]["npc"] = True
    g["current"] = 1
    g["pending"] = None
    before = len(ev)
    A.autoplay_npcs(g, ev, rng=random.Random(3))
    assert len(ev) > before, "NPC moves should be visible in events"
    assert g["phase"] == "game_end" or not _npc_actor_is_npc(g)


def test_npc_pending_placement_auto_resolves():
    g, ev = mk(2, seed=5)
    g["players"][1]["npc"] = True
    g["current"] = 1
    opt = A.take_options(g)[0]
    assert A.take_tiles(g, 1, opt["source"], opt["index"], opt["color"], ev) is None
    assert g["pending"] and g["pending"]["by"] == 1
    A.autoplay_npcs(g, ev, rng=random.Random(5))
    assert g["pending"] is None
    assert g["phase"] == "game_end" or not _npc_actor_is_npc(g)


def test_npc_replay_frames_draft_then_place():
    # Replay ticks: opening NPC-to-move frame, drafted (pending held),
    # placed (turn handed over) - and no frames at all when a human
    # is to act.
    import copy
    g, ev = mk(2, seed=3)
    g["players"][1]["npc"] = True
    frames = []
    A.autoplay_npcs(g, ev, rng=random.Random(3),
                    on_step=lambda gg: frames.append(copy.deepcopy(gg)))
    assert frames == [], "human to act: autoplay must not emit frames"
    g["current"] = 1
    g["pending"] = None
    A.autoplay_npcs(g, ev, rng=random.Random(3),
                    on_step=lambda gg: frames.append(copy.deepcopy(gg)))
    assert len(frames) == 3, len(frames)
    assert frames[0]["current"] == 1 and frames[0]["pending"] is None
    assert frames[0]["players"][1]["npc"]
    assert frames[1]["current"] == 1 and frames[1]["pending"]["by"] == 1
    assert frames[1]["pending"]["tiles"]
    assert frames[2]["current"] == 0 and frames[2]["pending"] is None
    assert frames[-1] == g, "last frame must equal the final state"
    # Snapshots: later mutation does not reach back into frames.
    g["current"] = 1
    g["players"][1]["score"] = 999
    assert frames[0]["current"] == 1 and frames[-1]["current"] == 0
    assert frames[-1]["players"][1]["score"] != 999


def test_npc_replay_frames_round_end_scores_before_next_deal():
    # A round-ending NPC placement ticks placed -> wall-tiled/scored
    # -> next round dealt, instead of one jump cut.
    import copy
    g, ev = mk(2, seed=3)
    g["players"][1]["npc"] = True
    g["current"] = 1
    g["factories"] = [[] for _ in g["factories"]]
    g["center"] = []
    g["marker_center"] = False
    g["players"][1]["pattern"][0] = ["blue"]  # full line, tiles to wall
    g["pending"] = {"by": 1, "color": "red", "tiles": ["red"],
                    "marker": False, "source": "center", "source_index": 0}
    frames = []
    A.autoplay_npcs(g, ev, rng=random.Random(3),
                    on_step=lambda gg: frames.append(copy.deepcopy(gg)))
    assert len(frames) == 4, len(frames)
    # Opening: NPC holds the pending pick.
    assert frames[0]["pending"]["by"] == 1 and frames[0]["round"] == 1
    # Placed: pick committed, round not yet scored, wall still empty.
    assert frames[1]["pending"] is None and frames[1]["round"] == 1
    assert frames[1]["players"][1]["wall"][0][0] is None
    assert frames[1]["players"][1]["pattern"][0] == ["blue"]
    # Wall-tiled/scored: blue on the wall, factories not yet refilled.
    assert frames[2]["round"] == 1
    assert frames[2]["players"][1]["wall"][0][0] == "blue"
    assert not any(frames[2]["factories"])
    # Final: round 2 dealt, human to act, equals the final state.
    assert frames[3]["round"] == 2 and any(frames[3]["factories"])
    assert frames[3]["current"] == 0
    assert frames[-1] == g


def test_npc_vs_npc_full_games_finish():
    for seed in range(8):
        for n in (2, 3, 4):
            g, ev = mk(n, seed=seed * 10 + n)
            for p in g["players"]:
                p["npc"] = True
            A.autoplay_npcs(g, ev, rng=random.Random(seed))
            assert g["phase"] == "game_end", (seed, n)
            assert g["winners"]
            assert any(A.complete_rows(p) for p in g["players"])


def test_human_random_plus_npc_full_games_finish():
    for seed in range(6):
        rng = random.Random(700 + seed)
        g, ev = mk(3, seed=seed)
        g["players"][1]["npc"] = True
        g["players"][2]["npc"] = True
        for _ in range(2000):
            A.autoplay_npcs(g, ev, rng=rng)
            if g["phase"] == "game_end":
                break
            assert not _npc_actor_is_npc(g), "autoplay left an NPC to act"
            idx = g["current"]
            opt = rng.choice(A.take_options(g))
            assert A.take_tiles(g, idx, opt["source"], opt["index"],
                                opt["color"], ev) is None
            rows = A.rows_for(g, idx, opt["color"]) + [-1]
            assert A.place_tiles(g, idx, rng.choice(rows), ev) is None
        assert g["phase"] == "game_end", seed

if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("PASS", name)
    print("All", len(tests), "tests passed")


def test_lobby_has_how_to_play_button():
    # FB-0069: the Azul lobby has a "🎥 How to play" button that opens the
    # how-to-play video, both on the Telegram board and in the Mini App lobby.
    import bot as BOT

    g = A.new_game(-1004393094474, 1, "Alice")
    kb = BOT.azul_keyboard(g)
    flat = [b for row in kb for b in row]
    howto = [b for b in flat if b.get("text") == "🎥 How to play"]
    assert len(howto) == 1
    assert howto[0].get("url") == BOT.AZ_HOW_TO_PLAY_URL
    assert "youtu.be/byHjDCxF5WU" in howto[0]["url"]
    js = open(os.path.join(ROOT, "assets", "azul", "scripts", "azul.js")).read()
    assert "AZ_HOW_TO_PLAY_URL" in js
    assert "youtu.be/byHjDCxF5WU" in js
    assert "openLink" in js
    assert "azHowTo" in js
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert 'id="azHowTo"' in html
    assert "🎥 How to play" in html


def test_turn_rides_on_title_no_banner_row():
    # Albert's rule (2026-12-18, like Solstis/Knarr): turn indicator in
    # the page title with its emoji, no separate banner row; the banner
    # element is game-end only, title turns green on your turn.
    js = open(os.path.join(ROOT, "assets", "azul", "scripts", "azul.js")).read()
    assert "'🔷 Azul — ' + (mine ? '👉 Your turn!'" in js
    assert "azmyturn" in js
    assert "azmine" not in js and "azwait" not in js
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert "h1.azmyturn{color:#4ade80}" in html
    assert "azul.js?v=12" in html
