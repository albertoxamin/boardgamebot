"""Harmonies engine (FB-0328/0329).

Pure, serialisable-dict engine for Harmonies (Johan Benvenuto,
Libellud, 2024) with the Pulse and Crescendo expansions, following
the Libellud rulebooks and the Board Game Arena implementation
Annalisa linked (table 966641630; BGA release 261221-0836, art and
sources in sources/harmonies/bga/).

BGA card ids are kept: 1-32 base Animal cards, 33-42 Nature's
Spirit cards (not implemented - no lobby toggle was asked for),
43-52 Pulse Animal cards (patterns may be mirrored), 53-62
Crescendo Whisper cards and 63-72 Crescendo Sanctuary tiles.
Card patterns and point tracks were read off the BGA card sheet
(animalCards.jpg, 10x7 cells of 300x516; sanctuaryCards.png pairs
of in-progress/completed faces); the habitat shapes are encoded
abstractly (pair / line / V / triangle / quad) with a (colour,
height) stack per hex and the cube target index.

Lobby options live in the state: ``side`` ("A"/"B", plus "C"/"D"
from Crescendo), ``pulse`` and ``crescendo`` booleans, toggled via
the lobby pending_options ids toggle_side / toggle_pulse /
toggle_crescendo so Telegram and Mini App buttons send the same
actions.  Crescendo switches on all three modules together
(Sanctuaries + Whispers + boards C/D available); the physical game
lets groups pick modules individually.

Turn flow (any order, as in the rulebook): take the 3 tokens from
one Central space (mandatory, once) and place them one by one,
optionally take 1 face-up Animal/Whisper card, optionally take 1
Sanctuary tile (Crescendo), place Animal/Whisper cubes whenever a
habitat matches, then end the turn (refill Central space, card row
and Sanctuary row).  The game ends when the pouch is empty at
refill time or a player ends a turn with at most 2 empty spaces;
the round is finished so everyone has had equal turns.  A single
player plays the solo game (3 Central spaces, 3 face-up cards,
leftover tokens discarded, suns from the final score).
"""
import copy
import random
from collections import deque

MIN_PLAYERS = 1
MAX_PLAYERS = 4

COLORS = ("blue", "gray", "brown", "green", "yellow", "red")
TOKEN_COUNTS = {"blue": 23, "gray": 23, "brown": 21,
                "green": 19, "yellow": 19, "red": 15}
COLOR_EMOJI = {"blue": "🔵", "gray": "⚪", "brown": "🟤",
               "green": "🟢", "yellow": "🟡", "red": "🔴"}
COLOR_NAME = {"blue": "water", "gray": "mountain", "brown": "trunk",
              "green": "tree", "yellow": "field", "red": "building"}

# ------------------------------------------------------------ boards
# Axial (q, r) cells.  Display: x = 1.5q, y = r + q/2 (flat-top
# hexes in offset columns), matching the BGA board art.
# Side A: 23 spaces, columns of 5/4/5/4/5.  Side B: 25 spaces,
# 4/3/4/3/4/3/4.  Side C: 26 spaces with the centre missing.
# Side D: 25 spaces, most of them dry (see DRY_D).
def _columns(heights, starts):
    cells = []
    for q, (height, start) in enumerate(zip(heights, starts)):
        cells.extend((q, start + i) for i in range(height))
    return cells


BOARDS = {
    "A": _columns([5, 4, 5, 4, 5], [0, 0, -1, -1, -2]),
    "B": _columns([4, 3, 4, 3, 4, 3, 4],
                  [0, 0, -1, -1, -2, -2, -3]),
    "C": [cell for cell in
          _columns([3, 4, 4, 5, 4, 4, 3],
                   [1, 0, -1, -2, -2, -2, -2])
          if cell != (3, 0)],
    "D": ([(0, 1), (0, 2), (1, 0), (1, 1), (1, 2)]
          + _columns([3, 4, 3, 4, 4], [0, -1, -1, -2, -3])[0:0]
          + [(2, r) for r in range(0, 3)]
          + [(3, r) for r in range(-1, 3)]
          + [(4, r) for r in range(-1, 2)]
          + [(5, r) for r in range(-2, 2)]
          + [(6, r) for r in range(-3, 1)]
          + [(7, -3), (7, -2)]),
}
# Side D dry spaces (cracked art on boardSideD.png); the rest are
# ordinary.  A dry space becomes ordinary next to Water.
DRY_D = {(1, 1), (2, 0), (2, 1), (2, 2), (3, -1), (3, 0), (3, 1),
         (3, 2), (4, -1), (4, 0), (4, 1), (5, -2), (5, -1),
         (5, 0), (5, 1), (6, -2), (6, -1), (6, 0)}

DIRS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]


def _key(cell):
    return f"{cell[0]},{cell[1]}"


def _parse(key):
    q, r = key.split(",")
    return int(q), int(r)


def board_cells(side):
    return list(BOARDS[side])


def migrate_side_c(g):
    """Move the misplaced hex in active saves, never rescore a finished game."""
    if g.get("side") != "C" or g.get("phase") == "game_end":
        return
    for p in g.get("players") or []:
        if isinstance(p, dict):
            _move_side_c_hex(p)


def _move_side_c_hex(p):
    for field in ("board", "cubes", "whisper_cubes"):
        pieces = p.get(field, {})
        if "3,3" in pieces:
            pieces["3,-2"] = pieces.pop("3,3")
    for entry in p.get("sanctuaries", []):
        if entry.get("cell") == "3,3":
            entry["cell"] = "3,-2"


def _scoring_cells(g, p):
    cells = set(BOARDS[g["side"]])
    if g["side"] == "C" and g["phase"] == "game_end" and "3,3" in p["board"]:
        cells.remove((3, -2))
        cells.add((3, 3))
    return cells


def neighbours(cell, side):
    return _adjacent(cell, BOARDS[side])


def _adjacent(cell, cells):
    return [(cell[0] + dq, cell[1] + dr) for dq, dr in DIRS
            if (cell[0] + dq, cell[1] + dr) in cells]


# -------------------------------------------------------------- cards
# Habitat shapes as axial offsets.  "v" lists arm, vertex, arm;
# "quad" lists top, left, bottom, right (the top hex touches the
# other three, the bottom touches left and right).
SHAPES = {
    "pair": [(0, 0), (1, 0)],
    "line": [(0, 0), (1, 0), (2, 0)],
    "v": [(1, 0), (0, 0), (-1, 1)],
    "tri": [(0, 0), (1, 0), (0, 1)],
    "quad": [(0, 0), (-1, 1), (0, 1), (1, 0)],
}

