import html
import random

# FB-0193/FB-0196: Lodge is 1-4 players (official solo rules).
MIN_PLAYERS = 1
MAX_PLAYERS = 4
FLOORS = (1, 2, 3, 4)
DISPLAY_SLOTS = (0, 1, 2, 3)
COLORS = (1, 2, 3, 4, 5)
COLOR_NAMES = {1: "purple", 2: "yellow", 3: "green", 4: "blue", 5: "red"}
COLOR_ICONS = {1: "🟣", 2: "🟡", 3: "🟢", 4: "🔵", 5: "🔴"}
GUEST_PAIRS = ((3, 4), (2, 5), (1, 5), (2, 3), (1, 2),
               (3, 5), (2, 4), (1, 3), (1, 4), (4, 5))
GUEST_FLOORS = (1, 2, 2, 3, 4)
ROOM_PER_COLOR = 19
REFRESH_TOKENS = {2: 2, 3: 1, 4: 1}

AMENITY_LIST = (
    (1, "ski_storage", "Ski Storage", 5,
     "Exactly 3 red rooms anywhere in your lodge."),
    (2, "staircase", "Staircase", 5,
     "An even number of yellow rooms (2, 4, 6...; zero does not count)."),
    (3, "ski_patrol", "Ski Patrol", 5,
     "3 green rooms in this amenity's column."),
    (4, "ski_shop", "Ski Shop", 5,
     "Exactly 2 room colors on this amenity's floor."),
    (5, "ski_repair", "Ski Repair", 5,
     "3+ purple rooms in different columns."),
    (6, "coat_closet", "Coat Closet", 5,
     "3 same-color rooms on a diagonal (any rotation)."),
    (7, "conference_room", "Conference Room", 5,
     "3 same-color rooms in an L-shape (any rotation)."),
    (8, "flower_shop", "Flower Shop", 5,
     "3 rooms with guests in this amenity's column."),
    (9, "launderette", "Launderette", 5,
     "4+ same-color rooms around this amenity (orthogonal or diagonal)."),
    (10, "concierge", "Concierge", 6,
     "5 different room colors around this amenity (orthogonal or diagonal)."),
    (11, "indoor_pool", "Indoor Pool", 8,
     "5+ rooms of the same color anywhere in your lodge."),
    (12, "gym", "Gym", 6,
     "3+ rooms of the same color on this amenity's floor."),
    (13, "coat_check", "Coat Check", 6,
     "4 rooms with guests diagonally adjacent to this amenity."),
    (14, "coffee_bar", "Coffee Bar", 6,
     "4 rooms with guests orthogonally adjacent to this amenity."),
    (15, "hot_tub", "Hot Tub", 6,
     "3+ blue rooms orthogonally adjacent to this amenity."),
    (16, "restaurant", "Restaurant", 7,
     "4+ red rooms with guests."),
    (17, "warming_room", "Warming Room", 7,
     "4+ yellow rooms with guests."),
    (18, "indoor_pool", "Indoor Pool", 8,
     "5+ rooms of the same color anywhere in your lodge."),
    (19, "switchboard", "Switchboard", 7,
     "4+ green rooms with guests."),
    (20, "heated_pool", "Heated Pool", 7,
     "4+ blue rooms with guests."),
    (21, "bar", "Bar", 7,
     "4+ purple rooms with guests."),
    (22, "viewing_area", "Viewing Area", 7,
     "5+ rooms with guests on this amenity's floor. Not on floor 1."),
)

AMENITIES = {
    n: {"id": n, "key": key, "name": name, "vp": vp, "text": text}
    for n, key, name, vp, text in AMENITY_LIST
}
AMENITY_TILES = tuple(900 + n for n in AMENITIES)

RULES = """<b>Lodge rules</b> (1-4 players, 20-30 min)
• Build your mountain lodge floor by floor. The elevator is slot 0; your starting room is on floor 1 slot 1. Build rooms to the right on floor 1, or above a supporting room on upper floors. Every tile must also touch the elevator or a tile to its left on its floor — a floor's first room goes right next to the elevator.
• On your turn you MUST build exactly one room or amenity from its display. Rooms must go on the matching floor and connect to your lodge. Amenities can go on any floor and follow the same build rules. Viewing Area cannot be built on floor 1. Amenities refill immediately; rooms do not.
• After building you may place at most one guest from the guest display and one guest from your valet. A guest goes into an empty room matching one of its two colors, on ANY floor — the F number is only its preferred floor, not a requirement. Your other color must already be in an orthogonally adjacent room, and that room must also be empty. When you place your valet guest, immediately refill the valet from the guest display.
• Refresh guests (free, once per display state): if all display guests share a color and the guest bag is not empty, discard them and draw 4 new guests.
• Refresh rooms (free, spend a refresh token): discard one complete display row, then the remaining rooms slide down and the empty spaces refill from the bag.
• End of turn: refill guest display to 4. Then if a room-display row is empty, or every displayed room has the same color, refresh the room display (rooms slide down; if all same color, reset the full display).
• Game end: when a player has 12 guests in the lodge, or the room bag runs out. Finish the current round so everyone has the same number of turns. Score 2 points per guest + floor bonus equal to the guest's preferred floor number when placed on that floor (F2 → +2, F4 → +4) + fulfilled amenity VP. Highest score wins; ties go to the later player in turn order.
• Commands: /lodge, /lodge_join, /lodge_join_npc, /lodge_start, /lodge_move &lt;code&gt;, /lodge_cancel, /lodge_rematch. The Mini App shows the full board."""


