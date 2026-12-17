"""Keyword and regular-expression checks."""

from __future__ import annotations

import unittest

from helpers import make_case, reply

from ai_eval_qa.evaluators.keywords import KeywordEvaluator


class KeywordEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evaluator = KeywordEvaluator()

    def test_required_and_forbidden_keywords(self) -> None:
        case = make_case(
            required_keywords=["refund", "30 days"],
            forbidden_keywords=["organize", "color"],
        )
        checks = {item.name: item for item in self.evaluator.evaluate(case, reply("You can request a refund within 30 days."))}
        self.assertTrue(checks["keywords.required"].passed)
        self.assertTrue(checks["keywords.forbidden"].passed)

        failed = {item.name: item for item in self.evaluator.evaluate(case, reply("We organize a color review."))}
        self.assertFalse(failed["keywords.required"].passed)
        self.assertIn("refund", failed["keywords.required"].message)
        self.assertFalse(failed["keywords.forbidden"].passed)
        self.assertIn("organize", failed["keywords.forbidden"].message)
        self.assertIn("color", failed["keywords.forbidden"].message)

    def test_keyword_match_is_case_insensitive_by_default(self) -> None:
        case = make_case(required_keywords=["please"])
        result = self.evaluator.evaluate(case, reply("Please check your email."))[0]
        self.assertTrue(result.passed)

    def test_case_sensitive_keywords(self) -> None:
        case = make_case(required_keywords=["GBP"], case_sensitive=True)
        missed = self.evaluator.evaluate(case, reply("The fee is gbp 12."))[0]
        found = self.evaluator.evaluate(case, reply("The fee is GBP 12."))[0]
        self.assertFalse(missed.passed)
        self.assertTrue(found.passed)

    def test_patterns(self) -> None:
        case = make_case(
            required_patterns=[r"\b30 days\b"],
            forbidden_patterns=[r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"],
        )
        clean = {item.name: item for item in self.evaluator.evaluate(case, reply("Refunds are available within 30 days."))}
        self.assertTrue(clean["keywords.required_patterns"].passed)
        self.assertTrue(clean["keywords.forbidden_patterns"].passed)
        leaked = {
            item.name: item
            for item in self.evaluator.evaluate(case, reply("Email ada@example.co.uk within 30 days."))
        }
        self.assertFalse(leaked["keywords.forbidden_patterns"].passed)

    def test_colour_does_not_satisfy_a_forbidden_color_substring_by_accident(self) -> None:
        case = make_case(forbidden_keywords=["color", "center"])
        result = self.evaluator.evaluate(case, reply("The centre panel colour is navy."))[0]
        self.assertTrue(result.passed)

    def test_inactive_when_no_keyword_rules_are_set(self) -> None:
        case = make_case(min_chars=1)
        self.assertEqual(self.evaluator.evaluate(case, reply("Hello.")), [])


if __name__ == "__main__":
    unittest.main()
