"""Pixies engine (FB-0338).

Pure, serialisable-dict engine for Pixies (Johannes Goupy, Bombyx
2024) with the Flower Power and Piccoli Giganti / Little Giants
expansions, following the official rulebook
(assets/pixies/rulebook.pdf, fetched via the feedback bot) and the
Board Game Arena implementation (release 261007-0758, table
966640618; client JS/CSS + sprites in sources/pixies/bga/).

2-5 players (2-6 with either expansion), 3 rounds.  Each round the
first player reveals as many cards as there are players (4 cards in
a 2-player game, each player picking twice); in turn order each
player takes one revealed card and places it in their 3x3 area:
in the space matching its number, face up (on top of a facedown
card there it is "validated"); if they already have an unvalidated
faceup card of that number they choose which of the two stays face
up, the other going facedown underneath; if that number is already
validated the new card goes facedown on any empty space.  Whoever
chose last starts the next turn.  The round ends once someone has
filled all 9 spaces and everyone has placed the same number of
cards.  Scoring: validated cards score their number; each spiral
+1, each cross -1, special cards 1 spiral per faceup card of the
indicated colour; the largest orthogonally-connected colour zone
(at least 2 cards) scores 2/3/4 points per card in rounds 1/2/3.
Multicolour cards count as every colour.  Highest total after
3 rounds wins; ties are shared.

Flower Power adds 14 bicolour cards (they count as both colours),
cross-per-colour cards and spiral-per-facedown cards, and each
uncovered facedown card scores 5 points.  Little Giants adds 14
Giant cards that sit above a column (arrow down) or left of a row
(arrow right), at most one per row/column (a fourth Giant of the
same direction goes facedown on an empty space); they count for
colour zones and special cards and add a row/column bonus
(validated / no-spiral / indicated-colour / cancel-crosses /
not-validated, exactly as in BGA's getEffect texts).

Card data is exact, read off the BGA sprite sheets card by card
(70 base = 6 multicolour + 16 per colour; 14 + 14 expansion).
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 6          # 5 in the base game; see max_players()
BASE_MAX_PLAYERS = 5
ROUNDS = 3
ZONE_POINTS = (2, 3, 4)  # per zone card, by round

# BGA colour ids: 0 multicolour, 1 blue, 2 green, 3 yellow, 4 red.
COLORS = ("multi", "blue", "green", "yellow", "red")
COLOR_EMOJI = {"multi": "🌈", "blue": "🔵", "green": "🟢",
               "yellow": "🟡", "red": "🔴"}

# Base cards per colour sheet (BGA cards<colour>.jpg, index 1..16):
# (number, spirals, crosses); spirals -1 = 1 per faceup card of
# this card's colour (the "special" cards).
_BASE = {
    0: [(2, 0, 0), (3, 0, 0), (4, 0, 0),
        (6, 0, 1), (7, 0, 1), (8, 0, 1)],
    1: [(1, 6, 0), (2, 4, 0), (3, 3, 0), (3, 1, 0), (4, 1, 0),
        (4, -1, 0), (4, 0, 0), (5, 0, 0), (5, 0, 2), (5, -1, 0),
        (6, 1, 0), (6, 0, 1), (7, 0, 3), (8, 0, 3), (9, 0, 6),
        (9, 0, 1)],
    2: [(1, 5, 0), (2, 3, 0), (3, 2, 0), (3, -1, 0), (4, 4, 0),
        (4, 0, 1), (5, 0, 0), (5, 0, 1), (5, -1, 0), (6, 0, 4),
        (6, 0, 1), (6, 1, 0), (7, 0, 2), (7, 0, 0), (8, 0, 2),
        (9, 0, 4)],
    3: [(1, 4, 0), (2, 2, 0), (2, -1, 0), (3, 5, 0), (3, 0, 0),
        (4, 3, 0), (4, 0, 1), (5, 0, 2), (5, 0, 0), (5, -1, 0),
        (6, 0, 3), (6, 0, 0), (7, 0, 5), (7, 1, 0), (8, 0, 1),
        (9, 0, 2)],
    4: [(1, 3, 0), (1, -1, 0), (2, 5, 0), (3, 4, 0), (4, 2, 0),
        (4, 0, 0), (5, 0, 1), (5, -1, 0), (5, 0, 0), (6, 0, 2),
        (6, 0, 0), (7, 0, 4), (7, 0, 1), (8, 0, 5), (8, 0, 0),
        (9, 0, 0)],
}

# Flower Power, sprite order 0..13:
# (number, (colour, colour), spirals, crosses,
#  spirals per uncovered facedown card, cross-per-colour or None)
_FLOWER = [
    (1, (2, 3), 0, 0, 3, None), (2, (4, 1), 0, 1, 3, None),
    (5, (4, 2), 0, 1, 2, None), (5, (1, 3), 0, 0, 2, None),
    (8, (1, 2), 0, 1, 1, None), (9, (3, 4), 0, 2, 1, None),
    (1, (1, 3), 6, 0, 0, 4), (2, (2, 1), 6, 0, 0, 3),
    (3, (4, 2), 5, 0, 0, 1), (4, (4, 3), 4, 0, 0, 2),
    (6, (4, 2), 3, 0, 0, 3), (7, (1, 4), 2, 0, 0, 2),
    (8, (3, 1), 1, 0, 0, 4), (9, (2, 3), 0, 0, 0, 1),
]

# Little Giants, sprite order 0..13 (BGA index 101..114):
# (direction, colour, effect, value).  Effects, per BGA getEffect:
# validated = value spirals per validated card in its column;
# no_spiral = value per faceup card in its column with no spirals;
# colour = value per faceup card of its colour in its row, itself
# included; cancel = cancels all crosses in its row;
# not_validated = value per faceup not-validated card in its
# row/column.
_GIANTS = [
    ("col", 2, "validated", 3), ("col", 2, "no_spiral", 4),
    ("col", 3, "validated", 3), ("col", 1, "validated", 3),
    ("col", 4, "validated", 3), ("col", 4, "no_spiral", 4),
    ("col", 0, "not_validated", 3),
    ("row", 3, "colour", 2), ("row", 3, "cancel", 0),
    ("row", 1, "colour", 2), ("row", 1, "cancel", 0),
    ("row", 4, "colour", 2), ("row", 2, "colour", 2),
    ("row", 0, "not_validated", 2),
]


def _build_cards():
    """id -> card dict.  Base ids 1..70 in sheet order, Flower
    Power 101..114, Little Giants 201..214.  `sheet`/`pos` locate
    the face on the BGA sprite sheets for the Mini App."""
    cards = {}
    cid = 0
    for colour in range(5):
        for pos, (num, spirals, crosses) in enumerate(_BASE[colour]):
            cid += 1
            cards[cid] = {
                "id": cid, "kind": "base", "number": num,
                "colors": [colour], "spirals": max(spirals, 0),
                "spiral_per": colour if spirals < 0 else None,
                "crosses": crosses, "cross_per": None,
                "facedown_spirals": 0, "giant": None,
                "sheet": f"cards{colour}", "pos": pos,
                "sheet_size": len(_BASE[colour]),
            }
    for pos, (num, cols, spirals, crosses, fd, cross_per) \
            in enumerate(_FLOWER):
        cid = 101 + pos
        cards[cid] = {
            "id": cid, "kind": "flower", "number": num,
            "colors": list(cols), "spirals": spirals,
            "spiral_per": None, "crosses": crosses,
            "cross_per": cross_per, "facedown_spirals": fd,
            "giant": None, "sheet": "flower", "pos": pos,
            "sheet_size": 14,
        }
    for pos, (direction, colour, effect, value) \
            in enumerate(_GIANTS):
        cid = 201 + pos
        cards[cid] = {
            "id": cid, "kind": "giant", "number": None,
            "colors": [colour], "spirals": 0, "spiral_per": None,
            "crosses": 0, "cross_per": None, "facedown_spirals": 0,
            "giant": {"direction": direction, "effect": effect,
                      "value": value},
            "sheet": "giants", "pos": pos, "sheet_size": 14,
        }
    return cards


CARDS = _build_cards()


def card_colors(cid):
    """Colour ids a card counts as (multicolour = all four)."""
    cols = CARDS[cid]["colors"]
    return [1, 2, 3, 4] if cols == [0] else list(cols)


def card_label(cid):
    d = CARDS[cid]
    cols = "".join(COLOR_EMOJI[COLORS[c]] for c in d["colors"])
    if d["kind"] == "giant":
        g = d["giant"]
        arrow = "⬇️" if g["direction"] == "col" else "➡️"
        return f"🧌{cols}{arrow}{g['effect']}"
    bits = [f"{d['number']}{cols}"]
    if d["spirals"]:
        bits.append("🌀" * d["spirals"])
    if d["spiral_per"] is not None:
        bits.append(f"🌀/{COLOR_EMOJI[COLORS[d['spiral_per']]]}")
    if d["facedown_spirals"]:
        bits.append(f"{'🌀' * d['facedown_spirals']}/🂠")
    if d["crosses"]:
        bits.append("✕" * d["crosses"])
    if d["cross_per"] is not None:
        bits.append(f"✕/{COLOR_EMOJI[COLORS[d['cross_per']]]}")
    return "".join(bits)


def _empty_grid():
    return [{"up": None, "under": None} for _ in range(9)]


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "grid": _empty_grid(),
            "giants": {"col": [None] * 3, "row": [None] * 3},
            "round_scores": [], "total": 0}


def new_game(chat_id, creator_id, creator_name, rng=None,
             flower_power=False, little_giants=False):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "round": 0,
            "players": [new_player(creator_id, creator_name)],
            "flower_power": bool(flower_power),
            "little_giants": bool(little_giants),
            "deck": [], "display": [], "discard": [],
            "queue": [], "current": None, "first": 0,
            "last_picker": None, "picks": [],
            "last_round": None, "winners": [], "winner": None,
            "events": []}


def max_players(g):
    return MAX_PLAYERS if (g.get("flower_power")
                           or g.get("little_giants")) \
        else BASE_MAX_PLAYERS


def toggle_option(g, key):
    """Lobby toggle for 'flower_power' / 'little_giants'."""
    if g["phase"] != "lobby":
        return "Expansions can only be toggled in the lobby."
    if key not in ("flower_power", "little_giants"):
        return "Unknown option."
    g[key] = not g.get(key)
    if len(g["players"]) > max_players(g):
        g[key] = not g[key]
        return (f"Too many players to turn that off "
                f"(base game is 2-{BASE_MAX_PLAYERS}).")
    label = "🌸 Flower Power" if key == "flower_power" \
        else "🧌 Piccoli Giganti (Little Giants)"
    _event(g, f"{label} {'ON' if g[key] else 'OFF'} "
              f"(2-{max_players(g)} players).")
    return None


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def _deck_ids(g):
    ids = [c for c, d in CARDS.items() if d["kind"] == "base"]
    if g.get("flower_power"):
        ids += [c for c, d in CARDS.items() if d["kind"] == "flower"]
    if g.get("little_giants"):
        ids += [c for c, d in CARDS.items() if d["kind"] == "giant"]
    return ids


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= max_players(g):
        return f"Pixies needs 2-{max_players(g)} players."
    rng = rng or random
    for p in g["players"]:
        p["round_scores"] = []
        p["total"] = 0
    g["round"] = 0
    g["first"] = rng.randrange(n)
    g["last_round"] = None
    g["winners"] = []
    g["winner"] = None
    g["phase"] = "play"
    _start_round(g, rng)
    _event(g, "🧚 Pixies started — "
              f"{g['players'][g['first']]['name']} reveals first!")
    return None


def _start_round(g, rng):
    g["round"] += 1
    deck = _deck_ids(g)
    rng.shuffle(deck)
    g["deck"] = deck
    g["discard"] = []
    g["display"] = []
    g["queue"] = []
    g["picks"] = [0] * len(g["players"])
    for p in g["players"]:
        p["grid"] = _empty_grid()
        p["giants"] = {"col": [None] * 3, "row": [None] * 3}
    _reveal(g, rng)


def _reveal(g, rng):
    """Reveal one card per player (4 at 2 players) and queue the
    pickers in turn order from the first player."""
    n = len(g["players"])
    want = 4 if n == 2 else n
    while len(g["display"]) < want:
        if not g["deck"]:
            if not g["discard"]:
                break
            g["deck"] = g["discard"]
            g["discard"] = []
            rng.shuffle(g["deck"])
        g["display"].append(g["deck"].pop())
    g["queue"] = [(g["first"] + i) % n
                  for i in range(len(g["display"]))]
    _advance(g, rng)


def _grid_full(p):
    return all(s["up"] is not None or s["under"] is not None
               for s in p["grid"])


def _advance(g, rng):
    """Move to the next picker who can still place a card,
    revealing a new display or scoring the round as needed."""
    while g["phase"] == "play":
        # Round end: someone full and everyone has placed at
        # least as many cards as the player who filled up
        # (rulebook 2-player example: the other player places
        # one more card, then the round ends with cards left).
        full = [g["picks"][i] for i, p in enumerate(g["players"])
                if _grid_full(p)]
        if full and min(full) and all(n >= min(full)
                                      for n in g["picks"]):
            _score_round(g, rng)
            return
        while g["queue"] and _grid_full(g["players"][g["queue"][0]]):
            g["queue"].pop(0)
        if g["queue"] and g["display"]:
            g["current"] = g["queue"][0]
            return
        # Display exhausted: leftovers (2-player end) discarded.
        g["discard"].extend(g["display"])
        g["display"] = []
        if any(_grid_full(p) for p in g["players"]):
            _score_round(g, rng)
            return
        if g["last_picker"] is not None:
            g["first"] = g["last_picker"]
        if not g["deck"] and not g["discard"]:
            _score_round(g, rng)
            return
        _reveal(g, rng)
        return



def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ---------------------------------------------------------------- scoring
def _faceup(p):
    """(row, col, cid) for every faceup card, Giants included at
    row -1 (above a column) / col -1 (left of a row)."""
    out = []
    for i, s in enumerate(p["grid"]):
        if s["up"] is not None:
            out.append((i // 3, i % 3, s["up"]))
    for c, cid in enumerate(p["giants"]["col"]):
        if cid is not None:
            out.append((-1, c, cid))
    for r, cid in enumerate(p["giants"]["row"]):
        if cid is not None:
            out.append((r, -1, cid))
    return out


def _largest_zone(p):
    """(size, colour) of the largest orthogonal same-colour zone
    of faceup cards; zones need at least 2 cards."""
    faceup = _faceup(p)
    best = (0, None)
    for colour in (1, 2, 3, 4):
        cells = {(r, c) for r, c, cid in faceup
                 if colour in card_colors(cid)}
        seen = set()
        for cell in cells:
            if cell in seen:
                continue
            stack, comp = [cell], set()
            while stack:
                cur = stack.pop()
                if cur in comp or cur not in cells:
                    continue
                comp.add(cur)
                r, c = cur
                stack += [(r + 1, c), (r - 1, c), (r, c + 1),
                          (r, c - 1)]
            seen |= comp
            if len(comp) >= 2 and len(comp) > best[0]:
                best = (len(comp), colour)
    return best


def score_breakdown(g, idx):
    """Round score of one player as a breakdown dict (also used
    live as the running estimate in the Mini App)."""
    p = g["players"][idx]
    faceup = _faceup(p)
    colour_count = {c: sum(1 for _, _, cid in faceup
                           if c in card_colors(cid))
                    for c in (1, 2, 3, 4)}
    uncovered = sum(1 for s in p["grid"]
                    if s["up"] is None and s["under"] is not None)
    validated = sum(CARDS[s["up"]]["number"] for s in p["grid"]
                    if s["up"] is not None
                    and s["under"] is not None)
    # Rows whose crosses a Giant cancels.
    cancel_rows = {r for r, cid in enumerate(p["giants"]["row"])
                   if cid is not None
                   and CARDS[cid]["giant"]["effect"] == "cancel"}
    spirals = crosses = 0
    for r, c, cid in faceup:
        d = CARDS[cid]
        spirals += d["spirals"]
        if d["spiral_per"] is not None:
            spirals += colour_count[d["spiral_per"]]
        spirals += d["facedown_spirals"] * uncovered
        card_crosses = d["crosses"]
        if d["cross_per"] is not None:
            card_crosses += colour_count[d["cross_per"]]
        if r not in cancel_rows:
            crosses += card_crosses
    giant_points = 0
    for direction in ("col", "row"):
        for line, cid in enumerate(p["giants"][direction]):
            if cid is None:
                continue
            eff = CARDS[cid]["giant"]
            slots = [p["grid"][line * 3 + k] if direction == "row"
                     else p["grid"][k * 3 + line] for k in range(3)]
            if eff["effect"] == "validated":
                giant_points += eff["value"] * sum(
                    1 for s in slots if s["up"] is not None
                    and s["under"] is not None)
            elif eff["effect"] == "no_spiral":
                giant_points += eff["value"] * sum(
                    1 for s in slots if s["up"] is not None
                    and not CARDS[s["up"]]["spirals"]
                    and CARDS[s["up"]]["spiral_per"] is None
                    and not CARDS[s["up"]]["facedown_spirals"])
            elif eff["effect"] == "colour":
                colour = CARDS[cid]["colors"][0]
                giant_points += eff["value"] * (1 + sum(
                    1 for s in slots if s["up"] is not None
                    and colour in card_colors(s["up"])))
            elif eff["effect"] == "not_validated":
                giant_points += eff["value"] * sum(
                    1 for s in slots if s["up"] is not None
                    and s["under"] is None)
    zone_size, zone_colour = _largest_zone(p)
    zone = zone_size * ZONE_POINTS[min(g["round"], ROUNDS) - 1] \
        if g["round"] else 0
    facedown = 5 * uncovered if g.get("flower_power") else 0
    total = validated + spirals - crosses + zone + facedown \
        + giant_points
    return {"validated": validated, "spirals": spirals,
            "crosses": crosses, "zone": zone,
            "zone_size": zone_size, "zone_colour": zone_colour,
            "facedown": facedown, "giants": giant_points,
            "total": total}


def scores(g):
    return [p["total"] for p in g["players"]]


def _score_round(g, rng):
    breakdowns = [score_breakdown(g, i)
                  for i in range(len(g["players"]))]
    for p, b in zip(g["players"], breakdowns):
        p["round_scores"].append(b["total"])
        p["total"] += b["total"]
    g["last_round"] = {"round": g["round"],
                       "breakdowns": breakdowns}
    _event(g, f"🧚 Round {g['round']} scored: " + ", ".join(
        f"{p['name']} {b['total']}⭐ (validated {b['validated']}, "
        f"🌀{b['spirals']} ✕{b['crosses']}, zone {b['zone']}"
        + (f", 🂠{b['facedown']}" if b["facedown"] else "")
        + (f", 🧌{b['giants']}" if b["giants"] else "") + ")"
        for p, b in zip(g["players"], breakdowns)) + ".")
    g["display"] = []
    g["queue"] = []
    g["current"] = None
    if g["round"] >= ROUNDS:
        g["phase"] = "game_end"
        best = max(scores(g))
        g["winners"] = [p["name"] for p in g["players"]
                        if p["total"] == best]
        g["winner"] = g["winners"][0] if g["winners"] else None
        _event(g, "🏆 Game over — " + ", ".join(
            f"{p['name']} {p['total']}⭐" for p in g["players"])
            + f". Winner: {', '.join(g['winners'])}!")
        return
    if g["last_picker"] is not None:
        g["first"] = g["last_picker"]
    _start_round(g, rng)
    _event(g, f"🧚 Round {g['round']} — "
              f"{g['players'][g['first']]['name']} reveals first.")


# ---------------------------------------------------------------- actions
def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


def pending_options(g):
    idx = actor_index(g)
    if idx is None:
        return []
    p = g["players"][idx]
    opts = []
    for cid in g["display"]:
        d = CARDS[cid]
        label = card_label(cid)
        if d["kind"] == "giant":
            direction = d["giant"]["direction"]
            free = [i for i, x in enumerate(p["giants"][direction])
                    if x is None]
            if free:
                for i in free:
                    where = f"column {i + 1}" if direction == "col" \
                        else f"row {i + 1}"
                    opts.append(_opt(f"take_{cid}_{direction}{i}",
                                     f"🧌 Take {label} → {where}"))
                continue
            # Fourth Giant of a direction: facedown on a space.
            opts += _facedown_options(p, cid, label)
            continue
        slot = p["grid"][d["number"] - 1]
        if slot["up"] is None:
            opts.append(_opt(f"take_{cid}",
                             f"🧚 Take {label} → space "
                             f"{d['number']}"))
        elif slot["under"] is None:
            opts.append(_opt(
                f"take_{cid}_new",
                f"🧚 Take {label}, keep it face up "
                f"(old {card_label(slot['up'])} goes under)"))
            opts.append(_opt(
                f"take_{cid}_old",
                f"🧚 Take {label} facedown under "
                f"{card_label(slot['up'])}"))
        else:
            opts += _facedown_options(p, cid, label)
    return opts


def _facedown_options(p, cid, label):
    empty = [i for i, s in enumerate(p["grid"])
             if s["up"] is None and s["under"] is None]
    if not empty:
        return [_opt(f"take_{cid}_discard",
                     f"🗑 Take {label} and discard it")]
    return [_opt(f"take_{cid}_down{i}",
                 f"🂠 Take {label} facedown → space {i + 1}")
            for i in empty]


def apply_action(g, actor_idx, choice, rng=None):
    rng = rng or random
    if g["phase"] != "play":
        return "Game is not running."
    if actor_idx != g["current"]:
        return "Not your turn."
    legal = {o["id"] for o in pending_options(g) if o["enabled"]}
    if choice not in legal:
        return "That action is not available now."
    parts = choice.split("_")
    cid = int(parts[1])
    variant = parts[2] if len(parts) > 2 else None
    p = g["players"][actor_idx]
    d = CARDS[cid]
    g["display"].remove(cid)
    g["queue"].pop(0)
    g["picks"][actor_idx] += 1
    g["last_picker"] = actor_idx
    if variant is None:
        slot = p["grid"][d["number"] - 1]
        validated = slot["under"] is not None
        slot["up"] = cid
        _event(g, f"🧚 {p['name']} takes {card_label(cid)} → "
                  f"space {d['number']}"
                  + (" (validated!)" if validated else "") + ".")
    elif variant == "new":
        slot = p["grid"][d["number"] - 1]
        slot["under"] = slot["up"]
        slot["up"] = cid
        _event(g, f"🧚 {p['name']} takes {card_label(cid)}, "
                  f"keeps it face up — validated!")
    elif variant == "old":
        slot = p["grid"][d["number"] - 1]
        slot["under"] = cid
        _event(g, f"🧚 {p['name']} puts {card_label(cid)} "
                  f"facedown under {card_label(slot['up'])} — "
                  "validated!")
    elif variant.startswith("down"):
        i = int(variant[4:])
        p["grid"][i]["under"] = cid
        _event(g, f"🂠 {p['name']} places {card_label(cid)} "
                  f"facedown on space {i + 1}.")
    elif variant.startswith("col") or variant.startswith("row"):
        direction, i = variant[:3], int(variant[3:])
        p["giants"][direction][i] = cid
        where = f"column {i + 1}" if direction == "col" \
            else f"row {i + 1}"
        _event(g, f"🧌 {p['name']} places Giant "
                  f"{card_label(cid)} on {where}.")
    elif variant == "discard":
        g["discard"].append(cid)
        _event(g, f"🗑 {p['name']} discards {card_label(cid)}.")
    _advance(g, rng)
    return None


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        opts = []
        if g.get("flower_power"):
            opts.append("🌸 Flower Power")
        if g.get("little_giants"):
            opts.append("🧌 Piccoli Giganti")
        return (f"🧚 <b>Pixies lobby</b> "
                f"({len(g['players'])}/{max_players(g)})\n"
                f"Players: {names}\n"
                + (f"Expansions: {', '.join(opts)}\n" if opts else "")
                + "Tap 🙋 Join Pixies, toggle expansions, add NPCs "
                  "if you like, then ▶️ Start game — or open the "
                  "Mini App below.")
    lines = [f"🧚 <b>Pixies</b> — round {g['round']}/{ROUNDS} · "
             f"🂠 deck {len(g['deck'])}"
             + (" · 🌸" if g.get("flower_power") else "")
             + (" · 🧌" if g.get("little_giants") else "")]
    if g["display"]:
        lines.append("Revealed: " + ", ".join(
            card_label(c) for c in g["display"]))
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        cells = []
        for s in p["grid"]:
            if s["up"] is not None:
                cells.append(card_label(s["up"])
                             + ("✓" if s["under"] is not None
                                else ""))
            elif s["under"] is not None:
                cells.append("🂠")
            else:
                cells.append("·")
        rows = [" | ".join(cells[r * 3:r * 3 + 3])
                for r in range(3)]
        giants = [card_label(c) for c in
                  p["giants"]["col"] + p["giants"]["row"]
                  if c is not None]
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐ {p['total']}"
            + (f" ({'+'.join(map(str, p['round_scores']))})"
               if p["round_scores"] else "")
            + (f" · 🧌 {' '.join(giants)}" if giants else "")
            + "\n   " + "\n   ".join(rows))
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def _card_meta(cid):
    d = CARDS[cid]
    return {"id": cid, "kind": d["kind"], "number": d["number"],
            "colors": list(d["colors"]), "spirals": d["spirals"],
            "spiral_per": d["spiral_per"], "crosses": d["crosses"],
            "cross_per": d["cross_per"],
            "facedown_spirals": d["facedown_spirals"],
            "giant": dict(d["giant"]) if d["giant"] else None,
            "sheet": d["sheet"], "pos": d["pos"],
            "sheet_size": d["sheet_size"],
            "label": card_label(cid)}


def state_for_player(g, viewer_index):
    """Board JSON: everything is public except the deck order."""
    actor = actor_index(g)
    visible = set(g["display"])
    players = []
    for i, p in enumerate(g["players"]):
        for s in p["grid"]:
            if s["up"] is not None:
                visible.add(s["up"])
        visible.update(c for c in p["giants"]["col"]
                       + p["giants"]["row"] if c is not None)
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "total": p["total"],
            "round_scores": list(p["round_scores"]),
            "grid": [{"up": s["up"],
                      "under": s["under"] if i == viewer_index
                      else (-1 if s["under"] is not None else None)}
                     for s in p["grid"]],
            "giants": {k: list(v) for k, v in p["giants"].items()},
            "breakdown": score_breakdown(g, i)
            if g["phase"] != "lobby" else None,
        })
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "round": g["round"], "rounds": ROUNDS,
        "flower_power": bool(g.get("flower_power")),
        "little_giants": bool(g.get("little_giants")),
        "current": g["current"], "actor": actor,
        "first": g["first"], "me": viewer_index,
        "max_players": max_players(g),
        "display": list(g["display"]),
        "deck_count": len(g["deck"]),
        "players": players,
        "cards": {str(c): _card_meta(c) for c in visible},
        "pending_options": pending_options(g)
        if viewer_index == actor else [],
        "last_round": g.get("last_round"),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC
def _npc_choose(g, rng):
    idx = actor_index(g)
    opts = [o["id"] for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    best, best_value = None, None
    for oid in opts:
        sim = copy.deepcopy(g)
        if apply_action(sim, idx, oid, rng=random.Random(0)):
            continue
        p = sim["players"][idx]
        filled = sum(1 for s in p["grid"]
                      if s["up"] is not None
                      or s["under"] is not None)
        # If the pick ended the round, the banked total already
        # includes it; otherwise use the live round estimate.
        if sim["round"] != g["round"] \
                or sim["phase"] == "game_end":
            value = p["total"] * 1.0
        else:
            value = p["total"] + score_breakdown(sim, idx)["total"]
        value += filled * 0.35 + rng.random() * 0.05
        if best_value is None or value > best_value:
            best, best_value = oid, value
    return best or opts[0]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC pick until a human must act or
    the game ends.  on_step (replay ticks) is called once before
    the first NPC pick, then after each pick."""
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
    "🧚 <b>Pixies</b> (2-5 players, 2-6 with an expansion; "
    "3 rounds) — fill your 3x3 area with little creatures and "
    "score the most points.\n"
    "• Each turn the first player reveals as many cards as there "
    "are players (4 cards at 2 players — everyone picks twice). "
    "In turn order, take one revealed card and place it in the "
    "space matching its number, face up. Whoever chose last "
    "starts the next turn.\n"
    "• Already have an unvalidated faceup card of that number? "
    "Choose which of the two stays face up — the other goes "
    "facedown underneath, and the faceup card is "
    "<b>validated</b>. Number already validated? The new card "
    "goes facedown on any empty space (a later faceup card on "
    "top of it is validated at once).\n"
    "• The round ends when someone has filled all 9 spaces "
    "(faceup or facedown) and everyone has placed the same "
    "number of cards. Scoring: validated cards score their "
    "number; each 🌀 spiral +1, each ✕ cross -1, special cards "
    "1 spiral per faceup card of the indicated colour; your "
    "largest connected colour zone (2+ cards, no diagonals) "
    "scores 2/3/4 points per card in rounds 1/2/3. 🌈 "
    "Multicolour cards count as every colour.\n"
    "• 🌸 <b>Flower Power</b>: 14 bicolour cards (count as both "
    "colours), ✕-per-colour and 🌀-per-facedown cards; each "
    "uncovered facedown card scores 5 points.\n"
    "• 🧌 <b>Piccoli Giganti (Little Giants)</b>: 14 Giants sit "
    "above a column ⬇️ or left of a row ➡️ (one per row/column; "
    "a fourth of a direction goes facedown) and bonus that "
    "line — validated cards, no-spiral cards, a colour, "
    "cancelling crosses, or not-validated cards. They count "
    "for colour zones and special cards.\n"
    "Commands: /pixies /pixies_join /pixies_join_npc "
    "/pixies_start /pixies_act &lt;action&gt; /pixies_cancel "
    "/pixies_rules /pixies_rematch — or tap the revealed cards "
    "and your grid in the Mini App."
)
