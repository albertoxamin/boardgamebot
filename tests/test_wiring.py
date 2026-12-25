import json
import os
import re
import tempfile
import unittest
from unittest.mock import patch

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bot
import blackflag as BF
import fellowship as FTR
import game_registry as GR
import popcorn as PC
import web_assets
from game_modules.leaves import LEAVES_MODULE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class RegistryTests(unittest.TestCase):
    def test_all_specs_have_required_metadata(self):
        self.assertEqual(len(GR.GAME_KEYS), len(set(GR.GAME_KEYS)))
        for spec in GR.GAME_SPECS:
            self.assertTrue(spec.key)
            self.assertTrue(spec.command.startswith("/"))
            self.assertTrue(spec.join_command.startswith("/"))
            self.assertTrue(spec.web_module)
            self.assertLessEqual(spec.min_players, spec.max_players)

    def test_generated_menus_include_every_game(self):
        help_lines = "\n".join(GR.HELP_LINES)
        catalog = {row[0]: row for row in GR.CATALOG_ROWS}
        for key in GR.GAME_KEYS:
            spec = GR.GAMES_BY_KEY[key]
            self.assertIn(spec.command, help_lines)
            self.assertIn(key, catalog)
            self.assertEqual(GR.keyboard_label(key), spec.web_label)
            self.assertTrue(GR.supports_web_routing(key) or key == "games")

    def test_generated_routes_include_every_web_module(self):
        for spec in GR.GAME_SPECS:
            route = f"/{spec.web_module}.js"
            self.assertIn(route, GR.WEB_JS_ROUTES)
        self.assertEqual(bot.HEALTH_PATHS, ("/healthz", "/health"))

    def test_every_game_has_miniapp_panel_router_and_script(self):
        # FB-0342: Finca shipped (bd6ca52) without its panel/CSS/
        # script tag/router branch in the shared flip7.html/flip7.js
        # (left uncommitted), so its Mini App fell back to Flip 7.
        # Every routed game needs all three in the shared page.
        with open(os.path.join(web_assets.ASSETS_DIR, "shared",
                               "flip7.html"), encoding="utf-8") as fh:
            html = fh.read()
        with open(os.path.join(web_assets.ASSETS_DIR, "shared",
                               "scripts", "flip7.js"),
                  encoding="utf-8") as fh:
            js = fh.read()
        for spec in GR.GAME_SPECS:
            if spec.key == "games":
                continue
            self.assertIn(f'id="{spec.key}"', html, spec.key)
            self.assertIn(f"startsWith('{spec.key}')", js, spec.key)
            self.assertIn(f"scripts/{spec.web_module}.js", html,
                          spec.key)

    def test_game_scripts_are_lazy_loaded_not_eager(self):
        # 2026-12-24: the shared page eager-loaded all 47 game
        # scripts (~1.1 MB) before the opened game could start, so
        # opening Solstis sat on caricamento while 46 other games
        # downloaded.  Only shared scripts stay eager; each routed
        # game's script(s) load from the GAME_SCRIPTS lazy map in
        # flip7.html.  Guard both halves: no eager game <script>
        # tag creeps back, and every routed game is in the map
        # with files that exist (a missing entry = that Mini App
        # never loads, the FB-0342 class).
        with open(os.path.join(web_assets.ASSETS_DIR, "shared",
                               "flip7.html"), encoding="utf-8") as fh:
            html = fh.read()
        eager = re.findall(r'<script[^>]+src="(/assets/[^"]+)"', html)
        self.assertEqual(
            [s for s in eager if not s.startswith("/assets/shared/")],
            [], "game scripts must lazy-load, not eager-load")
        m = re.search(r"window\.GAME_SCRIPTS=\{(.*?)\};", html, re.S)
        self.assertIsNotNone(m, "GAME_SCRIPTS lazy map missing")
        # 2026-12-24 (load time): the map lives in <head> so preload
        # hints for the shared + routed game scripts fire while the
        # 242 KB HTML is still streaming, not after it lands.
        self.assertLess(html.index("window.GAME_SCRIPTS="),
                        html.index("</head>"),
                        "GAME_SCRIPTS map must stay in <head>")
        self.assertIn("rel='preload'", html)
        lazy = {}
        for key, urls in re.findall(r"(\w+):\[([^\]]*)\]", m.group(1)):
            lazy[key] = re.findall(r"'([^']+)'", urls)
        for spec in GR.GAME_SPECS:
            if spec.key == "games":
                continue
            self.assertIn(spec.key, lazy, spec.key)
            want = (f"/assets/{spec.key}/scripts/"
                    f"{spec.web_module}.js")
            paths = [u.split("?")[0] for u in lazy[spec.key]]
            self.assertIn(want, paths, spec.key)
            for url in lazy[spec.key]:
                self.assertRegex(url, r"\?v=\d+$", url)
                self.assertTrue(os.path.isfile(os.path.join(
                    web_assets.ASSETS_DIR,
                    *url.split("?")[0].split("/")[2:])), url)
        # Extra data script must load before the game script that
        # reads it (async=false keeps insertion order).
        self.assertEqual(
            [u.split("?")[0] for u in lazy["castlecombo"]],
            ["/assets/castlecombo/scripts/castlecombo-faces.js",
             "/assets/castlecombo/scripts/castlecombo.js"])
        # Never-blank: caricamento note + retry while it loads.
        self.assertIn("lazyLoadNote", html)
        self.assertIn("riprovo tra pochi secondi", html)

    def test_miniapp_assets_gzip_and_immutable_when_versioned(self):
        # 2026-12-24 (load time): cold Solstis was 2.7 s at
        # 1.6 Mbps -- the 242 KB HTML went out raw and every JS
        # file was no-store despite ?v= stamps, so warm opens
        # re-downloaded everything.  Guard: HTML gzips but stays
        # no-store (version manifest), versioned JS is immutable,
        # unversioned JS and API JSON are never immutable.
        import gzip as gzmod
        import urllib.request
        srv = bot.start_web_server({"games": {}})
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"

            def get(path):
                req = urllib.request.Request(
                    base + path, headers={"Accept-Encoding": "gzip"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.headers, r.read()

            h, body = get("/flip7.html")
            self.assertEqual(h.get("Content-Encoding"), "gzip")
            self.assertEqual(h.get("Cache-Control"), "no-store")
            self.assertIn(b"GAME_SCRIPTS", gzmod.decompress(body))
            h, body = get("/assets/solstis/scripts/solstis.js?v=16")
            self.assertIn("immutable", h.get("Cache-Control", ""))
            self.assertEqual(h.get("Content-Encoding"), "gzip")
            h, _ = get("/assets/solstis/scripts/solstis.js")
            self.assertNotIn("immutable", h.get("Cache-Control", ""))
            h, _ = get("/assets/shared/scripts/npc-replay.js?v=2")
            self.assertIn("immutable", h.get("Cache-Control", ""))
        finally:
            srv.shutdown()

    def test_miniapp_api_calls_go_through_shared_timeout_fetch(self):
        # FB-0340/FB-0353: a request opened during a deploy/tunnel
        # restart can pend forever; without a timeout the loader
        # retry never runs and the board sits on 'caricamento…'.
        # Only Forest Shuffle and Shallow Sea had the AbortController
        # fix -- audit 2026-12-23 found the other 45 scripts on raw
        # fetch.  Every game script now goes through the shared
        # window.apiJson (flip7.html: 8s abort, GET retried once,
        # POST never auto-retried); no raw fetch in game scripts.
        with open(os.path.join(web_assets.ASSETS_DIR, "shared",
                               "flip7.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("window.apiJson", html)
        self.assertIn("AbortController", html)
        for route, path in bot.GAME_JS_FILES.items():
            with open(path, encoding="utf-8") as fh:
                js = fh.read()
            self.assertNotIn("fetch(", js, route)
            if "/api/" in js:  # castlecombo-faces.js is pure art data
                self.assertIn("window.apiJson", js, route)
            # FB-0354: that same patch deleted the xxChatId() helper
            # sitting next to xxApi() in 28 scripts while each loader
            # still called it -- ReferenceError before the first
            # fetch, so Solstis (and 27 others) never loaded.  A
            # called xxApi/xxChatId must be defined in its script.
            for name in set(re.findall(r"\b([A-Za-z]+(?:Api|ChatId))\s*\(",
                                       js)):
                self.assertRegex(js, r"function\s+" + name + r"\b",
                                 f"{route}: {name} called, not defined")

    def test_loader_retry_is_fast_not_flat_5s(self):
        # 2026-12-24: Albert's Solstis took ~6 s to show the board on
        # every open -- one transient first-load failure plus every
        # loader's flat 5 s retry.  Retries now go through the shared
        # window.retryMs (900 ms, doubling to a 5 s cap); no loader
        # may hard-code the old flat delay again.
        with open(os.path.join(web_assets.ASSETS_DIR, "shared",
                               "flip7.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("window.retryMs", html)
        self.assertNotIn("setTimeout(load,5000)", html)
        for route, path in bot.GAME_JS_FILES.items():
            with open(path, encoding="utf-8") as fh:
                js = fh.read()
            self.assertNotRegex(
                js, r"\.retry\s*=\s*setTimeout\(\w+,\s*5000\)", route)
            if ".retry" in js and "setTimeout" in js:
                self.assertIn("window.retryMs(", js, route)

    def test_every_script_tag_opts_out_of_rocket_loader(self):
        # 2026-12-24: the FX / PXSCROLL / apiJson+retryMs inline
        # scripts lacked data-cfasync="false", so Cloudflare Rocket
        # Loader rewrote their type and deferred them live -- while
        # the cfasync=false external/lazy scripts ran immediately.
        # window.apiJson/retryMs were undefined, every loader's first
        # call threw, and soSchedule threw on retryMs so no retry was
        # even scheduled: demo stuck on caricamento forever, and
        # Albert's ~6 s every-open in Telegram (board only once RL
        # finally executed the inline scripts).  Local tests never
        # saw it -- no Rocket Loader locally.  Every script tag in
        # the shared page must opt out.
        with open(os.path.join(web_assets.ASSETS_DIR, "shared",
                               "flip7.html"), encoding="utf-8") as fh:
            html = fh.read()
        tags = re.findall(r"<script[^>]*>", html)
        self.assertTrue(tags)
        for tag in tags:
            self.assertIn('data-cfasync="false"', tag, tag)

    def test_solstis_demo_route_is_isolated_dummy_only(self):
        # 2026-12-24 (Albert): a Solstis board reachable without a
        # Telegram signature, to measure live load time in a plain
        # browser.  It must serve only a seeded dummy game: real
        # routes still 403 without signed initData, and the demo
        # can neither read nor mutate real state.
        import copy
        import urllib.error
        import urllib.request
        real = bot.GAME_MAKERS["solstis"](-1004393094474, 42, "Real")
        state = {"solstis": {"-1004393094474": real}}
        before = copy.deepcopy(state)
        srv = bot.start_web_server(state)
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"

            def get(path):
                try:
                    with urllib.request.urlopen(base + path,
                                                timeout=10) as r:
                        return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e:
                    return e.code, json.loads(e.read())

            status, payload = get("/api/solstis/demo")
            self.assertEqual(status, 200)
            board = payload["game"]
            self.assertTrue(board["demo"])
            self.assertEqual(board["chat_id"], 0)
            self.assertEqual(board["phase"], "play")
            self.assertEqual([p["name"] for p in board["players"]],
                             ["Demo", "🤖 NPC"])
            # Deterministic seed: same board every call.
            _, again = get("/api/solstis/demo")
            self.assertEqual(again["game"], board)
            # Real routes unchanged: no signature, no access -- not
            # even to the demo chat id.
            for path in ("/api/solstis/mygames",
                         "/api/solstis/game?chat_id=-1004393094474",
                         "/api/solstis/game?chat_id=0"):
                status, _ = get(path)
                self.assertEqual(status, 403, path)
            self.assertEqual(state, before)
        finally:
            srv.shutdown()

    def test_static_asset_references_exist(self):
        web_dir = web_assets.ASSETS_DIR
        for asset in sorted(web_assets.referenced_assets()):
            self.assertTrue(os.path.isfile(os.path.join(web_dir, asset)), asset)
            self.assertEqual(web_assets.resolve("/" + asset), os.path.join(web_dir, asset))

    def test_game_js_routes_serve_existing_files(self):
        # FB-0100 refactor: game scripts live in assets/<game>/scripts/
        # (flip7.js in assets/shared/scripts/) and bot.py serves them at
        # the matching /assets/... route.
        for route, path in bot.GAME_JS_FILES.items():
            self.assertTrue(route.startswith("/assets/"), route)
            self.assertTrue(route.endswith(".js"), route)
            self.assertTrue(os.path.isfile(path), path)
        self.assertEqual(bot.HTML_PATH, os.path.join(
            web_assets.ASSETS_DIR, "shared", "flip7.html"))
        self.assertTrue(os.path.isfile(bot.HTML_PATH))

    def test_no_duplicate_element_ids_in_html(self):
        # FB-0007: Altay reused Artichokes' atBoard/atHand/... ids, so
        # getElementById wrote the board and hand into the hidden
        # Artichokes section and the Altay player saw neither.
        with open(os.path.join(web_assets.ASSETS_DIR, "shared", "flip7.html"), encoding="utf-8") as handle:
            ids = re.findall(r'id="([^"]+)"', handle.read())
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        self.assertEqual(dupes, [])

    def test_fellowship_art_map_covers_every_character(self):
        with open(os.path.join(web_assets.ASSETS_DIR, "fellowship", "scripts", "fellowship.js"), encoding="utf-8") as handle:
            text = handle.read()
        for key in FTR.CHARACTERS:
            self.assertRegex(text, rf"\b{re.escape(key)}:\s*\{{")
        for letter in FTR.LETTERS.values():
            self.assertRegex(text, rf"\b{letter}:\s*\{{name:")

    def test_guide_payload_covers_every_game(self):
        for key in GR.GAME_KEYS:
            payload = bot.guide_payload(key)
            self.assertIsNotNone(payload, key)
            self.assertEqual(payload["key"], key)
            self.assertEqual(payload["name"], GR.GAMES_BY_KEY[key].name)
            self.assertTrue(payload["guide"].strip(), key)
        self.assertIsNone(bot.guide_payload("missing"))

    def test_web_guide_controls_present(self):
        with open(os.path.join(web_assets.ASSETS_DIR, "shared", "flip7.html"), encoding="utf-8") as handle:
            html = handle.read()
        self.assertIn('id="guideBtn"', html)
        self.assertIn('id="guideOverlay"', html)
        with open(os.path.join(web_assets.ASSETS_DIR, "shared", "scripts", "flip7.js"), encoding="utf-8") as handle:
            js = handle.read()
        self.assertIn("/api/guide?key=", js)

    def test_popcorn_wiring_present(self):
        self.assertIs(bot.RENDERERS["popcorn"], bot.popcorn_render)
        self.assertIs(bot.RULES_BY_KEY["popcorn"], bot.POPCORN_RULES)
        self.assertIn("/popcorn_move", GR.GAMES_BY_KEY["popcorn"].help_commands)

    def test_popcorn_tutorial_button_present(self):
        # FB-0162: the Popcorn lobby has a "🎥 How to play" button that
        # opens the how-to-play video, both on the Telegram board and in
        # the Mini App lobby.
        game = PC.new_game(-1004393094474, 1, "Alice")
        kb = bot.popcorn_keyboard(game)
        flat = [b for row in kb for b in row]
        howto = [b for b in flat if b.get("text") == "🎥 How to play"]
        self.assertEqual(len(howto), 1)
        self.assertEqual(howto[0].get("url"), bot.PC_HOW_TO_PLAY_URL)
        self.assertIn("youtube.com/watch?v=XxEKn0NgP8E", howto[0]["url"])
        js = open(os.path.join(ROOT, "assets", "popcorn", "scripts", "popcorn.js")).read()
        self.assertIn("PC_HOW_TO_PLAY_URL", js)
        self.assertIn("youtube.com/watch?v=XxEKn0NgP8E", js)
        self.assertIn("openLink", js)
        self.assertIn("pcHowTo", js)
        with open(web_assets.HTML_PATH, encoding="utf-8") as handle:
            markup = handle.read()
        self.assertIn('id="pcHowTo"', markup)
        self.assertIn("🎥 How to play", markup)

    def test_fugu_wiring_present(self):
        self.assertIs(bot.RENDERERS["fugu"], bot.fugu_render)
        self.assertIs(bot.RULES_BY_KEY["fugu"], bot.FUGU_RULES)
        self.assertIn("/fugu_swap", GR.GAMES_BY_KEY["fugu"].help_commands)
        self.assertIn("/fugu_pass", GR.GAMES_BY_KEY["fugu"].help_commands)
        spec = GR.GAMES_BY_KEY["fugu"]
        self.assertEqual((spec.min_players, spec.max_players), (2, 4))
        self.assertEqual(spec.callback_prefix, "fg")
        self.assertTrue(os.path.isfile(os.path.join(
            ROOT, "assets", "fugu", "images", "fugu-cards.webp")))
        self.assertTrue(os.path.isfile(os.path.join(
            ROOT, "assets", "fugu", "rulebook.pdf")))
        self.assertTrue(os.path.isfile(os.path.join(
            ROOT, "assets", "shared", "images", "covers", "fugu.jpg")))

    def test_fugu_tutorial_button_present(self):
        # FB-0191: the Fugu lobby has a "🎥 How to play" button that
        # opens the how-to-play video, both on the Telegram board and in
        # the Mini App lobby (the Mini App side landed in FB-0185).
        game = bot.FG.new_game(-1004393094474, 1, "Alice")
        kb = bot.fugu_keyboard(game)
        flat = [b for row in kb for b in row]
        howto = [b for b in flat if b.get("text") == "🎥 How to play"]
        self.assertEqual(len(howto), 1)
        self.assertEqual(howto[0].get("url"), bot.FG_HOW_TO_PLAY_URL)
        self.assertIn("youtube.com/watch?v=cIjUJmWhCTM", howto[0]["url"])

    def test_rematch_anyone_may_trigger_after_game_over(self):
        # FB-0190: when a game is over anyone should be able to start a
        # new game — the Rematch button is shown to spectators too, so a
        # non-player triggering it must work and must not join them.
        game = bot.G.new_game(7, 42, "Ada")
        bot.add_npc("games", game)
        game["phase"] = "game_end"
        state = {"games": {"7": game}}
        with patch.dict(bot.RENDERERS, {"games": lambda g, ev: None}):
            events, err = bot.rematch_game(state, "games", 7, 99)
        self.assertIsNone(err)
        self.assertTrue(events)
        rematch = state["games"]["7"]
        self.assertEqual(rematch["phase"], "lobby")
        self.assertEqual([p["user_id"] for p in rematch["players"]],
                         [42, -1])
        self.assertNotIn(99, [p["user_id"] for p in rematch["players"]])

    def test_rematch_button_visible_to_spectators_every_game(self):
        # FB-0192: "on all the games, when a game is over anyone should
        # be able to start a new game" — ten Mini Apps hid Rematch from
        # spectators (gated on is_player) and Fellowship/Leaves had no
        # Mini App Rematch button at all. Every game script's Rematch
        # visibility must no longer depend on is_player, and every
        # Rematch button the scripts reference must exist in the page.
        with open(os.path.join(web_assets.ASSETS_DIR, "shared",
                               "flip7.html"), encoding="utf-8") as handle:
            html = handle.read()
        for route, path in sorted(bot.GAME_JS_FILES.items()):
            with open(path, encoding="utf-8") as handle:
                js = handle.read()
            rematch_ids = sorted(set(re.findall(
                r"getElementById\('([A-Za-z]+Rematch)'\)", js)))
            for rid in rematch_ids:
                self.assertIn(f'id="{rid}"', html, route)
            for line in js.splitlines():
                if "ematch" in line and "is_player" in line:
                    self.fail(f"{route}: Rematch still gated on "
                              f"is_player: {line.strip()}")
        # Fellowship shows it at chapter_end too, like the Telegram
        # "New game" button; Leaves only at game_end.
        fotr_js = open(os.path.join(
            ROOT, "assets", "fellowship", "scripts",
            "fellowship.js")).read()
        self.assertIn("ftrRematch", fotr_js)
        self.assertIn("chapter_end' || b.phase === 'game_end'", fotr_js)
        self.assertIn('id="ftrRematch"', html)
        lv_js = open(os.path.join(
            ROOT, "assets", "leaves", "scripts", "leaves.js")).read()
        self.assertIn("lvRematch", lv_js)
        self.assertIn("b.phase!=='game_end'", lv_js)
        self.assertIn('id="lvRematch"', html)
        # The new buttons are only reachable if a spectator actually
        # loads the finished game: Fellowship and Leaves fell through
        # to create (which replaces a finished game with a fresh lobby),
        # so both loads must spectate the chat's game before creating.
        for game, js in (("fellowship", fotr_js), ("leaves", lv_js)):
            game_at = js.find(f"/api/{game}/game?chat_id=")
            create_at = js.find(f"/api/{game}/create")
            self.assertGreater(game_at, -1, game)
            self.assertGreater(create_at, -1, game)
            self.assertLess(game_at, create_at, game)

    def test_rematch_api_for_new_fellowship_and_leaves_buttons(self):
        # FB-0192: the new Fellowship/Leaves Mini App buttons must work
        # end to end — a spectator's api rematch reopens the lobby.
        fotr = FTR.new_game(7, 42, "Ada")
        fotr["phase"] = "game_end"
        state = {"fellowship": {"7": fotr}}
        with patch.dict(bot.RENDERERS, {"fellowship": lambda g, ev: None}):
            events, err = bot.fotr_api_move(
                state, 7, 99, {"action": "rematch"})
        self.assertIsNone(err)
        self.assertTrue(events)
        self.assertEqual(state["fellowship"]["7"]["phase"], "lobby")
        self.assertNotIn(99, [p["user_id"] for p in
                              state["fellowship"]["7"]["players"]])
        leaves = LEAVES_MODULE.new_game(7, 42, "Ada")
        leaves["phase"] = "game_end"
        state = {"leaves": {"7": leaves}}
        with patch.dict(bot.RENDERERS, {"leaves": lambda g, ev: None}):
            events, err = bot.leaves_api_move(
                state, 7, 99, {"action": "rematch"})
        self.assertIsNone(err)
        self.assertTrue(events)
        self.assertEqual(state["leaves"]["7"]["phase"], "lobby")
        self.assertNotIn(99, [p["user_id"] for p in
                              state["leaves"]["7"]["players"]])

    def test_fugu_api_move_swap_and_pass(self):
        game = bot.FG.new_game(7, 42, "Ada")
        self.assertIsNone(bot.add_npc("fugu", game))
        self.assertTrue(game["players"][1]["npc"])
        events = []
        self.assertIsNone(bot.FG.start_game(game, events))
        # Face-down numbers stay hidden from everyone, including the owner.
        board = bot.fugu_board_json(game, 42)
        self.assertTrue(board["can_act"])
        self.assertEqual(len(board["center"]), 3)
        for p in board["players"]:
            self.assertEqual(len(p["row"]), 18)
            self.assertTrue(all(s == {"down": True} for s in p["row"]))
        self.assertTrue(board["legal"][0])  # empty row: every slot fits
        self.assertFalse(board["can_anchor"])  # first card: no anchoring
        state = {"fugu": {"7": game}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.fugu_api_move(state, 7, 42,
                                       {"action": "swap", "center": 0, "slot": 0})
            self.assertIsNone(err)
            # FB-0182: the NPC plays by itself now — Ada's swap is
            # followed at once by the NPC's own move, and the turn comes
            # straight back to Ada (no more stalling on the NPC's turn).
            self.assertEqual(game["current"], 0)
            self.assertTrue(any(s["up"] for s in game["players"][1]["row"]))
            # Ada passes; autoplay keeps playing the NPC's turns until
            # its row is full and it passes too, ending the game.
            _, err = bot.fugu_api_move(state, 7, 42, {"action": "pass"})
            self.assertIsNone(err)
            self.assertTrue(game["players"][0]["passed"])
        self.assertEqual(game["phase"], "game_end")
        self.assertIsNotNone(game["winners"])
        board = bot.fugu_board_json(game, 42)
        self.assertIsNotNone(board["scores"])

    def test_popcorn_cover_is_display_photo(self):
        # FB-0163/FB-0164: the lobby cover was the tall 280x580 box shot,
        # which Telegram shrank; Annalisa picked display_0.jpg instead.
        self.assertEqual(GR.GAMES_BY_KEY["popcorn"].cover, "popcorn.jpg")
        path = os.path.join(ROOT, "assets", "shared", "images", "covers",
                            "popcorn.jpg")
        self.assertTrue(os.path.exists(path))
        self.assertEqual(bot.cover_path("popcorn"), path)

    def test_popcorn_minapp_load_failure_retries(self):
        # FB-0165: a failed first load died silently and left a blank
        # board. pcLoad must show the failure and retry instead.
        js = open(os.path.join(ROOT, "assets", "popcorn", "scripts",
                               "popcorn.js")).read()
        self.assertIn("pcLoadFail", js)
        self.assertIn("retrying", js)
        self.assertIn("setTimeout(pcLoad, window.retryMs(PC))", js)

    def test_lodge_wiring_present(self):
        spec = GR.GAMES_BY_KEY["lodge"]
        self.assertIs(bot.RENDERERS["lodge"], bot.lodge_render)
        self.assertIs(bot.RULES_BY_KEY["lodge"], bot.LODGE_RULES)
        self.assertEqual(spec.command, "/lodge")
        self.assertIn("/lodge_move", spec.help_commands)
        self.assertIn("lodge.js", spec.static_assets)
        self.assertIs(bot.GAME_MAKERS["lodge"], bot.LG.new_game)
        # FB-0197: the Lodge rulebook is saved in assets, so the Mini
        # App 📖 button (flip7.js builds
        # assets/<game>/rulebook.pdf from the panel key) opens the real
        # PDF instead of a 404. Solo starts with 1 Refresh Token, as the
        # rulebook's solo setup says (3 more wait above the Ski Lift).
        rb = os.path.join(ROOT, "assets", "lodge", "rulebook.pdf")
        self.assertTrue(os.path.isfile(rb), rb)
        with open(rb, "rb") as handle:
            self.assertEqual(handle.read(5), b"%PDF-")
        game = bot.LG.new_game(7, 42, "Ada")
        self.assertIsNone(bot.LG.start_game(game, []))
        self.assertEqual(
            [p["refresh_tokens"] for p in game["players"]], [1])

    def test_lodge_api_can_add_npc_and_start(self):
        game = bot.LG.new_game(7, 42, "Ada")
        state = {"lodge": {"7": game}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.lodge_api_move(state, 7, 42, {"action": "join_npc"})
        self.assertIsNone(err)
        self.assertTrue(game["players"][1]["npc"])
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.lodge_api_move(state, 7, 42, {"action": "start"})
        self.assertIsNone(err)
        self.assertEqual(game["phase"], "playing")
        board = bot.lodge_board_json(game, 42)
        self.assertTrue(board["can_act"])
        self.assertEqual(board["key"], "lodge")

    def test_lodge_lobby_keyboard_has_how_to_play(self):
        # FB-0194: the Lodge lobby (Telegram message) needs a
        # "How to play" button to the tutorial, like Fugu's.
        game = bot.LG.new_game(7, 42, "Ada")
        kb = bot.lodge_keyboard(game)
        flat = [b for row in kb for b in row]
        howto = [b for b in flat if b.get("text") == "🎥 How to play"]
        self.assertEqual(len(howto), 1)
        self.assertEqual(howto[0]["url"], bot.LDG_HOW_TO_PLAY_URL)

    def test_lodge_board_json_carries_chat_id(self):
        # FB-0195: the Mini App was blank because lodge_board_json
        # omitted chat_id, so ldSelect(pick.chat_id) got undefined and
        # ldRefresh exited early. Fugu's board_json carries it; Lodge's
        # must too.
        game = bot.LG.new_game(7, 42, "Ada")
        board = bot.lodge_board_json(game, 42)
        self.assertEqual(board["chat_id"], 7)

    def test_open_lobbies_filters_chat_and_phase(self):
        state = {key: {} for key in GR.GAME_KEYS}
        state["leaves"]["7"] = {"phase": "lobby", "players": [{}, {}]}
        state["fellowship"]["7"] = {"phase": "playing", "players": [{}]}
        state["regicide"]["8"] = {"phase": "lobby", "players": [{}]}
        rows = bot.open_lobbies(state, 7)
        self.assertEqual([(r["key"], r["players"]) for r in rows], [("leaves", 2)])
        self.assertEqual(rows[0]["join"], "/leaves_join")

    def test_games_rich_message_uses_scorecard_table_style(self):
        state = {key: {} for key in GR.GAME_KEYS}
        state["leaves"]["7"] = {"phase": "lobby", "players": [{}, {}]}
        rich = bot.games_rich_message(state, 7)
        tables = [b for b in rich["blocks"] if b["type"] == "table"]
        self.assertEqual(len(tables), 2)
        self.assertTrue(all(t["is_bordered"] and t["is_striped"] and t["is_compact"]
                            for t in tables))
        cells = tables[0]["cells"]
        self.assertEqual([c["text"] for c in cells[0]],
                         ["Game", "Start", "In this chat"])
        row = next(r for r in cells if r[0]["text"] == "🍃 13 Leaves")
        self.assertEqual([c["text"] for c in row],
                         ["🍃 13 Leaves", "/leaves", "lobby (2 in) - /leaves_join"])
        lobby_rows = [[c["text"] for c in r] for r in tables[1]["cells"]]
        self.assertIn(["🍃 13 Leaves", "2", "/leaves_join"], lobby_rows)

    def test_games_spectate_keyboard_only_in_progress(self):
        state = {key: {} for key in GR.GAME_KEYS}
        state["leaves"]["7"] = {"phase": "lobby", "players": [{}]}
        state["fellowship"]["7"] = {"phase": "playing", "players": [{}]}
        state["regicide"]["8"] = {"phase": "playing", "players": [{}]}
        with patch.object(bot, "WEB_URL", "https://example.test/app"):
            kb = bot.games_spectate_keyboard(state, 7, "private")
        self.assertEqual(len(kb), 1)
        btn = kb[0][0]
        self.assertEqual(btn["text"], "👁 Spectate 💍 Fellowship of the Ring")
        self.assertIn("app=fellowship", btn["web_app"]["url"])
        self.assertIn("chat_id=7", btn["web_app"]["url"])

    def test_games_command_sends_rich_with_text_fallback(self):
        state = {key: {} for key in GR.GAME_KEYS}
        state["leaves"]["7"] = {"phase": "lobby", "players": [{}, {}]}
        state["fellowship"]["7"] = {"phase": "playing", "players": [{}]}
        msg = {"chat": {"id": 7, "type": "private"},
               "from": {"id": 42, "first_name": "A"}, "text": "/games"}
        with patch.object(bot, "WEB_URL", "https://example.test/app"), \
                patch.object(bot, "send_rich", return_value={"ok": True}) as rich, \
                patch.object(bot, "send") as send:
            bot.handle_command(state, msg)
        rich.assert_called_once()
        send.assert_not_called()
        self.assertEqual(rich.call_args.args[2][0][0]["text"],
                         "👁 Spectate 💍 Fellowship of the Ring")
        with patch.object(bot, "WEB_URL", "https://example.test/app"), \
                patch.object(bot, "send_rich", return_value={"ok": False}), \
                patch.object(bot, "send") as send:
            bot.handle_command(state, msg)
        text = send.call_args.args[1]
        self.assertIn("Open lobbies in this chat", text)
        self.assertIn("🍃 13 Leaves — 2 in · /leaves_join", text)

    def test_unknown_command_stays_silent(self):
        # FB-0004: unrecognised /commands (e.g. meant for another bot in a
        # shared group) must not make the bot reply and spam the chat.
        for with_game in (False, True):
            state = {key: {} for key in GR.GAME_KEYS}
            if with_game:
                state["games"]["7"] = {"phase": "lobby", "players": []}
            msg = {"chat": {"id": 7, "type": "group"},
                   "from": {"id": 42, "first_name": "A"}, "text": "/roll"}
            with patch.object(bot, "send") as send, \
                    patch.object(bot, "send_rich") as rich:
                bot.handle_command(state, msg)
            send.assert_not_called()
            rich.assert_not_called()

    def test_known_flip7_command_still_hints_when_no_game(self):
        state = {key: {} for key in GR.GAME_KEYS}
        msg = {"chat": {"id": 7, "type": "private"},
               "from": {"id": 42, "first_name": "A"}, "text": "/flip7_join"}
        with patch.object(bot, "send") as send:
            bot.handle_command(state, msg)
        send.assert_called_once()
        self.assertIn("No Flip 7 game here yet", send.call_args.args[1])

    def test_flip7_cancel(self):
        # FB-0178: /flip7_cancel cancels the Flip 7 game in this chat.
        def _msg(text, uid=42):
            return {"chat": {"id": 7, "type": "group"},
                    "from": {"id": uid, "first_name": "A"}, "text": text}

        state = {key: {} for key in GR.GAME_KEYS}
        state["games"]["7"] = {"phase": "playing",
                               "players": [{"user_id": 42, "name": "Creator"}],
                               "created_by": 42, "chat_id": 7}
        # Non-creator cannot cancel, and is told who the creator is
        # (FB-0357: named and pinged, not just refused).
        with patch.object(bot, "send") as send, \
                patch.object(bot, "save_state") as save:
            bot.handle_command(state, _msg("/flip7_cancel", uid=99))
        self.assertIn("7", state["games"])
        self.assertIn("Only the creator can cancel", send.call_args.args[1])
        self.assertIn('The creator is <a href="tg://user?id=42">Creator</a>.',
                      send.call_args.args[1])
        save.assert_not_called()
        # Creator cancels: game removed, state saved.
        with patch.object(bot, "send") as send, \
                patch.object(bot, "save_state") as save:
            bot.handle_command(state, _msg("/flip7_cancel"))
        self.assertNotIn("7", state["games"])
        self.assertIn("Flip 7 game cancelled", send.call_args.args[1])
        save.assert_called_once()
        # No game here: the usual Flip 7 hint, not silence.
        with patch.object(bot, "send") as send:
            bot.handle_command(state, _msg("/flip7_cancel"))
        self.assertIn("No Flip 7 game here yet", send.call_args.args[1])

    def test_every_cancel_refusal_names_the_creator(self):
        # FB-0357: every /<game>_cancel refusal goes through
        # creator_cancel_message, which names the creator — no game
        # may send the bare refusal again.
        with open(os.path.join(ROOT, "bot.py"), encoding="utf-8") as handle:
            src = handle.read()
        self.assertNotIn('send(chat_id, "⛔ Only the creator can cancel.")',
                         src)
        self.assertGreaterEqual(src.count("creator_cancel_message(g)"),
                                len(GR.GAME_KEYS))
        # Creator no longer among the players: still identified by id.
        msg = bot.creator_cancel_message(
            {"created_by": 42, "players": [{"user_id": 7, "name": "B"}]})
        self.assertIn("The creator is user 42.", msg)
        # No created_by (Altay): the creator is players[0].
        msg = bot.creator_cancel_message(
            {"players": [{"user_id": 42, "name": "Creator"},
                         {"user_id": 7, "name": "B"}]})
        self.assertIn('The creator is <a href="tg://user?id=42">Creator</a>.',
                      msg)

    def test_state_json_accept_sets(self):
        state = {"leaves": {"-1": {"passed": {1, 2}, "nested": {"x": {3}}}}}
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(bot, "STATE_FILE", os.path.join(tmp, "state.json")):
                bot.save_state(state)
                with open(bot.STATE_FILE) as handle:
                    saved = json.load(handle)
        self.assertEqual(saved["leaves"]["-1"]["passed"], [1, 2])

    def test_leaves_module_contract(self):
        self.assertTrue(LEAVES_MODULE.validate())
        game = LEAVES_MODULE.new_game(1, 1, "A")
        game["players"].append(LEAVES_MODULE.new_player(2, "B"))
        game["players"].append(LEAVES_MODULE.new_player(3, "C"))
        self.assertEqual(len(game["players"]), 3)
        board = LEAVES_MODULE.board_json(game, 1)
        self.assertTrue(board["is_player"])
        self.assertEqual(board["passed_ids"], [])
        json.dumps(board)

    def test_leaves_module_applies_pass(self):
        game = LEAVES_MODULE.new_game(1, 1, "A")
        for user_id in (2, 3):
            game["players"].append(LEAVES_MODULE.new_player(user_id, str(user_id)))
        game["phase"] = "playing"
        game["row"] = [{"value": 5, "count": 1}]
        game["current_index"] = 0
        events = []
        self.assertIsNone(
            LEAVES_MODULE.apply_action(game, 0, "pass", {"take_index": 0}, events)
        )
        self.assertEqual(game["passed"], [1])
        json.dumps(game)

    def test_azul_npc_plays_by_itself(self):
        # FB-0302: the NPC auto-plays; a board poll on its turn resolves
        # it and hands control back to the human.
        game = bot.AZ.new_game(7, 42, "Ada")
        self.assertIsNone(bot.add_npc("azul", game))
        self.assertTrue(game["players"][1]["npc"])
        events = []
        self.assertIsNone(bot.AZ.start_game(game, events))
        game["current"] = 1
        self.assertEqual(bot.azul_actor_idx(game, 42), 1)
        with patch.object(bot, "send_board", return_value={"ok": False}):
            board = bot.azul_board_json(game, 42)
        self.assertEqual(game["current"], 0)  # NPC took + placed by itself
        self.assertTrue(board["can_act"])
        self.assertTrue(board["players"][1]["npc"])
        self.assertTrue(board["options"])
        game["players"][1]["npc"] = False
        game["current"] = 1
        self.assertEqual(bot.azul_actor_idx(game, 42), 1)
        with patch.object(bot, "send_board", return_value={"ok": False}):
            self.assertTrue(bot.azul_board_json(game, 42)["can_act"])
        state = {"azul": {"7": game}}
        opt = bot.AZ.take_options(game)[0]
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.azul_api_move(state, 7, 42, {
                "action": "take", "source": opt["source"],
                "index": opt["index"], "color": opt["color"],
            })
            self.assertIsNone(err)
            self.assertEqual(game["pending"]["by"], 1)
            _, err = bot.azul_api_move(state, 7, 42, {"action": "place", "row": -1})
            self.assertIsNone(err)

    def test_player_mention_uses_player_name(self):
        game = {"players": [{"user_id": 42, "name": "A<b>"}]}
        self.assertEqual(
            bot.player_mention(game, 42),
            '<a href="tg://user?id=42">A&lt;b&gt;</a>',
        )

    def test_leaves_render_pings_current_player(self):
        game = LEAVES_MODULE.new_game(1, 42, "A&B")
        for user_id in (43, 44):
            game["players"].append(LEAVES_MODULE.new_player(user_id, str(user_id)))
        game["phase"] = "playing"
        game["row"] = [{"value": 5, "count": 1}]
        game["current_index"] = 0
        for player in game["players"]:
            player["hand"] = [5, 6]
        with patch.object(bot, "send_board", return_value={"ok": True, "result": {"message_id": 1}}) as send:
            bot.leaves_render(game)
        text = send.call_args.args[2]
        self.assertIn('<a href="tg://user?id=42">A&amp;B</a>', text)

    def test_fellowship_render_pings_current_player(self):
        game = FTR.new_game(1, 42, "A&B")
        game["players"].append(FTR.new_player(43, "B"))
        game["phase"] = "choosing"
        game["selection_order"] = [0]
        game["selection_pos"] = 0
        with patch.object(bot, "send_board", return_value={"ok": True, "result": {"message_id": 1}}) as send:
            bot.fotr_render(game)
        text = send.call_args.args[2]
        self.assertIn('<a href="tg://user?id=42">A&amp;B</a>', text)
    def test_toybattle_npc_plays_by_itself_and_racks_are_private(self):
        game = bot.TB.new_game(7, 42, "Ada")
        self.assertIsNone(bot.add_npc("toybattle", game))
        self.assertTrue(game["players"][1]["npc"])
        events = []
        self.assertIsNone(bot.TB.start_game(game, events))
        game["current"] = 1
        self.assertEqual(bot.toybattle_actor_idx(game, 42), 1)
        with patch.object(bot, "send_board", return_value={"ok": False}):
            board = bot.toybattle_board_json(game, 42)
        self.assertEqual(board["actor"], 0)  # FB-0302: NPC moved by itself
        self.assertTrue(board["can_act"])
        # TV mode: NPC rack is private too
        self.assertEqual(board["players"][1]["rack"], [])
        state = {"toybattle": {"7": game}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.toybattle_api_move(state, 7, 42, {"action": "draw"})
            self.assertIsNone(err)
        game["players"][1]["npc"] = False
        game["players"][1]["user_id"] = 43
        board = bot.toybattle_board_json(game, 42)
        self.assertTrue(board["can_act"])
        self.assertFalse(board["players"][1]["rack"])
        self.assertEqual(bot.toybattle_actor_idx(game, 999), None)
    def test_altay_npc_can_be_controlled_and_hands_are_private(self):
        game = bot.AL.new_game(7, 42, "Ada")
        self.assertIsNone(bot.add_npc("altay", game))
        self.assertTrue(game["players"][1]["npc"])
        events = []
        self.assertIsNone(bot.AL.start_game(game, events))
        board = bot.altay_board_json(game, 42)
        self.assertTrue(board["can_act"])
        # TV mode: NPC hands are private too (autoplay, no driving)
        self.assertEqual(board["players"][1]["hand"], [])
        self.assertEqual(board["players"][1]["hand_count"], 5)
        self.assertEqual(len(board["market"]), 10)
        game["players"][1]["npc"] = False
        game["players"][1]["user_id"] = 43
        game["current"] = 1
        board = bot.altay_board_json(game, 42)
        self.assertEqual(board["players"][1]["hand"], [])
        self.assertFalse(board["can_act"])
        state = {"altay": {"7": game}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.altay_api_move(state, 7, 43, {"action": "end"})
            self.assertIsNone(err)
        self.assertEqual(game["current"], 0)

    def test_altay_api_can_add_npc_from_lobby(self):
        game = bot.AL.new_game(7, 42, "Ada")
        state = {"altay": {"7": game}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            events, err = bot.altay_api_move(state, 7, 42, {"action": "npc"})
        self.assertIsNone(err)
        self.assertTrue(game["players"][1]["npc"])
        self.assertTrue(events)

    def test_altay_api_can_enable_seafarers_and_play_sea_moves(self):
        game = bot.AL.new_game(7, 42, "Ada")
        state = {"altay": {"7": game}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.altay_api_move(state, 7, 42,
                                        {"action": "seafarers", "enabled": True})
            self.assertIsNone(err)
            self.assertIsNone(bot.add_npc("altay", game))
            _, err = bot.altay_api_move(state, 7, 42, {"action": "start"})
            self.assertIsNone(err)
            board = bot.altay_board_json(game, 42)
            self.assertTrue(board["seafarers"])
            self.assertEqual(len(board["market"]), 13)
            game["players"][0]["hand"].append("shipwright")
            _, err = bot.altay_api_move(state, 7, 42,
                                        {"action": "play", "index": len(game["players"][0]["hand"]) - 1,
                                         "params": {"zone": "A"}})
            self.assertIsNone(err)
            self.assertEqual(game["players"][0]["ships"]["A"], 1)
            game["players"][0]["resources"]["food"] = 3
            _, err = bot.altay_api_move(state, 7, 42,
                                        {"action": "trade", "give": {"food": 3}, "receive": "wood"})
            self.assertIsNone(err)
            self.assertEqual(game["players"][0]["resources"]["wood"], 1)


class BlackFlagTests(unittest.TestCase):
    def test_lobby_has_how_to_play_button(self):
        # FB-0085: the Black Flag lobby has a "🎥 How to play" button that
        # opens the how-to-play video, both on the Telegram board and in the
        # Mini App lobby.
        game = BF.new_game(-1004393094474, 1, "Alice")
        kb = bot.blackflag_keyboard(game)
        flat = [b for row in kb for b in row]
        howto = [b for b in flat if b.get("text") == "🎥 How to play"]
        self.assertEqual(len(howto), 1)
        self.assertEqual(howto[0].get("url"), bot.BF_HOW_TO_PLAY_URL)
        self.assertIn("youtube.com/watch?v=hXee_G0-voc", howto[0]["url"])
        js = open(os.path.join(ROOT, "assets", "blackflag", "scripts", "blackflag.js")).read()
        self.assertIn("BF_HOW_TO_PLAY_URL", js)
        self.assertIn("youtube.com/watch?v=hXee_G0-voc", js)
        self.assertIn("openLink", js)
        self.assertIn("bfHowTo", js)
        html = open(os.path.join(ROOT, "assets", "shared", "flip7.html")).read()
        self.assertIn('id="bfHowTo"', html)
        self.assertIn("🎥 How to play", html)

    def test_deck_and_role_metadata_are_consistent(self):
        self.assertEqual(set(BF.CARD_DECK), set(BF.CARD_INFO))
        self.assertTrue(all(copies > 0 for copies in BF.CARD_DECK.values()))
        self.assertEqual(set(BF.CAPTAIN_SHIP), set(BF.CAPTAINS))
        self.assertTrue(all(ship in BF.SHIPS for ship in BF.CAPTAIN_SHIP.values()))
        for count in range(BF.MIN_PLAYERS, BF.MAX_PLAYERS + 1):
            roles = BF.ROLE_DECKS[count]
            self.assertEqual(len(roles), count)
            self.assertIn(905, roles)

    def test_setup_deals_cards_and_hides_info(self):
        game = BF.new_game(7, 42, "Ada")
        for uid, name in ((43, "Ben"), (44, "Cy"), (45, "Dee")):
            self.assertIsNone(BF.join_game(game, uid, name))
        events = []
        self.assertIsNone(BF.start_game(game, events))
        total = sum(len(p["hand"]) for p in game["players"]) + len(game["deck"]) + len(game["discard"])
        self.assertEqual(total, sum(BF.CARD_DECK.values()))
        self.assertEqual(len(game["ship_row"]), 3)
        self.assertEqual(game["hourglass"], 7)
        self.assertEqual(len({p["role"] for p in game["players"]}), 4)
        self.assertTrue(events)
        outsider = BF.board_json(game, 999)
        self.assertTrue(all(p["hand"] == [] for p in outsider["players"]))
        own = BF.board_json(game, 42)
        self.assertEqual(len(own["players"][0]["hand"]), len(game["players"][0]["hand"]))

    def test_shot_can_be_passed_and_damages_target(self):
        game = BF.new_game(7, 42, "Ada")
        for uid, name in ((43, "Ben"), (44, "Cy"), (45, "Dee")):
            BF.join_game(game, uid, name)
        BF.start_game(game, [])
        current = game["current"]
        game["players"][current]["ship"] = 400
        targets = BF._target_options(game, current, attack=True)
        self.assertTrue(targets)
        target = targets[0]
        game["players"][current]["hand"] = [929]
        before = game["players"][target]["barrels"]
        events = []
        self.assertIsNone(BF.play_card(game, current, 0, target, events))
        self.assertEqual(game["pending"]["target"], target)
        self.assertIsNone(BF.pass_defense(game, target, events))
        self.assertIsNone(game["pending"])
        self.assertEqual(game["players"][target]["barrels"], before - 2)
        self.assertTrue(events)

    def test_npc_plays_by_itself_and_hands_are_private(self):
        game = bot.BF.new_game(7, 42, "Ada")
        BF.join_game(game, 43, "Ben")
        BF.join_game(game, 44, "Cy")
        self.assertIsNone(bot.add_npc("blackflag", game))
        events = []
        self.assertIsNone(bot.BF.start_game(game, events))
        npc_index = len(game["players"]) - 1
        game["current"] = npc_index
        self.assertEqual(bot.blackflag_actor_idx(game, 42), npc_index)
        with patch.object(bot, "send_board", return_value={"ok": False}):
            board = bot.blackflag_board_json(game, 42)
        # FB-0302: the NPC took its whole turn by itself; whoever must
        # act now is a human (its turn may end in a defence choice).
        self.assertFalse(game["players"][board["actor"]].get("npc"))
        # TV mode: NPC hand is private too
        self.assertEqual(board["players"][npc_index]["hand"], [])
        game["players"][npc_index]["npc"] = False
        game["players"][npc_index]["user_id"] = 99
        game["current"] = npc_index
        game["pending"] = None
        board = bot.blackflag_board_json(game, 42)
        self.assertEqual(board["players"][npc_index]["hand"], [])
        self.assertFalse(board["can_act"])
        state = {"blackflag": {"7": game}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.blackflag_api_move(state, 7, 99, {"action": "end"})
        self.assertIsNone(err)

    def test_hand_cards_carry_descriptions_and_miniapp_shows_them(self):
        # FB-0016: every card must carry its description in the API payload,
        # and the Mini App hand must render a caption under each card.
        for card in BF.CARD_DECK:
            info = BF.card_info(card)
            self.assertTrue(info["name"])
            self.assertTrue(info["text"])
        root = ROOT
        with open(os.path.join(root, "assets", "blackflag", "scripts", "blackflag.js")) as fh:
            js = fh.read()
        self.assertIn("function bfCardCell", js)
        self.assertIn("bfCardCell(c, canAct", js)
        with open(os.path.join(root, "assets", "shared", "flip7.html")) as fh:
            html = fh.read()
        self.assertIn(".bfcap{", html)
        self.assertIn(".bfcardwrap{", html)

    def test_api_can_add_npc_from_lobby(self):
        game = bot.BF.new_game(7, 42, "Ada")
        state = {"blackflag": {"7": game}}
        with patch.object(bot, "send_board", return_value={"ok": False}):
            events, err = bot.blackflag_api_move(state, 7, 42, {"action": "npc"})
        self.assertIsNone(err)
        self.assertTrue(game["players"][1]["npc"])
        self.assertTrue(events)


class NpcTests(unittest.TestCase):
    def test_multiple_npcs_get_unique_ids_and_names(self):
        game = bot.G.new_game(7, 42, "Ada")
        expected_ids = [-1, -2, -3, -4, -5]
        for user_id in expected_ids:
            self.assertIsNone(bot.add_npc("games", game))
            player = game["players"][-1]
            self.assertEqual(player["user_id"], user_id)
            self.assertTrue(player["npc"])
        self.assertEqual(len({p["user_id"] for p in game["players"]}), 6)
        self.assertEqual(len({p["name"] for p in game["players"]}), 6)
        self.assertEqual(bot.add_npc("games", game), bot.NPC_FULL["games"])
        self.assertNotIn("f7:npc", json.dumps(bot.keyboard(game)))

    def test_npc_button_stays_while_seats_remain(self):
        game = bot.G.new_game(7, 42, "Ada")
        bot.add_npc("games", game)
        bot.add_npc("games", game)
        self.assertIn("f7:npc", json.dumps(bot.keyboard(game)))
        two_player = bot.TB.new_game(7, 42, "Ada")
        bot.add_npc("toybattle", two_player)
        self.assertEqual(bot.add_npc("toybattle", two_player), bot.NPC_FULL["toybattle"])

    def test_each_npc_plays_by_itself(self):
        # FB-0302: with three NPCs, a board poll plays every NPC turn
        # (and NPC defence) until the human must act.
        game = bot.BF.new_game(7, 42, "Ada")
        for _ in range(3):
            self.assertIsNone(bot.add_npc("blackflag", game))
        events = []
        self.assertIsNone(bot.BF.start_game(game, events))
        self.assertEqual(len(game["players"]), 4)
        for index in range(1, 4):
            game["current"] = index
            game["pending"] = None
            self.assertEqual(bot.blackflag_actor_idx(game, 42), index)
            with patch.object(bot, "send_board", return_value={"ok": False}):
                board = bot.blackflag_board_json(game, 42)
            self.assertFalse(game["players"][board["actor"]].get("npc"))
            # NPC hands are public (a list, possibly emptied by playing)
            self.assertIsInstance(board["players"][index]["hand"], list)

    def test_rematch_keeps_human_creator_with_multiple_npcs(self):
        game = bot.G.new_game(7, 42, "Ada")
        bot.add_npc("games", game)
        bot.add_npc("games", game)
        game["phase"] = "game_end"
        state = {"games": {"7": game}}
        with patch.dict(bot.RENDERERS, {"games": lambda g, ev: None}):
            events, err = bot.rematch_game(state, "games", 7, -1)
        self.assertIsNone(err)
        self.assertTrue(events)
        rematch = state["games"]["7"]
        self.assertEqual(rematch["created_by"], 42)
        self.assertEqual([p["user_id"] for p in rematch["players"]], [42, -1, -2])
        self.assertTrue(all(p["npc"] for p in rematch["players"][1:]))

    def test_js_api_paths_have_bot_routes(self):
        # Fliptoons (fixed e366c10): the asset refactor mangled its fetch
        # paths to /api/assets/fliptoons/images/fliptoons/... and the Mini
        # App 404ed for ~25 days. The browser guard caught it; this static
        # check catches the same class in the normal suite, no browser.
        with open(os.path.join(ROOT, "bot.py"), encoding="utf-8") as handle:
            routes = set(re.findall(r'["\'](/api/[A-Za-z0-9_/-]+)["\']',
                                    handle.read()))
        missing = []
        for root, _dirs, files in os.walk(web_assets.ASSETS_DIR):
            for name in files:
                if not name.endswith(".js"):
                    continue
                path = os.path.join(root, name)
                with open(path, encoding="utf-8", errors="ignore") as handle:
                    for api in re.findall(
                            r'["\'`](/api/[A-Za-z0-9_/-]+)', handle.read()):
                        if api.rstrip("/") not in routes:
                            missing.append(f"{api} in {os.path.relpath(path, ROOT)}")
        self.assertEqual(sorted(set(missing)), [])

    def test_hand_to_board_flight_wiring(self):
        # 2026-12-22: FX.flyTo hand->board transition prototype.
        # The shared helper lives inline in flip7.html; each wired
        # game must capture sources before its rebuild and diff
        # prev vs new board (never animate on load/poll).
        with open(os.path.join(ROOT, "assets", "shared", "flip7.html"),
                  encoding="utf-8") as handle:
            html = handle.read()
        for needle in ("flyTo(dest,snap", "snap(sel,attr)",
                       "prefers-reduced-motion", ".fxflight{",
                       # Batch B-CARD-2 pop-ins for pieces with no
                       # rendered flight source, scoped per prefix.
                       ".ps-pop{", ".lv-pop{", ".rn-pop{",
                       ".ft-pop{", ".ftr-pop{"):
            self.assertIn(needle, html)
        for game, fn in (("sevenwondersduel", "swFlights"),
                         ("forestshuffle", "foFlights"),
                         ("harmonies", "hmFlights"),
                         # Batch B-CARD-2 (2026-12-22).
                         ("rumblenation", "rnFlights"),
                         ("leaves", "lvFlights"),
                         ("fellowship", "ftrFlights"),
                         ("fliptoons", "ftFlights"),
                         ("pointsalad", "psFlights"),
                         # Batch C-CARD (2026-12-22).
                         ("thecrew", "tcFlights"),
                         ("loveletter", "llFlights"),
                         ("carnuta", "caFlights"),
                         ("citadelsduel", "cdFlights"),
                         # Batch B-BOARD (2026-12-22).
                         ("azul", "azFlights"),
                         ("biomos", "biFlights"),
                         ("potionexplosion", "peFlights"),
                         ("lodge", "ldFlights"),
                         ("toybattle", "tbFlights"),
                         ("rivervalleyglassworks", "rvgFlights"),
                         ("wanderingtowers", "wtFlights"),
                         ("seasaltpaper", "ssFlights"),
                         ("resarcana", "raFlights"),
                         ("knarr", "knFlights"),
                         ("altay", "alFlights"),
                         ("blackflag", "bfFlights"),
                         ("pixies", "pxFlights"),
                         ("finca", "fiFlights"),
                         ("parks", "pkFlights"),
                         ("reforest", "rfFlights"),
                         ("cafebaras", "cbFlights"),
                         ("popcorn", "pcFlights"),
                         ("fadenfroh", "ffFlights"),
                         ("agentavenue", "aaFlights"),
                         ("coffeerush", "crFlights"),
                         ("harvest", "hvFlights"),
                         ("tokaidoduo", "tdFlights"),
                         ("tornado", "tsFlights"),
                         ("spots", "spFlights")):
            path = os.path.join(ROOT, "assets", game, "scripts",
                                game + ".js")
            with open(path, encoding="utf-8") as handle:
                js = handle.read()
            self.assertIn("FX.flyTo", js, game)
            self.assertIn("prevBoard", js, game)
            self.assertIn(fn, js, game)
        # B-BOARD games gate flights to own-move / NPC-replay
        # renders (animNext), never load/lobby/poll, and pop/flash
        # with per-game scoped classes defined in the shared page.
        for needle in (".az-pop", ".bi-pop", ".pe-pop", ".ld-pop",
                       ".tb-pop", ".rv-pop", ".wt-pop",
                       ".pe-flash", ".tb-flash", ".wt-flash"):
            self.assertIn(needle, html)
        for game in ("azul", "biomos", "potionexplosion", "lodge",
                     "toybattle", "rivervalleyglassworks",
                     "wanderingtowers"):
            path = os.path.join(ROOT, "assets", game, "scripts",
                                game + ".js")
            with open(path, encoding="utf-8") as handle:
                js = handle.read()
            self.assertIn("animNext", js, game)
            self.assertTrue("phase === 'lobby'" in js
                            or "phase==='lobby'" in js, game)

    def test_every_loader_is_never_blank(self):
        # FB-0348/0352/0353/0355 + 2026-12-23 rollout: every game
        # loader must unhide its own panel (stale cached router
        # can't hide it), show caricamento immediately, and on
        # failure show riprovo and retry -- never a blank panel.
        # A new game shipping without the pattern fails here.
        skip = {"castlecombo-faces.js", "npc-replay.js", "table-panel.js", "table-flip.js"}
        missing = []
        for root, _dirs, files in os.walk(web_assets.ASSETS_DIR):
            if os.path.basename(root) != "scripts":
                continue
            for name in files:
                if not name.endswith(".js") or name in skip:
                    continue
                path = os.path.join(root, name)
                with open(path, encoding="utf-8",
                          errors="ignore") as handle:
                    js = handle.read()
                for needle in ("caricamento", "riprovo",
                               "classList.remove('hidden')"):
                    if needle not in js:
                        missing.append(
                            f"{needle} in {os.path.relpath(path, ROOT)}")
        self.assertEqual(sorted(missing), [])

    def test_miniapp_tv_learnings_wiring(self):
        # Albert 2026-12-24: TV phone learnings in the Telegram
        # Mini App — thumb-reach action bars, turn banner with
        # haptic, h1 turn-suffix dedupe.  Shared shell only.
        html = open(os.path.join(
            ROOT, "assets/shared/flip7.html")).read()
        for needle in (
                'body:not(.tv-spectator) [id$="Actions"]'
                ':has(button){position:fixed;',
                'body:not(.tv-spectator) #syncHit:not(.hidden)',
                'id="turnBanner"',
                "#turnBanner.mine",
                "body.my-turn::after",
                "HapticFeedback",
                "YOUR TURN",
                "Waiting on ",
                "window.__turnBanner"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
