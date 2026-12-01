"""Real end-to-end Mini App test for Abandon All Artichokes (FB-0184):
Albert ran /artichokes and said "I can't see the game board".

Serve the bot's own HTTP server locally (ephemeral port), drive the real
flip7.html + artichokes.js in Chromium with Playwright, and assert the
garden row, hand and player seats render against the real API.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 -m pytest tests/e2e/test_miniapp_artichokes.py -q

Requires Playwright + the Chromium build; skips itself when missing.
No real Telegram traffic: dummy token, temp state file, outbound Telegram
calls stubbed in-process.
"""

import hashlib
import hmac
import json
import os
import tempfile
import time
import urllib.parse
from pathlib import Path

import pytest

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "e2e-test-token-only")
_TMPDIR = tempfile.mkdtemp(prefix="artichokes-e2e-")
os.environ["FLIP7_STATE"] = os.path.join(_TMPDIR, "state.json")
os.environ["FLIP7_WEB_PORT"] = "0"

import bot as BOT  # noqa: E402
import artichokes as AT  # noqa: E402

playwright = pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CHAT_ID = 7
USER_ID = 42
USER_NAME = "Ada"
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHROME = Path.home() / ".cache/ms-playwright/chromium-1255/chrome-linux/chrome"
SHOTS = Path(__file__).resolve().parent / "screenshots"


def sign_init_data(user_id, name, start_param):
    pairs = {
        "auth_date": str(int(time.time())),
        "start_param": start_param,
        "user": json.dumps({"id": user_id, "first_name": name},
                           separators=(",", ":")),
    }
    msg = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(key, msg.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(pairs)


@pytest.fixture(scope="module")
def server():
    """The real bot HTTP server, seeded with a started 2-player
    Artichokes game (Ada vs NPC), Telegram calls stubbed out."""
    send_calls = []
    patches = []
    for name, ret in (("send_board",
                       {"ok": True, "result": {"message_id": 123}}),
                      ("send", {"ok": True}),
                      ("edit", {"ok": True}), ("api", {"ok": True}),
                      ("answer_cb", None)):
        def _stub(*a, _ret=ret, **k):
            send_calls.append(a)
            return _ret
        patches.append((name, _stub))
    saved = {}
    for name, stub in patches:
        saved[name] = getattr(BOT, name)
        setattr(BOT, name, stub)
    g = AT.new_game(CHAT_ID, USER_ID, USER_NAME)
    assert BOT.add_npc("artichokes", g) is None
    ev = []
    assert AT.start_game(g, ev) is None
    assert g["phase"] in ("harvest", "play")
    state = {"artichokes": {str(CHAT_ID): g}, "games": {}}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        yield {"state": state, "game": g, "send_calls": send_calls,
               "base": base}
    finally:
        srv.shutdown()
        for name, orig in saved.items():
            setattr(BOT, name, orig)


def test_artichokes_miniapp_board_visible(server):
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    init_data = sign_init_data(USER_ID, USER_NAME, f"artichokes{CHAT_ID}")
    g = server["game"]
    errors, bad_responses = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=str(CHROME), args=["--no-sandbox"])
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844},
                                    device_scale_factor=2)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("requestfailed", lambda r: errors.append(
                f"requestfailed: {r.url} ({r.failure})"))
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" else None)
            page.on("response", lambda r: bad_responses.append(r.url)
                    if r.status >= 400 and "127.0.0.1" in r.url else None)
            page.route("**/telegram-web-app.js", lambda route: route.fulfill(
                status=200, content_type="text/javascript", body=""))
            page.route("**/favicon.ico", lambda route: route.fulfill(
                status=200, content_type="image/png",
                body=bytes.fromhex(
                    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000a49444154789c6360000000020001e221bc330000"
                    "000049454e44ae426082")))
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
                % (json.dumps(init_data),
                   json.dumps({"user": {"id": USER_ID, "first_name": USER_NAME},
                               "start_param": f"artichokes{CHAT_ID}",
                               "chat_instance": ""})))
            page.goto(f"{server['base']}/flip7.html?app=artichokes{CHAT_ID}")
            page.wait_for_selector(".atcard", timeout=10000)
            # Garden row cards + hand cards must actually render.
            assert page.locator(".atrowcard").count() == len(g["garden_row"])
            assert page.locator(".athandcard").count() == len(
                g["players"][0]["hand"])
            assert "Garden Row" in page.locator("#atBoard").inner_text()
            assert "Your hand" in page.locator("#atHand").inner_text()
            assert page.locator(".atseat").count() == 2
            # Cards must have real size on screen (the FB-0175 bug made
            # them 62x87 slivers); and the art image must have loaded.
            box = page.locator(".atcard").first.bounding_box()
            assert box and box["width"] >= 100 and box["height"] >= 150, \
                f"card box too small: {box}"
            assert page.locator(".atart").first.evaluate(
                "el => el.complete && el.naturalWidth > 0")
            SHOTS.mkdir(exist_ok=True)
            page.screenshot(path=str(SHOTS / "artichokes-board.png"),
                            full_page=True)
            page.goto("about:blank")
        finally:
            browser.close()
    assert not errors, f"page errors: {errors}"
    assert not bad_responses, f"failed responses: {bad_responses}"
