"""Run: python3 test_yahtzee.py"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import yahtzee as Y


def mk(n=2, seed=1):
    random.seed(seed)
    g = Y.new_game(1, 1, "A")
    for i in range(2, n + 1):
        g["players"].append(Y.new_player(i, chr(64 + i)))
    assert Y.start_game(g, []) is None
    return g


def set_dice(g, dice, rolls=1):
    g["turn"]["dice"] = list(dice)
    g["turn"]["rolls"] = rolls


def test_score_table():
    assert Y.score_for("ones", [1, 1, 1, 4, 6]) == 3
    assert Y.score_for("sixes", [6, 6, 6, 2, 1]) == 18
    assert Y.score_for("three_kind", [3, 3, 3, 2, 6]) == 17
    assert Y.score_for("three_kind", [3, 3, 2, 2, 6]) == 0
    assert Y.score_for("four_kind", [4, 4, 4, 4, 2]) == 18
    assert Y.score_for("four_kind", [4, 4, 4, 2, 2]) == 0
    assert Y.score_for("full_house", [3, 3, 3, 2, 2]) == 25
    assert Y.score_for("full_house", [3, 3, 3, 3, 2]) == 0
    assert Y.score_for("small_straight", [1, 2, 3, 4, 6]) == 30
    assert Y.score_for("small_straight", [1, 2, 3, 5, 6]) == 0
    assert Y.score_for("large_straight", [1, 2, 3, 4, 5]) == 40
    assert Y.score_for("large_straight", [2, 2, 3, 4, 5]) == 0
    assert Y.score_for("yahtzee", [5, 5, 5, 5, 5]) == 50
    assert Y.score_for("yahtzee", [5, 5, 5, 5, 6]) == 0
    assert Y.score_for("chance", [1, 2, 3, 4, 5]) == 15


def test_roll_and_keep():
    g = mk(2)
    random.seed(7)
    assert Y.roll_dice(g, 0, events=[]) is None
    first = list(g["turn"]["dice"])
    assert g["turn"]["rolls"] == 1 and len(first) == 5
    # Keep positions 0,2 and reroll the rest.
    assert Y.roll_dice(g, 0, keep=[True, False, True, False, False], events=[]) is None
    assert g["turn"]["dice"][0] == first[0] and g["turn"]["dice"][2] == first[2]
    assert g["turn"]["rolls"] == 2
    # Third roll then no more.
    assert Y.roll_dice(g, 0, events=[]) is None
    assert g["turn"]["rolls"] == 3
    assert Y.roll_dice(g, 0, events=[]).startswith("no rolls")
    # Wrong player cannot roll.
    assert Y.roll_dice(g, 1, events=[]) == "not your turn"


def test_score_advances_and_ends_turn():
    g = mk(3)
    set_dice(g, [1, 1, 1, 4, 6])
    ev = []
    assert Y.score_category(g, 0, "ones", ev) is None
    assert g["players"][0]["scores"]["ones"] == 3
    assert g["current_index"] == 1 and g["turn"]["rolls"] == 0
    # Already-filled box rejected (same player, fresh turn).
    g["current_index"] = 0
    Y.begin_turn(g)
    set_dice(g, [1, 1, 1, 1, 1])
    assert "already filled" in (Y.score_category(g, 0, "ones", ev) or "")
    # Scoring requires at least one roll.
    g["current_index"] = 1
    Y.begin_turn(g)
    assert Y.score_category(g, 1, "twos", ev) == "roll the dice first"


def test_upper_bonus_and_total():
    p = Y.new_player(1, "A")
    for key, face in Y.UPPER_FACE.items():
        p["scores"][key] = face * 3  # 63 exactly
    assert Y.upper_subtotal(p) == 63 and Y.has_upper_bonus(p)
    assert Y.total_score(p) == 63 + 35
    p["scores"]["ones"] = 1  # drop below threshold
    assert not Y.has_upper_bonus(p)
    assert Y.total_score(p) == 61


def test_yahtzee_bonus():
    g = mk(2)
    set_dice(g, [4, 4, 4, 4, 4])
    ev = []
    assert Y.score_category(g, 0, "yahtzee", ev) is None
    assert g["players"][0]["scores"]["yahtzee"] == 50
    assert g["players"][0]["yahtzee_bonus"] == 0
    # Later extra Yahtzee placed in chance earns the +100 bonus.
    set_dice(g, [2, 2, 2, 2, 2])
    assert Y.score_category(g, 1, "chance", ev) is None
    assert g["players"][1]["scores"]["chance"] == 10  # player 1 has no Yahtzee yet
    set_dice(g, [6, 6, 6, 6, 6])
    assert Y.score_category(g, 0, "chance", ev) is None
    assert g["players"][0]["scores"]["chance"] == 30
    assert g["players"][0]["yahtzee_bonus"] == 100


def test_full_game_to_end():
    g = mk(2)
    random.seed(3)
    guard = 0
    while g["phase"] != "game_end":
        guard += 1
        assert guard < 200
        idx = g["current_index"]
        p = g["players"][idx]
        open_cats = [k for k, v in p["scores"].items() if v is None]
        # Always roll once; occasionally reroll; then score the first open box.
        Y.roll_dice(g, idx, events=[])
        Y.score_category(g, idx, open_cats[0], events=[])
    assert g["phase"] == "game_end"
    assert g["winner_id"] is not None or len(g["winners"]) > 1
    assert all(Y.filled_count(p) == len(Y.CATEGORIES) for p in g["players"])
    totals = sorted((Y.total_score(p) for p in g["players"]), reverse=True)
    assert totals[0] == max(totals)
    assert len(g["winners"]) == sum(1 for t in totals if t == totals[0])


def test_lobby_has_how_to_play_button():
    # FB-0079: the Yahtzee lobby has a "🎥 How to play" button that opens the
    # how-to-play video, both on the Telegram board and in the Mini App lobby.
    import bot as BOT

    g = Y.new_game(-1004393094474, 1, "Alice")
    kb = BOT.yahtzee_keyboard(g)
    flat = [b for row in kb for b in row]
    howto = [b for b in flat if b.get("text") == "🎥 How to play"]
    assert len(howto) == 1
    assert howto[0].get("url") == BOT.YZ_HOW_TO_PLAY_URL
    assert "youtube.com/watch?v=XeJdf0E3YTE" in howto[0]["url"]
    js = open(os.path.join(ROOT, "assets", "yahtzee", "scripts", "yahtzee.js")).read()
    assert "YZ_HOW_TO_PLAY_URL" in js
    assert "youtube.com/watch?v=XeJdf0E3YTE" in js
    assert "openLink" in js
    assert "yzHowTo" in js
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert 'id="yzHowTo"' in html
    assert "🎥 How to play" in html


def test_turn_rides_on_title_no_turn_row():
    # Albert's rule (2026-12-18, like Solstis/Knarr): turn indicator in
    # the page title with its emoji; yzTurn is lobby hint / game-end
    # banner only and hides when empty during play.
    js = open(os.path.join(ROOT, "assets", "yahtzee", "scripts", "yahtzee.js")).read()
    assert "'🎲 Yahtzee'+(b.phase==='playing'" in js
    assert "yz-end" in js
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert "#yzTurn:empty{display:none}" in html
    assert "yahtzee.js?v=13" in html


def test_skeuo_theme_scoped_to_yahtzee():
    # Modern-skeuomorphism prototype: every theme rule is scoped under
    # body.yz-skeuo, a class only yahtzee.js adds, so other games on
    # the shared page render exactly as before.
    js = open(os.path.join(ROOT, "assets", "yahtzee", "scripts",
                           "yahtzee.js")).read()
    assert "classList.add('yz-skeuo')" in js
    assert "yzPips" in js and "YZ_PIPS" in js
    html = open(os.path.join(ROOT, "assets", "shared",
                             "flip7.html")).read()
    theme = html.split("Yahtzee modern-skeuomorphism theme")[1]
    theme = theme.split("Flip 7 modern-skeuomorphism theme")[0]
    theme = theme.split(".ftmarket")[0]
    for line in theme.splitlines():
        line = line.strip()
        if "{" in line and not line.startswith(("/*", "*", "@")):
            assert line.startswith("body.yz-skeuo"), line


# ---------- NPC autoplay (FB-0302) ----------
def _yz_actor_is_npc(g):
    return (g["phase"] == "playing"
            and bool(g["players"][g["current_index"]].get("npc")))


def test_npc_autoplay_plays_its_turn_and_returns_to_human():
    random.seed(11)
    g = Y.new_game(1, 1, "Human")
    g["players"].append({**Y.new_player(-1, "🤖 NPC"), "npc": True})
    ev = []
    assert Y.start_game(g, ev) is None
    # Human to act first: autoplay is a no-op.
    Y.autoplay_npcs(g, ev, rng=random.Random(1))
    assert g["current_index"] == 0 and Y.filled_count(g["players"][1]) == 0
    # Human rolls and scores; the NPC turn then resolves by itself.
    assert Y.roll_dice(g, 0, events=ev) is None
    assert Y.score_category(g, 0, "chance", ev) is None
    assert _yz_actor_is_npc(g)
    ev.clear()
    Y.autoplay_npcs(g, ev, rng=random.Random(2))
    assert not _yz_actor_is_npc(g)
    assert g["current_index"] == 0  # control back with the human
    assert Y.filled_count(g["players"][1]) == 1
    assert any("NPC" in e for e in ev)


def test_npc_autoplay_banks_yahtzee_and_chases_straight():
    g = mk(2)
    g["players"][0]["npc"] = True
    set_dice(g, [6, 6, 6, 6, 6], rolls=1)
    Y.autoplay_npcs(g, [], rng=random.Random(1))
    assert g["players"][0]["scores"]["yahtzee"] == 50
    assert g["current_index"] == 1
    # 1-2-3-4-6 with one reroll left: reroll the 6, bank a straight.
    g = mk(2)
    g["players"][0]["npc"] = True
    set_dice(g, [1, 2, 3, 4, 6], rolls=2)
    Y.autoplay_npcs(g, [], rng=random.Random(1))
    scores = g["players"][0]["scores"]
    assert scores["small_straight"] == 30 or scores["large_straight"] == 40


def test_npc_autoplay_full_games_finish():
    # NPC vs NPC: one autoplay call runs the whole game.
    for seed in range(3):
        random.seed(seed)
        g = Y.new_game(1, -1, "🤖 NPC")
        g["players"][0]["npc"] = True
        g["players"].append({**Y.new_player(-2, "🤖 NPC 2"), "npc": True})
        ev = []
        assert Y.start_game(g, ev) is None
        Y.autoplay_npcs(g, ev, rng=random.Random(seed))
        assert g["phase"] == "game_end", f"seed {seed} stuck in {g['phase']}"
        assert all(Y.filled_count(pl) == len(Y.CATEGORIES) for pl in g["players"])
    # Human (random) + NPC: never left stuck on the NPC.
    for seed in range(2):
        random.seed(100 + seed)
        rng = random.Random(100 + seed)
        g = Y.new_game(1, 1, "Human")
        g["players"].append({**Y.new_player(-1, "🤖 NPC"), "npc": True})
        ev = []
        assert Y.start_game(g, ev) is None
        guard = 0
        while g["phase"] != "game_end":
            guard += 1
            assert guard < 100
            Y.autoplay_npcs(g, ev, rng=rng)
            assert not _yz_actor_is_npc(g), "autoplay left the NPC to act"
            if g["phase"] == "game_end":
                break
            idx = g["current_index"]
            assert Y.roll_dice(g, idx, events=ev) is None
            open_cats = [k for k, v in g["players"][idx]["scores"].items()
                          if v is None]
            assert Y.score_category(g, idx, rng.choice(open_cats), ev) is None
        assert g["phase"] == "game_end"



# ---------- NPC replay ticks (prototype) ----------
def _frame(g):
    t = g.get("turn") or {}
    return (g["phase"], g["current_index"], t.get("rolls", 0),
            tuple(t.get("dice") or ()), tuple(t.get("keep") or ()),
            tuple(Y.filled_count(p) for p in g["players"]))


def test_npc_replay_frames_tick_through_turn():
    random.seed(11)
    g = Y.new_game(1, 1, "Human")
    g["players"].append({**Y.new_player(-1, "🤖 NPC"), "npc": True})
    ev = []
    assert Y.start_game(g, ev) is None
    # Human to act: no frames at all.
    frames = []
    Y.autoplay_npcs(g, ev, rng=random.Random(1),
                    on_step=lambda gg: frames.append(_frame(gg)))
    assert frames == []
    # Human rolls and scores; the NPC turn then ticks frame by frame.
    assert Y.roll_dice(g, 0, events=ev) is None
    assert Y.score_category(g, 0, "chance", ev) is None
    Y.autoplay_npcs(g, ev, rng=random.Random(2),
                    on_step=lambda gg: frames.append(_frame(gg)))
    # Opening frame: NPC to move, nothing rolled, no box filled yet.
    assert frames[0][1] == 1 and frames[0][2] == 0 and frames[0][5] == (1, 0)
    # Next frame is the NPC's first roll.
    assert frames[1][1] == 1 and frames[1][2] == 1 and len(frames[1][3]) == 5
    # Rolls never go backwards within the NPC turn; a hold frame repeats
    # the dice with keep flags set, the reroll after it keeps those dice.
    for prev, cur in zip(frames, frames[1:]):
        if prev[1] == cur[1] == 1:
            assert cur[2] >= prev[2]
            if cur[2] == prev[2] and cur[3] == prev[3]:
                assert any(cur[4])  # hold frame
            if cur[2] == prev[2] + 1 and prev[2] >= 1:
                for i, kept in enumerate(prev[4]):
                    if kept:
                        assert cur[3][i] == prev[3][i]
    # Final frame is the settled state: human to move, NPC box filled.
    assert frames[-1] == _frame(g)
    assert frames[-1][1] == 0 and frames[-1][5] == (1, 1)
    assert 3 <= len(frames) <= 7  # open, roll, [hold, reroll]x2, score


def test_npc_replay_frames_are_snapshots_not_views():
    # Bot-level: frames from yahtzee_api_move are board_json snapshots;
    # later actions must not rewrite earlier frames, and the last
    # frame equals the final board the client settles on.
    import copy
    from unittest.mock import patch
    import bot as BOT

    random.seed(7)
    state = {"yahtzee": {}}
    g = Y.new_game(7, 42, "Ada")
    state["yahtzee"]["7"] = g
    assert BOT.add_npc("yahtzee", g) is None
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        replay = []
        _, err = BOT.yahtzee_api_move(state, 7, 42, {"action": "start"},
                                      replay=replay)
        assert err is None and replay == []  # human first: nothing to tick
        _, err = BOT.yahtzee_api_move(state, 7, 42, {"action": "roll"},
                                      replay=replay)
        assert err is None and replay == []
        _, err = BOT.yahtzee_api_move(
            state, 7, 42, {"action": "score", "category": "chance"},
            replay=replay)
        assert err is None
    assert len(replay) >= 3
    assert replay[0]["current_index"] == 1
    assert replay[0]["turn"]["rolls"] == 0
    assert replay[0]["players"][1]["filled"] == 0
    assert replay[-1] == BOT.yahtzee_board_json(g, 42)
    assert replay[-1]["players"][1]["filled"] == 1
    frozen = copy.deepcopy(replay)
    # Play on: earlier frames must not mutate with the live game.
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        BOT.yahtzee_api_move(state, 7, 42, {"action": "roll"})
        BOT.yahtzee_api_move(state, 7, 42,
                             {"action": "score", "category": "ones"})
    assert replay == frozen


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("all yahtzee tests passed")