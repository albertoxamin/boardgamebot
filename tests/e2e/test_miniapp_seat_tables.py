"""Phone-sized seat and action regressions against the local Mini App."""

import random
import re
import shutil

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

from check_guide_overlays import BOT, T, init_script, wire
import catan
import coffeerush
import forestshuffle
import pointsalad
import potionexplosion
import solstis
import thecrew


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
def table(browser, monkeypatch, tmp_path):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    for name in ("api", "edit", "send", "send_board", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **k: {"ok": True, "result": {"message_id": 1}})
    state = {}
    server = BOT.start_web_server(state)
    page = browser.new_page(viewport={"width": 320, "height": 568},
                            is_mobile=True, has_touch=True)
    page.set_default_timeout(5000)
    errors = []
    wire(page, errors, errors)

    def open_table(engine, game):
        key = engine.__name__
        state[key] = {str(T.CHAT_ID): game}
        start = key + str(T.CHAT_ID)
        page.add_init_script(init_script(start))
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html?app={start}")
        return page

    try:
        yield open_table
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()


def started(engine):
    game = engine.new_game(T.CHAT_ID, 45, "Matteo")
    game["players"].append(engine.new_player(T.USER_ID, T.USER_NAME))
    assert engine.start_game(game, rng=random.Random(7)) is None
    game["current"] = 1
    return game


@pytest.mark.parametrize("engine,prefix", [
    (solstis, "so"), (coffeerush, "cr"), (pointsalad, "ps"),
    (forestshuffle, "fo"), (potionexplosion, "pe"), (thecrew, "tc"),
])
def test_lobby_seat_limits(table, engine, prefix):
    game = engine.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    page = table(engine, game)
    start = page.locator(f"#{prefix}Start")
    npc = page.locator(f"#{prefix}Npc")
    expect(start).to_be_visible()
    expect(start).to_be_disabled()
    expect(start).to_have_css("opacity", "1")
    expect(npc).to_be_visible()
    # The Crew illustrates its mission instead of its action bar.
    prompt = page.locator(".tc-mission" if engine is thecrew else f"#{prefix}Actions")
    expect(prompt).to_have_css("background-image", re.compile(
        rf"/assets/{engine.__name__}/images/[^/]+\.svg"))
    disabled_bg = start.evaluate("el => getComputedStyle(el).backgroundColor")
    game["players"].extend(engine.new_player(100 + i, "LongName" * 5)
                           for i in range(1, engine.MAX_PLAYERS))
    page.reload()
    expect(page.locator(".seat-list")).to_contain_text("Table full")
    expect(npc).to_be_hidden()
    expect(start).to_be_enabled()
    expect(start).not_to_have_css("background-color", disabled_bg)
    expect(start).to_be_in_viewport(ratio=1)


def test_catan_build_on_island(table, tmp_path, monkeypatch):
    monkeypatch.setattr(catan, "random", random.Random(7))
    game = catan.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    game["players"].extend(catan.new_player(i, name) for i, name in [(1, "Bea"), (2, "Leo")])
    page = table(catan, game)
    expect(page.locator("#catStart")).to_be_enabled()
    expect(page).to_have_title("Catan")
    page.screenshot(path=tmp_path / "lobby.png", full_page=True)
    page.locator("#catStart").click()
    expect(page.locator("#catIsland")).to_be_visible()
    while game["turn"] != 0:
        assert not catan.npc_move(game)
    page.reload()
    sites = page.locator('[data-place^="settle:"]')
    expect(sites.first).to_be_visible()
    sites.first.click()
    expect(page.locator("#catan .chosen")).to_have_count(1)
    page.screenshot(path=tmp_path / "settle.png", full_page=True)
    page.get_by_role("button", name="Confirm settlement").click()
    page.locator('[data-place^="road:"]').first.click()
    page.get_by_role("button", name="Confirm road").click()
    expect(page.locator('[data-place^="road:"]')).to_have_count(0)
    assert game["roads"].count(0) == 1
    assert game["buildings"].count(0) == 1


def test_catan_turn_banner_waits_for_npc_replay(table, monkeypatch):
    monkeypatch.setattr(catan, "random", random.Random(42))
    game = catan.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    assert not BOT.add_npc("catan", game)
    assert not BOT.add_npc("catan", game)
    page = table(catan, game)
    page.locator("#catStart").click()
    expect(page.locator("#catTurn")).to_contain_text("NPC")
    expect(page.locator("#turnBanner")).to_be_hidden()
    expect(page.locator("#catTurn")).to_contain_text("You · Place")
    expect(page.locator("#turnBanner")).to_have_text("YOUR TURN")


def test_catan_trade_on_phone(table, tmp_path, monkeypatch):
    monkeypatch.setattr(catan, "random", random.Random(42))
    game = catan.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    game["players"].extend(catan.new_player(i, name) for i, name in [(1, "Bea"), (2, "Leo")])
    assert not catan.start_game(game)
    while game["phase"] != "roll":
        assert not catan.npc_move(game)
    game.update(turn=0, phase="play", dice=[3, 5])
    game["players"][0].update(hand=dict.fromkeys(catan.RESOURCES, 4), cards=["knight", "plenty"])
    page = table(catan, game)
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator("#catIsland")).to_be_visible()
    page.screenshot(path=tmp_path / "turn.png", full_page=True)
    page.locator('[data-mode="offer"]').click()
    page.locator('[name="give-wool"]').select_option("2")
    page.locator('[name="want-ore"]').select_option("1")
    page.get_by_role("button", name="Send offer").click()
    expect(page.locator("#catTurn")).to_contain_text("Respond to trade")
    page.get_by_role("button", name="Withdraw").click()
    expect(page.locator("#catTurn")).to_contain_text("Trade, build")
    page.set_viewport_size({"width": 1180, "height": 800})
    page.screenshot(path=tmp_path / "wide.png", full_page=True)


