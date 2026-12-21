"""Record proof video FB-0333 Citadels Duel.

Lobby (How to play + Rulebook) -> ? guide open/close -> add NPC
-> start (seed 7) -> keep 2 Unique districts (tap tiles +
confirm) -> draft: keep 2 characters, discard 1 -> resolve a
character / build by tapping a district then a ghost cell ->
NPC turn ticks -> next decision back to Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_citadelsduel_fb0333.py
Output: recordings/citadelsduel-fb0333.mp4 (+ .png screenshot)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

CD = BOT.CD
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#2b2440;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-cd-act]')]"
        ".map(e=>e.getAttribute('data-cd-act'))")


def replaying(page):
    return page.evaluate(
        "() => { try { return !!CD_.replaying; } catch (e) { return false; } }")


def click_act(page, act, wait=600):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    loc = page.locator(f"[data-cd-act='{act}']").first
    loc.scroll_into_view_if_needed()
    loc.click()
    page.wait_for_timeout(wait)


def actor_idx(g):
    cur = CD.current_player(g)
    return g["players"].index(cur) if cur is not None else None


def wait_my_turn(page, g, timeout=90000):
    waited = 0
    while waited < timeout:
        if (g["phase"] not in ("lobby", "game_end")
                and actor_idx(g) == 0
                and not replaying(page) and acts(page)):
            return True
        page.wait_for_timeout(400); waited += 400
    return False


def options(g):
    return [o["id"] for o in CD.pending_options(g)
            if o.get("enabled", True)]


def main():
    random.seed(7)
    chat = -1001234567333
    g = CD.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"citadelsduel": {str(chat): g}, "games": {}}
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
            start = f"citadelsduel{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#cdStart", timeout=10000)
            page.wait_for_timeout(400)
            for sel in ("#cdNpc", "#cdHowTo", "#cdRulebook",
                        "#guideBtn"):
                assert page.locator(sel).first.is_visible(), sel
            caption(page, "🏰 FB-0333: Citadels Duel! Duello per 2: "
                          "una sola città condivisa 4×4", wait=1100)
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
            page.locator("#cdNpc").click(); page.wait_for_timeout(500)
            assert len(g["players"]) == 2
            caption(page, "🤖 Aggiungo un NPC e inizio il duello",
                    wait=600)
            random.seed(7)
            page.locator("#cdStart").click(); page.wait_for_timeout(700)
            flow.append("npc added, started")
            # Setup: keep 2 Unique districts (tap 2 tiles, confirm).
            assert wait_my_turn(page, g), \
                f"stuck phase={g['phase']} actor={actor_idx(g)}"
            assert g["phase"] == "setup_unique", g["phase"]
            caption(page, "🏛️ Scelgo 2 distretti Unici da tenere: "
                          "tocco le tessere", wait=900)
            sels = [a for a in acts(page) if a.startswith("uniqsel:")]
            assert len(sels) >= 2, sels
            click_act(page, sels[0], wait=450)
            click_act(page, sels[1], wait=450)
            confirm = [a for a in acts(page)
                       if a.startswith("keepuniq:")]
            assert confirm, acts(page)
            click_act(page, confirm[0], wait=500)
            flow.append("kept 2 uniques")
            # Draft: keep 2 characters, then discard 1.
            assert wait_my_turn(page, g), \
                f"stuck phase={g['phase']} actor={actor_idx(g)}"
            assert g["phase"] == "draft_keep", g["phase"]
            caption(page, "🃏 Draft personaggi: ne tengo 2, passo "
                          "gli altri 2 — tocco le carte", wait=900)
            sels = [a for a in acts(page) if a.startswith("charsel:")]
            assert len(sels) >= 2, sels
            click_act(page, sels[0], wait=450)
            click_act(page, sels[1], wait=450)
            confirm = [a for a in acts(page) if a.startswith("keep:")]
            assert confirm, acts(page)
            click_act(page, confirm[0], wait=500)
            flow.append("draft keep 2")
            assert wait_my_turn(page, g)
            if g["phase"] == "draft_discard":
                caption(page, "🗑️ Scarto 1 personaggio coperto, "
                              "toccandolo", wait=800)
                disc = [a for a in acts(page)
                        if a.startswith("discard:")]
                assert disc, acts(page)
                click_act(page, disc[0], wait=500)
                flow.append("draft discard 1")
            # Resolve / build until one district is built on the
            # shared city, letting NPC ticks play between taps.
            built = 0; decisions = 0; seen = set()
            while decisions < 12:
                assert wait_my_turn(page, g), \
                    f"stuck phase={g['phase']} actor={actor_idx(g)}"
                if built >= 1 and g["phase"] in ("draft_keep",
                                                 "expansion"):
                    break
                opts = options(g); dom = acts(page)
                print(g["phase"], "call", g.get("call"),
                      "opts", opts[:6], "dom", dom[:8])
                builds = [o for o in opts if o.startswith("build:")]
                if builds:
                    if "build" not in seen:
                        seen.add("build")
                        caption(page, "🏗️ Costruisco: tocco un "
                                      "distretto, poi la cella "
                                      "fantasma 👻", wait=850)
                    pick = builds[0]
                    src = pick.split(":")[1]
                    click_act(page, f"src:{src}", wait=500)
                    ghosts = [a for a in acts(page)
                              if a.startswith(f"build:{src}:")]
                    assert ghosts, acts(page)
                    click_act(page, ghosts[0], wait=500)
                    built += 1
                    caption(page, "🏰 Distretto costruito nella "
                                  "città condivisa! Ora l'NPC ⏳",
                            wait=350)
                else:
                    if g["phase"] not in seen:
                        seen.add(g["phase"])
                        caption(page, "👑 Risolvo il mio personaggio: "
                                      "tocco sulla plancia",
                                wait=800)
                    direct = [o for o in opts if o in dom
                              and o != "skip"]
                    pick = direct[0] if direct else \
                        ("skip" if "skip" in dom else None)
                    assert pick, f"no DOM act; opts={opts} dom={dom}"
                    click_act(page, pick, wait=500)
                decisions += 1
            flow.append(f"built {built} district(s), "
                        f"{decisions} decisions, npc ticks")
            assert wait_my_turn(page, g)
            print("phase", g["phase"], "round", g.get("round"),
                  "city", g.get("city"),
                  "gold", [p["gold"] for p in g["players"]])
            caption(page, "🏰 Citadels Duel: draft, personaggi 1-9 "
                          "e città condivisa — solo per 2!",
                    wait=1400)
            page.screenshot(
                path=os.path.join(REC, "citadelsduel-fb0333.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    print("flow:", " | ".join(flow))
    print("phase", g["phase"], "round", g.get("round"))
    assert not errors, errors
    mp4 = os.path.join(REC, "citadelsduel-fb0333.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
