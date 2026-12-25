"""7 Wonders, second edition. Hands, sealed picks and discards stay server-side."""
from collections import Counter
from itertools import product
import random
from typing import NamedTuple

MIN_PLAYERS, MAX_PLAYERS = 3, 7
RULES = """🏺 <b>7 Wonders · 3–7 players</b>
Choose Day or Night for your Wonder. Each Age, everyone secretly picks from seven cards. Build a new building, bury a card to pay for your next Wonder stage, or sell it for 3 coins. Picks resolve together. Pass left in I and III, right in II. Discard the last card.
Resources refresh each turn. Buy missing goods from neighbours for 2 coins each (1 with a discount), or build free via a matching chain. No duplicate buildings.
After each Age, compare shields with each neighbour: win 1/3/5 points or lose 1. Science scores each symbol count squared plus 7 per set. Add buildings, guilds, Wonder and 1 point per 3 coins. Most points wins, then most coins; otherwise share victory."""

RESOURCES = dict(w="wood", s="stone", c="clay", o="ore", g="glass", f="cloth", p="papyrus")


class Card(NamedTuple):
    name: str
    color: str
    copies: str  # one minimum seat count per copy; grey cards recur in Age II
    cost: str = ""
    production: tuple = ()  # one string of alternatives per production slot
    points: int = 0
    science: str = ""
    chain: tuple = ()


# Keys are cells of sevenwonders-cards.webp. Identify Palace and Pantheon
# by their printed costs and chain (the asset notes transpose their names).
CARDS = {
    0: Card("Stone Pit", "brown", "35", production=("s",)),
    1: Card("Clay Pool", "brown", "35", production=("c",)),
    2: Card("Ore Vein", "brown", "34", production=("o",)),
    3: Card("Tree Farm", "brown", "6", "1", ("wc",)),
    4: Card("Excavation", "brown", "4", "1", ("sc",)),
    5: Card("Clay Pit", "brown", "3", "1", ("oc",)),
    6: Card("Timber Yard", "brown", "3", "1", ("ws",)),
    7: Card("Forest Cave", "brown", "5", "1", ("wo",)),
    8: Card("Mine", "brown", "6", "1", ("so",)),
    9: Card("Loom", "grey", "36", production=("f",)),
    10: Card("Glassworks", "grey", "36", production=("g",)),
    11: Card("Press", "grey", "36", production=("p",)),
    12: Card("Barracks", "red", "35", "o"),
    13: Card("Stockade", "red", "37", "w"),
    14: Card("Guard Tower", "red", "34", "c"),
    15: Card("Apothecary", "green", "35", "f", science="compass"),
    16: Card("Scriptorium", "green", "34", "p", science="tablet"),
    17: Card("Workshop", "green", "37", "g", science="gear"),
    18: Card("East Trading Post", "yellow", "37"),
    19: Card("West Trading Post", "yellow", "37"),
    20: Card("Marketplace", "yellow", "36"),
    21: Card("Tavern", "yellow", "457"),
    22: Card("Theater", "blue", "36", points=3),
    23: Card("Well", "blue", "47", points=3),
    24: Card("Altar", "blue", "35", points=3),
    25: Card("Baths", "blue", "37", "s", points=3),
    26: Card("Sawmill", "brown", "34", "1", ("w", "w")),
    27: Card("Quarry", "brown", "34", "1", ("s", "s")),
    28: Card("Brickyard", "brown", "34", "1", ("c", "c")),
    29: Card("Foundry", "brown", "34", "1", ("o", "o")),
    30: Card("Stables", "red", "35", "woc", chain=(15,)),
    31: Card("Walls", "red", "37", "sss"),
    32: Card("Archery Range", "red", "36", "wwo", chain=(17,)),
    33: Card("Training Ground", "red", "467", "oow"),
    34: Card("Laboratory", "green", "35", "ccp", science="gear", chain=(17,)),
    35: Card("School", "green", "37", "wp", science="tablet"),
    36: Card("Dispensary", "green", "34", "oog", science="compass", chain=(15,)),
    37: Card("Library", "green", "36", "ssf", science="tablet", chain=(16,)),
    38: Card("Vineyard", "yellow", "36"),
    39: Card("Bazar", "yellow", "47"),
    40: Card("Forum", "yellow", "367", "cc", ("gpf",), chain=(18, 19)),
    41: Card("Caravansery", "yellow", "356", "ww", ("wsoc",), chain=(20,)),
    42: Card("Courthouse", "blue", "35", "ccf", points=4, chain=(16,)),
    43: Card("Statue", "blue", "37", "oow", points=4, chain=(23,)),
    44: Card("Temple", "blue", "36", "wcg", points=4),
    45: Card("Aqueduct", "blue", "37", "sss", points=5, chain=(25,)),
    46: Card("Circus", "red", "46", "ssso", chain=(33,)),
    47: Card("Arsenal", "red", "35", "wwof"),
    48: Card("Fortifications", "red", "37", "oooc", chain=(31,)),
    49: Card("Siege Workshop", "red", "35", "cccw", chain=(34,)),
    50: Card("Observatory", "green", "37", "oogf", science="gear", chain=(34,)),
    51: Card("Academy", "green", "37", "sssg", science="compass", chain=(35,)),
    52: Card("University", "green", "34", "wwgp", science="tablet", chain=(37,)),
    53: Card("Lodge", "green", "36", "ccpf", science="compass", chain=(36,)),
    54: Card("Study", "green", "35", "wpf", science="gear", chain=(35,)),
    55: Card("Arena", "yellow", "35", "sso", chain=(36,)),
    56: Card("Chamber of Commerce", "yellow", "46", "ccp"),
    57: Card("Haven", "yellow", "34", "wof", chain=(40,)),
    58: Card("Lighthouse", "yellow", "36", "sg", chain=(41,)),
    59: Card("Palace", "blue", "37", "wsocgpf", points=8),
    60: Card("Gardens", "blue", "34", "ccw", points=5, chain=(22,)),
    61: Card("Pantheon", "blue", "36", "ccogpf", points=7, chain=(24,)),
    62: Card("Town Hall", "blue", "36", "ssog", points=6),
    63: Card("Senate", "blue", "35", "wwso", points=6, chain=(37,)),
    64: Card("Workers Guild", "purple", "", "oowsc"),
    65: Card("Craftsmens Guild", "purple", "", "ssoo"),
    66: Card("Traders Guild", "purple", "", "gpf"),
    67: Card("Philosophers Guild", "purple", "", "cccpf"),
    68: Card("Spies Guild", "purple", "", "ccg"),
    69: Card("Decorators Guild", "purple", "", "oosf"),
    70: Card("Shipowners Guild", "purple", "", "wwwgp"),
    71: Card("Scientists Guild", "purple", "", "wwoop"),
    72: Card("Magistrates Guild", "purple", "", "wwwsf"),
    73: Card("Builders Guild", "purple", "", "sssccg"),
    74: Card("Lumber Yard", "brown", "34", production=("w",)),
    75: Card("Ludus", "yellow", "57", "so"),
    76: Card("Castrum", "red", "47", "ccwp"),
}


