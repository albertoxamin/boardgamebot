"""Azul: Stained Glass of Sintra (Michael Kiesling, 2018) engine.

Pure logic, no Telegram, no I/O. Rules from the official rulebook
(assets/sintra/rulebook.pdf), cross-checked vs BGA help and the
printed board art; strip faces decoded from the BGA sheets (see
assets/sintra/README.md).

- 100 panes, 20 each of 5 colours; 5/7/9 factories of 4 for 2/3/4
  players, plus centre with the starting-player tile. Exactly 6
  rounds; round-indicator panes: one of each colour shuffled onto
  II-VI, one random draw on I.
- Turn: take all panes of one colour from a factory (rest slides to
  centre) or centre (first centre take also takes the starting tile
  and 1 broken-glass step), place on one strip at/right of your
  glazier (glazier moves there, never left); panes go on empty
  matching spaces (joker spaces take any colour), excess break.
  Or spend the turn moving the glazier back above the leftmost strip.
- Completing a strip (5/5): +1 per pane matching the round colour;
  keep 1 pane into the window below (top frame then flip strip, or
  bottom frame then strip leaves the game), tower the other 4;
  score the window value plus values of windows to its right that
  hold 1 or 2 panes.
- Broken glass track 0,-1,-2,-4,-5,-8,-10,-12,-15,-18; reaching the
  bottom immediately loses 18 and the marker returns to the top.
- Final: +1 per full 3 panes left on strips, minus broken-glass
  value; side A ornament bonuses, side B completed windows x panes
  of one colour. Tie: fewer points lost to broken glass.

Pergola-style contract: pending_options/apply_action with stable ids
(take:f:<i>:<colour>, take:c:<colour>, reset, place:<slot>,
keep:<space>), state_for_player, render_text, autoplay_npcs.
Everything is public information.
"""
import html
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 4
FACTORY_COUNTS = {2: 5, 3: 7, 4: 9}
FACTORY_SIZE = 4
TILES_PER_COLOR = 20
COLORS = ("white", "yellow", "teal", "pink", "orange")
SYMBOLS = {"white": "⚪", "yellow": "🟡", "teal": "🔵", "pink": "🟣",
           "orange": "🟠"}
SEAT_COLORS = ("5994a7", "ed3c4b", "e8c750", "8c8b8a")
WINDOW_VALUES = (4, 3, 3, 2, 2, 1, 1, 2)
BROKEN_VALUES = (0, -1, -2, -4, -5, -8, -10, -12, -15, -18)
_LETTER = {"W": "white", "Y": "yellow", "T": "teal", "P": "pink",
           "O": "orange", "J": "joker"}
# Strip faces per seat-colour sheet: [side][column] = 5 spaces top-down.
STRIP_FACES = {
    "5994a7": (("PPPPP", "WWWWW", "TTPPP", "YYYYY", "OOTTT", "WTTTT",
                "POOOO", "WJOJP"),
               ("PPWWW", "WWYYY", "TTTTT", "YYOOO", "OOOOO", "OWWWW",
                "YPPPP", "TYYYY")),
    "ed3c4b": (("OOOOO", "TTTTT", "YYOOO", "PPPPP", "WWYYY", "TYYYY",
                "OWWWW", "TJWJO"),
               ("OOTTT", "TTPPP", "YYYYY", "PPWWW", "WWWWW", "WTTTT",
                "POOOO", "YPPPP")),
    "e8c750": (("YYYYY", "OOOOO", "WWYYY", "TTTTT", "PPWWW", "OWWWW",
                "YPPPP", "OJPJY"),
               ("YYOOO", "OOTTT", "WWWWW", "TTPPP", "PPPPP", "POOOO",
                "TYYYY", "WTTTT")),
    "8c8b8a": (("PPPPP", "TTTTT", "OOTTT", "WWWWW", "YYOOO", "POOOO",
                "TYYYY", "PJYJT"),
               ("PPWWW", "TTPPP", "OOOOO", "WWYYY", "YYYYY", "YPPPP",
                "WTTTT", "OWWWW")),
}

