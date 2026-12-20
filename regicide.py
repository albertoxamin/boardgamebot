"""Regicide engine - pure logic (co-op vs 12 royals, 1-4 players official;
Telegram: 2-4). Rules: official Regicide rulebook (Badgers from Mars).

Castle: 4 Jacks (atk10/hp20) on 4 Queens (15/30) on 4 Kings (20/40), top Jack face-up = enemy.
Tavern: 2-10 (each suit) + 4 Aces (=1) + Jesters by players (1p:0, 2p:0, 3p:1, 4p:2).
Hand limit: 1p:8, 2p:7, 3p:6, 4p:5. Deal to max. Win: defeat last King. Lose: cannot
cover enemy attack discard, or cannot play/yield.
Turn (4 steps): 1) play card/combo/yield, 2) suit power, 3) damage/check defeat,
4) suffer discard. Play: single card; same-number combo sum<=10; Ace (1) alone or
paired with one non-Jester card; Jester alone. Values: J=10 Q=15 K=20 in hand.
Powers (mandatory, immunity blocks own suit): Hearts heal X from discard under Tavern
(shuffle, X facedown under, rest faceup); Diamonds draw X clockwise from active,
skipping full hands; Clubs double this play's damage; Spades shield enemy attack by X
cumulative until enemy falls. Hearts before Diamonds on multi-suit plays.
Defeat: damage>=hp cumulative -> enemy discard (exact ==hp -> facedown on Tavern top),
played cards -> discard, next castle card, killer immediately plays again (no attack).
Jester (0 atk, alone): cancels immunity, no damage, no enemy attack, chooser picks next.
Enemy attack: effective = atk - spade_shield; active player discards cards one at a
time until discard total >= effective (A=1, Jester=0, royal recruited=10/15/20);
cannot cover -> team loses. Yield: skip turn; cannot yield if all others just yielded.
"""
import random

SUITS = ["♠", "♥", "♦", "♣"]
RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
ROYAL = {"J": (10, 20), "Q": (15, 30), "K": (20, 40)}
JESTERS = {1: 0, 2: 0, 3: 1, 4: 2}
HAND_LIMIT = {1: 8, 2: 7, 3: 6, 4: 5}


def card_value(c):
    if c["rank"] == "Jester":
        return 0
    return ROYAL[c["rank"]][0] if c["rank"] in ROYAL else (1 if c["rank"] == "A" else int(c["rank"]))


def card_str(c):
    return "Jester" if c["rank"] == "Jester" else f"{c['rank']}{c['suit']}"


def name_of_rg(g, user_id):
    for p in g["players"]:
        if p["user_id"] == user_id:
            return p["name"]
    return "?"


def build_tavern(nplayers):
    deck = [{"suit": s, "rank": r} for s in SUITS for r in RANKS[1:10]]  # 2-10
    deck += [{"suit": s, "rank": "A"} for s in SUITS]
    deck += [{"suit": "Joker", "rank": "Jester"} for _ in range(JESTERS.get(nplayers, 0))]
    random.shuffle(deck)
    return deck


def build_castle():
    castle = []
    for rank in ("K", "Q", "J"):  # kings bottom, jacks top
        pile = [{"suit": s, "rank": rank} for s in SUITS]
        random.shuffle(pile)
        castle = pile + castle if rank == "K" else castle + pile if rank == "J" else castle
    # simpler: kings first (bottom), then queens, then jacks (top)
    kings = [{"suit": s, "rank": "K"} for s in SUITS]
    queens = [{"suit": s, "rank": "Q"} for s in SUITS]
    jacks = [{"suit": s, "rank": "J"} for s in SUITS]
    for p in (kings, queens, jacks):
        random.shuffle(p)
    return kings + queens + jacks  # pop() draws jacks first


def new_game(chat_id, creator_id, creator_name):
    return {
        "chat_id": int(chat_id), "created_by": int(creator_id),
        "players": [{"user_id": int(creator_id), "name": creator_name, "hand": []}],
        "phase": "lobby",  # lobby|playing|discard|jester_next|won|lost
        "castle": [], "tavern": [], "discard": [],
        "enemy": None, "enemy_damage": 0, "spade_shield": 0, "immune_off": False,
        "played": [],  # cards played against current enemy (public)
        "current_index": 0, "yields": 0, "kills": 0, "board_message_id": None,
        "chat_type": "private",
    }


