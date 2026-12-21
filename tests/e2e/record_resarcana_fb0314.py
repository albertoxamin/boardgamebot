"""Record proof video FB-0314 Res Arcana.

Lobby (Lux et Tenebrae / Perlae Imperii expansion toggles + three
rulebook buttons) -> ? guide overlay open/close -> toggle Lux on ->
add NPC -> start (seed 18) -> artifact draft (tap pack cards) ->
mage choice -> magic-item choice -> round 1 collect (auto) ->
play an artifact tapping the hand card then the Play chip ->
NPC turn ticks -> pass (swap magic item, draw 1) -> NPC finishes
the round -> round 2 collect, back to Annalisa.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
     python3 tests/e2e/record_resarcana_fb0314.py
Output: recordings/resarcana-fb0314.mp4 (+ .png screenshot)
"""
import json, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import test_miniapp_fugu as T  # sets isolated FLIP7_STATE, mock Telegram
import bot as BOT
from playwright.sync_api import sync_playwright

RA = BOT.RA
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
REC = os.path.join(ROOT, "recordings")
os.makedirs(REC, exist_ok=True)
CAPTION_JS = """(text) => { let el=document.getElementById('proofCaption');
 if(!el){el=document.createElement('div');el.id='proofCaption';
 el.style.cssText='position:fixed;top:0;left:0;right:0;z-index:9999;background:#3b0764;color:#fff;padding:10px 12px;font:600 16px sans-serif;text-align:center;box-shadow:0 2px 8px #0008;pointer-events:none';
 document.body.appendChild(el);} el.textContent=text; }"""


def caption(page, text, wait=900):
    page.evaluate(CAPTION_JS, text); page.wait_for_timeout(wait)


def acts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-ra-act]')]"
        ".map(e=>e.getAttribute('data-ra-act'))")


def replaying(page):
    return page.evaluate(
        "() => { try { return !!RA_.replaying; } catch (e) { return false; } }")


def click_act(page, act, wait=600):
    print("acts", acts(page), "->", act)
    assert act in acts(page), f"no {act}; have {acts(page)}"
    page.locator(f"[data-ra-act='{act}']").first.click()
    page.wait_for_timeout(wait)


def wait_my_turn(page, g, steps, timeout=90000):
    """Wait until Annalisa (index 0) must act in one of `steps`,
    NPC replay ticks finished, and the DOM offers an action."""
    waited = 0
    while waited < timeout:
        if (g["phase"] == "play" and g.get("actor") == 0
                and g["step"] in steps and not replaying(page)
                and acts(page)):
            return True
        page.wait_for_timeout(400); waited += 400
    return False


def choose_setup(g):
    opts = [o["id"] for o in RA.pending_options(g) if o.get("enabled", True)]
    if g["step"] == "draft":
        # Cheapest artifact, so round 1 can actually play one.
        return min(opts, key=lambda oid: (
            sum(RA.card(oid[len("draft_"):])["cost"].values()),
            -RA.card(oid[len("draft_"):])["vp"]))
    return opts[0]  # mage / magic item: first offered


