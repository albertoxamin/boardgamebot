import collections
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import seasaltpaper as SS


def ids_of(type_, n=None):
    ids = [c for c in SS.CARDS if SS.CARDS[c]["type"] == type_]
    return ids if n is None else ids[:n]


def game(n=2, salt=False, pepper=False, seed=1):
    g = SS.new_game(-1, 1, "A")
    for i in range(2, n + 1):
        g["players"].append(SS.new_player(i, chr(64 + i)))
    SS.set_option(g, "extra_salt", salt)
    SS.set_option(g, "extra_pepper", pepper)
    assert SS.start_game(g, random.Random(seed)) is None
    return g


def check_deck_composition_and_colours():
    assert len(SS.BASE_IDS) == 58 and len(SS.SALT_IDS) == 8
    types = collections.Counter(
        SS.CARDS[c]["type"] for c in SS.BASE_IDS)
    assert types == {"crab": 9, "boat": 8, "fish": 7, "swimmer": 5,
                     "shark": 5, "shell": 6, "octopus": 5,
                     "penguin": 3, "sailor": 2, "lighthouse": 1,
                     "shoal": 1, "colony": 1, "captain": 1,
                     "mermaid": 4}
    colours = collections.Counter(
        SS.CARDS[c]["color"] for c in SS.BASE_IDS)
    assert colours == {"darkblue": 9, "lightblue": 9, "black": 8,
                       "yellow": 8, "green": 6, "white": 4,
                       "purple": 4, "grey": 4, "lightorange": 3,
                       "pink": 2, "orange": 1}
    colours = collections.Counter(
        SS.CARDS[c]["color"] for c in SS.BASE_IDS + SS.SALT_IDS)
    assert colours["darkblue"] == 10 and colours["white"] == 5
    assert colours["pink"] == 3 and colours["grey"] == 4


def check_scoring_collectors_multipliers_mermaids():
    # 3 shells (4) + 2 penguins (3) + colony (2*2) = 11
    cards = ids_of("shell", 3) + ids_of("penguin", 2) + ids_of("colony")
    assert SS.score_cards(cards) == 11
    # 2 sailors (5) + captain (3*2) = 11; 1 sailor + captain = 3
    assert SS.score_cards(ids_of("sailor") + ids_of("captain")) == 11
    assert SS.score_cards(ids_of("sailor", 1) + ids_of("captain")) == 3
    # Mermaids: darkblue crab x2 + lightblue crab x2 + 2 mermaids
    # (white x2): colours 2,2,2 -> top two = 4, plus crab duos 2.
    cards = ids_of("crab", 4) + ids_of("mermaid", 2)
    assert SS.score_cards(cards) == 6
    assert SS.color_bonus(cards) == 2
    # Tornado: mermaids score nothing.
    assert SS.score_cards(cards, {"tornado"}) == 2
    # Dance of the Shells / Kraken.
    assert SS.score_cards(ids_of("shell", 3), {"shells"}) == 6
    assert SS.score_cards(ids_of("octopus", 4), {"kraken"}) == 4
    assert SS.score_cards(ids_of("octopus", 4)) == 9


def check_scoring_duos_and_salt():
    # swimmer+shark, swimmer+jellyfish allocation; lobster+crab.
    cards = (ids_of("swimmer", 2) + ids_of("shark", 1)
             + ids_of("jellyfish", 1))
    assert SS.score_cards(cards) == 2
    cards = ids_of("crab", 3) + ids_of("lobster")
    assert SS.score_cards(cards) == 2  # lobster pair + crab pair
    # Seahorse as second sailor: 0 -> 5; needs a collector present.
    assert SS.score_cards(ids_of("sailor", 1) + ids_of("seahorse")) == 5
    assert SS.score_cards(ids_of("seahorse")) == 0
    # Starfish only scores in a played trio.
    cards = ids_of("boat", 2) + ids_of("starfish", 1)
    assert SS.score_cards(cards) == 1
    assert SS.score_cards(cards, trio_count=1) == 3
    # Rodeo same-type pairs.
    cards = ids_of("swimmer", 2) + ids_of("shark", 2)
    assert SS.score_cards(cards) == 2
    assert SS.score_cards(cards, {"rodeo"}) == 2
    cards = ids_of("swimmer", 3)
    assert SS.score_cards(cards, {"rodeo"}) == 1


def check_lobby_toggles_and_setup():
    g = SS.new_game(-1, 1, "A")
    opts = {o["id"] for o in SS.pending_options(g)}
    assert opts == {"toggle_extra_salt", "toggle_extra_pepper"}
    assert SS.apply_action(g, 0, "toggle_extra_salt") is None
    assert g["expansions"]["extra_salt"] is True
    g["players"].append(SS.new_player(2, "B"))
    assert SS.start_game(g, random.Random(3)) is None
    assert len(g["deck"]) == 58 + 8 - 2
    assert all(len(pile) == 1 for pile in g["discards"])
    assert SS.set_option(g, "extra_pepper", True) is not None


