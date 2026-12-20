"""Point Salad engine (FB-0307).

Pure, serialisable-dict engine for Point Salad (Molly Johnson,
Robert Melvin & Shawn Stankewich, Flatout Games / AEG, 2019),
following the AEG rulebook (assets/pointsalad/rulebook.pdf) and the
Board Game Arena implementation Annalisa linked (table 966123179;
art and card data in sources/pointsalad/bga/).

108 double-sided cards: 18 each of cabbage, carrot, lettuce, onion,
pepper and tomato on the veggie side (BGA order 1-6), each with a
unique scoring condition on the point side.  Setup uses 6/9/12/15/18
cards per veggie for 2/3/4/5/6 players (36/54/72/90/108 cards),
shuffled into 3 equal point-side-up draw piles with a 2x3 veggie
market below them (two cards flipped from each pile).  On your turn
draft either 1 point card from a pile top or 2 veggie cards from the
market (1 if only one veggie remains, as on BGA), then you may flip
one of your point cards to its veggie side.  The market refills from
its column's pile; an empty pile is replaced by the bottom half of
the largest pile (its top card stays put).  The game ends when the
piles and market are exhausted; every point card scores against
your whole veggie tableau (most/fewest ties score, fewest includes
0, even/odd scores 7/3 and 0 for none).  Highest score wins; ties
go to the player later in turn order (rulebook; BGA's score_aux =
player_no with the first player seated first).

Card ids are veggie_index * 18 + (index - 1), index 1-18 being the
BGA card index within its veggie (material.inc.php CARDS_EFFECTS).
"""
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 6
# BGA order (constants.inc.php: CABBAGE=1 .. TOMATO=6); the art
# strips and icon sheet use the same order.
VEGGIES = ("cabbage", "carrot", "lettuce", "onion", "pepper", "tomato")
VEG_EMOJI = {"cabbage": "🥬", "carrot": "🥕", "lettuce": "🍃",
             "onion": "🧅", "pepper": "🫑", "tomato": "🍅"}
PER_VEGGIE = {2: 6, 3: 9, 4: 12, 5: 15, 6: 18}

_C, _R, _L, _O, _P, _T = VEGGIES


def _per(*pairs):
    return ("per", [list(pair) for pair in pairs])


