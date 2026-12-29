"""Guard: group-chat board text / button labels must not reveal
private information (hands, draft packs, secret characters).

The Mini App masks private cards per viewer, but the Telegram
board message is public to the whole group.  Love Letter and
The Crew use anonymised "Play card N" buttons in groups
(Wandering Towers precedent); Forest Shuffle, Citadels Duel and
Res Arcana have no action buttons in groups (Solstis
precedent); Artichokes board text must not print the hand.
Private chats keep the full named labels.
"""
import copy
import random
import unittest

import bot
import artichokes as AT
import citadelsduel as CD
import forestshuffle as FS
import loveletter as LL
import resarcana as RA
import thecrew as TC

GROUP = -1004393094474


def kb_texts(kb):
    return [b["text"] for row in (kb or []) for b in row]


def kb_data(kb):
    return [b.get("callback_data", "") for row in (kb or [])
            for b in row]


def as_private(g):
    g = copy.deepcopy(g)
    g["chat_id"] = 100
    g["chat_type"] = "private"
    return g


def loveletter_game():
    g = LL.new_game(GROUP, 100, "Albert")
    g["players"].append(LL.new_player(101, "Annalisa"))
    g["players"].append(LL.new_player(102, "Cerich"))
    LL.start_game(g, rng=random.Random(3))
    g["chat_type"] = "supergroup"
    g["phase"] = "play"
    g["step"] = "play"
    g["current"] = 0
    g["discard"] = []
    for p in g["players"]:
        p["discard"] = []
    g["faceup_burn"] = []
    # Countess + King: forced play, the leakiest state.
    g["players"][0]["hand"] = [8, 7]
    g["players"][1]["hand"] = [9]
    g["players"][2]["hand"] = [2]
    return g


def thecrew_game():
    g = TC.new_game(GROUP, 100, "Albert")
    for i, name in enumerate(["Annalisa", "Cerich", "Devin"]):
        g["players"].append(TC.new_player(101 + i, name))
    TC.start_game(g, rng=random.Random(5))
    g["chat_type"] = "supergroup"
    g["phase"] = "play"
    g["step"] = "trick"
    g["current"] = 0
    g["trick"] = []
    return g


def forestshuffle_game():
    g = FS.new_game(GROUP, 100, "Albert")
    g["players"].append(FS.new_player(101, "Annalisa"))
    FS.start_game(g, random.Random(7))
    g["chat_type"] = "supergroup"
    return g


def citadelsduel_game():
    g = CD.new_game(GROUP, 100, "Albert")
    g["players"].append(CD.new_player(101, "Annalisa"))
    CD.start_game(g, random.Random(7))
    g["chat_type"] = "supergroup"
    return g


def resarcana_game():
    g = RA.new_game(GROUP, 100, "Albert")
    g["players"].append(RA.new_player(101, "Annalisa"))
    RA.start_game(g, random.Random(7))
    g["chat_type"] = "supergroup"
    return g


def artichokes_game():
    g = AT.new_game(GROUP, 100, "Albert")
    g["players"].append(AT.new_player(101, "Annalisa"))
    AT.start_game(g, [])
    g["chat_type"] = "supergroup"
    g["phase"] = "play"
    g["current_index"] = 0
    g["pending"] = None
    g["garden_row"] = [{"id": 800, "v": "potato"}]
    g["players"][0]["hand"] = [
        {"id": 900 + i, "v": v} for i, v in enumerate(
            ["carrot", "broccoli", "artichoke", "artichoke",
             "peas"])]
    return g


class TestLoveLetterChat(unittest.TestCase):
    def test_group_buttons_anonymised_and_complete(self):
        g = loveletter_game()
        texts = kb_texts(bot.loveletter_keyboard(g))
        self.assertIn("🃏 Play card 1", texts)
        # Both cards offered even though Countess is forced:
        # a single button would announce the forced play.
        self.assertIn("🃏 Play card 2", texts)
        joined = " ".join(texts) + bot.loveletter_board_text(g)
        for name in ("Countess", "King", "Princess", "Priest"):
            self.assertNotIn(name, joined)

    def test_group_buttons_still_playable(self):
        g = loveletter_game()
        # Illegal forced-Countess tap is rejected privately...
        self.assertIsNotNone(
            LL.apply_action(g, 0, "play_1", rng=random.Random(1)))
        # ...and the legal anonymised button plays.
        self.assertIsNone(
            LL.apply_action(g, 0, "play_0", rng=random.Random(1)))

    def test_chancellor_buttons_anonymised(self):
        g = loveletter_game()
        g["step"] = "chancellor_keep"
        g["players"][0]["hand"] = [9, 6, 1]
        texts = kb_texts(bot.loveletter_keyboard(g))
        self.assertEqual(
            [t for t in texts if t.startswith("🃏")],
            ["🃏 Keep card 1", "🃏 Keep card 2",
             "🃏 Keep card 3"])
        g["step"] = "chancellor_bottom"
        texts = kb_texts(bot.loveletter_keyboard(g))
        self.assertEqual(
            [t for t in texts if t.startswith("🃏")],
            ["🃏 Bottom first: card 2",
             "🃏 Bottom first: card 3"])

    def test_private_chat_keeps_names(self):
        texts = kb_texts(bot.loveletter_keyboard(
            as_private(loveletter_game())))
        self.assertTrue(any("Countess" in t for t in texts))


