"""Parks (2nd edition) engine (FB-0331).

Pure, serialisable-dict engine for Parks 2nd edition (Henry
Audubon, Keymaster Games, 2025), following the rulebook Annalisa
attached (assets/parks/rulebook.pdf, 4.9 MB) and the Board Game
Arena implementation she linked (table 966063393; art and sheets
in sources/parks/bga/, release 260102-1447).  Note: the 2nd
edition is played over THREE seasons (Spring, Summer, Fall), not
the four of the 1st edition.

Two hikers each hike a trail of 8 shuffled Trail Site tiles with
the Parks site fixed in the middle, then Trail's End (Parks /
Photo / Gear, first visitor each season takes the pictured
bonus).  Weather tokens (Sun/Water alternating from the 2nd site)
go to the first hiker to arrive; the Shutterbug token sits under
the site matching a Trail Die roll and its badge lets the holder
take a second photo once per turn.  Sharing an occupied site
extinguishes your campfire (lit at setup only with 4-5 players,
relit each season).  Sites give Forest / Mountain / 2 Sun /
2 Water / Trail Die / buy Gear / Photo-or-Canteen / trade 1 for
Wildlife / Parks (reserve one, or visit many paying resources;
Wildlife is wild except a Wildlife in a cost must be paid with
Wildlife; instant-action parks pay out immediately).  Photos
cost 1 resource and score 1 each plus the Photo Bonus.  Canteen
rows (3 rows of 2 tokens) fill with gained Water once per season
and pay both tokens' benefits.  Gear (37 cards) triggers on
sites/actions.  Passion cards (10) complete an objective, then
the player chooses a gear effect or an end-game bonus.  Season
bonus tiles (Spring: most of a resource in the backpack;
Summer: most of a thing; Fall: most of a resource on visited
parks for 3 points) are awarded each season.  Backpacks hold 12.

Lobby options (Annalisa's buttons): passion_choice (deal 2
Passions, choose 1; off = random assignment), camping
(Campfire/camping mode: 3 tents on the trail, landing on a tent
site may instead take a Campsite action from the top tile of a
stack of 3), teddy (Ranger Teddy: a blocking automa hiker pair
moved by Teddy cards, taking weather/shutterbug and discarding
the rightmost Park/Gear at those sites; he starts with the
First Hiker token).

Simplifications, honestly: card data was transcribed from the
BGA sprite sheets by colour-classifying the cost/instant icons
(park names/costs/VP/instant benefits, gear names/costs/
triggers, passions, season bonuses and campsite actions are as
printed; canteen-token benefits are a representative set of 24,
as the token faces are not on any BGA sheet).  Gained Water
auto-fills the first unfilled canteen row; resource payments
and photo/trade spends are automatic (cheapest first, Wildlife
last) except the choice of what to trade/photo is offered;
free gear benefits auto-apply once per turn, spend-1-for-photo
gear and the Shutterbug second photo are offered in an
end-of-turn step; Botany/Rock-Climbing passion conversions
auto-convert once per turn; display refills happen at end of
turn; Teddy's deck is the 18 front/back x next/2/3 x
trail-end combinations (21 cards in the box); solo/volunteer
projects are not implemented.  Park/gear/canteen deck order and
Teddy's deck are never exposed to clients.
"""
import copy
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 5
RESOURCES = ("mountain", "forest", "sun", "water", "wildlife")
RES_EMOJI = {"mountain": "⛰️", "forest": "🌲", "sun": "☀️",
             "water": "💧", "wildlife": "🦬"}
SUPPLY = {"mountain": 16, "forest": 16, "sun": 30, "water": 30,
          "wildlife": 14}
SEASONS = ("Spring", "Summer", "Fall")
SITE_LABEL = {
    "forest": "🌲 Gain a Forest", "mountain": "⛰️ Gain a Mountain",
    "sun": "☀️☀️ Gain 2 Sun", "water": "💧💧 Gain 2 Water",
    "die": "🎲 Roll the Trail Die", "gear": "🥾 Purchase Gear",
    "photocanteen": "📷 Photo / 🍶 Canteen",
    "trade": "🔁 Trade 1 for 🦬",
    "parks": "🏞️ Parks: reserve or visit",
}
DIE_FACES = (("forest",), ("mountain",), ("sun", "sun"),
             ("water", "water"), ("canteen",), ("wildlife",))
DIE_SITE = {"forest": "forest", "mountain": "mountain",
            "sun": "sun", "water": "water",
            "canteen": "photocanteen", "wildlife": "trade"}

# (name, vp, cost icons, instant icons) in BGA sheet order
# (11x6, back first); sprite index = id + 1.
_PARKS = [
    ('Yosemite', 6, ('mountain', 'forest', 'sun', 'water', 'wildlife'), ()),
    ('Everglades', 3, ('water', 'water', 'water', 'water'), ()),
    ("Hawai'i Volcanoes", 4, ('mountain', 'mountain', 'mountain', 'water'), ('die',)),
    ('Capitol Reef', 5, ('mountain', 'forest', 'sun', 'water'), ()),
    ('Zion', 4, ('mountain', 'mountain', 'mountain'), ()),
    ('Arches', 3, ('mountain', 'sun', 'sun'), ()),
    ('Canyonlands', 3, ('mountain', 'mountain', 'sun'), ('wildlife',)),
    ('Bryce Canyon', 7, ('mountain', 'mountain', 'mountain', 'mountain', 'sun', 'sun'), ()),
    ('Guadalupe Mountains', 4, ('mountain', 'sun', 'wildlife'), ()),
    ('Big Bend', 5, ('mountain', 'sun', 'sun', 'sun', 'water', 'water'), ('wildlife',)),
    ('Death Valley', 3, ('sun', 'sun', 'sun', 'sun'), ()),
    ('Joshua Tree', 3, ('forest', 'sun', 'sun', 'sun'), ('water', 'water')),
    ('Saguaro', 3, ('forest', 'sun', 'sun'), ()),
    ('Grand Canyon', 7, ('mountain', 'mountain', 'mountain', 'mountain', 'forest'), ()),
    ('Rocky Mountain', 6, ('mountain', 'forest', 'sun', 'sun', 'water', 'water'), ()),
    ('Mesa Verde', 6, ('mountain', 'mountain', 'mountain', 'forest', 'sun'), ()),
    ('Black Canyon of the Gunnison', 4, ('mountain', 'mountain', 'water', 'water'), ()),
    ('Grand Teton', 3, ('mountain', 'forest', 'sun'), ('die',)),
    ('Yellowstone', 6, ('sun', 'sun', 'water', 'water', 'water', 'wildlife'), ()),
    ('Mount Rainier', 5, ('mountain', 'forest', 'forest', 'forest', 'water'), ('wildlife',)),
    ('North Cascades', 7, ('mountain', 'forest', 'forest', 'water', 'water', 'water', 'water'), ()),
    ('Great Basin', 4, ('mountain', 'mountain', 'forest', 'sun'), ('water', 'water')),
    ('Crater Lake', 3, ('mountain', 'forest', 'water'), ('shutterbug',)),
    ('Kings Canyon', 4, ('mountain', 'forest', 'forest', 'water'), ('sun', 'sun')),
    ('Pinnacles', 4, ('mountain', 'mountain', 'mountain', 'sun'), ('die',)),
    ('Denali', 6, ('mountain', 'forest', 'sun', 'sun', 'water', 'water'), ()),
    ('Gates of the Arctic', 3, ('sun', 'sun', 'sun', 'water'), ()),
    ('Glacier Bay', 6, ('mountain', 'water', 'water', 'water', 'wildlife'), ()),
    ('Katmai', 3, ('water', 'wildlife'), ()),
    ('Kenai Fjords', 5, ('mountain', 'mountain', 'mountain', 'forest', 'water'), ('sun', 'sun')),
    ('Kobuk Valley', 4, ('forest', 'sun', 'sun', 'water'), ('canteen',)),
    ('Lake Clark', 3, ('mountain', 'water', 'water'), ()),
    ('Wrangell-St. Elias', 7, ('forest', 'forest', 'forest', 'forest', 'water', 'water'), ()),
    ('Voyageurs', 6, ('forest', 'forest', 'forest', 'water', 'water', 'water'), ('sun',)),
    ('Glacier', 4, ('mountain', 'mountain', 'sun', 'water'), ('shutterbug',)),
    ('Badlands', 7, ('mountain', 'mountain', 'forest', 'sun', 'sun', 'sun', 'sun'), ()),
    ('Theodore Roosevelt', 5, ('mountain', 'forest', 'forest', 'forest', 'sun'), ('water', 'water')),
    ('Lassen Volcanic', 4, ('forest', 'forest', 'forest'), ()),
    ('Petrified Forest', 4, ('forest', 'forest', 'sun', 'sun'), ()),
    ('Carlsbad Caverns', 2, ('mountain', 'sun'), ('wildlife',)),
    ('Mammoth Cave', 3, ('mountain', 'mountain'), ()),
    ('Wind Cave', 4, ('forest', 'forest', 'forest', 'water'), ('shutterbug',)),
    ('White Sands', 3, ('sun', 'wildlife'), ()),
    ('Indiana Dunes', 3, ('mountain', 'sun', 'water', 'water'), ('wildlife',)),
    ('Great Sand Dunes', 6, ('mountain', 'mountain', 'mountain', 'sun', 'sun', 'sun'), ('water',)),
    ('American Samoa', 6, ('forest', 'sun', 'sun', 'sun', 'wildlife'), ()),
    ('Dry Tortugas', 2, ('water', 'water', 'water'), ('sun', 'sun')),
    ('Biscayne', 3, ('forest', 'forest', 'water'), ('canteen',)),
    ('Channel Islands', 3, ('mountain', 'water', 'water', 'water'), ('sun', 'sun')),
    ('Virgin Islands', 4, ('sun', 'sun', 'water', 'wildlife'), ()),
    ('Olympic', 4, ('forest', 'forest', 'forest', 'sun'), ('die',)),
    ('Acadia', 4, ('forest', 'water', 'wildlife'), ()),
    ('Isle Royale', 2, ('forest', 'water'), ('canteen',)),
    ('Redwood', 7, ('mountain', 'forest', 'forest', 'forest', 'forest'), ()),
    ('Sequoia', 5, ('forest', 'forest', 'forest', 'forest'), ()),
    ('Congaree', 3, ('forest', 'forest'), ()),
    ('Cuyahoga Valley', 3, ('forest', 'water', 'water'), ()),
    ('Hot Springs', 3, ('sun', 'water', 'water', 'water'), ()),
    ('New River Gorge', 5, ('forest', 'sun', 'sun', 'water', 'water', 'water'), ('canteen',)),
    ('Shenandoah', 4, ('forest', 'forest', 'sun', 'water'), ('shutterbug',)),
    ('Great Smoky Mountains', 7, ('mountain', 'mountain', 'forest', 'forest', 'sun', 'water'), ()),
    ('Gateway Arch', 2, ('sun', 'sun', 'sun'), ('water', 'water')),
    ('Haleakala', 5, ('mountain', 'mountain', 'mountain', 'mountain'), ()),
]
PARKS = [{"id": i, "name": n, "vp": vp, "cost": list(cost),
          "instant": list(inst)}
         for i, (n, vp, cost, inst) in enumerate(_PARKS)]

