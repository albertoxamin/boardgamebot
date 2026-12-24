"""Exercise the mobile panels against the local bot, with no Telegram traffic."""

import json
import random

import pytest

import test_miniapp_fugu as T

BOT = T.BOT
TABLES = [
    (BOT.PC, "pc"), (BOT.FG, "fg"), (BOT.HV, "hv"),
    (BOT.RV, "rv"), (BOT.KN, "kn"), (BOT.AA, "aa"),
]


@pytest.fixture(scope="module")
def browser():
    if not T.CHROME.exists():
        pytest.skip("Chromium is not installed")
    with T.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(T.CHROME))
        yield browser
        browser.close()


@pytest.fixture
def table(browser, monkeypatch):
    for name in ("send_board", "send", "edit", "api", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **kw: {"ok": True, "result": {"message_id": 1}})
    monkeypatch.setattr(BOT, "save_state", lambda *a, **kw: None)
    state, errors = {}, []
    server = BOT.start_web_server(state)
    context = browser.new_context(viewport={"width": 360, "height": 780}, has_touch=True)
    context.set_default_timeout(5000)
    context.route("**/telegram-web-app.js", lambda r: r.fulfill(body=""))

    def open_game(engine, g, uid):
        game = engine.__name__
        state[game] = {str(T.CHAT_ID): g}
        param = ("rvg" if game == "rivervalleyglassworks" else game) + str(T.CHAT_ID)
        user = {"id": uid, "first_name": "Ada"}
        data = T.sign_init_data(uid, "Ada", param)
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(
            "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
            "ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
            % (json.dumps(data), json.dumps({"user": user, "start_param": param})))
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html?app={param}")
        return page

    try:
        yield open_game
    finally:
        context.close()
        server.shutdown()
        server.server_close()
        assert not errors


def test_agent_avenue_npc_lobby(table):
    g = BOT.AA.new_game(T.CHAT_ID, T.USER_ID, "Ada")
    page = table(BOT.AA, g, T.USER_ID)
    page.locator("#aaNpc").tap()
    roster = page.locator("#aaTurn .seat-roster span")
    roster.nth(1).wait_for()
    assert roster.nth(1).inner_text().count("NPC") == 1
    assert page.locator("#aaStart").is_enabled()
    assert page.locator("#aaNpc").is_hidden()


def test_seat_table_themes(table):
    palettes = set()
    for engine, prefix in TABLES:
        game = engine.new_game(T.CHAT_ID, T.USER_ID, "Ada")
        game["players"].append(engine.new_player(43, "Lin"))
        page = table(engine, game, T.USER_ID)
        page.set_viewport_size({"width": 320, "height": 568})
        start = page.locator(f"#{prefix}Start")
        start.wait_for()
        # Each game's lobby and pinned action share an accent, not Flip 7's.
        heading = page.locator(f"#{prefix}Turn .seat-summary strong")
        accent = start.evaluate("el => getComputedStyle(el).backgroundColor")
        assert heading.evaluate("el => getComputedStyle(el).color") == accent
        assert page.locator("#syncStart").evaluate("el => getComputedStyle(el).backgroundColor") != accent
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        palettes.add(accent)
        page.close()
    assert len(palettes) == len(TABLES)


@pytest.mark.parametrize("engine,prefix", TABLES)
def test_mobile_turn(table, engine, prefix):
    game = engine.__name__
    g = engine.new_game(T.CHAT_ID, T.USER_ID, "Ada")
    page = table(engine, g, T.USER_ID)
    page.locator(f"#{prefix}Turn .seat-roster").wait_for()
    assert "Ada · You" in page.locator(f"#{prefix}Turn .seat-roster").inner_text()
    assert page.locator(f"#{prefix}Npc").is_visible()
    assert page.locator(f"#{prefix}HowTo").is_visible()
    start = page.locator(f"#{prefix}Start")
    assert start.is_enabled() == (engine is BOT.HV)
    if engine is BOT.HV:
        assert start.inner_text() == "Start solo"
    T.SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=T.SHOTS / f"{game}-lobby.png")
    page.close()

    g["players"].append(engine.new_player(43, "Lin"))
    page = table(engine, g, T.USER_ID)
    page.locator(f"#{prefix}Turn .seat-summary").wait_for()
    assert page.locator(f"#{prefix}Start").is_enabled()
    assert page.locator(f"#{prefix}Npc").is_visible() == (engine is not BOT.AA)
    page.close()
    guest = table(engine, g, 999)
    guest.locator(f"#{prefix}Turn .seat-summary").wait_for()
    assert guest.locator(f"#{prefix}Join").is_visible() == (engine is not BOT.AA)
    assert guest.locator(f"#{prefix}Start").is_hidden()
    guest.close()
    args = [[]] if engine is BOT.FG else []
    # Popcorn: The World After costs $2 and refunds $1 in a one-seat theater.
    seed = 16 if engine is BOT.PC else 1
    assert engine.start_game(g, *args, rng=random.Random(seed)) is None
    actor = engine.current_index(g) if engine is BOT.PC else g["players"].index(engine.current_player(g))
    page = table(engine, g, g["players"][actor]["user_id"])
    actions = page.locator(f"#{prefix}Actions")
    actions.wait_for()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=T.SHOTS / f"{game}-turn.png")
    if engine is BOT.PC:
        assert not actions.get_by_text("→ T").count()
        page.locator(".pc-offer:enabled").first.tap()
        assert "+$1 bonus · $4 left" in page.locator(".pc-destinations").inner_text()
        page.screenshot(path=T.SHOTS / f"{game}-select.png")
        page.locator(".pc-destinations button").first.tap()
        page.locator(".pc-destinations").wait_for(state="detached")
        assert g["players"][actor]["bought_movie"]
        assert g["players"][actor]["money"] == 4
    elif engine is BOT.FG:
        page.locator("button.fgcentrewrap").first.tap()
        assert page.locator("button.fgslot").count() == 18
        actions.get_by_text("Pass", exact=True).tap()
        assert not page.locator("button.fgslot").count()
        actions.get_by_text("Keep playing").tap()
        assert page.locator("button.fgslot").count() == 18
    elif engine is BOT.HV:
        assert actions.locator(".hv-setupchoice").count() == 2
        assert actions.evaluate("el => el.scrollHeight <= el.clientHeight")
        actions.locator(".hv-setupchoice").first.tap()
        actions.get_by_text("Setup 2 of 2", exact=False).wait_for()
    elif engine is BOT.RV:
        assert "2 overflow (−6 points)" in actions.locator('[data-act="draw"]').inner_text()
        actions.locator('[data-act="place"]').tap()
        page.locator(".rv-mine [data-rv-act]").first.wait_for()
    elif engine is BOT.KN:
        page.locator("button.kn-dest").first.tap()
        actions.locator('[data-kn-act="paycancel"]').wait_for()
        assert "Select crew" in actions.inner_text()
        actions.locator('[data-kn-act="paycancel"]').tap()
        page.locator("#knMain .kn-hand button").first.tap()
        page.locator(".kn-boardrow button").first.wait_for()
    elif engine is BOT.AA:
        page.locator(".aa-hand button").first.tap()
        assert "2 of 2" in actions.inner_text()
        page.locator(".aa-hand button:not(.aa-selected)").first.tap()
        page.locator('[data-aa-mark="offer-down"]').wait_for()
    page.close()

    spectator = table(engine, g, 999)
    spectator.locator(f"#{game}").get_by_text("Spectating", exact=False).first.wait_for()
    assert not spectator.locator(f"#{game} button:visible").count()
    assert not spectator.locator("[data-rv-act], .aa-hand, .kn-hand").count()
