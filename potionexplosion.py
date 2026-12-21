"""Potion Explosion engine (FB-0309).

Pure, serialisable-dict engine for Potion Explosion (Stefano
Castelli, Andrea Crespi & Lorenzo Silva, Horrible Guild, 2015),
following the Board Game Arena implementation (version 261202-1155,
table 966616741; art in sources/potionexplosion/bga/).

Tile data was read off the BGA sprite sheet (potions.webp, 16x8
cells of ~169x327): rows 0-3 are recipe sides, rows 4-7 the
completed sides (cell index + 64), grouped in fours by potion
type.  The first eight groups are the eight base-game types, in
sheet order: Abyssal Draft, Magnetical Attraction, Elixir of
Blind Love, Potion of Wisdom, Prismatic Joy, Sands of Time, Balm
of Uttermost Stickiness, Filter of Lavamancing.  Each group holds
the type's four unique recipes (VP printed on the ribbon, holes
counted from the sheet, hole positions extracted for the Mini App
overlay); the deck holds two copies of each, 64 tiles in all.
Two recipes differ from a commonly transcribed listing and follow
the sprite instead: Abyssal Draft 4 VP is 2 red + 2 blue (not
2 red + 2 yellow) and Sands of Time 4 VP is 1 red + 2 blue +
2 yellow (not 5 yellow).  The lowest-VP tile of each type carries
the starter star on the sheet.

Rules as implemented (choices documented where the physical game
or BGA leaves room):

* Setup: 6 of the 8 potion types are chosen at random; all 8
  tiles of each chosen type (48) form the deck.  Starting potions
  are snake-drafted (1-2-...-n-n-...-1) from a face-up row of 5
  tiles that refills from the deck after every pick, two each.
* Dispenser: 80 marbles, 20 per colour.  Five tracks hold 9
  marbles each (index 0 = bottom); the topmost (9th) marble is
  visible but not takeable, as in the physical dispenser.  After
  any removal a track refills from the tank back to 9 while the
  tank lasts.  Taking a marble makes the marbles above and below
  the gap collide: if they match, they and their connected
  same-colour groups explode into your hand, chaining.
* Turn: you may drink any number of your completed potions (each
  once, before or after picking), may ask for a Little Help once
  (-2 VP: take 1 marble, no explosion), and must pick 1 marble
  (with explosions).  Hand marbles must fill matching holes if
  possible; leftovers go to your pool/flask (max 3), the rest
  return to the tank.  A filled potion completes immediately (its
  marbles return to the tank); at the end of your turn you draw
  replacements for empty burners, which cannot be filled until
  your next turn.
* Skill tokens: completing your 3rd potion of one type or your
  5th different type earns one (each achievement once per
  player).  The supply is players + 2; when it empties, finish
  the round (play until the player before the starter).
* Score: potion VP + 4 per skill token - 2 per Little Help.
  Ties are shared wins (the physical explosion-count tiebreak is
  not tracked).

Potion powers (no explosions from powers): Abyssal Draft takes
up to 1 marble per colour from the bottom row (max 1 per track);
Balm of Uttermost Stickiness takes a whole adjacent same-colour
run of 2+ from one track; Elixir of Blind Love steals an
opponent's pool; Filter of Lavamancing discards up to 5 marbles
of one colour from one track to the tank; Magnetical Attraction
takes 2 adjacent different-coloured marbles from one track;
Prismatic Joy places up to 3 pool marbles on any holes regardless
of colour; Potion of Wisdom takes any 1 marble; Sands of Time
reactivates a used potion.

Action ids (pending_options): draft_<uid>, marble_<track>_<pos>
(pick / Wisdom / Little Help), drink_<uid>, help, help_cancel,
alloc_<colour>_<burner|pool|tank>, endturn, and power selections
abyssal_<track>, balm_<track>_<pos>, steal_<player>,
filter_<track>_<colour>, magnet_<track>_<pos>,
prism_<colour>_<burner>, reactivate_<uid>, power_confirm.
Steps: draft, pick, help, allocate, power, finish.
"""
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 4
COLOURS = ("red", "blue", "black", "yellow")
COLOUR_EMOJI = {"red": "🔴", "blue": "🔵", "black": "⚫",
                "yellow": "🟡"}
COLOUR_NAME = {"red": "Dragon Smoke", "blue": "Unicorn Tears",
               "black": "Ogre Mucus", "yellow": "Fairy Dandruff"}
TRACKS = 5
TRACK_SIZE = 9          # 8 takeable + 1 reserve on top
POOL_MAX = 3
DRAFT_ROW = 5
TYPES_IN_GAME = 6

_R, _B, _K, _Y = COLOURS

# type key -> (name, power text, [(vp, {colour: holes}), ...] x4)
# in sprite-sheet order; tile id = type_index * 4 + recipe_index,
# sprite cell = (tile % 16, tile // 16), completed cell row + 4.
POTION_TYPES = (
    ("abyssal", "Abyssal Draft",
     "Take up to 1 marble of each colour from the bottom row "
     "(max 1 per track).",
     [(4, {_R: 2, _B: 2}), (6, {_B: 2, _K: 1, _Y: 2}),
      (8, {_R: 4, _Y: 2}), (10, {_B: 2, _K: 4, _Y: 1})]),
    ("magnetical", "Magnetical Attraction",
     "Take 2 adjacent marbles of different colours from one track.",
     [(4, {_B: 2, _K: 2}), (6, {_R: 2, _K: 2, _Y: 1}),
      (8, {_R: 2, _B: 4}), (10, {_R: 1, _K: 2, _Y: 4})]),
    ("elixir", "Elixir of Blind Love",
     "Steal all the marbles from an opponent's pool.",
     [(4, {_R: 1, _K: 1, _Y: 2}), (5, {_B: 3, _Y: 2}),
      (7, {_B: 3, _K: 2, _Y: 1}), (10, {_R: 4, _K: 3})]),
    ("wisdom", "Potion of Wisdom",
     "Take any 1 marble from the dispenser.",
     [(5, {_R: 2, _Y: 2}), (6, {_R: 2, _B: 1, _K: 2}),
      (8, {_K: 2, _Y: 4}), (11, {_R: 2, _B: 4, _K: 1})]),
    ("prismatic", "Prismatic Joy",
     "Place up to 3 marbles from your pool on any holes, "
     "regardless of colour.",
     [(3, {_R: 2, _B: 1, _Y: 1}), (5, {_R: 2, _K: 3}),
      (7, {_R: 1, _B: 2, _K: 3}), (9, {_B: 3, _Y: 4})]),
    ("sands", "Sands of Time",
     "Reactivate one of your used potions.",
     [(3, {_K: 2, _Y: 2}), (4, {_R: 1, _B: 2, _Y: 2}),
      (6, {_B: 2, _K: 4}), (9, {_R: 4, _B: 1, _Y: 2})]),
    ("balm", "Balm of Uttermost Stickiness",
     "Take 2 or more adjacent marbles of the same colour from "
     "one track.",
     [(4, {_R: 1, _B: 1, _K: 2}), (5, {_K: 2, _Y: 3}),
      (7, {_R: 2, _K: 1, _Y: 3}), (10, {_R: 3, _B: 4})]),
    ("filter", "Filter of Lavamancing",
     "Discard up to 5 marbles of one colour from one track "
     "into the tank.",
     [(5, {_B: 2, _K: 1, _Y: 1}), (7, {_R: 3, _B: 2}),
      (9, {_R: 3, _B: 1, _Y: 2}), (11, {_K: 4, _Y: 3})]),
)
TYPE_KEYS = tuple(t[0] for t in POTION_TYPES)

