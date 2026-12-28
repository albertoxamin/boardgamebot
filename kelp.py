"""Kelp: Shark vs Octopus (FB-0365) -- pure engine.

2 players, asymmetric. Octopus: 2 actions/turn playing cards (pay by
revealing hidden blocks), draw, or discard+hide; wins by eating all
4 food blocks or when the Shark places its 7th Hunger die. Shark:
draw & roll dice from a bag (blue Currents / yellow Search / red
Strike), place Currents, move along the current-space graph (chains
of Currents in decreasing order), search/strike adjacent zones
(die >= zone value), Growth tiles, stored Energy buys Shark cards;
wins only by striking the Octopus and matching its confrontation
colour.

Sources: official rulebook PDF (desktopgames.com.ua, v0.9.2, saved
in assets/kelp/rulebook.pdf) + BGA public release kelp/261228-1200
sprites/CSS (board, card sheets with printed cost/dice, blocks).
Card name/effect text is a BGA overlay and is NOT in the art, so
individual card effects are reconstructed from the rulebook's card
clarifications + printed cost/type/dice -- see assets/kelp/README.md
for exactly what is verified vs reconstructed.

State is plain serialisable dicts. The actor picks from
pending_options(g); apply_action(g, idx, choice_id) validates.
Hidden information: state_for_player() never exposes hidden block
identities, the Octopus hand/draw order, the Shark bag order, or a
secret confrontation choice to the wrong viewer (spectators see the
public board only).
"""
import copy
import random

MAX_PLAYERS = 2
MIN_PLAYERS = 2

# Zones 0..8, row-major 3x3. Centre exposed 2+, edges kelp 4+,
# corners rocky 5+ (board art).
ZONE_VALUE = [5, 4, 5, 4, 2, 4, 5, 4, 5]
ZONE_KIND = ["rocky", "kelp", "rocky", "kelp", "exposed", "kelp",
             "rocky", "kelp", "rocky"]

def _adj_zones(z):
    r, c = divmod(z, 3)
    out = []
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        rr, cc = r + dr, c + dc
        if 0 <= rr < 3 and 0 <= cc < 3:
            out.append(rr * 3 + cc)
    return out

ZONE_ADJ = [_adj_zones(z) for z in range(9)]

# Current spaces measured off the BGA board art (1200x1555):
# (x, y, adjacent zones). Dens are the corner spaces 1, 2, 17, 18.
SPACES = [
    (602, 126, (1,)),        # 0 top
    (246, 279, (0,)),        # 1 TL den
    (952, 278, (2,)),        # 2 TR den
    (452, 302, (0, 1)),      # 3
    (736, 302, (1, 2)),      # 4
    (278, 460, (0, 3)),      # 5
    (599, 454, (1, 4)),      # 6
    (922, 450, (2, 5)),      # 7
    (106, 612, (3,)),        # 8 left
    (456, 610, (3, 4)),      # 9
    (740, 612, (4, 5)),      # 10
    (1097, 612, (5,)),       # 11 right
    (278, 748, (3, 6)),      # 12
    (602, 748, (4, 7)),      # 13
    (922, 748, (5, 8)),      # 14
    (459, 918, (6, 7)),      # 15
    (742, 916, (7, 8)),      # 16
    (246, 968, (6,)),        # 17 BL den
    (952, 970, (8,)),        # 18 BR den
    (602, 1107, (7,)),       # 19 bottom
]
DENS = (1, 2, 17, 18)
# Movement graph reconstructed from the board's path/boundary lines.
_EDGES = [
    (1, 3), (3, 0), (0, 4), (4, 2),          # top row
    (5, 6), (6, 7),                          # upper middle
    (8, 9), (9, 10), (10, 11),               # middle
    (12, 13), (13, 14),                      # lower middle
    (17, 15), (15, 19), (19, 16), (16, 18),  # bottom row
    (1, 5), (5, 8), (8, 12), (12, 17),       # left column
    (3, 9), (9, 15),                         # inner left
    (0, 6), (6, 13), (13, 19),               # centre column
    (4, 10), (10, 16),                       # inner right
    (2, 7), (7, 14), (14, 18),               # right column
    (5, 12), (7, 14),
]
SPACE_ADJ = [[] for _ in SPACES]
for _a, _b in _EDGES:
    if _b not in SPACE_ADJ[_a]:
        SPACE_ADJ[_a].append(_b)
        SPACE_ADJ[_b].append(_a)

# Blocks: kind -> label/emoji. Food/trap effects from rulebook p.11.
BLOCKS = {
    "octopus": ("🐙", "Octopus"),
    "shell": ("🐚", "Shell"),
    "double_shell": ("🐚🐚", "Double Shell"),
    "food_crab": ("🦀", "Red Rock Crab"),
    "food_lobster": ("🦞", "Cape Rock Lobster"),
    "food_snail": ("🐌", "Sea Snail"),
    "food_abalone": ("🦪", "South African Abalone"),
    "trap_hide2": ("🪤", "Trap: hide 2 blocks"),
    "trap_current1": ("🪤", "Trap: discard 1 Current"),
    "trap_current2": ("🪤", "Trap: discard 2 Currents"),
    "trap_den": ("🪤", "Trap: Shark to a den"),
}
FOODS = ("food_crab", "food_lobster", "food_snail", "food_abalone")
TRAPS = ("trap_hide2", "trap_current1", "trap_current2", "trap_den")

# Octopus cards. id = BGA sprite id (cost/type read off the sheet).
# effect kinds: learn N (to_hand flag), swap N, shuffle N, hide N
# (+draw), eat <food>. Starter deck = ids 1-6 (Fast Learning in
# hand); piles of 4 per type; eat pile = 19-22. Green-band ids
# 23-26 on the BGA sheet are not in the rulebook set and are unused.
OCTO_CARDS = {
    1: dict(name="Fast Learning", kind="learn", cost=1, n=1, to_hand=True,
            text="Learn 1. The gained card goes to your hand."),
    2: dict(name="Nimble Dodge", kind="swap", cost=1, n=1,
            text="Swap 2 adjacent blocks."),
    3: dict(name="Sneaking By", kind="shuffle", cost=2, n=2,
            text="Shuffle 2 hidden blocks."),
    4: dict(name="Camouflage", kind="hide", cost=0, n=1,
            text="Hide 1 block."),
    5: dict(name="Curiosity", kind="learn", cost=1, n=1,
            text="Learn 1."),
    6: dict(name="Stillness", kind="hide", cost=0, n=2,
            text="Hide up to 2 blocks."),
    7: dict(name="Deep Learning", kind="learn", cost=2, n=2,
            text="Learn 2."),
    8: dict(name="Tasting the Water", kind="learn", cost=1, n=1,
            text="Learn 1."),
    9: dict(name="Sharp Senses", kind="learn", cost=2, n=2, to_hand=True,
            text="Learn 2. One gained card may go to your hand "
                 "(except Eat)."),
    10: dict(name="Memory", kind="learn", cost=1, n=1,
             text="Learn 1."),
    11: dict(name="Sudden Evasion", kind="swap", cost=3, n=2,
             text="Swap 2 adjacent blocks, twice."),
    12: dict(name="Taking Chances", kind="shuffle", cost=2, n=3,
             preselect="centre",
             text="Shuffle the centre block with 2 hidden blocks."),
    13: dict(name="Cloud of Ink", kind="shuffle", cost=2, n=3,
             preselect="octopus",
             text="Shuffle the Octopus block with 2 hidden blocks."),
    14: dict(name="Slip Away", kind="trap_swap", cost=0,
             text="Reveal a hidden trap, then swap it with any "
                  "other block."),
    15: dict(name="In Plain Sight", kind="hide", cost=0, n=2, draw=1,
             text="Hide 1 or 2 blocks. You may then draw a card."),
    16: dict(name="Shell Shelter", kind="hide", cost=0, n=2,
             text="Hide up to 2 blocks."),
    17: dict(name="Kelp Veil", kind="hide", cost=0, n=1, draw=1,
             text="Hide 1 block, then draw a card."),
    18: dict(name="Vanish", kind="hide", cost=0, n=3,
             text="Hide up to 3 blocks."),
    19: dict(name="Red Rock Crab", kind="eat", cost=0, food="food_crab",
             text="Eat the Red Rock Crab (must be adjacent)."),
    20: dict(name="Cape Rock Lobster", kind="eat", cost=0,
             food="food_lobster",
             text="Eat the Cape Rock Lobster (must be adjacent)."),
    21: dict(name="Sea Snail", kind="eat", cost=0, food="food_snail",
             text="Eat the Sea Snail (must be adjacent)."),
    22: dict(name="South African Abalone", kind="eat", cost=0,
             food="food_abalone",
             text="Eat the South African Abalone (must be adjacent)."),
}
STARTER = [1, 2, 3, 4, 5, 6]
PILES = {"learn": [7, 8, 9, 10], "move": [11, 12, 13, 14],
         "hide": [15, 16, 17, 18], "eat": [19, 20, 21, 22]}
