"""Tokaido Duo engine: pure rules/logic, no Telegram, no I/O.

2 players, each controlling a Pilgrim, a Merchant and an Artist on
Shikoku. Each round the first picker rolls 3 dice (one per character),
draft is 1-2-1, each chosen character must move the exact die value.
First to trigger an end condition (Temple 9, Garden 6, 6th gold slab,
10th Painting gifted) finishes the round, then scores:
Faith = Temple x Garden, Commerce = gold-slab points, Culture = points
for Paintings gifted.

Sources: official Funforge rulebook
(sources/tokaidoduo/rulebook.pdf) and BGA help
(en.doc.boardgamearena.com/Gamehelptokaidoduo). Board layout, dice,
Culture table and Boutique set verified from a live BGA table
(spectated, no login) and the BGA sprite sheets, release
261120-2009, game ID 2337:
- DICE_FACES from spriteDes.jpg (240x120) + live game log.
- CULTURE_POINTS from spritePlateauxJoueurs.png + live player
  panels (1 gift = 2 pts ... 10 gifts = 40).
- BOUTIQUE_TOKENS read face-up on a live table: Pottery-3/4,
  Fan-3/2, Doll-3 x2, Kimono-4 x2.
- STATIONS: ring order read from the board image, clockwise from
  the SE Coastal town; counts 8 coastal / 13 temple / 7 garden /
  5 hot spring / 4 seashore = 37. The large scenic circle at the
  top-left counts as a Hot Spring station (the Pilgrim start
  marker is on it); the small white circles are start markers,
  not stations, and the three blue circles on the right edge are
  Wave-tile slots, not stations.
"""
import copy
import random

# --- verified from BGA, release 261120-2009 (see module docstring) ---
DICE_FACES = {"pilgrim": [1, 2, 3, 4, 2, 3],
              "merchant": [1, 2, 3, 1, 2, 3],
              "artist": [1, 2, 3, 1, 1, 2]}
CULTURE_POINTS = [0, 2, 4, 7, 10, 14, 18, 23, 28, 34, 40]  # by Paintings gifted
BOUTIQUE_TOKENS = [("pottery", 3), ("pottery", 4), ("fan", 3), ("fan", 2),
                   ("doll", 3), ("doll", 3), ("kimono", 4), ("kimono", 4)]

GOLD_POINTS = [0, 5, 11, 18, 26, 35, 45]  # by gold slabs, 0..6
WARE_TYPES = ("kimono", "pottery", "doll", "fan")
WARE_BAG = (["kimono"] * 5 + ["pottery"] * 6 + ["doll"] * 7 + ["fan"] * 8)
WARE_EMOJI = {"kimono": "👘", "pottery": "🏺", "doll": "🎎", "fan": "🪭"}
# WARE_EMOJI is still used in the Telegram chat board (board_lines).
# The Mini App shows the real BGA commerce tokens instead (FB-0044):
# spriteJetonCommerce.jpg -> assets/tokaidoduo/images/tokaidoduo-commerce.webp, 6 panels
# (pottery 4/3, fan 3/2, doll 3, kimono 4), picked by tdWare() in
# assets/tokaidoduo/scripts/tokaidoduo.js from the boutique's (ware, price).
CHARACTERS = ("pilgrim", "merchant", "artist")
CHAR_EMOJI = {"pilgrim": "⛩️", "merchant": "💰", "artist": "🎨"}

# Pilgrim ring, clockwise from the SE Coastal town (near the compass).
# kind: coastal | temple | garden | hotspring | seashore
STATIONS = [
    "coastal", "temple", "garden", "hotspring", "coastal", "temple",
    "seashore", "temple", "garden", "coastal", "temple", "hotspring",
    "seashore", "coastal", "temple", "garden", "temple", "garden",
    "coastal", "temple", "hotspring", "hotspring", "temple", "coastal",
    "seashore", "temple", "temple", "coastal", "garden", "hotspring",
    "temple", "coastal", "seashore", "garden", "garden", "temple",
    "temple",
]
assert len(STATIONS) == 37
# Coastal towns are also Pilgrim stations; town id is "c_<station>".
COASTAL_STATIONS = [i for i, k in enumerate(STATIONS) if k == "coastal"]
assert COASTAL_STATIONS == [0, 4, 9, 13, 18, 23, 27, 31]

# Merchant towns: 4 Mountain towns (draw value) + 8 Coastal towns.
MOUNTAIN_DRAW = {"m_w": 4, "m_cl": 3, "m_c": 3, "m_e": 2}
MOUNTAIN_NAMES = {"m_w": "West Mountain", "m_cl": "Centre-Left Mountain",
                  "m_c": "Centre Mountain", "m_e": "East Mountain"}
TOWN_EDGES = [
    ("m_w", "m_cl"), ("m_cl", "m_c"), ("m_c", "m_e"),
    ("m_w", "c_18"), ("m_w", "c_13"),
    ("m_cl", "c_23"), ("m_cl", "c_9"),
    ("m_c", "c_27"), ("m_c", "c_4"),
    ("m_e", "c_31"), ("m_e", "c_0"),
]
TOWN_ADJ = {}
for _a, _b in TOWN_EDGES:
    TOWN_ADJ.setdefault(_a, []).append(_b)
    TOWN_ADJ.setdefault(_b, []).append(_a)
for _t in list(MOUNTAIN_DRAW) + [f"c_{s}" for s in COASTAL_STATIONS]:
    TOWN_ADJ.setdefault(_t, [])

def town_name(t):
    if t in MOUNTAIN_NAMES:
        return MOUNTAIN_NAMES[t]
    if t.startswith("c_"):
        return f"Coastal town {int(t[2:])}"
    return t

