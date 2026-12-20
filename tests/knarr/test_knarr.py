import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import knarr as KN


def make_game(n=2, seed=7):
    g = KN.new_game(1, 10, "A")
    for i in range(1, n):
        g["players"].append(KN.new_player(10 + i, f"P{i}"))
    assert KN.start_game(g, rng=random.Random(seed)) is None
    return g


def test_distribution_totals():
    for n, total in ((2, 30), (3, 40), (4, 50)):
        deck = KN._build_deck(n, random.Random(1))
        assert len(deck) == total
        for color in KN.COLORS:
            assert sum(1 for c in deck if c["color"] == color) == total // 5


def test_setup():
    for n in (2, 3, 4):
        g = make_game(n)
        assert len(g["board"]) == 5
        assert len(g["dest_faceup"]["1"]) == 3
        assert len(g["dest_faceup"]["2"]) == 3
        for p in g["players"]:
            crew = KN._crew_cards(p)
            assert len(crew) == 2
            assert crew[0]["color"] != crew[1]["color"]
            assert len(p["hand"]) == 3
            assert p["recruits"] == 1 and p["bracelets"] == 1


def test_reputation_vp_thresholds():
    assert [KN.reputation_vp(r) for r in (0, 1, 2, 4, 5, 9, 10, 12, 13)] == \
        [0, 0, 1, 1, 2, 2, 3, 3, 5]


def test_recruit_column_assets_and_pick():
    g = make_game()
    p = g["players"][g["current"]]
    p["hand"] = [{"color": 1, "gain": 1}]
    p["crew"] = {str(c): [] for c in KN.COLORS}
    p["crew"]["1"] = [{"color": 1, "gain": 4}, {"color": 1, "gain": 2}]
    p["bracelets"] = 0
    g["board"] = [{"color": 3, "gain": 1}] * 5
    assert KN.apply_action(g, g["current"], "recruit0") is None
    # column assets: reputation + bracelet + VP (incl. the new card)
    assert p["reputation"] == 1 and p["bracelets"] == 1 and p["score"] >= 1
    assert g["step"] == "recruit_pick"
    # matching space is free
    assert KN.apply_action(g, g["current"], "pick0") is None
    assert p["hand"] == [{"color": 3, "gain": 1}]


def test_recruit_pick_other_space_costs_recruit():
    g = make_game()
    p = g["players"][g["current"]]
    p["hand"] = [{"color": 1, "gain": 1}]
    p["recruits"] = 0
    assert KN.apply_action(g, g["current"], "recruit0") is None
    assert KN.apply_action(g, g["current"], "pick1") is not None
    p["recruits"] = 1
    assert KN.apply_action(g, g["current"], "pick1") is None
    assert p["recruits"] == 0


def test_explore_payment_and_gain():
    g = make_game()
    p = g["players"][g["current"]]
    p["crew"] = {str(c): [] for c in KN.COLORS}
    p["crew"]["2"] = [{"color": 2, "gain": 1}, {"color": 2, "gain": 2}]
    p["bracelets"] = 0
    g["dest_faceup"]["1"] = [15]  # cost YY, trade VP/VP/VP, no immediate
    assert KN.apply_action(g, g["current"], "explore15") is None
    assert g["step"] == "explore_pay"
    assert KN.apply_action(g, g["current"], "payconfirm") is None
    assert p["destinations"] == [15]
    assert KN._crew_cards(p) == []
    assert len(g["discard"]) == 2


def test_explore_diff_and_same_costs():
    assert KN._payment_ok(["diff"] * 3, [1, 2, 3], 0)
    assert not KN._payment_ok(["diff"] * 3, [1, 1, 2], 0)
    assert KN._payment_ok(["diff"] * 3, [1, 2], 1)
    assert KN._payment_ok(["same"] * 4, [3, 3, 3], 1)
    assert not KN._payment_ok(["same"] * 4, [3, 3, 4], 1)
    assert KN._payment_ok([1, 1, 2], [1, 2], 1)
    assert not KN._payment_ok([1, 1, 2], [1, 3], 1)


def test_trade_columns():
    g = make_game()
    p = g["players"][g["current"]]
    p["destinations"] = [15]  # VP in all 3 columns
    p["bracelets"] = 3
    p["recruits"] = 0
    # trade 2: ship col2 recruit + destination col1+2 VP
    assert KN.apply_action(g, g["current"], "trade2") is None
    assert p["bracelets"] == 1 and p["recruits"] == 1 and p["score"] >= 2
    assert KN.apply_action(g, g["current"], "trade1") is not None