def check_draw_keep_discard_and_take():
    g = game()
    idx = g["current"]
    assert SS.apply_action(g, idx, "draw_deck",
                           random.Random(1)) is None
    assert g["step"] == "discard_one" and len(g["drawn"]) == 2
    # Private: other viewer sees no drawn cards or options.
    other = SS.state_for_player(g, 1 - idx)
    assert other["private"] == {} and other["pending_options"] == []
    mine = SS.state_for_player(g, idx)
    assert mine["private"]["drawn"] == g["drawn"]
    discard = g["drawn"][0]
    assert SS.apply_action(g, idx, f"discard_{discard}_0") is None
    assert len(g["players"][idx]["hand"]) == 1
    assert g["discards"][0][-1] == discard
    assert SS.apply_action(g, idx, "endturn") is None
    nxt = g["current"]
    top = g["discards"][1][-1]
    assert SS.apply_action(g, nxt, "take1") is None
    assert top in g["players"][nxt]["hand"]


def check_duo_effects():
    rng = random.Random(5)
    g = game()
    idx = g["current"]
    p = g["players"][idx]
    p["hand"] = ids_of("fish", 2)
    g["step"] = "play"
    deck_before = len(g["deck"])
    a, b = p["hand"]
    assert SS.apply_action(g, idx, f"play_{a}_{b}", rng) is None
    assert len(p["hand"]) == 1 and len(g["deck"]) == deck_before - 1
    # Boat: extra turn.
    p["hand"] = ids_of("boat", 2)
    a, b = p["hand"]
    assert SS.apply_action(g, idx, f"play_{a}_{b}", rng) is None
    assert SS.apply_action(g, idx, "endturn", rng) is None
    assert g["current"] == idx and g["step"] == "draw"
    # Crab: search a pile and take a chosen card.
    g["step"] = "play"
    p["hand"] = ids_of("crab", 2)
    buried = ids_of("sailor", 1)[0]
    g["discards"][0] = [buried, ids_of("shell", 1)[0]]
    a, b = p["hand"]
    assert SS.apply_action(g, idx, f"play_{a}_{b}", rng) is None
    assert SS.apply_action(g, idx, "crab_pile0", rng) is None
    assert SS.apply_action(g, idx, f"crab_take_{buried}", rng) is None
    assert buried in p["hand"]
    # Swimmer+shark steal.
    g["step"] = "play"
    p["hand"] = ids_of("swimmer", 1) + ids_of("shark", 1)
    other = g["players"][1 - idx]
    other["hand"] = ids_of("penguin", 1)
    a, b = p["hand"]
    assert SS.apply_action(g, idx, f"play_{a}_{b}", rng) is None
    assert SS.apply_action(g, idx, f"target{1 - idx}", rng) is None
    assert other["hand"] == [] and len(p["hand"]) == 1


def check_stop_and_last_chance_scoring():
    rng = random.Random(2)
    g = game()
    idx = g["current"]
    # Caller: 3 shells + 2 penguins = 7.  Other: 2 shells = 2.
    g["players"][idx]["hand"] = ids_of("shell", 3) + ids_of("penguin", 2)
    g["players"][1 - idx]["hand"] = ids_of("shell", 2)
    g["step"] = "play"
    assert SS.hand_score(g, idx) == 7
    assert SS.apply_action(g, idx, "stop", rng) is None
    assert g["players"][idx]["last_round"] == 7
    assert g["players"][1 - idx]["last_round"] == 2
    assert g["round"] == 2  # next round dealt
    assert g["current"] == 1 - idx  # left of the caller starts

    g = game()
    idx = g["current"]
    g["players"][idx]["hand"] = ids_of("shell", 3) + ids_of("penguin", 2)
    g["players"][1 - idx]["hand"] = ids_of("shell", 2)
    g["step"] = "play"
    assert SS.apply_action(g, idx, "lastchance", rng) is None
    assert g["current"] == 1 - idx  # final turn
    # Final player takes a discard top then ends; bet won.
    assert SS.apply_action(g, 1 - idx, "take0", rng) is None
    assert SS.apply_action(g, 1 - idx, "endturn", rng) is None
    caller = g["players"][idx]
    # 7 + colour bonus (>=1); loser scores colour bonus only.
    assert caller["last_round"] >= 8
    assert g["players"][1 - idx]["last_round"] <= 3


def check_mermaid_instant_win_and_deck_out():
    rng = random.Random(4)
    g = game()
    idx = g["current"]
    g["players"][idx]["hand"] = ids_of("mermaid")
    g["step"] = "play"
    assert SS.apply_action(g, idx, "play_mermaids", rng) is None
    assert g["phase"] == "game_end"
    assert g["winner"] == g["players"][idx]["name"]

    g = game()
    idx = g["current"]
    g["deck"] = []
    g["step"] = "play"
    totals = [p["total"] for p in g["players"]]
    assert SS.apply_action(g, idx, "endturn", rng) is None
    assert [p["total"] for p in g["players"]] == totals
    assert g["round"] == 2


