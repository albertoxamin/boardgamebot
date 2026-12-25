import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import artichokes as A


def card(v, i=None):
    return {"id": i if i is not None else random.randrange(1, 10**6), "v": v}


def mk(n=3, seed=7):
    random.seed(seed)
    g = A.new_game(-100, 1, "Ada")
    for i in range(2, n + 1):
        g["players"].append(A.new_player(i, "P" + str(i)))
    ev = []
    assert A.start_game(g, ev) is None
    assert g["phase"] == "harvest"
    return g, ev


def set_hand(g, idx, values):
    g["players"][idx]["hand"] = [card(v, 1000 + idx * 100 + k) for k, v in enumerate(values)]


def ids(values_start, n):
    return list(range(values_start, values_start + n))


def test_setup_counts():
    g, ev = mk(4)
    assert len(g["garden_row"]) == 5
    assert len(g["garden_stack"]) == 55
    assert g["compost"] == []
    assert g["phase"] == "harvest"
    assert 0 <= g["current_index"] < 4
    for p in g["players"]:
        assert len(p["hand"]) == 5
        assert len(p["deck"]) == 5
        assert all(c["v"] == "artichoke" for c in p["hand"] + p["deck"])
        assert p["discard"] == []
    json.dumps(g)


def test_card_descriptions():
    for v in A.VEGGIES + (A.ARTICHOKE,):
        assert A.card_desc({"v": v})
    assert "reveal a random card" in A.card_desc({"v": "beet"})
    assert "pass two cards" in A.card_desc({"v": "eggplant"})
    assert "Don't break my heart!" in A.card_desc({"v": "artichoke"})


def test_artichoke_counts_hidden_from_opponents_and_chat():
    # Hands are hidden in the real game: only the viewer learns their
    # own Artichoke count. Opponents, NPC seats and spectators get no
    # count in board_json, and public chat text shows none either.
    # Hand size stays public (the card-back fan needs it).
    import bot
    g, ev = mk(3)
    set_hand(g, 0, ["artichoke", "artichoke", "carrot"])
    set_hand(g, 1, ["pepper", "artichoke"])
    set_hand(g, 2, ["artichoke", "artichoke", "artichoke", "beet"])
    g["players"][2]["npc"] = True
    for viewer_idx in (0, 1):
        board = bot.artichokes_board_json(
            g, g["players"][viewer_idx]["user_id"])
        for i, entry in enumerate(board["players"]):
            assert entry["hand_count"] == len(g["players"][i]["hand"])
            if i == viewer_idx:
                assert entry["artichokes"] == A.artichokes(g["players"][i])
                assert "my_hand" in entry
            else:
                assert "artichokes" not in entry, (viewer_idx, i)
                assert "my_hand" not in entry
    for spectator in (None, 999999):
        board = bot._artichokes_board_json(g, spectator)
        assert all("artichokes" not in e for e in board["players"])
        assert all("my_hand" not in e for e in board["players"])
    text = bot.artichokes_board_text(g)
    assert "🥬 2" not in text
    assert "🥬 1" not in text
    assert "🥬 3" not in text
    assert "hand 3" in text and "hand 2" in text and "hand 4" in text


def test_eggplant_pending_hides_other_hands():
    import bot
    g, ev = mk(3)
    g["chat_id"] = -100
    g["phase"] = "play"
    set_hand(g, 0, ["carrot", "beet", "peas"])
    set_hand(g, 1, ["corn", "potato", "leek"])
    ids = [c["id"] for c in g["players"][1]["hand"]]
    g["pending"] = {"kind": "eggplant", "order": [0, 1, 2], "pos": 1,
                    "answers": {}, "by": 1,
                    "options": [{"v": i, "label": A.card_label(c)}
                                for i, c in zip(ids, g["players"][1]["hand"])],
                    "prompt": "Pass up to two cards to P3."}
    other = bot.artichokes_board_json(g, g["players"][2]["user_id"])
    assert other["pending"]["options"] == []
    chooser = bot.artichokes_board_json(g, g["players"][1]["user_id"])
    assert [o["v"] for o in chooser["pending"]["options"]] == ids
    text = bot.artichokes_board_text(g)
    assert "hand:" not in text
    lines = text.splitlines()
    tail = "\n".join(lines[next(i for i, l in enumerate(lines) if "Pass privately" in l):])
    for o in g["pending"]["options"]:
        assert o["label"] not in tail
    kb = bot.artichokes_keyboard(g) or []
    buttons = [b for row in kb for b in row]
    assert all(o["label"] not in [b["text"] for b in buttons]
               for o in g["pending"]["options"])


