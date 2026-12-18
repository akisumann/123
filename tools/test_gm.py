"""Run with python3 tools/test_gm.py from the repository root."""
import unittest

import battle_roll as battle
import day_brief
import quest_board


class GMTests(unittest.TestCase):
    def test_band(self):
        band = battle.BANDS["赤牙森林"]
        for lv, expected in [(1, 5), (15, 6), (16, 7), (25, 7), (35, 7),
                             (44, 7), (45, 8), (55, 9), (75, 11)]:
            self.assertEqual(battle.adjusted_faces(7, lv, band), expected)
        self.assertEqual(battle.adjusted_faces(2, 10, (55, 65)), 1)
        self.assertEqual(battle.mob_dice(29), (3, 4))
        self.assertEqual(battle.mob_dice(25), (3, 3))

    def test_individuals(self):
        self.assertNotIn("軽口煙幕", battle.character("リゼ")[3])
        self.assertNotIn("指先抜き取り", battle.character("ロゼ")[3])
        self.assertEqual(battle.character("レナ")[1], 43)
        self.assertEqual(battle.character("ルカ")[1], 28)
        self.assertEqual(battle.character("イリス")[3]["攻撃魔法"], 5)
        self.assertEqual(battle.character("ララ")[3]["自動迎撃陣"], 4)
        with self.assertRaises(ValueError):
            battle.resolve_act("リゼ:軽口煙幕:IQ", {})

    def test_actions(self):
        line, _ = battle.resolve_act("天雷:高張力大弓:ATK", {}, (25, 35))
        self.assertIn("8d8", line)
        line, _ = battle.resolve_act("ルカ:伝令走法:SPD", {}, (50, 50))
        self.assertIn("4d3", line)

    def test_board(self):
        quests = quest_board.load_quests()
        for day in (1, 2, 7, 30):
            data = day_brief.brief(day, [])["掲示板"]
            rows = quest_board.board_of(day, quests)
            self.assertTrue(rows)
            self.assertEqual(len(rows), len(data))
            for q, item in zip(rows, data):
                self.assertEqual(item["基準額"], q["報酬"])
                self.assertEqual(item["報酬"], quest_board.payout(q, day - q["経過"]))


if __name__ == "__main__":
    unittest.main()
