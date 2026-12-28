"""The White Castle Duel (FB-0364) -- pure engine, 2 players.

Faithful to the Devir EN rulebook via /tmp/wcd-research/SPEC.md
(BGA release thewhitecastleduel/261126-1112 sprites + CSS).

Assumptions / simplifications (also in assets/whitecastleduel/README.md):
- Random setup only; the first-game printed layout is not decoded.
- Social Climbing rewards: bottom box of each tile is the first step
  landed on that tile (order within a tile was not verified live).
- Courtier step 7 (printed top) grants no landing reward (unknown);
  moves beyond step 7 are illegal (a 2-step move must land <= 7).
- Coins + Daimyo Seals storage cap 10: excess gains are lost
  (the rulebook lets you discard stored items to make room; we do
  not prompt for that swap).  Resources cap 7, Change tiles cap 2.
- If a player somehow has no legal Lantern-token placement in the
  Outgoing round, an emergency placement ignoring the colour rule
  is offered so the game can never soft-lock.
- Garden/Training/Courtier with no space/seals left is unavailable
  (Well benefit instead, for a main adjacent action).

Design: a serialisable task queue (g["queue"]) drives every nested
choice; pending_options() renders the head task (or the turn stage)
as tappable options.  Main adjacent actions carry on_skip="well";
optional scroll/nested effects carry on_skip=None (no Well).
"""
import copy
import random

MAX_PLAYERS = 2
MIN_PLAYERS = 2
COLOURS = ("white", "red", "black")
RESOURCES = ("food", "iron", "pearl")
RES_EMOJI = {"food": "🍚", "iron": "⚙️", "pearl": "🦪"}
COL_EMOJI = {"white": "⚪", "red": "🔴", "black": "⚫"}
BASE_REWARD = {"red": "food", "black": "iron", "white": "pearl"}
# Castle adjacency: location -> (left, right); each side is
# ("act", slot) or ("deck", deck_index).
ADJACENCY = [
    (("act", 0), ("act", 1)),
    (("act", 2), ("deck", 0)),
    (("deck", 0), ("act", 3)),
    (("deck", 1), ("act", 4)),
    (("act", 4), ("act", 5)),
    (("act", 5), ("deck", 2)),
]
ACTIVATIONS = {1: "garden", 2: "improve", 3: "trade",
               4: "courtier", 5: "training", 6: "lantern"}
ACT_LABEL = {"garden": "🌉 Garden", "improve": "🔄 Improve ×2",
             "trade": "⛵ Trade", "courtier": "🏯 Courtier",
             "training": "🏋️ Training", "lantern": "🏮 Lantern"}
GARDEN_BOTTOM = [  # end-game icons per column, left -> right
    {"flags": 1}, {"katana": 1}, {"white_cranes": 1},
    {"flags": 2}, {"kabuto": 1}, {"white_cranes": 2}]


def _e(kind, **kw):
    d = {"e": kind}
    d.update(kw)
    return d


# Influence cards: id -> (cost, currency, scroll effects, back icons)
# currency: "coins" (Flag), "seals" (Origami), "either" (Weapon).
WEAPON = {
    1: (1, "either", [_e("pay_res_any", n=1), _e("gain_seal", n=3)], {"katana": 1}),
    2: (1, "either", [_e("gain_res_any", n=2)], {"katana": 1}),
    3: (1, "either", [_e("gain_res_any", n=1), _e("gain_cs", n=1)], {"katana": 1}),
    4: (1, "either", [_e("gain_res", res="food", n=2)], {"katana": 1}),
    5: (1, "either", [_e("lantern_card")], {"kabuto": 1}),
    6: (2, "either", [_e("pay_seal", n=1), _e("improve", n=2)], {"kabuto": 1}),
    7: (2, "either", [_e("fan", n=2), _e("change", n=1)], {"kabuto": 1}),
    8: (2, "either", [_e("action", name="garden", discount=0)], {"kabuto": 1}),
    9: (2, "either", [_e("pay_seal", n=1),
                       _e("action", name="trade", discount=1)], {"katana": 2}),
    10: (2, "either", [_e("pay_seal", n=1),
                        _e("action", name="courtier", discount=1)], {"katana": 2}),
    11: (3, "either", [_e("improve", n=1)], {"kabuto": 1, "katana": 1}),
    12: (3, "either", [_e("lantern_card", activate=True)],
         {"kabuto": 1, "katana": 1}),
}
FLAG = {
    1: (1, "coins", [_e("pay_res_any", n=1), _e("fan", n=3)], {"flags": 2}),
    2: (1, "coins", [_e("gain_res", res="iron", n=2)], {"flags": 2}),
    3: (1, "coins", [_e("gain_res_any", n=1), _e("gain_cs", n=1)], {"flags": 2}),
    4: (1, "coins", [_e("lantern_card")], {"flags": 2}),
    5: (1, "coins", [_e("gain_seal", n=2)], {"flags": 2}),
    6: (2, "coins", [_e("action", name="trade", discount=0)], {"flags": 2}),
    7: (2, "coins", [_e("activate", colour="any")], {"flags": 3}),
    8: (2, "coins", [_e("pay_seal", n=1),
                      _e("action", name="training", discount=1)], {"flags": 3}),
    9: (2, "coins", [_e("pay_seal", n=1),
                      _e("action", name="garden", discount=1)], {"flags": 3}),
    10: (2, "coins", [_e("well", n=2)], {"flags": 3}),
    11: (3, "coins", [_e("lantern_card", activate=True)], {"flags": 3}),
    12: (3, "coins", [_e("improve", n=1)], {"flags": 3}),
}
ORIGAMI = {
    1: (1, "seals", [_e("pay_res_any", n=1), _e("gain_coin", n=3)],
        {"blue_cranes": 1}),
    2: (1, "seals", [_e("change", n=1)], {"blue_cranes": 1}),
    3: (1, "seals", [_e("gain_res", res="pearl", n=2)], {"blue_cranes": 1}),
    4: (1, "seals", [_e("well", n=1), _e("lantern_card")], {"blue_cranes": 1}),
    5: (1, "seals", [_e("pay_coin", n=1), _e("improve", n=1)],
        {"blue_cranes": 1}),
    6: (2, "seals", [_e("gain_coin", n=5)], {"blue_cranes": 1}),
    7: (2, "seals", [_e("fan", n=2), _e("lantern_card")], {"blue_cranes": 2}),
    8: (2, "seals", [_e("pay_coin", n=1), _e("gain_res_any", n=3)],
        {"blue_cranes": 2}),
    9: (2, "seals", [_e("pay_coin", n=1),
                      _e("action", name="training", discount=1)],
        {"blue_cranes": 2}),
    10: (2, "seals", [_e("pay_coin", n=1),
                       _e("action", name="courtier", discount=1)],
         {"blue_cranes": 2}),
    11: (3, "seals", [_e("lantern_card", activate=True)], {"blue_cranes": 2}),
    12: (3, "seals", [_e("improve", n=1)], {"blue_cranes": 2}),
}
CARD_TYPES = {"weapon": WEAPON, "flag": FLAG, "origami": ORIGAMI}
TYPE_LABEL = {"weapon": "⚔️ Weapon", "flag": "🚩 Flag",
              "origami": "🦢 Origami"}