# Artist zones, clockwise from NW. Icon per zone, adjacency derived
# from the board geometry: zones are the 8 interior faces of the
# trade-route graph + outer ring (see module docstring / faces in
# research notes). ZONE_SPACES lists, per zone, the towns and the
# Pilgrim-ring stations surrounding it (for Paint counting).
ZONES = [
    {"icon": "moon", "name": "Moon (NW)"},
    {"icon": "mountain", "name": "Mountain (N)"},
    {"icon": "waterfall", "name": "Waterfall (NE)"},
    {"icon": "bamboo", "name": "Bamboo (E)"},
    {"icon": "mountain", "name": "Mountain (SE)"},
    {"icon": "moon", "name": "Moon (S)"},
    {"icon": "bamboo", "name": "Bamboo (SW)"},
    {"icon": "waterfall", "name": "Waterfall (W)"},
]
ZONE_ICON_EMOJI = {"moon": "🌙", "mountain": "⛰️", "waterfall": "🌊", "bamboo": "🎋"}
ZONE_ADJ = {
    0: [7, 6, 1], 1: [0, 2, 5], 2: [1, 4, 3], 3: [2, 4],
    4: [2, 3, 5], 5: [4, 6, 1], 6: [5, 7, 0], 7: [6, 0],
}
ZONE_SPACES = [
    {"towns": ["c_18", "c_23", "m_cl", "m_w"], "stations": [19, 20, 21, 22]},
    {"towns": ["c_23", "c_27", "m_c", "m_cl"], "stations": [24, 25, 26]},
    {"towns": ["c_27", "c_31", "m_e", "m_c"], "stations": [28, 29, 30]},
    {"towns": ["c_31", "c_0", "m_e"], "stations": [32, 33, 34, 35, 36]},
    {"towns": ["c_0", "c_4", "m_c", "m_e"], "stations": [1, 2, 3]},
    {"towns": ["c_4", "c_9", "m_cl", "m_c"], "stations": [5, 6, 7, 8]},
    {"towns": ["c_9", "c_13", "m_w", "m_cl"], "stations": [10, 11, 12]},
    {"towns": ["c_13", "c_18", "m_w"], "stations": [14, 15, 16, 17]},
]
# Zone centres / town positions (% of board image) for the Mini App.
# The board art is displayed rotated -90deg (portrait), exactly as
# BGA does (#tdn-board:before rotate(-90deg)), so these are in the
# rotated frame: new_x = old_y, new_y = 100 - old_x.
ZONE_POS = [(37, 73), (38, 52), (37, 34), (45, 24),
            (62, 34), (70, 52), (70, 73), (55, 83)]
# FB-0043: the Merchant pawn did not sit on its arrival town — the
# four Mountain towns were still guessed (rotated) positions, off by
# up to ~13% of the board (m_cl and m_w landed in empty space, m_w
# even on the wrong town's cluster). They are now measured off
# tokaidoduo-board.webp: each is the centre of its drawn gold circle
# (the cluster of houses around it is the town; the badge on it is
# the MOUNTAIN_DRAW value — 2 for m_e, 3 for m_c and m_cl, 4 for m_w).
# The coastal entries were measured the same way in FB-0042 and are
# the centres of the coastal town icons (== STATION_POS, see below).
TOWN_POS = {"m_w": (49.7, 80.0), "m_cl": (50.8, 65.5), "m_c": (56.8, 46.3), "m_e": (41.8, 30.5),
            "c_0": (72.5, 20.4), "c_4": (93.3, 44.0), "c_9": (74.5, 66.7), "c_13": (77.6, 88.1),
            "c_18": (29.7, 85.4), "c_23": (16.7, 66.6), "c_27": (27.9, 45.9), "c_31": (9.1, 24.4)}
# Pilgrim-ring station centres (% of the portrait board image, 789x1600),
# measured off tokaidoduo-board.webp: each entry is the centre of that
# station's drawn medallion (disc + bowl). FB-0042: the Mini App used to
# place the Pilgrim on a guessed ellipse (see tdStationPos), which missed
# the drawn medallions by up to ~15% of the board — the ring is not an
# ellipse, it bulges around the four villages and dips to the big Hot
# Spring circle — so the pawn floated off the stations. The coastal
# entries equal TOWN_POS (same town icon). Note the board art also shows
# a fifth blue seashore medallion at the very bottom (62.7%, 96.1%):
# it is NOT one of the 37 BGA spaces (BGA help: "outer ring of 37
# spaces"), so it has no station number here.
STATION_POS = [(72.5, 20.4), (78.1, 27.8), (76.0, 34.8), (86.6, 38.8),
               (93.3, 44.0), (91.5, 49.0), (80.5, 50.2), (77.8, 55.6),
               (73.8, 60.4), (74.5, 66.7), (84.0, 70.8), (88.1, 76.6),
               (85.3, 83.1), (77.6, 88.1), (67.4, 90.9), (54.0, 93.0),
               (43.7, 94.4), (34.2, 90.5), (29.7, 85.4), (26.6, 78.5),
               (12.2, 81.0), (18.4, 73.8), (8.9, 70.1), (16.7, 66.6),
               (26.2, 62.3), (31.3, 57.1), (31.2, 51.1), (27.9, 45.9),
               (22.8, 39.5), (16.3, 34.9), (7.2, 30.9), (9.1, 24.4),
               (16.7, 17.1), (28.4, 14.9), (40.1, 14.5), (48.2, 18.9),
               (60.6, 16.9)]
assert len(STATION_POS) == len(STATIONS) == 37
for _s in COASTAL_STATIONS:
    assert STATION_POS[_s] == TOWN_POS["c_%d" % _s], _s
# Centres of the wrapped-package symbols in the dashed boxes at the
# board edge, one per coastal town (measured off tokaidoduo-board.webp).
# The boutique pill sits exactly over its town's package (FB-0014),
# not offset towards the board centre.
PACKAGE_POS = {"c_0": (88, 15), "c_4": (91, 33), "c_9": (90, 63), "c_13": (81, 95),
               "c_18": (19, 91), "c_23": (9, 60), "c_27": (9, 47), "c_31": (9, 11)}
# Centres of the three dashed Wave-tile slots at the top of the board
# (measured off tokaidoduo-board.webp, % of the portrait board):
# left to right = pilgrim, merchant, artist. FB-0029: the face-up
# Wave tile for each character sits in its slot as the real token
# art from sources/tokaidoduo/bga/spriteVagues.jpg.
WAVE_POS = {"pilgrim": (40.4, 8.0), "merchant": (49.9, 8.0), "artist": (59.4, 8.0)}
# Index of each Wave side in the tokaidoduo-waves.webp sprite strip
# (spriteVagues.jpg, left to right): pilgrim hasty/tranquil,
# merchant crafty/robust, artist proficient/inspired.
WAVE_SPRITE = {"pilgrim": {"hasty": 0, "tranquil": 1},
               "merchant": {"crafty": 2, "robust": 3},
               "artist": {"proficient": 4, "inspired": 5}}
# Pending kinds where the meeple has NOT moved yet, so the die pick
# can still be cancelled (FB-0030). Later pendings (wave_take, sell,
# keep_wares, artist_action, hotspring) come after the move: committed.
CANCELLABLE_PENDING = ("pilgrim_wave", "merchant_dest", "artist_dest")

# Starting positions: opposite sides. Pilgrim starts are the two
# Temple stations marked with a parasol, Merchant starts the two
# Coastal towns marked with a grid, Artist starts the two zones
# marked with a paintbrush.
STARTS = [
    {"pilgrim": 1, "merchant": "c_0", "artist": 3},
    {"pilgrim": 22, "merchant": "c_18", "artist": 0},
]
PAINTING_TILES = {"purple": (["moon"] * 3 + ["waterfall"] * 3 +
                             ["mountain"] * 2 + ["bamboo"] * 2),
                  "green": (["moon"] * 2 + ["waterfall"] * 2 +
                            ["mountain"] * 3 + ["bamboo"] * 3)}
