"""CATAN base game. Seats and all board locations are zero-based indices."""
import math
import random
from collections import Counter
from itertools import combinations_with_replacement

MIN_PLAYERS, MAX_PLAYERS = 3, 4
RULES = """🏝 <b>Catan · 3–4 players</b>
Reach 10 points on your turn. Place a settlement and an adjacent road twice, in snake order. Your second settlement supplies your starting resources.
• Roll: matching hexes pay adjacent settlements 1 card and cities 2. On 7 everyone with over 7 discards half (round down); move the robber to block a hex and steal from a neighbor.
• Trade and build in any order. Exchange 4 matching cards for 1, or use ports (3:1 or 2:1). Offer trades directly to another player.
• Roads cost lumber + brick. A settlement (1 point) adds wool + grain to that cost. Leave at least two edges between buildings. Upgrade to a city (2 points) for 3 ore + 2 grain.
• Buy development for ore + wool + grain. Play one older card per turn, even before rolling. Hidden points count immediately.
• Longest Road (5+) and Largest Army (3+ knights) each earn 2 points. Beat the holder to take the title."""

RESOURCES = ("lumber", "brick", "wool", "grain", "ore")
COST = {
    "road": dict(lumber=1, brick=1),
    "settle": dict(lumber=1, brick=1, wool=1, grain=1),
    "city": dict(ore=3, grain=2),
    "buy": dict(ore=1, grain=1, wool=1),
}
PHASES = {
    "lobby": "Gather 3–4 players", "setup": "Place a settlement",
    "setup_road": "Place an adjoining road", "roll": "Roll the dice",
    "discard": "Discard half your resources", "robber": "Move the robber",
    "steal": "Choose a player to rob", "play": "Trade, build or end turn",
    "trade": "Respond to trade", "roads": "Build a free road", "game_end": "Game over",
}


def _island():
    # Integer lattice: one unit horizontally is sqrt(3) times a vertical unit.
    centers = [(x, 3*y) for y in range(-2, 3)
               for x in range(abs(y)-4, 5-abs(y), 2)]
    vertices, edges, tiles = [], [], []
    for x, y in centers:
        corners = []
        for dx, dy in [(0, -2), (1, -1), (1, 1), (0, 2), (-1, 1), (-1, -1)]:
            point = (x+dx, y+dy)
            if point not in vertices:
                vertices.append(point)
            corners.append(vertices.index(point))
        tiles.append(corners)
        for u, v in zip(corners, corners[1:] + corners[:1]):
            edge = tuple(sorted((u, v)))
            if edge not in edges:
                edges.append(edge)
    coast = [e for e, (u, v) in enumerate(edges)
             if sum(u in tile and v in tile for tile in tiles) == 1]

    def angle(e):
        (x, y), (a, b) = (vertices[v] for v in edges[e])
        return math.atan2(y+b, x+a)

    coast.sort(key=angle)
    return centers, vertices, edges, tiles, [coast[i] for i in (0, 3, 7, 10, 13, 17, 20, 23, 27)]


CENTERS, VERTICES, EDGES, TILES, PORTS = _island()
LINKS = [[(e, a+b-v) for e, (a, b) in enumerate(EDGES) if v in (a, b)]
         for v in range(len(VERTICES))]
ADJACENT = [[i for i, tile in enumerate(TILES) if v in tile] for v in range(len(VERTICES))]


def new_player(user_id, name):
    return dict(user_id=user_id, name=name, hand=dict.fromkeys(RESOURCES, 0),
                cards=[], bought=[], knights=0, length=0)


def new_game(chat_id, creator_id, creator_name):
    return dict(chat_id=chat_id, created_by=creator_id, phase="lobby",
                players=[new_player(creator_id, creator_name)], log=[], revision=0)