# The 108 scoring conditions, transcribed from BGA material.inc.php
# (sources/pointsalad/bga/material.inc.php): per veggie side, index
# 1-18 = special, even/odd, most, fewest, 2/veggie, 1+1 (x2),
# 3/-2, 2/1/-2, 2/2/-4, 3/-1/-1, 4/-2/-2, pair (x3), triplet (x3).
_EFFECTS = {
    _C: [("missing",), ("even_odd", _R), ("most", _R), ("least", _R),
         _per((_R, 2)), _per((_R, 1), (_P, 1)), _per((_R, 1), (_L, 1)),
         _per((_R, 3), (_O, -2)), _per((_R, 2), (_P, 1), (_C, -2)),
         _per((_R, 2), (_O, 2), (_P, -4)),
         _per((_R, 3), (_P, -1), (_C, -1)),
         _per((_R, 4), (_L, -2), (_T, -2)),
         ("pair", [_R, _R]), ("pair", [_L, _O]), ("pair", [_T, _P]),
         ("triplet", [_R, _R, _R]), ("triplet", [_C, _R, _T]),
         ("triplet", [_L, _R, _O])],
    _R: [("any_triplet",), ("even_odd", _C), ("most", _C),
         ("least", _C), _per((_C, 2)), _per((_C, 1), (_L, 1)),
         _per((_C, 1), (_P, 1)), _per((_C, 3), (_T, -2)),
         _per((_C, 2), (_L, 1), (_R, -2)),
         _per((_C, 2), (_T, 2), (_L, -4)),
         _per((_C, 3), (_L, -1), (_R, -1)),
         _per((_C, 4), (_P, -2), (_O, -2)),
         ("pair", [_C, _C]), ("pair", [_T, _L]), ("pair", [_O, _P]),
         ("triplet", [_C, _C, _C]), ("triplet", [_P, _C, _T]),
         ("triplet", [_R, _C, _O])],
    _L: [("lowest_total",), ("even_odd", _P), ("most", _P),
         ("least", _P), _per((_P, 2)), _per((_P, 1), (_O, 1)),
         _per((_P, 1), (_T, 1)), _per((_P, 3), (_C, -2)),
         _per((_P, 2), (_T, 1), (_L, -2)),
         _per((_P, 2), (_C, 2), (_T, -4)),
         _per((_P, 3), (_T, -1), (_L, -1)),
         _per((_P, 4), (_O, -2), (_R, -2)),
         ("pair", [_P, _P]), ("pair", [_R, _T]), ("pair", [_C, _O]),
         ("triplet", [_P, _P, _P]), ("triplet", [_L, _P, _R]),
         ("triplet", [_O, _P, _C])],
    _O: [("any_pair",), ("even_odd", _T), ("most", _T), ("least", _T),
         _per((_T, 2)), _per((_T, 1), (_R, 1)), _per((_T, 1), (_C, 1)),
         _per((_T, 3), (_L, -2)), _per((_T, 2), (_R, 1), (_O, -2)),
         _per((_T, 2), (_L, 2), (_R, -4)),
         _per((_T, 3), (_R, -1), (_O, -1)),
         _per((_T, 4), (_C, -2), (_P, -2)),
         ("pair", [_T, _T]), ("pair", [_R, _P]), ("pair", [_C, _L]),
         ("triplet", [_T, _T, _T]), ("triplet", [_C, _T, _L]),
         ("triplet", [_O, _T, _P])],
    _P: [("highest_total",), ("even_odd", _L), ("most", _L),
         ("least", _L), _per((_L, 2)), _per((_L, 1), (_T, 1)),
         _per((_L, 1), (_O, 1)), _per((_L, 3), (_R, -2)),
         _per((_L, 2), (_O, 1), (_P, -2)),
         _per((_L, 2), (_R, 2), (_O, -4)),
         _per((_L, 3), (_O, -1), (_P, -1)),
         _per((_L, 4), (_T, -2), (_C, -2)),
         ("pair", [_L, _L]), ("pair", [_R, _O]), ("pair", [_C, _T]),
         ("triplet", [_L, _L, _L]), ("triplet", [_P, _L, _C]),
         ("triplet", [_T, _L, _R])],
    _T: [("complete_set",), ("even_odd", _O), ("most", _O),
         ("least", _O), _per((_O, 2)), _per((_O, 1), (_R, 1)),
         _per((_O, 1), (_C, 1)), _per((_O, 3), (_P, -2)),
         _per((_O, 2), (_C, 1), (_T, -2)),
         _per((_O, 2), (_P, 2), (_C, -4)),
         _per((_O, 3), (_C, -1), (_T, -1)),
         _per((_O, 4), (_R, -2), (_L, -2)),
         ("pair", [_O, _O]), ("pair", [_C, _P]), ("pair", [_R, _L]),
         ("triplet", [_O, _O, _O]), ("triplet", [_R, _O, _P]),
         ("triplet", [_T, _O, _L])],
}


def _label(effect):
    kind = effect[0]
    e = VEG_EMOJI
    if kind == "missing":
        return "5 / missing veggie type"
    if kind == "any_triplet":
        return "5 / veggie type with at least 3"
    if kind == "any_pair":
        return "3 / veggie type with at least 2"
    if kind == "lowest_total":
        return "Lowest veggie total = 7"
    if kind == "highest_total":
        return "Most total veggies = 10"
    if kind == "complete_set":
        return "12 / complete set"
    if kind == "even_odd":
        return f"Even {e[effect[1]]} total = 7, odd = 3"
    if kind == "most":
        return f"Most {e[effect[1]]} = 10"
    if kind == "least":
        return f"Fewest {e[effect[1]]} = 7"
    if kind == "per":
        return " ".join(f"{pts:+d}/{e[veg]}".replace("+", "")
                        if i == 0 else f"{pts:+d}/{e[veg]}"
                        for i, (veg, pts) in enumerate(effect[1]))
    if kind == "pair":
        return " + ".join(e[v] for v in effect[1]) + " = 5"
    if kind == "triplet":
        return " + ".join(e[v] for v in effect[1]) + " = 8"
    return kind


CARDS = {}
for _vi, _veg in enumerate(VEGGIES):
    for _index, _effect in enumerate(_EFFECTS[_veg], start=1):
        _cid = _vi * 18 + (_index - 1)
        CARDS[_cid] = {"id": _cid, "veggie": _veg, "index": _index,
                       "kind": _effect[0],
                       "params": list(_effect[1:]),
                       "label": _label(_effect)}


def card_label(card_id):
    return CARDS[card_id]["label"]


def veggie_counts(veggie_card_ids):
    counts = {veg: 0 for veg in VEGGIES}
    for cid in veggie_card_ids:
        counts[CARDS[cid]["veggie"]] += 1
    return counts


