"""Pergola (2025) — engine.

Designers Michal Golab Golebiowski & Przemek Wojtkowiak, Rebel Studio.
Requested in FB-0366 (Annalisa, 2027-01-01) with a BGA table link; the
table itself needs a BGA login, so the material was extracted from the
public BGA release assets (pergola/261023-0759): sprite sheets, client
CSS (stone/lily positions, sprite grids) and client JS (stone insects,
action order). Rules cross-checked against the official rulebook text
(Rebel PDF via rulespal mirror) and the BGA game help page.

Verified from the assets themselves:
- The 63 tools and the 2 components printed on each (decoded by viewing
  PGL_Tools.png cell by cell; the totals match the component supply
  exactly: 11 hollyhocks per colour, 10+10 buttercups, 19 lavender
  leaves, 4 lanterns of each type, 14 double magnolias).
- Leaves: 5 colours x (bee, bee+flutter, butterfly, butterfly+flutter,
  ladybug, ladybug+flutter).
- Cascade stone insects (client JS template) and stone positions (CSS).
- Action order left->right: Insect Flutter, Bird Flight, Water Drip,
  Frog Jump (action board art + client JS tooltips).
- Pond: 7 lilies, 2=ladybug, 4=butterfly, 6=bee, 1/3/5/7 dragonfly.

Reconstructed / simplified (also in assets/pergola/README.md):
- Cascade stream graph: edges inferred from the board art and stone
  positions (the exact graph is server-side on BGA).
- Which dragonfly type sits on which bright lily (BGA assigns it
  server-side): fixed here as 1=hollyhock, 3=magnolia, 5=buttercup,
  7=lavender. Pond adjacency = ring + centre lily, from the art.
- 3-player tool set = shovels + rakes + hoes (the rulebook shows the
  sets only as diagrams; 2p = shovels+hoes and 4p = all four are
  confirmed, 3p follows the holder order).
- Solo variant is not implemented (2-4 players, like several other
  games here omit solo).
- The blue "choose a different action" lantern is offered after
  enriching the garden instead of at tool-pick time (same decision,
  one step later).
- If a component supply runs out, that gain is skipped (the rulebook
  does not address exhaustion; supplies are sized so it is rare).

Everything is public information in Pergola (no hidden hands), so the
group board / chat buttons may show real labels. State is plain
JSON-serialisable dicts; every move validates actor + choice against
pending_options server-side.
"""

import copy
import html
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 4
TURNS = 15

ACTIONS = ["flutter", "bird", "water", "frog"]
ACTION_LABEL = {
    "flutter": "🦋 Insect Flutter",
    "bird": "🐦 Bird Flight",
    "water": "💧 Water Drip",
    "frog": "🐸 Frog Jump",
}

# ------------------------------------------------------------ components
# Component codes: "magnolia:single|double", "hollyhock:blue|red|yellow",
# "buttercup:small|large", "lavender_leaf", "lantern:<type>",
# "bee" | "butterfly" | "ladybug".
INSECTS = ("butterfly", "ladybug", "bee")
INSECT_EMOJI = {"butterfly": "🦋", "ladybug": "🐞", "bee": "🐝"}

M1, M2 = "magnolia:single", "magnolia:double"
HB, HR, HY = "hollyhock:blue", "hollyhock:red", "hollyhock:yellow"
BS, BL = "buttercup:small", "buttercup:large"
LV = "lavender_leaf"
LN_BLUE, LN_PINK = "lantern:blue", "lantern:pink"
LN_MAG, LN_ORANGE = "lantern:magenta", "lantern:orange"
BEE, BFLY, LADY = "bee", "butterfly", "ladybug"

# Tools in BGA sprite order (16x4 sheet, cell = row*16+col). Each entry
# is (cell, [component, component]) exactly as printed on the tool tag.
TOOLS = {
    "shovel": [
        (0, [M2, BL]), (1, [M2, LN_MAG]), (2, [M1, BS]), (3, [HY, LV]),
        (4, [M1, LV]), (5, [BS, LV]), (6, [BL, LV]), (7, [M2, M1]),
        (8, [HB, BS]), (9, [HB, LV]), (10, [HR, HY]), (11, [BL, LN_BLUE]),
        (12, [BL, LN_ORANGE]), (13, [M1, LN_PINK]), (14, [M2, HR]),
    ],
    "rake": [
        (16, [M2, BEE]), (17, [HR, BL]), (18, [M2, LN_BLUE]),
        (19, [BS, LV]), (20, [M1, LV]), (21, [M2, LN_ORANGE]),
        (22, [HB, LADY]), (23, [M2, HB]), (24, [BL, BFLY]), (25, [HY, LV]),
        (26, [M1, LN_MAG]), (27, [M1, HY]), (28, [M1, BS]), (29, [HR, LV]),
        (30, [LV, LN_PINK]),
    ],
    "trowel": [
        (32, [HY, BL]), (33, [BS, LV]), (34, [BL, LN_PINK]),
        (35, [M2, HB]), (36, [LV, BEE]), (37, [M1, HR]), (38, [HB, HR]),
        (39, [LV, BFLY]), (40, [BS, LADY]), (41, [HY, LV]), (42, [M2, HY]),
        (43, [M2, HR]), (44, [LV, LN_ORANGE]), (45, [HB, LN_MAG]),
        (46, [M1, LN_BLUE]),
    ],
    "hoe": [
        (31, [BS, LN_MAG]), (47, [HB, HY]), (48, [BL, LV]), (49, [M2, HB]),
        (50, [HY, BEE]), (51, [HR, LV]), (52, [HR, LN_BLUE]), (53, [HB, LV]),
        (54, [BL, LADY]), (55, [HR, BS]), (56, [HR, LADY]), (57, [BS, BFLY]),
        (58, [M1, BFLY]), (59, [HY, LN_ORANGE]), (60, [M1, BEE]),
        (61, [M2, HY]), (62, [HB, LN_PINK]), (63, [M2, LV]),
    ],
}
TOOL_SETS = {
    2: ["shovel", "hoe"],
    3: ["shovel", "rake", "hoe"],
    4: ["shovel", "rake", "trowel", "hoe"],
}

SUPPLY = {
    M1: 12, M2: 14, HB: 11, HR: 11, HY: 11, BS: 10, BL: 10, LV: 19,
    "lavender_flower": 9, "dragonfly_small": 9,
    LN_BLUE: 4, LN_PINK: 4, LN_MAG: 4, LN_ORANGE: 4,
    BFLY: 30, LADY: 30, BEE: 40,
}

LEAF_COLORS = ["green", "pink", "orange", "red", "yellow"]
# Leaf sheet 5 cols (colours) x 6 rows, row -> (insect, flutter?)
LEAF_ROWS = [(BEE, False), (BEE, True), (BFLY, False), (BFLY, True),
             (LADY, False), (LADY, True)]

# Pond: lily -> insect or dragonfly requirement type.
LILIES = {1: "hollyhock", 2: LADY, 3: "magnolia", 4: BFLY,
          5: "buttercup", 6: BEE, 7: "lavender_leaf"}
