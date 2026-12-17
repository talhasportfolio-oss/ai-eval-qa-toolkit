"""Latency and token budget checks."""

from __future__ import annotations

import unittest

from helpers import make_case, reply

from ai_eval_qa.adapters.base import estimate_tokens
from ai_eval_qa.evaluators.budget import BudgetEvaluator


class BudgetEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evaluator = BudgetEvaluator()

    def test_within_budget(self) -> None:
        case = make_case(max_latency_ms=1000, max_prompt_tokens=20, max_completion_tokens=20, max_total_tokens=40)
        checks = self.evaluator.evaluate(case, reply("Short reply.", latency_ms=12, prompt_tokens=8, completion_tokens=4))
        self.assertTrue(all(item.passed for item in checks))
        self.assertEqual({item.name for item in checks}, {"budget.latency", "budget.prompt_tokens", "budget.completion_tokens", "budget.total_tokens"})

    def test_over_budget(self) -> None:
        case = make_case(max_latency_ms=10, max_completion_tokens=2, max_total_tokens=5)
        checks = {item.name: item for item in self.evaluator.evaluate(case, reply("Too slow.", latency_ms=40, prompt_tokens=4, completion_tokens=9))}
        self.assertFalse(checks["budget.latency"].passed)
        self.assertFalse(checks["budget.completion_tokens"].passed)
        self.assertFalse(checks["budget.total_tokens"].passed)
        self.assertIn("40.0", checks["budget.latency"].message)

    def test_estimate_tokens(self) -> None:
        self.assertEqual(estimate_tokens(""), 0)
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertEqual(estimate_tokens("abcde"), 2)


if __name__ == "__main__":
    unittest.main()