def _rng(g):
    return g.get("_rng") or random


def _remember(g, events, before):
    g.setdefault("log", []).extend(events[before:])
    g["log"] = g["log"][-40:]


def _ev(events, text):
    events.append(text)


def new_player(user_id, name):
    return {
        "user_id": int(user_id), "name": name, "npc": False,
        "lodge": [[0, 0] for _ in FLOORS],
        "guests": [[0, 0] for _ in FLOORS],
        "valet": None, "refresh_tokens": 1, "turns": 0,
        "guest_total": 0, "floor_bonus": 0, "amenity_points": 0,
        "score": 0,
    }


def new_game(chat_id, creator_id, creator_name, rng=None):
    g = {
        "chat_id": int(chat_id), "created_by": int(creator_id),
        "players": [new_player(creator_id, creator_name)],
        "phase": "lobby", "current": 0, "first_player": 0,
        "round": 0, "turn": {"built": False, "placed_display": False,
                            "placed_valet": False},
        "display_rooms": [[0, 0, 0, 0] for _ in FLOORS],
        "display_guests": [], "display_amenities": [],
        "bag_rooms": [], "bag_guests": [], "bag_amenities": [],
        "final_triggered": False, "final_turns": None,
        "winner": None, "scores": [], "log": [],
        "board_message_id": None, "chat_type": "private",
    }
    if rng is not None:
        g["_rng"] = rng
    return g


def guest_pair(guest_id):
    pair = int(guest_id) // 10
    return pair // 10, pair % 10


def guest_floor(guest_id):
    return GUEST_FLOORS[int(guest_id) % 10]


def guest_info(guest_id):
    if guest_id is None:
        return None
    a, b = guest_pair(guest_id)
    return {"id": int(guest_id), "colors": [a, b],
            "colors_text": f"{COLOR_ICONS[a]}{COLOR_ICONS[b]}",
            "floor": guest_floor(guest_id),
            # FB-0212 / rulebook p.8: the floor bonus equals the
            # preferred floor NUMBER (F2 -> +2, F4 -> +4), not 1.
            "floor_bonus": guest_floor(guest_id)}


def guest_id_for(color_a, color_b, variant=0):
    pair = color_a * 10 + color_b
    return pair * 10 + int(variant)


def _all_guest_ids():
    out = []
    for a, b in GUEST_PAIRS:
        for v in range(len(GUEST_FLOORS)):
            out.append(guest_id_for(a, b, v))
    return out


def _all_room_ids():
    return [c * 100 + i for c in COLORS for i in range(1, ROOM_PER_COLOR + 1)]


def _tile_type(tile):
    try:
        return int(tile) // 100
    except (TypeError, ValueError):
        return 0


def _is_room(tile):
    return 100 <= int(tile) < 600


def _is_amenity(tile):
    return 900 <= int(tile) < 1000


def room_color(tile):
    return int(tile) // 100


def amenity_number(tile):
    return int(tile) % 100


def amenity_info(tile):
    if not _is_amenity(tile):
        return None
    info = AMENITIES.get(amenity_number(tile))
    if info is None:
        return None
    out = dict(info)
    out["tile"] = int(tile)
    return out


def _room(p, floor, slot):
    if floor not in FLOORS or slot < 0 or slot >= len(p["lodge"][floor - 1]):
        return 0
    return int(p["lodge"][floor - 1][slot])


def _guest_at(p, floor, slot):
    if floor not in FLOORS or slot < 0 or slot >= len(p["guests"][floor - 1]):
        return 0
    return int(p["guests"][floor - 1][slot])


def _has_room(p, floor, slot):
    return 1 <= floor <= 4 and slot >= 0 and _room(p, floor, slot) != 0


def _has_guest(p, floor, slot):
    return 1 <= floor <= 4 and slot >= 0 and _guest_at(p, floor, slot) != 0


def _set_tile(p, floor, slot, tile):
    row = p["lodge"][floor - 1]
    while len(row) <= slot:
        row.append(0)
    row[slot] = int(tile) if tile else 0


def _set_guest(p, floor, slot, guest_id):
    row = p["guests"][floor - 1]
    while len(row) <= slot:
        row.append(0)
    row[slot] = int(guest_id) if guest_id else 0
    _recount_player(p)


def _recount_player(p):
    total = 0
    bonus = 0
    for f in FLOORS:
        for s, gid in enumerate(p["guests"][f - 1]):
            if gid:
                total += 1
                # FB-0212 / rulebook p.8: a guest on its preferred
                # floor scores bonus points EQUAL to that floor (a
                # guest preferring F4 scores +4 there, not +1).
                if guest_floor(gid) == f:
                    bonus += guest_floor(gid)
    p["guest_total"] = total
    p["floor_bonus"] = bonus


def _rooms(p):
    for floor in FLOORS:
        for slot, tile in enumerate(p["lodge"][floor - 1]):
            if tile:
                yield floor, slot, int(tile)


def _amenities_placed(p):
    for floor in FLOORS:
        for slot, tile in enumerate(p["lodge"][floor - 1]):
            if _is_amenity(tile):
                yield floor, slot, int(tile)


def _room_positions(p, color=None, with_guest=None):
    out = []
    for floor, slot, tile in _rooms(p):
        if not _is_room(tile):
            continue
        if color is not None and room_color(tile) != color:
            continue
        if with_guest is not None and bool(_guest_at(p, floor, slot)) != with_guest:
            continue
        out.append((floor, slot, tile))
    return out


