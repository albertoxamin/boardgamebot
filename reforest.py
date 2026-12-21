"""Reforest engine (FB-0327).

Pure, serialisable-dict engine for Reforest: Plants of the Pacific
Northwest Coast (Sebastien Bernier-Wong, Firestarter Games, 2024),
following the rulebook Annalisa attached
(assets/reforest/rulebook.pdf, 2.8 MB) and the Board Game Arena
implementation she linked (table 966446550; art and client in
sources/reforest/bga/, release 260210-1342).

91 plant cards and 10 visitor cards.  Setup keeps 30/50/70/90
plants for 1/2/3/4 players, deals 5 each, lays out a 3-card
nursery and 3 round-end visitors, tucking 6/8/10/12 plants under
each of the first two visitors.  A turn is Gather (draw up to 2
from deck/nursery, nursery refilled between turns) or Play a plant
into your 6-space region (high 1 / middle 2 / low 3): first plant
at low elevation, later plants adjacent to an existing plant or
covering a shorter one, only at an allowed elevation, paying the
nutrient cost with hand cards and/or stored energy from adjacent
spaces, minus the succession discount (the covered top plant's
cost).  Covered shade-intolerant plants flip to stored energy;
shade-tolerant ones persist in the understory (value and traits
still count, effect lost).  Hand limit 7 after your turn.  A round
ends immediately when the plant deck empties: the round visitor
goes to the unique best habitat (ties carry the visitor into the
next round), then discard + nursery + tucked plants shuffle into
the new deck and the interrupted action resumes.  After the 3rd
visitor, play continues until the starting player's turn comes
round again (solo: one more turn), then score plant values,
canopy scoring effects, 1 per stored energy, 5 per visitor, the
elevation bonus (2 per plant in the smallest stack of each row)
and 1 per 2 cards left in hand.

Card data: cost, value, height, allowed elevations, shade
tolerance, soil tolerance, traits and effect-band colour were read
off the BGA sprite sheets (plants 1-48 / 49-91 in 8x6 grids,
visitors 1-10 in an 8x2 grid) and verified visually in montages;
latin names are printed on the art.  SIMPLIFICATIONS (flagged for
Albert/Annalisa): BGA keeps common names, plant types, effect
texts and visitor goals server-side and the art's effect band is
blank, so those could not be recovered from the client.  Plants
are named by their printed latin name, type is approximated from
height/genus, and each effect band gets a faithful-in-kind
generic effect (white = when played, green = passive cost
discount, pink = reaction draw, blue = gather bonus, brown =
when covered store, yellow = canopy scoring per adjacent
matching trait; cost-starred cards get a conditional -1).
Visitor goals are likewise assigned by animal (most fruiting /
flowering / cone-bearing / wet-soil / dry-soil / high / low
plants, solo thresholds 2/3/4).  Effects resolve automatically
(the rulebook makes them optional; auto-resolving only ever
draws/stores/discounts, which is near-always beneficial).
"""
import random

MIN_PLAYERS = 1
MAX_PLAYERS = 4
HAND_LIMIT = 7
DECK_SIZE = {1: 30, 2: 50, 3: 70, 4: 90}
TUCKED = {1: 6, 2: 8, 3: 10, 4: 12}
# Spaces: 0 high, 1-2 middle, 3-5 low (pyramid adjacency).
SPACE_ELEV = ("H", "M", "M", "L", "L", "L")
SPACE_NAME = ("High", "Middle left", "Middle right",
              "Low left", "Low middle", "Low right")
ADJACENT = {0: (1, 2), 1: (0, 2, 3, 4), 2: (0, 1, 4, 5),
            3: (1, 4), 4: (1, 2, 3, 5), 5: (2, 4)}
TRAIT_NAME = {"F": "flowering", "R": "fruiting",
              "E": "evergreen", "C": "cone-bearing"}
TRAIT_EMOJI = {"F": "🌼", "R": "🍒", "E": "🌲", "C": "🌰"}
SOIL_NAME = {"D": "dry", "M": "moist", "W": "wet"}
ELEV_NAME = {"H": "high", "M": "middle", "L": "low"}
# Cards whose printed cost carries a star (cost-modifying effect).
COST_STAR = (36, 52, 68, 69, 80)
FERN_GENERA = ("Polypodium", "Adiantum", "Struthiopteris",
               "Athyrium", "Polystichum", "Pteridium")

