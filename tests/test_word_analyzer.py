"""Лёгкие автотесты эвристического анализатора сложности слов.

Тесты не требуют сети, базы данных и внешних ИИ-сервисов: проверяется
детерминированная логика word_analyzer.py.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
deps = ROOT / ".deps"
if deps.is_dir():
    sys.path.insert(0, str(deps))

from word_analyzer import WordComplexityAnalyzer  # noqa: E402


class WordAnalyzerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.analyzer = WordComplexityAnalyzer()

    def test_difficulty_in_range(self) -> None:
        for word in ["cat", "table", "international", "responsibility", "go"]:
            result = self.analyzer.analyze_word(word)
            self.assertGreaterEqual(result["difficulty"], 1)
            self.assertLessEqual(result["difficulty"], 10)
            self.assertGreaterEqual(result["frequency"], 1)
            self.assertLessEqual(result["frequency"], 10)

    def test_complex_word_harder_than_simple(self) -> None:
        simple = self.analyzer.analyze_word("cat", user_level=3)["difficulty"]
        complex_ = self.analyzer.analyze_word("internationalization", user_level=3)["difficulty"]
        self.assertGreater(complex_, simple)

    def test_extract_words_dedup_and_filter(self) -> None:
        text = "The cat sat on the cat. A BIG dog ran!"
        words = self.analyzer.extract_words_from_text(text)
        # дубликаты убраны, порядок первого появления сохранён
        self.assertEqual(words.count("cat"), 1)
        # слишком короткие (<3) и неалфавитные отсеяны
        self.assertNotIn("a", words)
        self.assertTrue(all(len(w) >= 3 for w in words))

    def test_analyze_text_limit_and_skip_common(self) -> None:
        text = "the and for development optimization configuration environment " * 3
        result = self.analyzer.analyze_text(text, user_level=2, max_words=5)
        self.assertLessEqual(len(result), 5)
        chosen = {item["word"] for item in result}
        # частотные служебные слова не попадают в выборку
        self.assertNotIn("the", chosen)
        self.assertNotIn("and", chosen)


if __name__ == "__main__":
    unittest.main()