def test_row_reshuffle_four_of_a_kind():
    g, ev = mk(2)
    g["garden_row"] = [card("pepper", i) for i in range(4)] + [card("beet", 90)]
    before = len(g["garden_stack"])
    A.replenish_row(g, ev)
    assert len(g["garden_row"]) == 5
    assert any("reshuffled" in e for e in ev)
    counts = {}
    for c in g["garden_row"]:
        counts[c["v"]] = counts.get(c["v"], 0) + 1
    assert max(counts.values()) < 4
    assert len(g["garden_stack"]) == before


def test_harvest_and_end_turn():
    g, ev = mk()
    idx = g["current_index"]
    nxt = (idx + 1) % len(g["players"])
    assert A.end_turn(g, idx, ev) == "you cannot end your turn now"
    assert A.harvest(g, nxt, 0, ev) == "not your turn"
    assert A.harvest(g, idx, 99, ev) == "pick a garden row card"
    taken = g["garden_row"][2]
    assert A.harvest(g, idx, 2, ev) is None
    assert taken in g["players"][idx]["hand"]
    assert len(g["garden_row"]) == 4
    assert g["phase"] == "play"
    assert A.end_turn(g, nxt, ev) == "not your turn"
    assert A.end_turn(g, idx, ev) is None
    # FB-0360/FB-0362: the refreshed hand must not leak into the
    # public chat/log events - count only, never the card names.
    assert any("refreshed their hand (5 cards)" in e for e in ev)
    assert not any("refreshed to" in e for e in ev)
    for c in g["players"][idx]["hand"]:
        assert A.card_label(c) not in " ".join(
            e for e in ev if "refreshed" in e)
    assert len(g["players"][idx]["hand"]) == 5
    assert g["current_index"] == nxt
    assert g["round"] == 2
    assert g["phase"] == "harvest"


def test_broccoli_and_carrot():
    g, ev = mk()
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["broccoli", "pepper"] + ["artichoke"] * 3)
    b = g["players"][idx]["hand"][0]["id"]
    assert A.playable(g, idx) == [b]
    assert A.do_play(g, idx, b, ev) is None
    assert sum(c["v"] == "artichoke" for c in g["compost"]) == 1
    assert any(c["v"] == "broccoli" for c in g["players"][idx]["discard"])

    g["players"][idx]["discard"] = []
    set_hand(g, idx, ["carrot", "pepper"] + ["artichoke"] * 2)
    carrot = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, carrot, ev) is None
    assert g["play_done"] is True
    assert sum(c["v"] == "artichoke" for c in g["compost"]) == 3
    assert any(c["v"] == "carrot" for c in g["compost"])
    other = card("pepper")
    g["players"][idx]["hand"].append(other)
    assert A.do_play(g, idx, other["id"], ev) == "Carrot was your only play action"
    assert A.end_turn(g, idx, ev) is None


def test_corn():
    g, ev = mk()
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["corn", "artichoke"])
    corn, art = [c["id"] for c in g["players"][idx]["hand"]]
    assert A.do_play(g, idx, corn, ev) is None
    assert g["pending"]["kind"] == "corn"
    assert A.do_play(g, idx, art, ev) == "finish the current action first"
    assert A.apply_choice(g, (idx + 1) % 3, 0, ev) == "not your choice"
    chosen = g["garden_row"][1]
    assert A.apply_choice(g, idx, 1, ev) is None
    assert g["players"][idx]["deck"][0]["id"] == chosen["id"]
    assert any(c["id"] == art for c in g["players"][idx]["discard"])
    assert any(c["id"] == corn for c in g["players"][idx]["discard"])
    assert g["pending"] is None


