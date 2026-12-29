"""The Crew: The Quest for Planet Nine engine (FB-0310).

Pure, serialisable-dict engine for The Crew (Thomas Sing, Kosmos
2019), following the Board Game Arena implementation Annalisa linked
(table 966413368; art in sources/thecrew/bga/, release 260708-1533).
Note: the rulebook PDF Annalisa attached (FB-0326,
assets/thecrew/rulebook.pdf) is the successor game, Mission Deep
Sea; the shared core rules are the same, but missions/tasks here are
Planet Nine's, as on BGA.

40 cards: 4 suits (blue/green/pink/yellow, BGA sheet row order)
1-9 plus 4 rockets (trump) 1-4.  Card id = suit*9 + (value-1) for
colour cards (0-35), rockets are 36-39 (value id-35).  Task cards
use the colour card ids.  The rocket-4 holder is commander, picks a
task first (then clockwise) and leads the first trick.  Follow suit
if able (rockets are their own suit); highest rocket, else highest
of the led suit, wins.  A task is done when its owner wins the
trick containing that card, respecting order tokens (1-5 absolute,
> >> >>> >>>> relative chain, Omega = last); won by anyone else, or
out of order, the mission fails at once.

Communication: once per mission, before a trick (never during),
show a colour card that is your highest / lowest / only card of its
suit; the token position says which (dead-zone missions: token in
the middle, so nobody knows which).  Distress signal: once per
mission, before the first trick, everyone passes one non-rocket
card to a neighbour (same direction).

Missions 1-15 of the logbook are implemented with their task
counts, order tokens and special rules (sick player, dead zone, a
1 must win a trick, commander appoints a non-communicator, draw
from the right after trick 1, every rocket must win a trick).
Failing a mission offers a retry (attempts counted); succeeding
advances to the next; mission 15 ends the campaign.  The lobby can
pick a starting mission.  Simplifications vs the logbook: mission
5/11 appointments are made by the commander without the
good/bad / yes/no questioning round, and missions 16-50 are not
included yet.

2 players: JARVIS, the dummy third crew member - 7 face-down cards
with 7 face-up on top, rocket 4 set aside then shuffled into the
rest (13 cards each).  The commander chooses JARVIS's tasks and
plays JARVIS's face-up cards (must follow suit if a face-up card
can); a face-down card flips up after the trick in which the card
above it was played.  JARVIS cannot communicate and does not take
part in the distress pass (the two humans swap).

Mission Deep Sea mode (FB-0326, Annalisa: "add Deep Sea as a mode
alongside Planet Nine"): lobby toggle mode_planetnine /
mode_deepsea, state field mode (default "planetnine").  Rules per
assets/thecrew/rulebook.pdf (the Deep Sea rulebook): submarine
cards are the trump suit, the submarine-4 holder is captain, picks
a task first (clockwise; passing only if there are fewer tasks
than crew, and all tasks must be assigned after one round) and
leads the first trick.  Task cards are drawn from a 96-card deck
until their difficulties (the value for the crew size; 2 players
use the 3-crew value, the dummy is Tonoja) sum EXACTLY to the
mission difficulty, skipping cards that would overshoot.
Communication is the sonar token: once per mission, before a
trick, on a colour card that is your highest (token at the top) /
only (middle) / lowest (bottom) of its suit; never a submarine.
Distress signal as in Planet Nine (pass a non-submarine card,
same direction; it stays available every attempt of the mission
and adds 1 to the attempt count in the logbook).  Logbook
missions 1-32 with their difficulties and symbols (currents,
rapture of the deep, unfamiliar terrain, free selection,
real-time missions played without a timer under their printed
fallback restriction, one/two volunteers, no-task missions).
Simplifications: the task deck is generated from the task types
described on rulebook pp.16-18 with plausible difficulties (the
real 96 cards' exact texts/difficulties are not in the rulebook
and BGA's thecrewdeepsea client assets were not fetchable without
a table, so task cards are rendered as text); volunteer /
one-takes-all missions are appointed by the captain instead of
the yes/no questioning round; free selection still picks
clockwise (discuss in chat); prediction tasks are open, not
secret; in rapture missions a player may communicate again only
once their shown card has been played; impossible task
combinations are not auto-replaced (feasibility, p.13, is left
to the crew, as is retrying with the same tasks - retry draws
new ones).
"""
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 5
SUITS = ("blue", "green", "pink", "yellow")
SUIT_EMOJI = {"blue": "🔵", "green": "🟢", "pink": "🩷",
              "yellow": "🟡", "rocket": "🚀"}
ROCKET4 = 39
JARVIS_ID = -9001

# Logbook missions 1-15: tasks = task-card count, tokens = order
# tokens placed on the first tasks in order, plus special flags.
MISSIONS = {
    1: {"tasks": 1},
    2: {"tasks": 2},
    3: {"tasks": 2, "tokens": ["1", "2"]},
    4: {"tasks": 3},
    5: {"tasks": 0, "special": "sick"},
    6: {"tasks": 3, "tokens": [">", ">>"], "dead_zone": True},
    7: {"tasks": 3, "tokens": ["omega"]},
    8: {"tasks": 3, "tokens": ["1", "2", "3"]},
    9: {"tasks": 0, "special": "one_wins"},
    10: {"tasks": 4},
    11: {"tasks": 4, "tokens": ["1"], "special": "no_comm_pick"},
    12: {"tasks": 4, "tokens": ["omega"], "special": "draw_right"},
    13: {"tasks": 0, "special": "rockets_win"},
    14: {"tasks": 4, "tokens": [">", ">>", ">>>"],
         "dead_zone": True},
    15: {"tasks": 4, "tokens": ["1", "2", "3", "4"]},
}
MAX_MISSION = max(MISSIONS)
TOKEN_LABEL = {"omega": "Ω last", ">": ">", ">>": ">>",
               ">>>": ">>>", ">>>>": ">>>>"}
MISSION_TEXT = {
    1: "1 task.", 2: "2 tasks.",
    3: "2 tasks, in order 1 then 2.", 4: "3 tasks.",
    5: "The commander chooses who is sick: the sick crew member "
       "must not win a single trick.",
    6: "3 tasks (> before >>). Dead zone: communication token "
       "always in the middle.",
    7: "3 tasks; the Ω task must be completed last.",
    8: "3 tasks, in order 1, 2, 3.",
    9: "A 1-value card must win a trick.", 10: "4 tasks.",
    11: "4 tasks (one marked 1). The commander appoints a crew "
        "member who may not communicate.",
    12: "4 tasks (Ω last). After the 1st trick, everyone draws a "
        "random card from the player to their right.",
    13: "Win a trick with each of the 4 rocket cards.",
    14: "4 tasks (> before >> before >>>). Dead zone.",
    15: "4 tasks, in order 1, 2, 3, 4.",
}

# ------------------------------------------------------- Mission Deep Sea
# Logbook missions 1-32 (FB-0326).  difficulty = total task
# difficulty to draw (same for 3/4/5 crew; the task cards carry
# the per-crew-size values), None = no task cards.  comm:
# currents / rapture / unfamiliar / none (default normal sonar).
# assign: one = one crew member takes all tasks (captain appoints),
# captain_highest = captain's first pick must be the hardest task,
# captain_skipped = captain takes no tasks, free = free selection
# (still clockwise here).  special = no-task mission condition.
DS_MISSIONS = {
    1: {"difficulty": 1},
    2: {"difficulty": 2},
    3: {"difficulty": 3},
    4: {"difficulty": 4},
    5: {"difficulty": 5},
    6: {"difficulty": 5, "assign": "one"},
    7: {"difficulty": 6},
    8: {"difficulty": None, "special": "nines"},
    9: {"difficulty": 7, "comm": "currents"},
    10: {"difficulty": 4, "assign": "one", "comm_first_only": True},
    11: {"difficulty": 8, "comm": "rapture"},
    12: {"difficulty": None, "special": "no_pink_sub_lead"},
    13: {"difficulty": 5, "assign": "one", "comm_first_only": True},
    14: {"difficulty": 6, "assign": "one", "comm": "currents"},
    15: {"difficulty": 6, "assign": "one", "comm": "rapture"},
    16: {"difficulty": 6, "assign": "one", "comm": "none"},
    17: {"difficulty": 9, "assign": "free"},
    18: {"difficulty": 9},
    19: {"difficulty": 9, "assign": "captain_highest"},
    20: {"difficulty": 10, "comm": "unfamiliar"},
    21: {"difficulty": None, "special": "ones",
         "comm": "unfamiliar"},
    22: {"difficulty": 11, "comm": "unfamiliar"},
    23: {"difficulty": None, "special": "first_winner_leads",
         "comm": "unfamiliar", "comm_from_trick": 2},
    24: {"difficulty": 12, "comm": "unfamiliar"},
    25: {"difficulty": 12, "comm": "unfamiliar",
         "assign": "captain_skipped"},
    26: {"difficulty": 12, "comm": "unfamiliar", "assign": "free"},
    27: {"difficulty": None, "special": "yellow5_last",
         "comm": "unfamiliar"},
    28: {"difficulty": 14, "assign": "free"},
    29: {"difficulty": 15, "assign": "free"},
    30: {"difficulty": 16, "assign": "free"},
    31: {"difficulty": 17, "assign": "free"},
    32: {"difficulty": None, "special": "fixed_tasks"},
}
DS_MAX_MISSION = max(DS_MISSIONS)
DS_MISSION_TEXT = {
    1: "Draw tasks totalling difficulty 1.",
    2: "Draw tasks totalling difficulty 2.",
    3: "Draw tasks totalling difficulty 3.",
    4: "Draw tasks totalling difficulty 4.",
    5: "Draw tasks totalling difficulty 5.",
    6: "Difficulty 5 — one crew member takes all the tasks.",
    7: "Draw tasks totalling difficulty 6.",
    8: "No tasks: nobody may ever have won two more 9s than "
       "anyone else.",
    9: "Difficulty 7. Currents: show the card, but no sonar token "
       "on it.",
    10: "Difficulty 4 — the captain takes all tasks or hands them "
        "to one crew member; if handed over, all communication "
        "before the first trick.",
    11: "Difficulty 8. Rapture of the deep: shared sonar tokens "
        "(crew − 2), usable by anyone.",
    12: "No tasks: no trick may be led with pink or a submarine.",
    13: "Difficulty 5 — the captain takes all tasks or hands them "
        "to one crew member; if handed over, all communication "
        "before the first trick.",
    14: "Difficulty 6, one volunteer takes all tasks (real-time "
        "mission, played without a timer: currents instead).",
    15: "Difficulty 6, one volunteer takes all tasks (real-time "
        "mission, played without a timer: rapture instead).",
    16: "Difficulty 6, one volunteer takes all tasks (real-time "
        "mission, played without a timer: no communication).",
    17: "Difficulty 9, free selection of tasks.",
    18: "Draw tasks totalling difficulty 9.",
    19: "Difficulty 9 — the captain's first pick must be the "
        "task with the highest difficulty.",
    20: "Difficulty 10. Unfamiliar terrain: a random colour card "
        "sets the communication rule.",
    21: "No tasks, unfamiliar terrain: nobody may ever have won "
        "two more 1s than anyone else.",
    22: "Difficulty 11, unfamiliar terrain.",
    23: "No tasks, unfamiliar terrain: whoever wins the first "
        "trick must always have won more tricks than everyone "
        "else; no communication until before the second trick.",
    24: "Difficulty 12, unfamiliar terrain.",
    25: "Difficulty 12, unfamiliar terrain — the captain is "
        "skipped in task selection and gets no tasks.",
    26: "Difficulty 12, unfamiliar terrain (real-time mission "
        "without a timer: two volunteers split the tasks).",
    27: "No tasks, unfamiliar terrain: the yellow 5 must be the "
        "last card played in the final trick.",
    28: "Difficulty 14, free selection of tasks.",
    29: "Difficulty 15, free selection of tasks.",
    30: "Difficulty 16, free selection of tasks.",
    31: "Difficulty 17, free selection of tasks.",
    32: "Four fixed tasks: win 0 tricks; win exactly 3 tricks in "
        "a row; win 2 tricks in a row; win the first and last "
        "trick.",
}
# Mission 32's fixed task cards (no difficulty draw).
DS_FIXED_TASKS = [
    ("tricks_exactly", {"n": 0}, "I will win 0 tricks"),
    ("tricks_in_row", {"n": 3, "exact_total": True},
     "I will win exactly 3 tricks, in a row"),
    ("tricks_in_row", {"n": 2}, "I will win 2 tricks in a row"),
    ("first_and_last", {}, "I will win the first and last trick"),
]


