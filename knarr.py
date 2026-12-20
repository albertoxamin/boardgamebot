"""Knarr engine (pure, serialisable state) — FB-0277.

Rules/assets transcribed from the rulebook Annalisa attached
(assets/knarr/rulebook.pdf), the BGA table she linked
(https://boardgamearena.com/tableview?table=963575075, release
261117-1715: sources/knarr/bga/) and the BGA help page card
distribution table (en.doc.boardgamearena.com/Gamehelpknarr).

Viking cards: 5 colours (1 red, 2 yellow, 3 green, 4 blue, 5 purple),
each card carries one asset at the top (gain 1 VP, 2 bracelet,
3 recruit, 4 reputation).  Deck composition by player count is the
BGA distribution table below (30/40/50 cards).

Destinations: type 1 = Trading Lands (A, ids 1-20), type 2 = Lands of
Influence (B, ids 21-35), read off the BGA destinations sheet:
cost (left edge; 'diff' = that many different colours, 'same' = that
many of one colour, otherwise the listed colours), immediate assets
(top right), trade columns (bottom, 3 columns, None = empty).
Assets: vp / bracelet / recruit / reputation / draw (blind Viking
straight into the crew, no assets).

Ship (normal side): trade columns [None, recruit, None].
Reputation track: 14 spaces (0-13); at the start of your turn you
score the highest labelled value reached (2->1, 5->2, 10->3, 13->5),
measured off the BGA board art.
"""
import random
from itertools import permutations

MIN_PLAYERS = 2
MAX_PLAYERS = 4
TARGET_SCORE = 40
COLORS = {1: "red", 2: "yellow", 3: "green", 4: "blue", 5: "purple"}
COLOR_EMOJI = {1: "🟥", 2: "🟨", 3: "🟩", 4: "🟦", 5: "🟪"}
GAINS = {1: "vp", 2: "bracelet", 3: "recruit", 4: "reputation", 5: "draw"}
GAIN_LABEL = {"vp": "1 VP", "bracelet": "silver bracelet",
              "recruit": "recruit", "reputation": "reputation",
              "draw": "blind Viking"}
# BGA distribution: players -> colour -> [vp, bracelet, recruit, reputation]
DISTRIBUTION = {
    2: {1: [3, 2, 1, 0], 2: [3, 1, 0, 2], 3: [2, 1, 2, 1],
        4: [2, 1, 1, 2], 5: [1, 2, 2, 1]},
    3: {1: [3, 3, 1, 1], 2: [4, 1, 1, 2], 3: [3, 1, 3, 1],
        4: [3, 2, 1, 2], 5: [2, 2, 2, 2]},
    4: {1: [4, 3, 2, 1], 2: [5, 2, 1, 2], 3: [4, 2, 3, 1],
        4: [4, 2, 1, 3], 5: [4, 2, 2, 2]},
}
SHIP_TRADE = [None, "recruit", None]          # normal side
SHIP_TRADE_ADVANCED = ["vp", None, "bracelet"]
REP_THRESHOLDS = [(13, 5), (10, 3), (5, 2), (2, 1)]


def _dest(id_, type_, cost, gain, trade):
    return {"id": id_, "type": type_, "cost": cost, "gain": gain,
            "trade": trade}


