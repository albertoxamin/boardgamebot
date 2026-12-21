"""Sea Salt and Paper engine (FB-0330).

Pure, serialisable-dict engine for Sea Salt and Paper (Bruno
Cathala & Theo Riviere, Bombyx, 2022), following the rulebooks
Annalisa attached (assets/seasaltpaper/rulebook.pdf, plus
rulebook-extra-salt.pdf and rulebook-extra-pepper.pdf) and the
Board Game Arena implementation she linked (table 966103884;
art and card data in sources/seasaltpaper/bga/, release
260904-1446).

Base deck, 58 cards (BGA help / rulebook, colours verified
against the BGA sprite sheet and its CSS category/family/color
selectors): 9 crab, 8 boat, 7 fish, 5 swimmer + 5 shark duos;
6 shell, 5 octopus, 3 penguin, 2 sailor collectors; lighthouse,
shoal of fish, penguin colony and captain point multipliers;
4 mermaids.  Colour totals 9 dark blue, 9 light blue, 8 black,
8 yellow, 6 green, 4 white (the mermaids), 4 purple, 4 grey,
3 light orange, 2 pink, 1 orange.

Extra Salt (lobby toggle ``extra_salt``) adds 8 cards: 2
jellyfish (duo with swimmer: opponents' next turn is draw-only),
1 lobster (duo with crab: pick 1 of the top 5 deck cards),
1 cast of crabs multiplier (1/crab), 3 starfish (trio with a
duo: +2, duo effect cancelled) and 1 seahorse (wild collector).

Extra Pepper (lobby toggle ``extra_pepper``) adds the 12 event
cards: one is revealed each round and applies to everyone; at
round end it is awarded to the unique highest- (+) or lowest-
(-) total player, who keeps it (applying only to them) while
that condition holds, choosing if they would hold two.

Turn: draw 2 from the deck keeping 1 and discarding the other
to a discard pile (an empty pile must be filled), or take a
discard-pile top; then optionally play duos/trios/mermaids for
effects; then optionally call STOP (score now) or LAST CHANCE
(others get one final protected turn; caller bets on having the
highest card score) at 7+ points (10 under Treasure Chest).
Deck empty at end of a turn: round ends with no scoring.
Game to 40/35/30 points for 2/3/4 players; placing all
mermaids (4, or 3 under Dance of the Mermaids) wins instantly.

Simplifications (noted for Albert/Annalisa): a boat duo's extra
turn is taken after the current play phase ends (calling
overrides it); the Hermit Crab takes a chosen card from each
discard pile in turn; a face-down Coral Reef shell scores
nothing and its colour does not count; event-card retention on
a tie keeps the card, and a second event card prompts a
keep-old/keep-new choice before the next round; if the event
deck runs out, unowned events are reshuffled.
"""
import random
from collections import Counter

MIN_PLAYERS = 2
MAX_PLAYERS = 4
TARGET = {2: 40, 3: 35, 4: 30}

COLORS = ("darkblue", "lightblue", "black", "yellow", "green",
          "purple", "grey", "lightorange", "pink", "orange",
          "white")
COLOR_LABEL = {"darkblue": "dark blue", "lightblue": "light blue",
               "black": "black", "yellow": "yellow",
               "green": "green", "purple": "purple",
               "grey": "grey", "lightorange": "light orange",
               "pink": "pink", "orange": "orange",
               "white": "white"}
TYPE_LABEL = {
    "mermaid": "🧜 Mermaid", "crab": "🦀 Crab", "boat": "⛵ Boat",
    "fish": "🐟 Fish", "swimmer": "🏊 Swimmer",
    "shark": "🦈 Shark", "shell": "🐚 Shell",
    "octopus": "🐙 Octopus", "penguin": "🐧 Penguin",
    "sailor": "⚓ Sailor", "lighthouse": "🗼 Lighthouse",
    "shoal": "🐠 Shoal of Fish", "colony": "🐧 Penguin Colony",
    "captain": "🧑‍✈️ Captain", "jellyfish": "🪼 Jellyfish",
    "lobster": "🦞 Lobster", "cast": "🦀 Cast of Crabs",
    "starfish": "⭐ Starfish", "seahorse": "🐴 Seahorse",
}
COLLECTORS = ("shell", "octopus", "penguin", "sailor")
COLLECTOR_TABLE = {
    "shell": (0, 0, 2, 4, 6, 8, 10),
    "octopus": (0, 0, 3, 6, 9, 12),
    "penguin": (0, 1, 3, 5),
    "sailor": (0, 0, 5),
}

# (type, colours in BGA sprite-sheet order, sheet cells (col,row)).
# Base sheet 10x6 cells of 149x208; Extra Salt sheet 8x1.
_DB, _LB, _BK, _YE, _GR, _PU, _GY, _LO, _PK, _OR, _WH = COLORS
_BASE_SPEC = [
    ("mermaid", [_WH] * 4, [(0, 0)] * 4),
    ("crab", [_DB, _DB, _LB, _LB, _BK, _YE, _YE, _GR, _GY],
     [(c, 0) for c in range(1, 10)]),
    ("boat", [_DB, _DB, _LB, _LB, _BK, _BK, _YE, _YE],
     [(c, 1) for c in range(8)]),
    ("fish", [_DB, _DB, _LB, _BK, _BK, _YE, _GR],
     [(8, 1), (9, 1)] + [(c, 2) for c in range(5)]),
    ("swimmer", [_DB, _LB, _BK, _YE, _LO],
     [(c, 2) for c in range(5, 10)]),
    ("shark", [_DB, _LB, _BK, _GR, _PU],
     [(c, 3) for c in range(5)]),
    ("shell", [_DB, _LB, _BK, _YE, _GR, _GY],
     [(c, 3) for c in range(5, 10)] + [(0, 4)]),
    ("octopus", [_LB, _YE, _GR, _PU, _GY],
     [(c, 4) for c in range(1, 6)]),
    ("penguin", [_PU, _LO, _PK], [(c, 4) for c in range(6, 9)]),
    ("sailor", [_PK, _OR], [(9, 4), (0, 5)]),
    ("lighthouse", [_PU], [(1, 5)]),
    ("shoal", [_GY], [(2, 5)]),
    ("colony", [_GR], [(3, 5)]),
    ("captain", [_LO], [(4, 5)]),
]
_SALT_SPEC = [
    ("jellyfish", [_PU, _PK], [(0, 0), (1, 0)]),
    ("lobster", [_BK], [(2, 0)]),
    ("cast", [_GR], [(3, 0)]),
    ("starfish", [_DB, _LB, _YE], [(4, 0), (5, 0), (6, 0)]),
    ("seahorse", [_WH], [(7, 0)]),
]