def score_card(card_id, counts, other_counts=()):
    """Points one point card earns against a veggie tableau.

    counts / other_counts are {veggie: n} dicts; most/fewest and
    total comparisons include ties (BGA material.inc.php)."""
    card = CARDS[card_id]
    kind, params = card["kind"], card["params"]
    if kind == "missing":
        return 5 * sum(1 for veg in VEGGIES if counts[veg] == 0)
    if kind == "any_triplet":
        return 5 * sum(1 for veg in VEGGIES if counts[veg] >= 3)
    if kind == "any_pair":
        return 3 * sum(1 for veg in VEGGIES if counts[veg] >= 2)
    if kind == "complete_set":
        return 12 * min(counts[veg] for veg in VEGGIES)
    if kind == "even_odd":
        n = counts[params[0]]
        return 0 if n == 0 else (7 if n % 2 == 0 else 3)
    if kind == "most":
        n = counts[params[0]]
        return 0 if any(o[params[0]] > n for o in other_counts) else 10
    if kind == "least":
        n = counts[params[0]]
        return 0 if any(o[params[0]] < n for o in other_counts) else 7
    if kind == "lowest_total":
        total = sum(counts.values())
        return 0 if any(sum(o.values()) < total
                        for o in other_counts) else 7
    if kind == "highest_total":
        total = sum(counts.values())
        return 0 if any(sum(o.values()) > total
                        for o in other_counts) else 10
    if kind == "per":
        return sum(pts * counts[veg] for veg, pts in params[0])
    if kind == "pair":
        a, b = params[0]
        return 5 * (counts[a] // 2 if a == b
                    else min(counts[a], counts[b]))
    if kind == "triplet":
        a, b, c = params[0]
        return 8 * (counts[a] // 3 if a == b == c
                    else min(counts[a], counts[b], counts[c]))
    return 0


def player_counts(g, idx):
    return veggie_counts(g["players"][idx]["veggies"])


def card_scores(g, idx):
    """{point card id: points it currently earns} for one player."""
    counts = player_counts(g, idx)
    others = [player_counts(g, i) for i in range(len(g["players"]))
              if i != idx]
    return {cid: score_card(cid, counts, others)
            for cid in g["players"][idx]["points"]}


def score(g, idx):
    return sum(card_scores(g, idx).values())


def scores(g):
    return [score(g, i) for i in range(len(g["players"]))]


def _winners(g):
    """Highest score; ties go to the player later in turn order."""
    totals = scores(g)
    n = len(g["players"])
    best = max(totals)
    tied = [i for i, total in enumerate(totals) if total == best]
    winner = max(tied, key=lambda i: (i - g["starter"]) % n)
    return [g["players"][winner]["name"]], winner


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "points": [],
            "veggies": []}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "draft",
            "players": [new_player(creator_id, creator_name)],
            "piles": [[], [], []],
            "market": [[None, None] for _ in range(3)],
            "starter": 0, "current": 0, "picked": [],
            "winners": [], "winner": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Point Salad needs 2-6 players."
    rng = rng or random
    # Per veggie, shuffle its 18 cards and keep 3 per player without
    # looking at the point sides (BGA setupCards), then shuffle all.
    deck = []
    for vi in range(6):
        ids = list(range(vi * 18, vi * 18 + 18))
        rng.shuffle(ids)
        deck.extend(ids[:PER_VEGGIE[n]])
    rng.shuffle(deck)
    third = len(deck) // 3
    g["piles"] = [deck[i * third:(i + 1) * third] for i in range(3)]
    for pile in g["piles"]:
        rng.shuffle(pile)
    g["market"] = [[None, None] for _ in range(3)]
    for p in g["players"]:
        p["points"] = []
        p["veggies"] = []
    g["starter"] = rng.randrange(n)
    g["current"] = g["starter"]
    g["picked"] = []
    g["step"] = "draft"
    g["phase"] = "play"
    g["winners"] = []
    g["winner"] = None
    _refill_market(g, rng)
    g["events"] = ["🥗 Point Salad started — "
                   f"{g['players'][g['starter']]['name']} drafts first. "
                   "Take 1 point card or 2 veggies!"]
    return None


def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def remaining(g):
    return (sum(len(pile) for pile in g["piles"])
            + sum(1 for col in g["market"] for slot in col
                  if slot is not None))


def market_cards(g):
    return [(col, row, g["market"][col][row])
            for col in range(3) for row in range(2)
            if g["market"][col][row] is not None]


