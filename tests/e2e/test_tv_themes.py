"""TV picker, spectator and QR joins share a registry-keyed theme."""

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

from check_guide_overlays import BOT, T


@pytest.fixture(scope="module")
def browser():
    if not T.CHROME.exists():
        pytest.skip("no local Chromium or Chrome")
    with sync_playwright() as p:
        chrome = p.chromium.launch(executable_path=str(T.CHROME), args=["--no-sandbox"])
        yield chrome
        chrome.close()


@pytest.fixture
def tv(browser, tmp_path, monkeypatch):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    server = BOT.start_web_server({})
    page = browser.new_page(base_url=f"http://127.0.0.1:{server.server_port}",
                            viewport={"width": 1280, "height": 720})
    page.route("https://telegram.org/**", lambda route: route.fulfill(
        body="", content_type="text/javascript"))
    try:
        page.goto("/tv")
        expect(page.locator("#picker button")).to_have_count(len(BOT.TV_ENABLED_KEYS))
        yield page
    finally:
        page.close()
        server.shutdown()
        server.server_close()


def test_picker_themes_and_fit(tv):
    cards = tv.locator("#picker button")
    tables = cards.evaluate_all("cards => cards.map(c => getComputedStyle(c).backgroundImage)")
    assert "none" not in tables
    assert len(set(tables)) == len(BOT.TV_ENABLED_KEYS)
    for width, height in [(1024, 576), (1280, 720), (1920, 1080), (320, 568)]:
        tv.set_viewport_size({"width": width, "height": height})
        picker = tv.locator("#picker")
        assert picker.evaluate("p => p.scrollWidth <= p.clientWidth")
        assert picker.evaluate("p => p.scrollHeight <= p.clientHeight") == (width >= 1000)
        assert cards.evaluate_all("""cards => cards.every(c =>
            c.scrollWidth <= c.clientWidth && c.scrollHeight <= c.clientHeight)""")
        expect(tv.locator("#joinbtn")).to_be_in_viewport(ratio=1)


@pytest.mark.parametrize("key", ["games", "regicide", "spots", "rivervalleyglassworks"])
def test_picker_to_room_and_phone(tv, key):
    tile = tv.locator(f'#picker [data-game="{key}"]')
    table = tile.evaluate("c => getComputedStyle(c).backgroundImage")
    tile.locator(".game-name").click()
    expect(tv.locator("body")).to_have_attribute("data-game", key)
    expect(tv.locator("body")).to_have_css("background-image", table)
    expect(tv.locator("#qr")).to_be_in_viewport(ratio=1)
    tv.set_viewport_size({"width": 360, "height": 740})
    tv.goto(tv.url.replace("&tv=1", ""))
    expect(tv.locator("body")).to_have_css("background-image", table)
    expect(tv.locator("#joinroom")).to_be_in_viewport(ratio=1)
    expect(tv.locator("#roomchip")).to_be_in_viewport(ratio=1)


def test_illustrated_lobby_and_active_turn(tv):
    tile = tv.locator('#picker [data-game="regicide"]')
    accent = tile.locator(".meta").evaluate("el => getComputedStyle(el).color")
    tile.click()
    scene = tv.frame_locator("#gameframe").locator("#regicide .table-scene")
    expect(scene).to_be_visible()
    expect(tv.locator("#code")).to_have_css("color", accent)
    room = tv.locator("#code").inner_text()
    first = tv.request.post("/api/tv/join", data={"room": room, "name": "Ada"}).json()
    assert tv.request.post("/api/tv/join", data={"room": room, "name": "Bea"}).ok
    assert tv.request.post("/api/tv/move", data={
        "room": room, "token": first["token"], "action": "start"}).ok
    expect(tv.locator("#waitbar")).to_be_visible()
    expect(tv.locator("#waitbar")).to_have_css("border-top-color", accent)
    expect(scene).to_be_hidden()
    expect(tv.locator("#side")).to_be_hidden()


