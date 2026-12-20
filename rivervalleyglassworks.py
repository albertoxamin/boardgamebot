"""River Valley Glassworks (Allplay, 2024) engine - BGA rules adaptation.

1-5 players. On your turn either Place & Gather or Draw.

Place & Gather: place 1 glass from your satchel on the river tile whose
corner shape matches it (or place 2 same-shape glass on ANY river tile as a
wild), then gather ALL glass from one adjacent river tile.  The emptied tile
moves to the start of the river (furthest from the lake), the river flows
forward, and the emptied tile is refilled with as many pieces as the stones
printed on the next tile toward the lake.

Draw: take 4 glass from the lake into your satchel (satchel holds 5; extra
pieces of your choice go to overflow), then refill the lake to 5 from the bag.

Gathered glass goes into your glassworks: a new color takes the next empty
column (left to right); an existing color stacks bottom-to-top in its column;
anything that cannot fit goes to overflow.  The first player to reach 17
pieces in their glassworks triggers the end: everyone with fewer than 3 glass
in their satchel immediately draws up to 3 from the bag, the current round is
finished, then every player takes one final turn.

Scoring: every row scores the contiguous run of filled spaces from the left
(1/2/4/7/11/16/22 VP for lengths 1-7); the two tallest columns score their
highest filled cell (height x column number, ties go to the leftmost); each
piece in overflow is -3 VP.  Most VP wins.

Only shapes matter when placing/gathering; only colors matter when adding to
your glassworks.
"""
from __future__ import annotations

import random

MIN_PLAYERS = 2
MAX_PLAYERS = 5

GLASSWORKS_ROWS = 5
GLASSWORKS_COLS = 7
TRIGGER_POINTS = 17

SATCHEL_MAX = 5
SATCHEL_START = 3
LAKE_SIZE = 5
DRAW_N = 4
RIVER_LEN = 6

OVERFLOW_PENALTY = -3
ROW_VP = (0, 1, 2, 4, 7, 11, 16, 22)

SHAPES = ("circle", "oval", "rhombus", "pentagon", "heart", "triangle")
# Index order matches the BGA tiles.png sprite (row = color, column = shape).
COLORS = ("white", "purple", "cobalt", "turqoise", "green", "arctic",
          "orange", "yellow", "black")
PIECE_COUNTS = {
    "white": 22, "purple": 22,
    "turqoise": 17, "cobalt": 17,
    "green": 12, "arctic": 12, "black": 12,
    "yellow": 9, "orange": 9,
}

# NOTE: The physical river tiles print 1 or 2 stones, but those counts are
# baked into the BGA tile art and are not exposed by the client.  This map is
# an inferred placeholder (three tiles with 1 stone, three with 2) kept in one
# place so it can be corrected from the real components without touching any
# rules logic.
RIVER_STONES = {
    "circle": 1, "oval": 2, "rhombus": 1,
    "pentagon": 2, "heart": 1, "triangle": 2,
}

COLOR_ABBR = {
    "white": "Wh", "purple": "Pu", "cobalt": "Co", "turqoise": "Tq",
    "green": "Gr", "arctic": "Ar", "orange": "Or", "yellow": "Ye",
    "black": "Bl",
}
SHAPE_SYMBOL = {
    "circle": "●", "oval": "⬭", "rhombus": "◆", "pentagon": "⬠",
    "heart": "♥", "triangle": "▲",
}


def _empty_glassworks():
    return [{"color": None, "gems": []} for _ in range(GLASSWORKS_COLS)]


def new_player(user_id, name):
    return {
        "user_id": user_id,
        "name": name,
        "glassworks": _empty_glassworks(),
        "overflow": [],
        "satchel": [],
    }


def _build_bag(n_players, rng):
    bag = []
    for color in COLORS:
        count = PIECE_COUNTS.get(color, 0)
        if color == "black" and n_players < 5:
            count = 0
        for i in range(count):
            bag.append({"color": color, "shape": SHAPES[i % len(SHAPES)]})
    rng.shuffle(bag)
    return bag


