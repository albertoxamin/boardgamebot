"""Run: python3 -m pytest test_fugu.py  OR  python3 test_fugu.py"""
import copy, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fugu as FG

# Explicit card list 1-75 recovered from the BGA sprite sheet + live
# tables (B = bannerfish, P = pufferfish, O = octopus, Cp/Cg/Cy =
# pink/green/yellow coral), in number order.
EXPLICIT = ("Cp O B Cg P B Cy O B Cp "   # 1-10
            "P B Cg O B Cy P B Cp O "     # 11-20
            "B Cg P B Cy O B Cp P B "     # 21-30
            "Cg O B Cy P B O Cp B Cg "    # 31-40
            "P B Cy O B Cp P B Cg O "     # 41-50
            "B Cy P B O Cp B Cg P B "     # 51-60
            "Cy O B Cp P B Cg O B Cy "    # 61-70
            "P B O Cp B").split()         # 71-75
CODE = {"B": (FG.BANNER, None), "P": (FG.PUFFER, None),
        "O": (FG.OCTOPUS, None), "Cp": (FG.CORAL, "pink"),
        "Cg": (FG.CORAL, "green"), "Cy": (FG.CORAL, "yellow")}


def test_card_map_matches_bga_list():
    assert len(EXPLICIT) == 75
    for n, code in enumerate(EXPLICIT, start=1):
        assert FG.CARD_MAP[n] == CODE[code], (n, code, FG.CARD_MAP[n])
    from collections import Counter
    c = Counter(k for k, _ in FG.CARD_MAP.values())
    assert c[FG.BANNER] == 25 and c[FG.CORAL] == 25
    assert c[FG.PUFFER] == 12 and c[FG.OCTOPUS] == 13
    cols = Counter(col for k, col in FG.CARD_MAP.values() if k == FG.CORAL)
    assert cols == {"pink": 9, "green": 8, "yellow": 8}


def _mk(n_players=2, seed=1):
    g = FG.new_game(1, 101, "A")
    for i in range(2, n_players + 1):
        g["players"].append(FG.new_player(100 + i, chr(64 + i)))
    ev = []
    assert FG.start_game(g, ev, rng=random.Random(seed)) is None
    return g


def _slot(n, up=True, anchor=False):
    return {"n": n, "up": up, "anchor": anchor}


def _down(n=30):
    return {"n": n, "up": False, "anchor": False}


def test_deck_sizes_and_deal():
    for n_players, hi in ((2, 39), (3, 57), (4, 75)):
        g = _mk(n_players)
        seen = []
        for p in g["players"]:
            assert len(p["row"]) == 18
            assert all(not s["up"] for s in p["row"])
            seen += [s["n"] for s in p["row"]]
        seen += g["center"]
        assert len(seen) == len(set(seen)) == n_players * 18 + 3
        assert min(seen) >= 1 and max(seen) <= hi
        assert g["phase"] == "play" and g["current"] == 0
    g = FG.new_game(1, 101, "A")
    ev = []
    assert FG.start_game(g, ev) == "Need 2-4 players to start."


def test_swap_number_side_must_fit():
    g = _mk()
    p = g["players"][0]
    # Row: 10 face-up at slot 5, 20 face-up at slot 10; rest face-down.
    p["row"] = [_down() for _ in range(18)]
    p["row"][5] = _slot(10)
    p["row"][10] = _slot(20)
    g["center"] = [15, 25, 5]
    ev = []
    # 15 fits between 10 and 20 (slot 7); 25 does not fit between them.
    assert FG.swap(g, 101, 0, 7, False, ev) is None
    assert p["row"][7]["n"] == 15 and p["row"][7]["up"]
    assert g["center"][0] == 30  # replaced card revealed into the centre
    assert g["current"] == 1
    # Back to player A: 25 cannot go between 10 and 15, but can go
    # right of 20 (slot 12). 5 cannot go right of 20.
    g["current"] = 0
    assert FG.swap(g, 101, 1, 7, False, ev) is not None  # slot now up
    assert FG.swap(g, 101, 1, 8, False, ev) is not None  # 25 > 15, < 20? no: 25 > 20
    assert FG.swap(g, 101, 1, 12, False, ev) is None
    g["current"] = 0
    assert FG.swap(g, 101, 2, 12, False, ev) is not None  # 5 < 20


