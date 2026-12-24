"""Harvest (Keymaster/Trevor Benjamin, 2017) engine - BGA rules adaptation.

1-4 players, 4 rounds. Each round: (1) sunrise pick in lowest-to-highest
sunrise order (swap your sunrise tile with one from display, trigger sunrise
abilities) then (2) in sunrise order place wheelbarrows one at a time onto
action spaces and resolve actions. End of round: retrieve wheelbarrows, reduce
workshop building costs and discard lowest, refresh farmer's market row, advance
round marker. After round 4 score buildings/end-game effects, unharvested crops,
blueberry bushes, and coins.

This is a compact, faithful implementation of the public BGA help rules:
- General Store: gain 1 fertilizer (max 9), fill water bucket for 1 coin,
  buy seeds (wheat 1, strawberry 2, blueberry bush 3, pumpkin 4 coins).
- The Fields (cost scales by round for 3-action slot; 1-action slot gives a
  water or fertilizer bonus): Plant (pay fertilizer per crop: wheat 1,
  strawberry 2, pumpkin 3, blueberry bush 2), Tend (pay water: wheat 1,
  strawberry 2, blueberry bush 1; add duplicate crop tiles / blueberry to bush),
  Harvest (remove ALL crops: +1 coin per unique crop type; wheat +1pt/+1fert each;
  strawberry +1pt each; pumpkin +6pt each; blueberry +4pt each but bush remains).
- Workshop: upgrade bucket (+1 capacity step, no water gain) for 1 coin; clear
  a forest for 2 coins and roll forest die for a one-off reward; build a building
  by paying its cost (place on any 2x2 without forest/building; crops there
  discarded without harvest).
- Farmer's Market: take the shown tile action (simplified to coin/point/resource
  bonuses in this implementation).
- Trading Post (pay 1 seed OR 2 fertilizer OR 3 water): mimic a Fields action
  (ignoring normal field costs), mimic Forest Clearing (no cost, no die), or
  upgrade a seed (+1 coin, wheat->strawberry->blueberry bush->pumpkin).

Solo is supported with Mayor Gairy, the Interrupting Cow automa
(FB-0271/FB-0272, solo rulebook in assets/harvest/solo-rulebook.pdf):
Gairy is dealt his own sunrise tile each round (not choosable), takes
turns interleaved with the player in sunrise order, and on each turn
reveals 2 Gairy tiles (8 in the deck, sunriseGairy.jpg) placing a
wheelbarrow to block that section's highest/lowest/leftmost/rightmost
open action space — 6 wheelbarrows in solo. A section with no open
space draws a replacement tile; visiting the Workshop also reveals a
building. The solo score is compared to the rulebook bands.
"""
from __future__ import annotations

import random

MIN_PLAYERS = 1
MAX_PLAYERS = 4
ROUNDS = 4
WHEELBARROWS = 3
MAX_FERTILIZER = 9
WIN_SOLO_BANDS = [
    (75, "The G.O.A.T."),
    (65, "Legendairy"),
    (55, "Out Standing In Your Field"),
    (45, "Jolly Rancher"),
    (35, "Kindergardener"),
    (0, "Udderly Disappointing"),
]

SEEDS = ("wheat", "strawberry", "blueberry_bush", "pumpkin")
SEED_COST = {"wheat": 1, "strawberry": 2, "blueberry_bush": 3, "pumpkin": 4}
SEED_EMOJI = {"wheat": "🌾", "strawberry": "🍓", "blueberry_bush": "🫐", "pumpkin": "🎃"}
PLANT_FERT = {"wheat": 1, "strawberry": 2, "pumpkin": 3, "blueberry_bush": 2}
TEND_WATER = {"wheat": 1, "strawberry": 2, "blueberry_bush": 1}

HARVEST_PTS = {"wheat": 1, "strawberry": 1, "pumpkin": 6, "blueberry": 4}
HARVEST_FERT = {"wheat": 1, "strawberry": 0, "pumpkin": 0, "blueberry": 0}

# FB-0268: the real farm board is 6x6 printed squares (BGA
# .hrv-x0..x5/.hrv-y0..y5), minus the 2x2 farmhouse corner at the
# bottom left. Forest/building tiles occupy a full 2x2 footprint in
# the engine too, so a 3x1 wheat can never overlap another tile.
PLOT_ROWS = 6
PLOT_COLS = 6
# FB-0276: setup places 6 building tiles face-down (forest side)
# on the farm board, covering the field spaces as in Annalisa's
# photo: the whole right-hand 4x6, leaving the brown 2x4 fields
# (top left) and the 2x2 farmhouse corner (bottom left) open.
START_FORESTS = [(0, 2), (0, 4), (2, 2), (2, 4), (4, 2), (4, 4)]
HOUSE_CELLS = [(4, 0), (4, 1), (5, 0), (5, 1)]

SUNRISE_TILES = [
    {"id": 1, "value": 1, "ability": {"coins": 1}, "label": "+1 coin"},
    {"id": 2, "value": 2, "ability": {"fertilizer": 1}, "label": "+1 fertilizer"},
    {"id": 3, "value": 3, "ability": {"water": 1}, "label": "+1 water"},
    {"id": 4, "value": 4, "ability": {"coins": 2}, "label": "+2 coins"},
    {"id": 5, "value": 5, "ability": {"seed": "wheat"}, "label": "+1 wheat seed"},
    {"id": 6, "value": 6, "ability": {"fertilizer": 2}, "label": "+2 fertilizer"},
    {"id": 7, "value": 7, "ability": {"water": 2}, "label": "+2 water"},
    {"id": 8, "value": 8, "ability": {"seed": "strawberry"}, "label": "+1 strawberry seed"},
    {"id": 9, "value": 9, "ability": {"coins": 1, "fertilizer": 1}, "label": "+1 coin +1 fert"},
    {"id": 10, "value": 10, "ability": {"seed": "any"}, "label": "+1 any seed"},
]

# FB-0271: the 8 Mayor Gairy tiles (bottom of sunriseGairy.jpg,
# 5x4 sheet: art 12-19). On Gairy's turn he reveals tiles and blocks
# an action space in that section: up = highest-value open space,
# down = lowest, left/right = leftmost/rightmost (core rulebook
# p.13, solo rulebook assets/harvest/solo-rulebook.pdf).
GAIRY_TILES = [
    {"id": "g_fields_up", "section": "fields", "arrow": "up",
     "art": 12, "label": "The Fields \u2191"},
    {"id": "g_fields_down", "section": "fields", "arrow": "down",
     "art": 13, "label": "The Fields \u2193"},
    {"id": "g_store_up1", "section": "general_store", "arrow": "up",
     "art": 14, "label": "General Store \u2191"},
    {"id": "g_store_up2", "section": "general_store", "arrow": "up",
     "art": 15, "label": "General Store \u2191"},
    {"id": "g_market_left", "section": "market", "arrow": "left",
     "art": 16, "label": "Farmer's Market \u2190"},
    {"id": "g_market_right", "section": "market", "arrow": "right",
     "art": 17, "label": "Farmer's Market \u2192"},
    {"id": "g_workshop_up", "section": "workshop", "arrow": "up",
     "art": 18, "label": "The Workshop \u2191"},
    {"id": "g_workshop_down", "section": "workshop", "arrow": "down",
     "art": 19, "label": "The Workshop \u2193"},
]
GAIRY_WHEELBARROWS = 6   # solo: 2 unused colours x 3
GAIRY_TILES_PER_TURN = 2  # solo reveals two tiles per Gairy turn

# FB-0249: "art" is the tile's index in the real BGA sheets
# (sources/harvest/bga/img/buildings.jpg, 10x4; marketTiles.jpg,
# 10x6), copied to assets/harvest/images/harvest-*.jpg. Building
# names match the printed tile names.
BUILDINGS = [
    {"id": "b_silo", "name": "Silo", "art": 10, "cost": 4, "vp": 5, "end": {"per": "wheat", "pts": 1}, "desc": "5 VP +1 VP per unharvested wheat"},
    {"id": "b_jam", "name": "Bakery", "art": 27, "cost": 4, "vp": 4, "end": {"per": "strawberry", "pts": 1}, "desc": "4 VP +1 VP per unharvested strawberry"},
    {"id": "b_patch", "name": "Garden Beds", "art": 26, "cost": 5, "vp": 6, "end": {"per": "pumpkin", "pts": 2}, "desc": "6 VP +2 VP per unharvested pumpkin"},
    {"id": "b_berry", "name": "Barn", "art": 7, "cost": 5, "vp": 5, "end": {"per": "blueberry_bush", "pts": 2}, "desc": "5 VP +2 VP per blueberry bush"},
    {"id": "b_well", "name": "Well", "art": 13, "cost": 3, "vp": 3, "end": {"per": "forest_cleared", "pts": 1}, "desc": "3 VP +1 VP per cleared forest"},
    {"id": "b_market", "name": "Mercantile", "art": 3, "cost": 3, "vp": 2, "end": {"per": "coin", "pts": 0}, "desc": "2 VP +1 VP per 3 coins (end)"},
    {"id": "b_green", "name": "Greenhouse", "art": 6, "cost": 6, "vp": 8, "end": {"per": "crop_types", "pts": 2}, "desc": "8 VP +2 VP per crop type present"},
    {"id": "b_coop", "name": "Longhouse", "art": 21, "cost": 2, "vp": 2, "end": {"per": "none", "pts": 0}, "desc": "2 VP"},
]

MARKET_TILES = [
    {"id": "m1", "art": 7, "label": "+2 coins", "effect": {"coins": 2}},
    {"id": "m2", "art": 16, "label": "+2 fertilizer", "effect": {"fertilizer": 2}},
    {"id": "m3", "art": 10, "label": "+2 water", "effect": {"water": 2}},
    {"id": "m4", "art": 14, "label": "+1 pumpkin seed", "effect": {"seed": "pumpkin"}},
    {"id": "m5", "art": 4, "label": "+1 any seed +1 coin", "effect": {"seed": "any", "coins": 1}},
    {"id": "m6", "art": 50, "label": "+1 wheat +1 strawberry seed", "effect": {"seeds": ["wheat", "strawberry"]}},
    {"id": "m7", "art": 2, "label": "+3 coins", "effect": {"coins": 3}},
    {"id": "m8", "art": 0, "label": "+1 blueberry bush seed", "effect": {"seed": "blueberry_bush"}},
]

# FB-0269: the forest die has 6 faces — fertilizer x2, coin x2,
# strawberry seed x1, wheat seed x1 (icons.png).
FOREST_DIE = [
    {"fertilizer": 1}, {"fertilizer": 1},
    {"coins": 1}, {"coins": 1},
    {"seed": "strawberry"}, {"seed": "wheat"},
]

# FB-0233..FB-0236: character cards (sources/harvest/bga/img/chars.jpg,
# 8 cards left-to-right; names/abilities from the BGA characters module).
# Dealt distinct at start; abilities implemented in the helpers below.
CHARACTERS = {
    1: {"name": "Mick the Badger", "ability": "Savvy Supervisor",
        "text": "Extra Field Action any time you take Field Actions (once per turn)."},
    2: {"name": "Floyd the Beaver", "ability": "Ace Architect",
        "text": "Never pay coin costs to build Buildings."},
    3: {"name": "Leland the Frog", "ability": "Water Wrangler",
        "text": "Bucket starts on the 6 space instead of the 3 space."},
    4: {"name": "Remi the Deer", "ability": "Gregarious Gatherer",
        "text": "Gain the non-coin Sunrise benefit again (or +1 coin)."},
    5: {"name": "Rose the Woodpecker", "ability": "Humble Handybird",
        "text": "At sunrise: clear land (no die), upgrade bucket, or build."},
    6: {"name": "River the Fox", "ability": "Mischievous Merchant",
        "text": "Pay coin costs with fertilizer/water/coins in any mix."},
    7: {"name": "Jaime the Bunny", "ability": "Hasty Herald",
        "text": "Extra wheelbarrow; sunrise tiles give 1 fewer coin."},
    8: {"name": "Penny the Pig", "ability": "Curious Cultivator",
        "text": "All crops cost 1 fewer fertilizer to plant (min 0)."},
}

def _char(p):
    return p.get("character")

def _wheelbarrows(p):
    return WHEELBARROWS + (1 if _char(p) == 7 else 0)  # Jaime

def _plant_fert(p, crop):
    cost = PLANT_FERT[crop]
    if _char(p) == 8:  # Penny
        cost = max(0, cost - 1)
    return cost