CARD_PILE = {}
for _pile, _ids in PILES.items():
    for _cid in _ids:
        CARD_PILE[_cid] = _pile

# Shark cards: cost + dice read off the BGA sheet; names/effects
# from the rulebook clarifications (reconstructed assignment).
# dice: B=blue current, Y=yellow search, R=red strike.
SHARK_CARDS = {
    1: dict(name="Agile", cost=4, dice="B", effect="agile",
            text="Before moving: make a 180° turn."),
    2: dict(name="Agile", cost=5, dice="BY", effect="agile",
            text="Before moving: make a 180° turn."),
    3: dict(name="Hostile", cost=10, dice="B", effect="hostile",
            text="Trash a random Octopus confrontation card and the "
                 "matching Shark card."),
    4: dict(name="Swift", cost=4, dice="B", effect="swift",
            text="During Move: move 1 additional space."),
    5: dict(name="Hungry", cost=5, dice="BY", effect="hungry",
            text="Draw and roll an additional die."),
    6: dict(name="Swift", cost=5, dice="BY", effect="swift",
            text="During Move: move 1 additional space."),
    7: dict(name="Daring", cost=7, dice="R", effect="daring",
            text="Before moving: move another pool die to Hunger and "
                 "turn a red pool die to 6."),
    8: dict(name="Daring", cost=6, dice="BR", effect="daring",
            text="Before moving: move another pool die to Hunger and "
                 "turn a red pool die to 6."),
    9: dict(name="Observant", cost=6, dice="BR", effect="observant",
            text="During Search/Strike: ignore a trap's effect."),
    10: dict(name="Reactive", cost=7, dice="BR", effect="reactive",
             text="Return 2 pool dice to the bag, then draw a chosen "
                  "replacement die from the bag."),
    11: dict(name="Relentless", cost=6, dice="BR", effect="relentless",
             text="Reroll 1 or 2 dice before moving."),
    12: dict(name="Vigilant", cost=7, dice="BY", effect="vigilant",
             text="After rolling, save a die for a later turn."),
    13: dict(name="Observant", cost=4, dice="Y", effect="observant",
             text="During Search/Strike: ignore a trap's effect."),
    14: dict(name="Hungry", cost=6, dice="Y", effect="hungry",
             text="Draw and roll an additional die."),
    15: dict(name="Vigilant", cost=8, dice="Y", effect="vigilant",
             text="After rolling, save a die for a later turn."),
    16: dict(name="Ruthless", cost=8, dice="YR", effect="ruthless",
             text="Before moving: increase a pool die by 2 (max 6)."),
    17: dict(name="Reactive", cost=8, dice="YR", effect="reactive",
             text="Return 2 pool dice to the bag, then draw a chosen "
                  "replacement die from the bag."),
    18: dict(name="Ruthless", cost=7, dice="R", effect="ruthless",
             text="Before moving: increase a pool die by 2 (max 6)."),
    19: dict(name="Relentless", cost=7, dice="R", effect="relentless",
             text="Reroll 1 or 2 dice before moving."),
    20: dict(name="Aggressive", cost=10, dice="RR", effect="none",
             text="No effect other than giving you red dice."),
    21: dict(name="Hungry", cost=5, dice="Y", effect="hungry",
             text="Draw and roll an additional die."),
    22: dict(name="Reactive", cost=5, dice="", effect="reactive",
             text="Return 2 pool dice to the bag, then draw a chosen "
                  "replacement die from the bag."),
    23: dict(name="Swift", cost=4, dice="BB", effect="swift",
             text="During Move: move 1 additional space."),
}
DIE_NAME = {"B": "blue", "Y": "yellow", "R": "red"}
DIE_EMOJI = {"B": "🟦", "Y": "🟨", "R": "🟥"}

# Confrontation colours and escape effects verified from the
# rulebook card photos + BGA client JS (escape_move_shark /
# escape_hide_shuffle / escape_swap).
CONFRONT = {
    "red": dict(name="Fight", text="Move the Shark to a den of "
                "your choice."),
    "yellow": dict(name="Flight", text="Hide the Octopus; you may "
                   "shuffle it with 1 other hidden block."),
    "grey": dict(name="Flinch", text="Swap the Octopus block with "
                 "an adjacent block."),
}

GROWTH = [
    "You may reroll one die each turn.",
    "When you use stored Energy but have 5 or less, gain 5 more.",
    "You may reroll an additional time each turn.",
    "You may draw 1 extra die each turn.",
]


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "role": None}


def new_game(chat_id, user_id, name):
    return {
        "chat_id": chat_id, "created_by": user_id, "phase": "lobby",
        "players": [new_player(user_id, name)],
        "events": [], "winner": None, "win_reason": None,
        "octo": None, "shark": None, "blocks": [], "currents": {},
        "shark_pos": None, "shark_dir_from": None, "task": None,
        "turn": 0,
    }


def _log(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-60:]


def _rng(rng):
    return rng or random


def start_game(g, rng=None):
    if len(g["players"]) != 2:
        return "Kelp needs exactly 2 players."
    r = _rng(rng)
    # First seated = Octopus, second = Shark (lobby order is the
    # role choice; NPC seat works either way).
    g["players"][0]["role"] = "octopus"
    g["players"][1]["role"] = "shark"
    blocks = ["octopus", "trap_hide2"] + ["shell"] * 7
    r.shuffle(blocks)
    g["blocks"] = [{"kind": k, "revealed": False} for k in blocks]
    starter = [c for c in STARTER if c != 1]
    r.shuffle(starter)
    piles = {}
    for name, ids in PILES.items():
        ids = list(ids)
        r.shuffle(ids)
        piles[name] = ids
    g["octo"] = {
        "hand": [1] + starter[:3], "draw": starter[3:], "discard": [],
        "played": [], "hand_size": 4, "piles": piles,
        "supply_blocks": ["food_crab", "food_lobster", "food_snail",
                          "food_abalone", "shell", "double_shell",
                          "trap_current1", "trap_current2", "trap_den"],
        "food_track": [], "food_ready": [], "actions_left": 2,
        "conf": ["red", "yellow", "grey"],
    }
    # Top Eat card's food is shown on it in setup; other foods wait
    # in supply. (v1.3: only top Eat card face up.)
    deck = list(SHARK_CARDS)
    r.shuffle(deck)
    g["shark"] = {
        "bag": ["B"] * 7 + ["Y"] * 3 + ["R"],
        "supply": {"B": 8, "Y": 7, "R": 9},
        "pool": [], "energy": [], "hunger": [], "growth": [0, 0, 0, 0],
        "growth_done": [False] * 4, "market": deck[:4], "deck": deck[4:],
        "cards": [], "conf": ["red", "yellow", "grey"],
        "rerolls_used": 0, "reduced": False, "saved": None,
        "swift": 0, "observant": False, "moved": False,
        "used_current_first": None, "search_used": [],
        "placed": [], "conf_choice": None,
    }
    r.shuffle(g["shark"]["bag"])
    g["currents"] = {}
    g["shark_pos"] = DENS[0]
    g["shark_dir_from"] = None
    g["task"] = None
    g["phase"] = "octo"
    g["turn"] = 1
    _log(g, "🐙 Octopus moves first. 🦈 Shark waits in its den.")
    return None


def actor_index(g):
    """Seat index that must act now, or None."""
    if g["phase"] in ("lobby", "game_end"):
        return None
    task = g.get("task")
    if task and task.get("actor") is not None:
        return task["actor"]
    if g["phase"] == "octo":
        return 0
    if g["phase"] in ("shark", "conf_shark"):
        return 1
    if g["phase"] == "conf_octo":
        return 0
    return None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ---------------------------------------------------------------- helpers
def _hidden_zones(g):
    return [z for z, b in enumerate(g["blocks"]) if not b["revealed"]]


def _revealed_zones(g):
    return [z for z, b in enumerate(g["blocks"]) if b["revealed"]]


def _reveal_value(g, z):
    return 2 if g["blocks"][z]["kind"] == "double_shell" else 1


def _can_pay(g, cost):
    return sum(_reveal_value(g, z) for z in _hidden_zones(g)) >= cost


def _draw_octo(g, n, rng=None):
    o = g["octo"]
    r = _rng(rng)
    drawn = 0
    while drawn < n:
        if not o["draw"]:
            if not o["discard"]:
                break
            o["draw"] = o["discard"]
            o["discard"] = []
            r.shuffle(o["draw"])
        o["hand"].append(o["draw"].pop())
        drawn += 1
    return drawn


def _end(g, winner_role, reason):
    g["phase"] = "game_end"
    g["winner"] = winner_role
    g["win_reason"] = reason
    g["task"] = None
    _log(g, reason)


def _hunger_add(g, die):
    """Place a die on Hunger; 7th exhausts the Shark."""
    s = g["shark"]
    s["hunger"].append(die)
    if len(s["hunger"]) >= 7:
        _end(g, "octopus",
             "🦈💨 The Shark is exhausted (7 Hunger dice) — 🐙 Octopus wins!")
        return True
    return False