# cost: list of colours, or ["diff"]*3 / ["same"]*4
DESTINATIONS = {d["id"]: d for d in [
    _dest(1, 1, ["diff"] * 3, ["recruit", "reputation", "draw"],
          [None, "vp", None]),
    _dest(2, 1, ["diff"] * 3, ["bracelet", "reputation", "draw"],
          [None, "vp", None]),
    _dest(3, 1, ["diff"] * 3, ["bracelet", "recruit", "draw"],
          [None, "vp", None]),
    _dest(4, 1, ["diff"] * 3, ["bracelet"], ["vp", "reputation", "recruit"]),
    _dest(5, 1, ["diff"] * 3, ["bracelet"], ["vp", "reputation", "recruit"]),
    _dest(6, 1, [5, 5], ["bracelet", "draw"], [None, "vp", "draw"]),
    _dest(7, 1, [5, 5], ["draw"], ["draw", None, "vp"]),
    _dest(8, 1, [5, 5], ["draw"], ["vp", "draw", None]),
    _dest(9, 1, [4, 4], ["reputation", "reputation"],
          [None, "vp", "reputation"]),
    _dest(10, 1, [4, 4], ["recruit", "reputation"], ["reputation", None, "vp"]),
    _dest(11, 1, [4, 4], ["bracelet", "reputation"],
          [None, "reputation", "vp"]),
    _dest(12, 1, [3, 3], ["bracelet", "recruit"], ["vp", None, "recruit"]),
    _dest(13, 1, [3, 3], ["recruit"], ["recruit", "vp", None]),
    _dest(14, 1, [3, 3], ["recruit", "recruit"], [None, "recruit", None]),
    _dest(15, 1, [2, 2], [], ["vp", "vp", "vp"]),
    _dest(16, 1, [2, 2], ["reputation"], ["vp", "vp", None]),
    _dest(17, 1, [2, 2], ["recruit"], ["vp", "vp", None]),
    _dest(18, 1, [1, 1], ["bracelet", "draw"], ["vp", None, "vp"]),
    _dest(19, 1, [1, 1], ["bracelet", "reputation"], ["vp", None, "vp"]),
    _dest(20, 1, [1, 1], ["bracelet"], ["vp", "vp", None]),
    _dest(21, 2, ["same"] * 4, ["vp"] * 5 + ["recruit"], [None, None, "vp"]),
    _dest(22, 2, ["same"] * 4, ["vp"] * 5 + ["reputation"],
          [None, None, "vp"]),
    _dest(23, 2, ["same"] * 4, ["vp"] * 5 + ["bracelet"], [None, None, "vp"]),
    _dest(24, 2, [1, 2, 3, 4, 5],
          ["vp"] * 4 + ["bracelet", "recruit", "reputation"],
          [None, None, "vp"]),
    _dest(25, 2, [1, 2, 3, 4, 5],
          ["vp"] * 4 + ["bracelet", "bracelet", "reputation"],
          [None, None, "vp"]),
    _dest(26, 2, [5, 5, 2, 2], ["vp"] * 6, [None, "vp", None]),
    _dest(27, 2, [5, 5, 5, 1, 1], ["vp"] * 8 + ["draw"], [None, None, "vp"]),
    _dest(28, 2, [4, 4, 1, 1], ["vp"] * 6, [None, "vp", None]),
    _dest(29, 2, [4, 4, 4, 5, 5], ["vp"] * 7 + ["reputation", "reputation"],
          [None, None, "vp"]),
    _dest(30, 2, [3, 3, 5, 5], ["vp"] * 6 + ["draw"], [None, "vp", None]),
    _dest(31, 2, [3, 3, 4, 4], ["vp"] * 8 + ["recruit"], [None, None, "vp"]),
    _dest(32, 2, [2, 2, 4, 4], ["vp"] * 6, [None, "vp", None]),
    _dest(33, 2, [2, 2, 2, 3, 3], ["vp"] * 9, [None, None, "vp"]),
    _dest(34, 2, [1, 1, 3, 3], ["vp"] * 6, [None, "vp", None]),
    _dest(35, 2, [1, 1, 1, 2, 2], ["vp"] * 7 + ["bracelet"],
          [None, None, "vp"]),
]}


def reputation_vp(rep):
    for threshold, vp in REP_THRESHOLDS:
        if rep >= threshold:
            return vp
    return 0


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "crew": {str(c): [] for c in COLORS}, "destinations": [],
            "recruits": 1, "bracelets": 1, "score": 0, "reputation": 0,
            "boat": 0}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id, "phase": "lobby",
            "players": [new_player(creator_id, creator_name)],
            "current": 0, "first_player": 0, "step": "main", "traded": False,
            "acted": False, "final_round": False, "deck": [], "discard": [],
            "board": [], "dest_decks": {"1": [], "2": []},
            "dest_faceup": {"1": [], "2": []}, "pay": None,
            "recruit_color": None, "events": [], "winners": []}


def _build_deck(n_players, rng):
    deck = []
    for color, counts in DISTRIBUTION[n_players].items():
        for gain, count in enumerate(counts, start=1):
            deck += [{"color": color, "gain": gain}] * count
    rng.shuffle(deck)
    return [dict(c) for c in deck]