# Hole positions per tile id: [colour, x, y] fractions of the
# sprite cell, extracted from potions.webp (see module docstring).
HOLES = {
    0: [['red', 0.34, 0.653], ['red', 0.638, 0.655], ['blue', 0.337, 0.856], ['blue', 0.635, 0.856]],
    1: [['blue', 0.317, 0.614], ['blue', 0.696, 0.616], ['black', 0.504, 0.745], ['yellow', 0.313, 0.896], ['yellow', 0.696, 0.897]],
    2: [['red', 0.501, 0.602], ['red', 0.228, 0.669], ['red', 0.774, 0.67], ['red', 0.501, 0.745], ['yellow', 0.311, 0.883], ['yellow', 0.697, 0.886]],
    3: [['blue', 0.645, 0.582], ['blue', 0.358, 0.585], ['black', 0.143, 0.701], ['black', 0.859, 0.701], ['black', 0.353, 0.8], ['black', 0.651, 0.8], ['yellow', 0.502, 0.928]],
    4: [['blue', 0.353, 0.651], ['blue', 0.651, 0.652], ['black', 0.353, 0.847], ['black', 0.65, 0.847]],
    5: [['red', 0.35, 0.616], ['red', 0.644, 0.616], ['black', 0.224, 0.76], ['black', 0.77, 0.76], ['yellow', 0.497, 0.906]],
    6: [['red', 0.306, 0.616], ['red', 0.689, 0.616], ['blue', 0.501, 0.756], ['blue', 0.22, 0.821], ['blue', 0.772, 0.821], ['blue', 0.497, 0.896]],
    7: [['red', 0.497, 0.58], ['black', 0.287, 0.674], ['black', 0.704, 0.674], ['yellow', 0.495, 0.771], ['yellow', 0.221, 0.846], ['yellow', 0.768, 0.847], ['yellow', 0.496, 0.914]],
    8: [['red', 0.488, 0.61], ['black', 0.49, 0.752], ['yellow', 0.298, 0.896], ['yellow', 0.68, 0.896]],
    9: [['blue', 0.495, 0.61], ['blue', 0.218, 0.683], ['blue', 0.767, 0.685], ['yellow', 0.344, 0.856], ['yellow', 0.644, 0.856]],
    10: [['blue', 0.501, 0.572], ['blue', 0.22, 0.625], ['blue', 0.769, 0.627], ['black', 0.643, 0.75], ['black', 0.348, 0.751], ['yellow', 0.495, 0.892]],
    11: [['red', 0.491, 0.585], ['red', 0.216, 0.653], ['red', 0.767, 0.653], ['red', 0.491, 0.728], ['black', 0.26, 0.838], ['black', 0.724, 0.838], ['black', 0.491, 0.915]],
    12: [['red', 0.346, 0.655], ['red', 0.645, 0.656], ['yellow', 0.642, 0.85], ['yellow', 0.345, 0.852]],
    13: [['red', 0.309, 0.615], ['red', 0.687, 0.616], ['blue', 0.5, 0.756], ['black', 0.308, 0.894], ['black', 0.688, 0.894]],
    14: [['black', 0.311, 0.618], ['black', 0.69, 0.618], ['yellow', 0.502, 0.769], ['yellow', 0.226, 0.837], ['yellow', 0.774, 0.837], ['yellow', 0.5, 0.912]],
    15: [['red', 0.357, 0.6], ['red', 0.654, 0.601], ['blue', 0.864, 0.697], ['blue', 0.155, 0.706], ['blue', 0.358, 0.803], ['blue', 0.652, 0.805], ['black', 0.504, 0.932]],
    16: [['red', 0.311, 0.619], ['red', 0.694, 0.62], ['blue', 0.503, 0.759], ['yellow', 0.501, 0.907]],
    17: [['red', 0.357, 0.648], ['red', 0.656, 0.65], ['black', 0.231, 0.821], ['black', 0.781, 0.821], ['black', 0.507, 0.897]],
    18: [['red', 0.505, 0.57], ['blue', 0.359, 0.71], ['blue', 0.655, 0.71], ['black', 0.234, 0.835], ['black', 0.78, 0.835], ['black', 0.505, 0.888]],
    19: [['blue', 0.507, 0.568], ['blue', 0.272, 0.642], ['blue', 0.736, 0.645], ['yellow', 0.503, 0.76], ['yellow', 0.778, 0.835], ['yellow', 0.231, 0.836], ['yellow', 0.504, 0.903]],
    20: [['black', 0.353, 0.645], ['black', 0.65, 0.645], ['yellow', 0.651, 0.842], ['yellow', 0.366, 0.843]],
    21: [['red', 0.503, 0.588], ['blue', 0.232, 0.734], ['blue', 0.777, 0.734], ['yellow', 0.361, 0.871], ['yellow', 0.651, 0.871]],
    22: [['blue', 0.697, 0.61], ['blue', 0.314, 0.612], ['black', 0.503, 0.75], ['black', 0.778, 0.818], ['black', 0.23, 0.819], ['black', 0.504, 0.894]],
    23: [['red', 0.371, 0.565], ['red', 0.645, 0.568], ['red', 0.826, 0.66], ['red', 0.173, 0.662], ['blue', 0.502, 0.774], ['yellow', 0.69, 0.882], ['yellow', 0.325, 0.888]],
    24: [['red', 0.496, 0.607], ['blue', 0.496, 0.756], ['black', 0.305, 0.88], ['black', 0.685, 0.88]],
    25: [['black', 0.351, 0.639], ['black', 0.648, 0.64], ['yellow', 0.224, 0.813], ['yellow', 0.773, 0.813], ['yellow', 0.501, 0.886]],
    26: [['red', 0.353, 0.591], ['red', 0.65, 0.592], ['black', 0.501, 0.732], ['yellow', 0.229, 0.843], ['yellow', 0.774, 0.844], ['yellow', 0.499, 0.897]],
    27: [['red', 0.503, 0.575], ['red', 0.272, 0.653], ['red', 0.737, 0.654], ['blue', 0.504, 0.765], ['blue', 0.224, 0.838], ['blue', 0.774, 0.839], ['blue', 0.504, 0.905]],
    28: [['blue', 0.317, 0.606], ['blue', 0.698, 0.608], ['black', 0.508, 0.75], ['yellow', 0.507, 0.894]],
    29: [['red', 0.51, 0.594], ['red', 0.784, 0.671], ['red', 0.236, 0.672], ['blue', 0.66, 0.841], ['blue', 0.362, 0.842]],
    30: [['red', 0.499, 0.575], ['red', 0.225, 0.628], ['red', 0.772, 0.628], ['blue', 0.501, 0.74], ['yellow', 0.349, 0.88], ['yellow', 0.647, 0.882]],
    31: [['black', 0.498, 0.592], ['black', 0.225, 0.659], ['black', 0.771, 0.66], ['black', 0.499, 0.735], ['yellow', 0.266, 0.84], ['yellow', 0.731, 0.841], ['yellow', 0.5, 0.914]],
}