RULES = (
    "🪟 <b>Azul: Stained Glass of Sintra</b> — 2-4 players, 6 rounds.\n"
    "On your turn take all panes of one colour from a factory (the rest "
    "slides to the centre) or from the centre — first centre take also "
    "takes the starting tile and 1 broken-glass step. Place them on one "
    "pattern strip at or right of your glazier (it moves there, never "
    "left); excess panes break. Or spend your turn moving the glazier "
    "back above the leftmost strip.\n"
    "Completing a strip: +1 per pane matching the round colour, keep 1 "
    "pane in the window below (flip the strip, or remove it the second "
    "time), score the window plus every window to its right holding "
    "1-2 panes.\n"
    "Broken glass costs points at game end; reaching the bottom loses "
    "18 immediately. Final: +1 per 3 panes left on strips, side A "
    "ornament bonuses / side B completed windows × one colour."
)


def strip_spaces(seat_color, column, side):
    return [_LETTER[ch] for ch in STRIP_FACES[seat_color][side][column]]


def new_player(user_id, name):
    return {"user_id": int(user_id), "name": name, "npc": False,
            "score": 0, "seat": "5994a7", "strips": [], "windows": [],
            "glazier": 0, "broken": 0, "broken_lost": 0,
            "last_round": None, "winner": False}


def new_game(chat_id, creator_id, creator_name):
    return {"chat_id": int(chat_id), "created_by": int(creator_id),
            "players": [new_player(creator_id, creator_name)],
            "phase": "lobby", "round": 0, "current": 0,
            "first_player": 0, "side": "a", "bag": [], "tower": [],
            "factories": [], "center": [], "marker_center": False,
            "round_colors": [], "pending": None, "log": [],
            "winner_id": None, "winners": [], "board_message_id": None}


def _log(g, msg):
    g.setdefault("log", []).append(msg)
    g["log"] = g["log"][-40:]


def start_game(g, rng=None):
    rng = rng or random
    n = len(g["players"])
    if n < MIN_PLAYERS or n > MAX_PLAYERS:
        return f"Sintra needs {MIN_PLAYERS}-{MAX_PLAYERS} players"
    g["bag"] = [c for c in COLORS for _ in range(TILES_PER_COLOR)]
    rng.shuffle(g["bag"])
    g["tower"] = []
    # Round indicator: one of each colour on II-VI, random draw on I.
    rest = list(COLORS)
    rng.shuffle(rest)
    for c in rest:
        g["bag"].remove(c)
    g["round_colors"] = [g["bag"].pop()] + rest
    for i, p in enumerate(g["players"]):
        p["score"] = 0
        p["seat"] = SEAT_COLORS[i]
        p["windows"] = [[None, None] for _ in range(8)]
        p["glazier"] = 0
        p["broken"] = 0
        p["broken_lost"] = 0
        p["last_round"] = None
        p["winner"] = False
        columns = list(range(8))
        rng.shuffle(columns)
        p["strips"] = []
        for col in columns:
            # Joker strip (column 7) starts joker-side down: side 1 up.
            side = 1 if col == 7 else rng.randrange(2)
            p["strips"].append({"col": col, "side": side,
                                "panes": [None] * 5})
    g["round"] = 0
    g["first_player"] = 0
    g["winner_id"] = None
    g["winners"] = []
    _log(g, f"🪟 Sintra (side {g['side'].upper()}) started with {n} players!")
    _start_round(g, rng)
    return None


def _draw(g, rng):
    if not g["bag"]:
        if not g["tower"]:
            return None
        g["bag"] = g["tower"]
        g["tower"] = []
        rng.shuffle(g["bag"])
        _log(g, "♻️ Empty bag — tower panes are reshuffled back in.")
    return g["bag"].pop()


def _start_round(g, rng=None):
    rng = rng or random
    g["round"] += 1
    g["center"] = []
    g["marker_center"] = True
    g["pending"] = None
    g["factories"] = [[] for _ in range(FACTORY_COUNTS[len(g["players"])])]
    for f in g["factories"]:
        for _ in range(FACTORY_SIZE):
            tile = _draw(g, rng)
            if tile is None:
                break
            f.append(tile)
    g["current"] = g["first_player"]
    g["phase"] = "draft"
    rc = g["round_colors"][g["round"] - 1]
    _log(g, f"🎲 Round {g['round']}/6 — bonus colour {SYMBOLS[rc]} {rc}. "
            f"{g['players'][g['first_player']]['name']} starts.")


def current_player(g):
    return g["current"] if g["phase"] == "draft" else None


def actor_index(g):
    return current_player(g)


def _leftmost_strip(p):
    for i, s in enumerate(p["strips"]):
        if s is not None:
            return i
    return None


