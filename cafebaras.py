"""Café Baras (KTBG, 2024) engine — build a capybara café, serve customers.

2-4 players, ~30 min. Each card is two things: the top is a café card you
can Add (food or decor, with a cost, a score value and maybe an action);
the bottom is a customer you can Serve. Add cards to your café to satisfy
the three food desires on a customer's chalkboard; if you also have their
preferred decor the customer becomes a Regular (4 points). The first player
to 3 Regulars (4 in a 2-player game), or the second deck reshuffle, triggers
the end: everyone else gets one more turn.

Scoring: café-card score values + 4 per Regular + 6 per satisfied Special
Guest (5 are displayed) + 1 per two Coins.

DATA NOTE: the Tabletop Simulator mod (workshop 3182017757) ships only card
images, no text metadata. Card names, copy counts, costs, score values,
customer desires and Special Guest criteria in this module are transcribed
from the extracted card sheets with OCR and programmatic image inspection,
then completed best-effort where the artwork was ambiguous. The engine is the
source of truth; the original art is shipped for visuals. See
sources/cafebaras/tts-mod-3182017757/ for the decoder and extraction scripts.
"""

import random

MIN_PLAYERS = 2
MAX_PLAYERS = 4

FOOD_TYPES = ("coffee", "tea", "cold", "snack", "soup", "sweet")
FOOD_NAMES = {
    "coffee": "Coffee", "tea": "Tea", "cold": "Cold Drink",
    "snack": "Snack", "soup": "Soup", "sweet": "Sweet",
}
FOOD_ICONS = {
    "coffee": "☕", "tea": "🍵", "cold": "🥤",
    "snack": "🥪", "soup": "🍲", "sweet": "🧁",
}
DECOR_TYPES = ("rustic", "retro", "modern")
DECOR_NAMES = {"rustic": "Rustic", "retro": "Retro", "modern": "Modern"}
DECOR_ICONS = {"rustic": "🪵", "retro": "📻", "modern": "🛋️"}

CATEGORY_NAMES = {"game": "Game", "performer": "Performer",
                  "furniture": "Furniture"}

