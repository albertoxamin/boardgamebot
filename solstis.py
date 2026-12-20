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
Cell 15 is the Evil Spirit and 16-19 the Firefly expansion
(Holy Cow, Phoenix, Viper, Fox).  Both are lobby options
(FB-0286, from Annalisa's BGA table 965335527 with the Firefly
expansion enabled; rules per the BGA help and the expansion
rulebook): the Firefly toggle adds the 4 spirits and firefly
tokens for extra 2x2 squares (4 fireflies win at once), the
Evil Spirit toggle adds cell 15 -- base rules on its own
(keep it, pass it on your next Spirit, at the end it covers
one of your Spirits chosen by your opponent), expansion rules
with Fireflies (it is placed on the opponent's panorama and
blocks that cell until its host meets a Spirit and sends it
back).  Solo mode is not implemented; the NPC plays the
second seat instead.
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 2
HAND_SIZE = 3
DISPLAY_STACKS = 6
RAINBOW_SUPPLY = 12
FIREFLY_SUPPLY = 7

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
    "evil": ("Evil Spirit", 15, "evil",
             "pass it on when you meet another Spirit"),
    "cow": ("Holy Cow", 16, "blue",
            "+1 per Land tile in your second-biggest section"),
    "phoenix": ("Phoenix", 17, "blue", "+1 per Firefly"),
    "viper": ("Viper", 18, "plain",
              "take an isolated Land tile from your opponent's "
              "panorama"),
    "fox": ("Fox", 19, "plain",
            "choose the tile your opponent must play next turn"),
}
BASE_SPIRITS = tuple(t for t in SPIRITS
                     if t not in ("evil", "cow", "phoenix",
                                   "viper", "fox"))
FIREFLY_SPIRITS = ("cow", "phoenix", "viper", "fox")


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
            "panorama": {}, "spirits": [], "fireflies": [],
            "evil": False, "evil_cell": None, "forced": None}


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
            "spirit_square": None, "evil_to_place": False,
            "evil_just_gained": False, "evil_holder": None,
            "firefly": False, "evil_spirit": False,
            "firefly_supply": FIREFLY_SUPPLY,
            "extra_turn": False, "end_draw": 1,
            "winners": [], "winner": None, "scores": None,
            "events": []}


def set_option(g, name, enabled):
    """Lobby toggles (FB-0286): "firefly" and "evil_spirit"."""
    if name not in ("firefly", "evil_spirit"):
        return "Unknown Solstis option."
    if g.get("phase") != "lobby":
        return "Options can only be changed in the lobby."
    g[name] = bool(enabled)
    return None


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
        p["fireflies"] = []
        p["evil"] = False
        p["evil_cell"] = None
        p["forced"] = None
    g["deck"] = deck
    spirits = list(BASE_SPIRITS)
    if g.get("evil_spirit"):
        spirits.append("evil")
    if g.get("firefly"):
        spirits.extend(FIREFLY_SPIRITS)
    rng.shuffle(spirits)
    g["firefly_supply"] = FIREFLY_SUPPLY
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
    opts = [label for on, label in
            ((g.get("firefly"), "🌟 Firefly expansion"),
             (g.get("evil_spirit"), "👹 Evil Spirit")) if on]
    g["events"] = ["🏔️ Solstis started — "
                   f"{g['players'][g['current']]['name']} plays first."
                   + (" (" + ", ".join(opts) + " on)" if opts else "")]
    return None


def _reset_turn(g):
    g["step"] = "play"
    g["second_tile"] = None
    g["drawn_spirits"] = []
    g["pending_rainbows"] = 0
    g["pending_rainbow_moves"] = []
    g["placed_this_turn"] = []
    g["spirit_done"] = False
    g["spirit_square"] = None
    g["evil_to_place"] = False
    g["evil_just_gained"] = False
    g["extra_turn"] = False
    g["end_draw"] = 1


