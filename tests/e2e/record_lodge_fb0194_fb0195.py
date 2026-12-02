"""Record videos for the Lodge batch: FB-0194 (lobby shows the How to
play button) and FB-0195 (the Mini App now renders the board instead
of staying blank).

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 tests/e2e/record_lodge_fb0194_fb0195.py
Output: ~/workspace/feedback-bot/feedback/FB-0194.mp4 and FB-0195.mp4
(h264, Telegram-ready).

Reuses the e2e test's server + signing helpers; drives real Chromium
with video recording on, then converts the .webm files with ffmpeg.
"""

import json
import os
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", ".."))
import test_miniapp_lodge as T  # noqa: E402  (sets env, imports bot)

import bot as BOT  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recordings")
os.makedirs(REC, exist_ok=True)
FEEDBACK = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "..", "..", "..", "feedback-bot", "feedback")


def _open(p, base, user_id, name, chat_id, record_dir):
    """A stubbed Telegram WebApp page for one user, on the Lodge view,
    with video recording on."""
    browser = p.chromium.launch(
        executable_path=str(T.CHROME), args=["--no-sandbox"])
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844},
        device_scale_factor=1,
        record_video_dir=record_dir,
        record_video_size={"width": 390, "height": 844})
    page = ctx.new_page()
    init_data = T.sign_init_data(user_id, name, f"lodge{chat_id}")
    page.route("**/telegram-web-app.js", lambda r: r.fulfill(
        status=200, content_type="text/javascript", body=""))
    page.route("**/favicon.ico", lambda r: r.fulfill(
        status=200, content_type="image/png", body=b""))
    page.add_init_script(
        "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
        "ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
        % (json.dumps(init_data),
           json.dumps({"user": {"id": user_id, "first_name": name},
                       "start_param": f"lodge{chat_id}",
                       "chat_instance": ""})))
    page.goto(f"{base}/flip7.html?app=lodge{chat_id}")
    return browser, ctx, page


def _to_mp4(webm, out_name):
    mp4 = os.path.join(FEEDBACK, out_name)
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


def main():
    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    # Started game (FB-0195): Ada vs NPC, already playing.
    g = BOT.LG.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    assert BOT.add_npc("lodge", g) is None
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        _, err = BOT.lodge_api_move(
            {"lodge": {str(T.CHAT_ID): g}}, T.CHAT_ID, T.USER_ID,
            {"action": "start"})
    assert err is None
    assert g["phase"] == "playing"
    # Open lobby in another chat (FB-0194: How to play button).
    lobby = BOT.LG.new_game(T.LOBBY_CHAT_ID, T.USER_ID, T.USER_NAME)
    state = {"lodge": {str(T.CHAT_ID): g,
                       str(T.LOBBY_CHAT_ID): lobby},
             "games": {}}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with sync_playwright() as p:
            # FB-0194: the lobby shows the How to play button.
            browser, ctx, page = _open(p, base, T.USER_ID, T.USER_NAME,
                                       T.LOBBY_CHAT_ID, REC)
            page.wait_for_function(
                "() => document.getElementById('ldTurn').innerText"
                ".length > 0", timeout=10000)
            assert "lobby" in page.locator("#ldTurn").inner_text().lower()
            assert page.locator("#ldHowTo").is_visible()
            page.wait_for_timeout(3500)  # hold on the lobby + button
            webm194 = page.video.path()
            ctx.close()
            browser.close()
            _to_mp4(webm194, "FB-0194.mp4")

            # FB-0195: the started game renders its board (was blank
            # before the fix) and a real move works.
            browser, ctx, page = _open(p, base, T.USER_ID, T.USER_NAME,
                                       T.CHAT_ID, REC)
            page.wait_for_function(
                "() => document.getElementById('ldTurn').innerText"
                ".length > 0", timeout=10000)
            assert "Round 1" in page.locator("#ldTurn").inner_text()
            assert page.locator("#ldDisplay .ldrow").count() > 0
            page.wait_for_timeout(1500)  # let the board settle on camera
            try:
                page.locator("#ldActions button").first.click(timeout=5000)
                page.wait_for_timeout(2500)  # move lands, NPC replies
            except Exception as e:  # board render is the proof; move is a bonus
                print(f"move click failed (non-fatal): {e}")
            page.mouse.wheel(0, 400)
            page.wait_for_timeout(1500)
            webm195 = page.video.path()
            ctx.close()
            browser.close()
            _to_mp4(webm195, "FB-0195.mp4")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
