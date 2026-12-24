"""Rummikub engine.

Pure, serialisable-dict engine for Rummikub (Ephraim Hertzano,
Kod Kod / Pressman; BGG 811).  BGA has no Rummikub (its
Machiavelli is the card version, no jokers/meld), so rules
follow the official Lemada rulebook
(assets/rummikub/rulebook.pdf, rummikub.com) cross-checked
with the Pressman sheet; tiles are CSS-drawn.  Standard
Sabra rules: 106 tiles (1-13 in four
colours, two copies each, plus 2 jokers), 14 tiles per rack,
initial meld of at least 30 points from the rack alone, then
free table manipulation as long as every set left on the table
is a valid run (same colour, consecutive, 3+) or group (same
number, distinct colours, 3-4).  A player who cannot or will
not play draws one tile and passes.  The round ends when a
player empties their rack; everyone else scores minus the
value of their remaining tiles (joker = 30) and the winner
gains the total.  If the pool runs out and nobody can play,
the round ends with the lowest rack value winning the
difference (standard stalemate rule).

Turn model: the client stages a whole proposed table locally
(select tiles, form/split sets, add to sets) and commits it in
one ``play`` action carrying the proposed table as tile-id
sets.  The server validates the commit as a whole: tile
multiset conserved, no table tile ends up in the rack (so a
replaced joker must be re-used in a set the same turn), at
least one rack tile reaches the table, every set valid, and
the initial meld (30+, rack tiles only, no manipulation)
before a player has melded.  ``draw`` ends the turn with a
drawn tile instead.

NPC: exact-cover branch-and-bound over candidate sets built
from the rack plus the table sets that share a colour/number
with the rack (other sets stay untouched), maximising rack
tiles played; falls back to drawing.
"""
import random
import time
from collections import Counter

MIN_PLAYERS = 2
MAX_PLAYERS = 4
RACK_SIZE = 14
INITIAL_MELD = 30
JOKER_VALUE = 30
COLORS = ("red", "blue", "black", "orange")
COLOR_EMOJI = {"red": "🔴", "blue": "🔵", "black": "⚫",
               "orange": "🟠", "joker": "🃏"}

RULES = """🧱 <b>Rummikub</b> (2-4 players)
106 tiles: 1-13 in four colours, twice each, plus 2 jokers. Everyone gets a rack of 14.
• <b>Initial meld:</b> first play must be sets from your rack totalling <b>30+</b>, without touching the table.
• <b>Sets:</b> runs (same colour, consecutive, 3+) and groups (same number, different colours, 3-4). Jokers stand for any tile.
• After melding you may <b>rearrange the whole table</b> — split runs, steal from groups, replace a joker (and re-use it the same turn) — as long as every set left is valid and at least one rack tile reaches the table.
• Can't or won't play? <b>Draw</b> one tile and pass.
• Empty your rack to win the round: others score minus their remaining tiles (joker = 30), you gain the total. Pool empty and nobody can play: lowest rack wins the difference.
Lobby: /rummikub_rounds cycles 1/3/5 rounds. Play in the Mini App: tap tiles to select, tap a set or the new-set ghost to place them, then Done."""


def tile_label(t):
    if t["c"] == "joker":
        return "🃏 Joker"
    return f"{COLOR_EMOJI[t['c']]}{t['n']}"


def rack_value(rack):
    return sum(JOKER_VALUE if t["c"] == "joker" else t["n"]
               for t in rack)


def build_pool(rng):
    pool = []
    tid = 0
    for _ in range(2):
        for c in COLORS:
            for n in range(1, 14):
                pool.append({"id": tid, "c": c, "n": n})
                tid += 1
    for _ in range(2):
        pool.append({"id": tid, "c": "joker", "n": 0})
        tid += 1
    rng.shuffle(pool)
    return pool


