#!/usr/bin/env python3
"""Flip 7 Telegram bot - group play, stdlib only, state in local JSON.

Run:  TELEGRAM_BOT_TOKEN=<token from @BotFather> python3 bot.py
Add the bot to a group, make it admin (or disable privacy via @BotFather
/setprivacy) so it reads commands, then: /games.
State file: state.json next to this script (override with FLIP7_STATE).
"""
import copy, gzip, hashlib, hmac, html, json, math, os, re, secrets, sys, threading, time, urllib.parse, urllib.request, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import game as G
import artichokes as AT
import regicide as R
import odin as O
import lsd as D
import spots as SP
import yahtzee as Y
import fliptoons as FT
import castlecombo as CC
import tornado as TS
import fellowship as FTR
import azul as AZ
import toybattle as TB
import tokaidoduo as TD
import altay as AL
import blackflag as BF
import rumblenation as RN
import fadenfroh as FD
import popcorn as PC
import fugu as FG
import lodge as LG
import cafebaras as CB
import harvest as HV
import rivervalleyglassworks as RV
import knarr as KN
import agentavenue as AA
import solstis as SO
import coffeerush as CR
import pointsalad as PS
import forestshuffle as FS
import potionexplosion as PE
import thecrew as TC
import biomos as BI
import carnuta as CA
import wanderingtowers as WT
import resarcana as RA
import seasaltpaper as SS
import reforest as RF
import harmonies as HM
import parks as PK
import citadelsduel as CD
import finca as FI
import loveletter as LL
import sevenwondersduel as SW
import pixies as PX
import shallowsea as SH
import game_registry as GR
import qr as QR
import web_assets
from game_modules.leaves import LEAVES_MODULE

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or os.environ.get("BOT_TOKEN", "")
API = f"https://api.telegram.org/bot{TOKEN}" if TOKEN else ""
STATE_FILE = os.environ.get("FLIP7_STATE") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "state.json")
# HTML5 options (see assets/ and README):
#  FLIP7_WEB_URL      https URL of assets/shared/flip7.html -> board buttons
#                     open it as the Mini App (no /web command exists)
#  FLIP7_GAME_URL + FLIP7_GAME_SHORT_NAME (registered via @BotFather /newgame)
#                     -> legacy Telegram HTML5 Game; currently unused (no
#                     /play command sends a game message)
WEB_URL = os.environ.get("FLIP7_WEB_URL", "")
WEB_VER = 231
GAME_URL = os.environ.get("FLIP7_GAME_URL", "")
GAME_SHORT_NAME = os.environ.get("FLIP7_GAME_SHORT_NAME", "")
# Mini App assets: per-game scripts in assets/<game>/scripts/, per-game
# images in assets/<game>/images/, shared shell + shared images in
# assets/shared/. The "games" (Flip 7) spec's script is shared framework
# too, so it lives in assets/shared/scripts/ with flip7.html.
ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
HTML_PATH = os.path.join(ASSETS_DIR, "shared", "flip7.html")
# FB-0358 TV mode: a plain-browser page (no Telegram) — the TV shows
# the public Flip 7 board + a QR code, phones join with a name.
TV_HTML_PATH = os.path.join(ASSETS_DIR, "tv", "tv.html")
TV_JS_PATH = os.path.join(ASSETS_DIR, "tv", "scripts", "tv.js")
WEB_PORT = int(os.environ.get("FLIP7_WEB_PORT", "8080"))
HEALTH_PATHS = ("/healthz", "/health")


def _game_asset_dir(spec):
    return "shared" if spec.key == "games" else spec.key


GAME_JS_FILES = {
    f"/assets/{_game_asset_dir(spec)}/scripts/{spec.web_module}.js":
        os.path.join(ASSETS_DIR, _game_asset_dir(spec), "scripts",
                     spec.web_module + ".js")
    for spec in GR.GAME_SPECS
}
GAME_JS_FILES["/assets/castlecombo/scripts/castlecombo-faces.js"] = (
    os.path.join(ASSETS_DIR, "castlecombo", "scripts", "castlecombo-faces.js"))
STATE_LOCK = threading.Lock()  # polling loop + HTTP API share one state
_STATE = {"state": None}

HELP = GR.help_text(tail=(
    "/rules - how to play (reply to a board for that game's rules)   /cancel - reply to a board to cancel that game",
    "🤖 /join_npc (or /&lt;game&gt;_join_npc) - add an NPC that plays by itself, in the lobby",
    "Play: on your turn tap <b>Hit</b> to flip a card or <b>Stay</b> to bank.",
    "Duplicate number = bust (0 pts). 7 unique numbers = Flip 7 (+15), round ends.",
    "First to 200 wins. Cards are face-up/public, just like the physical game.",
))

RULES = """<b>Flip 7 rules</b> (deck 94: numbers 0×1,1×1,2×2…12×12; +2/+4/+6/+8/+10/x2; 3× Freeze, Flip Three, Second Chance)
• Dealer deals 1 face-up to each (actions resolved as dealt). Then in turn order: <b>Hit</b> or <b>Stay</b> (Stay needs ≥1 card, banks and sits out).
• 2nd card with same number = <b>bust</b>, 0 pts. Modifiers/actions can't bust.
• <b>7 unique numbers = Flip 7</b>: round ends at once, +15 bonus.
• Score: sum numbers → x2 doubles numbers only → add +modifiers → +15 Flip 7. Bust = 0.
• <b>Freeze</b>: chosen active player banks &amp; leaves. <b>Flip Three</b>: chosen player flips next 3 (stops on bust/Flip 7; Second Chance usable, Freeze/Flip Three deferred). <b>Second Chance</b>: keep 1; saves you from one duplicate.
• Round ends when all stayed/busted/frozen or someone Flip 7s. Round cards are set aside, dealer rotates; reshuffle discards only when deck empties.
• First to <b>200</b> (unique highest; tie = extra rounds) wins.
• 😈 <b>Revenge mode</b> (/flip7revenge, or toggle in the lobby): Flip 7: With a Vengeance - see /flip7_rules in a Revenge lobby."""

REVENGE_RULES = """😈 <b>Flip 7 Revenge rules</b> (With a Vengeance; deck 108: numbers 1×1…13×13 + The Zero, Unlucky 7, Lucky 13; modifiers -2/-4/-6/-8/-10/÷2; 2× Just One More!, Flip Four!, Steal, Swap, Discard)
• Hit or Stay as usual, but <b>stayed players are not safe</b>: actions and modifiers can still target anyone who hasn't busted.
• <b>The Zero</b>: score 0 unless you Flip 7; you must keep hitting. <b>Unlucky 7</b>: discard all your other cards when you get it (never busts you itself). <b>Lucky 13</b>: you may hold a second 13 (both count toward Flip 7); a third busts.
• <b>Just One More!</b>: chosen player flips 1 card, then must stay. <b>Flip Four!</b>: chosen player flips 4 (stops on bust/Flip 7; actions/modifiers among them resolve afterwards, in order, if they survive).
• <b>Steal</b>: give it to a player (usually yourself) - they take any face-up card. <b>Swap</b>: exchange any two face-up cards from different players. <b>Discard</b>: choose a face-up card to discard. Swap/Steal can bust you (a Swap can bust both sides); stealing a 7th number is a Flip 7.
• <b>Modifiers</b> are played on any non-busted player: score = sum numbers → ÷2 halves (round down) → subtract -2…-10 (never below 0) → +15 Flip 7.
• First to <b>200</b> (unique highest; tie = extra rounds) wins. Start one with /flip7revenge or toggle 😈 in a Flip 7 lobby."""


# ---------- Telegram API (stdlib) ----------
# Read-only/idempotent methods: safe to retry when Telegram's reply times out.
RETRY_METHODS = {"getUpdates", "getMe", "deleteWebhook", "answerCallbackQuery",
                 "deleteMessage", "editMessageText"}


TV_CHAT_ID_BASE = 8 * 10 ** 12  # synthetic TV-room chat ids live in
TV_CHAT_ID_LIMIT = 9 * 10 ** 12  # [base, limit): never a Telegram chat


def is_tv_chat_id(chat_id):
    """True for a synthetic TV-room chat id.  Every Telegram send
    path checks this first: TV rooms reuse the games' render()
    (NPC autoplay + board text) but must never send anything to
    Telegram, churn board_message_id, or error on a missing token."""
    try:
        cid = int(chat_id)
    except (TypeError, ValueError):
        return False
    return TV_CHAT_ID_BASE <= cid < TV_CHAT_ID_LIMIT


def api(method, **params):
    if is_tv_chat_id(params.get("chat_id")):
        return {"ok": False, "error": "tv room: no Telegram"}
    if not API:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN (create a bot with @BotFather or python3 create_bot.py)")
    data = json.dumps(params).encode()
    req = urllib.request.Request(f"{API}/{method}", data=data,
                                 headers={"Content-Type": "application/json"})
    attempts = 3 if method in RETRY_METHODS else 1
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=35) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            print(f"Telegram {method} HTTP {e.code}: {e.read()[:300]}", file=sys.stderr)
            return {"ok": False}
        except (urllib.error.URLError, OSError) as e:
            if attempt + 1 < attempts:
                time.sleep(1 + attempt)
                continue
            print(f"Telegram {method} network error: {e} (after {attempts} tries)",
                  file=sys.stderr)
            return {"ok": False}


def send(chat_id, text, kb=None):
    if is_tv_chat_id(chat_id):
        return {"ok": False, "error": "tv room: no Telegram"}
    p = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
         "disable_web_page_preview": True}
    if kb:
        p["reply_markup"] = {"inline_keyboard": kb}
    r = api("sendMessage", **p)
    if not r.get("ok"):
        # Last-resort fallback: never drop a message because of an HTML
        # entity/parse error. Send it as plain text with tags stripped.
        p.pop("parse_mode", None)
        p["text"] = html.unescape(re.sub(r"</?[^>]+>", "", text))
        r = api("sendMessage", **p)
    return r


COVERS_DIR = os.path.join(ASSETS_DIR, "shared", "images", "covers")
COVERS = {"flip7": "flip7.jpg"}
COVERS.update({spec.key: spec.cover for spec in GR.GAME_SPECS if spec.cover})


def cover_path(game):
    """Local box-art file for a game, or None when it has not been added."""
    name = COVERS.get(game)
    if not name:
        return None
    path = os.path.join(COVERS_DIR, name)
    return path if os.path.exists(path) else None


def send_photo(chat_id, path, caption="", kb=None):
    """sendPhoto via multipart/form-data (stdlib only)."""
    if is_tv_chat_id(chat_id):
        return {"ok": False, "error": "tv room: no Telegram"}
    import uuid
    boundary = "----flip7" + uuid.uuid4().hex
    with open(path, "rb") as f:
        file_bytes = f.read()
    name = os.path.basename(path)
    ctype = "image/png" if name.lower().endswith(".png") else "image/jpeg"

    def field(key, value):
        return (f"--{boundary}\r\nContent-Disposition: form-data; "
                f'name="{key}"\r\n\r\n{value}\r\n').encode()
    body = field("chat_id", chat_id)
    body += field("parse_mode", "HTML")
    if caption:
        body += field("caption", caption)
    if kb:
        body += field("reply_markup", json.dumps({"inline_keyboard": kb}))
    body += (f"--{boundary}\r\nContent-Disposition: form-data; "
             f'name="photo"; filename="{name}"\r\n'
             f"Content-Type: {ctype}\r\n\r\n").encode() + file_bytes + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"{API}/sendPhoto", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        print(f"sendPhoto HTTP {e.code}: {e.read()[:300]}", file=sys.stderr)
        return {"ok": False}
    except (urllib.error.URLError, OSError) as e:
        print(f"sendPhoto network error: {e}", file=sys.stderr)
        return {"ok": False}


def send_board(g, game, text, kb=None):
    """Send the board. Lobbies show the game's box art as a photo with the
    board text as caption; during play boards stay plain text messages."""
    if is_tv_chat_id(g.get("chat_id")):
        return {"ok": False, "error": "tv room: no Telegram"}
    path = cover_path(game) if g.get("phase") == "lobby" else None
    # Caption limit is 1024 chars and must stay valid HTML: fall back to a
    # normal text message when the accumulated events would overflow it.
    if path and len(text) <= 1024:
        r = send_photo(g["chat_id"], path, text, kb)
        if r.get("ok"):
            return r
    return send(g["chat_id"], text, kb)


def edit(chat_id, msg_id, text, kb=None):
    if is_tv_chat_id(chat_id):
        return {"ok": False, "error": "tv room: no Telegram"}
    p = {"chat_id": chat_id, "message_id": msg_id, "text": text,
         "parse_mode": "HTML", "disable_web_page_preview": True}
    if kb:
        p["reply_markup"] = {"inline_keyboard": kb}
    r = api("editMessageText", **p)
    if not r.get("ok"):  # message unchanged etc. -> send fresh board
        return send(chat_id, text, kb)
    return r


def answer_cb(cb_id, text=""):
    api("answerCallbackQuery", callback_query_id=cb_id, text=text[:200],
        show_alert=bool(text and len(text) > 0 and text.startswith("⛔")))


def send_document(chat_id, path, caption=""):
    """sendDocument via multipart/form-data (stdlib only)."""
    if is_tv_chat_id(chat_id):
        return {"ok": False, "error": "tv room: no Telegram"}
    import uuid
    boundary = "----flip7" + uuid.uuid4().hex
    with open(path, "rb") as f:
        file_bytes = f.read()
    def field(name, value):
        return (f"--{boundary}\r\nContent-Disposition: form-data; "
                f'name="{name}"\r\n\r\n{value}\r\n').encode()
    body = field("chat_id", chat_id)
    if caption:
        body += field("caption", caption)
    body += (f"--{boundary}\r\nContent-Disposition: form-data; "
             f'name="document"; filename="flip7.html"\r\n'
             f"Content-Type: text/html\r\n\r\n").encode() + file_bytes + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"{API}/sendDocument", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        print(f"sendDocument HTTP {e.code}: {e.read()[:300]}", file=sys.stderr)
        return {"ok": False}
    except (urllib.error.URLError, OSError) as e:
        print(f"sendDocument network error: {e}", file=sys.stderr)
        return {"ok": False}


def web_keyboard(chat_type="private", chat_id=None, game="flip7"):
    """Inline keyboard opening the HTML game.
    web_app buttons are PRIVATE chats only (Telegram rejects them in groups
    with BUTTON_TYPE_INVALID). In groups use a URL button to the bot's
    Main Mini App direct link (t.me/flip7groupbot?startapp=<chat_id>) -
    that opens as a Mini App in the current chat with verified initData,
    so users never enter a user_id. Falls back to the raw HTTPS URL.
    game='regicide'/'odin' routes the same Mini App to that game's view via
    startapp=<game><chat_id> (no second BotFather app needed)."""
    if not WEB_URL:
        return None
    label = GR.keyboard_label(game)
    if chat_type in ("group", "supergroup", "channel"):
        if chat_id:
            start = GR.GAMES_BY_KEY.get(game, GR.GAMES_BY_KEY["games"]).start_param(chat_id)
            url = f"https://t.me/flip7groupbot?startapp={start}&v={WEB_VER}"
        else:
            url = f"{WEB_URL}?v={WEB_VER}"
        btn = {"text": label, "url": url}
    else:
        url = WEB_URL + f"?v={WEB_VER}" + (f"&app={game}" if GR.supports_web_routing(game) else "")
        if chat_id:
            url += ("&" if "?" in url else "?") + f"chat_id={chat_id}"
        btn = {"text": label, "web_app": {"url": url}}
    return [[btn]]


def open_lobbies(state, chat_id):
    """Joinable lobbies for one chat, in catalog order."""
    rows = []
    for spec in GR.GAME_SPECS:
        game = state.get(spec.key, {}).get(str(chat_id))
        if game and game.get("phase") == "lobby":
            rows.append({"key": spec.key, "name": spec.name,
                         "join": spec.join_command,
                         "players": len(game.get("players") or [])})
    return rows


def game_chat_status(key, game):
    """Short status of one game in the current chat."""
    if game is None:
        return "not started here"
    if game.get("phase") == "lobby":
        return f"lobby ({len(game.get('players') or [])} in)"
    if game.get("phase") in ("game_end", "won", "lost") or (
            key == "tornado" and game.get("phase") == "race_end" and not game.get("gp")):
        return "finished - start a new one"
    return "in progress"


def games_text_message(state, chat_id):
    lines = ["🎮 <b>Games you can start:</b>"]
    for key, name, new, join, desc in GR.CATALOG_ROWS:
        game = state.get(key, {}).get(str(chat_id))
        status = game_chat_status(key, game)
        if status.startswith("lobby"):
            status += f" - {join}"
        lines.append(f"• {name} — {new} ({desc}) · {status}")
    lines.append("🟢 <b>Open lobbies in this chat:</b>")
    lobbies = open_lobbies(state, chat_id)
    for lobby in lobbies:
        lines.append(f"• {lobby['name']} — {lobby['players']} in · {lobby['join']}")
    if not lobbies:
        lines.append("none — start one above")
    lines.append("🤖 Add an NPC that plays by itself: tap Add NPC in a lobby, or use /join_npc (Flip 7) / /&lt;game&gt;_join_npc.")
    return "\n".join(lines)


def games_rich_table(cols, rows):
    cells = [[{"text": c, "is_header": True} for c in cols]]
    cells.extend([{"text": c} for c in row] for row in rows)
    return {"type": "table", "cells": cells, "is_bordered": True,
            "is_striped": True, "is_compact": True}


def games_rich_message(state, chat_id):
    """Rich /games catalog using the Castle Combo scorecard table style."""
    rows = []
    for key, name, new, join, _desc in GR.CATALOG_ROWS:
        game = state.get(key, {}).get(str(chat_id))
        status = game_chat_status(key, game)
        if status.startswith("lobby"):
            status += f" - {join}"
        rows.append([name, new, status])
    blocks = [
        {"type": "paragraph", "text": ["🎮 ", {"type": "bold", "text": "Games you can start"}]},
        games_rich_table(["Game", "Start", "In this chat"], rows),
        {"type": "paragraph", "text": ["🟢 ", {"type": "bold", "text": "Open lobbies in this chat"}]},
    ]
    lobbies = open_lobbies(state, chat_id)
    if lobbies:
        blocks.append(games_rich_table(
            ["Game", "Players", "Join"],
            [[l["name"], str(l["players"]), l["join"]] for l in lobbies]))
    else:
        blocks.append({"type": "paragraph",
                       "text": ["No open lobbies here - start one with a command above."]})
    blocks.append({"type": "paragraph",
                   "text": ["🤖 Add an NPC that plays by itself: tap Add NPC in a lobby, "
                            "or use /join_npc (Flip 7) / /<game>_join_npc."]})
    return {"blocks": blocks}


def games_spectate_keyboard(state, chat_id, chat_type="private"):
    """Mini App spectate buttons for games currently in progress here."""
    rows = []
    for key, name, _new, _join, _desc in GR.CATALOG_ROWS:
        game = state.get(key, {}).get(str(chat_id))
        if game_chat_status(key, game) != "in progress":
            continue
        row = web_keyboard(chat_type, chat_id, game=key)
        if not row or not row[0]:
            continue
        btn = dict(row[0][0])
        btn["text"] = f"👁 Spectate {name}"
        rows.append([btn])
    return rows or None


# ---------- State ----------
def load_state():
    s = {key: {} for key in GR.GAME_KEYS}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                s.update(json.load(f))
        except Exception:
            pass
    for key in GR.GAME_KEYS:
        s.setdefault(key, {})
    s.setdefault("tv", {})  # FB-0358 TV rooms (not a Telegram game)
    # FB-0302: legacy NPC seats (negative user_id, no "npc" flag) get
    # the flag so every engine's autoplay recognises them.
    for games in s.values():
        if isinstance(games, dict):
            for g in games.values():
                if isinstance(g, dict):
                    for p in g.get("players") or []:
                        if isinstance(p, dict) and isinstance(p.get("user_id"), int) \
                                and p["user_id"] < 0:
                            p["npc"] = True
    return s


def _state_json_default(o):
    if isinstance(o, set):
        return list(o)
    raise TypeError(f"Object of type {o.__class__.__name__} is not JSON serializable")


def save_state(state):
    import shutil
    if os.path.exists(STATE_FILE):
        shutil.copy2(STATE_FILE, STATE_FILE + ".bak")  # last-good backup
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=1, default=_state_json_default)
    os.replace(tmp, STATE_FILE)


NPC_ID = -1  # legacy sentinel; new NPCs get unique negative user_ids


def _npc_player(user_id=NPC_ID, name="🤖 NPC"):
    return {"user_id": user_id, "name": name, "npc": True}


def _is_npc(player):
    return bool(player.get("npc") or player.get("user_id") == NPC_ID)


def _replay_snapshotter(replay, board_fn, viewer_id):
    """on_step callback for NPC replay ticks: append a board snapshot
    after each NPC action so the Mini App can tick through the turn
    (Yahtzee prototype, 50ce78c). board_fn must be the game's PURE
    board_json (no NPC unstick - frames are taken mid-autoplay, when
    the actor IS the NPC, so the unstick would re-enter autoplay).
    Frames are deepcopied: board_json dicts may reference live game
    structures (pending, log, market cards) that later actions mutate,
    and an earlier frame must not change under the client. Exact
    duplicates are dropped so no tick is a dead frame."""
    def _snap(gg):
        frame = copy.deepcopy(board_fn(gg, viewer_id))
        if not replay or replay[-1] != frame:
            replay.append(frame)
    return _snap


def _attach_replay(resp, replay, board):
    """Add npc_replay to a move response when the NPC sequence is
    worth ticking through (>2 frames; two or fewer is a single-action
    turn - no pause). Guarantees the last frame equals "game": some
    engines transition phase/log after the last NPC action."""
    if len(replay) > 2:
        if board is not None and replay[-1] != board:
            replay.append(board)
        resp["npc_replay"] = replay
    return resp


NPC_MAX = dict(GR.NPC_MAX)
NPC_FULL = dict(GR.NPC_FULL)


def _next_npc_id(g):
    used = {p.get("user_id") for p in g["players"]}
    candidate = NPC_ID
    while candidate in used:
        candidate -= 1
    return candidate


def _next_npc_name(g):
    count = sum(_is_npc(p) for p in g["players"])
    return "🤖 NPC" if count == 0 else f"🤖 NPC {count + 1}"


def _games_npc(uid=NPC_ID, name="🤖 NPC"):
    p = G.new_player(uid, name)
    p["npc"] = True
    return p


def _fliptoons_npc(uid=NPC_ID, name="🤖 NPC"):
    p = _ft_player(uid, name)
    p["npc"] = True
    return p


def _castlecombo_npc(uid=NPC_ID, name="🤖 NPC"):
    p = CC.new_player(uid, name)
    p["npc"] = True
    return p


def _artichokes_npc(uid=NPC_ID, name="🤖 NPC"):
    p = AT.new_player(uid, name)
    p["npc"] = True
    return p


def _fellowship_npc(uid=NPC_ID, name="🤖 NPC"):
    p = FTR.new_player(uid, name)
    p["npc"] = True
    return p


def _blackflag_npc(uid=NPC_ID, name="🤖 NPC"):
    p = BF.new_player(uid, name)
    p["npc"] = True
    return p


NPC_PLAYERS = {
    "games": _games_npc,
    "regicide": lambda uid=NPC_ID, name="🤖 NPC": {**_npc_player(uid, name), "hand": []},
    "odin": lambda uid=NPC_ID, name="🤖 NPC": {**_npc_player(uid, name), "hand": [], "score": O.START_SCORE},
    "leaves": LEAVES_MODULE.npc_player,
    "lsd": lambda uid=NPC_ID, name="🤖 NPC": {**_npc_player(uid, name), "souls": 5, "candle": None,
                                              "in_play": [], "demons": [], "demon_hand": []},
    "spots": lambda uid=NPC_ID, name="🤖 NPC": {**_npc_player(uid, name), "dogs": [], "scored": [], "yard": [], "treats": 1},
    "yahtzee": lambda uid=NPC_ID, name="🤖 NPC": {**_npc_player(uid, name), **Y.new_player(uid, name)},
    "tornado": lambda uid=NPC_ID, name="🤖 NPC": {**_npc_player(uid, name), **TS.new_player(uid, name)},
    "fliptoons": _fliptoons_npc,
    "castlecombo": _castlecombo_npc,
    "artichokes": _artichokes_npc,
    "fellowship": _fellowship_npc,
    "azul": lambda uid=NPC_ID, name="🤖 NPC": {**AZ.new_player(uid, name), **_npc_player(uid, name)},
    "toybattle": lambda uid=NPC_ID, name="🤖 NPC": {**TB.new_player(uid, name), **_npc_player(uid, name)},
    "tokaidoduo": lambda uid=NPC_ID, name="🤖 NPC": {**TD.new_player(uid, name), **_npc_player(uid, name)},
    "altay": lambda uid=NPC_ID, name="🤖 NPC": {**AL.new_player(uid, name), **_npc_player(uid, name)},
    "blackflag": _blackflag_npc,
    "rumblenation": lambda uid=NPC_ID, name="🤖 NPC": {**RN.new_player(uid, name), **_npc_player(uid, name)},
    "fadenfroh": lambda uid=NPC_ID, name="🤖 NPC": {**FD.new_player(uid, name), **_npc_player(uid, name)},
    "popcorn": lambda uid=NPC_ID, name="🤖 NPC": {**PC.new_player(uid, name), **_npc_player(uid, name)},
    "fugu": lambda uid=NPC_ID, name="🤖 NPC": {**FG.new_player(uid, name), **_npc_player(uid, name)},
    "lodge": lambda uid=NPC_ID, name="🤖 NPC": {**LG.npc_player(uid, name), **_npc_player(uid, name)},
    "cafebaras": lambda uid=NPC_ID, name="🤖 NPC": CB.npc_player(uid, name),
    "harvest": lambda uid=NPC_ID, name="🤖 NPC": {**HV.new_player(uid, name), **_npc_player(uid, name)},
    "rivervalleyglassworks": lambda uid=NPC_ID, name="🤖 NPC": {**RV.new_player(uid, name), **_npc_player(uid, name)},
    "knarr": lambda uid=NPC_ID, name="🤖 NPC": {**KN.new_player(uid, name), **_npc_player(uid, name)},
    "agentavenue": lambda uid=NPC_ID, name="🤖 NPC": {**AA.new_player(uid, name), **_npc_player(uid, name)},
    "solstis": lambda uid=NPC_ID, name="🤖 NPC": {**SO.new_player(uid, name), **_npc_player(uid, name)},
    "coffeerush": lambda uid=NPC_ID, name="🤖 NPC": {**CR.new_player(uid, name), **_npc_player(uid, name)},
    "pointsalad": lambda uid=NPC_ID, name="🤖 NPC": {**PS.new_player(uid, name), **_npc_player(uid, name)},
    "forestshuffle": lambda uid=NPC_ID, name="🤖 NPC": {**FS.new_player(uid, name), **_npc_player(uid, name)},
    "potionexplosion": lambda uid=NPC_ID, name="🤖 NPC": {**PE.new_player(uid, name), **_npc_player(uid, name)},
    "thecrew": lambda uid=NPC_ID, name="🤖 NPC": {**TC.new_player(uid, name), **_npc_player(uid, name)},
    "biomos": lambda uid=NPC_ID, name="🤖 NPC": {**BI.new_player(uid, name), **_npc_player(uid, name)},
    "carnuta": lambda uid=NPC_ID, name="🤖 NPC": {**CA.new_player(uid, name), **_npc_player(uid, name)},
    "wanderingtowers": lambda uid=NPC_ID, name="🤖 NPC": {**WT.new_player(uid, name), **_npc_player(uid, name)},
    "resarcana": lambda uid=NPC_ID, name="🤖 NPC": {**RA.new_player(uid, name), **_npc_player(uid, name)},
    "seasaltpaper": lambda uid=NPC_ID, name="🤖 NPC": {**SS.new_player(uid, name), **_npc_player(uid, name)},
    "reforest": lambda uid=NPC_ID, name="🤖 NPC": {**RF.new_player(uid, name), **_npc_player(uid, name)},
    "harmonies": lambda uid=NPC_ID, name="🤖 NPC": {**HM.new_player(uid, name), **_npc_player(uid, name)},
    "parks": lambda uid=NPC_ID, name="🤖 NPC": {**PK.new_player(uid, name), **_npc_player(uid, name)},
    "citadelsduel": lambda uid=NPC_ID, name="🤖 NPC": {**CD.new_player(uid, name), **_npc_player(uid, name)},
    "finca": lambda uid=NPC_ID, name="🤖 NPC": {**FI.new_player(uid, name), **_npc_player(uid, name)},
    "loveletter": lambda uid=NPC_ID, name="🤖 NPC": {**LL.new_player(uid, name), **_npc_player(uid, name)},
    "sevenwondersduel": lambda uid=NPC_ID, name="🤖 NPC": {**SW.new_player(uid, name), **_npc_player(uid, name)},
    "pixies": lambda uid=NPC_ID, name="🤖 NPC": {**PX.new_player(uid, name), **_npc_player(uid, name)},
    "shallowsea": lambda uid=NPC_ID, name="🤖 NPC": {**SH.new_player(uid, name), **_npc_player(uid, name)},
}


def can_add_npc(key, g):
    return g["phase"] == "lobby" and len(g["players"]) < NPC_MAX[key]


def add_npc(key, g):
    """Seat an NPC that plays by itself in a lobby (command or button).
    Returns an error string, or None on success."""
    if not can_add_npc(key, g):
        return NPC_FULL[key] if g["phase"] == "lobby" else "⛔ Game already started."
    uid = _next_npc_id(g)
    name = _next_npc_name(g)
    player = NPC_PLAYERS[key](uid, name)
    player["user_id"] = uid
    player["name"] = name
    player["npc"] = True
    g["players"].append(player)
    return None


def can_remove_player(g):
    """A lobby can lose a player only while it has at least two."""
    return g["phase"] == "lobby" and len(g["players"]) >= 2


def remove_player_rows(prefix, g):
    """FB-0199 (FB-0205): one ➖ button per lobby player, named after the
    player it removes — the button sits next to that player and removes
    only them, from this game's lobby only. No picker step: one tap
    removes that player at once."""
    return [[{"text": f"➖ {p['name']}",
              "callback_data": f"{prefix}:rm:{p['user_id']}"}]
            for p in g["players"]]


def remove_player_from_lobby(g, user_id):
    """Remove a player from a lobby (anyone may do it).
    Returns (removed_name, error) — error is None on success. The last
    player cannot be removed; /cancel closes the lobby instead. If the
    removed player created the lobby, the first remaining player becomes
    creator so creator-gated commands keep working."""
    if g["phase"] != "lobby":
        return None, "⛔ Game already started."
    target = next((p for p in g["players"] if p["user_id"] == user_id), None)
    if target is None:
        return None, "⛔ That player is not in the lobby."
    if len(g["players"]) < 2:
        return None, "⛔ Cannot remove the last player — /cancel closes the lobby instead."
    g["players"].remove(target)
    if g.get("created_by") == user_id and g["players"]:
        g["created_by"] = g["players"][0]["user_id"]
    return target["name"], None


def handle_remove_player(cb, g, prefix, render_fn):
    """Handle <prefix>:rm:<id> taps in a lobby — one tap on a player's
    own ➖ button removes just that player (FB-0205). Anyone may tap
    them. Returns True when the callback was a remove-player one
    (handled)."""
    data = cb.get("data", "")
    parts = data.split(":")
    if len(parts) != 3 or parts[0] != prefix or parts[1] != "rm":
        return False
    try:
        target_id = int(parts[2])
    except ValueError:
        answer_cb(cb["id"], "⛔ Bad player.")
        return True
    name, err = remove_player_from_lobby(g, target_id)
    if err:
        answer_cb(cb["id"], err)
        render_fn(g, [])
        return True
    answer_cb(cb["id"], f"{name} removed")
    render_fn(g, [f"➖ {name} removed from the lobby."])
    return True


def _actor_idx(g, user_id, ref):
    """Index to act as: your own, or the reference player's if it is the
    NPC (anyone may control the NPC)."""
    if _is_npc(g["players"][ref]):
        return ref
    return next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)


# ---------- Orchestration (loops until a human must act) ----------
def end_turn(g, events):
    nxt = G.next_active(g, g["current_index"] + 1)
    if nxt is None:
        G.end_round(g, events)
    else:
        g["current_index"] = nxt


def after_action_resolved(g, events):
    """pending_action just finished (Freeze/SC): queue or resume context."""
    if G.pop_next_action(g, events) == "action":
        if g["flip3"] is None:
            g["pending_action"]["resume"] = g.get("resume_phase", "playing")
        return
    resume = g.get("resume_phase", "playing")
    g["resume_phase"] = None
    if resume == "playing":
        if G.round_over(g):
            G.end_round(g, events)
        else:
            end_turn(g, events)
    else:
        g["phase"] = "dealing"
        advance(g, events)


def advance(g, events):
    """Run dealing / Flip Three / deferred actions until waiting for input."""
    while True:
        if g["pending_action"]:
            # No eligible target (e.g. Second Chance, everyone has one): discard.
            _pa = g["pending_action"]
            _no_choice = (not G.card_options(g, _pa["action"], _pa.get("first"))
                          if _pa.get("step") == "card"
                          else not G.eligible_targets(g, _pa["action"]))
            if _no_choice:
                events.append(f"🗑 {g['pending_action']['action']} discarded - nobody can take it.")
                g["pending_action"] = None
                after_action_resolved(g, events)
                continue
            g["phase"] = g.get("resume_phase") or g["phase"]
            return
        if g["flip3"]:
            outcome = G.run_flip3_step(g, events)
            if outcome == "bust":
                g["flip3"] = None
                if G.round_over(g):
                    G.end_round(g, events)
                elif g.get("resume_phase") == "dealing":
                    g["phase"] = "dealing"
                else:
                    end_turn(g, events)
                return
            if outcome == "flip7":
                G.end_round(g, events)
                return
            if outcome == "done":
                resume = g["flip3"].get("resume", "playing")
                g["resume_phase"] = resume
                if G.finish_flip3(g, events) == "action":
                    g["pending_action"]["resume"] = resume
                    return
                g["resume_phase"] = resume
                after_action_resolved(g, events)
                return
            continue  # next of the 3
        if g["phase"] == "dealing":
            if not g["deal_queue"]:
                g["phase"] = "playing"
                nxt = G.next_active(g, g["dealer_index"])
                g["current_index"] = nxt if nxt is not None else 0
                if nxt is None:
                    G.end_round(g, events)
                return
            idx = g["deal_queue"].pop(0)
            if g["players"][idx]["status"] != "active":
                continue  # frozen before their initial card
            card = G.draw(g)
            if card is None:
                G.end_round(g, events)
                return
            outcome = G.apply_card(g, idx, card, events)
            if outcome == "action":
                g["resume_phase"] = "dealing"
                g["pending_action"]["resume"] = "dealing"
                return
            if outcome == "flip7":
                G.end_round(g, events)
                return
            continue
        return  # playing / lobby / round_end / game_end: wait for input


def do_hit(g, idx, events):
    card = G.draw(g)
    if card is None:
        G.end_round(g, events)
        return
    outcome = G.apply_card(g, idx, card, events)
    if outcome == "action":
        g["resume_phase"] = "playing"
        g["pending_action"]["resume"] = "playing"
    elif outcome == "flip7":
        G.end_round(g, events)
    elif outcome == "bust":
        if G.round_over(g):
            G.end_round(g, events)
        else:
            end_turn(g, events)
    else:  # ok / saved
        end_turn(g, events)


def do_stay(g, idx, events):
    p = g["players"][idx]
    if "zero" in p.get("specials", []):
        events.append(f"0️⃣ {p['name']} holds The Zero - must Hit!")
        return False
    if not (p["numbers"] or p["modifiers"] or p["second_chance"]):
        events.append(f"⛔ {p['name']} has no cards yet - must Hit.")
        return False
    p["status"] = "stayed"
    events.append(f"✅ {p['name']} stays and banks their cards.")
    if G.round_over(g):
        G.end_round(g, events)
    else:
        end_turn(g, events)
    return True


def do_action_choice(g, choice, events):
    """choice: player index (target step) or 'player:token' (card step)."""
    pa = g["pending_action"]
    resume = pa.get("resume") or g.get("resume_phase") or "playing"
    g["resume_phase"] = resume
    if G.is_revenge(g):
        result = G.resolve_pending(g, choice, events)
        if result == "flip7":
            G.end_round(g, events)
            advance(g, events)
            return
        if result == "flip3":
            g["flip3"]["resume"] = resume
            advance(g, events)
            return
        if result == "pending":
            if g["pending_action"] and g["pending_action"].get("resume") is None:
                g["pending_action"]["resume"] = resume
            return
        after_action_resolved(g, events)
        if g["pending_action"] and g["pending_action"].get("resume") is None:
            g["pending_action"]["resume"] = resume
        return
    result = G.resolve_action(g, choice, events)
    if result == "flip3":
        g["flip3"]["resume"] = resume
        advance(g, events)
        return
    after_action_resolved(g, events)
    # after_action_resolved may have returned to dealing/playing or queued
    # another action; if it queued, pending_action is set and advance isn't
    # needed. If it resumed dealing, it already called advance().
    if g["pending_action"] and g["pending_action"].get("resume") is None:
        g["pending_action"]["resume"] = resume


def _flip7_npc_target(g, chooser_idx, action):
    """Who an NPC gives an action card to (FB-0302; Revenge FB-0303)."""
    targets = G.eligible_targets(g, action)
    if not targets:
        return None
    if G.is_revenge(g):
        others = [i for i in targets if i != chooser_idx] or targets
        if action == "Steal":
            return chooser_idx  # steal for itself
        if action in G.REVENGE_MODIFIERS:
            # Hurt the biggest current hand (÷2 hurts most there too).
            return max(others, key=lambda i: G.score_player(g["players"][i]))
        # Just One More / Flip Four: force the player likeliest to bust,
        # unless the NPC itself has almost nothing (Flip Four is free cards).
        me = g["players"][chooser_idx]
        if action == "Flip Four!" and len(me["numbers"]) <= 1 and \
                "zero" not in me.get("specials", []):
            return chooser_idx
        return max(others, key=lambda i: (len(g["players"][i]["numbers"]),
                                          G.score_player(g["players"][i])))
    if action == "Second Chance":
        # Keep it if possible; otherwise protect the biggest pile.
        if chooser_idx in targets:
            return chooser_idx
        return max(targets, key=lambda i: len(g["players"][i]["numbers"]))
    others = [i for i in targets if i != chooser_idx] or targets
    if action == "Freeze":
        # Freeze the opponent banking the most right now.
        return max(others, key=lambda i: G.score_player(g["players"][i]))
    # Flip Three: the opponent with the most unique numbers busts likeliest.
    return max(others, key=lambda i: (len(g["players"][i]["numbers"]),
                                      G.score_player(g["players"][i])))


def _flip7_npc_card_choice(g, chooser_idx):
    """Revenge card-step choice for an NPC: 'player:token' (FB-0303)."""
    pa = g["pending_action"]
    action = pa["action"]
    options = G.card_options(g, action, pa.get("first"))
    if not options:
        return None
    me = g["players"][chooser_idx]

    def card_value(token):
        card = G.token_card(token)
        if card["kind"] == "modifier":
            return -20 if card["value"] == "÷2" else int(card["value"])
        if token == "zero":
            return -15
        if token == "unlucky7":
            return -10
        return card["value"]

    if action == "Steal":
        thief = pa.get("assignee_index", chooser_idx)
        thief_p = g["players"][thief]

        def steal_score(opt):
            owner, token = opt
            card = G.token_card(token)
            if card["kind"] == "number" and card["value"] in thief_p["numbers"] \
                    and not (card["value"] == 13
                             and thief_p["numbers"].count(13) == 1
                             and ("lucky13" in thief_p.get("specials", [])
                                  or token == "lucky13")):
                return -100  # would bust the thief
            if token == "unlucky7" and len(thief_p["numbers"]) > 1:
                return -50
            # Taking a bad modifier off yourself is a win too.
            return card_value(token) + (30 if owner == thief
                                        and card_value(token) < 0 else 0)
        owner, token = max(options, key=steal_score)
        return f"{owner}:{token}"
    if action == "Discard":
        def discard_score(opt):
            owner, token = opt
            # Discard own bad cards, else an opponent's best card.
            return -card_value(token) if owner == chooser_idx \
                else card_value(token)
        owner, token = max(options, key=discard_score)
        return f"{owner}:{token}"
    if action == "Swap":
        first = pa.get("first")
        if not first:
            # Offer up our worst card (Zero / negative modifier / low).
            own = [o for o in options if o[0] == chooser_idx]
            if own:
                owner, token = min(own, key=lambda o: card_value(o[1]))
                return f"{owner}:{token}"
            owner, token = options[0]
            return f"{owner}:{token}"
        # Second card: best card from another player that won't bust us
        # (or, failing that, one that busts its owner with our card).
        first_token = first[1]
        first_card = G.token_card(first_token)

        def swap_score(opt):
            owner, token = opt
            card = G.token_card(token)
            score = card_value(token)
            if card["kind"] == "number" and first[0] == chooser_idx:
                mine = [v for v in me["numbers"]
                        if not (first_card["kind"] == "number"
                                and v == first_card["value"])]
                if card["value"] in mine:
                    score -= 100
            if first_card["kind"] == "number" and \
                    first_card["value"] in g["players"][owner]["numbers"]:
                score += 40  # our card busts them
            return score
        owner, token = max(options, key=swap_score)
        return f"{owner}:{token}"
    owner, token = options[0]
    return f"{owner}:{token}"


def _flip7_npc_hits(g, idx):
    """Hit/Stay heuristic for an NPC (FB-0302)."""
    p = g["players"][idx]
    if "zero" in p.get("specials", []):
        return True  # The Zero forces Hit
    if not (p["numbers"] or p["modifiers"] or p["second_chance"]):
        return True  # must Hit with no cards
    score = G.score_player(p)
    # Lock in a winning total instead of risking the bust.
    if p["total"] + score >= G.WIN_SCORE and all(
            p["total"] + score > q["total"] for q in g["players"] if q is not p):
        return False
    if p["second_chance"]:
        return score < 35  # one duplicate is free
    # Bust odds from visible cards: copies of held numbers still unseen.
    visible = {}
    for q in g["players"]:
        for v in q["numbers"]:
            visible[v] = visible.get(v, 0) + 1
    for c in g.get("aside", []):
        if c["kind"] == "number":
            visible[c["value"]] = visible.get(c["value"], 0) + 1
    dup_left = sum(max(0, (v if v else 1) - visible.get(v, 0))
                   for v in set(p["numbers"]))
    deck_left = max(1, len(g["deck"]))
    bust_p = dup_left / deck_left
    if len(p["numbers"]) >= 6:
        return score < 40  # chase the Flip 7 bonus
    if score >= 30:
        return False
    if score >= 20 and bust_p > 0.22:
        return False
    if score >= 25 and bust_p > 0.12:
        return False
    return True


def flip7_autoplay_npcs(g, events, on_step=None):
    """FB-0302: the NPC plays by itself — resolve NPC action choices and
    Hit/Stay turns until a human must act (or the game ends).

    on_step (NPC replay ticks): opening frame before the first NPC
    action, then after each NPC choice/hit/stay. No callback =
    identical behaviour."""
    opened = False

    def _open():
        nonlocal opened
        if on_step and not opened:
            opened = True
            on_step(g)

    def _after():
        if on_step:
            on_step(g)

    for _ in range(10000):
        if g["pending_action"]:
            chooser = next((i for i, p in enumerate(g["players"])
                            if p["user_id"] == g["pending_action"]["chooser_id"]),
                           None)
            if chooser is None or not _is_npc(g["players"][chooser]):
                return
            _open()
            if g["pending_action"].get("step") == "card":
                target = _flip7_npc_card_choice(g, chooser)
            else:
                target = _flip7_npc_target(g, chooser,
                                           g["pending_action"]["action"])
            if target is None:
                advance(g, events)  # discards it (nobody eligible)
                _after()
                continue
            do_action_choice(g, target, events)
            _after()
            continue
        if g["phase"] == "dealing":
            advance(g, events)
            continue
        if g["phase"] != "playing":
            return
        idx = g["current_index"]
        if not _is_npc(g["players"][idx]):
            return
        _open()
        if _flip7_npc_hits(g, idx):
            do_hit(g, idx, events)
        else:
            do_stay(g, idx, events)
        advance(g, events)
        _after()


def _flip7_npc_must_act(g):
    if g.get("pending_action"):
        chooser = next((p for p in g["players"]
                        if p["user_id"] == g["pending_action"]["chooser_id"]),
                       None)
        return bool(chooser and _is_npc(chooser))
    return (g.get("phase") == "playing" and g.get("players")
            and _is_npc(g["players"][g["current_index"]]))


# ---------- Rendering ----------
def mention(g, user_id):
    """Telegram ping link for a player (tg://user?id= opens their chat)."""
    return f'<a href="tg://user?id={user_id}">{html.escape(G.name_of(g, user_id))}</a>'


def player_mention(g, user_id):
    """Telegram ping link by player name, usable by any game board."""
    name = next((p["name"] for p in g.get("players", []) if p["user_id"] == user_id), "?")
    return f'<a href="tg://user?id={user_id}">{html.escape(name)}</a>'


def creator_cancel_message(g):
    """FB-0357: a refused /<game>_cancel names (and pings) the creator,
    so whoever tried knows who to ask instead of guessing."""
    creator_id = g.get("created_by")
    if creator_id is None and g.get("players"):
        # Altay has no created_by: its creator is players[0] (the same
        # check its /altay_cancel handler makes).
        creator_id = g["players"][0].get("user_id")
    creator = next((p for p in g.get("players", [])
                    if p.get("user_id") == creator_id), None)
    if creator is None:
        return f"⛔ Only the creator can cancel. The creator is user {creator_id}."
    return ("⛔ Only the creator can cancel. "
            f"The creator is {player_mention(g, creator_id)}.")


def turn_ping(g):
    """Who must act now (action chooser, else current player), or None."""
    if g["pending_action"]:
        uid = g["pending_action"]["chooser_id"]
        cp = next((p for p in g["players"] if p["user_id"] == uid), None)
        act = g["pending_action"]["action"]
        if g["pending_action"].get("step") == "card":
            what = {"Steal": "tap a card to steal",
                    "Discard": "tap a card to discard",
                    "Swap": "tap a card to swap"}.get(act, "tap a card")
            if cp and cp.get("npc"):
                return f"❓ 🤖 NPC resolves <b>{act}</b> - it plays by itself!"
            return f"❓ {mention(g, uid)} - <b>{act}</b>: {what} (on the board, or buttons below)"
        if cp and cp.get("npc"):
            return f"❓ 🤖 NPC chooses who gets <b>{act}</b> - it plays by itself!"
        return f"❓ {mention(g, uid)} - choose who gets <b>{act}</b>"
    if g["phase"] == "playing":
        p = g["players"][g["current_index"]]
        if p.get("npc"):
            return "👉 🤖 NPC's turn - it plays by itself!"
        return f"👉 {mention(g, p['user_id'])} - your turn: Hit or Stay?"
    return None


F7_HOW_TO_PLAY_URL = "https://youtu.be/PZcjfZJwx4w?si=-CAUqXc0peWOL5x1"


def keyboard(g):
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join game", "callback_data": "f7:join"}],
              [{"text": ("😈 Revenge: ON (tap for classic)"
                         if G.is_revenge(g) else
                         "😈 Revenge: off (tap for With a Vengeance)"),
                "callback_data": "f7:revenge"}]]
        if can_add_npc("games", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "f7:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("f7", g))
        kb.append([{"text": "🎥 How to play", "url": F7_HOW_TO_PLAY_URL}])
        ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
        wk = web_keyboard(ct, g["chat_id"])
        if wk:
            kb.extend(wk)
        return kb
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    if g["phase"] == "playing" and not g["pending_action"]:
        cur_p = g["players"][g["current_index"]]
        cur = cur_p["name"]
        if "zero" in cur_p.get("specials", []):
            kb = [[{"text": f"🎴 Hit ({cur}) - The Zero forces it",
                    "callback_data": "f7:hit"}]]
        else:
            kb = [[{"text": f"🎴 Hit ({cur})", "callback_data": "f7:hit"},
                   {"text": "✅ Stay", "callback_data": "f7:stay"}]]
        wk = web_keyboard(ct, g["chat_id"])  # HTML button to do actions there
        if wk:
            kb.extend(wk)
        return kb
    if g["pending_action"]:
        kb = []
        pa = g["pending_action"]
        if pa.get("step") == "card":
            for i, token in G.card_options(g, pa["action"], pa.get("first")):
                kb.append([{"text": f"🃏 {g['players'][i]['name']}: "
                                    f"{G.token_label(token)}",
                            "callback_data": f"f7:act:{i}:{token}"}])
        else:
            for i in G.eligible_targets(g, pa["action"]):
                kb.append([{"text": f"➡️ {g['players'][i]['name']}",
                            "callback_data": f"f7:act:{i}"}])
        wk = web_keyboard(ct, g["chat_id"])
        if wk:
            kb.extend(wk)
        return kb or None
    if g["phase"] == "round_end":
        return [[{"text": "▶️ Next round", "callback_data": "f7:next"}]]
    if g["phase"] == "game_end":
        return [[{"text": "🔄 New game", "callback_data": "f7:new"}]]
    return None


def prompt_text(g):
    if g["phase"] == "lobby":
        title = "😈 <b>Flip 7 Revenge lobby</b>" if G.is_revenge(g) \
            else "🎴 <b>Flip 7 lobby</b>"
        return (f"{title} - {len(g['players'])} player(s). "
                f"Friends: /flip7_join, anyone: /flip7_start "
                f"(or use the Mini App). (Official game: 3+ players, first to 200.)")
    if g["pending_action"]:
        return f"{G.board_lines(g)}\n\n{turn_ping(g)}"
    if g["phase"] == "playing":
        return f"{G.board_lines(g)}\n\n{turn_ping(g)}"
    if g["phase"] == "round_end":
        return f"{G.board_lines(g)}\n\nRound scored! Tap Next round when ready."
    if g["phase"] == "game_end":
        w = G.name_of(g, g["winner_id"])
        return f"{G.board_lines(g)}\n\n🏆 <b>{w} wins!</b> Tap New game to play again."
    return G.board_lines(g)


def render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    if events is None:
        events = []
    if g["phase"] == "dealing":  # auto-next: deal the new round right away
        advance(g, events)
    # FB-0302: the NPC plays by itself — resolve its choices/turns
    # before posting the board (harvest/knarr pattern).
    if replay is None:
        flip7_autoplay_npcs(g, events)
    else:
        flip7_autoplay_npcs(g, events, on_step=_replay_snapshotter(
            replay, _board_json, viewer_id))
    text = prompt_text(g)
    kb = keyboard(g)
    if events:
        # One fresh message per turn: events + board + ping + buttons, so
        # the LAST message always carries the HTML/action buttons (and the
        # ping notifies). Old board message is deleted to keep chat clean.
        lines = [html.escape(e) for e in events]
        ping = turn_ping(g)
        if ping:
            lines.append(ping)
        r = send_board(g, "games", "\n".join(lines) + "\n\n" + text, kb)
        if r.get("ok"):
            old = g.get("board_message_id")
            g["board_message_id"] = r["result"]["message_id"]
            if old:
                api("deleteMessage", chat_id=chat_id, message_id=old)
        return
    if g.get("board_message_id") and g.get("phase") != "lobby":
        r = edit(chat_id, g["board_message_id"], text, kb)
        if r.get("ok"):
            return
    r = send_board(g, "games", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


# ---------- Regicide (co-op, same bot, separate state) ----------
REGICIDE_RULES = """⚔️ <b>Regicide</b> (co-op, 2-4 players): defeat 12 royals (Jacks→Queens→Kings).
Castle: J atk10/hp20, Q 15/30, K 20/40. Tavern: 2-10+Aces(+Jesters by player count).
Hand limit 7/6/5 (2/3/4 players). Turn: play card(s) → suit power → damage → suffer discard.
Play: single card, same-number combo ≤10, or Ace+one card. Jester alone: cancel immunity, no attack, pick next.
♥ heal from discard under Tavern · ♦ draw · ♣ double damage · ♠ shield (cumulative).
Enemy immune to its own suit. Kill exact → royal goes on Tavern top as ally (J=10/Q=15/K=20).
Enemy attack: discard cards ≥ attack or team loses. Yield: skip (not if all just yielded).
Win: defeat last King. Hands are private - only played cards are public (/regicide_play reveals only the played card)."""


def rg_get(state, chat_id):
    return state.setdefault("regicide", {}).get(str(chat_id))


def rg_board_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(html.escape(p["name"]) for p in g["players"])
        return (f"⚔️ <b>Regicide lobby</b> - {len(g['players'])}/4 players: {names}\n"
                f"Anyone: /regicide_join, /regicide_start (needs 2+)")
    e = g["enemy"]
    if e:
        atk, hp = R.enemy_stats(g)
        head = (f"⚔️ <b>Regicide</b> vs <b>{R.card_str(e)}</b> atk {atk} hp {hp} "
                f"(damage {g['enemy_damage']}, shield {g['spade_shield']}, effective atk {R.effective_attack(g)})"
                f"{' (immunity cancelled)' if g['immune_off'] else ' (immune: ' + e['suit'] + ')'}")
    elif g["phase"] == "won":
        head = "🏆 Regicide WON - all 12 royals defeated!"
    else:
        head = "💀 Regicide LOST."
    # Castle suits are hidden (face-down): only rank order/counts are public.
    from collections import Counter
    counts = Counter(c["rank"] for c in g["castle"])
    castle_list = ", ".join(
        f"{r}×{counts[r]} ({R.ROYAL[r][0]}/{R.ROYAL[r][1]})"
        for r in ("J", "Q", "K") if counts.get(r)) or "-"
    lines = [head,
             f"Tavern {len(g['tavern'])} · Castle {len(g['castle'])} · Discard {len(g['discard'])} · Kills {g['kills']}/12",
             f"Castle (atk/hp each): {castle_list}",
             f"Played vs enemy: {' '.join(R.card_str(c) for c in g['played']) or '-'}"]
    for i, p in enumerate(g["players"]):
        turn = " 👈" if i == g["current_index"] and g["phase"] in ("playing", "discard") else ""
        lines.append(f"• {html.escape(p['name'])}: hand {len(p['hand'])}{turn}")
    return "\n".join(lines)


RG_HOW_TO_PLAY_URL = "https://youtu.be/l2MhBVsfxr0?si=KjuojBZisaPyrAoT"


def rg_keyboard(g):
    if g["phase"] in ("won", "lost"):
        return [[{"text": "🔄 Rematch!", "callback_data": "rg:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="regicide")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Regicide", "callback_data": "rg:join"}]]
        if can_add_npc("regicide", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "rg:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("rg", g))
        kb.append([{"text": "🎥 How to play", "url": RG_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    cur = g["players"][g["current_index"]] if g["players"] else None
    if g["phase"] == "playing" and cur:
        kb.append([{"text": "⏭ Yield", "callback_data": "rg:yield"}])
    if g["phase"] == "jester_next":
        for i, p in enumerate(g["players"]):
            kb.append([{"text": f"🎯 Next: {p['name']}", "callback_data": f"rg:next:{i}"}])
    if wk:
        kb.extend(wk)
    return kb or None


def rg_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    events = events if events is not None else []
    if replay is None:
        R.autoplay_npcs(g, events)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        R.autoplay_npcs(g, events, on_step=_replay_snapshotter(
            replay, _rg_board_json, viewer_id))
    lines = [html.escape(e) for e in events]
    # ping player to act
    ping = None
    if g["phase"] in ("playing", "discard") and g["players"]:
        p = g["players"][g["current_index"]]
        ping = ("🤖 NPC is playing by itself…"
                if p.get("npc") else f"👉 {mention_rg(g, p['user_id'])} - your turn")
        if g["phase"] == "discard" and not p.get("npc"):
            ping += f" (discard ≥{g.get('discard_needed', 0)}, done {g.get('discard_total', 0)})"
    if g["phase"] == "jester_next" and g.get("jester_player") is not None:
        _jp = g['players'][g['jester_player']]
        ping = ("🎯 🤖 NPC picks who goes next by itself…"
                if _jp.get("npc") else f"🎯 {mention_rg(g, _jp['user_id'])} - pick who goes next")
    if ping:
        lines.append(ping)
    text = "\n".join(lines + [rg_board_text(g)]) if lines else rg_board_text(g)
    kb = rg_keyboard(g)
    r = send_board(g, "regicide", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def mention_rg(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(R.name_of_rg(g, user_id))}</a>'


def parse_card(token):
    token = token.strip()
    if token.lower() in ("joker", "jester", "j"):
        return {"suit": "Joker", "rank": "Jester"}
    suitmap = {"h": "♥", "d": "♦", "c": "♣", "s": "♠", "♥": "♥", "♦": "♦", "♣": "♣", "♠": "♠"}
    suit = suitmap.get(token[-1].lower())
    rank = token[:-1].upper()
    if rank == "A":
        rank = "A"
    if suit is None or rank not in R.RANKS:
        return None
    return {"suit": suit, "rank": rank}


def rg_take_cards(g, idx, cards):
    """Remove cards from hand; returns (removed, error)."""
    hand = g["players"][idx]["hand"]
    removed = []
    for c in cards:
        match = next((h for h in hand if h["suit"] == c["suit"] and h["rank"] == c["rank"]), None)
        if match is None:
            for r in removed:
                hand.append(r)
            return [], f"you don't have {R.card_str(c)}"
        hand.remove(match)
        removed.append(match)
    return removed, None


def handle_regicide(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = rg_get(state, chat_id)
    if cmd == "/regicide_rules":
        send(chat_id, REGICIDE_RULES)
        return True
    if cmd == "/regicide":
        if not g:
            name = msg.get("from", {}).get("first_name") or "Player"
            g = R.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("regicide", {})[str(chat_id)] = g
            rg_render(g, [f"⚔️ Regicide game created by {name}!"])
        else:
            rg_render(g)
        return True
    if not g:
        send(chat_id, "No Regicide game here yet - send /regicide to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/regicide_join_npc":
        err = add_npc("regicide", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined - it plays by itself!")
            rg_render(g)
        return True
    if cmd == "/regicide_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= 4:
            send(chat_id, "⛔ Regicide is 2-4 players (full).")
        else:
            g["players"].append({"user_id": uid, "name": msg.get("from", {}).get("first_name") or "Player", "hand": []})
            send(chat_id, f"🙋 <b>{name}</b> joined Regicide ({len(g['players'])} players).")
            rg_render(g)
        return True
    if cmd == "/regicide_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 players.")
        else:
            ev = []
            err = R.start_game(g, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                rg_render(g, ev)
        return True
    if cmd == "/regicide_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["regicide"][str(chat_id)]
            send(chat_id, "🗑 Regicide game cancelled.")
        return True
    if cmd in ("/regicide_play", "/regicide_discard", "/regicide_yield", "/regicide_score"):
        idx = _actor_idx(g, uid, g["current_index"])
        if idx is None:
            send(chat_id, "⛔ You're not in this Regicide game - /regicide_join in lobby.")
            return True
        ev = []
        if cmd == "/regicide_score":
            rg_render(g, ["📊 Regicide board:"])
            return True
        if cmd == "/regicide_yield":
            err = R.yield_turn(g, idx, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                rg_render(g, ev)
            return True
        parts = text.split()[1:]
        if not parts:
            if (cmd == "/regicide_discard" and g["phase"] == "discard"
                    and not g["players"][idx]["hand"]):
                err = R.discard_cards(g, idx, [], ev)
                if err:
                    send(chat_id, f"⛔ {err}")
                else:
                    rg_render(g, ev)
                return True
            send(chat_id, "Usage: /regicide_play 7h  (or 10s, A♠, joker) - played card becomes public; use Mini App for private selection.")
            return True
        cards = [parse_card(t) for t in parts]
        if any(c is None for c in cards):
            send(chat_id, "⛔ Bad card notation - use e.g. 7h, 10s, A♠, joker.")
            return True
        removed, err = rg_take_cards(g, idx, cards)
        if err:
            send(chat_id, f"⛔ {err}")
            return True
        if cmd == "/regicide_play":
            err = R.play_cards(g, idx, removed, ev)
        else:
            err = R.discard_cards(g, idx, removed, ev)
        if err:
            for r in removed:
                g["players"][idx]["hand"].append(r)
            send(chat_id, f"⛔ {err}")
        else:
            rg_render(g, ev)
        return True
    return False


# ---------- Odin (ladder-climbing card shedding, private hands) ----------
ODIN_RULES = """🛡️ <b>Odin rules</b> (Helvetiq, 2-6 players): shed your hand fastest, first to 0 wins.
Deck 54 = numbers 1-9 in 6 colours (blue/red/pink/green/black/orange); with 2 players 2 colours are removed. Deal 9 each.
• <b>Lead</b> a round with 1 card — or all your hand if it is a single colour/number (that ends the hand).
• <b>Respond</b> with the same number of cards as the table, or one more, as a same-colour or same-number set. The set's digits sorted high→low form its number (6+3 blue = 63) and must beat the table.
• After playing (unless you go out), <b>take 1 card</b> from the previous set; the rest are discarded.
• <b>Pass</b> any time (you can play again next turn). When everyone else has passed, the table is discarded and the last player leads a new round.
• Going out ends the hand immediately (no pickup). Everyone starts at 15 points and subtracts 1 per card left in hand at the end of each hand — first to 0 wins (ties share victory).
Card notation: <code>6b</code> = 6 blue, <code>3o</code> = 3 orange, <code>8k</code> = 8 black (b/r/p/g/k/o)."""


def odin_get(state, chat_id):
    return state.setdefault("odin", {}).get(str(chat_id))


def odin_board_text(g):
    if g["phase"] == "lobby":
        return (f"🛡️ <b>Odin lobby</b> - {len(g['players'])} player(s). "
                f"Friends: /odin_join, anyone: /odin_start")
    if g["phase"] == "game_end":
        w = ", ".join(g["players"][i]["name"] for i in g["winners"])
        scores = " · ".join(f"{p['name']} {p['score']}" for p in g["players"])
        return f"🏆 <b>Odin game over</b> - first to 0 wins: <b>{html.escape(w)}</b>\nScores: {scores}"
    lines = [f"🛡️ <b>Odin</b> - Hand {g.get('hand_no', 1)} · Table: "
             + (f"{g['table_value']} ({' '.join(O.card_str(c) for c in g['table'])})"
                if g["table"] else "- (lead)")]
    if g["phase"] == "pickup":
        pk = g["players"][g["pickup_player"]]
        lines.append(f"✋ {html.escape(pk['name'])} just played "
                     f"{O.set_value(g['pending_play'])} - take 1 from: "
                     f"{' '.join(O.card_str(c) for c in g['table'])}")
    lines.append(f"Deck {len(g['deck'])} · Discard {len(g['discard'])}")
    for i, p in enumerate(g["players"]):
        turn = " 👈" if i == g["current_index"] and g["phase"] == "playing" else ""
        lines.append(f"• {html.escape(p['name'])}: hand {len(p['hand'])} · score {p['score']}{turn}")
    return "\n".join(lines)


ODIN_HOW_TO_PLAY_URL = "https://youtu.be/c4Mufd5xY3Q?si=KmjD-GRMoGB2_Wve"


def odin_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "od:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="odin")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Odin", "callback_data": "od:join"}]]
        if can_add_npc("odin", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "od:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("od", g))
        kb.append([{"text": "🎥 How to play", "url": ODIN_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    if g["phase"] == "playing" and g["table"]:
        kb.append([{"text": "⏭ Pass", "callback_data": "od:pass"}])
    if g["phase"] == "pickup":
        for c in g["table"]:
            kb.append([{"text": f"✋ Take {O.card_str(c)}",
                        "callback_data": f"od:pickup:{c['suit']}:{c['rank']}"}])
    if wk:
        kb.extend(wk)
    return kb or None


def odin_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    events = events if events is not None else []
    if replay is None:
        O.autoplay_npcs(g, events)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        O.autoplay_npcs(g, events, on_step=_replay_snapshotter(
            replay, _odin_board_json, viewer_id))
    lines = [html.escape(e) for e in events]
    ping = None
    if g["players"] and g["phase"] in ("playing", "pickup"):
        who = g["pickup_player"] if g["phase"] == "pickup" else g["current_index"]
        p = g["players"][who]
        ping = ("🤖 NPC is playing by itself…" if p.get("npc")
                else f"👉 {odin_mention(g, p['user_id'])} - " + (
            "take 1 card from the previous set" if g["phase"] == "pickup" else "your turn"))
    if ping:
        lines.append(ping)
    text = "\n".join(lines + [odin_board_text(g)]) if lines else odin_board_text(g)
    kb = odin_keyboard(g)
    r = send_board(g, "odin", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def odin_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(O.name_of(g, user_id))}</a>'


ODIN_SUIT_LETTER = {"b": "blue", "r": "red", "p": "pink", "g": "green", "k": "black", "o": "orange"}


def parse_odin_card(token):
    token = token.strip().lower()
    if len(token) < 2 or not token[0].isdigit():
        return None
    rank, rest = int(token[0]), token[1:]
    suit = ODIN_SUIT_LETTER.get(rest) or (rest if rest in O.SUITS else None)
    return {"suit": suit, "rank": rank} if suit and rank in O.RANKS else None


def odin_take_cards(g, idx, cards):
    """Remove cards from hand; returns (removed, error)."""
    hand = g["players"][idx]["hand"]
    removed = []
    for c in cards:
        match = next((h for h in hand if h["suit"] == c["suit"] and h["rank"] == c["rank"]), None)
        if match is None:
            for r in removed:
                hand.append(r)
            return [], f"you don't have {O.card_str(c)}"
        hand.remove(match)
        removed.append(match)
    return removed, None


def handle_odin(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = odin_get(state, chat_id)
    if cmd == "/odin_rules":
        send(chat_id, ODIN_RULES)
        return True
    if cmd == "/odin":
        if not g:
            name = msg.get("from", {}).get("first_name") or "Player"
            g = O.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("odin", {})[str(chat_id)] = g
            odin_render(g, [f"🛡️ Odin game created by {name}!"])
        else:
            odin_render(g)
        return True
    if not g:
        send(chat_id, "No Odin game here yet - send /odin to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/odin_join_npc":
        err = add_npc("odin", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined - it plays by itself!")
            odin_render(g)
        return True
    if cmd == "/odin_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= 6:
            send(chat_id, "⛔ Odin is 2-6 players (full).")
        else:
            g["players"].append({"user_id": uid, "name": msg.get("from", {}).get("first_name") or "Player", "hand": [], "score": O.START_SCORE})
            send(chat_id, f"🙋 <b>{name}</b> joined Odin ({len(g['players'])} players).")
            odin_render(g)
        return True
    if cmd == "/odin_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 players.")
        else:
            ev = []
            err = O.start_game(g, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                odin_render(g, ev)
        return True
    if cmd == "/odin_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["odin"][str(chat_id)]
            send(chat_id, "🗑 Odin game cancelled.")
        return True
    if cmd == "/odin_score":
        odin_render(g)
        return True
    if cmd == "/odin_pass":
        idx = _actor_idx(g, uid, g["current_index"])
        if idx is None:
            send(chat_id, "⛔ You're not in this Odin game - /odin_join in lobby.")
            return True
        ev = []
        err = O.pass_turn(g, idx, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            odin_render(g, ev)
        return True
    if cmd in ("/odin_play", "/odin_pickup"):
        _ref = g["pickup_player"] if cmd == "/odin_pickup" and g.get("pickup_player") is not None else g["current_index"]
        idx = _actor_idx(g, uid, _ref)
        if idx is None:
            send(chat_id, "⛔ You're not in this Odin game - /odin_join in lobby.")
            return True
        parts = text.split()[1:]
        if cmd == "/odin_pickup":
            if len(parts) != 1 or parse_odin_card(parts[0]) is None:
                send(chat_id, "Usage: /odin_pickup 6b  (or tap a Take button)")
                return True
            ev = []
            err = O.choose_pickup(g, idx, parse_odin_card(parts[0]), ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                odin_render(g, ev)
            return True
        if not parts:
            send(chat_id, "Usage: /odin_play 6b 3b  (cards you play; notation: number+colour letter, e.g. 6b = 6 blue)")
            return True
        cards = [parse_odin_card(t) for t in parts]
        if any(c is None for c in cards):
            send(chat_id, "⛔ Bad card notation - use e.g. 6b, 3o, 8k (number + colour letter b/r/p/g/k/o).")
            return True
        removed, err = odin_take_cards(g, idx, cards)
        if err:
            send(chat_id, f"⛔ {err}")
            return True
        ev = []
        err = O.play_cards(g, idx, removed, ev)
        if err:
            g["players"][idx]["hand"].extend(removed)
            send(chat_id, f"⛔ {err}")
        else:
            odin_render(g, ev)
        return True
    return False



# ---------- 13 Leaves (I'm Out style) ----------
LEAVES_RULES = LEAVES_MODULE.rules()


def leaves_get(state, chat_id):
    return state.setdefault("leaves", {}).get(str(chat_id))


def leaves_board_text(g):
    if g.get("phase") == "lobby":
        return f"🍃 <b>13 Leaves lobby</b> - {len(g['players'])} player(s). Friends: /leaves_join, anyone: /leaves_start"
    if g.get("phase") == "game_end":
        w = next((p["name"] for p in g["players"] if p["user_id"] == g.get("winner_id")), "?")
        return f"🏆 <b>13 Leaves</b> - winner: <b>{html.escape(w)}</b>"
    row = g.get("row") or []
    row_s = " · ".join([f"{s['value']}×{s['count']}" for s in row]) if row else "(empty, lead any set)"
    lines = [f"🍃 <b>13 Leaves</b> — row: {row_s}"]
    for i, p in enumerate(g["players"]):
        mark = " 👈" if i == g.get("current_index") and g.get("phase") == "playing" else ""
        passed = " (passed)" if p["user_id"] in (g.get("passed") or set()) else ""
        lines.append(f"• {html.escape(p['name'])}: {len(p['hand'])} cards{passed}{mark}")
    return "\n".join(lines)


LEAVES_HOW_TO_PLAY_URL = "https://youtu.be/s_pJ2p1Zjew?si=nIVNTKu1QTiW4j6S"


def leaves_keyboard(g):
    if g.get("phase") == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "lv:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="leaves")
    if g.get("phase") == "lobby":
        kb = [[{"text": "🙋 Join 13 Leaves", "callback_data": "lv:join"}]]
        if can_add_npc("leaves", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "lv:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("lv", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "lv:start"}])
        kb.append([{"text": "🎥 How to play", "url": LEAVES_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    if g.get("phase") == "playing":
        row = g.get("row") or []
        if row:
            # one button per stack to take from (1..len)
            for i, sst in enumerate(row):
                kb.append([{"text": f"⏭ Pass (take {sst['value']} from #{i+1})", "callback_data": f"lv:pass{i}"}])
        else:
            kb.append([{"text": "⏭ Pass", "callback_data": "lv:pass"}])
    if wk:
        kb.extend(wk)
    return kb or None


def leaves_render(g, events=None, replay=None, viewer_id=None):
    events = events if events is not None else []
    if replay is None:
        LEAVES_MODULE.autoplay_npcs(g, events)  # FB-0302
    else:
        LEAVES_MODULE.autoplay_npcs(
            g, events, on_step=_replay_snapshotter(
                replay, LEAVES_MODULE.board_json, viewer_id))
    lines = [html.escape(e) for e in events]
    if g.get("players") and g.get("phase") == "playing":
        cur = g["players"][g["current_index"]]
        ping = "🤖 NPC is playing by itself…" if cur.get("npc") else f"👉 {player_mention(g, cur['user_id'])} - your turn"
        lines.append(ping)
    text = "\n".join(lines + [leaves_board_text(g)]) if lines else leaves_board_text(g)
    kb = leaves_keyboard(g)
    r = send_board(g, "leaves", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def handle_leaves(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = leaves_get(state, chat_id)
    if cmd == "/leaves_rules":
        send(chat_id, LEAVES_RULES)
        return True
    if cmd == "/leaves":
        if not g:
            g = LEAVES_MODULE.new_game(chat_id, uid, msg.get("from", {}).get("first_name") or "Player")
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("leaves", {})[str(chat_id)] = g
            leaves_render(g, [f"🍃 13 Leaves created by {name}!"])
        else:
            leaves_render(g)
        return True
    if not g:
        send(chat_id, "No 13 Leaves game here - send /leaves to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/leaves_join_npc":
        err = add_npc("leaves", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined!")
            leaves_render(g)
        return True
    if cmd == "/leaves_join":
        if g.get("phase") != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= GR.GAMES_BY_KEY["leaves"].max_players:
            send(chat_id, GR.NPC_FULL["leaves"])
        else:
            g["players"].append(LEAVES_MODULE.new_player(uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined ({len(g['players'])}).")
            leaves_render(g)
        return True
    if cmd == "/leaves_start":
        if g.get("phase") != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < GR.GAMES_BY_KEY["leaves"].min_players:
            send(chat_id, f"⛔ Need at least {GR.GAMES_BY_KEY['leaves'].min_players} players.")
        else:
            ev = []
            err = LEAVES_MODULE.start_game(g, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                LEAVES_MODULE.autoplay_npcs(g, ev)
                leaves_render(g, ev)
        return True
    if cmd == "/leaves_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["leaves"][str(chat_id)]
            send(chat_id, "🗑 13 Leaves cancelled.")
        return True
    if cmd == "/leaves_pass":
        idx = _actor_idx(g, uid, g["current_index"])
        if idx is None:
            send(chat_id, "⛔ Not in this game.")
            return True
        parts = text.split()[1:]
        take_index = None
        if parts:
            try:
                take_index = int(parts[0]) - 1
            except Exception:
                send(chat_id, "Usage: /leaves_pass [row_stack_number] (1 = leftmost).")
                return True
        ev = []
        err = LEAVES_MODULE.pass_turn(g, idx, ev, take_index=take_index)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            LEAVES_MODULE.autoplay_npcs(g, ev)
            leaves_render(g, ev)
        return True
    if cmd == "/leaves_play":
        idx = _actor_idx(g, uid, g["current_index"])
        if idx is None:
            send(chat_id, "⛔ Not in this game.")
            return True
        parts = text.split()[1:]
        if len(parts) < 2:
            send(chat_id, "Usage: /leaves_play <value> <count>  e.g. /leaves_play 5 2")
            return True
        try:
            val = int(parts[0]); cnt = int(parts[1])
        except Exception:
            send(chat_id, "Usage: /leaves_play <value> <count>")
            return True
        ev = []
        err = LEAVES_MODULE.play(g, idx, val, cnt, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            LEAVES_MODULE.autoplay_npcs(g, ev)
            leaves_render(g, ev)
        return True
    return False


def handle_leaves_callback(state, cb, chat_id, uid):
    data = cb.get("data", "")
    parts = data.split(":")
    g = leaves_get(state, chat_id)
    if not g:
        return answer_cb(cb["id"], "No 13 Leaves game here.")
    if handle_remove_player(cb, g, "lv", leaves_render):
        save_state(state)
        return
    if parts == ["lv", "join"]:
        if g["phase"] != "lobby":
            return answer_cb(cb["id"], "Game already started.")
        if any(p["user_id"] == uid for p in g["players"]):
            return answer_cb(cb["id"], "Already in!")
        if len(g["players"]) >= GR.GAMES_BY_KEY["leaves"].max_players:
            return answer_cb(cb["id"], "Full.")
        name = cb["from"].get("first_name") or "Player"
        g["players"].append(LEAVES_MODULE.new_player(uid, name))
        leaves_render(g, [f"🙋 {name} joined."])
        save_state(state)
        return answer_cb(cb["id"], "Joined!")
    if parts == ["lv", "start"]:
        if g["phase"] != "lobby":
            return answer_cb(cb["id"], "Already started.")
        if len(g["players"]) < GR.GAMES_BY_KEY["leaves"].min_players:
            return answer_cb(cb["id"], "Need >=3 players.")
        ev = []
        err = LEAVES_MODULE.start_game(g, ev)
        if err:
            return answer_cb(cb["id"], err)
        LEAVES_MODULE.autoplay_npcs(g, ev)
        leaves_render(g, ev)
        save_state(state)
        return answer_cb(cb["id"], "Started!")
    if parts[0] == "lv" and len(parts) == 2 and parts[1].startswith("pass"):
        idx = _actor_idx(g, uid, g.get("current_index", 0))
        if idx is None:
            return answer_cb(cb["id"], "Not in game.")
        take_index = None
        if parts[1] != "pass":
            try:
                take_index = int(parts[1][4:])
            except ValueError:
                take_index = None
        ev = []
        err = LEAVES_MODULE.apply_action(g, idx, "pass", {"take_index": take_index}, ev)
        if err:
            return answer_cb(cb["id"], err)
        LEAVES_MODULE.autoplay_npcs(g, ev)
        leaves_render(g, ev)
        save_state(state)
        return answer_cb(cb["id"], "Passed.")
    if parts == ["lv", "rematch"]:
        ev, err = rematch_game(state, "leaves", chat_id, uid)
        answer_cb(cb["id"], err or "Rematch!")
        if not err:
            save_state(state)
        return
    return answer_cb(cb["id"], "Unknown button.")


# ---------- The Fellowship of the Ring (cooperative trick-taking) ----------
FTR_RULES = """💍 <b>Fellowship of the Ring rules</b> (short):
• 2–4 players, 18 chapters. Shuffle 37 cards (Hills/Mountains/Forests/Shadows 1–8, Rings 1–5). Turn one face-up as the <b>lost card</b> (never the 1 of Rings), deal 12 each (2–3p) or 9 each (4p). Whoever holds the <b>1 of Rings</b> is Frodo and leads; the One Ring cannot be exchanged.
• Follow the lead suit; highest rank of that suit wins the trick. Rings cannot be led until someone plays a Ring off-suit (or Rings is your only suit). When you play the <b>1 of Rings</b> you may choose to win the trick — it must still follow suit.
• Start to Frodo's left: characters with a 🔨 perform setup (draw the lost card, draw a threat, or exchange one card). Exchange targets choose the card passed back.
• Each character has a goal (win N tricks, win Rings, win the last trick, avoid a threat number, etc.). Win a round only if <b>every chosen character</b> succeeds. Short chapters end when all goals are met; long chapters repeat rounds until all roster goals are met or fail and retry.
• Commands: <code>/fotr_chapter N</code>, <code>/fotr_choose key</code>, <code>/fotr_exchange CARD TARGET</code>, <code>/fotr_back CARD</code>, <code>/fotr_play CARD</code>, <code>/fotr_ring yes|no</code>, <code>/fotr_retry</code>, <code>/fotr_next</code>.
• Later chapter rosters/goals are simplified approximations of the printed campaign."""


def fotr_get(state, chat_id):
    return state.setdefault("fellowship", {}).get(str(chat_id))


def fotr_actor(g, uid, ref):
    """Only the referenced seat (or anyone controlling the NPC) may act."""
    if ref is None or not (0 <= ref < len(g["players"])):
        return None
    p = g["players"][ref]
    if p.get("npc"):
        return ref
    return ref if p["user_id"] == uid else None


def fotr_apply(g, uid, action, params=None, on_step=None):
    """Apply one Fellowship action. Returns (events, error)."""
    params = params or {}
    ev = []

    def want_int(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    if action == "join":
        if g.get("phase") != "lobby":
            return ev, "game already started"
        if any(p["user_id"] == uid for p in g["players"]):
            return ev, None
        if len(g["players"]) >= FTR.MAX_PLAYERS:
            return ev, f"Fellowship is {FTR.MIN_PLAYERS}-{FTR.MAX_PLAYERS} players (full)."
        g["players"].append(FTR.new_player(uid, params.get("name") or "Player"))
        ev.append(f"🙋 {html.escape(params.get('name') or 'Player')} joined.")
        return ev, None
    if action == "npc":
        err = add_npc("fellowship", g)
        if not err:
            ev.append("🤖 NPC joined - it plays by itself!")
        return ev, err
    if action == "start":
        err = FTR.start_game(g, ev, params.get("chapter"), on_step=on_step)
        return ev, err
    if action == "chapter":
        err = FTR.set_chapter(g, params.get("chapter"), ev)
        return ev, err
    if action == "choose":
        idx = fotr_actor(g, uid, FTR.selection_actor(g))
        if idx is None:
            return ev, "not your turn to choose"
        err = FTR.choose_character(g, idx, params.get("character") or params.get("key"), ev, on_step=on_step)
        return ev, err
    if action == "out":
        idx = fotr_actor(g, uid, FTR.pending_actor(g))
        if idx is None:
            return ev, "not your exchange"
        target = want_int(params.get("target"))
        if target is None:
            return ev, "bad exchange target"
        err = FTR.exchange_cards(g, idx, params.get("card"), target, ev)
        return ev, err
    if action == "back":
        idx = fotr_actor(g, uid, FTR.pending_actor(g))
        if idx is None:
            return ev, "not your exchange"
        err = FTR.exchange_back(g, idx, params.get("card"), ev, on_step=on_step)
        return ev, err
    if action == "play":
        idx = fotr_actor(g, uid, g.get("current"))
        if idx is None:
            return ev, "not your turn"
        err = FTR.play_card(g, idx, params.get("card"), ev, on_step=on_step)
        return ev, err
    if action == "ring":
        idx = fotr_actor(g, uid, FTR.pending_actor(g))
        if idx is None:
            return ev, "no Ring choice for you"
        use_it = params.get("use")
        if isinstance(use_it, str):
            use_it = use_it.lower() in ("1", "yes", "y", "true", "on")
        err = FTR.ring_choice(g, idx, bool(use_it), ev, on_step=on_step)
        return ev, err
    if action == "retry":
        err = FTR.retry_round(g, ev, on_step=on_step)
        return ev, err
    if action == "restart":
        err = FTR.restart_chapter(g, ev, on_step=on_step)
        return ev, err
    if action == "next":
        err = FTR.next_chapter(g, ev)
        return ev, err
    return ev, "unknown action"


def fotr_board_text(g):
    title = FTR.chapter_name(g["chapter"])
    ch = FTR.chapter(g["chapter"])
    head = f"💍 <b>Fellowship</b> — {html.escape(title)} · round {g.get('round', 1)}"
    if ch:
        head += f" · {html.escape(ch['victory'])}"
    lines = [head]
    for i, p in enumerate(g["players"]):
        mark = ""
        if i == g.get("ring_holder"):
            mark += " 💍"
        if i == FTR.current_player(g) and g.get("phase") not in ("lobby", "game_end"):
            mark += " 👈"
        chname = FTR.CHARACTERS.get(p["character"], {}).get("name", "?")
        lines.append(f"• {html.escape(p['name'])} — {html.escape(chname)} · {len(p['hand'])} cards{mark}")
    phase = g.get("phase")
    if phase == "lobby":
        lines.append(f"🪑 Lobby ({len(g['players'])}/{FTR.MAX_PLAYERS}). /fotr_join, /fotr_join_npc, /fotr_start [chapter].")
        lines.append(f"📖 Now: {html.escape(title)}. /fotr_chapter N to choose another chapter.")
    elif phase == "choosing":
        opts = FTR.available_characters(g)
        lines.append("🎭 Choose your character: " + ", ".join(
            f"<code>{c}</code> {html.escape(FTR.CHARACTERS[c]['name'])}" for c in opts))
    elif phase == "setup":
        pend = g.get("pending") or {}
        if pend.get("kind") == "exchange_out":
            lines.append(f"🔨 Exchange one card with {html.escape(g['players'][pend['targets'][0]]['name'])} (or choose a target), then they pass one back.")
        elif pend.get("kind") == "exchange_in":
            lines.append("🔨 Pass a card back to complete the exchange (the same card is allowed).")
        else:
            lines.append("🔨 Setup actions in progress...")
    elif phase == "playing":
        trick = g.get("trick")
        lead = f"lead {html.escape(trick['suit'])}" if trick and trick["suit"] else "lead any suit"
        plays = ", ".join(
            f"{html.escape(g['players'][pl['player']]['name'])}:{FTR.cshort(pl['card'])}"
            for pl in (trick["plays"] if trick else [])) or "—"
        lines.append(f"🃏 Trick {g.get('trick_no', 1)} · {lead} · plays: {plays}")
        lines.append(f"🃏 Lost: {FTR.cname(g['lost']) if g.get('lost') else 'taken'}"
                     f" · Rings {'BROKEN' if g.get('ring_broken') else 'sealed'}")
        goals = FTR.goal_status(g)
        if goals:
            lines.append("🎯 Goals: " + " · ".join(
                f"{html.escape(goal['name'])} {'✅' if goal['ok'] else '❌'}"
                for goal in goals))
    elif phase in ("round_end", "chapter_end", "game_end"):
        res = g.get("result") or phase
        lines.append(f"🏁 Result: <b>{html.escape(str(res))}</b>")
        if phase != "game_end":
            lines.append("Buttons below: retry round / restart chapter / next chapter.")
        else:
            lines.append("🏆 Campaign complete! Pick any chapter with /fotr_chapter N.")
    return "\n".join(lines)


FTR_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=0WdRKisfgH4"


def fotr_keyboard(g):
    kb = []
    phase = g.get("phase")
    if phase == "lobby":
        kb.append([{"text": "🙋 Join", "callback_data": "fotr:join"}])
        if can_add_npc("fellowship", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "fr:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("fotr", g))
        kb.append([{"text": "🎮 Start", "callback_data": "fotr:start"}])
        kb.append([{"text": "🎥 How to play", "url": FTR_HOW_TO_PLAY_URL}])
    elif phase == "choosing":
        row = []
        for c in FTR.available_characters(g):
            row.append({"text": FTR.CHARACTERS[c]["name"], "callback_data": f"fotr:choose:{c}"})
            if len(row) == 2:
                kb.append(row)
                row = []
        if row:
            kb.append(row)
    elif phase == "setup":
        pend = g.get("pending") or {}
        idx = pend.get("actor")
        if pend.get("kind") == "exchange_out" and idx is not None:
            hand = [c for c in g["players"][idx]["hand"]
                    if not (idx == g["ring_holder"] and c == "R1")]
            for t in pend.get("targets", []):
                tname = g["players"][t]["name"]
                row = [{"text": f"{FTR.cshort(c)} → {html.unescape(tname)[:8]}",
                        "callback_data": f"fotr:out:{c}:{t}"} for c in hand[:12]]
                for i in range(0, len(row), 4):
                    kb.append(row[i:i + 4])
        elif pend.get("kind") == "exchange_in" and idx is not None:
            hand = [c for c in g["players"][idx]["hand"]
                    if not (idx == g["ring_holder"] and c == "R1")]
            row = [{"text": FTR.cshort(c), "callback_data": f"fotr:back:{c}"} for c in hand]
            for i in range(0, len(row), 5):
                kb.append(row[i:i + 5])
    elif phase == "playing":
        pend = g.get("pending") or {}
        if pend.get("kind") == "ring_choice":
            kb.append([
                {"text": "💍 Claim with R1", "callback_data": "fotr:ring:1"},
                {"text": "⏭ Let it lose", "callback_data": "fotr:ring:0"},
            ])
        else:
            idx = g.get("current")
            if idx is not None:
                row = [{"text": FTR.cshort(c), "callback_data": f"fotr:play:{c}"}
                       for c in FTR.legal_cards(g, idx)]
                for i in range(0, len(row), 5):
                    kb.append(row[i:i + 5])
    if phase in ("round_end", "chapter_end"):
        kb.append([
            {"text": "🔁 Retry round", "callback_data": "fotr:retry"},
            {"text": "↺ Restart chapter", "callback_data": "fotr:restart"},
        ])
        if phase == "chapter_end":
            kb.append([{"text": "📖 Next chapter", "callback_data": "fotr:next"}])
    if phase in ("chapter_end", "game_end"):
        kb.append([{"text": "🔄 New game", "callback_data": "fotr:rematch"}])
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="fellowship")
    if wk:
        kb.extend(wk)
    return kb or None


def fotr_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    # FB-0302: the engine's automatic resolution (NPC character picks,
    # exchanges, Ring choices and trick plays) was never called from
    # the bot, so an NPC seat stalled until a human played for it.
    if replay is None:
        FTR.advance(g, ev)
    else:
        FTR.advance(g, ev, on_step=_replay_snapshotter(
            replay, _fotr_board_json, viewer_id))
    lines = list(ev)
    if g.get("players") and g.get("phase") not in ("lobby", "game_end"):
        idx = FTR.current_player(g)
        if idx is not None:
            who = g["players"][idx]
            lines.append("🤖 NPC is playing by itself…" if who.get("npc") else f"👉 {player_mention(g, who['user_id'])} - your turn")
    text = "\n".join(lines + [fotr_board_text(g)])
    r = send_board(g, "fellowship", text, fotr_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def handle_fellowship(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = fotr_get(state, chat_id)
    if cmd in ("/fotr_rules", "/fellowship_rules"):
        send(chat_id, FTR_RULES)
        return True
    if cmd in ("/fotr", "/fellowship"):
        if not g:
            g = FTR.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("fellowship", {})[str(chat_id)] = g
            fotr_render(g, ["💍 Fellowship created! Use /fotr_join, then /fotr_start."])
        else:
            fotr_render(g)
        return True
    if not g:
        send(chat_id, "No Fellowship game here - send /fotr to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    parts = text.split()
    arg = parts[1] if len(parts) > 1 else None
    rest = parts[2:] if len(parts) > 2 else []
    if cmd in ("/fotr_join", "/fellowship_join"):
        ev, err = fotr_apply(g, uid, "join", {"name": name})
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_join_npc", "/fellowship_join_npc"):
        ev, err = fotr_apply(g, uid, "npc")
        send(chat_id, err or "🤖 NPC joined!")
        if not err:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_start", "/fellowship_start"):
        ev, err = fotr_apply(g, uid, "start", {"chapter": arg})
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_chapter", "/fellowship_chapter"):
        if not arg:
            send(chat_id, "Usage: /fotr_chapter <1-18>")
        else:
            ev, err = fotr_apply(g, uid, "chapter", {"chapter": arg})
            send(chat_id, f"⛔ {err}" if err else "📖 Chapter set.")
            if not err:
                fotr_render(g, ev)
        return True
    if cmd in ("/fotr_choose", "/fellowship_choose"):
        ev, err = fotr_apply(g, uid, "choose", {"character": arg})
        send(chat_id, f"⛔ {err}" if err else f"🎭 Chose {arg}.")
        if not err:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_exchange", "/fellowship_exchange"):
        if len(rest) < 1:
            send(chat_id, "Usage: /fotr_exchange <card> [target_index]")
        else:
            pend = g.get("pending") or {}
            target = rest[0] if rest else (pend.get("targets") or [0])[0]
            ev, err = fotr_apply(g, uid, "out", {"card": arg, "target": target})
            send(chat_id, f"⛔ {err}" if err else "🔄 Card passed.")
            if not err:
                fotr_render(g, ev)
        return True
    if cmd in ("/fotr_back", "/fellowship_back"):
        ev, err = fotr_apply(g, uid, "back", {"card": arg})
        send(chat_id, f"⛔ {err}" if err else "🔄 Exchange complete.")
        if not err:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_play", "/fellowship_play"):
        ev, err = fotr_apply(g, uid, "play", {"card": arg})
        send(chat_id, f"⛔ {err}" if err else f"🃏 Played {arg}.")
        if not err:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_ring", "/fellowship_ring"):
        use = (arg or "").lower() in ("yes", "y", "1", "true", "on")
        ev, err = fotr_apply(g, uid, "ring", {"use": use})
        send(chat_id, f"⛔ {err}" if err else ("💍 Claimed the trick." if use else "⏭ Let it pass."))
        if not err:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_retry", "/fellowship_retry"):
        ev, err = fotr_apply(g, uid, "retry")
        send(chat_id, f"⛔ {err}" if err else "🔁 Round re-dealt.")
        if not err:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_restart", "/fellowship_restart"):
        ev, err = fotr_apply(g, uid, "restart")
        send(chat_id, f"⛔ {err}" if err else "↺ Chapter restarted.")
        if not err:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_next", "/fellowship_next"):
        ev, err = fotr_apply(g, uid, "next")
        send(chat_id, f"⛔ {err}" if err else "📖 Next chapter.")
        if not err:
            fotr_render(g, ev)
        return True
    if cmd in ("/fotr_cancel", "/fellowship_cancel"):
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["fellowship"][str(chat_id)]
            send(chat_id, "🗑 Fellowship cancelled.")
        return True
    return False


def fotr_board_json(g, viewer_id=None):
    # FB-0302: a game left on an NPC decision unsticks on Mini App poll.
    _ev = []
    FTR.advance(g, _ev)
    if _ev:
        fotr_render(g, _ev)
    return _fotr_board_json(g, viewer_id)


def _fotr_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    board = FTR.public_board(g, viewer_id)
    board["chat_type"] = g.get("chat_type", "private")
    return board


def fotr_api_move(state, chat_id, user_id, body, replay=None):
    g = fotr_get(state, chat_id)
    if not g:
        return [], "no Fellowship game in that chat"
    action = body.get("action")
    if action == "rematch":
        return rematch_game(state, "fellowship", chat_id, user_id)
    params = dict(body)
    if params.get("character") is None and params.get("key") is not None:
        params["character"] = params["key"]
    on_step = (_replay_snapshotter(replay, _fotr_board_json, user_id)
               if replay is not None else None)
    ev, err = fotr_apply(g, user_id, action, params, on_step=on_step)
    if err:
        return ev, err
    fotr_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


# ---------- Let's Summon Demons (dice activation, market, demons) ----------
LSD_RULES = """😈 <b>Let's Summon Demons rules</b> (Cryptozoic, 2-5 players): be first to 3 summoned Demons AND 10 Souls.
Setup: 5 Souls each, a Candle in play (collects 1 Soul on any of its numbers), 3 hidden Demon cards in hand, 5 cards face-up on THE BLOCK.
On your turn, once each in any order: <b>roll 2d6</b> (mandatory), <b>buy 1 Block card for 3 Souls</b>, <b>summon a Demon</b> by discarding 3 of your Block cards (4 if an opponent has Baphometal).
Every roll activates all matching cards in play for everyone (Demons only on their owner's rolls), in turn order from the roller. Candles never leave play.
Win check runs after every effect. Full card texts are shown in the Mini App / on each card."""


def lsd_get(state, chat_id):
    return state.setdefault("lsd", {}).get(str(chat_id))


def lsd_board_text(g):
    if g["phase"] == "lobby":
        return (f"😈 <b>Let's Summon Demons lobby</b> - {len(g['players'])} player(s). "
                f"Friends: /lsd_join, anyone: /lsd_start")
    if g["phase"] == "game_end":
        w = D.name_of(g, g["winner"])
        scores = " · ".join(f"{p['name']} {p['souls']}👻/{len(p['demons'])}😈" for p in g["players"])
        return f"🏆 <b>{html.escape(w)} is the ultimate Demon Summoner!</b>\nScores: {scores}"
    lines = ["😈 <b>Let's Summon Demons</b>"]
    lines.append("THE BLOCK: " + " · ".join(f"{i+1}:{c['name']}({c['num']})" for i, c in enumerate(g["market"])))
    if g.get("dice"):
        lines.append(f"Last roll: {g['dice'][0]}+{g['dice'][1]}={g['last_total']}")
    for i, p in enumerate(g["players"]):
        turn = " 👈" if i == g["current_index"] else ""
        lines.append(f"• {html.escape(p['name'])}: {p['souls']}👻 · {len(p['demons'])}😈 · "
                     + ", ".join(f"{c['name']}({c['num'] if c['num'] is not None else '∞'})" for c in p["in_play"])
                     + (f" + candle {p['candle']['name']}" if p["candle"] else "") + turn)
    if g["pending"]:
        lines.append("⏳ Choice needed - tap a button below.")
    return "\n".join(lines)


def lsd_pending_options(g):
    """Human-labelled options for the current pending choice (shared by
    Telegram buttons and the Mini App)."""
    pend = g.get("pending")
    if not pend:
        return []
    kind, pl = pend["kind"], pend["player"]

    def card_label(iid):
        _, c = D.find_card(g, iid)
        if c:
            return c["name"]
        c = next((c for c in g["market"] if c["iid"] == iid), None)
        return c["name"] if c else f"card#{iid}"

    def player_label(j):
        return g["players"][j]["name"]

    if kind == "reroll":
        return [{"choice": "reroll", "label": "🔁 Re-roll"}, {"choice": "keep", "label": "Keep roll"}]
    if kind == "optional":
        return [{"choice": "do", "label": f"✅ Do it (discard {pend['name']})"},
                {"choice": "skip", "label": "Skip"}]
    if kind == "steal_souls":
        return [{"choice": j, "label": player_label(j)} for j in pend["options"] if j != "supply"] + \
               ([{"choice": "supply", "label": "Supply"}] if "supply" in pend["options"] else [])
    if kind in ("steal_card", "alligator"):
        opts = [{"choice": {"player": o["player"], "iid": o["iid"]},
                 "label": f"{player_label(o['player'])}: {card_label(o['iid'])}"} for o in pend["options"]]
        if kind == "alligator":
            opts.append({"choice": "done", "label": "✅ Done"})
        return opts
    if kind == "gain_block":
        return [{"choice": iid, "label": card_label(iid)} for iid in pend["options"]]
    if kind == "activate_choice":
        return [{"choice": iid, "label": card_label(iid)} for iid in pend["options"]]
    if kind == "replace_block":
        return [{"choice": iid, "label": card_label(iid)} for iid in pend["options"]] + \
               [{"choice": "done", "label": "✅ Done"}]
    if kind in ("goat_boy", "goat_girl", "sam_animal"):
        return [{"choice": iid, "label": card_label(iid)} for iid in pend["options"]]
    if kind == "rosemary":
        return [{"choice": iid, "label": card_label(iid)} for iid in pend["options"]]
    if kind == "gross_book":
        return [{"choice": iid, "label": card_label(iid)} for iid in pend["options"]]
    if kind in ("glen_player", "steal_player"):
        return [{"choice": j, "label": player_label(j)} for j in pend["options"]]
    if kind == "annie_branch":
        return [{"choice": "steal", "label": "😈 Steal a BOY/GIRL"},
                {"choice": "gain", "label": "🛒 Gain from THE BLOCK"}]
    return []


LSD_HOW_TO_PLAY_URL = "https://youtu.be/RFJhMRZ3lpE?si=nKoy2Yg4Rzqep-8Y"


def lsd_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "lsd:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="lsd")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Summon Demons", "callback_data": "lsd:join"}]]
        if can_add_npc("lsd", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "lsd:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("lsd", g))
        kb.append([{"text": "🎥 How to play", "url": LSD_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    if g["pending"]:
        opts = lsd_pending_options(g)
        # Telegram callbacks encode the choice compactly; Mini App sends JSON.
        for o in opts:
            ch = o["choice"]
            if isinstance(ch, dict):
                data = f"lsd:c:{g['pending']['kind']}:{ch['player']}:{ch['iid']}"
            else:
                data = f"lsd:c:{g['pending']['kind']}:{ch}"
            kb.append([{"text": o["label"][:60], "callback_data": data}])
    else:
        if g["phase"] == "playing":
            kb.append([{"text": "🎲 Roll dice", "callback_data": "lsd:roll"},
                       {"text": "🏁 End turn", "callback_data": "lsd:end"}])
            for i in range(len(g["market"])):
                kb.append([{"text": f"🛒 Buy #{i+1} {g['market'][i]['name']}",
                            "callback_data": f"lsd:buy:{i}"}])
    if wk:
        kb.extend(wk)
    return kb or None


def lsd_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    events = events if events is not None else []
    if replay is None:
        D.autoplay_npcs(g, events)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        D.autoplay_npcs(g, events, on_step=_replay_snapshotter(
            replay, _lsd_board_json, viewer_id))
    lines = [html.escape(e) for e in events]
    ping = None
    if g["players"] and g["phase"] == "playing":
        if g["pending"]:
            who = g["pending"]["player"]
            _pp = g["players"][who]
            ping = ("🤖 NPC is choosing by itself…"
                    if _pp.get("npc") else f"👉 {lsd_mention(g, _pp['user_id'])} - make the choice shown below")
        else:
            who = g["current_index"]
            _cp = g["players"][who]
            ping = ("🤖 NPC is playing by itself…"
                    if _cp.get("npc") else f"👉 {lsd_mention(g, _cp['user_id'])} - your turn (roll, buy, summon, end)")
    if ping:
        lines.append(ping)
    text = "\n".join(lines + [lsd_board_text(g)]) if lines else lsd_board_text(g)
    kb = lsd_keyboard(g)
    r = send_board(g, "lsd", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def lsd_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(D.name_of(g, user_id))}</a>'


def _lsd_by_slug(g, idx, slug):
    """Find a card by slug in a player's in-play / demon hand / market."""
    for c in g["players"][idx]["in_play"] + g["players"][idx]["demons"] + g["players"][idx]["demon_hand"]:
        if c["slug"] == slug:
            return c
    return None


def handle_lsd(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = lsd_get(state, chat_id)
    if cmd == "/lsd_rules":
        send(chat_id, LSD_RULES)
        return True
    if cmd == "/lsd":
        if not g:
            name = msg.get("from", {}).get("first_name") or "Player"
            g = D.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("lsd", {})[str(chat_id)] = g
            lsd_render(g, [f"😈 Let's Summon Demons game created by {name}!"])
        else:
            lsd_render(g)
        return True
    if not g:
        send(chat_id, "No Summon Demons game here yet - send /lsd to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/lsd_join_npc":
        err = add_npc("lsd", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined - it plays by itself!")
            lsd_render(g)
        return True
    if cmd == "/lsd_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= 5:
            send(chat_id, "⛔ Let's Summon Demons is 2-5 players (full).")
        else:
            g["players"].append({"user_id": uid, "name": msg.get("from", {}).get("first_name") or "Player",
                                 "souls": 5, "candle": None, "in_play": [], "demons": [], "demon_hand": []})
            send(chat_id, f"🙋 <b>{name}</b> joined Let's Summon Demons ({len(g['players'])} players).")
            lsd_render(g)
        return True
    if cmd == "/lsd_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 players.")
        else:
            ev = []
            err = D.start_game(g, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                lsd_render(g, ev)
        return True
    if cmd == "/lsd_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["lsd"][str(chat_id)]
            send(chat_id, "🗑 Summon Demons game cancelled.")
        return True
    if cmd == "/lsd_score":
        lsd_render(g)
        return True
    _ref = g["pending"]["player"] if g.get("pending") else g["current_index"]
    idx = _actor_idx(g, uid, _ref)
    if idx is None:
        send(chat_id, "⛔ You're not in this game - /lsd_join in lobby.")
        return True
    ev = []
    if cmd == "/lsd_roll":
        err = D.roll_dice(g, idx, ev)
    elif cmd == "/lsd_end":
        if g["pending"]:
            err = "resolve the pending choice first"
        elif not g["turn"]["rolled"]:
            err = "you must roll the dice first"
        else:
            D.end_turn(g, ev)
            err = None
    elif cmd.startswith("/lsd_buy"):
        parts = text.split()
        if len(parts) != 2 or not parts[1].isdigit() or not (1 <= int(parts[1]) <= len(g["market"])):
            send(chat_id, "Usage: /lsd_buy <1-5> (market position)")
            return True
        err = D.buy_card(g, idx, g["market"][int(parts[1]) - 1]["iid"], ev)
    elif cmd == "/lsd_summon":
        parts = text.split()[1:]
        if len(parts) < 2:
            send(chat_id, "Usage: /lsd_summon <demon-slug> <sacrifice-slugs...> e.g. /lsd_summon porkus adam eve jane")
            return True
        demon = _lsd_by_slug(g, idx, parts[0].lower())
        if demon is None or demon["kind"] != "demon":
            send(chat_id, "⛔ That Demon is not in your hand.")
            return True
        sac = []
        for s in parts[1:]:
            c = _lsd_by_slug(g, idx, s.lower())
            if c is None:
                send(chat_id, f"⛔ You don't have {s} in play.")
                return True
            sac.append(c["iid"])
        err = D.summon(g, idx, sac, demon["iid"], ev)
    else:
        return False
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        lsd_render(g, ev)
    return True


# ---------- Spots (push-your-luck dog dice) ----------
SPOTS_RULES = """🐶 <b>Spots rules</b> (CMYK, 2-4 players): fill the spots on your dog cards to score them. First to 6 scored wins.
Setup: 2 dog cards each (gray side up), 1 treat, 1 die buried in your yard. Highest opening die starts.
On your turn either <b>do a trick</b> (choose a face-up trick tile, flip it down, follow its steps: roll dice, place each die on a matching open spot on your dogs or bury it in your yard; spend treats to reroll a whole roll before placing) or <b>score</b> all your completed dogs (needs at least 1 complete; flip them, draw replacements up to 6 total cards).
Buried total over 7 = <b>bust</b>: all dice on your unscored dogs and in your yard are discarded, turn ends. Completing all your dogs mid-trick auto-scores them instantly.
Dog cards are public. Trick set in play: Adoption Event (Howl, Roll Over, Walk, Run, Fetch, Beg)."""


def spots_get(state, chat_id):
    return state.setdefault("spots", {}).get(str(chat_id))


def spots_board_text(g):
    if g["phase"] == "lobby":
        return (f"🐶 <b>Spots lobby</b> - {len(g['players'])} player(s). "
                f"Friends: /spots_join, anyone: /spots_start")
    if g["phase"] == "game_end":
        w = SP.name_of(g, g["winner"])
        scores = " · ".join(f"{p['name']} {len(p['scored'])}🏅" for p in g["players"])
        return f"🏆 <b>{html.escape(w)} wins Spots!</b>\nScores: {scores}"
    lines = ["🐶 <b>Spots</b> · Tricks: " + " ".join(
        f"{SP.TILE_NAMES[t['slug']]}{' ×'+str(t['treat_on']) if t.get('treat_on') else ''}" if t["faceup"] else f"[{SP.TILE_NAMES[t['slug']]}↓]"
        for t in g["tiles"])]
    if g.get("last_roll"):
        lines.append(f"🎲 Last roll: {', '.join(map(str, g['last_roll']))}")
    if g.get("trick"):
        t = g["trick"]
        lines.append(f"🎪 Trick: {SP.TILE_NAMES[t['tile']]} · Dice to place: "
                     f"{', '.join(map(str, t['dice'])) or '-'}")
    for i, p in enumerate(g["players"]):
        turn = " 👈" if i == g["current_index"] and g["phase"] == "playing" else ""
        dogs = "; ".join(
            f"{d['name']}[{','.join(str(s) for s in d['spots'])}]"
            f"{'{'+','.join(str(v) for v in d.get('placed', {}).values())+'}' if d.get('placed') else ''}"
            for d in p["dogs"])
        lines.append(f"• {html.escape(p['name'])}: {len(p['scored'])}🏅 · {p['treats']}🦴 · "
                     f"yard {p['yard']} = {SP.yard_total(p)} · dogs {dogs or '-'}{turn}")
    if g["pending"]:
        lines.append("⏳ Choice needed - tap a button below or use /spots_place.")
    return "\n".join(lines)


def spots_pending_options(g):
    pend = g.get("pending")
    if not pend:
        return []
    kind = pend["kind"]

    def dog_label(iid):
        for p in g["players"]:
            d = next((d for d in p["dogs"] if d["iid"] == iid), None)
            if d:
                return d["name"]
        return f"dog#{iid}"

    def yard_label(o):
        this = f"{g['players'][o['player']]['name']}'s yard die #{o['yard'] + 1}"
        return this

    if kind == "choose_number":
        if (g.get("trick") or {}).get("tile") == "fetch":
            rolled = (g.get("trick") or {}).get("fetch_rolled") or []
            return [{"choice": n, "label": f"Number {n} ×{rolled.count(n)}"} for n in pend["options"]]
        return [{"choice": n, "label": f"Number {n}"} for n in pend["options"]]
    if kind == "optional_roll":
        return [{"choice": "roll", "label": "🎲 Roll 1 more die"},
                {"choice": "done", "label": "✅ Done"}]
    if kind == "repeat":
        return [{"choice": "repeat", "label": "🔁 Repeat this step"},
                {"choice": "done", "label": "✅ Done"}]
    if kind == "bolt_count":
        return [{"choice": n, "label": f"{n} dice"} for n in pend["options"]]
    if kind == "trot":
        return [{"choice": o, "label": f"{dog_label(o['from_dog'])}♢{o['from_spot'] + 1} → "
                 f"{dog_label(o['to_dog'])}♢{o['to_spot'] + 1}"} for o in pend["options"]]
    if kind == "dig":
        return [{"choice": o, "label": f"{yard_label(o)} {'+1' if o['delta'] > 0 else '-1'}"}
                for o in pend["options"]] + [{"choice": "done", "label": "✅ Done"}]
    if kind == "scavenge":
        dice = (g.get("trick") or {}).get("dice", [])
        return [{"choice": i, "label": f"Discard die #{i + 1}"
                 + (f" ({dice[i]})" if i < len(dice) else "")} for i in pend["options"]] + \
               [{"choice": "done", "label": "✅ Done discarding"}]
    if kind == "dogpile_take":
        opts = []
        for o in pend["options"]:
            if o["src"] == "yard":
                opts.append({"choice": o, "label": yard_label(o)})
            else:
                opts.append({"choice": o, "label": f"{dog_label(o['dog'])} die"})
        return opts
    return []


SPOTS_HOW_TO_PLAY_URL = "https://youtu.be/I5c3HI46qpM?si=JeiYy8wfRDMUBAPG"


def spots_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "spots:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="spots")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Spots", "callback_data": "spots:join"}]]
        if can_add_npc("spots", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "spots:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("spots", g))
        kb.append([{"text": "🎥 How to play", "url": SPOTS_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    if g["pending"]:
        kind = g["pending"]["kind"]
        for o in spots_pending_options(g):
            ch = o["choice"]
            if kind == "trot":
                data = f"spots:c:trot:{ch['from_dog']}:{ch['from_spot']}:{ch['to_dog']}:{ch['to_spot']}"
            elif kind == "dig":
                data = "spots:c:dig:done" if ch == "done" else f"spots:c:dig:{ch['player']}:{ch['yard']}:{ch['delta']}"
            elif kind == "dogpile_take":
                data = f"spots:c:dogpile_take:yard:{ch['yard']}" if ch["src"] == "yard" else f"spots:c:dogpile_take:dog:{ch['dog']}:{ch['spot']}"
            else:
                data = f"spots:c:{kind}:{ch}"
            kb.append([{"text": o["label"][:60], "callback_data": data}])
    elif g["phase"] == "playing" and not g["trick"]:
        for t in g["tiles"]:
            if t["faceup"]:
                kb.append([{"text": f"🎪 {SP.TILE_NAMES[t['slug']]}{' ×'+str(t['treat_on']) if t.get('treat_on') else ''}",
                            "callback_data": f"spots:trick:{t['slug']}"}])
        kb.append([{"text": "🏅 Score dogs", "callback_data": "spots:score"}])
    if wk:
        kb.extend(wk)
    return kb or None


def spots_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    events = events if events is not None else []
    if replay is None:
        SP.autoplay_npcs(g, events)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot the board after each NPC decision so
        # the Mini App can tick through the dice landing one by one
        # (see autoplay_npcs).
        SP.autoplay_npcs(g, events, on_step=_replay_snapshotter(
            replay, _spots_board_json, viewer_id))
    lines = [html.escape(e) for e in events]
    ping = None
    if g["players"] and g["phase"] == "playing":
        who = g["pending"]["player"] if g["pending"] else g["current_index"]
        _pp = g["players"][who]
        ping = ("🤖 NPC is playing by itself…"
                if _pp.get("npc") else f"👉 {spots_mention(g, _pp['user_id'])} - your turn")
    if ping:
        lines.append(ping)
    text = "\n".join(lines + [spots_board_text(g)]) if lines else spots_board_text(g)
    kb = spots_keyboard(g)
    r = send_board(g, "spots", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def spots_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(SP.name_of(g, user_id))}</a>'


def handle_spots(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = spots_get(state, chat_id)
    if cmd == "/spots_rules":
        send(chat_id, SPOTS_RULES)
        return True
    if cmd == "/spots":
        if not g:
            name = msg.get("from", {}).get("first_name") or "Player"
            g = SP.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("spots", {})[str(chat_id)] = g
            spots_render(g, [f"🐶 Spots game created by {name}!"])
        else:
            spots_render(g)
        return True
    if not g:
        send(chat_id, "No Spots game here yet - send /spots to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/spots_join_npc":
        err = add_npc("spots", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined - it plays by itself!")
            spots_render(g)
        return True
    if cmd == "/spots_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= 4:
            send(chat_id, "⛔ Spots is 1-4 players (full).")
        else:
            g["players"].append({"user_id": uid, "name": msg.get("from", {}).get("first_name") or "Player",
                                 "dogs": [], "scored": [], "yard": [], "treats": 1})
            send(chat_id, f"🙋 <b>{name}</b> joined Spots ({len(g['players'])} players).")
            spots_render(g)
        return True
    if cmd == "/spots_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 players.")
        else:
            ev = []
            err = SP.start_game(g, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                spots_render(g, ev)
        return True
    if cmd == "/spots_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["spots"][str(chat_id)]
            send(chat_id, "🗑 Spots game cancelled.")
        return True
    if cmd == "/spots_score":
        _ref = g["pending"]["player"] if g.get("pending") else g["current_index"]
        idx = _actor_idx(g, uid, _ref)
        if idx is None:
            send(chat_id, "⛔ You're not in this game - /spots_join in lobby.")
            return True
        ev = []
        err = SP.score_action(g, idx, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            spots_render(g, ev)
        return True
    if cmd.startswith("/spots_trick"):
        _ref = g["pending"]["player"] if g.get("pending") else g["current_index"]
        idx = _actor_idx(g, uid, _ref)
        if idx is None:
            send(chat_id, "⛔ You're not in this game - /spots_join in lobby.")
            return True
        parts = text.split()
        if len(parts) != 2 or parts[1].lower() not in SP.ALL_TILES:
            send(chat_id, "Usage: /spots_trick <tile> (e.g. walk, run, fetch, beg, howl, roll-over)")
            return True
        ev = []
        err = SP.choose_trick(g, idx, parts[1].lower(), ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            spots_render(g, ev)
        return True
    if cmd.startswith("/spots_place"):
        _ref = g["pending"]["player"] if g.get("pending") else g["current_index"]
        idx = _actor_idx(g, uid, _ref)
        if idx is None:
            send(chat_id, "⛔ You're not in this game - /spots_join in lobby.")
            return True
        parts = text.split()
        ev = []
        err = None
        if len(parts) == 3 and parts[2] == "yard" and parts[1].isdigit():
            err = SP.do_place(g, idx, int(parts[1]) - 1, ("yard",), ev)
        elif len(parts) == 5 and parts[1].isdigit():
            dog = next((d for d in g["players"][idx]["dogs"] if d["slug"] == parts[3].lower()), None)
            if dog is None or not parts[4].isdigit():
                err = "usage: /spots_place <die#> <dog-slug> <spot#> | /spots_place <die#> yard"
            else:
                err = SP.do_place(g, idx, int(parts[1]) - 1, ("dog", dog["iid"], int(parts[4]) - 1), ev)
        else:
            err = "usage: /spots_place <die#> <dog-slug> <spot#> | /spots_place <die#> yard"
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            spots_render(g, ev)
        return True
    if cmd.startswith("/spots_reroll"):
        _ref = g["pending"]["player"] if g.get("pending") else g["current_index"]
        idx = _actor_idx(g, uid, _ref)
        if idx is None:
            send(chat_id, "⛔ You're not in this game - /spots_join in lobby.")
            return True
        parts = text.split()[1:]
        if parts and parts[0] == "all":
            indices = None
        else:
            indices = [int(x) - 1 for x in parts if x.isdigit()] or None
        ev = []
        err = SP.do_reroll(g, idx, indices, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            spots_render(g, ev)
        return True
    return False


# ---------- Yahtzee (dice scorecard) ----------
YAHTZEE_RULES = """🎲 <b>Yahtzee rules</b> (2-6 players): fill all 13 boxes on your scorecard; highest total wins.
• Each turn roll 5 dice, then reroll any you don't want to keep (up to <b>3 rolls</b> total), then score one open box.
• Upper: Ones…Sixes = sum of those dice. Score <b>63+</b> in the upper section for a <b>+35</b> bonus.
• Three/Four of a Kind = sum of all dice (need 3/4 alike). Full House = 25. Small Straight = 30. Large Straight = 40. Yahtzee = 50. Chance = sum.
• Extra Yahtzee (after the Yahtzee box is filled with 50): <b>+100</b> each.
• Game ends when every player has filled all 13 boxes."""


def yahtzee_get(state, chat_id):
    return state.setdefault("yahtzee", {}).get(str(chat_id))


def yahtzee_board_text(g):
    if g["phase"] == "lobby":
        return (f"🎲 <b>Yahtzee lobby</b> - {len(g['players'])} player(s). "
                f"Friends: /yahtzee_join, anyone: /yahtzee_start")
    if g["phase"] == "game_end":
        if g.get("winners"):
            names = ", ".join(g["players"][i]["name"] for i in g["winners"])
        else:
            names = "nobody"
        scores = " · ".join(f"{p['name']} {Y.total_score(p)}" for p in g["players"])
        return f"🏆 <b>Yahtzee game over</b> - winner: <b>{html.escape(names)}</b>\n{scores}"
    lines = ["🎲 <b>Yahtzee</b>"]
    for i, p in enumerate(g["players"]):
        turn = " 👈" if i == g["current_index"] else ""
        upper = Y.upper_subtotal(p)
        bonus = " · upper bonus ✓" if Y.has_upper_bonus(p) else f" · upper {upper}/63"
        lines.append(f"• {html.escape(p['name'])}: <b>{Y.total_score(p)}</b> pts "
                     f"({Y.filled_count(p)}/{len(Y.CATEGORIES)}){bonus}{turn}")
    t = g.get("turn")
    if t and t["dice"]:
        dice = " ".join(str(d) for d in t["dice"])
        kept = [str(i + 1) for i, k in enumerate(t["keep"]) if k]
        extra = f" · kept {', '.join(kept)}" if kept else ""
        lines.append(f"🎲 Dice: [{dice}] · roll {t['rolls']}/{Y.MAX_ROLLS}{extra}")
    return "\n".join(lines)


YZ_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=XeJdf0E3YTE"


def yahtzee_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "yz:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="yahtzee")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Yahtzee", "callback_data": "yz:join"}]]
        if can_add_npc("yahtzee", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "yz:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("yz", g))
        kb.append([{"text": "🎥 How to play", "url": YZ_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    t = g.get("turn")
    if t and t["dice"]:
        kb.append([{"text": f"{'✅' if t['keep'][i] else ''}{d}",
                    "callback_data": f"yz:keep:{i}"}
                   for i, d in enumerate(t["dice"])])
    if t and t["rolls"] < Y.MAX_ROLLS:
        label = ("🎲 Roll dice" if t["rolls"] == 0
                 else f"🎲 Reroll ({Y.MAX_ROLLS - t['rolls']} left)")
        kb.append([{"text": label, "callback_data": "yz:roll"}])
    if t and t["rolls"] >= 1:
        cur = g["players"][g["current_index"]]
        avail = [(k, lbl) for k, lbl in Y.CATEGORIES if cur["scores"][k] is None]
        if t["dice"]:  # preview: points the current dice would score there
            avail = [(k, f"{lbl} · {Y.score_for(k, t['dice'])}") for k, lbl in avail]
        for j in range(0, len(avail), 2):
            kb.append([{"text": lbl, "callback_data": f"yz:score:{k}"}
                       for k, lbl in avail[j:j + 2]])
    if wk:
        kb.extend(wk)
    return kb or None


def yahtzee_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    events = events if events is not None else []
    if replay is None:
        Y.autoplay_npcs(g, events)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot the board after each NPC action so the
        # Mini App can tick through the turn (see autoplay_npcs).
        def _snap(gg):
            frame = _yahtzee_board_json(gg, viewer_id)
            if not replay or replay[-1] != frame:  # no dead ticks
                replay.append(frame)
        Y.autoplay_npcs(g, events, on_step=_snap)
    lines = [html.escape(e) for e in events]
    if g["phase"] == "playing" and g["players"]:
        p = g["players"][g["current_index"]]
        ping = ("🤖 NPC is playing by itself…" if p.get("npc")
                else f"👉 {yahtzee_mention(g, p['user_id'])} - your turn")
        lines.append(ping)
    text = "\n".join(lines + [yahtzee_board_text(g)]) if lines else yahtzee_board_text(g)
    kb = yahtzee_keyboard(g)
    r = send_board(g, "yahtzee", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def yahtzee_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(Y.name_of(g, user_id))}</a>'


def parse_yahtzee_category(token):
    token = token.strip().lower()
    if token in Y.CAT_KEY:
        return Y.CAT_KEY[token]
    if token in Y.CAT_LABEL:
        return token
    for key, label in Y.CATEGORIES:
        if label.lower().replace(" ", "_").replace("-", "_") == token:
            return key
    return None


def handle_yahtzee(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = yahtzee_get(state, chat_id)
    if cmd == "/yahtzee_rules":
        send(chat_id, YAHTZEE_RULES)
        return True
    if cmd == "/yahtzee":
        if not g:
            name = msg.get("from", {}).get("first_name") or "Player"
            g = Y.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("yahtzee", {})[str(chat_id)] = g
            yahtzee_render(g, [f"🎲 Yahtzee game created by {name}!"])
        else:
            yahtzee_render(g)
        return True
    if not g:
        send(chat_id, "No Yahtzee game here yet - send /yahtzee to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/yahtzee_join_npc":
        err = add_npc("yahtzee", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined - it plays by itself!")
            yahtzee_render(g)
        return True
    if cmd == "/yahtzee_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= Y.MAX_PLAYERS:
            send(chat_id, f"⛔ Yahtzee is 2-{Y.MAX_PLAYERS} players (full).")
        else:
            g["players"].append(Y.new_player(uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Yahtzee ({len(g['players'])} players).")
            yahtzee_render(g)
        return True
    if cmd == "/yahtzee_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 players.")
        else:
            ev = []
            err = Y.start_game(g, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                yahtzee_render(g, ev)
        return True
    if cmd == "/yahtzee_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["yahtzee"][str(chat_id)]
            send(chat_id, "🗑 Yahtzee game cancelled.")
        return True
    if cmd == "/yahtzee_score":
        parts = text.split()[1:]
        if not parts:
            yahtzee_render(g)
            return True
        idx = _actor_idx(g, uid, g["current_index"])
        if idx is None:
            send(chat_id, "⛔ You're not in this Yahtzee game - /yahtzee_join in lobby.")
            return True
        cat = parse_yahtzee_category(parts[0])
        if not cat:
            send(chat_id, "⛔ Unknown category. Try: ones twos threes fours fives sixes "
                          "three_kind four_kind full_house small_straight large_straight yahtzee chance")
            return True
        ev = []
        err = Y.score_category(g, idx, cat, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            yahtzee_render(g, ev)
        return True
    if cmd in ("/yahtzee_roll", "/yahtzee_keep"):
        idx = _actor_idx(g, uid, g["current_index"])
        if idx is None:
            send(chat_id, "⛔ You're not in this Yahtzee game - /yahtzee_join in lobby.")
            return True
        parts = [p for p in text.split()[1:] if p.isdigit()]
        keep = [False] * Y.DICE_COUNT
        for p in parts:
            i = int(p) - 1
            if 0 <= i < Y.DICE_COUNT:
                keep[i] = True
        ev = []
        err = Y.roll_dice(g, idx, keep, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            yahtzee_render(g, ev)
        return True
    if cmd == "/yahtzee_put":
        send(chat_id, "Use /yahtzee_score &lt;category&gt; to fill a box.")
        return True
    return False


TORNADO_RULES = """🛥️ <b>Tornado Splash rules</b> (2-5 players, Arclight 2025): pick one of 6 jet skis (each with its own 20-card deck of ➡️ straight / 🌊 curve cards worth 1-2 spaces) and race to the finish gate.
• <b>Boat selection</b>: a random player picks first, then clockwise. Boats differ in Speed/Handling stars and weight (the lightest boat lines up first and draws 4, the heaviest draws 6).
• Every round: 1) <b>Rank racers</b> - turn order by proximity to the finish (ties → lighter boat). 2) <b>Replenish hand</b> - draw up to your rank's limit: 1st 4, last 6, others 5; deck empty → your played cards come back, earliest first. 3) <b>Make waves</b> - in rank order, play cards and move their total in spaces: <b>max 3/round</b>, 4 on your once-per-race ⚡ boost.
• <b>Checkpoints</b>: passing one requires a 🌊 curve card in that move; stopping exactly on it is free.
• First to reach or cross the finish wins; the race continues until all but one have finished. Optional <b>Grand Prix</b>: 3 races over 4 courses, points 5/3/2/0 by finish - most points is champion.
• Commands: /tornado_pick &lt;boat 1-6&gt; · /tornado_play &lt;card#...&gt; [b] · /tornado_hand · /tornado_wait [card#...] (discard &amp; wait) · /tornado_next (next GP race)."""


def tornado_get(state, chat_id):
    return state.setdefault("tornado", {}).get(str(chat_id))


def tornado_board_text(g):
    if g["phase"] == "lobby":
        return (f"🛥️ <b>Tornado Splash lobby</b> - {len(g['players'])} racer(s). "
                f"Friends: /tornado_join, anyone: /tornado_start (add 'gp' for Grand Prix)")
    if g["phase"] == "picking":
        c = TS.course(g)
        lines = [f"🛥️ <b>Tornado Splash</b> - boat selection "
                 f"({'Grand Prix, 3 races' if g['gp'] else 'single race'})",
                 f"🌊 Course: {c['name']} - {c['length']} spaces, checkpoints at "
                 + ", ".join(f"{cp} ({d})" for cp, d in c["checkpoints"])]
        for k, idx in enumerate(g["picking_order"]):
            p = g["players"][idx]
            if p["boat"] is not None:
                b = TS.BOATS[p["boat"]]
                lines.append(f"• {html.escape(p['name'])}: {b['name']}")
            elif k == g["picking_index"]:
                lines.append(f"👉 {html.escape(p['name'])} is picking a boat...")
        lines.append("🎲 /tornado_auto - auto-assign the rest and start")
        return "\n".join(lines)
    if g["phase"] == "game_end":
        names = " & ".join(html.escape(TS.name_of(g, u)) for u in g.get("winners", []))
        scores = " · ".join(f"{html.escape(p['name'])} {p['points']} pts" for p in g["players"])
        return f"🏆 <b>Grand Prix over</b> - champion: <b>{names}</b>\n{scores}"
    c = TS.course(g)
    head = (f"🛥️ <b>Tornado Splash</b> - Race {g['race_number']}/{TS.total_races(g)}: "
            if g["gp"] else f"🛥️ <b>Tornado Splash</b>: ") + f"{c['name']} ({c['length']} spaces)"
    lines = [head,
             "Checkpoints: " + ", ".join(f"{cp} ({d})" for cp, d in c["checkpoints"])]
    cur = g["turn_order"][g["current_index"]] if g["turn_order"] else None
    for i in TS.compute_ranks(g):
        p = g["players"][i]
        b = TS.BOATS[p["boat"]] if p["boat"] is not None else None
        nm = html.escape(p["name"]) + (f" ({b['name']})" if b else "")
        if p["finished"]:
            lines.append(f"• {p['finish_rank']}{TS._ord(p['finish_rank'])} {nm} 🏁"
                         + (f" · {p['points']} pts" if g["gp"] else ""))
        else:
            arrow = " 👈" if i == cur else ""
            boost = " ⚡" if not p["boost_used"] else ""
            lines.append(f"• {nm}: {p['pos']}/{c['length']}{boost}{arrow}")
    if g["phase"] == "race_end":
        if g["gp"]:
            lines.append(f"Race {g['race_number']} done - anyone: /tornado_next")
        else:
            by = TS.compute_ranks(g)
            pod = ", ".join(f"{k+1}. {html.escape(g['players'][i]['name'])}" for k, i in enumerate(by[:3]))
            lines.append(f"🏆 Podium: {pod}")
    return "\n".join(lines)


TS_HOW_TO_PLAY_URL = "https://youtu.be/7iSZihL0nWw?si=5o_WTg3LRXG2ALzg"


def tornado_keyboard(g):
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="tornado")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Tornado Splash", "callback_data": "ts:join"}]]
        if len(g["players"]) >= 2:
            kb.append([{"text": "🏁 Start race", "callback_data": "ts:start"},
                       {"text": "🏆 Grand Prix", "callback_data": "ts:gp"}])
        if can_add_npc("tornado", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "ts:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ts", g))
        kb.append([{"text": "🎥 How to play", "url": TS_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    if g["phase"] == "picking":
        kb = []
        row = []
        for bi, b in enumerate(TS.BOATS):
            taken = any(p["boat"] == bi for p in g["players"])
            row.append({"text": ("✅ " if taken else "") + b["name"],
                        "callback_data": f"ts:pick:{bi}"})
            if len(row) == 3:
                kb.append(row)
                row = []
        if row:
            kb.append(row)
        kb.append([{"text": "🎲 Auto-assign & start", "callback_data": "ts:auto"}])
        kb.extend(wk or [])
        return kb
    if g["phase"] == "playing":
        kb = [[{"text": "🃏 My hand", "callback_data": "ts:hand"}],
              [{"text": "⏳ Wait", "callback_data": "ts:wait"}]]
        kb.extend(wk or [])
        return kb
    if g["phase"] == "race_end":
        kb = ([[{"text": "▶️ Next race", "callback_data": "ts:next"}]] if g["gp"]
              else [[{"text": "🔄 Rematch!", "callback_data": "ts:rematch"}]])
        kb.extend(wk or [])
        return kb
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "ts:rematch"}]] + (wk or [])
    return wk


def tornado_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    events = events if events is not None else []
    if replay is None:
        TS.autoplay_npcs(g, events)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        TS.autoplay_npcs(g, events, on_step=_replay_snapshotter(
            replay, _tornado_board_json, viewer_id))
    lines = [html.escape(e) for e in events]
    if g["phase"] == "playing" and g["turn_order"]:
        p = g["players"][g["turn_order"][g["current_index"]]]
        ping = ("🤖 NPC is playing by itself…" if p.get("npc")
                else f"👉 {tornado_mention(g, p['user_id'])} - your turn (3 spaces max)")
        lines.append(ping)
    text = "\n".join(lines + [tornado_board_text(g)]) if lines else tornado_board_text(g)
    kb = tornado_keyboard(g)
    r = send_board(g, "tornado", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def tornado_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(TS.name_of(g, user_id))}</a>'


def tornado_hand_str(g, idx):
    p = g["players"][idx]
    cap = TS.max_move(g, idx, boost=False)
    cap_b = TS.max_move(g, idx, boost=True)
    c = TS.course(g)
    cp_ahead = [cp for cp, _ in c["checkpoints"] if cp > p["pos"]]
    lines = [f"🃏 Your hand ({TS.BOATS[p['boat']]['name']}, space {p['pos']}/{c['length']}):"]
    if p["hand"]:
        lines.append(" · ".join(f"{h+1}.{TS.card_str(cd)}" for h, cd in enumerate(p["hand"])))
    else:
        lines.append("(empty)")
    lines.append(f"Max {cap} spaces this turn"
                 + (f" ({cap_b} with ⚡ boost)" if not p["boost_used"] else "")
                 + (f" · next checkpoint at {cp_ahead[0]} (needs 🌊)" if cp_ahead else ""))
    lines.append("Play: /tornado_play 1 3 (add b for boost) · /tornado_wait")
    return "\n".join(lines)


def handle_tornado(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = tornado_get(state, chat_id)
    if cmd == "/tornado_rules":
        send(chat_id, TORNADO_RULES)
        return True
    if cmd == "/tornado":
        if not g:
            name = msg.get("from", {}).get("first_name") or "Player"
            g = TS.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("tornado", {})[str(chat_id)] = g
            tornado_render(g, [f"🛥️ Tornado Splash game created by {name}!"])
        else:
            tornado_render(g)
        return True
    if not g:
        send(chat_id, "No Tornado Splash game here yet - send /tornado to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/tornado_join_npc":
        err = add_npc("tornado", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined — it plays by itself!")
            tornado_render(g)
        return True
    if cmd == "/tornado_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= TS.MAX_PLAYERS:
            send(chat_id, f"⛔ Tornado Splash is 2-{TS.MAX_PLAYERS} players (full).")
        else:
            g["players"].append(TS.new_player(uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Tornado Splash ({len(g['players'])} racers).")
            tornado_render(g)
        return True
    if cmd == "/tornado_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 racers.")
        else:
            gp = any(a in ("gp", "grandprix", "grand_prix", "prix")
                     for a in text.lower().split()[1:])
            ev = []
            err = TS.start_picking(g, ev, gp=gp if gp else None)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                TS.autoplay_npcs(g, ev)
                tornado_render(g, ev)
        return True
    if cmd == "/tornado_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["tornado"][str(chat_id)]
            send(chat_id, "🗑 Tornado Splash game cancelled.")
        return True
    if cmd == "/tornado_pick":
        idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == uid), None)
        if idx is None and g["phase"] == "picking" and g["picking_order"]:
            idx = _actor_idx(g, uid, g["picking_order"][g["picking_index"]])
        if idx is None:
            send(chat_id, "⛔ You're not in this game - /tornado_join in lobby.")
            return True
        parts = [p for p in text.split()[1:] if p.isdigit()]
        if not parts:
            send(chat_id, "Pick a boat: /tornado_pick 1-6")
            return True
        ev = []
        err = TS.pick_boat(g, idx, int(parts[0]) - 1, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            TS.autoplay_npcs(g, ev)
            tornado_render(g, ev)
        return True
    if cmd == "/tornado_auto":
        if not any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "⛔ You're not in this game - /tornado_join in lobby.")
            return True
        ev = []
        err = TS.auto_assign_boats(g, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            TS.autoplay_npcs(g, ev)
            tornado_render(g, ev)
        return True
    if cmd == "/tornado_hand":
        idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == uid), None)
        if idx is None:
            send(chat_id, "⛔ You're not in this game.")
        elif g["players"][idx]["boat"] is None:
            send(chat_id, "Pick a boat first.")
        else:
            send(chat_id, tornado_hand_str(g, idx))
        return True
    if cmd in ("/tornado_play", "/tornado_wait"):
        cur = g["turn_order"][g["current_index"]] if g["turn_order"] else None
        idx = _actor_idx(g, uid, cur if cur is not None else 0)
        if idx is None:
            send(chat_id, "⛔ You're not in this game - /tornado_join in lobby.")
            return True
        toks = text.split()[1:]
        boost = any(t.lower() in ("b", "boost") for t in toks)
        pos = [int(t) - 1 for t in toks
               if t.isdigit() and 0 < int(t) <= 20]
        ev = []
        if cmd == "/tornado_play":
            err = TS.do_play(g, idx, pos, boost=boost, events=ev)
        else:
            err = TS.do_wait(g, idx, discard=pos, events=ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            TS.autoplay_npcs(g, ev)
            tornado_render(g, ev)
        return True
    if cmd == "/tornado_next":
        ev = []
        err = TS.next_race(g, uid, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            TS.autoplay_npcs(g, ev)
            tornado_render(g, ev)
        return True
    return False


FLIPTOONS_RULES = """🦋 <b>Fliptoons rules</b> (2-4 players): build a 3×2 grid of toon cards each round and earn fame; the first player to reach <b>30</b> fame triggers the Final Flip.
• <b>Flip</b>: each player automatically reveals cards into their grid (abilities resolve).
• <b>Check Fame</b>: add up the fame of every face-up card in your grid.
• <b>Market</b> (clockwise): <b>2 actions</b> each — hire a market card (cost = slot: 3/4/7/10/15) or dismiss one of your own face-up cards (5 fame; Caterpillar 3). Hired cards go on top of your deck for next round.
• <b>Cleanup</b>: grids return to decks; the first-player marker rotates. At <b>30+</b> fame the leader takes Critic's Choice (+3 at the Final Flip) and one final round is played.
• Most fame at the Final Flip wins. If the toon deck and market run out, the Final Flip also triggers."""


def fliptoons_get(state, chat_id):
    return state.setdefault("fliptoons", {}).get(str(chat_id))


def _ft_player(user_id, name):
    return {"user_id": int(user_id), "name": name, "deck": [], "grid": [[] for _ in range(6)], "extra": [],
            "discarded": [], "fame": 0, "fame_bonus": 0, "bonus_actions": 0,
            "actions": 0, "last_placed": None, "ostrich_queue": [],
            "eagle_pending": False, "after_flip": [], "in_flip": False}


def fliptoons_actor(g):
    """Index of the player who must act now, or None (auto flip/end)."""
    if g.get("pending"):
        return g["pending"]["player"]
    if g["phase"] == "playing" and g["stage"] == "market":
        return g.get("market_idx")
    return None


def _ft_card_label(c):
    return "?" if c["fd"] else FT.card_name(c)


def _ft_stack_label(st):
    if not st:
        return "·"
    s = _ft_card_label(st[-1])
    if len(st) > 1:
        s += f"×{len(st)}"
    return s


def fliptoons_board_text(g):
    if g["phase"] == "lobby":
        return (f"🦋 <b>Fliptoons lobby</b> - {len(g['players'])}/4 players. "
                f"Friends: /fliptoons_join, anyone: /fliptoons_start")
    if g["phase"] == "game_end":
        if g.get("winner") is not None:
            w = g["players"][g["winner"]]
            return (f"🏆 <b>Fliptoons game over</b> - winner: "
                    f"<b>{html.escape(w['name'])}</b> with {w['fame']} fame!")
        return "🤝 <b>Fliptoons game over</b> - it's a draw!"
    actor = fliptoons_actor(g)
    lines = [f"🦋 <b>Fliptoons</b> · round {g['round']} · "
             f"{g['stage'].replace('_', ' ')} · target {FT.FAME_TARGET} fame"]
    for i, p in enumerate(g["players"]):
        mark = " 👈" if i == actor else ""
        cells = [_ft_stack_label(st) for st in p["grid"]]
        while len(cells) < 6:
            cells.append("·")
        budget = ""
        if g["stage"] == "market" and i == g.get("market_idx"):
            budget = f" · budget {p['fame'] + p['fame_bonus']}"
        lines.append(f"• <b>{html.escape(p['name'])}</b> - fame {FT.grid_fame(g, p)} · "
                     f"deck {len(p['deck'])}{budget}{mark}")
        for r in range(2):
            lines.append("  " + " ".join(f"[{cells[r * 3 + c]}]" for c in range(3)))
        for e in p["extra"]:
            lines.append("  + " + " ".join(f"[{_ft_stack_label([c])}]" for c in e["cards"]))
    market = " · ".join(
        (f"{FT.PRICES[i]}:{_ft_card_label(c)}" if c else f"{FT.PRICES[i]}:—")
        for i, c in enumerate(g["market"]))
    lines.append(f"🛒 Market: {market}")
    if g.get("pending"):
        lines.append(f"❓ {html.escape(g['pending']['prompt'])}")
    return "\n".join(lines)


FT_HOW_TO_PLAY_URL = "https://youtu.be/BP-DW0KpinA?si=1nrdo7uzt6ANssLd"


def fliptoons_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "ft:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="fliptoons")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Fliptoons", "callback_data": "ft:join"}]]
        if can_add_npc("fliptoons", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "ft:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ft", g))
        # FB-0102: the lobby had no Start button — only the /fliptoons_start
        # slash command. Every other game has a "▶️ Start game" button
        # (the ft:start callback handler already existed).
        kb.append([{"text": "▶️ Start game", "callback_data": "ft:start"}])
        kb.append([{"text": "🎥 How to play", "url": FT_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    pend = g.get("pending")
    if pend:
        opts = pend["options"]
        for j in range(0, len(opts), 2):
            kb.append([{"text": o["label"][:60], "callback_data": f"ft:ch:{o['v']}"}
                       for o in opts[j:j + 2]])
    elif g["stage"] == "market" and g.get("market_idx") is not None:
        for slot, card in enumerate(g["market"]):
            if card:
                kb.append([{"text": f"{FT.PRICES[slot]}💰 {_ft_card_label(card)}",
                            "callback_data": f"ft:hire:{slot}"}])
        p = g["players"][g["market_idx"]]
        dismiss = []
        for cell in FT._reading_cells(p):
            for c in FT._stack_at(p, cell):
                if c["fd"] or c["r"] in FT.UNDISMISSABLE:
                    continue
                cost = 3 if c["s"] == FT.CATERPILLAR else FT.DISMISS_COST
                dismiss.append((c, cost))
        for j in range(0, len(dismiss), 2):
            kb.append([{"text": f"🗑 {_ft_card_label(c)} ({cost})",
                        "callback_data": f"ft:dismiss:{c['id']}"}
                       for c, cost in dismiss[j:j + 2]])
        kb.append([{"text": "⏭ Skip / end market", "callback_data": "ft:skip"}])
    if wk:
        kb.extend(wk)
    return kb or None


def fliptoons_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    events = events if events is not None else []
    if replay is None:
        FT.autoplay_npcs(g, events)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        FT.autoplay_npcs(g, events, on_step=_replay_snapshotter(
            replay, _fliptoons_board_json, viewer_id))
    lines = [html.escape(e) for e in events[-14:]]
    if g["phase"] == "playing":
        idx = fliptoons_actor(g)
        if idx is not None:
            p = g["players"][idx]
            if g.get("pending"):
                lines.append(f"👉 {fliptoons_mention(g, p['user_id'])} - "
                             f"{html.escape(g['pending']['prompt'])}")
            else:
                ping = ("🤖 NPC is playing by itself…" if p.get("npc")
                        else f"👉 {fliptoons_mention(g, p['user_id'])} - market turn")
                lines.append(ping)
    text = "\n".join(lines + [fliptoons_board_text(g)]) if lines else fliptoons_board_text(g)
    kb = fliptoons_keyboard(g)
    r = send_board(g, "fliptoons", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def fliptoons_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(FT.name_of(g, user_id))}</a>'


def _ft_dismissables(p):
    out = []
    for cell in FT._reading_cells(p):
        for c in FT._stack_at(p, cell):
            if not c["fd"] and c["r"] not in FT.UNDISMISSABLE:
                out.append(c)
    return out


def handle_fliptoons(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = fliptoons_get(state, chat_id)
    if cmd == "/fliptoons_rules":
        send(chat_id, FLIPTOONS_RULES)
        return True
    if cmd == "/fliptoons":
        if not g:
            name = msg.get("from", {}).get("first_name") or "Player"
            g = FT.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("fliptoons", {})[str(chat_id)] = g
            fliptoons_render(g, [f"🦋 Fliptoons game created by {name}!"])
        else:
            fliptoons_render(g)
        return True
    if not g:
        send(chat_id, "No Fliptoons game here yet - send /fliptoons to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/fliptoons_join_npc":
        err = add_npc("fliptoons", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined - it plays by itself!")
            fliptoons_render(g)
        return True
    if cmd == "/fliptoons_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= 4:
            send(chat_id, "⛔ Fliptoons is 2-4 players (full).")
        else:
            g["players"].append(_ft_player(
                uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Fliptoons ({len(g['players'])} players).")
            fliptoons_render(g)
        return True
    if cmd == "/fliptoons_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 players.")
        else:
            ev = []
            err = FT.start_game(g, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                fliptoons_render(g, ev)
        return True
    if cmd == "/fliptoons_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["fliptoons"][str(chat_id)]
            send(chat_id, "🗑 Fliptoons game cancelled.")
        return True
    if cmd in ("/fliptoons_hire", "/fliptoons_dismiss", "/fliptoons_skip",
               "/fliptoons_choose"):
        ref = fliptoons_actor(g)
        if ref is None:
            send(chat_id, "⛔ Nothing to do right now (flip phase).")
            return True
        idx = _actor_idx(g, uid, ref)
        if idx is None:
            send(chat_id, "⛔ You're not in this Fliptoons game - /fliptoons_join in lobby.")
            return True
        parts = text.split()[1:]
        ev = []
        if cmd == "/fliptoons_hire":
            if not parts or not parts[0].isdigit():
                send(chat_id, "Usage: /fliptoons_hire &lt;1-5&gt; (market slot)")
                return True
            err = FT.do_market(g, idx, "hire", int(parts[0]) - 1, ev)
        elif cmd == "/fliptoons_dismiss":
            want = " ".join(parts).lower()
            card = next((c for c in _ft_dismissables(g["players"][idx])
                         if FT.card_name(c).lower() == want), None)
            if card is None and want.isdigit():
                card = next((c for c in _ft_dismissables(g["players"][idx])
                             if c["id"] == int(want)), None)
            if card is None:
                send(chat_id, "Usage: /fliptoons_dismiss &lt;card name&gt; "
                              "(or use the dismiss buttons)")
                return True
            err = FT.do_market(g, idx, "dismiss", card["id"], ev)
        elif cmd == "/fliptoons_skip":
            err = FT.do_market(g, idx, "skip", None, ev)
        else:
            pend = g.get("pending")
            if not pend:
                send(chat_id, "No pending choice right now.")
                return True
            want = " ".join(parts).lower()
            opt = next((o for o in pend["options"]
                        if str(o["v"]).lower() == want or o["label"].lower() == want), None)
            if opt is None:
                send(chat_id, "⛔ Unknown choice. Options: " +
                     ", ".join(str(o["v"]) for o in pend["options"]))
                return True
            err = FT.apply_choice(g, idx, str(opt["v"]), ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            fliptoons_render(g, ev)
        return True
    return False


def _ft_card_json(c):
    if c["fd"]:
        # Face-down identity must not leak: id/r/s all name the card.
        return {"id": 0, "name": "?", "fame": 0, "fd": True,
                "starter": False, "s": None, "r": -1,
                "dismissable": False, "dismiss_cost": FT.DISMISS_COST}
    return {"id": c["id"], "name": FT.card_name(c),
            "fame": FT.base_fame(c),
            "fd": False, "starter": c["s"] is not None,
            "s": c["s"], "r": c["r"],
            "dismissable": c["r"] not in FT.UNDISMISSABLE,
            "dismiss_cost": 3 if c["s"] == FT.CATERPILLAR else FT.DISMISS_COST}


def fliptoons_board_json(g, viewer_id=None):
    _actor = fliptoons_actor(g)
    if _actor is not None and _is_npc(g["players"][_actor]):
        fliptoons_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _fliptoons_board_json(g, viewer_id)


def _fliptoons_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    fliptoons_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    actor = fliptoons_actor(g)
    can_act = bool(actor is not None and (
        g["players"][actor]["user_id"] == viewer_id or g["players"][actor].get("npc")))
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "user_id": p["user_id"], "name": p["name"], "npc": bool(p.get("npc")),
            "fame": FT.grid_fame(g, p), "budget": p["fame"] + p["fame_bonus"],
            "deck": len(p["deck"]), "discarded": len(p["discarded"]),
            "grid": [[_ft_card_json(c) for c in st] for st in p["grid"]],
            "extra": [{"below": e["below"],
                       "cards": [_ft_card_json(c) for c in e["cards"]]}
                      for e in p["extra"]],
            "is_current": i == actor,
        })
    market = [{"slot": slot, "price": FT.PRICES[slot],
               "card": _ft_card_json(c) if c else None}
              for slot, c in enumerate(g["market"])]
    pend = g.get("pending")
    pending = None
    if pend:
        pending = {"kind": pend["kind"], "player": pend["player"],
                   "prompt": pend["prompt"],
                   "options": [{"v": o["v"], "label": o["label"]} for o in pend["options"]]}
    return {
        "chat_id": g["chat_id"], "phase": g["phase"], "stage": g["stage"],
        "round": g["round"], "first": g["first"],
        "critic_holder": g["critic_holder"],
        "end_triggered": g.get("end_triggered", False),
        "actor": actor, "can_act": can_act, "is_player": me is not None,
        "winner": g.get("winner"), "market": market, "pending": pending,
        "target": FT.FAME_TARGET,
        "players": players,
    }


def fliptoons_api_move(state, chat_id, user_id, body, replay=None):
    g = fliptoons_get(state, chat_id)
    if not g:
        return [], "no fliptoons game in that chat"
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    action = body.get("action")
    ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= 4:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(_ft_player(user_id, iu_name))
        ev.append("🙋 joined Fliptoons.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = FT.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "fliptoons", chat_id, user_id)
    else:
        ref = fliptoons_actor(g)
        if ref is None:
            return [], "nothing to do right now"
        idx = _actor_idx(g, user_id, ref)
        if idx is None:
            return [], "not in this game"
        if action == "hire":
            try:
                slot = int(body.get("slot"))
            except (TypeError, ValueError):
                return [], "bad slot"
            err = FT.do_market(g, idx, "hire", slot, ev)
        elif action == "dismiss":
            try:
                iid = int(body.get("iid"))
            except (TypeError, ValueError):
                return [], "bad card"
            err = FT.do_market(g, idx, "dismiss", iid, ev)
        elif action == "skip":
            err = FT.do_market(g, idx, "skip", None, ev)
        elif action == "choose":
            err = FT.apply_choice(g, idx, str(body.get("choice", "")), ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    fliptoons_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


# ============================================================ Castle Combo
CASTLECOMBO_RULES = """🏰 <b>Castle Combo rules</b> (2-5 players): a deck-building tableau game. Build a 3×3 grid of cards and score points from shields, sets, positions and stored gold.

• Each player starts with <b>15 gold</b> and <b>2 keys</b>. On your turn take exactly <b>one</b> card from the <b>messenger's</b> display (the Castle 🏰 or Village 🏘️ row it points to) and place it in your 3×3 grid, or spend a key.
• <b>Buy</b> a card face-up for its gold cost, then resolve its ability. <b>Flip</b> it face-down instead: gain <b>+6 gold and +2 keys</b>, but it has no ability, no shields, no purse and scores 0.
• Cards with a pennant 🚩 move the <b>messenger to the opposite row</b> of their own deck (Castle→Village, Village→Castle).
• Spend a key to either <b>move</b> the messenger to the other row or <b>renew</b> the current display (discard it and draw 3 fresh cards).
• Placement: cards must be orthogonally adjacent to one you own and never make a 4th card in a row/column; your first card goes anywhere.
• After everyone has taken <b>9 cards</b> each (or both displays run out), the game ends. Leftover gold is stored on your purses (largest capacity first).
• <b>Scoring:</b> 1 point per key left + each face-up card's printed value (shields in its row/column, position bonuses, sets, purses…).
• Most points wins; ties break on leftover (unstored) gold."""

CC_LOC_EMOJI = {CC.CASTLE: "🏰", CC.VILLAGE: "🏘️"}
CC_LOC_NAME = {CC.CASTLE: "Castle", CC.VILLAGE: "Village"}


def castlecombo_get(state, chat_id):
    g = state.setdefault("castlecombo", {}).get(str(chat_id))
    return CC.normalize(g) if g else None


def _cc_card_label(inst):
    if inst.get("fd"):
        return "?"
    return CC.card_of(inst)["name"]


def castlecombo_actor(g):
    """Index of the player who must act now, or None (game over)."""
    if g.get("pending"):
        return g["pending"]["player"]
    if g["phase"] == "playing":
        return g.get("current")
    return None


def _cc_tableau_lines(p):
    if not p["tableau"]:
        return ["  (empty)"]
    xs = [c["x"] for c in p["tableau"]]
    ys = [c["y"] for c in p["tableau"]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    out = []
    for y in range(y0, y1 + 1):
        cells = []
        for x in range(x0, x1 + 1):
            inst = next((c for c in p["tableau"]
                         if c["x"] == x and c["y"] == y), None)
            if inst is None:
                cells.append("[·]")
            elif inst["fd"]:
                cells.append("[?]")
            else:
                nm = CC.card_of(inst)["name"]
                cells.append(f"[{nm}]")
        out.append("  " + " ".join(cells))
    return out


def _cc_display_line(g, loc):
    row = g["rows"][loc]
    if not g["mm_live"][loc]:
        return "— (out of cards)"
    if not row:
        return "(empty)"
    parts = []
    for inst in row:
        card = CC.card_of(inst)
        mm = "🚩" if card["mm"] else ""
        pur = f"💰{card['purse']}" if card["purse"] else ""
        parts.append(f"{card['name']} {card['cost']}g{mm}{pur}")
    return " · ".join(parts)


CC_ROUND_ARROWS = ["↖️", "⬆️", "↗️", "⬅️", "*️⃣", "➡️", "↙️", "⬇️", "↘️"]


def send_rich(chat_id, rich, kb=None):
    p = {"chat_id": chat_id, "rich_message": rich}
    if kb:
        p["reply_markup"] = {"inline_keyboard": kb}
    return api("sendRichMessage", **p)


def castlecombo_score_md(g):
    res = g.get("results") or []
    if not res:
        return ""
    by_idx = {r["idx"]: r for r in res}
    players = g["players"]
    head = ["Round"] + [html.escape(p["name"]) for p in players]
    lines = ["| " + " | ".join(head) + " |",
             "|" + "|".join(["---"] * len(head)) + "|"]
    for i, arrow in enumerate(CC_ROUND_ARROWS):
        cells = [arrow]
        for idx in range(len(players)):
            entries = (by_idx.get(idx, {}).get("entries") or [])
            cells.append(str(entries[i]) if i < len(entries) else "")
        lines.append("| " + " | ".join(cells) + " |")
    for label, key in (("Keys", "keys"), ("Total", "score")):
        cells = [label] + [str(by_idx.get(idx, {}).get(key, ""))
                           for idx in range(len(players))]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def castlecombo_rich_message(g, events=None):
    blocks = [{"type": "paragraph", "text": str(e)} for e in (events or [])]
    if g.get("winner") is not None:
        w = g["players"][g["winner"]]
        res = g.get("results") or []
        score = next((r["score"] for r in res if r["idx"] == g["winner"]), "?")
        head = ["🏆 ", {"type": "bold", "text": "Castle Combo game over"},
                " - winner: ", {"type": "bold", "text": w["name"]},
                f" with {score} points!"]
    else:
        head = ["🤝 ", {"type": "bold", "text": "Castle Combo game over"},
                " - it's a draw!"]
    blocks.append({"type": "paragraph", "text": head})
    res = g.get("results") or []
    if res:
        by_idx = {r["idx"]: r for r in res}
        players = g["players"]
        cols = ["Round"] + [p["name"] for p in players]
        cells = [[{"text": c, "is_header": True} for c in cols]]
        for i, arrow in enumerate(CC_ROUND_ARROWS):
            row = [arrow]
            for idx in range(len(players)):
                entries = (by_idx.get(idx, {}).get("entries") or [])
                row.append(str(entries[i]) if i < len(entries) else "")
            cells.append([{"text": c} for c in row])
        for label, key in (("Keys", "keys"), ("Total", "score")):
            row = [label] + [str(by_idx.get(idx, {}).get(key, ""))
                             for idx in range(len(players))]
            cells.append([{"text": c} for c in row])
        blocks.append({"type": "table", "cells": cells, "is_bordered": True,
                       "is_striped": True, "is_compact": True})
    return {"blocks": blocks}


def castlecombo_board_text(g):
    if g["phase"] == "lobby":
        return (f"🏰 <b>Castle Combo lobby</b> - {len(g['players'])}/"
                f"{CC.MAX_PLAYERS} players. Friends: /castlecombo_join, "
                f"anyone: /castlecombo_start")
    if g["phase"] == "game_end":
        table = castlecombo_score_md(g)
        suffix = "\n\n" + table if table else ""
        if g.get("winner") is not None:
            w = g["players"][g["winner"]]
            res = g.get("results") or []
            score = next((r["score"] for r in res if r["idx"] == g["winner"]),
                         "?")
            return (f"🏆 <b>Castle Combo game over</b> - winner: "
                    f"<b>{html.escape(w['name'])}</b> with {score} points!" + suffix)
        return "🤝 <b>Castle Combo game over</b> - it's a draw!" + suffix
    actor = castlecombo_actor(g)
    cur = CC_LOC_NAME[g["messenger"]]
    lines = [f"🏰 <b>Castle Combo</b> · round {g['round']}/9 · "
             f"messenger at {CC_LOC_EMOJI[g['messenger']]} {cur}"]
    for i, p in enumerate(g["players"]):
        mark = " 👈" if i == actor else ""
        loc_txt = (f"{CC_LOC_EMOJI[CC.CASTLE]} Castle: {_cc_display_line(g, CC.CASTLE)}"
                   f" · {CC_LOC_EMOJI[CC.VILLAGE]} Village: "
                   f"{_cc_display_line(g, CC.VILLAGE)}")
        lines.append(f"• <b>{html.escape(p['name'])}</b> · "
                     f"{p['gold']} gold · {p['keys']} keys · "
                     f"{len(p['tableau'])}/9 cards{mark}")
        lines.extend(_cc_tableau_lines(p))
    lines.append("🛒 " + loc_txt)
    if g.get("pending"):
        lines.append(f"❓ {html.escape(g['pending']['prompt'])}")
    return "\n".join(lines)


CC_HOW_TO_PLAY_URL = "https://youtu.be/W7D1JK_-HvU?si=sbc2HwRdyPHuV1p0"


def castlecombo_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "cc:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="castlecombo")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Castle Combo", "callback_data": "cc:join"}]]
        if can_add_npc("castlecombo", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "cc:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("cc", g))
        kb.append([{"text": "🎥 How to play", "url": CC_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    pend = g.get("pending")
    if pend:
        if pend.get("kind") != "place":
            for j in range(0, len(pend["options"]), 2):
                kb.append([{"text": o["label"][:60], "callback_data": f"cc:ch:{o['v']}"}
                           for o in pend["options"][j:j + 2]])
    else:
        row = g["rows"][g["messenger"]]
        p = g["players"][g["current"]]
        for inst in row:
            card = CC.card_of(inst)
            cost = CC.cost_for(g, g["current"], card)
            afford = p["gold"] >= cost
            label = f"{card['name']} ({cost}g)"
            kb.append([
                {"text": f"🛒 {label}" if afford else f"🚫 {label}",
                 "callback_data": f"cc:buy:{inst['id']}"},
                {"text": f"🔄 Flip {card['name']}",
                 "callback_data": f"cc:flip:{inst['id']}"},
            ])
        if p["keys"] > 0:
            kb.append([
                {"text": "🔑 Move messenger",
                 "callback_data": "cc:move"},
                {"text": "🔑 Renew display",
                 "callback_data": "cc:renew"},
            ])
    if wk:
        kb.extend(wk)
    return kb or None


def castlecombo_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(CC.name_of(g, user_id))}</a>'


def castlecombo_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    events = events if events is not None else []
    if replay is None:
        CC.autoplay_npcs(g, events)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        CC.autoplay_npcs(g, events, on_step=_replay_snapshotter(
            replay, _castlecombo_board_json, viewer_id))
    lines = [html.escape(e) for e in events]
    if g["phase"] == "playing":
        idx = castlecombo_actor(g)
        if idx is not None:
            p = g["players"][idx]
            if g.get("pending"):
                lines.append(f"👉 {castlecombo_mention(g, p['user_id'])} - "
                             f"{html.escape(g['pending']['prompt'])}")
            else:
                ping = ("🤖 NPC is playing by itself…" if p.get("npc")
                        else f"👉 {castlecombo_mention(g, p['user_id'])} - your turn")
                lines.append(ping)
    text = "\n".join(lines + [castlecombo_board_text(g)]) if lines else castlecombo_board_text(g)
    kb = castlecombo_keyboard(g)
    if g["phase"] == "game_end":
        r = send_rich(chat_id, castlecombo_rich_message(g, events), kb)
        if not r.get("ok"):
            r = send_board(g, "castlecombo", text, kb)
    else:
        r = send_board(g, "castlecombo", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def handle_castlecombo(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = castlecombo_get(state, chat_id)
    if cmd == "/castlecombo_rules":
        send(chat_id, CASTLECOMBO_RULES)
        return True
    if cmd == "/castlecombo":
        if not g:
            name = msg.get("from", {}).get("first_name") or "Player"
            g = CC.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("castlecombo", {})[str(chat_id)] = g
            castlecombo_render(g, [f"🏰 Castle Combo game created by {name}!"])
        else:
            castlecombo_render(g)
        return True
    if not g:
        send(chat_id, "No Castle Combo game here yet - send /castlecombo to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/castlecombo_join_npc":
        err = add_npc("castlecombo", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined - it plays by itself!")
            castlecombo_render(g)
        return True
    if cmd == "/castlecombo_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= CC.MAX_PLAYERS:
            send(chat_id, NPC_FULL["castlecombo"])
        else:
            g["players"].append(CC.new_player(
                uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Castle Combo "
                          f"({len(g['players'])} players).")
            castlecombo_render(g)
        return True
    if cmd == "/castlecombo_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 players.")
        else:
            ev = []
            err = CC.start_game(g, ev)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                castlecombo_render(g, ev)
        return True
    if cmd == "/castlecombo_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["castlecombo"][str(chat_id)]
            send(chat_id, "🗑 Castle Combo game cancelled.")
        return True
    if cmd in ("/castlecombo_buy", "/castlecombo_flip", "/castlecombo_move",
               "/castlecombo_renew", "/castlecombo_choose"):
        ref = castlecombo_actor(g)
        if ref is None:
            send(chat_id, "⛔ Nothing to do right now.")
            return True
        idx = _actor_idx(g, uid, ref)
        if idx is None:
            send(chat_id, "⛔ You're not in this Castle Combo game - /castlecombo_join in lobby.")
            return True
        parts = text.split()[1:]
        ev = []
        if cmd == "/castlecombo_move":
            err = CC.do_key(g, idx, "move", ev)
        elif cmd == "/castlecombo_renew":
            err = CC.do_key(g, idx, "renew", ev)
        elif cmd == "/castlecombo_buy":
            if not parts or not parts[0].isdigit():
                send(chat_id, "Usage: /castlecombo_buy &lt;card id&gt;")
                return True
            err = CC.do_take(g, idx, int(parts[0]), False, ev)
        elif cmd == "/castlecombo_flip":
            if not parts or not parts[0].isdigit():
                send(chat_id, "Usage: /castlecombo_flip &lt;card id&gt;")
                return True
            err = CC.do_take(g, idx, int(parts[0]), True, ev)
        else:
            pend = g.get("pending")
            if not pend:
                send(chat_id, "No pending choice right now.")
                return True
            want = " ".join(parts).lower()
            opt = next((o for o in pend["options"]
                        if str(o["v"]).lower() == want
                        or o["label"].lower() == want), None)
            if opt is None:
                send(chat_id, "⛔ Unknown choice. Options: " +
                     ", ".join(str(o["v"]) for o in pend["options"]))
                return True
            err = CC.apply_choice(g, idx, str(opt["v"]), ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            castlecombo_render(g, ev)
        return True
    return False


def _cc_card_json(g, inst, hidden=False):
    card = CC.card_of(inst)
    if hidden:
        return {"iid": inst["id"], "cid": 0, "name": "?", "fd": True,
                "x": inst["x"], "y": inst["y"], "gold": 0, "purse": 0,
                "loc": card["loc"], "cost": card["cost"], "txt": ""}
    return {"iid": inst["id"], "cid": card["id"], "name": card["name"],
            "fd": inst["fd"], "x": inst["x"], "y": inst["y"],
            "gold": inst["gold"], "purse": card["purse"], "loc": card["loc"],
            "cost": card["cost"], "sh": card["sh"], "disc": card["disc"],
            "mm": card["mm"], "txt": card["txt"]}


def castlecombo_board_json(g, viewer_id=None):
    CC.normalize(g)
    _actor = CC.actor_index(g)
    if _actor is not None and g["players"][_actor].get("npc"):
        castlecombo_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _castlecombo_board_json(g, viewer_id)


def _castlecombo_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    castlecombo_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    actor = castlecombo_actor(g)
    can_act = bool(actor is not None and (
        g["players"][actor]["user_id"] == viewer_id
        or g["players"][actor].get("npc")))
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "user_id": p["user_id"], "name": p["name"],
            "npc": bool(p.get("npc")), "gold": p["gold"], "keys": p["keys"],
            "cards": len(p["tableau"]),
            "tableau": [_cc_card_json(g, c, c["fd"]) for c in p["tableau"]],
            "is_current": i == actor,
        })
    rows = {}
    for loc in (CC.CASTLE, CC.VILLAGE):
        rows[str(loc)] = {
            "live": g["mm_live"][loc],
            "deck": len(g["decks"][loc]),
            "deck_total": len(CC.CASTLE_IDS if loc == CC.CASTLE else CC.VILLAGE_IDS),
            "cards": [{"iid": c["id"], "cid": CC.card_of(c)["id"],
                       "name": CC.card_of(c)["name"],
                       "cost": CC.cost_for(g, g["current"], CC.card_of(c))
                       if g["phase"] == "playing" else CC.card_of(c)["cost"],
                       "mm": CC.card_of(c)["mm"],
                       "purse": CC.card_of(c)["purse"],
                       "txt": CC.card_of(c)["txt"]}
                      for c in g["rows"][loc]]
            if g["mm_live"][loc] else [],
        }
    pend = g.get("pending")
    pending = None
    if pend:
        pending = {"kind": pend["kind"], "player": pend["player"],
                   "prompt": pend["prompt"],
                   "options": [{"v": o["v"], "label": o["label"]}
                               for o in pend["options"]]}
    results = None
    if g.get("results"):
        results = [{"idx": r["idx"], "name": r["name"], "score": r["score"],
                    "leftover": r["leftover"], "keys": r.get("keys", 0),
                    "entries": r.get("entries")} for r in g["results"]]
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "round": g["round"], "messenger": g["messenger"],
        "mm_live": {str(k): v for k, v in g["mm_live"].items()},
        "actor": actor, "can_act": can_act, "is_player": me is not None,
        "winner": g.get("winner"), "pending": pending,
        "rows": rows, "players": players, "results": results,
        "max_players": CC.MAX_PLAYERS,
    }


def castlecombo_api_move(state, chat_id, user_id, body, replay=None):
    g = castlecombo_get(state, chat_id)
    if not g:
        return [], "no castlecombo game in that chat"
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    action = body.get("action")
    ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= CC.MAX_PLAYERS:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(CC.new_player(user_id, iu_name))
        ev.append("🙋 joined Castle Combo.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = CC.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "castlecombo", chat_id, user_id)
    else:
        ref = castlecombo_actor(g)
        if ref is None:
            return [], "nothing to do right now"
        idx = _actor_idx(g, user_id, ref)
        if idx is None:
            return [], "not in this game"
        if action == "buy":
            try:
                iid = int(body.get("iid"))
            except (TypeError, ValueError):
                return [], "bad card"
            err = CC.do_take(g, idx, iid, False, ev)
        elif action == "flip":
            try:
                iid = int(body.get("iid"))
            except (TypeError, ValueError):
                return [], "bad card"
            err = CC.do_take(g, idx, iid, True, ev)
        elif action == "move":
            err = CC.do_key(g, idx, "move", ev)
        elif action == "renew":
            err = CC.do_key(g, idx, "renew", ev)
        elif action == "choose":
            err = CC.apply_choice(g, idx, str(body.get("choice", "")), ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    castlecombo_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


# ============================================================ Abandon All Artichokes
ARTICHOKES_RULES = """🥬 <b>Abandon All Artichokes rules</b> (2-4 players): a deck-wrecking game. First to draw a hand with <b>no Artichokes</b> at the end of their turn wins.
• Setup: everyone starts with a 10-Artichoke personal deck and draws 5. The shared Garden Stack has 6 of each of the 10 vegetables; 5 are face-up in the Garden Row.
• Your turn: <b>1</b> refill the row to 5 (4+ matching cards are reshuffled); <b>2</b> harvest 1 row card into your hand; <b>3</b> play any number of vegetables (the turn auto-skips when none remain, after any pending choice); <b>4</b> discard your hand; <b>5</b> draw 5. If that new hand has no Artichokes, shout it and win!
• You can never play an Artichoke unless a card says so. Composted cards are out for good.
• <b>Beet</b> swap a random card with an opponent (two Artichokes = both composted). <b>Broccoli</b> compost 1 if you have 3+ Artichokes. <b>Carrot</b> compost 2 (your only play that turn). <b>Corn</b> discard an Artichoke, put a row card on your deck. <b>Eggplant</b> compost 1, everyone passes 2 cards left. <b>Leek</b> reveal an opponent's top deck card and take it or discard it. <b>Onion</b> compost 1, send the Onion to someone's discard. <b>Pepper</b> move a card from your discard to your deck. <b>Peas</b> send one of the top 2 stack cards to your discard and one to an opponent. <b>Potato</b> reveal your top card: compost it if it's an Artichoke.
• <i>Bot adaptation:</i> in private chats the active player's hand is shown on the board so they can act from Telegram; in groups and in the Mini App only your own hand is shown (counts only for others). The Mini App shows each viewer only their own hand."""


def artichokes_get(state, chat_id):
    return state.setdefault("artichokes", {}).get(str(chat_id))


def artichokes_actor(g):
    if g["phase"] not in ("harvest", "play"):
        return None
    pend = g.get("pending")
    if pend:
        if pend["kind"] == "eggplant":
            pos = pend["pos"]
            return pend["order"][pos] if pos < len(pend["order"]) else g["current_index"]
        return pend["by"]
    return g["current_index"]


def artichokes_actor_idx(g, uid):
    ref = artichokes_actor(g)
    if ref is None:
        return None
    if g.get("pending") and g["pending"]["kind"] == "eggplant":
        return ref if (g["players"][ref]["user_id"] == uid or g["players"][ref].get("npc")) else None
    return _actor_idx(g, uid, ref)


def _at_card_json(c):
    return {"id": c["id"], "v": c["v"], "name": AT.card_name(c),
            "label": AT.card_label(c), "icon": AT.ICONS.get(c["v"], "🥬"),
            "desc": AT.card_desc(c)}


def _at_hand_text(p):
    return ", ".join(f"{i + 1}:{AT.card_label(c)}" for i, c in enumerate(p["hand"])) or "empty"


def artichokes_board_text(g):
    if g["phase"] == "lobby":
        return (f"🥬 <b>Abandon All Artichokes lobby</b> - {len(g['players'])}/{AT.MAX_PLAYERS} players. "
                f"Friends: /artichokes_join, anyone: /artichokes_start")
    if g["phase"] == "game_end":
        winner = next((p for p in g["players"] if p["user_id"] == g.get("winner_id")), None)
        return (f"🏆 <b>Abandon All Artichokes game over</b> - winner: "
                f"<b>{html.escape(winner['name']) if winner else '?'}</b>! "
                f"{len(g['compost'])} cards composted in {g['round']} turns.")
    actor = artichokes_actor(g)
    lines = [f"🥬 <b>Abandon All Artichokes</b> · turn {g['round']} · "
             f"garden stack {len(g['garden_stack'])} · compost {len(g['compost'])}"]
    row = " · ".join(f"{i + 1}:{AT.card_label(c)}" for i, c in enumerate(g["garden_row"])) or "empty"
    lines.append(f"🌱 Garden row: {row}")
    for i, p in enumerate(g["players"]):
        mark = " 👈" if i == actor else ""
        mine = ""
        if i == actor and p["hand"] and int(g.get("chat_id", 0)) > 0:
            mine = f" · hand: {_at_hand_text(p)}"
        # No Artichoke count here: chat text is public to the whole
        # group and hands are hidden in the real game.
        lines.append(f"• <b>{html.escape(p['name'])}</b> - "
                     f"hand {len(p['hand'])} · deck {len(p['deck'])} · discard {len(p['discard'])}{mine}{mark}")
    pend = g.get("pending")
    if pend:
        lines.append(f"❓ {html.escape(pend['prompt'])}")
        if pend.get("kind") == "peas" and pend.get("revealed"):
            for c in pend["revealed"]:
                lines.append(f"   🫛 {AT.card_label(c)}: {html.escape(AT.card_desc(c))}")
        if pend.get("kind") == "eggplant":
            lines.append("   Pass privately via the Mini App or /artichokes_pass &lt;card ids&gt;.")
        elif pend.get("options"):
            lines.append("   " + " · ".join(str(o["v"]) + ":" + html.escape(o["label"])
                                            for o in pend["options"][:12]))
            lines.append("   /artichokes_choose &lt;value&gt;")
    elif g["phase"] == "harvest":
        if g["garden_row"]:
            lines.append("🌾 Harvest: /artichokes_harvest &lt;1-5&gt; (or tap a row card).")
        else:
            lines.append("🌾 Garden row empty - /artichokes_skip.")
    else:
        play = sorted(set(AT.playable(g, actor)))
        lines.append("▶️ Your hand: " + ", ".join(
            f"{c['id']}:{AT.card_label(c)}" for c in g["players"][actor]["hand"]) if g["players"][actor]["hand"] else "▶️ Empty hand.")
        seen = []
        for c in g["players"][actor]["hand"]:
            if c["v"] not in seen and AT.card_desc(c):
                seen.append(c["v"])
        if seen:
            lines.append("📖 " + " · ".join(
                f"<b>{html.escape(AT.card_name({'v': v}))}</b>: {html.escape(AT.card_desc({'v': v}))}"
                for v in seen))
        lines.append(f"Play: /artichokes_play &lt;card id or name&gt; (playable: {', '.join(map(str, play)) or 'none'}) · /artichokes_end (auto-skips when no vegetables remain)")
    return "\n".join(lines)


AT_HOW_TO_PLAY_URL = "https://youtu.be/WP1hqBnqAiY"


def artichokes_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "at:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="artichokes")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Artichokes", "callback_data": "at:join"}]]
        if can_add_npc("artichokes", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "at:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("at", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "at:start"}])
        kb.append([{"text": "🎥 How to play", "url": AT_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    pend = g.get("pending")
    if pend:
        if pend.get("kind") != "eggplant":
            opts = pend["options"]
            for j in range(0, len(opts), 2):
                kb.append([{"text": o["label"][:60], "callback_data": f"at:ch:{o['v']}"}
                           for o in opts[j:j + 2]])
    elif g["phase"] == "harvest":
        row = []
        for i, c in enumerate(g["garden_row"]):
            row.append({"text": f"{i + 1}:{AT.card_label(c)}", "callback_data": f"at:h:{i}"})
            if len(row) == 2:
                kb.append(row)
                row = []
        if row:
            kb.append(row)
        if not g["garden_row"]:
            kb.append([{"text": "⏭ Nothing to harvest", "callback_data": "at:skip"}])
    else:
        if ct == "private":
            actor = artichokes_actor(g)
            playable = set(AT.playable(g, actor))
            row = []
            for c in g["players"][actor]["hand"]:
                if c["id"] in playable:
                    row.append({"text": AT.card_label(c), "callback_data": f"at:p:{c['id']}"})
                    if len(row) == 2:
                        kb.append(row)
                        row = []
            if row:
                kb.append(row)
        kb.append([{"text": "⏭ End turn", "callback_data": "at:end"}])
    if wk:
        kb.extend(wk)
    return kb or None


def artichokes_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    ev = events if events is not None else []
    if replay is None:
        AT.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot the board after each NPC action so the
        # Mini App can tick through the turn (see autoplay_npcs).
        AT.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _artichokes_board_json, viewer_id))
    lines = [html.escape(e) for e in ev]
    idx = artichokes_actor(g)
    if idx is not None:
        p = g["players"][idx]
        pend = g.get("pending")
        ping = ("🤖 NPC is playing by itself…" if p.get("npc")
                else f"👉 {artichokes_mention(g, p['user_id'])} - "
                     + (html.escape(pend["prompt"]) if pend else "your turn"))
        lines.append(ping)
    text = "\n".join(lines + [artichokes_board_text(g)])
    kb = artichokes_keyboard(g)
    r = send_board(g, "artichokes", text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def artichokes_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(AT.name_of(g, user_id))}</a>'


def handle_artichokes(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = artichokes_get(state, chat_id)
    if cmd == "/artichokes_rules":
        send(chat_id, ARTICHOKES_RULES)
        return True
    if cmd == "/artichokes":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = AT.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("artichokes", {})[str(chat_id)] = g
            artichokes_render(g, [f"🥬 Abandon All Artichokes game created by {html.escape(_name)}!"])
        else:
            artichokes_render(g)
        return True
    if not g:
        send(chat_id, "No Abandon All Artichokes game here yet - send /artichokes to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/artichokes_join_npc":
        err = add_npc("artichokes", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            artichokes_render(g)
        return True
    if cmd == "/artichokes_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= AT.MAX_PLAYERS:
            send(chat_id, f"⛔ Abandon All Artichokes is 2-{AT.MAX_PLAYERS} players (full).")
        else:
            g["players"].append(AT.new_player(uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Abandon All Artichokes ({len(g['players'])} players).")
            artichokes_render(g)
        return True
    if cmd == "/artichokes_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < AT.MIN_PLAYERS:
            send(chat_id, f"⛔ Need at least {AT.MIN_PLAYERS} players.")
        else:
            ev = []
            err = AT.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "🥬 Game started!")
            if not err:
                artichokes_render(g, ev)
        return True
    if cmd == "/artichokes_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["artichokes"][str(chat_id)]
            send(chat_id, "🗑 Abandon All Artichokes game cancelled.")
        return True
    if cmd == "/artichokes_rematch":
        ev, err = rematch_game(state, "artichokes", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    actions = ("/artichokes_harvest", "/artichokes_skip", "/artichokes_play",
               "/artichokes_end", "/artichokes_choose", "/artichokes_pass")
    if cmd not in actions:
        return False
    idx = artichokes_actor_idx(g, uid)
    if idx is None:
        send(chat_id, "⛔ You're not in this game (or it isn't your turn).")
        return True
    parts = text.split()[1:]
    ev = []
    err = None
    if cmd == "/artichokes_harvest":
        if not parts or not parts[0].isdigit():
            err = "Usage: /artichokes_harvest &lt;1-5&gt;"
        else:
            err = AT.harvest(g, idx, int(parts[0]) - 1, ev)
    elif cmd == "/artichokes_skip":
        err = AT.skip_harvest(g, idx, ev)
    elif cmd == "/artichokes_play":
        want = " ".join(parts).lower()
        target = None
        for c in g["players"][idx]["hand"]:
            if str(c["id"]) == want or AT.card_name(c).lower() == want or AT.card_label(c).lower() == want:
                target = c["id"]
                break
        err = "Usage: /artichokes_play &lt;card id or name&gt;" if target is None else AT.do_play(g, idx, target, ev)
    elif cmd == "/artichokes_end":
        err = AT.end_turn(g, idx, ev)
    elif cmd == "/artichokes_pass":
        try:
            ids = [int(x) for x in parts]
        except ValueError:
            ids = []
        err = "Usage: /artichokes_pass &lt;card id card id&gt;" if not ids else AT.apply_choice(g, idx, ids, ev)
    else:
        pend = g.get("pending")
        if not pend:
            err = "No pending choice right now."
        else:
            want = " ".join(parts)
            opt = next((o for o in pend["options"] if str(o["v"]).lower() == want.lower()
                        or o["label"].lower() == want.lower()), None)
            if opt is None:
                err = "Unknown choice. Options: " + ", ".join(str(o["v"]) for o in pend["options"])
            else:
                err = AT.apply_choice(g, idx, opt["v"], ev)
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        artichokes_render(g, ev)
    return True


def artichokes_board_json(g, viewer_id=None):
    _actor = artichokes_actor(g)
    if _actor is not None and g["players"][_actor].get("npc"):
        artichokes_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _artichokes_board_json(g, viewer_id)


def _artichokes_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    artichokes_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    actor = artichokes_actor(g)
    can_act = bool(actor is not None and me is not None and
                   (g["players"][actor]["user_id"] == viewer_id or g["players"][actor].get("npc")))
    players = []
    for i, p in enumerate(g["players"]):
        entry = {"user_id": p["user_id"], "name": p["name"], "npc": bool(p.get("npc")),
                 "hand_count": len(p["hand"]),
                 "deck": len(p["deck"]), "discard": len(p["discard"]),
                 "is_current": i == actor}
        if p["user_id"] == viewer_id:
            # Hands are hidden in the real game: only the viewer learns
            # their own Artichoke count. Opponents (NPCs included) and
            # spectators get no count at all; hand size stays public.
            entry["artichokes"] = AT.artichokes(p)
            entry["my_hand"] = [_at_card_json(c) for c in p["hand"]]
        players.append(entry)
    pend = g.get("pending")
    pending = None
    if pend:
        viewer_idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
        opts = [{"v": o["v"], "label": o["label"]} for o in pend["options"]]
        if pend.get("kind") == "eggplant" and viewer_idx != pend.get("by"):
            opts = []
        pending = {"kind": pend["kind"], "by": pend.get("by"),
                   "prompt": pend["prompt"], "options": opts,
                   "chosen": pend.get("answers", {}).get(viewer_idx, []) if pend["kind"] == "eggplant" else []}
        if isinstance(pend.get("revealed"), list):
            pending["revealed"] = [_at_card_json(c) for c in pend["revealed"]]
    return {"chat_id": g["chat_id"], "phase": g["phase"], "round": g["round"],
            "descriptions": AT.DESCRIPTIONS,
            "garden_row": [{"pos": i, **_at_card_json(c)} for i, c in enumerate(g["garden_row"])],
            "garden_stack": len(g["garden_stack"]), "compost": len(g["compost"]),
            "actor": actor, "can_act": can_act, "is_player": me is not None,
            "winner_id": g.get("winner_id"), "pending": pending,
            "playable": AT.playable(g, actor) if can_act else [], "players": players}


def artichokes_api_move(state, chat_id, user_id, body, replay=None):
    g = artichokes_get(state, chat_id)
    if not g:
        return [], "no artichokes game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= AT.MAX_PLAYERS:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(AT.new_player(user_id, iu_name))
        ev.append("🙋 joined Abandon All Artichokes.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = AT.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "artichokes", chat_id, user_id)
    else:
        idx = artichokes_actor_idx(g, user_id)
        if idx is None:
            return [], "not in this game"
        if action == "harvest":
            try:
                pos = int(body.get("pos", body.get("row", -1)))
            except (TypeError, ValueError):
                return [], "bad row position"
            err = AT.harvest(g, idx, pos, ev)
        elif action == "skip":
            err = AT.skip_harvest(g, idx, ev)
        elif action == "play":
            try:
                iid = int(body.get("iid", body.get("card", -1)))
            except (TypeError, ValueError):
                return [], "bad card"
            err = AT.do_play(g, idx, iid, ev)
        elif action == "end":
            err = AT.end_turn(g, idx, ev)
        elif action == "choose":
            err = AT.apply_choice(g, idx, body.get("choice"), ev)
        elif action == "pass":
            ids = body.get("ids", body.get("cards", []))
            if not isinstance(ids, list):
                return [], "bad cards"
            try:
                ids = [int(x) for x in ids]
            except (TypeError, ValueError):
                return [], "bad cards"
            err = AT.apply_choice(g, idx, ids, ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    artichokes_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


AZUL_RULES = """🔷 <b>Azul rules</b> (2-4 players, by Michael Kiesling): draft colourful tiles to decorate your wall. The game ends after the round in which someone completes a wall row; most points wins.
• <b>Factory offer:</b> 5 factories with 2 players, 7 with 3, 9 with 4. Take ALL tiles of one colour from a factory (the rest slide to the centre) or from the centre. Taking from the centre also takes the ⭐ if it's there; a centre holding only ⭐ is not a pick, and the round's first player keeps it if nobody takes centre tiles.
• Put the tiles on one pattern line (row 1 holds 1 tile … row 5 holds 5). A line takes one colour only, and never a colour already in that row of your wall. Extra tiles fall onto your floor line; when its 7 spaces are full, further tiles are discarded. The ⭐ also goes on your floor and makes you first player next round.
• <b>Wall-tiling</b> happens automatically at the end of the round: every full line moves its rightmost tile to the matching wall space. Score the connected group in its row plus the connected group in its column (1 point if isolated). Other line tiles and all floor tiles are discarded.
• <b>Floor penalties:</b> the 7 spaces cost -1,-1,-2,-2,-2,-3,-3 (⭐ counts as a tile). Your score can't drop below 0.
• <b>Final scoring:</b> +2 per complete row, +7 per complete column, +10 per colour with all five tiles on the wall. Ties break on completed rows, otherwise the win is shared.
• Commands: /azul_take &lt;factory N|center&gt; &lt;colour&gt; then /azul_place &lt;1-5|floor&gt;, or use the buttons/Mini App."""


def azul_get(state, chat_id):
    return state.setdefault("azul", {}).get(str(chat_id))


def azul_actor_idx(g, uid):
    if g["phase"] != "draft":
        return None
    return _actor_idx(g, uid, g["current"])


def azul_board_text(g):
    if g["phase"] == "lobby":
        return (f"🔷 <b>Azul lobby</b> - {len(g['players'])}/{AZ.MAX_PLAYERS} players. "
                "Friends: /azul_join, anyone: /azul_start")
    if g["phase"] == "game_end":
        winners = " & ".join(html.escape(g["players"][i]["name"]) for i in g["winners"])
        return (f"🏆 <b>Azul game over</b> - winner: <b>{winners}</b>! "
                f"Scores after {g['round']} rounds.")
    lines = [AZ.board_lines(g)]
    lines.append("🎨 /azul_take &lt;factory N|center&gt; &lt;colour&gt; "
                 "· /azul_place &lt;1-5|floor&gt; (or tap the buttons).")
    return "\n".join(lines)


def _az_choice_text(opt):
    icon = AZ.SYMBOLS.get(opt["color"], "⭐")
    label = "C" if opt["source"] == "center" else "F" + str(opt["index"] + 1)
    return f"{label} {icon}×{opt['count']}"


AZ_HOW_TO_PLAY_URL = "https://youtu.be/byHjDCxF5WU?si=aTYP9yfTQMTcqRXY"


def azul_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "az:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="azul")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Azul", "callback_data": "az:join"}]]
        if can_add_npc("azul", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "az:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("az", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "az:start"}])
        kb.append([{"text": "🎥 How to play", "url": AZ_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    pend = g.get("pending")
    if pend:
        color = pend["color"]
        rows = AZ.rows_for(g, pend["by"], color) if color else []
        for r in rows:
            kb.append([{"text": f"📏 Line {r + 1} ({r + 1} slot{'s' if r else ''})",
                        "callback_data": f"az:r:{r}"}])
        extra = ""
        if pend["marker"]:
            extra = " + ⭐"
        n = len(pend["tiles"]) + (1 if pend["marker"] else 0)
        kb.append([{"text": f"🧹 Floor ({n} tile{'s' if n != 1 else ''}{extra})",
                    "callback_data": "az:r:-1"}])
    else:
        opts = AZ.take_options(g)
        row = []
        for opt in opts:
            row.append({"text": _az_choice_text(opt),
                        "callback_data": f"az:t:{'f' if opt['source'] == 'factory' else 'c'}:"
                                         f"{opt['index']}:{opt['color']}"})
            if len(row) == 3:
                kb.append(row)
                row = []
        if row:
            kb.append(row)
    if wk:
        kb.extend(wk)
    return kb or None


def azul_render(g, events=None, replay=None, viewer_id=None):
    chat_id = g["chat_id"]
    ev = events if events is not None else []
    if replay is None:
        AZ.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        AZ.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _azul_board_json, viewer_id))
    lines = [html.escape(e) for e in ev]
    if g["phase"] == "draft":
        p = g["players"][g["current"]]
        pend = g.get("pending")
        if _is_npc(p):
            ping = "🤖 NPC is playing by itself…"
        else:
            ping = f"👉 {azul_mention(g, p['user_id'])} - " + (
                "choose a line for your tiles." if pend else "pick a colour.")
        lines.append(ping)
    text = "\n".join(lines + [azul_board_text(g)])
    r = send_board(g, "azul", text, azul_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=chat_id, message_id=old)


def azul_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(AZ.name_of(g, user_id))}</a>'


def handle_azul(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = azul_get(state, chat_id)
    if cmd == "/azul_rules":
        send(chat_id, AZUL_RULES)
        return True
    if cmd == "/azul":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = AZ.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("azul", {})[str(chat_id)] = g
            azul_render(g, [f"🔷 Azul game created by {html.escape(_name)}!"])
        else:
            azul_render(g)
        return True
    if not g:
        send(chat_id, "No Azul game here yet - send /azul to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/azul_join_npc":
        err = add_npc("azul", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            azul_render(g)
        return True
    if cmd == "/azul_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= AZ.MAX_PLAYERS:
            send(chat_id, f"⛔ Azul is {AZ.MIN_PLAYERS}-{AZ.MAX_PLAYERS} players (full).")
        else:
            g["players"].append(AZ.new_player(uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Azul ({len(g['players'])} players).")
            azul_render(g)
        return True
    if cmd == "/azul_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        elif len(g["players"]) < AZ.MIN_PLAYERS:
            send(chat_id, f"⛔ Need at least {AZ.MIN_PLAYERS} players.")
        else:
            ev = []
            err = AZ.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "🔷 Azul started!")
            if not err:
                azul_render(g, ev)
        return True
    if cmd == "/azul_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["azul"][str(chat_id)]
            send(chat_id, "🗑 Azul game cancelled.")
        return True
    if cmd == "/azul_rematch":
        ev, err = rematch_game(state, "azul", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd not in ("/azul_take", "/azul_pick", "/azul_place"):
        return False
    idx = azul_actor_idx(g, uid)
    if idx is None:
        send(chat_id, "⛔ You're not in this game (or it isn't your turn).")
        return True
    parts = text.split()[1:]
    ev = []
    take_usage = ("Usage: /azul_take &lt;factory 1-" + str(len(g["factories"])) +
                  "|center&gt; &lt;colour&gt;")
    if cmd in ("/azul_take", "/azul_pick"):
        if not parts:
            err = take_usage
        else:
            src, color = parts[0].lower(), (parts[1].lower() if len(parts) > 1 else "")
            if src in ("center", "c", "middle", "m"):
                err = AZ.take_tiles(g, idx, "center", 0, color, ev)
            elif src.isdigit():
                err = AZ.take_tiles(g, idx, "factory", int(src) - 1, color, ev)
            else:
                err = take_usage
    else:
        raw = parts[0].lower() if parts else ""
        if raw in ("floor", "f", "-1"):
            err = AZ.place_tiles(g, idx, -1, ev)
        elif raw.isdigit():
            err = AZ.place_tiles(g, idx, int(raw) - 1, ev)
        else:
            err = "Usage: /azul_place &lt;1-5|floor&gt;"
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        azul_render(g, ev)
    return True


def azul_board_json(g, viewer_id=None):
    if g["phase"] == "draft" and _is_npc(g["players"][g["current"]]):
        azul_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _azul_board_json(g, viewer_id)


def _azul_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    azul_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    actor = g["current"] if g["phase"] == "draft" else None
    can_act = bool(actor is not None and me is not None and
                   (g["players"][actor]["user_id"] == viewer_id or _is_npc(g["players"][actor])))
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "user_id": p["user_id"], "name": p["name"], "npc": _is_npc(p),
            "score": p["score"], "wall": p["wall"], "pattern": p["pattern"],
            "floor": p["floor"], "last_round": p["last_round"], "winner": p["winner"],
            "rows": AZ.complete_rows(p), "cols": AZ.complete_columns(p),
            "sets": AZ.complete_colors(p), "is_current": i == actor,
        })
    board = {
        "chat_id": g["chat_id"], "phase": g["phase"], "round": g["round"],
        "current": g["current"], "first_player": g["first_player"],
        "bag": len(g["bag"]), "lid": len(g["lid"]),
        "factories": [{"index": i, "tiles": f} for i, f in enumerate(g["factories"]) if f],
        "center": {"tiles": g["center"], "marker": g["marker_center"]},
        "players": players, "actor": actor, "can_act": can_act,
        "is_player": me is not None, "winner_id": g.get("winner_id"),
        "winners": g.get("winners", []), "symbols": AZ.SYMBOLS,
        "colors": list(AZ.COLORS), "options": [], "pending": None,
    }
    if can_act:
        board["options"] = AZ.take_options(g)
    pend = g.get("pending")
    if pend and (can_act or _is_npc(g["players"][pend["by"]])
                 or (me and me["user_id"] == g["players"][pend["by"]]["user_id"])):
        color = pend["color"]
        board["pending"] = {
            "color": color, "tiles": pend["tiles"], "marker": pend["marker"],
            "rows": AZ.rows_for(g, pend["by"], color) if color else [],
        }
    return board


def azul_api_move(state, chat_id, user_id, body, replay=None):
    g = azul_get(state, chat_id)
    if not g:
        return [], "no azul game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= AZ.MAX_PLAYERS:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(AZ.new_player(user_id, iu_name))
        ev.append("🙋 joined Azul.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = AZ.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "azul", chat_id, user_id)
    else:
        idx = azul_actor_idx(g, user_id)
        if idx is None:
            return [], "not in this game"
        if action == "take":
            src = str(body.get("source", "")).lower()
            color = str(body.get("color", "")).lower()
            if src in ("center", "c", "middle", "m"):
                source = "center"
            elif src in ("factory", "f"):
                source = "factory"
            else:
                return [], "bad source"
            try:
                index = int(body.get("index", body.get("factory", 0)))
            except (TypeError, ValueError):
                return [], "bad factory"
            err = AZ.take_tiles(g, idx, source, index, color, ev)
        elif action == "place":
            raw = str(body.get("row", "floor")).lower()
            if raw in ("floor", "f", "-1"):
                row = -1
            else:
                try:
                    row = int(raw)
                except ValueError:
                    return [], "bad row"
            err = AZ.place_tiles(g, idx, row, ev)
        elif action == "move":
            move = body.get("move") or body
            err = AZ.do_move(g, idx, move, ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    azul_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


ALTAY_RULES = """🏜️ <b>Altay: Dawn of Civilization</b> (2–4 players, simplified): win the most VP when someone places their last settlement.
• Each turn: play action cards, use resources to acquire market cards, build settlements, attack, and invest in an achievement in any order.
• Played cards produce resources or give swords/builds. Unspent resources are discarded at turn end. You can acquire each market card only once per turn.
• Build costs 2 food and needs a Village/Architect/City build token. Build in a territory with your settlements (max 4 there) or in a free territory adjacent to your settlements.
• Attack from an adjacent territory you control. Defeat a Conquest Marker by having more settlements+swords than its number, or capture an enemy settlement if your strength beats their settlements+shields. Played sword cards are redrawn after an attack.
• Develop: invest one resource per action in one achievement at a time. Level 1–2 achievements are Technologies worth 1 VP each and give an effect (Government draws an extra card, Philosophy produces 1 culture, Leadership adds 1 when attacking, Strategy adds 1 when defending); Engineering and Mathematics can be used once per turn to trash/discard a card and draw 1 (/altay_use &lt;achievement&gt; &lt;card number&gt;). Level 3 achievements are Wonders that score VP from the game state (Academy, Amphitheatre, Colossus), capped at 7 wonder VP total. Secret/deluxe variants are not used.
• Final score: achievements + VP action cards + 1 per settlement + VP markers held + 1 per captured settlement + 1 per 3 Conquest Markers. Ties break by achievements, cards, then settlements.
• Seafarers (toggle in the lobby with /altay_seafarers &lt;on|off&gt;): the original board gains two sea zones and two islands with markers 3 and 2. Each player starts with 3 ships and 3 crews. A ship beside your settlement lets you settle or attack across that sea zone; crossing two zones costs two ships. Ships beside the target give +1 support each, and a used ship's crew is lost. Sea attacks may place a settlement in the conquered territory. Explorer grants 3 coins or a sea resettlement, Sailor gives a sword or moves a ship/places a crew, and Shipwright places a ship. Astronomy and Lighthouse are added. Coins score 1 VP each. Once per turn you may trade 3 identical or 2 different resources for 1 resource.
• Commands: /altay_play &lt;card number&gt;, /altay_buy &lt;card&gt;, /altay_build &lt;territory&gt;, /altay_attack &lt;territory&gt;, /altay_develop &lt;id&gt;, /altay_use &lt;achievement&gt; &lt;card number&gt;, /altay_seafarers &lt;on|off&gt;, /altay_end (or use buttons/Mini App)."""

BLACKFLAG_RULES = BF.RULES

TOYBATTLE_RULES = """🎯 <b>Toy Battle rules</b> (2 players, Castle Field): win by placing a troop on the enemy HQ, or by being first to 7 medals.
• On your turn choose ONE action: <b>draw 2 troops</b> (rack holds at most 8) or <b>place 1 troop</b>.
• A troop must be placed on a base connected to your HQ by a continuous line of bases topped by YOUR troops. Empty bases, enemy bases and the enemy HQ do not conduct connection. <b>Hook</b> may ignore this for bases, but not for the HQ.
• You may stack on your own troops freely, and on an enemy troop only with a higher number. <b>Kwak</b> is a joker: it can cover any enemy troop and can be covered by any troop.
• Troop effects: <b>Skully</b> draw 2, <b>Cap'N</b> place 1 extra troop, <b>Jumbo</b> discard an adjacent enemy troop, <b>Hook</b> ignore connection, <b>XB-42</b> discard a random enemy rack troop, <b>Star</b> draw 1, <b>Roxy</b> none, <b>Kwak</b> none.
• Special bases (marked on the board) let you return one of your other troops to your rack; troop effects resolve before special bases.
• When your troops surround a whole region you permanently take its medals (they stay yours even if the region is later broken). Medals are private to no one; the board shows each player's count.
• Commands: /toybattle_draw, /toybattle_place &lt;troop number&gt; &lt;base&gt;, /toybattle_choose &lt;value&gt; (or use buttons/Mini App)."""


TOYBATTLE_RULES = """🎯 <b>Toy Battle rules</b> (2 players, Castle Field): win by placing a troop on the enemy HQ, or by being first to 7 medals.
• On your turn choose ONE action: <b>draw 2 troops</b> (rack holds at most 8) or <b>place 1 troop</b>.
• A troop must be placed on a base connected to your HQ by a continuous line of bases topped by YOUR troops. Empty bases, enemy bases and the enemy HQ do not conduct connection. <b>Hook</b> may ignore this for bases, but not for the HQ.
• You may stack on your own troops freely, and on an enemy troop only with a higher number. <b>Kwak</b> is a joker: it can cover any enemy troop and can be covered by any troop.
• Troop effects: <b>Skully</b> draw 2, <b>Cap'N</b> place 1 extra troop, <b>Jumbo</b> discard an adjacent enemy troop, <b>Hook</b> ignore connection, <b>XB-42</b> discard a random enemy rack troop, <b>Star</b> draw 1, <b>Roxy</b> none, <b>Kwak</b> none.
• Special bases (marked on the board) let you return one of your other troops to your rack; troop effects resolve before special bases.
• When your troops surround a whole region you permanently take its medals (they stay yours even if the region is later broken). Medals are private to no one; the board shows each player's count.
• Commands: /toybattle_draw, /toybattle_place &lt;troop number&gt; &lt;base&gt;, /toybattle_choose &lt;value&gt; (or use buttons/Mini App)."""


def toybattle_get(state, chat_id):
    return state.setdefault("toybattle", {}).get(str(chat_id))


def toybattle_actor_idx(g, uid):
    if g["phase"] != "play":
        return None
    ref = g["pending"]["by"] if g.get("pending") else g["current"]
    return _actor_idx(g, uid, ref)


def toybattle_board_text(g):
    if g["phase"] == "lobby":
        return "\n".join(TB.board_lines(g))
    lines = list(TB.board_lines(g))
    if g.get("pending"):
        lines.append("⚡ Choose: " + " · ".join(
            o["label"] for o in TB.pending_options(g, g["pending"]["by"])))
    else:
        lines.append("🎮 /toybattle_draw or /toybattle_place &lt;troop#&gt; &lt;base&gt; (or tap buttons).")
    return "\n".join(lines)


TB_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=O2HjOQUFAio"


def toybattle_keyboard(g):
    if g["phase"] == "game_end":
        kb = [[{"text": "🔄 Rematch!", "callback_data": "tb:rematch"}]]
    else:
        ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
        wk = web_keyboard(ct, g["chat_id"], game="toybattle")
        if g["phase"] == "lobby":
            kb = [[{"text": "🙋 Join Toy Battle", "callback_data": "tb:join"}]]
            if can_add_npc("toybattle", g):
                kb.append([{"text": "🤖 Add NPC", "callback_data": "tb:npc"}])
            if can_remove_player(g):
                kb.extend(remove_player_rows("tb", g))
            kb.append([{"text": "▶️ Start game", "callback_data": "tb:start"}])
            kb.append([{"text": "🎥 How to play", "url": TB_HOW_TO_PLAY_URL}])
            return kb + (wk or [])
        kb = []
        pend = g.get("pending")
        if pend:
            for opt in TB.pending_options(g, pend["by"]):
                kb.append([{"text": opt["label"][:60],
                            "callback_data": f"tb:c:{opt['value']}"}])
        else:
            kb.append([{"text": "🎁 Draw 2 troops", "callback_data": "tb:draw"}])
            legal = TB.legal_placements(g, g["current"])
            sel = g.get("selected") or {}
            idx = sel.get("index")
            if sel.get("by") == g["current"] and idx in legal and legal[idx]:
                for b in legal[idx][:15]:
                    kb.append([{"text": f"📍 Base {b}",
                                "callback_data": f"tb:p:{idx}:{b}"}])
                kb.append([{"text": "↩️ Back", "callback_data": "tb:back"}])
            else:
                row = []
                for i, bases in legal.items():
                    if bases:
                        row.append({"text": f"🪖 {i + 1} ({len(bases)})",
                                    "callback_data": f"tb:s:{i}"})
                        if len(row) == 4:
                            kb.append(row)
                            row = []
                if row:
                    kb.append(row)
        if wk:
            kb.extend(wk)
    return kb or None


def toybattle_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        TB.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        TB.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _toybattle_board_json, viewer_id))
    lines = [html.escape(e) for e in ev]
    if g["phase"] == "play":
        ref = g["pending"]["by"] if g.get("pending") else g["current"]
        p = g["players"][ref]
        if _is_npc(p):
            lines.append("🤖 NPC is playing by itself…")
        else:
            lines.append(f"👉 {toybattle_mention(g, p['user_id'])} - your move.")
    text = "\n".join(lines + [toybattle_board_text(g)])
    r = send_board(g, "toybattle", text, toybattle_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def toybattle_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(TB.name_of(g, user_id) if user_id in [p["user_id"] for p in g["players"]] else "player")}</a>'


def handle_toybattle(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = toybattle_get(state, chat_id)
    if cmd == "/toybattle_rules":
        send(chat_id, TOYBATTLE_RULES)
        return True
    if cmd == "/toybattle":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = TB.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("toybattle", {})[str(chat_id)] = g
            toybattle_render(g, [f"🎯 Toy Battle game created by {html.escape(_name)}!"])
        else:
            toybattle_render(g)
        return True
    if not g:
        send(chat_id, "No Toy Battle game here yet - send /toybattle to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/toybattle_join_npc":
        err = add_npc("toybattle", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            toybattle_render(g)
        return True
    if cmd == "/toybattle_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= TB_LEN:
            send(chat_id, "⛔ Toy Battle is 2 players (full).")
        else:
            g["players"].append(TB.new_player(uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Toy Battle.")
            toybattle_render(g)
        return True
    if cmd == "/toybattle_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            ev = []
            err = TB.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "🎯 Toy Battle started!")
            if not err:
                TB.autoplay_npcs(g, ev)
                toybattle_render(g, ev)
        return True
    if cmd == "/toybattle_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["toybattle"][str(chat_id)]
            send(chat_id, "🗑 Toy Battle game cancelled.")
        return True
    if cmd == "/toybattle_rematch":
        ev, err = rematch_game(state, "toybattle", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    idx = toybattle_actor_idx(g, uid)
    if idx is None:
        send(chat_id, "⛔ You're not in this game (or it isn't your turn).")
        return True
    parts = text.split()[1:]
    ev = []
    if cmd == "/toybattle_draw":
        err = TB.draw(g, idx, ev)
    elif cmd == "/toybattle_place":
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
            err = "Usage: /toybattle_place &lt;troop number&gt; &lt;base&gt;"
        else:
            err = TB.place(g, idx, int(parts[0]) - 1, int(parts[1]), ev)
    elif cmd in ("/toybattle_choose", "/toybattle_skip"):
        err = TB.choose(g, idx, "skip" if cmd == "/toybattle_skip" else
                        (parts[0] if parts else "skip"), ev)
    else:
        return False
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        g["selected"] = None
        TB.autoplay_npcs(g, ev)
        toybattle_render(g, ev)
    return True


TB_LEN = 2


def toybattle_board_json(g, viewer_id=None):
    _actor = (g["pending"]["by"] if g.get("pending")
              else g["current"] if g["phase"] == "play" else None)
    if _actor is not None and g["players"][_actor].get("npc"):
        toybattle_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _toybattle_board_json(g, viewer_id)


def _toybattle_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    toybattle_board_json would re-enter autoplay."""
    me_idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = g["current"] if g["phase"] == "play" else None
    can_act = bool(actor is not None and me_idx is not None and
                   (me_idx == actor or _is_npc(g["players"][actor])))
    pend = g.get("pending")
    if pend:
        actor = pend["by"]
        can_act = bool(me_idx is not None and
                       (me_idx == actor or _is_npc(g["players"][actor])))
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "user_id": p["user_id"], "name": p["name"], "npc": _is_npc(p),
            "color": p["color"], "hq": p["hq"], "medals": p["medals"],
            "reserve": len(p["reserve"]), "discard": len(p["discard"]),
            "rack_count": len(p["rack"]),
            "rack": list(p["rack"]) if i == me_idx else [],  # NPC rack is private too (TV)
            "is_current": i == actor,
        })
    bases = {}
    for b, (top, left, adj, special) in TB.BASES.items():
        stack = g["stacks"].get(str(b)) or []
        bases[str(b)] = {
            "top": stack[-1] if stack else None, "height": len(stack),
            "special": special, "top_pos": top, "left_pos": left,
            "adj": adj,
        }
    board = {
        "chat_id": g["chat_id"], "phase": g["phase"], "turn": g["turn"],
        "board_name": TB.BOARD_NAME, "medal_target": TB.MEDAL_TARGET,
        "rack_limit": TB.RACK_LIMIT, "troop_names": TB.TROOP_NAMES, "troop_abilities": TB.TROOP_ABILITIES,
        "players": players, "actor": actor, "can_act": can_act,
        "is_player": me_idx is not None, "winner": g["winner"],
        "end_reason": g["end_reason"], "log": g["log"][-12:],
        "bases": bases, "legal": {}, "options": [], "pending": None,
        "regions": {str(r): {"bases": v[0], "medals": v[1], "claimed": g["claimed"][str(r)]}
                    for r, v in TB.REGIONS.items()},
        "medal_spots": {str(m): {"top": v[0], "left": v[1], "region": v[2],
                                 "owner": g["medals"][str(m)]}
                        for m, v in TB.MEDAL_SPOTS.items()},
    }
    if can_act:
        board["legal"] = {str(k): v for k, v in TB.legal_placements(g, actor).items()}
        if pend:
            board["options"] = TB.pending_options(g, actor)
            board["pending"] = {"kind": pend["kind"], "base": pend["base"]}
    return board


def toybattle_api_move(state, chat_id, user_id, body, replay=None):
    g = toybattle_get(state, chat_id)
    if not g:
        return [], "no Toy Battle game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= TB_LEN:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(TB.new_player(user_id, iu_name))
        ev.append("🙋 joined Toy Battle.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = TB.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "toybattle", chat_id, user_id)
    else:
        actor = toybattle_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        if action == "draw":
            err = TB.draw(g, actor, ev)
        elif action == "place":
            try:
                err = TB.place(g, actor, int(body.get("index", -1)), int(body.get("base", 0)), ev)
            except (TypeError, ValueError):
                return [], "bad placement"
        elif action == "choose":
            err = TB.choose(g, actor, body.get("value", "skip"), ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    g["selected"] = None
    toybattle_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


RUMBLENATION_RULES = RN.RULES
RN_LEN = 4


def rumblenation_get(state, chat_id):
    return state.setdefault("rumblenation", {}).get(str(chat_id))


def rumblenation_actor_idx(g, uid):
    if g["phase"] not in ("action", "select"):
        return None
    return _actor_idx(g, uid, g["current"])


def rumblenation_may_act(g, uid):
    """True if uid may act now: the current player, or anyone when the
    current player is the NPC (anyone may play for it). FB-0105: the
    tactic-card picker (rn:t) and Back (rn:back) changed the shared
    sel_card with no turn check at all, so another player could re-render
    the shared board during your turn; roll/deploy/tactic were already
    protected by the engine, but the picker was not."""
    actor = rumblenation_actor_idx(g, uid)
    return actor is not None and actor == g["current"]


def rumblenation_board_text(g):
    lines = list(RN.board_lines(g))
    if g["phase"] == "select":
        lines.append("🎮 /rumblenation_deploy &lt;die&gt; &lt;castle&gt;" +
                     (" or /rumblenation_reroll (or tap buttons)." if g["rerolls"] else " (or tap buttons)."))
    elif g["phase"] == "action":
        lines.append("🎮 /rumblenation_roll or /rumblenation_tactic &lt;option&gt; (or tap buttons).")
    return "\n".join(lines)


RN_HOW_TO_PLAY_URL = "https://youtu.be/l89gewMT6uQ?si=W345viv6T7_pu5rg"


def rumblenation_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "rn:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="rumblenation")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Rumble Nation", "callback_data": "rn:join"}]]
        if can_add_npc("rumblenation", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "rn:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("rn", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "rn:start"}])
        kb.append([{"text": "🎥 How to play", "url": RN_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    sel = g.get("sel_card")
    if g["phase"] == "action":
        if sel:
            opts = [o for o in RN.tactic_options(g, g["current"], sel)]
            kb.append([{"text": "↩️ Back", "callback_data": "rn:back"}])
            for o in opts[:30]:
                kb.append([{"text": o["label"][:60], "callback_data": "rn:o:" + o["value"]}])
        else:
            kb.append([{"text": "🎲 Roll the dice", "callback_data": "rn:roll"}])
            for cid in g["tactics"]:
                if cid not in g["used"].values() and cid not in g.get("used_cards", []):
                    kb.append([{"text": "🃏 " + RN.TACTICS[cid][0],
                                "callback_data": f"rn:t:{cid}"}])
    elif g["phase"] == "select":
        if g["rerolls"]:
            kb.append([{"text": "🔁 Reroll all", "callback_data": "rn:reroll"}])
        row = []
        for die, castle in RN.deploy_options(g, g["current"]):
            n = min(math.ceil(die / 2), g["players"][g["current"]]["stock"])
            row.append({"text": f"🪖 {n} → {castle}",
                        "callback_data": f"rn:d:{die}:{castle}"})
            if len(row) == 3:
                kb.append(row)
                row = []
        if row:
            kb.append(row)
    return kb + (wk or [])


def rumblenation_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        RN.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        RN.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _rumblenation_board_json, viewer_id))
    lines = [html.escape(e) for e in ev]
    if g["phase"] in ("action", "select"):
        p = g["players"][g["current"]]
        if _is_npc(p):
            lines.append("🤖 NPC is playing by itself…")
        else:
            lines.append(f"👉 {rumblenation_mention(g, p['user_id'])} - your move.")
    text = "\n".join(lines + [rumblenation_board_text(g)])
    r = send_board(g, "rumblenation", text, rumblenation_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def rumblenation_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(RN.name_of(g, user_id))}</a>'


def handle_rumblenation(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = rumblenation_get(state, chat_id)
    if cmd == "/rumblenation_rules":
        send(chat_id, RUMBLENATION_RULES)
        return True
    if cmd == "/rumblenation":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = RN.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("rumblenation", {})[str(chat_id)] = g
            rumblenation_render(g, [f"⚔️ Rumble Nation game created by {html.escape(_name)}!"])
        else:
            rumblenation_render(g)
        return True
    if not g:
        send(chat_id, "No Rumble Nation game here yet - send /rumblenation to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/rumblenation_join_npc":
        err = add_npc("rumblenation", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            rumblenation_render(g)
        return True
    if cmd == "/rumblenation_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= RN_LEN:
            send(chat_id, "⛔ Rumble Nation is 2-4 players (full).")
        else:
            g["players"].append(RN.new_player(uid, name))
            send(chat_id, f"🙋 <b>{html.escape(name)}</b> joined Rumble Nation.")
            rumblenation_render(g)
        return True
    if cmd == "/rumblenation_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            ev = []
            err = RN.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "⚔️ Rumble Nation started!")
            if not err:
                rumblenation_render(g, ev)
        return True
    if cmd == "/rumblenation_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["rumblenation"][str(chat_id)]
            send(chat_id, "🗑 Rumble Nation game cancelled.")
        return True
    if cmd == "/rumblenation_rematch":
        ev, err = rematch_game(state, "rumblenation", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    idx = rumblenation_actor_idx(g, uid)
    if idx is None:
        send(chat_id, "⛔ You're not in this game (or it isn't your turn).")
        return True
    parts = text.split()[1:]
    ev = []
    if cmd == "/rumblenation_roll":
        err = RN.roll(g, idx, ev)
    elif cmd == "/rumblenation_reroll":
        err = RN.reroll(g, idx, ev)
    elif cmd == "/rumblenation_deploy":
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
            err = "Usage: /rumblenation_deploy &lt;single die&gt; &lt;castle&gt;"
        else:
            err = RN.deploy(g, idx, int(parts[0]), int(parts[1]), ev)
    elif cmd == "/rumblenation_tactic":
        err = RN.play_tactic(g, idx, " ".join(parts), ev)
    else:
        return False
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        g["sel_card"] = None
        rumblenation_render(g, ev)
    return True


def rumblenation_board_json(g, viewer_id=None):
    if g["phase"] in ("action", "select") and _is_npc(g["players"][g["current"]]):
        rumblenation_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _rumblenation_board_json(g, viewer_id)


def _rumblenation_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    rumblenation_board_json would re-enter autoplay."""
    board = RN.board_json(g, viewer_id)
    me = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = board["actor"]
    if actor is not None and me is not None and (me == actor or _is_npc(g["players"][actor])):
        board["can_act"] = True
    else:
        board["can_act"] = False
    for i, p in enumerate(g["players"]):
        board["players"][i]["npc"] = _is_npc(p)
    return board


def rumblenation_api_move(state, chat_id, user_id, body, replay=None):
    g = rumblenation_get(state, chat_id)
    if not g:
        return [], "no Rumble Nation game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= RN_LEN:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(RN.new_player(user_id, iu_name))
        ev.append("🙋 joined Rumble Nation.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = RN.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "rumblenation", chat_id, user_id)
    else:
        actor = rumblenation_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        if action == "roll":
            err = RN.roll(g, actor, ev)
        elif action == "reroll":
            err = RN.reroll(g, actor, ev)
        elif action == "deploy":
            try:
                err = RN.deploy(g, actor, int(body.get("die", -1)),
                                int(body.get("castle", 0)), ev)
            except (TypeError, ValueError):
                return [], "bad deployment"
        elif action == "tactic":
            err = RN.play_tactic(g, actor, str(body.get("value", "")), ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    g["sel_card"] = None
    rumblenation_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


FADENFROH_RULES = FD.RULES
FF_LEN = FD.MAX_PLAYERS


def fadenfroh_get(state, chat_id):
    return state.setdefault("fadenfroh", {}).get(str(chat_id))


def fadenfroh_actor_idx(g, uid):
    actor = FD.current_index(g)
    if actor is None:
        return None
    p = g["players"][actor]
    return actor if p["user_id"] == uid or _is_npc(p) else None


def fadenfroh_board_text(g):
    lines = list(FD.board_lines(g))
    pend = g.get("pending")
    if g["phase"] == "shopping":
        if g.get("solo"):
            lines.append("🎮 /fadenfroh_material &lt;thread|needle|thimble&gt; or "
                         "/fadenfroh_pass &lt;card#&gt; [&lt;card#&gt;] (or tap the market).")
        else:
            lines.append("🎮 /fadenfroh_material &lt;thread|needle|thimble&gt; or "
                         "/fadenfroh_pass &lt;offer&gt; (or tap buttons).")
    elif pend and pend["kind"] == "keep":
        lines.append("🎮 /fadenfroh_keep &lt;1-3&gt; (or tap a card).")
    elif pend and pend["kind"] == "place":
        lines.append("🎮 /fadenfroh_place &lt;card&gt; &lt;row&gt; &lt;side&gt; "
                     "&lt;cover&gt; [needle], /fadenfroh_discard &lt;cards&gt; "
                     "(or tap an option).")
    elif pend and pend["kind"] == "bonus":
        lines.append("🎮 /fadenfroh_bonus &lt;B|C&gt; (or tap a button).")
    return "\n".join(lines)


FF_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=ezMd-IwlTyA"


def fadenfroh_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "ff:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="fadenfroh")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Fadenfroh", "callback_data": "ff:join"}]]
        if can_add_npc("fadenfroh", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "ff:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ff", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "ff:start"}])
        kb.append([{"text": "🎥 How to play", "url": FF_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    idx = FD.current_index(g)
    if idx is None:
        return wk or []
    kb = []
    pend = g.get("pending")
    if g["phase"] == "shopping":
        m = g["market"]
        row = []
        # FB-0127: solo has a single active player, so the "more than one
        # active player" gate would hide the material buttons entirely.
        if len(g["active"]) > 1 or g.get("solo"):
            if m["threads"]:
                row.append({"text": f"🧵 Thread ({m['threads']})", "callback_data": "ff:m:thread"})
            if m["needles"]:
                row.append({"text": f"🪡 Needle ({m['needles']})", "callback_data": "ff:m:needle"})
            if m.get("thimble"):
                row.append({"text": "🟘 Thimble", "callback_data": "ff:m:thimble"})
        if row:
            kb.append(row)
        # FB-0127: in solo, passing takes 1-2 adjacent cards, not a whole
        # offer — the Mini App / command picks the cards, so no offer buttons.
        if not g.get("solo"):
            for off, cards in enumerate(m["offers"]):
                kb.append([{"text": f"🛒 Offer {off + 1} ({len(cards)} cards)",
                            "callback_data": f"ff:p:{off}"}])
    elif pend:
        for opt in FD.pending_options(g, idx)[:30]:
            kb.append([{"text": opt["label"][:60], "callback_data": "ff:o:" + opt["value"]}])
    return kb + (wk or [])


def fadenfroh_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        FD.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        FD.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _fadenfroh_board_json, viewer_id))
    lines = [html.escape(e) for e in ev]
    idx = FD.current_index(g)
    if idx is not None:
        p = g["players"][idx]
        if _is_npc(p):
            lines.append("🤖 NPC is playing by itself…")
        else:
            mention = (f'<a href="tg://user?id={p["user_id"]}">'
                       f'{html.escape(p["name"])}</a>')
            lines.append(f"👉 {mention} - your move.")
    text = "\n".join(lines + [fadenfroh_board_text(g)])
    r = send_board(g, "fadenfroh", text, fadenfroh_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def handle_fadenfroh(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = fadenfroh_get(state, chat_id)
    if cmd == "/fadenfroh_rules":
        send(chat_id, FADENFROH_RULES)
        return True
    if cmd == "/fadenfroh":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = FD.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("fadenfroh", {})[str(chat_id)] = g
            fadenfroh_render(g, [f"🪡 Fadenfroh game created by {html.escape(_name)}!"])
        else:
            fadenfroh_render(g)
        return True
    if not g:
        send(chat_id, "No Fadenfroh game here yet - send /fadenfroh to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/fadenfroh_join_npc":
        err = add_npc("fadenfroh", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            fadenfroh_render(g)
        return True
    if cmd == "/fadenfroh_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= FF_LEN:
            send(chat_id, "⛔ Fadenfroh is 2-4 players (full).")
        else:
            g["players"].append(FD.new_player(uid, name))
            send(chat_id, f"🙋 <b>{html.escape(name)}</b> joined Fadenfroh.")
            fadenfroh_render(g)
        return True
    if cmd == "/fadenfroh_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            ev = []
            err = FD.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "🪡 Fadenfroh started!")
            if not err:
                fadenfroh_render(g, ev)
        return True
    if cmd == "/fadenfroh_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["fadenfroh"][str(chat_id)]
            send(chat_id, "🗑 Fadenfroh game cancelled.")
        return True
    if cmd == "/fadenfroh_rematch":
        ev, err = rematch_game(state, "fadenfroh", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    parts = text.split()[1:]
    ev = []
    if cmd == "/fadenfroh_material":
        idx = fadenfroh_actor_idx(g, uid)
        err = ("Usage: /fadenfroh_material &lt;thread|needle|thimble&gt;"
               if idx is None else FD.take_material(g, idx, " ".join(parts).lower(), ev))
    elif cmd == "/fadenfroh_pass":
        idx = fadenfroh_actor_idx(g, uid)
        if g.get("solo"):
            # Solo: pass takes up to 2 adjacent market cards by position.
            try:
                cards = [int(x) - 1 for x in parts]
            except ValueError:
                cards = []
            err = ("Usage: /fadenfroh_pass &lt;card#&gt; [&lt;card#&gt;]" if idx is None
                   else FD.pass_offer(g, idx, -1, ev, cards=cards))
        else:
            try:
                offer = int(parts[0])
            except (IndexError, ValueError):
                offer = -1
            err = ("Usage: /fadenfroh_pass &lt;offer&gt;" if idx is None
                   else FD.pass_offer(g, idx, offer, ev))
    elif cmd in ("/fadenfroh_keep", "/fadenfroh_place", "/fadenfroh_discard", "/fadenfroh_bonus"):
        pend = g.get("pending")
        idx = fadenfroh_actor_idx(g, uid)
        if idx is None or not pend or pend.get("by") != idx:
            err = "⛔ You have no pending choice."
        elif cmd == "/fadenfroh_keep":
            try:
                err = FD.apply_choice(g, idx, int(parts[0]) - 1, ev)
            except (IndexError, ValueError):
                err = "Usage: /fadenfroh_keep &lt;1-3&gt;"
        elif cmd == "/fadenfroh_bonus":
            err = FD.apply_choice(g, idx, parts[0].upper() if parts else "", ev)
        elif cmd == "/fadenfroh_discard":
            try:
                cards = [int(x) - 1 for x in re.split(r"[,\s]+", " ".join(parts)) if x]
            except ValueError:
                cards = []
            err = FD.discard_supply(g, idx, cards, ev)
        else:
            if len(parts) < 4 or parts[2].lower() not in ("left", "right"):
                err = ("Usage: /fadenfroh_place &lt;card&gt; &lt;row&gt; "
                       "&lt;left|right&gt; &lt;1|2&gt; [needle]")
            else:
                needle = len(parts) > 4 and parts[4].lower() in ("1", "needle", "yes", "true")
                value = f"{int(parts[0]) - 1}:{int(parts[1]) - 1}:{parts[2].lower()}:{int(parts[3])}:{int(needle)}"
                err = FD.apply_choice(g, idx, value, ev)
    else:
        return False
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        fadenfroh_render(g, ev)
    return True


def fadenfroh_board_json(g, viewer_id=None):
    _actor = FD.current_index(g)
    if _actor is not None and _is_npc(g["players"][_actor]):
        fadenfroh_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _fadenfroh_board_json(g, viewer_id)


def _fadenfroh_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    fadenfroh_board_json would re-enter autoplay."""
    board = FD.board_json(g, viewer_id)
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = board["actor"]
    board["is_player"] = idx is not None
    board["can_act"] = idx is not None and (
        actor is None or idx == actor or _is_npc(g["players"][actor]))
    for i, p in enumerate(g["players"]):
        board["players"][i]["npc"] = _is_npc(p)
    return board


def fadenfroh_api_move(state, chat_id, user_id, body, replay=None):
    g = fadenfroh_get(state, chat_id)
    if not g:
        return [], "no Fadenfroh game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= FF_LEN:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(FD.new_player(user_id, iu_name))
        ev.append("🙋 joined Fadenfroh.")
    elif action == "join_npc":
        if g["phase"] != "lobby":
            return [], "game already started"
        err = add_npc("fadenfroh", g)
        if err:
            return [], err
        ev.append("🤖 NPC joined Fadenfroh.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = FD.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "fadenfroh", chat_id, user_id)
    else:
        actor = fadenfroh_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        if action == "material":
            err = FD.take_material(g, actor, str(body.get("kind", "")), ev)
        elif action == "pass":
            err = FD.pass_offer(g, actor, body.get("offer", -1), ev,
                                cards=body.get("cards"))
        elif action == "choice":
            err = FD.apply_choice(g, actor, body.get("value", ""), ev)
        elif action == "discard":
            cards = body.get("cards") or []
            try:
                err = FD.discard_supply(g, actor, [int(c) for c in cards], ev)
            except (TypeError, ValueError):
                return [], "bad cards"
        else:
            return [], "unknown action"
        if err:
            return [], err
    fadenfroh_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


POPCORN_RULES = PC.RULES
PC_LEN = PC.MAX_PLAYERS


def popcorn_get(state, chat_id):
    return state.setdefault("popcorn", {}).get(str(chat_id))


def popcorn_actor_idx(g, uid):
    actor = PC.current_index(g)
    if actor is None:
        return None
    p = g["players"][actor]
    return actor if p["user_id"] == uid or _is_npc(p) else None


def popcorn_board_text(g):
    lines = list(PC.board_lines(g))
    if g["phase"] == "buy":
        lines.append("🎮 Buy a movie/theater or activate an Ad, then tap ✅ Done "
                     "(or use /popcorn_move &lt;code&gt;).")
    elif g["phase"] == "show":
        lines.append("🎮 Tap a Guest option to seat it, or ⚡ Auto-seat remaining Guests.")
    return "\n".join(lines)


PC_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=XxEKn0NgP8E"


def popcorn_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "pc:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="popcorn")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Popcorn", "callback_data": "pc:join"}]]
        if can_add_npc("popcorn", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "pc:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("pc", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "pc:start"}])
        kb.append([{"text": "🎥 How to play", "url": PC_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    actor = PC.current_index(g)
    if actor is None:
        return wk or []
    opts = PC.action_options(g, g["players"][actor]["user_id"])
    kb = []
    if g["phase"] == "buy":
        done = [o for o in opts if o["action"] == "done"]
        opts = [o for o in opts if o["action"] != "done"][:18] + done
    else:
        opts = opts[:24]
    for o in opts:
        kb.append([{"text": o["label"][:60], "callback_data": "pc:" + o["code"]}])
    return kb + (wk or [])


def popcorn_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        PC.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot the board after each NPC action so the
        # Mini App can tick through the turn (see autoplay_npcs).
        PC.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _popcorn_board_json, viewer_id))
    lines = [html.escape(e) for e in ev]
    actor = PC.current_index(g)
    if actor is not None:
        p = g["players"][actor]
        if _is_npc(p):
            lines.append("🤖 NPC is playing by itself…")
        else:
            mention = (f'<a href="tg://user?id={p["user_id"]}">'
                       f'{html.escape(p["name"])}</a>')
            lines.append(f"👉 {mention} - your move.")
    text = "\n".join(lines + [popcorn_board_text(g)])
    r = send_board(g, "popcorn", text, popcorn_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def handle_popcorn(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = popcorn_get(state, chat_id)
    if cmd == "/popcorn_rules":
        send(chat_id, POPCORN_RULES)
        return True
    if cmd == "/popcorn":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = PC.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("popcorn", {})[str(chat_id)] = g
            popcorn_render(g, [f"🍿 Popcorn game created by {html.escape(_name)}!"])
        else:
            popcorn_render(g)
        return True
    if not g:
        send(chat_id, "No Popcorn game here yet - send /popcorn to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/popcorn_join_npc":
        err = add_npc("popcorn", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            popcorn_render(g)
        return True
    if cmd == "/popcorn_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= PC_LEN:
            send(chat_id, "⛔ Popcorn is 2-4 players (full).")
        else:
            g["players"].append(PC.new_player(uid, name))
            send(chat_id, f"🙋 <b>{html.escape(name)}</b> joined Popcorn.")
            popcorn_render(g)
        return True
    if cmd == "/popcorn_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            ev = []
            err = PC.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "🍿 Popcorn started!")
            if not err:
                popcorn_render(g, ev)
        return True
    if cmd == "/popcorn_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["popcorn"][str(chat_id)]
            send(chat_id, "🗑 Popcorn game cancelled.")
        return True
    if cmd == "/popcorn_rematch":
        ev, err = rematch_game(state, "popcorn", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/popcorn_move":
        actor = popcorn_actor_idx(g, uid)
        code = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        action, params = PC.parse_code(code)
        if actor is None:
            err = "not your turn"
        elif not action:
            err = "Usage: /popcorn_move &lt;button-code&gt;"
        else:
            ev = []
            err = PC.act(g, actor, action, params, ev)
            if not err:
                popcorn_render(g, ev)
                return True
        send(chat_id, f"⛔ {err}")
        return True
    return False


def popcorn_board_json(g, viewer_id=None):
    _actor = PC.current_index(g)
    if _actor is not None and g["players"][_actor].get("npc"):
        popcorn_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _popcorn_board_json(g, viewer_id)


def _popcorn_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    popcorn_board_json would re-enter autoplay."""
    board = PC.board_json(g, viewer_id)
    actor = board["actor"]
    board["is_player"] = any(p["user_id"] == viewer_id for p in g["players"])
    board["can_act"] = actor is not None and (
        g["players"][actor]["user_id"] == viewer_id or _is_npc(g["players"][actor]))
    return board


def popcorn_api_move(state, chat_id, user_id, body, replay=None):
    g = popcorn_get(state, chat_id)
    if not g:
        return [], "no Popcorn game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= PC_LEN:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(PC.new_player(user_id, iu_name))
        ev.append("🙋 joined Popcorn.")
    elif action == "join_npc":
        if g["phase"] != "lobby":
            return [], "game already started"
        err = add_npc("popcorn", g)
        if err:
            return [], err
        ev.append("🤖 NPC joined Popcorn.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = PC.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "popcorn", chat_id, user_id)
    else:
        actor = popcorn_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        if action == "move":
            action, params = PC.parse_code(body.get("code", ""))
        else:
            params = body.get("params") or {}
        if not action:
            return [], "unknown action"
        err = PC.act(g, actor, action, params, ev)
        if err:
            return [], err
    popcorn_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None



def _send_game_board(g, key, text, kb):
    """FB-0226/FB-0227: one board message in the chat (cover photo in the
    lobby, via send_board), deleting the previous board so the keyboard
    with the Mini App link is always on the last message — the pattern
    every other game uses, instead of DMing each player."""
    r = send_board(g, key, text, kb)
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old and old != g["board_message_id"]:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)
    return r


def _turn_ping_lines(g, cur):
    if cur is None:
        return []
    if _is_npc(cur):
        return ["👉 🤖 NPC is playing by itself…"]
    mention = (f'<a href="tg://user?id={cur["user_id"]}">'
               f'{html.escape(str(cur["name"]))}</a>')
    return [f"👉 {mention} - your move."]


# ============================================================ Harvest
HARVEST_RULES = HV.RULES
# FB-0241: Harvest tutorial, linked from the lobby message.
HV_HOW_TO_PLAY_URL = "https://youtu.be/ZIHu4NqatVs?si=Qac_vbYKaZ13Jple&t=87"
# FB-0245: official Harvest video, second lobby button.
HV_HOW_TO_PLAY_OFFICIAL_URL = "https://qrco.de/beRZMd"

def harvest_get(state, chat_id):
    return state.setdefault("harvest", {}).get(str(chat_id))

def _harvest_ensure_market(g):
    if not g.get("market_row"):
        g["market_row"] = []
    while len(g["market_row"]) < 2 and g.get("market_deck"):
        g["market_row"].append(g["market_deck"].pop())

def harvest_actor_idx(g, uid):
    cur = HV.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def harvest_board_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🌾 <b>Harvest lobby</b> ({len(g['players'])}/{HV.MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Harvest, add an NPC if you like, then ▶️ Start game "
                "— or open the Mini App below.")
    return HV.render_text(g)

def harvest_keyboard(g):
    # FB-0227: like every other game, the board keyboard always carries
    # the Mini App link (web_keyboard) — lobby, in play and game end.
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="harvest") or []
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Harvest", "callback_data": f"hv:join:{chat_id}"}]]
        if can_add_npc("harvest", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": f"hv:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("hv", g))
        kb.append([{"text": "▶️ Start game", "callback_data": f"hv:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play", "url": HV_HOW_TO_PLAY_URL}])
        kb.append([{"text": "🎥 How to play - OFFICIAL",
                    "url": HV_HOW_TO_PLAY_OFFICIAL_URL}])
        return kb + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": f"hv:rematch:{chat_id}"}]] + wk
    cur = HV.current_player(g)
    if cur is None:
        return wk
    actor = g["players"].index(cur)
    kb = []
    if g["phase"] == "sunrise":
        for opt in HV.sunrise_options(g, actor):
            kb.append([{"text": f"Sun {opt['value']} {opt.get('label', '')}"[:40],
                        "callback_data": f"hv:sun:{chat_id}:{opt['index']}"}])
    elif g["phase"] == "placement":
        for opt in HV.available_spaces(g, actor):
            kb.append([{"text": opt["label"][:40],
                        "callback_data": f"hv:pl:{chat_id}:{opt['id']}"}])
    elif g["phase"] in ("setup", "pending"):
        for opt in HV.pending_options(g)[:12]:
            if not opt.get("enabled", True):
                continue
            kb.append([{"text": opt["label"][:40],
                        "callback_data": f"hv:act:{chat_id}:{opt['id']}"}])
    return kb + wk

def harvest_render(g, events=None, replay=None, viewer_id=None):
    # FB-0230: the NPC plays by itself — resolve its steps before
    # posting the board (cafebaras/lodge pattern).
    ev = events if events is not None else []
    if replay is None:
        HV.autoplay_npcs(g, ev)
    else:
        HV.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _harvest_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, HV.current_player(g))
    text = "\n".join(lines + [harvest_board_text(g)])
    _send_game_board(g, "harvest", text, harvest_keyboard(g))

def harvest_board_json(g, viewer_id=None):
    # FB-0230: a game left on an NPC turn (e.g. from before autoplay)
    # unsticks as soon as the Mini App polls it.
    cur0 = HV.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        harvest_render(g, [])
    return _harvest_board_json(g, viewer_id)


def _harvest_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    harvest_board_json would re-enter autoplay."""
    me = next((i for i,p in enumerate(g["players"]) if p["user_id"]==viewer_id), None)
    cur = HV.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat, no private choices
    board = HV.state_for_player(g, view)
    can_act = (board.get("phase") in ("setup", "sunrise", "placement", "pending")
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor, "can_act": can_act,
                  "is_player": me is not None, "me": me if me is not None else 0,
                  "max_players": HV.MAX_PLAYERS, "rules": HV.RULES,
                  "log": board.get("events", [])})
    return board

def handle_harvest(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("harvest", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/harvest_rules":
        send(chat_id, HV.RULES); return True
    if cmd == "/harvest":
        if not g:
            g = HV.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            _harvest_ensure_market(g)
            harvest_render(g, [f"🌾 Harvest game created by {name}!"])
        else:
            # FB-0227: re-show the board (with its Mini App link) instead
            # of "already running"; a finished game shows Rematch.
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            harvest_render(g)
        return True
    if not g:
        send(chat_id, "No Harvest game here yet - send /harvest to create one."); return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/harvest_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= HV.MAX_PLAYERS:
            send(chat_id, "⛔ Harvest is 1-4 players (full).")
        else:
            g["players"].append(HV.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Harvest.")
            harvest_render(g)
        return True
    if cmd == "/harvest_join_npc":
        err = add_npc("harvest", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            harvest_render(g)
        return True
    if cmd == "/harvest_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = HV.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🌾 Harvest started!")
            if not err:
                _harvest_ensure_market(g)
                harvest_render(g)
        return True
    if cmd == "/harvest_rematch":
        ev, err = rematch_game(state, "harvest", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!"); return True
    if cmd == "/harvest_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Harvest game cancelled.")
        return True
    if cmd == "/harvest_pick":
        actor = harvest_actor_idx(g, uid)
        if actor is None: send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2: send(chat_id, "Usage: /harvest_pick <display_index 1-based>"); return True
        try:
            idx = int(parts[1]) - 1
        except ValueError:
            send(chat_id, "Usage: /harvest_pick <display_index 1-based>"); return True
        err = HV.pick_sunrise(g, actor, idx)
        if err: send(chat_id, f"⛔ {err}"); return True
        harvest_render(g); return True
    if cmd == "/harvest_place":
        actor = harvest_actor_idx(g, uid)
        if actor is None: send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2: send(chat_id, "Usage: /harvest_place <space_id>"); return True
        err = HV.place_wheelbarrow(g, actor, parts[1])
        if err: send(chat_id, f"⛔ {err}"); return True
        harvest_render(g); return True
    if cmd == "/harvest_act":
        actor = harvest_actor_idx(g, uid)
        if actor is None: send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2: send(chat_id, "Usage: /harvest_act <action_id>"); return True
        err = HV.apply_action(g, actor, parts[1])
        if err: send(chat_id, f"⛔ {err}"); return True
        harvest_render(g); return True
    return False

def harvest_api_move(state, chat_id, user_id, body, replay=None):
    g = harvest_get(state, chat_id)
    if not g: return [], "no Harvest game in that chat"
    action = body.get("action"); ev=[]
    # Replay ticks: solo Mayor Gairy resolves inside the human's
    # move, so the snapshotter is threaded into the move itself
    # (harvest_render's autoplay then only adds NPC-seat frames,
    # which a solo game never has - the two never overlap).
    on_step = (_replay_snapshotter(replay, _harvest_board_json,
                                   user_id)
               if replay is not None else None)
    if action == "join":
        if g["phase"] != "lobby": return [], "already started"
        if any(p["user_id"]==user_id for p in g["players"]): return ev, None
        iu_name = (init_user(body.get("init_data","")) or (None, "Player"))[1]
        g["players"].append(HV.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby": return [], "already started"
        err = add_npc("harvest", g)
        if err: return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby": return [], "already started"
        err = HV.start_game(g)
        if err: return [], err
        _harvest_ensure_market(g); ev.append("started")
    elif action == "pick_sunrise":
        actor = harvest_actor_idx(g, user_id)
        if actor is None: return [], "not your turn"
        try:
            idx = int(body.get("index", 0))
        except (TypeError, ValueError):
            return [], "invalid sunrise index"
        err = HV.pick_sunrise(g, actor, idx, on_step=on_step)
        if err: return [], err
    elif action == "place":
        actor = harvest_actor_idx(g, user_id)
        if actor is None: return [], "not your turn"
        err = HV.place_wheelbarrow(g, actor, str(body.get("space_id","")),
                                  on_step=on_step)
        if err: return [], err
    elif action == "act":
        actor = harvest_actor_idx(g, user_id)
        if actor is None: return [], "not your turn"
        err = HV.apply_action(g, actor, str(body.get("choice","")),
                              on_step=on_step)
        if err: return [], err
    elif action == "rematch":
        return rematch_game(state, "harvest", chat_id, user_id)
    else:
        return [], "unknown action"
    harvest_render(g, ev, replay=replay, viewer_id=user_id); return ev, None

# ============================================================ River Valley Glassworks
RVG_RULES = RV.RULES
# FB-0240: RVG tutorial, linked from the lobby message.
RVG_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=Te14hvoJ0JQ"

def rvg_get(state, chat_id):
    return state.setdefault("rivervalleyglassworks", {}).get(str(chat_id))

def rvg_actor_idx(g, uid):
    cur = RV.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def rvg_board_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🫙 <b>River Valley Glassworks lobby</b> "
                f"({len(g['players'])}/{RV.MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join River Valley Glassworks, add an NPC if you like, "
                "then ▶️ Start game — or open the Mini App below.")
    return RV.render_text(g)

def rvg_keyboard(g):
    # FB-0226: like every other game, the board keyboard always carries
    # the Mini App link (web_keyboard) — lobby, in play and game end.
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="rivervalleyglassworks") or []
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join River Valley Glassworks",
                "callback_data": f"rv:join:{chat_id}"}]]
        if can_add_npc("rivervalleyglassworks", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": f"rv:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("rv", g))
        kb.append([{"text": "▶️ Start game", "callback_data": f"rv:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play", "url": RVG_HOW_TO_PLAY_URL}])
        return kb + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"rv:rematch:{chat_id}"}]] + wk
    kb = []
    if g["phase"] == "pending":
        for opt in RV.pending_options(g)[:14]:
            if not opt.get("enabled", True):
                continue
            kb.append([{"text": opt["label"][:56],
                        "callback_data": f"rv:act:{chat_id}:{opt['id']}"}])
    return kb + wk

def rvg_render(g, events=None):
    # FB-0230: the NPC plays by itself — resolve its turns before
    # posting the board (cafebaras/lodge pattern).
    ev = events if events is not None else []
    RV.autoplay_npcs(g, ev)
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, RV.current_player(g))
    text = "\n".join(lines + [rvg_board_text(g)])
    _send_game_board(g, "rivervalleyglassworks", text, rvg_keyboard(g))

def rvg_board_json(g, viewer_id=None):
    # FB-0230: a game left on an NPC turn unsticks on Mini App poll.
    cur0 = RV.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        rvg_render(g, [])
    me = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    cur = RV.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat
    if g["players"]:
        board = RV.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "pending"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor, "can_act": can_act,
                  "is_player": me is not None, "me": me if me is not None else 0,
                  "max_players": RV.MAX_PLAYERS, "rules": RV.RULES,
                  "log": board.get("events", [])})
    return board

def handle_rvg(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("rivervalleyglassworks", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/rvg_rules":
        send(chat_id, RV.RULES); return True
    if cmd == "/rvg":
        if not g:
            g = RV.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            rvg_render(g, [f"🫙 River Valley Glassworks game created by {name}!"])
        else:
            # FB-0226: re-show the board (with its Mini App link) instead
            # of "already running"; a finished game shows Rematch.
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            rvg_render(g)
        return True
    if not g:
        send(chat_id, "No River Valley Glassworks game here yet - send /rvg to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/rvg_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= RV.MAX_PLAYERS:
            send(chat_id, "⛔ River Valley Glassworks is 2-5 players (full).")
        else:
            g["players"].append(RV.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined River Valley Glassworks.")
            rvg_render(g)
        return True
    if cmd == "/rvg_join_npc":
        err = add_npc("rivervalleyglassworks", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            rvg_render(g)
        return True
    if cmd == "/rvg_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = RV.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🫙 River Valley Glassworks started!")
            if not err:
                rvg_render(g)
        return True
    if cmd == "/rvg_rematch":
        ev, err = rematch_game(state, "rivervalleyglassworks", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/rvg_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 River Valley Glassworks game cancelled.")
        return True
    if cmd == "/rvg_act":
        actor = rvg_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /rvg_act <action_id>"); return True
        err = RV.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        rvg_render(g); return True
    return False

def rvg_api_move(state, chat_id, user_id, body, replay=None):
    # replay accepted for the uniform api_move signature (TV
    # adapter); RVG has no NPC replay ticks, so it stays empty.
    g = rvg_get(state, chat_id)
    if not g:
        return [], "no River Valley Glassworks game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(RV.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("rivervalleyglassworks", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = RV.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = rvg_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = RV.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "rivervalleyglassworks", chat_id, user_id)
    else:
        return [], "unknown action"
    rvg_render(g, ev); return ev, None


# ============================================================ Knarr
KNARR_RULES = KN.RULES
# FB-0277: tutorial Annalisa linked for the 🎥 How to play button.
KNARR_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=vTdIdRR_vm0"

def knarr_get(state, chat_id):
    return state.setdefault("knarr", {}).get(str(chat_id))

def knarr_actor_idx(g, uid):
    cur = KN.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def knarr_board_text(g):
    return KN.render_text(g)

def knarr_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="knarr") or []
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Knarr", "callback_data": f"kn:join:{chat_id}"}]]
        if can_add_npc("knarr", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": f"kn:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("kn", g))
        kb.append([{"text": "▶️ Start game", "callback_data": f"kn:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play", "url": KNARR_HOW_TO_PLAY_URL}])
        return kb + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"kn:rematch:{chat_id}"}]] + wk
    kb = []
    for opt in KN.pending_options(g)[:14]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"kn:act:{chat_id}:{opt['id']}"}])
    return kb + wk

def knarr_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    KN.rescue_stuck(g)  # heal pre-fix saved games (None board slots)
    if replay is None:
        KN.autoplay_npcs(g)
    else:
        KN.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _knarr_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, KN.current_player(g))
    text = "\n".join(lines + [knarr_board_text(g)])
    _send_game_board(g, "knarr", text, knarr_keyboard(g))

def knarr_board_json(g, viewer_id=None):
    KN.rescue_stuck(g)  # heal pre-fix saved games (None board slots)
    cur0 = KN.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        knarr_render(g, [])
    return _knarr_board_json(g, viewer_id)


def _knarr_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = KN.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = KN.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": KN.MAX_PLAYERS, "rules": KN.RULES,
                  "log": board.get("events", [])})
    return board

def handle_knarr(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("knarr", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/knarr_rules":
        send(chat_id, KN.RULES); return True
    if cmd == "/knarr":
        if not g:
            g = KN.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            knarr_render(g, [f"⛵ Knarr game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            knarr_render(g)
        return True
    if not g:
        send(chat_id, "No Knarr game here yet - send /knarr to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/knarr_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= KN.MAX_PLAYERS:
            send(chat_id, "⛔ Knarr is 2-4 players (full).")
        else:
            g["players"].append(KN.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Knarr.")
            knarr_render(g)
        return True
    if cmd == "/knarr_join_npc":
        err = add_npc("knarr", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            knarr_render(g)
        return True
    if cmd == "/knarr_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = KN.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "⛵ Knarr started!")
            if not err:
                knarr_render(g)
        return True
    if cmd == "/knarr_rematch":
        ev, err = rematch_game(state, "knarr", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/knarr_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Knarr game cancelled.")
        return True
    if cmd == "/knarr_act":
        actor = knarr_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /knarr_act <action_id>"); return True
        err = KN.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        knarr_render(g); return True
    return False

def knarr_api_move(state, chat_id, user_id, body, replay=None):
    g = knarr_get(state, chat_id)
    if not g:
        return [], "no Knarr game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(KN.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("knarr", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = KN.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = knarr_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = KN.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "knarr", chat_id, user_id)
    else:
        return [], "unknown action"
    knarr_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Agent Avenue
AGENTAVENUE_RULES = AA.RULES
# FB-0279: tutorial Annalisa linked for the 🎥 How to play button.
AGENTAVENUE_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=BrNGWU092Dc"

def agentavenue_get(state, chat_id):
    return state.setdefault("agentavenue", {}).get(str(chat_id))

def agentavenue_actor_idx(g, uid):
    cur = AA.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def agentavenue_board_text(g):
    return AA.render_text(g)

def agentavenue_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="agentavenue") or []
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Agent Avenue",
                "callback_data": f"aa:join:{chat_id}"}]]
        if can_add_npc("agentavenue", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"aa:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("aa", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"aa:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": AGENTAVENUE_HOW_TO_PLAY_URL}])
        return kb + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"aa:rematch:{chat_id}"}]] + wk
    kb = []
    for opt in AA.pending_options(g)[:16]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"aa:act:{chat_id}:{opt['id']}"}])
    return kb + wk

def agentavenue_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        AA.autoplay_npcs(g)
    else:
        AA.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _agentavenue_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, AA.current_player(g))
    text = "\n".join(lines + [agentavenue_board_text(g)])
    _send_game_board(g, "agentavenue", text, agentavenue_keyboard(g))

def agentavenue_board_json(g, viewer_id=None):
    cur0 = AA.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        agentavenue_render(g, [])
    return _agentavenue_board_json(g, viewer_id)


def _agentavenue_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = AA.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = AA.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": AA.MAX_PLAYERS, "rules": AA.RULES,
                  "log": board.get("events", [])})
    return board

def handle_agentavenue(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("agentavenue", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/agentavenue_rules":
        send(chat_id, AA.RULES); return True
    if cmd == "/agentavenue":
        if not g:
            g = AA.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            agentavenue_render(g, [f"🕵️ Agent Avenue game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            agentavenue_render(g)
        return True
    if not g:
        send(chat_id, "No Agent Avenue game here yet - send /agentavenue to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/agentavenue_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= AA.MAX_PLAYERS:
            send(chat_id, "⛔ Agent Avenue is 2 players (full).")
        else:
            g["players"].append(AA.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Agent Avenue.")
            agentavenue_render(g)
        return True
    if cmd == "/agentavenue_join_npc":
        err = add_npc("agentavenue", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            agentavenue_render(g)
        return True
    if cmd == "/agentavenue_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = AA.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🕵️ Agent Avenue started!")
            if not err:
                agentavenue_render(g)
        return True
    if cmd == "/agentavenue_rematch":
        ev, err = rematch_game(state, "agentavenue", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/agentavenue_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Agent Avenue game cancelled.")
        return True
    if cmd == "/agentavenue_act":
        actor = agentavenue_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /agentavenue_act <action_id>"); return True
        err = AA.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        agentavenue_render(g); return True
    return False

def agentavenue_api_move(state, chat_id, user_id, body, replay=None):
    g = agentavenue_get(state, chat_id)
    if not g:
        return [], "no Agent Avenue game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= AA.MAX_PLAYERS:
            return [], "Agent Avenue is 2 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(AA.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("agentavenue", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = AA.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = agentavenue_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = AA.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "agentavenue", chat_id, user_id)
    else:
        return [], "unknown action"
    agentavenue_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Solstis
SOLSTIS_RULES = SO.RULES

def solstis_get(state, chat_id):
    return state.setdefault("solstis", {}).get(str(chat_id))

def solstis_actor_idx(g, uid):
    cur = SO.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

# FB-0292/FB-0293: tutorials Annalisa linked for the 🎥 buttons.
SO_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=25ajzBg0urA"
SO_HOW_TO_PLAY_FIREFLY_URL = \
    "https://youtu.be/Y4eAy_7EBvQ?si=irPxSQQEjg6cnu2Q&t=30"
# FB-0295: Firefly expansion rulebook Annalisa sent, saved in assets.
SO_FIREFLY_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/solstis/firefly-rulebook.pdf"


def solstis_board_text(g):
    return SO.render_text(g)

def solstis_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="solstis") or []
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Solstis",
                "callback_data": f"so:join:{chat_id}"}]]
        if can_add_npc("solstis", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"so:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("so", g))
        # FB-0286: lobby toggles for the Firefly expansion and
        # the Evil Spirit.
        kb.append([{"text": "🌟 Fireflies: "
                            + ("on" if g.get("firefly") else "off"),
                    "callback_data": f"so:firefly:{chat_id}"},
                   {"text": "👹 Evil Spirit: "
                            + ("on" if g.get("evil_spirit")
                               else "off"),
                    "callback_data": f"so:evil:{chat_id}"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"so:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": SO_HOW_TO_PLAY_URL}])
        kb.append([{"text": "🎥 How to play - Base game + "
                            "Firefly expansion",
                    "url": SO_HOW_TO_PLAY_FIREFLY_URL}])
        kb.append([{"text": "📖 Firefly expansion rulebook",
                    "url": SO_FIREFLY_RULEBOOK_URL}])
        return kb + wk
    # FB-0297: Firefly rulebook button for the whole game, not
    # only in the lobby.
    rulebook = [[{"text": "📖 Firefly expansion rulebook",
                  "url": SO_FIREFLY_RULEBOOK_URL}]]
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"so:rematch:{chat_id}"}]] \
            + rulebook + wk
    # No action buttons in chat: capture options would reveal which
    # private hand tile matches which display tile.  Play by tapping
    # tiles in the Mini App (button below).
    return rulebook + wk

def solstis_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        SO.autoplay_npcs(g)
    else:
        SO.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _solstis_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, SO.current_player(g))
    text = "\n".join(lines + [solstis_board_text(g)])
    _send_game_board(g, "solstis", text, solstis_keyboard(g))

def solstis_board_json(g, viewer_id=None):
    cur0 = SO.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        solstis_render(g, [])
    return _solstis_board_json(g, viewer_id)


SOLSTIS_DEMO_USER_ID = -999001


def solstis_demo_board():
    """Seeded dummy Solstis board for load-time measurement in a plain
    browser (2026-12-24, Albert: 'expose a game you can reach without
    telegram signature and try live').  Built fresh from a fixed seed
    on every call: no real state is read or written, no Telegram
    messages are sent (_solstis_board_json is the pure snapshot), and
    the demo chat_id 0 / user -999001 can never collide with a real
    chat or player.  Real routes still require signed initData."""
    import random as _random
    rng = _random.Random(20261224)
    g = SO.new_game(0, SOLSTIS_DEMO_USER_ID, "Demo")
    g["players"].append({**SO.new_player(-1, "🤖 NPC"),
                         **_npc_player(-1, "🤖 NPC")})
    SO.start_game(g, rng=rng)
    g["current"] = g["first_player"] = 0  # demo player to move
    board = _solstis_board_json(g, SOLSTIS_DEMO_USER_ID)
    board["demo"] = True
    return board

def _solstis_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = SO.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = SO.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": SO.MAX_PLAYERS, "rules": SO.RULES,
                  "log": board.get("events", [])})
    return board

def handle_solstis(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("solstis", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/solstis_rules":
        send(chat_id, SO.RULES); return True
    if cmd == "/solstis":
        if not g:
            g = SO.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            solstis_render(g, [f"🏔️ Solstis game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            solstis_render(g)
        return True
    if not g:
        send(chat_id, "No Solstis game here yet - send /solstis to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/solstis_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= SO.MAX_PLAYERS:
            send(chat_id, "⛔ Solstis is 2 players (full).")
        else:
            g["players"].append(SO.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Solstis.")
            solstis_render(g)
        return True
    if cmd == "/solstis_join_npc":
        err = add_npc("solstis", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            solstis_render(g)
        return True
    if cmd in ("/solstis_firefly", "/solstis_evil"):
        opt = "firefly" if cmd == "/solstis_firefly" \
            else "evil_spirit"
        label = "🌟 Fireflies" if opt == "firefly" \
            else "👹 Evil Spirit"
        arg = parts[1].lower() if len(parts) > 1 else ""
        value = (arg in ("on", "yes", "true", "1") if arg
                 else not g.get(opt))
        err = SO.set_option(g, opt, value)
        send(chat_id, f"⛔ {err}" if err else
             f"{label} {'enabled' if g.get(opt) else 'disabled'}.")
        if not err:
            solstis_render(g)
        return True
    if cmd == "/solstis_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = SO.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🏔️ Solstis started!")
            if not err:
                solstis_render(g)
        return True
    if cmd == "/solstis_rematch":
        ev, err = rematch_game(state, "solstis", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/solstis_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Solstis game cancelled.")
        return True
    if cmd == "/solstis_act":
        actor = solstis_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /solstis_act <action_id>"); return True
        err = SO.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        solstis_render(g); return True
    return False

def solstis_api_move(state, chat_id, user_id, body, replay=None):
    g = solstis_get(state, chat_id)
    if not g:
        return [], "no Solstis game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= SO.MAX_PLAYERS:
            return [], "Solstis is 2 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(SO.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("solstis", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action in ("firefly", "evil"):
        opt = "firefly" if action == "firefly" else "evil_spirit"
        value = body.get("enabled")
        err = SO.set_option(g, opt, not g.get(opt)
                            if value is None else bool(value))
        if err:
            return [], err
        ev.append(("🌟 Fireflies " if opt == "firefly"
                   else "👹 Evil Spirit ")
                  + ("enabled" if g.get(opt) else "disabled"))
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = SO.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = solstis_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = SO.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "solstis", chat_id, user_id)
    else:
        return [], "unknown action"
    solstis_render(g, ev, replay=replay, viewer_id=user_id); return ev, None



# ============================================================ Coffee Rush
COFFEERUSH_RULES = CR.RULES
# FB-0306: tutorial Annalisa linked for the 🎥 How to play button.
CR_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=Vgdu9Ktm-SM"
# FB-0304: rulebook Annalisa attached, saved in assets.
CR_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/coffeerush/rulebook.pdf"

def coffeerush_get(state, chat_id):
    return state.setdefault("coffeerush", {}).get(str(chat_id))

def coffeerush_actor_idx(g, uid):
    cur = CR.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def coffeerush_board_text(g):
    return CR.render_text(g)

def coffeerush_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="coffeerush") or []
    rulebook = [[{"text": "📖 Rulebook", "url": CR_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Coffee Rush",
                "callback_data": f"cr:join:{chat_id}"}]]
        if can_add_npc("coffeerush", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"cr:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("cr", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"cr:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": CR_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"cr:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in CR.pending_options(g)[:20]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"cr:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def coffeerush_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        CR.autoplay_npcs(g)
    else:
        CR.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _coffeerush_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, CR.current_player(g))
    text = "\n".join(lines + [coffeerush_board_text(g)])
    _send_game_board(g, "coffeerush", text, coffeerush_keyboard(g))

def coffeerush_board_json(g, viewer_id=None):
    cur0 = CR.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        coffeerush_render(g, [])
    return _coffeerush_board_json(g, viewer_id)


def _coffeerush_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = CR.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = CR.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": CR.MAX_PLAYERS, "rules": CR.RULES,
                  "log": board.get("events", [])})
    return board

def handle_coffeerush(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("coffeerush", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/coffeerush_rules":
        send(chat_id, CR.RULES); return True
    if cmd == "/coffeerush":
        if not g:
            g = CR.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            coffeerush_render(g, [f"☕ Coffee Rush game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            coffeerush_render(g)
        return True
    if not g:
        send(chat_id, "No Coffee Rush game here yet - send /coffeerush to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/coffeerush_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= CR.MAX_PLAYERS:
            send(chat_id, "⛔ Coffee Rush is 2-4 players (full).")
        else:
            g["players"].append(CR.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Coffee Rush.")
            coffeerush_render(g)
        return True
    if cmd == "/coffeerush_join_npc":
        err = add_npc("coffeerush", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            coffeerush_render(g)
        return True
    if cmd == "/coffeerush_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = CR.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "☕ Coffee Rush started!")
            if not err:
                coffeerush_render(g)
        return True
    if cmd == "/coffeerush_rematch":
        ev, err = rematch_game(state, "coffeerush", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/coffeerush_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Coffee Rush game cancelled.")
        return True
    if cmd == "/coffeerush_act":
        actor = coffeerush_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /coffeerush_act <action_id>"); return True
        err = CR.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        coffeerush_render(g); return True
    return False

def coffeerush_api_move(state, chat_id, user_id, body, replay=None):
    g = coffeerush_get(state, chat_id)
    if not g:
        return [], "no Coffee Rush game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= CR.MAX_PLAYERS:
            return [], "Coffee Rush is 2-4 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(CR.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("coffeerush", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = CR.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = coffeerush_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = CR.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "coffeerush", chat_id, user_id)
    else:
        return [], "unknown action"
    coffeerush_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Point Salad
POINTSALAD_RULES = PS.RULES
# FB-0316: tutorial Annalisa linked for the 🎥 How to play button.
PS_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=yi3wODxl8RM"
# FB-0323: rulebook Annalisa attached, saved in assets.
PS_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/pointsalad/rulebook.pdf"

def pointsalad_get(state, chat_id):
    return state.setdefault("pointsalad", {}).get(str(chat_id))

def pointsalad_actor_idx(g, uid):
    cur = PS.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def pointsalad_board_text(g):
    return PS.render_text(g)

def pointsalad_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="pointsalad") or []
    rulebook = [[{"text": "📖 Rulebook", "url": PS_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Point Salad",
                "callback_data": f"ps:join:{chat_id}"}]]
        if can_add_npc("pointsalad", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"ps:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ps", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"ps:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": PS_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"ps:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in PS.pending_options(g)[:20]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"ps:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def pointsalad_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        PS.autoplay_npcs(g)
    else:
        PS.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _pointsalad_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, PS.current_player(g))
    text = "\n".join(lines + [pointsalad_board_text(g)])
    _send_game_board(g, "pointsalad", text, pointsalad_keyboard(g))

def pointsalad_board_json(g, viewer_id=None):
    cur0 = PS.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        pointsalad_render(g, [])
    return _pointsalad_board_json(g, viewer_id)


def _pointsalad_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = PS.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = PS.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": PS.MAX_PLAYERS, "rules": PS.RULES,
                  "log": board.get("events", [])})
    return board

def handle_pointsalad(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("pointsalad", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/pointsalad_rules":
        send(chat_id, PS.RULES); return True
    if cmd == "/pointsalad":
        if not g:
            g = PS.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            pointsalad_render(g, [f"🥗 Point Salad game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            pointsalad_render(g)
        return True
    if not g:
        send(chat_id, "No Point Salad game here yet - send /pointsalad to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/pointsalad_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= PS.MAX_PLAYERS:
            send(chat_id, "⛔ Point Salad is 2-6 players (full).")
        else:
            g["players"].append(PS.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Point Salad.")
            pointsalad_render(g)
        return True
    if cmd == "/pointsalad_join_npc":
        err = add_npc("pointsalad", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            pointsalad_render(g)
        return True
    if cmd == "/pointsalad_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = PS.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🥗 Point Salad started!")
            if not err:
                pointsalad_render(g)
        return True
    if cmd == "/pointsalad_rematch":
        ev, err = rematch_game(state, "pointsalad", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/pointsalad_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Point Salad game cancelled.")
        return True
    if cmd == "/pointsalad_act":
        actor = pointsalad_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /pointsalad_act <action_id>"); return True
        err = PS.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        pointsalad_render(g); return True
    return False

def pointsalad_api_move(state, chat_id, user_id, body, replay=None):
    g = pointsalad_get(state, chat_id)
    if not g:
        return [], "no Point Salad game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= PS.MAX_PLAYERS:
            return [], "Point Salad is 2-6 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(PS.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("pointsalad", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = PS.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = pointsalad_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = PS.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "pointsalad", chat_id, user_id)
    else:
        return [], "unknown action"
    pointsalad_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Forest Shuffle
FORESTSHUFFLE_RULES = FS.RULES
# FB-0317: tutorial Annalisa linked for the 🎥 How to play button.
FO_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=JYMnMZNg7mw"
# FB-0308: rulebook saved in assets.
FO_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/forestshuffle/rulebook.pdf"

def forestshuffle_get(state, chat_id):
    return state.setdefault("forestshuffle", {}).get(str(chat_id))

def forestshuffle_actor_idx(g, uid):
    cur = FS.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def forestshuffle_board_text(g):
    return FS.render_text(g)

def forestshuffle_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="forestshuffle") or []
    rulebook = [[{"text": "📖 Rulebook", "url": FO_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Forest Shuffle",
                "callback_data": f"fo:join:{chat_id}"}]]
        if can_add_npc("forestshuffle", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"fo:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("fo", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"fo:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": FO_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"fo:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in FS.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"fo:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def forestshuffle_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        FS.autoplay_npcs(g)
    else:
        FS.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _forestshuffle_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, FS.current_player(g))
    text = "\n".join(lines + [forestshuffle_board_text(g)])
    _send_game_board(g, "forestshuffle", text, forestshuffle_keyboard(g))

def forestshuffle_board_json(g, viewer_id=None):
    cur0 = FS.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        forestshuffle_render(g, [])
    return _forestshuffle_board_json(g, viewer_id)


def _forestshuffle_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = FS.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = FS.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") in ("play", "draft")
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": FS.MAX_PLAYERS, "rules": FS.RULES,
                  "log": board.get("events", [])})
    return board

def handle_forestshuffle(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("forestshuffle", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/forestshuffle_rules":
        send(chat_id, FS.RULES); return True
    if cmd == "/forestshuffle":
        if not g:
            g = FS.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            forestshuffle_render(g, [f"🌲 Forest Shuffle game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            forestshuffle_render(g)
        return True
    if not g:
        send(chat_id, "No Forest Shuffle game here yet - send /forestshuffle to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/forestshuffle_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= FS.MAX_PLAYERS:
            send(chat_id, "⛔ Forest Shuffle is 2-5 players (full).")
        else:
            g["players"].append(FS.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Forest Shuffle.")
            forestshuffle_render(g)
        return True
    if cmd == "/forestshuffle_join_npc":
        err = add_npc("forestshuffle", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            forestshuffle_render(g)
        return True
    if cmd == "/forestshuffle_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = FS.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🌲 Forest Shuffle started!")
            if not err:
                forestshuffle_render(g)
        return True
    if cmd == "/forestshuffle_rematch":
        ev, err = rematch_game(state, "forestshuffle", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/forestshuffle_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Forest Shuffle game cancelled.")
        return True
    if cmd == "/forestshuffle_act":
        actor = forestshuffle_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /forestshuffle_act <action_id>"); return True
        err = FS.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        forestshuffle_render(g); return True
    return False

def forestshuffle_api_move(state, chat_id, user_id, body, replay=None):
    g = forestshuffle_get(state, chat_id)
    if not g:
        return [], "no Forest Shuffle game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= FS.MAX_PLAYERS:
            return [], "Forest Shuffle is 2-5 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(FS.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("forestshuffle", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = FS.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = forestshuffle_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = FS.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "forestshuffle", chat_id, user_id)
    else:
        return [], "unknown action"
    forestshuffle_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ The Crew
THECREW_RULES = TC.RULES
# FB-0319: tutorial Annalisa linked for the 🎥 How to play button.
TC_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=AaVok8IfM_s"
# FB-0326: rulebook Annalisa attached, saved in assets (Mission
# Deep Sea rulebook; core rules shared with Planet Nine).
TC_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/thecrew/rulebook.pdf"

def thecrew_get(state, chat_id):
    return state.setdefault("thecrew", {}).get(str(chat_id))

def thecrew_actor_idx(g, uid):
    cur = TC.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    if cur.get("jarvis"):
        # The commander decides for JARVIS.
        cmd = g["players"][g["commander"]]
        return g["commander"] if cmd["user_id"] == uid or _is_npc(cmd) else None
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def _thecrew_sender_idx(g, uid, choice):
    """comm<card> and lobby mission<N>/mode_* come from the sender's
    own seat, not the current actor."""
    if str(choice).startswith(("comm", "mission", "mode_")):
        return next((i for i, p in enumerate(g["players"])
                     if p["user_id"] == uid), None)
    return thecrew_actor_idx(g, uid)

def thecrew_board_text(g):
    return TC.render_text(g)

def thecrew_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="thecrew") or []
    rulebook = [[{"text": "📖 Rulebook", "url": TC_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join The Crew",
                "callback_data": f"tc:join:{chat_id}"}]]
        if can_add_npc("thecrew", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"tc:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("tc", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"tc:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": TC_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"tc:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in TC.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"tc:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def thecrew_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        TC.autoplay_npcs(g)
    else:
        TC.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _thecrew_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, TC.current_player(g))
    text = "\n".join(lines + [thecrew_board_text(g)])
    _send_game_board(g, "thecrew", text, thecrew_keyboard(g))

def thecrew_board_json(g, viewer_id=None):
    cur0 = TC.current_player(g)
    if cur0 is not None and (_is_npc(cur0) or (
            cur0.get("jarvis")
            and _is_npc(g["players"][g["commander"]]))):
        thecrew_render(g, [])
    return _thecrew_board_json(g, viewer_id)


def _thecrew_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = TC.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and (_is_npc(cur) or (
        cur.get("jarvis") and _is_npc(g["players"][g["commander"]])))
    jarvis_mine = cur is not None and cur.get("jarvis") \
        and me == g["commander"]
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = TC.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn or jarvis_mine))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": TC.MAX_PLAYERS, "rules": TC.RULES,
                  "log": board.get("events", [])})
    return board

def handle_thecrew(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("thecrew", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/thecrew_rules":
        send(chat_id, TC.RULES); return True
    if cmd == "/thecrew":
        if not g:
            g = TC.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            thecrew_render(g, [f"🚀 The Crew game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            thecrew_render(g)
        return True
    if not g:
        send(chat_id, "No The Crew game here yet - send /thecrew to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/thecrew_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= TC.MAX_PLAYERS:
            send(chat_id, "⛔ The Crew is 2-5 players (full).")
        else:
            g["players"].append(TC.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined The Crew.")
            thecrew_render(g)
        return True
    if cmd == "/thecrew_join_npc":
        err = add_npc("thecrew", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            thecrew_render(g)
        return True
    if cmd == "/thecrew_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = TC.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🚀 The Crew started!")
            if not err:
                thecrew_render(g)
        return True
    if cmd == "/thecrew_rematch":
        ev, err = rematch_game(state, "thecrew", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/thecrew_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 The Crew game cancelled.")
        return True
    if cmd == "/thecrew_act":
        if len(parts) < 2:
            send(chat_id, "Usage: /thecrew_act <action_id>"); return True
        actor = _thecrew_sender_idx(g, uid, parts[1])
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        err = TC.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        thecrew_render(g); return True
    return False

def thecrew_api_move(state, chat_id, user_id, body, replay=None):
    g = thecrew_get(state, chat_id)
    if not g:
        return [], "no The Crew game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= TC.MAX_PLAYERS:
            return [], "The Crew is 2-5 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(TC.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("thecrew", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = TC.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        choice = str(body.get("choice") or body.get("action_id") or "")
        actor = _thecrew_sender_idx(g, user_id, choice)
        if actor is None:
            return [], "not your turn"
        err = TC.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "thecrew", chat_id, user_id)
    else:
        return [], "unknown action"
    thecrew_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Potion Explosion
POTIONEXPLOSION_RULES = PE.RULES
# FB-0318: tutorial Annalisa linked for the 🎥 How to play button.
PE_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=3jDdSsfCTRQ"
# FB-0324: rulebook Annalisa attached, saved in assets.
PE_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/potionexplosion/rulebook.pdf"

def potionexplosion_get(state, chat_id):
    return state.setdefault("potionexplosion", {}).get(str(chat_id))

def potionexplosion_actor_idx(g, uid):
    cur = PE.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def potionexplosion_board_text(g):
    return PE.render_text(g)

def potionexplosion_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="potionexplosion") or []
    rulebook = [[{"text": "📖 Rulebook", "url": PE_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Potion Explosion",
                "callback_data": f"pe:join:{chat_id}"}]]
        if can_add_npc("potionexplosion", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"pe:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("pe", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"pe:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": PE_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"pe:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in PE.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"pe:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def potionexplosion_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        PE.autoplay_npcs(g)
    else:
        PE.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _potionexplosion_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, PE.current_player(g))
    text = "\n".join(lines + [potionexplosion_board_text(g)])
    _send_game_board(g, "potionexplosion", text, potionexplosion_keyboard(g))

def potionexplosion_board_json(g, viewer_id=None):
    cur0 = PE.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        potionexplosion_render(g, [])
    return _potionexplosion_board_json(g, viewer_id)


def _potionexplosion_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = PE.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = PE.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") in ("play", "draft")
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": PE.MAX_PLAYERS, "rules": PE.RULES,
                  "log": board.get("events", [])})
    return board

def handle_potionexplosion(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("potionexplosion", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/potionexplosion_rules":
        send(chat_id, PE.RULES); return True
    if cmd == "/potionexplosion":
        if not g:
            g = PE.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            potionexplosion_render(g, [f"🧪 Potion Explosion game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            potionexplosion_render(g)
        return True
    if not g:
        send(chat_id, "No Potion Explosion game here yet - send /potionexplosion to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/potionexplosion_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= PE.MAX_PLAYERS:
            send(chat_id, "⛔ Potion Explosion is 2-4 players (full).")
        else:
            g["players"].append(PE.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Potion Explosion.")
            potionexplosion_render(g)
        return True
    if cmd == "/potionexplosion_join_npc":
        err = add_npc("potionexplosion", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            potionexplosion_render(g)
        return True
    if cmd == "/potionexplosion_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = PE.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🧪 Potion Explosion started!")
            if not err:
                potionexplosion_render(g)
        return True
    if cmd == "/potionexplosion_rematch":
        ev, err = rematch_game(state, "potionexplosion", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/potionexplosion_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Potion Explosion game cancelled.")
        return True
    if cmd == "/potionexplosion_act":
        actor = potionexplosion_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /potionexplosion_act <action_id>"); return True
        err = PE.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        potionexplosion_render(g); return True
    return False

def potionexplosion_api_move(state, chat_id, user_id, body, replay=None):
    g = potionexplosion_get(state, chat_id)
    if not g:
        return [], "no Potion Explosion game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= PE.MAX_PLAYERS:
            return [], "Potion Explosion is 2-4 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(PE.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("potionexplosion", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = PE.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = potionexplosion_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = PE.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "potionexplosion", chat_id, user_id)
    else:
        return [], "unknown action"
    potionexplosion_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


FUGU_RULES = FG.RULES
FG_LEN = 4
# FB-0191: same tutorial Annalisa linked for the Mini App lobby button
# (FB-0185) — now also on the Telegram lobby message itself.
FG_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=cIjUJmWhCTM"


def fugu_get(state, chat_id):
    return state.setdefault("fugu", {}).get(str(chat_id))


def fugu_actor_idx(g, uid):
    if g["phase"] != "play":
        return None
    actor = g["current"]
    p = g["players"][actor]
    return actor if p["user_id"] == uid or _is_npc(p) else None


def fugu_board_text(g):
    lines = list(FG.board_lines(g))
    if g["phase"] == "play":
        lines.append("🎮 /fugu_swap &lt;centre 1-3&gt; &lt;slot 1-18&gt; [anchor] "
                     "or /fugu_pass (or tap the board in the Mini App).")
    return "\n".join(lines)


def fugu_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "fg:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="fugu")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Fugu", "callback_data": "fg:join"}]]
        if can_add_npc("fugu", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "fg:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("fg", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "fg:start"}])
        kb.append([{"text": "🎥 How to play", "url": FG_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = [[{"text": "⏭️ Pass (end my game)", "callback_data": "fg:pass"}]]
    return kb + (wk or [])


def fugu_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        FG.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        FG.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _fugu_board_json, viewer_id))
    lines = [html.escape(e) for e in ev]
    if g["phase"] == "play":
        p = g["players"][g["current"]]
        if _is_npc(p):
            # FB-0182: the NPC plays by itself now (autoplay_npcs after
            # every move) — this line only flashes while it moves.
            lines.append("🤖 NPC is playing by itself…")
        else:
            lines.append(f"👉 {fugu_mention(g, p['user_id'])} - your move.")
    text = "\n".join(lines + [fugu_board_text(g)])
    r = send_board(g, "fugu", text, fugu_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        # E2E caught this: an ok response without result.message_id used
        # to raise KeyError here and kill the /api/fugu/move POST with an
        # empty response. Never let the board render break the API reply.
        mid = (r.get("result") or {}).get("message_id")
        if mid:
            g["board_message_id"] = mid
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def fugu_mention(g, user_id):
    return (f'<a href="tg://user?id={user_id}">'
            f'{html.escape(FG.name_of(g, user_id))}</a>')


def handle_fugu(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = fugu_get(state, chat_id)
    if cmd == "/fugu_rules":
        send(chat_id, FUGU_RULES)
        return True
    if cmd == "/fugu":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = FG.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("fugu", {})[str(chat_id)] = g
            fugu_render(g, [f"🐡 Fugu game created by {html.escape(_name)}!"])
        else:
            fugu_render(g)
        return True
    if not g:
        send(chat_id, "No Fugu game here yet - send /fugu to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/fugu_join_npc":
        err = add_npc("fugu", g)
        send(chat_id, err or "🤖 NPC joined — it plays by itself!")
        if not err:
            fugu_render(g)
        return True
    if cmd == "/fugu_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= FG_LEN:
            send(chat_id, "⛔ Fugu is 2-4 players (full).")
        else:
            g["players"].append(FG.new_player(uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Fugu.")
            fugu_render(g)
        return True
    if cmd == "/fugu_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            ev = []
            err = FG.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "🐡 Fugu started!")
            if not err:
                FG.autoplay_npcs(g, ev)
                fugu_render(g, ev)
        return True
    if cmd == "/fugu_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["fugu"][str(chat_id)]
            send(chat_id, "🗑 Fugu game cancelled.")
        return True
    if cmd == "/fugu_rematch":
        ev, err = rematch_game(state, "fugu", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    idx = fugu_actor_idx(g, uid)
    if idx is None:
        send(chat_id, "⛔ You're not in this game (or it isn't your turn).")
        return True
    parts = text.split()[1:]
    ev = []
    if cmd == "/fugu_swap":
        if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
            err = "Usage: /fugu_swap &lt;centre 1-3&gt; &lt;slot 1-18&gt; [anchor]"
        else:
            anchor = len(parts) > 2 and parts[2].lower().startswith("a")
            err = FG.swap(g, g["players"][idx]["user_id"], int(parts[0]) - 1,
                          int(parts[1]) - 1, anchor, ev)
    elif cmd == "/fugu_pass":
        err = FG.pass_turn(g, g["players"][idx]["user_id"], ev)
    else:
        return False
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        FG.autoplay_npcs(g, ev)
        fugu_render(g, ev)
    return True


def fugu_board_json(g, viewer_id=None):
    if g["phase"] == "play" and g["players"][g["current"]].get("npc"):
        fugu_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _fugu_board_json(g, viewer_id)


def _fugu_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    fugu_board_json would re-enter autoplay."""
    board = FG.board_json(g, viewer_id)
    # FB-0182: the Mini App needs to know the actor is the NPC so it can
    # say so instead of "your move" (the FB-0095 bug, repeated for Fugu).
    for i, p in enumerate(board["players"]):
        p["npc"] = _is_npc(g["players"][i])
    me_idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = g["current"] if g["phase"] == "play" else None
    can_act = bool(actor is not None and me_idx is not None and
                   (me_idx == actor or _is_npc(g["players"][actor])))
    board.update({
        "chat_id": g["chat_id"], "actor": actor, "can_act": can_act,
        "is_player": me_idx is not None,
        "log": (g.get("events") or [])[-12:],
        "legal": {},
        "can_anchor": False,
    })
    if can_act:
        p = g["players"][actor]
        board["legal"] = FG.legal_number_slots(g, p["user_id"])
        board["can_anchor"] = p["first_placed"]
    return board


def fugu_api_move(state, chat_id, user_id, body, replay=None):
    g = fugu_get(state, chat_id)
    if not g:
        return [], "no Fugu game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= FG_LEN:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(FG.new_player(user_id, iu_name))
        ev.append("🙋 joined Fugu.")
    elif action == "join_npc":
        if g["phase"] != "lobby":
            return [], "game already started"
        err = add_npc("fugu", g)
        if err:
            return [], err
        ev.append("🤖 NPC joined Fugu.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = FG.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "fugu", chat_id, user_id)
    else:
        actor = fugu_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        pid = g["players"][actor]["user_id"]
        if action == "swap":
            try:
                ci = int(body.get("center", -1))
                slot = int(body.get("slot", -1))
            except (TypeError, ValueError):
                return [], "bad swap"
            err = FG.swap(g, pid, ci, slot, bool(body.get("anchor")), ev)
        elif action == "pass":
            err = FG.pass_turn(g, pid, ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    # FB-0182: the NPC plays by itself — resolve its turns server-side
    # before serving the board (render autoplays; replay ticks there).
    fugu_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


LODGE_RULES = LG.RULES
LDG_LEN = LG.MAX_PLAYERS


def lodge_get(state, chat_id):
    return state.setdefault("lodge", {}).get(str(chat_id))


def lodge_actor_idx(g, uid):
    actor = LG.current_index(g)
    if actor is None:
        return None
    p = g["players"][actor]
    return actor if p["user_id"] == uid or _is_npc(p) else None


def lodge_board_text(g):
    lines = list(LG.board_lines(g))
    if g["phase"] == "playing":
        if LG.current_index(g) is None:
            pass
        elif not g["turn"]["built"]:
            lines.append("🎮 Build one room or amenity, then optionally place guests.")
        else:
            lines.append("🎮 Optional: place guests, refresh, then tap ✅ End turn.")
    return "\n".join(lines)


# FB-0194: Lodge tutorial (same URL as the README link).
LDG_HOW_TO_PLAY_URL = "https://youtu.be/JrKc1YeEUyk?si=O-chYk1qCfnjd_LN"


def lodge_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "ldg:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="lodge")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Lodge", "callback_data": "ldg:join"}]]
        if can_add_npc("lodge", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "ldg:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ldg", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "ldg:start"}])
        kb.append([{"text": "🎥 How to play", "url": LDG_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    actor = LG.current_index(g)
    if actor is None:
        return wk or []
    opts = LG.action_options(g, g["players"][actor]["user_id"])
    priority = {"build_room": 0, "build_amenity": 0, "place_guest": 1,
                "refresh_rooms": 2, "refresh_guests": 2, "end_turn": 3}
    opts = sorted(opts, key=lambda o: priority.get(o["action"], 4))
    end = [o for o in opts if o["action"] == "end_turn"]
    rest = [o for o in opts if o["action"] != "end_turn"]
    opts = rest[:24] + end
    kb = []
    for o in opts:
        kb.append([{"text": o["label"][:60], "callback_data": "ldg:" + o["code"]}])
    return kb + (wk or [])


def lodge_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if g["phase"] == "playing":
        actor = LG.current_index(g)
        if actor is not None and _is_npc(g["players"][actor]):
            if replay is None:
                LG.autoplay_npcs(g, ev)
            else:
                LG.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
                    replay, _lodge_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:]]
    actor = LG.current_index(g)
    if actor is not None:
        p = g["players"][actor]
        if _is_npc(p):
            lines.append("🤖 NPC is playing by itself…")
        else:
            mention = (f'<a href="tg://user?id={p["user_id"]}">'
                       f'{html.escape(p["name"])}</a>')
            lines.append(f"👉 {mention} - your move.")
    text = "\n".join(lines + [lodge_board_text(g)])
    r = send_board(g, "lodge", text, lodge_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def handle_lodge(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = lodge_get(state, chat_id)
    if cmd == "/lodge_rules":
        send(chat_id, LODGE_RULES)
        return True
    if cmd == "/lodge":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = LG.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("lodge", {})[str(chat_id)] = g
            lodge_render(g, [f"🏔️ Lodge game created by {html.escape(_name)}!"])
        else:
            lodge_render(g)
        return True
    if not g:
        send(chat_id, "No Lodge game here yet - send /lodge to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/lodge_join_npc":
        err = add_npc("lodge", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            lodge_render(g)
        return True
    if cmd == "/lodge_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= LDG_LEN:
            send(chat_id, "⛔ Lodge is 2-4 players (full).")
        else:
            g["players"].append(LG.new_player(uid, name))
            send(chat_id, f"🙋 <b>{html.escape(name)}</b> joined Lodge.")
            lodge_render(g)
        return True
    if cmd == "/lodge_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            ev = []
            err = LG.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "🏔️ Lodge started!")
            if not err:
                lodge_render(g, ev)
        return True
    if cmd == "/lodge_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["lodge"][str(chat_id)]
            send(chat_id, "🗑 Lodge game cancelled.")
        return True
    if cmd == "/lodge_rematch":
        ev, err = rematch_game(state, "lodge", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/lodge_move":
        actor = lodge_actor_idx(g, uid)
        code = text.split(maxsplit=1)[1].strip() if len(text.split(maxsplit=1)) > 1 else ""
        action, params = LG.parse_code(code)
        if actor is None:
            err = "not your turn"
        elif not action:
            err = "Usage: /lodge_move &lt;button-code&gt;"
        else:
            ev = []
            err = LG.act(g, actor, action, params, ev)
            if not err:
                lodge_render(g, ev)
                return True
        send(chat_id, f"⛔ {err}")
        return True
    return False


def lodge_board_json(g, viewer_id=None):
    if g["phase"] == "playing":
        _actor = LG.current_index(g)
        if _actor is not None and g["players"][_actor].get("npc"):
            lodge_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _lodge_board_json(g, viewer_id)


def _lodge_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    lodge_board_json would re-enter autoplay."""
    board = LG.board_json(g, viewer_id)
    # FB-0195: the Mini App needs the chat id to select the game —
    # without it ldSelect(undefined) exits early and the board stays
    # blank (Fugu's board_json carries chat_id; Lodge's did not).
    board["chat_id"] = g["chat_id"]
    actor = board["actor"]
    board["is_player"] = any(p["user_id"] == viewer_id for p in g["players"])
    board["can_act"] = actor is not None and (
        g["players"][actor]["user_id"] == viewer_id or _is_npc(g["players"][actor]))
    return board


def lodge_api_move(state, chat_id, user_id, body, replay=None):
    g = lodge_get(state, chat_id)
    if not g:
        return [], "no Lodge game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= LDG_LEN:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(LG.new_player(user_id, iu_name))
        ev.append("🙋 joined Lodge.")
    elif action == "join_npc":
        if g["phase"] != "lobby":
            return [], "game already started"
        err = add_npc("lodge", g)
        if err:
            return [], err
        ev.append("🤖 NPC joined Lodge.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = LG.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "lodge", chat_id, user_id)
    else:
        actor = lodge_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        if action == "move":
            action, params = LG.parse_code(body.get("code", ""))
        else:
            action, params = LG.parse_code(action or "")
        if not action:
            return [], "unknown action"
        err = LG.act(g, actor, action, params, ev)
        if err:
            return [], err
    lodge_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


CAFEBARAS_RULES = CB.RULES
CB_LEN = CB.MAX_PLAYERS


def cafebaras_get(state, chat_id):
    return state.setdefault("cafebaras", {}).get(str(chat_id))


def cafebaras_actor_idx(g, uid):
    if g["phase"] != "play":
        return None
    p = CB.current_player(g)
    return g["current"] if p["user_id"] == uid or _is_npc(p) else None


def cafebaras_board_text(g):
    lines = list(CB.board_lines(g))
    if g["phase"] == "play":
        disp = " / ".join(f"[{i}] {CB.card_name(c)}"
                          for i, c in enumerate(g["display"]))
        if disp:
            lines.append("🃏 Display slots: " + disp)
        p = CB.current_player(g)
        if g["turn_stage"] == "refill":
            need = max(0, CB.HAND_SIZE - len(p["hand"]))
            lines.append(f"🖐️ /cafebaras_refill 0,1,... (take {need})")
        elif g["turn_stage"] == "extra_add":
            lines.append("➕ Add another card, or /cafebaras_refill to skip.")
    return "\n".join(lines)


# FB-0222: Café Baras tutorial (same URL as the Mini App button).
CB_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=hIMvhFyl2to"


def cafebaras_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "cb:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="cafebaras")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Café Baras", "callback_data": "cb:join"}]]
        if can_add_npc("cafebaras", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "cb:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("cb", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "cb:start"}])
        kb.append([{"text": "🎥 How to play", "url": CB_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    p = CB.current_player(g)
    if _is_npc(p):
        return wk or []
    kb = []
    if g["turn_stage"] == "refill":
        need = max(0, CB.HAND_SIZE - len(p["hand"]))
        kb.append([{"text": f"🖐️ Take {need} from display",
                    "callback_data": "cb:r"}])
        return kb + (wk or [])
    for cid in p["hand"]:
        cost = (g["cost_override"] if g["cost_override"] is not None
                else CB.card_cost(cid))
        kb.append([{"text": f"➕ {CB.card_name(cid)} ({cost}🪙)",
                    "callback_data": f"cb:a:{cid}"}])
        if g["turn_stage"] == "action":
            coins = CB.desire_report(p, cid)["coins"]
            kb.append([{"text": f"🍽️ Serve {CB.card_name(cid)} (+{coins}🪙)",
                        "callback_data": f"cb:s:{cid}"}])
    if g["turn_stage"] == "extra_add":
        kb.append([{"text": "🖐️ Skip extra Add",
                    "callback_data": "cb:r"}])
    return kb + (wk or [])


def cafebaras_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if g["phase"] == "play":
        if replay is None:
            CB.autoplay_npcs(g, ev)
        else:
            CB.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
                replay, _cafebaras_board_json, viewer_id))
    if ev:
        g["log"] = (g.get("log") or [])[-8:] + [e for e in ev if e]
        g["log"] = g["log"][-12:]
    lines = [html.escape(e) for e in ev[-8:]]
    if g["phase"] == "play":
        p = CB.current_player(g)
        if _is_npc(p):
            lines.append("🤖 NPC is playing by itself…")
        else:
            mention = (f'<a href="tg://user?id={p["user_id"]}">'
                       f'{html.escape(p["name"])}</a>')
            lines.append(f"👉 {mention} - your move.")
    text = "\n".join(lines + [cafebaras_board_text(g)])
    r = send_board(g, "cafebaras", text, cafebaras_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def cafebaras_hand_text(g, uid):
    idx = CB.player_index(g, uid)
    if idx is None:
        return None
    p = g["players"][idx]
    lines = [f"🖐️ <b>{html.escape(p['name'])}</b> hand "
             f"(🪙{p['coins']}, counter {CB.card_name(p['counter'])}):"]
    for cid in p["hand"]:
        rep = CB.desire_report(p, cid)
        reg = " ⭐Regular" if CB.can_become_regular(p, cid) else ""
        lines.append(f"• <code>{cid}</code> {CB.card_name(cid)} — "
                     f"add {CB.card_cost(cid)}🪙 / serve +{rep['coins']}🪙{reg}")
    return "\n".join(lines)


def handle_cafebaras(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = cafebaras_get(state, chat_id)
    if cmd == "/cafebaras_rules":
        send(chat_id, CAFEBARAS_RULES)
        return True
    if cmd == "/cafebaras":
        if not g:
            g = CB.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("cafebaras", {})[str(chat_id)] = g
            cafebaras_render(g, [f"☕ Café Baras created by {html.escape(name)}!"])
        else:
            cafebaras_render(g)
        return True
    if not g:
        send(chat_id, "No Café Baras game here yet - send /cafebaras to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/cafebaras_join_npc":
        err = add_npc("cafebaras", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            cafebaras_render(g)
        return True
    if cmd == "/cafebaras_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= CB_LEN:
            send(chat_id, "⛔ Café Baras is 2-4 players (full).")
        else:
            g["players"].append(CB.new_player(uid, name))
            send(chat_id, f"🙋 <b>{html.escape(name)}</b> joined Café Baras.")
            cafebaras_render(g)
        return True
    if cmd == "/cafebaras_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            ev = []
            err = CB.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "☕ Café Baras started!")
            if not err:
                cafebaras_render(g, ev)
        return True
    if cmd == "/cafebaras_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["cafebaras"][str(chat_id)]
            send(chat_id, "🗑 Café Baras game cancelled.")
        return True
    if cmd == "/cafebaras_rematch":
        ev, err = rematch_game(state, "cafebaras", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/cafebaras_hand":
        out = cafebaras_hand_text(g, uid)
        send(chat_id, out or "⛔ You are not in this game.")
        return True
    if cmd in ("/cafebaras_add", "/cafebaras_serve", "/cafebaras_refill"):
        actor = cafebaras_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn.")
            return True
        args = text.split(maxsplit=1)
        raw = args[1].strip() if len(args) > 1 else ""
        ev = []
        if cmd == "/cafebaras_refill":
            p = CB.current_player(g)
            need = max(0, CB.HAND_SIZE - len(p["hand"]))
            if not raw or raw.lower() == "auto":
                picks = list(range(min(need, len(g["display"]))))
            else:
                picks = [x for x in re.split(r"[,\s]+", raw) if x]
            err = CB.refill(g, uid, picks, ev)
        else:
            try:
                cid = int(raw)
            except ValueError:
                send(chat_id, f"Usage: {cmd} &lt;card-id&gt; (see /cafebaras_hand)")
                return True
            if cmd == "/cafebaras_add":
                err = CB.add_card(g, uid, cid, ev)
            else:
                err = CB.serve_card(g, uid, cid, ev)
        if err:
            send(chat_id, f"⛔ {err}")
        else:
            cafebaras_render(g, ev)
        return True
    return False


def cafebaras_board_json(g, viewer_id=None):
    if g["phase"] == "play" and g["players"][g["current"]].get("npc"):
        cafebaras_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _cafebaras_board_json(g, viewer_id)


def _cafebaras_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    cafebaras_board_json would re-enter autoplay."""
    board = CB.board_json(g, viewer_id)
    board["key"] = "cafebaras"
    board["chat_id"] = g["chat_id"]
    board["actor"] = g["current"] if g["phase"] == "play" else None
    board["log"] = list(g.get("log") or [])
    board["is_player"] = any(p["user_id"] == viewer_id for p in g["players"])
    board["can_act"] = (board["actor"] is not None and (
        g["players"][board["actor"]]["user_id"] == viewer_id
        or _is_npc(g["players"][board["actor"]])))
    return board


def cafebaras_api_move(state, chat_id, user_id, body, replay=None):
    g = cafebaras_get(state, chat_id)
    if not g:
        return [], "no Café Baras game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"])
                if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= CB_LEN:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(CB.new_player(user_id, iu_name))
        ev.append("🙋 joined Café Baras.")
    elif action == "join_npc":
        if g["phase"] != "lobby":
            return [], "game already started"
        err = add_npc("cafebaras", g)
        if err:
            return [], err
        ev.append("🤖 NPC joined Café Baras.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = CB.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "cafebaras", chat_id, user_id)
    else:
        actor = cafebaras_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        if action == "add":
            err = CB.add_card(g, user_id, int(body.get("card", 0)), ev)
        elif action == "serve":
            err = CB.serve_card(g, user_id, int(body.get("card", 0)), ev)
        elif action == "refill":
            picks = body.get("display")
            if picks is None:
                p = CB.current_player(g)
                need = max(0, CB.HAND_SIZE - len(p["hand"]))
                picks = list(range(min(need, len(g["display"]))))
            err = CB.refill(g, user_id, picks, ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    cafebaras_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


TOKAIDODUO_RULES = """🗾 <b>Tokaido Duo rules</b> (2 players, Shikoku): each player controls a Pilgrim, a Merchant and an Artist. Score Faith + Commerce + Culture; highest total wins (tie: more coins, then shared).
• Each round the first picker rolls 3 dice (one per character). Draft is 1-2-1: first picker takes one, the other takes one, first picker takes the last. First picker alternates each round. A chosen character <b>must</b> move the exact die value.
• <b>Pilgrim ⛩️</b> moves clockwise around the 37-station ring. May pass occupied stations, but may not land on one - jumps to the next empty station. Coastal Town: gain the boutique coins (2-4). Temple: +1 Temple (9 ends the game). Garden: +1 Garden (6 ends the game). Hot Spring: take the token (steal it from your opponent); use it on a future pick to repeat a move. Seashore: take a Wave tile from the board (or steal one).
• <b>Merchant 💰</b> moves along orange Trade routes (Mountain &lt;-&gt; Coastal towns), exactly the die value; if no path of that length exists, no move. Mountain town: draw 2-4 Wares (store at most 5). Coastal town: sell matching Wares for the boutique price each. 10 coins = 1 gold slab (6th slab ends the game). Commerce = 0/5/11/18/26/35/45 for 0-6 slabs.
• <b>Artist 🎨</b> moves through zones (never revisiting a zone, never through a Mountain town). Then Paint (reveal as many Painting tiles as other meeples in the arrival zone) OR Gift (if the arrival zone matches the topmost revealed Painting, remove it; 10th gift ends the game). Culture = points for Paintings gifted.
• <b>Wave tiles</b>: Pilgrim Hasty (+1 move) / Tranquil (-1), Merchant Crafty (+1 coin per Ware) / Robust (+1 Ware drawn, store 6), Artist Proficient (+1 tile when Painting) / Inspired (Gift any icon on your path). Side is random at setup and fixed.
• Game ends at the end of the round when a trigger fires. Faith = Temple x Garden.
• Commands: /tokaidoduo_pick &lt;pilgrim|merchant|artist&gt;, /tokaidoduo_choose &lt;value&gt; (or use buttons/Mini App)."""


def tokaidoduo_get(state, chat_id):
    return state.setdefault("tokaidoduo", {}).get(str(chat_id))


def tokaidoduo_actor_idx(g, uid):
    if g["phase"] != "play":
        return None
    ref = TD.current_picker(g)
    if ref is None:
        return None
    return _actor_idx(g, uid, ref)


def tokaidoduo_board_text(g):
    if g["phase"] == "lobby":
        return "\n".join(TD.board_lines(g))
    lines = list(TD.board_lines(g))
    if g.get("pending"):
        lines.append("⚡ Choose: " + " · ".join(
            o["label"] for o in TD.pending_options(g, g["pending"]["by"])))
    else:
        lines.append("🎮 /tokaidoduo_pick &lt;pilgrim|merchant|artist&gt; (or tap buttons / Mini App).")
    return "\n".join(lines)


TD_HOW_TO_PLAY_URL = "https://youtu.be/fOsKvq0FlaU?si=O9RLwyu3qvbCV7QT"


def tokaidoduo_keyboard(g):
    if g["phase"] == "game_end":
        kb = [[{"text": "🔄 Rematch!", "callback_data": "td:rematch"}]]
    else:
        ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
        wk = web_keyboard(ct, g["chat_id"], game="tokaidoduo")
        if g["phase"] == "lobby":
            kb = [[{"text": "🙋 Join Tokaido Duo", "callback_data": "td:join"}]]
            if can_add_npc("tokaidoduo", g):
                kb.append([{"text": "🤖 Add NPC", "callback_data": "td:npc"}])
            if can_remove_player(g):
                kb.extend(remove_player_rows("td", g))
            kb.append([{"text": "▶️ Start game", "callback_data": "td:start"}])
            kb.append([{"text": "🎥 How to play", "url": TD_HOW_TO_PLAY_URL}])
            return kb + (wk or [])
        kb = []
        pend = g.get("pending")
        if pend:
            for opt in TD.pending_options(g, pend["by"]):
                kb.append([{"text": opt["label"][:60],
                            "callback_data": f"td:c:{opt['value']}"}])
            # FB-0030: while the meeple has not moved yet, the player
            # can cancel the die pick and choose another die instead.
            if pend["kind"] in TD.CANCELLABLE_PENDING:
                kb.append([{"text": "↩️ Cancel move",
                            "callback_data": "td:cancel"}])
        elif g["phase"] == "play":
            for ch in TD.available_dice(g):
                kb.append([{"text": f"{TD.CHAR_EMOJI[ch]} {ch.title()} ({g['dice'][ch]})",
                            "callback_data": f"td:pick:{ch}"}])
        if wk:
            kb.extend(wk)
    return kb or None


def tokaidoduo_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        TD.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        TD.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _tokaidoduo_board_json, viewer_id))
    lines = [html.escape(e) for e in ev]
    if g["phase"] == "play":
        ref = TD.current_picker(g)
        if ref is not None:
            p = g["players"][ref]
            if _is_npc(p):
                lines.append("🤖 NPC is playing by itself…")
            else:
                lines.append(f"👉 {tokaidoduo_mention(g, p['user_id'])} - your move.")
    text = "\n".join(lines + [tokaidoduo_board_text(g)])
    r = send_board(g, "tokaidoduo", text, tokaidoduo_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def tokaidoduo_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(TD.name_of(g, user_id) if user_id in [p["user_id"] for p in g["players"]] else "player")}</a>'


def handle_tokaidoduo(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = tokaidoduo_get(state, chat_id)
    if cmd == "/tokaidoduo_rules":
        send(chat_id, TOKAIDODUO_RULES)
        return True
    if cmd == "/tokaidoduo":
        if not g:
            _name = msg.get("from", {}).get("first_name") or "Player"
            g = TD.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("tokaidoduo", {})[str(chat_id)] = g
            tokaidoduo_render(g, [f"🗾 Tokaido Duo game created by {html.escape(_name)}!"])
        else:
            tokaidoduo_render(g)
        return True
    if not g:
        send(chat_id, "No Tokaido Duo game here yet - send /tokaidoduo to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/tokaidoduo_join_npc":
        err = add_npc("tokaidoduo", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            tokaidoduo_render(g)
        return True
    if cmd == "/tokaidoduo_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= TD_LEN:
            send(chat_id, "⛔ Tokaido Duo is 2 players (full).")
        else:
            g["players"].append(TD.new_player(uid, msg.get("from", {}).get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Tokaido Duo.")
            tokaidoduo_render(g)
        return True
    if cmd == "/tokaidoduo_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            ev = []
            err = TD.start_game(g, ev)
            send(chat_id, f"⛔ {err}" if err else "🗾 Tokaido Duo started!")
            if not err:
                tokaidoduo_render(g, ev)
        return True
    if cmd == "/tokaidoduo_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["tokaidoduo"][str(chat_id)]
            send(chat_id, "🗑 Tokaido Duo game cancelled.")
        return True
    if cmd == "/tokaidoduo_rematch":
        ev, err = rematch_game(state, "tokaidoduo", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    idx = tokaidoduo_actor_idx(g, uid)
    if idx is None:
        send(chat_id, "⛔ You're not in this game (or it isn't your turn).")
        return True
    parts = text.split()[1:]
    ev = []
    if cmd == "/tokaidoduo_pick":
        if not parts or parts[0] not in TD.CHARACTERS:
            err = "Usage: /tokaidoduo_pick &lt;pilgrim|merchant|artist&gt;"
        else:
            err = TD.pick_die(g, idx, parts[0], ev)
    elif cmd in ("/tokaidoduo_choose", "/tokaidoduo_skip"):
        if cmd == "/tokaidoduo_skip":
            pend = g.get("pending") or {}
            value = "done" if pend.get("kind") == "sell" else "skip"
        else:
            value = parts[0] if parts else "skip"
        err = TD.choose(g, idx, value, ev)
    else:
        return False
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        tokaidoduo_render(g, ev)
    return True


TD_LEN = 2


def tokaidoduo_board_json(g, viewer_id=None):
    _actor = TD.current_picker(g) if g["phase"] == "play" else None
    if _actor is not None and _is_npc(g["players"][_actor]):
        tokaidoduo_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _tokaidoduo_board_json(g, viewer_id)


def _tokaidoduo_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    tokaidoduo_board_json would re-enter autoplay."""
    me_idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = TD.current_picker(g) if g["phase"] == "play" else None
    can_act = bool(actor is not None and me_idx is not None and
                   (me_idx == actor or _is_npc(g["players"][actor])))
    pend = g.get("pending")
    players = []
    for i, p in enumerate(g["players"]):
        paintings = []
        for t in p["paintings"]:
            if i == me_idx or t["revealed"] or t["gifted"]:
                paintings.append({"icon": t["icon"], "revealed": t["revealed"],
                                  "gifted": t["gifted"]})
            else:
                paintings.append({"icon": None, "revealed": False, "gifted": False})
        players.append({
            "user_id": p["user_id"], "name": p["name"], "npc": _is_npc(p),
            "color": p["color"], "pilgrim_pos": p["pilgrim_pos"],
            "temple": p["temple"], "garden": p["garden"],
            "merchant_pos": p["merchant_pos"], "artist_zone": p["artist_zone"],
            "wares": list(p["wares"]), "coins": p["coins"], "gold": p["gold"],
            "paintings": paintings, "gifted": p["gifted"],
            "waves": dict(p["waves"]),
            "faith": TD.faith_score(p), "commerce": TD.commerce_score(p),
            "culture": TD.culture_score(p),
            "is_current": i == actor,
        })
    board = {
        "chat_id": g["chat_id"], "phase": g["phase"], "round": g["round"],
        "first_picker": g["first_picker"], "pick_index": g["pick_index"],
        "dice": dict(g["dice"]), "dice_taken": list(g["dice_taken"]),
        "pick_char": g.get("pick_char"), "pick_value": g.get("pick_value"),
        "players": players, "actor": actor, "can_act": can_act,
        "is_player": me_idx is not None, "winner": g["winner"],
        "end_reason": g["end_reason"], "end_triggered": g["end_triggered"],
        "scores": g.get("scores"), "log": g["log"][-12:],
        "hot_spring": g.get("hot_spring"),
        "waves_board": list(g.get("waves_board", [])),
        "wave_info": {ch: dict(sides) for ch, sides in TD.WAVES.items()},
        "boutiques": dict(g.get("boutiques", {})),
        "stations": list(TD.STATIONS),
        "zones": [{"icon": z["icon"], "name": z["name"]} for z in TD.ZONES],
        "zone_adj": {str(k): v for k, v in TD.ZONE_ADJ.items()},
        "zone_pos": TD.ZONE_POS,
        "town_pos": TD.TOWN_POS,
        "station_pos": TD.STATION_POS,
        "package_pos": TD.PACKAGE_POS,
        "wave_pos": TD.WAVE_POS,
        "town_adj": {k: v for k, v in TD.TOWN_ADJ.items()},
        "mountain_draw": TD.MOUNTAIN_DRAW,
        "gold_points": TD.GOLD_POINTS, "culture_points": TD.CULTURE_POINTS,
        "ware_emoji": TD.WARE_EMOJI, "char_emoji": TD.CHAR_EMOJI,
        "legal": {}, "options": [], "pending": None,
    }
    if can_act:
        board["legal"] = {"dice": TD.available_dice(g)}
        if pend:
            board["options"] = TD.pending_options(g, actor)
            board["pending"] = {"kind": pend["kind"], "by": pend["by"]}
    return board


def tokaidoduo_api_move(state, chat_id, user_id, body, replay=None):
    g = tokaidoduo_get(state, chat_id)
    if not g:
        return [], "no Tokaido Duo game in that chat"
    action = body.get("action")
    ev = []
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= TD_LEN:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(TD.new_player(user_id, iu_name))
        ev.append("🙋 joined Tokaido Duo.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = TD.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "tokaidoduo", chat_id, user_id)
    else:
        actor = tokaidoduo_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        if action == "pick":
            err = TD.pick_die(g, actor, str(body.get("char", "")), ev)
        elif action == "cancel":
            err = TD.cancel_pick(g, actor, ev)
        elif action == "choose":
            err = TD.choose(g, actor, str(body.get("value", "skip")), ev)
        else:
            return [], "unknown action"
        if err:
            return [], err
    tokaidoduo_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


ALTAY_LEN = 2


def altay_get(state, chat_id):
    return state.setdefault("altay", {}).get(str(chat_id))


def altay_actor_idx(g, uid):
    if g["phase"] != "playing":
        return None
    return _actor_idx(g, uid, g["current"])


def altay_mention(g, user_id):
    name = next((p["name"] for p in g["players"] if p["user_id"] == user_id), "player")
    return f'<a href="tg://user?id={user_id}">{html.escape(name)}</a>'


def _altay_resources(player):
    return " ".join(f"{AL.RESOURCE_ICONS[key]} {amount}"
                    for key, amount in player["resources"].items() if amount) or "none"


def altay_board_text(g):
    if g["phase"] == "lobby":
        lines = ["🏜️ <b>Altay</b> lobby:",
                 f"🌊 Seafarers: {'on' if AL.is_seafarers(g) else 'off'}"]
        for index, player in enumerate(g["players"]):
            faction = AL.FACTIONS.get(player.get("faction"), {}).get("name", "auto")
            lines.append(f"• {html.escape(player['name'])} — {faction}")
        lines.append("Need 2–4 players. /altay_join to join, /altay_join_npc for an NPC that plays by itself, /altay_start to begin.")
        return "\n".join(lines)
    if g["phase"] == "over":
        scores = ", ".join(f"{html.escape(p['name'])} {value}"
                           for p, value in zip(g["players"], g["scores"] or []))
        winner = g["players"][g["winner"]] if g.get("winner") is not None else None
        return (f"🏁 <b>Altay finished</b>: {scores}. "
                + (f"Winner: <b>{html.escape(winner['name'])}</b>." if winner else "Draw."))
    current = g["current"]
    player = g["players"][current]
    lines = [f"🎲 Turn {g['turn'] + 1}: {altay_mention(g, player['user_id'])} — your move."]
    lines.append("🏆 " + " · ".join(f"{html.escape(p['name'])} {AL.score(g, i)}"
                                   for i, p in enumerate(g["players"])))
    lines.append(f"🎒 {_altay_resources(player)} · ⚔️ {player['swords']} · 🏠 builds {player['builds']}")
    if AL.is_seafarers(g):
        ships = ", ".join(f"{zone}:{player['ships'][zone]}" for zone in AL.SEA_ZONES)
        lines.append(f"🌊 Ships {ships} · 🚢 supply {player['ship_supply']} · "
                     f"👥 crews {player['crews']} · 🪙 {player['coins']} · "
                     f"🔄 trade {'used' if player['traded'] else 'ready'}")
    cards = [f"{i + 1}. {AL.CARDS[card]['name']}" for i, card in enumerate(player["hand"])]
    lines.append("🃏 " + (", ".join(cards) or "empty hand"))
    builds = AL.legal_build(g, current)
    attacks = AL.attack_options(g, current)
    affordable = [card for card in AL.market(g)
                  if AL._can_pay(player["resources"], AL.CARDS[card].get("cost", {}))
                  and card not in player["bought"]]
    lines.append(f"🏠 Build: {', '.join(str(region) for region in builds) or 'none'}")
    lines.append(f"⚔️ Attack: {', '.join(str(o['region']) for o in attacks) or 'none'}")
    lines.append(f"💰 Buy: {', '.join(affordable) or 'none'}")
    lines.append("📜 Develop: " + (player["achievement"] or "choose one"))
    lines.extend(html.escape(line) for line in (g.get("logs") or [])[-3:])
    return "\n".join(lines)


AL_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=siN2PgEhtGA"
AL_HOW_TO_PLAY_SEAFARERS_URL = "https://youtu.be/uc2jhm9Bx8s?si=eE3gEtbIm8kgC2DF&t=344"


def altay_keyboard(g):
    if g["phase"] == "over":
        return [[{"text": "🔄 Rematch!", "callback_data": "al:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="altay")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Altay", "callback_data": "al:join"}]]
        if can_add_npc("altay", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "al:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("al", g))
        kb.append([{"text": btn["text"], "callback_data": f"al:f:{code}"}
                   for code, btn in zip(AL.FACTION_ORDER, [
                       {"text": "🌍 Earthfolk"}, {"text": "🌿 Elvenfolk"},
                       {"text": "🔥 Firefolk"}, {"text": "🧚 Smallfolk"}])])
        kb.append([{"text": f"🌊 Seafarers: {'on' if AL.is_seafarers(g) else 'off'}",
                    "callback_data": "al:sea"}])
        kb.append([{"text": "▶️ Start game", "callback_data": "al:start"}])
        kb.append([{"text": "🎥 How to play ALTAY", "url": AL_HOW_TO_PLAY_URL}])
        kb.append([{"text": "🎥 How to play ALTAY SEAFARERS EXPANSION",
                    "url": AL_HOW_TO_PLAY_SEAFARERS_URL}])
        return kb + (wk or [])
    player = g["players"][g["current"]]
    sel = g.get("sel")
    kb = []
    if sel:
        if sel == "build":
            for row in [AL.legal_build(g, g["current"])[i:i + 5]
                        for i in range(0, len(AL.legal_build(g, g["current"])), 5)]:
                kb.append([{"text": f"🏠 {region}", "callback_data": f"al:rb:{region}"}
                           for region in row])
        elif sel == "attack":
            for option in AL.attack_options(g, g["current"]):
                label = "⚔️" if option["kind"] == "neutral" else "🛡️"
                kb.append([{"text": f"{label} {option['region']} ({option['value']})",
                            "callback_data": f"al:ra:{option['region']}"}])
        elif sel == "develop":
            for achievement_id, achievement in AL.achievement_defs(g).items():
                if achievement_id not in player["achievements"]:
                    kb.append([{"text": achievement["name"],
                                "callback_data": f"al:rd:{achievement_id}"}])
        elif sel == "buy":
            for card_id in AL.market(g):
                if card_id not in player["bought"]:
                    kb.append([{"text": AL.CARDS[card_id]["name"],
                                "callback_data": f"al:rs:{card_id}"}])
        kb.append([{"text": "↩️ Back", "callback_data": "al:back"}])
    else:
        row = []
        for index, card_id in enumerate(player["hand"]):
            row.append({"text": f"🃏 {index + 1} {AL.CARDS[card_id]['name']}",
                        "callback_data": f"al:p:{index}"})
            if len(row) == 2:
                kb.append(row)
                row = []
        if row:
            kb.append(row)
        kb.append([
            {"text": "💰 Buy", "callback_data": "al:s"},
            {"text": "🏠 Build", "callback_data": "al:b"},
            {"text": "⚔️ Attack", "callback_data": "al:a"},
        ])
        kb.append([
            {"text": "📜 Develop", "callback_data": "al:d"},
            {"text": "✅ End turn", "callback_data": "al:e"},
        ])
    if wk:
        kb.extend(wk)
    return kb or None


def altay_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        AL.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot the board after each NPC move so the
        # Mini App can tick through the turn (see autoplay_npcs).
        AL.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _altay_board_json, viewer_id))
    lines = [html.escape(event) for event in ev[-14:]]
    if g["phase"] == "playing":
        p = g["players"][g["current"]]
        if _is_npc(p):
            lines.append("🤖 NPC is playing by itself…")
        else:
            lines.append(f"👉 {altay_mention(g, p['user_id'])} - your move.")
    r = send_board(g, "altay", "\n".join(lines + [altay_board_text(g)]), altay_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def handle_altay(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = altay_get(state, chat_id)
    if cmd == "/altay_rules":
        send(chat_id, ALTAY_RULES)
        return True
    if cmd == "/altay":
        if not g:
            creator_name = msg.get("from", {}).get("first_name") or "Player"
            g = AL.new_game(chat_id, uid, creator_name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("altay", {})[str(chat_id)] = g
            altay_render(g, [f"🏜️ Altay game created by {html.escape(creator_name)}!"])
        else:
            altay_render(g)
        return True
    if not g:
        send(chat_id, "No Altay game here yet - send /altay to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/altay_join_npc":
        err = add_npc("altay", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            altay_render(g)
        return True
    if cmd == "/altay_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        else:
            err = AL.join_game(g, uid, msg.get("from", {}).get("first_name") or "Player")
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                send(chat_id, f"🙋 <b>{name}</b> joined Altay.")
                altay_render(g)
        return True
    if cmd == "/altay_faction":
        parts = text.split()[1:]
        mine = next((i for i, p in enumerate(g["players"]) if p["user_id"] == uid), None)
        if g["phase"] != "lobby" or mine is None:
            send(chat_id, "⛔ Choose a faction in the lobby.")
        elif not parts:
            send(chat_id, "Usage: /altay_faction &lt;earthfolk|elvenfolk|firefolk|smallfolk&gt;")
        else:
            err = AL.set_faction(g, mine, parts[0])
            send(chat_id, f"⛔ {err}" if err else f"🎌 {html.escape(parts[0].title())} chosen.")
            if not err:
                altay_render(g)
        return True
    if cmd == "/altay_seafarers":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ The expansion can only be changed in the lobby.")
        elif uid != g["players"][0]["user_id"]:
            send(chat_id, "⛔ Only the creator can change the expansion.")
        else:
            value = (text.split()[1] if len(text.split()) > 1 else "on").lower()
            if value not in ("on", "off", "yes", "no", "true", "false", "1", "0"):
                send(chat_id, "Usage: /altay_seafarers &lt;on|off&gt;")
            else:
                err = AL.set_seafarers(g, value in ("on", "yes", "true", "1"))
                send(chat_id, f"⛔ {err}" if err else
                     f"🌊 Seafarers {'enabled' if AL.is_seafarers(g) else 'disabled'}.")
                if not err:
                    altay_render(g)
        return True
    if cmd == "/altay_start":
        ev = []
        err = AL.start_game(g, ev)
        send(chat_id, f"⛔ {err}" if err else "🏜️ Altay started!")
        if not err:
            altay_render(g, ev)
        return True
    if cmd == "/altay_cancel":
        if uid != g["players"][0]["user_id"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["altay"][str(chat_id)]
            send(chat_id, "🗑 Altay game cancelled.")
        return True
    if cmd == "/altay_rematch":
        ev, err = rematch_game(state, "altay", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/altay_score":
        lines = [f"{html.escape(p['name'])}: {AL.score_breakdown(g, i)}" for i, p in enumerate(g["players"])]
        send(chat_id, "<b>Altay scores</b>\n" + "\n".join(lines))
        return True
    idx = altay_actor_idx(g, uid)
    if idx is None:
        send(chat_id, "⛔ You're not in this game (or it isn't your turn).")
        return True
    parts = text.split()[1:]
    ev = []
    if cmd == "/altay_play":
        if not parts or not parts[0].isdigit():
            err = "Usage: /altay_play &lt;card number&gt;"
        else:
            err = AL.play_card(g, idx, int(parts[0]) - 1, ev)
    elif cmd == "/altay_buy":
        err = AL.buy_card(g, idx, parts[0], ev) if parts else "Usage: /altay_buy &lt;card&gt;"
    elif cmd == "/altay_build":
        if not parts or not parts[0].isdigit():
            err = "Usage: /altay_build &lt;territory&gt;"
        else:
            err = AL.build_settlement(g, idx, int(parts[0]), ev)
    elif cmd == "/altay_attack":
        if not parts or not parts[0].isdigit():
            err = "Usage: /altay_attack &lt;territory&gt;"
        else:
            err = AL.attack(g, idx, None, int(parts[0]), ev)
    elif cmd == "/altay_develop":
        err = AL.develop(g, idx, parts[0], ev) if parts else "Usage: /altay_develop &lt;id&gt;"
    elif cmd == "/altay_use":
        if len(parts) < 2 or not parts[1].isdigit():
            err = "Usage: /altay_use &lt;engineering|mathematics&gt; &lt;card number&gt;"
        else:
            err = AL.use_technology(g, idx, parts[0], int(parts[1]) - 1, ev)
    elif cmd == "/altay_trade":
        if len(parts) < 3:
            err = "Usage: /altay_trade &lt;give[:count] ...&gt; &lt;receive&gt;"
        else:
            give = {}
            try:
                for item in parts[:-1]:
                    key, sep, count = item.partition(":")
                    give[key] = int(count) if sep else 1
                err = AL.trade(g, idx, give, parts[-1], ev)
            except ValueError:
                err = "Bad trade amount."
    elif cmd == "/altay_end":
        err = AL.end_turn(g, idx, ev)
    else:
        return False
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        g["sel"] = None
        altay_render(g, ev)
    return True


def altay_board_json(g, viewer_id=None):
    if g["phase"] == "playing" and _is_npc(g["players"][g["current"]]):
        altay_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _altay_board_json(g, viewer_id)


def _altay_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    altay_board_json would re-enter autoplay."""
    board = AL.board_json(g, viewer_id)
    me = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = g["current"] if g["phase"] == "playing" else None
    can_act = bool(me is not None and actor is not None and
                   (me == actor or _is_npc(g["players"][actor])))
    board.update({
        "chat_id": g["chat_id"], "actor": actor, "can_act": can_act,
        "is_player": me is not None, "me": me, "max_players": NPC_MAX["altay"],
        "log": board["logs"], "rules": ALTAY_RULES,
    })
    if can_act:
        board["legal"] = {
            "build": board["build_options"],
            "attack": board["attack_options"],
            "buy": [card["id"] for card in board["market"]
                    if card["id"] not in board["players"][actor]["bought"]],
        }
    else:
        board["legal"] = {"build": [], "attack": [], "buy": []}
    return board


def altay_api_move(state, chat_id, user_id, body, replay=None):
    g = altay_get(state, chat_id)
    if not g:
        return [], "no Altay game in that chat"
    action = body.get("action")
    ev = []
    mine = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if mine is not None:
            return ev, None
        err = AL.join_game(g, user_id, (init_user(body.get("init_data", "")) or (None, "Player"))[1])
        if err:
            return [], err
        ev.append("🙋 joined Altay.")
    elif action == "faction":
        if g["phase"] != "lobby" or mine is None:
            return [], "choose a faction in the lobby"
        err = AL.set_faction(g, mine, str(body.get("faction", "")))
        if err:
            return [], err
    elif action == "seafarers":
        if g["phase"] != "lobby" or mine != 0:
            return [], "only the creator can change the lobby setup"
        err = AL.set_seafarers(g, bool(body.get("enabled")))
        if err:
            return [], err
        ev.append("🌊 Seafarers " + ("enabled" if AL.is_seafarers(g) else "disabled") + ".")
    elif action == "npc":
        if g["phase"] != "lobby":
            return [], "game already started"
        err = add_npc("altay", g)
        if not err:
            ev.append("🤖 NPC joined - it plays by itself!")
        return ev, err
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = AL.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "altay", chat_id, user_id)
    else:
        actor = altay_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        try:
            if action == "play":
                err = AL.play_card(g, actor, int(body.get("index", -1)), ev, None,
                                   body.get("params"))
            elif action == "buy":
                err = AL.buy_card(g, actor, str(body.get("card", "")), ev)
            elif action == "build":
                err = AL.build_settlement(g, actor, int(body.get("region", -1)), ev)
            elif action == "attack":
                err = AL.attack(g, actor, body.get("from"), int(body.get("region", -1)), ev)
            elif action == "develop":
                err = AL.develop(g, actor, str(body.get("achievement", "")), ev)
            elif action == "use":
                err = AL.use_technology(g, actor, str(body.get("achievement", "")),
                                        body.get("card", -1), ev)
            elif action == "trade":
                err = AL.trade(g, actor, body.get("give"), str(body.get("receive", "")), ev)
            elif action == "end":
                err = AL.end_turn(g, actor, ev)
            else:
                return [], "unknown action"
        except (TypeError, ValueError):
            return [], "bad move"
        if err:
            return [], err
    g["sel"] = None
    altay_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


BLACKFLAG_LEN = GR.GAMES_BY_KEY["blackflag"].max_players
BLACKFLAG_TARGET_CARDS = set(BF.ATTACK_CARDS) | {932, 934, 935, 936, 937}


def blackflag_get(state, chat_id):
    return state.setdefault("blackflag", {}).get(str(chat_id))


def blackflag_actor_idx(g, uid):
    if g["phase"] != "playing":
        return None
    return _actor_idx(g, uid, BF.actor(g))


def blackflag_mention(g, user_id):
    return f'<a href="tg://user?id={user_id}">{html.escape(BF.name_of(g, user_id))}</a>'


def blackflag_board_text(g):
    lines = list(BF.board_lines(g))
    if g["phase"] == "playing":
        ref = BF.actor(g)
        player = g["players"][ref]
        if _is_npc(player):
            lines.append("🤖 NPC is playing by itself…")
        else:
            lines.append(f"👉 {blackflag_mention(g, player['user_id'])} - your move.")
    return "\n".join(lines)


BF_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=hXee_G0-voc"


def blackflag_keyboard(g):
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!", "callback_data": "bf:rematch"}]]
    ct = g.get("chat_type") or ("supergroup" if int(g["chat_id"]) < 0 else "private")
    wk = web_keyboard(ct, g["chat_id"], game="blackflag")
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Black Flag", "callback_data": "bf:join"}]]
        if can_add_npc("blackflag", g):
            kb.append([{"text": "🤖 Add NPC", "callback_data": "bf:npc"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("bf", g))
        kb.append([{"text": "▶️ Start game", "callback_data": "bf:start"}])
        kb.append([{"text": "🎥 How to play", "url": BF_HOW_TO_PLAY_URL}])
        return kb + (wk or [])
    kb = []
    pending = g.get("pending")
    if pending:
        legal = BF.legal_actions(g)
        for index in legal["defend"]:
            card = g["players"][legal["actor"]]["hand"][index]
            kb.append([{"text": f"🛡 {index + 1} {BF.CARD_INFO[card][0]}",
                        "callback_data": f"bf:d:{index}"}])
        if legal["pass"]:
            kb.append([{"text": "⏭ Pass", "callback_data": "bf:pass"}])
    elif g.get("sel"):
        for target in BF.legal_actions(g)["targets"]:
            name = g["players"][target]["name"]
            kb.append([{"text": f"🎯 {name}", "callback_data": f"bf:t:{g['sel']['card']}:{target}"}])
        kb.append([{"text": "↩️ Back", "callback_data": "bf:back"}])
    else:
        current = BF.actor(g)
        player = g["players"][current]
        if not player["ship"]:
            for index, ship in enumerate(g["ship_row"]):
                kb.append([{"text": f"🚢 {index + 1} {BF.ship_info(ship)['name']}",
                            "callback_data": f"bf:s:{index}"}])
            if g["ship_deck"] or g["ship_discard"]:
                kb.append([{"text": "🚢 Blind deck", "callback_data": "bf:s:deck"}])
        else:
            row = []
            for index, card in enumerate(player["hand"]):
                row.append({"text": f"🃏 {index + 1} {BF.CARD_INFO[card][0]}",
                            "callback_data": f"bf:p:{index}"})
                if len(row) == 3:
                    kb.append(row)
                    row = []
            if row:
                kb.append(row)
            legal = BF.legal_actions(g)
            extra = []
            if legal["ability"]:
                extra.append({"text": "🔥 Extra Shot", "callback_data": "bf:a"})
            extra.append({"text": "✅ End turn", "callback_data": "bf:e"})
            kb.append(extra)
    if wk:
        kb.extend(wk)
    return kb or None


def blackflag_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        BF.autoplay_npcs(g, ev)  # FB-0302: the NPC plays by itself
    else:
        # Replay ticks: snapshot after each NPC action (see autoplay_npcs).
        BF.autoplay_npcs(g, ev, on_step=_replay_snapshotter(
            replay, _blackflag_board_json, viewer_id))
    lines = [html.escape(event) for event in ev[-14:]]
    r = send_board(g, "blackflag", "\n".join(lines + [blackflag_board_text(g)]),
                   blackflag_keyboard(g))
    if r.get("ok"):
        old = g.get("board_message_id")
        g["board_message_id"] = r["result"]["message_id"]
        if old:
            api("deleteMessage", chat_id=g["chat_id"], message_id=old)


def handle_blackflag(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    g = blackflag_get(state, chat_id)
    if cmd == "/blackflag_rules":
        send(chat_id, BLACKFLAG_RULES)
        return True
    if cmd == "/blackflag":
        if not g:
            creator_name = msg.get("from", {}).get("first_name") or "Player"
            g = BF.new_game(chat_id, uid, creator_name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state.setdefault("blackflag", {})[str(chat_id)] = g
            blackflag_render(g, [f"🏴‍☠️ Black Flag game created by {html.escape(creator_name)}!"])
        else:
            blackflag_render(g)
        return True
    if not g:
        send(chat_id, "No Black Flag game here yet - send /blackflag to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/blackflag_join_npc":
        err = add_npc("blackflag", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            blackflag_render(g)
        return True
    if cmd == "/blackflag_join":
        err = BF.join_game(g, uid, msg.get("from", {}).get("first_name") or "Player")
        send(chat_id, f"⛔ {err}" if err else f"🙋 <b>{name}</b> joined Black Flag.")
        if not err:
            blackflag_render(g)
        return True
    if cmd == "/blackflag_start":
        ev = []
        err = BF.start_game(g, ev)
        send(chat_id, f"⛔ {err}" if err else "🏴‍☠️ Black Flag started!")
        if not err:
            blackflag_render(g, ev)
        return True
    if cmd == "/blackflag_cancel":
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["blackflag"][str(chat_id)]
            send(chat_id, "🗑 Black Flag game cancelled.")
        return True
    if cmd == "/blackflag_rematch":
        ev, err = rematch_game(state, "blackflag", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    idx = blackflag_actor_idx(g, uid)
    if idx is None:
        send(chat_id, "⛔ You're not in this game (or it isn't your turn).")
        return True
    parts = text.split()[1:]
    ev = []
    params = {}
    if cmd == "/blackflag_ship":
        action = "ship"
        params["choice"] = parts[0] if parts and parts[0].isdigit() else "deck"
    elif cmd == "/blackflag_play":
        action = "play"
        if not parts or not parts[0].isdigit():
            send(chat_id, "Usage: /blackflag_play &lt;card#&gt; [target#]")
            return True
        params["index"] = int(parts[0]) - 1
        if len(parts) > 1 and parts[1].isdigit():
            params["target"] = int(parts[1]) - 1
    elif cmd == "/blackflag_defend":
        action = "defend"
        if not parts or not parts[0].isdigit():
            send(chat_id, "Usage: /blackflag_defend &lt;card#&gt;")
            return True
        params["index"] = int(parts[0]) - 1
    elif cmd == "/blackflag_pass":
        action = "pass"
    elif cmd == "/blackflag_end":
        action = "end"
    elif cmd == "/blackflag_ability":
        action = "ability"
        params["indices"] = [int(part) - 1 for part in parts if part.isdigit()]
    else:
        return False
    err = BF.apply_action(g, idx, action, params, ev)
    if err:
        send(chat_id, f"⛔ {err}")
    else:
        g["sel"] = None
        blackflag_render(g, ev)
    return True


def blackflag_board_json(g, viewer_id=None):
    if g["phase"] == "playing" and _is_npc(g["players"][BF.actor(g)]):
        blackflag_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _blackflag_board_json(g, viewer_id)


def _blackflag_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    blackflag_board_json would re-enter autoplay."""
    board = BF.board_json(g, viewer_id)
    board.update({
        "chat_id": g["chat_id"], "rules": BLACKFLAG_RULES,
        "max_players": BF.MAX_PLAYERS,
        "log": board["log"], "is_player": board["me"] is not None,
    })
    return board


def blackflag_api_move(state, chat_id, user_id, body, replay=None):
    g = blackflag_get(state, chat_id)
    if not g:
        return [], "no Black Flag game in that chat"
    action = body.get("action")
    ev = []
    mine = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if mine is not None:
            return ev, None
        name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        err = BF.join_game(g, user_id, name)
        if err:
            return [], err
        ev.append("🙋 joined Black Flag.")
    elif action == "npc":
        if g["phase"] != "lobby":
            return [], "game already started"
        err = add_npc("blackflag", g)
        if err:
            return [], err
        ev.append("🤖 NPC joined - it plays by itself!")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = BF.start_game(g, ev)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "blackflag", chat_id, user_id)
    else:
        actor = blackflag_actor_idx(g, user_id)
        if actor is None:
            return [], "not in this game"
        params = dict(body)
        try:
            if "index" in params:
                params["index"] = int(params["index"])
            if params.get("target") not in (None, ""):
                params["target"] = int(params["target"])
            if "choice" in params and str(params["choice"]).isdigit():
                params["choice"] = int(params["choice"])
        except (TypeError, ValueError):
            return [], "bad move"
        err = BF.apply_action(g, actor, action, params, ev)
        if err:
            return [], err
    g["sel"] = None
    blackflag_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


# ============================================================ Biomos
BIOMOS_RULES = BI.RULES
# FB-0322: tutorial Annalisa linked for the 🎥 How to play button.
BI_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=8qznTUd4ONQ"
# FB-0322: rulebook Annalisa attached, saved in assets.
BI_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/biomos/rulebook.pdf"

def biomos_get(state, chat_id):
    return state.setdefault("biomos", {}).get(str(chat_id))

def biomos_actor_idx(g, uid):
    cur = BI.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def biomos_board_text(g):
    return BI.render_text(g)

def biomos_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="biomos") or []
    rulebook = [[{"text": "📖 Rulebook", "url": BI_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Biomos",
                "callback_data": f"bi:join:{chat_id}"}]]
        if can_add_npc("biomos", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"bi:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("bi", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"bi:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": BI_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"bi:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in BI.pending_options(g)[:20]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"bi:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def biomos_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        BI.autoplay_npcs(g)
    else:
        BI.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _biomos_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, BI.current_player(g))
    text = "\n".join(lines + [biomos_board_text(g)])
    _send_game_board(g, "biomos", text, biomos_keyboard(g))

def biomos_board_json(g, viewer_id=None):
    cur0 = BI.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        biomos_render(g, [])
    return _biomos_board_json(g, viewer_id)


def _biomos_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = BI.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = BI.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": BI.MAX_PLAYERS, "rules": BI.RULES,
                  "log": board.get("events", [])})
    return board

def handle_biomos(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("biomos", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/biomos_rules":
        send(chat_id, BI.RULES); return True
    if cmd == "/biomos":
        if not g:
            g = BI.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            biomos_render(g, [f"🌍 Biomos game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            biomos_render(g)
        return True
    if not g:
        send(chat_id, "No Biomos game here yet - send /biomos to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/biomos_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= BI.MAX_PLAYERS:
            send(chat_id, "⛔ Biomos is 2-4 players (full).")
        else:
            g["players"].append(BI.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Biomos.")
            biomos_render(g)
        return True
    if cmd == "/biomos_join_npc":
        err = add_npc("biomos", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            biomos_render(g)
        return True
    if cmd == "/biomos_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = BI.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🌍 Biomos started!")
            if not err:
                biomos_render(g)
        return True
    if cmd == "/biomos_rematch":
        ev, err = rematch_game(state, "biomos", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/biomos_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Biomos game cancelled.")
        return True
    if cmd == "/biomos_act":
        actor = biomos_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /biomos_act <action_id>"); return True
        err = BI.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        biomos_render(g); return True
    return False

def biomos_api_move(state, chat_id, user_id, body, replay=None):
    g = biomos_get(state, chat_id)
    if not g:
        return [], "no Biomos game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= BI.MAX_PLAYERS:
            return [], "Biomos is 2-4 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(BI.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("biomos", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = BI.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = biomos_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = BI.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "biomos", chat_id, user_id)
    else:
        return [], "unknown action"
    biomos_render(g, ev, replay=replay, viewer_id=user_id); return ev, None



# ============================================================ Carnuta
CARNUTA_RULES = CA.RULES
# FB-0320: tutorial Annalisa linked for the 🎥 How to play button.
CA_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=RmPbgdqa9yA"
# FB-0311 + FB-0320: rulebook saved in assets.
CA_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/carnuta/rulebook.pdf"

def carnuta_get(state, chat_id):
    return state.setdefault("carnuta", {}).get(str(chat_id))

def carnuta_actor_idx(g, uid):
    cur = CA.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def carnuta_board_text(g):
    return CA.render_text(g)

def carnuta_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="carnuta") or []
    rulebook = [[{"text": "📖 Rulebook", "url": CA_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Carnuta",
                "callback_data": f"ca:join:{chat_id}"}]]
        if can_add_npc("carnuta", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"ca:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ca", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"ca:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": CA_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"ca:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in CA.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"ca:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def carnuta_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        CA.autoplay_npcs(g)
    else:
        CA.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _carnuta_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, CA.current_player(g))
    text = "\n".join(lines + [carnuta_board_text(g)])
    _send_game_board(g, "carnuta", text, carnuta_keyboard(g))

def carnuta_board_json(g, viewer_id=None):
    cur0 = CA.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        carnuta_render(g, [])
    return _carnuta_board_json(g, viewer_id)


def _carnuta_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = CA.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = CA.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") in ("play", "draft")
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": CA.MAX_PLAYERS, "rules": CA.RULES,
                  "log": board.get("events", [])})
    return board

def handle_carnuta(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("carnuta", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/carnuta_rules":
        send(chat_id, CA.RULES); return True
    if cmd == "/carnuta":
        if not g:
            g = CA.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            carnuta_render(g, [f"🧙 Carnuta game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            carnuta_render(g)
        return True
    if not g:
        send(chat_id, "No Carnuta game here yet - send /carnuta to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/carnuta_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= CA.MAX_PLAYERS:
            send(chat_id, "⛔ Carnuta is 2-4 players (full).")
        else:
            g["players"].append(CA.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Carnuta.")
            carnuta_render(g)
        return True
    if cmd == "/carnuta_join_npc":
        err = add_npc("carnuta", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            carnuta_render(g)
        return True
    if cmd == "/carnuta_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = CA.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🧙 Carnuta started!")
            if not err:
                carnuta_render(g)
        return True
    if cmd == "/carnuta_rematch":
        ev, err = rematch_game(state, "carnuta", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/carnuta_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Carnuta game cancelled.")
        return True
    if cmd == "/carnuta_act":
        actor = carnuta_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /carnuta_act <action_id>"); return True
        err = CA.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        carnuta_render(g); return True
    return False

def carnuta_api_move(state, chat_id, user_id, body, replay=None):
    g = carnuta_get(state, chat_id)
    if not g:
        return [], "no Carnuta game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= CA.MAX_PLAYERS:
            return [], "Carnuta is 2-4 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(CA.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("carnuta", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = CA.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = carnuta_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = CA.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "carnuta", chat_id, user_id)
    else:
        return [], "unknown action"
    carnuta_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Wandering Towers
WANDERINGTOWERS_RULES = WT.RULES
# FB-0321: tutorial Annalisa linked for the 🎥 How to play button.
WT_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=4sy4BIMQkok"
# FB-0321: rulebook Annalisa attached, saved in assets.
WT_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/wanderingtowers/rulebook.pdf"

def wanderingtowers_get(state, chat_id):
    return state.setdefault("wanderingtowers", {}).get(str(chat_id))

def wanderingtowers_actor_idx(g, uid):
    cur = WT.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def wanderingtowers_board_text(g):
    return WT.render_text(g)

def wanderingtowers_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="wanderingtowers") or []
    rulebook = [[{"text": "📖 Rulebook", "url": WT_RULEBOOK_URL},
                 {"text": "🎥 How to play",
                  "url": WT_HOW_TO_PLAY_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Wandering Towers",
                "callback_data": f"wt:join:{chat_id}"}]]
        if can_add_npc("wanderingtowers", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"wt:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("wt", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"wt:start:{chat_id}"}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"wt:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in WT.pending_options(g)[:20]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"wt:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def wanderingtowers_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        WT.autoplay_npcs(g)
    else:
        WT.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _wanderingtowers_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, WT.current_player(g))
    text = "\n".join(lines + [wanderingtowers_board_text(g)])
    _send_game_board(g, "wanderingtowers", text, wanderingtowers_keyboard(g))

def wanderingtowers_board_json(g, viewer_id=None):
    cur0 = WT.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        wanderingtowers_render(g, [])
    return _wanderingtowers_board_json(g, viewer_id)


def _wanderingtowers_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = WT.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = WT.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": WT.MAX_PLAYERS, "rules": WT.RULES,
                  "log": board.get("events", [])})
    return board

def handle_wanderingtowers(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("wanderingtowers", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/wanderingtowers_rules":
        send(chat_id, WT.RULES); return True
    if cmd == "/wanderingtowers":
        if not g:
            g = WT.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            wanderingtowers_render(g, [f"🏰 Wandering Towers game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            wanderingtowers_render(g)
        return True
    if not g:
        send(chat_id, "No Wandering Towers game here yet - send /wanderingtowers to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/wanderingtowers_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= WT.MAX_PLAYERS:
            send(chat_id, "⛔ Wandering Towers is 2-6 players (full).")
        else:
            g["players"].append(WT.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Wandering Towers.")
            wanderingtowers_render(g)
        return True
    if cmd == "/wanderingtowers_join_npc":
        err = add_npc("wanderingtowers", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            wanderingtowers_render(g)
        return True
    if cmd == "/wanderingtowers_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = WT.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🏰 Wandering Towers started!")
            if not err:
                wanderingtowers_render(g)
        return True
    if cmd == "/wanderingtowers_rematch":
        ev, err = rematch_game(state, "wanderingtowers", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/wanderingtowers_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Wandering Towers game cancelled.")
        return True
    if cmd == "/wanderingtowers_act":
        actor = wanderingtowers_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /wanderingtowers_act <action_id>"); return True
        err = WT.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        wanderingtowers_render(g); return True
    return False

def wanderingtowers_api_move(state, chat_id, user_id, body, replay=None):
    g = wanderingtowers_get(state, chat_id)
    if not g:
        return [], "no Wandering Towers game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= WT.MAX_PLAYERS:
            return [], "Wandering Towers is 2-6 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(WT.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("wanderingtowers", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = WT.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = wanderingtowers_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = WT.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "wanderingtowers", chat_id, user_id)
    else:
        return [], "unknown action"
    wanderingtowers_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Res Arcana
RESARCANA_RULES = RA.RULES
# FB-0314: rulebooks Annalisa attached (base + both expansions).
RA_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/resarcana/rulebook.pdf"
RA_RULEBOOK_LUX_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/resarcana/rulebook-lux.pdf"
RA_RULEBOOK_PEA_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/resarcana/rulebook-perlae.pdf"
# Watch It Played rules teach, matching the other games' lobby button.
RA_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=3E4t4rJjlwE"

def resarcana_get(state, chat_id):
    return state.setdefault("resarcana", {}).get(str(chat_id))

def resarcana_actor_idx(g, uid):
    cur = RA.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def resarcana_board_text(g):
    return RA.render_text(g)

def resarcana_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="resarcana") or []
    rulebooks = [[{"text": "📖 Rulebook", "url": RA_RULEBOOK_URL},
                  {"text": "📖 Lux et Tenebrae", "url": RA_RULEBOOK_LUX_URL},
                  {"text": "📖 Perlae Imperii", "url": RA_RULEBOOK_PEA_URL}]]
    if g["phase"] == "lobby":
        exp = g.get("expansions", {})
        kb = [[{"text": "🙋 Join Res Arcana",
                "callback_data": f"ra:join:{chat_id}"}]]
        if can_add_npc("resarcana", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"ra:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ra", g))
        # FB-0314: lobby toggles for the two expansions.
        kb.append([{"text": "🌗 Lux et Tenebrae: "
                            + ("on" if exp.get("lux") else "off"),
                    "callback_data": f"ra:lux:{chat_id}"},
                   {"text": "⚪ Perlae Imperii: "
                            + ("on" if exp.get("pea") else "off"),
                    "callback_data": f"ra:pea:{chat_id}"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"ra:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": RA_HOW_TO_PLAY_URL}])
        return kb + rulebooks + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"ra:rematch:{chat_id}"}]] \
            + rulebooks + wk
    # Chat fallback buttons: pass first, then the useful options
    # (discard variants other than Gold live in the Mini App).
    opts = [o for o in RA.pending_options(g)
            if o.get("enabled", True)
            and not (o["id"].startswith("discard_")
                     and not o["id"].endswith("_gold"))]
    opts.sort(key=lambda o: o["id"] != "pass")
    kb = [[{"text": o["label"][:56],
            "callback_data": f"ra:act:{chat_id}:{o['id']}"}]
          for o in opts[:20]]
    return kb + rulebooks + wk

def resarcana_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        RA.autoplay_npcs(g)
    else:
        RA.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _resarcana_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, RA.current_player(g))
    text = "\n".join(lines + [resarcana_board_text(g)])
    _send_game_board(g, "resarcana", text, resarcana_keyboard(g))

def resarcana_board_json(g, viewer_id=None):
    cur0 = RA.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        resarcana_render(g, [])
    return _resarcana_board_json(g, viewer_id)


def _resarcana_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = RA.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = RA.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": RA.MAX_PLAYERS, "rules": RA.RULES,
                  "log": board.get("events", [])})
    return board

def handle_resarcana(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("resarcana", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/resarcana_rules":
        send(chat_id, RA.RULES); return True
    if cmd == "/resarcana":
        if not g:
            g = RA.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            resarcana_render(g, [f"🔮 Res Arcana game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            resarcana_render(g)
        return True
    if not g:
        send(chat_id, "No Res Arcana game here yet - send /resarcana to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/resarcana_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= RA.MAX_PLAYERS:
            send(chat_id, "⛔ Res Arcana is 2-5 players (full).")
        else:
            g["players"].append(RA.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Res Arcana.")
            resarcana_render(g)
        return True
    if cmd == "/resarcana_join_npc":
        err = add_npc("resarcana", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            resarcana_render(g)
        return True
    if cmd in ("/resarcana_lux", "/resarcana_perlae"):
        opt = "lux" if cmd == "/resarcana_lux" else "pea"
        label = "🌗 Lux et Tenebrae" if opt == "lux" \
            else "⚪ Perlae Imperii"
        arg = parts[1].lower() if len(parts) > 1 else ""
        value = (arg in ("on", "yes", "true", "1") if arg
                 else not g.get("expansions", {}).get(opt))
        err = RA.set_option(g, opt, value)
        send(chat_id, f"⛔ {err}" if err else
             f"{label} {'enabled' if g['expansions'].get(opt) else 'disabled'}.")
        if not err:
            resarcana_render(g)
        return True
    if cmd == "/resarcana_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = RA.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🔮 Res Arcana started!")
            if not err:
                resarcana_render(g)
        return True
    if cmd == "/resarcana_rematch":
        ev, err = rematch_game(state, "resarcana", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/resarcana_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Res Arcana game cancelled.")
        return True
    if cmd == "/resarcana_act":
        actor = resarcana_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /resarcana_act <action_id>"); return True
        err = RA.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        resarcana_render(g); return True
    return False

def resarcana_api_move(state, chat_id, user_id, body, replay=None):
    g = resarcana_get(state, chat_id)
    if not g:
        return [], "no Res Arcana game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= RA.MAX_PLAYERS:
            return [], "Res Arcana is 2-5 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(RA.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("resarcana", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action in ("lux", "pea"):
        value = body.get("enabled")
        err = RA.set_option(g, action,
                            not g.get("expansions", {}).get(action)
                            if value is None else bool(value))
        if err:
            return [], err
        ev.append(("🌗 Lux et Tenebrae " if action == "lux"
                   else "⚪ Perlae Imperii ")
                  + ("enabled" if g["expansions"].get(action)
                     else "disabled"))
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = RA.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = resarcana_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = RA.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "resarcana", chat_id, user_id)
    else:
        return [], "unknown action"
    resarcana_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Sea Salt and Paper
SEASALTPAPER_RULES = SS.RULES
# FB-0330: tutorial + rulebooks (base + both expansions) Annalisa attached.
SS_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=oxz2BEAAaR8"
SS_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/seasaltpaper/rulebook.pdf"
SS_RULEBOOK_SALT_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/seasaltpaper/rulebook-extra-salt.pdf"
SS_RULEBOOK_PEPPER_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/seasaltpaper/rulebook-extra-pepper.pdf"

def seasaltpaper_get(state, chat_id):
    return state.setdefault("seasaltpaper", {}).get(str(chat_id))

def seasaltpaper_actor_idx(g, uid):
    cur = SS.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def seasaltpaper_board_text(g):
    return SS.render_text(g)

def seasaltpaper_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="seasaltpaper") or []
    rulebooks = [[{"text": "📖 Rulebook", "url": SS_RULEBOOK_URL},
                  {"text": "📖 Extra Salt", "url": SS_RULEBOOK_SALT_URL},
                  {"text": "📖 Extra Pepper", "url": SS_RULEBOOK_PEPPER_URL}]]
    if g["phase"] == "lobby":
        exp = g.get("expansions", {})
        kb = [[{"text": "🙋 Join Sea Salt and Paper",
                "callback_data": f"ss:join:{chat_id}"}]]
        if can_add_npc("seasaltpaper", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"ss:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ss", g))
        # FB-0330: lobby toggles for the two expansions.
        kb.append([{"text": "🧂 Extra Salt: "
                            + ("on" if exp.get("extra_salt") else "off"),
                    "callback_data": f"ss:salt:{chat_id}"},
                   {"text": "🌶️ Extra Pepper: "
                            + ("on" if exp.get("extra_pepper") else "off"),
                    "callback_data": f"ss:pepper:{chat_id}"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"ss:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play", "url": SS_HOW_TO_PLAY_URL}])
        return kb + rulebooks + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"ss:rematch:{chat_id}"}]] \
            + rulebooks + wk
    private_prefixes = ("play_", "trio_", "discard_", "crab_take_",
                        "lobster_take_", "swap_", "shell_down_")
    kb = [[{"text": o["label"][:56],
            "callback_data": f"ss:act:{chat_id}:{o['id']}"}]
          for o in SS.pending_options(g)
          if o.get("enabled", True)
          and not o["id"].startswith(private_prefixes)][:12]
    return kb + rulebooks + wk

def seasaltpaper_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        SS.autoplay_npcs(g)
    else:
        SS.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _seasaltpaper_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, SS.current_player(g))
    text = "\n".join(lines + [seasaltpaper_board_text(g)])
    _send_game_board(g, "seasaltpaper", text, seasaltpaper_keyboard(g))

def seasaltpaper_board_json(g, viewer_id=None):
    cur0 = SS.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        seasaltpaper_render(g, [])
    return _seasaltpaper_board_json(g, viewer_id)


def _seasaltpaper_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = SS.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = SS.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": SS.MAX_PLAYERS, "rules": SS.RULES,
                  "log": board.get("events", [])})
    return board

def handle_seasaltpaper(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("seasaltpaper", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/seasaltpaper_rules":
        send(chat_id, SS.RULES); return True
    if cmd == "/seasaltpaper":
        if not g:
            g = SS.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            seasaltpaper_render(g, [f"🐚 Sea Salt and Paper game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            seasaltpaper_render(g)
        return True
    if not g:
        send(chat_id, "No Sea Salt and Paper game here yet - send /seasaltpaper to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/seasaltpaper_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= SS.MAX_PLAYERS:
            send(chat_id, "⛔ Sea Salt and Paper is 2-4 players (full).")
        else:
            g["players"].append(SS.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Sea Salt and Paper.")
            seasaltpaper_render(g)
        return True
    if cmd == "/seasaltpaper_join_npc":
        err = add_npc("seasaltpaper", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            seasaltpaper_render(g)
        return True
    if cmd in ("/seasaltpaper_salt", "/seasaltpaper_pepper"):
        opt = "extra_salt" if cmd == "/seasaltpaper_salt" else "extra_pepper"
        label = "🧂 Extra Salt" if opt == "extra_salt" \
            else "🌶️ Extra Pepper"
        arg = parts[1].lower() if len(parts) > 1 else ""
        value = (arg in ("on", "yes", "true", "1") if arg
                 else not g.get("expansions", {}).get(opt))
        err = SS.set_option(g, opt, value)
        send(chat_id, f"⛔ {err}" if err else
             f"{label} {'enabled' if g['expansions'].get(opt) else 'disabled'}.")
        if not err:
            seasaltpaper_render(g)
        return True
    if cmd == "/seasaltpaper_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = SS.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🐚 Sea Salt and Paper started!")
            if not err:
                seasaltpaper_render(g)
        return True
    if cmd == "/seasaltpaper_rematch":
        ev, err = rematch_game(state, "seasaltpaper", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/seasaltpaper_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Sea Salt and Paper game cancelled.")
        return True
    if cmd == "/seasaltpaper_act":
        actor = seasaltpaper_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /seasaltpaper_act <action_id>"); return True
        err = SS.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        seasaltpaper_render(g); return True
    return False

def seasaltpaper_api_move(state, chat_id, user_id, body, replay=None):
    g = seasaltpaper_get(state, chat_id)
    if not g:
        return [], "no Sea Salt and Paper game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= SS.MAX_PLAYERS:
            return [], "Sea Salt and Paper is 2-4 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(SS.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("seasaltpaper", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action in ("extra_salt", "extra_pepper"):
        value = body.get("enabled")
        err = SS.set_option(g, action,
                            not g.get("expansions", {}).get(action)
                            if value is None else bool(value))
        if err:
            return [], err
        ev.append(("🧂 Extra Salt " if action == "extra_salt"
                   else "🌶️ Extra Pepper ")
                  + ("enabled" if g["expansions"].get(action)
                     else "disabled"))
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = SS.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = seasaltpaper_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = SS.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "seasaltpaper", chat_id, user_id)
    else:
        return [], "unknown action"
    seasaltpaper_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Reforest
REFOREST_RULES = RF.RULES
# FB-0327: tutorial Annalisa linked for the 🎥 How to play button.
RF_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=4JURx7RLZa8"
# FB-0327: rulebook saved in assets.
RF_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/reforest/rulebook.pdf"

def reforest_get(state, chat_id):
    return state.setdefault("reforest", {}).get(str(chat_id))

def reforest_actor_idx(g, uid):
    cur = RF.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def reforest_board_text(g):
    return RF.render_text(g)

def reforest_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="reforest") or []
    rulebook = [[{"text": "📖 Rulebook", "url": RF_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Reforest",
                "callback_data": f"rf:join:{chat_id}"}]]
        if can_add_npc("reforest", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"rf:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("rf", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"rf:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": RF_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"rf:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in RF.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"rf:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def reforest_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        RF.autoplay_npcs(g)
    else:
        RF.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _reforest_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, RF.current_player(g))
    text = "\n".join(lines + [reforest_board_text(g)])
    _send_game_board(g, "reforest", text, reforest_keyboard(g))

def reforest_board_json(g, viewer_id=None):
    cur0 = RF.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        reforest_render(g, [])
    return _reforest_board_json(g, viewer_id)


def _reforest_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = RF.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = RF.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": RF.MAX_PLAYERS, "rules": RF.RULES,
                  "log": board.get("events", [])})
    return board

def handle_reforest(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("reforest", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/reforest_rules":
        send(chat_id, RF.RULES); return True
    if cmd == "/reforest":
        if not g:
            g = RF.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            reforest_render(g, [f"🌳 Reforest game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            reforest_render(g)
        return True
    if not g:
        send(chat_id, "No Reforest game here yet - send /reforest to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/reforest_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= RF.MAX_PLAYERS:
            send(chat_id, "⛔ Reforest is 1-4 players (full).")
        else:
            g["players"].append(RF.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Reforest.")
            reforest_render(g)
        return True
    if cmd == "/reforest_join_npc":
        err = add_npc("reforest", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            reforest_render(g)
        return True
    if cmd == "/reforest_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = RF.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🌳 Reforest started!")
            if not err:
                reforest_render(g)
        return True
    if cmd == "/reforest_rematch":
        ev, err = rematch_game(state, "reforest", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/reforest_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Reforest game cancelled.")
        return True
    if cmd == "/reforest_act":
        actor = reforest_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /reforest_act <action_id>"); return True
        err = RF.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        reforest_render(g); return True
    return False

def reforest_api_move(state, chat_id, user_id, body, replay=None):
    g = reforest_get(state, chat_id)
    if not g:
        return [], "no Reforest game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= RF.MAX_PLAYERS:
            return [], "Reforest is 1-4 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(RF.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("reforest", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = RF.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = reforest_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = RF.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "reforest", chat_id, user_id)
    else:
        return [], "unknown action"
    reforest_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


# ============================================================ Harmonies
HARMONIES_RULES = HM.RULES
# FB-0328/0329: tutorials Annalisa linked for the 🎥 buttons.
HM_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=9KnVmcKEg7I"
HM_HOW_TO_CRESCENDO_URL = "https://www.youtube.com/watch?v=7pVYzpq6Wh0"
# FB-0328: rulebook Annalisa attached, saved in assets.
HM_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/harmonies/rulebook.pdf"

def harmonies_get(state, chat_id):
    return state.setdefault("harmonies", {}).get(str(chat_id))

def harmonies_actor_idx(g, uid):
    cur = HM.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def harmonies_board_text(g):
    return HM.render_text(g)

def harmonies_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="harmonies") or []
    links = [[{"text": "🎥 How to play - Base Game",
               "url": HM_HOW_TO_PLAY_URL}],
             [{"text": "🎥 How to play - Crescendo Expansion",
               "url": HM_HOW_TO_CRESCENDO_URL}],
             [{"text": "📖 Rulebook", "url": HM_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Harmonies",
                "callback_data": f"hm:join:{chat_id}"}]]
        if can_add_npc("harmonies", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"hm:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("hm", g))
        for opt in HM.pending_options(g):  # side / Pulse / Crescendo
            kb.append([{"text": opt["label"][:56],
                        "callback_data": f"hm:act:{chat_id}:{opt['id']}"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"hm:start:{chat_id}"}])
        return kb + links + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"hm:rematch:{chat_id}"}]] \
            + links + wk
    kb = []
    for opt in HM.pending_options(g)[:20]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"hm:act:{chat_id}:{opt['id']}"}])
    return kb + links + wk

def harmonies_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        HM.autoplay_npcs(g)
    else:
        HM.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _harmonies_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, HM.current_player(g))
    text = "\n".join(lines + [harmonies_board_text(g)])
    _send_game_board(g, "harmonies", text, harmonies_keyboard(g))

def harmonies_board_json(g, viewer_id=None):
    cur0 = HM.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        harmonies_render(g, [])
    return _harmonies_board_json(g, viewer_id)

def harmonies_mygames(state, uid):
    # FB-0348: one broken saved game must not break mygames (and
    # blank the Mini App) for every other Harmonies game.
    games = []
    for g in state.get("harmonies", {}).values():
        try:
            if any(p["user_id"] == uid for p in g["players"]):
                games.append(harmonies_board_json(g, uid))
        except Exception:
            continue
    return games


def _harmonies_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = HM.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = HM.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": HM.MAX_PLAYERS, "rules": HM.RULES,
                  "log": board.get("events", [])})
    return board

def handle_harmonies(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("harmonies", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/harmonies_rules":
        send(chat_id, HM.RULES); return True
    if cmd == "/harmonies":
        if not g:
            g = HM.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            harmonies_render(g, [f"🦁 Harmonies game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            harmonies_render(g)
        return True
    if not g:
        send(chat_id, "No Harmonies game here yet - send /harmonies to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/harmonies_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= HM.MAX_PLAYERS:
            send(chat_id, "⛔ Harmonies is 1-4 players (full).")
        else:
            g["players"].append(HM.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Harmonies.")
            harmonies_render(g)
        return True
    if cmd == "/harmonies_join_npc":
        err = add_npc("harmonies", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            harmonies_render(g)
        return True
    if cmd in ("/harmonies_side", "/harmonies_pulse",
               "/harmonies_crescendo"):
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Options can only change in the lobby.")
        elif not any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "⛔ Join first.")
        else:
            choice = {"side": "toggle_side", "pulse": "toggle_pulse",
                      "crescendo": "toggle_crescendo"}[
                          cmd.rsplit("_", 1)[1]]
            err = HM.apply_action(g, 0, choice)
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                harmonies_render(g)
        return True
    if cmd == "/harmonies_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = HM.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🦁 Harmonies started!")
            if not err:
                harmonies_render(g)
        return True
    if cmd == "/harmonies_rematch":
        ev, err = rematch_game(state, "harmonies", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/harmonies_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Harmonies game cancelled.")
        return True
    if cmd == "/harmonies_act":
        if len(parts) < 2:
            send(chat_id, "Usage: /harmonies_act <action_id>"); return True
        if g["phase"] == "lobby":
            if not any(p["user_id"] == uid for p in g["players"]):
                send(chat_id, "⛔ Join first."); return True
            err = HM.apply_action(g, 0, parts[1])
        else:
            actor = harmonies_actor_idx(g, uid)
            if actor is None:
                send(chat_id, "⛔ Not your turn."); return True
            err = HM.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        harmonies_render(g); return True
    return False

def harmonies_api_move(state, chat_id, user_id, body, replay=None):
    g = harmonies_get(state, chat_id)
    if not g:
        return [], "no Harmonies game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= HM.MAX_PLAYERS:
            return [], "Harmonies is 1-4 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(HM.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("harmonies", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = HM.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        choice = str(body.get("choice") or body.get("action_id") or "")
        if g["phase"] == "lobby":  # side / Pulse / Crescendo toggles
            if not any(p["user_id"] == user_id for p in g["players"]):
                return [], "join first"
            err = HM.apply_action(g, 0, choice)
        else:
            actor = harmonies_actor_idx(g, user_id)
            if actor is None:
                return [], "not your turn"
            err = HM.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "harmonies", chat_id, user_id)
    else:
        return [], "unknown action"
    harmonies_render(g, ev, replay=replay, viewer_id=user_id); return ev, None

# ============================================================ Parks
PARKS_RULES = PK.RULES
# FB-0331: tutorial Annalisa linked for the 🎥 How to play button.
PK_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=J8tr_h1S2EY"
# FB-0331: rulebook Annalisa attached, saved in assets.
PK_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/parks/rulebook.pdf"

def parks_get(state, chat_id):
    return state.setdefault("parks", {}).get(str(chat_id))

def parks_actor_idx(g, uid):
    cur = PK.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def parks_board_text(g):
    return PK.render_text(g)

def parks_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="parks") or []
    rulebook = [[{"text": "📖 Rulebook", "url": PK_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        opts = g.get("options", {})
        kb = [[{"text": "🙋 Join Parks",
                "callback_data": f"pk:join:{chat_id}"}]]
        if can_add_npc("parks", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"pk:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("pk", g))
        # FB-0331 lobby buttons: passion choice vs random,
        # camping mode, Teddy Ranger.
        for name, label in (
                ("passion_choice",
                 "💛 Choose Passion card (deal 2, keep 1)"),
                ("camping", "⛺ Campfire / camping mode"),
                ("teddy", "🧸 Teddy Ranger")):
            kb.append([{
                "text": f"{label}: "
                        f"{'on' if opts.get(name) else 'off'}",
                "callback_data": f"pk:toggle:{chat_id}:{name}"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"pk:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": PK_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"pk:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in PK.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"pk:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def parks_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        PK.autoplay_npcs(g)
    else:
        PK.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _parks_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, PK.current_player(g))
    text = "\n".join(lines + [parks_board_text(g)])
    _send_game_board(g, "parks", text, parks_keyboard(g))

def parks_board_json(g, viewer_id=None):
    cur0 = PK.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        parks_render(g, [])
    return _parks_board_json(g, viewer_id)


def _parks_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = PK.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = PK.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": PK.MAX_PLAYERS, "rules": PK.RULES,
                  "log": board.get("events", [])})
    return board

def handle_parks(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("parks", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/parks_rules":
        send(chat_id, PK.RULES); return True
    if cmd == "/parks":
        if not g:
            g = PK.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            parks_render(g, [f"🏞️ Parks game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            parks_render(g)
        return True
    if not g:
        send(chat_id, "No Parks game here yet - send /parks to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/parks_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= PK.MAX_PLAYERS:
            send(chat_id, "⛔ Parks is 2-5 players (full).")
        else:
            g["players"].append(PK.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Parks.")
            parks_render(g)
        return True
    if cmd == "/parks_join_npc":
        err = add_npc("parks", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            parks_render(g)
        return True
    if cmd in ("/parks_passion", "/parks_camping", "/parks_teddy"):
        opt = {"/parks_passion": "passion_choice",
               "/parks_camping": "camping",
               "/parks_teddy": "teddy"}[cmd]
        if not any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "⛔ Join the game first.")
        else:
            err = PK.set_option(g, opt,
                                not g["options"].get(opt))
            if err:
                send(chat_id, f"⛔ {err}")
            else:
                parks_render(g)
        return True
    if cmd == "/parks_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = PK.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🏞️ Parks started!")
            if not err:
                parks_render(g)
        return True
    if cmd == "/parks_rematch":
        ev, err = rematch_game(state, "parks", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/parks_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Parks game cancelled.")
        return True
    if cmd == "/parks_act":
        actor = parks_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /parks_act <action_id>"); return True
        err = PK.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        parks_render(g); return True
    return False

def parks_api_move(state, chat_id, user_id, body, replay=None):
    g = parks_get(state, chat_id)
    if not g:
        return [], "no Parks game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= PK.MAX_PLAYERS:
            return [], "Parks is 2-5 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(PK.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("parks", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action in ("passion_choice", "camping", "teddy",
                    "toggle_passion_choice", "toggle_camping",
                    "toggle_teddy"):
        # Mini App lobby toggles (parks.js sends the bare name).
        if not any(p["user_id"] == user_id for p in g["players"]):
            return [], "join the game first"
        opt = action[len("toggle_"):] \
            if action.startswith("toggle_") else action
        err = PK.set_option(g, opt, not g["options"].get(opt))
        if err:
            return [], err
        ev.append(f"{opt} {'on' if g['options'][opt] else 'off'}")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = PK.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = parks_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = PK.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "parks", chat_id, user_id)
    else:
        return [], "unknown action"
    parks_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


REMATCH_END_PHASES = dict(GR.REMATCH_END_PHASES)

# ============================================================ Citadels Duel
CITADELSDUEL_RULES = CD.RULES
# FB-0333: tutorial Annalisa linked for the 🎥 How to play button.
CD_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=mHgnjtbtsnE"
# FB-0333: rulebook saved in assets.
CD_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/citadelsduel/rulebook.pdf"

def citadelsduel_get(state, chat_id):
    return state.setdefault("citadelsduel", {}).get(str(chat_id))

def citadelsduel_actor_idx(g, uid):
    cur = CD.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def citadelsduel_board_text(g):
    return CD.render_text(g)

def citadelsduel_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="citadelsduel") or []
    rulebook = [[{"text": "📖 Rulebook", "url": CD_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Citadels Duel",
                "callback_data": f"cd:join:{chat_id}"}]]
        if can_add_npc("citadelsduel", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"cd:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("cd", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"cd:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": CD_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"cd:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in CD.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"cd:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def citadelsduel_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        CD.autoplay_npcs(g)
    else:
        CD.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _citadelsduel_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, CD.current_player(g))
    text = "\n".join(lines + [citadelsduel_board_text(g)])
    _send_game_board(g, "citadelsduel", text, citadelsduel_keyboard(g))

def citadelsduel_board_json(g, viewer_id=None):
    cur0 = CD.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        citadelsduel_render(g, [])
    return _citadelsduel_board_json(g, viewer_id)


def _citadelsduel_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = CD.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = CD.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") not in ("lobby", "game_end")
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": CD.MAX_PLAYERS, "rules": CD.RULES,
                  "log": board.get("events", [])})
    return board

def handle_citadelsduel(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("citadelsduel", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/citadelsduel_rules":
        send(chat_id, CD.RULES); return True
    if cmd == "/citadelsduel":
        if not g:
            g = CD.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            citadelsduel_render(g, [f"🏰 Citadels Duel game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            citadelsduel_render(g)
        return True
    if not g:
        send(chat_id, "No Citadels Duel game here yet - send /citadelsduel to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/citadelsduel_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= CD.MAX_PLAYERS:
            send(chat_id, "⛔ Citadels Duel is 2 players (full).")
        else:
            g["players"].append(CD.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Citadels Duel.")
            citadelsduel_render(g)
        return True
    if cmd == "/citadelsduel_join_npc":
        err = add_npc("citadelsduel", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            citadelsduel_render(g)
        return True
    if cmd == "/citadelsduel_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = CD.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🏰 Citadels Duel started!")
            if not err:
                citadelsduel_render(g)
        return True
    if cmd == "/citadelsduel_rematch":
        ev, err = rematch_game(state, "citadelsduel", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/citadelsduel_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Citadels Duel game cancelled.")
        return True
    if cmd == "/citadelsduel_act":
        actor = citadelsduel_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /citadelsduel_act <action_id>"); return True
        err = CD.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        citadelsduel_render(g); return True
    return False

def citadelsduel_api_move(state, chat_id, user_id, body, replay=None):
    g = citadelsduel_get(state, chat_id)
    if not g:
        return [], "no Citadels Duel game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= CD.MAX_PLAYERS:
            return [], "Citadels Duel is 2 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(CD.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("citadelsduel", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = CD.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = citadelsduel_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = CD.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "citadelsduel", chat_id, user_id)
    else:
        return [], "unknown action"
    citadelsduel_render(g, ev, replay=replay, viewer_id=user_id); return ev, None

# ============================================================ Finca
FINCA_RULES = FI.RULES
# FB-0334: tutorial Annalisa linked for the 🎥 How to play button.
FI_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=5gRZJLbiwms"
# FB-0334: rulebook saved in assets.
FI_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/finca/rulebook.pdf"

def finca_get(state, chat_id):
    return state.setdefault("finca", {}).get(str(chat_id))

def finca_actor_idx(g, uid):
    cur = FI.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def finca_board_text(g):
    return FI.render_text(g)

def finca_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="finca") or []
    rulebook = [[{"text": "📖 Rulebook", "url": FI_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Finca",
                "callback_data": f"fi:join:{chat_id}"}]]
        if can_add_npc("finca", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"fi:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("fi", g))
        kb.append([{"text": "🎴 Action tiles mini-expansion: "
                    + ("✅ on" if g.get("action_tiles") else "⬜ off"),
                    "callback_data": f"fi:opt:{chat_id}:action_tiles"}])
        kb.append([{"text": "🎁 Bonus tiles mini-expansion: "
                    + ("✅ on" if g.get("bonus_tiles") else "⬜ off"),
                    "callback_data": f"fi:opt:{chat_id}:bonus_tiles"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"fi:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": FI_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"fi:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in FI.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"fi:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def finca_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        FI.autoplay_npcs(g)
    else:
        FI.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _finca_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, FI.current_player(g))
    text = "\n".join(lines + [finca_board_text(g)])
    _send_game_board(g, "finca", text, finca_keyboard(g))

def finca_board_json(g, viewer_id=None):
    cur0 = FI.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        finca_render(g, [])
    return _finca_board_json(g, viewer_id)


def _finca_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = FI.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = FI.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": FI.MAX_PLAYERS, "rules": FI.RULES,
                  "log": board.get("events", [])})
    return board

def handle_finca(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("finca", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/finca_rules":
        send(chat_id, FI.RULES); return True
    if cmd == "/finca":
        if not g:
            g = FI.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            finca_render(g, [f"🫏 Finca game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            finca_render(g)
        return True
    if not g:
        send(chat_id, "No Finca game here yet - send /finca to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/finca_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= FI.MAX_PLAYERS:
            send(chat_id, "⛔ Finca is 2-5 players (full).")
        else:
            g["players"].append(FI.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Finca.")
            finca_render(g)
        return True
    if cmd == "/finca_join_npc":
        err = add_npc("finca", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            finca_render(g)
        return True
    if cmd == "/finca_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = FI.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🫏 Finca started!")
            if not err:
                finca_render(g)
        return True
    if cmd == "/finca_rematch":
        ev, err = rematch_game(state, "finca", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/finca_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Finca game cancelled.")
        return True
    if cmd == "/finca_act":
        actor = finca_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /finca_act <action_id>"); return True
        err = FI.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        finca_render(g); return True
    return False

def finca_api_move(state, chat_id, user_id, body, replay=None):
    g = finca_get(state, chat_id)
    if not g:
        return [], "no Finca game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= FI.MAX_PLAYERS:
            return [], "Finca is 2-5 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(FI.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("finca", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = FI.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action == "option":
        err = FI.set_option(g, str(body.get("option") or ""),
                            bool(body.get("value")))
        if err:
            return [], err
        ev.append("option")
    elif action in ("act", "move"):
        actor = finca_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = FI.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "finca", chat_id, user_id)
    else:
        return [], "unknown action"
    finca_render(g, ev, replay=replay, viewer_id=user_id); return ev, None

# ============================================================ Love Letter
LOVELETTER_RULES = LL.RULES
# FB-0335: tutorial Annalisa linked for the 🎥 How to play button.
LL_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=WAiI7G3QdOU"
# FB-0335: rulebook saved in assets.
LL_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/loveletter/rulebook.pdf"

def loveletter_get(state, chat_id):
    return state.setdefault("loveletter", {}).get(str(chat_id))

def loveletter_actor_idx(g, uid):
    cur = LL.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def loveletter_board_text(g):
    return LL.render_text(g)

def loveletter_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="loveletter") or []
    rulebook = [[{"text": "📖 Rulebook", "url": LL_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Love Letter",
                "callback_data": f"ll:join:{chat_id}"}]]
        if can_add_npc("loveletter", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"ll:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("ll", g))
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"ll:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": LL_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"ll:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in LL.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"ll:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def loveletter_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        LL.autoplay_npcs(g)
    else:
        LL.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _loveletter_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, LL.current_player(g))
    text = "\n".join(lines + [loveletter_board_text(g)])
    _send_game_board(g, "loveletter", text, loveletter_keyboard(g))

def loveletter_board_json(g, viewer_id=None):
    cur0 = LL.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        loveletter_render(g, [])
    return _loveletter_board_json(g, viewer_id)


def _loveletter_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = LL.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = LL.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": LL.MAX_PLAYERS, "rules": LL.RULES,
                  "log": board.get("events", [])})
    return board

def handle_loveletter(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("loveletter", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/loveletter_rules":
        send(chat_id, LL.RULES); return True
    if cmd == "/loveletter":
        if not g:
            g = LL.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            loveletter_render(g, [f"💌 Love Letter game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            loveletter_render(g)
        return True
    if not g:
        send(chat_id, "No Love Letter game here yet - send /loveletter to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/loveletter_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= LL.MAX_PLAYERS:
            send(chat_id, "⛔ Love Letter is 2-6 players (full).")
        else:
            g["players"].append(LL.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Love Letter.")
            loveletter_render(g)
        return True
    if cmd == "/loveletter_join_npc":
        err = add_npc("loveletter", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            loveletter_render(g)
        return True
    if cmd == "/loveletter_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = LL.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "💌 Love Letter started!")
            if not err:
                loveletter_render(g)
        return True
    if cmd == "/loveletter_rematch":
        ev, err = rematch_game(state, "loveletter", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/loveletter_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Love Letter game cancelled.")
        return True
    if cmd == "/loveletter_act":
        actor = loveletter_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /loveletter_act <action_id>"); return True
        err = LL.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        loveletter_render(g); return True
    return False

def loveletter_api_move(state, chat_id, user_id, body, replay=None):
    g = loveletter_get(state, chat_id)
    if not g:
        return [], "no Love Letter game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= LL.MAX_PLAYERS:
            return [], "Love Letter is 2-6 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(LL.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("loveletter", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = LL.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = loveletter_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = LL.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "loveletter", chat_id, user_id)
    else:
        return [], "unknown action"
    loveletter_render(g, ev, replay=replay, viewer_id=user_id); return ev, None

# ============================================================ 7 Wonders Duel
SEVENWONDERSDUEL_RULES = SW.RULES
# FB-0336/FB-0337: rulebooks saved in assets; tutorial videos
# linked by Annalisa.
SW_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/sevenwondersduel/rulebook.pdf"
SW_RULEBOOK_PANTHEON_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/sevenwondersduel/rulebook-pantheon.pdf"
SW_RULEBOOK_AGORA_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/sevenwondersduel/rulebook-agora.pdf"
SW_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=v6CQFd4Enf0"
SW_HOW_TO_AGORA_URL = "https://www.youtube.com/watch?v=6RGu0WhPhMA"
SW_HOW_TO_PANTHEON_URL = "https://www.youtube.com/watch?v=1wG34BYnd1U"

def sevenwondersduel_get(state, chat_id):
    return state.setdefault("sevenwondersduel", {}).get(str(chat_id))

def sevenwondersduel_actor_idx(g, uid):
    cur = SW.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def sevenwondersduel_board_text(g):
    return SW.render_text(g)

def sevenwondersduel_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="sevenwondersduel") or []
    rulebook = [[{"text": "🎥 How to play", "url": SW_HOW_TO_PLAY_URL},
                 {"text": "📖 Rulebook", "url": SW_RULEBOOK_URL}]]
    lobby_links = [
        [{"text": "🎥 How to play - Pantheon",
          "url": SW_HOW_TO_PANTHEON_URL},
         {"text": "📖 Pantheon rulebook",
          "url": SW_RULEBOOK_PANTHEON_URL}],
        [{"text": "🎥 How to play - Agora",
          "url": SW_HOW_TO_AGORA_URL},
         {"text": "📖 Agora rulebook",
          "url": SW_RULEBOOK_AGORA_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join 7 Wonders Duel",
                "callback_data": f"sw:join:{chat_id}"}]]
        if can_add_npc("sevenwondersduel", g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"sw:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("sw", g))
        # FB-0336: expansion toggles (creator only, enforced in
        # SW.toggle_option).
        for key, label in (("pantheon", "🏛️ Pantheon"),
                           ("agora", "🏛️ Agora")):
            kb.append([{"text": f"{'✅' if g['options'][key] else '⬜'} {label} expansion",
                        "callback_data": f"sw:toggle:{chat_id}:{key}"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"sw:start:{chat_id}"}])
        return kb + rulebook + lobby_links + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"sw:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in SW.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"sw:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def sevenwondersduel_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        SW.autoplay_npcs(g)
    else:
        SW.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _sevenwondersduel_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, SW.current_player(g))
    text = "\n".join(lines + [sevenwondersduel_board_text(g)])
    _send_game_board(g, "sevenwondersduel", text, sevenwondersduel_keyboard(g))

def sevenwondersduel_board_json(g, viewer_id=None):
    cur0 = SW.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        sevenwondersduel_render(g, [])
    return _sevenwondersduel_board_json(g, viewer_id)


def _sevenwondersduel_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = SW.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if len(g["players"]) == 2:
        board = SW.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "step": g.get("step"),
                 "options": g.get("options", {}),
                 "players": [{"name": p["name"],
                              "user_id": p["user_id"],
                              "npc": bool(p.get("npc"))}
                             for p in g["players"]]}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "max_players": SW.MAX_PLAYERS, "rules": SW.RULES,
                  "log": board.get("events", [])})
    return board

def handle_sevenwondersduel(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("sevenwondersduel", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/sevenwondersduel_rules":
        send(chat_id, SW.RULES); return True
    if cmd == "/sevenwondersduel":
        if not g:
            g = SW.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            sevenwondersduel_render(g, [f"🏛️ 7 Wonders Duel game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            sevenwondersduel_render(g)
        return True
    if not g:
        send(chat_id, "No 7 Wonders Duel game here yet - send /sevenwondersduel to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/sevenwondersduel_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= SW.MAX_PLAYERS:
            send(chat_id, "⛔ 7 Wonders Duel is exactly 2 players (full).")
        else:
            g["players"].append(SW.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined 7 Wonders Duel.")
            sevenwondersduel_render(g)
        return True
    if cmd == "/sevenwondersduel_join_npc":
        err = add_npc("sevenwondersduel", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            sevenwondersduel_render(g)
        return True
    if cmd in ("/sevenwondersduel_pantheon", "/sevenwondersduel_agora"):
        err = SW.toggle_option(g, cmd.rsplit("_", 1)[1], uid)
        send(chat_id, f"⛔ {err}" if err else "🏛️ Expansion toggled.")
        if not err:
            sevenwondersduel_render(g)
        return True
    if cmd == "/sevenwondersduel_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = SW.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🏛️ 7 Wonders Duel started!")
            if not err:
                sevenwondersduel_render(g)
        return True
    if cmd == "/sevenwondersduel_rematch":
        ev, err = rematch_game(state, "sevenwondersduel", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/sevenwondersduel_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 7 Wonders Duel game cancelled.")
        return True
    if cmd == "/sevenwondersduel_act":
        actor = sevenwondersduel_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /sevenwondersduel_act <action_id>"); return True
        err = SW.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        sevenwondersduel_render(g); return True
    return False

def sevenwondersduel_api_move(state, chat_id, user_id, body, replay=None):
    g = sevenwondersduel_get(state, chat_id)
    if not g:
        return [], "no 7 Wonders Duel game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= SW.MAX_PLAYERS:
            return [], "7 Wonders Duel is exactly 2 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(SW.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        err = add_npc("sevenwondersduel", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action in ("toggle_pantheon", "toggle_agora"):
        err = SW.toggle_option(g, action[len("toggle_"):], user_id)
        if err:
            return [], err
        ev.append(action)
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = SW.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = sevenwondersduel_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = SW.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "sevenwondersduel", chat_id, user_id)
    else:
        return [], "unknown action"
    sevenwondersduel_render(g, ev, replay=replay, viewer_id=user_id); return ev, None

# ============================================================ Pixies
PIXIES_RULES = PX.RULES
# FB-0338: tutorial linked for the 🎥 How to play button.
PX_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=Md3J335rZWM"
# FB-0338: rulebook saved in assets.
PX_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/pixies/rulebook.pdf"

def pixies_get(state, chat_id):
    return state.setdefault("pixies", {}).get(str(chat_id))

def pixies_actor_idx(g, uid):
    cur = PX.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def pixies_board_text(g):
    return PX.render_text(g)

def pixies_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="pixies") or []
    rulebook = [[{"text": "📖 Rulebook", "url": PX_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Pixies",
                "callback_data": f"px:join:{chat_id}"}]]
        if can_add_npc("pixies", g) \
                and len(g["players"]) < PX.max_players(g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"px:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("px", g))
        kb.append([{"text": ("✅" if g.get("flower_power") else "⬜")
                    + " 🌸 Flower Power expansion",
                    "callback_data": f"px:toggle_flower:{chat_id}"}])
        kb.append([{"text": ("✅" if g.get("little_giants") else "⬜")
                    + " 🧌 Piccoli Giganti (Little Giants) expansion",
                    "callback_data": f"px:toggle_giants:{chat_id}"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"px:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": PX_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"px:rematch:{chat_id}"}]] \
            + rulebook + wk
    kb = []
    for opt in PX.pending_options(g)[:24]:
        if not opt.get("enabled", True):
            continue
        kb.append([{"text": opt["label"][:56],
                    "callback_data": f"px:act:{chat_id}:{opt['id']}"}])
    return kb + rulebook + wk

def pixies_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        PX.autoplay_npcs(g)
    else:
        PX.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _pixies_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, PX.current_player(g))
    text = "\n".join(lines + [pixies_board_text(g)])
    _send_game_board(g, "pixies", text, pixies_keyboard(g))

def pixies_board_json(g, viewer_id=None):
    cur0 = PX.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        pixies_render(g, [])
    return _pixies_board_json(g, viewer_id)


def _pixies_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = PX.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = PX.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") == "play"
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "rules": PX.RULES,
                  "log": board.get("events", [])})
    return board

def handle_pixies(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("pixies", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/pixies_rules":
        send(chat_id, PX.RULES); return True
    if cmd == "/pixies":
        if not g:
            g = PX.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            pixies_render(g, [f"🧚 Pixies game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            pixies_render(g)
        return True
    if not g:
        send(chat_id, "No Pixies game here yet - send /pixies to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/pixies_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= PX.max_players(g):
            send(chat_id, f"⛔ Pixies is 2-{PX.max_players(g)} players (full).")
        else:
            g["players"].append(PX.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Pixies.")
            pixies_render(g)
        return True
    if cmd == "/pixies_join_npc":
        err = None if len(g["players"]) < PX.max_players(g) \
            else f"⛔ Pixies is 2-{PX.max_players(g)} players (full)."
        err = err or add_npc("pixies", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            pixies_render(g)
        return True
    if cmd in ("/pixies_flower", "/pixies_giants"):
        err = PX.toggle_option(
            g, "flower_power" if cmd == "/pixies_flower"
            else "little_giants")
        send(chat_id, f"⛔ {err}" if err else "🧚 Expansion toggled.")
        if not err:
            pixies_render(g)
        return True
    if cmd == "/pixies_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = PX.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🧚 Pixies started!")
            if not err:
                pixies_render(g)
        return True
    if cmd == "/pixies_rematch":
        ev, err = rematch_game(state, "pixies", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/pixies_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Pixies game cancelled.")
        return True
    if cmd == "/pixies_act":
        actor = pixies_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /pixies_act <action_id>"); return True
        err = PX.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        pixies_render(g); return True
    return False

def pixies_api_move(state, chat_id, user_id, body, replay=None):
    g = pixies_get(state, chat_id)
    if not g:
        return [], "no Pixies game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= PX.max_players(g):
            return [], f"Pixies is 2-{PX.max_players(g)} players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(PX.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        if len(g["players"]) >= PX.max_players(g):
            return [], f"Pixies is 2-{PX.max_players(g)} players (full)"
        err = add_npc("pixies", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action in ("toggle_flower", "toggle_giants"):
        err = PX.toggle_option(
            g, "flower_power" if action == "toggle_flower"
            else "little_giants")
        if err:
            return [], err
        ev.append("expansion toggled")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = PX.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = pixies_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = PX.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "pixies", chat_id, user_id)
    else:
        return [], "unknown action"
    pixies_render(g, ev, replay=replay, viewer_id=user_id); return ev, None

# ============================================================ Shallow Sea
SHALLOWSEA_RULES = SH.RULES
# FB-0351: tutorial linked for the 🎥 How to play button.
SH_HOW_TO_PLAY_URL = "https://www.youtube.com/watch?v=hCP9PgfgWh0"
SH_RULEBOOK_URL = \
    "https://github.com/albertoxamin/boardgamebot/blob/main/assets/shallowsea/rulebook.pdf"

def shallowsea_get(state, chat_id):
    return state.setdefault("shallowsea", {}).get(str(chat_id))

def shallowsea_actor_idx(g, uid):
    cur = SH.current_player(g)
    if cur is None:
        return None
    idx = g["players"].index(cur)
    return idx if cur["user_id"] == uid or _is_npc(cur) else None

def shallowsea_mode_label(g):
    return ("🎮 Game mode: Normal (full game + Ecosystem Cards)"
            if g.get("mode") == "normal" else
            "🎮 Game mode: Family (no Ecosystem, Tile VP only)")

def shallowsea_setup_label(g):
    return ("🗺️ Setup: Random (10 random Sealife + Ecosystem)"
            if g.get("setup") == "random" else
            "🗺️ Setup: First Game (recommended Sealife set)")

def shallowsea_keyboard(g):
    chat_id = g["chat_id"]
    ct = g.get("chat_type") or ("supergroup" if int(chat_id) < 0 else "private")
    wk = web_keyboard(ct, chat_id, game="shallowsea") or []
    rulebook = [[{"text": "📖 Rulebook", "url": SH_RULEBOOK_URL}]]
    if g["phase"] == "lobby":
        kb = [[{"text": "🙋 Join Shallow Sea",
                "callback_data": f"sh:join:{chat_id}"}]]
        if can_add_npc("shallowsea", g) \
                and len(g["players"]) < SH.max_players(g):
            kb.append([{"text": "🤖 Add NPC",
                        "callback_data": f"sh:npc:{chat_id}"}])
        if can_remove_player(g):
            kb.extend(remove_player_rows("sh", g))
        kb.append([{"text": shallowsea_mode_label(g),
                    "callback_data": f"sh:toggle_mode:{chat_id}"}])
        kb.append([{"text": shallowsea_setup_label(g),
                    "callback_data": f"sh:toggle_setup:{chat_id}"}])
        kb.append([{"text": "▶️ Start game",
                    "callback_data": f"sh:start:{chat_id}"}])
        kb.append([{"text": "🎥 How to play",
                    "url": SH_HOW_TO_PLAY_URL}])
        return kb + rulebook + wk
    if g["phase"] == "game_end":
        return [[{"text": "🔄 Rematch!",
                  "callback_data": f"sh:rematch:{chat_id}"}]] \
            + rulebook + wk
    opts = [o for o in SH.pending_options(g)
            if o.get("enabled", True)]
    # Telegram fallback: completions / fish / end first so the
    # 24-button cap never hides the action that unblocks the turn.
    opts.sort(key=lambda o: 0 if o["id"].startswith(
        ("complete_", "fish_", "end", "pick_", "draft_")) else 1)
    kb = [[{"text": o["label"][:56],
            "callback_data": f"sh:act:{chat_id}:{o['id']}"}]
          for o in opts[:24]]
    return kb + rulebook + wk

def shallowsea_render(g, events=None, replay=None, viewer_id=None):
    ev = events if events is not None else []
    if replay is None:
        SH.autoplay_npcs(g)
    else:
        SH.autoplay_npcs(g, on_step=_replay_snapshotter(
            replay, _shallowsea_board_json, viewer_id))
    lines = [html.escape(e) for e in ev[-8:] if e]
    lines += _turn_ping_lines(g, SH.current_player(g))
    text = "\n".join(lines + [SH.render_text(g)])
    _send_game_board(g, "shallowsea", text, shallowsea_keyboard(g))

def shallowsea_board_json(g, viewer_id=None):
    cur0 = SH.current_player(g)
    if cur0 is not None and _is_npc(cur0):
        shallowsea_render(g, [])
    return _shallowsea_board_json(g, viewer_id)


def shallowsea_mygames(state, uid):
    # FB-0352: one broken saved game must not break mygames (and
    # blank the Mini App) for every other Shallow Sea game.
    games = []
    for g in state.get("shallowsea", {}).values():
        try:
            if any(p["user_id"] == uid for p in g["players"]):
                games.append(shallowsea_board_json(g, uid))
        except Exception:
            continue
    return games


def _shallowsea_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    cur = SH.current_player(g)
    actor = g["players"].index(cur) if cur is not None else None
    npc_turn = cur is not None and _is_npc(cur)
    view = me if me is not None else 10**9  # spectator: no seat (never -1 = last player)
    if g["players"]:
        board = SH.state_for_player(g, view)
    else:
        board = {"phase": g.get("phase"), "players": []}
    can_act = (board.get("phase") in ("draft", "play")
               and (me == actor or npc_turn))
    board.update({"chat_id": g.get("chat_id"), "actor": actor,
                  "can_act": can_act, "is_player": me is not None,
                  "me": me if me is not None else 0,
                  "rules": SH.RULES,
                  "log": board.get("events", [])})
    return board

def handle_shallowsea(state, msg, cmd, text, uid, name):
    chat_id = msg["chat"]["id"]
    games = state.setdefault("shallowsea", {})
    g = games.get(str(chat_id))
    parts = text.split()
    if cmd == "/shallowsea_rules":
        send(chat_id, SH.RULES); return True
    if cmd == "/shallowsea":
        if not g:
            g = SH.new_game(chat_id, uid, name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            games[str(chat_id)] = g
            shallowsea_render(g, [f"🐠 Shallow Sea game created by {name}!"])
        else:
            g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
            shallowsea_render(g)
        return True
    if not g:
        send(chat_id, "No Shallow Sea game here yet - send /shallowsea to create one.")
        return True
    g["chat_type"] = g.get("chat_type") or msg.get("chat", {}).get("type", "private")
    if cmd == "/shallowsea_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= SH.max_players(g):
            send(chat_id, "⛔ Shallow Sea is 1-4 players (full).")
        else:
            g["players"].append(SH.new_player(uid, name))
            send(chat_id, f"🙋 <b>{name}</b> joined Shallow Sea.")
            shallowsea_render(g)
        return True
    if cmd == "/shallowsea_join_npc":
        err = None if len(g["players"]) < SH.max_players(g) \
            else "⛔ Shallow Sea is 1-4 players (full)."
        err = err or add_npc("shallowsea", g)
        send(chat_id, err or "🤖 NPC joined - it plays by itself!")
        if not err:
            shallowsea_render(g)
        return True
    if cmd in ("/shallowsea_mode", "/shallowsea_setup"):
        err = SH.toggle_option(
            g, "mode" if cmd == "/shallowsea_mode" else "setup")
        send(chat_id, f"⛔ {err}" if err else
             f"{shallowsea_mode_label(g)}\n{shallowsea_setup_label(g)}")
        if not err:
            shallowsea_render(g)
        return True
    if cmd == "/shallowsea_start":
        if g["phase"] != "lobby":
            send(chat_id, "Already started.")
        else:
            err = SH.start_game(g)
            send(chat_id, f"⛔ {err}" if err else "🐠 Shallow Sea started!")
            if not err:
                shallowsea_render(g)
        return True
    if cmd == "/shallowsea_rematch":
        ev, err = rematch_game(state, "shallowsea", chat_id, uid)
        send(chat_id, f"⛔ {err}" if err else "🔄 Rematch!")
        return True
    if cmd == "/shallowsea_cancel":
        if uid != g.get("created_by"):
            send(chat_id, creator_cancel_message(g))
        else:
            games.pop(str(chat_id), None)
            send(chat_id, "🗑 Shallow Sea game cancelled.")
        return True
    if cmd == "/shallowsea_act":
        actor = shallowsea_actor_idx(g, uid)
        if actor is None:
            send(chat_id, "⛔ Not your turn."); return True
        if len(parts) < 2:
            send(chat_id, "Usage: /shallowsea_act <action_id>"); return True
        err = SH.apply_action(g, actor, parts[1])
        if err:
            send(chat_id, f"⛔ {err}"); return True
        shallowsea_render(g); return True
    return False

def shallowsea_api_move(state, chat_id, user_id, body, replay=None):
    g = shallowsea_get(state, chat_id)
    if not g:
        return [], "no Shallow Sea game in that chat"
    action = body.get("action"); ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return ev, None
        if len(g["players"]) >= SH.max_players(g):
            return [], "Shallow Sea is 1-4 players (full)"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(SH.new_player(user_id, iu_name)); ev.append("joined")
    elif action in ("npc", "join_npc"):
        if g["phase"] != "lobby":
            return [], "already started"
        if len(g["players"]) >= SH.max_players(g):
            return [], "Shallow Sea is 1-4 players (full)"
        err = add_npc("shallowsea", g)
        if err:
            return [], err
        ev.append("npc joined")
    elif action in ("toggle_mode", "toggle_setup"):
        err = SH.toggle_option(
            g, "mode" if action == "toggle_mode" else "setup")
        if err:
            return [], err
        ev.append("lobby option toggled")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = SH.start_game(g)
        if err:
            return [], err
        ev.append("started")
    elif action in ("act", "move"):
        actor = shallowsea_actor_idx(g, user_id)
        if actor is None:
            return [], "not your turn"
        choice = str(body.get("choice") or body.get("action_id") or "")
        err = SH.apply_action(g, actor, choice)
        if err:
            return [], err
    elif action == "rematch":
        return rematch_game(state, "shallowsea", chat_id, user_id)
    else:
        return [], "unknown action"
    shallowsea_render(g, ev, replay=replay, viewer_id=user_id); return ev, None


RENDERERS = {"games": render, "regicide": rg_render, "odin": odin_render,
             "leaves": leaves_render, "lsd": lsd_render, "spots": spots_render, "yahtzee": yahtzee_render,
             "fliptoons": fliptoons_render, "tornado": tornado_render,
              "castlecombo": castlecombo_render, "artichokes": artichokes_render,
               "fellowship": fotr_render, "azul": azul_render,
                "toybattle": toybattle_render,
                "tokaidoduo": tokaidoduo_render,
                 "altay": altay_render, "blackflag": blackflag_render,
                  "rumblenation": rumblenation_render,
                   "fadenfroh": fadenfroh_render,
                   "popcorn": popcorn_render, "fugu": fugu_render,
                   "lodge": lodge_render, "cafebaras": cafebaras_render,
                   "harvest": harvest_render,
                   "rivervalleyglassworks": rvg_render,
                   "knarr": knarr_render,
                   "agentavenue": agentavenue_render,
                   "solstis": solstis_render,
                   "coffeerush": coffeerush_render,
                   "pointsalad": pointsalad_render,
                   "forestshuffle": forestshuffle_render,
                   "potionexplosion": potionexplosion_render,
                   "thecrew": thecrew_render,
                   "biomos": biomos_render,
                   "carnuta": carnuta_render,
                   "wanderingtowers": wanderingtowers_render,
                   "resarcana": resarcana_render,
                   "seasaltpaper": seasaltpaper_render,
                   "reforest": reforest_render,
                   "harmonies": harmonies_render,
                   "parks": parks_render,
                   "citadelsduel": citadelsduel_render,
                   "finca": finca_render,
                   "loveletter": loveletter_render,
                   "sevenwondersduel": sevenwondersduel_render,
                   "pixies": pixies_render,
                   "shallowsea": shallowsea_render}

RULES_BY_KEY = {"games": RULES + "\n\n" + REVENGE_RULES, "regicide": REGICIDE_RULES, "odin": ODIN_RULES,
                "leaves": LEAVES_MODULE.rules(), "lsd": LSD_RULES, "spots": SPOTS_RULES,
                "yahtzee": YAHTZEE_RULES, "fliptoons": FLIPTOONS_RULES,
                "tornado": TORNADO_RULES, "castlecombo": CASTLECOMBO_RULES,
                "artichokes": ARTICHOKES_RULES, "fellowship": FTR_RULES,
                 "azul": AZUL_RULES, "toybattle": TOYBATTLE_RULES,
                  "tokaidoduo": TOKAIDODUO_RULES,
                  "altay": ALTAY_RULES, "blackflag": BLACKFLAG_RULES,
                   "rumblenation": RUMBLENATION_RULES,
                    "fadenfroh": FADENFROH_RULES,
                    "popcorn": POPCORN_RULES, "fugu": FUGU_RULES, "harvest": HARVEST_RULES,
                    "lodge": LG.RULES, "cafebaras": CB.RULES,
                    "rivervalleyglassworks": RVG_RULES,
                    "knarr": KNARR_RULES,
                    "agentavenue": AGENTAVENUE_RULES,
                    "solstis": SOLSTIS_RULES,
                    "coffeerush": COFFEERUSH_RULES,
                    "pointsalad": POINTSALAD_RULES,
                    "forestshuffle": FORESTSHUFFLE_RULES,
                    "potionexplosion": POTIONEXPLOSION_RULES,
                    "thecrew": THECREW_RULES,
                    "biomos": BIOMOS_RULES,
                    "carnuta": CARNUTA_RULES,
                    "wanderingtowers": WANDERINGTOWERS_RULES,
                    "resarcana": RESARCANA_RULES,
                    "seasaltpaper": SEASALTPAPER_RULES,
                    "reforest": REFOREST_RULES,
                    "harmonies": HARMONIES_RULES,
                    "parks": PARKS_RULES,
                    "citadelsduel": CITADELSDUEL_RULES,
                    "finca": FINCA_RULES,
                    "loveletter": LOVELETTER_RULES,
                    "sevenwondersduel": SEVENWONDERSDUEL_RULES,
                    "pixies": PIXIES_RULES,
                    "shallowsea": SHALLOWSEA_RULES}


def guide_payload(key):
    """Mini App guide for one game, reusing the canonical Telegram rules."""
    spec = GR.GAMES_BY_KEY.get(key)
    guide = RULES_BY_KEY.get(key)
    if not spec or not guide:
        return None
    return {"ok": True, "key": key, "name": spec.name, "guide": guide}

PLAYER_MAKERS = {
    "games": lambda u, n: G.new_player(u, n),
    "regicide": lambda u, n: {"user_id": u, "name": n, "hand": []},
    "odin": lambda u, n: {"user_id": u, "name": n, "hand": [], "score": O.START_SCORE},
    "leaves": LEAVES_MODULE.new_player,
    "lsd": lambda u, n: {"user_id": u, "name": n, "souls": 5, "candle": None,
                         "in_play": [], "demons": [], "demon_hand": []},
    "spots": lambda u, n: {"user_id": u, "name": n, "dogs": [], "scored": [],
                           "yard": [], "treats": 1},
    "yahtzee": lambda u, n: Y.new_player(u, n),
    "fliptoons": lambda u, n: _ft_player(u, n),
    "castlecombo": lambda u, n: CC.new_player(u, n),
    "tornado": lambda u, n: TS.new_player(u, n),
    "artichokes": lambda u, n: AT.new_player(u, n),
    "fellowship": lambda u, n: FTR.new_player(u, n),
    "azul": lambda u, n: AZ.new_player(u, n),
    "toybattle": lambda u, n: TB.new_player(u, n),
    "tokaidoduo": lambda u, n: TD.new_player(u, n),
    "altay": lambda u, n: AL.new_player(u, n),
    "blackflag": lambda u, n: BF.new_player(u, n),
    "rumblenation": lambda u, n: RN.new_player(u, n),
    "fadenfroh": lambda u, n: FD.new_player(u, n),
    "popcorn": lambda u, n: PC.new_player(u, n),
    "fugu": lambda u, n: FG.new_player(u, n),
    "lodge": lambda u, n: LG.new_player(u, n),
    "cafebaras": lambda u, n: CB.new_player(u, n),
    "harvest": lambda u, n: HV.new_player(u, n),
    "rivervalleyglassworks": lambda u, n: RV.new_player(u, n),
    "knarr": lambda u, n: KN.new_player(u, n),
    "agentavenue": lambda u, n: AA.new_player(u, n),
    "solstis": lambda u, n: SO.new_player(u, n),
    "coffeerush": lambda u, n: CR.new_player(u, n),
    "pointsalad": lambda u, n: PS.new_player(u, n),
    "forestshuffle": lambda u, n: FS.new_player(u, n),
    "potionexplosion": lambda u, n: PE.new_player(u, n),
    "thecrew": lambda u, n: TC.new_player(u, n),
    "biomos": lambda u, n: BI.new_player(u, n),
    "carnuta": lambda u, n: CA.new_player(u, n),
    "wanderingtowers": lambda u, n: WT.new_player(u, n),
    "resarcana": lambda u, n: RA.new_player(u, n),
    "seasaltpaper": lambda u, n: SS.new_player(u, n),
    "reforest": lambda u, n: RF.new_player(u, n),
    "harmonies": lambda u, n: HM.new_player(u, n),
    "parks": lambda u, n: PK.new_player(u, n),
    "citadelsduel": lambda u, n: CD.new_player(u, n),
    "finca": lambda u, n: FI.new_player(u, n),
    "loveletter": lambda u, n: LL.new_player(u, n),
    "sevenwondersduel": lambda u, n: SW.new_player(u, n),
    "pixies": lambda u, n: PX.new_player(u, n),
    "shallowsea": lambda u, n: SH.new_player(u, n),
}

GAME_MAKERS = {"games": G.new_game, "regicide": R.new_game, "odin": O.new_game,
               "leaves": LEAVES_MODULE.new_game, "lsd": D.new_game, "spots": SP.new_game,
               "yahtzee": Y.new_game, "fliptoons": FT.new_game, "tornado": TS.new_game,
               "castlecombo": CC.new_game, "artichokes": AT.new_game,
                "fellowship": FTR.new_game, "azul": AZ.new_game,
                "toybattle": TB.new_game,
                "tokaidoduo": TD.new_game,
                 "altay": AL.new_game, "blackflag": BF.new_game,
                  "rumblenation": RN.new_game,
                   "fadenfroh": FD.new_game,
                   "popcorn": PC.new_game, "fugu": FG.new_game,
                   "lodge": LG.new_game, "cafebaras": CB.new_game,
                   "harvest": HV.new_game,
                   "rivervalleyglassworks": RV.new_game,
                   "knarr": KN.new_game,
                   "agentavenue": AA.new_game,
                   "solstis": SO.new_game,
                   "coffeerush": CR.new_game,
                   "pointsalad": PS.new_game,
                 "forestshuffle": FS.new_game,
                 "potionexplosion": PE.new_game,
                 "thecrew": TC.new_game,
                 "biomos": BI.new_game,
                 "carnuta": CA.new_game,
                 "wanderingtowers": WT.new_game,
                 "resarcana": RA.new_game,
                 "seasaltpaper": SS.new_game,
                 "reforest": RF.new_game,
                 "harmonies": HM.new_game,
                 "parks": PK.new_game,
                 "citadelsduel": CD.new_game,
                 "finca": FI.new_game,
                 "loveletter": LL.new_game,
                 "sevenwondersduel": SW.new_game,
                 "pixies": PX.new_game,
                 "shallowsea": SH.new_game}


def rematch_game(state, key, chat_id, uid, game=None, render=True):
    """Reset a finished game to the lobby with the same players.
    Anyone in the chat may trigger it (FB-0190) — the lobby keeps the
    same players, and the triggerer can Join from the lobby if they
    want in; anyone may then tap Start.

    game/render (FB-0358): TV rooms hold their Flip 7 game outside
    state["games"] and must never send Telegram messages, so they
    pass their game dict directly with render=False."""
    g = game if game is not None else state.get(key, {}).get(str(chat_id))
    if not g:
        return [], "no game in that chat"
    if g["phase"] not in REMATCH_END_PHASES[key]:
        return [], "game is not over yet"
    keep = [(p["user_id"], p["name"], _is_npc(p)) for p in g["players"]]
    # The Crew 2p: JARVIS is an engine seat, not a player (FB-0310).
    keep = [k for k in keep if k[0] != TC.JARVIS_ID]
    creator = next((k for k in keep if not k[2]), keep[0])
    makers = PLAYER_MAKERS
    news = GAME_MAKERS
    chat_type = g.get("chat_type", "private")
    board_id = g.get("board_message_id")
    so_opts = {k: g.get(k) for k in ("firefly", "evil_spirit")} \
        if key == "solstis" else {}
    ra_opts = {"expansions": dict(g.get("expansions", {}))} \
        if key == "resarcana" else {}
    ss_opts = {"expansions": dict(g.get("expansions", {}))} \
        if key == "seasaltpaper" else {}
    hm_opts = {k: g.get(k) for k in ("side", "pulse", "crescendo")} \
        if key == "harmonies" else {}
    pk_opts = dict(g.get("options", {})) if key == "parks" else {}
    px_opts = {k: g.get(k) for k in ("flower_power", "little_giants")} \
        if key == "pixies" else {}
    sh_opts = {k: g.get(k) for k in ("mode", "setup")} \
        if key == "shallowsea" else {}
    sw_opts = {"options": dict(g.get("options", {}))} \
        if key == "sevenwondersduel" else {}
    f7_mode = g.get("mode", "classic") if key == "games" else None
    g.clear()
    g.update(news[key](chat_id, creator[0], creator[1]))
    g.update(so_opts)
    g.update(ra_opts)
    g.update(ss_opts)
    g.update(hm_opts)
    g.update(px_opts)
    g.update(sh_opts)
    g.update(sw_opts)
    if pk_opts:
        g["options"].update(pk_opts)
    if f7_mode == "revenge":
        G.set_mode(g, "revenge")
    g["chat_type"] = chat_type
    g["board_message_id"] = board_id
    g["players"] = []
    for u, n, npc_ in keep:
        pm = makers[key](u, n)
        pm["npc"] = npc_
        g["players"].append(pm)
    ev = [f"🔄 Rematch! {len(keep)} player(s) - anyone taps Start."]
    if render:
        RENDERERS[key](g, ev)
    return ev, None


# ---------- /turn reminder ----------
# Pure board snapshots (no NPC unstick, no sends) whose "actor" field
# is the index of the player who must act now.  The older games below
# predate the actor field; turn_actor_idx derives theirs from state.
TURN_BOARD_FNS = {
    "fliptoons": _fliptoons_board_json,
    "castlecombo": _castlecombo_board_json,
    "artichokes": _artichokes_board_json,
    "azul": _azul_board_json,
    "toybattle": _toybattle_board_json,
    "tokaidoduo": _tokaidoduo_board_json,
    "altay": _altay_board_json,
    "blackflag": _blackflag_board_json,
    "rumblenation": _rumblenation_board_json,
    "fadenfroh": _fadenfroh_board_json,
    "popcorn": _popcorn_board_json,
    "fugu": _fugu_board_json,
    "lodge": _lodge_board_json,
    "cafebaras": _cafebaras_board_json,
    "harvest": _harvest_board_json,
    "knarr": _knarr_board_json,
    "agentavenue": _agentavenue_board_json,
    "solstis": _solstis_board_json,
    "coffeerush": _coffeerush_board_json,
    "pointsalad": _pointsalad_board_json,
    "forestshuffle": _forestshuffle_board_json,
    "thecrew": _thecrew_board_json,
    "potionexplosion": _potionexplosion_board_json,
    "biomos": _biomos_board_json,
    "carnuta": _carnuta_board_json,
    "wanderingtowers": _wanderingtowers_board_json,
    "resarcana": _resarcana_board_json,
    "seasaltpaper": _seasaltpaper_board_json,
    "reforest": _reforest_board_json,
    "harmonies": _harmonies_board_json,
    "parks": _parks_board_json,
    "citadelsduel": _citadelsduel_board_json,
    "finca": _finca_board_json,
    "loveletter": _loveletter_board_json,
    "sevenwondersduel": _sevenwondersduel_board_json,
    "pixies": _pixies_board_json,
    "shallowsea": _shallowsea_board_json,
}


def turn_actor_idx(key, g):
    """Index of the player who must act now in an in-progress game,
    or None (lobby, finished, or an auto-resolving phase).  Every
    registry key must be covered here or in TURN_BOARD_FNS - the
    wiring test enforces it so a new game can't silently lack /turn.
    """
    if not g or not g.get("players"):
        return None
    phase = g.get("phase")
    if phase == "lobby" or phase in REMATCH_END_PHASES.get(key, ()):
        return None
    idx = None
    if key == "games":  # Flip 7: action chooser, else current player
        if g.get("pending_action"):
            uid = g["pending_action"].get("chooser_id")
            idx = next((i for i, p in enumerate(g["players"])
                        if p["user_id"] == uid), None)
        elif phase == "playing":
            idx = g.get("current_index")
    elif key == "regicide":
        idx = (g.get("jester_player") if phase == "jester_next"
               else g.get("current_index"))
    elif key == "odin":
        idx = (g.get("pickup_player") if phase == "pickup"
               else g.get("current_index"))
    elif key in ("leaves", "yahtzee"):
        idx = g.get("current_index")
    elif key == "lsd":
        idx = D.actor_index(g)
    elif key == "spots":
        pend = g.get("pending") or {}
        idx = pend.get("player", g.get("current_index"))
    elif key == "tornado":
        if phase == "picking" and g.get("picking_order"):
            idx = g["picking_order"][g["picking_index"]]
        elif g.get("turn_order"):
            idx = g["turn_order"][g["current_index"]]
    elif key == "fellowship":
        cur = FTR.current_player(g)
        idx = cur if isinstance(cur, int) else None
    elif key == "rivervalleyglassworks":
        cur = RV.current_player(g)
        idx = g["players"].index(cur) if cur is not None else None
    elif key in TURN_BOARD_FNS:
        idx = TURN_BOARD_FNS[key](g).get("actor")
    if isinstance(idx, int) and 0 <= idx < len(g["players"]):
        return idx
    return None


def turn_waiting(state, chat_id):
    """(waiting, lobbies) for one chat: waiting is [(spec, game,
    player)] for in-progress games whose actor is human (NPC turns
    are skipped - they play by themselves); lobbies is the
    open_lobbies rows for games still waiting to start."""
    waiting = []
    for spec in GR.GAME_SPECS:
        g = state.get(spec.key, {}).get(str(chat_id))
        if not g or g.get("phase") == "lobby":
            continue
        idx = turn_actor_idx(spec.key, g)
        if idx is None:
            continue
        player = g["players"][idx]
        if not _is_npc(player):
            waiting.append((spec, g, player))
    return waiting, open_lobbies(state, chat_id)


def turn_message(state, chat_id):
    """Group /turn: ping whoever must play in each in-progress game
    here; open lobbies are listed (not pinged) with their join and
    start commands."""
    waiting, lobbies = turn_waiting(state, chat_id)
    lines = []
    if waiting:
        lines.append("👉 <b>Waiting on:</b>")
        for spec, g, player in waiting:
            lines.append(f"• {spec.name} — "
                         f"{player_mention(g, player['user_id'])}, your turn!")
    else:
        lines.append("✅ Nobody is waiting on a turn here.")
    if lobbies:
        lines.append("🟢 <b>Open lobbies:</b>")
        for lobby in lobbies:
            spec = GR.GAMES_BY_KEY[lobby["key"]]
            lines.append(f"• {lobby['name']} — {lobby['players']} in · "
                         f"{lobby['join']} · anyone: {spec.command}_start")
    return "\n".join(lines)


def turn_private_message(state, uid):
    """Private /turn: the sender's pending turns across every chat
    the bot knows (chat titles aren't stored, so games only)."""
    lines = []
    for spec in GR.GAME_SPECS:
        for g in state.get(spec.key, {}).values():
            if not g or g.get("phase") == "lobby":
                continue
            idx = turn_actor_idx(spec.key, g)
            if idx is not None and g["players"][idx]["user_id"] == uid:
                lines.append(f"• {spec.name} — your turn!")
    if not lines:
        return ("✅ No games are waiting on you. "
                "In a group, /turn pings whoever has to play.")
    return "👉 <b>Games waiting on you:</b>\n" + "\n".join(lines)


# ---------- Handlers ----------
def get_game(state, chat_id):
    return state["games"].get(str(chat_id))


def handle_command(state, msg):
    # Mini App (web_app) result: HTML game calls Telegram.WebApp.sendData on win.
    if msg.get("web_app_data"):
        try:
            d = json.loads(msg["web_app_data"].get("data", "{}"))
            send(msg["chat"]["id"],
                 f"🎮 HTML game finished: <b>{html.escape(str(d.get('winner', '?')))}</b> "
                 f"won with {html.escape(str(d.get('score', '?')))} pts in round {html.escape(str(d.get('round', '?')))}!")
        except Exception:
            pass
        return
    chat_id = msg["chat"]["id"]
    user = msg.get("from", {})
    uid, name = user.get("id"), html.escape(user.get("first_name") or "Player")
    text = (msg.get("text") or "").strip()
    # Ignore regular chat messages (and commands addressed to other bots):
    # as a group admin the bot sees all messages, but must stay silent on chat.
    if not text.startswith("/"):
        return
    raw_cmd = text.split()[0]
    if "@" in raw_cmd and raw_cmd.split("@", 1)[1].lower() != "flip7groupbot":
        return
    cmd = raw_cmd.split("@")[0].lower().replace("-", "_")  # Telegram links only [a-z0-9_]
    g = get_game(state, chat_id)
    if g:
        g["chat_type"] = msg.get("chat", {}).get("type", g.get("chat_type", "private"))

    if cmd == "/games":
        chat_type = msg.get("chat", {}).get("type", "private")
        kb = games_spectate_keyboard(state, chat_id, chat_type)
        rich = send_rich(chat_id, games_rich_message(state, chat_id), kb)
        if not rich.get("ok"):
            send(chat_id, games_text_message(state, chat_id), kb)
        return
    if cmd == "/turn":
        # Reminder ping: whoever must act in each in-progress game in
        # this chat (open lobbies listed, not pinged).  In private,
        # list the sender's own pending turns across chats instead.
        if msg.get("chat", {}).get("type", "private") == "private":
            send(chat_id, turn_private_message(state, uid))
        else:
            send(chat_id, turn_message(state, chat_id))
        return
    if cmd == "/cancel" and msg.get("reply_to_message"):
        # Reply-targeted cancel: cancels the one game whose board message
        # was replied to (searches every game type in this chat).
        _mid = msg["reply_to_message"].get("message_id")
        for _key in GR.GAME_KEYS:
            _gg = state.get(_key, {}).get(str(chat_id))
            if _gg is not None and _gg.get("board_message_id") == _mid:
                del state[_key][str(chat_id)]
                save_state(state)
                send(chat_id, f"🗑 Game cancelled ({_key}).")
                return
        # No matching board message: fall through to the normal /cancel.
    if cmd.startswith("/regicide"):
        handle_regicide(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/odin"):
        handle_odin(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/leaves"):
        handle_leaves(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/lsd"):
        handle_lsd(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/spots"):
        handle_spots(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/yahtzee"):
        handle_yahtzee(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/fliptoons"):
        handle_fliptoons(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/castlecombo"):
        handle_castlecombo(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/tornado"):
        handle_tornado(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/artichokes"):
        handle_artichokes(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/fotr") or cmd.startswith("/fellowship"):
        handle_fellowship(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/azul"):
        handle_azul(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/toybattle"):
        handle_toybattle(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/tokaidoduo"):
        handle_tokaidoduo(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/altay"):
        handle_altay(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/blackflag"):
        handle_blackflag(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/rumblenation"):
        handle_rumblenation(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/fadenfroh"):
        handle_fadenfroh(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/popcorn"):
        handle_popcorn(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/fugu"):
        handle_fugu(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/harvest"):
        handle_harvest(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/rvg"):
        if handle_rvg(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/knarr"):
        if handle_knarr(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/agentavenue"):
        if handle_agentavenue(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/solstis"):
        if handle_solstis(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/coffeerush"):
        if handle_coffeerush(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/pointsalad"):
        if handle_pointsalad(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/forestshuffle"):
        if handle_forestshuffle(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/potionexplosion"):
        if handle_potionexplosion(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/thecrew"):
        if handle_thecrew(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/biomos"):
            if handle_biomos(state, msg, cmd, text, uid, name):
                return
            return
    if cmd.startswith("/carnuta"):
        if handle_carnuta(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/wanderingtowers"):
        if handle_wanderingtowers(state, msg, cmd, text, uid, name):
            return
    if cmd.startswith("/resarcana"):
        if handle_resarcana(state, msg, cmd, text, uid, name):
            return
    if cmd.startswith("/seasaltpaper"):
        if handle_seasaltpaper(state, msg, cmd, text, uid, name):
            return
    if cmd.startswith("/reforest"):
        if handle_reforest(state, msg, cmd, text, uid, name):
            return
    if cmd.startswith("/harmonies"):
        if handle_harmonies(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/parks"):
        if handle_parks(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/citadelsduel"):
        if handle_citadelsduel(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/finca"):
        if handle_finca(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/loveletter"):
        if handle_loveletter(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/sevenwondersduel"):
        if handle_sevenwondersduel(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/pixies"):
        if handle_pixies(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/shallowsea"):
        if handle_shallowsea(state, msg, cmd, text, uid, name):
            return
        return
    if cmd.startswith("/lodge"):
        handle_lodge(state, msg, cmd, text, uid, name)
        return
    if cmd.startswith("/cafebaras"):
        handle_cafebaras(state, msg, cmd, text, uid, name)
        return
    if cmd in ("/start", "/help", "/commands"):
        send(chat_id, HELP)
        return
    if cmd == "/myid":
        send(chat_id, f"Your Telegram user_id is <code>{uid}</code> (for debugging; the HTML Mini App logs you in automatically).")
        return
    if cmd == "/rules":
        # Context-aware rules: a reply to a board message shows that game's
        # rules; otherwise show the rules of every game present in this chat
        # (Flip 7 rules as the default when there are none).
        _mid = (msg.get("reply_to_message") or {}).get("message_id") if msg.get("reply_to_message") else None
        _by_key = tuple(RULES_BY_KEY.items())
        if _mid:
            for _key, _rules in _by_key:
                _gg = state.get(_key, {}).get(str(chat_id))
                if _gg is not None and _gg.get("board_message_id") == _mid:
                    send(chat_id, _rules)
                    return
        _present = [_rules for _key, _rules in _by_key if state.get(_key, {}).get(str(chat_id))]
        send(chat_id, "\n\n".join(_present) if _present else RULES)
        return
    if cmd == "/flip7_rules":
        send(chat_id, REVENGE_RULES if g and G.is_revenge(g) else RULES)
        return
    if cmd in ("/flip7revenge", "/flip7_vengeance"):
        if not g:
            _name = user.get("first_name") or "Player"
            g = G.new_game(chat_id, uid, _name, mode="revenge")
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state["games"][str(chat_id)] = g
            render(g, [f"😈 Flip 7 Revenge game created by {_name}!"])
        elif g["phase"] == "game_end":
            ev, err = rematch_game(state, "games", chat_id, uid)
            if err:
                render(g)
            elif not G.is_revenge(g):
                G.set_mode(g, "revenge")
                render(g, ["😈 Revenge mode on for the rematch!"])
        elif g["phase"] == "lobby":
            if not G.is_revenge(g):
                G.set_mode(g, "revenge")
            render(g, ["😈 Revenge mode on - With a Vengeance!"])
        else:
            render(g)
        return
    if cmd == "/flip7":
        if not g:
            _name = user.get("first_name") or "Player"
            g = G.new_game(chat_id, uid, _name)
            g["chat_type"] = msg.get("chat", {}).get("type", "private")
            state["games"][str(chat_id)] = g
            render(g, [f"🎴 Flip 7 game created by {_name}!"])
        elif g["phase"] == "game_end":
            # FB-0225: /flip7 on a finished game must start a fresh lobby
            # (same as the 🔄 New game button) instead of silently
            # re-rendering the old board in place, which looks like the
            # command did nothing.
            ev, err = rematch_game(state, "games", chat_id, uid)
            if err:
                render(g)
        else:
            render(g)
        return
    if not g:
        if cmd in ("/flip7_join", "/flip7_start", "/flip7_cancel", "/flip7_revenge", "/flip7_classic", "/join_npc", "/npc_join", "/cancel"):
            # Recognised Flip 7 command, used when no game exists: point at /flip7.
            send(chat_id, "No Flip 7 game here yet - send /flip7 to create one, or open the Mini App via /games. /rules for how to play.")
        # Unknown command (e.g. meant for another bot in a shared group):
        # stay silent instead of spamming the chat.
        return
    if cmd == "/flip7_join":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Game already started.")
        elif any(p["user_id"] == uid for p in g["players"]):
            send(chat_id, "You're already in!")
        elif len(g["players"]) >= 6:
            send(chat_id, "⛔ Game is full.")
        else:
            g["players"].append(G.new_player(uid, user.get("first_name") or "Player"))
            send(chat_id, f"🙋 <b>{name}</b> joined Flip 7 ({len(g['players'])} players).")
            render(g)
        return
    if cmd in ("/flip7_revenge", "/flip7_classic"):
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Mode can only change in the lobby.")
        else:
            mode = "revenge" if cmd == "/flip7_revenge" else "classic"
            if g.get("mode", "classic") != mode:
                G.set_mode(g, mode)
            render(g, ["😈 Revenge mode on - With a Vengeance!"
                       if mode == "revenge" else "🎴 Classic Flip 7 mode."])
        return
    if cmd == "/flip7_start":
        if g["phase"] != "lobby":
            send(chat_id, "⛔ Already started.")
        elif len(g["players"]) < 2:
            send(chat_id, "⛔ Need at least 2 players.")
        else:
            _ev = [f"🎮 {'Flip 7 Revenge' if G.is_revenge(g) else 'Flip 7'} started with {len(g['players'])} players! First to {G.WIN_SCORE}."]
            _order = [(g["dealer_index"] + k) % len(g["players"])
                      for k in range(len(g["players"]))]
            g["deal_queue"] = list(_order)
            g["phase"] = "dealing"
            advance(g, _ev)
            render(g, _ev)
        return
    if cmd == "/flip7_cancel":
        # FB-0178: Flip 7 had no dedicated cancel command (only the generic
        # reply-to-a-board /cancel); every other game has /<game>_cancel.
        if uid != g["created_by"]:
            send(chat_id, creator_cancel_message(g))
        else:
            del state["games"][str(chat_id)]
            save_state(state)
            send(chat_id, "🗑 Flip 7 game cancelled.")
        return
    if cmd in ("/join_npc", "/npc_join"):
        err = add_npc("games", g)
        if err:
            send(chat_id, err)
        else:
            send(chat_id, "🤖 NPC joined - it plays by itself!")
            render(g)
        return
    if cmd == "/cancel":
        # /cancel without a board reply: hint at the reply form.
        send(chat_id, "Commands: /games /rules /cancel (reply to a board) - or use the in-game buttons.")
        return
    # Unknown command (e.g. meant for another bot in a shared group):
    # stay silent instead of spamming the chat.
    return


def handle_callback(state, cb):
    # Telegram HTML5 Game "Play" button: callback has game_short_name, no data.
    # Answer with the game's URL so Telegram opens it (Bot API answerCallbackQuery url).
    if cb.get("game_short_name"):
        if GAME_URL:
            api("answerCallbackQuery", callback_query_id=cb["id"], url=GAME_URL)
        else:
            answer_cb(cb["id"], "HTML game URL not configured (FLIP7_GAME_URL).")
        return
    data = cb.get("data", "")
    uid = cb.get("from", {}).get("id")
    chat_id = cb.get("message", {}).get("chat", {}).get("id")
    if data.endswith(":npc"):
        key = GR.CALLBACK_CODES.get(data.split(":")[0])
        g = state.get(key, {}).get(str(chat_id)) if key else None
        if not g:
            return answer_cb(cb["id"], "No game here.")
        err = add_npc(key, g)
        if err:
            return answer_cb(cb["id"], err)
        answer_cb(cb["id"], "🤖 NPC joined")
        RENDERERS[key](g, ["🤖 NPC joined - it plays by itself!"])
        return
    if data.startswith("az:"):
        az = azul_get(state, chat_id)
        if not az:
            return answer_cb(cb["id"], "No Azul game here.")
        parts = data.split(":")
        if handle_remove_player(cb, az, "az", azul_render):
            return
        mine = next((i for i, p in enumerate(az["players"]) if p["user_id"] == uid), None)
        ev = []
        if parts == ["az", "join"]:
            if az["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if mine is not None:
                return answer_cb(cb["id"], "Already in!")
            if len(az["players"]) >= AZ.MAX_PLAYERS:
                return answer_cb(cb["id"], "Game is full.")
            az["players"].append(AZ.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            azul_render(az, [f"🙋 {cb['from'].get('first_name')} joined Azul."])
        elif parts == ["az", "start"]:
            if az["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = AZ.start_game(az, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                azul_render(az, ev)
        elif parts == ["az", "rematch"]:
            ev, err = rematch_game(state, "azul", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        else:
            idx = azul_actor_idx(az, uid)
            if idx is None:
                return answer_cb(cb["id"], "Not your turn.")
            if len(parts) == 5 and parts[1] == "t":
                source = "factory" if parts[2] == "f" else "center"
                try:
                    index = int(parts[3])
                except ValueError:
                    return answer_cb(cb["id"], "Bad factory.")
                err = AZ.take_tiles(az, idx, source, index, parts[4], ev)
            elif len(parts) == 3 and parts[1] == "r":
                try:
                    row = int(parts[2])
                except ValueError:
                    return answer_cb(cb["id"], "Bad line.")
                err = AZ.place_tiles(az, idx, row, ev)
            else:
                return answer_cb(cb["id"], "Unknown button.")
            answer_cb(cb["id"], err or "Done")
            if not err:
                azul_render(az, ev)
        return
    if data.startswith("al:"):
        g = altay_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Altay game here.")
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "al", altay_render):
                return
        ev = []
        mine = next((i for i, p in enumerate(g["players"]) if p["user_id"] == uid), None)
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            err = AL.join_game(g, uid, cb["from"].get("first_name") or "Player")
            answer_cb(cb["id"], err or "Joined!")
            if not err:
                altay_render(g, [f"🙋 {cb['from'].get('first_name')} joined Altay."])
            return
        if action == "npc":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            err = add_npc("altay", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                altay_render(g)
            return
        if action == "f":
            if g["phase"] != "lobby" or mine is None:
                return answer_cb(cb["id"], "Choose a faction in the lobby.")
            err = AL.set_faction(g, mine, parts[2] if len(parts) > 2 else "")
            answer_cb(cb["id"], err or "Faction chosen")
            if not err:
                altay_render(g)
            return
        if action == "sea":
            if g["phase"] != "lobby" or uid != g["players"][0]["user_id"]:
                return answer_cb(cb["id"], "Only the creator can change the lobby.")
            err = AL.set_seafarers(g, not AL.is_seafarers(g))
            answer_cb(cb["id"], err or ("Seafarers on" if AL.is_seafarers(g) else "Seafarers off"))
            if not err:
                altay_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = AL.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                altay_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "altay", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        actor = altay_actor_idx(g, uid)
        if actor is None:
            return answer_cb(cb["id"], "Not your turn.")
        if action in ("p", "b", "a", "d", "s"):
            if action == "p":
                try:
                    err = AL.play_card(g, actor, int(parts[2]), ev)
                except (IndexError, ValueError):
                    return answer_cb(cb["id"], "Bad card.")
            else:
                g["sel"] = {"p": "play", "b": "build", "a": "attack",
                            "d": "develop", "s": "buy"}[action]
                err = None
        elif action == "back":
            g["sel"] = None
            err = None
        else:
            try:
                if action == "rb":
                    err = AL.build_settlement(g, actor, int(parts[2]), ev)
                elif action == "ra":
                    err = AL.attack(g, actor, None, int(parts[2]), ev)
                elif action == "rd":
                    err = AL.develop(g, actor, parts[2], ev)
                elif action == "rs":
                    err = AL.buy_card(g, actor, parts[2], ev)
                elif action == "e":
                    err = AL.end_turn(g, actor, ev)
                else:
                    return answer_cb(cb["id"], "Unknown button.")
            except (IndexError, ValueError):
                return answer_cb(cb["id"], "Bad move.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            g["sel"] = None
            altay_render(g, ev)
        return
    if data.startswith("bf:"):
        g = blackflag_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Black Flag game here.")
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "bf", blackflag_render):
                return
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            err = BF.join_game(g, uid, cb["from"].get("first_name") or "Player")
            answer_cb(cb["id"], err or "Joined!")
            if not err:
                blackflag_render(g, [f"🙋 {cb['from'].get('first_name')} joined Black Flag."])
            return
        if action == "npc":
            err = add_npc("blackflag", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                blackflag_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = BF.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                blackflag_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "blackflag", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        actor = blackflag_actor_idx(g, uid)
        if actor is None:
            return answer_cb(cb["id"], "Not your turn.")
        if action == "p":
            try:
                card_index = int(parts[2])
            except (IndexError, ValueError):
                return answer_cb(cb["id"], "Bad card.")
            if card_index >= len(g["players"][actor]["hand"]):
                return answer_cb(cb["id"], "Bad card.")
            card = g["players"][actor]["hand"][card_index]
            if card in BLACKFLAG_TARGET_CARDS:
                g["sel"] = {"card": card_index}
                answer_cb(cb["id"], "Choose a target")
                blackflag_render(g)
                return
            err = BF.apply_action(g, actor, "play", {"index": card_index}, ev)
        elif action == "t":
            try:
                card_index, target = int(parts[2]), int(parts[3])
            except (IndexError, ValueError):
                return answer_cb(cb["id"], "Bad target.")
            err = BF.apply_action(g, actor, "play", {"index": card_index, "target": target}, ev)
        elif action == "s":
            choice = parts[2] if len(parts) > 2 else "deck"
            if choice.isdigit():
                choice = int(choice)
            err = BF.apply_action(g, actor, "ship", {"choice": choice}, ev)
        elif action == "d":
            try:
                err = BF.apply_action(g, actor, "defend", {"index": int(parts[2])}, ev)
            except (IndexError, ValueError):
                return answer_cb(cb["id"], "Bad card.")
        elif action == "pass":
            err = BF.apply_action(g, actor, "pass", {}, ev)
        elif action == "e":
            err = BF.apply_action(g, actor, "end", {}, ev)
        elif action == "a":
            err = BF.apply_action(g, actor, "ability", {}, ev)
        elif action == "back":
            g["sel"] = None
            err = None
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            g["sel"] = None
            blackflag_render(g, ev)
        return
    if data.startswith("rn:"):
        g = rumblenation_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Rumble Nation game here.")
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "rn", rumblenation_render):
                return
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Already joined.")
            if len(g["players"]) >= RN_LEN:
                return answer_cb(cb["id"], "Game is full.")
            g["players"].append(RN.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            rumblenation_render(g, [f"🙋 {html.escape(cb['from'].get('first_name') or 'Player')} joined."])
            return
        if action == "npc":
            err = add_npc("rumblenation", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                rumblenation_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = RN.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                rumblenation_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "rumblenation", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        actor = rumblenation_actor_idx(g, uid)
        if not rumblenation_may_act(g, uid):
            return answer_cb(cb["id"], "Not your turn.")
        if action == "back":
            g["sel_card"] = None
            rumblenation_render(g)
            return answer_cb(cb["id"], "Back")
        if action == "t":
            try:
                cid = int(parts[2])
            except (IndexError, ValueError):
                return answer_cb(cb["id"], "Bad card.")
            if cid not in g["tactics"] or cid in g["used"].values() or cid in g.get("used_cards", []):
                return answer_cb(cb["id"], "Bad card.")
            if not RN.tactic_options(g, actor, cid):
                return answer_cb(cb["id"], "No legal use for that card.")
            g["sel_card"] = cid
            rumblenation_render(g)
            return answer_cb(cb["id"], "Choose an option")
        if action == "o":
            err = RN.play_tactic(g, actor, parts[2] if len(parts) > 2 else "", ev)
        elif action == "roll":
            err = RN.roll(g, actor, ev)
        elif action == "reroll":
            err = RN.reroll(g, actor, ev)
        elif action == "d":
            try:
                err = RN.deploy(g, actor, int(parts[2]), int(parts[3]), ev)
            except (IndexError, ValueError):
                return answer_cb(cb["id"], "Bad deployment.")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            g["sel_card"] = None
            rumblenation_render(g, ev)
        return
    if data.startswith("ff:"):
        g = fadenfroh_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Fadenfroh game here.")
        parts = data.split(":", 2)
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "ff", fadenfroh_render):
                return
        value = parts[2] if len(parts) > 2 else ""
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Already joined.")
            if len(g["players"]) >= FF_LEN:
                return answer_cb(cb["id"], "Game is full.")
            g["players"].append(FD.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            fadenfroh_render(g, [f"🙋 {html.escape(cb['from'].get('first_name') or 'Player')} joined."])
            return
        if action == "npc":
            err = add_npc("fadenfroh", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                fadenfroh_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = FD.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                fadenfroh_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "fadenfroh", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        actor = fadenfroh_actor_idx(g, uid)
        if actor is None:
            return answer_cb(cb["id"], "Not your turn.")
        if action == "m":
            err = FD.take_material(g, actor, value, ev)
        elif action == "p":
            err = FD.pass_offer(g, actor, value, ev)
        elif action == "o":
            err = FD.apply_choice(g, actor, value, ev)
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            fadenfroh_render(g, ev)
        return
    if data.startswith("pc:"):
        g = popcorn_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Popcorn game here.")
        parts = data.split(":", 2)
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "pc", popcorn_render):
                return
        value = parts[2] if len(parts) > 2 else ""
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Already joined.")
            if len(g["players"]) >= PC_LEN:
                return answer_cb(cb["id"], "Game is full.")
            g["players"].append(PC.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            popcorn_render(g, [f"🙋 {html.escape(cb['from'].get('first_name') or 'Player')} joined."])
            return
        if action == "npc":
            err = add_npc("popcorn", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                popcorn_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = PC.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                popcorn_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "popcorn", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        actor = popcorn_actor_idx(g, uid)
        if actor is None:
            return answer_cb(cb["id"], "Not your turn.")
        move, params = PC.parse_code(action + (":" + value if value else ""))
        if not move:
            return answer_cb(cb["id"], "Unknown button.")
        err = PC.act(g, actor, move, params, ev)
        answer_cb(cb["id"], err or "Done")
        if not err:
            popcorn_render(g, ev)
        return
    if data.startswith("ldg:"):
        g = lodge_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Lodge game here.")
        parts = data.split(":", 2)
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "ldg", lodge_render):
                return
        value = parts[2] if len(parts) > 2 else ""
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Already joined.")
            if len(g["players"]) >= LDG_LEN:
                return answer_cb(cb["id"], "Game is full.")
            g["players"].append(LG.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            lodge_render(g, [f"🙋 {html.escape(cb['from'].get('first_name') or 'Player')} joined."])
            return
        if action == "npc":
            err = add_npc("lodge", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                lodge_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = LG.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                lodge_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "lodge", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        actor = lodge_actor_idx(g, uid)
        if actor is None:
            return answer_cb(cb["id"], "Not your turn.")
        move, params = LG.parse_code(action + (":" + value if value else ""))
        if not move:
            return answer_cb(cb["id"], "Unknown button.")
        err = LG.act(g, actor, move, params, ev)
        answer_cb(cb["id"], err or "Done")
        if not err:
            lodge_render(g, ev)
        return
    if data.startswith("cb:"):
        g = cafebaras_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Café Baras game here.")
        if handle_remove_player(cb, g, "cb", cafebaras_render):
            return
        parts = data.split(":", 2)
        action = parts[1] if len(parts) > 1 else ""
        value = parts[2] if len(parts) > 2 else ""
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Already joined.")
            if len(g["players"]) >= CB_LEN:
                return answer_cb(cb["id"], "Game is full.")
            g["players"].append(CB.new_player(
                uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            cafebaras_render(g, [
                f"🙋 {html.escape(cb['from'].get('first_name') or 'Player')} joined."])
            return
        if action == "npc":
            err = add_npc("cafebaras", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                cafebaras_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = CB.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                cafebaras_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "cafebaras", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        actor = cafebaras_actor_idx(g, uid)
        if actor is None:
            return answer_cb(cb["id"], "Not your turn.")
        if action == "a":
            err = CB.add_card(g, uid, int(value), ev)
        elif action == "s":
            err = CB.serve_card(g, uid, int(value), ev)
        elif action == "r":
            p = CB.current_player(g)
            need = max(0, CB.HAND_SIZE - len(p["hand"]))
            err = CB.refill(g, uid, list(range(min(need, len(g["display"])))), ev)
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            cafebaras_render(g, ev)
        return
    if data.startswith("tb:"):
        g = toybattle_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Toy Battle game here.")
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "tb", toybattle_render):
                return
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Already in!")
            if len(g["players"]) >= TB_LEN:
                return answer_cb(cb["id"], "Game is full.")
            g["players"].append(TB.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            toybattle_render(g, [f"🙋 {cb['from'].get('first_name')} joined Toy Battle."])
            return
        if action == "npc":
            err = add_npc("toybattle", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                toybattle_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = TB.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                TB.autoplay_npcs(g, ev)
                toybattle_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "toybattle", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        idx = toybattle_actor_idx(g, uid)
        if idx is None:
            return answer_cb(cb["id"], "Not your turn.")
        if action == "draw":
            err = TB.draw(g, idx, ev)
        elif action == "s":
            try:
                g["selected"] = {"index": int(parts[2]), "by": idx}
            except (IndexError, ValueError):
                return answer_cb(cb["id"], "Bad troop.")
            err = None
            g["selected"] = g["selected"] if TB.legal_placements(g, idx).get(g["selected"]["index"]) else None
        elif action == "back":
            g["selected"] = None
            err = None
        elif action == "p":
            try:
                err = TB.place(g, idx, int(parts[2]), int(parts[3]), ev)
            except (IndexError, ValueError):
                return answer_cb(cb["id"], "Bad placement.")
        elif action == "c":
            err = TB.choose(g, idx, ":".join(parts[2:]), ev)
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            g["selected"] = None
            if action in ("draw", "p", "c"):
                TB.autoplay_npcs(g, ev)
            toybattle_render(g, ev)
        return
    if data.startswith("td:"):
        g = tokaidoduo_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Tokaido Duo game here.")
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "td", tokaidoduo_render):
                return
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Already in!")
            if len(g["players"]) >= TD_LEN:
                return answer_cb(cb["id"], "Game is full.")
            g["players"].append(TD.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            tokaidoduo_render(g, [f"🙋 {cb['from'].get('first_name')} joined Tokaido Duo."])
            return
        if action == "npc":
            err = add_npc("tokaidoduo", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                tokaidoduo_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = TD.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                tokaidoduo_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "tokaidoduo", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        idx = tokaidoduo_actor_idx(g, uid)
        if idx is None:
            return answer_cb(cb["id"], "Not your turn.")
        if action == "pick":
            err = TD.pick_die(g, idx, parts[2] if len(parts) > 2 else "", ev)
        elif action == "cancel":
            err = TD.cancel_pick(g, idx, ev)
        elif action == "c":
            err = TD.choose(g, idx, ":".join(parts[2:]), ev)
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            tokaidoduo_render(g, ev)
        return
    if data.startswith("hv:"):
        g = harvest_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Harvest game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts)>1 else ""
        ev=[]
        if action == "join":
            if g["phase"]!="lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"]==uid for p in g["players"]): return answer_cb(cb["id"],"Already in.")
            g["players"].append(HV.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"],"Joined!"); harvest_render(g); return
        if action == "npc":
            err = add_npc("harvest", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: harvest_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "hv", harvest_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = HV.start_game(g)
            if err: return answer_cb(cb["id"], err)
            _harvest_ensure_market(g)
            answer_cb(cb["id"],"Started!"); harvest_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "harvest", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = harvest_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"],"Not your turn.")
        if action == "sun":
            err = HV.pick_sunrise(g, actor, int(parts[3]) if len(parts)>3 else 0)
        elif action == "pl":
            err = HV.place_wheelbarrow(g, actor, parts[3] if len(parts)>3 else "")
        elif action == "act":
            err = HV.apply_action(g, actor, parts[3] if len(parts)>3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            harvest_render(g)
        return
    if data.startswith("rv:"):
        g = rvg_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No River Valley Glassworks game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= RV.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(RV.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); rvg_render(g); return
        if action == "npc":
            err = add_npc("rivervalleyglassworks", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: rvg_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "rv", rvg_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = RV.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); rvg_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "rivervalleyglassworks", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = rvg_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = RV.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            rvg_render(g)
        return
    if data.startswith("kn:"):
        g = knarr_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Knarr game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= KN.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(KN.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); knarr_render(g); return
        if action == "npc":
            err = add_npc("knarr", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: knarr_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "kn", knarr_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = KN.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); knarr_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "knarr", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = knarr_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = KN.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            knarr_render(g)
        return
    if data.startswith("aa:"):
        g = agentavenue_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Agent Avenue game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= AA.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(AA.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); agentavenue_render(g); return
        if action == "npc":
            err = add_npc("agentavenue", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: agentavenue_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "aa", agentavenue_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = AA.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); agentavenue_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "agentavenue", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = agentavenue_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = AA.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            agentavenue_render(g)
        return
    if data.startswith("so:"):
        g = solstis_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Solstis game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= SO.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(SO.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); solstis_render(g); return
        if action == "npc":
            err = add_npc("solstis", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: solstis_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "so", solstis_render):
                return
        if action in ("firefly", "evil"):
            opt = "firefly" if action == "firefly" \
                else "evil_spirit"
            err = SO.set_option(g, opt, not g.get(opt))
            answer_cb(cb["id"], err or
                      (("🌟 Fireflies " if opt == "firefly"
                        else "👹 Evil Spirit ")
                       + ("on" if g.get(opt) else "off")))
            if not err: solstis_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = SO.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); solstis_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "solstis", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = solstis_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = SO.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            solstis_render(g)
        return
    if data.startswith("cr:"):
        g = coffeerush_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Coffee Rush game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= CR.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(CR.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); coffeerush_render(g); return
        if action == "npc":
            err = add_npc("coffeerush", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: coffeerush_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "cr", coffeerush_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = CR.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); coffeerush_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "coffeerush", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = coffeerush_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = CR.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            coffeerush_render(g)
        return
    if data.startswith("ps:"):
        g = pointsalad_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Point Salad game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= PS.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(PS.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); pointsalad_render(g); return
        if action == "npc":
            err = add_npc("pointsalad", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: pointsalad_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "ps", pointsalad_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = PS.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); pointsalad_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "pointsalad", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = pointsalad_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = PS.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            pointsalad_render(g)
        return
    if data.startswith("fo:"):
        g = forestshuffle_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Forest Shuffle game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= FS.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(FS.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); forestshuffle_render(g); return
        if action == "npc":
            err = add_npc("forestshuffle", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: forestshuffle_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "fo", forestshuffle_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = FS.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); forestshuffle_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "forestshuffle", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = forestshuffle_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = FS.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            forestshuffle_render(g)
        return
    if data.startswith("tc:"):
        g = thecrew_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No The Crew game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= TC.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(TC.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); thecrew_render(g); return
        if action == "npc":
            err = add_npc("thecrew", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: thecrew_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "tc", thecrew_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = TC.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); thecrew_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "thecrew", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = _thecrew_sender_idx(g, uid, parts[3] if len(parts) > 3 else "")
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = TC.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            thecrew_render(g)
        return
    if data.startswith("bi:"):
            g = biomos_get(state, chat_id)
            if not g:
                return answer_cb(cb["id"], "No Biomos game here.")
            parts = data.split(":", 3)
            action = parts[1] if len(parts) > 1 else ""
            if action == "join":
                if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
                if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
                if len(g["players"]) >= BI.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
                g["players"].append(BI.new_player(uid, cb["from"].get("first_name") or "Player"))
                answer_cb(cb["id"], "Joined!"); biomos_render(g); return
            if action == "npc":
                err = add_npc("biomos", g)
                answer_cb(cb["id"], err or "🤖 NPC joined")
                if not err: biomos_render(g)
                return
            if action == "rm":
                if handle_remove_player(cb, g, "bi", biomos_render):
                    return
            if action == "start":
                if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
                err = BI.start_game(g)
                if err: return answer_cb(cb["id"], err)
                answer_cb(cb["id"], "Started!"); biomos_render(g); return
            if action == "rematch":
                ev, err = rematch_game(state, "biomos", chat_id, uid)
                answer_cb(cb["id"], err or "Rematch!")
                if not err: save_state(state)
                return
            actor = biomos_actor_idx(g, uid)
            if actor is None: return answer_cb(cb["id"], "Not your turn.")
            if action == "act":
                err = BI.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
            else:
                return answer_cb(cb["id"], "Unknown button.")
            answer_cb(cb["id"], err or "Done")
            if not err:
                biomos_render(g)
            return
    if data.startswith("ca:"):
        g = carnuta_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Carnuta game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= CA.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(CA.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); carnuta_render(g); return
        if action == "npc":
            err = add_npc("carnuta", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: carnuta_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "ca", carnuta_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = CA.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); carnuta_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "carnuta", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = carnuta_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = CA.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            carnuta_render(g)
        return
    if data.startswith("wt:"):
        g = wanderingtowers_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Wandering Towers game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= WT.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(WT.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); wanderingtowers_render(g); return
        if action == "npc":
            err = add_npc("wanderingtowers", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: wanderingtowers_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "wt", wanderingtowers_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = WT.start_game(g)
            answer_cb(cb["id"], err or "Started!")
            if not err: wanderingtowers_render(g)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "wanderingtowers", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = wanderingtowers_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = WT.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            wanderingtowers_render(g)
        return
    if data.startswith("ra:"):
        g = resarcana_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Res Arcana game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= RA.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(RA.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); resarcana_render(g); return
        if action == "npc":
            err = add_npc("resarcana", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: resarcana_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "ra", resarcana_render):
                return
        if action in ("lux", "pea"):
            err = RA.set_option(g, action,
                                not g.get("expansions", {}).get(action))
            answer_cb(cb["id"], err or
                      ("🌗 Lux et Tenebrae " if action == "lux"
                       else "⚪ Perlae Imperii ")
                      + ("on" if g["expansions"].get(action) else "off"))
            if not err: resarcana_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = RA.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); resarcana_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "resarcana", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = resarcana_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = RA.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            resarcana_render(g)
        return
    if data.startswith("ss:"):
        g = seasaltpaper_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Sea Salt and Paper game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= SS.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(SS.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); seasaltpaper_render(g); return
        if action == "npc":
            err = add_npc("seasaltpaper", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: seasaltpaper_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "ss", seasaltpaper_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = SS.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); seasaltpaper_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "seasaltpaper", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        if action in ("salt", "pepper"):
            opt = "extra_salt" if action == "salt" else "extra_pepper"
            err = SS.set_option(g, opt,
                                not g.get("expansions", {}).get(opt))
            answer_cb(cb["id"], err or
                      ("🧂 Extra Salt " if action == "salt"
                       else "🌶️ Extra Pepper ")
                      + ("on" if g["expansions"].get(opt) else "off"))
            if not err: seasaltpaper_render(g)
            return
        actor = seasaltpaper_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = SS.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            seasaltpaper_render(g)
        return
    if data.startswith("rf:"):
        g = reforest_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Reforest game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= RF.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(RF.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); reforest_render(g); return
        if action == "npc":
            err = add_npc("reforest", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: reforest_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "rf", reforest_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = RF.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); reforest_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "reforest", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = reforest_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = RF.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            reforest_render(g)
        return
    if data.startswith("pe:"):
        g = potionexplosion_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Potion Explosion game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= PE.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(PE.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); potionexplosion_render(g); return
        if action == "npc":
            err = add_npc("potionexplosion", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: potionexplosion_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "pe", potionexplosion_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = PE.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); potionexplosion_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "potionexplosion", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = potionexplosion_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = PE.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            potionexplosion_render(g)
        return
    if data.startswith("hm:"):
        g = harmonies_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Harmonies game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= HM.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(HM.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); harmonies_render(g); return
        if action == "npc":
            err = add_npc("harmonies", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: harmonies_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "hm", harmonies_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = HM.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); harmonies_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "harmonies", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        if action == "act" and g["phase"] == "lobby":
            if not any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Join first.")
            err = HM.apply_action(g, 0, parts[3] if len(parts) > 3 else "")
            answer_cb(cb["id"], err or "Done")
            if not err:
                harmonies_render(g)
            return
        actor = harmonies_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = HM.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            harmonies_render(g)
        return
    if data.startswith("pk:"):
        g = parks_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Parks game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= PK.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(PK.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); parks_render(g); return
        if action == "npc":
            err = add_npc("parks", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: parks_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "pk", parks_render):
                return
        if action == "toggle":
            if not any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Join the game first.")
            opt = parts[3] if len(parts) > 3 else ""
            err = PK.set_option(g, opt, not g["options"].get(opt))
            answer_cb(cb["id"], err or
                      f"{opt}: {'on' if g['options'][opt] else 'off'}")
            if not err: parks_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = PK.start_game(g)
            answer_cb(cb["id"], err or "Started!")
            if not err: parks_render(g)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "parks", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = parks_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = PK.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            parks_render(g)
        return
    if data.startswith("cd:"):
        g = citadelsduel_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Citadels Duel game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= CD.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(CD.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); citadelsduel_render(g); return
        if action == "npc":
            err = add_npc("citadelsduel", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: citadelsduel_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "cd", citadelsduel_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = CD.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); citadelsduel_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "citadelsduel", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = citadelsduel_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = CD.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            citadelsduel_render(g)
        return
    if data.startswith("fi:"):
        g = finca_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Finca game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= FI.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(FI.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); finca_render(g); return
        if action == "npc":
            err = add_npc("finca", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: finca_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "fi", finca_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = FI.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); finca_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "finca", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        if action == "opt":
            opt = parts[3] if len(parts) > 3 else ""
            err = FI.set_option(g, opt, not g.get(opt))
            answer_cb(cb["id"], err or f"{opt}: {'on' if g.get(opt) else 'off'}")
            if not err: finca_render(g)
            return
        actor = finca_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = FI.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            finca_render(g)
        return
    if data.startswith("ll:"):
        g = loveletter_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Love Letter game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= LL.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(LL.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); loveletter_render(g); return
        if action == "npc":
            err = add_npc("loveletter", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: loveletter_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "ll", loveletter_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = LL.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); loveletter_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "loveletter", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = loveletter_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = LL.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            loveletter_render(g)
        return
    if data.startswith("sw:"):
        g = sevenwondersduel_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No 7 Wonders Duel game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= SW.MAX_PLAYERS: return answer_cb(cb["id"], "Full.")
            g["players"].append(SW.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); sevenwondersduel_render(g); return
        if action == "npc":
            err = add_npc("sevenwondersduel", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: sevenwondersduel_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "sw", sevenwondersduel_render):
                return
        if action == "toggle":
            err = SW.toggle_option(g, parts[3] if len(parts) > 3 else "", uid)
            answer_cb(cb["id"], err or "🏛️ Expansion toggled")
            if not err: sevenwondersduel_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = SW.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); sevenwondersduel_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "sevenwondersduel", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = sevenwondersduel_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = SW.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            sevenwondersduel_render(g)
        return
    if data.startswith("px:"):
        g = pixies_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Pixies game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= PX.max_players(g): return answer_cb(cb["id"], "Full.")
            g["players"].append(PX.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); pixies_render(g); return
        if action == "npc":
            if len(g["players"]) >= PX.max_players(g):
                return answer_cb(cb["id"], "Full.")
            err = add_npc("pixies", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: pixies_render(g)
            return
        if action in ("toggle_flower", "toggle_giants"):
            err = PX.toggle_option(
                g, "flower_power" if action == "toggle_flower"
                else "little_giants")
            answer_cb(cb["id"], err or "Toggled!")
            if not err: pixies_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "px", pixies_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = PX.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); pixies_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "pixies", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = pixies_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = PX.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            pixies_render(g)
        return
    if data.startswith("sh:"):
        g = shallowsea_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Shallow Sea game here.")
        parts = data.split(":", 3)
        action = parts[1] if len(parts) > 1 else ""
        if action == "join":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            if any(p["user_id"] == uid for p in g["players"]): return answer_cb(cb["id"], "Already in.")
            if len(g["players"]) >= SH.max_players(g): return answer_cb(cb["id"], "Full.")
            g["players"].append(SH.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!"); shallowsea_render(g); return
        if action == "npc":
            if len(g["players"]) >= SH.max_players(g):
                return answer_cb(cb["id"], "Full.")
            err = add_npc("shallowsea", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err: shallowsea_render(g)
            return
        if action in ("toggle_mode", "toggle_setup"):
            err = SH.toggle_option(
                g, "mode" if action == "toggle_mode"
                else "setup")
            answer_cb(cb["id"], err or "Toggled!")
            if not err: shallowsea_render(g)
            return
        if action == "rm":
            if handle_remove_player(cb, g, "sh", shallowsea_render):
                return
        if action == "start":
            if g["phase"] != "lobby": return answer_cb(cb["id"], "Already started.")
            err = SH.start_game(g)
            if err: return answer_cb(cb["id"], err)
            answer_cb(cb["id"], "Started!"); shallowsea_render(g); return
        if action == "rematch":
            ev, err = rematch_game(state, "shallowsea", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err: save_state(state)
            return
        actor = shallowsea_actor_idx(g, uid)
        if actor is None: return answer_cb(cb["id"], "Not your turn.")
        if action == "act":
            err = SH.apply_action(g, actor, parts[3] if len(parts) > 3 else "")
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            shallowsea_render(g)
        return
    if data.startswith("fg:"):
        g = fugu_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Fugu game here.")
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "fg", fugu_render):
                return
        ev = []
        if action == "join":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if any(p["user_id"] == uid for p in g["players"]):
                return answer_cb(cb["id"], "Already in!")
            if len(g["players"]) >= FG_LEN:
                return answer_cb(cb["id"], "Game is full.")
            g["players"].append(FG.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            fugu_render(g, [f"🙋 {cb['from'].get('first_name')} joined Fugu."])
            return
        if action == "npc":
            err = add_npc("fugu", g)
            answer_cb(cb["id"], err or "🤖 NPC joined")
            if not err:
                fugu_render(g)
            return
        if action == "start":
            if g["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = FG.start_game(g, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                fugu_render(g, ev)
            return
        if action == "rematch":
            ev, err = rematch_game(state, "fugu", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
            return
        idx = fugu_actor_idx(g, uid)
        if idx is None:
            return answer_cb(cb["id"], "Not your turn.")
        if action == "pass":
            err = FG.pass_turn(g, g["players"][idx]["user_id"], ev)
        else:
            return answer_cb(cb["id"], "Unknown button.")
        answer_cb(cb["id"], err or "Done")
        if not err:
            fugu_render(g, ev)
        return
    if data.startswith("lv:"):
        return handle_leaves_callback(state, cb, chat_id, uid)
    if data.startswith("fotr:"):
        g = fotr_get(state, chat_id)
        if not g:
            return answer_cb(cb["id"], "No Fellowship game here.")
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action == "rm":
            if handle_remove_player(cb, g, "fotr", fotr_render):
                return
        params = {}
        if action == "choose" and len(parts) > 2:
            params = {"character": parts[2]}
        elif action == "out" and len(parts) > 3:
            params = {"card": parts[2], "target": parts[3]}
        elif action == "back" and len(parts) > 2:
            params = {"card": parts[2]}
        elif action == "play" and len(parts) > 2:
            params = {"card": parts[2]}
        elif action == "ring" and len(parts) > 2:
            params = {"use": parts[2] == "1"}
        elif action == "start" and len(parts) > 2:
            params = {"chapter": parts[2]}
        ev, err = fotr_api_move(state, chat_id, uid, {"action": action, **params})
        answer_cb(cb["id"], err or "OK")
        if not err:
            save_state(state)
        return
    if data.startswith("spots:"):
        sp = spots_get(state, chat_id)
        if not sp:
            return answer_cb(cb["id"], "No Spots game here.")
        parts = data.split(":")
        if handle_remove_player(cb, sp, "spots", spots_render):
            return
        idx = next((i for i, p in enumerate(sp["players"]) if p["user_id"] == uid), None)
        if idx is None and sp.get("pending"):
            idx = _actor_idx(sp, uid, sp["pending"]["player"])
        elif idx is None:
            idx = _actor_idx(sp, uid, sp["current_index"])
        ev = []
        if parts == ["spots", "join"]:
            if sp["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            sp["players"].append({"user_id": uid, "name": cb["from"].get("first_name") or "Player",
                                  "dogs": [], "scored": [], "yard": [], "treats": 1})
            answer_cb(cb["id"], "Joined!")
            spots_render(sp, [f"🙋 {cb['from'].get('first_name')} joined Spots."])
        elif len(parts) == 3 and parts[1] == "trick":
            err = SP.choose_trick(sp, idx, parts[2], ev) if idx is not None else "not in game"
            answer_cb(cb["id"], err or "Trick chosen")
            if not err:
                spots_render(sp, ev)
        elif parts == ["spots", "score"]:
            err = SP.score_action(sp, idx, ev) if idx is not None else "not in game"
            answer_cb(cb["id"], err or "Scored")
            if not err:
                spots_render(sp, ev)
        elif len(parts) >= 4 and parts[1] == "c":
            pend = sp.get("pending")
            if not pend or pend["player"] != idx:
                return answer_cb(cb["id"], "No choice pending for you.")
            kind = parts[2]
            if kind in ("choose_number", "bolt_count"):
                choice = int(parts[3])
            elif kind in ("optional_roll", "repeat"):
                choice = parts[3]
            elif kind == "dig":
                if parts[3] == "done":
                    choice = "done"
                else:
                    choice = {"player": int(parts[3]), "yard": int(parts[4]), "delta": int(parts[5])}
            elif kind == "trot":
                choice = {"from_dog": int(parts[3]), "from_spot": int(parts[4]),
                          "to_dog": int(parts[5]), "to_spot": int(parts[6])}
            elif kind == "dogpile_take":
                if parts[3] == "yard":
                    choice = {"src": "yard", "yard": int(parts[4])}
                else:
                    choice = {"src": "dog", "dog": int(parts[4]), "spot": int(parts[5])}
            else:
                choice = parts[3]
            err = SP.apply_choice(sp, idx, choice, ev)
            answer_cb(cb["id"], err or "Done")
            if not err:
                spots_render(sp, ev)
        elif parts == ["od", "rematch"]:
            ev, err = rematch_game(state, "odin", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        elif parts == ["lsd", "rematch"]:
            ev, err = rematch_game(state, "lsd", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        elif parts == ["spots", "rematch"]:
            ev, err = rematch_game(state, "spots", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        else:
            answer_cb(cb["id"], "Unknown button.")
        return
    if data.startswith("spots:"):
        sp = spots_get(state, chat_id)
        if not sp:
            return answer_cb(cb["id"], "No Spots game here.")
        parts = data.split(":")
        idx = next((i for i, p in enumerate(sp["players"]) if p["user_id"] == uid), None)
        if idx is None and sp.get("pending"):
            idx = _actor_idx(sp, uid, sp["pending"]["player"])
        elif idx is None:
            idx = _actor_idx(sp, uid, sp["current_index"])
        ev = []
        if parts == ["spots", "join"]:
            if sp["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            sp["players"].append({"user_id": uid, "name": cb["from"].get("first_name") or "Player",
                                  "dogs": [], "scored": [], "yard": [], "treats": 1})
            answer_cb(cb["id"], "Joined!")
            spots_render(sp, [f"🙋 {cb['from'].get('first_name')} joined Spots."])
        elif len(parts) == 3 and parts[1] == "trick":
            err = SP.choose_trick(sp, idx, parts[2], ev) if idx is not None else "not in game"
            answer_cb(cb["id"], err or "Trick chosen")
            if not err:
                spots_render(sp, ev)
        elif parts == ["spots", "score"]:
            err = SP.score_action(sp, idx, ev) if idx is not None else "not in game"
            answer_cb(cb["id"], err or "Scored")
            if not err:
                spots_render(sp, ev)
        elif len(parts) >= 4 and parts[1] == "c":
            pend = sp.get("pending")
            if not pend or pend["player"] != idx:
                return answer_cb(cb["id"], "No choice pending for you.")
            kind = parts[2]
            if kind in ("choose_number", "bolt_count"):
                choice = int(parts[3])
            elif kind in ("optional_roll", "repeat"):
                choice = parts[3]
            elif kind == "dig":
                choice = "done" if parts[3] == "done" else {"player": int(parts[3]), "yard": int(parts[4]), "delta": int(parts[5])}
            elif kind == "trot":
                choice = {"from_dog": int(parts[3]), "from_spot": int(parts[4]), "to_dog": int(parts[5]), "to_spot": int(parts[6])}
            elif kind == "dogpile_take":
                choice = {"src": "yard", "yard": int(parts[4])} if parts[3] == "yard" else {"src": "dog", "dog": int(parts[4]), "spot": int(parts[5])}
            elif kind == "scavenge":
                choice = "done" if parts[3] == "done" else int(parts[3])
            else:
                choice = parts[3]
            err = SP.apply_choice(sp, idx, choice, ev)
            answer_cb(cb["id"], err or "Done")
            if not err:
                spots_render(sp, ev)
        else:
            answer_cb(cb["id"], "Unknown button.")
        return
    if data.startswith("lsd:"):
        ls = lsd_get(state, chat_id)
        if not ls:
            return answer_cb(cb["id"], "No Summon Demons game here.")
        parts = data.split(":")
        if handle_remove_player(cb, ls, "lsd", lsd_render):
            return
        idx = next((i for i, p in enumerate(ls["players"]) if p["user_id"] == uid), None)
        if idx is None:
            _ref = ls["pending"]["player"] if ls.get("pending") else ls["current_index"]
            idx = _actor_idx(ls, uid, _ref)
        ev = []
        if parts == ["lsd", "join"]:
            if ls["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            ls["players"].append({"user_id": uid, "name": cb["from"].get("first_name") or "Player",
                                  "souls": 5, "candle": None, "in_play": [], "demons": [], "demon_hand": []})
            answer_cb(cb["id"], "Joined!")
            lsd_render(ls, [f"🙋 {cb['from'].get('first_name')} joined Let's Summon Demons."])
        elif parts == ["lsd", "roll"]:
            err = D.roll_dice(ls, idx, ev) if idx is not None else "not in game"
            answer_cb(cb["id"], err or "Rolled")
            if not err:
                lsd_render(ls, ev)
        elif parts == ["lsd", "end"]:
            if ls["pending"]:
                return answer_cb(cb["id"], "Resolve the pending choice first.")
            if idx is None or idx != ls["current_index"]:
                return answer_cb(cb["id"], "Not your turn.")
            if not ls["turn"]["rolled"]:
                return answer_cb(cb["id"], "Roll the dice first.")
            D.end_turn(ls, ev)
            answer_cb(cb["id"], "Turn ended")
            lsd_render(ls, ev)
        elif len(parts) == 3 and parts[1] == "buy":
            err = D.buy_card(ls, idx, ls["market"][int(parts[2])]["iid"], ev) if idx is not None else "not in game"
            answer_cb(cb["id"], err or "Bought")
            if not err:
                lsd_render(ls, ev)
        elif len(parts) >= 3 and parts[1] == "c":
            pend = ls.get("pending")
            if not pend or pend["player"] != idx:
                return answer_cb(cb["id"], "No choice pending for you.")
            kind = parts[2]
            if kind in ("steal_card", "alligator") and len(parts) == 5:
                choice = {"player": int(parts[3]), "iid": int(parts[4])}
            elif kind in ("steal_souls", "glen_player", "steal_player") and parts[3] != "supply":
                choice = int(parts[3])
            elif kind in ("gain_block", "activate_choice", "goat_boy", "goat_girl", "sam_animal", "rosemary", "gross_book") and parts[3].isdigit():
                choice = int(parts[3])
            else:
                choice = parts[3] if len(parts) > 3 else ""
                if kind == "replace_block" and choice != "done":
                    choice = int(choice) if choice.isdigit() else choice
            err = D.apply_choice(ls, idx, choice, ev)
            answer_cb(cb["id"], err or "Done")
            if not err:
                lsd_render(ls, ev)
        else:
            answer_cb(cb["id"], "Unknown button.")
        return
    if data.startswith("yz:"):
        yz = yahtzee_get(state, chat_id)
        if not yz:
            return answer_cb(cb["id"], "No Yahtzee game here.")
        parts = data.split(":")
        if handle_remove_player(cb, yz, "yz", yahtzee_render):
            return
        idx = next((i for i, p in enumerate(yz["players"]) if p["user_id"] == uid), None)
        if idx is None:
            idx = _actor_idx(yz, uid, yz["current_index"])
        ev = []
        if parts == ["yz", "join"]:
            if yz["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            yz["players"].append(Y.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            yahtzee_render(yz, [f"🙋 {cb['from'].get('first_name')} joined Yahtzee."])
        elif parts == ["yz", "start"]:
            err = Y.start_game(yz, ev) if yz["phase"] == "lobby" else "already started"
            answer_cb(cb["id"], err or "Started")
            if not err:
                yahtzee_render(yz, ev)
        elif parts == ["yz", "roll"]:
            if idx is None:
                return answer_cb(cb["id"], "not in game")
            keep = yz["turn"]["keep"] if yz.get("turn") else None
            err = Y.roll_dice(yz, idx, keep, ev)
            answer_cb(cb["id"], err or "Rolled")
            if not err:
                yahtzee_render(yz, ev)
        elif len(parts) == 3 and parts[1] == "keep":
            if idx is None or idx != yz["current_index"]:
                return answer_cb(cb["id"], "Not your turn.")
            t = yz.get("turn")
            if not t or t["rolls"] == 0 or t["rolls"] >= Y.MAX_ROLLS:
                return answer_cb(cb["id"], "Can't keep dice now.")
            i = int(parts[2])
            t["keep"][i] = not t["keep"][i]
            answer_cb(cb["id"], "Kept" if t["keep"][i] else "Released")
            yahtzee_render(yz)
        elif len(parts) == 3 and parts[1] == "score":
            if idx is None:
                return answer_cb(cb["id"], "not in game")
            err = Y.score_category(yz, idx, parts[2], ev)
            answer_cb(cb["id"], err or "Scored")
            if not err:
                yahtzee_render(yz, ev)
        elif parts == ["yz", "rematch"]:
            ev, err = rematch_game(state, "yahtzee", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        else:
            answer_cb(cb["id"], "Unknown button.")
        return
    if data.startswith("ts:"):
        ts = tornado_get(state, chat_id)
        if not ts:
            return answer_cb(cb["id"], "No Tornado Splash game here.")
        parts = data.split(":")
        if handle_remove_player(cb, ts, "ts", tornado_render):
            return
        idx = next((i for i, p in enumerate(ts["players"]) if p["user_id"] == uid), None)
        picker = (ts["picking_order"][ts["picking_index"]]
                  if ts["phase"] == "picking" and ts["picking_order"] else None)
        if idx is None and picker is not None:
            idx = _actor_idx(ts, uid, picker)
        if idx is None and ts["turn_order"]:
            idx = _actor_idx(ts, uid, ts["turn_order"][ts["current_index"]])
        ev = []
        if parts == ["ts", "join"]:
            if ts["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            if len(ts["players"]) >= TS.MAX_PLAYERS:
                return answer_cb(cb["id"], "Game is full.")
            ts["players"].append(TS.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            tornado_render(ts, [f"🙋 {cb['from'].get('first_name')} joined Tornado Splash."])
        elif parts == ["ts", "npc"]:
            # FB-0168: the lobby keyboard offered 🤖 Add NPC but no branch
            # handled it, so the tap answered "Unknown button."
            err = add_npc("tornado", ts)
            answer_cb(cb["id"], err or "🤖 NPC joined — it plays by itself!")
            if not err:
                tornado_render(ts, ["🤖 NPC joined Tornado Splash."])
        elif parts in (["ts", "start"], ["ts", "gp"]):
            err = (TS.start_picking(ts, ev, gp=(parts[1] == "gp"))
                   if ts["phase"] == "lobby" else "already started")
            answer_cb(cb["id"], err or "Started")
            if not err:
                TS.autoplay_npcs(ts, ev)
                tornado_render(ts, ev)
        elif len(parts) == 3 and parts[1] == "pick":
            if idx is None:
                return answer_cb(cb["id"], "not in game")
            err = TS.pick_boat(ts, idx, int(parts[2]), ev)
            answer_cb(cb["id"], err or "Boat locked in")
            if not err:
                TS.autoplay_npcs(ts, ev)
                tornado_render(ts, ev)
        elif parts == ["ts", "auto"]:
            if idx is None:
                return answer_cb(cb["id"], "not in game")
            err = TS.auto_assign_boats(ts, ev)
            answer_cb(cb["id"], err or "Boats assigned")
            if not err:
                TS.autoplay_npcs(ts, ev)
                tornado_render(ts, ev)
        elif parts == ["ts", "hand"]:
            mine = next((i for i, p in enumerate(ts["players"])
                         if p["user_id"] == uid), None)
            if mine is None:
                return answer_cb(cb["id"], "You're not in this game.")
            p = ts["players"][mine]
            if p["boat"] is None:
                return answer_cb(cb["id"], "Pick a boat first.")
            cap = TS.max_move(ts, mine)
            capb = TS.max_move(ts, mine, boost=True)
            cards = " ".join(f"{h+1}{TS.card_str(cd)}"
                             for h, cd in enumerate(p["hand"])) or "(empty)"
            answer_cb(cb["id"],
                      f"🃏 {TS.BOATS[p['boat']]['name']} @{p['pos']}: {cards} · max {cap}"
                      + (f"/{capb}⚡" if not p["boost_used"] else "")
                      + " · /tornado_hand for details")
        elif parts == ["ts", "wait"]:
            if idx is None:
                return answer_cb(cb["id"], "not in game")
            err = TS.do_wait(ts, idx, events=ev)
            answer_cb(cb["id"], err or "Waited")
            if not err:
                TS.autoplay_npcs(ts, ev)
                tornado_render(ts, ev)
        elif parts == ["ts", "next"]:
            err = TS.next_race(ts, uid, ev)
            answer_cb(cb["id"], err or "Next race!")
            if not err:
                TS.autoplay_npcs(ts, ev)
                tornado_render(ts, ev)
        elif parts == ["ts", "rematch"]:
            ev, err = rematch_game(state, "tornado", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        else:
            answer_cb(cb["id"], "Unknown button.")
        return
    if data.startswith("ft:"):
        ft = fliptoons_get(state, chat_id)
        if not ft:
            return answer_cb(cb["id"], "No Fliptoons game here.")
        parts = data.split(":")
        if handle_remove_player(cb, ft, "ft", fliptoons_render):
            return
        idx = next((i for i, p in enumerate(ft["players"]) if p["user_id"] == uid), None)
        ev = []
        if parts == ["ft", "join"]:
            if ft["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            if len(ft["players"]) >= 4:
                return answer_cb(cb["id"], "Game is full.")
            ft["players"].append(_ft_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            fliptoons_render(ft, [f"🙋 {cb['from'].get('first_name')} joined Fliptoons."])
        elif parts == ["ft", "start"]:
            if ft["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = FT.start_game(ft, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                fliptoons_render(ft, ev)
        elif parts == ["ft", "rematch"]:
            ev, err = rematch_game(state, "fliptoons", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        else:
            ref = fliptoons_actor(ft)
            if ref is None:
                return answer_cb(cb["id"], "Nothing to do right now.")
            idx = _actor_idx(ft, uid, ref)
            if idx is None:
                return answer_cb(cb["id"], "Not in this game.")
            if len(parts) == 3 and parts[1] == "hire":
                err = FT.do_market(ft, idx, "hire", int(parts[2]), ev)
            elif len(parts) == 3 and parts[1] == "dismiss":
                err = FT.do_market(ft, idx, "dismiss", int(parts[2]), ev)
            elif parts == ["ft", "skip"]:
                err = FT.do_market(ft, idx, "skip", None, ev)
            elif len(parts) >= 3 and parts[1] == "ch":
                err = FT.apply_choice(ft, idx, ":".join(parts[2:]), ev)
            else:
                return answer_cb(cb["id"], "Unknown button.")
            answer_cb(cb["id"], err or "Done")
            if not err:
                fliptoons_render(ft, ev)
        return
    if data.startswith("cc:"):
        cc = castlecombo_get(state, chat_id)
        if not cc:
            return answer_cb(cb["id"], "No Castle Combo game here.")
        parts = data.split(":")
        if handle_remove_player(cb, cc, "cc", castlecombo_render):
            return
        idx = next((i for i, p in enumerate(cc["players"]) if p["user_id"] == uid), None)
        ev = []
        if parts == ["cc", "join"]:
            if cc["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            if len(cc["players"]) >= CC.MAX_PLAYERS:
                return answer_cb(cb["id"], "Game is full.")
            cc["players"].append(CC.new_player(
                uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            castlecombo_render(cc, [f"🙋 {cb['from'].get('first_name')} joined Castle Combo."])
        elif parts == ["cc", "start"]:
            if cc["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = CC.start_game(cc, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                castlecombo_render(cc, ev)
        elif parts == ["cc", "rematch"]:
            ev, err = rematch_game(state, "castlecombo", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        else:
            ref = castlecombo_actor(cc)
            if ref is None:
                return answer_cb(cb["id"], "Nothing to do right now.")
            idx = _actor_idx(cc, uid, ref)
            if idx is None:
                return answer_cb(cb["id"], "Not in this game.")
            if len(parts) == 3 and parts[1] == "buy":
                err = CC.do_take(cc, idx, int(parts[2]), False, ev)
            elif len(parts) == 3 and parts[1] == "flip":
                err = CC.do_take(cc, idx, int(parts[2]), True, ev)
            elif parts == ["cc", "move"]:
                err = CC.do_key(cc, idx, "move", ev)
            elif parts == ["cc", "renew"]:
                err = CC.do_key(cc, idx, "renew", ev)
            elif len(parts) >= 3 and parts[1] == "ch":
                if (cc.get("pending") or {}).get("kind") == "place":
                    return answer_cb(cb["id"], "Use the Mini App to place a card.")
                err = CC.apply_choice(cc, idx, ":".join(parts[2:]), ev)
            else:
                return answer_cb(cb["id"], "Unknown button.")
            answer_cb(cb["id"], err or "Done")
            if not err:
                castlecombo_render(cc, ev)
        return
    if data.startswith("at:"):
        at = artichokes_get(state, chat_id)
        if not at:
            return answer_cb(cb["id"], "No Abandon All Artichokes game here.")
        parts = data.split(":")
        if handle_remove_player(cb, at, "at", artichokes_render):
            return
        mine = next((i for i, p in enumerate(at["players"]) if p["user_id"] == uid), None)
        ev = []
        if parts == ["at", "join"]:
            if at["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if mine is not None:
                return answer_cb(cb["id"], "Already in!")
            if len(at["players"]) >= AT.MAX_PLAYERS:
                return answer_cb(cb["id"], "Game is full.")
            at["players"].append(AT.new_player(uid, cb["from"].get("first_name") or "Player"))
            answer_cb(cb["id"], "Joined!")
            artichokes_render(at, [f"🙋 {cb['from'].get('first_name')} joined Abandon All Artichokes."])
        elif parts == ["at", "start"]:
            if at["phase"] != "lobby":
                return answer_cb(cb["id"], "Already started.")
            err = AT.start_game(at, ev)
            answer_cb(cb["id"], err or "Started")
            if not err:
                artichokes_render(at, ev)
        elif parts == ["at", "rematch"]:
            ev, err = rematch_game(state, "artichokes", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        else:
            idx = artichokes_actor_idx(at, uid)
            if idx is None:
                return answer_cb(cb["id"], "Not your turn.")
            if len(parts) == 3 and parts[1] == "h":
                try:
                    err = AT.harvest(at, idx, int(parts[2]), ev)
                except ValueError:
                    err = "bad row position"
            elif parts == ["at", "skip"]:
                err = AT.skip_harvest(at, idx, ev)
            elif len(parts) == 3 and parts[1] == "p":
                try:
                    err = AT.do_play(at, idx, int(parts[2]), ev)
                except ValueError:
                    err = "bad card"
            elif parts == ["at", "end"]:
                err = AT.end_turn(at, idx, ev)
            elif len(parts) >= 3 and parts[1] == "ch":
                raw = ":".join(parts[2:])
                choice = int(raw) if re.fullmatch(r"-?\d+", raw) else raw
                err = AT.apply_choice(at, idx, choice, ev)
            else:
                return answer_cb(cb["id"], "Unknown button.")
            answer_cb(cb["id"], err or "Done")
            if not err:
                artichokes_render(at, ev)
        return
    if data.startswith("od:"):
        od = odin_get(state, chat_id)
        if not od:
            return answer_cb(cb["id"], "No Odin game here.")
        parts = data.split(":")
        if handle_remove_player(cb, od, "od", odin_render):
            return
        idx = next((i for i, p in enumerate(od["players"]) if p["user_id"] == uid), None)
        if idx is None:
            _ref = od["pickup_player"] if od.get("pickup_player") is not None else od["current_index"]
            idx = _actor_idx(od, uid, _ref)
        ev = []
        if parts == ["od", "join"]:
            if od["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            od["players"].append({"user_id": uid, "name": cb["from"].get("first_name") or "Player", "hand": [], "score": O.START_SCORE})
            answer_cb(cb["id"], "Joined!")
            odin_render(od, [f"🙋 {cb['from'].get('first_name')} joined Odin."])
        elif parts == ["od", "pass"]:
            err = O.pass_turn(od, idx, ev) if idx is not None else "not in game"
            answer_cb(cb["id"], err or "Passed")
            if not err:
                odin_render(od, ev)
        elif len(parts) == 4 and parts[1] == "pickup":
            err = (O.choose_pickup(od, idx, {"suit": parts[2], "rank": int(parts[3])}, ev)
                   if idx is not None else "not in game")
            answer_cb(cb["id"], err or "Taken")
            if not err:
                odin_render(od, ev)
        else:
            answer_cb(cb["id"], "Unknown button.")
        return
    if data.startswith("rg:"):
        rg = rg_get(state, chat_id)
        if not rg:
            return answer_cb(cb["id"], "No Regicide game here.")
        parts = data.split(":")
        if handle_remove_player(cb, rg, "rg", rg_render):
            return
        idx = next((i for i, p in enumerate(rg["players"]) if p["user_id"] == uid), None)
        if idx is None:
            _ref = rg.get("jester_player") if rg.get("jester_player") is not None else rg["current_index"]
            idx = _actor_idx(rg, uid, _ref)
        ev = []
        if parts == ["rg", "yield"]:
            err = R.yield_turn(rg, idx, ev) if idx is not None else "not in game"
            answer_cb(cb["id"], err or "Yielded")
            if not err:
                rg_render(rg, ev)
        elif len(parts) == 3 and parts[1] == "next":
            if rg["phase"] != "jester_next":
                return answer_cb(cb["id"], "Not after a Jester.")
            if rg.get("jester_player") != idx:
                if idx is None or not rg["players"][rg["jester_player"]].get("npc"):
                    return answer_cb(cb["id"], "Only the Jester player picks next.")
                idx = rg["jester_player"]
            err = R.jester_next(rg, int(parts[2]), ev)
            answer_cb(cb["id"], err or "Next player set")
            if not err:
                rg_render(rg, ev)
        elif parts == ["rg", "join"]:
            if rg["phase"] != "lobby":
                return answer_cb(cb["id"], "Game already started.")
            if idx is not None:
                return answer_cb(cb["id"], "Already in!")
            rg["players"].append({"user_id": uid, "name": cb["from"].get("first_name") or "Player", "hand": []})
            answer_cb(cb["id"], "Joined!")
            rg_render(rg, [f"🙋 {cb['from'].get('first_name')} joined Regicide."])
        elif parts == ["rg", "rematch"]:
            ev, err = rematch_game(state, "regicide", chat_id, uid)
            answer_cb(cb["id"], err or "Rematch!")
            if not err:
                save_state(state)
        else:
            answer_cb(cb["id"], "Unknown button.")
        return
    g = get_game(state, chat_id)
    if g:
        g["chat_type"] = cb.get("message", {}).get("chat", {}).get("type", g.get("chat_type", "private"))
    if not g:
        answer_cb(cb["id"], "No game here.")
        return
    events = []
    parts = data.split(":")
    if handle_remove_player(cb, g, "f7", render):
        return

    def deny(t):
        answer_cb(cb["id"], t)

    if parts == ["f7", "revenge"]:
        if g["phase"] != "lobby":
            return deny("Mode can only change in the lobby.")
        mode = "classic" if G.is_revenge(g) else "revenge"
        G.set_mode(g, mode)
        events.append("😈 Revenge mode on - With a Vengeance!"
                      if mode == "revenge" else "🎴 Classic Flip 7 mode.")
        answer_cb(cb["id"], "Revenge on" if mode == "revenge" else "Classic")
    elif parts == ["f7", "join"]:
        if g["phase"] != "lobby":
            return deny("Game already started.")
        if any(p["user_id"] == uid for p in g["players"]):
            return deny("Already in!")
        g["players"].append(G.new_player(uid, cb["from"].get("first_name") or "Player"))
        events.append(f"🙋 {cb['from'].get('first_name')} joined.")
        answer_cb(cb["id"], "Joined!")
    elif parts == ["f7", "hit"] or parts == ["f7", "stay"]:
        if g["phase"] != "playing" or g["pending_action"]:
            return deny("⛔ Not your turn.")
        if g["players"][g["current_index"]]["user_id"] != uid and not g["players"][g["current_index"]].get("npc"):
            return deny(f"⛔ It's {g['players'][g['current_index']]['name']}'s turn.")
        answer_cb(cb["id"], "")
        if parts[1] == "hit":
            do_hit(g, g["current_index"], events)
            advance(g, events)
        else:
            if not do_stay(g, g["current_index"], events):
                return deny(events[0] if events else "Must Hit.")
    elif len(parts) in (3, 4) and parts[0] == "f7" and parts[1] == "act":
        if not g["pending_action"]:
            return deny("No action pending.")
        _ch = next((p for p in g["players"] if p["user_id"] == g["pending_action"]["chooser_id"]), None)
        if g["pending_action"]["chooser_id"] != uid and not (_ch and _ch.get("npc")):
            return deny(f"⛔ {G.name_of(g, g['pending_action']['chooser_id'])} chooses.")
        pa = g["pending_action"]
        if pa.get("step") == "card":
            if len(parts) != 4:
                return deny("Tap a card.")
            choice = f"{parts[2]}:{parts[3]}"
            valid = [f"{i}:{t}" for i, t in
                     G.card_options(g, pa["action"], pa.get("first"))]
            if choice not in valid:
                return deny("Invalid card.")
        else:
            target = int(parts[2])
            if target not in G.eligible_targets(g, pa["action"]):
                return deny("Invalid target.")
            choice = target
        answer_cb(cb["id"], "")
        do_action_choice(g, choice, events)
    elif parts == ["f7", "next"]:
        if g["phase"] != "round_end":
            return deny("Round not over.")
        answer_cb(cb["id"], "")
        G.start_next_round(g, events)
        advance(g, events)
    elif parts == ["f7", "new"]:
        if g["phase"] != "game_end":
            return deny("Game not over.")
        answer_cb(cb["id"], "")
        keep = g["players"]
        mode = g.get("mode", "classic")
        g.clear()
        g.update(G.new_game(chat_id, keep[0]["user_id"], keep[0]["name"],
                            mode=mode))
        g["players"] = []
        for _p in keep:
            _np = G.new_player(_p["user_id"], _p["name"])
            _np["npc"] = bool(_p.get("npc"))
            g["players"].append(_np)
        events.append("🔄 New game - same players! Anyone taps Start in the Mini App.")
    else:
        return deny("Unknown button.")
    render(g, events)


# ---------- HTTP API: HTML game synced to these live games ----------
# Single process serves token-authenticated Mini App API + static game on
# WEB_PORT (tunnel forwards flip7.xamin.it -> :8080). The API shares the
# exact in-memory `state` with the polling loop (STATE_LOCK), so HTML
# moves and Telegram moves can never diverge. Deck order is never exposed.
def board_json(g, viewer_id=None):
    # FB-0302: a game left on an NPC turn unsticks on Mini App poll.
    if _flip7_npc_must_act(g):
        render(g, [])
    return _board_json(g, viewer_id)


def _board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick (replay frames)."""
    pa = g.get("pending_action")
    return {
        "chat_id": g["chat_id"], "phase": g["phase"], "round": g["round"],
        "mode": g.get("mode", "classic"),
        "created_by": g["created_by"],
        "is_player": viewer_id is not None and any(p["user_id"] == viewer_id for p in g["players"]),
        "dealer": g["players"][g["dealer_index"]]["name"],
        "deck_count": len(g["deck"]), "current_index": g["current_index"],
        "winner_id": g["winner_id"],
        "players": [{"user_id": p["user_id"], "name": p["name"], "npc": bool(p.get("npc")),
                     "total": p["total"], "numbers": p["numbers"],
                     "modifiers": p["modifiers"],
                     "second_chance": p["second_chance"],
                     "specials": p.get("specials", []),
                     "status": p["status"],
                     "last_round": p["last_round"],
                     "flip3_cards": p.get("flip3_cards", [])} for p in g["players"]],
        "flip3": ({"target_index": g["flip3"]["target_index"],
                   "remaining": g["flip3"]["remaining"],
                   "count": g["flip3"].get("count", 3)}
                  if g.get("flip3") else None),
        "pending_action": ({"action": pa["action"],
                            "chooser_id": pa["chooser_id"],
                            "step": pa.get("step", "target"),
                            "first": pa.get("first"),
                            "assignee_index": pa.get("assignee_index"),
                            "targets": G.eligible_targets(g, pa["action"]),
                            "options": [[i, t] for i, t in
                                        G.card_options(g, pa["action"],
                                                       pa.get("first"))]
                            if pa.get("step") == "card" else []}
                           if pa else None),
    }


def verify_init_data(init_data):
    """Telegram Mini App initData -> user_id, or None if invalid/absent.
    HMAC-SHA256(key='WebAppData'+bot_token, msg=sorted auth_date+user...)."""
    if not init_data or not TOKEN:
        return None
    try:
        pairs = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
        hash_recv = pairs.pop("hash", "")
        msg = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
        key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(key, msg.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, hash_recv):
            return None
        return int(json.loads(pairs["user"])["id"])
    except Exception:
        return None


def init_user(init_data):
    """Verified (user_id, first_name, start_param, chat_instance) or None."""
    if not init_data or not TOKEN:
        return None
    try:
        pairs = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
        if verify_init_data(init_data) is None:
            return None
        u = json.loads(pairs.get("user", "{}"))
        return (int(u["id"]), u.get("first_name") or "Player",
                pairs.get("start_param", ""), pairs.get("chat_instance", ""))
    except Exception:
        return None


def _flip7_move(g, user_id, action, target_index=None, name="",
                render_fn=None):
    """Flip 7 move core shared by the Mini App API and TV mode
    (FB-0358).  Same rules as text callbacks; returns
    (events, error_or_None).  render_fn(g, events, plain=False) is
    called where the Telegram board would be re-rendered — the Mini
    App passes render() (group board stays in sync), TV passes a
    sink that only advances/autoplays and never sends anything.
    "rematch" is handled by the wrappers (it resets the game dict).
    """
    events = []
    if action == "revenge":
        if g["phase"] != "lobby":
            return [], "mode can only change in the lobby"
        mode = "classic" if G.is_revenge(g) else "revenge"
        G.set_mode(g, mode)
        events.append("😈 Revenge mode on - With a Vengeance!"
                      if mode == "revenge" else "🎴 Classic Flip 7 mode.")
        render_fn(g, events, plain=True)
        return events, None
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if not any(p["user_id"] == user_id for p in g["players"]):
            g["players"].append(G.new_player(user_id, name or "Player"))
            events.append(f"🙋 {name or 'Player'} joined via HTML.")
        return events, None
    if action == "hit":
        if g["phase"] != "playing" or g["pending_action"]:
            return [], "not your turn"
        _cur = g["players"][g["current_index"]]
        if _cur["user_id"] != user_id and not _cur.get("npc"):
            return [], f"it's {_cur['name']}'s turn"
        do_hit(g, g["current_index"], events)
        advance(g, events)
    elif action == "stay":
        if g["phase"] != "playing" or g["pending_action"]:
            return [], "not your turn"
        _cur = g["players"][g["current_index"]]
        if _cur["user_id"] != user_id and not _cur.get("npc"):
            return [], f"it's {_cur['name']}'s turn"
        if not do_stay(g, g["current_index"], events):
            return [], events[0] if events else "must Hit"
    elif action == "action":
        if not g["pending_action"]:
            return [], "no action pending"
        _ch = next((p for p in g["players"] if p["user_id"] == g["pending_action"]["chooser_id"]), None)
        if g["pending_action"]["chooser_id"] != user_id and not (_ch and _ch.get("npc")):
            return [], "only the chooser picks the target"
        pa = g["pending_action"]
        if pa.get("step") == "card":
            valid = [f"{i}:{t}" for i, t in
                     G.card_options(g, pa["action"], pa.get("first"))]
            if str(target_index) not in valid:
                return [], "invalid card"
            do_action_choice(g, str(target_index), events)
        else:
            if target_index not in G.eligible_targets(g, pa["action"]):
                return [], "invalid target"
            do_action_choice(g, int(target_index), events)
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        if len(g["players"]) < 2:
            return [], "need at least 2 players"
        events.append(f"🎮 {'Flip 7 Revenge' if G.is_revenge(g) else 'Flip 7'} started with {len(g['players'])} players! First to {G.WIN_SCORE}.")
        order = [(g["dealer_index"] + k) % len(g["players"]) for k in range(len(g["players"]))]
        g["deal_queue"] = list(order)
        g["phase"] = "dealing"
        advance(g, events)
    elif action == "next":
        if g["phase"] != "round_end":
            return [], "round not over"
        G.start_next_round(g, events)
        advance(g, events)
    else:
        return [], "unknown action"
    render_fn(g, events)
    return events, None


def api_move(state, chat_id, user_id, action, target_index=None, name="", replay=None):
    """Same rules as text callbacks. Returns (events, error_or_None)."""
    g = state["games"].get(str(chat_id))
    if not g:
        return [], "no game in that chat"
    if action == "rematch":
        return rematch_game(state, "games", chat_id, user_id)

    def _render(gg, events, plain=False):
        # Keep the Telegram group board in sync too.  plain=True is
        # the revenge toggle, which historically renders without
        # NPC replay snapshots.
        if plain:
            render(gg, events)
        else:
            render(gg, events, replay=replay, viewer_id=user_id)

    return _flip7_move(g, user_id, action, target_index, name,
                       render_fn=_render)


# ---------- TV mode (FB-0358 prototype, generalised to all games) ----------
# A plain URL, no Telegram: the TV opens /tv, picks a game, creates
# a room and shows the public board big with a QR code + room code;
# each player scans it on their phone, enters a name (no Telegram
# account) and plays from the phone while the TV only ever shows
# public info (spectator board_json(g, None)).  Identity is a
# per-player token stored on the phone, so a refresh rejoins the
# same seat.  Rooms live in state["tv"] and persist via save_state.
#
# Generic adapter: a room holds the game dict (room["g"], Flip 7
# keeps its prototype room["flip7"]) under a synthetic chat_id in
# the reserved TV range.  For a move/board the game is temporarily
# registered in state[key][str(chat_id)] so the existing
# <prefix>_api_move / <prefix>_board_json / rematch_game work
# unchanged; renders still run (NPC autoplay) but every Telegram
# send path no-ops for TV chat ids (is_tv_chat_id).  The phone/TV
# board UI is the existing Mini App page in an iframe, with a shim
# in flip7.html rewriting its /api/<game>/* calls to /api/tv/*.
# Flip 7 keeps its custom TV UI (face-up hands, big seats).
TV_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O/1/I/L
TV_MAX_PLAYERS = 6  # Flip 7 cap; other games use their registry max
TV_MAX_ROOMS = 200
TV_ROOM_TTL = 24 * 3600  # rooms older than a day are pruned
TV_ACTIONS = ("start", "hit", "stay", "action", "next", "rematch",
              "revenge")  # Flip 7 prototype whitelist
# Games that cannot be made safe/correct in TV mode, key -> reason.
# Empty = every registry game is offered in the TV picker.  The
# guard tests assert picker == enabled and dispatch exists for
# each, so excluding a game is a deliberate, visible act here.
TV_EXCLUDED = {}
TV_ENABLED_KEYS = tuple(spec.key for spec in GR.GAME_SPECS
                        if spec.key not in TV_EXCLUDED)
# Engine start minimums that differ from the registry catalog
# minimum (Spots catalog says 1-4, start_game needs 2 seats —
# a second phone or an NPC).  Picker/board show the real number.
TV_MIN_PLAYERS = {"spots": 2}
# board_json/api_move function-name prefixes where they differ
# from the registry key (Flip 7 is the unprefixed original).
# Looked up lazily in globals(): several board_json fns are
# defined below this section.
TV_FN_PREFIX = {"games": "", "regicide": "rg", "fellowship": "fotr",
                "rivervalleyglassworks": "rvg"}


def _tv_spec(game):
    """Registry spec for a TV game name: accepts the spec key,
    the web module, or "flip7" for the "games" key."""
    if not isinstance(game, str):
        return None
    game = game.strip().lower()
    if game == "flip7":
        game = "games"
    if game in GR.GAMES_BY_KEY:
        return GR.GAMES_BY_KEY[game]
    return next((s for s in GR.GAME_SPECS if s.web_module == game),
                None)


def tv_games_payload():
    """Picker list: every TV-enabled game, registry order."""
    return [{"key": spec.key, "name": spec.name,
             "web_module": spec.web_module,
             "min_players": TV_MIN_PLAYERS.get(spec.key,
                                              spec.min_players),
             "max_players": spec.max_players}
            for spec in GR.GAME_SPECS if spec.key in TV_ENABLED_KEYS]


def _tv_board_fn(key):
    prefix = TV_FN_PREFIX.get(key, key)
    return globals()[f"{prefix}_board_json" if prefix
                     else "_board_json"]


def _tv_api_move_fn(key):
    prefix = TV_FN_PREFIX.get(key, key)
    return globals()[f"{prefix}_api_move" if prefix else "api_move"]


def _tv_rooms(state):
    return state.setdefault("tv", {})


def _tv_prune(state, now=None):
    now = time.time() if now is None else now
    rooms = _tv_rooms(state)
    for code in [c for c, r in rooms.items()
                 if now - r.get("created", 0) > TV_ROOM_TTL]:
        del rooms[code]


def _tv_room(state, code):
    if not isinstance(code, str):
        return None
    return _tv_rooms(state).get(code.strip().upper())


def _tv_key(room):
    """Registry key of a room (prototype Flip 7 rooms say flip7)."""
    game = room.get("game", "flip7")
    return "games" if game == "flip7" else game


def _tv_game(room):
    return room.get("g") or room.get("flip7")


def _tv_chat_id(room):
    g = _tv_game(room)
    return room.get("chat_id") or (g or {}).get("chat_id") or 0


def _tv_registered(state, room):
    """Context: game temporarily in state[key][str(chat_id)] so
    existing get/api_move/rematch code finds it.  Restores any
    previous entry afterwards — the room is the only durable
    home, so save_state never writes two diverging copies."""
    key, chat_id, g = _tv_key(room), _tv_chat_id(room), _tv_game(room)
    bucket = state.setdefault(key, {})
    prev = bucket.get(str(chat_id))
    bucket[str(chat_id)] = g

    class _Ctx:
        def __enter__(self):
            return g

        def __exit__(self, *exc):
            if prev is None:
                bucket.pop(str(chat_id), None)
            else:
                bucket[str(chat_id)] = prev
            return False

    return _Ctx()


def tv_create(state, game="flip7", now=None):
    """Create a TV room for any enabled game.
    Returns (room_code, error_or_None)."""
    spec = _tv_spec(game)
    if spec is None:
        return None, "unknown game"
    if spec.key not in TV_ENABLED_KEYS:
        return None, f"TV mode is not available for {spec.name}"
    _tv_prune(state, now)
    rooms = _tv_rooms(state)
    if len(rooms) >= TV_MAX_ROOMS:
        return None, "too many TV rooms right now - try again later"
    for _ in range(100):
        code = "".join(secrets.choice(TV_ALPHABET) for _ in range(5))
        if code not in rooms:
            break
    else:
        return None, "could not allocate a room code - try again"
    if spec.key == "games":
        # Prototype shape kept: chat_id 0, game under "flip7",
        # custom TV UI, cap 6.
        g = G.new_game(0, 0, "")
        g["players"] = []  # lobby fills via /api/tv/join
        g["created_by"] = 0
        rooms[code] = {"game": "flip7",
                       "created": time.time() if now is None else now,
                       "flip7": g, "tokens": {}, "events": []}
        return code, None
    used = {_tv_chat_id(r) for r in rooms.values()}
    while True:
        chat_id = TV_CHAT_ID_BASE + secrets.randbelow(
            TV_CHAT_ID_LIMIT - TV_CHAT_ID_BASE)
        if chat_id not in used:
            break
    g = GAME_MAKERS[spec.key](chat_id, 0, "")
    g["players"] = []  # lobby fills via /api/tv/join, not a creator
    g["created_by"] = 0
    g["chat_type"] = "private"
    rooms[code] = {"game": spec.key,
                   "created": time.time() if now is None else now,
                   "chat_id": chat_id, "g": g,
                   "tokens": {}, "events": []}
    return code, None


def _tv_me_index(room, token):
    """Player index for a token, or None (spectator / bad token —
    deliberately indistinguishable, no error leak)."""
    if not token or not isinstance(token, str):
        return None
    pid = room.get("tokens", {}).get(token)
    if pid is None:
        return None
    g = _tv_game(room)
    return next((i for i, p in enumerate(g["players"])
                 if p["user_id"] == pid), None)


def _tv_waiting(key, g, board, actor):
    """Who the room is waiting on, normalised for the TV/phone
    shell (Albert, 2026-12-24: unmissable on the phone, big on
    the TV, pending card large).  None in lobby/finished.  Flip 7
    exposes the card being waited on: a pending action choice
    (Freeze/Flip Three/Steal/...) or a forced Flip Three/Four run.
    Generic games expose their public pending prompt when the
    board carries one; otherwise just the actor.  Everything here
    is already public in the spectator board -- no private info."""
    players = g.get("players") or []
    phase = str(board.get("phase") or "")
    if not players or phase == "lobby" or phase.endswith("_end") \
            or phase in ("won", "lost", "finished", "over"):
        return None
    if key == "games":
        pa = board.get("pending_action")
        if pa:
            return {"actor": actor, "kind": "choice",
                    "card": pa.get("action"),
                    "step": pa.get("step") or "target"}
        flip3 = board.get("flip3")
        if flip3:
            revenge = board.get("mode") == "revenge"
            return {"actor": flip3.get("target_index"),
                    "kind": "flip",
                    "card": "Flip Four!" if revenge else "Flip Three",
                    "remaining": flip3.get("remaining")}
    if actor is None:
        return None
    pend = board.get("pending")
    if isinstance(pend, dict) and pend.get("prompt"):
        return {"actor": actor, "kind": "choice",
                "label": str(pend["prompt"])[:120]}
    return {"actor": actor, "kind": "turn"}


def tv_board(state, code, token=None):
    """Board for a TV room, or None if the room is unknown.
    Spectator (no/bad token) gets board_json(g, None) — public
    info only; a seated phone gets its own view.  Plus room
    facts: code, game, viewer's seat ("me"), events, caps.
    Safe with 0 players (several board_json fns assume a seat)."""
    room = _tv_room(state, code)
    if room is None:
        return None
    key = _tv_key(room)
    spec = GR.GAMES_BY_KEY[key]
    g = _tv_game(room)
    me = _tv_me_index(room, token)
    viewer_id = g["players"][me]["user_id"] if me is not None else None
    if key == "games" and not g["players"]:
        # _board_json assumes players[dealer_index] exists.
        board = {"chat_id": g["chat_id"], "phase": g["phase"],
                 "round": g["round"], "mode": g.get("mode", "classic"),
                 "created_by": g["created_by"], "is_player": False,
                 "dealer": None, "deck_count": len(g["deck"]),
                 "current_index": g["current_index"],
                 "winner_id": g["winner_id"], "players": [],
                 "flip3": None, "pending_action": None}
    elif not g["players"]:
        board = {"chat_id": _tv_chat_id(room),
                 "phase": g.get("phase", "lobby"), "players": [],
                 "is_player": False, "can_act": False, "actor": None}
    else:
        with _tv_registered(state, room):
            board = _tv_board_fn(key)(g, viewer_id)
    board = dict(board)
    board["room"] = code.strip().upper()
    board["game_key"] = key
    board["game_name"] = spec.name
    board["web_module"] = spec.web_module
    board["me"] = me
    board["is_player"] = me is not None
    if me is None and "can_act" in board:
        # A spectator must never be offered controls (some
        # board_json set can_act for an NPC actor for any viewer;
        # NPCs autoplay server-side, nobody drives them by tap).
        board["can_act"] = False
    # Actor options can encode private info (The Crew/Res Arcana/
    # Reforest/Parks/7 Wonders Duel pending_options name the actor's
    # hand/pack/choices; Black Flag legal.defend narrows a hand).
    # Outside the lobby only the actor's own phone keeps them.
    # True actor first (turn_actor_idx: Flip 7 action chooser,
    # pending-choice overrides — current_index alone names the
    # wrong player during a Freeze/Steal choice), board fields as
    # fallback for phases it calls auto-resolving.
    _actor = turn_actor_idx(key, g) if g.get("players") else None
    if _actor is None:
        _actor = next((board.get(k) for k in ("actor", "current",
                                              "current_index")
                       if isinstance(board.get(k), int)), None)
    # Normalised actor for the TV header turn line (some boards
    # only carry current/current_index — Yahtzee's turn lived in
    # the inner h1, hidden in TV views for one-title-only).
    board["tv_actor"] = _actor
    board["tv_waiting"] = _tv_waiting(key, g, board, _actor)
    if board.get("phase") != "lobby" and (me is None or me != _actor):
        for _k in ("pending_options", "options"):
            if isinstance(board.get(_k), list):
                board[_k] = []
        if isinstance(board.get("legal"), dict):
            board["legal"] = {}
        if key == "reforest":
            board["ctx"] = None
    if me is None and "you" in board:
        board["you"] = None
    if key == "games":
        board["dealer_index"] = (g["dealer_index"]
                                 if g["players"] else None)
    board["events"] = list(room.get("events", []))[-12:]
    board["min_players"] = TV_MIN_PLAYERS.get(key,
                                              spec.min_players)
    board["max_players"] = spec.max_players
    board["join_open"] = (g.get("phase") == "lobby"
                          and len(g["players"]) < spec.max_players)
    return board


def _tv_clean_name(raw, taken):
    """Trimmed, control-char-free, <=24 chars, unique in the room
    ("Sam", "Sam 2", ...).  None if nothing usable remains.  The
    name is stored raw (minus controls); clients escape on render."""
    if not isinstance(raw, str):
        return None
    name = " ".join(raw.split())
    name = "".join(ch for ch in name if ch.isprintable()).strip()[:24].strip()
    if not name:
        return None
    if name.lower() not in taken:
        return name
    for n in range(2, 100):
        suffix = f" {n}"
        cand = name[:24 - len(suffix)].rstrip() + suffix
        if cand.lower() not in taken:
            return cand
    return None


def tv_join(state, code, raw_name):
    """Seat a phone player in a lobby.  Returns (resp, error):
    resp carries the identity token to store on the phone."""
    room = _tv_room(state, code)
    if room is None:
        return None, "room not found"
    key = _tv_key(room)
    spec = GR.GAMES_BY_KEY[key]
    g = _tv_game(room)
    if g.get("phase") != "lobby":
        return None, "game already started"
    if len(g["players"]) >= spec.max_players:
        return None, "room is full"
    taken = {p["name"].lower() for p in g["players"]}
    name = _tv_clean_name(raw_name, taken)
    if name is None:
        return None, "enter a name (1-24 characters)"
    used = {p["user_id"] for p in g["players"]}
    while True:
        # Synthetic ids far above Telegram user ids, never negative
        # (negative means NPC to load_state/autoplay).
        pid = 10 ** 12 + secrets.randbelow(10 ** 12)
        if pid not in used:
            break
    token = secrets.token_urlsafe(24)
    first = not g["players"]
    g["players"].append(PLAYER_MAKERS[key](pid, name))
    if first or g.get("created_by") in (0, None):
        # First joiner is the creator: creator-gated lobby options
        # (Altay seafarers, expansion toggles) work from their phone.
        g["created_by"] = pid
    room.setdefault("tokens", {})[token] = pid
    room.setdefault("events", []).append(f"🙋 {name} joined.")
    return {"token": token, "player_id": pid, "name": name}, None


def _tv_render(g, events, plain=False):
    """Render sink for Flip 7 TV moves: exactly render()'s state
    advancement (deal the round, autoplay NPCs) with no Telegram
    send.  Generic games render through their own render fn,
    whose sends no-op on the TV chat id."""
    if g["phase"] == "dealing":
        advance(g, events)
    flip7_autoplay_npcs(g, events)


def tv_move(state, code, token, action=None, target_index=None,
            body=None, replay=None):
    """One phone player's move.  Only the token's own seat may
    act; turn/chooser validation is the game's api_move, exactly
    as the Mini App.  body carries the Mini App move payload for
    generic games; Flip 7 keeps action/target_index.
    Returns (events, error_or_None)."""
    room = _tv_room(state, code)
    if room is None:
        return [], "room not found"
    me = _tv_me_index(room, token)
    if me is None:
        return [], "not seated in this room"
    key = _tv_key(room)
    g = _tv_game(room)
    pid = g["players"][me]["user_id"]
    body = dict(body or {})
    action = action or body.get("action")
    if key == "games":
        if action not in TV_ACTIONS:
            return [], "unknown action"
        if action == "rematch":
            events, err = rematch_game(state, "games", g["chat_id"],
                                       pid, game=g, render=False)
        else:
            events, err = _flip7_move(g, pid, action, target_index,
                                      render_fn=_tv_render)
    else:
        if action == "join":
            # Already seated via the QR join; the Mini App lobby
            # Join button is a no-op for a seated phone.
            return [], None
        if action in ("npc", "join_npc"):
            # Uniform NPC add even where the game's api_move has
            # no NPC branch (Azul, Toy Battle, ...): the TV lobby
            # offers it so min-player games can fill seats.
            if g.get("phase") != "lobby":
                return [], "game already started"
            err = add_npc(key, g)
            if err:
                return [], err
            events = ["🤖 NPC joined - it plays by itself!"]
            RENDERERS[key](g, list(events))
        else:
            # Strip transport/identity fields: the seat is the
            # token's, init_data is a shim fake and must never be
            # read for a name or identity.
            for field in ("init_data", "chat_id", "room", "token"):
                body.pop(field, None)
            body["action"] = action
            try:
                with _tv_registered(state, room):
                    events, err = _tv_api_move_fn(key)(
                        state, _tv_chat_id(room), pid, body,
                        replay=replay)
            except Exception as exc:  # never drop the connection
                print(f"TV move {key}/{action} failed: {exc!r}",
                      file=sys.stderr)
                return [], "move failed - try again"
    if not err and events:
        room.setdefault("events", []).extend(events)
        del room["events"][:-40]
    return events, err


_TV_QR_URL = re.compile(r"^https?://[^/\s]+/tv\?room=[A-Z2-9]{5}$")


def tv_qr_svg(url):
    """QR SVG for a TV join URL, or None if the URL is not one.
    The page builds the URL from location.origin, so the server
    only ever encodes its own /tv?room=CODE shape — this is not an
    open QR-generation service."""
    if not isinstance(url, str) or not _TV_QR_URL.match(url):
        return None
    return QR.svg(url)

def rg_board_json(g, viewer_id=None):
    """Regicide board; only the viewer's own hand is included (private hands)."""
    _actor = (g.get("jester_player", g["current_index"])
              if g["phase"] == "jester_next" else g["current_index"])
    if g["phase"] in ("playing", "discard", "jester_next") and _is_npc(g["players"][_actor]):
        rg_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _rg_board_json(g, viewer_id)


def _rg_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    rg_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    is_player = me is not None
    next_rank = g["castle"][-1]["rank"] if g["castle"] else None
    next_suits = sorted({c["suit"] for c in g["castle"] if c["rank"] == next_rank},
                        key="♠♥♦♣".find) if next_rank else []
    return {
        "chat_id": g["chat_id"], "phase": g["phase"], "kills": g["kills"],
        "current_index": g["current_index"], "created_by": g["created_by"],
        "jester_player": g.get("jester_player"),
        "is_player": is_player,
        "tavern_count": len(g["tavern"]), "castle_count": len(g["castle"]),
        "discard_count": len(g["discard"]),
        "enemy": g["enemy"], "enemy_damage": g["enemy_damage"],
        "spade_shield": g["spade_shield"], "effective_attack": R.effective_attack(g) if g["enemy"] else 0,
        "immune_off": g["immune_off"], "discard_needed": g.get("discard_needed"),
        "discard_total": g.get("discard_total"),
        "castle": [c["rank"] for c in reversed(g["castle"])],  # ranks only, next first - suits hidden
        "next_suits": next_suits,
        "played": g["played"],
        "players": [{"user_id": p["user_id"], "name": p["name"], "npc": bool(p.get("npc")), "hand_count": len(p["hand"])}
                    for p in g["players"]],
        "my_hand": me["hand"] if me else [],
        "hand_limit": R.hand_limit(g),
    }


def rg_api_move(state, chat_id, user_id, body, replay=None):
    g = rg_get(state, chat_id)
    if not g:
        return [], "no regicide game in that chat"
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    action = body.get("action")
    if action not in ("join", "start"):
        _ref = g.get("jester_player") if action == "jester_next" and g.get("jester_player") is not None else g["current_index"]
        idx = _actor_idx(g, user_id, _ref)
    ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= 4:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append({"user_id": user_id, "name": iu_name, "hand": []})
        ev.append("🙋 joined Regicide.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = R.start_game(g, ev)
        if err:
            return [], err
    elif idx is None:
        return [], "not in this game"
    elif action == "play":
        cards = [{"suit": c["suit"], "rank": c["rank"]} for c in body.get("cards", [])]
        removed, err = rg_take_cards(g, idx, cards)
        if err:
            return [], err
        err = R.play_cards(g, idx, removed, ev)
        if err:
            for r in removed:
                g["players"][idx]["hand"].append(r)
            return [], err
    elif action == "discard":
        cards = [{"suit": c["suit"], "rank": c["rank"]} for c in body.get("cards", [])]
        if not cards and g["players"][idx]["hand"]:
            return [], "select at least one card to discard"
        removed, err = rg_take_cards(g, idx, cards)
        if err:
            return [], err
        err = R.discard_cards(g, idx, removed, ev)
        if err:
            g["players"][idx]["hand"].extend(removed)
            return [], err
    elif action == "yield":
        err = R.yield_turn(g, idx, ev)
        if err:
            return [], err
    elif action == "jester_next":
        if g.get("jester_player") != idx:
            return [], "only the Jester player picks next"
        err = R.jester_next(g, int(body.get("target_index")), ev)
        if err:
            return [], err
    elif action == "rematch":
        ev, err = rematch_game(state, "regicide", chat_id, user_id)
        return ev, err
    else:
        return [], "unknown action"
    rg_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


def odin_board_json(g, viewer_id=None):
    """Odin board; only the viewer's own hand is included (private hands)."""
    _actor = g["pickup_player"] if g["phase"] == "pickup" else g["current_index"]
    if g["phase"] in ("playing", "pickup") and _is_npc(g["players"][_actor]):
        odin_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _odin_board_json(g, viewer_id)


def _odin_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    odin_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    return {
        "chat_id": g["chat_id"], "phase": g["phase"], "hand_no": g.get("hand_no", 0),
        "current_index": g["current_index"], "pickup_player": g.get("pickup_player"),
        "created_by": g["created_by"], "hand_starter": g.get("hand_starter", 0),
        "is_player": me is not None,
        "table": g["table"], "table_value": g.get("table_value"),
        "pending_play": g.get("pending_play", []),
        "passes": g.get("passes", 0),
        "deck_count": len(g["deck"]), "discard_count": len(g["discard"]),
        "winners": g.get("winners", []),
        "players": [{"user_id": p["user_id"], "name": p["name"], "npc": bool(p.get("npc")),
                     "hand_count": len(p["hand"]), "score": p["score"]}
                    for p in g["players"]],
        "my_hand": me["hand"] if me else [],
    }


def odin_api_move(state, chat_id, user_id, body, replay=None):
    g = odin_get(state, chat_id)
    if not g:
        return [], "no odin game in that chat"
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    action = body.get("action")
    if action not in ("join", "start"):
        _ref = g["pickup_player"] if action == "pickup" and g.get("pickup_player") is not None else g["current_index"]
        idx = _actor_idx(g, user_id, _ref)
    ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= 6:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append({"user_id": user_id, "name": iu_name, "hand": [], "score": O.START_SCORE})
        ev.append("🙋 joined Odin.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = O.start_game(g, ev)
        if err:
            return [], err
    elif idx is None:
        return [], "not in this game"
    elif action == "play":
        raw = body.get("cards", [])
        if not isinstance(raw, list) or any(
                not isinstance(c, dict) or c.get("suit") not in O.SUITS
                or not str(c.get("rank", "")).isdigit() for c in raw):
            return [], "bad cards"
        cards = [{"suit": c["suit"], "rank": int(c["rank"])} for c in raw]
        removed, err = odin_take_cards(g, idx, cards)
        if err:
            return [], err
        err = O.play_cards(g, idx, removed, ev)
        if err:
            g["players"][idx]["hand"].extend(removed)
            return [], err
    elif action == "pass":
        err = O.pass_turn(g, idx, ev)
        if err:
            return [], err
    elif action == "pickup":
        c = body.get("card") or {}
        if c.get("suit") not in O.SUITS or not str(c.get("rank", "")).isdigit():
            return [], "bad card"
        err = O.choose_pickup(g, idx, {"suit": c["suit"], "rank": int(c["rank"])}, ev)
        if err:
            return [], err
    elif action == "rematch":
        ev, err = rematch_game(state, "odin", chat_id, user_id)
        return ev, err
    else:
        return [], "unknown action"
    odin_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


def leaves_board_json(g, viewer_id=None):
    if g.get("phase") == "playing" and g["players"][g["current_index"]].get("npc"):
        leaves_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return LEAVES_MODULE.board_json(g, viewer_id)


def leaves_api_move(state, chat_id, user_id, body, replay=None):
    g = leaves_get(state, chat_id)
    if not g:
        return [], "no 13 leaves game in that chat"
    action = body.get("action")
    if action == "rematch":
        return rematch_game(state, "leaves", chat_id, user_id)
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if any(p["user_id"] == user_id for p in g["players"]):
            return [], None
        if len(g["players"]) >= GR.GAMES_BY_KEY["leaves"].max_players:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(LEAVES_MODULE.new_player(user_id, iu_name))
        leaves_render(g, ["🙋 joined."])
        return ["🙋 joined."], None
    if action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        ev = []
        err = LEAVES_MODULE.start_game(g, ev)
        if err:
            return [], err
        leaves_render(g, ev, replay=replay, viewer_id=user_id)
        return ev, None
    idx = _actor_idx(g, user_id, g.get("current_index", 0))
    if idx is None:
        return [], "not in this game"
    ev = []
    err = LEAVES_MODULE.apply_action(g, idx, action, body, ev)
    if err:
        return [], err
    leaves_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None

def lsd_board_json(g, viewer_id=None):
    """LSD board; Demon hands are private (only counts are public)."""
    _actor = D.actor_index(g)
    if _actor is not None and g["players"][_actor].get("npc"):
        lsd_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _lsd_board_json(g, viewer_id)


def _lsd_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    lsd_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    pend = g.get("pending")
    pend_out = None
    if pend:
        # Whitelist: raw pend carries private look-at data (rosemary
        # top-3, gross_book deck order). Options only for the chooser
        # (or a seated viewer driving an NPC chooser).
        chooser = g["players"][pend["player"]] if 0 <= pend.get("player", -1) < len(g["players"]) else {}
        pend_out = {"kind": pend.get("kind"), "player": pend.get("player"),
                    "name": pend.get("name"),
                    "options_detail": (lsd_pending_options(g)
                                       if me is not None and (chooser.get("user_id") == viewer_id
                                                              or chooser.get("npc")) else [])}
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "current_index": g["current_index"], "created_by": g["created_by"],
        "is_player": me is not None,
        "market": g["market"], "supply": g["supply"],
        "dice": g.get("dice"), "last_total": g.get("last_total"),
        "turn": g.get("turn"), "pending": pend_out,
        "winner": g.get("winner"),
        "players": [{"user_id": p["user_id"], "name": p["name"], "npc": bool(p.get("npc")), "souls": p["souls"],
                     "candle": p["candle"], "in_play": p["in_play"], "demons": p["demons"],
                     "demon_hand_count": len(p["demon_hand"])} for p in g["players"]],
        "my_demon_hand": me["demon_hand"] if me else [],
    }


def lsd_api_move(state, chat_id, user_id, body, replay=None):
    g = lsd_get(state, chat_id)
    if not g:
        return [], "no summon demons game in that chat"
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    action = body.get("action")
    if action not in ("join", "start"):
        _ref = g["pending"]["player"] if g.get("pending") else g["current_index"]
        idx = _actor_idx(g, user_id, _ref)
    ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= 5:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append({"user_id": user_id, "name": iu_name, "souls": 5,
                             "candle": None, "in_play": [], "demons": [], "demon_hand": []})
        ev.append("🙋 joined Let's Summon Demons.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = D.start_game(g, ev)
        if err:
            return [], err
    elif idx is None:
        return [], "not in this game"
    elif action == "roll":
        err = D.roll_dice(g, idx, ev)
        if err:
            return [], err
    elif action == "buy":
        err = D.buy_card(g, idx, int(body.get("market_iid", 0)), ev)
        if err:
            return [], err
    elif action == "summon":
        sac = body.get("sacrifice") or []
        err = D.summon(g, idx, [int(x) for x in sac], int(body.get("demon_iid", 0)), ev)
        if err:
            return [], err
    elif action == "end":
        if g["pending"]:
            return [], "resolve the pending choice first"
        if idx != g["current_index"]:
            return [], "not your turn"
        if not g["turn"]["rolled"]:
            return [], "you must roll the dice first"
        D.end_turn(g, ev)
    elif action == "choice":
        err = D.apply_choice(g, idx, body.get("choice"), ev)
        if err:
            return [], err
    elif action == "rematch":
        ev, err = rematch_game(state, "lsd", chat_id, user_id)
        return ev, err
    else:
        return [], "unknown action"
    lsd_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


def spots_board_json(g, viewer_id=None):
    """Spots board. Dogs/yards are public; is_player gates actions."""
    _actor = g["pending"]["player"] if g.get("pending") else g["current_index"]
    if g["phase"] == "playing" and g["players"][_actor].get("npc"):
        spots_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _spots_board_json(g, viewer_id)


def _spots_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    spots_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    pend = g.get("pending")
    pend_out = None
    if pend:
        pend_out = {"kind": pend["kind"], "player": pend["player"],
                    "options_detail": spots_pending_options(g)}
    trick = None
    if g.get("trick"):
        t = g["trick"]
        trick = {"tile": t["tile"], "dice": t.get("dice", [])}
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "current_index": g["current_index"], "created_by": g["created_by"],
        "is_player": me is not None,
        "tiles": g["tiles"], "dice_supply": g["dice_supply"],
        "treat_supply": g["treat_supply"], "trick": trick,
        "last_roll": g.get("last_roll"),
        "pending": pend_out, "winner": g.get("winner"),
        "players": [{"user_id": p["user_id"], "name": p["name"], "npc": bool(p.get("npc")), "treats": p["treats"],
                     "yard": p["yard"], "dogs": p["dogs"], "scored": p["scored"]}
                    for p in g["players"]],
    }


def spots_api_move(state, chat_id, user_id, body, replay=None):
    g = spots_get(state, chat_id)
    if not g:
        return [], "no spots game in that chat"
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    action = body.get("action")
    if action not in ("join", "start"):
        _ref = g["pending"]["player"] if g.get("pending") else g["current_index"]
        idx = _actor_idx(g, user_id, _ref)
    ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= 4:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append({"user_id": user_id, "name": iu_name, "dogs": [],
                             "scored": [], "yard": [], "treats": 1})
        ev.append("🙋 joined Spots.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = SP.start_game(g, ev)
        if err:
            return [], err
    elif action == "score":
        if idx is None:
            return [], "not in this game"
        err = SP.score_action(g, idx, ev)
        if err:
            return [], err
    elif action == "trick":
        if idx is None:
            return [], "not in this game"
        err = SP.choose_trick(g, idx, str(body.get("tile", "")), ev)
        if err:
            return [], err
    elif action == "place":
        if idx is None:
            return [], "not in this game"
        tgt = body.get("target") or []
        if not tgt:
            return [], "bad target"
        if tgt[0] == "yard":
            target = ("yard",)
        else:
            target = ("dog", int(tgt[1]), int(tgt[2]))
        err = SP.do_place(g, idx, int(body.get("die_pos", 0)), target, ev)
        if err:
            return [], err
    elif action == "reroll":
        if idx is None:
            return [], "not in this game"
        err = SP.do_reroll(g, idx, body.get("indices"), ev)
        if err:
            return [], err
    elif action == "choice":
        err = SP.apply_choice(g, idx, body.get("choice"), ev)
        if err:
            return [], err
    elif action == "rematch":
        ev, err = rematch_game(state, "spots", chat_id, user_id)
        return ev, err
    else:
        return [], "unknown action"
    spots_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


def yahtzee_board_json(g, viewer_id=None):
    """Yahtzee board; all scorecards are public."""
    if g["phase"] == "playing" and _is_npc(g["players"][g["current_index"]]):
        yahtzee_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _yahtzee_board_json(g, viewer_id)


def _yahtzee_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the current player IS the NPC, so the unstick
    in yahtzee_board_json would re-enter autoplay. Scores are copied:
    a frame must not change when later actions fill more boxes."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    t = g.get("turn")
    turn_out = None
    dice_scores = None
    if t:
        turn_out = {"rolls": t["rolls"], "dice": list(t["dice"]),
                    "keep": list(t["keep"]), "current_index": g["current_index"]}
        if t["dice"]:
            dice_scores = {key: Y.score_for(key, t["dice"]) for key, _ in Y.CATEGORIES}
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "current_index": g["current_index"], "created_by": g["created_by"],
        "is_player": me is not None,
        "turn": turn_out, "dice_scores": dice_scores,
        "winner_id": g.get("winner_id"), "winners": g.get("winners", []),
        "categories": [{"key": k, "label": lbl} for k, lbl in Y.CATEGORIES],
        "players": [{"user_id": p["user_id"], "name": p["name"], "npc": bool(p.get("npc")),
                     "scores": dict(p["scores"]), "yahtzee_bonus": p.get("yahtzee_bonus", 0),
                     "total": Y.total_score(p), "filled": Y.filled_count(p)}
                    for p in g["players"]],
    }


def _yahtzee_keep(body):
    keep = body.get("keep")
    if keep is None:
        return [False] * Y.DICE_COUNT
    if isinstance(keep, list) and all(isinstance(x, bool) for x in keep):
        return list(keep) if len(keep) == Y.DICE_COUNT else None
    if isinstance(keep, list):
        out = [False] * Y.DICE_COUNT
        for x in keep:
            try:
                i = int(x)
            except (TypeError, ValueError):
                return None
            if 0 <= i < Y.DICE_COUNT:
                out[i] = True
        return out
    return None


def yahtzee_api_move(state, chat_id, user_id, body, replay=None):
    g = yahtzee_get(state, chat_id)
    if not g:
        return [], "no yahtzee game in that chat"
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    action = body.get("action")
    if action not in ("join", "start"):
        idx = _actor_idx(g, user_id, g["current_index"])
    ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= Y.MAX_PLAYERS:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(Y.new_player(user_id, iu_name))
        ev.append("🙋 joined Yahtzee.")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = Y.start_game(g, ev)
        if err:
            return [], err
    elif action == "roll":
        if idx is None:
            return [], "not in this game"
        keep = _yahtzee_keep(body)
        if keep is None:
            return [], "bad keep selection"
        err = Y.roll_dice(g, idx, keep, ev)
        if err:
            return [], err
    elif action == "score":
        if idx is None:
            return [], "not in this game"
        err = Y.score_category(g, idx, str(body.get("category", "")), ev)
        if err:
            return [], err
    elif action == "rematch":
        ev, err = rematch_game(state, "yahtzee", chat_id, user_id)
        return ev, err
    else:
        return [], "unknown action"
    yahtzee_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


def tornado_board_json(g, viewer_id=None):
    """Tornado Splash board; only the viewer's own hand is included."""
    _picker = (g["picking_order"][g["picking_index"]]
               if g["phase"] == "picking" and g["picking_order"] else None)
    _cur = g["turn_order"][g["current_index"]] if g["turn_order"] else None
    _actor = _picker if _picker is not None else _cur
    if _actor is not None and g["phase"] in ("picking", "playing") \
            and g["players"][_actor].get("npc"):
        tornado_render(g, [])  # FB-0302: unstick an NPC turn on poll
    return _tornado_board_json(g, viewer_id)


def _tornado_board_json(g, viewer_id=None):
    """Pure board snapshot, no NPC unstick - replay frames are taken
    mid-autoplay, when the actor IS the NPC, so the unstick in
    tornado_board_json would re-enter autoplay."""
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    my_idx = g["players"].index(me) if me else None
    c = TS.course(g)
    cur = g["turn_order"][g["current_index"]] if g["turn_order"] else None
    picker = (g["picking_order"][g["picking_index"]]
              if g["phase"] == "picking" and g["picking_order"] else None)
    return {
        "chat_id": g["chat_id"], "phase": g["phase"], "gp": g["gp"],
        "race_number": g["race_number"], "total_races": TS.total_races(g),
        "round": g["round"], "created_by": g["created_by"],
        "is_player": me is not None, "my_index": my_idx,
        "current_index": cur, "picker_index": picker,
        "picking_order": list(g["picking_order"]),
        "course": {"name": c["name"], "length": c["length"],
                   "checkpoints": [{"space": cp, "dir": d}
                                   for cp, d in c["checkpoints"]]},
        "winner_id": g.get("winner_id"), "winners": g.get("winners", []),
        "finish_order": list(g["finish_order"]),
        "rank_order": TS.compute_ranks(g),
        "boats": [{"index": i, "name": b["name"], "type": b["type"],
                   "speed": b["speed"], "handling": b["handling"],
                   "weight": b["weight"]} for i, b in enumerate(TS.BOATS)],
        "players": [{"user_id": p["user_id"], "name": p["name"],
                     "npc": bool(p.get("npc")),
                     "boat": p["boat"],
                     "boat_name": (TS.BOATS[p["boat"]]["name"]
                                   if p["boat"] is not None else None),
                     "pos": p["pos"], "finished": p["finished"],
                     "finish_rank": p["finish_rank"], "points": p["points"],
                     "boost_used": p["boost_used"],
                     "hand_count": len(p["hand"])} for p in g["players"]],
        "my_hand": [dict(card) for card in me["hand"]] if me else [],
        "my_max_move": TS.max_move(g, my_idx) if my_idx is not None else None,
        "my_boost_available": bool(my_idx is not None
                                   and not g["players"][my_idx]["boost_used"]),
        "max_players": TS.MAX_PLAYERS,
        # FB-0168: the Mini App lobby shows its own 🤖 Add NPC button.
        "can_add_npc": can_add_npc("tornado", g),
    }


def _tornado_ints(raw):
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("not a list")
    return [int(x) for x in raw]


def tornado_api_move(state, chat_id, user_id, body, replay=None):
    g = tornado_get(state, chat_id)
    if not g:
        return [], "no tornado game in that chat"
    idx = next((i for i, p in enumerate(g["players"]) if p["user_id"] == user_id), None)
    action = body.get("action")
    if action in ("play", "wait") and idx is None and g["turn_order"]:
        idx = _actor_idx(g, user_id, g["turn_order"][g["current_index"]])
    ev = []
    if action == "join":
        if g["phase"] != "lobby":
            return [], "game already started"
        if idx is not None:
            return ev, None
        if len(g["players"]) >= TS.MAX_PLAYERS:
            return [], "full"
        iu_name = (init_user(body.get("init_data", "")) or (None, "Player"))[1]
        g["players"].append(TS.new_player(user_id, iu_name))
        ev.append("🙋 joined Tornado Splash.")
    elif action == "join_npc":
        # FB-0168: add an NPC from the Mini App lobby, like the chat lobby.
        if g["phase"] != "lobby":
            return [], "game already started"
        err = add_npc("tornado", g)
        if err:
            return [], err
        ev.append("🤖 NPC joined — it plays by itself!")
    elif action == "start":
        if g["phase"] != "lobby":
            return [], "already started"
        err = TS.start_picking(g, ev, gp=bool(body.get("gp")))
        if err:
            return [], err
    elif action == "pick":
        if idx is None:
            return [], "not in this game"
        try:
            boat = int(body.get("boat"))
        except (TypeError, ValueError):
            return [], "no such boat"
        err = TS.pick_boat(g, idx, boat, ev)
        if err:
            return [], err
    elif action == "auto":
        err = TS.auto_assign_boats(g, ev)
        if err:
            return [], err
    elif action == "play":
        if idx is None:
            return [], "not in this game"
        try:
            cards = _tornado_ints(body.get("cards"))
        except (TypeError, ValueError):
            return [], "bad card selection"
        err = TS.do_play(g, idx, cards, boost=bool(body.get("boost")), events=ev)
        if err:
            return [], err
    elif action == "wait":
        if idx is None:
            return [], "not in this game"
        try:
            disc = _tornado_ints(body.get("discard"))
        except (TypeError, ValueError):
            return [], "bad card selection"
        err = TS.do_wait(g, idx, discard=disc, events=ev)
        if err:
            return [], err
    elif action == "next":
        err = TS.next_race(g, user_id, ev)
        if err:
            return [], err
    elif action == "rematch":
        ev, err = rematch_game(state, "tornado", chat_id, user_id)
        return ev, err
    else:
        return [], "unknown action"
    # FB-0169: the NPC plays by itself — resolve its turns now so the
    # Mini App (and the chat board) only ever waits on a human.
    # (Render autoplays; replay ticks snapshot inside it.)
    tornado_render(g, ev, replay=replay, viewer_id=user_id)
    return ev, None


def start_web_server(state):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json", cache="no-store"):
            b = body if isinstance(body, bytes) else json.dumps(body).encode()
            # 2026-12-24: the shared HTML is 242 KB (198 KB inline CSS
            # for 47 games) and was served raw -- at 1.6 Mbps that alone
            # is ~1.2 s of the cold open.  Gzip text bodies when the
            # client accepts it (Cloudflare may already compress at the
            # edge; doing it here guarantees it and CF passes it on).
            gz = (len(b) > 512
                  and ctype.split(";")[0] in (
                      "text/html", "text/javascript", "text/css",
                      "application/json", "image/svg+xml")
                  and "gzip" in self.headers.get("Accept-Encoding", ""))
            if gz:
                b = gzip.compress(b, compresslevel=6)
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Access-Control-Allow-Origin", "*")
            # HTML stays no-store (it is the version manifest); JS/CSS
            # URLs carry ?v= stamps, so callers pass immutable cache
            # for those and a new version is simply a new URL.
            self.send_header("Cache-Control", cache)
            if gz:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _asset_cache(self, path, query):
            """Cache policy for a static asset URL.  Versioned JS/CSS
            (?v=N) never changes under that URL -> immutable for a
            year.  Images/fonts get a week (same as the explicit
            image routes).  Anything else stays no-store."""
            if path.endswith((".js", ".css")) and "v=" in query:
                return "public, max-age=31536000, immutable"
            if path.endswith((".png", ".jpg", ".jpeg", ".webp",
                              ".svg", ".woff", ".woff2")):
                return "public, max-age=604800"
            return "no-store"

        def do_OPTIONS(self):
            self._send(204, b"")

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path in HEALTH_PATHS:
                return self._send(200, {"ok": True, "version": WEB_VER,
                                        "games": len(GR.GAME_KEYS)})
            if u.path == "/api/guide":
                key = urllib.parse.parse_qs(u.query).get("key", [""])[0]
                payload = guide_payload(key)
                return self._send(200 if payload else 404,
                                  payload or {"ok": False, "error": "unknown game"})
            if u.path in ("/", "/flip7.html"):
                return self._send(200, open(HTML_PATH, "rb").read(), "text/html")
            if u.path in ("/tv", "/tv.html"):
                # FB-0358 TV mode: plain browser, no Telegram initData.
                return self._send(200, open(TV_HTML_PATH, "rb").read(),
                                  "text/html")
            if u.path == "/assets/tv/scripts/tv.js":
                return self._send(200, open(TV_JS_PATH, "rb").read(),
                                  "text/javascript",
                                  cache=self._asset_cache(u.path, u.query))
            if u.path == "/api/tv/games":
                return self._send(200, {"ok": True,
                                        "games": tv_games_payload()})
            if u.path == "/api/tv/game":
                q = urllib.parse.parse_qs(u.query)
                with STATE_LOCK:
                    board = tv_board(state, q.get("room", [""])[0],
                                     q.get("token", [""])[0] or None)
                if board is None:
                    return self._send(404, {"ok": False,
                                            "error": "room not found"})
                # "game"/"games" aliases: the Mini App shim in
                # flip7.html feeds this payload to loaders that
                # expect the /api/<game>/game|mygames shapes.
                return self._send(200, {
                    "ok": True, "room": board["room"],
                    "me": board["me"], "board": board, "game": board,
                    "games": [board] if board["me"] is not None
                    else []})
            if u.path == "/api/tv/qr":
                q = urllib.parse.parse_qs(u.query)
                svg = tv_qr_svg(q.get("u", [""])[0])
                if svg is None:
                    return self._send(400, {"ok": False,
                                            "error": "bad join url"})
                return self._send(200, svg.encode(), "image/svg+xml")
            if u.path in GAME_JS_FILES:
                return self._send(200, open(GAME_JS_FILES[u.path], "rb").read(),
                                  "text/javascript",
                                  cache=self._asset_cache(u.path, u.query))
            if u.path == "/assets/castlecombo/scripts/castlecombo-faces.js":
                p = os.path.join(ASSETS_DIR, "castlecombo", "scripts", "castlecombo-faces.js")
                return self._send(200, open(p, "rb").read(), "text/javascript",
                                  cache=self._asset_cache(u.path, u.query))
            if u.path == "/assets/castlecombo/images/castlecombo-messenger.png":
                p = os.path.join(ASSETS_DIR, "castlecombo", "images", "castlecombo-messenger.png")
                return self._send(200, open(p, "rb").read(), "image/png", cache="public, max-age=604800")
            if u.path.startswith("/assets/castlecombo/images/cc-icons/") and u.path.endswith((".png", ".woff", ".jpg")):
                p = os.path.join(ASSETS_DIR, "castlecombo", "images", "cc-icons",
                                 os.path.basename(u.path))
                if os.path.exists(p):
                    ctype = ("font/woff" if u.path.endswith(".woff")
                             else "image/jpeg" if u.path.endswith(".jpg")
                             else "image/png")
                    return self._send(200, open(p, "rb").read(), ctype, cache="public, max-age=604800")
                return self._send(404, {"ok": False})
            if u.path in ("/assets/spots/images/spots-dogs.webp",
                          "/assets/spots/images/spots-dogs-scored.webp"):
                p = os.path.join(ASSETS_DIR, "spots", "images", os.path.basename(u.path))
                return self._send(200, open(p, "rb").read(), "image/webp", cache="public, max-age=604800")
            if u.path == "/assets/spots/images/treat.png":
                p = os.path.join(ASSETS_DIR, "spots", "images", "treat.png")
                return self._send(200, open(p, "rb").read(), "image/png", cache="public, max-age=604800")
            if u.path == "/assets/spots/images/spots-dice.png":
                p = os.path.join(ASSETS_DIR, "spots", "images", "spots-dice.png")
                return self._send(200, open(p, "rb").read(), "image/png", cache="public, max-age=604800")
            if u.path.startswith("/assets/spots/images/spots_dice/") and u.path.endswith(".png"):
                p = os.path.join(ASSETS_DIR, "spots", "images", "spots_dice", os.path.basename(u.path))
                if os.path.exists(p):
                    return self._send(200, open(p, "rb").read(), "image/png", cache="public, max-age=604800")
                return self._send(404, {"ok": False})
            if u.path == "/assets/spots/images/spots-yards.webp":
                p = os.path.join(ASSETS_DIR, "spots", "images", "spots-yards.webp")
                return self._send(200, open(p, "rb").read(), "image/webp", cache="public, max-age=604800")
            if u.path.startswith("/assets/spots/images/spots_tiles/") and u.path.endswith(".jpg"):
                p = os.path.join(ASSETS_DIR, "spots", "images", "spots_tiles", os.path.basename(u.path))
                if os.path.exists(p):
                    return self._send(200, open(p, "rb").read(), "image/jpeg", cache="no-store")
                return self._send(404, {"ok": False})
            if u.path.startswith("/assets/lsd/images/lsd_cards/") and u.path.endswith(".jpg"):
                p = os.path.join(ASSETS_DIR, "lsd", "images", "lsd_cards", os.path.basename(u.path))
                if os.path.exists(p):
                    return self._send(200, open(p, "rb").read(), "image/jpeg", cache="public, max-age=604800")
                return self._send(404, {"ok": False})
            if u.path == "/assets/flip7/images/flip7-revenge-cards.webp":
                p = os.path.join(ASSETS_DIR, "flip7", "images",
                                 "flip7-revenge-cards.webp")
                return self._send(200, open(p, "rb").read(), "image/webp", cache="public, max-age=604800")
            if u.path == "/assets/flip7/images/flip7-cards.webp":
                p = os.path.join(ASSETS_DIR, "flip7", "images", "flip7-cards.webp")
                return self._send(200, open(p, "rb").read(), "image/webp", cache="public, max-age=604800")
            if u.path == "/assets/regicide/images/regicide-cards.webp":
                p = os.path.join(ASSETS_DIR, "regicide", "images", "regicide-cards.webp")
                return self._send(200, open(p, "rb").read(), "image/webp", cache="public, max-age=604800")
            if u.path == "/assets/odin/images/odin-cards.webp":
                p = os.path.join(ASSETS_DIR, "odin", "images", "odin-cards.webp")
                return self._send(200, open(p, "rb").read(), "image/webp", cache="public, max-age=604800")
            if u.path == "/assets/leaves/images/13leaves.png":
                p = os.path.join(ASSETS_DIR, "leaves", "images", "13leaves.png")
                return self._send(200, open(p, "rb").read(), "image/png", cache="public, max-age=604800")
            if u.path.startswith("/assets/fliptoons/images/fliptoons/") and u.path.endswith(".webp"):
                p = os.path.join(ASSETS_DIR, "fliptoons", "images", "fliptoons", os.path.basename(u.path))
                if os.path.exists(p):
                    return self._send(200, open(p, "rb").read(), "image/webp", cache="public, max-age=604800")
                return self._send(404, {"ok": False})
            if u.path == "/assets/castlecombo/images/castlecombo-cards.webp":
                p = os.path.join(ASSETS_DIR, "castlecombo", "images", "castlecombo-cards.webp")
                return self._send(200, open(p, "rb").read(), "image/webp", cache="public, max-age=604800")
            if u.path in ("/assets/toybattle/images/toybattle-board.webp", "/assets/toybattle/images/toybattle-tiles.webp", "/assets/toybattle/images/toybattle-medals.webp",
                  "/assets/tokaidoduo/images/tokaidoduo-board.webp", "/assets/tokaidoduo/images/tokaidoduo-icons.webp",
                  "/assets/tokaidoduo/images/tokaidoduo-meeples.webp", "/assets/tokaidoduo/images/tokaidoduo-dice.webp",
                  "/assets/tokaidoduo/images/tokaidoduo-pboards.webp", "/assets/tokaidoduo/images/tokaidoduo-bg.webp",
                  "/assets/tokaidoduo/images/tokaidoduo-hotspring.webp", "/assets/tokaidoduo/images/tokaidoduo-waves.webp",
                  "/assets/tokaidoduo/images/tokaidoduo-commerce.webp", "/assets/tokaidoduo/images/tokaidoduo-paintings.webp",
                  "/assets/tokaidoduo/images/tokaidoduo-pieces.webp", "/assets/tokaidoduo/images/tokaidoduo-marchandise.webp",
                  "/assets/altay/images/altay-board.webp", "/assets/altay/images/altay-actions.webp",
                  "/assets/altay/images/altay-achievements.webp", "/assets/altay/images/altay-markers.webp",
                   "/assets/altay/images/altay-tokens.webp", "/assets/altay/images/altay-seafarers-actions.webp",
                   "/assets/altay/images/altay-seafarers-achievements.webp", "/assets/altay/images/altay-seafarers-tokens.webp",
                   "/assets/altay/images/altay-seafarers-ships.webp",
                   "/assets/blackflag/images/blackflag-cards.webp", "/assets/blackflag/images/blackflag-ships.webp",
                   "/assets/blackflag/images/blackflag-board.webp", "/assets/blackflag/images/blackflag-cardback.webp",
                    "/assets/rumblenation/images/rumblenation-board.webp", "/assets/rumblenation/images/rumblenation-cards.webp",
                    "/assets/rumblenation/images/rumblenation-dice.webp", "/assets/rumblenation/images/rumblenation-tokens.webp",
                    "/assets/fadenfroh/images/fadenfroh-fabric.webp", "/assets/fadenfroh/images/fadenfroh-starting.webp",
                    "/assets/fadenfroh/images/fadenfroh-scoring.webp", "/assets/fadenfroh/images/fadenfroh-threads.webp",
                    "/assets/fadenfroh/images/fadenfroh-needle.webp", "/assets/fadenfroh/images/fadenfroh-thimble.webp",
                    "/assets/fadenfroh/images/fadenfroh-round.webp", "/assets/fadenfroh/images/fadenfroh-marker.webp",
                    "/assets/popcorn/images/popcorn-board.webp",
                    "/assets/popcorn/images/popcorn-movies.webp", "/assets/popcorn/images/popcorn-theaters.webp",
                    "/assets/popcorn/images/popcorn-guests.webp", "/assets/popcorn/images/popcorn-boards.webp",
                    "/assets/popcorn/images/popcorn-awards.webp", "/assets/popcorn/images/popcorn-ads.webp",
                    "/assets/popcorn/images/popcorn-bg.webp",
                    "/assets/fugu/images/fugu-cards.webp",
                    "/assets/fugu/images/coral-icons.webp",
                    "/assets/fugu/images/score-icons.webp",
                    "/assets/fugu/images/victory-puff.webp",
                    "/assets/fugu/images/back-parallax.webp",
                    "/assets/fugu/images/front-parallax.webp"):
                p = os.path.join(ASSETS_DIR, u.path.lstrip("/").removeprefix("assets/"))

                if os.path.exists(p):
                    return self._send(200, open(p, "rb").read(), "image/webp",
                                      cache="public, max-age=604800")
                return self._send(404, {"ok": False})
            if u.path.startswith("/assets/tornado/images/tornado_cards/") and u.path.endswith((".png", ".jpg", ".jpeg")):
                _name = os.path.basename(u.path)
                _ext = os.path.splitext(_name)[1].lower()
                _ctype = "image/jpeg" if _ext in (".jpg", ".jpeg") else "image/png"
                p = os.path.join(ASSETS_DIR, "tornado", "images", "tornado_cards", _name)
                if os.path.exists(p):
                    return self._send(200, open(p, "rb").read(), _ctype, cache="public, max-age=604800")
                return self._send(404, {"ok": False})
            if u.path.startswith("/assets/artichokes/images/artichokes_cards/") and u.path.endswith((".jpg", ".jpeg")):
                _name = os.path.basename(u.path)
                _num = os.path.splitext(_name)[0]
                if _num.isdigit() and 0 <= int(_num) <= 16:
                    p = os.path.join(ASSETS_DIR, "artichokes", "images", "artichokes_cards", _name)
                    if os.path.exists(p):
                        return self._send(200, open(p, "rb").read(), "image/jpeg",
                                          cache="public, max-age=604800")
                return self._send(404, {"ok": False})
            if u.path.startswith("/assets/shared/images/cards/") and u.path.endswith(".svg"):
                p = os.path.join(ASSETS_DIR, u.path.lstrip("/").removeprefix("assets/"))
                if os.path.exists(p):
                    return self._send(200, open(p, "rb").read(), "image/svg+xml",
                                      cache="public, max-age=604800")
                return self._send(404, {"ok": False})
            if u.path == "/api/mygames":
                # No user_id entry: identity comes only from verified
                # Mini App initData; return only games you're a player in.
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [board_json(g, uid) for g in state["games"].values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/spots/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [spots_board_json(g, uid) for g in state.get("spots", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/spots/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = spots_get(state, chat_id)
                    if g and g.get("trick") and not g.get("pending"):
                        SP.advance(g, [])  # self-heal a stranded trick
                        save_state(state)
                    board = spots_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/yahtzee/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [yahtzee_board_json(g, uid) for g in state.get("yahtzee", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/yahtzee/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = yahtzee_get(state, chat_id)
                    board = yahtzee_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/tornado/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [tornado_board_json(g, uid) for g in state.get("tornado", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/tornado/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = tornado_get(state, chat_id)
                    board = tornado_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/fliptoons/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [fliptoons_board_json(g, uid) for g in state.get("fliptoons", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/fliptoons/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = fliptoons_get(state, chat_id)
                    board = fliptoons_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/castlecombo/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [castlecombo_board_json(g, uid) for g in state.get("castlecombo", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/castlecombo/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = castlecombo_get(state, chat_id)
                    board = castlecombo_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/artichokes/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [artichokes_board_json(g, uid) for g in state.get("artichokes", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/artichokes/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = artichokes_get(state, chat_id)
                    board = artichokes_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/azul/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [azul_board_json(g, uid) for g in state.get("azul", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/azul/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = azul_get(state, chat_id)
                    board = azul_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/toybattle/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [toybattle_board_json(g, uid) for g in state.get("toybattle", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/toybattle/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = toybattle_get(state, chat_id)
                    board = toybattle_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/altay/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [altay_board_json(g, uid) for g in state.get("altay", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/altay/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = altay_get(state, chat_id)
                    board = altay_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/blackflag/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [blackflag_board_json(g, uid) for g in state.get("blackflag", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/blackflag/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = blackflag_get(state, chat_id)
                    board = blackflag_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/rumblenation/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [rumblenation_board_json(g, uid) for g in state.get("rumblenation", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/rumblenation/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = rumblenation_get(state, chat_id)
                    board = rumblenation_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/fadenfroh/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [fadenfroh_board_json(g, uid) for g in state.get("fadenfroh", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/fadenfroh/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = fadenfroh_get(state, chat_id)
                    board = fadenfroh_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/popcorn/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [popcorn_board_json(g, uid) for g in state.get("popcorn", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/popcorn/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = popcorn_get(state, chat_id)
                    board = popcorn_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/fugu/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [fugu_board_json(g, uid) for g in state.get("fugu", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/fugu/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = fugu_get(state, chat_id)
                    board = fugu_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/harvest/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [harvest_board_json(g, uid) for g in state.get("harvest", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/harvest/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = harvest_get(state, chat_id)
                    board = harvest_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/rivervalleyglassworks/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [rvg_board_json(g, uid) for g in state.get("rivervalleyglassworks", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/rivervalleyglassworks/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = rvg_get(state, chat_id)
                    board = rvg_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})


            if u.path == "/api/knarr/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [knarr_board_json(g, uid) for g in state.get("knarr", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/knarr/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = knarr_get(state, chat_id)
                    board = knarr_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/agentavenue/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [agentavenue_board_json(g, uid) for g in state.get("agentavenue", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/agentavenue/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = agentavenue_get(state, chat_id)
                    board = agentavenue_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/solstis/demo":
                # No initData: seeded dummy board only (see
                # solstis_demo_board) -- never real state.
                return self._send(200, {"ok": True,
                                        "game": solstis_demo_board()})
            if u.path == "/api/solstis/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [solstis_board_json(g, uid) for g in state.get("solstis", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/solstis/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = solstis_get(state, chat_id)
                    board = solstis_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/coffeerush/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [coffeerush_board_json(g, uid) for g in state.get("coffeerush", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/coffeerush/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = coffeerush_get(state, chat_id)
                    board = coffeerush_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/pointsalad/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [pointsalad_board_json(g, uid) for g in state.get("pointsalad", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/pointsalad/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = pointsalad_get(state, chat_id)
                    board = pointsalad_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/forestshuffle/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [forestshuffle_board_json(g, uid) for g in state.get("forestshuffle", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/forestshuffle/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = forestshuffle_get(state, chat_id)
                    board = forestshuffle_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/thecrew/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [thecrew_board_json(g, uid) for g in state.get("thecrew", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/thecrew/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = thecrew_get(state, chat_id)
                    board = thecrew_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/biomos/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [biomos_board_json(g, uid) for g in state.get("biomos", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/biomos/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = biomos_get(state, chat_id)
                    board = biomos_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/carnuta/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [carnuta_board_json(g, uid) for g in state.get("carnuta", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/carnuta/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = carnuta_get(state, chat_id)
                    board = carnuta_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/wanderingtowers/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [wanderingtowers_board_json(g, uid) for g in state.get("wanderingtowers", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/wanderingtowers/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = wanderingtowers_get(state, chat_id)
                    board = wanderingtowers_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/resarcana/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [resarcana_board_json(g, uid) for g in state.get("resarcana", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/resarcana/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = resarcana_get(state, chat_id)
                    board = resarcana_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/seasaltpaper/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [seasaltpaper_board_json(g, uid) for g in state.get("seasaltpaper", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/seasaltpaper/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = seasaltpaper_get(state, chat_id)
                    board = seasaltpaper_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/reforest/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [reforest_board_json(g, uid) for g in state.get("reforest", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/reforest/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = reforest_get(state, chat_id)
                    board = reforest_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/harmonies/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = harmonies_mygames(state, uid)
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/harmonies/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = harmonies_get(state, chat_id)
                    board = harmonies_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/parks/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [parks_board_json(g, uid) for g in state.get("parks", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/parks/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = parks_get(state, chat_id)
                    board = parks_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/citadelsduel/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [citadelsduel_board_json(g, uid) for g in state.get("citadelsduel", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/citadelsduel/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = citadelsduel_get(state, chat_id)
                    board = citadelsduel_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/finca/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [finca_board_json(g, uid) for g in state.get("finca", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/finca/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = finca_get(state, chat_id)
                    board = finca_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/loveletter/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [loveletter_board_json(g, uid) for g in state.get("loveletter", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/loveletter/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = loveletter_get(state, chat_id)
                    board = loveletter_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/sevenwondersduel/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [sevenwondersduel_board_json(g, uid) for g in state.get("sevenwondersduel", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/sevenwondersduel/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = sevenwondersduel_get(state, chat_id)
                    board = sevenwondersduel_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/pixies/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [pixies_board_json(g, uid) for g in state.get("pixies", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/pixies/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = pixies_get(state, chat_id)
                    board = pixies_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/shallowsea/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = shallowsea_mygames(state, uid)
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/shallowsea/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = shallowsea_get(state, chat_id)
                    board = shallowsea_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/potionexplosion/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [potionexplosion_board_json(g, uid) for g in state.get("potionexplosion", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/potionexplosion/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = potionexplosion_get(state, chat_id)
                    board = potionexplosion_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/lodge/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [lodge_board_json(g, uid) for g in state.get("lodge", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/lodge/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = lodge_get(state, chat_id)
                    board = lodge_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/cafebaras/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [cafebaras_board_json(g, uid) for g in state.get("cafebaras", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/cafebaras/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = cafebaras_get(state, chat_id)
                    board = cafebaras_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/tokaidoduo/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [tokaidoduo_board_json(g, uid) for g in state.get("tokaidoduo", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/tokaidoduo/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = tokaidoduo_get(state, chat_id)
                    board = tokaidoduo_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/lsd/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [lsd_board_json(g, uid) for g in state.get("lsd", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/lsd/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = lsd_get(state, chat_id)
                    board = lsd_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/odin/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [odin_board_json(g, uid) for g in state.get("odin", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/odin/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = odin_get(state, chat_id)
                    board = odin_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})

            if u.path == "/api/leaves/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [leaves_board_json(g, uid) for g in state.get("leaves", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/leaves/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = leaves_get(state, chat_id)
                    board = leaves_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/fellowship/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [fotr_board_json(g, uid) for g in state.get("fellowship", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/fellowship/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = fotr_get(state, chat_id)
                    board = fotr_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/regicide/mygames":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                with STATE_LOCK:
                    games = [rg_board_json(g, uid) for g in state.get("regicide", {}).values()
                             if any(p["user_id"] == uid for p in g["players"])]
                return self._send(200, {"ok": True, "games": games})
            if u.path == "/api/regicide/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = rg_get(state, chat_id)
                    board = rg_board_json(g, uid) if g else None
                return self._send(200 if board else 404, {"ok": bool(board), "game": board})
            if u.path == "/api/games":
                return self._send(410, {"ok": False, "error": "use /api/mygames with init_data"})
            if u.path == "/api/game":
                q = urllib.parse.parse_qs(u.query)
                uid = verify_init_data(q.get("init_data", [""])[0])
                if uid is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                chat_id = q.get("chat_id", [""])[0]
                with STATE_LOCK:
                    g = state["games"].get(str(chat_id))
                    board = board_json(g, uid) if g else None
                return self._send(200 if board else 404,
                                  {"ok": bool(board), "game": board})
            asset = web_assets.resolve(u.path)
            if asset:
                return self._send(200, open(asset, "rb").read(),
                                  web_assets.content_type(asset),
                                  cache=self._asset_cache(u.path, u.query))
            return self._send(404, {"ok": False, "error": "not found"})

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            if path in ("/api/tv/create", "/api/tv/join", "/api/tv/move"):
                try:
                    length = int(self.headers.get("Content-Length", 0))
                    if length > 65536:
                        raise ValueError("body too large")
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict):
                        raise ValueError("body must be an object")
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                with STATE_LOCK:
                    if path == "/api/tv/create":
                        code, err = tv_create(state, body.get("game", "flip7"))
                        if err:
                            return self._send(400, {"ok": False,
                                                    "error": err})
                        board = tv_board(state, code)
                        save_state(state)
                        return self._send(200, {
                            "ok": True, "room": code,
                            "join_path": f"/tv?room={code}",
                            "game_key": board["game_key"],
                            "game_name": board["game_name"],
                            "web_module": board["web_module"],
                            "board": board})
                    if path == "/api/tv/join":
                        resp, err = tv_join(state, body.get("room"),
                                            body.get("name"))
                        if err:
                            return self._send(400, {"ok": False,
                                                    "error": err})
                        save_state(state)
                        board = tv_board(state, body.get("room"),
                                         resp["token"])
                        return self._send(200, {"ok": True, **resp,
                                                "me": board["me"],
                                                "board": board})
                    # /api/tv/move — body is the Mini App move
                    # payload plus room/token (shim) or the Flip 7
                    # action/target_index pair (prototype UI).
                    replay = []
                    events, err = tv_move(state, body.get("room"),
                                          body.get("token"),
                                          body.get("action"),
                                          body.get("target_index"),
                                          body=body, replay=replay)
                    save_state(state)
                    board = tv_board(state, body.get("room"),
                                     body.get("token"))
                resp = {"ok": not err, "error": err,
                        "events": events,
                        "me": board["me"] if board else None,
                        "board": board, "game": board}
                return self._send(200 if not err else 400,
                                  _attach_replay(resp, replay, board))
            if path in ("/api/spots/create", "/api/spots/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/spots/create":
                    chat_id = None
                    for cand in (chat_instance, start_param, str(body.get("chat_id") or "")):
                        cand = str(cand)
                        if cand.startswith("spots"):
                            cand = cand[len("spots"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = spots_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": spots_board_json(g, uid), "created": False})
                        g = SP.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("spots", {})[str(chat_id)] = g
                        spots_render(g, [f"🐶 Spots game created by {name} via Mini App!"])
                        save_state(state)
                        board = spots_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and start_param.startswith("spots"):
                    try:
                        chat_id = int(start_param[len("spots"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = spots_api_move(state, chat_id, uid, body,
                                                 replay=replay)
                    g = spots_get(state, chat_id)
                    board = spots_board_json(g, uid) if g else None
                    save_state(state)
                resp = {"ok": not err, "error": err, "events": events,
                        "game": board}
                if len(replay) > 2:
                    # NPC replay ticks: board snapshots after each NPC
                    # decision; the last one equals "game". Two frames
                    # or fewer is a single-action turn - no pause.
                    resp["npc_replay"] = replay
                return self._send(200 if not err else 400, resp)
            if path in ("/api/yahtzee/create", "/api/yahtzee/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/yahtzee/create":
                    chat_id = None
                    for cand in (chat_instance, start_param, str(body.get("chat_id") or "")):
                        cand = str(cand)
                        if cand.startswith("yahtzee"):
                            cand = cand[len("yahtzee"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = yahtzee_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": yahtzee_board_json(g, uid), "created": False})
                        g = Y.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("yahtzee", {})[str(chat_id)] = g
                        yahtzee_render(g, [f"🎲 Yahtzee game created by {name} via Mini App!"])
                        save_state(state)
                        board = yahtzee_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and start_param.startswith("yahtzee"):
                    try:
                        chat_id = int(start_param[len("yahtzee"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = yahtzee_api_move(state, chat_id, uid, body,
                                                   replay=replay)
                    g = yahtzee_get(state, chat_id)
                    board = yahtzee_board_json(g, uid) if g else None
                    save_state(state)
                resp = {"ok": not err, "error": err, "events": events,
                        "game": board}
                if len(replay) > 1:
                    # NPC replay ticks: board snapshots after each NPC
                    # action; the last one equals "game".
                    resp["npc_replay"] = replay
                return self._send(200 if not err else 400, resp)
            if path in ("/api/tornado/create", "/api/tornado/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/tornado/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("tornado"):
                            cand = cand[len("tornado"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = tornado_get(state, chat_id)
                        if g and g["phase"] not in ("game_end", "race_end"):
                            return self._send(200, {"ok": True, "game": tornado_board_json(g, uid), "created": False})
                        g = TS.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("tornado", {})[str(chat_id)] = g
                        tornado_render(g, [f"🛥️ Tornado Splash game created by {name} via Mini App!"])
                        save_state(state)
                        board = tornado_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and start_param.startswith("tornado"):
                    try:
                        chat_id = int(start_param[len("tornado"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = tornado_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = tornado_get(state, chat_id)
                    board = tornado_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/fliptoons/create", "/api/fliptoons/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/fliptoons/create":
                    chat_id = None
                    # Prefer the explicit chat id (startapp param / Mini App URL);
                    # chat_instance is NOT a chat id and only a last resort.
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("fliptoons"):
                            cand = cand[len("fliptoons"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = fliptoons_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": fliptoons_board_json(g, uid), "created": False})
                        g = FT.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("fliptoons", {})[str(chat_id)] = g
                        fliptoons_render(g, [f"🦋 Fliptoons game created by {name} via Mini App!"])
                        save_state(state)
                        board = fliptoons_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and start_param.startswith("fliptoons"):
                    try:
                        chat_id = int(start_param[len("fliptoons"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = fliptoons_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = fliptoons_get(state, chat_id)
                    board = fliptoons_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/castlecombo/create", "/api/castlecombo/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/castlecombo/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("castlecombo"):
                            cand = cand[len("castlecombo"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = castlecombo_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": castlecombo_board_json(g, uid), "created": False})
                        g = CC.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("castlecombo", {})[str(chat_id)] = g
                        castlecombo_render(g, [f"🏰 Castle Combo game created by {name} via Mini App!"])
                        save_state(state)
                        board = castlecombo_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and start_param.startswith("castlecombo"):
                    try:
                        chat_id = int(start_param[len("castlecombo"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = castlecombo_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = castlecombo_get(state, chat_id)
                    board = castlecombo_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/artichokes/create", "/api/artichokes/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/artichokes/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("artichokes"):
                            cand = cand[len("artichokes"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = artichokes_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": artichokes_board_json(g, uid), "created": False})
                        g = AT.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("artichokes", {})[str(chat_id)] = g
                        artichokes_render(g, [f"🥬 Abandon All Artichokes game created by {name} via Mini App!"])
                        save_state(state)
                        board = artichokes_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("artichokes"):
                    try:
                        chat_id = int(str(start_param)[len("artichokes"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = artichokes_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = artichokes_get(state, chat_id)
                    board = artichokes_board_json(g, uid) if g else None
                    save_state(state)
                resp = {"ok": not err, "error": err, "events": events,
                        "game": board}
                if len(replay) > 2:
                    # NPC replay ticks: board snapshots after each NPC
                    # action; the last one equals "game". Two frames or
                    # fewer is a single action - no pause worth ticking.
                    resp["npc_replay"] = replay
                return self._send(200 if not err else 400, resp)
            if path in ("/api/azul/create", "/api/azul/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/azul/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("azul"):
                            cand = cand[len("azul"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = azul_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": azul_board_json(g, uid), "created": False})
                        g = AZ.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("azul", {})[str(chat_id)] = g
                        azul_render(g, [f"🔷 Azul game created by {name} via Mini App!"])
                        save_state(state)
                        board = azul_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("azul"):
                    try:
                        chat_id = int(str(start_param)[len("azul"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = azul_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = azul_get(state, chat_id)
                    board = azul_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/toybattle/create", "/api/toybattle/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/toybattle/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("toybattle"):
                            cand = cand[len("toybattle"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = toybattle_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": toybattle_board_json(g, uid), "created": False})
                        g = TB.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("toybattle", {})[str(chat_id)] = g
                        toybattle_render(g, [f"🎯 Toy Battle game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = toybattle_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("toybattle"):
                    try:
                        chat_id = int(str(start_param)[len("toybattle"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = toybattle_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = toybattle_get(state, chat_id)
                    board = toybattle_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/altay/create", "/api/altay/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/altay/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("altay"):
                            cand = cand[len("altay"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = altay_get(state, chat_id)
                        if g and g["phase"] != "over":
                            return self._send(200, {"ok": True, "game": altay_board_json(g, uid), "created": False})
                        g = AL.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("altay", {})[str(chat_id)] = g
                        altay_render(g, [f"🏜️ Altay game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = altay_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("altay"):
                    try:
                        chat_id = int(str(start_param)[len("altay"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = altay_api_move(state, chat_id, uid, body,
                                                 replay=replay)
                    g = altay_get(state, chat_id)
                    board = altay_board_json(g, uid) if g else None
                    save_state(state)
                resp = {"ok": not err, "error": err, "events": events,
                        "game": board}
                if len(replay) > 2:
                    # NPC replay ticks: board snapshots after each NPC
                    # move; the last one equals "game". Two frames or
                    # fewer is a single-action turn - no pause for it.
                    resp["npc_replay"] = replay
                return self._send(200 if not err else 400, resp)
            if path in ("/api/blackflag/create", "/api/blackflag/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/blackflag/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("blackflag"):
                            cand = cand[len("blackflag"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = blackflag_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": blackflag_board_json(g, uid), "created": False})
                        g = BF.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("blackflag", {})[str(chat_id)] = g
                        blackflag_render(g, [f"🏴‍☠️ Black Flag created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = blackflag_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("blackflag"):
                    try:
                        chat_id = int(str(start_param)[len("blackflag"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = blackflag_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = blackflag_get(state, chat_id)
                    board = blackflag_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/rumblenation/create", "/api/rumblenation/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/rumblenation/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("rumblenation"):
                            cand = cand[len("rumblenation"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = rumblenation_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": rumblenation_board_json(g, uid), "created": False})
                        g = RN.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("rumblenation", {})[str(chat_id)] = g
                        rumblenation_render(g, [f"⚔️ Rumble Nation created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = rumblenation_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("rumblenation"):
                    try:
                        chat_id = int(str(start_param)[len("rumblenation"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = rumblenation_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = rumblenation_get(state, chat_id)
                    board = rumblenation_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/fadenfroh/create", "/api/fadenfroh/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/fadenfroh/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("fadenfroh"):
                            cand = cand[len("fadenfroh"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = fadenfroh_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": fadenfroh_board_json(g, uid), "created": False})
                        g = FD.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("fadenfroh", {})[str(chat_id)] = g
                        fadenfroh_render(g, [f"🪡 Fadenfroh created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = fadenfroh_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("fadenfroh"):
                    try:
                        chat_id = int(str(start_param)[len("fadenfroh"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = fadenfroh_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = fadenfroh_get(state, chat_id)
                    board = fadenfroh_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/popcorn/create", "/api/popcorn/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/popcorn/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("popcorn"):
                            cand = cand[len("popcorn"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = popcorn_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": popcorn_board_json(g, uid), "created": False})
                        g = PC.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("popcorn", {})[str(chat_id)] = g
                        popcorn_render(g, [f"🍿 Popcorn created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = popcorn_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("popcorn"):
                    try:
                        chat_id = int(str(start_param)[len("popcorn"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = popcorn_api_move(state, chat_id, uid, body,
                                                   replay=replay)
                    g = popcorn_get(state, chat_id)
                    board = popcorn_board_json(g, uid) if g else None
                    save_state(state)
                resp = {"ok": not err, "error": err, "events": events,
                        "game": board}
                if len(replay) > 2:
                    # NPC replay ticks: board snapshots after each NPC
                    # action; the last one equals "game". Two frames or
                    # fewer is a single action - no pause worth ticking.
                    resp["npc_replay"] = replay
                return self._send(200 if not err else 400, resp)
            if path in ("/api/fugu/create", "/api/fugu/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/fugu/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("fugu"):
                            cand = cand[len("fugu"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = fugu_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": fugu_board_json(g, uid), "created": False})
                        g = FG.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("fugu", {})[str(chat_id)] = g
                        fugu_render(g, [f"🐡 Fugu game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = fugu_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("fugu"):
                    try:
                        chat_id = int(str(start_param)[len("fugu"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = fugu_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = fugu_get(state, chat_id)
                    board = fugu_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/harvest/create", "/api/harvest/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/harvest/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("harvest"):
                            cand = cand[len("harvest"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = harvest_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": harvest_board_json(g, uid), "created": False})
                        g = HV.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("harvest", {})[str(chat_id)] = g
                        _harvest_ensure_market(g)
                        harvest_render(g, [f"🌾 Harvest game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = harvest_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("harvest"):
                    try:
                        chat_id = int(str(start_param)[len("harvest"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = harvest_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = harvest_get(state, chat_id)
                    board = harvest_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/rivervalleyglassworks/create", "/api/rivervalleyglassworks/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/rivervalleyglassworks/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("rivervalleyglassworks"):
                            cand = cand[len("rivervalleyglassworks"):]
                        elif cand.startswith("rvg"):
                            cand = cand[len("rvg"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = rvg_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": rvg_board_json(g, uid), "created": False})
                        g = RV.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("rivervalleyglassworks", {})[str(chat_id)] = g
                        rvg_render(g, [f"🫙 River Valley Glassworks game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = rvg_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("rivervalleyglassworks"):
                    try:
                        chat_id = int(str(start_param)[len("rivervalleyglassworks"):])
                    except ValueError:
                        pass
                if not chat_id and str(start_param).startswith("rvg"):
                    try:
                        chat_id = int(str(start_param)[len("rvg"):])
                    except ValueError:
                        pass
                with STATE_LOCK:
                    events, err = rvg_api_move(state, chat_id, uid, body)
                    g = rvg_get(state, chat_id)
                    board = rvg_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  {"ok": not err, "error": err, "events": events, "game": board})

            if path in ("/api/knarr/create", "/api/knarr/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/knarr/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("knarr"):
                            cand = cand[len("knarr"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = knarr_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": knarr_board_json(g, uid), "created": False})
                        g = KN.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("knarr", {})[str(chat_id)] = g
                        knarr_render(g, [f"⛵ Knarr game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = knarr_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("knarr"):
                    try:
                        chat_id = int(str(start_param)[len("knarr"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = knarr_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = knarr_get(state, chat_id)
                    board = knarr_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/agentavenue/create", "/api/agentavenue/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/agentavenue/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("agentavenue"):
                            cand = cand[len("agentavenue"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = agentavenue_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": agentavenue_board_json(g, uid), "created": False})
                        g = AA.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("agentavenue", {})[str(chat_id)] = g
                        agentavenue_render(g, [f"🕵️ Agent Avenue game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = agentavenue_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("agentavenue"):
                    try:
                        chat_id = int(str(start_param)[len("agentavenue"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = agentavenue_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = agentavenue_get(state, chat_id)
                    board = agentavenue_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/solstis/create", "/api/solstis/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/solstis/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("solstis"):
                            cand = cand[len("solstis"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = solstis_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": solstis_board_json(g, uid), "created": False})
                        g = SO.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("solstis", {})[str(chat_id)] = g
                        solstis_render(g, [f"🏔️ Solstis game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = solstis_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("solstis"):
                    try:
                        chat_id = int(str(start_param)[len("solstis"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = solstis_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = solstis_get(state, chat_id)
                    board = solstis_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/coffeerush/create", "/api/coffeerush/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/coffeerush/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("coffeerush"):
                            cand = cand[len("coffeerush"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = coffeerush_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": coffeerush_board_json(g, uid), "created": False})
                        g = CR.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("coffeerush", {})[str(chat_id)] = g
                        coffeerush_render(g, [f"☕ Coffee Rush game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = coffeerush_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("coffeerush"):
                    try:
                        chat_id = int(str(start_param)[len("coffeerush"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = coffeerush_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = coffeerush_get(state, chat_id)
                    board = coffeerush_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/pointsalad/create", "/api/pointsalad/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/pointsalad/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("pointsalad"):
                            cand = cand[len("pointsalad"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = pointsalad_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": pointsalad_board_json(g, uid), "created": False})
                        g = PS.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("pointsalad", {})[str(chat_id)] = g
                        pointsalad_render(g, [f"🥗 Point Salad game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = pointsalad_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("pointsalad"):
                    try:
                        chat_id = int(str(start_param)[len("pointsalad"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = pointsalad_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = pointsalad_get(state, chat_id)
                    board = pointsalad_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/forestshuffle/create", "/api/forestshuffle/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/forestshuffle/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("forestshuffle"):
                            cand = cand[len("forestshuffle"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = forestshuffle_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": forestshuffle_board_json(g, uid), "created": False})
                        g = FS.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("forestshuffle", {})[str(chat_id)] = g
                        forestshuffle_render(g, [f"🌲 Forest Shuffle game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = forestshuffle_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("forestshuffle"):
                    try:
                        chat_id = int(str(start_param)[len("forestshuffle"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = forestshuffle_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = forestshuffle_get(state, chat_id)
                    board = forestshuffle_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/thecrew/create", "/api/thecrew/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/thecrew/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("thecrew"):
                            cand = cand[len("thecrew"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = thecrew_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": thecrew_board_json(g, uid), "created": False})
                        g = TC.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("thecrew", {})[str(chat_id)] = g
                        thecrew_render(g, [f"🚀 The Crew game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = thecrew_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("thecrew"):
                    try:
                        chat_id = int(str(start_param)[len("thecrew"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = thecrew_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = thecrew_get(state, chat_id)
                    board = thecrew_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/seasaltpaper/create", "/api/seasaltpaper/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/seasaltpaper/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("seasaltpaper"):
                            cand = cand[len("seasaltpaper"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = seasaltpaper_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": seasaltpaper_board_json(g, uid), "created": False})
                        g = PS.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("seasaltpaper", {})[str(chat_id)] = g
                        seasaltpaper_render(g, [f"🐚 Sea Salt and Paper game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = seasaltpaper_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("seasaltpaper"):
                    try:
                        chat_id = int(str(start_param)[len("seasaltpaper"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = seasaltpaper_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = seasaltpaper_get(state, chat_id)
                    board = seasaltpaper_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/reforest/create", "/api/reforest/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/reforest/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("reforest"):
                            cand = cand[len("reforest"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = reforest_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": reforest_board_json(g, uid), "created": False})
                        g = RF.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("reforest", {})[str(chat_id)] = g
                        reforest_render(g, [f"🌳 Reforest game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = reforest_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("reforest"):
                    try:
                        chat_id = int(str(start_param)[len("reforest"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = reforest_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = reforest_get(state, chat_id)
                    board = reforest_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/harmonies/create", "/api/harmonies/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/harmonies/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("harmonies"):
                            cand = cand[len("harmonies"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = harmonies_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": harmonies_board_json(g, uid), "created": False})
                        g = HM.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("harmonies", {})[str(chat_id)] = g
                        harmonies_render(g, [f"🦁 Harmonies game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = harmonies_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("harmonies"):
                    try:
                        chat_id = int(str(start_param)[len("harmonies"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = harmonies_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = harmonies_get(state, chat_id)
                    board = harmonies_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/parks/create", "/api/parks/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/parks/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("parks"):
                            cand = cand[len("parks"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = parks_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": parks_board_json(g, uid), "created": False})
                        g = PK.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("parks", {})[str(chat_id)] = g
                        parks_render(g, [f"🏞️ Parks game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = parks_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("parks"):
                    try:
                        chat_id = int(str(start_param)[len("parks"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = parks_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = parks_get(state, chat_id)
                    board = parks_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/citadelsduel/create", "/api/citadelsduel/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/citadelsduel/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("citadelsduel"):
                            cand = cand[len("citadelsduel"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = citadelsduel_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": citadelsduel_board_json(g, uid), "created": False})
                        g = CD.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("citadelsduel", {})[str(chat_id)] = g
                        citadelsduel_render(g, [f"🏰 Citadels Duel game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = citadelsduel_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("citadelsduel"):
                    try:
                        chat_id = int(str(start_param)[len("citadelsduel"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = citadelsduel_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = citadelsduel_get(state, chat_id)
                    board = citadelsduel_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/finca/create", "/api/finca/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/finca/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("finca"):
                            cand = cand[len("finca"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = finca_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": finca_board_json(g, uid), "created": False})
                        g = FI.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("finca", {})[str(chat_id)] = g
                        finca_render(g, [f"🫏 Finca game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = finca_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("finca"):
                    try:
                        chat_id = int(str(start_param)[len("finca"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = finca_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = finca_get(state, chat_id)
                    board = finca_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/loveletter/create", "/api/loveletter/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/loveletter/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("loveletter"):
                            cand = cand[len("loveletter"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = loveletter_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": loveletter_board_json(g, uid), "created": False})
                        g = LL.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("loveletter", {})[str(chat_id)] = g
                        loveletter_render(g, [f"💌 Love Letter game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = loveletter_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("loveletter"):
                    try:
                        chat_id = int(str(start_param)[len("loveletter"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = loveletter_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = loveletter_get(state, chat_id)
                    board = loveletter_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/sevenwondersduel/create", "/api/sevenwondersduel/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/sevenwondersduel/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("sevenwondersduel"):
                            cand = cand[len("sevenwondersduel"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = sevenwondersduel_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": sevenwondersduel_board_json(g, uid), "created": False})
                        g = SW.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("sevenwondersduel", {})[str(chat_id)] = g
                        sevenwondersduel_render(g, [f"🏛️ 7 Wonders Duel game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = sevenwondersduel_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("sevenwondersduel"):
                    try:
                        chat_id = int(str(start_param)[len("sevenwondersduel"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = sevenwondersduel_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = sevenwondersduel_get(state, chat_id)
                    board = sevenwondersduel_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/pixies/create", "/api/pixies/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/pixies/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("pixies"):
                            cand = cand[len("pixies"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = pixies_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": pixies_board_json(g, uid), "created": False})
                        g = PX.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("pixies", {})[str(chat_id)] = g
                        pixies_render(g, [f"🧚 Pixies game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = pixies_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("pixies"):
                    try:
                        chat_id = int(str(start_param)[len("pixies"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = pixies_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = pixies_get(state, chat_id)
                    board = pixies_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/shallowsea/create", "/api/shallowsea/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/shallowsea/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("shallowsea"):
                            cand = cand[len("shallowsea"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = shallowsea_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": shallowsea_board_json(g, uid), "created": False})
                        g = SH.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("shallowsea", {})[str(chat_id)] = g
                        shallowsea_render(g, [f"🐠 Shallow Sea game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = shallowsea_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("shallowsea"):
                    try:
                        chat_id = int(str(start_param)[len("shallowsea"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = shallowsea_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = shallowsea_get(state, chat_id)
                    board = shallowsea_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/potionexplosion/create", "/api/potionexplosion/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/potionexplosion/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("potionexplosion"):
                            cand = cand[len("potionexplosion"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = potionexplosion_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": potionexplosion_board_json(g, uid), "created": False})
                        g = PE.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("potionexplosion", {})[str(chat_id)] = g
                        potionexplosion_render(g, [f"🧪 Potion Explosion game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = potionexplosion_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("potionexplosion"):
                    try:
                        chat_id = int(str(start_param)[len("potionexplosion"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = potionexplosion_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = potionexplosion_get(state, chat_id)
                    board = potionexplosion_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/biomos/create", "/api/biomos/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/biomos/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("biomos"):
                            cand = cand[len("biomos"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = biomos_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": biomos_board_json(g, uid), "created": False})
                        g = BI.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("biomos", {})[str(chat_id)] = g
                        biomos_render(g, [f"🌍 Biomos game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = biomos_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("biomos"):
                    try:
                        chat_id = int(str(start_param)[len("biomos"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = biomos_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = biomos_get(state, chat_id)
                    board = biomos_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/carnuta/create", "/api/carnuta/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/carnuta/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("carnuta"):
                            cand = cand[len("carnuta"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = carnuta_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": carnuta_board_json(g, uid), "created": False})
                        g = CA.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("carnuta", {})[str(chat_id)] = g
                        carnuta_render(g, [f"🧙 Carnuta game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = carnuta_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("carnuta"):
                    try:
                        chat_id = int(str(start_param)[len("carnuta"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = carnuta_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = carnuta_get(state, chat_id)
                    board = carnuta_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/wanderingtowers/create", "/api/wanderingtowers/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/wanderingtowers/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("wanderingtowers"):
                            cand = cand[len("wanderingtowers"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = wanderingtowers_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": wanderingtowers_board_json(g, uid), "created": False})
                        g = WT.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("wanderingtowers", {})[str(chat_id)] = g
                        wanderingtowers_render(g, [f"🏰 Wandering Towers game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = wanderingtowers_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("wanderingtowers"):
                    try:
                        chat_id = int(str(start_param)[len("wanderingtowers"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = wanderingtowers_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = wanderingtowers_get(state, chat_id)
                    board = wanderingtowers_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/resarcana/create", "/api/resarcana/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/resarcana/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("resarcana"):
                            cand = cand[len("resarcana"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = resarcana_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": resarcana_board_json(g, uid), "created": False})
                        g = RA.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("resarcana", {})[str(chat_id)] = g
                        resarcana_render(g, [f"🔮 Res Arcana game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = resarcana_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("resarcana"):
                    try:
                        chat_id = int(str(start_param)[len("resarcana"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = resarcana_api_move(state, chat_id, uid, body,
                                                      replay=replay)
                    g = resarcana_get(state, chat_id)
                    board = resarcana_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/lodge/create", "/api/lodge/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/lodge/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("lodge"):
                            cand = cand[len("lodge"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = lodge_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": lodge_board_json(g, uid), "created": False})
                        g = LG.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("lodge", {})[str(chat_id)] = g
                        lodge_render(g, [f"🏔️ Lodge created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = lodge_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("lodge"):
                    try:
                        chat_id = int(str(start_param)[len("lodge"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = lodge_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = lodge_get(state, chat_id)
                    board = lodge_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/cafebaras/create", "/api/cafebaras/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/cafebaras/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("cafebaras"):
                            cand = cand[len("cafebaras"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = cafebaras_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": cafebaras_board_json(g, uid), "created": False})
                        g = CB.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("cafebaras", {})[str(chat_id)] = g
                        cafebaras_render(g, [f"☕ Café Baras created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = cafebaras_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("cafebaras"):
                    try:
                        chat_id = int(str(start_param)[len("cafebaras"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = cafebaras_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = cafebaras_get(state, chat_id)
                    board = cafebaras_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))

            if path in ("/api/tokaidoduo/create", "/api/tokaidoduo/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/tokaidoduo/create":
                    chat_id = None
                    for cand in (start_param, str(body.get("chat_id") or ""), chat_instance):
                        cand = str(cand)
                        if cand.startswith("tokaidoduo"):
                            cand = cand[len("tokaidoduo"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = tokaidoduo_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": tokaidoduo_board_json(g, uid), "created": False})
                        g = TD.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("tokaidoduo", {})[str(chat_id)] = g
                        tokaidoduo_render(g, [f"🗾 Tokaido Duo game created by {html.escape(name)} via Mini App!"])
                        save_state(state)
                        board = tokaidoduo_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("tokaidoduo"):
                    try:
                        chat_id = int(str(start_param)[len("tokaidoduo"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = tokaidoduo_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = tokaidoduo_get(state, chat_id)
                    board = tokaidoduo_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/lsd/create", "/api/lsd/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/lsd/create":
                    chat_id = None
                    for cand in (chat_instance, start_param, str(body.get("chat_id") or "")):
                        cand = str(cand)
                        if cand.startswith("lsd"):
                            cand = cand[len("lsd"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = lsd_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": lsd_board_json(g, uid), "created": False})
                        g = D.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("lsd", {})[str(chat_id)] = g
                        lsd_render(g, [f"😈 Let's Summon Demons created by {name} via Mini App!"])
                        save_state(state)
                        board = lsd_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and start_param.startswith("lsd"):
                    try:
                        chat_id = int(start_param[len("lsd"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = lsd_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = lsd_get(state, chat_id)
                    board = lsd_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/leaves/create", "/api/leaves/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/leaves/create":
                    chat_id = None
                    for cand in (chat_instance, start_param, str(body.get("chat_id") or "")):
                        cand = str(cand)
                        if cand.startswith("leaves"):
                            cand = cand[len("leaves"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = leaves_get(state, chat_id)
                        if g and g.get("phase") != "game_end":
                            return self._send(200, {"ok": True, "game": leaves_board_json(g, uid), "created": False})
                        g = LEAVES_MODULE.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("leaves", {})[str(chat_id)] = g
                        leaves_render(g, [f"🍃 13 Leaves created by {name} via Mini App!"])
                        save_state(state)
                        board = leaves_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                replay = []
                with STATE_LOCK:
                    events, err = leaves_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = leaves_get(state, chat_id)
                    board = leaves_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/fellowship/create", "/api/fellowship/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/fellowship/create":
                    chat_id = None
                    for cand in (chat_instance, start_param, str(body.get("chat_id") or "")):
                        cand = str(cand)
                        if cand.startswith("fellowship"):
                            cand = cand[len("fellowship"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = fotr_get(state, chat_id)
                        if g and g.get("phase") != "game_end":
                            return self._send(200, {"ok": True, "game": fotr_board_json(g, uid), "created": False})
                        g = FTR.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("fellowship", {})[str(chat_id)] = g
                        fotr_render(g, [f"💍 Fellowship created by {name} via Mini App!"])
                        save_state(state)
                        board = fotr_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and str(start_param).startswith("fellowship"):
                    try:
                        chat_id = int(str(start_param)[len("fellowship"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = fotr_api_move(state, chat_id, uid, body,
                                                replay=replay)
                    g = fotr_get(state, chat_id)
                    board = fotr_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                  "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/odin/create", "/api/odin/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/odin/create":
                    chat_id = None
                    for cand in (chat_instance, start_param, str(body.get("chat_id") or "")):
                        cand = str(cand)
                        if cand.startswith("odin"):
                            cand = cand[len("odin"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = odin_get(state, chat_id)
                        if g and g["phase"] != "game_end":
                            return self._send(200, {"ok": True, "game": odin_board_json(g, uid), "created": False})
                        g = O.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("odin", {})[str(chat_id)] = g
                        odin_render(g, [f"🛡️ Odin game created by {name} via Mini App!"])
                        save_state(state)
                        board = odin_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                chat_id = body.get("chat_id")
                if not chat_id and start_param.startswith("odin"):
                    try:
                        chat_id = int(start_param[len("odin"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = odin_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = odin_get(state, chat_id)
                    board = odin_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path in ("/api/regicide/create", "/api/regicide/move"):
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                if path == "/api/regicide/create":
                    chat_id = None
                    for cand in (chat_instance, start_param, str(body.get("chat_id") or "")):
                        cand = str(cand)
                        if cand.startswith("regicide"):
                            cand = cand[len("regicide"):]
                        try:
                            chat_id = int(cand)
                            break
                        except (TypeError, ValueError):
                            continue
                    if not chat_id:
                        return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                    with STATE_LOCK:
                        g = rg_get(state, chat_id)
                        if g and g["phase"] not in ("won", "lost"):
                            return self._send(200, {"ok": True, "game": rg_board_json(g, uid), "created": False})
                        g = R.new_game(chat_id, uid, name)
                        g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                        state.setdefault("regicide", {})[str(chat_id)] = g
                        rg_render(g, [f"⚔️ Regicide game created by {name} via Mini App!"])
                        save_state(state)
                        board = rg_board_json(g, uid)
                    return self._send(200, {"ok": True, "game": board, "created": True})
                # /api/regicide/move
                chat_id = body.get("chat_id")
                # start_param regicide<chat> also acceptable as chat reference
                if not chat_id and start_param.startswith("regicide"):
                    try:
                        chat_id = int(start_param[len("regicide"):])
                    except ValueError:
                        pass
                replay = []
                with STATE_LOCK:
                    events, err = rg_api_move(state, chat_id, uid, body,
                                                  replay=replay)
                    g = rg_get(state, chat_id)
                    board = rg_board_json(g, uid) if g else None
                    save_state(state)
                return self._send(200 if not err else 400,
                                  _attach_replay({"ok": not err, "error": err,
                                                   "events": events, "game": board},
                                                 replay, board))
            if path == "/api/create":
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                except Exception:
                    return self._send(400, {"ok": False, "error": "bad json"})
                iu = init_user(body.get("init_data", ""))
                if iu is None:
                    return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
                uid, name, start_param, chat_instance = iu
                # Trustworthy chat: signed start_param / chat_instance first.
                chat_id = None
                for cand in (chat_instance, start_param, str(body.get("chat_id") or "")):
                    try:
                        chat_id = int(cand)
                        break
                    except (TypeError, ValueError):
                        continue
                if not chat_id:
                    return self._send(400, {"ok": False, "error": "open the Mini App from a chat (startapp link)"})
                with STATE_LOCK:
                    g = state["games"].get(str(chat_id))
                    if g and g["phase"] != "game_end":
                        return self._send(200, {"ok": True, "game": board_json(g, uid), "created": False})
                    g = G.new_game(chat_id, uid, name)
                    g["chat_type"] = "supergroup" if chat_id < 0 else "private"
                    state["games"][str(chat_id)] = g
                    events = [f"🎴 Flip 7 game created by {name} via Mini App! Friends tap Join, anyone taps Start."]
                    render(g, events)
                    save_state(state)
                    board = board_json(g, uid)
                return self._send(200, {"ok": True, "game": board, "created": True})
            if path != "/api/move":
                return self._send(404, {"ok": False, "error": "not found"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            except Exception:
                return self._send(400, {"ok": False, "error": "bad json"})
            verified = verify_init_data(body.get("init_data", ""))
            if verified is None:
                return self._send(403, {"ok": False, "error": "open as Telegram Mini App (init_data required)"})
            user_id = verified
            iu = init_user(body.get("init_data", ""))
            replay = []
            with STATE_LOCK:
                events, err = api_move(state, body.get("chat_id"), user_id,
                                       body.get("action"), body.get("target_index"),
                                       body.get("name") or (iu[1] if iu else ""),
                                       replay=replay)
                g = state["games"].get(str(body.get("chat_id")))
                board = board_json(g, user_id) if g else None
                save_state(state)
            return self._send(200 if not err else 400,
                              _attach_replay({"ok": not err, "error": err,
                                              "events": events, "game": board},
                                             replay, board))

    srv = ThreadingHTTPServer(("0.0.0.0", WEB_PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Flip7 web/API listening on :{WEB_PORT} (synced HTML mode)", flush=True)
    return srv


def main():
    if not TOKEN:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN. Create a bot: @BotFather /newbot, "
                         "or run: python3 create_bot.py  (see README.md)")
    api("deleteWebhook", drop_pending_updates=True)
    state = load_state()
    _STATE["state"] = state
    print(f"Flip7 bot polling… state={STATE_FILE} games={len(state['games'])}", flush=True)
    for g in state.get("regicide", {}).values():
        if g.get("phase") != "discard":
            continue
        idx = g.get("current_index")
        if not isinstance(idx, int) or not (0 <= idx < len(g.get("players", []))):
            continue
        if not g["players"][idx].get("hand"):
            ev = []
            R.discard_cards(g, idx, [], ev)
            rg_render(g, ev)
    for g in state.get("artichokes", {}).values():
        pend = g.get("pending")
        if not pend or pend.get("kind") != "eggplant":
            continue
        players = g.get("players", [])
        answers = {}
        for k, v in pend.get("answers", {}).items():
            if isinstance(k, int) and 0 <= k < len(players):
                need = min(2, len(players[k].get("hand", [])))
                if need and len(v) >= need:
                    answers[k] = v
        pend["answers"] = answers
        ev = []
        AT._eggplant_next(g, ev)
        artichokes_render(g, ev)
    start_web_server(state)
    # Unstick games persisted at round_end by older versions: auto-next now.
    for g in state["games"].values():
        if g["phase"] == "round_end":
            ev = []
            G.start_next_round(g, ev)
            advance(g, ev)
            render(g, ev)
    save_state(state)
    offset = None
    while True:
        try:
            r = api("getUpdates", offset=offset, timeout=30,
                    allowed_updates=json.dumps(["message", "callback_query"]))
        except Exception as e:
            print(f"poll error: {e}", file=sys.stderr)
            time.sleep(3)
            continue
        if not r.get("ok"):
            time.sleep(3)
            continue
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            with STATE_LOCK:
                try:
                    if "message" in u:
                        handle_command(state, u["message"])
                    elif "callback_query" in u:
                        handle_callback(state, u["callback_query"])
                except Exception as e:
                    print(f"handler error: {e}", file=sys.stderr)
                save_state(state)


if __name__ == "__main__":
    main()