def _fit(p, slot, color):
    """Empty matching spaces on the strip in `slot` for `color`."""
    s = p["strips"][slot]
    if s is None:
        return 0
    spaces = strip_spaces(p["seat"], s["col"], s["side"])
    return sum(1 for sp, pane in zip(spaces, s["panes"])
               if pane is None and sp in (color, "joker"))


def pending_options(g):
    if g["phase"] != "draft":
        return []
    idx = g["current"]
    p = g["players"][idx]
    pend = g.get("pending")
    opts = []
    if pend and pend["stage"] == "keep":
        strip = p["strips"][pend["slot"]]
        seen = set()
        for i, pane in enumerate(strip["panes"]):
            if pane not in seen:
                seen.add(pane)
                opts.append({"id": f"keep:{i}", "kind": "keep",
                             "slot": pend["slot"], "space": i,
                             "color": pane,
                             "label": f"Keep {SYMBOLS[pane]} {pane}"})
        return opts
    if pend:
        color, count = pend["color"], pend["count"]
        any_fit = any(_fit(p, s, color) for s in range(p["glazier"], 8))
        for slot in range(p["glazier"], 8):
            if p["strips"][slot] is None:
                continue
            fit = _fit(p, slot, color)
            if any_fit and not fit:
                continue
            placed = min(fit, count)
            opts.append({"id": f"place:{slot}", "kind": "place",
                         "slot": slot, "color": color, "count": count,
                         "placed": placed, "broken": count - placed,
                         "label": f"Strip {slot + 1}: place {placed}"
                                  + (f", break {count - placed}"
                                     if count > placed else "")})
        if not opts:
            # Every reachable strip is gone: all panes break.
            opts.append({"id": "place:-1", "kind": "place", "slot": -1,
                         "color": color, "count": count, "placed": 0,
                         "broken": count,
                         "label": f"No strip reachable: break {count}"})
        return opts
    for i, f in enumerate(g["factories"]):
        for color in COLORS:
            n = f.count(color)
            if n:
                opts.append({"id": f"take:f:{i}:{color}", "kind": "take",
                             "source": "factory", "index": i,
                             "color": color, "count": n,
                             "label": f"Factory {i + 1}: {n}× {SYMBOLS[color]}"})
    for color in COLORS:
        n = g["center"].count(color)
        if n:
            opts.append({"id": f"take:c:{color}", "kind": "take",
                         "source": "center", "index": 0, "color": color,
                         "count": n,
                         "label": f"Centre: {n}× {SYMBOLS[color]}"})
    left = _leftmost_strip(p)
    if left is not None and p["glazier"] > left:
        opts.append({"id": "reset", "kind": "reset", "slot": left,
                     "label": "↩️ Move glazier back to the left"})
    return opts


def _break(g, idx, steps):
    p = g["players"][idx]
    for _ in range(steps):
        p["broken"] += 1
        if p["broken"] >= len(BROKEN_VALUES) - 1:
            p["score"] -= 18
            p["broken_lost"] += 18
            p["broken"] = 0
            _log(g, f"💥 {p['name']}'s broken glass hits the bottom: "
                    "−18 points, marker back to the top.")