def _building_cost(p, b):
    return 0 if _char(p) == 2 else b.get("cost", 99)  # Floyd

def _can_pay_coins(p, cost):
    if _char(p) == 6:  # River: any mix of coins/fertilizer/water
        return p["coins"] + p["fertilizer"] + p["water"] >= cost
    return p["coins"] >= cost

def _pay_coins(p, cost):
    """Pay a coin cost; River may substitute fertilizer then water
    (coins first, so resources are only spent when coins run out)."""
    if not _can_pay_coins(p, cost):
        return False
    pay = min(p["coins"], cost)
    p["coins"] -= pay
    cost -= pay
    if cost and _char(p) == 6:
        pay = min(p["fertilizer"], cost)
        p["fertilizer"] -= pay
        cost -= pay
        pay = min(p["water"], cost)
        p["water"] -= pay
        cost -= pay
    return cost == 0

def _empty_plot():
    return {"kind": "empty"}

def _crop_tile(crop, tended=False, blueberry=False, anchor=True):
    return {"kind": "crop", "crop": crop, "tended": tended,
            "has_blueberry": blueberry, "anchor": anchor}

# FB-0265/FB-0270: crop footprints on the personal board, as
# (rows, cols) — wheat 3 vertical x 1 horizontal (BGA shape 10/11),
# blueberry bush 1 vertical x 2 horizontal (shape 30/31, the bush
# tile in icons.png), pumpkin 2x2 (shape 40-43), strawberry 1x1.
# A crop can only be planted where its whole footprint is empty,
# never overlapping another tile. Only the anchor square counts
# as the crop for harvest/scoring/tending.
CROP_SHAPE = {"wheat": (3, 1), "blueberry_bush": (1, 2),
              "pumpkin": (2, 2)}

def _crop_shape(crop):
    return CROP_SHAPE.get(crop, (1, 1))

def _can_plant_at(p, crop, r, c):
    h, w = _crop_shape(crop)
    if r < 0 or c < 0 or r + h > PLOT_ROWS or c + w > PLOT_COLS:
        return False
    if r + h > len(p["board"]) or c + w > len(p["board"][0]):
        return False
    return all(p["board"][rr][cc].get("kind") == "empty"
               for rr in range(r, r + h) for cc in range(c, c + w))

def _place_crop(p, crop, r, c, tended=False):
    h, w = _crop_shape(crop)
    for rr in range(r, r + h):
        for cc in range(c, c + w):
            p["board"][rr][cc] = _crop_tile(
                crop, tended=tended, anchor=(rr == r and cc == c))

def _find_crop_spot(p, crop):
    for r in range(PLOT_ROWS):
        for c in range(PLOT_COLS):
            if _can_plant_at(p, crop, r, c):
                return (r, c)
    return None

def _is_crop_anchor(cell):
    return cell.get("kind") == "crop" and cell.get("anchor", True)

def _place_forest(board, r, c):
    for rr in (r, r + 1):
        for cc in (c, c + 1):
            board[rr][cc] = {"kind": "forest", "anchor": (rr == r and cc == c)}

def _new_board():
    board = [[_empty_plot() for _ in range(PLOT_COLS)] for _ in range(PLOT_ROWS)]
    for r, c in HOUSE_CELLS:
        board[r][c] = {"kind": "house"}
    for r, c in START_FORESTS:
        _place_forest(board, r, c)
    return board

def _ensure_board(p):
    """Pad a pre-FB-0268 4x4 board onto the 6x6 printed board
    (it was drawn on columns 1-4, rows 0-3)."""
    b = p.get("board") or []
    if len(b) == PLOT_ROWS and b and len(b[0]) == PLOT_COLS:
        return
    board = [[_empty_plot() for _ in range(PLOT_COLS)]
             for _ in range(PLOT_ROWS)]
    for r, c in HOUSE_CELLS:
        board[r][c] = {"kind": "house"}
    for r, row in enumerate(b[:PLOT_ROWS]):
        for c, cell in enumerate(row[:PLOT_COLS - 1]):
            board[r][c + 1] = cell
    p["board"] = board

def _clear_forest_at(p, r, c):
    """Clear the whole 2x2 forest tile containing (r, c)."""
    board = p["board"]
    for ar in range(max(0, r - 1), min(PLOT_ROWS - 1, r + 1)):
        for ac in range(max(0, c - 1), min(PLOT_COLS - 1, c + 1)):
            cell = board[ar][ac]
            if cell.get("kind") == "forest" and cell.get("anchor", True):
                for rr in (ar, ar + 1):
                    for cc in (ac, ac + 1):
                        if board[rr][cc].get("kind") == "forest":
                            board[rr][cc] = _empty_plot()
                return True
    if board[r][c].get("kind") == "forest":  # legacy single cell
        board[r][c] = _empty_plot()
        return True
    return False

def new_player(user_id, name):
    return {
        "user_id": user_id,
        "name": name,
        "sunrise": None,
        "wheelbarrows_left": WHEELBARROWS,
        "coins": 2,
        "fertilizer": 1,
        "water": 0,
        "bucket_cap": 3,
        "seeds": {k: 0 for k in SEEDS},
        "board": _new_board(),
        "buildings": [],
        "vp_tokens": 0,
        "forests_cleared": 0,
        "character": None,
        "farmhouse": None,
        "character_choices": [],
        "farmhouse_choices": [],
    }

def ensure_characters(g, rng=None):
    """Legacy games only: fill in a random distinct character for
    anyone seated without one. FB-0276 supersedes FB-0273's lobby
    deal — at setup each player is dealt 2 character cards and
    chooses 1, so nothing is dealt in the lobby any more and this
    must not pre-empt that choice."""
    if g.get("phase") in ("lobby", "setup"):
        return g
    rng = rng or random.Random()
    taken = {p.get("character") for p in g.get("players", [])}
    taken.discard(None)
    free = [c for c in CHARACTERS if c not in taken]
    rng.shuffle(free)
    for p in g.get("players", []):
        if p.get("character") not in CHARACTERS and free:
            p["character"] = free.pop()
    return g

def _seed_deck(rng):
    tiles = list(SUNRISE_TILES)
    rng.shuffle(tiles)
    return tiles

def _market_deck(rng):
    tiles = list(MARKET_TILES)
    rng.shuffle(tiles)
    return tiles

def _fill_market(g, rng=None):
    rng = rng or random.Random()
    g.setdefault("market_row", [])
    while len(g["market_row"]) < 2:
        if not g.get("market_deck"):
            g["market_deck"] = _market_deck(rng)
        g["market_row"].append(g["market_deck"].pop())

def _building_market(rng):
    b = [dict(x) for x in BUILDINGS]
    rng.shuffle(b)

    return b

def new_game(chat_id, creator_id, creator_name, rng=None):
    rng = rng or random.Random()
    g = {
        "chat_id": chat_id,
        "phase": "lobby",
        "created_by": creator_id,
        "players": [new_player(creator_id, creator_name)],
        "round": 1,
        "turn_index": 0,
        "turn_order": [],
        "sunrise_display": [],
        "sunrise_deck": [],
        "market_row": [],
        "market_deck": [],
        "workshop": [],
        "pending": None,
        "events": [],
        "winner": None,
    }
    # FB-0276: no character in the lobby — characters are dealt
    # (2 each, choose 1) when the game starts.
    return g

def start_game(g, rng=None):
    rng = rng or random.Random()
    if len(g["players"]) < MIN_PLAYERS:
        return "Need at least 1 player."
    if len(g["players"]) > MAX_PLAYERS:
        return "Too many players."
    g["sunrise_deck"] = _seed_deck(rng)
    g["market_deck"] = _market_deck(rng)
    g["market_row"] = []
    _fill_market(g, rng)
    g["occupancy"] = {}
    g["workshop"] = _building_market(rng)
    # FB-0276 setup (rulebook): shuffle the Character Cards and
    # Farmhouse Tiles separately and deal each player 2 of each;
    # each player selects 1 character and 1 farmhouse to use and
    # returns the others to the box. The character then sits next
    # to their farm board and the farmhouse tile in its space on
    # the board (50-point side down). Each player also takes 6
    # building tiles face-down (forest side) covering the field
    # spaces as shown — that is the fresh board (_new_board,
    # START_FORESTS). Choices are made in seat order (pending
    # setup_character, then setup_farmhouse) before round 1.
    characters = list(CHARACTERS)
    rng.shuffle(characters)
    farmhouses = list(range(1, 9))
    rng.shuffle(farmhouses)
    for p in g["players"]:
        p["board"] = _new_board()
        p["buildings"] = []
        p["forests_cleared"] = 0
        p["character"] = None
        p["farmhouse"] = None
        p["character_choices"] = [characters.pop(), characters.pop()]
        p["farmhouse_choices"] = [farmhouses.pop(), farmhouses.pop()]
        p["bucket_cap"] = 3
        p["sunrise"] = None
    g["round"] = 1
    g["phase"] = "setup"
    g["turn_order"] = list(range(len(g["players"])))
    g["turn_index"] = 0
    g["pending"] = {"kind": "setup_character", "player": 0}
    g["events"].append(
        "🎴 Setup: each player was dealt 2 character cards and 2 "
        "farmhouse tiles — choose 1 of each. 6 building tiles lie "
        "face-down (forest side) on every farm board.")
    return None

def _begin_round_one(g, rng):
    """Setup choices are all made: deal sunrise tiles (character
    effects like Leland's bucket / Jaime's wheelbarrows now known),
    set up Mayor Gairy for solo, and open round 1 sunrise."""
    for p in g["players"]:
        if p["character"] == 3:  # Leland: bucket starts at 6
            p["bucket_cap"] = 6
        p["sunrise"] = g["sunrise_deck"].pop()
        p["wheelbarrows_left"] = _wheelbarrows(p)
        ch = CHARACTERS[p["character"]]
        g["events"].append(f"🎴 {p['name']} is {ch['name']} ({ch['ability']}).")
    # FB-0271: solo games get Mayor Gairy as the automa opponent.
    if len(g["players"]) == 1:
        deck = [dict(t) for t in GAIRY_TILES]
        rng.shuffle(deck)
        g["gairy"] = {"sunrise": None,
                      "wheelbarrows_left": GAIRY_WHEELBARROWS,
                      "deck": deck, "revealed": [], "blocked": []}
        g["events"].append("\U0001f42e Solo game: Mayor Gairy, the "
                           "Interrupting Cow, will block action spaces.")
    else:
        g["gairy"] = None
    g["pending"] = None
    g["round"] = 1
    g["phase"] = "sunrise"
    _setup_sunrise_display(g, rng)
    _set_sunrise_order(g)
    g["events"].append("🌅 Harvest begins! Round 1: pick sunrise tiles.")
    _auto_advance(g, rng)
    return None

def _setup_sunrise_display(g, rng=None):
    rng = rng or random.Random()
    n = max(2, len(g["players"]) + 1)
    g["sunrise_display"] = []
    held = {p.get("sunrise", {}).get("id") for p in g["players"]}
    gairy = g.get("gairy")
    if gairy is not None:
        # Sunset: Gairy's old sunrise tile shuffles back into the
        # deck; he is dealt a fresh one, placed next to his card —
        # it is not part of the display and cannot be chosen.
        if gairy.get("sunrise"):
            g["sunrise_deck"].append(gairy["sunrise"])
            rng.shuffle(g["sunrise_deck"])
            gairy["sunrise"] = None
        if not g["sunrise_deck"]:
            g["sunrise_deck"] = [dict(t) for t in SUNRISE_TILES
                                 if t["id"] not in held]
            rng.shuffle(g["sunrise_deck"])
        if g["sunrise_deck"]:
            gairy["sunrise"] = g["sunrise_deck"].pop()
            held.add(gairy["sunrise"]["id"])
            g["events"].append(
                f"\U0001f42e Mayor Gairy's sunrise tile: "
                f"{gairy['sunrise']['value']}.")
    for _ in range(n):
        if not g["sunrise_deck"]:
            g["sunrise_deck"] = [dict(t) for t in SUNRISE_TILES
                                 if t["id"] not in held]
            rng.shuffle(g["sunrise_deck"])
        if g["sunrise_deck"]:
            tile = g["sunrise_deck"].pop()
            g["sunrise_display"].append(tile)
            held.add(tile["id"])

def _set_sunrise_order(g):

    order = list(range(len(g["players"])))
    order.sort(key=lambda i: (g["players"][i]["sunrise"]["value"] if g["players"][i]["sunrise"] else 99, i))
    g["turn_order"] = order
    g["turn_index"] = 0

