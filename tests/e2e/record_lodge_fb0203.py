"""Record a video for FB-0203: Lodge tap-to-build replaces the ~20-button
build wall — tap a display room, its legal slots light up as ghosts in
your lodge, tap a ghost to build.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 tests/e2e/record_lodge_fb0203.py
Output: ~/workspace/feedback-bot/feedback/FB-0203.mp4 (h264, Telegram-ready).

Reuses the e2e test's server + signing helpers; drives real Chromium
with video recording on, then converts the .webm file with ffmpeg.
Tall viewport (1280x900) so the display, the lodge with its ghosts,
the hint and the actions all fit in one frame.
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
    browser = p.chromium.launch(
        executable_path=str(T.CHROME), args=["--no-sandbox"])
    ctx = browser.new_context(
        viewport={"width": 1280, "height": 900},
        device_scale_factor=1,
        record_video_dir=record_dir,
        record_video_size={"width": 1280, "height": 900})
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
    g = BOT.LG.new_game(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    assert BOT.add_npc("lodge", g) is None
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        _, err = BOT.lodge_api_move(
            {"lodge": {str(T.CHAT_ID): g}}, T.CHAT_ID, T.USER_ID,
            {"action": "start"})
    assert err is None
    assert g["phase"] == "playing"
    state = {"lodge": {str(T.CHAT_ID): g}, "games": {}}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with sync_playwright() as p:
            browser, ctx, page = _open(p, base, T.USER_ID, T.USER_NAME,
                                       T.CHAT_ID, REC)
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldtilewrap.ldtap')"
                ".length > 0", timeout=10000)
            # Freeze the 3 s refresh so a re-render does not drop the
            # selection mid-shot (recording only).
            page.evaluate("clearInterval(LDG.timer)")
            page.wait_for_timeout(1500)  # board + hint on camera
            # Tap a display room: it highlights, its legal slots in
            # Ada's lodge light up as ghosts.
            tile = page.locator("#ldDisplay .ldtilewrap.ldtap").first
            tile.hover()
            page.wait_for_timeout(1200)
            tile.click()
            page.wait_for_function(
                "() => document.querySelectorAll('.ldghost').length > 0",
                timeout=5000)
            page.wait_for_timeout(2500)
            # Tap a ghost: the room is built in the lodge.
            page.locator(".ldghost").first.click()
            page.wait_for_function(
                "() => document.querySelector('#ldActions').innerText"
                ".includes('End turn')", timeout=10000)
            page.wait_for_timeout(2000)
            # If a guest fits after the build, show tap-to-place too
            # (depends on the random setup — skipped when none fits).
            tappable = page.locator(".ldguest.ldtap").count()
            if tappable:
                page.locator(".ldguest.ldtap").first.click()
                try:
                    page.wait_for_function(
                        "() => document.querySelectorAll('.ldghost')"
                        ".length > 0", timeout=5000)
                    page.wait_for_timeout(2000)
                    page.locator(".ldghost").first.click()
                    page.wait_for_timeout(1500)
                except Exception:
                    pass
            webm = page.video.path()
            ctx.close()
            browser.close()
            _to_mp4(webm, "FB-0203.mp4")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