def _adjacent_cells(floor, slot, diagonal=False):
    cells = [(floor - 1, slot), (floor + 1, slot),
             (floor, slot - 1), (floor, slot + 1)]
    if diagonal:
        cells += [(floor - 1, slot - 1), (floor - 1, slot + 1),
                  (floor + 1, slot - 1), (floor + 1, slot + 1)]
    return cells


def _is_buildable(p, floor, slot):
    if floor not in FLOORS or slot < 1:
        return False
    if _room(p, floor, slot):
        return False
    if floor == 1:
        return slot == len(p["lodge"][0]) and _has_room(p, 1, slot - 1)
    # FB-0218 / rulebook p.5 rule 2: a tile must share an edge with
    # at least one existing tile. The elevator is slot 0, so a
    # floor's first tile must be slot 1 (touching the elevator) and
    # later tiles must touch the tile to their left — support from
    # below alone is not enough, or a floor's first room could float
    # at slot 3 with empty slots 1-2 beside the elevator.
    return (slot < len(p["lodge"][0])
            and _has_room(p, floor - 1, slot)
            and (slot == 1 or _has_room(p, floor, slot - 1)))


def _build_slots(p):
    out = []
    next_slot = len(p["lodge"][0])
    if _is_buildable(p, 1, next_slot):
        out.append((1, next_slot))
    for floor in range(2, 5):
        for slot in range(1, len(p["lodge"][0])):
            if _is_buildable(p, floor, slot):
                out.append((floor, slot))
    return out


def _common_guest_color(guests):
    if not guests:
        return None
    common = set(guest_pair(guests[0]))
    for gid in guests[1:]:
        common &= set(guest_pair(gid))
    return next(iter(common)) if common else None


def _draw_room(g, rnd=None):
    if not g["bag_rooms"]:
        return 0
    rnd = rnd or _rng(g)
    return int(g["bag_rooms"].pop())


def _draw_guest(g, rnd=None):
    if not g["bag_guests"]:
        return None
    rnd = rnd or _rng(g)
    return int(g["bag_guests"].pop())


def _draw_amenity(g, rnd=None):
    if not g["bag_amenities"]:
        return 0
    rnd = rnd or _rng(g)
    return int(g["bag_amenities"].pop())


def _refill_guests(g, events, rnd=None):
    while len(g["display_guests"]) < 4:
        gid = _draw_guest(g, rnd)
        if not gid:
            break
        g["display_guests"].append(gid)


def _refill_amenities(g, events, rnd=None):
    while len(g["display_amenities"]) < 4:
        tile = _draw_amenity(g, rnd)
        if not tile:
            break
        g["display_amenities"].append(tile)


def _clear_display_room(g, floor, slot):
    row = g["display_rooms"][floor - 1]
    tile = int(row[slot])
    row[slot] = 0
    return tile


def _remove_display_room_tile(g, floor, tile):
    row = g["display_rooms"][floor - 1]
    if tile in row:
        row[row.index(tile)] = 0
        return True
    return False


def _remove_display_guest(g, guest_id):
    if guest_id in g["display_guests"]:
        g["display_guests"].remove(guest_id)
        return True
    return False


def _remove_display_amenity(g, tile):
    if tile in g["display_amenities"]:
        g["display_amenities"].remove(tile)
        return True
    return False


def _setup_display(g, rnd):
    g["bag_rooms"] = _all_room_ids()
    rnd.shuffle(g["bag_rooms"])
    g["bag_guests"] = _all_guest_ids()
    rnd.shuffle(g["bag_guests"])
    g["bag_amenities"] = list(AMENITY_TILES)
    rnd.shuffle(g["bag_amenities"])
    g["display_rooms"] = [[0, 0, 0, 0] for _ in FLOORS]
    for floor in FLOORS:
        for slot in DISPLAY_SLOTS:
            g["display_rooms"][floor - 1][slot] = _draw_room(g, rnd)
    g["display_guests"] = []
    _refill_guests(g, [], rnd)
    g["display_amenities"] = []
    _refill_amenities(g, [], rnd)


def _starting_room_for(g, p, rnd):
    valet_colors = set(guest_pair(p["valet"])) if p["valet"] is not None else set()
    eligible = [t for t in g["bag_rooms"] if room_color(t) not in valet_colors]
    if not eligible:
        return None
    tile = int(rnd.choice(eligible))
    g["bag_rooms"].remove(tile)
    return tile


def start_game(g, events=None, rng=None):
    if g["phase"] != "lobby":
        return "game already started"
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return f"Lodge needs {MIN_PLAYERS}-{MAX_PLAYERS} players"
    ev = events if events is not None else []
    before = len(ev)
    rnd = rng or _rng(g)
    g["phase"] = "playing"
    g["round"] = 1
    g["first_player"] = 0
    g["current"] = 0
    g["winner"] = None
    g["scores"] = []
    g["final_triggered"] = False
    g["final_turns"] = None
    g["turn"] = {"built": False, "placed_display": False, "placed_valet": False}
    _setup_display(g, rnd)
    for p in g["players"]:
        p["lodge"] = [[0, 0] for _ in FLOORS]
        p["guests"] = [[0, 0] for _ in FLOORS]
        p["valet"] = _draw_guest(g, rnd)
        p["refresh_tokens"] = REFRESH_TOKENS.get(n, 1)
        p["turns"] = 0
        p["score"] = 0
        p["amenity_points"] = 0
        p["guest_total"] = 0
        p["floor_bonus"] = 0
        tile = _starting_room_for(g, p, rnd)
        if tile:
            p["lodge"][0][1] = tile
    _ev(ev, f"🏔️ Lodge started with {n} players. {g['players'][0]['name']} begins.")
    _remember(g, ev, before)
    return None