_B, _G, _N, _E, _Y, _R = COLORS  # blue gray browN grEen yellow red

# id: (name, points ascending, shape, [(colour, height)], target)
_ANIMALS = {
    1: ("Crocodile", (4, 9, 15), "line",
        [(_E, 3), (_B, 1), (_B, 1)], 2),
    2: ("Ray", (4, 10, 16), "tri", [(_G, 1), (_G, 1), (_B, 1)], 2),
    3: ("Salmon", (3, 6, 10, 16), "pair", [(_G, 3), (_B, 1)], 1),
    4: ("Otter", (5, 10, 16), "line",
        [(_E, 1), (_E, 1), (_B, 1)], 2),
    5: ("Frog", (2, 4, 6, 10, 15), "pair", [(_E, 1), (_B, 1)], 1),
    6: ("Duck", (2, 4, 8, 13), "pair", [(_R, 1), (_B, 1)], 1),
    7: ("Flamingo", (4, 10, 16), "tri",
        [(_Y, 1), (_Y, 1), (_B, 1)], 2),
    8: ("Gecko", (5, 10, 16), "line", [(_Y, 1), (_Y, 1), (_R, 1)], 2),
    9: ("Shrew", (5, 10, 17), "v", [(_Y, 1), (_R, 1), (_Y, 1)], 1),
    10: ("Peacock", (5, 10, 17), "v", [(_B, 1), (_R, 1), (_B, 1)], 1),
    11: ("Squirrel", (4, 9, 15), "pair", [(_E, 2), (_R, 1)], 1),
    12: ("Hedgehog", (5, 12), "tri", [(_E, 1), (_E, 1), (_R, 1)], 2),
    13: ("Bee", (8, 18), "quad",
         [(_E, 2), (_Y, 1), (_Y, 1), (_Y, 1)], 0),
    14: ("Bear", (5, 11), "tri", [(_G, 1), (_G, 1), (_E, 1)], 2),
    15: ("Rabbit", (5, 10, 17), "line",
         [(_R, 1), (_E, 1), (_E, 1)], 2),
    16: ("Parrot", (4, 9, 14), "tri", [(_B, 1), (_B, 1), (_E, 2)], 2),
    17: ("Boar", (4, 8, 13), "pair", [(_R, 1), (_E, 2)], 1),
    18: ("Koala", (3, 6, 10, 15), "pair", [(_E, 1), (_E, 2)], 1),
    19: ("Wolf", (4, 10, 16), "tri", [(_Y, 1), (_Y, 1), (_E, 3)], 2),
    20: ("Kingfisher", (5, 11, 18), "v",
         [(_B, 1), (_E, 3), (_B, 1)], 1),
    21: ("Penguin", (4, 10, 16), "v", [(_B, 1), (_G, 1), (_B, 1)], 1),
    22: ("Bat", (3, 6, 10, 15), "pair", [(_E, 3), (_G, 1)], 1),
    23: ("Fennec Fox", (4, 9, 16), "line",
         [(_Y, 1), (_G, 1), (_G, 1)], 2),
    24: ("Marmot", (5, 11), "tri", [(_B, 1), (_B, 1), (_G, 1)], 2),
    25: ("Eagle", (5, 11), "pair", [(_Y, 1), (_G, 3)], 1),
    26: ("Meerkat", (2, 5, 9, 14), "pair", [(_Y, 1), (_G, 1)], 1),
    27: ("Crow", (4, 9), "line", [(_R, 1), (_Y, 1), (_R, 1)], 1),
    28: ("Dog", (5, 12), "line", [(_G, 1), (_Y, 1), (_Y, 1)], 2),
    29: ("Arctic Fox", (5, 10, 17), "line",
         [(_E, 2), (_Y, 1), (_E, 2)], 1),
    30: ("Raccoon", (6, 12), "quad",
         [(_Y, 1), (_B, 1), (_B, 1), (_B, 1)], 0),
    31: ("Ladybug", (2, 5, 8, 12, 17), "pair",
         [(_E, 1), (_Y, 1)], 1),
    32: ("Panther", (5, 11), "line", [(_E, 2), (_E, 2), (_Y, 1)], 2),
    # Pulse (43-52): three-colour patterns, mirror allowed.
    43: ("Piranha", (6, 13), "tri", [(_Y, 1), (_E, 3), (_B, 1)], 2),
    44: ("Axolotl", (7, 16), "tri", [(_G, 1), (_E, 1), (_B, 1)], 2),
    45: ("Robin", (4, 10, 17), "tri", [(_E, 1), (_G, 1), (_R, 2)], 2),
    46: ("Seagull", (5, 11), "line", [(_B, 1), (_Y, 1), (_R, 2)], 2),
    47: ("Tiger", (3, 10, 16), "v", [(_B, 1), (_G, 1), (_E, 1)], 2),
    48: ("Chameleon", (4, 8, 15), "v", [(_B, 1), (_E, 1), (_Y, 1)], 1),
    49: ("Camel", (4, 9, 16), "v", [(_R, 1), (_G, 1), (_Y, 1)], 1),
    50: ("Yak", (7, 16), "line", [(_B, 1), (_G, 2), (_Y, 1)], 1),
    51: ("Panda", (5, 13), "tri", [(_E, 3), (_G, 1), (_Y, 1)], 2),
    52: ("Beetle", (5, 12), "line", [(_R, 1), (_Y, 1), (_G, 1)], 1),
}
# Crescendo Whispers (53-62): 2 cubes each, no point track -
# placed cubes score 2, or 5 sharing a space with an Animal cube.
_WHISPERS = {
    53: ("pair", [(_Y, 1), (_R, 1)], 0),
    54: ("pair", [(_R, 2), (_N, 1)], 0),
    55: ("pair", [(_G, 1), (_B, 1)], 0),
    56: ("pair", [(_E, 1), (_G, 1)], 0),
    57: ("pair", [(_B, 1), (_Y, 1)], 0),
    58: ("pair", [(_Y, 1), (_N, 1)], 0),
    59: ("pair", [(_R, 2), (_E, 1)], 0),
    60: ("pair", [(_G, 1), (_E, 2)], 0),
    61: ("pair", [(_E, 2), (_B, 1)], 0),
    62: ("pair", [(_B, 1), (_N, 1)], 0),
}
# Crescendo Sanctuaries (63-72): the exact stack to build
# (bottom to top) and its two colours.
SANCTUARIES = {
    63: ([_G, _B, _B], (_B, _G)),
    64: ([_Y, _B, _B], (_B, _Y)),
    65: ([_G, _N, _E], (_E, _G)),
    66: ([_N, _R, _E], (_E, _R)),
    67: ([_B, _E, _E], (_E, _B)),
    68: ([_Y, _N, _R], (_R, _Y)),
    69: ([_B, _N, _R], (_R, _B)),
    70: ([_R, _G, _G], (_G, _R)),
    71: ([_Y, _Y, _G], (_G, _Y)),
    72: ([_E, _Y, _Y], (_Y, _E)),
}


