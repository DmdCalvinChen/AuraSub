import unittest
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.step6_generate_final_timeline import format_translation_text

class TestTranslationFormatting(unittest.TestCase):
    def test_chinese_space_replacement(self):
        self.assertEqual(
            format_translation_text("人工智能 正在 改变世界", target_lang="简体中文"),
            "人工智能，正在，改变世界"
        )
        self.assertEqual(
            format_translation_text("今天  天气 很好 ， 我们 去 公园 玩耍", target_lang="zh"),
            "今天，天气，很好，我们，去，公园，玩耍"
        )

    def test_japanese_space_replacement(self):
        self.assertEqual(
            format_translation_text("こんにちは 世界 ようこそ 日本 東京", target_lang="日本語"),
            "こんにちは、世界、ようこそ、日本、東京"
        )

    def test_mixed_english_numbers_preservation(self):
        self.assertEqual(
            format_translation_text("欢迎使用 iPhone 16 Pro 手机", target_lang="简体中文"),
            "欢迎使用 iPhone 16 Pro 手机"
        )
        self.assertEqual(
            format_translation_text("Coursera 和 热门 课程 例如 deeplearning.ai 平台", target_lang="zh"),
            "Coursera 和，热门，课程，例如 deeplearning.ai 平台"
        )

    def test_western_language_preservation(self):
        self.assertEqual(
            format_translation_text("Hello world this is a test", target_lang="en"),
            "Hello world this is a test"
        )

    def test_edge_cases(self):
        self.assertEqual(format_translation_text("", target_lang="zh"), "")
        self.assertEqual(format_translation_text(None, target_lang="zh"), None)
        self.assertEqual(format_translation_text("   ", target_lang="zh"), "")
        self.assertEqual(format_translation_text("测试，，重复标点。。", target_lang="zh"), "测试，重复标点。")

if __name__ == "__main__":
    unittest.main()