# (latin, cost, value, height_m, elevations, shade_tolerant,
#  soil, traits, effect_kind) - read off the BGA sheets, see above.
_PLANTS = [
    ('Linnaea borealis', 1, 1, 0.1, 'ML', 1, 'M', 'FE', 'covered'),  # 1
    ('Arctostaphylos uva-ursi', 1, 1, 0.2, 'HML', 1, 'D', 'FRE', 'covered'),  # 2
    ('Vaccinium oxycoccos', 1, 2, 0.2, 'ML', 0, 'W', 'FRE', 'reaction'),  # 3
    ('Empetrum nigrum', 1, 2, 0.2, 'HML', 0, 'DMW', 'FRE', 'played'),  # 4
    ('Asarum caudatum', 1, 1, 0.2, 'ML', 1, 'M', 'FE', 'reaction'),  # 5
    ('Fragaria chiloensis', 1, 1, 0.25, 'L', 1, 'DM', 'FR', 'reaction'),  # 6
    ('Calypso bulbosa', 1, 1, 0.25, 'ML', 1, 'DM', 'F', 'gather'),  # 7
    ('Cornus canadensis', 1, 1, 0.25, 'HML', 1, 'M', 'FRE', 'reaction'),  # 8
    ('Drosera rotundifolia', 1, 2, 0.25, 'ML', 0, 'W', 'F', 'played'),  # 9
    ('Trifolium wormskioldii', 1, 2, 0.3, 'ML', 0, 'MW', 'F', 'played'),  # 10
    ('Cassiope mertensiana', 1, 2, 0.3, 'HM', 0, 'DM', 'FE', 'played'),  # 11
    ('Achlys triphylla', 1, 1, 0.3, 'ML', 1, 'M', 'F', 'covered'),  # 12
    ('Claytonia perfoliata', 1, 1, 0.3, 'ML', 1, 'M', 'F', 'covered'),  # 13
    ('Kalmia procumbens', 1, 2, 0.3, 'HML', 0, 'DMW', 'FE', 'played'),  # 14
    ('Erythronium revolutum', 1, 1, 0.35, 'L', 1, 'M', 'F', 'reaction'),  # 15
    ('Chimaphila umbellata', 1, 1, 0.35, 'ML', 1, 'DM', 'FE', 'reaction'),  # 16
    ('Phyllodoce empetriformis', 1, 2, 0.4, 'HM', 0, 'DM', 'FE', 'reaction'),  # 17
    ('Phyllodoce glanduliflora', 1, 2, 0.4, 'HM', 0, 'DM', 'FE', 'scoring'),  # 18
    ('Maianthemum dilatatum', 1, 1, 0.4, 'ML', 1, 'MW', 'FR', 'reaction'),  # 19
    ('Trillium ovatum', 1, 1, 0.45, 'ML', 1, 'MW', 'F', 'covered'),  # 20
    ('Dicentra formosa', 1, 1, 0.45, 'ML', 1, 'M', 'F', 'gather'),  # 21
    ('Rubus ursinus', 1, 1, 0.5, 'ML', 1, 'DM', 'FR', 'covered'),  # 22
    ('Prunella vulgaris', 1, 2, 0.5, 'ML', 0, 'M', 'F', 'played'),  # 23
    ('Kalmia microphylla', 1, 2, 0.5, 'HML', 0, 'W', 'FRE', 'gather'),  # 24
    ('Anticlea occidentalis', 1, 1, 0.5, 'HM', 1, 'MW', 'F', 'reaction'),  # 25
    ('Lupinus arcticus', 1, 2, 0.6, 'HM', 0, 'M', 'F', 'passive'),  # 26
    ('Mahonia nervosa', 1, 1, 0.6, 'ML', 1, 'DM', 'FRE', 'covered'),  # 27
    ('Lupinus littoralis', 1, 2, 0.6, 'L', 0, 'M', 'F', 'passive'),  # 28
    ('Arnica latifolia', 1, 2, 0.6, 'HM', 0, 'DM', 'F', 'played'),  # 29
    ('Polypodium glycyrrhiza', 1, 2, 0.6, 'ML', 0, 'MW', 'E', 'passive'),  # 30
    ('Camassia quamash', 1, 2, 0.7, 'ML', 0, 'M', 'F', 'reaction'),  # 31
    ('Adiantum aleuticum', 1, 1, 0.75, 'ML', 1, 'M', '', 'gather'),  # 32
    ('Castilleja miniata', 1, 1, 0.8, 'HML', 1, 'DMW', 'F', 'played'),  # 33
    ('Struthiopteris spicant', 1, 1, 0.8, 'ML', 1, 'MW', 'E', 'covered'),  # 34
    ('Andromeda polifolia', 1, 1, 0.8, 'ML', 1, 'MW', 'FE', 'covered'),  # 35
    ('Achillea millefolium', 1, 2, 1, 'HML', 0, 'DM', 'F', 'played'),  # 36
    ('Aquilegia formosa', 1, 1, 1, 'ML', 1, 'M', 'F', 'played'),  # 37
    ('Rhododendron groenlandicum', 2, 2, 1.5, 'ML', 1, 'W', 'FE', 'gather'),  # 38
    ('Vaccinium membranaceum', 2, 2, 1.5, 'HM', 1, 'DM', 'FR', 'passive'),  # 39
    ('Polystichum munitum', 2, 2, 1.5, 'ML', 1, 'M', 'E', 'reaction'),  # 40
    ('Lysichiton americanus', 2, 2, 1.5, 'ML', 1, 'W', 'F', 'covered'),  # 41
    ('Digitalis purpurea', 2, 3, 1.8, 'L', 0, 'M', 'F', 'reaction'),  # 42
    ('Athyrium filix-femina', 2, 2, 2, 'HML', 1, 'MW', '', 'played'),  # 43
    ('Symphoricarpos albus', 2, 2, 2, 'ML', 1, 'DM', 'FR', 'played'),  # 44
    ('Vaccinium ovalifolium', 2, 2, 2, 'ML', 1, 'M', 'FR', 'played'),  # 45
    ('Myrica gale', 2, 3, 2, 'L', 0, 'W', 'F', 'passive'),  # 46
    ('Veratrum viride', 2, 2, 2, 'HML', 1, 'MW', 'F', 'played'),  # 47
    ('Cirsium arvense', 2, 3, 2, 'ML', 0, 'DM', 'F', 'played'),  # 48
    ('Spiraea douglasii', 2, 3, 2.5, 'ML', 0, 'MW', 'F', 'played'),  # 49
    ('Rhododendron albiflorum', 2, 2, 2.5, 'HM', 1, 'DMW', 'F', 'passive'),  # 50
    ('Pteridium aquilinum', 2, 2, 3, 'ML', 1, 'DMW', '', 'scoring'),  # 51
    ('Chamaenerion angustifolium', 2, 3, 3, 'HML', 0, 'M', 'F', 'played'),  # 52
    ('Urtica dioica', 2, 2, 3, 'ML', 1, 'M', 'F', 'reaction'),  # 53
    ('Rosa nutkana', 2, 2, 3, 'ML', 1, 'M', 'FR', 'played'),  # 54
    ('Oplopanax horridus', 2, 2, 3, 'ML', 1, 'MW', 'FR', 'played'),  # 55
    ('Rubus parviflorus', 2, 2, 3, 'ML', 1, 'M', 'FR', 'played'),  # 56
    ('Lonicera involucrata', 2, 2, 3, 'ML', 1, 'MW', 'FR', 'played'),  # 57
    ('Ribes bracteosum', 2, 2, 3, 'ML', 1, 'MW', 'FR', 'passive'),  # 58
    ('Juniperus communis', 2, 3, 3, 'HML', 0, 'DM', 'REC', 'passive'),  # 59
    ('Ribes sanguineum', 2, 3, 3, 'ML', 0, 'DM', 'FR', 'passive'),  # 60
    ('Gaultheria shallon', 2, 2, 3, 'ML', 1, 'DMW', 'FRE', 'covered'),  # 61
    ('Holodiscus discolor', 2, 2, 4, 'ML', 1, 'DM', 'F', 'passive'),  # 62
    ('Rubus spectabilis', 2, 2, 4, 'ML', 1, 'MW', 'FR', 'passive'),  # 63
    ('Vaccinium parvifolium', 2, 2, 4, 'ML', 1, 'DM', 'FR', 'passive'),  # 64
    ('Sorbus sitchensis', 2, 3, 4, 'HM', 0, 'DM', 'FRE', 'passive'),  # 65
    ('Amelanchier alnifolia', 2, 2, 6, 'ML', 1, 'DM', 'FR', 'reaction'),  # 66
    ('Sambucus racemosa', 2, 2, 6, 'ML', 1, 'M', 'FR', 'played'),  # 67
    ('Acer circinatum', 2, 2, 7, 'ML', 1, 'MW', 'F', 'played'),  # 68
    ('Acer glabrum', 2, 2, 10, 'ML', 1, 'DM', 'F', 'played'),  # 69
    ('Malus fusca', 3, 4, 12, 'L', 0, 'M', 'FR', 'played'),  # 70
    ('Salix lasiandra', 3, 4, 12, 'ML', 0, 'MW', 'F', 'scoring'),  # 71
    ('Prunus emarginata', 3, 3, 15, 'ML', 1, 'M', 'FR', 'passive'),  # 72
    ('Taxus brevifolia', 3, 3, 15, 'ML', 1, 'M', 'REC', 'covered'),  # 73
    ('Cornus nuttallii', 3, 3, 20, 'L', 1, 'M', 'FR', 'played'),  # 74
    ('Pinus contorta', 3, 4, 20, 'ML', 0, 'DMW', 'EC', 'scoring'),  # 75
    ('Quercus garryana', 3, 4, 25, 'L', 0, 'D', 'F', 'scoring'),  # 76
    ('Alnus rubra', 3, 4, 25, 'L', 0, 'M', 'F', 'passive'),  # 77
    ('Arbutus menziesii', 3, 4, 30, 'ML', 0, 'D', 'FRE', 'played'),  # 78
    ('Betula papyrifera', 3, 3, 30, 'L', 1, 'M', 'F', 'scoring'),  # 79
    ('Acer macrophyllum', 4, 5, 35, 'ML', 0, 'DM', 'F', 'played'),  # 80
    ('Abies lasiocarpa', 4, 4, 35, 'HM', 1, 'DM', 'EC', 'scoring'),  # 81
    ('Tsuga mertensiana', 4, 4, 40, 'HM', 1, 'DMW', 'EC', 'scoring'),  # 82
    ('Pinus monticola', 4, 5, 40, 'ML', 0, 'DM', 'EC', 'scoring'),  # 83
    ('Populus trichocarpa', 4, 5, 50, 'ML', 0, 'MW', 'F', 'scoring'),  # 84
    ('Callitropsis nootkatensis', 4, 4, 50, 'HM', 1, 'MW', 'EC', 'scoring'),  # 85
    ('Abies amabilis', 4, 4, 55, 'HM', 1, 'M', 'EC', 'scoring'),  # 86
    ('Thuja plicata', 5, 5, 60, 'ML', 1, 'MW', 'EC', 'played'),  # 87
    ('Tsuga heterophylla', 5, 5, 60, 'ML', 1, 'DMW', 'EC', 'scoring'),  # 88
    ('Abies grandis', 5, 5, 60, 'ML', 1, 'DM', 'EC', 'scoring'),  # 89
    ('Picea sitchensis', 5, 5, 70, 'ML', 0, 'M', 'EC', 'played'),  # 90
    ('Pseudotsuga menziesii', 5, 5, 90, 'ML', 1, 'DM', 'EC', 'scoring'),  # 91
]


