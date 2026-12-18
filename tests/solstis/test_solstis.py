import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("FLIP7_STATE", "/tmp/solstis-test-state.json")
import solstis as SO


def tile(r, c):
    return {"r": r, "c": c}


def make_game(seed=7):
    g = SO.new_game(1, 10, "A")
    g["players"].append(SO.new_player(11, "B"))
    assert SO.start_game(g, rng=random.Random(seed)) is None
    g["current"] = 0
    SO._reset_turn(g)
    return g


def test_panorama_shape_and_deck():
    # Rows top to bottom from the BGA sheet: purple 4-7, pink 3-8,
    # blue 2-9, then green/orange/red 1-10 = 48 unique tiles.
    assert [hi - lo + 1 for _, lo, hi in SO.ROWS] == [4, 6, 8, 10, 10, 10]
    deck = SO.build_deck(random.Random(1))
    assert len(deck) == 48
    assert {(t["r"], t["c"]) for t in deck} == set(SO.CELLS)
    assert len(SO.FIRES) == 9
    assert ((0, 4), (0, 5)) in SO.FIRES  # split purple 5/6 fire


def test_setup():
    g = make_game()
    assert [len(p["hand"]) for p in g["players"]] == [3, 3]
    assert len(g["deck"]) == 30
    assert len(g["display"]) == 6
    assert all(len(s) == 2 for s in g["display"])
    assert len(g["spirit_deck"]) == 14
    assert "evil" not in g["spirit_deck"]
    assert g["rainbow_supply"] == 12


def test_capture_by_row_and_column_reveals_underneath():
    g = make_game()
    g["players"][0]["hand"] = [tile(3, 0), tile(5, 9), tile(4, 4)]
    g["display"] = [[tile(2, 2), tile(3, 5)],   # same row (green)
                    [tile(1, 3), tile(5, 0)]]   # same column as green 1
    opts = {o["id"] for o in SO.pending_options(g)}
    assert "capture0_0" in opts and "capture0_1" in opts
    assert SO.apply_action(g, 1, "capture0_0") is not None
    assert SO.apply_action(g, 0, "capture0_0") is None
    p = g["players"][0]
    assert p["panorama"] == {"3,0": "land", "3,5": "land"}
    # The face-down tile under the captured one flipped up.
    assert g["display"][0] == [tile(2, 2)]
    assert len(p["hand"]) == 3          # drew at end of turn
    assert g["current"] == 1


def test_second_chance_then_rainbow():
    g = make_game()
    g["players"][0]["hand"] = [tile(0, 3), tile(5, 9), tile(4, 4)]
    g["display"] = [[tile(3, 5)], [tile(5, 0)]]
    g["deck"] = [tile(2, 8)]            # drawn: captures nothing
    assert SO.apply_action(g, 0, "play0") is None
    assert g["step"] == "rainbow"
    # Panorama empty: the rainbow may go anywhere.
    assert SO.apply_action(g, 0, "rainbow5_0") is None
    assert g["players"][0]["panorama"] == {"5,0": "rainbow"}
    assert g["rainbow_supply"] == 11
    assert g["current"] == 1


def test_second_chance_capture():
    g2 = make_game()
    g2["players"][0]["hand"] = [tile(0, 3), tile(5, 9), tile(4, 4)]
    g2["display"] = [[tile(3, 5)], [tile(5, 0)]]
    g2["deck"] = [tile(5, 5), tile(3, 2)]  # green 3 captures green 6
    assert SO.apply_action(g2, 0, "play0") is None
    assert g2["step"] == "second"
    assert SO.apply_action(g2, 0, "second_capture0") is None
    assert g2["players"][0]["panorama"] == {"3,2": "land",
                                            "3,5": "land"}
    assert g2["current"] == 1


def test_rainbow_moves_when_its_land_tile_arrives():
    g = make_game()
    p = g["players"][0]
    p["panorama"] = {"3,0": "land", "3,1": "rainbow"}
    p["hand"] = [tile(3, 1), tile(5, 9), tile(4, 4)]
    g["display"] = [[tile(3, 5)]]
    assert SO.apply_action(g, 0, "capture0_0") is None
    assert g["step"] == "rainbow_move"
    assert p["panorama"]["3,1"] == "land"
    assert SO.apply_action(g, 0, "rainbow3_2") is None
    assert p["panorama"]["3,2"] == "rainbow"
    assert g["current"] == 1