DRAGONFLY_LILIES = (1, 3, 5, 7)
LILY_ADJ = {
    1: [2, 6, 7], 2: [1, 3, 7], 3: [2, 4, 7], 4: [3, 5, 7],
    5: [4, 6, 7], 6: [1, 5, 7], 7: [1, 2, 3, 4, 5, 6],
}
DRAGONFLY_REQ_LABEL = {
    "hollyhock": "≥4 hollyhocks", "magnolia": "≥4 magnolias",
    "buttercup": "≥4 buttercups", "lavender_leaf": "≥4 lavender leaves",
}

# Cascade: stone -> insect gained on landing (BGA client template).
STONE_INSECT = {
    1: BFLY, 2: BFLY, 3: BEE, 4: LADY, 5: BEE, 6: LADY, 7: BEE,
    8: BFLY, 9: BEE, 10: LADY, 11: LADY, 12: BFLY, 13: LADY,
    14: LADY, 15: BEE,
}
# Stone positions from BGA CSS (x, y in cascade box), for the Mini App.
STONE_POS = {
    1: (65, 149), 2: (109, 160), 3: (172, 129), 4: (24, 222),
    5: (82, 217), 6: (179, 195), 7: (126, 253), 8: (209, 246),
    9: (15, 283), 10: (155, 297), 11: (210, 288), 12: (6, 357),
    13: (90, 343), 14: (135, 338), 15: (220, 360),
}
# Stream graph inferred from the board art (see docstring).
# 0 = starting spot, "bonus" = bottom (claim a cascade bonus).
STONE_NEXT = {
    0: [1, 2, 3], 1: [4, 5], 2: [5, 7], 3: [6, 8], 4: [9],
    5: [9, 7], 6: [7, 8], 7: [10, 13, 14], 8: [11], 9: [12],
    10: [14, 15], 11: [15], 12: ["bonus"], 13: ["bonus"],
    14: ["bonus"], 15: ["bonus"],
}
CASCADE_BONUSES = ["dragonfly", "set", "honey"]
CASCADE_BONUS_LABEL = {
    "dragonfly": "1 per dragonfly",
    "set": "1 per 🦋+🐞+🐝 set",
    "honey": "2 per filled honey pot",
}
HONEY_TYPES = ["lantern", "ladybug", "butterfly", "leaves"]
HONEY_LABEL = {
    "lantern": "1 per lantern", "ladybug": "1 per 🐞",
    "butterfly": "1 per 🦋", "leaves": "1 per 2 leaves",
}
HONEY_THRESHOLDS = [4, 7, 9]  # bees on buttercups for pot 1/2/3

COMP_LABEL = {
    M1: "🌸 magnolia (single)", M2: "🌸 magnolia (double)",
    HB: "💙 blue hollyhock", HR: "❤️ red hollyhock",
    HY: "💛 yellow hollyhock",
    BS: "🩷 small buttercup", BL: "💙 large buttercup",
    LV: "🌿 lavender leaf",
    LN_BLUE: "🏮 blue lantern (choose action)",
    LN_PINK: "🏮 pink lantern (extra drip)",
    LN_MAG: "🏮 magenta lantern (+1 insect)",
    LN_ORANGE: "🏮 orange lantern (extra jump)",
    BEE: "🐝 bee", BFLY: "🦋 butterfly", LADY: "🐞 ladybug",
    "lavender_flower": "🪻 lavender flower",
    "dragonfly_small": "🪽 small dragonfly",
}


# ------------------------------------------------------------------ setup
def new_player(user_id, name):
    return {
        "user_id": user_id, "name": name,
        "hollyhock": {"blue": [], "red": [], "yellow": []},  # [butterfly?]
        "magnolia": [],       # [{type, level, ladybug}]
        "buds": [],           # free bud levels waiting for a magnolia
        "buttercups": [],     # [{size, bees}]
        "lavender_leaves": 0,
        "lavender_pairs": [],  # [{bonus: flower|dragonfly|None, bees}]
        "flying": {BFLY: 0, LADY: 0, BEE: 0},
        "lanterns": [],       # [{type, used}]
        "leaves": [],         # leaf colours on the birdhouse
        "frog": None,         # lily number or None (in garden)
        "dragonflies": [],    # sizes: small|medium|large
        "dragonfly_types": [],  # requirement types already earned
        "drops": [0, 0],      # stone numbers, "bonus" when finished
        "cascade_bonuses": [],
        "honey": [],          # filled pot types, in fill order
        "tools": 0,
    }


def new_game(chat_id, user_id, name):
    return {
        "chat_id": chat_id, "created_by": user_id, "phase": "lobby",
        "players": [new_player(user_id, name)], "events": [],
        "current": 0, "stage": "lobby", "queue": [], "slots": [],
        "deck": [], "leaf_piles": [[], [], []], "pond": {},
        "supply": dict(SUPPLY), "picked_slot": None,
        "picked_action": None, "scores": None,
    }


def _log(g, text):
    g["events"] = (g.get("events") or [])[-59:] + [text]


def start_game(g, rng=None):
    if g["phase"] != "lobby":
        return "Already started."
    n = len(g["players"])
    if n < MIN_PLAYERS:
        return f"Pergola needs at least {MIN_PLAYERS} players."
    if n > MAX_PLAYERS:
        return f"Pergola is {MIN_PLAYERS}-{MAX_PLAYERS} players."
    rng = rng or random
    for p in g["players"]:
        fresh = new_player(p["user_id"], p["name"])
        for k in ("npc", "is_npc"):
            if k in p:
                fresh[k] = p[k]
        p.clear()
        p.update(fresh)
    g["supply"] = dict(SUPPLY)
    # Tools: shuffle each type separately, stack in holder order; the
    # first 4 shovels go above the action board.
    deck = []
    for tool_type in TOOL_SETS[n]:
        tools = [{"type": tool_type, "cell": cell, "comps": list(comps)}
                 for cell, comps in TOOLS[tool_type]]
        rng.shuffle(tools)
        deck.extend(tools)
    g["slots"] = deck[:4]
    g["deck"] = deck[4:]
    # Leaves: 30 shuffled into 3 piles of 10.
    leaves = [{"color": LEAF_COLORS[c], "insect": ins, "flutter": fl,
               "cell": [c, r]}
              for r, (ins, fl) in enumerate(LEAF_ROWS) for c in range(5)]
    rng.shuffle(leaves)
    g["leaf_piles"] = [leaves[i * 10:(i + 1) * 10] for i in range(3)]
    # Pond dragonfly stacks (top first).
    stack = (["large", "medium", "medium"] if n == 4
             else ["large", "medium"])
    g["pond"] = {str(lily): list(stack) for lily in DRAGONFLY_LILIES}
    g["current"] = 0
    g["phase"] = "playing"
    g["stage"] = "pick"
    g["queue"] = []
    g["scores"] = None
    _log(g, f"🌿 Pergola started with {n} gardeners — 15 turns each!")
    return None


