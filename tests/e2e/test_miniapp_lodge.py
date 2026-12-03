"""Real end-to-end Mini App test for Lodge: serve the bot's own HTTP
server locally (on an ephemeral port), drive the real flip7.html +
lodge.js in Chromium with Playwright, and assert the board renders.

FB-0195: the Lodge Mini App was blank — lodge_board_json omitted
chat_id, so ldSelect(pick.chat_id) got undefined and ldRefresh exited
early (no error, no further request). This test pins the fix: the
lobby renders for a player, a started game renders its board, and a
spectator sees the finished game instead of spawning a new one.

Run: PYTHONPATH=$HOME/.local/lib/python3.12/site-packages python3 -m pytest tests/e2e/ -q

Requires Playwright + the Chromium build; the test skips itself when
either is missing, so the suite stays green on machines without a
browser. No real Telegram traffic: dummy token, temp state file, and
every outbound Telegram call stubbed in-process.
"""

import copy
import hashlib
import hmac
import json
import os
import random
import tempfile
import time
import urllib.parse
from pathlib import Path
from unittest.mock import patch

import pytest

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "e2e-test-token-only")
_TMPDIR = tempfile.mkdtemp(prefix="lodge-e2e-")
os.environ["FLIP7_STATE"] = os.path.join(_TMPDIR, "state.json")
os.environ["FLIP7_WEB_PORT"] = "0"

import bot as BOT  # noqa: E402

playwright = pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CHAT_ID = 7
LOBBY_CHAT_ID = 8
USER_ID = 42
USER_NAME = "Ada"
SPECTATOR_ID = 99
SPECTATOR_NAME = "Zoe"
TOKEN = "e2e-test-token-only"
CHROME = Path.home() / ".cache/ms-playwright/chromium-1255/chrome-linux/chrome"
SHOTS = Path(__file__).resolve().parent / "screenshots"


def sign_init_data(user_id, name, start_param):
    """Telegram WebApp initData, signed the way verify_init_data checks it."""
    pairs = {
        "auth_date": str(int(time.time())),
        "start_param": start_param,
        "user": json.dumps({"id": user_id, "first_name": name},
                           separators=(",", ":")),
    }
    msg = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(key, msg.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(pairs)


def _open_page(p, base, user_id, name, chat_id=CHAT_ID):
    """A stubbed Telegram WebApp page for one user, on the Lodge view."""
    browser = p.chromium.launch(
        executable_path=str(CHROME), args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 390, "height": 844},
                            device_scale_factor=2)
    errors, bad_responses = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("requestfailed", lambda r: errors.append(
        f"requestfailed: {r.url} ({r.failure})"))
    page.on("console", lambda m: errors.append(m.text)
            if m.type == "error" else None)
    page.on("response", lambda r: bad_responses.append(r.url)
            if r.status >= 400 and "127.0.0.1" in r.url else None)
    init_data = sign_init_data(user_id, name, f"lodge{chat_id}")
    page.route("**/telegram-web-app.js", lambda route: route.fulfill(
        status=200, content_type="text/javascript", body=""))
    page.route("**/favicon.ico", lambda route: route.fulfill(
        status=200, content_type="image/png",
        body=bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
            "1f15c4890000000a49444154789c6360000000020001e221bc330000"
            "000049454e44ae426082")))
    page.add_init_script(
        "window.Telegram={WebApp:{initData:%s,initDataUnsafe:%s,"
        "ready(){},expand(){},openLink(){},sendData(){},close(){}}};"
        % (json.dumps(init_data),
           json.dumps({"user": {"id": user_id, "first_name": name},
                       "start_param": f"lodge{chat_id}",
                       "chat_instance": ""})))
    page.goto(f"{base}/flip7.html?app=lodge{chat_id}")
    return browser, page, errors, bad_responses


