"""Record proof video FB-0331 Parks 2nd edition.

Lobby (passion-choice / camping / Teddy toggles + How to play +
Rulebook) -> ? guide open/close -> all three toggles on -> add
NPC -> start (seed 7) -> choose Passion card (tap 1 of 2) ->
move hikers by tapping trail sites, resolving site steps,
NPC/Teddy replay ticks between moves.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_parks_fb0331.py
Output: recordings/parks-fb0331.mp4 (+ .png screenshot)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

PK = BOT.PK
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#20351f;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-pk-act]')]"
        ".map(e=>e.getAttribute('data-pk-act'))")


def replaying(page):
    return page.evaluate(
        "() => { try { return !!PK_.replaying; } catch (e) { return false; } }")


def click_act(page, act, wait=600):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    loc = page.locator(f"[data-pk-act='{act}']").first
    loc.scroll_into_view_if_needed()
    loc.click()
    page.wait_for_timeout(wait)


def actor_idx(g):
    cur = PK.current_player(g)
    return g["players"].index(cur) if cur is not None else None


def wait_my_turn(page, g, timeout=90000):
    waited = 0
    while waited < timeout:
        if (g["phase"] == "play" and actor_idx(g) == 0
                and not replaying(page) and acts(page)):
            return True
        page.wait_for_timeout(400); waited += 400
    return False


def choose(g, dom):
    opts = [o["id"] for o in PK.pending_options(g)
            if o.get("enabled", True) and o["id"] in dom]
    step = g["step"]
    if step == "move":
        moves = [o for o in opts if o.startswith("move_")]
        mid = [m for m in moves if 2 <= int(m.split("_")[2]) <= 5]
        if mid:
            return mid[0]
        if moves:
            return moves[0]
    for pref in ("camp_normal", "done_parks", "photo_", "canteen_",
                 "trade_", "end_"):
        hit = [o for o in opts if o.startswith(pref)]
        if hit:
            return hit[0]
    return opts[0] if opts else None


def main():
    random.seed(7)
    chat = -1001234567331
    g = PK.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"parks": {str(chat): g}, "games": {}}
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
            start = f"parks{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#pkStart", timeout=10000)
            page.wait_for_timeout(400)
            for sel in ("[data-pk-toggle='passion_choice']",
                        "[data-pk-toggle='camping']",
                        "[data-pk-toggle='teddy']",
                        "#pkNpc", "#pkHowTo", "#pkRulebook", "#guideBtn"):
                assert page.locator(sel).first.is_visible(), sel
            caption(page, "🏞️ FB-0331: Parks! In lobby le 3 opzioni "
                          "richieste: 💛 scelta Passion, ⛺ camping, "
                          "🧸 Teddy Ranger", wait=1100)
            flow.append("lobby toggles")
            page.locator("#guideBtn").click()
            page.wait_for_timeout(1000)
            assert page.locator("#guideOverlay").is_visible()
            caption(page, "❓ La guida si apre col pulsante ? in alto",
                    wait=700)
            page.locator("#guideClose").click()
            page.wait_for_timeout(350)
            assert not page.locator("#guideOverlay").is_visible()
            flow.append("guide open/close")
            caption(page, "💛⛺🧸 Accendo tutte e tre le opzioni",
                    wait=500)
            for key in ("passion_choice", "camping", "teddy"):
                page.locator(f"[data-pk-toggle='{key}']").click()
                page.wait_for_timeout(550)
            assert all(g["options"].values()), g["options"]
            flow.append("all toggles on")
            page.locator("#pkNpc").click(); page.wait_for_timeout(500)
            assert len(g["players"]) == 2
            caption(page, "🤖 Aggiungo un NPC e inizio: 3 stagioni "
                          "sul sentiero", wait=600)
            random.seed(7)
            page.locator("#pkStart").click(); page.wait_for_timeout(700)
            flow.append("npc added, started")
            assert wait_my_turn(page, g), \
                f"stuck step={g['step']} actor={actor_idx(g)}"
            assert g["step"] == "passions", g["step"]
            caption(page, "💛 Scelgo la mia carta Passion: ne pesco "
                          "2, ne tengo 1 — tocco la carta", wait=900)
            click_act(page, choose(g, acts(page)), wait=500)
            flow.append("passion chosen")
            captions = {
                "move": "🥾 Tocca a me: tocco un sito sul sentiero "
                        "per spostare l'escursionista",
                "camp": "⛺ Sito occupato: pianto la tenda o uso "
                        "il campeggio",
                "parks": "🏞️ Al Parks display: prenoto o passo",
                "photocanteen": "📷 Foto o borraccia: tocco la scelta",
                "trade": "🔁 Scambio una risorsa toccandola",
                "gearbuy": "🥾 Compro equipaggiamento dal mercato",
            }
            seen = set(); moves = 0; decisions = 0
            while decisions < 10:
                assert wait_my_turn(page, g), \
                    f"stuck step={g['step']} actor={actor_idx(g)}"
                if moves >= 2 and g["step"] == "move":
                    break
                if g["step"] not in seen and g["step"] in captions:
                    seen.add(g["step"])
                    caption(page, captions[g["step"]], wait=800)
                act = choose(g, acts(page))
                assert act, f"no DOM act for step {g['step']}"
                print(g["step"], "->", act)
                click_act(page, act, wait=450)
                decisions += 1
                if act.startswith("move_"):
                    moves += 1
                    caption(page, "⏳ L'NPC (e Teddy 🧸) si muovono "
                                  "passo passo", wait=350)
            flow.append(f"{moves} trail moves, {decisions} decisions, "
                        "npc/teddy ticks")
            assert wait_my_turn(page, g)
            print("season", g.get("season"), "step", g["step"],
                  "hikers", [p["hikers"] for p in g["players"]],
                  "teddy", (g.get("teddy") or {}).get("hikers"))
            caption(page, "🏞️ Parks: sentiero, parchi, foto e Teddy "
                          "— 2-5 giocatori, 3 stagioni!", wait=1400)
            page.screenshot(path=os.path.join(REC, "parks-fb0331.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    print("flow:", " | ".join(flow))
    print("phase", g["phase"], "step", g["step"],
          "options", g["options"])
    assert not errors, errors
    mp4 = os.path.join(REC, "parks-fb0331.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
