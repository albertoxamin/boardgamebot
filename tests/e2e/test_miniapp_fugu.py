"""Real end-to-end Mini App test: serve the bot's own HTTP server locally
(on an ephemeral port), drive the real flip7.html + fugu.js in Chromium
with Playwright, and assert the tap-to-swap flow works against the real API.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 -m pytest tests/e2e/ -q

Requires Playwright + the Chromium build (python3 -m playwright install
chromium); the test skips itself when either is missing, so the suite stays
green on machines without a browser.

No real Telegram traffic: the bot token is a dummy (the HMAC check in
verify_init_data is self-consistent, so a signed test init_data passes the
real validation path), the state file is a temp file, and every outbound
Telegram call (send_board / send / edit / api) is stubbed in-process.
"""

import hashlib
import hmac
import json
import os
import shutil
import tempfile
import time
import urllib.parse
from pathlib import Path

import pytest

# Env must be set BEFORE importing bot (TOKEN / STATE_FILE / WEB_PORT are
# read at import time).
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "e2e-test-token-only")
_TMPDIR = tempfile.mkdtemp(prefix="fugu-e2e-")
os.environ["FLIP7_STATE"] = os.path.join(_TMPDIR, "state.json")
# Port 0: the OS picks a free ephemeral port, so two runs (or a run next
# to the live bot) can never collide with EADDRINUSE.
os.environ["FLIP7_WEB_PORT"] = "0"

import bot as BOT  # noqa: E402
import fugu as FG  # noqa: E402

playwright = pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CHAT_ID = 7
USER_ID = 42
USER_NAME = "Ada"
TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHROME = Path.home() / ".cache/ms-playwright/chromium-1255/chrome-linux/chrome"
if not CHROME.exists() and shutil.which("google-chrome"):
    CHROME = Path(shutil.which("google-chrome"))
SHOTS = Path(__file__).resolve().parent / "screenshots"


def sign_init_data(user_id, name, start_param):
    """Telegram WebApp initData, signed the way verify_init_data checks it."""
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
    """The real bot HTTP server, seeded with a started 2-player Fugu game
    (Ada vs NPC), Telegram calls stubbed out."""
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
    g = FG.new_game(CHAT_ID, USER_ID, USER_NAME)
    assert BOT.add_npc("fugu", g) is None
    ev = []
    assert FG.start_game(g, ev) is None
    assert g["phase"] == "play" and g["current"] == 0
    state = {"fugu": {str(CHAT_ID): g}, "games": {}}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        yield {"state": state, "game": g, "send_calls": send_calls,
               "base": base}
    finally:
        srv.shutdown()
        for name, orig in saved.items():
            setattr(BOT, name, orig)


