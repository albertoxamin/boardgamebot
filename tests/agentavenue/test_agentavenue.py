import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("FLIP7_STATE", "/tmp/agentavenue-test-state.json")
import agentavenue as AA


def card(type_, art=0):
    return {"type": type_, "art": art}


def make_game(seed=7):
    g = AA.new_game(1, 10, "A")
    g["players"].append(AA.new_player(11, "B"))
    assert AA.start_game(g, rng=random.Random(seed)) is None
    return g


def test_deck_composition():
    deck = AA.build_deck(random.Random(1))
    assert len(deck) == 38
    for type_, (_, copies, _, _) in AA.AGENTS.items():
        assert sum(1 for c in deck if c["type"] == type_) == copies


def test_move_icons_from_bga_sheet():
    assert [AA.move_for("codebreaker", n) for n in (1, 2, 3)] == [0, 0, 0]
    assert [AA.move_for("daredevil", n) for n in (1, 2, 3)] == [2, 3, 0]
    assert [AA.move_for("double", n) for n in (1, 2, 3)] == [-1, 6, -1]
    assert [AA.move_for("enforcer", n) for n in (1, 2, 3)] == [1, 2, 3]
    assert [AA.move_for("saboteur", n) for n in (1, 2, 3, 4)] == \
        [-1, -1, -2, -2]
    assert [AA.move_for("sentinel", n) for n in (1, 2, 3)] == [0, 2, 6]
    assert AA.move_for("mole", 1) == -3
    assert AA.move_for("sidekick", 1) == 4


def test_setup():
    g = make_game()
    assert [p["pos"] for p in g["players"]] == [0, 7]
    assert [len(p["hand"]) for p in g["players"]] == [4, 4]
    assert len(g["deck"]) == 30
    assert g["step"] == "play"
    assert AA.actor_index(g) == g["current"]


def test_play_then_opponent_chooses_and_both_move():
    g = make_game()
    g["current"] = 0
    g["players"][0]["hand"] = [card("enforcer"), card("saboteur"),
                               card("sentinel"), card("mole")]
    assert AA.apply_action(g, 1, "play0_1") is not None  # not B's decision
    assert AA.apply_action(g, 0, "play0_1") is None
    assert g["step"] == "choose" and AA.actor_index(g) == 1
    assert len(g["players"][0]["hand"]) == 4  # drew back up
    # B recruits the face-up Enforcer (+1), A gets the Saboteur (-1).
    assert AA.apply_action(g, 1, "choose_up") is None
    assert g["players"][1]["pos"] == 8
    assert g["players"][0]["pos"] == -1
    assert g["current"] == 1 and g["step"] == "play"
    assert g["offered"] is None


def test_same_name_pair_rejected_unless_hand_all_same():
    g = make_game()
    g["current"] = 0
    g["players"][0]["hand"] = [card("enforcer", 0), card("enforcer", 1),
                               card("mole"), card("sidekick")]
    assert AA.apply_action(g, 0, "play0_1") is not None
    g["players"][0]["hand"] = [card("enforcer", i) for i in range(4)]
    assert AA.apply_action(g, 0, "play0_1") is None


def test_discard_redraw_limit():
    g = make_game()
    g["current"] = 0
    for _ in range(4):
        assert AA.apply_action(g, 0, "discard0") is None
        assert len(g["players"][0]["hand"]) == 4
    assert AA.apply_action(g, 0, "discard0") is not None
    assert g["players"][0]["discards_used"] == 4


def _force_recruit(g, current, up, down, choice):
    g["current"] = current
    g["step"] = "play"
    g["players"][current]["hand"] = [card(up), card(down),
                                     card("sentinel", 3), card("mole")]
    assert AA.apply_action(g, current, "play0_1") is None
    assert AA.apply_action(g, 1 - current, choice) is None


def test_catch_wins():
    g = make_game()
    g["players"][0]["pos"] = 6
    g["players"][1]["pos"] = 7
    # A offers Enforcer up / Sentinel down; B takes Sentinel (0, stays
    # on 7), A recruits Enforcer (+1 -> 7) and catches B.
    _force_recruit(g, 0, "enforcer", "sentinel", "choose_down")
    assert g["phase"] == "game_end"
    assert g["winners"] == ["A"]