# ---------------------------------------------------------- set validity
def _group_value(tiles):
    """Value if tiles form a group, else None."""
    if not 3 <= len(tiles) <= 4:
        return None
    nums = {t["n"] for t in tiles if t["c"] != "joker"}
    cols = [t["c"] for t in tiles if t["c"] != "joker"]
    if len(nums) != 1 or len(set(cols)) != len(cols):
        return None
    return nums.pop() * len(tiles)


def _run_value(tiles):
    """Best value if tiles form a run, else None.

    Jokers fill gaps or extend either end (within 1-13); the
    interpretation worth most is used (matters for the initial
    meld threshold)."""
    if len(tiles) < 3:
        return None
    cols = {t["c"] for t in tiles if t["c"] != "joker"}
    nums = sorted(t["n"] for t in tiles if t["c"] != "joker")
    if len(cols) != 1 or len(set(nums)) != len(nums):
        return None
    jokers = len(tiles) - len(nums)
    span = nums[-1] - nums[0] + 1
    if span > len(tiles):
        return None
    # interval of len(tiles) covering [nums[0], nums[-1]] in 1..13
    lo_min = max(1, nums[-1] - len(tiles) + 1)
    lo_max = min(nums[0], 14 - len(tiles))
    if lo_min > lo_max:
        return None
    # value grows with lo, so take the highest legal interval
    lo = lo_max
    return sum(range(lo, lo + len(tiles)))


def set_value(tiles):
    """Points value of a valid set (best interpretation), else None."""
    vals = [v for v in (_group_value(tiles), _run_value(tiles))
            if v is not None]
    return max(vals) if vals else None


def is_valid_set(tiles):
    return set_value(tiles) is not None


def sort_tiles(tiles):
    return sorted(tiles, key=lambda t: (
        COLORS.index(t["c"]) if t["c"] in COLORS else 4, t["n"]))


def sort_set(tiles):
    """Display order: runs ascending, groups by colour."""
    if _run_value(tiles) is not None and _group_value(tiles) is None:
        real = sorted((t for t in tiles if t["c"] != "joker"),
                      key=lambda t: t["n"])
        jokers = [t for t in tiles if t["c"] == "joker"]
        if not real:
            return list(tiles)
        lo = max(1, min(real[0]["n"], 14 - len(tiles)))
        lo = min(lo, real[-1]["n"] - len(tiles) + 1) \
            if real[-1]["n"] - len(tiles) + 1 > lo else lo
        out, ji = [], 0
        have = {t["n"]: t for t in real}
        for n in range(lo, lo + len(tiles)):
            if n in have:
                out.append(have[n])
            elif ji < len(jokers):
                out.append(jokers[ji])
                ji += 1
        out.extend(jokers[ji:])
        return out
    return sort_tiles(tiles)


# ---------------------------------------------------------- game state
def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "rack": [],
            "melded": False, "score": 0, "round_score": None,
            "npc": False}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {
        "chat_id": chat_id, "phase": "lobby",
        "players": [new_player(creator_id, creator_name)],
        "pool": [], "table": [], "current_index": 0,
        "round": 0, "rounds_total": 3, "starter": 0,
        "pass_streak": 0, "events": [], "winner": None,
        "created_by": creator_id,
        "last_play": None,
    }


def _event(g, text):
    g["events"].append(text)
    del g["events"][:-30]
    return text


def toggle_option(g, name):
    if g["phase"] != "lobby":
        return "⛔ Options can only change in the lobby."
    if name == "rounds":
        g["rounds_total"] = {1: 3, 3: 5, 5: 1}[g["rounds_total"]]
        return None
    return "⛔ Unknown option."


def start_game(g, rng=None):
    if g["phase"] not in ("lobby", "game_end"):
        return "⛔ Game already started."
    if len(g["players"]) < MIN_PLAYERS:
        return f"⛔ Rummikub needs at least {MIN_PLAYERS} players."
    rng = rng or random
    for p in g["players"]:
        p["score"] = 0
    g["round"] = 0
    g["starter"] = rng.randrange(len(g["players"]))
    _start_round(g, rng)
    return None