# key, start ids, name, kind, subtype, category, cost, score, ability,
# desires (3 food types), preferred decor, loved desire index.
CAFE_DEFS = {
    "tinto": dict(
        name="Tinto Coffee", kind="food", subtype="coffee", category=None,
        cost=1, score={"kind": "fixed", "value": 1},
        ability={"kind": "add_another"},
        desires=("coffee", "snack", "sweet"), decor="rustic", loved=0),
    "leche": dict(
        name="Café con Leche", kind="food", subtype="coffee", category=None,
        cost=2, score={"kind": "fixed", "value": 2},
        ability={"kind": "refill_draw2_discard2"},
        desires=("coffee", "cold", "sweet"), decor="modern", loved=1),
    "yerba": dict(
        name="Yerba Mate", kind="food", subtype="tea", category=None,
        cost=2, score={"kind": "fixed", "value": 2},
        ability={"kind": "gain", "value": 1},
        desires=("tea", "snack", "soup"), decor="rustic", loved=0),
    "black": dict(
        name="Black Tea", kind="food", subtype="tea", category=None,
        cost=2, score={"kind": "fixed", "value": 2},
        ability={"kind": "gain", "value": 1},
        desires=("tea", "sweet", "snack"), decor="modern", loved=0),
    "herbal": dict(
        name="Herbal Tea", kind="food", subtype="tea", category=None,
        cost=2, score={"kind": "fixed", "value": 2},
        ability={"kind": "gain", "value": 1},
        desires=("tea", "soup", "cold"), decor="rustic", loved=2),
    "fruit": dict(
        name="Fruit Tea", kind="food", subtype="tea", category=None,
        cost=3, score={"kind": "fixed", "value": 3},
        ability={"kind": "gain", "value": 2},
        desires=("tea", "cold", "sweet"), decor="retro", loved=0),
    "limonada": dict(
        name="Limonada", kind="food", subtype="cold", category=None,
        cost=3, score={"kind": "fixed", "value": 3},
        ability={"kind": "gain_per_display", "subtype": "cold", "value": 2},
        desires=("cold", "snack", "soup"), decor="retro", loved=0),
    "smoothie": dict(
        name="Smoothie", kind="food", subtype="cold", category=None,
        cost=3, score={"kind": "fixed", "value": 3},
        ability={"kind": "gain", "value": 2},
        desires=("cold", "sweet", "snack"), decor="modern", loved=0),
    "cake": dict(
        name="Cake", kind="food", subtype="sweet", category=None,
        cost=4, score={"kind": "fixed", "value": 4},
        ability={"kind": "reveal_serve"},
        desires=("sweet", "coffee", "tea"), decor="retro", loved=0),
    "cookie": dict(
        name="Cookie", kind="food", subtype="sweet", category=None,
        cost=3, score={"kind": "fixed", "value": 3},
        ability={"kind": "gain", "value": 1},
        desires=("sweet", "cold", "snack"), decor="rustic", loved=0),
    "empanada": dict(
        name="Empanada", kind="food", subtype="snack", category=None,
        cost=4, score={"kind": "fixed", "value": 4},
        ability={"kind": "gain_per_display", "subtype": "snack", "value": 4},
        desires=("snack", "soup", "coffee"), decor="rustic", loved=0),
    "sandwich": dict(
        name="Sandwich", kind="food", subtype="snack", category=None,
        cost=4, score={"kind": "fixed", "value": 4},
        ability={"kind": "gain", "value": 2},
        desires=("snack", "cold", "tea"), decor="modern", loved=0),
    "bean": dict(
        name="Bean Soup", kind="food", subtype="soup", category=None,
        cost=4, score={"kind": "pair", "name": "Armchair", "value": 4,
                       "bonus": 3},
        ability={"kind": "none"},
        desires=("soup", "snack", "coffee"), decor="rustic", loved=0),
    "quinoa": dict(
        name="Quinoa Soup", kind="food", subtype="soup", category=None,
        cost=4, score={"kind": "fixed", "value": 4},
        ability={"kind": "next_cost_1"},
        desires=("soup", "tea", "sweet"), decor="modern", loved=0),
    "arcade": dict(
        name="Arcade Cabinet", kind="decor", subtype="retro",
        category="game", cost=5, score={"kind": "fixed", "value": 5},
        ability={"kind": "gain", "value": 2},
        desires=("coffee", "sweet", "snack"), decor="retro", loved=1),
    "cribbage": dict(
        name="Board Game", kind="decor", subtype="rustic", category="game",
        cost=5, score={"kind": "fixed", "value": 5},
        ability={"kind": "gain", "value": 2},
        desires=("tea", "snack", "soup"), decor="rustic", loved=2),
    "live": dict(
        name="Live Music", kind="decor", subtype="retro",
        category="performer", cost=5, score={"kind": "fixed", "value": 5},
        ability={"kind": "gain", "value": 2},
        desires=("cold", "snack", "sweet"), decor="retro", loved=1),
    "dj": dict(
        name="DJ", kind="decor", subtype="modern", category="performer",
        cost=5, score={"kind": "fixed", "value": 5},
        ability={"kind": "gain", "value": 2},
        desires=("cold", "sweet", "coffee"), decor="modern", loved=0),
    "armchair": dict(
        name="Armchair", kind="decor", subtype="rustic",
        category="furniture", cost=3,
        score={"kind": "per_name", "name": "Armchair", "value": 2},
        ability={"kind": "none"},
        desires=("coffee", "tea", "sweet"), decor="rustic", loved=2),
    "table": dict(
        name="Table", kind="decor", subtype="modern",
        category="furniture", cost=3, score={"kind": "fixed", "value": 3},
        ability={"kind": "serve_decor_gain", "decor": "modern", "value": 1},
        desires=("snack", "soup", "cold"), decor="modern", loved=1),
    "lounge": dict(
        name="Lounge", kind="decor", subtype="modern",
        category="furniture", cost=4,
        score={"kind": "per_categories", "categories": ("performer", "game"),
               "value": 2},
        ability={"kind": "none"},
        desires=("coffee", "cold", "soup"), decor="retro", loved=2),
}

# Exact card ids on the extracted 7x6 sheets (deck 8 and deck 9).
CAFE_GROUPS = (
    ("tinto", list(range(800, 806))),
    ("leche", list(range(806, 812))),
    ("yerba", list(range(812, 815))),
    ("black", list(range(815, 818))),
    ("herbal", list(range(818, 821))),
    ("fruit", list(range(821, 824))),
    ("limonada", list(range(824, 829))),
    ("smoothie", list(range(829, 832))),
    ("cake", list(range(832, 836))),
    ("cookie", list(range(836, 840))),
    ("empanada", [840, 841, 900, 901]),
    ("sandwich", list(range(902, 906))),
    ("bean", list(range(906, 910))),
    ("quinoa", list(range(910, 914))),
    ("arcade", [914]),
    ("cribbage", [915, 916]),
    ("live", [917, 918]),
    ("dj", list(range(919, 923))),
    ("armchair", list(range(923, 929))),
    ("table", list(range(929, 935))),
    ("lounge", list(range(935, 941)),
    ),
)
# 941 is the single blank cell on deck 9 and is not part of the deck.
for _key, _ids in CAFE_GROUPS:
    for _cid in _ids:
        CAFE_DEFS[_key].setdefault("ids", []).append(_cid)

CARD_KEYS = {}
for _key, _ids in CAFE_GROUPS:
    for _cid in _ids:
        CARD_KEYS[_cid] = _key
DECK_IDS = tuple(sorted(CARD_KEYS))
assert len(DECK_IDS) == 83, len(DECK_IDS)

COUNTERS = {
    400: dict(name="The Sisters", subtype="coffee"),
    401: dict(name="The Regulars", subtype="coffee"),
    402: dict(name="Espress Yourself", subtype="tea"),
    403: dict(name="Capy Chinos", subtype="tea"),
}