# Lantern cards: id -> (colour, reward) reward in
# coin/seal/fan/food/iron/pearl.
LANTERN_CARDS = {}
for _i, _r in enumerate(["coin", "iron", "food", "fan", "seal"], 1):
    LANTERN_CARDS[_i] = ("white", _r)
for _i, _r in enumerate(["coin", "iron", "pearl", "fan", "seal"], 6):
    LANTERN_CARDS[_i] = ("red", _r)
for _i, _r in enumerate(["seal", "pearl", "food", "fan", "coin"], 11):
    LANTERN_CARDS[_i] = ("black", _r)
# Starting Resource cards: id -> (lantern colour, lantern reward, gains)
STARTING = {
    1: ("black", "seal", [_e("gain_res", res="pearl", n=1),
                           _e("gain_res", res="food", n=2),
                           _e("gain_coin", n=3)]),
    2: ("black", "coin", [_e("change", n=1),
                           _e("gain_res", res="pearl", n=2),
                           _e("gain_seal", n=3)]),
    3: ("red", "seal", [_e("fan", n=3), _e("gain_res", res="iron", n=2),
                         _e("gain_seal", n=1), _e("gain_coin", n=2)]),
    4: ("red", "coin", [_e("gain_res", res="pearl", n=2),
                         _e("gain_res", res="iron", n=1),
                         _e("gain_seal", n=2)]),
    5: ("white", "seal", [_e("change", n=1),
                           _e("gain_res", res="iron", n=1),
                           _e("gain_res", res="food", n=1),
                           _e("gain_coin", n=2)]),
    6: ("white", "coin", [_e("fan", n=3), _e("gain_res", res="food", n=2),
                           _e("gain_seal", n=2), _e("gain_coin", n=1)]),
}
# Garden tiles: id -> (stone reward, plant reward)
GARDEN_TILES = {
    1: ([_e("fan", n=1)], [_e("fan", n=3)]),
    2: ([_e("gain_seal", n=2)], [_e("change", n=1)]),
    3: ([_e("gain_coin", n=2)], [_e("activate", colour="any")]),
    4: ([_e("gain_cs", n=1)], [_e("improve", n=1)]),
    5: ([_e("gain_res", res="pearl", n=1)], [_e("activate", colour="white")]),
    6: ([_e("gain_res_any", n=1)], [_e("activate", colour="red")]),
    7: ([_e("gain_res", res="iron", n=1)], [_e("activate", colour="black")]),
    8: ([_e("lantern_card")], [_e("buy")]),
}
# Training yard tiles: id -> (reward A, reward B) choose 1.
YARD_BASIC = {
    1: ([_e("lantern_card")], [_e("fan", n=2)]),
    2: ([_e("gain_cs", n=2)], [_e("change", n=1)]),
    3: ([_e("gain_coin", n=2)], [_e("gain_res", res="pearl", n=2)]),
    4: ([_e("gain_seal", n=2)], [_e("gain_res", res="food", n=2)]),
}
YARD_ELITE = {
    1: ([_e("action", name="garden", discount=1)], [_e("buy", free=True)]),
    2: ([_e("action", name="trade", discount=1)],
        [_e("lantern_card", activate=True)]),
    3: ([_e("action", name="courtier", discount=1)], [_e("improve", n=2)]),
    4: ([_e("action", name="training", discount=1)], [_e("fan", n=5)]),
}
# Social Climbing tiles: id -> (light boxes, grey boxes), boxes listed
# top-to-bottom as printed; bottom box = first step (assumption).
def _boxes(*items):
    return list(items)

CLIMBING = {
    1: (_boxes(None, [_e("lantern_card")], [_e("gain_seal", n=2)]),
        _boxes(None, [_e("activate", colour="white")], [_e("change", n=1)])),
    2: (_boxes([_e("lantern_card")], None, [_e("gain_cs", n=2)]),
        _boxes([_e("improve", n=1)], None, [_e("buy")])),
    3: (_boxes([_e("gain_coin", n=2)], None, [_e("gain_res", res="food", n=2)]),
        _boxes([_e("activate", colour="black")], None, [_e("change", n=1)])),
    4: (_boxes(None, [_e("gain_res", res="iron", n=2)], [_e("lantern_card")]),
        _boxes(None, [_e("fan", n=2)], [_e("activate", colour="red")])),
    5: (_boxes(None, [_e("gain_res", res="food", n=2)], [_e("gain_cs", n=2)]),
        _boxes(None, [_e("buy")], [_e("fan", n=2)])),
    6: (_boxes([_e("gain_res", res="iron", n=2)], None, [_e("gain_coin", n=2)]),
        _boxes([_e("fan", n=2)], None, [_e("change", n=1)])),
}
MERCHANDISE = {
    "common": {1: {"white_cranes": 1}, 2: {"katana": 1}, 3: {"flags": 2}},
    "luxury": {1: {"white_cranes": 2}, 2: {"kabuto": 1, "katana": 1},
               3: {"flags": 3}},
}


def effect_label(effects):
    parts = []
    for e in effects or []:
        k = e["e"]
        if k == "gain_res":
            parts.append(f"+{e['n']} {RES_EMOJI[e['res']]}")
        elif k == "gain_res_any":
            parts.append(f"+{e['n']} resource")
        elif k == "pay_res_any":
            parts.append(f"pay {e['n']} resource →")
        elif k == "gain_coin":
            parts.append(f"+{e['n']} 🪙")
        elif k == "gain_seal":
            parts.append(f"+{e['n']} 🔱")
        elif k == "gain_cs":
            parts.append(f"+{e['n']} 🪙/🔱")
        elif k == "pay_coin":
            parts.append(f"pay {e['n']} 🪙 →")
        elif k == "pay_seal":
            parts.append(f"pay {e['n']} 🔱 →")
        elif k == "fan":
            parts.append(f"+{e['n']} 🪭")
        elif k == "change":
            parts.append(f"+{e['n']} 🔀 Change")
        elif k == "lantern_card":
            parts.append("🏮 Lantern card" +
                         (" + activate" if e.get("activate") else ""))
        elif k == "activate":
            c = e.get("colour", "any")
            parts.append("activate " +
                         ("any 🏮" if c == "any" else COL_EMOJI[c] + " 🏮"))
        elif k == "improve":
            parts.append(f"🔄 Improve ×{e['n']}")
        elif k == "action":
            parts.append(ACT_LABEL[e["name"]] +
                         (" −1" if e.get("discount") else ""))
        elif k == "well":
            parts.append(f"⛲ Well ×{e['n']}")
        elif k == "buy":
            parts.append("free Influence card" if e.get("free")
                         else "buy Influence")
        else:
            parts.append(k)
    return ", ".join(parts) or "nothing"


def new_player(user_id, name):
    return {"user_id": user_id, "name": name,
            "resources": {r: 0 for r in RESOURCES},
            "coins": 0, "seals": 0, "change": 0, "points": 0,
            "influence": [], "lantern_cards": {c: [] for c in COLOURS},
            "lantern_tokens": {c: 2 for c in COLOURS},
            "clan_seals": 8, "courtier": 0, "path": None,
            "merchandise": []}


def new_game(chat_id, user_id, name):
    return {"chat_id": chat_id, "created_by": user_id, "phase": "lobby",
            "players": [new_player(user_id, name)], "events": [],
            "queue": [], "round": None, "current": None,
            "starter": None, "turns_taken": [0, 0], "stage": None,
            "adjacent": [], "change_used": False, "draft": None,
            "decks": [], "lantern_deck": [], "lantern_market": [],
            "activation": [], "locations": [], "garden_tiles": [],
            "garden_seals": [], "yard": {}, "climbing": {},
            "merchandise": {}, "winners": [], "scores": []}


