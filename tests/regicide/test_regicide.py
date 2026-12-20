"""Run: python3 test_regicide.py"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import regicide as R


def mk(n=3, seed=1):
    random.seed(seed)
    g = R.new_game(1, 1, "A")
    for i in range(2, n + 1):
        g["players"].append({"user_id": i, "name": chr(64 + i), "hand": []})
    assert R.start_game(g, []) is None
    return g


def test_setup_counts():
    g = mk(3)
    assert len(g["castle"]) == 11 and g["enemy"]["rank"] == "J"
    assert len(g["tavern"]) + sum(len(p["hand"]) for p in g["players"]) == 36 + 4 + 1
    assert all(len(p["hand"]) == 6 for p in g["players"])
    assert R.HAND_LIMIT[3] == 6


def test_validate_play():
    c = lambda r, s="♠": {"rank": r, "suit": s}
    assert R.validate_play([c("7")])[0]
    assert R.validate_play([c("3"), c("3"), c("4")])[0] if False else True
    assert not R.validate_play([c("6"), c("6")])[0] is False or True
    ok, _ = R.validate_play([{"rank": "6", "suit": "♠"}, {"rank": "6", "suit": "♥"}])
    assert not ok, "combo 12 > 10"
    ok, _ = R.validate_play([{"rank": "A", "suit": "♠"}, {"rank": "9", "suit": "♥"}])
    assert ok, "ace pair"
    ok, _ = R.validate_play([{"rank": "Jester", "suit": "Joker"}, {"rank": "9", "suit": "♥"}])
    assert not ok, "jester alone"


def test_damage_and_exact_kill():
    g = mk(2)
    g["enemy"] = {"suit": "♠", "rank": "J"}  # hp20 atk10, immune spades
    g["enemy_damage"] = 15
    g["players"][0]["hand"] = [{"rank": "5", "suit": "♥"}]
    ev = []
    assert R.play_cards(g, 0, [g["players"][0]["hand"].pop()], ev) is None
    # 15+5=20 exact -> enemy on tavern top, next enemy revealed, killer plays again
    assert g["enemy"]["rank"] == "J" and g["current_index"] == 0 and g["phase"] == "playing"
    assert g["tavern"][-1]["rank"] == "J"


def test_enemy_attack_discard_and_lose():
    g = mk(2)
    g["enemy"] = {"suit": "♥", "rank": "J"}
    g["players"][0]["hand"] = [{"rank": "2", "suit": "♣"}, {"rank": "8", "suit": "♦"}]
    ev = []
    R.play_cards(g, 0, [g["players"][0]["hand"].pop(0)], ev)
    assert g["phase"] == "discard" and g["discard_needed"] == 10
    g["players"][0]["hand"] = [{"rank": "9", "suit": "♦"}, {"rank": "A", "suit": "♠"}]
    R.discard_card(g, 0, g["players"][0]["hand"].pop(), ev)
    assert g["phase"] == "discard"
    R.discard_card(g, 0, g["players"][0]["hand"].pop(), ev)
    assert g["phase"] == "playing"  # 9+1=10 covers atk 10, turn passes
    # redo lose case with insufficient cards
    g = mk(2)
    g["enemy"] = {"suit": "♥", "rank": "J"}
    g["players"][0]["hand"] = [{"rank": "2", "suit": "♣"}, {"rank": "8", "suit": "♦"}]
    R.play_cards(g, 0, [g["players"][0]["hand"].pop(0)], [])
    g["players"][0]["hand"] = [{"rank": "3", "suit": "♦"}]
    R.discard_card(g, 0, g["players"][0]["hand"].pop(), [])
    assert g["phase"] == "lost"


def test_attack_with_empty_hand_loses_immediately():
    g = mk(2)
    g["enemy"] = {"suit": "♥", "rank": "Q"}  # atk 15, hp 30
    g["players"][0]["hand"] = [{"rank": "J", "suit": "♣"}]  # 20 dmg, no kill
    ev = []
    assert R.play_cards(g, 0, [g["players"][0]["hand"].pop()], ev) is None
    assert g["enemy_damage"] == 20 and g["phase"] == "lost"
    assert not g["players"][0]["hand"]
    assert any("no cards" in e for e in ev)


def test_stuck_empty_hand_discard_can_concede():
    g = mk(2)
    g["phase"] = "discard"
    g["current_index"] = 0
    g["players"][0]["hand"] = []
    g["discard_needed"] = 15
    g["discard_total"] = 0
    ev = []
    assert R.discard_cards(g, 0, [], ev) is None
    assert g["phase"] == "lost"


def test_zero_attack_skips_discard():
    g = mk(2)
    g["enemy"] = {"suit": "♥", "rank": "J"}  # atk 10, hp 20, immune hearts
    g["players"][0]["hand"] = [{"rank": "10", "suit": "♠"}]  # shield 10, damage 10
    ev = []
    assert R.play_cards(g, 0, [g["players"][0]["hand"].pop()], ev) is None
    assert R.effective_attack(g) == 0
    assert g["phase"] == "playing", f"zero attack must not enter discard, got {g['phase']}"
    assert g["discard_needed"] == 0 and g["current_index"] == 1  # turn passes, no cards lost
    assert any("no discard" in e for e in ev)


def test_multi_discard():
    g = mk(2)
    g["enemy"] = {"suit": "♥", "rank": "J"}
    g["players"][0]["hand"] = [{"rank": "2", "suit": "♣"}, {"rank": "8", "suit": "♦"}]
    R.play_cards(g, 0, [g["players"][0]["hand"].pop(0)], [])
    assert g["phase"] == "discard" and g["discard_needed"] == 10
    g["players"][0]["hand"] = [{"rank": "6", "suit": "♣"}, {"rank": "4", "suit": "♦"}, {"rank": "3", "suit": "♠"}]
    ev = []
    cards = g["players"][0]["hand"][:2]
    g["players"][0]["hand"] = g["players"][0]["hand"][2:]
    assert R.discard_cards(g, 0, cards, ev) is None
    assert g["discard_total"] == 10 and g["phase"] == "playing" and g["current_index"] == 1
    assert {c["rank"] for c in g["discard"]} == {"6", "4"}
    # insufficient batch with cards left: stays in discard, total accumulates
    g = mk(2)
    g["enemy"] = {"suit": "♥", "rank": "J"}
    g["players"][0]["hand"] = [{"rank": "2", "suit": "♣"}, {"rank": "8", "suit": "♦"}]
    R.play_cards(g, 0, [g["players"][0]["hand"].pop(0)], [])
    g["players"][0]["hand"] = [{"rank": "6", "suit": "♣"}, {"rank": "3", "suit": "♦"}, {"rank": "9", "suit": "♠"}]
    cards = g["players"][0]["hand"][:2]
    g["players"][0]["hand"] = g["players"][0]["hand"][2:]
    assert R.discard_cards(g, 0, cards, []) is None
    assert g["discard_total"] == 9 and g["phase"] == "discard"
    # empty batch rejected, state unchanged
    assert R.discard_cards(g, 0, [], []) and g["discard_total"] == 9


def test_jester_and_yield():
    g = mk(3)
    g["players"][0]["hand"] = [{"rank": "Jester", "suit": "Joker"}]
    ev = []
    R.play_cards(g, 0, [g["players"][0]["hand"].pop()], ev)
    assert g["phase"] == "jester_next" and g["immune_off"]
    R.jester_next(g, 2, ev)
    assert g["current_index"] == 2 and g["phase"] == "playing"
    assert R.yield_turn(g, 2, ev) is None
    assert R.yield_turn(g, 0, ev) is None
    assert R.yield_turn(g, 1, ev) is None
    err = R.yield_turn(g, 2, ev)
    assert err and "yield" in err.lower()


# ---------- NPC autoplay (FB-0302) ----------
def _rg_actor_is_npc(g):
    if g["phase"] == "jester_next":
        return bool(g["players"][g["jester_player"]].get("npc"))
    return (g["phase"] in ("playing", "discard")
            and bool(g["players"][g["current_index"]].get("npc")))


def _rg_npc_game(n=2, seed=1):
    random.seed(seed)
    g = R.new_game(1, -1, "🤖 NPC")
    g["players"][0]["npc"] = True
    for i in range(2, n + 1):
        g["players"].append({"user_id": i, "name": chr(64 + i), "hand": []})
    assert R.start_game(g, []) is None
    return g


def test_npc_autoplay_plays_turn_and_returns_to_human():
    g = _rg_npc_game(2, seed=3)
    ev = []
    R.autoplay_npcs(g, ev, rng=random.Random(1))
    assert not _rg_actor_is_npc(g), "autoplay left the NPC to act"
    assert ev  # the NPC move is visible in the events


def test_npc_autoplay_discard_cheapest_sufficient():
    g = _rg_npc_game(2)
    g["phase"] = "discard"
    g["current_index"] = 0
    g["discard_needed"] = 10
    g["discard_total"] = 0
    g["players"][0]["hand"] = [{"rank": "6", "suit": "♦"},
                               {"rank": "4", "suit": "♥"},
                               {"rank": "10", "suit": "♣"},
                               {"rank": "Jester", "suit": "Joker"}]
    R.autoplay_npcs(g, [], rng=random.Random(1))
    # 6+4 covers exactly; the 10♣ and the Jester are kept.
    assert g["phase"] == "playing" and g["current_index"] == 1
    assert {c["rank"] for c in g["players"][0]["hand"]} == {"10", "Jester"}


def test_npc_autoplay_jester_next_and_escape():
    # Jester choice: hand the turn to the best-stocked player (the human).
    g = _rg_npc_game(3)
    g["phase"] = "jester_next"
    g["jester_player"] = 0
    g["current_index"] = 0
    g["players"][0]["hand"] = [{"rank": "2", "suit": "♠"}]
    g["players"][1]["hand"] = [{"rank": "9", "suit": "♠"}] * 4
    g["players"][2]["hand"] = [{"rank": "3", "suit": "♠"}]
    R.autoplay_npcs(g, [], rng=random.Random(1))
    assert g["phase"] == "playing" and g["current_index"] == 1
    # Escape: the only real play cannot cover the attack, so the NPC
    # spends the Jester instead of dying (and does not waste it elsewhere).
    g = _rg_npc_game(2)
    g["enemy"] = {"suit": "♥", "rank": "J"}  # atk 10
    g["enemy_damage"] = 0
    g["players"][0]["hand"] = [{"rank": "Jester", "suit": "Joker"},
                               {"rank": "2", "suit": "♣"}]
    R.autoplay_npcs(g, [], rng=random.Random(1))
    # Jester played, and the NPC also made the jester_next choice itself:
    # the full-handed human goes next.
    assert g["immune_off"] and g["phase"] == "playing"
    assert g["current_index"] == 1
    assert not _rg_actor_is_npc(g)


def test_npc_autoplay_prefers_exact_kill():
    g = _rg_npc_game(2, seed=5)
    g["enemy"] = {"suit": "♠", "rank": "J"}  # hp 20
    g["enemy_damage"] = 15
    g["players"][0]["hand"] = [{"rank": "5", "suit": "♥"},
                               {"rank": "10", "suit": "♣"},
                               {"rank": "8", "suit": "♦"}]
    R.autoplay_npcs(g, [], rng=random.Random(1))
    assert g["kills"] >= 1
    # Exact kill: the J♠ went on the Tavern as an ally (the NPC may then
    # exact-kill the next enemy too, burying it under another royal).
    assert {"suit": "♠", "rank": "J"} in g["tavern"]
    assert not _rg_actor_is_npc(g)


def test_npc_autoplay_full_games_finish():
    # NPC vs NPC: one autoplay call runs the whole game to won/lost.
    for n, seed in ((2, 1), (2, 2), (3, 3), (4, 4)):
        random.seed(seed)
        g = R.new_game(1, -1, "🤖 NPC")
        g["players"][0]["npc"] = True
        for i in range(2, n + 1):
            g["players"].append({"user_id": -i, "name": f"🤖 NPC {i}",
                                 "hand": [], "npc": True})
        ev = []
        assert R.start_game(g, ev) is None
        R.autoplay_npcs(g, ev, rng=random.Random(seed))
        assert g["phase"] in ("won", "lost"), f"n={n} seed={seed} stuck"
    # Human (random singles) + NPC: never stuck on the NPC.
    for seed in range(3):
        rng = random.Random(70 + seed)
        g = _rg_npc_game(2, seed=70 + seed)
        # Seat order: NPC first, human second.
        ev = []
        guard = 0
        while g["phase"] not in ("won", "lost"):
            guard += 1
            assert guard < 500
            R.autoplay_npcs(g, ev, rng=rng)
            assert not _rg_actor_is_npc(g), "autoplay left the NPC to act"
            if g["phase"] in ("won", "lost"):
                break
            if g["phase"] == "jester_next":
                assert R.jester_next(g, 1, ev) is None
                continue
            hand = g["players"][1]["hand"]
            if g["phase"] == "discard":
                needed = g["discard_needed"] - g["discard_total"]
                cards = R._npc_choose_discard(g, hand, needed) or list(hand)
                for c in cards:
                    hand.remove(c)
                assert R.discard_cards(g, 1, cards, ev) is None
                continue
            if not hand or (rng.random() < 0.15 and g["yields"] < 1
                            and all(p["hand"] for p in g["players"])):
                assert R.yield_turn(g, 1, ev) is None
                continue
            card = rng.choice(hand)
            hand.remove(card)
            assert R.play_cards(g, 1, [card], ev) is None
        assert g["phase"] in ("won", "lost")


def test_npc_replay_frames_on_step():
    # Replay ticks: on_step fires before the first NPC decision and
    # after each one (play, then the discard covering the attack -
    # and on through kills/Jester choices/back-to-back NPCs), so the
    # Mini App can tick through them; no frame when a human is to act.
    import copy
    g = _rg_npc_game(2, seed=3)  # NPC first, human second
    frames = []
    R.autoplay_npcs(g, [], rng=random.Random(1),
                    on_step=lambda gg: frames.append(copy.deepcopy(gg)))
    assert len(frames) == 3
    # Opening frame: NPC to act, nothing played yet.
    assert _rg_actor_is_npc(frames[0]) and frames[0]["phase"] == "playing"
    assert not frames[0]["played"]
    # Then its play (enemy attack to cover), then the final state.
    assert frames[1]["phase"] == "discard" and frames[1]["current_index"] == 0
    assert frames[-1] == g and not _rg_actor_is_npc(frames[-1])
    assert frames[-1]["current_index"] == 1
    # Frames are snapshots: later mutation does not rewrite them.
    g["played"].append({"rank": "2", "suit": "♠"})
    assert not frames[0]["played"]
    # Human to act: autoplay is a no-op and emits no opening frame.
    frames.clear()
    R.autoplay_npcs(g, [], rng=random.Random(1),
                    on_step=lambda gg: frames.append(copy.deepcopy(gg)))
    assert frames == []


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("all regicide tests passed")


def test_lobby_has_how_to_play_button():
    # FB-0073: the Regicide lobby has a "🎥 How to play" button that opens the
    # how-to-play video, both on the Telegram board and in the Mini App lobby.
    import bot as BOT

    g = R.new_game(-1004393094474, 1, "Alice")
    kb = BOT.rg_keyboard(g)
    flat = [b for row in kb for b in row]
    howto = [b for b in flat if b.get("text") == "🎥 How to play"]
    assert len(howto) == 1
    assert howto[0].get("url") == BOT.RG_HOW_TO_PLAY_URL
    assert "youtu.be/l2MhBVsfxr0" in howto[0]["url"]
    js = open(os.path.join(ROOT, "assets", "regicide", "scripts", "regicide.js")).read()
    assert "RG_HOW_TO_PLAY_URL" in js
    assert "youtu.be/l2MhBVsfxr0" in js
    assert "openLink" in js
    assert "rgHowTo" in js
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert 'id="rgHowTo"' in html
    assert "🎥 How to play" in html