def current_index(g):
    if g["phase"] == "playing":
        return g.get("current")
    return None


def _other_color(guest_id, color):
    a, b = guest_pair(guest_id)
    return b if a == color else a


def _has_adjacent_other(p, floor, slot, color):
    for f, s in _adjacent_cells(floor, slot):
        if not _has_room(p, f, s) or not _is_room(_room(p, f, s)):
            continue
        if room_color(_room(p, f, s)) != color:
            continue
        if _guest_at(p, f, s):
            continue
        return True
    return False


def _guest_targets(p, guest_id):
    a, b = guest_pair(guest_id)
    out = []
    for floor, slot, tile in _room_positions(p):
        if _guest_at(p, floor, slot):
            continue
        color = room_color(tile)
        if color not in (a, b):
            continue
        other = b if color == a else a
        if _has_adjacent_other(p, floor, slot, other):
            out.append((floor, slot))
    return out


def _build_options(g, p):
    out = []
    for floor, slot in _build_slots(p):
        for tile in g["display_rooms"][floor - 1]:
            if tile:
                out.append(("room", floor, slot, int(tile)))
        for tile in g["display_amenities"]:
            if amenity_number(tile) == 22 and floor == 1:
                continue
            out.append(("amenity", floor, slot, int(tile)))
    return out


def _place_guest(g, actor, params, events):
    p = g["players"][actor]
    if not g["turn"]["built"]:
        return "build a room or amenity first"
    source = params.get("source")
    try:
        guest_id = int(params.get("guest"))
        floor = int(params.get("floor"))
        slot = int(params.get("slot"))
    except (TypeError, ValueError):
        return "bad guest placement"
    if source not in ("display", "valet"):
        return "bad guest source"
    take = params.get("take")
    if take is not None:
        try:
            take = int(take) or None
        except (TypeError, ValueError):
            take = None
    if source == "display":
        if g["turn"]["placed_display"]:
            return "already placed a guest from the display this turn"
        if guest_id not in g["display_guests"]:
            return "that guest is not in the display"
    else:
        if g["turn"]["placed_valet"]:
            return "already placed your valet guest this turn"
        if p.get("valet") is None or int(p["valet"]) != guest_id:
            return "that is not your valet guest"
        if g["display_guests"]:
            if take is None:
                take = int(g["display_guests"][0])
            if take not in g["display_guests"]:
                return "choose a valet replacement from the display"
        else:
            take = None
    if not _has_room(p, floor, slot) or _is_amenity(_room(p, floor, slot)):
        return "guest must go into a room"
    if _guest_at(p, floor, slot):
        return "that room already has a guest"
    if (floor, slot) not in _guest_targets(p, guest_id):
        return "guest needs a matching empty room and an adjacent room of its other color"
    if source == "display":
        _remove_display_guest(g, guest_id)
        g["turn"]["placed_display"] = True
    else:
        if take is not None:
            _remove_display_guest(g, take)
        p["valet"] = take
        g["turn"]["placed_valet"] = True
    _set_guest(p, floor, slot, guest_id)
    _ev(events, f"🚶 {p['name']} placed a guest on floor {floor} slot {slot}.")
    return None


def _place_guest_auto(g, actor, events):
    p = g["players"][actor]
    if not g["turn"]["built"]:
        return "build a room or amenity first"
    options = []
    if not g["turn"]["placed_display"]:
        for gid in list(g["display_guests"]):
            for floor, slot in _guest_targets(p, gid):
                options.append({"source": "display", "guest": gid,
                                "floor": floor, "slot": slot})
    if not g["turn"]["placed_valet"] and p.get("valet") is not None:
        take = g["display_guests"][0] if g["display_guests"] else None
        for floor, slot in _guest_targets(p, int(p["valet"])):
            options.append({"source": "valet", "guest": int(p["valet"]),
                            "floor": floor, "slot": slot, "take": take})
    if not options:
        return "no legal guest placement"
    rnd = _rng(g)
    choice = options[0] if len(options) == 1 else rnd.choice(options)
    return _place_guest(g, actor, choice, events)


def _refresh_guests(g, events, rnd=None):
    if len(g["display_guests"]) <= 3:
        return "guest display must have 4 guests"
    if _common_guest_color(g["display_guests"]) is None:
        return "all display guests must share a color"
    if not g["bag_guests"]:
        return "guest bag is empty"
    rnd = rnd or _rng(g)
    g["bag_guests"].extend(g["display_guests"])
    rnd.shuffle(g["bag_guests"])
    g["display_guests"] = []
    _refill_guests(g, events, rnd)
    _ev(events, "🔄 Refreshed the guest display.")
    return None


def _refresh_room_row(g, floor, events, rnd=None):
    rnd = rnd or _rng(g)
    row = g["display_rooms"][floor - 1]
    for i, tile in enumerate(row):
        if tile:
            g["bag_rooms"].append(int(tile))
            row[i] = 0
    rnd.shuffle(g["bag_rooms"])
    _ev(events, f"🔄 Refreshed room display floor {floor}.")
    return None