# Gear in BGA sheet order (10x4, back first, ids 1-37 on cards).
# trigger: site:<type> / reserve / photo / wildlife (trade 1 for
# Wildlife) / die.  gain: resources, or relight / photo1 (spend
# 1 for a photo, offered) / canteen / reserve / die.
_GEAR = [
    ("Flint & Tinder", 1, "site:water", ("relight",)),
    ("Flint & Tinder", 1, "site:sun", ("relight",)),
    ("Flint & Tinder", 1, "site:forest", ("relight",)),
    ("Flint & Tinder", 1, "site:mountain", ("relight",)),
    ("Wide Angle Lens", 1, "site:water", ("photo1",)),
    ("Wide Angle Lens", 1, "site:sun", ("photo1",)),
    ("Wide Angle Lens", 1, "site:forest", ("photo1",)),
    ("Wide Angle Lens", 1, "site:mountain", ("photo1",)),
    ("Camp Mug", 1, "wildlife", ("canteen",)),
    ("Camp Mug", 1, "reserve", ("canteen",)),
    ("Telephoto Lens", 1, "wildlife", ("photo1",)),
    ("Telephoto Lens", 1, "reserve", ("photo1",)),
    ("Telephoto Lens", 1, "die", ("photo1",)),
    ("Compass", 1, "wildlife", ("reserve",)),
    ("Compass", 1, "die", ("reserve",)),
    ("Journal", 1, "site:water", ("reserve",)),
    ("Journal", 1, "site:sun", ("reserve",)),
    ("Journal", 1, "site:forest", ("reserve",)),
    ("Journal", 1, "site:mountain", ("reserve",)),
    ("Mystery Cache", 2, "photo", ("die",)),
    ("Sunscreen", 2, "wildlife", ("sun", "sun")),
    ("Sunscreen", 2, "photo", ("sun", "sun")),
    ("Rain Gear", 2, "wildlife", ("water", "water")),
    ("Rain Gear", 2, "photo", ("water", "water")),
    ("Binoculars", 2, "reserve", ("mountain",)),
    ("Binoculars", 2, "site:sun", ("mountain",)),
    ("Binoculars", 2, "site:mountain", ("mountain",)),
    ("Hiking Boots", 2, "reserve", ("forest",)),
    ("Hiking Boots", 2, "site:water", ("forest",)),
    ("Hiking Boots", 2, "site:forest", ("forest",)),
    ("Mystery Cache", 3, "die", ("die",)),
    ("Sleeping Bag", 3, "site:mountain", ("sun", "sun", "relight")),
    ("Sleeping Bag", 3, "site:forest", ("sun", "sun", "relight")),
    ("Field Guide", 3, "site:water", ("wildlife",)),
    ("Field Guide", 3, "site:sun", ("wildlife",)),
    ("Field Guide", 3, "site:forest", ("wildlife",)),
    ("Field Guide", 3, "site:mountain", ("wildlife",)),
]
GEAR = [{"id": i, "name": n, "cost": c, "trigger": tr,
         "gain": list(gain)}
        for i, (n, c, tr, gain) in enumerate(_GEAR)]

# Passions in BGA sheet order (10 across).  objective kinds:
# parks_with:<res>:<n> / res_on_parks:<res>:<n> / gear:<n> /
# instant_parks:<n> / wildlife_photo.  vp: per:<what> scoring.
_PASSIONS = [
    ("Birdwatching", "parks_with:sun:2", "discount:sun",
     "per_park_with:sun"),
    ("Kayaking", "parks_with:water:2", "discount:water",
     "per_park_with:water"),
    ("Botany", "res_on_parks:forest:3", "convert:forest",
     "per2_on_parks:forest"),
    ("Rock Climbing", "res_on_parks:mountain:3",
     "convert:mountain", "per2_on_parks:mountain"),
    ("Collecting", "gear:2", "free_gear", "per_gear"),
    ("Swimming", "res_on_parks:water:3", "die_on_canteen",
     "per2_on_parks:water"),
    ("Wildlife", "wildlife_photo", "wildlife_2photos",
     "per3_photos"),
    ("Adventure", "instant_parks:2", "die_on_instant",
     "per_instant_park"),
    ("Mountaineering", "parks_with:mountain:3",
     "discount:mountain", "per_park_with:mountain"),
    ("Forestry", "parks_with:forest:3", "discount:forest",
     "per_park_with:forest"),
]
PASSIONS = [{"id": i, "name": n, "objective": o, "gear_effect": ge,
             "vp": vp}
            for i, (n, o, ge, vp) in enumerate(_PASSIONS)]

# Canteen token benefits (representative 24; see docstring).
_CANTEENS = [("sun", "sun")] * 3 + [("water", "water")] * 2 \
    + [("forest",)] * 3 + [("mountain",)] * 3 \
    + [("sun", "water")] * 2 + [("forest", "sun")] \
    + [("mountain", "water")] + [("photo",)] * 2 \
    + [("parks",)] * 2 + [("wildlife",)] * 2 + [("die",)] * 2 \
    + [("sun",)]
CANTEENS = [{"id": i, "gain": list(g)}
            for i, g in enumerate(_CANTEENS)]

# Season bonus tiles, BGA sheet 3 cols (Spring/Summer/Fall) x 4.
# kind: backpack:<res> / gear_sun / wildlife_backpack / canteens /
# instant_visited / visited:<res>.  reward: gear_free / canteen /
# reserve / photo / die2 / points3.
SEASON_BONUSES = {
    1: [{"kind": "backpack:sun", "reward": "gear_free",
         "label": "Most ☀️ in backpack → top Gear free"},
        {"kind": "backpack:water", "reward": "canteen",
         "label": "Most 💧 in backpack → gain a Canteen"},
        {"kind": "backpack:forest", "reward": "reserve",
         "label": "Most 🌲 in backpack → reserve a Park"},
        {"kind": "backpack:mountain", "reward": "photo",
         "label": "Most ⛰️ in backpack → free Photo"}],
    2: [{"kind": "gear_sun", "reward": "die2",
         "label": "Most ☀️ on Gear → roll Trail Die twice"},
        {"kind": "backpack:wildlife", "reward": "die2",
         "label": "Most 🦬 in backpack → roll Trail Die twice"},
        {"kind": "canteens", "reward": "die2",
         "label": "Most Canteens → roll Trail Die twice"},
        {"kind": "instant_visited", "reward": "die2",
         "label": "Most ⚡ on visited Parks → roll Die twice"}],
    3: [{"kind": "visited:sun", "reward": "points3",
         "label": "Most ☀️ on visited Parks → 3 points"},
        {"kind": "visited:forest", "reward": "points3",
         "label": "Most 🌲 on visited Parks → 3 points"},
        {"kind": "visited:mountain", "reward": "points3",
         "label": "Most ⛰️ on visited Parks → 3 points"},
        {"kind": "visited:water", "reward": "points3",
         "label": "Most 💧 on visited Parks → 3 points"}],
}

# Campsite tiles: 8 sides (BGA sheet rows) x 4 actions.
# action: (label, pay tuple, gain tuple) with special gains
# photo / parks / canteen / gear / die / points2 / shutterbug.
CAMPSITES = [
    [("📷 → ⛰️🌲☀️💧", ("photo",), ("mountain", "forest", "sun", "water")),
     ("🍶 + 🥾 Gear", (), ("canteen", "gear")),
     ("⛰️ → ☀️☀️☀️☀️", ("mountain",), ("sun",) * 4),
     ("🏞️ Parks, 1 → 📷", (), ("parks_photo",))],
    [("📷 → 🦬🦬", ("photo",), ("wildlife", "wildlife")),
     ("⛰️/🌲 + ☀️/💧", (), ("mountain", "sun")),
     ("🌲 → 💧💧💧💧", ("forest",), ("water",) * 4),
     ("🐞 1 → 📷", ("any",), ("shutterbug_photo",))],
    [("🦬 → 🌲🌲🌲", ("wildlife",), ("forest",) * 3),
     ("1⛰️ → 📷", ("mountain",), ("photo",)),
     ("💧 → 2⭐", ("water",), ("points2",)),
     ("🥾 Gear + ☀️☀️", (), ("gear", "sun", "sun"))],
    [("🦬 → ⛰️⛰️⛰️", ("wildlife",), ("mountain",) * 3),
     ("1🌲 → 📷", ("forest",), ("photo",)),
     ("☀️ → 🎲🎲", ("sun",), ("die", "die")),
     ("2 → 🦬🦬", ("any", "any"), ("wildlife", "wildlife"))],
    [("Gain 🦬", (), ("wildlife",)),
     ("📷 → ⛰️🌲☀️💧", ("photo",), ("mountain", "forest", "sun", "water")),
     ("1🌲 → 📷", ("forest",), ("photo",)),
     ("🥾 Gear + ☀️☀️", (), ("gear", "sun", "sun"))],
    [("📷 → 🦬🦬", ("photo",), ("wildlife", "wildlife")),
     ("🦬 → 🌲🌲🌲", ("wildlife",), ("forest",) * 3),
     ("1⛰️ → 📷", ("mountain",), ("photo",)),
     ("2 → 🦬🦬", ("any", "any"), ("wildlife", "wildlife"))],
    [("🌲 → ☀️☀️☀️☀️", ("forest",), ("sun",) * 4),
     ("💧 → 🎲🎲", ("water",), ("die", "die")),
     ("🦬 → ⛰️⛰️⛰️", ("wildlife",), ("mountain",) * 3),
     ("🐞 1 → 📷", ("any",), ("shutterbug_photo",))],
    [("⛰️/🌲 + ☀️/💧", (), ("forest", "water")),
     ("⛰️ → 💧💧💧💧", ("mountain",), ("water",) * 4),
     ("☀️ → 2⭐", ("sun",), ("points2",)),
     ("🏞️ Parks, 1 → 📷", (), ("parks_photo",))],
]
TENT_SITES = (2, 5, 7)


