"""FB-0302: in every game the NPC plays by itself.

Engine-level autoplay is covered per game in tests/<game>/; this file
covers the bot.py wiring: every render resolves NPC turns before
posting the board, every board_json unsticks an NPC turn on poll, and
the two games whose orchestration lives in bot.py (Flip 7) or whose
engine auto-resolution was never called (Fellowship).
"""
import os
import random
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bot
import game as G
import game_registry as GR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# game key -> substring proving its render autoplays NPCs
RENDER_AUTOPLAY = {
    "games": "flip7_autoplay_npcs(g, events)",
    "regicide": "R.autoplay_npcs(g, events)",
    "odin": "O.autoplay_npcs(g, events)",
    "leaves": "LEAVES_MODULE.autoplay_npcs(g, events)",
    "lsd": "D.autoplay_npcs(g, events)",
    "spots": "SP.autoplay_npcs(g, events)",
    "ludo": "LU.autoplay_npcs(g, events, on_step=snapshot)",
    "yahtzee": "Y.autoplay_npcs(g, events)",
    "fliptoons": "FT.autoplay_npcs(g, events)",
    "castlecombo": "CC.autoplay_npcs(g, events)",
    "tornado": "TS.autoplay_npcs(g, events)",
    "artichokes": "AT.autoplay_npcs(g, ev)",
    "fellowship": "FTR.advance(g, ev)",
    "azul": "AZ.autoplay_npcs(g, ev)",
    "toybattle": "TB.autoplay_npcs(g, ev)",
    "tokaidoduo": "TD.autoplay_npcs(g, ev)",
    "altay": "AL.autoplay_npcs(g, ev)",
    "blackflag": "BF.autoplay_npcs(g, ev)",
    "rumblenation": "RN.autoplay_npcs(g, ev)",
    "fadenfroh": "FD.autoplay_npcs(g, ev)",
    "popcorn": "PC.autoplay_npcs(g, ev)",
    "fugu": "FG.autoplay_npcs(g, ev)",
    "lodge": "LG.autoplay_npcs(g, ev)",
    "cafebaras": "CB.autoplay_npcs(g, ev)",
    "harvest": "HV.autoplay_npcs(g, ev)",
    "rivervalleyglassworks": "RV.autoplay_npcs(g, ev)",
    "knarr": "KN.autoplay_npcs(g)",
    "agentavenue": "AA.autoplay_npcs(g)",
    "catan": "CAT.autoplay_npcs(g)",
    "solstis": "SO.autoplay_npcs(g)",
    "coffeerush": "CR.autoplay_npcs(g)",
    "pointsalad": "PS.autoplay_npcs(g)",
    "forestshuffle": "FS.autoplay_npcs(g)",
    "potionexplosion": "PE.autoplay_npcs(g)",
    "thecrew": "TC.autoplay_npcs(g)",
    "biomos": "BI.autoplay_npcs(g)",
    "carnuta": "CA.autoplay_npcs(g)",
    "wanderingtowers": "WT.autoplay_npcs(g)",
    "resarcana": "RA.autoplay_npcs(g)",
    "seasaltpaper": "SS.autoplay_npcs(g)",
    "reforest": "RF.autoplay_npcs(g)",
    "harmonies": "HM.autoplay_npcs(g)",
    "parks": "PK.autoplay_npcs(g)",
    "citadelsduel": "CD.autoplay_npcs(g)",
    "finca": "FI.autoplay_npcs(g)",
    "loveletter": "LL.autoplay_npcs(g)",
    "sevenwondersduel": "SW.autoplay_npcs(g)",
    "sevenwonders": "W7.autoplay_npcs(g)",
    "pixies": "PX.autoplay_npcs(g)",
    "shallowsea": "SH.autoplay_npcs(g)",
    "everbloom": "EV.autoplay_npcs(g)",
    "rummikub": "RK.autoplay_npcs(g)",
    "tinderblox": "TIB.autoplay_npcs(g, events, on_step=snapshot)",
    "whitecastleduel": "WCD.autoplay_npcs(g)",
    "kelp": "KP.autoplay_npcs(g)",
    "pergola": "PG.autoplay_npcs(g)",
    "sintra": "SI.autoplay_npcs(g)",
}


class WiringTests(unittest.TestCase):
    def test_every_game_render_autoplays_npcs(self):
        self.assertEqual(set(RENDER_AUTOPLAY), set(GR.GAME_KEYS))
        with open(os.path.join(ROOT, "bot.py")) as fh:
            src = fh.read()
        for key, needle in RENDER_AUTOPLAY.items():
            self.assertIn(needle, src, key)
        self.assertNotIn("anyone can play for it", src)

    def test_yahtzee_npc_plays_whole_turn_by_itself(self):
        # The game Albert had just started when he reported FB-0302.
        random.seed(7)
        state = {"yahtzee": {}}
        g = bot.Y.new_game(7, 42, "Ada")
        state["yahtzee"]["7"] = g
        self.assertIsNone(bot.add_npc("yahtzee", g))
        with patch.object(bot, "send_board", return_value={"ok": False}):
            _, err = bot.yahtzee_api_move(state, 7, 42, {"action": "start"})
            self.assertIsNone(err)
            steps = 0
            while g["phase"] != "game_end" and steps < 50:
                steps += 1
                self.assertEqual(g["players"][g["current_index"]]["user_id"], 42)
                _, err = bot.yahtzee_api_move(state, 7, 42, {"action": "roll"})
                self.assertIsNone(err)
                dice = g["turn"]["dice"]
                open_cats = [k for k, _ in bot.Y.CATEGORIES
                             if g["players"][0]["scores"].get(k) is None]
                best = max(open_cats, key=lambda k: bot.Y.score_for(k, dice))
                ev, err = bot.yahtzee_api_move(
                    state, 7, 42, {"action": "score", "category": best})
                self.assertIsNone(err)
                if g["phase"] != "game_end":
                    self.assertTrue(any("NPC" in e for e in ev), ev)
        self.assertEqual(g["phase"], "game_end")

    def test_flip7_npc_plays_by_itself(self):
        for seed in range(5):
            random.seed(seed)
            state = {"games": {}}
            g = G.new_game(7, 42, "Ada")
            state["games"]["7"] = g
            self.assertIsNone(bot.add_npc("games", g))
            with patch.object(bot, "send_board", return_value={"ok": False}):
                _, err = bot.api_move(state, 7, 42, "start")
                self.assertIsNone(err)
                steps = 0
                while g["phase"] != "game_end" and steps < 500:
                    steps += 1
                    self.assertFalse(bot._flip7_npc_must_act(g),
                                     (seed, g["phase"], g["pending_action"]))
                    if g["pending_action"]:
                        target = G.eligible_targets(
                            g, g["pending_action"]["action"])[0]
                        _, err = bot.api_move(state, 7, 42, "action",
                                              target_index=target)
                    elif g["phase"] == "playing":
                        p = g["players"][g["current_index"]]
                        self.assertEqual(p["user_id"], 42)
                        act = ("stay" if G.score_player(p) >= 18
                               and (p["numbers"] or p["modifiers"]) else "hit")
                        _, err = bot.api_move(state, 7, 42, act)
                    elif g["phase"] == "dealing":
                        bot.render(g, [])
                        continue
                    else:
                        break
                    self.assertIsNone(err)
            self.assertEqual(g["phase"], "game_end", seed)


if __name__ == "__main__":
    unittest.main()
