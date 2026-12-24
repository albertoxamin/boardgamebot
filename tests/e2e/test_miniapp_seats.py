"""Phone lobbies and on-board actions, with the local bot and no Telegram traffic."""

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
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        yield browser
        browser.close()


@pytest.fixture
def open_game(browser, tmp_path, monkeypatch):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    for name in ("api", "edit", "send", "send_board", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **k: {"ok": True, "result": {"message_id": 1}})
    state = {}
    server = BOT.start_web_server(state)
    page = browser.new_page(viewport={"width": 320, "height": 568},
                            is_mobile=True, has_touch=True)
    errors = []
    wire(page, errors, errors)

    def load(key, game=None):
        if game is None:
            game = BOT.GAME_MAKERS[key](T.CHAT_ID, T.USER_ID, T.USER_NAME)
        state[key] = {str(T.CHAT_ID): game}
        start = f"{key}{T.CHAT_ID}"
        page.add_init_script(init_script(start))
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html?app={start}")
        return page

    try:
        yield load
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("key,prefix,solo", [
    ("pixies", "px", False), ("shallowsea", "sh", True),
    ("everbloom", "evb", True), ("rummikub", "rk", False),
    ("lodge", "ld", True), ("cafebaras", "cb", False),
])
def test_lobby(open_game, key, prefix, solo):
    page = open_game(key)
    lobby = page.locator(f"#{key} .seat-lobby")
    start = page.locator(f"#{prefix}Start")
    expect(lobby).to_contain_text(T.USER_NAME + " (you)")
    art = lobby.evaluate("el => getComputedStyle(el).backgroundImage")
    assert f"/assets/{key}/images/table.svg" in art
    assert not page.locator("#synced, .app-header").evaluate_all(
        "els => els.some(el => getComputedStyle(el).getPropertyValue('--scene'))")
    expect(start).to_be_in_viewport(ratio=1)
    if solo:
        expect(start).to_be_enabled()
    else:
        expect(start).to_be_disabled()
        page.locator(f"#{prefix}Npc").tap()
        expect(start).to_be_enabled()
        assert lobby.inner_text().count("🤖") == 1
    if key == "pixies":
        page.locator("#pxFlower").tap()
        expect(lobby).to_contain_text("2/6")
        expect(page.locator("#pxFlower")).to_have_attribute("aria-pressed", "true")
    if key == "rummikub":
        page.locator("#rkRounds").tap()
        expect(page.locator("#rkRounds")).to_contain_text("5")


def two_players(engine):
    game = engine.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    game["players"].append(engine.new_player(43, "Bea"))
    assert engine.start_game(game, rng=random.Random(1)) is None
    return game


def test_pixies_take_card(open_game):
    page = open_game("pixies", two_players(BOT.PX))
    page.locator("#pxMain button").first.tap()
    expect(page.locator("#pxActions")).to_contain_text("Waiting for Bea")


def test_shallowsea_tv_shows_scoring_without_input(open_game):
    page = open_game("shallowsea")
    expect(page.locator("#shStart")).to_be_enabled()
    page.evaluate("document.body.classList.add('tv-spectator')")
    page.locator("#shStart").evaluate("button => button.click()")
    expect(page.locator(".sh-ecotext").first).to_be_visible()


def test_shallowsea_rotate_draft(open_game):
    page = open_game("shallowsea")
    page.locator("#shStart").tap()
    page.locator('[data-sh-act^="seltile_sealife"]').first.tap()
    rotate = page.locator("#shRotate")
    expect(rotate).to_be_in_viewport(ratio=1)
    rotate.tap()
    expect(rotate).to_contain_text("90°")
    rotate.focus()
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    expect(rotate).to_contain_text("270°")
    page.locator('[data-sh-act="draftspace_11"]').tap()
    expect(rotate).to_be_hidden()
    expect(page.locator(".sh-phead")).to_contain_text("1/18")


