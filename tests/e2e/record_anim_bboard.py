"""Record proof video: animation rollout batch B-BOARD (Azul).

Real Mini App vs 2 NPCs, deterministic factories: Ada drafts red
(factory -> picked row flight, leftovers -> centre), places on
pattern line 2 (picked -> pattern flight), then the NPC turns
replay with the same flights frame by frame.  Asserts .fxflight
elements actually appear for the own move and during the replay,
and that the page has no errors.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages:. \
     python3 tests/e2e/record_anim_bboard.py
Output: recordings/anim-bboard-azul.mp4 (+ mid-flight .png);
ANIM_BBOARD_REC overrides the output directory.
"""
import json
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", ".."))
import test_miniapp_fugu as T  # noqa: E402

import bot as BOT  # noqa: E402
import azul as AZ  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.environ.get("ANIM_BBOARD_REC") or os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
MP4 = os.path.join(REC, "anim-bboard-azul.mp4")
SHOT = os.path.join(REC, "anim-bboard-azul-midflight.png")
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;'
  +'background:#134e4a;color:#fff;padding:10px 12px;'
  +'font:600 16px sans-serif;text-align:center;'
  +'box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text)
    page.wait_for_timeout(wait)


def flights(page):
    return page.evaluate(
        "() => document.querySelectorAll('.fxflight').length")


def catch_flight(page, shot=None):
    """Poll for flyers; optionally screenshot mid-flight."""
    best = 0
    for _ in range(24):
        n = flights(page)
        if n > best:
            best = n
            if shot:
                page.wait_for_timeout(180)  # let clones get airborne
                page.screenshot(path=shot)
                shot = None
        if best and not n:
            break
        page.wait_for_timeout(50)
    return best


def main():
    BOT.WEB_URL = "https://example.test/flip7.html"
    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    BOT._send_game_board = lambda *a, **k: {"ok": True}

    random.seed(4)
    g = AZ.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    assert BOT.add_npc("azul", g) is None
    assert BOT.add_npc("azul", g) is None
    assert AZ.start_game(g, []) is None
    g["current"] = 0
    g["factories"] = [
        ["red", "red", "blue", "yellow"],
        ["blue", "blue", "blue", "black"],
        ["yellow", "yellow", "white", "white"],
        ["black", "black", "red", "white"],
        ["white", "blue", "yellow", "red"],
        ["red", "black", "black", "yellow"],
        ["blue", "white", "white", "red"],
    ]
    g["center"] = []
    state = {"azul": {str(T.CHAT_ID): g}, "games": {}}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    errors = []
    seen = {}
    try:
        with sync_playwright() as p:
            chrome = str(T.CHROME)
            if not os.path.exists(chrome):
                chrome = chrome.replace("chrome-linux/", "chrome-linux64/")
            browser = p.chromium.launch(
                executable_path=chrome, args=["--no-sandbox"])
            ctx = browser.new_context(
                viewport={"width": 430, "height": 900},
                record_video_dir=REC,
                record_video_size={"width": 430, "height": 900})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error"
                    and not m.text.startswith("Failed to load resource")
                    else None)
            page.route("**/telegram-web-app.js", lambda r: r.fulfill(
                status=200, content_type="text/javascript", body=""))
            page.route("**/favicon.ico", lambda r: r.fulfill(
                status=200, content_type="image/png", body=b""))
            start = f"azul{T.CHAT_ID}"
            init_data = T.sign_init_data(T.USER_ID, T.USER_NAME, start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},"
                "close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": T.USER_NAME},
                                "start_param": start,
                                "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("[data-az-src='factory']",
                                   timeout=10000)
            caption(page, "🔷 Azul — tessere: fabbrica → mano → plancia")
            # Own draft: tap factory 1, then the red tiles.
            page.evaluate(
                "document.querySelector("
                "\"[data-az-src='factory'][data-az-index='0']\").click()")
            page.wait_for_selector(".aztilepick", timeout=10000)
            page.wait_for_timeout(600)
            caption(page, "✈️ Prendo le rosse: volano nella mia mano", 500)
            page.evaluate(
                "document.querySelector("
                "\".aztilepick[data-az-color='red']\").click()")
            seen["take"] = catch_flight(page, SHOT)
            page.wait_for_timeout(500)
            # Own placement on pattern line 2; NPC replay follows.
            caption(page, "✈️ Le piazzo sulla linea 2", 500)
            page.evaluate(
                "(() => { const z = document.querySelector("
                "'[data-az-row=\"1\"]'); if (z) z.click(); })()")
            seen["place"] = catch_flight(page)
            caption(page, "🤖 Replay NPC: anche le loro tessere volano",
                    400)
            best = 0
            for _ in range(60):
                best = max(best, flights(page))
                title = page.evaluate(
                    "() => document.querySelector('h1').innerText")
                if "Your turn" in title and best:
                    break
                page.wait_for_timeout(250)
            seen["replay"] = best
            caption(page, "✅ Transizione fabbrica → plancia", 1400)
            webm = page.video.path()
            ctx.close()
            browser.close()
    finally:
        srv.shutdown()
    print("max flyers:", seen, "errors:", errors)
    assert not errors, errors
    assert seen["take"] > 0, "no flight on own draft"
    assert seen["place"] > 0, "no flight on own placement"
    assert seen["replay"] > 0, "no flight during NPC replay"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", MP4],
                   check=True)
    print("wrote", MP4, "and", SHOT)


if __name__ == "__main__":
    main()