def card_kind(card_id):
    if card_id in _WHISPERS:
        return "whisper"
    if 43 <= card_id <= 52:
        return "pulse"
    return "animal"


def card(card_id):
    if card_id in _WHISPERS:
        shape, pattern, target = _WHISPERS[card_id]
        return {"id": card_id, "name": f"Whisper {card_id - 52}",
                "kind": "whisper", "points": [], "cubes": 2,
                "shape": shape,
                "pattern": [list(spec) for spec in pattern],
                "target": target,
                "color": pattern[target][0]}
    name, points, shape, pattern, target = _ANIMALS[card_id]
    return {"id": card_id, "name": name, "kind": card_kind(card_id),
            "points": list(points), "cubes": len(points),
            "shape": shape,
            "pattern": [list(spec) for spec in pattern],
            "target": target, "color": pattern[target][0]}


def sanctuary(sanc_id):
    stack, colors = SANCTUARIES[sanc_id]
    return {"id": sanc_id, "stack": list(stack),
            "colors": list(colors),
            "name": "Sanctuary " + "/".join(
                COLOR_NAME[c] for c in colors)}


def _pattern_text(card_id):
    data = card(card_id)
    parts = []
    for i, (colour, height) in enumerate(data["pattern"]):
        label = COLOR_EMOJI[colour] + (f"×{height}" if height > 1
                                       else "")
        if i == data["target"]:
            label += "🧊"
        parts.append(label)
    return " ".join(parts)


# --------------------------------------------------------------- game
def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "board": {},
            "cubes": {}, "whisper_cubes": {}, "cards": [],
            "done_cards": [], "sanctuaries": [],
            "cubes_placed": 0, "sanc_cubes": 0}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "lobby",
            "side": "A", "pulse": False, "crescendo": False,
            "players": [new_player(creator_id, creator_name)],
            "central": [], "bag": [], "display": [], "deck": [],
            "sanc_display": [], "sanc_deck": [],
            "starter": 0, "current": 0,
            "turn": _fresh_turn(), "final_round": False,
            "solo": False, "winners": [], "winner": None,
            "events": []}


def _fresh_turn():
    return {"taken_space": None, "hand": [], "took_card": False,
            "took_sanc": False, "discarded_card": False}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def set_option(g, name, value):
    if g["phase"] != "lobby":
        return "options can only change in the lobby"
    if name == "side":
        if value not in BOARDS:
            return "unknown board side"
        g["side"] = value
        if value in ("C", "D"):
            g["crescendo"] = True
    elif name in ("pulse", "crescendo"):
        g[name] = bool(value)
        if name == "crescendo" and not value \
                and g["side"] in ("C", "D"):
            g["side"] = "A"
    else:
        return "unknown option"
    return None


def _draw(g, count):
    drawn, g["bag"] = g["bag"][:count], g["bag"][count:]
    return drawn


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Harmonies needs 1-4 players."
    rng = rng or random
    g["solo"] = n == 1
    bag = [colour for colour, count in TOKEN_COUNTS.items()
           for _ in range(count)]
    rng.shuffle(bag)
    g["bag"] = bag
    spaces = 3 if g["solo"] else 5
    g["central"] = [_draw(g, 3) for _ in range(spaces)]
    deck = list(range(1, 33))
    if g.get("pulse"):
        deck += list(range(43, 53))
    if g.get("crescendo"):
        deck += list(range(53, 63))
    rng.shuffle(deck)
    shown = 3 if g["solo"] else 5
    g["display"], g["deck"] = deck[:shown], deck[shown:]
    if g.get("crescendo"):
        sanc = list(SANCTUARIES)
        rng.shuffle(sanc)
        g["sanc_display"], g["sanc_deck"] = sanc[:3], sanc[3:]
    else:
        g["sanc_display"], g["sanc_deck"] = [], []
    for p in g["players"]:
        keep = {k: p[k] for k in ("user_id", "name")}
        if p.get("npc"):
            keep["npc"] = True
        p.clear()
        p.update(new_player(keep["user_id"], keep["name"]))
        p.update(keep)
    g["starter"] = rng.randrange(n)
    g["current"] = g["starter"]
    g["turn"] = _fresh_turn()
    g["final_round"] = False
    g["phase"] = "play"
    g["step"] = "play"
    g["winners"] = []
    g["winner"] = None
    extras = (" + Pulse" if g.get("pulse") else "") \
        + (" + Crescendo" if g.get("crescendo") else "")
    _event(g, f"🦁 Harmonies started (side {g['side']}{extras}) — "
              f"{g['players'][g['starter']]['name']} begins. "
              "Take 3 tokens and build your landscape!")
    return None


def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ------------------------------------------------------------ placing
def _stack(p, cell):
    return p["board"].get(_key(cell), [])


def _sanc_cells(p):
    """{cell key: sanctuary entry} for claimed/completed tiles."""
    return {entry["cell"]: entry for entry in p["sanctuaries"]
            if entry.get("cell")}


def _normal_stack(stack):
    """Is this stack a legal ordinary landscape stack?"""
    if not stack:
        return True
    if all(c == "gray" for c in stack):
        return len(stack) <= 3
    if all(c == "brown" for c in stack):
        return len(stack) <= 2
    if stack[-1] == "green":
        return len(stack) <= 3 and all(c == "brown"
                                       for c in stack[:-1])
    if stack[-1] == "red":
        return len(stack) == 1 or (
            len(stack) == 2 and stack[0] in ("brown", "gray", "red"))
    return len(stack) == 1  # blue / yellow never stack