def _log(g, text):
    g.setdefault("events", []).append(text)
    g["events"] = g["events"][-40:]


def start_game(g, rng=None):
    rng = rng or random
    if g["phase"] != "lobby":
        return "already started"
    if len(g["players"]) != 2:
        return "White Castle Duel is exactly 2 players"
    for p in g["players"]:
        keep = {k: p[k] for k in ("user_id", "name") if k in p}
        npc = p.get("npc")
        p.clear()
        p.update(new_player(keep["user_id"], keep["name"]))
        if npc:
            p["npc"] = True
    cards = [(t, i) for t in CARD_TYPES for i in range(1, 13)]
    rng.shuffle(cards)
    g["decks"] = [[{"type": t, "id": i} for t, i in cards[k * 12:(k + 1) * 12]]
                  for k in range(3)]
    lantern = list(range(1, 16))
    rng.shuffle(lantern)
    g["lantern_market"] = lantern[:3]
    g["lantern_deck"] = lantern[3:]
    acts = list(range(1, 7))
    rng.shuffle(acts)
    g["activation"] = acts
    locs = ["white", "white", "red", "red", "black", "black"]
    rng.shuffle(locs)
    g["locations"] = [{"colour": c, "stack": []} for c in locs]
    garden = list(range(1, 9))
    rng.shuffle(garden)
    g["garden_tiles"] = garden[:3] + garden[3:6]  # 0-2 stone, 3-5 plant
    g["garden_seals"] = [[None, None] for _ in range(6)]
    g["yard"] = {"basic": {"tile": rng.randint(1, 4), "seals": []},
                 "elite": {"tile": rng.randint(1, 4), "seals": []}}
    climb = list(range(1, 7))
    rng.shuffle(climb)
    # left lower light / upper grey; right lower light / upper grey.
    g["climbing"] = {
        "left": [{"tile": climb[0], "side": "light"},
                 {"tile": climb[1], "side": "grey"}],
        "right": [{"tile": climb[2], "side": "light"},
                  {"tile": climb[3], "side": "grey"}]}
    merch = {}
    for kind in ("common", "luxury"):
        ids = [1, 2, 3]
        rng.shuffle(ids)
        merch[kind] = ids
    g["merchandise"] = merch
    g["starter"] = rng.randrange(2)
    offer = list(range(1, 7))
    rng.shuffle(offer)
    g["draft"] = {"offer": offer[:3], "picker": 1 - g["starter"]}
    g["phase"] = "draft"
    g["round"] = "outgoing"
    g["current"] = g["draft"]["picker"]
    g["turns_taken"] = [0, 0]
    g["queue"] = []
    _log(g, f"🏯 {g['players'][g['starter']]['name']} is starting player; "
            f"{g['players'][g['draft']['picker']]['name']} drafts a "
            "Starting Resource card first.")
    return None


def actor_index(g):
    if g["phase"] in ("lobby", "game_end"):
        return None
    return g.get("current")


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None and g["players"] else None


# ---------------------------------------------------------------- gains
def _gain_res(p, res, n):
    p["resources"][res] = min(7, p["resources"][res] + n)


def _storage_room(p):
    return max(0, 10 - p["coins"] - p["seals"])


def _gain_coin(p, n):
    p["coins"] += min(n, _storage_room(p))


def _gain_seal(p, n):
    p["seals"] += min(n, _storage_room(p))


def _apply_immediate(g, idx, e):
    p = g["players"][idx]
    k = e["e"]
    if k == "gain_res":
        _gain_res(p, e["res"], e["n"])
    elif k == "gain_coin":
        _gain_coin(p, e["n"])
    elif k == "gain_seal":
        _gain_seal(p, e["n"])
    elif k == "fan":
        p["points"] += e["n"]
    elif k == "change":
        p["change"] = min(2, p["change"] + e["n"])
    elif k == "pay_coin":
        p["coins"] -= e["n"]
    elif k == "pay_seal":
        p["seals"] -= e["n"]
    elif k == "activate":
        _activate_colour(g, idx, e["colour"])
    else:
        raise ValueError(k)


def _activate_colour(g, idx, colour):
    p = g["players"][idx]
    _gain_res(p, BASE_REWARD[colour], 1)
    for entry in p["lantern_cards"][colour]:
        r = entry["reward"]
        if r == "coin":
            _gain_coin(p, 1)
        elif r == "seal":
            _gain_seal(p, 1)
        elif r == "fan":
            p["points"] += 1
        else:
            _gain_res(p, r, 1)
    _log(g, f"{p['name']} activates {COL_EMOJI[colour]} lantern "
            f"(+1 {RES_EMOJI[BASE_REWARD[colour]]}"
            f"{' + cards' if p['lantern_cards'][colour] else ''}).")


def _effects_to_tasks(effects, on_skip=None):
    """Convert an effect list to queue tasks (immediates stay as
    tasks too; _pump applies them in order)."""
    tasks = []
    for e in effects or []:
        k = e["e"]
        if k in ("gain_res_any", "gain_cs", "pay_res_any"):
            for _ in range(e["n"]):
                tasks.append({"kind": k})
        elif k == "well":
            for _ in range(e["n"]):
                tasks.append({"kind": "well"})
        elif k == "lantern_card":
            tasks.append({"kind": "lantern_card",
                          "activate": bool(e.get("activate"))})
        elif k == "activate" and e.get("colour") == "any":
            tasks.append({"kind": "activate_any"})
        elif k == "improve":
            tasks.append({"kind": "improve", "n": e["n"]})
        elif k == "action":
            tasks.append({"kind": "action", "name": e["name"],
                          "discount": e.get("discount", 0),
                          "on_skip": on_skip})
        elif k == "buy":
            tasks.append({"kind": "buy", "free": bool(e.get("free")),
                          "deck": None})
        else:
            tasks.append({"kind": "immediate", "effect": copy.deepcopy(e)})
    return tasks


def _enqueue_front(g, tasks):
    g["queue"] = tasks + g["queue"]