def apply_action(g, idx, choice, on_step=None):
    if g["phase"] != "draft":
        return "the game is not in progress"
    if idx != g["current"]:
        return "not your turn"
    opt = next((o for o in pending_options(g) if o["id"] == choice), None)
    if opt is None:
        return "that move is not available"
    p = g["players"][idx]
    if opt["kind"] == "reset":
        p["glazier"] = opt["slot"]
        _log(g, f"↩️ {p['name']} moves the glazier back to strip "
                f"{opt['slot'] + 1}.")
        return _end_turn(g, on_step)
    if opt["kind"] == "take":
        color = opt["color"]
        if opt["source"] == "factory":
            f = g["factories"][opt["index"]]
            count = f.count(color)
            g["factories"][opt["index"]] = []
            g["center"].extend(t for t in f if t != color)
            _log(g, f"🎨 {p['name']} takes {count}× {SYMBOLS[color]} "
                    f"from factory {opt['index'] + 1}.")
        else:
            count = g["center"].count(color)
            g["center"] = [t for t in g["center"] if t != color]
            _log(g, f"🎨 {p['name']} takes {count}× {SYMBOLS[color]} "
                    "from the centre.")
            if g["marker_center"]:
                g["marker_center"] = False
                g["first_player"] = idx
                _break(g, idx, 1)
                _log(g, f"⭐ {p['name']} takes the starting tile "
                        "(1 broken glass).")
        g["pending"] = {"stage": "place", "by": idx, "color": color,
                        "count": count, "source": opt["source"],
                        "index": opt["index"]}
        if on_step is not None:
            on_step(g)
        return None
    if opt["kind"] == "place":
        pend = g["pending"]
        slot, color, count = opt["slot"], pend["color"], pend["count"]
        if slot == -1:
            g["tower"].extend([color] * count)
            _break(g, idx, count)
            _log(g, f"💥 {p['name']} has no reachable strip: "
                    f"{count}× {SYMBOLS[color]} break.")
            g["pending"] = None
            return _end_turn(g, on_step)
        p["glazier"] = slot
        strip = p["strips"][slot]
        spaces = strip_spaces(p["seat"], strip["col"], strip["side"])
        placed = 0
        # Exact-colour spaces first, jokers last.
        order = sorted(range(5), key=lambda i: spaces[i] == "joker")
        for i in order:
            if placed >= count:
                break
            if strip["panes"][i] is None and spaces[i] in (color, "joker"):
                strip["panes"][i] = color
                placed += 1
        broken = count - placed
        if broken:
            g["tower"].extend([color] * broken)
            _break(g, idx, broken)
        _log(g, f"🪟 {p['name']} places {placed}× {SYMBOLS[color]} on "
                f"strip {slot + 1}"
                + (f" ({broken} break 💥)" if broken else "") + ".")
        if all(pane is not None for pane in strip["panes"]):
            g["pending"] = {"stage": "keep", "by": idx, "slot": slot,
                            "color": color, "count": count}
            if on_step is not None:
                on_step(g)
            return None
        g["pending"] = None
        return _end_turn(g, on_step)
    if opt["kind"] == "keep":
        return _complete_strip(g, idx, opt["slot"], opt["space"], on_step)
    return "unknown move"


def _complete_strip(g, idx, slot, space, on_step=None):
    p = g["players"][idx]
    strip = p["strips"][slot]
    panes = list(strip["panes"])
    kept = panes[space]
    rc = g["round_colors"][g["round"] - 1]
    bonus = sum(1 for pane in panes if pane == rc)
    if bonus:
        p["score"] += bonus
    rest = panes[:space] + panes[space + 1:]
    g["tower"].extend(rest)
    window = p["windows"][slot]
    if window[0] is None:
        window[0] = kept
        strip["side"] = 1 - strip["side"]
        strip["panes"] = [None] * 5
        fate = "strip flips"
    else:
        window[1] = kept
        p["strips"][slot] = None
        fate = "strip leaves the game"
    pts = WINDOW_VALUES[slot] + sum(
        WINDOW_VALUES[j] for j in range(slot + 1, 8)
        if any(w is not None for w in p["windows"][j]))
    p["score"] += pts
    _log(g, f"✨ {p['name']} completes window {slot + 1}: "
            f"+{bonus} round-colour bonus, keeps {SYMBOLS[kept]}, "
            f"+{pts} window points ({fate}).")
    g["pending"] = None
    return _end_turn(g, on_step)


def _end_turn(g, on_step=None):
    g["current"] = (g["current"] + 1) % len(g["players"])
    if not any(g["factories"]) and not g["center"]:
        if on_step is not None:
            on_step(g)  # last placement visible before round resolves
        _end_round(g, on_step)
    return None


def _end_round(g, on_step=None):
    rc = g["round_colors"][g["round"] - 1]
    g["tower"].append(rc)
    _log(g, f"🏁 Round {g['round']} over.")
    if g["round"] >= 6:
        _end_game(g)
    else:
        _start_round(g)
    if on_step is not None:
        on_step(g)


def _final_bonus(g, p):
    strips_panes = sum(1 for s in p["strips"] if s
                       for pane in s["panes"] if pane is not None)
    pts = strips_panes // 3
    broken_pts = -BROKEN_VALUES[p["broken"]]
    pts -= broken_pts
    detail = f"+{strips_panes // 3} leftover panes, −{broken_pts} broken glass"
    if g["side"] == "a":
        orn = 0
        for a in (0, 2, 4, 6):
            filled = sum(1 for j in (a, a + 1) for w in p["windows"][j]
                         if w is not None)
            orn += {4: 10, 3: 6, 2: 3}.get(filled, 0)
        pts += orn
        detail += f", +{orn} ornaments"
    else:
        complete = sum(1 for w in p["windows"] if all(x is not None for x in w))
        counts = [sum(1 for w in p["windows"] for x in w if x == c)
                  for c in COLORS]
        side_b = complete * (max(counts) if counts else 0)
        pts += side_b
        detail += f", +{side_b} ({complete} completed windows × colour)"
    return pts, detail


