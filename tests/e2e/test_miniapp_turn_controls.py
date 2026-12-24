"""Phone-sized Mini App turns against the local bot, without Telegram traffic."""

import shutil

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

import artichokes
import azul
import castlecombo
import fellowship
import fliptoons
import tornado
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
def phone(browser, tmp_path, monkeypatch):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    for name in ("api", "edit", "send", "send_board", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **k: {"ok": True, "result": {"message_id": 1}})
    state = {"games": {}}
    server = BOT.start_web_server(state)
    page = browser.new_page(viewport={"width": 320, "height": 640}, is_mobile=True, has_touch=True)
    errors = []
    wire(page, errors, errors)

    def open_game(module, game):
        key = module.__name__
        state[key] = {str(T.CHAT_ID): game}
        start = f"{key}{T.CHAT_ID}"
        page.add_init_script(init_script(start))
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html?app={start}")
        return page

    try:
        yield open_game
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()


def lobby(module):
    game = module.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    if module is castlecombo:
        game["players"].append(module.new_player(T.USER_ID, T.USER_NAME))
    return game


def test_panel_themes_are_distinct_and_scoped(phone):
    page = phone(fliptoons, lobby(fliptoons))
    expect(page.locator("#ftStart")).to_be_visible()
    backgrounds = page.evaluate("""() => {
        const panels = ['fliptoons', 'castlecombo', 'tornado', 'artichokes', 'fellowship', 'azul'];
        return panels.map(id => getComputedStyle(document.getElementById(id)).background);
    }""")
    assert len(set(backgrounds)) == 6

    # Shared class names must still get their original styles outside these panels.
    before, after = page.evaluate("""() => {
        const probe = document.createElement('div');
        probe.innerHTML = '<div class="table"><span class="small"></span>' +
                          '<button class="primary"></button><button class="hit"></button></div>';
        document.getElementById('synced').append(probe);
        const styles = () => Array.from(probe.querySelectorAll('*'), el => {
            const s = getComputedStyle(el);
            return [s.background, s.color, s.border, s.boxShadow];
        });
        const before = styles();
        const sheet = [...document.querySelectorAll('style')].find(s =>
            s.textContent.includes('/* Turn-control panel themes.'));
        const original = sheet.textContent;
        sheet.textContent = original.split('/* Turn-control panel themes.')[0] +
                            original.split('/* End turn-control panel themes. */')[1];
        const after = styles();
        sheet.textContent = original;
        probe.remove();
        return [before, after];
    }""")
    assert before == after


@pytest.mark.parametrize("module,prefix", [
    (fliptoons, "ft"), (castlecombo, "cc"), (tornado, "ts"),
    (artichokes, "at"), (fellowship, "ftr"), (azul, "az"),
])
def test_lobby_needs_two(phone, module, prefix):
    game = lobby(module)
    page = phone(module, game)
    start = page.locator(f"#{prefix}Start")
    expect(start).to_be_visible()
    expect(start).to_be_disabled()
    add_player = BOT._ft_player if module is fliptoons else module.new_player
    game["players"].append(add_player(45, "Matteo"))
    page.evaluate(f"{prefix}Refresh()")
    expect(start).to_be_enabled()


def started(module):
    game = lobby(module)
    add_player = BOT._ft_player if module is fliptoons else module.new_player
    game["players"].append(add_player(45, "Matteo"))
    start = tornado.start_picking if module is tornado else module.start_game
    assert start(game, []) is None
    return game


def test_market_budget_applies_in_zoom_too(phone):
    game = started(fliptoons)
    game.update(stage="market", market_idx=0, pending=None)
    game["players"][0].update(fame=3, fame_bonus=0, actions=2)
    page = phone(fliptoons, game)
    expect(page.locator("[data-hire]:enabled")).to_have_count(1)
    expect(page.locator("#ftSkip")).to_be_in_viewport()
    page.locator('[data-zslot="1"]').tap()
    expect(page.locator("[data-zhire]")).to_be_disabled()


def test_only_messenger_display_offers_actions(phone):
    game = started(castlecombo)
    game["current"] = 0
    game["players"][0]["gold"] = 0
    existing = game["decks"][castlecombo.CASTLE].pop()
    existing["fd"] = True
    game["players"][0]["tableau"].append(existing)
    page = phone(castlecombo, game)
    expect(page.locator("[data-flip]")).to_have_count(3)
    expect(page.locator(".ccinactive button")).to_have_count(0)
    for card in game["rows"][game["messenger"]]:
        if castlecombo.card_of(card)["cost"]:
            expect(page.locator(f'[data-buy="{card["id"]}"]')).to_be_disabled()
    page.locator("[data-flip]").first.tap()
    expect(page.locator(".ccspot")).to_have_count(4)
    page.locator(".ccspot").first.tap()
    expect(page.locator(".ccspot")).to_have_count(0)
    assert len(game["players"][0]["tableau"]) == 2


def test_castle_tiebreak_uses_the_same_ink_as_the_result(phone):
    game = started(castlecombo)
    castlecombo._end_game(game, [])
    page = phone(castlecombo, game)
    note = page.get_by_text("Tiebreak: leftover gold")
    expect(note).to_be_visible()
    result = page.locator("#ccBoard .table.lobby-note").first
    expect(note).to_have_css("color", result.evaluate("el => getComputedStyle(el).color"))


