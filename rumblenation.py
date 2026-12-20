"""Rumble Nation engine - pure logic, no Telegram, no I/O (stdlib only).

2-4 player game by Shinichi Yogi (2019, Hobby Japan):
11 castle areas numbered 2-12, 18 soldiers each, 3 dice, tactic cards.

Deployment: on your turn roll 3 dice (one free reroll), split them into a
pair (the castle number) and a single die (ceil(value/2) soldiers), or play
one tactic card from the display (player count + 1 cards).  First player to
place all soldiers takes the highest sword chip (4, 3, 2 or 1 swords for
4, 3 or 2 players); the rest take the next chips in finishing order.
Then war resolves in castle order 2..12: most soldiers + white
reinforcements wins; ties go to the higher sword.  Winners claim the castle
value as points and send white reinforcements to each unresolved adjacent
area where they have soldiers (1 per area in 2-player games, 2 in 3-4
player games).  In 3-4 player games the runner-up takes a small castle
token worth half the value, rounded down.  Highest castle total wins;
the sword chip breaks ties.
"""
import copy
import html
import math
import random

SOLDIERS = 18
REINFORCEMENTS = 30
KYO = 4


def sword_chips(n):
    """Sword chips in play for n players: highest first (4, 3, 2, 1)."""
    return tuple(range(n, 0, -1))

REGIONS = (
    # x/y are the centres of the white hexagons printed on the board art
    # (measured off rumblenation-board.webp, 2000x1480) - the castle
    # number tokens sit on those hexes.
    {"name": "Tokuyama", "title": "徳山館", "x": 79.7, "y": 15.7, "land": (), "sea": (1,)},
    {"name": "Yonezawa", "title": "米沢城", "x": 79.2, "y": 44.5, "land": (2,), "sea": (0,)},
    {"name": "Kasugayama", "title": "春日山城", "x": 63.9, "y": 39.8, "land": (1, 3), "sea": ()},
    {"name": "Odawara", "title": "小田原城", "x": 67.7, "y": 79.8, "land": (2, 4), "sea": (8,)},
    {"name": "Kyo", "title": "京", "x": 42.4, "y": 44.5, "land": (3, 5, 6), "sea": ()},
    {"name": "Inabayama", "title": "稲葉山城", "x": 62.2, "y": 70.0, "land": (4, 6, 7), "sea": ()},
    {"name": "Kiyosu", "title": "清洲城", "x": 45.8, "y": 71.3, "land": (5, 7), "sea": ()},
    {"name": "Yoshida Koriyama", "title": "吉田郡山城", "x": 33.8, "y": 35.3,
     "land": (5, 6), "sea": (3, 8, 9)},
    {"name": "Okou", "title": "岡豊城", "x": 19.3, "y": 60.3, "land": (), "sea": (7, 9)},
    {"name": "Usuki", "title": "臼杵城", "x": 17.8, "y": 33.3, "land": (), "sea": (7, 8, 10)},
    {"name": "Shuri", "title": "首里城", "x": 12.5, "y": 89.1, "land": (), "sea": (9,)},
)

CASTLE_VALUES = tuple(range(2, 13))

TACTICS = {
    1: ("Scout", "Move 1 of your soldiers to an adjacent area."),
    2: ("Over the Mountain", "Move 2 soldiers from one area to an adjacent area connected by land."),
    3: ("Marine", "Move 2 soldiers from one area to an adjacent area connected by sea."),
    4: ("Sub Squad", "Move half of your soldiers (rounded down) from one area to an adjacent area."),
    5: ("Ninja", "Move 1 soldier to any other area where you already have soldiers."),
    6: ("Entering Kyo", "Move any number of soldiers from an area adjacent to Kyo into Kyo."),
    7: ("Support", "Move 1 soldier from your stock to an area where you have soldiers."),
    8: ("Rebel", "Return 1 enemy soldier from a shared area to their stock; replace it with yours."),
    9: ("Exile", "Move 1 enemy soldier from an area where you have soldiers to an adjacent area."),
    10: ("Prisoner", "Move 1 enemy soldier from any area to an adjacent area where you have soldiers."),
    11: ("Decoy", "Move 1 of your soldiers and 2 enemy soldiers to a single adjacent area."),
    12: ("Retreat", "Return 3 of your soldiers from one area to your stock."),
}

