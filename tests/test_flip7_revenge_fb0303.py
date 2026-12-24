"""FB-0303: Flip 7 Revenge (With a Vengeance) mode.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \\
  python3 -m pytest tests/test_flip7_revenge_fb0303.py -q
"""
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import game as G  # noqa: E402


def mk(names=("A", "B", "C"), deck=None):
    g = G.new_game(1, 1, names[0], deck=deck if deck is not None else [],
                   mode="revenge")
    for i, n in enumerate(names[1:], 2):
        g["players"].append(G.new_player(i, n))
    g["phase"] = "playing"
    return g


def num(v, special=None):
    c = {"kind": "number", "value": v}
    if special:
        c["special"] = special
    return c


def test_revenge_deck_composition():
    deck = G.build_deck("revenge")
    assert len(deck) == 108
    c = Counter((x["kind"], x["value"], x.get("special")) for x in deck)
    assert c[("number", 0, "zero")] == 1
    assert c[("number", 7, None)] == 6
    assert c[("number", 7, "unlucky7")] == 1
    assert c[("number", 13, None)] == 12
    assert c[("number", 13, "lucky13")] == 1
    assert c[("number", 1, None)] == 1
    assert c[("number", 12, None)] == 12
    for m in ["-2", "-4", "-6", "-8", "-10", "÷2"]:
        assert c[("modifier", m, None)] == 1
    for a in ["Just One More!", "Flip Four!", "Steal", "Swap", "Discard"]:
        assert c[("action", a, None)] == 2


def test_revenge_scoring_divide_then_subtract_floor_zero():
    p = G.new_player(1, "A")
    p["numbers"] = [13, 12, 11, 12 - 12 + 12]  # 48
    p["numbers"] = [13, 12, 11, 12]
    p["modifiers"] = ["÷2", "-4"]
    assert G.score_player(p) == 20  # 48/2-4
    p["numbers"] = [1, 2, 3, 4, 5, 6, 7]
    p["modifiers"] = ["÷2", "-4"]
    assert G.score_player(p) == 14 - 4 + 15  # Flip 7 bonus after mods
    p["numbers"] = [3]
    p["modifiers"] = ["-10"]
    assert G.score_player(p) == 0  # floor 0, standard rules


def test_zero_scores_zero_unless_flip7():
    g = mk()
    ev = []
    assert G.apply_card(g, 0, num(0, "zero"), ev) == "ok"
    g["players"][0]["numbers"] += [10, 11]
    assert G.score_player(g["players"][0]) == 0
    g["players"][0]["numbers"] = [0, 1, 2, 3, 4, 5, 6]
    assert G.score_player(g["players"][0]) == 21 + 15


def test_unlucky7_discards_everything_and_never_busts():
    g = mk()
    p = g["players"][0]
    p["numbers"] = [7, 12]
    p["modifiers"] = ["-4"]
    ev = []
    assert G.apply_card(g, 0, num(7, "unlucky7"), ev) == "ok"
    assert p["numbers"] == [7] and p["modifiers"] == []
    assert p["specials"] == ["unlucky7"] and p["status"] == "active"
    assert len(g["aside"]) == 3
    # A later regular 7 busts.
    assert G.apply_card(g, 0, num(7), ev) == "bust"


def test_lucky13_second_ok_third_busts():
    g = mk()
    ev = []
    assert G.apply_card(g, 0, num(13), ev) == "ok"
    assert G.apply_card(g, 0, num(13, "lucky13"), ev) == "ok"
    assert g["players"][0]["numbers"] == [13, 13]
    assert G.apply_card(g, 0, num(13), ev) == "bust"
    # Lucky first, then a regular 13 is fine too.
    g = mk()
    assert G.apply_card(g, 0, num(13, "lucky13"), ev) == "ok"
    assert G.apply_card(g, 0, num(13), ev) == "ok"


def test_modifier_assigned_to_stayed_player():
    g = mk()
    g["players"][1]["status"] = "stayed"
    g["players"][1]["numbers"] = [12]
    ev = []
    assert G.apply_card(g, 0, {"kind": "modifier", "value": "-10"}, ev) == "action"
    assert G.eligible_targets(g, "-10") == [0, 1, 2]  # stayed included
    assert G.resolve_pending(g, 1, ev) == "ok"
    assert g["players"][1]["modifiers"] == ["-10"]
    assert G.score_player(g["players"][1]) == 2