def _draw(g):
    if not g.get("bag"):
        return None
    return g["bag"].pop()


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {
        "chat_id": chat_id,
        "phase": "lobby",
        "created_by": creator_id,
        "players": [new_player(creator_id, creator_name)],
        "bag": [],
        "river": [],
        "lake": [],
        "round": 1,
        "turn_order": [],
        "turn_index": 0,
        "triggered": False,
        "trigger_round": None,
        "pending": None,
        "events": [],
        "winner": None,
    }


def start_game(g, rng=None):
    rng = rng or random.Random()
    n = len(g["players"])
    if n < MIN_PLAYERS:
        return f"Need at least {MIN_PLAYERS} players."
    if n > MAX_PLAYERS:
        return f"Too many players (max {MAX_PLAYERS})."

    g["bag"] = _build_bag(n, rng)

    shapes = list(SHAPES)
    rng.shuffle(shapes)
    river = []
    for shape in shapes[:RIVER_LEN]:
        stones = RIVER_STONES.get(shape, 1)
        gems = []
        for _ in range(stones):
            piece = _draw(g)
            if piece is not None:
                gems.append(piece)
        river.append({"shape": shape, "stones": stones, "gems": gems})
    g["river"] = river

    g["lake"] = []
    for _ in range(LAKE_SIZE):
        piece = _draw(g)
        if piece is not None:
            g["lake"].append(piece)

    for p in g["players"]:
        p["glassworks"] = _empty_glassworks()
        p["overflow"] = []
        p["satchel"] = []
        for _ in range(SATCHEL_START):
            piece = _draw(g)
            if piece is not None:
                p["satchel"].append(piece)

    g["round"] = 1
    g["turn_order"] = list(range(n))
    g["turn_index"] = 0
    g["triggered"] = False
    g["trigger_round"] = None
    g["winner"] = None
    g["phase"] = "pending"
    g["pending"] = {"kind": "turn", "player": g["turn_order"][0]}
    g["events"].append("🫙 River Valley Glassworks begins! Place & gather or draw.")
    return None


def current_player(g):
    if g.get("phase") not in ("pending",):
        return None
    pnd = g.get("pending")
    if pnd:
        return g["players"][pnd["player"]]
    if g.get("turn_order") and g["turn_index"] < len(g["turn_order"]):
        return g["players"][g["turn_order"][g["turn_index"]]]
    return None


def _current_index(g):
    cur = current_player(g)
    return g["players"].index(cur) if cur is not None else None


def _inventory(p):
    return sum(len(col["gems"]) for col in p["glassworks"])


def _heights(p):
    return [len(col["gems"]) for col in p["glassworks"]]


def _score_player(p):
    heights = _heights(p)
    row_score = 0
    for r in range(GLASSWORKS_ROWS):
        length = 0
        for c in range(GLASSWORKS_COLS):
            if heights[c] >= r + 1:
                length += 1
            else:
                break
        row_score += ROW_VP[length]
    order = sorted(range(GLASSWORKS_COLS), key=lambda c: (-heights[c], c))
    column_score = sum(heights[c] * (c + 1) for c in order[:2])
    overflow = OVERFLOW_PENALTY * len(p["overflow"])
    return {
        "rows": row_score,
        "columns": column_score,
        "overflow": overflow,
        "total": row_score + column_score + overflow,
    }


def _add_to_glassworks(g, player_index, pieces):
    p = g["players"][player_index]
    before = len(p["overflow"])
    for piece in pieces:
        col = next((c for c in p["glassworks"] if c["color"] == piece["color"]), None)
        if col is None:
            col = next((c for c in p["glassworks"] if c["color"] is None), None)
            if col is None:
                p["overflow"].append(piece)
                continue
            col["color"] = piece["color"]
        if len(col["gems"]) < GLASSWORKS_ROWS:
            col["gems"].append(piece)
        else:
            p["overflow"].append(piece)
    over = len(p["overflow"]) - before
    if pieces:
        g["events"].append(
            f"🫙 {p['name']} added {len(pieces) - over} glass to their glassworks"
            + (f" ({over} overflow)" if over else "") + "."
        )


