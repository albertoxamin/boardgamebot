"""Res Arcana engine (FB-0314).

Pure, serialisable-dict engine for Res Arcana (Thomas Lehmann,
Sand Castle Games, 2019) with the Lux et Tenebrae and Perlae
Imperii expansions as lobby toggles, following the three rulebooks
Annalisa sent (assets/resarcana/rulebook.pdf, rulebook-lux.pdf,
rulebook-perlae.pdf) and the Board Game Arena implementation she
linked (table 966579704; release 241224-1000, art and sheet layout
in sources/resarcana/bga/).  Card names, costs, types, collect
abilities, VP and sheet positions were read off the BGA card faces;
counts cross-check against the rulebooks: base 40 artifacts /
10 mages / 10 monuments / 5 double-sided Places of Power /
8 magic items; each expansion +12 artifacts / +4 mages /
+4 monuments / +2 Places of Power, Lux +2 magic items +8 scrolls,
Perlae +1 magic item +pearls (victory target 13 instead of 10).
Either expansion supports 5 players (base 2-4).

Flow: lobby (expansion toggles) -> artifact draft (two packs of 4,
keep 1 pass the rest, first clockwise then counter-clockwise, as
the rulebook draft variant; sequentialised one picker at a time)
-> mage choice (1 of 2) -> magic-item choice (counter-clockwise
from the player right of the first player) -> rounds of
collect (auto) + one action per turn (play an artifact, claim a
monument/Place of Power, discard an artifact for 1 Gold or 2 other
essences, use a power, use a scroll, pass) until everyone passes
(first passer takes the first-player token, everyone swaps their
magic item and draws 1 on passing), then victory is checked
(10+ VP, 13+ with Perlae; ties by essences in pool, Gold counts
double, then shared).

Documented simplifications (playable loop + exact card data first):
- "Any essence" payments and life-loss substitutions are paid
  automatically (specific essences first, then most-abundant
  non-Gold/non-Pearl, Gold/Pearl last); choice collects likewise
  auto-pick the scarcest option.  A Pearl pays as any 1 essence
  (convert_pearl actions give the printed 1 Gold / 2 essences).
- React powers (ignore life loss / dragon / demon powers, Golden
  Statue/Dark Cathedral victory reacts, Vial of Light, Raven
  Familiar, Catherine Wheel, Phoenix, Great Wall, Shield scroll)
  auto-fire when they would help; Illusion/Illusionist type
  reactions are not modelled (the item/mage still works as a
  plain component).  Dragon/Demon life-loss "rivals may choose X
  to ignore" alternatives auto-pay when cheaper than the loss.
- "Draw 3, reorder, put back" powers are a no-op scry; Divination/
  Shadowy Figure draw-and-discard auto-discards the priciest cards.
- Essences stored on components are collected automatically at
  round start (the rules make it optional); Vault/Windup Man/
  Endless Knot collect bonuses apply then.
- Hidden Hall's place-a-monument react and Scrimshaw Awl's
  one-shot discount are approximated (Hidden Hall: +1 Gold on it
  when you claim a monument; Scrimshaw: place a typed artifact
  from hand at -6 via its power).
"""
import random

MIN_PLAYERS = 2
MAX_PLAYERS = 5  # 5 only with an expansion on (checked at start)
ESSENCES = ("elan", "life", "calm", "death", "gold", "pearl")
BASE_ESSENCES = ESSENCES[:5]
ESS_EMOJI = {"elan": "🔥", "life": "🌿", "calm": "💧",
             "death": "💀", "gold": "🟡", "pearl": "⚪", "any": "⬟"}
_CODE = {"E": "elan", "L": "life", "C": "calm", "D": "death",
         "G": "gold", "P": "pearl", "A": "any", "N": "nogold"}


def _parse(text):
    """'E2 L1 A' -> {'elan': 2, 'life': 1, 'any': 1}."""
    out = {}
    for tok in (text or "").split():
        if tok.endswith("nogold"):
            tok = "N" + tok[1:-len("nogold")]
        code, num = tok[0], tok[1:]
        out[_CODE[code]] = out.get(_CODE[code], 0) + (int(num) if num else 1)
    return out


def _fmt(cost):
    return " ".join(f"{ESS_EMOJI[k]}{v if v > 1 else ''}"
                    for k, v in cost.items()) or "free"


def P(cost="", gain="", **kw):
    """One printed power: pay cost (turning unless t=0), get gain."""
    power = {"cost": _parse(cost), "gain": _parse(gain),
             "turn": kw.pop("t", 1)}
    power.update(kw)
    return power


# Card tuple: (name, expansion, types, cost, vp, collect, powers,
#              extra) - sheet cell is the index within its expansion
# list (row-major on the BGA sheet).  collect may be "C/L" (choice).
def _cards(rows, kind):
    out = {}
    counters = {}
    for row in rows:
        name, exp, types, cost, vp, collect, powers = row[:7]
        extra = row[7] if len(row) > 7 else {}
        cell = counters.get(exp, 0)
        counters[exp] = cell + 1
        cid = f"{kind}:{exp}:{cell}"
        card = {"id": cid, "kind": kind, "name": name, "exp": exp,
                "types": list(types), "cost": _parse(cost), "vp": vp,
                "collect": collect, "powers": powers, "cell": cell}
        card.update(extra)
        out[cid] = card
    return out


_ARTIFACT_ROWS = [
    # ---- base (40), sheet artifacts.jpg 10x4, cell 350x489
    ("Athanor", "base", (), "G E", 0, "", [P("E", "", on="E2"),
     P("", "", cost_on=("elan", 6), gain_any=1)]),
    ("Bone Dragon", "base", ("dragon",), "D4 L", 1, "",
     [P("", "", life_loss=2, ignore_pay="D")]),
    ("Celestial Horse", "base", ("creature",), "C2 E", 0, "A2nogold", []),
    ("Chalice of Fire", "base", (), "G E", 0, "E2", [P("E", "", straighten="any")]),
    ("Chalice of Life", "base", (), "G L C", 0, "C L",
     [P("C2", "", on="C2 L", t=0), P("", "", react="life_loss")]),
    ("Corrupt Altar", "base", (), "A3 D2", 0, "L D",
     [P("L2", "", on="E3", t=0),
      P("", "", destroy_other=2)]),
    ("Crypt", "base", (), "A3 D2", 0, "",
     [P("", "D2"), P("D", "", place_from="discard", discount=2)]),
    ("Cursed Skull", "base", (), "D2", 0, "",
     [P("L", "", on_any=3)]),
    ("Dancing Sword", "base", (), "G E", 0, "D E",
     [P("E", "", react="life_loss", on="D")]),
    ("Dragon Bridle", "base", (), "E L C D", 1, "",
     [P("", "", react="dragon")], {"discount": ("dragon", 3)}),
    ("Dragon Egg", "base", (), "G", 1, "",
     [P("", "", destroy_self_place=("hand", "dragon", 4), t=0)]),
    ("Dragon Teeth", "base", (), "E D", 0, "",
     [P("E2", "", on="E3", t=0),
      P("E3", "", place_from="hand", place_type="dragon", discount=99)]),
    ("Dwarven Pickaxe", "base", (), "E", 0, "", [P("E", "G")]),
    ("Earth Dragon", "base", ("dragon",), "E4 L3", 1, "",
     [P("", "", life_loss=2, ignore_pay="G")]),
    ("Elemental Spring", "base", (), "E2 L C", 0, "C L E",
     [P("C", "", react="life_loss")]),
    ("Elvish Bow", "base", (), "E2 L", 0, "",
     [P("", "", life_loss=1), P("", "", draw=1)]),
    ("Fiery Whip", "base", (), "E2 D2", 0, "",
     [P("", "E3", rivals_gain="E"), P("", "", destroy_other=2)]),
    ("Fire Dragon", "base", ("dragon",), "E6", 1, "",
     [P("", "", life_loss=2, ignore_pay="C")]),
    ("Flaming Pit", "base", (), "E2", 0, "E", [P("L", "E D")]),
    ("Fountain of Youth", "base", (), "C D", 0, "L",
     [P("D2", "", on="C2 L", t=0)]),
    ("Guard Dog", "base", ("creature",), "E", 0, "",
     [P("E", "", straighten="self", t=0), P("", "", react="life_loss")]),
    ("Hand of Glory", "base", (), "L D", 0, "",
     [P("", "D2", rivals_gain="D")]),
    ("Hawk", "base", ("creature",), "L C", 0, "C",
     [P("", "", scry=1), P("C2", "", draw=1)]),
    ("Horn of Plenty", "base", (), "G2", 0, "",
     [P("", "", gain_any_nogold=3), P("", "G")]),
    ("Hypnotic Basin", "base", (), "C2 E D", 0, "C2",
     [P("", "", equal_rival=("calm", "elan"))]),
    ("Jeweled Statuette", "base", (), "D2 G", 1, "",
     [P("", "D3", rivals_gain="D"),
      P("", "G2 E", destroy_self=1, t=0)]),
    ("Magical Shard", "base", (), "", 0, "", [P("", "", gain_any_nogold=1)]),
    ("Mermaid", "base", ("creature",), "L2 C2", 0, "C",
     [P("C", "", on="C", alt_costs=("L", "G"))]),
    ("Nightingale", "base", ("creature",), "L C", 1, "", []),
    ("Philosopher's Stone", "base", (), "E2 L2 C2 D2", 1, "",
     [P("A2", "G")]),
    ("Prism", "base", (), "", 0, "",
     [P("A", "", gain_any_nogold=2), P("", "", prism_eq=1)]),
    ("Ring of Midas", "base", (), "L G", 1, "",
     [P("L2", "", on="G", t=0), P("", "", on="G")]),
    ("Sacrificial Dagger", "base", (), "D G", 0, "",
     [P("L", "", on="D3"),
      P("", "", destroy_self_discard_gain=1, t=0)]),
    ("Sea Serpent", "base", ("dragon", "creature"), "C6 L3", 1, "",
     [P("", "", life_loss=2, ignore_destroy=1)]),
    ("Treant", "base", ("creature",), "L3 E2", 0, "L2",
     [P("", "", equal_rival=("elan", "death"))]),
    ("Tree of Life", "base", (), "A2 L", 0, "",
     [P("", "L3", rivals_gain="L"), P("L", "", react="life_loss")]),
    ("Vault", "base", (), "G A", 0, "vault", [P("", "", on="G")]),
    ("Water Dragon", "base", ("dragon",), "C6", 1, "",
     [P("", "", life_loss=2, ignore_pay="E")]),
    ("Wind Dragon", "base", ("dragon",), "C4 A4", 1, "",
     [P("", "", life_loss=2, ignore_discard=1)]),
    ("Windup Man", "base", (), "E L C G", 0, "windup",
     [P("A", "", on_paid=1)]),
    # ---- Lux et Tenebrae (12), artifacts_lux.jpg 10x2
    ("Chaos Imp", "lux", ("demon",), "E D", 0, "",
     [P("L", "", straighten="demon"), P("D E", "", on="D3", t=0)]),
    ("Cursed Dwarven King", "lux", ("demon",), "L D", 0, "",
     [P("D E L", "", on="G2", t=0), P("", "G", straighten_cost="dragon")]),
    ("Fire Demon", "lux", ("demon",), "E2 D2", 0, "E",
     [P("E", "", life_loss=2), P("L", "E3")]),
    ("Golden Lion", "lux", ("creature",), "E2 L C G", 1, "C L E",
     [P("", "", react="life_loss")]),
    ("Homunculus", "lux", ("demon",), "L", 0, "",
     [P("", "", on_any_nogold=2)], {"discount": ("demon", 2)}),
    ("Hound of Death", "lux", ("demon", "creature"), "L3 D2", 0, "D2",
     [P("L", "", life_loss=2), P("", "", equal_rival=("death", "gold"))]),
    ("Infernal Engine", "lux", (), "D", 0, "E",
     [P("", "", on_paid_var=1), P("", "", take_on=1)]),
    ("Possessed Demon Slayer", "lux", ("demon",), "G E D", 1, "",
     [P("", "", equal_type=("elan", "demon")), P("", "", react="demon")]),
    ("Prismatic Dragon", "lux", ("dragon",), "E2 L2 C2", 1, "A",
     [P("G", "", on_any_nogold=4)]),
    ("Shadowy Figure", "lux", ("demon",), "C2 D2", 0, "C",
     [P("C", "", draw_discard=(2, 1)), P("L", "C3")]),
    ("Vial of Light", "lux", (), "", 0, "",
     [P("D", "L E"), P("", "", react="destroyed", gain_any_nogold=1)]),
    ("Vortex of Destruction", "lux", ("demon",), "E2 L2 D", 0, "D E",
     [P("", "", destroy_other=2), P("L", "D3")]),
    # ---- Perlae Imperii (12), artifacts_pea.jpg 10x2
    ("Endless Knot", "pea", (), "", 0, "knot",
     [P("P", "", on="P")]),
    ("Conch Battle Horn", "pea", (), "P E", 0, "D E",
     [P("C L E", "", on="D5", t=0), P("", "", destroy_other=2)]),
    ("Lodestone", "pea", (), "G C", 0, "C",
     [P("C4", "P", draw=1), P("", "", scry=1)]),
    ("Trident", "pea", (), "C E D", 0, "L/C",
     [P("L3", "P"), P("P", "", on_any_nogold=6, t=0)]),
    ("Scrimshaw Awl", "pea", (), "G2 E", 0, "",
     [P("P", "", place_from="hand", place_types=("demon", "dragon", "creature"), discount=6),
      P("C2 E2", "P", t=0)]),
    ("Diving Cord", "pea", (), "L2 C2", 0, "L",
     [P("P", "G3"), P("L C", "", on="P")]),
    ("Catherine Wheel", "pea", ("demon",), "D2 E", 0, "",
     [P("", "", all_gain="L"), P("", "", react="life_loss", gain_any_nogold=3)]),
    ("Ghost Ship", "pea", ("demon",), "C3 D3", 0, "C",
     [P("L", "", place_from="discard", discount=2), P("D", "G")]),
    ("Raven Familiar", "pea", ("creature",), "", 0, "D",
     [P("", "", react="gain_gold", gain_any_nogold=1)]),
    ("Phoenix", "pea", ("creature",), "E3 L", 0, "",
     [P("", "G"), P("", "", react="life_loss", phoenix=1)]),
    ("Dolphin", "pea", ("creature",), "G2 L2 C2", 0, "P",
     [P("", "C3", rivals_gain="C"), P("C", "", react="life_loss")]),
    ("Ancient Dragon", "pea", ("dragon",), "D6 L6", 2, "",
     [P("", "", life_loss=3, ignore_pay="P2")]),
]
ARTIFACTS = _cards(_ARTIFACT_ROWS, "artifact")