@pytest.fixture(scope="module")
def server():
    """The real bot HTTP server, seeded with a started 2-player Lodge
    game (Ada vs NPC), Telegram calls stubbed out."""
    send_calls = []
    patches = []
    for name, ret in (("send_board",
                       {"ok": True, "result": {"message_id": 123}}),
                      ("send", {"ok": True}),
                      ("edit", {"ok": True}), ("api", {"ok": True}),
                      ("answer_cb", None)):
        def _stub(*a, _ret=ret, **k):
            send_calls.append(a)
            return _ret
        patches.append((name, _stub))
    saved = {}
    for name, stub in patches:
        saved[name] = getattr(BOT, name)
        setattr(BOT, name, stub)
    g = BOT.LG.new_game(CHAT_ID, USER_ID, USER_NAME)
    assert BOT.add_npc("lodge", g) is None
    with patch.object(BOT, "send_board",
                      return_value={"ok": False}):
        _, err = BOT.lodge_api_move(
            {"lodge": {str(CHAT_ID): g}}, CHAT_ID, USER_ID,
            {"action": "start"})
    assert err is None
    assert g["phase"] == "playing"
    # A second, still-open lobby in another chat (FB-0194: How to play).
    lobby = BOT.LG.new_game(LOBBY_CHAT_ID, USER_ID, USER_NAME)
    state = {"lodge": {str(CHAT_ID): g, str(LOBBY_CHAT_ID): lobby},
             "games": {}}
    srv = BOT.start_web_server(state)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        yield {"state": state, "game": g, "send_calls": send_calls,
               "base": base}
    finally:
        srv.shutdown()
        for name, orig in saved.items():
            setattr(BOT, name, orig)


def test_lodge_miniapp_renders_started_game(server):
    # FB-0195: before the fix the board stayed blank (ldTurn empty).
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME)
        try:
            page.wait_for_function(
                "() => document.getElementById('ldTurn').innerText"
                ".length > 0", timeout=10000)
            assert "Lodge" in page.locator("h1").inner_text()
            assert "Round 1" in page.locator("#ldTurn").inner_text()
            assert page.locator("#ldDisplay .ldrow").count() > 0
            assert "Ada" in page.locator("#ldPlayers").inner_text()
            assert not errors, errors
            assert not bad, bad
            SHOTS.mkdir(exist_ok=True)
            page.screenshot(path=str(SHOTS / "lodge-playing.png"))
        finally:
            browser.close()


