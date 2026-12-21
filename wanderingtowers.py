"""Wandering Towers engine (FB-0312 + FB-0321).

Pure, serialisable-dict engine for Wandering Towers (Wolfgang
Kramer & Michael Kiesling, Abacusspiele / Capstone, 2022),
following the Capstone rulebook (assets/wanderingtowers/
rulebook.pdf) and the Board Game Arena implementation Annalisa
linked (table 965755357; art in sources/wanderingtowers/bga/,
release 260130-2046).

16 spaces in a ring.  Space 0 is Ravenskeep's starting (raven)
space; raven spaces are 0/4/8/12 (one per landscape tile).  The
9 towers start on spaces 1-9, raven/normal alternating from a
raven tower, with 3/3/3/2/2/2/1/1/1 ghost lights = starting
wizards atop them, placed in turn order tower by tower.
Wizards/potions by player count: 2p 5/6, 3-4p 4/5, 5-6p 3/4.

On your turn play 2 movement cards one at a time (move one of
your visible wizards, any tower with everything stacked atop
it, or either, exactly the card value / die roll clockwise;
die cards with 2 dice allow one reroll), or forgo both to
discard your hand and push any tower 1 space.  Once per turn
you may also cast one of the face-up spells by spending full
potion bottles (spent bottles leave the game).  A tower landing
on visible wizards imprisons them underneath and fills one of
your empty bottles.  A wizard ending exactly on Ravenskeep's
space enters it, Ravenskeep advances clockwise to the next
raven space/tower top with no wizards on it, and your turn ends
at once.  Fill every bottle (no empty ones left) AND get every
wizard into Ravenskeep to trigger the end; finish the round so
turns are equal, most full bottles left breaks ties between
players who achieved both, then shared victory.

Hidden information: wizards covered by towers (or Ravenskeep)
are a memory element -- no peeking.  state_for_player therefore
sends only *visible* wizards (top of a stack, not under
Ravenskeep), plus a per-space hidden *count* (publicly trackable
from imprison/uncover events, identities are not) and each
player's in-Ravenskeep count (the rulebook allows peeking into
Ravenskeep).  Other players' hands are counts only, deck order
is never sent, and pending_options (which name the actor's hand
cards by index) are only sent to the actor.  Events never name
a covered wizard's owner.  The Free-a-Wizard spell offers every
tower as a target, not just the right one, so the option list
cannot leak where your wizard is hidden; picking wrong wastes
the spell, as in the rulebook.

Simplifications (noted for Albert): Piggyback (a reaction spell,
also absent on BGA) is omitted, leaving the other 7 spells;
3 spells are drawn at random per game (rulebook: first game
Advance a Wizard + Advance a Tower, otherwise a chosen number;
BGA spell selection also picks 3).  The exact 90-card deck
composition is not published in the rulebook or the BGA client,
so DECK_COUNTS is a balanced approximation over the 23 card
faces BGA shows (see below).  Solo/co-op/team/nasty variants are
not implemented.  Cancelling a card/spell selection before the
move is executed is allowed (BGA client states allow it too),
except after a die roll.  Swap-a-Tower cannot target a stack
topped by Ravenskeep and fills no bottle (the wizards under the
swapped towers were already covered).  NPCs remember their own
hidden wizards perfectly.
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 6
SPACES = 16
RAVEN_SPACES = (0, 4, 8, 12)
GHOST_LIGHTS = (0, 3, 3, 3, 2, 2, 2, 1, 1, 1, 0, 0, 0, 0, 0, 0)
WIZARDS_BY_COUNT = {2: 5, 3: 4, 4: 4, 5: 3, 6: 3}
POTIONS_BY_COUNT = {2: 6, 3: 5, 4: 5, 5: 4, 6: 4}
# BGA art order wizard_0..5 / potion_0..5.
COLOURS = ("green", "orange", "purple", "red", "blue", "yellow")
COLOUR_EMOJI = ("🟢", "🟠", "🟣", "🔴", "🔵", "🟡")
MAX_WIZARDS_ON_TOP = 6

# Movement card faces, BGA type_arg 1-23 (moves_1.png cells 1-10,
# moves_2.png cells 11-23): (tower value, wizard value); a value
# is an int, "die" (roll) or "die2" (roll, may reroll once).
CARDS = {}
for _v in range(1, 6):
    CARDS[_v] = (None, _v)          # wizard only
    CARDS[5 + _v] = (_v, None)      # tower only
for _i, _pair in enumerate([(1, 1), (2, 2), (3, 3), (4, 4),
                            (5, 1), (4, 2), (2, 4), (1, 5)]):
    CARDS[11 + _i] = _pair          # either
CARDS[19] = ("die", "die")
CARDS[20] = ("die", None)
CARDS[21] = (None, "die")
CARDS[22] = ("die2", None)
CARDS[23] = (None, "die2")
# Approximation (see module docstring): 90 cards total.
DECK_COUNTS = {}
for _cid in range(1, 19):
    DECK_COUNTS[_cid] = 4
DECK_COUNTS.update({19: 6, 20: 4, 21: 4, 22: 2, 23: 2})

# Spells, BGA spell_1..7 (spell_0 is the back).  Costs are the
# bottle icons on the BGA art / rulebook p.8.
SPELLS = {
    1: {"name": "Advance a Wizard", "cost": 2, "target": "wizard",
        "text": "Move any 1 visible wizard 1 space clockwise."},
    2: {"name": "Headwind for a Wizard", "cost": 2,
        "target": "wizard",
        "text": "Move any 1 visible wizard 1 space "
                "counterclockwise."},
    3: {"name": "Advance a Tower", "cost": 1, "target": "tower",
        "text": "Move any 1 tower (and everything atop it) "
                "2 spaces clockwise."},
    4: {"name": "Headwind for a Tower", "cost": 1,
        "target": "tower",
        "text": "Move any 1 tower (and everything atop it) "
                "2 spaces counterclockwise."},
    5: {"name": "Nudge Ravenskeep", "cost": 2, "target": "direction",
        "text": "Move Ravenskeep clockwise or counterclockwise "
                "to the next empty space or empty tower top."},
    6: {"name": "Swap a Tower", "cost": 2, "target": "swap",
        "text": "Swap the topmost tower (and wizards atop it) "
                "in 2 spaces."},
    7: {"name": "Free a Wizard", "cost": 2, "target": "free",
        "text": "Lift any 1 tower to free 1 of your wizards from "
                "beneath it, placing it on top of the stack. "
                "If none of yours was under it, the spell is "
                "wasted."},
}


def card_label(card_id):
    tower, wizard = CARDS[card_id]
    def fmt(value):
        return "🎲" if value == "die" else \
            "🎲🎲" if value == "die2" else str(value)
    if tower is not None and wizard is not None:
        return f"🏰{fmt(tower)}/🧙{fmt(wizard)}"
    if tower is not None:
        return f"🏰{fmt(tower)}"
    return f"🧙{fmt(wizard)}"


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "colour": 0, "flasks_empty": 0, "flasks_full": 0}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "play",
            "players": [new_player(creator_id, creator_name)],
            "starter": 0, "current": 0, "cards_played": 0,
            "spell_cast": False, "ctx": None,
            "towers": [], "ravenskeep": {"space": 0},
            "wizards": [], "spells": [], "deck": [],
            "discard": [], "die": None, "turns_taken": [],
            "final_round": False, "winners": [], "winner": None,
            "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Wandering Towers needs 2-6 players."
    rng = rng or random
    g["starter"] = rng.randrange(n)
    g["current"] = g["starter"]
    # Towers on spaces 1-9: raven, normal, raven, ... raven.
    g["towers"] = [{"id": i, "raven": i % 2 == 0,
                    "space": i + 1, "tier": 0} for i in range(9)]
    g["ravenskeep"] = {"space": 0}
    # Wizards: fill tower spaces 1-9 in turn order (from the
    # starter), each to its ghost-light count, until all placed.
    per = WIZARDS_BY_COUNT[n]
    wizards = []
    wid = 0
    remaining = [per] * n
    order = [(g["starter"] + k) % n for k in range(n)]
    turn = 0
    for space in range(1, 10):
        for _ in range(GHOST_LIGHTS[space]):
            if not any(remaining):
                break
            while remaining[order[turn % n]] == 0:
                turn += 1
            owner = order[turn % n]
            turn += 1
            remaining[owner] -= 1
            wizards.append({"id": wid, "player": owner,
                            "space": space, "level": 1})
            wid += 1
    g["wizards"] = wizards
    deck = []
    for cid, count in DECK_COUNTS.items():
        deck.extend([cid] * count)
    rng.shuffle(deck)
    for i, p in enumerate(g["players"]):
        p["colour"] = i
        p["hand"] = [deck.pop() for _ in range(3)]
        p["flasks_empty"] = POTIONS_BY_COUNT[n]
        p["flasks_full"] = 0
    g["deck"] = deck
    g["discard"] = []
    g["spells"] = sorted(rng.sample(sorted(SPELLS), 3))
    g["cards_played"] = 0
    g["spell_cast"] = False
    g["ctx"] = None
    g["step"] = "play"
    g["die"] = None
    g["turns_taken"] = [0] * n
    g["final_round"] = False
    g["winners"] = []
    g["winner"] = None
    g["phase"] = "play"
    g["events"] = ["🏰 Wandering Towers started — "
                   f"{g['players'][g['starter']]['name']} begins. "
                   "Spells: " + ", ".join(
                       SPELLS[s]["name"] for s in g["spells"]) + "."]
    return None


def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ------------------------------------------------------------ board

def towers_at(g, space):
    """Towers in a space, bottom tier first."""
    return sorted((t for t in g["towers"] if t["space"] == space),
                  key=lambda t: t["tier"])


def tower_count(g, space):
    return sum(1 for t in g["towers"] if t["space"] == space)


def wizards_at(g, space, level=None):
    return [w for w in g["wizards"] if w["space"] == space
            and (level is None or w["level"] == level)]


def top_wizards(g, space):
    """Visible wizards: atop the stack and not under Ravenskeep."""
    if g["ravenskeep"]["space"] == space:
        return []
    return wizards_at(g, space, tower_count(g, space))


def hidden_wizards(g, space):
    top = {w["id"] for w in top_wizards(g, space)}
    return [w for w in wizards_at(g, space) if w["id"] not in top]


def in_keep(g, player_index):
    return sum(1 for w in g["wizards"]
               if w["player"] == player_index and w["space"] == -1)


def wizard_total(g, player_index):
    return sum(1 for w in g["wizards"]
               if w["player"] == player_index)


def achieved(g, player_index):
    p = g["players"][player_index]
    return (p["flasks_empty"] == 0
            and in_keep(g, player_index)
            == wizard_total(g, player_index) > 0)


def _fill_flask(g, player_index):
    p = g["players"][player_index]
    if p["flasks_empty"] > 0:
        p["flasks_empty"] -= 1
        p["flasks_full"] += 1
        return True
    return False


def _check_final(g):
    if not g["final_round"] and any(
            achieved(g, i) for i in range(len(g["players"]))):
        g["final_round"] = True
        _event(g, "🏁 Someone has all wizards in Ravenskeep and "
                  "no empty bottles — finish the round!")


# --------------------------------------------------------- legality

def legal_wizard_moves(g, player_index, dist, any_wizard=False):
    """Wizard ids that may move dist spaces (signed)."""
    out = []
    for w in g["wizards"]:
        if w["space"] < 0:
            continue
        if not any_wizard and w["player"] != player_index:
            continue
        if w["id"] not in {x["id"]
                           for x in top_wizards(g, w["space"])}:
            continue
        dest = (w["space"] + dist) % SPACES
        if dest == g["ravenskeep"]["space"]:
            out.append(w["id"])  # enters Ravenskeep
        elif len(top_wizards(g, dest)) < MAX_WIZARDS_ON_TOP \
                and not (g["ravenskeep"]["space"] == dest):
            # Top of dest must have room; wizards under
            # Ravenskeep there would be entering, handled above.
            if len(wizards_at(g, dest, tower_count(g, dest))) \
                    < MAX_WIZARDS_ON_TOP:
                out.append(w["id"])
    return out


def legal_tower_moves(g, dist):
    """(space, tier) stacks that may move dist spaces (signed).

    A tower may not land atop Ravenskeep; moving a tower out of
    Ravenskeep's own space carries Ravenskeep along, so that is
    always allowed destination-wise."""
    out = []
    keep = g["ravenskeep"]["space"]
    for t in g["towers"]:
        dest = (t["space"] + dist) % SPACES
        if dest == keep and t["space"] != keep:
            continue
        out.append((t["space"], t["tier"]))
    return sorted(set(out))


def _nudge_dest(g, direction):
    keep = g["ravenskeep"]["space"]
    for step in range(1, SPACES + 1):
        space = (keep + direction * step) % SPACES
        if space == keep:
            return None
        if not wizards_at(g, space, tower_count(g, space)):
            return space
    return None


def _spell_targets(g, player_index, spell_id):
    """Action ids for a spell's target step (empty = uncastable
    right now, except Free a Wizard which may always be wasted)."""
    if spell_id == 1:
        return [f"wiz{w}" for w in
                legal_wizard_moves(g, player_index, 1, True)]
    if spell_id == 2:
        return [f"wiz{w}" for w in
                legal_wizard_moves(g, player_index, -1, True)]
    if spell_id == 3:
        return [f"tower{s}_{t}" for s, t in legal_tower_moves(g, 2)]
    if spell_id == 4:
        return [f"tower{s}_{t}" for s, t in legal_tower_moves(g, -2)]
    if spell_id == 5:
        return [d for d, direction in (("dir_cw", 1), ("dir_ccw", -1))
                if _nudge_dest(g, direction) is not None]
    if spell_id == 6:
        keep = g["ravenskeep"]["space"]
        return [f"tower{s}_{tower_count(g, s) - 1}"
                for s in range(SPACES)
                if tower_count(g, s) and s != keep]
    if spell_id == 7:
        # Every tower: listing only the right one would leak
        # where the caster's hidden wizard is.
        return [f"tower{t['space']}_{t['tier']}" for t in g["towers"]]
    return []


def _castable_spells(g, player_index):
    if g["spell_cast"]:
        return []
    p = g["players"][player_index]
    return [s for s in g["spells"]
            if p["flasks_full"] >= SPELLS[s]["cost"]
            and len(_spell_targets(g, player_index, s))
            >= (2 if s == 6 else 1)]


def _card_targets(g, player_index, side, value):
    if side == "wizard":
        return [f"wiz{w}" for w in
                legal_wizard_moves(g, player_index, value)]
    return [f"tower{s}_{t}" for s, t in legal_tower_moves(g, value)]


def pending_options(g):
    opts = []
    idx = actor_index(g)
    if idx is None:
        return opts
    p = g["players"][idx]
    step = g["step"]
    ctx = g["ctx"] or {}

    def add(oid, label):
        opts.append({"id": oid, "enabled": True, "label": label})

    if step == "play":
        for i in range(len(p["hand"])):
            add(f"play{i}", f"🃏 Play card {i + 1}")
        if g["cards_played"] == 0 and legal_tower_moves(g, 1):
            add("push", "🗑️ Discard hand, push a tower 1")
        for s in _castable_spells(g, idx):
            add(f"spell{s}", f"✨ {SPELLS[s]['name']} "
                             f"({SPELLS[s]['cost']}🧪)")
    elif step == "side":
        tower, wizard = CARDS[ctx["card"]]
        for side, value in (("wizard", wizard), ("tower", tower)):
            if value is not None:
                add(f"side_{side}",
                    "🧙 Move a wizard" if side == "wizard"
                    else "🏰 Move a tower")
        if not ctx.get("rolled"):
            add("cancel", "↩️ Cancel")
    elif step in ("target", "push_target", "spell_target",
                  "spell_swap2"):
        if step == "target":
            targets = _card_targets(g, idx, ctx["side"],
                                    ctx["value"])
            if ctx.get("rerolls"):
                add("reroll", f"🎲 Reroll (rolled {ctx['value']})")
            if not targets:
                add("skip", "⏭️ No legal move — discard the card")
            if not ctx.get("rolled"):
                add("cancel", "↩️ Cancel")
        elif step == "push_target":
            targets = [f"tower{s}_{t}"
                       for s, t in legal_tower_moves(g, 1)]
            add("cancel", "↩️ Cancel")
        elif step == "spell_swap2":
            first = ctx["swap_first"][0]
            targets = [t for t in _spell_targets(g, idx, 6)
                       if int(t[5:].split("_")[0]) != first]
            add("cancel", "↩️ Cancel")
        else:
            targets = _spell_targets(g, idx, ctx["spell"])
            add("cancel", "↩️ Cancel")
        for target in targets:
            if target.startswith("wiz"):
                w = next(w for w in g["wizards"]
                         if w["id"] == int(target[3:]))
                owner = g["players"][w["player"]]
                add(target, f"🧙 {COLOUR_EMOJI[owner['colour']]} "
                            f"{owner['name']}'s wizard "
                            f"(space {w['space'] + 1})")
            elif target.startswith("tower"):
                space, tier = (int(x) for x in
                               target[5:].split("_"))
                add(target, f"🏰 Tower at space {space + 1}"
                            + (f" (tier {tier + 1})" if tier else ""))
            elif target == "dir_cw":
                add(target, "↻ Nudge clockwise")
            elif target == "dir_ccw":
                add(target, "↺ Nudge counterclockwise")
    elif step == "spell_or_end":
        for s in _castable_spells(g, idx):
            add(f"spell{s}", f"✨ {SPELLS[s]['name']} "
                             f"({SPELLS[s]['cost']}🧪)")
        add("endturn", "✅ End turn")
    return opts


# ------------------------------------------------------------ moves

def _advance_ravenskeep(g):
    """After a wizard enters: move to the next raven space or
    raven tower top with no wizards on it, if any."""
    keep = g["ravenskeep"]["space"]
    for step in range(1, SPACES + 1):
        space = (keep + step) % SPACES
        top = towers_at(g, space)
        raven = space in RAVEN_SPACES or (top and top[-1]["raven"])
        if raven and not wizards_at(g, space,
                                     tower_count(g, space)):
            if space != keep:
                g["ravenskeep"]["space"] = space
                _event(g, f"🐦‍⬛ Ravenskeep advances to space "
                          f"{space + 1}.")
            return


def _wizard_enters_keep(g, wizard):
    wizard["space"] = -1
    wizard["level"] = 0
    owner = g["players"][wizard["player"]]
    _event(g, f"🧙 {COLOUR_EMOJI[owner['colour']]} {owner['name']}'s "
              f"wizard enters Ravenskeep "
              f"({in_keep(g, wizard['player'])}/"
              f"{wizard_total(g, wizard['player'])})!")
    _advance_ravenskeep(g)


def _move_wizard(g, wizard_id, dist):
    """Returns True if the wizard entered Ravenskeep."""
    w = next(w for w in g["wizards"] if w["id"] == wizard_id)
    dest = (w["space"] + dist) % SPACES
    owner = g["players"][w["player"]]
    if dest == g["ravenskeep"]["space"]:
        _wizard_enters_keep(g, w)
        return True
    w["space"] = dest
    w["level"] = tower_count(g, dest)
    _event(g, f"🧙 {COLOUR_EMOJI[owner['colour']]} {owner['name']}'s "
              f"wizard moves to space {dest + 1}.")
    return False


def _move_tower(g, player_index, space, tier, dist):
    """Move the tower at (space, tier) and everything above it.
    Fills a bottle for the mover if wizards are newly covered."""
    dest = (space + dist) % SPACES
    moving = [t for t in towers_at(g, space) if t["tier"] >= tier]
    carried = [w for w in wizards_at(g, space) if w["level"] > tier]
    uncovered = wizards_at(g, space, tier)
    # Wizards visible at the destination before the stack lands.
    newly = list(wizards_at(g, dest, tower_count(g, dest))) \
        if dest != space else []
    if g["ravenskeep"]["space"] == dest and dest != space:
        newly = []  # illegal moves are filtered before this
    base = tower_count(g, dest)
    for t in moving:
        t["tier"] = base + (t["tier"] - tier)
        t["space"] = dest
    for w in carried:
        w["level"] = base + (w["level"] - tier)
        w["space"] = dest
    if g["ravenskeep"]["space"] == space:
        g["ravenskeep"]["space"] = dest
        _event(g, "🐦‍⬛ Ravenskeep rides along atop the tower!")
    mover = g["players"][player_index]
    _event(g, f"🏰 {mover['name']} moves a tower from space "
              f"{space + 1} to space {dest + 1}.")
    if uncovered:
        _event(g, f"👀 {len(uncovered)} wizard(s) uncovered at "
                  f"space {space + 1}.")
    if newly:
        filled = _fill_flask(g, player_index)
        _event(g, f"🔒 {len(newly)} wizard(s) imprisoned at space "
                  f"{dest + 1}!"
                  + (f" {mover['name']} fills a potion bottle 🧪."
                     if filled else ""))
    _check_final(g)


def _draw(g, player, rng):
    while len(player["hand"]) < 3:
        if not g["deck"]:
            if not g["discard"]:
                return
            g["deck"] = g["discard"]
            g["discard"] = []
            rng.shuffle(g["deck"])
            _event(g, "🔀 Deck reshuffled from the discard pile.")
        player["hand"].append(g["deck"].pop())


def _end_turn(g, rng):
    idx = g["current"]
    _draw(g, g["players"][idx], rng)
    g["turns_taken"][idx] += 1
    g["ctx"] = None
    _check_final(g)
    if g["final_round"] and len(set(g["turns_taken"])) == 1:
        g["phase"] = "game_end"
        g["step"] = "play"
        done = [i for i in range(len(g["players"]))
                if achieved(g, i)]
        best = max(g["players"][i]["flasks_full"] for i in done)
        winners = [i for i in done
                   if g["players"][i]["flasks_full"] == best]
        g["winners"] = [g["players"][i]["name"] for i in winners]
        g["winner"] = winners[0] if len(winners) == 1 else None
        _event(g, "🏆 Game end — " + ", ".join(g["winners"])
               + " win(s)!")
        return
    g["current"] = (idx + 1) % len(g["players"])
    g["cards_played"] = 0
    g["spell_cast"] = False
    g["step"] = "play"


def _after_card(g, rng, entered_keep=False):
    g["cards_played"] += 1
    g["ctx"] = None
    _check_final(g)
    if entered_keep:
        _event(g, "⏭️ Turn ends immediately.")
        _end_turn(g, rng)
    elif g["cards_played"] >= 2:
        g["step"] = "spell_or_end"
    else:
        g["step"] = "play"


def _cast_spell(g, player_index, spell_id, target, rng,
                target2=None):
    """Resolve a spell; returns True if a wizard entered
    Ravenskeep (turn then ends at once)."""
    p = g["players"][player_index]
    p["flasks_full"] -= SPELLS[spell_id]["cost"]
    g["spell_cast"] = True
    _event(g, f"✨ {p['name']} casts {SPELLS[spell_id]['name']} "
              f"({SPELLS[spell_id]['cost']}🧪).")
    entered = False
    if spell_id in (1, 2):
        entered = _move_wizard(g, int(target[3:]),
                               1 if spell_id == 1 else -1)
    elif spell_id in (3, 4):
        space, tier = (int(x) for x in target[5:].split("_"))
        _move_tower(g, player_index, space, tier,
                    2 if spell_id == 3 else -2)
    elif spell_id == 5:
        dest = _nudge_dest(g, 1 if target == "dir_cw" else -1)
        old = g["ravenskeep"]["space"]
        g["ravenskeep"]["space"] = dest
        _event(g, f"🐦‍⬛ Ravenskeep nudged from space {old + 1} "
                  f"to space {dest + 1}.")
        uncovered = wizards_at(g, old, tower_count(g, old))
        if uncovered:
            _event(g, f"👀 {len(uncovered)} wizard(s) uncovered "
                      f"at space {old + 1}.")
    elif spell_id == 6:
        spaces = [int(t[5:].split("_")[0])
                  for t in (target, target2)]
        tops = [towers_at(g, s)[-1] for s in spaces]
        riders = [wizards_at(g, s, tower_count(g, s))
                  for s in spaces]
        for tower, space in zip(tops, reversed(spaces)):
            tower["space"] = space
            tower["tier"] = tower_count(g, space) - 1
        for group, space in zip(riders, reversed(spaces)):
            for w in group:
                w["space"] = space
                w["level"] = tower_count(g, space)
        _event(g, f"🔀 Top towers of spaces {spaces[0] + 1} and "
                  f"{spaces[1] + 1} swap.")
    elif spell_id == 7:
        space, tier = (int(x) for x in target[5:].split("_"))
        mine = [w for w in wizards_at(g, space, tier)
                if w["player"] == player_index]
        if not mine:
            _event(g, "💨 No wizard of theirs under that tower — "
                      "the spell is wasted.")
        elif g["ravenskeep"]["space"] == space:
            _wizard_enters_keep(g, mine[0])
            entered = True
        elif len(top_wizards(g, space)) >= MAX_WIZARDS_ON_TOP:
            _event(g, "💨 The top of the stack is full — the "
                      "spell is wasted.")
        else:
            mine[0]["level"] = tower_count(g, space)
            _event(g, f"🗝️ {p['name']} frees a wizard at space "
                      f"{space + 1}!")
    _check_final(g)
    return entered


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    if g["phase"] != "play":
        return "game is not in play"
    if player_index != g["current"]:
        return "not your turn"
    p = g["players"][player_index]
    action_id = str(action_id)
    legal = {o["id"] for o in pending_options(g)}
    if action_id not in legal:
        return "that move is not available"
    step = g["step"]
    ctx = g["ctx"] or {}

    if action_id == "cancel":
        g["ctx"] = None
        g["step"] = "spell_or_end" if g["cards_played"] >= 2 \
            and ctx.get("spell") else "play"
        if g["cards_played"] >= 2:
            g["step"] = "spell_or_end"
        return None

    if step == "play" and action_id.startswith("play"):
        hand_idx = int(action_id[4:])
        card = p["hand"][hand_idx]
        tower, wizard = CARDS[card]
        if tower is not None and wizard is not None \
                and tower not in ("die", "die2"):
            g["ctx"] = {"card": card, "hand_idx": hand_idx}
            g["step"] = "side"
            return None
        side = "tower" if wizard is None else "wizard"
        value = tower if side == "tower" else wizard
        if tower == "die" and wizard == "die":
            side = None  # choose after the roll
        if value in ("die", "die2") or side is None:
            roll = rng.randint(1, 6)
            g["die"] = roll
            del p["hand"][hand_idx]
            g["discard"].append(card)
            _event(g, f"🃏 {p['name']} plays {card_label(card)} "
                      f"and rolls 🎲{roll}.")
            g["ctx"] = {"card": card, "side": side, "value": roll,
                        "rolled": True,
                        "rerolls": 1 if value == "die2" else 0}
            g["step"] = "side" if side is None else "target"
            return None
        g["ctx"] = {"card": card, "hand_idx": hand_idx,
                    "side": side, "value": value}
        g["step"] = "target"
        return None

    if step == "side" and action_id.startswith("side_"):
        side = action_id[5:]
        ctx["side"] = side
        if "value" not in ctx:
            ctx["value"] = CARDS[ctx["card"]][
                0 if side == "tower" else 1]
        g["ctx"] = ctx
        g["step"] = "target"
        return None

    if step == "target":
        if action_id == "reroll":
            ctx["value"] = rng.randint(1, 6)
            ctx["rerolls"] -= 1
            g["die"] = ctx["value"]
            _event(g, f"🎲 {p['name']} rerolls: {ctx['value']}.")
            g["ctx"] = ctx
            return None
        if not ctx.get("rolled"):
            del p["hand"][ctx["hand_idx"]]
            g["discard"].append(ctx["card"])
            _event(g, f"🃏 {p['name']} plays "
                      f"{card_label(ctx['card'])}.")
        entered = False
        if action_id == "skip":
            _event(g, f"⏭️ No legal move for "
                      f"{card_label(ctx['card'])}.")
        elif action_id.startswith("wiz"):
            entered = _move_wizard(g, int(action_id[3:]),
                                   ctx["value"])
        else:
            space, tier = (int(x) for x in
                           action_id[5:].split("_"))
            _move_tower(g, player_index, space, tier,
                        ctx["value"])
        _after_card(g, rng, entered)
        return None

    if step == "play" and action_id == "push":
        g["ctx"] = {"push": True}
        g["step"] = "push_target"
        return None
    if step == "push_target":
        space, tier = (int(x) for x in action_id[5:].split("_"))
        g["discard"].extend(p["hand"])
        p["hand"] = []
        _event(g, f"🗑️ {p['name']} discards their hand to push "
                  f"a tower 1 space.")
        _move_tower(g, player_index, space, tier, 1)
        g["ctx"] = None
        g["cards_played"] = 2
        g["step"] = "spell_or_end"
        _check_final(g)
        return None

    if action_id.startswith("spell") and step in (
            "play", "spell_or_end"):
        spell_id = int(action_id[5:])
        g["ctx"] = {"spell": spell_id,
                    "return_step": step}
        g["step"] = "spell_target"
        return None
    if step == "spell_target":
        spell_id = ctx["spell"]
        if spell_id == 6:
            space, tier = (int(x) for x in
                           action_id[5:].split("_"))
            ctx["swap_first"] = [space, tier]
            g["ctx"] = ctx
            g["step"] = "spell_swap2"
            return None
        entered = _cast_spell(g, player_index, spell_id,
                              action_id, rng)
        g["ctx"] = None
        if entered:
            _event(g, "⏭️ Turn ends immediately.")
            _end_turn(g, rng)
        else:
            g["step"] = ctx.get("return_step", "play")
        return None
    if step == "spell_swap2":
        first = ctx["swap_first"]
        entered = _cast_spell(
            g, player_index, 6,
            f"tower{first[0]}_{first[1]}", rng,
            target2=action_id)
        g["ctx"] = None
        g["step"] = ctx.get("return_step", "play")
        return None

    if step == "spell_or_end" and action_id == "endturn":
        _end_turn(g, rng)
        return None
    return "unknown action"


# ------------------------------------------------------------ views

def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🏰 <b>Wandering Towers lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                "Tap 🙋 Join Wandering Towers, add NPCs if you "
                "like, then ▶️ Start game — or open the Mini App "
                "below.")
    keep = g["ravenskeep"]["space"]
    lines = [f"🏰 <b>Wandering Towers</b> — 🐦‍⬛ Ravenskeep at "
             f"space {keep + 1}"
             + (" · 🏁 final round" if g["final_round"] else "")]
    if g["spells"]:
        lines.append("✨ " + " · ".join(
            f"{SPELLS[s]['name']} ({SPELLS[s]['cost']}🧪)"
            for s in g["spells"]))
    ring = []
    for space in range(SPACES):
        towers = towers_at(g, space)
        mark = "🐦‍⬛" if space == keep else \
            "🛡️" if space in RAVEN_SPACES else "·"
        stack = "".join("R" if t["raven"] else "T"
                        for t in towers) or "—"
        visible = "".join(
            COLOUR_EMOJI[g["players"][w["player"]]["colour"]]
            for w in top_wizards(g, space))
        hidden = len(hidden_wizards(g, space))
        ring.append(f"{space + 1}{mark}{stack}{visible}"
                    + (f"🔒{hidden}" if hidden else ""))
    lines.append(" ".join(ring))
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        lines.append(
            f"{turn}{COLOUR_EMOJI[p['colour']]} <b>{p['name']}</b>"
            f" — 🧙 in Ravenskeep {in_keep(g, i)}/"
            f"{wizard_total(g, i)} · 🧪 {p['flasks_full']} full / "
            f"{p['flasks_empty']} empty · 🃏{len(p['hand'])}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON with hidden information filtered (see the
    module docstring): visible wizards only, hidden counts per
    space, own hand only, options only for the actor."""
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "colour": p["colour"],
            "flasks_empty": p["flasks_empty"],
            "flasks_full": p["flasks_full"],
            "in_keep": in_keep(g, i) if g["wizards"] else 0,
            "wizard_total": wizard_total(g, i),
            "hand_count": len(p["hand"]),
            "hand": list(p["hand"]) if i == viewer_index else [],
        })
    spaces = []
    for space in range(SPACES):
        spaces.append({
            "space": space, "raven_space": space in RAVEN_SPACES,
            "ghost_lights": GHOST_LIGHTS[space],
            "towers": [{"raven": t["raven"], "tier": t["tier"]}
                       for t in towers_at(g, space)],
            "ravenskeep": g["ravenskeep"]["space"] == space,
            "wizards": [{"id": w["id"], "player": w["player"],
                         "colour": g["players"][w["player"]]
                         ["colour"]}
                        for w in top_wizards(g, space)],
            "hidden_count": len(hidden_wizards(g, space)),
        })
    ctx = g["ctx"] or {}
    return {
        "phase": g["phase"], "step": g["step"],
        "current": g["current"], "actor": actor_index(g),
        "starter": g["starter"],
        "cards_played": g["cards_played"],
        "spell_cast": g["spell_cast"],
        "ctx": {k: ctx[k] for k in
                ("card", "side", "value", "rerolls", "spell",
                 "swap_first") if k in ctx} | (
                {"hand_idx": ctx["hand_idx"]}
                if viewer_index == actor_index(g)
                and "hand_idx" in ctx else {}),
        "spaces": spaces, "ravenskeep": g["ravenskeep"]["space"],
        "players": players,
        "spells": [{"id": s, **SPELLS[s]} for s in g["spells"]],
        "deck_count": len(g["deck"]),
        "discard_top": g["discard"][-1] if g["discard"] else None,
        "discard_count": len(g["discard"]),
        "die": g["die"], "final_round": g["final_round"],
        "cards": {str(cid): {"id": cid, "label": card_label(cid),
                             "tower": CARDS[cid][0],
                             "wizard": CARDS[cid][1]}
                  for cid in CARDS},
        "pending_options": pending_options(g)
        if viewer_index == actor_index(g) else [],
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _npc_score(g, idx):
    if g["phase"] == "game_end":
        return 10000 if g["players"][idx]["name"] in g["winners"] \
            else -10000
    keep = g["ravenskeep"]["space"]
    score = 0.0
    for i, p in enumerate(g["players"]):
        mine = i == idx
        sign = 1 if mine else -0.8
        score += sign * (in_keep(g, i) * 30
                         - p["flasks_empty"] * 12
                         + p["flasks_full"] * 2)
        for w in g["wizards"]:
            if w["player"] != i or w["space"] < 0:
                continue
            visible = w in top_wizards(g, w["space"])
            if mine:
                # NPCs remember their own hidden wizards.
                dist = (keep - w["space"]) % SPACES
                score -= dist * 1.5
                if not visible:
                    score -= 8
            elif visible:
                dist = (keep - w["space"]) % SPACES
                score += dist * 1.0
            else:
                score += 4  # an opponent wizard is imprisoned
    return score


def _npc_sequences(g, idx):
    """Candidate action-id sequences from the current step, for
    simulation.  Die rolls are simulated once (the NPC does not
    know the roll in advance; reroll is handled separately)."""
    step = g["step"]
    seqs = []
    if step == "play":
        p = g["players"][idx]
        for i, card in enumerate(p["hand"]):
            tower, wizard = CARDS[card]
            sides = []
            if wizard is not None:
                sides.append("wizard")
            if tower is not None:
                sides.append("tower")
            for side in sides:
                seq = [f"play{i}"]
                if tower is not None and wizard is not None \
                        and tower not in ("die", "die2"):
                    seq.append(f"side_{side}")
                elif tower == "die" and wizard == "die":
                    seq.append(f"side_{side}")
                seqs.append((seq, side))
        if g["cards_played"] == 0:
            seqs.append((["push"], "push"))
        for s in _castable_spells(g, idx):
            seqs.append(([f"spell{s}"], "spell"))
        # Expand each prefix with its legal targets.
        expanded = []
        for seq, kind in seqs:
            sim = copy.deepcopy(g)
            ok = True
            for action in seq:
                if apply_action(sim, idx, action,
                                rng=random.Random(7)):
                    ok = False
                    break
            if not ok:
                continue
            targets = [o["id"] for o in pending_options(sim)
                       if o["id"] not in ("cancel", "reroll")]
            if not targets:
                expanded.append(seq)
            for target in targets:
                if sim["step"] == "spell_target" \
                        and (sim["ctx"] or {}).get("spell") == 6:
                    sim2 = copy.deepcopy(sim)
                    if apply_action(sim2, idx, target,
                                    rng=random.Random(7)):
                        continue
                    for target2 in [o["id"] for o in
                                    pending_options(sim2)
                                    if o["id"] != "cancel"]:
                        expanded.append(seq + [target, target2])
                else:
                    expanded.append(seq + [target])
        return expanded
    if step == "spell_or_end":
        seqs = [["endturn"]]
        for s in _castable_spells(g, idx):
            sim = copy.deepcopy(g)
            if apply_action(sim, idx, f"spell{s}",
                            rng=random.Random(7)):
                continue
            for target in [o["id"] for o in pending_options(sim)
                           if o["id"] != "cancel"]:
                if s == 6:
                    sim2 = copy.deepcopy(sim)
                    if apply_action(sim2, idx, target,
                                    rng=random.Random(7)):
                        continue
                    for target2 in [o["id"] for o in
                                    pending_options(sim2)
                                    if o["id"] != "cancel"]:
                        seqs.append([f"spell{s}", target, target2])
                else:
                    seqs.append([f"spell{s}", target])
        return seqs
    # Mid-selection steps (should not normally start an NPC turn):
    return [[o["id"]] for o in pending_options(g)
            if o["id"] != "cancel"]


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    # Reroll a poor die roll if no target improves the position.
    if g["step"] == "target" and (g["ctx"] or {}).get("rerolls"):
        base = _npc_score(g, idx)
        best = base
        for target in [o["id"] for o in pending_options(g)
                       if o["id"] not in ("cancel", "reroll")]:
            sim = copy.deepcopy(g)
            if not apply_action(sim, idx, target,
                                rng=random.Random(7)):
                best = max(best, _npc_score(sim, idx))
        if best <= base and g["ctx"]["value"] <= 3:
            return "reroll"
    candidates = []
    for seq in _npc_sequences(g, idx):
        sim = copy.deepcopy(g)
        ok = True
        for action in seq:
            if apply_action(sim, idx, action,
                            rng=random.Random(7)):
                ok = False
                break
        if not ok:
            continue
        # A spell sequence that returns to the same step must
        # still leave the NPC able to play its cards; value it
        # on position alone, minus a nudge for spending.
        value = _npc_score(sim, idx)
        if seq and seq[0].startswith("spell"):
            value -= 1
        if seq and seq[0] == "push":
            value -= 3  # discarding the hand is a real cost
        candidates.append((value, seq[0]))
    if not candidates:
        opts = [o for o in pending_options(g)
                if o.get("enabled", True) and o["id"] != "cancel"]
        return opts[0]["id"] if opts else None
    best = max(value for value, _ in candidates)
    return rng.choice([action for value, action in candidates
                       if value >= best - 0.25])


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act
    or the game ends.

    Replay ticks (as Point Salad): when on_step is given it is
    called with the game once before the first NPC decision, then
    after each distinct decision - a card played, a side/target
    chosen, a spell cast, the turn ended - so the Mini App can
    tick through the turn.  on_step must not mutate the game."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 2000:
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
    "🏰 <b>Wandering Towers</b> (2-6 players) — get all your "
    "wizards into Ravenskeep and fill all your potion bottles.\n"
    "• Setup: Ravenskeep starts on its raven space, the 9 towers "
    "(raven/normal alternating) on the next 9 spaces, wizards "
    "atop them by the ghost lights (3/3/3/2/2/2/1/1/1). "
    "Wizards/bottles: 2p 5/6, 3-4p 4/5, 5-6p 3/4. Hand of 3 "
    "movement cards, 3 random spells face up.\n"
    "• Your turn: play <b>2 movement cards</b> one at a time — "
    "move one of your <b>visible</b> wizards, <b>any tower</b> "
    "(with everything stacked atop it, Ravenskeep included), or "
    "either, exactly the card value clockwise. Die cards roll "
    "the die (🎲🎲 may reroll once). Or forgo both cards: "
    "discard your hand and push any tower 1 space. Then refill "
    "to 3 cards.\n"
    "• A wizard ending on a tower goes on top (max 6 wizards on "
    "a space/tower top). A tower landing on visible wizards "
    "<b>imprisons</b> them underneath — no peeking, remember "
    "where yours are! — and fills 1 of your empty bottles. A "
    "tower may never land atop Ravenskeep.\n"
    "• A wizard ending exactly on Ravenskeep's space enters it; "
    "Ravenskeep advances clockwise to the next raven space or "
    "raven tower top with no wizards on it, and your turn ends "
    "at once.\n"
    "• Once per turn you may cast one face-up spell by spending "
    "full bottles (they leave the game): advance/headwind a "
    "wizard or tower, nudge Ravenskeep, swap top towers, or "
    "free one of your wizards from under a tower.\n"
    "• End: no empty bottles <b>and</b> all your wizards in "
    "Ravenskeep triggers the final round (equal turns). Among "
    "players who achieved both, most full bottles left wins; "
    "still tied, shared victory.\n"
    "Commands: /wanderingtowers /wanderingtowers_join "
    "/wanderingtowers_join_npc /wanderingtowers_start "
    "/wanderingtowers_act &lt;action&gt; /wanderingtowers_cancel "
    "/wanderingtowers_rules /wanderingtowers_rematch — or tap "
    "the board in the Mini App."
)