def _compact_and_refill_rooms(g, events, rnd=None):
    rnd = rnd or _rng(g)
    for col in DISPLAY_SLOTS:
        tiles = [int(g["display_rooms"][f - 1][col]) for f in FLOORS
                 if g["display_rooms"][f - 1][col]]
        for f in FLOORS:
            g["display_rooms"][f - 1][col] = 0
        for i, tile in enumerate(tiles):
            g["display_rooms"][i][col] = tile
        for f in reversed(FLOORS):
            if g["display_rooms"][f - 1][col] == 0:
                tile = _draw_room(g, rnd)
                if tile:
                    g["display_rooms"][f - 1][col] = tile
                else:
                    break
    _ev(events, "🔄 Rooms slid down and the display refilled.")


def _refresh_full_room_display(g, events, rnd=None):
    rnd = rnd or _rng(g)
    for floor in FLOORS:
        for slot in DISPLAY_SLOTS:
            tile = g["display_rooms"][floor - 1][slot]
            if tile:
                g["bag_rooms"].append(int(tile))
                g["display_rooms"][floor - 1][slot] = 0
    rnd.shuffle(g["bag_rooms"])
    for floor in FLOORS:
        for slot in DISPLAY_SLOTS:
            tile = _draw_room(g, rnd)
            if not tile:
                return
            g["display_rooms"][floor - 1][slot] = tile
    _ev(events, "🔄 Every displayed room had the same color: full display refresh.")


def _room_display_needs_refresh(g):
    if any(all(tile == 0 for tile in g["display_rooms"][f - 1]) for f in FLOORS):
        return "empty"
    tiles = [tile for row in g["display_rooms"] for tile in row if tile]
    if tiles and len({room_color(t) for t in tiles}) == 1:
        return "same"
    return None


def _check_room_refresh(g, events, rnd=None):
    kind = _room_display_needs_refresh(g)
    if kind == "empty":
        _compact_and_refill_rooms(g, events, rnd)
    elif kind == "same":
        _refresh_full_room_display(g, events, rnd)


def _score_player(p):
    _recount_player(p)
    guest_points = 2 * p["guest_total"]
    amenity_points = 0
    for floor, slot, tile in _amenities_placed(p):
        if _amenity_met(p, floor, slot, tile):
            amenity_points += amenity_info(tile)["vp"]
    p["amenity_points"] = amenity_points
    p["score"] = guest_points + p["floor_bonus"] + amenity_points
    return p["score"]


def _finish_game(g, events):
    g["phase"] = "game_end"
    scores = []
    for p in g["players"]:
        scores.append(_score_player(p))
    g["scores"] = scores
    best = max(scores)
    winner = max((i for i, score in enumerate(scores) if score == best),
                 key=lambda i: (i - g["first_player"]) % len(g["players"]))
    g["winner"] = winner
    _ev(events, "🏆 Lodge finished: " + ", ".join(
        f"{p['name']} {scores[i]}" for i, p in enumerate(g["players"])))


def _end_turn(g, actor, events):
    p = g["players"][actor]
    if not g["turn"]["built"] and _build_options(g, p):
        return "you must build a room or amenity first"
    _refill_guests(g, events)
    _check_room_refresh(g, events)
    p["turns"] += 1
    if any(pl["guest_total"] >= 12 for pl in g["players"]) or not g["bag_rooms"]:
        g["final_triggered"] = True
        g["final_turns"] = max(pl["turns"] for pl in g["players"])
    if g["final_triggered"] and all(pl["turns"] >= g["final_turns"] for pl in g["players"]):
        _finish_game(g, events)
        return None
    g["current"] = (g["current"] + 1) % len(g["players"])
    g["turn"] = {"built": False, "placed_display": False, "placed_valet": False}
    _ev(events, f"➡️ {g['players'][g['current']]['name']}'s turn.")
    return None


def _build(g, actor, kind, params, events):
    p = g["players"][actor]
    if g["turn"]["built"]:
        return "already built this turn"
    try:
        floor = int(params.get("floor"))
        slot = int(params.get("slot"))
        tile = int(params.get("tile"))
    except (TypeError, ValueError):
        return "bad build"
    if not _is_buildable(p, floor, slot):
        return "that spot is not buildable"
    if kind == "room":
        if not _is_room(tile):
            return "not a room"
        if floor not in FLOORS or tile not in g["display_rooms"][floor - 1]:
            return "that room is not in the row for this floor"
        _remove_display_room_tile(g, floor, tile)
        _set_tile(p, floor, slot, tile)
    else:
        if not _is_amenity(tile):
            return "not an amenity"
        if tile not in g["display_amenities"]:
            return "that amenity is not in the display"
        if amenity_number(tile) == 22 and floor == 1:
            return "Viewing Area cannot be built on floor 1"
        _remove_display_amenity(g, tile)
        _set_tile(p, floor, slot, tile)
        _refill_amenities(g, events)
    g["turn"]["built"] = True
    if kind == "room":
        _ev(events, f"🏗️ {p['name']} built a {COLOR_NAMES[room_color(tile)]} room on floor {floor} slot {slot}.")
    else:
        _ev(events, f"🏗️ {p['name']} built {amenity_info(tile)['name']} on floor {floor} slot {slot}.")
    return None