def test_lodge_miniapp_shows_ski_lift_board(server):
    # FB-0209: Annalisa asked why the lifts (sources/lodge/bga/
    # lifts.webp) aren't on the board — the strip was shipped as
    # assets/lodge/images/lodge-lifts.webp but nothing rendered it.
    # The ski lift board now shows next to the room display, with the
    # First Player Token's owner named beside it.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldtile')"
                ".length > 0", timeout=10000)
            lift = page.locator("#ldDisplay .ldliftboard")
            assert lift.count() == 1
            assert lift.is_visible()
            assert lift.evaluate(
                "el => getComputedStyle(el).width") == "48px"
            assert "lodge-lifts.webp" in lift.evaluate(
                "el => getComputedStyle(el).backgroundImage")
            info = page.locator("#ldDisplay .ldliftinfo")
            assert "Ski Lift" in info.inner_text()
            # Ada is the first player (game creator), so the token is hers.
            assert "First player: Ada" in info.inner_text()
            # FB-0211: the lift is the LEFT COLUMN of the room grid
            # (one chair per floor row, as on BGA), not a strip above
            # it — the column sits left of the rows and spans all four
            # (the board itself is shorter by the caption underneath).
            rows = page.locator("#ldDisplay .ldrow")
            assert rows.count() == 4
            col_box = page.locator("#ldDisplay .ldlift").bounding_box()
            first_box = rows.first.bounding_box()
            last_box = rows.last.bounding_box()
            assert col_box["x"] + col_box["width"] <= first_box["x"] + 8
            assert col_box["y"] <= first_box["y"] + 2
            assert (col_box["y"] + col_box["height"] >=
                    last_box["y"] + last_box["height"] - 2)
            # The rows still fit on one line each at phone width.
            assert all(rows.nth(i).bounding_box()["height"] < 120
                       for i in range(4))
            # No horizontal overflow at phone width.
            assert page.evaluate(
                "() => document.documentElement.scrollWidth") <= 390
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_elevator_is_first_cell_of_each_floor(server):
    # FB-0219: Annalisa circled slot 0 (the empty first column of
    # cells) and asked for the elevator to appear in that column.
    # FB-0217's strip beside the grid is gone: each floor row's first
    # cell is now that floor's elevator door, from the sheet's right
    # (elevator) half — F4's door at the top, F1's at the bottom,
    # matching the rows. One door per row per player panel, 48x64
    # (a door is 146x196 native), and the rooms sit to its right.
    # The display's lift column is still the ski lift half only.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldtile')"
                ".length > 0", timeout=10000)
            # No elevator strip beside any player board any more.
            assert page.locator("#ldPlayers .ldelevator").count() == 0
            assert page.locator("#ldPlayers .ldelevatorboard").count() == 0
            panel = page.locator("#ldPlayers .ldplayer").first
            rows = panel.locator(".ldrow")
            assert rows.count() == 4
            cells = panel.locator(".ldelevatorcell")
            assert cells.count() == 4
            for i, floor in enumerate((4, 3, 2, 1)):
                cell = cells.nth(i)
                assert cell.is_visible()
                assert cell.evaluate(
                    "el => getComputedStyle(el).width") == "48px"
                assert cell.evaluate(
                    "el => getComputedStyle(el).height") == "64px"
                assert "lodge-lifts.webp" in cell.evaluate(
                    "el => getComputedStyle(el).backgroundImage")
                # The elevator half, shifted -48px; the floor's
                # quarter from the top (F4 first, F1 last).
                assert cell.evaluate(
                    "el => getComputedStyle(el).backgroundPosition"
                    ) == f"-48px {-((4 - floor) * 64)}px"
                # First cell of its row, left of every room/empty
                # cell in that row.
                row = rows.nth(i)
                assert row.locator(".ldelevatorcell").count() == 1
                cell_box = cell.bounding_box()
                assert all(cell_box["x"] + cell_box["width"] <=
                           row.locator(".ldempty, .ldcell").nth(j)
                           .bounding_box()["x"] + 1
                           for j in range(
                               row.locator(".ldempty, .ldcell").count()))
            # The display lift is the ski lift half only now.
            lift = page.locator("#ldDisplay .ldliftboard")
            assert lift.evaluate(
                "el => getComputedStyle(el).backgroundPosition"
                ) == "0px 0px"
            # No horizontal overflow at phone width.
            assert page.evaluate(
                "() => document.documentElement.scrollWidth") <= 390
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_floors_run_f4_on_top(server):
    # FB-0213: Annalisa — "il livello più basso dovrebbe essere floor
    # 1 (F1), poi sopra f2, sopra ad f2 c'è f3 e sopra ad f3 ci sta
    # f4. Nel video l'ordine è invertito". The display rows AND each
    # player's lodge rows run F4 at the top down to F1 at the bottom,
    # as on BGA. FB-0212: a guest's caption shows its preference AND
    # its value ("F2 (+2)"), so F2 reads as a bonus, not a rule.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldtile')"
                ".length > 0", timeout=10000)
            labels = page.locator("#ldDisplay .ldrow .ldlabel")
            assert [labels.nth(i).inner_text() for i in range(4)] == [
                "F4", "F3", "F2", "F1"]
            # The player's lodge rows follow the same order.
            plabels = page.locator(
                "#ldPlayers .ldplayer:first-child .ldrow .ldlabel")
            assert [plabels.nth(i).inner_text() for i in range(4)] == [
                "F4", "F3", "F2", "F1"]
            # F1 is the BOTTOM row in both places.
            first_top = page.locator(
                "#ldDisplay .ldrow").first.bounding_box()["y"]
            last_top = page.locator(
                "#ldDisplay .ldrow").last.bounding_box()["y"]
            assert first_top < last_top
            # Every display guest caption states its preferred floor
            # and the bonus it is worth there.
            guests = page.locator("#ldDisplay .ldguest")
            assert guests.count() == 4
            for i in range(4):
                text = guests.nth(i).inner_text()
                assert "(+" in text, text
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_tiles_show_color_and_description(server):
    # FB-0204: hovering a tile enlarges it, and every tile shows its
    # description underneath. Before the fix the display rooms reached
    # ldTile as objects, so every room rendered the same [0,0] sprite
    # (all 16 tiles identical in the reporter's screenshot).
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldtile')"
                ".length > 0", timeout=10000)
            tiles = page.locator("#ldDisplay .ldtile")
            assert tiles.count() == 20  # 16 rooms + 4 amenities
            positions = set()
            for i in range(16):
                positions.add(tiles.nth(i).evaluate(
                    "el => el.style.backgroundPosition"))
            # More than one sprite cell: the rooms really show colors.
            assert len(positions) > 1, positions
            descs = page.locator("#ldDisplay .ldtiledesc")
            assert descs.count() == 20
            texts = [descs.nth(i).inner_text() for i in range(20)]
            # FB-0207: room captions are one line ("🟣 purple") — the
            # floor moved to the row label, so no "· F1" in the caption
            # and nothing wraps into the next tile's caption.
            assert all(any(c in t.lower() for c in (
                "purple", "yellow", "green", "blue", "red"))
                for t in texts[:16])
            assert not any("· F" in t for t in texts[:16])
            assert any("VP" in t for t in texts)
            row_labels = page.locator("#ldDisplay .ldrow .ldlabel")
            assert row_labels.count() == 4
            # FB-0213: F1 is the lowest floor — the rows run F4 at the
            # top down to F1 at the bottom, as on BGA.
            assert [row_labels.nth(i).inner_text() for i in range(4)] == [
                "F4", "F3", "F2", "F1"]
            # Hover enlarges the tile (Fellowship's scale(2) pattern).
            tiles.first.hover()
            transform = tiles.first.evaluate(
                "el => getComputedStyle(el).transform")
            assert transform != "none", transform
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_tiles_big_full_width_rows(server):
    # FB-0207 (second attempt): the first fix (34px -> 50px) was voted
    # "not fixed". Root cause: .lddisplay is a wrapping flex row, so the
    # four floor rows flowed side by side and all 16 tiles squeezed into
    # one long strip with clipped captions. Now each floor is its own
    # full-width row, tiles are 64px, captions are one line, and amenity
    # cards get a wider wrap. Runs at the 390px phone viewport, so it
    # also pins no horizontal overflow there.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldtile')"
                ".length > 0", timeout=10000)
            tiles = page.locator("#ldDisplay .ldtile")
            # CSS width 64px (offsetWidth 66: the 1px border sits
            # outside the content box, as before).
            assert tiles.first.evaluate(
                "el => getComputedStyle(el).width") == "64px"
            assert tiles.first.evaluate(
                "el => getComputedStyle(el).height") == "64px"
            # The four floor rows stack vertically, one per line.
            rows = page.locator("#ldDisplay .ldrow")
            assert rows.count() == 4
            ys = [rows.nth(i).evaluate(
                "el => el.getBoundingClientRect().top")
                for i in range(4)]
            assert ys == sorted(ys) and len(set(ys)) == 4, ys
            widths = [rows.nth(i).evaluate(
                "el => el.getBoundingClientRect().width")
                for i in range(4)]
            assert all(w <= 390 for w in widths), widths
            # Amenity cards are wider than room tiles.
            amen = page.locator("#ldDisplay .ldtilewrap.ldamen")
            assert amen.count() == 4
            assert amen.first.evaluate(
                "el => el.offsetWidth") == 150
            # No horizontal overflow at phone width.
            assert page.evaluate(
                "() => document.documentElement.scrollWidth") <= 390
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_lobby_shows_how_to_play(server):
    # FB-0194: the lobby shows the "How to play" button (Mini App side;
    # the Telegram lobby message has the same URL button).
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME, LOBBY_CHAT_ID)
        try:
            page.wait_for_function(
                "() => document.getElementById('ldTurn').innerText"
                ".length > 0", timeout=10000)
            assert "lobby" in page.locator("#ldTurn").inner_text().lower()
            assert page.locator("#ldHowTo").is_visible()
            assert "How to play" in page.locator("#ldHowTo").inner_text()
            assert page.locator("#ldStart").is_visible()
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_spectator_does_not_create(server):
    # FB-0195 (spectate-first): a spectator opening the Mini App must
    # see the game, not spawn a brand-new one in the chat.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    assert len(server["state"]["lodge"]) == 2
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], SPECTATOR_ID, SPECTATOR_NAME)
        try:
            page.wait_for_function(
                "() => document.getElementById('ldTurn').innerText"
                ".length > 0", timeout=10000)
            assert "Round 1" in page.locator("#ldTurn").inner_text()
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()
    assert len(server["state"]["lodge"]) == 2
    assert server["state"]["lodge"][str(CHAT_ID)]["phase"] == "playing"


