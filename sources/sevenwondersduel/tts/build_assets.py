"""Slice the TTS sheets in this folder into the Mini App webp
sprite sheets (FB-0341) and print contact sheets to /tmp.

Run from the repo root:
    python3 sources/sevenwondersduel/tts/build_assets.py
Then paste the printed SW_ART block into
assets/sevenwondersduel/scripts/sevenwondersduel.js if the
ordering changed.  Mapping: engine id -> named card cell in
the TTS mod (see README.md); names were verified visually on
the contact sheets (printed name == engine name), which is
how the Tribunal/Courthouse and Decree-kind engine fixes were
found.  Age backs are assigned by printed numeral because
the mod's backs are rotated against its decks.
"""
import json, os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "..", "..", "..")
sys.path.insert(0, ROOT)
from PIL import Image, ImageDraw, ImageOps
import sevenwondersduel as SW

HERE = os.path.dirname(os.path.abspath(__file__))
# card name (lowercase, as named in the TTS mod) ->
# (sheet stem, cell index, grid width, grid height)
NAMED = {'rostrum': ('age2', 1, 10, 7), 'laboratory': ('age2', 10, 10, 7), 'customs house': ('age2', 22, 10, 7), 'dispensary': ('age2', 2, 10, 7), 'horse breeders': ('age2', 13, 10, 7), 'forum': ('age2', 16, 10, 7), 'parade ground': ('age2', 3, 10, 7), 'statue': ('age2', 0, 10, 7), 'tribunal': ('age2', 11, 10, 7), 'glass-blower': ('age2', 21, 10, 7), 'caravansery': ('age2', 9, 10, 7), 'library': ('age2', 19, 10, 7), 'school': ('age2', 18, 10, 7), 'drying room': ('age2', 5, 10, 7), 'brickyard': ('age2', 7, 10, 7), 'aqueduct': ('age2', 12, 10, 7), 'barracks': ('age2', 6, 10, 7), 'shelf quarry': ('age2', 4, 10, 7), 'brewery': ('age2', 8, 10, 7), 'temple': ('age2', 20, 10, 7), 'sawmill': ('age2', 15, 10, 7), 'archery range': ('age2', 14, 10, 7), 'walls': ('age2', 17, 10, 7), 'arsenal': ('age3', 6, 10, 7), 'town hall': ('age3', 3, 10, 7), 'palace': ('age3', 1, 10, 7), 'armory': ('age3', 7, 10, 7), 'siege workshop': ('age3', 18, 10, 7), 'gardens': ('age3', 13, 10, 7), 'courthouse': ('age3', 19, 10, 7), 'chamber of commerce': ('age3', 5, 10, 7), 'academy': ('age3', 17, 10, 7), 'study': ('age3', 15, 10, 7), 'circus': ('age3', 0, 10, 7), 'senate': ('age3', 11, 10, 7), 'university': ('age3', 2, 10, 7), 'lighthouse': ('age3', 8, 10, 7), 'arena': ('age3', 14, 10, 7), 'port': ('age3', 4, 10, 7), 'observatory': ('age3', 16, 10, 7), 'fortifications': ('age3', 9, 10, 7), 'obelisk': ('age3', 10, 10, 7), 'pantheon': ('age3', 12, 10, 7), 'tacticians guild': ('guilds', 0, 10, 7), 'merchants guild': ('guilds', 1, 10, 7), 'magistrates guild': ('guilds', 4, 10, 7), 'scientists guild': ('guilds', 5, 10, 7), 'builders guild': ('guilds', 3, 10, 7), 'shipowners guild': ('guilds', 6, 10, 7), 'moneylenders guild': ('guilds', 2, 10, 7), 'apothecary': ('age1', 10, 10, 7), 'quarry': ('age1', 2, 10, 7), 'clay reserve': ('age1', 14, 10, 7), 'scriptorium': ('age1', 8, 10, 7), 'tavern': ('age1', 9, 10, 7), 'clay pit': ('age1', 1, 10, 7), 'baths': ('age1', 21, 10, 7), 'glassworks': ('age1', 0, 10, 7), 'lumber yard': ('age1', 19, 10, 7), 'stone pit': ('age1', 20, 10, 7), 'altar': ('age1', 16, 10, 7), 'workshop': ('age1', 12, 10, 7), 'stable': ('age1', 4, 10, 7), 'stone reserve': ('age1', 17, 10, 7), 'theater': ('age1', 13, 10, 7), 'garrison': ('age1', 5, 10, 7), 'logging camp': ('age1', 3, 10, 7), 'palisade': ('age1', 6, 10, 7), 'clay pool': ('age1', 18, 10, 7), 'press': ('age1', 22, 10, 7), 'pharmacist': ('age1', 11, 10, 7), 'guard tower': ('age1', 7, 10, 7), 'wood reserve': ('age1', 15, 10, 7), 'phoenician grand temple': ('grand-temples', 4, 10, 7), 'greek grand temple': ('grand-temples', 0, 10, 7), 'egyptian grand temple': ('grand-temples', 1, 10, 7), 'mesopotamian grand temple': ('grand-temples', 2, 10, 7), 'roman grand temple': ('grand-temples', 3, 10, 7), 'isis': ('divinities-egyptian', 1, 10, 7), 'anubis': ('divinities-egyptian', 0, 10, 7), 'ra': ('divinities-egyptian', 2, 10, 7), 'astarte': ('divinities-phoenician', 0, 10, 7), 'baal': ('divinities-phoenician', 1, 10, 7), 'tanit': ('divinities-phoenician', 2, 10, 7), 'the gate': ('gate', 0, 1, 1), 'the sphinx': ('wonders', 11, 10, 7), 'the appian way': ('wonders', 7, 10, 7), 'statue of liberty': ('wonders-pantheon', 0, 10, 7), 'piraeus': ('wonders', 8, 10, 7), 'the great lighthouse': ('wonders', 4, 10, 7), 'the temple of artemis': ('wonders', 10, 10, 7), 'the statue of zeus': ('wonders', 5, 10, 7), 'the colossus': ('wonders', 0, 10, 7), 'the messe': ('wonders-pantheon', 1, 10, 7), 'the mausoleum': ('wonders', 6, 10, 7), 'circus maximus': ('wonders', 1, 10, 7), 'the great library': ('wonders', 9, 10, 7), 'the hanging gardens': ('wonders', 2, 10, 7), 'the pyramids': ('wonders', 3, 10, 7), 'hades': ('divinities-greek', 1, 10, 7), 'aphrodite': ('divinities-greek', 0, 10, 7), 'zeus': ('divinities-greek', 2, 10, 7), 'enki': ('divinities-mesopotamian', 2, 10, 7), 'nisaba': ('divinities-mesopotamian', 1, 10, 7), 'ishtar': ('divinities-mesopotamian', 0, 10, 7), 'minerva': ('divinities-roman', 1, 10, 7), 'neptune': ('divinities-roman', 2, 10, 7), 'mars': ('divinities-roman', 0, 10, 7), 'the sanctuary': ('wonders-pantheon', 3, 10, 7), 'the divine theater': ('wonders-pantheon', 2, 10, 7), 'coup': ('conspiracies', 14, 6, 3), 'coercion': ('conspiracies', 13, 6, 3), 'blackmail': ('conspiracies', 12, 6, 3), 'turn of events': ('conspiracies', 11, 6, 3), 'treason': ('conspiracies', 10, 6, 3), 'swindle': ('conspiracies', 9, 6, 3), 'sabotage': ('conspiracies', 8, 6, 3), 'property fraud': ('conspiracies', 7, 6, 3), 'political maneuver': ('conspiracies', 6, 6, 3), 'obscurantism': ('conspiracies', 5, 6, 3), 'insider influence': ('conspiracies', 4, 6, 3), 'foreclosure': ('conspiracies', 3, 6, 3), 'extortion': ('conspiracies', 2, 6, 3), 'expropriation': ('conspiracies', 1, 6, 3), 'espionage': ('conspiracies', 0, 6, 3), 'embezzlement': ('conspiracies', 15, 6, 3), 'curia julia': ('wonder-curia-julia', 0, 1, 1), 'cnossos': ('wonder-knossos', 0, 1, 1), '__conspirator__': ('senator-conspirator', 0, 1, 1), '__politician_left__': ('senator-politician-left', 0, 1, 1), '__politician_middle__': ('senator-politician-middle', 0, 1, 1), '__politician_right__': ('senator-politician-right', 0, 1, 1)}
BACKS = {'back_age1': 'age3', 'back_age2': 'age1', 'back_age3': 'age2', 'back_guild': 'guilds', 'back_temple': 'grand-temples', 'back_senator': 'senator-conspirator', 'back_conspiracy': 'conspiracies', 'back_divinity': 'divinities-greek', 'back_wonder': 'wonders'}
_cache = {}

