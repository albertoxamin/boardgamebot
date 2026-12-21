"""Biomos engine (FB-0313, tutorial/rulebook FB-0322).

Pure, serialisable-dict engine for Biomos (Gricha German, Subverti /
North Star Games, 2023), following the North Star rulebook Annalisa
attached (assets/biomos/rulebook.pdf, 3.7 MB) and the Board Game
Arena implementation she linked (table 966466495; client art and
data in sources/biomos/bga/, release 240903-1820).

Standard mode (the rulebook's name for BGA's advanced side): each
planet board is a ring of 14 spaces -- a 12-token sliding track plus
2 fixed "additional" spaces whose tokens can never slide -- plus a
separate Moon space, 15 tokens per player (60 tokens = 4 full
boards).  60 terrain tokens (12 each ocean/desert/forest/mountain/
glacier, BGA type order 1-5), a face-up pool of 5 refilled from the
Cosmic Pouch when empty, 4 basic biomes face up (deck of 30, replaced
when claimed) and 4 giant biomes face up (not replaced; BGA sheet
has 10 giant cards, the North Star rulebook says 9 + Black Hole --
the BGA 10 are used here, see INTEGRATION-biomos.md).

Turn: take 1 pool token, place it (insert anywhere in the sliding
track -- existing tokens keep their relative order, exactly what
sliding in the well allows -- or into a fixed space, or form your
Moon), then optionally trigger one Planetary Event (irrigate a
desert next to an ocean into a forest, freeze an ocean next to a
mountain into a glacier, expand a desert onto an adjacent terrain,
or break a glacier for a random pouch token; the replacement is
searched from the pouch before the old token goes back, so the
event is impossible if the pouch lacks it), then optionally claim
1 biome card whose exact terrain sequence (joker = any terrain)
appears consecutively around your ring, wrap-around included.
Forming the Moon replaces the event: you may pick up any one ring
token and put it in any free space.  The game ends when every
board (ring + Moon) is full: biome points + 3 per ring token
matching your Moon + planet bonus (1 per forest, plus 1 per token
of your planet type; the forest planet scores 2 per forest).
Ties go to the planet with the most different terrain types.

Card patterns/points were transcribed cell by cell from the BGA
sheets (biomes.jpg 15x2, bigbiomes.jpg 10x1); every pattern is a
palindrome, so ring direction does not matter.  Planet types and
bonuses come from the BGA client (board1 forest, board2 mountain,
board3 desert, board4 glacier).

Simplifications, honestly: Family mode (no fixed spaces/events/
planet bonus, last-player starting token) and the solo Black Hole
mode are not implemented; planet boards are dealt at random instead
of chosen; claimed biomes stay face up (the rulebook allows keeping
them face down); live score breakdowns are shown.
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 4
TERRAINS = ("ocean", "desert", "forest", "mountain", "glacier")
TERRAIN_EMOJI = {"ocean": "🌊", "desert": "🏜️", "forest": "🌲",
                 "mountain": "⛰️", "glacier": "🧊", "joker": "⭐"}
PLANETS = ("forest", "mountain", "desert", "glacier")
TRACK_SIZE = 12          # sliding well
FIXED_SIZE = 2           # additional spaces, tokens cannot slide
POOL_SIZE = 5
TOKENS_PER_TERRAIN = 12

_O, _D, _F, _M, _G, _J = ("ocean", "desert", "forest", "mountain",
                          "glacier", "joker")

# 30 basic biomes, BGA sheet order (id 1-15 top row, 16-30 bottom):
# (pattern, points).  Transcribed from sources/biomos/bga/img/
# biomestool.jpg bottom strips, verified against biomes.jpg.
_BASIC = [
    ((_G, _G), 3), ((_D, _D), 3), ((_F, _F), 3), ((_O, _O), 3),
    ((_M, _M), 3),
    ((_G, _J, _G), 3), ((_D, _J, _D), 3), ((_F, _J, _F), 3),
    ((_O, _J, _O), 3), ((_M, _J, _M), 3),
    ((_F, _M, _M, _F), 7), ((_M, _F, _M), 5), ((_D, _G, _G, _D), 7),
    ((_G, _D, _G), 5), ((_O, _G, _O), 5),
    ((_G, _O, _O, _G), 7), ((_M, _D, _D, _M), 7), ((_D, _M, _D), 5),
    ((_F, _O, _F), 5), ((_O, _F, _F, _O), 7),
    ((_G, _M, _G), 5), ((_M, _G, _G, _M), 7), ((_F, _G, _F), 5),
    ((_G, _F, _F, _G), 7), ((_D, _F, _D), 5),
    ((_F, _D, _D, _F), 7), ((_O, _D, _O), 5), ((_D, _O, _O, _D), 7),
    ((_M, _O, _M), 5), ((_O, _M, _M, _O), 7),
]
# 10 giant biomes, BGA sheet order, all 10 points (ids 101-110).
_GIANT = [
    ((_M, _J, _M, _J, _M, _J, _M), 10),
    ((_F, _J, _F, _J, _F, _J, _F), 10),
    ((_G, _J, _G, _J, _G, _J, _G), 10),
    ((_D, _J, _D, _J, _D, _J, _D), 10),
    ((_D, _D, _D, _D), 10),
    ((_O, _O, _O, _O), 10),
    ((_O, _J, _O, _J, _O, _J, _O), 10),
    ((_G, _G, _J, _J, _G, _G), 10),
    ((_F, _F, _J, _J, _F, _F), 10),
    ((_M, _M, _J, _J, _M, _M), 10),
]


def _label(pattern, points):
    return (" ".join(TERRAIN_EMOJI[t] for t in pattern)
            + f" = {points}")


CARDS = {}
for _i, (_pat, _pts) in enumerate(_BASIC, start=1):
    CARDS[_i] = {"id": _i, "kind": "basic", "pattern": list(_pat),
                 "points": _pts, "label": _label(_pat, _pts)}
for _i, (_pat, _pts) in enumerate(_GIANT, start=1):
    CARDS[100 + _i] = {"id": 100 + _i, "kind": "giant",
                       "pattern": list(_pat), "points": _pts,
                       "label": _label(_pat, _pts)}


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "planet": None,
            "track": [], "fixed": [None] * FIXED_SIZE, "moon": None,
            "biomes": []}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "select",
            "players": [new_player(creator_id, creator_name)],
            "pool": [], "pouch": [], "selected": None,
            "basic_market": [None] * 4, "basic_deck": [],
            "giant_market": [None] * 4, "giant_unseen": 0,
            "current": 0, "starter": 0, "pending_event": None,
            "moon_pick": None, "winners": [], "winner": None,
            "final": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def _draw_pool(g, rng):
    while len(g["pool"]) < POOL_SIZE and g["pouch"]:
        g["pool"].append(g["pouch"].pop(rng.randrange(len(g["pouch"]))))


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Biomos needs 2-4 players."
    rng = rng or random
    planets = list(PLANETS)
    rng.shuffle(planets)
    for i, p in enumerate(g["players"]):
        p["planet"] = planets[i]
        p["track"] = []
        p["fixed"] = [None] * FIXED_SIZE
        p["moon"] = None
        p["biomes"] = []
    g["pouch"] = [t for t in TERRAINS
                  for _ in range(TOKENS_PER_TERRAIN)]
    rng.shuffle(g["pouch"])
    g["pool"] = []
    _draw_pool(g, rng)
    basic = list(range(1, 31))
    rng.shuffle(basic)
    g["basic_market"] = basic[:4]
    g["basic_deck"] = basic[4:]
    giant = list(range(101, 111))
    rng.shuffle(giant)
    g["giant_market"] = giant[:4]
    g["giant_unseen"] = len(giant) - 4
    g["starter"] = rng.randrange(n)
    g["current"] = g["starter"]
    g["selected"] = None
    g["pending_event"] = None
    g["moon_pick"] = None
    g["step"] = "select"
    g["phase"] = "play"
    g["winners"] = []
    g["winner"] = None
    g["final"] = None
    g["events"] = ["🌍 Biomos started — "
                   f"{g['players'][g['starter']]['name']} drafts first. "
                   "Take a terrain token from the pool!"]
    return None


def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def ring(p):
    """Ring sequence clockwise: the 2 fixed spaces, then the
    sliding track.  Empty fixed spaces stay as None and break
    adjacency; track tokens are always consecutive (they slide
    together in the well)."""
    return list(p["fixed"]) + list(p["track"])


def board_full(p):
    return (len(p["track"]) >= TRACK_SIZE
            and all(t is not None for t in p["fixed"])
            and p["moon"] is not None)


def _window_match(seq, pattern):
    return all(want == _J or want == got
               for want, got in zip(pattern, seq))


def pattern_matches(p, pattern):
    seq = ring(p)
    size = len(pattern)
    if size > len(seq):
        return False
    for start in range(len(seq)):
        window = [seq[(start + k) % len(seq)] for k in range(size)]
        if None in window:
            continue
        if _window_match(window, pattern):
            return True
    return False


def claimable(g, idx):
    """[(kind, slot, card_id)] market biomes this player matches."""
    p = g["players"][idx]
    out = []
    for kind in ("basic", "giant"):
        for slot, cid in enumerate(g[kind + "_market"]):
            if cid is not None and pattern_matches(
                    p, CARDS[cid]["pattern"]):
                out.append((kind, slot, cid))
    return out


# ------------------------------------------------------------- events
# Planetary Events 1-4 (BGA order): (target terrain, neighbour
# terrain or None, replacement terrain or "random").
EVENTS = {
    1: ("desert", "ocean", "forest"),
    2: ("ocean", "mountain", "glacier"),
    3: (None, "desert", "desert"),   # any non-desert next to desert
    4: ("glacier", None, "random"),
}
EVENT_LABEL = {
    1: "💧 Irrigate: desert next to ocean → forest",
    2: "❄️ Freeze: ocean next to mountain → glacier",
    3: "🏜️ Expand desert onto an adjacent terrain",
    4: "💥 Break a glacier for a random pouch token",
}


def _adjacent(seq, i, terrain):
    n = len(seq)
    return seq[(i - 1) % n] == terrain or seq[(i + 1) % n] == terrain


def event_targets(g, idx, event_no):
    """Ring indices the event can target (empty if the pouch lacks
    the replacement token, per the rulebook)."""
    target, neighbour, replacement = EVENTS[event_no]
    if replacement != "random" and replacement not in g["pouch"]:
        return []
    if replacement == "random" and not g["pouch"]:
        return []
    seq = ring(g["players"][idx])
    out = []
    for i, tok in enumerate(seq):
        if tok is None:
            continue
        if event_no == 3:
            if tok == "desert":
                continue
        elif tok != target:
            continue
        if neighbour and not _adjacent(seq, i, neighbour):
            continue
        out.append(i)
    return out


def _ring_set(p, ring_idx, terrain):
    if ring_idx < FIXED_SIZE:
        p["fixed"][ring_idx] = terrain
    else:
        p["track"][ring_idx - FIXED_SIZE] = terrain


def _ring_pop(p, ring_idx):
    if ring_idx < FIXED_SIZE:
        tok = p["fixed"][ring_idx]
        p["fixed"][ring_idx] = None
        return tok
    return p["track"].pop(ring_idx - FIXED_SIZE)


# ------------------------------------------------------------ scoring

def score_breakdown(g, idx):
    p = g["players"][idx]
    seq = [t for t in ring(p) if t is not None]
    biomes = sum(CARDS[cid]["points"] for cid in p["biomes"])
    moon = 3 * seq.count(p["moon"]) if p["moon"] else 0
    forests = seq.count("forest")
    if p["planet"] == "forest":
        planet = 2 * forests
    elif p["planet"]:
        planet = forests + seq.count(p["planet"])
    else:
        planet = 0
    return {"biomes": biomes, "moon": moon, "planet": planet,
            "total": biomes + moon + planet,
            "types": len(set(seq))}


def scores(g):
    return [score_breakdown(g, i)["total"]
            for i in range(len(g["players"]))]


def _finish(g):
    g["phase"] = "game_end"
    g["step"] = "select"
    g["final"] = [score_breakdown(g, i)
                  for i in range(len(g["players"]))]
    best = max((f["total"], f["types"]) for f in g["final"])
    tied = [i for i, f in enumerate(g["final"])
            if (f["total"], f["types"]) == best]
    g["winner"] = tied[0] if len(tied) == 1 else None
    g["winners"] = [g["players"][i]["name"] for i in tied]
    _event(g, "🏆 Game end — " + ", ".join(
        f"{p['name']} {g['final'][i]['total']}"
        for i, p in enumerate(g["players"]))
        + ". " + (f"{g['winners'][0]} wins!"
                  if len(tied) == 1 else "It's a tie!"))


def _to_biome_step(g, rng=None):
    """Claim step, auto-skipped when nothing matches."""
    if claimable(g, g["current"]):
        g["step"] = "biome"
    else:
        _end_turn(g, rng)


def _end_turn(g, rng=None):
    g["selected"] = None
    g["pending_event"] = None
    g["moon_pick"] = None
    if all(board_full(p) for p in g["players"]):
        _finish(g)
        return
    g["current"] = (g["current"] + 1) % len(g["players"])
    g["step"] = "select"
    if not g["pool"]:
        # New round: 5 fresh tokens from the Cosmic Pouch.
        _draw_pool(g, rng or random)


# ------------------------------------------------------------ options

def pending_options(g):
    opts = []
    idx = actor_index(g)
    if idx is None:
        return opts
    p = g["players"][idx]
    step = g["step"]
    if step == "select":
        for i, tok in enumerate(g["pool"]):
            opts.append({"id": f"take{i}", "enabled": True,
                         "label": f"{TERRAIN_EMOJI[tok]} Take {tok}"})
    elif step == "place":
        tok = g["selected"]
        em = TERRAIN_EMOJI.get(tok, "•")
        if len(p["track"]) < TRACK_SIZE:
            for i in range(len(p["track"]) + 1):
                opts.append({"id": f"track{i}", "enabled": True,
                             "label": f"{em} Slide into track "
                                      f"position {i + 1}"})
        for i, cur in enumerate(p["fixed"]):
            if cur is None:
                opts.append({"id": f"fixed{i}", "enabled": True,
                             "label": f"{em} Fixed space {i + 1} "
                                      "(cannot slide later)"})
        if p["moon"] is None:
            opts.append({"id": "moon", "enabled": True,
                         "label": f"🌙 Form your Moon with {tok} "
                                  "(+3 per matching ring token)"})
        opts.append({"id": "cancel", "enabled": True,
                     "label": "↩️ Put it back, choose another"})
    elif step == "moonmove":
        if g["moon_pick"] is None:
            seq = ring(p)
            for i, tok in enumerate(seq):
                if tok is not None:
                    opts.append({"id": f"pick{i}", "enabled": True,
                                 "label": f"{TERRAIN_EMOJI[tok]} Move "
                                          f"the {tok} (ring {i + 1})"})
            opts.append({"id": "skipmove", "enabled": True,
                         "label": "✅ Don't move a token"})
        else:
            tok = ring(p)[g["moon_pick"]]
            em = TERRAIN_EMOJI.get(tok, "•")
            # Track length after removing the picked token.
            track_len = len(p["track"]) - (
                0 if g["moon_pick"] < FIXED_SIZE else 1)
            if track_len < TRACK_SIZE:
                for i in range(track_len + 1):
                    opts.append({"id": f"totrack{i}", "enabled": True,
                                 "label": f"{em} To track position "
                                          f"{i + 1}"})
            for i, cur in enumerate(p["fixed"]):
                if cur is None and i != g["moon_pick"]:
                    opts.append({"id": f"tofixed{i}", "enabled": True,
                                 "label": f"{em} To fixed space "
                                          f"{i + 1}"})
            opts.append({"id": "cancelmove", "enabled": True,
                         "label": "↩️ Pick a different token"})
    elif step == "event":
        for no in (1, 2, 3, 4):
            if event_targets(g, idx, no):
                opts.append({"id": f"event{no}", "enabled": True,
                             "label": EVENT_LABEL[no]})
        opts.append({"id": "noevent", "enabled": True,
                     "label": "✅ No Planetary Event"})
    elif step == "event_target":
        no = g["pending_event"]
        seq = ring(p)
        for i in event_targets(g, idx, no):
            tok = seq[i]
            opts.append({"id": f"target{i}", "enabled": True,
                         "label": f"{TERRAIN_EMOJI[tok]} {tok} "
                                  f"(ring {i + 1})"})
        opts.append({"id": "cancelevent", "enabled": True,
                     "label": "↩️ Choose a different event"})
    elif step == "biome":
        for kind, slot, cid in claimable(g, idx):
            opts.append({"id": f"claim_{kind}{slot}", "enabled": True,
                         "label": f"🌿 Claim {kind} biome "
                                  f"{CARDS[cid]['label']}"})
        opts.append({"id": "skipbiome", "enabled": True,
                     "label": "✅ Claim no biome — end turn"})
    return opts


# -------------------------------------------------------------- apply

def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    if g["phase"] != "play":
        return "game is not in play"
    if player_index != g["current"]:
        return "not your turn"
    p = g["players"][player_index]
    action_id = str(action_id)
    step = g["step"]

    if step == "select":
        if not action_id.startswith("take"):
            return "take a terrain token from the pool"
        try:
            i = int(action_id[4:])
        except ValueError:
            return "unknown token"
        if not 0 <= i < len(g["pool"]):
            return "that token is not in the pool"
        g["selected"] = g["pool"].pop(i)
        g["step"] = "place"
        _event(g, f"{TERRAIN_EMOJI[g['selected']]} {p['name']} took "
                  f"a {g['selected']}.")
        return None

    if step == "place":
        tok = g["selected"]
        if tok is None:
            return "no token selected"
        if action_id == "cancel":
            g["pool"].append(tok)
            g["selected"] = None
            g["step"] = "select"
            return None
        if action_id == "moon":
            if p["moon"] is not None:
                return "your Moon is already formed"
            p["moon"] = tok
            g["selected"] = None
            g["moon_pick"] = None
            g["step"] = "moonmove"
            _event(g, f"🌙 {p['name']} formed their Moon "
                      f"({TERRAIN_EMOJI[tok]} {tok})!")
            if not any(t is not None for t in ring(p)):
                _to_biome_step(g, rng)
            return None
        if action_id.startswith("fixed"):
            try:
                i = int(action_id[5:])
            except ValueError:
                return "unknown fixed space"
            if i not in range(FIXED_SIZE) or p["fixed"][i] is not None:
                return "that fixed space is taken"
            p["fixed"][i] = tok
        elif action_id.startswith("track"):
            try:
                i = int(action_id[5:])
            except ValueError:
                return "unknown track position"
            if len(p["track"]) >= TRACK_SIZE:
                return "your track is full"
            if not 0 <= i <= len(p["track"]):
                return "unknown track position"
            p["track"].insert(i, tok)
        else:
            return "place the token on your planet"
        g["selected"] = None
        _event(g, f"{TERRAIN_EMOJI[tok]} {p['name']} placed "
                  f"{tok} on their planet.")
        g["step"] = "event"
        if not any(event_targets(g, player_index, no)
                   for no in (1, 2, 3, 4)):
            _to_biome_step(g, rng)
        return None

    if step == "moonmove":
        if action_id == "skipmove" and g["moon_pick"] is None:
            _to_biome_step(g, rng)
            return None
        if action_id == "cancelmove":
            g["moon_pick"] = None
            return None
        if g["moon_pick"] is None:
            if not action_id.startswith("pick"):
                return "pick a token to move, or skip"
            try:
                i = int(action_id[4:])
            except ValueError:
                return "unknown token"
            seq = ring(p)
            if not 0 <= i < len(seq) or seq[i] is None:
                return "no token there"
            g["moon_pick"] = i
            return None
        # Destination chosen: lift the picked token, drop it there.
        src = g["moon_pick"]
        if action_id.startswith("tofixed"):
            try:
                i = int(action_id[7:])
            except ValueError:
                return "unknown fixed space"
            if i not in range(FIXED_SIZE) or p["fixed"][i] is not None:
                return "that fixed space is taken"
            tok = _ring_pop(p, src)
            p["fixed"][i] = tok
        elif action_id.startswith("totrack"):
            try:
                i = int(action_id[7:])
            except ValueError:
                return "unknown track position"
            track_len = len(p["track"]) - (0 if src < FIXED_SIZE else 1)
            if track_len >= TRACK_SIZE:
                return "your track is full"
            if not 0 <= i <= track_len:
                return "unknown track position"
            tok = _ring_pop(p, src)
            p["track"].insert(i, tok)
        else:
            return "choose where the token goes"
        g["moon_pick"] = None
        _event(g, f"🌙 {p['name']} moved a {tok} thanks to their Moon.")
        _to_biome_step(g, rng)
        return None

    if step == "event":
        if action_id == "noevent":
            _to_biome_step(g, rng)
            return None
        if action_id.startswith("event"):
            try:
                no = int(action_id[5:])
            except ValueError:
                return "unknown event"
            if no not in EVENTS or not event_targets(g, player_index, no):
                return "that Planetary Event is not possible"
            g["pending_event"] = no
            g["step"] = "event_target"
            return None
        return "trigger a Planetary Event or skip"

    if step == "event_target":
        if action_id == "cancelevent":
            g["pending_event"] = None
            g["step"] = "event"
            return None
        if not action_id.startswith("target"):
            return "choose the token the event hits"
        try:
            i = int(action_id[6:])
        except ValueError:
            return "unknown token"
        no = g["pending_event"]
        if i not in event_targets(g, player_index, no):
            return "that token cannot be hit by this event"
        old = ring(p)[i]
        replacement = EVENTS[no][2]
        if replacement == "random":
            new = g["pouch"].pop(rng.randrange(len(g["pouch"])))
        else:
            g["pouch"].remove(replacement)
            new = replacement
        g["pouch"].append(old)   # old token returns after the draw
        _ring_set(p, i, new)
        g["pending_event"] = None
        _event(g, f"✨ {p['name']}: {EVENT_LABEL[no]} — "
                  f"{old} became {new}.")
        _to_biome_step(g, rng)
        return None

    if step == "biome":
        if action_id == "skipbiome":
            _end_turn(g, rng)
            return None
        for kind, slot, cid in claimable(g, player_index):
            if action_id == f"claim_{kind}{slot}":
                p["biomes"].append(cid)
                if kind == "basic":
                    g["basic_market"][slot] = (
                        g["basic_deck"].pop() if g["basic_deck"]
                        else None)
                else:
                    g["giant_market"][slot] = None
                _event(g, f"🌿 {p['name']} claimed a {kind} biome "
                          f"({CARDS[cid]['label']})!")
                _end_turn(g, rng)
                return None
        return "claim a biome you match, or skip"

    return "unknown step"


# -------------------------------------------------------------- views

def _ring_text(p):
    cells = []
    for i, tok in enumerate(ring(p)):
        cells.append(TERRAIN_EMOJI[tok] if tok else "▫️")
        if i == FIXED_SIZE - 1:
            cells.append("·")
    return " ".join(cells)


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🌍 <b>Biomos lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Biomos, add NPCs if you like, then "
                "▶️ Start game — or open the Mini App below.")
    lines = ["🌍 <b>Biomos</b> — pool: "
             + (" ".join(TERRAIN_EMOJI[t] for t in g["pool"]) or "—")]
    for kind in ("basic", "giant"):
        cards = []
        for cid in g[kind + "_market"]:
            cards.append(CARDS[cid]["label"] if cid is not None
                         else "▫️")
        lines.append(f"{'🌿' if kind == 'basic' else '🌋'} "
                     + " · ".join(cards))
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        bd = score_breakdown(g, i)
        moon = (f"🌙{TERRAIN_EMOJI[p['moon']]}" if p["moon"]
                else "🌙▫️")
        lines.append(
            f"{turn}<b>{p['name']}</b> ({p['planet']} planet) "
            f"⭐ {bd['total']} · {moon}\n   {_ring_text(p)}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: pouch and deck order stay hidden (counts only)."""
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "planet": p["planet"],
            "track": list(p["track"]), "fixed": list(p["fixed"]),
            "moon": p["moon"], "biomes": list(p["biomes"]),
            "score": score_breakdown(g, i),
        })
    visible = set()
    for kind in ("basic", "giant"):
        visible.update(cid for cid in g[kind + "_market"]
                       if cid is not None)
    for p in g["players"]:
        visible.update(p["biomes"])
    pouch_counts = {t: g["pouch"].count(t) for t in TERRAINS}
    return {
        "phase": g["phase"], "step": g["step"],
        "current": g["current"], "actor": actor_index(g),
        "starter": g["starter"], "pool": list(g["pool"]),
        "selected": g["selected"],
        "pending_event": g["pending_event"],
        "moon_pick": g["moon_pick"],
        "basic_market": list(g["basic_market"]),
        "giant_market": list(g["giant_market"]),
        "basic_deck_left": len(g["basic_deck"]),
        "giant_unseen": g["giant_unseen"],
        "pouch_counts": pouch_counts,
        "claimable": [f"{kind}{slot}"
                      for kind, slot, _ in claimable(g, g["current"])]
                     if g["phase"] == "play" else [],
        "players": players,
        "cards": {str(cid): CARDS[cid] for cid in visible},
        "pending_options": pending_options(g),
        "winners": g["winners"], "winner": g["winner"],
        "final": g["final"], "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _pattern_progress(seq, pattern):
    """Best fraction of a pattern already consecutive in the ring."""
    need = [t for t in pattern if t != _J]
    if not need or not seq:
        return 0.0
    best = 0
    for start in range(len(seq)):
        got = 0
        for k, want in enumerate(pattern):
            tok = seq[(start + k) % len(seq)]
            if tok is not None and (want == _J or want == tok):
                if want != _J:
                    got += 1
            else:
                break
        best = max(best, got)
    return best / len(need)


def _board_value(g, idx):
    """Heuristic planet value: banked score + claimable biome +
    progress towards the market biomes + moon/planet upside."""
    p = g["players"][idx]
    bd = score_breakdown(g, idx)
    value = bd["total"] * 1.0
    claims = claimable(g, idx)
    if claims:
        value += max(CARDS[cid]["points"] for _, _, cid in claims)
    seq = ring(p)
    progress = []
    for kind in ("basic", "giant"):
        for cid in g[kind + "_market"]:
            if cid is None:
                continue
            card = CARDS[cid]
            if pattern_matches(p, card["pattern"]):
                continue
            progress.append(card["points"]
                            * _pattern_progress(seq, card["pattern"]) ** 2)
    progress.sort(reverse=True)
    value += 0.35 * sum(progress[:3])
    ring_tokens = [t for t in seq if t is not None]
    if p["moon"] is None and ring_tokens:
        # A future Moon is worth ~3 per token of your commonest type.
        value += 0.8 * max(ring_tokens.count(t) for t in TERRAINS)
    value += 0.15 * len(set(ring_tokens))
    return value


def _simulate(g, idx, action, rng):
    clone = copy.deepcopy(g)
    if apply_action(clone, idx, action, rng=rng):
        return None
    return clone


def _best_action(g, idx, actions, rng, lookahead_place=False):
    best, best_value = None, None
    for action in actions:
        clone = _simulate(g, idx, action, rng)
        if clone is None:
            continue
        if lookahead_place and clone["step"] == "place":
            places = [o["id"] for o in pending_options(clone)
                      if o["id"] != "cancel"]
            value = max((_board_value(_simulate(clone, idx, a, rng), idx)
                         for a in places
                         if _simulate(clone, idx, a, rng) is not None),
                        default=-1e9)
        else:
            value = _board_value(clone, idx)
        if best_value is None or value > best_value + 1e-9:
            best, best_value = action, value
    return best, best_value


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    opts = [o["id"] for o in pending_options(g) if o.get("enabled", True)]
    if not opts:
        return None
    step = g["step"]
    if step == "select":
        action, _ = _best_action(g, idx, opts, rng,
                                 lookahead_place=True)
        return action or opts[0]
    if step == "place":
        action, _ = _best_action(
            g, idx, [o for o in opts if o != "cancel"], rng)
        return action or opts[0]
    if step == "moonmove":
        if g["moon_pick"] is None:
            # Value of each pick = best destination afterwards.
            best, best_value = "skipmove", _board_value(g, idx)
            for action in [o for o in opts if o.startswith("pick")]:
                clone = _simulate(g, idx, action, rng)
                if clone is None:
                    continue
                dests = [o["id"] for o in pending_options(clone)
                         if o["id"] != "cancelmove"]
                _, value = _best_action(clone, idx, dests, rng)
                if value is not None and value > best_value + 0.05:
                    best, best_value = action, value
            return best
        action, _ = _best_action(
            g, idx, [o for o in opts if o != "cancelmove"], rng)
        return action or opts[0]
    if step == "event":
        # Only trigger an event that actually improves the planet;
        # breaking a glacier is a gamble, demand a bigger gain.
        best, best_value = "noevent", _board_value(g, idx)
        for action in [o for o in opts if o.startswith("event")]:
            clone = _simulate(g, idx, action, rng)
            if clone is None:
                continue
            targets = [o["id"] for o in pending_options(clone)
                       if o["id"].startswith("target")]
            if action == "event4":
                # Expected value: average over pouch draws is hard
                # to simulate; value removing the glacier itself.
                values = []
                for target in targets:
                    trial = copy.deepcopy(clone)
                    ring_idx = int(target[6:])
                    old = ring(trial["players"][idx])[ring_idx]
                    for new in TERRAINS:
                        if new in trial["pouch"]:
                            t2 = copy.deepcopy(trial)
                            t2["pouch"].remove(new)
                            t2["pouch"].append(old)
                            _ring_set(t2["players"][idx], ring_idx, new)
                            values.append(_board_value(t2, idx))
                value = sum(values) / len(values) if values else None
                margin = 0.6
            else:
                _, value = _best_action(clone, idx, targets, rng)
                margin = 0.05
            if value is not None and value > best_value + margin:
                best, best_value = action, value
        return best
    if step == "event_target":
        action, _ = _best_action(
            g, idx, [o for o in opts if o != "cancelevent"], rng)
        return action or opts[0]
    if step == "biome":
        claims = [o for o in opts if o.startswith("claim_")]
        if not claims:
            return "skipbiome"
        def points(action):
            kind = "giant" if "_giant" in action else "basic"
            slot = int(action[-1])
            return CARDS[g[kind + "_market"][slot]]["points"]
        return max(claims, key=points)
    return opts[0]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act or
    the game ends.  on_step (NPC replay ticks) is called once before
    the first NPC decision, then after each decision."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 4000:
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
    "🌍 <b>Biomos</b> (2-4 players) — draft terrain tokens and "
    "build the planet with the most points.\n"
    "• Setup: 60 tokens (12 each 🌊 ocean, 🏜️ desert, 🌲 forest, "
    "⛰️ mountain, 🧊 glacier) in the Cosmic Pouch, 5 face up in "
    "the pool; 4 basic + 4 giant biome cards face up. Your planet "
    "is a ring of 14 spaces (a 12-token sliding track + 2 fixed "
    "spaces) plus a Moon space.\n"
    "• Your turn: take 1 pool token (the pool refills to 5 from "
    "the pouch when empty) and place it — slide it into the track "
    "anywhere (placed tokens keep their order), into a fixed space "
    "(it can never slide again), or form your Moon.\n"
    "• Then optionally trigger one Planetary Event: 💧 desert "
    "next to ocean → forest, ❄️ ocean next to mountain → glacier, "
    "🏜️ expand a desert onto an adjacent token, 💥 break a "
    "glacier for a random pouch token. Forming your Moon replaces "
    "the event: pick up any one ring token and move it anywhere.\n"
    "• Finally you may claim 1 biome card whose exact terrain "
    "sequence (⭐ = any terrain) appears consecutively around your "
    "ring, wrap-around included. Basic biomes are replaced, giant "
    "biomes are not.\n"
    "• The game ends when every planet and Moon is full. Score: "
    "biome points + 3 per ring token matching your Moon + planet "
    "bonus (1 per 🌲, plus 1 per token of your planet type; the "
    "forest planet scores 2 per 🌲). Ties go to the most "
    "different terrain types.\n"
    "Commands: /biomos /biomos_join /biomos_join_npc /biomos_start "
    "/biomos_act &lt;action&gt; /biomos_cancel /biomos_rules "
    "/biomos_rematch — or tap the board in the Mini App."
)