def _action_options(g, idx, name, discount):
    """Perform-options for an activation action (no skip option)."""
    p = g["players"][idx]
    opts = []
    if name == "garden":
        if p["clan_seals"] > 0:
            for col in range(6):
                cost = (2 if col < 3 else 5) - discount
                if p["resources"]["food"] >= cost and \
                        None in g["garden_seals"][col]:
                    tile = g["garden_tiles"][col]
                    reward = GARDEN_TILES[tile][0 if col < 3 else 1]
                    opts.append((f"garden:{col}",
                                 f"🌉 Column {col + 1} (pay {cost} 🍚): "
                                 f"{effect_label(reward)}"))
    elif name == "training":
        if p["clan_seals"] > 0:
            for yard, cost, spaces in (("basic", 2, 5), ("elite", 5, 3)):
                c = cost - discount
                if p["resources"]["iron"] >= c and \
                        len(g["yard"][yard]["seals"]) < spaces:
                    opts.append((f"training:{yard}",
                                 f"🏋️ {yard.title()} yard (pay {c} ⚙️)"))
    elif name == "courtier":
        for steps, cost in ((1, 2), (2, 5)):
            c = cost - discount
            if p["resources"]["pearl"] < c or p["courtier"] + steps > 7:
                continue
            if p["path"] is None:
                for path in ("left", "right"):
                    opts.append((f"courtier:{path}:{steps}",
                                 f"🏯 {path} path, {steps} step"
                                 f"{'s' if steps > 1 else ''} (pay {c} 🦪)"))
            else:
                opts.append((f"courtier:{p['path']}:{steps}",
                             f"🏯 {steps} step{'s' if steps > 1 else ''} "
                             f"(pay {c} 🦪)"))
    elif name == "trade":
        total = sum(p["resources"].values())
        if total >= max(0, 1 - discount) and \
                any(_deck_affordable(g, idx, d) for d in range(3)):
            opts.append(("trade:buy",
                         f"⛵ Pay {max(0, 1 - discount)} resource, "
                         "buy Influence"))
        if total >= 2 - discount and g["merchandise"]["common"]:
            opts.append(("trade:common",
                         f"⛵ Pay {2 - discount} resources, "
                         "Common Merchandise"))
        if total >= 5 - discount and g["merchandise"]["luxury"]:
            opts.append(("trade:luxury",
                         f"⛵ Pay {5 - discount} resources, "
                         "Luxury Merchandise"))
    elif name == "lantern":
        for c in COLOURS:
            opts.append((f"lantern:{c}",
                         f"🏮 Activate {COL_EMOJI[c]} {c}"))
    elif name == "improve":
        if any(not c["improved"] for c in p["influence"]):
            opts.append(("improve:go", "🔄 Improve up to 2 cards"))
    return opts


def _deck_top(g, deck):
    return g["decks"][deck][0] if g["decks"][deck] else None


def _payment_options(g, idx, card):
    cost, currency, _, _ = CARD_TYPES[card["type"]][card["id"]]
    p = g["players"][idx]
    out = []
    for coins in range(cost + 1):
        seals = cost - coins
        if currency == "coins" and seals:
            continue
        if currency == "seals" and coins:
            continue
        if p["coins"] >= coins and p["seals"] >= seals:
            out.append(coins)
    return out


def _deck_affordable(g, idx, deck):
    top = _deck_top(g, deck)
    return bool(top and _payment_options(g, idx, top))


def _pump(g):
    """Apply/drop head tasks that need no choice; end the turn when
    the queue and adjacent actions are exhausted."""
    idx = g.get("current")
    guard = 0
    while guard < 500:
        guard += 1
        if g["phase"] != "play":
            return
        if not g["queue"]:
            if g["stage"] == "actions" and not g["adjacent"]:
                _end_turn(g)
                continue
            return
        task = g["queue"][0]
        kind = task["kind"]
        p = g["players"][idx]
        if kind == "immediate":
            g["queue"].pop(0)
            _apply_immediate(g, idx, task["effect"])
        elif kind == "gain_cs" and _storage_room(p) == 0:
            g["queue"].pop(0)  # storage full: excess lost
        elif kind == "lantern_card" and not g["lantern_market"]:
            g["queue"].pop(0)
        elif kind == "improve" and (
                task["n"] <= 0 or
                not any(not c["improved"] for c in p["influence"])):
            g["queue"].pop(0)
        elif kind == "buy" and task.get("deck") is not None and \
                not g["decks"][task["deck"]]:
            # Empty deck adjacency: Well benefit instead.
            g["queue"][0] = {"kind": "well"}
        elif kind == "action" and not _action_options(
                g, idx, task["name"], task.get("discount", 0)):
            g["queue"].pop(0)
            if task.get("on_skip") == "well":
                _enqueue_front(g, [{"kind": "well"}])
        elif kind == "trade_take":
            g["queue"].pop(0)
            stack = g["merchandise"][task["merch"]]
            if stack:
                mid = stack.pop(0)
                p["merchandise"].append({"kind": task["merch"], "id": mid})
                _log(g, f"{p['name']} takes {task['merch']} merchandise.")
        elif kind == "trade_buy":
            g["queue"][0] = {"kind": "buy", "free": False, "deck": None}
        else:
            return


def _begin_turn(g):
    g["stage"] = "change" if g["players"][g["current"]]["change"] > 0 \
        else "token"
    g["change_used"] = False
    g["adjacent"] = []
    g["queue"] = []


def _end_turn(g):
    g["turns_taken"][g["current"]] += 1
    if all(t >= 6 for t in g["turns_taken"]):
        if g["round"] == "outgoing":
            g["round"] = "return"
            g["starter"] = 1 - g["starter"]
            g["current"] = g["starter"]
            g["turns_taken"] = [0, 0]
            _log(g, "🔄 Maintenance: starting marker passes; "
                    f"{g['players'][g['current']]['name']} starts the "
                    "Return round (two turns in a row).")
            _begin_turn(g)
        else:
            _final_scoring(g)
        return
    g["current"] = 1 - g["current"]
    _begin_turn(g)


def _convert_options(g, idx):
    p = g["players"][idx]
    if p["seals"] < 2:
        return []
    # Do not break a pending payment that needs seals.
    need = 0
    for t in g["queue"]:
        if t["kind"] == "immediate" and t["effect"]["e"] == "pay_seal":
            need += t["effect"]["n"]
    if p["seals"] - 2 < need:
        return []
    return [{"id": f"convert:{r}", "label": f"🔱🔱→1 {RES_EMOJI[r]}",
             "enabled": True}
            for r in RESOURCES if p["resources"][r] < 7]


def _token_options(g, idx):
    p = g["players"][idx]
    opts = []
    if g["round"] == "outgoing":
        for li, loc in enumerate(g["locations"]):
            stack_colours = [t["colour"] for t in loc["stack"]]
            for c in COLOURS:
                if p["lantern_tokens"][c] <= 0 or len(loc["stack"]) >= 3:
                    continue
                if not loc["stack"] and c == loc["colour"]:
                    continue
                if loc["stack"] and c in stack_colours:
                    continue
                covered = stack_colours[-1] if stack_colours \
                    else loc["colour"]
                opts.append({"id": f"place:{li}:{c}",
                             "label": f"🏮 Place {COL_EMOJI[c]} on "
                                      f"Location {li + 1} "
                                      f"(gain {COL_EMOJI[covered]})",
                             "enabled": True})
        if not opts:  # emergency anti-soft-lock (see docstring)
            for li, loc in enumerate(g["locations"]):
                if len(loc["stack"]) >= 3:
                    continue
                for c in COLOURS:
                    if p["lantern_tokens"][c] > 0:
                        opts.append({"id": f"place:{li}:{c}",
                                     "label": f"🏮 Place {COL_EMOJI[c]} on "
                                              f"Location {li + 1} "
                                              "(emergency)",
                                     "enabled": True})
    else:
        for li, loc in enumerate(g["locations"]):
            if loc["stack"]:
                top = loc["stack"][-1]
                opts.append({"id": f"take:{li}",
                             "label": f"🏮 Take {COL_EMOJI[top['colour']]} "
                                      f"from Location {li + 1} "
                                      f"(gain {COL_EMOJI[top['colour']]})",
                             "enabled": True})
    return opts


def _side_label(g, side):
    kind, n = side
    if kind == "act":
        return ACT_LABEL[ACTIVATIONS[g["activation"][n]]]
    top = _deck_top(g, n)
    if not top:
        return f"⛲ Well (deck {n + 1} empty)"
    cost, currency, scroll, _ = CARD_TYPES[top["type"]][top["id"]]
    cur = {"coins": "🪙", "seals": "🔱", "either": "🪙/🔱"}[currency]
    return (f"{TYPE_LABEL[top['type']]} #{top['id']} "
            f"({cost} {cur}): {effect_label(scroll)}")