def test_lodge_miniapp_guests_explain_build_first(server):
    # FB-0210: Annalisa — "non mi lascia cliccare sui guests per
    # piazzarli". At turn start (before building) the engine offers no
    # place_guest option — the rulebook says you MUST build a room or
    # amenity first, THEN you may place guests — but the Mini App
    # rendered guests with no data-ldguest at all, so tapping one did
    # nothing and the hint never mentioned guests. Now guests stay
    # tappable pre-build and the tap explains the order. Runs in its
    # own fresh game so the build here does not disturb the shared
    # game that test_lodge_miniapp_tap_to_build uses.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    chat_id = 9
    g2 = BOT.LG.new_game(chat_id, USER_ID, USER_NAME)
    assert BOT.add_npc("lodge", g2) is None
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        _, err = BOT.lodge_api_move(
            {"lodge": {str(chat_id): g2}}, chat_id, USER_ID,
            {"action": "start"})
    assert err is None
    assert g2["phase"] == "playing"
    server["state"]["lodge"][str(chat_id)] = g2
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME, chat_id)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldguest')"
                ".length > 0", timeout=10000)
            # The turn-start hint states the order: build, then guests.
            assert "then you can place a guest" in page.locator(
                ".ldhint").inner_text()
            # Every display guest is tappable (pointer cursor).
            guests = page.locator("#ldDisplay [data-ldguest]")
            assert guests.count() == 4
            assert guests.first.evaluate(
                "el => getComputedStyle(el).cursor") == "pointer"
            # Tapping a guest before building explains instead of
            # silently doing nothing — and selects nothing.
            guests.first.click()
            page.wait_for_function(
                "() => document.querySelector('.ldhint').innerText"
                ".includes('First build')", timeout=5000)
            assert page.locator(
                "#ldDisplay .ldguest.ldsel").count() == 0
            assert "First build a room or amenity" in page.locator(
                ".ldhint").inner_text()
            # Build a room: the pre-build explanation is gone for good.
            page.locator("#ldDisplay .ldtilewrap.ldtap").first.click()
            page.wait_for_function(
                "() => document.querySelectorAll('.ldghost').length > 0",
                timeout=5000)
            page.locator(".ldghost").first.click()
            page.wait_for_function(
                "() => document.querySelectorAll('[data-ldwhy=\"build\"]')"
                ".length === 0", timeout=10000)
            # FB-0214: guests with no legal rooms now carry
            # data-ldwhy="notargets" instead (they explain on tap) —
            # only the pre-build "build" markers must be gone.
            assert "First build" not in page.locator(
                ".ldhint").inner_text()
            # If a guest fits now, it selects and its legal rooms glow.
            # (FB-0214: guests with nowhere to go are tappable too but
            # explain instead of selecting, so pick a fitting one from
            # the engine state rather than the first in the DOM.)
            g_now = server["state"]["lodge"][str(chat_id)]
            p_now = g_now["players"][0]
            fitting = [gid for gid in g_now["display_guests"]
                       if BOT.LG._guest_targets(p_now, gid)]
            if fitting:
                page.locator(
                    f"#ldDisplay [data-ldguest=\"display:{fitting[0]}\"]"
                ).click()
                page.wait_for_function(
                    "() => document.querySelectorAll('#ldDisplay "
                    ".ldguest.ldsel').length > 0", timeout=5000)
                assert page.locator("#ldPlayers .ldghost").count() >= 1
                assert "glowing room" in page.locator(
                    ".ldhint").inner_text()
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_guest_without_targets_explains(server):
    # FB-0214: Annalisa — "non mi ha lasciato posizionare l'ospite
    # durante il mio turno" (she had already built). After building, a
    # guest with no legal rooms rendered with no data-ldguest at all, so
    # tapping it did nothing and said nothing. A guest needs two empty
    # adjacent rooms of its two colours, and from one starting room
    # plus one built room most guests don't fit (in 200 simulated
    # fresh games, no guest fit at all in 68%). Now every guest stays
    # tappable after building and tapping one with nowhere to go
    # explains the pair it needs. Runs in its own fresh game.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    chat_id = 10
    g2 = BOT.LG.new_game(chat_id, USER_ID, USER_NAME)
    assert BOT.add_npc("lodge", g2) is None
    with patch.object(BOT, "send_board", return_value={"ok": False}):
        _, err = BOT.lodge_api_move(
            {"lodge": {str(chat_id): g2}}, chat_id, USER_ID,
            {"action": "start"})
    assert err is None
    assert g2["phase"] == "playing"
    server["state"]["lodge"][str(chat_id)] = g2
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME, chat_id)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldguest')"
                ".length > 0", timeout=10000)
            # Build a room: tap a display tile, then its ghost slot.
            page.locator("#ldDisplay .ldtilewrap.ldtap").first.click()
            page.wait_for_function(
                "() => document.querySelectorAll('.ldghost').length > 0",
                timeout=5000)
            page.locator(".ldghost").first.click()
            page.wait_for_function(
                "() => document.querySelector('#ldActions').innerText"
                ".includes('End turn')", timeout=10000)
            # Every display guest is still tappable after building —
            # even the ones with nowhere to go.
            guests = page.locator("#ldDisplay [data-ldguest]")
            assert guests.count() == 4
            # Which display guests have no legal rooms? Read the real
            # engine state, so the test does not depend on the shuffle.
            actor = server["state"]["lodge"][str(chat_id)]["players"][0]
            stuck = [gid for gid in server["state"]["lodge"][str(chat_id)]
                     ["display_guests"]
                     if not BOT.LG._guest_targets(actor, gid)]
            assert stuck, "expected at least one display guest with " \
                "no legal rooms after the first build"
            gid = stuck[0]
            info = BOT.LG.guest_info(gid)
            # Tapping it explains the pair it needs instead of a dead
            # tap: it selects nothing and lights up no rooms.
            page.locator(
                f"#ldDisplay [data-ldguest=\"display:{gid}\"]").click()
            page.wait_for_function(
                "() => document.querySelector('.ldhint').innerText"
                ".includes('needs two empty rooms')", timeout=5000)
            hint = page.locator(".ldhint").inner_text()
            assert info["colors_text"] in hint
            assert page.locator(
                "#ldDisplay .ldguest.ldsel").count() == 0
            assert page.locator("#ldPlayers .ldghost").count() == 0
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_valet_placeable_after_build(server):
    # FB-0216: Annalisa — "nel mio caso io avrei potuto piazzare il
    # mio valletto perché le condizioni erano rispettate". Her valet
    # WAS placeable, yet after building she could not place it: the
    # FB-0214 fix (8d47867) restored tappability for every guest, but
    # its video only showed a placeable *display* guest. This pins
    # the valet's own case: after building, a placeable valet stays
    # tappable, its legal rooms glow, and tapping one places it.
    # The engine draws the starting room in a colour outside the
    # valet's pair, so the valet can never fit after a single build —
    # it needs two built rooms of its colours, side by side. Turn 1
    # is therefore played through the engine and the UI drives turn
    # 2: build the second room of the pair, then place the valet.
    # Runs in its own fresh solo game.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    chat_id = 11
    g2 = None
    build2 = valet_opt = None
    for seed in range(1, 200):
        g = BOT.LG.new_game(chat_id, USER_ID, USER_NAME,
                            rng=random.Random(seed))
        with patch.object(BOT, "send_board", return_value={"ok": False}):
            _, err = BOT.lodge_api_move(
                {"lodge": {str(chat_id): g}}, chat_id, USER_ID,
                {"action": "start"})
        assert err is None
        valet_colors = set(BOT.LG.guest_pair(int(g["players"][0]["valet"])))
        found = None
        for b1 in [o for o in BOT.LG.action_options(g, USER_ID)
                   if o["action"] == "build_room"
                   and BOT.LG.room_color(o["params"]["tile"]) in valet_colors]:
            g1 = copy.deepcopy(g)
            if BOT.LG.act(g1, 0, b1["action"], b1["params"], []):
                continue
            if BOT.LG.act(g1, 0, "end_turn", {}, []):
                continue
            for b2 in [o for o in BOT.LG.action_options(g1, USER_ID)
                       if o["action"] == "build_room"
                       and BOT.LG.room_color(o["params"]["tile"]) in valet_colors]:
                g2c = copy.deepcopy(g1)
                if BOT.LG.act(g2c, 0, b2["action"], b2["params"], []):
                    continue
                opts = [o for o in BOT.LG.action_options(g2c, USER_ID)
                        if o["action"] == "place_guest"
                        and o["params"]["source"] == "valet"]
                if opts:
                    found = (b1, b2, opts[0])
                    break
            if found:
                break
        if found:
            b1, build2, valet_opt = found
            assert BOT.LG.act(g, 0, b1["action"], b1["params"], []) is None
            assert BOT.LG.act(g, 0, "end_turn", {}, []) is None
            g2 = g
            break
    assert g2 is not None, "no seed leaves the valet placeable after two builds"
    assert g2["phase"] == "playing"
    # The seeded Random is not JSON-serializable: drop it before the
    # web server saves state on each move.
    g2.pop("_rng", None)
    valet_id = int(g2["players"][0]["valet"])
    server["state"]["lodge"][str(chat_id)] = g2
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME, chat_id)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldtile')"
                ".length > 0", timeout=10000)
            # Turn 2: build the second room of the pair.
            page.locator(
                f"#ldDisplay [data-ldtile=\"{build2['params']['tile']}\"]"
            ).first.click()
            page.wait_for_function(
                "() => document.querySelectorAll('.ldghost').length > 0",
                timeout=5000)
            page.locator(
                f".ldghost[data-ldcode=\"{build2['code']}\"]").first.click()
            page.wait_for_function(
                "() => document.querySelector('#ldActions').innerText"
                ".includes('End turn')", timeout=10000)
            # The valet is still tappable after building.
            assert page.locator(
                f"#ldPlayers [data-ldguest=\"valet:{valet_id}\"]").count() == 1
            page.locator(
                f"#ldPlayers [data-ldguest=\"valet:{valet_id}\"]").click()
            page.wait_for_function(
                "() => document.querySelectorAll('#ldPlayers "
                ".ldguest.ldsel').length > 0", timeout=5000)
            page.wait_for_function(
                "() => document.querySelectorAll('#ldPlayers .ldghost')"
                ".length > 0", timeout=5000)
            # Place it in its glowing room.
            page.locator(
                f"#ldPlayers .ldghost[data-ldcode=\"{valet_opt['code']}\"]"
            ).first.click()
            page.wait_for_function(
                "() => document.querySelector('#ldTurn').innerText"
                ".includes('1🚶')", timeout=10000)
            assert page.locator(
                f"#ldPlayers [data-ldguest=\"valet:{valet_id}\"]").count() == 0
            assert not errors, errors
            assert not bad, bad
        finally:
            browser.close()