_MAGE_ROWS = [
    ("Alchemist", "base", ("mage",), "", 0, "",
     [P("A4", "G2"), P("", "", gain_any_nogold=1)]),
    ("Artificer", "base", ("mage",), "", 0, "", [],
     {"discount": ("artifact", 1)}),
    ("Druid", "base", ("mage",), "", 0, "L",
     [P("", "", straighten="creature")]),
    ("Duelist", "base", ("mage",), "", 0, "E", [P("D", "", on="G")]),
    ("Healer", "base", ("mage",), "", 0, "C/L",
     [P("", "", react="life_loss")]),
    ("Necromancer", "base", ("mage",), "", 0, "D",
     [P("L2", "", on="D3")]),
    ("Scholar", "base", ("mage",), "", 0, "", [P("A", "", draw=1)]),
    ("Seer", "base", ("mage",), "", 0, "C", [P("", "", scry=1)]),
    ("Transmuter", "base", ("mage",), "", 0, "",
     [P("A2", "", gain_any_nogold=3)]),
    ("Witch", "base", ("mage",), "", 0, "L/D",
     [P("A2", "", straighten="any")]),
    ("Bard", "lux", ("mage",), "", 0, "",
     [P("", "G2", discard_type=1), P("", "", gain_any_nogold=1)]),
    ("Beastmaster", "lux", ("mage",), "", 0, "",
     [P("L", "", on="L3"), P("", "", gain_any_nogold=2, straighten_cost="creature")]),
    ("Demonologist", "lux", ("mage",), "", 0, "",
     [P("L", "", retrieve=1), P("", "", straighten="demon")]),
    ("Diviner", "lux", ("mage",), "", 0, "E",
     [P("", "", draw_discard=(3, 3))]),
    ("Infuser", "pea", ("mage",), "", 0, "C",
     [P("A", "", on_paid=1), P("G P", "", on="P")]),
    ("Seafarer", "pea", ("mage",), "", 0, "",
     [P("C2", "", on="P"), P("C", "G")]),
    ("Illusionist", "pea", ("mage",), "", 0, "A",
     [P("", "", react="type"), P("A2", "", react="type")]),
    ("Dragon Tamer", "pea", ("mage",), "", 0, "E",
     [P("", "", place_from="hand", place_type="dragon", discount=2),
      P("", "", straighten="dragon")]),
]
MAGES = _cards(_MAGE_ROWS, "mage")

_MONUMENT_ROWS = [  # all cost 4 Gold
    ("Colossus", "base", ("monument",), "G4", 2, "", [P("A", "", on="G")]),
    ("Golden Statue", "base", ("monument",), "G4", 1, "",
     [P("G3", "", react="victory", vp_bonus=3)]),
    ("Great Pyramid", "base", ("monument",), "G4", 3, "", []),
    ("Hanging Gardens", "base", ("monument",), "G4", 1, "A3nogold", []),
    ("Library", "base", ("monument",), "G4", 1, "", [P("", "", draw=1)]),
    ("Mausoleum", "base", ("monument",), "G4", 2, "",
     [P("A", "", on="D", t=0)]),
    ("Obelisk", "base", ("monument",), "G4", 1, "", [],
     {"on_claim_any_nogold": 6}),
    ("Oracle", "base", ("monument",), "G4", 2, "", [P("", "", scry=1)]),
    ("Solomon's Mine", "base", ("monument",), "G4", 1, "", [P("", "G")]),
    ("Temple", "base", ("monument",), "G4", 2, "L",
     [P("", "", react="life_loss")]),
    ("Alchemical Lab", "lux", ("monument",), "G4", 1, "",
     [P("A", "", on_paid=1)]),
    ("Dark Cathedral", "lux", ("monument",), "G4", 2, "D",
     [P("", "", react="victory", vp_bonus=1, straighten_cost="demon")]),
    ("Demon Workshop", "lux", ("monument",), "G4", 1, "E/D",
     [P("G", "", retrieve=1)]),
    ("Warrior's Hall", "lux", ("monument",), "G4", 2, "E",
     [P("", "E", rivals_gain="E")]),
    ("Underwater Altar", "pea", ("monument",), "G4", 1, "",
     [P("A2", "P")]),
    ("Hidden Hall", "pea", ("monument",), "G4", 1, "",
     [], {"vp_on": "gold", "hidden_hall": 1}),
    ("Solomon's Temple", "pea", ("monument",), "G4", 2, "",
     [P("D E L C", "", on="P", t=0)]),
    ("Great Wall", "pea", ("monument",), "G4", 2, "E",
     [P("E", "", react="life_loss")]),
]
MONUMENTS = _cards(_MONUMENT_ROWS, "monument")

