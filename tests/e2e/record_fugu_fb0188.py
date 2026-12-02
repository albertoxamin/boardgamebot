"""Record a video of the FB-0188 Fugu fix: while a centre card is
selected, the slots where it cannot go show grayed out at 0.8 alpha
next to the green legal ones.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 tests/e2e/record_fugu_fb0188.py
Output: ~/workspace/feedback-bot/feedback/FB-0188.mp4 (h264, Telegram-ready).

Reuses the e2e test's server + signing helpers; drives real Chromium
with video recording on, then converts the .webm with ffmpeg.
"""

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", ".."))
import test_miniapp_fugu as T  # noqa: E402  (sets env, imports bot/fugu)

import bot as BOT  # noqa: E402
import fugu as FG  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recordings")
os.makedirs(REC, exist_ok=True)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "..", "..", "..", "feedback-bot", "feedback", "FB-0188.mp4")


def main():
    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    g = FG.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    assert BOT.add_npc("fugu", g) is None
    assert FG.start_game(g, []) is None
    state = {"fugu": {str(T.CHAT_ID): g}, "games": {}}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    init_data = T.sign_init_data(T.USER_ID, T.USER_NAME, f"fugu{T.CHAT_ID}")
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
                               "start_param": f"fugu{T.CHAT_ID}",
                               "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app=fugu{T.CHAT_ID}")
            page.wait_for_selector(".fgslot", timeout=10000)
            page.wait_for_timeout(1200)  # let the board settle on camera
            # Move 1: place a card first — with an empty row every slot
            # fits, so the grayed-out slots only appear once a card is
            # face-up and constrains the ascending order.
            legal = FG.legal_number_slots(g, T.USER_ID)
            ci = max(legal, key=lambda c: len(legal[c]))
            page.locator(f'.fgcentrewrap[data-ci="{ci}"]').click()
            page.wait_for_selector(".fglegal", timeout=5000)
            page.wait_for_timeout(1000)
            slot = legal[ci][len(legal[ci]) // 2]
            page.locator(
                f'.fgrow[data-pi="0"] .fgslot[data-si="{slot}"]').click()
            page.wait_for_selector(
                f'.fgcentrewrap[data-ci="{ci}"] .fgreveal', timeout=10000)
            page.wait_for_timeout(1800)
            # FB-0188: wait for my turn to come back, then select a card
            # with few legal slots — hold on the board so the camera sees
            # the green legal slots next to the grayed-out ones.
            page.wait_for_function(
                "() => document.getElementById('fgTurn').innerText"
                ".includes('your move')", timeout=15000)
            legal = FG.legal_number_slots(g, T.USER_ID)
            ci = min(legal, key=lambda c: len(legal[c]))
            assert 0 < len(legal[ci]) < 17, legal
            page.locator(f'.fgcentrewrap[data-ci="{ci}"]').click()
            page.wait_for_selector(".fglegal", timeout=5000)
            page.wait_for_timeout(3000)  # hold: green vs grayed-out
            slot = legal[ci][len(legal[ci]) // 2]
            page.locator(
                f'.fgrow[data-pi="0"] .fgslot[data-si="{slot}"]').click()
            page.wait_for_selector(
                f'.fgcentrewrap[data-ci="{ci}"] .fgreveal', timeout=10000)
            page.wait_for_timeout(2000)  # hold on the final board
            webm = page.video.path()
            ctx.close()
            browser.close()
    finally:
        srv.shutdown()
    mp4 = os.path.abspath(OUT)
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