RULES = """⚔️ <b>Rumble Nation rules</b> (2-4 players, 11 castles): roll 3 dice, deploy soldiers, win castles, score the most points.
• <b>Deployment:</b> roll 3 dice (one free reroll of all three). Split them into a pair and a single die: the pair's sum is the castle area (2-12), the single die sends 1 soldier (1-2), 2 soldiers (3-4) or 3 soldiers (5-6). You may also play ONE tactic card instead of rolling (one per game, from a display of players + 1 cards).
• First to place all 18 soldiers takes the highest sword chip; the rest take the next chips in finishing order. Swords break ties.
• Tactic cards are shared and each may be used once; once anyone is out of soldiers nobody can play them.
• <b>War:</b> castles resolve in number order (2 to 12). Most soldiers + white reinforcements wins the castle and its points; ties go to the higher sword. In 3-4 player games the runner-up takes a small castle token worth half the value (rounded down). The winner places white reinforcements in each adjacent unresolved area where they have soldiers (1 per area in 2-player games, 2 in 3-4 player games).
• Highest total of castle points wins; the sword chip breaks a final tie.
• Commands: /rumblenation_roll, /rumblenation_reroll, /rumblenation_deploy &lt;die&gt; &lt;castle&gt;, /rumblenation_tactic &lt;option&gt; (or use buttons/Mini App)."""


def name_of(g, user_id):
    return next((p["name"] for p in g["players"] if p["user_id"] == user_id), "player")


def new_player(user_id, name):
    return {"user_id": int(user_id), "name": name, "stock": SOLDIERS,
            "sword": 0, "score": 0, "castles": [], "small_castles": [],
            "tactic": None}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {
        "chat_id": int(chat_id), "created_by": int(creator_id),
        "players": [new_player(creator_id, creator_name)],
        "phase": "lobby", "current": 0, "turn": 1,
        "castle_at": {}, "troops": {}, "reinforce": {},
        "dice": [], "rerolls": 0, "tactics": [], "used": {},
        "used_cards": [], "tactic_used_by": {},
        "finished": [], "war": [], "winner": None, "log": [],
        "board_message_id": None, "chat_type": "private",
        "_rng": None if rng is None else rng,
    }


def _rng(g):
    return g.get("_rng") or random


def start_game(g, events=None, rng=None):
    """Deal castle tokens and tactic cards; begin the deployment phase."""
    if g["phase"] != "lobby":
        return "game already started"
    n = len(g["players"])
    if n < 2 or n > 4:
        return "Rumble Nation needs 2-4 players"
    ev = events if events is not None else []
    rnd = rng or _rng(g)
    values = list(CASTLE_VALUES)
    rnd.shuffle(values)
    g["castle_at"] = {str(value): i for i, value in enumerate(values)}
    deck = list(TACTICS)
    rnd.shuffle(deck)
    g["tactics"] = deck[:n + 1]
    g["used"] = {}
    g["used_cards"] = []
    g["tactic_used_by"] = {}
    g["troops"] = {str(i): {str(p): 0 for p in range(n)} for i in range(len(REGIONS))}
    g["reinforce"] = {str(i): {str(p): 0 for p in range(n)} for i in range(len(REGIONS))}
    g["phase"] = "action"
    g["current"] = 0
    g["turn"] = 1
    g["finished"] = []
    g["war"] = []
    g["winner"] = None
    g["log"] = []
    ev.append(f"⚔️ Rumble Nation started! Castles shuffled; {n + 1} tactic cards on display.")
    return None


def current_player(g):
    return g["players"][g["current"]]


def adjacent(region, sea=True, land=True):
    r = REGIONS[region]
    out = set(r["land"] if land else ()) | set(r["sea"] if sea else ())
    return tuple(sorted(out))


def region_of(g, value):
    idx = g["castle_at"].get(str(value))
    return None if idx is None else int(idx)


def _advance(g, events, from_idx):
    """Pass the turn to the next player who still has soldiers."""
    for step in range(1, len(g["players"]) + 1):
        nxt = (from_idx + step) % len(g["players"])
        if nxt not in g["finished"]:
            g["current"] = nxt
            g["turn"] += 1
            g["dice"] = []
            g["rerolls"] = 0
            g["phase"] = "action"
            events.append(f"👉 {g['players'][nxt]['name']}'s turn.")
            return
    resolve_war(g, events)


