"""Shallow Sea (Bad Comet, 2025) engine for boardgamebot.

Pure module: state is plain serialisable dicts, every move is
validated server-side.  Rules follow the official English rulebook
(saved at assets/shallowsea/rulebook.pdf, FB-0351): draft a starting
Sealife Tile in reverse turn order, then 17 turns of taking a paired
Tile + Fish from the pools, placing both in your 22-space Ocean
(neighbouring existing Tiles; Fish on a surrounding bubble),
completing Coral/Sealife Tiles for Seashells, and scoring Ecosystem
Cards + Tiles + differing Sealife + Incomplete Fish (Normal mode) or
Tiles only (Family mode).  Lobby options: Game mode Normal/Family and
Random/First Game setup.  Solo (1 player) uses the Lionfish Card:
Seashell costs may be paid by drawing Fish onto it (-2 VP each past
the first two).

Board geometry: spaces sit on a staggered lattice (x, y), y = row
0-4 with 4/5/4/5/4 spaces, x = 0-8 (9 columns), x + y odd.  Diagonal
neighbours (+-1, +-1) share an edge ("adjacent"); (+-2, 0) and
(0, +-2) share a corner; both count as "neighbouring".  Bubbles are
the lattice points (bx, by) with bx + by even that touch a space;
each space has bubbles N/E/S/W, which is where a Coral Tile's corner
Fish must sit.  Inner spaces (10) are rows 1-3 minus the row ends;
the other 12 are outer spaces.  Tiles rotate in 90-degree steps.

Tile data was measured from the BGA client sprites (release
261218-1130, sources/shallowsea/bga/): the 76 Coral Tiles in sprite
order (per colour 5x 5VP/2 Fish, 9x 7VP/3 Fish, 5x 9VP/4 Fish, corner
colours sampled from the sheet), the 22 Sealife types A1-F2 with
their requirement/partial/completed VP read off the tiles, and the
14 Ecosystem Cards from the rulebook appendix.  Designated-space
patterns: A = three diagonal neighbours, C = the two upper diagonal
neighbours, D = a diagonal chain of three (W, NW, two rows up) --
read from the blue hex diagrams on the tiles; B/C3/C4/E are
direction rays, F is anywhere in the Ocean.

Simplifications vs the printed game, all minor: moving an Incomplete
Fish is offered before selecting and after placing (not mid-placement
or mid-completion); the free refresh for 4+ same-colour Coral/Fish
is a button rather than automatic; Achievement Mode is not
implemented.  Partial VP for an Incomplete Sealife Tile counts the
best-matching colour (same) or the distinct colours present
(different), capped at the requirement.
"""
import copy
import random
from collections import Counter

MIN_PLAYERS = 1
MAX_PLAYERS = 4

COLORS = ("red", "yellow", "green", "purple")
COLOR_EMOJI = {"red": "🔴", "yellow": "🟡", "green": "🟢",
               "purple": "🟣"}
# Sprite-sheet colour order for fish meeples (BGA CSS): Red, Yellow,
# Green, Purple, Seashell.
MEEPLE_POS = {"red": 0, "yellow": 1, "green": 2, "purple": 3}

# 76 Coral Tiles in BGA sprite order (10x8 sheet): (colour, VP,
# corner Fish colours N/E/S/W, '.' = no Fish needed there).
_CORAL_RAW = """
yellow 5 YR.. yellow 5 YP.. yellow 5 YG.. yellow 5 Y.P. yellow 5 Y.G.
yellow 7 RY.Y yellow 7 PY.Y yellow 7 GY.Y yellow 7 YR.Y yellow 7 YP.Y
yellow 7 YG.Y yellow 7 YG.R yellow 7 PY.R yellow 7 PG.Y
yellow 9 RRYY yellow 9 YRYR yellow 9 YPYP yellow 9 YGYG yellow 9 YPGR
red 5 RP.. red 5 RG.. red 5 RY.. red 5 R.Y. red 5 R.G.
red 7 YR.R red 7 PR.R red 7 GR.R red 7 RY.R red 7 RP.R
red 7 RG.R red 7 RY.P red 7 GR.P red 7 GY.R
red 9 PPRR red 9 RPRP red 9 RYRY red 9 RGRG red 9 RGYP
purple 5 PR.. purple 5 PG.. purple 5 PY.. purple 5 P.Y. purple 5 P.R.
purple 7 YP.P purple 7 RP.P purple 7 GP.P purple 7 PY.P purple 7 PR.P
purple 7 PG.P purple 7 PR.G purple 7 YP.G purple 7 YR.P
purple 9 GGPP purple 9 PRPR purple 9 PYPY purple 9 PGPG purple 9 PRYG
green 5 GR.. green 5 GP.. green 5 GY.. green 5 G.P. green 5 G.R.
green 7 YG.G green 7 RG.G green 7 PG.G green 7 GY.G green 7 GR.G
green 7 GP.G green 7 GP.Y green 7 RG.Y green 7 RP.G
green 9 YYGG green 9 GRGR green 9 GYGY green 9 GPGP green 9 GRPY
"""
_TAB_COLOR = {"R": "red", "Y": "yellow", "G": "green", "P": "purple"}
CORALS = []
_toks = _CORAL_RAW.split()
for _i in range(0, len(_toks), 3):
    CORALS.append({"color": _toks[_i], "vp": int(_toks[_i + 1]),
                   "tabs": [None if c == "." else _TAB_COLOR[c]
                            for c in _toks[_i + 2]]})
assert len(CORALS) == 76

# Sealife types in sprite order (6x4 sheet).  kind: what the
# requirement counts ('coral' Completed Coral Tiles, 'fish' Completed
# Fish); same: same colour (True) or all different (False); shape:
# 'A'/'C'/'D' designated spaces, 'B' two up-diagonal rays, 'diag'
# one diagonal line both ways, 'ray' one diagonal ray, 'any' Ocean.
SEALIFE = [
    # code, name, kind, same, count, shape, partial, vp
    ("A1", "Whale Shark", "coral", True, 3, "A", 3, 10),
    ("A2", "Great White Shark", "coral", False, 3, "A", 3, 10),
    ("A3", "Epaulette Shark", "fish", True, 3, "A", 3, 9),
    ("A4", "Hammerhead Shark", "fish", False, 3, "A", 3, 9),
    ("B1", "Dugong", "coral", True, 4, "B", 2, 10),
    ("B2", "Common Bottlenose Dolphin", "fish", True, 4, "B", 2, 9),
    ("B3", "Humpback Whale", "coral", False, 4, "B", 2, 10),
    ("B4", "Migaloo", "fish", False, 4, "B", 2, 9),
    ("C1", "Reef Manta Ray", "coral", True, 2, "C", 2, 6),
    ("C2", "Hawksbill Sea Turtle", "coral", False, 2, "C", 2, 6),
    ("C3", "Yellow-lipped Sea Krait", "coral", True, 2, "diag", 2, 5),
    ("C4", "Spiny Seahorse", "fish", True, 2, "diag", 2, 5),
    ("D1", "Pom-pom Crab", "coral", True, 3, "D", 2, 7),
    ("D2", "Hermit Crab", "coral", False, 3, "D", 2, 7),
    ("D3", "Reef Lobster", "fish", True, 3, "D", 2, 7),
    ("D4", "Mantis Shrimp", "fish", False, 3, "D", 2, 7),
    ("E1", "Greater Blue-ringed Octopus", "coral", True, 3, "ray", 2, 8),
    ("E2", "Cuttlefish", "coral", False, 3, "ray", 2, 8),
    ("E3", "Anna's Magnificent Sea Slug", "fish", True, 3, "ray", 2, 7),
    ("E4", "Box Jellyfish", "fish", False, 3, "ray", 2, 7),
    ("F1", "Nautilus", "coral", True, 4, "any", 1, 6),
    ("F2", "Giant Clam", "coral", False, 4, "any", 1, 6),
]
SEALIFE_BY_CODE = {s[0]: i for i, s in enumerate(SEALIFE)}

