"""Carnuta engine (FB-0311 + FB-0320).

Pure, serialisable-dict engine for Carnuta (Yohan Goh, Hope S.
Hwang & Gary Kim, Repos Production, 2026), following the official
rulebook (assets/carnuta/rulebook.pdf) and the Board Game Arena
implementation (release 260202-2035, table 966567122; client
JS/CSS + sprites in sources/carnuta/bga/).

2-4 players.  Everyone starts with a starting card in front of
them (counter on 1), 4 runes on their board (2 Sun, 2 Moon; the
last two of the six spaces are Padlocked), and 2 Sickles.  The
centre holds 4 face-up Day cards, 4 face-up Night cards, a rune
reserve (1/2/3 Sun + 1/2/3 Moon for 2/3/4 players) and the 8
Bonus Ingredient tokens.  On your turn take 2 actions (same or
different): Take a Card from the centre (replaced at once), Play
a Card paying its rune cost (flip the shown rune, or return it
to the reserve unflipped), Take Runes (fill empty unlocked
spaces with Suns only or Moons only, as many as the reserve
allows), or Flip Runes (all your runes to Suns, or all to
Moons).  Discarding a Sickle is free: discard a whole Day or
Night row and reveal 4 new cards.  End of turn: discard down to
3 cards in hand.

Each card played moves your counter: at 4 and 8 cards a Padlock
is removed (an extra rune space), at 6 and 10 cards take a Bonus
Ingredient token (counts as 1 extra ingredient of its type).
Double cards count as 2 ingredients; Salt is wild and must be
stacked on a column already in front of you, counting as 1 extra
ingredient of that type.  Playing an 11th card triggers the end:
finish the round (to the player right of the Ancestor), then
everyone takes one final turn.  Each card then scores as
printed (flat points, points per ingredient, or points per set
of the ingredients shown); ties go to the best single-ingredient
score, then are shared.

Card data note (honest simplification): BGA keeps the exact card
library server-side (``gamedatas.cardsDef`` in the client JS;
the table page needs a login), so the 72-card deck is rebuilt
from the rulebook: every ingredient has the 7 scoring patterns
the rulebook lists for Mushroom (flat 2, flat 5, 1 per each of
two ingredients, 1 per itself, 2 per one ingredient, 4 per set
of 2, 6 per set of 3 -- Mushroom's own references are the
rulebook's exact ones) plus a double card, and each of the Day
and Night decks holds 4 Salt cards (36 + 36 = 72).  Starting
cards score 1 per each of two ingredients and cost nothing.
Rune costs follow the rulebook examples by pattern (Day cards
are paid mostly in Suns, Night cards mostly in Moons).
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 4
HAND_LIMIT = 3
ACTIONS_PER_TURN = 2
TRIGGER_CARDS = 11
UNLOCK_AT = (4, 8)      # tableau size -> remove a Padlock
BONUS_AT = (6, 10)      # tableau size -> Bonus Ingredient token
RESERVE = {2: 1, 3: 2, 4: 3}   # Suns and Moons each, by players

# BGA ingredient ids 1-9 (ingredientIdToText in d_templates.js).
INGREDIENTS = ("clover", "flower", "egg", "honey",
               "skull", "butterfly", "berry", "mushroom")
DAY = INGREDIENTS[:4]
NIGHT = INGREDIENTS[4:]
LETTER = {"clover": "C", "flower": "F", "egg": "E", "honey": "H",
          "skull": "S", "butterfly": "U", "berry": "B",
          "mushroom": "M", "salt": "?"}
BY_LETTER = {v: k for k, v in LETTER.items()}
EMOJI = {"clover": "🍀", "flower": "🌸", "egg": "🥚", "honey": "🍯",
         "skull": "💀", "butterfly": "🦋", "berry": "🫐",
         "mushroom": "🍄", "salt": "🧂"}
# Cost codes as in BGA: SF/SR = flip/return a Sun, MF/MR a Moon.
COST_LABEL = {"SF": "☀️↩", "SR": "☀️✕", "MF": "🌙↩", "MR": "🌙✕"}


def _refs(idx, offsets):
    return [INGREDIENTS[(idx + o) % 8] for o in offsets]


def _build_cards():
    """id -> dict(ingredient, value, cost, points, side).

    points is a list of entries: an int (flat points) or
    ([ingredient, ...], points-per-set); a one-ingredient entry
    scores that many points per such ingredient.  Ids: starting
    cards 1-8, then per ingredient 8 cards, then 4 Day Salt and
    4 Night Salt (72 ingredient cards in all).
    """
    cards = {}
    cid = 0
    # Starting cards: cost 0, 1 point per each of two ingredients
    # (Mushroom's are Clover + Flower, the rulebook example).
    for i, ing in enumerate(INGREDIENTS):
        cid += 1
        a, b = _refs(i, (1, 2))
        cards[cid] = {"ingredient": ing, "value": 1, "cost": [],
                      "points": [([a], 1), ([b], 1)],
                      "side": "starter"}
    for i, ing in enumerate(INGREDIENTS):
        day = ing in DAY
        flip = "SF" if day else "MF"
        ret = "SR" if day else "MR"
        oflip = "MF" if day else "SF"
        # (points, cost) for the 7 scoring patterns + the double.
        # Mushroom (i=7) references are the rulebook's exact set:
        # C:1+F:1, M:1, B:2, S+H:4, U+U+E:6.
        # References the rulebook examples pin down exactly:
        # Mushroom C:1+F:1 / B:2 / S+H:4 / U+U+E:6, Honey M:2,
        # Egg C:2, Berry M+C:4, Butterfly B+C:4.  The rest are
        # rotated to keep the same pattern mix per ingredient.
        per2_ref = {"clover": "skull", "flower": "berry",
                    "egg": "clover", "honey": "mushroom",
                    "skull": "flower", "butterfly": "honey",
                    "berry": "egg", "mushroom": "berry"}[ing]
        set2_refs = {"berry": ["mushroom", "clover"],
                     "butterfly": ["berry", "clover"],
                     "mushroom": ["skull", "honey"]}.get(
                         ing, _refs(i, (1, 3)))
        a, b = _refs(i, (1, 2))
        two = [(a, 1), (b, 1)]
        per2 = [(per2_ref, 2)]
        set2 = (set2_refs, 4)
        if ing == "mushroom":
            set3 = (["butterfly", "butterfly", "egg"], 6)
        else:
            r = _refs(i, (2, 5))
            set3 = ([r[0], r[0], r[1]], 6)
        specs = [
            ([2], [flip, flip]),                    # flat 2
            ([5], [ret, ret]),                      # flat 5
            ([([a], p) for a, p in two],
             [flip, oflip]),                         # 1 + 1
            ([([ing], 1)], [flip]),                 # 1 per itself
            ([([a], p) for a, p in per2],
             [flip, flip]),                          # 2 per one
            ([set2], [flip]),                       # 4 per set of 2
            ([set3], [ret, flip, oflip]),           # 6 per set of 3
            ([], [ret, ret]),                       # double, 0 pts
        ]
        for j, (points, cost) in enumerate(specs):
            cid += 1
            cards[cid] = {
                "ingredient": ing,
                "value": 2 if j == 7 else 1,
                "cost": list(cost),
                "points": [(list(e[0]), e[1])
                           if isinstance(e, tuple) else e
                           for e in points],
                "side": "day" if day else "night",
            }
    for side, cost in (("day", ["SF", "MF"]),
                       ("night", ["MF", "SF"])):
        for _ in range(4):
            cid += 1
            cards[cid] = {"ingredient": "salt", "value": 1,
                          "cost": list(cost), "points": [],
                          "side": side}
    return cards


CARDS = _build_cards()
STARTERS = [c for c, d in CARDS.items() if d["side"] == "starter"]


def card_label(cid):
    d = CARDS[cid]
    ing = d["ingredient"]
    bits = [f"{EMOJI[ing]} {ing.title()}"]
    if d["value"] == 2:
        bits.append("×2")
    if d["cost"]:
        bits.append(" ".join(COST_LABEL[c] for c in d["cost"]))
    pts = []
    for e in d["points"]:
        if isinstance(e, int):
            pts.append(f"{e}⭐")
        else:
            pts.append("".join(EMOJI[a] for a in e[0])
                       + f"→{e[1]}⭐")
    if pts:
        bits.append(" ".join(pts))
    return " ".join(bits)


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "tableau": [], "runes": [None] * 6, "padlocks": 2,
            "sickles": 2, "bonus": []}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "actions",
            "players": [new_player(creator_id, creator_name)],
            "decks": {"day": [], "night": []},
            "market": {"day": [], "night": []},
            "discards": {"day": [], "night": []},
            "reserve": {"sun": 0, "moon": 0},
            "bonus_supply": [], "ancestor": 0, "current": 0,
            "actions_left": ACTIONS_PER_TURN,
            "end_triggered": False, "turns_left": None,
            "winners": [], "winner": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def _draw(g, side, rng):
    if not g["decks"][side]:
        g["decks"][side] = g["discards"][side]
        g["discards"][side] = []
        rng.shuffle(g["decks"][side])
    return g["decks"][side].pop() if g["decks"][side] else None


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Carnuta needs 2-4 players."
    rng = rng or random
    for side in ("day", "night"):
        deck = [c for c, d in CARDS.items() if d["side"] == side]
        rng.shuffle(deck)
        g["decks"][side] = deck
        g["discards"][side] = []
        g["market"][side] = [_draw(g, side, rng) for _ in range(4)]
    starters = list(STARTERS)
    rng.shuffle(starters)
    for p in g["players"]:
        p["hand"] = []
        p["runes"] = ["sun", "sun", "moon", "moon", None, None]
        p["padlocks"] = 2
        p["sickles"] = 2
        p["bonus"] = []
        start = starters.pop()
        p["tableau"] = [{"card": start,
                         "column": CARDS[start]["ingredient"]}]
    g["reserve"] = {"sun": RESERVE[n], "moon": RESERVE[n]}
    g["bonus_supply"] = list(INGREDIENTS)
    g["ancestor"] = rng.randrange(n)
    g["current"] = g["ancestor"]
    g["actions_left"] = ACTIONS_PER_TURN
    g["step"] = "actions"
    g["end_triggered"] = False
    g["turns_left"] = None
    g["winners"] = []
    g["winner"] = None
    g["phase"] = "play"
    _event(g, "🧙 Carnuta started — "
              f"{g['players'][g['ancestor']]['name']} is the "
              "Ancestor and begins. Take 2 actions!")
    return None


def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ---------------------------------------------------------------- scoring
def ingredient_counts(p):
    counts = {ing: 0 for ing in INGREDIENTS}
    for entry in p["tableau"]:
        counts[entry["column"]] += CARDS[entry["card"]]["value"]
    for ing in p["bonus"]:
        counts[ing] += 1
    return counts


def card_points(cid, counts):
    total = 0
    for e in CARDS[cid]["points"]:
        if isinstance(e, int):
            total += e
        else:
            ings, pts = e
            sets = min(counts[a] // ings.count(a)
                       for a in set(ings))
            total += sets * pts
    return total


def score_by_ingredient(p):
    counts = ingredient_counts(p)
    by = {ing: 0 for ing in INGREDIENTS}
    for entry in p["tableau"]:
        by[entry["column"]] += card_points(entry["card"], counts)
    return by


def score(g, idx):
    return sum(score_by_ingredient(g["players"][idx]).values())


def scores(g):
    return [score(g, i) for i in range(len(g["players"]))]


def _winners(g):
    totals = scores(g)
    best = max(totals)
    tied = [i for i, t in enumerate(totals) if t == best]
    if len(tied) > 1:
        single = [max(score_by_ingredient(g["players"][i]).values())
                  for i in tied]
        tied = [i for i, s in zip(tied, single)
                if s == max(single)]
    return [g["players"][i]["name"] for i in tied]


# ---------------------------------------------------------------- runes
def _unlocked(p):
    return 6 - p["padlocks"]


def _pay_assignment(p, cost):
    """Assign each cost entry to a distinct rune slot showing the
    needed face, or None.  (A flipped rune cannot also pay a
    second entry of the same cost.)"""
    slots = list(range(_unlocked(p)))

    def rec(k, used):
        if k == len(cost):
            return []
        face = "sun" if cost[k][0] == "S" else "moon"
        for s in slots:
            if s in used or p["runes"][s] != face:
                continue
            rest = rec(k + 1, used | {s})
            if rest is not None:
                return [s] + rest
        return None

    return rec(0, set())


def can_pay(p, cid):
    return _pay_assignment(p, CARDS[cid]["cost"]) is not None


def _columns(p):
    return [ing for ing in INGREDIENTS
            if any(e["column"] == ing for e in p["tableau"])]


def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


def pending_options(g):
    idx = actor_index(g)
    if idx is None:
        return []
    p = g["players"][idx]
    if g["step"] == "bonus":
        return [_opt(f"bonus_{ing}",
                     f"🎁 Bonus {EMOJI[ing]} {ing.title()}")
                for ing in g["bonus_supply"]]
    if g["step"] == "discard":
        return [_opt(f"discard_{cid}",
                     f"🗑 Discard {card_label(cid)}")
                for cid in p["hand"]]
    opts = []
    for side in ("day", "night"):
        for cid in g["market"][side]:
            if cid is not None:
                opts.append(_opt(f"take_{cid}",
                                 f"🃏 Take {card_label(cid)}"))
    for cid in p["hand"]:
        if not can_pay(p, cid):
            continue
        if CARDS[cid]["ingredient"] == "salt":
            for col in _columns(p):
                opts.append(_opt(
                    f"play_{cid}_{col}",
                    f"🧂 Salt on {EMOJI[col]} {col.title()} "
                    f"({' '.join(COST_LABEL[c] for c in CARDS[cid]['cost'])})"))
        else:
            opts.append(_opt(f"play_{cid}",
                             f"🧪 Play {card_label(cid)}"))
    empty = sum(1 for s in range(_unlocked(p))
                if p["runes"][s] is None)
    for face, emoji in (("sun", "☀️"), ("moon", "🌙")):
        if empty and g["reserve"][face]:
            opts.append(_opt(f"runes_{face}",
                             f"{emoji} Take {face.title()} runes "
                             f"(reserve {g['reserve'][face]})"))
        runes = [r for r in p["runes"][:_unlocked(p)] if r]
        if runes and any(r != face for r in runes):
            opts.append(_opt(f"flip_{face}",
                             f"↩ Flip all runes to {emoji}"))
    if p["sickles"]:
        for side, emoji in (("day", "☀️"), ("night", "🌙")):
            if any(c is not None for c in g["market"][side]):
                opts.append(_opt(
                    f"sickle_{side}",
                    f"🌾 Sickle: refresh {side.title()} row "
                    f"({p['sickles']} left, free)"))
    opts.append(_opt("pass", "⏭ Pass action"))
    return opts


def _after_action(g, rng):
    g["actions_left"] -= 1
    if g["actions_left"] > 0:
        return
    p = g["players"][g["current"]]
    if len(p["hand"]) > HAND_LIMIT:
        g["step"] = "discard"
    else:
        _end_turn(g)


def _end_turn(g):
    if g["end_triggered"] and g["turns_left"] == 0:
        g["phase"] = "game_end"
        g["step"] = "actions"
        g["winners"] = _winners(g)
        g["winner"] = g["winners"][0] if g["winners"] else None
        totals = scores(g)
        _event(g, "🏆 Game over — "
                  + ", ".join(f"{p['name']} {totals[i]}⭐"
                              for i, p in enumerate(g["players"]))
                  + f". Winner: {', '.join(g['winners'])}!")
        return
    g["current"] = (g["current"] + 1) % len(g["players"])
    if g["end_triggered"]:
        g["turns_left"] -= 1
    g["actions_left"] = ACTIONS_PER_TURN
    g["step"] = "actions"


def _played_card(g, idx, cid, column):
    p = g["players"][idx]
    p["tableau"].append({"card": cid, "column": column})
    size = len(p["tableau"])
    if size in UNLOCK_AT and p["padlocks"]:
        p["padlocks"] -= 1
        _event(g, f"🔓 {p['name']} removes a Padlock "
                  f"({size} cards) — extra rune space!")
    if size in BONUS_AT and g["bonus_supply"]:
        g["step"] = "bonus"
        _event(g, f"🎁 {p['name']} reached {size} cards — "
                  "take a Bonus Ingredient token!")
    if size >= TRIGGER_CARDS and not g["end_triggered"]:
        g["end_triggered"] = True
        n = len(g["players"])
        remaining = (g["ancestor"] - 1 - idx) % n
        g["turns_left"] = remaining + n
        _event(g, f"🧙 {p['name']} played their 11th card — "
                  "finish the round, then one final turn each!")


def apply_action(g, actor_idx, choice, rng=None):
    rng = rng or random
    if g["phase"] != "play":
        return "Game is not running."
    if actor_idx != g["current"]:
        return "Not your turn."
    p = g["players"][actor_idx]
    legal = {o["id"] for o in pending_options(g) if o["enabled"]}
    if choice not in legal:
        return "That action is not available now."

    if g["step"] == "bonus":
        ing = choice[len("bonus_"):]
        g["bonus_supply"].remove(ing)
        p["bonus"].append(ing)
        _event(g, f"🎁 {p['name']} takes a bonus "
                  f"{EMOJI[ing]} {ing.title()}.")
        g["step"] = "actions"
        if g["actions_left"] <= 0:
            # The bonus interrupted the end of the turn: the
            # playing action already spent the last action.
            if len(p["hand"]) > HAND_LIMIT:
                g["step"] = "discard"
            else:
                _end_turn(g)
        return None

    if g["step"] == "discard":
        cid = int(choice[len("discard_"):])
        p["hand"].remove(cid)
        g["discards"][CARDS[cid]["side"]].append(cid)
        _event(g, f"🗑 {p['name']} discards {card_label(cid)} "
                  f"(hand limit {HAND_LIMIT}).")
        if len(p["hand"]) <= HAND_LIMIT:
            _end_turn(g)
        return None

    if choice.startswith("take_"):
        cid = int(choice[len("take_"):])
        side = CARDS[cid]["side"]
        slot = g["market"][side].index(cid)
        p["hand"].append(cid)
        g["market"][side][slot] = _draw(g, side, rng)
        _event(g, f"🃏 {p['name']} takes {card_label(cid)}.")
    elif choice.startswith("play_"):
        rest = choice[len("play_"):]
        if "_" in rest:
            cid_s, column = rest.split("_", 1)
        else:
            cid_s, column = rest, None
        cid = int(cid_s)
        cost = CARDS[cid]["cost"]
        assign = _pay_assignment(p, cost)
        for entry, slot in zip(cost, assign):
            face = "sun" if entry[0] == "S" else "moon"
            if entry[1] == "F":
                p["runes"][slot] = "moon" if face == "sun" else "sun"
            else:
                p["runes"][slot] = None
                g["reserve"][face] += 1
        p["hand"].remove(cid)
        column = column or CARDS[cid]["ingredient"]
        _event(g, f"🧪 {p['name']} plays {card_label(cid)}"
                  + (f" on {EMOJI[column]}" if column !=
                     CARDS[cid]["ingredient"] else "") + ".")
        g["actions_left"] -= 1
        _played_card(g, actor_idx, cid, column)
        if g["step"] == "bonus":
            return None   # bonus choice first; turn flow resumes
        if g["actions_left"] <= 0:
            if len(p["hand"]) > HAND_LIMIT:
                g["step"] = "discard"
            else:
                _end_turn(g)
        return None
    elif choice.startswith("runes_"):
        face = choice[len("runes_"):]
        taken = 0
        for s in range(_unlocked(p)):
            if p["runes"][s] is None and g["reserve"][face]:
                p["runes"][s] = face
                g["reserve"][face] -= 1
                taken += 1
        _event(g, f"{'☀️' if face == 'sun' else '🌙'} "
                  f"{p['name']} takes {taken} {face.title()} "
                  "rune(s) from the reserve.")
    elif choice.startswith("flip_"):
        face = choice[len("flip_"):]
        for s in range(_unlocked(p)):
            if p["runes"][s] is not None:
                p["runes"][s] = face
        _event(g, f"↩ {p['name']} flips all runes to "
                  f"{'☀️ Sun' if face == 'sun' else '🌙 Moon'}.")
    elif choice.startswith("sickle_"):
        side = choice[len("sickle_"):]
        p["sickles"] -= 1
        for cid in g["market"][side]:
            if cid is not None:
                g["discards"][side].append(cid)
        g["market"][side] = [_draw(g, side, rng)
                             for _ in range(4)]
        _event(g, f"🌾 {p['name']} discards a Sickle and "
                  f"refreshes the {side.title()} row.")
        return None       # free: no action spent
    elif choice == "pass":
        _event(g, f"⏭ {p['name']} passes an action.")
    _after_action(g, rng)
    return None


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🧙 <b>Carnuta lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Carnuta, add NPCs if you like, "
                "then ▶️ Start game — or open the Mini App below.")
    lines = [f"🧙 <b>Carnuta</b> — ☀️ reserve "
             f"{g['reserve']['sun']} · 🌙 reserve "
             f"{g['reserve']['moon']}"
             + (" · 🧙 final turns!" if g["end_triggered"] else "")]
    for side, emoji in (("day", "☀️"), ("night", "🌙")):
        row = ", ".join(card_label(c) for c in g["market"][side]
                        if c is not None) or "—"
        lines.append(f"{emoji} {row}")
    totals = scores(g)
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        runes = "".join("☀️" if r == "sun" else "🌙" if r else "·"
                        for r in p["runes"][:_unlocked(p)])
        runes += "🔒" * p["padlocks"]
        counts = ingredient_counts(p)
        potion = " ".join(f"{EMOJI[ing]}×{counts[ing]}"
                           for ing in INGREDIENTS if counts[ing])
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐ {totals[i]} · "
            f"🧪 {len(p['tableau'])}/11 · ✋ {len(p['hand'])} · "
            f"{runes} · 🌾 {p['sickles']}\n   {potion or '—'}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def _card_meta(cid):
    d = CARDS[cid]
    return {"id": cid, "ingredient": d["ingredient"],
            "value": d["value"], "cost": list(d["cost"]),
            "points": [[list(e[0]), e[1]]
                       if isinstance(e, tuple) else e
                       for e in d["points"]],
            "side": d["side"], "label": card_label(cid)}


def state_for_player(g, viewer_index):
    """Board JSON: only the viewer's hand card ids are sent;
    other players show hand counts, decks only counts, and
    pending options only to the actor."""
    totals = scores(g) if g["players"] else []
    actor = actor_index(g)
    players = []
    visible = set()
    for side in ("day", "night"):
        visible.update(c for c in g["market"][side]
                       if c is not None)
    for i, p in enumerate(g["players"]):
        visible.update(e["card"] for e in p["tableau"])
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "score": totals[i],
            "hand": list(p["hand"]) if i == viewer_index else [],
            "hand_count": len(p["hand"]),
            "tableau": [dict(e) for e in p["tableau"]],
            "runes": list(p["runes"]), "padlocks": p["padlocks"],
            "sickles": p["sickles"], "bonus": list(p["bonus"]),
            "counts": ingredient_counts(p),
            "score_by": score_by_ingredient(p),
        })
    if viewer_index is not None \
            and 0 <= viewer_index < len(g["players"]):
        visible.update(g["players"][viewer_index]["hand"])
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "step": g["step"], "current": g["current"],
        "actor": actor, "ancestor": g["ancestor"],
        "me": viewer_index, "max_players": MAX_PLAYERS,
        "actions_left": g["actions_left"],
        "market": {s: list(g["market"][s])
                   for s in ("day", "night")},
        "deck_counts": {s: len(g["decks"][s])
                        for s in ("day", "night")},
        "discard_counts": {s: len(g["discards"][s])
                           for s in ("day", "night")},
        "reserve": dict(g["reserve"]),
        "bonus_supply": list(g["bonus_supply"]),
        "end_triggered": g["end_triggered"],
        "turns_left": g["turns_left"],
        "players": players,
        "cards": {str(c): _card_meta(c) for c in visible},
        "pending_options": pending_options(g)
        if viewer_index == actor else [],
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC
def _hand_potential(g, idx, cid):
    """Rough value of holding a card: points it would score now
    plus a synergy nudge for ingredients already in the potion."""
    p = g["players"][idx]
    counts = ingredient_counts(p)
    ing = CARDS[cid]["ingredient"]
    if ing == "salt":
        best = max((card_points(e["card"],
                                {**counts,
                                 e["column"]:
                                 counts[e["column"]] + 1})
                    - card_points(e["card"], counts)
                    for e in p["tableau"]), default=0)
        return 1.0 + best
    hypo = dict(counts)
    hypo[ing] += CARDS[cid]["value"]
    gain = card_points(cid, hypo)
    # Existing cards that score off this ingredient gain too.
    for e in p["tableau"]:
        gain += card_points(e["card"], hypo) \
            - card_points(e["card"], counts)
    return 0.6 + gain + 0.25 * counts[ing] \
        + (0.8 if CARDS[cid]["value"] == 2 else 0)


def _state_value(g, idx):
    p = g["players"][idx]
    value = score(g, idx) * 1.0 + len(p["tableau"]) * 0.7
    value += sum(sorted((_hand_potential(g, idx, c)
                         for c in p["hand"]), reverse=True)[:3]) \
        * 0.45
    runes = [r for r in p["runes"][:_unlocked(p)] if r]
    value += len(runes) * 0.22
    # Playable hand cards are worth having the runes for.
    value += sum(0.35 for c in p["hand"] if can_pay(p, c))
    value += p["sickles"] * 0.15 - p["padlocks"] * 0.2
    return value


def _npc_choose(g, rng):
    idx = actor_index(g)
    opts = [o["id"] for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    if g["step"] == "discard":
        p = g["players"][idx]
        return "discard_" + str(min(
            p["hand"], key=lambda c: _hand_potential(g, idx, c)))
    best, best_value = None, None
    for oid in opts:
        if oid.startswith("sickle_"):
            continue      # NPCs keep it simple; rows are fine
        sim = copy.deepcopy(g)
        # Deterministic refill in simulation is fine.
        if apply_action(sim, idx, oid, rng=random.Random(0)):
            continue
        value = _state_value(sim, idx)
        if oid.startswith("take_"):
            value += 0.05
        if oid == "pass":
            value -= 1.0
        value += rng.random() * 0.02
        if best_value is None or value > best_value:
            best, best_value = oid, value
    return best or opts[0]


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
        if guard > 10000:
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
    "🧙 <b>Carnuta</b> (2-4 players) — brew the best potion "
    "for the druidic ritual: play ingredient cards whose points "
    "grow with the ingredients in your potion.\n"
    "• Setup: a starting card in front of you (counter on 1), "
    "4 runes on your board (2 ☀️ Sun, 2 🌙 Moon; the last two "
    "spaces are 🔒 Padlocked), 2 🌾 Sickles. Centre: 4 Day + "
    "4 Night cards face up, a rune reserve, 8 bonus tokens.\n"
    "• Your turn: <b>2 actions</b> (same or different) — "
    "<b>Take a Card</b> from the centre (replaced at once; "
    "hand limit 3 at end of turn), <b>Play a Card</b> paying "
    "its rune cost (↩ flip the shown rune, ✕ return it to the "
    "reserve), <b>Take Runes</b> (fill empty spaces with Suns "
    "only or Moons only), or <b>Flip Runes</b> (all to ☀️ or "
    "all to 🌙). Discarding a 🌾 Sickle is free: refresh the "
    "whole Day or Night row.\n"
    "• Each card played moves your counter: at <b>4 and 8</b> "
    "cards remove a 🔒 Padlock (extra rune space); at <b>6 and "
    "10</b> take a 🎁 Bonus Ingredient token (+1 ingredient). "
    "Double cards count as 2 ingredients; 🧂 Salt is wild — "
    "stack it on a column you already have.\n"
    "• Playing your <b>11th card</b> triggers the end: finish "
    "the round, then everyone takes one final turn. Cards "
    "score as printed (flat ⭐, ⭐ per ingredient, ⭐ per set); "
    "ties go to the best single ingredient, then are shared.\n"
    "Commands: /carnuta /carnuta_join /carnuta_join_npc "
    "/carnuta_start /carnuta_act &lt;action&gt; /carnuta_cancel "
    "/carnuta_rules /carnuta_rematch — or tap the cards, runes "
    "and tokens in the Mini App."
)