def hand_limit(g):
    return HAND_LIMIT.get(len(g["players"]), 5)


def start_game(g, events):
    n = len(g["players"])
    if n < 2 or n > 4:
        return "Regicide needs 2-4 players"
    g["castle"] = build_castle()
    g["tavern"] = build_tavern(n)
    g["discard"] = []
    g["enemy"] = g["castle"].pop()
    g["enemy_damage"] = 0
    g["spade_shield"] = 0
    g["immune_off"] = False
    g["played"] = []
    g["yields"] = 0
    g["kills"] = 0
    for p in g["players"]:
        p["hand"] = [g["tavern"].pop() for _ in range(hand_limit(g))]
    g["current_index"] = 0
    g["phase"] = "playing"
    events.append(f"⚔️ Regicide started with {n} players! Enemy: {card_str(g['enemy'])} "
                  f"(atk {ROYAL[g['enemy']['rank']][0]} hp {ROYAL[g['enemy']['rank']][1]}). "
                  f"Hand limit {hand_limit(g)}.")
    return None


def enemy_stats(g):
    return ROYAL[g["enemy"]["rank"]]


def effective_attack(g):
    atk, _ = enemy_stats(g)
    return max(0, atk - g["spade_shield"])


def validate_play(cards):
    """Returns (ok, error). cards: list of card dicts from one hand."""
    if not cards:
        return False, "no card"
    if any(c["rank"] == "Jester" for c in cards):
        return (len(cards) == 1, "Jester must be played alone")
    if len(cards) == 1:
        return True, ""
    if any(c["rank"] == "A" for c in cards):
        return (len(cards) == 2 and sum(1 for c in cards if c["rank"] == "A") == 1,
                "Ace pairs with exactly one other card")
    if len({c["rank"] for c in cards}) == 1:
        total = sum(card_value(c) for c in cards)
        return (total <= 10, f"combo sums to {total} (>10)")
    return False, "combo must be same number (sum<=10) or Ace+one card"


def draw_cards(g, count, start_index, events):
    drawn = 0
    n = len(g["players"])
    i = start_index
    while drawn < count and g["tavern"]:
        if len(g["players"][i]["hand"]) < hand_limit(g):
            g["players"][i]["hand"].append(g["tavern"].pop())
            drawn += 1
        i = (i + 1) % n
        if drawn < count and all(len(p["hand"]) >= hand_limit(g) for p in g["players"]):
            break
    if drawn:
        events.append(f"♦️ {drawn} card(s) drawn.")