def legal_cells(g, p, colour):
    """Cells where one token of this colour may be placed."""
    side = g["side"]
    sanc = _sanc_cells(p)
    out = []
    for cell in BOARDS[side]:
        key = _key(cell)
        if key in p["cubes"] or key in p["whisper_cubes"]:
            continue
        stack = _stack(p, cell)
        if _normal_stack(stack + [colour]) \
                and key not in sanc:
            out.append(cell)
            continue
        # Sanctuary stack: the new stack must be a prefix of an
        # owned unfinished tile's stack, on its claimed cell (or
        # claiming this cell with a non-ordinary stack).
        for entry in p["sanctuaries"]:
            if entry["complete"]:
                continue
            want = SANCTUARIES[entry["id"]][0]
            if want[:len(stack) + 1] != stack + [colour]:
                continue
            if entry.get("cell") in (None, key) \
                    and (entry.get("cell") == key
                         or not _normal_stack(stack + [colour])):
                out.append(cell)
                break
    return out


def _place_token(g, p, colour, cell):
    key = _key(cell)
    stack = p["board"].setdefault(key, [])
    stack.append(colour)
    # Claim / complete Sanctuaries.
    for entry in p["sanctuaries"]:
        if entry["complete"]:
            continue
        want = SANCTUARIES[entry["id"]][0]
        if entry.get("cell") is None \
                and want[:len(stack)] == stack \
                and not _normal_stack(stack):
            entry["cell"] = key
        if entry.get("cell") in (None, key) and stack == want \
                and key not in {e["cell"] for e in p["sanctuaries"]
                                if e is not entry and e.get("cell")}:
            entry["cell"] = key
            entry["complete"] = True
            _event(g, f"🏛️ {p['name']} completed a "
                      f"{sanctuary(entry['id'])['name']}!")


# ------------------------------------------------------------ habitats
def _transforms(shape, mirror):
    base = SHAPES[shape]
    variants = [base]
    if mirror:
        variants.append([(r, q) for q, r in base])
    out = []
    for variant in variants:
        cells = variant
        for _ in range(6):
            if cells not in out:
                out.append(cells)
            cells = [(-r, q + r) for q, r in cells]
    return out


def _spec_matches(stack, spec):
    colour, height = spec
    return len(stack) == height and stack[-1] == colour


_PLACEMENTS = {}


def _placements(side, shape, mirror):
    """All in-board placements of a shape, as tuples of cell keys."""
    cache_key = (side, shape, mirror)
    if cache_key not in _PLACEMENTS:
        cells = set(BOARDS[side])
        out = []
        for offsets in _transforms(shape, mirror):
            for anchor in BOARDS[side]:
                placed = [(anchor[0] + dq, anchor[1] + dr)
                          for dq, dr in offsets]
                if all(cell in cells for cell in placed):
                    out.append(tuple(_key(cell) for cell in placed))
        _PLACEMENTS[cache_key] = out
    return _PLACEMENTS[cache_key]


def habitat_targets(g, p, card_id):
    """Cells where this card's cube may be placed right now."""
    data = card(card_id)
    sanc = _sanc_cells(p)
    board = p["board"]
    taken = p["whisper_cubes"] if data["kind"] == "whisper" \
        else p["cubes"]
    pattern = data["pattern"]
    out = []
    for keys in _placements(g["side"], data["shape"],
                            data["kind"] == "pulse"):
        if all(key not in sanc
               and _spec_matches(board.get(key, []), spec)
               for key, spec in zip(keys, pattern)):
            target = keys[data["target"]]
            if target not in taken and _parse(target) not in out:
                out.append(_parse(target))
    return out


def _habitat_progress(g, p, card_id):
    """Best partial habitat match, as a fraction (NPC heuristic)."""
    data = card(card_id)
    board = p["board"]
    pattern = data["pattern"]
    best = 0
    for keys in _placements(g["side"], data["shape"],
                            data["kind"] == "pulse"):
        matched = 0
        for key, spec in zip(keys, pattern):
            stack = board.get(key)
            if stack and len(stack) == spec[1] \
                    and stack[-1] == spec[0]:
                matched += 1
        if matched > best:
            best = matched
            if best == len(pattern):
                break
    return best / len(pattern)


# -------------------------------------------------------------- scoring
def _is_water(stack):
    return stack == ["blue"]


def _ordinary(g, p, cell):
    if g["side"] != "D" or cell not in DRY_D:
        return True
    return any(_is_water(_stack(p, nb))
               for nb in neighbours(cell, "D"))


def _groups(cells, board):
    cells = set(cells)
    groups = []
    while cells:
        seed = cells.pop()
        group, stack = [seed], [seed]
        while stack:
            cell = stack.pop()
            for nb in _adjacent(cell, board):
                if nb in cells:
                    cells.remove(nb)
                    group.append(nb)
                    stack.append(nb)
        groups.append(group)
    return groups


def _river_points(length):
    table = [0, 0, 2, 5, 8, 11, 15]
    if length < len(table):
        return table[length]
    return 15 + 4 * (length - 6)


def score_breakdown(g, p):
    side = g["side"]
    board = _scoring_cells(g, p)
    sanc = _sanc_cells(p)
    trees = mountains = fields = buildings = water = 0
    yellow_cells, blue_cells = [], []
    mountain_cells = set()
    for cell in board:
        key = _key(cell)
        stack = _stack(p, cell)
        if not stack or key in sanc:
            continue
        top = stack[-1]
        if top == "green" and _normal_stack(stack):
            if side == "D":
                trees += (0, 2, 4, 9)[len(stack)] \
                    if _ordinary(g, p, cell) else 0
            else:
                trees += (0, 1, 3, 7)[len(stack)]
        elif all(c == "gray" for c in stack):
            mountain_cells.add(cell)
        elif top == "yellow" and len(stack) == 1:
            yellow_cells.append(cell)
        elif top == "red" and len(stack) == 2:
            colours = {_stack(p, nb)[-1]
                       for nb in _adjacent(cell, board)
                       if _stack(p, nb)}
            if side == "C":
                buildings += 8 if len(colours) >= 4 else 0
            else:
                buildings += 5 if len(colours) >= 3 else 0
        if _is_water(stack):
            blue_cells.append(cell)
    for cell in mountain_cells:
        if any(nb in mountain_cells
               for nb in _adjacent(cell, board)):
            mountains += (0, 1, 3, 7)[len(_stack(p, cell))]
    for group in _groups(yellow_cells, board):
        if len(group) < 2:
            continue
        if side == "D":
            fields += 6 if any(_ordinary(g, p, cell)
                               for cell in group) else 0
        else:
            fields += 5
    if side == "B":
        land = [cell for cell in BOARDS[side]
                if not _is_water(_stack(p, cell))
                or _key(cell) in sanc]
        water = 5 * max(1, len(_groups(land, board)))
    else:
        best = 0
        blue = set(blue_cells)
        for start in blue:
            dist = {start: 0}
            queue = deque([start])
            while queue:
                cell = queue.popleft()
                for nb in _adjacent(cell, board):
                    if nb in blue and nb not in dist:
                        dist[nb] = dist[cell] + 1
                        queue.append(nb)
            best = max(best, max(dist.values()) + 1 if dist else 0)
        water = _river_points(best)
    animals = 0
    for entry in p["cards"] + p["done_cards"]:
        data = card(entry["id"])
        if data["kind"] == "whisper":
            continue
        placed = data["cubes"] - entry["cubes_left"]
        if placed:
            animals += data["points"][placed - 1]
    whispers = sum(5 if key in p["cubes"] else 2
                   for key in p["whisper_cubes"])
    sanctuaries = 0
    for entry in p["sanctuaries"]:
        if not entry["complete"] or not entry.get("cell"):
            continue
        colours = SANCTUARIES[entry["id"]][1]
        cell = _parse(entry["cell"])
        sanctuaries += 3 * sum(
            1 for nb in _adjacent(cell, board)
            if _stack(p, nb) and _stack(p, nb)[-1] in colours)
    parts = {"trees": trees, "mountains": mountains,
             "fields": fields, "buildings": buildings,
             "water": water, "animals": animals,
             "whispers": whispers, "sanctuaries": sanctuaries}
    parts["total"] = sum(parts.values())
    return parts