WAVES = {
    "pilgrim": [("hasty", "Hasty: move +1"), ("tranquil", "Tranquil: move -1")],
    "merchant": [("crafty", "Crafty: +1 coin per Ware sold"),
                 ("robust", "Robust: draw +1 Ware, store 6")],
    "artist": [("proficient", "Proficient: reveal +1 tile when Painting"),
               ("inspired", "Inspired: Gift any icon on your path")],
}


def new_player(user_id, name, color=""):
    return {
        "user_id": int(user_id), "name": name, "color": color,
        "pilgrim_pos": 0, "temple": 1, "garden": 1,
        "merchant_pos": "c_0", "artist_zone": 0,
        "wares": [], "coins": 0, "gold": 0,
        "paintings": [], "gifted": 0,
        "waves": {"pilgrim": None, "merchant": None, "artist": None},
    }


def new_game(chat_id, creator_id, creator_name):
    return {
        "chat_id": int(chat_id), "created_by": int(creator_id),
        "players": [new_player(creator_id, creator_name)],
        "phase": "lobby", "round": 0, "first_picker": 0,
        "pick_index": 0, "dice": {}, "dice_taken": [],
        "pick_char": None, "pick_value": 0, "pick_path": [],
        "pending": None, "hot_spring": None, "hot_spring_gained": None,
        "waves_board": [], "boutiques": {}, "ware_bag": [],
        "end_triggered": False, "end_reason": "",
        "winner": None, "scores": None,
        "log": [], "board_message_id": None,
    }


def name_of(g, pid):
    return g["players"][pid]["name"] if 0 <= pid < len(g["players"]) else "?"


def start_game(g, events, rng=None):
    if len(g["players"]) != 2:
        return "Tokaido Duo needs exactly 2 players."
    r = rng or random
    for i, p in enumerate(g["players"]):
        p["color"] = "purple" if i == 0 else "green"
        p["pilgrim_pos"] = STARTS[i]["pilgrim"]
        p["merchant_pos"] = STARTS[i]["merchant"]
        p["artist_zone"] = STARTS[i]["artist"]
        p["temple"] = 1
        p["garden"] = 1
        p["wares"] = []
        p["coins"] = 0
        p["gold"] = 0
        p["gifted"] = 0
        p["waves"] = {"pilgrim": None, "merchant": None, "artist": None}
        tiles = list(PAINTING_TILES[p["color"]])
        r.shuffle(tiles)
        p["paintings"] = [{"icon": t, "revealed": False, "gifted": False}
                          for t in tiles]
    boutiques = list(BOUTIQUE_TOKENS)
    r.shuffle(boutiques)
    g["boutiques"] = {f"c_{s}": {"ware": w, "price": pr}
                      for s, (w, pr) in zip(COASTAL_STATIONS, boutiques)}
    g["ware_bag"] = list(WARE_BAG)
    r.shuffle(g["ware_bag"])
    g["waves_board"] = []
    for ch in CHARACTERS:
        side = r.choice(WAVES[ch])[0]
        g["waves_board"].append({"char": ch, "side": side})
    g["hot_spring"] = None
    g["hot_spring_gained"] = None
    g["end_triggered"] = False
    g["end_reason"] = ""
    g["winner"] = None
    g["scores"] = None
    g["phase"] = "play"
    g["round"] = 1
    g["first_picker"] = 0
    g["log"] = []
    events.append("🗾 Tokaido Duo! Each player has a Pilgrim, a Merchant and an Artist.")
    events.append(f"🎲 {name_of(g, 0)} rolls first - pick a die, move that character.")
    _start_round(g, events, rng)
    return None


def _start_round(g, events, rng=None):
    r = rng or random
    g["dice"] = {ch: r.choice(DICE_FACES[ch]) for ch in CHARACTERS}
    g["dice_taken"] = []
    g["pick_index"] = 0
    g["pick_char"] = None
    g["pending"] = None
    events.append("🎲 Dice: " + ", ".join(
        f"{CHAR_EMOJI[ch]} {g['dice'][ch]}" for ch in CHARACTERS) + ".")


def pick_order(g):
    fp = g["first_picker"]
    return [fp, 1 - fp, fp]


def current_picker(g):
    if g["phase"] != "play" or g.get("pending"):
        # pending choices belong to the player who made the pick
        if g.get("pending"):
            return g["pending"]["by"]
        return None
    if g["pick_index"] >= 3:
        return None
    return pick_order(g)[g["pick_index"]]


def available_dice(g):
    return [ch for ch in CHARACTERS if ch not in g["dice_taken"]]


# --- scoring ---

def faith_score(p):
    return p["temple"] * p["garden"]


def commerce_score(p):
    return GOLD_POINTS[min(p["gold"], 6)]


def culture_score(p):
    return CULTURE_POINTS[min(p["gifted"], 10)]


def scores(g):
    out = []
    for p in g["players"]:
        out.append({"faith": faith_score(p), "commerce": commerce_score(p),
                    "culture": culture_score(p),
                    "total": faith_score(p) + commerce_score(p) + culture_score(p),
                    "coins": p["coins"]})
    return out


def _check_end(g, events):
    if g["end_triggered"]:
        return
    for i, p in enumerate(g["players"]):
        if p["temple"] >= 9:
            g["end_triggered"] = True
            g["end_reason"] = f"{name_of(g, i)} completed the Temple track"
        elif p["garden"] >= 6:
            g["end_triggered"] = True
            g["end_reason"] = f"{name_of(g, i)} completed the Garden track"
        elif p["gold"] >= 6:
            g["end_triggered"] = True
            g["end_reason"] = f"{name_of(g, i)} gained a 6th gold slab"
        elif p["gifted"] >= 10:
            g["end_triggered"] = True
            g["end_reason"] = f"{name_of(g, i)} gifted their last Painting"
        if g["end_triggered"]:
            events.append(f"🏁 End of game triggered: {g['end_reason']} - finish this round!")
            return


def _finish_game(g, events):
    g["phase"] = "game_end"
    sc = scores(g)
    g["scores"] = sc
    best = max(s["total"] for s in sc)
    winners = [i for i, s in enumerate(sc) if s["total"] == best]
    if len(winners) == 1:
        g["winner"] = winners[0]
    else:
        most_coins = max(sc[i]["coins"] for i in winners)
        winners = [i for i in winners if sc[i]["coins"] == most_coins]
        g["winner"] = winners[0] if len(winners) == 1 else None
    for i, p in enumerate(g["players"]):
        s = sc[i]
        events.append(f"📊 {name_of(g, i)}: Faith {s['faith']} + Commerce {s['commerce']} "
                      f"+ Culture {s['culture']} = {s['total']} pts")
    if g["winner"] is None:
        events.append("🤝 Shared victory - tied on points and coins!")
    else:
        events.append(f"🏆 {name_of(g, g['winner'])} wins Tokaido Duo!")