def test_rainbow_blocked_by_spirit_discards_land_tile():
    g = make_game()
    p = g["players"][0]
    p["panorama"] = {"3,0": "land", "3,1": "rainbow",
                     "4,0": "land", "4,1": "land"}
    p["spirits"] = [{"type": "bee", "r": 3, "c": 0}]
    p["hand"] = [tile(3, 1), tile(5, 9), tile(4, 4)]
    g["display"] = [[tile(3, 5)]]
    assert SO.apply_action(g, 0, "capture0_0") is None
    assert p["panorama"]["3,1"] == "rainbow"   # land tile discarded
    assert g["current"] == 1


def _square_game():
    g = make_game()
    p = g["players"][0]
    p["panorama"] = {"3,0": "land", "3,1": "land", "4,0": "land"}
    p["hand"] = [tile(4, 1), tile(5, 9), tile(5, 8)]
    g["display"] = [[tile(4, 5)]]
    assert SO.apply_action(g, 0, "capture0_0") is None
    assert g["step"] == "spirit"
    return g


def test_spirit_draw_two_pick_one_other_face_up():
    g = _square_game()
    g["spirit_deck"] = ["wolf", "marmot", "bee"]
    assert SO.apply_action(g, 0, "spirit_draw") is None
    assert g["step"] == "spirit_pick"
    assert g["drawn_spirits"] == ["bee", "marmot"]
    # Meet the Marmot: another full turn for A.
    assert SO.apply_action(g, 0, "spirit_pick1_3_0") is None
    assert g["players"][0]["spirits"][0]["type"] == "marmot"
    assert g["spirit_faceup"] == ["bee"]
    assert g["current"] == 0 and g["step"] == "play"


def test_spirit_face_up_and_fish_rainbow():
    g = _square_game()
    g["spirit_faceup"] = ["fish"]
    assert SO.apply_action(g, 0, "spirit_faceup0_3_0") is None
    assert g["step"] == "rainbow"
    assert SO.apply_action(g, 0, "rainbow3_2") is None
    assert g["players"][0]["panorama"]["3,2"] == "rainbow"
    assert g["current"] == 1


def test_deer_and_beetle_effects():
    g = _square_game()
    g["spirit_faceup"] = ["deer"]
    hand_before = len(g["players"][0]["hand"])
    assert SO.apply_action(g, 0, "spirit_faceup0_3_0") is None
    assert g["step"] == "deer"
    assert SO.apply_action(g, 0, "deer0") is None
    # Hand tile added, then drew 2 at end of turn.
    assert len(g["players"][0]["hand"]) == hand_before + 1
    assert g["current"] == 1

    g = _square_game()
    g["display"] = [[tile(5, 5)]]
    g["spirit_faceup"] = ["beetle"]
    assert SO.apply_action(g, 0, "spirit_faceup0_3_0") is None
    assert g["step"] == "beetle"
    opts = [o["id"] for o in SO.pending_options(g)]
    assert opts and SO.apply_action(g, 0, opts[0]) is None
    assert g["current"] == 1


def test_scoring_biggest_fires_and_blue_spirits():
    p = SO.new_player(1, "A")
    # Column 4 (index 3) from purple down to red: purple 4 fire lit,
    # plus pink 3 (fire, connected via blue/green...) build a path.
    p["panorama"] = {
        "0,3": "land", "1,3": "land", "2,3": "land", "3,3": "land",
        "4,3": "land", "5,3": "land",          # lit purple-4 fire
        "0,4": "land",                          # purple 5, connected
        "2,1": "land",                          # blue 2 fire, isolated
        "5,9": "rainbow",                       # isolated rainbow
    }
    p["spirits"] = [{"type": "moth", "r": 0, "c": 3},
                    {"type": "ladybug", "r": 2, "c": 1},
                    {"type": "wolf", "r": 3, "c": 3},
                    {"type": "frog", "r": 4, "c": 3},
                    {"type": "fish", "r": 1, "c": 3},
                    {"type": "bee", "r": 0, "c": 4}]
    s = SO.score_player(p)
    assert s["biggest"] == 7          # column + purple 5 (land only)
    # Fires present: purple4, purple5, blue2 = 3 (split needs
    # purple 6 too); lit: purple4 + purple5 = 2.
    assert s["fires_present"] == 3 and s["fires"] == 2
    # Spirits: 6 base + moth 2 + ladybug 1 + wolf 3 sections
    # + frog 1 + bee 1 plain = 14.
    assert s["spirits"] == 14
    assert s["total"] == 7 + 2 + 14