def test_rummikub_room_fills_viewport(tv):
    tv.locator('#picker [data-game="rummikub"]').click()
    room = tv.locator("#code").inner_text()
    tokens = [tv.request.post("/api/tv/join", data={
        "room": room, "name": name}).json()["token"] for name in ("Ada", "Bea", "Max")]
    board = tv.request.post("/api/tv/move", data={
        "room": room, "token": tokens[0], "action": "start"}).json()["board"]
    frame = tv.locator("#gameframe")
    game = tv.frame_locator("#gameframe")
    expect(tv.locator("#side")).to_be_hidden()
    expect(game.locator(".rk-player")).to_have_count(3)
    tv.wait_for_function("window.__tvFit?.phase === 'play'")
    expect(frame).to_be_in_viewport(ratio=0.99)
    expect(game.locator("#rummikub")).to_have_css("background-image", "none")

    # Direct room links are used by both guests and returning players.
    tv.goto(f"/tv?room={room}")
    expect(game.locator(".rk-player")).to_have_count(3)
    expect(tv.locator("#qr")).to_be_hidden()
    expect(tv.locator("#viewtoggle")).to_be_in_viewport()
    expect(game.locator("body")).to_have_css("background-color", "rgba(0, 0, 0, 0)")
    assert frame.bounding_box()["width"] == tv.viewport_size["width"]
    tv.set_viewport_size({"width": 360, "height": 568})
    expect(frame).to_be_in_viewport(ratio=1)
    frame.hover()
    tv.mouse.wheel(0, 1000)
    expect(game.locator("#rkLog")).to_be_in_viewport()

    tv.evaluate("args => localStorage.setItem(...args)",
                [f"tv_token_{room}", tokens[board["actor"]]])
    tv.reload()
    expect(game.locator("#rkDraw")).to_be_visible()
    for width, height in [(360, 568), (1366, 768)]:
        tv.set_viewport_size({"width": width, "height": height})
        expect(game.locator("#rkDraw")).to_be_in_viewport(ratio=1)
        box = frame.bounding_box()
        assert box["x"] == 0 and box["width"] == width
        assert box["y"] + box["height"] == pytest.approx(height, abs=1)
        assert tv.evaluate("document.documentElement.scrollHeight <= innerHeight")


def test_host_changes_removes_and_cancels(tv, browser):
    tv.locator('#picker [data-game="regicide"]').click()
    room = tv.locator("#code").inner_text()
    tv.reload()
    expect(tv.locator("#changegame")).to_be_visible()
    phone = browser.new_page(viewport={"width": 390, "height": 844})
    phone.route("https://telegram.org/**", lambda route: route.fulfill(
        body="", content_type="text/javascript"))
    try:
        phone.goto(tv.url.replace("&tv=1", ""))
        expect(phone.locator("#hosttools")).to_be_hidden()
        phone.locator("#nameinput").fill("Ada")
        phone.locator("#joinroom").click()
        expect(phone.locator("#npcbtn")).to_be_visible()
        phone.locator("#npcbtn").click()
        expect(tv.locator("#playersbtn")).to_have_text("Players (2)")
        tv.locator("#playersbtn").click()
        tv.locator('[data-remove="-1"]').click()
        expect(tv.locator("#playersbtn")).to_have_text("Players (1)")
        tv.locator("#changegame").click()
        tv.locator('#othergames [data-game="games"]').click()
        expect(tv.locator("#title")).to_contain_text("Flip 7")
        expect(phone.locator("#startbtn")).to_be_visible()
        expect(tv.locator("#code")).to_have_text(room)
        tv.locator("#playersbtn").click()
        tv.get_by_role("button", name="Remove Ada").click()
        expect(phone.locator("#joinroom")).to_be_visible()
        phone.locator("#joinroom").click()
        expect(phone.locator("#startbtn")).to_be_visible()
        assert tv.request.post("/api/tv/join", data={"room": room, "name": "Bea"}).ok
        phone.locator("#startbtn").click()
        expect(tv.locator("#waitbar")).to_be_visible()
        expect(tv.locator("#changegame")).to_be_hidden()
        expect(tv.locator("#playersbtn")).to_be_hidden()
        tv.locator("#cancelgame").click()
        tv.get_by_role("button", name="Back", exact=True).click()
        expect(tv.locator("#waitbar")).to_be_visible()
        tv.locator("#cancelgame").click()
        tv.locator("#confirmcancel").click()
        expect(tv.locator("#picker")).to_be_visible()
        expect(phone.locator("#backbtn")).to_be_visible()
        expect(phone.locator("#side")).to_be_hidden()
        expect(phone.locator("#backbtn")).to_have_css("background-color", "rgb(255, 218, 98)")
    finally:
        phone.close()