def actor_index(g):
    if g.get("phase") != "playing":
        return None
    return g.get("current", 0)


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ---------------------------------------------------------------- scoring
def _insect_counts(p):
    counts = dict(p["flying"])
    for col in p["hollyhock"].values():
        counts[BFLY] += sum(1 for b in col if b)
    counts[LADY] += sum(1 for m in p["magnolia"] if m["ladybug"])
    counts[BEE] += sum(b["bees"] for b in p["buttercups"])
    counts[BEE] += sum(pr["bees"] for pr in p["lavender_pairs"])
    return counts


def score_breakdown(p):
    out = {}
    counts = sorted((len(c) for c in p["hollyhock"].values()),
                    reverse=True)
    holly = 0
    # sets of 3 colours = 6, of 2 = 3, single = 1 (greedy by level)
    levels = [sum(1 for c in counts if c > i)
              for i in range(max(counts or [0]))]
    for lv in levels:
        holly += {3: 6, 2: 3, 1: 1}.get(lv, 0)
    out["hollyhock"] = holly
    out["butterfly"] = sum(
        1 if i == 0 else 2 if i < 3 else 3
        for col in p["hollyhock"].values()
        for i, b in enumerate(col) if b)
    out["magnolia"] = sum(
        1 if m["level"] <= 3 else 2 if m["level"] == 4 else 3
        for m in p["magnolia"])
    by_level = {}
    for m in p["magnolia"]:
        if m["ladybug"]:
            by_level[m["level"]] = by_level.get(m["level"], 0) + 1
    out["ladybug"] = sum(min(c, 3) * c for c in by_level.values())
    small = sum(1 for b in p["buttercups"] if b["size"] == "small")
    large = sum(1 for b in p["buttercups"] if b["size"] == "large")
    out["buttercup"] = 3 * min(small, large)
    bee = 0
    for b in p["buttercups"]:
        if b["size"] == "small" and b["bees"] >= 1:
            bee += 2
        elif b["size"] == "large" and b["bees"] >= 2:
            bee += 4
    bee += 8 * sum(1 for pr in p["lavender_pairs"]
                   if pr["bonus"] == "flower" and pr["bees"] >= 3)
    out["bee"] = bee
    out["lavender"] = 2 * p["lavender_leaves"]
    out["dragonfly"] = sum({"small": 1, "medium": 3, "large": 5}[d]
                            for d in p["dragonflies"])
    out["leaves"] = len(set(p["leaves"]))
    insects = _insect_counts(p)
    honey = 0
    for pot in p["honey"]:
        if pot == "lantern":
            honey += len(p["lanterns"])
        elif pot == "ladybug":
            honey += insects[LADY]
        elif pot == "butterfly":
            honey += insects[BFLY]
        elif pot == "leaves":
            honey += len(p["leaves"]) // 2
    out["honey"] = honey
    cascade = 0
    for bonus in p["cascade_bonuses"]:
        if bonus == "dragonfly":
            cascade += len(p["dragonflies"])
        elif bonus == "set":
            cascade += min(insects.values())
        elif bonus == "honey":
            cascade += 2 * len(p["honey"])
    out["cascade"] = cascade
    out["total"] = sum(out.values())
    return out


# ------------------------------------------------------------- placements
def _spots_for(p, insect):
    """Free placement spots: list of (spot_id, label)."""
    spots = []
    if insect == BFLY:
        for color, col in p["hollyhock"].items():
            for i, taken in enumerate(col):
                if not taken:
                    spots.append((f"holly:{color}:{i}",
                                  f"🦋 on {color} hollyhock level {i+1}"))
    elif insect == LADY:
        for i, m in enumerate(p["magnolia"]):
            if not m["ladybug"]:
                spots.append((f"mag:{i}",
                              f"🐞 on magnolia level {m['level']}"))
    elif insect == BEE:
        for i, b in enumerate(p["buttercups"]):
            cap = 1 if b["size"] == "small" else 2
            if b["bees"] < cap:
                spots.append((f"cup:{i}",
                              f"🐝 on {b['size']} buttercup "
                              f"({b['bees']}/{cap} bees)"))
        for i, pr in enumerate(p["lavender_pairs"]):
            if pr["bonus"] == "flower" and pr["bees"] < 3:
                spots.append((f"lav:{i}",
                              f"🐝 on lavender flower ({pr['bees']}/3 bees)"))
    return spots


def _place_insect(p, insect, spot):
    if spot == "flying":
        p["flying"][insect] += 1
        return
    kind, _, rest = spot.partition(":")
    if kind == "holly":
        color, _, i = rest.partition(":")
        p["hollyhock"][color][int(i)] = True
    elif kind == "mag":
        p["magnolia"][int(rest)]["ladybug"] = True
    elif kind == "cup":
        p["buttercups"][int(rest)]["bees"] += 1
    elif kind == "lav":
        p["lavender_pairs"][int(rest)]["bees"] += 1


def _remove_insect(p, insect, spot):
    if spot == "flying":
        p["flying"][insect] -= 1
        return
    kind, _, rest = spot.partition(":")
    if kind == "holly":
        color, _, i = rest.partition(":")
        p["hollyhock"][color][int(i)] = False
    elif kind == "mag":
        p["magnolia"][int(rest)]["ladybug"] = False
    elif kind == "cup":
        p["buttercups"][int(rest)]["bees"] -= 1
    elif kind == "lav":
        p["lavender_pairs"][int(rest)]["bees"] -= 1


def _insect_locations(p):
    """Occupied spots: list of (insect, spot_id, label)."""
    out = []
    for ins in INSECTS:
        if p["flying"][ins]:
            out.append((ins, "flying",
                        f"{INSECT_EMOJI[ins]} flying ({p['flying'][ins]})"))
    for color, col in p["hollyhock"].items():
        for i, taken in enumerate(col):
            if taken:
                out.append((BFLY, f"holly:{color}:{i}",
                            f"🦋 {color} hollyhock level {i+1}"))
    for i, m in enumerate(p["magnolia"]):
        if m["ladybug"]:
            out.append((LADY, f"mag:{i}", f"🐞 magnolia level {m['level']}"))
    for i, b in enumerate(p["buttercups"]):
        if b["bees"]:
            out.append((BEE, f"cup:{i}",
                        f"🐝 {b['size']} buttercup ({b['bees']} bees)"))
    for i, pr in enumerate(p["lavender_pairs"]):
        if pr["bees"]:
            out.append((BEE, f"lav:{i}",
                        f"🐝 lavender flower ({pr['bees']} bees)"))
    return out


def _bees_on_buttercups(p):
    return sum(b["bees"] for b in p["buttercups"])


def _honey_pending(p):
    return (len(p["honey"]) < 3
            and _bees_on_buttercups(p) >= HONEY_THRESHOLDS[len(p["honey"])])


def _has_lantern(p, lantern_type):
    return any(l["type"] == lantern_type and not l["used"]
               for l in p["lanterns"])