def _start_round(g, rng):
    g["round"] += 1
    g["pool"] = build_pool(rng)
    g["table"] = []
    g["pass_streak"] = 0
    g["winner"] = None
    g["last_play"] = None
    for p in g["players"]:
        p["rack"] = sort_tiles([g["pool"].pop()
                                for _ in range(RACK_SIZE)])
        p["melded"] = False
        p["round_score"] = None
    g["current_index"] = g["starter"] % len(g["players"])
    g["phase"] = "play"
    _event(g, f"🧱 Round {g['round']}/{g['rounds_total']} — "
              f"{g['players'][g['current_index']]['name']} starts. "
              f"Initial meld {INITIAL_MELD}+.")


def actor_index(g):
    return g["current_index"] if g["phase"] == "play" else None


def current_player(g):
    i = actor_index(g)
    return g["players"][i] if i is not None else None


# ---------------------------------------------------------- moves
def _all_tiles(g, idx):
    tiles = {}
    for s in g["table"]:
        for t in s:
            tiles[t["id"]] = t
    for t in g["players"][idx]["rack"]:
        tiles[t["id"]] = t
    return tiles


def validate_play(g, idx, proposed):
    """Validate a proposed table (list of tile-id lists).

    Returns (error, new_table, new_rack, played_ids)."""
    p = g["players"][idx]
    tiles = _all_tiles(g, idx)
    table_ids = {t["id"] for s in g["table"] for t in s}
    rack_ids = {t["id"] for t in p["rack"]}
    seen = []
    for s in proposed:
        if not isinstance(s, list) or len(s) < 3:
            return ("⛔ Every set needs at least 3 tiles.",
                    None, None, None)
        seen.extend(s)
    if len(seen) != len(set(seen)):
        return "⛔ A tile is used twice.", None, None, None
    if any(not isinstance(i, int) or i not in tiles for i in seen):
        return "⛔ Unknown tile.", None, None, None
    played = set(seen) & rack_ids
    missing_table = table_ids - set(seen)
    if missing_table:
        return ("⛔ Tiles from the table must stay on the table "
                "(a replaced joker must be re-used).",
                None, None, None)
    if not played:
        return ("⛔ Play at least one tile from your rack, "
                "or draw.", None, None, None)
    new_table = []
    for s in proposed:
        st = [tiles[i] for i in s]
        if not is_valid_set(st):
            return ("⛔ Invalid set: " +
                    " ".join(tile_label(t) for t in st),
                    None, None, None)
        new_table.append(sort_set(st))
    if not p["melded"]:
        # initial meld: rack tiles only, no manipulation, 30+
        if table_ids & set(seen) != table_ids or \
                any(set(s) & table_ids for s in proposed
                    if set(s) - table_ids):
            return ("⛔ Before your initial meld you cannot "
                    "touch the table.", None, None, None)
        meld_sets = [s for s in proposed if set(s) & rack_ids]
        value = sum(set_value([tiles[i] for i in s])
                    for s in meld_sets)
        if value < INITIAL_MELD:
            return (f"⛔ Initial meld must total {INITIAL_MELD}+ "
                    f"(yours: {value}).", None, None, None)
    new_rack = [t for t in p["rack"] if t["id"] not in played]
    return None, new_table, new_rack, played


def apply_play(g, idx, proposed, rng=None):
    err, new_table, new_rack, played = validate_play(g, idx, proposed)
    if err:
        return err
    p = g["players"][idx]
    first = not p["melded"]
    p["rack"] = new_rack
    p["melded"] = True
    g["table"] = new_table
    g["pass_streak"] = 0
    g["last_play"] = {"player": idx, "tiles": sorted(played)}
    _event(g, f"🧱 {p['name']} "
              f"{'melds' if first else 'plays'} "
              f"{len(played)} tile(s), {len(new_rack)} left.")
    if not new_rack:
        _end_round(g, idx, rng or random)
    else:
        g["current_index"] = (idx + 1) % len(g["players"])
    return None