GUESTS = {
    700: dict(name="The Napper", criteria={"kind": "count_name",
                                           "name": "Armchair", "n": 2},
              text="Two Armchairs."),
    701: dict(name="The Café Critic", criteria={"kind": "distinct_types",
                                                "n": 4},
              text="At least four different food types in your café."),
    702: dict(name="The Writer", criteria={"kind": "count_type",
                                           "subtype": "sweet", "n": 4},
              text="Four Sweet symbols. Symbols on your Counter card do not count."),
    703: dict(name="The Sophisticates", criteria={"kind": "distinct_decor",
                                                  "n": 3},
              text="All three decor types in your café."),
    704: dict(name="The Opening Act", criteria={
                  "kind": "distinct_category_names",
                  "category": "performer", "n": 2},
               text="Two different Performers."),
    705: dict(name="The Card Players", criteria={"kind": "count_category",
                                                 "category": "game", "n": 2},
              text="Two Game cards."),
    706: dict(name="The Abuela", criteria={"kind": "two_names",
                                           "names": ("Empanada", "Yerba Mate")},
              text="An Empanada and a Yerba Mate."),
    707: dict(name="The Big Eater", criteria={"kind": "count_type",
                                              "subtype": "snack", "n": 3},
              text="At least three Snacks."),
    708: dict(name="The Game Designer", criteria={"kind": "name_and_category",
                                                  "name": "Lounge",
                                                  "category": "game"},
              text="A Lounge and any Game."),
    709: dict(name="The Sweet Tooth", criteria={"kind": "more_type",
                                                "subtype": "sweet",
                                                "ties": True},
               text="No one else has more Sweet than you."),
    710: dict(name="The Slurper", criteria={"kind": "more_type",
                                            "subtype": "cold", "ties": True},
              text="No one else has more Cold Drink than you. You may be tied for most."),
    711: dict(name="The Loner", criteria={"kind": "name_and_count",
                                          "name": "Table", "n": 2,
                                          "other": "Tinto Coffee"},
              text="A Tinto Coffee and two Tables."),
}

# Equipment mini-expansion (deck 15, ids 1500-1507). Extracted for
# completeness; not dealt in the base game.
EQUIPMENT = {
    1500: "Specials Board", 1501: "Coffee Roaster", 1502: "Herb Garden",
    1503: "Fruit Cart", 1504: "Pastry Station", 1505: "Tea Cabinet",
    1506: "Recipe Book", 1507: "Brick Oven",
}

REGULAR_POINTS = 4
GUEST_POINTS = 6
HAND_SIZE = 4
DISPLAY_SIZE = 4
GUEST_DISPLAY = 5

RULES = """<b>☕ Café Baras</b> (2-4 players, ~30 min)
• Build a café for capybara customers. Each card is two things: the top is a café card you can <b>Add</b>; the bottom is a customer you can <b>Serve</b>. Use a card as one or the other.
• Setup: 7 Coins, a 4-card hand, a random Counter card (starts your café with one Coffee or Tea). A 4-card display and 5 Special Guests are face up.
• Your turn: choose a card from hand and either <b>Add</b> it (pay its cost; follow any action text) or <b>Serve</b> its customer. Then refill your hand to 4 from the display, and refill the display from the deck.
• Serving: for each of the customer's three food desires, gain 1 Coin if your café has a matching food symbol. A ❤ loved desire pays 1 per matching symbol instead. Decor does not earn Coins.
• Regulars: if you satisfy all three food desires AND have the customer's preferred decor, the customer becomes a Regular: tuck it under your Counter and score 4 at the end instead of discarding it.
• Game end: first to 3 Regulars (4 in a 2-player game) or the second deck reshuffle. Everyone else gets one more turn.
• Final score: café-card score values + 4 per Regular + 6 per satisfied Special Guest + 1 per two Coins. Highest score wins; ties share.
• Commands: /cafebaras, /cafebaras_join, /cafebaras_join_npc, /cafebaras_start, /cafebaras_add &lt;id&gt;, /cafebaras_serve &lt;id&gt;, /cafebaras_refill &lt;slots&gt;, /cafebaras_hand, /cafebaras_rules, /cafebaras_cancel, /cafebaras_rematch. The Mini App is the full board."""


def _rng(g):
    return g.get("_rng") or random


def _ev(events, text):
    events.append(text)


def card_def(card_id):
    return CAFE_DEFS[CARD_KEYS[int(card_id)]]


def card_name(card_id):
    cid = int(card_id)
    if cid in CARD_KEYS:
        return CAFE_DEFS[CARD_KEYS[cid]]["name"]
    if cid in COUNTERS:
        return COUNTERS[cid]["name"]
    if cid in GUESTS:
        return GUESTS[cid]["name"]
    if cid in EQUIPMENT:
        return EQUIPMENT[cid]
    return f"Card {cid}"


def card_cost(card_id):
    cid = int(card_id)
    return CAFE_DEFS[CARD_KEYS[cid]]["cost"] if cid in CARD_KEYS else 0