class Stage(NamedTuple):
    cost: str
    vp: int = 0
    coins: int = 0
    shields: int = 0
    effect: str = ""


WONDERS = ("Giza", "Babylon", "Olympia", "Rhodos", "Ephesos", "Alexandria", "Halikarnassos")
START = "swcopgf"
STAGES = (
    (Stage("ww", 3), Stage("ccf", 5), Stage("ssss", 7)),
    (Stage("cc", 3), Stage("oof", effect="science"), Stage("wwww", 7)),
    (Stage("ss", 3), Stage("ww", effect="first color"), Stage("ccc", 7)),
    (Stage("ww", 3), Stage("ccc", shields=2), Stage("oooo", 7)),
    (Stage("cc", 3), Stage("ww", coins=9), Stage("oog", 7)),
    (Stage("ss", 3), Stage("oo", effect="wsoc"), Stage("pf", 7)),
    (Stage("oo", 3), Stage("gp", effect="recover"), Stage("sss", 7)),
    (Stage("ww", 3), Stage("sss", 5), Stage("ccc", 5), Stage("ssssp", 7)),
    (Stage("ss", effect="last card"), Stage("cccg", effect="science")),
    (Stage("oo", 2, effect="first"), Stage("ccc", 3, effect="last"), Stage("gpf", 5)),
    (Stage("sss", 3, 3, 1), Stage("oooo", 4, 4, 1)),
    (Stage("ss", 2, 4), Stage("ww", 3, 4), Stage("oof", 5, 4)),
    (Stage("cc", effect="wsoc"), Stage("ooo", effect="gpf"), Stage("wwww", 7)),
    (Stage("cc", 2, effect="recover"), Stage("gp", 1, effect="recover"),
     Stage("www", effect="recover")),
)