def _ds_task(kind, text, diff, **params):
    """One task-card template.  diff is the 3-crew difficulty;
    4/5-crew values step up for harder tasks (the real cards
    print three values, e.g. 2/3/5)."""
    diffs = [diff, diff + (1 if diff >= 3 else 0),
             diff + (2 if diff >= 4 else 1 if diff >= 2 else 0)]
    return {"kind": kind, "text": text, "diffs": diffs,
            "params": params}


def _build_ds_deck():
    """96 task cards generated from the task types on rulebook
    pp.16-18 (see module docstring for the simplification)."""
    deck = []
    S = SUITS
    # Win specific colour cards (low cards are harder to win).
    for suit in S:
        for value, diff in ((1, 3), (3, 2), (5, 2), (7, 1), (9, 1)):
            deck.append(_ds_task(
                "win_card",
                f"I will win the {suit} {value}", diff,
                card=S.index(suit) * 9 + value - 1))
    # Win several specified cards / a submarine card.
    deck.append(_ds_task("win_cards",
                         "I will win the blue 4 and the green 4", 3,
                         cards=[3, 12]))
    deck.append(_ds_task("win_cards",
                         "I will win the blue 2 and submarine 2", 3,
                         cards=[1, 37]))
    deck.append(_ds_task("win_card", "I will win submarine 1", 2,
                         card=36))
    deck.append(_ds_task("win_card", "I will win submarine 3", 2,
                         card=38))
    # Win at least / exactly N cards of a value or suit.
    for value, n, diff in ((7, 2, 2), (5, 2, 2), (9, 2, 2),
                           (1, 2, 3), (3, 3, 3)):
        deck.append(_ds_task(
            "value_count_at_least",
            f"I will win at least {n} cards of value {value}",
            diff, value=value, n=n))
    for value, n, diff in ((9, 1, 2), (8, 2, 3)):
        deck.append(_ds_task(
            "value_count_exactly",
            f"I will win exactly {n} card(s) of value {value}",
            diff, value=value, n=n))
    for suit in S:
        deck.append(_ds_task(
            "suit_count_at_least",
            f"I will win at least 4 {suit} cards", 2, suit=suit, n=4))
    deck.append(_ds_task("suit_count_at_least",
                         "I will win at least 2 submarine cards", 3,
                         suit="rocket", n=2))
    # Win a trick using a card.
    for value, diff in ((2, 3), (5, 2), (6, 2), (9, 1)):
        deck.append(_ds_task(
            "win_with_value",
            f"I will win a trick using a {value}", diff,
            value=value))
    deck.append(_ds_task("win_with_sub",
                         "I will win a trick using a submarine", 1))
    deck.append(_ds_task("win_with_value",
                         "I will win the yellow 7 with a 5", 4,
                         value=5, card=33))
    # Win no cards of a value / suit.
    for value, diff in ((9, 2), (8, 1), (1, 1), (5, 1)):
        deck.append(_ds_task("win_no_value",
                             f"I will win no {value}s", diff,
                             value=value))
    for suit in S:
        deck.append(_ds_task("win_no_suit",
                             f"I will win no {suit} cards", 3,
                             suit=suit))
    deck.append(_ds_task("win_no_suit",
                         "I will win no submarine cards", 2,
                         suit="rocket"))
    # Which tricks / how many tricks.
    deck.append(_ds_task("tricks_exactly", "I will win 0 tricks",
                         2, n=0))
    deck.append(_ds_task("tricks_exactly",
                         "I will win exactly 1 trick", 2, n=1))
    deck.append(_ds_task("tricks_exactly",
                         "I will win exactly 2 tricks", 2, n=2))
    deck.append(_ds_task("tricks_at_least",
                         "I will win at least 3 tricks", 1, n=3))
    deck.append(_ds_task("tricks_at_least",
                         "I will win at least 4 tricks", 2, n=4))
    deck.append(_ds_task("tricks_in_row",
                         "I will win 2 tricks in a row", 1, n=2))
    deck.append(_ds_task("tricks_in_row",
                         "I will win 3 tricks in a row", 3, n=3))
    deck.append(_ds_task("first_trick",
                         "I will win the first trick", 1))
    deck.append(_ds_task("first_n_tricks",
                         "I will win the first 2 tricks", 3, n=2))
    deck.append(_ds_task("last_trick",
                         "I will win the last trick", 2))
    deck.append(_ds_task("first_and_last",
                         "I will win the first and last trick", 4))
    deck.append(_ds_task("only_first",
                         "I will win only the first trick", 3))
    deck.append(_ds_task("none_first_n",
                         "I will win none of the first 3 tricks", 1,
                         n=3))
    deck.append(_ds_task("none_first_n",
                         "I will win none of the first 5 tricks", 2,
                         n=5))
    # Trick comparisons.
    deck.append(_ds_task("more_tricks_than_anyone",
                         "I will win more tricks than anyone else",
                         3))
    deck.append(_ds_task("fewer_tricks_than_anyone",
                         "I will win fewer tricks than anyone else",
                         2))
    deck.append(_ds_task("more_tricks_than_captain",
                         "I will win more tricks than the captain",
                         3))
    deck.append(_ds_task("fewer_tricks_than_captain",
                         "I will win fewer tricks than the captain",
                         2))
    # Trick contents (no submarines allowed in the trick).
    deck.append(_ds_task("trick_total_lt",
                         "I will win a trick with a total value "
                         "less than 16 (no submarines)", 2, total=16))
    deck.append(_ds_task("trick_total_lt",
                         "I will win a trick with a total value "
                         "less than 12 (no submarines)", 3, total=12))
    deck.append(_ds_task("trick_total_gt",
                         "I will win a trick with a total value "
                         "greater than 20 (no submarines)", 2,
                         total=20))
    deck.append(_ds_task("trick_all_lt",
                         "I will win a trick whose cards are all "
                         "less than 5 (no submarines)", 3, value=5))
    deck.append(_ds_task("trick_all_gt",
                         "I will win a trick whose cards are all "
                         "greater than 5 (no submarines)", 2, value=5))
    deck.append(_ds_task("trick_even",
                         "I will win a trick containing just "
                         "even-numbered cards (no submarines)", 3))
    deck.append(_ds_task("trick_odd",
                         "I will win a trick containing just "
                         "odd-numbered cards (no submarines)", 3))
    # Colour balance in won cards.
    for a, b in (("pink", "blue"), ("pink", "yellow"),
                 ("green", "yellow")):
        deck.append(_ds_task(
            "equal_suits_total",
            f"I will win as many {a} cards as {b} cards "
            f"(at least 1 of each)", 3, suits=[a, b]))
    deck.append(_ds_task(
        "equal_suits_trick",
        "I will win a trick with as many pink cards as green "
        "cards (at least 1 of each)", 3, suits=["pink", "green"]))
    for a, b in (("yellow", "blue"), ("green", "pink"),
                 ("blue", "yellow")):
        deck.append(_ds_task(
            "more_suit_than",
            f"I will win more {a} cards than {b} cards", 2,
            suits=[a, b]))
    for suit in S:
        deck.append(_ds_task(
            "all_of_suit",
            f"I will win all the cards of at least one colour "
            f"({suit})", 5, suit=suit))
    deck.append(_ds_task("one_each_suit",
                         "I will win at least one card of each "
                         "colour", 2))
    # Opening restrictions.
    for suit in S:
        deck.append(_ds_task("no_open",
                             f"I will not open a trick with {suit}",
                             1, suits=[suit]))
    deck.append(_ds_task("no_open",
                         "I will not open a trick with blue or "
                         "green", 2, suits=["blue", "green"]))
    deck.append(_ds_task("no_open",
                         "I will not open a trick with pink or "
                         "yellow", 2, suits=["pink", "yellow"]))
    # Prediction (open; the secret variant is not modelled).
    deck.append(_ds_task("prediction",
                         "I will predict exactly how many tricks "
                         "I win (say it out loud)", 2))
    deck.append(_ds_task("prediction",
                         "I will predict exactly how many tricks "
                         "I win (say it out loud)", 3))
    for i, t in enumerate(deck):
        t["id"] = i
    return deck


DS_TASKS = _build_ds_deck()


def _is_ds(g):
    return g.get("mode") == "deepsea"


def _max_mission(g):
    return DS_MAX_MISSION if _is_ds(g) else MAX_MISSION


def _mission_text(g):
    if _is_ds(g):
        return DS_MISSION_TEXT[g["mission"]]
    return MISSION_TEXT[g["mission"]]


def _ds_draw_tasks(target, crew, rng):
    """Draw task cards until their difficulties (for this crew
    size) sum exactly to target, skipping cards that would
    overshoot (rulebook p.8)."""
    idx = min(max(crew, 3), 5) - 3
    for _attempt in range(200):
        deck = list(DS_TASKS)
        rng.shuffle(deck)
        drawn, total = [], 0
        for t in deck:
            d = t["diffs"][idx]
            if total + d <= target:
                drawn.append({"id": t["id"], "kind": t["kind"],
                              "text": t["text"],
                              "params": dict(t["params"]),
                              "difficulty": d, "diffs": list(t["diffs"]),
                              "card": None, "token": None,
                              "done": False, "progress": False})
                total += d
                if total == target:
                    return drawn
    raise AssertionError("could not draw Deep Sea tasks")


def suit_of(card):
    return "rocket" if card >= 36 else SUITS[card // 9]


def value_of(card):
    return card - 35 if card >= 36 else card % 9 + 1


def card_label(card):
    return f"{SUIT_EMOJI[suit_of(card)]} {suit_of(card)} " \
           f"{value_of(card)}"


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [],
            "tasks": [], "comm": None, "comm_used": False,
            "tricks_won": 0, "won": [], "won_tricks": [],
            "led": []}