def _res():
    return {r: 0 for r in RESOURCES}


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hikers": [-1, -1],
            "end_choice": [None, None], "resources": _res(),
            "campfire": False, "canteens": [[None, None]
                                            for _ in range(3)],
            "canteen_filled": [False, False, False],
            "gear": [], "photos": 0, "visited": [], "reserved": [],
            "passion": None, "passion_choices": [],
            "passion_done": False, "passion_bonus": None,
            "wildlife_photo": False, "bonus_points": 0}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "lobby",
            "players": [new_player(creator_id, creator_name)],
            "options": {"passion_choice": False, "camping": False,
                        "teddy": False},
            "season": 1, "current": 0, "first_hiker": 0,
            "trail": [], "weather": [], "shutterbug_site": None,
            "shutterbug_holder": None, "supply": dict(SUPPLY),
            "photos_left": 20,
            "parks_display": [None, None, None], "parks_deck": [],
            "gear_market": [None, None, None], "gear_deck": [],
            "canteen_display": [None, None, None],
            "canteen_deck": [], "season_bonuses": {},
            "campsite_stack": [], "campsite_taken": [False] * 4,
            "tents": [], "teddy": None, "teddy_due": False,
            "turns_since_teddy": 0,
            "trail_end_first": {"parks": False, "photo": False,
                                "gear": False},
            "ctx": {}, "winners": [], "winner": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def set_option(g, name, enabled):
    """Lobby toggles (FB-0331): passion_choice / camping / teddy."""
    if name not in ("passion_choice", "camping", "teddy"):
        return "unknown option"
    if g["phase"] != "lobby":
        return "options can only change in the lobby"
    g["options"][name] = bool(enabled)
    return None


def _shuffle(rng, items):
    items = list(items)
    rng.shuffle(items)
    return items


def start_game(g, rng=None):
    n = len(g["players"])
    if not MIN_PLAYERS <= n <= MAX_PLAYERS:
        return "Parks needs 2-5 players."
    rng = rng or random
    opts = g.get("options", {})
    g["parks_deck"] = _shuffle(rng, range(len(PARKS)))
    g["parks_display"] = [g["parks_deck"].pop() for _ in range(3)]
    g["gear_deck"] = _shuffle(rng, range(len(GEAR)))
    g["gear_market"] = [g["gear_deck"].pop() for _ in range(3)]
    g["canteen_deck"] = _shuffle(rng, range(len(CANTEENS)))
    g["canteen_display"] = [g["canteen_deck"].pop()
                            for _ in range(3)]
    g["season_bonuses"] = {str(s): rng.randrange(4)
                           for s in (1, 2, 3)}
    g["campsite_stack"] = _shuffle(rng, range(len(CAMPSITES)))[:3] \
        if opts.get("camping") else []
    g["supply"] = dict(SUPPLY)
    g["photos_left"] = 20
    passions = _shuffle(rng, range(len(PASSIONS)))
    for i, p in enumerate(g["players"]):
        fresh = new_player(p["user_id"], p["name"])
        if p.get("npc"):
            fresh["npc"] = True
        g["players"][i] = fresh
        p = fresh
        p["campfire"] = n >= 4
        # Starting canteen token, top-left slot.
        if g["canteen_deck"]:
            p["canteens"][0][0] = g["canteen_deck"].pop()
        if opts.get("passion_choice"):
            p["passion_choices"] = [passions.pop(), passions.pop()]
        else:
            p["passion"] = passions.pop()
    g["season"] = 1
    if opts.get("teddy"):
        deck = [(w, m, e) for w in ("front", "back")
                for m in ("next", 2, 3)
                for e in ("parks", "photo", "gear")]
        deck = [list(c) for c in _shuffle(rng, deck)]
        g["teddy"] = {"hikers": [-1, -1],
                      "end_choice": [None, None],
                      "deck": deck, "discard": []}
        g["first_hiker"] = "teddy"
        g["teddy_due"] = True
    else:
        g["teddy"] = None
        g["first_hiker"] = rng.randrange(n)
        g["teddy_due"] = False
    g["turns_since_teddy"] = 0
    g["shutterbug_holder"] = None
    g["winners"] = []
    g["winner"] = None
    _setup_season(g, rng, first=True)
    g["phase"] = "play"
    if opts.get("passion_choice"):
        g["step"] = "passions"
        g["current"] = 0
    else:
        g["step"] = "move"
        g["current"] = g["first_hiker"] \
            if isinstance(g["first_hiker"], int) else 0
        _maybe_teddy(g, rng)
    _event(g, "🏞️ Parks started — Spring on the trail! "
           + ("Choose your Passion card."
              if g["step"] == "passions"
              else f"{g['players'][g['current']]['name']} hikes "
                   "first."))
    return None


def _setup_season(g, rng, first=False):
    sites = ["forest", "mountain", "sun", "water", "die", "gear",
             "photocanteen", "trade"]
    rng.shuffle(sites)
    g["trail"] = sites[:4] + ["parks"] + sites[4:]
    g["weather"] = [None] + [("sun" if i % 2 == 0 else "water")
                             for i in range(8)]
    face = DIE_FACES[rng.randrange(len(DIE_FACES))]
    site = DIE_SITE[face[0]]
    g["shutterbug_site"] = g["trail"].index(site)
    g["trail_end_first"] = {"parks": False, "photo": False,
                            "gear": False}
    g["tents"] = list(TENT_SITES) if g.get("options", {}) \
        .get("camping") else []
    g["campsite_taken"] = [False] * 4
    for p in g["players"]:
        p["hikers"] = [-1, -1]
        p["end_choice"] = [None, None]
        p["canteen_filled"] = [False, False, False]
        if not first:
            p["campfire"] = True
    if g.get("teddy"):
        g["teddy"]["hikers"] = [-1, -1]
        g["teddy"]["end_choice"] = [None, None]
        deck = g["teddy"]["deck"] + g["teddy"]["discard"]
        rng.shuffle(deck)
        g["teddy"]["deck"] = deck
        g["teddy"]["discard"] = []
    g["ctx"] = {}


def actor_index(g):
    return g["current"] if g["phase"] == "play" else None


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


# ------------------------------------------------------------ gains
def _gain(g, idx, res, rng, count=1, to_backpack=False):
    """Gain a resource from supply.  Water auto-fills the first
    unfilled canteen row (once per season per row)."""
    p = g["players"][idx]
    for _ in range(count):
        if g["supply"].get(res, 0) <= 0:
            continue
        if res == "water" and not to_backpack:
            row = next((r for r in range(3)
                        if not p["canteen_filled"][r]
                        and any(t is not None
                                for t in p["canteens"][r])), None)
            if row is not None:
                g["supply"]["water"] -= 1
                p["canteen_filled"][row] = True
                _event(g, f"🍶 {p['name']} fills a canteen row.")
                if _passion_effect(g, idx) == "die_on_canteen":
                    _roll_die(g, idx, rng)
                for tok in p["canteens"][row]:
                    if tok is not None:
                        _apply_gain_list(g, idx,
                                         CANTEENS[tok]["gain"], rng)
                continue
        g["supply"][res] -= 1
        p["resources"][res] += 1
        # Botany / Rock Climbing conversion (once per turn).
        eff = _passion_effect(g, idx)
        if eff == f"convert:{res}" and not g["ctx"].get("converted"):
            if p["resources"][res] > 0 \
                    and g["supply"]["wildlife"] > 0:
                g["ctx"]["converted"] = True
                p["resources"][res] -= 1
                g["supply"][res] += 1
                g["supply"]["wildlife"] -= 1
                p["resources"]["wildlife"] += 1
                _event(g, f"🦬 {p['name']}'s Passion converts "
                       f"{RES_EMOJI[res]} to Wildlife.")


def _spend(g, idx, res, count=1):
    p = g["players"][idx]
    p["resources"][res] -= count
    g["supply"][res] = g["supply"].get(res, 0) + count


def _total_res(p):
    return sum(p["resources"].values())


def _cheapest(p, exclude=()):
    """Cheapest resource to spend: sun/water, forest/mountain,
    wildlife last."""
    for res in ("sun", "water", "forest", "mountain", "wildlife"):
        if res not in exclude and p["resources"][res] > 0:
            return res
    return None


def _take_photo(g, idx, rng, pay_res=None):
    p = g["players"][idx]
    if g["photos_left"] <= 0:
        return False
    if pay_res is not None:
        if p["resources"].get(pay_res, 0) <= 0:
            return False
        _spend(g, idx, pay_res)
        if pay_res == "wildlife":
            p["wildlife_photo"] = True
            if _passion_effect(g, idx) == "wildlife_2photos":
                p["photos"] += 1
                g["photos_left"] -= 1
    p["photos"] += 1
    g["photos_left"] -= 1
    g["ctx"]["took_photo"] = True
    _trigger(g, idx, "photo", rng)
    _check_passion(g, idx)
    return True


def _gain_canteen(g, idx, tok):
    p = g["players"][idx]
    for row in range(3):
        for col in range(2):
            if p["canteens"][row][col] is None:
                p["canteens"][row][col] = tok
                _event(g, f"🍶 {p['name']} gains a canteen "
                       f"({' '.join(_gain_label(x) for x in CANTEENS[tok]['gain'])}).")
                return True
    return False


def _gain_label(x):
    return {"photo": "📷", "parks": "🏞️", "die": "🎲",
            "canteen": "🍶", "shutterbug": "🐞"}.get(
                x, RES_EMOJI.get(x, x))


def _roll_die(g, idx, rng):
    face = DIE_FACES[rng.randrange(len(DIE_FACES))]
    p = g["players"][idx]
    _event(g, f"🎲 {p['name']} rolls the Trail Die: "
           + " ".join(_gain_label(x) for x in face) + ".")
    _trigger(g, idx, "die", rng)
    for x in face:
        if x == "canteen":
            if g["canteen_deck"]:
                _gain_canteen(g, idx, g["canteen_deck"].pop())
        else:
            _gain(g, idx, x, rng)
    return face


def _apply_gain_list(g, idx, gains, rng):
    """Apply a list of gains (instant/canteen/gear/campsite)."""
    p = g["players"][idx]
    for x in gains:
        if x in RESOURCES:
            _gain(g, idx, x, rng)
        elif x == "die":
            _roll_die(g, idx, rng)
        elif x == "canteen":
            if g["canteen_deck"]:
                _gain_canteen(g, idx, g["canteen_deck"].pop())
        elif x == "photo":
            _take_photo(g, idx, rng)
        elif x == "parks":
            g["ctx"]["pending_parks"] = True
        elif x == "shutterbug":
            g["shutterbug_holder"] = idx
            _event(g, f"🐞 {p['name']} gains the Shutterbug Badge!")
        elif x == "relight":
            if not p["campfire"]:
                p["campfire"] = True
                _event(g, f"🔥 {p['name']} relights the campfire.")
        elif x == "reserve":
            _reserve_top(g, idx, rng)
        elif x == "gear":
            _gain_top_gear(g, idx, rng)
        elif x == "points2":
            p["bonus_points"] += 2
            _event(g, f"⭐ {p['name']} gains 2 points.")
        elif x in ("parks_photo", "shutterbug_photo"):
            if x == "shutterbug_photo":
                g["shutterbug_holder"] = idx
            g["ctx"]["pending_parks"] = True
            _take_photo(g, idx, rng)


