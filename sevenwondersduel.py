"""7 Wonders Duel engine (FB-0336).

Pure, serialisable-dict engine for 7 Wonders Duel (Antoine Bauza
& Bruno Cathala, Repos Production, 2015) with the Pantheon and
Agora expansions as lobby toggles (BGA table 966665112 options
105/110).  Base rules follow the official rulebook saved at
assets/sevenwondersduel/rulebook.pdf (Repos/Asmodee CDN); card
list, chains, guilds, progress tokens, divinities, decrees and
conspiracies cross-checked against published rules guides.

Exactly 2 players, 7 coins each, Wonder draft (1-2-1 then 2-1-2),
three Ages of 20 cards (25/25/23 with Agora Senators) in the
official structures.  On your turn take one accessible card and
construct it, discard it for 2 + 1/yellow coins, or construct a
Wonder with it (only 7 Wonders per game).  Trading: a missing
resource costs 2 + opponent's brown/grey production of it.
Military supremacy (Conflict pawn to the capital), scientific
supremacy (6 different symbols) or civilian victory on points;
Agora adds political supremacy (all 6 Chambers).

Honest approximations (printed on cards/boards, not in any
rulebook text we could reach; BGA client needs a login, see
sources/sevenwondersduel/bga/README.md): some Wonder costs
(Circus Maximus, Hanging Gardens, Mausoleum, Statue of Zeus,
Temple of Artemis, Sanctuary, Divine Theater, Curia Julia,
Knossos), Pantheon space costs (pairs 1/5, 2/4, 3/3, 3/3, 4/2,
5/1), Grand Temple cost (one of each resource), Politician section split (7 Politicians + 6
Conspirators per the Agora rulebook), Decree pool
composition (16) and which Chambers start face up, Chamber VP
layout (1/3, 2/2, 3/1 by section), Conspiracy deck (16 cards:
13 named effects + 3 Senate-symbol cards), and Mythology/Offering token spots in the
bigger Agora structures.  Everything else follows the rules.
"""
import copy
import itertools
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 2
START_COINS = 7
RESOURCES = ("wood", "clay", "stone", "glass", "papyrus")
RES_EMOJI = {"wood": "🪵", "clay": "🧱", "stone": "🪨",
             "glass": "🔷", "papyrus": "📜"}
COLOR_EMOJI = {"brown": "🟤", "grey": "⚪", "blue": "🔵",
               "green": "🟢", "yellow": "🟡", "red": "🔴",
               "purple": "🟣", "temple": "🏛️", "white": "⬜",
               "black": "⬛"}
SCIENCE = ("wheel", "plumb", "quill", "mortar", "sundial",
           "armillary", "scales")
SCI_EMOJI = {"wheel": "☸️", "plumb": "📐", "quill": "🪶",
             "mortar": "🧪", "sundial": "☀️",
             "armillary": "🌐", "scales": "⚖️"}
MYTHOLOGIES = ("greek", "phoenician", "mesopotamian",
               "egyptian", "roman")
MYTH_EMOJI = {"greek": "🏺", "phoenician": "🐚",
              "mesopotamian": "🦁", "egyptian": "🐈",
              "roman": "🦅"}
# Conflict pawn zones per side (spaces from centre): 1-2 = 2 VP,
# 3-5 = 5 VP, 6-8 = 10 VP, 9 = capital.  Military tokens sit in
# the 5 VP zone (opponent loses 2) and the 10 VP zone (loses 5).
ZONE_VP = ((2, 2), (5, 5), (8, 10))
TOKEN_AT = {3: "inner", 6: "outer"}
CAPITAL = 9
# Pantheon space activation costs (player 0, player 1).
PANTHEON_COSTS = [(1, 5), (2, 4), (3, 3), (3, 3), (4, 2), (5, 1)]
CHAMBER_VP = [1, 3, 2, 2, 3, 1]   # by section L/M/R, two each
SECTIONS = ("left", "middle", "right")


def _c(name, color, age, cost=None, **kw):
    d = {"name": name, "color": color, "age": age,
         "cost": cost or {}}
    d.update(kw)
    return d


# Card data: cost dict resource->n plus "coin".  produce = fixed
# production, choice = produces one of the listed resources,
# chain_out = symbol given, chain_in = symbol that builds free,
# coins = (per, n) gain on construction: per in
# fixed/grey/brown/yellow/red/wonder.
CARDS = {}
def _add(cid, *a, **kw):
    CARDS[cid] = _c(*a, **kw)

# ---- Age I (23)
_add("lumber_yard", "Lumber Yard", "brown", 1, produce={"wood": 1})
_add("logging_camp", "Logging Camp", "brown", 1, {"coin": 1},
     produce={"wood": 1})
_add("clay_pool", "Clay Pool", "brown", 1, produce={"clay": 1})
_add("clay_pit", "Clay Pit", "brown", 1, {"coin": 1},
     produce={"clay": 1})
_add("quarry", "Quarry", "brown", 1, produce={"stone": 1})
_add("stone_pit", "Stone Pit", "brown", 1, {"coin": 1},
     produce={"stone": 1})
_add("glassworks", "Glassworks", "grey", 1, {"coin": 1},
     produce={"glass": 1})
_add("press", "Press", "grey", 1, {"coin": 1},
     produce={"papyrus": 1})
_add("guard_tower", "Guard Tower", "red", 1, shields=1)
_add("stable", "Stable", "red", 1, {"wood": 1}, shields=1,
     chain_out="horseshoe")
_add("garrison", "Garrison", "red", 1, {"clay": 1}, shields=1,
     chain_out="sword")
_add("palisade", "Palisade", "red", 1, {"coin": 2}, shields=1,
     chain_out="tower")
_add("workshop", "Workshop", "green", 1, {"papyrus": 1},
     science="plumb", vp=1)
_add("apothecary", "Apothecary", "green", 1, {"glass": 1},
     science="wheel", vp=1)
_add("scriptorium", "Scriptorium", "green", 1, {"coin": 2},
     science="quill", chain_out="book")
_add("pharmacist", "Pharmacist", "green", 1, {"coin": 2},
     science="mortar", chain_out="gear")
_add("theater", "Theater", "blue", 1, vp=3, chain_out="mask")
_add("altar", "Altar", "blue", 1, vp=3, chain_out="moon")
_add("baths", "Baths", "blue", 1, {"stone": 1}, vp=3,
     chain_out="drop")
_add("stone_reserve", "Stone Reserve", "yellow", 1, {"coin": 3},
     trade=["stone"])
_add("clay_reserve", "Clay Reserve", "yellow", 1, {"coin": 3},
     trade=["clay"])
_add("wood_reserve", "Wood Reserve", "yellow", 1, {"coin": 3},
     trade=["wood"])
_add("tavern", "Tavern", "yellow", 1, coins=("fixed", 4),
     chain_out="amphora")
# ---- Age II (23)
_add("sawmill", "Sawmill", "brown", 2, {"coin": 2},
     produce={"wood": 2})
_add("brickyard", "Brickyard", "brown", 2, {"coin": 2},
     produce={"clay": 2})
_add("shelf_quarry", "Shelf Quarry", "brown", 2, {"coin": 2},
     produce={"stone": 2})
_add("glass_blower", "Glass-Blower", "grey", 2,
     produce={"glass": 1})
_add("drying_room", "Drying Room", "grey", 2,
     produce={"papyrus": 1})
_add("walls", "Walls", "red", 2, {"stone": 2}, shields=2)
_add("horse_breeders", "Horse Breeders", "red", 2,
     {"clay": 1, "wood": 1}, shields=1, chain_in="horseshoe")
_add("barracks", "Barracks", "red", 2, {"coin": 3}, shields=1,
     chain_in="sword")
_add("archery_range", "Archery Range", "red", 2,
     {"stone": 1, "wood": 1, "papyrus": 1}, shields=2,
     chain_out="target")
_add("parade_ground", "Parade Ground", "red", 2,
     {"clay": 2, "glass": 1}, shields=2, chain_out="helmet")
_add("library", "Library", "green", 2,
     {"stone": 1, "wood": 1, "glass": 1}, science="quill", vp=2,
     chain_in="book")
_add("dispensary", "Dispensary", "green", 2,
     {"clay": 2, "stone": 1}, science="mortar", vp=2,
     chain_in="gear")
_add("school", "School", "green", 2, {"wood": 1, "papyrus": 2},
     science="wheel", vp=1, chain_out="lyre")
_add("laboratory", "Laboratory", "green", 2,
     {"wood": 1, "glass": 2}, science="plumb", vp=1,
     chain_out="lamp")
_add("tribunal", "Tribunal", "blue", 2,
     {"wood": 2, "glass": 1}, vp=5)
_add("statue", "Statue", "blue", 2, {"clay": 2}, vp=4,
     chain_in="mask", chain_out="column")
_add("temple", "Temple", "blue", 2, {"wood": 1, "papyrus": 1},
     vp=4, chain_in="moon", chain_out="sun")
_add("aqueduct", "Aqueduct", "blue", 2, {"stone": 3}, vp=5,
     chain_in="drop")
_add("rostrum", "Rostrum", "blue", 2, {"stone": 1, "wood": 1},
     vp=4, chain_out="building")
_add("forum", "Forum", "yellow", 2, {"coin": 3, "clay": 1},
     choice=["glass", "papyrus"])
_add("caravansery", "Caravansery", "yellow", 2,
     {"coin": 2, "glass": 1, "papyrus": 1},
     choice=["wood", "clay", "stone"])
_add("customs_house", "Customs House", "yellow", 2, {"coin": 4},
     trade=["glass", "papyrus"])
_add("brewery", "Brewery", "yellow", 2, coins=("fixed", 6),
     chain_out="barrel")
# ---- Age III (20)
_add("arsenal", "Arsenal", "red", 3, {"clay": 3, "wood": 2},
     shields=3)
_add("courthouse", "Courthouse", "red", 3, {"coin": 8},
     shields=3)
_add("fortifications", "Fortifications", "red", 3,
     {"stone": 2, "clay": 1, "papyrus": 1}, shields=2,
     chain_in="tower")
_add("siege_workshop", "Siege Workshop", "red", 3,
     {"wood": 3, "glass": 1}, shields=2, chain_in="target")
_add("circus", "Circus", "red", 3, {"clay": 2, "stone": 2},
     shields=2, chain_in="helmet")
_add("academy", "Academy", "green", 3,
     {"stone": 1, "wood": 1, "glass": 2}, science="sundial", vp=3)
_add("study", "Study", "green", 3,
     {"wood": 2, "glass": 1, "papyrus": 1}, science="sundial",
     vp=3)
_add("university", "University", "green", 3,
     {"clay": 1, "glass": 1, "papyrus": 1},
     science="armillary", vp=2, chain_in="lyre")
_add("observatory", "Observatory", "green", 3,
     {"stone": 1, "papyrus": 2}, science="armillary", vp=2,
     chain_in="lamp")
_add("palace", "Palace", "blue", 3,
     {"clay": 1, "stone": 1, "wood": 1, "glass": 2}, vp=7)
_add("town_hall", "Town Hall", "blue", 3,
     {"stone": 3, "wood": 2}, vp=7)
_add("obelisk", "Obelisk", "blue", 3, {"stone": 2, "glass": 1},
     vp=5)
_add("gardens", "Gardens", "blue", 3, {"clay": 2, "wood": 2},
     vp=6, chain_in="column")
_add("pantheon_card", "Pantheon", "blue", 3,
     {"clay": 1, "wood": 1, "papyrus": 2}, vp=6, chain_in="sun")
_add("senate_card", "Senate", "blue", 3,
     {"clay": 2, "stone": 1, "papyrus": 1}, vp=5,
     chain_in="building")
_add("chamber_of_commerce", "Chamber of Commerce", "yellow", 3,
     {"papyrus": 2}, coins=("grey", 3), vp=3)
_add("port", "Port", "yellow", 3,
     {"wood": 1, "glass": 1, "papyrus": 1}, coins=("brown", 2),
     vp=3)
_add("armory", "Armory", "yellow", 3, {"stone": 2, "glass": 1},
     coins=("red", 1), vp=3)
_add("lighthouse", "Lighthouse", "yellow", 3,
     {"clay": 2, "glass": 1}, coins=("yellow", 1), vp=3,
     chain_in="amphora")
_add("arena", "Arena", "yellow", 3,
     {"clay": 1, "stone": 1, "wood": 1}, coins=("wonder", 2),
     vp=3, chain_in="barrel")
# ---- Guilds (purple, 3 of 7 shuffled into Age III)
_add("merchants_guild", "Merchants Guild", "purple", 3,
     {"clay": 1, "wood": 1, "glass": 1, "papyrus": 1},
     guild="yellow")