def _plant_type(latin, height):
    if latin.split()[0] in FERN_GENERA:
        return "Fern"
    if height >= 6:
        return "Tree"
    if height >= 1.5:
        return "Shrub"
    return "Herb"


def _effect_text(card):
    kind, traits = card["effect_kind"], card["traits"]
    trait = TRAIT_NAME[traits[0]] if traits else "flowering"
    if kind == "played":
        if traits[:1] == "R":
            return ("When played: store 1 card from the discard "
                    "pile under this stack as stored energy.")
        if traits[:1] == "C":
            return ("When played: store the top card of the deck "
                    "under this stack as stored energy.")
        return "When played: draw 1 card."
    if kind == "passive":
        return ("Passive: plants played adjacent to this cost "
                "1 less (while it is in the canopy).")
    if kind == "reaction":
        return (f"Reaction: when a {trait} plant is played "
                "adjacent to this, draw 1 card.")
    if kind == "gather":
        return ("Before gathering: gather 1 extra card "
                "(while it is in the canopy).")
    if kind == "covered":
        return ("When covered: store 2 cards from the discard "
                "pile under this stack as stored energy.")
    if kind == "scoring":
        return (f"Scoring: +1 for each adjacent {trait} plant "
                "(while it is in the canopy).")
    return ""


CARDS = {}
for _i, _row in enumerate(_PLANTS, start=1):
    _latin, _cost, _value, _height, _elev, _shade, _soil, \
        _traits, _kind = _row
    CARDS[_i] = {
        "id": _i, "name": _latin, "latin": _latin,
        "type": _plant_type(_latin, _height),
        "cost": _cost, "value": _value, "height": _height,
        "elevations": list(_elev), "shade_tolerant": bool(_shade),
        "soil": list(_soil), "traits": list(_traits),
        "effect_kind": _kind, "cost_star": _i in COST_STAR,
    }
    CARDS[_i]["effect"] = _effect_text(CARDS[_i])
    if CARDS[_i]["cost_star"]:
        CARDS[_i]["effect"] += (
            " Cost -1 if an adjacent plant shares a trait or "
            "soil tolerance with this.")

# (common, latin, goal_kind, goal_label, solo thresholds r1/r2/r3)
_VISITORS = [
    ("Black Bear", "Ursus americanus", "trait:R",
     "most fruiting plants", (2, 3, 4)),
    ("Anna's Hummingbird", "Calypte anna", "canopy_trait:F",
     "most flowering plants in the canopy", (2, 3, 3)),
    ("Bumble Bee", "Bombus spp.", "trait:F",
     "most flowering plants", (3, 4, 5)),
    ("Common Raven", "Corvus corax", "trait:C",
     "most cone-bearing plants", (1, 2, 2)),
    ("Douglas Squirrel", "Tamiasciurus douglasii", "trait:C",
     "most cone-bearing plants", (1, 2, 3)),
    ("Hoary Marmot", "Marmota caligata", "elev:H",
     "most plants at high elevation", (1, 1, 2)),
    ("Pacific Banana Slug", "Ariolimax columbianus", "soil:W",
     "most wet-soil plants", (2, 3, 4)),
    ("Swainson's Thrush", "Catharus ustulatus", "trait:R",
     "most fruiting plants", (2, 3, 4)),
    ("Roosevelt Elk", "Cervus canadensis roosevelti", "elev:L",
     "most plants at low elevation", (3, 4, 5)),
    ("Northern Alligator Lizard", "Elgaria coerulea", "soil:D",
     "most dry-soil plants", (2, 3, 4)),
]
VISITORS = {}
for _i, _row in enumerate(_VISITORS, start=1):
    VISITORS[_i] = {"id": _i, "name": _row[0], "latin": _row[1],
                    "value": 5, "goal_kind": _row[2],
                    "goal": _row[3], "solo": list(_row[4])}