def _use_lantern(p, lantern_type):
    for l in p["lanterns"]:
        if l["type"] == lantern_type and not l["used"]:
            l["used"] = True
            return True
    return False


# ------------------------------------------------------------- task queue
def _gain(g, p, comp, no_lantern=False):
    """Queue a component gain at the front of the queue."""
    g["queue"].insert(0, {"kind": "gain", "comp": comp,
                          "no_lantern": no_lantern})


def _after_gain(g, p, comp, no_lantern):
    """Follow-ups after a component lands: magenta lantern, honey pot."""
    if comp in INSECTS and not no_lantern and _has_lantern(p, "magenta") \
            and g["supply"].get(comp, 0) > 0:
        g["queue"].insert(0, {"kind": "lantern_magenta", "insect": comp})
    if _honey_pending(p) and not any(
            t["kind"] == "honey" for t in g["queue"]):
        g["queue"].insert(0, {"kind": "honey"})


def _apply_gain(g, p, comp, spot=None, bud=None):
    """Actually place a component. Returns error or None."""
    if g["supply"].get(comp, 0) <= 0:
        _log(g, f"⚠️ No {COMP_LABEL.get(comp, comp)} left in supply.")
        return None
    if comp in INSECTS:
        g["supply"][comp] -= 1
        _place_insect(p, comp, spot or "flying")
        return None
    if comp.startswith("hollyhock:"):
        color = comp.split(":")[1]
        g["supply"][comp] -= 1
        p["hollyhock"][color].append(False)
        return None
    if comp.startswith("buttercup:"):
        g["supply"][comp] -= 1
        p["buttercups"].append({"size": comp.split(":")[1], "bees": 0})
        return None
    if comp.startswith("magnolia:"):
        kind = comp.split(":")[1]
        if not p["magnolia"]:
            level = 1
        else:
            if bud is None:
                return "Choose a bud for the magnolia."
            if bud not in p["buds"]:
                return "That bud is not free."
            p["buds"].remove(bud)
            level = bud
        g["supply"][comp] -= 1
        p["magnolia"].append({"type": kind, "level": level,
                               "ladybug": False})
        p["buds"].extend([level + 1] * (2 if kind == "double" else 1))
        p["buds"].sort()
        return None
    if comp == LV:
        g["supply"][comp] -= 1
        p["lavender_leaves"] += 1
        if p["lavender_leaves"] % 2 == 0:
            p["lavender_pairs"].append({"bonus": None, "bees": 0})
            g["queue"].insert(0, {"kind": "lavender",
                                  "pair": len(p["lavender_pairs"]) - 1})
        return None
    if comp.startswith("lantern:"):
        g["supply"][comp] -= 1
        p["lanterns"].append({"type": comp.split(":")[1], "used": False})
        return None
    return f"Unknown component {comp}."


def _queue_action(g, action):
    task = {"kind": "action", "action": action}
    if action == "flutter":
        task.update({"remaining": 2, "source": None})
    g["queue"].append(task)


def _end_turn(g):
    p = g["players"][g["current"]]
    p["tools"] += 1
    # Clean up: slide remaining tools right to fill the gap, draw a new
    # tool above the Insect Flutter space (leftmost slot).
    slot = g.get("picked_slot")
    if slot is not None and g["slots"][slot] is None:
        tools = [t for t in g["slots"] if t is not None]
        new_tool = g["deck"].pop(0) if g["deck"] else None
        g["slots"] = ([new_tool] + tools) if new_tool else tools + [None]
        g["slots"] = (g["slots"] + [None] * 4)[:4]
    g["picked_slot"] = None
    g["picked_action"] = None
    if all(pl["tools"] >= TURNS for pl in g["players"]):
        g["phase"] = "game_end"
        g["stage"] = "game_end"
        g["scores"] = [score_breakdown(pl) for pl in g["players"]]
        best = max(s["total"] for s in g["scores"])
        winners = [g["players"][i]["name"]
                   for i, s in enumerate(g["scores"]) if s["total"] == best]
        _log(g, f"🏆 Game over! {' & '.join(winners)} win"
                f"{'s' if len(winners) == 1 else ''} with {best} points.")
        return
    g["current"] = (g["current"] + 1) % len(g["players"])
    g["stage"] = "pick"
    _log(g, f"🌿 {g['players'][g['current']]['name']}'s turn "
            f"({g['players'][g['current']]['tools'] + 1}/{TURNS}).")


def _advance(g):
    """Auto-resolve queue heads that need no decision; end turn if empty."""
    guard = 0
    while g["phase"] == "playing" and guard < 100:
        guard += 1
        if g["stage"] == "pick":
            return
        if not g["queue"]:
            _end_turn(g)
            return
        task = g["queue"][0]
        p = g["players"][g["current"]]
        if task["kind"] == "gain":
            comp = task["comp"]
            if comp in INSECTS:
                if g["supply"].get(comp, 0) <= 0:
                    g["queue"].pop(0)
                    _log(g, f"⚠️ No {COMP_LABEL[comp]} left in supply.")
                    continue
                return  # placement choice (flying always available)
            if comp.startswith("magnolia:") and p["magnolia"] \
                    and len(set(p["buds"])) > 1:
                return  # bud choice
            g["queue"].pop(0)
            bud = p["buds"][0] if p["buds"] else None
            _apply_gain(g, p, comp, bud=bud)
            _after_gain(g, p, comp, task.get("no_lantern"))
            continue
        if task["kind"] == "honey" and not _honey_pending(p):
            g["queue"].pop(0)
            continue
        if task["kind"] == "lantern_magenta" and (
                not _has_lantern(p, "magenta")
                or g["supply"].get(task["insect"], 0) <= 0):
            g["queue"].pop(0)
            continue
        if task["kind"] == "lavender":
            pair = p["lavender_pairs"][task["pair"]]
            if pair["bonus"] is not None:
                g["queue"].pop(0)
                continue
            if g["supply"].get("lavender_flower", 0) <= 0 \
                    and g["supply"].get("dragonfly_small", 0) <= 0:
                pair["bonus"] = "none"
                g["queue"].pop(0)
                continue
            return
        return


# ------------------------------------------------------------ options
def _opt(oid, label, **extra):
    o = {"id": oid, "label": label, "enabled": True}
    o.update(extra)
    return o


def _frog_options(g, p):
    opts = []
    targets = list(range(1, 8)) if p["frog"] is None \
        else LILY_ADJ[p["frog"]]
    for lily in targets:
        kind = LILIES[lily]
        if lily in DRAGONFLY_LILIES:
            req = kind
            have = _req_count(p, req)
            label = (f"🐸 Jump to dragonfly lily {lily} "
                     f"({DRAGONFLY_REQ_LABEL[req]}: you have {have})")
            if have < 4:
                continue
            stack = g["pond"].get(str(lily)) or []
            if stack and req not in p["dragonfly_types"]:
                label += f" — take {stack[0]} dragonfly"
            opts.append(_opt(f"frog:{lily}", label, lily=lily))
        else:
            opts.append(_opt(f"frog:{lily}",
                             f"🐸 Jump to lily {lily} — gain "
                             f"{INSECT_EMOJI[kind]}", lily=lily))
    if not opts:
        # Every adjacent lily is a dragonfly lily whose requirement is
        # not met: the jump is simply lost.
        opts.append(_opt("frog:pass",
                         "🐸 No valid jump (requirements not met)"))
    return opts


