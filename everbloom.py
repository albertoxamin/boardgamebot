"""Everbloom engine (Nerdvana Games, 2025; BGA beta 2026-12-22).

1-4 players, 3 rounds of Wilderness / Migration / Pollination.
Data from the official rulebook + Rival rulebook (nerdvanagames.com),
the BGA client (release 261204-2111: Rules.js/Reference.js/Factions.js
texts) and the BGA sprite sheets (hybrid/event/bloom/landmark values
read off the cards).  Documented simplifications vs the printed game:
faction is assigned by seat (no draft), habitat theme Day/Night only
(Summer/Winter tile data is not published), landmark themes
First Blossom/Natural Selection/Dueling Divisions, the Rival follows
its action cards with the BGA Normal/Hard reading (Normal passes the
first-player chip, Hard keeps it), and a few optional micro-choices
(Edge of the Forest move, cave bonus pick) resolve automatically.
"""
import random

MIN_PLAYERS = 1
MAX_PLAYERS = 4
BIOMES = ["forest", "desert", "aquatic", "tundra", "jungle"]
FACTIONS = ["Bats", "Bees", "Butterflies", "Hummingbirds", "Lemurs", "Lizards"]
FACTION_EMOJI = {"Bats": "🦇", "Bees": "🐝", "Butterflies": "🦋",
                 "Hummingbirds": "🐦", "Lemurs": "🐒", "Lizards": "🦎"}
BIOME_EMOJI = {"forest": "🌲", "desert": "🏜️", "aquatic": "🌊",
               "tundra": "❄️", "jungle": "🌴", "wild": "🌈"}

# Hybrid ability by card number (Rules.js HYBRIDS table).  Biome is the
# column pair on the sheet: 1,2,11,12.. aquatic; 3,4.. forest; 5,6..
# desert; 7,8.. tundra; 9,10.. jungle.  Cost/nectar pattern per decade
# read off the fronts/backs (nectar == cost, auto cards nectar 2).
_HYBRID_ABILITY = (
    ["twoOnePoint", "twoBloom"] * 5 + ["self", "points"] * 5 +
    ["bloom", "twoGrove"] * 5 + ["points", "nectar"] * 5 +
    ["grove", "threeTwoPoints"] * 5)
_HYBRID_BIOME = ["aquatic", "aquatic", "forest", "forest", "desert",
                 "desert", "tundra", "tundra", "jungle", "jungle"]


def hybrid_card(n):
    decade = (n - 1) // 10
    odd = n % 2 == 1
    if decade == 0:
        cost = 3 if odd else 2
    elif decade == 1:
        cost = 0 if odd else 1          # odd = self-pollinates
    elif decade == 2:
        cost = 1 if odd else 2
    elif decade == 3:
        cost = 3 if odd else 2
    else:
        cost = 2
    nectar = 2 if cost == 0 else cost
    return {"id": n, "kind": "hybrid", "name": f"Hybrid {n}",
            "biome": _HYBRID_BIOME[(n - 1) % 10],
            "biomes": [_HYBRID_BIOME[(n - 1) % 10]],
            "cost": cost, "nectar": nectar,
            "ability": _HYBRID_ABILITY[n - 1], "pollinated": False}


# Events 1-20: name, family, habitat biomes, placement biome, cost, nectar
_EVENTS = [
    ("Snow Blossom", "lone", ["tundra", "forest"], "tundra", 2, 2),
    ("Dune Blossom", "public", ["desert", "jungle"], "desert", 1, 1),
    ("River Blossom", "lone", ["forest", "aquatic"], "forest", 2, 2),
    ("Coral Blossom", "public", ["desert", "aquatic"], "aquatic", 2, 2),
    ("Wild Chameleons", "wildlife", ["wild"], "tundra", 0, 2),
    ("Edge of the Jungle", "adjacent", ["tundra", "jungle"], "jungle", 2, 2),
    ("Edge of the Forest", "adjacent", ["forest", "desert"], "forest", 2, 2),
    ("Edge of the Sea", "adjacent", ["jungle", "aquatic"], "aquatic", 2, 1),
    ("Petals of Anteri", "lone", ["wild"], "desert", 2, 2),
    ("Through Sand", "lone", ["tundra", "desert"], "tundra", 2, 2),
    ("Through Leaves", "public", ["jungle", "tundra"], "jungle", 2, 2),
    ("Through Water", "public", ["aquatic", "jungle", "desert"], "aquatic", 2, 2),
    ("Storm of Snow", "storm", ["tundra", "forest"], "forest", 2, 2),
    ("Storm of Sand", "storm", ["desert", "aquatic"], "desert", 2, 2),
    ("Storm of Rain", "storm", ["forest", "jungle"], "forest", 3, 3),
    ("Storm of Wind", "storm", ["wild"], "jungle", 2, 2),
    ("Frozen Waters", "lone", ["tundra", "aquatic"], "aquatic", 2, 2),
    ("Growing Vines", "lone", ["forest", "jungle"], "jungle", 1, 1),
    ("Sprouting Cacti", "lone", ["desert", "forest"], "desert", 1, 1),
    ("Fresh Water", "lone", ["aquatic", "tundra"], "tundra", 1, 1),
]


def event_card(n):
    name, family, biomes, place, cost, nectar = _EVENTS[n - 1]
    return {"id": 100 + n, "kind": "event", "name": name, "family": family,
            "biome": biomes[0], "biomes": list(biomes), "place": place,
            "cost": cost, "nectar": nectar, "ability": family,
            "pollinated": False}


def wildlife_card(n):
    return {"id": 200 + n, "kind": "wildlife", "name": "Wildlife",
            "biome": "wild", "biomes": ["wild"], "cost": 0, "nectar": 2,
            "ability": "self", "pollinated": False}


# Bloom objectives 1-25: (phase, roses, text)
BLOOM = [
    ("I", 1, "Two chips at the same landmark"),
    ("I", 1, "A chip at a Wildlife landmark"),
    ("I", 1, "A chip at the highest numbered landmark"),
    ("I", 1, "A chip at the lowest numbered landmark"),
    ("I", 1, "A chip at three different landmarks"),
    ("I", 1, "A pollinator on at least 4 different cards"),
    ("I", 2, "Exactly two pollinators on an Aquatic card"),
    ("I", 2, "Exactly two pollinators on a Desert card"),
    ("I", 2, "Exactly two pollinators on a Forest card"),
    ("I", 2, "Exactly two pollinators on a Jungle card"),
    ("I", 2, "Exactly two pollinators on a Tundra card"),
    ("II", 1, "Unpollinated Aquatic card in your habitat"),
    ("II", 1, "Unpollinated Desert card in your habitat"),
    ("II", 1, "Unpollinated Forest card in your habitat"),
    ("II", 1, "Unpollinated Jungle card in your habitat"),
    ("II", 1, "Unpollinated Tundra card in your habitat"),
    ("II", 2, "Unpollinated event card in your habitat"),
    ("III", 1, "At least four pollinators in a single grove"),
    ("III", 2, "At least two pollinators in two groves"),
    ("III", 2, "A pollinator in at least three groves"),
    ("III", 2, "Pollinate an Aquatic card"),
    ("III", 2, "Pollinate a Desert card"),
    ("III", 2, "Pollinate a Forest card"),
    ("III", 2, "Pollinate a Tundra card"),
    ("III", 2, "Pollinate a Jungle card"),
]