# Places of Power are double-sided tiles: pairs share a tile.
_PLACE_ROWS = [
    ("Dragon's Lair", "base", ("place",), "E3 L3 C3 D3", 0, "",
     [P("", "G2"), P("", "", on="G2", straighten_cost="dragon")],
     {"tile": 0, "vp_on": "gold", "discount": ("dragon", 3)}),
    ("Sorcerer's Bestiary", "base", ("place",), "L4 E2 C2 D2", 0, "",
     [P("", "", check_victory=1),
      P("A4", "", place_from="any_discard", place_type="dragon", discount=99)],
     {"tile": 0, "vp_types": {"creature": 1, "dragon": 2}}),
    ("Coral Castle", "base", ("place",), "E5 L5 C5", 3, "",
     [P("", "", check_victory=1), P("", "", react="life_loss")],
     {"tile": 1}),
    ("Sunken Reef", "base", ("place",), "C5 E2 L2", 0, "G",
     [P("C2 L", "", on="C", t=0)], {"tile": 1, "vp_on": "calm"}),
    ("Sacred Grove", "base", ("place",), "L8 C4", 2, "",
     [P("C", "L5"), P("", "", on="L", straighten_cost="creature")],
     {"tile": 2, "vp_on": "life"}),
    ("Alchemist's Tower", "base", ("place",), "G3", 0, "A3nogold",
     [P("D E C L", "", on="G", t=0), P("", "", react="life_loss")],
     {"tile": 2, "vp_on": "gold"}),
    ("Catacombs of the Dead", "base", ("place",), "D9", 0, "D",
     [P("D5", "", on="D", t=0), P("", "", on="D")],
     {"tile": 3, "vp_on": "death"}),
    ("Sacrificial Pit", "base", ("place",), "E8 D4", 2, "",
     [P("L3", "", on="D"), P("D", "", destroy_typed_gain="gold")],
     {"tile": 3, "vp_on": "death"}),
    ("Cursed Forge", "base", ("place",), "E6 D3", 1, "forge",
     [P("E2 G", "", on="G", t=0)], {"tile": 4, "vp_on": "gold"}),
    ("Dwarven Mines", "base", ("place",), "E4 L2 G", 0, "G",
     [P("E3", "G3"), P("D3 E3", "", on="G2")],
     {"tile": 4, "vp_on": "gold"}),
    ("Crystal Keep", "lux", ("place",), "E4 L4 C4 D4 G4", 5, "",
     [P("", "", check_victory=1)], {"tile": 5, "vp_artifacts_half": 1}),
    ("Dragon Aerie", "lux", ("place",), "E8 L4", 0, "G",
     [P("L4", "", on="L", t=0),
      P("", "", on="L", straighten_cost="dragon", t=0)],
     {"tile": 5, "vp_on": "life"}),
    ("Gate of Hell", "lux", ("place",), "E6 D3", 0, "",
     [P("", "", on="D", straighten_cost="demon"),
      P("", "", destroy_typed_on=("creature", "death")),
      P("E4", "", on="D", t=0)],
     {"tile": 6, "vp_types": {"demon": 1}, "vp_on": "death"}),
    ("Temple of the Abyss", "lux", ("place",), "C6 D3", 0, "",
     [P("C2", "", straighten_all_demons=1),
      P("C2 D2", "", on="C", t=0),
      P("", "", on="C", straighten_cost="demon", t=0)],
     {"tile": 6, "vp_on": "calm"}),
    ("Blood Isle", "pea", ("place",), "P E4 D4", 0, "",
     [P("E7", "", on="E3"), P("C D2", "", on="E", t=0)],
     {"tile": 7, "vp_on": "elan"}),
    ("Pearl Bed", "pea", ("place",), "C6 L3", 0, "P",
     [P("C2 P", "", on="P"), P("C4", "", on="P")],
     {"tile": 7, "vp_on": "pearl", "vp_on_mult": 2}),
    ("Mystical Menagerie", "pea", ("place",), "C4 L4", 0, "",
     [P("", "", draw=1, straighten_cost="creature", extra_cost="C"),
      P("A7", "", on="C2", t=0)],
     {"tile": 8, "vp_types": {"creature": 1}, "vp_on": "calm",
      "discount": ("creature", 1)}),
    ("Alchemical Workshop", "pea", ("place",), "E3 C3 G2", 2, "",
     [P("C E P", "", on_any=2, all_on=1, t=0),
      P("E A", "", on="P")], {"tile": 8}),
]
PLACES = _cards(_PLACE_ROWS, "place")

_ITEM_ROWS = [
    ("Alchemy", "base", ("item",), "", 0, "", [P("A4", "G2")]),
    ("Calm / Elan", "base", ("item",), "", 0, "C/E", []),
    ("Death / Life", "base", ("item",), "", 0, "D/L", []),
    ("Divination", "base", ("item",), "", 0, "",
     [P("", "", draw_discard=(3, 3))]),
    ("Protection", "base", ("item",), "", 0, "",
     [P("", "", react="life_loss")]),
    ("Reanimate", "base", ("item",), "", 0, "",
     [P("A", "", straighten="any")]),
    ("Research", "base", ("item",), "", 0, "", [P("A", "", draw=1)]),
    ("Transmutation", "base", ("item",), "", 0, "",
     [P("A3", "", gain_any_nogold=3)]),
    ("Illusion", "lux", ("item",), "", 0, "",
     [P("", "", react="type"), P("A2", "", react="type")]),
    ("Inscription", "lux", ("item",), "", 0, "",
     [P("A", "", claim_scroll=1)]),
    ("Calcination", "pea", ("item",), "", 0, "", [P("A3", "P")]),
]
ITEMS = _cards(_ITEM_ROWS, "item")

_SCROLL_ROWS = [  # Lux only; one use, then back to the centre
    ("Augury", "lux", ("scroll",), "", 0, "", [P("C", "", draw=1, t=0)]),
    ("Destruction", "lux", ("scroll",), "", 0, "",
     [P("", "", destroy_other=0, t=0)]),
    ("Disjunction", "lux", ("scroll",), "", 0, "",
     [P("G", "D C L E", t=0)]),
    ("Projection", "lux", ("scroll",), "", 0, "",
     [P("", "", projection=1, t=0)]),
    ("Revivify", "lux", ("scroll",), "", 0, "",
     [P("D", "", retrieve=1, t=0)]),
    ("Shield", "lux", ("scroll",), "", 0, "",
     [P("", "", react="life_loss")]),
    ("Transform", "lux", ("scroll",), "", 0, "",
     [P("A2", "", gain_any_nogold=2, t=0)]),
    ("Vitality", "lux", ("scroll",), "", 0, "",
     [P("E2", "", straighten="any", t=0)]),
]
SCROLLS = _cards(_SCROLL_ROWS, "scroll")

ALL_CARDS = {}
for _pool in (ARTIFACTS, MAGES, MONUMENTS, PLACES, ITEMS, SCROLLS):
    ALL_CARDS.update(_pool)


def card(cid):
    return ALL_CARDS[cid]


def _enabled(g, exp):
    return exp == "base" or bool(g.get("expansions", {}).get(exp))


def pool_ids(g, pool):
    return [cid for cid, c in pool.items() if _enabled(g, c["exp"])]


def victory_target(g):
    return 13 if g.get("expansions", {}).get("pea") else 10


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "hand": [], "deck": [],
            "discard": [], "pack": [], "drafted": [],
            "mage_choices": [], "mage": None, "item": None,
            "components": [], "scrolls": [],
            "pool": {e: 0 for e in ESSENCES},
            "passed": False, "turned": {}, "on": {}}


def new_game(chat_id, creator_id, creator_name, rng=None):
    return {"chat_id": chat_id, "created_by": creator_id,
            "phase": "lobby", "step": "lobby",
            "players": [new_player(creator_id, creator_name)],
            "expansions": {"lux": False, "pea": False},
            "round": 0, "first": 0, "current": 0, "actor": None,
            "draft_pass": 0, "draft_picked": [],
            "monuments_up": [], "monument_deck": [], "places_up": [],
            "items_supply": [], "scrolls_supply": [],
            "winners": [], "winner": None, "events": []}


def _event(g, text):
    g["events"].append(text)
    g["events"] = g["events"][-40:]


def set_option(g, name, enabled):
    """Lobby expansion toggles (FB-0314, Annalisa's request)."""
    if name not in ("lux", "pea"):
        return "unknown expansion"
    if g["phase"] != "lobby":
        return "expansions can only change in the lobby"
    g["expansions"][name] = bool(enabled)
    return None


# ------------------------------------------------------------ essences
def _pool_total(p):
    return sum(p["pool"].values())


def _can_pay(p, cost):
    """cost may include any/nogold/any_eq/on:<essence> pseudo-keys."""
    pool = dict(p["pool"])
    for ess, n in cost.items():
        if ess in ESSENCES:
            if pool.get(ess, 0) < n:
                return False
            pool[ess] -= n
    for ess, n in cost.items():
        if ess == "nogold":
            avail = sum(pool[e] for e in ("elan", "life", "calm", "death"))
            if avail < n:
                return False
            left = n
            for e in sorted(("elan", "life", "calm", "death"),
                            key=lambda e: -pool[e]):
                take = min(pool[e], left)
                pool[e] -= take
                left -= take
        elif ess == "any":
            if sum(pool.values()) < n:
                return False
            left = n
            for e in _pay_order(pool):
                take = min(pool[e], left)
                pool[e] -= take
                left -= take
        elif ess == "any_eq":
            if not any(pool[e] >= n for e in ESSENCES):
                return False
    return True


def _pay_order(pool):
    """Most-abundant first, Gold/Pearl last (auto-payment)."""
    return sorted(ESSENCES,
                  key=lambda e: (e in ("gold", "pearl"), -pool.get(e, 0)))


def _pay(p, cost):
    """Pay cost from pool; returns {essence: n} actually paid."""
    paid = {}
    for ess, n in cost.items():
        if ess in ESSENCES:
            p["pool"][ess] -= n
            paid[ess] = paid.get(ess, 0) + n
    for ess, n in cost.items():
        if ess == "nogold":
            left = n
            for e in sorted(("elan", "life", "calm", "death"),
                            key=lambda e: -p["pool"][e]):
                take = min(p["pool"][e], left)
                p["pool"][e] -= take
                paid[e] = paid.get(e, 0) + take
                left -= take
        elif ess == "any":
            left = n
            for e in _pay_order(p["pool"]):
                take = min(p["pool"][e], left)
                p["pool"][e] -= take
                paid[e] = paid.get(e, 0) + take
                left -= take
        elif ess == "any_eq":
            e = max(ESSENCES, key=lambda e: p["pool"][e])
            p["pool"][e] -= n
            paid[e] = paid.get(e, 0) + n
    return paid


def _gain(p, gain):
    for ess, n in gain.items():
        if ess in ESSENCES:
            p["pool"][ess] += n
        elif ess == "nogold":
            _gain_any(p, n, nogold=True)
        elif ess == "any":
            _gain_any(p, n)