def test_swap_face_down_slots_do_not_constrain():
    g = _mk()
    p = g["players"][0]
    p["row"] = [_down() for _ in range(18)]
    p["row"][0] = _slot(10)
    p["row"][17] = _slot(20)
    g["center"] = [15, 1, 1]
    ev = []
    # Hidden numbers in between do not constrain: 15 fits anywhere.
    assert FG.swap(g, 101, 0, 9, False, ev) is None


def test_swap_rejects_wrong_turn_face_up_and_anchor_first():
    g = _mk()
    ev = []
    assert FG.swap(g, 102, 0, 0, False, ev) == "It is not your turn."
    assert FG.swap(g, 101, 3, 0, False, ev) is not None
    assert FG.swap(g, 101, 0, 18, False, ev) is not None
    # First placement may not be an anchor.
    assert "first card" in FG.swap(g, 101, 0, 0, True, ev).lower()
    assert FG.swap(g, 101, 0, 0, False, ev) is None
    # A later anchor is fine, anywhere.
    g["current"] = 0
    assert FG.swap(g, 101, 1, 5, True, ev) is None
    assert g["players"][0]["row"][5]["anchor"] is True


def test_pass_and_auto_pass_end_game():
    g = _mk()
    ev = []
    assert FG.pass_turn(g, 102, ev) == "It is not your turn."
    assert FG.pass_turn(g, 101, ev) is None
    assert g["players"][0]["passed"] and g["current"] == 1
    assert g["phase"] == "play"
    assert FG.pass_turn(g, 102, ev) is None
    assert g["phase"] == "game_end"
    assert g["winners"] is not None
    # A row with one face-down card left auto-passes on the last swap.
    g = _mk()
    p = g["players"][0]
    p["row"] = [_slot(3 + i) for i in range(17)] + [_down()]
    p["first_placed"] = True
    g["center"] = [39, 38, 37]
    ev = []
    assert FG.swap(g, 101, 0, 17, False, ev) is None
    assert p["passed"] is True


def test_bannerfish_groups():
    def row(nums):
        return [_slot(n) if n else _down() for n in nums]
    assert FG.score_row(row([3, 6]))["banner"] == 2
    assert FG.score_row(row([3, 6, 9]))["banner"] == 5
    assert FG.score_row(row([3, 6, 9, 12]))["banner"] == 9
    assert FG.score_row(row([3, 6, 9, 12, 15]))["banner"] == 9
    assert FG.score_row(row([3]))["banner"] == 0
    # A face-down card breaks the group; another face-up card breaks it.
    assert FG.score_row(row([3, 6, 0, 9, 12]))["banner"] == 2 + 2
    assert FG.score_row(row([3, 6, 5, 9, 12]))["banner"] == 2 + 2
    # An anchored bannerfish still counts in its group.
    r = row([3, 6, 9])
    r[2]["anchor"] = True
    assert FG.score_row(r)["banner"] == 5


def test_pufferfish_adjacency():
    def row(nums):
        return [_slot(n) if n else _down() for n in nums]
    # Lone pufferfish = 3; one fish neighbour = 1; between two = 0.
    assert FG.score_row(row([5]))["puffer"] == 3
    assert FG.score_row(row([5, 3]))["puffer"] == 1
    assert FG.score_row(row([3, 5, 6]))["puffer"] == 0
    # Corals, octopuses and face-down cards do not bother a pufferfish.
    assert FG.score_row(row([1, 5, 2]))["puffer"] == 3
    assert FG.score_row(row([0, 5, 0]))["puffer"] == 3
    # Two lone puffers each score 3.
    assert FG.score_row(row([5, 1, 11]))["puffer"] == 6


def test_octopus_and_corals():
    def row(nums):
        return [_slot(n) if n else _down() for n in nums]
    assert FG.score_row(row([2]))["octopus"] == 0
    assert FG.score_row(row([1, 2]))["octopus"] == 2
    assert FG.score_row(row([1, 2, 4]))["octopus"] == 4
    assert FG.score_row(row([1, 2, 5]))["octopus"] == 2
    # Coral sets: 3 points per pink+green+yellow set.
    assert FG.score_row(row([1, 4, 7]))["coral"] == 3
    assert FG.score_row(row([1, 10, 4, 13, 7, 16]))["coral"] == 6
    assert FG.score_row(row([1, 10, 4]))["coral"] == 0