def _reserve_top(g, idx, rng):
    if g["parks_deck"]:
        cid = g["parks_deck"].pop()
        g["players"][idx]["reserved"].append(cid)
        _event(g, f"🔖 {g['players'][idx]['name']} reserves "
               f"{PARKS[cid]['name']} (from the deck).")
        _trigger(g, idx, "reserve", rng)


def _gain_top_gear(g, idx, rng):
    if g["gear_deck"]:
        gid = g["gear_deck"].pop()
        g["players"][idx]["gear"].append(gid)
        _event(g, f"🥾 {g['players'][idx]['name']} gains "
               f"{GEAR[gid]['name']} (top of deck).")
        _check_passion(g, idx)


def _trigger(g, idx, kind, rng):
    """Fire free gear benefits matching a trigger, once per turn.
    Spend-1-for-photo gear is offered in the after step."""
    p = g["players"][idx]
    used = g["ctx"].setdefault("used_gear", [])
    for gid in list(p["gear"]):
        gear = GEAR[gid]
        if gear["trigger"] != kind or gid in used:
            continue
        if gear["gain"] == ["photo1"]:
            continue
        used.append(gid)
        _event(g, f"🥾 {p['name']}'s {gear['name']} triggers.")
        _apply_gain_list(g, idx, gear["gain"], rng)


def _passion_effect(g, idx):
    p = g["players"][idx]
    if p["passion"] is not None and p["passion_done"] \
            and p["passion_bonus"] == "gear":
        return PASSIONS[p["passion"]]["gear_effect"]
    return None


def _visited_stats(g, idx):
    p = g["players"][idx]
    stats = {"count": len(p["visited"]), "instant": 0}
    for res in RESOURCES:
        stats[f"with_{res}"] = 0
        stats[f"on_{res}"] = 0
    for cid in p["visited"]:
        card = PARKS[cid]
        if card["instant"]:
            stats["instant"] += 1
        for res in set(card["cost"]):
            stats[f"with_{res}"] += 1
        for res in card["cost"]:
            stats[f"on_{res}"] += 1
    return stats


def _passion_met(g, idx):
    p = g["players"][idx]
    if p["passion"] is None or p["passion_done"]:
        return False
    obj = PASSIONS[p["passion"]]["objective"]
    stats = _visited_stats(g, idx)
    if obj.startswith("parks_with:"):
        _, res, n = obj.split(":")
        return stats[f"with_{res}"] >= int(n)
    if obj.startswith("res_on_parks:"):
        _, res, n = obj.split(":")
        return stats[f"on_{res}"] >= int(n)
    if obj.startswith("gear:"):
        return len(p["gear"]) >= int(obj.split(":")[1])
    if obj.startswith("instant_parks:"):
        return stats["instant"] >= int(obj.split(":")[1])
    if obj == "wildlife_photo":
        return p["wildlife_photo"]
    return False


def _check_passion(g, idx):
    if _passion_met(g, idx) and g["step"] != "passion_reward":
        g["ctx"]["return_step"] = g["step"]
        g["step"] = "passion_reward"
        p = g["players"][idx]
        _event(g, f"💛 {p['name']} completes their Passion "
               f"({PASSIONS[p['passion']]['name']})! Choose a "
               "gear effect or an end-game bonus.")
        return True
    return False


def _maybe_passion_at_turn_start(g):
    """A Passion completed outside the owner's action (season
    bonus gear/photo) is offered at the start of their next turn
    instead of being overwritten by the season setup."""
    if g["phase"] != "play" or g["step"] != "move":
        return
    idx = g["current"]
    if _passion_met(g, idx):
        g["ctx"]["return_step"] = "move"
        g["step"] = "passion_reward"
        p = g["players"][idx]
        _event(g, f"💛 {p['name']} completes their Passion "
               f"({PASSIONS[p['passion']]['name']})! Choose a "
               "gear effect or an end-game bonus.")


# ------------------------------------------------------------ parks
def _park_cost(g, idx, cid):
    cost = {}
    for res in PARKS[cid]["cost"]:
        cost[res] = cost.get(res, 0) + 1
    eff = _passion_effect(g, idx)
    if eff and eff.startswith("discount:"):
        res = eff.split(":")[1]
        if cost.get(res):
            cost[res] -= 1
            if not cost[res]:
                del cost[res]
    return cost


def _can_afford(g, idx, cid):
    p = g["players"][idx]
    cost = _park_cost(g, idx, cid)
    wild_needed = cost.pop("wildlife", 0)
    if p["resources"]["wildlife"] < wild_needed:
        return False
    deficit = sum(max(0, n - p["resources"][res])
                  for res, n in cost.items())
    return deficit <= p["resources"]["wildlife"] - wild_needed


def _pay_park(g, idx, cid):
    p = g["players"][idx]
    cost = _park_cost(g, idx, cid)
    for res, n in cost.items():
        pay = min(n, p["resources"][res])
        if pay:
            _spend(g, idx, res, pay)
        if n - pay:
            _spend(g, idx, "wildlife", n - pay)


def _visit_park(g, idx, cid, rng):
    p = g["players"][idx]
    _pay_park(g, idx, cid)
    p["visited"].append(cid)
    card = PARKS[cid]
    _event(g, f"🏞️ {p['name']} visits {card['name']} "
           f"(⭐{card['vp']}).")
    if card["instant"]:
        _event(g, "⚡ Instant: "
               + " ".join(_gain_label(x) for x in card["instant"]))
        _apply_gain_list(g, idx, card["instant"], rng)
        if _passion_effect(g, idx) == "die_on_instant":
            _roll_die(g, idx, rng)
    _check_passion(g, idx)


def _occupied(g, pos, skip_idx=None, skip_hiker=None):
    for i, p in enumerate(g["players"]):
        for h, hp in enumerate(p["hikers"]):
            if hp == pos and not (i == skip_idx and h == skip_hiker):
                return True
    if g.get("teddy") and pos in g["teddy"]["hikers"]:
        return True
    return False


def _gear_cost(g, idx, gid):
    if _passion_effect(g, idx) == "free_gear":
        return 0
    return GEAR[gid]["cost"]


def _can_buy_gear(g, idx):
    p = g["players"][idx]
    sun = p["resources"]["sun"] + p["resources"]["wildlife"]
    costs = [_gear_cost(g, idx, gid) for gid in g["gear_market"]
             if gid is not None]
    return any(sun >= c for c in costs) or sun >= 2


def _site_actionable(g, idx, pos):
    site = g["trail"][pos]
    p = g["players"][idx]
    if site == "gear":
        return _can_buy_gear(g, idx)
    if site == "trade":
        return any(p["resources"][r] > 0 for r in RESOURCES
                   if r != "wildlife")
    if site == "photocanteen":
        canteen_space = any(t is None for row in p["canteens"]
                            for t in row)
        return _total_res(p) > 0 or canteen_space
    return True


def _players_on_trail(g):
    return [i for i, p in enumerate(g["players"])
            if any(h < 9 for h in p["hikers"])]


def _move_options(g, idx):
    p = g["players"][idx]
    opts = []
    last_alone = len(_players_on_trail(g)) == 1
    for h in range(2):
        pos = p["hikers"][h]
        if pos >= 9:
            continue
        if not last_alone:
            for dest in range(pos + 1, 9):
                if _occupied(g, dest, idx, h) and not p["campfire"]:
                    continue
                if not _site_actionable(g, idx, dest):
                    continue
                occ = " 🔥" if _occupied(g, dest, idx, h) else ""
                tent = " ⛺" if dest in g["tents"] else ""
                wea = f" {RES_EMOJI[g['weather'][dest]]}" \
                    if g["weather"][dest] else ""
                opts.append({
                    "id": f"move_{h}_{dest}", "enabled": True,
                    "label": f"🥾 Hiker {h + 1} → "
                             f"{SITE_LABEL[g['trail'][dest]]}"
                             f"{wea}{tent}{occ}"})
        for end in ("parks", "photo", "gear"):
            label = {"parks": "🏞️ Parks action",
                     "photo": "📷 Take a Photo",
                     "gear": "🥾 Purchase Gear"}[end]
            first = "" if g["trail_end_first"][end] else " (first!)"
            opts.append({
                "id": f"end_{h}_{end}", "enabled": True,
                "label": f"🏁 Hiker {h + 1} → Trail's End: "
                         f"{label}{first}"})
    return opts