def test_backward_into_opponent_counts_as_caught():
    g = make_game()
    g["players"][0]["pos"] = 0
    g["players"][1]["pos"] = 7
    g["players"][1]["in_play"] = [card("saboteur", 1), card("saboteur", 2)]
    # B (active) offers Saboteur up; A takes it (-1), B gets the
    # face-down Enforcer... instead make B recruit the 3rd Saboteur
    # by A taking the face-down card: B moves -2 (7->5) only, so use
    # a closer setup: B on 1, A on 0 -> B backing to -1 is behind A.
    g["players"][1]["pos"] = 1
    _force_recruit(g, 1, "enforcer", "saboteur", "choose_up")
    # A recruits Enforcer +1 (0->1), B recruits 3rd Saboteur -2 (1->-1):
    # A has caught B.
    assert g["phase"] == "game_end"
    assert g["winners"] == ["A"]


def test_three_codebreakers_win_three_daredevils_lose():
    g = make_game()
    g["players"][1]["in_play"] = [card("codebreaker", 1),
                                  card("codebreaker", 2)]
    # A offers Codebreaker up; B takes it -> 3 Codebreakers, B wins
    # even though A was the active player.
    _force_recruit(g, 0, "codebreaker", "enforcer", "choose_up")
    assert g["phase"] == "game_end" and g["winners"] == ["B"]

    g = make_game()
    g["players"][0]["in_play"] = [card("daredevil", 1), card("daredevil", 2)]
    # A offers Enforcer up / Daredevil down; B takes Enforcer, A is
    # left with the 3rd Daredevil and loses.
    _force_recruit(g, 0, "enforcer", "daredevil", "choose_up")
    assert g["phase"] == "game_end" and g["winners"] == ["B"]


def test_tie_of_end_conditions_active_player_wins():
    g = make_game()
    g["players"][0]["in_play"] = [card("codebreaker", 1),
                                  card("codebreaker", 2)]
    g["players"][1]["in_play"] = [card("codebreaker", 3),
                                  card("codebreaker", 4)]
    # A offers Codebreaker up / Codebreaker down is illegal (same
    # name, hand not all same) — use a hand of 4 Codebreakers so the
    # pair is legal; both reach 3, active player A wins the tie.
    g["current"] = 0
    g["players"][0]["hand"] = [card("codebreaker", i) for i in range(4)]
    assert AA.apply_action(g, 0, "play0_1") is None
    assert AA.apply_action(g, 1, "choose_up") is None
    assert g["phase"] == "game_end" and g["winners"] == ["A"]


def test_running_out_of_cards_closest_wins():
    g = make_game()
    g["deck"] = []
    g["players"][0]["pos"] = 3
    g["players"][1]["pos"] = 7
    g["players"][1]["hand"] = [card("mole")]
    # A plays Enforcer/Sentinel, B takes Sentinel (stays), A +1.
    # Deck empty and B has 1 card -> game ends; A is closer (gap 3
    # vs 11) and wins.
    _force_recruit(g, 0, "enforcer", "sentinel", "choose_down")
    assert g["phase"] == "game_end" and g["winners"] == ["A"]


def test_state_hides_opponent_hand_and_face_down_card():
    g = make_game()
    g["current"] = 0
    g["players"][0]["hand"] = [card("enforcer"), card("mole"),
                               card("sentinel"), card("sidekick")]
    assert AA.apply_action(g, 0, "play0_1") is None
    for_viewer_b = AA.state_for_player(g, 1)
    assert for_viewer_b["players"][0]["hand"] == []
    assert for_viewer_b["players"][0]["hand_count"] == 4
    assert for_viewer_b["offered"]["up"]["type"] == "enforcer"
    assert for_viewer_b["offered"]["down"] is None
    for_viewer_a = AA.state_for_player(g, 0)
    assert for_viewer_a["offered"]["down"]["type"] == "mole"
    spectator = AA.state_for_player(g, -1)
    assert spectator["offered"]["down"] is None
    assert spectator["players"][1]["hand"] == []
    # Pending option labels never name the face-down card.
    labels = " ".join(o["label"] for o in for_viewer_b["pending_options"])
    assert "Mole" not in labels


def test_npc_game_completes():
    for seed in range(10):
        g = AA.new_game(1, 10, "NPC A")
        g["players"][0]["npc"] = True
        g["players"].append({**AA.new_player(11, "NPC B"), "npc": True})
        assert AA.start_game(g, rng=random.Random(seed)) is None
        AA.autoplay_npcs(g, rng=random.Random(seed + 50))
        assert g["phase"] == "game_end", g["events"][-3:]
        assert g["winners"]


