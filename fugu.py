"""Fugu (Helvetiq, 2022) engine: place reef cards in ascending order.

2-4 players. Each player has a row of 18 face-down cards; 3 cards sit
face-up in the centre. On your turn take 1 centre card and replace one
of your face-down cards with it, then flip the replaced card face-up
into the centre. Place it number-side up only if its number fits the
ascending order (left lowest to right highest) between the nearest
face-up cards on either side; or flip it 180 degrees to its anchor
side and place it anywhere, at escalating minus points. The first card
a player places must go in number-side up. At the start of your turn
you may pass and end your game; with no face-down cards left you must.
The game ends when everyone has passed.

Scoring (only face-up cards score; face-down cards score 0 and break
adjacency; anchor-side cards still count as their creature):
- Bannerfish: contiguous groups of 1/2/3/4+ score 0/2/5/9.
- Pufferfish: 3 points with no adjacent fish, 1 with one adjacent
  fish, 0 between two fish (fish = bannerfish or pufferfish; corals,
  octopuses and face-down cards do not count).
- Octopus: 2 points per adjacent coral (0/2/4).
- Corals: 3 points per complete set of pink + green + yellow,
  regardless of position.
- Anchors: 1st -1, 2nd -2, 3rd -3, ... (total -n(n+1)/2).
Tiebreak: highest score, then fewest anchors, then shared victory.

Card data transcribed from the BGA sprite sheet
(assets/fugu/images/fugu-cards.webp, 10x8, cell 284x550) and verified
against live BGA tables: the mapping is periodic - multiples of 3 are
bannerfish, 1 mod 3 are corals (pink/green/yellow cycling), 2 mod 6
are octopuses and 5 mod 6 are pufferfish. Counts: 25 bannerfish, 25
corals (pink 9, green 8, yellow 8), 12 pufferfish, 13 octopuses.

Deck by player count: 2 players use cards 1-39, 3 players 1-57,
4 players the whole deck 1-75 (18 cards per player + 3 in the centre).
Solo mode (draw pile, indication card, -1 per face-down card left,
score bands) is not implemented - multiplayer only.
"""

import random

# kind -> (creature, colour); colour only for corals.
BANNER = "banner"
PUFFER = "puffer"
OCTOPUS = "octopus"
CORAL = "coral"

# (kind, colour) per card number, transcribed from the BGA sprite
# sheet (each cell prints its number and creature) and cross-checked
# against live BGA tables. The mapping is nearly periodic - multiples
# of 3 are bannerfish, 1 mod 3 are corals, 2 mod 6 octopuses and
# 5 mod 6 pufferfish - but at 37/38, 55/56 and 73/74 the octopus and
# the pink coral swap places (verified on the sheet itself: 37 is the
# octopus, 38 the pink branching coral), so the explicit list is the
# source of truth, not the formula. Counts: 25 bannerfish, 25 corals
# (pink 9, green 8, yellow 8), 12 pufferfish, 13 octopuses.
_CARD_CODES = (
    "Cp O B Cg P B Cy O B Cp "   # 1-10
    "P B Cg O B Cy P B Cp O "    # 11-20
    "B Cg P B Cy O B Cp P B "    # 21-30
    "Cg O B Cy P B O Cp B Cg "   # 31-40
    "P B Cy O B Cp P B Cg O "    # 41-50
    "B Cy P B O Cp B Cg P B "    # 51-60
    "Cy O B Cp P B Cg O B Cy "   # 61-70
    "P B O Cp B").split()        # 71-75
_CODE_MAP = {"B": (BANNER, None), "P": (PUFFER, None),
             "O": (OCTOPUS, None), "Cp": (CORAL, "pink"),
             "Cg": (CORAL, "green"), "Cy": (CORAL, "yellow")}
assert len(_CARD_CODES) == 75
CARD_MAP = {n: _CODE_MAP[code] for n, code in enumerate(_CARD_CODES, 1)}

DECK_MAX = {2: 39, 3: 57, 4: 75}
ROW_LEN = 18