ECOSYSTEM = {
    "orange": [
        ("Cryptic Coloration",
         "2 VP per Completed Coral Tile with a Completed Fish of the "
         "same colour on it."),
        ("Coral Duo",
         "3 VP per pair of Completed Coral Tiles of the same colour."),
        ("Symphony of Fins",
         "3 VP per Completed Fish of your most common colour "
         "(max 18 VP)."),
        ("Mismatched",
         "2 VP per Completed Coral Tile with a Completed Fish of a "
         "different colour on it."),
        ("Depths Alike",
         "4 VP per row with 2+ Completed Coral Tiles of the same "
         "colour."),
        ("Colossal Coral Reef",
         "2 VP per Coral Tile in your largest group of adjacent "
         "Completed Coral Tiles."),
        ("Trios",
         "4 VP per colour with 3+ Completed Fish."),
    ],
    "blue": [
        ("Rich Depths",
         "4 VP per row with 2+ Completed Sealife Tiles."),
        ("Bountiful Caves",
         "3 VP per Completed Sealife Tile in the 10 inner spaces."),
        ("Underwater Community",
         "2 VP per Completed Sealife Tile neighbouring another "
         "Completed Sealife Tile."),
        ("Spotlight",
         "2 VP per column with exactly 1 Completed Sealife Tile."),
        ("Sealife Duet",
         "4 VP per pair of adjacent Completed Sealife Tiles (each "
         "Tile in at most one pair)."),
        ("Radiant Caves",
         "2 VP per different type of Completed Tile in the 10 inner "
         "spaces."),
        ("Borders of Diversity",
         "2 VP per different type of Completed Tile in the 12 outer "
         "spaces."),
    ],
}

FIRST_GAME_NORMAL = ["A1", "A4", "B1", "C2", "C4",
                     "D1", "D4", "E1", "E4", "F2"]
FIRST_GAME_FAMILY = ["A1", "A3", "C1", "C3", "C4",
                     "D1", "D3", "E1", "E3", "F1"]
# Setup Guide caps per class (F exactly 1).
CLASS_CAPS = {"A": 2, "B": 2, "C": 3, "D": 2, "E": 3, "F": 1}

# ---------------------------------------------------------------- board
SPACES = []          # index -> (x, y)
SPACE_INDEX = {}
for _y in range(5):
    for _x in range(9):
        if (_x + _y) % 2 == 1:
            SPACE_INDEX[(_x, _y)] = len(SPACES)
            SPACES.append((_x, _y))
assert len(SPACES) == 22
INNER = {i for i, (x, y) in enumerate(SPACES)
         if 1 <= y <= 3 and not (y in (1, 3) and x in (0, 8))}
OUTER = set(range(22)) - INNER
assert len(INNER) == 10 and len(OUTER) == 12

DIRS4 = [(0, -1), (1, 0), (0, 1), (-1, 0)]       # N E S W (bubbles)
ADJACENT = [(1, -1), (1, 1), (-1, 1), (-1, -1)]  # share an edge
NEIGHBOUR = ADJACENT + [(2, 0), (-2, 0), (0, 2), (0, -2)]


def space_bubbles(space):
    """Bubble coords N/E/S/W of a space (lattice points)."""
    x, y = SPACES[space]
    return [(x + dx, y + dy) for dx, dy in DIRS4]


def bubble_spaces(bubble):
    bx, by = bubble
    out = []
    for dx, dy in DIRS4:
        i = SPACE_INDEX.get((bx + dx, by + dy))
        if i is not None:
            out.append(i)
    return out


BUBBLES = sorted({b for s in range(22) for b in space_bubbles(s)})


def _rot_offset(dx, dy, rot):
    for _ in range(rot % 4):
        dx, dy = -dy, dx
    return dx, dy


def _sealife_offsets(shape, rot):
    """Designated-space offsets / ray directions for a Sealife Tile."""
    if shape == "A":
        base = [(-1, -1), (1, -1), (-1, 1)]
    elif shape == "C":
        base = [(-1, -1), (1, -1)]
    elif shape == "D":
        base = [(-2, 0), (-1, -1), (0, -2)]
    elif shape == "B":
        base = [(-1, -1), (1, -1)]
    elif shape == "diag":
        base = [(1, -1), (-1, 1)]
    elif shape == "ray":
        base = [(1, -1)]
    else:
        base = []
    return [_rot_offset(dx, dy, rot) for dx, dy in base]


def _tile_label(tile):
    if tile["kind"] == "coral":
        c = CORALS[tile["id"]]
        tabs = "".join(COLOR_EMOJI[t] if t else "·" for t in c["tabs"])
        return f"{COLOR_EMOJI[c['color']]} Coral {c['vp']}VP [{tabs}]"
    s = SEALIFE[tile["id"]]
    return f"🐠 {s[0]} {s[1]} ({s[7]}VP)"


# ---------------------------------------------------------------- setup
def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "shells": 2,
            "tiles": {}, "fish": {}, "lionfish": 0}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {
        "chat_id": chat_id, "created_by": creator_id,
        "phase": "lobby", "mode": "normal", "setup": "random",
        "players": [new_player(creator_id, creator_name)],
        "pools": {"coral": [], "fish": [], "sealife": []},
        "pouches": {"coral": [], "fish": [], "sealife": []},
        "ecosystem": {"orange": None, "blue": None},
        "sealife_types": [], "current": 0, "draft_order": [],
        "draft_pos": 0, "turn": None, "events": [],
        "scores": None, "breakdowns": None, "winners": None,
        "solo": False,
    }


def max_players(g):
    return MAX_PLAYERS


