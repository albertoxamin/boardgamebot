import json
import os
import random
import unittest

import lodge as L

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def make_game(players=2, seed=7):
    g = L.new_game(9, 1, "Alice")
    for i in range(2, players + 1):
        g["players"].append(L.new_player(i, f"P{i}"))
    ev = []
    err = L.start_game(g, ev, rng=random.Random(seed))
    assert err is None, err
    return g, ev


def set_lodge(p, rows, guests=None):
    rows = [list(row) for row in rows]
    while len(rows) < 4:
        rows.append([0, 0])
    if guests is None:
        guests = [[0] * len(row) for row in rows]
    else:
        guests = [list(row) for row in guests]
        while len(guests) < 4:
            guests.append([0] * len(rows[len(guests)]))
    p["lodge"] = rows
    p["guests"] = guests
    L._recount_player(p)


class SetupTests(unittest.TestCase):
    def test_player_count(self):
        # FB-0193/FB-0196: Lodge is 1-4 players (official solo rules).
        g = L.new_game(1, 1, "A")
        self.assertIsNone(L.start_game(g, []))
        self.assertEqual(g["phase"], "playing")
        g = L.new_game(1, 1, "A")
        for i in range(2, 6):
            g["players"].append(L.new_player(i, f"P{i}"))
        self.assertEqual(L.start_game(g, []), "Lodge needs 1-4 players")

    def test_solo_game_starts(self):
        # FB-0193: a single player can start a solo Lodge game.
        g, _ = make_game(1)
        self.assertEqual(g["phase"], "playing")
        self.assertEqual(g["current"], 0)
        self.assertEqual(len(g["players"]), 1)

    def test_setup_counts_and_starting_rooms(self):
        g, _ = make_game(2)
        self.assertEqual(g["phase"], "playing")
        self.assertEqual(g["current"], 0)
        self.assertEqual([p["refresh_tokens"] for p in g["players"]], [2, 2])
        self.assertEqual(len(g["bag_rooms"]), 95 - 16 - 2)
        self.assertEqual(len(g["bag_guests"]), 50 - 4 - 2)
        self.assertEqual(len(g["bag_amenities"]), 22 - 4)
        self.assertEqual([len(row) for row in g["display_rooms"]], [4, 4, 4, 4])
        self.assertEqual(len(g["display_guests"]), 4)
        self.assertEqual(len(g["display_amenities"]), 4)
        for p in g["players"]:
            self.assertTrue(L._is_room(p["lodge"][0][1]))
            self.assertEqual(p["lodge"][0][0], 0)
            self.assertNotIn(L.room_color(p["lodge"][0][1]), L.guest_pair(p["valet"]))

    def test_refresh_tokens_three_and_four_players(self):
        for n in (3, 4):
            g, _ = make_game(n)
            self.assertEqual([p["refresh_tokens"] for p in g["players"]], [1] * n)


