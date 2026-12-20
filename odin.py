"""Odin (Helvetiq, 2024) engine: ladder-climbing card shedding.

2-6 players, 54 cards (numbers 1-9 in 6 colours); with 2 players two
colours are removed (36 cards). Deal 9 each. In turn, lead with 1 card
(or all of your hand if it is a single colour/number), otherwise play
the same number of cards as the table or one more, as a same-colour or
same-number set whose digits, sorted high-to-low, form a higher number
than the table. After playing you take 1 card from the previous set
(rest discarded). Pass freely; when everyone else has passed, the last
player discards the table and leads a new round. Going out ends the
hand at once (no pickup); everyone else scores 1 fewer per card left
in hand: each player starts at 15 and subtracts their hand size at
the end of every hand. First to reach 0 wins (ties share victory).

Hands are private: this module never serialises other players' hands
for display; bot.py filters board JSON per viewer.
"""
import random

# Sheet rows top-to-bottom (BGA odin_cards_minified.jpg, 6 rows x 10 cols).
SUITS = ["blue", "red", "pink", "green", "black", "orange"]
SUIT_HEX = {"blue": "#2563eb", "red": "#dc2626", "pink": "#ec4899",
            "green": "#16a34a", "black": "#111827", "orange": "#f97316"}
RANKS = list(range(1, 10))
HAND_SIZE = 9
START_SCORE = 15
MAX_PLAYERS = 6


def card_str(c):
    return f"{c['rank']}{c['suit'][0]}"  # e.g. 6b = 6 blue


def set_value(cards):
    """Digits sorted high-to-low form the number: [2,8] -> 82, [5] -> 5."""
    return int("".join(str(r) for r in sorted((c["rank"] for c in cards), reverse=True)))


def is_mono(cards):
    return (len({c["suit"] for c in cards}) == 1
            or len({c["rank"] for c in cards}) == 1)


def suits_in_play(nplayers):
    return SUITS[:4] if nplayers == 2 else list(SUITS)  # 2P: remove 2 colours


def build_deck(nplayers):
    deck = [{"suit": s, "rank": r} for s in suits_in_play(nplayers) for r in RANKS]
    random.shuffle(deck)
    return deck


def new_game(chat_id, creator_id, creator_name):
    return {
        "chat_id": int(chat_id), "created_by": int(creator_id),
        "players": [{"user_id": int(creator_id), "name": creator_name,
                     "hand": [], "score": START_SCORE}],
        "phase": "lobby",  # lobby|playing|pickup|game_end
        "deck": [], "discard": [], "table": [], "pending_play": [],
        "table_value": None, "current_index": 0, "last_player": None,
        "passes": 0, "pickup_player": None, "hand_starter": 0, "hand_no": 0,
        "winners": [], "board_message_id": None,
    }


def name_of(g, user_id):
    for p in g["players"]:
        if p["user_id"] == user_id:
            return p["name"]
    return "?"


def start_hand(g, events, starter):
    g["hand_no"] = g.get("hand_no", 0) + 1
    g["deck"] = build_deck(len(g["players"]))
    g["discard"] = []
    g["table"] = []
    g["pending_play"] = []
    g["table_value"] = None
    g["passes"] = 0
    g["pickup_player"] = None
    g["last_player"] = None
    g["hand_starter"] = starter
    g["current_index"] = starter
    for p in g["players"]:
        p["hand"] = [g["deck"].pop() for _ in range(HAND_SIZE)]
    g["phase"] = "playing"
    events.append(f"🃏 New hand dealt (9 each) - {g['players'][starter]['name']} leads with 1 card.")


def start_game(g, events):
    if len(g["players"]) < 2:
        return "need at least 2 players"
    start_hand(g, events, 0)
    return None


