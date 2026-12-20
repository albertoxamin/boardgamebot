"""Agent Avenue engine (FB-0279).

Pure, serialisable-dict engine for the 2-player spy duel by Christian
& Laura Kudahl (Nerdlab, 2024), following the rulebook Annalisa
attached (assets/agentavenue/rulebook.pdf) and the BGA implementation
(table 963570248; art in sources/agentavenue/bga/).

Simple mode: each turn the active player plays 2 agent cards from hand
(1 face up, 1 face down, different names), draws back up to 4, then
the opponent recruits 1 of the 2 and the active player recruits the
other.  Each recruited agent moves its owner's meeple clockwise
(forward) or counter-clockwise (backward) around the 14-space street
by the icon matching how many agents of that name they now have in
play (1st / 2nd / 3rd+).  Catch the opponent's meeple (reach or pass
it), collect 3 Codebreakers to win, or 3 Daredevils to lose.  Before
playing, a player may discard-and-redraw up to 4 times per game.

Card icons read off the BGA agents sheet (rows of
assets/agentavenue/images/agentavenue-agents.webp):
  Codebreaker  0 / 0 / win      Daredevil    2 / 3 / lose
  Double Agent -1 / 6 / -1      Enforcer     1 / 2 / 3
  Saboteur     -1 / -1 / -2     Sentinel     0 / 2 / 6
  Mole         -3 (only copy)   Sidekick     4 (only copy)

Not implemented yet (noted in README): the advanced mode (black
market cards / corner spaces — art extracted to
agentavenue-blackmarket.webp + agentavenue-board-advanced.webp) and
the 3-4 player team variant.

Positions are unwrapped integers (player 0 starts on the green home,
space 0; player 1 on the blue home, space 7 of 14) so catching is a
plain comparison: player 0 catches when pos0 >= pos1, player 1
catches when pos1 >= pos0 + 14.  Display space is pos % 14.
"""
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 2
TRACK = 14
HAND_SIZE = 4
MAX_DISCARDS = 4

# type -> (display name, copies, move icons for 1st/2nd/3rd+ copy,
#          row in the BGA agents sheet)
AGENTS = {
    "codebreaker": ("Codebreaker", 6, (0, 0, 0), 0),
    "daredevil": ("Daredevil", 6, (2, 3, 0), 1),
    "double": ("Double Agent", 6, (-1, 6, -1), 2),
    "enforcer": ("Enforcer", 6, (1, 2, 3), 3),
    "saboteur": ("Saboteur", 6, (-1, -1, -2), 4),
    "sentinel": ("Sentinel", 6, (0, 2, 6), 5),
    "mole": ("Mole", 1, (-3, -3, -3), 6),
    "sidekick": ("Sidekick", 1, (4, 4, 4), 7),
}
COLORS = ("green", "blue")
HOME = (0, 7)


def agent_name(type_):
    return AGENTS[type_][0]


def move_for(type_, count):
    """Spaces moved when recruiting the count-th agent of this name."""
    return AGENTS[type_][2][min(max(count, 1), 3) - 1]


def build_deck(rng=None):
    deck = []
    for type_, (_, copies, _, _) in AGENTS.items():
        for art in range(copies):
            deck.append({"type": type_, "art": art})
    (rng or random).shuffle(deck)
    return deck


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [], "in_play": [],
            "pos": 0, "discards_used": 0}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "play",
            "players": [new_player(creator_id, creator_name)],
            "deck": [], "discard": [], "offered": None,
            "current": 0, "first_player": 0,
            "winners": [], "winner": None, "events": []}