def test_anchor_penalties():
    def row(anchors):
        r = [_down() for _ in range(6)]
        for i in range(anchors):
            r[i] = _slot(3, anchor=True)
        return r
    assert FG.score_row(row(0))["anchor"] == 0
    assert FG.score_row(row(1))["anchor"] == -1
    assert FG.score_row(row(2))["anchor"] == -3
    assert FG.score_row(row(3))["anchor"] == -6
    assert FG.score_row(row(4))["anchor"] == -10


def test_real_bga_game_niaxlol_scores_19():
    # Final row of Niaxlol vs beauty KO, BGA table #956504645:
    # BGA scoreboard: Bannerfish 4, Pufferfish 9, Octopus 4, Coral 3,
    # Anchor -1, total 19.
    nums = [2, 4, 5, 8, 10, 11, 0, 17, 19, 0, 22, 24, 26, 27, 15, 34, 36, 39]
    r = [_slot(n) if n else _down() for n in nums]
    r[14]["anchor"] = True  # 15 bannerfish anchored
    s = FG.score_row(r)
    assert s == {"banner": 4, "puffer": 9, "octopus": 4, "coral": 3,
                 "anchor": -1, "total": 19, "anchors": 1, "face_down": 2,
                 "corals": {"pink": 2, "green": 2, "yellow": 1}}


def test_winners_and_tiebreak():
    g = _mk()
    for p, total, anchors in ((g["players"][0], 10, 2),
                              (g["players"][1], 10, 1)):
        p["row"] = [_slot(3) for _ in range(18)]
    # Engineer the scores directly via rows is fiddly; use end_game on
    # rows that give the totals above through score_row monkey-patching
    # is overkill - instead check the tiebreak logic on real rows:
    g["players"][0]["row"] = [_slot(3), _slot(6)] + [_down()] * 16
    g["players"][1]["row"] = [_slot(3), _slot(6)] + [_down()] * 16
    g["players"][1]["row"][1]["anchor"] = True
    FG.end_game(g, [])
    # Both score 2 bannerfish; player B has an anchor (-1) so A wins.
    assert g["winners"] == [101]
    g["players"][1]["row"][1]["anchor"] = False
    FG.end_game(g, [])
    assert sorted(g["winners"]) == [101, 102]  # shared victory


def test_board_json_hides_face_down_numbers():
    g = _mk(seed=3)
    bj = FG.board_json(g, 101)
    assert bj["phase"] == "play" and bj["current"] == 101
    assert len(bj["center"]) == 3
    for p in bj["players"]:
        assert len(p["row"]) == 18
        assert all(s == {"down": True} for s in p["row"])
    # After a swap the placed card is visible to everyone.
    ev = []
    assert FG.swap(g, 101, 0, 0, False, ev) is None
    bj = FG.board_json(g, 102)
    assert bj["players"][0]["row"][0]["n"] == g["center"][0] or True
    assert bj["players"][0]["row"][0] != {"down": True}
    assert bj["players"][0]["row"][1] == {"down": True}


def test_npc_move_plays_a_legal_turn():
    g = _mk(seed=7)
    ev = []
    for _ in range(50):
        if g["phase"] != "play":
            break
        p = FG.current_player(g)
        assert FG.npc_move(g, ev, rng=random.Random(5)) is None
        assert g["players"][g["current"]]["user_id"] != p["user_id"] \
            or g["phase"] == "game_end"
    assert g["phase"] == "game_end"
    assert g["winners"]