def actor_index(g):
    if g["phase"] != "play":
        return None
    if g.get("step") == "evil_cover":
        # The opponent of the Evil Spirit holder chooses which
        # Spirit it covers at the end (base rules).
        holder = g.get("evil_holder")
        return 1 - holder if holder in (0, 1) else g["current"]
    return g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def _captures(tile, display):
    """Display stack indices whose face-up tile `tile` can capture."""
    return [i for i, stack in enumerate(display)
            if stack and (stack[-1]["r"] == tile["r"]
                          or stack[-1]["c"] == tile["c"])]


def _forced_index(p):
    forced = p.get("forced")
    if not forced:
        return None
    for i, t in enumerate(p["hand"]):
        if t["r"] == forced["r"] and t["c"] == forced["c"]:
            return i
    return None


def _can_capture_any(p, display):
    fi = _forced_index(p)
    hand = [p["hand"][fi]] if fi is not None else p["hand"]
    return any(_captures(t, display) for t in hand)


def _neighbours(r, c):
    return [(r + dr, c + dc) for dr, dc in
            ((1, 0), (-1, 0), (0, 1), (0, -1))
            if (r + dr, c + dc) in CELL_SET]


def _rainbow_cells(p):
    """Empty cells a rainbow may go on: orthogonally next to a placed
    tile, or anywhere when the panorama is still empty."""
    occupied = {_parse(k) for k in p["panorama"]}
    evil = tuple(p["evil_cell"]) if p.get("evil_cell") else None
    if not occupied:
        return [cell for cell in CELLS if cell != evil]
    out = []
    for r, c in CELLS:
        if (r, c) in occupied or (r, c) == evil:
            continue
        if any(n in occupied for n in _neighbours(r, c)):
            out.append((r, c))
    return out


def _evil_cells(p):
    """Cells the Evil Spirit may block in p's panorama (expansion
    rules): empty, next to a placed tile -- Rainbow rules."""
    return _rainbow_cells(p)


def _isolated_land(p):
    """Land tiles forming a section of their own (Viper)."""
    out = []
    for comp in _components(p):
        if len(comp) == 1:
            (r, c), = comp
            if p["panorama"][_key(r, c)] == "land":
                out.append((r, c))
    return sorted(out)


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
    taken |= {tuple(f) for f in p.get("fireflies", [])}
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
        forced = _forced_index(p)
        for i, tile in enumerate(p["hand"]):
            if forced is not None and i != forced:
                continue    # Fox: this tile must be played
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
    elif step == "viper":
        opp = g["players"][1 - idx]
        for r, c in _isolated_land(opp):
            opts.append({
                "id": f"viper{r}_{c}", "enabled": True,
                "label": f"🐍 Take the isolated "
                         f"{tile_name({'r': r, 'c': c})} from "
                         f"{opp['name']}'s panorama"})
    elif step == "fox":
        opp = g["players"][1 - idx]
        for i, tile in enumerate(opp["hand"]):
            opts.append({
                "id": f"fox{i}", "enabled": True,
                "label": f"🦊 {opp['name']} must play "
                         f"{tile_name(tile)} next turn"})
    elif step == "evil_place":
        opp = g["players"][1 - idx]
        for r, c in _evil_cells(opp):
            opts.append({
                "id": f"evil_place{r}_{c}", "enabled": True,
                "label": f"👹 Place the Evil Spirit on "
                         f"{ROWS[r][0]} {c + 1} in "
                         f"{opp['name']}'s panorama"})
    elif step == "evil_cover":
        holder = g["players"][g["evil_holder"]]
        for i, sp in enumerate(holder["spirits"]):
            opts.append({
                "id": f"evil_cover{i}", "enabled": True,
                "label": f"👹 Cover the {spirit_name(sp['type'])}"})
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
    # A Spirit covered by the Evil Spirit earns nothing and does
    # not count towards the others' bonuses.
    types = [s["type"] for s in p["spirits"] if not s.get("covered")]
    land_counts = sorted(
        (sum(1 for r, c in comp
             if p["panorama"][_key(r, c)] == "land")
         for comp in comps), reverse=True)
    fireflies = p.get("fireflies", [])
    # A Firefly scores like a lit Fire: a path of tiles from its
    # square to the bottom row.
    firefly_points = 0
    for fr, fc in fireflies:
        cells = [(fr, fc), (fr + 1, fc), (fr, fc + 1),
                 (fr + 1, fc + 1)]
        if any(comp_of.get(cell) for cell in cells
               if _key(*cell) in p["panorama"]):
            firefly_points += 1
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
        elif t == "cow":
            b = land_counts[1] if len(land_counts) > 1 else 0
        elif t == "phoenix":
            b = len(fireflies)
        if b:
            detail[t] = b
            bonus += b
    spirits = len(types) + bonus
    return {"biggest": biggest, "fires": fires_lit,
            "fires_present": fires_present, "spirits": spirits,
            "spirit_bonus": detail, "sections": len(comps),
            "rainbows": rainbows,
            "fireflies": len(fireflies),
            "firefly_points": firefly_points,
            "total": biggest + fires_lit + spirits
                     + firefly_points}