def _end_game(g):
    g["phase"] = "game_end"
    g["pending"] = None
    for p in g["players"]:
        pts, detail = _final_bonus(g, p)
        p["score"] += pts
        p["last_round"] = pts
        p["broken_lost"] += -BROKEN_VALUES[p["broken"]]
        _log(g, f"🏅 {p['name']} final scoring: {detail} = {pts:+d}.")
    top = max(p["score"] for p in g["players"])
    leaders = [i for i, p in enumerate(g["players"]) if p["score"] == top]
    if len(leaders) > 1:
        fewest = min(g["players"][i]["broken_lost"] for i in leaders)
        leaders = [i for i in leaders
                   if g["players"][i]["broken_lost"] == fewest]
    g["winners"] = leaders
    g["winner_id"] = (g["players"][leaders[0]]["user_id"]
                      if len(leaders) == 1 else None)
    for i in leaders:
        g["players"][i]["winner"] = True
    names = " & ".join(g["players"][i]["name"] for i in leaders)
    _log(g, f"🏆 Game over! {'Winner' if len(leaders) == 1 else 'Winners'}: "
            f"{names} with {top} points!")


def _player_state(p):
    return {"user_id": p["user_id"], "name": p["name"],
            "npc": bool(p.get("npc")), "score": p["score"],
            "seat": p["seat"], "glazier": p["glazier"],
            "broken": p["broken"], "broken_value": BROKEN_VALUES[p["broken"]],
            "winner": bool(p.get("winner")),
            "windows": [list(w) for w in p["windows"]],
            "strips": [None if s is None else
                       {"col": s["col"], "side": s["side"],
                        "spaces": strip_spaces(p["seat"], s["col"], s["side"]),
                        "panes": list(s["panes"])}
                       for s in p["strips"]]}


def state_for_player(g, viewer_id):
    me = next((i for i, p in enumerate(g["players"])
               if p["user_id"] == viewer_id), None)
    state = {"phase": g["phase"], "round": g["round"], "side": g["side"],
             "current": g["current"], "first_player": g["first_player"],
             "factories": [list(f) for f in g["factories"]],
             "center": list(g["center"]),
             "marker_center": g["marker_center"],
             "round_colors": list(g["round_colors"]),
             "window_values": list(WINDOW_VALUES),
             "bag": len(g["bag"]), "tower": len(g["tower"]),
             "pending": g.get("pending"),
             "players": [_player_state(p) for p in g["players"]],
             "winners": list(g.get("winners") or []),
             "log": list(g.get("log") or [])[-12:],
             "me": me}
    # Options are actor-only even though the game is public.
    if me is not None and me == actor_index(g):
        state["pending_options"] = pending_options(g)
    else:
        state["pending_options"] = []
    return state


def render_text(g):
    lines = [f"🪟 <b>Azul: Sintra</b> (side {g['side'].upper()}) — "
             f"Round {g['round']}/6"]
    if g["phase"] == "lobby":
        lines.append("Waiting to start…")
    elif g["phase"] == "game_end":
        lines.append("🏆 " + " & ".join(
            html.escape(g["players"][i]["name"]) for i in g["winners"])
            + " win!")
    else:
        rc = g["round_colors"][g["round"] - 1]
        lines.append(f"Bonus colour {SYMBOLS[rc]} {rc} | "
                     f"Bag {len(g['bag'])} | Tower {len(g['tower'])}")
        facs = [f"{i + 1}:{' '.join(SYMBOLS[t] for t in f)}"
                for i, f in enumerate(g["factories"]) if f]
        lines.append("🏭 " + "  ".join(facs))
        lines.append("🎯 Centre: " + ("⭐ " if g["marker_center"] else "")
                     + (" ".join(SYMBOLS[t] for t in g["center"]) or "—"))
        cur = g["players"][g["current"]]
        pend = g.get("pending")
        if pend and pend["stage"] == "keep":
            lines.append(f"👉 <b>{html.escape(cur['name'])}</b> completed a "
                         "strip — choose the pane to keep.")
        elif pend:
            lines.append(f"👉 <b>{html.escape(cur['name'])}</b> took "
                         f"{pend['count']}× {SYMBOLS[pend['color']]} — "
                         "choose a strip.")
        else:
            lines.append(f"👉 <b>{html.escape(cur['name'])}</b>'s turn.")
    for p in g["players"]:
        wins = " ".join(
            "".join(SYMBOLS[w] if w else "·" for w in win)
            for win in p["windows"])
        lines.append(f"\n<b>{html.escape(p['name'])}</b> — <b>{p['score']}</b> "
                     f"pts | glazier strip {p['glazier'] + 1} | "
                     f"broken {BROKEN_VALUES[p['broken']]}")
        lines.append("🪟 " + wins)
    return "\n".join(lines)