def play_cards(g, idx, cards, events):
    """Play cards (already removed from hand by caller validation of ownership).
    Appends to g['played'], resolves powers/damage/attack. Returns error or None."""
    ok, err = validate_play(cards)
    if not ok:
        return err
    if g["phase"] != "playing":
        return "not in playing phase"
    if idx != g["current_index"]:
        return "not your turn"
    enemy = g["enemy"]
    # Jester
    if cards[0]["rank"] == "Jester":
        g["played"].append(cards[0])
        g["immune_off"] = True
        g["jester_player"] = idx
        g["yields"] = 0
        events.append("🃏 Jester: immunity cancelled, no enemy attack. Jester player picks who goes next.")
        g["phase"] = "jester_next"
        return None
    total_val = sum(card_value(c) for c in cards)
    suits_present = []
    for c in cards:
        if c["suit"] not in suits_present:
            suits_present.append(c["suit"])
    immune = (enemy["suit"] in suits_present) and not g["immune_off"]
    # Powers, Hearts before Diamonds; Spades/Clubs modify later steps.
    for suit in ("♥", "♦"):
        if suit not in suits_present or (immune and suit == enemy["suit"]):
            continue
        if suit == "♥":
            random.shuffle(g["discard"])
            n_back = min(total_val, len(g["discard"]))
            under = [g["discard"].pop() for _ in range(n_back)]
            g["tavern"] = g["tavern"] + under  # face-down under tavern (bottom)
            events.append(f"♥️ Heal: {n_back} card(s) back under Tavern.")
        if suit == "♦":
            draw_cards(g, total_val, idx, events)
    # Spades shield (cumulative, immune blocks)
    if "♠" in suits_present and not (immune and "♠" == enemy["suit"]):
        g["spade_shield"] += total_val
        events.append(f"♠ Shield +{total_val} (total shield {g['spade_shield']}).")
    # Damage (clubs double, immune blocks)
    dmg = total_val * 2 if ("♣" in suits_present and not (immune and "♣" == enemy["suit"])) else total_val
    g["played"].extend(cards)
    g["enemy_damage"] += dmg
    _, hp = enemy_stats(g)
    events.append(f"⚔️ {g['players'][idx]['name']} plays {'+'.join(card_str(c) for c in cards)} "
                  f"for {dmg} damage (enemy {g['enemy_damage']}/{hp}).")
    g["yields"] = 0
    if g["enemy_damage"] >= hp:
        exact = g["enemy_damage"] == hp
        if exact:
            g["tavern"].append(enemy)  # facedown on top of tavern (pop end)
            events.append(f"💛 Exact kill! {card_str(enemy)} goes on top of Tavern as an ally.")
        else:
            g["discard"].append(enemy)
            events.append(f"☠️ {card_str(enemy)} defeated (discarded).")
        g["discard"].extend(g["played"])
        g["played"] = []
        g["kills"] += 1
        if not g["castle"]:
            g["phase"] = "won"
            g["enemy"] = None
            events.append("🏆 All 12 royals defeated - the team wins!")
            return None
        g["enemy"] = g["castle"].pop()
        g["enemy_damage"] = 0
        g["spade_shield"] = 0
        g["immune_off"] = False
        events.append(f"👑 Next enemy: {card_str(g['enemy'])} - {g['players'][idx]['name']} plays again.")
        return None  # same player, no enemy attack
    # Enemy attacks: active player must discard, unless shield covers it fully
    eff = effective_attack(g)
    if eff == 0:
        g["discard_needed"] = 0
        g["discard_total"] = 0
        g["current_index"] = (idx + 1) % len(g["players"])
        g["phase"] = "playing"
        events.append(f"🛡️ Shield covers the attack from {card_str(enemy)} (0) - no discard. "
                      f"Turn passes to {g['players'][g['current_index']]['name']}.")
        return None
    if not g["players"][idx]["hand"]:
        g["phase"] = "lost"
        g["discard_needed"] = eff
        g["discard_total"] = 0
        events.append(f"💀 {g['players'][idx]['name']} has no cards to cover the "
                      f"{eff}-point attack - the team loses.")
        return None
    g["phase"] = "discard"
    g["discard_needed"] = eff
    g["discard_total"] = 0
    events.append(f"💥 {card_str(enemy)} attacks for {g['discard_needed']} - "
                  f"{g['players'][idx]['name']} must discard card(s) worth ≥{g['discard_needed']}.")
    return None


def discard_cards(g, idx, cards, events):
    """Discard one or more cards at once during enemy attack. Returns error or None."""
    if g["phase"] != "discard":
        return "not in discard phase"
    if idx != g["current_index"]:
        return "only the attacked player discards"
    if not cards and not g["players"][idx]["hand"]:
        g["phase"] = "lost"
        events.append("💀 Cannot cover the attack - the team loses.")
        return None
    if not cards:
        return "select at least one card to discard"
    g["discard_total"] += sum(card_value(c) for c in cards)
    g["discard"].extend(cards)
    events.append(f"🗑 {g['players'][idx]['name']} discards "
                  f"{', '.join(card_str(c) for c in cards)} "
                  f"({g['discard_total']}/{g['discard_needed']}).")
    if g["discard_total"] >= g["discard_needed"]:
        g["current_index"] = (idx + 1) % len(g["players"])
        g["phase"] = "playing"
    elif not g["players"][idx]["hand"]:
        g["phase"] = "lost"
        events.append("💀 Cannot cover the attack - the team loses.")
    return None


def discard_card(g, idx, card, events):
    """One discard step during enemy attack. Returns error or None."""
    return discard_cards(g, idx, [card], events)


