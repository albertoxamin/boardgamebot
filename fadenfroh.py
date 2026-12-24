"""Fadenfroh engine - pure logic, no Telegram, no I/O (stdlib only).

Five rounds of market drafting, stitching three overlapping rows and scoring
against four rotating goal cards.  Rules and the full scoring-card table were
checked against the official 1 More Time Games rulebook
(sources/fadenfroh/rulebook.pdf) and the Board Game Arena client, release
261119-1515.  Card art is the BGA sprite sheet in sources/fadenfroh/bga/.
"""
import copy
import html
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 4
ROUNDS = 5

# Solo (1-player) market — the rulebook's "Changes for the 1-player game"
# does not print the market size, and the 1-player market card is not in
# the repo. Assumption, mirroring the 2-player material counts with a
# single offer (the number of offers corresponds to the number of players):
# 4 threads, 1 needle, thimble, one offer of 3 cards. FB-0127.
SOLO_MARKET = {"threads": 4, "needles": 1, "offers": (3,)}
SOLO_BANDS = (
    (150, "You're the needle in a haystack!"),
    (130, "Sew Impressive - a cut above the rest."),
    (100, "You've found the thread of it!"),
    (1, "A stitch in time saves nine - keep at it!"),
)
COLORS = ("white", "yellow", "purple")
COLOR_CODE = {"W": "white", "Y": "yellow", "P": "purple"}
BERRIES = ("blueberry", "strawberry")
ANIMALS = ("bunny", "cat", "squirrel")
FLOWERS = ("daisy", "thistle", "crocus", "dandelion")
REGULAR = BERRIES + ANIMALS + FLOWERS
SYMBOLS = REGULAR + ("feather", "hoop")

SYMBOL_NAMES = {
    "blueberry": "blueberry", "strawberry": "strawberry",
    "bunny": "bunny", "cat": "cat", "squirrel": "squirrel",
    "daisy": "daisy", "thistle": "thistle", "crocus": "crocus",
    "dandelion": "dandelion", "feather": "feather circle", "hoop": "embroidery hoop",
}
SYMBOL_ICONS = {
    "blueberry": "🫐", "strawberry": "🍓", "bunny": "🐰", "cat": "🐈", "squirrel": "🐿️",
    "daisy": "🌼", "thistle": "🌾", "crocus": "🌸", "dandelion": "🌻",
    "feather": "🪶", "hoop": "🪡",
}
COLOR_ICONS = {"white": "⚪", "yellow": "🟡", "purple": "🟣"}

# Background colour of each half of the 81 BGA fabric-card sheet cells,
# row-major order from fabric-cards.jpg (9 columns x 9 rows).
COLOR_GRID = (
    "WP", "PY", "YW", "WW", "WY", "YW", "PW", "PY", "YP",
    "PP", "YP", "PY", "PY", "PP", "PP", "YP", "YP", "PY",
    "PP", "WP", "PW", "PP", "WP", "PP", "PP", "WP", "PW",
    "PP", "YW", "WP", "PY", "YW", "PW", "WY", "YW", "PW",
    "PY", "PP", "PY", "YP", "PY", "YY", "YP", "PY", "PP",
    "PP", "PP", "PP", "WP", "PW", "PP", "PP", "PW", "PP",
    "WY", "YP", "WP", "PW", "WW", "PY", "PY", "PW", "PP",
    "PP", "PP", "WY", "PP", "WY", "WP", "PP", "PW", "YY",
    "WP", "YY", "WP", "YP", "WP", "YP", "YP", "PP", "WW",
)

SCORING_CARDS = {
    1: ("Berries", "2 VP per blueberry, -1 VP per strawberry (never below 0)."),
    2: ("Berries", "4 VP per strawberry + blueberry pair."),
    3: ("Berries", "Odd blueberries: 2 VP each. Even strawberries: 2 VP each."),
    4: ("Berries", "6 VP per group of 3+ strawberries; 9 VP per group of 4+ blueberries."),
    5: ("Animals", "3 VP per animal with no adjacent animal."),
    6: ("Animals", "2 VP per animal, +1 VP per animal if all three animal counts differ."),
    7: ("Animals", "4 VP per animal of the most common type, -1 VP per animal of the other types."),
    8: ("Animals", "1 VP per animal, +6 VP per bunny-cat-squirrel trio."),
    9: ("Flowers", "Per row: 2/3/4 different flowers score 4/9/15 VP."),
    10: ("Flowers", "Per column, one flower type: 1/2/3 alike score 2/7/12 VP."),
    11: ("Flowers", "5/11/18 VP per group of 2/3/4+ equal flowers."),
    12: ("Flowers", "Flowers on the six row ends: 2/3/4/5/6 score 4/8/13/18/24 VP."),
    13: ("Colours", "2 VP per half in your largest same-colour group."),
    14: ("Colours", "5 VP per group of 4+ halves of the same colour."),
    15: ("Colours", "1 VP per half with no adjacent half of the same colour; +3 at 12, +7 more at 16."),
    16: ("Colours", "2 VP per purple half in its largest group, -2 VP per white half in its largest group (min 0)."),
}

ROUND_CARDS = {2: ("A", "B"), 3: ("B", "C"), 4: ("C", "D"), 5: ("D", "A")}
ROUND_PAIRS = (("A", "B"), ("B", "C"), ("C", "D"), ("D", "A"))

RULES = """🪡 <b>Fadenfroh rules</b> (1-4 players, five rounds): draft fabric and materials, stitch three overlapping rows, score the rotating goals.
• <b>Market:</b> each round the market has one offer per player (1-3 cards), threads, needles and the thimble. On your turn take one material (thread / needle / thimble) or pass and take an offer; taking an offer ends your shopping. If everyone else has passed, you get all remaining material and must take the last offer.
• <b>Solo (1 player):</b> start alone to play the rulebook solo variant. After each shopping turn reveal a fabric card: same-colour halves discard the leftmost market card, different colours the rightmost, a feather circle or embroidery hoop returns one material instead (needle, thimble, then thread). If you did not take the thimble last round, reveal once before your first turn. Passing takes up to 2 adjacent market cards, then the rest of the market is cleared. At the end your total VP is rated: 100+ / 130+ / 150+.
• <b>Embroidery:</b> trade 3 threads for a draw of 3 cards and keep 1, repeatedly. Then place every card in one of your three rows: it must cover at least one half of an already placed card. Spend a needle to place a card next to a row without covering anything. Discard what you do not place.
• <b>Scoring:</b> rounds 2-5 score goal pairs A+B, B+C, C+D, D+A; every scored round also gives 2 VP per visible feather circle. Only visible halves and symbols count. Groups use orthogonal adjacency and ignore needles.
• <b>Round 5:</b> also choose goal B or C, score 2 VP per remaining material, and score each embroidery hoop (VP per matching symbol shown on the hoop). Ties are broken by the higher starting-card number.
• Commands: /fadenfroh_material &lt;thread|needle|thimble&gt;, /fadenfroh_pass &lt;offer&gt; (solo: &lt;card#&gt; [&lt;card#&gt;]), /fadenfroh_keep &lt;n&gt;, /fadenfroh_place &lt;card&gt; &lt;row&gt; &lt;side&gt; &lt;cover&gt; [needle], /fadenfroh_discard &lt;cards&gt;, /fadenfroh_bonus &lt;B|C&gt; (or use buttons/Mini App)."""


