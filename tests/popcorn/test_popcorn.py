import random
import unittest

import popcorn as PC


def two_player_game(seed=4):
    g = PC.new_game(7, 1, "Alice")
    g["players"].append(PC.new_player(2, "Bob"))
    events = []
    err = PC.start_game(g, events, rng=random.Random(seed))
    assert err is None, err
    return g, events


def end_buying(g, events=None):
    ev = events if events is not None else []
    for _ in g["players"]:
        idx = PC.current_index(g)
        assert PC.act(g, idx, "done", {}, ev) is None
    return ev


class SetupTests(unittest.TestCase):
    def test_rejects_bad_player_counts(self):
        g = PC.new_game(7, 1, "Alice")
        self.assertEqual(PC.start_game(g, []), "Popcorn needs 2-4 players")
        for _ in range(4):
            g["players"].append(PC.new_player(2, "Bob"))
        self.assertEqual(PC.start_game(g, []), "Popcorn needs 2-4 players")

    def test_starting_cinemas(self):
        g, _ = two_player_game()
        self.assertEqual(g["phase"], "buy")
        self.assertEqual(g["round"], 1)
        self.assertEqual([p["money"] for p in g["players"]], [5, 6])
        self.assertEqual([p["audience"] for p in g["players"]], [3, 3])
        for p in g["players"]:
            self.assertEqual(len(p["bag"]), 10)
            self.assertEqual(p["bag"].count("white"), 5)
            self.assertEqual(len(p["exit"]), 4)
            self.assertEqual(len(p["theaters"]), 1)
            self.assertEqual(p["theaters"][0]["size"], 1)
            self.assertEqual(p["ads"], 3)
            self.assertEqual(len(p["awards"]), 1)
        self.assertEqual(len(g["market"]["features"]), 3)
        self.assertEqual(len(g["market"]["premiers"]), 3)
        self.assertTrue(all(len(g["market"]["tiles"][s]) == 3 for s in (1, 2, 3)))

    def test_start_is_idempotent(self):
        g, _ = two_player_game()
        self.assertEqual(PC.start_game(g, []), "game already started")


class BuyingTests(unittest.TestCase):
    def test_buy_movie_with_showing_bonus(self):
        g, ev = two_player_game()
        g["players"][0]["money"] = 99
        mid = g["market"]["features"][0]
        err = PC.act(g, 0, "movie", {"movie": mid, "slot": 0}, ev)
        self.assertIsNone(err)
        self.assertEqual(g["players"][0]["theaters"][0]["movie"]["id"], mid)
        self.assertTrue(g["players"][0]["bought_movie"])
        self.assertTrue(any("shows" in e for e in ev))
        self.assertEqual(PC.act(g, 0, "movie", {"movie": mid, "slot": 0}, []),
                         "you already bought a movie this turn")

    def test_buy_theater_requires_second_turn(self):
        g, _ = two_player_game()
        g["players"][0]["money"] = 99
        tile = g["market"]["tiles"][2][0]
        self.assertEqual(PC.act(g, 0, "theater", {"tile": tile["id"], "slot": 0}, []),
                         "you cannot buy a theater on your first turn")
        g["players"][0]["turns"] = 1
        before = g["players"][0]["audience"]
        self.assertIsNone(PC.act(g, 0, "theater", {"tile": tile["id"], "slot": 2}, []))
        self.assertEqual(g["players"][0]["theaters"][2]["size"], 2)
        self.assertEqual(g["players"][0]["audience"], min(7, before + 1))

    def test_advertising_token_effects(self):
        g, ev = two_player_game()
        g["players"][0]["turns"] = 1
        g["players"][0]["ads_board"] = [{"kind": "color", "color": "red"}]
        before = len(g["players"][0]["bag"])
        self.assertIsNone(PC.act(g, 0, "ad", {"index": 0}, ev))
        self.assertEqual(g["players"][0]["ads"], 4)
        self.assertEqual(g["players"][0]["ads_board"], [])
        self.assertGreaterEqual(len(g["players"][0]["bag"]), before)

    def test_wrong_actor_is_rejected(self):
        g, _ = two_player_game()
        self.assertEqual(PC.act(g, 1, "done", {}, []), "not your turn")


