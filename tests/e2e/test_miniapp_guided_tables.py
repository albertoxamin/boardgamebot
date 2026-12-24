"""Lobby and first-turn checks against the Mini App on a narrow phone."""

import importlib
import random
import shutil
from pathlib import Path

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

from check_guide_overlays import BOT, T, init_script, wire


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        chrome = next((p for p in (pw.chromium.executable_path, T.CHROME,
                                   shutil.which("chromium"), shutil.which("google-chrome"))
                       if p and Path(p).is_file()), None)
        if not chrome:
            pytest.skip("Chromium not installed")
        browser = pw.chromium.launch(executable_path=str(chrome))
        yield browser
        browser.close()


def submit(page, selector):
    with page.expect_response("**/move") as response:
        page.locator(selector).first.tap()
    assert response.value.json()["ok"]


@pytest.mark.parametrize("key,prefix", [
    ("harmonies", "hm"), ("parks", "pk"), ("citadelsduel", "cd"),
    ("finca", "fi"), ("loveletter", "ll"), ("sevenwondersduel", "sw"),
])
def test_table(browser, monkeypatch, tmp_path, key, prefix):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    for name in ("send_board", "send", "edit", "api", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **kw: {"ok": True, "result": {"message_id": 1}})
    engine = importlib.import_module(key)
    game = engine.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    server = BOT.start_web_server({key: {str(T.CHAT_ID): game}, "games": {}})
    page = browser.new_page(viewport={"width": 320, "height": 568}, has_touch=True,
                            is_mobile=True)
    page.set_default_timeout(5000)
    try:
        errors = []
        wire(page, errors, errors)
        param = f"{key}{T.CHAT_ID}"
        page.add_init_script(init_script(param))
        with page.expect_response("**/table-scene.svg") as scene:
            page.goto(f"http://127.0.0.1:{server.server_port}/flip7.html?app={param}")
        assert scene.value.ok
        assert scene.value.url.endswith(f"/assets/{key}/images/table-scene.svg")
        start = page.locator(f"#{prefix}Start")
        start.wait_for()
        assert start.is_enabled() == (key == "harmonies")
        assert "Ada (you)" in page.locator(".table-seats").inner_text()
        assert "undefined" not in page.locator("body").inner_text()
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if key == "sevenwondersduel":
            submit(page, '[data-sw-act="toggle_agora"]')
            page.wait_for_selector('[data-sw-act="toggle_agora"][aria-pressed=true]')
            submit(page, '[data-sw-act="toggle_agora"]')

        game["players"].append(engine.new_player(45, "Matteo"))
        page.reload()
        start.wait_for()
        assert start.is_enabled()
        accent = page.locator(f"#{key} .table-status").evaluate("el => getComputedStyle(el).color")
        expect(start).to_have_css("background-color", accent)
        rng = random.Random(1)  # Love Letter starts with a Guard
        assert not engine.start_game(game, rng)
        # View the opening turn from the active seat, even for a random starter.
        if engine.actor_index(game) == 1:
            game["players"][0]["user_id"], game["players"][1]["user_id"] = 45, T.USER_ID
        page.reload()
        hint = page.locator(f"#{prefix}Actions p")
        hint.wait_for()
        expect(hint).to_be_in_viewport(ratio=1)
        expect(hint).to_have_css("border-left-color", accent)
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert "undefined" not in page.locator("body").inner_text()
        if key == "harmonies":
            submit(page, ".hm-space.hm-target")
            page.locator("#hmActions a").tap()
            page.locator(".hm-hand button").first.tap()
            submit(page, ".hm-legal")
        elif key == "parks":
            page.locator('[data-pk-hiker="1"]').tap()
            assert "Hiker 2" in hint.inner_text()
            submit(page, '[data-pk-act^="move_1_"]')
        elif key == "citadelsduel":
            choices = page.locator('[data-cd-act^="uniqsel:"]')
            choices.first.tap()
            assert "1/2" in hint.inner_text()
            choices.nth(1).tap()
            submit(page, '[data-cd-act^="keepuniq:"]')
        elif key == "finca":
            page.locator(".fi-moves summary").tap()
            submit(page, '.fi-moves [data-fi-act^="place:"]')
        elif key == "loveletter":
            # The API returns the final turn before replay frames have finished.
            banner = page.locator("#turnBanner")
            expect(banner).to_be_visible()
            page.evaluate("llReplay([LL_.board, LL_.board, LL_.board], LL_.board)")
            expect(banner).to_be_hidden()
            page.locator("#llActions").tap()  # skip the replay
            expect(banner).to_be_visible()
            assert page.locator(".ll-choice b").count() == 2
            submit(page, 'button.ll-choice:has-text("Guard")')
            submit(page, '[data-ll-act^="target_"]')
            expect(page.locator(".ll-guesses button")).to_have_count(9)
            submit(page, '[data-ll-act="guess_2"]')
        else:
            submit(page, '[data-sw-act^="draft_"]')
            # Finish drafting to reach the build/discard selection tray.
            for _ in range(7):
                choice = engine.pending_options(game)[0]["id"]
                assert not engine.apply_action(game, engine.actor_index(game), choice, rng)
            actor = engine.actor_index(game)
            game["players"][actor]["user_id"] = T.USER_ID
            game["players"][1 - actor]["user_id"] = 45
            page.reload()
            card = page.locator('[data-sw-act^="sel_"]').first
            card.tap()
            expect(page.locator(".sw-selected")).to_have_count(1)
            expect(page.locator('[data-sw-act^="discard_"]')).to_be_visible()
            card.tap()
            expect(page.locator(".sw-selected")).to_have_count(0)
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("key,preview", [
    ("harmonies", '.hm-lobby-img[alt="Board side A"]'),
    ("sevenwondersduel", '[data-sw-act="toggle_agora"]:disabled'),
])
def test_empty_tv_preview(browser, monkeypatch, key, preview):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    state = {}
    code, error = BOT.tv_create(state, key)
    assert not error
    chat = BOT.tv_board(state, code)["chat_id"]
    server = BOT.start_web_server(state)
    page = browser.new_page()
    try:
        errors = []
        wire(page, errors, errors)
        page.goto(f"http://127.0.0.1:{server.server_port}/flip7.html"
                  f"?app={key}{chat}&tvroom={code}&tvspec=1")
        expect(page.locator(preview)).to_be_visible()
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()