def _gain_any(p, n, nogold=False, choice=None):
    """Gain n essences; choice pins the type, else scarcest first."""
    opts = [e for e in BASE_ESSENCES if not (nogold and e == "gold")]
    for _ in range(n):
        e = choice if choice in opts else min(opts, key=lambda e: p["pool"][e])
        p["pool"][e] += 1


def _discount(g, idx, target):
    """Passive placement discounts (Artificer, Dragon Bridle, ...)."""
    p = g["players"][idx]
    total = 0
    for cid in _component_ids(p):
        disc = card(cid).get("discount")
        if not disc:
            continue
        kind, amount = disc
        if kind == "artifact" and target["kind"] == "artifact":
            total += amount
        elif kind in target["types"]:
            total += amount
    return total


def _effective_cost(g, idx, target, extra_discount=0):
    cost = dict(target["cost"])
    disc = _discount(g, idx, target) + extra_discount
    # Discount reduces any essences except Gold/Pearl (Artificer
    # icon), largest specific cost first.
    while disc > 0:
        cands = [e for e in cost if e not in ("gold", "pearl")
                 and cost[e] > 0]
        if not cands:
            break
        e = max(cands, key=lambda e: cost[e])
        cost[e] -= 1
        if cost[e] == 0:
            del cost[e]
        disc -= 1
    return cost


def _component_ids(p):
    ids = list(p["components"])
    if p.get("mage"):
        ids.append(p["mage"])
    if p.get("item"):
        ids.append(p["item"])
    return ids


def _is_turned(p, cid):
    return bool(p["turned"].get(cid))


def _on(p, cid):
    return p["on"].setdefault(cid, {e: 0 for e in ESSENCES})


def _type_count(p, type_):
    return sum(1 for cid in p["components"]
               if type_ in card(cid)["types"])


def score(g, idx):
    p = g["players"][idx]
    total = 0
    for cid in p["components"]:
        c = card(cid)
        total += c["vp"]
        if c.get("vp_on"):
            total += _on(p, cid).get(c["vp_on"], 0) * c.get("vp_on_mult", 1)
        for type_, per in c.get("vp_types", {}).items():
            total += per * _type_count(p, type_)
        if c.get("vp_artifacts_half"):
            total += sum(1 for x in p["components"]
                         if card(x)["kind"] == "artifact") // 2
    if g.get("expansions", {}).get("pea"):
        total += p["pool"].get("pearl", 0)
        total += sum(on.get("pearl", 0) for on in p["on"].values())
    return total


def scores(g):
    return [score(g, i) for i in range(len(g["players"]))]


# ------------------------------------------------------------ setup
def start_game(g, rng=None):
    n = len(g["players"])
    exp = g.get("expansions", {})
    if n < MIN_PLAYERS or n > MAX_PLAYERS:
        return "Res Arcana needs 2-5 players."
    if n == 5 and not (exp.get("lux") or exp.get("pea")):
        return "5 players needs an expansion (toggle one on)."
    rng = rng or random
    # Monuments / Places of Power counts.
    if exp.get("lux") or exp.get("pea"):
        mon_count, place_count = {2: (7, 4), 3: (10, 5),
                                  4: (12, 6), 5: (14, 7)}[n]
    else:
        mon_count, place_count = 10, 5
    monuments = pool_ids(g, MONUMENTS)
    rng.shuffle(monuments)
    monuments = monuments[:mon_count]
    g["monuments_up"] = monuments[:2]
    g["monument_deck"] = monuments[2:]
    tiles = {}
    for cid in pool_ids(g, PLACES):
        tiles.setdefault(card(cid)["tile"], []).append(cid)
    tile_list = list(tiles.values())
    rng.shuffle(tile_list)
    g["places_up"] = [rng.choice(sides)
                      for sides in tile_list[:place_count]]
    g["items_supply"] = pool_ids(g, ITEMS)
    g["scrolls_supply"] = pool_ids(g, SCROLLS) if exp.get("lux") else []
    artifacts = pool_ids(g, ARTIFACTS)
    rng.shuffle(artifacts)
    mages = pool_ids(g, MAGES)
    rng.shuffle(mages)
    g["first"] = rng.randrange(n)
    for i, p in enumerate(g["players"]):
        p.update({"hand": [], "deck": [], "discard": [],
                  "drafted": [], "components": [], "scrolls": [],
                  "mage": None, "item": None, "passed": False,
                  "turned": {}, "on": {},
                  "pool": {e: (1 if e in BASE_ESSENCES or
                               (e == "pearl" and exp.get("pea")) else 0)
                           for e in ESSENCES},
                  "mage_choices": mages[i * 2:(i + 1) * 2],
                  "pack": artifacts[i * 4:(i + 1) * 4]})
    g["_draft_deck"] = artifacts[n * 4:]
    g["draft_pass"] = 0
    g["draft_picked"] = []
    g["round"] = 1
    g["phase"] = "play"
    g["step"] = "draft"
    g["actor"] = g["first"]
    g["current"] = g["first"]
    g["winners"] = []
    g["winner"] = None
    names = [k for k in ("lux", "pea") if exp.get(k)]
    g["events"] = ["🔮 Res Arcana started"
                   + (f" with {' + '.join(names)}" if names else "")
                   + f" — draft your 8 artifacts! "
                   f"{g['players'][g['first']]['name']} is first player."]
    return None


def actor_index(g):
    if g["phase"] != "play":
        return None
    return g.get("actor")


def current_player(g):
    idx = actor_index(g)
    return g["players"][idx] if idx is not None else None


def _draw(g, idx, count, rng):
    p = g["players"][idx]
    drawn = []
    for _ in range(count):
        if not p["deck"]:
            if not p["discard"]:
                break
            p["deck"] = p["discard"]
            p["discard"] = []
            rng.shuffle(p["deck"])
        cid = p["deck"].pop()
        p["hand"].append(cid)
        drawn.append(cid)
    return drawn


def _collect(g):
    """Round-start collect: mage/item/components, stored essences."""
    for p in g["players"]:
        for cid in _component_ids(p):
            c = card(cid)
            collect = c.get("collect") or ""
            if collect == "vault":
                on = _on(p, cid)
                if sum(on.values()):
                    _gain_any(p, 2, nogold=True)
            elif collect == "windup":
                on = _on(p, cid)
                if sum(on.values()):
                    for e in ("elan", "life", "calm", "death"):
                        on[e] += 2
                    continue
            elif collect == "knot":
                on = _on(p, cid)
                if on.get("pearl"):
                    if p["pool"]["gold"] <= min(
                            p["pool"][e] for e in
                            ("elan", "life", "calm", "death")):
                        p["pool"]["gold"] += 1
                    else:
                        _gain_any(p, 2, nogold=True)
            elif collect == "forge":
                # Either lose 1 Death or turn it (auto: turn if
                # it holds Gold for VP, else pay Death if able).
                if _on(p, cid).get("gold") and p["pool"]["death"]:
                    p["pool"]["death"] -= 1
                else:
                    p["turned"][cid] = True
            elif "/" in collect:
                opts = [_CODE[ch] for ch in collect.split("/")]
                e = min(opts, key=lambda e: p["pool"][e])
                p["pool"][e] += 1
            elif collect:
                _gain(p, _parse(collect))
            # Stored essences are collected (auto).
            on = _on(p, cid)
            for e in ESSENCES:
                if on.get(e):
                    p["pool"][e] += on[e]
                    on[e] = 0
        p["passed"] = False
    _event(g, f"🌅 Round {g['round']} — collect essences.")


def _begin_actions(g):
    g["step"] = "actions"
    g["current"] = g["first"]
    g["actor"] = g["first"]


# ------------------------------------------------------------ powers
def _react_ignore(g, idx, kind):
    """Auto-fire a React ignore component if the player has one."""
    p = g["players"][idx]
    for cid in _component_ids(p) + list(p["scrolls"]):
        for power in card(cid)["powers"]:
            if power.get("react") != kind:
                continue
            if kind == "life_loss" and power.get("phoenix"):
                continue  # handled below, costs the Phoenix
            cost = power["cost"]
            if cost and not _can_pay(p, cost):
                continue
            if power.get("turn") and _is_turned(p, cid):
                continue
            if cost:
                _pay(p, cost)
            if power.get("turn"):
                p["turned"][cid] = True
            if cid in p["scrolls"]:
                p["scrolls"].remove(cid)
                g["scrolls_supply"].append(cid)
            if power.get("gain_any_nogold"):
                _gain_any(p, power["gain_any_nogold"], nogold=True)
            if power.get("on"):
                _gain_on(p, cid, _parse(power["on"]))
            _event(g, f"🛡️ {p['name']} reacts with {card(cid)['name']} "
                      f"and ignores it.")
            return True
    # Phoenix: destroy it, ignore, gain 4 Elan on your deck (pool).
    for cid in list(p["components"]):
        if card(cid)["name"] == "Phoenix" and kind == "life_loss":
            p["components"].remove(cid)
            p["discard"].append(cid)
            p["pool"]["elan"] += 4
            _event(g, f"🔥 {p['name']}'s Phoenix burns away, "
                      f"ignoring the life loss (+4 🔥).")
            return True
    return False


def _gain_on(p, cid, gain):
    on = _on(p, cid)
    for ess, n in gain.items():
        if ess in ESSENCES:
            on[ess] = on.get(ess, 0) + n