def yield_turn(g, idx, events):
    if g["phase"] != "playing":
        return "not in playing phase"
    if idx != g["current_index"]:
        return "not your turn"
    if g["yields"] >= len(g["players"]):
        return "cannot yield - everyone already yielded"
    g["yields"] += 1
    events.append(f"⏭ {g['players'][idx]['name']} yields.")
    g["current_index"] = (idx + 1) % len(g["players"])
    return None


def jester_next(g, idx, events):
    if g["phase"] != "jester_next":
        return "not after a Jester"
    # idx is the newly chosen current player (any player, incl. jester player)
    g["current_index"] = idx
    g["phase"] = "playing"
    events.append(f"🎯 {g['players'][idx]['name']} goes next.")
    return None


# ---------- NPC autoplay (FB-0302) ----------
def _is_npc(p):
    return bool(p.get("npc") or p.get("user_id") == -1)


def _npc_card_cost(g, c):
    """What keeping this card is worth (discard/play preservation cost)."""
    if c["rank"] == "Jester":
        return 100.0  # never throw the Jester away as discard fodder
    cost = float(card_value(c))
    if c["rank"] in ROYAL:
        cost += 3.0  # recruited royal: big play and big discard cover
    if c["rank"] == "A":
        cost += 1.0  # pairs with anything, triggers two suit powers
    if c["suit"] == "♣":
        cost += 2.0  # double damage
    elif c["suit"] == "♠":
        cost += 1.5 if effective_attack(g) > 0 else 0.5
    elif c["suit"] == "♦":
        cost += 1.0 if g["tavern"] else 0.0
    elif c["suit"] == "♥":
        cost += 1.0 if g["discard"] else 0.0
    return cost


def _npc_choose_discard(g, hand, needed):
    """Cheapest sufficient discard subset (list of hand card objects), or
    None if the whole hand cannot cover `needed`. Jesters (value 0) are
    never part of a sufficient subset."""
    from itertools import combinations
    usable = [c for c in hand if c["rank"] != "Jester"]
    best, best_cost = None, None
    for size in range(1, len(usable) + 1):
        for combo in combinations(usable, size):
            total = sum(card_value(c) for c in combo)
            if total < needed:
                continue
            # Cheapest cards first, slight preference for fewer cards and
            # for not overshooting the attack by much.
            cost = (sum(_npc_card_cost(g, c) for c in combo)
                    + 0.5 * size + 0.3 * (total - needed))
            if best_cost is None or cost < best_cost:
                best, best_cost = list(combo), cost
    return best


def _npc_legal_plays(hand):
    """Every legal play from a hand: singles (incl. Jester), same-number
    combos summing to <=10, and Ace + one other card."""
    from itertools import combinations
    plays = [[c] for c in hand]
    by_rank = {}
    for c in hand:
        if c["rank"] not in ("A", "Jester") and c["rank"] not in ROYAL:
            by_rank.setdefault(c["rank"], []).append(c)
    for same in by_rank.values():
        for size in range(2, len(same) + 1):
            for combo in combinations(same, size):
                if sum(card_value(c) for c in combo) <= 10:
                    plays.append(list(combo))
    aces = [c for c in hand if c["rank"] == "A"]
    others = [c for c in hand if c["rank"] not in ("A", "Jester")]
    for ace in aces:
        for other in others:
            plays.append([ace, other])
    return plays


def _npc_expected_self_draws(g, idx, cards, total_val):
    """How many of a Diamonds draw would land in the NPC's own hand
    (draw starts at the active player, skipping full hands; hand sizes
    are public). Drawn cards can help cover the enemy attack."""
    sizes = [len(p["hand"]) for p in g["players"]]
    sizes[idx] -= len(cards)
    limit = hand_limit(g)
    drawn, i, left = 0, idx, min(total_val, len(g["tavern"]))
    while left > 0 and any(s < limit for s in sizes):
        if sizes[i] < limit:
            sizes[i] += 1
            left -= 1
            if i == idx:
                drawn += 1
        i = (i + 1) % len(sizes)
    return drawn