class BuildTests(unittest.TestCase):
    def test_room_must_match_floor_and_support(self):
        g, ev = make_game()
        p = g["players"][0]
        room2 = g["display_rooms"][1][0]
        self.assertIsNone(L.act(g, 0, "build_room", {"floor": 2, "slot": 1, "tile": room2}, ev))
        self.assertEqual(p["lodge"][1][1], room2)
        self.assertTrue(g["turn"]["built"])
        self.assertEqual(L.act(g, 0, "build_room", {"floor": 1, "slot": 2, "tile": g["display_rooms"][0][0]}, ev),
                         "already built this turn")

    def test_floor_one_extends_right(self):
        g, _ = make_game()
        p = g["players"][0]
        tile = g["display_rooms"][0][0]
        self.assertIsNone(L.act(g, 0, "build_room", {"floor": 1, "slot": 2, "tile": tile}, []))
        self.assertEqual(len(p["lodge"][0]), 3)
        self.assertEqual(p["lodge"][0][2], tile)

    def test_upper_floor_needs_support_below(self):
        g, _ = make_game()
        tile = g["display_rooms"][1][0]
        self.assertEqual(L.act(g, 0, "build_room", {"floor": 2, "slot": 1, "tile": tile}, []), None)
        self.assertEqual(L.act(g, 0, "end_turn", {}, []), None)
        tile3 = g["display_rooms"][2][0]
        self.assertEqual(L.act(g, 1, "build_room", {"floor": 3, "slot": 1, "tile": tile3}, []),
                         "that spot is not buildable")
        tile2 = 201
        g["display_rooms"][1][0] = tile2
        self.assertEqual(L.act(g, 1, "build_room", {"floor": 2, "slot": 1, "tile": tile2}, []), None)

    def test_amenity_refills_and_viewing_area_floor_one_forbidden(self):
        g, _ = make_game()
        g["display_amenities"] = [922, 901, 902, 903]
        before = len(g["bag_amenities"])
        self.assertEqual(L.act(g, 0, "build_amenity", {"floor": 1, "slot": 2, "tile": 922}, []),
                         "Viewing Area cannot be built on floor 1")
        self.assertIsNone(L.act(g, 0, "build_amenity", {"floor": 2, "slot": 1, "tile": 922}, []))
        self.assertNotIn(922, g["display_amenities"])
        self.assertEqual(len(g["display_amenities"]), 4)
        self.assertEqual(len(g["bag_amenities"]), before - 1)

    def test_build_options_follow_bga_buildability(self):
        g, _ = make_game()
        p = g["players"][0]
        self.assertEqual(set(L._build_slots(p)), {(1, 2), (2, 1)})

    def test_first_room_on_a_floor_must_touch_the_elevator(self):
        # FB-0218: Annalisa — "per ogni piano, la prima stanza che
        # viene costruita deve essere sempre di fianco all'ascensore".
        # With F1 rooms at slots 1-3 and floor 2 empty, the engine
        # used to offer (2, 3) — supported from below but two slots
        # away from the elevator. Rulebook p.5 rule 2: a tile must
        # share an edge with at least one existing tile; the elevator
        # is slot 0, so a floor's first tile goes at slot 1 and later
        # tiles extend right from it.
        g, _ = make_game()
        p = g["players"][0]
        set_lodge(p, [[0, 101, 102, 103], [0, 0, 0, 0],
                     [0, 0, 0, 0], [0, 0, 0, 0]])
        self.assertEqual(set(L._build_slots(p)), {(1, 4), (2, 1)})
        tile2 = g["display_rooms"][1][0]
        self.assertEqual(L.act(g, 0, "build_room",
                               {"floor": 2, "slot": 3, "tile": tile2}, []),
                         "that spot is not buildable")
        self.assertIsNone(L.act(g, 0, "build_room",
                                {"floor": 2, "slot": 1, "tile": tile2}, []))
        self.assertEqual(p["lodge"][1][1], tile2)