def test_fugu_miniapp_swap(server):
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    init_data = sign_init_data(USER_ID, USER_NAME, f"fugu{CHAT_ID}")
    g = server["game"]
    centre_before = list(g["center"])
    legal = FG.legal_number_slots(g, USER_ID)
    ci = max(legal, key=lambda c: len(legal[c]))
    assert legal[ci], "no legal slot for any centre card at game start"
    slot = legal[ci][len(legal[ci]) // 2]
    placed = centre_before[ci]
    send_before = len(server["send_calls"])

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
            # The real telegram-web-app.js is unreachable from this VM and
            # would only overwrite our stub; block it. Same for favicon.
            # Fulfill (not abort: an abort logs a console error) with an
            # empty script so our Telegram stub is never overwritten.
            page.route("**/telegram-web-app.js", lambda route: route.fulfill(
                status=200, content_type="text/javascript", body=""))
            page.route("**/favicon.ico", lambda route: route.fulfill(
                status=200, content_type="image/png",
                body=bytes.fromhex(
                    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000a49444154789c6360000000020001e221bc330000"
                    "000049454e44ae426082")))
            # leaves.js shadows flip7.js's tgInit with one that reads the
            # user id from initDataUnsafe, so the stub must provide it.
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
                % (json.dumps(init_data),
                   json.dumps({"user": {"id": USER_ID, "first_name": USER_NAME},
                               "start_param": f"fugu{CHAT_ID}",
                               "chat_instance": ""})))
            page.goto(f"{server['base']}/flip7.html?app=fugu{CHAT_ID}")
            page.wait_for_selector(".fgslot", timeout=10000)
            assert page.locator(".fgslot").count() == 36
            assert "Fugu" in page.locator("h1").inner_text()
            assert "your move" in page.locator("#fgTurn").inner_text()
            # Tap the centre card: legal slots light up with ghosts.
            # FB-0188: with an empty row every slot fits, so nothing is
            # grayed out yet.
            assert page.locator(".fgillegal").count() == 0
            page.locator(f'.fgcentrewrap[data-ci="{ci}"]').click()
            page.wait_for_selector(".fglegal", timeout=5000)
            assert page.locator(".fglegal").count() == len(legal[ci])
            assert page.locator(".fgghost").count() == len(legal[ci])
            assert page.locator(".fgillegal").count() == 0
            SHOTS.mkdir(exist_ok=True)
            page.screenshot(path=str(SHOTS / "fugu-select.png"))
            # Tap a legal slot: the swap goes through the real API.
            # Optimistic update: the placed card pops in at once, and the
            # revealed centre card flips in once the server answers.
            page.locator(f'.fgrow[data-pi="0"] .fgslot[data-si="{slot}"]').click()
            page.wait_for_selector(
                f'.fgcentrewrap[data-ci="{ci}"] .fgreveal', timeout=10000)
            assert page.locator(
                f'.fgrow[data-pi="0"] .fgslot[data-si="{slot}"] .fgnumbadge'
                ).inner_text() == str(placed)
            assert page.locator(
                f'.fgrow[data-pi="0"] .fgslot[data-si="{slot}"] .fgjustmoved'
                ).count() == 1
            # FB-0188: once a card is face-up, the slots where the
            # selected card cannot go show grayed out at 0.8 alpha.
            # Wait for the NPC's autoplay and my turn to come back.
            page.wait_for_function(
                "() => document.getElementById('fgTurn').innerText"
                ".includes('your move')", timeout=15000)
            legal2 = FG.legal_number_slots(g, USER_ID)
            ci2 = min(legal2, key=lambda c: len(legal2[c]))
            assert 0 < len(legal2[ci2]) < 17, legal2
            down2 = 17  # one of my 18 slots is face-up now
            page.locator(f'.fgcentrewrap[data-ci="{ci2}"]').click()
            page.wait_for_selector(".fglegal", timeout=5000)
            assert page.locator(
                '.fgrow[data-pi="0"] .fglegal').count() == len(legal2[ci2])
            assert page.locator(
                '.fgrow[data-pi="0"] .fgillegal').count() == down2 - len(legal2[ci2])
            assert page.locator(
                '.fgrow[data-pi="0"] .fgillegal').first.evaluate(
                "el => getComputedStyle(el).opacity") == "0.8"
            # Tapping a grayed-out slot does nothing — the card stays
            # selected and the green slots stay lit.
            illegal2 = [i for i in range(18)
                        if not g["players"][0]["row"][i]["up"]
                        and i not in legal2[ci2]]
            page.locator(
                f'.fgrow[data-pi="0"] .fgslot[data-si="{illegal2[0]}"]').click()
            page.wait_for_timeout(300)
            assert page.locator(
                '.fgrow[data-pi="0"] .fglegal').count() == len(legal2[ci2])
            assert page.locator(
                '.fgrow[data-pi="0"] .fgillegal').count() == down2 - len(legal2[ci2])
            page.screenshot(path=str(SHOTS / "fugu-grayed.png"))
            page.screenshot(path=str(SHOTS / "fugu-after.png"))
            # Stop the 3s poll before closing, or an in-flight fetch can
            # surface as a spurious console error.
            page.goto("about:blank")
        finally:
            browser.close()

    # Server side: the swap landed, the centre revealed a new card, the
    # board re-rendered (Telegram call stubbed), and the NPC answered.
    row = g["players"][0]["row"][slot]
    assert row == {"up": True, "n": placed, "anchor": False}
    assert g["center"][ci] != placed
    assert len(server["send_calls"]) > send_before
    npc_row = g["players"][1]["row"]
    assert any(s["up"] for s in npc_row), "NPC did not play by itself"
    assert not errors, f"page errors: {errors}"
    assert not bad_responses, f"failed responses: {bad_responses}"