def _advance_pick(g, events, rng=None):
    """Move to the next pick in the round, or the next round / game end."""
    if g["phase"] != "play":
        return
    g["pick_char"] = None
    g["pick_value"] = 0
    g["pick_path"] = []
    g["pending"] = None
    g["pick_repeat"] = False
    g["pick_index"] += 1
    if g["pick_index"] < 3:
        nxt = pick_order(g)[g["pick_index"]]
        events.append(f"👉 {name_of(g, nxt)} picks a die.")
        return
    if g["end_triggered"]:
        _finish_game(g, events)
        return
    g["round"] += 1
    g["first_picker"] = 1 - g["first_picker"]
    events.append(f"🎲 Round {g['round']} - {name_of(g, g['first_picker'])} rolls first.")
    _start_round(g, events, rng)


# --- helpers: coins / wares ---

def _convert_coins(g, pid, events):
    p = g["players"][pid]
    while p["coins"] >= 10 and p["gold"] < 6:
        p["coins"] -= 10
        p["gold"] += 1
        events.append(f"🪙 {name_of(g, pid)} trades 10 coins for a gold slab "
                      f"({p['gold']}/6, {commerce_score(p)} pts).")
        _check_end(g, events)


def ware_cap(p):
    return 6 if p["waves"].get("merchant") == "robust" else 5


def _draw_wares(g, pid, n, events, rng=None):
    r = rng or random
    p = g["players"][pid]
    drawn = []
    for _ in range(n):
        if not g["ware_bag"]:
            break
        drawn.append(g["ware_bag"].pop(r.randrange(len(g["ware_bag"]))))
    if drawn:
        p["wares"].extend(drawn)
        events.append(f"🎒 {name_of(g, pid)} draws {len(drawn)} Ware(s): " +
                      ", ".join(WARE_EMOJI[w] for w in drawn) + ".")
    return drawn


# --- movement: exact-length simple paths ---

def _simple_paths(adj, start, length):
    """All nodes reachable from start in exactly `length` steps,
    never revisiting a node. Returns {node: [path, ...]}."""
    results = {}

    def walk(node, path):
        if len(path) - 1 == length:
            results.setdefault(node, []).append(list(path))
            return
        for nb in adj.get(node, []):
            if nb in path:
                continue
            walk(nb, path + [nb])

    walk(start, [start])
    return results


def pilgrim_destinations(g, pid, value):
    """Pilgrim moves clockwise `value` stations, jumping over an
    occupied landing station to the next empty one. Returns the
    (single) landing station, or None if the ring were full."""
    p = g["players"][pid]
    occupied = set()
    for q in g["players"]:
        occupied.add(q["pilgrim_pos"])
        if q["merchant_pos"].startswith("c_"):
            occupied.add(int(q["merchant_pos"][2:]))
    landing = (p["pilgrim_pos"] + value) % len(STATIONS)
    for _ in range(len(STATIONS)):
        if landing not in occupied:
            return landing
        landing = (landing + 1) % len(STATIONS)
    return None


def merchant_destinations(g, pid, value):
    p = g["players"][pid]
    paths = _simple_paths(TOWN_ADJ, p["merchant_pos"], value)
    out = {}
    for dest, plist in paths.items():
        # Coastal towns hold one meeple at a time (Merchant or Pilgrim).
        if dest.startswith("c_"):
            st = int(dest[2:])
            blocked = False
            for q in g["players"]:
                if q["pilgrim_pos"] == st:
                    blocked = True
                if q is not p and q["merchant_pos"] == dest:
                    blocked = True
            if blocked:
                continue
        out[dest] = plist[0]
    return out


def artist_destinations(g, pid, value):
    p = g["players"][pid]
    paths = _simple_paths(ZONE_ADJ, p["artist_zone"], value)
    return {z: plist[0] for z, plist in paths.items()}


def zone_meeple_count(g, pid, zone):
    """Other meeples (any player, any character except this player's
    Artist) in the arrival zone: towns + ring stations around it."""
    spec = ZONE_SPACES[zone]
    towns = set(spec["towns"])
    stations = set(spec["stations"])
    count = 0
    for i, q in enumerate(g["players"]):
        if q["merchant_pos"] in towns:
            count += 1
        if q["pilgrim_pos"] in stations:
            count += 1
        if i != pid and q["artist_zone"] == zone:
            count += 1
        if i == pid and False:
            pass
    # The moving Artist itself is already in the zone; it does not count.
    return count


# --- picking a die and moving ---

def pick_die(g, pid, char, events, rng=None):
    if g["phase"] != "play":
        return "Game is not in progress."
    if g.get("pending"):
        return "Resolve the pending choice first."
    if current_picker(g) != pid:
        return "Not your pick."
    if char not in CHARACTERS:
        return "Unknown character."
    if char in g["dice_taken"]:
        return "That die is already taken."
    g["dice_taken"].append(char)
    g["pick_char"] = char
    g["pick_value"] = g["dice"][char]
    g["pick_path"] = []
    g["repeating"] = False
    events.append(f"🎲 {name_of(g, pid)} takes the {CHAR_EMOJI[char]} die "
                  f"({g['dice'][char]}) - move the {char}.")
    return _begin_move(g, pid, events, rng)


def cancel_pick(g, pid, events):
    """Undo a die pick while the move is still uncommitted (FB-0030):
    a destination choice is pending, so the meeple has not moved yet.
    The die goes back in the pool and the same player picks again.
    After the move the pick is committed and cannot be cancelled.
    A Hot Spring repeat cancelled this way gives the token back."""
    if g["phase"] != "play":
        return "Game is not in progress."
    pend = g.get("pending")
    if not pend or pend["by"] != pid:
        return "Nothing to cancel."
    if pend["kind"] not in CANCELLABLE_PENDING:
        return "The move is already done - it cannot be cancelled."
    char = g.get("pick_char")
    if char in g["dice_taken"]:
        g["dice_taken"].remove(char)
    if g.get("pick_repeat") and g.get("hot_spring") is None:
        g["hot_spring"] = pid
        g["hot_spring_gained"] = (g["round"], g["pick_index"])
    g["pick_repeat"] = False
    g["pick_char"] = None
    g["pick_value"] = 0
    g["pick_path"] = []
    g["pending"] = None
    events.append(f"↩️ {name_of(g, pid)} cancels the {CHAR_EMOJI.get(char, '')}{char} "
                  f"pick - the die is back in the pool.")
    return None