def _build_cards():
    """Deterministic 81-card deck matching the BGA sheet's half colours."""
    regular = [s for s in REGULAR for _ in range(22)]
    rng = random.Random(2762)
    rng.shuffle(regular)
    special = {5: (0, "feather"), 23: (1, "feather"),
               41: (0, "hoop"), 62: (1, "hoop")}
    out = []
    pos = 0
    for i, pair in enumerate(COLOR_GRID):
        halves = []
        for h, code in enumerate(pair):
            color = COLOR_CODE[code]
            syms = []
            if i in special and special[i][0] == h:
                kind = special[i][1]
                syms.append(kind)
                if kind == "hoop":
                    syms.append(REGULAR[(i + 3) % len(REGULAR)])
            else:
                count = (i + h * 2) % 3
                for _ in range(count):
                    syms.append(regular[pos % len(regular)])
                    pos += 1
            halves.append({"c": color, "s": syms})
        out.append({"id": i, "h": halves})
    return out


CARDS = _build_cards()


def name_of(g, user_id):
    return next((p["name"] for p in g["players"] if p["user_id"] == user_id), "player")


def new_player(user_id, name):
    return {"user_id": int(user_id), "name": name, "threads": 1, "needles": 1,
            "thimble": False, "supply": [], "rows": [], "score": 0,
            "start_no": 0, "passed": False, "bonus": None}


# Starting-card sheet (starting-cards.jpg): 4 columns (starting numbers
# 1-4) x 3 rows (white, yellow, purple). art = [column, sheet row].
_START_SHEET_ROW = {"white": 0, "yellow": 1, "purple": 2}


def _start_rows(player, start_no):
    player["start_no"] = start_no
    player["rows"] = []
    for row, color in enumerate(("yellow", "white", "purple")):
        a = {"id": f"s{row}", "h": 0, "c": color, "s": [], "start": True,
             "art": [start_no - 1, _START_SHEET_ROW[color]], "start_no": start_no}
        b = dict(a, h=1)
        player["rows"].append({"3": a, "4": b})


def solo_band(score):
    """Solo end-of-game rating from the rulebook (total VP)."""
    for threshold, text in SOLO_BANDS:
        if score >= threshold:
            return text
    return SOLO_BANDS[-1][1]


def new_game(chat_id, creator_id, creator_name, rng=None):
    g = {"chat_id": int(chat_id), "created_by": int(creator_id),
         "players": [new_player(creator_id, creator_name)],
         "phase": "lobby", "round": 0, "turn": 0, "current": 0,
         "market": {}, "deck": [], "discard": [], "goals": {},
         "active": [], "pass_order": [], "embroidery_order": [], "embroidery_pos": 0,
         "pending": None, "winner": None, "log": [], "board_message_id": None,
         "chat_type": "private", "solo": False, "solo_band": None}
    return g


def _rng(g):
    return g.get("_rng") or random


def draw(g):
    if not g["deck"]:
        if not g["discard"]:
            return None
        g["deck"] = list(g["discard"])
        g["discard"] = []
        _rng(g).shuffle(g["deck"])
    return g["deck"].pop()


def discard(g, card_id):
    g["discard"].append(card_id)


def start_game(g, events=None, rng=None, scoring="random"):
    if g["phase"] != "lobby":
        return "game already started"
    n = len(g["players"])
    if not 1 <= n <= MAX_PLAYERS:
        return f"Fadenfroh needs 1-{MAX_PLAYERS} players"
    # FB-0127: starting alone plays the rulebook solo variant.
    g["solo"] = (n == 1)
    g["solo_band"] = None
    ev = events if events is not None else []
    rnd = rng or _rng(g)
    g["deck"] = list(range(len(CARDS)))
    rnd.shuffle(g["deck"])
    g["discard"] = []
    g["round"] = 1
    g["turn"] = 1
    g["winner"] = None
    g["log"] = []
    if scoring == "beginner":
        g["goals"] = {k: v for k, v in zip("ABCD", (13, 2, 8, 9))}
    else:
        goals = [rnd.choice([n for n in SCORING_CARDS if SCORING_CARDS[n][0] == cat])
                 for cat in ("Berries", "Animals", "Flowers", "Colours")]
        rnd.shuffle(goals)
        g["goals"] = dict(zip("ABCD", goals))
    for i, p in enumerate(g["players"]):
        p["score"] = 0
        p["bonus"] = None
        _start_rows(p, i + 1)
    ev.append(f"🪡 Fadenfroh started!{' Solo mode — the rulebook solo variant.' if g['solo'] else ''} Goals: " + ", ".join(
        f"{k}={v}" for k, v in sorted(g["goals"].items())))
    _market_phase(g, ev, rnd)
    return None