# ---------------------------------------------------------------- placement

def _place_land(g, idx, tile, events):
    """Put a land tile in its panorama cell, handling a rainbow
    already sitting there (free: it must move; blocked by a spirit:
    the land tile is discarded)."""
    p = g["players"][idx]
    key = _key(tile["r"], tile["c"])
    if p.get("evil_cell") and \
            tuple(p["evil_cell"]) == (tile["r"], tile["c"]):
        events.append(
            f"👹 {tile_name(tile)} lands where the Evil Spirit "
            "sits — the Land tile is discarded.")
        return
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
        if g.get("evil_to_place"):
            opp = g["players"][1 - idx]
            if _evil_cells(opp):
                g["step"] = "evil_place"
                return
            g["evil_to_place"] = False
            p["evil_cell"] = None
            events.append("👹 The Evil Spirit has nowhere to go "
                          "and vanishes.")
            continue
        break
    _finish_turn(g, events, rng)


def _award_fireflies(g, events):
    """Firefly expansion: every extra 2x2 square completed this
    turn (beyond the one hosting the Spirit) gets a Firefly.
    Returns True when that wins the game at once (4 Fireflies)."""
    if not g.get("firefly"):
        return False
    p = g["players"][g["current"]]
    squares = _new_squares(g, p)
    spirit_square = tuple(g["spirit_square"]) \
        if g.get("spirit_square") else None
    extras = [sq for sq in squares if sq != spirit_square]
    if spirit_square is None and extras:
        # No Spirit could be met: the first square is the one
        # that would have hosted it, the rest get Fireflies.
        extras = extras[1:]
    for sq in extras:
        if g.get("firefly_supply", 0) <= 0:
            break
        g["firefly_supply"] -= 1
        p.setdefault("fireflies", []).append(list(sq))
        events.append(f"🌟 {p['name']} completed another 2×2 "
                      "square — a Firefly settles there "
                      f"({len(p['fireflies'])}/4).")
    if len(p.get("fireflies", [])) >= 4:
        g["scores"] = [score_player(x) for x in g["players"]]
        g["winners"] = [p["name"]]
        g["winner"] = g["current"]
        g["phase"] = "game_end"
        g["step"] = "play"
        events.append(f"🌟🌟🌟🌟 {p['name']} has 4 Fireflies "
                      "and wins at once!")
        return True
    return False


def _finish_turn(g, events, rng):
    idx = g["current"]
    p = g["players"][idx]
    if _award_fireflies(g, events):
        return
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
                if p.get("evil_cell") and \
                        tuple(p["evil_cell"]) == (tile["r"],
                                                   tile["c"]):
                    continue    # blocked by the Evil Spirit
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
    # Base Evil Spirit: its holder covers one of their Spirits,
    # chosen by the opponent, before scoring.
    if g.get("evil_spirit") and not g.get("firefly"):
        for i, p in enumerate(g["players"]):
            if p.get("evil") and p["spirits"]:
                g["evil_holder"] = i
                g["step"] = "evil_cover"
                events.append(
                    f"👹 {p['name']} still holds the Evil Spirit "
                    f"— {g['players'][1 - i]['name']} chooses "
                    "which of their Spirits it covers.")
                return
    _finalize_scores(g, events)


