"""Flip 7 engine - pure logic, no Telegram, no I/O. Tested by test_game.py.

Classic rules (The Op / Asmodee, 2024):
Deck 94: numbers 0x1,1x1,2x2..12x12 (79); modifiers +2,+4,+6,+8,+10,x2 (6);
actions 3x(Freeze, Flip Three, Second Chance) (9).
Round: dealer deals 1 face-up to each (actions resolved as dealt), then
players in turn order Hit (take a card) or Stay (bank, out for round).
Duplicate number = bust (0 pts). 7 unique numbers = Flip 7: round ends
immediately, +15. Score: sum(numbers); x2 doubles numbers only; then add
+modifiers; then +15 if Flip 7. First to 200 (unique highest) wins; on a
tie at >=200 play continues. Round cards are set aside (not reshuffled
until deck runs out); dealer rotates left.
Action cards: chooser picks any ACTIVE (not stayed/busted/frozen) player.
 Freeze: target banks and leaves round. Flip Three: target takes next 3
 one at a time, stops on bust/Flip7; Second Chance kept/usable during it,
 Freeze/Flip Three deferred until after the 3 (if not busted).
 Second Chance: keep 1 max; on a later duplicate discard dup+SC, stay in.
Modifiers never bust, never count toward 7.

Revenge mode (FB-0303, "Flip 7: With a Vengeance", The Op 2026; BGA
flipsevenwithavengeance): deck 108 = numbers 1x1..13x13 with The Zero
(0), Unlucky 7 and Lucky 13 as Special Numbers replacing one copy each
(92); modifiers -2,-4,-6,-8,-10,÷2 (6); actions 2x(Just One More!,
Flip Four!, Steal, Swap, Discard) (10). Stayed players are still
targetable by actions/modifiers. The drawer assigns Just One More /
Flip Four / a modifier to any non-busted player (themselves
included), tapping their seat on the board. Steal/Swap/Discard go
straight into the action: the drawer taps the card on the board
(Albert, 2026-12-24: no "choose who to give it to" step for Steal). Swap/Steal can bust (both sides of a
Swap). The Zero scores 0 unless Flip 7 and forces its active holder to
Hit. Unlucky 7 discards all your other number/modifier cards when you
receive it (never busts you itself). Lucky 13 lets you hold a second
13 (both count toward Flip 7); a third busts. Flip Four defers
action/modifier cards until after the 4 (lost on bust/Flip 7).
Score: sum numbers, ÷2 halves (floor), subtract modifiers (floor 0),
+15 Flip 7. Brutal Mode is not implemented.
"""
import html
import random
from copy import deepcopy

WIN_SCORE = 200
FLIP7_BONUS = 15
DECK_SIZE = 94
REVENGE_DECK_SIZE = 108
REVENGE_ACTIONS = ("Just One More!", "Flip Four!", "Steal", "Swap", "Discard")
REVENGE_MODIFIERS = ("-2", "-4", "-6", "-8", "-10", "÷2")
SPECIAL_VALUES = {"zero": 0, "unlucky7": 7, "lucky13": 13}
SPECIAL_NAMES = {"zero": "The Zero", "unlucky7": "Unlucky 7",
                 "lucky13": "Lucky 13"}


def is_revenge(g):
    return isinstance(g, dict) and g.get("mode") == "revenge"


def build_deck(mode="classic"):
    if mode == "revenge":
        deck = [{"kind": "number", "value": 0, "special": "zero"}]
        for n in range(1, 14):
            copies = n - (1 if n in (7, 13) else 0)
            for _ in range(copies):
                deck.append({"kind": "number", "value": n})
        deck.append({"kind": "number", "value": 7, "special": "unlucky7"})
        deck.append({"kind": "number", "value": 13, "special": "lucky13"})
        for m in REVENGE_MODIFIERS:
            deck.append({"kind": "modifier", "value": m})
        for a in REVENGE_ACTIONS:
            for _ in range(2):
                deck.append({"kind": "action", "value": a})
        assert len(deck) == REVENGE_DECK_SIZE, len(deck)
        return deck
    deck = []
    deck.append({"kind": "number", "value": 0})
    for n in range(1, 13):
        for _ in range(n):
            deck.append({"kind": "number", "value": n})
    for m in ["+2", "+4", "+6", "+8", "+10", "x2"]:
        deck.append({"kind": "modifier", "value": m})
    for a in ["Freeze", "Flip Three", "Second Chance"]:
        for _ in range(3):
            deck.append({"kind": "action", "value": a})
    assert len(deck) == DECK_SIZE, len(deck)
    return deck