class TestTheCrewChat(unittest.TestCase):
    def test_group_buttons_anonymised_full_hand(self):
        g = thecrew_game()
        idx = TC.actor_index(g)
        hand = TC._sort_hand(TC._hand(g, idx))
        texts = kb_texts(bot.thecrew_keyboard(g))
        plays = [t for t in texts if t.startswith("🃏 Play card")]
        # Every hand card offered: filtering to legal cards
        # would leak suit holdings.
        self.assertEqual(len(plays), len(hand))
        joined = " ".join(texts)
        for card in hand:
            self.assertNotIn(TC.card_label(card), joined)

    def test_group_follow_suit_not_leaked_by_filtering(self):
        g = thecrew_game()
        idx = TC.actor_index(g)
        hand = TC._sort_hand(TC._hand(g, idx))
        led = next(c for c in hand if c < 36)
        g["trick"] = [{"player": (idx + 1) % 4, "card": led}]
        texts = kb_texts(bot.thecrew_keyboard(g))
        plays = [t for t in texts if t.startswith("🃏 Play card")]
        self.assertEqual(len(plays), len(hand))
        illegal = next(c for c in hand
                       if c not in TC._legal_cards(g, idx))
        self.assertIsNotNone(TC.apply_action(
            g, idx, f"play{illegal}", rng=random.Random(1)))

    def test_distress_buttons_include_rockets(self):
        g = thecrew_game()
        g["step"] = "distress"
        idx = TC.actor_index(g)
        hand = TC._hand(g, idx)
        texts = kb_texts(bot.thecrew_keyboard(g))
        passes = [t for t in texts if t.startswith("🃏 Pass card")]
        # Rockets included: omitting them would count rockets.
        self.assertEqual(len(passes), len(hand))
        joined = " ".join(texts)
        for card in hand:
            self.assertNotIn(TC.card_label(card), joined)

    def test_private_chat_keeps_names(self):
        texts = kb_texts(bot.thecrew_keyboard(
            as_private(thecrew_game())))
        self.assertTrue(any("Play " in t and "card" not in t
                            for t in texts))

    def test_payload_options_actor_only(self):
        g = thecrew_game()
        idx = TC.actor_index(g)
        other = (idx + 1) % len(g["players"])
        self.assertEqual(
            TC.state_for_player(g, other)["pending_options"], [])
        self.assertEqual(
            TC.state_for_player(g, 10 ** 9)["pending_options"],
            [])


class TestMiniAppOnlyChat(unittest.TestCase):
    """Forest Shuffle / Citadels Duel / Res Arcana: no action
    buttons in group chat, full buttons in private chat."""

    def check(self, game, keyboard, board_text, prefix):
        group_kb = keyboard(game)
        self.assertFalse(
            any(d.startswith(prefix + ":act")
                for d in kb_data(group_kb)),
            kb_texts(group_kb))
        self.assertIn("Mini App", board_text(game))
        private_kb = keyboard(as_private(game))
        self.assertTrue(
            any(d.startswith(prefix + ":act")
                for d in kb_data(private_kb)),
            kb_texts(private_kb))

    def test_forestshuffle(self):
        g = forestshuffle_game()
        self.check(g, bot.forestshuffle_keyboard,
                   bot.forestshuffle_board_text, "fo")
        hand = g["players"][FS.actor_index(g)]["hand"]
        joined = " ".join(kb_texts(bot.forestshuffle_keyboard(g)))
        for cid in hand:
            for species in FS.card_species(cid):
                self.assertNotIn(species, joined)

    def test_citadelsduel(self):
        g = citadelsduel_game()
        self.check(g, bot.citadelsduel_keyboard,
                   bot.citadelsduel_board_text, "cd")
        actor = g["players"][CD.actor_index(g)]
        joined = " ".join(kb_texts(bot.citadelsduel_keyboard(g)))
        for did in actor.get("unique_draw", []):
            self.assertNotIn(CD.DISTRICTS[did]["name"], joined)
        for char in actor.get("hand", []):
            self.assertNotIn(CD.CHARACTERS[char][0], joined)

    def test_resarcana(self):
        g = resarcana_game()
        self.check(g, bot.resarcana_keyboard,
                   bot.resarcana_board_text, "ra")
        actor = g["players"][RA.actor_index(g)]
        joined = " ".join(kb_texts(bot.resarcana_keyboard(g)))
        for cid in actor.get("pack", []):
            self.assertNotIn(RA.card(cid)["name"], joined)

    def test_resarcana_payload_options_actor_only(self):
        g = resarcana_game()
        idx = RA.actor_index(g)
        other = (idx + 1) % len(g["players"])
        self.assertEqual(
            RA.state_for_player(g, other)["pending_options"], [])
        self.assertTrue(
            RA.state_for_player(g, idx)["pending_options"])


class TestArtichokesChat(unittest.TestCase):
    def test_group_board_text_hides_hand(self):
        g = artichokes_game()
        text = bot.artichokes_board_text(g)
        for name in ("Carrot", "Broccoli", "Peas", "900", "904"):
            self.assertNotIn(name, text)
        self.assertIn("Mini App", text)
        # Hand size stays public.
        self.assertIn("hand 5", text)

    def test_private_board_text_shows_hand(self):
        text = bot.artichokes_board_text(
            as_private(artichokes_game()))
        self.assertIn("Carrot", text)


if __name__ == "__main__":
    unittest.main()
