"""Citadels Duel engine (FB-0333).

Pure, serialisable-dict engine for Citadels Duel (Guillaume
Montiage & Manuel Rozoy, after Bruno Faidutti's Citadels;
Z-Man/Asmodee), following the official rulebook
(assets/citadelsduel/rulebook.pdf) and the Board Game Arena
implementation (release 261012-1718, table 966476730; client
JS/CSS + sprites in sources/citadelsduel/bga/).

Exactly 2 players, white and black, build ONE shared 4x4 city.
Each district tile is double-sided: the side up (white/black
border on BGA's sheet) shows who controls it.  Setup: 2 of the
4 starting Houses side by side (one controlled by each player),
each player draws 3 Unique districts and keeps 2, the 16 basic
districts form a row of 4 stacks of 4, council seats start 5/4
(the 5-seat player takes 2 gold, the other 4), 25 gold total.

Each round: Draft (deal 4 characters each, 1 discarded; keep 2,
pass 2; then discard 1 of the 4 in hand, leaving 3), Resolve
(characters called 1-9: Assassin, Thief, King, Abbot, Merchant,
Architect, Diplomat, Warlord, Queen), Expansion (most council
seats: +3 gold and build; other: +2 gold or build).  Building:
pay the cost, place edge-adjacent to the city inside a 4x4
bounding box, your colour up; build bonus = 1 gold from the
supply on the new tile per adjacent district of the same
district colour (whoever controls it).  The King's Guard
protects its district and touching districts from the Thief,
Diplomat and Warlord.  The game ends the instant the 4x4 grid
is full: score = cost of districts you control + gold on them
+ 1 per 2 council seats; ties on gold in pile, then seats.

District costs were read off BGA's districts.png sprite (coin
stack on each tile; every colour runs 1-2-3-4, Houses cost 1).
Approximations, noted honestly: draft/unique choices are made
sequentially in the bot (hidden from the opponent) rather than
simultaneously; an Expansion seat tie goes to the player who
did not lead the previous Expansion (white first) as the
rulebook does not say; School of Magic counts as the colour
that helps its controller most in each check.
"""
import copy
import itertools
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 2
TOTAL_GOLD = 25
TOTAL_SEATS = 9
GRID = 4

COLORS = ("noble", "religious", "commercial", "military",
          "unique")
COLOR_EMOJI = {"noble": "👑", "religious": "⛪",
               "commercial": "🪙", "military": "⚔️",
               "unique": "🟣"}
# id -> (name, colour, cost, sprite [col,row] white side;
#        black side is the same cell 4 rows down on the sheet)
_DISTRICT_ROWS = [
    ("Noble House", "noble", 1), ("Religious House", "religious", 1),
    ("Commercial House", "commercial", 1),
    ("Military House", "military", 1),
    ("Castle", "noble", 3), ("Manor", "noble", 2),
    ("Palace", "noble", 4), ("Villa", "noble", 1),
    ("Cathedral", "religious", 4), ("Church", "religious", 2),
    ("Monastery", "religious", 3), ("Temple", "religious", 1),
    ("Harbor", "commercial", 4), ("Market", "commercial", 3),
    ("Tavern", "commercial", 1), ("Trading Post", "commercial", 2),
    ("Barracks", "military", 3), ("Fortress", "military", 4),
    ("Prison", "military", 2), ("Watchtower", "military", 1),
    ("Armory", "unique", 2), ("Capitol", "unique", 2),
    ("Imperial Treasury", "unique", 2), ("Ivory Tower", "unique", 4),
    ("Library", "unique", 4), ("Public House", "unique", 2),
    ("School of Magic", "unique", 4), ("Statue", "unique", 2),
    ("Thieves' Den", "unique", 3), ("Wishing Well", "unique", 2),
]
DISTRICTS = {}
for _i, (_name, _color, _cost) in enumerate(_DISTRICT_ROWS):
    DISTRICTS[_i + 1] = {"name": _name, "color": _color,
                         "cost": _cost,
                         "cell": [_i % 8, _i // 8]}
HOUSES = [1, 2, 3, 4]
BASIC = list(range(5, 21))          # 16 basic districts
UNIQUE = list(range(21, 31))        # 10 unique districts
UNIQUE_TEXT = {
    21: "After built, you may move the King's Guard here.",
    22: "After built, gain 2 council seats.",
    23: "After built, place an additional 2 gold on it.",
    24: "Can't be targeted by the 2, 7 and 8 characters.",
    25: "Build bonuses add 2 gold instead of 1.",
    26: "After built, players with fewer than 3 gold gain 2.",
    27: "Counts as any one colour for character effects.",
    28: "Free to build if adjacent to a 4-cost district "
        "you control.",
    29: "After built, take all gold from 1 unprotected "
        "district into your pile.",
    30: "After built, you may pay 1 gold to build again.",
}
CHARACTERS = {
    1: ("Assassin", "Call a character; if your opponent has "
        "it, they discard it."),
    2: ("Thief", "Call a character; if your opponent has it, "
        "steal up to 3 gold from their pile and/or "
        "unprotected districts."),
    3: ("King", "Gain 1 council seat +1 per Noble district "
        "you control; move the King's Guard and place 1 gold "
        "on its district."),
    4: ("Abbot", "If you have less gold than your opponent, "
        "they give you 1. Build 1 district, -1 per Religious "
        "district you control."),
    5: ("Merchant", "Gain 3 gold; place 1 gold from the "
        "supply on up to 2 Commercial districts you control."),
    6: ("Architect", "Build up to 2 districts; one costs "
        "1 less."),
    7: ("Diplomat", "Take control of a district by losing "
        "council seats equal to its value, or gain 2 seats."),
    8: ("Warlord", "Take control of a district by paying "
        "its value -1 per Military district you control, or "
        "move the King's Guard."),
    9: ("Queen", "Gain 1 council seat per district colour "
        "you control."),
}
PLAYER_COLORS = ("white", "black")
COLOR_MARK = ("⚪", "⚫")


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "gold": 0,
            "unique": [], "unique_draw": [], "hand": [],
            "kept": None, "passed": None, "discarded": False}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby",
            "players": [new_player(creator_id, creator_name)],
            "city": {}, "row": [], "seats": [0, 0],
            "guard": None, "supply": TOTAL_GOLD, "round": 0,
            "call": 0, "actor": None, "pending": None,
            "expansion_leader": None, "last_leader": 1,
            "winners": [], "events": []}