def test_split_fire_needs_both_tiles():
    p = SO.new_player(1, "A")
    p["panorama"] = {"0,4": "land", "1,4": "land", "2,4": "land",
                     "3,4": "land", "4,4": "land", "5,4": "land"}
    s = SO.score_player(p)
    assert s["fires_present"] == 1 and s["fires"] == 1  # purple 5 only
    p["panorama"]["0,5"] = "land"
    s = SO.score_player(p)
    assert s["fires_present"] == 3 and s["fires"] == 3


def test_endgame_passes_and_squirrel():
    g = make_game()
    g["deck"] = []
    g["display"] = [[tile(3, 5)]]
    g["players"][0]["hand"] = [tile(0, 3)]     # captures nothing
    g["players"][1]["hand"] = [tile(5, 5)]     # captures green 6? no:
    g["players"][1]["hand"] = [tile(0, 5)]     # purple 6, column 5 yes
    g["players"][1]["spirits"] = [{"type": "squirrel", "r": 3, "c": 0}]
    # A cannot capture at turn start... simulate via finish of B turn:
    g["current"] = 1
    assert SO.apply_action(g, 1, "capture0_0") is None
    # Deck empty, A still cannot capture, B hand empty: both pass.
    assert g["phase"] == "game_end"
    assert g["scores"] is not None and g["winners"]


def test_state_hides_hands_and_options():
    g = make_game()
    g["players"][0]["hand"] = [tile(0, 3), tile(5, 9), tile(4, 4)]
    for_b = SO.state_for_player(g, 1)
    assert for_b["players"][0]["hand"] == []
    assert for_b["players"][0]["hand_count"] == 3
    assert for_b["pending_options"] == []     # would leak A's hand
    assert for_b["display"][0]["tile"] is not None
    assert "under" in for_b["display"][0]
    for_a = SO.state_for_player(g, 0)
    assert len(for_a["players"][0]["hand"]) == 3
    assert for_a["pending_options"]
    labels = " ".join(o["label"] for o in for_a["pending_options"])
    assert "purple" not in labels and "red 10" not in labels


def test_npc_game_completes_and_tiles_conserved():
    for seed in range(10):
        g = SO.new_game(1, 10, "NPC A")
        g["players"][0]["npc"] = True
        g["players"].append({**SO.new_player(11, "NPC B"),
                             "npc": True})
        assert SO.start_game(g, rng=random.Random(seed)) is None
        SO.autoplay_npcs(g, rng=random.Random(seed + 50))
        assert g["phase"] == "game_end", g["events"][-3:]
        assert g["winners"]
        rainbows = sum(1 for p in g["players"]
                       for v in p["panorama"].values()
                       if v == "rainbow")
        assert rainbows + g["rainbow_supply"] == 12


def test_bot_wiring():
    import bot as BOT
    assert BOT.WEB_VER == 170
    sent = []
    orig = (BOT.send, BOT.send_board, BOT.edit, BOT.api)
    BOT.send = lambda *a, **k: sent.append(a) or {"ok": True}
    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 1}}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    try:
        state = {}
        msg = {"chat": {"id": -1001, "type": "supergroup"}}
        assert BOT.handle_solstis(state, msg, "/solstis",
                                  "/solstis", 10, "A")
        assert BOT.handle_solstis(state, msg, "/solstis_join_npc",
                                  "/solstis_join_npc", 10, "A")
        assert BOT.handle_solstis(state, msg, "/solstis_start",
                                  "/solstis_start", 10, "A")
        g = state["solstis"]["-1001"]
        assert g["phase"] == "play" and len(g["players"]) == 2
        board = BOT.solstis_board_json(g, 10)
        assert board["chat_id"] == -1001
        assert board["players"][1]["hand"] == []
        # Chat keyboard carries no capture options (private hands).
        kb = BOT.solstis_keyboard(g)
        assert "capture" not in str(kb)
        assert BOT.guide_payload("solstis")["ok"]
    finally:
        BOT.send, BOT.send_board, BOT.edit, BOT.api = orig


def test_rulebook_saved_and_button_links_it():
    # FB-0283: Annalisa's Solstis rulebook is saved in assets, and the
    # generic 📖 rulebook button (assets/<dir>/rulebook.pdf, dir from
    # the panelKeys map in flip7.js) points at it.
    root = Path(__file__).resolve().parents[2]
    rb = root / "assets" / "solstis" / "rulebook.pdf"
    assert rb.read_bytes()[:5] == b"%PDF-"
    assert rb.stat().st_size > 1000000
    js = (root / "assets" / "shared" / "scripts" / "flip7.js").read_text(
        encoding="utf-8")
    assert "solstis:'solstis'" in js
    assert "assets/'+dir+'/rulebook.pdf" in js