def apply_draw(g, idx, rng=None):
    p = g["players"][idx]
    if g["pool"]:
        t = g["pool"].pop()
        p["rack"] = sort_tiles(p["rack"] + [t])
        _event(g, f"🎴 {p['name']} draws ({len(p['rack'])} tiles).")
        g["pass_streak"] = 0
    else:
        _event(g, f"⏭️ {p['name']} passes (pool empty).")
        g["pass_streak"] += 1
        if g["pass_streak"] >= len(g["players"]):
            _end_round_stalemate(g, rng or random)
            return None
    g["last_play"] = {"player": idx, "tiles": []}
    g["current_index"] = (idx + 1) % len(g["players"])
    return None


def pending_options(g):
    """Options for the actor only.  ``play`` carries the staged
    table in the move body; ``draw`` needs nothing."""
    if g["phase"] != "play":
        return []
    p = g["players"][g["current_index"]]
    draw = "🎴 Draw a tile" if g["pool"] else "⏭️ Pass (pool empty)"
    play = "🧱 Play tiles" if p["melded"] else \
        f"🧱 Initial meld ({INITIAL_MELD}+)"
    return [{"id": "draw", "label": draw, "enabled": True},
            {"id": "play", "label": play, "enabled": True}]


def apply_action(g, idx, action, rng=None):
    """action: {"type": "play", "table": [[ids],...]} | {"type":"draw"}"""
    if g["phase"] != "play":
        return "⛔ No round in progress."
    if idx != g["current_index"]:
        return "⛔ Not your turn."
    if isinstance(action, str):
        action = {"type": action}
    if not isinstance(action, dict):
        return "⛔ Bad action."
    if action.get("type") == "draw":
        return apply_draw(g, idx, rng)
    if action.get("type") == "play":
        proposed = action.get("table")
        if not isinstance(proposed, list):
            return "⛔ Bad table."
        return apply_play(g, idx, proposed, rng)
    return "⛔ Unknown action."


def _end_round(g, winner_idx, rng):
    total = 0
    for i, p in enumerate(g["players"]):
        if i == winner_idx:
            continue
        v = rack_value(p["rack"])
        p["round_score"] = -v
        p["score"] -= v
        total += v
    w = g["players"][winner_idx]
    w["round_score"] = total
    w["score"] += total
    g["winner"] = winner_idx
    _event(g, f"🏆 {w['name']} empties their rack and wins "
              f"round {g['round']} (+{total})!")
    _after_round(g, rng)


def _end_round_stalemate(g, rng):
    values = [rack_value(p["rack"]) for p in g["players"]]
    low = min(values)
    winners = [i for i, v in enumerate(values) if v == low]
    total = 0
    for i, p in enumerate(g["players"]):
        if i in winners:
            continue
        diff = values[i] - low
        p["round_score"] = -diff
        p["score"] -= diff
        total += diff
    share = total // len(winners)
    for i in winners:
        g["players"][i]["round_score"] = share
        g["players"][i]["score"] += share
    g["winner"] = winners[0] if len(winners) == 1 else None
    names = ", ".join(g["players"][i]["name"] for i in winners)
    _event(g, f"🤝 Pool empty, nobody can play — {names} win(s) "
              f"round {g['round']} on lowest rack ({low}).")
    _after_round(g, rng)


def _after_round(g, rng):
    if g["round"] >= g["rounds_total"]:
        g["phase"] = "game_end"
        best = max(p["score"] for p in g["players"])
        champs = [p["name"] for p in g["players"]
                  if p["score"] == best]
        _event(g, f"👑 {' & '.join(champs)} win(s) the game "
                  f"with {best} points!")
    else:
        g["starter"] = (g["starter"] + 1) % len(g["players"])
        _start_round(g, rng)