def _market_phase(g, events, rnd=None):
    rnd = rnd or _rng(g)
    n = len(g["players"])
    # FB-0127: solo market (see SOLO_MARKET — the 1-player market card
    # is not in the repo, so this mirrors the 2-player material counts
    # with a single offer).
    solo_had_thimble = bool(g.get("solo") and g["players"] and g["players"][0]["thimble"])
    if g.get("solo"):
        threads = SOLO_MARKET["threads"]
        needles = SOLO_MARKET["needles"]
        sizes = SOLO_MARKET["offers"]
    else:
        threads = {2: 4, 3: 7, 4: 10}[n]
        needles = {2: 1, 3: 2, 4: 2}[n]
        sizes = {2: (3, 2), 3: (3, 2, 1), 4: (3, 2, 2, 1)}[n]
    offers = []
    for size in sizes:
        cards = []
        for _ in range(size):
            card = draw(g)
            if card is None:
                break
            cards.append(card)
        if cards:
            offers.append(cards)
    g["market"] = {"threads": threads, "needles": needles, "thimble": True,
                   "offers": offers}
    for p in g["players"]:
        p["passed"] = False
    starter = next((i for i, p in enumerate(g["players"]) if p["thimble"]), 0)
    g["current"] = starter
    g["players"][starter]["thimble"] = False
    g["market"]["thimble"] = True
    g["active"] = [i for i in range(n)]
    g["pass_order"] = []
    g["phase"] = "shopping"
    events.append(f"🛒 Round {g['round']} market: {threads} threads, {needles} needles, "
                  f"thimble, {len(offers)} offers. {g['players'][starter]['name']} starts.")
    if g.get("solo") and g["round"] > 1 and not solo_had_thimble:
        # Solo variant: not the starting player this round (the thimble
        # was not taken last round) — reveal once before the first turn.
        _solo_reveal(g, events, pre_turn=True)
    _shopping_auto(g, events)


def _solo_reveal(g, events, pre_turn=False):
    """Solo variant: reveal the top fabric card onto the discard pile.
    Same-colour halves discard the leftmost market card, different colours
    the rightmost; a feather circle or embroidery hoop returns one market
    material instead (needle, thimble, then thread)."""
    cid = draw(g)
    if cid is None:
        return
    discard(g, cid)
    card = CARDS[cid]
    when = "before your first turn" if pre_turn else "after your turn"
    halves = card["h"]
    special = any(s in ("feather", "hoop") for h in halves for s in h["s"])
    m = g["market"]
    if special:
        for key, label in (("needles", "a needle"), ("thimble", "the thimble"),
                           ("threads", "a thread")):
            if m.get(key):
                if key == "thimble":
                    m["thimble"] = False
                else:
                    m[key] -= 1
                events.append(f"🎴 Solo reveal {when}: {card_label(cid)} shows a "
                              f"special symbol — {label} goes back to the supply.")
                return
        events.append(f"🎴 Solo reveal {when}: {card_label(cid)} shows a special "
                      f"symbol, but the market has no material left.")
        return
    flat = [c for offer in m["offers"] for c in offer]
    if not flat:
        events.append(f"🎴 Solo reveal {when}: {card_label(cid)} — "
                      f"the market has no cards left.")
        return
    if halves[0]["c"] == halves[1]["c"]:
        gone = m["offers"][0].pop(0)
        if not m["offers"][0]:
            m["offers"].pop(0)
        side = "leftmost"
    else:
        gone = m["offers"][-1].pop()
        if not m["offers"][-1]:
            m["offers"].pop()
        side = "rightmost"
    discard(g, gone)
    events.append(f"🎴 Solo reveal {when}: {card_label(cid)} — the {side} market "
                  f"card ({card_label(gone)}) is discarded.")


def _shopping_auto(g, events):
    """Last active player gets the leftover material, then must take an offer."""
    if g.get("solo"):
        # Solo has no "last player takes the leftovers" rule — the solo
        # player takes materials freely and passes on their own terms.
        return
    m = g["market"]
    if len(g["active"]) == 1 and m["offers"]:
        idx = g["active"][0]
        p = g["players"][idx]
        got = []
        for kind in ("threads", "needles"):
            if m[kind]:
                n = m[kind]
                p[kind] += n
                got.append(f"{n} {kind}")
                m[kind] = 0
        if m.get("thimble"):
            p["thimble"] = True
            m["thimble"] = False
            got.append("thimble")
        if got:
            events.append(f"🎁 {p['name']} takes the remaining material: {', '.join(got)}.")
    g["current"] = g["active"][0] if g["active"] else 0


def _advance_shopping(g, events):
    if not g["active"] or (not g["market"]["offers"] and not _material_left(g["market"])):
        if g["active"]:
            events.append("🛒 The market is empty - embroidery begins.")
        g["phase"] = "embroidery"
        g["embroidery_order"] = list(g["pass_order"])
        g["embroidery_pos"] = 0
        events.append("🧵 Shopping is over - embroidery begins.")
        _embroidery_auto(g, events)
        return
    g["turn"] += 1
    _shopping_auto(g, events)


def _material_left(m):
    return bool(m["threads"] or m["needles"] or m.get("thimble"))


def take_material(g, idx, kind, events=None):
    if g["phase"] != "shopping" or idx != g["current"] or idx not in g["active"]:
        return "not your turn in the market"
    if len(g["active"]) == 1 and not g.get("solo"):
        return "you must take the last offer now"
    m = g["market"]
    key = {"thread": "threads", "needle": "needles", "thimble": "thimble"}.get(kind)
    if not key:
        return "take thread, needle or thimble"
    if key == "thimble":
        if not m["thimble"]:
            return "the thimble is not in the market"
        m["thimble"] = False
        g["players"][idx]["thimble"] = True
    else:
        if not m[key]:
            return "none left in the market"
        m[key] -= 1
        g["players"][idx][key] += 1
    ev = events if events is not None else []
    ev.append(f"🧶 {g['players'][idx]['name']} took a {kind}.")
    if g.get("solo"):
        _solo_reveal(g, ev)
    g["active"].append(g["active"].pop(0))
    _advance_shopping(g, ev)
    return None


def _solo_pass(g, idx, cards, ev):
    """Solo 'Pass and take offer': take up to 2 adjacent cards from the
    market, then discard the rest of the market and return its material
    to the general supply. Positions are 0-based in the flattened market."""
    flat = [c for offer in g["market"]["offers"] for c in offer]
    try:
        picks = sorted(int(c) for c in (cards or []))
    except (TypeError, ValueError):
        return "choose 1 or 2 adjacent market cards"
    if not flat:
        # The reveals ate the whole market — passing with no cards is fine.
        picks = []
    elif not 1 <= len(picks) <= 2 or any(p < 0 or p >= len(flat) for p in picks):
        return "choose 1 or 2 adjacent market cards"
    if len(picks) == 2 and picks[1] - picks[0] != 1:
        return "the two cards must be adjacent"
    taken = [flat[p] for p in picks]
    g["players"][idx]["supply"].extend(taken)
    for cid in flat:
        if cid not in taken:
            discard(g, cid)
    g["market"] = {"threads": 0, "needles": 0, "thimble": False, "offers": []}
    g["players"][idx]["passed"] = True
    g["active"].remove(idx)
    g["pass_order"].append(idx)
    if taken:
        ev.append(f"🙋 {g['players'][idx]['name']} took {len(taken)} card(s) from "
                  f"the market (solo) and the rest of the market is cleared.")
    else:
        ev.append(f"🙋 {g['players'][idx]['name']} passed with an empty market (solo).")
    _advance_shopping(g, ev)
    return None


