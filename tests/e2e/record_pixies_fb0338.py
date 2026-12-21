"""Record proof video FB-0338 Pixies.

Lobby (Flower Power + Piccoli Giganti toggles, How to play,
Rulebook) -> ? guide open/close -> toggle BOTH expansions on ->
add NPC -> start (seed 14, Annalisa first, display has a Flower
card and a Giant) -> tap revealed card, tap its ghost space in
the 3x3 -> NPC turn ticks -> second pick: tap the Giant, tap the
column space it guards -> NPC ticks -> back to Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_pixies_fb0338.py
Output: recordings/pixies-fb0338.mp4 (+ .png screenshot)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

PX = BOT.PX
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#3d6b35;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-px-act]')]"
        ".map(e=>e.getAttribute('data-px-act'))")


def replaying(page):
    return page.evaluate(
        "() => { try { return !!PX_.replaying; } catch (e) { return false; } }")


def click_act(page, act, wait=600):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    page.locator(f"[data-px-act='{act}']").first.click()
    page.wait_for_timeout(wait)


def wait_my_turn(page, g, timeout=90000):
    waited = 0
    while waited < timeout:
        if (g["phase"] == "play" and g.get("current") == 0
                and not replaying(page) and acts(page)):
            return True
        page.wait_for_timeout(400); waited += 400
    return False


def take(page, g, cid, prefer=None):
    """Tap display card cid; if it has several placements, then
    tap its ghost/target space.  A single-placement card is
    taken by the first tap (pixies.js sel_ handler)."""
    opts = [o["id"] for o in PX.pending_options(g)
            if o["id"].startswith(f"take_{cid}")]
    print("take opts", opts)
    target = prefer if prefer in opts else opts[0]
    click_act(page, f"sel_{cid}", wait=600)
    if len(opts) > 1:
        print("ghost dom", acts(page))
        click_act(page, target, wait=500)
    return target


def main():
    random.seed(14)
    chat = -1001234567338
    g = PX.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"pixies": {str(chat): g}, "games": {}}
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
            start = f"pixies{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#pxStart", timeout=10000)
            page.wait_for_timeout(400)
            for sel in ("#pxFlower", "#pxGiants", "#pxNpc",
                        "#pxHowTo", "#pxRulebook", "#guideBtn"):
                assert page.locator(sel).first.is_visible(), sel
            caption(page, "🧚 FB-0338: Pixies! In lobby le espansioni "
                          "🌸 Flower Power e 🧌 Piccoli Giganti, più "
                          "🎥 How to play e 📖 Rulebook", wait=1200)
            flow.append("lobby toggles+howto+rulebook")
            page.locator("#guideBtn").click()
            page.wait_for_timeout(1000)
            assert page.locator("#guideOverlay").is_visible()
            caption(page, "❓ La guida si apre col pulsante ? in alto",
                    wait=700)
            page.locator("#guideClose").click()
            page.wait_for_timeout(350)
            assert not page.locator("#guideOverlay").is_visible()
            flow.append("guide open/close")
            page.locator("#pxFlower").click(); page.wait_for_timeout(600)
            assert g.get("flower_power"), g.get("flower_power")
            caption(page, "🌸 Accendo Flower Power", wait=700)
            page.locator("#pxGiants").click(); page.wait_for_timeout(600)
            assert g.get("little_giants"), g.get("little_giants")
            caption(page, "🧌 E anche Piccoli Giganti: fino a 6 "
                          "giocatori", wait=800)
            flow.append("both expansions toggled on")
            page.locator("#pxNpc").click(); page.wait_for_timeout(500)
            assert len(g["players"]) == 2
            caption(page, "🤖 Aggiungo un NPC e inizio", wait=600)
            random.seed(14)
            page.locator("#pxStart").click(); page.wait_for_timeout(700)
            flow.append("npc added, started")
            assert wait_my_turn(page, g), \
                f"no turn; current={g.get('current')}"
            print("display", g["display"],
                  [PX.card_label(c) for c in g["display"]])
            caption(page, "🧚 Carte rivelate in alto: tocco una "
                          "carta per prenderla nella mia griglia 3×3",
                    wait=1000)
            normal = next(c for c in g["display"]
                          if PX.CARDS[c]["kind"] != "giant")
            took = take(page, g, normal)
            flow.append(f"took {PX.card_label(normal)} ({took})")
            caption(page, "⏳ Ora l'NPC, passo passo", wait=400)
            assert wait_my_turn(page, g), \
                f"never back; current={g.get('current')}"
            flow.append("NPC turn replayed")
            print("display2", g["display"],
                  [PX.card_label(c) for c in g["display"]])
            giants = [c for c in g["display"]
                      if PX.CARDS[c]["kind"] == "giant"]
            if giants:
                caption(page, "🧌 C'è un Piccolo Gigante: lo tocco "
                              "e scelgo la colonna che protegge",
                        wait=900)
                took2 = take(page, g, giants[0])
                flow.append(f"took Giant {PX.card_label(giants[0])} "
                            f"({took2})")
            else:
                caption(page, "🧚 Secondo giro: un'altra carta "
                              "nella griglia", wait=800)
                took2 = take(page, g, g["display"][0])
                flow.append(f"second take {took2}")
            caption(page, "⏳ NPC di nuovo, passo passo", wait=400)
            assert wait_my_turn(page, g), \
                f"never back 2; current={g.get('current')}"
            flow.append("NPC replayed again, back to player")
            print("grid", g["players"][0]["grid"],
                  "giants", g["players"][0].get("giants"),
                  "events", g["events"][-4:])
            caption(page, "🧚 Pixies: valida impilando ✓, spirali "
                          "🌀, croci ✕ e la zona colore più grande "
                          "— 3 round, con 🌸 e 🧌!", wait=1500)
            page.screenshot(path=os.path.join(REC, "pixies-fb0338.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    print("flow:", " | ".join(flow))
    print("phase", g["phase"], "round", g.get("round"),
          "current", g.get("current"),
          "flower", g.get("flower_power"),
          "giants", g.get("little_giants"))
    assert not errors, errors
    mp4 = os.path.join(REC, "pixies-fb0338.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