# ---------------------------------------------------------- NPC solver
def _candidate_sets(tiles):
    """All valid sets formable from tiles, as frozensets of ids.

    Generated by shape (run intervals / group colour subsets)
    with concrete tile assignment; duplicates by id-set removed.
    Jokers are interchangeable fillers."""
    by_cn = {}
    jokers = []
    for t in tiles:
        if t["c"] == "joker":
            jokers.append(t["id"])
        else:
            by_cn.setdefault((t["c"], t["n"]), []).append(t["id"])
    out = set()

    def emit(ids):
        if len(ids) >= 3:
            out.add(frozenset(ids))

    # runs: colour + interval, real tiles where present, jokers fill
    for c in COLORS:
        for lo in range(1, 12):
            for hi in range(lo + 2, 14):
                need = [n for n in range(lo, hi + 1)
                        if not by_cn.get((c, n))]
                if len(need) > len(jokers):
                    continue
                real = [by_cn[(c, n)][0] for n in range(lo, hi + 1)
                        if by_cn.get((c, n))]
                if len(real) < 1:
                    continue
                # variants: which copy of duplicated tiles, and
                # how many jokers (interval already fixes count)
                emit(real + jokers[:len(need)])
                # second-copy variants for tiles present twice
                for n in range(lo, hi + 1):
                    ids = by_cn.get((c, n), [])
                    if len(ids) > 1:
                        emit([ids[1] if x == ids[0] else x
                              for x in real] + jokers[:len(need)])
    # groups: number + colour subset, jokers fill missing colours
    for n in range(1, 14):
        present = [c for c in COLORS if by_cn.get((c, n))]
        for size in (3, 4):
            for mask in range(1 << len(present)):
                cols = [present[i] for i in range(len(present))
                        if mask >> i & 1]
                if not cols or len(cols) > size:
                    continue
                fill = size - len(cols)
                if fill > len(jokers):
                    continue
                emit([by_cn[(c, n)][0] for c in cols]
                     + jokers[:fill])
                for c in cols:
                    ids = by_cn[(c, n)]
                    if len(ids) > 1:
                        emit([ids[1] if x == by_cn[(c, n)][0] else x
                              for x in
                              [by_cn[(cc, n)][0] for cc in cols]]
                             + jokers[:fill])
    return [sorted(s) for s in out]


