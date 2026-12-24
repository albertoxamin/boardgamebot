"""Popcorn engine - pure logic, no Telegram, no I/O (stdlib only).

Rules checked against the official Iello rulebook
(sources/popcorn/rulebook.pdf) and the Board Game Arena rules summary.
Art from the BGA table metadata is stored in sources/popcorn/bga/.
"""
import html
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 4
ROUNDS = 9
COLORS = ("red", "blue", "yellow", "green")
COLOR_ICONS = {"red": "🔴", "blue": "🔵", "yellow": "🟡", "green": "🟢", "white": "⚪"}
ACTION_ICONS = {
    "money": "💵", "popcorn": "🍿", "audience": "📈", "ad": "📣",
    "extra": "🎬", "guest": "🎟️", "reserve": "↩️", "award": "🏆",
    "any": "🎲", "white": "⚪", "recover": "🔄",
}
ACTION_NAMES = {
    "money": "gain ${n}", "popcorn": "gain {n} Popcorn",
    "audience": "increase audience", "ad": "place an Advertising token",
    "extra": "use another Movie action", "guest": "draw a Guest to a seat",
    "reserve": "return a Guest to the reserve", "award": "draw 2 Awards, keep 1",
    "any": "gain a Guest of any color", "white": "give a white Guest to a bag",
    "recover": "return a Guest from the exit to the bag",
}

# FB-0173: the real 48 movie cards from the BGA sheet (POP_Movies.jpg,
# 6x9 grid, cell = sheet index). Indices 0-3 are the 4 Starting Movies
# (one per colour, no price, no showing bonus); 4-47 are the market deck.
# Each entry: (title, colour, cost, [(action, n), ...], (seats, action, n)
# showing bonus or None). Actions read off the cards' left strips, bonuses
# off the bottom bars; French Kiss's bonus (gain a Guest of its colour)
# cross-checked against the rulebook's worked example (p.10).
# Action kinds: money, popcorn, audience, extra (filmstrip), guest (draw
# and seat), recover (exit -> bag), reserve (cinema -> reserve, red X),
# award, ad (megaphone), any (gain a Guest of the movie's colour),
# white (white Guest to a bag).
_MOVIE_DATA = (
    ("Modern Love", "yellow", 0,
     (("audience", 0), ("any", 0), ("money", 2)), None),
    ("It's My War!", "red", 0,
     (("audience", 0), ("any", 0), ("money", 2)), None),
    ("End of the World", "green", 0,
     (("audience", 0), ("any", 0), ("money", 2)), None),
    ("Rosebud", "blue", 0,
     (("audience", 0), ("any", 0), ("money", 2)), None),
    ("Mister Giggles", "yellow", 0,
     (("reserve", 0), ("popcorn", 1), ("audience", 0)), None),
    ("Melancholy Charlie", "yellow", 0,
     (("popcorn", 1), ("any", 0), ("audience", 0)), None),
    ("Kangaroo Man", "yellow", 1,
     (("money", 1), ("popcorn", 1), ("any", 0), ("money", 2)),
     (1, "audience", 0)),
    ("The Kids", "yellow", 1,
     (("white", 0), ("any", 0), ("money", 2), ("audience", 0)),
     (2, "popcorn", 1)),
    ("What a Bunch of Idiots 3", "yellow", 2,
     (("money", 1), ("popcorn", 2), ("reserve", 0), ("audience", 0)),
     (2, "any", 0)),
    ("School of Zombies", "yellow", 2,
     (("any", 0), ("money", 1), ("popcorn", 2), ("award", 0)),
     (1, "recover", 0)),
    ("Do Re Mi Fa So", "yellow", 3,
     (("popcorn", 1), ("recover", 0), ("any", 0), ("audience", 0)),
     (2, "money", 1)),
    ("French Kiss", "yellow", 3,
     (("money", 2), ("popcorn", 2), ("recover", 0), ("audience", 0)),
     (1, "any", 0)),
    ("28 in the Family", "yellow", 4,
     (("guest", 0), ("popcorn", 2), ("audience", 0), ("money", 2)),
     (3, "award", 0)),
    ("Pew Pew", "yellow", 4,
     (("money", 3), ("guest", 0), ("award", 0), ("any", 0)),
     (3, "audience", 0)),
    ("The Fire Princess", "yellow", 5,
     (("money", 3), ("audience", 0), ("popcorn", 3), ("any", 0)),
     (3, "popcorn", 2)),
    ("The Man with the Money", "red", 0,
     (("money", 1), ("any", 0), ("popcorn", 3)), None),
    ("Barbacus", "red", 0,
     (("guest", 0), ("money", 1), ("award", 0)), None),
    ("The Fury of the Serpent", "red", 1,
     (("recover", 0), ("popcorn", 2), ("money", 2), ("audience", 0)),
     (1, "popcorn", 1)),
    ("The Cursed Package", "red", 1,
     (("popcorn", 2), ("recover", 0), ("money", 2), ("any", 0)),
     (2, "reserve", 0)),
    ("The World After", "red", 2,
     (("money", 1), ("any", 0), ("popcorn", 2), ("audience", 0)),
     (1, "money", 1)),
    ("The Volcano", "red", 2,
     (("money", 2), ("any", 0), ("guest", 0), ("popcorn", 2)),
     (2, "audience", 0)),
    ("Unknown Destination", "red", 3,
     (("reserve", 0), ("popcorn", 2), ("any", 0), ("money", 2)),
     (2, "award", 0)),
    ("Gentleman Driver", "red", 3,
     (("popcorn", 1), ("white", 0), ("popcorn", 3), ("any", 0)),
     (1, "popcorn", 2)),
    ("Final Laps", "red", 4,
     (("white", 0), ("popcorn", 2), ("money", 3), ("award", 0)),
     (3, "popcorn", 2)),
    ("Elite Pilot", "red", 4,
     (("reserve", 0), ("popcorn", 3), ("guest", 0), ("any", 0)),
     (3, "audience", 0)),
    ("Vroom 8", "red", 5,
     (("money", 4), ("any", 0), ("popcorn", 2), ("popcorn", 4)),
     (3, "recover", 0)),
    ("Frank & Einstein", "green", 0,
     (("white", 0), ("money", 2), ("any", 0)), None),
    ("The Barbarian", "green", 0,
     (("guest", 0), ("money", 2), ("reserve", 0)), None),
    ("Revenge of the Diplodocus", "green", 1,
     (("money", 2), ("popcorn", 1), ("reserve", 0), ("audience", 0)),
     (2, "recover", 0)),
    ("Mountain Hotel", "green", 1,
     (("white", 0), ("recover", 0), ("any", 0), ("popcorn", 1)),
     (1, "money", 2)),
    ("Badman", "green", 2,
     (("recover", 0), ("money", 3), ("reserve", 0), ("popcorn", 2)),
     (1, "any", 0)),
    ("King of Tokyo", "green", 2,
     (("popcorn", 1), ("white", 0), ("money", 3), ("any", 0)),
     (2, "popcorn", 3)),
    ("Monster in the Ship", "green", 3,
     (("reserve", 0), ("popcorn", 2), ("money", 4), ("any", 0)),
     (1, "audience", 0)),
    ("Witches Cheerleaders", "green", 3,
     (("any", 0), ("money", 3), ("audience", 0), ("white", 0)),
     (2, "award", 0)),
    ("Abracadab'", "green", 4,
     (("guest", 0), ("popcorn", 2), ("any", 0), ("money", 3)),
     (3, "money", 2)),
    ("Eliminator 4", "green", 4,
     (("guest", 0), ("money", 3), ("audience", 0), ("popcorn", 3)),
     (3, "award", 0)),
    ("Intergalactic", "green", 5,
     (("recover", 0), ("popcorn", 2), ("award", 0), ("money", 4)),
     (3, "popcorn", 4)),
    ("Henrietta", "blue", 0,
     (("money", 2), ("any", 0), ("white", 0)), None),
    ("Me", "blue", 0,
     (("reserve", 0), ("guest", 0), ("money", 4)), None),
    ("5, 6, 7, 8...", "blue", 1,
     (("popcorn", 1), ("money", 2), ("any", 0), ("guest", 0)),
     (1, "audience", 0)),
    ("Joe Joe", "blue", 1,
     (("popcorn", 1), ("any", 0), ("money", 3), ("award", 0)),
     (2, "popcorn", 2)),
    ("The Neurotic Detective", "blue", 2,
     (("money", 1), ("popcorn", 1), ("popcorn", 3), ("award", 0)),
     (1, "any", 0)),
    ("Objection!", "blue", 2,
     (("reserve", 0), ("money", 2), ("any", 0), ("money", 4)),
     (2, "award", 0)),
    ("Big Spenders", "blue", 3,
     (("money", 2), ("popcorn", 2), ("recover", 0), ("award", 0)),
     (1, "money", 2)),
    ("Control Z", "blue", 3,
     (("any", 0), ("money", 3), ("award", 0), ("white", 0)),
     (2, "audience", 0)),
    ("Rohan & Yuna", "blue", 4,
     (("any", 0), ("popcorn", 3), ("award", 0), ("audience", 0)),
     (3, "money", 2)),
    ("Adrian", "blue", 4,
     (("money", 3), ("popcorn", 2), ("audience", 0), ("award", 0)),
     (3, "any", 0)),
    ("The Godmother", "blue", 5,
     (("recover", 0), ("award", 0), ("money", 3), ("audience", 0)),
     (3, "popcorn", 3)),
)

