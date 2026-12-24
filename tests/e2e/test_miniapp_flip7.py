"""Flip 7 mobile controls against the local bot, with no Telegram traffic."""

import shutil

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

from check_guide_overlays import BOT, T, init_script, wire
import game as G


def test_flip7_phone_turn(tmp_path, monkeypatch):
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
            start = page.locator("#syncStart")
            expect(start).to_be_visible()
            expect(start).to_be_disabled()
            game["players"].append(G.new_player(45, "Matteo"))
            page.evaluate("refreshBoard()")
            expect(start).to_be_enabled()
            start.tap()
            expect(page.locator("#turnBanner")).to_have_text("YOUR TURN")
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
            assert not errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