def _sheet(stem, kind="face"):
    key = (stem, kind)
    if key not in _cache:
        _cache[key] = Image.open(os.path.join(
            HERE, "sheets", f"{stem}-{kind}.jpg")).convert("RGB")
    return _cache[key]

def named(name):
    stem, idx, w, h = NAMED[name.lower()]
    im = _sheet(stem)
    cw, ch = im.width // w, im.height // h
    x, y = (idx % w) * cw, (idx // w) * ch
    return im.crop((x, y, x + cw, y + ch))

def token(fn):
    return Image.open(os.path.join(HERE, "tokens", fn)).convert("RGB")

cards = {}
for cid, d in SW.CARDS.items():
    if d.get("senator") == "conspirator":
        cards[cid] = named("__conspirator__")
    elif d.get("senator") == "politician":
        cards[cid] = named(f"__politician_{d['section']}__")
    elif d.get("temple"):
        cards[cid] = named(f"{d['temple'].title()} Grand Temple")
    else:
        cards[cid] = named(d["name"])
# Engine conspiracy ids are effect-based; face names differ.
CONSP = {"espionage": "Espionage", "broken_blue": "Expropriation",
         "extortion": "Extortion",
         "steal_resource_card": "Foreclosure",
         "decree_move": "Insider Influence",
         "obscurantism": "Obscurantism",
         "senate_place": "Political Maneuver",
         "free_structure": "Property Fraud",
         "sabotage": "Sabotage", "broken_yellow": "Swindle",
         "treason": "Treason", "turn_of_events": "Turn Of Events",
         "half_coins": "Blackmail", "coercion": "Coercion",
         "senate_remove": "Coup", "senate_coins": "Embezzlement"}
for cid, name in CONSP.items():
    cards[cid] = named(name)
for bid in ("back_age1", "back_age2", "back_age3", "back_guild",
            "back_temple", "back_senator", "back_conspiracy"):
    cards[bid] = _sheet(BACKS[bid], "back")

divs = {d: named(d.title()) for d in SW.DIVINITIES}
divs["gate"] = named("The Gate")
divs["back_divinity"] = _sheet(BACKS["back_divinity"], "back")

wonders = {}
for wid, d in SW.WONDERS.items():
    wonders[wid] = named("Cnossos" if wid == "knossos" else d["name"])
wonders["back_wonder"] = _sheet(BACKS["back_wonder"], "back")

tokens = {}
for pid in SW.PROGRESS:
    # 3D-model diffuse texture: face is the top-left circle,
    # printed upside down.
    tokens[pid] = token(f"progress-{pid}.jpg").crop(
        (0, 0, 286, 286)).rotate(180)
for myth, i in {"phoenician": 0, "egyptian": 1, "roman": 2,
                "greek": 3, "mesopotamian": 5}.items():
    tokens["myth_" + myth] = token(f"mythology-{i}.jpg")
for value, i in [(3, 0), (4, 1), (2, 2)]:
    tokens[f"offering_{value}"] = token(f"offering-{i}.jpg")

# Decree token textures, identified by their printed icon.
DECREE_IDX = {"chain_steal": 0, "coin_wonder": 1,
              "conspirator_again": 2, "discard_plus2": 3,
              "ignore_red": 4, "coin_red": 5, "coin_yellow": 6,
              "coin_green": 7, "ignore_yellow": 8,
              "trade_discount_brown": 9, "trade_discount_grey": 10,
              "ignore_wonder": 11, "ignore_green": 12,
              "swords": 13, "coin_blue": 14, "blue_plus2": 15}
decrees = {did: token(f"decree-{DECREE_IDX[did]}.jpg").crop(
    (0, 0, 227, 308)) for did in SW.DECREES}


def make_sheet(items, cols, cw, ch, fn):
    rows = (len(items) + cols - 1) // cols
    out = Image.new("RGB", (cols * cw, rows * ch), "black")
    for i, k in enumerate(items):
        out.paste(ImageOps.fit(items[k], (cw, ch), Image.LANCZOS),
                  ((i % cols) * cw, (i // cols) * ch))
    out.save(fn, "WEBP", quality=82, method=6)
    print(fn, out.size, os.path.getsize(fn))
    return list(items), cols, rows


OUT = os.path.join(ROOT, "assets", "sevenwondersduel", "images")
spec = {
    "cards": make_sheet(cards, 10, 184, 286,
                        f"{OUT}/sevenwondersduel-cards.webp"),
    "div": make_sheet(divs, 9, 172, 318,
                      f"{OUT}/sevenwondersduel-divinities.webp"),
    "wonders": make_sheet(wonders, 5, 320, 208,
                          f"{OUT}/sevenwondersduel-wonders.webp"),
    "tokens": make_sheet(tokens, 6, 160, 160,
                         f"{OUT}/sevenwondersduel-tokens.webp"),
    "decrees": make_sheet(decrees, 8, 150, 202,
                          f"{OUT}/sevenwondersduel-decrees.webp"),
}
FILES = {"cards": "sevenwondersduel-cards.webp",
         "div": "sevenwondersduel-divinities.webp",
         "wonders": "sevenwondersduel-wonders.webp",
         "tokens": "sevenwondersduel-tokens.webp",
         "decrees": "sevenwondersduel-decrees.webp"}
print("const SW_SHEETS = {")
for k, (_o, cols, rows) in spec.items():
    print(f"  {k}: {{file: '{FILES[k]}', cols: {cols}, "
          f"rows: {rows}}},")
print("};\nconst SW_ART = {")
for k, (order, _c, _r) in spec.items():
    print(f"  {k}: {{" + ", ".join(
        f"{n}: {i}" for i, n in enumerate(order)) + "},")
print("};")

# Contact sheets (engine id under each face) for verification.
for k, (order, cols, _r) in spec.items():
    im = Image.open(f"{OUT}/{FILES[k]}").convert("RGB")
    cw = im.width // cols
    ch = im.height // ((len(order) + cols - 1) // cols)
    tw, th = 150, int(150 * ch / cw)
    rows = (len(order) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (th + 20)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, name in enumerate(order):
        cell = im.crop(((i % cols) * cw, (i // cols) * ch,
                        (i % cols + 1) * cw, (i // cols + 1) * ch))
        x, y = (i % cols) * tw, (i // cols) * (th + 20)
        sheet.paste(cell.resize((tw - 2, th - 2)), (x + 1, y + 1))
        draw.text((x + 2, y + th + 3), name[:26], fill="black")
    fn = f"/tmp/sevenwondersduel-contact-{k}.png"
    sheet.save(fn)
    print("contact", fn)