def _set_placement_order(g):

    order = list(range(len(g["players"])))
    order.sort(key=lambda i: (g["players"][i]["sunrise"]["value"], i))
    g["turn_order"] = order
    g["turn_index"] = 0

def current_player(g):
    if g.get("phase") not in ("setup", "sunrise", "placement", "pending"):
        return None
    if not g.get("turn_order"):
        return None
    if g["turn_index"] >= len(g["turn_order"]):
        return None
    return g["players"][g["turn_order"][g["turn_index"]]]

def _apply_effect(p, effect, g=None):

    if not effect:
        return []
    ev = []
    if "coins" in effect:
        p["coins"] += effect["coins"]
        ev.append(f"+{effect['coins']} coin")
    if "fertilizer" in effect:
        p["fertilizer"] = min(MAX_FERTILIZER, p["fertilizer"] + effect["fertilizer"])
        ev.append(f"+{effect['fertilizer']} fert")
    if "water" in effect:
        p["water"] = min(p["bucket_cap"], p["water"] + effect["water"])
        ev.append(f"+{effect['water']} water")
    if "seed" in effect:
        s = effect["seed"]
        if s == "any":

            s = "wheat"
            ev.append("+1 wheat seed (default)")
        else:
            ev.append(f"+1 {s.replace('_',' ')} seed")
        p["seeds"][s] += 1
    if "seeds" in effect:
        for s in effect["seeds"]:
            p["seeds"][s] += 1
            ev.append(f"+1 {s.replace('_',' ')} seed")
    if "vp" in effect:
        p["vp_tokens"] += effect["vp"]
        ev.append(f"+{effect['vp']} VP")
    return ev

def sunrise_options(g, player_index):
    if g.get("phase") != "sunrise":
        return []
    cur = current_player(g)
    if cur is None:
        return []
    if g["turn_order"][g["turn_index"]] != player_index:
        return []
    opts = []
    for i, t in enumerate(g.get("sunrise_display", [])):
        opts.append({"index": i, "value": t["value"], "label": t.get("label", ""), "id": t["id"]})
    return opts

# FB-0255/FB-0267: farmhouse tile sunrise effects, as interpreted
# by Annalisa from the icons (first row of icons.png). Applied at
# every sunrise; the ones needing a choice become a pending action
# that resumes the sunrise order afterwards.
FARMHOUSE_EFFECTS = {
    1: "remove a forest tile, reveal its building into the workshop",  # axes
    2: "bucket capacity +1 (water unchanged)",       # bucket + arrow
    3: "+2 coins",                                   # two acorns
    4: "build from the workshop at row cost (3/2/1) or +1 coin",  # tools/acorn
    5: "roll the forest die twice",                  # two dice
    6: "gain a wheat seed, then upgrade a seed",     # wheat + seed arrow
    7: "pay 1 coin for +1 water, or +2 fertilizer",  # bucket + fertilizer
    8: "one field action (plant, tend, or harvest)",  # farmhouse
}
# Workshop row costs for farmhouse 4, by display position.
FH_ROW_COSTS = [3, 2, 1, 1]

def _roll_forest_die(g, p, rng):
    reward = rng.choice(FOREST_DIE)
    return _apply_effect(p, reward, g)

def _apply_farmhouse(g, p, rng=None):
    """Auto effects only; returns a pending kind for choice effects
    (4, 6, 7, 8), else None. Events are appended to g."""
    rng = rng or random.Random()
    fh = p.get("farmhouse")
    if not fh:
        return None
    _ensure_board(p)
    ev = []
    if fh == 1:
        cleared = False
        for r in range(PLOT_ROWS):
            for c in range(PLOT_COLS):
                cell = p["board"][r][c]
                if cell.get("kind") == "forest" and cell.get("anchor", True):
                    _clear_forest_at(p, r, c)
                    p["forests_cleared"] = p.get("forests_cleared", 0) + 1
                    cleared = True
                    break
            if cleared:
                break
        if cleared:
            # Reveal the face-down building into the workshop display.
            if len(g.get("workshop", [])) > 4:
                revealed = g["workshop"].pop()
                g["workshop"].insert(0, revealed)
                ev.append(f"revealed {revealed['name']} into the workshop")
            ev.append("removed a forest tile (farmhouse)")
        else:
            ev.append("farmhouse: no forest to remove")
    elif fh == 2:
        if p["bucket_cap"] < 9:
            p["bucket_cap"] += 1
        ev.append(f"bucket capacity {p['bucket_cap']} (farmhouse)")
    elif fh == 3:
        ev += _apply_effect(p, {"coins": 2}, g)
    elif fh == 5:
        for _ in range(2):
            ev += _roll_forest_die(g, p, rng)
        ev.append("rolled the forest die twice (farmhouse)")
    elif fh == 6:
        ev += _apply_effect(p, {"seed": "wheat"}, g)
    if ev:
        g["events"].append(f"🏡 {p.get('name', '?')} farmhouse: {', '.join(ev)}.")
    if fh in (4, 6, 7, 8):
        return {4: "fh_build", 6: "fh_upgrade",
                7: "fh_choice", 8: "fh_field"}[fh]
    return None

def pick_sunrise(g, player_index, display_index, rng=None,
                 on_step=None):
    rng = rng or random.Random()
    if g.get("phase") != "sunrise":
        return "Not sunrise phase."
    cur = current_player(g)
    if not cur or g["turn_order"][g["turn_index"]] != player_index:
        return "Not your turn."
    if display_index < 0 or display_index >= len(g["sunrise_display"]):
        return "Invalid sunrise tile."
    chosen = g["sunrise_display"][display_index]
    old = cur["sunrise"]
    g["sunrise_display"][display_index] = old
    cur["sunrise"] = chosen

    effect = dict(chosen.get("ability") or {})
    if _char(cur) == 7 and effect.get("coins"):  # Jaime: 1 fewer coin
        effect["coins"] = max(0, effect["coins"] - 1)
    ev = _apply_effect(cur, effect, g)
    if _char(cur) == 4:  # Remi: non-coin benefit again, else +1 coin
        extra = {k: v for k, v in effect.items() if k != "coins"}
        if not extra:
            extra = {"coins": 1}
        ev += _apply_effect(cur, extra, g)
    abil = f" ({', '.join(ev)})" if ev else ""
    g["events"].append(f"🌅 {cur['name']} picked sunrise {chosen['value']}{abil}.")
    resume = g["turn_index"] + 1
    fh_pending = _apply_farmhouse(g, cur, rng)
    if fh_pending:
        g["phase"] = "pending"
        g["pending"] = {"kind": fh_pending, "player": player_index,
                        "resume_turn_index": resume,
                        "then_rose": _char(cur) == 5}
        _auto_advance(g, rng)
        return None
    if _char(cur) == 5:  # Rose: sunrise workshop choice, then resume
        g["phase"] = "pending"
        g["pending"] = {"kind": "rose", "player": player_index,
                        "resume_turn_index": resume}
        _auto_advance(g, rng)
        return None
    return _advance_sunrise(g, rng, on_step)

def _finish_sunrise_pending(g, player_index, pnd, rng,
                            on_step=None):
    """A sunrise pending (farmhouse/Rose) is done: run Rose next if
    queued, else resume the sunrise order."""
    resume = pnd.get("resume_turn_index", g["turn_index"] + 1)
    if pnd.get("then_rose"):
        g["phase"] = "pending"
        g["pending"] = {"kind": "rose", "player": player_index,
                        "resume_turn_index": resume}
        _auto_advance(g, rng)
        return None
    g["turn_index"] = resume
    return _resume_sunrise(g, rng, on_step)

def _done_pending(g, player_index, pnd, rng, on_step=None):
    if pnd.get("resume_turn_index") is not None:
        return _finish_sunrise_pending(g, player_index, pnd, rng,
                                       on_step)
    return _after_action(g, player_index, rng, on_step)

def _advance_sunrise(g, rng, on_step=None):
    g["turn_index"] += 1
    if g["turn_index"] >= len(g["turn_order"]):
        g["phase"] = "placement"
        _set_placement_order(g)
        for p in g["players"]:
            p["wheelbarrows_left"] = _wheelbarrows(p)
        g["events"].append(f"🚜 Round {g['round']} placement begins.")
        gairy = g.get("gairy")
        if gairy and gairy.get("sunrise") and g["players"]:
            # Turns interleave in sunrise order: if Gairy's tile is
            # lower he blocks before the player's first wheelbarrow;
            # otherwise he acts after each player placement
            # (_after_action).
            if gairy["sunrise"]["value"] < g["players"][0]["sunrise"]["value"]:
                _gairy_turn(g, rng, on_step)
    _auto_advance(g, rng)
    return None

def _resume_sunrise(g, rng, on_step=None):
    g["pending"] = None
    g["phase"] = "sunrise"
    g["turn_index"] -= 1  # _advance_sunrise steps to resume_turn_index
    return _advance_sunrise(g, rng, on_step)

ACTION_SPACES = [

    ("gs_fert", "General Store: +1 Fertilizer", "general_store"),
    ("gs_water", "General Store: Fill bucket (1 coin)", "general_store"),
    ("gs_seed", "General Store: Buy seed", "general_store"),
    ("fields_3", "Fields: 3 actions (cost = round)", "fields"),
    ("fields_1", "Fields: 1 action (+water or +fert)", "fields"),
    ("workshop", "Workshop (upgrade/clear/build)", "workshop"),
    ("market_1", "Farmer's Market (slot 1)", "market"),
    ("market_2", "Farmer's Market (slot 2)", "market"),
    ("trading", "Trading Post (pay seed/2 fert/3 water)", "trading"),
]

def _space_open(g, space_id, player_index):

    occ = g.setdefault("occupancy", {})
    occupants = occ.get(space_id, [])
    # FB-0271: the Trading Post is an always-open (infinity) space —
    # any number of wheelbarrows may go there, so a solo player whose
    # other spaces Gairy blocked (or Jaime's 4th wheelbarrow) always
    # has somewhere to place.
    if space_id == "trading":
        return True
    # A space Mayor Gairy blocked is closed to the player.
    return player_index not in occupants and "gairy" not in occupants

# FB-0271: each town section's action spaces, highest/leftmost
# first, for resolving a Gairy tile's arrow.
GAIRY_SECTION_SPACES = {
    "fields": ["fields_3", "fields_1"],
    "general_store": ["gs_seed", "gs_water", "gs_fert"],
    "market": ["market_1", "market_2"],
    "workshop": ["workshop"],
}

def _gairy_target(g, tile):
    spaces = GAIRY_SECTION_SPACES.get(tile["section"], [])
    if tile["arrow"] in ("down", "right"):
        spaces = list(reversed(spaces))
    occ = g.setdefault("occupancy", {})
    for sid in spaces:
        if not occ.get(sid):
            return sid
    return None

def _gairy_turn(g, rng=None, on_step=None):
    """Mayor Gairy's turn (solo): reveal 2 Gairy tiles, blocking an
    action space with each. A tile whose section has no open space
    draws a replacement. Visiting the Workshop also reveals a
    building into the workshop display.

    Replay ticks (as autoplay_npcs): Gairy resolves inside the
    human's own move, so the move's on_step is threaded here. It is
    called once before his first tile (the player's placement /
    placement-begin frame, nothing blocked yet), then after each
    space he blocks, with the Workshop building reveal as its own
    frame - so the Mini App ticks through his turn instead of the
    blocks landing instantly. Replacement draws (full section)
    get no frame of their own: late in a round they can cycle
    through most of his deck, and they still land in the next
    frame's revealed pile and log.
    on_step must not mutate the game; outcomes are identical with
    or without it."""
    rng = rng or random.Random()
    gairy = g.get("gairy")
    if not gairy or gairy.get("wheelbarrows_left", 0) <= 0:
        return
    if on_step is not None:
        on_step(g)  # opening frame: Gairy to act, nothing blocked yet
    labels = {sid: label for sid, label, _ in ACTION_SPACES}
    for _ in range(min(GAIRY_TILES_PER_TURN,
                       gairy["wheelbarrows_left"])):
        placed = False
        for _guard in range(24):
            if not gairy["deck"]:
                gairy["deck"] = gairy["revealed"]
                gairy["revealed"] = []
                rng.shuffle(gairy["deck"])
                if not gairy["deck"]:
                    break
            tile = gairy["deck"].pop()
            gairy["revealed"].append(tile)
            target = _gairy_target(g, tile)
            if target is None:
                g["events"].append(
                    f"\U0001f42e Mayor Gairy drew {tile['label']} but "
                    f"that section is full — drawing a replacement.")
                continue
            g.setdefault("occupancy", {}).setdefault(
                target, []).append("gairy")
            gairy["blocked"].append(target)
            gairy["wheelbarrows_left"] -= 1
            placed = True
            g["events"].append(
                f"\U0001f42e Mayor Gairy ({tile['label']}) blocked "
                f"{labels.get(target, target)}.")
            if on_step is not None:
                on_step(g)  # this space is now blocked
            if tile["section"] == "workshop" and len(
                    g.get("workshop", [])) > 4:
                revealed = g["workshop"].pop()
                g["workshop"].insert(0, revealed)
                g["events"].append(
                    f"\U0001f42e Gairy's workshop visit revealed "
                    f"{revealed['name']} in the workshop.")
                if on_step is not None:
                    on_step(g)  # building revealed into the display
            break
        if not placed:
            g["events"].append(
                "\U0001f42e Mayor Gairy could not block any space.")
            if on_step is not None:
                on_step(g)
            break