def pending_options(g):
    if g["phase"] == "draft":
        return [{"id": f"draft:{cid}",
                 "label": f"🎴 Starting card {cid}: "
                          f"{effect_label(STARTING[cid][2])} "
                          f"(🏮 {COL_EMOJI[STARTING[cid][0]]} "
                          f"{STARTING[cid][1]})",
                 "enabled": True} for cid in g["draft"]["offer"]]
    if g["phase"] != "play":
        return []
    _pump(g)
    if g["phase"] != "play":
        return []
    idx = g["current"]
    p = g["players"][idx]
    convert = _convert_options(g, idx)
    if g["queue"]:
        task = g["queue"][0]
        kind = task["kind"]
        opts = []
        if kind == "gain_res_any":
            opts = [{"id": f"res:{r}", "label": f"+1 {RES_EMOJI[r]} {r}",
                     "enabled": p["resources"][r] < 7} for r in RESOURCES]
            if not any(o["enabled"] for o in opts):
                opts = [{"id": "res:food", "label": "Resources full",
                         "enabled": True}]
        elif kind == "pay_res_any":
            opts = [{"id": f"payres:{r}",
                     "label": f"Pay 1 {RES_EMOJI[r]} {r}",
                     "enabled": True}
                    for r in RESOURCES if p["resources"][r] > 0]
        elif kind == "gain_cs":
            opts = [{"id": "cs:coin", "label": "+1 🪙 coin", "enabled": True},
                    {"id": "cs:seal", "label": "+1 🔱 Daimyo Seal",
                     "enabled": True}]
        elif kind == "well":
            opts = [{"id": f"well:res:{r}",
                     "label": f"⛲ +1 {RES_EMOJI[r]} {r}", "enabled": True}
                    for r in RESOURCES]
            opts += [{"id": "well:seal", "label": "⛲ +1 🔱 Daimyo Seal",
                      "enabled": True},
                     {"id": "well:coin", "label": "⛲ +1 🪙 coin",
                      "enabled": True}]
            if p["change"] < 2:
                opts.append({"id": "well:change",
                             "label": "⛲ +1 🔀 Change tile",
                             "enabled": True})
            opts.append({"id": "well:fan", "label": "⛲ +1 🪭 Clan Point",
                         "enabled": True})
        elif kind == "lantern_card":
            for i, cid in enumerate(g["lantern_market"]):
                colour, reward = LANTERN_CARDS[cid]
                opts.append({"id": f"lanterncard:{i}",
                             "label": f"🏮 {COL_EMOJI[colour]} {colour} "
                                      f"card: {reward}",
                             "enabled": True})
        elif kind == "activate_any":
            opts = [{"id": f"activate:{c}",
                     "label": f"🏮 Activate {COL_EMOJI[c]} {c}",
                     "enabled": True} for c in COLOURS]
        elif kind == "improve":
            for i, card in enumerate(p["influence"]):
                if not card["improved"]:
                    icons = CARD_TYPES[card["type"]][card["id"]][3]
                    opts.append({"id": f"improve:{i}",
                                 "label": f"🔄 Flip {TYPE_LABEL[card['type']]}"
                                          f" #{card['id']} → {icons}",
                                 "enabled": True})
            opts.append({"id": "improve:done", "label": "Done improving",
                         "enabled": True})
        elif kind == "buy":
            decks = [task["deck"]] if task.get("deck") is not None \
                else [0, 1, 2]
            for d in decks:
                top = _deck_top(g, d)
                if not top:
                    continue
                cost, currency, scroll, _ = \
                    CARD_TYPES[top["type"]][top["id"]]
                if task.get("free"):
                    opts.append({"id": f"buy:{d}:free",
                                 "label": f"🎴 Take {TYPE_LABEL[top['type']]}"
                                          f" #{top['id']} free: "
                                          f"{effect_label(scroll)}",
                                 "enabled": True})
                else:
                    for coins in _payment_options(g, idx, top):
                        seals = cost - coins
                        pay = "+".join(x for x in
                                       (f"{coins}🪙" if coins else "",
                                        f"{seals}🔱" if seals else "") if x)
                        opts.append({"id": f"buy:{d}:{coins}",
                                     "label": f"🎴 Buy {TYPE_LABEL[top['type']]}"
                                              f" #{top['id']} ({pay}): "
                                              f"{effect_label(scroll)}",
                                     "enabled": True})
            if task.get("on_skip") == "well":
                opts.append({"id": "skip:well",
                             "label": "⛲ Skip → Well benefit",
                             "enabled": True})
            else:
                opts.append({"id": "skip:none", "label": "Skip buying",
                             "enabled": True})
        elif kind == "scroll":
            card = task["card"]
            scroll = CARD_TYPES[card["type"]][card["id"]][2]
            if _scroll_feasible(g, idx, scroll):
                opts.append({"id": "scroll:do",
                             "label": f"📜 {effect_label(scroll)}",
                             "enabled": True})
            opts.append({"id": "scroll:skip", "label": "Skip scroll action",
                         "enabled": True})
        elif kind == "choice":
            for i, (label, _fx) in enumerate(task["options"]):
                opts.append({"id": f"choice:{i}", "label": label,
                             "enabled": True})
        elif kind == "action":
            for oid, label in _action_options(g, idx, task["name"],
                                              task.get("discount", 0)):
                opts.append({"id": oid, "label": label, "enabled": True})
            if task.get("on_skip") == "well":
                opts.append({"id": "skip:well",
                             "label": "⛲ Skip → Well benefit",
                             "enabled": True})
            else:
                opts.append({"id": "skip:none",
                             "label": f"Skip {ACT_LABEL[task['name']]}",
                             "enabled": True})
        return opts + convert
    if g["stage"] == "change":
        opts = [{"id": "change:skip", "label": "➡️ No Change tile swap",
                 "enabled": True}]
        for i in range(6):
            for j in range(i + 1, 6):
                opts.append({
                    "id": f"change:{i}:{j}",
                    "label": f"🔀 Swap {ACT_LABEL[ACTIVATIONS[g['activation'][i]]]}"
                             f" ↔ {ACT_LABEL[ACTIVATIONS[g['activation'][j]]]}",
                    "enabled": True})
        return opts + convert
    if g["stage"] == "token":
        return _token_options(g, idx) + convert
    if g["stage"] == "actions":
        opts = []
        for side_name, side in g["adjacent"]:
            opts.append({"id": f"adjacent:{side_name}",
                         "label": f"{'⬅️' if side_name == 'left' else '➡️'} "
                                  f"{_side_label(g, side)}",
                         "enabled": True})
        return opts + convert
    return convert


def _scroll_feasible(g, idx, scroll):
    p = g["players"][idx]
    for e in scroll:
        if e["e"] == "pay_res_any" and \
                sum(p["resources"].values()) < e["n"]:
            return False
        if e["e"] == "pay_coin" and p["coins"] < e["n"]:
            return False
        if e["e"] == "pay_seal" and p["seals"] < e["n"]:
            return False
    return True