def _jarvis():
    p = new_player(JARVIS_ID, "🤖 JARVIS")
    p["jarvis"] = True
    p["slots"] = []  # [[face_up, face_down], ...]
    return p


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "mode": "planetnine",
            "phase": "lobby", "step": "lobby",
            "players": [new_player(creator_id, creator_name)],
            "mission": 1, "attempts": 0, "commander": 0,
            "leader": 0, "current": 0, "trick": [],
            "last_trick": [], "last_winner": None,
            "unassigned": [], "trick_no": 0, "played": [],
            "distress_used": False, "distress": None,
            "distress_ever": False,
            "sick": None, "no_comm": None, "ones_won": 0,
            "rockets_won": [], "result": None,
            "difficulty": None, "comm_mode": "normal",
            "sonar_pool": None, "total_tricks": 0,
            "ds_special": None, "ds_pick_turns": 0,
            "ds_pass_allowed": False, "trick_history": [],
            "winners": [], "winner": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def _hand(g, idx):
    p = g["players"][idx]
    if p.get("jarvis"):
        return [up for up, _ in p["slots"] if up is not None]
    return p["hand"]


def _sort_hand(hand):
    return sorted(hand, key=lambda c: (suit_of(c) == "rocket",
                                       SUITS.index(suit_of(c))
                                       if c < 36 else 9,
                                       value_of(c)))


def _deal_mission(g, rng):
    """Deal hands + task cards for g['mission']; sets commander."""
    ds = _is_ds(g)
    spec = DS_MISSIONS[g["mission"]] if ds else MISSIONS[g["mission"]]
    seats = [p for p in g["players"] if not p.get("jarvis")]
    g["players"] = [p for p in g["players"] if not p.get("jarvis")]
    for p in g["players"]:
        p.update(hand=[], tasks=[], comm=None, comm_used=False,
                 tricks_won=0, won=[], won_tricks=[], led=[])
    deck = list(range(40))
    rng.shuffle(deck)
    if len(seats) == 2:
        deck.remove(ROCKET4)
        jarvis = _jarvis()
        if ds:
            jarvis["name"] = "🤖 Tonoja"
        down, up = deck[:7], deck[7:14]
        jarvis["slots"] = [[up[i], down[i]] for i in range(7)]
        rest = deck[14:] + [ROCKET4]
        rng.shuffle(rest)
        g["players"][0]["hand"] = _sort_hand(rest[:13])
        g["players"][1]["hand"] = _sort_hand(rest[13:])
        g["players"].append(jarvis)
    else:
        n = len(seats)
        for i, p in enumerate(g["players"]):
            p["hand"] = _sort_hand(deck[i::n])
    g["commander"] = next(
        i for i in range(len(g["players"]))
        if ROCKET4 in _hand(g, i))
    crew = len(g["players"])  # incl. JARVIS/Tonoja (2p uses 3)
    g["total_tricks"] = min(len(_hand(g, i)) for i in range(crew))
    if ds:
        g["difficulty"] = spec.get("difficulty")
        if spec.get("special") == "fixed_tasks":
            g["unassigned"] = [
                {"id": 1000 + i, "kind": kind, "text": text,
                 "params": dict(params), "difficulty": 0,
                 "diffs": [0, 0, 0], "card": None, "token": None,
                 "done": False, "progress": False}
                for i, (kind, params, text)
                in enumerate(DS_FIXED_TASKS)]
        elif g["difficulty"]:
            g["unassigned"] = _ds_draw_tasks(
                g["difficulty"], crew, rng)
        else:
            g["unassigned"] = []
        g["ds_special"] = spec.get("special")
        comm = spec.get("comm", "normal")
        if comm == "unfamiliar":
            # Draw a random colour card: 1-3 normal, 4-6 currents,
            # 7-9 rapture (rulebook p.19); card goes back in.
            v = rng.randint(1, 9)
            comm = ("normal" if v <= 3 else
                    "currents" if v <= 6 else "rapture")
            g["_ds_terrain"] = v
        else:
            g["_ds_terrain"] = None
        g["comm_mode"] = comm
        g["sonar_pool"] = (max(crew - 2, 0)
                           if comm == "rapture" else None)
        g["ds_pick_turns"] = 0
        g["ds_pass_allowed"] = 0 < len(g["unassigned"]) < crew
    else:
        g["difficulty"] = None
        g["ds_special"] = None
        g["comm_mode"] = "normal"
        g["sonar_pool"] = None
        tasks = list(range(36))
        rng.shuffle(tasks)
        tokens = spec.get("tokens", [])
        g["unassigned"] = [
            {"card": tasks[i],
             "token": tokens[i] if i < len(tokens) else None,
             "done": False}
            for i in range(spec["tasks"])]
    g["leader"] = g["commander"]
    g["current"] = g["commander"]
    g["trick"] = []
    g["last_trick"] = []
    g["last_winner"] = None
    g["trick_no"] = 0
    g["played"] = []
    g["distress_used"] = False
    g["distress"] = None
    g["sick"] = None
    g["no_comm"] = None
    g["ones_won"] = 0
    g["rockets_won"] = []
    g["result"] = None
    g["trick_history"] = []
    if not ds and spec.get("special") in ("sick", "no_comm_pick"):
        g["step"] = "appoint"
    elif ds and spec.get("assign") == "one" and g["unassigned"]:
        g["step"] = "assign_all"
    elif g["unassigned"]:
        g["step"] = "tasks"
        if ds and spec.get("assign") == "captain_skipped":
            g["current"] = (g["commander"] + 1) % crew
    else:
        g["step"] = "trick"
    if ds:
        extra = ""
        if g["difficulty"]:
            extra = (f" Tasks totalling difficulty "
                     f"{g['difficulty']} drawn: "
                     + "; ".join(
                         f"{t['text']} (difficulty "
                         f"{t['difficulty']})"
                         for t in g["unassigned"]) + ".")
        if spec.get("comm") == "unfamiliar":
            extra += (f" Unfamiliar terrain: drew a "
                      f"{g['_ds_terrain']} — communication is "
                      f"{g['comm_mode']}.")
        _event(g, f"🌊 Deep Sea mission {g['mission']} "
                  f"(attempt {g['attempts'] + 1}): "
                  f"{DS_MISSION_TEXT[g['mission']]}{extra} "
                  f"{g['players'][g['commander']]['name']} is "
                  f"captain (submarine 4).")
    else:
        _event(g, f"🚀 Mission {g['mission']} "
                  f"(attempt {g['attempts'] + 1}): "
                  f"{MISSION_TEXT[g['mission']]} "
                  f"{g['players'][g['commander']]['name']} is "
                  f"commander (rocket 4).")


def start_game(g, rng=None):
    n = len([p for p in g["players"] if not p.get("jarvis")])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "The Crew needs 2-5 players."
    g["attempts"] = 0
    g["distress_ever"] = False
    g["phase"] = "play"
    g["winners"] = []
    g["winner"] = None
    _deal_mission(g, rng or random)
    return None


def actor_index(g):
    """Seat that must act now (JARVIS's seat on JARVIS's turn; the
    commander decides for JARVIS - see apply_action)."""
    if g["phase"] != "play":
        return None
    return g["current"]


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def _legal_cards(g, idx):
    hand = _hand(g, idx)
    if not g["trick"]:
        return list(hand)
    led = suit_of(g["trick"][0]["card"])
    follow = [c for c in hand if suit_of(c) == led]
    return follow or list(hand)


def comm_options(g, idx):
    """Cards player idx may communicate now: [{card, kind}].
    Only before a trick, once per mission, colour cards that are
    highest/lowest/only of their suit."""
    p = g["players"][idx]
    if (g["phase"] != "play" or g["step"] != "trick" or g["trick"]
            or p.get("jarvis") or g.get("no_comm") == idx):
        return []
    if _is_ds(g):
        spec = DS_MISSIONS[g["mission"]]
        if g.get("comm_mode") == "none":
            return []
        if spec.get("comm_from_trick") and \
                g["trick_no"] + 1 < spec["comm_from_trick"]:
            return []
        if spec.get("comm_first_only") and g["trick_no"] and \
                g.get("_ds_comm_first_only"):
            return []
        if g.get("comm_mode") == "rapture":
            # Shared sonar tokens: anyone may communicate while
            # tokens remain (again, once their shown card is
            # played).
            if not g.get("sonar_pool") or p.get("comm"):
                return []
        elif p["comm_used"]:
            return []
    elif p["comm_used"]:
        return []
    hand = p["hand"]
    opts = []
    for suit in SUITS:
        cards = sorted(c for c in hand if suit_of(c) == suit)
        if not cards:
            continue
        if len(cards) == 1:
            opts.append({"card": cards[0], "kind": "only"})
        else:
            opts.append({"card": cards[0], "kind": "lowest"})
            opts.append({"card": cards[-1], "kind": "highest"})
    return opts


def _ds_can_pass(g):
    """Passing on a task is allowed only when there were fewer
    tasks than crew, and only while the remaining tasks can
    still all be assigned within the first selection round."""
    crew = len(g["players"])
    return bool(g.get("ds_pass_allowed")
                and len(g["unassigned"])
                <= crew - g.get("ds_pick_turns", 0) - 1)


def pending_options(g):
    opts = []
    if g["phase"] == "lobby":
        # Mode toggle (FB-0326); mission picks stay mission<N>.
        return [
            {"id": "mode_planetnine", "enabled": True,
             "label": ("✅ " if not _is_ds(g) else "")
                      + "🚀 Planet Nine"},
            {"id": "mode_deepsea", "enabled": True,
             "label": ("✅ " if _is_ds(g) else "")
                      + "🌊 Mission Deep Sea"},
        ]
    idx = actor_index(g)
    if idx is None:
        return opts
    p = g["players"][idx]
    if g["step"] == "appoint":
        special = MISSIONS[g["mission"]].get("special")
        what = ("is sick (must win no trick)" if special == "sick"
                else "may not communicate")
        for i, pl in enumerate(g["players"]):
            if pl.get("jarvis"):
                continue
            opts.append({"id": f"appoint{i}", "enabled": True,
                         "label": f"🫵 {pl['name']} {what}"})
    elif g["step"] == "assign_all":
        for i, pl in enumerate(g["players"]):
            opts.append({"id": f"appoint{i}", "enabled": True,
                         "label": f"🫵 {pl['name']} takes all "
                                  f"the tasks"})
    elif g["step"] == "predict":
        for n in range(g.get("total_tricks", 13) + 1):
            opts.append({"id": f"predict{n}", "enabled": True,
                         "label": f"🔮 {p['name']} predicts "
                                  f"{n} trick(s)"})
    elif g["step"] == "tasks":
        if _is_ds(g):
            spec = DS_MISSIONS[g["mission"]]
            hardest = max((t["difficulty"]
                           for t in g["unassigned"]), default=0)
            for t in g["unassigned"]:
                ok = not (
                    spec.get("assign") == "captain_highest"
                    and idx == g["commander"]
                    and not any(x.get("tasks")
                                for x in g["players"])
                    and t["difficulty"] < hardest)
                opts.append({
                    "id": f"dstask{t['id']}", "enabled": ok,
                    "label": f"🎯 {p['name']}: {t['text']} "
                             f"(difficulty {t['difficulty']})"})
            if _ds_can_pass(g):
                opts.append({"id": "taskpass", "enabled": True,
                             "label": f"⏭️ {p['name']} passes"})
        else:
            for t in g["unassigned"]:
                tok = (f" [{TOKEN_LABEL.get(t['token'], t['token'])}]"
                       if t["token"] else "")
                opts.append({
                    "id": f"task{t['card']}", "enabled": True,
                    "label": f"🎯 {p['name']} takes "
                             f"{card_label(t['card'])}{tok}"})
    elif g["step"] == "distress":
        for c in _hand(g, idx):
            if c < 36:
                opts.append({"id": f"pass{c}", "enabled": True,
                             "label": f"🆘 Pass {card_label(c)}"})
    elif g["step"] == "trick":
        legal = set(_legal_cards(g, idx))
        for c in _sort_hand(_hand(g, idx)):
            opts.append({"id": f"play{c}", "enabled": c in legal,
                         "label": f"🃏 Play {card_label(c)}"})
        if not g["trick"] and g["trick_no"] == 0 \
                and not g["distress_used"]:
            opts.append({"id": "distress_left", "enabled": True,
                         "label": "🆘 Distress: pass a card left"})
            opts.append({"id": "distress_right", "enabled": True,
                         "label": "🆘 Distress: pass a card right"})
    elif g["step"] == "mission_end":
        if g["result"] and g["result"]["success"]:
            opts.append({"id": "next", "enabled": True,
                         "label": f"➡️ Mission {g['mission'] + 1}"})
        else:
            opts.append({"id": "retry", "enabled": True,
                         "label": f"🔁 Retry mission "
                                  f"{g['mission']}"})
    return opts


