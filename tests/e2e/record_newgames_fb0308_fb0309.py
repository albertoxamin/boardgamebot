"""Record proof videos FB-0308 Forest Shuffle + FB-0309 Potion Explosion."""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T
import bot as BOT
from playwright.sync_api import sync_playwright

REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#14532d;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008';
 document.body.appendChild(el);} el.textContent=text; }"""

def caption(page, text, wait=3400):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)

def acts(page, attr):
    return page.evaluate("""(attr) => [...document.querySelectorAll('['+attr+']')].map(e=>e.getAttribute(attr))""", attr)

def click(page, attr, wanted, wait=1300):
    """Click first wanted action id present (exact or prefix with *)."""
    have = acts(page, attr)
    for w in wanted:
        cand = [a for a in have if a == w or (w.endswith('*') and a.startswith(w[:-1]))]
        if cand:
            page.locator(f"[{attr}='{cand[0]}']").first.click()
            page.wait_for_timeout(wait)
            print("clicked", cand[0])
            return cand[0]
    print("no click; have", have[:20])
    return None

def wait_turn(page, attr, timeout=30000):
    # wait until some action is available (NPC replay done)
    waited = 0
    while waited < timeout:
        if acts(page, attr):
            return True
        page.wait_for_timeout(700); waited += 700
    return False

def record(key, chat_id, state, setup_caption, flow, outname, selector):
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
            browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 960, "height": 1300},
                record_video_dir=REC, record_video_size={"width": 960, "height": 1300})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.route("**/telegram-web-app.js", lambda r: r.fulfill(status=200, content_type="text/javascript", body=""))
            page.route("**/favicon.ico", lambda r: r.fulfill(status=200, content_type="image/png", body=b""))
            start = f"{key}{chat_id}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
                % (json.dumps(init_data), json.dumps({"user": {"id": T.USER_ID, "first_name": "Annalisa"}, "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector(selector, timeout=10000)
            page.wait_for_timeout(1000)
            caption(page, setup_caption)
            flow(page)
            page.screenshot(path=os.path.join(REC, outname + ".png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    assert not errors, errors
    mp4 = os.path.join(REC, outname + ".mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm, "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-crf", "23", mp4], check=True)
    print("mp4:", mp4)
    return mp4

def forest():
    FS = BOT.FS; chat = -1001234567308
    g = FS.new_game(chat, T.USER_ID, "Annalisa"); g["chat_type"] = "supergroup"
    assert BOT.add_npc("forestshuffle", g) is None
    assert FS.start_game(g, random.Random(11)) is None
    me, npc = g["players"]
    g["starter"] = g["current"] = 0; g["step"] = "choose"; g["queue"] = []; g["ctx"] = {}
    me["hand"] = [1, 70, 114, 23, 49, 130]  # Linden, Hare/Badger, Goshawk/Moss, Birch, Douglas, Camberwell/Fireflies
    me["forest"] = [{"card": 33, "sapling": False,
                     "slots": {"top": [[116, 0]], "bottom": [], "left": [[73, 1]], "right": []}}]
    me["cave"] = [85, 97]
    npc["forest"] = [{"card": 56, "sapling": False,
                      "slots": {"top": [], "bottom": [[125, 1]], "left": [], "right": []}}]
    g["clearing"] = [10, 43, 92]
    g["winter"] = 1
    # deck top (pop end) non-winter
    g["deck"] = [c for c in g["deck"] if c not in (67, 68, 69)] + [67, 68]
    # winter at bottom of deck list = drawn last? pop() takes end; put winters at start
    g["deck"] = [67, 68] + [c for c in g["deck"] if c not in (67, 68)]
    g["events"] = ["🌲 Forest Shuffle — Annalisa to move. 1 winter card seen."]
    def flow(page):
        caption(page, "🌳 Pianto un Tiglio toccandolo in mano: pago 1 carta nella radura (clearing)")
        click(page, "data-fo-act", ["play_1_0"])
        caption(page, "💸 Scelgo la carta da pagare toccandola, poi confermo")
        click(page, "data-fo-act", ["pay_114", "pay_*"])
        click(page, "data-fo-act", ["confirm_pay"], wait=1800)
        caption(page, "⏳ Il turno dell'NPC si vede passo passo; piantare un albero rivela una carta nella radura", wait=2600)
        wait_turn(page, "data-fo-act")
        page.wait_for_timeout(1500)
        caption(page, "🃏 Ora pesco 2 carte: una dalla radura e una dal mazzo")
        click(page, "data-fo-act", ["draw_clearing_*", "draw_deck"])
        click(page, "data-fo-act", ["draw_deck", "draw_clearing_*"], wait=1800)
        wait_turn(page, "data-fo-act"); page.wait_for_timeout(1200)
        caption(page, "🐰 Gioco un abitante della foresta: tocco la metà che voglio sulla carta")
        # prefer a dweller half (v/h card ids >=70) else any play
        have = acts(page, "data-fo-act")
        dweller = [a for a in have if a.startswith("play_") and int(a.split("_")[1]) >= 70]
        click(page, "data-fo-act", dweller[:1] + ["play_*", "draw_deck"])
        for _ in range(6):
            if click(page, "data-fo-act", ["confirm_pay", "place_*", "skip_free", "done_gnat", "done_mole"], wait=1400) is None:
                break
            if acts(page, "data-fo-act") and any(a.startswith("pay_") for a in acts(page, "data-fo-act")):
                click(page, "data-fo-act", ["pay_*"])
        caption(page, "⏳ NPC di nuovo, poi tocca a me: punteggi live, grotta e carte inverno in alto", wait=2600)
        wait_turn(page, "data-fo-act"); page.wait_for_timeout(1000)
        caption(page, "🌲 Forest Shuffle completo: 161 carte, effetti, bonus, funghi, punteggio dell'appendice. 2-5 giocatori!", wait=4200)
    record("forestshuffle", chat, {"forestshuffle": {str(chat): g}, "games": {}},
           "🌲 FB-0308: Forest Shuffle implementato, carte e plancia estratti dal tavolo BGA. La mia foresta: un Faggio con Fringuello e Lepre; in alto la radura",
           flow, "forestshuffle-fb0308", ".fo-clearing")
    print("FS phase", g["phase"], "scores", FS.scores(g))

def potion():
    PE = BOT.PE; chat = -1001234567309
    g = PE.new_game(chat, T.USER_ID, "Annalisa"); g["chat_type"] = "supergroup"
    assert BOT.add_npc("potionexplosion", g) is None
    assert PE.start_game(g, random.Random(5)) is None
    me, npc = g["players"]
    # jump to play: brewing + one completed Wisdom to drink, tracks set for an explosion
    g["phase"] = "play"; g["step"] = "pick"; g["starter"] = g["current"] = 0
    g["types"] = ["abyssal", "magnetical", "elixir", "wisdom", "prismatic", "sands", "balm", "filter"]
    me["brewing"] = [{"uid": 12, "filled": ["red"]}, {"uid": 0, "filled": []}]  # Wisdom 2R2Y, Abyssal 2R2B
    me["completed"] = [{"uid": 44, "used": False}]  # Wisdom copy (tile 12+32)
    me["pool"] = ["yellow"]
    npc["brewing"] = [{"uid": 4, "filled": ["blue"]}, {"uid": 28, "filled": []}]
    npc["completed"] = [{"uid": 20, "used": True}]
    npc["pool"] = ["red", "blue"]
    g["tracks"] = [
        ["red", "blue", "red", "red", "black", "yellow", "blue", "black", "yellow"],
        ["blue", "black", "yellow", "red", "blue", "yellow", "black", "red", "blue"],
        ["yellow", "yellow", "black", "blue", "red", "black", "yellow", "blue", "red"],
        ["black", "red", "blue", "yellow", "black", "blue", "red", "yellow", "black"],
        ["red", "yellow", "blue", "black", "yellow", "red", "blue", "yellow", "red"],
    ]
    g["tank"] = (["red", "blue", "black", "yellow"] * 9)
    g["hand"] = []; g["power"] = None; g["help_used"] = False
    g["events"] = ["🧪 Potion Explosion — Annalisa to pick a marble."]
    def flow(page):
        caption(page, "🔴 Prendo la biglia blu sulla prima pista: i rossi si scontrano ed esplodono!")
        click(page, "data-pe-act", ["marble_0_1"], wait=2000)
        caption(page, "🧪 Assegno gli ingredienti alle pozioni toccando le scelte (o il pool, max 3)")
        for _ in range(10):
            have = acts(page, "data-pe-act")
            alloc = [a for a in have if a.startswith("alloc_")]
            if not alloc:
                break
            # prefer burner allocations over pool/tank
            alloc.sort(key=lambda a: (a.endswith("_pool") or a.endswith("_tank")))
            click(page, "data-pe-act", alloc[:1], wait=1100)
        caption(page, "🍶 Bevo la Pozione della Saggezza completata: prendo una biglia a scelta, senza esplosioni")
        click(page, "data-pe-act", ["drink_*"], wait=1600)
        click(page, "data-pe-act", ["marble_2_0", "marble_*"], wait=1600)
        for _ in range(8):
            have = acts(page, "data-pe-act")
            alloc = [a for a in have if a.startswith("alloc_")]
            if alloc:
                alloc.sort(key=lambda a: (a.endswith("_pool") or a.endswith("_tank")))
                click(page, "data-pe-act", alloc[:1], wait=1000); continue
            if click(page, "data-pe-act", ["power_confirm", "endturn"], wait=1200) is None:
                break
        caption(page, "⏳ Il turno dell'NPC si vede passo passo nel dispensatore", wait=2600)
        wait_turn(page, "data-pe-act"); page.wait_for_timeout(1200)
        caption(page, "🧪 Potion Explosion completo: 64 pozioni, 8 poteri, esplosioni a catena, Skill token. 2-4 giocatori!", wait=4200)
    record("potionexplosion", chat, {"potionexplosion": {str(chat): g}, "games": {}},
           "🧪 FB-0309: Potion Explosion implementato, componenti estratti dal tavolo BGA. Dispensatore con 5 piste, le mie due pozioni sul fuoco e il pool",
           flow, "potionexplosion-fb0309", ".pe-dispenser")
    print("PE phase", g["phase"], g["step"], "scores", PE.scores(g))

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which in ("both", "fs"): forest()
    if which in ("both", "pe"): potion()