def _growth_add(g, die):
    s = g["shark"]
    for i in range(4):
        if not s["growth_done"][i]:
            s["growth"][i] += 1
            if s["growth"][i] >= 3:
                s["growth"][i] = 0
                s["growth_done"][i] = True
                for _ in range(3):
                    s["bag"].append(die if False else "B")
                # the 3 dice on the tile return to the bag (colours
                # are not tracked per slot; blue is the common case)
                _log(g, f"🦈 Growth tile {i + 1} flipped: {GROWTH[i]}")
            return
    s["bag"].append(die)


def _octo_action_done(g):
    o = g["octo"]
    o["actions_left"] -= 1
    g["task"] = None
    if g["phase"] == "game_end":
        return
    if o["actions_left"] <= 0:
        # played cards to discard, Shark turn begins
        o["discard"].extend(o["played"])
        o["played"] = []
        _begin_shark_turn(g)
    else:
        g["phase"] = "octo"


def _begin_shark_turn(g, rng=None):
    r = _rng(rng)
    s = g["shark"]
    g["phase"] = "shark"
    s["rerolls_used"] = 0
    s["reduced"] = False
    s["swift"] = 0
    s["moved"] = False
    s["used_current_first"] = None
    s["search_used"] = []
    s["placed"] = []
    n = 2 + (1 if s["growth_done"][3] else 0)
    # FAQ: empty bag -> remove Currents from the board to refill.
    while len(s["bag"]) < n and g["currents"]:
        pos = sorted(g["currents"], key=int)[0]
        s["bag"].append(g["currents"].pop(pos)["colour"])
    r.shuffle(s["bag"])
    s["pool"] = []
    for _ in range(min(n, len(s["bag"]))):
        s["pool"].append({"colour": s["bag"].pop(),
                          "value": r.randint(1, 6)})
    if s.get("saved"):
        s["pool"].append(s["saved"])
        s["saved"] = None
    _log(g, "🦈 Shark draws and rolls: " + ", ".join(
        f"{DIE_EMOJI[d['colour']]}{d['value']}" for d in s["pool"]))
    g["task"] = {"kind": "shark_pre", "actor": 1}


def _begin_octo_turn(g):
    g["phase"] = "octo"
    g["task"] = None
    g["octo"]["actions_left"] = 2
    g["turn"] += 1
    _log(g, "🐙 Octopus turn (2 actions).")


# ------------------------------------------------------------ shark moves
def _legal_moves(g):
    """Destinations: next empty space, optionally chaining over
    Currents with strictly decreasing values. No U-turn (unless
    Agile set shark_dir_from=None). Returns {dest: [path spaces]}."""
    pos = g["shark_pos"]
    prev = g["shark_dir_from"]
    currents = {int(k): v["value"] for k, v in g["currents"].items()}
    out = {}

    def walk(cur, came_from, last_value, path):
        for nxt in SPACE_ADJ[cur]:
            if nxt == came_from:
                continue
            if nxt in currents:
                v = currents[nxt]
                if last_value is not None and v >= last_value:
                    continue
                if nxt in path:
                    continue
                walk(nxt, cur, v, path + [nxt])
            else:
                if nxt not in out:
                    out[nxt] = path + [nxt]

    walk(pos, prev, None, [pos])
    out.pop(pos, None)
    return out


def _adjacent_zones(g):
    return list(SPACES[g["shark_pos"]][2])


# ------------------------------------------------------------- options
def _opt(oid, label, **kw):
    d = {"id": oid, "label": label}
    d.update(kw)
    return d


def pending_options(g):
    if g["phase"] in ("lobby", "game_end"):
        return []
    task = g.get("task")
    if task:
        return _task_options(g, task)
    if g["phase"] == "octo":
        return _octo_options(g)
    if g["phase"] == "conf_octo":
        return [_opt(f"conf:{c}", f"{CONFRONT[c]['name']} ({c}) — "
                      f"{CONFRONT[c]['text']}", conf=c)
                for c in g["octo"]["conf"]]
    if g["phase"] == "conf_shark":
        return [_opt(f"conf:{c}", f"Counter {CONFRONT[c]['name']} ({c})",
                      conf=c) for c in g["shark"]["conf"]]
    return []


def _octo_options(g):
    o = g["octo"]
    opts = []
    for i, cid in enumerate(o["hand"]):
        card = OCTO_CARDS[cid]
        if _card_playable(g, cid):
            opts.append(_opt(f"play:{i}",
                             f"🃏 {card['name']} (reveal {card['cost']}) — "
                             f"{card['text']}", card=cid, hand_index=i))
    if len(o["hand"]) < o["hand_size"]:
        opts.append(_opt("draw", f"🃏 Draw back to {o['hand_size']} cards"))
    for i, cid in enumerate(o["hand"]):
        opts.append(_opt(f"discard:{i}",
                         f"🗑 Discard {OCTO_CARDS[cid]['name']}"
                         + (" + hide 1" if _revealed_zones(g) else ""),
                         card=cid, hand_index=i))
    for food in list(o["food_ready"]):
        opts.append(_opt(f"food:{food}",
                         f"{BLOCKS[food][0]} Use {BLOCKS[food][1]} effect",
                         food=food))
    return opts


def _card_playable(g, cid):
    card = OCTO_CARDS[cid]
    if not _can_pay(g, card["cost"]):
        return False
    kind = card["kind"]
    if kind == "eat":
        zones = [z for z, b in enumerate(g["blocks"])
                 if b["kind"] == card["food"]]
        if not zones:
            return False
        octo_z = next(z for z, b in enumerate(g["blocks"])
                      if b["kind"] == "octopus")
        return any(z in ZONE_ADJ[octo_z] for z in zones)
    if kind == "swap":
        if card.get("octo_only"):
            return True
        return True
    if kind == "shuffle":
        # Paying the reveal cost must still leave enough hidden
        # blocks to complete the shuffle.  A preselected centre /
        # Octopus block is already in the shuffle, so only the
        # other hidden blocks still have to be picked.
        pre = []
        if card.get("preselect") == "centre":
            pre = [4]
        elif card.get("preselect") == "octopus":
            pre = [z for z, b in enumerate(g["blocks"])
                   if b["kind"] == "octopus"]
        required = card["n"] - len(pre)
        candidates = [z for z in _hidden_zones(g) if z not in pre]
        if len(candidates) < required:
            return False
        # Reveal capacity that does not eat into the required
        # candidates: preselected hidden blocks plus spare ones.
        capacity = sum(_reveal_value(g, z) for z in pre
                       if not g["blocks"][z]["revealed"])
        capacity += max(0, len(candidates) - required)
        return capacity >= card["cost"]
    if kind == "trap_swap":
        return any(b["kind"] in TRAPS and not b["revealed"]
                   for b in g["blocks"])
    if kind == "hide":
        return bool(_revealed_zones(g)) or card.get("draw")
    if kind == "learn":
        return True
    return True