# ---------------- NPC autoplay ----------------

def _npc_place_value(g, idx, color, count, slot):
    p = g["players"][idx]
    fit = _fit(p, slot, color)
    placed = min(fit, count)
    broken = count - placed
    value = placed * 1.3 - broken * 1.7
    strip = p["strips"][slot]
    filled = sum(1 for pane in strip["panes"] if pane is not None)
    if filled + placed == 5:
        rc = g["round_colors"][g["round"] - 1]
        panes = [pane for pane in strip["panes"] if pane] + [color] * placed
        value += 3 + sum(1 for pane in panes if pane == rc)
        value += WINDOW_VALUES[slot] + sum(
            WINDOW_VALUES[j] for j in range(slot + 1, 8)
            if any(w is not None for w in p["windows"][j]))
    else:
        value += filled * 0.25  # finishing started strips beats new ones
    # Moving the glazier far right costs future reach.
    value -= max(0, slot - p["glazier"]) * 0.35
    if slot == 7:
        value -= 0.6
    return value


def _npc_best_place(g, idx, color, count):
    p = g["players"][idx]
    slots = [s for s in range(p["glazier"], 8) if p["strips"][s] is not None]
    if not slots:
        return -1, -99
    any_fit = any(_fit(p, s, color) for s in slots)
    if any_fit:
        slots = [s for s in slots if _fit(p, s, color)]
    best = max(slots, key=lambda s: _npc_place_value(g, idx, color, count, s))
    return best, _npc_place_value(g, idx, color, count, best)


def _npc_turn(g, idx, rng, on_step=None):
    p = g["players"][idx]
    pend = g.get("pending")
    if pend and pend["stage"] == "keep":
        # Side B: keep the colour most present on windows; else any.
        opts = pending_options(g)
        if g["side"] == "b":
            counts = {c: sum(1 for w in p["windows"] for x in w if x == c)
                      for c in COLORS}
            opts.sort(key=lambda o: counts[o["color"]], reverse=True)
        return apply_action(g, idx, opts[0]["id"], on_step=on_step) is None
    if pend:
        slot, _ = _npc_best_place(g, idx, pend["color"], pend["count"])
        return apply_action(g, idx, f"place:{slot}",
                            on_step=on_step) is None
    candidates = []
    for opt in pending_options(g):
        if opt["kind"] == "reset":
            # Reset is worth it when the glazier is far right and the
            # left strips are hungry.
            left_hunger = sum(1 for s in range(opt["slot"], p["glazier"])
                              if p["strips"][s] is not None)
            candidates.append((left_hunger * 0.9 - 1.2, opt))
        elif opt["kind"] == "take":
            _, value = _npc_best_place(g, idx, opt["color"], opt["count"])
            if opt["source"] == "center" and g["marker_center"]:
                value -= 1.4  # starting tile + broken step
            candidates.append((value + rng.random() * 0.05, opt))
    candidates.sort(key=lambda c: c[0], reverse=True)
    for _value, opt in candidates:
        if apply_action(g, idx, opt["id"], on_step=on_step) is None:
            return True
    return False


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "draft":
        idx = g["current"]
        if not (0 <= idx < len(g["players"])) or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 2000:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)
        # One NPC turn may span take -> place -> keep stages.
        before = (g["current"], g["phase"])
        steps = 0
        while g["phase"] == "draft" and g["current"] == idx and steps < 4:
            if not _npc_turn(g, idx, rng, on_step=on_step):
                return g
            steps += 1
            if on_step is not None:
                on_step(g)
        if (g["current"], g["phase"]) == before and steps == 0:
            break
    return g