def _req_count(p, req):
    if req == "hollyhock":
        return sum(len(c) for c in p["hollyhock"].values())
    if req == "magnolia":
        return len(p["magnolia"])
    if req == "buttercup":
        return len(p["buttercups"])
    if req == "lavender_leaf":
        return p["lavender_leaves"]
    return 0


def _water_options(g, p):
    opts = []
    for drop in (0, 1):
        stone = p["drops"][drop]
        if stone == "bonus":
            continue
        for nxt in STONE_NEXT[stone]:
            if nxt != "bonus" and p["drops"][1 - drop] == nxt:
                continue
            if nxt == "bonus":
                label = f"💧 Drop {drop+1} reaches the bottom — bonus!"
            else:
                label = (f"💧 Drop {drop+1} → stone {nxt} "
                         f"(gain {INSECT_EMOJI[STONE_INSECT[nxt]]})")
            opts.append(_opt(f"water:{drop}:{nxt}", label,
                             drop=drop, stone=nxt))
    if not opts:
        for ins in INSECTS:
            opts.append(_opt(f"water:any:{ins}",
                             f"💧 Both drops at the bottom — take "
                             f"{INSECT_EMOJI[ins]}", insect=ins))
    return opts


def _flutter_options(g, p, task):
    opts = [_opt("flutter:done",
                 f"🦋 Done fluttering ({task['remaining']} left)")]
    if task["remaining"] <= 0:
        return opts
    if task.get("source"):
        ins, src = task["source"]
        for spot, label in _spots_for(p, ins):
            if spot != src:
                opts.append(_opt(f"flutter:dst:{spot}",
                                 f"→ {label}", spot=spot))
        opts.append(_opt("flutter:back", "↩️ Pick another insect"))
        return opts
    for ins, spot, label in _insect_locations(p):
        # only offer sources that have somewhere to go
        dests = [s for s, _ in _spots_for(p, ins) if s != spot]
        if dests:
            opts.append(_opt(f"flutter:src:{ins}:{spot}",
                             f"Move {label}", insect=ins, spot=spot))
    return opts


def pending_options(g):
    if g.get("phase") != "playing":
        return []
    p = g["players"][g["current"]]
    if g["stage"] == "pick":
        opts = []
        for i, tool in enumerate(g["slots"]):
            if tool is None:
                continue
            comps = " + ".join(COMP_LABEL[c] for c in tool["comps"])
            opts.append(_opt(
                f"tool:{i}",
                f"{tool['type'].title()} → {ACTION_LABEL[ACTIONS[i]]}: "
                f"{comps}", slot=i, tool=tool))
        return opts
    if not g["queue"]:
        return []
    task = g["queue"][0]
    kind = task["kind"]
    if kind == "gain":
        comp = task["comp"]
        if comp in INSECTS:
            opts = [_opt(f"place:{spot}", label, spot=spot)
                    for spot, label in _spots_for(p, comp)]
            opts.append(_opt("place:flying",
                             f"{INSECT_EMOJI[comp]} Leave flying",
                             spot="flying"))
            return opts
        if comp.startswith("magnolia:"):
            return [_opt(f"bud:{lv}",
                         f"🌸 Grow magnolia at level {lv}", bud=lv)
                    for lv in sorted(set(p["buds"]))]
        return []
    if kind == "lavender":
        opts = []
        if g["supply"].get("lavender_flower", 0) > 0:
            opts.append(_opt("lavender:flower",
                             "🪻 Take a lavender flower (3 bee spots)"))
        if g["supply"].get("dragonfly_small", 0) > 0:
            opts.append(_opt("lavender:dragonfly",
                             "🪽 Take a small dragonfly (1 pt)"))
        return opts
    if kind == "honey":
        return [_opt(f"honey:{t}",
                     f"🍯 Fill honey pot: {HONEY_LABEL[t]}", pot=t)
                for t in HONEY_TYPES if t not in p["honey"]]
    if kind == "lantern_magenta":
        ins = task["insect"]
        return [
            _opt("lantern:use",
                 f"🏮 Use magenta lantern: take another "
                 f"{INSECT_EMOJI[ins]}"),
            _opt("lantern:skip", "Keep the lantern"),
        ]
    if kind == "lantern_extra":
        what = "Water Drip" if task["action"] == "water" else "Frog Jump"
        return [
            _opt("lantern:use", f"🏮 Use lantern: another {what}"),
            _opt("lantern:skip", "Keep the lantern"),
        ]
    if kind == "action_choice":
        opts = [_opt("action:keep",
                     f"Perform {ACTION_LABEL[g['picked_action']]} "
                     f"(keep blue lantern)")]
        for action in ACTIONS:
            if action != g["picked_action"]:
                opts.append(_opt(f"action:{action}",
                                 f"🏮 Blue lantern: {ACTION_LABEL[action]} "
                                 f"instead"))
        return opts
    if kind == "insect_choice":
        return [_opt(f"insect:{ins}", f"Take {INSECT_EMOJI[ins]} "
                      f"{ins}", insect=ins) for ins in INSECTS]
    if kind == "bonus_choice":
        return [_opt(f"bonus:{b}",
                     f"💧 Cascade bonus: {CASCADE_BONUS_LABEL[b]}",
                     bonus=b)
                for b in CASCADE_BONUSES if b not in p["cascade_bonuses"]]
    if kind == "action":
        action = task["action"]
        if action == "flutter":
            return _flutter_options(g, p, task)
        if action == "bird":
            opts = []
            for i, pile in enumerate(g["leaf_piles"]):
                if pile:
                    leaf = pile[-1]
                    label = (f"🐦 Leaf pile {i+1}: {leaf['color']} leaf "
                             f"→ {INSECT_EMOJI[leaf['insect']]}")
                    if leaf["flutter"]:
                        label += " + flutter"
                    opts.append(_opt(f"leaf:{i}", label, pile=i,
                                     leaf=leaf))
            if not opts:
                return [_opt(f"insect:{ins}",
                             f"🐦 No leaves left — take "
                             f"{INSECT_EMOJI[ins]}", insect=ins)
                        for ins in INSECTS]
            return opts
        if action == "frog":
            return _frog_options(g, p)
        if action == "water":
            return _water_options(g, p)
    return []