def start_game(g):
    n = len(g["players"])
    if g["phase"] != "lobby" or not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Start a lobby with 3–4 players."
    terrain = list(RESOURCES)*3 + ["lumber", "grain", "wool", "desert"]
    random.shuffle(terrain)
    numbers = [0]*19
    tokens = iter([5, 2, 6, 3, 8, 10, 9, 12, 11, 4, 8, 10, 9, 4, 5, 6, 3, 11])
    for h in (0, 3, 7, 12, 16, 17, 18, 15, 11, 6, 2, 1, 4, 8, 13, 14, 10, 5, 9):
        if terrain[h] != "desert":
            numbers[h] = next(tokens)
    ports = list(RESOURCES) + ["any"]*4
    deck = ["knight"]*14 + ["point"]*5 + ["roads", "plenty", "monopoly"]*2
    random.shuffle(ports)
    random.shuffle(deck)
    first = random.randrange(n)
    order = [(first+i) % n for i in range(n)]
    g.update(phase="setup", terrain=terrain, numbers=numbers, ports=ports,
             deck=deck, robber=terrain.index("desert"), roads=[None]*len(EDGES),
             buildings=[None]*len(VERTICES), cities=[], setup=order+order[::-1],
             turn=first, dice=[], played=False, longest=None, army=None, revision=1)
    g["log"].append("Place two settlements and roads in snake order.")


def actor(g):
    if g["phase"] == "discard":
        return g["discard"][0]
    if g["phase"] == "trade":
        return g["offer"]["to"]
    if g["phase"] not in ("lobby", "game_end"):
        return g["turn"]


def current_player(g):
    seat = actor(g)
    return g["players"][seat] if seat is not None else None


def bank(g):
    return {r: 19-sum(p["hand"][r] for p in g["players"]) for r in RESOURCES}


def rates(g, seat):
    ports = {kind for e, kind in zip(PORTS, g["ports"])
             if any(g["buildings"][v] == seat for v in EDGES[e])}
    return {r: 2 if r in ports else 3 if "any" in ports else 4 for r in RESOURCES}


def points(g, i, private=False):
    p = g["players"][i]
    return (g["buildings"].count(i) + sum(g["buildings"][v] == i for v in g["cities"])
            + 2*(g["longest"] == i) + 2*(g["army"] == i)
            + ((p["cards"] + p["bought"]).count("point") if private else 0))


def longest_road(g, i):
    def walk(v, used):
        if used and g["buildings"][v] not in (None, i):
            return 0
        return max((1 + walk(w, used | {e}) for e, w in LINKS[v]
                    if g["roads"][e] == i and e not in used), default=0)

    return max((walk(v, set()) for e, owner in enumerate(g["roads"])
                if owner == i for v in EDGES[e]), default=0)


def _award(g, title, field, minimum):
    high = max(p[field] for p in g["players"])
    contenders = [i for i, p in enumerate(g["players"]) if p[field] == high >= minimum]
    if g[title] not in contenders:
        g[title] = contenders[0] if len(contenders) == 1 else None


def _clear(g, v):
    return g["buildings"][v] is None and all(g["buildings"][w] is None for _, w in LINKS[v])


def _connected(g, i, v):
    owner = g["buildings"][v]
    if owner is not None:
        return owner == i
    return any(g["roads"][e] == i for e, _ in LINKS[v])


def _roads(g, i):
    if g["roads"].count(i) >= 15:
        return []
    return [f"road:{e}" for e, ends in enumerate(EDGES)
            if g["roads"][e] is None and any(_connected(g, i, v) for v in ends)]


def _has(hand, cost):
    return all(hand[r] >= count for r, count in cost.items())


def _transfer(hand, counts, sign=1):
    for r, count in counts.items():
        hand[r] += sign*count


def _victims(g):
    return sorted({i for v in TILES[g["robber"]] if (i := g["buildings"][v]) is not None
                   and i != g["turn"] and any(g["players"][i]["hand"].values())})