def new_deck(rng=None, mode="classic"):
    d = build_deck(mode)
    (rng or random).shuffle(d)
    return d


def card_str(c):
    if c["kind"] == "number":
        if c.get("special"):
            return SPECIAL_NAMES[c["special"]]
        return str(c["value"])
    return c["value"]


def _is_revenge_player(p):
    return bool(p.get("specials")) or any(
        m.startswith("-") or m == "÷2" for m in p.get("modifiers", []))


def score_player(p):
    """Round score for a non-busted player; 0 if busted."""
    if p["status"] == "busted":
        return 0
    total = sum(p["numbers"])
    mods = p["modifiers"]
    if _is_revenge_player(p) or any(m.startswith("-") for m in mods):
        if "zero" in p.get("specials", []) and len(p["numbers"]) != 7:
            return 0
        if "÷2" in mods:
            total //= 2
        total -= sum(-int(m) for m in mods if m.startswith("-"))
        total = max(0, total)
    else:
        if "x2" in mods:
            total *= 2
        total += sum(int(m[1:]) for m in mods if m.startswith("+"))
    if len(p["numbers"]) == 7:
        total += FLIP7_BONUS
    return total


def new_player(user_id, name):
    return {
        "user_id": int(user_id), "name": name, "total": 0,
        "numbers": [], "modifiers": [], "second_chance": False,
        "specials": [],  # revenge: subset of zero/unlucky7/lucky13 held
        "status": "active",  # active | stayed | busted | frozen
        "last_round": None,
        "flip3_cards": [],  # card keys flipped under Flip Three/Four (UI)
    }


def reset_round_player(p):
    p["numbers"] = []
    p["modifiers"] = []
    p["second_chance"] = False
    p["specials"] = []
    p["status"] = "active"
    p["flip3_cards"] = []
    p["bust_seq"] = 0
    # last_round kept from the round just scored (shown during next round)


def new_game(chat_id, creator_id, creator_name, deck=None, mode="classic"):
    return {
        "chat_id": int(chat_id), "created_by": int(creator_id),
        "mode": mode,
        "players": [new_player(creator_id, creator_name)],
        "dealer_index": 0, "round": 1,
        "deck": deck if deck is not None else new_deck(mode=mode),
        "aside": [],  # cards from finished rounds, reshuffled when deck empties
        "phase": "lobby",  # lobby|dealing|playing|action|round_end|game_end
        "current_index": 0, "deal_queue": [],
        "pending_action": None,  # {action, chooser_id, context, step, ...}
        "action_queue": [],  # deferred actions waiting for a chooser
        "flip3": None,  # {target_index, remaining, deferred:[...]}
        "board_message_id": None, "winner_id": None, "log": [],
        # TV bust moment (Albert, 2026-12-24): end_round auto-deals
        # the next round, so the bust that ended a round is gone
        # from the board before any screen sees it.  bust_seq counts
        # busts; round_end_snapshot keeps the final piles.
        "bust_seq": 0, "round_end_snapshot": None,
    }


def set_mode(g, mode):
    """Lobby-only mode switch: fresh deck for the chosen mode."""
    g["mode"] = mode
    g["deck"] = new_deck(mode=mode)
    g["aside"] = []
    for p in g["players"]:
        reset_round_player(p)
        p["total"] = 0
        p["last_round"] = None
    g["round"] = 1
    g["pending_action"] = None
    g["action_queue"] = []
    g["flip3"] = None


def active_indices(g):
    return [i for i, p in enumerate(g["players"]) if p["status"] == "active"]