LANDMARK_TEXT = {
    1: ("If 2: +1 pollinator", "If 3/4/5: −1 pollinator"),
    3: ("No 1/2", "No 4/5"),
    5: ("No 3s", "3s only"),
    7: ("If lowest: bloom", "If highest: bloom"),
    9: ("3/4/5 only", "1/2 only"),
    11: ("Send to one card", "Distribute evenly"),
    13: ("If 2: bloom", "If 3: bloom"),
    15: ("Max 3 chips", "Max 2 chips"),
    17: ("±1 of top chip", "±2 of top chip"),
    19: ("Cannot match top", "Must match top"),
    21: ("Must match round", "Cannot match round"),
    23: ("If 4/5: grove pollinator", "If 2: nectar card"),
    25: ("2/3 only", "1/4/5 only"),
    27: ("Lowest chip only", "Highest chip only"),
    29: ("If 3: grove pollinator", "If 2: grove pollinator"),
}
THEMES = {"first": [1, 9, 11, 13, 21, 29],
          "natural": [3, 5, 11, 17, 19, 21],
          "duel": [1, 9, 15, 23, 25, 29]}
THEME_EXTRA_4P = {"first": 3, "natural": 27, "duel": 3}

# Bloom track: nectar draw spaces / point leaves (bloom board art).
BLOOM_NECTAR = {5, 10, 15, 20, 24}
BLOOM_POINTS = [(25, 12), (23, 10), (22, 9), (21, 8), (19, 7), (17, 6),
                (14, 5), (11, 4), (8, 3), (6, 2), (3, 1)]

# Rival action cards 0-17: (landmark pos, card space clockwise 1-6,
# faction icons, hard-only?, action)
RIVAL_CARDS = [
    ("W", 1, ["Bats", "Bees", "Lemurs"], True, "bloom:2"),
    ("T", 2, ["Lizards", "Bats", "Bees"], False, "west"),
    ("E", 3, ["Hummingbirds", "Lemurs", "Butterflies"], True, "nectar"),
    ("B", 4, ["Bats", "Butterflies", "Hummingbirds"], False, "bloom:1"),
    ("ML", 6, ["Bees", "Hummingbirds", "Lemurs"], False, "freeze"),
    ("MR", 5, ["Butterflies", "Lizards", "Bats"], True, "frozen:nectar"),
    ("W", 6, ["Bats", "Hummingbirds", "Lizards"], False, "pollinator"),
    ("T", 1, ["Hummingbirds", "Lemurs", "Bees"], True, "west"),
    ("E", 4, ["Bees", "Lizards", "Butterflies"], True, "frozen:pollinator"),
    ("B", 5, ["Hummingbirds", "Bees", "Lemurs"], False, "bloom:1"),
    ("ML", 2, ["Lizards", "Lemurs", "Hummingbirds"], True, "east"),
    ("MR", 3, ["Bats", "Lemurs", "Lizards"], True, "bloom:2"),
    ("W", 6, ["Butterflies", "Lizards", "Bats"], False, "bloom:1"),
    ("T", 3, ["Bees", "Butterflies", "Hummingbirds"], True, "nectar"),
    ("E", 4, ["Butterflies", "Bats", "Bees"], False, "freeze"),
    ("B", 5, ["Lizards", "Lemurs", "Butterflies"], False, "pollinator"),
    ("ML", 1, ["Bats", "Butterflies", "Lemurs"], True, "frozen:bloom:2"),
    ("MR", 2, ["Hummingbirds", "Bees", "Lizards"], False, "east"),
]

RULES = (
    "🌸 <b>Everbloom</b> (1-4 players, 3 rounds)\n"
    "Lead a pollinating faction. Each round: <b>Wilderness</b> — take turns "
    "placing chips 1-4 (Lizards 5) at landmarks and sending that many "
    "pollinators to adjacent hybrid cards; <b>Migration</b> — most "
    "pollinators wins the card into your habitat (ties: fewest habitat "
    "cards, fewest points, earliest in turn order), losers' pollinators go "
    "to the matching grove; <b>Pollination</b> — take all your pollinators "
    "from one grove and spend them to pollinate habitat cards for nectar. "
    "Complete bloom objectives to climb the bloom track. Final scoring: "
    "nectar per biome (1st 1/nectar, 2nd 1/2, others 1/3), bloom track "
    "points, −5 per biome without a habitat tile.\n"
    "Lobby options: /everbloom_rival (off/Normal/Hard — solo always plays "
    "the Rival), /everbloom_habitat (Day/Night tiles), /everbloom_theme "
    "(landmark theme). Factions are assigned by seat.\n"
    "Commands: /everbloom_join, /everbloom_join_npc, /everbloom_start, "
    "/everbloom_act &lt;id&gt;, /everbloom_cancel, /everbloom_rematch. "
    "The Mini App board is the easiest way to play."
)


def _rng(rng):
    return rng or random.Random()


def new_player(user_id, name):
    return {"user_id": int(user_id), "name": name, "faction": None,
            "score": 0, "bloom": 1, "supply": 23,
            "groves": {b: 0 for b in BIOMES},
            "habitat": {b: [] for b in BIOMES}, "tiles": {},
            "tiles_left": ["A", "B", "C", "D", "E"],
            "nectar_cards": [], "chips_left": [1, 2, 3, 4],
            "cave": 0, "rival": False}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id, "phase": "lobby",
            "players": [new_player(creator_id, creator_name)],
            "rival": "off", "habitat": "day", "theme": "first",
            "round": 0, "actor": None, "events": [], "winner_id": None}


def toggle_option(g, key):
    if g["phase"] != "lobby":
        return "options can only change in the lobby"
    cycles = {"rival": ["off", "normal", "hard"],
              "habitat": ["day", "night"],
              "theme": ["first", "natural", "duel"]}
    if key not in cycles:
        return "unknown option"
    opts = cycles[key]
    g[key] = opts[(opts.index(g.get(key, opts[0])) + 1) % len(opts)]
    return None


def _chips_for(faction):
    return [1, 2, 3, 5] if faction == "Lizards" else [1, 2, 3, 4]


def _layout(nplayers):
    """Card spaces (clockwise) and landmark positions + adjacency."""
    if nplayers >= 4:
        spaces = ["N1", "N2", "N3", "N4", "S4", "S3", "S2", "S1"]
        landmarks = ["T", "W", "ML", "C", "MR", "E", "B"]
        adj = {"T": spaces[:4], "B": spaces[4:], "W": ["N1", "S1"],
               "E": ["N4", "S4"], "ML": ["N1", "N2", "S1", "S2"],
               "C": ["N2", "N3", "S2", "S3"],
               "MR": ["N3", "N4", "S3", "S4"]}
    else:
        spaces = ["N1", "N2", "N3", "S3", "S2", "S1"]
        landmarks = ["T", "W", "ML", "MR", "E", "B"]
        adj = {"T": ["N1", "N2", "N3"], "B": ["S1", "S2", "S3"],
               "W": ["N1", "S1"], "E": ["N3", "S3"],
               "ML": ["N1", "N2", "S1", "S2"],
               "MR": ["N2", "N3", "S2", "S3"]}
    return spaces, landmarks, adj