def start_game(g, rng=None):
    if len(g["players"]) != 2:
        return "Agent Avenue needs exactly 2 players."
    rng = rng or random
    g["deck"] = build_deck(rng)
    g["discard"] = []
    g["offered"] = None
    for i, p in enumerate(g["players"]):
        p["hand"] = [g["deck"].pop() for _ in range(HAND_SIZE)]
        p["in_play"] = []
        p["pos"] = HOME[i]
        p["discards_used"] = 0
    g["first_player"] = rng.randrange(2)
    g["current"] = g["first_player"]
    g["step"] = "play"
    g["phase"] = "play"
    g["winners"] = []
    g["winner"] = None
    g["events"] = ["🕵️ Agent Avenue started — "
                   f"{g['players'][g['current']]['name']} plays first."]
    return None


def actor_index(g):
    """Whose decision is pending: the active player plays, then the
    opponent chooses which offered card to recruit."""
    if g["phase"] != "play":
        return None
    return g["current"] if g["step"] == "play" else 1 - g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def _count(p, type_):
    return sum(1 for c in p["in_play"] if c["type"] == type_)


def _draw_up(g, p):
    while len(p["hand"]) < HAND_SIZE and g["deck"]:
        p["hand"].append(g["deck"].pop())


def _legal_pair(hand, up, down):
    if up == down or not (0 <= up < len(hand)) or not (0 <= down < len(hand)):
        return False
    if hand[up]["type"] != hand[down]["type"]:
        return True
    # Rare case: every card in hand has the same name.
    return len({c["type"] for c in hand}) == 1


def pending_options(g):
    """Actions for the pending actor.  Play/discard labels use hand
    indices only — never card names — because the Telegram keyboard
    and board JSON are visible to the opponent."""
    opts = []
    idx = actor_index(g)
    if idx is None:
        return opts
    p = g["players"][idx]
    if g["step"] == "choose":
        up = g["offered"]["up"]
        opts.append({"id": "choose_up", "enabled": True,
                     "label": f"🕵️ Recruit the face-up {agent_name(up['type'])}"})
        opts.append({"id": "choose_down", "enabled": True,
                     "label": "🂠 Recruit the face-down card"})
        return opts
    if p["discards_used"] < MAX_DISCARDS and g["deck"]:
        for i in range(len(p["hand"])):
            opts.append({"id": f"discard{i}", "enabled": True,
                         "label": f"🗑 Discard hand card #{i + 1} & redraw "
                                  f"({MAX_DISCARDS - p['discards_used']} left)"})
    for up in range(len(p["hand"])):
        for down in range(len(p["hand"])):
            if _legal_pair(p["hand"], up, down):
                opts.append({"id": f"play{up}_{down}", "enabled": True,
                             "label": f"▶️ Play #{up + 1} face up + "
                                      f"#{down + 1} face down"})
    return opts


def _end_check(g, events):
    """End step: catch / 3 Codebreakers / 3 Daredevils, with the
    rulebook tie-breaks (any tie of conditions -> active player
    wins), then the running-out-of-cards check."""
    pos = [p["pos"] for p in g["players"]]
    win = [False, False]
    lose = [False, False]
    reasons = ["", ""]
    if pos[0] >= pos[1]:
        win[0] = True
        reasons[0] = "caught the opponent's meeple"
    if pos[1] >= pos[0] + TRACK:
        win[1] = True
        reasons[1] = "caught the opponent's meeple"
    for i, p in enumerate(g["players"]):
        if _count(p, "codebreaker") >= 3:
            win[i] = True
            reasons[i] = reasons[i] or "recruited 3 Codebreakers"
        if _count(p, "daredevil") >= 3:
            lose[i] = True
    winner = None
    reason = ""
    if (all(win) or all(lose)
            or (any(win) and any(lose))):
        winner = g["current"]
        reason = "both sides triggered an end condition — the active " \
                 "player wins the tie"
    elif any(win):
        winner = win.index(True)
        reason = reasons[winner]
    elif any(lose):
        loser = lose.index(True)
        winner = 1 - loser
        reason = f"{g['players'][loser]['name']} recruited 3 Daredevils"
    elif not g["deck"] and len(g["players"][1 - g["current"]]["hand"]) < 2:
        # Running out of cards: whoever is closer to catching wins;
        # equal distance -> active player.
        gap0 = pos[1] - pos[0]            # player 0 chasing player 1
        gap1 = TRACK - gap0               # player 1 chasing player 0
        if gap0 < gap1:
            winner = 0
        elif gap1 < gap0:
            winner = 1
        else:
            winner = g["current"]
        reason = "the agent deck ran out — closest to catching wins"
    if winner is None:
        return False
    g["phase"] = "game_end"
    g["winner"] = winner
    g["winners"] = [g["players"][winner]["name"]]
    events.append(f"🏆 {g['players'][winner]['name']} wins — {reason}!")
    return True