def check_extra_salt_effects():
    rng = random.Random(6)
    g = game(salt=True)
    idx = g["current"]
    p, q = g["players"][idx], g["players"][1 - idx]
    # Jellyfish restricts the opponent's next turn.
    p["hand"] = ids_of("swimmer", 1) + ids_of("jellyfish", 1)
    g["step"] = "play"
    a, b = p["hand"]
    assert SS.apply_action(g, idx, f"play_{a}_{b}", rng) is None
    assert q["restricted"] is True
    assert SS.apply_action(g, idx, "endturn", rng) is None
    opts = {o["id"] for o in SS.pending_options(g)}
    assert opts == {"draw_restricted"}
    assert SS.apply_action(g, 1 - idx, "draw_restricted", rng) is None
    assert g["current"] == idx  # turn auto-ended
    # Lobster: pick 1 of 5, rest shuffled back.
    g["step"] = "play"
    p["hand"] = ids_of("lobster") + ids_of("crab", 1)
    deck_before = len(g["deck"])
    a, b = p["hand"]
    assert SS.apply_action(g, idx, f"play_{a}_{b}", rng) is None
    assert len(g["pending"]["cards"]) == 5
    pick = g["pending"]["cards"][0]
    assert SS.apply_action(g, idx, f"lobster_take_{pick}", rng) is None
    assert pick in p["hand"] and len(g["deck"]) == deck_before - 1
    # Starfish trio: +2, no boat extra turn.
    p["hand"] = ids_of("boat", 2) + ids_of("starfish", 1)
    a, b, s = p["hand"]
    assert SS.apply_action(g, idx, f"trio_{a}_{b}_{s}", rng) is None
    assert SS.hand_score(g, idx) >= 3
    assert g["extra_turns"] == 0


def check_extra_pepper_events():
    rng = random.Random(7)
    g = game(pepper=True)
    assert g["round_event"] is not None
    # Force Treasure Chest + Diodon via owned events.
    idx = g["current"]
    g["round_event"] = SS.EVENT_BY_KEY["treasure"]
    g["players"][idx]["hand"] = ids_of("shell", 3) + ids_of("penguin", 2)
    g["step"] = "play"
    opts = {o["id"] for o in SS.pending_options(g)}
    assert "stop" not in opts  # 7 < 10 under Treasure Chest
    g["round_event"] = SS.EVENT_BY_KEY["diodon"]
    opts = {o["id"] for o in SS.pending_options(g)}
    assert "stop" not in opts and "lastchance" in opts
    # Dance of the Mermaids: 3 win.
    g["round_event"] = SS.EVENT_BY_KEY["mermaids"]
    g["players"][idx]["hand"] = ids_of("mermaid", 3)
    assert SS.apply_action(g, idx, "play_mermaids", rng) is None
    assert g["phase"] == "game_end"
    # Coral Reef immunity.
    g = game(pepper=True)
    idx = g["current"]
    g["round_event"] = SS.EVENT_BY_KEY["coral"]
    shell = ids_of("shell", 1)[0]
    g["players"][idx]["hand"] = [shell]
    g["step"] = "play"
    assert SS.apply_action(g, idx, f"shell_down_{shell}", rng) is None
    assert SS._immune(g, idx)
    assert SS.hand_score(g, idx) == 0


def check_event_award_and_retention():
    rng = random.Random(8)
    g = game(pepper=True)
    idx = g["current"]
    g["round_event"] = SS.EVENT_BY_KEY["hermit"]  # trophy '-'
    g["players"][idx]["total"] = 10
    g["players"][idx]["hand"] = ids_of("shell", 3) + ids_of("penguin", 2)
    g["players"][1 - idx]["hand"] = []
    g["step"] = "play"
    assert SS.apply_action(g, idx, "stop", rng) is None
    # Lowest total keeps the Hermit Crab.
    assert g["players"][1 - idx]["event"] == SS.EVENT_BY_KEY["hermit"]


def check_private_hands_and_render():
    g = game()
    idx = g["current"]
    g["players"][idx]["hand"] = ids_of("crab", 2)
    view = SS.state_for_player(g, 1 - idx)
    assert "hand" not in view["players"][idx]
    assert view["players"][idx]["hand_count"] == 2
    assert "Sea Salt and Paper" in SS.render_text(g)
    assert "Extra Salt" in SS.RULES and "Extra Pepper" in SS.RULES


def check_npc_games_finish_all_expansions():
    for salt in (False, True):
        for pepper in (False, True):
            for n in (2, 3, 4):
                rng = random.Random(100 + n)
                g = game(n=n, salt=salt, pepper=pepper, seed=n)
                for p in g["players"]:
                    p["npc"] = True
                frames = []
                SS.autoplay_npcs(g, rng=rng,
                                 on_step=lambda gg: frames.append(1))
                assert g["phase"] == "game_end", (salt, pepper, n)
                assert g["winner"] in [p["name"] for p in g["players"]]
                assert frames


import unittest


class SeaSaltPaperTests(unittest.TestCase):
    pass


for _name, _fn in list(globals().items()):
    if _name.startswith("check_"):
        setattr(SeaSaltPaperTests, "test_" + _name[6:],
                lambda self, fn=_fn: fn())

if __name__ == "__main__":
    unittest.main()