def test_picker_and_checkpoint(phone):
    game = started(tornado)
    game["picking_order"] = [1, 0]
    assert tornado.pick_boat(game, 1, 1, []) is None
    page = phone(tornado, game)
    expect(page.locator("#tsTurn")).to_contain_text("Your pick")
    expect(page.locator('[data-boat="0"]')).to_be_enabled()
    assert tornado.pick_boat(game, 0, 0, []) is None
    game.update(turn_order=[0, 1], current_index=0)
    game["players"][0].update(pos=tornado.course(game)["checkpoints"][0][0],
                              hand=[{"kind": k, "spaces": 1} for k in ("s", "c")])
    page.evaluate("tsRefresh()")
    page.locator('[data-i="0"]').tap()
    expect(page.locator("#tsPlay")).to_be_disabled()
    expect(page.locator("#tsHand")).to_contain_text("Include a curve")
    page.locator("#tsWait").tap(trial=True, timeout=2000)
    page.locator("#tsDiscard").tap(trial=True, timeout=2000)
    page.locator('[data-i="1"]').tap()
    expect(page.locator("#tsPlay")).to_be_enabled()


def test_artichokes_descriptions_use_the_printed_card_bands(phone):
    game = started(artichokes)
    game["current_index"] = 0
    game["garden_row"][0]["v"] = "carrot"
    game["garden_row"][1]["v"] = "beet"
    game["players"][0]["hand"][0]["v"] = "beet"
    game["players"][0]["hand"][1]["v"] = "peas"
    page = phone(artichokes, game)
    for index, ink in enumerate(("rgb(0, 0, 0)", "rgb(255, 255, 255)")):
        desc = page.locator("[data-at-h] .atdesc").nth(index)
        expect(desc).to_have_css("background-color", "rgba(0, 0, 0, 0)")
        expect(desc).to_have_css("color", ink)
        expect(desc).to_have_css("bottom", "0px")
        expect(desc).to_have_css("height", "42px")
    for veg in ("beet", "peas"):
        text = page.locator(f'.athandcard[data-at-v="{veg}"] .atdesc span').first
        expect(text).to_be_visible()
        assert text.evaluate("""el => el.scrollHeight <= el.clientHeight &&
            el.clientHeight <= el.parentElement.clientHeight""")


def test_harvest_then_switch_selection(phone):
    game = started(artichokes)
    game["current_index"] = 0
    game["garden_row"][0]["v"] = "potato"
    game["players"][0]["hand"][0]["v"] = "broccoli"
    page = phone(artichokes, game)
    expect(page.locator("[data-at-h]")).to_have_count(5)
    expect(page.locator("#atSkip")).to_have_count(0)
    page.locator("[data-at-h]").first.tap()
    expect(page.locator("#atPlay")).to_be_disabled()
    page.locator("[data-at-p]").first.tap()
    page.locator("[data-at-p]").last.tap()
    expect(page.locator(".athandcard.atsel")).to_have_count(1)
    expect(page.locator("#atPlay")).to_have_text("Play Potato")


def test_ring_holder_decides_after_another_player_finishes_trick(phone):
    game = started(fellowship)
    game.update(phase="playing", current=1, ring_holder=0,
                pending={"actor": 0, "kind": "ring_choice"},
                trick={"leader": 0, "suit": "Ring", "size": 2, "plays": [
                    {"player": 0, "card": "R1"}, {"player": 1, "card": "R2"}]})
    page = phone(fellowship, game)
    expect(page.locator("#ftrTurn")).to_contain_text("Claim this trick")
    expect(page.locator("#turnBanner")).to_contain_text("YOUR TURN")
    expect(page.locator("#ftrActions button")).to_have_count(0)
    page.locator("#ftrRingYes").tap(trial=True, timeout=2000)
    page.locator("#ftrRingNo").tap(trial=True, timeout=2000)
    expect(page.locator(".ftr-seats .current")).to_have_attribute("data-ftr-seat", "0")


def test_draft_quantity_and_floor_spill(phone):
    game = started(azul)
    game["factories"][0] = ["blue", "blue", "red", "black"]
    page = phone(azul, game)
    factory = page.locator('.azfac[data-az-index="0"]:not(.azcenter)')
    factory.tap()
    blue = page.locator('#azOpts [data-az-color="blue"]')
    expect(blue).to_contain_text("2 blue")
    page.locator("[data-az-clear]").tap()
    expect(blue).to_have_count(0)
    factory.tap()
    blue.tap()
    line = page.locator('[data-az-row="0"]')
    expect(line).to_contain_text("1 to floor")
    line.tap()
    expect(line).to_have_count(0)
    assert game["players"][0]["floor"] == ["blue"]


def test_marker_takes_last_floor_slot_before_overflow(phone):
    game = started(azul)
    game["players"][0]["floor"] = ["red"] * 6
    game["center"] = ["blue", "blue"]
    page = phone(azul, game)
    page.locator(".azfac.azcenter").tap()
    page.locator('#azOpts [data-az-color="blue"]').tap()
    line = page.locator('[data-az-row="0"]')
    expect(line).to_contain_text("1 to lid")
    line.tap()
    expect(line).to_have_count(0)
    assert game["lid"] == ["blue"]