def card_label(cid):
    c = CARDS[cid]
    traits = "".join(TRAIT_EMOJI[t] for t in c["traits"])
    return (f"{c['name']} ({c['type']}, cost {c['cost']}"
            f"{'*' if c['cost_star'] else ''}, ⭐{c['value']}, "
            f"{c['height']}m{traits})")


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "region": [[] for _ in range(6)], "visitors": []}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "choose",
            "players": [new_player(creator_id, creator_name)],
            "deck": [], "discard": [], "nursery": [],
            "visitor_deck": [], "goals": [], "round": 1,
            "starter": 0, "current": 0, "ctx": {},
            "final": False, "final_extra": 0, "solo_target": None,
            "solo_unearned": [], "winners": [], "winner": None,
            "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Reforest needs 1-4 players."
    rng = rng or random
    deck = list(range(1, 92))
    rng.shuffle(deck)
    deck = deck[:DECK_SIZE[n]]
    g["solo_target"] = sum(CARDS[c]["value"] for c in deck) \
        if n == 1 else None
    for p in g["players"]:
        p["hand"] = [deck.pop() for _ in range(5)]
        p["region"] = [[] for _ in range(6)]
        p["visitors"] = []
    g["nursery"] = [deck.pop() for _ in range(3)]
    visitors = list(range(1, 11))
    rng.shuffle(visitors)
    g["goals"] = []
    for rnd in (1, 2, 3):
        tucked = [deck.pop() for _ in range(TUCKED[n])] \
            if rnd < 3 else []
        g["goals"].append({"visitor": visitors.pop(),
                           "round": rnd, "tucked": tucked})
    g["visitor_deck"] = visitors
    g["deck"] = deck
    g["discard"] = []
    g["round"] = 1
    g["starter"] = rng.randrange(n)
    g["current"] = g["starter"]
    g["step"] = "choose"
    g["ctx"] = {}
    g["final"] = False
    g["final_extra"] = 0
    g["solo_unearned"] = []
    g["phase"] = "play"
    g["winners"] = []
    g["winner"] = None
    _event(g, "🌳 Reforest started — "
           f"{g['players'][g['starter']]['name']} plays first. "
           "Gather 2 cards or play a plant!")
    return None


def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ------------------------------------------------------------- region

def _stack_plants(stack):
    return [e["card"] for e in stack if not e["energy"]]


def _top_plant(stack):
    plants = _stack_plants(stack)
    return plants[-1] if plants else None


def _canopy(p):
    """[(space, card)] topmost face-up plant of each stack."""
    out = []
    for space, stack in enumerate(p["region"]):
        top = _top_plant(stack)
        if top is not None and stack and not stack[-1]["energy"]:
            out.append((space, top))
    return out


def _region_plants(p):
    return [cid for stack in p["region"]
            for cid in _stack_plants(stack)]


def _adjacent_spaces(space, include_self=True):
    spaces = list(ADJACENT[space])
    return ([space] + spaces) if include_self else spaces


def _adjacent_plants(p, space):
    return [cid for s in _adjacent_spaces(space)
            for cid in _stack_plants(p["region"][s])]


def _energy_positions(p, space):
    """[(space, stack_index)] stored energy payable for a plant
    grown in `space` (same stack + adjacent spaces)."""
    out = []
    for s in _adjacent_spaces(space):
        for i, e in enumerate(p["region"][s]):
            if e["energy"]:
                out.append((s, i))
    return out


def legal_spaces(g, idx, cid):
    p = g["players"][idx]
    card = CARDS[cid]
    occupied = [s for s in range(6) if _stack_plants(p["region"][s])]
    out = []
    for space in range(6):
        if SPACE_ELEV[space] not in card["elevations"]:
            continue
        if not occupied:
            if SPACE_ELEV[space] == "L":
                out.append(space)
            continue
        top = _top_plant(p["region"][space])
        if top is not None:
            if card["height"] > CARDS[top]["height"]:
                out.append(space)
        elif any(s in occupied for s in ADJACENT[space]):
            out.append(space)
    return out


def play_cost(g, idx, cid, space):
    """Nutrient cost after succession/passive/star discounts."""
    p = g["players"][idx]
    card = CARDS[cid]
    due = card["cost"]
    top = _top_plant(p["region"][space])
    if top is not None:
        due -= CARDS[top]["cost"]
    passive = 0
    for s, other in _canopy(p):
        if CARDS[other]["effect_kind"] == "passive" \
                and s in _adjacent_spaces(space):
            passive += 1
    due -= min(2, passive)
    if card["cost_star"]:
        for other in _adjacent_plants(p, space):
            oc = CARDS[other]
            if set(oc["traits"]) & set(card["traits"]) \
                    or set(oc["soil"]) & set(card["soil"]):
                due -= 1
                break
    return max(0, due)


def _affordable(g, idx, cid, space):
    p = g["players"][idx]
    sources = (len(p["hand"]) - 1) + len(_energy_positions(p, space))
    return sources >= play_cost(g, idx, cid, space)


def playable(g, idx):
    """{cid: [spaces]} hand cards that can be played now."""
    out = {}
    for cid in g["players"][idx]["hand"]:
        spaces = [s for s in legal_spaces(g, idx, cid)
                  if _affordable(g, idx, cid, s)]
        if spaces:
            out[cid] = spaces
    return out


# ------------------------------------------------------------- scoring

def _goal_metric(g, idx, visitor_id):
    p = g["players"][idx]
    kind, _, arg = VISITORS[visitor_id]["goal_kind"].partition(":")
    if kind == "trait":
        return sum(1 for cid in _region_plants(p)
                   if arg in CARDS[cid]["traits"])
    if kind == "canopy_trait":
        return sum(1 for _, cid in _canopy(p)
                   if arg in CARDS[cid]["traits"])
    if kind == "soil":
        return sum(1 for cid in _region_plants(p)
                   if arg in CARDS[cid]["soil"])
    if kind == "elev":
        return sum(len(_stack_plants(p["region"][s]))
                   for s in range(6) if SPACE_ELEV[s] == arg)
    if kind == "energy":
        return sum(1 for stack in p["region"] for e in stack
                   if e["energy"])
    return 0


def score_breakdown(g, idx):
    p = g["players"][idx]
    plants = sum(CARDS[cid]["value"]
                 for cid in _region_plants(p))
    scoring = 0
    for space, cid in _canopy(p):
        card = CARDS[cid]
        if card["effect_kind"] != "scoring":
            continue
        trait = card["traits"][0] if card["traits"] else "F"
        scoring += sum(
            1 for s in _adjacent_spaces(space)
            for other in _stack_plants(p["region"][s])
            if other != cid and trait in CARDS[other]["traits"])
    energy = sum(1 for stack in p["region"] for e in stack
                 if e["energy"])
    visitors = 5 * len(p["visitors"])
    elevation = 0
    for elev, spaces in (("H", (0,)), ("M", (1, 2)),
                         ("L", (3, 4, 5))):
        smallest = min(len(_stack_plants(p["region"][s]))
                       for s in spaces)
        elevation += 2 * smallest
    hand = len(p["hand"]) // 2
    return {"plants": plants, "scoring": scoring,
            "energy": energy, "visitors": visitors,
            "elevation": elevation, "hand": hand,
            "total": plants + scoring + energy + visitors
            + elevation + hand}


