"""Phone lobby and turn controls against local games, without Telegram traffic."""
import importlib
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
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        yield browser
        browser.close()


@pytest.mark.parametrize("key,prefix,minimum,maximum", [
    ("toybattle", "tb", 2, 2),
    ("tokaidoduo", "td", 2, 2),
    ("altay", "ay", 2, 4),
    ("blackflag", "bf", 4, 8),
    ("rumblenation", "rn", 2, 4),
    ("fadenfroh", "ff", 1, 4),
])
def test_table_controls(browser, tmp_path, monkeypatch, key, prefix, minimum, maximum):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    for name in ("api", "edit", "send", "send_board", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **k: {"ok": True, "result": {"message_id": 1}})

    engine = importlib.import_module(key)
    game = BOT.GAME_MAKERS[key](T.CHAT_ID, T.USER_ID, T.USER_NAME)
    server = BOT.start_web_server({key: {str(T.CHAT_ID): game}})
    page = browser.new_page(viewport={"width": 320, "height": 568}, is_mobile=True,
                            has_touch=True, reduced_motion="reduce")
    errors = []
    wire(page, errors, errors)
    param = f"{key}{T.CHAT_ID}"
    page.add_init_script(init_script(param))
    refresh = "alRefresh()" if key == "altay" else f"{prefix}Refresh()"
    try:
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html?app={param}")
        panel = page.locator("#" + key)
        start = panel.locator(f"#{prefix}Start")
        join = panel.locator(f"#{prefix}Join")
        expect(panel.locator(".table-count")).to_contain_text(f"1 / {maximum}")
        art = panel.locator(".table-lobby").evaluate(
            "el => getComputedStyle(el, '::before').backgroundImage")
        assert f"/assets/{key}/images/" in art
        assert panel.evaluate("el => getComputedStyle(el).backgroundImage !== 'none'")
        expect(panel.locator(".me")).to_contain_text(f"{T.USER_NAME} · You")
        expect(join).to_be_hidden()
        expect(start).to_be_in_viewport(ratio=1)
        game["players"][0]["user_id"] = 999
        page.evaluate(refresh)
        expect(join).to_be_visible()
        expect(start).to_be_hidden()
        game["players"][0]["user_id"] = T.USER_ID
        page.evaluate(refresh)
        expect(start).to_be_visible()
        if minimum > 1:
            expect(start).to_be_disabled()
            for i, name in enumerate(["Sam", "Bea", "Max"][:minimum - 1], 1):
                game["players"].append(engine.new_player(T.USER_ID + i, name))
            page.evaluate(refresh)
            expect(panel.locator(".table-lobby li")).to_have_count(minimum)
        else:
            expect(start).to_have_text("Start solo game")
        expect(start).to_be_enabled()
        expect(start).to_be_in_viewport(ratio=1)
        assert page.evaluate("document.body.scrollWidth <= innerWidth")

        # Spectators cannot close a ready NPC-only lobby to new players.
        seats = game["players"]
        game["players"] = [dict(p, user_id=-i, npc=True) for i, p in enumerate(seats, 1)]
        page.evaluate(refresh)
        expect(start).to_be_hidden()
        expect(start).to_be_disabled()
        game["players"] = seats

        # Start in the engine so we can always exercise the viewer's own turn.
        assert not engine.start_game(game, [])
        if key == "toybattle":
            for owner, medal in enumerate(list(game["medals"])[:2]):
                game["medals"][medal] = owner
                game["players"][owner]["medals"] = 1
        elif key == "tokaidoduo":
            game["dice"]["merchant"] = 2  # Two destinations from the starting town.
        elif key == "blackflag":
            game["current"] = 0
            game["players"][0].update(captain=910, hand=[929])
            engine._start_pending(game, "shot", 1, 0, 1, 929, [])
        page.evaluate(refresh)
        expect(start).to_be_hidden()
        actions = panel.locator(f"#{prefix}Actions")
        expect(panel.locator(f"#{prefix}Turn")).to_be_visible()
        assert panel.evaluate("el => getComputedStyle(el).backgroundImage !== 'none'")
        if key == "toybattle":
            for team in ("blue", "red"):
                marker = panel.locator(f".tbmedal.tbclaimed.tb{team}")
                expect(marker).to_be_visible()
                assert "toybattle-medals.webp" in marker.evaluate(
                    "el => getComputedStyle(el).backgroundImage")
            draw = actions.locator("#tbDraw")
            expect(draw).to_have_text("Draw 2 troops")
            player = game["players"][0]
            rack = player["rack"]
            player["rack"] = rack + player["reserve"][:engine.RACK_LIMIT - len(rack)]
            page.evaluate(refresh)
            expect(draw).to_be_disabled()
            expect(draw).to_have_text("Rack full")
            player["rack"] = rack
            page.evaluate(refresh)
            panel.locator("[data-index]").first.tap()
            expect(actions).to_contain_text("Tap a glowing base")
            actions.get_by_text("Pick another troop").tap()
            expect(draw).to_be_in_viewport(ratio=1)
            draw.tap()
            expect(draw).to_be_hidden()
        elif key == "tokaidoduo":
            expect(actions).to_contain_text("Pick a die")
            actions.get_by_text("merchant").tap()
            expect(actions).to_contain_text("glowing destination")
        elif key == "altay":
            actions.get_by_text("Build", exact=True).tap()
            expect(actions.locator(".athint")).to_contain_text("Village")
            expect(panel.locator("#ayMarket .atcap strong").first).to_be_visible()
        elif key == "blackflag":
            expect(panel.locator("#bfHand")).to_contain_text("No defense available")
            actions.get_by_text("Pass defense").tap()
            expect(panel.locator(".bfpending")).to_have_count(0)
        elif key == "rumblenation":
            expect(actions.locator("#rnRoll")).to_be_in_viewport(ratio=1)
            actions.locator("#rnRoll").tap()
            expect(actions).to_contain_text("Choose a deployment")
            expect(panel.locator(".rncard:enabled")).to_have_count(0)
            expect(actions.locator("#rnReroll")).to_be_visible()
        else:
            cards = panel.locator("[data-solo-card]")
            expect(panel.locator("[data-take]")).to_be_disabled()
            cards.first.tap()
            expect(cards.first).to_have_attribute("aria-pressed", "true")
            expect(cards.nth(2)).to_be_disabled()
            cards.nth(1).tap()
            expect(panel.locator("[data-take]")).to_have_text("Take selected (2)")
            panel.locator("[data-take]").tap()
            actions.locator(".ffstitch").first.tap()
            expect(panel.locator("[data-place]").first).to_be_visible()
            expect(actions.locator(".ffstitch").first).to_have_attribute("aria-pressed", "true")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()
