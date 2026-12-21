"""Record proof video FB-0327 Reforest.

Lobby (How to play + rulebook) -> ? guide overlay open/close ->
add NPC -> start (seed 7) -> tap a hand plant -> tap the 🌱 ghost
space -> pay by tapping hand cards -> Plant it -> NPC turn ticks
-> back to Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_reforest_fb0327.py
Output: recordings/reforest-fb0327.mp4 (+ .png screenshot)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

RF = BOT.RF
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#14532d;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-rf-act]')]"
        ".map(e=>e.getAttribute('data-rf-act'))")


def replaying(page):
    return page.evaluate(
        "() => { try { return !!RF_.replaying; } catch (e) { return false; } }")


def click_act(page, act, wait=600):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    page.locator(f"[data-rf-act='{act}']").first.click()
    page.wait_for_timeout(wait)


def wait_my_turn(page, g, timeout=90000):
    waited = 0
    while waited < timeout:
        cur = RF.current_player(g)
        if (g["phase"] == "play" and cur is not None
                and g["players"].index(cur) == 0
                and not replaying(page) and acts(page)):
            return True
        page.wait_for_timeout(400); waited += 400
    return False


def main():
    random.seed(7)
    chat = -1001234567327
    g = RF.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"reforest": {str(chat): g}, "games": {}}
    BOT.WEB_URL = "https://example.test/flip7.html"
    BOT.send_board = lambda *a, **k: {"ok": True, "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    errors = []; webm = None; flow = []
    try:
        with sync_playwright() as p:
            chrome = str(T.CHROME)
            if not os.path.exists(chrome):
                chrome = chrome.replace("chrome-linux/", "chrome-linux64/")
            browser = p.chromium.launch(executable_path=chrome,
                                        args=["--no-sandbox"])
            ctx = browser.new_context(
                viewport={"width": 960, "height": 1400},
                record_video_dir=REC,
                record_video_size={"width": 960, "height": 1400})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" else None)
            page.route("**/telegram-web-app.js", lambda r: r.fulfill(
                status=200, content_type="text/javascript", body=""))
            page.route("**/favicon.ico", lambda r: r.fulfill(
                status=200, content_type="image/png", body=b""))
            start = f"reforest{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#rfStart", timeout=10000)
            page.wait_for_timeout(400)
            for sel in ("#rfNpc", "#rfHowTo", "#rfRulebook", "#guideBtn"):
                assert page.locator(sel).first.is_visible(), sel
            caption(page, "🌳 FB-0327: Reforest! In lobby il video 🎥 "
                          "How to play e il regolamento 📖", wait=1100)
            flow.append("lobby")
            page.locator("#guideBtn").click()
            page.wait_for_timeout(1000)
            assert page.locator("#guideOverlay").is_visible()
            caption(page, "❓ La guida si apre col pulsante ? in alto",
                    wait=700)
            page.locator("#guideClose").click()
            page.wait_for_timeout(350)
            assert not page.locator("#guideOverlay").is_visible()
            flow.append("guide open/close")
            page.locator("#rfNpc").click(); page.wait_for_timeout(500)
            assert len(g["players"]) == 2
            caption(page, "🤖 Aggiungo un NPC e inizio: 3 round, "
                          "la foresta cresce nella mia regione 🌲",
                    wait=800)
            random.seed(7)
            page.locator("#rfStart").click(); page.wait_for_timeout(700)
            flow.append("npc added, started")
            assert wait_my_turn(page, g), f"no turn; step={g['step']}"
            caption(page, "🌱 A me: raccolgo piante oppure ne pianto "
                          "una — tocco una carta in mano", wait=1000)
            play = next(o["id"] for o in RF.pending_options(g)
                        if o["id"].startswith("play_"))
            click_act(page, play, wait=600)
            assert g["step"] == "place", g["step"]
            caption(page, "⛰️ Tocco lo spazio 🌱 dove cresce "
                          "(alto 1 · medio 2 · basso 3)", wait=800)
            space = next(o["id"] for o in RF.pending_options(g)
                         if o["id"].startswith("space_"))
            click_act(page, space, wait=600)
            assert g["step"] == "pay", g["step"]
            caption(page, "💳 Pago toccando le carte in mano, "
                          "poi «Plant it»", wait=800)
            for _ in range(8):
                if g["step"] != "pay":
                    break
                ctxg = g["ctx"]
                due = (ctxg["due"] - len(ctxg["pay_hand"])
                       - len(ctxg["pay_energy"]))
                if due <= 0:
                    click_act(page, "confirm_pay", wait=600)
                else:
                    pick = next(
                        o["id"] for o in RF.pending_options(g)
                        if o["id"].startswith("payhand_")
                        and int(o["id"][len("payhand_"):])
                        not in ctxg["pay_hand"])
                    click_act(page, pick, wait=450)
            assert g["step"] == "choose", g["step"]
            flow.append(f"planted via {play} -> {space} -> pay")
            caption(page, "🌳 Piantata! Ora l'NPC, passo passo ⏳",
                    wait=500)
            assert wait_my_turn(page, g), \
                f"never my turn again; step={g['step']}"
            flow.append("npc turn ticks, back to player")
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_timeout(300)
            caption(page, "🌳 Reforest: piante, successioni e visitatori "
                          "animali 🦉 — 1-4 giocatori, anche in solitario!",
                    wait=1400)
            page.screenshot(path=os.path.join(REC, "reforest-fb0327.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    print("flow:", " | ".join(flow))
    print("phase", g["phase"], "step", g["step"], "round", g["round"])
    assert not errors, errors
    mp4 = os.path.join(REC, "reforest-fb0327.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