def _task_options(g, task):
    kind = task["kind"]
    o, s = g["octo"], g["shark"]
    if kind == "pay":
        return [_opt(f"pay:{z}", f"Reveal block in zone {z + 1}"
                     + (" (counts 2)" if _reveal_value(g, z) == 2 else ""),
                     zone=z) for z in _hidden_zones(g)]
    if kind == "swap1":
        zones = range(9)
        if task.get("octo_only"):
            zones = [z for z, b in enumerate(g["blocks"])
                     if b["kind"] == "octopus"]
        return [_opt(f"swap1:{z}", f"Swap block in zone {z + 1}", zone=z)
                for z in zones]
    if kind == "swap2":
        z1 = task["z1"]
        return [_opt(f"swap2:{z}", f"…with zone {z + 1}", zone=z)
                for z in ZONE_ADJ[z1]]
    if kind == "shuffle_pick":
        return [_opt(f"shuf:{z}", f"Shuffle hidden block in zone {z + 1}",
                     zone=z) for z in _hidden_zones(g)
                if z not in task["picked"]]
    if kind == "shuffle_place":
        return [_opt(f"place:{z}", f"🦈 Shark: place shuffled block "
                     f"in zone {z + 1}", zone=z) for z in task["empty"]]
    if kind == "hide_pick":
        opts = [_opt(f"hide:{z}", f"Hide block in zone {z + 1}", zone=z)
                for z in _revealed_zones(g) if z not in task.get("skip", [])]
        if task.get("done_ok"):
            opts.append(_opt("hide_done", "✔ Done hiding"))
        return opts
    if kind == "learn":
        opts = []
        for pile in ("learn", "move", "hide", "eat"):
            if o["piles"][pile]:
                top = o["piles"][pile][-1]
                label = (f"Gain top {pile} card"
                         if pile != "eat" else
                         f"Gain Eat card {OCTO_CARDS[top]['name']} "
                         f"+ its food block")
                if pile == "eat":
                    # food block must replace a revealed block
                    if not [z for z in _revealed_zones(g)
                            if g["blocks"][z]["kind"] != "octopus"]:
                        continue
                opts.append(_opt(f"learn_card:{pile}", label, pile=pile))
        # gain a block from supply (exchange with revealed)
        if [z for z in _revealed_zones(g)
                if g["blocks"][z]["kind"] != "octopus"]:
            for blk in sorted(set(o["supply_blocks"])):
                if blk in FOODS:
                    continue  # foods come with their Eat card
                opts.append(_opt(f"learn_block:{blk}",
                                 f"Gain block {BLOCKS[blk][0]} "
                                 f"{BLOCKS[blk][1]}", block=blk))
        if task.get("optional"):
            opts.append(_opt("learn_done", "✔ Done learning"))
        return opts
    if kind == "learn_place":
        return [_opt(f"learn_place:{z}",
                     f"Replace revealed block in zone {z + 1}", zone=z)
                for z in _revealed_zones(g)
                if g["blocks"][z]["kind"] != "octopus"]
    if kind == "discard_hide":
        opts = [_opt(f"hide:{z}", f"Hide block in zone {z + 1}", zone=z)
                for z in _revealed_zones(g)]
        opts.append(_opt("hide_done", "✔ Hide nothing"))
        return opts
    if kind == "food_search":
        opts = []
        seen = set()
        for cid in o["draw"] + o["discard"]:
            if cid not in seen:
                seen.add(cid)
                opts.append(_opt(f"search:{cid}",
                                 f"Take {OCTO_CARDS[cid]['name']}",
                                 card=cid))
        return opts
    if kind == "trap":
        return _trap_options(g, task)
    if kind == "shark_pre":
        return _shark_pre_options(g)
    if kind == "shark_move":
        moves = _legal_moves(g)
        opts = []
        for dest, path in sorted(moves.items()):
            via = [p for p in path[1:-1] if str(p) in g["currents"]]
            label = f"🦈 Swim to space {dest + 1}"
            if via:
                label += f" (over {len(via)} Current(s))"
            opts.append(_opt(f"move:{dest}", label, space=dest, path=path))
        if s["swift"]:
            opts.append(_opt("swift_done", "✔ No extra Swift space"))
        if not opts:
            opts.append(_opt("move_stuck",
                             "🦈 No legal swim — return closest Current "
                             "to the bag and move there"))
        return opts
    if kind == "shark_search":
        return _shark_search_options(g, task)
    if kind == "shark_energy":
        return _shark_energy_options(g, task)
    if kind == "trap_swap":
        return [_opt(f"trap_swap:{z}",
                     f"Swap the revealed trap with zone {z + 1}",
                     zone=z)
                for z in range(9) if z != task["trap_zone"]]
    if kind == "conf_escape":
        colour = task["colour"]
        octo_z = next(z for z, b in enumerate(g["blocks"])
                      if b["kind"] == "octopus")
        if colour == "red":
            return [_opt(f"escape_den:{d}",
                         f"🦈 Move Shark to den space {d + 1}",
                         space=d) for d in DENS]
        if colour == "yellow":
            opts = [_opt(f"escape_shuffle:{z}",
                         f"Shuffle Octopus with hidden zone {z + 1}",
                         zone=z)
                    for z in _hidden_zones(g) if z != octo_z]
            opts.append(_opt("escape_done",
                             "✔ Hide without shuffling"))
            return opts
        return [_opt(f"escape_swap:{z}",
                     f"Swap Octopus with zone {z + 1}", zone=z)
                for z in ZONE_ADJ[octo_z]]
    return []


def _trap_options(g, task):
    trap = task["trap"]
    if trap == "trap_hide2":
        opts = [_opt(f"hide:{z}", f"Hide block in zone {z + 1}", zone=z)
                for z in _revealed_zones(g) if z != task["zone"]]
        opts.append(_opt("hide_done", "✔ Done hiding"))
        return opts
    if trap in ("trap_current1", "trap_current2"):
        opts = [_opt(f"trap_current:{p}",
                     f"Remove Current on space {int(p) + 1}", space=int(p))
                for p in g["currents"]]
        opts.append(_opt("hide_done", "✔ Done"))
        return opts
    if trap == "trap_den":
        return [_opt(f"trap_den:{d}", f"Move Shark to den space {d + 1}",
                     space=d) for d in DENS]
    return [_opt("hide_done", "✔ OK")]


def _rerolls_allowed(g):
    s = g["shark"]
    return (1 if s["growth_done"][0] else 0) + \
           (1 if s["growth_done"][2] else 0)


def _shark_pre_options(g):
    s = g["shark"]
    opts = []
    # place Currents (blue pool dice) on any empty space
    for i, d in enumerate(s["pool"]):
        if d["colour"] == "B":
            for pos in range(len(SPACES)):
                if str(pos) not in g["currents"] and pos != g["shark_pos"]:
                    opts.append(_opt(
                        f"current:{i}:{pos}",
                        f"🌊 Place Current {d['value']} on space {pos + 1}",
                        die=i, space=pos))
    # rerolls
    if s["rerolls_used"] < _rerolls_allowed(g):
        for i, d in enumerate(s["pool"]):
            opts.append(_opt(f"reroll:{i}",
                             f"🎲 Reroll {DIE_EMOJI[d['colour']]}"
                             f"{d['value']}", die=i))
    # shark cards usable before move
    for i, cid in enumerate(s["cards"]):
        card = SHARK_CARDS[cid]
        if card["effect"] in ("agile", "daring", "relentless", "ruthless",
                              "hungry", "reactive", "vigilant", "hostile",
                              "swift", "observant"):
            if card["effect"] == "daring" and not (
                    any(d["colour"] == "R" for d in s["pool"])
                    and len(s["pool"]) > 1):
                continue
            if card["effect"] == "hostile" and not g["octo"]["conf"]:
                continue
            opts.append(_opt(f"sharkcard:{i}",
                             f"🃏 {card['name']} — {card['text']}",
                             card=cid, hand_index=i))
    opts.append(_opt("to_move", "🦈 Move →"))
    return opts


def _shark_search_options(g, task):
    s = g["shark"]
    if task.get("resolve"):
        # choose which placed die resolves first
        return [_opt(f"resolve:{i}",
                     f"Resolve {DIE_EMOJI[p['colour']]}{p['value']} "
                     f"in zone {p['zone'] + 1} first", index=i)
                for i, p in enumerate(task["placed"])]
    opts = []
    used_zones = {p["zone"] for p in task["placed"]}
    for i, d in enumerate(s["pool"]):
        if d["colour"] not in ("Y", "R"):
            continue
        for z in _adjacent_zones(g):
            if z in used_zones:
                continue
            if d["value"] < ZONE_VALUE[z]:
                continue
            if d["colour"] == "Y" and g["blocks"][z]["revealed"]:
                continue
            verb = "🔍 Search" if d["colour"] == "Y" else "💥 Strike"
            opts.append(_opt(f"search:{i}:{z}",
                             f"{verb} zone {z + 1} "
                             f"({ZONE_VALUE[z]}+) with "
                             f"{DIE_EMOJI[d['colour']]}{d['value']}",
                             die=i, zone=z))
    if task["placed"]:
        opts.append(_opt("search_done", "✔ Reveal placed dice →"))
    else:
        opts.append(_opt("search_done",
                         "✔ No search/strike — keep dice for Energy"))
    return opts


def _energy_total(g):
    return sum(d["value"] for d in g["shark"]["energy"])


def _shark_energy_options(g, task):
    s = g["shark"]
    opts = []
    total = _energy_total(g)
    bonus = 5 if (s["growth_done"][1] and total <= 5 and s["energy"]) else 0
    budget = task.get("budget", total + bonus)
    for i, cid in enumerate(s["market"]):
        card = SHARK_CARDS[cid]
        if card["cost"] <= budget:
            dice = "".join(DIE_EMOJI[c] for c in card["dice"]) or "—"
            opts.append(_opt(f"buy:{i}",
                             f"🃏 Buy {card['name']} (cost {card['cost']}, "
                             f"+{dice}) — {card['text']}",
                             card=cid, market_index=i))
    if not s["reduced"]:
        for i, d in enumerate(s["energy"]):
            if d["value"] > 1:
                for j, cid in enumerate(s["market"]):
                    opts.append(_opt(
                        f"reduce:{i}:{j}",
                        f"🎲−1 {DIE_EMOJI[d['colour']]}{d['value']} to "
                        f"discard market {SHARK_CARDS[cid]['name']}",
                        die=i, market_index=j))
    must = len(s["energy"]) >= 3 and not task.get("bought")
    if not must:
        opts.append(_opt("energy_done",
                         "✔ End Shark turn" if not task.get("bought")
                         else "✔ Done buying — end turn"))
    elif not opts:
        # FAQ: full energy, can't afford, can't reduce -> return all
        opts.append(_opt("energy_done", "✔ Return Energy dice to bag"))
    return opts