def _task_owner(g, card):
    if card is None:
        return None, None
    for i, p in enumerate(g["players"]):
        for t in p["tasks"]:
            if t.get("card") == card:
                return i, t
    return None, None


def _order_ok(g, task, completing):
    """May `task` complete now, given the set of tasks completing in
    this same trick?"""
    tok = task["token"]
    if tok is None:
        return True
    all_tasks = [t for p in g["players"] for t in p["tasks"]]
    if tok == "omega":
        return all(t["done"] or t in completing
                   for t in all_tasks if t is not task)
    if tok.isdigit():
        return all(t["done"] or t in completing
                   for t in all_tasks
                   if t["token"] and t["token"].isdigit()
                   and int(t["token"]) < int(tok))
    # Relative chain: > before >> before >>> ...
    return all(t["done"] or t in completing
               for t in all_tasks
               if t["token"] and set(t["token"]) == {">"}
               and len(t["token"]) < len(tok))


def _mission_end(g, success, reason):
    g["result"] = {"success": success, "reason": reason}
    if success and g["mission"] >= _max_mission(g):
        g["phase"] = "game_end"
        g["step"] = "game_end"
        g["winners"] = [p["name"] for p in g["players"]
                        if not p.get("jarvis")]
        g["winner"] = None
        _event(g, f"🏆 {reason} Campaign complete - "
                  + ("Mu found!" if _is_ds(g)
                     else "Planet Nine found!"))
        return
    g["step"] = "mission_end"
    g["current"] = g["commander"]
    _event(g, ("✅ " if success else "💥 ") + reason)


def _ds_task_status(g, owner, task, final=False):
    """'done' (met and can no longer fail), 'failed' or 'pending'
    for a Deep Sea task.  final=True at the last trick."""
    p = g["players"][owner]
    kind, par = task["kind"], task.get("params", {})
    won, tricks = p.get("won", []), p.get("won_tricks", [])
    total = g.get("total_tricks") or 13
    done = "done"
    fail = "failed"
    pend = fail if final else "pending"

    def count(pred):
        return sum(1 for c in won if pred(c))

    if kind == "win_card":
        if par["card"] in won:
            return done
        if any(par["card"] in q.get("won", [])
               for i, q in enumerate(g["players"]) if i != owner):
            return fail
        return pend
    if kind == "win_cards":
        if all(c in won for c in par["cards"]):
            return done
        if any(c in q.get("won", [])
               for c in par["cards"]
               for i, q in enumerate(g["players"]) if i != owner):
            return fail
        return pend
    if kind in ("value_count_at_least", "value_count_exactly"):
        n = count(lambda c: c < 36 and value_of(c) == par["value"])
        if kind.endswith("at_least"):
            return done if n >= par["n"] else pend
        return fail if n > par["n"] else pend if n < par["n"] \
            else (done if final else "pending")
    if kind in ("suit_count_at_least", "suit_count_exactly"):
        n = count(lambda c: suit_of(c) == par["suit"])
        if kind.endswith("at_least"):
            return done if n >= par["n"] else pend
        return fail if n > par["n"] else pend if n < par["n"] \
            else (done if final else "pending")
    if kind == "win_no_value":
        if count(lambda c: c < 36 and value_of(c) == par["value"]):
            return fail
        return done if final else "pending"
    if kind == "win_no_suit":
        if count(lambda c: suit_of(c) == par["suit"]):
            return fail
        return done if final else "pending"
    if kind == "tricks_exactly":
        # Mission 32's "exactly 3 in a row" is tricks_in_row with
        # an exact total, handled there via params.
        if p["tricks_won"] > par["n"]:
            return fail
        if p["tricks_won"] < par["n"]:
            return pend
        return done if final else "pending"
    if kind == "tricks_at_least":
        return done if p["tricks_won"] >= par["n"] else pend
    if kind == "tricks_in_row":
        best = run = 0
        prev = None
        for t in sorted(tricks):
            run = run + 1 if prev is not None and t == prev + 1 \
                else 1
            best = max(best, run)
            prev = t
        if par.get("exact_total") and p["tricks_won"] > par["n"]:
            return fail
        if best >= par["n"]:
            if par.get("exact_total") and not final:
                return "pending"
            return done
        return pend
    if kind == "first_trick":
        if 1 in tricks:
            return done
        return fail if g["trick_no"] >= 1 else "pending"
    if kind == "first_n_tricks":
        if all(t in tricks for t in range(1, par["n"] + 1)):
            return done
        if any(t not in tricks
               for t in range(1, min(par["n"], g["trick_no"]) + 1)):
            return fail
        return "pending"
    if kind == "last_trick":
        return (done if total in tricks else fail) if final \
            else "pending"
    if kind == "first_and_last":
        if g["trick_no"] >= 1 and 1 not in tricks:
            return fail
        if final:
            return done if total in tricks else fail
        return "pending"
    if kind == "only_first":
        if any(t != 1 for t in tricks):
            return fail
        if g["trick_no"] >= 1 and 1 not in tricks:
            return fail
        return done if final else "pending"
    if kind == "none_first_n":
        if any(t <= par["n"] for t in tricks):
            return fail
        return done if g["trick_no"] >= par["n"] else "pending"
    if kind in ("more_tricks_than_anyone",
                "fewer_tricks_than_anyone",
                "more_tricks_than_captain",
                "fewer_tricks_than_captain"):
        if not final:
            return "pending"
        mine = p["tricks_won"]
        if kind.endswith("captain"):
            cap = g["players"][g["commander"]]["tricks_won"]
            ok = mine > cap if kind.startswith("more") \
                else mine < cap
        else:
            others = [q["tricks_won"]
                      for i, q in enumerate(g["players"])
                      if i != owner]
            ok = all(mine > o for o in others) \
                if kind.startswith("more") \
                else all(mine < o for o in others)
        return done if ok else fail
    if kind == "equal_suits_total":
        a, b = par["suits"]
        na = count(lambda c: suit_of(c) == a)
        nb = count(lambda c: suit_of(c) == b)
        if not final:
            return "pending"
        return done if na == nb and na >= 1 else fail
    if kind == "more_suit_than":
        a, b = par["suits"]
        if not final:
            return "pending"
        return done if count(lambda c: suit_of(c) == a) > \
            count(lambda c: suit_of(c) == b) else fail
    if kind == "all_of_suit":
        have = {c for c in won if suit_of(c) == par["suit"]}
        if len(have) == 9:
            return done
        return pend
    if kind == "one_each_suit":
        if all(any(suit_of(c) == s for c in won) for s in SUITS):
            return done
        return pend
    if kind == "no_open":
        if any(s in par["suits"] for s in p.get("led", [])):
            return fail
        return done if final else "pending"
    if kind == "prediction":
        pred = task.get("prediction")
        if pred is None:
            return "pending"
        if p["tricks_won"] > pred:
            return fail
        if not final:
            return "pending"
        return done if p["tricks_won"] == pred else fail
    # Existential trick tasks: progress is set when the owner
    # wins a qualifying trick (see _ds_after_trick).
    if task.get("progress"):
        return done
    return pend


def _ds_trick_progress(g, winner, trick):
    """Mark existential tasks the trick winner just satisfied."""
    cards = [t["card"] for t in trick]
    win_card = next(t["card"] for t in trick
                    if t["player"] == winner)
    colour = [c for c in cards if c < 36]
    for task in g["players"][winner]["tasks"]:
        if task.get("done") or task.get("progress"):
            continue
        kind, par = task["kind"], task.get("params", {})
        ok = False
        if kind == "win_with_value":
            ok = win_card < 36 and value_of(win_card) == par["value"] \
                and ("card" not in par or par["card"] in cards)
        elif kind == "win_with_sub":
            ok = win_card >= 36
        elif kind in ("trick_total_lt", "trick_total_gt",
                      "trick_all_lt", "trick_all_gt",
                      "trick_even", "trick_odd",
                      "equal_suits_trick"):
            if len(colour) == len(cards):  # no submarines
                vals = [value_of(c) for c in colour]
                if kind == "trick_total_lt":
                    ok = sum(vals) < par["total"]
                elif kind == "trick_total_gt":
                    ok = sum(vals) > par["total"]
                elif kind == "trick_all_lt":
                    ok = all(v < par["value"] for v in vals)
                elif kind == "trick_all_gt":
                    ok = all(v > par["value"] for v in vals)
                elif kind == "trick_even":
                    ok = all(v % 2 == 0 for v in vals)
                elif kind == "trick_odd":
                    ok = all(v % 2 == 1 for v in vals)
                else:
                    a, b = par["suits"]
                    na = sum(1 for c in colour if suit_of(c) == a)
                    nb = sum(1 for c in colour if suit_of(c) == b)
                    ok = na == nb and na >= 1
        if ok:
            task["progress"] = True