def _begin_move(g, pid, events, rng=None):
    char = g["pick_char"]
    value = g["pick_value"]
    p = g["players"][pid]
    if char == "pilgrim":
        wave = p["waves"].get("pilgrim")
        opts = [value]
        if wave == "hasty":
            opts.append(value + 1)
        elif wave == "tranquil" and value > 1:
            opts.append(value - 1)
        opts = sorted(set(d for d in opts if d >= 1))
        if len(opts) > 1:
            g["pending"] = {"kind": "pilgrim_wave", "by": pid,
                            "options": opts}
            return None
        return _move_pilgrim(g, pid, opts[0], events, rng)
    if char == "merchant":
        dests = merchant_destinations(g, pid, value)
        if not dests:
            events.append(f"💰 {name_of(g, pid)} has no Merchant path of "
                          f"exactly {value} - no move, no action.")
            return _after_arrival(g, pid, events, rng)
        if len(dests) == 1:
            return _move_merchant(g, pid, next(iter(dests)), events, rng)
        g["pending"] = {"kind": "merchant_dest", "by": pid,
                        "options": sorted(dests)}
        return None
    # artist
    dests = artist_destinations(g, pid, value)
    if not dests:
        events.append(f"🎨 {name_of(g, pid)} has no Artist path of "
                      f"exactly {value} - no move, no action.")
        return _after_arrival(g, pid, events, rng)
    if len(dests) == 1:
        return _move_artist(g, pid, next(iter(dests)), events, rng)
    g["pending"] = {"kind": "artist_dest", "by": pid,
                    "options": sorted(dests)}
    return None


def _after_arrival(g, pid, events, rng=None):
    """Offer the Hot Spring repeat if held and eligible, else next pick."""
    if g["phase"] != "play":
        return None
    if g.get("pending"):
        return None
    if not g.get("repeating") and g.get("hot_spring") == pid:
        gained = g.get("hot_spring_gained")
        now = (g["round"], g["pick_index"])
        if gained != now:
            g["pending"] = {"kind": "hotspring", "by": pid}
            return None
    return _advance_pick(g, events, rng)


def _move_pilgrim(g, pid, distance, events, rng=None):
    p = g["players"][pid]
    g["pick_distance"] = distance
    landing = pilgrim_destinations(g, pid, distance)
    if landing is None:
        events.append("⛩️ No empty Pilgrim station - no move.")
        return _after_arrival(g, pid, events, rng)
    p["pilgrim_pos"] = landing
    kind = STATIONS[landing]
    events.append(f"⛩️ {name_of(g, pid)}'s Pilgrim moves {distance} to "
                  f"station {landing} ({kind}).")
    if kind == "coastal":
        b = g["boutiques"].get(f"c_{landing}", {})
        coins = b.get("price", 2)
        p["coins"] += coins
        events.append(f"🏘️ Coastal town: +{coins} coins "
                      f"({WARE_EMOJI.get(b.get('ware'), '')}{b.get('ware', '')} boutique).")
        _convert_coins(g, pid, events)
        return _after_arrival(g, pid, events, rng)
    if kind == "temple":
        p["temple"] = min(9, p["temple"] + 1)
        events.append(f"⛩️ Temple: {name_of(g, pid)} advances to {p['temple']}/9.")
        _check_end(g, events)
        return _after_arrival(g, pid, events, rng)
    if kind == "garden":
        p["garden"] = min(6, p["garden"] + 1)
        events.append(f"🌳 Garden: {name_of(g, pid)} advances to {p['garden']}/6.")
        _check_end(g, events)
        return _after_arrival(g, pid, events, rng)
    if kind == "hotspring":
        if g.get("hot_spring") == pid:
            events.append("♨️ Hot Spring: you already hold the token - nothing happens.")
        else:
            prev = g.get("hot_spring")
            g["hot_spring"] = pid
            g["hot_spring_gained"] = (g["round"], g["pick_index"])
            events.append("♨️ Hot Spring: " + (f"{name_of(g, pid)} steals the token!"
                          if prev is not None else f"{name_of(g, pid)} takes the token!") +
                          " Use it on a future pick to repeat a move.")
        return _after_arrival(g, pid, events, rng)
    # seashore
    return _seashore(g, pid, events, rng)


def _seashore(g, pid, events, rng=None):
    p = g["players"][pid]
    if all(v is not None for v in p["waves"].values()):
        events.append("🌊 Seashore: you already hold all 3 Wave tiles - no effect.")
        return _after_arrival(g, pid, events, rng)
    board_chars = [w["char"] for w in g["waves_board"]]
    opp = g["players"][1 - pid]
    steal_chars = [ch for ch in CHARACTERS
                   if opp["waves"].get(ch) is not None and ch not in board_chars]
    if not board_chars and not steal_chars:
        events.append("🌊 Seashore: no Wave tiles left to take.")
        return _after_arrival(g, pid, events, rng)
    g["pending"] = {"kind": "wave_take", "by": pid,
                    "board": board_chars, "steal": steal_chars}
    return None


def _take_wave(g, pid, value, events):
    p = g["players"][pid]
    opp = g["players"][1 - pid]
    if value.startswith("board:"):
        ch = value[6:]
        tile = next((w for w in g["waves_board"] if w["char"] == ch), None)
        if not tile:
            return "That Wave tile is not on the board."
        g["waves_board"].remove(tile)
        p["waves"][ch] = tile["side"]
        events.append(f"🌊 {name_of(g, pid)} takes the {ch} Wave tile "
                      f"({tile['side']}).")
    elif value.startswith("steal:"):
        ch = value[6:]
        side = opp["waves"].get(ch)
        if not side:
            return "Your opponent does not hold that Wave tile."
        opp["waves"][ch] = None
        p["waves"][ch] = side
        if ch == "merchant" and side == "robust" and len(opp["wares"]) > 5:
            # Robust loss while holding 6: return 1 Ware to the bag.
            w = opp["wares"].pop()
            g["ware_bag"].append(w)
            events.append(f"🎒 {name_of(g, 1 - pid)} loses Robust with 6 Wares - "
                          f"returns a {WARE_EMOJI[w]}{w} to the bag.")
        events.append(f"🌊 {name_of(g, pid)} steals the {ch} Wave tile ({side})!")
    else:
        return "Unknown Wave tile."
    return None