def test_lodge_miniapp_tap_to_build(server):
    # FB-0203: the build step showed a wall of ~20 look-alike buttons
    # (one per tile x legal slot). Now the board is the UI: tap a
    # display room, its legal slots light up as ghosts in your lodge,
    # tap a ghost to build. Runs last: it mutates the shared game.
    if not CHROME.exists():
        pytest.skip("no Chromium build (python3 -m playwright install chromium)")
    with sync_playwright() as p:
        browser, page, errors, bad = _open_page(
            p, server["base"], USER_ID, USER_NAME)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll('#ldDisplay .ldtilewrap.ldtap')"
                ".length > 0", timeout=10000)
            # No build wall: only the refresh buttons remain (End turn
            # appears once something is built).
            assert "🏗️" not in page.locator("#ldActions").inner_text()
            assert page.locator("#ldActions button").count() <= 5
            assert "Tap a room" in page.locator(".ldhint").inner_text()
            before = page.locator("#ldPlayers .ldtile").count()
            assert before >= 2  # both lodges start with one room each
            # Tap a display room: it highlights, ghosts light up.
            page.locator("#ldDisplay .ldtilewrap.ldtap").first.click()
            page.wait_for_function(
                "() => document.querySelectorAll('.ldghost').length > 0",
                timeout=5000)
            assert page.locator("#ldDisplay .ldtilewrap.ldsel").count() == 1
            assert page.locator(".ldghost").count() >= 1
            assert "glowing slot" in page.locator(".ldhint").inner_text()
            # Tap a ghost: the room is built in the actor's lodge.
            page.locator(".ldghost").first.click()
            page.wait_for_function(
                "() => document.querySelectorAll('#ldPlayers .ldtile')"
                f".length > {before}", timeout=10000)
            assert "End turn" in page.locator("#ldActions").inner_text()
            # After building, guest placement (if any guest fits) is
            # tap-to-place too — never a button wall.
            assert "🚶" not in page.locator("#ldActions").inner_text()
            assert not errors, errors
            assert not bad, bad
            SHOTS.mkdir(exist_ok=True)
            page.screenshot(path=str(SHOTS / "lodge-tap-to-build.png"))
        finally:
            browser.close()