def _event(g, text):
    g.setdefault("events", []).append(text)
    g["events"] = g["events"][-40:]


def _gain_gold(g, idx, n):
    take = max(0, min(n, g["supply"]))
    g["supply"] -= take
    g["players"][idx]["gold"] += take
    return take


def _gain_seats(g, idx, n):
    """Flip up to n seats to idx; returns how many flipped."""
    flipped = 0
    for _ in range(n):
        if g["seats"][1 - idx] > 0:
            g["seats"][1 - idx] -= 1
            g["seats"][idx] += 1
            flipped += 1
    return flipped


def start_game(g, rng=None):
    rng = rng or random
    if g["phase"] != "lobby":
        return "already started"
    if len(g["players"]) != 2:
        return "Citadels Duel is exactly 2 players"
    houses = rng.sample(HOUSES, 2)
    g["city"] = {"0,0": {"id": houses[0], "owner": 0, "gold": 0},
                 "1,0": {"id": houses[1], "owner": 1, "gold": 0}}
    basics = BASIC[:]
    rng.shuffle(basics)
    g["row"] = [basics[i * 4:(i + 1) * 4] for i in range(4)]
    uniques = UNIQUE[:]
    rng.shuffle(uniques)
    for i, p in enumerate(g["players"]):
        p["unique_draw"] = uniques[i * 3:(i + 1) * 3]
        p["unique"] = []
    white_seats = rng.choice([4, 5])
    g["seats"] = [white_seats, TOTAL_SEATS - white_seats]
    g["supply"] = TOTAL_GOLD
    for i in range(2):
        _gain_gold(g, i, 2 if g["seats"][i] == 5 else 4)
    g["guard"] = None
    g["round"] = 1
    g["phase"] = "setup_unique"
    g["actor"] = 0
    _event(g, "🏰 The city is founded: "
           f"{DISTRICTS[houses[0]]['name']} ⚪ / "
           f"{DISTRICTS[houses[1]]['name']} ⚫. "
           "Keep 2 of your 3 Unique districts.")
    return None


def actor_index(g):
    if g["phase"] in ("lobby", "game_end"):
        return None
    return g.get("actor")


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ------------------------------------------------------------ city
def _pos(key):
    x, y = key.split(",")
    return int(x), int(y)


def _key(x, y):
    return f"{x},{y}"


def _adjacent_keys(x, y):
    return [_key(x + dx, y + dy)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]


def _controlled(g, idx):
    return [c for c in g["city"].values() if c["owner"] == idx]


def _color_count(g, idx, color):
    n = sum(1 for c in _controlled(g, idx)
            if DISTRICTS[c["id"]]["color"] == color)
    # School of Magic counts as any one colour.
    if color != "unique" and any(c["id"] == 27
                                 for c in _controlled(g, idx)):
        n += 1
    return n


def _protected_keys(g):
    if not g.get("guard"):
        return set()
    x, y = _pos(g["guard"])
    return {g["guard"]} | set(_adjacent_keys(x, y))


def _targetable(g, key):
    """Diplomat/Warlord/Thief target: unprotected, not Ivory."""
    cell = g["city"].get(key)
    return bool(cell) and cell["id"] != 24 \
        and key not in _protected_keys(g)