def main():
    random.seed(18)
    chat = -1001234567314
    g = RA.new_game(chat, T.USER_ID, "Annalisa")
    g["chat_type"] = "supergroup"
    state = {"resarcana": {str(chat): g}, "games": {}}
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
            start = f"resarcana{chat}"
            init_data = T.sign_init_data(T.USER_ID, "Annalisa", start)
            page.add_init_script(
                "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
                "ready(){},expand(){},openLink(){},sendData(){},close(){}}};" % (
                    json.dumps(init_data),
                    json.dumps({"user": {"id": T.USER_ID,
                                         "first_name": "Annalisa"},
                                "start_param": start, "chat_instance": ""})))
            page.goto(f"{base}/flip7.html?app={start}")
            page.wait_for_selector("#raStart", timeout=10000)
            page.wait_for_timeout(400)
            for sel in ("[data-ra-toggle='lux']", "[data-ra-toggle='pea']",
                        "#raRulebook", "#raRulebookLux", "#raRulebookPea",
                        "#raNpc", "#guideBtn"):
                assert page.locator(sel).first.is_visible(), sel
            caption(page, "🔮 FB-0314: Res Arcana! In lobby le espansioni "
                          "🌗 Lux et Tenebrae e ⚪ Perlae Imperii, più i "
                          "3 regolamenti 📖", wait=1100)
            flow.append("lobby toggles+rulebooks")
            # ? guide overlay, briefly.
            page.locator("#guideBtn").click()
            page.wait_for_timeout(1000)
            assert page.locator("#guideOverlay").is_visible()
            caption(page, "❓ La guida si apre col pulsante ? in alto",
                    wait=700)
            page.locator("#guideClose").click()
            page.wait_for_timeout(350)
            assert not page.locator("#guideOverlay").is_visible()
            flow.append("guide open/close")
            # Toggle Lux et Tenebrae on.
            page.locator("[data-ra-toggle='lux']").click()
            page.wait_for_timeout(600)
            assert g["expansions"]["lux"], g["expansions"]
            caption(page, "🌗 Accendo Lux et Tenebrae: demoni, pergamene "
                          "e quinto giocatore", wait=900)
            flow.append("lux toggled on")
            page.locator("#raNpc").click(); page.wait_for_timeout(500)
            assert len(g["players"]) == 2
            caption(page, "🤖 Aggiungo un NPC e inizio la partita",
                    wait=600)
            random.seed(18)  # page-load requests shift the RNG
            page.locator("#raStart").click(); page.wait_for_timeout(700)
            flow.append("npc added, started")
            # Draft -> mage -> magic item, tapping cards on the board.
            captions = {
                "draft": "🃏 Draft: tocco un artefatto del pacchetto, "
                         "passo il resto — 8 artefatti a testa",
                "mage": "🧙 Scelgo il mio mago tra i due proposti",
                "item": "📕 Scelgo l'oggetto magico per il primo round",
            }
            seen = set(); picks = 0
            while g["step"] in ("draft", "mage", "item"):
                assert wait_my_turn(page, g, ("draft", "mage", "item")), \
                    f"stuck at step={g['step']} actor={g.get('actor')}"
                if g["step"] not in seen:
                    seen.add(g["step"])
                    caption(page, captions[g["step"]], wait=800)
                act = choose_setup(g)
                print(g["step"], "->", act)
                click_act(page, act, wait=450)
                picks += 1
                assert picks < 30, "setup loop runaway"
            flow.append(f"draft+mage+item ({picks} taps)")
            # Round 1 actions: collect already happened automatically.
            assert wait_my_turn(page, g, ("actions",)), \
                f"no actions turn; step={g['step']} actor={g.get('actor')}"
            me = g["players"][0]
            print("round", g["round"], "pool", me["pool"],
                  "hand", [RA.card(c)["name"] for c in me["hand"]],
                  "mage", RA.card(me["mage"])["name"],
                  "item", RA.card(me["item"])["name"])
            caption(page, "🌅 Round 1: le essenze si raccolgono da sole "
                          "(🔥🌿💧💀🟡 in alto) — una azione a turno",
                    wait=1000)
            opts = [o["id"] for o in RA.pending_options(g)]
            plays = [o for o in opts if o.startswith("play_")]
            if plays:
                cid = plays[0][len("play_"):]
                caption(page, f"🔮 Tocco {RA.card(cid)['name']} in mano "
                              "per giocarlo", wait=600)
                click_act(page, f"sel_{cid}", wait=500)
                click_act(page, plays[0], wait=250)
                flow.append(f"played {RA.card(cid)['name']}")
                caption(page, f"✨ {RA.card(cid)['name']} è in gioco! "
                              "Ora l'NPC, passo passo ⏳", wait=300)
            else:  # fallback: discard a hand card for 1 Gold
                cid = me["hand"][0]
                caption(page, f"🗑️ Scarto {RA.card(cid)['name']} "
                              "toccando l'oro 🟡", wait=600)
                click_act(page, f"sel_{cid}", wait=500)
                click_act(page, f"discard_{cid}_gold", wait=800)
                flow.append(f"discarded {RA.card(cid)['name']} for gold")
            # NPC turn ticks, then back to Annalisa.
            assert wait_my_turn(page, g, ("actions",)), \
                f"never my turn again; step={g['step']} actor={g.get('actor')}"
            flow.append("npc turn ticks, back to player")
            caption(page, "▶️ Di nuovo a me: passo il round — cambio "
                          "oggetto magico e pesco 1 carta", wait=800)
            click_act(page, "pass", wait=700)
            assert wait_my_turn(page, g, ("pass_item",)), \
                f"no pass_item; step={g['step']} actor={g.get('actor')}"
            item_act = choose_setup(g) if g["step"] == "pass_item" else None
            opts = [o["id"] for o in RA.pending_options(g)]
            item_act = next(o for o in opts
                            if o.startswith("item_")
                            and o != f"item_{g['players'][0]['item']}")
            caption(page, "📕 Tocco il nuovo oggetto magico sulla plancia",
                    wait=600)
            click_act(page, item_act, wait=700)
            flow.append(f"passed, swapped item to "
                        f"{RA.card(item_act[len('item_'):])['name']}")
            caption(page, "⏳ L'NPC finisce il suo round passo passo",
                    wait=400)
            assert wait_my_turn(page, g, ("actions",)), \
                f"round 2 never mine; round={g['round']} step={g['step']} " \
                f"actor={g.get('actor')}"
            print("now round", g["round"], "pool", g["players"][0]["pool"],
                  "score", RA.scores(g))
            flow.append(f"round {g['round']} collect, my turn")
            caption(page, "🔮 Res Arcana: draft, mago, essenze e artefatti "
                          "— primo a 10 ⭐ (13 con Perlae)! 2-4 giocatori, "
                          "5 con un'espansione", wait=1400)
            page.screenshot(path=os.path.join(REC, "resarcana-fb0314.png"))
            webm = page.video.path()
            ctx.close(); browser.close()
    finally:
        srv.shutdown()
    print("errors:", errors)
    print("flow:", " | ".join(flow))
    print("phase", g["phase"], "step", g["step"], "round", g["round"],
          "actor", g.get("actor"), "expansions", g["expansions"],
          "scores", RA.scores(g))
    assert not errors, errors
    mp4 = os.path.join(REC, "resarcana-fb0314.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", webm,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", mp4],
                   check=True)
    print("mp4:", mp4)


if __name__ == "__main__":
    main()