def _move_merchant(g, pid, dest, events, rng=None):
    p = g["players"][pid]
    paths = merchant_destinations(g, pid, g["pick_value"])
    g["pick_path"] = paths.get(dest, [p["merchant_pos"], dest])
    p["merchant_pos"] = dest
    events.append(f"💰 {name_of(g, pid)}'s Merchant moves to {town_name(dest)}.")
    if dest in MOUNTAIN_DRAW:
        n = MOUNTAIN_DRAW[dest]
        if p["waves"].get("merchant") == "robust":
            n += 1
        _draw_wares(g, pid, n, events, rng)
        if len(p["wares"]) > ware_cap(p):
            g["pending"] = {"kind": "keep_wares", "by": pid}
            return None
        return _after_arrival(g, pid, events, rng)
    # coastal town: sell matching Wares (optional)
    b = g["boutiques"].get(dest, {})
    matching = [w for w in p["wares"] if w == b.get("ware")]
    if not matching:
        events.append(f"🏘️ Coastal town: no {b.get('ware', '')} to sell "
                      f"(boutique: {WARE_EMOJI.get(b.get('ware'), '')}{b.get('ware', '')} "
                      f"for {b.get('price', 2)} coins).")
        return _after_arrival(g, pid, events, rng)
    g["pending"] = {"kind": "sell", "by": pid, "town": dest}
    return None


def _move_artist(g, pid, dest, events, rng=None):
    p = g["players"][pid]
    paths = artist_destinations(g, pid, g["pick_value"])
    g["pick_path"] = paths.get(dest, [p["artist_zone"], dest])
    p["artist_zone"] = dest
    z = ZONES[dest]
    events.append(f"🎨 {name_of(g, pid)}'s Artist moves to the "
                  f"{z['name']} zone {ZONE_ICON_EMOJI[z['icon']]}.")
    g["pending"] = {"kind": "artist_action", "by": pid}
    return None


def _gift_eligible(g, pid):
    p = g["players"][pid]
    top = next((t for t in p["paintings"] if t["revealed"] and not t["gifted"]), None)
    if not top:
        return False
    if p["waves"].get("artist") == "inspired":
        icons = {ZONES[z]["icon"] for z in g.get("pick_path", [])}
        return top["icon"] in icons
    return top["icon"] == ZONES[p["artist_zone"]]["icon"]


def _do_paint(g, pid, events):
    p = g["players"][pid]
    n = zone_meeple_count(g, pid, p["artist_zone"])
    if p["waves"].get("artist") == "proficient":
        n += 1
    remaining = [t for t in p["paintings"] if not t["revealed"]]
    n = min(n, len(remaining))
    for t in remaining[:n]:
        t["revealed"] = True
    events.append(f"🎨 {name_of(g, pid)} Paints: reveals {n} Painting tile(s) "
                  f"({zone_meeple_count(g, pid, p['artist_zone'])} other meeple(s) "
                  f"in the zone).")
    return None


def _do_gift(g, pid, events):
    p = g["players"][pid]
    top = next((t for t in p["paintings"] if t["revealed"] and not t["gifted"]), None)
    if not top:
        return "No revealed Painting to gift."
    top["gifted"] = True
    p["gifted"] += 1
    events.append(f"🎁 {name_of(g, pid)} gifts a {ZONE_ICON_EMOJI[top['icon']]} "
                  f"Painting ({p['gifted']}/10, {culture_score(p)} Culture pts).")
    _check_end(g, events)
    return None


# --- pending choices ---

def pending_options(g, pid):
    pend = g.get("pending")
    if not pend or pend["by"] != pid:
        return []
    kind = pend["kind"]
    if kind == "pilgrim_wave":
        v = g["pick_value"]
        # FB-0015: each distance also carries its landing station, so the
        # Mini App can highlight it on the board and let the player tap it.
        opts = [{"value": f"dist:{d}", "label": f"Move {d} station(s)",
                 "station": pilgrim_destinations(g, pid, d)}
                for d in pend["options"]]
        return opts
    if kind == "merchant_dest":
        return [{"value": f"dest:{t}", "label": town_name(t)}
                for t in pend["options"]]
    if kind == "artist_dest":
        return [{"value": f"dest:{z}",
                 "label": f"{ZONES[z]['name']} {ZONE_ICON_EMOJI[ZONES[z]['icon']]}"}
                for z in pend["options"]]
    if kind == "wave_take":
        opts = []
        for ch in pend.get("board", []):
            tile = next(w for w in g["waves_board"] if w["char"] == ch)
            opts.append({"value": f"board:{ch}",
                         "label": f"Take {ch} Wave ({tile['side']})"})
        for ch in pend.get("steal", []):
            side = g["players"][1 - pid]["waves"].get(ch)
            opts.append({"value": f"steal:{ch}",
                         "label": f"Steal {ch} Wave ({side}) from opponent"})
        return opts
    if kind == "sell":
        p = g["players"][pid]
        b = g["boutiques"].get(pend["town"], {})
        per = b.get("price", 2)
        if p["waves"].get("merchant") == "crafty":
            per += 1
        opts = []
        for i, w in enumerate(p["wares"]):
            if w == b.get("ware"):
                opts.append({"value": f"sell:{i}",
                             "label": f"Sell {WARE_EMOJI[w]}{w} for {per} coins"})
        opts.append({"value": "done", "label": "Done selling"})
        return opts
    if kind == "keep_wares":
        p = g["players"][pid]
        return [{"value": f"discard:{i}",
                 "label": f"Return {WARE_EMOJI[w]}{w} to the bag"}
                for i, w in enumerate(p["wares"])]
    if kind == "artist_action":
        opts = [{"value": "paint", "label": "🎨 Paint (reveal tiles)"}]
        if _gift_eligible(g, pid):
            opts.append({"value": "gift", "label": "🎁 Gift the top revealed Painting"})
        return opts
    if kind == "hotspring":
        return [{"value": "use",
                 "label": f"♨️ Use Hot Spring: repeat the {g['pick_char']} move "
                          f"({g['pick_value']})"},
                {"value": "skip", "label": "Skip the Hot Spring"}]
    return []