# ------------------------------------------------------------- applying
def apply_action(g, idx, choice, rng=None):
    """Returns error string or None. Mutates g on success."""
    if actor_index(g) != idx:
        return "Not your turn."
    opts = {o["id"]: o for o in pending_options(g)}
    if choice not in opts:
        return "Illegal action."
    r = _rng(rng)
    task = g.get("task")
    if task:
        return _apply_task(g, idx, choice, opts[choice], r)
    if g["phase"] == "octo":
        return _apply_octo(g, choice, opts[choice], r)
    if g["phase"] in ("conf_octo", "conf_shark"):
        return _apply_conf(g, idx, opts[choice]["conf"], r)
    return "Nothing to do."


def _apply_octo(g, choice, opt, r):
    o = g["octo"]
    if choice == "draw":
        _draw_octo(g, max(0, o["hand_size"] - len(o["hand"])), r)
        _log(g, "🐙 Octopus draws back to hand size.")
        _octo_action_done(g)
        return None
    if choice.startswith("food:"):
        food = opt["food"]
        o["food_ready"].remove(food)
        _log(g, f"{BLOCKS[food][0]} Octopus uses {BLOCKS[food][1]}!")
        if food == "food_crab":
            o["hand_size"] = 5
            _draw_octo(g, max(0, 5 - len(o["hand"])), r)
        elif food == "food_lobster":
            for b in g["blocks"]:
                b["revealed"] = False
        elif food == "food_snail":
            g["task"] = {"kind": "food_search", "actor": 0,
                         "free": True}
        elif food == "food_abalone":
            g["task"] = {"kind": "learn", "actor": 0, "left": 3,
                         "optional": True, "free": True}
        return None
    if choice.startswith("discard:"):
        cid = o["hand"].pop(opt["hand_index"])
        o["discard"].append(cid)
        _log(g, f"🐙 Octopus discards {OCTO_CARDS[cid]['name']}.")
        if _revealed_zones(g):
            g["task"] = {"kind": "discard_hide", "actor": 0}
        else:
            _octo_action_done(g)
        return None
    if choice.startswith("play:"):
        cid = o["hand"][opt["hand_index"]]
        card = OCTO_CARDS[cid]
        o["hand"].pop(opt["hand_index"])
        o["played"].append(cid)
        _log(g, f"🐙 Octopus plays {card['name']}.")
        if card["cost"] > 0:
            g["task"] = {"kind": "pay", "actor": 0, "left": card["cost"],
                         "card": cid}
        else:
            _start_card_effect(g, cid, r)
        return None
    return "Unknown action."


def _start_card_effect(g, cid, r):
    card = OCTO_CARDS[cid]
    kind = card["kind"]
    if kind == "eat":
        _do_eat(g, card, r)
        return
    if kind == "swap":
        g["task"] = {"kind": "swap1", "actor": 0, "left": card["n"],
                     "octo_only": card.get("octo_only", False),
                     "card": cid}
    elif kind == "shuffle":
        picked = []
        if card.get("preselect") == "centre":
            picked = [4]
        elif card.get("preselect") == "octopus":
            picked = [z for z, b in enumerate(g["blocks"])
                      if b["kind"] == "octopus"]
        g["task"] = {"kind": "shuffle_pick", "actor": 0,
                     "n": card["n"], "picked": picked, "card": cid,
                     "hide_after": card.get("hide_after", 0)}
    elif kind == "trap_swap":
        trap_z = next(z for z, b in enumerate(g["blocks"])
                      if b["kind"] in TRAPS and not b["revealed"])
        g["blocks"][trap_z]["revealed"] = True
        _log(g, f"🐙 Reveals the trap in zone {trap_z + 1}.")
        g["task"] = {"kind": "trap_swap", "actor": 0,
                     "trap_zone": trap_z, "card": cid}
    elif kind == "hide":
        g["task"] = {"kind": "hide_pick", "actor": 0, "left": card["n"],
                     "done_ok": True, "draw": card.get("draw", 0),
                     "card": cid}
    elif kind == "learn":
        g["task"] = {"kind": "learn", "actor": 0, "left": card["n"],
                     "to_hand": card.get("to_hand", False),
                     "to_hand_left": 1 if card.get("to_hand") else 0,
                     "card": cid}


def _do_eat(g, card, r):
    o = g["octo"]
    food = card["food"]
    z = next(z for z, b in enumerate(g["blocks"]) if b["kind"] == food)
    octo_z = next(z for z, b in enumerate(g["blocks"])
                  if b["kind"] == "octopus")
    g["blocks"][octo_z]["revealed"] = True
    g["blocks"][z] = {"kind": "shell", "revealed": True}
    o["food_track"].append(food)
    o["food_ready"].append(food)
    # trash the Eat card (it is in played)
    cid = next(c for c in o["played"] if OCTO_CARDS[c].get("food") == food)
    o["played"].remove(cid)
    _log(g, f"🐙🍽 Octopus eats {BLOCKS[food][1]}! "
            f"({len(o['food_track'])}/4)")
    if len(o["food_track"]) >= 4:
        _end(g, "octopus", "🐙🍽 The Octopus ate all 4 foods — Octopus wins!")
        return
    _octo_action_done(g)


def _apply_task(g, idx, choice, opt, r):
    task = g["task"]
    kind = task["kind"]
    o, s = g["octo"], g["shark"]

    if kind == "pay":
        z = opt["zone"]
        g["blocks"][z]["revealed"] = True
        task["left"] -= _reveal_value(g, z)
        _log(g, f"🐙 Reveals zone {z + 1}: "
                f"{BLOCKS[g['blocks'][z]['kind']][0]} "
                f"{BLOCKS[g['blocks'][z]['kind']][1]}")
        if task["left"] <= 0:
            _start_card_effect(g, task["card"], r)
        return None

    if kind == "swap1":
        task["z1"] = opt["zone"]
        task["kind"] = "swap2"
        return None
    if kind == "swap2":
        z1, z2 = task["z1"], opt["zone"]
        g["blocks"][z1], g["blocks"][z2] = g["blocks"][z2], g["blocks"][z1]
        _log(g, f"🐙 Swaps blocks in zones {z1 + 1} ↔ {z2 + 1}.")
        task["left"] -= 1
        if task["left"] > 0:
            task["kind"] = "swap1"
            task.pop("z1", None)
        else:
            _octo_action_done(g)
        return None

    if kind == "shuffle_pick":
        task["picked"].append(opt["zone"])
        if len(task["picked"]) >= task["n"]:
            # blocks into the bag; Shark indicates empty spots
            task["bag"] = [g["blocks"][z]["kind"] for z in task["picked"]]
            r.shuffle(task["bag"])
            task["empty"] = list(task["picked"])
            for z in task["picked"]:
                g["blocks"][z] = {"kind": None, "revealed": False}
            task["kind"] = "shuffle_place"
            task["actor"] = 1
            _log(g, "🐙 Shuffles blocks in the bag — 🦈 Shark chooses "
                    "where they go.")
        return None
    if kind == "shuffle_place":
        z = opt["zone"]
        kind_blk = task["bag"].pop()
        g["blocks"][z] = {"kind": kind_blk, "revealed": False}
        task["empty"].remove(z)
        if not task["empty"]:
            if task.get("hide_after") and _revealed_zones(g):
                g["task"] = {"kind": "hide_pick", "actor": 0,
                             "left": task["hide_after"], "done_ok": True}
            else:
                _octo_action_done(g)
        return None

    if kind in ("hide_pick", "discard_hide"):
        if choice == "hide_done":
            draw = task.get("draw", 0)
            if draw:
                _draw_octo(g, draw, r)
            _octo_action_done(g)
            return None
        z = opt["zone"]
        g["blocks"][z]["revealed"] = False
        _log(g, f"🐙 Hides block in zone {z + 1}.")
        if kind == "discard_hide":
            _octo_action_done(g)
            return None
        task["left"] -= 1
        if task["left"] <= 0 or not _revealed_zones(g):
            draw = task.get("draw", 0)
            if draw:
                _draw_octo(g, draw, r)
            _octo_action_done(g)
        return None

    if kind == "learn":
        if choice == "learn_done":
            if task.get("free"):
                g["task"] = None
                g["phase"] = "octo"
            else:
                _octo_action_done(g)
            return None
        if choice.startswith("learn_card:"):
            pile = opt["pile"]
            cid = o["piles"][pile].pop()
            card = OCTO_CARDS[cid]
            if pile == "eat":
                # food block replaces a revealed block, enters revealed
                task["pending_food"] = card["food"]
                task["pending_card"] = cid
                task["kind"] = "learn_place"
                _log(g, f"🐙 Learns Eat card {card['name']} + food block.")
                return None
            if task.get("to_hand") and task.get("to_hand_left", 0) > 0:
                o["hand"].append(cid)
                task["to_hand_left"] -= 1
            else:
                o["discard"].append(cid)
            _log(g, f"🐙 Learns {card['name']}.")
        elif choice.startswith("learn_block:"):
            task["pending_block"] = opt["block"]
            task["kind"] = "learn_place"
            return None
        task["left"] -= 1
        if task["left"] <= 0:
            if task.get("free"):
                g["task"] = None
                g["phase"] = "octo"
            else:
                _octo_action_done(g)
        return None
    if kind == "learn_place":
        z = opt["zone"]
        old = g["blocks"][z]["kind"]
        if task.get("pending_food"):
            new = task.pop("pending_food")
            cid = task.pop("pending_card")
            o["discard"].append(cid)
            if new in o["supply_blocks"]:
                o["supply_blocks"].remove(new)
        else:
            new = task.pop("pending_block")
            o["supply_blocks"].remove(new)
        g["blocks"][z] = {"kind": new, "revealed": True}
        _log(g, f"🐙 New block in zone {z + 1}: {BLOCKS[new][0]} "
                f"{BLOCKS[new][1]} (replaces {BLOCKS[old][1]}).")
        task["kind"] = "learn"
        task["left"] -= 1
        if task["left"] <= 0:
            if task.get("free"):
                g["task"] = None
                g["phase"] = "octo"
            else:
                _octo_action_done(g)
        return None

    if kind == "food_search":
        cid = opt["card"]
        if cid in o["draw"]:
            o["draw"].remove(cid)
            r.shuffle(o["draw"])
        elif cid in o["discard"]:
            o["discard"].remove(cid)
        o["hand"].append(cid)
        _log(g, f"🐙 Searches up {OCTO_CARDS[cid]['name']}.")
        g["task"] = None
        g["phase"] = "octo"
        return None

    if kind == "trap_swap":
        z1, z2 = task["trap_zone"], opt["zone"]
        g["blocks"][z1], g["blocks"][z2] = g["blocks"][z2], g["blocks"][z1]
        _log(g, f"🐙 Swaps the trap in zone {z1 + 1} ↔ zone {z2 + 1}.")
        _octo_action_done(g)
        return None

    if kind == "conf_escape":
        colour = task["colour"]
        octo_z = next(z for z, b in enumerate(g["blocks"])
                      if b["kind"] == "octopus")
        if colour == "red":
            _shark_to_den(g, opt["space"])
        elif colour == "yellow":
            if choice.startswith("escape_shuffle:"):
                z = opt["zone"]
                kinds = [g["blocks"][octo_z]["kind"],
                         g["blocks"][z]["kind"]]
                r.shuffle(kinds)
                g["blocks"][octo_z] = {"kind": kinds[0],
                                       "revealed": False}
                g["blocks"][z] = {"kind": kinds[1], "revealed": False}
                _log(g, "🐙 Flight: Octopus hides and shuffles with "
                        f"zone {z + 1}.")
            else:
                g["blocks"][octo_z]["revealed"] = False
                _log(g, "🐙 Flight: Octopus hides without shuffling.")
        elif colour == "grey":
            z = opt["zone"]
            g["blocks"][octo_z], g["blocks"][z] = \
                g["blocks"][z], g["blocks"][octo_z]
            _log(g, f"🐙 Flinch: Octopus swaps with zone {z + 1}.")
        g["phase"] = "shark"
        _to_energy(g, r)
        return None

    if kind == "trap":
        return _apply_trap(g, choice, opt, r)

    if kind == "shark_pre":
        return _apply_shark_pre(g, choice, opt, r)
    if kind == "shark_move":
        return _apply_shark_move(g, choice, opt, r)
    if kind == "shark_search":
        return _apply_shark_search(g, choice, opt, r)
    if kind == "shark_energy":
        return _apply_shark_energy(g, choice, opt, r)
    return "Unknown task."