def deck(age, count):
    ids = {1: [*range(26), 74], 2: [9, 10, 11, *range(26, 46)],
           3: [*range(46, 64), 75, 76]}[age]
    cards = []
    for cid in ids:
        copies = "35" if age == 2 and cid < 12 else CARDS[cid].copies
        cards.extend(cid for minimum in copies if int(minimum) <= count)
    if age == 3:
        cards.extend(random.sample(range(64, 74), count + 2))
    random.shuffle(cards)
    return cards


def new_player(user_id, name):
    return dict(user_id=user_id, name=name, coins=3, hand=[], city=[], tokens=[],
                wonder=None, stages=0, pick=None)


def new_game(chat_id, creator_id, creator_name):
    return dict(chat_id=chat_id, created_by=creator_id, phase="lobby", age=0, turn=0,
                players=[new_player(creator_id, creator_name)], discard=[], log=[], winners=[])


def start_game(g):
    if g["phase"] != "lobby":
        return "Already started."
    if not MIN_PLAYERS <= len(g["players"]) <= MAX_PLAYERS:
        return "7 Wonders needs 3–7 players."
    for p, wonder in zip(g["players"], random.sample(range(7), len(g["players"]))):
        p["wonder"] = wonder
    g["phase"] = "side"


def neighbours(g, seat):
    players = g["players"]
    return players[(seat + 1) % len(players)], players[seat - 1]


def built(p):
    return STAGES[p["wonder"]][:p["stages"]]


def colors(p):
    return Counter(CARDS[c].color for c in p["city"])


def production(p, trade=False):
    slots = [START[p["wonder"] % 7]]
    for cid in p["city"]:
        card = CARDS[cid]
        if not trade or card.color in ("brown", "grey"):
            slots.extend(card.production)
    if not trade:
        slots.extend(s.effect for s in built(p) if s.effect in ("wsoc", "gpf"))
    return slots


def payments(g, seat, cost):
    """Match each production slot at most once. Keep distinct neighbour splits."""
    p = g["players"][seat]
    if cost == "1":
        return [(0, 0, 1)] if p["coins"] else []
    if not cost:
        return [(0, 0, 0)]
    # DP over remaining cost and payments. Process own production first so
    # there is never a need to buy a good already supplied locally.
    states = {(cost, 0, 0)}
    for source, city in enumerate((p, *neighbours(g, seat))):
        for slot in production(city, trade=source != 0):
            for need, left, right in list(states):
                for resource in set(slot).intersection(need):
                    discount = (20 if resource in "gfp" else 20 - source) in p["city"]
                    price = 1 if discount else 2
                    l = left + (price if source == 1 else 0)
                    r = right + (price if source == 2 else 0)
                    if l + r <= p["coins"]:
                        states.add((need.replace(resource, "", 1), l, r))
        if not source:
            minimum = min(len(need) for need, _, _ in states)
            states = {s for s in states if len(s[0]) == minimum}
            if not minimum:
                return [(0, 0, 0)]
    return sorted(((l, r, 0) for need, l, r in states if not need),
                  key=lambda t: (t[0] + t[1], t))


def card_shields(cid):
    return 1 if cid < 26 else 2 if cid < 46 else 3


def shields(p):
    return sum(s.shields for s in built(p)) + sum(
        card_shields(c) for c in p["city"] if CARDS[c].color == "red")


def card_effect(cid):
    card = CARDS[cid]
    if card.color == "red":
        return f"{card_shields(cid)} shield(s)"
    if card.points:
        return f"{card.points} VP"
    if card.science:
        return "Science · " + card.science
    return " + ".join(" or ".join(RESOURCES[r] for r in slot) for slot in card.production)


def science_score(p):
    counts = Counter(CARDS[c].science for c in p["city"])
    wild = int(71 in p["city"]) + sum(s.effect == "science" for s in built(p))
    best = 0
    for choices in product(("tablet", "gear", "compass"), repeat=wild):
        values = [counts[s] + choices.count(s) for s in ("tablet", "gear", "compass")]
        best = max(best, sum(n*n for n in values) + 7*min(values))
    return best


