"""Record a video of the Artichokes Mini App board (FB-0184): Albert
could not see the game board at all — Altay's JS globals clobbered
Artichokes'. The video shows the board loading and a harvest tap working.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 tests/e2e/record_artichokes.py
Output: tests/e2e/recordings/artichokes-board.mp4 (h264, Telegram-ready).

Reuses the e2e test's server + signing helpers; drives real Chromium
with video recording on, then converts the .webm with ffmpeg.
"""

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", ".."))
import test_miniapp_artichokes as T  # noqa: E402  (sets env, imports bot/artichokes)

import bot as BOT  # noqa: E402
import artichokes as AT  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recordings")
os.makedirs(REC, exist_ok=True)


def main():
    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    g = AT.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    assert BOT.add_npc("artichokes", g) is None
    assert AT.start_game(g, []) is None
    g["current_index"] = 0  # Ada harvests first on camera
    state = {"artichokes": {str(T.CHAT_ID): g}, "games": {}}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    init_data = T.sign_init_data(T.USER_ID, T.USER_NAME,
                                 f"artichokes{T.CHAT_ID}")
    webm = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=str(T.CHROME), args=["--no-sandbox"])
            ctx = browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=1,
                record_video_dir=REC,
                record_video_size={"width": 390, "height": 844})
            page = ctx.new_page()
            page.route("**/telegram-web-app.js", lambda r: r.fulfill(
                status=200, content_type="text/javascript", body=""))
            page.route("**/favicon.ico", lambda r: r.fulfill(
                status=200, content_type="image/png", body=b""))
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
                % (json.dumps(init_data),
                   json.dumps({"user": {"id": T.USER_ID,
                                        "first_name": T.USER_NAME},
                               "start_param": f"artichokes{T.CHAT_ID}",
                               "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app=artichokes{T.CHAT_ID}")
            page.wait_for_selector(".atcard", timeout=10000)
            page.wait_for_timeout(1500)  # let the board settle on camera
            # Tap the first garden-row card: harvest it, the card flies
            # to the player and the hand grows.
            hand_before = page.locator(".athandcard").count()
            page.locator(".atrowcard").first.click()
            page.wait_for_function(
                f"document.querySelectorAll('.athandcard').length > {hand_before}",
                timeout=10000)
            page.wait_for_timeout(2500)  # hold on the board after harvest
            webm = page.video.path()
            ctx.close()
            browser.close()
    finally:
        srv.shutdown()
    mp4 = os.path.join(REC, "artichokes-board.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration,size", "-of", "json", mp4],
        capture_output=True, text=True, check=True)
    info = json.loads(probe.stdout)["format"]
    print(f"mp4: {mp4}\n"
          f"duration: {float(info['duration']):.1f}s  "
          f"size: {int(info['size']) / 1e6:.1f} MB")
    return mp4


if __name__ == "__main__":
    main()
