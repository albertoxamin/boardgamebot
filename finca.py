"""Finca engine (FB-0334).

Pure, serialisable-dict engine for Finca (Wolfgang Sentker &
Ralf zur Linde; 2024 Pandasaurus edition, rulebook in
assets/finca/rulebook.pdf; BGA table 966533160, box art in
sources/finca/bga/).  2-5 players.

First Harvest: in turn order place one farmer on any of the 12
windmill blades (2 blades per food, shuffled) and take 1 food
of that blade's type, until all farmers are placed (5/4/3/3
farmers for 2/3/4/5 players).

Turn: either Move a Farmer clockwise exactly as many blades
as there are farmers on its starting blade, then collect that
many foods of the landing blade's type as there are farmers
there (including yours), taking a donkey cart for each donkey
icon crossed (the two dividing lines, after blades 5 and 11);
or Make a Delivery: return 1 cart and deliver up to 6 foods
across any communities whose face-up request tile you satisfy
exactly.  If the supply cannot cover a food/cart you must
take, everyone returns all of theirs first, then you take.

Request tiles are worth their food count.  Emptying a
community awards its finca tile (5 points) to whoever has
delivered the most of the food(s) shown on their collected
tiles (one tile shows a donkey: most foods total); a tie
awards nobody.  A wooden finca is placed; placing the last
one (4/5/6/7 for 2/3/4/5 players) ends the game after that
turn.  Supply: 18 of each food, minus 9 each (2 players) or
4 each (3 players); carts 2 per player.  Ties: most food
tokens left, then shared.

Mini-expansions (lobby toggles, off by default, as Annalisa
asked): Action Tiles -- each player has Double Move, Gust of
Wind, Large Donkey Cart (deliver up to 10, no cart spent) and
Resource Discount (deliveries cost 1 food less, never on a
1-food tile); one per turn, once per game.  Bonus Tiles --
first to collect request tiles of every value 1-6 takes the
top bonus tile (7, then 6, 5, 4, 3); a second set earns
another.

Board and components are the real BGA art (FB-0344/FB-0345,
table 966801409, release 251002-1138; the table itself needs
a login, but the theme board/spritesheet are public -- see
sources/finca/bga/).  The 34 distinct request-tile faces and
the 10 finca-tile faces are read off that spritesheet exactly
(see _build_tiles); BGA keeps per-face copy counts
server-side, so duplicates are chosen to keep 7 tiles per
value 1-6 (42 total).  Majority counts use the tile's
printed foods (a same-kind tile counts the food paid).
Gust of Wind replaces the move action, and Double Move is
offered after a move; the other two start a delivery.
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 5
FOODS = ("fig", "almond", "fish", "orange", "grape", "lemon")
EMOJI = {"fig": "🍈", "almond": "🌰", "fish": "🐟",
         "orange": "🍊", "grape": "🍇", "lemon": "🍋"}
REGIONS = ("Palma", "Llucmajor", "Santanyí", "Manacor", "Artà",
           "Alcúdia", "Inca", "Petra", "Vilafranca", "Andratx")
FARMERS = {2: 5, 3: 4, 4: 3, 5: 3}
WOODEN_FINCAS = {2: 4, 3: 5, 4: 6, 5: 7}
SUPPLY_EACH = {2: 9, 3: 14, 4: 18, 5: 18}
ACTION_TILES = ("double", "gust", "large", "discount")
ACTION_LABEL = {"double": "🔁 Double Move",
                "gust": "🌬️ Gust of Wind",
                "large": "🫏 Large Donkey Cart (10)",
                "discount": "➖ Resource Discount"}
BONUS_STACK = [7, 6, 5, 4, 3]     # top first
# BGA farmer colours, in sprite order.
PLAYER_COLORS = ("🔵", "🟢", "🩷", "🟣", "🟡")
PLAYER_COLOR_NAMES = ("blue", "green", "pink", "purple",
                      "yellow")


# Real request-tile faces from the BGA spritesheet
# (sprite r1-r34 in assets/finca/images/spritesheet.webp):
# (sprite, value, req).  Values 1-3 are one food repeated,
# 4 is 2+2 (plus 4-of-a-kind crates), 5 is 3+2 (plus crates),
# 6 is 6-of-a-kind crates or 1 of each.
_TILE_FACES = (
    # value 1: 1 of one food
    ("r21", 1, {"fig": 1}), ("r20", 1, {"almond": 1}),
    ("r1", 1, {"fish": 1}), ("r19", 1, {"orange": 1}),
    ("r2", 1, {"grape": 1}), ("r18", 1, {"lemon": 1}),
    # value 2: 2 of one food
    ("r15", 2, {"fig": 2}), ("r14", 2, {"almond": 2}),
    ("r16", 2, {"fish": 2}), ("r13", 2, {"orange": 2}),
    ("r17", 2, {"grape": 2}), ("r12", 2, {"lemon": 2}),
    # value 3: 3 of one food
    ("r9", 3, {"fig": 3}), ("r22", 3, {"almond": 3}),
    ("r10", 3, {"fish": 3}), ("r23", 3, {"orange": 3}),
    ("r11", 3, {"grape": 3}), ("r8", 3, {"lemon": 3}),
    # value 4: 2+2 pairs, plus 4 of a kind
    ("r6", 4, {"fig": 2, "almond": 2}),
    ("r4", 4, {"orange": 2, "almond": 2}),
    ("r5", 4, {"fish": 2, "grape": 2}),
    ("r25", 4, {"grape": 2, "orange": 2}),
    ("r7", 4, {"lemon": 2, "fig": 2}),
    ("r24", 4, {"lemon": 2, "fish": 2}),
    ("r3", 4, {"any": 4}),
    # value 5: 3+2, plus 5 of a kind
    ("r29", 5, {"fig": 3, "fish": 2}),
    ("r31", 5, {"almond": 3, "grape": 2}),
    ("r34", 5, {"fish": 3, "almond": 2}),
    ("r30", 5, {"orange": 3, "fig": 2}),
    ("r32", 5, {"grape": 3, "lemon": 2}),
    ("r33", 5, {"lemon": 3, "orange": 2}),
    ("r28", 5, {"any": 5}),
    # value 6: 6 of a kind, 1 of each
    ("r26", 6, {"any": 6}),
    ("r27", 6, {"all": 1}),
)


def _build_tiles():
    """42 request tiles: the 34 real BGA faces above, with
    duplicates (copy counts are server-side on BGA) chosen to
    keep 7 tiles of each value 1-6: one extra single-food
    tile at values 1-3 (rotating fig/almond/fish) and the
    two 6-faces repeated to 7 (4x 1-of-each, 3x 6-of-a-kind).
    """
    tiles = {}
    tid = 0
    for sprite, value, req in _TILE_FACES:
        tid += 1
        tiles[tid] = {"value": value, "req": dict(req),
                      "sprite": sprite}
    # Duplicates, in value order, ids 35-42.
    for sprite, value, req in (
            _TILE_FACES[0],    # extra 1 fig
            _TILE_FACES[7],    # extra 2 almonds
            _TILE_FACES[14],   # extra 3 fish
            _TILE_FACES[33], _TILE_FACES[32], _TILE_FACES[33],
            _TILE_FACES[32], _TILE_FACES[33]):
        tid += 1
        tiles[tid] = {"value": value, "req": dict(req),
                      "sprite": sprite}
    return tiles


TILES = _build_tiles()
# 10 finca tiles, exactly as printed (sprites f1-f10):
# 6 single-food, 3 pairs, 1 donkey.
FINCA_TILES = (["fig"], ["lemon", "fish"], ["fish"], ["lemon"],
               ["grape"], ["orange"], ["fig", "almond"],
               ["orange", "grape"], ["donkey"], ["almond"])
FINCA_SPRITES = {tuple(f): f"f{i + 1}"
                 for i, f in enumerate(FINCA_TILES)}


def finca_sprite(foods):
    return FINCA_SPRITES.get(tuple(foods or ()), "fx2")


def tile_label(tid):
    t = TILES[tid]
    req = t["req"]
    if "any" in req:
        body = f"{req['any']} of a kind"
    elif "all" in req:
        body = "1 of each"
    else:
        body = "+".join(f"{n}{EMOJI[f]}" for f, n in req.items())
    return f"{t['value']}⭐ {body}"


def finca_label(foods):
    if foods == ["donkey"]:
        return "🫏 most foods"
    return "+".join(EMOJI[f] for f in foods)


def new_player(user_id, name):
    return {"user_id": user_id, "name": name,
            "food": {f: 0 for f in FOODS}, "carts": 0,
            "tiles": [], "fincas": [], "bonus": [],
            "bonus_sets": 0, "actions": [],
            "delivered": {f: 0 for f in FOODS}}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "place",
            "players": [new_player(creator_id, creator_name)],
            "action_tiles": False, "bonus_tiles": False,
            "blades": [], "farmers": [[] for _ in range(12)],
            "regions": [], "supply": {f: 0 for f in FOODS},
            "supply_total": 18, "carts_supply": 0,
            "carts_total": 0, "bonus_stack": [],
            "wooden_left": 0, "wooden_total": 0,
            "current": 0, "placed": 0, "end_triggered": False,
            "turn": _fresh_turn(), "winners": [], "winner": None,
            "events": []}


def _fresh_turn():
    return {"mode": "main", "capacity": 6, "discount": False,
            "large": False, "action_used": False,
            "delivered": 0, "cart_paid": False}


def set_option(g, name, enabled):
    """Lobby toggles (FB-0334): the two mini-expansions."""
    if name not in ("action_tiles", "bonus_tiles"):
        return "Unknown Finca option."
    if g.get("phase") != "lobby":
        return "Options can only be changed in the lobby."
    g[name] = bool(enabled)
    return None


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Finca needs 2-5 players."
    rng = rng or random
    blades = [f for f in FOODS for _ in range(2)]
    rng.shuffle(blades)
    g["blades"] = blades
    g["farmers"] = [[] for _ in range(12)]
    deck = list(TILES)
    rng.shuffle(deck)
    fincas = [list(f) for f in FINCA_TILES]
    rng.shuffle(fincas)
    g["regions"] = [{"name": REGIONS[i],
                     "stack": deck[i * 4:(i + 1) * 4],
                     "finca": fincas[i], "closed": False}
                    for i in range(10)]
    g["supply_total"] = SUPPLY_EACH[n]
    g["supply"] = {f: SUPPLY_EACH[n] for f in FOODS}
    g["carts_total"] = g["carts_supply"] = 2 * n
    g["wooden_total"] = g["wooden_left"] = WOODEN_FINCAS[n]
    g["bonus_stack"] = list(BONUS_STACK) if g["bonus_tiles"] else []
    for p in g["players"]:
        p["food"] = {f: 0 for f in FOODS}
        p["carts"] = 0
        p["tiles"] = []
        p["fincas"] = []
        p["bonus"] = []
        p["bonus_sets"] = 0
        p["delivered"] = {f: 0 for f in FOODS}
        p["actions"] = list(ACTION_TILES) if g["action_tiles"] else []
    g["current"] = rng.randrange(n)
    g["placed"] = 0
    g["end_triggered"] = False
    g["turn"] = _fresh_turn()
    g["winners"] = []
    g["winner"] = None
    g["phase"] = "play"
    g["step"] = "place"
    _event(g, "🫏 Finca started — First Harvest: "
              f"{g['players'][g['current']]['name']} places a "
              "farmer on a blade and takes 1 food.")
    return None


def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ---------------------------------------------------------------- scoring
def score(g, idx):
    p = g["players"][idx]
    return (sum(TILES[t]["value"] for t in p["tiles"])
            + 5 * len(p["fincas"]) + sum(p["bonus"]))


def scores(g):
    return [score(g, i) for i in range(len(g["players"]))]


def _winners(g):
    totals = scores(g)
    best = max(totals)
    tied = [i for i, s in enumerate(totals) if s == best]
    if len(tied) > 1:
        food = [sum(g["players"][i]["food"].values()) for i in tied]
        tied = [i for i, f in zip(tied, food) if f == max(food)]
    return [g["players"][i]["name"] for i in tied]


# ---------------------------------------------------------------- payments
def payments(p, tid, capacity, discount):
    """Ways p can pay for tile tid: [(choice, cost, delivered)].

    choice is the food chosen for a same-kind tile, the food
    discounted, or '-'.  delivered = foods handed over.
    """
    t = TILES[tid]
    value = t["value"]
    if discount and value < 2:
        return []
    delivered = value - (1 if discount else 0)
    if delivered > capacity:
        return []
    req = t["req"]
    out = []
    if "any" in req:
        for f in FOODS:
            if p["food"][f] >= delivered:
                out.append((f, {f: delivered}, delivered))
        return out
    base = {f: 1 for f in FOODS} if "all" in req else dict(req)
    variants = [(None, base)]
    if discount:
        variants = []
        for f in list(base):
            cost = dict(base)
            cost[f] -= 1
            if cost[f] == 0:
                del cost[f]
            variants.append((f, cost))
    for choice, cost in variants:
        if all(p["food"][f] >= n for f, n in cost.items()):
            out.append((choice or "-", cost, delivered))
    return out


def _deliver_options(g, idx, capacity, discount, prefix="deliver"):
    p = g["players"][idx]
    opts = []
    for r, region in enumerate(g["regions"]):
        if region["closed"] or not region["stack"]:
            continue
        tid = region["stack"][-1]
        for choice, cost, _d in payments(p, tid, capacity, discount):
            pay = "+".join(f"{n}{EMOJI[f]}" for f, n in cost.items())
            opts.append(_opt(
                f"{prefix}:{r}:{choice}",
                f"🫏 {region['name']}: {tile_label(tid)} "
                f"(pay {pay})"))
    return opts


def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


def _move_dest(g, blade):
    steps = len(g["farmers"][blade])
    return (blade + steps) % 12, steps


def pending_options(g):
    idx = actor_index(g)
    if idx is None:
        return []
    p = g["players"][idx]
    if g["step"] == "place":
        return [_opt(f"place:{b}",
                     f"{PLAYER_COLORS[idx]} Blade {b + 1} "
                     f"{EMOJI[g['blades'][b]]} "
                     f"({len(g['farmers'][b])} there) — take 1")
                for b in range(12)]
    turn = g["turn"]
    mode = turn["mode"]
    if mode == "gust":
        return [_opt(f"gust:{b}",
                     f"🌬️ Blade {b + 1} {EMOJI[g['blades'][b]]} "
                     f"— collect {len(g['farmers'][b]) + 1}")
                for b in range(12)]
    if mode == "delivering":
        opts = _deliver_options(g, idx, turn["capacity"],
                                turn["discount"])
        opts.append(_opt("finish",
                         f"✅ Finish delivery "
                         f"({6 if not turn['large'] else 10}"
                         f"−{turn['capacity']} delivered)"))
        return opts
    if mode == "moved":
        opts = []
        if "double" in p["actions"] and not turn["action_used"]:
            opts.append(_opt("act:double",
                             ACTION_LABEL["double"]
                             + " — move again"))
        opts.append(_opt("end", "✅ End turn"))
        return opts
    # mode main / extra_move: move options (+ delivery in main)
    opts = []
    seen = set()
    for b in range(12):
        if idx not in g["farmers"][b] or b in seen:
            continue
        seen.add(b)
        dest, steps = _move_dest(g, b)
        collect = len(g["farmers"][dest]) + (0 if dest == b else 1)
        if dest == b:
            collect = len(g["farmers"][b])
        opts.append(_opt(
            f"move:{b}",
            f"{PLAYER_COLORS[idx]} Blade {b + 1} → {dest + 1} "
            f"{EMOJI[g['blades'][dest]]} collect {collect}"))
    if mode == "extra_move":
        return opts
    if p["carts"]:
        opts += _deliver_options(g, idx, 6, False)
    if not turn["action_used"]:
        if "gust" in p["actions"]:
            opts.append(_opt("act:gust", ACTION_LABEL["gust"]
                             + " — place a farmer anywhere"))
        if "large" in p["actions"] and _deliver_options(g, idx, 10, False):
            opts.append(_opt("act:large", ACTION_LABEL["large"]))
        if ("discount" in p["actions"] and p["carts"]
                and _deliver_options(g, idx, 6, True)):
            opts.append(_opt("act:discount",
                             ACTION_LABEL["discount"]))
    return opts


# ---------------------------------------------------------------- mechanics
def _collect_food(g, idx, food, amount):
    amount = min(amount, g["supply_total"])
    if g["supply"][food] < amount:
        for p in g["players"]:
            p["food"][food] = 0
        g["supply"][food] = g["supply_total"]
        _event(g, f"↩️ Supply ran out of {EMOJI[food]} — everyone "
                  "returns theirs!")
    g["supply"][food] -= amount
    g["players"][idx]["food"][food] += amount
    return amount


def _collect_carts(g, idx, amount):
    if amount <= 0:
        return 0
    if g["carts_supply"] < amount:
        for p in g["players"]:
            p["carts"] = 0
        g["carts_supply"] = g["carts_total"]
        _event(g, "↩️ No carts left — everyone returns theirs!")
    g["carts_supply"] -= amount
    g["players"][idx]["carts"] += amount
    return amount


def _crossings(blade, steps):
    """Donkey icons crossed moving clockwise from blade."""
    crossed = 0
    for s in range(1, steps + 1):
        if (blade + s - 1) % 12 in (5, 11):
            crossed += 1
    return crossed


def _do_move(g, idx, blade):
    p = g["players"][idx]
    dest, steps = _move_dest(g, blade)
    g["farmers"][blade].remove(idx)
    g["farmers"][dest].append(idx)
    food = g["blades"][dest]
    got = _collect_food(g, idx, food, len(g["farmers"][dest]))
    carts = _collect_carts(g, idx, _crossings(blade, steps))
    _event(g, f"{PLAYER_COLORS[idx]} {p['name']} moves blade "
              f"{blade + 1} → {dest + 1}, collects {got}"
              f"{EMOJI[food]}"
              + (f" and {carts} 🫏 cart" if carts else "") + ".")
    return dest


def _award_finca(g, region):
    foods = region["finca"]
    region["closed"] = True
    region["finca"] = None
    if foods == ["donkey"]:
        counts = [sum(TILES[t]["value"] for t in p["tiles"])
                  for p in g["players"]]
    else:
        counts = [sum(p["delivered"][f] for f in foods)
                  for p in g["players"]]
    best = max(counts) if counts else 0
    winners = [i for i, c in enumerate(counts) if c == best]
    if best > 0 and len(winners) == 1:
        w = winners[0]
        g["players"][w]["fincas"].append(foods)
        _event(g, f"🏡 {region['name']} finca ({finca_label(foods)}) "
                  f"goes to {g['players'][w]['name']} "
                  f"({best} delivered) — 5⭐!")
    else:
        _event(g, f"🏡 {region['name']} finca ({finca_label(foods)}) "
                  "is tied — nobody takes it.")
    if g["wooden_left"] > 0:
        g["wooden_left"] -= 1
        if g["wooden_left"] == 0:
            g["end_triggered"] = True
            _event(g, "🏁 Last wooden finca placed — game ends "
                      "after this turn!")


def _check_bonus(g, idx):
    if not g["bonus_tiles"]:
        return
    p = g["players"][idx]
    values = [TILES[t]["value"] for t in p["tiles"]]
    sets = min(values.count(v) for v in range(1, 7))
    while sets > p["bonus_sets"] and g["bonus_stack"]:
        tile = g["bonus_stack"].pop(0)
        p["bonus"].append(tile)
        p["bonus_sets"] += 1
        _event(g, f"🎁 {p['name']} completed a 1-6 set and takes "
                  f"the {tile}⭐ bonus tile!")


def _do_deliver(g, idx, region_idx, choice):
    p = g["players"][idx]
    turn = g["turn"]
    region = g["regions"][region_idx]
    tid = region["stack"][-1]
    match = [x for x in payments(p, tid, turn["capacity"],
                                 turn["discount"])
             if x[0] == choice]
    if not match:
        return "You cannot pay for that tile."
    _choice, cost, delivered = match[0]
    if not turn["cart_paid"] and not turn["large"]:
        if not p["carts"]:
            return "You need a donkey cart to deliver."
        p["carts"] -= 1
        g["carts_supply"] += 1
        turn["cart_paid"] = True
    for f, n in cost.items():
        p["food"][f] -= n
        g["supply"][f] += n
    # Majority record: the tile's printed foods.
    req = TILES[tid]["req"]
    if "any" in req:
        p["delivered"][choice] += req["any"]
    elif "all" in req:
        for f in FOODS:
            p["delivered"][f] += 1
    else:
        for f, n in req.items():
            p["delivered"][f] += n
    region["stack"].pop()
    p["tiles"].append(tid)
    turn["capacity"] -= delivered
    turn["delivered"] += 1
    _event(g, f"🫏 {p['name']} delivers to {region['name']} "
              f"and takes {tile_label(tid)}.")
    _check_bonus(g, idx)
    if not region["stack"] and not region["closed"]:
        _award_finca(g, region)
    return None


def _end_turn(g):
    if g["end_triggered"]:
        g["phase"] = "game_end"
        g["winners"] = _winners(g)
        g["winner"] = g["winners"][0] if g["winners"] else None
        totals = scores(g)
        _event(g, "🏆 Game over — " + ", ".join(
            f"{p['name']} {totals[i]}⭐"
            for i, p in enumerate(g["players"]))
            + f". Winner: {', '.join(g['winners'])}!")
        return
    g["current"] = (g["current"] + 1) % len(g["players"])
    g["turn"] = _fresh_turn()


def apply_action(g, actor_idx, choice, rng=None):
    if g["phase"] != "play":
        return "Game is not running."
    if actor_idx != g["current"]:
        return "Not your turn."
    legal = {o["id"] for o in pending_options(g) if o["enabled"]}
    if choice not in legal:
        return "That action is not available now."
    p = g["players"][actor_idx]
    turn = g["turn"]
    if choice.startswith("place:"):
        blade = int(choice.split(":")[1])
        g["farmers"][blade].append(actor_idx)
        food = g["blades"][blade]
        _collect_food(g, actor_idx, food, 1)
        _event(g, f"{PLAYER_COLORS[actor_idx]} {p['name']} places "
                  f"a farmer on blade {blade + 1}, takes "
                  f"1{EMOJI[food]}.")
        g["placed"] += 1
        total = FARMERS[len(g["players"])] * len(g["players"])
        if g["placed"] >= total:
            g["step"] = "play"
            g["current"] = (g["current"] + 1) % len(g["players"])
            # First Harvest ends; the player after the last
            # placement would start -- rotate back so the start
            # player (who placed first) opens, per rulebook.
            g["current"] = (g["current"] - total) % len(g["players"])
            g["turn"] = _fresh_turn()
            _event(g, "🌾 First Harvest done — "
                      f"{g['players'][g['current']]['name']} "
                      "takes the first turn.")
        else:
            g["current"] = (g["current"] + 1) % len(g["players"])
        return None
    if choice.startswith("move:"):
        _do_move(g, actor_idx, int(choice.split(":")[1]))
        if turn["mode"] == "extra_move":
            _end_turn(g)
        elif "double" in p["actions"] and not turn["action_used"]:
            turn["mode"] = "moved"
        else:
            _end_turn(g)
        return None
    if choice == "act:double":
        p["actions"].remove("double")
        turn["action_used"] = True
        turn["mode"] = "extra_move"
        _event(g, f"🔁 {p['name']} plays Double Move!")
        return None
    if choice == "act:gust":
        p["actions"].remove("gust")
        turn["action_used"] = True
        turn["mode"] = "gust"
        return None
    if choice.startswith("gust:"):
        blade = int(choice.split(":")[1])
        # Move one of own farmers (from the fullest own blade)
        # to the chosen blade; collect, but no cart.
        own = [b for b in range(12) if actor_idx in g["farmers"][b]]
        src = max(own, key=lambda b: len(g["farmers"][b]))
        if src != blade:
            g["farmers"][src].remove(actor_idx)
            g["farmers"][blade].append(actor_idx)
        food = g["blades"][blade]
        got = _collect_food(g, actor_idx, food,
                            len(g["farmers"][blade]))
        _event(g, f"🌬️ {p['name']} gusts a farmer to blade "
                  f"{blade + 1}, collects {got}{EMOJI[food]} "
                  "(no cart).")
        _end_turn(g)
        return None
    if choice in ("act:large", "act:discount"):
        kind = choice.split(":")[1]
        p["actions"].remove(kind)
        turn["action_used"] = True
        turn["mode"] = "delivering"
        turn["large"] = kind == "large"
        turn["discount"] = kind == "discount"
        turn["capacity"] = 10 if kind == "large" else 6
        _event(g, f"{ACTION_LABEL[kind]} — {p['name']} uses it!")
        return None
    if choice.startswith("deliver:"):
        _pre, r, food_choice = choice.split(":", 2)
        if turn["mode"] == "main":
            turn["mode"] = "delivering"
            turn["capacity"] = 6
        err = _do_deliver(g, actor_idx, int(r), food_choice)
        if err:
            return err
        if turn["capacity"] <= 0 or not _deliver_options(
                g, actor_idx, turn["capacity"], turn["discount"]):
            _end_turn(g)
        return None
    if choice in ("finish", "end"):
        _end_turn(g)
        return None
    return "Unknown action."


# ---------------------------------------------------------------- views
def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🫏 <b>Finca lobby</b> ({len(g['players'])}/"
                f"{MAX_PLAYERS})\nPlayers: {names}\n"
                f"🎴 Action tiles mini-expansion: "
                f"{'✅ on' if g['action_tiles'] else '⬜ off'} · "
                f"🎁 Bonus tiles mini-expansion: "
                f"{'✅ on' if g['bonus_tiles'] else '⬜ off'}\n"
                "Tap 🙋 Join Finca, toggle the mini-expansions, "
                "add NPCs if you like, then ▶️ Start game — or "
                "open the Mini App below.")
    totals = scores(g)
    lines = [f"🫏 <b>Finca</b> — 🏡 wooden fincas left "
             f"{g['wooden_left']}/{g['wooden_total']} · 🫏 carts "
             f"in supply {g['carts_supply']}"
             + (f" · 🎁 bonus {g['bonus_stack']}"
                if g["bonus_tiles"] else "")]
    lines.append("🎡 " + " ".join(
        f"{EMOJI[g['blades'][b]]}"
        + "".join(PLAYER_COLORS[i] for i in g["farmers"][b])
        for b in range(12)))
    lines.append("🏘️ " + " · ".join(
        f"{r['name']} "
        + ("🏡" if r["closed"] else
           f"{tile_label(r['stack'][-1])} ({len(r['stack'])}) "
           f"[{finca_label(r['finca'])}]")
        for r in g["regions"]))
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        food = " ".join(f"{EMOJI[f]}×{p['food'][f]}"
                        for f in FOODS if p["food"][f]) or "—"
        lines.append(
            f"{turn}{PLAYER_COLORS[i]} <b>{p['name']}</b> — "
            f"⭐ {totals[i]} · 🫏×{p['carts']} · "
            f"🎫×{len(p['tiles'])} · 🏡×{len(p['fincas'])}"
            + (f" · 🎁{p['bonus']}" if p["bonus"] else "")
            + f"\n   {food}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def _tile_meta(tid):
    t = TILES[tid]
    return {"id": tid, "value": t["value"], "req": dict(t["req"]),
            "sprite": t["sprite"], "label": tile_label(tid)}


def state_for_player(g, viewer_index):
    """Board JSON: everything in Finca is public; only the
    actor receives pending options."""
    totals = scores(g) if g["players"] else []
    actor = actor_index(g)
    visible = set()
    regions = []
    for r in g["regions"]:
        top = r["stack"][-1] if r["stack"] else None
        if top is not None:
            visible.add(top)
        regions.append({"name": r["name"], "top": top,
                        "stack_count": len(r["stack"]),
                        "finca": r["finca"], "closed": r["closed"],
                        "finca_sprite": finca_sprite(r["finca"]),
                        "finca_label": finca_label(r["finca"])
                        if r["finca"] else None})
    players = []
    for i, p in enumerate(g["players"]):
        visible.update(p["tiles"])
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "score": totals[i],
            "color": PLAYER_COLORS[i],
            "color_name": PLAYER_COLOR_NAMES[i],
            "food": dict(p["food"]),
            "carts": p["carts"], "tiles": list(p["tiles"]),
            "fincas": [list(f) for f in p["fincas"]],
            "finca_sprites": [finca_sprite(f)
                              for f in p["fincas"]],
            "bonus": list(p["bonus"]), "actions": list(p["actions"]),
            "delivered": dict(p["delivered"])})
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "step": g["step"], "current": g["current"],
        "actor": actor, "me": viewer_index,
        "max_players": MAX_PLAYERS,
        "action_tiles": g["action_tiles"],
        "bonus_tiles": g["bonus_tiles"],
        "blades": list(g["blades"]),
        "farmers": [list(f) for f in g["farmers"]],
        "regions": regions, "supply": dict(g["supply"]),
        "carts_supply": g["carts_supply"],
        "bonus_stack": list(g["bonus_stack"]),
        "wooden_left": g["wooden_left"],
        "wooden_total": g["wooden_total"],
        "turn": dict(g["turn"]), "players": players,
        "tiles": {str(t): _tile_meta(t) for t in visible},
        "pending_options": pending_options(g)
        if viewer_index == actor else [],
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC
def _state_value(g, idx):
    p = g["players"][idx]
    value = score(g, idx) * 3.0
    value += sum(p["food"].values()) * 0.35
    value += p["carts"] * 0.9
    # Near-complete 1-6 sets and finca majorities are valuable.
    values = [TILES[t]["value"] for t in p["tiles"]]
    value += sum(0.3 for v in range(1, 7) if values.count(v) > p["bonus_sets"])
    for r in g["regions"]:
        if r["closed"] or not r["finca"] or r["finca"] == ["donkey"]:
            continue
        mine = sum(p["delivered"][f] for f in r["finca"])
        theirs = max((sum(q["delivered"][f] for f in r["finca"])
                      for j, q in enumerate(g["players"]) if j != idx),
                     default=0)
        if mine > theirs:
            value += 1.2
    value += len(p["actions"]) * 0.4
    return value


def _npc_choose(g, rng):
    idx = actor_index(g)
    opts = [o["id"] for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    best, best_value = None, None
    for oid in opts:
        sim = copy.deepcopy(g)
        if apply_action(sim, idx, oid, rng=random.Random(0)):
            continue
        value = _state_value(sim, idx)
        # Delivering now beats hoarding; finishing early and
        # burning action tiles need a real payoff.
        if oid.startswith("deliver:"):
            value += 0.6
        if oid in ("finish", "end"):
            value -= 0.8 if any(o.startswith("deliver:")
                                for o in opts) else 0.0
        if oid.startswith("act:"):
            value -= 0.5
        value += rng.random() * 0.02
        if best_value is None or value > best_value:
            best, best_value = oid, value
    return best or opts[0]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must
    act or the game ends.  on_step (replay ticks) is called
    once before the first NPC decision, then after each."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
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
    "🫏 <b>Finca</b> (2-5 players) — harvest Mallorca's foods "
    "on the windmill and deliver them to its communities.\n"
    "• <b>First Harvest:</b> in turn order place a farmer on "
    "any of the 12 windmill blades and take 1 food of that "
    "blade's type, until all farmers are placed.\n"
    "• Your turn, choose one: <b>Move a Farmer</b> clockwise "
    "exactly as many blades as there are farmers on its blade, "
    "then collect as many foods of the landing blade's type "
    "as there are farmers there; crossing a 🫏 donkey icon "
    "earns a donkey cart. Or <b>Make a Delivery</b>: return 1 "
    "cart and deliver up to 6 foods, satisfying communities' "
    "face-up request tiles exactly (worth their food count).\n"
    "• If the supply cannot cover food or carts you must take, "
    "everyone returns all of theirs first, then you take.\n"
    "• Emptying a community awards its 🏡 finca tile (5⭐) to "
    "whoever delivered most of the food(s) shown (🫏 tile: "
    "most foods total); ties award nobody. Placing the last "
    "wooden finca ends the game after that turn. Tie-break: "
    "most food left.\n"
    "• Lobby mini-expansions: 🎴 <b>Action Tiles</b> (🔁 "
    "Double Move, 🌬️ Gust of Wind, 🫏 Large Cart = deliver "
    "10, ➖ Discount = 1 food less; one per turn, once per "
    "game) and 🎁 <b>Bonus Tiles</b> (collect request tiles "
    "of every value 1-6 for a 7/6/5/4/3⭐ bonus).\n"
    "Commands: /finca /finca_join /finca_join_npc "
    "/finca_start /finca_act &lt;action&gt; /finca_cancel "
    "/finca_rules /finca_rematch — or tap the windmill, "
    "communities and tiles in the Mini App."
)
