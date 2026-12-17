"""Length, line, and whitespace checks."""

from __future__ import annotations

import unittest

from helpers import make_case, reply

from ai_eval_qa.evaluators.formatting import FormattingEvaluator


class FormattingEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evaluator = FormattingEvaluator()

    def test_length_and_word_bounds(self) -> None:
        case = make_case(min_chars=5, max_chars=20, min_words=2, max_words=4)
        good = {item.name: item for item in self.evaluator.evaluate(case, reply("Hello there."))}
        self.assertTrue(good["format.length"].passed)
        self.assertTrue(good["format.words"].passed)
        short = {item.name: item for item in self.evaluator.evaluate(case, reply("Hi"))}
        self.assertFalse(short["format.length"].passed)
        self.assertFalse(short["format.words"].passed)
        long_text = "one two three four five six seven"
        long = {item.name: item for item in self.evaluator.evaluate(case, reply(long_text))}
        self.assertFalse(long["format.length"].passed)
        self.assertFalse(long["format.words"].passed)

    def test_line_count_and_trailing_whitespace(self) -> None:
        case = make_case(max_lines=1, disallow_trailing_whitespace=True)
        self.assertTrue(self.evaluator.evaluate(case, reply("One line."))[0].passed)
        lines = {item.name: item for item in self.evaluator.evaluate(case, reply("One\nTwo"))}
        self.assertFalse(lines["format.lines"].passed)
        spaces = {item.name: item for item in self.evaluator.evaluate(case, reply("Hello \n"))}
        self.assertFalse(spaces["format.trailing_whitespace"].passed)
        self.assertIn("1", spaces["format.trailing_whitespace"].message)

    def test_empty_output_fails(self) -> None:
        result = self.evaluator.evaluate(make_case(), reply("  \n"))[0]
        self.assertEqual(result.name, "output.non_empty")
        self.assertFalse(result.passed)


if __name__ == "__main__":
    unittest.main()