def score(g, idx):
    return score_breakdown(g, g["players"][idx])["total"]


def scores(g):
    return [score(g, i) for i in range(len(g["players"]))]


def solo_suns(g):
    total = score(g, 0)
    suns = sum(1 for threshold in (40, 70, 90, 110, 130, 140, 150,
                                   160) if total >= threshold)
    return suns + (1 if g["side"] == "A" else 0) + 2  # no Spirit


def _active_count(p):
    return len(p["cards"]) + sum(
        1 for entry in p["sanctuaries"] if not entry["complete"])


def _empty_spaces(g, p):
    return sum(1 for cell in _scoring_cells(g, p)
               if not _stack(p, cell))


# -------------------------------------------------------------- options
def pending_options(g):
    if g["phase"] == "lobby":
        sides = "A→B→C→D" if g.get("crescendo") else "A→B"
        return [
            {"id": "toggle_side", "enabled": True,
             "label": f"🗺️ Board side: {g['side']} ({sides})"},
            {"id": "toggle_pulse", "enabled": True,
             "label": "💗 Pulse expansion: "
                      + ("on" if g.get("pulse") else "off")},
            {"id": "toggle_crescendo", "enabled": True,
             "label": "🎼 Crescendo expansion: "
                      + ("on" if g.get("crescendo") else "off")},
        ]
    idx = actor_index(g)
    if idx is None:
        return []
    p = g["players"][idx]
    turn = g["turn"]
    opts = []
    if turn["taken_space"] is None:
        for i, space in enumerate(g["central"]):
            if space:
                opts.append({
                    "id": f"take{i}", "enabled": True,
                    "label": "🎴 Take " + "".join(
                        COLOR_EMOJI[c] for c in space)})
    else:
        for colour in sorted(set(turn["hand"])):
            cells = legal_cells(g, p, colour)
            for cell in cells:
                opts.append({
                    "id": f"place_{colour}_{cell[0]}_{cell[1]}",
                    "enabled": True,
                    "label": f"{COLOR_EMOJI[colour]} Place "
                             f"{COLOR_NAME[colour]} at "
                             f"{cell[0]},{cell[1]}"})
            if not cells:
                opts.append({
                    "id": f"discard_{colour}", "enabled": True,
                    "label": f"🗑️ Discard {COLOR_EMOJI[colour]} "
                             "(nowhere to place it)"})
    if not turn["took_card"] and _active_count(p) < 4:
        for card_id in g["display"]:
            data = card(card_id)
            opts.append({
                "id": f"card{card_id}", "enabled": True,
                "label": f"{'🤫' if data['kind'] == 'whisper' else '🦁'} "
                         f"Take {data['name']} "
                         f"({_pattern_text(card_id)})"})
    if g.get("crescendo") and not turn["took_sanc"] \
            and _active_count(p) < 4:
        for sanc_id in g["sanc_display"]:
            data = sanctuary(sanc_id)
            opts.append({
                "id": f"sanc{sanc_id}", "enabled": True,
                "label": "🏛️ Take " + data["name"] + " ("
                         + "".join(COLOR_EMOJI[c]
                                   for c in data["stack"]) + ")"})
    for entry in p["cards"]:
        card_id = entry["id"]
        if entry["cubes_left"] <= 0:
            continue
        data = card(card_id)
        for cell in habitat_targets(g, p, card_id):
            opts.append({
                "id": f"cube{card_id}_{cell[0]}_{cell[1]}",
                "enabled": True,
                "label": f"🧊 Place {data['name']} cube at "
                         f"{cell[0]},{cell[1]}"})
        # Final Animal cube onto a completed Sanctuary whose
        # colours include the card's cube colour.
        if data["kind"] != "whisper" and entry["cubes_left"] == 1:
            for sanc_entry in p["sanctuaries"]:
                if sanc_entry["complete"] and data["color"] in \
                        SANCTUARIES[sanc_entry["id"]][1]:
                    opts.append({
                        "id": f"sanc_cube{card_id}_{sanc_entry['id']}",
                        "enabled": True,
                        "label": f"🏛️ Final {data['name']} cube "
                                 "onto its Sanctuary"})
    if g.get("solo") and not turn["took_card"] \
            and not turn["discarded_card"]:
        for card_id in g["display"]:
            opts.append({
                "id": f"swap{card_id}", "enabled": True,
                "label": f"🔄 Discard {card(card_id)['name']} "
                         "from the display (solo)"})
    if turn["taken_space"] is not None and not turn["hand"]:
        opts.append({"id": "endturn", "enabled": True,
                     "label": "✅ End turn"})
    return opts


def _finish_card_if_done(p, entry):
    if entry["cubes_left"] == 0 and entry in p["cards"]:
        p["cards"].remove(entry)
        p["done_cards"].append(entry)


