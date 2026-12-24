"""Phone lobbies and first moves against the local bot, without Telegram."""

import importlib
import random
import shutil

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

from check_guide_overlays import BOT, T, init_script, wire


@pytest.fixture(scope="module")
def browser():
    chrome = str(T.CHROME) if T.CHROME.exists() else shutil.which("google-chrome")
    if not chrome:
        pytest.skip("no local Chromium or Chrome")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        yield browser
        browser.close()


TABLES = [
    ("biomos", "bi", "take0"),
    ("carnuta", "ca", "take_"),
    ("wanderingtowers", "wt", "push"),
    ("resarcana", "ra", "draft_"),
    ("seasaltpaper", "ss", "draw_deck"),
    ("reforest", "rf", "play_"),
]


@pytest.mark.parametrize("key,prefix,choice", TABLES)
def test_table_phone(browser, tmp_path, monkeypatch, key, prefix, choice):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    for name in ("api", "edit", "send", "send_board", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **k: {"ok": True, "result": {"message_id": 1}})

    engine = importlib.import_module(key)
    game = engine.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    players = game["players"]
    server = BOT.start_web_server({key: {str(T.CHAT_ID): game}})
    page = browser.new_page(viewport={"width": 320, "height": 568},
                            is_mobile=True, has_touch=True, reduced_motion="reduce")
    try:
        errors = []
        wire(page, errors, errors)
        start_param = f"{key}{T.CHAT_ID}"
        page.add_init_script(init_script(start_param))
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html?app={start_param}")
        start = page.locator(f"#{prefix}Start")
        seats = page.locator(f"#{key} .table-ready")
        expect(seats).to_contain_text(f"1 / {engine.MAX_PLAYERS} seats")
        expect(start).to_be_in_viewport(ratio=1)
        # The shared shell contains all games. Only these tables opt into
        # illustrated themes, and each must render its own scene.
        panels = page.locator(".illustrated-table").evaluate_all("els => els.map(el => el.id)")
        assert sorted(panels) == sorted(game_key for game_key, _, _ in TABLES)
        scene = page.locator(f"#{key}").evaluate("""el => {
            const style = getComputedStyle(el, '::before');
            return {image: style.backgroundImage, height: parseFloat(style.height)};
        }""")
        assert f"/assets/{key}/images/{key}-scene.svg" in scene["image"]
        assert scene["height"] > 0
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if key == "reforest":
            expect(start).to_have_text("Start solo")
            expect(start).to_be_enabled()
        else:
            expect(start).to_be_disabled()
        if key == "seasaltpaper":
            salt = page.locator('[data-ss-move="extra_salt"]')
            salt.tap()
            expect(salt).to_have_attribute("aria-pressed", "true")
        players.extend(engine.new_player(i, f"Player {i}") for i in range(1, engine.MAX_PLAYERS))
        page.reload()
        expect(seats).to_contain_text(f"{engine.MAX_PLAYERS} / {engine.MAX_PLAYERS}")
        expect(page.locator(f"#{prefix}Npc")).to_be_hidden()
        if key == "resarcana":
            expect(start).to_be_disabled()
            page.locator('[data-ra-toggle="lux"]').tap()
        expect(start).to_be_enabled()
        players[0]["user_id"] = 999
        page.reload()
        expect(seats).to_contain_text("Table full")
        for suffix in ("Start", "Join", "Npc"):
            expect(page.locator(f"#{prefix}{suffix}")).to_be_hidden()
        if key in ("resarcana", "seasaltpaper"):
            expect(page.locator(f"#{prefix}Main button:disabled")).to_have_count(2)
        players[0]["user_id"] = T.USER_ID

        # Use a repeatable deal with the viewer as the acting player.
        del players[2:]
        assert not engine.start_game(game, random.Random(14))
        actor = engine.current_player(game)
        if actor != players[0]:
            for field in ("user_id", "name"):
                players[0][field], actor[field] = actor[field], players[0][field]
        if key == "seasaltpaper":
            game["discards"][0].clear()
        if key == "wanderingtowers":
            engine._move_tower(game, players.index(actor), 1, 0, 1)
        page.reload()
        expect(page.locator(f"[data-{prefix}-player]").first).to_have_attribute(
            f"data-{prefix}-player", str(players.index(actor)))
        expect(page.locator(f"#{prefix}Actions p")).to_be_visible()
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if key == "reforest":
            for goal in page.locator(".rf-sz-goal").all():
                badge = goal.locator(".rf-badge").bounding_box()
                name = goal.locator(".rf-visitor-name").bounding_box()
                assert badge["y"] + badge["height"] <= name["y"]
        with page.expect_response(f"**/api/{key}/move") as move:
            page.locator(f'[data-{prefix}-act^="{choice}"]').first.tap(timeout=4000)
        assert move.value.ok and move.value.json()["ok"]
        if key == "seasaltpaper":
            page.locator("[data-ss-pick]").first.tap()
            page.get_by_role("button", name="Discard here").tap()
            expect(page.locator('[data-ss-act="endturn"]')).to_be_visible()
            assert game["discards"][0]
        if key == "wanderingtowers":
            expect(page.locator('[data-wt-act="tower2_1"]')).to_be_visible()
            page.locator('[data-wt-space="2"]').tap()
            expect(page.locator(".wt-choices button")).to_have_count(2)
            with page.expect_response("**/api/wanderingtowers/move") as tier:
                page.locator('.wt-choices [data-wt-act="tower2_1"]').tap()
            assert tier.value.json()["ok"]
            assert engine.tower_count(game, 2) == 1

        # Let the board sprites finish before navigating away. Otherwise
        # Chromium reports canceled image loads as request failures.
        page.wait_for_load_state("networkidle")
        actor["user_id"] = 999
        page.reload(wait_until="networkidle")
        expect(page.locator(f"#{prefix}Actions")).to_contain_text("Spectating")
        expect(page.locator(f"[data-{prefix}-act]")).to_have_count(0)

        # A spectator can reopen a finished table without taking a seat.
        game["phase"] = "game_end"
        page.reload()
        page.locator(f"#{prefix}Rematch").tap(timeout=4000)
        expect(page.locator(f"#{prefix}Join")).to_be_visible()
        expect(seats).to_contain_text(f"2 / {engine.MAX_PLAYERS}")
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()