_add("shipowners_guild", "Shipowners Guild", "purple", 3,
     {"clay": 1, "stone": 1, "glass": 1, "papyrus": 1},
     guild="brown_grey")
_add("builders_guild", "Builders Guild", "purple", 3,
     {"stone": 2, "clay": 1, "wood": 1, "glass": 1},
     guild="wonder")
_add("magistrates_guild", "Magistrates Guild", "purple", 3,
     {"wood": 2, "clay": 1, "papyrus": 1}, guild="blue")
_add("scientists_guild", "Scientists Guild", "purple", 3,
     {"clay": 2, "wood": 2}, guild="green")
_add("moneylenders_guild", "Moneylenders Guild", "purple", 3,
     {"stone": 2, "wood": 2}, guild="coins")
_add("tacticians_guild", "Tacticians Guild", "purple", 3,
     {"stone": 2, "clay": 1, "papyrus": 1}, guild="red")
GUILDS = [c for c, d in CARDS.items() if d["color"] == "purple"]
# ---- Grand Temples (Pantheon; replace Guilds)
for _m in MYTHOLOGIES:
    _add(f"grand_temple_{_m}", f"Grand Temple ({_m.title()})",
         "temple", 3, {r: 1 for r in RESOURCES}, temple=_m)
GRAND_TEMPLES = [f"grand_temple_{m}" for m in MYTHOLOGIES]
# ---- Senators (Agora rulebook: 7 Politicians, 6 Conspirators;
# section split 2/3/2 is an approximation)
for _s, _n in (("left", 2), ("middle", 3), ("right", 2)):
    for _k in range(_n):
        _add(f"politician_{_s}_{_k}", f"Politician ({_s})",
             "white", 0, senator="politician", section=_s)
for _k in range(6):
    _add(f"conspirator_{_k}", "Conspirator", "black", 0,
         senator="conspirator")
SENATORS = [c for c, d in CARDS.items() if d.get("senator")]

# Wonders: cost, vp, effect key.  Costs marked ~ in the module
# docstring are approximations.
WONDERS = {
    "appian_way": {"name": "The Appian Way", "vp": 3,
                   "cost": {"clay": 2, "stone": 2, "papyrus": 1},
                   "effect": "appian", "again": True},
    "circus_maximus": {"name": "Circus Maximus", "vp": 3,
                       "cost": {"clay": 2, "stone": 2},
                       "effect": "destroy_grey", "shields": 1},
    "colossus": {"name": "The Colossus", "vp": 3,
                 "cost": {"clay": 3, "glass": 1}, "shields": 2},
    "great_library": {"name": "The Great Library", "vp": 4,
                      "cost": {"wood": 3, "glass": 1,
                               "papyrus": 1},
                      "effect": "library"},
    "great_lighthouse": {"name": "The Great Lighthouse", "vp": 4,
                         "cost": {"wood": 1, "stone": 1,
                                  "papyrus": 2},
                         "choice": ["wood", "clay", "stone"]},
    "hanging_gardens": {"name": "The Hanging Gardens", "vp": 3,
                        "cost": {"wood": 2, "papyrus": 1,
                                 "glass": 1},
                        "effect": "coins6", "again": True},
    "mausoleum": {"name": "The Mausoleum", "vp": 2,
                  "cost": {"clay": 2, "glass": 1, "papyrus": 1},
                  "effect": "mausoleum"},
    "piraeus": {"name": "Piraeus", "vp": 2,
                "cost": {"wood": 2, "clay": 1, "stone": 1},
                "choice": ["glass", "papyrus"], "again": True},
    "pyramids": {"name": "The Pyramids", "vp": 9,
                 "cost": {"stone": 3, "papyrus": 1}},
    "sphinx": {"name": "The Sphinx", "vp": 6,
               "cost": {"glass": 2, "clay": 1, "stone": 1},
               "again": True},
    "statue_of_zeus": {"name": "The Statue of Zeus", "vp": 3,
                       "cost": {"clay": 1, "wood": 1,
                                "stone": 1, "papyrus": 2},
                       "effect": "destroy_brown", "shields": 1},
    "temple_of_artemis": {"name": "The Temple of Artemis",
                          "vp": 0,
                          "cost": {"wood": 1, "stone": 1,
                                   "glass": 1, "papyrus": 1},
                          "effect": "coins12", "again": True},
    # Pantheon wonders
    "sanctuary": {"name": "The Sanctuary", "vp": 0,
                  "cost": {"clay": 1, "stone": 1, "glass": 1},
                  "effect": "sanctuary", "again": True,
                  "expansion": "pantheon"},
    "divine_theater": {"name": "The Divine Theater", "vp": 2,
                       "cost": {"wood": 2, "glass": 1,
                                "papyrus": 1},
                       "effect": "theater",
                       "expansion": "pantheon"},
    # Agora wonders (chosen = effect during the draft)
    "curia_julia": {"name": "Curia Julia", "vp": 0,
                    "cost": {"clay": 2, "glass": 1,
                             "papyrus": 1},
                    "effect": "curia", "again": True,
                    "chosen": "conspire",
                    "expansion": "agora"},
    "knossos": {"name": "Knossos", "vp": 3,
                "cost": {"clay": 2, "wood": 1, "stone": 1},
                "effect": "knossos", "chosen": "place_cube",
                "expansion": "agora"},
}

PROGRESS = {
    "agriculture": "🌾 Agriculture — +6 coins now, 4 VP",
    "architecture": "🏗️ Architecture — Wonders cost 2 fewer resources",
    "economy": "💰 Economy — gain coins your opponent spends trading",
    "law": "⚖️ Law — a scientific symbol (scales)",
    "masonry": "🧱 Masonry — blue cards cost 2 fewer resources",
    "mathematics": "🔢 Mathematics — 3 VP per Progress token",
    "philosophy": "📜 Philosophy — 7 VP",
    "strategy": "🎯 Strategy — new red cards get +1 shield",
    "theology": "🛕 Theology — your Wonders all play again",
    "urbanism": "🏙️ Urbanism — +6 coins now, +4 per chain build",
    "mysticism": "🔮 Mysticism — 2 VP per Mythology/Offering token",
    "poliorcetics": "🏹 Poliorcetics — opponent loses 1 coin per space you advance",
    "engineering": "⚙️ Engineering — chain cards cost 1 coin",
    "corruption": "🤑 Corruption — Senators are free",
    "organized_crime": "🕵️ Organized Crime — keep both Conspiracies",
}
PROGRESS_BASE = ["agriculture", "architecture", "economy", "law",
                 "masonry", "mathematics", "philosophy",
                 "strategy", "theology", "urbanism"]
PROGRESS_PANTHEON = ["mysticism", "poliorcetics", "engineering"]
PROGRESS_AGORA = ["corruption", "organized_crime"]

DIVINITIES = {
    "aphrodite": ("greek", "Aphrodite — 9 VP"),
    "hades": ("greek", "Hades — construct a discarded card free"),
    "zeus": ("greek", "Zeus — discard any structure card (+token)"),
    "astarte": ("phoenician", "Astarte — 7 coins on the card (VP if unspent)"),
    "baal": ("phoenician", "Baal — steal a brown/grey card"),
    "tanit": ("phoenician", "Tanit — take 12 coins"),
    "enki": ("mesopotamian", "Enki — take 1 of 2 Progress tokens"),
    "ishtar": ("mesopotamian", "Ishtar — scientific symbol (scales)"),
    "nisaba": ("mesopotamian", "Nisaba — copy an opponent green symbol"),
    "anubis": ("egyptian", "Anubis — unbuild a Wonder"),
    "isis": ("egyptian", "Isis — build a Wonder free from the discard"),
    "ra": ("egyptian", "Ra — steal an unbuilt Wonder"),
    "mars": ("roman", "Mars — 2 shields"),
    "minerva": ("roman", "Minerva — block a military-track space"),
    "neptune": ("roman", "Neptune — discard a Military token, apply another"),
}

# Decrees (Agora): kind -> label.  Pool of 16.
DECREES = {
    "ignore_yellow": "Ignore 1 cost symbol on yellow cards",
    "ignore_red": "Ignore 1 cost symbol on red cards",
    "ignore_green": "Ignore 1 cost symbol on green cards",
    "ignore_wonder": "Wonders cost 1 fewer resource",
    "coin_blue": "Gain Age coins when a blue card is built",
    "coin_green": "Gain Age coins when a green card is built",
    "coin_yellow": "Gain Age coins when a yellow card is built",
    "coin_red": "Gain Age coins when a red card is built",
    "coin_wonder": "Gain Age coins when a Wonder is built",
    "trade_discount_brown":
        "Bought brown resources cost 1 less",
    "trade_discount_grey":
        "Bought grey resources cost 1 less",
    "blue_plus2": "Count +2 blue cards for Senate actions",
    "swords": "⚔️ +1 shield while you control this Chamber",
    "discard_plus2": "Discarding for coins gains +2",
    "chain_steal": "Use opponent's chain symbols as your own",
    "conspirator_again": "Recruiting a Conspirator plays again",
}
CONSPIRACIES = {
    "obscurantism": "Obscurantism — bury a Progress token",
    "broken_blue": "Discard an opponent blue card",
    "broken_yellow": "Discard an opponent yellow card",
    "turn_of_events": "Discard 1-2 accessible structure cards",
    "sabotage": "Sabotage — return an opponent Wonder to the box",
    "free_structure": "Construct an accessible Building free",
    "treason": "Treason — play a removed card free",
    "espionage": "Espionage — take a removed Progress token",
    "extortion": "Extortion — take an opponent unbuilt Wonder",
    "half_coins": "Take half your opponent's coins (rounded up)",
    "steal_resource_card": "Take an opponent brown/grey card",
    "coercion": "Coercion — swap a blue/green card",
    "decree_move": "Move a Decree to another Chamber",
    # Senate-symbol Conspiracies (16 cards in the box; the
    # exact mix of combined symbols is approximated).
    "senate_place": "Place a cube in any Chamber",
    "senate_remove": "Remove an opponent cube from the Senate",
    "senate_coins": "Gain 1 coin per cube you have in the Senate",
}

# Age structures: row widths top->bottom; odd rows (1-based)
# face up.  A card is covered by overlapping cards in the row
# below (x positions in half-units, centred).
STRUCTURES = {
    (1, False): [2, 3, 4, 5, 6],
    (2, False): [6, 5, 4, 3, 2],
    (3, False): [2, 3, 4, 2, 4, 3, 2],
    (1, True): [3, 4, 5, 6, 7],
    (2, True): [7, 6, 5, 4, 3],
    (3, True): [2, 3, 4, 5, 4, 3, 2],
}


# ---------------------------------------------------------------- helpers
def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


def card_label(cid):
    d = CARDS.get(cid)
    if not d:
        return str(cid)
    return f"{COLOR_EMOJI.get(d['color'], '')} {d['name']}"


def cost_label(cost):
    bits = []
    for r in RESOURCES:
        bits += [RES_EMOJI[r]] * cost.get(r, 0)
    if cost.get("coin"):
        bits.append(f"{cost['coin']}🪙")
    return " ".join(bits) or "free"


def effect_label(cid):
    d = CARDS[cid]
    bits = []
    for r, n in (d.get("produce") or {}).items():
        bits.append(RES_EMOJI[r] * n)
    if d.get("choice"):
        bits.append("/".join(RES_EMOJI[r] for r in d["choice"]))
    if d.get("shields"):
        bits.append("⚔️" * d["shields"])
    if d.get("science"):
        bits.append(SCI_EMOJI[d["science"]])
    if d.get("vp"):
        bits.append(f"{d['vp']}⭐")
    if d.get("trade"):
        bits.append("buy " + "/".join(RES_EMOJI[r]
                                      for r in d["trade"]) + " for 1🪙")
    if d.get("coins"):
        per, n = d["coins"]
        bits.append(f"+{n}🪙" if per == "fixed"
                    else f"+{n}🪙/{per}")
    if d.get("guild"):
        bits.append(f"guild: {d['guild']}")
    if d.get("temple"):
        bits.append(f"{MYTH_EMOJI[d['temple']]} temple 5/12/21⭐")
    if d.get("senator"):
        bits.append("senator")
    if d.get("chain_out"):
        bits.append(f"⛓️{d['chain_out']}")
    if d.get("chain_in"):
        bits.append(f"free with ⛓️{d['chain_in']}")
    return " ".join(bits)


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "coins": START_COINS,
            "astarte_coins": 0, "city": [], "wonders": [],
            "progress": [], "mythology_tokens": [],
            "offerings": [], "divinities": [],
            "conspiracies": [], "science_extra": [],
            "pairs_claimed": [], "cubes": 12}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "lobby",
            "options": {"pantheon": False, "agora": False},
            "players": [new_player(creator_id, creator_name)],
            "age": 0, "structure": [], "conflict": 0,
            "military_tokens": {"0": {"inner": True, "outer": True},
                                "1": {"inner": True, "outer": True}},
            "progress_board": [], "progress_box": [],
            "discard": [], "removed": {}, "decks": {},
            "draft_pool": [], "draft_order": [],
            "pantheon_spaces": [None] * 6,
            "divinity_decks": {}, "enki_tokens": [],
            "senate": [], "conspiracy_deck": [],
            "minerva": None, "current": 0, "first_player": 0,
            "queue": [], "flow": None, "play_again": False,
            "triggered_this_turn": False,
            "winners": [], "winner": None, "win_reason": "",
            "events": []}