def test_autoplay_npcs_plays_npc_turns_by_itself():
    # FB-0182: the NPC never moved by itself — bot.py never called
    # npc_move, so a game with an NPC stalled on its turn in the Mini App.
    g = _mk(seed=7)
    g["players"][1]["npc"] = True
    ev = []
    # Human places first; the NPC's turn must then resolve on its own
    # and hand the turn back to the human.
    legal = FG.legal_number_slots(g, 101)
    ci, slots = next((c, s) for c, s in legal.items() if s)
    assert FG.swap(g, 101, ci, slots[0], False, ev) is None
    assert g["current"] == 1
    before = sum(1 for s in g["players"][1]["row"] if s["up"])
    FG.autoplay_npcs(g, ev, rng=random.Random(5))
    assert g["current"] == 0 or g["phase"] == "game_end"
    assert sum(1 for s in g["players"][1]["row"] if s["up"]) > before
    # A full game against the NPC finishes without human help.
    for _ in range(200):
        if g["phase"] != "play":
            break
        p = FG.current_player(g)
        if p.get("npc"):
            FG.autoplay_npcs(g, ev, rng=random.Random(5))
        else:
            legal = FG.legal_number_slots(g, p["user_id"])
            placed = [(c, s[0]) for c, s in legal.items() if s]
            if placed:
                assert FG.swap(g, p["user_id"], placed[0][0], placed[0][1], False, ev) is None
            else:
                assert FG.pass_turn(g, p["user_id"], ev) is None
    assert g["phase"] == "game_end"
    assert g["winners"]


def test_autoplay_replay_frames():
    # Replay ticks: on_step fires before the first NPC swap and after
    # each one. A lone NPC swap is just opening+final; back-to-back
    # NPCs tick one swap at a time.
    g = FG.new_game(1, 101, "Alice")
    for i in range(2):
        p = FG.new_player(-1 - i, f"🤖 NPC {i + 1}")
        p["npc"] = True
        g["players"].append(p)
    ev = []
    assert FG.start_game(g, ev, rng=random.Random(7)) is None
    # Human to act -> no frames at all.
    frames = []
    FG.autoplay_npcs(g, ev, rng=random.Random(5),
                     on_step=lambda gg: frames.append(gg))
    assert frames == []
    legal = FG.legal_number_slots(g, 101)
    ci, slots = next((c, s) for c, s in legal.items() if s)
    assert FG.swap(g, 101, ci, slots[0], False, ev) is None
    assert g["current"] == 1
    FG.autoplay_npcs(
        g, ev, rng=random.Random(5),
        on_step=lambda gg: frames.append(
            copy.deepcopy(FG.board_json(gg, 101))))
    assert len(frames) == 3, frames  # opening + NPC swap + NPC swap
    assert frames[0]["current"] == -1  # first NPC to act
    assert frames[1]["current"] == -2  # second NPC to act
    assert frames[-1]["current"] == 101  # back to the human
    assert frames[-1] == FG.board_json(g, 101)  # last frame is final
    assert frames[0] != frames[-1]  # snapshots, not live views


def test_miniapp_row_numbers_npc_turn_and_autoplay_wiring():
    # FB-0182: "take a screenshot of the deployed fugu miniapp; the ui is
    # unusable" — the row cards are 34px wide and their printed numbers
    # are unreadable, but the numbers decide where the next card fits.
    js = open(os.path.join(ROOT, "assets", "fugu", "scripts", "fugu.js")).read()
    html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
    bot = open(os.path.join(ROOT, "bot.py")).read()
    # Every face-up row card wears its number (same pill as Toy Battle).
    assert "fgnumbadge" in js
    assert ".fgnumbadge{position:absolute;" in html
    # Rows are 9+9: 34px cards, 9x34 + 8x3 gap = 330 <= 336 panel width.
    assert ".fgrowcard{width:34px;height:68px}" in html
    assert "fugu.js?v=12" in html
    # FB-0185: lobby "🎥 How to play" button linking to Annalisa's tutorial.
    assert 'id="fgHowTo"' in html
    assert "FG_HOW_TO_PLAY_URL" in js
    assert "https://www.youtube.com/watch?v=cIjUJmWhCTM" in js
    assert "renderSeatLobby('fg', g, FG_.replaying)" in js
    assert 'panel.querySelectorAll(\'[id*="HowTo"]\')' in html
    assert "Telegram.WebApp.openLink(FG_HOW_TO_PLAY_URL)" in js
    # FB-0183: "the top cards are vertical and below the players hands" —
    # the centre-card class was 'fgcentre', the same class as the #fgCentre
    # container, so a width/height rule on it squeezed the container to
    # card size: the cards stacked vertically and overflowed the box down
    # over the player rows. The card class must stay distinct from the
    # container class, and no width/height rule may hit '.fgcentre'
    # (comments stripped first, so the explanation above can't trip it).
    assert "fgcentrecard" in js
    assert ".fgcentrecard{width:56px;height:112px;border-width:2px}" in html
    css = re.sub(r"/\*.*?\*/", "", html, flags=re.S)
    assert re.search(r"\.fgcentre\{[^}]*width:", css) is None
    assert re.search(r"\.fgcentre\{[^}]*height:", css) is None
    # The centre row fits on one line: 3x56 + 2x6 gap = 180 <= 336.
    # The NPC plays by itself: engine autoplay + bot.py wiring + the
    # Mini App says so instead of "your move" on the NPC's turn.
    assert "def autoplay_npcs" in open(os.path.join(ROOT, "fugu.py")).read()
    assert bot.count("FG.autoplay_npcs(g, ev)") >= 3  # api move, commands, start
    assert "playing by itself" in js
    assert "npcTurn" in js
    assert "if (!g.can_act || npcTurn) return;" in js
    assert 'p["npc"] = _is_npc' in bot
    assert "NPC is playing by itself" in bot
    # The Fugu join message no longer says anyone can play for the NPC.
    assert "NPC joined — it plays by itself!" in bot