class ShowingTests(unittest.TestCase):
    def test_auto_seat_finishes_showing(self):
        g, ev = two_player_game()
        end_buying(g, ev)
        self.assertEqual(g["phase"], "show")
        self.assertEqual(g["pending"]["kind"], "place")
        opts = PC.pending_options(g, g["pending"]["by"])
        self.assertTrue(opts)
        while g["phase"] == "show":
            actor = g["pending"]["by"]
            self.assertIsNone(PC.act(g, actor, "auto", {}, ev))
        self.assertIsNone(g["pending"])
        self.assertEqual(g["phase"], "buy")
        self.assertEqual(g["round"], 2)
        self.assertTrue(any("showing is over" in e for e in ev))

    def test_manual_placement_uses_seat_order(self):
        g, ev = two_player_game()
        end_buying(g, ev)
        actor = g["pending"]["by"]
        color = g["pending"]["guests"][0]
        before = g["pending"]["guests"].count(color)
        self.assertIsNone(PC.act(g, actor, "place", {"color": color, "slot": 0}, ev))
        self.assertEqual(g["players"][actor]["theaters"][0]["seats"][0]["guest"], color)
        after = g["pending"]["guests"].count(color) if g["pending"] else 0
        self.assertEqual(after, before - 1)

    def test_board_json_hides_bag(self):
        g, _ = two_player_game()
        mine = PC.board_json(g, 1)
        theirs = PC.board_json(g, 2)
        self.assertEqual(mine["players"][0]["bag_count"], 10)
        self.assertEqual(len(mine["players"][0]["bag"]), 10)
        self.assertEqual(theirs["players"][0]["bag"], [])
        self.assertEqual(theirs["players"][0]["bag_count"], 10)
        self.assertEqual(len(mine["options"]), len(PC.action_options(g, 1)))

    def test_board_json_includes_chat_id(self):
        # FB-0166: the Mini App picks the game with pick.chat_id, so the
        # board JSON must carry it — without it the app fetched
        # /api/popcorn/game?chat_id=undefined, got no game and rendered
        # a blank board.
        g, _ = two_player_game()
        self.assertEqual(PC.board_json(g, 1)["chat_id"], g["chat_id"])