def _ds_after_trick(g, winner, trick):
    """Deep Sea mission checks after a resolved trick."""
    _ds_trick_progress(g, winner, trick)
    final = g["trick_no"] >= (g.get("total_tricks") or 13) or \
        any(not _hand(g, i) for i in range(len(g["players"])))
    special = g.get("ds_special")
    # No-task mission conditions.
    if special in ("nines", "ones"):
        value = 9 if special == "nines" else 1
        counts = [sum(1 for c in p.get("won", [])
                      if c < 36 and value_of(c) == value)
                  for p in g["players"]]
        if max(counts) - min(counts) >= 2:
            return _mission_end(
                g, False,
                f"Deep Sea mission {g['mission']} failed: a crew "
                f"member has won two more {value}s than another.")
    if special == "no_pink_sub_lead":
        led = trick[0]["card"]
        if suit_of(led) in ("pink", "rocket"):
            return _mission_end(
                g, False,
                f"Deep Sea mission {g['mission']} failed: a trick "
                f"was led with {card_label(led)}.")
    if special == "first_winner_leads" and g["trick_no"] >= 1:
        first = g["trick_history"][0]["winner"]
        mine = g["players"][first]["tricks_won"]
        if any(q["tricks_won"] >= mine
               for i, q in enumerate(g["players"]) if i != first):
            return _mission_end(
                g, False,
                f"Deep Sea mission {g['mission']} failed: the "
                f"first trick winner no longer leads on tricks.")
    if special == "yellow5_last":
        y5 = 3 * 9 + 4
        played = [t["card"] for t in trick]
        if y5 in played and not (
                final and played[-1] == y5
                and g["trick_no"] >= (g.get("total_tricks") or 13)):
            return _mission_end(
                g, False,
                f"Deep Sea mission {g['mission']} failed: the "
                f"yellow 5 was not the last card of the final "
                f"trick.")
    # Task cards.
    statuses = []
    for i, p in enumerate(g["players"]):
        for task in p["tasks"]:
            st = _ds_task_status(g, i, task, final=final)
            statuses.append((i, task, st))
            if st == "done" and not task["done"]:
                task["done"] = True
                _event(g, f"🎯 Task done: {p['name']} — "
                          f"{task['text']}.")
    for i, task, st in statuses:
        if st == "failed":
            return _mission_end(
                g, False,
                f"Deep Sea mission {g['mission']} failed: "
                f"{g['players'][i]['name']}'s task \""
                f"{task['text']}\" can no longer be completed.")
    if statuses and all(st == "done" for _, _, st in statuses):
        return _mission_end(
            g, True,
            f"Deep Sea mission {g['mission']} complete: all "
            f"tasks done!")
    if final:
        if special and not statuses:
            if special == "yellow5_last":
                y5 = 3 * 9 + 4
                last = g["trick_history"][-1]["cards"] \
                    if g["trick_history"] else []
                if not last or last[-1] != y5:
                    return _mission_end(
                        g, False,
                        f"Deep Sea mission {g['mission']} failed: "
                        f"the yellow 5 was not the last card of "
                        f"the final trick.")
            return _mission_end(
                g, True,
                f"Deep Sea mission {g['mission']} complete!")
        return _mission_end(
            g, False,
            f"Deep Sea mission {g['mission']} failed: cards ran "
            f"out with tasks incomplete.")
    g["leader"] = winner
    g["current"] = winner


def _resolve_trick(g, rng):
    trick = g["trick"]
    led = suit_of(trick[0]["card"])
    rockets = [t for t in trick if t["card"] >= 36]
    pool = rockets or [t for t in trick
                       if suit_of(t["card"]) == led]
    winner = max(pool, key=lambda t: value_of(t["card"]))["player"]
    win_card = next(t["card"] for t in trick
                    if t["player"] == winner)
    g["players"][winner]["tricks_won"] += 1
    wp = g["players"][winner]
    wp.setdefault("won", []).extend(t["card"] for t in trick)
    wp.setdefault("won_tricks", []).append(g["trick_no"] + 1)
    leader = trick[0]["player"]
    g["players"][leader].setdefault("led", []).append(led)
    g.setdefault("trick_history", []).append(
        {"winner": winner, "leader": leader,
         "cards": [t["card"] for t in trick],
         "win_card": win_card})
    g["last_trick"] = trick
    g["last_winner"] = winner
    g["played"].extend(t["card"] for t in trick)
    g["trick"] = []
    g["trick_no"] += 1
    # JARVIS: flip the card under any just-played face-up card.
    for p in g["players"]:
        if p.get("jarvis"):
            played = {t["card"] for t in trick
                      if g["players"][t["player"]] is p}
            for slot in p["slots"]:
                if slot[0] in played:
                    slot[0], slot[1] = slot[1], None
    _event(g, f"🃏 Trick {g['trick_no']}: "
              + ", ".join(f"{g['players'][t['player']]['name']} "
                          f"{card_label(t['card'])}" for t in trick)
              + f" — {g['players'][winner]['name']} wins.")
    if _is_ds(g):
        return _ds_after_trick(g, winner, trick)
    spec = MISSIONS[g["mission"]]
    special = spec.get("special")
    # Task checks.
    completing = []
    for t in trick:
        owner, task = _task_owner(g, t["card"])
        if task is None or task["done"]:
            continue
        if owner != winner:
            return _mission_end(
                g, False,
                f"Mission {g['mission']} failed: "
                f"{card_label(t['card'])} was won by "
                f"{g['players'][winner]['name']}, not its owner "
                f"{g['players'][owner]['name']}.")
        completing.append(task)
    for task in completing:
        if not _order_ok(g, task, completing):
            return _mission_end(
                g, False,
                f"Mission {g['mission']} failed: "
                f"{card_label(task['card'])} was completed out "
                f"of order.")
    for task in completing:
        task["done"] = True
        _event(g, f"🎯 Task done: {card_label(task['card'])}.")
    if special == "sick" and winner == g["sick"]:
        return _mission_end(
            g, False, f"Mission {g['mission']} failed: the sick "
                      f"crew member won a trick.")
    if special == "one_wins" and value_of(win_card) == 1:
        g["ones_won"] += 1
        return _mission_end(
            g, True, f"Mission {g['mission']} complete: a 1 won "
                     f"the trick!")
    if special == "rockets_win":
        for t in trick:
            if t["card"] >= 36:
                if t["player"] == winner and t["card"] == win_card:
                    if t["card"] not in g["rockets_won"]:
                        g["rockets_won"].append(t["card"])
                else:
                    return _mission_end(
                        g, False,
                        f"Mission {g['mission']} failed: "
                        f"{card_label(t['card'])} did not win its "
                        f"trick.")
        if len(g["rockets_won"]) == 4:
            return _mission_end(
                g, True, f"Mission {g['mission']} complete: every "
                         f"rocket won a trick!")
    all_tasks = [t for p in g["players"] for t in p["tasks"]]
    if all_tasks and all(t["done"] for t in all_tasks):
        return _mission_end(
            g, True, f"Mission {g['mission']} complete: all tasks "
                     f"done!")
    # Mission 12: after trick 1, draw random from the right.
    if special == "draw_right" and g["trick_no"] == 1:
        n = len(g["players"])
        drawn = []
        for i in range(n):
            src = (i + 1) % n  # player to the right (clockwise)
            src_hand = [c for c in _hand(g, src)]
            if not src_hand:
                drawn.append(None)
                continue
            card = rng.choice(src_hand)
            _remove_card(g, src, card)
            drawn.append(card)
        for i, card in enumerate(drawn):
            if card is not None:
                _add_card(g, i, card)
        _event(g, "🔀 Everyone drew a random card from the player "
                  "to their right.")
    # Hands exhausted?  (3 players: one seat has an extra card
    # that is never played, so stop when anyone is out.)
    if any(not _hand(g, i) for i in range(len(g["players"]))):
        if special == "sick":
            return _mission_end(
                g, True, f"Mission {g['mission']} complete: the "
                         f"sick crew member won no trick.")
        return _mission_end(
            g, False, f"Mission {g['mission']} failed: cards ran "
                      f"out with the mission incomplete.")
    if special == "one_wins" and all(
            c in g["played"] for c in (0, 9, 18, 27)):
        return _mission_end(
            g, False, f"Mission {g['mission']} failed: every 1 "
                      f"was played without winning a trick.")
    g["leader"] = winner
    g["current"] = winner


def _remove_card(g, idx, card):
    p = g["players"][idx]
    if p.get("jarvis"):
        for slot in p["slots"]:
            if slot[0] == card:
                slot[0], slot[1] = slot[1], None
                return
    elif card in p["hand"]:
        p["hand"].remove(card)


def _add_card(g, idx, card):
    p = g["players"][idx]
    if p.get("jarvis"):
        for slot in p["slots"]:
            if slot[0] is None:
                slot[0] = card
                return
        p["slots"].append([card, None])
    else:
        p["hand"] = _sort_hand(p["hand"] + [card])


def _ds_after_assignment(g):
    """After tasks are assigned: prediction step if needed, else
    the captain leads the first trick."""
    for i, p in enumerate(g["players"]):
        for t in p["tasks"]:
            if t.get("kind") == "prediction" \
                    and t.get("prediction") is None:
                g["step"] = "predict"
                g["current"] = i
                return None
    g["step"] = "trick"
    g["current"] = g["commander"]
    g["leader"] = g["commander"]
    return None


def _ds_pick_task(g, idx, action_id):
    crew = len(g["players"])
    spec = DS_MISSIONS[g["mission"]]
    p = g["players"][idx]
    if action_id == "taskpass":
        if not _ds_can_pass(g):
            return ("passing is only allowed if there are fewer "
                    "tasks than crew, and all tasks must be "
                    "assigned after one round")
        _event(g, f"⏭️ {p['name']} passes on a task.")
    elif action_id.startswith("dstask"):
        try:
            tid = int(action_id[6:])
        except ValueError:
            return "unknown task"
        task = next((t for t in g["unassigned"]
                     if t["id"] == tid), None)
        if task is None:
            return "that task is not available"
        if spec.get("assign") == "captain_highest" \
                and idx == g["commander"] \
                and not any(x.get("tasks") for x in g["players"]) \
                and task["difficulty"] < max(
                    t["difficulty"] for t in g["unassigned"]):
            return ("the captain must first take the task with "
                    "the highest difficulty")
        if task["kind"].endswith("than_captain") \
                and idx == g["commander"]:
            return "the captain may not take the captain task"
        g["unassigned"].remove(task)
        p["tasks"].append(task)
        _event(g, f"🎯 {p['name']} takes: {task['text']} "
                  f"(difficulty {task['difficulty']}).")
    else:
        return "pick a task card"
    g["ds_pick_turns"] = g.get("ds_pick_turns", 0) + 1
    if not g["unassigned"]:
        return _ds_after_assignment(g)
    nxt = (idx + 1) % crew
    if spec.get("assign") == "captain_skipped" \
            and nxt == g["commander"]:
        nxt = (nxt + 1) % crew
    g["current"] = nxt
    return None