def toggle_option(g, key, user_id=None):
    """Lobby toggle for the Pantheon / Agora expansions."""
    if g["phase"] != "lobby":
        return "Game already started."
    if key not in ("pantheon", "agora"):
        return "Unknown expansion."
    if user_id is not None and user_id != g["created_by"]:
        return "Only the creator can toggle expansions."
    g["options"][key] = not g["options"][key]
    _event(g, f"{'🏛️ Pantheon' if key == 'pantheon' else '🏛️ Agora'}"
              f" expansion {'ON' if g['options'][key] else 'OFF'}")
    return None


def _city_cards(p, color=None):
    return [c for c in p["city"]
            if color is None or CARDS[c]["color"] == color]


def _built_wonders(p):
    return [w for w in p["wonders"] if w["built"]]


def production(g, idx):
    """(fixed dict, choice list) for a player's city."""
    p = g["players"][idx]
    fixed = {r: 0 for r in RESOURCES}
    choices = []
    for cid in p["city"]:
        d = CARDS[cid]
        for r, n in (d.get("produce") or {}).items():
            fixed[r] += n
        if d.get("choice"):
            choices.append(list(d["choice"]))
    for w in _built_wonders(p):
        ch = WONDERS[w["id"]].get("choice")
        if ch:
            choices.append(list(ch))
    return fixed, choices


def _brown_grey_production(p):
    fixed = {r: 0 for r in RESOURCES}
    for cid in p["city"]:
        d = CARDS[cid]
        if d["color"] in ("brown", "grey"):
            for r, n in (d.get("produce") or {}).items():
                fixed[r] += n
    return fixed


def science_symbols(g, idx):
    p = g["players"][idx]
    syms = [CARDS[c]["science"] for c in p["city"]
            if CARDS[c].get("science")]
    if "law" in p["progress"]:
        syms.append("scales")
    syms += list(p["science_extra"])
    return syms


def decree_controller(g, kind):
    """Player index controlling a Decree kind, or None."""
    if not g["options"].get("agora"):
        return None
    for ch in g["senate"]:
        if kind in ch["decrees"]:
            return chamber_controller(ch)
    return None


def chamber_controller(ch):
    a, b = ch["cubes"]
    if a > b:
        return 0
    if b > a:
        return 1
    return None


def _has_decree(g, idx, kind):
    return decree_controller(g, kind) == idx


def build_cost(g, idx, cid=None, wonder_id=None):
    """(total_coins, trade_coins, via_chain) or None if the
    player cannot afford it.  Chain/temple-token builds are
    (0, 0, True); Engineering gives a 1-coin alternative."""
    p = g["players"][idx]
    opp = g["players"][1 - idx]
    if wonder_id:
        cost = dict(WONDERS[wonder_id]["cost"])
        color = "wonder"
    else:
        d = CARDS[cid]
        cost = dict(d["cost"])
        color = d["color"]
        if d.get("senator"):
            n = sum(1 for c in p["city"] if CARDS[c].get("senator"))
            total = 0 if "corruption" in p["progress"] else n
            if total > p["coins"] + p["astarte_coins"]:
                return None
            return (total, 0, False)
        if d.get("temple") and d["temple"] in p["mythology_tokens"]:
            return (0, 0, True)
        if d.get("chain_in"):
            mine = {CARDS[c]["chain_out"] for c in p["city"]
                    if CARDS[c].get("chain_out")}
            if _has_decree(g, idx, "chain_steal"):
                mine |= {CARDS[c]["chain_out"] for c in opp["city"]
                         if CARDS[c].get("chain_out")}
            if d["chain_in"] in mine:
                return (0, 0, True)
    # Discounts that remove cost symbols.
    removals = 0          # resource symbols only
    ignore_any = 0        # resource or coin symbol
    if wonder_id and "architecture" in p["progress"]:
        removals += 2
    if color == "blue" and "masonry" in p["progress"]:
        removals += 2
    if wonder_id and _has_decree(g, idx, "ignore_wonder"):
        removals += 1
    if color in ("yellow", "red", "green", "blue") and \
            _has_decree(g, idx, f"ignore_{color}"):
        ignore_any += 1
    fixed, choices = production(g, idx)
    opp_bg = _brown_grey_production(opp)
    trade_res = set()
    for c in p["city"]:
        trade_res |= set(CARDS[c].get("trade") or [])
    prices = {}
    for r in RESOURCES:
        if r in trade_res:
            prices[r] = 1
        else:
            prices[r] = 2 + opp_bg[r]
            kind = ("trade_discount_brown"
                    if r in ("wood", "clay", "stone")
                    else "trade_discount_grey")
            if _has_decree(g, idx, kind):
                prices[r] = max(1, prices[r] - 1)
    need = []
    for r in RESOURCES:
        need += [r] * cost.get(r, 0)
    coin_cost = cost.get("coin", 0)
    best = [None]

    def rec(i, need_left, fixed_left, coin_left, trade_paid,
            rem_left, ign_left):
        # Choose assignment of choice-productions / removals.
        if best[0] is not None and \
                coin_left + trade_paid >= best[0][0]:
            return
        if i == len(choices):
            # Remaining need: fixed production, removals, buying.
            left = list(need_left)
            fl = dict(fixed_left)
            for r in list(left):
                if fl.get(r, 0) > 0:
                    fl[r] -= 1
                    left.remove(r)
            # Removals drop the priciest remaining resources.
            left.sort(key=lambda r: -prices[r])
            drop = min(rem_left + ign_left, len(left))
            bought = left[drop:]
            trade = trade_paid + sum(prices[r] for r in bought)
            coin = coin_left
            if ign_left > max(0, drop - rem_left) and coin > 0:
                coin -= 1     # ignore a coin symbol instead
            total = coin + trade
            if best[0] is None or total < best[0][0]:
                best[0] = (total, trade)
            return
        # Option 1: don't use this choice production.
        rec(i + 1, need_left, fixed_left, coin_left, trade_paid,
            rem_left, ign_left)
        # Option 2: use it for a needed resource.
        for r in choices[i]:
            if r in need_left:
                nl = list(need_left)
                nl.remove(r)
                rec(i + 1, nl, fixed_left, coin_left, trade_paid,
                    rem_left, ign_left)

    rec(0, need, fixed, coin_cost, 0, removals, ignore_any)
    total, trade = best[0]
    if cid and CARDS[cid].get("chain_in") and \
            "engineering" in p["progress"] and total > 1:
        total, trade = 1, 0
    if total > p["coins"] + p["astarte_coins"]:
        return None
    return (total, trade, False)


def _pay(g, idx, total, trade):
    p = g["players"][idx]
    from_treasury = min(p["coins"], total)
    p["coins"] -= from_treasury
    p["astarte_coins"] -= (total - from_treasury)
    opp = g["players"][1 - idx]
    if trade and "economy" in opp["progress"]:
        opp["coins"] += trade
        _event(g, f"💰 {opp['name']} gains {trade}🪙 (Economy)")