def start_game(g, rng=None):
    rng = _rng(rng)
    if g["phase"] != "lobby":
        return "already started"
    humans = [p for p in g["players"] if not p.get("npc")]
    if not g["players"]:
        return "no players"
    # Solo always plays the Rival; 2P may add it as a third faction.
    if (len(humans) == 1 and len(g["players"]) == 1) or (
            g.get("rival") in ("normal", "hard") and len(g["players"]) == 2
            and not any(p.get("rival") for p in g["players"])):
        if g.get("rival") == "off":
            g["rival"] = "normal"
        rival = new_player(-9000, "🤖 Rival")
        rival["npc"] = True
        rival["rival"] = True
        g["players"].append(rival)
    if len(g["players"]) > MAX_PLAYERS:
        return "too many players"
    for i, p in enumerate(g["players"]):
        p["faction"] = FACTIONS[i % len(FACTIONS)]
        p["chips_left"] = _chips_for(p["faction"])
    n = len(g["players"])
    spaces, landmarks, adj = _layout(n)
    g["adj"] = adj
    tiles = list(THEMES[g.get("theme", "first")])
    if n >= 4:
        tiles.append(THEME_EXTRA_4P[g.get("theme", "first")])
    rng.shuffle(tiles)
    g["landmarks"] = [{"pos": pos, "id": tiles[i], "side": "a", "chips": [],
                       "frozen": False, "beehive": False,
                       "wildlife": pos in ("W", "E")}
                      for i, pos in enumerate(landmarks)]
    # Hybrid stacks: one biome deck per space (3 cards), one empty space.
    decks = {}
    for biome in BIOMES:
        cards = [c for c in range(1, 51)
                 if _HYBRID_BIOME[(c - 1) % 10] == biome]
        rng.shuffle(cards)
        decks[biome] = cards[:3]
    stacks = [decks[b] for b in
              ["aquatic", "forest", "desert", "tundra", "jungle"]]
    if n >= 4:
        extra = [decks[b].pop() if len(decks[b]) > 2 else None
                 for b in decks]
        stacks.append([c for c in extra if c][:3])
        stacks.append([c for c in extra if c][3:][:3] or
                      [rng.choice(range(1, 51))])
    rng.shuffle(stacks)
    g["spaces"] = []
    for i, pos in enumerate(spaces):
        stack = stacks[i] if i < len(stacks) else []
        g["spaces"].append({"pos": pos, "stack": list(stack),
                            "card": None, "pollinators": {}})
    events = list(range(1, 21))
    rng.shuffle(events)
    g["event_deck"] = events[:3]
    g["wildlife_deck"] = [1, 2, 3, 4, 5]
    bloom = list(range(1, 26))
    rng.shuffle(bloom)
    g["bloom_deck"] = bloom
    g["bloom_cards"] = []
    nectar = []
    for biome in BIOMES:
        nectar += [{"biome": biome, "nectar": v}
                   for v in (1, 1, 2, 2, 3, 3, 4)]
    rng.shuffle(nectar)
    g["nectar_deck"] = nectar
    rival_cards = list(range(18))
    rng.shuffle(rival_cards)
    g["rival_deck"] = rival_cards
    g["first_player"] = next(
        (i for i, p in enumerate(g["players"]) if p.get("rival")), 0)
    if not any(p.get("rival") for p in g["players"]):
        g["first_player"] = rng.randrange(n)
    g["round"] = 0
    # Setup: nectar draft (draw 3, keep 2, discard 1 -> grove).
    for p in g["players"]:
        if p.get("rival"):
            p["nectar_cards"] = [g["nectar_deck"].pop(),
                                 g["nectar_deck"].pop()]
            disc = g["nectar_deck"].pop()
            p["groves"][disc["biome"]] += 3
            p["supply"] -= 3
            p["draft"] = []
        else:
            p["draft"] = [g["nectar_deck"].pop() for _ in range(3)]
    g["phase"] = "setup"
    g["actor"] = _next_drafter(g)
    g["events"] = ["🌸 Everbloom begins — discard a nectar card."]
    if g["actor"] is None:
        _start_round(g, rng)
    return None


def _next_drafter(g):
    for i, p in enumerate(g["players"]):
        if p.get("draft"):
            return i
    return None


def current_player(g):
    if g.get("phase") in ("lobby", "game_end"):
        return None
    actor = g.get("actor")
    if actor is None or not (0 <= actor < len(g["players"])):
        return None
    return g["players"][actor]


def actor_index(g):
    p = current_player(g)
    return g["players"].index(p) if p is not None else None


def _log(g, text):
    g.setdefault("events", []).append(text)
    g["events"] = g["events"][-30:]


def _draw_nectar(g, p):
    if g["nectar_deck"]:
        p["nectar_cards"].append(g["nectar_deck"].pop())


def _bloom_advance(g, seat, steps):
    p = g["players"][seat]
    for _ in range(steps):
        if p["bloom"] < 25:
            p["bloom"] += 1
            if p["bloom"] in BLOOM_NECTAR:
                _draw_nectar(g, p)


def bloom_points(p):
    for space, pts in BLOOM_POINTS:
        if p["bloom"] >= space:
            return pts
    return 0


def _start_round(g, rng):
    rng = _rng(rng)
    g["round"] += 1
    # Reveal top card of each stack; event displaces matching biome.
    for sp in g["spaces"]:
        sp["pollinators"] = {}
        sp["card"] = hybrid_card(sp["stack"].pop()) if sp["stack"] else None
    if g["event_deck"]:
        ev = event_card(g["event_deck"].pop())
        empty = next((sp for sp in g["spaces"] if sp["card"] is None), None)
        match = next((sp for sp in g["spaces"] if sp["card"]
                      and sp["card"]["biome"] == ev["place"]), None)
        if empty is not None and match is not None:
            empty["card"] = match["card"]
            match["card"] = ev
            _log(g, f"🌩️ Event: {ev['name']}")
    g["bloom_cards"] = [g["bloom_deck"].pop()
                        for _ in range(min(3, len(g["bloom_deck"])))]
    for lm in g["landmarks"]:
        lm["chips"] = []
        lm["frozen"] = False
        lm["beehive"] = False
    for i, p in enumerate(g["players"]):
        p["chips_left"] = _chips_for(p["faction"])
        p["fp_chip"] = (i == g["first_player"])
        p["bloom_claimed"] = []
        if p["faction"] == "Bees":
            top = next(lm for lm in g["landmarks"] if lm["pos"] == "T")
            top["beehive"] = True
    g["phase"] = "wilderness"
    g["sub"] = "place"
    g["pool"] = 0
    g["turn_seat"] = g["first_player"]
    g["actor"] = _next_wilderness_actor(g, g["first_player"])
    _log(g, f"🌸 Round {g['round']} — Wilderness.")


def _order(g):
    n = len(g["players"])
    return [(g["first_player"] + k) % n for k in range(n)]


def _has_chip(g, seat):
    p = g["players"][seat]
    if p["chips_left"]:
        return True
    # First-player chip only once every faction chip is placed.
    return bool(p.get("fp_chip")) and all(
        not q["chips_left"] for q in g["players"])


def _next_wilderness_actor(g, start):
    n = len(g["players"])
    for k in range(n):
        seat = (start + k) % n
        if _has_chip(g, seat):
            return seat
    return None


def _landmark(g, pos):
    return next(lm for lm in g["landmarks"] if lm["pos"] == pos)


def _space(g, pos):
    return next(sp for sp in g["spaces"] if sp["pos"] == pos)


def _adjacent_spaces(g, seat, lm_pos):
    spaces = list(g["adj"][lm_pos])
    p = g["players"][seat]
    # Lemurs: first chip at a wildlife landmark touches both wildlife.
    if p["faction"] == "Lemurs" and lm_pos in ("W", "E") and not any(
            c["seat"] == seat for lm in g["landmarks"] if lm["wildlife"]
            for c in lm["chips"][:-0] if False):
        placed_wild = sum(1 for lm in g["landmarks"] if lm["wildlife"]
                          for c in lm["chips"] if c["seat"] == seat)
        if placed_wild <= 1:
            for other in ("W", "E"):
                for sp in g["adj"][other]:
                    if sp not in spaces:
                        spaces.append(sp)
    return spaces


def _landmark_legal(g, seat, chip, lm):
    """Restriction check (bonuses handled in _place_chip)."""
    p = g["players"][seat]
    if lm["frozen"]:
        return False
    if lm["beehive"] and p["faction"] != "Bees" and lm["chips"]:
        if chip != lm["chips"][-1]["value"]:
            return False
    if p["faction"] == "Hummingbirds" and chip == 2:
        return True
    nid, side = lm["id"], lm["side"]
    top = lm["chips"][-1]["value"] if lm["chips"] else None
    if nid == 3:
        return chip not in ((1, 2) if side == "a" else (4, 5))
    if nid == 5:
        return chip != 3 if side == "a" else chip == 3
    if nid == 9:
        return chip in ((3, 4, 5) if side == "a" else (1, 2))
    if nid == 15:
        return len(lm["chips"]) < (3 if side == "a" else 2)
    if nid == 17 and top is not None:
        return abs(chip - top) == (1 if side == "a" else 2)
    if nid == 19 and top is not None:
        return chip != top if side == "a" else chip == top
    if nid == 21:
        return (chip == g["round"]) if side == "a" else (chip != g["round"])
    if nid == 25:
        return chip in ((2, 3) if side == "a" else (1, 4, 5))
    if nid == 27 and p["chips_left"]:
        return chip == (min(p["chips_left"]) if side == "a"
                        else max(p["chips_left"]))
    return True


