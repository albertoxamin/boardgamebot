"""Regression guard: the ? guide overlay + rulebook button on every game.

Why: Flip 7's Gen Z theme (body.f7-skeuo>*{position:relative}) outranked
the base .guide-overlay{position:fixed}, so ? opened the guide in-flow at
the bottom of the page instead of as an overlay (fixed in 1c7fa15 for
guide-overlay/fxpopup/guide-btn/rulebook-btn). This checks the same trap
has not come back for Flip 7 and that no other game's guide is broken:
every panel routed in assets/shared/scripts/flip7.js (?app=<name><chat>),
plus Flip 7 itself (no app param), against the real bot web server with
a seeded lobby game per key, in Chromium at 390x844.

Per game it asserts/reports (collecting failures, never aborting early):
  - #guideBtn visible and clickable; body.f7-skeuo only on Flip 7
  - #rulebookBtn visible, hit-testable (elementFromPoint at its centre),
    clear of the Start button, href ends with assets/<dir>/rulebook.pdf
  - clicking ? opens #guideOverlay: computed position fixed, rect is the
    full viewport [0,0,390,844]
  - guide title is that game's own guide ("How to play — <spec name>"
    from game_registry, the same name /api/guide serves), not a Flip 7
    fallback and not stuck on Loading/unavailable
  - #guideClose remains reachable after scrolling and returns focus
  - no page errors (pageerror / console error / failed request / local
    HTTP >= 400) while loading and using the guide

Exit code 0 = all games pass, 1 = at least one failure (see table).

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 tests/e2e/check_guide_overlays.py
     ... --only flip7,yahtzee,azul   (subset, by panel name)
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", ".."))
import test_miniapp_fugu as T  # noqa: E402  (sets env, imports bot/fugu)

import bot as BOT  # noqa: E402
import game_registry as GR  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
VIEWPORT = {"width": 390, "height": 844}


def panel_names():
    """Game panels routed in flip7.js, in router order (source of truth
    for ?app= names), so a newly added game is checked automatically."""
    src = open(os.path.join(
        REPO, "assets", "shared", "scripts", "flip7.js")).read()
    m = re.search(r"panelKeys=\{([^}]*)\}", src)
    assert m, "panelKeys not found in flip7.js"
    names = re.findall(r"(\w+):'\1'", m.group(1))
    assert names, "no panels parsed from flip7.js panelKeys"
    return names


def init_script(start_param):
    init_data = T.sign_init_data(T.USER_ID, T.USER_NAME, start_param)
    return (
        "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
        "ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
        % (json.dumps(init_data),
           json.dumps({"user": {"id": T.USER_ID,
                                "first_name": T.USER_NAME},
                       "start_param": start_param,
                       "chat_instance": ""})))


def wire(page, errors, bad_http):
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}")
            if m.type == "error" and not m.text.startswith(
                "Failed to load resource") else None)
    page.on("requestfailed", lambda r: errors.append(
        f"requestfailed: {r.url} ({r.failure})"))
    page.on("response", lambda r: bad_http.append(
        f"HTTP {r.status} {r.url}")
        if r.status >= 400 and "127.0.0.1" in r.url else None)
    # Real telegram-web-app.js is unreachable here and would overwrite
    # our stub; fulfill empty (abort would log a console error).
    page.route("**/telegram-web-app.js", lambda r: r.fulfill(
        status=200, content_type="text/javascript", body=""))
    page.route("**/favicon.ico", lambda r: r.fulfill(
        status=200, content_type="image/png", body=b""))


def check_game(browser, base, panel):
    """panel None = Flip 7 (no app param, guide key 'games')."""
    key = "games" if panel is None else panel
    label = "flip7" if panel is None else panel
    spec = GR.GAMES_BY_KEY.get(key)
    fails, notes = [], []
    if spec is None:
        return label, [f"no game_registry spec for key {key!r}"], notes
    expected_title = f"How to play — {spec.name}"
    rulebook_dir = "flip7" if panel is None else panel
    chat_id = T.USER_ID if key in ("ludo", "sevenwonders") else T.CHAT_ID
    start_param = str(chat_id) if panel is None else f"{panel}{chat_id}"
    url = f"{base}/flip7.html" + ("" if panel is None
                                  else f"?app={panel}{chat_id}")
    errors, bad_http = [], []
    ctx = browser.new_context(viewport=VIEWPORT, device_scale_factor=1)
    try:
        page = ctx.new_page()
        wire(page, errors, bad_http)
        page.add_init_script(init_script(start_param))
        try:
            page.goto(url, timeout=15000)
            page.wait_for_selector("#guideBtn:not(.hidden)", timeout=10000)
        except Exception as e:  # panel never became checkable
            return label, [f"load/guideBtn: {type(e).__name__}: "
                           f"{str(e).splitlines()[0]}"], notes
        page.wait_for_timeout(600)  # let the panel's first poll/render land

        skeuo = page.evaluate(
            "document.body.classList.contains('f7-skeuo')")
        if panel is None and not skeuo:
            fails.append("body.f7-skeuo missing on Flip 7 (theme not on)")
        if panel is not None and skeuo:
            fails.append("body.f7-skeuo present on non-Flip-7 panel")

        rb = page.evaluate("""() => {
          const el = document.getElementById('rulebookBtn');
          const r = el.getBoundingClientRect(), c = getComputedStyle(el);
          const hit = (r.width && r.height)
            ? document.elementFromPoint(r.left + r.width / 2,
                                        r.top + r.height / 2) : null;
          return {href: el.href, hidden: el.classList.contains('hidden'),
                  display: c.display, visibility: c.visibility,
                  position: c.position,
                  rect: [r.left, r.top, r.width, r.height],
                  hit: hit === el || el.contains(hit),
                  hitDesc: hit ? (hit.id || hit.className || hit.tagName)
                               : null};
        }""")
        if rb["hidden"] or rb["display"] == "none" \
                or rb["visibility"] == "hidden" \
                or not rb["rect"][2] or not rb["rect"][3]:
            fails.append(f"rulebookBtn not visible: {rb}")
        elif not rb["hit"]:
            fails.append(f"rulebookBtn not hit-testable at centre "
                         f"(elementFromPoint={rb['hitDesc']!r}, "
                         f"rect={rb['rect']}, position={rb['position']})")
        rules = ("https://en.doc.boardgamearena.com/Gamehelpludo" if key == "ludo"
                 else f"assets/{rulebook_dir}/rulebook.pdf")
        if not rb["href"].endswith(rules):
            fails.append(f"rulebookBtn href {rb['href']!r} does not end "
                         f"with {rules}")
        start = page.locator('button[id$="Start"]:visible')
        if start.count():
            rect = start.first.bounding_box()
            x, y, w, h = rb["rect"]
            if (rect and x < rect["x"] + rect["width"] and x + w > rect["x"]
                    and y < rect["y"] + rect["height"] and y + h > rect["y"]):
                fails.append("rulebook overlaps Start")

        try:
            page.locator("#guideBtn").click(timeout=5000)
        except Exception as e:
            fails.append(f"#guideBtn click failed: "
                         f"{str(e).splitlines()[0]}")
            page.evaluate("document.getElementById('guideBtn').click()")
        try:
            page.wait_for_function(
                "() => !document.getElementById('guideOverlay')"
                ".classList.contains('hidden')", timeout=5000)
        except Exception:
            fails.append("#guideOverlay did not open on ? click")
            return label, fails + errors + bad_http, notes
        try:
            page.wait_for_function(
                "t => document.getElementById('guideTitle')"
                ".textContent === t", arg=expected_title, timeout=5000)
        except Exception:
            got = page.evaluate(
                "({title: document.getElementById('guideTitle')"
                ".textContent, body: document.getElementById('guideBody')"
                ".textContent.slice(0, 80)})")
            fails.append(f"guide title {got['title']!r} != expected "
                         f"{expected_title!r} (body starts "
                         f"{got['body']!r})")
        try:
            page.locator("#guideOverlay #flipTable").wait_for(state="visible", timeout=5000)
        except Exception:
            fails.append("seated player cannot flip the table from the guide")
        st = page.evaluate("""() => {
          const ov = document.getElementById('guideOverlay');
          const r = ov.getBoundingClientRect(), c = getComputedStyle(ov);
          return {position: c.position, display: c.display,
                  rect: [r.left, r.top, r.width, r.height]};
        }""")
        if st["position"] != "fixed":
            fails.append(f"guideOverlay computed position "
                         f"{st['position']!r} != 'fixed' (rect "
                         f"{st['rect']})")
        if any(abs(a - b) > 1 for a, b in
               zip(st["rect"], [0, 0, VIEWPORT["width"],
                                VIEWPORT["height"]])):
            fails.append(f"guideOverlay rect {st['rect']} != full "
                         f"viewport [0, 0, {VIEWPORT['width']}, "
                         f"{VIEWPORT['height']}]")
        try:
            page.locator("#guideBody").evaluate("el => el.scrollTop = el.scrollHeight")
            if not page.locator("#guideClose").evaluate("""el => {
                const r = el.getBoundingClientRect();
                return document.elementFromPoint(r.x+r.width/2, r.y+r.height/2) === el;
            }"""):
                fails.append("close button scrolled out of reach")
            page.locator("#guideClose").click(timeout=5000)
            page.wait_for_function(
                "() => document.getElementById('guideOverlay')"
                ".classList.contains('hidden')", timeout=5000)
            if not page.locator("#guideBtn").evaluate("el => document.activeElement === el"):
                fails.append("guide did not restore focus")
        except Exception as e:
            fails.append(f"#guideClose did not dismiss overlay: "
                         f"{str(e).splitlines()[0]}")
        # Stop panel polling before closing so an in-flight fetch cannot
        # surface as a spurious error attributed to this game.
        page.goto("about:blank")
        page.wait_for_timeout(100)
    finally:
        ctx.close()
    return label, fails + errors + bad_http, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated panel names "
                    "(flip7 for Flip 7 itself)")
    args = ap.parse_args()
    panels = [None] + panel_names()
    if args.only:
        want = [s.strip() for s in args.only.split(",") if s.strip()]
        panels = [p for p in panels
                  if ("flip7" if p is None else p) in want]
        assert panels, f"no panels match --only {args.only!r}"

    BOT.send_board = lambda *a, **k: {"ok": True,
                                      "result": {"message_id": 123}}
    BOT.send = lambda *a, **k: {"ok": True}
    BOT.edit = lambda *a, **k: {"ok": True}
    BOT.api = lambda *a, **k: {"ok": True}
    BOT.answer_cb = lambda *a, **k: None

    # Seed a lobby game for every key so each panel renders its real
    # lobby instead of a no-game error path.
    state = {}
    for panel in [None] + panel_names():
        key = "games" if panel is None else panel
        chat_id = T.USER_ID if key in ("ludo", "sevenwonders") else T.CHAT_ID
        g = BOT.GAME_MAKERS[key](chat_id, T.USER_ID, T.USER_NAME)
        if not g["players"]:
            g["players"].append(BOT.PLAYER_MAKERS[key](T.USER_ID, T.USER_NAME))
        BOT.add_npc(key, g)  # best effort; lobby renders either way
        state[key] = {str(chat_id): g}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    results = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=str(T.CHROME), args=["--no-sandbox"])
            try:
                for panel in panels:
                    results.append(check_game(browser, base, panel))
            finally:
                browser.close()
    finally:
        srv.shutdown()

    print(f"{'game':<26} result")
    print("-" * 60)
    n_fail = 0
    for label, fails, notes in results:
        if fails:
            n_fail += 1
            print(f"{label:<26} FAIL ({len(fails)})")
            for f in fails:
                print(f"{'':<26}   - {f}")
        else:
            print(f"{label:<26} PASS")
        for n in notes:
            print(f"{'':<26}   note: {n}")
    print("-" * 60)
    print(f"{len(results) - n_fail}/{len(results)} games pass"
          + (f", {n_fail} FAIL" if n_fail else ""))
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
