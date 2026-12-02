"""Record a video of the Fugu lobby with the new "How to play" button
(FB-0185), for sharing on Telegram (vote: fixed or not).

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 tests/e2e/record_fugu_lobby.py
Output: tests/e2e/recordings/fugu-lobby-howto.mp4 (h264, Telegram-ready).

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
import test_miniapp_fugu as T  # noqa: E402  (sets env, imports bot/fugu)

import bot as BOT  # noqa: E402
import fugu as FG  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recordings")
os.makedirs(REC, exist_ok=True)


def main():
    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    g = FG.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    assert BOT.add_npc("fugu", g) is None  # lobby: 2/4, not started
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
            page.wait_for_selector("#fgHowTo:not(.hidden)", timeout=10000)
            page.wait_for_timeout(2000)  # hold on the lobby + button
            page.locator("#fgHowTo").click()  # openLink is stubbed: no-op
            page.wait_for_timeout(1500)
            webm = page.video.path()
            ctx.close()
            browser.close()
    finally:
        srv.shutdown()
    mp4 = os.path.join(REC, "fugu-lobby-howto.mp4")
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