def _solve(rack, table, melded, budget_s=0.2):
    """Best play: (rack_tiles_played, proposed_table_id_sets) or None.

    Exact cover of the relevant table tiles + optional rack
    tiles, maximising rack tiles played (then rack value shed).
    Relevant table sets share a colour/number/joker with the
    rack; the rest are carried over untouched.  Before the
    initial meld only rack-only sets totalling 30+ count."""
    rack_ids = {t["id"] for t in rack}
    tile_by_id = {t["id"]: t for t in rack}
    for s in table:
        for t in s:
            tile_by_id[t["id"]] = t

    if not melded:
        cands = _candidate_sets(rack)
        cand_val = [set_value([tile_by_id[x] for x in s])
                    for s in cands]
        order = sorted(range(len(cands)),
                       key=lambda i: -cand_val[i])
        cands = [cands[i] for i in order]
        cand_val = [cand_val[i] for i in order]
        # suffix bound on tiles still reachable
        suffix = [0] * (len(cands) + 1)
        for i in range(len(cands) - 1, -1, -1):
            suffix[i] = suffix[i + 1] + len(cands[i])
        best = [None]  # (tiles, value, sets)
        # greedy seed so the bound bites early
        used, chosen, value = set(), [], 0
        for i, s in enumerate(cands):
            if not set(s) & used:
                used |= set(s)
                chosen.append(s)
                value += cand_val[i]
        if value >= INITIAL_MELD:
            best[0] = (len(used), value, [list(s) for s in chosen])
        deadline = time.time() + min(budget_s, 0.5)
        nodes = [0]

        def dfs(i, used, chosen, value):
            nodes[0] += 1
            if nodes[0] % 256 == 0 and time.time() > deadline:
                return
            if value >= INITIAL_MELD and chosen:
                key = (len(used), value)
                if best[0] is None or key > best[0][:2]:
                    best[0] = (len(used), value,
                               [list(s) for s in chosen])
            if i >= len(cands):
                return
            if best[0] is not None and \
                    len(used) + suffix[i] <= best[0][0]:
                return
            s = set(cands[i])
            if not s & used:
                dfs(i + 1, used | s, chosen + [cands[i]],
                    value + cand_val[i])
            dfs(i + 1, used, chosen, value)

        dfs(0, set(), [], 0)
        if best[0] is None:
            return None
        return best[0][0], [sorted(t["id"] for t in s)
                            for s in table] + best[0][2]

    rack_joker = any(t["c"] == "joker" for t in rack)
    rack_nums = {t["n"] for t in rack}
    rack_by_color = {}
    for t in rack:
        rack_by_color.setdefault(t["c"], set()).add(t["n"])

    def touches(s):
        if rack_joker or any(t["c"] == "joker" for t in s):
            return True
        nums = [t["n"] for t in s]
        if len({t["c"] for t in s}) == 1:  # run
            have = rack_by_color.get(s[0]["c"], set())
            return any(min(nums) - 3 <= n <= max(nums) + 3
                       for n in have) or bool(rack_nums & set(nums))
        # group: same number joins it, or a same-colour tile
        # near the number can steal one tile into a run
        n = nums[0]
        return n in rack_nums or any(
            n - 3 <= rn <= n + 3
            for c in {t["c"] for t in s}
            for rn in rack_by_color.get(c, set()))

    relevant, fixed = [], []
    for s in table:
        (relevant if touches(s) else fixed).append(s)
    # cap the exact-cover universe; extra sets stay fixed
    while sum(len(s) for s in relevant) > 24 and relevant:
        fixed.append(relevant.pop())
    table_tiles = [t for s in relevant for t in s]
    table_ids = {t["id"] for t in table_tiles}
    universe = rack + table_tiles
    cands = _candidate_sets(universe)
    # Keep candidates that play a rack tile, plus rearrangements
    # contained in a single table set (run splits); mixing two
    # table sets with no rack tile never gains anything alone.
    set_id_sets = [set(t["id"] for t in s) for s in relevant]
    cands = [s for s in cands
             if set(s) & rack_ids
             or any(set(s) <= ids for ids in set_id_sets)]
    by_tile = {}
    for ci, s in enumerate(cands):
        for x in s:
            by_tile.setdefault(x, []).append(ci)
    for lst in by_tile.values():
        lst.sort(key=lambda ci: -sum(
            1 for x in cands[ci] if x in rack_ids))
    best = [None]  # (played, value_shed, sets)
    deadline = time.time() + budget_s
    nodes = [0]

    def rack_gain(s):
        ids = [x for x in s if x in rack_ids]
        return len(ids), sum(
            JOKER_VALUE if tile_by_id[x]["c"] == "joker"
            else tile_by_id[x]["n"] for x in ids)

    def dfs(uncovered, used, chosen, played, shed):
        nodes[0] += 1
        if nodes[0] % 512 == 0 and time.time() > deadline:
            return
        if not uncovered:
            # table covered: pack remaining rack tiles greedily
            # via the same candidate list (pure-rack sets only)
            rest = rack_ids - used
            extra, extra_played, extra_shed = [], 0, 0
            for s in sorted(cands, key=lambda s: -len(s)):
                ss = set(s)
                if ss <= rest:
                    extra.append(s)
                    rest -= ss
                    p_, v_ = rack_gain(s)
                    extra_played += p_
                    extra_shed += v_
            key = (played + extra_played, shed + extra_shed)
            if key[0] > 0 and (best[0] is None
                               or key > best[0][:2]):
                best[0] = (key[0], key[1],
                           [list(s) for s in chosen] + extra)
            return
        # bound: all remaining rack tiles can't beat best
        if best[0] is not None and \
                played + len(rack_ids - used) <= best[0][0]:
            return
        # MRV: uncovered table tile with fewest feasible sets
        x, x_opts = None, None
        for cand_x in uncovered:
            opts = [ci for ci in by_tile.get(cand_x, [])
                    if not set(cands[ci]) & used]
            if x_opts is None or len(opts) < len(x_opts):
                x, x_opts = cand_x, opts
                if len(opts) <= 1:
                    break
        for ci in x_opts or []:
            s = set(cands[ci])
            if s & used:
                continue
            p_, v_ = rack_gain(cands[ci])
            dfs(uncovered - s, used | s, chosen + [cands[ci]],
                played + p_, shed + v_)

    dfs(set(table_ids), set(), [], 0, 0)
    if best[0] is None:
        return None
    return best[0][0], [sorted(t["id"] for t in s)
                        for s in fixed] + best[0][2]