def _life_loss(g, source_idx, amount, power=None):
    power = power or {}
    for i, p in enumerate(g["players"]):
        if i == source_idx or p["passed"]:
            continue
        kind = "dragon" if power.get("from_dragon") else \
            "demon" if power.get("from_demon") else "life_loss"
        if kind != "life_loss" and _react_ignore(g, i, kind):
            continue
        if _react_ignore(g, i, "life_loss"):
            continue
        # Printed alternatives (pay X / discard / destroy to ignore).
        if power.get("ignore_pay"):
            cost = _parse(power["ignore_pay"])
            if _can_pay(p, cost) and sum(cost.values()) <= amount:
                _pay(p, cost)
                _event(g, f"🐉 {p['name']} pays {_fmt(cost)} to ignore.")
                continue
        if power.get("ignore_discard") and p["hand"]:
            cid = max(p["hand"], key=lambda c: sum(card(c)["cost"].values()))
            p["hand"].remove(cid)
            p["discard"].append(cid)
            _event(g, f"🐉 {p['name']} discards {card(cid)['name']} "
                      f"to ignore.")
            continue
        if power.get("ignore_destroy"):
            arts = [c for c in p["components"]
                    if card(c)["kind"] == "artifact" and not card(c)["vp"]]
            if arts:
                cid = arts[0]
                p["components"].remove(cid)
                p["discard"].append(cid)
                _event(g, f"🐉 {p['name']} destroys {card(cid)['name']} "
                          f"to ignore.")
                continue
        life_paid = min(p["pool"]["life"], amount)
        p["pool"]["life"] -= life_paid
        owed = (amount - life_paid) * 2
        paid = {}
        for e in _pay_order(p["pool"]):
            take = min(p["pool"][e], owed)
            p["pool"][e] -= take
            paid[e] = take
            owed -= take
            if not owed:
                break
        _event(g, f"💀 {p['name']} loses {amount} life"
                  + (f" (paid {life_paid} 🌿"
                     + (f" + {_fmt({k: v for k, v in paid.items() if v})}"
                        if any(paid.values()) else "") + ")"
                     if life_paid or any(paid.values()) else
                     " (nothing to pay)"))


def _straighten(p, type_):
    for cid in _component_ids(p):
        if type_ == "any" or type_ in card(cid)["types"]:
            if _is_turned(p, cid):
                p["turned"][cid] = False
                return cid
    return None


def _destroy_artifact(g, idx, cid):
    p = g["players"][idx]
    if cid in p["components"]:
        p["components"].remove(cid)
    p["on"].pop(cid, None)
    p["turned"].pop(cid, None)
    p["discard"].append(cid)
    _event(g, f"💥 {p['name']}'s {card(cid)['name']} is destroyed.")
    for other in g["players"]:
        for rcid in list(other["components"]):
            for power in card(rcid)["powers"]:
                if power.get("react") == "destroyed":
                    _gain_any(other, power.get("gain_any_nogold", 1),
                              nogold=True)
                    _event(g, f"✨ {other['name']}'s Vial of Light "
                              f"gains an essence.")


def _place_artifact(g, idx, cid, source):
    p = g["players"][idx]
    if source in ("hand", "discard"):
        getattr_list = p[source]
        if cid in getattr_list:
            getattr_list.remove(cid)
    p["components"].append(cid)
    _event(g, f"🔮 {p['name']} places {card(cid)['name']}.")


def _power_options(g, idx):
    """Enabled power actions for the actor, expanding choices."""
    p = g["players"][idx]
    opts = []
    sources = [(cid, False) for cid in _component_ids(p)]
    sources += [(cid, True) for cid in p["scrolls"]]
    for cid, is_scroll in sources:
        c = card(cid)
        for pi, power in enumerate(c["powers"]):
            if power.get("react"):
                continue
            if power.get("turn") and _is_turned(p, cid):
                continue
            cost = dict(power["cost"])
            if power.get("extra_cost"):
                for e, n in _parse(power["extra_cost"]).items():
                    cost[e] = cost.get(e, 0) + n
            if power.get("cost_on"):
                ess, n = power["cost_on"]
                if _on(p, cid).get(ess, 0) < n:
                    continue
            if not _can_pay(p, cost):
                continue
            base = f"power_{cid}_{pi}"
            label = f"✨ {c['name']}: {_power_label(power)}"
            if power.get("destroy_other") is not None or \
                    power.get("destroy_typed_gain") or \
                    power.get("destroy_typed_on"):
                targets = [x for x in p["components"]
                           if card(x)["kind"] == "artifact" and x != cid]
                if power.get("destroy_typed_on"):
                    targets = [x for x in targets
                               if power["destroy_typed_on"][0]
                               in card(x)["types"]]
                if power.get("destroy_typed_gain"):
                    targets = [x for x in targets
                               if set(card(x)["types"])
                               & {"dragon", "creature"}]
                for x in targets:
                    opts.append({"id": f"{base}_{x}", "enabled": True,
                                 "label": f"{label} (destroy "
                                          f"{card(x)['name']})"})
                continue
            if power.get("place_from"):
                src = power["place_from"]
                if src == "hand":
                    cands = list(p["hand"])
                elif src == "discard":
                    cands = list(p["discard"])
                else:
                    cands = [x for q in g["players"] for x in q["discard"]]
                types = power.get("place_types") or \
                    ((power["place_type"],) if power.get("place_type")
                     else None)
                for x in cands:
                    if types and not set(card(x)["types"]) & set(types):
                        continue
                    if card(x)["name"] == "Ancient Dragon" and \
                            c["name"] in ("Dragon Teeth",):
                        continue
                    place_cost = _effective_cost(
                        g, idx, card(x), power.get("discount", 0))
                    if _can_pay(p, {**cost, **{}} ) and \
                            _can_pay_after(p, cost, place_cost):
                        opts.append({
                            "id": f"{base}_{x}", "enabled": True,
                            "label": f"{label} (place {card(x)['name']} "
                                     f"for {_fmt(place_cost)})"})
                continue
            if power.get("discard_type"):
                for x in p["hand"]:
                    if set(card(x)["types"]) & {"creature", "demon",
                                                "dragon"}:
                        opts.append({"id": f"{base}_{x}", "enabled": True,
                                     "label": f"{label} (discard "
                                              f"{card(x)['name']})"})
                continue
            if power.get("straighten") or power.get("take_on"):
                opts.append({"id": base, "enabled": True, "label": label})
                continue
            if power.get("claim_scroll"):
                for x in g["scrolls_supply"]:
                    opts.append({"id": f"{base}_{x}", "enabled": True,
                                 "label": f"{label} ({card(x)['name']})"})
                continue
            if power.get("retrieve"):
                for x in p["discard"]:
                    opts.append({"id": f"{base}_{x}", "enabled": True,
                                 "label": f"{label} ({card(x)['name']})"})
                if not p["discard"]:
                    opts.append({"id": base, "enabled": True,
                                 "label": label})
                continue
            opts.append({"id": base, "enabled": True, "label": label})
    return opts


def _can_pay_after(p, first, second):
    pool = dict(p["pool"])
    for cost in (first, second):
        for ess, n in cost.items():
            if ess in ESSENCES:
                if pool.get(ess, 0) < n:
                    return False
                pool[ess] -= n
        for ess, n in cost.items():
            if ess in ("any", "nogold"):
                opts = ESSENCES if ess == "any" else \
                    ("elan", "life", "calm", "death")
                if sum(pool[e] for e in opts) < n:
                    return False
                left = n
                for e in sorted(opts, key=lambda e: -pool[e]):
                    take = min(pool[e], left)
                    pool[e] -= take
                    left -= take
    return True


def _power_label(power):
    bits = []
    if power["cost"]:
        bits.append(f"pay {_fmt(power['cost'])}")
    if power.get("turn"):
        bits.append("turn")
    if power["gain"]:
        bits.append(f"gain {_fmt(power['gain'])}")
    for key, text in (("on", "essences on it"), ("draw", "draw"),
                      ("life_loss", "rivals lose life"),
                      ("check_victory", "check victory now"),
                      ("destroy_other", "destroy an artifact"),
                      ("place_from", "place an artifact"),
                      ("claim_scroll", "claim a scroll"),
                      ("retrieve", "retrieve a card"),
                      ("straighten", "straighten"),
                      ("gain_any", "gain essences"),
                      ("gain_any_nogold", "gain essences")):
        if power.get(key):
            bits.append(text)
    return " ▶ ".join(bits) or "use power"


# ------------------------------------------------------------ options
def pending_options(g):
    if g["phase"] == "lobby":
        exp = g.get("expansions", {})
        return [
            {"id": "toggle_lux", "enabled": True,
             "label": "🌗 Lux et Tenebrae: "
                      + ("on" if exp.get("lux") else "off")},
            {"id": "toggle_pea", "enabled": True,
             "label": "⚪ Perlae Imperii: "
                      + ("on" if exp.get("pea") else "off")},
        ]
    idx = actor_index(g)
    if idx is None:
        return []
    p = g["players"][idx]
    opts = []
    step = g["step"]
    if step == "draft":
        for cid in p["pack"]:
            opts.append({"id": f"draft_{cid}", "enabled": True,
                         "label": f"🃏 Draft {card(cid)['name']} "
                                  f"({_fmt(card(cid)['cost'])})"})
    elif step == "mage":
        for cid in p["mage_choices"]:
            opts.append({"id": f"mage_{cid}", "enabled": True,
                         "label": f"🧙 {card(cid)['name']}"})
    elif step == "item":
        for cid in g["items_supply"]:
            opts.append({"id": f"item_{cid}", "enabled": True,
                         "label": f"📕 {card(cid)['name']}"})
    elif step == "pass_item":
        for cid in g["items_supply"]:
            opts.append({"id": f"item_{cid}", "enabled": True,
                         "label": f"📕 Swap to {card(cid)['name']}"})
        if p.get("item"):
            opts.append({"id": f"item_{p['item']}", "enabled": True,
                         "label": f"📕 Keep {card(p['item'])['name']}"})
    elif step == "actions":
        for cid in p["hand"]:
            cost = _effective_cost(g, idx, card(cid))
            if _can_pay(p, cost):
                opts.append({"id": f"play_{cid}", "enabled": True,
                             "label": f"🔮 Play {card(cid)['name']} "
                                      f"({_fmt(cost)})"})
            opts.append({"id": f"discard_{cid}_gold", "enabled": True,
                         "label": f"🗑️ Discard {card(cid)['name']} "
                                  f"for 🟡"})
            for ess in ("elan", "life", "calm", "death"):
                opts.append({"id": f"discard_{cid}_{ess}",
                             "enabled": True,
                             "label": f"🗑️ Discard {card(cid)['name']} "
                                      f"for 2{ESS_EMOJI[ess]}"})
        for slot, cid in enumerate(g["monuments_up"]):
            if _can_pay(p, card(cid)["cost"]):
                opts.append({"id": f"monument_{slot}", "enabled": True,
                             "label": f"🏛️ Claim {card(cid)['name']} "
                                      f"(🟡4, ⭐{card(cid)['vp']})"})
        if g["monument_deck"] and _can_pay(p, {"gold": 4}):
            opts.append({"id": "monument_top", "enabled": True,
                         "label": "🏛️ Claim top monument (🟡4, blind)"})
        for cid in g["places_up"]:
            if _can_pay(p, card(cid)["cost"]):
                opts.append({"id": f"place_{cid}", "enabled": True,
                             "label": f"⛩️ Claim {card(cid)['name']} "
                                      f"({_fmt(card(cid)['cost'])})"})
        opts.extend(_power_options(g, idx))
        if p["pool"].get("pearl"):
            opts.append({"id": "convert_pearl_gold", "enabled": True,
                         "label": "⚪ Convert Pearl ▶ 🟡"})
            for ess in ("elan", "life", "calm", "death"):
                opts.append({"id": f"convert_pearl_{ess}",
                             "enabled": True,
                             "label": f"⚪ Convert Pearl ▶ "
                                      f"2{ESS_EMOJI[ess]}"})
        opts.append({"id": "pass", "enabled": True,
                     "label": "⏭️ Pass (swap item, draw 1)"})
    return opts


