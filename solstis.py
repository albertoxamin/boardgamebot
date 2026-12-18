"""Solstis engine (FB-0282).

Pure, serialisable-dict engine for the 2-player tile-capture game by
Bruno Cathala & Corentin Lebrat (Lumberjacks Studio, 2024), following
the BGA implementation Annalisa linked (table 964968258, release
261111-1117; art in sources/solstis/bga/) and the BGA rules summary.

The panorama is a 10-column x 6-row mountain.  Rows top to bottom
(sheet rows of assets/solstis/images/solstis-cards.webp, 10x6 cells
of 180x269; cell (0,0) is the tile back, (0,1) the rainbow):
  purple  numbers 4-7    (4 tiles)
  pink    numbers 3-8    (6)
  blue    numbers 2-9    (8)
  green   numbers 1-10   (10)
  orange  numbers 1-10   (10)
  red     numbers 1-10   (10, the bottom / valley row)
48 land tiles, each with its own cell.  A tile captures a face-up
display tile of the same row (colour) or same column (number).

Fire symbols (read off the sheet): purple 4, purple 5, one split
between purple 5 and 6 (scores only with both tiles present),
purple 6, purple 7, pink 3, pink 8, blue 2 and blue 9 -- 9 fires.
A fire is lit when its tile(s) connect orthogonally through placed
tiles (rainbows count as path, never as the fire itself) to the
bottom row.

Spirits are sheet cells 1-14 of solstis-spirits.webp (20x1):
  plain (immediate): Fish, Deer, Eagle, Bear, Fly, Beetle, Marmot
  blue (end game):   Bee, Ladybug, Wolf, Squirrel, Bird, Frog, Moth
Cell 15 is the Evil Spirit and 16-19 the Firefly expansion; both
were disabled on the BGA table Annalisa linked, so neither is
implemented yet (noted in README).  Solo mode is not implemented;
the NPC plays the second seat instead.
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 2
HAND_SIZE = 3
DISPLAY_STACKS = 6
RAINBOW_SUPPLY = 12

# row -> (colour name, first column, last column)  columns are 0-based
ROWS = (
    ("purple", 3, 6),
    ("pink", 2, 7),
    ("blue", 1, 8),
    ("green", 0, 9),
    ("orange", 0, 9),
    ("red", 0, 9),
)
CELLS = tuple(
    (r, c)
    for r, (_, lo, hi) in enumerate(ROWS)
    for c in range(lo, hi + 1)
)
CELL_SET = frozenset(CELLS)
BOTTOM_ROW = 5

# Each fire is the tuple of land cells that must be present for it.
FIRES = (
    ((0, 3),),
    ((0, 4),),
    ((0, 4), (0, 5)),   # split across the purple 5 / 6 join
    ((0, 5),),
    ((0, 6),),
    ((1, 2),),
    ((1, 7),),
    ((2, 1),),
    ((2, 8),),
)

# type -> (display name, sheet cell, kind, effect text)
SPIRITS = {
    "fish": ("Fish", 1, "plain", "place a Rainbow tile"),
    "deer": ("Deer", 2, "plain",
             "add a hand tile to your panorama, draw 2 at end of turn"),
    "eagle": ("Eagle", 3, "plain",
              "add the top Land tile to your panorama"),
    "bear": ("Bear", 4, "plain", "draw a Land tile"),
    "fly": ("Fly", 5, "plain",
            "add a random tile from your opponent's hand to your "
            "panorama (they draw a replacement)"),
    "beetle": ("Beetle", 6, "plain",
               "add a face-up display tile to your panorama"),
    "marmot": ("Marmot", 7, "plain", "play another full turn"),
    "bee": ("Bee", 8, "blue", "+1 per plain-background Spirit"),
    "ladybug": ("Ladybug", 9, "blue", "+1 per unlit Fire"),
    "wolf": ("Wolf", 10, "blue", "+1 per separate panorama section"),
    "squirrel": ("Squirrel", 11, "blue",
                 "at game end add your hand tiles to your panorama"),
    "bird": ("Bird", 12, "blue", "+1 per other blue Spirit"),
    "frog": ("Frog", 13, "blue", "+1 per Rainbow tile"),
    "moth": ("Moth", 14, "blue", "+1 per lit Fire"),
}


def tile_name(tile):
    return f"{ROWS[tile['r']][0]} {tile['c'] + 1}"


def spirit_name(type_):
    return SPIRITS[type_][0]


def _key(r, c):
    return f"{r},{c}"


def _parse(key):
    r, c = key.split(",")
    return int(r), int(c)


def build_deck(rng=None):
    deck = [{"r": r, "c": c} for r, c in CELLS]
    (rng or random).shuffle(deck)
    return deck


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "panorama": {}, "spirits": []}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "play",
            "players": [new_player(creator_id, creator_name)],
            "deck": [], "display": [], "rainbow_supply": RAINBOW_SUPPLY,
            "spirit_deck": [], "spirit_faceup": [],
            "current": 0, "first_player": 0, "passes": 0,
            "second_tile": None, "drawn_spirits": [],
            "pending_rainbows": 0, "pending_rainbow_moves": [],
            "placed_this_turn": [], "spirit_done": False,
            "extra_turn": False, "end_draw": 1,
            "winners": [], "winner": None, "scores": None,
            "events": []}


def start_game(g, rng=None):
    if len(g["players"]) != 2:
        return "Solstis needs exactly 2 players."
    rng = rng or random
    deck = build_deck(rng)
    # 6 display stacks: face-down tile under a face-up tile.
    g["display"] = [[deck.pop(), deck.pop()]
                    for _ in range(DISPLAY_STACKS)]
    for p in g["players"]:
        p["hand"] = [deck.pop() for _ in range(HAND_SIZE)]
        p["panorama"] = {}
        p["spirits"] = []
    g["deck"] = deck
    spirits = list(SPIRITS)
    rng.shuffle(spirits)
    g["spirit_deck"] = spirits
    g["spirit_faceup"] = []
    g["rainbow_supply"] = RAINBOW_SUPPLY
    g["first_player"] = rng.randrange(2)
    g["current"] = g["first_player"]
    g["passes"] = 0
    g["phase"] = "play"
    g["winners"] = []
    g["winner"] = None
    g["scores"] = None
    _reset_turn(g)
    g["events"] = ["🏔️ Solstis started — "
                   f"{g['players'][g['current']]['name']} plays first."]
    return None


def _reset_turn(g):
    g["step"] = "play"
    g["second_tile"] = None
    g["drawn_spirits"] = []
    g["pending_rainbows"] = 0
    g["pending_rainbow_moves"] = []
    g["placed_this_turn"] = []
    g["spirit_done"] = False
    g["extra_turn"] = False
    g["end_draw"] = 1


def actor_index(g):
    if g["phase"] != "play":
        return None
    return g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def _captures(tile, display):
    """Display stack indices whose face-up tile `tile` can capture."""
    return [i for i, stack in enumerate(display)
            if stack and (stack[-1]["r"] == tile["r"]
                          or stack[-1]["c"] == tile["c"])]


def _can_capture_any(p, display):
    return any(_captures(t, display) for t in p["hand"])


def _neighbours(r, c):
    return [(r + dr, c + dc) for dr, dc in
            ((1, 0), (-1, 0), (0, 1), (0, -1))
            if (r + dr, c + dc) in CELL_SET]


def _rainbow_cells(p):
    """Empty cells a rainbow may go on: orthogonally next to a placed
    tile, or anywhere when the panorama is still empty."""
    occupied = {_parse(k) for k in p["panorama"]}
    if not occupied:
        return list(CELLS)
    out = []
    for r, c in CELLS:
        if (r, c) in occupied:
            continue
        if any(n in occupied for n in _neighbours(r, c)):
            out.append((r, c))
    return out


def _spirit_blocked_cells(p):
    blocked = set()
    for s in p["spirits"]:
        for dr in (0, 1):
            for dc in (0, 1):
                blocked.add((s["r"] + dr, s["c"] + dc))
    return blocked


def _new_squares(g, p):
    """2x2 squares completed by this turn's placements, with no
    spirit on them yet."""
    placed = {tuple(x) for x in g["placed_this_turn"]}
    occupied = {_parse(k) for k in p["panorama"]}
    taken = {(s["r"], s["c"]) for s in p["spirits"]}
    out = []
    for r in range(5):
        for c in range(9):
            cells = {(r, c), (r + 1, c), (r, c + 1), (r + 1, c + 1)}
            if not cells <= CELL_SET:
                continue
            if cells <= occupied and cells & placed \
                    and (r, c) not in taken:
                out.append((r, c))
    return out


def pending_options(g):
    """Actions for the current player.  Labels never name hand tiles
    or drawn spirits (the Telegram keyboard is visible to the
    opponent); the Mini App shows the actual tiles and maps taps to
    these ids, and board JSON only carries them to the actor."""
    opts = []
    idx = actor_index(g)
    if idx is None:
        return opts
    p = g["players"][idx]
    step = g["step"]
    if step == "play":
        for i, tile in enumerate(p["hand"]):
            caps = _captures(tile, g["display"])
            if caps:
                for d in caps:
                    opts.append({
                        "id": f"capture{i}_{d}", "enabled": True,
                        "label": f"🏔️ Play hand tile #{i + 1}, capture "
                                 f"display tile #{d + 1}"})
            elif g["deck"]:
                opts.append({
                    "id": f"play{i}", "enabled": True,
                    "label": f"🌈 Play hand tile #{i + 1} to the "
                             "display (second chance)"})
    elif step == "second":
        tile = g["second_tile"]
        if tile:
            for d in _captures(tile, g["display"]):
                opts.append({
                    "id": f"second_capture{d}", "enabled": True,
                    "label": f"🏔️ Capture display tile #{d + 1} with "
                             "the second-chance tile"})
    elif step in ("rainbow", "rainbow_move"):
        for r, c in _rainbow_cells(p):
            opts.append({
                "id": f"rainbow{r}_{c}", "enabled": True,
                "label": f"🌈 Place the Rainbow at "
                         f"{ROWS[r][0]} {c + 1}"})
    elif step == "spirit":
        squares = _new_squares(g, p)
        for i, type_ in enumerate(g["spirit_faceup"]):
            for r, c in squares:
                opts.append({
                    "id": f"spirit_faceup{i}_{r}_{c}", "enabled": True,
                    "label": f"✨ Meet the face-up {spirit_name(type_)}"})
        if g["spirit_deck"]:
            opts.append({
                "id": "spirit_draw", "enabled": True,
                "label": "✨ Draw 2 Spirits and meet 1 of them"})
    elif step == "spirit_pick":
        squares = _new_squares(g, p)
        for i in range(len(g["drawn_spirits"])):
            for r, c in squares:
                opts.append({
                    "id": f"spirit_pick{i}_{r}_{c}", "enabled": True,
                    "label": f"✨ Meet drawn Spirit #{i + 1}"})
    elif step == "deer":
        for i in range(len(p["hand"])):
            opts.append({
                "id": f"deer{i}", "enabled": True,
                "label": f"🦌 Add hand tile #{i + 1} to your panorama"})
    elif step == "beetle":
        for d, stack in enumerate(g["display"]):
            if stack:
                opts.append({
                    "id": f"beetle{d}", "enabled": True,
                    "label": f"🪲 Add display tile #{d + 1} "
                             f"({tile_name(stack[-1])}) to your panorama"})
    return opts


# ---------------------------------------------------------------- scoring

def _components(p):
    occupied = {_parse(k) for k in p["panorama"]}
    seen = set()
    comps = []
    for cell in occupied:
        if cell in seen:
            continue
        stack = [cell]
        comp = set()
        while stack:
            cur = stack.pop()
            if cur in comp:
                continue
            comp.add(cur)
            stack.extend(n for n in _neighbours(*cur)
                         if n in occupied and n not in comp)
        seen |= comp
        comps.append(comp)
    return comps


def score_player(p):
    comps = _components(p)
    biggest = 0
    for comp in comps:
        land = sum(1 for r, c in comp
                   if p["panorama"][_key(r, c)] == "land")
        biggest = max(biggest, land)
    # Fires: present when every fire cell holds its land tile; lit
    # when that component reaches the bottom row.
    comp_of = {}
    for comp in comps:
        reaches_bottom = any(r == BOTTOM_ROW for r, _ in comp)
        for cell in comp:
            comp_of[cell] = reaches_bottom
    fires_present = 0
    fires_lit = 0
    for cells in FIRES:
        if all(p["panorama"].get(_key(r, c)) == "land"
               for r, c in cells):
            fires_present += 1
            if comp_of.get(cells[0]):
                fires_lit += 1
    types = [s["type"] for s in p["spirits"]]
    plain = sum(1 for t in types if SPIRITS[t][2] == "plain")
    blue = sum(1 for t in types if SPIRITS[t][2] == "blue")
    rainbows = sum(1 for v in p["panorama"].values()
                   if v == "rainbow")
    bonus = 0
    detail = {}
    for t in types:
        b = 0
        if t == "bee":
            b = plain
        elif t == "ladybug":
            b = fires_present - fires_lit
        elif t == "wolf":
            b = len(comps)
        elif t == "bird":
            b = blue - 1
        elif t == "frog":
            b = rainbows
        elif t == "moth":
            b = fires_lit
        if b:
            detail[t] = b
            bonus += b
    spirits = len(types) + bonus
    return {"biggest": biggest, "fires": fires_lit,
            "fires_present": fires_present, "spirits": spirits,
            "spirit_bonus": detail, "sections": len(comps),
            "rainbows": rainbows,
            "total": biggest + fires_lit + spirits}


# ---------------------------------------------------------------- placement

def _place_land(g, idx, tile, events):
    """Put a land tile in its panorama cell, handling a rainbow
    already sitting there (free: it must move; blocked by a spirit:
    the land tile is discarded)."""
    p = g["players"][idx]
    key = _key(tile["r"], tile["c"])
    current = p["panorama"].get(key)
    if current == "rainbow":
        if (tile["r"], tile["c"]) in _spirit_blocked_cells(p):
            events.append(
                f"🌈 {tile_name(tile)} lands on a Rainbow blocked by "
                "a Spirit — the Land tile is discarded.")
            return
        p["panorama"][key] = "land"
        g["placed_this_turn"].append([tile["r"], tile["c"]])
        g["pending_rainbow_moves"].append(key)
        events.append(
            f"🌈 {p['name']} places {tile_name(tile)} where a "
            "Rainbow was — the Rainbow moves.")
        return
    if current == "land":
        return  # cannot happen with unique tiles; stay safe
    p["panorama"][key] = "land"
    g["placed_this_turn"].append([tile["r"], tile["c"]])


def _take_display(g, d):
    """Remove and return the face-up tile of display stack d,
    revealing the tile underneath (if any)."""
    stack = g["display"][d]
    tile = stack.pop()
    if not stack:
        g["display"].pop(d)
    return tile


def _advance(g, events, rng):
    """Move the turn through rainbow placements, the spirit
    encounter and end-of-turn drawing until a decision is needed
    or the turn passes."""
    idx = g["current"]
    p = g["players"][idx]
    while True:
        if g["pending_rainbow_moves"]:
            # The rainbow that was displaced is already off the
            # board; if it has nowhere legal to go it returns to
            # the supply.
            if _rainbow_cells(p):
                g["step"] = "rainbow_move"
                return
            g["pending_rainbow_moves"].pop(0)
            g["rainbow_supply"] += 1
            events.append("🌈 The displaced Rainbow has nowhere to "
                          "go and returns to the supply.")
            continue
        if g["pending_rainbows"] > 0:
            if g["rainbow_supply"] > 0 and _rainbow_cells(p):
                g["step"] = "rainbow"
                return
            g["pending_rainbows"] = 0
            continue
        if not g["spirit_done"] and _new_squares(g, p) \
                and (g["spirit_deck"] or g["spirit_faceup"]):
            g["step"] = "spirit"
            events.append(
                f"✨ {p['name']} completed a 2×2 square and meets "
                "a Spirit!")
            return
        break
    _finish_turn(g, events, rng)


def _finish_turn(g, events, rng):
    idx = g["current"]
    p = g["players"][idx]
    drawn = 0
    while drawn < g["end_draw"] and g["deck"]:
        p["hand"].append(g["deck"].pop())
        drawn += 1
    extra = g["extra_turn"]
    _reset_turn(g)
    if extra:
        events.append(f"🦫 {p['name']} plays another full turn "
                      "(Marmot).")
    else:
        g["current"] = 1 - idx
    _start_turn_check(g, events, rng)


def _start_turn_check(g, events, rng):
    """Endgame: with the deck empty you may only play a capture;
    otherwise you pass, and two passes in a row end the game."""
    while g["phase"] == "play" and not g["deck"]:
        p = g["players"][g["current"]]
        if _can_capture_any(p, g["display"]):
            g["passes"] = 0
            return
        events.append(f"⏭️ {p['name']} cannot capture and passes.")
        g["passes"] += 1
        if g["passes"] >= 2:
            _end_game(g, events)
            return
        g["current"] = 1 - g["current"]
        _reset_turn(g)


def _end_game(g, events):
    for p in g["players"]:
        if any(s["type"] == "squirrel" for s in p["spirits"]):
            for tile in list(p["hand"]):
                key = _key(tile["r"], tile["c"])
                if key not in p["panorama"]:
                    p["panorama"][key] = "land"
                elif p["panorama"][key] == "rainbow" and \
                        (tile["r"], tile["c"]) not in \
                        _spirit_blocked_cells(p):
                    p["panorama"][key] = "land"
                    # The displaced rainbow settles on the first
                    # legal cell; scoring is all that is left.
                    cells = _rainbow_cells(p)
                    if cells:
                        p["panorama"][_key(*cells[0])] = "rainbow"
            p["hand"] = []
            events.append(f"🐿️ {p['name']}'s Squirrel adds their "
                          "hand tiles to the panorama.")
    g["scores"] = [score_player(p) for p in g["players"]]
    totals = [s["total"] for s in g["scores"]]
    best = max(totals)
    g["winners"] = [g["players"][i]["name"]
                    for i, t in enumerate(totals) if t == best]
    g["winner"] = totals.index(best) if len(g["winners"]) == 1 else None
    g["phase"] = "game_end"
    g["step"] = "play"
    lines = []
    for i, p in enumerate(g["players"]):
        s = g["scores"][i]
        lines.append(
            f"{p['name']}: {s['total']} ⭐ (panorama {s['biggest']}"
            f" + fires {s['fires']} + spirits {s['spirits']})")
    events.append("🏆 " + " · ".join(lines) + " — "
                  + (" & ".join(g["winners"]) + " win!"
                     if len(g["winners"]) > 1
                     else f"{g['winners'][0]} wins!"))


def _meet_spirit(g, idx, type_, r, c, events, rng):
    p = g["players"][idx]
    p["spirits"].append({"type": type_, "r": r, "c": c})
    g["spirit_done"] = True
    events.append(f"✨ {p['name']} meets the {spirit_name(type_)} "
                  f"— {SPIRITS[type_][3]}.")
    opp = g["players"][1 - idx]
    if type_ == "fish":
        g["pending_rainbows"] += 1
    elif type_ == "deer":
        g["end_draw"] = 2
        if p["hand"]:
            g["step"] = "deer"
            return
    elif type_ == "eagle":
        if g["deck"]:
            tile = g["deck"].pop()
            events.append(f"🦅 The Eagle brings {tile_name(tile)}.")
            _place_land(g, idx, tile, events)
    elif type_ == "bear":
        if g["deck"]:
            p["hand"].append(g["deck"].pop())
            events.append(f"🐻 {p['name']} draws a Land tile.")
    elif type_ == "fly":
        if opp["hand"]:
            tile = opp["hand"].pop(rng.randrange(len(opp["hand"])))
            events.append(f"🪰 The Fly steals {tile_name(tile)} "
                          f"from {opp['name']}.")
            _place_land(g, idx, tile, events)
            if g["deck"]:
                opp["hand"].append(g["deck"].pop())
    elif type_ == "beetle":
        if any(g["display"]):
            g["step"] = "beetle"
            return
    elif type_ == "marmot":
        g["extra_turn"] = True
    _advance(g, events, rng)


def apply_action(g, player_index, action_id, rng=None):
    """Returns an error string, or None on success.  Events are
    appended to g['events']."""
    if g["phase"] != "play":
        return "Game is not in play."
    if player_index != actor_index(g):
        return "Not your turn."
    rng = rng or random
    p = g["players"][player_index]
    events = []
    step = g["step"]
    valid = {o["id"] for o in pending_options(g)}
    if action_id not in valid:
        return "That move is not available now."

    if step == "play" and action_id.startswith("capture"):
        i_s, d_s = action_id[len("capture"):].split("_")
        tile = p["hand"].pop(int(i_s))
        captured = _take_display(g, int(d_s))
        events.append(f"🏔️ {p['name']} plays {tile_name(tile)} and "
                      f"captures {tile_name(captured)}.")
        _place_land(g, player_index, tile, events)
        _place_land(g, player_index, captured, events)
        g["passes"] = 0
        _advance(g, events, rng)
    elif step == "play" and action_id.startswith("play"):
        tile = p["hand"].pop(int(action_id[len("play"):]))
        g["display"].append([tile])
        events.append(f"🏔️ {p['name']} plays {tile_name(tile)} to "
                      "the display — second chance!")
        drawn = g["deck"].pop()
        if _captures(drawn, g["display"]):
            g["second_tile"] = drawn
            g["step"] = "second"
            events.append(f"🎲 The second-chance tile is "
                          f"{tile_name(drawn)} — capture with it!")
        else:
            g["display"].append([drawn])
            events.append(f"🎲 {tile_name(drawn)} captures nothing "
                          "either — it joins the display and "
                          f"{p['name']} takes a Rainbow.")
            g["pending_rainbows"] += 1
            _advance(g, events, rng)
    elif step == "second":
        d = int(action_id[len("second_capture"):])
        tile = g["second_tile"]
        g["second_tile"] = None
        captured = _take_display(g, d)
        events.append(f"🏔️ {p['name']} captures "
                      f"{tile_name(captured)} with {tile_name(tile)}.")
        _place_land(g, player_index, tile, events)
        _place_land(g, player_index, captured, events)
        g["passes"] = 0
        _advance(g, events, rng)
    elif step in ("rainbow", "rainbow_move"):
        r_s, c_s = action_id[len("rainbow"):].split("_")
        r, c = int(r_s), int(c_s)
        p["panorama"][_key(r, c)] = "rainbow"
        g["placed_this_turn"].append([r, c])
        if step == "rainbow":
            g["pending_rainbows"] -= 1
            g["rainbow_supply"] -= 1
        else:
            g["pending_rainbow_moves"].pop(0)
        events.append(f"🌈 {p['name']} places a Rainbow at "
                      f"{ROWS[r][0]} {c + 1}.")
        _advance(g, events, rng)
    elif step == "spirit" and action_id == "spirit_draw":
        g["drawn_spirits"] = [g["spirit_deck"].pop()
                              for _ in range(min(2,
                                                 len(g["spirit_deck"])))]
        g["step"] = "spirit_pick"
        events.append(f"✨ {p['name']} draws "
                      f"{len(g['drawn_spirits'])} Spirits.")
    elif step == "spirit" and action_id.startswith("spirit_faceup"):
        i_s, r_s, c_s = action_id[len("spirit_faceup"):].split("_")
        type_ = g["spirit_faceup"].pop(int(i_s))
        _meet_spirit(g, player_index, type_, int(r_s), int(c_s),
                     events, rng)
    elif step == "spirit_pick":
        i_s, r_s, c_s = action_id[len("spirit_pick"):].split("_")
        type_ = g["drawn_spirits"].pop(int(i_s))
        # The unchosen spirit joins the face-up collection.
        g["spirit_faceup"].extend(g["drawn_spirits"])
        g["drawn_spirits"] = []
        _meet_spirit(g, player_index, type_, int(r_s), int(c_s),
                     events, rng)
    elif step == "deer":
        tile = p["hand"].pop(int(action_id[len("deer"):]))
        events.append(f"🦌 {p['name']} adds {tile_name(tile)} from "
                      "hand to the panorama.")
        _place_land(g, player_index, tile, events)
        _advance(g, events, rng)
    elif step == "beetle":
        tile = _take_display(g, int(action_id[len("beetle"):]))
        events.append(f"🪲 {p['name']} adds {tile_name(tile)} from "
                      "the display to the panorama.")
        _place_land(g, player_index, tile, events)
        _advance(g, events, rng)
    else:
        return "Unknown action."

    g["events"].extend(events)
    g["events"] = g["events"][-40:]
    return None


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🏔️ <b>Solstis lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Solstis, add an NPC if you like, then "
                "▶️ Start game — or open the Mini App below.")
    display = ", ".join(tile_name(s[-1]) + (" (+1 under)"
                                            if len(s) > 1 else "")
                        for s in g["display"]) or "—"
    lines = [f"🏔️ <b>Solstis</b> — deck {len(g['deck'])}, "
             f"rainbows {g['rainbow_supply']}, "
             f"spirits {len(g['spirit_deck'])} face down"
             + (", face up: " + ", ".join(
                 spirit_name(t) for t in g["spirit_faceup"])
                if g["spirit_faceup"] else ""),
             f"Display: {display}"]
    actor = actor_index(g)
    for i, p in enumerate(g["players"]):
        s = score_player(p)
        land = sum(1 for v in p["panorama"].values() if v == "land")
        spirits = ", ".join(spirit_name(x["type"])
                            for x in p["spirits"]) or "—"
        turn = "▶️ " if actor == i else ""
        lines.append(
            f"{turn}<b>{p['name']}</b>: {s['total']} ⭐ so far "
            f"(panorama {s['biggest']}, fires {s['fires']}, "
            f"spirits {s['spirits']}), {land} land + "
            f"{s['rainbows']} rainbow tiles, hand {len(p['hand'])}\n"
            f"   spirits: {spirits}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: viewer's hand only; display shows face-up tiles
    plus stack depth; drawn spirits only for the player choosing."""
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")),
            "hand": p["hand"] if i == viewer_index else [],
            "hand_count": len(p["hand"]),
            "panorama": p["panorama"],
            "spirits": p["spirits"],
            "score": score_player(p),
        })
    actor = actor_index(g)
    return {
        "phase": g["phase"], "step": g["step"],
        "current": g["current"], "actor": actor,
        "first_player": g["first_player"], "players": players,
        "deck_count": len(g["deck"]),
        "display": [{"tile": s[-1], "under": len(s) - 1}
                    for s in g["display"]],
        "rainbow_supply": g["rainbow_supply"],
        "spirit_deck_count": len(g["spirit_deck"]),
        "spirit_faceup": g["spirit_faceup"],
        "second_tile": g["second_tile"],
        "drawn_spirits": (g["drawn_spirits"]
                          if viewer_index == actor else []),
        "new_squares": [list(x) for x in _new_squares(
            g, g["players"][actor])] if actor is not None else [],
        "pending_options": (pending_options(g)
                            if viewer_index == actor else []),
        "winners": g["winners"], "winner": g["winner"],
        "scores": g["scores"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _evaluate(g, idx):
    me = g["players"][idx]
    opp = g["players"][1 - idx]
    s_me = score_player(me)
    s_opp = score_player(opp)
    land_me = sum(1 for v in me["panorama"].values() if v == "land")
    land_opp = sum(1 for v in opp["panorama"].values() if v == "land")
    value = (s_me["total"] - s_opp["total"]) * 3.0
    value += (land_me - land_opp) * 0.35
    value += (s_me["rainbows"] - s_opp["rainbows"]) * 0.2
    value += (len(me["spirits"]) - len(opp["spirits"])) * 0.8
    # Adjacency grows the biggest section and completes squares.
    occupied = {_parse(k) for k in me["panorama"]}
    pairs = sum(1 for r, c in occupied
                for n in ((r + 1, c), (r, c + 1)) if n in occupied)
    value += pairs * 0.12
    value += len(_new_squares(g, me)) * 1.5
    if g["phase"] == "game_end":
        if g["winner"] == idx:
            value += 100
        elif g["winner"] is not None:
            value -= 100
    return value


def _npc_choose(g, rng):
    idx = actor_index(g)
    opts = [o["id"] for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    best, best_value = None, None
    for action in opts:
        sim = copy.deepcopy(g)
        # Fixed seed: the NPC judges the move, not the luck of the
        # simulated draw, and never mutates the real game.
        if apply_action(sim, idx, action, rng=random.Random(20261218)):
            continue
        value = _evaluate(sim, idx) + rng.uniform(0, 0.25)
        # Drawing spirits is a gamble on two unknown tiles; value
        # the option to pick the better one.
        if action == "spirit_draw":
            value += 0.6
        if best_value is None or value > best_value:
            best, best_value = action, value
    return best or opts[0]


def autoplay_npcs(g, events=None, rng=None):
    rng = rng or random
    guard = 0
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 1000:
            break
        action = _npc_choose(g, rng)
        if action is None or apply_action(g, idx, action, rng=rng):
            break
    if events is not None:
        events.extend(g["events"][-6:])
    return g


RULES = (
    "🏔️ <b>Solstis</b> (2 players) — capture Land tiles to rebuild "
    "the mountain panorama, meet Spirits and light the peak fires.\n"
    "• Setup: 6 display stacks (face-up tile over a face-down one), "
    "3 hand tiles each, 30 in the Land deck, 12 Rainbows, 14 Spirits "
    "face down. Every Land tile belongs in one panorama cell: its "
    "number is the column (1-10), its colour the row (purple 4-7, "
    "pink 3-8, blue 2-9, green/orange/red 1-10).\n"
    "• Your turn: play a hand tile. If it shares its row (colour) "
    "or column (number) with a face-up display tile you MUST "
    "capture one of them — both tiles go into your panorama and "
    "the tile underneath flips up. If your tile captures nothing "
    "it joins the display and you draw a second-chance tile: "
    "capture with it if you can; if it captures nothing either, "
    "it joins the display and you place a Rainbow tile next to a "
    "tile already in your panorama (anywhere if it is empty). "
    "Rainbows are wild: they connect sections and paths but score "
    "nothing. If you later gain the Land tile for a Rainbow's "
    "cell, the Rainbow moves elsewhere — unless a Spirit blocks "
    "it, in which case the Land tile is discarded.\n"
    "• Spirits: completing a 2×2 square in your panorama lets you "
    "meet one Spirit per turn — take a face-up one, or draw 2, "
    "meet 1 and leave the other face up. It sits in the middle of "
    "the square. Plain-background Spirits act at once (Fish: "
    "Rainbow; Deer: add a hand tile, draw 2 at end of turn; "
    "Eagle: add the top Land tile; Bear: draw a tile; Fly: steal "
    "a random hand tile from your opponent, who draws a "
    "replacement; Beetle: add a face-up display tile; Marmot: "
    "another full turn). Blue Spirits score at the end (Bee: +1 "
    "per plain Spirit; Ladybug: +1 per unlit Fire; Wolf: +1 per "
    "separate section; Squirrel: add your hand tiles at the end; "
    "Bird: +1 per other blue Spirit; Frog: +1 per Rainbow; Moth: "
    "+1 per lit Fire).\n"
    "• End your turn by drawing a Land tile. When the deck runs "
    "out, you may only play if you can capture; otherwise you "
    "pass, and the game ends when both players pass.\n"
    "• Scoring: 1 ⭐ per Land tile in your biggest connected "
    "section (Rainbows connect but score 0), 1 ⭐ per lit Fire "
    "(a Fire tile connected through your tiles to the bottom red "
    "row; the Fire split between purple 5 and 6 needs both), "
    "1 ⭐ per Spirit plus blue bonuses. Most ⭐ wins; ties share "
    "the win.\n"
    "• The Evil Spirit and the Firefly expansion (both off on the "
    "BGA table this was built from) are not implemented yet.\n"
    "Commands: /solstis /solstis_join /solstis_join_npc "
    "/solstis_start /solstis_act &lt;action&gt; /solstis_cancel "
    "/solstis_rules /solstis_rematch — or tap the tiles in the "
    "Mini App (hands are private, so that is where you play)."
)