def choose(g, pid, value, events, rng=None):
    pend = g.get("pending")
    if not pend or pend["by"] != pid:
        return "No pending choice."
    valid = {o["value"] for o in pending_options(g, pid)}
    if str(value) not in valid:
        return "Invalid choice."
    kind = pend["kind"]
    if kind == "pilgrim_wave":
        g["pending"] = None
        return _move_pilgrim(g, pid, int(str(value)[5:]), events, rng)
    if kind == "merchant_dest":
        g["pending"] = None
        return _move_merchant(g, pid, str(value)[5:], events, rng)
    if kind == "artist_dest":
        g["pending"] = None
        return _move_artist(g, pid, int(str(value)[5:]), events, rng)
    if kind == "wave_take":
        g["pending"] = None
        err = _take_wave(g, pid, str(value), events)
        if err:
            return err
        return _after_arrival(g, pid, events, rng)
    if kind == "sell":
        if str(value) == "done":
            g["pending"] = None
            return _after_arrival(g, pid, events, rng)
        p = g["players"][pid]
        i = int(str(value)[5:])
        b = g["boutiques"].get(pend["town"], {})
        per = b.get("price", 2)
        if p["waves"].get("merchant") == "crafty":
            per += 1
        w = p["wares"].pop(i)
        p["coins"] += per
        events.append(f"💰 {name_of(g, pid)} sells {WARE_EMOJI[w]}{w} for {per} coins.")
        g["ware_bag"].append(w)
        _convert_coins(g, pid, events)
        if g["phase"] != "play":
            g["pending"] = None
            return None
        if not any(x == b.get("ware") for x in p["wares"]):
            g["pending"] = None
            return _after_arrival(g, pid, events, rng)
        return None  # still pending: sell more or done
    if kind == "keep_wares":
        p = g["players"][pid]
        i = int(str(value)[8:])
        w = p["wares"].pop(i)
        g["ware_bag"].append(w)
        events.append(f"🎒 {name_of(g, pid)} returns a {WARE_EMOJI[w]}{w} to the bag.")
        if len(p["wares"]) > ware_cap(p):
            return None  # still pending
        g["pending"] = None
        return _after_arrival(g, pid, events, rng)
    if kind == "artist_action":
        g["pending"] = None
        if str(value) == "paint":
            _do_paint(g, pid, events)
        else:
            err = _do_gift(g, pid, events)
            if err:
                return err
        return _after_arrival(g, pid, events, rng)
    if kind == "hotspring":
        g["pending"] = None
        if str(value) == "skip":
            return _advance_pick(g, events, rng)
        # repeat the same character move with the same die value
        g["hot_spring"] = None
        g["repeating"] = True
        g["pick_repeat"] = True
        events.append(f"♨️ {name_of(g, pid)} uses the Hot Spring token to repeat "
                      f"the {g['pick_char']} move ({g['pick_value']})!")
        err = _begin_move(g, pid, events, rng)
        g["repeating"] = False
        return err
    return "Unknown pending choice."


# --- NPC autoplay (FB-0302) ---
# The NPC seat used to be played by a human ("anyone can play for
# it"). autoplay_npcs() plays every NPC decision itself, following
# the solstis/knarr pattern: simulate each legal move on a deepcopy,
# score the resulting position, take the best (small random jitter
# breaks ties). Every decision point is covered: the die draft pick
# (with the opponent's best reply priced in, so a die the opponent
# wants is worth denying) and every pending kind pending_options()
# can produce - pilgrim_wave, merchant_dest, artist_dest, wave_take,
# sell, keep_wares, artist_action and hotspring.

def _is_npc(p):
    return bool(p.get("npc") or p.get("user_id") == -1)


def _npc_player_value(g, pid):
    """Estimated final score of one player, incl. fractional progress
    (coins towards a slab, Wares towards a sale, revealed Paintings,
    Wave tiles, board position) so moves with no immediate points
    still compare sensibly."""
    p = g["players"][pid]
    value = float(scores(g)[pid]["total"])
    value += p["coins"] * 0.45
    best_price = {}
    for b in g["boutiques"].values():
        best_price[b["ware"]] = max(best_price.get(b["ware"], 0), b["price"])
    ware_values = sorted((best_price.get(w, 2) for w in p["wares"]),
                         reverse=True)
    value += sum(v * 0.26 * (0.85 ** i) for i, v in enumerate(ware_values))
    for t in p["paintings"]:
        if t["revealed"] and not t["gifted"]:
            value += 0.7
        elif not t["revealed"]:
            value += 0.2
    value += sum(1 for v in p["waves"].values() if v) * 2.2
    value += p["temple"] * 0.25 + p["garden"] * 0.35
    # Artist position: meeples to paint with, a gift ready to give.
    value += zone_meeple_count(g, pid, p["artist_zone"]) * 0.35
    top = next((t for t in p["paintings"]
                if t["revealed"] and not t["gifted"]), None)
    if top and top["icon"] == ZONES[p["artist_zone"]]["icon"]:
        value += 0.6
    # Merchant position: standing where held Wares sell, or on a
    # Mountain town ready to draw.
    if p["merchant_pos"] in MOUNTAIN_DRAW:
        value += 0.3
    else:
        b = g["boutiques"].get(p["merchant_pos"], {})
        value += sum(1 for w in p["wares"] if w == b.get("ware")) * 0.5
    # Pilgrim position: good stations just ahead on the ring.
    for step in (1, 2, 3):
        kind = STATIONS[(p["pilgrim_pos"] + step) % len(STATIONS)]
        if kind in ("temple", "garden"):
            value += 0.4 / step
        elif kind == "seashore" and any(v is None for v in p["waves"].values()):
            value += 0.3 / step
        elif kind in ("hotspring", "coastal"):
            value += 0.2 / step
    return value


def _npc_evaluate(g, pid):
    value = _npc_player_value(g, pid) - _npc_player_value(g, 1 - pid)
    if g.get("hot_spring") == pid:
        value += 2.0
    elif g.get("hot_spring") is not None:
        value -= 2.0
    if g["phase"] == "game_end":
        if g["winner"] == pid:
            value += 100.0
        elif g["winner"] is not None:
            value -= 100.0
    return value


def _npc_jitter(rng):
    uniform = getattr(rng, "uniform", None)
    return uniform(0, 0.15) if uniform else 0.0


def _npc_resolve_pending_sim(g, pid, depth=0):
    """In a simulation, resolve pid's pending choices greedily."""
    for _ in range(24):
        pend = g.get("pending")
        if not pend or pend["by"] != pid or g["phase"] != "play":
            return
        ranked = _npc_pending_rank(g, pid, None, depth + 1)
        for value in ranked:
            if choose(g, pid, value, [], rng=random.Random(20261219)) is None:
                break
        else:
            return


def _npc_pending_rank(g, pid, rng, depth=0):
    """Pending option values for pid, best first."""
    opts = pending_options(g, pid)
    values = [o["value"] for o in opts]
    if len(values) <= 1:
        return values
    kind = g["pending"]["kind"]
    if kind == "sell":
        # Selling is pure profit - sell everything, then finish.
        return [v for v in values if v != "done"] + \
               [v for v in values if v == "done"]
    if kind == "keep_wares":
        # Return the least valuable Ware, duplicates first.
        p = g["players"][pid]
        best_price = {}
        for b in g["boutiques"].values():
            best_price[b["ware"]] = max(best_price.get(b["ware"], 0),
                                        b["price"])
        def discard_key(v):
            w = p["wares"][int(v[8:])]
            return (best_price.get(w, 2), -p["wares"].count(w))
        return sorted(values, key=discard_key)
    if depth > 6:
        return values
    scored = []
    for value in values:
        sim = copy.deepcopy(g)
        err = choose(sim, pid, value, [], rng=random.Random(20261219))
        if err:
            scored.append((-1e9, value))
            continue
        _npc_resolve_pending_sim(sim, pid, depth)
        scored.append((_npc_evaluate(sim, pid) + _npc_jitter(rng), value))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [value for _, value in scored]


