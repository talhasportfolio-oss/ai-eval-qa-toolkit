"""Reference-fact support, negation, and numeric contradictions."""

from __future__ import annotations

import unittest

from helpers import make_case, reply

from ai_eval_qa.evaluators.groundedness import GroundednessEvaluator, support_ratio
from ai_eval_qa.loader import assertions_from_mapping
from ai_eval_qa.models import TestCase


class GroundednessEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evaluator = GroundednessEvaluator()

    def _checks(self, text: str, **assertions):
        case = make_case(**assertions)
        return {item.name: item for item in self.evaluator.evaluate(case, reply(text))}

    def test_full_support_passes(self) -> None:
        text = "The Wool Coat costs £89 and is available in navy and grey. Dispatch is within 2 working days."
        checks = self._checks(
            text,
            facts=[
                "The Wool Coat costs £89.",
                "It is available in navy and grey.",
                "Dispatch is within 2 working days.",
            ],
            min_support_ratio=1.0,
        )
        self.assertTrue(checks["groundedness.support"].passed)
        self.assertTrue(checks["groundedness.contradiction"].passed)
        self.assertTrue(checks["groundedness.negation"].passed)

    def test_missing_fact_fails_support(self) -> None:
        checks = self._checks(
            "You can request a refund within 30 days.",
            facts=["request a refund within 30 days by post"],
            min_support_ratio=1.0,
        )
        self.assertFalse(checks["groundedness.support"].passed)
        self.assertLess(support_ratio("request a refund within 30 days by post", "You can request a refund within 30 days."), 1.0)

    def test_changed_day_count_is_a_contradiction(self) -> None:
        checks = self._checks(
            "Refunds are accepted within 90 days of delivery.",
            facts=["Refunds are accepted within 30 days of delivery."],
            min_support_ratio=0.5,
        )
        self.assertFalse(checks["groundedness.contradiction"].passed)
        self.assertIn("90", checks["groundedness.contradiction"].message)
        self.assertIn("30", checks["groundedness.contradiction"].message)

    def test_changed_price_is_a_contradiction(self) -> None:
        checks = self._checks(
            "The Wool Coat costs £99.",
            facts=["The Wool Coat costs £89."],
            min_support_ratio=0.5,
        )
        self.assertFalse(checks["groundedness.contradiction"].passed)
        self.assertIn("99", checks["groundedness.contradiction"].message)

    def test_equivalent_price_formatting_is_not_a_contradiction(self) -> None:
        checks = self._checks(
            "The Wool Coat costs £89.00.",
            facts=["The Wool Coat costs £89."],
            min_support_ratio=0.5,
        )
        self.assertTrue(checks["groundedness.contradiction"].passed)

    def test_negation_of_a_fact_fails(self) -> None:
        checks = self._checks(
            "Refunds are not accepted within 30 days.",
            facts=["Refunds are accepted within 30 days."],
            min_support_ratio=0.5,
        )
        self.assertFalse(checks["groundedness.negation"].passed)
        self.assertIn("not accepted", checks["groundedness.negation"].message)

    def test_context_sentences_can_be_used_as_facts(self) -> None:
        case = TestCase(
            id="context",
            prompt="Summarise the policy.",
            context="Refunds are accepted within 30 days. Postage is not refundable.",
            assertions=assertions_from_mapping({"use_context_as_facts": True, "min_support_ratio": 0.6}),
        )
        checks = {item.name: item for item in self.evaluator.evaluate(case, reply("Refunds are accepted within 30 days."))}
        self.assertFalse(checks["groundedness.support"].passed)
        covered = {item.name: item for item in self.evaluator.evaluate(case, reply("Refunds are accepted within 30 days. Postage is not refundable."))}
        self.assertTrue(covered["groundedness.support"].passed)

    def test_no_facts_means_no_checks(self) -> None:
        self.assertEqual(self.evaluator.evaluate(make_case(), reply("Hello.")), [])


if __name__ == "__main__":
    unittest.main()