# ------------------------------------------------------------ apply
def _next_actor(g, order):
    """Advance actor along order list; True when order exhausted."""
    pos = order.index(g["actor"]) if g["actor"] in order else -1
    if pos + 1 >= len(order):
        return True
    g["actor"] = order[pos + 1]
    return False


def _finish_draft(g, rng):
    n = len(g["players"])
    for p in g["players"]:
        p["deck"] = list(p["drafted"])
        rng.shuffle(p["deck"])
        p["hand"] = [p["deck"].pop() for _ in range(3)]
        p["pack"] = []
    g.pop("_draft_deck", None)
    g["step"] = "mage"
    g["actor"] = g["first"]
    _event(g, "🧙 Draft done — choose your mage (1 of 2).")


def _after_mages(g):
    n = len(g["players"])
    # Counter-clockwise from right of first player.
    order = [(g["first"] - 1 - i) % n for i in range(n)]
    g["_item_order"] = order
    g["step"] = "item"
    g["actor"] = order[0]
    _event(g, "📕 Choose a magic item for round 1.")


def _victory_check(g, rng, mid_round=False):
    """True if game ended.  Victory reacts auto-fire if close."""
    totals = scores(g)
    target = victory_target(g)
    for i, p in enumerate(g["players"]):
        if totals[i] < target:
            for cid in _component_ids(p):
                for power in card(cid)["powers"]:
                    if power.get("react") == "victory" and \
                            not _is_turned(p, cid) and \
                            _can_pay(p, power["cost"]) and \
                            totals[i] + power.get("vp_bonus", 0) >= target:
                        _pay(p, power["cost"])
                        p["turned"][cid] = True
                        totals[i] += power.get("vp_bonus", 0)
                        _event(g, f"⭐ {p['name']} reacts with "
                                  f"{card(cid)['name']} "
                                  f"(+{power['vp_bonus']} VP for "
                                  f"this check).")
    if max(totals) < target:
        if mid_round:
            _event(g, f"⭐ Victory check: nobody at {target}+ yet "
                      f"({', '.join(str(t) for t in totals)}).")
        return False
    best = max(totals)
    tied = [i for i, t in enumerate(totals) if t == best]
    if len(tied) > 1:
        def essence_count(i):
            pool = g["players"][i]["pool"]
            return sum(pool.values()) + pool.get("gold", 0)
        most = max(essence_count(i) for i in tied)
        tied = [i for i in tied if essence_count(i) == most]
    g["phase"] = "game_end"
    g["step"] = "game_end"
    g["actor"] = None
    g["winners"] = [g["players"][i]["name"] for i in tied]
    g["winner"] = tied[0] if len(tied) == 1 else None
    _event(g, "🏆 Game end — "
           + ", ".join(f"{p['name']} {totals[i]}"
                       for i, p in enumerate(g["players"]))
           + f". {', '.join(g['winners'])} win"
           + ("s!" if len(tied) == 1 else " (shared)!"))
    return True


def _end_round(g, rng):
    if _victory_check(g, rng):
        return
    for p in g["players"]:
        p["turned"] = {}
    g["round"] += 1
    _collect(g)
    _begin_actions(g)


def _advance_turn(g, rng):
    n = len(g["players"])
    if all(p["passed"] for p in g["players"]):
        _end_round(g, rng)
        return
    nxt = g["current"]
    for _ in range(n):
        nxt = (nxt + 1) % n
        if not g["players"][nxt]["passed"]:
            break
    g["current"] = nxt
    g["actor"] = nxt


def _apply_power(g, idx, cid, power, target, rng):
    p = g["players"][idx]
    c = card(cid)
    cost = dict(power["cost"])
    if power.get("extra_cost"):
        for e, n in _parse(power["extra_cost"]).items():
            cost[e] = cost.get(e, 0) + n
    if power.get("straighten_cost"):
        # Turn a component of that type as part of the cost.
        for x in _component_ids(p):
            if power["straighten_cost"] in card(x)["types"] and \
                    not _is_turned(p, x) and x != cid:
                p["turned"][x] = True
                break
    paid = _pay(p, cost) if cost else {}
    if power.get("cost_on"):
        ess, n = power["cost_on"]
        _on(p, cid)[ess] -= n
    if power.get("turn"):
        p["turned"][cid] = True
    if cid in p["scrolls"]:
        p["scrolls"].remove(cid)
        g["scrolls_supply"].append(cid)
    _event(g, f"✨ {p['name']} uses {c['name']}.")
    if power["gain"]:
        _gain(p, power["gain"])
        if power["gain"].get("gold"):
            for rcid in list(p["components"]):
                for rp in card(rcid)["powers"]:
                    if rp.get("react") == "gain_gold":
                        _gain_any(p, rp.get("gain_any_nogold", 1),
                                  nogold=True)
                        _event(g, f"🐦‍⬛ Raven Familiar gains an essence.")
    if power.get("on"):
        _gain_on(p, cid, _parse(power["on"]))
    if power.get("on_any"):
        on = _on(p, cid)
        for _ in range(power["on_any"]):
            e = min(BASE_ESSENCES, key=lambda e: p["pool"][e])
            on[e] += 1
    if power.get("on_any_nogold"):
        on = _on(p, cid)
        for _ in range(power["on_any_nogold"]):
            e = min(("elan", "life", "calm", "death"),
                    key=lambda e: p["pool"][e])
            on[e] += 1
    if power.get("all_on"):
        for q in g["players"]:
            _gain_any(q, 2, nogold=True)
    if power.get("on_paid"):
        _gain_on(p, cid, paid)
    if power.get("on_paid_var"):
        # Infernal Engine: stash up to 3 essences on it.
        stash = {}
        left = 3
        for e in _pay_order(p["pool"]):
            take = min(p["pool"][e], left)
            p["pool"][e] -= take
            stash[e] = take
            left -= take
            if not left:
                break
        _gain_on(p, cid, stash)
    if power.get("take_on"):
        # Take all essences from one of your components (richest).
        best = max(_component_ids(p),
                   key=lambda x: sum(_on(p, x).values()), default=None)
        if best:
            on = _on(p, best)
            for e in ESSENCES:
                p["pool"][e] += on.get(e, 0)
                on[e] = 0
    if power.get("prism_eq"):
        e = max(BASE_ESSENCES, key=lambda e: p["pool"][e])
        n = min(3, p["pool"][e])
        p["pool"][e] -= n
        _gain_any(p, n, nogold=True)
    if power.get("gain_any"):
        _gain_any(p, power["gain_any"])
    if power.get("gain_any_nogold"):
        _gain_any(p, power["gain_any_nogold"], nogold=True)
    if power.get("draw"):
        _draw(g, idx, power["draw"], rng)
    if power.get("scry"):
        _event(g, f"🔭 {p['name']} peers at the top of a deck.")
    if power.get("draw_discard"):
        draw_n, discard_n = power["draw_discard"]
        _draw(g, idx, draw_n, rng)
        for _ in range(min(discard_n, len(p["hand"]))):
            x = max(p["hand"],
                    key=lambda x: sum(card(x)["cost"].values()))
            p["hand"].remove(x)
            p["discard"].append(x)
    if power.get("rivals_gain"):
        for i, q in enumerate(g["players"]):
            if i != idx:
                _gain(q, _parse(power["rivals_gain"]))
    if power.get("all_gain"):
        for q in g["players"]:
            _gain(q, _parse(power["all_gain"]))
    if power.get("life_loss"):
        _life_loss(g, idx, power["life_loss"],
                   {**power,
                    "from_dragon": "dragon" in c["types"],
                    "from_demon": "demon" in c["types"]})
    if power.get("equal_rival"):
        gain_ess, rival_ess = power["equal_rival"]
        amount = max((q["pool"].get(rival_ess, 0)
                      for i, q in enumerate(g["players"]) if i != idx),
                     default=0)
        p["pool"][gain_ess] += amount
    if power.get("equal_type"):
        gain_ess, type_ = power["equal_type"]
        amount = max((_type_count(q, type_)
                      for i, q in enumerate(g["players"]) if i != idx),
                     default=0)
        p["pool"][gain_ess] += amount
    if power.get("straighten"):
        _straighten(p, power["straighten"])
    if power.get("straighten_all_demons"):
        for q in g["players"]:
            for x in q["components"]:
                if "demon" in card(x)["types"]:
                    q["turned"][x] = False
    if power.get("destroy_other") is not None and target:
        bonus = power["destroy_other"]
        gained = dict(card(target)["cost"])
        _destroy_artifact(g, idx, target)
        _gain_any(p, sum(gained.values()) + bonus, nogold=True)
    if power.get("destroy_typed_gain") and target:
        gained = sum(card(target)["cost"].values())
        _destroy_artifact(g, idx, target)
        p["pool"]["gold"] += gained
    if power.get("destroy_typed_on") and target:
        _destroy_artifact(g, idx, target)
        _gain_on(p, cid, {power["destroy_typed_on"][1]: 1})
    if power.get("destroy_self"):
        _destroy_artifact(g, idx, cid)
    if power.get("destroy_self_place"):
        # Dragon Egg: destroy it, place a Dragon from hand at -4.
        _destroy_artifact(g, idx, cid)
        dragons = [x for x in p["hand"] if "dragon" in card(x)["types"]]
        if dragons:
            x = dragons[0]
            cost2 = _effective_cost(g, idx, card(x), 4)
            if _can_pay(p, cost2):
                _pay(p, cost2)
                _place_artifact(g, idx, x, "hand")
    if power.get("destroy_self_discard_gain"):
        _destroy_artifact(g, idx, cid)
        if p["hand"]:
            x = max(p["hand"],
                    key=lambda x: sum(card(x)["cost"].values()))
            if card(x)["name"] != "Ancient Dragon":
                p["hand"].remove(x)
                p["discard"].append(x)
                _gain_any(p, sum(card(x)["cost"].values()), nogold=True)
    if power.get("place_from") and target:
        src = power["place_from"]
        place_cost = _effective_cost(g, idx, card(target),
                                     power.get("discount", 0))
        _pay(p, place_cost)
        if src == "any_discard":
            for q in g["players"]:
                if target in q["discard"]:
                    q["discard"].remove(target)
                    break
            p["components"].append(target)
            _event(g, f"🔮 {p['name']} places {card(target)['name']} "
                      f"from a discard pile.")
        else:
            _place_artifact(g, idx, target, src)
    if power.get("discard_type") and target:
        if target in p["hand"]:
            p["hand"].remove(target)
            p["discard"].append(target)
    if power.get("claim_scroll") and target:
        if target in g["scrolls_supply"]:
            g["scrolls_supply"].remove(target)
            p["scrolls"].append(target)
            _event(g, f"📜 {p['name']} claims the "
                      f"{card(target)['name']} scroll.")
    if power.get("retrieve") and target:
        if target in p["discard"]:
            p["discard"].remove(target)
            p["hand"].append(target)
    if power.get("projection"):
        e = max(BASE_ESSENCES, key=lambda e: p["pool"][e])
        n = p["pool"][e] // 3
        p["pool"][e] -= n * 3
        p["pool"]["gold"] += n
    if power.get("check_victory"):
        _victory_check(g, rng, mid_round=True)