def available_spaces(g, player_index):
    if g.get("phase") != "placement":
        return []
    cur = current_player(g)
    if not cur or g["turn_order"][g["turn_index"]] != player_index:
        return []
    res = []
    for sid, label, kind in ACTION_SPACES:
        if _space_open(g, sid, player_index):

            if sid == "gs_water" and cur["coins"] < 1:
                continue
            if sid == "fields_3" and cur["coins"] < g["round"]:
                continue
            res.append({"id": sid, "label": label, "kind": kind})
    return res

def place_wheelbarrow(g, player_index, space_id, rng=None,
                      on_step=None):
    rng = rng or random.Random()
    if g.get("phase") != "placement":
        return "Not placement phase."
    cur = current_player(g)
    if not cur or g["turn_order"][g["turn_index"]] != player_index:
        return "Not your turn."
    if cur["wheelbarrows_left"] <= 0:
        return "No wheelbarrows left."
    ids = [s[0] for s in ACTION_SPACES]
    if space_id not in ids:
        return "Invalid space."
    if not _space_open(g, space_id, player_index):
        return "That space is occupied."
    kind = next(k for s, _, k in ACTION_SPACES if s == space_id)

    if space_id == "fields_3":
        cost = g["round"]
        if not _can_pay_coins(cur, cost):
            return f"Need {cost} coin(s) to use Fields (3 actions) this round."
        _pay_coins(cur, cost)
        g["events"].append(f"💰 {cur['name']} paid {cost} coin(s) for Fields.")

    g.setdefault("occupancy", {}).setdefault(space_id, []).append(player_index)
    cur["wheelbarrows_left"] -= 1
    g["events"].append(f"🚜 {cur['name']} placed a wheelbarrow on {dict((s,l) for s,l,_ in ACTION_SPACES)[space_id]}.")

    return _resolve_space(g, player_index, space_id, kind, rng,
                          on_step)

def _resolve_space(g, player_index, space_id, kind, rng,
                   on_step=None):
    cur = g["players"][player_index]
    if space_id == "gs_fert":
        gain = min(1, MAX_FERTILIZER - cur["fertilizer"])
        cur["fertilizer"] += gain
        g["events"].append(f"🧪 {cur['name']} gained +{gain} fertilizer.")
        return _after_action(g, player_index, rng, on_step)
    if space_id == "gs_water":
        if not _can_pay_coins(cur, 1):
            return "Need 1 coin."
        _pay_coins(cur, 1)
        cur["water"] = cur["bucket_cap"]
        g["events"].append(f"💧 {cur['name']} filled their bucket ({cur['water']}).")
        return _after_action(g, player_index, rng, on_step)
    if space_id == "gs_seed":
        g["phase"] = "pending"
        g["pending"] = {"kind": "buy_seed", "player": player_index}
        return None
    if space_id == "fields_3":
        g["phase"] = "pending"
        g["pending"] = {"kind": "fields", "player": player_index, "actions_left": 3 + (1 if _char(cur) == 1 else 0), "bonus": None}
        return None
    if space_id == "fields_1":
        g["phase"] = "pending"
        g["pending"] = {"kind": "fields_bonus", "player": player_index}
        return None
    if space_id == "workshop":
        g["phase"] = "pending"
        g["pending"] = {"kind": "workshop", "player": player_index}
        return None
    if space_id in ("market_1", "market_2"):
        slot = 0 if space_id == "market_1" else 1
        tile = g["market_row"][slot] if slot < len(g["market_row"]) else None
        if not tile:
            g["events"].append(f"🧺 Market slot empty for {cur['name']}.")
            return _after_action(g, player_index, rng, on_step)
        ev = _apply_effect(cur, tile.get("effect", {}), g)
        g["events"].append(f"🧺 {cur['name']} took market tile {tile['label']}" + (f" ({', '.join(ev)})" if ev else "") + ".")

        g["market_row"].pop(slot)
        return _after_action(g, player_index, rng, on_step)
    if space_id == "trading":
        g["phase"] = "pending"
        g["pending"] = {"kind": "trading_pay", "player": player_index}
        return None
    return "Unknown space."

def _after_action(g, player_index, rng, on_step=None):

    g["phase"] = "placement"
    g["pending"] = None
    # FB-0271: solo turns interleave in sunrise order — after the
    # player's wheelbarrow, Mayor Gairy reveals his tiles and
    # blocks spaces (his opening turn, when his sunrise is lower,
    # already ran at placement start).
    if g.get("gairy"):
        _gairy_turn(g, rng, on_step)

    n = len(g["turn_order"])
    for step in range(1, n + 1):
        ni = (g["turn_index"] + step) % n
        pi = g["turn_order"][ni]
        if g["players"][pi]["wheelbarrows_left"] > 0:
            g["turn_index"] = ni
            _auto_advance(g, rng)
            return None

    _end_round(g, rng)
    return None

def _auto_advance(g, rng):

    if g.get("phase") == "game_end":
        return
    if g.get("phase") == "placement":

        cur = current_player(g)
        if cur and cur["wheelbarrows_left"] <= 0:

            n = len(g["turn_order"])
            found = False
            for step in range(1, n + 1):
                ni = (g["turn_index"] + step) % n
                pi = g["turn_order"][ni]
                if g["players"][pi]["wheelbarrows_left"] > 0:
                    g["turn_index"] = ni
                    found = True
                    break
            if not found:
                _end_round(g, rng)

def _end_round(g, rng):
    g["events"].append(f"🔔 End of round {g['round']}.")

    for p in g["players"]:
        p["wheelbarrows_left"] = _wheelbarrows(p)
    g["occupancy"] = {}
    gairy = g.get("gairy")
    if gairy:
        # Sunset: Gairy's wheelbarrows come back and his revealed
        # tiles shuffle back into his deck for the next round.
        gairy["wheelbarrows_left"] = GAIRY_WHEELBARROWS
        gairy["deck"] = gairy["deck"] + gairy["revealed"]
        gairy["revealed"] = []
        gairy["blocked"] = []
        rng.shuffle(gairy["deck"])

    for b in g.get("workshop", []):
        if b.get("cost", 0) > 0:
            b["cost"] = max(0, b["cost"] - 1)
    if g.get("workshop"):

        g["workshop"].sort(key=lambda x: (x.get("cost", 99), x.get("id", "")))
        removed = g["workshop"].pop(0)
        g["events"].append(f"🛠️ Workshop discounted; {removed['name']} removed.")

    if g.get("market_row"):
        g["market_row"].pop(0)
    _fill_market(g, rng)

    if g["round"] >= ROUNDS:
        _end_game(g)
        return
    g["round"] += 1
    g["phase"] = "sunrise"
    _setup_sunrise_display(g, rng)
    _set_sunrise_order(g)
    g["events"].append(f"🌅 Round {g['round']} begins.")
    _auto_advance(g, rng)

def _count_crop_tiles(p, crop_name):

    n = 0
    for row in p["board"]:
        for cell in row:
            if _is_crop_anchor(cell):
                if crop_name == "blueberry_bush" and cell.get("crop") == "blueberry_bush":
                    n += 1
                elif crop_name == "blueberry" and cell.get("crop") == "blueberry_bush" and cell.get("has_blueberry"):
                    n += 1
                elif crop_name in ("wheat", "strawberry", "pumpkin") and cell.get("crop") == crop_name:
                    n += 1
    return n

def _crop_types_present(p):
    types = set()
    for row in p["board"]:
        for cell in row:
            if cell.get("kind") == "crop":
                types.add(cell.get("crop"))
    return types

def _score_player(p):
    score = p.get("vp_tokens", 0)

    for b in p.get("buildings", []):
        score += b.get("vp", 0)
        end = b.get("end", {})
        per = end.get("per")
        pts = end.get("pts", 0)
        if per == "wheat":
            score += pts * _count_crop_tiles(p, "wheat")
        elif per == "strawberry":
            score += pts * _count_crop_tiles(p, "strawberry")
        elif per == "pumpkin":
            score += pts * _count_crop_tiles(p, "pumpkin")
        elif per == "blueberry_bush":
            score += pts * _count_crop_tiles(p, "blueberry_bush")
        elif per == "forest_cleared":
            score += pts * p.get("forests_cleared", 0)
        elif per == "coin":
            score += p.get("coins", 0) // 3
        elif per == "crop_types":
            score += pts * len(_crop_types_present(p))

    for row in p["board"]:
        for cell in row:
            if _is_crop_anchor(cell):
                if cell.get("crop") == "blueberry_bush":
                    score += 2
                    if cell.get("has_blueberry"):
                        score += 1
                else:
                    score += 1

    score += p.get("coins", 0) // 2
    return score

def _end_game(g):
    g["phase"] = "game_end"
    scores = []
    for i, p in enumerate(g["players"]):
        scores.append({"index": i, "name": p["name"], "score": _score_player(p), "coins": p.get("coins", 0),
                       "resources": p.get("fertilizer", 0) + p.get("water", 0) + sum(p.get("seeds", {}).values())})
    scores.sort(key=lambda x: (-x["score"], -x["resources"], -x["coins"]))
    g["scores"] = scores
    if scores:
        top = scores[0]
        tied = [s for s in scores if s["score"] == top["score"] and s["resources"] == top["resources"]]
        g["winner"] = tied[0]["index"] if len(tied) == 1 else None
        names = ", ".join(f"{s['name']} {s['score']}" for s in scores)
        g["events"].append(f"🏁 Game over! {names}.")
        if len(g["players"]) == 1:
            band = next(label for threshold, label in WIN_SOLO_BANDS if top["score"] >= threshold)
            scores[0]["band"] = band
            g["events"].append(f"🎯 Solo challenge: {band}.")
    return g