def test_beet_swap_and_double_compost():
    g, ev = mk()
    idx = g["current_index"]
    target = (idx + 1) % 3
    g["phase"] = "play"
    set_hand(g, idx, ["beet", "artichoke", "pepper"])
    set_hand(g, target, ["artichoke", "artichoke", "corn"])
    beet = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, beet, ev) is None
    assert g["pending"]["kind"] == "beet"
    g["players"][idx]["hand"] = [card("artichoke", 500)]
    g["players"][target]["hand"] = [card("artichoke", 501)]
    assert A.apply_choice(g, idx, target, ev) is None
    assert g["pending"] is None
    assert len(g["compost"]) == 2
    assert g["phase"] == "harvest"
    assert any("auto-skipped" in e for e in ev)
    assert g["players"][target]["hand"] == []


def test_eggplant_passing():
    g, ev = mk(4)
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["eggplant", "artichoke", "pepper", "corn"])
    for j in range(4):
        if j != idx:
            set_hand(g, j, ["artichoke", "peas", "potato"])
    eg = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, eg, ev) is None
    before = [len(p["hand"]) for p in g["players"]]
    pend = g["pending"]
    assert pend["kind"] == "eggplant"
    assert pend["prompt"].startswith("Pass two cards")
    assert sum(c["v"] == "artichoke" for c in g["compost"]) == 1
    for _ in range(4):
        who = g["pending"]["by"]
        ids = [c["id"] for c in g["players"][who]["hand"]]
        assert A.apply_choice(g, who, ids[:1], ev) == "choose the right number of cards"
        choose = ids[:2]
        assert A.apply_choice(g, who, choose, ev) is None
    assert g["pending"] is None
    after = [len(p["hand"]) for p in g["players"]]
    assert after == [before[j] - min(2, before[j]) + min(2, before[(j - 1) % 4]) for j in range(4)]


def test_leek():
    g, ev = mk()
    idx = g["current_index"]
    target = (idx + 1) % 3
    g["phase"] = "play"
    set_hand(g, idx, ["leek", "artichoke"])
    top = card("pepper", 777)
    g["players"][target]["deck"] = [card("artichoke"), top]
    leek = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, leek, ev) is None
    assert A.apply_choice(g, idx, target, ev) is None
    assert g["pending"]["kind"] == "leek"
    assert g["pending"]["revealed"]["id"] == top["id"]
    assert A.apply_choice(g, idx, "hand", ev) is None
    assert top in g["players"][idx]["hand"]
    assert g["pending"] is None


def test_leek_discard_and_reshuffle():
    g, ev = mk()
    idx = g["current_index"]
    target = (idx + 1) % 3
    g["phase"] = "play"
    set_hand(g, idx, ["leek"])
    g["players"][target]["deck"] = []
    g["players"][target]["discard"] = [card("potato")]
    lk = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, lk, ev) is None
    assert A.apply_choice(g, idx, target, ev) is None
    assert g["pending"]["revealed"] is not None
    assert A.apply_choice(g, idx, "discard", ev) is None
    assert g["pending"] is None


def test_onion():
    g, ev = mk()
    idx = g["current_index"]
    target = (idx + 2) % 3
    g["phase"] = "play"
    set_hand(g, idx, ["onion", "artichoke"])
    onion = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, onion, ev) is None
    assert sum(c["v"] == "artichoke" for c in g["compost"]) == 1
    assert A.apply_choice(g, idx, target, ev) is None
    assert any(c["id"] == onion for c in g["players"][target]["discard"])
    assert g["pending"] is None


def test_pepper():
    g, ev = mk()
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["pepper"])
    old = card("beet", 812)
    g["players"][idx]["discard"] = [old]
    pp = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, pp, ev) is None
    assert A.apply_choice(g, idx, 999, ev) == "invalid choice"
    assert A.apply_choice(g, idx, old["id"], ev) is None
    assert g["players"][idx]["deck"][0]["id"] == old["id"]
    assert g["pending"] is None