def toggle_option(g, key):
    """Lobby toggles: 'mode' Normal<->Family, 'setup' Random<->First."""
    if g["phase"] != "lobby":
        return "already started"
    if key == "mode":
        g["mode"] = "family" if g["mode"] == "normal" else "normal"
    elif key == "setup":
        g["setup"] = "first" if g["setup"] == "random" else "random"
    else:
        return "unknown option"
    return None


def _event(g, text):
    g.setdefault("events", []).append(text)
    g["events"] = g["events"][-30:]


def _random_sealife_types(rng):
    """10 types following the Setup Guide caps, balanced Coral/Fish."""
    for _ in range(500):
        picked = []
        for cls, cap in CLASS_CAPS.items():
            pool = [s[0] for s in SEALIFE if s[0][0] == cls]
            n = 1 if cls == "F" else rng.randint(0, cap)
            picked += rng.sample(pool, n)
        if len(picked) != 10:
            continue
        coral_req = sum(1 for c in picked
                        if SEALIFE[SEALIFE_BY_CODE[c]][2] == "coral")
        if 4 <= coral_req <= 6:
            return picked
    return list(FIRST_GAME_NORMAL)


def start_game(g, rng=None):
    if g["phase"] != "lobby":
        return "already started"
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return f"Shallow Sea is {MIN_PLAYERS}-{MAX_PLAYERS} players"
    rng = rng or random
    g["solo"] = n == 1
    if g["setup"] == "first":
        types = list(FIRST_GAME_FAMILY if g["mode"] == "family"
                     else FIRST_GAME_NORMAL)
    else:
        types = _random_sealife_types(rng)
    g["sealife_types"] = types
    if g["mode"] == "family":
        g["ecosystem"] = {"orange": None, "blue": None}
    elif g["setup"] == "first":
        g["ecosystem"] = {"orange": 1, "blue": 2}
    else:
        g["ecosystem"] = {"orange": rng.randint(1, 7),
                          "blue": rng.randint(1, 7)}
    copies = 2 if n <= 2 else 3 if n == 3 else 4
    sealife_pouch = [SEALIFE_BY_CODE[c] for c in types
                     for _ in range(copies)]
    rng.shuffle(sealife_pouch)
    coral_pouch = list(range(76))
    rng.shuffle(coral_pouch)
    fish_per = {1: 9, 2: 14, 3: 19, 4: 24}[n]
    fish_pouch = [c for c in COLORS for _ in range(fish_per)]
    rng.shuffle(fish_pouch)
    g["pouches"] = {"coral": coral_pouch, "fish": fish_pouch,
                    "sealife": sealife_pouch}
    g["pools"] = {
        "coral": [{"kind": "coral", "id": coral_pouch.pop()}
                  for _ in range(5)],
        "fish": [fish_pouch.pop() for _ in range(5)],
        "sealife": [{"kind": "sealife", "id": sealife_pouch.pop()}
                    for _ in range(5)],
    }
    for p in g["players"]:
        p["shells"] = 2
        p["tiles"] = {}
        p["fish"] = {}
        p["lionfish"] = 0
    # Starting Sealife draft, last player first.
    g["draft_order"] = list(range(n - 1, -1, -1))
    g["draft_pos"] = 0
    g["current"] = g["draft_order"][0]
    g["phase"] = "draft"
    g["turn"] = None
    eco = ""
    if g["mode"] == "normal":
        eco = (f" Ecosystem: 🟠 {ECOSYSTEM['orange'][g['ecosystem']['orange'] - 1][0]}"
               f" · 🔵 {ECOSYSTEM['blue'][g['ecosystem']['blue'] - 1][0]}.")
    _event(g, f"🐠 Shallow Sea started ({g['mode']}, {g['setup']} "
              f"setup). Sealife: {' '.join(types)}.{eco}")
    return None


def current_player(g):
    if g["phase"] in ("draft", "play") and g["players"]:
        return g["players"][g["current"]]
    return None


def actor_index(g):
    return g["current"] if g["phase"] in ("draft", "play") else None


# ---------------------------------------------------------------- rules
def _completed_colors(p, spaces, kind):
    """Colours of Completed Coral Tiles / Completed Fish on spaces."""
    out = []
    for s in spaces:
        t = p["tiles"].get(str(s))
        if not t or not t.get("done"):
            continue
        if kind == "coral" and t["kind"] == "coral":
            out.append(CORALS[t["id"]]["color"])
        elif kind == "fish" and t["kind"] == "coral" and t.get("fish"):
            out.append(t["fish"])
    return out


def _sealife_progress(p, space, tile):
    """How many of the requirement are met (best colour / distinct)."""
    code, _name, kind, same, count, shape, _part, _vp = \
        SEALIFE[tile["id"]]
    x, y = SPACES[space]
    if shape == "any":
        spaces = list(range(22))
    elif shape in ("A", "C", "D"):
        spaces = []
        for dx, dy in _sealife_offsets(shape, tile.get("rot", 0)):
            i = SPACE_INDEX.get((x + dx, y + dy))
            if i is not None:
                spaces.append(i)
    else:
        spaces = []
        for dx, dy in _sealife_offsets(shape, tile.get("rot", 0)):
            cx, cy = x + dx, y + dy
            while (cx, cy) in SPACE_INDEX:
                spaces.append(SPACE_INDEX[(cx, cy)])
                cx += dx
                cy += dy
    colors = _completed_colors(p, spaces, kind)
    if same:
        return max(Counter(colors).values(), default=0)
    return min(len(set(colors)), count)


def _coral_tabs(tile):
    """Tab colours in N/E/S/W order after rotation."""
    tabs = CORALS[tile["id"]]["tabs"]
    rot = tile.get("rot", 0) % 4
    return [tabs[(i - rot) % 4] for i in range(4)]


def _coral_completable(p, space, tile):
    if tile["kind"] != "coral" or tile.get("done"):
        return False
    for bubble, want in zip(space_bubbles(space), _coral_tabs(tile)):
        if want is None:
            continue
        if p["fish"].get(f"{bubble[0]},{bubble[1]}") != want:
            return False
    return True


def completable(g, idx):
    """Spaces whose Tile can be completed right now."""
    p = g["players"][idx]
    out = []
    for s_str, tile in p["tiles"].items():
        if tile.get("done"):
            continue
        s = int(s_str)
        if tile["kind"] == "coral":
            if _coral_completable(p, s, tile):
                out.append(s)
        elif _sealife_progress(p, s, tile) >= SEALIFE[tile["id"]][4]:
            out.append(s)
    return sorted(out)


def _neighbour_spaces(space):
    x, y = SPACES[space]
    return [SPACE_INDEX[(x + dx, y + dy)] for dx, dy in NEIGHBOUR
            if (x + dx, y + dy) in SPACE_INDEX]


def _adjacent_spaces(space):
    x, y = SPACES[space]
    return [SPACE_INDEX[(x + dx, y + dy)] for dx, dy in ADJACENT
            if (x + dx, y + dy) in SPACE_INDEX]


