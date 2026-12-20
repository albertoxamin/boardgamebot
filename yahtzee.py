"""Yahtzee engine - pure logic, no Telegram, no I/O. Tested by test_yahtzee.py.

Standard Yahtzee: 5 dice, up to 3 rolls a turn, then score one of 13
boxes.  Upper section (Ones..Sixes) totals 63+ for a 35-point bonus;
Yahtzee is 50 (plus 100 for every extra Yahtzee once the box is filled).
The game ends when every player has filled all 13 boxes; highest total
wins (ties are possible).  2-6 players.
"""
import random

UPPER = ["ones", "twos", "threes", "fours", "fives", "sixes"]
LOWER = ["three_kind", "four_kind", "full_house", "small_straight",
         "large_straight", "yahtzee", "chance"]
CATEGORIES = [
    ("ones", "Ones"), ("twos", "Twos"), ("threes", "Threes"),
    ("fours", "Fours"), ("fives", "Fives"), ("sixes", "Sixes"),
    ("three_kind", "Three of a Kind"), ("four_kind", "Four of a Kind"),
    ("full_house", "Full House"), ("small_straight", "Small Straight"),
    ("large_straight", "Large Straight"), ("yahtzee", "Yahtzee"),
    ("chance", "Chance"),
]
CAT_LABEL = dict(CATEGORIES)
CAT_KEY = {label: key for key, label in CATEGORIES}
UPPER_FACE = {"ones": 1, "twos": 2, "threes": 3, "fours": 4, "fives": 5, "sixes": 6}

DICE_COUNT = 5
MAX_ROLLS = 3
UPPER_BONUS_MIN = 63
UPPER_BONUS = 35
YAHTZEE_SCORE = 50
YAHTZEE_BONUS = 100
MAX_PLAYERS = 6


def new_player(user_id, name):
    return {"user_id": int(user_id), "name": name,
            "scores": {key: None for key in UPPER + LOWER},
            "yahtzee_bonus": 0}


def new_game(chat_id, creator_id, creator_name):
    return {
        "chat_id": int(chat_id), "created_by": int(creator_id),
        "players": [new_player(creator_id, creator_name)],
        "phase": "lobby",  # lobby|playing|game_end
        "current_index": 0,
        "turn": None,  # {rolls, dice:[5], keep:[bool]}
        "winner_id": None, "winners": [],
        "board_message_id": None,
    }


def name_of(g, user_id):
    for p in g["players"]:
        if p["user_id"] == user_id:
            return p["name"]
    return "?"


# ---------- Dice / scoring helpers ----------
def counts(dice):
    return [dice.count(face) for face in range(1, 7)]


def is_yahtzee(dice):
    return len(dice) == DICE_COUNT and len(set(dice)) == 1


def has_straight(dice, length):
    present = set(dice)
    return any(all(face in present for face in range(start, start + length))
               for start in range(1, 7 - length + 1))


def full_house(dice):
    c = sorted(counts(dice), reverse=True)
    return c[:2] == [3, 2]


def score_for(category, dice):
    """Points a set of dice would score in `category` (0 if it doesn't fit)."""
    c = counts(dice)
    if category in UPPER_FACE:
        return c[UPPER_FACE[category] - 1] * UPPER_FACE[category]
    if category == "three_kind":
        return sum(dice) if max(c) >= 3 else 0
    if category == "four_kind":
        return sum(dice) if max(c) >= 4 else 0
    if category == "full_house":
        return 25 if full_house(dice) else 0
    if category == "small_straight":
        return 30 if has_straight(dice, 4) else 0
    if category == "large_straight":
        return 40 if has_straight(dice, 5) else 0
    if category == "yahtzee":
        return YAHTZEE_SCORE if is_yahtzee(dice) else 0
    if category == "chance":
        return sum(dice)
    return 0


def upper_subtotal(p):
    return sum(p["scores"].get(key) or 0 for key in UPPER)


def has_upper_bonus(p):
    return upper_subtotal(p) >= UPPER_BONUS_MIN