def non_busted_indices(g):
    return [i for i, p in enumerate(g["players"]) if p["status"] != "busted"]


def draw(g):
    """Draw one card, reshuffling `aside` if deck is empty (mid-round rule:
    cards in front of players are left alone - they are not in `aside`)."""
    if not g["deck"]:
        if not g["aside"]:
            return None
        g["deck"] = g["aside"]
        g["aside"] = []
        random.shuffle(g["deck"])
        g["log"].append("🔀 Deck ran out - discard pile reshuffled.")
    return g["deck"].pop()


def has_duplicate(p, value):
    return value in p["numbers"]


def is_flip7(p):
    return len(p["numbers"]) == 7


# ---------- Revenge card tokens (face-up cards that can move) ----------
# Token codes are callback/API-safe: n12, zero, unlucky7, lucky13, m-4, mdiv2.
def card_token(card):
    if card["kind"] == "number":
        return card.get("special") or f"n{card['value']}"
    if card["kind"] == "modifier":
        return "mdiv2" if card["value"] == "÷2" else f"m{card['value']}"
    return card["value"]


def token_card(token):
    if token in SPECIAL_VALUES:
        return {"kind": "number", "value": SPECIAL_VALUES[token],
                "special": token}
    if token.startswith("n"):
        return {"kind": "number", "value": int(token[1:])}
    if token == "mdiv2":
        return {"kind": "modifier", "value": "÷2"}
    if token.startswith("m"):
        return {"kind": "modifier", "value": token[1:]}
    return {"kind": "action", "value": token}


def token_label(token):
    return card_str(token_card(token))


def player_cards(p):
    """Face-up card tokens in a player's line (numbers, specials, mods)."""
    specials = list(p.get("specials", []))
    tokens = []
    for v in p["numbers"]:
        sp = next((s for s in specials if SPECIAL_VALUES[s] == v), None)
        if sp:
            specials.remove(sp)
            tokens.append(sp)
        else:
            tokens.append(f"n{v}")
    for m in p["modifiers"]:
        tokens.append(card_token({"kind": "modifier", "value": m}))
    return tokens


def _remove_token(g, idx, token):
    p = g["players"][idx]
    card = token_card(token)
    if card["kind"] == "number":
        p["numbers"].remove(card["value"])
        if card.get("special") in p.get("specials", []):
            p["specials"].remove(card["special"])
    elif card["kind"] == "modifier":
        p["modifiers"].remove(card["value"])
    return card


def _discard_token(g, idx, token):
    card = _remove_token(g, idx, token)
    g["aside"].append(card)
    return card


def _mark_bust(g, p):
    p["status"] = "busted"
    g["bust_seq"] = g.get("bust_seq", 0) + 1
    p["bust_seq"] = g["bust_seq"]


def _bust(g, idx, value, events, why=""):
    p = g["players"][idx]
    _mark_bust(g, p)
    events.append(f"💥 {p['name']} BUSTED{why} on a second {value}! "
                  f"Scores 0 this round.")
    return "bust"


def _receive_number(g, idx, card, events, in_flip=False, verb="flips"):
    """Add a number card to a line, applying specials/bust/Flip 7.
    Returns 'ok'|'bust'|'flip7'."""
    p = g["players"][idx]
    v = card["value"]
    special = card.get("special")
    if special == "unlucky7":
        # Discard everything else first: never busts on receipt.
        for token in player_cards(p):
            _discard_token(g, idx, token)
        p["numbers"] = [7]
        p["specials"] = ["unlucky7"]
        if in_flip:
            p.setdefault("flip3_cards", []).append("unlucky7")
        events.append(f"🍀 {p['name']} {verb} Unlucky 7 - all their other "
                      f"cards are discarded!")
        return "ok"
    count = p["numbers"].count(v)
    lucky_ok = (v == 13 and count == 1
                and ("lucky13" in p.get("specials", [])
                     or special == "lucky13"))
    if count and not lucky_ok:
        p["numbers"].append(v)  # keep both copies visible
        if special:
            p.setdefault("specials", []).append(special)
        if in_flip:
            p.setdefault("flip3_cards", []).append(card_token(card))
        return _bust(g, idx, v, events)
    p["numbers"].append(v)
    if special:
        p.setdefault("specials", []).append(special)
    if in_flip:
        p.setdefault("flip3_cards", []).append(card_token(card))
    label = SPECIAL_NAMES[special] if special else str(v)
    events.append(f"🎴 {p['name']} {verb} {label}")
    if special == "zero":
        events.append(f"0️⃣ {p['name']} holds The Zero - scores 0 unless "
                      f"they Flip 7, and must keep hitting!")
    if is_flip7(p):
        events.append(f"🃏 FLIP 7! {p['name']} got 7 number cards "
                      f"(+{FLIP7_BONUS} bonus) - round ends now!")
        return "flip7"
    return "ok"