def scores(g):
    return [score_breakdown(g, i)["total"]
            for i in range(len(g["players"]))]


# ------------------------------------------------------------- rounds

def _award_goals(g, rng):
    """Resolve this round's visitor goal(s); returns tucked cards
    of resolved goals (for the deck reset)."""
    tucked = []
    remaining = []
    for goal in g["goals"]:
        if goal["round"] != g["round"]:
            remaining.append(goal)
            continue
        vid = goal["visitor"]
        visitor = VISITORS[vid]
        metrics = [_goal_metric(g, i, vid)
                   for i in range(len(g["players"]))]
        if len(g["players"]) == 1:
            need = visitor["solo"][g["round"] - 1]
            if metrics[0] >= need:
                g["players"][0]["visitors"].append(vid)
                _event(g, f"🦉 {visitor['name']} visits — "
                       f"{visitor['goal']} ({metrics[0]}).")
            else:
                g["solo_unearned"].append(vid)
                _event(g, f"🦉 {visitor['name']} did not visit "
                       f"({metrics[0]}/{need} "
                       f"{visitor['goal']}).")
            tucked.extend(goal["tucked"])
            continue
        best = max(metrics) if metrics else 0
        tied = [i for i, m in enumerate(metrics) if m == best]
        if best > 0 and len(tied) == 1:
            winner = g["players"][tied[0]]
            winner["visitors"].append(vid)
            _event(g, f"🦉 {visitor['name']} visits "
                   f"{winner['name']} — {visitor['goal']} "
                   f"({best}).")
            tucked.extend(goal["tucked"])
        elif g["round"] < 3:
            goal = dict(goal, round=g["round"] + 1)
            remaining.append(goal)
            _event(g, f"🦉 {visitor['name']} is tied — it "
                   "becomes an extra goal next round.")
        else:
            _event(g, f"🦉 {visitor['name']} was not awarded.")
            tucked.extend(goal["tucked"])
    g["goals"] = remaining
    return tucked


def _round_end(g, rng):
    """Deck emptied: award visitor(s), reset (rounds 1-2) or set
    the final lap (round 3)."""
    if g["phase"] != "play" or g["final"]:
        return
    _event(g, f"🍂 Round {g['round']} ends — the plant deck "
           "is empty.")
    tucked = _award_goals(g, rng)
    if g["round"] >= 3:
        g["final"] = True
        if len(g["players"]) == 1:
            # Rulebook solo: 1 more turn after emptying the
            # deck for the 3rd time.
            g["final_extra"] = 1
        _event(g, "🌳 Final lap — play until the starting "
               "player's turn comes round again."
               if len(g["players"]) > 1 else
               "🌳 One more turn, then scoring.")
        return
    g["round"] += 1
    deck = g["discard"] + [c for c in g["nursery"]
                           if c is not None] + tucked
    g["discard"] = []
    rng.shuffle(deck)
    g["deck"] = deck
    g["nursery"] = [g["deck"].pop() if g["deck"] else None
                    for _ in range(3)]
    if not g["deck"]:
        _round_end(g, rng)


def _draw_from_deck(g, rng):
    """Top deck card or None; emptying the deck ends the round
    immediately (the caller then resumes its action)."""
    if not g["deck"]:
        return None
    cid = g["deck"].pop()
    if not g["deck"]:
        _round_end(g, rng)
    return cid


def _refill_nursery(g, rng):
    for i in range(3):
        if g["nursery"][i] is None and g["deck"]:
            g["nursery"][i] = _draw_from_deck(g, rng)


# ------------------------------------------------------------- effects

def _store_cards(g, idx, space, count, rng):
    p = g["players"][idx]
    stored = 0
    for _ in range(count):
        if g["discard"]:
            cid = g["discard"].pop()
        elif g["deck"]:
            cid = _draw_from_deck(g, rng)
            if cid is None:
                break
        else:
            break
        p["region"][space].insert(0, {"card": cid,
                                      "energy": True})
        stored += 1
    return stored


def _resolve_play_effects(g, idx, cid, space, covered, rng):
    p = g["players"][idx]
    card = CARDS[cid]
    if covered is not None \
            and CARDS[covered]["effect_kind"] == "covered":
        n = _store_cards(g, idx, space, 2, rng)
        if n:
            _event(g, f"🍂 {CARDS[covered]['name']} was covered "
                   f"— stored {n} energy.")
    if card["effect_kind"] == "played":
        if card["traits"][:1] == ["R"]:
            n = _store_cards(g, idx, space, 1, rng)
            if n:
                _event(g, f"🌱 {card['name']}: stored 1 energy.")
        elif card["traits"][:1] == ["C"]:
            if g["deck"]:
                stored = _draw_from_deck(g, rng)
                if stored is not None:
                    p["region"][space].insert(
                        0, {"card": stored, "energy": True})
                    _event(g, f"🌱 {card['name']}: stored 1 "
                           "energy from the deck.")
        else:
            drawn = _draw_from_deck(g, rng)
            if drawn is not None:
                p["hand"].append(drawn)
                _event(g, f"🌱 {card['name']}: drew 1 card.")
    # Reactions from other canopy plants adjacent to the new one.
    for s, other in list(_canopy(p)):
        if other == cid or s not in _adjacent_spaces(space):
            continue
        oc = CARDS[other]
        if oc["effect_kind"] != "reaction":
            continue
        trait = oc["traits"][0] if oc["traits"] else "F"
        if trait in card["traits"]:
            drawn = _draw_from_deck(g, rng)
            if drawn is not None:
                p["hand"].append(drawn)
                _event(g, f"🌸 {oc['name']} reacts — drew 1.")


# ------------------------------------------------------------- turns

def _end_turn(g, rng):
    if not g["deck"] and not g["final"]:
        _round_end(g, rng)
    _refill_nursery(g, rng)
    g["ctx"] = {}
    g["step"] = "choose"
    if g["final"]:
        if len(g["players"]) == 1:
            if g.get("final_extra"):
                g["final_extra"] = 0
                return  # the one extra solo turn
            _finish(g)
            return
        nxt = (g["current"] + 1) % len(g["players"])
        if nxt == g["starter"]:
            _finish(g)
            return
        g["current"] = nxt
        return
    g["current"] = (g["current"] + 1) % len(g["players"])