def apply_action(g, player_index, action_id, rng=None):
    rng = rng or random
    action_id = str(action_id)
    if g["phase"] == "lobby":
        if action_id in ("toggle_lux", "toggle_pea"):
            name = action_id.split("_")[1]
            return set_option(g, name,
                              not g["expansions"].get(name))
        return "game is in the lobby"
    if g["phase"] != "play":
        return "game is not in play"
    if player_index != actor_index(g):
        return "not your turn"
    idx = player_index
    p = g["players"][idx]
    n = len(g["players"])
    step = g["step"]

    if step == "draft":
        if not action_id.startswith("draft_"):
            return "draft an artifact"
        cid = action_id[len("draft_"):]
        if cid not in p["pack"]:
            return "that card is not in your pack"
        p["pack"].remove(cid)
        p["drafted"].append(cid)
        g["draft_picked"].append(idx)
        _event(g, f"🃏 {p['name']} drafts "
                  f"({len(p['drafted'])}/8).")
        if len(g["draft_picked"]) < n:
            g["actor"] = (idx + 1) % n
            return None
        # Everyone picked: pass packs, or deal the second pack.
        g["draft_picked"] = []
        g["draft_pass"] += 1
        if g["draft_pass"] == 4:
            deck = g.get("_draft_deck", [])
            for i, q in enumerate(g["players"]):
                q["pack"] = deck[i * 4:(i + 1) * 4]
            g["_draft_deck"] = deck[n * 4:]
            g["actor"] = g["first"]
            _event(g, "🃏 Second pack — draft passes the other way.")
            return None
        if g["draft_pass"] >= 8:
            _finish_draft(g, rng)
            return None
        direction = 1 if g["draft_pass"] < 4 else -1
        packs = [q["pack"] for q in g["players"]]
        for i, q in enumerate(g["players"]):
            q["pack"] = packs[(i - direction) % n]
        g["actor"] = g["first"]
        return None

    if step == "mage":
        if not action_id.startswith("mage_"):
            return "choose a mage"
        cid = action_id[len("mage_"):]
        if cid not in p["mage_choices"]:
            return "that mage is not one of your choices"
        p["mage"] = cid
        p["mage_choices"] = []
        _event(g, f"🧙 {p['name']} is the {card(cid)['name']}.")
        order = [(g["first"] + i) % n for i in range(n)]
        if _next_actor(g, order):
            _after_mages(g)
        return None

    if step in ("item", "pass_item"):
        if not action_id.startswith("item_"):
            return "choose a magic item"
        cid = action_id[len("item_"):]
        if step == "item":
            if cid not in g["items_supply"]:
                return "that item is not available"
            g["items_supply"].remove(cid)
            p["item"] = cid
            _event(g, f"📕 {p['name']} takes {card(cid)['name']}.")
            if _next_actor(g, g["_item_order"]):
                g.pop("_item_order", None)
                _collect(g)
                _begin_actions(g)
            return None
        # Passing: swap item (or keep), draw 1, done for the round.
        if cid != p.get("item"):
            if cid not in g["items_supply"]:
                return "that item is not available"
            g["items_supply"].remove(cid)
            if p.get("item"):
                g["items_supply"].append(p["item"])
            p["item"] = cid
        p["passed"] = True
        _draw(g, idx, 1, rng)
        _event(g, f"⏭️ {p['name']} passes with "
                  f"{card(p['item'])['name']} and draws 1.")
        g["step"] = "actions"
        _advance_turn(g, rng)
        return None

    if step != "actions":
        return "unknown step"

    if action_id.startswith("convert_pearl_"):
        if not p["pool"].get("pearl"):
            return "no Pearl to convert"
        p["pool"]["pearl"] -= 1
        what = action_id[len("convert_pearl_"):]
        if what == "gold":
            p["pool"]["gold"] += 1
        elif what in ESSENCES:
            p["pool"][what] += 2
        else:
            p["pool"]["pearl"] += 1
            return "unknown conversion"
        _event(g, f"⚪ {p['name']} converts a Pearl.")
        return None  # free, does not use the turn

    if action_id == "pass":
        if not any(q["passed"] for q in g["players"]):
            g["first"] = idx
            _event(g, f"👑 {p['name']} passes first and takes the "
                      f"first-player token.")
        g["step"] = "pass_item"
        g["actor"] = idx
        return None

    if action_id.startswith("play_"):
        cid = action_id[len("play_"):]
        if cid not in p["hand"]:
            return "that artifact is not in your hand"
        cost = _effective_cost(g, idx, card(cid))
        if not _can_pay(p, cost):
            return "cannot afford that artifact"
        _pay(p, cost)
        _place_artifact(g, idx, cid, "hand")
        _advance_turn(g, rng)
        return None

    if action_id.startswith("discard_"):
        rest = action_id[len("discard_"):]
        cid, _, what = rest.rpartition("_")
        if cid not in p["hand"]:
            return "that artifact is not in your hand"
        p["hand"].remove(cid)
        p["discard"].append(cid)
        if what == "gold":
            p["pool"]["gold"] += 1
            gain = "🟡"
        elif what in ESSENCES:
            p["pool"][what] += 2
            gain = f"2{ESS_EMOJI[what]}"
        else:
            return "unknown discard gain"
        _event(g, f"🗑️ {p['name']} discards {card(cid)['name']} "
                  f"for {gain}.")
        _advance_turn(g, rng)
        return None

    if action_id.startswith("monument_"):
        what = action_id[len("monument_"):]
        if not _can_pay(p, {"gold": 4}):
            return "a monument costs 4 Gold"
        if what == "top":
            if not g["monument_deck"]:
                return "monument deck is empty"
            cid = g["monument_deck"].pop()
        else:
            try:
                slot = int(what)
            except ValueError:
                return "unknown monument"
            if slot not in range(len(g["monuments_up"])):
                return "unknown monument"
            cid = g["monuments_up"].pop(slot)
            if g["monument_deck"]:
                g["monuments_up"].append(g["monument_deck"].pop())
        _pay(p, {"gold": 4})
        p["components"].append(cid)
        _event(g, f"🏛️ {p['name']} claims {card(cid)['name']} "
                  f"(⭐{card(cid)['vp']}).")
        if card(cid).get("on_claim_any_nogold"):
            _gain_any(p, card(cid)["on_claim_any_nogold"], nogold=True)
        for x in p["components"]:
            if card(x).get("hidden_hall") and x != cid:
                _gain_on(p, x, {"gold": 1})
        _advance_turn(g, rng)
        return None

    if action_id.startswith("place_"):
        cid = action_id[len("place_"):]
        if cid not in g["places_up"]:
            return "that Place of Power is not available"
        cost = card(cid)["cost"]
        if not _can_pay(p, cost):
            return "cannot afford that Place of Power"
        _pay(p, cost)
        g["places_up"].remove(cid)
        p["components"].append(cid)
        _event(g, f"⛩️ {p['name']} claims {card(cid)['name']}!")
        _advance_turn(g, rng)
        return None

    if action_id.startswith("power_"):
        valid = {o["id"] for o in _power_options(g, idx)}
        if action_id not in valid:
            return "that power is not available"
        rest = action_id[len("power_"):]
        # cid is kind:exp:cell, then _<power index>[_<target cid>]
        parts = rest.split("_")
        cid = parts[0]
        pi = int(parts[1])
        target = parts[2] if len(parts) > 2 else None
        _apply_power(g, idx, cid, card(cid)["powers"][pi], target, rng)
        if g["phase"] == "play":
            _advance_turn(g, rng)
        return None

    return "unknown action"


# ------------------------------------------------------------ render
def _pool_text(p):
    return " ".join(f"{ESS_EMOJI[e]}{p['pool'][e]}"
                    for e in ESSENCES if p["pool"].get(e)) or "—"