def _check_line_bust(g, idx, events):
    """After a Swap: bust if the line now holds an illegal duplicate."""
    p = g["players"][idx]
    if p["status"] == "busted":
        return None
    for v in set(p["numbers"]):
        count = p["numbers"].count(v)
        if count > 1 and not (v == 13 and count == 2
                              and "lucky13" in p.get("specials", [])):
            return _bust(g, idx, v, events, why=" by the Swap")
    return None


def _pending(g, action, chooser_idx, step="target", **extra):
    pa = {"action": action,
          "chooser_id": g["players"][chooser_idx]["user_id"],
          "context": "normal", "step": step}
    pa.update(extra)
    g["last_chooser_id"] = pa["chooser_id"]
    g["pending_action"] = pa
    return pa


def apply_card(g, idx, card, events, in_flip3=False):
    """Apply a drawn card to player idx. Returns outcome string.
    Outcomes: 'ok','bust','flip7','action','saved' (Second Chance save).
    For 'action', g['pending_action'] or (in_flip3) g['flip3']['deferred']
    is set and caller must pause for the chooser."""
    p = g["players"][idx]
    if is_revenge(g):
        return _apply_card_revenge(g, idx, card, events, in_flip3)
    if card["kind"] == "number":
        v = card["value"]
        if has_duplicate(p, v):
            if p["second_chance"]:
                p["second_chance"] = False
                g["aside"].append(card)  # dup discarded
                events.append(f"💛 {p['name']}'s Second Chance saved them from a duplicate {v}!")
                return "saved"
            _mark_bust(g, p)
            p["numbers"].append(v)  # keep both copies visible in the pile
            if in_flip3:
                p.setdefault("flip3_cards", []).append(str(v))
            events.append(f"💥 {p['name']} BUSTED on a second {v}! Scores 0 this round.")
            return "bust"
        p["numbers"].append(v)
        if in_flip3:
            p.setdefault("flip3_cards", []).append(str(v))
        events.append(f"🎴 {p['name']} flips {v}")
        if is_flip7(p):
            events.append(f"🃏 FLIP 7! {p['name']} got 7 unique numbers (+{FLIP7_BONUS} bonus) - round ends now!")
            return "flip7"
        return "ok"
    if card["kind"] == "modifier":
        p["modifiers"].append(card["value"])
        if in_flip3:
            p.setdefault("flip3_cards", []).append(str(card["value"]))
        events.append(f"🎴 {p['name']} flips modifier {card['value']}")
        return "ok"
    # action card
    action = card["value"]
    if in_flip3:
        if action == "Second Chance":
            if not p["second_chance"]:
                p["second_chance"] = True
                p.setdefault("flip3_cards", []).append("Second Chance")
                events.append(f"🎴 {p['name']} flips Second Chance (kept)")
            else:
                events.append(f"🎴 Second Chance flipped for {p['name']} but they already have one - discarded")
            return "ok"
        g["flip3"]["deferred"].append(action)
        events.append(f"🎴 {p['name']} flips {action} - deferred until Flip Three finishes")
        return "ok"
    # normal: chooser (the player who drew it) picks an active target
    events.append(f"🎴 {p['name']} flips {action} - {p['name']}, choose who gets it:")
    g["last_chooser_id"] = p["user_id"]
    g["pending_action"] = {"action": action, "chooser_id": p["user_id"],
                           "context": "normal"}
    return "action"