def roll(g, idx, events=None, rng=None):
    if g["phase"] != "action" or idx != g["current"]:
        return "not your turn to roll"
    ev = events if events is not None else []
    rnd = rng or _rng(g)
    g["dice"] = [rnd.randint(1, 6) for _ in range(3)]
    g["rerolls"] = 1
    g["phase"] = "select"
    ev.append(f"🎲 {g['players'][idx]['name']} rolled {', '.join(map(str, g['dice']))}.")
    return None


def reroll(g, idx, events=None, rng=None):
    if g["phase"] != "select" or idx != g["current"] or not g["rerolls"]:
        return "you cannot reroll now"
    ev = events if events is not None else []
    rnd = rng or _rng(g)
    g["dice"] = [rnd.randint(1, 6) for _ in range(3)]
    g["rerolls"] = 0
    ev.append(f"🎲 {g['players'][idx]['name']} rerolled: {', '.join(map(str, g['dice']))}.")
    return None


def deploy_options(g, idx):
    """(single die value, castle value) pairs currently available."""
    if g["phase"] != "select" or idx != g["current"] or len(g["dice"]) != 3:
        return []
    out = []
    seen = set()
    for i, single in enumerate(g["dice"]):
        pair_sum = sum(g["dice"]) - single
        if region_of(g, pair_sum) is None:
            continue
        key = (single, pair_sum)
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def deploy(g, idx, single, castle, events=None):
    """Deploy soldiers using `single` as the count die and `castle` as the area."""
    ev = events if events is not None else []
    if (single, castle) not in deploy_options(g, idx):
        return "that dice split is not available"
    count = min(math.ceil(int(single) / 2), g["players"][idx]["stock"])
    if count <= 0:
        return "no soldiers left"
    region = region_of(g, castle)
    g["troops"][str(region)][str(idx)] += count
    g["players"][idx]["stock"] -= count
    ev.append(f"🪖 {g['players'][idx]['name']} sends {count} to castle {castle} "
              f"({REGIONS[region]['name']}).")
    g["dice"] = []
    g["rerolls"] = 0
    _maybe_finish(g, idx, ev)
    _advance(g, ev, idx)
    return None


def _maybe_finish(g, idx, events):
    """Register idx as finished (sword chip) once their stock is
    empty. Deploying the last soldiers does this, and so does a
    tactic that places the last one (Support / Rebel) - without it
    that player would come back on turn with no soldiers to deploy
    and the game would stick (found while adding NPC autoplay)."""
    if g["players"][idx]["stock"] == 0 and idx not in g["finished"]:
        sword = sword_chips(len(g["players"]))[len(g["finished"])]
        g["players"][idx]["sword"] = sword
        g["finished"].append(idx)
        events.append(f"⚔️ {g['players'][idx]['name']} is out of soldiers and takes the "
                      f"{sword}-sword chip!")
        return True
    return False