def pending_options(g):
    if g["phase"] == "lobby":
        opts = g.get("options", {})
        return [
            {"id": "toggle_passion_choice", "enabled": True,
             "label": "💛 Choose Passion card (deal 2, keep 1): "
                      + ("on" if opts.get("passion_choice")
                         else "off (random)")},
            {"id": "toggle_camping", "enabled": True,
             "label": "⛺ Campfire / camping mode: "
                      + ("on" if opts.get("camping") else "off")},
            {"id": "toggle_teddy", "enabled": True,
             "label": "🧸 Teddy Ranger: "
                      + ("on" if opts.get("teddy") else "off")},
        ]
    idx = actor_index(g)
    if idx is None:
        return []
    p = g["players"][idx]
    step = g["step"]
    opts = []
    if step == "passions":
        for cid in p["passion_choices"]:
            pas = PASSIONS[cid]
            opts.append({"id": f"passion_{cid}", "enabled": True,
                         "label": f"💛 {pas['name']}: "
                                  f"{_objective_label(pas)}"})
    elif step == "passion_reward":
        pas = PASSIONS[p["passion"]]
        opts.append({"id": "passion_gear", "enabled": True,
                     "label": "🥾 Gear effect: "
                              + _effect_label(pas["gear_effect"])})
        opts.append({"id": "passion_vp", "enabled": True,
                     "label": "⭐ End-game bonus: "
                              + _vp_label(pas["vp"])})
    elif step == "move":
        opts = _move_options(g, idx)
    elif step == "camp":
        pos = g["ctx"]["pos"]
        opts.append({"id": "camp_normal", "enabled": True,
                     "label": f"Visit site: "
                              f"{SITE_LABEL[g['trail'][pos]]}"})
        if g["campsite_stack"]:
            side = CAMPSITES[g["campsite_stack"][0]]
            for i, (label, pay, gain) in enumerate(side):
                if g["campsite_taken"][i]:
                    continue
                opts.append({"id": f"camp_{i}",
                             "enabled": _can_pay_camp(g, idx, pay),
                             "label": f"⛺ Campsite: {label}"})
    elif step == "parks":
        if not g["ctx"].get("visited_this_action"):
            for i, cid in enumerate(g["parks_display"]):
                if cid is not None:
                    opts.append({
                        "id": f"reserve_{i}", "enabled": True,
                        "label": f"🔖 Reserve {PARKS[cid]['name']} "
                                 f"(⭐{PARKS[cid]['vp']})"})
            if g["parks_deck"]:
                opts.append({"id": "reserve_deck", "enabled": True,
                             "label": "🔖 Reserve top Park (blind)"})
        for i, cid in enumerate(g["parks_display"]):
            if cid is not None and _can_afford(g, idx, cid):
                opts.append({
                    "id": f"visit_{i}", "enabled": True,
                    "label": f"🏞️ Visit {PARKS[cid]['name']} "
                             f"(⭐{PARKS[cid]['vp']}, pay "
                             f"{_cost_label(g, idx, cid)})"})
        for i, cid in enumerate(p["reserved"]):
            if _can_afford(g, idx, cid):
                opts.append({
                    "id": f"visitr_{i}", "enabled": True,
                    "label": f"🏞️ Visit reserved "
                             f"{PARKS[cid]['name']} "
                             f"(⭐{PARKS[cid]['vp']}, pay "
                             f"{_cost_label(g, idx, cid)})"})
        opts.append({"id": "done_parks", "enabled": True,
                     "label": "✅ Done with Parks"})
    elif step == "gearbuy":
        sun = p["resources"]["sun"] + p["resources"]["wildlife"]
        for i, gid in enumerate(g["gear_market"]):
            if gid is not None and sun >= _gear_cost(g, idx, gid):
                opts.append({
                    "id": f"buy_{i}", "enabled": True,
                    "label": f"🥾 Buy {GEAR[gid]['name']} "
                             f"(☀️{_gear_cost(g, idx, gid)}): "
                             f"{_gear_label(GEAR[gid])}"})
        if sun >= 2 and g["gear_deck"]:
            opts.append({"id": "buy_deck", "enabled": True,
                         "label": "🥾 Buy top Gear blind (☀️2)"})
        if g["ctx"].get("gear_optional"):
            opts.append({"id": "skip_gear", "enabled": True,
                         "label": "⏭️ Skip Gear"})
    elif step == "photocanteen":
        for res in RESOURCES:
            if p["resources"][res] > 0:
                opts.append({
                    "id": f"photo_{res}", "enabled": True,
                    "label": f"📷 Photo (spend {RES_EMOJI[res]})"})
        for i, tok in enumerate(g["canteen_display"]):
            if tok is not None and any(
                    t is None for row in p["canteens"] for t in row):
                opts.append({
                    "id": f"canteen_{i}", "enabled": True,
                    "label": "🍶 Canteen ("
                             + " ".join(_gain_label(x)
                                        for x in CANTEENS[tok]["gain"])
                             + ")"})
        if g["canteen_deck"] and any(
                t is None for row in p["canteens"] for t in row):
            opts.append({"id": "canteen_deck", "enabled": True,
                         "label": "🍶 Canteen (blind)"})
    elif step == "trade":
        for res in RESOURCES:
            if res != "wildlife" and p["resources"][res] > 0:
                opts.append({
                    "id": f"trade_{res}", "enabled": True,
                    "label": f"🔁 Trade {RES_EMOJI[res]} → 🦬"})
    elif step == "after":
        opts = _after_options(g, idx)
        opts.append({"id": "endturn", "enabled": True,
                     "label": "✅ End turn"})
    return opts


def _can_pay_camp(g, idx, pay):
    p = g["players"][idx]
    need = {}
    for x in pay:
        if x == "photo":
            if p["photos"] <= 0:
                return False
        elif x == "any":
            need["any"] = need.get("any", 0) + 1
        else:
            need[x] = need.get(x, 0) + 1
    for res, n in need.items():
        if res != "any" and p["resources"][res] < n:
            return False
    return _total_res(p) >= sum(need.values())


def _after_options(g, idx):
    p = g["players"][idx]
    opts = []
    triggers = g["ctx"].get("triggers", [])
    used = g["ctx"].get("used_gear", [])
    for gid in p["gear"]:
        gear = GEAR[gid]
        if gear["gain"] != ["photo1"] or gid in used:
            continue
        if gear["trigger"] in triggers and _total_res(p) > 0:
            opts.append({
                "id": f"usegear_{gid}", "enabled": True,
                "label": f"📷 {gear['name']}: spend 1 → Photo"})
    if g["shutterbug_holder"] == idx \
            and g["ctx"].get("took_photo") \
            and not g["ctx"].get("badge_used") \
            and _total_res(p) > 0:
        opts.append({"id": "badge_photo", "enabled": True,
                     "label": "🐞 Shutterbug: spend 1 → 2nd Photo"})
    return opts


def _cost_label(g, idx, cid):
    cost = _park_cost(g, idx, cid)
    return " ".join(RES_EMOJI[r] * n for r, n in cost.items()) \
        or "free"


def _gear_label(gear):
    trig = {"reserve": "when reserving", "photo": "when photo",
            "wildlife": "when trading for 🦬",
            "die": "when rolling die"}.get(gear["trigger"])
    if trig is None and gear["trigger"].startswith("site:"):
        trig = "at " + SITE_LABEL[gear["trigger"][5:]]
    gain = " ".join(_gain_label(x) if x != "photo1" else "1→📷"
                    for x in gear["gain"])
    return f"{gain} {trig}"


def _objective_label(pas):
    obj = pas["objective"]
    if obj.startswith("parks_with:"):
        _, res, n = obj.split(":")
        return f"visit {n} Parks with {RES_EMOJI[res]} in cost"
    if obj.startswith("res_on_parks:"):
        _, res, n = obj.split(":")
        return f"visit Parks with {n}{RES_EMOJI[res]} in costs"
    if obj.startswith("gear:"):
        return f"purchase {obj.split(':')[1]} Gear"
    if obj.startswith("instant_parks:"):
        return f"visit {obj.split(':')[1]} ⚡ Parks"
    return "trade 🦬 for a Photo"


def _effect_label(eff):
    if eff.startswith("discount:"):
        return f"Parks cost 1 less {RES_EMOJI[eff.split(':')[1]]}"
    if eff.startswith("convert:"):
        res = eff.split(":")[1]
        return f"when gaining {RES_EMOJI[res]}, may convert to 🦬"
    return {"free_gear": "Gear is free",
            "die_on_canteen": "🎲 when you fill a canteen",
            "wildlife_2photos": "🦬 → 📷📷",
            "die_on_instant": "🎲 when visiting a ⚡ Park"}.get(
                eff, eff)


def _vp_label(vp):
    if vp.startswith("per_park_with:"):
        return f"1⭐ per Park with {RES_EMOJI[vp.split(':')[1]]}"
    if vp.startswith("per2_on_parks:"):
        return f"1⭐ per 2{RES_EMOJI[vp.split(':')[1]]} on Parks"
    return {"per_gear": "1⭐ per Gear",
            "per3_photos": "1⭐ per 3 Photos",
            "per_instant_park": "1⭐ per ⚡ Park"}.get(vp, vp)


# ------------------------------------------------------------ flow
def _refill_displays(g):
    for i in range(3):
        if g["parks_display"][i] is None and g["parks_deck"]:
            g["parks_display"][i] = g["parks_deck"].pop()
        if g["gear_market"][i] is None and g["gear_deck"]:
            g["gear_market"][i] = g["gear_deck"].pop()
        if g["canteen_display"][i] is None and g["canteen_deck"]:
            g["canteen_display"][i] = g["canteen_deck"].pop()


def _finish_action(g, idx, rng):
    """After a site/end action: pending Parks (canteen/gear
    grants), then after-step options or straight to end of turn."""
    if g["step"] == "passion_reward":
        # Reward choice interrupts the end of this action; resume
        # finishing it (not a fresh move) once chosen.
        g["ctx"]["action_done"] = True
        return
    if g["ctx"].pop("pending_parks", False):
        g["step"] = "parks"
        return
    if _after_options(g, idx):
        g["step"] = "after"
        return
    _end_turn(g, rng)


def _end_turn(g, rng):
    idx = g["current"]
    p = g["players"][idx]
    # Backpack limit 12: discard cheapest excess.
    while _total_res(p) > 12:
        res = _cheapest(p)
        _spend(g, idx, res)
        _event(g, f"🎒 {p['name']} discards {RES_EMOJI[res]} "
               "(backpack limit 12).")
    _refill_displays(g)
    g["ctx"] = {}
    if all(h >= 9 for q in g["players"] for h in q["hikers"]) \
            and (not g.get("teddy")
                 or all(h >= 9 for h in g["teddy"]["hikers"])):
        _end_season(g, rng)
        return
    # Next player with a hiker on the trail, clockwise.
    n = len(g["players"])
    g["turns_since_teddy"] = g.get("turns_since_teddy", 0) + 1
    if g.get("teddy") and g["turns_since_teddy"] >= n:
        g["teddy_due"] = True
        g["turns_since_teddy"] = 0
    for step_i in range(1, n + 1):
        nxt = (idx + step_i) % n
        if any(h < 9 for h in g["players"][nxt]["hikers"]):
            g["current"] = nxt
            break
    g["step"] = "move"
    _maybe_teddy(g, rng)
    _maybe_passion_at_turn_start(g)
    if g["phase"] == "play" and all(
            h >= 9 for q in g["players"] for h in q["hikers"]):
        _end_season(g, rng)