def test_no_match_ghost_slot_and_animations():
    # FB-0284 (Alberto): animations were missing, and when a hand
    # tile could not match anything the only interaction was a
    # button below the board.  The no-match play is now a pulsing
    # ghost slot at the end of the display row (tap the tile, tap
    # the ghost where it lands), captures fly into the panorama,
    # and newly placed/revealed/drawn tiles animate in.
    root = Path(__file__).resolve().parents[2]
    js = (root / "assets" / "solstis" / "scripts"
          / "solstis.js").read_text(encoding="utf-8")
    html = (root / "assets" / "shared" / "flip7.html").read_text(
        encoding="utf-8")
    assert "so-ghost" in js and "play here" in js
    assert 'data-so-act="play${SO_.selHand}"' in js
    # No button for the no-match play any more.
    assert "so-actbtn\" data-so-act=\"play" not in js
    assert "nothing matches the display" in js
    # Fly-to-panorama + entrance animations, diffed per render.
    assert "soAnimatedMove" in js and "soFly" in js
    assert "soSnapshot" in js and "so-anim-in" in js
    assert "so-anim-flip" in js and "so-anim-draw" in js
    for kf in ("sopopin", "soflipin", "sodrawin", "soghostpulse",
               "sotargetpulse"):
        assert "@keyframes " + kf in html
    assert "solstis.js?v=4" in html


def test_completed_square_spirit_encounter_is_visible():
    # FB-0285 (Alberto): "when i complete a 2x2 should i get a
    # spirit?"  Yes -- rulebook: a square of 4 tiles lets you draw
    # 2 Spirits, meet 1 in the middle of the square (other stays
    # face up), or take a face-up one; one Spirit per turn.  The
    # encounter was easy to miss: the square only highlighted
    # after picking a Spirit and drawing was a button below the
    # board.  Now the completed square pulses immediately and the
    # face-down Spirit pile is the tap-to-draw control.
    g = _square_game()
    assert g["step"] == "spirit"
    assert SO._new_squares(g, g["players"][0]) == [(3, 0)]
    state = SO.state_for_player(g, 0)
    assert state["new_squares"] == [[3, 0]]
    root = Path(__file__).resolve().parents[2]
    js = (root / "assets" / "solstis" / "scripts"
          / "solstis.js").read_text(encoding="utf-8")
    html = (root / "assets" / "shared" / "flip7.html").read_text(
        encoding="utf-8")
    assert "so-square-done" in js and ".so-square-done" in html
    assert "You completed a 2×2 square" in js
    assert 'data-so-act="spirit_draw"' in js
    assert "tap to draw 2" in js
    # No draw button below the board any more.
    assert 'so-actbtn" data-so-act="spirit_draw"' not in js


def test_game_end_at_top_and_less_redundancy():
    # Alberto (2026-12-18): "when the game ends show it at the
    # top. And make the ui have less redundancy".  The winner +
    # final scores now render in the top banner (soTurn), the
    # display/supplies disappear at game end, instructions live
    # in one hint line under the banner (headings are short
    # labels), and the four score pills collapse into one.
    root = Path(__file__).resolve().parents[2]
    js = (root / "assets" / "solstis" / "scripts"
          / "solstis.js").read_text(encoding="utf-8")
    html = (root / "assets" / "shared" / "flip7.html").read_text(
        encoding="utf-8")
    # Game end in the top banner, not in the actions below.
    turn = js.split("getElementById('soTurn')")[1].split(
        "getElementById('soMain')")[0]
    assert "so-end" in turn and "wins!" in turn
    actions = js.split("let html = '';")[1].split(
        "getElementById('soActions')")[0]
    assert "wins!" not in actions and "so-hint" not in actions
    assert ".so-end,.aa-end,.kn-end,.yz-end{" in html
    # No display/supplies once the game is over.
    assert "if (b.phase !== 'play') return '';" in js
    # One hint at the top; headings are short labels.
    assert "function soHint(b)" in js
    assert "soHint(b) + soBoard(b)" in js
    assert "🏔️ Display</div>" in js
    assert "capture by matching" not in js
    assert "🖐 Your hand</div>" in js
    # One combined score pill.
    assert js.count("so-pill") == 1
    # The page header already says Solstis; the board banner must
    # not repeat it (Alberto: "There is still solstis twice").
    assert "🏔️ Solstis</b>" not in js
    # Turn indicator rides on the page title, no banner row.
    assert "h1.textContent = '🏔️ Solstis'" in js
    assert "— ▶️ your turn" in js