def _end_turn(g, rng):
    idx = g["current"]
    p = g["players"][idx]
    turn = g["turn"]
    trigger = None
    if g.get("solo"):
        # Leftover Central tokens leave the game, then refill all.
        g["central"] = [_draw(g, 3) for _ in g["central"]]
        if any(len(space) < 3 for space in g["central"]):
            trigger = "the pouch is empty"
    else:
        space = turn["taken_space"]
        if space is not None and not g["central"][space]:
            if g["bag"]:
                g["central"][space] = _draw(g, 3)
            else:
                trigger = "the pouch is empty"
    shown = 3 if g.get("solo") else 5
    while len(g["display"]) < shown and g["deck"]:
        g["display"].append(g["deck"].pop(0))
    while len(g["sanc_display"]) < 3 and g["sanc_deck"]:
        g["sanc_display"].append(g["sanc_deck"].pop(0))
    if _empty_spaces(g, p) <= 2:
        trigger = trigger or f"{p['name']}'s board is almost full"
    if trigger and not g["final_round"]:
        g["final_round"] = True
        _event(g, f"🏁 Final round — {trigger}. "
                  "Finish the round so turns are equal.")
    nxt = (idx + 1) % len(g["players"])
    g["turn"] = _fresh_turn()
    if g["final_round"] and nxt == g["starter"]:
        g["phase"] = "game_end"
        g["step"] = "game_end"
        totals = scores(g)
        best = max(totals)
        tied = [i for i, total in enumerate(totals)
                if total == best]
        most_cubes = max(g["players"][i]["cubes_placed"]
                         for i in tied)
        winners = [i for i in tied
                   if g["players"][i]["cubes_placed"] == most_cubes]
        g["winners"] = [g["players"][i]["name"] for i in winners]
        g["winner"] = winners[0] if len(winners) == 1 else None
        line = ", ".join(f"{pl['name']} {totals[i]}"
                         for i, pl in enumerate(g["players"]))
        if g.get("solo"):
            line += f" — {solo_suns(g)} ☀️"
        _event(g, f"🏆 Game end — {line}. "
                  + (" & ".join(g["winners"]) + " win"
                     if len(winners) > 1 else
                     g["winners"][0] + " wins") + "!")
    else:
        g["current"] = nxt


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    action_id = str(action_id)
    if g["phase"] == "lobby":
        if action_id == "toggle_side":
            order = ["A", "B", "C", "D"] if g.get("crescendo") \
                else ["A", "B"]
            nxt = order[(order.index(g["side"]) + 1) % len(order)] \
                if g["side"] in order else "A"
            return set_option(g, "side", nxt)
        if action_id == "toggle_pulse":
            return set_option(g, "pulse", not g.get("pulse"))
        if action_id == "toggle_crescendo":
            return set_option(g, "crescendo",
                              not g.get("crescendo"))
        return "game is in the lobby"
    if g["phase"] != "play":
        return "game is not in play"
    if player_index != g["current"]:
        return "not your turn"
    p = g["players"][player_index]
    turn = g["turn"]
    if action_id.startswith("take"):
        if turn["taken_space"] is not None:
            return "you already took tokens this turn"
        try:
            space = int(action_id[4:])
        except ValueError:
            return "unknown Central space"
        if space not in range(len(g["central"])) \
                or not g["central"][space]:
            return "that Central space is empty"
        turn["taken_space"] = space
        turn["hand"] = list(g["central"][space])
        g["central"][space] = []
        _event(g, f"🎴 {p['name']} took "
                  + "".join(COLOR_EMOJI[c] for c in turn["hand"])
                  + ".")
        return None
    if action_id.startswith("place_"):
        parts = action_id.split("_")
        if len(parts) != 4:
            return "unknown placement"
        colour = parts[1]
        try:
            cell = int(parts[2]), int(parts[3])
        except ValueError:
            return "unknown cell"
        if colour not in turn["hand"]:
            return "you do not hold that token"
        if cell not in legal_cells(g, p, colour):
            return "that token cannot go there"
        turn["hand"].remove(colour)
        _place_token(g, p, colour, cell)
        _event(g, f"{COLOR_EMOJI[colour]} {p['name']} placed "
                  f"{COLOR_NAME[colour]}.")
        return None
    if action_id.startswith("discard_"):
        colour = action_id[len("discard_"):]
        if colour not in turn["hand"]:
            return "you do not hold that token"
        if legal_cells(g, p, colour):
            return "that token still has a legal space"
        turn["hand"].remove(colour)
        _event(g, f"🗑️ {p['name']} discarded "
                  f"{COLOR_EMOJI[colour]} (nowhere to place it).")
        return None
    if action_id.startswith("card"):
        try:
            card_id = int(action_id[4:])
        except ValueError:
            return "unknown card"
        if turn["took_card"]:
            return "you already took a card this turn"
        if card_id not in g["display"]:
            return "that card is not face up"
        if _active_count(p) >= 4:
            return "you already have 4 cards/tiles"
        g["display"].remove(card_id)
        data = card(card_id)
        p["cards"].append({"id": card_id,
                           "cubes_left": data["cubes"]})
        turn["took_card"] = True
        _event(g, f"{'🤫' if data['kind'] == 'whisper' else '🦁'} "
                  f"{p['name']} took {data['name']}.")
        return None
    if action_id.startswith("sanc_cube"):
        try:
            card_id, sanc_id = (int(part) for part in
                                action_id[len("sanc_cube"):].split("_"))
        except ValueError:
            return "unknown Sanctuary cube"
        entry = next((e for e in p["cards"] if e["id"] == card_id),
                     None)
        sanc_entry = next((e for e in p["sanctuaries"]
                           if e["id"] == sanc_id and e["complete"]),
                          None)
        if entry is None or entry["cubes_left"] != 1 \
                or sanc_entry is None \
                or card(card_id)["color"] not in \
                SANCTUARIES[sanc_id][1]:
            return "that final cube cannot go on that Sanctuary"
        entry["cubes_left"] = 0
        p["cubes_placed"] += 1
        p["sanc_cubes"] += 1
        _finish_card_if_done(p, entry)
        _event(g, f"🏛️ {p['name']} settled the last "
                  f"{card(card_id)['name']} cube on a Sanctuary.")
        return None
    if action_id.startswith("sanc"):
        try:
            sanc_id = int(action_id[4:])
        except ValueError:
            return "unknown Sanctuary"
        if turn["took_sanc"]:
            return "you already took a Sanctuary this turn"
        if sanc_id not in g["sanc_display"]:
            return "that Sanctuary is not available"
        if _active_count(p) >= 4:
            return "you already have 4 cards/tiles"
        g["sanc_display"].remove(sanc_id)
        p["sanctuaries"].append({"id": sanc_id, "cell": None,
                                 "complete": False})
        turn["took_sanc"] = True
        _event(g, f"🏛️ {p['name']} took a "
                  f"{sanctuary(sanc_id)['name']}.")
        return None
    if action_id.startswith("cube"):
        try:
            head, q, r = action_id[4:].split("_")
            card_id, cell = int(head), (int(q), int(r))
        except ValueError:
            return "unknown cube placement"
        entry = next((e for e in p["cards"] if e["id"] == card_id),
                     None)
        if entry is None or entry["cubes_left"] <= 0:
            return "that card has no cubes left"
        if cell not in habitat_targets(g, p, card_id):
            return "that habitat is not complete there"
        data = card(card_id)
        if data["kind"] == "whisper":
            p["whisper_cubes"][_key(cell)] = card_id
        else:
            p["cubes"][_key(cell)] = card_id
            p["cubes_placed"] += 1
        entry["cubes_left"] -= 1
        _finish_card_if_done(p, entry)
        _event(g, f"🧊 {p['name']} settled a {data['name']} cube"
                  + (" — card complete!"
                     if entry["cubes_left"] == 0 else "."))
        return None
    if action_id.startswith("swap"):
        try:
            card_id = int(action_id[4:])
        except ValueError:
            return "unknown card"
        if not g.get("solo") or turn["took_card"] \
                or turn["discarded_card"] \
                or card_id not in g["display"]:
            return "you cannot discard that card"
        g["display"].remove(card_id)
        turn["discarded_card"] = True
        _event(g, f"🔄 {p['name']} discarded "
                  f"{card(card_id)['name']} from the display.")
        return None
    if action_id == "endturn":
        if turn["taken_space"] is None:
            return "take 3 tokens first"
        if turn["hand"]:
            return "place all your tokens first"
        _end_turn(g, rng)
        return None
    return "unknown action"