def _maybe_teddy(g, rng):
    if not g.get("teddy") or not g.get("teddy_due"):
        return
    g["teddy_due"] = False
    teddy = g["teddy"]
    if all(h >= 9 for h in teddy["hikers"]):
        return
    if not teddy["deck"]:
        teddy["deck"] = _shuffle(rng, teddy["discard"])
        teddy["discard"] = []
    if not teddy["deck"]:
        return
    card = teddy["deck"].pop()
    teddy["discard"].append(card)
    which, move, end = card
    # Front = furthest hiker, back = rearmost.
    order = sorted(range(2), key=lambda h: teddy["hikers"][h])
    h = order[1] if which == "front" else order[0]
    if teddy["hikers"][h] >= 9:
        h = order[0] if which == "front" else order[1]
    pos = teddy["hikers"][h]
    if move == "next":
        dest = next((d for d in range(pos + 1, 9)
                     if not _occupied(g, d)), 9)
    else:
        dest = min(9, pos + int(move))
    teddy["hikers"][h] = dest
    _event(g, f"🧸 Ranger Teddy moves his {which} hiker to "
           + ("Trail's End." if dest >= 9
              else SITE_LABEL[g["trail"][dest]] + "."))
    if dest >= 9:
        teddy["end_choice"][h] = end
        if not g["trail_end_first"][end]:
            g["trail_end_first"][end] = True
            if end == "parks":
                g["first_hiker"] = "teddy"
                _event(g, "🧸 Teddy keeps the First Hiker token.")
        _teddy_site_action(g, end, rng)
        return
    if g["weather"][dest]:
        _event(g, f"🧸 Teddy discards the "
               f"{RES_EMOJI[g['weather'][dest]]} weather.")
        g["weather"][dest] = None
    if g["shutterbug_site"] == dest:
        g["shutterbug_holder"] = "teddy"
        _event(g, "🧸 Teddy gains the Shutterbug Badge.")
    if dest in g["tents"]:
        g["tents"].remove(dest)
        free = [i for i in range(4) if not g["campsite_taken"][i]]
        if free:
            g["campsite_taken"][free[-1]] = True
        _event(g, "🧸 Teddy pitches a tent on a campsite.")
    site = g["trail"][dest]
    if site in ("parks", "gear"):
        _teddy_site_action(g, site, rng)


def _teddy_site_action(g, kind, rng):
    if kind == "parks":
        for i in range(2, -1, -1):
            if g["parks_display"][i] is not None:
                cid = g["parks_display"][i]
                g["parks_display"][i] = None
                _event(g, f"🧸 Teddy visits (and discards) "
                       f"{PARKS[cid]['name']}.")
                break
        _refill_displays(g)
    elif kind == "gear":
        for i in range(2, -1, -1):
            if g["gear_market"][i] is not None:
                gid = g["gear_market"][i]
                g["gear_market"][i] = None
                _event(g, f"🧸 Teddy buys (and discards) "
                       f"{GEAR[gid]['name']}.")
                break
        _refill_displays(g)


def _season_bonus_value(g, idx, kind):
    p = g["players"][idx]
    stats = _visited_stats(g, idx)
    if kind.startswith("backpack:"):
        return p["resources"][kind.split(":")[1]]
    if kind.startswith("visited:"):
        return stats[f"on_{kind.split(':')[1]}"]
    if kind == "gear_sun":
        return sum(GEAR[gid]["cost"] for gid in p["gear"])
    if kind == "canteens":
        return sum(1 for row in p["canteens"] for t in row
                   if t is not None)
    if kind == "instant_visited":
        return stats["instant"]
    return 0


def _end_season(g, rng):
    season = g["season"]
    bonus = SEASON_BONUSES[season][g["season_bonuses"][str(season)]]
    values = [_season_bonus_value(g, i, bonus["kind"])
              for i in range(len(g["players"]))]
    best = max(values) if values else 0
    if best > 0:
        for i, v in enumerate(values):
            if v == best:
                p = g["players"][i]
                _event(g, f"🍂 {p['name']} earns the "
                       f"{SEASONS[season - 1]} bonus: "
                       f"{bonus['label']}.")
                reward = bonus["reward"]
                if reward == "points3":
                    p["bonus_points"] += 3
                elif reward == "die2":
                    _roll_die(g, i, rng)
                    _roll_die(g, i, rng)
                elif reward == "gear_free":
                    _gain_top_gear(g, i, rng)
                elif reward == "canteen":
                    if g["canteen_deck"]:
                        _gain_canteen(g, i, g["canteen_deck"].pop())
                elif reward == "reserve":
                    _reserve_top(g, i, rng)
                elif reward == "photo":
                    _take_photo(g, i, rng)
    # Gear market: discard rightmost, slide, refill.
    if g["gear_market"] and g["gear_market"][-1] is not None:
        g["gear_market"] = [None] + g["gear_market"][:-1]
    _refill_displays(g)
    if season >= 3:
        _end_game(g)
        return
    if g["campsite_stack"]:
        g["campsite_stack"].pop(0)
    g["season"] = season + 1
    _setup_season(g, rng)
    first = g["first_hiker"]
    g["current"] = first if isinstance(first, int) else 0
    g["step"] = "move"
    g["turns_since_teddy"] = 0
    g["teddy_due"] = bool(g.get("teddy")) and first == "teddy"
    _event(g, f"🍂 {SEASONS[g['season'] - 1]} begins! "
           f"{g['players'][g['current']]['name']} hikes first.")
    _maybe_teddy(g, rng)
    _maybe_passion_at_turn_start(g)


def score(g, idx, final=False):
    p = g["players"][idx]
    total = sum(PARKS[cid]["vp"] for cid in p["visited"])
    total += p["photos"] + p["bonus_points"]
    if p["passion"] is not None and p["passion_done"] \
            and p["passion_bonus"] == "vp":
        vp = PASSIONS[p["passion"]]["vp"]
        stats = _visited_stats(g, idx)
        if vp.startswith("per_park_with:"):
            total += stats[f"with_{vp.split(':')[1]}"]
        elif vp.startswith("per2_on_parks:"):
            total += stats[f"on_{vp.split(':')[1]}"] // 2
        elif vp == "per_gear":
            total += len(p["gear"])
        elif vp == "per3_photos":
            total += p["photos"] // 3
        elif vp == "per_instant_park":
            total += stats["instant"]
    if final:
        # Photo Bonus + First Hiker token.
        photos = [q["photos"] for q in g["players"]]
        ranked = sorted(set(photos), reverse=True)
        if ranked and ranked[0] > 0 and p["photos"] == ranked[0]:
            total += 3 if len(g["players"]) == 2 else 4
        elif len(g["players"]) >= 3 and len(ranked) > 1 \
                and ranked[1] > 0 and p["photos"] == ranked[1]:
            total += 2
        if g["first_hiker"] == idx:
            total += 1
    return total


def scores(g, final=False):
    return [score(g, i, final=final)
            for i in range(len(g["players"]))]


def _end_game(g):
    g["phase"] = "game_end"
    g["step"] = "move"
    totals = scores(g, final=True)
    best = max(totals)
    tied = [i for i, t in enumerate(totals) if t == best]
    if len(tied) > 1:
        most_parks = max(len(g["players"][i]["visited"])
                         for i in tied)
        tied = [i for i in tied
                if len(g["players"][i]["visited"]) == most_parks]
    g["winners"] = [g["players"][i]["name"] for i in tied]
    g["winner"] = g["winners"][0] if g["winners"] else None
    _event(g, "🏆 Game end — " + ", ".join(
        f"{p['name']} {totals[i]}"
        for i, p in enumerate(g["players"]))
        + f". {', '.join(g['winners'])} wins!")


def _resolve_site(g, idx, pos, rng):
    site = g["trail"][pos]
    p = g["players"][idx]
    g["ctx"].setdefault("triggers", []).append(f"site:{site}")
    if g["weather"][pos]:
        wea = g["weather"][pos]
        g["weather"][pos] = None
        _event(g, f"{RES_EMOJI[wea]} {p['name']} picks up the "
               "weather token.")
        _gain(g, idx, wea, rng)
    if g["shutterbug_site"] == pos:
        g["shutterbug_holder"] = idx
        _event(g, f"🐞 {p['name']} gains the Shutterbug Badge!")
    _trigger(g, idx, f"site:{site}", rng)
    if g["step"] == "passion_reward":
        g["ctx"]["pending_site"] = site
        return
    _site_action(g, idx, site, rng)