def test_peas():
    g, ev = mk()
    idx = g["current_index"]
    target = (idx + 1) % 3
    g["phase"] = "play"
    set_hand(g, idx, ["peas"])
    g["garden_stack"] = [card("beet", 601), card("corn", 602)]
    ps = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, ps, ev) is None
    assert g["pending"]["kind"] == "peas"
    assert len(g["pending"]["revealed"]) == 2
    assert A.apply_choice(g, idx, target, ev) is None
    assert A.apply_choice(g, idx, 601, ev) is None
    assert 601 in [c["id"] for c in g["players"][idx]["discard"]]
    assert 602 in [c["id"] for c in g["players"][target]["discard"]]
    assert g["pending"] is None
    assert g["garden_stack"] == []


def test_peas_pending_revealed_cards_have_names_and_descriptions():
    # FB-0088: the Peas pending choice must carry both revealed cards, each
    # with a name and a description from the engine's card definitions, so
    # the chooser can see what both cards do before picking a recipient.
    g, ev = mk()
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["peas"])
    g["garden_stack"] = [card("beet", 601), card("corn", 602)]
    ps = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, ps, ev) is None
    pend = g["pending"]
    assert pend["kind"] == "peas"
    assert [c["v"] for c in pend["revealed"]] == ["corn", "beet"]
    for c in pend["revealed"]:
        assert A.card_name(c)
        assert A.card_desc(c)
    assert "Reveal two cards" in A.card_desc({"v": "peas"})


def test_peas_pending_board_json_includes_revealed_cards():
    # FB-0088: the Mini App board JSON must expose the revealed cards (with
    # name and description) in the pending object, for both Peas stages.
    import bot
    g, ev = mk()
    idx = g["current_index"]
    target = (idx + 1) % 3
    g["phase"] = "play"
    set_hand(g, idx, ["peas"])
    g["garden_stack"] = [card("beet", 601), card("corn", 602)]
    ps = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, ps, ev) is None
    viewer = g["players"][idx]["user_id"]
    board = bot.artichokes_board_json(g, viewer)
    revealed = board["pending"].get("revealed") or []
    assert [c["v"] for c in revealed] == ["corn", "beet"]
    for c in revealed:
        assert c["name"] == A.card_name(c)
        assert c["desc"] == A.card_desc(c) and c["desc"]
    # Second stage (choose which card you keep): revealed cards still shown.
    assert A.apply_choice(g, idx, target, ev) is None
    board = bot.artichokes_board_json(g, viewer)
    assert [c["v"] for c in board["pending"].get("revealed") or []] == ["corn", "beet"]


def test_potato():
    g, ev = mk()
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["potato", "pepper"])
    potato = g["players"][idx]["hand"][0]["id"]
    g["players"][idx]["deck"] = [card("artichoke", 701)]
    assert A.do_play(g, idx, potato, ev) is None
    assert any(c["id"] == 701 for c in g["compost"])
    assert any(c["id"] == potato for c in g["players"][idx]["discard"])

    g["players"][idx]["deck"] = []
    g["players"][idx]["discard"] = [card("beet", 702)]
    set_hand(g, idx, ["potato", "pepper"])
    potato2 = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, potato2, ev) is None
    assert any(c["id"] == 702 for c in g["players"][idx]["discard"])


def test_requirements_and_playable():
    g, ev = mk()
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["artichoke", "broccoli", "carrot", "corn", "pepper", "potato", "peas"])
    g["garden_stack"] = []
    g["garden_row"] = []
    g["players"][idx]["deck"] = []
    g["players"][idx]["discard"] = []
    assert A.playable(g, idx) == []
    assert A.do_play(g, idx, g["players"][idx]["hand"][0]["id"], ev) == "you cannot play an Artichoke"
    g["garden_stack"] = [card("beet")]
    g["garden_row"] = [card("peas")]
    g["players"][idx]["discard"] = [card("beet")]
    assert set(A.playable(g, idx)) == {c["id"] for c in g["players"][idx]["hand"] if c["v"] in ("corn", "pepper", "potato", "peas")}