def _apply_card_revenge(g, idx, card, events, in_flip=False):
    p = g["players"][idx]
    if card["kind"] == "number":
        return _receive_number(g, idx, card, events, in_flip=in_flip)
    # Modifier / action: deferred inside Flip Four, else chooser decides.
    label = card["value"]
    if in_flip:
        g["flip3"]["deferred"].append(
            {"action": label, "chooser_id": p["user_id"],
             "kind": card["kind"]})
        events.append(f"🎴 {p['name']} flips {label} - deferred until "
                      f"Flip Four finishes")
        return "ok"
    events.append(f"🎴 {p['name']} flips {label}")
    _start_pending(g, label, card["kind"], idx, events)
    return "action" if g["pending_action"] else "ok"


def _start_pending(g, action, kind, chooser_idx, events):
    """Open the choice for a revenge action/modifier, or discard it if
    it has no legal use (Swap/Steal/Discard with nothing to target)."""
    chooser = g["players"][chooser_idx]
    if action in ("Swap", "Discard", "Steal"):
        # Straight into the action: tap the card on the board.  No
        # "choose who to give it to" step (Albert, 2026-12-24) --
        # the drawer is the thief for Steal.
        options = card_options(g, action)
        if not options:
            events.append(f"🗑 {action} discarded - no card to target.")
            g["pending_action"] = None
            return None
        verb = {"Swap": "swap", "Discard": "discard",
                "Steal": "steal"}[action]
        events.append(f"❓ {chooser['name']}, tap a card to {verb}:")
        extra = {"assignee_index": chooser_idx} if action == "Steal" else {}
        return _pending(g, action, chooser_idx, step="card", kind=kind,
                        **extra)
    # Just One More / Flip Four / modifier: assign to a player by
    # tapping their seat on the board.
    what = {"Just One More!": "who must flip one more",
            "Flip Four!": "who must Flip Four"}.get(
                action, f"who gets the {action} modifier")
    events.append(f"❓ {chooser['name']}, choose {what} "
                  f"(tap a player on the board):")
    return _pending(g, action, chooser_idx, step="target", kind=kind)


def card_options(g, action, first=None):
    """Legal (player_index, token) face-up cards for Steal/Swap/Discard.
    Only non-busted players' cards; Swap's second card must belong to a
    different player than the first."""
    options = []
    for i in non_busted_indices(g):
        if first is not None and i == first[0]:
            continue
        for token in player_cards(g["players"][i]):
            if first is not None and (i, token) == tuple(first):
                continue
            options.append((i, token))
    return options


def eligible_targets(g, action):
    """Indices the chooser may pick. Classic Second Chance: active
    players without one. Revenge: any non-busted player."""
    if is_revenge(g):
        return non_busted_indices(g)
    return [i for i in active_indices(g)
            if not (action == "Second Chance" and g["players"][i]["second_chance"])]


def resolve_action(g, target_idx, events):
    """Resolve g['pending_action'] on target. May start Flip Three or set a
    follow-up pending_action (deferred chain). Returns 'ok'|'flip3'."""
    pa = g["pending_action"]
    action, g["pending_action"] = pa["action"], None
    p = g["players"][target_idx]
    if action == "Freeze":
        p["status"] = "frozen"
        events.append(f"❄️ {p['name']} is FROZEN - banks their cards and leaves the round.")
        return "ok"
    if action == "Second Chance":
        p["second_chance"] = True
        events.append(f"💛 {p['name']} keeps a Second Chance.")
        return "ok"
    if action == "Flip Three":
        if p["status"] != "active":
            events.append(f"🎲 Flip Three fizzles - {p['name']} is no longer active.")
            return "ok"
        events.append(f"🎲 {p['name']} must Flip Three!")
        g["flip3"] = {"target_index": target_idx, "remaining": 3, "deferred": []}
        return "flip3"
    return "ok"