def _finish(g):
    g["phase"] = "game_end"
    g["step"] = "choose"
    g["ctx"] = {}
    totals = scores(g)
    if len(g["players"]) == 1:
        target = g["solo_target"] or 0
        hard = target + 5 * len(g["solo_unearned"])
        won = totals[0] > target
        g["winners"] = [g["players"][0]["name"]] if won else []
        g["winner"] = 0 if won else None
        _event(g, f"🏆 Solo score {totals[0]} vs target "
               f"{target} (hard {hard}) — "
               + ("you win!" if won else "the forest wins."))
        return
    best = max(totals)
    tied = [i for i, t in enumerate(totals) if t == best]
    g["winners"] = [g["players"][i]["name"] for i in tied]
    g["winner"] = tied[0] if len(tied) == 1 else None
    _event(g, "🏆 Game end — "
           + ", ".join(f"{p['name']} {totals[i]}"
                       for i, p in enumerate(g["players"]))
           + f". {', '.join(g['winners'])} wins!")


def _after_action(g, rng):
    """Hand-limit discard step, else end the turn."""
    p = g["players"][g["current"]]
    if len(p["hand"]) > HAND_LIMIT:
        g["step"] = "discard"
        g["ctx"] = {}
    else:
        _end_turn(g, rng)


def pending_options(g):
    opts = []
    idx = actor_index(g)
    if idx is None:
        return opts
    p = g["players"][idx]
    ctx = g.get("ctx") or {}
    step = g["step"]
    if step == "choose":
        opts.append({"id": "gather", "enabled": True,
                     "label": "🌱 Gather plants (draw up to 2)"})
        for cid, spaces in playable(g, idx).items():
            opts.append({
                "id": f"play_{cid}", "enabled": True,
                "label": f"🌳 Play {card_label(cid)}"})
        return opts
    if step == "gather":
        left = ctx.get("left", 0)
        if left > 0 and g["deck"]:
            opts.append({"id": "draw_deck", "enabled": True,
                         "label": f"🂠 Draw from deck "
                                  f"({len(g['deck'])})"})
        if left > 0:
            for i, cid in enumerate(g["nursery"]):
                if cid is not None:
                    opts.append({
                        "id": f"draw_nursery_{i}",
                        "enabled": True,
                        "label": f"🌱 Take {card_label(cid)}"})
        opts.append({"id": "done_gather", "enabled": True,
                     "label": "✅ Done gathering"})
        return opts
    if step == "solo_discard":
        for i, cid in enumerate(g["nursery"]):
            if cid is not None:
                opts.append({
                    "id": f"solo_discard_nursery_{i}",
                    "enabled": True,
                    "label": f"🗑 Discard {card_label(cid)} "
                             "from the nursery"})
        if g["deck"]:
            opts.append({"id": "solo_discard_deck",
                         "enabled": True,
                         "label": "🗑 Discard the top card "
                                  "of the deck"})
        return opts
    if step == "place":
        cid = ctx.get("cid")
        for space in legal_spaces(g, idx, cid):
            if not _affordable(g, idx, cid, space):
                continue
            top = _top_plant(p["region"][space])
            cover = (f" over {CARDS[top]['name']}"
                     if top is not None else "")
            opts.append({
                "id": f"space_{space}", "enabled": True,
                "label": f"🌳 {SPACE_NAME[space]}{cover} — "
                         f"pay {play_cost(g, idx, cid, space)}"})
        opts.append({"id": "cancel", "enabled": True,
                     "label": "↩️ Cancel"})
        return opts
    if step == "pay":
        cid, space, due = ctx["cid"], ctx["space"], ctx["due"]
        paid_hand = ctx.get("pay_hand", [])
        paid_energy = [tuple(x) for x in ctx.get("pay_energy", [])]
        for other in p["hand"]:
            if other == cid:
                continue
            mark = "✅ " if other in paid_hand else ""
            opts.append({"id": f"payhand_{other}",
                         "enabled": True,
                         "label": f"{mark}💳 Pay with "
                                  f"{card_label(other)}"})
        for s, pos in _energy_positions(p, space):
            mark = "✅ " if (s, pos) in paid_energy else ""
            opts.append({"id": f"payenergy_{s}_{pos}",
                         "enabled": True,
                         "label": f"{mark}🔋 Pay with stored "
                                  f"energy ({SPACE_NAME[s]})"})
        paid = len(paid_hand) + len(paid_energy)
        opts.append({"id": "confirm_pay",
                     "enabled": paid == due,
                     "label": f"🌳 Plant it ({paid}/{due} paid)"})
        opts.append({"id": "cancel", "enabled": True,
                     "label": "↩️ Cancel"})
        return opts
    if step == "discard":
        for cid in p["hand"]:
            opts.append({"id": f"discard_{cid}", "enabled": True,
                         "label": f"🗑 Discard {card_label(cid)}"})
        return opts
    return opts