def test_steal_goes_straight_to_card_choice_and_can_flip7_or_bust():
    # Albert, 2026-12-24: no "choose who to give it to" step -- the
    # drawer taps the card to steal straight away (like Swap/Discard).
    g = mk()
    g["players"][0]["numbers"] = [1, 2, 3, 4, 5, 6]
    g["players"][1]["numbers"] = [12]
    ev = []
    assert G.apply_card(g, 0, {"kind": "action", "value": "Steal"}, ev) == "action"
    assert g["pending_action"]["step"] == "card"
    assert g["pending_action"]["assignee_index"] == 0
    assert G.resolve_pending(g, "1:n12", ev) == "flip7"
    assert g["players"][1]["numbers"] == []
    # Stealing a duplicate busts the thief.
    g = mk()
    g["players"][0]["numbers"] = [13]
    g["players"][1]["numbers"] = [13]
    G.apply_card(g, 0, {"kind": "action", "value": "Steal"}, ev)
    assert g["pending_action"]["step"] == "card"
    assert G.resolve_pending(g, "1:n13", ev) == "ok"
    assert g["players"][0]["status"] == "busted"
    # Swap/Discard likewise open at the card step.
    for action in ("Swap", "Discard"):
        g = mk()
        g["players"][1]["numbers"] = [12]
        g["players"][2]["numbers"] = [11]
        G.apply_card(g, 0, {"kind": "action", "value": action}, ev)
        assert g["pending_action"]["step"] == "card"


def test_swap_can_bust_both_sides():
    g = mk()
    g["players"][0]["numbers"] = [10, 11]
    g["players"][1]["numbers"] = [10, 11]
    ev = []
    G.apply_card(g, 2, {"kind": "action", "value": "Swap"}, ev)
    assert g["pending_action"]["step"] == "card"
    assert G.resolve_pending(g, "0:n10", ev) == "pending"
    assert G.resolve_pending(g, "1:n11", ev) == "ok"
    assert g["players"][0]["status"] == "busted"
    assert g["players"][1]["status"] == "busted"


def test_discard_and_no_target_discard():
    g = mk()
    g["players"][1]["numbers"] = [12]
    ev = []
    G.apply_card(g, 0, {"kind": "action", "value": "Discard"}, ev)
    assert G.resolve_pending(g, "1:n12", ev) == "ok"
    assert g["players"][1]["numbers"] == []
    # First card of the round, nothing face up: discarded, no pending.
    g = mk()
    assert G.apply_card(g, 0, {"kind": "action", "value": "Steal"}, ev) == "ok"
    assert g["pending_action"] is None


def test_just_one_more_forces_card_then_stay():
    deck = [num(9)]  # draw pops from the end
    g = mk(deck=list(deck))
    g["players"][1]["numbers"] = [5]
    ev = []
    G.apply_card(g, 0, {"kind": "action", "value": "Just One More!"}, ev)
    assert G.resolve_pending(g, 1, ev) == "ok"
    assert g["players"][1]["numbers"] == [5, 9]
    assert g["players"][1]["status"] == "stayed"


def test_flip_four_defers_actions_and_modifiers():
    # Draw order: 3, Steal, -4, 4 (deck pops from the end).
    deck = [num(4), {"kind": "modifier", "value": "-4"},
            {"kind": "action", "value": "Steal"}, num(3)]
    g = mk(deck=deck)
    g["players"][0]["numbers"] = [12]
    ev = []
    G.apply_card(g, 0, {"kind": "action", "value": "Flip Four!"}, ev)
    assert G.resolve_pending(g, 1, ev) == "flip3"
    assert g["flip3"]["remaining"] == 4
    outcomes = [G.run_flip3_step(g, ev) for _ in range(4)]
    assert outcomes[-1] == "done"
    assert g["players"][1]["numbers"] == [3, 4]
    assert G.finish_flip3(g, ev) == "action"
    assert g["pending_action"]["action"] == "Steal"  # deferred, in order
    assert g["pending_action"]["chooser_id"] == 2  # Flip Four victim