BANNER_GROUP_POINTS = {1: 0, 2: 2, 3: 5}
PUFFER_POINTS = {0: 3, 1: 1, 2: 0}

# Sprite sheet layout (assets/fugu/images/fugu-cards.webp, 10 cols x 8
# rows, cell 284x550). Card n: col (n-1)%10, row (n-1)//10. The back
# is col 6 row 7; the legend/scoring card is col 5 row 7.
SPRITE_COLS = 10
SPRITE_ROWS = 8
SPRITE_CELL_W = 284
SPRITE_CELL_H = 550
BACK_POS = (6, 7)
LEGEND_POS = (5, 7)


def card_pos(n):
    """(col, row) of card n on the sprite sheet."""
    return ((n - 1) % SPRITE_COLS, (n - 1) // SPRITE_COLS)


def card_kind(n):
    return CARD_MAP[n][0]


def card_colour(n):
    return CARD_MAP[n][1]


def new_player(uid, name):
    return {"user_id": uid, "name": name, "row": [], "passed": False,
            "first_placed": False}


def new_game(chat_id, creator_uid, creator_name):
    return {"chat_id": chat_id, "phase": "lobby", "created_by": creator_uid,
            "players": [new_player(creator_uid, creator_name)],
            "center": [], "current": 0, "events": [],
            "winners": None, "scores": None}


def name_of(g, user_id):
    for p in g["players"]:
        if p["user_id"] == user_id:
            return p["name"]
    return "player"


RULES = """🐡 <b>Fugu rules</b> (2-4 players, Helvetiq): place reef cards in
ascending order and score the creatures you group - Bannerfish love
company, Pufferfish want space, Octopuses hide in Corals.
• <b>Setup</b>: 2 players use cards 1-39, 3 players 1-57, 4 players the
whole deck 1-75. Each player gets 18 face-down cards in a row; 3 cards
sit face-up in the centre.
• <b>Your turn</b>: take 1 centre card and replace one of your
face-down cards with it, then flip the replaced card face-up into the
centre. Place it <b>number-side up</b> only if its number fits the
ascending order (left lowest, right highest) between the nearest
face-up cards on either side - face-down cards never constrain you.
Or flip it 180° and place it <b>anchor-side up</b> anywhere, at minus
points. The first card you place must go in number-side up.
• <b>Pass</b>: at the start of your turn you may pass and end your
game, even with face-down cards left. With no face-down cards left
you must end. The game ends when everyone has passed.
• <b>Scoring</b> (face-up cards only; face-down score 0 and break
adjacency; anchored cards still count as their creature):
🐠 Bannerfish groups of 1/2/3/4+ score 0/2/5/9.
🐡 Pufferfish: 3 with no adjacent fish, 1 with one, 0 between two
(fish = Bannerfish or Pufferfish; Corals, Octopuses and face-down
cards don't bother them). 🐙 Octopus: 2 per adjacent Coral (0/2/4).
🪸 Corals: 3 per complete set of pink + green + yellow.
⚓ Anchors: 1st -1, 2nd -2, 3rd -3, and so on.
• <b>Winner</b>: highest score; tie goes to fewest Anchors, then
shared victory.
• Commands: /fugu_swap &lt;centre 1-3&gt; &lt;slot 1-18&gt; [anchor],
/fugu_pass (or use the Mini App - tap a centre card, then a slot)."""


def _deck_for(n_players):
    return list(range(1, DECK_MAX[n_players] + 1))


def start_game(g, events, rng=None):
    """Deal 18 face-down cards per player and 3 face-up centre cards."""
    rng = rng or random.Random()
    n = len(g["players"])
    if n < 2 or n > 4:
        return "Need 2-4 players to start."
    deck = _deck_for(n)
    rng.shuffle(deck)
    for p in g["players"]:
        p["row"] = [{"n": deck.pop(), "up": False, "anchor": False}
                    for _ in range(ROW_LEN)]
        p["passed"] = False
        p["first_placed"] = False
    g["center"] = [deck.pop() for _ in range(3)]
    g["phase"] = "play"
    g["current"] = 0
    g["winners"] = None
    g["scores"] = None
    events.append("🐡 Fugu started! Take a centre card and swap it "
                  "into your row (number-side up in ascending order, "
                  "or anchor-side up anywhere).")
    return None


def _nearest_face_up(row, slot, direction):
    """Number of the nearest face-up card left (-1) / right (+1) of slot.

    Face-down cards are unknown, so they never constrain placement; the
    nearest face-up card on each side does, whether it lies number-side
    up or anchor-side up (it is still face-up in the row).
    Returns None when there is no face-up card in that direction.
    """
    i = slot + direction
    while 0 <= i < len(row):
        if row[i]["up"]:
            return row[i]["n"]
        i += direction
    return None


def number_fits(row, slot, n):
    """True if card n may be placed number-side up into face-down slot."""
    if row[slot]["up"]:
        return False
    lo = _nearest_face_up(row, slot, -1)
    hi = _nearest_face_up(row, slot, +1)
    if lo is not None and not lo < n:
        return False
    if hi is not None and not n < hi:
        return False
    return True


def legal_number_slots(g, pid):
    """Slots where each centre card may be placed number-side up."""
    p = g["players"][g["current"]]
    if p["user_id"] != pid:
        return {}
    out = {}
    for ci, n in enumerate(g["center"]):
        out[ci] = [s for s in range(ROW_LEN)
                   if number_fits(p["row"], s, n)]
    return out


def current_player(g):
    return g["players"][g["current"]]


def _advance(g):
    """Move the turn to the next player who has not passed."""
    n = len(g["players"])
    for step in range(1, n + 1):
        nxt = (g["current"] + step) % n
        if not g["players"][nxt]["passed"]:
            g["current"] = nxt
            return True
    return False


def _finish_if_done(g, events):
    if all(p["passed"] for p in g["players"]):
        end_game(g, events)
        return True
    return False


def swap(g, pid, center_idx, slot, anchor, events):
    """Take centre card center_idx into face-down row slot, revealing
    the replaced card into the centre. anchor=True places it
    anchor-side up (anywhere); otherwise number-side up (must fit)."""
    if g["phase"] != "play":
        return "The game is not in play."
    p = current_player(g)
    if p["user_id"] != pid:
        return "It is not your turn."
    if p["passed"]:
        return "You have already passed."
    if not 0 <= center_idx < len(g["center"]):
        return "Pick one of the 3 centre cards."
    if not 0 <= slot < ROW_LEN:
        return "Pick a slot in your row (1-18)."
    if p["row"][slot]["up"]:
        return "You can only replace a face-down card."
    n = g["center"][center_idx]
    if anchor:
        if not p["first_placed"]:
            return ("The first card you place must go in number-side "
                    "up - you cannot open with an anchor.")
    else:
        if not number_fits(p["row"], slot, n):
            return (f"{n} does not fit there - it must go between the "
                    "nearest face-up cards on either side, in ascending "
                    "order. Place it anchor-side up instead, or pick "
                    "another slot.")
    replaced = p["row"][slot]["n"]
    p["row"][slot] = {"n": n, "up": True, "anchor": bool(anchor)}
    g["center"][center_idx] = replaced
    p["first_placed"] = True
    kind, colour = CARD_MAP[n]
    label = f"{n} {kind}" + (f" ({colour})" if colour else "")
    if anchor:
        events.append(f"⚓ {p['name']} anchored {label} in slot "
                      f"{slot + 1} (revealed {replaced} to the centre).")
    else:
        events.append(f"{p['name']} placed {label} in slot {slot + 1} "
                      f"(revealed {replaced} to the centre).")
    if all(s["up"] for s in p["row"]):
        p["passed"] = True
        events.append(f"{p['name']} has no face-down cards left and "
                      "ends their game.")
    if not _finish_if_done(g, events):
        _advance(g)
    return None


def pass_turn(g, pid, events):
    """End your game at the start of your turn."""
    if g["phase"] != "play":
        return "The game is not in play."
    p = current_player(g)
    if p["user_id"] != pid:
        return "It is not your turn."
    if p["passed"]:
        return "You have already passed."
    p["passed"] = True
    events.append(f"{p['name']} passes and ends their game.")
    if not _finish_if_done(g, events):
        _advance(g)
    return None


def score_row(row):
    """Score breakdown for one row (list of 18 slot dicts)."""
    banner = 0
    run = 0

    def _flush_run():
        nonlocal banner, run
        if run:
            banner += BANNER_GROUP_POINTS.get(run, 9)
            run = 0

    for s in row:
        if s["up"] and CARD_MAP[s["n"]][0] == BANNER:
            run += 1
        else:
            _flush_run()
    _flush_run()

    puffer = 0
    octopus = 0
    corals = {"pink": 0, "green": 0, "yellow": 0}
    anchors = 0
    face_down = 0
    n_slots = len(row)
    for i, s in enumerate(row):
        if not s["up"]:
            face_down += 1
            continue
        kind, colour = CARD_MAP[s["n"]]
        if s["anchor"]:
            anchors += 1
        if kind == PUFFER:
            fish = 0
            for j in (i - 1, i + 1):
                if 0 <= j < n_slots and row[j]["up"]:
                    if CARD_MAP[row[j]["n"]][0] in (BANNER, PUFFER):
                        fish += 1
            puffer += PUFFER_POINTS[fish]
        elif kind == OCTOPUS:
            near = 0
            for j in (i - 1, i + 1):
                if 0 <= j < n_slots and row[j]["up"]:
                    if CARD_MAP[row[j]["n"]][0] == CORAL:
                        near += 1
            octopus += 2 * near
        elif kind == CORAL:
            corals[colour] += 1
    coral_points = 3 * min(corals.values())
    anchor_points = -anchors * (anchors + 1) // 2
    total = banner + puffer + octopus + coral_points + anchor_points
    return {"banner": banner, "puffer": puffer, "octopus": octopus,
            "coral": coral_points, "anchor": anchor_points,
            "total": total, "anchors": anchors, "face_down": face_down,
            "corals": corals}


def end_game(g, events):
    g["phase"] = "game_end"
    g["scores"] = {}
    for p in g["players"]:
        g["scores"][p["user_id"]] = score_row(p["row"])
    best_total = max(s["total"] for s in g["scores"].values())
    leaders = [p for p in g["players"]
               if g["scores"][p["user_id"]]["total"] == best_total]
    fewest_anchors = min(g["scores"][p["user_id"]]["anchors"]
                         for p in leaders)
    g["winners"] = [p["user_id"] for p in leaders
                    if g["scores"][p["user_id"]]["anchors"]
                    == fewest_anchors]
    names = ", ".join(p["name"] for p in g["players"]
                      if p["user_id"] in g["winners"])
    events.append(f"🏆 Game over! Winner: {names}.")
    return None


def _slot_text(s):
    if not s["up"]:
        return "▒"
    kind, colour = CARD_MAP[s["n"]]
    emoji = {BANNER: "🐠", PUFFER: "🐡", OCTOPUS: "🐙"}.get(kind)
    if kind == CORAL:
        emoji = {"pink": "🩷", "green": "💚", "yellow": "💛"}[colour]
    text = f"{s['n']}{emoji}"
    return f"⚓{text}" if s["anchor"] else text


def _centre_text(g):
    return " ".join(_slot_text({"n": n, "up": True, "anchor": False})
                    for n in g["center"])


def board_lines(g):
    """Telegram board text: centre display, each player's row, scores."""
    lines = []
    if g["phase"] == "lobby":
        lines.append(f"🐡 Fugu lobby - {len(g['players'])}/4 players")
        lines.append(", ".join(p["name"] for p in g["players"]))
        lines.append("🙋 /fugu_join to join, /fugu_start to start (2-4 players).")
        return lines
    lines.append(f"🎯 Centre: {_centre_text(g)}")
    for i, p in enumerate(g["players"]):
        row = " ".join(_slot_text(s) for s in p["row"])
        live = score_row(p["row"]) if p["row"] else None
        mark = " ▶" if g["phase"] == "play" and i == g["current"] else ""
        done = " (done)" if p["passed"] else ""
        score = f" - {live['total']} pts" if live else ""
        lines.append(f"{p['name']}{mark}{done}{score}: {row}")
    if g["phase"] == "game_end" and g["scores"]:
        lines.append("🏆 Final scores:")
        for p in g["players"]:
            s = g["scores"][p["user_id"]]
            star = " 👑" if p["user_id"] in (g["winners"] or []) else ""
            lines.append(f"  {p['name']}{star}: {s['total']} "
                         f"(🐠{s['banner']} 🐡{s['puffer']} 🐙{s['octopus']} "
                         f"🪸{s['coral']} ⚓{s['anchor']})")
    return lines


def board_json(g, viewer_id):
    """Public view: face-down slots hide their number from everyone,
    including their owner (nobody knows the hidden numbers)."""
    players = []
    for p in g["players"]:
        row = []
        for s in p["row"]:
            if s["up"]:
                row.append({"n": s["n"], "anchor": s["anchor"]})
            else:
                row.append({"down": True})
        live = score_row(p["row"]) if p["row"] else None
        players.append({"user_id": p["user_id"], "name": p["name"],
                        "passed": p["passed"], "row": row,
                        "score": live["total"] if live else 0,
                        "breakdown": live})
    return {"phase": g["phase"], "center": list(g["center"]),
            "current": current_player(g)["user_id"]
            if g["phase"] == "play" else None,
            "players": players, "winners": g["winners"],
            "scores": g["scores"]}


def npc_move(g, events, rng=None):
    """Simple NPC turn: prefer a number-side placement that fits, else
    anchor the lowest centre card into a random face-down slot. The
    NPC never passes while it still has face-down cards."""
    rng = rng or random.Random()
    p = current_player(g)
    pid = p["user_id"]
    if g["phase"] != "play" or p["passed"]:
        return "not-npc-turn"
    # Try each centre card number-side up at a random legal slot.
    order = list(range(len(g["center"])))
    rng.shuffle(order)
    for ci in order:
        slots = [s for s in range(ROW_LEN)
                 if number_fits(p["row"], s, g["center"][ci])]
        if slots:
            return swap(g, pid, ci, rng.choice(slots), False, events)
    # Nothing fits anywhere: anchor the lowest centre card.
    ci = min(range(len(g["center"])), key=lambda i: g["center"][i])
    slots = [s for s in range(ROW_LEN) if not p["row"][s]["up"]]
    if not slots:
        return pass_turn(g, pid, events)
    return swap(g, pid, ci, rng.choice(slots), True, events)


def autoplay_npcs(g, events, rng=None, on_step=None):
    """Keep playing NPC turns until a human must act (or the game ends) —
    the same pattern as toybattle.autoplay_npcs / leaves.autoplay_npcs.
    FB-0182: the NPC never moved by itself — bot.py never called npc_move,
    so a game with an NPC stalled on its turn in the Mini App.

    Replay ticks (as Yahtzee, 50ce78c): when on_step is given it is
    called with the game once before the first NPC move (the
    NPC-to-move frame), then after each NPC swap/pass, so the caller
    can snapshot the board and the Mini App can tick through
    back-to-back NPC turns instead of seeing them land as one jump
    cut. A lone NPC turn is a single swap, so it yields just the
    opening + final frames. The last call sees the final state.
    on_step must not mutate the game."""
    guard = 0
    started = False
    while g.get("phase") == "play" and guard < 50:
        guard += 1
        cur = current_player(g)
        if not cur.get("npc"):
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        err = npc_move(g, events, rng=rng)
        if err:
            events.append(f"⛔ NPC error: {err}")
            break
        if on_step is not None:
            on_step(g)
    return None