def apply_action(g, player_index, action_id, rng=None):
    """player_index is the acting seat.  For JARVIS's turn the
    commander acts: pass the commander's index (or JARVIS's)."""
    rng = rng or random
    action_id = str(action_id)
    if g["phase"] == "lobby":
        if action_id in ("mode_planetnine", "mode_deepsea"):
            g["mode"] = action_id[5:]
            g["mission"] = 1
            _event(g, "🌊 Mode: Mission Deep Sea."
                   if _is_ds(g) else "🚀 Mode: Planet Nine.")
            return None
        if action_id.startswith("mission"):
            try:
                m = int(action_id[7:])
            except ValueError:
                return "unknown mission"
            if not 1 <= m <= _max_mission(g):
                return "unknown mission"
            g["mission"] = m
            _event(g, f"🚀 Starting mission set to {m}.")
            return None
        return "game not started"
    if g["phase"] != "play":
        return "game is not in play"
    # Communication / distress activation: any seated human, before
    # the trick starts.
    if action_id.startswith("comm"):
        return _apply_comm(g, player_index, action_id)
    idx = actor_index(g)
    # Commander decides for JARVIS.
    acting_for_jarvis = g["players"][idx].get("jarvis") \
        and player_index in (idx, g["commander"])
    if player_index != idx and not acting_for_jarvis:
        return "not your turn"
    p = g["players"][idx]
    if g["step"] == "appoint":
        if not action_id.startswith("appoint"):
            return "the commander must appoint a crew member"
        try:
            who = int(action_id[7:])
        except ValueError:
            return "unknown player"
        if not 0 <= who < len(g["players"]) \
                or g["players"][who].get("jarvis"):
            return "unknown player"
        special = MISSIONS[g["mission"]].get("special")
        if special == "sick":
            g["sick"] = who
            _event(g, f"🤒 {g['players'][who]['name']} is sick and "
                      f"must win no trick.")
            g["step"] = "trick"
            g["current"] = g["commander"]
        else:
            g["no_comm"] = who
            _event(g, f"🔇 {g['players'][who]['name']} may not "
                      f"communicate this mission.")
            g["step"] = "tasks"
            g["current"] = g["commander"]
        return None
    if g["step"] == "assign_all":
        if not action_id.startswith("appoint"):
            return "the captain must choose who takes all tasks"
        try:
            who = int(action_id[7:])
        except ValueError:
            return "unknown player"
        if not 0 <= who < len(g["players"]):
            return "unknown player"
        if who == g["commander"] and any(
                t["kind"].endswith("than_captain")
                for t in g["unassigned"]):
            return ("the captain may not take the captain "
                    "comparison task")
        spec = DS_MISSIONS[g["mission"]]
        if spec.get("comm_first_only"):
            g["_ds_comm_first_only"] = who != g["commander"]
        g["players"][who]["tasks"].extend(g["unassigned"])
        g["unassigned"] = []
        _event(g, f"🎯 {g['players'][who]['name']} takes all "
                  f"the tasks.")
        return _ds_after_assignment(g)
    if g["step"] == "predict":
        if not action_id.startswith("predict"):
            return "predict how many tricks you will win"
        try:
            n = int(action_id[7:])
        except ValueError:
            return "unknown prediction"
        if not 0 <= n <= (g.get("total_tricks") or 13):
            return "unknown prediction"
        task = next((t for t in p["tasks"]
                     if t.get("kind") == "prediction"
                     and t.get("prediction") is None), None)
        if task is None:
            return "no prediction to make"
        task["prediction"] = n
        _event(g, f"🔮 {p['name']} predicts {n} trick(s).")
        return _ds_after_assignment(g)
    if g["step"] == "tasks":
        if _is_ds(g):
            return _ds_pick_task(g, idx, action_id)
        if not action_id.startswith("task"):
            return "pick a task card"
        try:
            card = int(action_id[4:])
        except ValueError:
            return "unknown task"
        task = next((t for t in g["unassigned"]
                     if t["card"] == card), None)
        if task is None:
            return "that task is not available"
        g["unassigned"].remove(task)
        p["tasks"].append(task)
        _event(g, f"🎯 {p['name']} takes the "
                  f"{card_label(card)} task"
                  + (f" [{TOKEN_LABEL.get(task['token'], task['token'])}]"
                     if task["token"] else "") + ".")
        if g["unassigned"]:
            g["current"] = (idx + 1) % len(g["players"])
        else:
            g["step"] = "trick"
            g["current"] = g["commander"]
            g["leader"] = g["commander"]
        return None
    if g["step"] == "distress":
        if not action_id.startswith("pass"):
            return "pass a card to your neighbour"
        try:
            card = int(action_id[4:])
        except ValueError:
            return "unknown card"
        if card >= 36:
            return "rocket cards cannot be passed"
        if card not in _hand(g, idx):
            return "that is not your card"
        d = g["distress"]
        d["passes"][str(idx)] = card
        _remove_card(g, idx, card)
        remaining = [i for i in d["order"]
                     if str(i) not in d["passes"]]
        if remaining:
            g["current"] = remaining[0]
            return None
        n = len(g["players"])
        step = -1 if d["dir"] == "left" else 1
        for i, c in d["passes"].items():
            _add_card(g, (int(i) + step) % n, c)
        g["distress"] = None
        g["step"] = "trick"
        g["current"] = g["commander"]
        _event(g, "🆘 Distress signal: everyone passed a card "
                  f"{d['dir']}.")
        return None
    if g["step"] == "mission_end":
        if action_id == "retry" and not g["result"]["success"]:
            g["attempts"] += 1
            _deal_mission(g, rng)
            return None
        if action_id == "next" and g["result"]["success"]:
            g["mission"] += 1
            g["attempts"] = 0
            g["distress_ever"] = False
            _deal_mission(g, rng)
            return None
        return "retry or move to the next mission"
    if g["step"] == "trick":
        if action_id in ("distress_left", "distress_right"):
            if g["trick"] or g["trick_no"] or g["distress_used"]:
                return "distress signal only before the first trick"
            g["distress_used"] = True
            g["distress_ever"] = True
            order = [i for i, pl in enumerate(g["players"])
                     if not pl.get("jarvis")]
            g["distress"] = {
                "dir": action_id.split("_")[1], "passes": {},
                "order": order}
            g["step"] = "distress"
            g["current"] = order[0]
            _event(g, f"🆘 {g['players'][player_index]['name']} "
                      f"activated the distress signal.")
            return None
        if not action_id.startswith("play"):
            return "play a card"
        try:
            card = int(action_id[4:])
        except ValueError:
            return "unknown card"
        if card not in _hand(g, idx):
            return "that is not your card"
        if card not in _legal_cards(g, idx):
            led = suit_of(g["trick"][0]["card"])
            return f"you must follow suit ({led})"
        _remove_card(g, idx, card)
        if p.get("comm") and p["comm"]["card"] == card:
            p["comm"] = None
        g["trick"].append({"player": idx, "card": card})
        if len(g["trick"]) >= len(g["players"]):
            _resolve_trick(g, rng)
        else:
            g["current"] = (idx + 1) % len(g["players"])
            # A seat with no cards (3-player extra card) is skipped
            # only at the very end; hands differ by at most one.
            while not _hand(g, g["current"]) \
                    and len(g["trick"]) < len(g["players"]):
                g["current"] = (g["current"] + 1) % len(g["players"])
                if g["current"] == idx:
                    break
        return None
    return "unknown step"