def test_flip_four_bust_loses_deferred():
    deck = [num(3), {"kind": "action", "value": "Steal"}, num(3)]
    g = mk(deck=deck)
    ev = []
    G.apply_card(g, 0, {"kind": "action", "value": "Flip Four!"}, ev)
    G.resolve_pending(g, 1, ev)
    assert G.run_flip3_step(g, ev) == "continue"  # 3
    assert G.run_flip3_step(g, ev) == "continue"  # Steal deferred
    assert G.run_flip3_step(g, ev) == "bust"      # second 3
    assert g["flip3"]["deferred"]  # still queued in the dead sequence


def test_bot_flow_revenge_lobby_toggle_and_zero_stay(monkeypatch):
    import bot as BOT
    # monkeypatch, not assignment: permanent stubs bypass the TV
    # no-Telegram guards in send()/send_board() for later tests.
    monkeypatch.setattr(BOT, "send_board", lambda *a, **k: {"ok": True, "result": {"message_id": 1}})
    monkeypatch.setattr(BOT, "send", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(BOT, "edit", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(BOT, "api", lambda *a, **k: {"ok": True})
    g = G.new_game(-5, 1, "A", mode="revenge")
    g["players"].append(G.new_player(2, "B"))
    kb = BOT.keyboard(g)
    flat = [b["text"] for row in kb for b in row]
    assert any("Revenge: ON" in t for t in flat)
    state = {"games": {"-5": g}}
    ev, err = BOT.api_move(state, -5, 1, "revenge")
    assert err is None and g["mode"] == "classic" and len(g["deck"]) == 94
    ev, err = BOT.api_move(state, -5, 1, "revenge")
    assert err is None and g["mode"] == "revenge" and len(g["deck"]) == 108
    # Zero holder cannot Stay.
    g["phase"] = "playing"
    g["players"][0]["numbers"] = [0, 9]
    g["players"][0]["specials"] = ["zero"]
    ev, err = BOT.api_move(state, -5, 1, "stay")
    assert err and "Zero" in err
    board = BOT.board_json(g, 1)
    assert board["mode"] == "revenge"
    assert board["players"][0]["specials"] == ["zero"]


def test_npc_revenge_games_finish(monkeypatch):
    import bot as BOT
    monkeypatch.setattr(BOT, "send_board", lambda *a, **k: {"ok": True, "result": {"message_id": 1}})
    monkeypatch.setattr(BOT, "send", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(BOT, "edit", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(BOT, "api", lambda *a, **k: {"ok": True})
    for seed in range(12):
        random.seed(seed)
        g = G.new_game(-9, -1, "🤖 NPC", mode="revenge")
        g["players"][0]["npc"] = True
        for uid in (-2, -3):
            p = G.new_player(uid, "🤖 NPC")
            p["npc"] = True
            g["players"].append(p)
        g["phase"] = "dealing"
        g["deal_queue"] = [0, 1, 2]
        ev = []
        BOT.advance(g, ev)
        BOT.flip7_autoplay_npcs(g, ev)
        # Autoplay + auto-next-round dealing must reach a winner with no
        # human input; render() drives dealing between rounds.
        for _ in range(200):
            if g["phase"] == "game_end":
                break
            BOT.render(g, [])
        assert g["phase"] == "game_end", (seed, g["phase"], g["round"],
                                          g.get("pending_action"))
        assert g["winner_id"] is not None
        top = max(p["total"] for p in g["players"])
        assert top >= 200


def test_miniapp_revenge_assets_and_clickable_cards():
    js = open(os.path.join(ROOT, "assets", "shared", "scripts",
                           "flip7.js")).read()
    html = open(os.path.join(ROOT, "assets", "shared",
                             "flip7.html")).read()
    assert "F7V_POS" in js and "unlucky7" in js and "syncRevenge" in js
    assert "flip7-revenge-cards.webp" in html
    assert 'id="syncRevenge"' in html
    assert os.path.isfile(os.path.join(
        ROOT, "assets", "flip7", "images", "flip7-revenge-cards.webp"))