def pass_offer(g, idx, offer, events=None, cards=None):
    if g["phase"] != "shopping" or idx != g["current"] or idx not in g["active"]:
        return "not your turn in the market"
    if g.get("solo"):
        return _solo_pass(g, idx, cards, events if events is not None else [])
    m = g["market"]
    try:
        offer = int(offer)
    except (TypeError, ValueError):
        return "bad offer"
    if not 0 <= offer < len(m["offers"]):
        return "that offer is not available"
    cards = m["offers"].pop(offer)
    g["players"][idx]["supply"].extend(cards)
    g["players"][idx]["passed"] = True
    g["active"].remove(idx)
    g["pass_order"].append(idx)
    ev = events if events is not None else []
    ev.append(f"🙋 {g['players'][idx]['name']} took an offer of {len(cards)} card(s) and is stitching.")
    _advance_shopping(g, ev)
    return None


def _embroidery_auto(g, events):
    """Advance automatic thread exchanges / finished players."""
    while g["embroidery_pos"] < len(g["embroidery_order"]):
        idx = g["embroidery_order"][g["embroidery_pos"]]
        p = g["players"][idx]
        if p["threads"] >= 3:
            p["threads"] -= 3
            drawn = [c for c in (draw(g) for _ in range(3)) if c is not None]
            g["pending"] = {"kind": "keep", "by": idx, "cards": drawn}
            events.append(f"🧶 {p['name']} traded 3 threads: choose 1 of {len(drawn)} cards.")
            return
        g["pending"] = {"kind": "place", "by": idx, "cards": list(p["supply"])}
        p["supply"] = []
        if not g["pending"]["cards"]:
            events.append(f"🧵 {p['name']} has nothing to stitch.")
            g["pending"] = None
            g["embroidery_pos"] += 1
            continue
        return
    g["phase"] = "scoring"
    g["pending"] = None
    _score_round(g, events)


def pending_options(g, idx):
    pend = g.get("pending")
    if not pend or pend.get("by") != idx:
        return []
    if pend["kind"] == "keep":
        # FB-0125: name the card, not "Keep card 1/2/3" — the player
        # cannot tell which card each option is.
        return [{"value": str(i), "label": f"Keep {card_label(pend['cards'][i])}"}
                for i in range(len(pend["cards"]))]
    if pend["kind"] == "place":
        out = []
        for i, cid in enumerate(pend["cards"]):
            for row in range(3):
                for option in placement_options(g, idx, cid, row):
                    side, cover, needle = option
                    # FB-0125: plain language — the old "row 1 L 1" /
                    # "row 1 R 2 +needle" shorthand was unreadable.
                    if needle:
                        how = "with a needle"
                    elif cover == 1:
                        how = "covers 1 half"
                    else:
                        how = "covers 2 halves"
                    out.append({"value": f"{i}:{row}:{side}:{cover}:{int(needle)}",
                                "label": f"{card_label(cid)} → row {row + 1} · "
                                         f"{'left' if side == 'left' else 'right'} end · "
                                         f"{how}",
                                "card": cid, "row": row})
        return out
    if pend["kind"] == "bonus":
        return [{"value": "B", "label": "Score goal B"},
                {"value": "C", "label": "Score goal C"}]
    return []


def apply_choice(g, idx, value, events=None):
    pend = g.get("pending")
    if not pend or pend.get("by") != idx:
        return "no choice pending for you"
    ev = events if events is not None else []
    if pend["kind"] == "keep":
        try:
            n = int(value)
        except (TypeError, ValueError):
            return "bad card number"
        if not 0 <= n < len(pend["cards"]):
            return "bad card number"
        cid = pend["cards"][n]
        g["players"][idx]["supply"].append(cid)
        for other in pend["cards"]:
            if other != cid:
                discard(g, other)
        ev.append(f"🪡 {g['players'][idx]['name']} kept {card_label(cid)}.")
        g["pending"] = None
        _embroidery_auto(g, ev)
        return None
    if pend["kind"] == "place":
        parts = str(value).split(":")
        if len(parts) != 5:
            return "bad placement"
        try:
            ci, row, side, cover = int(parts[0]), int(parts[1]), parts[2], int(parts[3])
            needle = parts[4] == "1"
        except ValueError:
            return "bad placement"
        if not 0 <= ci < len(pend["cards"]):
            return "bad card"
        cid = pend["cards"][ci]
        err = place_card(g, idx, cid, row, side, cover, needle, ev)
        if err:
            return err
        pend["cards"].pop(ci)
        if not pend["cards"]:
            g["pending"] = None
            g["embroidery_pos"] += 1
            _embroidery_auto(g, ev)
        return None
    if pend["kind"] == "bonus":
        if str(value).upper() not in ("B", "C"):
            return "choose B or C"
        g["players"][idx]["bonus"] = str(value).upper()
        ev.append(f"🎯 {g['players'][idx]['name']} scores goal {g['players'][idx]['bonus']}.")
        g["pending"] = None
        _bonus_auto(g, ev)
        return None
    return "unknown choice"


def _placement_targets(slots, side, cover, needle):
    cols = sorted(int(c) for c in slots)
    lo, hi = cols[0], cols[-1]
    if needle:
        gap = lo - 1 if side == "left" else hi + 1
        start = gap - 2 if side == "left" else gap + 1
    elif cover == 1:
        start = lo - 1 if side == "left" else hi
    else:
        start = lo if side == "left" else hi - 1
    return start, (start, start + 1), (None if not needle else gap)


def placement_options(g, idx, card_id, row, needle_ok=True):
    p = g["players"][idx]
    if not 0 <= row < 3 or g["phase"] != "embroidery":
        return []
    slots = p["rows"][row]
    if not slots:
        return []
    out = []
    for side in ("left", "right"):
        for cover in (1, 2):
            out.append((side, cover, False))
        if needle_ok and p["needles"] > 0:
            out.append((side, 0, True))
    return [o for o in out if _placement_valid(g, idx, card_id, row, *o)[0] is None]