def legal_actions(g):
    """Only for the acting seat. Bundle sizes for discard/offer are validated separately."""
    i, phase = actor(g), g["phase"]
    if i is None:
        return []
    p = g["players"][i]
    hand = p["hand"]
    if phase == "setup":
        return [f"settle:{v}" for v in range(len(VERTICES)) if _clear(g, v)]
    if phase == "setup_road":
        return [f"road:{e}" for e, _ in LINKS[g["anchor"]] if g["roads"][e] is None]
    if phase == "roads":
        return _roads(g, i)
    if phase == "discard":
        return ["discard"]
    if phase == "robber":
        return [f"robber:{h}" for h in range(19) if h != g["robber"]]
    if phase == "steal":
        return [f"steal:{j}" for j in _victims(g)]
    if phase == "trade":
        return ["decline"] + (["accept"] if _has(hand, g["offer"]["want"]) else [])

    stock = bank(g)
    actions = ["roll"] if phase == "roll" else ["end"]
    if not g["played"]:
        if "knight" in p["cards"]:
            actions.append("knight")
        if "roads" in p["cards"] and _roads(g, i):
            actions.append("roads")
        if "monopoly" in p["cards"]:
            actions.extend(f"monopoly:{r}" for r in RESOURCES)
        if "plenty" in p["cards"]:
            actions.extend(f"plenty:{a}:{b}" for a, b in combinations_with_replacement(RESOURCES, 2)
                           if _has(stock, Counter([a, b])))
    if phase == "roll":
        return actions

    homes = [v for v, owner in enumerate(g["buildings"]) if owner == i and v not in g["cities"]]
    if _has(hand, COST["city"]) and g["buildings"].count(i)-len(homes) < 4:
        actions.extend(f"city:{v}" for v in homes)
    if _has(hand, COST["settle"]) and len(homes) < 5:
        actions.extend(f"settle:{v}" for v in range(len(VERTICES))
                       if _clear(g, v) and _connected(g, i, v))
    if _has(hand, COST["road"]):
        actions.extend(_roads(g, i))
    if _has(hand, COST["buy"]) and g["deck"]:
        actions.append("buy")
    for r, cost in rates(g, i).items():
        if hand[r] >= cost:
            actions.extend(f"bank:{r}:{s}" for s in RESOURCES if r != s and stock[s])
    if any(hand.values()):
        actions.append("offer")
    return actions


def _produce(g, roll):
    demand = {r: Counter() for r in RESOURCES}
    for h, number in enumerate(g["numbers"]):
        if roll == number and h != g["robber"]:
            for v in TILES[h]:
                i = g["buildings"][v]
                if i is not None:
                    demand[g["terrain"][h]][i] += 1 + (v in g["cities"])
    stock = bank(g)
    for r, counts in demand.items():
        if len(counts) > 1 and sum(counts.values()) > stock[r]:
            continue
        for i, n in counts.items():
            g["players"][i]["hand"][r] += min(n, stock[r])


def _build(g, i, kind, pos):
    if kind == "city":
        g["cities"].append(pos)
        return
    if kind == "settle":
        g["buildings"][pos] = i
        if g["phase"] == "setup":
            g.update(phase="setup_road", anchor=pos)
            if len(g["setup"]) <= len(g["players"]):
                for h in ADJACENT[pos]:
                    r = g["terrain"][h]
                    if r != "desert":
                        g["players"][i]["hand"][r] += 1
    else:
        g["roads"][pos] = i
        if g["phase"] == "setup_road":
            g["setup"].pop(0)
            if g["setup"]:
                g.update(turn=g["setup"][0], phase="setup")
            else:
                g["phase"] = "roll"
        elif g["phase"] == "roads":
            g["free"] -= 1
            if not g["free"] or not _roads(g, i):
                g["phase"] = g["resume"]
    # Settlements can split an opponent's route.
    for seat, player in enumerate(g["players"]):
        if kind == "settle" or seat == i:
            player["length"] = longest_road(g, seat)
    _award(g, "longest", "length", 5)


def _bundle(value):
    if (isinstance(value, dict) and value and all(
            r in RESOURCES and type(n) is int and 1 <= n <= 19 for r, n in value.items())):
        return value.copy()