def act(g, actor, action, params=None, events=None):
    params = params or {}
    ev = events if events is not None else []
    before = len(ev)

    def finish(err):
        if err is None:
            _remember(g, ev, before)
        return err

    if not 0 <= actor < len(g["players"]):
        return "not in this game"
    if g["phase"] != "playing":
        return "game is not being played"
    if current_index(g) != actor:
        return "not your turn"
    if action in ("build_room", "build_amenity"):
        return finish(_build(g, actor, action.split("_", 1)[1], params, ev))
    if action == "place_guest":
        return finish(_place_guest(g, actor, params, ev))
    if action == "place_auto":
        return finish(_place_guest_auto(g, actor, ev))
    if action == "refresh_guests":
        return finish(_refresh_guests(g, ev))
    if action == "refresh_rooms":
        p = g["players"][actor]
        if p["refresh_tokens"] <= 0:
            return "no refresh tokens left"
        try:
            floor = int(params.get("floor"))
        except (TypeError, ValueError):
            return "bad floor"
        if floor not in FLOORS:
            return "bad floor"
        p["refresh_tokens"] -= 1
        return finish(_refresh_room_row(g, floor, ev))
    if action == "end_turn":
        return finish(_end_turn(g, actor, ev))
    if action == "auto":
        return finish(_auto_turn(g, actor, ev))
    return "unknown action"


def action_options(g, viewer_id=None):
    actor = current_index(g)
    me = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    if actor is None:
        return []
    if me is not None and me != actor and not g["players"][actor].get("npc"):
        return []
    p = g["players"][actor]
    out = []
    if not g["turn"]["built"]:
        for kind, floor, slot, tile in _build_options(g, p):
            if kind == "room":
                label = f"🏗️ F{floor} S{slot}: {COLOR_ICONS[room_color(tile)]} {COLOR_NAMES[room_color(tile)]} room"
                code = f"b:{floor}:{slot}:{tile}"
                act_name = "build_room"
            else:
                info = amenity_info(tile)
                label = f"🏗️ F{floor} S{slot}: {info['name']} ({info['vp']} VP)"
                code = f"a:{floor}:{slot}:{tile}"
                act_name = "build_amenity"
            out.append({"label": label, "action": act_name, "code": code,
                        "params": {"floor": floor, "slot": slot, "tile": tile}})
    if p["refresh_tokens"] > 0:
        for floor in FLOORS:
            out.append({"label": f"🔄 Refresh room row {floor} ({p['refresh_tokens']} left)",
                        "action": "refresh_rooms", "code": f"rr:{floor}",
                        "params": {"floor": floor}})
    if len(g["display_guests"]) > 3 and _common_guest_color(g["display_guests"]) and g["bag_guests"]:
        out.append({"label": "🔄 Refresh guest display", "action": "refresh_guests",
                    "code": "rg", "params": {}})
    if g["turn"]["built"] and not g["turn"]["placed_display"]:
        for gid in g["display_guests"]:
            for floor, slot in _guest_targets(p, gid):
                info = guest_info(gid)
                out.append({"label": f"🚶 {info['colors_text']} guest → F{floor} S{slot}",
                            "action": "place_guest", "code": f"g:{gid}:{floor}:{slot}",
                            "params": {"source": "display", "guest": gid,
                                       "floor": floor, "slot": slot}})
    if g["turn"]["built"] and not g["turn"]["placed_valet"] and p.get("valet") is not None:
        take = g["display_guests"][0] if g["display_guests"] else None
        for floor, slot in _guest_targets(p, int(p["valet"])):
            info = guest_info(int(p["valet"]))
            out.append({"label": f"🚶 valet {info['colors_text']} → F{floor} S{slot}",
                        "action": "place_guest",
                        "code": f"v:{p['valet']}:{floor}:{slot}:{take or 0}",
                        "params": {"source": "valet", "guest": int(p["valet"]),
                                   "floor": floor, "slot": slot, "take": take}})
    if g["turn"]["built"] or not _build_options(g, p):
        out.append({"label": "✅ End turn", "action": "end_turn", "code": "d",
                    "params": {}})
    return out


def parse_code(code):
    code = str(code)
    if code == "d":
        return "end_turn", {}
    if code == "rg":
        return "refresh_guests", {}
    if code == "auto":
        return "auto", {}
    parts = code.split(":")
    if code.startswith("rr:") and len(parts) == 2:
        return "refresh_rooms", {"floor": parts[1]}
    if code.startswith("b:") and len(parts) == 4:
        return "build_room", {"floor": parts[1], "slot": parts[2], "tile": parts[3]}
    if code.startswith("a:") and len(parts) == 4:
        return "build_amenity", {"floor": parts[1], "slot": parts[2], "tile": parts[3]}
    if code.startswith("g:") and len(parts) == 4:
        return "place_guest", {"source": "display", "guest": parts[1],
                               "floor": parts[2], "slot": parts[3]}
    if code.startswith("v:") and len(parts) == 5:
        return "place_guest", {"source": "valet", "guest": parts[1],
                               "floor": parts[2], "slot": parts[3],
                               "take": parts[4]}
    return "", {}