def _placement_valid(g, idx, card_id, row, side, cover, needle):
    p = g["players"][idx]
    slots = p["rows"][row]
    _, targets, gap = _placement_targets(slots, side, cover, needle)
    if needle:
        if p["needles"] <= 0:
            return "no needle available", None
        if gap in slots or any(c in slots for c in targets):
            return "that space is occupied", None
        return None, (gap, targets)
    if any(slots.get(str(c), {}).get("needle") for c in targets):
        return "a needle blocks that space", None
    covered = [c for c in targets if str(c) in slots and not slots[str(c)].get("needle")]
    if not covered:
        return "a card must cover at least one placed half", None
    if cover == 2 and len(covered) < 2:
        return "this does not cover two halves", None
    return None, targets


def place_card(g, idx, card_id, row, side, cover, needle=False, events=None):
    pend = g.get("pending")
    if g["phase"] != "embroidery" or not pend or pend.get("by") != idx or pend["kind"] != "place":
        return "not your embroidery turn"
    if card_id not in pend["cards"] or side not in ("left", "right"):
        return "bad placement"
    if needle:
        cover = 0
    elif cover not in (1, 2):
        return "bad placement"
    err, targets = _placement_valid(g, idx, card_id, row, side, cover, needle)
    if err:
        return err
    p = g["players"][idx]
    slots = p["rows"][row]
    if needle:
        gap, targets = targets
        slots[str(gap)] = {"needle": True, "c": None, "s": []}
        p["needles"] -= 1
    card = CARDS[card_id]
    for h, col in enumerate(targets):
        half = dict(card["h"][h], id=card_id, h=h)
        slots[str(col)] = half
    ev = events if events is not None else []
    ev.append(f"🪡 {p['name']} stitched {card_label(card_id)} into row {row + 1}.")
    return None


def discard_supply(g, idx, card_ids, events=None):
    pend = g.get("pending")
    if not pend or pend.get("by") != idx or pend["kind"] != "place":
        return "not your embroidery turn"
    ev = events if events is not None else []
    for cid in card_ids:
        if cid in pend["cards"]:
            pend["cards"].remove(cid)
            discard(g, cid)
            ev.append(f"🗑 {g['players'][idx]['name']} discarded {card_label(cid)}.")
    if not pend["cards"]:
        g["pending"] = None
        g["embroidery_pos"] += 1
        _embroidery_auto(g, ev)
    return None


def _visible_halves(p):
    """Return rows of (column, half) for visible halves; needles are skipped."""
    rows = []
    for row in p["rows"]:
        out = []
        for col in sorted(row, key=int):
            half = row[col]
            if not half.get("needle"):
                out.append((int(col), half))
        rows.append(out)
    return rows


def _grid(p):
    return {(ri, col): half for ri, row in enumerate(_visible_halves(p))
            for col, half in row}


def _neighbours(grid, ri, col):
    for r, c in ((ri - 1, col), (ri + 1, col), (ri, col - 1), (ri, col + 1)):
        if (r, c) in grid:
            yield (r, c)


def _match_groups(grid, attr, value=None):
    def matches(h):
        return h["c"] == value if attr == "color" else value in h["s"]

    seen = set()
    groups = []
    for key, half in grid.items():
        if key in seen or not matches(half):
            continue
        stack = [key]
        seen.add(key)
        group = []
        while stack:
            k = stack.pop()
            group.append(grid[k])
            for nk in _neighbours(grid, *k):
                if nk not in seen and matches(grid[nk]):
                    seen.add(nk)
                    stack.append(nk)
        groups.append(group)
    return groups


def _counts(halves, symbols):
    c = {s: 0 for s in symbols}
    for half in halves:
        for s in half["s"]:
            if s in c:
                c[s] += 1
    return c


def _score_card(n, p):
    grid = _grid(p)
    halves = list(grid.values())
    berries = _counts(halves, BERRIES)
    animals = _counts(halves, ANIMALS)
    if n == 1:
        return max(0, 2 * berries["blueberry"] - berries["strawberry"])
    if n == 2:
        return 4 * min(berries.values())
    if n == 3:
        b = berries["blueberry"]
        s = berries["strawberry"]
        return (2 * b if b % 2 else 0) + (2 * s if s % 2 == 0 else 0)
    if n == 4:
        return (6 * len([g for g in _match_groups(grid, "symbol", "strawberry") if len(g) >= 3]) +
                9 * len([g for g in _match_groups(grid, "symbol", "blueberry") if len(g) >= 4]))
    if n == 5:
        total = 0
        for key, half in grid.items():
            for s in half["s"]:
                if s in ANIMALS and not any(a in grid[nk]["s"]
                                            for nk in _neighbours(grid, *key)
                                            for a in ANIMALS):
                    total += 3
        return total
    if n == 6:
        total = sum(animals.values())
        return 2 * total + (total if len(set(animals.values())) == 3 else 0)
    if n == 7:
        vals = list(animals.values())
        m = max(vals)
        return 4 * m - (sum(vals) - m)
    if n == 8:
        return sum(animals.values()) + 6 * min(animals.values())
    if n == 9:
        total = 0
        for row in _visible_halves(p):
            kinds = {s for _, h in row for s in h["s"] if s in FLOWERS}
            total += {2: 4, 3: 9, 4: 15}.get(len(kinds), 0)
        return total
    if n == 10:
        cols = sorted({c for _, c in grid})
        total = 0
        for col in cols:
            best = 0
            for flower in FLOWERS:
                cnt = sum(1 for (ri, c), h in grid.items()
                          if c == col and flower in h["s"])
                best = max(best, {1: 2, 2: 7, 3: 12}.get(cnt, 0))
            total += best
        return total
    if n == 11:
        total = 0
        for flower in FLOWERS:
            for group in _match_groups(grid, "symbol", flower):
                size = len(group)
                if size >= 4:
                    total += 18
                elif size == 3:
                    total += 11
                elif size == 2:
                    total += 5
        return total
    if n == 12:
        ends = []
        for row in _visible_halves(p):
            if row:
                ends.append(row[0][1])
                if len(row) > 1:
                    ends.append(row[-1][1])
        n_flowers = sum(1 for h in ends if any(s in FLOWERS for s in h["s"]))
        return {2: 4, 3: 8, 4: 13, 5: 18, 6: 24}.get(n_flowers, 0)
    if n == 13:
        groups = [g for color in COLORS for g in _match_groups(grid, "color", color)]
        return 2 * max((len(g) for g in groups), default=0)
    if n == 14:
        return 5 * sum(1 for color in COLORS for g in _match_groups(grid, "color", color)
                       if len(g) >= 4)
    if n == 15:
        total = 0
        for key, half in grid.items():
            if not any(grid[nk]["c"] == half["c"] for nk in _neighbours(grid, *key)):
                total += 1
        if total >= 12:
            total += 3
        if total >= 16:
            total += 7
        return total
    if n == 16:
        purple = max((len(g) for g in _match_groups(grid, "color", "purple")), default=0)
        white = max((len(g) for g in _match_groups(grid, "color", "white")), default=0)
        return max(0, 2 * purple - 2 * white)
    return 0