def _finalize_scores(g, events):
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
            f" + fires {s['fires']} + spirits {s['spirits']}"
            + (f" + fireflies {s['firefly_points']}"
               if s.get("fireflies") else "") + ")")
    events.append("🏆 " + " · ".join(lines) + " — "
                  + (" & ".join(g["winners"]) + " win!"
                     if len(g["winners"]) > 1
                     else f"{g['winners'][0]} wins!"))


def _gain_evil(g, idx, events):
    """The Evil Spirit was drawn (or, defensively, taken face
    up): base rules -- idx keeps it in front of their panorama;
    Firefly rules -- idx will place it on the opponent's."""
    p = g["players"][idx]
    g["spirit_done"] = True
    if g.get("firefly"):
        g["evil_to_place"] = True
        events.append(f"👹 {p['name']} drew the Evil Spirit — "
                      "it goes on "
                      f"{g['players'][1 - idx]['name']}'s panorama!")
    else:
        p["evil"] = True
        g["evil_just_gained"] = True
        events.append(f"👹 {p['name']} drew the Evil Spirit and "
                      "must keep it — meet another Spirit to "
                      "pass it on!")


def _meet_spirit(g, idx, type_, r, c, events, rng):
    p = g["players"][idx]
    opp = g["players"][1 - idx]
    if type_ == "evil":
        _gain_evil(g, idx, events)
        _advance(g, events, rng)
        return
    p["spirits"].append({"type": type_, "r": r, "c": c})
    g["spirit_done"] = True
    g["spirit_square"] = [r, c]
    events.append(f"✨ {p['name']} meets the {spirit_name(type_)} "
                  f"— {SPIRITS[type_][3]}.")
    # Meeting a new Spirit passes the Evil Spirit on: base rules
    # it changes hands at once (unless it was just drawn with
    # this Spirit); Firefly rules its host sends it back onto
    # the opponent's panorama once effects resolve (_advance).
    if g.get("firefly"):
        if p.get("evil_cell"):
            g["evil_to_place"] = True
    elif p.get("evil") and not g.get("evil_just_gained"):
        p["evil"] = False
        opp["evil"] = True
        events.append(f"👹 {p['name']} passes the Evil Spirit "
                      f"to {opp['name']}!")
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
            if opp.get("forced") and \
                    (opp["forced"]["r"], opp["forced"]["c"]) == \
                    (tile["r"], tile["c"]):
                opp["forced"] = None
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
    elif type_ == "viper":
        if _isolated_land(opp):
            g["step"] = "viper"
            return
        events.append("🐍 The Viper finds no isolated tile — "
                      "its effect is lost.")
    elif type_ == "fox":
        if opp["hand"]:
            g["step"] = "fox"
            return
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
        p["forced"] = None
        captured = _take_display(g, int(d_s))
        events.append(f"🏔️ {p['name']} plays {tile_name(tile)} and "
                      f"captures {tile_name(captured)}.")
        _place_land(g, player_index, tile, events)
        _place_land(g, player_index, captured, events)
        g["passes"] = 0
        _advance(g, events, rng)
    elif step == "play" and action_id.startswith("play"):
        tile = p["hand"].pop(int(action_id[len("play"):]))
        p["forced"] = None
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
        drawn = [g["spirit_deck"].pop()
                 for _ in range(min(2, len(g["spirit_deck"])))]
        events.append(f"✨ {p['name']} draws {len(drawn)} Spirits.")
        if "evil" in drawn:
            # Forced to keep both: the Evil Spirit plus the
            # other drawn Spirit, placed as usual.
            drawn.remove("evil")
            _gain_evil(g, player_index, events)
            if not drawn:
                _advance(g, events, rng)
                g["events"].extend(events)
                g["events"] = g["events"][-40:]
                return None
        g["drawn_spirits"] = drawn
        g["step"] = "spirit_pick"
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
    elif step == "viper":
        r_s, c_s = action_id[len("viper"):].split("_")
        tile = {"r": int(r_s), "c": int(c_s)}
        opp = g["players"][1 - player_index]
        opp["panorama"].pop(_key(tile["r"], tile["c"]), None)
        events.append(f"🐍 {p['name']} takes the isolated "
                      f"{tile_name(tile)} from {opp['name']}.")
        _place_land(g, player_index, tile, events)
        _advance(g, events, rng)
    elif step == "fox":
        opp = g["players"][1 - player_index]
        tile = opp["hand"][int(action_id[len("fox"):])]
        opp["forced"] = dict(tile)
        events.append(f"🦊 The Fox makes {opp['name']} play "
                      f"{tile_name(tile)} next turn.")
        _advance(g, events, rng)
    elif step == "evil_place":
        r_s, c_s = action_id[len("evil_place"):].split("_")
        opp = g["players"][1 - player_index]
        p["evil_cell"] = None
        opp["evil_cell"] = [int(r_s), int(c_s)]
        g["evil_to_place"] = False
        events.append(
            f"👹 {p['name']} places the Evil Spirit on "
            f"{ROWS[int(r_s)][0]} {int(c_s) + 1} in "
            f"{opp['name']}'s panorama — that cell is blocked.")
        _advance(g, events, rng)
    elif step == "evil_cover":
        holder = g["players"][g["evil_holder"]]
        sp = holder["spirits"][int(action_id[len("evil_cover"):])]
        sp["covered"] = True
        holder["evil"] = False
        events.append(f"👹 The Evil Spirit covers "
                      f"{holder['name']}'s "
                      f"{spirit_name(sp['type'])} — it earns "
                      "nothing.")
        _finalize_scores(g, events)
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
                f"🌟 Firefly expansion: "
                f"{'on' if g.get('firefly') else 'off'} · "
                f"👹 Evil Spirit: "
                f"{'on' if g.get('evil_spirit') else 'off'}\n"
                "Tap 🙋 Join Solstis, add an NPC if you like, then "
                "▶️ Start game — or open the Mini App below.")
    display = ", ".join(tile_name(s[-1]) + (" (+1 under)"
                                            if len(s) > 1 else "")
                        for s in g["display"]) or "—"
    lines = [f"🏔️ <b>Solstis</b> — deck {len(g['deck'])}, "
             f"rainbows {g['rainbow_supply']}, "
             + (f"fireflies {g.get('firefly_supply', 0)} left, "
                if g.get("firefly") else "")
             + f"spirits {len(g['spirit_deck'])} face down"
             + (", face up: " + ", ".join(
                 spirit_name(t) for t in g["spirit_faceup"])
                if g["spirit_faceup"] else ""),
             f"Display: {display}"]
    actor = actor_index(g)
    for i, p in enumerate(g["players"]):
        s = score_player(p)
        land = sum(1 for v in p["panorama"].values() if v == "land")
        spirits = ", ".join(
            spirit_name(x["type"])
            + (" (covered 👹)" if x.get("covered") else "")
            for x in p["spirits"]) or "—"
        extras = ""
        if p.get("fireflies"):
            extras += f" 🌟×{len(p['fireflies'])}"
        if p.get("evil"):
            extras += " 👹 holds the Evil Spirit"
        if p.get("evil_cell"):
            r, c = p["evil_cell"]
            extras += (f" 👹 Evil Spirit blocks "
                       f"{ROWS[r][0]} {c + 1}")
        if p.get("forced"):
            extras += (f" 🦊 must play "
                       f"{tile_name(p['forced'])}")
        turn = "▶️ " if actor == i else ""
        lines.append(
            f"{turn}<b>{p['name']}</b>: {s['total']} ⭐ so far "
            f"(panorama {s['biggest']}, fires {s['fires']}, "
            f"spirits {s['spirits']}), {land} land + "
            f"{s['rainbows']} rainbow tiles, hand {len(p['hand'])}\n"
            f"   spirits: {spirits}{extras}")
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
            "fireflies": p.get("fireflies", []),
            "evil": bool(p.get("evil")),
            "evil_cell": p.get("evil_cell"),
            "forced": p.get("forced"),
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
        "firefly": bool(g.get("firefly")),
        "evil_spirit": bool(g.get("evil_spirit")),
        "firefly_supply": g.get("firefly_supply", FIREFLY_SUPPLY),
        "evil_holder": g.get("evil_holder"),
        "spirit_deck_count": len(g["spirit_deck"]),
        "spirit_faceup": g["spirit_faceup"],
        "second_tile": g["second_tile"],
        "opp_hand": (g["players"][1 - actor]["hand"]
                     if actor is not None
                     and viewer_index == actor
                     and g.get("step") == "fox" else []),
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
    value += (len(me.get("fireflies", []))
              - len(opp.get("fireflies", []))) * 2.0
    if me.get("evil"):
        value -= 2.0
    if opp.get("evil"):
        value += 2.0
    if me.get("evil_cell"):
        value -= 1.0
    if opp.get("evil_cell"):
        value += 1.0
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
        if action.startswith("fox"):
            # Prefer forcing a tile that captures nothing.
            tile = g["players"][1 - idx]["hand"][int(action[3:])]
            if not _captures(tile, g["display"]):
                value += 1.5
        if best_value is None or value > best_value:
            best, best_value = action, value
    return best or opts[0]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act or
    the game ends (a Marmot extra turn chains into the same call;
    the Evil Spirit cover choice belongs to the holder's opponent,
    so a human may be the actor who stops the loop).

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC decision (the NPC-to-move
    frame), then after each distinct decision - a capture or
    second-chance play, a Rainbow placed/moved, a Spirit drawn,
    met or picked, and each Spirit-effect choice (Deer, Beetle,
    Viper, Fox, Evil placement/cover) - so the caller can snapshot
    the board and the Mini App can tick through the turn instead of
    seeing it land instantly.  The last call sees the final state.
    on_step must not mutate the game."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 1000:
            break
        action = _npc_choose(g, rng)
        if action is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        if apply_action(g, idx, action, rng=rng):
            break
        if on_step is not None:
            on_step(g)
    if events is not None:
        events.extend(g["events"][-6:])
    return g