def start_game(g, rng=None):
    if g["phase"] != "lobby":
        return "Already started."
    n = len(g["players"])
    if n < MIN_PLAYERS:
        return f"Knarr is {MIN_PLAYERS}-{MAX_PLAYERS} players."
    rng = rng or random
    for i, p in enumerate(g["players"]):
        fresh = new_player(p["user_id"], p["name"])
        fresh["boat"] = i % 4
        if p.get("npc"):
            fresh["npc"] = True
        g["players"][i] = fresh
    g["deck"] = _build_deck(n, rng)
    g["discard"] = []
    g["board"] = [g["deck"].pop() for _ in range(5)]
    for p in g["players"]:
        # 2 starting Vikings of different colours, from the deck
        taken, rest = [], []
        for card in g["deck"]:
            if len(taken) < 2 and all(c["color"] != card["color"]
                                      for c in taken):
                taken.append(card)
            else:
                rest.append(card)
        g["deck"] = rest
        for card in taken:
            p["crew"][str(card["color"])].append(card)
    for p in g["players"]:
        p["hand"] = [g["deck"].pop() for _ in range(3)]
    for type_ in (1, 2):
        ids = [d for d in DESTINATIONS.values() if d["type"] == type_]
        deck = [d["id"] for d in ids]
        rng.shuffle(deck)
        g["dest_faceup"][str(type_)] = deck[:3]
        g["dest_decks"][str(type_)] = deck[3:]
    g["first_player"] = rng.randrange(n)
    g["current"] = g["first_player"]
    g["phase"] = "play"
    g["final_round"] = False
    g["winners"] = []
    g["events"] = []
    _begin_turn(g, g["events"])
    return None


def current_player(g):
    if g["phase"] != "play" or not g["players"]:
        return None
    return g["players"][g["current"]]


def _crew_cards(p):
    return [c for col in p["crew"].values() for c in col]


def _take_deck_card(g, events, rng=None):
    """Take the top Viking off the deck, or None if none exists.

    Empty deck: shuffle the discard into a new deck.  Deck and
    discard both empty: the player with the most Vikings discards
    one, which becomes the taken card (BGA ruling).  Shared by the
    blind draw and the board refill - the refill used to write None
    into the slot instead, which could soft-lock recruit_pick
    (free space empty, no recruit tokens, no enabled option)."""
    if not g["deck"] and g["discard"]:
        (rng or random).shuffle(g["discard"])
        g["deck"], g["discard"] = g["discard"], []
        events.append("♻️ Viking discard shuffled into a new deck.")
    if g["deck"]:
        return g["deck"].pop()
    richest = max(g["players"], key=lambda q: len(_crew_cards(q)))
    cols = [c for c in richest["crew"].values() if c]
    if not cols:
        return None
    card = max(cols, key=len).pop()
    events.append(f"🃏 {richest['name']} gives up a Viking "
                  f"(deck and discard empty).")
    return card


def _draw_card(g, p, events):
    """Blind Viking into the crew (no assets)."""
    card = _take_deck_card(g, events)
    if card is None:
        return
    p["crew"][str(card["color"])].append(card)
    events.append(f"🃏 {p['name']} draws a blind "
                  f"{COLORS[card['color']]} Viking into the crew.")


def _gain(g, p, asset, events):
    if asset == "vp":
        p["score"] += 1
    elif asset == "bracelet":
        p["bracelets"] = min(3, p["bracelets"] + 1)
    elif asset == "recruit":
        p["recruits"] = min(3, p["recruits"] + 1)
    elif asset == "reputation":
        p["reputation"] = min(13, p["reputation"] + 1)
    elif asset == "draw":
        _draw_card(g, p, events)


def _assets_label(assets):
    parts = []
    for asset in ("vp", "bracelet", "recruit", "reputation", "draw"):
        n = assets.count(asset)
        if n:
            parts.append(f"{n} VP" if asset == "vp" and n > 1
                         else GAIN_LABEL[asset] + (f" ×{n}" if n > 1 else ""))
    return ", ".join(parts)


def _gain_many(g, p, assets, events, what):
    if not assets:
        return
    for asset in assets:
        _gain(g, p, asset, events)
    label = _assets_label(assets)
    events.append(f"✨ {p['name']} gains {label} ({what}).")


