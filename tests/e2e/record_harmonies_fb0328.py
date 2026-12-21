"""Record proof video FB-0328 Harmonies.

Lobby (board-side choice + Pulse + Crescendo toggles, two How to
play videos, rulebook) -> ? guide overlay open/close -> side B,
Pulse on, Crescendo on -> add NPC -> start (seed 7) -> tap a
Central space for its 3 tokens -> place them tapping hexes ->
take an animal card -> end turn -> NPC turn ticks -> back to
Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_harmonies_fb0328.py
Output: recordings/harmonies-fb0328.mp4 (+ .png screenshot)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

HM = BOT.HM
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#7c2d12;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-hm-act]')]"
        ".map(e=>e.getAttribute('data-hm-act'))")


def replaying(page):
    return page.evaluate(
        "() => { try { return !!HM_.replaying; } catch (e) { return false; } }")


def click_act(page, act, wait=600):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    page.locator(f"[data-hm-act='{act}']").first.click()
    page.wait_for_timeout(wait)


def wait_my_turn(page, g, timeout=120000):
    waited = 0
    while waited < timeout:
        cur = HM.current_player(g)
        if (g["phase"] == "play" and cur is not None
                and g["players"].index(cur) == 0
                and not replaying(page) and acts(page)
                and "your move" in page.evaluate(
                    "() => document.querySelector('h1').textContent")):
            return True
        page.wait_for_timeout(400); waited += 400
    return False


def main():
    random.seed(7)
    chat = -1001234567328
    g = HM.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"harmonies": {str(chat): g}, "games": {}}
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
            start = f"harmonies{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#hmStart", timeout=10000)
            page.wait_for_timeout(400)
            for sel in ("#hmNpc", "#hmHowTo", "#hmHowToCrescendo",
                        "#hmRulebook", "#guideBtn"):
                assert page.locator(sel).first.is_visible(), sel
            for act in ("toggle_side", "toggle_pulse", "toggle_crescendo"):
                assert act in acts(page), (act, acts(page))
            caption(page, "🦁 FB-0328: Harmonies! In lobby lato della "
                          "plancia 🗺️ ed espansioni 💗 Pulse e "
                          "🎼 Crescendo", wait=1200)
            flow.append("lobby side+pulse+crescendo toggles")
            page.locator("#guideBtn").click()
            page.wait_for_timeout(1000)
            assert page.locator("#guideOverlay").is_visible()
            caption(page, "❓ La guida si apre col pulsante ? in alto",
                    wait=700)
            page.locator("#guideClose").click()
            page.wait_for_timeout(350)
            assert not page.locator("#guideOverlay").is_visible()
            flow.append("guide open/close")
            click_act(page, "toggle_side", wait=500)
            assert g["side"] == "B", g["side"]
            caption(page, "🗺️ Plancia lato B", wait=700)
            click_act(page, "toggle_pulse", wait=500)
            assert g["pulse"]
            caption(page, "💗 Accendo Pulse", wait=700)
            click_act(page, "toggle_crescendo", wait=500)
            assert g["crescendo"]
            caption(page, "🎼 Accendo anche Crescendo: santuari, "
                          "sussurri e plance C/D", wait=900)
            flow.append("side B + pulse + crescendo on")
            page.locator("#hmNpc").click(); page.wait_for_timeout(500)
            assert len(g["players"]) == 2
            caption(page, "🤖 Aggiungo un NPC e inizio la partita",
                    wait=700)
            random.seed(7)
            page.locator("#hmStart").click(); page.wait_for_timeout(800)
            flow.append("npc added, started")
            assert wait_my_turn(page, g), f"no turn; step={g['step']}"
            caption(page, "🎴 Tocco uno spazio centrale e prendo "
                          "i suoi 3 segnalini", wait=900)
            click_act(page, "take0", wait=600)
            caption(page, "⬡ Li poso toccando gli esagoni evidenziati "
                          "della mia plancia", wait=800)
            placed = 0
            for _ in range(4):
                hand = (g.get("turn") or {}).get("hand") or []
                if not hand:
                    break
                col = hand[0]
                cand = [a for a in acts(page)
                        if a.startswith(f"place_{col}_")]
                assert cand, (col, acts(page))
                click_act(page, cand[0], wait=550)
                placed += 1
            assert placed == 3, placed
            flow.append("took central space, placed 3 tokens")
            card = next((o["id"] for o in HM.pending_options(g)
                         if o["id"].startswith("card")
                         and o["id"] in acts(page)), None)
            if card:
                caption(page, "🦁 Prendo anche una carta animale",
                        wait=700)
                click_act(page, card, wait=600)
                flow.append(f"took animal {card}")
            caption(page, "✅ Finisco il turno: ora l'NPC, "
                          "passo passo ⏳", wait=600)
            click_act(page, "endturn", wait=600)
            assert wait_my_turn(page, g), \
                f"never my turn again; step={g['step']}"
            flow.append("npc turn ticks, back to player")
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_timeout(300)
            caption(page, "🦁 Harmonies: paesaggi e animali, con "
                          "Pulse e Crescendo — 1-4 giocatori!",
                    wait=1400)
            page.screenshot(path=os.path.join(REC, "harmonies-fb0328.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    print("flow:", " | ".join(flow))
    print("phase", g["phase"], "step", g["step"], "side", g["side"],
          "pulse", g["pulse"], "crescendo", g["crescendo"])
    assert not errors, errors
    mp4 = os.path.join(REC, "harmonies-fb0328.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