def move(g, seat, choice, payload=None):
    payload = payload or {}
    phase = g["phase"]
    if seat is None:
        return "Join the game first."
    if phase == "trade" and seat == g["turn"] and choice == "withdraw":
        g["phase"] = "play"
        g.pop("offer")
        g["revision"] += 1
        g["log"].append("Trade withdrawn.")
        g["log"] = g["log"][-24:]
        return
    if seat != actor(g):
        return "Not your turn."
    if choice not in legal_actions(g):
        return "That move is not available."
    p = g["players"][seat]
    hand = p["hand"]
    kind, *args = choice.split(":")
    if phase == "play" and kind in COST:
        _transfer(hand, COST[kind], -1)
    if kind in ("knight", "roads", "monopoly", "plenty"):
        p["cards"].remove(kind)
        g.update(played=True, resume=phase)

    if kind in ("road", "settle", "city"):
        _build(g, seat, kind, int(args[0]))
        event = {"road": "built a road", "city": "built a city", "settle": "settled"}[kind]
    elif kind == "roll":
        g["dice"] = [random.randint(1, 6) for _ in range(2)]
        total = sum(g["dice"])
        event = f"rolled {total}"
        if total == 7:
            queue = [j for j, player in enumerate(g["players"]) if sum(player["hand"].values()) > 7]
            g.update(discard=queue, phase="discard" if queue else "robber", resume="play")
        else:
            _produce(g, total)
            g["phase"] = "play"
    elif kind == "discard":
        cards = _bundle(payload.get("give"))
        if not cards or not _has(hand, cards) or sum(cards.values()) != sum(hand.values())//2:
            return "Choose exactly half your resources, rounded down."
        _transfer(hand, cards, -1)
        g["discard"].pop(0)
        if not g["discard"]:
            g["phase"] = "robber"
        event = f"discarded {sum(cards.values())} cards"
    elif kind == "robber":
        g["robber"] = int(args[0])
        g["phase"] = "steal" if _victims(g) else g["resume"]
        event = "moved the robber"
    elif kind == "steal":
        victim = g["players"][int(args[0])]
        r = random.choice(list(Counter(victim["hand"]).elements()))
        victim["hand"][r] -= 1
        hand[r] += 1
        event = "stole a card from " + victim["name"]
        g["phase"] = g["resume"]
    elif kind == "bank":
        give, take = args
        count = rates(g, seat)[give]
        hand[give] -= count
        hand[take] += 1
        event = f"traded {count} {give} for {take}"
    elif kind == "offer":
        to = payload.get("to")
        give, want = _bundle(payload.get("give")), _bundle(payload.get("want"))
        if (type(to) is not int or not 0 <= to < len(g["players"]) or to == seat
                or not give or not want or give.keys() & want.keys() or not _has(hand, give)):
            return "Offer different resources to another player."
        g.update(phase="trade", offer=dict(to=to, give=give, want=want))
        event = "offered a trade to " + g["players"][to]["name"]
    elif kind in ("accept", "decline"):
        offer = g.pop("offer")
        if kind == "accept":
            for key, sign in (("give", 1), ("want", -1)):
                _transfer(hand, offer[key], sign)
                _transfer(g["players"][g["turn"]]["hand"], offer[key], -sign)
        g["phase"] = "play"
        event = "accepted the trade" if kind == "accept" else "declined the trade"
    elif kind == "buy":
        p["bought"].append(g["deck"].pop())
        event = "bought a development card"
    elif kind == "knight":
        p["knights"] += 1
        _award(g, "army", "knights", 3)
        g["phase"] = "robber"
        event = "played a knight"
    elif kind == "roads":
        g.update(phase="roads", free=2)
        event = "played Road Building"
    elif kind == "plenty":
        _transfer(hand, Counter(args))
        event = "played Year of Plenty"
    elif kind == "monopoly":
        r = args[0]
        for j, other in enumerate(g["players"]):
            if j != seat:
                hand[r] += other["hand"][r]
                other["hand"][r] = 0
        event = f"monopolized {r}"
    else:
        p["cards"].extend(p["bought"])
        p["bought"] = []
        g.update(phase="roll", dice=[], played=False, turn=(seat+1) % len(g["players"]))
        event = "ended the turn"

    g["log"].append(f"{p['name']} {event}.")
    g["revision"] += 1
    if points(g, g["turn"], True) >= 10:
        g.update(phase="game_end", winner=g["turn"])
        g["log"].append(g["players"][g["turn"]]["name"] + " wins!")
    g["log"] = g["log"][-24:]