def resolve_pending(g, choice, events):
    """Revenge: resolve one pending choice. `choice` is a player index
    (target step) or 'player:token' (card step). Returns one of
    'ok' (chain finished), 'pending' (another choice opened),
    'flip3' (Flip Four started), 'flip7' (round must end)."""
    pa = g["pending_action"]
    action = pa["action"]
    chooser_idx = next(i for i, p in enumerate(g["players"])
                       if p["user_id"] == pa["chooser_id"])
    if pa.get("step") == "target":
        target_idx = int(choice)
        target = g["players"][target_idx]
        g["pending_action"] = None
        if pa.get("kind") == "modifier" or action in REVENGE_MODIFIERS:
            target["modifiers"].append(action)
            events.append(f"➖ {action} modifier goes to {target['name']}.")
            return "ok"
        if action == "Steal":
            # Legacy saved games only: new Steals open at the card
            # step directly (drawer steals, no assignee choice).
            if not card_options(g, action):
                events.append("🗑 Steal discarded - no card to steal.")
                return "ok"
            events.append(f"🥷 {target['name']} steals - tap a card to take:")
            _pending(g, action, target_idx, step="card", kind="action",
                     assignee_index=target_idx)
            return "pending"
        if action == "Flip Four!":
            events.append(f"🎲 {target['name']} must Flip Four!")
            g["flip3"] = {"target_index": target_idx, "remaining": 4,
                          "deferred": [], "count": 4}
            return "flip3"
        if action == "Just One More!":
            return _just_one_more(g, target_idx, events)
        return "ok"
    # Card step.
    owner_idx, token = int(str(choice).split(":", 1)[0]), \
        str(choice).split(":", 1)[1]
    if action == "Discard":
        g["pending_action"] = None
        _discard_token(g, owner_idx, token)
        events.append(f"🗑 {g['players'][owner_idx]['name']}'s "
                      f"{token_label(token)} is discarded.")
        return "ok"
    if action == "Steal":
        g["pending_action"] = None
        thief_idx = pa.get("assignee_index", chooser_idx)
        card = _remove_token(g, owner_idx, token)
        events.append(f"🥷 {g['players'][thief_idx]['name']} steals "
                      f"{token_label(token)} from "
                      f"{g['players'][owner_idx]['name']}.")
        if card["kind"] == "modifier":
            g["players"][thief_idx]["modifiers"].append(card["value"])
            return "ok"
        outcome = _receive_number(g, thief_idx, card, events,
                                  verb="takes")
        return "flip7" if outcome == "flip7" else "ok"
    if action == "Swap":
        first = pa.get("first")
        if not first:
            pa["first"] = [owner_idx, token]
            events.append(f"🔀 {token_label(token)} "
                          f"({g['players'][owner_idx]['name']}) selected - "
                          f"tap a card from another player to swap with:")
            return "pending"
        g["pending_action"] = None
        first_idx, first_token = first
        card_a = _remove_token(g, first_idx, first_token)
        card_b = _remove_token(g, owner_idx, token)
        events.append(f"🔀 Swap: {g['players'][first_idx]['name']}'s "
                      f"{token_label(first_token)} ↔ "
                      f"{g['players'][owner_idx]['name']}'s "
                      f"{token_label(token)}.")
        outcomes = []
        for idx, card in ((first_idx, card_b), (owner_idx, card_a)):
            if card["kind"] == "modifier":
                g["players"][idx]["modifiers"].append(card["value"])
            elif card.get("special") == "unlucky7":
                outcomes.append(_receive_number(g, idx, card, events,
                                                verb="takes"))
            else:
                # Place without the draw-time bust check so both sides
                # land first, then check both lines (double bust).
                p = g["players"][idx]
                p["numbers"].append(card["value"])
                if card.get("special"):
                    p.setdefault("specials", []).append(card["special"])
                events.append(f"🎴 {p['name']} takes {card_str(card)}")
        for idx in (first_idx, owner_idx):
            _check_line_bust(g, idx, events)
        if "flip7" in outcomes or any(
                is_flip7(g["players"][i]) and
                g["players"][i]["status"] != "busted"
                for i in (first_idx, owner_idx)):
            for i in (first_idx, owner_idx):
                if is_flip7(g["players"][i]) and \
                        g["players"][i]["status"] != "busted":
                    events.append(f"🃏 FLIP 7! {g['players'][i]['name']} "
                                  f"has 7 number cards (+{FLIP7_BONUS}) - "
                                  f"round ends now!")
            return "flip7"
        return "ok"
    g["pending_action"] = None
    return "ok"