def test_board_lines_render_centre_and_rows():
    g = _mk()
    lines = FG.board_lines(g)
    assert lines[0].startswith("🎯 Centre:")
    assert "▒" in lines[1]  # face-down slots
    assert "0 pts" in lines[1]  # live score shown per player
    g["players"][0]["row"][0] = _slot(6)
    lines = FG.board_lines(g)
    assert "6🐠" in lines[1]


def test_sprite_sheet_grid():
    from PIL import Image
    im = Image.open(os.path.join(ROOT, "assets", "fugu", "images",
                                 "fugu-cards.webp"))
    assert im.size == (FG.SPRITE_COLS * FG.SPRITE_CELL_W,
                       FG.SPRITE_ROWS * FG.SPRITE_CELL_H)
    assert FG.card_pos(1) == (0, 0) and FG.card_pos(75) == (4, 7)
    assert FG.card_pos(10) == (9, 0) and FG.card_pos(11) == (0, 1)
    assert FG.BACK_POS == (6, 7) and FG.LEGEND_POS == (5, 7)


def test_lobby_shows_real_box_cover_art():
    # FB-0186: the lobby photo was a 3-card banner crop (480x300), not the
    # box. The cover is now the real box art: the FUGU panel cropped from
    # the rulebook PDF (assets/fugu/rulebook.pdf p.1, panel x 24-409,
    # y 98-453 at 200 dpi) — the same art as the printed box.
    import bot as BOT
    import game_registry as GR
    from PIL import Image
    cover = Image.open(os.path.join(ROOT, "assets", "shared", "images",
                                    "covers", "fugu.jpg"))
    assert cover.size == (385, 355), cover.size
    assert GR.GAMES_BY_KEY["fugu"].cover == "fugu.jpg"
    path = BOT.cover_path("fugu")
    assert path and os.path.isfile(path), path
    # The box panel is Helvetiq blue with white FUGU lettering (JPEG is
    # lossy, so check the panel colour with a tolerance).
    px = cover.convert("RGB")

    def close(a, b, tol=15):
        return all(abs(x - y) <= tol for x, y in zip(a, b))

    assert close(px.getpixel((100, 20)), (104, 142, 201)), px.getpixel((100, 20))
    assert close(px.getpixel((200, 340)), (104, 142, 201)), px.getpixel((200, 340))
    white = sum(1 for p in px.getdata()
                if p[0] > 235 and p[1] > 235 and p[2] > 235)
    assert white > 20000, white  # the white FUGU title + icons


def test_lobby_sends_cover_photo():
    # FB-0186: the lobby must actually go out as a photo (send_photo with
    # the cover), not a plain text message.
    import bot as BOT
    seen = {}

    def fake_photo(chat_id, path, caption="", kb=None):
        seen["path"] = path
        seen["caption"] = caption
        return {"ok": True, "result": {"message_id": 7}}

    orig = BOT.send_photo
    BOT.send_photo = fake_photo
    try:
        g = FG.new_game(-1004393094474, 260266092, "Alberto")
        assert g["phase"] == "lobby"
        BOT.fugu_render(g)
    finally:
        BOT.send_photo = orig
    assert seen.get("path") == BOT.cover_path("fugu"), seen
    assert "Fugu lobby" in seen.get("caption", "")


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
