"""The Crew engine tests (FB-0310).  Run: python3 -m pytest
tests/thecrew/ or python3 tests/thecrew/test_thecrew.py"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
import thecrew as TC  # noqa: E402


def make_game(n=4, mission=1, seed=1, npcs=0):
    g = TC.new_game(1, 111, "Human")
    for i in range(n - 1):
        p = TC.new_player(-10 - i if i < npcs else 200 + i,
                          f"P{i + 2}")
        if i < npcs:
            p["npc"] = True
        g["players"].append(p)
    g["mission"] = mission
    assert TC.start_game(g, rng=random.Random(seed)) is None
    return g


def rig(g, hands, tasks=None, commander=0):
    """Replace hands/tasks with a known position, commander leads."""
    for i, hand in enumerate(hands):
        g["players"][i]["hand"] = list(hand)
        g["players"][i]["tasks"] = []
        g["players"][i]["comm"] = None
        g["players"][i]["comm_used"] = False
    g["unassigned"] = []
    for owner, card, token in (tasks or []):
        g["players"][owner]["tasks"].append(
            {"card": card, "token": token, "done": False})
    g["commander"] = g["leader"] = g["current"] = commander
    g["step"] = "trick"
    g["trick"] = []
    g["trick_no"] = 0
    g["played"] = []
    return g


def play(g, *cards):
    for card in cards:
        idx = TC.actor_index(g)
        actor = g["commander"] if g["players"][idx].get("jarvis") \
            else idx
        err = TC.apply_action(g, actor, f"play{card}",
                              rng=random.Random(0))
        assert err is None, (card, err)


def test_deal_and_commander():
    for n, sizes in ((3, [13, 13, 14]), (4, [10] * 4),
                     (5, [8] * 5)):
        g = make_game(n, seed=n)
        assert sorted(len(p["hand"]) for p in g["players"]) == sizes
        all_cards = [c for p in g["players"] for c in p["hand"]]
        assert sorted(all_cards) == list(range(40))
        assert TC.ROCKET4 in g["players"][g["commander"]]["hand"]
        assert g["step"] == "tasks" and len(g["unassigned"]) == 1
    json.dumps(g)  # serialisable


def test_task_selection_order():
    g = make_game(4, mission=4, seed=3)  # 3 tasks
    first = g["current"]
    assert first == g["commander"]
    for k in range(3):
        assert TC.actor_index(g) == (first + k) % 4
        card = g["unassigned"][0]["card"]
        assert TC.apply_action(g, TC.actor_index(g),
                               f"task{card}") is None
    assert g["step"] == "trick" and g["current"] == g["commander"]
    assert sum(len(p["tasks"]) for p in g["players"]) == 3


def test_follow_suit_and_trump():
    g = make_game(3)
    # blue 5 led; P2 has blue 2 + rocket 1: must follow blue.
    rig(g, [[4], [1, 36], [8]])
    play(g, 4)
    assert TC.apply_action(g, 1, "play36") is not None
    play(g, 1, 8)  # blue 9 wins
    assert g["last_winner"] == 2
    # Rocket led: must follow with a rocket if able.
    g = make_game(3)
    rig(g, [[36], [37, 0], [1]])
    play(g, 36)
    assert TC.apply_action(g, 1, "play0") is not None
    play(g, 37, 1)
    assert g["last_winner"] == 1  # rocket 2 beats rocket 1


def test_task_win_and_fail():
    # Owner wins the trick containing their task card.
    g = make_game(3)
    rig(g, [[8], [4], [0]], tasks=[(0, 4, None)])
    play(g, 8, 4, 0)
    assert g["players"][0]["tasks"][0]["done"]
    assert g["step"] == "mission_end" and g["result"]["success"]
    # Someone else wins it: instant fail.
    g = make_game(3)
    rig(g, [[0], [4], [8]], tasks=[(0, 4, None)])
    play(g, 0, 4, 8)
    assert g["step"] == "mission_end"
    assert not g["result"]["success"]


def test_order_tokens():
    # Token 2 completed before token 1: fail.
    g = make_game(3, mission=3)
    rig(g, [[8], [13], [0]],
        tasks=[(0, 4, "1"), (0, 13, "2")])
    play(g, 8, 13, 0)  # commander wins green 5 (task 2) first
    assert not g["result"]["success"]
    # Omega must be last.
    g = make_game(3, mission=7)
    rig(g, [[8], [4], [12]],
        tasks=[(0, 4, "omega"), (0, 13, None)])
    play(g, 8, 4, 12)
    assert not g["result"]["success"]
    # Relative chain > before >>, in order: fine.
    g = make_game(3, mission=6)
    rig(g, [[8, 7], [4, 3], [0, 1]],
        tasks=[(0, 4, ">"), (0, 3, ">>")])
    play(g, 8, 4, 0)
    assert g["players"][0]["tasks"][0]["done"]
    play(g, 7, 3, 1)
    assert g["result"]["success"]


def test_communication():
    g = make_game(3)
    rig(g, [[0, 4, 8, 36], [1], [2]])
    kinds = {o["card"]: o["kind"] for o in TC.comm_options(g, 0)}
    assert kinds == {0: "lowest", 8: "highest"}  # no rocket, no mid
    assert TC.apply_action(g, 0, "comm4") is not None
    assert TC.apply_action(g, 0, "comm36") is not None
    assert TC.apply_action(g, 0, "comm8") is None
    assert g["players"][0]["comm"] == {"card": 8, "kind": "highest"}
    # Once per mission; and not during a trick.
    assert TC.apply_action(g, 0, "comm0") is not None
    g2 = make_game(3)
    rig(g2, [[8], [0, 1], [2]])
    play(g2, 8)
    assert TC.apply_action(g2, 1, "comm0") is not None
    # Only card of a suit.
    g3 = make_game(3)
    rig(g3, [[8, 9], [1], [2]])
    kinds = {o["card"]: o["kind"] for o in TC.comm_options(g3, 0)}
    assert kinds[9] == "only"
    # Dead zone: token always middle.
    g4 = make_game(3, mission=6)
    rig(g4, [[0, 8], [1], [2]])
    assert TC.apply_action(g4, 0, "comm8") is None
    assert g4["players"][0]["comm"]["kind"] == "only"


def test_distress_signal():
    g = make_game(3)
    rig(g, [[0, 36], [9], [18]])
    assert TC.apply_action(g, 0, "distress_left") is None
    assert TC.apply_action(g, 0, "pass36") is not None  # no rockets
    assert TC.apply_action(g, 0, "pass0") is None
    assert TC.apply_action(g, 1, "pass9") is None
    assert TC.apply_action(g, 2, "pass18") is None
    assert g["step"] == "trick"
    # Passed left: 0->P3, 9->P1, 18->P2.
    assert 9 in g["players"][0]["hand"]
    assert 18 in g["players"][1]["hand"]
    assert 0 in g["players"][2]["hand"]
    assert TC.apply_action(g, 0, "distress_left") is not None


def test_special_missions():
    # Mission 5: sick wins a trick -> fail.
    g = make_game(3, mission=5)
    assert g["step"] == "appoint"
    assert TC.apply_action(g, g["commander"], "appoint1") is None
    rig(g, [[0], [8], [4]])
    g["sick"] = 1
    play(g, 0, 8, 4)
    assert not g["result"]["success"]
    # Mission 9: a 1 wins a trick.
    g = make_game(3, mission=9)
    rig(g, [[0], [9], [18]])  # all lead-suit void except leader
    play(g, 0, 9, 18)
    assert g["result"]["success"]
    # Mission 13: a rocket that does not win its trick fails.
    g = make_game(3, mission=13)
    rig(g, [[36], [37], [0]])
    play(g, 36, 37, 0)
    assert not g["result"]["success"]
    # Mission 11: appointed player cannot communicate.
    g = make_game(4, mission=11)
    assert g["step"] == "appoint"
    assert TC.apply_action(g, g["commander"], "appoint2") is None
    assert g["no_comm"] == 2 and g["step"] == "tasks"
    rig(g, [[8], [7], [0, 1], [2]])
    g["no_comm"] = 2
    assert TC.comm_options(g, 2) == []


def test_two_player_jarvis():
    g = make_game(2, seed=5)
    assert len(g["players"]) == 3
    jarvis = g["players"][2]
    assert jarvis["jarvis"] and len(jarvis["slots"]) == 7
    assert all(up is not None and down is not None
               for up, down in jarvis["slots"])
    assert len(g["players"][0]["hand"]) == 13
    assert len(g["players"][1]["hand"]) == 13
    assert g["commander"] in (0, 1)
    json.dumps(g)


def test_state_for_player_privacy():
    g = make_game(4, seed=7)
    board = TC.state_for_player(g, 0)
    assert board["players"][0]["hand"] == \
        TC._sort_hand(g["players"][0]["hand"])
    for i in (1, 2, 3):
        assert "hand" not in board["players"][i]
        assert board["players"][i]["hand_count"] == 10
    # JARVIS face-up public, face-down hidden.
    g2 = make_game(2, seed=7)
    board2 = TC.state_for_player(g2, 0)
    assert board2["players"][2]["hand"]
    assert all(down is None
               for _, down in board2["players"][2]["slots"])
    assert "hand" not in board2["players"][1]


def test_npc_autoplay_completes_mission():
    for n in (2, 3, 4, 5):
        for mission in (1, 5, 9, 13, 15):
            rng = random.Random(n * 100 + mission)
            g = make_game(n, mission=mission, seed=mission,
                          npcs=n - 1)
            steps = []
            guard = 0
            while g["phase"] == "play" \
                    and g["step"] != "mission_end" and guard < 500:
                guard += 1
                TC.autoplay_npcs(g, rng=rng,
                                 on_step=lambda gg: steps.append(1))
                if g["phase"] != "play" \
                        or g["step"] == "mission_end":
                    break
                idx = TC.actor_index(g)
                act = TC._npc_choose(g, rng)
                actor = g["commander"] \
                    if g["players"][idx].get("jarvis") else idx
                assert TC.apply_action(g, actor, act, rng=rng) is None
            assert g["step"] == "mission_end" \
                or g["phase"] == "game_end", (n, mission, g["step"])
            assert steps  # replay ticks fired


def test_mission_progression_and_retry():
    g = make_game(3, mission=1)
    rig(g, [[8], [4], [0]], tasks=[(0, 4, None)])
    play(g, 8, 4, 0)
    assert TC.apply_action(g, g["commander"], "next",
                           rng=random.Random(2)) is None
    assert g["mission"] == 2 and g["phase"] == "play"
    rig(g, [[0], [4], [8]], tasks=[(0, 4, None)])
    play(g, 0, 4, 8)
    assert not g["result"]["success"]
    assert TC.apply_action(g, g["commander"], "retry",
                           rng=random.Random(2)) is None
    assert g["mission"] == 2 and g["attempts"] == 1
    # Mission 15 success ends the campaign.
    g = make_game(3, mission=15)
    rig(g, [[8], [4], [0]], tasks=[(0, 4, None)])
    play(g, 8, 4, 0)
    assert g["phase"] == "game_end" and len(g["winners"]) == 3


def test_lobby_mission_pick_and_js_links():
    g = TC.new_game(1, 111, "Human")
    assert TC.apply_action(g, 0, "mission7") is None
    assert g["mission"] == 7
    assert TC.apply_action(g, 0, "mission99") is not None
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    js = open(os.path.join(
        root, "assets/thecrew/scripts/thecrew.js")).read()
    assert "https://www.youtube.com/watch?v=AaVok8IfM_s" in js
    assert "assets/thecrew/rulebook.pdf" in js
    for endpoint in ("mygames", "game", "create", "move"):
        assert f"/api/thecrew/{endpoint}" in js
    assert os.path.getsize(os.path.join(
        root, "assets/thecrew/rulebook.pdf")) > 100000


# ------------------------------------------------------- Mission Deep Sea

def make_ds_game(n=4, mission=1, seed=1, npcs=0):
    g = TC.new_game(1, 111, "Human")
    for i in range(n - 1):
        p = TC.new_player(-10 - i if i < npcs else 200 + i,
                          f"P{i + 2}")
        if i < npcs:
            p["npc"] = True
        g["players"].append(p)
    assert TC.apply_action(g, 0, "mode_deepsea") is None
    assert TC.apply_action(g, 0, f"mission{mission}") is None
    assert TC.start_game(g, rng=random.Random(seed)) is None
    return g


def ds_task(kind, text="task", difficulty=1, **params):
    return {"id": 999, "kind": kind, "text": text,
            "params": params, "difficulty": difficulty,
            "diffs": [difficulty] * 3, "card": None,
            "token": None, "done": False, "progress": False}


def test_ds_mode_toggle():
    g = TC.new_game(1, 111, "Human")
    assert g["mode"] == "planetnine"  # back-compat default
    opts = {o["id"]: o["label"] for o in TC.pending_options(g)}
    assert "✅" in opts["mode_planetnine"]
    assert TC.apply_action(g, 0, "mission20") is not None
    assert TC.apply_action(g, 0, "mode_deepsea") is None
    assert g["mode"] == "deepsea" and g["mission"] == 1
    opts = {o["id"]: o["label"] for o in TC.pending_options(g)}
    assert "✅" in opts["mode_deepsea"]
    assert TC.apply_action(g, 0, "mission32") is None
    assert TC.apply_action(g, 0, "mission33") is not None
    assert TC.apply_action(g, 0, "mode_planetnine") is None
    assert g["mission"] == 1
    board = TC.state_for_player(g, 0)
    assert board["mode"] == "planetnine"
    assert board["max_mission"] == 15


def test_ds_task_draw_to_difficulty():
    assert len(TC.DS_TASKS) == 96
    for n in (2, 3, 4, 5):
        for mission in (1, 5, 9, 11, 17, 24, 28, 31):
            g = make_ds_game(n, mission=mission, seed=n * 31 + mission)
            target = TC.DS_MISSIONS[mission]["difficulty"]
            assert g["difficulty"] == target
            assert sum(t["difficulty"]
                       for t in g["unassigned"]) == target, \
                (n, mission)
            crew = 3 if n == 2 else n
            for t in g["unassigned"]:
                assert t["difficulty"] == t["diffs"][crew - 3]
            json.dumps(g)
    # Captain holds submarine 4 and picks first (or appoints).
    g = make_ds_game(4, mission=5, seed=3)
    assert TC.ROCKET4 in g["players"][g["commander"]]["hand"]
    assert g["current"] == g["commander"]
    assert g["step"] == "tasks"


def test_ds_task_selection_and_pass():
    # Mission 1: one task, four crew - passing is allowed but
    # the task must be assigned within the first round.
    g = make_ds_game(4, mission=1, seed=2)
    assert len(g["unassigned"]) == 1
    assert any(o["id"] == "taskpass"
               for o in TC.pending_options(g))
    for _ in range(3):
        idx = TC.actor_index(g)
        actor = g["commander"] if g["players"][idx].get("jarvis") \
            else idx
        assert TC.apply_action(g, actor, "taskpass") is None
    # Last crew member of the round may not pass.
    idx = TC.actor_index(g)
    assert TC.apply_action(g, idx, "taskpass") is not None
    tid = g["unassigned"][0]["id"]
    assert TC.apply_action(g, idx, f"dstask{tid}") is None
    assert g["step"] in ("trick", "predict")
    # Many tasks (>= crew): no passing.
    g = make_ds_game(3, mission=31, seed=4)
    if len(g["unassigned"]) >= 3:
        idx = TC.actor_index(g)
        assert TC.apply_action(g, idx, "taskpass") is not None
    # Captain-highest mission 19.
    g = make_ds_game(4, mission=19, seed=5)
    hardest = max(t["difficulty"] for t in g["unassigned"])
    easy = next((t for t in g["unassigned"]
                 if t["difficulty"] < hardest), None)
    if easy is not None:
        assert TC.apply_action(
            g, g["commander"], f"dstask{easy['id']}") is not None
    # Captain skipped, mission 25.
    g = make_ds_game(4, mission=25, seed=6)
    assert g["current"] != g["commander"]
    # One-takes-all, mission 6.
    g = make_ds_game(4, mission=6, seed=7)
    assert g["step"] == "assign_all"
    n_tasks = len(g["unassigned"])
    who = (g["commander"] + 1) % 4
    assert TC.apply_action(g, g["commander"],
                           f"appoint{who}") is None
    assert len(g["players"][who]["tasks"]) == n_tasks
    assert g["step"] in ("trick", "predict")


def test_ds_sonar_communication():
    g = make_ds_game(3, mission=5, seed=8)
    rig(g, [[0, 4, 8, 36], [1], [2]])
    g["total_tricks"] = 1
    kinds = {o["card"]: o["kind"] for o in TC.comm_options(g, 0)}
    assert kinds == {0: "lowest", 8: "highest"}
    assert TC.apply_action(g, 0, "comm36") is not None  # submarine
    assert TC.apply_action(g, 0, "comm8") is None
    assert g["players"][0]["comm"] == {"card": 8, "kind": "highest"}
    assert any("sonar" in e and "top" in e for e in g["events"])
    assert TC.apply_action(g, 0, "comm0") is not None  # once only
    # Currents (mission 9): card shown, no token position.
    g = make_ds_game(3, mission=9, seed=8)
    assert g["comm_mode"] == "currents"
    rig(g, [[0, 8], [1], [2]])
    assert TC.apply_action(g, 0, "comm8") is None
    assert g["players"][0]["comm"]["kind"] == "only"
    # Rapture (mission 11): shared pool of crew-2 tokens.
    g = make_ds_game(4, mission=11, seed=8)
    assert g["comm_mode"] == "rapture" and g["sonar_pool"] == 2
    rig(g, [[0, 8], [9, 17], [18], [27]])
    assert TC.apply_action(g, 0, "comm8") is None
    assert g["sonar_pool"] == 1
    assert TC.apply_action(g, 1, "comm17") is None
    assert g["sonar_pool"] == 0
    assert TC.comm_options(g, 2) == []
    # No communication, mission 16.
    g = make_ds_game(3, mission=16, seed=8)
    assert g["comm_mode"] == "none"
    rig(g, [[0, 8], [1], [2]])
    assert TC.comm_options(g, 0) == []


def test_ds_mission_success_and_fail():
    # Win the pink 5 task: owner wins the trick containing it.
    g = make_ds_game(3, mission=5, seed=9)
    rig(g, [[26], [22], [18]])  # pink 9 / pink 5 / pink 1
    g["players"][0]["tasks"] = [
        ds_task("win_card", "I will win the pink 5", card=22)]
    g["total_tricks"] = 1
    play(g, 26, 22, 18)
    assert g["result"]["success"]
    # Someone else wins it: fail at once.
    g = make_ds_game(3, mission=5, seed=9)
    rig(g, [[18], [22], [26]])
    g["players"][0]["tasks"] = [
        ds_task("win_card", "I will win the pink 5", card=22)]
    g["total_tricks"] = 1
    play(g, 18, 22, 26)
    assert not g["result"]["success"]
    # Win no 9s: winning a 9 fails immediately.
    g = make_ds_game(3, mission=5, seed=9)
    rig(g, [[8, 0], [4, 1], [2, 3]])
    g["players"][0]["tasks"] = [
        ds_task("win_no_value", "I will win no 9s", value=9)]
    g["total_tricks"] = 2
    play(g, 8, 4, 2)
    assert not g["result"]["success"]
    # Exactly 1 trick, judged at the end.
    g = make_ds_game(3, mission=5, seed=9)
    rig(g, [[8, 0], [4, 7], [2, 3]])
    g["players"][0]["tasks"] = [
        ds_task("tricks_exactly", "exactly 1", n=1)]
    g["total_tricks"] = 2
    play(g, 8, 4, 2)      # P1 wins trick 1
    assert g["step"] == "trick"
    play(g, 0, 7, 3)      # P2 wins trick 2
    assert g["result"]["success"]
    # Prediction task.
    g = make_ds_game(3, mission=5, seed=9)
    rig(g, [[8], [4], [2]])
    t = ds_task("prediction", "predict")
    t["prediction"] = 1
    g["players"][0]["tasks"] = [t]
    g["total_tricks"] = 1
    play(g, 8, 4, 2)
    assert g["result"]["success"]
    # No-task mission 8: two more 9s than another fails.
    g = make_ds_game(3, mission=8, seed=9)
    assert g["unassigned"] == []
    rig(g, [[8, 17], [4, 13], [2, 11]])
    g["total_tricks"] = 2
    play(g, 8, 4, 2)      # P1 wins blue 9
    assert g["step"] == "trick"
    play(g, 17, 13, 11)   # P1 wins green 9 too: 2 vs 0
    assert not g["result"]["success"]


def test_ds_distress_and_jarvis():
    g = make_ds_game(2, mission=5, seed=10)
    assert len(g["players"]) == 3
    assert g["players"][2]["name"] == "🤖 Tonoja"
    assert g["commander"] in (0, 1)
    # Distress: pass a non-submarine card, same direction.
    g = make_ds_game(3, mission=5, seed=10)
    rig(g, [[0, 36], [9], [18]])
    assert TC.apply_action(g, 0, "distress_left") is None
    assert TC.apply_action(g, 0, "pass36") is not None
    assert TC.apply_action(g, 0, "pass0") is None
    assert TC.apply_action(g, 1, "pass9") is None
    assert TC.apply_action(g, 2, "pass18") is None
    assert g["distress_ever"]


def test_ds_npc_autoplay_finishes_mission():
    for n in (2, 3, 4, 5):
        for mission in (1, 6, 8, 11, 16, 20, 25, 32):
            rng = random.Random(n * 100 + mission)
            g = make_ds_game(n, mission=mission, seed=mission,
                             npcs=n - 1)
            guard = 0
            while g["phase"] == "play" \
                    and g["step"] != "mission_end" \
                    and g["mission"] == mission and guard < 600:
                guard += 1
                TC.autoplay_npcs(g, rng=rng)
                if g["phase"] != "play" \
                        or g["step"] == "mission_end" \
                        or g["mission"] != mission:
                    break
                idx = TC.actor_index(g)
                act = TC._npc_choose(g, rng)
                actor = g["commander"] \
                    if g["players"][idx].get("jarvis") else idx
                err = TC.apply_action(g, actor, act, rng=rng)
                assert err is None, (n, mission, act, err)
            # Finished: mission_end, campaign end, or an NPC
            # captain already advanced to the next mission.
            assert g["step"] == "mission_end" \
                or g["phase"] == "game_end" \
                or g["mission"] != mission, (n, mission, g["step"])
            json.dumps(g)


def test_ds_js_links():
    root = os.path.join(os.path.dirname(__file__), "..", "..")
    js = open(os.path.join(
        root, "assets/thecrew/scripts/thecrew.js")).read()
    assert "mode_deepsea" in js and "mode_planetnine" in js
    assert "dstask" in js and "taskpass" in js
    assert "difficulty" in js and "sonar" in js

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all thecrew tests passed")
