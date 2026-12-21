"""Record proof video FB-0330 Sea Salt and Paper.

Lobby (Extra Salt + Extra Pepper toggles, How to play, three
rulebooks) -> ? guide overlay open/close -> both expansions on ->
add NPC -> start (seed 0, Annalisa first, Pepper event card shown)
-> tap the deck, draw 2 -> tap the card to discard, tap a discard
pile -> end turn -> NPC turn ticks -> back to Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_seasaltpaper_fb0330.py
Output: recordings/seasaltpaper-fb0330.mp4 (+ .png screenshot)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

SS = BOT.SS
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#075985;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-ss-act]')]"
        ".map(e=>e.getAttribute('data-ss-act'))")


def replaying(page):
    return page.evaluate(
        "() => { try { return !!SS_.replaying; } catch (e) { return false; } }")


def click_act(page, act, wait=600):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    page.locator(f"[data-ss-act='{act}']").first.click()
    page.wait_for_timeout(wait)


def wait_my_turn(page, g, timeout=90000):
    waited = 0
    while waited < timeout:
        cur = SS.current_player(g)
        if (g["phase"] == "play" and cur is not None
                and g["players"].index(cur) == 0
                and not replaying(page) and acts(page)
                and "your move" in page.evaluate(
                    "() => document.querySelector('h1').textContent")):
            return True
        page.wait_for_timeout(400); waited += 400
    return False


def main():
    random.seed(0)
    chat = -1001234567330
    g = SS.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"seasaltpaper": {str(chat): g}, "games": {}}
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
            start = f"seasaltpaper{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#ssStart", timeout=10000)
            page.wait_for_timeout(400)
            for sel in ("#ssNpc", "#ssHowTo", "#ssRulebook",
                        "#ssRulebookSalt", "#ssRulebookPepper",
                        "#guideBtn",
                        "[data-ss-move='extra_salt']",
                        "[data-ss-move='extra_pepper']"):
                assert page.locator(sel).first.is_visible(), sel
            caption(page, "🐚 FB-0330: Sea Salt and Paper! In lobby "
                          "le espansioni 🧂 Extra Salt e 🌶️ Extra "
                          "Pepper, più i 3 regolamenti 📖", wait=1200)
            flow.append("lobby salt+pepper toggles, 3 rulebooks")
            page.locator("#guideBtn").click()
            page.wait_for_timeout(1000)
            assert page.locator("#guideOverlay").is_visible()
            caption(page, "❓ La guida si apre col pulsante ? in alto",
                    wait=700)
            page.locator("#guideClose").click()
            page.wait_for_timeout(350)
            assert not page.locator("#guideOverlay").is_visible()
            flow.append("guide open/close")
            page.locator("[data-ss-move='extra_salt']").click()
            page.wait_for_timeout(500)
            assert g["expansions"]["extra_salt"], g["expansions"]
            caption(page, "🧂 Accendo Extra Salt", wait=700)
            page.locator("[data-ss-move='extra_pepper']").click()
            page.wait_for_timeout(500)
            assert g["expansions"]["extra_pepper"], g["expansions"]
            caption(page, "🌶️ Accendo anche Extra Pepper: "
                          "una carta evento a round", wait=900)
            flow.append("extra salt + extra pepper on")
            page.locator("#ssNpc").click(); page.wait_for_timeout(500)
            assert len(g["players"]) == 2
            caption(page, "🤖 Aggiungo un NPC e inizio la partita",
                    wait=700)
            random.seed(0)
            page.locator("#ssStart").click(); page.wait_for_timeout(800)
            flow.append("npc added, started")
            assert wait_my_turn(page, g), f"no turn; step={g['step']}"
            caption(page, "🌶️ Ecco la carta evento del round! "
                          "Tocco il mazzo: pesco 2, ne tengo 1",
                    wait=1000)
            click_act(page, "draw_deck", wait=700)
            assert g["step"] == "discard_one", g["step"]
            drawn = list(g.get("drawn") or [])
            assert len(drawn) == 2, drawn
            caption(page, "🂠 Tocco la carta da scartare…", wait=800)
            page.locator(f"[data-ss-pick='{drawn[0]}']").first.click()
            page.wait_for_timeout(500)
            caption(page, "…e tocco la pila degli scarti dove va",
                    wait=700)
            click_act(page, f"discard_{drawn[0]}_0", wait=700)
            assert g["step"] == "play", g["step"]
            flow.append("drew 2, discarded 1 onto pile")
            caption(page, "✋ Ora potrei giocare una coppia origami; "
                          "finisco il turno — tocca all'NPC ⏳",
                    wait=800)
            click_act(page, "endturn", wait=600)
            assert wait_my_turn(page, g), \
                f"never my turn again; step={g['step']}"
            flow.append("npc turn ticks, back to player")
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_timeout(300)
            caption(page, "🐚 Sea Salt and Paper: coppie, collezioni "
                          "e sirene 🧜 — STOP o LAST CHANCE a 7+ "
                          "punti! 2-4 giocatori", wait=1400)
            page.screenshot(
                path=os.path.join(REC, "seasaltpaper-fb0330.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    print("flow:", " | ".join(flow))
    print("phase", g["phase"], "step", g["step"], "round", g["round"],
          "expansions", g["expansions"], "event", g.get("round_event"))
    assert not errors, errors
    mp4 = os.path.join(REC, "seasaltpaper-fb0330.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