CARDS = {}
for _spec, _sheet in ((_BASE_SPEC, "base"), (_SALT_SPEC, "salt")):
    for _type, _cols, _cells in _spec:
        for _color, (_col, _row) in zip(_cols, _cells):
            _cid = len(CARDS)
            CARDS[_cid] = {"id": _cid, "type": _type,
                           "color": _color, "sheet": _sheet,
                           "col": _col, "row": _row,
                           "label": TYPE_LABEL[_type]}
BASE_IDS = [c for c in CARDS if CARDS[c]["sheet"] == "base"]
SALT_IDS = [c for c in CARDS if CARDS[c]["sheet"] == "salt"]

# Extra Pepper events, BGA sheet order (208x149 landscape rows).
EVENTS = [
    {"key": "hermit", "name": "🦀 The Hermit Crab", "trophy": "-",
     "text": "A crab pair takes a chosen card from EACH discard pile."},
    {"key": "sunfish", "name": "🐠 The Sunfish", "trophy": "-",
     "text": "A fish pair draws the top TWO deck cards."},
    {"key": "rodeo", "name": "🤠 The Water Rodeo", "trophy": "-",
     "text": "Swimmer pair: look at a hand and swap a card. "
             "Shark pair: steal a played pair."},
    {"key": "shells", "name": "🐚 The Dance of the Shells",
     "trophy": "-", "text": "Each shell scores 2 points."},
    {"key": "kraken", "name": "🐙 The Kraken", "trophy": "+",
     "text": "Each octopus scores 1 point."},
    {"key": "tornado", "name": "🌪️ The Tornado", "trophy": "+",
     "text": "Mermaids score no points (4 still wins instantly)."},
    {"key": "mermaids", "name": "🧜 The Dance of the Mermaids",
     "trophy": "-", "text": "3 mermaids win instantly."},
    {"key": "treasure", "name": "💎 The Treasure Chest",
     "trophy": "+", "text": "10 points needed to end the round."},
    {"key": "diodon", "name": "🐡 The Diodon Fish", "trophy": "+",
     "text": "No STOP — only LAST CHANCE."},
    {"key": "angelfish", "name": "🐠 The Angelfish", "trophy": "-",
     "text": "End of turn: if both discard tops share a colour, "
             "take one of them."},
    {"key": "dolphins", "name": "🐬 The Dolphins", "trophy": "-",
     "text": "Discarding a collector (or seahorse) draws a deck card."},
    {"key": "coral", "name": "🪸 The Coral Reef", "trophy": "-",
     "text": "Place a shell face down: immune to attacks, "
             "that shell scores nothing."},
]
EVENT_BY_KEY = {e["key"]: i for i, e in enumerate(EVENTS)}


def card_label(cid):
    c = CARDS[cid]
    return f"{c['label']} ({COLOR_LABEL[c['color']]})"