def test_bot_wiring():
    import bot as BOT
    assert BOT.WEB_VER == 182
    assert BOT.AGENTAVENUE_HOW_TO_PLAY_URL == \
        "https://www.youtube.com/watch?v=BrNGWU092Dc"
    sent = []
    orig = (BOT.send, BOT.send_board, BOT.edit, BOT.api)
    BOT.send = lambda *a, **k: sent.append(a) or {"ok": True}
    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 1}}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    try:
        _bot_wiring_body(BOT, sent)
    finally:
        BOT.send, BOT.send_board, BOT.edit, BOT.api = orig


def _bot_wiring_body(BOT, sent):
        state = {}
        msg = {"chat": {"id": -1001, "type": "supergroup"}}
        assert BOT.handle_agentavenue(state, msg, "/agentavenue",
                                      "/agentavenue", 10, "A")
        assert BOT.handle_agentavenue(state, msg, "/agentavenue_join_npc",
                                      "/agentavenue_join_npc", 10, "A")
        assert BOT.handle_agentavenue(state, msg, "/agentavenue_start",
                                      "/agentavenue_start", 10, "A")
        g = state["agentavenue"]["-1001"]
        assert g["phase"] == "play" and len(g["players"]) == 2
        board = BOT.agentavenue_board_json(g, 10)
        assert board["chat_id"] == -1001
        assert board["players"][1]["hand"] == []
        kb = BOT.agentavenue_keyboard(g)
        assert any("agentavenue" in str(row) or "aa:" in str(row)
                   for row in kb)


def test_turn_in_title_game_end_at_top():
    # Alberto (2026-12-18, via Solstis): turn indicator rides on
    # the page title to save vertical space, game end shows at
    # the top.  Agent Avenue had the same duplicated-title banner.
    root = Path(__file__).resolve().parents[2]
    js = (root / "assets/agentavenue/scripts"
          / "agentavenue.js").read_text()
    html = (root / "assets/shared/flip7.html").read_text()
    assert "🕵️ Agent Avenue</b>" not in js
    assert "h1.textContent = '🕵️ Agent Avenue'" in js
    assert "— ▶️ your turn" in js and "— ▶️ recruit one" in js
    turn = js.split("getElementById('aaTurn')")[1].split(
        "getElementById('aaMain')")[0]
    assert "aa-end" in turn and "wins!" in turn
    assert "agentavenue.js?v=3" in html


def test_npc_replay_frames():
    # Replay ticks: on_step fires before the first NPC decision and
    # after each one (recruit the human's offer, then play its own
    # pair), so the Mini App can tick through instead of jump-cutting.
    import copy
    g = make_game()
    g["current"] = 0
    g["players"][1]["npc"] = True
    g["players"][0]["hand"] = [card("enforcer"), card("mole"),
                               card("sentinel"), card("sidekick")]
    g["players"][1]["hand"] = [card("enforcer"), card("sentinel"),
                               card("codebreaker"), card("sidekick")]
    # Human to act: no frames at all.
    frames = []
    AA.autoplay_npcs(g, on_step=lambda gg: frames.append(
        copy.deepcopy(AA.state_for_player(gg, 0))))
    assert frames == []
    assert AA.apply_action(g, 0, "play0_1") is None
    AA.autoplay_npcs(g, rng=random.Random(3),
                     on_step=lambda gg: frames.append(
                         copy.deepcopy(AA.state_for_player(gg, 0))))
    assert len(frames) == 3
    assert frames[0]["actor"] == 1 and frames[0]["step"] == "choose"
    assert frames[0]["offered"]["up"]["type"] == "enforcer"
    assert frames[1]["actor"] == 1 and frames[1]["step"] == "play"
    assert frames[1]["offered"] is None
    assert frames[2]["actor"] == 0 and frames[2]["step"] == "choose"
    assert frames[-1] == AA.state_for_player(g, 0)
    # Frames are snapshots: later mutation does not reach back.
    g["players"][0]["pos"] = 99
    assert frames[0]["players"][0]["pos"] != 99
    root = Path(__file__).resolve().parents[2]
    js = (root / "assets/agentavenue/scripts"
          / "agentavenue.js").read_text()
    assert "r.npc_replay" in js and "AA_.replaying" in js
    assert "window.NPC_REPLAY.play" in js