def score_details(p, card_no):
    return _score_card(card_no, p)


def _score_round(g, events):
    rnd = g["round"]
    if rnd == 1:
        events.append("📝 Round 1 has no scoring.")
        _next_round(g, events)
        return
    pairs = ROUND_PAIRS[rnd - 2]
    for i, p in enumerate(g["players"]):
        total = sum(_score_card(g["goals"][letter], p) for letter in pairs)
        feathers = sum(1 for h in _grid(p).values() if "feather" in h["s"])
        total += 2 * feathers
        p["score"] += total
        events.append(f"🎯 {p['name']} scored {total} ({pairs[0]}+{pairs[1]}, "
                      f"{feathers} feather{'s' if feathers != 1 else ''}).")
    if rnd == ROUNDS:
        g["phase"] = "bonus"
        g["pending"] = next(({"kind": "bonus", "by": i} for i, p in enumerate(g["players"])
                             if p["bonus"] is None), None)
        if g["pending"] is None:
            _bonus_auto(g, events)
        else:
            events.append("🎯 Final round: choose goal B or C (or tap a button).")
    else:
        _next_round(g, events)


def _bonus_auto(g, events):
    pend = next(({"kind": "bonus", "by": i} for i, p in enumerate(g["players"])
                 if p["bonus"] is None), None)
    if pend:
        g["phase"] = "bonus"
        g["pending"] = pend
        return
    for i, p in enumerate(g["players"]):
        extra = _score_card(g["goals"][p["bonus"]], p)
        material = p["threads"] + p["needles"] + (1 if p["thimble"] else 0)
        extra += 2 * material
        grid = _grid(p)
        hoop_pts = 0
        for half in grid.values():
            if "hoop" in half["s"]:
                for s in half["s"]:
                    if s in REGULAR:
                        hoop_pts += 2 * sum(1 for h in grid.values() if s in h["s"])
        extra += hoop_pts
        p["score"] += extra
        events.append(f"🏁 {p['name']} scored {extra} final bonus (B/C, {material} material, "
                      f"{hoop_pts} hoop points).")
    best = max(p["score"] for p in g["players"])
    if g.get("solo"):
        # Solo has no winner — the total VP is rated by the rulebook bands.
        g["solo_band"] = solo_band(best)
        g["winner"] = 0
        g["phase"] = "game_end"
        g["pending"] = None
        events.append(f"🏁 Solo result: {best} VP — {g['solo_band']}")
        return
    tied = [i for i, p in enumerate(g["players"]) if p["score"] == best]
    g["winner"] = max(tied, key=lambda i: g["players"][i]["start_no"]) if len(tied) > 1 else tied[0]
    g["phase"] = "game_end"
    g["pending"] = None
    events.append(f"🏆 {g['players'][g['winner']]['name']} wins with {best} VP!")


def _next_round(g, events):
    g["round"] += 1
    g["turn"] += 1
    _market_phase(g, events)


def current_index(g):
    if g["phase"] in ("shopping", "embroidery"):
        pend = g.get("pending")
        if pend and g["phase"] == "embroidery":
            return pend["by"]
        if g["phase"] == "embroidery" and g["embroidery_pos"] < len(g["embroidery_order"]):
            return g["embroidery_order"][g["embroidery_pos"]]
        return g["current"] if g["phase"] == "shopping" else None
    if g["phase"] == "bonus" and g.get("pending"):
        return g["pending"]["by"]
    return None


def card_name(cid):
    card = CARDS[int(cid)]
    return " / ".join(COLOR_ICONS[h["c"]] + " " +
                      (", ".join(SYMBOL_ICONS[s] for s in h["s"]) or "—")
                      for h in card["h"])


def card_label(cid):
    return f"#{int(cid) + 1} {card_name(cid)}"


def board_lines(g):
    if g["phase"] == "lobby":
        yield f"🪡 Fadenfroh lobby: {len(g['players'])}/{MAX_PLAYERS} players."
        for p in g["players"]:
            yield f"• {p['name']}"
        if len(g["players"]) == 1:
            yield "▶️ Start now to play solo."
        return
    yield f"🪡 Fadenfroh{' (solo)' if g.get('solo') else ''} - round {g['round']}/5 · phase: {g['phase']}"
    yield "🎯 Goals: " + " ".join(f"{k}={g['goals'][k]}" for k in "ABCD")
    m = g["market"]
    yield (f"🛒 Market: 🧵{m['threads']} 🪡{m['needles']} "
           f"{'🟘' if m.get('thimble') else ''} · offers: " +
           (" ".join(f"[{i}] {len(c)} cards" for i, c in enumerate(m["offers"])) or "none"))
    for i, p in enumerate(g["players"]):
        rows = []
        for row in _visible_halves(p):
            rows.append(" ".join(f"{h['c'][0]}{''.join(SYMBOL_ICONS[s] for s in h['s'])}"
                                 for _, h in row))
        yield (f"{'▶' if current_index(g) == i else '·'} <b>{html.escape(p['name'])}</b> "
               f"{p['score']} VP · 🧵{p['threads']} 🪡{p['needles']} "
               f"{'🟘' if p['thimble'] else ''} · cards: {len(p['supply'])}")
        yield "   " + (" | ".join(rows) if rows else "empty")
    if g["phase"] == "game_end" and g.get("solo"):
        p = g["players"][0]
        yield f"🏁 Solo: {p['score']} VP — {g.get('solo_band') or ''}"
    if g.get("log"):
        yield "📜 " + " · ".join(html.escape(e) for e in g["log"][-3:])