def validate_play(g, idx, cards):
    """Returns error string or None. Leadership (empty table) vs response."""
    if g["phase"] != "playing":
        return "not in playing phase"
    if idx != g["current_index"]:
        return "not your turn"
    if not cards:
        return "select at least one card"
    # Caller removes the played cards before calling, so the pre-play
    # hand is hand + cards (ownership itself is checked by the caller).
    hand = g["players"][idx]["hand"] + list(cards)
    if not g["table"]:
        # Leading a round: 1 card, or all of your hand if it is mono.
        if len(cards) == 1 or (len(cards) == len(hand) and is_mono(hand)):
            return None
        return ("lead with 1 card" + (" or all of your hand (single colour/number)"
                                      if is_mono(hand) else ""))
    # Responding to the table set.
    if len(cards) not in (len(g["table"]), len(g["table"]) + 1):
        return f"play {len(g['table'])} or {len(g['table']) + 1} cards"
    if len(cards) >= 2 and not is_mono(cards):
        return "a set of 2+ cards must share a colour or a number"
    if set_value(cards) <= g["table_value"]:
        return f"must beat {g['table_value']} (your set is {set_value(cards)})"
    return None


def end_hand(g, events, winner_idx):
    for p in g["players"]:
        p["score"] = max(0, p["score"] - len(p["hand"]))
    events.append(f"🏁 {g['players'][winner_idx]['name']} goes out! "
                  + " · ".join(f"{p['name']} -{len(p['hand'])} = {p['score']}"
                               for p in g["players"]))
    if any(p["score"] <= 0 for p in g["players"]):
        g["winners"] = [i for i, p in enumerate(g["players"]) if p["score"] <= 0]
        g["phase"] = "game_end"
        events.append("🏆 Game over - first to 0 wins: "
                      + ", ".join(g["players"][i]["name"] for i in g["winners"]) + "!")
        return
    start_hand(g, events, (g["hand_starter"] + 1) % len(g["players"]))


def play_cards(g, idx, cards, events):
    """Cards are already removed from the player's hand by the caller.
    Returns error or None. Non-lead plays enter the pickup phase."""
    err = validate_play(g, idx, cards)
    if err:
        return err
    name = g["players"][idx]["name"]
    if not g["table"]:
        g["table"] = list(cards)
        g["table_value"] = set_value(cards)
        g["last_player"] = idx
        g["passes"] = 0
        events.append(f"🎴 {name} leads {set_value(cards)} "
                      f"({', '.join(card_str(c) for c in cards)}).")
        if not g["players"][idx]["hand"]:
            end_hand(g, events, idx)
        else:
            g["current_index"] = (idx + 1) % len(g["players"])
        return None
    prev = list(g["table"])
    events.append(f"🎴 {name} plays {set_value(cards)} "
                  f"({', '.join(card_str(c) for c in cards)}) over {g['table_value']}.")
    if not g["players"][idx]["hand"]:
        g["table"] = list(cards)  # hand ends now, no pickup
        end_hand(g, events, idx)
        return None
    g["pending_play"] = list(cards)
    g["pickup_player"] = idx
    g["last_player"] = idx
    g["phase"] = "pickup"
    events.append(f"✋ {name}: take 1 card from the previous set "
                  f"({', '.join(card_str(c) for c in prev)}); the rest are discarded.")
    return None


def choose_pickup(g, idx, card, events):
    if g["phase"] != "pickup":
        return "not in pickup phase"
    if idx != g["pickup_player"]:
        return "only the player who just played picks up"
    match = next((c for c in g["table"]
                  if c["suit"] == card["suit"] and c["rank"] == card["rank"]), None)
    if match is None:
        return "that card is not in the previous set"
    name = g["players"][idx]["name"]
    g["table"] = [c for c in g["table"] if c is not match]
    g["discard"].extend(g["table"])  # the rest of the previous set
    g["players"][idx]["hand"].append(match)
    g["table"] = list(g["pending_play"])
    g["pending_play"] = []
    g["table_value"] = set_value(g["table"])
    g["pickup_player"] = None
    g["passes"] = 0
    g["phase"] = "playing"
    g["current_index"] = (idx + 1) % len(g["players"])
    events.append(f"✋ {name} takes {card_str(match)}; {g['table_value']} to beat.")
    return None