def _begin_turn(g, events):
    g["step"] = "main"
    g["traded"] = False
    g["acted"] = False
    g["pay"] = None
    g["recruit_color"] = None
    p = current_player(g)
    vp = reputation_vp(p["reputation"])
    if vp:
        p["score"] += vp
        events.append(f"🎵 {p['name']}'s reputation scores {vp} VP "
                      f"(now {p['score']}).")
    _check_final(g, events)


def _check_final(g, events):
    if not g["final_round"] and any(p["score"] >= TARGET_SCORE
                                    for p in g["players"]):
        g["final_round"] = True
        events.append(f"🏁 {TARGET_SCORE} VP reached — finish the round "
                      f"(equal turns), then the game ends.")


def _end_turn(g, events):
    _check_final(g, events)
    del events[:-60]
    nxt = (g["current"] + 1) % len(g["players"])
    if g["final_round"] and nxt == g["first_player"]:
        g["phase"] = "game_end"
        g["step"] = "main"
        best = max((p["score"], p["recruits"] + p["bracelets"])
                   for p in g["players"])
        g["winners"] = [p["name"] for p in g["players"]
                        if (p["score"], p["recruits"] + p["bracelets"]) == best]
        events.append("🏆 " + ", ".join(g["winners"]) +
                      f" wins Knarr with {best[0]} VP!")
        return
    g["current"] = nxt
    _begin_turn(g, events)


def _after_action(g, events):
    """After Recruit/Explore: optional trade, else end the turn."""
    _check_final(g, events)
    if not g["traded"] and current_player(g)["bracelets"] > 0:
        g["step"] = "trade_or_end"
    else:
        _end_turn(g, events)


def _payment_ok(cost, colors, recruits_used):
    """Can `colors` (crew cards paid) + wild recruit tokens pay cost?"""
    if len(colors) + recruits_used != len(cost):
        return False
    if cost and cost[0] == "diff":
        return len(set(colors)) == len(colors)
    if cost and cost[0] == "same":
        return len(set(colors)) <= 1
    # specific colours: recruit tokens are wild
    need = list(cost)
    for c in colors:
        if c not in need:
            return False
        need.remove(c)
    return len(need) == recruits_used


def _can_afford(p, dest):
    colors = [c["color"] for c in _crew_cards(p)]
    cost = dest["cost"]
    for r in range(min(p["recruits"], len(cost)) + 1):
        need = len(cost) - r
        if need < 0 or need > len(colors):
            continue
        for combo in set(permutations(colors, need)) if need else [()]:
            if _payment_ok(cost, list(combo), r):
                return True
    return False


def _auto_payment(p, dest):
    """A sensible default payment: cheapest assets first, fewest recruits."""
    crew = [(int(col), i, c) for col, cards in p["crew"].items()
            for i, c in enumerate(cards)]
    # keep VP/reputation cards if possible: pay bracelet/recruit first
    order = {2: 0, 3: 1, 4: 2, 1: 3}
    crew.sort(key=lambda t: order.get(t[2]["gain"], 9))
    cost = dest["cost"]
    for r in range(min(p["recruits"], len(cost)) + 1):
        need = len(cost) - r
        if need < 0 or need > len(crew):
            continue
        for combo in permutations(crew, need) if need else [()]:
            if _payment_ok(cost, [t[0] for t in combo], r):
                return ([[t[0], t[1]] for t in combo], r)
    return None


def _trade_assets(p, columns):
    assets = []
    for col in range(columns):
        if SHIP_TRADE[col]:
            assets.append(SHIP_TRADE[col])
        for dest_id in p["destinations"]:
            asset = DESTINATIONS[dest_id]["trade"][col]
            if asset:
                assets.append(asset)
    return assets