def _just_one_more(g, target_idx, events):
    """Target flips one card (resolving it), then must stay."""
    target = g["players"][target_idx]
    events.append(f"☝️ {target['name']} must flip Just One More, then stay!")
    card = draw(g)
    if card is None:
        if target["status"] == "active":
            target["status"] = "stayed"
        return "ok"
    outcome = _apply_card_revenge(g, target_idx, card, events)
    if target["status"] == "active":
        # Marked stayed now; a pending choice from the flipped card
        # still resolves (stayed players stay targetable in Revenge).
        target["status"] = "stayed"
        events.append(f"🔒 {target['name']} is frozen/stayed for the round.")
    if outcome == "flip7":
        return "flip7"
    return "pending" if g["pending_action"] else "ok"


def run_flip3_step(g, events):
    """Deal one Flip-Three/Four card. Returns
    'continue'|'done'|'bust'|'flip7'."""
    f = g["flip3"]
    idx = f["target_index"]
    card = draw(g)
    if card is None:
        f["remaining"] = 0
        return "done"
    outcome = apply_card(g, idx, card, events, in_flip3=True)
    if outcome in ("bust", "flip7"):
        f["remaining"] = 0
        return outcome
    f["remaining"] -= 1
    return "continue" if f["remaining"] > 0 else "done"


def pop_next_action(g, events):
    """Pop next deferred action into pending_action. Returns 'action'|'ok'."""
    if not g.get("action_queue"):
        return "ok"
    entry = g["action_queue"].pop(0)
    if isinstance(entry, dict):  # revenge deferred action/modifier
        chooser_idx = next(
            (i for i, p in enumerate(g["players"])
             if p["user_id"] == entry["chooser_id"]), None)
        if chooser_idx is None or \
                g["players"][chooser_idx]["status"] == "busted":
            events.append(f"🗑 Deferred {entry['action']} discarded.")
            return pop_next_action(g, events)
        events.append(f"⏳ Deferred {entry['action']} - "
                      f"{g['players'][chooser_idx]['name']} resolves it:")
        _start_pending(g, entry["action"], entry.get("kind", "action"),
                       chooser_idx, events)
        return "action" if g["pending_action"] else pop_next_action(g, events)
    action = entry
    chooser_id = g.get("last_chooser_id")
    events.append(f"⏳ Deferred {action} - {name_of(g, chooser_id)}, choose who gets it:")
    g["pending_action"] = {"action": action, "chooser_id": chooser_id,
                           "context": "deferred"}
    return "action"


def name_of(g, user_id):
    for p in g["players"]:
        if p["user_id"] == user_id:
            return p["name"]
    return "?"


def finish_flip3(g, events):
    """After the forced flips (no bust/flip7): queue deferred actions.
    Returns 'action' if a deferred action now needs a choice, else 'ok'."""
    f = g["flip3"]
    g["last_chooser_id"] = g["players"][f["target_index"]]["user_id"]
    g["action_queue"].extend(f["deferred"])
    g["flip3"] = None
    return pop_next_action(g, events)


def next_active(g, start):
    n = len(g["players"])
    for k in range(n):
        i = (start + k) % n
        if g["players"][i]["status"] == "active":
            return i
    return None


def round_over(g):
    return not active_indices(g)