def _amenity_met(p, floor, slot, tile):
    if not _is_amenity(tile):
        return False
    key = amenity_info(tile)["key"]
    floor_rooms = [(f, s, t) for f, s, t in _room_positions(p) if f == floor]
    same_col = [(f, s, t) for f, s, t in _room_positions(p) if s == slot]
    around = []
    for f, s in _adjacent_cells(floor, slot, diagonal=True):
        if _has_room(p, f, s) and _is_room(_room(p, f, s)):
            around.append((f, s, _room(p, f, s)))
    ortho = []
    for f, s in _adjacent_cells(floor, slot):
        if _has_room(p, f, s) and _is_room(_room(p, f, s)):
            ortho.append((f, s, _room(p, f, s)))
    diag = []
    for f, s in _adjacent_cells(floor, slot, diagonal=True):
        if (f, s) in _adjacent_cells(floor, slot):
            continue
        if _has_room(p, f, s) and _is_room(_room(p, f, s)):
            diag.append((f, s, _room(p, f, s)))

    def count_color(rooms, color, guests=False):
        return sum(1 for f, s, t in rooms
                   if room_color(t) == color and (not guests or _guest_at(p, f, s)))

    if key == "bar":
        return count_color(_room_positions(p, with_guest=True), 1) >= 4
    if key == "coat_check":
        return sum(1 for f, s, t in diag if _guest_at(p, f, s)) >= 4
    if key == "coat_closet":
        for color in COLORS:
            cells = {(f, s) for f, s, t in _room_positions(p, color)}
            for f, s in cells:
                if (f + 1, s + 1) in cells and (f + 2, s + 2) in cells:
                    return True
                if (f + 1, s - 1) in cells and (f + 2, s - 2) in cells:
                    return True
        return False
    if key == "coffee_bar":
        return sum(1 for f, s, t in ortho if _guest_at(p, f, s)) >= 4
    if key == "concierge":
        return len({room_color(t) for f, s, t in around}) >= 5
    if key == "conference_room":
        for color in COLORS:
            cells = {(f, s) for f, s, t in _room_positions(p, color)}
            for f, s in cells:
                block = [(f, s), (f, s + 1), (f + 1, s), (f + 1, s + 1)]
                if sum(1 for c in block if c in cells) >= 3:
                    return True
        return False
    if key == "flower_shop":
        return sum(1 for f, s, t in same_col if _guest_at(p, f, s)) >= 3
    if key == "gym":
        return any(count_color(floor_rooms, color) >= 3 for color in COLORS)
    if key == "heated_pool":
        return count_color(_room_positions(p, with_guest=True), 4) >= 4
    if key == "hot_tub":
        return count_color(ortho, 4) >= 3
    if key == "indoor_pool":
        return any(count_color(_room_positions(p), color) >= 5 for color in COLORS)
    if key == "launderette":
        return any(count_color(around, color) >= 4 for color in COLORS)
    if key == "restaurant":
        return count_color(_room_positions(p, with_guest=True), 5) >= 4
    if key == "ski_patrol":
        return count_color(same_col, 3) >= 3
    if key == "ski_repair":
        return len({s for f, s, t in _room_positions(p, 1)}) >= 3
    if key == "ski_shop":
        return len({room_color(t) for f, s, t in floor_rooms}) == 2
    if key == "ski_storage":
        return count_color(_room_positions(p), 5) == 3
    if key == "staircase":
        n = count_color(_room_positions(p), 2)
        return n >= 2 and n % 2 == 0
    if key == "switchboard":
        return count_color(_room_positions(p, with_guest=True), 3) >= 4
    if key == "viewing_area":
        return floor != 1 and sum(1 for f, s, t in floor_rooms if _guest_at(p, f, s)) >= 5
    if key == "warming_room":
        return count_color(_room_positions(p, with_guest=True), 2) >= 4
    return False


def _build_value(g, p, build):
    kind, floor, slot, tile = build
    if kind == "amenity":
        return 1
    row = p["lodge"][floor - 1]
    previous = list(row)
    _set_tile(p, floor, slot, tile)
    guests = list(g["display_guests"])
    if p.get("valet") is not None:
        guests.append(int(p["valet"]))
    targets = sum(len(_guest_targets(p, gid)) for gid in guests)
    row[:] = previous
    return 20 + targets * 5 + (100 if targets else 0)


def _auto_turn(g, actor, events, on_step=None):
    # Replay ticks: on_step fires after each distinct sub-action of
    # the turn (room-row refresh, build, each guest placement, guest
    # refresh) but NOT after _end_turn - autoplay_npcs fires that
    # frame itself once _remember has folded the turn's events into
    # g["log"], so the end-of-turn frame carries the updated log.
    p = g["players"][actor]
    rnd = _rng(g)
    if not g["turn"]["built"]:
        builds = _build_options(g, p)
        if not builds:
            if p["refresh_tokens"] > 0:
                empty = [f for f in FLOORS
                         if all(tile == 0 for tile in g["display_rooms"][f - 1])]
                floor = empty[0] if empty else rnd.choice(FLOORS)
                p["refresh_tokens"] -= 1
                _refresh_room_row(g, floor, events, rnd)
                if on_step is not None:
                    on_step(g)
                builds = _build_options(g, p)
            if not builds:
                return _end_turn(g, actor, events)
        values = [( _build_value(g, p, b), i) for i, b in enumerate(builds)]
        best = max(v for v, i in values)
        choices = [builds[i] for v, i in values if v == best]
        kind, floor, slot, tile = rnd.choice(choices)
        err = _build(g, actor, kind, {"floor": floor, "slot": slot, "tile": tile}, events)
        if err:
            return err
        if on_step is not None:
            on_step(g)
    placed = 0
    for _ in range(2):
        if g["phase"] != "playing":
            break
        if g["turn"]["placed_display"] and g["turn"]["placed_valet"]:
            break
        err = _place_guest_auto(g, actor, events)
        if err:
            break
        placed += 1
        if on_step is not None:
            on_step(g)
    if not placed and len(g["display_guests"]) > 3:
        if _common_guest_color(g["display_guests"]) and g["bag_guests"]:
            if not _refresh_guests(g, events, rnd) and on_step is not None:
                on_step(g)
            for _ in range(2):
                err = _place_guest_auto(g, actor, events)
                if err:
                    break
                if on_step is not None:
                    on_step(g)
    return _end_turn(g, actor, events)