def _do_buy(g, idx, deck, coins_paid):
    p = g["players"][idx]
    card = g["decks"][deck].pop(0)
    cost = CARD_TYPES[card["type"]][card["id"]][0]
    if coins_paid is not None:
        p["coins"] -= coins_paid
        p["seals"] -= cost - coins_paid
    p["influence"].append({"type": card["type"], "id": card["id"],
                           "improved": False})
    _log(g, f"{p['name']} buys {TYPE_LABEL[card['type']]} #{card['id']}.")
    _enqueue_front(g, [{"kind": "scroll",
                        "card": {"type": card["type"], "id": card["id"]}}])


def _do_action_choice(g, idx, task, choice):
    p = g["players"][idx]
    discount = task.get("discount", 0)
    if choice.startswith("garden:"):
        col = int(choice.split(":")[1])
        cost = (2 if col < 3 else 5) - discount
        p["resources"]["food"] -= cost
        p["clan_seals"] -= 1
        slot = g["garden_seals"][col].index(None)
        g["garden_seals"][col][slot] = idx
        tile = g["garden_tiles"][col]
        reward = GARDEN_TILES[tile][0 if col < 3 else 1]
        _log(g, f"{p['name']} places a Clan Seal in Garden column "
                f"{col + 1}: {effect_label(reward)}.")
        _enqueue_front(g, _effects_to_tasks(reward))
    elif choice.startswith("training:"):
        yard = choice.split(":")[1]
        cost = (2 if yard == "basic" else 5) - discount
        p["resources"]["iron"] -= cost
        p["clan_seals"] -= 1
        g["yard"][yard]["seals"].append(idx)
        tile = g["yard"][yard]["tile"]
        rewards = (YARD_BASIC if yard == "basic" else YARD_ELITE)[tile]
        _log(g, f"{p['name']} trains in the {yard} yard.")
        _enqueue_front(g, [{"kind": "choice", "options": [
            [effect_label(rewards[0]), copy.deepcopy(rewards[0])],
            [effect_label(rewards[1]), copy.deepcopy(rewards[1])]]}])
    elif choice.startswith("courtier:"):
        _, path, steps = choice.split(":")
        steps = int(steps)
        cost = (2 if steps == 1 else 5) - discount
        p["resources"]["pearl"] -= cost
        if p["path"] is None:
            p["path"] = path
            g["players"][1 - idx]["path"] = \
                "right" if path == "left" else "left"
            _log(g, f"{p['name']} chooses the {path} Social Climbing path.")
        p["courtier"] += steps
        _log(g, f"{p['name']}'s Courtier climbs to step {p['courtier']}.")
        reward = _climbing_reward(g, idx, p["courtier"])
        if reward:
            _enqueue_front(g, _effects_to_tasks(reward))
    elif choice.startswith("trade:"):
        what = choice.split(":")[1]
        if what == "buy":
            cost = max(0, 1 - discount)
            tasks = [{"kind": "pay_res_any"} for _ in range(cost)]
            tasks.append({"kind": "trade_buy"})
        elif what == "common":
            tasks = [{"kind": "pay_res_any"}
                     for _ in range(2 - discount)]
            tasks.append({"kind": "trade_take", "merch": "common"})
        else:
            tasks = [{"kind": "pay_res_any"}
                     for _ in range(5 - discount)]
            tasks.append({"kind": "trade_take", "merch": "luxury"})
        _enqueue_front(g, tasks)
    elif choice.startswith("lantern:"):
        _activate_colour(g, idx, choice.split(":")[1])
    elif choice == "improve:go":
        _enqueue_front(g, [{"kind": "improve", "n": 2}])


def _climbing_reward(g, idx, step):
    if step >= 7 or step <= 0:
        return None  # step 7 printed top: no known reward (assumption)
    p = g["players"][idx]
    tile_entry = g["climbing"][p["path"]][0 if step <= 3 else 1]
    boxes = CLIMBING[tile_entry["tile"]][
        0 if tile_entry["side"] == "light" else 1]
    within = (step - 1) % 3  # 0 = first step on this tile
    return boxes[2 - within]  # bottom box first (assumption)


def apply_action(g, idx, choice, rng=None):
    """Apply one pending option id for player idx.  Error str or None."""
    if actor_index(g) != idx:
        return "not your turn"
    opts = {o["id"]: o for o in pending_options(g) if o["enabled"]}
    if choice not in opts:
        return "illegal action"
    p = g["players"][idx]
    if choice.startswith("convert:"):
        res = choice.split(":")[1]
        p["seals"] -= 2
        _gain_res(p, res, 1)
        _log(g, f"{p['name']} discards 2 🔱 for 1 {RES_EMOJI[res]}.")
        _pump(g)
        return None
    if g["phase"] == "draft":
        cid = int(choice.split(":")[1])
        g["draft"]["offer"].remove(cid)
        colour, reward, gains = STARTING[cid]
        for e in gains:
            _apply_immediate(g, idx, e)
        p["lantern_cards"][colour].append(
            {"kind": "starting", "id": cid, "reward": reward})
        _log(g, f"{p['name']} drafts Starting card {cid} "
                f"({effect_label(gains)}).")
        if g["draft"]["picker"] == g["starter"]:
            g["draft"] = None
            g["phase"] = "play"
            g["current"] = g["starter"]
            _begin_turn(g)
        else:
            g["draft"]["picker"] = g["starter"]
            g["current"] = g["starter"]
        return None
    if g["queue"]:
        task = g["queue"].pop(0)
        kind = task["kind"]
        if kind == "gain_res_any":
            _gain_res(p, choice.split(":")[1], 1)
        elif kind == "pay_res_any":
            p["resources"][choice.split(":")[1]] -= 1
        elif kind == "gain_cs":
            if choice == "cs:coin":
                _gain_coin(p, 1)
            else:
                _gain_seal(p, 1)
        elif kind == "well":
            what = choice.split(":", 1)[1]
            if what.startswith("res:"):
                _gain_res(p, what.split(":")[1], 1)
            elif what == "seal":
                _gain_seal(p, 1)
            elif what == "coin":
                _gain_coin(p, 1)
            elif what == "change":
                p["change"] = min(2, p["change"] + 1)
            elif what == "fan":
                p["points"] += 1
            _log(g, f"{p['name']} takes a Well benefit ({opts[choice]['label']}).")
        elif kind == "lantern_card":
            cid = g["lantern_market"].pop(int(choice.split(":")[1]))
            if g["lantern_deck"]:
                g["lantern_market"].append(g["lantern_deck"].pop(0))
            colour, reward = LANTERN_CARDS[cid]
            p["lantern_cards"][colour].append(
                {"kind": "lantern", "id": cid, "reward": reward})
            _log(g, f"{p['name']} gains a {COL_EMOJI[colour]} Lantern card "
                    f"({reward}).")
            if task.get("activate"):
                _activate_colour(g, idx, colour)
        elif kind == "activate_any":
            _activate_colour(g, idx, choice.split(":")[1])
        elif kind == "improve":
            if choice != "improve:done":
                card = p["influence"][int(choice.split(":")[1])]
                card["improved"] = True
                _log(g, f"{p['name']} improves {TYPE_LABEL[card['type']]} "
                        f"#{card['id']}.")
                if task["n"] > 1:
                    _enqueue_front(g, [{"kind": "improve",
                                        "n": task["n"] - 1}])
        elif kind == "buy":
            if choice == "skip:well":
                _enqueue_front(g, [{"kind": "well"}])
            elif choice != "skip:none":
                _, deck, pay = choice.split(":")
                _do_buy(g, idx, int(deck),
                        None if pay == "free" else int(pay))
        elif kind == "scroll":
            if choice == "scroll:do":
                card = task["card"]
                scroll = CARD_TYPES[card["type"]][card["id"]][2]
                _enqueue_front(g, _effects_to_tasks(scroll))
        elif kind == "choice":
            _label, effects = task["options"][int(choice.split(":")[1])]
            _enqueue_front(g, _effects_to_tasks(effects))
        elif kind == "action":
            if choice == "skip:well":
                _enqueue_front(g, [{"kind": "well"}])
            elif choice != "skip:none":
                _do_action_choice(g, idx, task, choice)
        _pump(g)
        return None
    if g["stage"] == "change":
        if choice != "change:skip":
            _, i, j = choice.split(":")
            i, j = int(i), int(j)
            p["change"] -= 1
            g["activation"][i], g["activation"][j] = \
                g["activation"][j], g["activation"][i]
            _log(g, f"{p['name']} swaps two Activation tiles (🔀).")
        g["change_used"] = True
        g["stage"] = "token"
        return None
    if g["stage"] == "token":
        if choice.startswith("place:"):
            _, li, colour = choice.split(":")
            li = int(li)
            loc = g["locations"][li]
            covered = loc["stack"][-1]["colour"] if loc["stack"] \
                else loc["colour"]
            p["lantern_tokens"][colour] -= 1
            loc["stack"].append({"player": idx, "colour": colour})
            _log(g, f"{p['name']} places {COL_EMOJI[colour]} on "
                    f"Location {li + 1}, covering {COL_EMOJI[covered]}.")
        else:
            li = int(choice.split(":")[1])
            loc = g["locations"][li]
            top = loc["stack"].pop()
            covered = top["colour"]
            p["lantern_tokens"][covered] += 1
            _log(g, f"{p['name']} takes {COL_EMOJI[covered]} from "
                    f"Location {li + 1}.")
        g["adjacent"] = [["left", list(ADJACENCY[li][0])],
                         ["right", list(ADJACENCY[li][1])]]
        g["stage"] = "actions"
        _activate_colour(g, idx, covered)
        _pump(g)
        return None
    if g["stage"] == "actions":
        side_name = choice.split(":")[1]
        entry = next(a for a in g["adjacent"] if a[0] == side_name)
        g["adjacent"].remove(entry)
        kind, n = entry[1]
        if kind == "act":
            name = ACTIVATIONS[g["activation"][n]]
            _enqueue_front(g, [{"kind": "action", "name": name,
                                "discount": 0, "on_skip": "well"}])
        else:
            _enqueue_front(g, [{"kind": "buy", "free": False, "deck": n,
                                "on_skip": "well"}])
        _pump(g)
        return None
    return "illegal action"


