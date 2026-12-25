"""Classic full-board Ludo for two to four players."""
import random

MIN_PLAYERS, MAX_PLAYERS = 2, 4
YARD = -1
LOOP = 52
# The home turn skips the square before entry, then crosses five
# private squares to the centre. Distance zero is the entry square.
FINISH = LOOP + 4
COLORS = {2: ("green", "blue"), 3: ("green", "yellow", "blue"),
          4: ("green", "yellow", "blue", "red")}
RULES = """Ludo · 2–4 players
Race all four pawns home first. If only one pawn can move, it moves automatically. If several can move, choose one.
• Roll a six to bring a pawn out of the yard OR move one six steps. After moving on a six, roll again.
• Follow the full 52-space track clockwise, including unused colours. Two players start on opposite sides.
• Landing on opponents sends all their pawns there back to the yard, even on a starting square. Your own pawns can share a square.
• Turn into your private coloured lane and reach the centre by exact roll. If nothing can move, your turn ends, even on a six.
• Each pawn home scores one point. Ties break by pawns still in play, then their combined distance."""


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "pawns": [YARD] * 4}


def new_game(chat_id, creator_id, creator_name):
    return {"chat_id": chat_id, "created_by": creator_id, "phase": "lobby",
            "players": [new_player(creator_id, creator_name)],
            "current_index": 0, "die": None, "last_roll": None,
            "winner_id": None, "log": []}


def start_game(g):
    if g["phase"] != "lobby":
        return "Game already started."
    if not MIN_PLAYERS <= len(g["players"]) <= MAX_PLAYERS:
        return "Ludo needs 2–4 players."
    g["phase"] = "playing"
    return None


def track_square(g, seat, distance):
    if 0 <= distance <= LOOP - 2:
        color = COLORS[len(g["players"])][seat]
        arm = COLORS[4].index(color)
        return (arm * 13 + 8 + distance) % LOOP
    return None


def legal_moves(g):
    if g["phase"] != "playing" or not g["die"]:
        return []
    seat = g["current_index"]
    moves = []
    for i, pos in enumerate(g["players"][seat]["pawns"]):
        if pos == YARD and g["die"] != 6:
            continue
        dest = 0 if pos == YARD else pos + g["die"]
        if dest > FINISH:
            continue
        square = track_square(g, seat, dest)
        captures = []
        if square is not None:
            captures = [[j, k] for j, p in enumerate(g["players"]) if j != seat
                        for k, other in enumerate(p["pawns"])
                        if track_square(g, j, other) == square]
        moves.append({"pawn": i, "dest": dest, "captures": captures})
    return moves


def score(g, p):
    active = [d for d in p["pawns"] if 0 <= d < FINISH]
    return p["pawns"].count(FINISH), len(active), sum(active)


def _end_turn(g):
    g["die"] = None
    g["current_index"] = (g["current_index"] + 1) % len(g["players"])


def apply_action(g, seat, action, events, pawn=None):
    if g["phase"] != "playing":
        return "Game is not in progress."
    if seat != g["current_index"]:
        return "Not your turn."
    p = g["players"][seat]
    if action == "roll":
        if g["die"]:
            return "Choose a pawn first."
        g["die"] = random.randint(1, 6)
        g["last_roll"] = {"seat": seat, "value": g["die"]}
        message = f"{p['name']} rolled {g['die']}."
        moves = legal_moves(g)
        if not moves:
            message += " No move — turn passes."
            _end_turn(g)
        elif len(moves) == 1:
            message += " " + _move_pawn(g, p, moves[0])
    elif action == "move":
        if not g["die"]:
            return "Roll first."
        move = next((m for m in legal_moves(g) if m["pawn"] == pawn), None)
        if type(pawn) is not int or not move:
            return "Choose a movable pawn."
        message = _move_pawn(g, p, move)
    else:
        return "Unknown action."
    events.append(message)
    g["log"] = (g["log"] + [message])[-12:]
    return None


def _move_pawn(g, p, move):
    pawn, dest = move["pawn"], move["dest"]
    p["pawns"][pawn] = dest
    message = f"{p['name']} moved #{pawn + 1}"
    if dest == 0:
        message += " out of the yard"
    elif dest == FINISH:
        message += " home"
    else:
        message += f" by {g['die']}"
    for j, k in move["captures"]:
        g["players"][j]["pawns"][k] = YARD
    if move["captures"]:
        message += f" and captured {len(move['captures'])}"
    message += "."
    if all(d == FINISH for d in p["pawns"]):
        g.update(phase="game_end", winner_id=p["user_id"], die=None)
        message += f" {p['name']} wins!"
    elif g["die"] == 6:
        g["die"] = None
        message += " Roll again."
    else:
        _end_turn(g)
    return message


def autoplay_npcs(g, events, on_step=None):
    for step in range(100):
        seat = g["current_index"]
        if g["phase"] != "playing" or not g["players"][seat].get("npc"):
            break
        if on_step and not step:
            on_step(g)
        if g["die"]:
            move = max(legal_moves(g), key=lambda m: (
                m["dest"] == FINISH, len(m["captures"]),
                m["dest"] == 0, m["dest"]))
            apply_action(g, seat, "move", events, move["pawn"])
        else:
            apply_action(g, seat, "roll", events)
        if on_step:
            on_step(g)