def hint(g):
    if g.get("phase") == "lobby":
        return "Waiting for gardeners…"
    if g.get("phase") == "game_end":
        return "Game over — final scores below."
    p = g["players"][g["current"]]
    if g["stage"] == "pick":
        return (f"{p['name']}: pick a tool — you gain its 2 components "
                f"and perform the action under it.")
    if not g["queue"]:
        return ""
    task = g["queue"][0]
    kind = task["kind"]
    if kind == "gain":
        comp = task["comp"]
        if comp in INSECTS:
            return (f"{p['name']}: place the {INSECT_EMOJI[comp]} "
                    f"{comp} (tap a spot, or leave it flying).")
        return f"{p['name']}: choose a bud for the magnolia."
    if kind == "lavender":
        return f"{p['name']}: lavender pair complete — flower or dragonfly?"
    if kind == "honey":
        return (f"{p['name']}: {_bees_on_buttercups(p)} bees on "
                f"buttercups — fill a honey pot!")
    if kind in ("lantern_magenta", "lantern_extra"):
        return f"{p['name']}: use a lantern?"
    if kind == "action_choice":
        return f"{p['name']}: blue lantern — perform a different action?"
    if kind == "insect_choice":
        return f"{p['name']}: choose an insect."
    if kind == "bonus_choice":
        return f"{p['name']}: choose your cascade bonus."
    if kind == "action":
        action = task["action"]
        if action == "flutter":
            if task.get("source"):
                return f"{p['name']}: tap where the insect lands."
            return (f"{p['name']}: flutter up to {task['remaining']} "
                    f"insect(s) — tap one, then its new spot.")
        if action == "bird":
            return f"{p['name']}: take the top leaf from a pile."
        if action == "frog":
            return f"{p['name']}: jump your frog to a lily."
        if action == "water":
            return f"{p['name']}: move a water drop down the cascade."
    return ""


# ------------------------------------------------------------------ moves
def apply_action(g, idx, choice, rng=None):
    if g.get("phase") != "playing":
        return "Game is not running."
    if idx != g["current"]:
        return "Not your turn."
    opts = pending_options(g)
    if choice not in [o["id"] for o in opts]:
        return "That move is not available."
    p = g["players"][idx]

    if g["stage"] == "pick":
        slot = int(choice.split(":")[1])
        tool = g["slots"][slot]
        g["slots"][slot] = None
        g["picked_slot"] = slot
        g["picked_action"] = ACTIONS[slot]
        g["stage"] = "turn"
        _log(g, f"🛠️ {p['name']} takes the {tool['type']} above "
                f"{ACTION_LABEL[ACTIONS[slot]]} "
                f"({' + '.join(COMP_LABEL[c] for c in tool['comps'])}).")
        # Enrich (components in any order — queue keeps printed order;
        # placement choices are still the player's), then the action.
        g["queue"] = [{"kind": "gain", "comp": c, "no_lantern": False}
                      for c in tool["comps"]]
        if _has_lantern(p, "blue"):
            g["queue"].append({"kind": "action_choice"})
        else:
            _queue_action(g, ACTIONS[slot])
        _advance(g)
        return None

    task = g["queue"][0]
    kind = task["kind"]

    if kind == "gain":
        comp = task["comp"]
        if comp in INSECTS:
            spot = choice.split(":", 1)[1]
            g["queue"].pop(0)
            _apply_gain(g, p, comp, spot=spot)
            _log(g, f"{INSECT_EMOJI[comp]} {p['name']} places a {comp}"
                    f"{' (flying)' if spot == 'flying' else ''}.")
            _after_gain(g, p, comp, task.get("no_lantern"))
        else:  # magnolia bud
            bud = int(choice.split(":")[1])
            g["queue"].pop(0)
            err = _apply_gain(g, p, comp, bud=bud)
            if err:
                g["queue"].insert(0, task)
                return err
            _log(g, f"🌸 {p['name']} grows a magnolia at level {bud}.")
            _after_gain(g, p, comp, task.get("no_lantern"))
        _advance(g)
        return None

    if kind == "lavender":
        pair = p["lavender_pairs"][task["pair"]]
        g["queue"].pop(0)
        if choice == "lavender:flower":
            g["supply"]["lavender_flower"] -= 1
            pair["bonus"] = "flower"
            _log(g, f"🪻 {p['name']} takes a lavender flower.")
        else:
            g["supply"]["dragonfly_small"] -= 1
            pair["bonus"] = "dragonfly"
            p["dragonflies"].append("small")
            _log(g, f"🪽 {p['name']} takes a small dragonfly.")
        _advance(g)
        return None

    if kind == "honey":
        pot = choice.split(":")[1]
        g["queue"].pop(0)
        p["honey"].append(pot)
        _log(g, f"🍯 {p['name']} fills a honey pot ({HONEY_LABEL[pot]}).")
        _advance(g)
        return None

    if kind == "lantern_magenta":
        g["queue"].pop(0)
        if choice == "lantern:use":
            _use_lantern(p, "magenta")
            _log(g, f"🏮 {p['name']} uses a magenta lantern.")
            _gain(g, p, task["insect"], no_lantern=True)
        _advance(g)
        return None

    if kind == "lantern_extra":
        g["queue"].pop(0)
        if choice == "lantern:use":
            _use_lantern(p, task["lantern"])
            _log(g, f"🏮 {p['name']} uses a lantern for another "
                    f"{ACTION_LABEL[task['action']]}.")
            g["queue"].insert(0, {"kind": "action",
                                  "action": task["action"]})
        _advance(g)
        return None

    if kind == "action_choice":
        g["queue"].pop(0)
        action = g["picked_action"] if choice == "action:keep" \
            else choice.split(":")[1]
        if choice != "action:keep":
            _use_lantern(p, "blue")
            _log(g, f"🏮 {p['name']} uses the blue lantern: "
                    f"{ACTION_LABEL[action]} instead.")
        _queue_action(g, action)
        _advance(g)
        return None

    if kind == "insect_choice":
        ins = choice.split(":")[1]
        g["queue"].pop(0)
        _gain(g, p, ins)
        _advance(g)
        return None

    if kind == "bonus_choice":
        bonus = choice.split(":")[1]
        g["queue"].pop(0)
        p["cascade_bonuses"].append(bonus)
        _log(g, f"💧 {p['name']} claims the cascade bonus: "
                f"{CASCADE_BONUS_LABEL[bonus]}.")
        _advance(g)
        return None

    if kind == "action":
        return _apply_action_task(g, p, task, choice)
    return "Unknown state."


def _finish_action(g, p, task):
    """After an action resolves: offer pink/orange lantern extra."""
    action = task["action"]
    lantern = {"water": "pink", "frog": "orange"}.get(action)
    if lantern and _has_lantern(p, lantern):
        if action == "frog" and not _frog_options(g, p):
            pass
        else:
            g["queue"].insert(0, {"kind": "lantern_extra",
                                  "action": action, "lantern": lantern})
    _advance(g)