# ---------------------------------------------------------------- setup
def start_game(g, rng=None):
    if len(g["players"]) != 2:
        return "7 Wonders Duel needs exactly 2 players."
    rng = rng or random
    pantheon, agora = g["options"]["pantheon"], g["options"]["agora"]
    for p in g["players"]:
        p.update({"coins": START_COINS, "astarte_coins": 0,
                  "city": [], "wonders": [], "progress": [],
                  "mythology_tokens": [], "offerings": [],
                  "divinities": [], "conspiracies": [],
                  "science_extra": [], "pairs_claimed": [],
                  "cubes": 12})
    g["conflict"] = 0
    g["military_tokens"] = {"0": {"inner": True, "outer": True},
                            "1": {"inner": True, "outer": True}}
    g["discard"] = []
    g["queue"] = []
    g["flow"] = None
    g["minerva"] = None
    g["winners"] = []
    g["winner"] = None
    g["win_reason"] = ""
    # Progress tokens: 5 face up, rest in the box.
    pool = list(PROGRESS_BASE)
    if pantheon:
        pool += PROGRESS_PANTHEON
    if agora:
        pool += PROGRESS_AGORA
    rng.shuffle(pool)
    g["progress_board"] = pool[:5]
    g["progress_box"] = pool[5:]
    # Age decks: remove 3 unseen each; Age III + 3 Guilds (or
    # Grand Temples with Pantheon); Agora adds Senators.
    senators = list(SENATORS)
    rng.shuffle(senators)
    g["decks"] = {}
    g["removed"] = {}
    for age in (1, 2, 3):
        deck = [c for c, d in CARDS.items()
                if d["age"] == age and d["color"] not in
                ("purple", "temple")]
        rng.shuffle(deck)
        g["removed"][str(age)] = deck[:3]
        deck = deck[3:]
        if age == 3:
            extra = list(GRAND_TEMPLES if pantheon else GUILDS)
            rng.shuffle(extra)
            deck += extra[:3]
        if agora:
            n = 5 if age in (1, 2) else 3
            deck += senators[:n]
            senators = senators[n:]
        rng.shuffle(deck)
        g["decks"][str(age)] = deck
    # Pantheon decks.
    g["divinity_decks"] = {}
    g["pantheon_spaces"] = [None] * 6
    g["enki_tokens"] = []
    if pantheon:
        for myth in MYTHOLOGIES:
            deck = [d for d, (m, _l) in DIVINITIES.items()
                    if m == myth]
            rng.shuffle(deck)
            g["divinity_decks"][myth] = deck
    # Agora Senate + Conspiracies.
    g["senate"] = []
    g["conspiracy_deck"] = []
    if agora:
        decrees = list(DECREES)
        rng.shuffle(decrees)
        for i in range(6):
            g["senate"].append(
                {"decrees": [decrees[i]],
                 "face_up": i % 2 == 0, "cubes": [0, 0],
                 "vp": CHAMBER_VP[i], "section": SECTIONS[i // 2]})
        g["conspiracy_deck"] = list(CONSPIRACIES)
        rng.shuffle(g["conspiracy_deck"])
    # Wonder draft.
    wonders = [w for w, d in WONDERS.items()
               if not d.get("expansion")
               or g["options"].get(d["expansion"])]
    rng.shuffle(wonders)
    g["draft_pool"] = wonders[:4]
    g["draft_rest"] = wonders[4:]
    g["first_player"] = rng.randrange(2)
    f = g["first_player"]
    g["draft_order"] = [f, 1 - f, 1 - f, f,
                        1 - f, f, f, 1 - f]
    g["current"] = f
    g["phase"] = "play"
    g["step"] = "draft"
    g["age"] = 0
    exp = [n for n, on in (("Pantheon", pantheon),
                           ("Agora", agora)) if on]
    _event(g, "🏛️ 7 Wonders Duel started"
              + (f" with {' + '.join(exp)}" if exp else "")
              + f" — {g['players'][f]['name']} drafts a Wonder first!")
    return None


def _setup_age(g, age, rng):
    g["age"] = age
    deck = list(g["decks"][str(age)])
    rng.shuffle(deck)
    widths = STRUCTURES[(age, g["options"]["agora"])]
    rows = []
    pos = 0
    for r, w in enumerate(widths):
        row = []
        for i in range(w):
            row.append({"card": deck[pos], "face_up": r % 2 == 0,
                        "taken": False, "token": None})
            pos += 1
        rows.append(row)
    g["structure"] = rows
    if g["options"]["pantheon"] and age == 1:
        # Mythology tokens on face-down cards: row 2 first/last,
        # row 4 first/middle/last (official spots; Agora approx).
        myths = list(MYTHOLOGIES)
        rng.shuffle(myths)
        spots = [(1, 0), (1, widths[1] - 1),
                 (3, 0), (3, widths[3] // 2), (3, widths[3] - 1)]
        for (r, i), myth in zip(spots, myths):
            rows[r][i]["token"] = {"kind": "mythology",
                                   "myth": myth}
    if g["options"]["pantheon"] and age == 2:
        # Reveal Divinities, Gate fills the empty space, Enki
        # draws Progress tokens, Offering tokens on row 2.
        for space in g["pantheon_spaces"]:
            if space:
                space["face_up"] = True
                if space["card"] == "enki":
                    rng.shuffle(g["progress_box"])
                    g["enki_tokens"] = g["progress_box"][:2]
                    g["progress_box"] = g["progress_box"][2:]
        for i, space in enumerate(g["pantheon_spaces"]):
            if space is None:
                g["pantheon_spaces"][i] = {"card": "gate",
                                           "face_up": True}
                break
        values = [2, 3, 4]
        rng.shuffle(values)
        w = widths[1]
        for i, v in zip((0, w // 2, w - 1), values):
            rows[1][i]["token"] = {"kind": "offering", "value": v}
    g["step"] = "turn"
    g["triggered_this_turn"] = False
    _event(g, f"📜 Age {['I', 'II', 'III'][age - 1]} begins — "
              f"{g['players'][g['current']]['name']} to play.")


def _slot_x(width, i):
    return 2 * i - (width - 1)


def _covered_by(g, r, i):
    """Slots in the row below overlapping slot (r, i)."""
    if r + 1 >= len(g["structure"]):
        return []
    widths = [len(row) for row in g["structure"]]
    x = _slot_x(widths[r], i)
    return [(r + 1, j) for j in range(widths[r + 1])
            if abs(_slot_x(widths[r + 1], j) - x) <= 1]


def accessible(g, r, i):
    slot = g["structure"][r][i]
    if slot["taken"]:
        return False
    return all(g["structure"][br][bi]["taken"]
               for br, bi in _covered_by(g, r, i))


def _accessible_slots(g):
    return [(r, i) for r, row in enumerate(g["structure"])
            for i in range(len(row)) if accessible(g, r, i)]


def _structure_empty(g):
    return all(s["taken"] for row in g["structure"] for s in row)


def actor_index(g):
    if g["phase"] != "play":
        return None
    if g["queue"]:
        return g["queue"][0]["actor"]
    return g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ---------------------------------------------------------------- effects
def _end_game(g, winners, reason):
    if g["phase"] == "game_end":
        return
    g["phase"] = "game_end"
    g["step"] = "game_end"
    g["winners"] = [g["players"][i]["name"] for i in winners]
    g["winner"] = g["winners"][0] if len(winners) == 1 else None
    g["win_reason"] = reason
    g["queue"] = []
    g["flow"] = None
    _event(g, f"🏆 {', '.join(g['winners'])} wins — {reason}!")


def _lose_coins(g, idx, n):
    p = g["players"][idx]
    lost = min(p["coins"], n)
    p["coins"] -= lost
    if lost:
        _event(g, f"🪙 {p['name']} loses {lost} coins.")
    return lost


def move_conflict(g, idx, shields, rng):
    """Move the pawn toward idx's opponent; military tokens,
    Minerva, Poliorcetics and supremacy resolve here."""
    if shields <= 0 or g["phase"] == "game_end":
        return
    direction = 1 if idx == 0 else -1
    p = g["players"][idx]
    if "poliorcetics" in p["progress"]:
        _lose_coins(g, 1 - idx, shields)
    for _ in range(shields):
        nxt = g["conflict"] + direction
        if g["minerva"] is not None and nxt == g["minerva"]:
            g["minerva"] = None
            _event(g, "🦉 Minerva stops the Conflict pawn!")
            break
        g["conflict"] = nxt
        if abs(nxt) >= CAPITAL:
            _end_game(g, [idx], "military supremacy ⚔️")
            return
        side = "1" if nxt > 0 else "0"
        token = TOKEN_AT.get(abs(nxt))
        if token and g["military_tokens"][side][token]:
            g["military_tokens"][side][token] = False
            if g["options"]["agora"]:
                if token == "inner":
                    g["queue"].append(
                        {"kind": "place_cube", "actor": idx,
                         "section": None,
                         "why": "Agora military token"})
                else:
                    g["queue"].append(
                        {"kind": "remove_cube", "actor": idx,
                         "then_move": True,
                         "why": "Agora military token"})
            else:
                _event(g, f"⚔️ Military token: "
                          f"{g['players'][1 - idx]['name']} loses "
                          f"{2 if token == 'inner' else 5} coins.")
                _lose_coins(g, 1 - idx,
                            2 if token == "inner" else 5)


def _check_science(g, idx):
    if g["phase"] == "game_end":
        return
    p = g["players"][idx]
    syms = science_symbols(g, idx)
    for s in set(syms):
        if syms.count(s) >= 2 and s not in p["pairs_claimed"]:
            p["pairs_claimed"].append(s)
            if g["progress_board"]:
                g["queue"].append(
                    {"kind": "progress_choice", "actor": idx,
                     "source": "board",
                     "why": f"pair of {SCI_EMOJI[s]}"})
    if len(set(syms)) >= 6:
        _end_game(g, [idx], "scientific supremacy 🔬")


def _gain_progress(g, idx, token):
    p = g["players"][idx]
    p["progress"].append(token)
    _event(g, f"🎖️ {p['name']} takes {PROGRESS[token]}")
    if token in ("agriculture", "urbanism"):
        p["coins"] += 6
    if token == "law":
        _check_science(g, idx)


def _decree_coin_gain(g, color):
    """Age coins to the controller of coin_<color> decrees."""
    if not g["options"]["agora"]:
        return
    holder = decree_controller(g, f"coin_{color}")
    if holder is not None:
        g["players"][holder]["coins"] += g["age"]
        _event(g, f"🏛️ Decree: {g['players'][holder]['name']} "
                  f"gains {g['age']}🪙")


def _guild_count(g, idx, kind):
    p, opp = g["players"][idx], g["players"][1 - idx]

    def count(pl):
        if kind == "wonder":
            return len(_built_wonders(pl))
        if kind == "coins":
            return (pl["coins"] + pl["astarte_coins"]) // 3
        if kind == "brown_grey":
            return len(_city_cards(pl, "brown")) + \
                len(_city_cards(pl, "grey"))
        return len(_city_cards(pl, kind))
    return max(count(p), count(opp))


def construct_building(g, idx, cid, rng, via_chain=False):
    """Put a card in a city and resolve its effects (payment
    already done by the caller)."""
    p = g["players"][idx]
    d = CARDS[cid]
    p["city"].append(cid)
    _event(g, f"{COLOR_EMOJI[d['color']]} {p['name']} constructs "
              f"{d['name']}" + (" (chain ⛓️)" if via_chain else ""))
    if via_chain and "urbanism" in p["progress"]:
        p["coins"] += 4
        _event(g, f"🏙️ Urbanism: {p['name']} gains 4🪙")
    if d.get("coins"):
        per, n = d["coins"]
        if per == "fixed":
            gain = n
        elif per == "wonder":
            gain = n * len(_built_wonders(p))
        else:
            gain = n * len(_city_cards(p, per))
        if gain:
            p["coins"] += gain
            _event(g, f"🪙 {p['name']} gains {gain} coins.")
    if d.get("guild") and d["guild"] not in ("wonder", "coins"):
        gain = _guild_count(g, idx, d["guild"])
        if gain:
            p["coins"] += gain
            _event(g, f"🪙 Guild: {p['name']} gains {gain} coins.")
    if d.get("shields"):
        shields = d["shields"]
        if d["color"] == "red" and "strategy" in p["progress"]:
            shields += 1
        move_conflict(g, idx, shields, rng)
    if d.get("science"):
        _check_science(g, idx)
    if d.get("senator") == "politician":
        blue = len(_city_cards(p, "blue"))
        if _has_decree(g, idx, "blue_plus2"):
            blue += 2
        actions = 1 if blue <= 1 else 2 if blue <= 3 else 3
        g["queue"].append({"kind": "senate_actions", "actor": idx,
                           "left": actions, "section": d["section"],
                           "why": f"{d['name']} ({actions} actions)"})
    elif d.get("senator") == "conspirator":
        if _has_decree(g, idx, "conspirator_again"):
            g["play_again"] = True
        g["queue"].append({"kind": "conspirator_choice",
                           "actor": idx, "why": d["name"]})
    _decree_coin_gain(g, d["color"])


def construct_wonder(g, idx, wonder_id, used_card, rng):
    p = g["players"][idx]
    w = next(x for x in p["wonders"] if x["id"] == wonder_id)
    w["built"] = True
    w["card"] = used_card
    d = WONDERS[wonder_id]
    _event(g, f"🏛️ {p['name']} constructs {d['name']}!")
    total_built = sum(len(_built_wonders(pl))
                      for pl in g["players"])
    if total_built == 7:
        for pl in g["players"]:
            for x in pl["wonders"]:
                if not x["built"]:
                    x["built"] = "removed"
                    _event(g, f"🏛️ 7th Wonder built — "
                              f"{WONDERS[x['id']]['name']} returns "
                              "to the box.")
    if d.get("again") or "theology" in p["progress"]:
        g["play_again"] = True
    if d.get("shields"):
        move_conflict(g, idx, d["shields"], rng)
    eff = d.get("effect")
    opp = g["players"][1 - idx]
    if eff == "appian":
        p["coins"] += 3
        _lose_coins(g, 1 - idx, 3)
    elif eff == "coins6":
        p["coins"] += 6
    elif eff == "coins12":
        p["coins"] += 12
    elif eff in ("destroy_brown", "destroy_grey"):
        color = eff.split("_")[1]
        if _city_cards(opp, color):
            g["queue"].append({"kind": "destroy_card",
                               "actor": idx, "color": color,
                               "why": d["name"]})
    elif eff == "library":
        if g["progress_box"]:
            rng.shuffle(g["progress_box"])
            drawn = g["progress_box"][:3]
            g["progress_box"] = g["progress_box"][3:]
            g["queue"].append({"kind": "progress_choice",
                               "actor": idx, "source": "drawn",
                               "drawn": drawn, "why": d["name"]})
    elif eff == "mausoleum":
        if g["discard"]:
            g["queue"].append({"kind": "construct_free",
                               "actor": idx, "source": "discard",
                               "why": d["name"]})
    elif eff == "theater":
        g["queue"].append({"kind": "theater_choice", "actor": idx,
                           "why": d["name"]})
    elif eff == "curia":
        p["coins"] += 6
        if any(not c["prepared"] and not c["triggered"]
               for c in p["conspiracies"]):
            g["queue"].append({"kind": "curia_trigger",
                               "actor": idx, "why": d["name"]})
    elif eff == "knossos":
        g["queue"].append({"kind": "place_cube", "actor": idx,
                           "section": None, "then_move": True,
                           "why": d["name"]})
    _decree_coin_gain(g, "wonder")


def _check_political(g):
    if not g["options"]["agora"] or g["phase"] == "game_end":
        return
    for idx in (0, 1):
        if all(chamber_controller(ch) == idx
               for ch in g["senate"]):
            _end_game(g, [idx], "political supremacy 🏛️")
            return


def _after_cube_change(g):
    """Swords decree shield follows Chamber control."""
    if not g["options"]["agora"]:
        return
    for ch in g["senate"]:
        if "swords" in ch["decrees"]:
            holder = chamber_controller(ch)
            old = ch.get("swords_holder")
            if holder != old:
                ch["swords_holder"] = holder
                # Pawn moves 1 toward the new holder's opponent
                # for each side of the change.
                if old is not None:
                    g["conflict"] += -1 if old == 0 else 1
                if holder is not None:
                    g["conflict"] += 1 if holder == 0 else -1
                _event(g, "⚔️ Swords Decree changes hands — "
                          "Conflict pawn moves.")
                if abs(g["conflict"]) >= CAPITAL:
                    winner = 0 if g["conflict"] > 0 else 1
                    _end_game(g, [winner],
                              "military supremacy ⚔️")
                    return
    _check_political(g)


def score_breakdown(g, idx):
    p = g["players"][idx]
    out = {}
    # Military
    pos = g["conflict"] if idx == 0 else -g["conflict"]
    out["military"] = 0
    for limit, vp in ZONE_VP:
        if pos > 0 and pos <= limit:
            out["military"] = vp
            break
    if pos > 8:
        out["military"] = 10
    out["buildings"] = sum(CARDS[c].get("vp", 0)
                           for c in p["city"]
                           if CARDS[c]["color"] not in
                           ("purple", "temple"))
    out["guilds"] = 0
    for c in p["city"]:
        d = CARDS[c]
        if d["color"] == "purple":
            mult = 2 if d["guild"] == "wonder" else 1
            out["guilds"] += mult * _guild_count(g, idx,
                                                 d["guild"])
    temples = sum(1 for c in p["city"]
                  if CARDS[c]["color"] == "temple")
    out["temples"] = {0: 0, 1: 5, 2: 12, 3: 21}.get(temples, 21)
    out["wonders"] = sum(WONDERS[w["id"]]["vp"]
                         for w in _built_wonders(p))
    out["progress"] = 0
    if "agriculture" in p["progress"]:
        out["progress"] += 4
    if "philosophy" in p["progress"]:
        out["progress"] += 7
    if "mathematics" in p["progress"]:
        out["progress"] += 3 * len(p["progress"])
    if "mysticism" in p["progress"]:
        out["progress"] += 2 * (len(p["mythology_tokens"])
                                + len(p["offerings"]))
    out["divinities"] = 0
    if "aphrodite" in p["divinities"]:
        out["divinities"] += 9
    out["divinities"] += p["astarte_coins"]
    out["senate"] = sum(ch["vp"] for ch in g["senate"]
                        if chamber_controller(ch) == idx)
    out["treasury"] = p["coins"] // 3
    out["total"] = sum(out.values())
    out["blue_vp"] = sum(CARDS[c].get("vp", 0) for c in p["city"]
                         if CARDS[c]["color"] == "blue")
    return out


def scores(g):
    return [score_breakdown(g, i)["total"] for i in (0, 1)]


def _civilian_end(g):
    totals = scores(g)
    blue = [score_breakdown(g, i)["blue_vp"] for i in (0, 1)]
    if totals[0] != totals[1]:
        winners = [0 if totals[0] > totals[1] else 1]
    elif blue[0] != blue[1]:
        winners = [0 if blue[0] > blue[1] else 1]
    else:
        winners = [0, 1]
    _end_game(g, winners,
              f"civilian victory {totals[0]}–{totals[1]} ⭐")


# ---------------------------------------------------------------- options
def _discard_gain(g, idx):
    p = g["players"][idx]
    gain = 2 + len(_city_cards(p, "yellow"))
    if _has_decree(g, idx, "discard_plus2"):
        gain += 2
    return gain


def _turn_options(g, idx):
    opts = []
    p = g["players"][idx]
    # Trigger a prepared Conspiracy (optional, start of turn).
    if g["options"]["agora"] and not g["triggered_this_turn"]:
        for c in p["conspiracies"]:
            if c["prepared"] and not c["triggered"]:
                opts.append(_opt(f"trigger_{c['id']}",
                                 f"🕵️ Trigger {CONSPIRACIES[c['id']]}"))
    for r, i in _accessible_slots(g):
        cid = g["structure"][r][i]["card"]
        cost = build_cost(g, idx, cid=cid)
        if cost is not None:
            label = f"🏗️ Build {card_label(cid)}"
            label += " (free ⛓️)" if cost[2] else \
                f" ({cost[0]}🪙)" if cost[0] else " (free)"
            opts.append(_opt(f"build_{r}_{i}", label))
        opts.append(_opt(f"discard_{r}_{i}",
                         f"🪙 Discard {card_label(cid)} "
                         f"(+{_discard_gain(g, idx)}🪙)"))
        for w in p["wonders"]:
            if w["built"]:
                continue
            wc = build_cost(g, idx, wonder_id=w["id"])
            if wc is not None:
                opts.append(_opt(
                    f"wonder_{r}_{i}_{w['id']}",
                    f"🏛️ {WONDERS[w['id']]['name']} with "
                    f"{CARDS[cid]['name']} ({wc[0]}🪙)"))
        if g["options"]["agora"] and any(
                not c["prepared"] and not c["triggered"]
                for c in p["conspiracies"]):
            opts.append(_opt(f"prepare_{r}_{i}",
                             f"🕵️ Prepare Conspiracy with "
                             f"{card_label(cid)}"))
    # Pantheon activation from Age II.
    if g["options"]["pantheon"] and g["age"] >= 2:
        discount = 2 if any(w["id"] == "sanctuary" and w["built"]
                            for w in p["wonders"]) else 0
        for s, space in enumerate(g["pantheon_spaces"]):
            if not space:
                continue
            base = PANTHEON_COSTS[s][idx]
            if space["card"] == "gate":
                base *= 2
            base = max(0, base - discount)
            name = "🚪 The Gate" if space["card"] == "gate" \
                else DIVINITIES[space["card"]][1].split(" — ")[0]
            if base <= p["coins"] + p["astarte_coins"]:
                opts.append(_opt(f"activate_{s}",
                                 f"✨ Activate {name} ({base}🪙)"))
            for v in sorted(set(p["offerings"])):
                if max(0, base - v) <= \
                        p["coins"] + p["astarte_coins"]:
                    opts.append(_opt(
                        f"activate_{s}_off{v}",
                        f"✨ Activate {name} ({base}🪙, "
                        f"Offering -{v})"))
    return opts


def _queue_options(g, pend):
    idx = pend["actor"]
    p = g["players"][idx]
    opp = g["players"][1 - idx]
    kind = pend["kind"]
    opts = []
    if kind == "progress_choice":
        if pend["source"] == "board":
            tokens = g["progress_board"]
        elif pend["source"] == "box":
            tokens = g["progress_box"]
        elif pend["source"] == "enki":
            tokens = g["enki_tokens"]
        else:
            tokens = pend.get("drawn", [])
        opts = [_opt(f"pick_{t}", PROGRESS[t]) for t in tokens]
    elif kind == "destroy_card":
        opts = [_opt(f"pick_{c}",
                     f"💥 Destroy {card_label(c)}")
                for c in _city_cards(opp, pend["color"])]
    elif kind == "construct_free":
        if pend["source"] == "discard":
            cards = list(dict.fromkeys(g["discard"]))
        elif pend["source"] == "removed":
            cards = []
            for age in range(1, g["age"] + 1):
                cards += g["removed"].get(str(age), [])
            cards = list(dict.fromkeys(cards))
        else:      # accessible structure buildings
            cards = [g["structure"][r][i]["card"]
                     for r, i in _accessible_slots(g)
                     if not CARDS[g["structure"][r][i]["card"]]
                     .get("senator")]
        opts = [_opt(f"pick_{c}",
                     f"🏗️ Construct {card_label(c)} free")
                for c in cards]
        if pend.get("optional"):
            opts.append(_opt("skip", "⏭ Skip"))
    elif kind == "mythology_pick":
        opts = [_opt(f"pick_{d}",
                     f"{MYTH_EMOJI[pend['myth']]} "
                     f"{DIVINITIES[d][1]}")
                for d in pend["drawn"]]
    elif kind == "mythology_space":
        opts = [_opt(f"pick_{s}",
                     f"🏛️ Space {s + 1} (you "
                     f"{PANTHEON_COSTS[s][idx]}🪙 / opponent "
                     f"{PANTHEON_COSTS[s][1 - idx]}🪙)")
                for s, sp in enumerate(g["pantheon_spaces"])
                if sp is None]
    elif kind == "senate_actions":
        sec = SECTIONS.index(pend["section"])
        if p["cubes"] > 0:
            for ch_i in (sec * 2, sec * 2 + 1):
                opts.append(_opt(f"place_{ch_i}",
                                 f"🗳️ Place cube in Chamber "
                                 f"{ch_i + 1} ({pend['section']})"))
        opts += _move_cube_options(g, idx)
        opts.append(_opt("done", "⏭ Done with Senate actions"))
    elif kind == "place_cube":
        if p["cubes"] > 0:
            chambers = range(6)
            if pend.get("section"):
                sec = SECTIONS.index(pend["section"])
                chambers = (sec * 2, sec * 2 + 1)
            opts = [_opt(f"place_{i}",
                         f"🗳️ Place cube in Chamber {i + 1} "
                         f"({g['senate'][i]['section']}, "
                         f"{g['senate'][i]['vp']}⭐)")
                    for i in chambers]
        if pend.get("optional"):
            opts.append(_opt("skip", "⏭ Skip"))
    elif kind == "move_cube":
        opts = _move_cube_options(g, idx)
        opts.append(_opt("skip", "⏭ Skip move"))
    elif kind == "remove_cube":
        opts = [_opt(f"pick_{i}",
                     f"💥 Remove opponent cube from Chamber "
                     f"{i + 1}")
                for i, ch in enumerate(g["senate"])
                if ch["cubes"][1 - idx] > 0]
        if not opts:
            opts = [_opt("skip", "⏭ No opponent cubes")]
    elif kind == "conspirator_choice":
        opts = [_opt("place", "🗳️ Place a cube in any Chamber"),
                _opt("conspire", "🕵️ Conspire (draw 2, keep 1)")]
    elif kind == "conspire_pick":
        opts = [_opt(f"pick_{c}", f"🕵️ Keep: {CONSPIRACIES[c]}")
                for c in pend["drawn"]]
    elif kind == "curia_trigger":
        opts = [_opt(f"pick_{c['id']}",
                     f"🕵️ Trigger {CONSPIRACIES[c['id']]}")
                for c in p["conspiracies"]
                if not c["prepared"] and not c["triggered"]]
        opts.append(_opt("skip", "⏭ Skip"))
    elif kind == "theater_choice":
        opts = [_opt(f"pick_{m}",
                     f"{MYTH_EMOJI[m]} Reveal the {m} deck")
                for m in MYTHOLOGIES if g["divinity_decks"].get(m)]
    elif kind == "divinity_pick":
        opts = [_opt(f"pick_{d}",
                     f"{MYTH_EMOJI[DIVINITIES[d][0]]} "
                     f"{DIVINITIES[d][1]}")
                for d in pend["drawn"]]
    elif kind == "zeus_discard":
        opts = []
        for r, row in enumerate(g["structure"]):
            for i, slot in enumerate(row):
                if slot["taken"]:
                    continue
                if pend.get("accessible_only") and \
                        not accessible(g, r, i):
                    continue
                name = card_label(slot["card"]) \
                    if slot["face_up"] else "face-down card"
                opts.append(_opt(f"pick_{r}_{i}",
                                 f"⚡ Discard {name}"))
        if pend.get("optional"):
            opts.append(_opt("skip", "⏭ Skip"))
    elif kind == "steal_card":
        colors = pend["colors"]
        opts = [_opt(f"pick_{c}", f"🤏 Steal {card_label(c)}")
                for c in opp["city"]
                if CARDS[c]["color"] in colors]
    elif kind == "coercion_give":
        opts = [_opt(f"pick_{c}",
                     f"🔁 Give {card_label(c)}")
                for c in p["city"]
                if CARDS[c]["color"] == pend["color"]]
    elif kind == "steal_wonder":
        opts = [_opt(f"pick_{w['id']}",
                     f"🤏 Take {WONDERS[w['id']]['name']}")
                for w in opp["wonders"] if not w["built"]]
    elif kind == "unbuild_wonder":
        opts = []
        for pl_i, pl in enumerate(g["players"]):
            for w in pl["wonders"]:
                if w["built"] is True:
                    opts.append(_opt(
                        f"pick_{pl_i}_{w['id']}",
                        f"🏺 Unbuild {pl['name']}'s "
                        f"{WONDERS[w['id']]['name']}"))
    elif kind == "sabotage_wonder":
        opts = [_opt(f"pick_{w['id']}",
                     f"💥 Sabotage {WONDERS[w['id']]['name']}")
                for w in opp["wonders"] if w["built"] is True]
    elif kind == "isis_wonder":
        opts = [_opt(f"pick_{w['id']}",
                     f"🏛️ Build {WONDERS[w['id']]['name']} free")
                for w in p["wonders"] if not w["built"]]
        if not opts:
            opts = [_opt("skip", "⏭ No unbuilt Wonder")]
    elif kind == "nisaba_pick":
        opts = [_opt(f"pick_{c}",
                     f"🐍 Copy {SCI_EMOJI[CARDS[c]['science']]} "
                     f"from {CARDS[c]['name']}")
                for c in opp["city"] if CARDS[c].get("science")]
        if not opts:
            opts = [_opt("skip", "⏭ No opponent green card")]
    elif kind in ("neptune_first", "neptune_second"):
        opts = []
        for side in ("0", "1"):
            for token in ("inner", "outer"):
                if g["military_tokens"][side][token]:
                    who = g["players"][int(side)]["name"]
                    opts.append(_opt(
                        f"pick_{side}_{token}",
                        f"🔱 {'Discard' if kind == 'neptune_first' else 'Apply'}"
                        f" {token} token on {who}'s side"))
        if not opts:
            opts = [_opt("skip", "⏭ No Military tokens left")]
    elif kind == "minerva_place":
        opts = [_opt(f"pick_{pos}",
                     f"🦉 Block space {pos:+d}")
                for pos in range(-8, 9) if pos != g["conflict"]]
    elif kind == "obscurantism_pick":
        tokens = list(g["progress_board"]) + \
            list(opp["progress"]) + list(g["progress_box"])
        opts = [_opt(f"pick_{t}", f"🔒 Bury {PROGRESS[t]}")
                for t in dict.fromkeys(tokens)]
    elif kind == "decree_move_from":
        opts = [_opt(f"pick_{i}",
                     f"📜 Move Decree from Chamber {i + 1}")
                for i, ch in enumerate(g["senate"])
                if ch["decrees"]]
    elif kind == "decree_move_to":
        opts = [_opt(f"pick_{i}",
                     f"📜 …under Chamber {i + 1}'s Decree")
                for i in range(6) if i != pend["from"]]
    elif kind == "age_start_choice":
        opts = [_opt("pick_me", "▶️ I start the Age"),
                _opt("pick_opp",
                     f"▶️ {opp['name']} starts the Age")]
    if not opts:
        opts = [_opt("skip", "⏭ Continue")]
    return opts


def _move_cube_options(g, idx):
    opts = []
    for i, ch in enumerate(g["senate"]):
        if ch["cubes"][idx] <= 0:
            continue
        for j in _adjacent_chambers(i):
            opts.append(_opt(f"move_{i}_{j}",
                             f"↔️ Move cube Chamber {i + 1} → "
                             f"{j + 1}"))
    return opts


def _adjacent_chambers(i):
    sec, row = i // 2, i % 2
    out = [sec * 2 + (1 - row)]
    if sec > 0:
        out.append((sec - 1) * 2 + row)
    if sec < 2:
        out.append((sec + 1) * 2 + row)
    return out


def pending_options(g):
    if g["phase"] != "play":
        return []
    if g["queue"]:
        return _queue_options(g, g["queue"][0])
    idx = g["current"]
    if g["step"] == "draft":
        return [_opt(f"draft_{w}",
                     f"🏛️ Draft {WONDERS[w]['name']} "
                     f"({cost_label(WONDERS[w]['cost'])}, "
                     f"{WONDERS[w]['vp']}⭐)")
                for w in g["draft_pool"]]
    if g["step"] == "turn":
        return _turn_options(g, idx)
    return []


# ---------------------------------------------------------------- actions
def _take_slot(g, r, i):
    slot = g["structure"][r][i]
    slot["taken"] = True
    return slot["card"]


def _conspire_draw(g, idx, rng):
    p = g["players"][idx]
    drawn = g["conspiracy_deck"][:2]
    g["conspiracy_deck"] = g["conspiracy_deck"][2:]
    if not drawn:
        _event(g, "🕵️ No Conspiracies left to draw.")
        return
    if "organized_crime" in p["progress"] or len(drawn) == 1:
        for c in drawn:
            p["conspiracies"].append(
                {"id": c, "prepared": False, "triggered": False})
        _event(g, f"🕵️ {p['name']} takes "
                  f"{len(drawn)} Conspiracy card(s).")
    else:
        g["queue"].append({"kind": "conspire_pick", "actor": idx,
                           "drawn": drawn, "why": "Conspire"})


def _place_cube(g, idx, chamber):
    p = g["players"][idx]
    if p["cubes"] <= 0:
        return
    p["cubes"] -= 1
    ch = g["senate"][chamber]
    ch["cubes"][idx] += 1
    if not ch["face_up"]:
        ch["face_up"] = True
        _event(g, f"📜 Decree revealed in Chamber {chamber + 1}: "
                  + ", ".join(DECREES[d] for d in ch["decrees"]))
    _event(g, f"🗳️ {p['name']} places a cube in Chamber "
              f"{chamber + 1} ({ch['cubes'][0]}–{ch['cubes'][1]}).")
    _after_cube_change(g)


def _activate_divinity(g, idx, divinity, rng):
    p = g["players"][idx]
    opp = g["players"][1 - idx]
    p["divinities"].append(divinity)
    _event(g, f"✨ {p['name']} activates "
              f"{DIVINITIES[divinity][1]}")
    if divinity == "tanit":
        p["coins"] += 12
    elif divinity == "astarte":
        p["astarte_coins"] += 7
    elif divinity == "mars":
        move_conflict(g, idx, 2, rng)
    elif divinity == "hades":
        if g["discard"]:
            g["queue"].append({"kind": "construct_free",
                               "actor": idx, "source": "discard",
                               "why": "Hades"})
    elif divinity == "zeus":
        g["queue"].append({"kind": "zeus_discard", "actor": idx,
                           "why": "Zeus"})
    elif divinity == "baal":
        if any(CARDS[c]["color"] in ("brown", "grey")
               for c in opp["city"]):
            g["queue"].append({"kind": "steal_card", "actor": idx,
                               "colors": ("brown", "grey"),
                               "why": "Baal"})
    elif divinity == "enki":
        if g["enki_tokens"]:
            g["queue"].append({"kind": "progress_choice",
                               "actor": idx, "source": "enki",
                               "why": "Enki"})
    elif divinity == "ishtar":
        p["science_extra"].append("scales")
        _check_science(g, idx)
    elif divinity == "nisaba":
        g["queue"].append({"kind": "nisaba_pick", "actor": idx,
                           "why": "Nisaba"})
    elif divinity == "anubis":
        g["queue"].append({"kind": "unbuild_wonder", "actor": idx,
                           "why": "Anubis"})
    elif divinity == "isis":
        g["queue"].append({"kind": "isis_wonder", "actor": idx,
                           "why": "Isis"})
    elif divinity == "ra":
        if any(not w["built"] for w in opp["wonders"]):
            g["queue"].append({"kind": "steal_wonder",
                               "actor": idx, "why": "Ra"})
    elif divinity == "minerva":
        g["queue"].append({"kind": "minerva_place", "actor": idx,
                           "why": "Minerva"})
    elif divinity == "neptune":
        g["queue"].append({"kind": "neptune_first", "actor": idx,
                           "why": "Neptune"})


def _trigger_conspiracy(g, idx, cid, rng):
    p = g["players"][idx]
    opp = g["players"][1 - idx]
    _event(g, f"🕵️ {p['name']} triggers {CONSPIRACIES[cid]}")
    if cid == "obscurantism":
        g["queue"].append({"kind": "obscurantism_pick",
                           "actor": idx, "why": cid})
    elif cid in ("broken_blue", "broken_yellow"):
        color = cid.split("_")[1]
        if _city_cards(opp, color):
            g["queue"].append({"kind": "destroy_card",
                               "actor": idx, "color": color,
                               "why": cid})
    elif cid == "turn_of_events":
        g["queue"].append({"kind": "zeus_discard", "actor": idx,
                           "accessible_only": True, "again": True,
                           "why": cid})
    elif cid == "sabotage":
        if any(w["built"] is True for w in opp["wonders"]):
            g["queue"].append({"kind": "sabotage_wonder",
                               "actor": idx, "why": cid})
    elif cid == "free_structure":
        g["queue"].append({"kind": "construct_free", "actor": idx,
                           "source": "structure", "why": cid})
    elif cid == "treason":
        g["queue"].append({"kind": "construct_free", "actor": idx,
                           "source": "removed", "why": cid})
    elif cid == "espionage":
        if g["progress_box"]:
            g["queue"].append({"kind": "progress_choice",
                               "actor": idx, "source": "box",
                               "why": cid})
    elif cid == "extortion":
        if any(not w["built"] for w in opp["wonders"]):
            g["queue"].append({"kind": "steal_wonder",
                               "actor": idx, "why": cid})
    elif cid == "half_coins":
        take = (opp["coins"] + 1) // 2
        opp["coins"] -= take
        p["coins"] += take
        _event(g, f"🪙 {p['name']} takes {take} coins from "
                  f"{opp['name']}.")
    elif cid == "steal_resource_card":
        if any(CARDS[c]["color"] in ("brown", "grey")
               for c in opp["city"]):
            g["queue"].append({"kind": "steal_card", "actor": idx,
                               "colors": ("brown", "grey"),
                               "why": cid})
    elif cid == "coercion":
        cards = [c for c in opp["city"]
                 if CARDS[c]["color"] in ("blue", "green")]
        if cards:
            g["queue"].append({"kind": "steal_card", "actor": idx,
                               "colors": ("blue", "green"),
                               "coercion": True, "why": cid})
    elif cid == "decree_move":
        g["queue"].append({"kind": "decree_move_from",
                           "actor": idx, "why": cid})
    elif cid == "senate_place":
        g["queue"].append({"kind": "place_cube", "actor": idx,
                           "section": None, "why": cid})
    elif cid == "senate_remove":
        g["queue"].append({"kind": "remove_cube", "actor": idx,
                           "why": cid})
    elif cid == "senate_coins":
        gain = sum(ch["cubes"][idx] for ch in g["senate"])
        p["coins"] += gain
        _event(g, f"🪙 {p['name']} gains {gain} coins "
                  "(Senate cubes).")


def _resolve_queue(g, pend, choice, rng):
    idx = pend["actor"]
    p = g["players"][idx]
    opp = g["players"][1 - idx]
    kind = pend["kind"]
    val = choice[5:] if choice.startswith("pick_") else choice
    if kind == "progress_choice":
        if pend["source"] == "board":
            g["progress_board"].remove(val)
        elif pend["source"] == "box":
            g["progress_box"].remove(val)
        elif pend["source"] == "enki":
            g["progress_box"] += [t for t in g["enki_tokens"]
                                  if t != val]
            g["enki_tokens"] = []
        elif pend["source"] == "drawn":
            g["progress_box"] += [t for t in pend["drawn"]
                                  if t != val]
        _gain_progress(g, idx, val)
    elif kind == "destroy_card":
        if val in opp["city"]:
            opp["city"].remove(val)
            g["discard"].append(val)
            _event(g, f"💥 {card_label(val)} is destroyed.")
    elif kind == "construct_free":
        if choice != "skip":
            # Remove from its source.
            if pend["source"] == "discard" and val in g["discard"]:
                g["discard"].remove(val)
            elif pend["source"] == "removed":
                for age in g["removed"]:
                    if val in g["removed"][age]:
                        g["removed"][age].remove(val)
                        break
            elif pend["source"] == "structure":
                for r, row in enumerate(g["structure"]):
                    for i, slot in enumerate(row):
                        if not slot["taken"] and \
                                slot["card"] == val and \
                                accessible(g, r, i):
                            slot["taken"] = True
                            _collect_token(g, idx, slot, rng)
                            break
            construct_building(g, idx, val, rng)
    elif kind == "mythology_pick":
        other = [d for d in pend["drawn"] if d != val]
        g["divinity_decks"][pend["myth"]] = \
            other + g["divinity_decks"][pend["myth"]]
        g["queue"].insert(0, {"kind": "mythology_space",
                              "actor": idx, "divinity": val,
                              "why": pend.get("why", "")})
    elif kind == "mythology_space":
        g["pantheon_spaces"][int(val)] = {
            "card": pend["divinity"], "face_up": False}
        _event(g, f"🏛️ {p['name']} places a "
                  f"{DIVINITIES[pend['divinity']][0]} Divinity "
                  f"face down in the Pantheon.")
    elif kind == "senate_actions":
        if choice.startswith("place_"):
            _place_cube(g, idx, int(choice[6:]))
            pend["left"] -= 1
        elif choice.startswith("move_"):
            _move_cube(g, idx, choice)
            pend["left"] -= 1
        if choice != "done" and pend["left"] > 0 and \
                g["phase"] == "play":
            g["queue"].insert(0, pend)
    elif kind == "place_cube":
        if choice.startswith("place_"):
            _place_cube(g, idx, int(choice[6:]))
        if pend.get("then_move") and g["phase"] == "play":
            g["queue"].insert(0, {"kind": "move_cube",
                                  "actor": idx,
                                  "why": pend.get("why", "")})
    elif kind == "move_cube":
        if choice.startswith("move_"):
            _move_cube(g, idx, choice)
    elif kind == "remove_cube":
        if choice != "skip":
            ch = g["senate"][int(val)]
            if ch["cubes"][1 - idx] > 0:
                ch["cubes"][1 - idx] -= 1
                opp["cubes"] += 1
                _event(g, f"💥 {opp['name']} loses a cube from "
                          f"Chamber {int(val) + 1}.")
                _after_cube_change(g)
        if pend.get("then_move") and g["phase"] == "play":
            g["queue"].insert(0, {"kind": "move_cube",
                                  "actor": idx,
                                  "why": pend.get("why", "")})
    elif kind == "conspirator_choice":
        if choice == "place":
            g["queue"].insert(0, {"kind": "place_cube",
                                  "actor": idx, "section": None,
                                  "why": "Conspirator"})
        else:
            _conspire_draw(g, idx, rng)
    elif kind == "conspire_pick":
        other = [c for c in pend["drawn"] if c != val]
        p["conspiracies"].append(
            {"id": val, "prepared": False, "triggered": False})
        g["conspiracy_deck"] = other + g["conspiracy_deck"]
        _event(g, f"🕵️ {p['name']} takes a Conspiracy card.")
    elif kind == "curia_trigger":
        if choice != "skip":
            for c in p["conspiracies"]:
                if c["id"] == val and not c["triggered"]:
                    c["triggered"] = True
                    c["prepared"] = True
                    _trigger_conspiracy(g, idx, val, rng)
                    break
    elif kind == "theater_choice":
        drawn = list(g["divinity_decks"].get(val, []))
        if drawn:
            g["queue"].insert(0, {"kind": "divinity_pick",
                                  "actor": idx, "drawn": drawn,
                                  "theater_myth": val,
                                  "why": "Divine Theater"})
    elif kind == "divinity_pick":
        if pend.get("theater_myth"):
            rest = [d for d in pend["drawn"] if d != val]
            g["divinity_decks"][pend["theater_myth"]] = rest
        else:
            # Gate: unchosen go back on their decks.
            for d in pend["drawn"]:
                if d != val:
                    myth = DIVINITIES[d][0]
                    g["divinity_decks"][myth].insert(0, d)
        _activate_divinity(g, idx, val, rng)
    elif kind == "zeus_discard":
        if choice == "skip":
            return
        r, i = (int(x) for x in val.split("_"))
        slot = g["structure"][r][i]
        cid = _take_slot(g, r, i)
        g["discard"].append(cid)
        _event(g, f"⚡ {card_label(cid)} is discarded from the "
                  "structure.")
        _collect_token(g, idx, slot, rng)
        if pend.get("again") and g["phase"] == "play":
            g["queue"].insert(0, {"kind": "zeus_discard",
                                  "actor": idx,
                                  "accessible_only": True,
                                  "why": pend.get("why", "")})
            # Second discard is optional: offer skip via flag.
            g["queue"][0]["optional"] = True
    elif kind == "steal_card":
        if val in opp["city"]:
            opp["city"].remove(val)
            p["city"].append(val)
            _event(g, f"🤏 {p['name']} takes {card_label(val)} "
                      f"from {opp['name']}.")
            if CARDS[val].get("science"):
                _check_science(g, idx)
            if pend.get("coercion"):
                color = CARDS[val]["color"]
                if any(CARDS[c]["color"] == color
                       for c in p["city"] if c != val):
                    g["queue"].insert(
                        0, {"kind": "coercion_give", "actor": idx,
                            "color": color, "why": "Coercion"})
    elif kind == "coercion_give":
        if val in p["city"]:
            p["city"].remove(val)
            opp["city"].append(val)
            _event(g, f"🔁 {p['name']} gives {card_label(val)} "
                      f"to {opp['name']}.")
    elif kind == "steal_wonder":
        for w in list(opp["wonders"]):
            if w["id"] == val and not w["built"]:
                opp["wonders"].remove(w)
                p["wonders"].append(w)
                _event(g, f"🤏 {p['name']} takes "
                          f"{WONDERS[val]['name']} from "
                          f"{opp['name']}.")
                break
    elif kind == "unbuild_wonder":
        pl_i, wid = val.split("_", 1)
        for w in g["players"][int(pl_i)]["wonders"]:
            if w["id"] == wid and w["built"] is True:
                if w.get("card"):
                    g["discard"].append(w["card"])
                w["built"] = False
                w["card"] = None
                _event(g, f"🏺 {WONDERS[wid]['name']} is no "
                          "longer built.")
    elif kind == "sabotage_wonder":
        for w in opp["wonders"]:
            if w["id"] == val and w["built"] is True:
                w["built"] = "removed"
                _event(g, f"💥 {WONDERS[val]['name']} returns to "
                          "the box.")
    elif kind == "isis_wonder":
        if choice != "skip" and g["discard"]:
            used = g["discard"].pop()
            construct_wonder(g, idx, val, used, rng)
    elif kind == "nisaba_pick":
        if choice != "skip" and CARDS[val].get("science"):
            p["science_extra"].append(CARDS[val]["science"])
            _event(g, f"🐍 {p['name']} copies "
                      f"{SCI_EMOJI[CARDS[val]['science']]}.")
            _check_science(g, idx)
    elif kind == "neptune_first":
        if choice != "skip":
            side, token = val.split("_")
            g["military_tokens"][side][token] = False
            _event(g, "🔱 A Military token is discarded.")
            g["queue"].insert(0, {"kind": "neptune_second",
                                  "actor": idx, "why": "Neptune"})
    elif kind == "neptune_second":
        if choice != "skip":
            side, token = val.split("_")
            g["military_tokens"][side][token] = False
            if g["options"]["agora"]:
                if token == "inner":
                    g["queue"].insert(
                        0, {"kind": "place_cube", "actor": idx,
                            "section": None, "why": "Neptune"})
                else:
                    g["queue"].insert(
                        0, {"kind": "remove_cube", "actor": idx,
                            "then_move": True, "why": "Neptune"})
            else:
                _lose_coins(g, 1 - idx,
                            2 if token == "inner" else 5)
    elif kind == "minerva_place":
        g["minerva"] = int(val)
        _event(g, f"🦉 Minerva blocks space {int(val):+d}.")
    elif kind == "obscurantism_pick":
        if val in g["progress_board"]:
            g["progress_board"].remove(val)
        elif val in opp["progress"]:
            opp["progress"].remove(val)
        elif val in g["progress_box"]:
            g["progress_box"].remove(val)
        _event(g, "🔒 A Progress token is buried.")
    elif kind == "decree_move_from":
        g["queue"].insert(0, {"kind": "decree_move_to",
                              "actor": idx, "from": int(val),
                              "why": pend.get("why", "")})
    elif kind == "decree_move_to":
        src = g["senate"][pend["from"]]
        dst = g["senate"][int(val)]
        if src["decrees"]:
            dst["decrees"].append(src["decrees"].pop())
            dst["face_up"] = True
            _event(g, f"📜 A Decree moves from Chamber "
                      f"{pend['from'] + 1} to {int(val) + 1}.")
            _after_cube_change(g)
    elif kind == "age_start_choice":
        g["current"] = idx if val == "me" else 1 - idx
        g["flow"] = {"then": "setup_age", "age": pend["age"]}


def _move_cube(g, idx, choice):
    _m, a, b = choice.split("_")
    a, b = int(a), int(b)
    if g["senate"][a]["cubes"][idx] > 0:
        g["senate"][a]["cubes"][idx] -= 1
        g["senate"][b]["cubes"][idx] += 1
        if not g["senate"][b]["face_up"]:
            g["senate"][b]["face_up"] = True
            _event(g, f"📜 Decree revealed in Chamber {b + 1}: "
                      + ", ".join(DECREES[d]
                                  for d in
                                  g["senate"][b]["decrees"]))
        _event(g, f"↔️ {g['players'][idx]['name']} moves a cube "
                  f"Chamber {a + 1} → {b + 1}.")
        _after_cube_change(g)


def _collect_token(g, idx, slot, rng):
    """Mythology/Offering token on a card being revealed or
    discarded by Zeus: the active player takes it."""
    token = slot.get("token")
    if not token:
        return
    slot["token"] = None
    p = g["players"][idx]
    if token["kind"] == "offering":
        p["offerings"].append(token["value"])
        _event(g, f"🎁 {p['name']} takes an Offering token "
                  f"(-{token['value']}🪙).")
    else:
        myth = token["myth"]
        p["mythology_tokens"].append(myth)
        _event(g, f"{MYTH_EMOJI[myth]} {p['name']} takes the "
                  f"{myth} Mythology token.")
        deck = g["divinity_decks"].get(myth, [])
        drawn = deck[:2]
        g["divinity_decks"][myth] = deck[2:]
        if drawn:
            g["queue"].append({"kind": "mythology_pick",
                               "actor": idx, "myth": myth,
                               "drawn": drawn,
                               "why": "Mythology token"})


def _finish_turn(g, rng):
    """Reveal uncovered cards (tokens first), then age end or
    next player.  Runs when the pending queue drains."""
    idx = g["current"]
    for r, row in enumerate(g["structure"]):
        for i, slot in enumerate(row):
            if not slot["taken"] and not slot["face_up"] and \
                    accessible(g, r, i):
                slot["face_up"] = True
                _collect_token(g, idx, slot, rng)
    if g["queue"]:
        g["flow"] = {"then": "finish_turn"}
        return
    if g["phase"] == "game_end":
        return
    if _structure_empty(g):
        g["play_again"] = False
        if g["age"] >= 3:
            _civilian_end(g)
            return
        # Weaker military chooses who starts the next Age.
        if g["conflict"] > 0:
            chooser = 1
        elif g["conflict"] < 0:
            chooser = 0
        else:
            chooser = idx
        g["queue"].append({"kind": "age_start_choice",
                           "actor": chooser, "age": g["age"] + 1,
                           "why": "End of Age"})
        return
    if not g["play_again"]:
        g["current"] = 1 - idx
    else:
        _event(g, f"🔁 {g['players'][idx]['name']} plays again!")
    g["play_again"] = False
    g["triggered_this_turn"] = False
    g["step"] = "turn"


def _advance(g, rng):
    # A Conspiracy (Turn of Events) can empty the structure
    # before the main action: end the Age instead of stranding
    # the player with no card to take.
    if g["phase"] == "play" and g["step"] == "turn" and \
            not g["queue"] and not g["flow"] and g["structure"] and \
            _structure_empty(g):
        g["flow"] = {"then": "finish_turn"}
    while not g["queue"] and g["flow"] and \
            g["phase"] == "play":
        flow = g["flow"]
        g["flow"] = None
        if flow["then"] == "finish_turn":
            _finish_turn(g, rng)
        elif flow["then"] == "setup_age":
            _setup_age(g, flow["age"], rng)


def apply_action(g, actor_idx, choice, rng=None):
    rng = rng or random
    if g["phase"] != "play":
        return "Game is not running."
    if actor_idx != actor_index(g):
        return "Not your turn."
    legal = {o["id"] for o in pending_options(g) if o["enabled"]}
    # Optional second Zeus/Turn-of-Events discard may skip.
    if choice == "skip" and g["queue"] and \
            g["queue"][0].get("optional"):
        legal.add("skip")
    if choice not in legal:
        return "That action is not available now."
    idx = actor_idx
    p = g["players"][idx]

    if g["queue"]:
        pend = g["queue"].pop(0)
        _resolve_queue(g, pend, choice, rng)
        _advance(g, rng)
        return None

    if g["step"] == "draft":
        wid = choice[len("draft_"):]
        g["draft_pool"].remove(wid)
        p["wonders"].append({"id": wid, "built": False,
                             "card": None})
        _event(g, f"🏛️ {p['name']} drafts {WONDERS[wid]['name']}.")
        if WONDERS[wid].get("chosen") == "conspire":
            _conspire_draw(g, idx, rng)
        elif WONDERS[wid].get("chosen") == "place_cube":
            g["queue"].append({"kind": "place_cube", "actor": idx,
                               "section": None,
                               "why": "Knossos chosen"})
        g["draft_order"] = g["draft_order"][1:]
        if len(g["draft_order"]) == 4:
            g["draft_pool"] = g["draft_rest"][:4]
            g["draft_rest"] = g["draft_rest"][4:]
        if not g["draft_order"]:
            g["current"] = g["first_player"]
            g["flow"] = {"then": "setup_age", "age": 1}
        else:
            g["current"] = g["draft_order"][0]
        _advance(g, rng)
        return None

    # Main turn actions.
    if choice.startswith("trigger_"):
        cid = choice[len("trigger_"):]
        for c in p["conspiracies"]:
            if c["id"] == cid and c["prepared"] and \
                    not c["triggered"]:
                c["triggered"] = True
                g["triggered_this_turn"] = True
                _trigger_conspiracy(g, idx, cid, rng)
                break
        _advance(g, rng)
        return None

    g["flow"] = {"then": "finish_turn"}
    if choice.startswith("activate_"):
        rest = choice[len("activate_"):]
        offering = 0
        if "_off" in rest:
            rest, off = rest.split("_off")
            offering = int(off)
        space_i = int(rest)
        space = g["pantheon_spaces"][space_i]
        base = PANTHEON_COSTS[space_i][idx]
        if space["card"] == "gate":
            base *= 2
        if any(w["id"] == "sanctuary" and w["built"]
               for w in p["wonders"]):
            base = max(0, base - 2)
        if offering:
            p["offerings"].remove(offering)
        _pay(g, idx, max(0, base - offering), 0)
        card = space["card"]
        g["pantheon_spaces"][space_i] = None
        if card == "gate":
            drawn = []
            for myth in MYTHOLOGIES:
                deck = g["divinity_decks"].get(myth, [])
                if deck:
                    drawn.append(deck.pop(0))
            _event(g, f"🚪 {p['name']} activates the Gate!")
            if drawn:
                g["queue"].append({"kind": "divinity_pick",
                                   "actor": idx, "drawn": drawn,
                                   "why": "The Gate"})
        else:
            _activate_divinity(g, idx, card, rng)
        _advance(g, rng)
        return None

    parts = choice.split("_")
    action, r, i = parts[0], int(parts[1]), int(parts[2])
    slot = g["structure"][r][i]
    cid = slot["card"]
    if action == "build":
        total, trade, via_chain = build_cost(g, idx, cid=cid)
        _take_slot(g, r, i)
        _pay(g, idx, total, trade)
        construct_building(g, idx, cid, rng, via_chain=via_chain)
    elif action == "discard":
        _take_slot(g, r, i)
        g["discard"].append(cid)
        gain = _discard_gain(g, idx)
        p["coins"] += gain
        _event(g, f"🪙 {p['name']} discards {card_label(cid)} "
                  f"for {gain} coins.")
    elif action == "wonder":
        wid = "_".join(parts[3:])
        total, trade, _vc = build_cost(g, idx, wonder_id=wid)
        used = _take_slot(g, r, i)
        _pay(g, idx, total, trade)
        construct_wonder(g, idx, wid, used, rng)
    elif action == "prepare":
        _take_slot(g, r, i)
        for c in p["conspiracies"]:
            if not c["prepared"] and not c["triggered"]:
                c["prepared"] = True
                break
        _event(g, f"🕵️ {p['name']} prepares a Conspiracy.")
    _advance(g, rng)
    return None


# ---------------------------------------------------------------- views
def _player_summary(g, idx):
    p = g["players"][idx]
    fixed, choices = production(g, idx)
    prod = "".join(RES_EMOJI[r] * n for r, n in fixed.items() if n)
    prod += "".join("/" + "/".join(RES_EMOJI[r] for r in ch)
                    for ch in choices)
    syms = "".join(SCI_EMOJI[s]
                   for s in sorted(set(science_symbols(g, idx))))
    wonders = " ".join(
        ("✅" if w["built"] is True else
         "🚫" if w["built"] == "removed" else "⬜")
        + WONDERS[w["id"]]["name"].replace("The ", "")
        for w in p["wonders"])
    return (f"<b>{p['name']}</b> 🪙{p['coins']}"
            + (f"+{p['astarte_coins']}✨" if p["astarte_coins"]
               else "")
            + f" ⭐{score_breakdown(g, idx)['total']}"
            + (f"\n  {prod}" if prod else "")
            + (f"  🔬{syms}" if syms else "")
            + (f"\n  🏛️ {wonders}" if wonders else ""))


def render_text(g):
    lines = []
    exp = [n for n, on in (("Pantheon", g["options"]["pantheon"]),
                           ("Agora", g["options"]["agora"])) if on]
    if g["phase"] == "lobby":
        lines.append("🏛️ <b>7 Wonders Duel</b> (2 players)"
                     + (f" + {' + '.join(exp)}" if exp else ""))
        lines.append("Players: " + ", ".join(
            p["name"] for p in g["players"]) + " / 2")
        return "\n".join(lines)
    track = []
    for pos in range(-CAPITAL, CAPITAL + 1):
        track.append("♟️" if pos == g["conflict"] else
                     "🏰" if abs(pos) == CAPITAL else
                     "·" if pos else "◆")
    lines.append(f"🏛️ <b>7 Wonders Duel</b> Age "
                 f"{['I', 'II', 'III'][max(0, g['age'] - 1)]}"
                 + (f" + {' + '.join(exp)}" if exp else ""))
    lines.append("⚔️ " + "".join(track))
    if g["progress_board"]:
        lines.append("🎖️ " + " · ".join(
            PROGRESS[t].split(" — ")[0]
            for t in g["progress_board"]))
    for idx in (0, 1):
        lines.append(_player_summary(g, idx))
    if g["phase"] == "game_end":
        totals = scores(g)
        lines.append(f"🏆 {', '.join(g['winners'])} wins — "
                     f"{g['win_reason']} "
                     f"({totals[0]}–{totals[1]}⭐)")
    elif g["step"] == "draft":
        lines.append("🏛️ Draft: " + " · ".join(
            WONDERS[w]["name"] for w in g["draft_pool"]))
    else:
        avail = [card_label(g["structure"][r][i]["card"])
                 for r, i in _accessible_slots(g)]
        lines.append("🃏 Accessible: " + " · ".join(avail))
    return "\n".join(lines)


def _card_meta(cid):
    d = CARDS[cid]
    return {"name": d["name"], "color": d["color"],
            "age": d["age"], "cost": d["cost"],
            "cost_label": cost_label(d["cost"]),
            "effect": effect_label(cid),
            "label": f"{card_label(cid)} ({cost_label(d['cost'])})"
                     f" {effect_label(cid)}",
            "vp": d.get("vp", 0), "shields": d.get("shields", 0),
            "science": d.get("science"),
            "senator": d.get("senator"),
            "section": d.get("section"),
            "temple": d.get("temple")}


def state_for_player(g, viewer_index):
    """Board snapshot; face-down structure cards, opponent
    Conspiracies and unrevealed Divinities stay hidden."""
    me = viewer_index if viewer_index in (0, 1) else -1
    players = []
    for idx, p in enumerate(g["players"]):
        fixed, choices = production(g, idx)
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "coins": p["coins"],
            "astarte_coins": p["astarte_coins"],
            "city": list(p["city"]),
            "wonders": [{"id": w["id"],
                         "built": w["built"] is True,
                         "removed": w["built"] == "removed",
                         "name": WONDERS[w["id"]]["name"],
                         "cost_label": cost_label(
                             WONDERS[w["id"]]["cost"]),
                         "vp": WONDERS[w["id"]]["vp"]}
                        for w in p["wonders"]],
            "progress": list(p["progress"]),
            "mythology_tokens": list(p["mythology_tokens"]),
            "offerings": list(p["offerings"]),
            "divinities": list(p["divinities"]),
            "conspiracies": [
                {"id": c["id"] if (idx == me or c["triggered"])
                 else None,
                 "label": CONSPIRACIES[c["id"]]
                 if (idx == me or c["triggered"]) else None,
                 "prepared": c["prepared"],
                 "triggered": c["triggered"]}
                for c in p["conspiracies"]],
            "science": sorted(set(science_symbols(g, idx))),
            "production": fixed, "choice_production": choices,
            "cubes": p["cubes"],
            "score": score_breakdown(g, idx)["total"],
            "breakdown": score_breakdown(g, idx),
        })
    structure = []
    for r, row in enumerate(g["structure"]):
        out_row = []
        for i, slot in enumerate(row):
            # The physical card back is public information
            # (Age / Guild / Temple / Senator backs differ).
            _d = CARDS[slot["card"]]
            back = ("senator" if _d.get("senator")
                    else "temple" if _d.get("temple")
                    else "guild" if _d["color"] == "purple"
                    else f"age{_d['age']}")
            out_row.append({
                "card": slot["card"] if slot["face_up"] else None,
                "back": back,
                "face_up": slot["face_up"],
                "taken": slot["taken"],
                "accessible": accessible(g, r, i),
                "token": slot["token"],
            })
        structure.append(out_row)
    pantheon = []
    for s, space in enumerate(g["pantheon_spaces"]):
        if space is None:
            pantheon.append(None)
        elif space["card"] == "gate":
            pantheon.append({"card": "gate", "face_up": True,
                             "costs": list(PANTHEON_COSTS[s])})
        else:
            pantheon.append({
                "card": space["card"] if space["face_up"] else None,
                "myth": DIVINITIES[space["card"]][0],
                "face_up": space["face_up"],
                "label": DIVINITIES[space["card"]][1]
                if space["face_up"] else None,
                "costs": list(PANTHEON_COSTS[s])})
    senate = []
    for i, ch in enumerate(g["senate"]):
        senate.append({
            "section": ch["section"], "vp": ch["vp"],
            "cubes": list(ch["cubes"]),
            "controller": chamber_controller(ch),
            "decrees": [DECREES[d] for d in ch["decrees"]]
            if ch["face_up"] else None,
            "decree_ids": list(ch["decrees"])
            if ch["face_up"] else None,
            "decree_count": len(ch["decrees"]),
            "face_up": ch["face_up"]})
    actor = actor_index(g)
    return {
        "phase": g["phase"], "step": g["step"], "age": g["age"],
        "options": dict(g["options"]), "players": players,
        "structure": structure, "conflict": g["conflict"],
        "minerva": g["minerva"],
        "military_tokens": copy.deepcopy(g["military_tokens"]),
        "progress_board": list(g["progress_board"]),
        "discard": list(g["discard"]),
        "draft_pool": list(g["draft_pool"])
        if g["step"] == "draft" else [],
        "pantheon": pantheon, "senate": senate,
        "actor": actor, "current": g["current"],
        "pending_kind": g["queue"][0]["kind"] if g["queue"]
        else None,
        "pending_why": g["queue"][0].get("why", "")
        if g["queue"] else "",
        "pending_options": pending_options(g),
        "cards": {cid: _card_meta(cid) for cid in CARDS},
        "wonder_meta": {w: {"name": d["name"], "vp": d["vp"],
                            "cost_label": cost_label(d["cost"])}
                        for w, d in WONDERS.items()},
        "progress_meta": PROGRESS,
        "divinity_meta": {d: v[1] for d, v in DIVINITIES.items()},
        "winners": list(g["winners"]),
        "win_reason": g["win_reason"],
        "events": list(g["events"]),
        "scores": scores(g) if len(g["players"]) == 2 else [],
    }


# ---------------------------------------------------------------- NPC
def _npc_value_option(g, idx, oid):
    p = g["players"][idx]
    if oid.startswith("draft_"):
        d = WONDERS[oid[6:]]
        return d["vp"] * 2 + (6 if d.get("again") else 0) \
            + (5 if d.get("choice") else 0) \
            - sum(d["cost"].values())
    if oid.startswith("build_"):
        _a, r, i = oid.split("_")
        cid = g["structure"][int(r)][int(i)]["card"]
        d = CARDS[cid]
        cost = build_cost(g, idx, cid=cid)
        v = d.get("vp", 0) * 3 + d.get("shields", 0) * 4
        v += sum((d.get("produce") or {}).values()) * 3
        v += 3 if d.get("choice") else 0
        v += 4 if d.get("science") else 0
        v += 3 if d.get("senator") else 0
        v += 6 if d.get("temple") else 0
        v += 5 if d.get("guild") else 0
        v -= (cost[0] if cost else 9)
        return v
    if oid.startswith("wonder_"):
        wid = oid.split("_", 3)[3]
        d = WONDERS[wid]
        return 8 + d["vp"] * 3 + (6 if d.get("again") else 0)
    if oid.startswith("discard_"):
        return _discard_gain(g, idx) * 0.8
    if oid.startswith("activate_"):
        return 10
    if oid.startswith("trigger_"):
        return 7
    if oid.startswith("prepare_"):
        return 2
    if oid in ("skip", "done"):
        return 0
    return 3


def _npc_choose(g, rng):
    opts = [o for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    idx = actor_index(g)
    scored = [(_npc_value_option(g, idx, o["id"])
               + rng.random() * 2, o["id"]) for o in opts]
    scored.sort(reverse=True)
    return scored[0][1]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must
    act or the game ends.  on_step (replay ticks) is called
    once before the first NPC decision, then after each, with
    the game as its argument (bot._replay_snapshotter)."""
    rng = rng or random
    steps = 0
    started = False
    while g["phase"] == "play" and steps < 600:
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        choice = _npc_choose(g, rng)
        if choice is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)
        err = apply_action(g, idx, choice, rng=rng)
        if err:
            break
        steps += 1
        if on_step is not None:
            on_step(g)
    return steps


RULES = """🏛️ 7 Wonders Duel (2 players)

Draft 4 Wonders each (1-2-1, then 2-1-2). Over 3 Ages, take
one accessible card from the structure each turn and either:
• 🏗️ construct it (pay resources/coins; missing resources cost
  2🪙 + 1 per matching brown/grey card your opponent has),
• 🪙 discard it for 2🪙 + 1 per yellow card in your city, or
• 🏛️ construct a Wonder with it (only 7 Wonders per game).
Chain symbols build later cards for free. Pairs of identical
scientific symbols earn a Progress token.

Win instantly by ⚔️ military supremacy (Conflict pawn reaches
the opponent capital) or 🔬 scientific supremacy (6 different
symbols); otherwise most ⭐ after Age III (buildings, Wonders,
guilds, Progress, military zone, 1⭐ per 3🪙). The weaker
military player chooses who starts each new Age.

🏛️ Pantheon (lobby toggle): collect Mythology tokens in Age I
to seat Divinities; from Age II, activating one replaces taking
a card. Grand Temples replace Guilds in Age III (5/12/21⭐).
🏛️ Agora (lobby toggle): Senators join the structures — recruit
them for Senate actions, prepare/trigger Conspiracies, control
Chambers for their Decrees and ⭐, or win by political
supremacy (all 6 Chambers)."""