def _apply_trap(g, choice, opt, r):
    task = g["task"]
    trap = task["trap"]
    if choice == "hide_done":
        _after_trap(g, r)
        return None
    if choice.startswith("hide:"):
        z = opt["zone"]
        g["blocks"][z]["revealed"] = False
        _log(g, f"🪤 Octopus hides zone {z + 1}.")
        task["left"] -= 1
        if task["left"] <= 0:
            _after_trap(g, r)
        return None
    if choice.startswith("trap_current:"):
        pos = str(opt["space"])
        die = g["currents"].pop(pos)
        g["shark"]["bag"].append(die["colour"])
        _log(g, f"🪤 Current on space {opt['space'] + 1} removed.")
        task["left"] -= 1
        if task["left"] <= 0 or not g["currents"]:
            _after_trap(g, r)
        return None
    if choice.startswith("trap_den:"):
        _shark_to_den(g, opt["space"])
        _after_trap(g, r)
        return None
    return "Unknown trap action."


def _shark_to_den(g, den):
    if str(den) in g["currents"]:
        die = g["currents"].pop(str(den))
        g["shark"]["bag"].append(die["colour"])
    g["shark_pos"] = den
    g["shark_dir_from"] = None
    _log(g, f"🦈 Shark returns to den space {den + 1}.")


def _after_trap(g, r):
    task = g["task"]
    resume = task.get("resume")
    g["task"] = resume
    if resume and resume["kind"] == "shark_search" and \
            resume.get("placed"):
        _resolve_next_placed(g, r)
    elif resume and resume["kind"] == "shark_search":
        _to_energy(g, r)


def _apply_shark_pre(g, choice, opt, r):
    s = g["shark"]
    if choice == "to_move":
        g["task"] = {"kind": "shark_move", "actor": 1}
        return None
    if choice.startswith("current:"):
        die = s["pool"].pop(opt["die"])
        g["currents"][str(opt["space"])] = die
        _log(g, f"🌊 Current {die['value']} placed on space "
                f"{opt['space'] + 1}.")
        return None
    if choice.startswith("reroll:"):
        d = s["pool"][opt["die"]]
        d["value"] = r.randint(1, 6)
        s["rerolls_used"] += 1
        _log(g, f"🎲 Rerolled to {DIE_EMOJI[d['colour']]}{d['value']}.")
        return None
    if choice.startswith("sharkcard:"):
        cid = s["cards"].pop(opt["hand_index"])
        card = SHARK_CARDS[cid]
        _log(g, f"🦈 Shark uses {card['name']}.")
        eff = card["effect"]
        if eff == "agile":
            g["shark_dir_from"] = None
        elif eff == "swift":
            s["swift"] += 1
        elif eff == "observant":
            s["observant"] = True
        elif eff == "hungry":
            if s["bag"]:
                s["pool"].append({"colour": s["bag"].pop(),
                                  "value": r.randint(1, 6)})
        elif eff == "relentless":
            for d in s["pool"][:2]:
                d["value"] = r.randint(1, 6)
        elif eff == "ruthless":
            if s["pool"]:
                d = max(s["pool"], key=lambda x: x["value"])
                d["value"] = min(6, d["value"] + 2)
        elif eff == "daring":
            reds = [d for d in s["pool"] if d["colour"] == "R"]
            others = [d for d in s["pool"] if d["colour"] != "R"]
            if reds and others:
                s["pool"].remove(others[0])
                reds[0]["value"] = 6
                if _hunger_add(g, others[0]["colour"]):
                    return None
        elif eff == "vigilant":
            if s["pool"]:
                s["saved"] = s["pool"].pop(0)
        elif eff == "reactive":
            returned = s["pool"][:2]
            s["pool"] = s["pool"][2:]
            for d in returned:
                s["bag"].append(d["colour"])
            if s["bag"]:
                # choose replacement: take a red if present, else best
                colour = "R" if "R" in s["bag"] else s["bag"][-1]
                s["bag"].remove(colour)
                s["pool"].append({"colour": colour,
                                  "value": r.randint(1, 6)})
        elif eff == "hostile":
            if g["octo"]["conf"]:
                colour = r.choice(g["octo"]["conf"])
                g["octo"]["conf"].remove(colour)
                if colour in s["conf"]:
                    s["conf"].remove(colour)
                _log(g, f"🦈 Hostile trashes the {colour} confrontation "
                        f"cards!")
        return None
    return "Unknown action."


def _apply_shark_move(g, choice, opt, r):
    s = g["shark"]
    if choice == "swift_done":
        s["swift"] = 0
        _to_search(g)
        return None
    if choice == "move_stuck":
        # FAQ: return closest Current to bag, move into that space
        if g["currents"]:
            pos = min(g["currents"], key=lambda p: int(p))
            die = g["currents"].pop(pos)
            s["bag"].append(die["colour"])
            g["shark_dir_from"] = g["shark_pos"]
            g["shark_pos"] = int(pos)
        s["moved"] = True
        _to_search(g)
        return None
    dest, path = opt["space"], opt["path"]
    via = [p for p in path[1:-1] if str(p) in g["currents"]]
    if via and s["used_current_first"] is None:
        first = via[0]
        die = g["currents"].pop(str(first))
        s["used_current_first"] = die
        _growth_add(g, die["colour"])
        _log(g, f"🌊 Shark rides Currents; first used Current "
                f"({die['value']}) goes to Growth.")
    g["shark_dir_from"] = path[-2] if len(path) > 1 else g["shark_pos"]
    g["shark_pos"] = dest
    s["moved"] = True
    _log(g, f"🦈 Shark swims to space {dest + 1} "
            f"(adjacent zones {[z + 1 for z in _adjacent_zones(g)]}).")
    if s["swift"] > 0:
        s["swift"] -= 1
        # stay in shark_move for the extra space (or swift_done)
        g["task"] = {"kind": "shark_move", "actor": 1}
        return None
    _to_search(g)
    return None


