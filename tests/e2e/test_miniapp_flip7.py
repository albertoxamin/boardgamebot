"""Flip 7 mobile controls against the local bot, with no Telegram traffic."""

import copy
import shutil

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

from check_guide_overlays import BOT, T, init_script, wire
import game as G


@pytest.fixture
def phone(tmp_path, monkeypatch):
    chrome = str(T.CHROME) if T.CHROME.exists() else shutil.which("google-chrome")
    if not chrome:
        pytest.skip("no local Chromium or Chrome")
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    for name in ("api", "edit", "send", "send_board", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **k: {"ok": True, "result": {"message_id": 1}})

    deck = [{"kind": "number", "value": n} for n in [8, 4, 7]]
    game = G.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME, deck=deck)
    server = BOT.start_web_server({"games": {str(T.CHAT_ID): game}})
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 320, "height": 568},
                                    is_mobile=True, has_touch=True)
            errors, moves = [], []
            wire(page, errors, errors)
            page.add_init_script(init_script(str(T.CHAT_ID)))
            page.on("request", lambda r: moves.append(r.post_data_json["action"])
                    if r.url.endswith("/api/move") else None)
            page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html")
            yield page, game, moves
            assert not errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


def start_game(page, game):
    start = page.locator("#syncStart")
    expect(start).to_be_visible()
    expect(start).to_be_disabled()
    game["players"].append(G.new_player(45, "Matteo"))
    page.evaluate("refreshBoard()")
    expect(start).to_be_enabled()
    start.tap()
    expect(page.locator("#turnBanner")).to_have_text("YOUR TURN")


def test_flip7_phone_turn(phone):
    page, game, moves = phone
    start_game(page, game)
    stay = page.locator("#syncStay")
    expect(stay).to_have_text("Stay · +7")
    expect(stay).to_be_in_viewport(ratio=1)
    expect(page.locator("#syncHit")).to_be_in_viewport(ratio=1)
    assert page.evaluate("document.body.scrollWidth <= innerWidth")

    # Deliver both clicks before the first response can arrive.
    stay.evaluate("button => {button.click(); button.click()}")
    expect(page.locator("#turnBanner")).to_have_text("Waiting on Matteo")
    expect(stay).to_be_hidden()
    expect(page.locator("#syncHit")).to_be_hidden()
    assert moves == ["start", "stay"]


def test_flip_table_from_guide(phone):
    page, game, moves = phone
    start_game(page, game)
    before = copy.deepcopy(game)
    trigger = page.locator("#guideOverlay #flipTable")
    expect(trigger).to_be_hidden()
    page.locator("#guideBtn").tap()
    expect(trigger).to_be_in_viewport(ratio=1)
    trigger.tap()
    scene = page.locator("#flipScene")
    expect(scene).to_be_visible()
    expect(page.locator("#guideOverlay")).to_be_hidden()
    expect(page.locator("#flipTitle")).to_contain_text(T.USER_NAME)
    table = page.locator("#flipStage .table-model")
    assert table.evaluate("el => el.getAnimations()[0].effect.getTiming().duration") == 10000
    page.evaluate("refreshBoard()")
    expect(table).to_have_count(1)
    expect(scene).to_be_hidden(timeout=11500)
    expect(table).to_have_count(0)
    assert game == before
    assert moves == ["start"]
    page.locator("#syncStay").tap()
    expect(page.locator("#turnBanner")).to_have_text("Waiting on Matteo")


def test_cancelled_table_loses_flip_action(phone):
    page, game, _ = phone
    start_game(page, game)
    page.locator("#guideBtn").tap()
    trigger = page.locator("#flipTable")
    expect(trigger).to_be_visible()
    page.route("**/api/game?*", lambda route: route.fulfill(json={"ok": False, "game": None}))
    page.evaluate("refreshBoard()")
    expect(trigger).to_be_hidden(timeout=1000)


def test_skip_reduced_motion_flip_stays_dismissed(phone):
    page, game, moves = phone
    page.emulate_media(reduced_motion="reduce")
    start_game(page, game)
    page.locator("#guideBtn").tap()
    page.locator("#flipTable").tap()
    table = page.locator("#flipStage .table-model")
    expect(table).to_have_count(1)
    assert table.evaluate("el => !el.getAnimations().length")
    page.locator("#flipBack").tap()
    page.evaluate("refreshBoard()")
    expect(page.locator("#flipScene")).to_be_hidden()
    expect(table).to_have_count(0)
    assert moves == ["start"]