def board_json(g, viewer_id=None):
    """Public board with private hands filtered to the viewer."""
    out = {"chat_id": g["chat_id"], "phase": g["phase"], "round": g["round"],
           "turn": g["turn"], "actor": current_index(g), "goals": dict(g["goals"]),
           "solo": bool(g.get("solo")), "solo_band": g.get("solo_band"),
           "market": {"threads": g["market"].get("threads", 0),
                      "needles": g["market"].get("needles", 0),
                      "thimble": bool(g["market"].get("thimble")),
                      "offers": [list(c) for c in g["market"].get("offers", [])]},
           "log": list(g["log"][-12:]), "winner": g["winner"],
           "players": [], "options": [], "pending": None}
    pend = g.get("pending")
    if pend:
        out["pending"] = {"kind": pend["kind"], "by": pend["by"]}
        if viewer_id is not None and viewer_id == g["players"][pend["by"]]["user_id"]:
            # Bonus pendings carry no cards; a replay frame (or a poll)
            # landing on the viewer's own B/C choice must not KeyError.
            out["pending"]["cards"] = list(pend.get("cards", []))
        out["options"] = (pending_options(g, pend["by"])
                          if viewer_id == g["players"][pend["by"]]["user_id"] else [])
    for i, p in enumerate(g["players"]):
        show = p["user_id"] == viewer_id  # supply is private (TV)
        out["players"].append({
            "user_id": p["user_id"], "name": p["name"], "score": p["score"],
            "threads": p["threads"], "needles": p["needles"], "thimble": p["thimble"],
            "start_no": p["start_no"], "supply_count": len(p["supply"]),
            "supply": list(p["supply"]) if show else [],
            "rows": [[{"col": int(c), **h} for c, h in sorted(row.items(), key=lambda kv: int(kv[0]))]
                     for row in p["rows"]],
            "bonus": p["bonus"], "passed": p["passed"],
        })
    out["cards"] = {str(c["id"]): {"name": card_name(c["id"]),
                                   "colors": [h["c"] for h in c["h"]],
                                   "symbols": [list(h["s"]) for h in c["h"]]}
                    for c in CARDS}
    out["scoring"] = {str(k): {"category": SCORING_CARDS[k][0], "text": SCORING_CARDS[k][1]}
                      for k in SCORING_CARDS}
    out["symbols"] = {"icons": SYMBOL_ICONS, "colors": COLOR_ICONS}
    return out


# ------------------------------------------------------------ NPC autoplay
# FB-0302: an NPC seat plays by itself instead of waiting for a human to
# play for it — same pattern as solstis/knarr/fugu autoplay_npcs.
# pending_options/apply_choice cover only the embroidery/bonus choices
# (keep/place/bonus); shopping (take_material/pass_offer, incl. the
# solo adjacent-cards pass) and discard_supply are separate decision
# points, so autoplay drives all of them. The actor is current_index.

def _is_npc(p):
    # Mirrors bot.py _is_npc: the npc flag, or the legacy sentinel id.
    return bool(p.get("npc") or p.get("user_id") == -1)


def _npc_goal_weights(g):
    """How many more times each goal letter will score (the round-5
    B/C bonus counts half for each, since the NPC will pick the better)."""
    weights = {letter: 0.0 for letter in "ABCD"}
    for rnd in range(max(g["round"], 2), ROUNDS + 1):
        for letter in ROUND_PAIRS[rnd - 2]:
            weights[letter] += 1.0
    weights["B"] += 0.5
    weights["C"] += 0.5
    return weights


def _npc_board_value(g, p):
    """Estimated remaining value of a player's stitched rows: every goal
    weighted by its remaining scorings, visible feathers (2 VP at each
    scored round, discounted for cover risk) and hoop potential."""
    weights = _npc_goal_weights(g)
    value = sum(weights[letter] * _score_card(g["goals"][letter], p)
                for letter in "ABCD" if letter in g["goals"])
    grid = _grid(p)
    scored_rounds = max(0, ROUNDS - max(g["round"], 2) + 1)
    feathers = sum(1 for h in grid.values() if "feather" in h["s"])
    value += 1.2 * scored_rounds * feathers
    for half in grid.values():
        if "hoop" in half["s"]:
            for s in half["s"]:
                if s in REGULAR:
                    value += 1.0 * sum(1 for h in grid.values() if s in h["s"])
    return value


def _npc_place_delta(g, idx, cid, row, side, cover, needle, base=None):
    """Board-value change from stitching cid at one placement, simulated
    on a copy of just the player's rows (no pending/phase side effects)."""
    p = g["players"][idx]
    sim = dict(p, rows=copy.deepcopy(p["rows"]))
    slots = sim["rows"][row]
    _, targets, gap = _placement_targets(slots, side, cover, needle)
    if needle:
        slots[str(gap)] = {"needle": True, "c": None, "s": []}
    card = CARDS[cid]
    for h, col in enumerate(targets):
        slots[str(col)] = dict(card["h"][h], id=cid, h=h)
    if base is None:
        base = _npc_board_value(g, p)
    delta = _npc_board_value(g, sim) - base
    if needle:
        delta -= 1.5  # a needle is final-round material and flexibility
    elif cover == 1:
        delta += 0.2  # extending the row keeps future options open
    return delta


def _npc_best_placement(g, idx, cid):
    """(delta, row, side, cover, needle) of the best legal placement of
    a card on the NPC's rows, or None if it cannot be placed at all.
    Works in any phase (shopping offer valuation included), unlike
    placement_options which requires the embroidery phase."""
    best = None
    base = _npc_board_value(g, g["players"][idx])
    for row in range(3):
        if not g["players"][idx]["rows"][row]:
            continue
        options = [(side, cover, False) for side in ("left", "right")
                   for cover in (1, 2)]
        if g["players"][idx]["needles"] > 0:
            options += [(side, 0, True) for side in ("left", "right")]
        for side, cover, needle in options:
            if _placement_valid(g, idx, cid, row, side, cover, needle)[0]:
                continue
            delta = _npc_place_delta(g, idx, cid, row, side, cover, needle, base)
            if best is None or delta > best[0]:
                best = (delta, row, side, cover, needle)
    return best


def _npc_card_value(g, idx, cid, exact=True):
    """Value of gaining a card: its best placement delta, floored by a
    small intrinsic value for its symbols (it may fit better after the
    cards stitched before it). Shopping offer valuation uses the
    intrinsic value only — simulating every offer card's placements on
    every shopping turn is needlessly slow for a rough comparison."""
    intrinsic = 0.4
    for half in CARDS[cid]["h"]:
        for s in half["s"]:
            intrinsic += {"feather": 3.0, "hoop": 2.0}.get(s, 0.7)
    if not exact:
        return intrinsic
    best = _npc_best_placement(g, idx, cid)
    return max(best[0] if best else 0.0, intrinsic)