def _to_search(g):
    g["task"] = {"kind": "shark_search", "actor": 1, "placed": []}


def _apply_shark_search(g, choice, opt, r):
    s = g["shark"]
    task = g["task"]
    if choice.startswith("resolve:"):
        placed = task["placed"]
        task["placed"] = [placed[opt["index"]]] + \
            [p for i, p in enumerate(placed) if i != opt["index"]]
        task.pop("resolve", None)
        _resolve_next_placed(g, r)
        return None
    if choice.startswith("search:"):
        die = s["pool"].pop(opt["die"])
        task["placed"].append({"colour": die["colour"],
                               "value": die["value"], "zone": opt["zone"]})
        _log(g, f"🦈 Places {DIE_EMOJI[die['colour']]}{die['value']} "
                f"on zone {opt['zone'] + 1}.")
        return None
    if choice == "search_done":
        if len(task["placed"]) > 1:
            task["resolve"] = True
            return None
        if task["placed"]:
            _resolve_next_placed(g, r)
        else:
            _to_energy(g, r)
        return None
    return "Unknown action."


def _resolve_next_placed(g, r):
    task = g["task"]
    if not task or not task.get("placed"):
        _to_energy(g, r)
        return
    p = task["placed"].pop(0)
    z = p["zone"]
    blk = g["blocks"][z]
    was_revealed = blk["revealed"]
    blk["revealed"] = True
    kind = blk["kind"]
    verb = "🔍 Search" if p["colour"] == "Y" else "💥 Strike"
    _log(g, f"{verb} zone {z + 1}: {BLOCKS[kind][0]} {BLOCKS[kind][1]}!")
    if p["colour"] == "Y":
        _growth_add(g, "Y")
    # trap?
    if kind in TRAPS and not was_revealed:
        if g["shark"].get("observant"):
            g["shark"]["observant"] = False
            _log(g, "🦈 Observant: trap ignored!")
        else:
            left = {"trap_hide2": 2, "trap_current1": 1,
                    "trap_current2": 2, "trap_den": 1}[kind]
            resume = task
            g["task"] = {"kind": "trap", "actor": 0, "trap": kind,
                         "zone": z, "left": left, "resume": resume}
            if p["colour"] == "R":
                if _hunger_add(g, "R"):
                    return
            return
    if p["colour"] == "R":
        if kind == "octopus":
            # confrontation! red die to Hunger after (if survives)
            g["task"] = None
            g["phase"] = "conf_octo"
            g["conf_pending_hunger"] = True
            _log(g, "⚔️ The Shark struck the Octopus — confrontation!")
            return
        if _hunger_add(g, "R"):
            return
    if task.get("placed"):
        _resolve_next_placed(g, r)
    else:
        _to_energy(g, r)


def _to_energy(g, r):
    if g["phase"] == "game_end":
        return
    s = g["shark"]
    # remaining pool dice -> stored Energy (3 slots; excess to bag)
    for d in s["pool"]:
        if len(s["energy"]) < 3:
            s["energy"].append(d)
        else:
            s["bag"].append(d["colour"])
    s["pool"] = []
    g["phase"] = "shark"
    g["task"] = {"kind": "shark_energy", "actor": 1, "bought": False,
                 "budget": None}
    total = _energy_total(g)
    bonus = 5 if (s["growth_done"][1] and 0 < total <= 5) else 0
    g["task"]["budget"] = total + bonus
    if not s["energy"]:
        _end_shark_turn(g)


def _apply_shark_energy(g, choice, opt, r):
    s = g["shark"]
    task = g["task"]
    if choice.startswith("buy:"):
        cid = s["market"].pop(opt["market_index"])
        card = SHARK_CARDS[cid]
        task["budget"] -= card["cost"]
        task["bought"] = True
        s["cards"].append(cid)
        for c in card["dice"]:
            if s["supply"].get(c, 0) > 0:
                s["supply"][c] -= 1
                s["bag"].append(c)
        if s["deck"]:
            s["market"].append(s["deck"].pop())
        _log(g, f"🦈 Buys {card['name']} for {card['cost']} Energy.")
        return None
    if choice.startswith("reduce:"):
        d = s["energy"][opt["die"]]
        d["value"] -= 1
        task["budget"] -= 1
        s["reduced"] = True
        old = s["market"].pop(opt["market_index"])
        if s["deck"]:
            s["market"].append(s["deck"].pop())
        _log(g, f"🦈 Reduces a die to discard {SHARK_CARDS[old]['name']} "
                f"from the market.")
        return None
    if choice == "energy_done":
        if task.get("bought") and s["energy"]:
            # one stored die to Hunger, rest to bag
            die = s["energy"].pop(0)
            for d in s["energy"]:
                s["bag"].append(d["colour"])
            s["energy"] = []
            _log(g, "🦈 Stored Energy spent: one die to Hunger.")
            if _hunger_add(g, die["colour"]):
                return None
        elif len(s["energy"]) >= 3 and not task.get("bought"):
            # FAQ escape hatch
            for d in s["energy"]:
                s["bag"].append(d["colour"])
            s["energy"] = []
        _end_shark_turn(g)
        return None
    return "Unknown action."


def _end_shark_turn(g):
    if g["phase"] == "game_end":
        return
    g["task"] = None
    _begin_octo_turn(g)


def _apply_conf(g, idx, colour, r):
    if g["phase"] == "conf_octo":
        g["conf_octo_choice"] = colour
        g["phase"] = "conf_shark"
        _log(g, "🐙 Octopus secretly chooses a survival strategy…")
        return None
    # shark chose
    octo_choice = g.pop("conf_octo_choice", None)
    _log(g, f"⚔️ Octopus: {CONFRONT[octo_choice]['name']} ({octo_choice}) "
            f"vs Shark counter: {colour}.")
    if colour == octo_choice:
        _end(g, "shark", "🦈⚔️ The Shark countered the escape — "
                         "Shark wins!")
        return None
    # escape: trash both cards of the octopus colour
    if octo_choice in g["octo"]["conf"]:
        g["octo"]["conf"].remove(octo_choice)
    if octo_choice in g["shark"]["conf"]:
        g["shark"]["conf"].remove(octo_choice)
    _log(g, f"🐙 The Octopus escapes with {CONFRONT[octo_choice]['name']}!")
    # red strike die to Hunger
    if g.pop("conf_pending_hunger", False):
        if _hunger_add(g, "R"):
            return None
    # Octopus resolves its escape effect on the board, then the
    # Shark turn continues to the Energy step.
    g["phase"] = "shark"
    g["task"] = {"kind": "conf_escape", "actor": 0,
                 "colour": octo_choice}
    return None


# ------------------------------------------------------------- views
def _card_view(cid, table):
    c = table[cid]
    return {"id": cid, "name": c["name"], "cost": c["cost"],
            "text": c["text"], "kind": c.get("kind"),
            "dice": c.get("dice", "")}


def state_for_player(g, viewer_index):
    """Public board + viewer's private info only."""
    me = viewer_index if viewer_index in (0, 1) else None
    board = {
        "phase": g["phase"], "turn": g.get("turn", 0),
        "winner": g.get("winner"), "win_reason": g.get("win_reason"),
        "players": [{"name": p["name"], "user_id": p["user_id"],
                     "role": p.get("role"),
                     "npc": bool(p.get("is_npc") or p.get("npc"))}
                    for p in g["players"]],
        "winners": ([0] if g.get("winner") == "octopus" else
                    [1] if g.get("winner") == "shark" else []),
        "events": list(g.get("events", [])),
        "zone_values": ZONE_VALUE, "zone_kinds": ZONE_KIND,
        "spaces": [{"x": x, "y": y, "zones": list(zs)}
                   for x, y, zs in SPACES],
        "dens": list(DENS),
        "shark_pos": g.get("shark_pos"),
        "currents": {k: dict(v) for k, v in g.get("currents", {}).items()},
        "blocks": [],
        "options": [],
        "hint": _hint(g),
    }
    for z, b in enumerate(g.get("blocks", [])):
        if b["kind"] is None:
            board["blocks"].append({"zone": z, "kind": None,
                                    "revealed": False, "empty": True})
        elif b["revealed"] or me == 0:
            board["blocks"].append({
                "zone": z, "kind": b["kind"], "revealed": b["revealed"],
                "emoji": BLOCKS[b["kind"]][0],
                "label": BLOCKS[b["kind"]][1]})
        else:
            board["blocks"].append({"zone": z, "kind": "hidden",
                                    "revealed": False, "emoji": "🪵",
                                    "label": "Hidden block"})
    if g.get("octo"):
        o = g["octo"]
        board["octo"] = {
            "hand_size": o["hand_size"],
            "hand_count": len(o["hand"]),
            "draw_count": len(o["draw"]),
            "discard": [_card_view(c, OCTO_CARDS) for c in o["discard"]],
            "piles": {k: len(v) for k, v in o["piles"].items()},
            "eat_top": (_card_view(o["piles"]["eat"][-1], OCTO_CARDS)
                        if o["piles"]["eat"] else None),
            "food_track": list(o["food_track"]),
            "food_ready": list(o["food_ready"]) if me == 0 else
                          len(o["food_ready"]),
            "actions_left": o["actions_left"],
            "conf": list(o["conf"]),
            "supply_blocks": sorted(set(o["supply_blocks"])),
        }
        if me == 0:
            board["octo"]["hand"] = [_card_view(c, OCTO_CARDS)
                                     for c in o["hand"]]
    if g.get("shark"):
        s = g["shark"]
        board["shark"] = {
            "bag_count": len(s["bag"]),
            "bag": (sorted(s["bag"]) if me == 1 else None),
            "pool": [dict(d) for d in s["pool"]],
            "energy": [dict(d) for d in s["energy"]],
            "hunger": list(s["hunger"]),
            "growth": list(s["growth"]),
            "growth_done": list(s["growth_done"]),
            "market": [_card_view(c, SHARK_CARDS) for c in s["market"]],
            "deck_count": len(s["deck"]),
            "cards": [_card_view(c, SHARK_CARDS) for c in s["cards"]],
            "conf": list(s["conf"]),
        }
    actor = actor_index(g)
    board["actor"] = actor
    board["pending_options"] = []
    if me is not None and me == actor:
        board["options"] = pending_options(g)
        board["pending_options"] = board["options"]
    return board