def pending_options(g):
    """Action options for the current player (Mini App + Telegram)."""
    if g["phase"] != "play":
        return []
    p = current_player(g)
    opts = []

    def add(id_, label, enabled=True):
        opts.append({"id": id_, "label": label, "enabled": enabled})

    if g["step"] in ("main", "trade_or_end") and not g["traded"]:
        for n in (1, 2, 3):
            if p["bracelets"] >= n:
                assets = _trade_assets(p, n)
                label = _assets_label(assets) or "nothing"
                add(f"trade{n}", f"🪙 Trade {n} bracelet{'s' if n > 1 else ''}"
                                 f" → {label}")
    if g["step"] == "trade_or_end":
        add("end", "⏭ End turn")
    if g["step"] == "main":
        for i, card in enumerate(p["hand"]):
            add(f"recruit{i}",
                f"🧑 Recruit {COLOR_EMOJI[card['color']]} "
                f"{COLORS[card['color']]} ({GAIN_LABEL[GAINS[card['gain']]]})")
        for type_ in ("1", "2"):
            for dest_id in g["dest_faceup"][type_]:
                dest = DESTINATIONS[dest_id]
                add(f"explore{dest_id}",
                    f"⛵ Explore {'Trading' if type_ == '1' else 'Influence'}"
                    f" #{dest_id} (cost {_cost_label(dest)})",
                    _can_afford(p, dest))
    elif g["step"] == "recruit_pick":
        for slot, card in enumerate(g["board"]):
            if card is None:
                continue
            free = (slot + 1) == g["recruit_color"]
            add(f"pick{slot}",
                f"🖐 Take {COLOR_EMOJI[card['color']]} "
                f"{COLORS[card['color']]} Viking from the "
                f"{COLORS[slot + 1]} space"
                + ("" if free else " (spend 1 recruit)"),
                free or p["recruits"] > 0)
    elif g["step"] == "explore_pay":
        dest = DESTINATIONS[g["pay"]["dest"]]
        selected = [tuple(s) for s in g["pay"]["selected"]]
        for col in sorted(p["crew"], key=int):
            for i, card in enumerate(p["crew"][col]):
                mark = "☑" if (int(col), i) in selected else "⬜"
                add(f"pay{col}_{i}",
                    f"{mark} Pay {COLOR_EMOJI[int(col)]} {COLORS[int(col)]}"
                    f" ({GAIN_LABEL[GAINS[card['gain']]]})")
        if p["recruits"] > g["pay"]["recruits"]:
            add("payrecruit", "➕ Pay 1 recruit token instead of a Viking")
        if g["pay"]["recruits"]:
            add("payunrecruit", "➖ Take back a recruit token")
        colors = [c for c, _ in selected]
        add("payconfirm", f"⛵ Confirm explore (cost {_cost_label(dest)})",
            _payment_ok(dest["cost"], colors, g["pay"]["recruits"]))
        add("paycancel", "↩ Cancel explore")
    return opts


def _cost_label(dest):
    cost = dest["cost"]
    if cost and cost[0] == "diff":
        return f"{len(cost)} different colours"
    if cost and cost[0] == "same":
        return f"{len(cost)} of the same colour"
    return " ".join(COLOR_EMOJI[c] for c in cost)