def _value(cell):
    return DISTRICTS[cell["id"]]["cost"] + cell["gold"]


def _legal_cells(g):
    cells = set()
    xs = [_pos(k)[0] for k in g["city"]]
    ys = [_pos(k)[1] for k in g["city"]]
    for k in g["city"]:
        x, y = _pos(k)
        for nk in _adjacent_keys(x, y):
            if nk in g["city"]:
                continue
            nx, ny = _pos(nk)
            if max(xs + [nx]) - min(xs + [nx]) < GRID and \
                    max(ys + [ny]) - min(ys + [ny]) < GRID:
                cells.add(nk)
    return sorted(cells, key=_pos)


def _build_cost(g, idx, district_id, cell_key, discount):
    cost = DISTRICTS[district_id]["cost"]
    if district_id == 28:  # Statue
        x, y = _pos(cell_key)
        for nk in _adjacent_keys(x, y):
            c = g["city"].get(nk)
            if c and c["owner"] == idx and \
                    DISTRICTS[c["id"]]["cost"] == 4:
                return 0
    return max(0, cost - discount)


def _build_options(g, idx, discount, discount_optional=False):
    """Build option ids: build:<src>:<x>,<y>[:d] where src is
    row0..row3 or uniq<id>; :d spends the optional discount."""
    opts = []
    sources = []
    for i, stack in enumerate(g["row"]):
        if stack:
            sources.append((f"row{i}", stack[0]))
    for uid in g["players"][idx]["unique"]:
        sources.append((f"uniq{uid}", uid))
    gold = g["players"][idx]["gold"]
    for src, did in sources:
        for cell in _legal_cells(g):
            variants = [(discount, "")]
            if discount_optional and discount:
                variants = [(0, ""), (discount, ":d")]
            for disc, suffix in variants:
                cost = _build_cost(g, idx, did, cell, disc)
                if cost <= gold:
                    opts.append((cost, _opt(
                        f"build:{src}:{cell}{suffix}",
                        f"🏗 {DISTRICTS[did]['name']} "
                        f"({cost}🪙) → {cell}"
                        + (" [discount]" if suffix else ""))))
    # Cheapest first: Telegram fallback keyboards truncate.
    return [o for _, o in sorted(opts, key=lambda t: t[0])]


def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


# ------------------------------------------------------------ flow
def _start_draft(g, rng):
    deck = list(range(1, 10))
    rng.shuffle(deck)
    for i, p in enumerate(g["players"]):
        p["hand"] = sorted(deck[i * 4:(i + 1) * 4])
        p["kept"] = None
        p["passed"] = None
        p["discarded"] = False
    g["phase"] = "draft_keep"
    g["actor"] = 0
    g["pending"] = None
    _event(g, f"🃏 Round {g['round']} draft: keep 2 "
              "characters, pass 2.")


def _advance_call(g, rng):
    """Move to the next called character who is held; auto-
    resolve the Queen; fall through to Expansion."""
    while True:
        g["call"] += 1
        if g["call"] > 9:
            _start_expansion(g)
            return
        holder = next((i for i, p in enumerate(g["players"])
                       if g["call"] in p["hand"]), None)
        if holder is None:
            continue
        name = CHARACTERS[g["call"]][0]
        _event(g, f"{g['call']}. {name} — "
                  f"{g['players'][holder]['name']}!")
        g["actor"] = holder
        if g["call"] == 9:  # Queen: no choice
            colors = {DISTRICTS[c["id"]]["color"]
                      for c in _controlled(g, holder)}
            n = len(colors)
            if 27 in [c["id"] for c in _controlled(g, holder)] \
                    and n < 5:
                n += 1  # School of Magic as a missing colour
            flipped = _gain_seats(g, holder, n)
            _event(g, f"👸 Queen: {flipped} council seat(s) "
                      f"to {g['players'][holder]['name']}.")
            continue
        g["pending"] = {"kind": "character", "char": g["call"]}
        return


def _start_expansion(g):
    if g["seats"][0] == g["seats"][1]:
        leader = 1 - g.get("last_leader", 1)
    else:
        leader = 0 if g["seats"][0] > g["seats"][1] else 1
    g["last_leader"] = leader
    g["expansion_leader"] = leader
    g["phase"] = "expansion"
    g["actor"] = leader
    gained = _gain_gold(g, leader, 3)
    g["pending"] = {"kind": "expansion", "stage": "leader"}
    _event(g, f"🌆 Expansion: {g['players'][leader]['name']} "
              f"leads the council, +{gained}🪙 and builds.")


def _finish_expansion(g, rng):
    g["round"] += 1
    _start_draft(g, rng)


