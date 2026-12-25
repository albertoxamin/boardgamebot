"""Touch controls against the local Mini App server; no Telegram traffic."""

import shutil
from importlib import import_module

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright

from check_guide_overlays import BOT, T, init_script, wire


@pytest.fixture(scope="module")
def browser():
    chrome = str(T.CHROME) if T.CHROME.exists() else shutil.which("google-chrome")
    if not chrome:
        pytest.skip("no local Chromium or Chrome")
    with sync_playwright() as p:
        instance = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        yield instance
        instance.close()


@pytest.fixture
def table(browser, tmp_path, monkeypatch):
    monkeypatch.setattr(BOT, "WEB_PORT", 0)
    monkeypatch.setattr(BOT, "STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(BOT, "TOKEN", T.TOKEN)
    for name in ("api", "edit", "send", "send_board", "answer_cb"):
        monkeypatch.setattr(BOT, name, lambda *a, **k: {"ok": True, "result": {"message_id": 1}})
    state, errors = {}, []
    server = BOT.start_web_server(state)
    page = browser.new_page(viewport={"width": 320, "height": 568},
                            is_mobile=True, has_touch=True)
    wire(page, errors, errors)

    def open_table(key, game, other_table=False):
        state[key] = {str(game["chat_id"]): game}
        if other_table:
            other = T.CHAT_ID + 1
            state[key][str(other)] = BOT.GAME_MAKERS[key](other, T.USER_ID, T.USER_NAME)
        route = f"{key}{game['chat_id']}"
        page.add_init_script(init_script(route))
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/flip7.html?app={route}")
        return page

    try:
        yield open_table
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert not errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()


def started(key):
    make = BOT.GAME_MAKERS[key]
    game = make(T.CHAT_ID, T.USER_ID, T.USER_NAME)
    for uid in range(1, 3 if key == "leaves" else 2):
        game["players"].extend(make(T.CHAT_ID, uid, "Player " + str(uid))["players"])
    assert import_module(key).start_game(game, []) is None
    game["current_index"] = 0
    return game


@pytest.mark.parametrize("key", ["regicide", "odin", "leaves", "lsd", "spots", "yahtzee"])
def test_join_and_readiness(table, key):
    game = BOT.GAME_MAKERS[key](T.CHAT_ID, 1, "A" * 40)
    page = table(key, game, other_table=True)
    panel = page.locator("#" + key)
    start = panel.locator('[id$="Start"]')
    scene = panel.locator(".table-scene")
    expect(scene).to_be_visible()
    expect(page.locator(".table-scene:visible")).to_have_count(1)
    accent = panel.evaluate("el => getComputedStyle(el).getPropertyValue('--accent')")
    assert accent
    expect(page.locator(".app-header h1")).to_have_css(
        "color", "rgb(%d, %d, %d)" % tuple(bytes.fromhex(accent.lstrip("#"))))
    expect(start).to_be_hidden()
    panel.locator('[id$="Join"]').tap()
    expect(panel.locator(".lobby-player")).to_have_count(2)
    expect(start).to_be_visible()
    if key == "leaves":
        expect(start).to_be_disabled()
        expect(panel.locator("#lvTurn")).to_have_text("Waiting for 1 more player")
    else:
        expect(start).to_be_enabled()
    expect(start).to_be_in_viewport(ratio=1)
    if key != "leaves":
        start.tap()
        expect(panel.locator(".table-lobby")).to_have_count(0)
        expect(scene).to_be_hidden()


def test_illustrated_theme_is_scoped(table):
    page = table("fliptoons", BOT.GAME_MAKERS["fliptoons"](T.CHAT_ID, 1, "Visitor"))
    expect(page.locator("#fliptoons")).to_be_visible()
    expect(page.locator(".table-scene:visible")).to_have_count(0)
    expect(page.locator(".illustrated-table:visible")).to_have_count(0)


def test_regicide_combo_and_discard(table):
    game = started("regicide")
    game["players"][0]["hand"] = [{"rank": r, "suit": "♥"} for r in ("2", "3", "A")]
    page = table("regicide", game)
    hand = page.locator("#rgHand .rcimg")
    play = page.locator("#rgPlay")
    expect(play).to_be_disabled()
    hand.nth(0).tap()
    hand.nth(1).tap()
    expect(play).to_be_disabled()
    hand.nth(1).tap()
    hand.nth(2).tap()
    play.tap()
    expect(page.locator("#rgDiscard")).to_be_disabled()
    hand.first.tap()
    expect(page.locator("#rgPreview")).to_contain_text("still need")
    expect(page.locator("#rgDiscard")).to_be_enabled()


def test_odin_pickup_survives_poll(table):
    game = started("odin")
    game.update(phase="pickup", pickup_player=0, table_value=75,
                table=[{"rank": rank, "suit": "blue"} for rank in (7, 5)])
    page = table("odin", game)
    pickup = page.locator("#odPickup")
    expect(pickup).to_be_disabled()
    page.locator(".odtable .ocard").last.tap()
    page.evaluate("odRefresh()")
    expect(pickup).to_have_text("Take 5 blue")
    expect(page.locator(".odtable .sel")).to_have_count(1)


def test_leaves_choose_stack_before_passing(table):
    game = started("leaves")
    game.update(row=[{"value": 4, "count": 2}, {"value": 9, "count": 1}])
    game["players"][0]["hand"] = [3, 3, 7]
    page = table("leaves", game)
    hand = page.locator("#lvHand .lvcard")
    expect(page.locator("#leaves .table-scene")).to_be_hidden()
    hand.first.tap()
    expect(page.locator("#lvPlay")).to_be_disabled()
    hand.nth(1).tap()
    expect(page.locator("#lvPlay")).to_be_enabled()
    page.locator(".lvrow-item").last.tap()
    expect(page.locator("#lvPass")).to_have_text("Pass · take a 9")
    assert game["players"][0]["hand"] == [3, 3, 7]
    page.locator("#lvPass").tap()
    expect(hand).to_have_count(4)
    assert game["players"][0]["hand"][-1] == 9


def test_summon_updates_when_sacrifices_selected_last(table):
    game = started("lsd")
    game["players"][0]["in_play"] = [game["block_deck"].pop() for _ in range(3)]
    page = table("lsd", game)
    page.locator("#lsdSummon").tap()
    page.locator("#lsdActions .lsdcard").first.tap()
    confirm = page.locator("#lsdConfirm")
    expect(confirm).to_be_disabled()
    for i in range(3):
        page.locator('[data-zone="play:0"]').nth(i).tap()
    expect(confirm).to_be_enabled()
    page.locator("#lsdSummon").tap()
    expect(confirm).to_be_hidden()
    expect(page.locator("#lsdRoll")).to_be_enabled()


def test_spots_track_targets_only_matching_open_spots(table):
    game = started("spots")
    game["players"][0]["dogs"][0].update(spots=[2, 2, 3], placed={0: 2})
    game.update(pending={"kind": "place", "player": 0},
                trick={"tile": "track", "dice": [2, 3], "placed_roll": 0})
    page = table("spots", game)
    dice = page.locator(".spots-actions .sdice")
    dice.first.tap()
    expect(page.locator("#spBury")).to_be_enabled()
    expect(page.locator('.spotbox.filled.match, [data-sp-seat="1"] .match')).to_have_count(0)
    expect(page.locator('[data-sp-seat="0"] .match').first).to_have_text("2")
    dice.last.tap()
    page.evaluate("spRefresh()")
    expect(page.locator(".spots-actions .sel")).to_have_count(2)
    expect(page.locator("#spBury")).to_be_disabled()
    expect(page.locator("#spReroll")).to_be_enabled()


def test_ludo_roll_and_move_with_npc(table, monkeypatch):
    game = BOT.LU.new_game(T.USER_ID, T.USER_ID, T.USER_NAME)
    page = table("ludo", game)
    expect(page.locator("#luStart")).to_be_disabled()
    assert page.locator("#luStart").evaluate("el => el.getBoundingClientRect().right <= innerWidth")
    page.locator("#luNpc").tap()
    page.locator("#luStart").tap()
    expect(page.locator("#luBoard .lu-pawn")).to_have_count(8)
    rolls = iter([6, 2, 6, 3])
    monkeypatch.setattr(BOT.LU.random, "randint", lambda a, b: next(rolls))
    page.locator("#luRoll").tap()
    expect(page.locator("#luActions button")).to_have_count(4)
    page.locator('#luBoard button[data-pawn="0"]').tap()
    page.locator("#luRoll").tap()
    expect(page.locator("#luLog")).to_contain_text("moved #1 by 2")
    expect(page.locator("#luLog")).to_contain_text("NPC")
    expect(page.locator("#turnBanner")).to_be_hidden()
    expect(page.locator("#luRoll")).to_be_visible(timeout=8000)
    expect(page.locator("#turnBanner")).to_be_visible()
    assert game["players"][0]["pawns"][0] == 2
    assert game["players"][1]["pawns"][0] == 3


@pytest.mark.parametrize("count", [2, 3, 4])
def test_ludo_full_board_and_home(table, count, monkeypatch):
    game = BOT.LU.new_game(T.USER_ID, T.USER_ID, T.USER_NAME)
    for i in range(1, count):
        game["players"].append(BOT.LU.new_player(i, f"P{i}"))
    assert BOT.LU.start_game(game) is None
    end = BOT.LU.FINISH
    # Blue crosses the red, green and yellow arms even if their yards are empty.
    game["players"][1 if count == 2 else 2]["pawns"] = [0, 13, 26, 39]
    game["players"][0]["pawns"] = [end, end, end, end - 1]
    monkeypatch.setattr(BOT.LU.random, "randint", lambda a, b: 1)
    page = table("ludo", game)
    grid = page.locator("#luBoard")
    expect(grid.locator(".lu-pawn")).to_have_count(count * 4)
    assert "board-4.png" in grid.evaluate("el => getComputedStyle(el).backgroundImage")
    assert grid.locator(".lu-blue").evaluate_all("""pawns => pawns.map(p => [
        Math.floor(parseFloat(p.style.left) * .15),
        Math.floor(parseFloat(p.style.top) * .15)
    ])""") == [[13, 8], [6, 13], [1, 6], [8, 1]]
    page.locator("#luRoll").tap()
    expect(page.locator("#luTurn")).to_contain_text("wins!")
    expect(page.locator("#luHome0")).to_have_text("4/4")
    expect(grid.locator('[data-piece="0-3"]')).to_be_visible()
    assert grid.evaluate("""board => {
        const rect = board.getBoundingClientRect();
        return [...board.querySelectorAll('[data-piece^="0-"]')].every(p => {
            const box = p.getBoundingClientRect();
            const x = (box.x + box.width / 2 - rect.x) / rect.width;
            const y = (box.y + box.height / 2 - rect.y) / rect.height;
            return x > .4 && x < .5 && Math.abs(y - .5) < .5 - x;
        });
    }""")
    if count > 2:
        expect(page.locator("#luRematch")).to_be_hidden()
        expect(page.locator("#luContinue")).to_be_visible()
        page.locator('[data-lu="end"]').tap()
    expect(page.locator("#luTurn")).to_contain_text("Final standings")
    page.locator("#luRematch").tap()
    expect(page.locator("#luStart")).to_be_enabled()


def test_ludo_continue_after_npc_wins(table, monkeypatch):
    game = BOT.LU.new_game(T.USER_ID, T.USER_ID, T.USER_NAME)
    game["players"].append(BOT.LU.new_player(1, "Sam"))
    assert BOT.add_npc("ludo", game) is None
    assert BOT.LU.start_game(game) is None
    for p in game["players"]:
        p["pawns"] = [56, 56, 56, 55]
    game["current_index"] = 2
    monkeypatch.setattr(BOT.LU.random, "randint", lambda a, b: 1)
    page = table("ludo", game)
    expect(page.locator("#luTurn")).to_contain_text("NPC wins!")
    expect(page.locator("#luRoll")).to_be_hidden()
    page.locator("#luContinue").tap()
    expect(page.locator("#luPlayers")).to_contain_text("#1")
    page.locator("#luRoll").tap()
    expect(page.locator("#luTurn")).to_contain_text("NPC wins!")
    expect(page.locator("#luRematch")).to_be_visible()
    expect(page.locator("#luPlayers strong")).to_contain_text(
        ["#1 🤖 NPC", f"#2 {T.USER_NAME} (you)", "#3 Sam"])


def test_yahtzee_current_sheet_only(table):
    game = started("yahtzee")
    game["players"].reverse()
    game["current_index"] = 1
    game["turn"].update(rolls=1, dice=[2, 3, 2, 3, 5])
    page = table("yahtzee", game)
    dice = page.locator("#yzDice .ydie")
    expect(dice).to_have_count(5)
    assert len(set(dice.evaluate_all("els=>els.map(el=>el.offsetTop)"))) == 1
    dice.last.press("Space")
    expect(dice.last).to_be_focused()
    page.evaluate("yzRefresh()")
    expect(dice.last).to_be_focused()
    expect(page.locator("#yzRoll")).to_contain_text("Reroll 1 · Keep 4")
    expect(page.locator(".yscard").first.locator("button.yscore")).to_have_count(13)
    expect(page.locator(".yscard").last.locator("button.yscore")).to_have_count(0)
    page.locator('[data-cat="twos"]').tap()
    expect(page.locator("#yzRoll")).to_be_hidden()
    assert game["players"][1]["scores"]["twos"] == 4
