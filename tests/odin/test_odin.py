"""Run: python3 test_odin.py"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import odin as O


def C(rank, suit):
    return {"rank": rank, "suit": suit}


def mk(n=3, seed=1):
    random.seed(seed)
    g = O.new_game(1, 1, "A")
    for i in range(2, n + 1):
        g["players"].append({"user_id": i, "name": chr(64 + i), "hand": [], "score": O.START_SCORE})
    assert O.start_game(g, []) is None
    return g


def play(g, idx, cards):
    """Remove cards from hand (bot-layer behaviour) then play them."""
    hand = g["players"][idx]["hand"]
    for c in cards:
        hand.remove(c)
    return O.play_cards(g, idx, cards, [])


def test_setup_and_deck():
    g = mk(3)
    assert all(len(p["hand"]) == 9 for p in g["players"])
    assert len(g["deck"]) == 54 - 27
    assert g["phase"] == "playing" and g["current_index"] == 0 and not g["table"]
    g2 = mk(2)
    assert len(g2["deck"]) == 36 - 18  # 2P: two colours removed
    assert {c["suit"] for p in g2["players"] for c in p["hand"]} <= set(O.SUITS[:4])


def test_set_value_and_mono():
    assert O.set_value([C(2, "blue"), C(8, "blue")]) == 82
    assert O.set_value([C(5, "red"), C(2, "red"), C(8, "red")]) == 852
    assert O.set_value([C(5, "red")]) == 5
    assert O.is_mono([C(3, "blue"), C(3, "red")]) and O.is_mono([C(3, "blue"), C(7, "blue")])
    assert not O.is_mono([C(3, "blue"), C(7, "red")])


def test_lead_and_response_rules():
    g = mk(3)
    g["players"][0]["hand"] = [C(5, "red"), C(9, "blue")]
    assert play(g, 0, [C(5, "red")]) is None
    assert g["table_value"] == 5 and g["current_index"] == 1
    # same count, higher value, lower digits combined: 3+3=33 does not exist here; use 6
    g["players"][1]["hand"] = [C(6, "blue"), C(2, "blue")]
    assert play(g, 1, [C(6, "blue")]) is None
    assert g["phase"] == "pickup" and g["pickup_player"] == 1
    assert O.choose_pickup(g, 1, C(5, "red"), []) is None
    assert g["table_value"] == 6 and C(5, "red") in g["players"][1]["hand"]
    assert g["current_index"] == 2
    # count must be table size (1) or +1 (2); 3 cards rejected
    g["players"][2]["hand"] = [C(9, "green"), C(8, "green"), C(7, "green")]
    g["players"][2]["hand"].remove(C(7, "green"))  # simulate removal of 3 below via copy
    err = O.validate_play(g, 2, [C(9, "green"), C(8, "green"), C(6, "green")])
    assert err and "1 or 2" in err
    # mixed set rejected
    g["players"][2]["hand"] = [C(9, "green"), C(8, "blue")]
    assert O.validate_play(g, 2, [C(9, "green"), C(8, "blue")]) is not None  # not mono
    assert O.validate_play(g, 2, [C(9, "green")]) is None  # 9 > 6 single


def test_pickup_and_pass_round_end():
    g = mk(2)
    g["players"][0]["hand"] = [C(4, "red"), C(9, "blue")]
    assert play(g, 0, [C(4, "red")]) is None
    g["players"][1]["hand"] = [C(9, "blue"), C(1, "green")]
    assert play(g, 1, [C(9, "blue")]) is None
    assert g["phase"] == "pickup"
    assert O.choose_pickup(g, 1, C(4, "red"), []) is None
    assert g["current_index"] == 0 and g["table_value"] == 9
    # 0 must beat 9 with 1 or 2 cards: pass -> round ends, 1 leads again
    assert O.pass_turn(g, 0, []) is None
    assert g["phase"] == "playing" and not g["table"] and g["current_index"] == 1
    assert g["table_value"] is None


def test_go_out_and_scoring():
    g = mk(2)
    g["players"][0]["hand"] = [C(9, "red")]
    assert O.start_game(g, []) is None or True
    g["players"][0]["hand"] = [C(9, "red")]
    g["players"][1]["hand"] = [C(3, "blue"), C(4, "blue")]
    ev = []
    assert play(g, 0, [C(9, "red")]) is None  # leads last card, goes out
    assert g["players"][0]["score"] == O.START_SCORE and g["players"][1]["score"] == O.START_SCORE - 2
    # no one at 0 -> new hand auto-dealt, starter rotates to player 1
    assert g["phase"] == "playing" and g["hand_starter"] == 1 and g["current_index"] == 1
    assert all(len(p["hand"]) == 9 for p in g["players"])


def test_lead_mono_dump_ends_hand():
    g = mk(2)
    g["players"][0]["hand"] = [C(3, "blue"), C(7, "blue")]
    g["players"][1]["hand"] = [C(1, "red"), C(2, "red")]
    ev = []
    cards = list(g["players"][0]["hand"])
    g["players"][0]["hand"] = []
    assert O.play_cards(g, 0, cards, ev) is None
    assert g["players"][1]["score"] == O.START_SCORE - 2 and g["hand_starter"] == 1


def test_game_end_first_to_zero():
    g = mk(2)
    g["players"][0]["score"] = 3
    g["players"][1]["score"] = 2
    g["players"][0]["hand"] = [C(9, "red")]
    g["players"][1]["hand"] = [C(3, "blue"), C(4, "blue")]
    assert play(g, 0, [C(9, "red")]) is None
    # player0: 3-0=3, player1: 2-2=0 (reaches 0) -> winner is player 1
    assert g["phase"] == "game_end" and g["winners"] == [1]


# ---------- NPC autoplay (FB-0302) ----------
def _od_actor_is_npc(g):
    if g["phase"] == "pickup":
        return bool(g["players"][g["pickup_player"]].get("npc"))
    return (g["phase"] == "playing"
            and bool(g["players"][g["current_index"]].get("npc")))


def _od_npc_game(n=2, seed=1):
    random.seed(seed)
    g = O.new_game(1, 1, "Human")
    for i in range(2, n + 1):
        g["players"].append({"user_id": -i, "name": f"🤖 NPC {i}", "hand": [],
                             "score": O.START_SCORE, "npc": True})
    assert O.start_game(g, []) is None
    return g


def test_npc_autoplay_responds_pickup_and_returns_to_human():
    g = _od_npc_game(2)
    ev = []
    O.autoplay_npcs(g, ev, rng=random.Random(1))  # human leads: no-op
    assert g["current_index"] == 0 and not g["table"]
    g["players"][0]["hand"] = [C(5, "red"), C(9, "blue")]
    assert play(g, 0, [C(5, "red")]) is None
    g["players"][1]["hand"] = [C(6, "blue"), C(2, "blue"), C(3, "green")]
    ev.clear()
    O.autoplay_npcs(g, ev, rng=random.Random(1))
    # NPC responded and took its pickup card by itself; human to act.
    assert not _od_actor_is_npc(g)
    assert g["phase"] == "playing" and g["current_index"] == 0
    assert any("NPC" in e for e in ev)


def test_npc_autoplay_pickup_phase_and_mono_dump():
    # Left in the pickup phase, the NPC takes a card by itself.
    g = _od_npc_game(2)
    g["players"][0]["hand"] = [C(5, "red"), C(9, "blue")]
    assert play(g, 0, [C(5, "red")]) is None
    g["players"][1]["hand"] = [C(6, "blue"), C(2, "blue")]
    assert play(g, 1, [C(6, "blue")]) is None
    assert g["phase"] == "pickup" and _od_actor_is_npc(g)
    O.autoplay_npcs(g, [], rng=random.Random(1))
    assert g["phase"] == "playing" and g["current_index"] == 0
    assert C(5, "red") in g["players"][1]["hand"]
    # A mono hand on the lead is dumped whole, ending the hand.
    g = _od_npc_game(2)
    g["current_index"] = 1
    g["players"][1]["hand"] = [C(3, "blue"), C(7, "blue")]
    g["players"][0]["hand"] = [C(1, "red"), C(2, "red"), C(4, "green")]
    hand_no = g["hand_no"]
    O.autoplay_npcs(g, [], rng=random.Random(1))
    assert g["hand_no"] == hand_no + 1 or g["phase"] == "game_end"
    assert g["players"][0]["score"] == O.START_SCORE - 3


def test_npc_autoplay_full_games_finish():
    # NPC vs NPC at several table sizes: one call runs the whole game.
    for n, seed in ((2, 1), (2, 2), (3, 3), (4, 4)):
        random.seed(seed)
        g = O.new_game(1, -1, "🤖 NPC")
        g["players"][0]["npc"] = True
        for i in range(2, n + 1):
            g["players"].append({"user_id": -i, "name": f"🤖 NPC {i}",
                                 "hand": [], "score": O.START_SCORE,
                                 "npc": True})
        ev = []
        assert O.start_game(g, ev) is None
        O.autoplay_npcs(g, ev, rng=random.Random(seed))
        assert g["phase"] == "game_end", f"n={n} seed={seed} stuck"
        assert g["winners"]
    # Human (random legal moves) + NPC: never stuck on the NPC.
    from itertools import combinations
    for seed in range(3):
        rng = random.Random(50 + seed)
        g = _od_npc_game(3, seed=50 + seed)
        ev = []
        guard = 0
        while g["phase"] != "game_end":
            guard += 1
            assert guard < 2000
            O.autoplay_npcs(g, ev, rng=rng)
            assert not _od_actor_is_npc(g), "autoplay left the NPC to act"
            if g["phase"] == "game_end":
                break
            if g["phase"] == "pickup":
                assert O.choose_pickup(g, 0, rng.choice(g["table"]), ev) is None
                continue
            hand = g["players"][0]["hand"]
            if not g["table"]:
                cards = [rng.choice(hand)]
            else:
                legal = []
                for size in (len(g["table"]), len(g["table"]) + 1):
                    for combo in combinations(hand, size):
                        if O.validate_play(g, 0, list(combo)) is None:
                            legal.append(list(combo))
                if not legal or rng.random() < 0.3:
                    assert O.pass_turn(g, 0, ev) is None
                    continue
                cards = rng.choice(legal)
            for c in cards:
                hand.remove(c)
            assert O.play_cards(g, 0, cards, ev) is None
        assert g["phase"] == "game_end"


def test_npc_replay_frames_on_step():
    # Replay ticks: on_step fires before the first NPC decision and
    # after each one (respond, then pickup), so the Mini App can tick
    # through them; no frame at all when a human is to act.
    import copy
    g = _od_npc_game(2)
    frames = []
    O.autoplay_npcs(g, [], rng=random.Random(1),
                    on_step=lambda gg: frames.append(copy.deepcopy(gg)))
    assert frames == []  # human leads: nothing to replay
    g["players"][0]["hand"] = [C(5, "red"), C(9, "blue")]
    assert play(g, 0, [C(5, "red")]) is None
    g["players"][1]["hand"] = [C(6, "blue"), C(2, "blue"), C(3, "green")]
    O.autoplay_npcs(g, [], rng=random.Random(1),
                    on_step=lambda gg: frames.append(copy.deepcopy(gg)))
    assert len(frames) == 3
    # Opening frame: NPC to act, human's card still to beat.
    assert _od_actor_is_npc(frames[0]) and frames[0]["table"] == [C(5, "red")]
    # Then the NPC's response (pickup pending), then the final state.
    assert frames[1]["phase"] == "pickup" and frames[1]["pickup_player"] == 1
    assert frames[-1] == g and not _od_actor_is_npc(frames[-1])
    # Frames are snapshots: later mutation does not rewrite them.
    g["table"].append(C(9, "blue"))
    assert frames[0]["table"] == [C(5, "red")]


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("all odin tests passed")


def test_lobby_has_how_to_play_button():
    # FB-0072: the Odin lobby has a "🎥 How to play" button that opens the
    # how-to-play video, both on the Telegram board and in the Mini App lobby.
    import bot as BOT

    g = O.new_game(-1004393094474, 1, "Alice")
    kb = BOT.odin_keyboard(g)
    flat = [b for row in kb for b in row]
    howto = [b for b in flat if b.get("text") == "🎥 How to play"]
    assert len(howto) == 1
    assert howto[0].get("url") == BOT.ODIN_HOW_TO_PLAY_URL
    assert "youtu.be/c4Mufd5xY3Q" in howto[0]["url"]
    js = open(os.path.join(ROOT, "assets", "odin", "scripts", "odin.js")).read()
    assert "ODIN_HOW_TO_PLAY_URL" in js
    assert "youtu.be/c4Mufd5xY3Q" in js
    assert "openLink" in js
    assert "odHowTo" in js
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert 'id="odHowTo"' in html
    assert "🎥 How to play" in html