def _storm_restriction(g, seat, lm_pos):
    """Storm of Snow/Rain first-chip adjacency. True if placement barred."""
    p = g["players"][seat]
    if len(p["chips_left"]) < len(_chips_for(p["faction"])):
        return False  # not first chip
    for sp in g["spaces"]:
        card = sp["card"]
        if not card or card["kind"] != "event":
            continue
        adjacent = sp["pos"] in g["adj"][lm_pos]
        if card["name"] == "Storm of Snow" and not adjacent:
            # barred only if some adjacent landmark is legal for a chip
            if any(_landmark_legal(g, seat, c, _landmark(g, pos))
                   for c in p["chips_left"] for pos in g["adj"]
                   if sp["pos"] in g["adj"][pos]):
                return True
        if card["name"] == "Storm of Rain" and adjacent:
            if any(_landmark_legal(g, seat, c, _landmark(g, pos))
                   for c in p["chips_left"] for pos in g["adj"]
                   if sp["pos"] not in g["adj"][pos]):
                return True
    return False


def _legal_placements(g, seat):
    p = g["players"][seat]
    chips = list(p["chips_left"])
    if not chips and p.get("fp_chip") and _has_chip(g, seat):
        chips = [1]
    out = []
    for chip in chips:
        for lm in g["landmarks"]:
            if _landmark_legal(g, seat, chip, lm) and not \
                    _storm_restriction(g, seat, lm["pos"]):
                out.append((chip, lm["pos"]))
    return out


def _pool_for(g, seat, chip, lm):
    pool = chip
    if lm["id"] == 1:
        if lm["side"] == "a" and chip == 2:
            pool += 1
        if lm["side"] == "b" and chip >= 3:
            pool -= 1
    return max(0, pool)


def _place_chip(g, seat, chip, lm_pos, rng):
    p = g["players"][seat]
    lm = _landmark(g, lm_pos)
    is_fp = chip not in p["chips_left"]
    if is_fp:
        p["fp_chip"] = False
    else:
        p["chips_left"].remove(chip)
    beneath = lm["chips"][-1]["value"] if lm["chips"] else None
    lm["chips"].append({"seat": seat, "value": chip})
    # Landmark bonuses.
    if lm["id"] == 7:
        vals = [c["value"] for c in lm["chips"]]
        if (lm["side"] == "a" and chip == min(vals)) or \
                (lm["side"] == "b" and chip == max(vals)):
            _bloom_advance(g, seat, 1)
    if lm["id"] == 13 and chip == (2 if lm["side"] == "a" else 3):
        _bloom_advance(g, seat, 1)
    if lm["id"] == 23:
        if lm["side"] == "a" and chip >= 4:
            p["groves"][max(BIOMES, key=lambda b: p["groves"][b])] += 1
        if lm["side"] == "b" and chip == 2:
            _draw_nectar(g, p)
    if lm["id"] == 29 and chip == (3 if lm["side"] == "a" else 2):
        p["groves"][max(BIOMES, key=lambda b: p["groves"][b])] += 1
    if p["faction"] == "Bats" and beneath is not None and chip > beneath:
        p["cave"] = min(4, p.get("cave", 0) + 1)
    if p["faction"] == "Butterflies" and chip == 4:
        _butterfly_move(g, seat)
    # Edge of the Sea: adjacent, none there -> move one from a grove.
    for sp in g["spaces"]:
        if sp["card"] and sp["card"]["name"] == "Edge of the Sea" \
                and sp["pos"] in g["adj"][lm_pos] \
                and not sp["pollinators"].get(str(seat)):
            grove = max(BIOMES, key=lambda b: p["groves"][b])
            if p["groves"][grove] > 0:
                p["groves"][grove] -= 1
                sp["pollinators"][str(seat)] = 1
    g["pool"] = _pool_for(g, seat, chip, lm)
    g["pool_lm"] = lm_pos
    g["pool_sent"] = {}
    g["sub"] = "distribute"
    g["actor"] = seat
    _log(g, f"{FACTION_EMOJI.get(p['faction'], '')} {p['name']} placed "
            f"chip {chip} at landmark {lm['id']}{lm['side']}.")
    if g["pool"] == 0:
        _finish_wilderness_turn(g, rng)


def _butterfly_move(g, seat):
    # Move one own pollinator from the card where most behind to the
    # card where closest to winning (automatic optional move).
    best = None
    for sp in g["spaces"]:
        mine = sp["pollinators"].get(str(seat), 0)
        if mine:
            rival = max([v for k, v in sp["pollinators"].items()
                         if k != str(seat)] or [0])
            if best is None or mine - rival < best[0]:
                best = (mine - rival, sp)
    if not best:
        return
    src = best[1]
    dst = None
    for sp in g["spaces"]:
        if sp is src or not sp["card"]:
            continue
        mine = sp["pollinators"].get(str(seat), 0)
        rival = max([v for k, v in sp["pollinators"].items()
                     if k != str(seat)] or [0])
        if dst is None or rival - mine < dst[0]:
            dst = (rival - mine, sp)
    if dst:
        src["pollinators"][str(seat)] -= 1
        if not src["pollinators"][str(seat)]:
            del src["pollinators"][str(seat)]
        dst[1]["pollinators"][str(seat)] = \
            dst[1]["pollinators"].get(str(seat), 0) + 1


def _finish_wilderness_turn(g, rng):
    seat = g["actor"]
    nxt = _next_wilderness_actor(g, seat + 1)
    if nxt is None:
        _check_bloom(g, "I")
        _start_migration(g, rng)
    else:
        g["sub"] = "place"
        g["actor"] = nxt


def _distribute_options(g, seat):
    lm = _landmark(g, g["pool_lm"])
    spaces = [pos for pos in _adjacent_spaces(g, seat, g["pool_lm"])
              if _space(g, pos)["card"]]
    sent = g.get("pool_sent", {})
    if lm["id"] == 11 and lm["side"] == "a" and sent:
        spaces = [pos for pos in spaces if pos in sent]
    if lm["id"] == 11 and lm["side"] == "b" and sent:
        low = min(sent.get(pos, 0) for pos in spaces) if spaces else 0
        spaces = [pos for pos in spaces if sent.get(pos, 0) == low]
    out = []
    for pos in spaces:
        card = _space(g, pos)["card"]
        if card["name"] == "Storm of Sand" and sent.get(pos, 0) >= 2:
            continue
        out.append(pos)
    # Edge of the Jungle: must send at least one there if adjacent.
    for pos in spaces:
        card = _space(g, pos)["card"]
        if card["name"] == "Edge of the Jungle" and not sent.get(pos) \
                and g["pool"] == 1:
            return [pos]
    return out


def _habitat_count(p):
    return sum(len(v) for v in p["habitat"].values())


def _tiebreak_key(g, seat):
    order = _order(g)
    return (_habitat_count(g["players"][seat]),
            g["players"][seat]["score"], order.index(seat))


def _winner_of(g, counts):
    """counts {seat: n} -> winning seat or None."""
    contenders = [s for s, n in counts.items() if n > 0]
    if not contenders:
        return None
    top = max(counts[s] for s in contenders)
    tied = [s for s in contenders if counts[s] == top]
    return min(tied, key=lambda s: _tiebreak_key(g, s))