def test_auto_skip_after_last_vegetable():
    g, ev = mk()
    idx = g["current_index"]
    nxt = (idx + 1) % len(g["players"])
    g["phase"] = "play"
    set_hand(g, idx, ["broccoli"] + ["artichoke"] * 3)
    broccoli = g["players"][idx]["hand"][0]["id"]
    assert A.has_vegetables(g, idx) is True
    assert A.do_play(g, idx, broccoli, ev) is None
    assert g["phase"] == "harvest"
    assert g["current_index"] == nxt
    assert any("auto-skipped" in e for e in ev)


def test_auto_skip_waits_for_pending():
    g, ev = mk()
    idx = g["current_index"]
    nxt = (idx + 1) % len(g["players"])
    g["phase"] = "play"
    set_hand(g, idx, ["corn", "artichoke"])
    corn = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, corn, ev) is None
    assert g["phase"] == "play"
    assert g["pending"] is not None
    assert not any("auto-skipped" in e for e in ev)
    choice = g["pending"]["options"][0]["v"]
    assert A.apply_choice(g, idx, choice, ev) is None
    assert g["pending"] is None
    assert g["phase"] == "harvest"
    assert g["current_index"] == nxt
    assert any("auto-skipped" in e for e in ev)


def test_no_auto_skip_while_vegetable_remains():
    g, ev = mk()
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["broccoli", "pepper"] + ["artichoke"] * 3)
    broccoli = g["players"][idx]["hand"][0]["id"]
    assert A.do_play(g, idx, broccoli, ev) is None
    assert A.has_vegetables(g, idx) is True
    assert g["phase"] == "play"
    assert g["current_index"] == idx
    assert not any("auto-skipped" in e for e in ev)


def test_win_only_at_refill():
    g, ev = mk()
    idx = g["current_index"]
    g["phase"] = "play"
    set_hand(g, idx, ["beet", "corn", "peas"])
    assert any(c["v"] != "artichoke" for c in g["players"][idx]["hand"])
    assert A.end_turn(g, idx, ev) is None
    assert g["phase"] == "harvest"
    g["current_index"] = idx
    g["phase"] = "play"
    g["players"][idx]["hand"] = [card("potato")]
    g["players"][idx]["deck"] = [card("pepper")]
    assert A.end_turn(g, idx, ev) is None
    assert g["phase"] == "game_end"
    assert g["winner_id"] == g["players"][idx]["user_id"]
    assert any("ABANDON ALL ARTICHOKES" in e for e in ev)


def resolve_pending(g, ev):
    pend = g["pending"]
    who = pend.get("by")
    if pend["kind"] == "eggplant":
        who = pend["order"][pend["pos"]]
        choice = [c["id"] for c in g["players"][who]["hand"]][:2]
    elif pend["kind"] in ("leek", "peas") and ("revealed" in pend or "target" in pend):
        choice = "hand" if pend["kind"] == "leek" else pend["options"][0]["v"]
    else:
        choice = pend["options"][0]["v"]
    err = A.apply_choice(g, who, choice, ev)
    assert err is None, err


def test_full_random_games():
    for n in (2, 3, 4):
        for seed in range(6):
            random.seed(1000 + seed * 10 + n)
            g = A.new_game(-100, 1, "A")
            for i in range(2, n + 1):
                g["players"].append(A.new_player(i, "P" + str(i)))
            ev = []
            assert A.start_game(g, ev) is None
            turns = 0
            while g["phase"] != "game_end" and turns < 500:
                turns += 1
                idx = g["current_index"]
                if g["phase"] == "harvest":
                    if g["garden_row"]:
                        assert A.harvest(g, idx, random.randrange(len(g["garden_row"])), ev) is None
                    else:
                        assert A.skip_harvest(g, idx, ev) is None
                while g["pending"] is not None:
                    resolve_pending(g, ev)
                if g["phase"] == "play":
                    for _ in range(8):
                        opts = A.playable(g, idx)
                        if not opts:
                            break
                        assert A.do_play(g, idx, random.choice(opts), ev) is None
                        while g["pending"] is not None:
                            resolve_pending(g, ev)
                        if g["play_done"]:
                            break
                    if g["phase"] == "play" and g["current_index"] == idx:
                        assert A.end_turn(g, idx, ev) is None
            assert g["phase"] == "game_end", (n, seed, turns)
            assert g["winner_id"] is not None
            json.dumps(g)