def _check_trigger(g, player_index):
    if g.get("triggered"):
        return
    p = g["players"][player_index]
    if _inventory(p) < TRIGGER_POINTS:
        return
    g["triggered"] = True
    g["trigger_round"] = g["round"]
    g["events"].append(
        f"🔔 {p['name']} reached {TRIGGER_POINTS} glass - the end is triggered!"
    )
    for q in g["players"]:
        while len(q["satchel"]) < SATCHEL_START:
            piece = _draw(g)
            if piece is None:
                break
            q["satchel"].append(piece)


def _slide_and_refill(g, take_index):
    tile = g["river"].pop(take_index)
    tile["gems"] = []
    g["river"].insert(0, tile)
    count = g["river"][1]["stones"] if len(g["river"]) > 1 else 0
    for _ in range(count):
        piece = _draw(g)
        if piece is None:
            break
        g["river"][0]["gems"].append(piece)


def _end_game(g):
    g["phase"] = "game_end"
    g["pending"] = None
    scores = []
    for i, p in enumerate(g["players"]):
        detail = _score_player(p)
        scores.append({
            "index": i,
            "name": p["name"],
            "score": detail["total"],
            "rows": detail["rows"],
            "columns": detail["columns"],
            "overflow": detail["overflow"],
            "inventory": _inventory(p),
        })
    scores.sort(key=lambda x: (-x["score"], x["index"]))
    g["scores"] = scores
    if scores:
        top = scores[0]
        tied = [s for s in scores if s["score"] == top["score"]]
        g["winner"] = tied[0]["index"] if len(tied) == 1 else None
        names = ", ".join(f"{s['name']} {s['score']}" for s in scores)
        g["events"].append(f"🏁 Game over! {names}.")
    return g


def _next_turn(g):
    g["pending"] = None
    n = len(g["turn_order"])
    g["turn_index"] += 1
    if g["turn_index"] >= n:
        g["turn_index"] = 0
        g["round"] += 1

    if (g.get("triggered") and g.get("trigger_round") is not None
            and g["round"] > g["trigger_round"] + 1):
        _end_game(g)
        return

    nxt = g["turn_order"][g["turn_index"]]
    player = g["players"][nxt]
    if not player["satchel"] and not g["lake"] and not g["bag"]:
        _end_game(g)
        return
    g["phase"] = "pending"
    g["pending"] = {"kind": "turn", "player": nxt}


def _do_draw(g, player_index):
    p = g["players"][player_index]
    drawn = []
    for _ in range(DRAW_N):
        if not g["lake"]:
            break
        drawn.append(g["lake"].pop())
    overflowed = 0
    for piece in drawn:
        if len(p["satchel"]) < SATCHEL_MAX:
            p["satchel"].append(piece)
        else:
            p["overflow"].append(piece)
            overflowed += 1
    while len(g["lake"]) < LAKE_SIZE:
        piece = _draw(g)
        if piece is None:
            break
        g["lake"].append(piece)
    g["events"].append(
        f"🏞 {p['name']} drew {len(drawn)} from the lake"
        + (f" ({overflowed} overflow)" if overflowed else "") + "."
    )