def test_catan_private_trade_response(table, monkeypatch):
    monkeypatch.setattr(catan, "random", random.Random(7))
    game = catan.new_game(T.CHAT_ID, 1, "Bea")
    game["players"].extend([catan.new_player(T.USER_ID, T.USER_NAME), catan.new_player(2, "Leo")])
    assert not catan.start_game(game)
    game.update(phase="play", turn=0)
    game["players"][0]["hand"]["wool"] = 2
    game["players"][1]["hand"]["ore"] = 1
    assert not catan.move(game, 0, "offer", dict(to=1, give={"wool": 2}, want={"ore": 1}))
    page = table(catan, game)
    page.get_by_role("button", name="Accept").click()
    expect(page.locator("#catTurn")).to_contain_text("Bea · Trade")
    expect(page.locator("#catan .cat-card b")).to_have_text(["0", "0", "2", "0", "0"])
    expect(page.locator("#catan [data-move]")).to_have_count(0)


def test_solstis_hand_next_to_display(table):
    page = table(solstis, started(solstis))
    tile = page.locator("#soMain [data-so-hand]").first
    expect(tile).to_be_in_viewport()
    tile.tap()
    expect(page.locator(".so-display [data-so-act]").first).to_be_visible()
    tile.tap()
    expect(page.locator(".so-display [data-so-act]")).to_have_count(0)


def test_coffee_pour(table):
    game = started(coffeerush)
    game.update(step="pour", gained=["milk"])
    page = table(coffeerush, game)
    milk = page.locator('[data-cr-ing="milk"]')
    milk.tap()
    expect(milk).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#crPlayers > div").first).to_have_attribute("data-cr-player", "1")
    cup = page.locator('[data-cr-pourcup="0"]')
    expect(cup).to_be_in_viewport(ratio=1)
    cup.tap()
    expect(page.locator('[data-cr-act="unpour_0_milk"]')).to_be_visible()


def test_point_salad_draft_and_flip(table):
    page = table(pointsalad, started(pointsalad))
    veggie = page.locator('[data-ps-act="veg0_0"]')
    veggie.tap()
    expect(page.locator(".ps-selected")).to_contain_text("1/2")
    veggie.tap()
    page.locator('[data-ps-act="point0"]').tap()
    expect(page.locator("[data-flip-to]")).to_be_in_viewport(ratio=1)
    expect(page.locator('[data-ps-act="endturn"]')).to_be_in_viewport(ratio=1)


def test_forest_shuffle_split_hand_cards(table):
    game = started(forestshuffle)
    game.update(step="choose", ctx={})
    game["players"][1].update(hand=[70, 120, 3, 4, 5, 6], forest=[
        {"card": 1, "sapling": True, "slots": {s: [] for s in forestshuffle.SLOTS}}])
    page = table(forestshuffle, game)
    expect(page.locator(".fo-zone")).to_have_count(4)
    expect(page.locator("#foPlayers")).not_to_contain_text("[object Object]")
    page.locator(".fo-zone-h0").tap()
    expect(page.locator(".fo-ghost").first).to_be_visible()


def test_potion_draft_explains_choices(table):
    game = started(potionexplosion)
    page = table(potionexplosion, game)
    tile = potionexplosion.tile_of(game["draft_row"][0])
    choice = page.locator(".pe-choice").first
    expect(choice).to_contain_text(f"{tile['name']} · {tile['vp']} VP")
    expect(choice).to_contain_text(tile["power"])


def test_potion_allocation_offers_both_colours(table):
    game = started(potionexplosion)
    game.update(phase="play", step="allocate", hand=["red", "blue"])
    game["players"][1]["brewing"][0] = {"uid": 0, "filled": []}
    page = table(potionexplosion, game)
    expect(page.locator('[data-pe-act="alloc_red_0"]')).to_have_text("red → Pot 1")
    page.locator('[data-pe-act="alloc_blue_0"]').tap()
    expect(page.locator('[data-pe-act="alloc_red_0"] .pe-badge')).to_have_text("Add red")
    expect(page.locator('[data-pe-act="alloc_red_0"]')).to_be_in_viewport(ratio=1)


def test_crew_communication_cannot_play_cards(table):
    game = started(thecrew)
    game.update(step="trick", leader=1)
    page = table(thecrew, game)
    play = page.locator('[data-tc-act^="play"]')
    expect(play.first).to_be_visible()
    toggle = page.locator("[data-tc-comm]")
    idle_bg = toggle.evaluate("el => getComputedStyle(el).backgroundColor")
    toggle.tap()
    expect(toggle).not_to_have_css("background-color", idle_bg)
    expect(page.locator('[data-tc-act^="comm"]').first).to_be_visible()
    expect(play).to_have_count(0)
    toggle.tap()
    expect(play.first).to_be_visible()
