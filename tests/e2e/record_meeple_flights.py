"""Record proof videos: meeple FLIP slides (animation rollout).

Agent Avenue (meeples slide along the street, recruited agents
fly from the offered pair) and Coffee Rush (meeples step cell to
cell, ingredients fly supply -> cup).  Each vs NPC so the replay
flights show too.  Asserts .fxflight elements actually appear.
Output: recordings/meeple-flights-<game>.mp4 (+ mid-flight .png);
REC_DIR env overrides the recordings dir.
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.environ.get("REC_DIR", os.path.join(ROOT, "recordings"))
os.makedirs(REC, exist_ok=True)
CHAT = -1004393094474
UID = 260266092
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#134e4a;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=800):
    page.evaluate(CAPTION_JS, text)
    page.wait_for_timeout(wait)


def watch(page, ms, shot=None):
    """Poll for flyers for ms; screenshot first sighting."""
    best = 0
    waited = 0
    while waited < ms:
        n = page.evaluate(
            "() => document.querySelectorAll('.fxflight').length")
        if n > best:
            best = n
            if shot:
                page.screenshot(path=os.path.join(REC, shot))
                shot = None
        page.wait_for_timeout(50)
        waited += 50
    return best


def run_game(p, base, game, drive):
    start = f"{game}{CHAT}"
    init_data = T.sign_init_data(UID, "Alberto", start)
    ctx = p.chromium.launch(args=["--no-sandbox"]).new_context(
        viewport={"width": 430, "height": 900},
        record_video_dir=REC,
        record_video_size={"width": 430, "height": 900})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text)
            if m.type == "error" else None)
    page.route("**/telegram-web-app.js", lambda r: r.fulfill(
        status=200, content_type="text/javascript", body=""))
    page.route("**/favicon.ico", lambda r: r.fulfill(
        status=200, content_type="image/png", body=b""))
    page.add_init_script(
        "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
        "ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
        % (json.dumps(init_data),
           json.dumps({"user": {"id": UID, "first_name": "Alberto"},
                       "start_param": start, "chat_instance": ""})))
    page.goto(f"{base}/flip7.html?app={start}")
    seen = drive(page)
    webm = page.video.path()
    ctx.close()
    print(game, "max flyers:", seen, "errors:", errors)
    assert not errors, errors
    assert seen > 0, f"no flight seen in {game}"
    mp4 = os.path.join(REC, f"meeple-flights-{game}.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("wrote", mp4)


def drive_aa(page):
    page.wait_for_selector("#aaStart", state="visible", timeout=10000)
    caption(page, "🕵️ Agent Avenue — le pedine scorrono sulla strada")
    page.locator("#aaNpc").click()
    page.wait_for_timeout(500)
    page.locator("#aaStart").click()
    seen = watch(page, 2500, "meeple-flights-aa-start.png")
    for round_no in range(6):
        # Choose from the offered pair if it's my recruit step.
        choose = page.locator("[data-aa-act^='choose']")
        if choose.count():
            caption(page, "✈️ Recluto: la carta vola e le pedine si muovono",
                    500)
            choose.first.scroll_into_view_if_needed()
            choose.first.click()
            seen = max(seen, watch(
                page, 3500, "meeple-flights-agentavenue.png"))
            continue
        # Play a pair from hand (two different agent types).
        hand = page.evaluate(
            "() => [...document.querySelectorAll('[data-aa-hand]')]"
            ".map(e => [e.dataset.aaHand, e.dataset.aaCard])")
        if len(hand) >= 2:
            first = hand[0]
            second = next((h for h in hand[1:]
                           if h[1].split(':')[0] !=
                           first[1].split(':')[0]), hand[1])
            caption(page, "🃏 Gioco la coppia: vola sul tavolo", 500)
            for idx, _key in (first, second):
                page.locator(f"[data-aa-hand='{idx}']").first.click()
                page.wait_for_timeout(350)
            seen = max(seen, watch(
                page, 4000, "meeple-flights-aa-offer.png"))
            continue
        seen = max(seen, watch(page, 1500))
    caption(page, "✅ Pedine che scorrono, non teletrasporti", 1200)
    return seen


def drive_cr(page):
    page.wait_for_selector("#crStart", state="visible", timeout=10000)
    caption(page, "☕ Coffee Rush — la pedina scorre sulla griglia")
    page.locator("#crNpc").click()
    page.wait_for_timeout(500)
    page.locator("#crStart").click()
    seen = watch(page, 2500, "meeple-flights-cr-start.png")
    priority = ("place", "step", "select", "complete", "upgrade",
                "endmove", "pourdone", "processdone")
    for _ in range(20):
        # Pour step: pick an ingredient, then a cup.
        ing = page.locator("[data-cr-ing]")
        cup = page.locator("[data-cr-pourcup]")
        if ing.count() and cup.count():
            ing.first.click(force=True)
            page.wait_for_timeout(250)
            cup = page.locator("[data-cr-pourcup]")
            if cup.count():
                caption(page, "✈️ Verso: l'ingrediente vola nella tazza",
                        400)
                cup.first.click(force=True)
                seen = max(seen, watch(
                    page, 1500, "meeple-flights-cr-pour.png"))
                continue
        acts = page.evaluate(
            "() => [...document.querySelectorAll('[data-cr-act]')]"
            ".map(e => e.dataset.crAct)")
        nxt = next((a for pref in priority for a in acts
                    if a.startswith(pref)), None)
        if nxt:
            if nxt.startswith(("place", "step")):
                caption(page, "♟️ Muovo la pedina…", 400)
            loc = page.locator(f"[data-cr-act='{nxt}']").first
            loc.scroll_into_view_if_needed()
            loc.click(force=True)
            seen = max(seen, watch(
                page, 1500, "meeple-flights-coffeerush.png"))
        else:
            seen = max(seen, watch(page, 1800))
    caption(page, "🤖 Anche il replay NPC scorre", 600)
    seen = max(seen, watch(page, 3000))
    caption(page, "✅ Pedina che scorre, non teletrasporti", 1200)
    return seen


def main():
    random.seed(7)
    games = {}
    for name, mod in (("agentavenue", BOT.AA), ("coffeerush", BOT.CR)):
        g = mod.new_game(CHAT, UID, "Alberto")
        g["chat_type"] = "supergroup"
        games[name] = {str(CHAT): g}
    state = dict(games, games={})
    BOT.WEB_URL = "https://example.test/flip7.html"
    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with sync_playwright() as p:
            chrome = str(T.CHROME)
            if not os.path.exists(chrome):
                chrome = chrome.replace("chrome-linux/", "chrome-linux64/")
            os.environ["PW_CHROME"] = chrome
            orig = p.chromium.launch
            p.chromium.launch = lambda **kw: orig(
                executable_path=chrome, **kw)
            only = os.environ.get("ONLY", "")
            if only in ("", "agentavenue"):
                run_game(p, base, "agentavenue", drive_aa)
            if only in ("", "coffeerush"):
                run_game(p, base, "coffeerush", drive_cr)
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