TILES = {}
for _ti, (_key, _name, _power, _recipes) in enumerate(POTION_TYPES):
    for _ri, (_vp, _recipe) in enumerate(_recipes):
        _tid = _ti * 4 + _ri
        TILES[_tid] = {
            "id": _tid, "type": _key, "name": _name, "vp": _vp,
            "recipe": dict(_recipe), "holes": sum(_recipe.values()),
            "starter": _ri == 0, "power": _power,
            "cell": [_tid % 16, _tid // 16],
            "completed_cell": [_tid % 16, _tid // 16 + 4],
            "hole_pos": HOLES[_tid],
        }


def tile_of(uid):
    """Tile metadata for a tile instance id (uid = copy*32 + tile)."""
    return TILES[uid % 32]


def tile_label(uid):
    tile = tile_of(uid)
    recipe = " ".join(f"{COLOUR_EMOJI[c]}×{n}"
                      for c, n in tile["recipe"].items())
    return f"{tile['name']} ({tile['vp']} VP, {recipe})"


def _marbles_text(colours):
    return "".join(COLOUR_EMOJI[c] for c in colours) or "—"


def new_player(user_id, name):
    return {"user_id": user_id, "name": name,
            "brewing": [None, None], "completed": [], "pool": [],
            "skills": 0, "helps": 0,
            "ach_same": False, "ach_diff": False}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "draft",
            "players": [new_player(creator_id, creator_name)],
            "types": [], "deck": [], "draft_row": [],
            "draft_order": [], "draft_pos": 0,
            "tracks": [[] for _ in range(TRACKS)], "tank": [],
            "hand": [], "power": None, "after_alloc": "end",
            "help_used": False, "skill_supply": 0,
            "final_round": False, "starter": 0, "current": 0,
            "winners": [], "winner": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def _refill_tracks(g):
    for track in g["tracks"]:
        while len(track) < TRACK_SIZE and g["tank"]:
            track.append(g["tank"].pop())


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Potion Explosion needs 2-4 players."
    rng = rng or random
    types = list(range(len(POTION_TYPES)))
    rng.shuffle(types)
    chosen = sorted(types[:TYPES_IN_GAME])
    g["types"] = [TYPE_KEYS[i] for i in chosen]
    deck = []
    for ti in chosen:
        for ri in range(4):
            tid = ti * 4 + ri
            deck.extend([tid, tid + 32])  # two copies of each tile
    rng.shuffle(deck)
    g["deck"] = deck
    g["draft_row"] = [g["deck"].pop() for _ in range(DRAFT_ROW)]
    tank = [colour for colour in COLOURS for _ in range(20)]
    rng.shuffle(tank)
    g["tank"] = tank
    g["tracks"] = [[] for _ in range(TRACKS)]
    _refill_tracks(g)
    for p in g["players"]:
        p.update(brewing=[None, None], completed=[], pool=[],
                 skills=0, helps=0, ach_same=False, ach_diff=False)
    g["starter"] = rng.randrange(n)
    order = [(g["starter"] + i) % n for i in range(n)]
    g["draft_order"] = order + order[::-1]
    g["draft_pos"] = 0
    g["current"] = g["draft_order"][0]
    g["hand"] = []
    g["power"] = None
    g["help_used"] = False
    g["skill_supply"] = n + 2
    g["final_round"] = False
    g["winners"] = []
    g["winner"] = None
    g["phase"] = "draft"
    g["step"] = "draft"
    names = ", ".join(POTION_TYPES[i][1] for i in chosen)
    _event(g, f"🧪 Potion Explosion started — potions in play: "
              f"{names}. {g['players'][g['current']]['name']} "
              f"drafts a starting potion first.")
    return None


def actor_index(g):
    if g["phase"] in ("draft", "play"):
        return g["current"]
    return None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def score(g, idx):
    p = g["players"][idx]
    return (sum(tile_of(c["uid"])["vp"] for c in p["completed"])
            + 4 * p["skills"] - 2 * p["helps"])


def scores(g):
    return [score(g, i) for i in range(len(g["players"]))]


def marble_total(g):
    """All 80 marbles, wherever they are (conservation check)."""
    total = len(g["tank"]) + len(g["hand"])
    total += sum(len(track) for track in g["tracks"])
    for p in g["players"]:
        total += len(p["pool"])
        total += sum(len(b["filled"]) for b in p["brewing"] if b)
    return total


def _empty_holes(brewing):
    """{colour: empty holes} for one brewing potion."""
    tile = tile_of(brewing["uid"])
    filled = {c: 0 for c in COLOURS}
    for colour in brewing["filled"]:
        filled[colour] += 1
    # Prismatic Joy can overfill a colour; spare filled marbles
    # count against the total holes, not a specific colour.
    empty = {}
    spare = 0
    for colour in COLOURS:
        want = tile["recipe"].get(colour, 0)
        if filled[colour] > want:
            spare += filled[colour] - want
            empty[colour] = 0
        else:
            empty[colour] = want - filled[colour]
    for colour in COLOURS:
        take = min(spare, empty[colour])
        empty[colour] -= take
        spare -= take
    return empty


def _is_complete(brewing):
    return len(brewing["filled"]) >= tile_of(brewing["uid"])["holes"]


def _check_skill(g, idx):
    p = g["players"][idx]
    counts = {}
    for c in p["completed"]:
        key = tile_of(c["uid"])["type"]
        counts[key] = counts.get(key, 0) + 1
    earned = []
    if not p["ach_same"] and any(v >= 3 for v in counts.values()):
        p["ach_same"] = True
        earned.append("3 potions of one type")
    if not p["ach_diff"] and len(counts) >= 5:
        p["ach_diff"] = True
        earned.append("5 different potion types")
    for why in earned:
        if g["skill_supply"] > 0:
            g["skill_supply"] -= 1
            p["skills"] += 1
            _event(g, f"🎖️ {p['name']} earns a skill token "
                      f"({why}) — {g['skill_supply']} left.")
            if g["skill_supply"] == 0 and not g["final_round"]:
                g["final_round"] = True
                _event(g, "🔔 The skill tokens are gone — finish "
                          "the round!")


def _complete_potion(g, idx, burner):
    p = g["players"][idx]
    brewing = p["brewing"][burner]
    g["tank"][:0] = brewing["filled"]  # bottom of tank
    p["brewing"][burner] = None
    p["completed"].append({"uid": brewing["uid"], "used": False})
    _event(g, f"✨ {p['name']} completed "
              f"{tile_label(brewing['uid'])}!")
    _check_skill(g, idx)


def _place_on_burner(g, idx, burner, colour):
    p = g["players"][idx]
    p["brewing"][burner]["filled"].append(colour)
    if _is_complete(p["brewing"][burner]):
        _complete_potion(g, idx, burner)


def explode(track, pos):
    """Remove track[pos]; return (taken colours, exploded colours).

    The marbles either side of the gap collide: matching colours
    explode with their connected groups, chaining.  Mutates track.
    """
    taken = [track.pop(pos)]
    exploded = []
    gap = pos
    while 0 < gap < len(track) and track[gap - 1] == track[gap]:
        colour = track[gap]
        lo = gap - 1
        while lo > 0 and track[lo - 1] == colour:
            lo -= 1
        hi = gap
        while hi + 1 < len(track) and track[hi + 1] == colour:
            hi += 1
        exploded.extend(track[lo:hi + 1])
        del track[lo:hi + 1]
        gap = lo
    return taken, exploded


def _take_marble(g, track_i, pos, with_explosion):
    track = g["tracks"][track_i]
    if with_explosion:
        taken, exploded = explode(track, pos)
    else:
        taken, exploded = [track.pop(pos)], []
    _refill_tracks(g)
    return taken + exploded, exploded


# ------------------------------------------------------------ options

def _opt(oid, label):
    return {"id": oid, "label": label, "enabled": True}


def _marble_options(g, prefix_label):
    opts = []
    for t, track in enumerate(g["tracks"]):
        for pos in range(min(len(track), TRACK_SIZE - 1)):
            opts.append(_opt(
                f"marble_{t}_{pos}",
                f"{prefix_label} {COLOUR_EMOJI[track[pos]]} "
                f"track {t + 1} pos {pos + 1}"))
    return opts


def _drink_options(g, idx):
    return [_opt(f"drink_{c['uid']}",
                 f"🍷 Drink {tile_label(c['uid'])}")
            for c in g["players"][idx]["completed"] if not c["used"]]


def _alloc_options(g, idx):
    p = g["players"][idx]
    opts = []
    for colour in COLOURS:
        if colour not in g["hand"]:
            continue
        holes = [b for b in range(2)
                 if p["brewing"][b]
                 and _empty_holes(p["brewing"][b])[colour] > 0]
        for b in holes:
            opts.append(_opt(
                f"alloc_{colour}_{b}",
                f"{COLOUR_EMOJI[colour]} → "
                f"{tile_of(p['brewing'][b]['uid'])['name']}"))
        if not holes:
            if len(p["pool"]) < POOL_MAX:
                opts.append(_opt(f"alloc_{colour}_pool",
                                 f"{COLOUR_EMOJI[colour]} → pool"))
            opts.append(_opt(f"alloc_{colour}_tank",
                             f"{COLOUR_EMOJI[colour]} → tank"))
    return opts


def _power_options(g, idx):
    power = g["power"]
    kind = power["type"]
    p = g["players"][idx]
    opts = []
    if kind == "abyssal":
        picked_tracks = {pick[0] for pick in power["picks"]}
        picked_colours = {pick[1] for pick in power["picks"]}
        for t, track in enumerate(g["tracks"]):
            if track and t not in picked_tracks \
                    and track[0] not in picked_colours:
                opts.append(_opt(
                    f"abyssal_{t}",
                    f"Take {COLOUR_EMOJI[track[0]]} from track "
                    f"{t + 1} bottom"))
        opts.append(_opt("power_confirm", "✅ Done taking"))
    elif kind == "balm":
        for t, track in enumerate(g["tracks"]):
            pos = 0
            while pos < len(track):
                end = pos
                while end + 1 < len(track) \
                        and track[end + 1] == track[pos]:
                    end += 1
                if end - pos + 1 >= 2 and pos < TRACK_SIZE - 1:
                    opts.append(_opt(
                        f"balm_{t}_{pos}",
                        f"Take {end - pos + 1}×"
                        f"{COLOUR_EMOJI[track[pos]]} from track "
                        f"{t + 1}"))
                pos = end + 1
    elif kind == "elixir":
        for i, other in enumerate(g["players"]):
            if i != idx and other["pool"]:
                opts.append(_opt(
                    f"steal_{i}",
                    f"Steal {other['name']}'s pool "
                    f"({_marbles_text(other['pool'])})"))
    elif kind == "filter":
        for t, track in enumerate(g["tracks"]):
            for colour in COLOURS:
                n = min(5, track.count(colour))
                if n:
                    opts.append(_opt(
                        f"filter_{t}_{colour}",
                        f"Discard {n}×{COLOUR_EMOJI[colour]} from "
                        f"track {t + 1}"))
    elif kind == "magnetical":
        for t, track in enumerate(g["tracks"]):
            for pos in range(min(len(track) - 1, TRACK_SIZE - 1)):
                if track[pos] != track[pos + 1]:
                    opts.append(_opt(
                        f"magnet_{t}_{pos}",
                        f"Take {COLOUR_EMOJI[track[pos]]}"
                        f"{COLOUR_EMOJI[track[pos + 1]]} from "
                        f"track {t + 1}"))
    elif kind == "prismatic":
        if len(power["picks"]) < 3:
            for colour in COLOURS:
                if colour not in p["pool"]:
                    continue
                for b in range(2):
                    brewing = p["brewing"][b]
                    if brewing and sum(
                            _empty_holes(brewing).values()) > 0:
                        opts.append(_opt(
                            f"prism_{colour}_{b}",
                            f"{COLOUR_EMOJI[colour]} pool → "
                            f"{tile_of(brewing['uid'])['name']}"))
        opts.append(_opt("power_confirm", "✅ Done placing"))
    elif kind == "wisdom":
        opts = _marble_options(g, "Take")
    elif kind == "sands":
        for c in p["completed"]:
            if c["used"] and c["uid"] != power["uid"]:
                opts.append(_opt(
                    f"reactivate_{c['uid']}",
                    f"♻️ Reactivate {tile_label(c['uid'])}"))
    return opts


def pending_options(g):
    idx = actor_index(g)
    if idx is None:
        return []
    if g["phase"] == "draft":
        return [_opt(f"draft_{uid}", f"🧪 Draft {tile_label(uid)}")
                for uid in g["draft_row"]]
    if g["step"] == "pick":
        opts = _drink_options(g, idx)
        if not g["help_used"]:
            opts.append(_opt("help", "🆘 Little Help (-2 VP)"))
        opts.extend(_marble_options(g, "Pick"))
        return opts
    if g["step"] == "help":
        return _marble_options(g, "Help: take") + [
            _opt("help_cancel", "↩️ Cancel help")]
    if g["step"] == "allocate":
        return _alloc_options(g, idx) + _drink_options(g, idx)
    if g["step"] == "power":
        return _power_options(g, idx)
    if g["step"] == "finish":
        return _drink_options(g, idx) + [
            _opt("endturn", "✅ End turn")]
    return []


# -------------------------------------------------------------- turns

def _begin_turn(g, idx):
    g["current"] = idx
    g["hand"] = []
    g["power"] = None
    g["help_used"] = False
    g["after_alloc"] = "end"
    g["step"] = "pick"


def _end_turn(g):
    idx = g["current"]
    p = g["players"][idx]
    for b in range(2):
        if p["brewing"][b] is None and g["deck"]:
            uid = g["deck"].pop()
            p["brewing"][b] = {"uid": uid, "filled": []}
            _event(g, f"🧪 {p['name']} draws a new potion: "
                      f"{tile_label(uid)}.")
    nxt = (idx + 1) % len(g["players"])
    if g["final_round"] and nxt == g["starter"]:
        g["phase"] = "game_end"
        g["step"] = "finish"
        totals = scores(g)
        best = max(totals)
        g["winners"] = [pl["name"] for i, pl in
                        enumerate(g["players"]) if totals[i] == best]
        g["winner"] = totals.index(best) \
            if len(g["winners"]) == 1 else None
        _event(g, "🏆 Game end — " + ", ".join(
            f"{pl['name']} {totals[i]}"
            for i, pl in enumerate(g["players"]))
            + f". {' & '.join(g['winners'])} win"
            + ("s!" if len(g["winners"]) == 1 else "!"))
        return
    _begin_turn(g, nxt)


def _after_hand_empty(g):
    """Hand allocated: continue wherever the turn left off."""
    if g["after_alloc"] == "pick":
        g["step"] = "pick"
    elif _drink_options(g, g["current"]):
        g["step"] = "finish"
    else:
        _end_turn(g)


def _gain_marbles(g, colours, return_step):
    g["hand"].extend(colours)
    if g["hand"]:
        g["step"] = "allocate"
    elif return_step == "allocate":
        _after_hand_empty(g)
    else:
        g["step"] = return_step
        if return_step == "finish" and not _drink_options(
                g, g["current"]):
            _end_turn(g)


# -------------------------------------------------------------- powers

def _power_has_targets(g, idx, kind):
    probe = {"type": kind, "uid": -1, "picks": []}
    saved = g["power"]
    g["power"] = probe
    opts = [o for o in _power_options(g, idx)
            if o["id"] != "power_confirm"]
    g["power"] = saved
    return bool(opts)


def _drink(g, idx, uid):
    p = g["players"][idx]
    entry = next((c for c in p["completed"]
                  if c["uid"] == uid and not c["used"]), None)
    if entry is None:
        return "that potion is not ready to drink"
    entry["used"] = True
    tile = tile_of(uid)
    _event(g, f"🍷 {p['name']} drinks {tile['name']}.")
    if not _power_has_targets(g, idx, tile["type"]):
        _event(g, f"💨 {tile['name']} fizzles — nothing to do.")
        if g["step"] == "finish" and not _drink_options(g, idx):
            _end_turn(g)
        return None
    g["power"] = {"uid": uid, "type": tile["type"], "picks": [],
                  "return_step": g["step"]}
    g["step"] = "power"
    return None


def _finish_power(g, idx, gained):
    return_step = g["power"]["return_step"]
    g["power"] = None
    _gain_marbles(g, gained, return_step)


def _apply_power(g, idx, action_id):
    power = g["power"]
    kind = power["type"]
    p = g["players"][idx]
    valid = {o["id"] for o in _power_options(g, idx)}
    if action_id not in valid:
        return "not a valid choice for this potion"
    if action_id == "power_confirm":
        if kind == "abyssal":
            gained = []
            for t, colour in power["picks"]:
                if g["tracks"][t] and g["tracks"][t][0] == colour:
                    gained.append(g["tracks"][t].pop(0))
            _refill_tracks(g)
            _event(g, f"🌊 {p['name']} takes "
                      f"{_marbles_text(gained)} from the bottom row.")
            _finish_power(g, idx, gained)
        else:  # prismatic: placements already applied
            _finish_power(g, idx, [])
        return None
    parts = action_id.split("_")
    if kind == "abyssal":
        t = int(parts[1])
        power["picks"].append([t, g["tracks"][t][0]])
        return None
    if kind == "balm":
        t, pos = int(parts[1]), int(parts[2])
        track = g["tracks"][t]
        colour = track[pos]
        end = pos
        while end + 1 < len(track) and track[end + 1] == colour:
            end += 1
        gained = track[pos:end + 1]
        del track[pos:end + 1]
        _refill_tracks(g)
        _event(g, f"🍯 {p['name']} takes {_marbles_text(gained)} "
                  f"from track {t + 1}.")
        _finish_power(g, idx, gained)
        return None
    if kind == "elixir":
        victim = g["players"][int(parts[1])]
        gained = list(victim["pool"])
        victim["pool"] = []
        _event(g, f"💘 {p['name']} steals {victim['name']}'s pool "
                  f"({_marbles_text(gained)}).")
        _finish_power(g, idx, gained)
        return None
    if kind == "filter":
        t, colour = int(parts[1]), parts[2]
        track = g["tracks"][t]
        removed = []
        kept = []
        for marble in track:
            if marble == colour and len(removed) < 5:
                removed.append(marble)
            else:
                kept.append(marble)
        g["tracks"][t] = kept
        g["tank"][:0] = removed  # bottom of tank
        _refill_tracks(g)
        _event(g, f"🌋 {p['name']} filters "
                  f"{_marbles_text(removed)} from track {t + 1} "
                  f"into the tank.")
        _finish_power(g, idx, [])
        return None
    if kind == "magnetical":
        t, pos = int(parts[1]), int(parts[2])
        gained = g["tracks"][t][pos:pos + 2]
        del g["tracks"][t][pos:pos + 2]
        _refill_tracks(g)
        _event(g, f"🧲 {p['name']} takes {_marbles_text(gained)} "
                  f"from track {t + 1}.")
        _finish_power(g, idx, gained)
        return None
    if kind == "prismatic":
        colour, burner = parts[1], int(parts[2])
        p["pool"].remove(colour)
        power["picks"].append([colour, burner])
        _place_on_burner(g, idx, burner, colour)
        if len(power["picks"]) >= 3 or not _power_has_targets(
                g, idx, "prismatic"):
            _finish_power(g, idx, [])
        return None
    if kind == "wisdom":
        t, pos = int(parts[1]), int(parts[2])
        gained, _ = _take_marble(g, t, pos, with_explosion=False)
        _event(g, f"🦉 {p['name']} takes {_marbles_text(gained)}.")
        _finish_power(g, idx, gained)
        return None
    if kind == "sands":
        uid = int(parts[1])
        entry = next(c for c in p["completed"] if c["uid"] == uid)
        entry["used"] = False
        _event(g, f"⏳ {p['name']} reactivates "
                  f"{tile_of(uid)['name']}.")
        _finish_power(g, idx, [])
        return None
    return "unknown potion power"


# -------------------------------------------------------------- actions

def _parse_marble(action_id):
    try:
        _, t, pos = action_id.split("_")
        return int(t), int(pos)
    except (ValueError, AttributeError):
        return None


def _valid_marble(g, t, pos):
    return 0 <= t < TRACKS and 0 <= pos < min(
        len(g["tracks"][t]), TRACK_SIZE - 1)


def apply_action(g, player_index, action_id, rng=None):
    action_id = str(action_id)
    idx = actor_index(g)
    if idx is None:
        return "game is not in play"
    if player_index != idx:
        return "not your turn"
    p = g["players"][idx]

    if g["phase"] == "draft":
        if not action_id.startswith("draft_"):
            return "draft a starting potion"
        try:
            uid = int(action_id[6:])
        except ValueError:
            return "unknown potion"
        if uid not in g["draft_row"]:
            return "that potion is not in the draft row"
        g["draft_row"].remove(uid)
        burner = 0 if p["brewing"][0] is None else 1
        p["brewing"][burner] = {"uid": uid, "filled": []}
        _event(g, f"🧪 {p['name']} drafts {tile_label(uid)}.")
        if g["deck"]:
            g["draft_row"].append(g["deck"].pop())
        g["draft_pos"] += 1
        if g["draft_pos"] >= len(g["draft_order"]):
            g["phase"] = "play"
            _event(g, f"▶️ {g['players'][g['starter']]['name']} "
                      f"starts — pick a marble and make it explode!")
            _begin_turn(g, g["starter"])
        else:
            g["current"] = g["draft_order"][g["draft_pos"]]
        return None

    if action_id.startswith("drink_") and g["step"] in (
            "pick", "allocate", "finish"):
        try:
            uid = int(action_id[6:])
        except ValueError:
            return "unknown potion"
        return _drink(g, idx, uid)

    if g["step"] == "pick":
        if action_id == "help":
            if g["help_used"]:
                return "Little Help already used this turn"
            g["step"] = "help"
            return None
        parsed = _parse_marble(action_id)
        if parsed and action_id.startswith("marble_"):
            t, pos = parsed
            if not _valid_marble(g, t, pos):
                return "that marble cannot be taken"
            gained, exploded = _take_marble(
                g, t, pos, with_explosion=True)
            _event(g, f"💥 {p['name']} picks "
                      f"{_marbles_text(gained[:1])} from track "
                      f"{t + 1}"
                      + (f" — explosion! +{_marbles_text(exploded)}"
                         if exploded else "") + ".")
            g["after_alloc"] = "end"
            _gain_marbles(g, gained, "finish")
            return None
        return "pick a marble, drink a potion, or ask for help"

    if g["step"] == "help":
        if action_id == "help_cancel":
            g["step"] = "pick"
            return None
        parsed = _parse_marble(action_id)
        if parsed and action_id.startswith("marble_"):
            t, pos = parsed
            if not _valid_marble(g, t, pos):
                return "that marble cannot be taken"
            gained, _ = _take_marble(g, t, pos, with_explosion=False)
            p["helps"] += 1
            g["help_used"] = True
            _event(g, f"🆘 {p['name']} asks for a Little Help "
                      f"(-2 VP) and takes {_marbles_text(gained)}.")
            g["after_alloc"] = "pick"
            _gain_marbles(g, gained, "pick")
            return None
        return "take one marble for your Little Help"

    if g["step"] == "allocate":
        if not action_id.startswith("alloc_"):
            return "place your marbles"
        parts = action_id.split("_")
        if len(parts) != 3 or parts[1] not in g["hand"]:
            return "you do not hold that marble"
        colour, dest = parts[1], parts[2]
        valid = {o["id"] for o in _alloc_options(g, idx)}
        if action_id not in valid:
            return "that marble cannot go there"
        g["hand"].remove(colour)
        if dest == "pool":
            p["pool"].append(colour)
        elif dest == "tank":
            g["tank"].append(colour)
        else:
            _place_on_burner(g, idx, int(dest), colour)
        if not g["hand"]:
            _after_hand_empty(g)
        return None

    if g["step"] == "power":
        return _apply_power(g, idx, action_id)

    if g["step"] == "finish":
        if action_id == "endturn":
            _end_turn(g)
            return None
        return "drink a potion or end your turn"

    return "unknown step"


# -------------------------------------------------------------- render

def _brewing_text(brewing):
    if not brewing:
        return "—"
    tile = tile_of(brewing["uid"])
    empty = _empty_holes(brewing)
    need = " ".join(f"{COLOUR_EMOJI[c]}×{n}"
                    for c, n in empty.items() if n) or "full"
    return f"{tile['name']} {tile['vp']}VP (needs {need})"


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🧪 <b>Potion Explosion lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Potion Explosion, add NPCs if you "
                "like, then ▶️ Start game — or open the Mini App "
                "below.")
    lines = [f"🧪 <b>Potion Explosion</b> — 🎖️ {g['skill_supply']} "
             f"skill tokens left"
             + (" · 🔔 final round!" if g["final_round"] else "")]
    if g["phase"] == "draft":
        lines.append("Draft row: " + " · ".join(
            tile_label(uid) for uid in g["draft_row"]))
    else:
        for t, track in enumerate(g["tracks"]):
            lines.append(f"Track {t + 1}: "
                         + _marbles_text(track) + " ⬆️")
    totals = scores(g)
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        done = ", ".join(
            tile_of(c["uid"])["name"] + (" (used)" if c["used"]
                                          else "")
            for c in p["completed"]) or "—"
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐ {totals[i]} · "
            f"🎖️{p['skills']} 🆘{p['helps']} · "
            f"pool {_marbles_text(p['pool'])}\n"
            f"   🔥 {_brewing_text(p['brewing'][0])} · "
            f"{_brewing_text(p['brewing'][1])}\n"
            f"   ✅ {done}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: everything in Potion Explosion is public
    except deck and tank order (only counts are sent)."""
    totals = scores(g) if g["players"] else []
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")),
            "brewing": [({"uid": b["uid"],
                          "filled": list(b["filled"])}
                         if b else None) for b in p["brewing"]],
            "completed": [dict(c) for c in p["completed"]],
            "pool": list(p["pool"]), "skills": p["skills"],
            "helps": p["helps"], "score": totals[i],
        })
    visible = set(g["draft_row"])
    for p in g["players"]:
        visible.update(b["uid"] for b in p["brewing"] if b)
        visible.update(c["uid"] for c in p["completed"])
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "step": g["step"], "current": g["current"],
        "actor": actor_index(g), "starter": g["starter"],
        "max_players": MAX_PLAYERS, "types": list(g["types"]),
        "deck_count": len(g["deck"]),
        "draft_row": list(g["draft_row"]),
        "tracks": [list(track) for track in g["tracks"]],
        "tank_counts": {c: g["tank"].count(c) for c in COLOURS},
        "hand": list(g["hand"]),
        "power": (dict(g["power"]) if g["power"] else None),
        "help_used": g["help_used"],
        "skill_supply": g["skill_supply"],
        "final_round": g["final_round"],
        "players": players,
        "potions": {str(uid): tile_of(uid) for uid in visible},
        "pending_options": pending_options(g),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _needs(g, idx):
    """{colour: empty holes} across both burners."""
    needs = {c: 0 for c in COLOURS}
    for brewing in g["players"][idx]["brewing"]:
        if brewing:
            for colour, n in _empty_holes(brewing).items():
                needs[colour] += n
    return needs


def _npc_draft(g, idx, rng):
    needs = _needs(g, idx)
    best, best_value = None, None
    for uid in g["draft_row"]:
        tile = tile_of(uid)
        overlap = sum(min(n, needs[c])
                      for c, n in tile["recipe"].items())
        value = tile["vp"] / tile["holes"] + 0.15 * overlap \
            + rng.random() * 0.05
        if best_value is None or value > best_value:
            best, best_value = uid, value
    return f"draft_{best}"


def _npc_pick(g, idx, rng):
    needs = _needs(g, idx)
    pool = g["players"][idx]["pool"]
    best, best_value = None, None
    for t, track in enumerate(g["tracks"]):
        for pos in range(min(len(track), TRACK_SIZE - 1)):
            probe = list(track)
            taken, exploded = explode(probe, pos)
            gained = taken + exploded
            value = 0.0
            for colour in gained:
                value += 2.0 if needs[colour] else 0.4
                if needs[colour]:
                    needs[colour] -= 1
            if len(gained) > POOL_MAX - len(pool) + sum(
                    1 for c in gained if needs[c]):
                value -= 0.3
            value += rng.random() * 0.1
            needs = _needs(g, idx)
            if best_value is None or value > best_value:
                best, best_value = f"marble_{t}_{pos}", value
    return best


def _npc_drink(g, idx, rng):
    """Drink a potion when it clearly helps; else None."""
    p = g["players"][idx]
    needs = _needs(g, idx)
    for c in p["completed"]:
        if c["used"]:
            continue
        kind = tile_of(c["uid"])["type"]
        useful = False
        if kind in ("abyssal", "balm", "magnetical", "wisdom"):
            useful = any(needs.values())
        elif kind == "elixir":
            useful = any(o["pool"] for i, o in
                         enumerate(g["players"]) if i != idx) \
                and any(needs.values())
        elif kind == "prismatic":
            useful = bool(p["pool"]) and any(
                b and sum(_empty_holes(b).values())
                for b in p["brewing"])
        elif kind == "sands":
            useful = any(o["used"] and o["uid"] != c["uid"]
                         for o in p["completed"])
        elif kind == "filter":
            useful = False  # NPCs keep it; discarding is subtle
        if useful and _power_has_targets(g, idx, kind):
            return f"drink_{c['uid']}"
    return None


def _npc_allocate(g, idx, rng):
    p = g["players"][idx]
    opts = _alloc_options(g, idx)
    # Fill holes first, preferring the potion closest to done.
    hole_opts = [o for o in opts
                 if o["id"].rsplit("_", 1)[1] in ("0", "1")]
    if hole_opts:
        def closeness(opt):
            burner = int(opt["id"].rsplit("_", 1)[1])
            brewing = p["brewing"][burner]
            return len(brewing["filled"]) / tile_of(
                brewing["uid"])["holes"]
        return max(hole_opts, key=closeness)["id"]
    needs = _needs(g, idx)
    for opt in opts:
        colour = opt["id"].split("_")[1]
        if opt["id"].endswith("_pool") and needs[colour]:
            return opt["id"]
    pool_opts = [o for o in opts if o["id"].endswith("_pool")]
    if pool_opts and rng.random() < 0.5:
        return pool_opts[0]["id"]
    return opts[0]["id"] if opts else None


def _npc_power(g, idx, rng):
    needs = _needs(g, idx)
    opts = _power_options(g, idx)
    kind = g["power"]["type"]
    non_confirm = [o for o in opts if o["id"] != "power_confirm"]
    if kind == "abyssal":
        for opt in non_confirm:
            t = int(opt["id"].split("_")[1])
            if needs[g["tracks"][t][0]]:
                return opt["id"]
        return "power_confirm"
    if kind == "prismatic":
        return non_confirm[0]["id"] if non_confirm \
            else "power_confirm"
    if kind == "wisdom":
        best = max(non_confirm, key=lambda o: (
            needs[g["tracks"][int(o["id"].split("_")[1])]
                  [int(o["id"].split("_")[2])]] > 0,
            rng.random()))
        return best["id"]
    if kind == "balm":
        def value(opt):
            t, pos = (int(x) for x in opt["id"].split("_")[1:])
            track = g["tracks"][t]
            end = pos
            while end + 1 < len(track) and track[end + 1] == track[pos]:
                end += 1
            return (2.0 if needs[track[pos]] else 0.4) \
                * (end - pos + 1)
        return max(non_confirm, key=value)["id"]
    if kind == "magnetical":
        def value(opt):
            t, pos = (int(x) for x in opt["id"].split("_")[1:])
            return sum(2.0 if needs[c] else 0.4
                       for c in g["tracks"][t][pos:pos + 2])
        return max(non_confirm, key=value)["id"]
    if kind == "elixir":
        return max(non_confirm, key=lambda o: len(
            g["players"][int(o["id"].split("_")[1])]["pool"]))["id"]
    return non_confirm[0]["id"] if non_confirm else "power_confirm"


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    if g["phase"] == "draft":
        return _npc_draft(g, idx, rng)
    if g["step"] in ("pick", "finish"):
        drink = _npc_drink(g, idx, rng)
        if drink:
            return drink
        if g["step"] == "finish":
            return "endturn"
        return _npc_pick(g, idx, rng)
    if g["step"] == "allocate":
        return _npc_allocate(g, idx, rng)
    if g["step"] == "power":
        return _npc_power(g, idx, rng)
    if g["step"] == "help":
        return "help_cancel"
    opts = [o for o in pending_options(g) if o.get("enabled", True)]
    return opts[0]["id"] if opts else None


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act
    or the game ends.

    Replay ticks (as Point Salad): when on_step is given it is
    called with the game once before the first NPC decision, then
    after each distinct decision - a draft pick, a drink, a marble
    pick, each allocation, each power choice - so the Mini App can
    tick through the turn.  on_step must not mutate the game."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] in ("draft", "play"):
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 10000:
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
    "🧪 <b>Potion Explosion</b> (2-4 players) — pick marbles from "
    "the dispenser, make them explode, and brew potions.\n"
    "• Setup: 6 of the 8 potion types are in play. Snake-draft 2 "
    "starting potions from a face-up row of 5.\n"
    "• Your turn: drink any of your completed potions (each "
    "once), optionally ask for a <b>Little Help</b> (-2 VP, take "
    "1 marble, no explosion), then <b>pick 1 marble</b> from the "
    "5 tracks (the topmost marble of each track cannot be taken). "
    "If the marbles above and below the gap match, they explode "
    "with their connected groups — and chain!\n"
    "• Place your marbles on matching holes; leftovers go to "
    "your pool (max 3), the rest return to the tank. Completed "
    "potions flip over ready to drink; draw replacements for "
    "empty burners at the end of your turn.\n"
    "• 🎖️ Skill tokens (+4 VP): earn one for your 3rd potion of "
    "one type and one for your 5th different type. There are "
    "players + 2 tokens; when they run out, finish the round.\n"
    "• Powers: 🌊 Abyssal Draft bottom row · 🧲 Magnetical "
    "Attraction adjacent pair · 💘 Elixir of Blind Love steal a "
    "pool · 🦉 Potion of Wisdom any marble · 🌈 Prismatic Joy "
    "pool marbles anywhere · ⏳ Sands of Time reactivate · 🍯 "
    "Balm of Uttermost Stickiness same-colour run · 🌋 Filter of "
    "Lavamancing discard a colour.\n"
    "• Highest score wins: potion VP + 4 per skill token - 2 "
    "per Little Help.\n"
    "Commands: /potionexplosion /potionexplosion_join "
    "/potionexplosion_join_npc /potionexplosion_start "
    "/potionexplosion_act &lt;action&gt; /potionexplosion_cancel "
    "/potionexplosion_rules /potionexplosion_rematch — or tap "
    "the board in the Mini App."
)