def autoplay_npcs(g, events=None, max_turns=24, on_step=None):
    """Play NPC turns until a human must act (or the game ends).

    Replay ticks (as Yahtzee, 50ce78c): when on_step is given it is
    called with the game once before the first NPC turn (the
    NPC-to-move frame), then after each distinct sub-action of every
    NPC turn - refresh, build, each guest placement - and once at
    each end of turn (after _remember, so the frame's log is current)
    - so the caller can snapshot the board and the Mini App can tick
    through the build and guests landing one by one instead of
    seeing the whole turn land instantly. The last call sees the
    final state. on_step must not mutate the game."""
    ev = events if events is not None else []
    started = False
    for _ in range(max_turns):
        actor = current_index(g)
        if actor is None or g["phase"] != "playing":
            break
        if not g["players"][actor].get("npc"):
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        before = len(ev)
        err = _auto_turn(g, actor, ev, on_step=on_step)
        if err:
            _ev(ev, f"🤖 NPC error: {err}")
            break
        _remember(g, ev, before)
        if on_step is not None:
            on_step(g)  # end-of-turn frame, log included
    return ev


def _npc_player(uid, name):
    return new_player(uid, name)


def npc_player(uid, name):
    p = new_player(uid, name)
    p["npc"] = True
    return p


def name_of(g, user_id):
    return next((p["name"] for p in g["players"] if p["user_id"] == user_id), "player")


def board_lines(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"])
        return [f"🏔️ Lodge lobby · {len(g['players'])}/4 players: {names}",
                "Send /lodge_start when everyone has joined."]
    lines = [f"🏔️ Lodge · round {g['round']}" +
             (" · FINAL ROUND" if g.get("final_triggered") else "")]
    actor = current_index(g)
    if actor is not None:
        lines.append(f"👉 {g['players'][actor]['name']}'s turn")
    lines.append("🏗️ Rooms F1-F4: " + " | ".join(
        " ".join(f"{COLOR_ICONS[room_color(t)]}{t % 100}" if t else "·"
                 for t in g["display_rooms"][f - 1]) for f in FLOORS))
    lines.append("🚶 Guests: " + " ".join(
        guest_info(gid)["colors_text"] for gid in g["display_guests"]) or "-")
    lines.append("🎁 Amenities: " + ", ".join(
        amenity_info(t)["name"] for t in g["display_amenities"]) or "-")
    for p in g["players"]:
        lines.append(f"{'🤖' if p.get('npc') else '👤'} {p['name']}: "
                     f"🚶{p['guest_total']} 🏆{p['score']} "
                     f"🔄{p['refresh_tokens']} valet="
                     f"{guest_info(p['valet'])['colors_text'] if p.get('valet') else '-'}")
    if g["phase"] == "game_end":
        lines.append("🏆 " + ", ".join(
            f"{p['name']} {p['score']}" for p in g["players"]))
    if g.get("log"):
        lines.extend("· " + x for x in g["log"][-4:])
    return lines


def _lodge_json(p):
    floors = []
    for f in FLOORS:
        cells = []
        for s in range(len(p["lodge"][f - 1])):
            tile = _room(p, f, s)
            gid = _guest_at(p, f, s)
            if not tile:
                continue
            cell = {"floor": f, "slot": s, "tile": int(tile)}
            if _is_room(tile):
                cell["room"] = True
                cell["color"] = room_color(tile)
                cell["color_name"] = COLOR_NAMES[room_color(tile)]
                cell["color_icon"] = COLOR_ICONS[room_color(tile)]
            else:
                info = amenity_info(tile)
                cell["amenity"] = info
            if gid:
                cell["guest"] = guest_info(gid)
            cells.append(cell)
        floors.append(cells)
    return {
        "name": html.escape(p["name"]), "npc": bool(p.get("npc")),
        "user_id": p["user_id"], "floors": floors,
        "valet": guest_info(p.get("valet")),
        "guest_total": p["guest_total"], "floor_bonus": p["floor_bonus"],
        "amenity_points": p["amenity_points"], "score": p["score"],
        "refresh_tokens": p["refresh_tokens"], "turns": p["turns"],
    }


def board_json(g, viewer_id=None):
    viewer = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = current_index(g)
    display_rooms = []
    for f in FLOORS:
        row = []
        for tile in g["display_rooms"][f - 1]:
            if not tile:
                row.append(None)
            else:
                row.append({"tile": int(tile), "color": room_color(tile),
                            "color_name": COLOR_NAMES[room_color(tile)],
                            "color_icon": COLOR_ICONS[room_color(tile)]})
        display_rooms.append(row)
    board = {
        "key": "lodge", "phase": g["phase"], "round": g["round"],
        "actor": actor, "winner": g["winner"], "scores": list(g.get("scores", [])),
        "first_player": g["first_player"],
        "final_turns": g.get("final_turns"),
        "players": [_lodge_json(p) for p in g["players"]],
        "display": {
            "rooms": display_rooms,
            "guests": [guest_info(gid) for gid in g["display_guests"]],
            "amenities": [amenity_info(t) for t in g["display_amenities"]],
        },
        "bags": {"rooms": len(g["bag_rooms"]), "guests": len(g["bag_guests"]),
                 "amenities": len(g["bag_amenities"])},
        "turn": dict(g["turn"]),
        "options": action_options(g, viewer_id),
        "log": list(g.get("log", [])[-12:]),
        "can_act": actor is not None and (viewer == actor or
                                          (viewer is not None and g["players"][actor].get("npc"))),
        "is_player": viewer is not None,
        "amenity_catalog": [dict(v) for v in AMENITIES.values()],
    }
    return board