# FB-0173: the real 28 theater tiles from the BGA sheet (POP_Theaters.png,
# 4x8 grid, cell = sheet index). Entry: (size, cost, [(seat colour, kind, n)]).
# Seat kinds use the same vocabulary as movie actions. Real costs: 1-seat
# $2-$5, 2-seat $4-$6, 3-seat $7-$9 (8/12/8 tiles).
THEATER_TILES = (
    (1, 3, (("gray", "money", 2),)),
    (1, 2, (("gray", "popcorn", 1),)),
    (1, 3, (("red", "popcorn", 2),)),
    (1, 2, (("yellow", "guest", 0),)),
    (1, 2, (("blue", "money", 3),)),
    (1, 3, (("green", "reserve", 0),)),
    (1, 5, (("gray", "money", 3),)),
    (1, 2, (("gray", "money", 1),)),
    (2, 5, (("green", "money", 2), ("gray", "extra", 0))),
    (2, 6, (("yellow", "popcorn", 2), ("gray", "extra", 0))),
    (2, 6, (("blue", "popcorn", 2), ("gray", "extra", 0))),
    (2, 5, (("red", "money", 2), ("gray", "extra", 0))),
    (2, 4, (("blue", "popcorn", 1), ("gray", "money", 2))),
    (2, 6, (("red", "guest", 0), ("gray", "extra", 0))),
    (2, 4, (("yellow", "reserve", 0), ("gray", "money", 2))),
    (2, 5, (("green", "guest", 0), ("gray", "extra", 0))),
    (2, 4, (("yellow", "extra", 0), ("yellow", "money", 2))),
    (2, 5, (("red", "extra", 0), ("red", "popcorn", 2))),
    (2, 4, (("blue", "extra", 0), ("green", "recover", 0))),
    (2, 5, (("green", "extra", 0), ("blue", "popcorn", 2))),
    (3, 8, (("blue", "money", 3), ("gray", "reserve", 0), ("gray", "extra", 0))),
    (3, 8, (("green", "recover", 0), ("gray", "money", 2), ("gray", "extra", 0))),
    (3, 9, (("red", "guest", 0), ("gray", "extra", 0), ("gray", "popcorn", 1))),
    (3, 9, (("yellow", "popcorn", 2), ("gray", "extra", 0), ("gray", "money", 2))),
    (3, 7, (("yellow", "recover", 0), ("red", "money", 3), ("gray", "extra", 0))),
    (3, 8, (("green", "popcorn", 1), ("green", "popcorn", 2), ("gray", "extra", 0))),
    (3, 7, (("yellow", "money", 3), ("red", "reserve", 0), ("gray", "extra", 0))),
    (3, 8, (("blue", "guest", 0), ("blue", "popcorn", 2), ("gray", "extra", 0))),
)

# FB-0173: the real 26 award cards from the rulebook (p.12) and the BGA
# sheet (POP_Awards.jpg, 3x9 grid; sheet cell = id + 1, cell 0 is the back).
# Entry: (code, name, kind, value, points). Points are per unit for the
# counting kinds; _award_score returns the total Popcorn the award is worth
# for that player (awards score per player, not contested). "movies" below
# means all movies the player owns (archived + showing, starting movies
# included except where the rulebook says otherwise); "guests" means bag +
# exit; "seats" means coloured seats on the player's theater tiles.
AWARD_KINDS = (
    ("filmpair_rb", "Red & Blue Films", "film_pair", ("red", "blue"), 2),
    ("filmpair_gb", "Green & Blue Films", "film_pair", ("green", "blue"), 2),
    ("filmpair_gy", "Green & Yellow Films", "film_pair", ("green", "yellow"), 2),
    ("filmpair_ry", "Red & Yellow Films", "film_pair", ("red", "yellow"), 2),
    ("filmset4", "Four Genres", "film_set4", None, 4),
    ("guestpair_gr", "Green & Red Guests", "guest_pair", ("green", "red"), 2),
    ("guestpair_yb", "Yellow & Blue Guests", "guest_pair", ("yellow", "blue"), 2),
    ("guestpair_gb", "Green & Blue Guests", "guest_pair", ("green", "blue"), 2),
    ("guestpair_ry", "Red & Yellow Guests", "guest_pair", ("red", "yellow"), 2),
    ("guestset4", "Full House", "guest_set4", None, 5),
    ("guestsfew", "Small Crowd", "guests_few", None, 0),
    ("cheapfilm", "Cheap Films", "cheap_film", None, 1),
    ("priceyfilm", "Expensive Films", "pricey_film", None, 2),
    ("theater3", "Big Theaters", "theater3", None, 2),
    ("seatpair_gy", "Green & Yellow Seats", "seat_pair", ("green", "yellow"), 3),
    ("seatpair_gr", "Green & Red Seats", "seat_pair", ("green", "red"), 3),
    ("seatpair_br", "Blue & Red Seats", "seat_pair", ("blue", "red"), 3),
    ("seatpair_by", "Blue & Yellow Seats", "seat_pair", ("blue", "yellow"), 3),
    ("seatset4", "Four Seats", "seat_set4", None, 6),
    ("audience6", "Big Audience", "audience6", None, 4),
    ("whiteguests", "No White Guests", "white_guests", None, 0),
    ("set_blue", "Blue Set", "colour_set", "blue", 4),
    ("set_red", "Red Set", "colour_set", "red", 4),
    ("set_green", "Green Set", "colour_set", "green", 4),
    ("set_yellow", "Yellow Set", "colour_set", "yellow", 4),
    ("filmsame4", "Same Colour Films", "film_same4", None, 5),
)
AWARDS = tuple({"id": i, "code": code, "name": name, "kind": kind,
                "value": value, "points": points}
               for i, (code, name, kind, value, points) in enumerate(AWARD_KINDS))

