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


def check_harmonies_grid(page, side):
    # Bounding boxes of the painted slots in the uncropped board WebPs.
    width, height, edges = {
        "A": (726, 579, [152, 50, 573, 505]),
        "B": (800, 643, [80, 108, 720, 507]),
        "C": (800, 637, [82, 56, 718, 553]),
        "D": (800, 637, [39, 90, 763, 537]),
    }[side]
    boards = page.locator(".hm-hexwrap")
    expect(boards).to_have_count(2)
    for board in boards.all():
        box = board.bounding_box()
        scale = box["width"] / width
        assert box["height"] == pytest.approx(height * scale, abs=1)
        bounds = board.evaluate("""el => {
            const rect = el.getBoundingClientRect();
            const slots = [...el.children].map(c => c.getBoundingClientRect());
            return [Math.min(...slots.map(c => c.left)) - rect.left,
                    Math.min(...slots.map(c => c.top)) - rect.top,
                    Math.max(...slots.map(c => c.right)) - rect.left,
                    Math.max(...slots.map(c => c.bottom)) - rect.top];
        }""")
        assert bounds == pytest.approx([v * scale for v in edges], abs=1)


@pytest.mark.parametrize("key,prefix,side", [
    *(("harmonies", "hm", side) for side in "ABCD"),
    ("parks", "pk", None), ("citadelsduel", "cd", None), ("finca", "fi", None),
    ("loveletter", "ll", None), ("sevenwondersduel", "sw", None),
])
def test_table(browser, monkeypatch, tmp_path, key, prefix, side):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    for name in ("send_board", "send", "edit", "api", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **kw: {"ok": True, "result": {"message_id": 1}})
    engine = importlib.import_module(key)
    game = engine.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    if side:
        assert not engine.set_option(game, "side", side)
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
            expect(page.locator(".hm-legal")).to_have_count(len(engine.BOARDS[side]))
            check_harmonies_grid(page, side)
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


@pytest.mark.parametrize("width,height", [(320, 568), (390, 844)])
def test_sintra_turn(browser, monkeypatch, tmp_path, width, height):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "_send_game_board", lambda *a, **kw: None)
    game = BOT.SI.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    for uid, name in enumerate(("Marco", "Lea", "Sofia"), 43):
        game["players"].append(BOT.SI.new_player(uid, name))
    assert not BOT.SI.start_game(game, random.Random(4))
    # Two yellows from factory 5 complete the third strip.
    player = game["players"][0]
    player["strips"][2]["panes"] = ["white", "white", "yellow", None, None]
    server = BOT.start_web_server({"sintra": {str(T.CHAT_ID): game}, "games": {}})
    page = browser.new_page(viewport={"width": width, "height": height},
                            has_touch=True, is_mobile=True)
    try:
        errors = []
        wire(page, errors, errors)
        param = f"sintra{T.CHAT_ID}"
        page.add_init_script(init_script(param))
        page.goto(f"http://127.0.0.1:{server.server_port}/flip7.html?app={param}")
        expect(page.locator(".si-factory")).to_have_count(9)
        expect(page.locator(".si-factories")).to_be_in_viewport(ratio=1)
        expect(page.locator('[data-si-act="take:f:4:yellow"]')).to_have_text("×2")
        assert page.locator(".si-group").evaluate_all("""groups => groups.every(el => {
            const rect = el.getBoundingClientRect();
            return rect.width >= 44 && rect.height >= 44 &&
                el.contains(document.elementFromPoint(rect.x + rect.width/2, rect.y + rect.height/2));
        })""")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        submit(page, '[data-si-act="take:f:4:yellow"]')
        expect(page.locator('[data-si-act="place:2"]')).to_be_in_viewport(ratio=1)
        expect(page.locator(".si-mine .si-wall")).to_be_in_viewport(ratio=1)
        expect(page.locator('[data-si-act="place:5"]')).to_have_accessible_name(
            "Strip 6: place 1, break 1")
        # The keyboard target must stand out from the other legal strips.
        strips = page.locator("button.si-strip")
        strips.first.press("Tab")
        expect(strips.nth(1)).to_be_focused()
        assert strips.nth(1).evaluate("el => getComputedStyle(el).outline") != (
            strips.first.evaluate("el => getComputedStyle(el).outline"))
        submit(page, '[data-si-act="place:2"]')
        expect(page.locator("#siActions button")).to_have_count(2)
        for choice in page.locator("#siActions button").all():
            expect(choice).to_be_in_viewport(ratio=1)
            assert choice.bounding_box()["height"] >= 44
        submit(page, '#siActions [data-si-act="keep:0"]')
        expect(page.locator("[data-si-act]")).to_have_count(0)
        assert player["windows"][2][0] == "white"
        expect(page.locator(".si-mine .si-pane-win")).to_be_in_viewport(ratio=1)

        # A crowded centre must still be playable above the reset tray.
        game["current"] = 0
        game["center"] = ["teal"] * 10 + ["white", "yellow", "pink", "orange"]
        page.reload()
        expect(page.locator('[data-si-act="reset"]')).to_be_visible()
        expect(page.locator('[data-si-act="take:c:teal"]')).to_have_text("×10")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        submit(page, '[data-si-act="take:c:teal"]')
        expect(page.locator('[data-si-act="place:4"]')).to_be_in_viewport(ratio=1)
        assert game["pending"]["count"] == 10 and player["broken"] == 1
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()


def test_sevenwonders_draft(browser, monkeypatch, tmp_path):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "_send_game_board", lambda *a, **kw: None)
    chat_id = -42

    def telegram(method, **params):
        assert method == "getChatMember"
        assert params == {"chat_id": chat_id, "user_id": T.USER_ID}
        return {"ok": True, "result": {"status": "member"}}

    monkeypatch.setattr(BOT, "api", telegram)
    game = BOT.W7.new_game(chat_id, T.USER_ID, T.USER_NAME)
    server = BOT.start_web_server({"sevenwonders": {str(chat_id): game}, "games": {}})
    page = browser.new_page(viewport={"width": 320, "height": 568}, has_touch=True,
                            is_mobile=True)
    try:
        errors = []
        wire(page, errors, errors)
        param = f"sevenwonders{chat_id}"
        page.add_init_script(init_script(param))
        page.goto(f"http://127.0.0.1:{server.server_port}/flip7.html?app={param}")
        expect(page.locator("#w7Start")).to_be_disabled()
        submit(page, "#w7Npc")
        submit(page, "#w7Npc")
        submit(page, "#w7Start")
        expect(page.locator(".w7-sides button")).to_have_count(2)
        submit(page, '[data-move="night"]')
        expect(page.locator(".w7-hand button:enabled")).to_have_count(7)
        page.locator(".w7-hand button").first.tap()
        expect(page.locator(".w7-preview")).to_be_visible()
        assert "undefined" not in page.locator("#sevenwonders").inner_text()
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        submit(page, '[data-kind="sell"]')
        expect(page.locator(".w7-hand button:enabled")).to_have_count(6)
        assert game["turn"] == 2 and game["players"][0]["coins"] >= 6
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("key,preview", [
    ("sevenwonders", "#sevenwonders .table-status"),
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
