"""Record proof video FB-0312/0321 Wandering Towers.

Lobby (🎥 tutorial / 📖 rulebook buttons, FB-0321) -> add NPC ->
start (seed 2: Annalisa begins, hand 🧙3/🧙3/🏰2🧙2) -> play a
wizard card tapping her wizard (ghost ring = destination) -> play
the either-card as a tower move, tap the tower, it lands on space
4 imprisoning 3 wizards and filling a potion bottle -> end turn ->
NPC turn ticks -> back to Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_wanderingtowers_fb0312.py
Output: recordings/wanderingtowers-fb0312.mp4
"""
import copy, json, os, random, subprocess, sys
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
        "() => [...document.querySelectorAll('[data-wt-act]')]"
        ".map(e=>e.getAttribute('data-wt-act'))")


def click_act(page, act, wait=800, position=None):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    loc = page.locator(f"[data-wt-act='{act}']").first
    if position:
        loc.click(position=position)
    else:
        loc.click()
    page.wait_for_timeout(wait)


def wait_my_play(page, timeout=30000):
    waited = 0
    while waited < timeout:
        if any(a.startswith("play") for a in acts(page)):
            return True
        page.wait_for_timeout(600); waited += 600
    return False


def hidden(g):
    WT = BOT.WT
    return sum(1 for w in g["wizards"] if w["space"] >= 0
               and w["level"] < WT.tower_count(g, w["space"]))


def plan_turn(g):
    """Two fixed cards: wizard move, then a tower landing that
    imprisons. Planned on the live state (browser requests may
    shift the seed), executed by tapping the real UI."""
    WT = BOT.WT
    best = []

    def dfs(g, seq, kinds):
        if best and best[0][1] == 2:
            return
        if g["current"] != 0 or g["phase"] != "play":
            if hidden(g) > 0:
                score = 2 if kinds[:2] == ["wiz", "tower"] else 1
                if not best or score > best[0][1]:
                    best[:] = [(seq, score)]
            return
        if len(seq) > 7:
            return
        for o in WT.pending_options(g):
            oid = o["id"]
            if oid in ("push", "cancel", "reroll") or \
                    oid.startswith("spell"):
                continue
            if oid.startswith("play"):
                card = g["players"][0]["hand"][int(oid[4:])]
                if any(v in ("die", "die2") for v in WT.CARDS[card]):
                    continue
            g2 = copy.deepcopy(g)
            if WT.apply_action(g2, 0, oid, rng=random.Random(7)):
                continue
            kind = ("wiz" if oid.startswith("wiz") else
                    "tower" if oid.startswith("tower") else None)
            dfs(g2, seq + [oid], kinds + ([kind] if kind else []))

    dfs(copy.deepcopy(g), [], [])
    assert best, f"no imprisoning sequence; hand={g['players'][0]['hand']}"
    return best[0][0]


def main():
    random.seed(2)  # Annalisa starts; wiz move then imprisoning tower
    chat = -1001234567312
    g = BOT.WT.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"wanderingtowers": {str(chat): g}, "games": {}}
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
            start = f"wanderingtowers{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#wtStart", timeout=10000)
            page.wait_for_timeout(250)
            assert page.locator("#wtHowTo").is_visible()
            assert page.locator("#wtRulebook").is_visible()
            caption(page, "🏰 FB-0312: Wandering Towers! In lobby ci sono "
                          "🎥 How to play e 📖 Rulebook", wait=700)
            page.locator("#wtNpc").click(); page.wait_for_timeout(350)
            caption(page, "🤖 Aggiungo un NPC e inizio: 2 carte movimento "
                          "a turno, maghi o torri", wait=500)
            random.seed(2)  # page-load requests shift the RNG
            page.locator("#wtStart").click(); page.wait_for_timeout(600)
            seq = plan_turn(g)
            print("hand", g["players"][0]["hand"], "seq", seq)
            caption(page, "🃏 Due carte a turno: tocco la carta, poi "
                          "il mago o la torre — l'anello arancione "
                          "mostra dove arriva", wait=700)
            for act in seq:
                if act.startswith(("wiz", "tower")):
                    assert page.locator(".wt-ghost").count() > 0, \
                        "no ghost rings"
                pos = None
                if act.startswith("tower"):
                    # Exposed disc edge: wizards overlay the centre.
                    box = page.locator(
                        f"[data-wt-act='{act}']").first.bounding_box()
                    pos = {"x": box["width"] / 2, "y": box["height"] - 4}
                click_act(page, act, wait=600, position=pos)
                if act.startswith("tower"):
                    caption(page, "🔒 La torre copre i maghi sotto di "
                                  "sé: imprigionati! Si riempie una "
                                  "bottiglia 🧪", wait=900)
            caption(page, "⏳ Il turno dell'NPC si vede passo passo",
                    wait=400)
            assert wait_my_play(page), "never my turn again"
            page.wait_for_timeout(200)
            caption(page, "🏰 Wandering Towers: imprigiona i maghi sotto "
                          "le torri, riempi le pozioni e porta tutti i "
                          "tuoi maghi a Ravenskeep! 2-6 giocatori",
                    wait=1200)
            page.screenshot(path=os.path.join(
                REC, "wanderingtowers-fb0312.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    assert not errors, errors
    print("phase", g["phase"], "current", g["current"],
          "flasks_full", [p["flasks_full"] for p in g["players"]])
    mp4 = os.path.join(REC, "wanderingtowers-fb0312.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
