"""Record proof video FB-0313/FB-0322 Biomos.

Lobby (🎥/📖 buttons) -> add NPC -> start (seed 22: Annalisa first,
two mountains in the pool, ⛰️⛰️ biome face up) -> take a mountain
from the pool -> tap the ring ghost -> NPC ticks -> take the second
mountain -> place it beside the first -> tap the glowing biome to
claim it -> NPC ticks again.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_biomos_fb0313.py
Output: recordings/biomos-fb0313.mp4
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


def caption(page, text, wait=500):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-bi-act]')]"
        ".map(e=>e.getAttribute('data-bi-act'))")


def click_act(page, act, wait=500):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    page.locator(f"[data-bi-act='{act}']").first.click()
    page.wait_for_timeout(wait)


def wait_act(page, prefix, timeout=30000):
    waited = 0
    while waited < timeout:
        if any(a.startswith(prefix) for a in acts(page)):
            return True
        page.wait_for_timeout(500); waited += 500
    return False


def main():
    random.seed(22)  # Annalisa first; pool has 2 mountains, ⛰️⛰️ up
    chat = -1001234567313
    g = BOT.BI.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"biomos": {str(chat): g}, "games": {}}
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
            start = f"biomos{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#biStart", timeout=10000)
            page.wait_for_timeout(400)
            caption(page, "🌍 FB-0313: Biomos! Lobby con 🎥 tutorial e "
                          "📖 regolamento (FB-0322)")
            page.locator("#biNpc").click(); page.wait_for_timeout(400)
            caption(page, "🤖 Aggiungo un NPC e inizio: costruisci il "
                          "tuo pianeta pescando terreni dal pool")
            random.seed(22)  # deterministic deal (page load may use RNG)
            page.locator("#biStart").click(); page.wait_for_timeout(800)
            caption(page, "⛰️ Tocca un gettone nel pool per prenderlo "
                          "(prendo una montagna)")
            click_act(page, "take1", wait=550)
            caption(page, "👻 Tocca il fantasma nell'anello dove il "
                          "gettone scivola (o uno spazio 🔒, o la 🌙)")
            click_act(page, "track0", wait=600)
            caption(page, "⏳ I turni degli NPC si vedono passo passo",
                    wait=500)
            assert wait_act(page, "take"), "never my turn again"
            page.wait_for_timeout(400)
            caption(page, "⛰️ Tocca a me: prendo la seconda montagna "
                          "dal pool")
            click_act(page, "take2", wait=550)
            caption(page, "👻 La metto accanto alla prima: ⛰️⛰️ "
                          "nell'anello!")
            click_act(page, "track1", wait=600)
            if "noevent" in acts(page):
                caption(page, "✨ Evento planetario? Stavolta salto: "
                              "tocco «No event»")
                click_act(page, "noevent", wait=550)
            caption(page, "🌿 La carta bioma che brilla è rivendicabile: "
                          "toccala per prenderla")
            click_act(page, "claim_basic3", wait=600)
            caption(page, "⏳ L'NPC gioca il suo turno (con evento "
                          "planetario ✨)", wait=500)
            assert wait_act(page, "take"), "never my turn after claim"
            page.wait_for_timeout(400)
            caption(page, "🌍 Biomos: 2-4 giocatori, eventi planetari, "
                          "biomi base e giganti, 🌙 Luna e bonus "
                          "pianeta. Modalità Standard!",
                    wait=1300)
            page.screenshot(path=os.path.join(REC, "biomos-fb0313.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    assert not errors, errors
    print("phase", g["phase"], "step", g.get("step"),
          "my biomes", g["players"][0]["biomes"])
    assert g["players"][0]["biomes"] == [5]
    mp4 = os.path.join(REC, "biomos-fb0313.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
