"""Record proof video FB-0326 The Crew: Mission Deep Sea mode.

Lobby -> tap 🌊 Mission Deep Sea -> mission 7 (difficulty 6) ->
add 2 NPCs -> start -> captain (Annalisa, seed 4, submarine 4)
picks a text task card -> NPCs pick theirs (ticks, with their
sonar comms) -> sonar communication -> lead a trick tapping a
card -> NPC turns tick -> play again.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_thecrew_deepsea_fb0326.py
Output: recordings/thecrew-deepsea-fb0326.mp4 (+ .png)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T  # sets isolated FLIP7_STATE, mock Telegram
import bot as BOT
from playwright.sync_api import sync_playwright

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#06223c;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=1000):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-tc-act]')]"
        ".map(e=>e.getAttribute('data-tc-act'))")


def click_act(page, prefix, wait=800):
    cand = [a for a in acts(page) if a.startswith(prefix)]
    print("acts", acts(page)[:20], "->", cand[:1])
    assert cand, f"no {prefix}* action; have {acts(page)}"
    page.locator(f"[data-tc-act='{cand[0]}']").first.click()
    page.wait_for_timeout(wait)
    return cand[0]


def wait_my_play(page, timeout=30000):
    waited = 0
    while waited < timeout:
        if any(a.startswith("play") for a in acts(page)):
            return True
        page.wait_for_timeout(700); waited += 700
    return False


def main():
    random.seed(4)  # Annalisa is captain (submarine 4), picks first
    chat = -1001234567326
    g = BOT.TC.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"thecrew": {str(chat): g}, "games": {}}
    BOT.WEB_URL = "https://example.test/flip7.html"
    BOT.send_board = lambda *a, **k: {"ok": True, "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    errors = []; webm = None
    try:
        with sync_playwright() as p:
            chrome = str(T.CHROME)
            if not os.path.exists(chrome):
                chrome = chrome.replace("chrome-linux/", "chrome-linux64/")
            browser = p.chromium.launch(executable_path=chrome,
                                        args=["--no-sandbox"])
            ctx = browser.new_context(
                viewport={"width": 960, "height": 1300},
                record_video_dir=REC,
                record_video_size={"width": 960, "height": 1300})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" else None)
            page.route("**/telegram-web-app.js", lambda r: r.fulfill(
                status=200, content_type="text/javascript", body=""))
            page.route("**/favicon.ico", lambda r: r.fulfill(
                status=200, content_type="image/png", body=b""))
            start = f"thecrew{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#tcStart", timeout=10000)
            page.wait_for_timeout(400)
            caption(page, "🚀 FB-0326: The Crew in lobby, modalità "
                          "Planet Nine. Ora tocco 🌊 Mission Deep Sea")
            click_act(page, "mode_deepsea", wait=900)
            caption(page, "🌊 Modalità Deep Sea: missioni 1-32. "
                          "Scelgo la missione 7, difficoltà totale 6")
            page.locator("[data-tc-act='mission7']").first.click()
            page.wait_for_timeout(800)
            page.locator("#tcNpc").click(); page.wait_for_timeout(500)
            page.locator("#tcNpc").click(); page.wait_for_timeout(500)
            caption(page, "🤖 Aggiungo 2 NPC e parto")
            page.locator("#tcStart").click(); page.wait_for_timeout(1000)
            caption(page, "🧑‍✈️ Sono la capitana (sottomarino 4): i "
                          "compiti pescati sommano difficoltà 6. "
                          "Tocco una carta compito per prenderla",
                    wait=1400)
            click_act(page, "dstask", wait=900)
            caption(page, "⏳ Gli NPC scelgono i loro compiti passo "
                          "passo e comunicano col sonar", wait=700)
            page.wait_for_selector("[data-tc-comm]", timeout=30000)
            page.wait_for_timeout(600)
            caption(page, "📡 Comunicazione sonar: rivelo una carta, "
                          "il gettone dice se è la più alta (alto), "
                          "l'unica (centro) o la più bassa (basso) "
                          "del seme", wait=1400)
            page.locator("[data-tc-comm]").first.click()
            page.wait_for_timeout(600)
            click_act(page, "comm", wait=900)
            caption(page, "🃏 Apro la presa toccando una carta in mano")
            click_act(page, "play", wait=900)
            caption(page, "⏳ I turni degli NPC si vedono passo passo",
                    wait=700)
            assert wait_my_play(page), "never my turn again"
            page.wait_for_timeout(400)
            caption(page, "🃏 Tocca di nuovo a me: rispondo al seme "
                          "toccando una carta evidenziata")
            click_act(page, "play", wait=1000)
            caption(page, "🌊 Mission Deep Sea: 32 missioni, compiti "
                          "testuali pescati fino alla difficoltà "
                          "della missione, sonar e segnale di "
                          "soccorso. 2-5 giocatori (in 2 c'è Tonoja)!",
                    wait=1800)
            page.screenshot(
                path=os.path.join(REC, "thecrew-deepsea-fb0326.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    assert not errors, errors
    print("mode", g.get("mode"), "mission", g["mission"],
          "phase", g["phase"], "step", g.get("step"),
          "trick_no", g.get("trick_no"),
          "tasks", [(p["name"], [(t["text"], t["difficulty"])
                                  for t in p["tasks"]])
                    for p in g["players"]])
    assert g.get("mode") == "deepsea" and g["mission"] == 7
    mp4 = os.path.join(REC, "thecrew-deepsea-fb0326.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