RULES = """🍿 <b>Popcorn rules</b> (2-4 players, bag-building): run a cinema, show the right movies to the right Guests, and finish with the most Popcorn.
• <b>Round:</b> Buying &amp; Advertising in turn order, then simultaneous Showings, then Theatrical Run / New Lineup. On your Buying turn you may buy 1 movie, buy 1 theater (not on your first turn), and activate Advertising tokens in any order. End with ✅ Done.
• <b>Showings:</b> draw as many Guests as your audience track (starts at 3), place them in theaters showing a movie (seat #1 before #2, etc.; extras go to your exit zone), then activate each Guest in seat order: Seat action, then Movie action if their color matches the movie, then exit. Gray seats work for anyone; colored seats need a matching Guest. Each Movie action is usable once per round; one action is covered each round by the Lobby slider.
• <b>Bag:</b> when you must draw and the bag is empty, shuffle your exit zone into the bag and keep drawing. Movies matching the theater's seat count give an immediate Showing bonus; Premiers cost +$2 and add a Guest of that color.
• <b>Scoring:</b> kept Popcorn + 1 Popcorn per $5 + Theater trophies (highest total cost of 3 theaters: 5/3 Popcorn with 3-4 players, 3 with 2 players) + Award cards. Ties: fewest archived movies, then shared victory.
• Commands: /popcorn (create), /popcorn_join, /popcorn_join_npc, /popcorn_start, /popcorn_move &lt;button-code&gt;, /popcorn_rules, /popcorn_cancel, /popcorn_rematch. Moves use the board buttons or the Mini App; the 🎥 How to play button opens the video tutorial."""


def _action(kind, n=0):
    return {"k": kind, "n": int(n)}


def _movie_from_data(i):
    title, color, cost, actions, bonus = _MOVIE_DATA[i]
    return {"id": i, "title": title, "color": color, "cost": cost,
            "seats": bonus[0] if bonus else 0,
            "actions": [_action(k, n) for k, n in actions],
            "bonus": _action(bonus[1], bonus[2]) if bonus else _action("money", 0),
            "starting": i < 4}


def _build_movies(rnd):
    # FB-0173: the market deck is the real 44 cards (_MOVIE_DATA[4:]);
    # indices 0-3 are the 4 Starting Movies, dealt separately.
    cards = [_movie_from_data(i) for i in range(4, len(_MOVIE_DATA))]
    rnd.shuffle(cards)
    return cards


def _build_starting_movies():
    out = {}
    for i in range(4):
        card = _movie_from_data(i)
        card["starting"] = True
        out[card["color"]] = card
    return out


STARTING_MOVIES = _build_starting_movies()


def _build_theater_tiles(rnd):
    # FB-0173: the real 28 theater tiles (THEATER_TILES, sheet order =
    # BGA cell index), grouped by size and shuffled within each size.
    tiles = {}
    for size in (1, 2, 3):
        group = []
        for idx, (tsize, cost, seats) in enumerate(THEATER_TILES):
            if tsize != size:
                continue
            group.append({"id": idx, "size": size, "cost": cost,
                          "seats": [{"c": c, "a": _action(k, n)}
                                    for c, k, n in seats]})
        rnd.shuffle(group)
        tiles[size] = group
    return tiles


def _build_deck(rnd):
    awards = list(AWARDS)
    rnd.shuffle(awards)
    return awards


def name_of(g, user_id):
    return next((p["name"] for p in g["players"] if p["user_id"] == user_id), "player")


def new_player(user_id, name):
    return {"user_id": int(user_id), "name": name, "npc": False, "money": 0,
            "popcorn": 0, "audience": 3, "bag": [], "exit": [],
            "theaters": [], "archived": [], "awards": [], "premiers": 0,
            "ads": 3, "ads_board": [], "turns": 0, "color": "red"}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": int(chat_id), "created_by": int(creator_id),
            "players": [new_player(creator_id, creator_name)],
            "phase": "lobby", "round": 0, "current": 0, "buy_pos": 0,
            "first_player": 0, "market": {}, "deck": [], "awards": [],
            "tile_deck": [], "reserve": {}, "pending": None, "final_round": None,
            "winner": None, "log": [], "board_message_id": None,
            "chat_type": "private"}


def _rng(g):
    return g.get("_rng") or random


def _remember(g, events, before):
    g.setdefault("log", []).extend(events[before:])
    g["log"] = g["log"][-40:]


def _draw_movie(g, events, rnd=None):
    rnd = rnd or _rng(g)
    if not g["movie_deck"]:
        g["movie_deck"] = list(g["movie_discard"])
        g["movie_discard"] = []
        rnd.shuffle(g["movie_deck"])
        if not g["movie_deck"]:
            g["movie_deck"] = [c["id"] for c in _build_movies(rnd)]
            rnd.shuffle(g["movie_deck"])
    cid = g["movie_deck"].pop()
    if cid == g.get("final_card") and not g.get("final_round"):
        g["final_round"] = g["round"] + 1
        events.append("🎬 Final Showing revealed - this is the last round!")
    return cid


def _card(g, cid):
    if cid is None:
        return {"id": None, "title": "Empty", "color": "", "cost": 0,
                "seats": 0, "actions": [], "bonus": _action("money", 0)}
    if isinstance(cid, dict):
        return cid
    card = g.get("movie_by_id", {}).get(cid)
    if isinstance(card, dict):
        return card
    return {"id": cid, "title": "Movie", "color": "red", "cost": 1,
            "seats": 1, "actions": [_action("money", 1)], "bonus": _action("popcorn", 1)}


def _refill_market(g, events, rnd=None):
    rnd = rnd or _rng(g)
    for row in ("features", "premiers"):
        while len(g["market"][row]) < 3:
            cid = _draw_movie(g, events, rnd)
            card = g.get("movie_by_id", {}).get(cid)
            if card is None:
                g["movie_discard"].append(cid)
                continue
            g["market"][row].append(cid)
    for size in (1, 2, 3):
        while len(g["market"]["tiles"][size]) < 3 and g["tile_deck"][size]:
            g["market"]["tiles"][size].append(g["tile_deck"][size].pop())


def _draw_award(g):
    if not g["awards"]:
        return None
    return g["awards"].pop()


def _player_movies(g, p):
    # All movies the player owns: showing + archived (starting movies
    # included — only Cheap Films excludes them, per the rulebook).
    movies = []
    for t in p["theaters"]:
        m = t.get("movie")
        if isinstance(m, dict) and m.get("title"):
            movies.append(m)
    for mid in p.get("archived", []):
        # Only real cards count: _card() invents a fallback for unknown
        # ids, which would otherwise count as a red $1 movie.
        if mid in g.get("movie_by_id", {}):
            movies.append(_card(g, mid))
    return movies


def _player_guests(p):
    return list(p["bag"]) + list(p["exit"])


def _player_seats(p):
    return [s["c"] for t in p["theaters"] for s in t.get("seats", [])]