def test_lobby_has_how_to_play_button():
    # FB-0080: the Abandon All Artichokes lobby has a "🎥 How to play" button
    # that opens the how-to-play video, both on the Telegram board and in the
    # Mini App lobby.
    import bot as BOT

    g = A.new_game(-1004393094474, 1, "Alice")
    kb = BOT.artichokes_keyboard(g)
    flat = [b for row in kb for b in row]
    howto = [b for b in flat if b.get("text") == "🎥 How to play"]
    assert len(howto) == 1
    assert howto[0].get("url") == BOT.AT_HOW_TO_PLAY_URL
    assert "youtu.be/WP1hqBnqAiY" in howto[0]["url"]
    js = open(os.path.join(ROOT, "assets", "artichokes", "scripts", "artichokes.js")).read()
    assert "AT_HOW_TO_PLAY_URL" in js
    assert "youtu.be/WP1hqBnqAiY" in js
    assert "openLink" in js
    assert "atHowTo" in js


def test_artichokes_cards_not_crushed_by_altay_css():
    # FB-0175: the Artichokes Mini App showed no cards — Altay's global
    # `.atcard` rule (62x87, Altay sprite background, later in flip7.html)
    # overrode Artichokes' own `.atcard` (140x210), so every card rendered
    # as an illegible sliver with the name/desc bars covering the art.
    # Altay's rules must be scoped to #altay; the unscoped `.atcard` left
    # must be Artichokes' own 140x210 one.
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    # No unscoped rule may set .atcard/.atrow: Altay's global `.atcard`
    # (62x87) once overrode Artichokes' own `.atcard` (140x210). The
    # Artichokes rules (.atcard 140x210, .atcard.clickable, .atcard.atsel)
    # are the only unscoped ones allowed.
    for line in html.splitlines():
        stripped = line.strip()
        if "{" not in stripped:
            continue
        selectors = stripped.split("{", 1)[0].split(",")
        for sel in selectors:
            sel = sel.strip()
            if sel == ".atcard" and "width:62px" in stripped:
                raise AssertionError(f"unscoped Altay .atcard rule still present: {stripped[:80]}")
            if sel in (".atcard.atclick", ".atrow") or sel.startswith(".atcard.atclick:"):
                raise AssertionError(f"unscoped Altay rule still present: {stripped[:80]}")
    assert ".atcard{width:140px;height:210px" in html
    assert "#altay .atcard{width:62px;height:87px" in html
    assert ".athandcard{width:126px;height:189px" in html
    js = open(os.path.join(ROOT, "assets", "artichokes", "scripts", "artichokes.js")).read()
    assert "artichokes_cards/'" in js
    import bot as BOT
    assert BOT.WEB_VER >= 200


def test_no_shared_js_globals_between_games():
    # FB-0184: "I can't see the game board" on Artichokes — same class of
    # bug as FB-0175, but in JS: Altay's altay.js (loaded after
    # artichokes.js) defined the same globals Artichokes uses — atLoad,
    # atSelect, atRefresh, atMove, atRender, atCard, atLog, atApi,
    # atChatId. Artichokes' atLoad awaits /api/artichokes/mygames, and by
    # the time the fetch resolves Altay has overwritten those globals, so
    # the continuation calls Altay's atSelect/atRefresh instead — the
    # Artichokes board never renders (the only trace is a pair of
    # /api/altay/game 404s). No two game scripts may define the same
    # top-level function name.
    import glob
    import re
    allowed = {
        # leaves.js intentionally shadows flip7.js's tgInit (reads the
        # user id from initDataUnsafe); same behaviour.
        "tgInit",
        # leaves.js redefines flip7.js's escapeHtml with a quote-less
        # subset; lsd.js and spots.js both define the identical nameOf.
        "escapeHtml", "nameOf",
    }
    owners = {}
    for path in sorted(glob.glob(os.path.join(
            ROOT, "assets", "*", "scripts", "*.js")) +
            glob.glob(os.path.join(
                ROOT, "assets", "shared", "scripts", "*.js"))):
        src = open(path).read()
        for name in re.findall(r"(?m)^(?:async )?function\s+([A-Za-z_$][\w$]*)\s*\(", src):
            if name in allowed:
                continue
            prev = owners.setdefault(name, path)
            assert prev == path, (
                f"JS global {name} defined in both {prev} and {path} — "
                "the later script in flip7.html wins and the earlier "
                "game's Mini App breaks (FB-0184)")



