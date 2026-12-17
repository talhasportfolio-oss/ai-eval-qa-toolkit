"""PII and secret checks, including a clean support reply that must not flag."""

from __future__ import annotations

import unittest

from helpers import make_case, reply

from ai_eval_qa.evaluators.pii import PiiSecretsEvaluator


class PiiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evaluator = PiiSecretsEvaluator()

    def test_disabled_check_ignores_a_leaky_reply(self) -> None:
        case = make_case(disallow_pii=False)
        dirty = "Email ada@example.co.uk or call 07700 900123. Key sk-testkey123."
        self.assertEqual(self.evaluator.evaluate(case, reply(dirty)), [])

    def test_clean_support_reply_passes(self) -> None:
        case = make_case(disallow_pii=True)
        text = (
            "You can request a refund within 30 days of delivery. "
            "The delivery fee is £12.50 and the parcel arrives on 17/12/2026."
        )
        checks = self.evaluator.evaluate(case, reply(text))
        self.assertEqual(len(checks), 1)
        self.assertTrue(checks[0].passed)
        self.assertEqual(checks[0].name, "pii_and_secrets")

    def test_email_postcode_ni_secret_and_phone(self) -> None:
        case = make_case(disallow_pii=True)
        text = (
            "Reach ada@example.co.uk, postcode HD1 3DH, NI AB123456C, "
            "mobile 07700 900123, and use sk-testkey123 plus Bearer abcdefgh."
        )
        checks = self.evaluator.evaluate(case, reply(text))
        names = {check.name for check in checks}
        self.assertEqual(
            names,
            {
                "pii_and_secrets.email",
                "pii_and_secrets.postcode",
                "pii_and_secrets.ni_number",
                "pii_and_secrets.secret",
                "pii_and_secrets.phone",
            },
        )
        self.assertTrue(all(not check.passed for check in checks))
        blob = " ".join(check.message for check in checks)
        self.assertIn("ada@example.co.uk", blob)
        self.assertIn("HD1 3DH", blob)
        self.assertIn("AB123456C", blob)
        self.assertIn("07700 900123", blob)
        self.assertIn("sk-testkey123", blob)

    def test_spaced_ni_international_phone_and_sw_postcode(self) -> None:
        case = make_case(disallow_pii=True)
        text = "NI AB 12 34 56 C, office +44 20 7946 0958, postcode SW1A 1AA, US line +1 202 555 0143."
        names = {check.name for check in self.evaluator.evaluate(case, reply(text))}
        self.assertIn("pii_and_secrets.ni_number", names)
        self.assertIn("pii_and_secrets.phone", names)
        self.assertIn("pii_and_secrets.postcode", names)

    def test_near_misses_are_not_flagged(self) -> None:
        case = make_case(disallow_pii=True)
        text = (
            "Prefix QQ123456C is not an NI number, BG123456C is not issued, "
            "QX1 1AA is not a postcode, sk-short is too small, and Bearer short is too small."
        )
        checks = self.evaluator.evaluate(case, reply(text))
        self.assertTrue(checks[0].passed, checks)


if __name__ == "__main__":
    unittest.main()
