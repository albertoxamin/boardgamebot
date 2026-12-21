"""Love Letter engine (FB-0335).

Pure, serialisable-dict engine for Love Letter (Seiji Kanai,
2019 Z-Man edition -- BGG 277085, the edition Board Game Arena
implements: release 261119-1938, table 966585494; client JS/CSS
+ card sheet in sources/loveletter/bga/).  The rulebook PDF
supplied with the request (assets/loveletter/rulebook.pdf) is
the older Premium Edition (2-8 players, extra Jester/Bishop/...
cards); the BGA table and BGG link are the 2019 2-6 player
edition, so that is what is implemented here -- see
INTEGRATION-loveletter.md for the mismatch note.

21 cards: Spy 0 x2, Guard 1 x6, Priest 2 x2, Baron 3 x2,
Handmaid 4 x2, Prince 5 x2, Chancellor 6 x2, King 7, Countess
8, Princess 9.  Each round one card is burned face down (plus
three face up in a 2-player game), everyone is dealt one card,
and on your turn you draw one and play one, applying its
effect.  Countess must be played with King/Prince in hand;
playing/discarding the Princess knocks you out.  A round ends
when one player remains or the deck is empty at the end of a
turn (highest hand wins, discard-pile sum breaks ties, still
tied = shared).  The sole surviving Spy player also gains a
favour token.  First to 6/5/4/3/3 tokens (2/3/4/5/6 players)
wins; a tie at the target plays on until someone leads.

Private information: hands are only sent to their owner in
state_for_player; Priest/Baron peeks are stored per viewer and
only ever serialised to that viewer; events never name a
hidden card.
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 6
# value -> (name, copies, effect text as printed on BGA cards)
CARDS = {
    0: ("Spy", 2, "At the end of the round, if you are the only "
        "player still in the round who played or discarded a "
        "Spy, gain 1 favor token."),
    1: ("Guard", 6, "Choose another player and name a non-Guard "
        "card. If that player has that card, they are out of "
        "the round."),
    2: ("Priest", 2, "Choose and look at another player's hand."),
    3: ("Baron", 2, "Choose and secretly compare hands with "
        "another player. Whoever has the lower value is out of "
        "the round."),
    4: ("Handmaid", 2, "Until your next turn, other players "
        "cannot choose you for their card effects."),
    5: ("Prince", 2, "Choose any player (including yourself). "
        "That player discards their hand and redraws."),
    6: ("Chancellor", 2, "Draw 2 cards. Keep 1 card and put "
        "your other 2 on the bottom of the deck in any order."),
    7: ("King", 1, "Choose and trade hands with another player."),
    8: ("Countess", 1, "If the King or Prince is in your hand, "
        "you must play this card."),
    9: ("Princess", 1, "If you play or discard this card, you "
        "are out of the round."),
}
TOKENS_TO_WIN = {2: 6, 3: 5, 4: 4, 5: 3, 6: 3}
TARGET_CARDS = (1, 2, 3, 5, 7)   # need another player (Prince: any)


def card_name(value):
    return CARDS[value][0]


def card_label(value):
    return f"{value} {CARDS[value][0]}"


def full_deck():
    deck = []
    for value in sorted(CARDS):
        deck.extend([value] * CARDS[value][1])
    return deck


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "discard": [], "tokens": 0, "in_round": True,
            "protected": False}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "phase": "lobby", "step": None,
            "players": [new_player(creator_id, creator_name)],
            "created_by": creator_id, "current": 0, "deck": [],
            "burned": [], "faceup_burn": [], "round": 0,
            "pending_card": None, "pending_target": None,
            "chancellor_bottom": [], "peeks": [],
            "last_reveal": [], "round_winners": [],
            "winners": [], "winner": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    del g["events"][:-40]


def actor_index(g):
    if g["phase"] != "play":
        return None
    return g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def _alive(g):
    return [i for i, p in enumerate(g["players"]) if p["in_round"]]


def start_game(g, rng=None):
    if g["phase"] != "lobby":
        return "already started"
    if not MIN_PLAYERS <= len(g["players"]) <= MAX_PLAYERS:
        return f"Love Letter is {MIN_PLAYERS}-{MAX_PLAYERS} players"
    g["phase"] = "play"
    g["round"] = 0
    _start_round(g, starter=0, rng=rng)
    return None


def _start_round(g, starter, rng=None):
    rng = rng or random
    deck = full_deck()
    rng.shuffle(deck)
    g["round"] += 1
    g["burned"] = [deck.pop()]
    g["faceup_burn"] = [deck.pop() for _ in range(3)] \
        if len(g["players"]) == 2 else []
    for p in g["players"]:
        p["hand"] = [deck.pop()]
        p["discard"] = []
        p["in_round"] = True
        p["protected"] = False
    g["deck"] = deck
    g["peeks"] = []
    g["pending_card"] = None
    g["pending_target"] = None
    g["chancellor_bottom"] = []
    _event(g, f"💌 Round {g['round']} — first to "
              f"{TOKENS_TO_WIN[len(g['players'])]} favour tokens. "
              f"{g['players'][starter]['name']} starts.")
    _begin_turn(g, starter)


def _begin_turn(g, idx):
    g["current"] = idx
    p = g["players"][idx]
    p["protected"] = False        # Handmaid expires now
    # Peeks by this player from earlier are stale by now.
    g["peeks"] = [pk for pk in g["peeks"] if pk["viewer"] != idx]
    if g["deck"]:
        p["hand"].append(g["deck"].pop())
    g["step"] = "play"


def _opt(oid, label, enabled=True):
    return {"id": oid, "label": label, "enabled": enabled}


def _targets(g, actor, card):
    out = []
    for i, p in enumerate(g["players"]):
        if not p["in_round"]:
            continue
        if i == actor:
            if card == 5:
                out.append(i)
            continue
        if p["protected"]:
            continue
        out.append(i)
    return out


def pending_options(g):
    """Options for the actor only (labels safe for Telegram)."""
    if g["phase"] != "play":
        return []
    actor = g["current"]
    p = g["players"][actor]
    if g["step"] == "play":
        forced = 8 in p["hand"] and (7 in p["hand"]
                                      or 5 in p["hand"])
        return [_opt(f"play_{i}",
                     f"Play {card_label(v)}"
                     + (" (Countess forced)" if forced else ""))
                for i, v in enumerate(p["hand"])
                if not forced or v == 8]
    if g["step"] == "target":
        card = g["pending_card"]
        return [_opt(f"target_{i}",
                     f"{card_name(card)} → "
                     f"{g['players'][i]['name']}")
                for i in _targets(g, actor, card)]
    if g["step"] == "guard":
        t = g["players"][g["pending_target"]]["name"]
        return [_opt(f"guess_{v}", f"Guess {t}: {card_label(v)}")
                for v in sorted(CARDS) if v != 1]
    if g["step"] == "chancellor_keep":
        return [_opt(f"keep_{i}", f"Keep {card_label(v)}")
                for i, v in enumerate(p["hand"])]
    if g["step"] == "chancellor_bottom":
        # hand[0] is the kept card; tap one of the other two to
        # put it at the very bottom of the deck.
        return [_opt(f"bottom_{i}",
                     f"Bottom first: {card_label(v)}")
                for i, v in enumerate(p["hand"]) if i > 0]
    return []


def _knock_out(g, idx, why):
    p = g["players"][idx]
    if not p["in_round"]:
        return
    p["in_round"] = False
    p["protected"] = False
    if p["hand"]:
        p["discard"].extend(p["hand"])
        p["hand"] = []
    _event(g, f"💔 {p['name']} is out of the round ({why}).")


def _end_turn(g, rng=None):
    """After a card fully resolves: round end or next player."""
    g["pending_card"] = None
    g["pending_target"] = None
    alive = _alive(g)
    if len(alive) <= 1 or not g["deck"]:
        _end_round(g, rng=rng)
        return
    nxt = g["current"]
    while True:
        nxt = (nxt + 1) % len(g["players"])
        if g["players"][nxt]["in_round"]:
            break
    _begin_turn(g, nxt)


def _end_round(g, rng=None):
    alive = _alive(g)
    g["last_reveal"] = [{"name": g["players"][i]["name"],
                         "card": g["players"][i]["hand"][0]
                         if g["players"][i]["hand"] else None}
                        for i in alive]
    if len(alive) == 1:
        winners = alive
        _event(g, f"💌 {g['players'][alive[0]]['name']} is the "
                  f"last suitor standing and wins round "
                  f"{g['round']}!")
    else:
        reveal = ", ".join(
            f"{r['name']}: {card_label(r['card'])}"
            for r in g["last_reveal"] if r["card"] is not None)
        _event(g, f"🌙 The deck is empty — hands revealed: "
                  f"{reveal}.")
        best = max(g["players"][i]["hand"][0] for i in alive)
        winners = [i for i in alive
                   if g["players"][i]["hand"][0] == best]
        if len(winners) > 1:
            sums = {i: sum(g["players"][i]["discard"])
                    for i in winners}
            top = max(sums.values())
            winners = [i for i in winners if sums[i] == top]
            _event(g, "🤝 Tied hands — discard totals decide: "
                      + ", ".join(f"{g['players'][i]['name']} "
                                  f"{sums[i]}" for i in sums)
                      + ".")
        _event(g, "💌 Round winner"
                  + ("s" if len(winners) > 1 else "") + ": "
                  + ", ".join(g["players"][i]["name"]
                              for i in winners) + ".")
    for i in winners:
        g["players"][i]["tokens"] += 1
    g["round_winners"] = [g["players"][i]["name"] for i in winners]
    # Spy: sole surviving player who played/discarded a Spy.
    spies = [i for i in alive if 0 in g["players"][i]["discard"]]
    if len(spies) == 1:
        g["players"][spies[0]]["tokens"] += 1
        _event(g, f"🕵️ {g['players'][spies[0]]['name']} was the "
                  f"only surviving Spy — +1 favour token!")
    target = TOKENS_TO_WIN[len(g["players"])]
    leaders = [i for i, p in enumerate(g["players"])
               if p["tokens"] >= target]
    if leaders:
        top = max(g["players"][i]["tokens"] for i in leaders)
        leaders = [i for i in leaders
                   if g["players"][i]["tokens"] == top]
    if len(leaders) == 1:
        g["phase"] = "game_end"
        g["step"] = None
        g["winners"] = [g["players"][leaders[0]]["name"]]
        g["winner"] = g["winners"][0]
        _event(g, f"🏆 {g['winner']} wins the Princess's heart "
                  f"with {g['players'][leaders[0]]['tokens']} "
                  f"favour tokens!")
        return
    if len(leaders) > 1:
        _event(g, "💞 Tied at the token target — another round "
                  "decides it!")
    _start_round(g, starter=winners[0], rng=rng)


def apply_action(g, actor_idx, choice, rng=None):
    """Apply one pending option; return an error string or None."""
    if g["phase"] != "play":
        return "game is not in play"
    if actor_idx != g["current"]:
        return "not your turn"
    valid = {o["id"] for o in pending_options(g) if o["enabled"]}
    if choice not in valid:
        return "that move is not available"
    p = g["players"][actor_idx]
    kind, _, arg = choice.partition("_")
    n = int(arg)
    if g["step"] == "play":
        return _play_card(g, actor_idx, n, rng=rng)
    if g["step"] == "target":
        card = g["pending_card"]
        if card == 1:
            g["pending_target"] = n
            g["step"] = "guard"
            return None
        _resolve_target(g, actor_idx, card, n, rng=rng)
        return None
    if g["step"] == "guard":
        target = g["pending_target"]
        tp = g["players"][target]
        _event(g, f"🛡️ {p['name']} guesses {tp['name']} holds "
                  f"the {card_label(n)}.")
        if tp["hand"] and tp["hand"][0] == n:
            _knock_out(g, target, "Guard guessed right")
        else:
            _event(g, f"🛡️ Wrong — {tp['name']} stays in.")
        _end_turn(g, rng=rng)
        return None
    if g["step"] == "chancellor_keep":
        keep = p["hand"].pop(n)
        rest = p["hand"]
        p["hand"] = [keep]
        if len(rest) <= 1:
            g["deck"] = rest + g["deck"]   # bottom of deck
            _event(g, f"📜 {p['name']} keeps one card, puts "
                      f"{len(rest)} on the bottom of the deck.")
            _end_turn(g, rng=rng)
        else:
            g["chancellor_bottom"] = rest
            p["hand"] = [keep] + rest
            g["step"] = "chancellor_bottom"
            _event(g, f"📜 {p['name']} keeps one card — now "
                      f"ordering the bottom of the deck.")
        return None
    if g["step"] == "chancellor_bottom":
        # Hand is [kept, a, b]; tapping a/b puts it bottom-most.
        chosen = p["hand"].pop(n)
        keep = p["hand"].pop(0)
        other = p["hand"].pop(0)
        g["deck"] = [chosen, other] + g["deck"]
        p["hand"] = [keep]
        g["chancellor_bottom"] = []
        _end_turn(g, rng=rng)
        return None
    return "unknown step"


def _play_card(g, actor_idx, hand_idx, rng=None):
    p = g["players"][actor_idx]
    card = p["hand"].pop(hand_idx)
    p["discard"].append(card)
    g["last_reveal"] = []
    _event(g, f"💌 {p['name']} plays {card_label(card)}.")
    if card == 9:
        _knock_out(g, actor_idx, "played the Princess")
        _end_turn(g, rng=rng)
        return None
    if card == 4:
        p["protected"] = True
        _event(g, f"🧹 {p['name']} is protected until their "
                  f"next turn.")
        _end_turn(g, rng=rng)
        return None
    if card in (0, 8):
        _end_turn(g, rng=rng)
        return None
    if card == 6:
        drawn = []
        while len(drawn) < 2 and g["deck"]:
            drawn.append(g["deck"].pop())
        p["hand"].extend(drawn)
        if not drawn:
            _event(g, f"📜 The deck is empty — {p['name']} "
                      f"keeps their hand.")
            _end_turn(g, rng=rng)
        else:
            g["step"] = "chancellor_keep"
            _event(g, f"📜 {p['name']} draws {len(drawn)} "
                      f"card(s) and chooses one to keep.")
        return None
    # Target cards.
    if not _targets(g, actor_idx, card):
        _event(g, f"🚫 No valid target — {card_name(card)} has "
                  f"no effect.")
        _end_turn(g, rng=rng)
        return None
    g["pending_card"] = card
    g["step"] = "target"
    return None


def _resolve_target(g, actor_idx, card, target, rng=None):
    p = g["players"][actor_idx]
    tp = g["players"][target]
    if card == 2:      # Priest
        if tp["hand"]:
            g["peeks"].append({"viewer": actor_idx,
                               "target": target,
                               "card": tp["hand"][0]})
        _event(g, f"🙏 {p['name']} looks at {tp['name']}'s hand.")
    elif card == 3:    # Baron
        mine = p["hand"][0] if p["hand"] else -1
        theirs = tp["hand"][0] if tp["hand"] else -1
        if tp["hand"]:
            g["peeks"].append({"viewer": actor_idx,
                               "target": target, "card": theirs})
        if p["hand"]:
            g["peeks"].append({"viewer": target,
                               "target": actor_idx, "card": mine})
        _event(g, f"🎩 {p['name']} and {tp['name']} secretly "
                  f"compare hands.")
        if mine < theirs:
            _knock_out(g, actor_idx, "lower hand vs Baron")
        elif theirs < mine:
            _knock_out(g, target, "lower hand vs Baron")
        else:
            _event(g, "🎩 Equal hands — nobody is out.")
    elif card == 5:    # Prince
        discarded = tp["hand"].pop() if tp["hand"] else None
        if discarded is not None:
            tp["discard"].append(discarded)
            _event(g, f"🤴 {tp['name']} discards "
                      f"{card_label(discarded)}.")
        if discarded == 9:
            _knock_out(g, target, "discarded the Princess")
        elif g["deck"]:
            tp["hand"].append(g["deck"].pop())
        elif g["burned"]:
            tp["hand"].append(g["burned"].pop())
            _event(g, f"🤴 The deck is empty — {tp['name']} "
                      f"draws the burned card.")
    elif card == 7:    # King
        p["hand"], tp["hand"] = tp["hand"], p["hand"]
        _event(g, f"👑 {p['name']} and {tp['name']} trade hands.")
    _end_turn(g, rng=rng)


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"💌 <b>Love Letter lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Love Letter, add NPCs if you like, "
                "then ▶️ Start game — or open the Mini App below.")
    lines = [f"💌 <b>Love Letter</b> — round {g['round']}, "
             f"🂠 {len(g['deck'])} in deck, first to "
             f"{TOKENS_TO_WIN[len(g['players'])]} ❤️"]
    if g["faceup_burn"]:
        lines.append("Face-up burned: " + ", ".join(
            card_label(v) for v in g["faceup_burn"]))
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        state = ("💔 out" if not p["in_round"]
                 else "🧹 protected" if p["protected"] else "in")
        disc = " ".join(str(v) for v in p["discard"]) or "—"
        lines.append(f"{turn}<b>{p['name']}</b> — "
                     f"❤️ {p['tokens']} · {state} · "
                     f"discards: {disc}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: only the viewer's hand and peeks are sent;
    other players show hand counts and public discards."""
    actor = actor_index(g)
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "tokens": p["tokens"],
            "in_round": p["in_round"], "protected": p["protected"],
            "hand": list(p["hand"]) if i == viewer_index else [],
            "hand_count": len(p["hand"]),
            "discard": list(p["discard"]),
        })
    peeks = [{"target": pk["target"], "card": pk["card"],
              "target_name": g["players"][pk["target"]]["name"]}
             for pk in g["peeks"] if pk["viewer"] == viewer_index]
    return {
        "chat_id": g["chat_id"], "phase": g["phase"],
        "step": g["step"], "current": g["current"],
        "actor": actor, "me": viewer_index,
        "max_players": MAX_PLAYERS, "round": g["round"],
        "deck_count": len(g["deck"]),
        "faceup_burn": list(g["faceup_burn"]),
        "tokens_to_win": TOKENS_TO_WIN.get(len(g["players"]), 4),
        "pending_card": g["pending_card"],
        "pending_target": g["pending_target"],
        "players": players, "peeks": peeks,
        "cards": {str(v): {"value": v, "name": CARDS[v][0],
                           "copies": CARDS[v][1],
                           "text": CARDS[v][2]}
                  for v in sorted(CARDS)},
        "pending_options": pending_options(g)
        if viewer_index == actor else [],
        "last_reveal": list(g["last_reveal"]),
        "round_winners": list(g["round_winners"]),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC
def _unseen_counts(g, idx):
    """Public-information card counts (own hand + discards +
    face-up burn known; deck/burned/other hands unknown)."""
    counts = {v: CARDS[v][1] for v in CARDS}
    for v in g["players"][idx]["hand"]:
        counts[v] -= 1
    for p in g["players"]:
        for v in p["discard"]:
            counts[v] -= 1
    for v in g["faceup_burn"]:
        counts[v] -= 1
    return {v: max(0, c) for v, c in counts.items()}


def _npc_choose(g, rng):
    idx = actor_index(g)
    opts = [o["id"] for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    p = g["players"][idx]
    step = g["step"]
    if step == "play":
        def score(oid):
            v = p["hand"][int(oid.split("_")[1])]
            other = [x for x in p["hand"] if x != v]
            keep = max(other) if other else 0
            s = keep * 2 - v + rng.random()
            if v == 9:
                s -= 100          # never play the Princess
            if v == 4:
                s += 3            # protection is nice
            if v == 6:
                s += 2            # Chancellor improves the hand
            if v == 7 and keep >= 6:
                s -= 4            # don't trade away a good card
            if v == 5 and keep <= 2:
                s += 3            # Prince yourself for a redraw
            return s
        return max(opts, key=score)
    if step == "target":
        card = g["pending_card"]
        targets = [int(o.split("_")[1]) for o in opts]
        if card == 5 and p["hand"] and p["hand"][0] <= 2 \
                and idx in targets:
            return f"target_{idx}"
        others = [t for t in targets if t != idx] or targets
        # Aim at the token leader (random tie-break).
        return "target_" + str(max(
            others, key=lambda t: (g["players"][t]["tokens"],
                                   rng.random())))
    if step == "guess" or step == "guard":
        counts = _unseen_counts(g, idx)
        return max(opts, key=lambda o: (
            counts.get(int(o.split("_")[1]), 0), rng.random()))
    if step == "chancellor_keep":
        return max(opts, key=lambda o: (
            p["hand"][int(o.split("_")[1])], rng.random()))
    if step == "chancellor_bottom":
        # Bottom the lower card first (drawn last of the two).
        cands = opts
        return min(cands, key=lambda o: (
            p["hand"][int(o.split("_")[1])], rng.random()))
    return opts[0]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must
    act or the game ends.  on_step (replay ticks) is called
    once before the first NPC decision, then after each."""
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
    "💌 <b>Love Letter</b> (2-6 players) — get your letter to "
    "the Princess: hold the card closest to her at round's end, "
    "or be the last suitor standing.\n"
    "• 21 cards: 🕵️ Spy 0 ×2, 🛡️ Guard 1 ×6, 🙏 Priest 2 ×2, "
    "🎩 Baron 3 ×2, 🧹 Handmaid 4 ×2, 🤴 Prince 5 ×2, "
    "📜 Chancellor 6 ×2, 👑 King 7, 🌹 Countess 8, "
    "👸 Princess 9. One card is burned (3 more face up with "
    "2 players); everyone holds 1 secret card.\n"
    "• Your turn: draw 1, play 1 and apply its effect — Guard "
    "guesses a hand, Priest peeks, Baron compares (lower is "
    "out), Handmaid protects you, Prince forces a discard + "
    "redraw, Chancellor draws 2 and keeps 1 of 3, King trades "
    "hands. Countess <b>must</b> be played with King/Prince; "
    "playing/discarding the Princess knocks you out.\n"
    "• Round ends when one suitor remains or the deck runs "
    "out (highest hand wins; discard total breaks ties). The "
    "only surviving Spy also gains a ❤️ favour token. First "
    "to <b>6/5/4/3/3</b> tokens (2/3/4/5/6 players) wins.\n"
    "Commands: /loveletter /loveletter_join "
    "/loveletter_join_npc /loveletter_start "
    "/loveletter_act &lt;action&gt; /loveletter_cancel "
    "/loveletter_rules /loveletter_rematch — or tap your card, "
    "then tap a player / card face in the Mini App."
)