def _refill_pile(g, col, rng):
    """Replace an empty pile with the bottom half of the largest
    pile (top card of the largest stays), as on BGA."""
    if g["piles"][col]:
        return
    counts = [len(pile) for pile in g["piles"]]
    biggest = max(counts)
    if biggest <= 1:
        return
    candidates = [i for i, count in enumerate(counts)
                  if count == biggest]
    source = rng.choice(candidates)
    pile = g["piles"][source]
    move = (len(pile) + 1) // 2  # ceil, BGA refillPile
    g["piles"][col] = pile[:move]
    del pile[:move]
    _event(g, "🔀 A draw pile ran out — split the largest pile.")


def _refill_market(g, rng):
    for col in range(3):
        for row in range(2):
            if g["market"][col][row] is not None:
                continue
            if not g["piles"][col]:
                _refill_pile(g, col, rng)
            if g["piles"][col]:
                g["market"][col][row] = g["piles"][col].pop()
    # BGA also splits the largest pile into any pile the refill
    # emptied, so three point cards stay on offer while cards last.
    for col in range(3):
        if not g["piles"][col]:
            _refill_pile(g, col, rng)


def pending_options(g):
    opts = []
    idx = actor_index(g)
    if idx is None:
        return opts
    if g["step"] == "draft":
        if not g["picked"]:
            for col in range(3):
                if g["piles"][col]:
                    top = g["piles"][col][-1]
                    opts.append({
                        "id": f"point{col}", "enabled": True,
                        "label": f"⭐ Point card: {card_label(top)} "
                                 f"(flip side: "
                                 f"{VEG_EMOJI[CARDS[top]['veggie']]})"})
        for col, row, cid in market_cards(g):
            veg = CARDS[cid]["veggie"]
            if [col, row] in g["picked"]:
                opts.append({"id": f"veg{col}_{row}", "enabled": True,
                             "label": f"↩️ Put back "
                                      f"{VEG_EMOJI[veg]} {veg}"})
            else:
                opts.append({"id": f"veg{col}_{row}", "enabled": True,
                             "label": f"{VEG_EMOJI[veg]} Take {veg}"})
        return opts
    if g["step"] == "flip":
        for cid in g["players"][idx]["points"]:
            veg = CARDS[cid]["veggie"]
            opts.append({"id": f"flip{cid}", "enabled": True,
                         "label": f"🔄 Flip “{card_label(cid)}” into "
                                  f"{VEG_EMOJI[veg]} {veg}"})
        opts.append({"id": "endturn", "enabled": True,
                     "label": "✅ Keep point cards — end turn"})
    return opts


def _after_draft(g, rng):
    """Refill, then the optional flip (only if a point card is held,
    as on BGA) or straight to the next player / game end."""
    _refill_market(g, rng)
    if g["players"][g["current"]]["points"]:
        g["step"] = "flip"
    else:
        _end_turn(g)


def _end_turn(g):
    g["picked"] = []
    if remaining(g) == 0:
        g["phase"] = "game_end"
        g["step"] = "draft"
        g["winners"], g["winner"] = _winners(g)
        totals = scores(g)
        _event(g, "🏆 Game end — "
               + ", ".join(f"{p['name']} {totals[i]}"
                           for i, p in enumerate(g["players"]))
               + f". {g['winners'][0]} wins!")
        return
    g["current"] = (g["current"] + 1) % len(g["players"])
    g["step"] = "draft"


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    if g["phase"] != "play":
        return "game is not in play"
    if player_index != g["current"]:
        return "not your turn"
    p = g["players"][player_index]
    action_id = str(action_id)
    if g["step"] == "draft":
        if action_id.startswith("point"):
            if g["picked"]:
                return "you already picked a veggie"
            try:
                col = int(action_id[5:])
            except ValueError:
                return "unknown pile"
            if col not in range(3) or not g["piles"][col]:
                return "that pile is empty"
            cid = g["piles"][col].pop()
            p["points"].append(cid)
            _event(g, f"⭐ {p['name']} took a point card: "
                      f"{card_label(cid)}.")
            _after_draft(g, rng)
            return None
        if action_id.startswith("veg"):
            try:
                col, row = (int(part)
                            for part in action_id[3:].split("_"))
            except ValueError:
                return "unknown veggie"
            if col not in range(3) or row not in range(2):
                return "unknown veggie"
            cid = g["market"][col][row]
            if cid is None:
                return "that market slot is empty"
            if [col, row] in g["picked"]:
                g["picked"].remove([col, row])
                return None
            g["picked"].append([col, row])
            veg = CARDS[cid]["veggie"]
            _event(g, f"{VEG_EMOJI[veg]} {p['name']} picked "
                      f"{veg} ({len(g['picked'])}/2).")
            # Two veggies drafted, or the last veggie on the table.
            if len(g["picked"]) >= 2 or len(market_cards(g)) == 1:
                taken = []
                for c, r in g["picked"]:
                    taken.append(g["market"][c][r])
                    g["market"][c][r] = None
                p["veggies"].extend(taken)
                g["picked"] = []
                _event(g, f"🥗 {p['name']} drafted "
                          + " + ".join(
                              VEG_EMOJI[CARDS[c]["veggie"]]
                              for c in taken) + ".")
                _after_draft(g, rng)
            return None
        return "take a point card or two veggies"
    if g["step"] == "flip":
        if action_id == "endturn":
            _end_turn(g)
            return None
        if action_id.startswith("flip"):
            try:
                cid = int(action_id[4:])
            except ValueError:
                return "unknown card"
            if cid not in p["points"]:
                return "that is not one of your point cards"
            p["points"].remove(cid)
            p["veggies"].append(cid)
            veg = CARDS[cid]["veggie"]
            _event(g, f"🔄 {p['name']} flipped a point card into "
                      f"{VEG_EMOJI[veg]} {veg}.")
            _end_turn(g)
            return None
        return "flip a point card or end your turn"
    return "unknown step"