class ScoringTests(unittest.TestCase):
    def test_final_scoring_awards_money_trophy_and_winner(self):
        g, _ = two_player_game()
        g["phase"] = "show"
        g["round"] = 7
        g["final_round"] = 7
        g["players"][0].update(money=10, popcorn=2, archived=[])
        g["players"][1].update(money=0, popcorn=0, archived=["x", "y"])
        for p in g["players"]:
            p["theaters"] = [{"size": 1, "cost": 8, "seats": [], "movie": {}, "slider": 0, "used": []},
                             {"size": 2, "cost": 6, "seats": [], "movie": {}, "slider": 0, "used": []},
                             {"size": 3, "cost": 5, "seats": [], "movie": {}, "slider": 0, "used": []}]
        ev = []
        PC._finish_game(g, ev)
        self.assertEqual(g["phase"], "game_end")
        self.assertEqual(g["players"][0]["theater_cost"], 19)
        self.assertGreaterEqual(g["players"][0]["popcorn"], 2 + 2)
        self.assertIn(g["winner"], (0, 1))

    def test_award_score_helpers(self):
        # FB-0173: the real 26 award cards (rulebook p.12).
        g, _ = two_player_game()
        p = g["players"][0]
        # Red & Blue Films: 1 red showing + 1 blue archived = 1 pair x2.
        p["theaters"] = [{"size": 1, "cost": 0, "tile": None, "seats": [],
                          "movie": PC._movie_from_data(1), "slider": 0, "used": []}]
        p["archived"] = [3]  # Rosebud (blue)
        self.assertEqual(PC._award_score(g, PC.AWARDS[0], p), 2)
        # Small Crowd: 4 Guests in bag+exit -> 5.
        p["bag"] = ["red"] * 3
        p["exit"] = ["blue"]
        self.assertEqual(PC._award_score(g, PC.AWARDS[10], p), 5)
        # Cheap Films: $0/$1 movies, starting movies do not count.
        p["archived"] = [6]  # Kangaroo Man, $1
        self.assertEqual(PC._award_score(g, PC.AWARDS[11], p), 1)
        # Big Audience: audience 5 -> 0, 6 -> 4.
        p.update(audience=5)
        self.assertEqual(PC._award_score(g, PC.AWARDS[19], p), 0)
        p.update(audience=6)
        self.assertEqual(PC._award_score(g, PC.AWARDS[19], p), 4)
        # No White Guests: 0 white -> 7, 1-2 -> 4.
        p["bag"] = ["red"] * 4
        p["exit"] = []
        self.assertEqual(PC._award_score(g, PC.AWARDS[20], p), 7)
        p["bag"] = ["red"] * 3 + ["white"]
        self.assertEqual(PC._award_score(g, PC.AWARDS[20], p), 4)

    def test_awards_score_per_player_not_contested(self):
        # FB-0173: each player scores their own awards (rulebook p.11-12);
        # the old best-only scoring gave the points to one player.
        g, _ = two_player_game()
        for p in g["players"]:
            p["theaters"] = [{"size": 1, "cost": 0, "tile": None, "seats": [],
                              "movie": PC._movie_from_data(1), "slider": 0, "used": []}]
            p["archived"] = [3]  # Rosebud (blue) -> 1 red/blue pair each
            p["awards"] = [0]  # Red & Blue Films, 2 Popcorn per pair
            p["popcorn"] = 0
            p["money"] = 0
        ev = []
        PC._finish_game(g, ev)
        self.assertEqual([p["popcorn"] for p in g["players"]], [2, 2])

    def test_recover_returns_exit_guest_to_bag(self):
        # FB-0173: the recover action (exit -> bag) exists on real cards.
        g, _ = two_player_game()
        p = g["players"][0]
        p["exit"] = ["red", "blue"]
        before = len(p["bag"])
        t = p["theaters"][0]
        PC._apply_action(g, 0, {"k": "recover", "n": 0}, 0, t, [])
        self.assertEqual(p["exit"], ["blue"])
        self.assertEqual(len(p["bag"]), before + 1)

    def test_four_action_movie_keeps_fourth_action(self):
        # FB-0173: a 4-action movie has all 4 actions available at
        # slider 0 (the old code hard-coded 3) and the slider covers
        # one more per round from the bottom of the strip.
        g, _ = two_player_game()
        t = {"movie": PC._movie_from_data(6), "slider": 0, "used": []}  # Kangaroo Man
        self.assertEqual(len(PC._available_movie_actions(t)), 4)
        t["slider"] = 2
        avail = PC._available_movie_actions(t)
        self.assertEqual([a["k"] for _, a in avail], ["money", "popcorn"])

    def test_show_guests_return_to_exit(self):
        # FB-0173: activated Guests move to the exit zone (rulebook),
        # so the bag can be refilled — they used to vanish.
        g, _ = two_player_game()
        p = g["players"][0]
        p["theaters"] = [{"size": 1, "cost": 0, "tile": None,
                          "seats": [{"c": "gray", "a": {"k": "money", "n": 1},
                                     "guest": "red"}],
                          "movie": PC._movie_from_data(1), "slider": 0, "used": []}]
        p["exit"] = ["blue"]
        PC._resolve_show(g, 0, [])
        self.assertIsNone(p["theaters"][0]["seats"][0]["guest"])
        self.assertEqual(p["exit"], ["blue", "red"])