def pending_options(g):
    pnd = g.get("pending")
    if not pnd:
        return []
    kind = pnd["kind"]
    pi = pnd["player"]
    p = g["players"][pi]
    opts = []
    if kind == "turn":
        opts.append({"id": "place", "label": "Place & gather from the river",
                     "enabled": bool(p["satchel"])})
        opts.append({"id": "draw", "label": "Draw 4 from the lake",
                     "enabled": bool(g["lake"])})
    elif kind == "pick_gem":
        for i, pc in enumerate(p["satchel"]):
            opts.append({
                "id": f"g{i}",
                "label": f"Place {pc['color']} {pc['shape']}",
                "enabled": True,
            })
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "pick_second":
        first = pnd["first"]
        pc = p["satchel"][first]
        opts.append({
            "id": "one",
            "label": f"Place just 1 {pc['shape']} (matching tile)",
            "enabled": True,
        })
        for i, other in enumerate(p["satchel"]):
            if i != first and other["shape"] == pc["shape"]:
                opts.append({
                    "id": f"g{i}",
                    "label": f"Add 2nd {other['color']} {other['shape']} (wild, any tile)",
                    "enabled": True,
                })
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "pick_place":
        first = pnd["first"]
        wild = bool(pnd.get("wild"))
        pc = p["satchel"][first]
        for i, tile in enumerate(g["river"]):
            if wild or tile["shape"] == pc["shape"]:
                if wild:
                    label = f"Wild: place 2 on {tile['shape']} tile #{i + 1}"
                else:
                    label = f"Place on {tile['shape']} tile #{i + 1}"
                opts.append({"id": f"p{i}", "label": label, "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "pick_take":
        place = pnd["place"]
        for i in (place - 1, place + 1):
            if 0 <= i < len(g["river"]):
                tile = g["river"][i]
                opts.append({
                    "id": f"t{i}",
                    "label": f"Gather {len(tile['gems'])} from {tile['shape']} tile #{i + 1}",
                    "enabled": True,
                })
        opts.append({"id": "back", "label": "Back", "enabled": True})
    return opts


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random.Random()
    pnd = g.get("pending")
    if not pnd:
        return "No pending action."
    if pnd.get("player") != player_index:
        return "Not your pending action."
    kind = pnd["kind"]
    p = g["players"][player_index]

    if kind == "turn":
        if action_id == "place":
            if not p["satchel"]:
                return "No glass in your satchel to place."
            g["pending"] = {"kind": "pick_gem", "player": player_index}
            return None
        if action_id == "draw":
            if not g["lake"]:
                return "The lake is empty."
            _do_draw(g, player_index)
            _next_turn(g)
            return None
        return "Invalid action."

    if kind == "pick_gem":
        if action_id == "back":
            g["pending"] = {"kind": "turn", "player": player_index}
            return None
        if not action_id.startswith("g"):
            return "Choose a glass piece."
        try:
            idx = int(action_id[1:])
        except ValueError:
            return "Choose a glass piece."
        if idx < 0 or idx >= len(p["satchel"]):
            return "Invalid glass piece."
        g["pending"] = {"kind": "pick_second", "player": player_index, "first": idx}
        return None

    if kind == "pick_second":
        first = pnd["first"]
        if action_id == "back":
            g["pending"] = {"kind": "pick_gem", "player": player_index}
            return None
        if action_id == "one":
            g["pending"] = {"kind": "pick_place", "player": player_index,
                            "first": first, "second": None, "wild": False}
            return None
        if not action_id.startswith("g"):
            return "Choose one or two matching glass pieces."
        try:
            idx = int(action_id[1:])
        except ValueError:
            return "Choose one or two matching glass pieces."
        if idx == first or idx < 0 or idx >= len(p["satchel"]):
            return "Invalid glass piece."
        if p["satchel"][idx]["shape"] != p["satchel"][first]["shape"]:
            return "The two pieces must share a shape."
        g["pending"] = {"kind": "pick_place", "player": player_index,
                        "first": first, "second": idx, "wild": True}
        return None

    if kind == "pick_place":
        if action_id == "back":
            g["pending"] = {"kind": "pick_second", "player": player_index,
                            "first": pnd["first"]}
            return None
        if not action_id.startswith("p"):
            return "Choose a river tile."
        try:
            idx = int(action_id[1:])
        except ValueError:
            return "Choose a river tile."
        if idx < 0 or idx >= len(g["river"]):
            return "Invalid river tile."
        if not pnd.get("wild"):
            shape = p["satchel"][pnd["first"]]["shape"]
            if g["river"][idx]["shape"] != shape:
                return "Place on the matching-shape tile (or use 2 same-shape as a wild)."
        g["pending"] = {"kind": "pick_take", "player": player_index,
                        "first": pnd["first"], "second": pnd.get("second"),
                        "wild": pnd.get("wild"), "place": idx}
        return None

    if kind == "pick_take":
        if action_id == "back":
            g["pending"] = {"kind": "pick_place", "player": player_index,
                            "first": pnd["first"], "second": pnd.get("second"),
                            "wild": pnd.get("wild")}
            return None
        if not action_id.startswith("t"):
            return "Choose an adjacent river tile to gather."
        try:
            idx = int(action_id[1:])
        except ValueError:
            return "Choose an adjacent river tile to gather."
        place = pnd["place"]
        if idx < 0 or idx >= len(g["river"]):
            return "Invalid river tile."
        if abs(idx - place) != 1:
            return "Choose a tile adjacent to where you placed."

        chosen = [pnd["first"]]
        if pnd.get("second") is not None:
            chosen.append(pnd["second"])
        for i in sorted(chosen, reverse=True):
            piece = p["satchel"].pop(i)
            g["river"][place]["gems"].append(piece)

        gathered = list(g["river"][idx]["gems"])
        g["river"][idx]["gems"] = []
        _slide_and_refill(g, idx)
        _add_to_glassworks(g, player_index, gathered)
        _check_trigger(g, player_index)
        _next_turn(g)
        return None

    return "Unhandled pending action."


def _phase_label(g):
    if g.get("phase") == "lobby":
        return "lobby"
    if g.get("phase") == "game_end":
        return "game over"
    cur = current_player(g)
    if cur is None:
        return g.get("phase", "")
    idx = g["players"].index(cur)
    return f"round {g.get('round', 1)} - {cur['name']} to act" if idx >= 0 else ""


def _piece_label(piece):
    return f"{COLOR_ABBR.get(piece['color'], '?')}{SHAPE_SYMBOL.get(piece['shape'], '?')}"


def render_text(g):
    lines = [f"🫙 River Valley Glassworks - {_phase_label(g)}"]
    river = " ".join(
        f"{i + 1}:{tile['shape'][:3]}({len(tile['gems'])})"
        for i, tile in enumerate(g.get("river", []))
    )
    if river:
        lines.append(f"🌊 River (start→lake): {river}")
    lines.append(f"🏞 Lake: {len(g.get('lake', []))} pieces")
    cur_idx = _current_index(g)
    for i, p in enumerate(g["players"]):
        mark = "▶" if i == cur_idx else " "
        sat = " ".join(_piece_label(pc) for pc in p["satchel"]) or "—"
        cols = " ".join(str(len(col["gems"])) for col in p["glassworks"])
        detail = _score_player(p)
        lines.append(
            f"{mark}{i + 1}. {p['name']} - {_inventory(p)}/{TRIGGER_POINTS} glass, "
            f"overflow {len(p['overflow'])} - satchel: {sat}"
        )
        lines.append(f"   columns L→R: {cols} (score so far {detail['total']})")
    if g.get("pending") and g["pending"]["kind"] != "turn":
        pnd = g["pending"]
        lines.append(f"Pending: {pnd['kind']} for {g['players'][pnd['player']]['name']}")
    if g.get("phase") == "game_end" and g.get("scores"):
        lines.append("Scores:")
        for s in g["scores"]:
            lines.append(
                f"  {s['name']}: {s['score']} "
                f"(rows {s['rows']} + columns {s['columns']} {s['overflow']})"
            )
    if g.get("events"):
        lines.append("Recent: " + " | ".join(g["events"][-3:]))
    return "\n".join(lines)


def _pieces_json(pieces):
    return [{"color": pc["color"], "shape": pc["shape"]} for pc in pieces]


def state_for_player(g, player_index):
    pnd = g.get("pending")
    can_pending = pnd is not None and pnd.get("player") == player_index
    return {
        "phase": g.get("phase"),
        "round": g.get("round"),
        "you": player_index,
        "current": _current_index(g),
        # FB-0262: first-player marker next to that player's name.
        "first_player": (g["turn_order"][0] if g.get("turn_order") else None),
        "triggered": bool(g.get("triggered")),
        "players": [
            {
                "index": i,
                "name": pl["name"],
                "npc": bool(pl.get("npc")),
                "satchel": _pieces_json(pl["satchel"]),
                "glassworks": [
                    {"color": col["color"], "gems": _pieces_json(col["gems"]),
                     "height": len(col["gems"])}
                    for col in pl["glassworks"]
                ],
                "overflow": _pieces_json(pl["overflow"]),
                "inventory": _inventory(pl),
                "score": _score_player(pl),
            }
            for i, pl in enumerate(g["players"])
        ],
        "river": [
            {"index": i, "shape": tile["shape"], "stones": tile["stones"],
             "gems": _pieces_json(tile["gems"])}
            for i, tile in enumerate(g.get("river", []))
        ],
        "lake": _pieces_json(g.get("lake", [])),
        "pending": pnd,
        "pending_options": pending_options(g) if can_pending else [],
        "events": g.get("events", [])[-8:],
        "scores": g.get("scores"),
        "winner": g.get("winner"),
    }


def _gather_value(p, pieces):
    """Rough value of gathering `pieces`: score delta if they all fit,
    plus a point per piece that lands in the glassworks (overflow is
    already -3 in the score)."""
    if not pieces:
        return 0
    import copy
    sim = copy.deepcopy(p)
    before = _score_player(sim)["total"]
    before_inv = _inventory(sim)
    fake = {"events": [], "players": [sim]}
    _add_to_glassworks(fake, 0, [dict(pc) for pc in pieces])
    return ((_score_player(sim)["total"] - before)
            + 2 * (_inventory(sim) - before_inv))


def _npc_best_gather(g, pi):
    """Best legal Place & Gather sequence for player pi, as
    (value, first, second_or_None, place, take), or None."""
    p = g["players"][pi]
    best = None
    for first, pc in enumerate(p["satchel"]):
        seconds = [None] + [j for j, other in enumerate(p["satchel"])
                            if j != first and other["shape"] == pc["shape"]]
        for second in seconds:
            for place, tile in enumerate(g["river"]):
                if second is None and tile["shape"] != pc["shape"]:
                    continue
                for take in (place - 1, place + 1):
                    if not 0 <= take < len(g["river"]):
                        continue
                    value = _gather_value(p, g["river"][take]["gems"])
                    # Spending a second piece for the wild costs a little.
                    value -= 0.5 if second is not None else 0
                    if best is None or value > best[0]:
                        best = (value, first, second, place, take)
    return best


def npc_move(g, events=None, rng=None, on_step=None):
    """FB-0230: one full NPC turn. Place & gather the most valuable
    adjacent tile it can reach; draw from the lake when its satchel is
    empty/low or nothing worth gathering is reachable. Also finishes a
    half-made choice (pending kinds past 'turn') so a game left mid-NPC
    -choice unsticks.

    Replay ticks: on_step (see autoplay_npcs) fires after each
    apply_action sub-step - place mode, gem pick, one/second piece,
    river tile, gather tile (or the single draw) - so a place-&-gather
    turn ticks through piece by piece instead of landing whole."""
    rng = rng or random.Random()
    cur = current_player(g)
    if cur is None or not cur.get("npc"):
        return "not-npc-turn"
    pi = g["players"].index(cur)
    pnd = g.get("pending") or {}
    kind = pnd.get("kind")
    before = len(g.get("events", []))
    err = None
    if kind == "turn":
        best = _npc_best_gather(g, pi)
        draw = (
            not cur["satchel"]
            or best is None
            or (best[0] <= 0 and len(cur["satchel"]) < SATCHEL_MAX)
            or (len(cur["satchel"]) <= 1 and best[0] < 4)
        )
        if draw and g["lake"]:
            err = apply_action(g, pi, "draw", rng)
            if not err and on_step is not None:
                on_step(g)
        elif best is not None:
            _, first, second, place, take = best
            for action in ("place", f"g{first}",
                           "one" if second is None else f"g{second}",
                           f"p{place}", f"t{take}"):
                err = apply_action(g, pi, action, rng)
                if err:
                    break
                if on_step is not None:
                    on_step(g)
        elif g["lake"]:
            err = apply_action(g, pi, "draw", rng)
            if not err and on_step is not None:
                on_step(g)
        else:
            err = "npc-has-no-move"
    elif kind == "pick_take":
        place = pnd["place"]
        takes = [i for i in (place - 1, place + 1)
                 if 0 <= i < len(g["river"])]
        take = max(takes, key=lambda i: _gather_value(cur, g["river"][i]["gems"]))
        err = apply_action(g, pi, f"t{take}", rng)
        if not err and on_step is not None:
            on_step(g)
    else:
        # pick_gem / pick_second / pick_place: first real option, never Back.
        opts = [o["id"] for o in pending_options(g)
                if o.get("enabled", True) and o["id"] != "back"]
        if kind == "pick_second" and "one" in opts:
            opts = ["one"]
        err = apply_action(g, pi, opts[0], rng) if opts else "npc-has-no-move"
        if not err and on_step is not None:
            on_step(g)
    if events is not None:
        events.extend(g.get("events", [])[before:])
    return err


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """FB-0230: keep playing NPC turns until a human must act (or the
    game ends) — same pattern as fugu/cafebaras autoplay_npcs.

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC action (the NPC-to-move frame),
    then after each apply_action sub-step of every NPC turn (see
    npc_move), across back-to-back NPCs, so the caller can snapshot
    the board and the Mini App can tick through the glass landing
    piece by piece. The last call sees the final state.
    on_step must not mutate the game."""
    guard = 0
    started = False
    while g.get("phase") == "pending" and guard < 200:
        guard += 1
        cur = current_player(g)
        if cur is None or not cur.get("npc"):
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        err = npc_move(g, events, rng=rng, on_step=on_step)
        if err:
            if events is not None:
                events.append(f"⛔ NPC error: {err}")
            if on_step is not None:
                on_step(g)
            break
    return None


RULES = (
    "River Valley Glassworks (2-5p). On your turn choose one: "
    "<b>Place &amp; Gather</b> - place 1 glass from your satchel on the river tile with the matching corner shape "
    "(or place 2 glass of the same shape on ANY river tile as a wild), then gather ALL glass from an adjacent river tile. "
    "The emptied tile moves to the start of the river (furthest from the lake), the river flows forward, and it refills with "
    "as many pieces as the stones printed on the next tile toward the lake. "
    "<b>Draw</b> - take 4 glass from the lake into your satchel (hold 5; extra goes to overflow), then refill the lake to 5. "
    "Gathered glass goes to your glassworks: a new color takes the next empty column left-to-right; an existing color stacks "
    "bottom-to-top; anything that will not fit is overflow. Only shapes matter when placing/gathering; only colors matter in "
    "your glassworks. End: first to 17 glass in their glassworks triggers it - everyone with under 3 glass in their satchel "
    "immediately draws to 3, finish the current round, then take one final turn each. "
    "Scoring: each row scores its contiguous run from the left (1/2/4/7/11/16/22); the 2 tallest columns score height x column "
    "number (ties leftmost); each overflow piece is -3. Most VP wins."
)