def total_score(p):
    total = upper_subtotal(p)
    if has_upper_bonus(p):
        total += UPPER_BONUS
    total += sum(p["scores"].get(key) or 0 for key in LOWER)
    total += p.get("yahtzee_bonus", 0)
    return total


def filled_count(p):
    return sum(1 for v in p["scores"].values() if v is not None)


# ---------- Turn flow ----------
def start_game(g, events):
    if len(g["players"]) < 2:
        return "need at least 2 players"
    if len(g["players"]) > MAX_PLAYERS:
        return f"too many players (max {MAX_PLAYERS})"
    g["phase"] = "playing"
    g["current_index"] = 0
    g["winner_id"] = None
    g["winners"] = []
    begin_turn(g)
    events.append(f"🎲 Yahtzee started with {len(g['players'])} players - "
                  f"fill all {len(CATEGORIES)} boxes; highest total wins.")
    return None


def begin_turn(g):
    g["turn"] = {"rolls": 0, "dice": [], "keep": [False] * DICE_COUNT}


def roll_dice(g, idx, keep=None, events=None):
    """Roll (or reroll) the non-kept dice. keep is 5 booleans (positions
    the player wants to hold). Returns an error string or None."""
    if g["phase"] != "playing":
        return "not in playing phase"
    if idx != g["current_index"]:
        return "not your turn"
    t = g["turn"]
    if not t:
        return "no turn in progress"
    if t["rolls"] >= MAX_ROLLS:
        return "no rolls left - score a box"
    if keep is None:
        keep = [False] * DICE_COUNT
    if len(keep) != DICE_COUNT:
        return "bad keep selection"
    if t["rolls"] == 0:
        t["dice"] = [random.randint(1, 6) for _ in range(DICE_COUNT)]
        t["keep"] = [False] * DICE_COUNT
    else:
        t["keep"] = [bool(k) for k in keep]
        for i in range(DICE_COUNT):
            if not t["keep"][i]:
                t["dice"][i] = random.randint(1, 6)
    t["rolls"] += 1
    if events is not None:
        label = "Rolled" if t["rolls"] == 1 else f"Reroll {t['rolls'] - 1}"
        events.append(f"🎲 {name_of(g, g['players'][idx]['user_id'])}: "
                      f"{label} [{' '.join(str(d) for d in t['dice'])}]")
    return None


def score_category(g, idx, category, events):
    """Score the current dice in a still-open box and end the turn."""
    if g["phase"] != "playing":
        return "not in playing phase"
    if idx != g["current_index"]:
        return "not your turn"
    t = g["turn"]
    if not t or t["rolls"] < 1:
        return "roll the dice first"
    p = g["players"][idx]
    if category not in p["scores"]:
        return f"unknown category: {category}"
    if p["scores"][category] is not None:
        return "that box is already filled"
    dice = list(t["dice"])
    value = score_for(category, dice)
    bonus = 0
    # Extra Yahtzee bonus: 5-of-a-kind after the Yahtzee box is already scored.
    if (category != "yahtzee" and is_yahtzee(dice)
            and p["scores"].get("yahtzee")):
        bonus = YAHTZEE_BONUS
        p["yahtzee_bonus"] = p.get("yahtzee_bonus", 0) + YAHTZEE_BONUS
    p["scores"][category] = value
    events.append(f"📝 {p['name']} scores <b>{value}</b> in {CAT_LABEL[category]}"
                  + (f" (+{YAHTZEE_BONUS} Yahtzee bonus!)" if bonus else ""))
    _end_turn(g, events)
    return None


def _end_turn(g, events):
    g["turn"] = None
    if all(filled_count(p) == len(CATEGORIES) for p in g["players"]):
        _finish_game(g, events)
        return
    g["current_index"] = (g["current_index"] + 1) % len(g["players"])
    begin_turn(g)