# ---------------------------------------------------------------- scoring
def _icons(g, idx):
    p = g["players"][idx]
    icons = {"flags": 0, "katana": 0, "kabuto": 0,
             "blue_cranes": 0, "white_cranes": 0}
    for card in p["influence"]:
        if card["improved"]:
            for k, v in CARD_TYPES[card["type"]][card["id"]][3].items():
                icons[k] += v
    for col in range(6):
        for seat in g["garden_seals"][col]:
            if seat == idx:
                for k, v in GARDEN_BOTTOM[col].items():
                    icons[k] += v
    for merch in p["merchandise"]:
        for k, v in MERCHANDISE[merch["kind"]][merch["id"]].items():
            icons[k] += v
    return icons


def courtier_level(step):
    if step <= 0:
        return 0
    if step <= 3:
        return 1
    if step <= 6:
        return 2
    return 3


def seals_placed(g, idx):
    return (sum(1 for col in g["garden_seals"] for s in col if s == idx)
            + g["yard"]["basic"]["seals"].count(idx)
            + g["yard"]["elite"]["seals"].count(idx))


def score_breakdown(g, idx):
    p = g["players"][idx]
    icons = _icons(g, idx)
    level = courtier_level(p["courtier"])
    basic = g["yard"]["basic"]["seals"].count(idx)
    elite = g["yard"]["elite"]["seals"].count(idx)
    leftover = (p["coins"] + p["seals"]) // 5
    for r in RESOURCES:
        n = p["resources"][r]
        leftover += 2 if n >= 7 else 1 if n >= 3 else 0
    parts = {
        "in_game": p["points"],
        "flags": icons["flags"] * level,
        "katana": icons["katana"] * basic,
        "kabuto": icons["kabuto"] * (basic + 2 * elite),
        "cranes": icons["blue_cranes"] * icons["white_cranes"],
        "leftover": leftover,
    }
    parts["total"] = sum(parts.values())
    parts["icons"] = icons
    parts["level"] = level
    parts["seals_placed"] = seals_placed(g, idx)
    parts["courtier"] = p["courtier"]
    return parts


def _final_scoring(g):
    g["phase"] = "game_end"
    g["stage"] = None
    g["scores"] = [score_breakdown(g, i) for i in range(2)]
    best = max(range(2), key=lambda i: (
        g["scores"][i]["total"], g["scores"][i]["seals_placed"],
        g["scores"][i]["courtier"]))
    tied = [i for i in range(2)
            if (g["scores"][i]["total"], g["scores"][i]["seals_placed"],
                g["scores"][i]["courtier"]) ==
            (g["scores"][best]["total"], g["scores"][best]["seals_placed"],
             g["scores"][best]["courtier"])]
    g["winners"] = [g["players"][i]["name"] for i in tied]
    _log(g, "🏆 Final: " + ", ".join(
        f"{g['players'][i]['name']} {g['scores'][i]['total']}"
        for i in range(2)) + f" — {', '.join(g['winners'])} win(s)!")


# ---------------------------------------------------------------- views
def _public_player(g, idx):
    p = g["players"][idx]
    return {"user_id": p["user_id"], "name": p["name"],
            "npc": bool(p.get("npc")), "resources": dict(p["resources"]),
            "coins": p["coins"], "seals": p["seals"],
            "change": p["change"], "points": p["points"],
            "influence": copy.deepcopy(p["influence"]),
            "lantern_cards": copy.deepcopy(p["lantern_cards"]),
            "lantern_tokens": dict(p["lantern_tokens"]),
            "clan_seals": p["clan_seals"], "courtier": p["courtier"],
            "path": p["path"],
            "merchandise": copy.deepcopy(p["merchandise"]),
            "score": score_breakdown(g, idx) if g["phase"] != "lobby"
            else None}


def state_for_player(g, viewer_index):
    """Everything is public except deck order / face-down stacks:
    only deck tops + counts and merchandise tops are exposed."""
    board = {
        "phase": g["phase"], "round": g.get("round"),
        "current": g.get("current"), "starter": g.get("starter"),
        "turns_taken": list(g.get("turns_taken") or [0, 0]),
        "stage": g.get("stage"),
        "players": [_public_player(g, i)
                    for i in range(len(g["players"]))],
        "decks": [{"top": _deck_top(g, d) if g["decks"] else None,
                   "count": len(g["decks"][d]) if g["decks"] else 0}
                  for d in range(3)],
        "lantern_market": list(g.get("lantern_market") or []),
        "lantern_deck_count": len(g.get("lantern_deck") or []),
        "activation": list(g.get("activation") or []),
        "locations": copy.deepcopy(g.get("locations") or []),
        "garden_tiles": list(g.get("garden_tiles") or []),
        "garden_seals": copy.deepcopy(g.get("garden_seals") or []),
        "yard": copy.deepcopy(g.get("yard") or {}),
        "climbing": copy.deepcopy(g.get("climbing") or {}),
        "merchandise": {k: {"top": v[0] if v else None, "count": len(v)}
                        for k, v in (g.get("merchandise") or {}).items()},
        "draft": copy.deepcopy(g.get("draft")),
        "adjacent": copy.deepcopy(g.get("adjacent") or []),
        "pending_options": pending_options(g)
        if viewer_index == actor_index(g) else [],
        "hint": _hint(g),
        "events": list(g.get("events") or []),
        "winners": list(g.get("winners") or []),
        "scores": copy.deepcopy(g.get("scores") or []),
    }
    return board