# -------------------------------------------------------------- render
def _options_text(g):
    return (f"side {g['side']}"
            + (" · 💗 Pulse" if g.get("pulse") else "")
            + (" · 🎼 Crescendo" if g.get("crescendo") else ""))


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🦁 <b>Harmonies lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS}) — "
                f"{_options_text(g)}\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Harmonies, choose the board side and "
                "expansions, add NPCs if you like, then ▶️ Start "
                "game — or open the Mini App below.")
    lines = [f"🦁 <b>Harmonies</b> — {_options_text(g)} · "
             f"pouch {len(g['bag'])}"]
    central = " | ".join(
        "".join(COLOR_EMOJI[c] for c in space) or "—"
        for space in g["central"])
    lines.append(f"Central: {central}")
    if g["display"]:
        lines.append("Cards: " + " · ".join(
            f"{card(cid)['name']} {_pattern_text(cid)}"
            for cid in g["display"]))
    if g["sanc_display"]:
        lines.append("Sanctuaries: " + " · ".join(
            sanctuary(sid)["name"] for sid in g["sanc_display"]))
    totals = scores(g)
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        cards = "; ".join(
            f"{card(e['id'])['name']} "
            f"({card(e['id'])['cubes'] - e['cubes_left']}/"
            f"{card(e['id'])['cubes']}🧊)"
            for e in p["cards"]) or "—"
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐ {totals[i]} · "
            f"🧊 {p['cubes_placed']} · "
            f"empty {_empty_spaces(g, p)}\n   {cards}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"])
                     + (f" · {solo_suns(g)} ☀️"
                        if g.get("solo") else ""))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: everything is public except pouch/deck order."""
    side = g["side"]
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")),
            "board": {k: list(v) for k, v in p["board"].items()},
            "cubes": dict(p["cubes"]),
            "whisper_cubes": dict(p["whisper_cubes"]),
            "cards": [dict(e) for e in p["cards"]],
            "done_cards": [dict(e) for e in p["done_cards"]],
            "sanctuaries": [dict(e) for e in p["sanctuaries"]],
            "cubes_placed": p["cubes_placed"],
            "empty": _empty_spaces(g, p),
            "score": score(g, i),
            "breakdown": score_breakdown(g, p),
        })
        if side == "C" and g["phase"] == "game_end":
            # Only project the legacy hex onto the artwork in the view copy.
            _move_side_c_hex(players[-1])
    visible = set(g["display"])
    for p in g["players"]:
        visible.update(e["id"] for e in p["cards"] + p["done_cards"])
    actor = actor_index(g)
    return {
        "phase": g["phase"], "step": g["step"], "side": side,
        "pulse": bool(g.get("pulse")),
        "crescendo": bool(g.get("crescendo")),
        "solo": bool(g.get("solo")),
        "cells": [{"q": q, "r": r, "dry": (q, r) in DRY_D
                   if side == "D" else False}
                  for q, r in BOARDS[side]],
        "current": g["current"], "actor": actor,
        "starter": g["starter"], "final_round": g["final_round"],
        "central": [list(space) for space in g["central"]],
        "bag_count": len(g["bag"]),
        "display": list(g["display"]), "deck_count": len(g["deck"]),
        "sanc_display": list(g["sanc_display"]),
        "sanc_deck_count": len(g["sanc_deck"]),
        "turn": {"taken_space": g["turn"]["taken_space"],
                 "hand": list(g["turn"]["hand"]),
                 "took_card": g["turn"]["took_card"],
                 "took_sanc": g["turn"]["took_sanc"]},
        "players": players,
        "cards": {str(cid): card(cid) for cid in visible},
        "sanctuary_data": {str(sid): sanctuary(sid)
                           for sid in set(g["sanc_display"])
                           | {e["id"] for p in g["players"]
                              for e in p["sanctuaries"]}},
        # Options for the actor; also when an NPC is to act, so a
        # human may play its seat (replay frames lock input in JS).
        "pending_options": pending_options(g)
        if viewer_index == actor or g["phase"] == "lobby"
        or (actor is not None and g["players"][actor].get("npc"))
        else [],
        "winners": g["winners"], "winner": g["winner"],
        "suns": solo_suns(g) if g.get("solo")
        and g["phase"] == "game_end" else None,
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC
def _evaluate(g, idx):
    p = g["players"][idx]
    value = score(g, idx) * 1.0
    for entry in p["cards"]:
        data = card(entry["id"])
        progress = _habitat_progress(g, p, entry["id"])
        if data["kind"] == "whisper":
            value += progress * 3.0
        else:
            placed = data["cubes"] - entry["cubes_left"]
            nxt = data["points"][placed] \
                if placed < len(data["points"]) else 0
            current = data["points"][placed - 1] if placed else 0
            value += progress ** 2 * max(0, nxt - current) * 0.55
    for entry in p["sanctuaries"]:
        if entry["complete"]:
            continue
        want = SANCTUARIES[entry["id"]][0]
        best = 0
        for stack in p["board"].values():
            matched = 0
            while matched < min(len(stack), len(want)) \
                    and stack[matched] == want[matched]:
                matched += 1
            best = max(best, matched)
        value += best * 1.2
    # Prefer keeping empty spaces and diverse top colours.
    value += _empty_spaces(g, p) * 0.04
    tops = {stack[-1] for stack in p["board"].values() if stack}
    value += len(tops) * 0.15
    return value


def _npc_choose(g, rng):
    idx = actor_index(g)
    p = g["players"][idx]
    turn = g["turn"]
    opts = [o["id"] for o in pending_options(g) if o["enabled"]]
    # Settle cubes first - always good, and frees card slots.
    cubes = [o for o in opts if o.startswith("cube")
             or o.startswith("sanc_cube")]
    if cubes:
        return cubes[0]
    if turn["taken_space"] is None:
        # Take a card / Sanctuary before tokens if it looks strong
        # and there is room; otherwise draft the best token set.
        card_opts = [o for o in opts if o.startswith("card")]
        if card_opts and _active_count(p) < 3:
            best_card, best_gain = None, 2.2
            for opt in card_opts:
                card_id = int(opt[4:])
                data = card(card_id)
                progress = _habitat_progress(g, p, card_id)
                top = data["points"][-1] if data["points"] else 6
                gain = progress ** 2 * top / max(1, data["cubes"]) \
                    + top * 0.08
                if gain > best_gain:
                    best_card, best_gain = opt, gain
            if best_card:
                return best_card
        sanc_opts = [o for o in opts if o.startswith("sanc")
                     and not o.startswith("sanc_cube")]
        if sanc_opts and _active_count(p) < 3 \
                and rng.random() < 0.35:
            return rng.choice(sanc_opts)
        best_space, best_value = None, None
        for opt in [o for o in opts if o.startswith("take")]:
            trial = copy.deepcopy(g)
            apply_action(trial, idx, opt, rng=rng)
            # Greedily place the drafted tokens in the trial.
            for _ in range(3):
                placements = [o for o in
                              (x["id"] for x in
                               pending_options(trial))
                              if o.startswith("place_")
                              or o.startswith("discard_")]
                if not placements:
                    break
                scored = []
                for placement in placements:
                    inner = copy.deepcopy(trial)
                    if apply_action(inner, idx, placement,
                                    rng=rng) is None:
                        scored.append((_evaluate(inner, idx),
                                       placement))
                if not scored:
                    break
                apply_action(trial, idx, max(scored)[1], rng=rng)
            value = _evaluate(trial, idx)
            if best_value is None or value > best_value:
                best_space, best_value = opt, value
        if best_space:
            return best_space
    if turn["hand"]:
        placements = [o for o in opts if o.startswith("place_")
                      or o.startswith("discard_")]
        scored = []
        for placement in placements:
            trial = copy.deepcopy(g)
            if apply_action(trial, idx, placement, rng=rng) is None:
                # Cube placements unlocked by this token count too.
                bonus = 2.0 * sum(
                    1 for o in pending_options(trial)
                    if o["id"].startswith("cube"))
                scored.append((_evaluate(trial, idx) + bonus,
                               placement))
        if scored:
            best = max(value for value, _ in scored)
            return rng.choice([o for value, o in scored
                               if value >= best - 0.2])
    # Optional card / Sanctuary after placing, then end the turn.
    if not turn["took_card"] and _active_count(p) < 4:
        card_opts = [o for o in opts if o.startswith("card")]
        if card_opts and rng.random() < 0.75:
            def appeal(opt):
                data = card(int(opt[4:]))
                top = data["points"][-1] if data["points"] else 6
                return _habitat_progress(g, p, data["id"]) ** 2 \
                    * top + top * 0.1
            return max(card_opts, key=appeal)
    if "endturn" in opts:
        return "endturn"
    return opts[0] if opts else None


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act.

    Replay ticks: on_step is called once before the first NPC
    decision, then after each distinct decision (draft, token
    placement, card/Sanctuary take, cube, end of turn)."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 2000:
            break
        action = _npc_choose(g, rng)
        if action is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)
        if apply_action(g, idx, action, rng=rng):
            break
        if on_step is not None:
            on_step(g)
    if events is not None:
        events.extend(g["events"][-6:])
    return g


RULES = (
    "🦁 <b>Harmonies</b> (1-4 players) — draft landscape tokens, "
    "stack trees, mountains and buildings, and settle animals "
    "into the habitats on their cards.\n"
    "• Lobby: choose the board side (A river / B islands; with "
    "Crescendo also C no centre / D dry spaces) and whether to "
    "add the 💗 Pulse animal cards and the 🎼 Crescendo "
    "Sanctuaries + Whispers.\n"
    "• Your turn, in any order: <b>must</b> take all 3 tokens "
    "from one Central space and place them on your board; may "
    "take 1 face-up Animal (or Whisper) card — at most 4 "
    "unfinished cards/tiles; may take 1 Sanctuary tile "
    "(Crescendo); may place Animal cubes whenever a card's "
    "habitat pattern matches your board exactly (any rotation; "
    "Pulse patterns may also mirror).\n"
    "• Stacking: mountains are 1-3 ⚪, trees are 🟢 on 0-2 🟤, "
    "buildings are 🔴 on one 🟤/⚪/🔴, 🔵 and 🟡 never stack. "
    "Nothing goes on a space with a cube.\n"
    "• End: the pouch runs out at refill, or a board has at "
    "most 2 empty spaces at the end of a turn — finish the "
    "round. Trees/mountains score 1/3/7 by height (mountains "
    "only next to another mountain), fields 5 per group of 2+ "
    "🟡, buildings 5 with 3+ colours around them, water is "
    "your best river (side A/C/D) or 5 per island (side B). "
    "Each Animal card scores its highest uncovered number; "
    "Whisper cubes score 2, or 5 sharing a space with an "
    "Animal cube; completed Sanctuaries score 3 per matching "
    "neighbour. Ties go to whoever placed more Animal cubes.\n"
    "Commands: /harmonies /harmonies_join /harmonies_join_npc "
    "/harmonies_side /harmonies_pulse /harmonies_crescendo "
    "/harmonies_start /harmonies_act &lt;action&gt; "
    "/harmonies_cancel /harmonies_rules /harmonies_rematch — "
    "or tap the board in the Mini App."
)