def _npc_play_score(g, idx, cards):
    """Heuristic value of a non-Jester play (higher is better). A play
    that cannot cover the resulting enemy attack scores very low: it
    loses the game on the spot unless nothing else is possible."""
    hand = g["players"][idx]["hand"]
    remaining = [c for c in hand if c not in cards]
    enemy = g["enemy"]
    atk, hp = enemy_stats(g)
    hp_left = hp - g["enemy_damage"]
    total_val = sum(card_value(c) for c in cards)
    suits = {c["suit"] for c in cards}
    immune_suit = enemy["suit"] if not g["immune_off"] else None
    clubs_live = "♣" in suits and immune_suit != "♣"
    dmg = total_val * 2 if clubs_live else total_val
    score = float(min(dmg, hp_left))            # useful damage
    score -= 0.45 * sum(_npc_card_cost(g, c) for c in cards)
    score += 1.0 * (len(cards) - 1)             # combos amortise the attack
    if dmg >= hp_left:
        score += 25.0                           # kill: no attack, play again
        if dmg == hp_left:
            score += 15.0                       # exact: royal joins the Tavern
        else:
            score -= 0.4 * (dmg - hp_left)      # overkill waste
        if not remaining and g["castle"]:
            score -= 4.0  # killer must face the next enemy empty-handed
        return score
    # Suit powers (immunity blocks the enemy's own suit).
    if "♥" in suits and immune_suit != "♥":
        score += 1.2 * min(total_val, len(g["discard"]))
    self_draws = 0
    if "♦" in suits and immune_suit != "♦":
        slots = sum(max(0, hand_limit(g) - (len(p["hand"])
                    - (len(cards) if i == idx else 0)))
                    for i, p in enumerate(g["players"]))
        score += 2.0 * min(total_val, len(g["tavern"]), slots)
        self_draws = _npc_expected_self_draws(g, idx, cards, total_val)
    shield_gain = 0
    if "♠" in suits and immune_suit != "♠":
        shield_gain = max(0, min(total_val, atk - g["spade_shield"]))
        score += 0.9 * shield_gain
    # Enemy attack: the NPC must discard from what is left (plus any
    # cards it is about to draw). Price that discard in, or forbid the
    # play outright if it cannot be covered.
    eff = max(0, atk - g["spade_shield"] - shield_gain)
    if eff > 0:
        cover = _npc_choose_discard(g, remaining, eff)
        if cover is None:
            if self_draws and sum(card_value(c) for c in remaining) \
                    + 5 * self_draws >= eff:
                score -= 6.0  # probably covered by the draw, but risky
            else:
                score -= 1000.0  # suicidal: cannot cover the attack
        else:
            score -= 0.8 * sum(_npc_card_cost(g, c) for c in cover)
    return score


def _npc_jester_score(g, idx, hand):
    """Value of playing the Jester now. Saved unless it escapes a lost
    position or unlocks a strong play the enemy is immune to."""
    others = [c for c in hand if c["rank"] != "Jester"]
    if not others:
        return -20.0  # only card: yield first if the team can play
    best_other = max(_npc_play_score(g, idx, cards)
                     for cards in _npc_legal_plays(others))
    if best_other < -500:
        return 50.0  # every real play dies to the attack: escape
    if not g["immune_off"]:
        blocked = [card_value(c) for c in others if c["suit"] == g["enemy"]["suit"]]
        if blocked and max(blocked) >= 7:
            return 10.0 + 0.5 * max(blocked)
    return -20.0


def _npc_choose_play(g, idx, rng):
    """("play", cards) or ("yield", None) for the NPC's main decision."""
    hand = g["players"][idx]["hand"]
    can_yield = g.get("yields", 0) < len(g["players"])
    if not hand:
        return ("yield", None) if can_yield else (None, None)
    # Strategic yield only while it cannot strand an empty-handed player:
    # the engine allows a full cycle of yields, after which a player with
    # no cards has no legal move at all. So never yield strategically
    # when a teammate is empty-handed, nor as the last yielder.
    can_yield = (g.get("yields", 0) < len(g["players"]) - 1
                 and all(p["hand"] for p in g["players"]))
    hp_left = enemy_stats(g)[1] - g["enemy_damage"]
    # Yield baseline: worth more when the enemy is nearly dead and a
    # teammate might land the exact kill the NPC would overkill, or
    # when the NPC's hand is nearly empty and needs a Diamonds refill.
    yield_score = 0.0
    if hp_left <= 10 and any(len(p["hand"]) for i, p in enumerate(g["players"])
                             if i != idx):
        yield_score += 4.0
    if len(hand) <= 2:
        yield_score += 2.0
    best_cards, best_score = None, None
    for cards in _npc_legal_plays(hand):
        if cards[0]["rank"] == "Jester":
            score = _npc_jester_score(g, idx, hand)
        else:
            score = _npc_play_score(g, idx, cards)
        score += rng.random() * 0.01
        if best_score is None or score > best_score:
            best_cards, best_score = cards, score
    if can_yield and (best_score < yield_score or best_score < -500):
        return ("yield", None)
    return ("play", best_cards)