def apply_action(g, player_index, action_id, rng=None):
    """Apply one pending option; return an error string or None."""
    if g["phase"] != "play":
        return "Game is not in play."
    if player_index != g["current"]:
        return "Not your turn."
    p = current_player(g)
    events = g["events"]
    rng = rng or random

    if action_id.startswith("trade") and g["step"] in ("main", "trade_or_end"):
        if g["traded"]:
            return "You already traded this turn."
        n = int(action_id[5:])
        if p["bracelets"] < n:
            return "Not enough bracelets."
        p["bracelets"] -= n
        g["traded"] = True
        _gain_many(g, p, _trade_assets(p, n), events,
                   f"trade {n} bracelet{'s' if n > 1 else ''}")
        events.append(f"🪙 {p['name']} trades {n} "
                      f"bracelet{'s' if n > 1 else ''}.")
        if g["step"] == "trade_or_end":
            _end_turn(g, events)
        return None

    if action_id == "end" and g["step"] == "trade_or_end":
        _end_turn(g, events)
        return None

    if action_id.startswith("recruit") and g["step"] == "main":
        i = int(action_id[7:])
        if not (0 <= i < len(p["hand"])):
            return "No such card in hand."
        card = p["hand"].pop(i)
        column = p["crew"][str(card["color"])]
        column.append(card)
        events.append(f"🧑 {p['name']} recruits a "
                      f"{COLOR_EMOJI[card['color']]} "
                      f"{COLORS[card['color']]} Viking "
                      f"({len(column)} in that column).")
        assets = [GAINS[c["gain"]] for c in column]
        _gain_many(g, p, assets, events,
                   f"{COLORS[card['color']]} column")
        g["recruit_color"] = card["color"]
        # Only offer the pick if some space is actually takeable:
        # the free space filled, or a recruit token to spend on
        # another.  Otherwise (empty board, or free space empty
        # with no recruits) the pick would have no enabled option
        # and soft-lock the game - skip straight past it.
        free_filled = g["board"][card["color"] - 1] is not None
        any_filled = any(c is not None for c in g["board"])
        if free_filled or (any_filled and p["recruits"] > 0):
            g["step"] = "recruit_pick"
        else:
            g["recruit_color"] = None
            _after_action(g, events)
        return None

    if action_id.startswith("pick") and g["step"] == "recruit_pick":
        slot = int(action_id[4:])
        if not (0 <= slot < len(g["board"])):
            return "No such space."
        if slot + 1 != g["recruit_color"]:
            if p["recruits"] < 1:
                return "Spend a recruit to take a different Viking."
            p["recruits"] -= 1
            events.append(f"🎖 {p['name']} spends a recruit to choose "
                          f"their Viking.")
        card = g["board"][slot]
        if card is None:
            return "That space is empty."
        p["hand"].append(card)
        events.append(f"🖐 {p['name']} takes the "
                      f"{COLORS[card['color']]} Viking from the "
                      f"{COLORS[slot + 1]} space into hand.")
        # Refill through the shared helper so an empty deck+discard
        # falls back to the richest player discarding a Viking
        # instead of leaving a None slot that can soft-lock a
        # later recruit_pick.
        g["board"][slot] = _take_deck_card(g, events, rng=rng)
        g["recruit_color"] = None
        _after_action(g, events)
        return None

    if action_id.startswith("explore") and g["step"] == "main":
        dest_id = int(action_id[7:])
        if dest_id not in g["dest_faceup"]["1"] + g["dest_faceup"]["2"]:
            return "That destination is not available."
        dest = DESTINATIONS[dest_id]
        if not _can_afford(p, dest):
            return "You cannot pay that exploration cost."
        auto = _auto_payment(p, dest)
        g["pay"] = {"dest": dest_id,
                    "selected": auto[0] if auto else [],
                    "recruits": auto[1] if auto else 0}
        g["step"] = "explore_pay"
        return None

    if g["step"] == "explore_pay":
        pay = g["pay"]
        dest = DESTINATIONS[pay["dest"]]
        if action_id == "paycancel":
            g["pay"] = None
            g["step"] = "main"
            return None
        if action_id == "payrecruit":
            if pay["recruits"] >= p["recruits"]:
                return "No recruit tokens left."
            pay["recruits"] += 1
            return None
        if action_id == "payunrecruit":
            pay["recruits"] = max(0, pay["recruits"] - 1)
            return None
        if action_id.startswith("pay") and "_" in action_id:
            col, i = action_id[3:].split("_")
            key = [int(col), int(i)]
            if key in pay["selected"]:
                pay["selected"].remove(key)
            elif int(i) < len(p["crew"][col]):
                pay["selected"].append(key)
            else:
                return "No such Viking in your crew."
            return None
        if action_id == "payconfirm":
            colors = [c for c, _ in pay["selected"]]
            if not _payment_ok(dest["cost"], colors, pay["recruits"]):
                return (f"Payment does not match the cost "
                        f"({_cost_label(dest)}).")
            # remove paid Vikings (highest index first per column)
            for col, i in sorted(pay["selected"], reverse=True):
                g["discard"].append(p["crew"][str(col)].pop(i))
            p["recruits"] -= pay["recruits"]
            type_ = str(dest["type"])
            g["dest_faceup"][type_].remove(dest["id"])
            if g["dest_decks"][type_]:
                g["dest_faceup"][type_].append(g["dest_decks"][type_].pop())
            p["destinations"].append(dest["id"])
            events.append(f"⛵ {p['name']} explores "
                          f"{'Trading Lands' if dest['type'] == 1 else 'Lands of Influence'}"
                          f" #{dest['id']} (paid {_cost_label(dest)}"
                          + (f", {pay['recruits']} recruit token(s)"
                             if pay["recruits"] else "") + ").")
            _gain_many(g, p, dest["gain"], events, "destination")
            g["pay"] = None
            _after_action(g, events)
            return None

    return "Unknown action."