def _apply_action_task(g, p, task, choice):
    action = task["action"]
    if action == "flutter":
        if choice == "flutter:done":
            g["queue"].pop(0)
            _advance(g)
            return None
        if choice == "flutter:back":
            task["source"] = None
            return None
        if choice.startswith("flutter:src:"):
            _, _, ins, spot = choice.split(":", 3)
            task["source"] = [ins, spot]
            return None
        if choice.startswith("flutter:dst:"):
            dst = choice.split(":", 2)[2]
            ins, src = task["source"]
            _remove_insect(p, ins, src)
            _place_insect(p, ins, dst)
            task["source"] = None
            task["remaining"] -= 1
            _log(g, f"🦋 {p['name']} flutters a {ins}.")
            if _honey_pending(p):
                g["queue"].insert(0, {"kind": "honey"})
            if task["remaining"] <= 0:
                # remove the flutter task (now behind any honey task)
                g["queue"].remove(task)
            _advance(g)
            return None
        return "Bad flutter choice."

    if action == "bird":
        g["queue"].pop(0)
        if choice.startswith("insect:"):
            _gain(g, p, choice.split(":")[1])
            _advance(g)
            return None
        pile = int(choice.split(":")[1])
        leaf = g["leaf_piles"][pile].pop()
        p["leaves"].append(leaf["color"])
        _log(g, f"🐦 {p['name']} takes a {leaf['color']} leaf "
                f"(gain {INSECT_EMOJI[leaf['insect']]}"
                f"{' + flutter' if leaf['flutter'] else ''}).")
        # Gain first, then the optional 1-insect flutter.
        if leaf["flutter"]:
            g["queue"].insert(0, {"kind": "action", "action": "flutter",
                                  "remaining": 1, "source": None})
        _gain(g, p, leaf["insect"])
        _advance(g)
        return None

    if action == "frog":
        if choice == "frog:pass":
            g["queue"].pop(0)
            _log(g, f"🐸 {p['name']}'s frog cannot jump anywhere.")
            _advance(g)
            return None
        lily = int(choice.split(":")[1])
        g["queue"].pop(0)
        p["frog"] = lily
        kind = LILIES[lily]
        if lily in DRAGONFLY_LILIES:
            stack = g["pond"].get(str(lily)) or []
            if stack and kind not in p["dragonfly_types"]:
                size = stack.pop(0)
                p["dragonflies"].append(size)
                p["dragonfly_types"].append(kind)
                _log(g, f"🐸 {p['name']}'s frog takes the {size} "
                        f"dragonfly ({DRAGONFLY_REQ_LABEL[kind]} met)!")
            else:
                _log(g, f"🐸 {p['name']}'s frog jumps to lily {lily}.")
        else:
            _log(g, f"🐸 {p['name']}'s frog jumps to lily {lily} "
                    f"(gain {INSECT_EMOJI[kind]}).")
            _gain(g, p, kind)
        _finish_action(g, p, task)
        return None

    if action == "water":
        g["queue"].pop(0)
        if choice.startswith("water:any:"):
            _gain(g, p, choice.split(":")[2])
            _finish_action(g, p, task)
            return None
        _, drop, nxt = choice.split(":")
        drop = int(drop)
        if nxt == "bonus":
            p["drops"][drop] = "bonus"
            _log(g, f"💧 {p['name']}'s drop reaches the bottom of the "
                    f"cascade!")
            # Choose an insect, then claim a bonus (order: bonus choice
            # queued behind the insect gain).
            g["queue"].insert(0, {"kind": "bonus_choice"})
            g["queue"].insert(0, {"kind": "insect_choice"})
        else:
            stone = int(nxt)
            p["drops"][drop] = stone
            ins = STONE_INSECT[stone]
            _log(g, f"💧 {p['name']}'s drop lands on stone {stone} "
                    f"(gain {INSECT_EMOJI[ins]}).")
            _gain(g, p, ins)
        _finish_action(g, p, task)
        return None
    return "Unknown action."


# ------------------------------------------------------------------- NPC
_COMP_VALUE = {
    M2: 2.2, M1: 1.6, HB: 1.8, HR: 1.8, HY: 1.8, BS: 1.5, BL: 1.9,
    LV: 1.7, LN_BLUE: 1.2, LN_PINK: 1.0, LN_MAG: 1.1, LN_ORANGE: 1.0,
    BEE: 1.4, BFLY: 1.4, LADY: 1.4,
}