def _apply_comm(g, player_index, action_id):
    try:
        card = int(action_id[4:])
    except ValueError:
        return "unknown card"
    if not 0 <= player_index < len(g["players"]):
        return "unknown player"
    opt = next((o for o in comm_options(g, player_index)
                if o["card"] == card), None)
    if opt is None:
        return ("you cannot communicate that card now (once per "
                "mission, before a trick, highest/lowest/only of "
                "its suit, never a "
                + ("submarine" if _is_ds(g) else "rocket") + ")")
    p = g["players"][player_index]
    if _is_ds(g):
        currents = g.get("comm_mode") == "currents"
        kind = "only" if currents else opt["kind"]
        p["comm"] = {"card": card, "kind": kind}
        p["comm_used"] = True
        if g.get("comm_mode") == "rapture":
            g["sonar_pool"] = max((g.get("sonar_pool") or 0) - 1, 0)
        pos = {"highest": "top", "only": "middle",
               "lowest": "bottom"}[kind]
        _event(g, f"📡 {p['name']} communicates with the sonar "
                  f"token: {card_label(card)} "
                  + ("(currents - no token on the card, so "
                     "highest/lowest/only is unknown)" if currents
                     else f"is their {opt['kind']} "
                          f"{suit_of(card)} card "
                          f"(sonar token at the {pos})") + ".")
        return None
    dead = MISSIONS[g["mission"]].get("dead_zone")
    kind = "only" if dead else opt["kind"]
    p["comm"] = {"card": card, "kind": kind}
    p["comm_used"] = True
    _event(g, f"📡 {p['name']} communicates: {card_label(card)} "
              + ("(dead zone - token in the middle)" if dead
                 else f"is their {opt['kind']} "
                      f"{suit_of(card)} card") + ".")
    return None


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        ds = _is_ds(g)
        return (f"{'🌊' if ds else '🚀'} <b>The Crew lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                f"Mode: {'🌊 Mission Deep Sea' if ds else '🚀 Planet Nine'}\n"
                f"Starting mission: {g['mission']} — "
                f"{_mission_text(g)}\n"
                "Tap 🙋 Join The Crew, add NPCs if you like, then "
                "▶️ Start game — or open the Mini App below. "
                + ("2 players get Tonoja as third crew member."
                   if ds else
                   "2 players get JARVIS as third crew member."))
    ds = _is_ds(g)
    lines = [f"{'🌊' if ds else '🚀'} <b>The Crew"
             f"{' — Mission Deep Sea' if ds else ''} — Mission "
             f"{g['mission']}</b> "
             f"(attempt {g['attempts'] + 1}) · "
             f"{_mission_text(g)}"
             + (f" · difficulty {g['difficulty']}"
                if ds and g.get("difficulty") else "")
             + (f" · communication: {g['comm_mode']}"
                if ds and g.get("comm_mode") != "normal" else "")
             + (f" · sonar tokens left: {g['sonar_pool']}"
                if ds and g.get("sonar_pool") is not None else "")]
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        if ds:
            tasks = "; ".join(
                ("✅ " if t["done"] else "🎯 ")
                + t["text"]
                + f" (difficulty {t['difficulty']})"
                + (f" — predicted {t['prediction']}"
                   if t.get("prediction") is not None else "")
                for t in p["tasks"]) or "—"
        else:
            tasks = " ".join(
                ("✅" if t["done"] else "🎯") + card_label(t["card"])
                + (f"[{TOKEN_LABEL.get(t['token'], t['token'])}]"
                   if t["token"] else "")
                for t in p["tasks"]) or "—"
        comm = (f" 📡 {card_label(p['comm']['card'])} "
                f"({p['comm']['kind']})" if p.get("comm") else "")
        extra = ""
        if i == g["commander"]:
            extra += " 👨‍🚀"
        if g.get("sick") == i:
            extra += " 🤒"
        if g.get("no_comm") == i:
            extra += " 🔇"
        lines.append(
            f"{turn}<b>{p['name']}</b>{extra} — "
            f"{len(_hand(g, i))} cards · "
            f"{p['tricks_won']} tricks\n   {tasks}{comm}")
    if g["unassigned"]:
        if ds:
            lines.append("Unassigned tasks: " + "; ".join(
                f"{t['text']} (difficulty {t['difficulty']})"
                for t in g["unassigned"]))
        else:
            lines.append("Unassigned tasks: " + ", ".join(
                card_label(t["card"])
                + (f"[{TOKEN_LABEL.get(t['token'], t['token'])}]"
                   if t["token"] else "")
                for t in g["unassigned"]))
    if g["trick"]:
        lines.append("Trick: " + ", ".join(
            f"{g['players'][t['player']]['name']} "
            f"{card_label(t['card'])}" for t in g["trick"]))
    if g["phase"] == "game_end":
        lines.append("🏆 Campaign complete — "
                     + ("Mu found!" if ds
                        else "Planet Nine found!"))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: only the viewer's hand (JARVIS's face-up cards
    are public); everyone else is a card count plus public info."""
    players = []
    for i, p in enumerate(g["players"]):
        entry = {
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "jarvis": bool(p.get("jarvis")),
            "hand_count": len(_hand(g, i)),
            "tasks": [dict(t) for t in p["tasks"]],
            "comm": p.get("comm"), "comm_used": p["comm_used"],
            "tricks_won": p["tricks_won"],
            "commander": i == g["commander"],
            "captain": i == g["commander"],
            "sick": g.get("sick") == i,
            "no_comm": g.get("no_comm") == i,
        }
        if i == viewer_index or p.get("jarvis"):
            entry["hand"] = _sort_hand(_hand(g, i))
        if p.get("jarvis"):
            entry["slots"] = [list(s) for s in p["slots"]]
            # Face-down cards stay hidden.
            entry["slots"] = [[up, None if down is not None else None]
                              for up, down in p["slots"]]
            entry["hidden_count"] = sum(
                1 for _, down in p["slots"] if down is not None)
        players.append(entry)
    return {
        "phase": g["phase"], "step": g["step"],
        "mode": g.get("mode", "planetnine"),
        "max_mission": _max_mission(g),
        "difficulty": g.get("difficulty"),
        "difficulty_drawn": sum(
            t.get("difficulty", 0) for t in g["unassigned"])
            + sum(t.get("difficulty", 0)
                  for p in g["players"] for t in p["tasks"]),
        "comm_mode": g.get("comm_mode", "normal"),
        "sonar_pool": g.get("sonar_pool"),
        "total_tricks": g.get("total_tricks", 0),
        "ds_special": g.get("ds_special"),
        "mission": g["mission"], "mission_text":
            _mission_text(g),
        "attempts": g["attempts"], "commander": g["commander"],
        "leader": g["leader"], "current": g["current"],
        "actor": actor_index(g), "trick": [dict(t)
                                           for t in g["trick"]],
        "last_trick": [dict(t) for t in g["last_trick"]],
        "last_winner": g["last_winner"],
        "unassigned": [dict(t) for t in g["unassigned"]],
        "trick_no": g["trick_no"], "played": list(g["played"]),
        "distress_used": g["distress_used"],
        "dead_zone": bool(not _is_ds(g)
                          and MISSIONS[g["mission"]]
                          .get("dead_zone")),
        "result": g["result"], "players": players,
        # Options name the actor's hand: actor only (commander
        # decides for JARVIS; lobby mode toggles are public).
        "pending_options": pending_options(g)
        if g["phase"] == "lobby"
        or viewer_index == actor_index(g)
        or (actor_index(g) is not None
            and g["players"][actor_index(g)].get("jarvis")
            and viewer_index == g["commander"]) else [],
        "comm_options": (comm_options(g, viewer_index)
                         if 0 <= viewer_index < len(g["players"])
                         else []),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC

def _npc_task_score(g, idx, task):
    """How winnable is this task for seat idx (own hand only)?"""
    hand = _hand(g, idx)
    suit, value = suit_of(task["card"]), value_of(task["card"])
    mine = [value_of(c) for c in hand if suit_of(c) == suit]
    rockets = [value_of(c) for c in hand if c >= 36]
    score = 0.0
    if task["card"] in hand:
        score += value  # can lead it myself
    if mine:
        score += max(mine) * 1.5
        score += len(mine)
    if rockets:
        score += max(rockets) * 2 + len(rockets)
    if task["token"] == "omega":
        score -= 2
    return score


def _trick_winner_so_far(g):
    trick = g["trick"]
    if not trick:
        return None, None
    led = suit_of(trick[0]["card"])
    rockets = [t for t in trick if t["card"] >= 36]
    pool = rockets or [t for t in trick if suit_of(t["card"]) == led]
    best = max(pool, key=lambda t: value_of(t["card"]))
    return best["player"], best["card"]


def _beats(g, card, win_card):
    if win_card is None:
        return True
    if card >= 36:
        return win_card < 36 or value_of(card) > value_of(win_card)
    if win_card >= 36:
        return False
    led = suit_of(g["trick"][0]["card"])
    return suit_of(card) == led and value_of(card) > value_of(win_card)


def _npc_ds_task_score(g, idx, task):
    hand = _hand(g, idx)
    kind, par = task["kind"], task.get("params", {})
    strength = sum(value_of(c) for c in hand if c < 36) / 10.0 \
        + 3 * sum(1 for c in hand if c >= 36)
    score = strength - task["difficulty"] * 2
    if kind == "win_card":
        card = par["card"]
        score += value_of(card)
        if card in hand:
            score += 4
        score += 2 * sum(1 for c in hand
                         if suit_of(c) == suit_of(card))
    elif kind in ("tricks_exactly", "none_first_n", "only_first",
                  "fewer_tricks_than_anyone",
                  "fewer_tricks_than_captain", "win_no_value",
                  "win_no_suit", "no_open"):
        score += 6 - strength  # weak hands suit avoidance tasks
        if kind == "win_no_suit":
            score -= 2 * sum(1 for c in hand
                             if suit_of(c) == par["suit"])
        if kind == "no_open":
            score -= 3 * sum(1 for s in par["suits"]
                             if any(suit_of(c) == s for c in hand)
                             and all(suit_of(c) == s
                                     for c in hand if c < 36))
    elif kind == "prediction":
        score += 2
    if kind.endswith("than_captain") and idx == g["commander"]:
        score = -999
    return score


def _npc_ds_choose_card(g, idx, rng):
    legal = _legal_cards(g, idx)
    if not legal:
        return None
    hand = _hand(g, idx)
    me = g["players"][idx]
    my_tasks = [t for t in me["tasks"] if not t["done"]]
    kinds = {t["kind"] for t in my_tasks}
    trick_no = g["trick_no"] + 1
    total = g.get("total_tricks") or 13
    win_player, win_card = _trick_winner_so_far(g)
    last_to_play = len(g["trick"]) == len(g["players"]) - 1

    def low(cards):
        return min(cards, key=lambda c: (c >= 36, value_of(c)))

    def cheap_win(cards):
        wins = [c for c in cards if _beats(g, c, win_card)]
        return low(wins) if wins else None

    def duck(cards):
        d = [c for c in cards if not _beats(g, c, win_card)]
        return low(d or cards)

    # Do I want this trick?
    want = False
    avoid = False
    for t in my_tasks:
        kind, par = t["kind"], t.get("params", {})
        if kind == "tricks_at_least" \
                and me["tricks_won"] < par["n"]:
            want = True
        elif kind == "tricks_exactly":
            if me["tricks_won"] >= par["n"]:
                avoid = True
            else:
                want = True
        elif kind == "tricks_in_row":
            want = True
        elif kind == "first_trick" and trick_no == 1:
            want = True
        elif kind == "first_n_tricks" and trick_no <= par["n"]:
            want = True
        elif kind == "last_trick" and trick_no == total:
            want = True
        elif kind == "first_and_last" \
                and trick_no in (1, total):
            want = True
        elif kind == "only_first":
            if trick_no == 1:
                want = True
            else:
                avoid = True
        elif kind == "none_first_n" and trick_no <= par["n"]:
            avoid = True
        elif kind == "prediction" \
                and t.get("prediction") is not None:
            if me["tricks_won"] >= t["prediction"]:
                avoid = True
            else:
                want = True
        elif kind in ("more_tricks_than_anyone",
                      "more_tricks_than_captain"):
            want = True
        elif kind in ("fewer_tricks_than_anyone",
                      "fewer_tricks_than_captain"):
            avoid = True
    if g["trick"]:
        trick_cards = [t["card"] for t in g["trick"]]
        # Forbidden cards in the trick: do not win them.
        for t in my_tasks:
            kind, par = t["kind"], t.get("params", {})
            if kind == "win_no_value" and any(
                    c < 36 and value_of(c) == par["value"]
                    for c in trick_cards):
                avoid = True
            if kind == "win_no_suit" and any(
                    suit_of(c) == par["suit"] for c in trick_cards):
                avoid = True
            if kind == "win_card" and par["card"] in trick_cards:
                want, avoid = True, False
            if kind == "win_cards" and any(
                    c in trick_cards for c in par["cards"]):
                want, avoid = True, False
        # Someone else's win-card task: don't steal it; feed it.
        for i, p in enumerate(g["players"]):
            if i == idx:
                continue
            for t in p["tasks"]:
                if t["done"]:
                    continue
                cards = []
                if t["kind"] == "win_card":
                    cards = [t["params"]["card"]]
                elif t["kind"] == "win_cards":
                    cards = t["params"]["cards"]
                if any(c in trick_cards for c in cards):
                    return duck(legal)
                for c in cards:
                    if c in legal and suit_of(c) == \
                            suit_of(g["trick"][0]["card"]):
                        return c
        if avoid:
            return duck(legal)
        if want:
            cw = cheap_win(legal)
            if cw is not None and (last_to_play
                                   or win_player != idx):
                return cw
            return duck(legal) if not last_to_play else low(legal)
        return duck(legal)
    # Leading.
    forbidden_open = set()
    for t in my_tasks:
        if t["kind"] == "no_open":
            forbidden_open.update(t["params"]["suits"])
    colour = [c for c in legal if c < 36
              and suit_of(c) not in forbidden_open]
    pool = colour or [c for c in legal if c < 36] or legal
    if g.get("ds_special") == "no_pink_sub_lead":
        safe = [c for c in pool if suit_of(c) != "pink"]
        if safe:
            pool = safe
    if avoid:
        return low(pool)
    # Lead my own task card if it is high in its suit.
    for t in my_tasks:
        if t["kind"] == "win_card" and t["params"]["card"] in pool \
                and value_of(t["params"]["card"]) >= 7:
            return t["params"]["card"]
    if want:
        subs = [c for c in legal if c >= 36]
        if subs and trick_no in (1, total):
            return max(subs, key=value_of)
        return max(pool, key=value_of)
    return low(pool)


def _npc_choose_card(g, idx, rng):
    if _is_ds(g):
        return _npc_ds_choose_card(g, idx, rng)
    legal = _legal_cards(g, idx)
    if not legal:
        return None
    hand = _hand(g, idx)
    my_tasks = [t for t in g["players"][idx]["tasks"]
                if not t["done"]]
    other_tasks = [t for i, p in enumerate(g["players"])
                   if i != idx for t in p["tasks"] if not t["done"]]
    trick_cards = [t["card"] for t in g["trick"]]
    win_player, win_card = _trick_winner_so_far(g)
    last_to_play = len(g["trick"]) == len(g["players"]) - 1
    special = MISSIONS[g["mission"]].get("special")

    def low(cards):
        return min(cards, key=lambda c: (c >= 36, value_of(c)))

    def cheap_win(cards):
        wins = [c for c in cards if _beats(g, c, win_card)]
        return low(wins) if wins else None

    if g["trick"]:
        # A task card is in the trick.
        for t in g["trick"]:
            owner, task = _task_owner(g, t["card"])
            if task is None or task["done"]:
                continue
            if owner == idx:
                cw = cheap_win(legal)
                if cw is not None:
                    return cw
                return low(legal)
            # Someone else's task: don't win it.
            if win_player == owner and last_to_play:
                return low(legal)
            duck = [c for c in legal if not _beats(g, c, win_card)]
            if duck:
                # Shed a card that helps: own task card is bad to
                # shed into a losing trick.
                safe = [c for c in duck
                        if all(c != t2["card"] for t2 in my_tasks)]
                return low(safe or duck)
            return low(legal)  # forced to win; cheapest
        if special == "sick" and g["sick"] == idx:
            duck = [c for c in legal if not _beats(g, c, win_card)]
            return low(duck or legal)
        if special == "one_wins" and win_card is not None \
                and value_of(win_card) == 1:
            duck = [c for c in legal if not _beats(g, c, win_card)]
            return low(duck or legal)  # let the 1 win
        if special == "sick" and win_player == g["sick"] \
                and g["sick"] != idx:
            cw = cheap_win(legal)
            if cw is not None:
                return cw  # save the sick crew member
        if special == "rockets_win":
            rockets = [c for c in legal if c >= 36]
            if rockets and win_card is not None and win_card >= 36:
                higher = [c for c in rockets
                          if value_of(c) > value_of(win_card)]
                # Only overtake if we are last (rocket must win).
                if higher and last_to_play:
                    return low(higher)
                return low([c for c in legal if c < 36] or legal)
        # My task card could be fed by winning... if a teammate's
        # task suit is led and I hold that task card, play it low
        # so they can win it.
        for task in other_tasks:
            if task["card"] in legal and suit_of(task["card"]) == \
                    suit_of(g["trick"][0]["card"]):
                return task["card"]
        # Otherwise duck cheaply, saving rockets and high cards,
        # unless I still need tricks for my own tasks and can win
        # cheaply with a card of the led suit.
        duck = [c for c in legal if not _beats(g, c, win_card)]
        if duck:
            safe = [c for c in duck
                    if all(c != t["card"] for t in my_tasks)]
            return low(safe or duck)
        return low(legal)
    # Leading.
    if special == "sick" and g["sick"] == idx:
        return low([c for c in legal if c < 36] or legal)
    if special == "sick" and g["sick"] is not None:
        colour = [c for c in legal if c < 36]
        if colour:
            return max(colour, key=value_of)  # sick can't win it
    if special == "one_wins":
        ones = [c for c in legal if value_of(c) == 1]
        if ones:
            # Rocket 1 wins unless a higher rocket appears; a
            # colour 1 only if everyone else is void in the suit.
            return 36 if 36 in ones else ones[0]
    # Lead my own task card if it is the highest remaining of suit.
    played = set(g["played"])
    for task in my_tasks:
        card = task["card"]
        if card in hand:
            higher = [c for c in range(task["card"] // 9 * 9,
                                       task["card"] // 9 * 9 + 9)
                      if value_of(c) > value_of(card)
                      and c not in played and c not in hand]
            rockets_out = [c for c in range(36, 40)
                           if c not in played and c not in hand]
            if not higher and not rockets_out:
                return card
    # Lead a suit where a teammate has a task, low, hoping they
    # win it (especially if I hold their task card).
    for task in other_tasks:
        if task["card"] in hand:
            return task["card"]
    # Lead high card of a suit I have a task in (draw out task).
    for task in my_tasks:
        mine = [c for c in legal
                if suit_of(c) == suit_of(task["card"])]
        if mine:
            return max(mine, key=value_of)
    # Lead lowest colour card, keep rockets.
    colour = [c for c in legal if c < 36]
    return low(colour or legal)


def _npc_comm(g, idx):
    """Communicate something useful: highest of a suit I have a
    task in, else an only card, else highest overall."""
    opts = comm_options(g, idx)
    if not opts:
        return None
    my_suits = {suit_of(t["card"])
                for t in g["players"][idx]["tasks"]
                if not t["done"] and t.get("card") is not None}
    if _is_ds(g):
        for t in g["players"][idx]["tasks"]:
            if not t["done"] and t.get("params", {}).get("suit"):
                my_suits.add(t["params"]["suit"])
    for o in opts:
        if o["kind"] == "highest" and suit_of(o["card"]) in my_suits:
            return o["card"]
    for o in opts:
        if o["kind"] == "only":
            return o["card"]
    highs = [o for o in opts if o["kind"] == "highest"]
    if highs:
        return max(highs, key=lambda o: value_of(o["card"]))["card"]
    return None


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    if g["step"] == "appoint":
        # Sick: player with the weakest hand (fewest high cards /
        # rockets), never an NPC if a human... any seat is fine;
        # no-comm: weakest hand too.
        def strength(i):
            hand = _hand(g, i)
            return sum(value_of(c) for c in hand if c < 36) \
                + 12 * sum(1 for c in hand if c >= 36)
        cands = [i for i, p in enumerate(g["players"])
                 if not p.get("jarvis")]
        return f"appoint{min(cands, key=strength)}"
    if g["step"] == "assign_all":
        def strength(i):
            hand = _hand(g, i)
            return sum(value_of(c) for c in hand if c < 36) \
                + 12 * sum(1 for c in hand if c >= 36)
        cands = [i for i in range(len(g["players"]))
                 if not (i == g["commander"] and any(
                     t["kind"].endswith("than_captain")
                     for t in g["unassigned"]))]
        return f"appoint{max(cands, key=strength)}"
    if g["step"] == "predict":
        hand = _hand(g, idx)
        est = sum(1 for c in hand if c >= 36) + sum(
            1 for c in hand if c < 36 and value_of(c) >= 8)
        return f"predict{min(est, g.get('total_tricks') or 13)}"
    if g["step"] == "tasks":
        if _is_ds(g):
            opts = [o for o in pending_options(g) if o["enabled"]]
            picks = [o["id"] for o in opts
                     if o["id"].startswith("dstask")]
            scored = [( _npc_ds_task_score(
                            g, idx,
                            next(t for t in g["unassigned"]
                                 if f"dstask{t['id']}" == pid)), pid)
                      for pid in picks]
            best_score, best_id = max(scored)
            if _ds_can_pass(g) and best_score < -2:
                return "taskpass"
            return best_id
        best = max(g["unassigned"],
                   key=lambda t: _npc_task_score(g, idx, t))
        return f"task{best['card']}"
    if g["step"] == "distress":
        hand = [c for c in _hand(g, idx) if c < 36]
        my_tasks = {t["card"] for t in g["players"][idx]["tasks"]
                    if t.get("card") is not None}
        safe = [c for c in hand if c not in my_tasks] or hand
        return f"pass{min(safe, key=value_of)}"
    if g["step"] == "mission_end":
        return "next" if g["result"]["success"] else "retry"
    if g["step"] == "trick":
        card = _npc_choose_card(g, idx, rng)
        return f"play{card}" if card is not None else None
    return None


def _is_npc_seat(g, idx):
    p = g["players"][idx]
    if p.get("jarvis"):
        return bool(g["players"][g["commander"]].get("npc"))
    return bool(p.get("npc"))


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act
    or the game ends.  NPCs also communicate at the start of a
    trick (before the lead), whoever leads.  on_step, when given,
    is called with the game before the first NPC decision and
    after each one, for Mini App replay ticks; it must not mutate
    the game."""
    rng = rng or random
    guard = 0
    started = False

    def step():
        nonlocal started
        if on_step is not None:
            if not started:
                started = True
                on_step(g)
            else:
                on_step(g)

    while g["phase"] == "play":
        guard += 1
        if guard > 2000:
            break
        # NPC communication before the lead.
        if g["step"] == "trick" and not g["trick"]:
            acted = False
            for i, p in enumerate(g["players"]):
                if p.get("npc"):
                    card = _npc_comm(g, i)
                    if card is not None:
                        step()
                        if _apply_comm(g, i, f"comm{card}") is None:
                            acted = True
                            if on_step is not None:
                                on_step(g)
            if acted:
                continue
        idx = actor_index(g)
        if idx is None or not _is_npc_seat(g, idx):
            break
        action = _npc_choose(g, rng)
        if action is None:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)
        actor = g["commander"] if g["players"][idx].get("jarvis") \
            else idx
        if apply_action(g, actor, action, rng=rng):
            break
        if on_step is not None:
            on_step(g)
    if events is not None:
        events.extend(g["events"][-6:])
    return g