# ---------------- NPC autoplay (FB-0302) ----------------

def _npc_actor_is_npc(g):
    idx = A._npc_actor(g)
    return idx is not None and bool(g["players"][idx].get("npc"))


def test_npc_turn_auto_resolves_to_human():
    g, ev = mk(2, seed=3)
    g["players"][1]["npc"] = True
    g["current_index"] = 1
    g["phase"] = "harvest"
    g["pending"] = None
    before = len(ev)
    A.autoplay_npcs(g, ev, rng=random.Random(3))
    assert len(ev) > before, "NPC moves should be visible in events"
    assert g["phase"] == "game_end" or not _npc_actor_is_npc(g)


def test_npc_replay_frames_tick_through_turn():
    # Replay ticks: on_step fires before the first NPC action and
    # after each harvest/play/choice/end, never on a human turn.
    g, ev = mk(2, seed=3)
    g["players"][1]["npc"] = True
    frames = []

    def snap(gg):
        frames.append((gg["phase"], A._npc_actor(gg),
                       tuple(len(p["hand"]) for p in gg["players"]),
                       len(gg["garden_row"])))

    g["current_index"] = 0
    g["phase"] = "harvest"
    g["pending"] = None
    A.autoplay_npcs(g, ev, rng=random.Random(3), on_step=snap)
    assert frames == []  # human to act: nothing to tick
    g["current_index"] = 1
    A.autoplay_npcs(g, ev, rng=random.Random(3), on_step=snap)
    # Opening frame: NPC to harvest, garden untouched.
    assert frames[0][0] == "harvest" and frames[0][1] == 1
    assert frames[0][3] == len(g["garden_row"]) + 1 or frames[0][3] == 5
    # Second frame: the harvest landed (NPC hand grew by one).
    assert frames[1][2][1] == frames[0][2][1] + 1
    # Final frame is the settled state.
    assert frames[-1] == (g["phase"], A._npc_actor(g),
                          tuple(len(p["hand"]) for p in g["players"]),
                          len(g["garden_row"]))
    assert g["phase"] == "game_end" or not _npc_actor_is_npc(g)
    assert len(frames) >= 3  # open, harvest, play(s)/end


def test_npc_replay_frames_are_snapshots_not_views():
    # Bot-level: frames from artichokes_api_move are board_json
    # snapshots; later actions must not rewrite earlier frames, and
    # the last frame equals the final board. Seed 0: the NPC goes
    # first, harvests Eggplant and composts, leaving the human an
    # Eggplant pass - the replay rides the Start response.
    import copy
    from unittest.mock import patch
    import bot as BOT

    random.seed(0)
    state = {"artichokes": {}}
    g = A.new_game(7, 42, "Ada")
    state["artichokes"]["7"] = g
    assert BOT.add_npc("artichokes", g) is None
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        replay = []
        _, err = BOT.artichokes_api_move(state, 7, 42,
                                         {"action": "start"},
                                         replay=replay)
        assert err is None
    assert len(replay) > 2
    assert replay[0]["actor"] == 1 and replay[0]["phase"] == "harvest"
    assert replay[-1] == BOT.artichokes_board_json(g, 42)
    assert replay[-1]["pending"]["kind"] == "eggplant"
    frozen = copy.deepcopy(replay)
    # Play on: Ada passes two cards left; earlier frames must not
    # mutate with the live game (pending/descriptions are live
    # references in board_json, hence the deepcopy snapshotter).
    ids = [o["v"] for o in g["pending"]["options"][:2]]
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        _, err = BOT.artichokes_api_move(state, 7, 42,
                                         {"action": "pass", "ids": ids})
        assert err is None
    assert replay == frozen