def _site_action(g, idx, site, rng):
    p = g["players"][idx]
    if site in ("forest", "mountain"):
        _gain(g, idx, site, rng)
        _event(g, f"{RES_EMOJI[site]} {p['name']} gains a "
               f"{site}.")
        _finish_action(g, idx, rng)
    elif site in ("sun", "water"):
        _gain(g, idx, site, rng, count=2)
        _event(g, f"{RES_EMOJI[site]}{RES_EMOJI[site]} "
               f"{p['name']} gains 2 {site}.")
        _finish_action(g, idx, rng)
    elif site == "die":
        _roll_die(g, idx, rng)
        _finish_action(g, idx, rng)
    elif site == "gear":
        g["ctx"]["gear_optional"] = False
        g["step"] = "gearbuy"
    elif site == "parks":
        g["ctx"]["visited_this_action"] = False
        g["step"] = "parks"
    elif site == "photocanteen":
        g["step"] = "photocanteen"
    elif site == "trade":
        g["step"] = "trade"


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    action_id = str(action_id)
    if g["phase"] == "lobby":
        if action_id.startswith("toggle_"):
            name = action_id[len("toggle_"):]
            return set_option(g, name,
                              not g["options"].get(name))
        return "game is in the lobby"
    if g["phase"] != "play":
        return "game is not in play"
    if player_index != actor_index(g):
        return "not your turn"
    idx = player_index
    p = g["players"][idx]
    step = g["step"]

    if step == "passions":
        if not action_id.startswith("passion_"):
            return "choose a Passion card"
        cid = int(action_id.split("_")[1])
        if cid not in p["passion_choices"]:
            return "that Passion is not one of your choices"
        p["passion"] = cid
        p["passion_choices"] = []
        _event(g, f"💛 {p['name']}'s Passion: "
               f"{PASSIONS[cid]['name']}.")
        nxt = next((i for i, q in enumerate(g["players"])
                    if q["passion_choices"]), None)
        if nxt is not None:
            g["current"] = nxt
        else:
            g["step"] = "move"
            first = g["first_hiker"]
            g["current"] = first if isinstance(first, int) else 0
            _maybe_teddy(g, rng)
        return None

    if step == "passion_reward":
        if action_id not in ("passion_gear", "passion_vp"):
            return "choose your Passion reward"
        p["passion_done"] = True
        p["passion_bonus"] = "gear" if action_id == "passion_gear" \
            else "vp"
        _event(g, f"💛 {p['name']} chooses the "
               + ("gear effect." if p["passion_bonus"] == "gear"
                  else "end-game bonus."))
        g["step"] = g["ctx"].pop("return_step", "move")
        if g["ctx"].pop("pending_site", None):
            _site_action(g, idx, g["trail"][g["ctx"]["pos"]], rng)
        elif g["step"] in ("move", "parks", "gearbuy",
                           "photocanteen", "trade", "camp",
                           "after"):
            if g["ctx"].get("action_done"):
                _finish_action(g, idx, rng)
        return None

    if step == "move":
        if action_id.startswith("move_"):
            _, h, dest = action_id.split("_")
            h, dest = int(h), int(dest)
            if not any(o["id"] == action_id
                       for o in _move_options(g, idx)):
                return "that move is not available"
            if _occupied(g, dest, idx, h):
                p["campfire"] = False
                _event(g, f"🔥 {p['name']} extinguishes the "
                       "campfire to share a site.")
            p["hikers"][h] = dest
            g["ctx"] = {"pos": dest, "hiker": h, "triggers": [],
                        "used_gear": []}
            _event(g, f"🥾 {p['name']} hikes to "
                   f"{SITE_LABEL[g['trail'][dest]]}.")
            if dest in g["tents"] and g["campsite_stack"]:
                g["step"] = "camp"
            else:
                _resolve_site(g, idx, dest, rng)
            return None
        if action_id.startswith("end_"):
            _, h, end = action_id.split("_", 2)
            h = int(h)
            if not any(o["id"] == action_id
                       for o in _move_options(g, idx)):
                return "that move is not available"
            p["hikers"][h] = 9
            p["end_choice"][h] = end
            g["ctx"] = {"pos": 9, "hiker": h, "triggers": [],
                        "used_gear": []}
            first = not g["trail_end_first"][end]
            g["trail_end_first"][end] = True
            _event(g, f"🏁 {p['name']} reaches Trail's End "
                   f"({end}).")
            if end == "parks":
                if first:
                    g["first_hiker"] = idx
                    _event(g, f"🥾 {p['name']} takes the First "
                           "Hiker token.")
                g["ctx"]["visited_this_action"] = False
                g["step"] = "parks"
            elif end == "photo":
                if first:
                    _gain(g, idx, "wildlife", rng)
                    _event(g, f"🦬 {p['name']} gains Wildlife "
                           "(first to the Photo space).")
                res = _cheapest(p)
                if res:
                    _take_photo(g, idx, rng, pay_res=res)
                    _event(g, f"📷 {p['name']} takes a Photo.")
                if g["step"] != "passion_reward":
                    _finish_action(g, idx, rng)
                else:
                    g["ctx"]["action_done"] = True
            elif end == "gear":
                if first:
                    _gain(g, idx, "sun", rng)
                    _event(g, f"☀️ {p['name']} gains Sun (first "
                           "to the Gear space).")
                g["ctx"]["gear_optional"] = True
                g["step"] = "gearbuy"
            return None
        return "move a hiker"

    if step == "camp":
        pos = g["ctx"]["pos"]
        if action_id == "camp_normal":
            _resolve_site(g, idx, pos, rng)
            return None
        if action_id.startswith("camp_"):
            i = int(action_id.split("_")[1])
            if not g["campsite_stack"] or g["campsite_taken"][i]:
                return "that campsite is taken"
            label, pay, gain = CAMPSITES[g["campsite_stack"][0]][i]
            if not _can_pay_camp(g, idx, pay):
                return "you cannot pay for that campsite"
            g["campsite_taken"][i] = True
            if pos in g["tents"]:
                g["tents"].remove(pos)
            for x in pay:
                if x == "photo":
                    p["photos"] -= 1
                    g["photos_left"] += 1
                elif x == "any":
                    _spend(g, idx, _cheapest(p))
                else:
                    _spend(g, idx, x)
            _event(g, f"⛺ {p['name']} camps: {label}.")
            g["ctx"].setdefault("triggers", [])
            _apply_gain_list(g, idx, list(gain), rng)
            if g["step"] != "passion_reward":
                if g["ctx"].pop("pending_parks", False):
                    g["ctx"]["visited_this_action"] = False
                    g["step"] = "parks"
                else:
                    _finish_action(g, idx, rng)
            else:
                g["ctx"]["action_done"] = True
            return None
        return "choose the site or a campsite"

    if step == "parks":
        if action_id == "done_parks":
            _finish_action(g, idx, rng)
            return None
        if action_id.startswith("reserve_"):
            if g["ctx"].get("visited_this_action"):
                return "you already visited Parks this action"
            what = action_id[len("reserve_"):]
            if what == "deck":
                if not g["parks_deck"]:
                    return "the Parks deck is empty"
                cid = g["parks_deck"].pop()
            else:
                slot = int(what)
                cid = g["parks_display"][slot]
                if cid is None:
                    return "that Park is gone"
                g["parks_display"][slot] = None
            p["reserved"].append(cid)
            _event(g, f"🔖 {p['name']} reserves "
                   f"{PARKS[cid]['name']}.")
            g["ctx"].setdefault("triggers", []).append("reserve")
            _trigger(g, idx, "reserve", rng)
            if g["step"] != "passion_reward":
                _finish_action(g, idx, rng)
            else:
                g["ctx"]["action_done"] = True
            return None
        if action_id.startswith("visit"):
            reserved = action_id.startswith("visitr_")
            slot = int(action_id.split("_")[1])
            cid = p["reserved"][slot] if reserved \
                else g["parks_display"][slot]
            if cid is None:
                return "that Park is gone"
            if not _can_afford(g, idx, cid):
                return "you cannot afford that Park"
            if reserved:
                p["reserved"].pop(slot)
            else:
                g["parks_display"][slot] = None
            g["ctx"]["visited_this_action"] = True
            _visit_park(g, idx, cid, rng)
            return None
        return "reserve or visit a Park"

    if step == "gearbuy":
        if action_id == "skip_gear" \
                and g["ctx"].get("gear_optional"):
            _finish_action(g, idx, rng)
            return None
        if action_id == "buy_deck":
            if p["resources"]["sun"] \
                    + p["resources"]["wildlife"] < 2:
                return "Gear from the deck costs 2 Sun"
            _pay_sun(g, idx, 2)
            _gain_top_gear(g, idx, rng)
        elif action_id.startswith("buy_"):
            slot = int(action_id.split("_")[1])
            gid = g["gear_market"][slot]
            if gid is None:
                return "that Gear is gone"
            cost = _gear_cost(g, idx, gid)
            if p["resources"]["sun"] \
                    + p["resources"]["wildlife"] < cost:
                return "you cannot afford that Gear"
            _pay_sun(g, idx, cost)
            g["gear_market"][slot] = None
            p["gear"].append(gid)
            _event(g, f"🥾 {p['name']} buys {GEAR[gid]['name']} "
                   f"(☀️{cost}).")
            _check_passion(g, idx)
        else:
            return "buy Gear"
        if g["step"] != "passion_reward":
            _finish_action(g, idx, rng)
        else:
            g["ctx"]["action_done"] = True
        return None

    if step == "photocanteen":
        if action_id.startswith("photo_"):
            res = action_id.split("_")[1]
            if not _take_photo(g, idx, rng, pay_res=res):
                return "you cannot take that Photo"
            _event(g, f"📷 {p['name']} takes a Photo.")
        elif action_id.startswith("canteen_"):
            what = action_id[len("canteen_"):]
            if what == "deck":
                if not g["canteen_deck"]:
                    return "no canteens left"
                tok = g["canteen_deck"].pop()
            else:
                slot = int(what)
                tok = g["canteen_display"][slot]
                if tok is None:
                    return "that canteen is gone"
                g["canteen_display"][slot] = None
                if g["canteen_deck"]:
                    g["canteen_display"][slot] = \
                        g["canteen_deck"].pop()
            if not _gain_canteen(g, idx, tok):
                return "your canteen rows are full"
        else:
            return "take a Photo or gain a Canteen"
        if g["step"] != "passion_reward":
            _finish_action(g, idx, rng)
        else:
            g["ctx"]["action_done"] = True
        return None

    if step == "trade":
        if not action_id.startswith("trade_"):
            return "trade a resource for Wildlife"
        res = action_id.split("_")[1]
        if res == "wildlife" or p["resources"].get(res, 0) <= 0:
            return "you do not have that resource"
        _spend(g, idx, res)
        _gain(g, idx, "wildlife", rng)
        _event(g, f"🔁 {p['name']} trades {RES_EMOJI[res]} "
               "for 🦬.")
        g["ctx"].setdefault("triggers", []).append("wildlife")
        _trigger(g, idx, "wildlife", rng)
        if g["step"] != "passion_reward":
            _finish_action(g, idx, rng)
        else:
            g["ctx"]["action_done"] = True
        return None

    if step == "after":
        if action_id == "endturn":
            _end_turn(g, rng)
            return None
        if action_id == "badge_photo":
            if not any(o["id"] == action_id
                       for o in _after_options(g, idx)):
                return "the Shutterbug photo is not available"
            g["ctx"]["badge_used"] = True
            _take_photo(g, idx, rng, pay_res=_cheapest(p))
            _event(g, f"📷 {p['name']} takes a second Photo "
                   "(Shutterbug).")
            if g["step"] != "passion_reward" \
                    and not _after_options(g, idx):
                _end_turn(g, rng)
            return None
        if action_id.startswith("usegear_"):
            gid = int(action_id.split("_")[1])
            if not any(o["id"] == action_id
                       for o in _after_options(g, idx)):
                return "that Gear cannot trigger now"
            g["ctx"].setdefault("used_gear", []).append(gid)
            _take_photo(g, idx, rng, pay_res=_cheapest(p))
            _event(g, f"📷 {p['name']} uses {GEAR[gid]['name']} "
                   "for a Photo.")
            if g["step"] != "passion_reward" \
                    and not _after_options(g, idx):
                _end_turn(g, rng)
            return None
        return "end your turn"

    return "unknown step"


def _pay_sun(g, idx, cost):
    p = g["players"][idx]
    pay = min(cost, p["resources"]["sun"])
    if pay:
        _spend(g, idx, "sun", pay)
    if cost - pay:
        _spend(g, idx, "wildlife", cost - pay)


# ------------------------------------------------------------ views
def _res_text(p):
    return " ".join(f"{RES_EMOJI[r]}{p['resources'][r]}"
                    for r in RESOURCES if p["resources"][r]) or "—"