def _confirm_play(g, idx, rng):
    ctx = g["ctx"]
    cid, space = ctx["cid"], ctx["space"]
    p = g["players"][idx]
    # Pay: hand cards to the discard, energy cards removed.
    for other in ctx.get("pay_hand", []):
        p["hand"].remove(other)
        g["discard"].append(other)
    energy = sorted((tuple(x) for x in ctx.get("pay_energy", [])),
                    key=lambda x: -x[1])
    for s, pos in energy:
        entry = p["region"][s].pop(pos)
        g["discard"].append(entry["card"])
    p["hand"].remove(cid)
    stack = p["region"][space]
    covered = _top_plant(stack)
    if covered is not None:
        for entry in stack:
            if entry["card"] == covered and not entry["energy"] \
                    and not CARDS[covered]["shade_tolerant"]:
                entry["energy"] = True
                _event(g, f"🍂 {CARDS[covered]['name']} is "
                       "shade-intolerant — it becomes stored "
                       "energy.")
                break
    stack.append({"card": cid, "energy": False})
    _event(g, f"🌳 {p['name']} planted {card_label(cid)} at "
           f"{SPACE_NAME[space].lower()} elevation.")
    _resolve_play_effects(g, idx, cid, space, covered, rng)
    _after_action(g, rng)
    return None


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    if g["phase"] != "play":
        return "game is not in play"
    if player_index != g["current"]:
        return "not your turn"
    idx = player_index
    p = g["players"][idx]
    action_id = str(action_id)
    ctx = g.setdefault("ctx", {})
    step = g["step"]
    if step == "choose":
        if action_id == "gather":
            bonus = 1 if any(
                CARDS[cid]["effect_kind"] == "gather"
                for _, cid in _canopy(p)) else 0
            g["step"] = "gather"
            g["ctx"] = {"left": 2 + bonus, "drawn": 0}
            if bonus:
                _event(g, "🌿 A gather plant lets you draw "
                       "1 extra card.")
            return None
        if action_id.startswith("play_"):
            try:
                cid = int(action_id[5:])
            except ValueError:
                return "unknown card"
            if cid not in playable(g, idx):
                return "that plant cannot be played now"
            g["step"] = "place"
            g["ctx"] = {"cid": cid}
            return None
        return "gather or play a plant"
    if step == "gather":
        if action_id == "done_gather":
            if len(g["players"]) == 1 and ctx.get("drawn", 0):
                g["step"] = "solo_discard"
                return None
            _after_action(g, rng)
            return None
        if ctx.get("left", 0) <= 0:
            return "no draws left"
        if action_id == "draw_deck":
            cid = _draw_from_deck(g, rng)
            if cid is None:
                return "the deck is empty"
            p["hand"].append(cid)
            _event(g, f"🌱 {p['name']} gathered from the deck.")
        elif action_id.startswith("draw_nursery_"):
            try:
                slot = int(action_id[13:])
            except ValueError:
                return "unknown nursery slot"
            if slot not in range(3) or g["nursery"][slot] is None:
                return "that nursery slot is empty"
            cid = g["nursery"][slot]
            g["nursery"][slot] = None
            p["hand"].append(cid)
            _event(g, f"🌱 {p['name']} took {CARDS[cid]['name']} "
                   "from the nursery.")
        else:
            return "draw from the deck or nursery"
        ctx["left"] -= 1
        ctx["drawn"] = ctx.get("drawn", 0) + 1
        if ctx["left"] <= 0:
            if len(g["players"]) == 1:
                g["step"] = "solo_discard"
            else:
                _after_action(g, rng)
        return None
    if step == "solo_discard":
        if action_id == "solo_discard_deck":
            cid = _draw_from_deck(g, rng)
            if cid is None:
                return "the deck is empty"
            g["discard"].append(cid)
        elif action_id.startswith("solo_discard_nursery_"):
            try:
                slot = int(action_id[21:])
            except ValueError:
                return "unknown nursery slot"
            if slot not in range(3) or g["nursery"][slot] is None:
                return "that nursery slot is empty"
            g["discard"].append(g["nursery"][slot])
            g["nursery"][slot] = None
        else:
            return "discard a nursery or deck card"
        _after_action(g, rng)
        return None
    if step == "place":
        if action_id == "cancel":
            g["step"] = "choose"
            g["ctx"] = {}
            return None
        if not action_id.startswith("space_"):
            return "choose a space"
        try:
            space = int(action_id[6:])
        except ValueError:
            return "unknown space"
        cid = ctx.get("cid")
        if space not in legal_spaces(g, idx, cid) \
                or not _affordable(g, idx, cid, space):
            return "that plant cannot grow there"
        due = play_cost(g, idx, cid, space)
        g["ctx"] = {"cid": cid, "space": space, "due": due,
                    "pay_hand": [], "pay_energy": []}
        if due == 0:
            return _confirm_play(g, idx, rng)
        g["step"] = "pay"
        return None
    if step == "pay":
        if action_id == "cancel":
            g["step"] = "choose"
            g["ctx"] = {}
            return None
        if action_id.startswith("payhand_"):
            try:
                other = int(action_id[8:])
            except ValueError:
                return "unknown card"
            if other not in p["hand"] or other == ctx["cid"]:
                return "that card cannot pay"
            paid = ctx.setdefault("pay_hand", [])
            if other in paid:
                paid.remove(other)
            else:
                paid.append(other)
            return None
        if action_id.startswith("payenergy_"):
            try:
                s, pos = (int(x) for x in
                          action_id[10:].split("_"))
            except ValueError:
                return "unknown energy"
            if (s, pos) not in _energy_positions(p, ctx["space"]):
                return "that energy cannot pay"
            paid = ctx.setdefault("pay_energy", [])
            if [s, pos] in paid:
                paid.remove([s, pos])
            else:
                paid.append([s, pos])
            return None
        if action_id == "confirm_pay":
            paid = len(ctx.get("pay_hand", [])) \
                + len(ctx.get("pay_energy", []))
            if paid != ctx["due"]:
                return f"pay exactly {ctx['due']} card(s)"
            return _confirm_play(g, idx, rng)
        return "choose payment cards"
    if step == "discard":
        if not action_id.startswith("discard_"):
            return "discard down to 7 cards"
        try:
            cid = int(action_id[8:])
        except ValueError:
            return "unknown card"
        if cid not in p["hand"]:
            return "that card is not in your hand"
        p["hand"].remove(cid)
        g["discard"].append(cid)
        _event(g, f"🗑 {p['name']} discarded "
               f"{CARDS[cid]['name']} (hand limit).")
        if len(p["hand"]) <= HAND_LIMIT:
            _end_turn(g, rng)
        return None
    return "unknown step"


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🌳 <b>Reforest lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Reforest, add NPCs if you like, "
                "then ▶️ Start game — or open the Mini App below.")
    nursery = ", ".join(
        CARDS[c]["name"] if c is not None else "—"
        for c in g["nursery"])
    goals = ", ".join(
        f"R{goal['round']} {VISITORS[goal['visitor']]['name']} "
        f"({VISITORS[goal['visitor']]['goal']})"
        for goal in g["goals"]) or "—"
    lines = [f"🌳 <b>Reforest</b> — round {g['round']}/3, "
             f"deck {len(g['deck'])}, nursery: {nursery}",
             f"🦉 Visitors: {goals}"]
    totals = scores(g)
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        canopy = ", ".join(CARDS[cid]["name"]
                           for _, cid in _canopy(p)) or "—"
        visitors = ", ".join(VISITORS[v]["name"]
                             for v in p["visitors"]) or "—"
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐ {totals[i]} · "
            f"✋ {len(p['hand'])} · canopy: {canopy}\n"
            f"   🦉 {visitors}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: "
                     + (", ".join(g["winners"]) or "none"))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: own hand and own stored-energy identities are
    private; deck/visitor-deck order and tucked cards hidden."""
    totals = scores(g) if g["players"] else []
    players = []
    for i, p in enumerate(g["players"]):
        region = []
        for stack in p["region"]:
            region.append([
                {"card": e["card"] if (not e["energy"]
                                       or i == viewer_index)
                 else None,
                 "energy": e["energy"]} for e in stack])
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")),
            "hand": list(p["hand"]) if i == viewer_index else [],
            "hand_count": len(p["hand"]),
            "region": region, "visitors": list(p["visitors"]),
            "score": totals[i],
            "breakdown": score_breakdown(g, i),
        })
    visible = set(c for c in g["nursery"] if c is not None)
    if 0 <= viewer_index < len(g["players"]):
        visible.update(g["players"][viewer_index]["hand"])
    for p in g["players"]:
        visible.update(_region_plants(p))
    if g["discard"]:
        visible.add(g["discard"][-1])
    return {
        "phase": g["phase"], "step": g["step"],
        "current": g["current"], "actor": actor_index(g),
        "starter": g["starter"], "round": g["round"],
        "final": g["final"], "deck_count": len(g["deck"]),
        "discard_count": len(g["discard"]),
        "discard_top": g["discard"][-1] if g["discard"] else None,
        "nursery": list(g["nursery"]),
        "visitor_deck_count": len(g["visitor_deck"]),
        "goals": [{"visitor": goal["visitor"],
                   "round": goal["round"],
                   "tucked": len(goal["tucked"])}
                  for goal in g["goals"]],
        "ctx": {k: v for k, v in (g.get("ctx") or {}).items()},
        "players": players,
        "cards": {str(cid): CARDS[cid] for cid in visible},
        "visitor_cards": {str(vid): VISITORS[vid]
                          for vid in
                          [goal["visitor"] for goal in g["goals"]]
                          + [v for p in g["players"]
                             for v in p["visitors"]]},
        "pending_options": pending_options(g),
        "solo_target": g.get("solo_target"),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _npc_play_value(g, idx, cid, space):
    card = CARDS[cid]
    due = play_cost(g, idx, cid, space)
    value = card["value"] * 1.6 - due * 0.85
    if card["effect_kind"] in ("played", "scoring", "passive",
                               "reaction", "gather"):
        value += 0.7
    top = _top_plant(g["players"][idx]["region"][space])
    if top is not None and not CARDS[top]["shade_tolerant"]:
        value -= CARDS[top]["value"] * 0.8  # it flips to energy
        value += 0.8
    # Elevation bonus: filling the smallest stack of a row.
    p = g["players"][idx]
    row = [s for s in range(6)
           if SPACE_ELEV[s] == SPACE_ELEV[space]]
    if len(_stack_plants(p["region"][space])) == min(
            len(_stack_plants(p["region"][s])) for s in row):
        value += 0.9
    # Visitor race: trait/soil/elevation progress.
    for goal in g["goals"]:
        if goal["round"] == g["round"]:
            kind, _, arg = VISITORS[goal["visitor"]][
                "goal_kind"].partition(":")
            if kind in ("trait", "canopy_trait") \
                    and arg in card["traits"]:
                value += 0.8
            if kind == "soil" and arg in card["soil"]:
                value += 0.8
            if kind == "elev" and SPACE_ELEV[space] == arg:
                value += 0.8
    return value


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    p = g["players"][idx]
    ctx = g.get("ctx") or {}
    step = g["step"]
    opts = [o["id"] for o in pending_options(g)
            if o.get("enabled", True)]
    if step == "choose":
        best, best_action = 0.6, "gather"
        for cid, spaces in playable(g, idx).items():
            for space in spaces:
                value = _npc_play_value(g, idx, cid, space)
                if value > best:
                    best, best_action = value, f"play_{cid}"
        return best_action
    if step == "place":
        cid = ctx["cid"]
        spaces = [s for s in legal_spaces(g, idx, cid)
                  if _affordable(g, idx, cid, s)]
        if not spaces:
            return "cancel"
        space = max(spaces,
                    key=lambda s: _npc_play_value(g, idx, cid, s))
        return f"space_{space}"
    if step == "pay":
        paid = len(ctx.get("pay_hand", [])) \
            + len(ctx.get("pay_energy", []))
        if paid >= ctx["due"]:
            return "confirm_pay"
        # Pay with stored energy first, then cheapest hand cards.
        paid_energy = [tuple(x)
                       for x in ctx.get("pay_energy", [])]
        for s, pos in _energy_positions(p, ctx["space"]):
            if (s, pos) not in paid_energy:
                return f"payenergy_{s}_{pos}"
        hand = [c for c in p["hand"] if c != ctx["cid"]
                and c not in ctx.get("pay_hand", [])]
        if hand:
            cheapest = min(hand, key=lambda c: CARDS[c]["value"])
            return f"payhand_{cheapest}"
        return "cancel"
    if step == "gather":
        nursery = [(i, c) for i, c in enumerate(g["nursery"])
                   if c is not None]
        if nursery and rng.random() < 0.75:
            slot, _ = max(nursery,
                          key=lambda x: CARDS[x[1]]["value"])
            return f"draw_nursery_{slot}"
        if g["deck"]:
            return "draw_deck"
        if nursery:
            return f"draw_nursery_{nursery[0][0]}"
        return "done_gather"
    if step == "solo_discard":
        nursery = [(i, c) for i, c in enumerate(g["nursery"])
                   if c is not None]
        if nursery:
            slot, _ = min(nursery,
                          key=lambda x: CARDS[x[1]]["value"])
            return f"solo_discard_nursery_{slot}"
        return "solo_discard_deck"
    if step == "discard":
        cheapest = min(p["hand"], key=lambda c: CARDS[c]["value"])
        return f"discard_{cheapest}"
    return opts[0] if opts else None


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act
    or the game ends.  on_step (replay ticks) is called once
    before the first NPC decision, then after each decision."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 3000:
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
    "🌳 <b>Reforest</b> (1-4 players) — grow the healthiest "
    "Pacific Northwest forest over 3 rounds.\n"
    "• Setup: 30/50/70/90 plant cards for 1/2/3/4 players, "
    "5 dealt each, a 3-card nursery, and 3 round-end animal "
    "visitors (plants tucked under the first two).\n"
    "• Your turn: <b>Gather</b> up to 2 cards from the deck "
    "and/or nursery (refilled between turns), <b>or Play</b> a "
    "plant into your region — 6 spaces: high (1), middle (2), "
    "low (3). Your first plant must be at low elevation; later "
    "plants grow adjacent to an existing plant or cover a "
    "shorter one, only at an elevation the card allows. Pay its "
    "nutrient cost by discarding hand cards and/or stored "
    "energy from adjacent spaces; covering gives a succession "
    "discount equal to the covered top plant's cost.\n"
    "• Covered shade-intolerant plants flip into stored energy "
    "(worth 1, spendable on adjacent plants); shade-tolerant "
    "plants persist in the understory. Hand limit 7 after your "
    "turn. Plant effects: white when played, green passive, "
    "pink reaction, blue gather, brown when covered, yellow "
    "scoring (canopy only).\n"
    "• A round ends immediately when the plant deck empties: "
    "the visitor goes to the unique best habitat (ties carry it "
    "into the next round), then discard + nursery + tucked "
    "plants shuffle into the new deck. After the 3rd visitor, "
    "play until the starting player's turn comes round again "
    "(solo: 1 more turn; beat the total value of your 30 "
    "plants).\n"
    "• Score: plant values (understory included) + canopy "
    "scoring effects + 1 per stored energy + 5 per visitor + "
    "elevation bonus (2 per plant in the smallest stack of "
    "each row) + 1 per 2 cards left in hand.\n"
    "Commands: /reforest /reforest_join /reforest_join_npc "
    "/reforest_start /reforest_act &lt;action&gt; "
    "/reforest_cancel /reforest_rules /reforest_rematch — "
    "or tap the cards and spaces in the Mini App."
)