def test_final_round_equal_turns():
    g = make_game()
    first = g["first_player"]
    g["current"] = first
    g["players"][first]["score"] = 41
    KN._begin_turn(g, [])
    assert g["final_round"]
    # first player acts, then the other, then game ends
    p = g["players"][first]
    p["hand"] = [{"color": 1, "gain": 1}]
    p["crew"] = {str(c): [] for c in KN.COLORS}
    p["bracelets"] = 0
    assert KN.apply_action(g, first, "recruit0") is None
    assert KN.apply_action(g, first, "pick0") is None
    assert g["phase"] == "play"
    other = g["current"]
    assert other != first
    q = g["players"][other]
    q["hand"] = [{"color": 1, "gain": 1}]
    q["crew"] = {str(c): [] for c in KN.COLORS}
    q["bracelets"] = 0
    assert KN.apply_action(g, other, "recruit0") is None
    assert KN.apply_action(g, other, "pick0") is None
    assert g["phase"] == "game_end"
    assert g["winners"]


def test_npc_game_completes():
    g = KN.new_game(1, 10, "NPC A")
    g["players"][0]["npc"] = True
    g["players"].append({**KN.new_player(11, "NPC B"), "npc": True})
    assert KN.start_game(g, rng=random.Random(3)) is None
    KN.autoplay_npcs(g, rng=random.Random(4))
    assert g["phase"] == "game_end"
    assert max(p["score"] for p in g["players"]) >= 40


def test_state_hides_other_hands():
    g = make_game()
    state = KN.state_for_player(g, 0)
    assert len(state["players"][0]["hand"]) == 3
    assert state["players"][1]["hand"] == []
    assert state["players"][1]["hand_count"] == 3


def test_fb0280_card_descriptions_and_hover_enlarge():
    root = Path(__file__).resolve().parents[2]
    js = (root / "assets/knarr/scripts/knarr.js").read_text()
    html = (root / "assets/shared/flip7.html").read_text()
    # Description under hand and board Vikings, crew column assets under
    # the (overlapping) column, destination type/cost/gain/trade under
    # each destination card.
    assert "function knCardDesc(card)" in js
    assert "kn-carddesc" in js and "kn-cardwrap" in js
    assert js.count("knCardWithDesc(card") == 3  # definition + board + hand
    assert "knCrewDesc(cards)" in js
    assert "knCostWords(d)" in js and "knTradeLabel(d)" in js
    assert "trade ${knTradeLabel(d)}" in js
    # Hover/tap enlarges in place via transform (no reflow), above
    # neighbours, for both Viking and destination cards.
    assert ".kn-card:hover,.kn-card:active{transform:scale(2)" in html
    assert ".kn-dest:hover,.kn-dest:active{transform:scale(1.6)" in html
    assert ".kn-carddesc{" in html
    assert "knarr.js?v=4" in html


def test_turn_in_title_game_end_at_top():
    # Alberto (2026-12-18, via Solstis): turn indicator rides on
    # the page title to save vertical space, game end shows at
    # the top.  Knarr had the same duplicated-title banner.
    root = Path(__file__).resolve().parents[2]
    js = (root / "assets/knarr/scripts/knarr.js").read_text()
    html = (root / "assets/shared/flip7.html").read_text()
    assert "⛵ Knarr</b>" not in js
    assert "h1.textContent = '⛵ Knarr'" in js
    assert "— ▶️ your move" in js and "final round!" in js
    turn = js.split("getElementById('knTurn')")[1].split(
        "getElementById('knMain')")[0]
    assert "kn-end" in turn and "wins!" in turn
    assert ".kn-end{" in html or ".kn-end" in html


def test_npc_replay_frames():
    # Replay ticks: on_step fires before the first NPC decision and
    # after each one (recruit/explore, pick/payment, trade/end), so
    # the Mini App can tick through instead of jump-cutting.
    import copy
    g = make_game()
    g["players"][1]["npc"] = True
    g["current"] = 0
    frames = []
    KN.autoplay_npcs(g, on_step=lambda gg: frames.append(
        copy.deepcopy(KN.state_for_player(gg, 0))))
    assert frames == []          # human to act: no frames at all
    g["current"] = 1
    # Recruit labels name hand cards: only the actor may see them,
    # or NPC replay frames would leak the NPC's hand.
    assert KN.state_for_player(g, 0)["pending_options"] == []
    assert KN.state_for_player(g, 1)["pending_options"]
    KN.autoplay_npcs(g, rng=random.Random(3),
                     on_step=lambda gg: frames.append(
                         copy.deepcopy(KN.state_for_player(gg, 0))))
    assert len(frames) >= 3
    assert frames[0]["current"] == 1
    assert frames[0]["pending_options"] == []
    assert frames[-1] == KN.state_for_player(g, 0)
    assert g["phase"] == "game_end" or g["current"] == 0
    # Frames are snapshots: later mutation does not reach back.
    score = frames[0]["players"][1]["score"]
    g["players"][1]["score"] = score + 99
    assert frames[0]["players"][1]["score"] == score
    root = Path(__file__).resolve().parents[2]
    js = (root / "assets/knarr/scripts/knarr.js").read_text()
    assert "r.npc_replay" in js and "KN_.replaying" in js
    assert "window.NPC_REPLAY.play" in js
    assert "KN_REPLAY_MAX_MS" in js