def tactic_options(g, idx, card_id=None):
    """Return target option strings for one tactic card (or all available)."""
    used_cards = set(g.get("used_cards") or []) | set(g["used"].values())
    card_ids = [card_id] if card_id is not None else [
        c for c in g["tactics"] if c not in used_cards]
    opts = []
    for cid in card_ids:
        if cid not in TACTICS or cid in used_cards:
            continue
        mine = lambda r: g["troops"][str(r)][str(idx)]
        foes = [p for p in range(len(g["players"])) if p != idx]
        theirs = lambda r, foe: g["troops"][str(r)][str(foe)]
        foe_name = lambda foe: g["players"][foe]["name"]
        if g["finished"]:
            continue
        if cid == 1:
            for r in range(len(REGIONS)):
                if mine(r):
                    for d in adjacent(r):
                        opts.append({"card": cid, "value": f"{cid}|{r}|{d}",
                                     "label": f"Scout: {REGIONS[r]['name']} → {REGIONS[d]['name']}"})
        elif cid in (2, 3):
            links = [(r, d) for r in range(len(REGIONS))
                     for d in (REGIONS[r]["land"] if cid == 2 else REGIONS[r]["sea"])
                     if mine(r) >= 2]
            for r, d in links:
                opts.append({"card": cid, "value": f"{cid}|{r}|{d}",
                             "label": f"{TACTICS[cid][0]}: {REGIONS[r]['name']} → {REGIONS[d]['name']}"})
        elif cid == 4:
            for r in range(len(REGIONS)):
                if mine(r) >= 2:
                    for d in adjacent(r):
                        opts.append({"card": cid, "value": f"{cid}|{r}|{d}",
                                     "label": f"Sub Squad: {REGIONS[r]['name']} → {REGIONS[d]['name']}"})
        elif cid == 5:
            for r in range(len(REGIONS)):
                if mine(r):
                    for d in range(len(REGIONS)):
                        if d != r and mine(d):
                            opts.append({"card": cid, "value": f"{cid}|{r}|{d}",
                                         "label": f"Ninja: {REGIONS[r]['name']} → {REGIONS[d]['name']}"})
        elif cid == 6:
            for r in REGIONS[KYO]["land"] + REGIONS[KYO]["sea"]:
                if mine(r):
                    opts.append({"card": cid, "value": f"{cid}|{r}|{KYO}",
                                 "label": f"Entering Kyo: from {REGIONS[r]['name']}"})
        elif cid == 7:
            if g["players"][idx]["stock"]:
                for r in range(len(REGIONS)):
                    if mine(r):
                        opts.append({"card": cid, "value": f"{cid}|-|{r}",
                                     "label": f"Support: {REGIONS[r]['name']}"})
        elif cid == 8:
            if g["players"][idx]["stock"]:
                for foe in foes:
                    for r in range(len(REGIONS)):
                        if mine(r) and theirs(r, foe):
                            opts.append({"card": cid, "value": f"{cid}|{r}|-|{foe}",
                                         "label": f"Rebel: at {REGIONS[r]['name']} (vs {foe_name(foe)})"})
        elif cid == 9:
            for foe in foes:
                for r in range(len(REGIONS)):
                    if mine(r) and theirs(r, foe):
                        for d in adjacent(r):
                            opts.append({"card": cid, "value": f"{cid}|{r}|{d}|{foe}",
                                         "label": f"Exile: {REGIONS[r]['name']} → {REGIONS[d]['name']} (vs {foe_name(foe)})"})
        elif cid == 10:
            for foe in foes:
                for r in range(len(REGIONS)):
                    if theirs(r, foe):
                        for d in adjacent(r):
                            if mine(d):
                                opts.append({"card": cid, "value": f"{cid}|{r}|{d}|{foe}",
                                             "label": f"Prisoner: {REGIONS[r]['name']} → {REGIONS[d]['name']} (vs {foe_name(foe)})"})
        elif cid == 11:
            for foe in foes:
                for r in range(len(REGIONS)):
                    if mine(r) and theirs(r, foe) >= 2:
                        for d in adjacent(r):
                            opts.append({"card": cid, "value": f"{cid}|{r}|{d}|{foe}",
                                         "label": f"Decoy: {REGIONS[r]['name']} → {REGIONS[d]['name']} (vs {foe_name(foe)})"})
        elif cid == 12:
            for r in range(len(REGIONS)):
                if mine(r) >= 3:
                    opts.append({"card": cid, "value": f"{cid}|{r}|-",
                                 "label": f"Retreat: from {REGIONS[r]['name']}"})
    return opts