def npc_action(g, idx, rng=None):
    p = g["players"][idx]
    sol = _solve(p["rack"], g["table"], p["melded"])
    if sol is None:
        return {"type": "draw"}
    return {"type": "play", "table": sol[1]}


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play NPC turns until a human is to act or the game ends."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play" and \
            g["players"][g["current_index"]].get("npc"):
        if on_step is not None and not started:
            on_step(g)
            started = True
        idx = g["current_index"]
        before = len(g["events"])
        err = apply_action(g, idx, npc_action(g, idx, rng), rng)
        if err:  # solver bug safety net: draw instead of wedging
            apply_action(g, idx, {"type": "draw"}, rng)
        if events is not None:
            events.extend(g["events"][before:])
        if on_step is not None:
            on_step(g)
        guard += 1
        if guard > 500:
            break
    return g


# ---------------------------------------------------------- views
def render_text(g):
    lines = []
    if g["phase"] == "lobby":
        lines.append("🧱 <b>Rummikub</b> lobby — "
                     f"{len(g['players'])}/4 players, "
                     f"{g['rounds_total']} round(s).")
        for p in g["players"]:
            lines.append(f"• {p['name']}"
                         f"{' 🤖' if p.get('npc') else ''}")
        return "\n".join(lines)
    lines.append(f"🧱 <b>Rummikub</b> round "
                 f"{g['round']}/{g['rounds_total']} · "
                 f"pool {len(g['pool'])}")
    if g["table"]:
        for s in g["table"]:
            lines.append(" ".join(tile_label(t) for t in s))
    else:
        lines.append("(table empty)")
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if i == g["current_index"] \
            and g["phase"] == "play" else ""
        meld = "" if p["melded"] or g["phase"] != "play" \
            else " · not melded"
        rs = "" if p["round_score"] is None else \
            f" ({p['round_score']:+d})"
        lines.append(f"{turn}{p['name']}: {len(p['rack'])} tiles"
                     f"{meld} · {p['score']} pts{rs}")
    if g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board snapshot; only the viewer's rack is exposed."""
    players = []
    for i, p in enumerate(g["players"]):
        entry = {
            "name": p["name"], "npc": bool(p.get("npc")),
            "rack_count": len(p["rack"]), "melded": p["melded"],
            "score": p["score"], "round_score": p["round_score"],
            "you": i == viewer_index,
        }
        if i == viewer_index:
            entry["rack"] = p["rack"]
        players.append(entry)
    return {
        "phase": g["phase"], "round": g["round"],
        "rounds_total": g["rounds_total"],
        "pool_count": len(g["pool"]),
        "table": g["table"], "players": players,
        "actor": actor_index(g),
        "current_index": g["current_index"],
        "winner": g["winner"], "last_play": g["last_play"],
        "events": g["events"][-6:],
    }