class FlowTests(unittest.TestCase):
    def test_full_game_finishes(self):
        for seed in (0, 3, 11):
            g, _ = two_player_game(seed)
            for _ in range(800):
                if g["phase"] == "game_end":
                    break
                idx = PC.current_index(g)
                opts = PC.action_options(g, g["players"][idx]["user_id"])
                self.assertTrue(opts, (g["phase"], g["round"]))
                pick = opts[-1]
                err = PC.act(g, idx, pick["action"], pick["params"], [])
                self.assertIsNone(err, err)
            self.assertEqual(g["phase"], "game_end")
            self.assertIn(g["winner"], (0, 1))
            self.assertTrue(all(p["popcorn"] >= 0 for p in g["players"]))
            self.assertGreaterEqual(g["round"], 6)

    def test_code_round_trip(self):
        self.assertEqual(PC.parse_code("d"), ("done", {}))
        self.assertEqual(PC.parse_code("auto"), ("auto", {}))
        self.assertEqual(PC.parse_code("a2"), ("ad", {"index": 2}))
        action, params = PC.parse_code("m12:1")
        self.assertEqual((action, params["movie"], params["slot"]), ("movie", "12", "1"))
        action, params = PC.parse_code("pred:2")
        self.assertEqual((action, params), ("place", {"color": "red", "slot": "2"}))


class RealDataTests(unittest.TestCase):
    # FB-0173: the engine uses the real BGA cards/tiles/awards, so the
    # Mini App can show them by sheet index (movie id = POP_Movies.jpg
    # cell, theater id = POP_Theaters.png cell, award id + 1 = cell).
    def test_market_deck_is_the_real_44_cards(self):
        cards = PC._build_movies(random.Random(1))
        self.assertEqual(len(cards), 44)
        self.assertEqual({c["id"] for c in cards}, set(range(4, 48)))
        kangaroo = next(c for c in cards if c["id"] == 6)
        self.assertEqual((kangaroo["title"], kangaroo["color"], kangaroo["cost"]),
                         ("Kangaroo Man", "yellow", 1))
        self.assertEqual(kangaroo["seats"], 1)
        self.assertEqual(kangaroo["bonus"], {"k": "audience", "n": 0})

    def test_starting_movies_are_the_real_four(self):
        self.assertEqual({m["title"] for m in PC.STARTING_MOVIES.values()},
                         {"Modern Love", "It's My War!", "End of the World", "Rosebud"})
        self.assertEqual(PC.STARTING_MOVIES["yellow"]["id"], 0)
        self.assertEqual(PC.STARTING_MOVIES["red"]["id"], 1)

    def test_theater_tiles_are_the_real_28(self):
        tiles = PC._build_theater_tiles(random.Random(2))
        self.assertEqual([len(tiles[s]) for s in (1, 2, 3)], [8, 12, 8])
        all_tiles = [t for s in (1, 2, 3) for t in tiles[s]]
        self.assertEqual({t["id"] for t in all_tiles}, set(range(28)))
        big = next(t for t in all_tiles if t["id"] == 20)
        self.assertEqual((big["size"], big["cost"]), (3, 8))
        self.assertEqual([(s["c"], s["a"]["k"]) for s in big["seats"]],
                         [("blue", "money"), ("gray", "reserve"), ("gray", "extra")])

    def test_board_json_carries_sprite_ids(self):
        g, _ = two_player_game()
        board = PC.board_json(g, 1)
        t = board["players"][0]["theaters"][0]
        self.assertIsNone(t["tile"])  # starting theater has no tile art
        self.assertEqual(t["movie_id"], 1)  # Alice starts red: It's My War!
        self.assertTrue(all(isinstance(x["id"], int) and 0 <= x["id"] < 28
                            for s in ("1", "2", "3")
                            for x in board["market"]["tiles"][s]))
        self.assertTrue(all(isinstance(a["id"], int)
                            for p in board["players"] for a in p["awards"]))


