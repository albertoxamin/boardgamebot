"""Coffee Rush engine (FB-0304/0305/0306).

Pure, serialisable-dict engine for Coffee Rush (Euijin Han, Korea
Boardgames, 2023), following the rulebook Annalisa attached
(assets/coffeerush/rulebook.pdf) and the BGA implementation
(table 966087061, release 250805-1212; art in sources/coffeerush/bga/).

2-4 players run cafés around a 4x4 ingredient board.  On your turn:
optionally discard 3 completed orders to activate an upgrade, move
your meeple 1-3 cells (Rush tokens buy extra steps) collecting the
ingredient of every cell entered, pour what you gained into your
3 cups (or empty cups), complete orders whose recipe exactly matches
a cup (Specialty Menu orders give a Rush token), then Too Many
Orders (the next two players draw as many new orders as you
completed) and the Flow of Time (your orders slide one tab down;
tab-4 orders become penalties and give Rush tokens).  The café
CLOSES when the order deck runs out or someone reaches 5 penalties;
finish the round so everyone has had equal turns, then score:
completed +1, activated upgrade +2, penalty -1 (ties: most
completed, then most Rush, then shared).

2-player changes (rulebook p.8): each player has 2 meeples (red /
blue) placed alternately starting with the non-starter, moves only
one of them per turn, Double Meeples also counts your own other
meeple, Too Many Orders gives cards only to the other player, and
the Flow of Time also adds 1 new order to your tab 1.

Order cards are ids 0-79 in BGA cards-sheet order (12 cols x 7 rows,
last column of rows 3-6 empty): id = row*12 + col.  Names, recipes
and Specialty flags were read off the sheet (recipe bands sampled
programmatically; 80 cards, 30 Specialty).

Interpretations (noted in README): the optional Ristretto/Espresso
starting-card variant is not used (BGA deals normally); completed
cards discarded to activate an upgrade no longer count at scoring
(they leave your board); upgrade activation may repeat at the start
of a turn while you can pay; setup ingredients go to cup 1 (and cup
2 for the second meeple in 2-player games); Rush tokens are limited
to the 15 in the box.
"""
import random
from collections import Counter

MIN_PLAYERS = 2
MAX_PLAYERS = 4
COLORS = ("red", "blue", "green", "yellow")
COLOR_EMOJI = {"red": "🟥", "blue": "🟦", "green": "🟩", "yellow": "🟨"}

INGREDIENTS = ("coffee", "milk", "steam", "ice", "water", "tea",
               "chocolate", "caramel")
ING_EMOJI = {"coffee": "☕", "milk": "🥛", "steam": "💨", "ice": "🧊",
             "water": "💧", "tea": "🍵", "chocolate": "🍫",
             "caramel": "🍮"}
# Index in the BGA bgres.png 3x3 ingredient sheet.
ING_ICON = {"caramel": 0, "milk": 1, "water": 2, "steam": 3, "tea": 4,
            "chocolate": 5, "coffee": 6, "ice": 7}
SUPPLY = {"coffee": 18, "milk": 12, "steam": 12, "ice": 12,
          "water": 12, "tea": 12, "chocolate": 12, "caramel": 12}
RUSH_SUPPLY = 15