def end_round(g, events):
    """Score everyone. No winner -> auto-start next round (phase 'dealing';
    caller/bot then deals via advance()). Winner -> phase 'game_end'.
    Score breakdown is in `events` so auto-advance loses no information."""
    # Final piles before scoring/reset, for the TV bust hold.
    g["round_end_snapshot"] = {
        "seq": g.get("bust_seq", 0), "round": g["round"],
        "dealer": g["players"][g["dealer_index"]]["name"],
        "dealer_index": g["dealer_index"],
        "deck_count": len(g["deck"]),
        "all_busted": bool(g["players"]) and all(
            p["status"] == "busted" for p in g["players"]),
        "players": [{
            "name": p["name"], "status": p["status"],
            "numbers": list(p["numbers"]),
            "modifiers": list(p["modifiers"]),
            "specials": list(p.get("specials", [])),
            "second_chance": p["second_chance"],
            "total_before": p["total"],
            "bust_seq": p.get("bust_seq", 0),
        } for p in g["players"]],
    }
    for p in g["players"]:
        s = score_player(p)
        p["last_round"] = s
        p["total"] += s
        cards = ", ".join(map(str, p["numbers"])) or "-"
        mods = ", ".join(p["modifiers"]) or "-"
        events.append(f"• {p['name']}: numbers [{cards}] mods [{mods}] → +{s} (total {p['total']})")
    g["phase"] = "round_end"
    g["flip3"] = None
    g["pending_action"] = None
    g["action_queue"] = []
    top = max(p["total"] for p in g["players"])
    if top >= WIN_SCORE:
        leaders = [p for p in g["players"] if p["total"] == top]
        if len(leaders) == 1:
            g["phase"] = "game_end"
            g["winner_id"] = leaders[0]["user_id"]
            events.append(f"🏆 {leaders[0]['name']} wins with {top} points!")
            return leaders[0]
        events.append("🤝 Tie at 200+ - keep playing until there's a unique winner!")
    else:
        events.append(f"Round {g['round']} over. First to {WIN_SCORE} wins.")
    start_next_round(g, events)  # auto-go-next: deal the following round now
    return None


def start_next_round(g, events):
    for p in g["players"]:
        # collect in-front cards into aside (not reshuffled until deck empties)
        for token in player_cards(p):
            g["aside"].append(token_card(token))
        if p["second_chance"]:
            g["aside"].append({"kind": "action", "value": "Second Chance"})
        reset_round_player(p)
    g["round"] += 1
    g["dealer_index"] = (g["dealer_index"] + 1) % len(g["players"])
    order = [(g["dealer_index"] + k) % len(g["players"]) for k in range(len(g["players"]))]
    g["deal_queue"] = list(order)
    g["phase"] = "dealing"
    events.append(f"Dealer rotates to {g['players'][g['dealer_index']]['name']}. Round {g['round']} - dealing 1 card each…")


def board_lines(g):
    title = "😈 <b>Flip 7 Revenge</b>" if is_revenge(g) else "🎴 <b>Flip 7</b>"
    lines = [f"{title} - Round {g['round']} | Dealer: {html.escape(g['players'][g['dealer_index']]['name'])} | Deck: {len(g['deck'])} | First to {WIN_SCORE}"]
    for i, p in enumerate(g["players"]):
        st = {"active": "▶️", "stayed": "✅ stayed", "busted": "💥 bust", "frozen": "❄️ frozen"}[p["status"]]
        if is_revenge(g):
            labels = [token_label(t) for t in player_cards(p)
                      if not t.startswith("m")]
            nums = " ".join(labels) or "—"
            mods = " ".join(p["modifiers"])
        else:
            nums = " ".join(map(str, sorted(p["numbers"]))) or "—"
            mods = " ".join(sorted(p["modifiers"], key=lambda m: 999 if m == "x2" else int(m[1:]))) or ""
        sc = " 💛SC" if p["second_chance"] else ""
        turn = " 👈" if g["phase"] in ("playing",) and i == g["current_index"] else ""
        f3 = f" 🎲 Flip {'Four' if is_revenge(g) else 'Three'} ×{len(p['flip3_cards'])}" if p.get("flip3_cards") else ""
        lines.append(f"{st} <b>{html.escape(p['name'])}</b>{f3} [{nums}]{(' (' + mods + ')') if mods else ''}{sc} = <b>{p['total']}</b> pts{turn}")
    return "\n".join(lines)