# ---------------------------------------------------------------- scoring
def _duo_points(counts, events):
    """Best allocation of duo cards (1 point per duo)."""
    crab, boat, fish = counts["crab"], counts["boat"], counts["fish"]
    swim, shark = counts["swimmer"], counts["shark"]
    jelly, lobster = counts["jellyfish"], counts["lobster"]
    best = boat // 2 + fish // 2
    # Crab pairs vs lobster+crab.
    crab_best = 0
    for x in range(min(lobster, crab) + 1):
        crab_best = max(crab_best, x + (crab - x) // 2)
    best += crab_best
    # Swimmer/shark/jellyfish (plus rodeo same-type pairs).
    swim_best = 0
    for ss in range(swim // 2 + 1) if "rodeo" in events else (0,):
        for kk in range(shark // 2 + 1) if "rodeo" in events else (0,):
            s, k = swim - 2 * ss, shark - 2 * kk
            for sj in range(min(s, jelly) + 1):
                swim_best = max(swim_best,
                                ss + kk + sj + min(s - sj, k))
    return best + swim_best


def _collector_points(kind, n, events):
    if kind == "shell" and "shells" in events:
        return 2 * n
    if kind == "octopus" and "kraken" in events:
        return n
    table = COLLECTOR_TABLE[kind]
    return table[min(n, len(table) - 1)]


def score_cards(card_ids, events=(), trio_count=0):
    """Card score (no colour bonus) for a set of cards."""
    events = set(events)
    counts = Counter(CARDS[c]["type"] for c in card_ids)
    pts = _duo_points(counts, events)
    pts += 2 * min(trio_count, counts["starfish"])
    for kind in COLLECTORS:
        pts += _collector_points(kind, counts[kind], events)
    if counts["seahorse"]:
        gain = 0
        for kind in COLLECTORS:
            if counts[kind] >= 1:
                gain = max(gain,
                           _collector_points(kind, counts[kind] + 1,
                                             events)
                           - _collector_points(kind, counts[kind],
                                               events))
        pts += gain
    pts += counts["lighthouse"] * counts["boat"]
    pts += counts["shoal"] * counts["fish"]
    pts += counts["colony"] * 2 * counts["penguin"]
    pts += counts["captain"] * 3 * counts["sailor"]
    pts += counts["cast"] * counts["crab"]
    if counts["mermaid"] and "tornado" not in events:
        colours = Counter(CARDS[c]["color"] for c in card_ids)
        pts += sum(sorted(colours.values(), reverse=True)
                   [:counts["mermaid"]])
    return pts


def color_bonus(card_ids):
    if not card_ids:
        return 0
    return max(Counter(CARDS[c]["color"] for c in card_ids).values())


def _player_cards(p):
    cards = list(p["hand"])
    for group in p["played"]:
        cards.extend(group)
    return cards


def _trio_count(p):
    return sum(1 for grp in p["played"]
               if any(CARDS[c]["type"] == "starfish" for c in grp))


def events_for(g, idx):
    """Event keys applying to a player right now."""
    keys = set()
    if g.get("round_event") is not None:
        keys.add(EVENTS[g["round_event"]]["key"])
    owned = g["players"][idx].get("event")
    if owned is not None:
        keys.add(EVENTS[owned]["key"])
    return keys


def hand_score(g, idx):
    p = g["players"][idx]
    return score_cards(_player_cards(p), events_for(g, idx),
                       _trio_count(p))


def hand_color_bonus(g, idx):
    return color_bonus(_player_cards(g["players"][idx]))


def call_threshold(g, idx):
    return 10 if "treasure" in events_for(g, idx) else 7


def mermaids_needed(g, idx):
    return 3 if "mermaids" in events_for(g, idx) else 4


# ---------------------------------------------------------------- setup
def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "played": [], "total": 0, "last_round": 0,
            "event": None, "face_down_shell": None,
            "restricted": False, "protected": False}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "draw",
            "players": [new_player(creator_id, creator_name)],
            "expansions": {"extra_salt": False,
                           "extra_pepper": False},
            "deck": [], "discards": [[], []],
            "current": 0, "starter": 0, "round": 0,
            "drawn": [], "pending": {}, "extra_turns": 0,
            "caller": None, "call_kind": None,
            "final_queue": [], "event_deck": [],
            "round_event": None, "event_choice": None,
            "last_breakdown": [], "winners": [], "winner": None,
            "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def set_option(g, name, value):
    if name not in ("extra_salt", "extra_pepper"):
        return "unknown option"
    if g["phase"] != "lobby":
        return "expansions can only change in the lobby"
    g.setdefault("expansions", {})[name] = bool(value)
    return None


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Sea Salt and Paper needs 2-4 players."
    rng = rng or random
    for p in g["players"]:
        p.update({"hand": [], "played": [], "total": 0,
                  "last_round": 0, "event": None,
                  "face_down_shell": None, "restricted": False,
                  "protected": False})
    g["event_deck"] = (list(range(len(EVENTS)))
                       if g["expansions"].get("extra_pepper") else [])
    rng.shuffle(g["event_deck"])
    g["round"] = 0
    g["winners"] = []
    g["winner"] = None
    g["last_breakdown"] = []
    g["starter"] = rng.randrange(n)
    _start_round(g, g["starter"], rng)
    _event(g, "🐚 Sea Salt and Paper started — "
              f"{g['players'][g['starter']]['name']} starts. "
              f"First to {TARGET[n]} points wins!")
    return None


def _start_round(g, starter, rng):
    deck = list(BASE_IDS)
    if g["expansions"].get("extra_salt"):
        deck += SALT_IDS
    rng.shuffle(deck)
    g["deck"] = deck
    g["discards"] = [[g["deck"].pop()], [g["deck"].pop()]]
    for p in g["players"]:
        p["hand"] = []
        p["played"] = []
        p["face_down_shell"] = None
        p["restricted"] = False
        p["protected"] = False
    g["round"] += 1
    g["starter"] = starter
    g["current"] = starter
    g["step"] = "draw"
    g["drawn"] = []
    g["pending"] = {}
    g["extra_turns"] = 0
    g["caller"] = None
    g["call_kind"] = None
    g["final_queue"] = []
    g["event_choice"] = None
    g["phase"] = "play"
    g["round_event"] = None
    if g["expansions"].get("extra_pepper"):
        if not g["event_deck"]:
            owned = {p["event"] for p in g["players"]}
            g["event_deck"] = [i for i in range(len(EVENTS))
                               if i not in owned]
            rng.shuffle(g["event_deck"])
        if g["event_deck"]:
            g["round_event"] = g["event_deck"].pop()
            ev = EVENTS[g["round_event"]]
            _event(g, f"🌶️ Round {g['round']} event: {ev['name']} — "
                      f"{ev['text']}")


def actor_index(g):
    if g["phase"] != "play":
        return None
    if g.get("event_choice"):
        return g["event_choice"]["player"]
    return g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ---------------------------------------------------------------- options
def _opt(oid, label):
    return {"id": oid, "label": label, "enabled": True}


def _duo_combos(hand):
    """Playable duo (a, b, kind) combos from a hand."""
    by = {}
    for cid in hand:
        by.setdefault(CARDS[cid]["type"], []).append(cid)
    combos = []
    for kind in ("crab", "boat", "fish", "swimmer", "shark"):
        ids = by.get(kind, [])
        # Same-type pairs only score/effect for crab/boat/fish;
        # swimmer/shark pairs are Water Rodeo only (added by caller
        # when the event applies).
        if kind in ("crab", "boat", "fish"):
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    combos.append((ids[i], ids[j], kind))
    for a in by.get("swimmer", []):
        for b in by.get("shark", []):
            combos.append((a, b, "swimmer_shark"))
        for b in by.get("jellyfish", []):
            combos.append((a, b, "swimmer_jellyfish"))
    for a in by.get("lobster", []):
        for b in by.get("crab", []):
            combos.append((a, b, "lobster_crab"))
    return combos


def _rodeo_combos(hand):
    by = {}
    for cid in hand:
        by.setdefault(CARDS[cid]["type"], []).append(cid)
    combos = []
    for kind in ("swimmer", "shark"):
        ids = by.get(kind, [])
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                combos.append((ids[i], ids[j], kind + "_pair"))
    return combos


def _immune(g, idx):
    p = g["players"][idx]
    return bool(p.get("protected")
                or p.get("face_down_shell") is not None)


def pending_options(g):
    opts = []
    if g["phase"] == "lobby":
        exp = g.get("expansions", {})
        opts.append(_opt("toggle_extra_salt",
                         "🧂 Extra Salt: "
                         + ("on" if exp.get("extra_salt") else "off")))
        opts.append(_opt("toggle_extra_pepper",
                         "🌶️ Extra Pepper: "
                         + ("on" if exp.get("extra_pepper") else "off")))
        return opts
    idx = actor_index(g)
    if idx is None:
        return opts
    p = g["players"][idx]
    step = g["step"]
    if g.get("event_choice"):
        opts.append(_opt("keep_old", "Keep your current event card"))
        opts.append(_opt("keep_new", "Keep the new event card"))
        return opts
    if step == "draw":
        if p.get("restricted"):
            opts.append(_opt("draw_restricted",
                             "🪼 Draw the top deck card (jellyfish)"))
            return opts
        if g["deck"]:
            opts.append(_opt("draw_deck",
                             "🂠 Draw 2 from the deck, keep 1"))
        for i in (0, 1):
            if g["discards"][i]:
                top = g["discards"][i][-1]
                opts.append(_opt(f"take{i}",
                                 f"Take {card_label(top)} "
                                 f"from discard pile {i + 1}"))
        return opts
    if step == "discard_one":
        empty = [i for i in (0, 1) if not g["discards"][i]]
        for cid in g["drawn"]:
            for i in (empty or [0, 1]):
                opts.append(_opt(f"discard_{cid}_{i}",
                                 f"Discard a drawn card to pile {i + 1}"))
        return opts
    if step == "crab_pile":
        for i in g["pending"].get("piles", [0, 1]):
            if g["discards"][i]:
                opts.append(_opt(f"crab_pile{i}",
                                 f"🦀 Search discard pile {i + 1}"))
        if not opts:
            opts.append(_opt("skip", "No cards to take"))
        return opts
    if step == "crab_pick":
        pile = g["pending"]["pile"]
        for cid in g["discards"][pile]:
            opts.append(_opt(f"crab_take_{cid}",
                             "Take this card from the pile"))
        return opts
    if step == "lobster_pick":
        for cid in g["pending"].get("cards", []):
            opts.append(_opt(f"lobster_take_{cid}",
                             "🦞 Keep this card"))
        return opts
    if step in ("steal_target", "rodeo_target"):
        for i, q in enumerate(g["players"]):
            if i != idx and q["hand"] and not _immune(g, i):
                label = ("🦈 Steal a random card from "
                         if step == "steal_target" else
                         "🤠 Look at the hand of ")
                opts.append(_opt(f"target{i}", label + q["name"]))
        opts.append(_opt("skip", "Skip"))
        return opts
    if step == "rodeo_own":
        for cid in p["hand"]:
            opts.append(_opt(f"swap_own_{cid}",
                             "Swap this card of yours"))
        opts.append(_opt("skip", "Don't swap"))
        return opts
    if step == "rodeo_theirs":
        for cid in g["pending"].get("peek", []):
            opts.append(_opt(f"swap_theirs_{cid}",
                             "Take this card in the swap"))
        opts.append(_opt("skip", "Don't swap"))
        return opts
    if step == "steal_pair":
        for i, q in enumerate(g["players"]):
            if i == idx or _immune(g, i):
                continue
            for gi, grp in enumerate(q["played"]):
                if len(grp) == 2 and all(
                        CARDS[c]["type"] != "mermaid" for c in grp):
                    opts.append(_opt(
                        f"stealpair_{i}_{gi}",
                        "🤠 Steal a played pair from " + q["name"]))
        opts.append(_opt("skip", "Skip"))
        return opts
    if step == "angelfish":
        for i in (0, 1):
            if g["discards"][i]:
                opts.append(_opt(f"angel{i}",
                                 f"🐠 Take discard pile {i + 1} top"))
        return opts
    if step == "play":
        events = events_for(g, idx)
        combos = _duo_combos(p["hand"])
        if "rodeo" in events:
            combos += _rodeo_combos(p["hand"])
        for a, b, kind in combos:
            opts.append(_opt(f"play_{a}_{b}",
                             f"Play {card_label(a)} + {card_label(b)}"))
            for s in p["hand"]:
                if CARDS[s]["type"] == "starfish":
                    opts.append(_opt(
                        f"trio_{a}_{b}_{s}",
                        f"⭐ Trio {card_label(a)} + {card_label(b)}"
                        " + Starfish (+2, no effect)"))
        mermaids = [c for c in p["hand"]
                    if CARDS[c]["type"] == "mermaid"]
        if len(mermaids) >= mermaids_needed(g, idx):
            opts.append(_opt("play_mermaids",
                             f"🧜 Place {mermaids_needed(g, idx)} "
                             "mermaids — win the game!"))
        if ("coral" in events
                and p.get("face_down_shell") is None):
            for cid in p["hand"]:
                if CARDS[cid]["type"] == "shell":
                    opts.append(_opt(f"shell_down_{cid}",
                                     "🪸 Place a shell face down "
                                     "(immune, scores 0)"))
        score = hand_score(g, idx)
        if score >= call_threshold(g, idx):
            if "diodon" not in events:
                opts.append(_opt("stop",
                                 f"🛑 STOP — end the round ({score} pts)"))
            if g["caller"] is None:
                opts.append(_opt(
                    "lastchance",
                    f"🎲 LAST CHANCE — bet you lead ({score} pts)"))
        opts.append(_opt("endturn", "✅ End turn"))
        return opts
    return opts


# ---------------------------------------------------------------- flow
def _draw_top(g, idx, n=1):
    p = g["players"][idx]
    drawn = []
    for _ in range(n):
        if g["deck"]:
            cid = g["deck"].pop()
            p["hand"].append(cid)
            drawn.append(cid)
    return drawn


def _after_effect(g, rng):
    """Return to the play step (or finish a restricted/final turn)."""
    g["pending"] = {}
    g["step"] = "play"


def _finish_turn(g, rng):
    """End-of-turn checks, then advance / extra turn / final queue."""
    idx = g["current"]
    p = g["players"][idx]
    # Angelfish: end of turn, both discard tops same colour.
    if ("angelfish" in events_for(g, idx)
            and all(g["discards"][i] for i in (0, 1))
            and CARDS[g["discards"][0][-1]]["color"]
            == CARDS[g["discards"][1][-1]]["color"]
            and not g["pending"].get("angel_done")):
        g["pending"] = {"angel_done": True}
        g["step"] = "angelfish"
        _event(g, f"🐠 Angelfish: {p['name']} may take a discard top.")
        return
    g["pending"] = {}
    if not g["deck"]:
        _end_round_no_score(g, idx, rng)
        return
    if g["extra_turns"] > 0:
        g["extra_turns"] -= 1
        g["step"] = "draw"
        _event(g, f"⛵ {p['name']} takes another turn (boat duo).")
        return
    if g["caller"] is not None:
        # A final LAST CHANCE turn just finished.
        p["protected"] = True
        if g["final_queue"]:
            g["current"] = g["final_queue"].pop(0)
            g["step"] = "draw"
            return
        _score_round(g, rng)
        return
    g["current"] = (idx + 1) % len(g["players"])
    g["step"] = "draw"


def _end_round_no_score(g, ended_by, rng):
    for p in g["players"]:
        p["last_round"] = 0
    g["last_breakdown"] = [
        {"name": p["name"], "cards": _player_cards(p),
         "card_score": hand_score(g, i), "bonus": 0, "gained": 0}
        for i, p in enumerate(g["players"])]
    _event(g, "🂠 The deck ran out — the round ends with no scoring.")
    _after_round(g, ended_by, rng, scored=False)


def _score_round(g, rng):
    n = len(g["players"])
    card_scores = [hand_score(g, i) for i in range(n)]
    bonuses = [hand_color_bonus(g, i) for i in range(n)]
    gained = list(card_scores)
    if g["call_kind"] == "lastchance" and g["caller"] is not None:
        caller = g["caller"]
        if card_scores[caller] >= max(
                card_scores[i] for i in range(n) if i != caller):
            gained = [bonuses[i] for i in range(n)]
            gained[caller] = card_scores[caller] + bonuses[caller]
            _event(g, f"🎲 {g['players'][caller]['name']} wins the "
                      "LAST CHANCE bet!")
        else:
            gained[caller] = bonuses[caller]
            _event(g, f"🎲 {g['players'][caller]['name']} loses the "
                      "LAST CHANCE bet!")
    g["last_breakdown"] = []
    for i, p in enumerate(g["players"]):
        p["total"] += gained[i]
        p["last_round"] = gained[i]
        g["last_breakdown"].append(
            {"name": p["name"], "cards": _player_cards(p),
             "card_score": card_scores[i], "bonus": bonuses[i],
             "gained": gained[i]})
    _event(g, "🏁 Round scored: " + ", ".join(
        f"{p['name']} +{gained[i]} (total {p['total']})"
        for i, p in enumerate(g["players"])))
    _after_round(g, g["caller"] if g["caller"] is not None
                 else g["current"], rng, scored=True)


def _after_round(g, ended_by, rng, scored):
    n = len(g["players"])
    # Extra Pepper: retention, then award the round event.
    if g["expansions"].get("extra_pepper"):
        totals = [p["total"] for p in g["players"]]
        for p in g["players"]:
            if p["event"] is not None:
                trophy = EVENTS[p["event"]]["trophy"]
                keep = (p["total"] == max(totals) if trophy == "+"
                        else p["total"] == min(totals))
                if not keep:
                    _event(g, f"🌶️ {p['name']} loses "
                              f"{EVENTS[p['event']]['name']}.")
                    p["event"] = None
        if scored and g["round_event"] is not None:
            ev = EVENTS[g["round_event"]]
            target = (max(totals) if ev["trophy"] == "+"
                      else min(totals))
            leaders = [i for i in range(n) if totals[i] == target]
            if len(leaders) == 1:
                i = leaders[0]
                if g["players"][i]["event"] is None:
                    g["players"][i]["event"] = g["round_event"]
                    _event(g, f"🌶️ {g['players'][i]['name']} keeps "
                              f"{ev['name']} in front of them.")
                else:
                    g["event_choice"] = {
                        "player": i, "new": g["round_event"],
                        "ended_by": ended_by}
                    g["step"] = "event_choice"
                    _event(g, f"🌶️ {g['players'][i]['name']} must "
                              "choose which event card to keep.")
                    return
            else:
                _event(g, f"🌶️ {ev['name']} is discarded (tie).")
    _next_round_or_end(g, ended_by, rng)


def _next_round_or_end(g, ended_by, rng):
    n = len(g["players"])
    if any(p["total"] >= TARGET[n] for p in g["players"]):
        best = max((p["total"], p["last_round"]) for p in g["players"])
        winners = [p["name"] for p in g["players"]
                   if (p["total"], p["last_round"]) == best]
        g["winners"] = winners[:1]
        g["winner"] = winners[0]
        g["phase"] = "game_end"
        g["step"] = "draw"
        _event(g, f"🏆 {g['winner']} wins Sea Salt and Paper!")
        return
    _start_round(g, (ended_by + 1) % n, rng)


def _instant_win(g, idx):
    p = g["players"][idx]
    g["winners"] = [p["name"]]
    g["winner"] = p["name"]
    g["phase"] = "game_end"
    g["last_breakdown"] = [
        {"name": q["name"], "cards": _player_cards(q),
         "card_score": hand_score(g, i), "bonus": 0, "gained": 0}
        for i, q in enumerate(g["players"])]
    _event(g, f"🧜 {p['name']} places the mermaids and wins "
              "the game instantly!")


def _play_duo_effect(g, idx, a, b, kind, rng):
    p = g["players"][idx]
    events = events_for(g, idx)
    if kind == "crab":
        piles = [0, 1] if "hermit" in events else None
        g["pending"] = {"piles": piles or [0, 1],
                        "hermit": "hermit" in events}
        g["step"] = "crab_pile"
        _event(g, f"🦀 {p['name']} plays a crab pair.")
    elif kind == "boat":
        g["extra_turns"] += 1
        _event(g, f"⛵ {p['name']} plays a boat pair — extra turn!")
        _after_effect(g, rng)
    elif kind == "fish":
        n = 2 if "sunfish" in events else 1
        _draw_top(g, idx, n)
        _event(g, f"🐟 {p['name']} plays a fish pair and draws {n}.")
        _after_effect(g, rng)
    elif kind == "swimmer_shark":
        g["step"] = "steal_target"
        _event(g, f"🦈 {p['name']} plays swimmer + shark!")
    elif kind == "swimmer_jellyfish":
        hit = []
        for i, q in enumerate(g["players"]):
            if i != idx and not _immune(g, i):
                q["restricted"] = True
                hit.append(q["name"])
        _event(g, f"🪼 {p['name']} plays swimmer + jellyfish — "
                  + (", ".join(hit) + " draw-only next turn."
                     if hit else "nobody is affected."))
        _after_effect(g, rng)
    elif kind == "lobster_crab":
        cards = []
        for _ in range(min(5, len(g["deck"]))):
            cards.append(g["deck"].pop())
        g["pending"] = {"cards": cards}
        g["step"] = "lobster_pick"
        _event(g, f"🦞 {p['name']} plays lobster + crab.")
        if not cards:
            _after_effect(g, rng)
    elif kind == "swimmer_pair":
        g["step"] = "rodeo_target"
        _event(g, f"🤠 {p['name']} plays a swimmer pair (Water Rodeo)!")
    elif kind == "shark_pair":
        g["step"] = "steal_pair"
        _event(g, f"🤠 {p['name']} plays a shark pair (Water Rodeo)!")
    else:
        _after_effect(g, rng)


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    action_id = str(action_id)
    if g["phase"] == "lobby":
        if action_id in ("toggle_extra_salt", "toggle_extra_pepper"):
            name = action_id[len("toggle_"):]
            return set_option(g, name,
                              not g["expansions"].get(name))
        return "game is not in play"
    if g["phase"] != "play":
        return "game is not in play"
    idx = actor_index(g)
    if player_index != idx:
        return "not your turn"
    p = g["players"][idx]
    valid = {o["id"] for o in pending_options(g)}
    if action_id not in valid:
        return "that move is not available now"
    step = g["step"]

    if g.get("event_choice"):
        choice = g["event_choice"]
        if action_id == "keep_new":
            p["event"] = choice["new"]
        _event(g, f"🌶️ {p['name']} keeps "
                  f"{EVENTS[p['event']]['name']}.")
        ended_by = choice["ended_by"]
        g["event_choice"] = None
        _next_round_or_end(g, ended_by, rng)
        return None

    if step == "draw":
        if action_id == "draw_restricted":
            p["restricted"] = False
            _draw_top(g, idx, 1)
            _event(g, f"🪼 {p['name']} draws one card (jellyfish) "
                      "and their turn ends.")
            _finish_turn(g, rng)
        elif action_id == "draw_deck":
            drawn = []
            for _ in range(min(2, len(g["deck"]))):
                drawn.append(g["deck"].pop())
            if len(drawn) == 2:
                g["drawn"] = drawn
                g["step"] = "discard_one"
            elif drawn:
                p["hand"].append(drawn[0])
                g["step"] = "play"
            else:
                return "the deck is empty"
        else:  # take0 / take1
            pile = int(action_id[-1])
            cid = g["discards"][pile].pop()
            p["hand"].append(cid)
            _event(g, f"{p['name']} takes {card_label(cid)} "
                      f"from discard pile {pile + 1}.")
            g["step"] = "play"
        return None

    if step == "discard_one":
        _, cid_s, pile_s = action_id.split("_")
        cid, pile = int(cid_s), int(pile_s)
        keep = [c for c in g["drawn"] if c != cid]
        p["hand"].extend(keep)
        g["discards"][pile].append(cid)
        g["drawn"] = []
        _event(g, f"{p['name']} draws from the deck and discards "
                  f"{card_label(cid)} to pile {pile + 1}.")
        if ("dolphins" in events_for(g, idx)
                and CARDS[cid]["type"] in COLLECTORS + ("seahorse",)
                and g["deck"]):
            _draw_top(g, idx, 1)
            _event(g, f"🐬 Dolphins: {p['name']} draws a deck card.")
        g["step"] = "play"
        return None

    if step == "crab_pile":
        if action_id == "skip":
            _after_effect(g, rng)
        else:
            g["pending"]["pile"] = int(action_id[-1])
            g["step"] = "crab_pick"
        return None

    if step == "crab_pick":
        cid = int(action_id.split("_")[-1])
        pile = g["pending"]["pile"]
        g["discards"][pile].remove(cid)
        p["hand"].append(cid)
        _event(g, f"🦀 {p['name']} takes a card from discard "
                  f"pile {pile + 1}.")
        rest = [i for i in g["pending"].get("piles", [])
                if i != pile]
        if g["pending"].get("hermit") and rest:
            g["pending"] = {"piles": rest, "hermit": True}
            g["step"] = "crab_pile"
        else:
            _after_effect(g, rng)
        return None

    if step == "lobster_pick":
        cid = int(action_id.split("_")[-1])
        cards = g["pending"].get("cards", [])
        cards.remove(cid)
        p["hand"].append(cid)
        g["deck"].extend(cards)
        rng.shuffle(g["deck"])
        _event(g, f"🦞 {p['name']} keeps one of the top five cards.")
        _after_effect(g, rng)
        return None

    if step in ("steal_target", "rodeo_target", "steal_pair",
                "rodeo_own", "rodeo_theirs"):
        if action_id == "skip":
            _after_effect(g, rng)
            return None
        if step == "steal_target":
            target = int(action_id[len("target"):])
            q = g["players"][target]
            cid = rng.choice(q["hand"])
            q["hand"].remove(cid)
            p["hand"].append(cid)
            _event(g, f"🦈 {p['name']} steals a random card from "
                      f"{q['name']}!")
            _after_effect(g, rng)
        elif step == "rodeo_target":
            target = int(action_id[len("target"):])
            g["pending"] = {"target": target,
                            "peek": list(g["players"][target]["hand"])}
            g["step"] = "rodeo_own"
        elif step == "rodeo_own":
            g["pending"]["own"] = int(action_id.split("_")[-1])
            g["step"] = "rodeo_theirs"
        elif step == "rodeo_theirs":
            theirs = int(action_id.split("_")[-1])
            own = g["pending"]["own"]
            q = g["players"][g["pending"]["target"]]
            if own in p["hand"] and theirs in q["hand"]:
                p["hand"].remove(own)
                q["hand"].remove(theirs)
                p["hand"].append(theirs)
                q["hand"].append(own)
                _event(g, f"🤠 {p['name']} swaps a card with "
                          f"{q['name']}!")
            _after_effect(g, rng)
        elif step == "steal_pair":
            _, ti, gi = action_id.split("_")
            q = g["players"][int(ti)]
            grp = q["played"].pop(int(gi))
            p["played"].append(grp)
            _event(g, f"🤠 {p['name']} steals a played pair from "
                      f"{q['name']}!")
            _after_effect(g, rng)
        return None

    if step == "angelfish":
        pile = int(action_id[-1])
        cid = g["discards"][pile].pop()
        p["hand"].append(cid)
        _event(g, f"🐠 {p['name']} takes {card_label(cid)} "
                  "(Angelfish).")
        g["pending"] = {"angel_done": True}
        _finish_turn(g, rng)
        return None

    if step == "play":
        if action_id.startswith("play_") and action_id != "play_mermaids":
            _, a_s, b_s = action_id.split("_")
            a, b = int(a_s), int(b_s)
            combos = {(x, y): k for x, y, k in
                      _duo_combos(p["hand"]) + _rodeo_combos(p["hand"])}
            kind = combos.get((a, b)) or combos.get((b, a))
            if kind is None:
                return "not a duo"
            p["hand"].remove(a)
            p["hand"].remove(b)
            p["played"].append([a, b])
            _play_duo_effect(g, idx, a, b, kind, rng)
            return None
        if action_id.startswith("trio_"):
            ids = [int(x) for x in action_id.split("_")[1:]]
            for cid in ids:
                p["hand"].remove(cid)
            p["played"].append(ids)
            _event(g, f"⭐ {p['name']} plays a starfish trio "
                      "(+2, duo effect cancelled).")
            return None
        if action_id == "play_mermaids":
            need = mermaids_needed(g, idx)
            mermaids = [c for c in p["hand"]
                        if CARDS[c]["type"] == "mermaid"][:need]
            for cid in mermaids:
                p["hand"].remove(cid)
            p["played"].append(mermaids)
            _instant_win(g, idx)
            return None
        if action_id.startswith("shell_down_"):
            cid = int(action_id.split("_")[-1])
            p["hand"].remove(cid)
            p["face_down_shell"] = cid
            _event(g, f"🪸 {p['name']} places a shell face down "
                      "and is immune to attacks.")
            return None
        if action_id == "stop":
            g["caller"] = idx
            g["call_kind"] = "stop"
            _event(g, f"🛑 {p['name']} calls STOP with "
                      f"{hand_score(g, idx)} points!")
            _score_round(g, rng)
            return None
        if action_id == "lastchance":
            g["caller"] = idx
            g["call_kind"] = "lastchance"
            p["protected"] = True
            n = len(g["players"])
            g["final_queue"] = [(idx + k) % n for k in range(2, n)]
            g["current"] = (idx + 1) % n
            g["extra_turns"] = 0
            g["step"] = "draw"
            _event(g, f"🎲 {p['name']} calls LAST CHANCE with "
                      f"{hand_score(g, idx)} points! Everyone else "
                      "gets one final turn.")
            return None
        if action_id == "endturn":
            _finish_turn(g, rng)
            return None
    return "unknown action"


# ---------------------------------------------------------------- views
def render_text(g):
    exp = g.get("expansions", {})
    exp_text = "".join(
        label for key, label in
        (("extra_salt", " 🧂 Extra Salt"),
         ("extra_pepper", " 🌶️ Extra Pepper")) if exp.get(key))
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🐚 <b>Sea Salt and Paper lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS}){exp_text}\n"
                f"Players: {names}\n"
                "Tap 🙋 Join, toggle 🧂 Extra Salt / 🌶️ Extra "
                "Pepper, add NPCs if you like, then ▶️ Start game "
                "— or open the Mini App below.")
    n = len(g["players"])
    lines = [f"🐚 <b>Sea Salt and Paper</b> — round {g['round']}, "
             f"first to {TARGET.get(n, 40)}{exp_text}"]
    if g.get("round_event") is not None:
        ev = EVENTS[g["round_event"]]
        lines.append(f"🌶️ Event: {ev['name']} — {ev['text']}")
    tops = []
    for i in (0, 1):
        tops.append(card_label(g["discards"][i][-1])
                    if g["discards"][i] else "—")
    lines.append(f"Deck: {len(g['deck'])} · Discards: "
                 f"{tops[0]} | {tops[1]}")
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        played = "; ".join(
            "+".join(TYPE_LABEL[CARDS[c]["type"]] for c in grp)
            for grp in p["played"]) or "—"
        extra = ""
        if p.get("event") is not None:
            extra += f" · {EVENTS[p['event']]['name']}"
        if p.get("face_down_shell") is not None:
            extra += " · 🪸 shell face down"
        if p.get("restricted"):
            extra += " · 🪼 draw-only"
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐ {p['total']} · "
            f"🂠 {len(p['hand'])} in hand{extra}\n   {played}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON.  Hands are private: only the viewer's hand,
    revealed LAST CHANCE hands and the last round breakdown are
    sent; sub-step choices (drawn pair, crab pile, lobster five,
    rodeo peek) only go to the acting viewer."""
    idx = actor_index(g)
    players = []
    for i, p in enumerate(g["players"]):
        revealed = (g["phase"] == "game_end"
                    or (g["caller"] is not None
                        and (i == g["caller"] or p.get("protected"))))
        entry = {
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "total": p["total"],
            "last_round": p["last_round"],
            "hand_count": len(p["hand"]),
            "played": [list(grp) for grp in p["played"]],
            "event": p.get("event"),
            "face_down_shell": p.get("face_down_shell") is not None,
            "restricted": bool(p.get("restricted")),
            "protected": bool(p.get("protected")),
        }
        if i == viewer_index or revealed:
            entry["hand"] = list(p["hand"])
            entry["score"] = hand_score(g, i)
            entry["color_bonus"] = hand_color_bonus(g, i)
        players.append(entry)
    visible = set()
    for i in (0, 1):
        if g["discards"][i]:
            visible.add(g["discards"][i][-1])
    for entry in players:
        visible.update(entry.get("hand", []))
        for grp in entry["played"]:
            visible.update(grp)
    for row in g.get("last_breakdown", []):
        visible.update(row["cards"])
    mine = viewer_index == idx and idx is not None
    private = {}
    if mine:
        if g["step"] == "discard_one":
            private["drawn"] = list(g["drawn"])
            visible.update(g["drawn"])
        if g["step"] == "crab_pick":
            pile = g["pending"]["pile"]
            private["crab_cards"] = list(g["discards"][pile])
            private["crab_pile"] = pile
            visible.update(private["crab_cards"])
        if g["step"] == "lobster_pick":
            private["lobster_cards"] = list(
                g["pending"].get("cards", []))
            visible.update(private["lobster_cards"])
        if g["step"] in ("rodeo_own", "rodeo_theirs"):
            private["peek"] = list(g["pending"].get("peek", []))
            private["peek_player"] = g["pending"].get("target")
            visible.update(private["peek"])
    return {
        "phase": g["phase"], "step": g["step"],
        "current": g["current"], "actor": idx,
        "round": g["round"],
        "target": TARGET.get(len(g["players"]), 40),
        "expansions": dict(g.get("expansions", {})),
        "deck_count": len(g["deck"]),
        "discards": [{"count": len(g["discards"][i]),
                      "top": (g["discards"][i][-1]
                              if g["discards"][i] else None)}
                     for i in (0, 1)],
        "players": players,
        "caller": g["caller"], "call_kind": g["call_kind"],
        "round_event": g.get("round_event"),
        "events_list": EVENTS,
        "event_choice": ({"new": g["event_choice"]["new"]}
                         if g.get("event_choice") and mine else None),
        "last_breakdown": g.get("last_breakdown", []),
        "cards": {str(cid): CARDS[cid] for cid in visible},
        "pending_options": pending_options(g) if mine else [],
        "private": private,
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC
def _npc_marginal(g, idx, cid):
    p = g["players"][idx]
    now = hand_score(g, idx)
    p["hand"].append(cid)
    try:
        return hand_score(g, idx) - now
    finally:
        p["hand"].pop()


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    p = g["players"][idx]
    opts = [o["id"] for o in pending_options(g)]
    if not opts:
        return None
    step = g["step"]
    if g.get("event_choice"):
        return "keep_new"
    if step == "draw":
        if "draw_restricted" in opts:
            return "draw_restricted"
        best, best_gain = None, 1.2  # deck draw expected value
        for i in (0, 1):
            if f"take{i}" in opts:
                gain = _npc_marginal(g, idx, g["discards"][i][-1])
                if gain > best_gain:
                    best, best_gain = f"take{i}", gain
        return best or ("draw_deck" if "draw_deck" in opts
                        else opts[0])
    if step == "discard_one":
        # Keep the card with the higher marginal value.
        scored = []
        for oid in opts:
            cid = int(oid.split("_")[1])
            keep = [c for c in g["drawn"] if c != cid][0]
            scored.append((_npc_marginal(g, idx, keep), oid))
        return max(scored)[1]
    if step == "crab_pile":
        return opts[0]
    if step == "crab_pick":
        return max(opts, key=lambda oid: _npc_marginal(
            g, idx, int(oid.split("_")[-1])))
    if step == "lobster_pick":
        return max(opts, key=lambda oid: _npc_marginal(
            g, idx, int(oid.split("_")[-1])))
    if step in ("steal_target", "rodeo_target"):
        targets = [o for o in opts if o.startswith("target")]
        if not targets:
            return "skip"
        return max(targets, key=lambda oid: len(
            g["players"][int(oid[len("target"):])]["hand"]))
    if step == "rodeo_own":
        own = [o for o in opts if o.startswith("swap_own_")]
        if not own:
            return "skip"
        worst = min(own, key=lambda oid: _npc_marginal(
            g, idx, int(oid.split("_")[-1])))
        return worst
    if step == "rodeo_theirs":
        theirs = [o for o in opts if o.startswith("swap_theirs_")]
        if not theirs:
            return "skip"
        return max(theirs, key=lambda oid: _npc_marginal(
            g, idx, int(oid.split("_")[-1])))
    if step == "steal_pair":
        pairs = [o for o in opts if o.startswith("stealpair_")]
        return pairs[0] if pairs else "skip"
    if step == "angelfish":
        return opts[0]
    if step == "play":
        if "play_mermaids" in opts:
            return "play_mermaids"
        score = hand_score(g, idx)
        threshold = call_threshold(g, idx)
        # Play useful duos first (boat/fish/crab/lobster/jelly/
        # steal/rodeo), trios when a starfish would otherwise sit.
        plays = [o for o in opts if o.startswith("play_")]
        trios = [o for o in opts if o.startswith("trio_")]
        if plays and rng.random() < 0.9:
            return rng.choice(plays)
        if trios and score + 2 >= threshold:
            return trios[0]
        if score >= threshold and g["caller"] is None:
            if score >= threshold + 3 or len(g["deck"]) < 8:
                return ("lastchance" if "lastchance" in opts
                        else "stop" if "stop" in opts else "endturn")
            if score >= threshold + 1 and rng.random() < 0.5:
                return "stop" if "stop" in opts else "lastchance"
        if trios and rng.random() < 0.4:
            return trios[0]
        if plays:
            return plays[0]
        return "endturn"
    return opts[0]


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
    "🐚 <b>Sea Salt and Paper</b> (2-4 players) — collect origami "
    "sea creatures, play duos for effects, and call the round "
    "before your rivals outscore you.\n"
    "• Your turn: draw <b>2 cards from the deck</b>, keep 1 and "
    "discard the other to a discard pile (fill an empty pile), "
    "<b>or</b> take the top card of a discard pile. Then you may "
    "play duos, then end your turn or call the round.\n"
    "• Duos (1 pt each, played or not): 🦀 crab pair = take a "
    "chosen card from a discard pile; ⛵ boat pair = another "
    "turn; 🐟 fish pair = draw a deck card; 🏊+🦈 swimmer+shark "
    "= steal a random card from a hand.\n"
    "• Collectors: 🐚 shells 0/2/4/6/8/10, 🐙 octopuses "
    "0/3/6/9/12, 🐧 penguins 1/3/5, ⚓ sailors 0/5. Multipliers: "
    "🗼 1/boat, 🐠 1/fish, 🐧 colony 2/penguin, 🧑‍✈️ captain "
    "3/sailor. 🧜 Each mermaid scores 1 per card of your most "
    "plentiful colour (a different colour per mermaid); placing "
    "all 4 mermaids wins the game instantly.\n"
    "• At <b>7+ points</b> you may call 🛑 <b>STOP</b> (everyone "
    "scores their cards) or 🎲 <b>LAST CHANCE</b> (everyone else "
    "gets a final turn; if you still lead or tie you score your "
    "cards + colour bonus and they score only their colour "
    "bonus — otherwise you score only your colour bonus). "
    "Colour bonus = cards in your most plentiful colour. If the "
    "deck runs out, the round scores nothing.\n"
    "• First to <b>40/35/30</b> points (2/3/4 players) wins.\n"
    "• 🧂 <b>Extra Salt</b> (lobby toggle): 🪼 jellyfish+swimmer "
    "makes rivals draw-only next turn; 🦞 lobster+crab picks 1 "
    "of the top 5 deck cards; 🦀 cast of crabs = 1/crab; ⭐ "
    "starfish trio = duo +2 but no effect; 🐴 seahorse = wild "
    "collector card.\n"
    "• 🌶️ <b>Extra Pepper</b> (lobby toggle): an event card "
    "changes the rules each round, then goes to the highest- or "
    "lowest-total player and applies only to them while they "
    "stay there.\n"
    "Commands: /seasaltpaper /seasaltpaper_join "
    "/seasaltpaper_join_npc /seasaltpaper_salt "
    "/seasaltpaper_pepper /seasaltpaper_start "
    "/seasaltpaper_act &lt;action&gt; /seasaltpaper_cancel "
    "/seasaltpaper_rules /seasaltpaper_rematch — or tap the "
    "cards in the Mini App."
)