def _check_bloom(g, phase):
    for seat, p in enumerate(g["players"]):
        if p.get("rival"):
            continue
        for bid in list(g.get("bloom_cards", [])):
            if bid in p.get("bloom_claimed", []):
                continue
            ph, roses, _text = BLOOM[bid - 1]
            if ph == phase and _bloom_met(g, seat, bid):
                p["bloom_claimed"].append(bid)
                _bloom_advance(g, seat, roses)
                _log(g, f"🌸 {p['name']} completed a bloom (+{roses}).")


def _bloom_met(g, seat, bid):
    p = g["players"][seat]
    my_chips = [(lm, c) for lm in g["landmarks"] for c in lm["chips"]
                if c["seat"] == seat]
    if bid == 1:
        return any(sum(1 for c in lm["chips"] if c["seat"] == seat) >= 2
                   for lm in g["landmarks"])
    if bid == 2:
        return any(lm["wildlife"] for lm, _c in my_chips)
    if bid == 3:
        return bool(my_chips) and max(lm["id"] for lm, _c in my_chips) == \
            max(lm["id"] for lm in g["landmarks"])
    if bid == 4:
        return bool(my_chips) and min(lm["id"] for lm, _c in my_chips) == \
            min(lm["id"] for lm in g["landmarks"])
    if bid == 5:
        return len({lm["pos"] for lm, _c in my_chips}) >= 3
    if bid == 6:
        return sum(1 for sp in g["spaces"]
                   if sp["pollinators"].get(str(seat))) >= 4
    if 7 <= bid <= 11:
        biome = ["aquatic", "desert", "forest", "jungle", "tundra"][bid - 7]
        return any(sp["card"] and biome in sp["card"]["biomes"]
                   and sp["pollinators"].get(str(seat)) == 2
                   for sp in g["spaces"])
    if 12 <= bid <= 16:
        biome = ["aquatic", "desert", "forest", "jungle", "tundra"][bid - 12]
        return any(not c["pollinated"] for c in p["habitat"][biome])
    if bid == 17:
        return any(not c["pollinated"] and c["kind"] == "event"
                   for cards in p["habitat"].values() for c in cards)
    if bid == 18:
        return max(p["groves"].values() or [0]) >= 4
    if bid == 19:
        return sum(1 for v in p["groves"].values() if v >= 2) >= 2
    if bid == 20:
        return sum(1 for v in p["groves"].values() if v >= 1) >= 3
    if 21 <= bid <= 25:
        biome = ["aquatic", "desert", "forest", "tundra", "jungle"][bid - 21]
        return any(c["pollinated"] and c.get("just_pollinated")
                   for c in p["habitat"][biome])
    return False


def _start_migration(g, rng):
    g["phase"] = "migration"
    top = [sp["pos"] for sp in g["spaces"] if sp["pos"].startswith("N")]
    bottom = [sp["pos"] for sp in g["spaces"] if sp["pos"].startswith("S")]
    g["mig_queue"] = ["W"] + top + ["E"] + bottom
    g["wildlife_taken"] = None
    _advance_migration(g, rng)


def _advance_migration(g, rng):
    while g["mig_queue"]:
        step = g["mig_queue"].pop(0)
        if step in ("W", "E"):
            if _resolve_wildlife(g, step, rng):
                return  # waiting on a choice
        else:
            if _resolve_space(g, step, rng):
                return
    # Bats cave bonus (automatic best pick).
    for seat, p in enumerate(g["players"]):
        if p["faction"] == "Bats":
            bonus = ["grove", "bloom", "nectar", "points", "wildlife"][
                min(p.get("cave", 0), 4)]
            if bonus == "grove":
                p["groves"][max(BIOMES, key=lambda b: p["groves"][b])] += 1
            elif bonus == "bloom":
                _bloom_advance(g, seat, 1)
            elif bonus == "nectar":
                _draw_nectar(g, p)
            elif bonus == "points":
                p["score"] += 5
            elif bonus == "wildlife" and g["wildlife_deck"]:
                biome = min(BIOMES, key=lambda b: len(p["habitat"][b]))
                p["habitat"][biome].append(
                    wildlife_card(g["wildlife_deck"].pop()))
    _check_bloom(g, "II")
    _start_pollination(g, rng)


def _resolve_wildlife(g, pos, rng):
    lm = _landmark(g, pos)
    totals = {}
    for c in lm["chips"]:
        totals[c["seat"]] = totals.get(c["seat"], 0) + c["value"]
    winner = _winner_of(g, totals)
    if winner is None:
        return False
    remaining = [b for b in ("card", "bloom")
                 if b != g.get("wildlife_taken")]
    if pos == "E" and g.get("wildlife_taken"):
        choice = remaining[0]
        _grant_wildlife(g, winner, choice, rng)
        return False
    if g["players"][winner].get("rival"):
        _grant_wildlife(g, winner, "bloom", rng)
        g["wildlife_taken"] = "bloom"
        return False
    if g["players"][winner].get("npc"):
        choice = "card" if g["wildlife_deck"] else "bloom"
        _grant_wildlife(g, winner, choice, rng)
        g["wildlife_taken"] = choice
        return False
    g["sub"] = "wildlife"
    g["actor"] = winner
    g["choice_pos"] = pos
    return True


def _grant_wildlife(g, seat, choice, rng):
    p = g["players"][seat]
    if choice == "card" and g["wildlife_deck"]:
        biome = min(BIOMES, key=lambda b: len(p["habitat"][b]))
        if p.get("rival"):
            biome = next((b for b in BIOMES
                          if not any(c["kind"] == "wildlife"
                                     for c in p["habitat"][b])), biome)
        p["habitat"][biome].append(wildlife_card(g["wildlife_deck"].pop()))
        _log(g, f"🐾 {p['name']} took a wildlife card ({biome}).")
    else:
        _bloom_advance(g, seat, 2)
        _log(g, f"🌸 {p['name']} advanced twice on the bloom track.")


def _resolve_space(g, pos, rng):
    sp = _space(g, pos)
    card = sp["card"]
    if not card:
        return False
    counts = {int(k): v for k, v in sp["pollinators"].items() if v > 0}
    winner = _winner_of(g, counts)
    _public_ability(g, sp, card, counts, winner)
    if winner is None:
        sp["card"] = None
        sp["pollinators"] = {}
        return False
    # Losers' pollinators to the matching grove.
    for seat, n in counts.items():
        if seat == winner:
            continue
        biomes = [b for b in card["biomes"] if b != "wild"] or BIOMES
        grove = max(biomes, key=lambda b: g["players"][seat]["groves"][b]) \
            if g["players"][seat].get("rival") else biomes[0]
        g["players"][seat]["groves"][grove] += n
    g["players"][winner]["supply"] += counts[winner]
    sp["pollinators"] = {}
    sp["card"] = None
    biomes = [b for b in card["biomes"] if b != "wild"]
    if not biomes:
        biomes = list(BIOMES)
    g["pending_card"] = {"card": card, "winner": winner,
                         "won_with": counts[winner], "biomes": biomes}
    if len(biomes) > 1 and not g["players"][winner].get("npc"):
        g["sub"] = "biome"
        g["actor"] = winner
        return True
    biome = min(biomes, key=lambda b: len(
        g["players"][winner]["habitat"][b]))
    return _place_in_habitat(g, biome, rng)


def _place_in_habitat(g, biome, rng):
    pend = g.pop("pending_card")
    card, winner, won_with = pend["card"], pend["winner"], pend["won_with"]
    p = g["players"][winner]
    first_in_biome = not p["habitat"][biome]
    p["habitat"][biome].append(card)
    _lone_ability(g, winner, card, biome)
    if first_in_biome and card["kind"] != "wildlife":
        if p.get("npc") or p.get("rival"):
            letter = max(p["tiles_left"],
                         key=lambda t: _tile_points(g, winner, t, card,
                                                    biome, won_with))
            _apply_tile(g, winner, biome, letter, card, won_with)
            return False
        g["pending_tile"] = {"biome": biome, "card": card,
                             "won_with": won_with, "winner": winner}
        g["sub"] = "tile"
        g["actor"] = winner
        return True
    if biome in p["tiles"]:
        p["score"] += _tile_points(g, winner, p["tiles"][biome], card,
                                   biome, won_with)
    return False