def _npc_move(g, idx, ev, rng):
    """One NPC decision. Returns an error string or None."""
    hand = g["players"][idx]["hand"]
    if g["phase"] == "jester_next":
        # Hand sizes are public; pick the best-stocked teammate (or self).
        target = max(range(len(g["players"])),
                     key=lambda i: (len(g["players"][i]["hand"]),
                                    rng.random() * 0.01))
        return jester_next(g, target, ev)
    if g["phase"] == "discard":
        needed = g.get("discard_needed", 0) - g.get("discard_total", 0)
        if needed <= 0:
            return "discard already covered"
        cards = _npc_choose_discard(g, hand, needed)
        if cards is None:
            cards = list(hand)  # cannot cover: discard all, team loses
        for c in cards:
            hand.remove(c)
        err = discard_cards(g, idx, cards, ev)
        if err:
            hand.extend(cards)
        return err
    # phase == "playing"
    if not g.get("enemy"):
        return "no enemy"
    action, cards = _npc_choose_play(g, idx, rng)
    if action is None and not hand \
            and not any(p["hand"] for p in g["players"]):
        # No cards anywhere and no yield left: the team cannot play.
        g["phase"] = "lost"
        ev.append("💀 No cards left to play - the team loses.")
        return None
    if action == "yield":
        return yield_turn(g, idx, ev)
    if action != "play" or not cards:
        return "no legal move (empty hand, cannot yield)"
    for c in cards:
        hand.remove(c)
    err = play_cards(g, idx, cards, ev)
    if err:
        hand.extend(cards)
    return err


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """FB-0302: play NPC turns by itself until a human must act (or the
    game ends) - same pattern as solstis/knarr/fugu autoplay_npcs.
    Actor: players[jester_player] in phase "jester_next" (pick who goes
    next), else players[current_index] in phases "playing" (play/yield)
    and "discard" (cover the enemy attack). After a kill the same player
    plays again, so an NPC killer keeps going; a Jester target who is
    human ends the autoplay.

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC decision (the NPC-to-move
    frame), then after each distinct decision - play/yield, the
    discard covering the enemy attack, and every Jester next-player
    choice, across back-to-back NPCs (co-op: a kill keeps the same
    NPC going, a Jester can hand straight to another NPC) - so the
    caller can snapshot the board and the Mini App can tick through
    the cards landing one by one. The last call sees the final state.
    on_step must not mutate the game."""
    rng = rng or random
    ev = events if events is not None else []
    guard = 0
    started = False
    while g.get("phase") in ("playing", "discard", "jester_next") and g.get("players"):
        if g["phase"] == "jester_next":
            idx = g.get("jester_player", g.get("current_index"))
        else:
            idx = g.get("current_index")
        if idx is None or not (0 <= idx < len(g["players"])) \
                or not _is_npc(g["players"][idx]):
            break
        guard += 1
        if guard > 2000:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        err = _npc_move(g, idx, ev, rng)
        if err:
            # Fallbacks: yield a main turn, concede an uncoverable
            # discard, or hand a Jester choice to the current player.
            # If none applies, stop rather than loop or corrupt state.
            if g["phase"] == "playing" and yield_turn(g, idx, ev) is None:
                if on_step is not None:
                    on_step(g)
                continue
            if g["phase"] == "discard" and not g["players"][idx]["hand"] \
                    and discard_cards(g, idx, [], ev) is None:
                if on_step is not None:
                    on_step(g)
                continue
            if g["phase"] == "jester_next" \
                    and jester_next(g, g["current_index"], ev) is None:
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