def pending_options(g):
    for pl in g.get("players", []):
        _ensure_board(pl)
    pnd = g.get("pending")
    if not pnd:
        return []
    kind = pnd["kind"]
    p = g["players"][pnd["player"]]
    opts = []
    if kind == "setup_character":
        for cid in p.get("character_choices", []):
            ch = CHARACTERS[cid]
            opts.append({"id": f"setup:char:{cid}",
                         "label": f"{ch['name']} — {ch['ability']}: {ch['text']}",
                         "enabled": True})
    elif kind == "setup_farmhouse":
        for fh in p.get("farmhouse_choices", []):
            opts.append({"id": f"setup:fh:{fh}",
                         "label": f"Farmhouse tile: {FARMHOUSE_EFFECTS[fh]}",
                         "enabled": True})
    elif kind == "fh_build":
        for i, b in enumerate(g.get("workshop", [])[:4]):
            cost = FH_ROW_COSTS[i]
            opts.append({"id": f"fh:build:{i}",
                         "label": f"Build {b['name']} ({cost}c row cost, {b.get('vp', 0)}vp)",
                         "enabled": _can_pay_coins(p, cost) and _has_build_space(p)})
        opts.append({"id": "fh:coin", "label": "Gain 1 coin instead", "enabled": True})
    elif kind == "fh_upgrade":
        mapping = [("wheat", "strawberry"), ("strawberry", "blueberry_bush"),
                   ("blueberry_bush", "pumpkin")]
        for src, dst in mapping:
            if p["seeds"].get(src, 0) > 0:
                opts.append({"id": f"fh:upg:{src}",
                             "label": f"Upgrade {src.replace('_', ' ')} -> {dst.replace('_', ' ')}",
                             "enabled": True})
        opts.append({"id": "fh:skip", "label": "Upgrade nothing", "enabled": True})
    elif kind == "fh_choice":
        opts.append({"id": "fh:water", "label": "Pay 1 coin: +1 water",
                     "enabled": _can_pay_coins(p, 1) and p["water"] < p["bucket_cap"]})
        opts.append({"id": "fh:fert", "label": "+2 fertilizer", "enabled": True})
    elif kind == "fh_field":
        opts.append({"id": "field:plant", "label": "Field action: plant",
                     "enabled": any(p["seeds"][s] > 0 and p["fertilizer"] >= _plant_fert(p, s) and _find_crop_spot(p, s) for s in SEEDS)})
        opts.append({"id": "field:tend", "label": "Field action: tend",
                     "enabled": _can_tend(p)})
        opts.append({"id": "field:harvest", "label": "Field action: harvest ALL crops",
                     "enabled": _has_any_crop(p)})
        opts.append({"id": "fh:skip", "label": "No field action", "enabled": True})
    elif kind == "buy_seed":
        for s in SEEDS:
            cost = SEED_COST[s]
            affordable = _can_pay_coins(p, cost)
            opts.append({"id": f"buy:{s}", "label": f"Buy {s.replace('_',' ')} ({cost}c)", "enabled": affordable})
        opts.append({"id": "pass", "label": "Pass (buy nothing)", "enabled": True})
    elif kind == "fields_bonus":
        opts.append({"id": "bonus:water", "label": "+1 water", "enabled": p["water"] < p["bucket_cap"]})
        opts.append({"id": "bonus:fert", "label": "+1 fertilizer", "enabled": p["fertilizer"] < MAX_FERTILIZER})
        opts.append({"id": "bonus:none", "label": "No bonus", "enabled": True})
    elif kind == "fields":
        opts.append({"id": "field:plant", "label": "Plant crops", "enabled": any(p["seeds"][s] > 0 and p["fertilizer"] >= _plant_fert(p, s) and _find_crop_spot(p, s) for s in SEEDS)})
        opts.append({"id": "field:tend", "label": "Tend crops", "enabled": _can_tend(p)})
        opts.append({"id": "field:harvest", "label": "Harvest ALL crops", "enabled": _has_any_crop(p)})
        opts.append({"id": "done", "label": "Done with Fields", "enabled": True})
    elif kind == "plant_pick":
        for s in SEEDS:
            if p["seeds"].get(s, 0) > 0 and p["fertilizer"] >= _plant_fert(p, s) and _find_crop_spot(p, s):
                opts.append({"id": f"plant:{s}", "label": f"Plant {s.replace('_',' ')} (fert {_plant_fert(p, s)})", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "plant_plot":
        s = pnd.get("crop")
        for r in range(PLOT_ROWS):
            for c in range(PLOT_COLS):
                if _can_plant_at(p, s, r, c):
                    h, w = _crop_shape(s)
                    shape = f" ({h}x{w})" if (h, w) != (1, 1) else ""
                    opts.append({"id": f"plot:{r}:{c}", "label": f"Plot {r+1},{c+1}{shape}", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "tend_pick":

        for r in range(PLOT_ROWS):
            for c in range(PLOT_COLS):
                cell = p["board"][r][c]
                if _is_crop_anchor(cell):
                    crop = cell.get("crop")
                    if crop == "blueberry_bush" and not cell.get("has_blueberry") and p["water"] >= TEND_WATER["blueberry_bush"]:
                        opts.append({"id": f"tend:{r}:{c}", "label": f"Tend blueberry bush at {r+1},{c+1}", "enabled": True})
                    elif crop in ("wheat", "strawberry") and p["water"] >= TEND_WATER[crop]:
                        opts.append({"id": f"tend:{r}:{c}", "label": f"Tend {crop} at {r+1},{c+1}", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "workshop":
        opts.append({"id": "ws:bucket", "label": f"Upgrade bucket (+1 cap) (1c)", "enabled": _can_pay_coins(p, 1) and p["bucket_cap"] < 6})
        opts.append({"id": "ws:clear", "label": "Clear a forest (2c)", "enabled": _can_pay_coins(p, 2) and _has_forest(p)})

        for i, b in enumerate(g.get("workshop", [])[:4]):
            can = _can_pay_coins(p, _building_cost(p, b)) and _has_build_space(p)
            opts.append({"id": f"ws:build:{i}", "label": f"Build {b['name']} ({_building_cost(p, b)}c, {b.get('vp',0)}vp)", "enabled": can})
        opts.append({"id": "done", "label": "Done", "enabled": True})
    elif kind == "rose":
        opts.append({"id": "rose:clear", "label": "Clear land (no forest die)", "enabled": _has_forest(p)})
        opts.append({"id": "rose:bucket", "label": "Upgrade bucket (+1 cap)", "enabled": p["bucket_cap"] < 6})
        for i, b in enumerate(g.get("workshop", [])[:4]):
            can = _can_pay_coins(p, _building_cost(p, b)) and _has_build_space(p)
            opts.append({"id": f"rose:build:{i}", "label": f"Build {b['name']} ({_building_cost(p, b)}c, {b.get('vp',0)}vp)", "enabled": can})
        opts.append({"id": "rose:skip", "label": "Skip (no sunrise action)", "enabled": True})
    elif kind in ("clear_forest", "rose_clear"):
        for r in range(PLOT_ROWS):
            for c in range(PLOT_COLS):
                cell = p["board"][r][c]
                if cell.get("kind") == "forest" and cell.get("anchor", True):
                    opts.append({"id": f"clear:{r}:{c}", "label": f"Clear forest {r+1},{c+1} (2x2)", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "build_pick_plot":

        bi = pnd.get("building_index")
        for r in range(PLOT_ROWS - 1):
            for c in range(PLOT_COLS - 1):
                if _can_build_at(p, r, c):
                    opts.append({"id": f"buildat:{r}:{c}", "label": f"Build at {r+1},{c+1} (2x2)", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "trading_pay":
        opts.append({"id": "pay:seed", "label": "Pay 1 seed", "enabled": sum(p["seeds"].values()) > 0})
        opts.append({"id": "pay:fert", "label": "Pay 2 fertilizer", "enabled": p["fertilizer"] >= 2})
        opts.append({"id": "pay:water", "label": "Pay 3 water", "enabled": p["water"] >= 3})
        opts.append({"id": "cancel", "label": "Cancel (no action)", "enabled": True})
    elif kind == "trading_pay_seed":
        for s in SEEDS:
            if p["seeds"].get(s, 0) > 0:
                opts.append({"id": f"payseed:{s}", "label": f"Pay {s.replace('_',' ')} seed", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "trading_action":
        opts.append({"id": "ta:fields", "label": "Mimic Fields (1 action, ignore costs)", "enabled": True})
        opts.append({"id": "ta:clear", "label": "Mimic Forest Clearing (no cost, no die)", "enabled": _has_forest(p)})
        opts.append({"id": "ta:upgrade", "label": "Upgrade a seed (+1 coin)", "enabled": any(p["seeds"].get(s,0)>0 for s in SEEDS[:3])})
        opts.append({"id": "done", "label": "Done", "enabled": True})
    elif kind == "upgrade_seed":
        mapping = [("wheat","strawberry"),("strawberry","blueberry_bush"),("blueberry_bush","pumpkin")]
        for src,dst in mapping:
            if p["seeds"].get(src,0) > 0:
                opts.append({"id": f"upg:{src}", "label": f"Upgrade {src.replace('_',' ')} -> {dst.replace('_',' ')} (+1 coin)", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "ta_fields":
        opts.append({"id": "field:plant", "label": "Plant (ignore normal field costs except seed/fert?)", "enabled": any(p["seeds"][s] > 0 and _find_crop_spot(p, s) for s in SEEDS)})
        opts.append({"id": "field:tend", "label": "Tend (ignore water cost)", "enabled": _has_tendable_any(p)})
        opts.append({"id": "field:harvest", "label": "Harvest ALL crops", "enabled": _has_any_crop(p)})
        opts.append({"id": "done", "label": "Done", "enabled": True})
    elif kind == "plant_pick_free":
        # Trading Post mimic-Fields plant: no fertilizer cost. This
        # pending kind had no options at all, soft-locking the UI.
        for s in SEEDS:
            if p["seeds"].get(s, 0) > 0 and _find_crop_spot(p, s):
                opts.append({"id": f"plant:{s}", "label": f"Plant {s.replace('_',' ')} (free)", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "plant_plot_free":
        s = pnd.get("crop")
        for r in range(PLOT_ROWS):
            for c in range(PLOT_COLS):
                if _can_plant_at(p, s, r, c):
                    h, w = _crop_shape(s)
                    shape = f" ({h}x{w})" if (h, w) != (1, 1) else ""
                    opts.append({"id": f"plot:{r}:{c}", "label": f"Plot {r+1},{c+1}{shape}", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "tend_pick_free":
        for r in range(PLOT_ROWS):
            for c in range(PLOT_COLS):
                cell = p["board"][r][c]
                if _is_crop_anchor(cell):
                    crop = cell.get("crop")
                    if crop == "blueberry_bush" and not cell.get("has_blueberry"):
                        opts.append({"id": f"tend:{r}:{c}", "label": f"Tend blueberry bush at {r+1},{c+1}", "enabled": True})
                    elif crop in ("wheat", "strawberry"):
                        opts.append({"id": f"tend:{r}:{c}", "label": f"Tend {crop} at {r+1},{c+1}", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    elif kind == "clear_forest_free":
        for r in range(PLOT_ROWS):
            for c in range(PLOT_COLS):
                cell = p["board"][r][c]
                if cell.get("kind") == "forest" and cell.get("anchor", True):
                    opts.append({"id": f"clear:{r}:{c}", "label": f"Clear forest {r+1},{c+1} (2x2)", "enabled": True})
        opts.append({"id": "back", "label": "Back", "enabled": True})
    return opts

def _has_forest(p):
    return any(cell.get("kind") == "forest" for row in p["board"] for cell in row)

def _has_build_space(p):
    for r in range(PLOT_ROWS-1):
        for c in range(PLOT_COLS-1):
            if _can_build_at(p, r, c):
                return True
    return False

def _can_build_at(p, r, c):
    if r < 0 or c < 0 or r + 2 > len(p["board"]) or c + 2 > len(p["board"][0]):
        return False
    # FB-0261: a building tile (2x2) may never overlap another
    # building, a forest, or a planted seed/crop — all 4 squares
    # must be empty.
    for rr in (r, r+1):
        for cc in (c, c+1):
            if p["board"][rr][cc].get("kind") != "empty":
                return False
    return True

def _has_any_crop(p):
    return any(cell.get("kind") == "crop" for row in p["board"] for cell in row)

def _can_tend(p):
    # Must be able to afford tending at least one crop — water > 0
    # alone enabled Tend with only a strawberry (cost 2) and 1
    # water, leaving tend_pick with nothing but Back (a loop).
    for row in p["board"]:
        for cell in row:
            if _is_crop_anchor(cell):
                crop = cell.get("crop")
                if (crop == "blueberry_bush"
                        and not cell.get("has_blueberry")
                        and p["water"] >= TEND_WATER["blueberry_bush"]):
                    return True
                if crop in ("wheat", "strawberry") and \
                        p["water"] >= TEND_WATER[crop]:
                    return True
    return False

def _has_tendable_any(p):
    for row in p["board"]:
        for cell in row:
            if _is_crop_anchor(cell):
                crop = cell.get("crop")
                if crop == "blueberry_bush" and not cell.get("has_blueberry"):
                    return True
                if crop in ("wheat", "strawberry"):
                    return True
    return False

def apply_action(g, player_index, action_id, rng=None,
                 on_step=None):
    rng = rng or random.Random()
    pnd = g.get("pending")
    if not pnd:
        return "No pending action."
    if pnd.get("player") != player_index:
        return "Not your pending action."
    kind = pnd["kind"]
    p = g["players"][player_index]
    _ensure_board(p)

    if kind == "setup_character":
        if not action_id.startswith("setup:char:"):
            return "Choose a character card."
        cid = int(action_id.split(":")[2])
        if cid not in p.get("character_choices", []):
            return "That character was not dealt to you."
        p["character"] = cid
        p["character_choices"] = []  # the other returns to the box
        ch = CHARACTERS[cid]
        g["events"].append(
            f"🎴 {p['name']} chose {ch['name']} ({ch['ability']}).")
        g["pending"] = {"kind": "setup_farmhouse", "player": player_index}
        return None
    if kind == "setup_farmhouse":
        if not action_id.startswith("setup:fh:"):
            return "Choose a farmhouse tile."
        fh = int(action_id.split(":")[2])
        if fh not in p.get("farmhouse_choices", []):
            return "That farmhouse tile was not dealt to you."
        p["farmhouse"] = fh
        p["farmhouse_choices"] = []  # the other returns to the box
        g["events"].append(
            f"🏡 {p['name']} placed their farmhouse tile "
            f"({FARMHOUSE_EFFECTS[fh]}).")
        nxt = player_index + 1
        if nxt < len(g["players"]):
            g["turn_index"] = nxt
            g["pending"] = {"kind": "setup_character", "player": nxt}
            return None
        return _begin_round_one(g, rng)
    if kind == "fh_build":
        if action_id == "fh:coin":
            p["coins"] += 1
            g["events"].append(f"🏡 {p['name']} took +1 coin (farmhouse).")
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        if action_id.startswith("fh:build:"):
            bi = int(action_id.split(":")[2])
            if bi < 0 or bi >= len(g.get("workshop", [])[:4]):
                return "Invalid building."
            cost = FH_ROW_COSTS[bi]
            if not _can_pay_coins(p, cost):
                return "Not enough coins."
            if not _has_build_space(p):
                return "No space for building."
            g["pending"] = {"kind": "build_pick_plot", "player": player_index,
                            "building_index": bi, "cost_override": cost,
                            "resume_turn_index": pnd.get("resume_turn_index"),
                            "then_rose": pnd.get("then_rose")}
            return None
        return "Invalid action."
    if kind == "fh_upgrade":
        if action_id == "fh:skip":
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        if action_id.startswith("fh:upg:"):
            src = action_id.split(":")[2]
            mapping = {"wheat": "strawberry", "strawberry": "blueberry_bush",
                       "blueberry_bush": "pumpkin"}
            if src not in mapping or p["seeds"].get(src, 0) <= 0:
                return "Cannot upgrade that seed."
            p["seeds"][src] -= 1
            p["seeds"][mapping[src]] += 1
            g["events"].append(
                f"🏡 {p['name']} upgraded {src.replace('_', ' ')} seed "
                f"to {mapping[src].replace('_', ' ')} (farmhouse).")
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        return "Invalid action."
    if kind == "fh_choice":
        if action_id == "fh:water":
            if not _pay_coins(p, 1):
                return "Not enough coins."
            p["water"] = min(p["bucket_cap"], p["water"] + 1)
            g["events"].append(f"🏡 {p['name']} paid 1 coin for +1 water (farmhouse).")
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        if action_id == "fh:fert":
            p["fertilizer"] = min(MAX_FERTILIZER, p["fertilizer"] + 2)
            g["events"].append(f"🏡 {p['name']} gained +2 fertilizer (farmhouse).")
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        return "Invalid action."
    if kind == "fh_field":
        if action_id == "fh:skip":
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        if action_id in ("field:plant", "field:tend", "field:harvest"):
            g["pending"] = {"kind": "fields", "player": player_index,
                            "actions_left": 1,
                            "resume_turn_index": pnd.get("resume_turn_index"),
                            "then_rose": pnd.get("then_rose")}
            return apply_action(g, player_index, action_id, rng)
        return "Invalid action."
    if kind == "buy_seed":
        if action_id == "pass":
            g["events"].append(f"🧺 {p['name']} bought nothing.")
            return _after_action(g, player_index, rng, on_step)
        if action_id.startswith("buy:"):
            s = action_id.split(":",1)[1]
            if s not in SEEDS: return "Unknown seed."
            cost = SEED_COST[s]
            if not _pay_coins(p, cost): return "Not enough coins."
            p["seeds"][s] += 1
            g["events"].append(f"🌱 {p['name']} bought {s.replace('_',' ')} seed.")
            return _after_action(g, player_index, rng, on_step)
        return "Invalid action."

    if kind == "fields_bonus":
        if action_id == "bonus:water":
            if p["water"] >= p["bucket_cap"]: return "Bucket full."
            p["water"] += 1
            g["events"].append(f"💧 {p['name']} gained +1 water.")
        elif action_id == "bonus:fert":
            if p["fertilizer"] >= MAX_FERTILIZER: return "Max fertilizer."
            p["fertilizer"] += 1
            g["events"].append(f"🧪 {p['name']} gained +1 fertilizer.")
        elif action_id == "bonus:none":
            pass
        else:
            return "Choose water or fertilizer."
        g["pending"] = {"kind": "fields", "player": player_index, "actions_left": 1 + (1 if _char(p) == 1 else 0), "bonus": action_id}
        g["phase"] = "pending"
        return None

    if kind == "fields":
        keep = {"resume_turn_index": pnd.get("resume_turn_index"),
                "then_rose": pnd.get("then_rose")}
        if action_id == "done":
            return _done_pending(g, player_index, pnd, rng, on_step)
        if action_id == "field:plant":
            g["pending"] = {"kind": "plant_pick", "player": player_index, "actions_left": pnd.get("actions_left",1), "free": False, **keep}
            return None
        if action_id == "field:tend":
            if not _can_tend(p): return "Cannot tend now."
            g["pending"] = {"kind": "tend_pick", "player": player_index, "actions_left": pnd.get("actions_left",1), "free": False, **keep}
            return None
        if action_id == "field:harvest":
            if not _has_any_crop(p): return "No crops to harvest."
            _do_harvest(g, p)
            pnd["actions_left"] -= 1
            if pnd["actions_left"] <= 0:
                return _done_pending(g, player_index, pnd, rng, on_step)
            g["pending"] = pnd
            return None
        return "Invalid action."

    if kind == "plant_pick":
        if action_id == "back":
            g["pending"] = {"kind": "fields", "player": player_index, "actions_left": pnd.get("actions_left",1),
                            "resume_turn_index": pnd.get("resume_turn_index"),
                            "then_rose": pnd.get("then_rose")}
            return None
        if action_id.startswith("plant:"):
            s = action_id.split(":",1)[1]
            if s not in SEEDS: return "Unknown seed."
            if p["seeds"].get(s,0) <= 0: return "No seed."
            fert = _plant_fert(p, s)
            if p["fertilizer"] < fert: return "Not enough fertilizer."
            g["pending"] = {"kind": "plant_plot", "player": player_index, "actions_left": pnd.get("actions_left",1), "crop": s, "free": False,
                            "resume_turn_index": pnd.get("resume_turn_index"),
                            "then_rose": pnd.get("then_rose")}
            return None
        return "Invalid action."

    if kind == "plant_plot":
        if action_id == "back":
            g["pending"] = {"kind": "plant_pick", "player": player_index, "actions_left": pnd.get("actions_left",1), "free": pnd.get("free"),
                            "resume_turn_index": pnd.get("resume_turn_index"),
                            "then_rose": pnd.get("then_rose")}
            return None
        if action_id.startswith("plot:"):
            _, rs, cs = action_id.split(":")
            r,c = int(rs), int(cs)
            if not (0<=r<PLOT_ROWS and 0<=c<PLOT_COLS): return "Invalid plot."
            s = pnd.get("crop")
            if not _can_plant_at(p, s, r, c): return "Crop does not fit there."
            fert = 0 if pnd.get("free") else _plant_fert(p, s)
            if p["fertilizer"] < fert: return "Not enough fertilizer."
            p["fertilizer"] -= fert
            p["seeds"][s] -= 1
            _place_crop(p, s, r, c)
            g["events"].append(f"🌱 {p['name']} planted {s.replace('_',' ')}.")
            pnd2 = {"kind": "fields", "player": player_index, "actions_left": pnd.get("actions_left",1) - 1,
                    "resume_turn_index": pnd.get("resume_turn_index"),
                    "then_rose": pnd.get("then_rose")}
            if pnd.get("free"):

                g["pending"] = None
                return _after_action(g, player_index, rng, on_step)
            if pnd2["actions_left"] <= 0:
                return _done_pending(g, player_index, pnd, rng, on_step)
            g["pending"] = pnd2
            return None
        return "Invalid action."

    if kind == "tend_pick":
        if action_id == "back":
            g["pending"] = {"kind": "fields", "player": player_index, "actions_left": pnd.get("actions_left",1),
                            "resume_turn_index": pnd.get("resume_turn_index"),
                            "then_rose": pnd.get("then_rose")}
            return None
        if action_id.startswith("tend:"):
            _, rs, cs = action_id.split(":")
            r,c = int(rs), int(cs)
            cell = p["board"][r][c]
            if cell.get("kind") != "crop": return "Not a crop."
            crop = cell.get("crop")
            free = pnd.get("free", False)
            if crop == "blueberry_bush":
                if cell.get("has_blueberry"): return "Bush already has blueberry."
                cost = 0 if free else TEND_WATER["blueberry_bush"]
                if p["water"] < cost: return "Not enough water."
                p["water"] -= cost
                cell["has_blueberry"] = True
                g["events"].append(f"🫐 {p['name']} tended a blueberry bush.")
            elif crop in ("wheat","strawberry"):
                cost = 0 if free else TEND_WATER[crop]
                if p["water"] < cost: return "Not enough water."
                p["water"] -= cost

                added = 0
                need = 2 if crop == "strawberry" else 1
                while added < need:
                    spot = _find_crop_spot(p, crop)
                    if not spot: break
                    _place_crop(p, crop, spot[0], spot[1], tended=True)
                    added += 1
                g["events"].append(f"🌿 {p['name']} tended {crop} (+{added}).")
            else:
                return "That crop cannot be tended."
            if pnd.get("free"):
                g["pending"] = None
                return _after_action(g, player_index, rng, on_step)
            left = pnd.get("actions_left",1) - 1
            if left <= 0:
                return _done_pending(g, player_index, pnd, rng, on_step)
            g["pending"] = {"kind":"fields","player":player_index,"actions_left":left,
                            "resume_turn_index": pnd.get("resume_turn_index"),
                            "then_rose": pnd.get("then_rose")}
            return None
        return "Invalid action."

    if kind == "workshop":
        if action_id == "done":
            return _after_action(g, player_index, rng, on_step)
        if action_id == "ws:bucket":
            if p["bucket_cap"] >= 6: return "Bucket maxed."
            if not _pay_coins(p, 1): return "Not enough coins."
            p["bucket_cap"] += 1
            g["events"].append(f"🪣 {p['name']} upgraded bucket to {p['bucket_cap']}.")
            return _after_action(g, player_index, rng, on_step)
        if action_id == "ws:clear":
            if not _can_pay_coins(p, 2): return "Not enough coins."
            if not _has_forest(p): return "No forest."
            g["pending"] = {"kind":"clear_forest","player":player_index}
            return None
        if action_id.startswith("ws:build:"):
            bi = int(action_id.split(":")[2])
            if bi < 0 or bi >= len(g.get("workshop",[])): return "Invalid building."
            b = g["workshop"][bi]
            if not _can_pay_coins(p, _building_cost(p, b)): return "Not enough coins."
            if not _has_build_space(p): return "No space for building."
            g["pending"] = {"kind":"build_pick_plot","player":player_index,"building_index":bi}
            return None
        return "Invalid action."

    if kind == "rose":
        resume = pnd.get("resume_turn_index", g["turn_index"] + 1)
        if action_id == "rose:skip":
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        if action_id == "rose:bucket":
            if p["bucket_cap"] >= 6: return "Bucket maxed."
            p["bucket_cap"] += 1
            g["events"].append(f"🪣 {p['name']} upgraded bucket to {p['bucket_cap']} (Rose).")
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        if action_id == "rose:clear":
            if not _has_forest(p): return "No forest."
            g["pending"] = {"kind": "rose_clear", "player": player_index, "resume_turn_index": resume}
            return None
        if action_id.startswith("rose:build:"):
            bi = int(action_id.split(":")[2])
            if bi < 0 or bi >= len(g.get("workshop", [])): return "Invalid building."
            b = g["workshop"][bi]
            if not _can_pay_coins(p, _building_cost(p, b)): return "Not enough coins."
            if not _has_build_space(p): return "No space for building."
            g["pending"] = {"kind": "build_pick_plot", "player": player_index,
                            "building_index": bi, "resume_turn_index": resume}
            return None
        return "Invalid action."

    if kind == "rose_clear":
        if action_id == "back":
            g["pending"] = {"kind": "rose", "player": player_index,
                            "resume_turn_index": pnd.get("resume_turn_index")}
            return None
        if action_id.startswith("clear:"):
            _, rs, cs = action_id.split(":")
            r, c = int(rs), int(cs)
            if p["board"][r][c].get("kind") != "forest": return "Not a forest."
            _clear_forest_at(p, r, c)
            p["forests_cleared"] = p.get("forests_cleared", 0) + 1
            g["events"].append(f"🪓 {p['name']} cleared a forest (Rose, no die).")
            return _finish_sunrise_pending(g, player_index, pnd, rng, on_step)
        return "Invalid action."

    if kind == "clear_forest":
        if action_id == "back":
            g["pending"] = {"kind":"workshop","player":player_index}
            return None
        if action_id.startswith("clear:"):
            _, rs, cs = action_id.split(":")
            r,c = int(rs), int(cs)
            if p["board"][r][c].get("kind") != "forest": return "Not a forest."
            if not _pay_coins(p, 2): return "Not enough coins."
            _clear_forest_at(p, r, c)
            p["forests_cleared"] = p.get("forests_cleared",0) + 1

            reward = rng.choice(FOREST_DIE)
            ev = _apply_effect(p, reward, g)
            g["events"].append(f"🪓 {p['name']} cleared a forest and rolled reward: {', '.join(ev) or 'nothing'}.")
            return _after_action(g, player_index, rng, on_step)
        return "Invalid action."

    if kind == "build_pick_plot":
        if action_id == "back":
            if pnd.get("cost_override") is not None:
                g["pending"] = {"kind": "fh_build", "player": player_index,
                                "resume_turn_index": pnd.get("resume_turn_index"),
                                "then_rose": pnd.get("then_rose")}
            elif pnd.get("resume_turn_index") is not None:
                g["pending"] = {"kind": "rose", "player": player_index,
                                "resume_turn_index": pnd.get("resume_turn_index")}
            else:
                g["pending"] = {"kind":"workshop","player":player_index}
            return None
        if action_id.startswith("buildat:"):
            _, rs, cs = action_id.split(":")
            r,c = int(rs), int(cs)
            bi = pnd.get("building_index")
            b = g["workshop"][bi]
            cost = pnd.get("cost_override")
            cost = _building_cost(p, b) if cost is None else cost
            if not _can_pay_coins(p, cost): return "Not enough coins."
            if not _can_build_at(p, r, c): return "Cannot build there."
            _pay_coins(p, cost)

            for rr in (r,r+1):
                for cc in (c,c+1):
                    p["board"][rr][cc] = {"kind":"building","building_id": b["id"], "name": b["name"], "anchor": (rr==r and cc==c)}
            p["buildings"].append(dict(b))
            g["workshop"].pop(bi)
            g["events"].append(f"🏗️ {p['name']} built {b['name']}.")
            return _done_pending(g, player_index, pnd, rng, on_step)
        return "Invalid action."

    if kind == "trading_pay":
        if action_id == "cancel":
            g["events"].append(f"↩️ {p['name']} cancelled Trading Post.")
            return _after_action(g, player_index, rng, on_step)
        if action_id == "pay:seed":
            if sum(p["seeds"].values()) <= 0: return "No seeds."
            g["pending"] = {"kind":"trading_pay_seed","player":player_index}
            return None
        if action_id == "pay:fert":
            if p["fertilizer"] < 2: return "Not enough fertilizer."
            p["fertilizer"] -= 2
            g["events"].append(f"💱 {p['name']} paid 2 fertilizer at Trading Post.")
            g["pending"] = {"kind":"trading_action","player":player_index}
            return None
        if action_id == "pay:water":
            if p["water"] < 3: return "Not enough water."
            p["water"] -= 3
            g["events"].append(f"💱 {p['name']} paid 3 water at Trading Post.")
            g["pending"] = {"kind":"trading_action","player":player_index}
            return None
        return "Invalid action."

    if kind == "trading_pay_seed":
        if action_id == "back":
            g["pending"] = {"kind":"trading_pay","player":player_index}
            return None
        if action_id.startswith("payseed:"):
            s = action_id.split(":",1)[1]
            if p["seeds"].get(s,0) <= 0: return "No such seed."
            p["seeds"][s] -= 1
            g["events"].append(f"💱 {p['name']} paid 1 {s.replace('_',' ')} seed at Trading Post.")
            g["pending"] = {"kind":"trading_action","player":player_index}
            return None
        return "Invalid action."

    if kind == "trading_action":
        if action_id == "done":
            return _after_action(g, player_index, rng, on_step)
        if action_id == "ta:fields":
            g["pending"] = {"kind":"ta_fields","player":player_index}
            return None
        if action_id == "ta:clear":
            if not _has_forest(p): return "No forest."
            g["pending"] = {"kind":"clear_forest_free","player":player_index}
            return None
        if action_id == "ta:upgrade":
            if not any(p["seeds"].get(s,0)>0 for s in SEEDS[:3]): return "No upgradeable seed."
            g["pending"] = {"kind":"upgrade_seed","player":player_index}
            return None
        return "Invalid action."

    if kind == "upgrade_seed":
        if action_id == "back":
            g["pending"] = {"kind":"trading_action","player":player_index}
            return None
        if action_id.startswith("upg:"):
            src = action_id.split(":",1)[1]
            mapping = {"wheat":"strawberry","strawberry":"blueberry_bush","blueberry_bush":"pumpkin"}
            if src not in mapping: return "Cannot upgrade."
            if p["seeds"].get(src,0) <= 0: return "No seed."
            dst = mapping[src]
            p["seeds"][src] -= 1
            p["seeds"][dst] += 1
            p["coins"] += 1
            g["events"].append(f"⬆️ {p['name']} upgraded {src.replace('_',' ')} to {dst.replace('_',' ')} and gained 1 coin.")
            return _after_action(g, player_index, rng, on_step)
        return "Invalid action."

    if kind == "ta_fields":
        if action_id == "done":
            return _after_action(g, player_index, rng, on_step)
        if action_id == "field:plant":
            g["pending"] = {"kind":"plant_pick_free","player":player_index}
            return None
        if action_id == "field:tend":
            if not _has_tendable_any(p): return "Nothing to tend."
            g["pending"] = {"kind":"tend_pick_free","player":player_index}
            return None
        if action_id == "field:harvest":
            if not _has_any_crop(p): return "No crops."
            _do_harvest(g, p)
            return _after_action(g, player_index, rng, on_step)
        return "Invalid action."

    if kind == "plant_pick_free":
        if action_id == "back":
            g["pending"] = {"kind":"ta_fields","player":player_index}
            return None
        if action_id.startswith("plant:"):
            s = action_id.split(":",1)[1]
            if p["seeds"].get(s,0) <= 0: return "No seed."
            g["pending"] = {"kind":"plant_plot_free","player":player_index, "crop": s, "free": True}
            return None
        return "Invalid action."

    if kind == "plant_plot_free":
        if action_id == "back":
            g["pending"] = {"kind":"plant_pick_free","player":player_index}
            return None
        if action_id.startswith("plot:"):
            _, rs, cs = action_id.split(":")
            r,c = int(rs), int(cs)
            s = pnd.get("crop")
            if not _can_plant_at(p, s, r, c): return "Crop does not fit there."
            p["seeds"][s] -= 1
            _place_crop(p, s, r, c)
            g["events"].append(f"🌱 {p['name']} planted {s.replace('_',' ')} (Trading Post).")
            return _after_action(g, player_index, rng, on_step)
        return "Invalid action."

    if kind == "tend_pick_free":
        if action_id == "back":
            g["pending"] = {"kind":"ta_fields","player":player_index}
            return None
        if action_id.startswith("tend:"):
            _, rs, cs = action_id.split(":")
            r,c = int(rs), int(cs)
            cell = p["board"][r][c]
            if cell.get("kind") != "crop": return "Not a crop."
            crop = cell.get("crop")
            if crop == "blueberry_bush":
                if cell.get("has_blueberry"): return "Already has blueberry."
                cell["has_blueberry"] = True
                g["events"].append(f"🫐 {p['name']} tended a blueberry bush (free).")
            elif crop in ("wheat","strawberry"):
                added = 0
                need = 2 if crop == "strawberry" else 1
                while added < need:
                    spot = _find_crop_spot(p, crop)
                    if not spot: break
                    _place_crop(p, crop, spot[0], spot[1], tended=True)
                    added += 1
                g["events"].append(f"🌿 {p['name']} tended {crop} (free, +{added}).")
            else:
                return "Cannot tend that."
            return _after_action(g, player_index, rng, on_step)
        return "Invalid action."

    if kind == "clear_forest_free":
        if action_id == "back":
            g["pending"] = {"kind":"trading_action","player":player_index}
            return None
        if action_id.startswith("clear:"):
            _, rs, cs = action_id.split(":")
            r,c = int(rs), int(cs)
            if p["board"][r][c].get("kind") != "forest": return "Not a forest."
            _clear_forest_at(p, r, c)
            p["forests_cleared"] = p.get("forests_cleared",0) + 1
            g["events"].append(f"🪓 {p['name']} cleared a forest (Trading Post, no die).")
            return _after_action(g, player_index, rng, on_step)
        return "Invalid action."

    return "Unhandled pending action."

def _do_harvest(g, p):

    types = set()
    fert = 0
    pts = 0
    coins = 0
    for r in range(len(p["board"])):
        for c in range(len(p["board"][r])):
            cell = p["board"][r][c]
            if cell.get("kind") != "crop":
                continue
            crop = cell.get("crop")
            types.add("blueberry" if crop == "blueberry_bush" and cell.get("has_blueberry") else crop)
            if not cell.get("anchor", True):
                if crop != "blueberry_bush":
                    p["board"][r][c] = _empty_plot()
                continue
            if crop == "blueberry_bush":

                if cell.get("has_blueberry"):
                    pts += HARVEST_PTS["blueberry"]
                    types.add("blueberry")
                    cell["has_blueberry"] = False

            else:
                pts += HARVEST_PTS.get(crop,0)
                fert += HARVEST_FERT.get(crop,0)
                p["board"][r][c] = _empty_plot()
    coins += len(set(t for t in types if t))
    p["coins"] += coins
    p["fertilizer"] = min(MAX_FERTILIZER, p["fertilizer"] + fert)
    p["vp_tokens"] = p.get("vp_tokens",0) + pts
    g["events"].append(f"🧺 {p['name']} harvested: +{coins}c (types), +{pts} VP, +{fert} fert.")

def _board_summary(p):
    counts = {"wheat":0,"strawberry":0,"pumpkin":0,"blueberry_bush":0,"blueberry":0,"forest":0,"building":0,"empty":0}
    for row in p["board"]:
        for cell in row:
            k = cell.get("kind")
            if k == "crop":
                c = cell.get("crop")
                if cell.get("anchor", True):
                    counts[c] = counts.get(c,0)+1
                if c == "blueberry_bush" and cell.get("has_blueberry"):
                    counts["blueberry"] += 1
            elif k in counts and cell.get("anchor", True):
                counts[k] += 1
    return counts

def state_for_player(g, player_index):
    # Legacy in-progress games: fill a missing character. Lobby /
    # setup games are left alone (FB-0276 choice still to make).
    ensure_characters(g)
    for pl in g.get("players", []):
        _ensure_board(pl)
    p = (g["players"][player_index]
         if 0 <= player_index < len(g["players"]) else None)  # spectator
    return {
        "phase": g.get("phase"),
        "round": g.get("round"),
        "you": player_index,
        "current": (g["turn_order"][g["turn_index"]] if g.get("turn_order") and g.get("phase") in ("setup","sunrise","placement","pending") and g["turn_index"] < len(g["turn_order"]) else None),
        "players": [
            {
                "index": i,
                "name": pl["name"],
                "npc": bool(pl.get("npc")),
                "sunrise": pl.get("sunrise"),
                "wheelbarrows_left": pl.get("wheelbarrows_left"),
                # FB-0253: BGA-style player summary counters.
                "wheelbarrows_total": _wheelbarrows(pl),
                "max_fertilizer": MAX_FERTILIZER,
                "coins": pl.get("coins"),
                "fertilizer": pl.get("fertilizer"),
                "water": pl.get("water"),
                "bucket_cap": pl.get("bucket_cap"),
                "seeds": pl.get("seeds"),
                "vp_tokens": pl.get("vp_tokens",0),
                "board": pl.get("board"),
                "buildings": pl.get("buildings"),
                "forests_cleared": pl.get("forests_cleared",0),
                "summary": _board_summary(pl),
                "character": pl.get("character"),
                "character_info": CHARACTERS.get(pl.get("character")),
                "farmhouse": pl.get("farmhouse"),
                # FB-0276: dealt choices are private — only the
                # viewing player's own 2+2 are sent.
                "character_choices": (list(pl.get("character_choices", []))
                                      if i == player_index else []),
                "farmhouse_choices": (list(pl.get("farmhouse_choices", []))
                                      if i == player_index else []),
                "score": _score_player(pl),
            } for i, pl in enumerate(g["players"])
        ],
        "sunrise_display": g.get("sunrise_display", []),
        # FB-0252: enrich tiles from older games that lack "art"
        # (they all rendered as the forest tile).
        "market_row": [dict(t, art=t.get("art", next(
            (m["art"] for m in MARKET_TILES if m["id"] == t.get("id")), 0)))
            for t in g.get("market_row", [])],
        "workshop": [dict(t, art=t.get("art", next(
            (m["art"] for m in BUILDINGS if m["id"] == t.get("id")), 0)))
            for t in g.get("workshop", [])[:4]],
        "occupancy": g.get("occupancy", {}),
        # FB-0271: Mayor Gairy (solo automa) for the Mini App.
        "gairy": ({"sunrise": g["gairy"].get("sunrise"),
                   "wheelbarrows_left": g["gairy"].get(
                       "wheelbarrows_left", 0),
                   "wheelbarrows_total": GAIRY_WHEELBARROWS,
                   "blocked": list(g["gairy"].get("blocked", [])),
                   "revealed": list(g["gairy"].get("revealed", []))}
                  if g.get("gairy") else None),
        "pending": g.get("pending"),
        "pending_options": pending_options(g) if g.get("pending") and g["pending"].get("player") == player_index else [],
        "available_spaces": available_spaces(g, player_index),
        "sunrise_options": sunrise_options(g, player_index),
        "events": g.get("events", [])[-8:],
        "scores": g.get("scores"),
        "winner": g.get("winner"),
    }

def render_text(g):
    lines = [f"🌾 Harvest — Round {g.get('round',1)}/{ROUNDS} — {g.get('phase')}"]
    for i,p in enumerate(g["players"]):
        sun = (p.get("sunrise") or {}).get("value","?")
        ch = CHARACTERS.get(p.get("character"), {})
        lines.append(f"{i+1}. {p['name']}" + (f" ({ch['name']})" if ch else "") + f" [sun {sun}] 💰{p['coins']} 🧪{p['fertilizer']} 💧{p['water']}/{p['bucket_cap']} 🚜{p.get('wheelbarrows_left',0)} VP{_score_player(p)} seeds:{' '.join(f'{SEED_EMOJI[k]}{v}' for k,v in p['seeds'].items() if v)}")
    if g.get("gairy"):
        ga = g["gairy"]
        sun = (ga.get("sunrise") or {}).get("value", "?")
        blocked = ", ".join(ga.get("blocked", [])) or "none"
        lines.append(f"\U0001f42e Mayor Gairy [sun {sun}] "
                     f"\U0001f69c{ga.get('wheelbarrows_left', 0)} "
                     f"blocked: {blocked}")
    if g.get("pending"):
        pnd=g["pending"]; lines.append(f"Pending: {pnd['kind']} for {g['players'][pnd['player']]['name']}")
    if g.get("events"):
        lines.append("Recent: " + " | ".join(g["events"][-3:]))
    return "\n".join(lines)

def _npc_sunrise_value(tile):
    ability = tile.get("ability") or {}
    value = (ability.get("coins", 0) * 1.0
             + ability.get("fertilizer", 0) * 0.6
             + ability.get("water", 0) * 0.6
             + ability.get("vp", 0) * 1.0)
    seed = ability.get("seed")
    if seed:
        value += {"wheat": 0.8, "strawberry": 1.2,
                  "blueberry_bush": 1.6, "any": 1.0}.get(seed, 0.8)
    # A low sunrise number also means placing wheelbarrows early.
    return value - tile.get("value", 10) * 0.12


def _npc_space_value(g, p, space_id):
    seeds = sum(p["seeds"].values())
    plantable = any(p["seeds"][s] > 0 and p["fertilizer"] >= _plant_fert(p, s)
                    for s in SEEDS)
    crops = _has_any_crop(p)
    if space_id == "fields_3":
        return 60 if (plantable or crops or _can_tend(p)) else 5
    if space_id == "fields_1":
        return 50 if (plantable or crops or _can_tend(p)) else 18
    if space_id == "gs_seed":
        if g["round"] >= ROUNDS:
            return 2
        return 45 if seeds == 0 and p["coins"] >= 2 else (
            30 if seeds < 3 and p["coins"] >= 2 else 8)
    if space_id in ("market_1", "market_2"):
        slot = 0 if space_id == "market_1" else 1
        return 35 if slot < len(g.get("market_row", [])) else 1
    if space_id == "workshop":
        affordable = [b for b in g.get("workshop", [])[:4]
                      if p["coins"] >= b.get("cost", 99)]
        if affordable and _has_build_space(p):
            return 55
        if p["coins"] >= 3 and _has_forest(p):
            return 28
        return 12
    if space_id == "gs_fert":
        return 40 if plantable is False and seeds and p["fertilizer"] < 2 else 22
    if space_id == "gs_water":
        return 38 if _has_tendable_any(p) and p["water"] == 0 else 15
    if space_id == "trading":
        return 4  # NPC cancels there; only a last resort
    return 10


def _npc_pending_choice(g, p):
    """Pick the NPC's pending option id: sensible per kind, never a
    'back' (that would loop), always an enabled option."""
    opts = [o["id"] for o in pending_options(g) if o.get("enabled", True)]
    if not opts:
        return None
    kind = (g.get("pending") or {}).get("kind")
    if kind == "buy_seed":
        if g["round"] < ROUNDS:
            for s in ("pumpkin", "blueberry_bush", "strawberry", "wheat"):
                if f"buy:{s}" in opts and p["coins"] >= SEED_COST[s] + 1:
                    return f"buy:{s}"
            if "buy:strawberry" in opts and sum(p["seeds"].values()) == 0:
                return "buy:strawberry"
            if "buy:wheat" in opts and sum(p["seeds"].values()) == 0:
                return "buy:wheat"
        return "pass"
    if kind == "fields_bonus":
        if "bonus:water" in opts and _has_tendable_any(p) and p["water"] < 2:
            return "bonus:water"
        return "bonus:fert" if "bonus:fert" in opts else opts[0]
    if kind in ("fields", "ta_fields"):
        # Harvest a worthwhile crop pile (or anything in the last round),
        # else plant, else tend, else finish.
        harvest_pts = sum(
            HARVEST_PTS.get(cell.get("crop"), 0)
            if not (cell.get("crop") == "blueberry_bush"
                    and not cell.get("has_blueberry"))
            else 0
            for row in p["board"] for cell in row
            if _is_crop_anchor(cell))
        if "field:harvest" in opts and (
                harvest_pts >= 4 or g["round"] >= ROUNDS):
            return "field:harvest"
        if "field:plant" in opts:
            return "field:plant"
        # _can_tend only checks water > 0; tending strawberry costs 2,
        # so verify a crop is actually affordable or NPC loops
        # fields -> tend_pick (only Back) -> fields forever.
        free = kind == "ta_fields"
        can_tend = any(
            _is_crop_anchor(cell) and (
                (cell.get("crop") == "blueberry_bush"
                 and not cell.get("has_blueberry")
                 and (free or p["water"] >= TEND_WATER["blueberry_bush"]))
                or (cell.get("crop") in ("wheat", "strawberry")
                    and (free or p["water"] >= TEND_WATER[cell["crop"]])))
            for row in p["board"] for cell in row)
        if "field:tend" in opts and can_tend:
            return "field:tend"
        if "field:harvest" in opts:
            return "field:harvest"
        return "done"
    if kind in ("plant_pick", "plant_pick_free"):
        for s in ("pumpkin", "blueberry_bush", "strawberry", "wheat"):
            if f"plant:{s}" in opts:
                return f"plant:{s}"
    if kind == "workshop":
        builds = [o for o in opts if o.startswith("ws:build:")]
        if builds:
            best = max(builds, key=lambda o: g["workshop"][int(o.split(":")[2])].get("vp", 0))
            return best
        if "ws:clear" in opts and p["coins"] >= 4:
            return "ws:clear"
        if "ws:bucket" in opts and p["coins"] >= 3 and p["bucket_cap"] < 5:
            return "ws:bucket"
        return "done"
    if kind == "trading_pay":
        return "cancel"
    # Generic: first real option that makes progress.
    for o in opts:
        if o not in ("back", "done", "pass", "cancel"):
            return o
    return opts[0]


def npc_move(g, events=None, rng=None):
    """FB-0230: one NPC step — sunrise pick, wheelbarrow placement, or
    one pending choice — so autoplay can run until a human must act."""
    rng = rng or random.Random()
    cur = current_player(g)
    if cur is None or not cur.get("npc"):
        return "not-npc-turn"
    pi = g["turn_order"][g["turn_index"]]
    before = len(g.get("events", []))
    if g["phase"] == "sunrise":
        opts = sunrise_options(g, pi)
        if not opts:
            return "npc-has-no-move"
        best = max(opts, key=lambda o: _npc_sunrise_value(
            g["sunrise_display"][o["index"]]))
        err = pick_sunrise(g, pi, best["index"], rng)
    elif g["phase"] == "placement":
        opts = available_spaces(g, pi)
        if not opts:
            return "npc-has-no-move"
        best = max(opts, key=lambda o: _npc_space_value(g, cur, o["id"])
                   + rng.random() * 2)
        err = place_wheelbarrow(g, pi, best["id"], rng)
    elif g["phase"] in ("setup", "pending"):
        choice = _npc_pending_choice(g, cur)
        if choice is None:
            return "npc-has-no-move"
        err = apply_action(g, pi, choice, rng)
    else:
        return "not-npc-turn"
    if events is not None:
        events.extend(g.get("events", [])[before:])
    return err


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """FB-0230: keep playing NPC steps until a human must act (or the
    game ends) — same pattern as fugu/cafebaras autoplay_npcs.

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC step (the NPC-to-move frame,
    only when an NPC is actually about to act), then after each
    distinct NPC step npc_move makes - a setup choice, a sunrise
    pick, a wheelbarrow placement, and every pending choice answered
    (fields plant/tend/harvest sub-choices, buy-seed, workshop build,
    farmhouse/Rose sunrise choices) - so the caller can snapshot the
    board and the Mini App can tick through the sunrise/farm steps
    instead of seeing the turn land instantly. Steps that end a
    round land in the same frame as the action that triggered them.
    (Solo Mayor Gairy has no NPC seat: his frames come from the
    human move's on_step, threaded to _gairy_turn.) The last call
    sees the final state. on_step must not mutate the game."""
    guard = 0
    started = False
    while g.get("phase") in ("setup", "sunrise", "placement", "pending") and guard < 1000:
        guard += 1
        cur = current_player(g)
        if cur is None or not cur.get("npc"):
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        err = npc_move(g, events, rng=rng)
        if err:
            if events is not None:
                events.append(f"⛔ NPC error: {err}")
            break
        if on_step is not None:
            on_step(g)
    return None


RULES = (
    "Harvest (1-4p, 4 rounds). Setup: each player is dealt 2 character cards and 2 farmhouse tiles and chooses 1 of each (the others return to the box); 6 building tiles lie face-down (forest side) on each farm board. Each round: sunrise pick (lowest first) swaps your sunrise tile and triggers its bonus; "
    "then in sunrise order place 3 wheelbarrows to take actions. "
    "General Store: +1 fertilizer / fill bucket for 1 coin / buy seeds (wheat1 strawberry2 blueberry bush3 pumpkin4). "
    "Fields: pay round coins for 3-action slot, or take 1 action and gain +1 water/fertilizer; actions are Plant (pay fert), Tend (pay water, add crop/blueberry), Harvest (remove all crops for coins/VP/fert; bush stays). "
    "Workshop: upgrade bucket 1c, clear forest 2c + die reward, build building. Farmer's Market: take tile bonus. "
    "Trading Post: pay 1 seed / 2 fert / 3 water then mimic Fields / clear forest / upgrade seed. "
    "End: building VP + end bonuses + 1VP per unharvested crop (+2 bush, blueberry counts) + 1VP per 2 coins. Most VP wins. "
    "Solo: Mayor Gairy the Interrupting Cow is dealt his own sunrise tile each round and, interleaved in sunrise order, reveals 2 Gairy tiles per turn to block action spaces (6 wheelbarrows); your score is compared to the solo bands."
)