def _apply_tile(g, seat, biome, letter, card, won_with):
    p = g["players"][seat]
    if letter in p["tiles_left"]:
        p["tiles_left"].remove(letter)
    p["tiles"][biome] = letter
    pts = _tile_points(g, seat, letter, card, biome, won_with)
    p["score"] += pts
    _log(g, f"🏡 {p['name']} placed habitat tile {letter} in {biome} "
            f"(+{pts}).")


def _tile_points(g, seat, letter, card, biome, won_with):
    p = g["players"][seat]
    night = g.get("habitat") == "night"
    if letter == "A":
        return bloom_points(p) if night else 5
    if letter == "B":
        if night:
            return 2 * sum(1 for v in p["groves"].values() if v > 0)
        top = max(p["groves"].values() or [0])
        return 6 if top >= 4 else 2 if top >= 2 else 0
    if letter == "C":
        n = 0
        for lm in g["landmarks"]:
            mine = [i for i, c in enumerate(lm["chips"])
                    if c["seat"] == seat]
            if mine and ((night and mine[-1] == len(lm["chips"]) - 1)
                         or (not night and mine[0] == 0)):
                n += 1
        return 2 * n
    if letter == "D":
        return max(0, 9 - won_with) if night else won_with
    if letter == "E":
        if night:
            return {0: 0, 1: 2, 2: 4, 3: 7}.get(card["cost"], 0)
        return sum(1 for b in BIOMES if p["habitat"][b])
    return 0


def _public_ability(g, sp, card, counts, winner):
    ability = card.get("ability")
    for seat, n in counts.items():
        p = g["players"][seat]
        if ability == "twoOnePoint" and n >= 2:
            p["score"] += 1
        elif ability == "twoBloom" and n >= 2:
            _bloom_advance(g, seat, 1)
        elif ability == "twoGrove" and n >= 2:
            p["groves"][card["biome"]] += 1
        elif ability == "threeTwoPoints" and n >= 3:
            p["score"] += 2
    if card["kind"] != "event":
        return
    name = card["name"]
    if name == "Dune Blossom" and counts:
        seat = min(counts, key=lambda s: g["players"][s]["bloom"])
        _bloom_advance(g, seat, 2)
    elif name == "Coral Blossom" and counts:
        seat = min(counts, key=lambda s: g["players"][s]["score"])
        g["players"][seat]["score"] += 3
    elif name in ("Through Leaves", "Through Water"):
        gain = 1 if name == "Through Leaves" else 2
        for seat in counts:
            if seat != winner:
                p = g["players"][seat]
                p["groves"][max(BIOMES, key=lambda b: p["groves"][b])] += gain


def _lone_ability(g, seat, card, biome):
    p = g["players"][seat]
    ability = card.get("ability")
    if card["kind"] == "hybrid":
        if ability == "points":
            p["score"] += 3 if card["id"] <= 20 else 1
        elif ability == "bloom":
            _bloom_advance(g, seat, 2)
        elif ability == "grove":
            p["groves"][max(BIOMES, key=lambda b: p["groves"][b])] += 1
        elif ability == "nectar":
            _draw_nectar(g, p)
        return
    if card["kind"] != "event":
        return
    name = card["name"]
    if name == "Snow Blossom":
        p["score"] += sum(1 for v in p["groves"].values() if v > 0)
    elif name == "River Blossom":
        p["score"] += sum(1 for lm in g["landmarks"]
                          if any(c["seat"] == seat for c in lm["chips"]))
    elif name == "Petals of Anteri":
        p["score"] += max(p["groves"].values() or [0])
    elif name == "Through Sand":
        p["groves"]["desert"] += 1
        p["groves"]["tundra"] += 1
    elif name == "Frozen Waters":
        _draw_nectar(g, p)
        _bloom_advance(g, seat, 1)
    elif name == "Growing Vines":
        p["score"] += len(p["nectar_cards"])
    elif name == "Sprouting Cacti":
        p["score"] += max(
            sum(c["nectar"] for c in p["habitat"][b] if c["pollinated"])
            for b in BIOMES)
    elif name == "Fresh Water":
        p["score"] += 5


def _start_pollination(g, rng):
    g["phase"] = "pollination"
    g["poll_order"] = _order(g)
    for p in g["players"]:
        for cards in p["habitat"].values():
            for c in cards:
                c.pop("just_pollinated", None)
                if c["cost"] == 0:
                    c["pollinated"] = True
    _next_pollinator(g, rng)


def _next_pollinator(g, rng):
    while g["poll_order"]:
        seat = g["poll_order"].pop(0)
        p = g["players"][seat]
        if p.get("rival"):
            grove = max(BIOMES, key=lambda b: p["groves"][b])
            p["supply"] += p["groves"][grove]
            p["groves"][grove] = 0
            for cards in p["habitat"].values():
                for c in cards:
                    if not c["pollinated"]:
                        c["pollinated"] = True
                        c["just_pollinated"] = True
            continue
        if p.get("npc"):
            _npc_pollinate(g, seat)
            continue
        g["sub"] = "grove"
        g["actor"] = seat
        g["pool"] = 0
        return
    for p in g["players"]:
        p["score"] += sum(1 for cards in p["habitat"].values()
                          for c in cards if c["pollinated"])
    _check_bloom(g, "III")
    _end_round(g, rng)


def _npc_pollinate(g, seat):
    p = g["players"][seat]
    grove = max(BIOMES, key=lambda b: p["groves"][b])
    pool = p["groves"][grove]
    p["groves"][grove] = 0
    cards = [c for cards in p["habitat"].values() for c in cards
             if not c["pollinated"] and c["cost"] > 0]
    cards.sort(key=lambda c: -c["nectar"])
    for c in cards:
        if pool >= c["cost"]:
            pool -= c["cost"]
            c["pollinated"] = True
            c["just_pollinated"] = True
    if pool:
        p["groves"][grove] += pool


def _end_round(g, rng):
    if g["round"] >= 3:
        _end_game(g)
        return
    numbered = sorted((lm for lm in g["landmarks"] if lm["side"] == "a"),
                      key=lambda lm: lm["id"])
    if numbered:
        numbered[0]["side"] = "b"
    if len(numbered) > 1:
        numbered[-1]["side"] = "b"
    # Pass first player (Hard Rival keeps it).
    fp = g["players"][g["first_player"]]
    if not (fp.get("rival") and g.get("rival") == "hard"):
        g["first_player"] = (g["first_player"] + 1) % len(g["players"])
    _start_round(g, rng)


def _end_game(g):
    g["phase"] = "game_end"
    g["actor"] = None
    for biome in BIOMES:
        totals = []
        for p in g["players"]:
            total = sum(c["nectar"] for c in p["habitat"][biome]
                        if c["pollinated"])
            total += sum(nc["nectar"] for nc in p["nectar_cards"]
                         if nc["biome"] == biome)
            totals.append(total)
        ranked = sorted(set(totals), reverse=True)
        for seat, total in enumerate(totals):
            if total == 0:
                continue
            rank = ranked.index(total)
            tied = totals.count(total) > 1
            if rank == 0:
                pts = total // 2 if tied else total
            elif rank == 1:
                pts = total // 3 if tied else total // 2
            else:
                pts = total // 3
            g["players"][seat]["score"] += pts
    for p in g["players"]:
        p["score"] += bloom_points(p)
        if not (p.get("rival") and g.get("rival") == "hard"):
            p["score"] -= 5 * sum(1 for b in BIOMES if b not in p["tiles"])
    best = max(range(len(g["players"])),
               key=lambda s: (g["players"][s]["score"],
                              _habitat_count(g["players"][s]),
                              g["players"][s]["bloom"]))
    g["winner_id"] = g["players"][best]["user_id"]
    g["winner_seat"] = best
    _log(g, f"🏆 {g['players'][best]['name']} wins Everbloom!")