def sprite_of(card_id):
    cid = int(card_id)
    if 800 <= cid <= 841:
        return {"sheet": "deck8", "col": (cid - 800) % 7, "row": (cid - 800) // 7}
    if 900 <= cid <= 940:
        return {"sheet": "deck9", "col": (cid - 900) % 7, "row": (cid - 900) // 7}
    if 700 <= cid <= 711:
        return {"sheet": "deck7", "col": (cid - 700) % 4, "row": (cid - 700) // 4}
    if 400 <= cid <= 403:
        return {"sheet": "deck4", "col": (cid - 400) % 2, "row": (cid - 400) // 2}
    if 1500 <= cid <= 1507:
        return {"sheet": "deck15", "col": (cid - 1500) % 4, "row": (cid - 1500) // 4}
    return None


def card_public(card_id):
    cid = int(card_id)
    sprite = sprite_of(cid)
    if cid in CARD_KEYS:
        d = card_def(cid)
        return {
            "id": cid, "key": CARD_KEYS[cid], "name": d["name"],
            "kind": d["kind"], "subtype": d["subtype"],
            "category": d["category"], "cost": d["cost"],
            "desires": list(d["desires"]), "decor": d["decor"],
            "loved": d["loved"], "score": d["score"],
            "ability": d["ability"], "sprite": sprite,
        }
    if cid in COUNTERS:
        c = COUNTERS[cid]
        return {"id": cid, "name": c["name"], "kind": "counter",
                "subtype": c["subtype"], "sprite": sprite}
    if cid in GUESTS:
        gu = GUESTS[cid]
        return {"id": cid, "name": gu["name"], "kind": "guest",
                "text": gu["text"], "points": GUEST_POINTS, "sprite": sprite}
    return {"id": cid, "name": card_name(cid), "kind": "other", "sprite": sprite}


def new_player(user_id, name):
    return {
        "user_id": int(user_id), "name": name, "npc": False,
        "coins": 7, "hand": [], "cafe": [], "regulars": [],
        "counter": None, "turns": 0,
    }


def npc_player(user_id, name="🤖 NPC"):
    p = new_player(user_id, name)
    p["npc"] = True
    return p


def new_game(chat_id, creator_id, creator_name, rng=None):
    g = {
        "chat_id": int(chat_id), "created_by": int(creator_id),
        "players": [new_player(creator_id, creator_name)],
        "phase": "lobby", "current": 0,
        "deck": [], "display": [], "discard": [], "guests": [],
        "turn_stage": "action", "acted": False, "extra_adds": 0,
        "cost_override": None, "pending_reveal": None,
        "end_triggered": False, "end_turns_left": None,
        "shuffles": 0, "winner": None, "scores": None, "log": [],
        "board_message_id": None, "chat_type": "private",
    }
    if rng is not None:
        g["_rng"] = rng
    return g


def name_of(g, user_id):
    for p in g["players"]:
        if p["user_id"] == user_id:
            return p["name"]
    return "player"


def current_player(g):
    return g["players"][g["current"]]


def player_index(g, user_id):
    for i, p in enumerate(g["players"]):
        if p["user_id"] == int(user_id):
            return i
    return None


def _draw(g, n):
    out = []
    for _ in range(n):
        if not g["deck"]:
            if not g["discard"]:
                break
            g["deck"] = list(g["discard"])
            g["discard"] = []
            _rng(g).shuffle(g["deck"])
            g["shuffles"] += 1
        if g["deck"]:
            out.append(g["deck"].pop())
    return out


def start_game(g, events, rng=None):
    if rng is not None:
        g["_rng"] = rng
    n = len(g["players"])
    if n < MIN_PLAYERS or n > MAX_PLAYERS:
        return "Need 2-4 players to start."
    if len(g["players"]) < 2:
        return "Need at least 2 players to start."
    deck = list(DECK_IDS)
    _rng(g).shuffle(deck)
    counters = list(COUNTERS)
    _rng(g).shuffle(counters)
    guests = list(GUESTS)
    _rng(g).shuffle(guests)
    g["deck"] = deck
    g["display"] = _draw(g, DISPLAY_SIZE)
    g["discard"] = []
    g["guests"] = guests[:GUEST_DISPLAY]
    g["shuffles"] = 0
    g["phase"] = "play"
    g["current"] = 0
    g["turn_stage"] = "action"
    g["acted"] = False
    g["extra_adds"] = 0
    g["cost_override"] = None
    g["end_triggered"] = False
    g["end_turns_left"] = None
    g["winner"] = None
    g["scores"] = None
    g["log"] = []
    for i, p in enumerate(g["players"]):
        p["coins"] = 7
        p["hand"] = _draw(g, HAND_SIZE)
        p["cafe"] = []
        p["regulars"] = []
        p["counter"] = counters[i % len(counters)]
        p["turns"] = 0
    _ev(events, "☕ Café Baras started! Add a card to build your café or "
                "serve its customer, then refill.")
    return None


def cafe_counts(p, include_counter=True):
    food = {t: 0 for t in FOOD_TYPES}
    decor = {t: 0 for t in DECOR_TYPES}
    names = {}
    cats = {}
    counter = p.get("counter")
    if include_counter and counter in COUNTERS:
        food[COUNTERS[counter]["subtype"]] += 1
        names[COUNTERS[counter]["name"]] = names.get(
            COUNTERS[counter]["name"], 0) + 1
    for cid in p.get("cafe", []):
        d = card_def(cid)
        if d["kind"] == "food":
            food[d["subtype"]] += 1
        else:
            decor[d["subtype"]] += 1
        names[d["name"]] = names.get(d["name"], 0) + 1
        if d["category"]:
            cats[d["category"]] = cats.get(d["category"], 0) + 1
    return {"food": food, "decor": decor, "names": names, "cats": cats}


def _desire_demand(desires):
    demand = {}
    for t in desires:
        demand[t] = demand.get(t, 0) + 1
    return demand


def desire_report(p, card_id):
    """Per-desire (satisfied, coins) for a customer card."""
    d = card_def(card_id)
    have = cafe_counts(p)["food"]
    demand = _desire_demand(d["desires"])
    rows = []
    coins = 0
    satisfied = 0
    for i, t in enumerate(d["desires"]):
        available = have.get(t, 0)
        ok = available > 0
        if ok:
            satisfied += 1
        rows.append({"type": t, "ok": ok, "loved": i == d["loved"],
                     "available": available})
    for t, n in demand.items():
        available = have.get(t, 0)
        loved = d["loved"] is not None and d["desires"][d["loved"]] == t
        if loved:
            if available > 0:
                coins += available
                coins += n - 1
        else:
            coins += min(n, available)
    return {"rows": rows, "coins": coins, "satisfied": satisfied}


def can_become_regular(p, card_id):
    d = card_def(card_id)
    counts = cafe_counts(p)
    demand = _desire_demand(d["desires"])
    if any(counts["food"].get(t, 0) < n for t, n in demand.items()):
        return False
    return counts["decor"].get(d["decor"], 0) >= 1


def _score_card(g, p, card_id):
    d = card_def(card_id)
    s = d["score"]
    counts = cafe_counts(p)
    kind = s["kind"]
    if kind == "fixed":
        return s["value"]
    if kind == "per_name":
        return counts["names"].get(s["name"], 0) * s["value"]
    if kind == "per_type":
        return counts["food"].get(s["subtype"], 0) * s["value"]
    if kind == "per_categories":
        total = sum(counts["cats"].get(c, 0) for c in s["categories"])
        return total * s["value"]
    if kind == "pair":
        base = s["value"]
        if counts["names"].get(s["name"], 0) >= 1:
            base += s["bonus"]
        return base
    return 0


def score_text(card_id):
    d = card_def(card_id)
    s = d["score"]
    kind = s["kind"]
    if kind == "fixed":
        return f"{s['value']} points"
    if kind == "per_name":
        return f"{s['value']} per {s['name']} you have"
    if kind == "per_type":
        return f"{s['value']} per {FOOD_NAMES[s['subtype']]} you have"
    if kind == "per_categories":
        cats = " and ".join(CATEGORY_NAMES[c] for c in s["categories"])
        return f"{s['value']} per {cats} you have"
    if kind == "pair":
        return f"{s['value']} points (+{s['bonus']} with an {s['name']})"
    return ""


def guest_satisfied(g, p, guest_id):
    crit = GUESTS[guest_id]["criteria"]
    # The Writer explicitly ignores the Counter card's symbol.
    counts = cafe_counts(p, include_counter=guest_id != 702)
    kind = crit["kind"]
    if kind == "count_name":
        return counts["names"].get(crit["name"], 0) >= crit["n"]
    if kind == "count_type":
        return counts["food"].get(crit["subtype"], 0) >= crit["n"]
    if kind == "count_category":
        return counts["cats"].get(crit["category"], 0) >= crit["n"]
    if kind == "distinct_category_names":
        names = {card_def(cid)["name"] for cid in p["cafe"]
                 if card_def(cid)["category"] == crit["category"]}
        return len(names) >= crit["n"]
    if kind == "distinct_types":
        return sum(1 for v in counts["food"].values() if v) >= crit["n"]
    if kind == "distinct_decor":
        return sum(1 for v in counts["decor"].values() if v) >= crit["n"]
    if kind == "two_names":
        return all(counts["names"].get(n, 0) >= 1 for n in crit["names"])
    if kind == "name_and_category":
        return (counts["names"].get(crit["name"], 0) >= 1
                and counts["cats"].get(crit["category"], 0) >= 1)
    if kind == "name_and_count":
        return (counts["names"].get(crit["other"], 0) >= 1
                and counts["names"].get(crit["name"], 0) >= crit["n"])
    if kind == "more_type":
        mine = counts["food"].get(crit["subtype"], 0)
        others = [cafe_counts(o)["food"].get(crit["subtype"], 0)
                  for o in g["players"] if o is not p]
        if crit.get("ties"):
            return all(mine >= v for v in others)
        return all(mine > v for v in others)
    return False


def score_player(g, p):
    counts = cafe_counts(p)
    cafe = sum(_score_card(g, p, cid) for cid in p["cafe"])
    regulars = len(p["regulars"]) * REGULAR_POINTS
    guests = sum(GUEST_POINTS for gid in g["guests"]
                 if guest_satisfied(g, p, gid))
    coins = p["coins"] // 2
    return {"cafe": cafe, "regulars": regulars, "guests": guests,
            "coins": coins, "total": cafe + regulars + guests + coins,
            "regular_count": len(p["regulars"])}


def end_game(g, events):
    g["phase"] = "game_end"
    g["scores"] = {}
    for p in g["players"]:
        g["scores"][p["user_id"]] = score_player(g, p)
    best = max(s["total"] for s in g["scores"].values())
    g["winner"] = [p["user_id"] for p in g["players"]
                   if g["scores"][p["user_id"]]["total"] == best]
    names = ", ".join(name_of(g, uid) for uid in g["winner"])
    _ev(events, f"🏆 Game over! Winner: {names}.")


def _trigger_end(g):
    if not g["end_triggered"]:
        g["end_triggered"] = True
        g["end_turns_left"] = None


def _check_end_trigger(g, p):
    need = 4 if len(g["players"]) == 2 else 3
    if len(p["regulars"]) >= need:
        _trigger_end(g)
    if g["shuffles"] >= 2:
        _trigger_end(g)


def _finish_turn(g, events):
    n = len(g["players"])
    if g["end_triggered"]:
        if g["end_turns_left"] is None:
            g["end_turns_left"] = n - 1
        else:
            g["end_turns_left"] -= 1
        if g["end_turns_left"] <= 0:
            end_game(g, events)
            return
    g["current"] = (g["current"] + 1) % n
    g["turn_stage"] = "action"
    g["acted"] = False
    g["extra_adds"] = 0
    g["pending_reveal"] = None


def _needed(g, p):
    return max(0, HAND_SIZE - len(p["hand"]))


def _apply_add_ability(g, p, card_id, events):
    d = card_def(card_id)
    ab = d["ability"]
    kind = ab["kind"]
    if kind == "gain":
        p["coins"] += ab["value"]
        _ev(events, f"🪙 {p['name']} gains {ab['value']} Coin"
                    f"{'s' if ab['value'] != 1 else ''}.")
    elif kind == "gain_per_display":
        sub = ab["subtype"]
        hits = sum(1 for cid in g["display"]
                   if sub in card_def(cid)["desires"])
        gain = hits * ab["value"]
        p["coins"] += gain
        _ev(events, f"🪙 {p['name']} gains {gain} Coin"
                    f"{'s' if gain != 1 else ''} "
                    f"({hits} display customer(s) want {FOOD_NAMES[sub]}).")
    elif kind == "next_cost_1":
        g["cost_override"] = 1
        _ev(events, "➡️ Your next Add costs 1 Coin.")
    elif kind == "refill_draw2_discard2":
        _ev(events, "🃏 After your Refill, draw 2 and discard 2.")
    elif kind == "reveal_serve":
        revealed = _draw(g, 1)
        if revealed:
            cid = revealed[0]
            rep = desire_report(p, cid)
            p["coins"] += rep["coins"]
            _ev(events, f"🔎 Revealed {card_name(cid)}; served its customer "
                        f"for {rep['coins']} Coin(s), then discarded it.")
            g["discard"].append(cid)
    elif kind == "add_another":
        g["extra_adds"] += 1
        _ev(events, "➕ You may Add another card (paying its cost).")
    elif kind == "serve_decor_gain":
        pass
    else:
        pass


def add_card(g, pid, card_id, events):
    if g["phase"] != "play":
        return "The game is not in play."
    p = current_player(g)
    if p["user_id"] != int(pid):
        return "It is not your turn."
    if g["turn_stage"] not in ("action", "extra_add"):
        return "Choose your Refill cards first."
    if g["turn_stage"] == "action" and g["acted"]:
        return "You already took your action - refill now."
    card_id = int(card_id)
    if card_id not in p["hand"]:
        return "That card is not in your hand."
    cost = g["cost_override"] if g["cost_override"] is not None else card_cost(card_id)
    if p["coins"] < cost:
        return f"You need {cost} Coins to Add {card_name(card_id)}."
    p["coins"] -= cost
    p["hand"].remove(card_id)
    p["cafe"].append(card_id)
    if g["cost_override"] is not None:
        g["cost_override"] = None
    _ev(events, f"🏗️ {p['name']} added {card_name(card_id)} for {cost} Coin"
                f"{'s' if cost != 1 else ''}.")
    _apply_add_ability(g, p, card_id, events)
    g["acted"] = True
    if g["turn_stage"] == "extra_add":
        g["extra_adds"] = max(0, g["extra_adds"] - 1)
    if g["extra_adds"] > 0 and any(card_cost(c) <= p["coins"] for c in p["hand"]):
        g["turn_stage"] = "extra_add"
    else:
        g["turn_stage"] = "refill"
    return None


def serve_card(g, pid, card_id, events):
    if g["phase"] != "play":
        return "The game is not in play."
    p = current_player(g)
    if p["user_id"] != int(pid):
        return "It is not your turn."
    if g["turn_stage"] != "action" or g["acted"]:
        return "You already took your action - refill now."
    card_id = int(card_id)
    if card_id not in p["hand"]:
        return "That card is not in your hand."
    d = card_def(card_id)
    rep = desire_report(p, card_id)
    p["coins"] += rep["coins"]
    p["hand"].remove(card_id)
    regular = can_become_regular(p, card_id)
    if regular:
        p["regulars"].append(card_id)
        _ev(events, f"⭐ {p['name']} served {d['name']}: {rep['coins']} Coin(s) "
                    f"and it becomes a Regular!")
    else:
        g["discard"].append(card_id)
        _ev(events, f"🍽️ {p['name']} served {d['name']} for {rep['coins']} Coin(s).")
    for cid in p["cafe"]:
        cd = card_def(cid)
        ab = cd["ability"]
        if ab["kind"] == "serve_decor_gain" and d["decor"] == ab["decor"]:
            p["coins"] += ab["value"]
            _ev(events, f"🪑 {cd['name']} gives {ab['value']} Coin for serving "
                        f"a {DECOR_NAMES[ab['decor']]} fan.")
    _check_end_trigger(g, p)
    g["acted"] = True
    g["turn_stage"] = "refill"
    return None


def refill(g, pid, display_indices, events):
    if g["phase"] != "play":
        return "The game is not in play."
    p = current_player(g)
    if p["user_id"] != int(pid):
        return "It is not your turn."
    if g["turn_stage"] not in ("refill", "extra_add"):
        return "You still need to Add or Serve a card."
    if g["turn_stage"] == "extra_add":
        g["extra_adds"] = 0
        g["turn_stage"] = "refill"
    needed = _needed(g, p)
    try:
        picks = [int(x) for x in (display_indices or [])]
    except (TypeError, ValueError):
        return "Bad Refill selection."
    picks = list(dict.fromkeys(picks))
    for i in picks:
        if not 0 <= i < len(g["display"]):
            return "Pick cards from the display."
    if len(picks) > needed:
        return f"You may take at most {needed} card(s)."
    if len(picks) < needed and len(g["display"]) > len(picks):
        return f"Take {needed} card(s) from the display."
    taken = []
    for i in sorted(picks, reverse=True):
        taken.append(g["display"].pop(i))
    p["hand"].extend(taken)
    # Special "after refill" action from Café con Leche.
    if any(card_def(c)["ability"]["kind"] == "refill_draw2_discard2"
           for c in p["cafe"]):
        drawn = _draw(g, 2)
        p["hand"].extend(drawn)
        rng = _rng(g)
        while len(p["hand"]) > HAND_SIZE and p["hand"]:
            rng.shuffle(p["hand"])
            g["discard"].append(p["hand"].pop())
    while len(g["display"]) < DISPLAY_SIZE:
        drawn = _draw(g, 1)
        if not drawn:
            break
        g["display"].extend(drawn)
    if taken:
        _ev(events, f"🖐️ {p['name']} refilled with "
                    + ", ".join(card_name(c) for c in taken) + ".")
    _check_end_trigger(g, p)
    _finish_turn(g, events)
    return None


def legal_actions(g, user_id):
    if g["phase"] != "play":
        return {}
    p = current_player(g)
    if p["user_id"] != int(user_id):
        return {}
    out = {"stage": g["turn_stage"], "hand": list(p["hand"]),
           "needed": _needed(g, p), "coins": p["coins"],
           "cost_override": g["cost_override"]}
    if g["turn_stage"] in ("action", "extra_add"):
        out["add"] = {c: (g["cost_override"] if g["cost_override"] is not None
                          else card_cost(c)) for c in p["hand"]}
        out["serve"] = {c: desire_report(p, c)["coins"] for c in p["hand"]}
    return out


def board_lines(g):
    lines = []
    if g["phase"] == "lobby":
        lines.append(f"☕ Café Baras lobby - {len(g['players'])}/4 players")
        lines.append(", ".join(p["name"] for p in g["players"]))
        lines.append("🙋 /cafebaras_join to join, /cafebaras_start to start.")
        return lines
    disp = " | ".join(f"{card_name(c)} ({card_cost(c)}🪙)" for c in g["display"])
    lines.append("🃏 Display: " + (disp or "(empty)"))
    guest_names = ", ".join(GUESTS[gid]["name"] for gid in g["guests"])
    lines.append(f"⭐ Special Guests: {guest_names}")
    for i, p in enumerate(g["players"]):
        mark = " ▶" if g["phase"] == "play" and i == g["current"] else ""
        cafe = ", ".join(card_name(c) for c in p["cafe"]) or "—"
        lines.append(f"{p['name']}{mark}: 🪙{p['coins']} "
                     f"⭐{len(p['regulars'])} 🖐{len(p['hand'])}")
        lines.append(f"  Café: {cafe}")
    if g["phase"] == "play":
        p = current_player(g)
        if g["turn_stage"] == "refill":
            lines.append(f"➡️ {p['name']} must Refill: take "
                         f"{_needed(g, p)} card(s) from the display.")
        else:
            lines.append(f"➡️ {p['name']}'s turn: Add or Serve a card.")
        if g["end_triggered"]:
            left = g.get("end_turns_left")
            if left is None:
                left = len(g["players"]) - 1
            lines.append(f"⏳ Game end triggered - {left} more turn(s).")
    if g["phase"] == "game_end" and g["scores"]:
        lines.append("🏆 Final scores:")
        for p in g["players"]:
            s = g["scores"][p["user_id"]]
            star = " 👑" if p["user_id"] in (g["winner"] or []) else ""
            lines.append(f"  {p['name']}{star}: {s['total']} "
                         f"(café {s['cafe']} + regulars {s['regulars']} + "
                         f"guests {s['guests']} + coins {s['coins']})")
    return lines


def board_json(g, viewer_id=None):
    viewer_id = int(viewer_id) if viewer_id is not None else None
    players = []
    for p in g["players"]:
        is_viewer = p["user_id"] == viewer_id
        counts = cafe_counts(p)
        players.append({
            "user_id": p["user_id"], "name": p["name"], "npc": p["npc"],
            "coins": p["coins"], "hand_count": len(p["hand"]),
            "hand": list(p["hand"]) if is_viewer else None,
            "cafe": [card_public(c) for c in p["cafe"]],
            "counter": card_public(p["counter"]) if p["counter"] else None,
            "regulars": [card_public(c) for c in p["regulars"]],
            "counts": {"food": counts["food"], "decor": counts["decor"],
                       "names": counts["names"], "cats": counts["cats"]},
        })
    me = next((p for p in g["players"] if p["user_id"] == viewer_id), None)
    return {
        "phase": g["phase"], "current": g["current"],
        "current_user": current_player(g)["user_id"]
        if g["phase"] == "play" else None,
        "hand_cards": [card_public(c) for c in me["hand"]] if me else [],
        "turn_stage": g["turn_stage"], "end_triggered": g["end_triggered"],
        "end_turns_left": g.get("end_turns_left"), "shuffles": g["shuffles"],
        "deck_count": len(g["deck"]), "discard_count": len(g["discard"]),
        "display": [card_public(c) for c in g["display"]],
        "guests": [card_public(c) for c in g["guests"]],
        "players": players, "viewer": viewer_id,
        "legal": legal_actions(g, viewer_id) if viewer_id is not None else {},
        "winner": g["winner"], "scores": g["scores"],
    }


def npc_move(g, events, rng=None, on_step=None):
    rng = rng or _rng(g)
    p = current_player(g)
    pid = p["user_id"]
    if g["phase"] != "play" or not p["npc"]:
        return "not-npc-turn"
    if g["turn_stage"] in ("refill", "extra_add"):
        needed = _needed(g, p)
        picks = list(range(min(needed, len(g["display"]))))
        return refill(g, pid, picks, events)
    # Prefer an affordable Add that extends a food type the café lacks.
    counts = cafe_counts(p)
    options = [(c, card_cost(c)) for c in p["hand"] if card_cost(c) <= p["coins"]]
    if options:
        rng.shuffle(options)
        options.sort(key=lambda cc: (counts["food"].get(
            card_def(cc[0])["subtype"], 0) if card_def(cc[0])["kind"] == "food"
            else 9))
        card_id = options[0][0]
        err = add_card(g, pid, card_id, events)
        if err:
            return err
        if on_step:
            # Replay ticks: the Add lands as its own frame before the
            # bundled Refill below (Serve already returns before its
            # Refill, so the two paths tick alike).
            on_step(g)
        # Extra-add chain: stop after one extra to keep NPC turns bounded.
        return refill(g, pid, list(range(min(_needed(g, p), len(g["display"])))),
                       events)
    if p["hand"]:
        card_id = rng.choice(p["hand"])
        return serve_card(g, pid, card_id, events)
    return refill(g, pid, [], events)


def autoplay_npcs(g, events, rng=None, on_step=None):
    """Play NPC turns until a human must act or the game ends
    (FB-0302).

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC action (the NPC-to-move
    frame), then after each distinct action - Add (split from its
    bundled Refill inside npc_move), Serve, and Refill - across
    every consecutive NPC, so the caller can snapshot the board and
    the Mini App can tick through the turns instead of seeing them
    land as one jump cut. The last call sees the final state.
    on_step must not mutate the game."""
    guard = 0
    started = False
    while g.get("phase") == "play" and guard < 400:
        guard += 1
        cur = current_player(g)
        if not cur.get("npc"):
            break
        if on_step and not started:
            started = True
            on_step(g)  # opening frame: NPC to act, nothing done yet
        err = npc_move(g, events, rng=rng, on_step=on_step)
        if err:
            _ev(events, f"⛔ NPC error: {err}")
            break
        if on_step:
            on_step(g)
    return None
