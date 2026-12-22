"""Run: python3 test_spots.py"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import spots as S


def mk(n=2, seed=1):
    random.seed(seed)
    g = S.new_game(1, 1, "A")
    for i in range(2, n + 1):
        g["players"].append({"user_id": i, "name": chr(64 + i), "dogs": [],
                             "scored": [], "yard": [], "treats": 1})
    assert S.start_game(g, []) is None
    return g


def test_setup():
    g = mk(2)
    assert all(len(p["dogs"]) == 2 and len(p["yard"]) == 1 and p["treats"] == 1 for p in g["players"])
    assert g["dice_supply"] == 40 - 2 and g["treat_supply"] == 20 - 2
    assert [t["slug"] for t in g["tiles"]] == S.BEGINNER_TILES
    assert all(t["faceup"] for t in g["tiles"])
    assert g["phase"] == "playing"


def test_walk_place_and_bust():
    g = mk(2)
    idx = g["current_index"]
    # Force a known dog: Pebble spots [1,3,4]
    peb = next(d for d in g["dog_deck"] if d["slug"] == "pebble")
    g["dog_deck"].remove(peb)
    p = g["players"][idx]
    p["dogs"][0] = peb
    p["yard"] = [1]
    assert S.choose_trick(g, idx, "walk", []) is None
    assert g["pending"] and g["pending"]["kind"] == "place"
    g["trick"]["dice"] = [1, 1]  # pin dice: no bust in the placement part
    dice = g["trick"]["dice"]
    assert len(dice) == 2
    # Place first die on matching Pebble spot if possible, else bury
    spot = next((i for i, s in enumerate(peb["spots"]) if s == dice[0]), None)
    if spot is not None:
        assert S.do_place(g, idx, 0, ("dog", peb["iid"], spot), []) is None
    else:
        assert S.do_place(g, idx, 0, ("yard",), []) is None
    if g["pending"] and g["pending"]["kind"] == "place":
        assert S.do_place(g, idx, 0, ("yard",), []) is None  # bury second die
    # optional THEN roll pending (auto-bury may have finished the pool)
    assert g["pending"] and g["pending"]["kind"] == "optional_roll"
    assert S.apply_choice(g, idx, "done", []) is None
    assert g["trick"] is None and g["current_index"] == 1 - idx
    # Bust: bury a huge die
    idx2 = g["current_index"]
    p2 = g["players"][idx2]
    p2["yard"] = [7]
    assert S.choose_trick(g, idx2, "run", []) is None
    g["trick"]["dice"] = [2, 2, 2]
    g["pending"] = {"kind": "place", "player": idx2, "only_num": None,
                    "hunt_limit": None, "search": False, "placed_sum": 0}
    assert S.do_place(g, idx2, 0, ("yard",), []) is None
    assert yard_total_check(p2) == 0 and all(not d["placed"] for d in p2["dogs"])


def yard_total_check(p):
    return sum(p["yard"])


def test_score_action_and_autoscore():
    g = mk(2)
    idx = g["current_index"]
    p = g["players"][idx]
    peb = next(d for d in g["dog_deck"] if d["slug"] == "pebble")
    g["dog_deck"].remove(peb)
    peb["placed"] = {0: 1, 1: 3, 2: 4}
    p["dogs"][0] = peb
    assert S.score_action(g, idx, []) is None
    assert peb in p["scored"] and len(p["scored"]) == 1
    assert len(p["dogs"]) == 2  # drew a replacement (cap 6 not hit)
    # Auto-score: complete all dogs during a trick -> scored instantly
    p["dogs"] = []
    burt = next(d for d in g["dog_deck"] if d["slug"] == "burt")
    g["dog_deck"].remove(burt)
    burt["placed"] = {0: 1}
    p["dogs"].append(burt)
    p["scored"] = [peb]
    g["current_index"] = idx
    g["trick"] = S._fresh_trick("walk", idx)
    g["trick"]["rolled_steps"] = {0}  # pretend the Walk roll already happened
    g["trick"]["dice"] = [1]
    g["pending"] = {"kind": "place", "player": idx, "only_num": None,
                    "hunt_limit": None, "search": False, "placed_sum": 0}
    # Burt is already complete before the placement; placing on a *new*
    # drawn dog is not possible, so use a fresh incomplete dog instead:
    gum = next(d for d in g["dog_deck"] if d["slug"] == "gumbo")
    gum["placed"] = {0: 2, 1: 6}
    p["dogs"] = [gum]
    assert S.do_place(g, idx, 0, ("dog", gum["iid"], 2), []) is None
    assert gum not in p["scored"] and S.dog_complete(gum)  # manual scoring only
    # finish the trick, then score it as its own action
    while g["trick"] and g["pending"] and g["pending"]["kind"] == "place":
        assert S.do_place(g, idx, 0, ("yard",), []) is None
    if g["pending"]:
        assert S.apply_choice(g, idx, "done", []) is None
    assert g["trick"] is None and g["current_index"] == 1 - idx
    g["current_index"] = idx
    assert S.score_action(g, idx, []) is None
    assert gum in p["scored"] and len(p["scored"]) == 2


def test_reroll_and_win():
    g = mk(2)
    idx = g["current_index"]
    p = g["players"][idx]
    p["treats"] = 2
    assert S.choose_trick(g, idx, "walk", []) is None
    assert g["pending"]["kind"] == "place"
    before = list(g["trick"]["dice"])
    assert S.do_reroll(g, idx, None, []) is None
    assert p["treats"] == 1
    assert len(g["trick"]["dice"]) == 2
    # Finish trick
    while g["trick"] and g["pending"] and g["pending"]["kind"] == "place":
        assert S.do_place(g, idx, 0, ("yard",), []) is None
    if g["pending"]:
        assert S.apply_choice(g, idx, "done", []) is None
    assert g["trick"] is None
    # Win: 5 scored + complete one more via score action
    p["scored"] = p["scored"] + [dict(p["dogs"][0]) for _ in range(5)]
    for d in p["dogs"]:
        d["placed"] = {i: s for i, s in enumerate(d["spots"])}
    g["players"][idx]["treats"] = 1
    # force turn back to idx
    g["current_index"] = idx
    assert S.score_action(g, idx, []) is None
    assert g["phase"] == "game_end" and g["winner"] == p["user_id"]



def test_scavenge_and_search_finish():
    g = mk(2)
    idx = g["current_index"]
    p = g["players"][idx]
    p["yard"] = [5, 5]  # buried total 10: any die < 10 may be discarded
    g["tiles"].append({"slug": "scavenge", "faceup": True, "treat_on": False})
    g["tiles"].append({"slug": "search", "faceup": True, "treat_on": False})
    assert S.choose_trick(g, idx, "scavenge", []) is None
    assert g["pending"]["kind"] == "scavenge"
    # discard one die, then done -> placement pending with the rest
    assert S.apply_choice(g, idx, g["pending"]["options"][0], []) is None
    assert S.apply_choice(g, idx, "done", []) is None
    assert g["pending"]["kind"] == "place"
    while g["trick"] and g["pending"] and g["pending"]["kind"] == "place":
        assert S.do_place(g, idx, 0, ("yard",), []) is None
    assert g["trick"] is None  # trick completed, turn advanced
    # Search: place to 8 then Done via choice
    idx2 = g["current_index"]
    # Onto a dog (burying 8 would bust): Lil Beth spots [5,3]
    lb = next(d for d in g["dog_deck"] if 3 in d["spots"] and 5 in d["spots"])
    g["dog_deck"].remove(lb)
    lb["placed"] = {}
    g["players"][idx2]["dogs"] = [lb]
    assert S.choose_trick(g, idx2, "search", []) is None
    g["trick"]["dice"] = [3, 5, 2]
    # place 3 + 5 = 8 exactly on the dog, then Done
    i3 = lb["spots"].index(3); i5 = lb["spots"].index(5)
    assert S.do_place(g, idx2, 0, ("dog", lb["iid"], i3), []) is None  # 3
    assert S.do_place(g, idx2, 0, ("dog", lb["iid"], i5), []) is None  # 5
    assert S.apply_choice(g, idx2, "done", []) is None
    assert g["trick"] is None


def test_autoscore_mid_pool_continues():
    g = mk(2)
    idx = g["current_index"]
    p = g["players"][idx]
    p["yard"] = [1]
    peb = next(d for d in g["dog_deck"] if d["slug"] == "pebble")
    g["dog_deck"].remove(peb)
    peb["placed"] = {0: 1, 1: 3}  # pebble [1,3,4]
    p["dogs"] = [peb]
    assert S.choose_trick(g, idx, "walk", []) is None
    g["trick"]["dice"] = [4, 3, 3]  # 3 dice pool (patched for the test)
    p["treats"] = 0  # no reroll window: remaining dice auto-bury if unplaceable
    g["pending"]["dice"] = None
    # Place the 4 on Pebble -> completes the only dog; scoring is manual now,
    # so the dog stays complete in the pack and the trick continues.
    assert S.do_place(g, idx, 0, ("dog", peb["iid"], 2), []) is None
    assert peb not in p["scored"] and S.dog_complete(peb)
    assert g["trick"] is not None and g["pending"] is not None
    while g["trick"] and g["pending"] and g["pending"]["kind"] == "place":
        assert S.do_place(g, idx, 0, ("yard",), []) is None
    if g["pending"]:
        assert S.apply_choice(g, idx, "done", []) is None
    assert g["trick"] is None


def test_auto_place():
    g = mk(2)
    idx = g["current_index"]
    p = g["players"][idx]
    p["treats"] = 0
    peb = next(d for d in g["dog_deck"] if d["slug"] == "pebble")
    g["dog_deck"].remove(peb)
    peb["placed"] = {0: 1}
    p["dogs"] = [peb]
    assert S.choose_trick(g, idx, "walk", []) is None
    g["trick"]["dice"] = [3, 4, 2, 6]
    assert S.auto_place(g, idx, []) is None
    assert peb["placed"] == {0: 1, 1: 3, 2: 4}
    assert g["trick"]["dice"] == [2, 6]  # unplaceable dice stay in the pool
    # Hunt/Search-style pools are excluded from auto-place
    g["trick"]["dice"] = [3]
    g["pending"]["hunt_limit"] = 2
    assert S.auto_place(g, idx, []) == "auto-place is not available for this trick's dice"


def test_autobury_single_die_only():
    g = mk(2)
    idx = g["current_index"]
    p = g["players"][idx]
    p["treats"] = 0
    peb = next(d for d in g["dog_deck"] if d["slug"] == "pebble")
    g["dog_deck"].remove(peb)
    p["dogs"] = [peb]
    assert S.choose_trick(g, idx, "walk", []) is None
    g["trick"]["dice"] = [6, 5]  # pebble spots are [1,3,4]: both unplaceable
    g["pending"] = {"kind": "place", "player": idx, "only_num": None,
                    "hunt_limit": None, "search": False, "placed_sum": 0}
    # multi-die pool: the 6 buries manually; the last die (5) has no legal
    # spot, so it auto-buries per _autobury (yard 1+6+5=12) and busts the
    # turn — the trick ends and the yard is discarded.
    assert S.do_place(g, idx, 0, ("yard",), []) is None
    assert g["trick"] is None and p["yard"] == []
    # last die unplaceable with no treats: next placement attempt is moot,
    # it auto-buries instead (pool empties, trick advances)
    g["players"][idx]["treats"] = 0
    # simulate by calling autobury through a fresh single-die situation:
    g2 = mk(2)
    i2 = g2["current_index"]
    i2p = g2["players"][i2]
    i2p["treats"] = 0
    peb2 = next(d for d in g2["dog_deck"] if d["slug"] == "pebble")
    g2["dog_deck"].remove(peb2)
    i2p["dogs"] = [peb2]
    assert S.choose_trick(g2, i2, "walk", []) is None
    g2["trick"]["dice"] = [6]
    g2["trick"]["placed_roll"] = 1
    assert S._autobury(g2, []) is True
    assert g2["trick"]["dice"] == [] and 6 in i2p["yard"]


def test_lobby_has_how_to_play_button():
    # FB-0070: the Spots lobby has a "🎥 How to play" button that opens the
    # how-to-play video, both on the Telegram board and in the Mini App lobby.
    import bot as BOT

    g = S.new_game(-1004393094474, 1, "Alice")
    kb = BOT.spots_keyboard(g)
    flat = [b for row in kb for b in row]
    howto = [b for b in flat if b.get("text") == "🎥 How to play"]
    assert len(howto) == 1
    assert howto[0].get("url") == BOT.SPOTS_HOW_TO_PLAY_URL
    assert "youtu.be/I5c3HI46qpM" in howto[0]["url"]
    js = open(os.path.join(ROOT, "assets", "spots", "scripts", "spots.js")).read()
    assert "SPOTS_HOW_TO_PLAY_URL" in js
    assert "youtu.be/I5c3HI46qpM" in js
    assert "openLink" in js
    assert "spotsHowTo" in js
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert 'id="spotsHowTo"' in html
    assert "🎥 How to play" in html


def test_trick_tiles_enlarge_on_hover_and_show_description():
    # FB-0177: hovering a trick tile enlarges it x2, and every tile shows
    # its steps underneath — the small print on the card, transcribed from
    # the real tile art, so it is readable at a glance (and on touch, where
    # there is no hover). The description map must cover every trick the
    # engine knows, and every tile image on disk.
    import re
    js = open(os.path.join(ROOT, "assets", "spots", "scripts", "spots.js")).read()
    assert "SP_TILE_DESC" in js
    assert "spTileName" in js
    assert "spTileDesc" in js
    assert "tilewrap" in js
    assert "tiledesc" in js
    block = js.split("SP_TILE_DESC = {", 1)[1].split("};", 1)[0]
    descs = dict(re.findall(r"'([a-z-]+)': \"([^\"]+)\"", block))
    assert set(descs) == set(S.ALL_TILES), set(S.ALL_TILES) ^ set(descs)
    assert set(descs) == set(S.TRICK_STEPS), set(S.TRICK_STEPS) ^ set(descs)
    assert all(v.strip() for v in descs.values())
    for slug in descs:
        assert os.path.exists(os.path.join(
            ROOT, "assets", "spots", "images", "spots_tiles", slug + ".jpg")), slug
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert ".tiley:hover{transform:scale(2)" in html
    assert ".tilewrap{" in html
    assert ".tiledesc{" in html
    assert "spots.js?v=19" in html
    import bot as BOT
    assert BOT.WEB_VER >= 200



# ---------------- NPC autoplay (FB-0302) ----------------

def _npc_game(n=2, seed=1, tiles=None):
    g = mk(n, seed=seed)
    for p in g["players"]:
        p["npc"] = True
    if tiles:
        g["tiles"] = [{"slug": s, "faceup": True, "treat_on": 0} for s in tiles]
    return g


def _actor_is_npc(g):
    idx = S._npc_actor(g)
    return idx is not None and bool(g["players"][idx].get("npc"))


def test_npc_turn_auto_resolves_to_human():
    g = mk(2, seed=3)
    g["players"][1]["npc"] = True
    g["current_index"] = 1
    g["trick"] = None
    g["pending"] = None
    ev = []
    S.autoplay_npcs(g, ev, rng=random.Random(3))
    assert ev, "NPC moves should be visible in events"
    assert g["phase"] == "game_end" or not _actor_is_npc(g)


def test_npc_pending_placement_auto_resolves():
    g = mk(2, seed=5)
    g["players"][1]["npc"] = True
    g["current_index"] = 1
    g["trick"] = None
    g["pending"] = None
    ev = []
    assert S.choose_trick(g, 1, "walk", ev) is None
    S.autoplay_npcs(g, ev, rng=random.Random(5))
    assert g["phase"] == "game_end" or not _actor_is_npc(g)


def test_npc_vs_npc_full_games_finish():
    for seed in range(8):
        for n in (2, 4):
            g = _npc_game(n, seed=seed * 10 + n)
            ev = []
            S.autoplay_npcs(g, ev, rng=random.Random(seed))
            assert g["phase"] == "game_end", (seed, n, g["pending"], g["trick"])
            winner = next(p for p in g["players"] if p["user_id"] == g["winner"])
            assert len(winner["scored"]) >= S.WIN_SCORED


def test_npc_vs_npc_all_trick_tiles_finish():
    # Every trick tile in play: exercises the exotic pending choices
    # (choose_number, scavenge, trot, dig, bolt_count, dogpile_take...).
    for seed in range(6):
        g = _npc_game(3, seed=900 + seed, tiles=S.ALL_TILES)
        ev = []
        S.autoplay_npcs(g, ev, rng=random.Random(seed))
        assert g["phase"] == "game_end", (seed, g["pending"], g["trick"])


def _human_random_move(g, idx, rng, ev):
    pend = g.get("pending")
    if pend:
        kind = pend["kind"]
        if kind == "place":
            dice = g["trick"]["dice"]
            pos = rng.randrange(len(dice))
            die = dice[pos]
            spots = [(d["iid"], si) for d in g["players"][idx]["dogs"]
                     for si, s in enumerate(d["spots"])
                     if s == die and si not in d.get("placed", {})]
            err = "not placed"
            if spots and rng.random() < 0.85:
                iid, si = rng.choice(spots)
                err = S.do_place(g, idx, pos, ("dog", iid, si), ev)
            if err is not None:
                if pend.get("search"):
                    err = S.apply_choice(g, idx, "done", ev)
                else:
                    err = S.do_place(g, idx, pos, ("yard",), ev)
            assert err is None, err
        elif kind == "optional_roll":
            assert S.apply_choice(g, idx, rng.choice(["roll", "done"]), ev) is None
        elif kind == "repeat":
            assert S.apply_choice(g, idx, rng.choice(["repeat", "done"]), ev) is None
        elif kind in ("scavenge", "dig"):
            assert S.apply_choice(g, idx, "done", ev) is None
        else:
            assert S.apply_choice(g, idx, rng.choice(pend["options"]), ev) is None
        return
    completed = [d for d in g["players"][idx]["dogs"] if S.dog_complete(d)]
    faceup = [t["slug"] for t in g["tiles"] if t["faceup"]]
    if completed and (rng.random() < 0.5 or not faceup):
        assert S.score_action(g, idx, ev) is None
    else:
        assert S.choose_trick(g, idx, rng.choice(faceup), ev) is None


def test_human_random_plus_npc_full_games_finish():
    for seed in range(6):
        rng = random.Random(400 + seed)
        g = mk(3, seed=seed)
        g["players"][1]["npc"] = True
        g["players"][2]["npc"] = True
        ev = []
        for _ in range(5000):
            S.autoplay_npcs(g, ev, rng=rng)
            if g["phase"] == "game_end":
                break
            assert not _actor_is_npc(g), "autoplay left an NPC to act"
            _human_random_move(g, S._npc_actor(g), rng, ev)
        assert g["phase"] == "game_end", seed

def _replay_setup():
    # Ada to move, NPC seeded with broad dog-spot coverage and only
    # Beg/Run faceup, so Ada's Beg hands the NPC a long Run turn.
    import bot as BOT
    g = S.new_game(7, 42, "Ada")
    assert BOT.add_npc("spots", g) is None
    random.seed(11)
    assert S.start_game(g, []) is None
    g["current_index"] = 0
    g["trick"] = None
    g["pending"] = None
    for t in g["tiles"]:
        t["faceup"] = t["slug"] in ("beg", "run")
    npc = g["players"][1]
    dogs = []
    for slug in ("pebble", "gumbo", "burt"):
        d = next(d for d in g["dog_deck"] if d["slug"] == slug)
        g["dog_deck"].remove(d)
        d["placed"] = {}
        dogs.append(d)
    npc["dogs"] = dogs
    npc["yard"] = [1]
    npc["treats"] = 1
    return g


def test_npc_replay_frames_tick_through_turn():
    # Replay ticks: on_step fires before the first NPC decision and
    # after each trick choice / placement / choice, never on a human
    # turn; the dice pool shrinks frame by frame.
    g = _replay_setup()
    frames = []

    def snap(gg):
        t = gg.get("trick")
        npc = gg["players"][1]
        frames.append((gg["current_index"], t["tile"] if t else None,
                       tuple(t["dice"]) if t else (),
                       gg["pending"]["kind"] if gg.get("pending") else None,
                       sum(len(d.get("placed", {})) for d in npc["dogs"]),
                       tuple(npc["yard"])))

    S.autoplay_npcs(g, [], on_step=snap)
    assert frames == []  # human to act: nothing to tick
    random.seed(3)
    assert S.choose_trick(g, 0, "beg", []) is None
    S.autoplay_npcs(g, [], on_step=snap)
    assert len(frames) == 10, frames
    # Opening frame: NPC to move, no trick yet.
    assert frames[0] == (1, None, (), None, 0, (1,))
    # Second frame: Run chosen, three dice rolled, placement pending.
    assert frames[1][1] == "run" and len(frames[1][2]) == 3
    assert frames[1][3] == "place"
    # Dice land one by one on the dogs.
    placed = [f[4] for f in frames]
    assert placed == sorted(placed) and placed[-1] == 4
    # Final frame is the settled state, back to Ada.
    assert frames[-1][0] == 0 and frames[-1][1] is None
    assert g["current_index"] == 0 and g["trick"] is None


def test_npc_replay_frames_are_snapshots_not_views():
    # Bot-level: frames from spots_api_move are board_json snapshots;
    # later moves must not rewrite earlier frames, and the last frame
    # equals the final board.
    import copy
    from unittest.mock import patch
    import bot as BOT

    g = _replay_setup()
    state = {"spots": {"7": g}}
    replay = []
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        random.seed(3)
        _, err = BOT.spots_api_move(state, 7, 42,
                                    {"action": "trick", "tile": "beg"},
                                    replay=replay)
        assert err is None
    assert len(replay) > 2
    assert replay[0]["current_index"] == 1 and replay[0]["trick"] is None
    assert replay[1]["trick"]["tile"] == "run"
    assert len(replay[1]["trick"]["dice"]) == 3
    assert replay[-1] == BOT.spots_board_json(g, 42)
    assert replay[-1]["current_index"] == 0
    frozen = copy.deepcopy(replay)
    # Play on: Ada begs again and the NPC takes another turn; earlier
    # frames must not mutate with the live game (tiles/players/dogs
    # reference live structures, hence the deepcopy snapshotter).
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        _, err = BOT.spots_api_move(state, 7, 42,
                                    {"action": "trick", "tile": "beg"})
        assert err is None
    assert replay == frozen


def test_npc_replay_pacing_wired():
    # Typical Spots NPC turn is ~5 frames (flat 700ms), but repeat
    # tricks / back-to-back NPCs run long, so the client caps the
    # whole replay via the shared stepper's opt-in maxTotalMs; the
    # constant lives in spots.js to tune.
    js = open(os.path.join(ROOT, "assets", "spots", "scripts",
                           "spots.js")).read()
    assert "window.NPC_REPLAY.play" in js
    assert "npc_replay" in js
    assert "SP_REPLAY_MAX_MS=5600" in js
    assert "maxTotalMs:SP_REPLAY_MAX_MS" in js
    assert "is playing… tap to skip" in js
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    assert "spots.js?v=19" in html


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("all spots tests passed")