def test_everbloom_four_seats_and_unused_tiles(open_game):
    game = BOT.EV.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    for i in range(3):
        game["players"].append(BOT.EV.new_player(50 + i, f"Player {i}"))
    rng = random.Random(1)
    BOT.EV.start_game(game, rng=rng)
    game["spaces"][0].update(card=BOT.EV.hybrid_card(1), pollinators={"0": 1})
    BOT.EV._start_migration(game, rng)
    page = open_game("everbloom", game)
    expect(page.locator('#evbActions [data-evb-act^="opt:tile:"]')).to_have_count(5)
    for selector, count in ((".evb-landmark", 7), (".evb-space", 8)):
        positions = page.locator(selector).evaluate_all(
            "els => els.map(e => e.style.left + '/' + e.style.top)")
        assert len(set(positions)) == count
    page.get_by_text("Habitat tile A", exact=True).tap()
    expect(page.locator(".evb-tile")).to_have_text("A")


def test_rummikub_initial_meld(open_game):
    game = two_players(BOT.RK)
    game["players"][0]["rack"] = [
        {"id": n, "c": "blue", "n": n} for n in (9, 10, 11, 12)]
    game["table"] = [[{"id": n, "c": "red", "n": n} for n in range(1, 9)]]
    page = open_game("rummikub", game)
    page.locator(".rk-racktile").first.tap()
    expect(page.locator(".rk-table button.rk-tile")).to_have_count(0)
    page.locator(".rk-racktile").nth(1).tap()
    page.locator(".rk-ghost").tap()
    expect(page.locator("#rkDone")).to_be_disabled()
    page.locator(".rk-racktile").first.tap()
    page.locator(".rk-ghost").tap()
    page.locator(".rk-table button.rk-tile").first.tap()
    page.locator(".rk-table button.rk-tile").nth(1).tap()
    page.locator(".rk-table .rk-drop").last.tap()
    expect(page.locator("#rkDone")).to_be_enabled()
    page.locator(".rk-table button.rk-tile").first.tap()
    page.get_by_text("Return to rack").tap()
    expect(page.locator("#rkDone")).to_be_disabled()
    page.locator(".rk-racktile").first.tap()
    page.locator(".rk-table .rk-drop").tap()
    page.locator("#rkDone").tap()
    expect(page.locator("#rkActions")).to_contain_text("Waiting for Bea")


def test_lodge_find_targets(open_game):
    page = open_game("lodge")
    page.locator("#ldStart").tap()
    refresh = page.locator("#ldActions .ldrefresh button")
    expect(refresh).to_have_count(4)
    assert len({button.bounding_box()["y"] for button in refresh.all()}) == 1
    page.locator("#ldDisplay [data-ldtile]").first.tap()
    page.get_by_text("Show spots", exact=False).tap()
    expect(page.locator(".ldghost").first).to_be_in_viewport()
    page.get_by_text("Cancel selection").tap()
    expect(page.locator(".ldghost")).to_have_count(0)


def test_lodge_hint_without_refresh_buttons(open_game):
    game = two_players(BOT.LG)
    game["players"][0]["refresh_tokens"] = 0
    page = open_game("lodge", game)
    hint = page.locator("#ldActions .ldhint")
    expect(hint).to_contain_text("Tap a room")
    expect(page.locator("#ldActions button")).to_have_count(0)
    # Without a pinned dock the hint sits on the light board.
    expect(hint).to_have_css("color", page.locator("#lodge").evaluate(
        "el => getComputedStyle(el).color"))


def test_cafebaras_refill(open_game):
    game = BOT.CB.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    game["players"].append(BOT.CB.new_player(43, "Bea"))
    page = open_game("cafebaras", game)
    page.locator("#cbStart").tap()
    page.locator("[data-serve]").first.tap()
    confirm = page.get_by_text("Confirm refill", exact=False)
    expect(confirm).to_be_disabled()
    page.locator(".cbpick").first.tap()
    expect(confirm).to_be_enabled()
    confirm.tap()
    expect(page.locator("#cbTurn")).to_contain_text("Waiting for Bea")
    expect(page.locator(".cbpick")).to_have_count(0)