def _npc_pick_rank(g, pid, rng):
    """Available dice for pid, best first. Each pick is simulated
    (including its pending choices); when the opponent still gets a
    die from this draft, their best reply is priced in, so taking a
    die mainly to deny it to them can win."""
    scored = []
    for char in available_dice(g):
        sim = copy.deepcopy(g)
        if pick_die(sim, pid, char, [], rng=random.Random(20261219)):
            scored.append((-1e9, char))
            continue
        _npc_resolve_pending_sim(sim, pid)
        value = _npc_evaluate(sim, pid)
        if sim["phase"] == "play" and not sim.get("pending") \
                and current_picker(sim) == 1 - pid \
                and available_dice(sim):
            replies = []
            for reply in available_dice(sim):
                sim2 = copy.deepcopy(sim)
                if pick_die(sim2, 1 - pid, reply, [],
                            rng=random.Random(20261219)):
                    continue
                _npc_resolve_pending_sim(sim2, 1 - pid)
                replies.append(_npc_evaluate(sim2, pid))
            if replies:
                value = 0.55 * value + 0.45 * min(replies)
        scored.append((value + _npc_jitter(rng), char))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [char for _, char in scored]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """FB-0302: keep making NPC moves until a human must act (or the
    game ends) - the solstis/knarr pattern. Covers the draft pick
    and every pending choice, whichever NPC is the actor. Moves are
    appended to `events` (a fresh list if none is given) and to
    g["log"] so they show in the Mini App log.

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC action (the NPC-to-move
    frame), then after each distinct action - die picked, and every
    pending choice answered (destination, wave, each ware sold,
    keep/sell/artist/hot-spring choices) - so the caller can
    snapshot the board and the Mini App can tick through the turn
    instead of seeing it land instantly. The log is flushed into
    g["log"] before each step so a frame's log matches its board;
    the last call sees the final state. on_step must not mutate
    the game."""
    rng = rng or random
    ev = events if events is not None else []
    start = len(ev)
    flushed = start
    started = False

    def _step():
        nonlocal flushed
        if not on_step:
            return
        if len(ev) > flushed:
            g["log"] = ((g.get("log") or []) + ev[flushed:])[-60:]
            flushed = len(ev)
        on_step(g)

    guard = 0
    while g["phase"] == "play" and guard < 2000:
        guard += 1
        pid = current_picker(g)
        if pid is None or not _is_npc(g["players"][pid]):
            break
        if on_step and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        if g.get("pending"):
            ranked = _npc_pending_rank(g, pid, rng)
            done = False
            for value in ranked:
                if choose(g, pid, value, ev, rng=rng) is None:
                    done = True
                    break
                if not g.get("pending"):
                    break  # failed after consuming the pending: stop
            if not done:
                ev.append("⛔ NPC stuck on a pending choice.")
                break
            _step()  # pending choice answered
        else:
            ranked = _npc_pick_rank(g, pid, rng)
            for char in ranked:
                if pick_die(g, pid, char, ev, rng=rng) is None:
                    break
            else:
                ev.append("⛔ NPC could not pick a die.")
                break
            _step()  # die picked
    if len(ev) > flushed:
        g["log"] = (g.get("log") or []) + ev[flushed:]
        g["log"] = g["log"][-60:]
    return g


def board_lines(g):
    if g["phase"] == "lobby":
        return [f"🗾 <b>Tokaido Duo lobby</b> - {len(g['players'])}/2 players. "
                "Friends: /tokaidoduo_join, anyone: /tokaidoduo_start"]
    sc = scores(g) if g["phase"] in ("play", "game_end") else None
    lines = [f"🗾 <b>Tokaido Duo</b> - Round {g['round']} | "
             f"Faith ⛩️🌳 · Commerce 💰 · Culture 🎨"]
    for i, p in enumerate(g["players"]):
        mark = "▶️ " if current_picker(g) == i and g["phase"] == "play" else ""
        s = sc[i] if sc else {"faith": 0, "commerce": 0, "culture": 0, "total": 0}
        lines.append(
            f"{mark}{'🟣' if p['color'] == 'purple' else '🟢'} <b>{p['name']}</b> "
            f"⛩️{p['temple']}×🌳{p['garden']}={s['faith']} · 💰{p['gold']} slabs={s['commerce']} "
            f"· 🎨{p['gifted']}/10={s['culture']} · <b>{s['total']} pts</b> · "
            f"🪙{p['coins']} · 🎒{len(p['wares'])}/{ware_cap(p)}")
        lines.append(
            f"   ⛩️ Pilgrim @{p['pilgrim_pos']} ({STATIONS[p['pilgrim_pos']]}) · "
            f"💰 Merchant @{town_name(p['merchant_pos'])} · "
            f"🎨 Artist @{ZONES[p['artist_zone']]['name']}")
    if g["phase"] == "play":
        dice = ", ".join(f"{CHAR_EMOJI[ch]} {g['dice'][ch]}"
                         + (" (taken)" if ch in g["dice_taken"] else "")
                         for ch in CHARACTERS)
        lines.append(f"🎲 Dice: {dice}")
        bouts = "; ".join(
            f"{WARE_EMOJI[w]}{w}→" + "/".join(
                f"{t}({b['price']}🪙)" for t, b in sorted(
                    g["boutiques"].items(), key=lambda kv: int(kv[0].split("_")[1]))
                if b["ware"] == w)
            for w in ("fan", "doll", "kimono", "pottery")
            if any(b["ware"] == w for b in g["boutiques"].values()))
        lines.append(f"🏘️ Sell: {bouts}")
        wb = "; ".join(f"{w['char']}: {dict(WAVES[w['char']])[w['side']]}"
                       for w in g["waves_board"])
        lines.append(f"🌊 Waves on board: {wb}")
        if g.get("hot_spring") is not None:
            lines.append(f"♨️ Hot Spring held by {name_of(g, g['hot_spring'])}.")
        if g.get("pending"):
            lines.append("⚡ Choose: " + " · ".join(
                o["label"] for o in pending_options(g, g["pending"]["by"])))
    if g["phase"] == "game_end":
        lines.append(f"🏆 Game over - winner: <b>{name_of(g, g['winner'])}</b>"
                     if g["winner"] is not None else "🤝 Game over - shared victory")
    return lines