class GuestTests(unittest.TestCase):
    def test_display_guest_needs_matching_room_and_other_color(self):
        g, ev = make_game()
        p = g["players"][0]
        set_lodge(p, [[0, 101, 202, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        guest = L.guest_id_for(1, 2, 0)
        g["display_guests"] = [guest, L.guest_id_for(3, 4, 1), L.guest_id_for(3, 4, 2), L.guest_id_for(3, 4, 3)]
        g["turn"]["built"] = True
        self.assertIsNone(L.act(g, 0, "place_guest", {"source": "display", "guest": guest,
                                                      "floor": 1, "slot": 2}, ev))
        self.assertEqual(p["guests"][0][2], guest)
        self.assertNotIn(guest, g["display_guests"])
        self.assertTrue(g["turn"]["placed_display"])

    def test_guest_rejects_occupied_or_wrong_color(self):
        g, _ = make_game()
        p = g["players"][0]
        set_lodge(p, [[0, 101, 202, 0]], [[0, 0, 0, 0]])
        guest = L.guest_id_for(1, 2, 0)
        other = L.guest_id_for(3, 4, 0)
        g["display_guests"] = [guest, other, L.guest_id_for(2, 5, 1), L.guest_id_for(1, 5, 2)]
        g["turn"]["built"] = True
        p["guests"][0][1] = 120
        self.assertEqual(L.act(g, 0, "place_guest", {"source": "display", "guest": guest,
                                                     "floor": 1, "slot": 2}, []),
                         "guest needs a matching empty room and an adjacent room of its other color")
        self.assertEqual(L.act(g, 0, "place_guest", {"source": "display", "guest": other,
                                                     "floor": 1, "slot": 2}, []),
                         "guest needs a matching empty room and an adjacent room of its other color")

    def test_valet_placement_takes_replacement_from_display(self):
        g, _ = make_game()
        p = g["players"][0]
        set_lodge(p, [[0, 101, 202, 0]])
        valet = L.guest_id_for(1, 2, 0)
        take = L.guest_id_for(2, 5, 1)
        p["valet"] = valet
        g["display_guests"] = [take, L.guest_id_for(3, 4, 1), L.guest_id_for(3, 4, 2), L.guest_id_for(3, 4, 3)]
        g["turn"]["built"] = True
        self.assertIsNone(L.act(g, 0, "place_guest", {"source": "valet", "guest": valet,
                                                      "floor": 1, "slot": 2, "take": take}, []))
        self.assertEqual(p["valet"], take)
        self.assertNotIn(take, g["display_guests"])
        self.assertEqual(p["guests"][0][2], valet)

    def test_guest_placement_requires_build_first(self):
        g, _ = make_game()
        p = g["players"][0]
        set_lodge(p, [[0, 101, 202, 0]])
        guest = L.guest_id_for(1, 2, 0)
        g["display_guests"] = [guest] + [L.guest_id_for(3, 4, i) for i in range(1, 4)]
        self.assertEqual(L.act(g, 0, "place_guest", {"source": "display", "guest": guest,
                                                     "floor": 1, "slot": 2}, []),
                         "build a room or amenity first")


class RefreshTests(unittest.TestCase):
    def test_refresh_guests_requires_common_color_and_refills(self):
        g, ev = make_game()
        g["display_guests"] = [L.guest_id_for(1, 2, 0), L.guest_id_for(1, 3, 1),
                               L.guest_id_for(1, 4, 2), L.guest_id_for(1, 5, 3)]
        old = list(g["display_guests"])
        before = len(g["bag_guests"])
        self.assertIsNone(L.act(g, 0, "refresh_guests", {}, ev))
        self.assertEqual(len(g["display_guests"]), 4)
        self.assertNotEqual(g["display_guests"], old)
        self.assertEqual(len(g["bag_guests"]), before)
        self.assertTrue(any("guest display" in x for x in ev))

    def test_refresh_guests_rejects_mixed_display(self):
        g, _ = make_game()
        g["display_guests"] = [L.guest_id_for(1, 2, 0), L.guest_id_for(3, 4, 1),
                               L.guest_id_for(1, 5, 2), L.guest_id_for(2, 3, 3)]
        self.assertEqual(L.act(g, 0, "refresh_guests", {}, []),
                         "all display guests must share a color")

    def test_refresh_room_row_spends_token(self):
        g, ev = make_game()
        p = g["players"][0]
        tok = p["refresh_tokens"]
        self.assertIsNone(L.act(g, 0, "refresh_rooms", {"floor": 1}, ev))
        self.assertEqual(p["refresh_tokens"], tok - 1)
        self.assertEqual(len(g["display_rooms"][0]), 4)
        self.assertTrue(any("floor 1" in x for x in ev))

    def test_end_turn_compacts_empty_row(self):
        g, ev = make_game()
        g["display_rooms"][0] = [0, 0, 0, 0]
        g["display_rooms"][1] = [201, 0, 0, 0]
        g["display_rooms"][2] = [302, 0, 0, 0]
        g["display_rooms"][3] = [403, 0, 0, 0]
        before = len(g["bag_rooms"])
        g["turn"]["built"] = True
        self.assertIsNone(L.act(g, 0, "end_turn", {}, ev))
        self.assertEqual(g["display_rooms"][0][0], 201)
        self.assertEqual(g["display_rooms"][1][0], 302)
        self.assertEqual(g["display_rooms"][2][0], 403)
        self.assertNotEqual(g["display_rooms"][3][0], 0)
        self.assertLess(len(g["bag_rooms"]), before)


class ScoreTests(unittest.TestCase):
    def test_guest_floor_bonus_and_bar(self):
        g, _ = make_game()
        p = g["players"][0]
        rooms = [[0, 921, 101, 101, 101, 101]]
        guests = [[0, 0, 120, 120, 120, 120]]
        set_lodge(p, rooms, guests)
        self.assertEqual(L._score_player(p), 8 + 4 + 7)
        self.assertEqual(p["guest_total"], 4)
        self.assertEqual(p["floor_bonus"], 4)
        self.assertEqual(p["amenity_points"], 7)

    def test_guest_floor_bonus_equals_preferred_floor(self):
        # FB-0212 / rulebook p.8: a guest on its preferred floor
        # scores bonus points EQUAL to that floor (F4 -> +4), not +1.
        # Annalisa saw a guest placed on F1 when it preferred F2 —
        # legal (2 points), but the bonus must be the floor number.
        g, _ = make_game()
        p = g["players"][0]
        # Guest 124: pair (1,2), variant 4 -> prefers F4.
        self.assertEqual(L.guest_floor(124), 4)
        rooms = [[0, 921, 101, 101], [], [], [0, 101]]
        guests = [[0, 0, 0, 0], [], [], [0, 124]]
        set_lodge(p, rooms, guests)
        self.assertEqual(p["guest_total"], 1)
        self.assertEqual(p["floor_bonus"], 4)
        # 2 points for the guest + 4 floor bonus; the Bar (921) is
        # not met (only 2 purple rooms with no guests on floor 1).
        self.assertEqual(p["amenity_points"], 0)
        self.assertEqual(L._score_player(p), 2 + 4)
        # Same guest on floor 1: 2 points, no bonus.
        guests = [[0, 0, 124, 0], [], [], [0, 0]]
        set_lodge(p, rooms, guests)
        self.assertEqual(p["floor_bonus"], 0)
        self.assertEqual(L._score_player(p), 2)

    def test_indoor_pool_scores_five_same_color(self):
        g, _ = make_game()
        p = g["players"][0]
        rooms = [[0, 911, 101, 101, 101, 101, 101]]
        set_lodge(p, rooms)
        self.assertEqual(L._score_player(p), 8)

    def test_ski_storage_requires_exactly_three_red(self):
        g, _ = make_game()
        p = g["players"][0]
        set_lodge(p, [[0, 901, 501, 501, 501]])
        self.assertEqual(L._score_player(p), 5)
        set_lodge(p, [[0, 901, 501, 501, 501, 501]])
        self.assertEqual(L._score_player(p), 0)

    def test_tie_goes_to_later_turn_order(self):
        g, _ = make_game()
        for p in g["players"]:
            set_lodge(p, [[0, 921]], [[0, 120]])
        L._finish_game(g, [])
        self.assertEqual(g["scores"], [3, 3])
        self.assertEqual(g["winner"], 1)


class EndTests(unittest.TestCase):
    def test_final_round_equal_turns(self):
        g, ev = make_game()
        set_lodge(g["players"][0], [[0, 101] + [101] * 11],
                  [[0, 120] + [120] * 11])
        g["turn"]["built"] = True
        self.assertIsNone(L.act(g, 0, "end_turn", {}, ev))
        self.assertTrue(g["final_triggered"])
        self.assertEqual(g["current"], 1)
        g["turn"]["built"] = True
        self.assertIsNone(L.act(g, 1, "end_turn", {}, ev))
        self.assertEqual(g["phase"], "game_end")
        self.assertEqual([p["turns"] for p in g["players"]], [1, 1])

    def test_npc_autoplay_finishes(self):
        g, ev = make_game(2, seed=2)
        for p in g["players"]:
            p["npc"] = True
        L.autoplay_npcs(g, ev, max_turns=200)
        self.assertEqual(g["phase"], "game_end")
        self.assertTrue(g["winner"] in (0, 1))

    def test_board_json_is_serializable(self):
        g, _ = make_game()
        board = L.board_json(g, 1)
        json.dumps(board)
        self.assertEqual(board["key"], "lodge")
        self.assertEqual(len(board["display"]["rooms"]), 4)
        self.assertEqual(len(board["options"]) > 0, True)

    def test_board_json_carries_first_player(self):
        # FB-0209: the Mini App shows the ski lift board (lifts.webp)
        # with the first-player token on it, so it needs to know who
        # holds the First Player Token — the engine tracks it in
        # g["first_player"] but board_json never sent it.
        g, _ = make_game()
        board = L.board_json(g, 1)
        self.assertEqual(board["first_player"], 0)
        self.assertEqual(board["players"][0]["name"],
                         g["players"][0]["name"])


def test_lobby_shows_real_box_cover_art():
    # FB-0198: the lobby photo was a grayscale room-tile crop, not the
    # box. The cover is now the real Lodge box art Annalisa sent (the
    # PickPocket Games 3D box shot on blue, 1200x1200).
    import bot as BOT
    import game_registry as GR
    from PIL import Image
    cover = Image.open(os.path.join(ROOT, "assets", "shared", "images",
                                    "covers", "lodge.png"))
    assert cover.size == (1200, 1200), cover.size
    assert GR.GAMES_BY_KEY["lodge"].cover == "lodge.png"
    path = BOT.cover_path("lodge")
    assert path and os.path.isfile(path), path
    # Deep-blue studio background in the corners, yellow LODGE title.
    px = cover.convert("RGB")
    assert px.getpixel((60, 60)) == (0, 40, 122), px.getpixel((60, 60))
    yellow = sum(1 for p in px.getdata()
                 if p[0] > 200 and p[1] > 170 and p[2] < 110)
    assert yellow > 50000, yellow


def test_board_json_tiles_carry_descriptions():
    # FB-0204: the Mini App shows a description under every tile and
    # enlarges it on hover. The JS needs the color/amenity info from
    # board_json — and the display rooms used to reach the JS as dicts
    # that ldTile treated as numbers, so every room rendered the same
    # [0,0] sprite. Pin the contract the JS relies on.
    import bot as BOT
    g, _ = make_game(2)
    board = BOT.lodge_board_json(g, 1)
    rooms = [t for row in board["display"]["rooms"] for t in row if t]
    assert len(rooms) == 16, len(rooms)
    assert len({t["tile"] for t in rooms}) > 1
    for t in rooms:
        assert t["color"] in (1, 2, 3, 4, 5)
        assert t["color_name"] in ("purple", "yellow", "green", "blue", "red")
        assert t["color_icon"]
    assert len(board["display"]["amenities"]) == 4
    for a in board["display"]["amenities"]:
        assert a["name"] and a["vp"] and a["text"] and a["tile"] >= 900
    assert len(board["amenity_catalog"]) == 22
    cell = board["players"][0]["floors"][0][0]
    assert cell["room"] is True and cell["color_name"]


class NpcReplayFrameTests(unittest.TestCase):
    def test_on_step_frames_each_sub_action(self):
        # NPC replay ticks: on_step fires once before the NPC turn
        # (opening frame), after the build / each guest placement,
        # and at end of turn; no frame when a human is to act.
        import copy

        g, ev = make_game(2, seed=2)
        g["players"][1]["npc"] = True
        g["_rng"] = random.Random(3)
        g["current"] = 1
        g["turn"] = {"built": False, "placed_display": False,
                     "placed_valet": False}
        frames = []
        L.autoplay_npcs(g, ev, on_step=lambda gg: frames.append(
            copy.deepcopy(gg)))
        # Opening + build + end of turn at minimum (guests add more).
        self.assertGreaterEqual(len(frames), 3)
        first = frames[0]
        self.assertEqual(first["current"], 1)
        self.assertTrue(first["players"][1].get("npc"))
        self.assertFalse(first["turn"]["built"])
        # The build lands in a later frame, not the opening snapshot.
        self.assertTrue(any(f["turn"]["built"] for f in frames[1:]))
        # Last frame is the final state (log included); human to act.
        self.assertEqual(L.board_json(frames[-1], 1),
                         L.board_json(g, 1))
        self.assertEqual(g["current"], 0)
        frames2 = []
        L.autoplay_npcs(g, [], on_step=frames2.append)
        self.assertEqual(frames2, [])


if __name__ == "__main__":
    unittest.main()