def _award_score(g, award, p):
    # FB-0173: scoring for the real 26 award cards (rulebook p.12).
    # "movies" = showing + archived, "guests" = bag + exit, "seats" =
    # coloured seats on the player's theater tiles. Points are per unit
    # (per pair / per set) unless the card says otherwise.
    kind = award["kind"]
    points = award.get("points", 0)
    movies = _player_movies(g, p)
    guests = _player_guests(p)
    seats = _player_seats(p)

    def count(items, color):
        return sum(1 for x in items if x == color)

    if kind == "film_pair":
        c1, c2 = award["value"]
        return min(count([m["color"] for m in movies], c1),
                   count([m["color"] for m in movies], c2)) * points
    if kind == "film_set4":
        return min(count([m["color"] for m in movies], c) for c in COLORS) * points
    if kind == "guest_pair":
        c1, c2 = award["value"]
        return min(count(guests, c1), count(guests, c2)) * points
    if kind == "guest_set4":
        return min(count(guests, c) // 2 for c in COLORS) * points
    if kind == "guests_few":
        n = len(guests)
        return 5 if n <= 6 else 3 if n <= 8 else 0
    if kind == "cheap_film":
        return sum(1 for m in movies
                   if m.get("cost", 99) <= 1 and not m.get("starting")) * points
    if kind == "pricey_film":
        return sum(1 for m in movies if m.get("cost", 0) >= 4) * points
    if kind == "theater3":
        return sum(1 for t in p["theaters"] if t["size"] == 3) * points
    if kind == "seat_pair":
        c1, c2 = award["value"]
        return min(count(seats, c1), count(seats, c2)) * points
    if kind == "seat_set4":
        return min(count(seats, c) for c in COLORS) * points
    if kind == "audience6":
        return points if p["audience"] >= 6 else 0
    if kind == "white_guests":
        n = count(guests, "white")
        return 7 if n == 0 else 4 if n <= 2 else 0
    if kind == "colour_set":
        c = award["value"]
        return min(count(guests, c) // 2,
                   count([m["color"] for m in movies], c) // 2,
                   count(seats, c) // 2) * points
    if kind == "film_same4":
        return sum(count([m["color"] for m in movies], c) // 4
                   for c in COLORS) * points
    return 0


def _give_award(g, p, events):
    a = _draw_award(g)
    b = _draw_award(g)
    choices = [x for x in (a, b) if x]
    if not choices:
        return
    best = max(choices, key=lambda x: _award_score(g, x, p))
    p["awards"].append(best["id"])
    for x in choices:
        if x["id"] != best["id"]:
            g.setdefault("award_discard", []).append(x["id"])
    events.append(f"🏆 {p['name']} kept {best['name']}.")


def _take_guest(g, color, events, actor=None):
    if g["reserve"].get(color, 0) > 0:
        g["reserve"][color] -= 1
        return color
    order = list(range(len(g["players"])))
    if actor is not None:
        order = [i for i in order if i != actor] + [actor]
    for i in order:
        if color in g["players"][i]["exit"]:
            g["players"][i]["exit"].remove(color)
            events.append(f"🎟️ {g['players'][i]['name']} gave a {COLOR_ICONS.get(color, '')} Guest to {g['players'][actor]['name'] if actor is not None else 'the cinema'}.")
            return color
    return None


def _start_game_setup(g, events, rnd):
    n = len(g["players"])
    cards = _build_movies(rnd)
    g["movie_by_id"] = {c["id"]: c for c in cards}
    g["movie_by_id"].update({m["id"]: m for m in STARTING_MOVIES.values()})
    g["movie_deck"] = [c["id"] for c in cards]
    rnd.shuffle(g["movie_deck"])
    under = 10 if n == 2 else 5
    g["final_card"] = g["movie_deck"][under]
    g["movie_discard"] = []
    g["tile_deck"] = _build_theater_tiles(rnd)
    g["awards"] = _build_deck(rnd)
    g["award_discard"] = []
    g["reserve"] = {c: 2 for c in COLORS}
    g["market"] = {"features": [], "premiers": [],
                   "tiles": {1: [], 2: [], 3: []}}
    g["round"] = 1
    g["first_player"] = 0
    g["final_round"] = None
    g["winner"] = None
    g["log"] = []
    g["pending"] = None
    for i, p in enumerate(g["players"]):
        start_color = COLORS[i % 4]
        p.update(money=5 + i, popcorn=0, audience=3, archived=[], awards=[],
                 premiers=0, ads=3, ads_board=[], turns=0, color=start_color)
        bag = ["white"] * 5 + list(COLORS) + [start_color]
        rnd.shuffle(bag)
        p["bag"] = bag
        p["exit"] = list(COLORS)
        p["theaters"] = [{"size": 1, "tile": None, "seats": [{"c": "gray", "a": _action("money", 1)}],
                          "movie": STARTING_MOVIES[start_color], "slider": 0,
                          "used": []}]
        _give_award(g, p, events)
    _refill_market(g, events, rnd)
    events.append(f"🍿 Popcorn started! {n} cinemas open with $5-$8 and 10 Guests each.")
    _start_buy(g, events)


def start_game(g, events=None, rng=None):
    if g["phase"] != "lobby":
        return "game already started"
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return f"Popcorn needs {MIN_PLAYERS}-{MAX_PLAYERS} players"
    ev = events if events is not None else []
    before = len(ev)
    rnd = rng or _rng(g)
    _start_game_setup(g, ev, rnd)
    _remember(g, ev, before)
    return None


def _order(g):
    n = len(g["players"])
    return [(g["first_player"] + i) % n for i in range(n)]


def _start_buy(g, events):
    g["phase"] = "buy"
    g["buy_pos"] = 0
    g["current"] = _order(g)[0]
    g["pending"] = None
    for p in g["players"]:
        p["bought_movie"] = False
        p["bought_theater"] = False
    events.append(f"🛒 Round {g['round']} buying: {g['players'][g['current']]['name']} starts.")


def current_index(g):
    if g["phase"] == "buy":
        return g["current"]
    if g["phase"] == "show":
        if g.get("pending") and g["pending"].get("kind") == "place":
            return g["pending"]["by"]
        order = _order(g)
        pos = g.get("show_pos", 0)
        return order[pos] if pos < len(order) else None
    return None


def _movie_in_market(g, mid):
    for row in ("features", "premiers"):
        if mid in g["market"][row]:
            return row
    return None


def _draw_from_bag(g, p, count, events):
    out = []
    while len(out) < count:
        if p["bag"]:
            out.append(p["bag"].pop())
            continue
        if p["exit"]:
            p["bag"] = list(p["exit"])
            p["exit"] = []
            _rng(g).shuffle(p["bag"])
            events.append(f"🔄 {p['name']} refilled the bag from the exit zone.")
            continue
        break
    return out


def _start_show(g, events):
    g["phase"] = "show"
    g["show_pos"] = 0
    g["show_order"] = _order(g)
    g["current"] = g["show_order"][0]
    events.append("🎬 Showings begin - draw and seat your Guests.")
    _next_show(g, events)


def _next_show(g, events):
    order = g.get("show_order") or _order(g)
    while g["show_pos"] < len(order):
        idx = order[g["show_pos"]]
        p = g["players"][idx]
        guests = _draw_from_bag(g, p, p["audience"], events)
        if not guests:
            events.append(f"🎟️ {p['name']} has no Guests to show.")
            g["show_pos"] += 1
            continue
        g["pending"] = {"kind": "place", "by": idx, "guests": guests}
        g["current"] = idx
        events.append(f"🎟️ {p['name']} draws {len(guests)} Guests: " +
                      " ".join(COLOR_ICONS.get(c, "⚪") for c in guests))
        return
    _end_round(g, events)


def _free_seat(t, start=0):
    for i in range(start, len(t["seats"])):
        if t["seats"][i]["c"] not in COLORS and t["seats"][i]["c"] != "gray":
            continue
        if t["seats"][i].get("guest") is None:
            return i
    return None


def pending_options(g, idx=None):
    pend = g.get("pending")
    if not pend or pend.get("kind") != "place":
        return []
    if idx is not None and pend.get("by") != idx:
        return []
    out = []
    for color in dict.fromkeys(pend["guests"]):
        for s, t in enumerate(g["players"][pend["by"]]["theaters"]):
            if not isinstance(t["movie"], dict):
                continue
            seat = _free_seat(t)
            if seat is None:
                continue
            out.append({"label": f"{COLOR_ICONS.get(color, '⚪')} → Theater {s + 1}, seat {seat + 1}",
                        "value": f"{color}:{s}", "color": color, "slot": s})
    return out


def _available_movie_actions(t):
    movie = t["movie"]
    actions = movie.get("actions", [])
    # FB-0173: movies have 3 or 4 actions; the lobby slider covers one
    # more (from the bottom of the strip) each round, so the first
    # len(actions) - slider actions are available.
    count = max(0, len(actions) - min(len(actions), t.get("slider", 0)))
    return [(i, a) for i, a in enumerate(actions[:count])
            if i not in t.get("used", [])]


def _apply_action(g, actor, action, n, t, events, depth=0):
    if depth > 8:
        return
    p = g["players"][actor]
    kind = action.get("k")
    if kind == "money":
        amount = max(1, action.get("n") or 1)
        p["money"] += amount
        events.append(f"💵 {p['name']} gains ${amount}.")
    elif kind == "popcorn":
        amount = max(1, action.get("n") or 1)
        p["popcorn"] += amount
        events.append(f"🍿 {p['name']} gains {amount} Popcorn.")
    elif kind == "audience":
        p["audience"] = min(7, p["audience"] + 1)
        events.append(f"📈 {p['name']}'s audience grows to {p['audience']}.")
    elif kind == "ad":
        if p["ads"] > 0:
            p["ads"] -= 1
            color = _card(g, t["movie"])["color"]
            p["ads_board"].append({"kind": "color", "color": color})
            events.append(f"📣 {p['name']} places an Advertising token.")
    elif kind == "guest":
        guests = _draw_from_bag(g, p, 1, events)
        if guests:
            seat = _free_seat(t, 1) if t.get("current_seat", 0) >= 0 else None
            if seat is None:
                p["exit"].append(guests[0])
                events.append(f"🎟️ Extra Guest goes to {p['name']}'s exit zone.")
            else:
                t["seats"][seat]["guest"] = guests[0]
                events.append(f"🎟️ {p['name']} seats a new Guest.")
    elif kind == "reserve":
        victim = p["exit"][0] if p["exit"] else None
        if victim is None:
            for tt in p["theaters"]:
                for seat in tt["seats"]:
                    if seat.get("guest"):
                        victim = seat.pop("guest")
                        break
                if victim:
                    break
        if victim:
            g["reserve"][victim] = g["reserve"].get(victim, 0) + 1
            events.append(f"↩️ {p['name']} returns a Guest to the reserve.")
    elif kind == "recover":
        # FB-0173: "Add 1 Guest from your exit zone to your bag"
        # (rulebook). The engine takes the first one, as it does for
        # the reserve action's automatic pick.
        if p["exit"]:
            got = p["exit"].pop(0)
            p["bag"].append(got)
            events.append(f"🔄 {p['name']} recovers a {COLOR_ICONS.get(got, '')} Guest to the bag.")
    elif kind == "award":
        _give_award(g, p, events)
    elif kind == "any":
        color = _card(g, t["movie"])["color"]
        got = _take_guest(g, color, events, actor)
        if got:
            p["bag"].append(got)
            events.append(f"🎟️ {p['name']} adds a {COLOR_ICONS.get(got, '')} Guest to the bag.")
    elif kind == "white":
        white = None
        if g["reserve"].get("white", 0) > 0:
            g["reserve"]["white"] -= 1
            white = "white"
        elif "white" in p["exit"]:
            p["exit"].remove("white")
            white = "white"
        else:
            for tt in p["theaters"]:
                for seat in tt["seats"]:
                    if seat.get("guest") == "white":
                        seat["guest"] = None
                        white = "white"
                        break
                if white:
                    break
        if white:
            others = [i for i in range(len(g["players"])) if i != actor]
            target = min(others, key=lambda i: len(g["players"][i]["bag"])) if others else actor
            g["players"][target]["bag"].append("white")
            events.append(f"⚪ {p['name']} gives a white Guest to {g['players'][target]['name']}'s bag.")
    elif kind == "extra":
        avail = _available_movie_actions(t)
        if avail:
            i, nxt = max(avail, key=lambda item: (item[1]["k"] == "popcorn",
                                                  item[1]["k"] == "audience",
                                                  item[1]["k"] == "money",
                                                  item[1].get("n", 0)))
            t["used"].append(i)
            _apply_action(g, actor, nxt, n, t, events, depth + 1)


def _resolve_show(g, idx, events):
    p = g["players"][idx]
    for ti, t in enumerate(p["theaters"]):
        if not isinstance(t["movie"], dict):
            continue
        movie = t["movie"]
        for si in range(len(t["seats"])):
            if si >= len(t["seats"]):
                break
            seat = t["seats"][si]
            guest = seat.get("guest")
            if not guest:
                continue
            t["current_seat"] = si
            if seat["c"] == "gray" or seat["c"] == guest:
                _apply_action(g, idx, seat["a"], seat["a"].get("n", 0), t, events)
            if guest == movie["color"]:
                avail = _available_movie_actions(t)
                if avail:
                    i, action = max(avail, key=lambda item: (
                        item[1]["k"] == "popcorn", item[1]["k"] == "audience",
                        item[1]["k"] == "money", item[1].get("n", 0)))
                    t["used"].append(i)
                    _apply_action(g, idx, action, action.get("n", 0), t, events)
            seat["guest"] = None
            # FB-0173: after activating, the Guest moves to the exit zone
            # (rulebook) so the bag can be refilled from it — the old code
            # dropped the Guest entirely and the bag ran dry.
            p["exit"].append(guest)
        t.pop("current_seat", None)
    events.append(f"🎬 {p['name']}'s showing is over.")


def _end_round(g, events):
    for p in g["players"]:
        for t in p["theaters"]:
            if isinstance(t["movie"], dict):
                # FB-0173: the slider moves one space per round with no
                # cap — a movie showing long enough has all its actions
                # (3 or 4) covered.
                t["slider"] = t.get("slider", 0) + 1
                t["used"] = []
    if g.get("final_round") == g["round"]:
        _finish_game(g, events)
        return
    g["market"]["features"] = list(g["market"]["premiers"])
    g["market"]["premiers"] = []
    for row in ("features", "premiers"):
        while len(g["market"][row]) < 3:
            mid = _draw_movie(g, events)
            if g.get("movie_by_id", {}).get(mid) is not None:
                g["market"][row].append(mid)
            else:
                g["movie_discard"].append(mid)
    for size in (1, 2, 3):
        while len(g["market"]["tiles"][size]) < 3 and g["tile_deck"][size]:
            g["market"]["tiles"][size].append(g["tile_deck"][size].pop())
    g["round"] += 1
    g["first_player"] = (g["first_player"] + 1) % len(g["players"])
    events.append(f"🔁 Round {g['round']} begins.")
    _start_buy(g, events)


def _finish_game(g, events):
    for p in g["players"]:
        p["popcorn"] += p["money"] // 5
        costs = sorted((t.get("cost", 0) for t in p["theaters"]), reverse=True)
        p["theater_cost"] = sum(costs[:3])
    costs = [p["theater_cost"] for p in g["players"]]
    top = max(costs)
    leaders = [i for i, c in enumerate(costs) if c == top]
    trophy = 5 if len(g["players"]) >= 3 else 3
    if len(leaders) == 1:
        g["players"][leaders[0]]["popcorn"] += trophy
        events.append(f"🏅 {g['players'][leaders[0]]['name']} wins the Theater trophy (+{trophy}).")
    elif len(g["players"]) >= 3:
        rest = sorted((c for c in costs if c != top), reverse=True)
        if rest and rest[0] < top:
            second = [i for i, c in enumerate(costs) if c == rest[0]]
            if len(second) == 1:
                g["players"][second[0]]["popcorn"] += 3
                events.append(f"🏅 {g['players'][second[0]]['name']} wins the second Theater trophy (+3).")
    for p in g["players"]:
        # FB-0173: each player scores their OWN awards (rulebook p.11-12:
        # "Reveal your seals and gain the corresponding Popcorn"). The old
        # contested best-only scoring was wrong for the real award cards.
        for aid in p["awards"]:
            if aid >= len(AWARDS):
                continue
            award = AWARDS[aid]
            value = _award_score(g, award, p)
            if value > 0:
                p["popcorn"] += value
                events.append(f"🏆 {p['name']} scores {value} from {award['name']}.")
    best = max(p["popcorn"] for p in g["players"])
    tied = [i for i, p in enumerate(g["players"]) if p["popcorn"] == best]
    if len(tied) > 1:
        tied.sort(key=lambda i: len(g["players"][i]["archived"]))
        best = g["players"][tied[0]]["popcorn"]
        tied = [i for i in tied if g["players"][i]["popcorn"] == best]
    g["winner"] = tied[0]
    g["shared"] = tied
    g["phase"] = "game_end"
    g["pending"] = None
    events.append(f"🏆 Final scores: " + ", ".join(
        f"{p['name']} {p['popcorn']}🍿" for p in g["players"]))


def _buy_movie(g, actor, params, events):
    p = g["players"][actor]
    if p.get("bought_movie"):
        return "you already bought a movie this turn"
    mid = params.get("movie")
    available = g["market"]["features"] + g["market"]["premiers"]
    if mid not in available and str(mid) not in [str(x) for x in available]:
        return "that movie is not available"
    if mid not in available:
        mid = next(x for x in available if str(x) == str(mid))
    try:
        slot = int(params.get("slot"))
    except (TypeError, ValueError):
        return "bad theater slot"
    if not 0 <= slot < len(p["theaters"]) or not p["theaters"][slot].get("size"):
        return "bad theater slot"
    card = _card(g, mid)
    row = _movie_in_market(g, mid)
    if not row:
        return "that movie is not available"
    cost = card["cost"] + (2 if row == "premiers" else 0)
    if p["money"] < cost:
        return f"need ${cost}"
    p["money"] -= cost
    g["market"][row].remove(mid)
    g["movie_discard"].append(mid)
    t = p["theaters"][slot]
    if isinstance(t["movie"], dict) and not t["movie"].get("starting"):
        p["archived"].append(t["movie"]["id"])
    t["movie"] = card
    t["slider"] = 0
    t["used"] = []
    p["bought_movie"] = True
    if row == "premiers":
        p["premiers"] += 1
        got = _take_guest(g, card["color"], events, actor)
        if got:
            p["bag"].append(got)
    if t["size"] == card["seats"]:
        _apply_action(g, actor, card["bonus"], card["bonus"].get("n", 0), t, events)
    events.append(f"🎬 {p['name']} shows {card['title']} in Theater {slot + 1} for ${cost}.")
    return None


def _buy_theater(g, actor, params, events):
    p = g["players"][actor]
    if p.get("bought_theater"):
        return "you already bought a theater this turn"
    if p["turns"] == 0 and g["round"] == 1:
        return "you cannot buy a theater on your first turn"
    tid = params.get("tile")
    slot = params.get("slot")
    try:
        slot = int(slot)
    except (TypeError, ValueError):
        return "bad theater slot"
    tile = None
    size = None
    for s in (1, 2, 3):
        for candidate in g["market"]["tiles"][s]:
            if str(candidate["id"]) == str(tid):
                tile = candidate
                size = s
                break
        if tile:
            break
    if tile is None:
        return "that theater is not available"
    if not 0 <= slot < 3:
        return "bad theater slot"
    if p["money"] < tile["cost"]:
        return f"need ${tile['cost']}"
    p["money"] -= tile["cost"]
    g["market"]["tiles"][size].remove(tile)
    first_right = slot == 2 and len(p["theaters"]) <= 2
    while len(p["theaters"]) <= slot:
        p["theaters"].append({"size": 0, "cost": 0, "tile": None, "seats": [], "movie": None,
                              "slider": 0, "used": []})
    old = p["theaters"][slot]
    movie = old["movie"] if old else None
    slider = old["slider"] if old else 0
    used = list(old.get("used", [])) if old else []
    if isinstance(movie, dict) and not movie.get("starting"):
        p["archived"].append(movie["id"])
    seats = [{"c": seat["c"], "a": seat["a"], "guest": None} for seat in tile["seats"]]
    theater = {"size": tile["size"], "cost": tile["cost"], "tile": tile["id"],
               "seats": seats, "movie": movie, "slider": slider, "used": used}
    if old:
        p["theaters"][slot] = theater
    else:
        p["theaters"].append(theater)
    p["bought_theater"] = True
    if first_right:
        p["audience"] = min(7, p["audience"] + 1)
        events.append(f"📈 {p['name']}'s audience grows to {p['audience']}.")
    events.append(f"🏛️ {p['name']} buys a {tile['size']}-seat theater for ${tile['cost']}.")
    return None


def _activate_ad(g, actor, params, events):
    p = g["players"][actor]
    if g["round"] == 1 and p["turns"] == 0:
        return "you cannot activate Advertising on your first turn"
    if not p["ads_board"]:
        return "no Advertising tokens on the board"
    idx = params.get("index", 0)
    try:
        idx = int(idx)
    except (TypeError, ValueError):
        return "bad Advertising token"
    if not 0 <= idx < len(p["ads_board"]):
        return "bad Advertising token"
    token = p["ads_board"].pop(idx)
    p["ads"] += 1
    if token["kind"] == "color":
        got = _take_guest(g, token["color"], events, actor)
        if got:
            p["bag"].append(got)
            events.append(f"📣 {p['name']} adds a {COLOR_ICONS.get(got, '')} Guest from Advertising.")
    else:
        white = None
        if g["reserve"].get("white", 0) > 0:
            g["reserve"]["white"] -= 1
            white = "white"
        if white:
            p["bag"].append(white)
            events.append("📣 Advertising adds a white Guest.")
    return None


def _place_guest(g, actor, params, events):
    pend = g.get("pending")
    if not pend or pend.get("kind") != "place" or pend.get("by") != actor:
        return "you have no Guests to place"
    color = params.get("color")
    if color not in pend["guests"]:
        return "that Guest was not drawn"
    try:
        slot = int(params.get("slot"))
    except (TypeError, ValueError):
        return "bad theater slot"
    if not 0 <= slot < len(g["players"][actor]["theaters"]):
        return "bad theater slot"
    t = g["players"][actor]["theaters"][slot]
    if not isinstance(t["movie"], dict):
        return "that theater has no movie"
    seat = _free_seat(t)
    if seat is None:
        return "that theater is full"
    t["seats"][seat]["guest"] = color
    pend["guests"].remove(color)
    if not pend["guests"]:
        g["pending"] = None
        _resolve_show(g, actor, events)
        g["show_pos"] += 1
        _next_show(g, events)
    return None


def _auto_place(g, actor, events):
    pend = g.get("pending")
    if not pend or pend.get("kind") != "place" or pend.get("by") != actor:
        return "you have no Guests to place"
    while pend["guests"]:
        color = pend["guests"][0]
        options = [o for o in pending_options(g, actor) if o["color"] == color]
        if not options:
            p = g["players"][actor]
            p["exit"].append(color)
            pend["guests"].remove(color)
            if not pend["guests"]:
                g["pending"] = None
                _resolve_show(g, actor, events)
                g["show_pos"] += 1
                _next_show(g, events)
            break
        movie_colors = [_card(g, t["movie"])["color"] if isinstance(t["movie"], dict) else ""
                        for t in g["players"][actor]["theaters"]]
        best = max(options, key=lambda o: (
            movie_colors[o["slot"]] == color,
            g["players"][actor]["theaters"][o["slot"]]["seats"][_free_seat(g["players"][actor]["theaters"][o["slot"]])]["c"] in ("gray", color)))
        err = _place_guest(g, actor, {"color": color, "slot": best["slot"]}, events)
        if err:
            return err
        pend = g.get("pending")
        if not pend or pend.get("kind") != "place":
            break
    return None


def act(g, actor, action, params=None, events=None):
    params = params or {}
    ev = events if events is not None else []
    before = len(ev)

    def finish(err):
        if err is None:
            _remember(g, ev, before)
        return err

    if not 0 <= actor < len(g["players"]):
        return "not in this game"
    if current_index(g) != actor:
        return "not your turn"
    if action == "done" and g["phase"] == "buy":
        p = g["players"][actor]
        p["turns"] += 1
        g["buy_pos"] += 1
        if g["buy_pos"] >= len(g["players"]):
            _start_show(g, ev)
        else:
            g["current"] = _order(g)[g["buy_pos"]]
        return finish(None)
    if g["phase"] == "buy":
        if action == "movie":
            return finish(_buy_movie(g, actor, params, ev))
        if action == "theater":
            return finish(_buy_theater(g, actor, params, ev))
        if action == "ad":
            return finish(_activate_ad(g, actor, params, ev))
    if g["phase"] == "show":
        if action == "place":
            return finish(_place_guest(g, actor, params, ev))
        if action == "auto":
            return finish(_auto_place(g, actor, ev))
    return "unknown action"


def apply_choice(g, actor, value, events=None):
    pend = g.get("pending")
    if not pend or pend.get("kind") != "place":
        return "no pending choice"
    try:
        color, slot = str(value).split(":", 1)
    except ValueError:
        return "bad choice"
    return act(g, actor, "place", {"color": color, "slot": slot}, events)


def _code_parts(code):
    body = code[1:]
    if body.startswith(":"):
        body = body[1:]
    parts = body.split(":", 1)
    return (parts[0], parts[1]) if len(parts) == 2 else ("", "")


def parse_code(code):
    code = str(code)
    if code == "d":
        return "done", {}
    if code == "auto":
        return "auto", {}
    if code.startswith("m") and ":" in code:
        mid, slot = _code_parts(code)
        return "movie", {"movie": mid, "slot": slot}
    if code.startswith("t") and ":" in code:
        tid, slot = _code_parts(code)
        return "theater", {"tile": tid, "slot": slot}
    if code.startswith("a") and code[1:].isdigit():
        return "ad", {"index": int(code[1:])}
    if code.startswith("p") and ":" in code:
        color, slot = _code_parts(code)
        color = {"r": "red", "b": "blue", "y": "yellow",
                 "g": "green", "w": "white"}.get(color, color)
        return "place", {"color": color, "slot": slot}
    return "", {}


def action_options(g, viewer_id=None):
    actor = current_index(g)
    me = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    if actor is None or (me is not None and me != actor and not g["players"][actor].get("npc")):
        return []
    out = []
    if g["phase"] == "buy":
        p = g["players"][actor]
        if not p.get("bought_movie"):
            for row in ("features", "premiers"):
                for mid in g["market"][row]:
                    card = _card(g, mid)
                    cost = card["cost"] + (2 if row == "premiers" else 0)
                    for slot, t in enumerate(p["theaters"]):
                        if not t.get("size"):
                            continue
                        label = f"🎬 {card['title']} {COLOR_ICONS.get(card['color'], '')} ${cost} → T{slot + 1}"
                        out.append({"label": label, "action": "movie",
                                    "params": {"movie": mid, "slot": slot},
                                    "code": f"m{mid}:{slot}"})
        if not p.get("bought_theater") and not (g["round"] == 1 and p["turns"] == 0):
            for size in (1, 2, 3):
                for tile in g["market"]["tiles"][size]:
                    for slot in range(min(3, len(p["theaters"]) + 1)):
                        label = f"🏛️ {tile['size']}-seat ${tile['cost']} → T{slot + 1}"
                        out.append({"label": label, "action": "theater",
                                    "params": {"tile": tile["id"], "slot": slot},
                                    "code": f"t{tile['id']}:{slot}"})
        for i, token in enumerate(p["ads_board"]):
            label = "📣 Activate "
            label += (COLOR_ICONS.get(token.get("color"), "") + " Guest"
                      if token.get("kind") == "color" else "white Guest token")
            out.append({"label": label, "action": "ad", "params": {"index": i},
                        "code": f"a{i}"})
        out.append({"label": "✅ Done", "action": "done", "params": {}, "code": "d"})
    elif g["phase"] == "show":
        for opt in pending_options(g, actor):
            out.append({"label": opt["label"], "action": "place",
                        "params": {"color": opt["color"], "slot": opt["slot"]},
                        "code": f"p:{opt['color'][0]}:{opt['slot']}"})
        out.append({"label": "⚡ Auto-seat remaining Guests", "action": "auto",
                    "params": {}, "code": "auto"})
    return out


def _action_text(a):
    if not isinstance(a, dict):
        return "?"
    name = ACTION_NAMES.get(a.get("k"), a.get("k", "?"))
    return name.format(n=a.get("n", 0))


def board_lines(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"])
        return [f"🍿 Popcorn lobby · {len(g['players'])}/4 players: {names}",
                "Send /popcorn_start when everyone has joined."]
    lines = [f"🍿 Round {g['round']}{' (FINAL)' if g.get('final_round') == g['round'] else ''} · "
             f"{g['phase']} · ${sum(p['money'] for p in g['players'])} in play"]
    if g["phase"] == "buy" or g["phase"] == "show":
        lines.append(f"👉 {g['players'][current_index(g)]['name']}'s move")
    features = ", ".join(
        f"{_card(g, m)['title']} ({COLOR_ICONS.get(_card(g, m)['color'], '')} ${_card(g, m)['cost']})"
        for m in g["market"]["features"])
    premiers = ", ".join(
        f"{_card(g, m)['title']} ({COLOR_ICONS.get(_card(g, m)['color'], '')} ${_card(g, m)['cost'] + 2})"
        for m in g["market"]["premiers"])
    lines.append("🎞️ Features: " + (features or "-"))
    lines.append("🌟 Premiers: " + (premiers or "-"))
    for p in g["players"]:
        theathers = " | ".join(
            f"T{i + 1}: {t['size']} seats, {_card(g, t['movie'])['title']}, "
            f"{''.join(COLOR_ICONS.get(s.get('guest'), '·') for s in t['seats'])}"
            for i, t in enumerate(p["theaters"])) or "-"
        lines.append(f"🏛️ {p['name']}: 🍿{p['popcorn']} 💵{p['money']} 📈{p['audience']} "
                     f"🎟️{p['bag_count'] if 'bag_count' in p else len(p['bag'])} "
                     f"📣{len(p['ads_board'])} · {theathers}")
    if g["phase"] == "show" and g.get("pending"):
        pend = g["pending"]
        lines.append("🎟️ Place: " + " ".join(COLOR_ICONS.get(c, "⚪") for c in pend["guests"]))
    if g["phase"] == "game_end":
        lines.append("🏆 " + ", ".join(
            f"{p['name']} {p['popcorn']}🍿" for p in g["players"]))
    if g.get("log"):
        lines.extend("· " + x for x in g["log"][-4:])
    return lines


def board_json(g, viewer_id=None):
    viewer = next((i for i, p in enumerate(g["players"]) if p["user_id"] == viewer_id), None)
    actor = current_index(g)
    players = []
    for i, p in enumerate(g["players"]):
        show_bag = viewer == i  # NPC bag private too (TV)
        players.append({
            "name": html.escape(p["name"]), "npc": bool(p.get("npc")),
            "money": p["money"], "popcorn": p["popcorn"], "audience": p["audience"],
            "bag_count": len(p["bag"]), "exit": list(p["exit"]),
            "bag": list(p["bag"]) if show_bag else [],
            "ads": p["ads"], "ads_board": list(p["ads_board"]),
            "awards": [{"id": a, "name": AWARDS[a]["name"]}
                       for a in p["awards"] if a < len(AWARDS)],
            "archived": len(p["archived"]),
            "theaters": [{
                "size": t["size"], "cost": t.get("cost", 0),
                "tile": t.get("tile"),
                "movie": _card(g, t["movie"])["title"],
                "movie_id": _card(g, t["movie"]).get("id"),
                "color": _card(g, t["movie"])["color"],
                "slider": t.get("slider", 0),
                "actions": [_action_text(a) for a in _card(g, t["movie"]).get("actions", [])],
                "seats": [{"c": s["c"], "guest": s.get("guest")} for s in t["seats"]],
            } for t in p["theaters"]],
        })
    board = {
        "key": "popcorn", "chat_id": g["chat_id"], "phase": g["phase"], "round": g["round"],
        "final": g.get("final_round") == g["round"],
        "actor": actor, "winner": g["winner"], "shared": g.get("shared", []),
        "players": players,
        "market": {
            "features": [{"id": m, **_card(g, m)} for m in g["market"].get("features", [])],
            "premiers": [{"id": m, **_card(g, m)} for m in g["market"].get("premiers", [])],
            "tiles": {str(s): [{"id": t["id"], "size": t["size"], "cost": t["cost"],
                               "seats": [{"c": seat["c"], "a": seat["a"]}
                                         for seat in t["seats"]]}
                              for t in g["market"].get("tiles", {}).get(s, [])]
                      for s in (1, 2, 3)},
        },
        "pending": ({k: v for k, v in g["pending"].items()
                     if k != "guests" or viewer == actor}
                    if g.get("pending") else None),
        "options": action_options(g, viewer_id),
        "log": list(g.get("log", [])[-12:]),
        "can_act": actor is not None and (viewer == actor or
                                          (viewer is not None and g["players"][actor].get("npc"))),
        "is_player": viewer is not None,
    }
    return board


# FB-0302: NPC autoplay — same pattern as solstis/knarr/fugu/harvest.
# Popcorn's decision points are all in this engine: the "buy" phase
# (buy a movie, buy a theater, activate Advertising, Done) and the
# "show" phase (seat the drawn Guests, pending kind "place"). Award
# keeps and Movie/Seat action picks already resolve automatically in
# _give_award/_resolve_show, so there is no other actor to cover.

def _npc_action_value(p, action):
    kind, n = action.get("k"), action.get("n", 0) or 0
    if kind == "popcorn":
        return 2.2 * max(1, n)
    if kind == "money":
        return 0.7 * max(1, n)
    if kind == "audience":
        return 2.2 if p["audience"] < 7 else 0.0
    return {"award": 2.5, "extra": 1.5, "any": 1.4, "guest": 1.2,
            "ad": 1.0, "recover": 0.8, "white": 0.8,
            "reserve": 0.6}.get(kind, 0.5)


def _npc_theater_choice(g, idx, rng):
    """Best (score, params) theater buy for the NPC, or None."""
    p = g["players"][idx]
    if p.get("bought_theater") or (g["round"] == 1 and p["turns"] == 0):
        return None
    usable = sum(t["size"] for t in p["theaters"]
                 if t.get("size") and isinstance(t.get("movie"), dict))
    deficit = p["audience"] - usable
    real = sum(1 for t in p["theaters"] if t.get("size"))
    final = g.get("final_round") == g["round"]
    guests = _player_guests(p)
    best = None
    for size in (1, 2, 3):
        for tile in g["market"]["tiles"][size]:
            if tile["cost"] > p["money"]:
                continue
            if final and not (deficit > 0 and tile["cost"] <= 5):
                continue
            # Keep a little back for a movie unless seats are short.
            if deficit <= 0 and p["money"] - tile["cost"] < 2:
                continue
            if deficit <= 0 and real >= 3:
                continue
            for slot in range(min(3, len(p["theaters"]) + 1)):
                old = p["theaters"][slot] if slot < len(p["theaters"]) else None
                old_size = old["size"] if old else 0
                gain = tile["size"] - old_size
                if gain <= 0:
                    continue
                score = gain * 3.0 - tile["cost"] * 0.55
                score += sum(_npc_action_value(p, s["a"])
                             for s in tile["seats"]) * 0.8
                score += sum(0.5 for s in tile["seats"]
                             if s["c"] in COLORS and s["c"] in guests)
                if slot == 2 and len(p["theaters"]) <= 2:
                    score += 2.0  # first right-hand theater: +1 audience
                if old and isinstance(old.get("movie"), dict):
                    score += 0.5  # movie carries over, seats usable now
                score += rng.random() * 0.01
                if best is None or score > best[0]:
                    best = (score, {"tile": tile["id"], "slot": slot})
    if best is None or best[0] <= 0:
        return None
    # Only expand when seats are short, a slot is still empty, or the
    # NPC is flush — otherwise save the money for movies.
    if deficit <= 0 and real >= 3:
        return None
    if deficit <= 0 and real >= 2 and p["money"] < 8:
        return None
    return best


def _npc_movie_choice(g, idx, rng):
    """Best (score, params) movie buy for the NPC, or None."""
    p = g["players"][idx]
    if p.get("bought_movie"):
        return None
    guests = _player_guests(p)
    best = None
    for row in ("features", "premiers"):
        for mid in g["market"][row]:
            card = _card(g, mid)
            cost = card["cost"] + (2 if row == "premiers" else 0)
            if cost > p["money"]:
                continue
            for slot, t in enumerate(p["theaters"]):
                if not t.get("size"):
                    continue
                score = sum(_npc_action_value(p, a)
                            for a in card["actions"]) * 0.55
                score += min(guests.count(card["color"]),
                             t["size"]) * 1.6
                score += sum(0.4 for s in t["seats"]
                             if s["c"] == card["color"])
                if t["size"] == card["seats"]:
                    score += 1.5 + _npc_action_value(p, card["bonus"])
                if row == "premiers":
                    score += 1.2  # Premier adds a Guest of its colour
                score -= cost * 0.5
                movie = t.get("movie")
                if not isinstance(movie, dict):
                    score += 6.0  # dark theater: seats unusable without one
                elif movie.get("starting"):
                    score += 1.0
                elif t.get("slider", 0) == 0:
                    score -= 4.0  # just bought this one; let it run
                elif t.get("slider", 0) == 1:
                    score -= 1.5
                else:
                    score += t["slider"]  # actions mostly covered by now
                score += rng.random() * 0.01
                if best is None or score > best[0]:
                    best = (score, {"movie": mid, "slot": slot})
    threshold = 3.5 if g.get("final_round") == g["round"] else 2.0
    if best is None or best[0] < threshold:
        return None
    return best


def _npc_buy_move(g, idx, rng):
    p = g["players"][idx]
    # Advertising is free (a Guest to the bag): always activate it.
    if p["ads_board"] and not (g["round"] == 1 and p["turns"] == 0):
        return "ad", {"index": 0}
    theater = _npc_theater_choice(g, idx, rng)
    movie = _npc_movie_choice(g, idx, rng)
    usable = sum(t["size"] for t in p["theaters"]
                 if t.get("size") and isinstance(t.get("movie"), dict))
    if theater and (usable < p["audience"] or not movie
                    or theater[0] >= movie[0]):
        return "theater", theater[1]
    if movie:
        return "movie", movie[1]
    if theater:
        return "theater", theater[1]
    return "done", {}


def _npc_place_move(g, idx, rng):
    """Seat one drawn Guest where it earns most: colour match with the
    movie first (Movie action), then a matching/gray seat (Seat
    action), best actions first since each Movie action fires once."""
    p = g["players"][idx]
    options = pending_options(g, idx)
    if not options:
        return "auto", {}  # no free seat: drains Guests to the exit
    best = None
    for opt in options:
        t = p["theaters"][opt["slot"]]
        seat = t["seats"][_free_seat(t)]
        score = rng.random() * 0.01
        if t["movie"]["color"] == opt["color"]:
            avail = _available_movie_actions(t)
            score += 10.0 + max((_npc_action_value(p, a)
                                 for _, a in avail), default=0.0)
        if seat["c"] in ("gray", opt["color"]):
            score += _npc_action_value(p, seat["a"])
        else:
            score -= 2.0  # coloured seat wasted on a mismatched Guest
        if best is None or score > best[0]:
            best = (score, opt)
    opt = best[1]
    return "place", {"color": opt["color"], "slot": opt["slot"]}


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision (buying turn and/or Guest
    seating) until a human must act or the game ends. Events go to the
    passed list and, via act(), into g["log"] like any human move.

    Replay ticks (as Yahtzee, 50ce78c): when on_step is given it is
    called with the game once before the first NPC action (the
    NPC-to-move frame), then after each distinct action - every buy
    (movie, theater, Advertising), Done, and every Guest seating - so
    the caller can snapshot the board and the Mini App can tick
    through the turn instead of seeing it land instantly. The last
    call sees the final state. on_step must not mutate the game."""
    rng = rng or random
    ev = events if events is not None else []
    guard = 0
    started = False
    while g["phase"] in ("buy", "show"):
        idx = current_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 1000:
            break
        if on_step is not None and not started:
            started = True
            on_step(g)  # opening frame: NPC to move, nothing done yet
        if g["phase"] == "buy":
            action, params = _npc_buy_move(g, idx, rng)
        else:
            action, params = _npc_place_move(g, idx, rng)
        if act(g, idx, action, params, ev) is None:
            if on_step is not None:
                on_step(g)
            continue
        # Chosen move was rejected: fall back to the always-legal move
        # for the phase (Done / auto-seat), else stop rather than loop.
        fallback = "done" if g["phase"] == "buy" else "auto"
        if action == fallback or act(g, idx, fallback, {}, ev) is not None:
            break
        if on_step is not None:
            on_step(g)
    return g