# Ingredient board, rows top to bottom (cell = row*4 + col).
BOARD = (
    "ice", "caramel", "steam", "coffee",
    "coffee", "milk", "ice", "water",
    "tea", "steam", "milk", "coffee",
    "milk", "ice", "chocolate", "steam",
)
SPECIALTY_INGREDIENTS = ("caramel", "water", "tea", "chocolate")
CORNERS = (0, 3, 12, 15)
ORTH = {c: [n for n in range(16)
            if abs(c // 4 - n // 4) + abs(c % 4 - n % 4) == 1]
        for c in range(16)}
DIAG = {c: [n for n in range(16) if n != c
            and abs(c // 4 - n // 4) <= 1 and abs(c % 4 - n % 4) <= 1]
        for c in range(16)}

UPGRADES = ("double_meeples", "diagonal", "double_corners",
            "double_specialties")
UPGRADE_LABEL = {
    "double_meeples": "Double Meeples (×2 on cells with another meeple)",
    "diagonal": "Diagonal Movement",
    "double_corners": "Double Corners (×2 on the 4 corner cells)",
    "double_specialties": "Double Specialties (×2 on caramel / "
                          "chocolate / water / tea cells)",
}

# (name, specialty, recipe) in sheet order; ids skip the empty
# last-column cells of rows 3-6 (47, 59, 71, 83).
_C = "coffee"; _M = "milk"; _S = "steam"; _I = "ice"; _W = "water"
_T = "tea"; _H = "chocolate"; _A = "caramel"
_CARD_ROWS = (
    (("Ristretto", 0, (_C, _S)), ("Ristretto", 0, (_C, _S)),
     ("Espresso", 0, (_C, _S)), ("Espresso Doppio", 0, (_C, _C, _S)),
     ("Americano", 0, (_C, _W, _S)), ("Caffe Latte", 0, (_C, _M, _S)),
     ("Iced Mochaccino", 1, (_C, _H, _M, _I)),
     ("Iced Caramel Macchiato", 1, (_C, _A, _M, _I)),
     ("Einspänner", 0, (_C, _M, _S)), ("Iced Black Tea", 1, (_T, _W, _I)),
     ("Iced Milk Tea", 0, (_T, _M, _I)),
     ("Caramel Frappe", 1, (_C, _A, _M, _I))),
    (("Espresso", 0, (_C, _S)), ("Espresso Doppio", 0, (_C, _C, _S)),
     ("Espresso Doppio", 0, (_C, _C, _S)),
     ("Espresso Doppio", 0, (_C, _C, _S)),
     ("Americano", 0, (_C, _W, _S)), ("Iced Caffe Latte", 0, (_C, _M, _I)),
     ("Iced Mochaccino", 1, (_C, _H, _M, _I)),
     ("Iced Caramel Macchiato", 1, (_C, _A, _M, _I)),
     ("Einspänner", 0, (_C, _M, _S)), ("Iced Black Tea", 1, (_T, _W, _I)),
     ("Iced Milk Tea", 0, (_T, _M, _I)),
     ("Chocolate Shake", 0, (_H, _M, _I))),
    (("Americano", 0, (_C, _W, _S)), ("Iced Americano", 0, (_C, _W, _I)),
     ("Iced Americano", 0, (_C, _W, _I)),
     ("Iced Americano", 0, (_C, _W, _I)),
     ("Caffe Latte", 0, (_C, _M, _S)), ("Iced Caffe Latte", 0, (_C, _M, _I)),
     ("Caramel Macchiato", 1, (_C, _A, _M, _S)),
     ("Caramel Caffe Latte", 1, (_C, _A, _M, _S)),
     ("Iced Einspänner", 0, (_C, _M, _I)), ("Milk Tea", 0, (_T, _M, _S)),
     ("Cocoa", 0, (_H, _M, _S)), ("Chocolate Shake", 0, (_H, _M, _I))),
    (("Caffe Mocha", 1, (_C, _H, _M, _S)), ("Caffe Mocha", 1, (_C, _H, _M, _S)),
     ("Iced Caffe Mocha", 1, (_C, _H, _M, _I)),
     ("Iced Caffe Mocha", 1, (_C, _H, _M, _I)),
     ("Mochaccino", 1, (_C, _H, _M, _S)), ("Mochaccino", 1, (_C, _H, _M, _S)),
     ("Caramel Macchiato", 1, (_C, _A, _M, _S)),
     ("Caramel Caffe Latte", 1, (_C, _A, _M, _S)),
     ("Iced Einspänner", 0, (_C, _M, _I)), ("Milk Tea", 0, (_T, _M, _S)),
     ("Cocoa", 0, (_H, _M, _S))),
    (("Iced Caramel Caffe Latte", 1, (_C, _A, _M, _I)),
     ("Iced Caramel Caffe Latte", 1, (_C, _A, _M, _I)),
     ("Latte Macciato", 0, (_C, _M, _S)), ("Latte Macciato", 0, (_C, _M, _S)),
     ("Cold Brew", 0, (_C, _W, _I)), ("Cold Brew", 0, (_C, _W, _I)),
     ("Con Panna", 0, (_C, _M, _S)), ("Con Panna", 0, (_C, _M, _S)),
     ("Green Tea", 1, (_T, _W, _S)), ("Milk Tea", 0, (_T, _M, _S)),
     ("Iced Cocoa", 0, (_H, _M, _I))),
    (("Green Tea", 1, (_T, _W, _S)), ("Green Tea", 1, (_T, _W, _S)),
     ("Iced Green Tea", 1, (_T, _W, _I)), ("Iced Green Tea", 1, (_T, _W, _I)),
     ("Iced Green Tea", 1, (_T, _W, _I)), ("Black Tea", 1, (_T, _W, _S)),
     ("Black Tea", 1, (_T, _W, _S)), ("Black Tea", 1, (_T, _W, _S)),
     ("Iced Black Tea", 1, (_T, _W, _I)), ("Iced Milk Tea", 0, (_T, _M, _I)),
     ("Iced Cocoa", 0, (_H, _M, _I))),
    (("Chocolate Latte", 0, (_H, _M, _S)), ("Chocolate Latte", 0, (_H, _M, _S)),
     ("Iced Chocolate Latte", 0, (_H, _M, _I)),
     ("Iced Chocolate Latte", 0, (_H, _M, _I)),
     ("Caramel Caffe Freddo", 0, (_C, _A, _I)),
     ("Caramel Caffe Freddo", 0, (_C, _A, _I)),
     ("Caramel Caffe Freddo", 0, (_C, _A, _I)),
     ("Caramel Caffe Freddo", 0, (_C, _A, _I)),
     ("Caramel Caffe Freddo", 0, (_C, _A, _I)),
     ("Caramel Caffe Freddo", 0, (_C, _A, _I)),
     ("Caramel Frappe", 1, (_C, _A, _M, _I))),
)
CARDS = {}
for _row, _cards in enumerate(_CARD_ROWS):
    for _col, (_name, _spec, _recipe) in enumerate(_cards):
        CARDS[_row * 12 + _col] = {"id": _row * 12 + _col, "name": _name,
                                  "specialty": bool(_spec),
                                  "recipe": list(_recipe)}


def card_name(card_id):
    return CARDS[card_id]["name"]


def build_deck(rng=None):
    deck = list(CARDS)
    (rng or random).shuffle(deck)
    return deck


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "meeples": [],
            "cups": [[], [], []], "orders": [[], [], [], []],
            "completed": [], "penalties": 0, "rush": 0,
            "upgrades": [False, False, False, False]}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "place",
            "players": [new_player(creator_id, creator_name)],
            "deck": [], "discard": [], "supply": dict(SUPPLY),
            "rush_supply": RUSH_SUPPLY, "closed": False,
            "starter": 0, "current": 0, "placement": [],
            "meeple": 0, "moves": 0, "gained": [], "path": [],
            "poured": [[], [], []], "completed_turn": 0,
            "winners": [], "winner": None, "events": []}


def _draw(g, player, tab, count):
    """Draw up to count cards onto a tab; returns how many drawn."""
    drawn = 0
    for _ in range(count):
        if not g["deck"]:
            break
        player["orders"][tab].append(g["deck"].pop())
        drawn += 1
    return drawn


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Coffee Rush needs 2-4 players."
    rng = rng or random
    g["deck"] = build_deck(rng)
    g["discard"] = []
    g["supply"] = dict(SUPPLY)
    g["rush_supply"] = RUSH_SUPPLY
    g["closed"] = False
    g["starter"] = rng.randrange(n)
    g["current"] = g["starter"]
    for p in g["players"]:
        p["meeples"] = [None, None] if n == 2 else [None]
        p["cups"] = [[], [], []]
        p["orders"] = [[], [], [], []]
        p["completed"] = []
        p["penalties"] = 0
        p["rush"] = 0
        p["upgrades"] = [False, False, False, False]
    # Starting player: 2 orders on tab 1 + 1 on tab 2; others 1 + 1.
    for i, p in enumerate(g["players"]):
        _draw(g, p, 0, 2 if i == g["starter"] else 1)
        _draw(g, p, 1, 1)
    # Meeple placement: anticlockwise from the player right of the
    # starter (3-4p); 2p alternates starting with the non-starter.
    if n == 2:
        other = 1 - g["starter"]
        g["placement"] = [other, g["starter"], other, g["starter"]]
    else:
        g["placement"] = [(g["starter"] - 1 - k) % n for k in range(n)]
    g["step"] = "place"
    g["phase"] = "play"
    g["winners"] = []
    g["winner"] = None
    _reset_turn(g)
    g["events"] = ["☕ Coffee Rush started — "
                   f"{g['players'][g['starter']]['name']} is the "
                   "starting player. Place your meeples!"]
    return None


def _reset_turn(g):
    g["meeple"] = 0
    g["moves"] = 0
    g["gained"] = []
    g["path"] = []
    g["poured"] = [[], [], []]
    g["completed_turn"] = 0


def actor_index(g):
    if g["phase"] != "play":
        return None
    if g["step"] == "place":
        return g["placement"][0] if g["placement"] else None
    return g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def occupied(g, cell, ignore=None):
    """(player, meeple) pairs on a cell; ignore is one such pair."""
    out = []
    for i, p in enumerate(g["players"]):
        for m, pos in enumerate(p["meeples"]):
            if pos == cell and (i, m) != ignore:
                out.append((i, m))
    return out


def _adjacent(a, b, diagonal):
    if a == b:
        return False
    ar, ac = divmod(a, 4)
    br, bc = divmod(b, 4)
    dr, dc = abs(ar - br), abs(ac - bc)
    if diagonal:
        return dr <= 1 and dc <= 1
    return dr + dc == 1


def _multiplier(g, idx, cell):
    p = g["players"][idx]
    mult = 1
    if p["upgrades"][0] and occupied(g, cell, ignore=(idx, g["meeple"])):
        mult *= 2
    if p["upgrades"][2] and cell in CORNERS:
        mult *= 2
    if p["upgrades"][3] and BOARD[cell] in SPECIALTY_INGREDIENTS:
        mult *= 2
    return mult


def _take_rush(g, p, count):
    take = min(count, g["rush_supply"])
    g["rush_supply"] -= take
    p["rush"] += take
    return take


def score(p):
    return (len(p["completed"]) + 2 * sum(p["upgrades"])
            - p["penalties"])


def _winners(g):
    def key(p):
        return (score(p), len(p["completed"]), p["rush"])
    best = max(key(p) for p in g["players"])
    return [p["name"] for p in g["players"] if key(p) == best]


def _matches(p):
    """(cup, tab, pos, card_id) exact cup/order matches."""
    out = []
    for cup_i, cup in enumerate(p["cups"]):
        if not cup:
            continue
        for tab in range(4):
            for pos, cid in enumerate(p["orders"][tab]):
                if Counter(cup) == Counter(CARDS[cid]["recipe"]):
                    out.append((cup_i, tab, pos, cid))
    return out


def pending_options(g):
    opts = []
    idx = actor_index(g)
    if idx is None:
        return opts
    p = g["players"][idx]
    if g["step"] == "place":
        for cell in range(16):
            if not occupied(g, cell):
                opts.append({"id": f"place{cell}", "enabled": True,
                             "label": f"♟ Place on {BOARD[cell]} "
                                      f"(row {cell // 4 + 1}, "
                                      f"col {cell % 4 + 1})"})
        return opts
    if g["step"] == "move":
        if g["moves"] == 0:
            if len(p["completed"]) >= 3:
                for u in range(4):
                    if not p["upgrades"][u]:
                        opts.append({
                            "id": f"upgrade{u}", "enabled": True,
                            "label": "⬆️ Activate " + UPGRADE_LABEL[
                                UPGRADES[u]] + " (discard 3 completed)"})
            if len(p["meeples"]) > 1:
                for m in range(len(p["meeples"])):
                    if m != g["meeple"]:
                        opts.append({"id": f"select{m}", "enabled": True,
                                     "label": f"♟ Move meeple {m + 1} "
                                              "instead"})
        pos = p["meeples"][g["meeple"]]
        for cell in range(16):
            if _adjacent(pos, cell, p["upgrades"][1]):
                rush = g["moves"] >= 3
                if rush and p["rush"] <= 0:
                    continue
                opts.append({"id": f"step{cell}", "enabled": True,
                             "label": f"➡️ Step to {BOARD[cell]}"
                                      + (" (1 Rush)" if rush else "")})
        if g["path"]:
            opts.append({"id": "undo", "enabled": True,
                         "label": "↩️ Undo step"})
        if g["moves"] >= 1 and not occupied(
                g, pos, ignore=(idx, g["meeple"])):
            opts.append({"id": "endmove", "enabled": True,
                         "label": "✅ Done moving — pour ingredients"})
        return opts
    if g["step"] == "pour":
        for ing in sorted(set(g["gained"])):
            for cup in range(3):
                opts.append({"id": f"pour_{ing}_{cup}", "enabled": True,
                             "label": f"{ING_EMOJI[ing]} Pour {ing} "
                                      f"into cup {cup + 1}"})
        for cup in range(3):
            for ing in sorted(set(g["poured"][cup])):
                opts.append({"id": f"unpour_{cup}_{ing}",
                             "enabled": True,
                             "label": f"↩️ Take {ing} back from "
                                      f"cup {cup + 1}"})
            if p["cups"][cup]:
                opts.append({"id": f"empty{cup}", "enabled": True,
                             "label": f"🗑 Empty cup {cup + 1}"})
        opts.append({"id": "pourdone", "enabled": True,
                     "label": "✅ Done pouring"
                              + (" (return the rest)" if g["gained"]
                                 else "")})
        return opts
    if g["step"] == "process":
        for cup, tab, pos, cid in _matches(p):
            opts.append({"id": f"complete{cup}_{tab}_{pos}",
                         "enabled": True,
                         "label": f"🧾 Complete {card_name(cid)} "
                                  f"(cup {cup + 1}, tab {tab + 1})"
                                  + (" ⭐" if CARDS[cid]["specialty"]
                                     else "")})
        opts.append({"id": "processdone", "enabled": True,
                     "label": "✅ Done — end turn"})
        return opts
    return opts


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def _finish_placement(g):
    # Everyone takes the ingredient under their meeple(s) into a cup.
    for p in g["players"]:
        for m, cell in enumerate(p["meeples"]):
            ing = BOARD[cell]
            if g["supply"][ing] > 0:
                g["supply"][ing] -= 1
                p["cups"][m].append(ing)
    g["current"] = g["starter"]
    g["step"] = "move"
    _reset_turn(g)
    _event(g, f"☕ {g['players'][g['current']]['name']} takes the "
              "first turn.")


def _end_turn(g):
    """Too Many Orders + Flow of Time + end check / next player."""
    idx = g["current"]
    p = g["players"][idx]
    n = len(g["players"])
    done = g["completed_turn"]
    if done:
        if n == 2:
            recipients = [1 - idx]
        else:
            recipients = [(idx + 1) % n, (idx + 2) % n]
        for r in recipients:
            drawn = _draw(g, g["players"][r], 0, done)
            if drawn:
                _event(g, f"🧾 Too Many Orders: "
                          f"{g['players'][r]['name']} draws {drawn} "
                          "order(s) onto tab 1.")
        if not g["deck"] and not g["closed"]:
            g["closed"] = True
            _event(g, "🔒 The order deck is empty — the café is "
                      "CLOSED! Finish the round.")
    # Flow of Time.
    fallen = len(p["orders"][3])
    p["penalties"] += fallen
    p["orders"] = [[], p["orders"][0], p["orders"][1], p["orders"][2]]
    if fallen:
        got = _take_rush(g, p, fallen)
        _event(g, f"⏳ Flow of Time: {p['name']} takes {fallen} "
                  f"penalty card(s) and {got} Rush token(s).")
    if p["penalties"] >= 5 and not g["closed"]:
        g["closed"] = True
        _event(g, f"🔒 {p['name']} has {p['penalties']} penalties — "
                  "the café is CLOSED! Finish the round.")
    if n == 2:
        drawn = _draw(g, p, 0, 1)
        if drawn:
            _event(g, f"⏳ {p['name']} draws a new order onto tab 1.")
        if not g["deck"] and not g["closed"]:
            g["closed"] = True
            _event(g, "🔒 The order deck is empty — the café is "
                      "CLOSED! Finish the round.")
    if g["closed"] and idx == (g["starter"] - 1) % n:
        g["phase"] = "game_end"
        g["winners"] = _winners(g)
        g["winner"] = g["winners"][0] if len(g["winners"]) == 1 else None
        _event(g, "🏆 Game end — " + ", ".join(g["winners"])
               + " wins!" if len(g["winners"]) == 1 else
               "🏆 Game end — shared win: " + ", ".join(g["winners"]))
        return
    g["current"] = (idx + 1) % n
    g["step"] = "move"
    _reset_turn(g)


def apply_action(g, player_index, action_id, rng=None):
    """Apply one action; returns an error string or None."""
    if g["phase"] != "play":
        return "game is not in play"
    if actor_index(g) != player_index:
        return "not your turn"
    p = g["players"][player_index]
    action_id = str(action_id)

    if g["step"] == "place":
        if not action_id.startswith("place"):
            return "place your meeple first"
        try:
            cell = int(action_id[5:])
        except ValueError:
            return "bad cell"
        if not 0 <= cell < 16:
            return "bad cell"
        if occupied(g, cell):
            return "that cell already has a meeple"
        meeple = p["meeples"].index(None)
        p["meeples"][meeple] = cell
        g["placement"].pop(0)
        _event(g, f"♟ {p['name']} places a meeple on {BOARD[cell]}.")
        if not g["placement"]:
            _finish_placement(g)
        return None

    if g["step"] == "move":
        if action_id.startswith("upgrade"):
            if g["moves"]:
                return "upgrades activate at the start of your turn"
            try:
                u = int(action_id[7:])
            except ValueError:
                return "bad upgrade"
            if not 0 <= u < 4 or p["upgrades"][u]:
                return "upgrade already active"
            if len(p["completed"]) < 3:
                return "need 3 completed orders to activate an upgrade"
            for _ in range(3):
                g["discard"].append(p["completed"].pop())
            p["upgrades"][u] = True
            _event(g, f"⬆️ {p['name']} activates "
                      f"{UPGRADE_LABEL[UPGRADES[u]]}.")
            return None
        if action_id.startswith("select"):
            if g["moves"]:
                return "you already moved one meeple this turn"
            try:
                m = int(action_id[6:])
            except ValueError:
                return "bad meeple"
            if not 0 <= m < len(p["meeples"]):
                return "bad meeple"
            g["meeple"] = m
            return None
        if action_id.startswith("step"):
            try:
                cell = int(action_id[4:])
            except ValueError:
                return "bad cell"
            if not 0 <= cell < 16:
                return "bad cell"
            pos = p["meeples"][g["meeple"]]
            if not _adjacent(pos, cell, p["upgrades"][1]):
                return "move to an adjacent cell"
            rush_spent = False
            if g["moves"] >= 3:
                if p["rush"] <= 0:
                    return "no Rush tokens for an extra step"
                p["rush"] -= 1
                g["rush_supply"] += 1
                rush_spent = True
            ing = BOARD[cell]
            want = _multiplier(g, player_index, cell)
            take = min(want, g["supply"][ing])
            g["supply"][ing] -= take
            gained = [ing] * take
            g["gained"].extend(gained)
            g["path"].append({"meeple": g["meeple"], "from": pos,
                              "to": cell, "gained": gained,
                              "rush": rush_spent})
            p["meeples"][g["meeple"]] = cell
            g["moves"] += 1
            _event(g, f"➡️ {p['name']} steps to {ing}"
                      + (f" ×{take}" if take != 1 else "")
                      + (" (Rush)" if rush_spent else "") + ".")
            return None
        if action_id == "undo":
            if not g["path"]:
                return "nothing to undo"
            last = g["path"].pop()
            for ing in last["gained"]:
                g["supply"][ing] += 1
                g["gained"].remove(ing)
            if last["rush"]:
                p["rush"] += 1
                g["rush_supply"] -= 1
            p["meeples"][last["meeple"]] = last["from"]
            g["moves"] -= 1
            _event(g, f"↩️ {p['name']} undoes a step.")
            return None
        if action_id == "endmove":
            if g["moves"] < 1:
                return "move at least 1 cell"
            pos = p["meeples"][g["meeple"]]
            if occupied(g, pos, ignore=(player_index, g["meeple"])):
                return "cannot end on a cell with another meeple"
            g["step"] = "pour"
            return None
        return "unknown move action"

    if g["step"] == "pour":
        if action_id.startswith("pour_"):
            parts = action_id.split("_")
            if len(parts) != 3:
                return "bad pour"
            ing = parts[1]
            try:
                cup = int(parts[2])
            except ValueError:
                return "bad cup"
            if ing not in g["gained"] or not 0 <= cup < 3:
                return "that ingredient was not gained this turn"
            g["gained"].remove(ing)
            p["cups"][cup].append(ing)
            g["poured"][cup].append(ing)
            return None
        if action_id.startswith("unpour_"):
            parts = action_id.split("_")
            if len(parts) != 3:
                return "bad pour"
            try:
                cup = int(parts[1])
            except ValueError:
                return "bad cup"
            ing = parts[2]
            if not 0 <= cup < 3 or ing not in g["poured"][cup]:
                return "only ingredients poured this turn can move"
            g["poured"][cup].remove(ing)
            p["cups"][cup].remove(ing)
            g["gained"].append(ing)
            return None
        if action_id.startswith("empty"):
            try:
                cup = int(action_id[5:])
            except ValueError:
                return "bad cup"
            if not 0 <= cup < 3 or not p["cups"][cup]:
                return "cup is already empty"
            for ing in p["cups"][cup]:
                g["supply"][ing] += 1
            p["cups"][cup] = []
            # Ingredients poured this turn into it are returned too.
            g["poured"][cup] = []
            _event(g, f"🗑 {p['name']} empties cup {cup + 1}.")
            return None
        if action_id == "pourdone":
            for ing in g["gained"]:
                g["supply"][ing] += 1
            g["gained"] = []
            if _matches(p):
                g["step"] = "process"
            else:
                _end_turn(g)
            return None
        return "unknown pour action"

    if g["step"] == "process":
        if action_id.startswith("complete"):
            parts = action_id[8:].split("_")
            if len(parts) != 3:
                return "bad completion"
            try:
                cup, tab, pos = (int(x) for x in parts)
            except ValueError:
                return "bad completion"
            match = [m for m in _matches(p)
                     if m[0] == cup and m[1] == tab and m[2] == pos]
            if not match:
                return "that cup does not exactly match that order"
            cid = match[0][3]
            for ing in p["cups"][cup]:
                g["supply"][ing] += 1
            p["cups"][cup] = []
            p["orders"][tab].pop(pos)
            p["completed"].append(cid)
            g["completed_turn"] += 1
            extra = ""
            if CARDS[cid]["specialty"]:
                got = _take_rush(g, p, 1)
                extra = f" ⭐ Specialty: +{got} Rush."
            _event(g, f"🧾 {p['name']} completes {card_name(cid)}."
                   + extra)
            if not _matches(p):
                _end_turn(g)
            return None
        if action_id == "processdone":
            _end_turn(g)
            return None
        return "unknown process action"

    return "unknown step"


def _cup_label(cup):
    return " ".join(ING_EMOJI[i] for i in cup) or "—"


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"☕ <b>Coffee Rush lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Coffee Rush, add NPCs if you like, then "
                "▶️ Start game — or open the Mini App below.")
    lines = [f"☕ <b>Coffee Rush</b> — deck {len(g['deck'])}"
             + (" · 🔒 CLOSED, finish the round" if g["closed"] else "")]
    actor = actor_index(g)
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor == i else ""
        orders = " · ".join(
            f"tab{t + 1}: " + (", ".join(card_name(c)
                                         for c in p["orders"][t])
                               or "—")
            for t in range(4))
        cups = " | ".join(_cup_label(c) for c in p["cups"])
        ups = sum(p["upgrades"])
        lines.append(
            f"{turn}{COLOR_EMOJI[COLORS[i]]} <b>{p['name']}</b> — "
            f"⭐ {score(p)} (🧾 {len(p['completed'])}"
            + (f", ⬆️ {ups}" if ups else "")
            + f", ⚠️ {p['penalties']}, 🎟️ Rush {p['rush']})\n"
            f"   cups: {cups}\n   {orders}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: everything is public in Coffee Rush."""
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "color": COLORS[i],
            "meeples": p["meeples"], "cups": p["cups"],
            "orders": p["orders"], "completed": p["completed"],
            "completed_count": len(p["completed"]),
            "penalties": p["penalties"], "rush": p["rush"],
            "upgrades": p["upgrades"], "score": score(p),
        })
    visible = set()
    for p in g["players"]:
        for tab in p["orders"]:
            visible.update(tab)
        visible.update(p["completed"])
    return {
        "phase": g["phase"], "step": g["step"],
        "current": g["current"], "actor": actor_index(g),
        "starter": g["starter"], "closed": g["closed"],
        "players": players, "deck_count": len(g["deck"]),
        "supply": g["supply"], "rush_supply": g["rush_supply"],
        "board": list(BOARD), "meeple": g["meeple"],
        "moves": g["moves"], "gained": g["gained"],
        "poured": g["poured"], "path": g["path"],
        "cards": {str(cid): CARDS[cid] for cid in visible},
        "pending_options": pending_options(g),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _need_weights(p):
    """Value of one more of each ingredient toward open orders."""
    weights = {ing: 0.0 for ing in INGREDIENTS}
    for tab in range(4):
        urgency = 1.0 + 0.45 * tab
        for cid in p["orders"][tab]:
            recipe = Counter(CARDS[cid]["recipe"])
            # Best cup progress toward this order.
            best = None
            for cup in p["cups"]:
                have = Counter(cup)
                if all(have[i] <= recipe[i] for i in have):
                    missing = recipe - have
                    if best is None or sum(missing.values()) < sum(
                            best.values()):
                        best = missing
            if best is None:
                best = recipe
            for ing, count in best.items():
                weights[ing] = max(weights[ing],
                                   urgency * (1.6 if count == 1
                                              else 1.0))
    return weights


def _gained_value(weights, gained):
    value = 0.0
    seen = Counter()
    for ing in gained:
        seen[ing] += 1
        value += weights[ing] / seen[ing]
    return value


def _npc_place(g, idx, rng):
    p = g["players"][idx]
    weights = _need_weights(p)
    best, best_value = None, None
    for cell in range(16):
        if occupied(g, cell):
            continue
        value = weights[BOARD[cell]] + rng.uniform(0, 0.2)
        if cell in CORNERS:
            value += 0.05
        if best_value is None or value > best_value:
            best, best_value = cell, value
    return f"place{best}"


def _npc_move(g, idx, rng):
    p = g["players"][idx]
    if g["moves"] == 0:
        # Activate an upgrade early while it can pay for itself.
        if len(p["completed"]) >= 3 and len(g["deck"]) > 12:
            for u in (1, 3, 0, 2):  # diagonal, specialties, meeples, corners
                if not p["upgrades"][u]:
                    return f"upgrade{u}"
        if len(p["meeples"]) > 1:
            # Pick the meeple with the better neighbourhood.
            weights = _need_weights(p)
            values = []
            for m, pos in enumerate(p["meeples"]):
                values.append(max(
                    (weights[BOARD[c]] for c in range(16)
                     if _adjacent(pos, c, p["upgrades"][1])),
                    default=0))
            best_m = max(range(len(values)), key=lambda m: values[m])
            if best_m != g["meeple"]:
                return f"select{best_m}"
    weights = _need_weights(p)
    base = _gained_value(weights, g["gained"])
    free_left = max(0, 3 - g["moves"])
    max_depth = free_left + min(p["rush"], 2)
    if max_depth == 0:
        return "endmove"
    start = p["meeples"][g["meeple"]]
    supply = dict(g["supply"])
    best = {"value": None, "first": None}

    neighbours = DIAG if p["upgrades"][1] else ORTH
    # Diagonal search branches 8 ways: cap the lookahead depth.
    if p["upgrades"][1]:
        max_depth = min(max_depth, free_left + 1)

    def search(pos, depth, gained, rush_used, first):
        if depth >= 1 and not occupied(g, pos,
                                       ignore=(idx, g["meeple"])):
            value = (_gained_value(weights, g["gained"] + gained)
                     - base - 0.4 * rush_used)
            if best["value"] is None or value > best["value"]:
                best["value"], best["first"] = value, first
        if depth >= max_depth:
            return
        for cell in neighbours[pos]:
            ing = BOARD[cell]
            # Multiplier needs the meeple count on the target cell;
            # the moving meeple is not there yet, so count others.
            mult = 1
            if p["upgrades"][0] and occupied(g, cell,
                                             ignore=(idx, g["meeple"])):
                mult *= 2
            if p["upgrades"][2] and cell in CORNERS:
                mult *= 2
            if p["upgrades"][3] and ing in SPECIALTY_INGREDIENTS:
                mult *= 2
            take = min(mult, supply[ing])
            supply[ing] -= take
            search(cell, depth + 1, gained + [ing] * take,
                   rush_used + (1 if depth >= free_left else 0),
                   first if first is not None else cell)
            supply[ing] += take

    search(start, 0, [], 0, None)
    if best["first"] is None:
        return "endmove" if g["moves"] else None
    # Stop if further steps gain nothing worthwhile.
    if g["moves"] >= 1 and (best["value"] or 0) <= 0.02 and not occupied(
            g, start, ignore=(idx, g["meeple"])):
        return "endmove"
    return f"step{best['first']}"


def _assignment_value(p, cups):
    """Value of a cup layout: exact matches + progress to orders."""
    value = 0.0
    used = set()
    for cup in cups:
        if not cup:
            value += 0.15  # a free cup is useful
            continue
        have = Counter(cup)
        best = -0.5 * len(cup)
        for tab in range(4):
            for pos, cid in enumerate(p["orders"][tab]):
                recipe = Counter(CARDS[cid]["recipe"])
                if have == recipe:
                    cand = 10.0 + tab + (1.0 if CARDS[cid]["specialty"]
                                         else 0)
                elif all(have[i] <= recipe[i] for i in have):
                    cand = (sum(have.values()) / sum(recipe.values())
                            * (2.0 + 0.5 * tab))
                else:
                    continue
                if cand > best:
                    best = cand
        value += best
    return value


def _npc_pour(g, idx, rng):
    p = g["players"][idx]
    if not g["gained"]:
        return "pourdone"
    # Empty a junk cup (subset of no open order) if gained needs room.
    for cup in range(3):
        contents = p["cups"][cup]
        if not contents or g["poured"][cup]:
            continue
        have = Counter(contents)
        useful = any(
            all(have[i] <= Counter(CARDS[cid]["recipe"])[i]
                for i in have)
            for tab in range(4) for cid in p["orders"][tab])
        if not useful:
            return f"empty{cup}"
    gained = list(g["gained"])
    if len(gained) > 6:
        # Multiplier hauls can be big: pour greedily, best cup first.
        base_value = _assignment_value(p, p["cups"])
        best_greedy = None
        for ing in sorted(set(gained)):
            for cup in range(3):
                cups = [list(c) for c in p["cups"]]
                cups[cup].append(ing)
                value = _assignment_value(p, cups)
                if best_greedy is None or value > best_greedy[0]:
                    best_greedy = (value, ing, cup)
        if best_greedy and best_greedy[0] > base_value:
            return f"pour_{best_greedy[1]}_{best_greedy[2]}"
        return "pourdone"
    best = {"value": None, "first": None}

    def search(i, cups, first):
        if i == len(gained):
            value = _assignment_value(p, cups)
            if best["value"] is None or value > best["value"]:
                best["value"], best["first"] = value, first
            return
        ing = gained[i]
        for cup in range(3):
            cups[cup].append(ing)
            search(i + 1, cups,
                   first if first is not None else (ing, cup))
            cups[cup].pop()
        search(i + 1, cups, first)  # return to supply

    search(0, [list(c) for c in p["cups"]], None)
    if best["first"] is None:
        return "pourdone"
    ing, cup = best["first"]
    return f"pour_{ing}_{cup}"


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    if g["step"] == "place":
        return _npc_place(g, idx, rng)
    if g["step"] == "move":
        action = _npc_move(g, idx, rng)
        if action:
            return action
    elif g["step"] == "pour":
        return _npc_pour(g, idx, rng)
    elif g["step"] == "process":
        p = g["players"][idx]
        matches = _matches(p)
        if matches:
            cup, tab, pos, cid = max(
                matches,
                key=lambda m: (CARDS[m[3]]["specialty"], m[1]))
            return f"complete{cup}_{tab}_{pos}"
        return "processdone"
    opts = [o for o in pending_options(g) if o.get("enabled", True)]
    return opts[0]["id"] if opts else None


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act or
    the game ends (placement included).

    Replay ticks (as Knarr): when on_step is given it is called with
    the game once before the first NPC decision, then after each
    distinct decision - a placement, upgrade, step, pour, empty or
    completion - so the Mini App can tick through the turn.
    on_step must not mutate the game."""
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
    "☕ <b>Coffee Rush</b> (2-4 players) — complete café orders "
    "before they slide off your board; highest rating wins.\n"
    "• Setup: starting player takes 2 orders on tab 1 + 1 on tab 2, "
    "others 1 + 1. Place meeples anticlockwise from the player "
    "right of the starter (no shared cells), then take the "
    "ingredient under your meeple into a cup. 2 players: 2 meeples "
    "each, placed alternately from the non-starter.\n"
    "• Your turn — 1) Upgrades (optional): discard 3 completed "
    "orders to flip an upgrade face up (+2 rating, usable at once): "
    "Double Meeples, Diagonal Movement, Double Corners, Double "
    "Specialties (effects stack and multiply).\n"
    "• 2) Move 1-3 cells orthogonally (diagonally with the "
    "upgrade), collecting the ingredient of each cell you enter. "
    "You may pass through occupied cells and revisit cells, but "
    "cannot end on another meeple. Each Rush token buys +1 step. "
    "2 players: move only one of your meeples.\n"
    "• 3) Pour: distribute this turn's ingredients among your "
    "3 cups or return them; ingredients already in a cup cannot "
    "move between cups, but you may empty any cups.\n"
    "• 4) Process orders: a cup exactly matching an order "
    "completes it (+1 rating; ⭐ Specialty Menu also gives 1 Rush). "
    "Then Too Many Orders: the next two players each draw that "
    "many new orders onto tab 1 (2 players: only the other).\n"
    "• 5) Flow of Time: your orders slide one tab down; tab-4 "
    "orders become penalties (-1 each) and give that many Rush "
    "tokens. 2 players: also draw 1 order onto tab 1.\n"
    "• The café CLOSES when the order deck runs out or someone "
    "reaches 5 penalties: finish the round so everyone has equal "
    "turns. Score = completed +1, upgrade +2, penalty -1; ties: "
    "most completed, then most Rush, then shared win.\n"
    "Commands: /coffeerush /coffeerush_join /coffeerush_join_npc "
    "/coffeerush_start /coffeerush_act &lt;action&gt; "
    "/coffeerush_cancel /coffeerush_rules /coffeerush_rematch — "
    "or tap the board in the Mini App."
)