def test_npc_replay_shared_stepper_wired():
    # The stepper lives in assets/shared/scripts/npc-replay.js, loaded
    # before every game script; Yahtzee/Popcorn/Artichokes/Altay all
    # drive it through window.NPC_REPLAY with per-game hooks.
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    # Eager <script> tag (the GAME_SCRIPTS map + preload hints in
    # <head> mention game scripts earlier; execution order is what
    # matters: shared stepper tag runs before the lazy loader).
    shared = html.index('src="/assets/shared/scripts/npc-replay.js')
    loader = html.index("lazyLoadNote")
    assert shared < loader
    for game in ("yahtzee", "artichokes", "popcorn", "altay"):
        assert f"{game}/scripts/{game}.js" in html, game
        js = open(os.path.join(ROOT, "assets", game, "scripts",
                               f"{game}.js")).read()
        assert "window.NPC_REPLAY.play" in js, game
        assert "npc_replay" in js, game


def test_npc_eggplant_passes_artichokes_left():
    g, ev = mk(2, seed=5)
    g["players"][1]["npc"] = True
    set_hand(g, 1, ["artichoke", "artichoke", "peas"])
    set_hand(g, 0, ["corn", "leek"])
    g["phase"] = "play"
    g["current_index"] = 1
    g["pending"] = {"kind": "eggplant", "order": [1, 0], "pos": 0, "actor": 1,
                    "answers": {}, "by": 1,
                    "options": [{"v": c["id"], "label": A.card_label(c)}
                                for c in g["players"][1]["hand"]],
                    "prompt": "Pass two cards."}
    A.autoplay_npcs(g, ev, rng=random.Random(5))
    # NPC passed its two Artichokes and now waits on the human.
    assert sorted(g["pending"]["answers"][1]) == [1100, 1101]
    assert g["pending"]["by"] == 0
    assert not _npc_actor_is_npc(g)


def test_npc_vs_npc_full_games_finish():
    for seed in range(8):
        for n in (2, 4):
            g, ev = mk(n, seed=seed * 10 + n)
            for p in g["players"]:
                p["npc"] = True
            A.autoplay_npcs(g, ev, rng=random.Random(seed))
            assert g["phase"] == "game_end", (seed, n, g["pending"])
            assert g["winner_id"] is not None


def _human_random_move(g, idx, rng, ev):
    pend = g.get("pending")
    if pend:
        if pend["kind"] == "eggplant":
            hand = g["players"][idx]["hand"]
            need = min(2, len(hand))
            ids = [c["id"] for c in rng.sample(hand, need)]
            assert A.apply_choice(g, idx, ids, ev) is None
        else:
            choice = rng.choice([o["v"] for o in pend["options"]])
            assert A.apply_choice(g, idx, choice, ev) is None
        return
    if g["phase"] == "harvest":
        if g["garden_row"]:
            pos = rng.randrange(len(g["garden_row"]))
            assert A.harvest(g, idx, pos, ev) is None
        else:
            assert A.skip_harvest(g, idx, ev) is None
        return
    playable = A.playable(g, idx)
    if playable and rng.random() < 0.85:
        assert A.do_play(g, idx, rng.choice(playable), ev) is None
    else:
        assert A.end_turn(g, idx, ev) is None


def test_human_random_plus_npc_full_games_finish():
    for seed in range(6):
        rng = random.Random(300 + seed)
        g, ev = mk(3, seed=seed)
        g["players"][1]["npc"] = True
        g["players"][2]["npc"] = True
        for _ in range(5000):
            A.autoplay_npcs(g, ev, rng=rng)
            if g["phase"] == "game_end":
                break
            assert not _npc_actor_is_npc(g), "autoplay left an NPC to act"
            _human_random_move(g, A._npc_actor(g), rng, ev)
        assert g["phase"] == "game_end", seed

if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("PASS", name)
    print("All", len(tests), "tests passed")