def _legal_tile_spaces(p):
    if not p["tiles"]:
        return list(range(22))
    out = set()
    for s_str in p["tiles"]:
        out.update(_neighbour_spaces(int(s_str)))
    return sorted(s for s in out if str(s) not in p["tiles"])


def _legal_bubbles(p):
    out = set()
    for s_str in p["tiles"]:
        out.update(space_bubbles(int(s_str)))
    return sorted(b for b in out
                  if f"{b[0]},{b[1]}" not in p["fish"])


def _pay(g, p, cost, lion):
    """Pay Seashells; solo may substitute Lionfish Fish.  Error/None."""
    lion = int(lion or 0)
    if cost <= 0:
        return None
    if lion:
        if not g.get("solo"):
            return "Lionfish payment is solo only"
        if lion > cost:
            return "too many Lionfish Fish"
        if len(g["pouches"]["fish"]) < lion:
            return "no Fish left in the pouch"
    if p["shells"] < cost - lion:
        return "not enough Seashells"
    p["shells"] -= cost - lion
    for _ in range(lion):
        g["pouches"]["fish"].pop()
        p["lionfish"] += 1
    return None


def _can_afford(g, p, cost):
    if p["shells"] >= cost:
        return True
    return bool(g.get("solo")
                and p["shells"] + len(g["pouches"]["fish"]) >= cost)


def _refresh_cost(g, pool):
    """0 for the 4+-same-colour free refresh, else 1 Seashell."""
    if pool == "coral":
        colors = [CORALS[t["id"]]["color"] for t in g["pools"]["coral"]
                  if t]
        if colors and max(Counter(colors).values()) >= 4:
            return 0
    if pool == "fish":
        colors = [c for c in g["pools"]["fish"] if c]
        if colors and max(Counter(colors).values()) >= 4:
            return 0
    return 1


def _refill(g, rng):
    for pool in ("coral", "fish", "sealife"):
        for i in range(5):
            if g["pools"][pool][i] is not None:
                continue
            if pool == "fish":
                if g["pouches"]["fish"]:
                    g["pools"]["fish"][i] = g["pouches"]["fish"].pop()
            elif pool == "coral":
                if g["pouches"]["coral"]:
                    g["pools"]["coral"][i] = {
                        "kind": "coral",
                        "id": g["pouches"]["coral"].pop()}
            else:
                if g["pouches"]["sealife"]:
                    g["pools"]["sealife"][i] = {
                        "kind": "sealife",
                        "id": g["pouches"]["sealife"].pop()}
                elif g["pouches"]["coral"]:
                    # Appendix: Coral Tiles fill the Sealife Pool.
                    g["pools"]["sealife"][i] = {
                        "kind": "coral",
                        "id": g["pouches"]["coral"].pop()}


def _after_placement(g, idx):
    """Move to completion step if needed, else back to turn flow."""
    turn = g["turn"]
    if completable(g, idx):
        turn["step"] = "complete"
    else:
        turn["step"] = turn.get("return_step") or "done"
        turn["return_step"] = None


def _end_turn(g, rng):
    _refill(g, rng)
    g["turn"] = None
    if all(len(p["tiles"]) >= 18 for p in g["players"]):
        _finish(g)
        return
    if g.get("solo") and not g["pouches"]["fish"]:
        _finish(g)   # solo: game ends when the Fish pouch runs out
        return
    g["current"] = (g["current"] + 1) % len(g["players"])
    g["turn"] = {"step": "select", "picked": None,
                 "placed_tile": False, "placed_fish": False,
                 "return_step": None}