def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


def pending_options(g):
    phase = g.get("phase")
    actor = g.get("actor")
    if phase in ("lobby", "game_end") or actor is None:
        return []
    p = g["players"][actor]
    if phase == "setup":
        return [_opt(f"discard:{i}",
                     f"Discard {BIOME_EMOJI.get(c['biome'], '')} "
                     f"{c['biome']} nectar {c['nectar']}")
                for i, c in enumerate(p.get("draft", []))]
    if phase == "wilderness":
        if g.get("sub") == "distribute":
            return [_opt(f"add:{pos}", f"Send pollinator to {pos}")
                    for pos in _distribute_options(g, actor)]
        placements = _legal_placements(g, actor)
        if not placements:
            chips = p["chips_left"] or [1]
            return [_opt(f"grovechip:{chips[0]}:{b}",
                         f"No landmark: chip {chips[0]} pollinators "
                         f"to {b} grove") for b in BIOMES]
        return [_opt(f"place:{chip}:{pos}",
                     f"Chip {chip} at landmark "
                     f"{_landmark(g, pos)['id']}{_landmark(g, pos)['side']}"
                     f" ({pos})")
                for chip, pos in placements]
    if phase == "migration":
        if g.get("sub") == "wildlife":
            return [_opt("wildlife:card", "🐾 Take a wildlife card"),
                    _opt("wildlife:bloom", "🌸 Advance twice on bloom")]
        if g.get("sub") == "biome":
            return [_opt(f"biome:{b}", f"Place in {b}")
                    for b in g["pending_card"]["biomes"]]
        if g.get("sub") == "tile":
            return [_opt(f"tile:{t}", f"Habitat tile {t}")
                    for t in p["tiles_left"]]
        return []
    if phase == "pollination":
        if g.get("sub") == "grove":
            return [_opt(f"grove:{b}",
                         f"Take {p['groves'][b]} from {b} grove")
                    for b in BIOMES] + [_opt("done", "Pass")]
        opts = []
        for biome in BIOMES:
            for c in p["habitat"][biome]:
                if not c["pollinated"] and c["cost"] <= g.get("pool", 0):
                    opts.append(_opt(
                        f"pollinate:{c['id']}",
                        f"Pollinate {c['name']} ({biome}, cost {c['cost']})"))
        opts.append(_opt("done", "Done pollinating"))
        return opts
    return []


def apply_action(g, actor_idx, choice, rng=None):
    rng = _rng(rng)
    if g.get("actor") != actor_idx:
        return "not your turn"
    legal = {o["id"] for o in pending_options(g) if o["enabled"]}
    if choice not in legal:
        return "illegal action"
    p = g["players"][actor_idx]
    parts = choice.split(":")
    phase = g["phase"]
    if phase == "setup":
        card = p["draft"].pop(int(parts[1]))
        p["nectar_cards"].extend(p["draft"])
        p["draft"] = []
        p["groves"][card["biome"]] += 3
        p["supply"] -= 3
        g["actor"] = _next_drafter(g)
        if g["actor"] is None:
            _start_round(g, rng)
        return None
    if phase == "wilderness":
        if parts[0] == "place":
            _place_chip(g, actor_idx, int(parts[1]), parts[2], rng)
            return None
        if parts[0] == "grovechip":
            chip = int(parts[1])
            if chip in p["chips_left"]:
                p["chips_left"].remove(chip)
            else:
                p["fp_chip"] = False
            p["groves"][parts[2]] += chip
            p["supply"] -= chip
            _finish_wilderness_turn(g, rng)
            return None
        if parts[0] == "add":
            pos = parts[1]
            card = _space(g, pos)["card"]
            send = 1
            if card["name"] == "Storm of Wind" and \
                    not g["pool_sent"].get(pos) and g["pool"] >= 2:
                send = 2
            send = min(send, g["pool"])
            sp = _space(g, pos)
            sp["pollinators"][str(actor_idx)] = \
                sp["pollinators"].get(str(actor_idx), 0) + send
            g["pool_sent"][pos] = g["pool_sent"].get(pos, 0) + send
            g["pool"] -= send
            p["supply"] -= send
            if p["supply"] < 0:  # take the shortfall back from groves
                grove = max(BIOMES, key=lambda b: p["groves"][b])
                take = min(-p["supply"], p["groves"][grove])
                p["groves"][grove] -= take
                p["supply"] += take
            if g["pool"] == 0:
                _finish_wilderness_turn(g, rng)
            return None
    if phase == "migration":
        if parts[0] == "wildlife":
            _grant_wildlife(g, actor_idx, parts[1], rng)
            g["wildlife_taken"] = parts[1]
            g["sub"] = None
            _advance_migration(g, rng)
            return None
        if parts[0] == "biome":
            if _place_in_habitat(g, parts[1], rng):
                return None
            g["sub"] = None
            _advance_migration(g, rng)
            return None
        if parts[0] == "tile":
            pend = g.pop("pending_tile")
            _apply_tile(g, actor_idx, pend["biome"], parts[1],
                        pend["card"], pend["won_with"])
            g["sub"] = None
            _advance_migration(g, rng)
            return None
    if phase == "pollination":
        if parts[0] == "grove":
            g["pool"] = p["groves"][parts[1]]
            p["groves"][parts[1]] = 0
            g["pool_grove"] = parts[1]
            g["sub"] = "pollinate"
            return None
        if parts[0] == "pollinate":
            cid = int(parts[1])
            for cards in p["habitat"].values():
                for c in cards:
                    if c["id"] == cid and not c["pollinated"]:
                        c["pollinated"] = True
                        c["just_pollinated"] = True
                        g["pool"] -= c["cost"]
            return None
        if parts[0] == "done":
            if g.get("pool"):
                p["groves"][g.get("pool_grove", "forest")] += g["pool"]
                g["pool"] = 0
            _next_pollinator(g, rng)
            return None
    return "unknown action"