def pass_turn(g, idx, events):
    if g["phase"] != "playing":
        return "not in playing phase"
    if idx != g["current_index"]:
        return "not your turn"
    if not g["table"]:
        return "you must lead a card"
    name = g["players"][idx]["name"]
    events.append(f"⏭ {name} passes.")
    g["passes"] += 1
    if g["passes"] >= len(g["players"]) - 1:
        g["discard"].extend(g["table"])
        g["table"] = []
        g["table_value"] = None
        g["passes"] = 0
        g["current_index"] = g["last_player"]
        events.append(f"🔁 Everyone passed - table discarded, "
                      f"{g['players'][g['last_player']]['name']} leads a new round with 1 card.")
    else:
        g["current_index"] = (idx + 1) % len(g["players"])
    return None


# ---------- NPC autoplay (FB-0302) ----------
def _is_npc(p):
    return bool(p.get("npc") or p.get("user_id") == -1)


def _npc_hand_structure(hand):
    """How well a hand groups into same-colour / same-number sets."""
    suits, ranks = {}, {}
    for c in hand:
        suits[c["suit"]] = suits.get(c["suit"], 0) + 1
        ranks[c["rank"]] = ranks.get(c["rank"], 0) + 1
    return (sum(n * n for n in suits.values())
            + sum(n * n for n in ranks.values()))


def _npc_pickup_value(hand, card):
    """Value of taking `card` into `hand` (the hand after playing)."""
    same_suit = sum(1 for c in hand if c["suit"] == card["suit"])
    same_rank = sum(1 for c in hand if c["rank"] == card["rank"])
    value = 1.2 * same_suit + 1.5 * same_rank - 0.15 * card["rank"]
    if hand and is_mono(hand + [card]):
        value += 4  # a mono hand can be dumped whole on a lead
    return value


def _npc_choose_pickup(g, idx, rng):
    hand = g["players"][idx]["hand"]
    return max(g["table"],
               key=lambda c: _npc_pickup_value(hand, c) + rng.random() * 0.01)


def _npc_legal_plays(g, idx):
    """All legal response sets (lists of the actual hand card objects)."""
    from itertools import combinations
    hand = g["players"][idx]["hand"]
    plays = []
    for size in (len(g["table"]), len(g["table"]) + 1):
        if size < 1 or size > len(hand):
            continue
        for combo in combinations(hand, size):
            if size >= 2 and not is_mono(combo):
                continue
            if set_value(combo) > g["table_value"]:
                plays.append(list(combo))
    return plays


def _npc_play_score(g, idx, cards):
    """Heuristic value of a response play (higher is better)."""
    hand = g["players"][idx]["hand"]
    remaining = [c for c in hand if c not in cards]
    if not remaining:
        return 1000  # going out ends the hand at once
    value = set_value(cards)
    score = 9.0 * (len(cards) - 1)          # net shed beyond the pickup
    score -= 0.55 * sum(c["rank"] for c in cards)  # keep high cards back
    score += 0.35 * _npc_hand_structure(remaining)
    # A table set that is hard to beat likely wins the round, and the
    # winner leads (sheds) again: reward a high leading digit / big set.
    leading = value / (10 ** (len(cards) - 1))
    score += max(0.0, leading - 6) * 1.6 + 1.2 * (len(cards) - 1)
    if len(remaining) == 1:
        score += 6  # one card from going out
    # The pickup comes from the previous set: credit the best fit.
    if g["table"]:
        score += 0.5 * max(_npc_pickup_value(remaining, c) for c in g["table"])
    return score