def render_text(g):
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        opts = g.get("options", {})
        return (f"🏞️ <b>Parks lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                f"💛 Passion choice: "
                f"{'on' if opts.get('passion_choice') else 'off'} · "
                f"⛺ Camping: "
                f"{'on' if opts.get('camping') else 'off'} · "
                f"🧸 Teddy Ranger: "
                f"{'on' if opts.get('teddy') else 'off'}\n"
                "Tap 🙋 Join Parks, add NPCs if you like, toggle "
                "the options, then ▶️ Start game — or open the "
                "Mini App below.")
    season = SEASONS[min(g["season"], 3) - 1]
    bonus = SEASON_BONUSES[min(g["season"], 3)][
        g["season_bonuses"][str(min(g["season"], 3))]]
    lines = [f"🏞️ <b>Parks</b> — {season} · 🍂 {bonus['label']}"]
    trail = []
    for pos, site in enumerate(g["trail"]):
        here = "".join("🥾" for p in g["players"]
                       for h in p["hikers"] if h == pos)
        if g.get("teddy"):
            here += "🧸" * sum(1 for h in g["teddy"]["hikers"]
                               if h == pos)
        wea = RES_EMOJI[g["weather"][pos]] if g["weather"][pos] \
            else ""
        tent = "⛺" if pos in g["tents"] else ""
        bug = "🐞" if g["shutterbug_site"] == pos else ""
        trail.append(f"{SITE_LABEL[site].split(' ')[0]}{wea}"
                      f"{tent}{bug}{here}")
    lines.append("Trail: " + " → ".join(trail) + " → 🏁")
    lines.append("Parks: " + " · ".join(
        f"{PARKS[cid]['name']} ⭐{PARKS[cid]['vp']} "
        f"({_cost_label(g, g['current'], cid)})"
        if cid is not None else "—"
        for cid in g["parks_display"]))
    lines.append("Gear: " + " · ".join(
        f"{GEAR[gid]['name']} ☀️{GEAR[gid]['cost']}"
        if gid is not None else "—" for gid in g["gear_market"]))
    totals = scores(g, final=g["phase"] == "game_end")
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        passion = PASSIONS[p["passion"]]["name"] \
            if p["passion"] is not None else "choosing…"
        lines.append(
            f"{turn}<b>{p['name']}</b> — ⭐{totals[i]} · "
            f"{_res_text(p)} · 📷{p['photos']} · "
            f"🏞️{len(p['visited'])} · 🥾{len(p['gear'])} · "
            f"{'🔥' if p['campfire'] else '🪵'} · 💛 {passion}"
            + (" 🐞" if g["shutterbug_holder"] == i else "")
            + (" 🥾First" if g["first_hiker"] == i else ""))
    if g.get("teddy"):
        lines.append("🧸 Ranger Teddy — hikers at "
                     + ", ".join(str(h) for h in
                                 g["teddy"]["hikers"])
                     + (" · 🐞" if g["shutterbug_holder"] == "teddy"
                        else "")
                     + (" · First Hiker"
                        if g["first_hiker"] == "teddy" else ""))
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def state_for_player(g, viewer_index):
    """Board JSON: decks stay hidden (counts only); Passion
    choices are private to their owner."""
    totals = scores(g, final=g["phase"] == "game_end") \
        if g["players"] else []
    players = []
    for i, p in enumerate(g["players"]):
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "hikers": list(p["hikers"]),
            "end_choice": list(p["end_choice"]),
            "resources": dict(p["resources"]),
            "campfire": p["campfire"],
            "canteens": [list(r) for r in p["canteens"]],
            "canteen_filled": list(p["canteen_filled"]),
            "gear": list(p["gear"]), "photos": p["photos"],
            "visited": list(p["visited"]),
            "reserved": list(p["reserved"]),
            "passion": p["passion"],
            "passion_choices": list(p["passion_choices"])
            if i == viewer_index else [],
            "passion_choices_count": len(p["passion_choices"]),
            "passion_done": p["passion_done"],
            "passion_bonus": p["passion_bonus"],
            "bonus_points": p["bonus_points"],
            "score": totals[i] if i < len(totals) else 0,
        })
    season = min(g["season"], 3)
    bonus_idx = g["season_bonuses"].get(str(season)) \
        if g["season_bonuses"] else None
    return {
        "phase": g["phase"], "step": g["step"],
        "season": g["season"], "season_name": SEASONS[season - 1],
        "current": g["current"], "actor": actor_index(g),
        "options": dict(g.get("options", {})),
        "trail": list(g["trail"]), "weather": list(g["weather"]),
        "shutterbug_site": g["shutterbug_site"],
        "shutterbug_holder": g["shutterbug_holder"],
        "first_hiker": g["first_hiker"],
        "parks_display": list(g["parks_display"]),
        "parks_left": len(g["parks_deck"]),
        "gear_market": list(g["gear_market"]),
        "gear_left": len(g["gear_deck"]),
        "canteen_display": list(g["canteen_display"]),
        "canteen_left": len(g["canteen_deck"]),
        "season_bonus": SEASON_BONUSES[season][bonus_idx]
        if bonus_idx is not None else None,
        "season_bonus_idx": bonus_idx,
        "campsite": g["campsite_stack"][0]
        if g["campsite_stack"] else None,
        "campsite_taken": list(g["campsite_taken"]),
        "campsites_left": len(g["campsite_stack"]),
        "tents": list(g["tents"]),
        "teddy": {"hikers": list(g["teddy"]["hikers"]),
                  "end_choice": list(g["teddy"]["end_choice"])}
        if g.get("teddy") else None,
        "trail_end_first": dict(g["trail_end_first"]),
        "players": players,
        "parks": {str(cid): PARKS[cid] for cid in
                  [c for c in g["parks_display"] if c is not None]
                  + [c for p in g["players"]
                     for c in p["visited"] + p["reserved"]]},
        "gear_cards": {str(gid): GEAR[gid] for gid in
                       [x for x in g["gear_market"]
                        if x is not None]
                       + [x for p in g["players"]
                          for x in p["gear"]]},
        "passions": {str(i): PASSIONS[i] for i in
                     [p["passion"] for p in g["players"]
                      if p["passion"] is not None]
                     + (list(g["players"][viewer_index]
                             ["passion_choices"])
                        if 0 <= viewer_index < len(g["players"])
                        else [])},
        "canteen_tokens": {str(tok): CANTEENS[tok] for tok in
                           [t for t in g["canteen_display"]
                            if t is not None]
                           + [t for p in g["players"]
                              for row in p["canteens"] for t in row
                              if t is not None]},
        "campsite_actions": CAMPSITES[g["campsite_stack"][0]]
        if g["campsite_stack"] else [],
        "pending_options": pending_options(g),
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC
def _evaluate(g, idx):
    p = g["players"][idx]
    value = score(g, idx) * 10
    value += sum(p["resources"][r] * w for r, w in
                 (("mountain", 1.0), ("forest", 1.0), ("sun", 0.6),
                  ("water", 0.6), ("wildlife", 1.4)))
    value += len(p["gear"]) * 1.2 + len(p["reserved"]) * 0.6
    # A Parks action you can already afford is worth heading for.
    affordable = [PARKS[cid]["vp"] for cid in
                  g["parks_display"] + p["reserved"]
                  if cid is not None and _can_afford(g, idx, cid)]
    if affordable:
        value += max(affordable) * 4.0
    value += sum(1 for row in p["canteens"] for t in row
                 if t is not None) * 0.8
    value += sum(max(0, h) for h in p["hikers"]) * 0.15
    if p["campfire"]:
        value += 0.5
    if g["shutterbug_holder"] == idx:
        value += 0.7
    if g["first_hiker"] == idx:
        value += 1.0
    # Prefer visiting parks over hoarding late.
    value += len(p["visited"]) * 1.0
    return value


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    opts = [o for o in pending_options(g) if o.get("enabled", True)]
    if not opts:
        return None
    if g["step"] == "passions":
        return opts[0]["id"]
    best, best_value = None, None
    for opt in opts:
        sim = copy.deepcopy(g)
        err = apply_action(sim, idx, opt["id"],
                           rng=random.Random(12345))
        if err:
            continue
        value = _evaluate(sim, idx)
        # Small biases: don't end parks/turn while value remains,
        # and prefer earlier sites slightly (more stops).
        if opt["id"] in ("done_parks", "endturn", "skip_gear",
                         "camp_normal"):
            value -= 0.4
        if opt["id"].startswith("move_"):
            dest = int(opt["id"].split("_")[2])
            value -= dest * 0.12
        value += rng.random() * 0.05
        if best_value is None or value > best_value:
            best, best_value = opt["id"], value
    return best or opts[0]["id"]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act
    or the game ends.  on_step (replay ticks) is called once
    before the first NPC decision, then after each decision."""
    rng = rng or random
    guard = 0
    started = False
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 3000:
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
    "🏞️ <b>Parks</b> (2-5 players, 2nd edition) — hike two "
    "hikers down the trail over <b>3 seasons</b> (Spring, "
    "Summer, Fall), collecting resources to visit National "
    "Parks.\n"
    "• Each turn move one hiker forward to an unoccupied Trail "
    "Site (sharing a site extinguishes your campfire 🔥; it "
    "starts lit only with 4-5 players and relights each "
    "season). First to a site takes its weather token ☀️/💧; "
    "landing on the 🐞 Shutterbug site takes the badge (a "
    "second photo once per turn).\n"
    "• Sites: 🌲 Forest, ⛰️ Mountain, ☀️☀️ 2 Sun, 💧💧 2 "
    "Water, 🎲 Trail Die, 🥾 buy Gear (Sun), 📷 Photo (1 "
    "resource, ⭐1) or 🍶 Canteen, 🔁 trade 1 for 🦬 Wildlife "
    "(wild, but a 🦬 in a Park cost must be paid with 🦬), and "
    "🏞️ Parks in the middle: reserve 1 Park or visit as many "
    "as you can pay for (⚡ instant parks pay out at once).\n"
    "• Gained 💧 fills a canteen row once per season for both "
    "tokens' benefits. Backpack limit 12. At Trail's End choose "
    "🏞️ Parks (first takes the First Hiker token), 📷 Photo "
    "(first gains 🦬) or 🥾 Gear (first gains ☀️). When only "
    "one player is left on the trail, their hikers go straight "
    "to Trail's End.\n"
    "• 💛 Passion: complete its objective, then choose a gear "
    "effect or an end-game bonus. Season bonuses reward the "
    "most of the pictured thing. Final score: Parks + Photos "
    "+ Photo Bonus (most 📷: 3⭐ with 2 players, 4⭐ with 3-5 "
    "plus 2⭐ for second) + Passion bonus + First Hiker ⭐1. "
    "Ties: most Parks, else shared.\n"
    "• Lobby options: 💛 choose your Passion (deal 2, keep 1) "
    "vs random, ⛺ camping mode (tents → Campsite actions), "
    "🧸 Teddy Ranger (blocking automa hikers).\n"
    "Commands: /parks /parks_join /parks_join_npc "
    "/parks_passion /parks_camping /parks_teddy /parks_start "
    "/parks_act &lt;action&gt; /parks_cancel /parks_rules "
    "/parks_rematch — or tap the trail in the Mini App."
)