def _check_end(g):
    if len(g["city"]) >= GRID * GRID:
        g["phase"] = "game_end"
        g["actor"] = None
        g["pending"] = None
        g["winners"] = _winners(g)
        _event(g, "🏁 The 4x4 city is complete! "
               + ", ".join(g["winners"]) + " wins.")
        return True
    return False


def score(g, idx):
    cells = _controlled(g, idx)
    return (sum(DISTRICTS[c["id"]]["cost"] for c in cells)
            + sum(c["gold"] for c in cells)
            + g["seats"][idx] // 2)


def scores(g):
    return [score(g, i) for i in range(len(g["players"]))]


def _winners(g):
    keys = [(score(g, i), g["players"][i]["gold"], g["seats"][i])
            for i in range(2)]
    best = max(keys)
    return [g["players"][i]["name"] for i in range(2)
            if keys[i] == best]


# ------------------------------------------------------------ options
def pending_options(g):
    phase = g["phase"]
    idx = actor_index(g)
    if idx is None:
        return []
    p = g["players"][idx]
    opp = g["players"][1 - idx]
    if phase == "setup_unique":
        return [_opt(f"keepuniq:{a},{b}",
                     f"Keep {DISTRICTS[a]['name']} + "
                     f"{DISTRICTS[b]['name']}")
                for a, b in itertools.combinations(
                    sorted(p["unique_draw"]), 2)]
    if phase == "draft_keep":
        return [_opt(f"keep:{a},{b}",
                     f"Keep {a}. {CHARACTERS[a][0]} + "
                     f"{b}. {CHARACTERS[b][0]}")
                for a, b in itertools.combinations(
                    sorted(p["hand"]), 2)]
    if phase == "draft_discard":
        return [_opt(f"discard:{c}",
                     f"Discard {c}. {CHARACTERS[c][0]}")
                for c in sorted(p["hand"])]
    pend = g.get("pending") or {}
    kind = pend.get("kind")
    if kind == "steal":
        opts = []
        if opp["gold"] > 0:
            opts.append(_opt("steal:pile",
                             "Steal 1🪙 from their pile"))
        for key in sorted(g["city"], key=_pos):
            cell = g["city"][key]
            if cell["gold"] > 0 and _targetable(g, key):
                opts.append(_opt(
                    f"steal:{key}",
                    f"Steal 1🪙 from "
                    f"{DISTRICTS[cell['id']]['name']} ({key})"))
        opts.append(_opt("done", "✅ Done stealing"))
        return opts
    if kind == "guard":
        opts = [_opt(f"guard:{k}",
                     f"🛡 Guard → {DISTRICTS[g['city'][k]['id']]['name']} ({k})")
                for k in sorted(g["city"], key=_pos)]
        opts.append(_opt("skip", "⏭ Skip"))
        return opts
    if kind == "merchant":
        opts = [_opt(f"place:{k}",
                     f"🪙 on {DISTRICTS[g['city'][k]['id']]['name']} ({k})")
                for k in sorted(g["city"], key=_pos)
                if g["city"][k]["owner"] == idx
                and DISTRICTS[g["city"][k]["id"]]["color"]
                == "commercial"
                and k not in pend.get("placed", [])]
        opts.append(_opt("done", "✅ Done"))
        return opts
    if kind == "build":
        opts = _build_options(
            g, idx, pend.get("discount", 0),
            discount_optional=bool(pend.get("discount_optional")))
        opts.append(_opt("skip", "⏭ Skip build"))
        return opts
    if kind == "armory":
        return [_opt("guardhere", "🛡 Move the Guard here"),
                _opt("skip", "⏭ Leave the Guard")]
    if kind == "thieves":
        opts = [_opt(f"loot:{k}",
                     f"Take {g['city'][k]['gold']}🪙 from "
                     f"{DISTRICTS[g['city'][k]['id']]['name']} ({k})")
                for k in sorted(g["city"], key=_pos)
                if g["city"][k]["gold"] > 0
                and _targetable(g, k)]
        opts.append(_opt("skip", "⏭ Skip"))
        return opts
    if kind == "wish":
        opts = []
        if p["gold"] >= 1:
            opts.append(_opt("wish", "🌠 Pay 1🪙, build again"))
        opts.append(_opt("skip", "⏭ No thanks"))
        return opts
    if phase == "expansion":
        if pend.get("stage") == "other":
            opts = [_opt("gold2", "🪙 Gain 2 gold")]
            opts += _build_options(g, idx, 0)
            return opts
        return _build_options(g, idx, 0) + \
            [_opt("skip", "⏭ Skip build")]
    if kind == "character":
        char = pend["char"]
        if char in (1, 2):
            lo = 2 if char == 1 else 3
            opts = [_opt(f"call:{c}",
                         f"Call {c}. {CHARACTERS[c][0]}")
                    for c in range(lo, 10)]
            opts.append(_opt("skip", "⏭ Skip"))
            return opts
        if char == 7:
            opts = [_opt(f"take:{k}",
                         f"🏳 {DISTRICTS[g['city'][k]['id']]['name']} "
                         f"({k}) for {_value(g['city'][k])} seats")
                    for k in sorted(g["city"], key=_pos)
                    if g["city"][k]["owner"] != idx
                    and _targetable(g, k)
                    and g["seats"][idx] >= _value(g["city"][k])]
            opts.append(_opt("seats", "🪑 Gain 2 council seats"))
            opts.append(_opt("skip", "⏭ Skip"))
            return opts
        if char == 8:
            disc = _color_count(g, idx, "military")
            opts = []
            for k in sorted(g["city"], key=_pos):
                cell = g["city"][k]
                if cell["owner"] == idx or not _targetable(g, k):
                    continue
                cost = max(0, _value(cell) - disc)
                if cost <= p["gold"]:
                    opts.append(_opt(
                        f"take:{k}",
                        f"🏳 {DISTRICTS[cell['id']]['name']} "
                        f"({k}) for {cost}🪙"))
            opts += [_opt(f"guard:{k}",
                          f"🛡 Guard → {DISTRICTS[g['city'][k]['id']]['name']} ({k})")
                     for k in sorted(g["city"], key=_pos)]
            opts.append(_opt("skip", "⏭ Skip"))
            return opts
    return []


# ------------------------------------------------------------ apply
def _after_build(g, idx, rng):
    """Continue whatever build context is pending."""
    if _check_end(g):
        return
    pend = g.get("pending") or {}
    if pend.get("builds_left", 0) > 0:
        pend["kind"] = "build"
        return
    _finish_pending(g, rng)


def _finish_pending(g, rng):
    pend = g.get("pending") or {}
    g["pending"] = None
    if g["phase"] == "resolve":
        _advance_call(g, rng)
    elif g["phase"] == "expansion":
        if pend.get("stage") == "leader":
            other = 1 - g["expansion_leader"]
            g["actor"] = other
            g["pending"] = {"kind": "expansion",
                            "stage": "other"}
            _event(g, f"🌆 {g['players'][other]['name']}: "
                      "+2🪙 or build.")
        else:
            _finish_expansion(g, rng)


def _do_build(g, idx, choice, rng):
    parts = choice.split(":")
    src, cell_key = parts[1], parts[2]
    spend_discount = len(parts) > 3 and parts[3] == "d"
    pend = g.get("pending") or {}
    discount = pend.get("discount", 0)
    if pend.get("discount_optional") and not spend_discount:
        discount = 0
    if src.startswith("row"):
        stack = g["row"][int(src[3:])]
        if not stack:
            return "that stack is empty"
        did = stack[0]
    else:
        did = int(src[4:])
        if did not in g["players"][idx]["unique"]:
            return "not your unique district"
    if cell_key in g["city"] or cell_key not in _legal_cells(g):
        return "cannot build there"
    cost = _build_cost(g, idx, did, cell_key, discount)
    p = g["players"][idx]
    if cost > p["gold"]:
        return "not enough gold"
    p["gold"] -= cost
    g["supply"] += cost
    if src.startswith("row"):
        g["row"][int(src[3:])].pop(0)
    else:
        p["unique"].remove(did)
    g["city"][cell_key] = {"id": did, "owner": idx, "gold": 0}
    # Build bonus: gold on the new tile per adjacent district
    # of the same colour (Library doubles it for its owner).
    x, y = _pos(cell_key)
    color = DISTRICTS[did]["color"]
    matches = sum(1 for nk in _adjacent_keys(x, y)
                  if nk in g["city"]
                  and DISTRICTS[g["city"][nk]["id"]]["color"]
                  == color)
    per = 2 if any(c["id"] == 25 for c in _controlled(g, idx)) \
        else 1
    bonus = min(matches * per, g["supply"])
    g["supply"] -= bonus
    g["city"][cell_key]["gold"] += bonus
    _event(g, f"🏗 {p['name']} builds {DISTRICTS[did]['name']} "
              f"({cost}🪙"
              + (f", +{bonus}🪙 bonus" if bonus else "") + ").")
    if spend_discount:
        pend["discount"] = 0
        pend["discount_optional"] = False
    if pend.get("builds_left"):
        pend["builds_left"] -= 1
    if _check_end(g):
        return None
    # Unique on-build effects (may interrupt with a choice).
    if did == 22:
        _event(g, f"🏛 Capitol: {_gain_seats(g, idx, 2)} "
                  "council seat(s).")
    elif did == 23:
        add = min(2, g["supply"])
        g["supply"] -= add
        g["city"][cell_key]["gold"] += add
    elif did == 26:
        for i in range(2):
            if g["players"][i]["gold"] < 3:
                _gain_gold(g, i, 2)
    elif did == 21:
        pend.update({"kind": "armory", "cell": cell_key})
        g["pending"] = pend
        return None
    elif did == 29:
        pend.update({"kind": "thieves", "cell": cell_key})
        g["pending"] = pend
        return None
    elif did == 30 and p["gold"] >= 1:
        pend.update({"kind": "wish", "cell": cell_key})
        g["pending"] = pend
        return None
    _after_build(g, idx, rng)
    return None


def apply_action(g, actor_idx, choice, rng=None):
    rng = rng or random
    if actor_index(g) != actor_idx:
        return "not your turn"
    valid = {o["id"] for o in pending_options(g)
             if o.get("enabled", True)}
    if choice not in valid:
        return "that move is not available"
    idx = actor_idx
    p = g["players"][idx]
    opp = g["players"][1 - idx]
    phase = g["phase"]
    pend = g.get("pending") or {}

    if phase == "setup_unique":
        keep = [int(x) for x in choice.split(":")[1].split(",")]
        p["unique"] = keep
        p["unique_draw"] = []
        if idx == 0:
            g["actor"] = 1
        else:
            _start_draft(g, rng)
        return None
    if phase == "draft_keep":
        keep = [int(x) for x in choice.split(":")[1].split(",")]
        p["kept"] = keep
        p["passed"] = [c for c in p["hand"] if c not in keep]
        if idx == 0:
            g["actor"] = 1
        else:
            for i in range(2):
                pl = g["players"][i]
                pl["hand"] = sorted(pl["kept"]
                                    + g["players"][1 - i]["passed"])
            g["phase"] = "draft_discard"
            g["actor"] = 0
            _event(g, "🃏 Passed. Discard 1 character.")
        return None
    if phase == "draft_discard":
        p["hand"].remove(int(choice.split(":")[1]))
        p["discarded"] = True
        if idx == 0:
            g["actor"] = 1
        else:
            g["phase"] = "resolve"
            g["call"] = 0
            _advance_call(g, rng)
        return None

    kind = pend.get("kind")
    if choice.startswith("build:"):
        return _do_build(g, idx, choice, rng)
    if kind == "steal":
        if choice == "done" or pend.get("left", 0) <= 0:
            _finish_pending(g, rng)
            return None
        target = choice.split(":", 1)[1]
        if target == "pile":
            opp["gold"] -= 1
        else:
            g["city"][target]["gold"] -= 1
        p["gold"] += 1
        pend["left"] -= 1
        if pend["left"] <= 0:
            _finish_pending(g, rng)
        return None
    if kind == "guard" or (kind == "character"
                           and choice.startswith("guard:")):
        if choice == "skip":
            _finish_pending(g, rng)
            return None
        cell = choice.split(":", 1)[1]
        g["guard"] = cell
        _event(g, f"🛡 The King's Guard moves to "
                  f"{DISTRICTS[g['city'][cell]['id']]['name']}.")
        if pend.get("gold_on_guard") and g["supply"] > 0:
            g["supply"] -= 1
            g["city"][cell]["gold"] += 1
        _finish_pending(g, rng)
        return None
    if kind == "merchant":
        if choice == "done":
            _finish_pending(g, rng)
            return None
        cell = choice.split(":", 1)[1]
        if g["supply"] > 0:
            g["supply"] -= 1
            g["city"][cell]["gold"] += 1
        pend.setdefault("placed", []).append(cell)
        if len(pend["placed"]) >= 2:
            _finish_pending(g, rng)
        return None
    if kind == "armory":
        if choice == "guardhere":
            g["guard"] = pend["cell"]
            _event(g, "🛡 The King's Guard moves to the Armory.")
        _after_build(g, idx, rng)
        return None
    if kind == "thieves":
        if choice.startswith("loot:"):
            cell = choice.split(":", 1)[1]
            loot = g["city"][cell]["gold"]
            g["city"][cell]["gold"] = 0
            p["gold"] += loot
            _event(g, f"🥷 Thieves' Den loots {loot}🪙.")
        _after_build(g, idx, rng)
        return None
    if kind == "wish":
        if choice == "wish":
            p["gold"] -= 1
            g["supply"] += 1
            pend.update({"kind": "build", "discount": 0,
                         "discount_optional": False,
                         "builds_left": pend.get("builds_left", 0) + 1})
            return None
        _after_build(g, idx, rng)
        return None
    if phase == "expansion":
        if choice == "gold2":
            _gain_gold(g, idx, 2)
            _finish_pending(g, rng)
            return None
        if choice == "skip":
            _finish_pending(g, rng)
            return None
    if kind == "build" and choice == "skip":
        pend["builds_left"] = 0
        _finish_pending(g, rng)
        return None
    if kind == "character":
        char = pend["char"]
        if choice == "skip":
            _finish_pending(g, rng)
            return None
        if char in (1, 2) and choice.startswith("call:"):
            target = int(choice.split(":")[1])
            if target not in opp["hand"]:
                _event(g, f"{CHARACTERS[char][0]} calls "
                          f"{target}. {CHARACTERS[target][0]} — "
                          "nobody there.")
                _finish_pending(g, rng)
                return None
            if char == 1:
                opp["hand"].remove(target)
                _event(g, f"🗡 {target}. "
                          f"{CHARACTERS[target][0]} is "
                          "assassinated!")
                _finish_pending(g, rng)
                return None
            _event(g, f"🥷 Thief finds {target}. "
                      f"{CHARACTERS[target][0]} — steal "
                      "up to 3🪙.")
            pend.update({"kind": "steal", "left": 3})
            return None
        if char == 7 and choice == "seats":
            _event(g, f"📜 Diplomat: {_gain_seats(g, idx, 2)} "
                      "council seat(s).")
            _finish_pending(g, rng)
            return None
        if char in (7, 8) and choice.startswith("take:"):
            cell = choice.split(":", 1)[1]
            value = _value(g["city"][cell])
            if char == 7:
                g["seats"][idx] -= value
                g["seats"][1 - idx] += value
            else:
                cost = max(0, value
                           - _color_count(g, idx, "military"))
                p["gold"] -= cost
                g["supply"] += cost
            g["city"][cell]["owner"] = idx
            _event(g, f"🏳 {p['name']} takes control of "
                      f"{DISTRICTS[g['city'][cell]['id']]['name']}.")
            _finish_pending(g, rng)
            return None
    return "unknown move"


# King/Abbot/Merchant/Architect entry effects run on entry:
# _advance_call is wrapped to set up their pendings directly.
_orig_advance = _advance_call


def _advance_call(g, rng):  # noqa: F811 - wraps the original
    _orig_advance(g, rng)
    pend = g.get("pending") or {}
    if g["phase"] != "resolve" or pend.get("kind") != "character":
        return
    idx = g["actor"]
    p = g["players"][idx]
    char = pend["char"]
    if char == 3:  # King
        n = 1 + _color_count(g, idx, "noble")
        _event(g, f"👑 King: {_gain_seats(g, idx, n)} council "
                  "seat(s). Move the Guard (+1🪙 on it).")
        pend.update({"kind": "guard", "gold_on_guard": True})
    elif char == 4:  # Abbot
        opp = g["players"][1 - idx]
        if p["gold"] < opp["gold"] and opp["gold"] > 0:
            opp["gold"] -= 1
            p["gold"] += 1
            _event(g, "⛪ Abbot: opponent gives 1🪙.")
        pend.update({"kind": "build", "builds_left": 1,
                     "discount": _color_count(g, idx, "religious"),
                     "discount_optional": False})
    elif char == 5:  # Merchant
        _event(g, f"🪙 Merchant: +{_gain_gold(g, idx, 3)}🪙.")
        pend.update({"kind": "merchant", "placed": []})
    elif char == 6:  # Architect
        pend.update({"kind": "build", "builds_left": 2,
                     "discount": 1, "discount_optional": True})


# ------------------------------------------------------------ views
def render_text(g):
    lines = []
    if g["phase"] == "lobby":
        lines.append("🏰 <b>Citadels Duel</b> — 2 players, "
                     "one shared 4x4 city.")
        for i, p in enumerate(g["players"]):
            lines.append(f"{COLOR_MARK[i]} {p['name']}")
        lines.append(f"{len(g['players'])}/2 players")
        return "\n".join(lines)
    xs = [_pos(k)[0] for k in g["city"]] or [0]
    ys = [_pos(k)[1] for k in g["city"]] or [0]
    for y in range(min(ys), max(ys) + 1):
        row = []
        for x in range(min(xs), max(xs) + 1):
            cell = g["city"].get(_key(x, y))
            if cell:
                d = DISTRICTS[cell["id"]]
                row.append(f"{COLOR_MARK[cell['owner']]}"
                           f"{COLOR_EMOJI[d['color']]}"
                           f"{d['cost']}"
                           + (f"+{cell['gold']}🪙"
                              if cell["gold"] else ""))
            else:
                row.append("⬜")
        lines.append(" ".join(row))
    for i, p in enumerate(g["players"]):
        lines.append(
            f"{COLOR_MARK[i]} <b>{p['name']}</b> 🪙{p['gold']} "
            f"🪑{g['seats'][i]} ⭐{score(g, i)} "
            f"🏘{len(_controlled(g, i))}")
    lines.append("Row: " + " · ".join(
        f"{DISTRICTS[s[0]]['name']} ({DISTRICTS[s[0]]['cost']}🪙)"
        if s else "—" for s in g["row"]))
    if g.get("guard"):
        lines.append(f"🛡 Guard on "
                     f"{DISTRICTS[g['city'][g['guard']]['id']]['name']}")
    cur = current_player(g)
    if g["phase"] == "game_end":
        lines.append("🏆 " + ", ".join(g["winners"]) + " wins!")
    elif cur:
        lines.append(f"▶️ {cur['name']} ({g['phase']}, "
                     f"round {g['round']})")
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    me = viewer_index if 0 <= viewer_index < len(g["players"]) \
        else -1
    players = []
    for i, p in enumerate(g["players"]):
        entry = {"name": p["name"], "user_id": p["user_id"],
                 "color": PLAYER_COLORS[i], "gold": p["gold"],
                 "seats": g["seats"][i] if i < len(g["seats"])
                 else 0,
                 "score": score(g, i) if g["city"] else 0,
                 "districts": len(_controlled(g, i)),
                 "hand_count": len(p["hand"]),
                 "unique_count": len(p["unique"]),
                 "npc": bool(p.get("npc"))}
        if i == me:
            entry["hand"] = sorted(p["hand"])
            entry["unique"] = list(p["unique"])
            entry["unique_draw"] = list(p["unique_draw"])
        players.append(entry)
    actor = actor_index(g)
    return {
        "phase": g["phase"], "round": g["round"],
        "call": g["call"], "actor": actor, "me": me,
        "players": players, "city": copy.deepcopy(g["city"]),
        "row": [{"top": s[0] if s else None, "count": len(s)}
                for s in g["row"]],
        "seats": list(g["seats"]), "guard": g.get("guard"),
        "supply": g["supply"],
        "pending_kind": (g.get("pending") or {}).get("kind"),
        "pending_options": pending_options(g)
        if actor == me else [],
        "legal_cells": _legal_cells(g) if g["city"] else [],
        "districts": {str(k): {**v,
                               "text": UNIQUE_TEXT.get(k, "")}
                      for k, v in DISTRICTS.items()},
        "characters": {str(k): {"name": v[0], "text": v[1]}
                       for k, v in CHARACTERS.items()},
        "winners": list(g["winners"]),
        "events": list(g["events"][-12:]),
    }


# ------------------------------------------------------------ NPC
_CHAR_VALUE = {1: 3, 2: 4, 3: 4, 4: 3, 5: 5, 6: 5, 7: 4,
               8: 5, 9: 3}


def _state_value(g, idx):
    if g["phase"] == "game_end":
        return 100 if g["players"][idx]["name"] in g["winners"] \
            else -100
    return (score(g, idx) - score(g, 1 - idx)) * 2 \
        + (g["players"][idx]["gold"]
           - g["players"][1 - idx]["gold"]) * 0.4 \
        + (g["seats"][idx] - g["seats"][1 - idx]) * 0.7 \
        + sum(_CHAR_VALUE[c] for c in g["players"][idx]["hand"]) \
        * 0.15


def _npc_choose(g, rng):
    idx = actor_index(g)
    opts = [o for o in pending_options(g)
            if o.get("enabled", True)]
    if not opts:
        return None
    best, best_val = None, None
    for opt in opts:
        sim = copy.deepcopy(g)
        if apply_action(sim, idx, opt["id"], rng=rng):
            continue
        val = _state_value(sim, idx) + rng.random() * 0.6
        if opt["id"] == "skip":
            val -= 0.3
        if best_val is None or val > best_val:
            best, best_val = opt["id"], val
    return best or opts[0]["id"]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act
    or the game ends.  on_step (replay ticks) is called once
    before the first NPC decision, then after each decision."""
    rng = rng or random
    steps = 0
    started = False
    while steps < 200:
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        choice = _npc_choose(g, rng)
        if choice is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)
        if apply_action(g, idx, choice, rng=rng):
            break
        steps += 1
        if on_step is not None:
            on_step(g)
    return steps


RULES = (
    "🏰 Citadels Duel — 2 players build ONE shared 4x4 city.\n"
    "Each round: draft characters (keep 2, pass 2, discard 1), "
    "resolve them in order 1-9 (Assassin, Thief, King, Abbot, "
    "Merchant, Architect, Diplomat, Warlord, Queen), then "
    "Expansion (council leader +3🪙 and builds; the other "
    "+2🪙 or builds).\n"
    "Building: pay the cost, place edge-adjacent inside the "
    "4x4 grid, your colour up. Build bonus: 1🪙 on the new "
    "tile per adjacent district of the same colour. You may "
    "build one of your 2 Unique districts instead of the row.\n"
    "The King's Guard protects its district and neighbours "
    "from Thief/Diplomat/Warlord. District value = cost + "
    "gold on it.\n"
    "Game ends when the grid is full: score = cost of your "
    "districts + gold on them + 1 per 2 council seats. "
    "Ties: gold in pile, then seats.")