# ---------------------------------------------------------------- scoring
def _ecosystem_score(g, p, which):
    num = g["ecosystem"].get(which)
    if not num:
        return 0
    tiles = {int(s): t for s, t in p["tiles"].items()}
    done_coral = {s: t for s, t in tiles.items()
                  if t["kind"] == "coral" and t.get("done")}
    done_sealife = {s: t for s, t in tiles.items()
                    if t["kind"] == "sealife" and t.get("done")}
    if which == "orange":
        if num == 1:
            return 2 * sum(1 for t in done_coral.values()
                           if t.get("fish") == CORALS[t["id"]]["color"])
        if num == 2:
            counts = Counter(CORALS[t["id"]]["color"]
                             for t in done_coral.values())
            return 3 * sum(c // 2 for c in counts.values())
        if num == 3:
            counts = Counter(t["fish"] for t in done_coral.values()
                             if t.get("fish"))
            return min(18, 3 * max(counts.values(), default=0))
        if num == 4:
            return 2 * sum(1 for t in done_coral.values()
                           if t.get("fish")
                           and t["fish"] != CORALS[t["id"]]["color"])
        if num == 5:
            rows = 0
            for y in range(5):
                colors = [CORALS[t["id"]]["color"]
                          for s, t in done_coral.items()
                          if SPACES[s][1] == y]
                if colors and max(Counter(colors).values()) >= 2:
                    rows += 1
            return 4 * rows
        if num == 6:
            best = 0
            seen = set()
            for s in done_coral:
                if s in seen:
                    continue
                stack, group = [s], 0
                seen.add(s)
                while stack:
                    cur = stack.pop()
                    group += 1
                    for nb in _adjacent_spaces(cur):
                        if nb in done_coral and nb not in seen:
                            seen.add(nb)
                            stack.append(nb)
                best = max(best, group)
            return 2 * best
        if num == 7:
            counts = Counter(t["fish"] for t in done_coral.values()
                             if t.get("fish"))
            return 4 * sum(1 for c in counts.values() if c >= 3)
    else:
        if num == 1:
            rows = sum(1 for y in range(5)
                       if sum(1 for s in done_sealife
                              if SPACES[s][1] == y) >= 2)
            return 4 * rows
        if num == 2:
            return 3 * sum(1 for s in done_sealife if s in INNER)
        if num == 3:
            return 2 * sum(
                1 for s in done_sealife
                if any(nb in done_sealife
                       for nb in _neighbour_spaces(s)))
        if num == 4:
            cols = 0
            for x in range(9):
                if sum(1 for s in done_sealife
                       if SPACES[s][0] == x) == 1:
                    cols += 1
            return 2 * cols
        if num == 5:
            # Maximum matching on the adjacency graph (small).
            nodes = sorted(done_sealife)
            edges = [(a, b) for i, a in enumerate(nodes)
                     for b in nodes[i + 1:]
                     if b in _adjacent_spaces(a)]
            best = [0]

            def match(i, used, pairs):
                if i == len(edges):
                    best[0] = max(best[0], pairs)
                    return
                match(i + 1, used, pairs)
                a, b = edges[i]
                if a not in used and b not in used:
                    match(i + 1, used | {a, b}, pairs + 1)
            match(0, set(), 0)
            return 4 * best[0]
        if num in (6, 7):
            zone = INNER if num == 6 else OUTER
            kinds = set()
            for s, t in tiles.items():
                if s not in zone or not t.get("done"):
                    continue
                if t["kind"] == "coral":
                    kinds.add(("coral", CORALS[t["id"]]["color"]))
                else:
                    kinds.add(("sealife", SEALIFE[t["id"]][0]))
            return 2 * len(kinds)
    return 0


def score_breakdown(g, idx):
    p = g["players"][idx]
    tiles_vp = 0
    for s_str, t in p["tiles"].items():
        if t["kind"] == "coral":
            if t.get("done"):
                tiles_vp += CORALS[t["id"]]["vp"]
        else:
            _c, _n, _k, _same, _cnt, _sh, partial, vp = SEALIFE[t["id"]]
            if t.get("done"):
                tiles_vp += vp
            else:
                tiles_vp += partial * _sealife_progress(
                    p, int(s_str), t)
    bd = {"tiles": tiles_vp, "orange": 0, "blue": 0,
          "differing": 0, "incomplete_fish": 0, "lionfish": 0}
    if g["mode"] == "normal":
        bd["orange"] = _ecosystem_score(g, p, "orange")
        bd["blue"] = _ecosystem_score(g, p, "blue")
        differing = {SEALIFE[t["id"]][0] for t in p["tiles"].values()
                     if t["kind"] == "sealife" and t.get("done")}
        bd["differing"] = 2 * len(differing)
        fish_vp = 0
        for key in p["fish"]:
            bx, by = (int(v) for v in key.split(","))
            for s in bubble_spaces((bx, by)):
                t = p["tiles"].get(str(s))
                if t and t["kind"] == "coral" and t.get("done"):
                    fish_vp += 1
        bd["incomplete_fish"] = fish_vp
    if g.get("solo"):
        bd["lionfish"] = -2 * max(0, p.get("lionfish", 0) - 2)
    bd["total"] = sum(bd.values())
    return bd


def scores(g):
    return [score_breakdown(g, i)["total"]
            for i in range(len(g["players"]))]


def _finish(g):
    g["phase"] = "game_end"
    g["turn"] = None
    g["breakdowns"] = [score_breakdown(g, i)
                       for i in range(len(g["players"]))]
    g["scores"] = [b["total"] for b in g["breakdowns"]]
    best = max(g["scores"])
    tied = [i for i, s in enumerate(g["scores"]) if s == best]
    if len(tied) > 1:
        most_shells = max(g["players"][i]["shells"] for i in tied)
        tied = [i for i in tied
                if g["players"][i]["shells"] == most_shells]
    g["winners"] = [g["players"][i]["name"] for i in tied]
    _event(g, "🏆 " + ", ".join(g["winners"]) + " wins Shallow Sea "
              f"({best} VP)!")


# ---------------------------------------------------------------- actions
def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


def pending_options(g):
    if g["phase"] == "draft":
        p = current_player(g)
        opts = []
        for i, t in enumerate(g["pools"]["sealife"]):
            if not t:
                continue
            for s in (11, 10, 12, 6, 15, 5, 16, 0, 21):
                if str(s) not in p["tiles"]:
                    opts.append(_opt(
                        f"draft_{i}_{s}_0",
                        f"Draft {_tile_label(t)} → space {s + 1}"))
                    break
        return opts
    if g["phase"] != "play" or not g.get("turn"):
        return []
    idx = g["current"]
    p = g["players"][idx]
    turn = g["turn"]
    step = turn["step"]
    opts = []
    if step == "select":
        for pool in ("coral", "fish", "sealife"):
            if pool == "sealife" and any(
                    t and t["kind"] == "coral"
                    for t in g["pools"]["sealife"]):
                continue    # appendix: no longer refreshable
            cost = _refresh_cost(g, pool)
            opts.append(_opt(
                f"refresh_{pool}",
                f"🔄 Refresh {pool} pool"
                + (" (free!)" if cost == 0 else " (1🐚)"),
                _can_afford(g, p, cost)))
        for pool in ("coral", "sealife"):
            for i, t in enumerate(g["pools"][pool]):
                if not t or not g["pools"]["fish"][i]:
                    continue
                opts.append(_opt(
                    f"pick_{pool}_{i}_{i}",
                    f"Take {_tile_label(t)} + "
                    f"{COLOR_EMOJI[g['pools']['fish'][i]]} Fish"))
        if _can_afford(g, p, 1):
            for pool in ("coral", "sealife"):
                for i, t in enumerate(g["pools"][pool]):
                    if not t:
                        continue
                    for j, f in enumerate(g["pools"]["fish"]):
                        if f and j != i:
                            opts.append(_opt(
                                f"freepick_{pool}_{i}_{j}",
                                f"🐚 Free pick {_tile_label(t)} + "
                                f"{COLOR_EMOJI[f]} Fish (1🐚)"))
        opts += _move_options(g, p)
    elif step == "place":
        picked = turn["picked"]
        if not turn["placed_tile"]:
            for s in _legal_tile_spaces(p):
                for rot in range(4):
                    opts.append(_opt(
                        f"tile_{s}_{rot}",
                        f"Place {_tile_label(picked['tile'])} → "
                        f"space {s + 1} rot {rot * 90}°"))
        if not turn["placed_fish"]:
            for bx, by in _legal_bubbles(p):
                opts.append(_opt(
                    f"fish_{bx + 10}_{by + 10}",
                    f"Place {COLOR_EMOJI[picked['fish']]} Fish → "
                    f"bubble {bx},{by}"))
    elif step == "complete":
        for s in completable(g, idx):
            t = p["tiles"][str(s)]
            if t["kind"] == "sealife":
                opts.append(_opt(f"complete_{s}",
                                 f"✅ Complete {_tile_label(t)} (+1🐚)"))
            else:
                for bubble, want in zip(space_bubbles(s),
                                        _coral_tabs(t)):
                    if want:
                        opts.append(_opt(
                            f"complete_{s}_{bubble[0] + 10}_"
                            f"{bubble[1] + 10}",
                            f"✅ Complete {_tile_label(t)}, keep "
                            f"{COLOR_EMOJI[want]} Fish on top (+1🐚)"))
    elif step == "done":
        opts += _move_options(g, p)
        opts.append(_opt("end", "⏭ End turn"))
    return opts


def _move_options(g, p):
    if not _can_afford(g, p, 2) or not p["fish"]:
        return []
    opts = []
    legal = _legal_bubbles(p)
    for key, color in sorted(p["fish"].items()):
        bx, by = (int(v) for v in key.split(","))
        for tx, ty in legal:
            if (tx, ty) != (bx, by):
                opts.append(_opt(
                    f"move_{bx + 10}_{by + 10}_{tx + 10}_{ty + 10}",
                    f"🐚🐚 Move {COLOR_EMOJI[color]} Fish "
                    f"{bx},{by} → {tx},{ty}"))
    return opts


def apply_action(g, actor_idx, choice, rng=None):
    """Apply one action id; returns an error string or None."""
    rng = rng or random
    if actor_idx is None or actor_idx != g.get("current"):
        return "not your turn"
    if g["phase"] == "draft":
        return _apply_draft(g, actor_idx, choice, rng)
    if g["phase"] != "play" or not g.get("turn"):
        return "game is not in play"
    parts = str(choice).split("_")
    lion = 0
    if parts and parts[-1].startswith("l") and parts[-1][1:].isdigit():
        lion = int(parts[-1][1:])
        parts = parts[:-1]
    p = g["players"][actor_idx]
    turn = g["turn"]
    step = turn["step"]
    try:
        if parts[0] == "refresh" and step == "select":
            pool = parts[1]
            if pool not in ("coral", "fish", "sealife"):
                return "unknown pool"
            if pool == "sealife" and any(
                    t and t["kind"] == "coral"
                    for t in g["pools"]["sealife"]):
                return "the Sealife Pool can no longer be refreshed"
            err = _pay(g, p, _refresh_cost(g, pool), lion)
            if err:
                return err
            old = [t for t in g["pools"][pool] if t is not None]
            g["pools"][pool] = [None] * 5
            _refill(g, rng)
            for t in old:
                if pool == "fish":
                    g["pouches"]["fish"].append(t)
                else:
                    g["pouches"][t["kind"]].append(t["id"])
            rng.shuffle(g["pouches"]["fish" if pool == "fish"
                                     else pool])
            _event(g, f"{p['name']} refreshed the {pool} pool.")
            return None
        if parts[0] in ("pick", "freepick") and step == "select":
            pool, ti, fi = parts[1], int(parts[2]), int(parts[3])
            if pool not in ("coral", "sealife"):
                return "unknown pool"
            if parts[0] == "pick" and ti != fi:
                return "that Tile and Fish are not paired"
            tile = g["pools"][pool][ti]
            fish = g["pools"]["fish"][fi]
            if not tile or not fish:
                return "that pair is gone"
            if parts[0] == "freepick":
                err = _pay(g, p, 1, lion)
                if err:
                    return err
            g["pools"][pool][ti] = None
            g["pools"]["fish"][fi] = None
            turn["picked"] = {"tile": tile, "fish": fish,
                              "tile_pool": pool, "tile_idx": ti,
                              "fish_idx": fi}
            turn["step"] = "place"
            turn["placed_tile"] = turn["placed_fish"] = False
            _event(g, f"{p['name']} took {_tile_label(tile)} + "
                      f"{COLOR_EMOJI[fish]} Fish.")
            return None
        if parts[0] == "tile" and step == "place" \
                and not turn["placed_tile"]:
            space, rot = int(parts[1]), int(parts[2]) % 4
            if space not in _legal_tile_spaces(p):
                return "Tiles must neighbour your existing Tiles"
            tile = dict(turn["picked"]["tile"])
            tile.update({"rot": rot, "done": False, "fish": None})
            p["tiles"][str(space)] = tile
            turn["placed_tile"] = True
            if turn["placed_fish"]:
                turn["return_step"] = "done"
                _after_placement(g, actor_idx)
            return None
        if parts[0] == "fish" and step == "place" \
                and not turn["placed_fish"]:
            bubble = (int(parts[1]) - 10, int(parts[2]) - 10)
            if bubble not in _legal_bubbles(p):
                return "Fish go on an empty bubble around your Tiles"
            p["fish"][f"{bubble[0]},{bubble[1]}"] = \
                turn["picked"]["fish"]
            turn["placed_fish"] = True
            if turn["placed_tile"]:
                turn["return_step"] = "done"
                _after_placement(g, actor_idx)
            return None
        if parts[0] == "complete" and step == "complete":
            space = int(parts[1])
            if space not in completable(g, actor_idx):
                return "that Tile does not meet its condition"
            tile = p["tiles"][str(space)]
            if tile["kind"] == "coral":
                if len(parts) < 4:
                    return "choose which Fish stays on the Coral"
                bubble = (int(parts[2]) - 10, int(parts[3]) - 10)
                tabs = _coral_tabs(tile)
                bubbles = space_bubbles(space)
                if bubble not in bubbles \
                        or not tabs[bubbles.index(bubble)]:
                    return "that Fish was not used to complete it"
                color = p["fish"].pop(f"{bubble[0]},{bubble[1]}",
                                      None)
                if color is None:
                    return "that Fish is not there"
                tile["fish"] = color
            tile["done"] = True
            if p["shells"] < 5:
                p["shells"] += 1
            _event(g, f"{p['name']} completed {_tile_label(tile)} "
                      f"(+1🐚, {p['shells']}🐚).")
            _after_placement(g, actor_idx)
            return None
        if parts[0] == "move" and step in ("select", "done"):
            src = (int(parts[1]) - 10, int(parts[2]) - 10)
            dst = (int(parts[3]) - 10, int(parts[4]) - 10)
            key = f"{src[0]},{src[1]}"
            if key not in p["fish"]:
                return "no Incomplete Fish there"
            if dst not in _legal_bubbles(p) or dst == src:
                return "move to a different empty bubble"
            err = _pay(g, p, 2, lion)
            if err:
                return err
            p["fish"][f"{dst[0]},{dst[1]}"] = p["fish"].pop(key)
            _event(g, f"{p['name']} moved a Fish (2🐚).")
            turn["return_step"] = step
            _after_placement(g, actor_idx)
            return None
        if parts[0] == "end" and step == "done":
            _end_turn(g, rng)
            return None
    except (IndexError, ValueError, KeyError):
        return "bad action"
    return "that action is not available now"


def _apply_draft(g, actor_idx, choice, rng):
    parts = str(choice).split("_")
    if len(parts) != 4 or parts[0] != "draft":
        return "draft a starting Sealife Tile"
    try:
        pool_idx, space, rot = int(parts[1]), int(parts[2]), \
            int(parts[3]) % 4
    except ValueError:
        return "bad action"
    p = g["players"][actor_idx]
    tile = g["pools"]["sealife"][pool_idx] \
        if 0 <= pool_idx < 5 else None
    if not tile:
        return "that Sealife Tile is gone"
    if not 0 <= space < 22 or str(space) in p["tiles"]:
        return "choose an empty space"
    g["pools"]["sealife"][pool_idx] = None
    placed = dict(tile)
    placed.update({"rot": rot, "done": False, "fish": None})
    p["tiles"][str(space)] = placed
    _event(g, f"{p['name']} starts with {_tile_label(tile)}.")
    g["draft_pos"] += 1
    if g["draft_pos"] >= len(g["draft_order"]):
        _refill(g, rng)
        g["phase"] = "play"
        g["current"] = 0
        g["turn"] = {"step": "select", "picked": None,
                     "placed_tile": False, "placed_fish": False,
                     "return_step": None}
    else:
        g["current"] = g["draft_order"][g["draft_pos"]]
    return None


# ---------------------------------------------------------------- views
def render_text(g):
    lines = []
    mode = "Normal" if g["mode"] == "normal" else "Family"
    setup = "Random" if g["setup"] == "random" else "First Game"
    if g["phase"] == "lobby":
        lines.append(f"🐠 <b>Shallow Sea</b> lobby — Game mode: "
                     f"<b>{mode}</b> · Setup: <b>{setup}</b> "
                     f"({len(g['players'])}/4, 1-4 players)")
        for p in g["players"]:
            lines.append(f"• {p['name']}"
                         + (" 🤖" if p.get("npc") else ""))
        lines.append("Normal = full game with Ecosystem Cards; "
                     "Family = no Ecosystem Cards, Tile VP only.")
        return "\n".join(lines)
    if g["mode"] == "normal" and g["ecosystem"]["orange"]:
        o = ECOSYSTEM["orange"][g["ecosystem"]["orange"] - 1]
        b = ECOSYSTEM["blue"][g["ecosystem"]["blue"] - 1]
        lines.append(f"🟠 <b>{o[0]}</b>: {o[1]}")
        lines.append(f"🔵 <b>{b[0]}</b>: {b[1]}")
    else:
        lines.append("👨‍👩‍👧 Family mode — Tile VP only.")
    lines.append(f"Sealife in game: {' '.join(g['sealife_types'])}")
    if g["phase"] != "game_end":
        coral = " · ".join(_tile_label(t) if t else "—"
                           for t in g["pools"]["coral"])
        fish = " · ".join(COLOR_EMOJI[c] if c else "—"
                          for c in g["pools"]["fish"])
        sealife = " · ".join(_tile_label(t) if t else "—"
                             for t in g["pools"]["sealife"])
        lines.append(f"🪸 Coral pool: {coral}")
        lines.append(f"🐟 Fish pool: {fish}")
        lines.append(f"🐠 Sealife pool: {sealife}")
    cur = current_player(g)
    for i, p in enumerate(g["players"]):
        mark = "▶️ " if cur is p else ""
        done = sum(1 for t in p["tiles"].values() if t.get("done"))
        lines.append(
            f"{mark}<b>{p['name']}</b>"
            + (" 🤖" if p.get("npc") else "")
            + f" — {len(p['tiles'])}/18 Tiles, {done} completed, "
              f"{p['shells']}🐚, ~{score_breakdown(g, i)['total']} VP"
            + (f", 🦁{p['lionfish']}" if g.get("solo") else ""))
    if g["phase"] == "draft" and cur:
        lines.append(f"🐠 {cur['name']} drafts a starting Sealife "
                     "Tile (reverse order).")
    elif g["phase"] == "play" and cur and g.get("turn"):
        step = g["turn"]["step"]
        hint = {"select": "take a paired Tile + Fish (or refresh / "
                          "free-pick / move a Fish with 🐚)",
                "place": "place the Tile and the Fish",
                "complete": "complete a Tile (+1🐚 each)",
                "done": "move a Fish (2🐚) or end the turn"}[step]
        lines.append(f"▶️ {cur['name']}: {hint}.")
    if g["phase"] == "game_end":
        lines.append("🏆 <b>" + ", ".join(g["winners"] or [])
                     + "</b> wins!")
        for i, p in enumerate(g["players"]):
            bd = g["breakdowns"][i]
            lines.append(f"{p['name']}: {bd['total']} VP "
                         f"(Tiles {bd['tiles']}, 🟠 {bd['orange']}, "
                         f"🔵 {bd['blue']}, differing "
                         f"{bd['differing']}, Fish "
                         f"{bd['incomplete_fish']}"
                         + (f", 🦁 {bd['lionfish']}"
                            if bd["lionfish"] else "") + ")")
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Public board JSON; pouch order stays hidden (counts only)."""
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "npc": bool(p.get("npc")),
            "shells": p["shells"], "lionfish": p.get("lionfish", 0),
            "tiles": p["tiles"], "fish": p["fish"],
            "tile_count": len(p["tiles"]),
            "breakdown": score_breakdown(g, i)
            if g["phase"] != "lobby" else None,
        })
    eco = {}
    for which in ("orange", "blue"):
        num = g["ecosystem"].get(which)
        eco[which] = ({"num": num, "name": ECOSYSTEM[which][num - 1][0],
                       "desc": ECOSYSTEM[which][num - 1][1]}
                      if num else None)
    turn = g.get("turn") or {}
    return {
        "phase": g["phase"], "mode": g["mode"], "setup": g["setup"],
        "solo": bool(g.get("solo")),
        "players": players, "max_players": MAX_PLAYERS,
        "pools": g["pools"],
        "pouch_counts": {k: len(v) for k, v in g["pouches"].items()},
        "ecosystem": eco, "sealife_types": g["sealife_types"],
        "current": g["current"] if g["phase"] in ("draft", "play")
        else None,
        "step": turn.get("step"), "picked": turn.get("picked"),
        "placed_tile": turn.get("placed_tile", False),
        "placed_fish": turn.get("placed_fish", False),
        "completable": completable(g, g["current"])
        if g["phase"] == "play" else [],
        "pending_options": pending_options(g),
        "spaces": SPACES, "inner": sorted(INNER),
        "bubbles": BUBBLES,
        "corals": CORALS, "sealife": [
            {"code": s[0], "name": s[1], "kind": s[2], "same": s[3],
             "count": s[4], "shape": s[5], "partial": s[6], "vp": s[7]}
            for s in SEALIFE],
        "refresh_costs": {pool: _refresh_cost(g, pool)
                          for pool in ("coral", "fish", "sealife")},
        "scores": g.get("scores"), "breakdowns": g.get("breakdowns"),
        "winners": g.get("winners"),
        "events": g.get("events", []),
    }


# ---------------------------------------------------------------- NPC
def _eval_board(p):
    """Lightweight NPC evaluation of one Ocean (no Ecosystem)."""
    score = p["shells"] * 2
    differing = set()
    for s_str, t in p["tiles"].items():
        s = int(s_str)
        if t["kind"] == "coral":
            if t.get("done"):
                score += CORALS[t["id"]]["vp"] * 3
            else:
                matched = sum(
                    1 for bubble, want in zip(space_bubbles(s),
                                              _coral_tabs(t))
                    if want and p["fish"].get(
                        f"{bubble[0]},{bubble[1]}") == want)
                needed = sum(1 for w in _coral_tabs(t) if w)
                score += matched * 4.5 - (needed - matched) * 1.2
                if matched == needed:
                    score += CORALS[t["id"]]["vp"] * 2
        else:
            _c, _n, _k, _same, _cnt, _sh, partial, vp = SEALIFE[t["id"]]
            if t.get("done"):
                score += vp * 3
                differing.add(SEALIFE[t["id"]][0])
            else:
                prog = _sealife_progress(p, s, t)
                score += partial * prog * 1.5 + prog * 0.8
    score += 6 * len(differing)
    for key in p["fish"]:
        bx, by = (int(v) for v in key.split(","))
        for s in bubble_spaces((bx, by)):
            t = p["tiles"].get(str(s))
            if t and t["kind"] == "coral" and t.get("done"):
                score += 1.5
    score += sum(0.3 for s in p["tiles"] if int(s) in INNER)
    return score


def _eval_player(g, idx):
    return _eval_board(g["players"][idx])


def _npc_complete_choice(g, idx):
    p = g["players"][idx]
    options = [o for o in pending_options(g)
               if o["id"].startswith("complete_")]
    best, best_score = None, None
    for opt in options:
        sim = copy.deepcopy(g)
        if apply_action(sim, idx, opt["id"]):
            continue
        # Prefer completions that unlock more completions.
        score = _eval_player(sim, idx) \
            + 3 * len(completable(sim, idx))
        if best_score is None or score > best_score:
            best, best_score = opt["id"], score
    return best


def _npc_turn(g, idx, rng):
    """Play one full NPC draft/turn via apply_action."""
    p = g["players"][idx]
    if g["phase"] == "draft":
        best = max((t for t in g["pools"]["sealife"] if t),
                   key=lambda t: SEALIFE[t["id"]][7]
                   if t["kind"] == "sealife" else 0)
        pool_idx = g["pools"]["sealife"].index(best)
        space = next(s for s in (11, 10, 12, 6, 15, 5, 16, 0, 21, 1)
                     if str(s) not in p["tiles"])
        return apply_action(g, idx, f"draft_{pool_idx}_{space}_0", rng)
    turn = g["turn"]
    if turn["step"] == "complete":
        choice = _npc_complete_choice(g, idx)
        return apply_action(g, idx, choice, rng) if choice else \
            apply_action(g, idx, "end", rng)
    if turn["step"] == "done":
        return apply_action(g, idx, "end", rng)
    if turn["step"] == "place":
        # Should not happen (NPC places atomically below); finish it.
        opts = pending_options(g)
        return apply_action(g, idx, opts[0]["id"], rng) if opts \
            else "stuck"
    # select: search pick x space x rotation x bubble by simulation.
    picks = []
    for pool in ("coral", "sealife"):
        for i, t in enumerate(g["pools"][pool]):
            if t and g["pools"]["fish"][i]:
                picks.append((pool, i, i, 0))
    if p["shells"] >= 3:      # keep shells spare; free-pick rarely
        for pool in ("coral", "sealife"):
            for i, t in enumerate(g["pools"][pool]):
                if not t:
                    continue
                for j, f in enumerate(g["pools"]["fish"]):
                    if f and j != i:
                        picks.append((pool, i, j, 1))
    # Bubbles that match an existing Coral tab for each Fish colour.
    tab_bubbles = {}
    for s_str, t in p["tiles"].items():
        if t["kind"] == "coral" and not t.get("done"):
            for bubble, want in zip(space_bubbles(int(s_str)),
                                    _coral_tabs(t)):
                if want:
                    tab_bubbles.setdefault(want, set()).add(bubble)
    legal_bubbles = set(_legal_bubbles(p))
    best = None
    for pool, ti, fi, cost in picks:
        tile = g["pools"][pool][ti]
        fish = g["pools"]["fish"][fi]
        for space in _legal_tile_spaces(p):
            bubbles = (set(space_bubbles(space))
                       | tab_bubbles.get(fish, set())) & legal_bubbles
            # A Fish far from the new Tile only matters for tabs.
            for rot in range(4):
                for bubble in bubbles:
                    sim_p = {"shells": p["shells"] - cost,
                             "tiles": dict(p["tiles"]),
                             "fish": dict(p["fish"])}
                    placed = dict(tile)
                    placed.update({"rot": rot, "done": False,
                                   "fish": None})
                    sim_p["tiles"][str(space)] = placed
                    sim_p["fish"][f"{bubble[0]},{bubble[1]}"] = fish
                    score = _eval_board(sim_p) \
                        + rng.random() * 0.01
                    if best is None or score > best[0]:
                        best = (score, pool, ti, fi, cost, space, rot,
                                bubble)
    if best is None:
        return "no move"
    _score, pool, ti, fi, cost, space, rot, bubble = best
    action = f"pick_{pool}_{ti}_{fi}" if not cost \
        else f"freepick_{pool}_{ti}_{fi}"
    err = apply_action(g, idx, action, rng)
    if err:
        return err
    err = apply_action(g, idx, f"tile_{space}_{rot}", rng)
    if err:
        return err
    return apply_action(
        g, idx, f"fish_{bubble[0] + 10}_{bubble[1] + 10}", rng)


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    rng = rng or random
    guard = 0
    while g["phase"] in ("draft", "play") and guard < 500:
        idx = g["current"]
        if not g["players"][idx].get("npc"):
            break
        guard += 1
        before = len(g.get("events", []))
        err = _npc_turn(g, idx, rng)
        if err:
            _event(g, f"🤖 NPC stuck: {err}")
            break
        if events is not None:
            events.extend(g["events"][before:])
        if on_step is not None:
            on_step(g)
    return g


RULES = """🐠 <b>Shallow Sea</b> (1-4 players, 17 turns)

Lobby options: <b>Game mode</b> Normal (full game, Ecosystem Cards,
all scoring) or Family (no Ecosystem Cards; only Tile VP counts).
<b>Setup</b> Random (10 Sealife types by the Setup Guide + random
Ecosystem Cards) or First Game (recommended Sealife set; Normal:
Cryptic Coloration + Bountiful Caves; Family: its own Sealife set).
Solo play uses the Lionfish Card.

Draft a starting Sealife Tile in reverse order, then each turn:
1️⃣ Take a paired Tile + Fish from the pools (each Fish pairs with
the Coral above and Sealife below it). Before taking, 1🐚 refreshes
a pool (free if it holds 4+ of one colour) or 1🐚 lets you take any
Tile + Fish combination.
2️⃣ Place the Tile neighbouring your Tiles (rotate freely) and the
Fish on an empty bubble around your Tiles.
3️⃣ Complete any Tile whose condition is met (+1🐚 each, max 5🐚):
Coral needs Fish of the corner colours on its bubbles — one of those
Fish stays on top. Sealife needs Completed Coral/Fish as printed
(same/different colour, designated spaces, direction or anywhere).
Any time on your turn, 2🐚 moves an Incomplete Fish to another
bubble. Pools refill; the game ends with 4 empty Ocean spaces each.

Scoring (Normal): Ecosystem Cards, Completed Tiles (Incomplete
Sealife scores partial VP), 2 VP per different Completed Sealife
type, 1 VP per Incomplete Fish next to each adjacent Completed
Coral. Family: Tile VP only. Ties: most Seashells."""