RULES = (
    "🏔️ <b>Solstis</b> (2 players) — capture Land tiles to rebuild "
    "the mountain panorama, meet Spirits and light the peak fires.\n"
    "• Setup: 6 display stacks (face-up tile over a face-down one), "
    "3 hand tiles each, 30 in the Land deck, 12 Rainbows, Spirits "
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
    "• Lobby options (toggle before starting): 🌟 Firefly "
    "expansion and 👹 Evil Spirit.\n"
    "• 🌟 Fireflies: 4 extra Spirits join the pile (Holy Cow: "
    "+1 per Land tile in your second-biggest section; Phoenix: "
    "+1 per Firefly; Viper: take an isolated Land tile from "
    "your opponent; Fox: choose the tile your opponent must "
    "play next turn). Every extra 2×2 square you complete in a "
    "turn beyond the Spirit's square hosts a Firefly instead. "
    "A Firefly connected through your tiles to the bottom row "
    "scores 1 ⭐; collect 4 Fireflies and you win at once.\n"
    "• 👹 Evil Spirit (on its own): it joins the Spirit pile. "
    "Draw it and you must keep both it and the other drawn "
    "Spirit; it sits in front of your panorama until you meet "
    "another Spirit, then it passes to your opponent. Whoever "
    "holds it at the end covers one of their own Spirits, "
    "chosen by the opponent — it earns nothing.\n"
    "• 👹 with 🌟 Fireflies the Evil Spirit changes: drawn, it "
    "is placed on your opponent's panorama next to a tile "
    "(Rainbow rules) and blocks that cell — a Land tile gained "
    "for it is discarded. Its host sends it back the same way "
    "after meeting a new Spirit. No end-game penalty.\n"
    "Commands: /solstis /solstis_join /solstis_join_npc "
    "/solstis_firefly &lt;on|off&gt; /solstis_evil &lt;on|off&gt; "
    "/solstis_start /solstis_act &lt;action&gt; /solstis_cancel "
    "/solstis_rules /solstis_rematch — or tap the tiles in the "
    "Mini App (hands are private, so that is where you play)."
)