def rescue_stuck(g, rng=None):
    """Heal a saved game stuck by the old board-refill bug.

    Games saved before the fix can carry None board slots (deck and
    discard were empty at refill time), and can even be sitting in
    recruit_pick with no enabled option.  Refill empty slots
    through the shared helper (richest-player-discard fallback);
    if recruit_pick still has no enabled option afterwards, skip
    the pick and move on as if the action had finished.  Safe to
    call on every render/poll: a healthy game is untouched, and a
    slot that genuinely cannot refill (no Vikings in any crew)
    stays empty without side effects.  Returns True if it changed
    anything."""
    if g["phase"] != "play":
        return False
    events = g["events"]
    changed = False
    for slot, card in enumerate(g["board"]):
        if card is None:
            refill = _take_deck_card(g, events, rng=rng)
            if refill is not None:
                g["board"][slot] = refill
                changed = True
    if g["step"] == "recruit_pick" and not any(
            o["enabled"] for o in pending_options(g)):
        events.append("🖐 No Viking can be taken — pick skipped.")
        g["recruit_color"] = None
        _after_action(g, events)
        changed = True
    return changed


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"⛵ <b>Knarr lobby</b> ({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Knarr, add an NPC if you like, then ▶️ Start "
                "game — or open the Mini App below.")
    lines = []
    board = " ".join(
        f"{COLOR_EMOJI[i + 1]}:{COLOR_EMOJI[c['color']]}"
        f"{GAIN_LABEL[GAINS[c['gain']]][:2]}" if c is not None
        else f"{COLOR_EMOJI[i + 1]}:—"
        for i, c in enumerate(g["board"]))
    lines.append(f"⛵ <b>Knarr</b> — deck {len(g['deck'])}, "
                 f"board Vikings {board}")
    for type_, label in (("1", "Trading"), ("2", "Influence")):
        dests = ", ".join(
            f"#{d} ({_cost_label(DESTINATIONS[d])} → "
            f"{_assets_label(DESTINATIONS[d]['gain']) or '—'})"
            for d in g["dest_faceup"][type_])
        lines.append(f"{label}: {dests}")
    for i, p in enumerate(g["players"]):
        crew = " ".join(f"{COLOR_EMOJI[int(c)]}×{len(cards)}"
                        for c, cards in sorted(p["crew"].items(),
                                               key=lambda kv: int(kv[0]))
                        if cards) or "—"
        turn = "▶️ " if g["phase"] == "play" and i == g["current"] else ""
        lines.append(
            f"{turn}<b>{p['name']}</b>: {p['score']} VP, "
            f"🎵 rep {p['reputation']} (+{reputation_vp(p['reputation'])}/turn), "
            f"🎖 recruits {p['recruits']}, 🪙 bracelets {p['bracelets']}, "
            f"hand {len(p['hand'])}, crew {crew}, "
            f"destinations {len(p['destinations'])}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: viewer's hand only; everyone else's hand is a count.
    Pending options only for the player to act: the recruit labels
    name each hand card's colour and asset, so sending them to anyone
    else (e.g. in NPC replay frames) would leak that hand."""
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "boat": p.get("boat", i % 4),
            "score": p["score"], "reputation": p["reputation"],
            "reputation_vp": reputation_vp(p["reputation"]),
            "recruits": p["recruits"], "bracelets": p["bracelets"],
            "crew": p["crew"], "destinations": p["destinations"],
            "hand": p["hand"] if i == viewer_index else [],
            "hand_count": len(p["hand"]),
        })
    return {
        "phase": g["phase"], "current": g["current"],
        "first_player": g["first_player"], "step": g["step"],
        "traded": g["traded"], "final_round": g["final_round"],
        "players": players, "board": g["board"],
        "deck_count": len(g["deck"]), "discard_count": len(g["discard"]),
        "dest_faceup": g["dest_faceup"],
        "dest_deck_counts": {k: len(v) for k, v in g["dest_decks"].items()},
        "destinations": DESTINATIONS,
        "pay": g["pay"], "recruit_color": g["recruit_color"],
        "pending_options": (pending_options(g)
                            if viewer_index == g["current"] else []),
        "winners": g["winners"], "events": g["events"][-12:],
        "ship_trade": SHIP_TRADE,
    }


def _npc_choose(g, rng):
    p = current_player(g)
    opts = [o for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    ids = [o["id"] for o in opts]
    if g["step"] == "recruit_pick":
        # take a VP/reputation Viking if offered for free, else matching
        free = f"pick{g['recruit_color'] - 1}"
        filled = [s for s in range(5) if g["board"][s] is not None]
        best = max(filled, key=lambda s: (g["board"][s]["gain"] in (1, 4)))
        if p["recruits"] > 1 and g["board"][best]["gain"] in (1, 4):
            return f"pick{best}"
        return free if free in ids else ids[0]
    if g["step"] == "explore_pay":
        return "payconfirm"
    if g["step"] == "trade_or_end":
        trades = [i for i in ids if i.startswith("trade")]
        if trades and _trade_assets(p, int(trades[-1][5:])):
            return trades[-1]
        return "end"
    # main: explore the best affordable destination sometimes,
    # otherwise recruit the column that pays most, trade first if rich
    explores = [i for i in ids if i.startswith("explore")]
    if explores and rng.random() < 0.75:
        def value(action):
            dest = DESTINATIONS[int(action[7:])]
            return (dest["gain"].count("vp") * 3 + len(dest["gain"])
                    + sum(1 for t in dest["trade"] if t))
        return max(explores, key=value)
    recruits = [i for i in ids if i.startswith("recruit")]
    if recruits:
        def column_value(action):
            card = p["hand"][int(action[7:])]
            return len(p["crew"][str(card["color"])]) + \
                (2 if card["gain"] in (1, 4) else 0)
        return max(recruits, key=column_value)
    return ids[0]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC turn until a human must act or the
    game ends (back-to-back NPCs in a 3-4 player game all play).

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC decision (the NPC-to-move
    frame), then after each distinct decision - a trade, a recruit
    (column assets land with it), the board Viking picked, an
    explore chosen, the explore payment confirmed (destination and
    its assets land with it), and the end-of-turn step (the next
    player's reputation VP lands with it) - so the caller can
    snapshot the board and the Mini App can tick through the turns
    instead of seeing them land instantly.  The last call sees the
    final state.  on_step must not mutate the game."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play" and g["players"][g["current"]].get("npc"):
        guard += 1
        if guard > 500:
            break
        action = _npc_choose(g, rng)
        if action is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        err = apply_action(g, g["current"], action, rng=rng)
        if err:
            break
        if on_step is not None:
            on_step(g)
    if events is not None:
        events.extend(g["events"][-6:])
    return g


RULES = (
    "⛵ <b>Knarr</b> (2-4 players) — recruit Vikings, explore new lands, "
    "first to 40 VP (finish the round) wins.\n"
    "• Setup: 2 Vikings of different colours in your crew, 1 recruit, "
    "1 silver bracelet, 3 cards in hand. 5 Vikings and 3+3 destinations "
    "(Trading Lands A / Lands of Influence B) face up.\n"
    "• Your turn: 🎵 Reputation first — score the VP value your "
    "reputation marker has reached (rep 2→1, 5→2, 10→3, 13→5). Then "
    "ONE action, plus optionally Trade once before OR after it.\n"
    "• 🧑 Recruit: play a Viking from hand into its colour column, take "
    "the asset at the top of EVERY card in that column (VP / bracelet / "
    "recruit / reputation), then take the board Viking from the space "
    "matching that colour into your hand (spend 1 recruit token to take "
    "any of the 5 instead). The space refills from the deck.\n"
    "• ⛵ Explore: pay a face-up destination's cost by discarding "
    "Vikings from your crew (≠ = different colours, = = same colour; "
    "each recruit token replaces 1 Viking). Take the destination above "
    "your ship and its immediate assets (top right); a new one of the "
    "same type is revealed.\n"
    "• 🪙 Trade: spend 1/2/3 bracelets to collect the assets in trade "
    "columns 1 / 1-2 / 1-3 of your ship and all your destinations.\n"
    "• Max 3 recruits and 3 bracelets. A blind-Viking asset puts the top "
    "deck card straight into your crew (no assets).\n"
    "• End: at 40+ VP finish the round so everyone has equal turns; "
    "most VP wins, ties broken by recruits + bracelets.\n"
    "Commands: /knarr /knarr_join /knarr_join_npc /knarr_start "
    "/knarr_act &lt;action&gt; /knarr_cancel /knarr_rules /knarr_rematch — "
    "or tap the board in the Mini App."
)