class BgaAssetsTests(unittest.TestCase):
    # FB-0170: the 13 BGA sprite sheets (release 260810-1806) stored in
    # sources/popcorn/bga/ — movie cards, awards, guests, theater tiles
    # and boards, lobby sliders, advertising, tokens, background,
    # score pad and help sheet. Dimensions verified off the files.
    SHEETS = {
        "POP_Movies.jpg": (1644, 2466),
        "POP_Awards.jpg": (741, 1548),
        "POP_Guests.png": (1128, 200),
        "POP_Theaters.png": (672, 1344),
        "POP_CinemaBoards.png": (3776, 1296),
        "POP_Lobbies.png": (420, 506),
        "POP_AdvertisingBoard.png": (289, 745),
        "POP_AdvertisingTokensMoney.png": (360, 71),
        "POP_OtherResources.png": (600, 200),
        "POP_FeatureTiles.png": (388, 272),
        "POP_Background.jpg": (722, 1000),
        "POP_Scorepad.jpg": (1294, 505),
        "POP_Help.png": (1202, 1695),
    }

    def test_bga_sprite_sheets_present(self):
        import os

        from PIL import Image

        base = os.path.join(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))),
            "sources", "popcorn", "bga")
        for name, size in self.SHEETS.items():
            path = os.path.join(base, name)
            self.assertTrue(os.path.isfile(path), name)
            with Image.open(path) as im:
                self.assertEqual(im.size, size, name)