def _npc_material_values(g, idx):
    p = g["players"][idx]
    m = g["market"]
    values = {}
    if m["threads"]:
        # 3 threads trade for draw-3-keep-1; completing a set is best.
        values["thread"] = 2.0 if p["threads"] % 3 == 2 else 1.1
    if m["needles"]:
        values["needle"] = 1.8 if p["needles"] == 0 else 1.2 if p["needles"] == 1 else 0.7
    if m.get("thimble"):
        # First player next round, and 2 VP of final material in round 5.
        values["thimble"] = 1.7
    return values


def _npc_shopping_move(g, idx, ev, rng):
    """One shopping decision: take a material or pass for an offer.
    Returns an error string or None."""
    p = g["players"][idx]
    m = g["market"]
    offers = m["offers"]
    if g.get("solo"):
        flat = [c for offer in offers for c in offer]
        materials = _npc_material_values(g, idx)
        # Each material taken triggers a reveal that may eat a market
        # card, so stop shopping while a good adjacent pair remains.
        if materials and len(flat) > 2:
            kind = max(materials, key=lambda k: materials[k] + rng.uniform(0, 0.1))
            err = take_material(g, idx, kind, ev)
            if err is None:
                return None
        if not flat:
            return pass_offer(g, idx, -1, ev, cards=[])
        values = [_npc_card_value(g, idx, cid, exact=False) for cid in flat]
        if len(flat) == 1:
            picks = [0]
        else:
            start = max(range(len(flat) - 1),
                        key=lambda i: values[i] + values[i + 1] + rng.uniform(0, 0.1))
            picks = [start, start + 1]
        return pass_offer(g, idx, -1, ev, cards=picks)
    offer_values = [sum(_npc_card_value(g, idx, cid, exact=False) for cid in offer) * 0.8
                    for offer in offers]
    best_offer = max(range(len(offers)),
                     key=lambda i: offer_values[i] + rng.uniform(0, 0.1)) \
        if offers else None
    materials = _npc_material_values(g, idx)
    # The last active player must take the last offer (leftovers were
    # already handed over by _shopping_auto).
    if len(g["active"]) == 1 or not materials:
        if best_offer is not None:
            return pass_offer(g, idx, best_offer, ev)
        # No offers and no material: shopping should have auto-advanced;
        # report it rather than inventing a move.
        return "nothing to take in the market"
    # Take material while it lasts — it is free, and passing early only
    # pays for a clearly better offer or when already well stocked.
    rich = (p["threads"] >= 3 and p["needles"] >= 1) or p["threads"] >= 6
    if best_offer is not None and (offer_values[best_offer] >= 7.0
                                   or (rich and offer_values[best_offer] >= 4.0
                                       and len(offers[best_offer]) >= 2)):
        err = pass_offer(g, idx, best_offer, ev)
        if err is None:
            return None
    kind = max(materials, key=lambda k: materials[k] + rng.uniform(0, 0.1))
    err = take_material(g, idx, kind, ev)
    if err is None:
        return None
    if best_offer is not None:
        return pass_offer(g, idx, best_offer, ev)
    return err


def _npc_pending_move(g, idx, ev, rng):
    """One keep/place/bonus decision. Returns an error string or None."""
    pend = g["pending"]
    kind = pend["kind"]
    if kind == "bonus":
        choice = max("BC", key=lambda letter:
                     _score_card(g["goals"][letter], g["players"][idx]))
        return apply_choice(g, idx, choice, ev)
    if kind == "keep":
        if not pend["cards"]:
            # Deck and discard both ran dry mid-exchange: no legal keep
            # exists, so clear the pending like an empty place pending
            # is cleared, instead of stalling forever.
            g["pending"] = None
            _embroidery_auto(g, ev)
            return None
        best = max(range(len(pend["cards"])),
                   key=lambda i: _npc_card_value(g, idx, pend["cards"][i])
                   + rng.uniform(0, 0.5))
        return apply_choice(g, idx, best, ev)
    if kind == "place":
        # Place the card whose best placement gains most; discard a card
        # only when every placement of every held card clearly hurts
        # (or a card cannot be placed at all).
        ranked = []
        for ci, cid in enumerate(pend["cards"]):
            best = _npc_best_placement(g, idx, cid)
            ranked.append((best[0] if best else None, ci, cid, best))
        placeable = [r for r in ranked if r[3] is not None]
        if placeable:
            delta, ci, cid, (_, row, side, cover, needle) = max(
                placeable, key=lambda r: r[0] + rng.uniform(0, 0.75))
            if delta >= -3.0:
                value = f"{ci}:{row}:{side}:{cover}:{int(needle)}"
                err = apply_choice(g, idx, value, ev)
                if err is None:
                    return None
                # Fall through to discarding if the engine disagrees.
        worst = min(ranked, key=lambda r: (r[0] is not None, r[0] or 0.0))
        return discard_supply(g, idx, [worst[2]], ev)
    return f"unknown pending {kind}"


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play NPC turns until a human must act or the game ends.

    Covers every NPC decision point: shopping (take_material /
    pass_offer, including the solo adjacent-cards pass and the forced
    last-offer take), embroidery keep/place/discard, and the final
    B/C bonus choice. NPC moves are appended to `events` when given;
    with no events list they are kept in g["log"] (capped, and shown
    by board_lines/board_json) so a board-poll unstick call does not
    lose them. Returns the game.

    Replay ticks (as Yahtzee, 50ce78c): when on_step is given it is
    called with the game once before the first NPC decision (the
    NPC-to-move frame), then after each distinct decision — material
    taken, offer passed, keep/place/discard, B/C bonus — so the
    caller can snapshot the board and the Mini App can tick through
    the shopping and stitching instead of seeing it land instantly.
    Automatic cascades inside a decision (leftover material, scoring,
    the next round's market) ride along with that decision's frame.
    The last call sees the final state. on_step must not mutate."""
    rng = rng or random
    ev = events if events is not None else g.setdefault("log", [])
    guard = 0
    started = False
    while g["phase"] not in ("lobby", "game_end") and guard < 5000:
        guard += 1
        idx = current_index(g)
        if idx is None or not _is_npc(g["players"][idx]):
            break
        if g["phase"] == "shopping":
            move = _npc_shopping_move
        elif g.get("pending"):
            move = _npc_pending_move
        else:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        err = move(g, idx, ev, rng)
        if err is not None:
            break
        if on_step is not None:
            on_step(g)
    if events is None and len(ev) > 50:
        del ev[:-50]
    return g