def _recruit(g, idx, card, events):
    p = g["players"][idx]
    p["in_play"].append(card)
    count = _count(p, card["type"])
    move = move_for(card["type"], count)
    p["pos"] += move
    name = agent_name(card["type"])
    if card["type"] == "codebreaker" and count >= 3:
        detail = "3rd Codebreaker!"
    elif card["type"] == "daredevil" and count >= 3:
        detail = "3rd Daredevil!"
    elif move > 0:
        detail = f"moves {move} forward"
    elif move < 0:
        detail = f"moves {-move} backward"
    else:
        detail = "stays put"
    events.append(f"🕵️ {p['name']} recruits {name} "
                  f"(#{count} in play) — {detail}.")


def apply_action(g, player_index, action_id, rng=None):
    """Returns an error string, or None on success.  Events are
    appended to g['events']."""
    if g["phase"] != "play":
        return "Game is not in play."
    if player_index != actor_index(g):
        return "Not your decision."
    p = g["players"][player_index]
    events = []

    if action_id.startswith("discard") and g["step"] == "play":
        try:
            i = int(action_id[len("discard"):])
        except ValueError:
            return "Unknown action."
        if not (0 <= i < len(p["hand"])):
            return "No such hand card."
        if p["discards_used"] >= MAX_DISCARDS:
            return "No discards left (4 per game)."
        if not g["deck"]:
            return "The agent deck is empty."
        g["discard"].append(p["hand"].pop(i))
        p["discards_used"] += 1
        p["hand"].append(g["deck"].pop())
        events.append(f"🗑 {p['name']} discards a card and redraws "
                      f"({MAX_DISCARDS - p['discards_used']} discards left).")

    elif action_id.startswith("play") and g["step"] == "play":
        try:
            up_s, down_s = action_id[len("play"):].split("_")
            up, down = int(up_s), int(down_s)
        except ValueError:
            return "Unknown action."
        if not _legal_pair(p["hand"], up, down):
            return ("Play 2 cards with different names "
                    "(1 face up, 1 face down).")
        up_card = p["hand"][up]
        down_card = p["hand"][down]
        for i in sorted((up, down), reverse=True):
            p["hand"].pop(i)
        g["offered"] = {"up": up_card, "down": down_card}
        _draw_up(g, p)
        g["step"] = "choose"
        opp = g["players"][1 - player_index]
        events.append(
            f"▶️ {p['name']} plays {agent_name(up_card['type'])} face up "
            f"+ 1 card face down. {opp['name']} chooses which to recruit.")

    elif action_id in ("choose_up", "choose_down") and g["step"] == "choose":
        opp_idx = 1 - g["current"]
        if action_id == "choose_up":
            mine, theirs = g["offered"]["up"], g["offered"]["down"]
        else:
            mine, theirs = g["offered"]["down"], g["offered"]["up"]
        g["offered"] = None
        # Opponent recruits first, then the active player; both move,
        # then the End step checks every condition at once.
        _recruit(g, opp_idx, mine, events)
        _recruit(g, g["current"], theirs, events)
        if not _end_check(g, events):
            g["current"] = opp_idx
            g["step"] = "play"
            events.append(f"▶️ {g['players'][g['current']]['name']}'s turn "
                          "to play 2 cards.")
    else:
        return "Unknown action."

    g["events"].extend(events)
    g["events"] = g["events"][-40:]
    return None


