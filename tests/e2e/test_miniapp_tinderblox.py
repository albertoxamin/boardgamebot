"""Touch input on the real Tinderblox board, with a stub Telegram bridge."""
import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

from check_guide_overlays import BOT, T, init_script, wire
import tinderblox


@pytest.fixture(scope="module")
def browser():
    if not T.CHROME.exists():
        pytest.skip("no local Chromium or Chrome")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(T.CHROME),
                                    args=["--no-sandbox", "--enable-unsafe-swiftshader"])
        yield browser
        browser.close()


@pytest.fixture
def table(browser, tmp_path, monkeypatch):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    for name in ("api", "edit", "send", "send_board", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **k: {"ok": True, "result": {"message_id": 1}})
    game = tinderblox.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    game["players"].append(tinderblox.new_player(T.USER_ID + 1, "Sam"))
    server = BOT.start_web_server({"tinderblox": {str(T.CHAT_ID): game}})
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True,
                            has_touch=True, reduced_motion="reduce")
    errors = []
    wire(page, errors, errors)
    param = f"tinderblox{T.CHAT_ID}"

    def launch(bridge):
        page.add_init_script(init_script(param) +
                             f"window.swipes = []; Object.assign(Telegram.WebApp, {bridge});")
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html?app={param}")
        return page

    try:
        yield game, launch
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()


def drag(page, x, y, dx, dy):
    session = page.context.new_cdp_session(page)
    for i in range(6):
        session.send("Input.dispatchTouchEvent", {
            "type": "touchMove" if i else "touchStart",
            "touchPoints": [{"x": x + dx * i / 5, "y": y + dy * i / 5}]})
    session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    session.detach()


def test_vertical_drag_and_aim(table, monkeypatch):
    _, launch = table
    start = tinderblox.start_game
    monkeypatch.setattr(tinderblox, "start_game", lambda g: start(g, seed=0))
    page = launch("""{
        isVerticalSwipesEnabled: true,
        disableVerticalSwipes() { swipes.push(false); },
        enableVerticalSwipes() { swipes.push(true); }
    }""")
    expect(page.locator("#tibStart")).to_be_enabled()
    assert page.evaluate("swipes") == []
    page.locator("#tibStart").tap()
    canvas = page.locator("#tibCanvas")
    expect(canvas).to_have_attribute("data-ghost-z", "0.000", timeout=10000)
    assert page.evaluate("swipes") == [False]
    box = canvas.bounding_box()
    x = box["x"] + int(canvas.get_attribute("data-ghost-screen-x"))
    y = box["y"] + int(canvas.get_attribute("data-ghost-screen-y"))
    scroll = page.evaluate("scrollY")
    drag(page, x, y, 0, 68)
    expect(canvas).not_to_have_attribute("data-ghost-z", "0.000")
    expect(canvas).to_have_attribute("data-elevation", "0.520")
    assert page.evaluate("scrollY") == scroll
    page.get_by_text("Top view", exact=True).tap()
    expect(canvas).to_have_attribute("data-elevation", "1.570")
    page.get_by_label("Rotate left").tap()
    page.locator("#tibCenter").tap()
    expect(canvas).to_have_attribute("data-ghost-x", "0.000")
    expect(canvas).to_have_attribute("data-ghost-z", "0.000")
    expect(canvas).to_have_attribute("data-ghost-yaw", "15")
    page.get_by_label("Reset camera").tap()
    expect(canvas).to_have_attribute("data-elevation", "0.520")
    drag(page, box["x"] + 30, y, 40, 35)
    expect(canvas).not_to_have_attribute("data-azimuth", "0.650")
    expect(canvas).to_have_attribute("data-ghost-z", "0.000")
    session = page.context.new_cdp_session(page)
    for distance in (40, 60, 80):
        session.send("Input.dispatchTouchEvent", {
            "type": "touchStart" if distance == 40 else "touchMove",
            "touchPoints": [{"x": x + offset, "y": y} for offset in (-distance, distance)]})
    session.send("Input.dispatchTouchEvent", {"type": "touchCancel", "touchPoints": []})
    session.detach()
    expect(canvas).not_to_have_attribute("data-zoom", "1.000")
    expect(canvas).to_have_attribute("data-ghost-z", "0.000")
    assert page.evaluate("swipes") == [False]
    page.evaluate("window.dispatchEvent(new Event('pagehide'))")
    assert page.evaluate("swipes") == [False, True]
    page.evaluate("window.dispatchEvent(new Event('pageshow'))")
    assert page.evaluate("swipes") == [False, True, False]
    page.set_viewport_size({"width": 320, "height": 568})
    box = canvas.bounding_box()
    for button in page.locator("#tibTools button").all():
        bounds = button.bounding_box()
        assert bounds["y"] + bounds["height"] <= box["y"]
    assert box["y"] + box["height"] <= page.locator("#tibActions").bounding_box()["y"]
    # Allow room for a scrollbar on a 320px screen.
    page.set_viewport_size({"width": 305, "height": 568})
    for _ in range(2):
        page.get_by_label("Rotate right").tap()
    place = page.locator("#tibPlace")
    expect(place).to_have_text("Place (-15°)")
    assert place.evaluate("button => button.scrollWidth <= button.clientWidth")


@pytest.mark.parametrize("bridge", [
    pytest.param("{}", id="no-swipe-api"),
    pytest.param("""{
        isVerticalSwipesEnabled: false,
        disableVerticalSwipes() { swipes.push(false); },
        enableVerticalSwipes() { swipes.push(true); }
    }""", id="already-disabled"),
    pytest.param("""{
        isVersionAtLeast() { return false; },
        disableVerticalSwipes() { swipes.push(false); }
    }""", id="older-telegram"),
])
def test_placement_retry_preserves_aim_and_swipe_settings(table, bridge):
    game, launch = table
    assert tinderblox.start_game(game, seed=3) is None
    page = launch(bridge)
    page.get_by_label("Rotate left").tap()
    page.route("**/api/tinderblox/move", lambda r: r.fulfill(
        json={"ok": False, "error": "Try again"}), times=1)
    page.locator("#tibPlace").tap()
    expect(page.locator("#tibError")).to_contain_text("Try again")
    expect(page.locator("#tibCanvas")).to_have_attribute("data-ghost-yaw", "15")
    page.locator("#tibPlace").tap()
    expect(page.locator("#tibTurn")).to_contain_text("Sam to place")
    expect(page.locator("#tibCenter")).to_be_hidden()
    page.evaluate("window.dispatchEvent(new Event('pagehide'))")
    assert page.evaluate("swipes") == []