class AutoplayTests(unittest.TestCase):
    # FB-0302: NPC seats play themselves (buying + Guest seating)
    # until a human must act or the game ends.
    def npc_game(self, seed=4, npcs=(1,)):
        g = PC.new_game(7, 1, "Alice")
        g["players"].append(PC.new_player(2, "Bob"))
        for i in npcs:
            g["players"][i]["npc"] = True
        events = []
        self.assertIsNone(PC.start_game(g, events, rng=random.Random(seed)))
        return g, events

    def test_npc_buying_turn_auto_resolves_to_human(self):
        g, ev = self.npc_game()
        self.assertIsNone(PC.act(g, 0, "done", {}, ev))  # Alice passes
        self.assertEqual(PC.current_index(g), 1)  # Bob (NPC) to buy
        PC.autoplay_npcs(g, ev, rng=random.Random(1))
        # Bob bought/done and seating reached Alice: a human acts next.
        self.assertEqual(g["players"][1]["turns"], 1)
        self.assertEqual(g["phase"], "show")
        self.assertEqual(PC.current_index(g), 0)
        self.assertTrue(any("Bob" in e for e in ev))
        self.assertTrue(any("Bob" in e for e in g["log"]))

    def test_npc_first_player_and_noop_on_human_turn(self):
        g, ev = self.npc_game(npcs=(0,))
        PC.autoplay_npcs(g, ev, rng=random.Random(2))
        self.assertEqual(g["phase"], "buy")
        self.assertEqual(PC.current_index(g), 1)  # human Bob to buy
        before = (g["phase"], g["round"], list(g["log"]))
        PC.autoplay_npcs(g, [], rng=random.Random(2))  # human's turn: no-op
        self.assertEqual((g["phase"], g["round"], list(g["log"])), before)

    def test_full_game_human_plus_npc_never_stuck_on_npc(self):
        for seed in range(5):
            g, ev = self.npc_game(seed=seed)
            rng = random.Random(seed + 50)
            for _ in range(2000):
                if g["phase"] == "game_end":
                    break
                idx = PC.current_index(g)
                self.assertIsNotNone(idx, (g["phase"], g["round"]))
                if g["players"][idx].get("npc"):
                    PC.autoplay_npcs(g, ev, rng=rng)
                    idx = PC.current_index(g)
                    if g["phase"] != "game_end":
                        self.assertFalse(g["players"][idx].get("npc"),
                                         "autoplay left an NPC to act")
                    continue
                # Human plays at random among affordable options,
                # always able to fall back on Done / auto-seat.
                opts = PC.action_options(
                    g, g["players"][idx]["user_id"])
                rng.shuffle(opts)
                for pick in opts:
                    if PC.act(g, idx, pick["action"], pick["params"],
                              ev) is None:
                        break
                else:
                    self.fail(f"human stuck: {g['phase']} round {g['round']}")
            self.assertEqual(g["phase"], "game_end", f"seed {seed}")
            self.assertIn(g["winner"], (0, 1))

    def test_npc_replay_frames_tick_through_turn(self):
        # Replay ticks: on_step fires before the first NPC action and
        # after each buy/Done/seating, never on a human turn.
        g, ev = self.npc_game()
        frames = []

        def snap(gg):
            frames.append((gg["phase"], PC.current_index(gg),
                           len(gg["log"]),
                           gg["players"][1]["money"]))

        PC.autoplay_npcs(g, ev, rng=random.Random(1), on_step=snap)
        self.assertEqual(frames, [])  # Alice to act: nothing to tick
        self.assertIsNone(PC.act(g, 0, "done", {}, ev))
        PC.autoplay_npcs(g, ev, rng=random.Random(1), on_step=snap)
        # Opening frame: NPC to buy, nothing bought yet.
        self.assertEqual(frames[0][0], "buy")
        self.assertEqual(frames[0][1], 1)
        # Log only grows frame to frame; money only leaves the NPC.
        for prev, cur in zip(frames, frames[1:]):
            self.assertGreaterEqual(cur[2], prev[2])
            self.assertLessEqual(cur[3], prev[3])
        # Final frame is the settled state: Alice seats Guests next.
        self.assertEqual(frames[-1][0], "show")
        self.assertEqual(frames[-1][1], 0)
        self.assertEqual(frames[-1][2], len(g["log"]))
        self.assertGreaterEqual(len(frames), 3)  # open, buy(s), done

    def test_npc_replay_frames_are_snapshots_not_views(self):
        # Bot-level: frames from popcorn_api_move are board_json
        # snapshots; later actions must not rewrite earlier frames,
        # and the last frame equals the final board.
        import copy
        from unittest.mock import patch
        import bot as BOT

        random.seed(4)
        state = {"popcorn": {}}
        g = PC.new_game(7, 42, "Ada")
        state["popcorn"]["7"] = g
        self.assertIsNone(BOT.add_npc("popcorn", g))
        with patch.object(BOT, "send_board", return_value={"ok": False}):
            replay = []
            _, err = BOT.popcorn_api_move(state, 7, 42,
                                          {"action": "start"},
                                          replay=replay)
            self.assertIsNone(err)
            self.assertEqual(replay, [])  # human first: nothing to tick
            _, err = BOT.popcorn_api_move(state, 7, 42,
                                          {"action": "done"},
                                          replay=replay)
            self.assertIsNone(err)
        self.assertGreater(len(replay), 2)
        self.assertEqual(replay[0]["actor"], 1)
        self.assertEqual(replay[0]["phase"], "buy")
        self.assertEqual(replay[-1], BOT.popcorn_board_json(g, 42))
        frozen = copy.deepcopy(replay)
        # Play on: Ada seats her Guests; earlier frames must not
        # mutate with the live game (pending/log are live references
        # in board_json, hence the deepcopy in the snapshotter).
        with patch.object(BOT, "send_board", return_value={"ok": False}):
            for _ in range(10):
                if g["phase"] != "show" or PC.current_index(g) != 0:
                    break
                opts = PC.action_options(g, 42)
                self.assertTrue(opts)
                _, err = BOT.popcorn_api_move(
                    state, 7, 42,
                    {"action": "move", "code": opts[0]["code"]})
                self.assertIsNone(err)
        self.assertEqual(replay, frozen)

    def test_npc_vs_npc_full_games_finish(self):
        for seed in range(4):
            g = PC.new_game(7, -1, "NPC A")
            g["players"][0]["npc"] = True
            for i in range(3):
                p = PC.new_player(-2 - i, f"NPC {chr(66 + i)}")
                p["npc"] = True
                g["players"].append(p)
            ev = []
            self.assertIsNone(
                PC.start_game(g, ev, rng=random.Random(seed)))
            PC.autoplay_npcs(g, ev, rng=random.Random(seed + 9))
            self.assertEqual(g["phase"], "game_end", f"seed {seed}")
            self.assertIn(g["winner"], range(4))
            self.assertTrue(all(p["popcorn"] > 0 for p in g["players"]))
            self.assertTrue(all(p["turns"] >= 6 for p in g["players"]))


if __name__ == "__main__":
    unittest.main()