def play_tactic(g, idx, value, events=None):
    """Play one tactic card by option value; returns an error string or None."""
    ev = events if events is not None else []
    if g["phase"] != "action" or idx != g["current"]:
        return "not your turn to play a tactic"
    if any(f in g["finished"] for f in range(len(g["players"]))):
        return "tactic cards are closed once a player is out of soldiers"
    opts = {o["value"]: o for o in tactic_options(g, idx)}
    if value not in opts:
        return "that tactic target is not available"
    parts = value.split("|")
    cid = int(parts[0])
    src = None if parts[1] == "-" else int(parts[1])
    dst = None if parts[2] == "-" else int(parts[2])
    # Enemy-targeting cards carry the chosen foe as a 4th part; a bare
    # 3-part value from a 2-player game means the only opponent.
    foe_idx = int(parts[3]) if len(parts) > 3 else next(
        (p for p in range(len(g["players"])) if p != idx), idx)
    me, foe = str(idx), str(foe_idx)
    t = g["troops"]
    if cid in (1, 2, 3, 4, 5, 6):
        n = 1 if cid in (1, 5, 6) else (
            min(2, t[str(src)][me]) if cid in (2, 3) else t[str(src)][me] // 2)
        if cid == 6:
            n = t[str(src)][me]
        t[str(src)][me] -= n
        t[str(dst)][me] += n
        ev.append(f"🃏 {g['players'][idx]['name']} used {TACTICS[cid][0]}: "
                  f"{n} → {REGIONS[dst]['name']}.")
    elif cid == 7:
        g["players"][idx]["stock"] -= 1
        t[str(dst)][me] += 1
        ev.append(f"🃏 {g['players'][idx]['name']} used Support: +1 at {REGIONS[dst]['name']}.")
    elif cid == 8:
        t[str(src)][foe] -= 1
        g["players"][foe_idx]["stock"] += 1
        g["players"][idx]["stock"] -= 1
        t[str(src)][me] += 1
        ev.append(f"🃏 {g['players'][idx]['name']} used Rebel at {REGIONS[src]['name']}.")
    elif cid == 9 or cid == 10:
        t[str(src)][foe] -= 1
        t[str(dst)][foe] += 1
        ev.append(f"🃏 {g['players'][idx]['name']} used {TACTICS[cid][0]}: "
                  f"enemy → {REGIONS[dst]['name']}.")
    elif cid == 11:
        t[str(src)][me] -= 1
        t[str(dst)][me] += 1
        moved = 0
        for _ in range(2):
            if t[str(src)][foe] > 0:
                t[str(src)][foe] -= 1
                t[str(dst)][foe] += 1
                moved += 1
        ev.append(f"🃏 {g['players'][idx]['name']} used Decoy: "
                  f"1 own + {moved} enemy → {REGIONS[dst]['name']}.")
    elif cid == 12:
        t[str(src)][me] -= 3
        g["players"][idx]["stock"] += 3
        ev.append(f"🃏 {g['players'][idx]['name']} used Retreat: 3 back to stock.")
    g["used"][idx] = cid
    # g["used"] is keyed by player, so a second tactic by the same
    # player would overwrite the first and make that card playable
    # again; used_cards keeps the "each card once" rule (and stops
    # NPCs cycling Retreat/Rebel forever).
    g.setdefault("used_cards", []).append(cid)
    g.setdefault("tactic_used_by", {})[str(cid)] = idx
    g["players"][idx]["tactic"] = cid
    _maybe_finish(g, idx, ev)
    _advance(g, ev, idx)
    return None


def _take_reinforcement(g, region):
    """Take a white cube from the supply, or recycle one from a resolved area."""
    supply = REINFORCEMENTS - sum(sum(v.values()) for v in g["reinforce"].values())
    if supply > 0:
        return True
    for castle in CASTLE_VALUES:
        r = g["castle_at"].get(str(castle))
        if r is None or int(r) == region:
            continue
        for p in range(len(g["players"])):
            if g["reinforce"][str(r)][str(p)] > 0:
                g["reinforce"][str(r)][str(p)] -= 1
                return True
    return False


def resolve_war(g, events=None):
    """Resolve all 11 castles in ascending order; set the winner."""
    ev = events if events is not None else []
    if g["phase"] == "game_end":
        return
    g["phase"] = "war"
    g["war"] = []
    n = len(g["players"])
    reinf_each = 1 if n == 2 else 2  # 3-4 player games place 2 reinforcements
    for castle in CASTLE_VALUES:
        r = g["castle_at"].get(str(castle))
        if r is None:
            continue
        r = int(r)
        powers = [g["troops"][str(r)][str(p)] + g["reinforce"][str(r)][str(p)]
                  for p in range(n)]
        if not any(powers):
            ev.append(f"🏯 Castle {castle}: nobody deployed - token set aside.")
            g["war"].append({"castle": castle, "winner": None, "power": powers})
            continue
        ranked = sorted(range(n), key=lambda p: (powers[p], g["players"][p]["sword"]),
                        reverse=True)
        winner = ranked[0]
        runner_up = ranked[1] if n > 2 and powers[ranked[1]] > 0 else None
        g["players"][winner]["castles"].append(castle)
        g["players"][winner]["score"] += castle
        scores_line = " vs ".join(
            f"{g['players'][p]['name']} {powers[p]}" for p in range(n))
        ev.append(f"🏯 Castle {castle}: {g['players'][winner]['name']} wins "
                  f"({scores_line}), +{castle} pts.")
        if runner_up is not None:
            small = castle // 2
            g["players"][runner_up]["small_castles"].append(castle)
            g["players"][runner_up]["score"] += small
            ev.append(f"🥈 {g['players'][runner_up]['name']} takes the small "
                      f"token, +{small} pts.")
        sent = []
        for d in adjacent(r):
            if g["troops"][str(d)][str(winner)] > 0:
                placed = 0
                for _ in range(reinf_each):
                    if _take_reinforcement(g, d):
                        g["reinforce"][str(d)][str(winner)] += 1
                        placed += 1
                if placed:
                    sent.append(REGIONS[d]["name"] +
                                (f" ×{placed}" if placed > 1 else ""))
        if sent:
            ev.append(f"🤍 Reinforcements to {', '.join(sent)}.")
        g["war"].append({"castle": castle, "winner": winner,
                         "runner_up": runner_up, "power": powers,
                         "reinforced": sent})
    scores = [p["score"] for p in g["players"]]
    best = max(scores)
    tied = [p for p, s in enumerate(scores) if s == best]
    top_sword = max(g["players"][p]["sword"] for p in tied)
    best_sword = [p for p in tied if g["players"][p]["sword"] == top_sword]
    g["winner"] = best_sword[0] if len(best_sword) == 1 else None
    g["phase"] = "game_end"
    g["dice"] = []
    who = "Draw" if g["winner"] is None else g["players"][g["winner"]]["name"]
    ev.append(f"🏆 Final score {'-'.join(str(s) for s in scores)}. {who} wins!")


# --- NPC autoplay (FB-0302) ---
# The NPC seat used to be played by a human ("anyone can play for
# it"). autoplay_npcs() plays every NPC decision itself, following
# the solstis/knarr pattern: simulate each legal move on a deepcopy,
# score the resulting board, take the best (small random jitter
# breaks ties). Decision points: action phase (roll vs a tactic
# card - a tactic is only spent when it beats a typical deployment,
# since it costs the turn) and select phase (reroll a poor roll vs
# each dice split). War resolution is automatic in _advance(), so
# there is no battle-phase choice; deployment is sequential, never
# simultaneous or secret.

def _is_npc(p):
    return bool(p.get("npc") or p.get("user_id") == -1)


def _npc_expected(castle, mine, best_foe, second_foe, n):
    """Projected points from one castle if the war resolved now."""
    if mine == 0:
        return 0.0
    if mine > best_foe:
        return float(castle)
    if mine == best_foe:
        return castle * 0.55  # tie: sword order not known yet
    if n > 2:  # runner-up small token
        if mine > second_foe:
            return (castle // 2) * 0.8
        if mine == second_foe:
            return (castle // 2) * 0.4
    return 0.0


def _npc_evaluate(g, idx):
    """Board score from idx's point of view: projected castle points
    (mine minus the strongest foe's), progress towards flipping a
    castle, margin safety, reinforcement adjacency (winning a low
    castle sends white cubes to adjacent higher ones I occupy), and
    the sword race (soldiers deployed / stock left)."""
    n = len(g["players"])
    castle_at_region = {}
    for value in CASTLE_VALUES:
        r = region_of(g, value)
        if r is not None:
            castle_at_region[r] = value
    total = 0.0
    for castle, region in ((v, r) for r, v in castle_at_region.items()):
        troops = [g["troops"][str(region)][str(p)] for p in range(n)]
        mine = troops[idx]
        foes = sorted((troops[p] for p in range(n) if p != idx),
                      reverse=True)
        best_foe = foes[0] if foes else 0
        second_foe = foes[1] if len(foes) > 1 else 0
        total += _npc_expected(castle, mine, best_foe, second_foe, n)
        total -= 0.65 * _npc_expected(castle, best_foe, mine,
                                       second_foe, n)
        if 0 < mine <= best_foe:
            total += castle * 0.10 * mine / (best_foe + 1)
        if mine > best_foe:
            total += min(mine - best_foe, 2) * 0.15
            for d in adjacent(region):
                if castle_at_region.get(d, 0) > castle \
                        and g["troops"][str(d)][str(idx)] > 0:
                    total += 0.35
    me = g["players"][idx]
    total += (SOLDIERS - me["stock"]) * 0.06
    total += me["sword"] * 0.6
    foe_stock = [g["players"][p]["stock"] for p in range(n) if p != idx]
    if foe_stock:
        total += (sum(foe_stock) / len(foe_stock) - me["stock"]) * 0.04
    if g["phase"] == "game_end":
        if g["winner"] == idx:
            total += 100.0
        elif g["winner"] is not None:
            total -= 100.0
    return total


def _npc_jitter(rng):
    uniform = getattr(rng, "uniform", None)
    return uniform(0, 0.15) if uniform else 0.0


def _npc_deploy_rank(g, idx, rng):
    """(value, (die, castle)) for each dice split, best first."""
    base = _npc_evaluate(g, idx)
    scored = []
    for die, castle in deploy_options(g, idx):
        sim = copy.deepcopy(g)
        if deploy(sim, idx, die, castle, []):
            continue
        scored.append((_npc_evaluate(sim, idx) - base
                       + _npc_jitter(rng), (die, castle)))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored


def _npc_tactic_rank(g, idx, rng):
    """(value, option value) for each tactic play, best first."""
    base = _npc_evaluate(g, idx)
    scored = []
    for opt in tactic_options(g, idx):
        sim = copy.deepcopy(g)
        if play_tactic(sim, idx, opt["value"], []):
            continue
        scored.append((_npc_evaluate(sim, idx) - base
                       + _npc_jitter(rng), opt["value"]))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """FB-0302: keep making NPC moves until a human must act (or the
    game ends) - the solstis/knarr pattern. Covers roll / reroll /
    deploy / tactic, whichever NPC is current. Moves are appended
    to `events` (a fresh list if none is given) and to g["log"] so
    they show in the Mini App log.

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC action (the NPC-to-move
    frame), then after each distinct action - tactic played, roll,
    reroll, deploy (war resolution lands with it), legacy finish
    pass - across every back-to-back NPC, so the caller can snapshot
    the board and the Mini App can tick through the turn instead of
    seeing it land instantly. The log is flushed into g["log"]
    before each step so a frame's log matches its board; the last
    call sees the final state. on_step must not mutate the game."""
    rng = rng or random
    ev = events if events is not None else []
    start = len(ev)
    flushed = start
    started = False

    def _step():
        nonlocal flushed
        if not on_step:
            return
        if len(ev) > flushed:
            g["log"] = ((g.get("log") or []) + ev[flushed:])[-60:]
            flushed = len(ev)
        on_step(g)

    guard = 0
    while g["phase"] in ("action", "select") and guard < 1000:
        guard += 1
        idx = g["current"]
        if not _is_npc(g["players"][idx]):
            break
        if on_step and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        if idx in g["finished"] or g["players"][idx]["stock"] <= 0:
            # Legacy stuck state (stock emptied by a tactic before
            # _maybe_finish existed): register the finish and pass.
            _maybe_finish(g, idx, ev)
            g["dice"] = []
            g["rerolls"] = 0
            _advance(g, ev, idx)
            _step()
            continue
        if g["phase"] == "action":
            # Spend a tactic only when it clearly beats deploying:
            # it costs the whole turn. Raise the bar when close to
            # finishing (sword race), lower it when a foe is about
            # to finish and close the tactic display.
            tactics = _npc_tactic_rank(g, idx, rng)
            threshold = 4.0
            if g["players"][idx]["stock"] <= 4:
                threshold += 1.5
            foe_stock = [p["stock"] for i, p in enumerate(g["players"])
                         if i != idx]
            if foe_stock and min(foe_stock) <= 3:
                threshold -= 1.0
            played = False
            if tactics and tactics[0][0] > threshold:
                for _, value in tactics:
                    if play_tactic(g, idx, value, ev) is None:
                        played = True
                        break
            if not played and roll(g, idx, ev, rng=rng):
                ev.append("⛔ NPC could not roll.")
                break
            _step()  # tactic played, or dice rolled
        else:  # select: reroll a poor roll, else deploy the best split
            ranked = _npc_deploy_rank(g, idx, rng)
            if not ranked:
                ev.append("⛔ NPC has no deployment.")
                break
            best_value, (die, castle) = ranked[0]
            count = min(math.ceil(die / 2), g["players"][idx]["stock"])
            finishes = count >= g["players"][idx]["stock"]
            poor = best_value < 2.2 or \
                max(c for _, c in deploy_options(g, idx)) <= 5
            if g["rerolls"] and poor and not finishes \
                    and g["players"][idx]["stock"] > 3:
                if reroll(g, idx, ev, rng=rng):
                    ev.append("⛔ NPC could not reroll.")
                    break
                _step()  # rerolled dice
                continue
            deployed = False
            for _, (die, castle) in ranked:
                if deploy(g, idx, die, castle, ev) is None:
                    deployed = True
                    break
            if not deployed:
                ev.append("⛔ NPC could not deploy.")
                break
            _step()  # deployed (war resolution lands with it)
    if len(ev) > flushed:
        g["log"] = (g.get("log") or []) + ev[flushed:]
        g["log"] = g["log"][-60:]
    return g


def board_lines(g):
    lines = []
    if g["phase"] == "lobby":
        lines.append(f"⚔️ <b>Rumble Nation lobby</b> ({len(g['players'])}/4): " +
                     ", ".join(html.escape(p["name"]) for p in g["players"]))
        lines.append("Join with /rumblenation_join, then /rumblenation_start.")
        return lines
    names = " vs ".join(
        f"{html.escape(p['name'])}: {p['score']} pts · {p['stock']} left · ⚔️{p['sword']}"
        + (f" · small×{len(p['small_castles'])}" if p.get("small_castles") else "")
        for p in g["players"])
    lines.append(f"⚔️ <b>Rumble Nation</b> · turn {g['turn']} · {names}")
    if g["phase"] in ("action", "select"):
        # FB-0101: Annalisa read the one shared map as a map per player and
        # wondered why the current player's soldiers also appeared on the
        # other player's map. She confirmed a shared map is fine — say so.
        lines.append("🗺️ One shared map — each castle shows every player's "
                     "soldiers in their colour.")
    lines.append("🏯 " + " ".join(
        f"{v}={REGIONS[g['castle_at'][str(v)]]['title']}" for v in CASTLE_VALUES
        if str(v) in g["castle_at"]))
    if g["phase"] in ("action", "select"):
        used_cards = set(g.get("used_cards") or []) | set(g["used"].values())
        cards = ", ".join(f"{cid} {TACTICS[cid][0]}" + (" ✓" if cid in used_cards else "")
                          for cid in g["tactics"])
        lines.append("🃏 Display: " + cards)
        if g["phase"] == "select":
            lines.append("🎲 " + " ".join(str(d) for d in g["dice"]) +
                         (" (reroll available)" if g["rerolls"] else ""))
            lines.append("Choose: /rumblenation_deploy &lt;single die&gt; &lt;castle&gt;")
        else:
            lines.append(f"👉 {html.escape(current_player(g)['name'])}: "
                         "/rumblenation_roll or /rumblenation_tactic &lt;option&gt;")
    if g["phase"] == "game_end":
        winner = "draw" if g["winner"] is None else html.escape(g["players"][g["winner"]]["name"])
        lines.append(f"🏆 Winner: <b>{winner}</b> · /rumblenation_rematch")
    lines.extend(html.escape(e) for e in g["log"][-6:])
    return lines


def board_json(g, viewer_id=None):
    me = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = g["current"] if g["phase"] in ("action", "select") else None
    can_act = actor is not None and me is not None and me == actor
    regions = {}
    for i, region in enumerate(REGIONS):
        castle = next((v for v in CASTLE_VALUES
                       if g["castle_at"].get(str(v)) == i), None)
        regions[str(i)] = {
            "name": region["name"], "title": region["title"],
            "x": region["x"], "y": region["y"], "castle": castle,
            "land": list(region["land"]), "sea": list(region["sea"]),
            "troops": [g["troops"].get(str(i), {}).get(str(p), 0) for p in range(len(g["players"]))],
            "reinforce": [g["reinforce"].get(str(i), {}).get(str(p), 0) for p in range(len(g["players"]))],
        }
    board = {
        "chat_id": g["chat_id"], "phase": g["phase"], "turn": g["turn"],
        "players": [{"user_id": p["user_id"], "name": p["name"], "stock": p["stock"],
                     "sword": p["sword"], "score": p["score"],
                     "castles": list(p["castles"]),
                     "small_castles": list(p.get("small_castles", [])),
                     "tactic": p["tactic"]}
                    for p in g["players"]],
        "regions": regions, "dice": list(g["dice"]), "rerolls": g["rerolls"],
        "tactics": [{"id": c, "name": TACTICS[c][0], "text": TACTICS[c][1],
                     "used_by": (g.get("tactic_used_by") or {}).get(
                         str(c), next((int(p) for p, v in g["used"].items()
                                       if v == c), None))}
                    for c in g["tactics"]],
        "actor": actor, "can_act": can_act, "is_player": me is not None,
        "winner": g["winner"], "war": g["war"], "log": g["log"][-12:],
        "deploy": [], "options": [], "tactic_id": None,
    }
    if can_act:
        board["deploy"] = [{"die": d, "castle": c,
                            "soldiers": min(math.ceil(d / 2), g["players"][actor]["stock"])}
                           for d, c in deploy_options(g, actor)]
        board["options"] = tactic_options(g, actor)
    return board