def _counts_text(counts):
    return " ".join(f"{VEG_EMOJI[veg]}{counts[veg]}"
                    for veg in VEGGIES if counts[veg]) or "—"


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🥗 <b>Point Salad lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Point Salad, add NPCs if you like, then "
                "▶️ Start game — or open the Mini App below.")
    lines = [f"🥗 <b>Point Salad</b> — {remaining(g)} cards left"]
    piles = []
    for col in range(3):
        if g["piles"][col]:
            top = g["piles"][col][-1]
            piles.append(f"⭐ {card_label(top)} "
                         f"({len(g['piles'][col])})")
        else:
            piles.append("⭐ —")
    lines.append("Piles: " + " · ".join(piles))
    market = " ".join(
        VEG_EMOJI[CARDS[cid]["veggie"]] if cid is not None else "▫️"
        for col in g["market"] for cid in col)
    lines.append(f"Market: {market}")
    totals = scores(g)
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        points = "; ".join(card_label(cid) for cid in p["points"]) \
            or "—"
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐ {totals[i]} · "
            f"{_counts_text(player_counts(g, i))}\n   {points}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: everything is public except pile order below the
    top card (only pile tops and counts are sent)."""
    totals = scores(g) if g["players"] else []
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "points": list(p["points"]),
            "veggies": list(p["veggies"]),
            "counts": player_counts(g, i), "score": totals[i],
            "card_scores": {str(cid): pts
                            for cid, pts in card_scores(g, i).items()},
        })
    visible = set()
    for pile in g["piles"]:
        if pile:
            visible.add(pile[-1])
    for _, _, cid in market_cards(g):
        visible.add(cid)
    for p in g["players"]:
        visible.update(p["points"])
        visible.update(p["veggies"])
    return {
        "phase": g["phase"], "step": g["step"],
        "current": g["current"], "actor": actor_index(g),
        "starter": g["starter"], "picked": [list(s)
                                           for s in g["picked"]],
        "piles": [{"count": len(pile),
                   "top": pile[-1] if pile else None}
                  for pile in g["piles"]],
        "market": [list(col) for col in g["market"]],
        "players": players, "remaining": remaining(g),
        "cards": {str(cid): CARDS[cid] for cid in visible},
        "pending_options": pending_options(g),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _npc_value(g, idx, points, counts):
    """Projected score plus a share of the point cards' upside if
    the salad keeps growing (so early point cards are worth taking
    before their veggies arrive)."""
    others = [player_counts(g, i) for i in range(len(g["players"]))
              if i != idx]
    now = sum(score_card(cid, counts, others) for cid in points)
    left = remaining(g)
    per_player = left / max(1, len(g["players"]))
    # Roughly half the cards a player still drafts end up veggies
    # spread over the six types.
    add = max(0, round(per_player * 0.5 / 6))
    if not add or not points:
        return now + 0.35 * sum(counts.values())
    grown = {veg: counts[veg] + add for veg in VEGGIES}
    future = sum(score_card(cid, grown, others) for cid in points)
    return now + 0.45 * max(0, future - now) \
        + 0.35 * sum(counts.values())


def _npc_draft(g, idx, rng):
    p = g["players"][idx]
    counts = player_counts(g, idx)
    candidates = []  # (value, first action)
    for col in range(3) if not g["picked"] else ():
        if not g["piles"][col]:
            continue
        cid = g["piles"][col][-1]
        value = _npc_value(g, idx, p["points"] + [cid], counts)
        candidates.append((value, f"point{col}"))
    slots = market_cards(g)
    if g["picked"]:
        first = tuple(g["picked"][0])
        slots = [slot for slot in slots
                 if (slot[0], slot[1]) != first]
        base = dict(counts)
        base[CARDS[g["market"][first[0]][first[1]]]["veggie"]] += 1
        for col, row, cid in slots:
            grown = dict(base)
            grown[CARDS[cid]["veggie"]] += 1
            candidates.append((_npc_value(g, idx, p["points"], grown),
                               f"veg{col}_{row}"))
        if not slots:  # only the picked veggie was left
            candidates.append((0, f"veg{first[0]}_{first[1]}"))
    else:
        for a in range(len(slots)):
            for b in range(a, len(slots)):
                if a == b and len(slots) > 1:
                    continue
                grown = dict(counts)
                for col, row, cid in (slots[a], slots[b]):
                    if a == b and len(slots) > 1:
                        continue
                    grown[CARDS[cid]["veggie"]] += 1
                if a == b:  # single veggie left: count it once
                    grown = dict(counts)
                    grown[CARDS[slots[a][2]]["veggie"]] += 1
                candidates.append(
                    (_npc_value(g, idx, p["points"], grown),
                     f"veg{slots[a][0]}_{slots[a][1]}"))
    if not candidates:
        return None
    best = max(value for value, _ in candidates)
    return rng.choice([action for value, action in candidates
                       if value >= best - 0.25])


def _npc_flip(g, idx, rng):
    p = g["players"][idx]
    counts = player_counts(g, idx)
    best_value = _npc_value(g, idx, p["points"], counts)
    best_action = "endturn"
    for cid in p["points"]:
        grown = dict(counts)
        grown[CARDS[cid]["veggie"]] += 1
        value = _npc_value(g, idx,
                           [c for c in p["points"] if c != cid], grown)
        if value > best_value + 0.6:
            best_value, best_action = value, f"flip{cid}"
    return best_action


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    if g["step"] == "draft":
        action = _npc_draft(g, idx, rng)
        if action:
            return action
    elif g["step"] == "flip":
        return _npc_flip(g, idx, rng)
    opts = [o for o in pending_options(g) if o.get("enabled", True)]
    return opts[0]["id"] if opts else None


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act or
    the game ends.

    Replay ticks (as Coffee Rush): when on_step is given it is
    called with the game once before the first NPC decision, then
    after each distinct decision - a veggie pick, the completed
    draft, a flip or the end of turn - so the Mini App can tick
    through the turn.  on_step must not mutate the game."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 2000:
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
    "🥗 <b>Point Salad</b> (2-6 players) — draft point cards and "
    "veggies to build the highest-scoring salad.\n"
    "• Setup: 6/9/12/15/18 cards per veggie for 2/3/4/5/6 players "
    "(36-108 cards), shuffled into 3 point-side-up draw piles with "
    "a 2×3 veggie market below them. Every card is double-sided: "
    "a veggie on one side, a unique scoring condition on the "
    "other (the corner shows the veggie on the back).\n"
    "• Your turn: draft <b>1 point card</b> from a pile top <b>or "
    "2 veggie cards</b> from the market (just 1 if only one veggie "
    "is left). Then you may flip one of your point cards over to "
    "its veggie side — never back.\n"
    "• Refill: market slots refill from their column's pile; when "
    "a pile runs out, split the largest pile roughly in half into "
    "its place (the largest pile's top card stays).\n"
    "• The game ends when the piles and market are exhausted. "
    "Each of your point cards scores against your whole salad — "
    "the same veggie counts for every point card. Most/fewest "
    "ties score (fewest includes 0); even/odd veggie totals score "
    "7/3 (0 for none). Highest score wins; ties go to the player "
    "later in turn order.\n"
    "Commands: /pointsalad /pointsalad_join /pointsalad_join_npc "
    "/pointsalad_start /pointsalad_act &lt;action&gt; "
    "/pointsalad_cancel /pointsalad_rules /pointsalad_rematch — "
    "or tap the cards in the Mini App."
)