RULES = (
    "🚀 <b>The Crew: The Quest for Planet Nine</b> (2-5 players) — "
    "co-operative trick-taking: win together or lose together.\n"
    "• 40 cards: blue/green/pink/yellow 1-9 plus rockets 1-4 "
    "(trump). All cards are dealt; whoever holds rocket 4 is "
    "<b>commander</b>, picks a task first and leads the first "
    "trick.\n"
    "• <b>Tasks</b>: task cards are laid out and taken one each, "
    "clockwise from the commander. You complete your task by "
    "winning the trick that contains that exact card. If anyone "
    "else wins it, the mission fails at once. Order tokens: "
    "1-5 must finish in that order, &gt; before &gt;&gt; before "
    "&gt;&gt;&gt;, Ω last.\n"
    "• <b>Tricks</b>: follow suit if you can (rockets are their "
    "own suit and trump). Highest rocket, else highest of the led "
    "suit, wins and leads next. No obligation to win.\n"
    "• <b>Communication</b>: once per mission, before a trick "
    "(never during), reveal a colour card that is your highest / "
    "lowest / only card of its suit — the token position says "
    "which (dead-zone missions: always middle). Never a rocket.\n"
    "• <b>Distress signal</b>: once per mission, before the first "
    "trick, everyone passes one non-rocket card to a neighbour.\n"
    "• Missions 1-15 of the logbook: fail and you retry (attempts "
    "counted), succeed and you move on. 2 players get JARVIS, a "
    "dummy third crew member whose face-up cards the commander "
    "plays.\n"
    "🌊 <b>Mission Deep Sea mode</b> (lobby toggle): the "
    "successor game. Submarines are trump, submarine 4 is "
    "captain. Each mission draws task cards until their "
    "difficulties (for your crew size) total the mission "
    "difficulty exactly; tasks are things like \"win no 9s\", "
    "\"win exactly 2 tricks\" or \"win the pink 7\", taken "
    "clockwise from the captain (passing only if there are fewer "
    "tasks than crew). Communication is the sonar token (top = "
    "highest, middle = only, bottom = lowest of its suit), with "
    "currents / rapture / unfamiliar-terrain variants in later "
    "missions. 32 logbook missions; 2 players get Tonoja.\n"
    "Commands: /thecrew /thecrew_join /thecrew_join_npc "
    "/thecrew_start /thecrew_act &lt;action&gt; /thecrew_cancel "
    "/thecrew_rules /thecrew_rematch — or tap the cards in the "
    "Mini App."
)