def score(g, seat):
    p = g["players"][seat]
    city = p["city"]
    left, right = neighbours(g, seat)
    own = colors(p)
    near = colors(left) + colors(right)
    guilds = {64: near["brown"], 65: 2*near["grey"], 66: near["yellow"],
              67: near["green"], 68: near["red"], 72: near["blue"],
              69: 7 if p["stages"] == len(STAGES[p["wonder"]]) else 0,
              70: own["brown"] + own["grey"] + own["purple"],
              73: p["stages"] + left["stages"] + right["stages"]}
    commerce = {55: p["stages"], 56: 2*own["grey"], 57: own["brown"],
                58: own["yellow"], 75: own["red"]}
    return dict(wonder=sum(s.vp for s in built(p)), treasure=p["coins"]//3,
                military=sum(p["tokens"]), civic=sum(CARDS[c].points for c in city),
                commerce=sum(commerce.get(c, 0) for c in city), science=science_score(p),
                guilds=sum(guilds.get(c, 0) for c in city))


def income(g, seat, cid):
    p = g["players"][seat]
    own = colors(p)
    if cid in (38, 39):
        left, right = neighbours(g, seat)
        all_three = own + colors(left) + colors(right)
        return all_three["brown"] if cid == 38 else 2*all_three["grey"]
    return {21: 5, 55: 3*p["stages"], 56: 2*own["grey"], 57: own["brown"],
            58: own["yellow"], 75: 3*own["red"]}.get(cid, 0)


def waiting(g):
    if g["phase"] in ("recover", "extra"):
        return [g["chooser"]]
    if g["phase"] in ("side", "play"):
        return [i for i, p in enumerate(g["players"]) if p["pick"] is None]
    return []


def legal_moves(g, seat):
    if seat not in waiting(g):
        return []
    p = g["players"][seat]
    if g["phase"] == "side":
        return [dict(id=side, kind=side) for side in ("day", "night")]
    prefix = f'{g["age"]}.{g["turn"]}.'
    if g["phase"] == "recover":
        return [dict(id=prefix + f"recover.{c}", kind="recover", card=c)
                for c in sorted(set(g["discard"]) - set(p["city"]))]

    moves = []
    stages = STAGES[p["wonder"]]
    effects = {s.effect for s in built(p)}
    wonder_pay = (payments(g, seat, stages[p["stages"]].cost)
                  if p["stages"] < len(stages) else [])
    for cid in dict.fromkeys(p["hand"]):
        card = CARDS[cid]
        free = (any(c in p["city"] for c in card.chain)
                or ("first color" in effects and not colors(p)[card.color])
                or ("first" in effects and g["turn"] == 1)
                or ("last" in effects and g["turn"] == 6))
        build_pay = [] if cid in p["city"] else payments(g, seat, "" if free else card.cost)
        for kind, plans in (("build", build_pay), ("wonder", wonder_pay), ("sell", [(0, 0, 0)])):
            for l, r, bank in plans:
                moves.append(dict(id=prefix + f"{kind}.{cid}.{l}.{r}", kind=kind,
                                  card=cid, left=l, right=r, cost=l+r+bank))
    return moves


def _deal(g):
    g.update(phase="play", age=g["age"] + 1, turn=1)
    cards = deck(g["age"], len(g["players"]))
    for i, p in enumerate(g["players"]):
        p["hand"] = cards[7*i:7*i+7]


def _conflicts(g):
    for i, p in enumerate(g["players"]):
        for other in neighbours(g, i):
            diff = shields(p) - shields(other)
            if diff:
                p["tokens"].append(2*g["age"] - 1 if diff > 0 else -1)
    g["log"].append(f'Age {g["age"]} · military conflicts resolved')
    if g["age"] < 3:
        _deal(g)
    else:
        ranks = [(sum(score(g, i).values()), p["coins"]) for i, p in enumerate(g["players"])]
        g.update(phase="game_end", winners=[i for i, rank in enumerate(ranks) if rank == max(ranks)])


def _advance(g):
    players = g["players"]
    if g["turn"] < 6:
        hands = [p["hand"] for p in players]
        direction = -1 if g["age"] == 2 else 1
        for i, p in enumerate(players):
            p["hand"] = hands[(i-direction) % len(players)]
        g.update(phase="play", turn=g["turn"] + 1)
    else:
        for i, p in enumerate(players):
            if p["hand"] and p["wonder"] == 8 and p["stages"]:
                g.update(phase="extra", chooser=i, turn=7)
                return
        _conflicts(g)