def _finish_game(g, events):
    g["phase"] = "game_end"
    totals = [total_score(p) for p in g["players"]]
    best = max(totals)
    g["winners"] = [i for i, t in enumerate(totals) if t == best]
    g["winner_id"] = (g["winners"][0] if len(g["winners"]) == 1 else None)
    events.append("🏁 All boxes filled - final scores: "
                  + " · ".join(f"{p['name']} {total_score(p)}" for p in g["players"]))
    if len(g["winners"]) == 1:
        events.append(f"🏆 {g['players'][g['winners'][0]]['name']} wins with {best}!")
    else:
        events.append("🤝 Tie: " + ", ".join(g["players"][i]["name"]
                                             for i in g["winners"]) + f" with {best}!")

# ---------- NPC autoplay (FB-0302) ----------
# Reservation value of each box: roughly what the box is worth kept for a
# later turn. A score is judged against it (scaled down as boxes fill),
# so the NPC banks good scores, sacrifices a cheap box (Ones) on garbage
# dice instead of zeroing Yahtzee, and does not waste Chance on 18.
_NPC_RESERVE = {
    "ones": 3, "twos": 6, "threes": 9, "fours": 12, "fives": 15,
    "sixes": 18, "three_kind": 18, "four_kind": 12, "full_house": 18,
    "small_straight": 20, "large_straight": 18, "yahtzee": 20,
    "chance": 23,
}


def _is_npc(p):
    return bool(p.get("npc") or p.get("user_id") == -1)


def _npc_box_value(p, category, dice):
    """Adjusted value of scoring `dice` in `category` for player p."""
    raw = score_for(category, dice)
    open_count = sum(1 for v in p["scores"].values() if v is None)
    scale = max(0, open_count - 1) / (len(CATEGORIES) - 1)
    value = raw - _NPC_RESERVE[category] * scale
    if category != "yahtzee" and is_yahtzee(dice) and p["scores"].get("yahtzee"):
        value += YAHTZEE_BONUS  # extra-Yahtzee bonus, whichever box takes it
    if category in UPPER_FACE and not has_upper_bonus(p):
        subtotal = upper_subtotal(p)
        need = UPPER_BONUS_MIN - subtotal
        # Is the bonus still reachable with the upper boxes left open?
        reachable = subtotal + raw + sum(
            5 * UPPER_FACE[k] for k in UPPER
            if k != category and p["scores"].get(k) is None)
        if reachable >= UPPER_BONUS_MIN:
            if raw >= need:
                last_upper = all(p["scores"].get(k) is not None
                                 for k in UPPER if k != category)
                value += UPPER_BONUS if last_upper else 12
            else:
                value += 0.25 * min(raw, need)  # progress towards the bonus
    return value


def _npc_best_box(p, dice, cache=None):
    """(adjusted value, category) of the best open box for these dice."""
    key = tuple(sorted(dice)) if cache is not None else None
    if key is not None and key in cache:
        return cache[key]
    best = None
    for cat, _label in CATEGORIES:
        if p["scores"].get(cat) is None:
            value = _npc_box_value(p, cat, dice)
            if best is None or value > best[0]:
                best = (value, cat)
    if key is not None:
        cache[key] = best
    return best


def _npc_keep_candidates(dice):
    """Sensible keep-masks to consider for a reroll (deduped)."""
    masks = []

    def add(keep_faces):
        # keep_faces: multiset of faces to hold; map onto positions.
        wanted = list(keep_faces)
        mask = []
        for d in dice:
            if d in wanted:
                wanted.remove(d)
                mask.append(True)
            else:
                mask.append(False)
        mask = tuple(mask)
        if mask not in masks:
            masks.append(mask)

    add(dice)        # keep everything (score-now equivalent)
    add([])          # reroll everything
    c = counts(dice)
    for face in range(1, 7):
        if c[face - 1]:
            add([face] * c[face - 1])  # chase a set / upper box of this face
    pairs = [f for f in range(1, 7) if c[f - 1] >= 2]
    if len(pairs) >= 2:
        add([f for f in pairs[:2] for _ in range(2)])  # two pair -> full house
    for length in (4, 5):
        for start in range(1, 7 - length + 1):
            run = [f for f in range(start, start + length) if c[f - 1]]
            if len(run) >= 3:
                add(run)  # straight draw
    for threshold in (5, 4):
        add([d for d in dice if d >= threshold])  # high dice for Chance/upper
    return masks


