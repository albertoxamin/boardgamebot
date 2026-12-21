"""Record proof video FB-0311/FB-0320 Carnuta.

Lobby (🎥 tutorial + 📖 rulebook) -> add NPC -> start -> take a card
from the market tapping it -> play it paying Sun/Moon runes ->
NPC turn ticks -> back to Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_carnuta_fb0311.py
Output: recordings/carnuta-fb0311.mp4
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
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#14532d;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-ca-act]')]"
        ".map(e=>e.getAttribute('data-ca-act'))")


def click_act(page, prefix, wait=800):
    cand = [a for a in acts(page) if a.startswith(prefix)]
    print("acts", acts(page)[:20], "->", cand[:1])
    assert cand, f"no {prefix}* action; have {acts(page)}"
    page.locator(f"[data-ca-act='{cand[0]}']").first.click()
    page.wait_for_timeout(wait)
    return cand[0]


def wait_my_take(page, timeout=30000):
    waited = 0
    while waited < timeout:
        if any(a.startswith("take_") for a in acts(page)):
            return True
        page.wait_for_timeout(700); waited += 700
    return False


def main():
    random.seed(6)  # Annalisa starts; first market card is payable
    chat = -1001234567311
    g = BOT.CA.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"carnuta": {str(chat): g}, "games": {}}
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
            start = f"carnuta{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#caStart", timeout=10000)
            page.wait_for_timeout(400)
            caption(page, "🧙 FB-0311: Carnuta! Lobby con 🎥 tutorial e "
                          "📖 regolamento (2-4 giocatori)", wait=1400)
            page.locator("#caNpc").click(); page.wait_for_timeout(600)
            caption(page, "🤖 Aggiungo un NPC e inizio la partita",
                    wait=800)
            page.locator("#caStart").click(); page.wait_for_timeout(1000)
            caption(page, "🃏 Prima azione: tocco una carta del mercato "
                          "per prenderla in mano", wait=1000)
            taken = click_act(page, "take_", wait=900)
            caption(page, "🧪 Seconda azione: gioco la carta pagando le "
                          "rune Sole/Luna", wait=1000)
            click_act(page, "play_" + taken.split("_", 1)[1], wait=900)
            caption(page, "⏳ Il turno dell'NPC si vede passo passo",
                    wait=700)
            assert wait_my_take(page), "never my turn again"
            page.wait_for_timeout(400)
            caption(page, "🧙 Carnuta: 2 azioni a turno, rune Sole/Luna, "
                          "lucchetti e ingredienti bonus; l'11ª carta "
                          "chiude la partita!", wait=1700)
            page.screenshot(path=os.path.join(REC, "carnuta-fb0311.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    assert not errors, errors
    print("phase", g["phase"], "current", g.get("current"),
          "tableau", [len(p.get("tableau", [])) for p in g["players"]])
    mp4 = os.path.join(REC, "carnuta-fb0311.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
