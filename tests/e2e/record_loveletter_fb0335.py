"""Record proof video FB-0335 Love Letter.

Lobby (How to play + Rulebook) -> ? guide open/close -> add 2 NPCs ->
start (seed 1, Annalisa holds King+Guard) -> tap Guard in hand ->
tap NPC seat as target -> tap Priest face in reference strip to
guess (wrong) -> NPC turns replay tick by tick -> back to Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_loveletter_fb0335.py
Output: recordings/loveletter-fb0335.mp4 (+ .png screenshot)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

LL = BOT.LL
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#6d2438;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-ll-act]')]"
        ".map(e=>e.getAttribute('data-ll-act'))")


def replaying(page):
    return page.evaluate(
        "() => { try { return !!LL_.replaying; } catch (e) { return false; } }")


def click_act(page, act, wait=600):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    page.locator(f"[data-ll-act='{act}']").first.click()
    page.wait_for_timeout(wait)


def wait_my_turn(page, g, steps, timeout=90000):
    waited = 0
    while waited < timeout:
        if (g["phase"] == "play" and g.get("current") == 0
                and g["step"] in steps and not replaying(page)
                and acts(page)):
            return True
        page.wait_for_timeout(400); waited += 400
    return False


def main():
    random.seed(1)
    chat = -1001234567335
    g = LL.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"loveletter": {str(chat): g}, "games": {}}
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
            start = f"loveletter{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#llStart", timeout=10000)
            page.wait_for_timeout(400)
            for sel in ("#llNpc", "#llHowTo", "#llRulebook", "#guideBtn"):
                assert page.locator(sel).first.is_visible(), sel
            caption(page, "💌 FB-0335: Love Letter! In lobby 🎥 How to "
                          "play e 📖 Rulebook", wait=1100)
            flow.append("lobby howto+rulebook")
            page.locator("#guideBtn").click()
            page.wait_for_timeout(1000)
            assert page.locator("#guideOverlay").is_visible()
            caption(page, "❓ La guida si apre col pulsante ? in alto",
                    wait=700)
            page.locator("#guideClose").click()
            page.wait_for_timeout(350)
            assert not page.locator("#guideOverlay").is_visible()
            flow.append("guide open/close")
            page.locator("#llNpc").click(); page.wait_for_timeout(500)
            page.locator("#llNpc").click(); page.wait_for_timeout(500)
            assert len(g["players"]) == 3, g["players"]
            caption(page, "🤖 Aggiungo 2 NPC e inizio (2-6 giocatori)",
                    wait=700)
            random.seed(1)
            page.locator("#llStart").click(); page.wait_for_timeout(700)
            flow.append("2 NPCs added, started")
            assert wait_my_turn(page, g, ("play",)), \
                f"no turn; step={g['step']} current={g.get('current')}"
            hand = g["players"][0]["hand"]
            print("hand", hand, [LL.card_name(v) for v in hand])
            caption(page, "💌 Una carta segreta in mano, pesco e ne "
                          "gioco una: tocco la Guardia 🛡️", wait=1000)
            guard_idx = hand.index(1) if 1 in hand else 0
            click_act(page, f"play_{guard_idx}", wait=600)
            assert wait_my_turn(page, g, ("target",)), \
                f"no target step; step={g['step']}"
            caption(page, "🎯 Tocco il giocatore da colpire con la "
                          "Guardia", wait=800)
            click_act(page, "target_1", wait=600)
            assert wait_my_turn(page, g, ("guard",)), \
                f"no guard step; step={g['step']}"
            caption(page, "🛡️ Indovino la sua carta toccando una "
                          "faccia nella striscia di riferimento: "
                          "Prete?", wait=900)
            click_act(page, "guess_2", wait=500)
            flow.append("played Guard, targeted NPC, guessed Priest")
            caption(page, "⏳ Sbagliato! Ora gli NPC, passo passo",
                    wait=400)
            assert wait_my_turn(page, g, ("play",)), \
                f"never back; step={g['step']} current={g.get('current')}"
            flow.append("NPC turns replayed, back to player")
            print("discards", [p["discard"] for p in g["players"]],
                  "events", g["events"][-4:])
            caption(page, "💌 Love Letter: Spy, Guard, Priest, Baron, "
                          "Handmaid, Prince, Chancellor, King, "
                          "Countess, Princess — ultimo in piedi o "
                          "carta più alta vince il round ❤️",
                    wait=1500)
            page.screenshot(path=os.path.join(REC, "loveletter-fb0335.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    print("flow:", " | ".join(flow))
    print("phase", g["phase"], "step", g["step"], "round", g["round"],
          "current", g.get("current"))
    assert not errors, errors
    mp4 = os.path.join(REC, "loveletter-fb0335.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