def _npc_choose_reroll(p, dice, rng):
    """Best keep-mask by Monte-Carlo expected adjusted box value, or None
    when scoring now beats every reroll. Note the estimate values the
    rerolled dice at their best box immediately, so with a roll still in
    hand afterwards it is a slight underestimate - a conservative bias
    towards banking a good score."""
    best_now = _npc_best_box(p, dice)
    if best_now is None or best_now[0] >= 25:
        return None  # Yahtzee / large straight territory: bank it
    cache = {}
    best_mask, best_ev = None, best_now[0] + 1.0  # reroll must clearly win
    for mask in _npc_keep_candidates(dice):
        if all(mask):
            continue
        kept = [d for d, k in zip(dice, mask) if k]
        reroll = DICE_COUNT - len(kept)
        total = 0.0
        samples = 28
        for _ in range(samples):
            trial = kept + [rng.randint(1, 6) for _ in range(reroll)]
            total += _npc_best_box(p, trial, cache)[0]
        ev = total / samples + rng.random() * 0.01  # tie-break jitter
        if ev > best_ev:
            best_mask, best_ev = mask, ev
    return list(best_mask) if best_mask is not None else None


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """FB-0302: play NPC turns by itself until a human must act (or the
    game ends) - same pattern as solstis/knarr/fugu autoplay_npcs.
    The only actor is players[current_index] in phase "playing"; one
    iteration is one roll/reroll or one scoring decision.

    Replay ticks (prototype): when on_step is given it is called with
    the game after each distinct NPC action - once before the first
    action (the NPC-to-move frame), then after every roll, every hold
    selection (keep flags set, dice not yet rerolled), every reroll
    and every score - so the caller can snapshot the board and the
    Mini App can tick through the turn instead of seeing it land
    instantly. The last call sees the final state. on_step must not
    mutate the game."""
    rng = rng or random
    ev = events if events is not None else []
    guard = 0
    started = False
    while g.get("phase") == "playing" and g.get("players"):
        idx = g["current_index"]
        if not (0 <= idx < len(g["players"])) or not _is_npc(g["players"][idx]):
            break
        guard += 1
        if guard > 1000:
            break
        p = g["players"][idx]
        t = g.get("turn")
        if not t:  # defensive: a playing game always has a turn
            begin_turn(g)
            t = g["turn"]
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing rolled yet
        if t["rolls"] == 0:
            err = roll_dice(g, idx, events=ev)
        elif t["rolls"] < MAX_ROLLS:
            keep = _npc_choose_reroll(p, list(t["dice"]), rng)
            if keep is None:
                err = score_category(g, idx, _npc_best_box(p, t["dice"])[1], ev)
            else:
                if on_step is not None:
                    # Hold frame: show which dice are kept before the
                    # reroll replaces the rest. roll_dice sets the same
                    # keep flags, so this is display-only.
                    t["keep"] = [bool(k) for k in keep]
                    on_step(g)
                err = roll_dice(g, idx, keep=keep, events=ev)
        else:
            err = score_category(g, idx, _npc_best_box(p, t["dice"])[1], ev)
        if err:
            # Fallback: bank the first open box rather than stall. If even
            # that fails (or no box is open) stop - never loop forever.
            if t["rolls"] >= 1:
                open_cats = [k for k, _l in CATEGORIES if p["scores"].get(k) is None]
                if open_cats and score_category(g, idx, open_cats[0], ev) is None:
                    if on_step is not None:
                        on_step(g)
                    continue
            ev.append(f"⛔ NPC error: {err}")
            break
        if on_step is not None:
            on_step(g)
    return None