def _resolve(g):
    players = g["players"]
    recovery = None
    buildings = []
    for i, p in enumerate(players):
        pick = p["pick"]
        if not pick:
            continue  # only Babylon acts on turn seven
        p["pick"] = None
        cid = pick["card"]
        p["hand"].remove(cid)
        p["coins"] -= pick["cost"]
        left, right = neighbours(g, i)
        left["coins"] += pick["left"]
        right["coins"] += pick["right"]
        if pick["kind"] == "build":
            p["city"].append(cid)
            buildings.append((i, cid))
            action = "built " + CARDS[cid].name
        elif pick["kind"] == "wonder":
            p["stages"] += 1
            stage = built(p)[-1]
            p["coins"] += stage.coins
            if stage.effect == "recover":
                recovery = i
            action = f'built stage {p["stages"]}'
        else:
            p["coins"] += 3
            g["discard"].append(cid)
            action = "sold a card"
        g["log"].append(f'{p["name"]} {action}')
        if g["turn"] == 6 and not (p["wonder"] == 8 and p["stages"]):
            g["discard"].append(p["hand"].pop())
    # Vineyard and Bazar count the buildings revealed this same turn.
    for i, cid in buildings:
        players[i]["coins"] += income(g, i, cid)
    if recovery is not None:
        g.update(phase="recover", chooser=recovery)
        if legal_moves(g, recovery):
            return
    _advance(g)


def play(g, seat, choice):
    move = next((m for m in legal_moves(g, seat) if m["id"] == choice), None)
    if not move:
        return "Not a legal choice. Refresh your hand."
    p = g["players"][seat]
    if g["phase"] == "recover":
        cid = move["card"]
        g["discard"].remove(cid)
        p["city"].append(cid)
        p["coins"] += income(g, seat, cid)
        g["log"].append(f'{p["name"]} recovered {CARDS[cid].name}')
        _advance(g)
    else:
        p["pick"] = move
        if g["phase"] != "extra" and waiting(g):
            return
        if g["phase"] == "side":
            for player in g["players"]:
                if player["pick"]["kind"] == "night":
                    player["wonder"] += 7
                player["pick"] = None
            _deal(g)
        else:
            _resolve(g)
    del g["log"][:-24]


def npc_seat(g):
    return next((i for i in waiting(g) if g["players"][i].get("npc")), None)


def autoplay_npcs(g, on_step=None):
    seat = npc_seat(g)
    if seat is not None and on_step:
        on_step(g)
    while seat is not None:
        moves = legal_moves(g, seat)
        def value(move):
            if move["kind"] == "sell":
                return 0
            if move["kind"] == "wonder":
                base = 4
            elif move["kind"] == "build":
                card = CARDS[move["card"]]
                base = max(3, card.points, 6 if card.production and g["age"] == 1 else 0)
            else:
                return random.random()
            return base + random.random()*2 - move["cost"]*.45

        choice = max(moves, key=value)
        play(g, seat, choice["id"])
        if on_step:
            on_step(g)
        seat = npc_seat(g)


def board_json(g, viewer_id=None):
    me = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    pending = waiting(g)
    players = []
    for i, p in enumerate(g["players"]):
        row = {k: p[k] for k in ("user_id", "name", "coins", "wonder", "stages")}
        row.update(npc=bool(p.get("npc")), hand_count=len(p["hand"]), ready=bool(p["pick"]),
                   city=p["city"][:], tokens=p["tokens"][:])
        if p["wonder"] is not None:
            row.update(shields=shields(p), production=production(p), scores=score(g, i),
                       wonder_name=WONDERS[p["wonder"] % 7])
        players.append(row)
    hand = g["players"][me]["hand"][:] if me is not None else []
    choices = legal_moves(g, me)
    if g["phase"] == "recover" and me in pending:
        hand = [m["card"] for m in choices]
    visible = set(hand).union(*(p["city"] for p in players))
    cards = {str(c): dict(name=CARDS[c].name, cost=CARDS[c].cost, color=CARDS[c].color,
                          effect=card_effect(c),
                          chain=[CARDS[k].name for k in CARDS[c].chain]) for c in visible}
    return dict(chat_id=g["chat_id"], created_by=g["created_by"], phase=g["phase"],
                turn=g["turn"], age=g["age"], players=players, me=me, is_player=me is not None,
                actor=me if me in pending else next(iter(pending), None),
                can_act=me in pending, waiting=pending, max_players=MAX_PLAYERS,
                my_hand=hand, choices=choices, cards=cards, winners=g["winners"][:],
                log=g["log"][-10:], resources=RESOURCES,
                stages=[[s._asdict() for s in stages] for stages in STAGES])