def _hint(g):
    if g["phase"] == "draft":
        return "Draft a Starting Resource card (non-starter first)."
    if g["phase"] != "play":
        return ""
    if g["queue"]:
        return {"well": "Choose a Well benefit.",
                "buy": "Buy the Influence card or skip.",
                "scroll": "Perform the scroll action?",
                "lantern_card": "Take a Lantern card.",
                "improve": "Flip Influence cards to their icon side.",
                "action": "Perform the action or skip.",
                }.get(g["queue"][0]["kind"], "Make a choice.")
    return {"change": "Optional: swap two Activation tiles (🔀), or proceed.",
            "token": ("Place a Lantern token on a Location."
                      if g["round"] == "outgoing"
                      else "Take the top Lantern token from a Location."),
            "actions": "Perform the two adjacent actions, either order.",
            }.get(g["stage"], "")


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🏯 <b>White Castle Duel lobby</b> ({len(g['players'])}/2)\n"
                f"Players: {names}\n"
                "/whitecastleduel_join · /whitecastleduel_join_npc · "
                "/whitecastleduel_start · /whitecastleduel_rules")
    lines = [f"🏯 <b>White Castle Duel</b> · "
             f"{'Outgoing' if g['round'] == 'outgoing' else 'Return'} round"
             f" · turns {g['turns_taken'][0]}–{g['turns_taken'][1]}"]
    for i, p in enumerate(g["players"]):
        r = p["resources"]
        lines.append(
            f"{'▶️' if actor_index(g) == i else '·'} <b>{p['name']}</b> "
            f"🪭{p['points']} 🍚{r['food']} ⚙️{r['iron']} 🦪{r['pearl']} "
            f"🪙{p['coins']} 🔱{p['seals']} 🔀{p['change']} "
            f"🎴{len(p['influence'])} 🏯step {p['courtier']}")
    if g["phase"] == "game_end":
        lines.append(f"🏆 {', '.join(g['winners'])} win(s)! " +
                     " · ".join(f"{g['players'][i]['name']} "
                                 f"{g['scores'][i]['total']}"
                                 for i in range(2)))
    elif actor_index(g) is not None:
        lines.append(f"{_hint(g)} "
                     f"({g['players'][actor_index(g)]['name']} to act)")
    return "\n".join(lines)


# ---------------------------------------------------------------- NPC
def _evaluate(g, idx):
    if g["phase"] == "game_end":
        mine = g["scores"][idx]["total"]
        theirs = g["scores"][1 - idx]["total"]
        return (mine - theirs) * 10
    mine = score_breakdown(g, idx)
    theirs = score_breakdown(g, 1 - idx)
    p, q = g["players"][idx], g["players"][1 - idx]

    def value(pl, br):
        return (br["total"] * 2.0
                + sum(pl["resources"].values()) * 0.55
                + (pl["coins"] + pl["seals"]) * 0.45
                + pl["change"] * 0.8
                + len(pl["influence"]) * 1.1
                + sum(len(v) for v in pl["lantern_cards"].values()) * 0.9
                + pl["courtier"] * 1.2
                + br["seals_placed"] * 1.4
                + br["icons"]["flags"] * 0.7
                + br["icons"]["katana"] * 0.7
                + br["icons"]["kabuto"] * 0.9
                + br["icons"]["blue_cranes"] * 0.8
                + br["icons"]["white_cranes"] * 0.8)
    return value(p, mine) - value(q, theirs)


def _npc_choose(g, rng):
    idx = actor_index(g)
    opts = [o for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    best, best_val = None, None
    for opt in opts:
        sim = copy.deepcopy(g)
        if apply_action(sim, idx, opt["id"]):
            continue
        val = _evaluate(sim, idx) + rng.random() * 0.05
        # Discourage endless seal->resource conversions.
        if opt["id"].startswith("convert:"):
            val -= 0.6
        if best_val is None or val > best_val:
            best, best_val = opt["id"], val
    return best


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play consecutive NPC decisions.  on_step called once before
    the first NPC decision, then after each (replay contract)."""
    rng = rng or random
    steps = 0
    started = False
    while steps < 600:
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        choice = _npc_choose(g, rng)
        if choice is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)
        if apply_action(g, idx, choice, rng=rng):
            break
        steps += 1
        if on_step is not None:
            on_step(g)
    return steps


RULES = """🏯 <b>White Castle Duel</b> (2 players, 2 rounds × 6 turns)

<b>Setup:</b> the non-starting player drafts a Starting Resource card first, then the starter; the card flips into its Lantern Area.

<b>Your turn:</b>
1. Optionally discard a 🔀 Change tile to swap two Activation tiles.
2. Move a Lantern token — <b>Outgoing:</b> place one of yours on a Location (colour must differ from the printed lantern if empty, and from every token already stacked); <b>Return:</b> take the top token of any stack.
3. Gain the Lantern reward of the colour you just <b>covered</b> (Outgoing: printed colour or covered token; Return: token taken): base reward (🔴🍚 ⚫⚙️ ⚪🦪) plus every Lantern card of that colour.
4. Perform the <b>two adjacent actions</b> (left and right of the Location), either order. Each action you skip or cannot do becomes a ⛲ <b>Well benefit</b> (1 resource / 🔱 / 🪙 / 🔀 / 🪭).

<b>Actions:</b> 🌉 Garden (2🍚 stone / 5🍚 plant → Clan Seal + tile reward) · 🏋️ Training (2⚙️ Basic / 5⚙️ Elite → seal + choose reward) · 🏯 Courtier (2🦪 = 1 step, 5🦪 = 2 steps up your Social Climbing path; first mover picks left/right) · ⛵ Trade (1 resource → buy Influence; 2 → Common Merchandise; 5 → Luxury) · 🏮 Lantern (activate a colour) · 🔄 Improve (flip up to 2 Influence cards to their icon side). Buying from a deck: 🚩 Flag cards cost 🪙, 🦢 Origami cost 🔱, ⚔️ Weapon either; the scroll action is optional (skipping it gives no Well). Empty deck = Well benefit.

<b>Anytime:</b> discard 2 🔱 → 1 resource. Resources cap at 7; 🪙+🔱 storage caps at 10; 🔀 max 2.

<b>Scoring:</b> 🪭 in game + 🚩 flags × Courtier level (steps 1–3 ×1, 4–6 ×2, 7 ×3) + katana × Basic seals + kabuto × (Basic + 2×Elite seals) + blue cranes × white cranes + leftovers (🪙+🔱 per 5; each resource 3–6 = 1, 7 = 2). Ties: more Clan Seals placed, then higher Courtier."""