def _npc_choose_lead(g, idx, rng):
    """Cards to lead with: the whole hand if mono, else one card."""
    hand = g["players"][idx]["hand"]
    if len(hand) > 1 and is_mono(hand):
        return list(hand)  # dump it and go out
    def lead_score(card):
        remaining = [c for c in hand if c is not card]
        score = 0.35 * _npc_hand_structure(remaining)
        if len(hand) <= 3:
            score += 0.8 * card["rank"]  # try to win the round, lead again
        else:
            score -= 0.7 * card["rank"]  # shed low, keep beaters and sets
            if any(c["suit"] == card["suit"] for c in remaining):
                score -= 1.0
            if any(c["rank"] == card["rank"] for c in remaining):
                score -= 1.0
        return score + rng.random() * 0.01
    return [max(hand, key=lead_score)]


def _npc_move(g, idx, ev, rng):
    """One NPC decision. Returns an error string or None."""
    hand = g["players"][idx]["hand"]
    if g["phase"] == "pickup":
        if not g["table"]:
            return "nothing to pick up"
        return choose_pickup(g, idx, _npc_choose_pickup(g, idx, rng), ev)
    if not hand:
        return "empty hand"
    if not g["table"]:
        cards = _npc_choose_lead(g, idx, rng)
    else:
        plays = _npc_legal_plays(g, idx)
        if not plays:
            return pass_turn(g, idx, ev)
        cards = max(plays, key=lambda cs: _npc_play_score(g, idx, cs)
                    + rng.random() * 0.01)
        # Rare strategic pass: only a very expensive play is available,
        # the hand is still big, passing does not hand the round to the
        # leader, and the leader is not about to go out. In 2P a pass
        # always ends the round, so never pass there with a play in hand.
        avg_rank = sum(c["rank"] for c in cards) / len(cards)
        leader = g.get("last_player")
        if (len(g["players"]) >= 3 and len(hand) >= 7 and len(cards) < len(hand)
                and avg_rank >= 8.5 and g.get("passes", 0) < len(g["players"]) - 2
                and leader is not None and len(g["players"][leader]["hand"]) > 2):
            return pass_turn(g, idx, ev)
    # play_cards expects the cards already removed from the hand (the
    # bot layer does this for humans); restore them if it errors.
    for c in cards:
        hand.remove(c)
    err = play_cards(g, idx, cards, ev)
    if err:
        hand.extend(cards)
    return err


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """FB-0302: play NPC turns by itself until a human must act (or the
    game ends) - same pattern as solstis/knarr/fugu autoplay_npcs.
    Actor: players[pickup_player] in phase "pickup" (take 1 card from
    the previous set), else players[current_index] in phase "playing"
    (lead / respond / pass). A new hand is dealt inside end_hand, so an
    all-NPC game runs to game_end in one call.

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC decision (the NPC-to-move
    frame), then after each distinct decision - lead/respond/pass and
    every pickup choice, across back-to-back NPCs - so the caller can
    snapshot the board and the Mini App can tick through the cards
    landing one by one. The last call sees the final state.
    on_step must not mutate the game."""
    rng = rng or random
    ev = events if events is not None else []
    guard = 0
    started = False
    while g.get("phase") in ("playing", "pickup") and g.get("players"):
        idx = g.get("pickup_player") if g["phase"] == "pickup" else g.get("current_index")
        if idx is None or not (0 <= idx < len(g["players"])) \
                or not _is_npc(g["players"][idx]):
            break
        guard += 1
        if guard > 5000:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        err = _npc_move(g, idx, ev, rng)
        if err:
            # Fallbacks, cheapest first: pass a response, take the first
            # pickup card. If neither applies, stop rather than loop.
            if g["phase"] == "playing" and g["table"] \
                    and pass_turn(g, idx, ev) is None:
                if on_step is not None:
                    on_step(g)
                continue
            if g["phase"] == "pickup" and g["table"] \
                    and choose_pickup(g, idx, g["table"][0], ev) is None:
                if on_step is not None:
                    on_step(g)
                continue
            ev.append(f"⛔ NPC error: {err}")
            if on_step is not None:
                on_step(g)
            break
        if on_step is not None:
            on_step(g)
    return None