def _hint(g):
    if g["phase"] == "lobby":
        return "Lobby: 2 players — first seated is 🐙 Octopus, second 🦈 Shark."
    if g["phase"] == "game_end":
        return g.get("win_reason") or "Game over."
    task = g.get("task") or {}
    hints = {
        "pay": "🐙 Pay the cost: reveal blocks.",
        "swap1": "🐙 Tap a block to swap.",
        "swap2": "🐙 Tap the adjacent block to swap with.",
        "shuffle_pick": "🐙 Pick hidden blocks to shuffle.",
        "shuffle_place": "🦈 Shark: choose where shuffled blocks go.",
        "hide_pick": "🐙 Hide blocks.",
        "discard_hide": "🐙 Hide 1 block (or none).",
        "learn": "🐙 Learn: gain cards/blocks.",
        "learn_place": "🐙 Choose which revealed block to replace.",
        "food_search": "🐌 Search for a card.",
        "trap": "🪤 Trap! 🐙 Octopus resolves it.",
        "shark_pre": "🦈 Place Currents / reroll / use cards, then Move.",
        "shark_move": "🦈 Swim to the next space (Currents chain down).",
        "shark_search": "🦈 Search 🔍 / Strike 💥 adjacent zones, or keep dice.",
        "shark_energy": "🦈 Stored Energy buys Shark cards.",
        "trap_swap": "🐙 Swap the revealed trap with another block.",
        "conf_escape": "🐙 Resolve the escape effect on the board.",
    }
    if task.get("kind") in hints:
        return hints[task["kind"]]
    if g["phase"] == "octo":
        return f"🐙 Octopus: {g['octo']['actions_left']} action(s) left."
    if g["phase"] == "conf_octo":
        return "⚔️ 🐙 Secretly choose a survival strategy."
    if g["phase"] == "conf_shark":
        return "⚔️ 🦈 Secretly choose a counter card."
    return ""


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🦈🐙 <b>Kelp</b> lobby ({len(g['players'])}/2): {names}\n"
                f"First seated = 🐙 Octopus, second = 🦈 Shark.\n"
                f"/kelp_join · /kelp_join_npc · /kelp_start · /kelp_rules")
    lines = ["🦈🐙 <b>Kelp: Shark vs Octopus</b>"]
    if g["phase"] == "game_end":
        lines.append(g.get("win_reason") or "Game over.")
        return "\n".join(lines)
    o, s = g["octo"], g["shark"]
    grid = []
    for row in range(3):
        cells = []
        for col in range(3):
            z = row * 3 + col
            b = g["blocks"][z]
            if b["kind"] is None:
                cells.append("⬜")
            elif b["revealed"]:
                cells.append(BLOCKS[b["kind"]][0])
            else:
                cells.append("🪵")
        grid.append(" ".join(cells))
    lines.append("\n".join(grid))
    lines.append(f"🍽 Food {len(o['food_track'])}/4 · "
                 f"🦈 Hunger {len(s['hunger'])}/7 · "
                 f"Growth {sum(s['growth_done'])}/4 · "
                 f"Shark on space {(g['shark_pos'] or 0) + 1}")
    lines.append(_hint(g))
    return "\n".join(lines)


# ------------------------------------------------------------- NPC
def _npc_choose(g, rng):
    opts = pending_options(g)
    if not opts:
        return None
    actor = actor_index(g)
    # Heuristics: prefer eating, learning, striking/searching,
    # moving toward revealed octopus / centre, buying red dice.
    def score(o):
        oid, label = o["id"], o["label"]
        sc = rng.random()
        if oid.startswith("play:"):
            card = OCTO_CARDS[o["card"]]
            sc += {"eat": 100, "learn": 30, "hide": 20,
                   "swap": 15, "shuffle": 12}.get(card["kind"], 0)
        if oid == "draw":
            sc += 25
        if oid.startswith("discard:"):
            sc += 1
        if oid.startswith("pay:"):
            # reveal shells first, never the octopus if avoidable
            kind = g["blocks"][o["zone"]]["kind"]
            sc += {"shell": 10, "double_shell": 4}.get(kind, 0)
            if kind == "octopus":
                sc -= 50
        if oid.startswith("search:"):
            sc += 40 if "Strike" in label else 30
            if g["blocks"][o["zone"]]["revealed"]:
                sc += 20  # strike known block
        if oid.startswith("move:"):
            zones = SPACES[o["space"]][2]
            for z in zones:
                b = g["blocks"][z]
                if b["revealed"] and b["kind"] == "octopus":
                    sc += 60
                if not b["revealed"]:
                    sc += 5
        if oid.startswith("buy:"):
            card = SHARK_CARDS[o["card"]]
            sc += card["dice"].count("R") * 20 + len(card["dice"]) * 5
        if oid.startswith("learn_card:eat"):
            sc += 50
        if oid.startswith("learn"):
            sc += 20
        if oid in ("to_move", "search_done", "energy_done", "hide_done",
                   "learn_done", "swift_done"):
            sc += 8
        if oid.startswith("current:"):
            sc += 3
        if oid.startswith("conf:"):
            sc += rng.random() * 10
        return sc
    return max(opts, key=score)["id"]


def autoplay_npcs(g, events=None, rng=None, on_step=None, max_steps=400):
    """Play NPC seats until a human must act or the game ends.
    NPC detection: player dicts with is_npc/npc flag (bot.py)."""
    r = _rng(rng)
    steps = 0
    started = False
    while steps < max_steps:
        idx = actor_index(g)
        if idx is None:
            break
        player = g["players"][idx]
        if not (player.get("is_npc") or player.get("npc")
                or player.get("user_id", 0) < 0):
            break
        if on_step and not started:
            started = True
            on_step(g)
        choice = _npc_choose(g, r)
        if choice is None:
            break
        err = apply_action(g, idx, choice, rng=r)
        if err:
            break
        steps += 1
        if on_step:
            on_step(g)
    return steps


RULES = """🦈🐙 <b>Kelp: Shark vs Octopus</b> (2 players, asymmetric)
First seated = 🐙 Octopus, second = 🦈 Shark.

<b>🐙 Octopus</b> — 2 actions per turn: play a card (pay by revealing
hidden blocks; double shell counts 2), draw back to hand size, or
discard a card then hide 1 block. Move cards swap/shuffle blocks,
Hide cards re-hide them, Learn gains new cards/blocks (Eat card +
matching food block count as one), Eat needs the Octopus adjacent
to the matching food. Win by eating all 4 foods or surviving until
the Shark's 7th Hunger die.

<b>🦈 Shark</b> — draw &amp; roll dice from your bag: 🟦 Currents
(place on current spaces, swim over chains in decreasing order),
🟨 Search (reveal a hidden block in an adjacent zone, die ≥ zone
value: centre 2+, kelp 4+, rocky 5+), 🟥 Strike (attack a block;
used red dice go to Hunger). Used search dice + first used Current
fill Growth tiles (3 dice = permanent ability). Leftover dice are
stored Energy: spend their pips on Shark cards (one spent die goes
to Hunger; 3 stored dice must be spent).

<b>⚔️ Confrontation</b> — striking the Octopus: both secretly pick
a colour card. Match = Shark wins. Otherwise the Octopus escapes
with its strategy effect and that colour pair is trashed, so the
next confrontation is 50/50 and the third is certain.

Commands: /kelp_join · /kelp_join_npc · /kelp_start ·
/kelp_act &lt;action_id&gt; · /kelp_rules · /kelp_cancel · /kelp_rematch"""