def render_text(g):
    exp = g.get("expansions", {})
    if g["phase"] == "lobby":
        names = ", ".join(p["name"] for p in g["players"]) or "—"
        return (f"🔮 <b>Res Arcana lobby</b> "
                f"({len(g['players'])}/{MAX_PLAYERS})\n"
                f"Players: {names}\n"
                f"🌗 Lux et Tenebrae: {'on' if exp.get('lux') else 'off'}"
                f" · ⚪ Perlae Imperii: "
                f"{'on' if exp.get('pea') else 'off'}\n"
                "Tap the expansion buttons to toggle them, 🙋 Join, "
                "add NPCs if you like, then ▶️ Start game — or open "
                "the Mini App below.")
    totals = scores(g)
    lines = [f"🔮 <b>Res Arcana</b> — round {g['round']}, "
             f"first to {victory_target(g)}⭐"
             + (" · 🌗 Lux" if exp.get("lux") else "")
             + (" · ⚪ Perlae" if exp.get("pea") else "")]
    if g["places_up"]:
        lines.append("⛩️ " + " · ".join(
            f"{card(c)['name']} ({_fmt(card(c)['cost'])})"
            for c in g["places_up"]))
    if g["monuments_up"]:
        lines.append("🏛️ " + " · ".join(
            f"{card(c)['name']} ⭐{card(c)['vp']}"
            for c in g["monuments_up"])
            + f" · deck {len(g['monument_deck'])}")
    for i, p in enumerate(g["players"]):
        turn = "▶️ " if actor_index(g) == i else ""
        mage = card(p["mage"])["name"] if p.get("mage") else "?"
        item = card(p["item"])["name"] if p.get("item") else "—"
        comps = ", ".join(card(c)["name"] for c in p["components"]) \
            or "—"
        lines.append(
            f"{turn}<b>{p['name']}</b> ({mage} · {item}) "
            f"⭐{totals[i]} · {_pool_text(p)} · "
            f"✋{len(p['hand'])} 🂠{len(p['deck'])}"
            f"{' ⏭️' if p['passed'] else ''}\n   {comps}")
    if g["phase"] == "game_end":
        lines.append("🏆 Winner: " + ", ".join(g["winners"]))
    elif g["events"]:
        lines.append(g["events"][-1])
    return "\n".join(lines)


def _card_meta(cid):
    c = card(cid)
    return {"id": cid, "kind": c["kind"], "name": c["name"],
            "exp": c["exp"], "cell": c["cell"], "types": c["types"],
            "cost": c["cost"], "vp": c["vp"],
            "collect": c["collect"] if isinstance(c["collect"], str)
            else "",
            "powers": [_power_label(pw) for pw in c["powers"]]}


def state_for_player(g, viewer_index):
    """Board JSON: own hand/pack/mage choices private, rest public."""
    totals = scores(g) if g["players"] else []
    players = []
    for i, p in enumerate(g["players"]):
        mine = i == viewer_index
        players.append({
            "name": p["name"], "user_id": p["user_id"],
            "npc": bool(p.get("npc")), "score": totals[i],
            "pool": dict(p["pool"]), "passed": p["passed"],
            "mage": p.get("mage"), "item": p.get("item"),
            "components": list(p["components"]),
            "scrolls": list(p["scrolls"]),
            "turned": [c for c, t in p["turned"].items() if t],
            "on": {c: {e: n for e, n in on.items() if n}
                   for c, on in p["on"].items()
                   if any(on.values())},
            "hand": list(p["hand"]) if mine else [],
            "hand_count": len(p["hand"]),
            "deck_count": len(p["deck"]),
            "discard": list(p["discard"]),
            "pack": list(p["pack"]) if mine else [],
            "pack_count": len(p["pack"]),
            "drafted_count": len(p["drafted"]),
            "mage_choices": list(p["mage_choices"]) if mine else [],
        })
    visible = set(g["monuments_up"]) | set(g["places_up"]) \
        | set(g["items_supply"]) | set(g["scrolls_supply"])
    for i, p in enumerate(g["players"]):
        visible.update(p["components"])
        visible.update(p["scrolls"])
        visible.update(p["discard"])
        if p.get("mage"):
            visible.add(p["mage"])
        if p.get("item"):
            visible.add(p["item"])
        if i == viewer_index:
            visible.update(p["hand"])
            visible.update(p["pack"])
            visible.update(p["mage_choices"])
    return {
        "phase": g["phase"], "step": g["step"], "round": g["round"],
        "expansions": dict(g.get("expansions", {})),
        "target": victory_target(g),
        "current": g.get("current"), "actor": actor_index(g),
        "first": g.get("first"),
        "monuments_up": list(g["monuments_up"]),
        "monument_deck_count": len(g["monument_deck"]),
        "places_up": list(g["places_up"]),
        "items_supply": list(g["items_supply"]),
        "scrolls_supply": list(g["scrolls_supply"]),
        "players": players,
        "cards": {cid: _card_meta(cid) for cid in visible},
        # Options name the actor's pack/hand: actor only
        # (lobby expansion toggles are public).
        "pending_options": pending_options(g)
        if g["phase"] == "lobby"
        or viewer_index == actor_index(g) else [],
        "winners": g["winners"], "winner": g["winner"],
        "events": g["events"][-12:],
    }


# ---------------------------------------------------------------- NPC
def _npc_value(g, idx):
    p = g["players"][idx]
    if g["phase"] == "game_end":
        return 1000 if p["name"] in g["winners"] else -1000
    value = score(g, idx) * 12
    value += p["pool"].get("gold", 0) * 1.6
    value += p["pool"].get("pearl", 0) * 4
    value += sum(p["pool"][e] for e in
                 ("elan", "life", "calm", "death")) * 0.35
    value += len(p["hand"]) * 0.5 + len(p["components"]) * 1.2
    value += sum(card(c)["vp"] * 2 for c in p["hand"])
    value += sum(2 if card(c)["kind"] == "place" else
                 2 if card(c)["kind"] == "monument" else 0
                 for c in p["components"])
    value += sum(sum(on.values()) for on in p["on"].values()) * 0.3
    value += len(p["scrolls"]) * 0.6
    # Rivals close to winning are bad.
    for i in range(len(g["players"])):
        if i != idx:
            value -= score(g, i) * 2
    return value


def _npc_choose(g, rng):
    idx = actor_index(g)
    if idx is None:
        return None
    opts = [o for o in pending_options(g) if o.get("enabled", True)]
    if not opts:
        return None
    if g["step"] == "draft":
        def draft_value(o):
            c = card(o["id"][len("draft_"):])
            return (c["vp"] * 3 - sum(c["cost"].values()) * 0.4
                    + (1.5 if c["collect"] else 0)
                    + len(c["powers"]) * 0.3 + rng.random())
        return max(opts, key=draft_value)["id"]
    if g["step"] in ("mage", "item", "pass_item"):
        return rng.choice(opts)["id"]
    # Actions: one-ply simulation.
    import copy
    best, best_value = None, None
    for o in opts:
        if o["id"].startswith("discard_") and \
                not o["id"].endswith("_gold"):
            continue  # gold discard is the NPC's discard line
        sim = copy.deepcopy(g)
        sim["events"] = []
        if apply_action(sim, idx, o["id"], rng=rng):
            continue
        value = _npc_value(sim, idx) + rng.random() * 0.2
        if o["id"] == "pass":
            value -= 1.0  # prefer doing something useful
        if "scry" in o["label"] or "peers" in o["label"]:
            value -= 2
        if best_value is None or value > best_value:
            best, best_value = o["id"], value
    return best or opts[0]["id"]


def autoplay_npcs(g, events=None, rng=None, on_step=None):
    """Play every consecutive NPC decision until a human must act.

    Replay ticks: on_step is called once before the first NPC
    decision, then after each decision, so the Mini App can tick
    through the NPC's moves.  on_step must not mutate the game."""
    rng = rng or random
    guard = 0
    started = False
    npc_actions_this_round = {}
    while g["phase"] == "play":
        idx = actor_index(g)
        if idx is None or not g["players"][idx].get("npc"):
            break
        guard += 1
        if guard > 3000:
            break
        key = (g["round"], idx)
        action = _npc_choose(g, rng)
        if action is None:
            break
        if g["step"] == "actions" and \
                npc_actions_this_round.get(key, 0) > 40:
            action = "pass"
        npc_actions_this_round[key] = \
            npc_actions_this_round.get(key, 0) + 1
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
    "🔮 <b>Res Arcana</b> (2-4 players, 2-5 with an expansion) — "
    "draft 8 artifacts, pick a mage, and race to "
    "<b>10 victory points</b> (13 with Perlae Imperii).\n"
    "• Lobby: toggle 🌗 <b>Lux et Tenebrae</b> (demons, scrolls, "
    "5th player) and ⚪ <b>Perlae Imperii</b> (pearls worth 1 VP "
    "each, 13 VP target) with the buttons before starting.\n"
    "• Setup: draft two packs of 4 artifacts (keep 1, pass the "
    "rest), draw 3, choose 1 of 2 mages, then choose a magic item "
    "in reverse order. Everyone starts with 1 of each essence "
    "(+1 Pearl with Perlae).\n"
    "• Each round: <b>collect</b> essences from your mage, item "
    "and components, then take <b>one action per turn</b>: play "
    "an artifact (pay its cost), claim a monument (4 Gold) or a "
    "Place of Power, discard an artifact for 1 Gold or 2 other "
    "essences, use a power (turning the component), or pass. "
    "First to pass takes the first-player token; passing swaps "
    "your magic item and draws 1 card.\n"
    "• Life loss: rivals who have not passed lose that much Life; "
    "for each Life they cannot pay they lose 2 other essences. "
    "React powers can ignore it.\n"
    "• After everyone passes, victory is checked: most VP wins "
    "if anyone has 10+ (13+ with Perlae); ties go to the most "
    "essences in pool (Gold counts double), then shared. "
    "Otherwise straighten everything and start a new round.\n"
    "Commands: /resarcana /resarcana_join /resarcana_join_npc "
    "/resarcana_lux /resarcana_perlae /resarcana_start "
    "/resarcana_act &lt;action&gt; /resarcana_cancel "
    "/resarcana_rules /resarcana_rematch — or tap the cards in "
    "the Mini App."
)