def _npc_value(g, p, opt):
    oid = opt["id"]
    if oid.startswith("tool:"):
        tool = opt["tool"]
        return sum(_COMP_VALUE.get(c, 1) for c in tool["comps"])
    if oid.startswith("place:"):
        spot = opt["spot"]
        if spot == "flying":
            return 0.1
        if spot.startswith("holly:"):
            level = int(spot.rsplit(":", 1)[1]) + 1
            return 1 if level == 1 else 2 if level < 4 else 3
        if spot.startswith("mag:"):
            m = p["magnolia"][int(spot.split(":")[1])]
            same = sum(1 for x in p["magnolia"]
                       if x["level"] == m["level"] and x["ladybug"])
            return min(same + 1, 3)
        if spot.startswith("cup:"):
            b = p["buttercups"][int(spot.split(":")[1])]
            cap = 1 if b["size"] == "small" else 2
            return 2.5 if b["bees"] + 1 >= cap else 1.2
        if spot.startswith("lav:"):
            pr = p["lavender_pairs"][int(spot.split(":")[1])]
            return 4 if pr["bees"] + 1 >= 3 else 1.0
        return 1
    if oid.startswith("bud:"):
        return opt["bud"]  # grow tall
    if oid == "lavender:flower":
        return 2.0
    if oid == "lavender:dragonfly":
        return 1.1
    if oid.startswith("honey:"):
        pot = opt["pot"]
        insects = _insect_counts(p)
        return {"lantern": len(p["lanterns"]),
                "ladybug": insects[LADY],
                "butterfly": insects[BFLY],
                "leaves": len(p["leaves"]) // 2}[pot]
    if oid == "lantern:use":
        return 1.5
    if oid == "lantern:skip":
        return 0.2
    if oid.startswith("action:"):
        return 1.0 if oid == "action:keep" else 0.8
    if oid.startswith("insect:"):
        return _COMP_VALUE.get(opt["insect"], 1)
    if oid.startswith("bonus:"):
        return {"dragonfly": len(p["dragonflies"]),
                "set": min(_insect_counts(p).values()),
                "honey": 2 * len(p["honey"])}[opt["bonus"]] + 0.5
    if oid.startswith("leaf:"):
        leaf = opt["leaf"]
        value = 1.4 + (0.8 if leaf["flutter"] else 0)
        if leaf["color"] not in p["leaves"]:
            value += 1
        return value
    if oid == "frog:pass":
        return 0
    if oid.startswith("frog:"):
        lily = opt["lily"]
        if lily in DRAGONFLY_LILIES:
            stack = g["pond"].get(str(lily)) or []
            if stack and LILIES[lily] not in p["dragonfly_types"]:
                return 5 if stack[0] == "large" else 3
            return 0.3
        return 1.4
    if oid.startswith("water:"):
        if opt.get("stone") == "bonus":
            return 4
        if opt.get("insect"):
            return 1.4
        return 1.4 + 0.1 * int(opt["stone"])
    if oid == "flutter:done":
        return 0.05
    if oid == "flutter:back":
        return -1
    if oid.startswith("flutter:src:"):
        return 0.1 if opt["spot"] == "flying" else 0.06
    if oid.startswith("flutter:dst:"):
        return _npc_value(g, p, {"id": "place:x", "spot": opt["spot"]})
    return 0.5


def _npc_choose(g, rng):
    opts = [o for o in pending_options(g) if o.get("enabled", True)]
    if not opts:
        return None
    p = g["players"][g["current"]]
    return max(opts, key=lambda o: _npc_value(g, p, o)
               + rng.random() * 0.05)["id"]


def autoplay_npcs(g, events=None, rng=None, on_step=None, max_steps=2000):
    rng = rng or random
    steps = 0
    if on_step is not None:
        on_step(g)
    while steps < max_steps:
        idx = actor_index(g)
        if idx is None:
            break
        p = g["players"][idx]
        if not (p.get("npc") or p.get("is_npc") or p["user_id"] < 0):
            break
        choice = _npc_choose(g, rng)
        if choice is None:
            break
        err = apply_action(g, idx, choice, rng=rng)
        if err:
            break
        steps += 1
        if on_step is not None:
            on_step(g)
    return steps


# --------------------------------------------------------------- rendering
def _garden_summary(p):
    holly = "/".join(str(len(p["hollyhock"][c]))
                      for c in ("blue", "red", "yellow"))
    insects = _insect_counts(p)
    return (f"🌺{holly} 🌸{len(p['magnolia'])} "
            f"🩷💙{len(p['buttercups'])} 🌿{p['lavender_leaves']} "
            f"🦋{insects[BFLY]} 🐞{insects[LADY]} 🐝{insects[BEE]} "
            f"🪽{len(p['dragonflies'])} 🍯{len(p['honey'])} "
            f"🛠️{p['tools']}/{TURNS}")


def render_text(g):
    lines = ["🌿 <b>Pergola</b>"]
    if g["phase"] == "lobby":
        names = ", ".join(html.escape(p["name"]) for p in g["players"])
        lines.append(f"Gardeners: {names or '—'} "
                     f"({len(g['players'])}/{MAX_PLAYERS})")
        lines.append("Join, add NPCs, then start. 15 turns each: pick a "
                     "tool, gain its 2 components, do the action under it.")
        return "\n".join(lines)
    if g["phase"] == "playing":
        slots = []
        for i, tool in enumerate(g["slots"]):
            if tool is None:
                slots.append(f"{ACTION_LABEL[ACTIONS[i]]}: —")
            else:
                comps = "+".join(COMP_LABEL[c].split()[-1]
                                  if False else COMP_LABEL[c]
                                  for c in tool["comps"])
                slots.append(f"{ACTION_LABEL[ACTIONS[i]]}: "
                             f"{tool['type']} ({comps})")
        lines.append("🛠️ " + " · ".join(slots))
        lines.append(f"Tools left in holder: {len(g['deck'])}")
    for i, p in enumerate(g["players"]):
        score = score_breakdown(p)["total"]
        marker = "▶️ " if actor_index(g) == i else ""
        lines.append(f"{marker}<b>{html.escape(p['name'])}</b> "
                     f"({score} pts) {_garden_summary(p)}")
    if g["phase"] == "game_end" and g.get("scores"):
        lines.append("<b>Final scores</b>")
        order = sorted(range(len(g["players"])),
                       key=lambda i: -g["scores"][i]["total"])
        for i in order:
            s = g["scores"][i]
            detail = ", ".join(f"{k} {v}" for k, v in s.items()
                               if k != "total" and v)
            lines.append(f"🏆 <b>{html.escape(g['players'][i]['name'])}"
                         f"</b>: {s['total']} ({detail})")
    else:
        lines.append(hint(g))
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    actor = actor_index(g)
    board = {
        "phase": g["phase"], "stage": g.get("stage"),
        "actor": actor, "hint": hint(g),
        "events": list(g.get("events") or []),
        "slots": copy.deepcopy(g.get("slots") or []),
        "actions": ACTIONS, "deck_count": len(g.get("deck") or []),
        "leaf_piles": [
            {"count": len(pile), "top": copy.deepcopy(pile[-1])
             if pile else None}
            for pile in g.get("leaf_piles") or []],
        "pond": copy.deepcopy(g.get("pond") or {}),
        "supply": dict(g.get("supply") or {}),
        "players": [],
        "pending_options": pending_options(g)
        if viewer_index == actor else [],
        "scores": copy.deepcopy(g.get("scores")),
    }
    for p in g["players"]:
        entry = copy.deepcopy(p)
        entry["score"] = score_breakdown(p)
        entry["insects"] = _insect_counts(p)
        board["players"].append(entry)
    return board


RULES = """🌿 <b>Pergola</b> (2-4 gardeners, 15 turns each)

Each turn: <b>pick a tool</b> above the action board — you gain the 2 components printed on it and must perform the action under it. Then the tools slide and a new one appears above Insect Flutter.

<b>Plants & insects</b>
• 🌺 Hollyhocks grow in one column per colour; 🦋 sit on them (level 1 = 1 pt, 2-3 = 2, 4+ = 3). Hollyhock sets of 3/2/1 colours score 6/3/1.
• 🌸 Magnolias grow as one tree on free buds (single = 1 new bud, double = 2); 🐞 sit on branches and score by how many share their level. Magnolia levels 1-3/4/5+ score 1/2/3.
• 🩷💙 Buttercups hang on the pergola (small 1 bee spot, large 2); a small+large pair = 3 pts. 🐝 score only on full plants: 2 / 4, lavender flower with 3 bees = 8.
• 🌿 Lavender leaves score 2 each; each completed pair earns a 🪻 flower or a small dragonfly between them.
• Insects may always be left flying and moved later with a flutter.

<b>Actions</b>
• 🦋 Insect Flutter: move 0-2 of your insects to new spots.
• 🐦 Bird Flight: take the top leaf of a pile (1 pt per different colour), gain its insect, maybe flutter 1.
• 💧 Water Drip: move a drop down your cascade, gain the insect on its stone; reaching the bottom gains any insect + a cascade bonus.
• 🐸 Frog Jump: jump to an adjacent lily for its insect, or to a bright lily if you have ≥4 of its plant — take the dragonfly (large 5 / medium 3 / small 1).

<b>Lanterns</b> are one-time: blue = choose a different action, pink = extra drip, orange = extra jump, magenta = +1 insect of the same type.
<b>Honey pots</b> fill at 4 / 7 / 9 bees on buttercups; pick which scoring pot to flip.

Highest score after 15 turns wins; ties are shared.
Commands: /pergola_join · /pergola_join_npc · /pergola_start · /pergola_act · /pergola_cancel · /pergola_rules · /pergola_rematch"""