def gap_to_catch(g, idx):
    """Spaces player idx still has to close to catch the opponent."""
    pos = [p["pos"] for p in g["players"]]
    return (pos[1] - pos[0]) if idx == 0 else TRACK - (pos[1] - pos[0])


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🕵️ <b>Agent Avenue lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Agent Avenue, add an NPC if you like, then "
                "▶️ Start game — or open the Mini App below.")
    lines = [f"🕵️ <b>Agent Avenue</b> — deck {len(g['deck'])}"]
    if g.get("offered"):
        up = g["offered"]["up"]
        lines.append(f"Offered: {agent_name(up['type'])} face up + "
                     "1 card face down")
    actor = actor_index(g)
    for i, p in enumerate(g["players"]):
        agents = ", ".join(
            f"{agent_name(t)}×{_count(p, t)}"
            for t in AGENTS if _count(p, t)) or "—"
        turn = "▶️ " if actor == i else ""
        lines.append(
            f"{turn}<b>{p['name']}</b> ({COLORS[i]}): space "
            f"{p['pos'] % TRACK}, {gap_to_catch(g, i)} to catch, "
            f"hand {len(p['hand'])}, discards left "
            f"{MAX_DISCARDS - p['discards_used']}\n   agents: {agents}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: viewer's hand only; the face-down offered card is
    shown only to the player who played it."""
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "color": COLORS[i],
            "pos": p["pos"], "space": p["pos"] % TRACK,
            "gap": gap_to_catch(g, i) if len(g["players"]) == 2 else None,
            "in_play": p["in_play"],
            "discards_left": MAX_DISCARDS - p["discards_used"],
            "hand": p["hand"] if i == viewer_index else [],
            "hand_count": len(p["hand"]),
        })
    offered = None
    if g.get("offered"):
        offered = {"up": g["offered"]["up"],
                   "down": g["offered"]["down"]
                   if viewer_index == g["current"] else None}
    return {
        "phase": g["phase"], "step": g["step"],
        "current": g["current"], "actor": actor_index(g),
        "first_player": g["first_player"], "players": players,
        "deck_count": len(g["deck"]), "discard_count": len(g["discard"]),
        "offered": offered,
        "pending_options": pending_options(g),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _recruit_value(g, idx, type_):
    """Rough value to player idx of recruiting one more `type_`."""
    p = g["players"][idx]
    count = _count(p, type_) + 1
    value = move_for(type_, count) * 1.0
    if type_ == "codebreaker":
        value += 100 if count >= 3 else (3.0 if count == 2 else 1.0)
    elif type_ == "daredevil":
        value += -100 if count >= 3 else (-2.5 if count == 2 else 0.0)
    elif type_ in ("double", "sentinel") and count == 1:
        value += 1.2          # sets up the big 2nd-copy jump
    elif type_ == "sidekick":
        value += 0.5
    # Closing the last spaces (or being about to be caught) dominates.
    gap = gap_to_catch(g, idx)
    if move_for(type_, count) >= gap:
        value += 50
    return value


# Expected value of an unknown face-down card to whoever recruits it.
_UNKNOWN_VALUE = 0.4


def _npc_choose(g, rng):
    idx = actor_index(g)
    p = g["players"][idx]
    opts = [o["id"] for o in pending_options(g) if o["enabled"]]
    if not opts:
        return None
    if g["step"] == "choose":
        up = g["offered"]["up"]["type"]
        # Take face-up: I get the known card, opponent the unknown.
        take_up = (_recruit_value(g, idx, up) - _UNKNOWN_VALUE
                   + rng.uniform(0, 0.3))
        # Take face-down: I gamble, opponent gets the known card.
        take_down = (_UNKNOWN_VALUE
                     - _recruit_value(g, 1 - idx, up)
                     + rng.uniform(0, 0.3))
        return "choose_up" if take_up >= take_down else "choose_down"
    # Play step: discard a Daredevil that would be lethal / a second
    # one when a redraw is available, then pick the offered pair
    # whose likely outcome (opponent chooses, judging the face-down
    # card at its expected value) is best for me.
    if p["discards_used"] < MAX_DISCARDS and g["deck"]:
        for i, c in enumerate(p["hand"]):
            if c["type"] == "daredevil" and _count(p, "daredevil") >= 2:
                return f"discard{i}"
    best, best_value = None, None
    for up in range(len(p["hand"])):
        for down in range(len(p["hand"])):
            if not _legal_pair(p["hand"], up, down):
                continue
            up_t = p["hand"][up]["type"]
            down_t = p["hand"][down]["type"]
            opp = 1 - idx
            # Opponent compares taking the known card (I get the
            # unknown, at expected value) vs gambling (I get known).
            opp_takes_up = (
                _recruit_value(g, opp, up_t) - _UNKNOWN_VALUE
                >= _UNKNOWN_VALUE - _recruit_value(g, idx, up_t))
            if opp_takes_up:
                value = (_recruit_value(g, idx, down_t)
                         - _recruit_value(g, opp, up_t))
            else:
                value = (_recruit_value(g, idx, up_t)
                         - _recruit_value(g, opp, down_t))
            value += rng.uniform(0, 0.3)
            if best_value is None or value > best_value:
                best, best_value = f"play{up}_{down}", value
    return best or opts[0]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act or
    the game ends.  The actor alternates (active player plays a pair,
    opponent recruits one), so one call can cover the NPC recruiting
    the human's offer and then playing its own pair, stopping when
    the human must recruit.

    Replay ticks (as Spots): when on_step is given it is called with
    the game once before the first NPC decision (the NPC-to-move
    frame), then after each distinct decision - a discard/redraw, a
    pair played face up/down, a recruit choice (both recruits and
    meeple moves land with it) - so the caller can snapshot the
    board and the Mini App can tick through the turn instead of
    seeing it land instantly.  The last call sees the final state.
    on_step must not mutate the game."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 500:
            break
        action = _npc_choose(g, rng)
        if action is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        if apply_action(g, idx, action, rng=rng):
            break
        if on_step is not None:
            on_step(g)
    if events is not None:
        events.extend(g["events"][-6:])
    return g


RULES = (
    "🕵️ <b>Agent Avenue</b> (2 players) — two spies chase each other "
    "around the street; catch your opponent's meeple to unmask them.\n"
    "• Setup: meeples on their home spaces (opposite sides of the "
    "14-space street), 4 agent cards in hand each, 38-card agent deck.\n"
    "• Your turn — 1) Play: play 2 cards from hand, 1 face up and 1 "
    "face down, with different names; then draw back up to 4. Before "
    "playing you may discard a hand card face down to redraw, at most "
    "4 times in the whole game.\n"
    "• 2) Recruit: your opponent recruits 1 of the 2 cards, you "
    "recruit the other. Both move your meeple by the icon matching "
    "how many agents of that name you now have in play (1st top / "
    "2nd middle / 3rd+ bottom; negative = backward).\n"
    "• Agents: Enforcer 1/2/3, Daredevil 2/3/✕, Double Agent "
    "-1/6/-1, Sentinel 0/2/6, Saboteur -1/-1/-2, Codebreaker "
    "0/0/✓, Mole -3, Sidekick 4.\n"
    "• 3) End: catch the opponent's meeple (reach or pass it), or "
    "have 3 Codebreakers, to win; 3 Daredevils loses. Ties of end "
    "conditions go to the active player. If the deck runs out and "
    "the next player has fewer than 2 cards, whoever is closer to "
    "catching wins.\n"
    "• Simple mode (advanced black-market mode and the team variant "
    "are not implemented yet).\n"
    "Commands: /agentavenue /agentavenue_join /agentavenue_join_npc "
    "/agentavenue_start /agentavenue_act &lt;action&gt; "
    "/agentavenue_cancel /agentavenue_rules /agentavenue_rematch — "
    "or tap the board in the Mini App."
)