def board_json(g, viewer_id=None):
    me = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    players = [dict(name=p["name"], user_id=p["user_id"], npc=bool(p.get("npc")))
               for p in g["players"]]
    can_act = me is not None and me == actor(g)
    board = dict(chat_id=g["chat_id"], phase=g["phase"], players=players, me=me,
                 actor=actor(g), can_act=can_act, is_player=me is not None,
                 prompt=PHASES[g["phase"]], revision=g["revision"], log=g["log"][:])
    if g["phase"] == "lobby":
        return board
    for i, p in enumerate(g["players"]):
        players[i].update(points=points(g, i, i == me or g.get("winner") == i),
                          resources=sum(p["hand"].values()), knights=p["knights"],
                          length=p["length"], development=len(p["cards"])+len(p["bought"]))
    board.update({k: g.get(k) for k in ("terrain", "numbers", "robber", "ports", "turn",
                                        "longest", "army", "winner", "offer")})
    board.update(centers=CENTERS, edges=EDGES, vertices=VERTICES, port_edges=PORTS,
                 buildings=g["buildings"][:], cities=g["cities"][:], roads=g["roads"][:],
                 dice=g["dice"][:], bank=bank(g), deck_count=len(g["deck"]),
                 options=[{"id": a} for a in legal_actions(g)] if can_act else [])
    if me is not None:
        p = g["players"][me]
        board.update(hand=p["hand"].copy(), cards=p["cards"][:], bought=p["bought"][:],
                     rates=rates(g, me))
    return board


def npc_move(g):
    """Choose only from the same actions as a phone; never inspect rival hands."""
    i = actor(g)
    hand = g["players"][i]["hand"]
    choices = legal_actions(g)

    def position(a):
        return int(a.split(":")[1])

    def yield_score(h):
        return max(0, 6-abs(7-g["numbers"][h]))

    def value(v):
        return sum(yield_score(h) for h in ADJACENT[v])

    def road_value(a):
        # Aim for a productive, unoccupied intersection up to two steps away.
        ends = EDGES[position(a)]
        return max((value(v) if _clear(g, v) else
                    max((value(w)*0.6 for _, w in LINKS[v] if _clear(g, w)), default=0)
                    for v in ends if not _connected(g, i, v)), default=-1)

    def threat(a):
        h = position(a)
        owners = [g["buildings"][v] for v in TILES[h]]
        return yield_score(h)*sum(-3 if j == i else 1 for j in owners if j is not None)

    if "discard" in choices:
        kept = hand.copy()
        give = Counter()
        for _ in range(sum(hand.values())//2):
            r = max(kept, key=kept.get)
            kept[r] -= 1
            give[r] += 1
        return move(g, i, "discard", {"give": give})
    if "decline" in choices:
        trade = g["offer"]
        fair = sum(trade["give"].values()) >= sum(trade["want"].values())
        return move(g, i, "accept" if fair and "accept" in choices else "decline")
    for prefix, score in (("robber:", threat), ("city:", lambda a: value(position(a))),
                          ("settle:", lambda a: value(position(a)))):
        options = [a for a in choices if a.startswith(prefix)]
        if options:
            return move(g, i, max(options, key=score))
    if "roll" in choices:
        return move(g, i, "roll")
    if "end" not in choices:
        return move(g, i, max(choices, key=road_value) if g["phase"] in ("roads", "setup_road")
                    else random.choice(choices))
    for card in ("knight", "roads"):
        if card in choices:
            return move(g, i, card)
    for prefix in ("plenty:", "monopoly:"):
        options = [a for a in choices if a.startswith(prefix)]
        if options:
            return move(g, i, min(options, key=lambda a: sum(hand[r] for r in a.split(":")[1:])))
    roads = [a for a in choices if a.startswith("road:")]
    can_settle = any(_clear(g, v) and _connected(g, i, v) for v in range(len(VERTICES)))
    if "buy" in choices and (not roads or can_settle or hand["ore"] < 2):
        return move(g, i, "buy")
    if roads and not can_settle:
        return move(g, i, max(roads, key=road_value))
    targets = ["city", "settle" if can_settle else "road", "buy"]
    for target in targets:
        if target == "buy" and not g["deck"]:
            continue
        cost = COST[target]
        for a in choices:
            if a.startswith("bank:"):
                _, r, s = a.split(":")
                if hand[s] < cost.get(s, 0) and hand[r]-rates(g, i)[r] >= cost.get(r, 0):
                    return move(g, i, a)
    return move(g, i, "buy" if "buy" in choices else "end")


def autoplay_npcs(g, on_step=None):
    for step in range(150):
        p = current_player(g)
        if not p or not p.get("npc"):
            break
        if on_step and step == 0:
            on_step(g)
        if npc_move(g):
            break
        if on_step:
            on_step(g)