def _npc_choice(g, seat, rng):
    """Heuristic choice for NPC seats (not the Rival)."""
    opts = [o["id"] for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    phase = g["phase"]
    if phase == "setup":
        return opts[0]
    if phase == "wilderness" and g.get("sub") == "place":
        best, best_score = opts[0], -1
        for oid in opts:
            _t, chip, pos = oid.split(":")
            score = 0
            for sp_pos in g["adj"][pos]:
                sp = _space(g, sp_pos)
                if not sp["card"]:
                    continue
                mine = sp["pollinators"].get(str(seat), 0)
                rival = max([v for k, v in sp["pollinators"].items()
                             if k != str(seat)] or [0])
                if mine + int(chip) > rival:
                    score += sp["card"]["nectar"] + 2
                score += 0.1
            if pos in ("W", "E"):
                score += 0.5
            if score > best_score:
                best, best_score = oid, score
        return best
    if phase == "wilderness" and g.get("sub") == "distribute":
        best, best_score = opts[0], -99
        for oid in opts:
            sp = _space(g, oid.split(":")[1])
            mine = sp["pollinators"].get(str(seat), 0)
            rival = max([v for k, v in sp["pollinators"].items()
                         if k != str(seat)] or [0])
            score = (sp["card"]["nectar"] if mine + 1 > rival else 0) \
                - abs(rival - mine)
            if score > best_score:
                best, best_score = oid, score
        return best
    if phase == "pollination" and g.get("sub") == "grove":
        return max(opts, key=lambda o: g["players"][seat]["groves"]
                   .get(o.split(":")[1], 0) if ":" in o else -1)
    if phase == "pollination":
        real = [o for o in opts if o != "done"]
        return real[0] if real else "done"
    return opts[0]


def _rival_turn(g, seat, rng):
    """One Rival wilderness placement via its action deck."""
    p = g["players"][seat]
    if g.get("sub") == "distribute":
        # Overrun: fill adjacent cards in order until winning each.
        opts = [o["id"] for o in pending_options(g) if o["enabled"]]
        if not opts:
            g["pool"] = 0
            _finish_wilderness_turn(g, rng)
            return
        def winning(pos):
            sp = _space(g, pos)
            mine = sp["pollinators"].get(str(seat), 0)
            rival = max([v for k, v in sp["pollinators"].items()
                         if k != str(seat)] or [0])
            return mine > rival
        if g.get("rival_chip") == 1:
            target = opts[0]  # default: all to the highlighted card
        else:
            target = next((o for o in opts
                           if not winning(o.split(":")[1])), opts[0])
        apply_action(g, seat, target, rng)
        return
    if not p["chips_left"] and p.get("fp_chip"):
        # First-player chip: adjacent to first winnable card, else west.
        best = None
        for sp in g["spaces"]:
            if not sp["card"]:
                continue
            mine = sp["pollinators"].get(str(seat), 0)
            rival = max([v for k, v in sp["pollinators"].items()
                         if k != str(seat)] or [0])
            if mine + 1 > rival:
                best = sp["pos"]
                break
        lm_pos = next((pos for pos in g["adj"]
                       if best in g["adj"][pos]), "W")
        _place_chip(g, seat, 1, lm_pos, rng)
        return
    if not g["rival_deck"]:
        g["rival_deck"] = list(range(18))
        rng.shuffle(g["rival_deck"])
    card = RIVAL_CARDS[g["rival_deck"].pop()]
    lm_pos, _space_n, icons, hard_only, action = card
    if lm_pos not in g["adj"]:  # 4P layout has C instead of ML/MR pair
        lm_pos = "C"
    chip = min(p["chips_left"])
    g["rival_chip"] = chip
    _place_chip(g, seat, chip, lm_pos, rng)
    # Difficulty action.
    if not hard_only or g.get("rival") == "hard":
        if action.startswith("bloom:"):
            _bloom_advance(g, seat, int(action.split(":")[1]))
        elif action == "nectar":
            _draw_nectar(g, p)
        elif action == "freeze":
            _landmark(g, lm_pos)["frozen"] = True
        elif action in ("west", "east"):
            lm = _landmark(g, lm_pos)
            mine = [c for c in lm["chips"] if c["seat"] == seat]
            if mine:
                lm["chips"].remove(mine[-1])
                _landmark(g, "W" if action == "west" else "E")["chips"] \
                    .append(mine[-1])
        elif action == "pollinator":
            spaces = [pos for pos in g["adj"][lm_pos]
                      if _space(g, pos)["card"]]
            if spaces:
                sp = _space(g, spaces[0])
                sp["pollinators"][str(seat)] = \
                    sp["pollinators"].get(str(seat), 0) + 1
                p["supply"] -= 1
        elif action.startswith("frozen:") and \
                _landmark(g, lm_pos)["frozen"]:
            sub = action.split(":", 1)[1]
            if sub == "nectar":
                _draw_nectar(g, p)
            elif sub.startswith("bloom:"):
                _bloom_advance(g, seat, int(sub.split(":")[1]))
            elif sub == "pollinator":
                spaces = [pos for pos in g["adj"][lm_pos]
                          if _space(g, pos)["card"]]
                if spaces:
                    sp = _space(g, spaces[0])
                    sp["pollinators"][str(seat)] = \
                        sp["pollinators"].get(str(seat), 0) + 1
                    p["supply"] -= 1
    if p["faction"] in icons:
        _landmark(g, lm_pos)["frozen"] = True


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    rng = _rng(rng)
    if on_step:
        on_step(g)
    guard = 0
    while guard < 2000:
        guard += 1
        actor = g.get("actor")
        if actor is None or g.get("phase") in ("lobby", "game_end"):
            break
        p = g["players"][actor]
        if not p.get("npc"):
            break
        if p.get("rival") and g["phase"] == "wilderness":
            _rival_turn(g, actor, rng)
        else:
            choice = _npc_choice(g, actor, rng)
            if choice is None:
                break
            err = apply_action(g, actor, choice, rng)
            if err:
                break
        if on_step:
            on_step(g)
    if events is not None:
        events.extend(g.get("events", [])[-8:])


def state_for_player(g, viewer_index):
    players = []
    for i, p in enumerate(g["players"]):
        entry = {"name": p["name"], "npc": bool(p.get("npc")),
                 "rival": bool(p.get("rival")), "faction": p.get("faction"),
                 "score": p["score"], "bloom": p["bloom"],
                 "bloom_points": bloom_points(p),
                 "supply": p["supply"], "chips_left": list(p["chips_left"]),
                 "fp_chip": bool(p.get("fp_chip")),
                 "groves": dict(p["groves"]),
                 "habitat": {b: [dict(c) for c in cards]
                             for b, cards in p["habitat"].items()},
                 "tiles": dict(p["tiles"]),
                 "tiles_left": list(p["tiles_left"]),
                 "nectar_count": len(p["nectar_cards"])}
        if i == viewer_index:
            entry["nectar_cards"] = [dict(c) for c in p["nectar_cards"]]
            entry["draft"] = [dict(c) for c in p.get("draft", [])]
        players.append(entry)
    return {"phase": g["phase"], "round": g.get("round", 0),
            "rival": g.get("rival"), "habitat": g.get("habitat"),
            "theme": g.get("theme"), "players": players,
            "spaces": [{"pos": sp["pos"], "card": sp["card"],
                        "stack": len(sp["stack"]),
                        "pollinators": dict(sp["pollinators"])}
                       for sp in g.get("spaces", [])],
            "landmarks": [{"pos": lm["pos"], "id": lm["id"],
                           "side": lm["side"], "chips": list(lm["chips"]),
                           "frozen": lm["frozen"],
                           "beehive": lm["beehive"],
                           "wildlife": lm["wildlife"],
                           "text": LANDMARK_TEXT[lm["id"]]
                           [0 if lm["side"] == "a" else 1]}
                          for lm in g.get("landmarks", [])],
            "adj": g.get("adj", {}),
            "bloom_cards": [{"id": bid, "phase": BLOOM[bid - 1][0],
                             "roses": BLOOM[bid - 1][1],
                             "text": BLOOM[bid - 1][2]}
                            for bid in g.get("bloom_cards", [])],
            "pending_options": pending_options(g),
            "sub": g.get("sub"), "pool": g.get("pool", 0),
            "first_player": g.get("first_player"),
            "winner_id": g.get("winner_id"),
            "winner_seat": g.get("winner_seat"),
            "events": list(g.get("events", []))}


def render_text(g):
    lines = ["🌸 <b>Everbloom</b>"]
    if g["phase"] == "lobby":
        lines.append(f"Rival: {g.get('rival')} · Habitat: "
                     f"{g.get('habitat')} · Theme: {g.get('theme')}")
        for p in g["players"]:
            lines.append(f"• {p['name']}")
        lines.append("Waiting to start…")
        return "\n".join(lines)
    lines.append(f"Round {g.get('round', 0)}/3 · {g['phase']}")
    for i, p in enumerate(g["players"]):
        mark = "▶️ " if g.get("actor") == i else ""
        lines.append(
            f"{mark}{FACTION_EMOJI.get(p.get('faction'), '')} {p['name']} "
            f"({p.get('faction')}) — {p['score']} pts · "
            f"🌸{p['bloom']} · habitat {_habitat_count(p)} cards")
    if g["phase"] == "game_end" and g.get("winner_seat") is not None:
        lines.append(f"🏆 {g['players'][g['winner_seat']]['name']} wins!")
    return "\n".join(lines)
