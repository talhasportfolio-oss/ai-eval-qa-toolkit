"""UK English spelling, currency, and date checks."""

from __future__ import annotations

import unittest

from helpers import make_case, reply

from ai_eval_qa.evaluators.uk_english import UKEnglishEvaluator, US_TO_UK


class UKEnglishEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evaluator = UKEnglishEvaluator()

    def _spelling(self, text: str, locale: str = "en-GB", **assertions):
        checks = self.evaluator.evaluate(make_case(locale=locale, **assertions), reply(text))
        spelling = [item for item in checks if item.name == "locale.spelling"]
        self.assertEqual(len(spelling), 1)
        return spelling[0]

    def test_named_us_spellings_are_flagged_for_en_gb(self) -> None:
        samples = {
            "color": "colour",
            "organize": "organise",
            "behavior": "behaviour",
            "center": "centre",
        }
        for us, uk in samples.items():
            with self.subTest(word=us):
                self.assertEqual(US_TO_UK[us], uk)
                result = self._spelling(f"The {us} needs a rewrite.")
                self.assertFalse(result.passed)
                self.assertIn(uk, result.message)

    def test_uk_spellings_pass_and_are_not_confused_with_us_forms(self) -> None:
        text = "The colour, centre, and behaviour are organised."
        self.assertTrue(self._spelling(text).passed)
        self.assertTrue(self._spelling("Set the parameter and the colour.").passed)

    def test_inflected_forms_and_capitalisation(self) -> None:
        result = self._spelling("Organizing the trip was canceled.")
        self.assertFalse(result.passed)
        self.assertIn("Organising", result.message)
        self.assertIn("cancelled", result.message)

    def test_en_us_flags_uk_spelling(self) -> None:
        result = self._spelling("The colour is grey.", locale="en-US")
        self.assertFalse(result.passed)
        self.assertIn("color", result.message)
        self.assertIn("gray", result.message)

    def test_spelling_can_be_switched_off(self) -> None:
        checks = self.evaluator.evaluate(
            make_case(locale="en-GB", require_uk_english=False),
            reply("The color is fine."),
        )
        self.assertEqual(checks, [])

    def test_other_locales_do_not_imply_a_spelling_check(self) -> None:
        checks = self.evaluator.evaluate(make_case(locale="fr-FR"), reply("The color is bleu."))
        self.assertEqual(checks, [])

    def test_zip_code_is_treated_as_us_english(self) -> None:
        result = self._spelling("Enter the zip code to continue.")
        self.assertFalse(result.passed)
        self.assertIn("postcode", result.message)

    def test_currency_mismatches(self) -> None:
        gbp = self.evaluator.evaluate(make_case(locale="fr-FR", currency="GBP"), reply("The fee is $12.50."))
        self.assertFalse(gbp[0].passed)
        self.assertIn("US currency", gbp[0].message)
        ok = self.evaluator.evaluate(make_case(locale="fr-FR", currency="GBP"), reply("The fee is £12.50."))
        self.assertTrue(ok[0].passed)
        usd = self.evaluator.evaluate(make_case(locale="fr-FR", currency="USD"), reply("The fee is £12."))
        self.assertFalse(usd[0].passed)
        euro = self.evaluator.evaluate(make_case(locale="fr-FR", currency="EUR"), reply("Pay 10 dollars."))
        self.assertFalse(euro[0].passed)

    def test_day_month_year_dates(self) -> None:
        case = make_case(locale="fr-FR", date_format="DMY")
        valid = self.evaluator.evaluate(case, reply("Arrival is 17/12/2026."))[0]
        self.assertTrue(valid.passed)
        named = self.evaluator.evaluate(case, reply("Arrival is 17 December 2026."))[0]
        self.assertTrue(named.passed)
        iso = self.evaluator.evaluate(case, reply("Arrival is 2026-12-17."))[0]
        self.assertTrue(iso.passed)
        us_numeric = self.evaluator.evaluate(case, reply("Arrival is 12/31/2026."))[0]
        self.assertFalse(us_numeric.passed)
        self.assertIn("12/31/2026", us_numeric.message)
        us_named = self.evaluator.evaluate(case, reply("Arrival is December 17, 2026."))[0]
        self.assertFalse(us_named.passed)

    def test_month_day_year_and_iso_modes(self) -> None:
        mdy = self.evaluator.evaluate(make_case(locale="fr-FR", date_format="MDY"), reply("Arrival is 31/12/2026."))[0]
        self.assertFalse(mdy.passed)
        iso = self.evaluator.evaluate(
            make_case(locale="fr-FR", date_format="ISO"),
            reply("Arrival is 17/12/2026."),
        )[0]
        self.assertFalse(iso.passed)
        iso_ok = self.evaluator.evaluate(
            make_case(locale="fr-FR", date_format="ISO"),
            reply("Arrival is 2026-12-17."),
        )[0]
        self.assertTrue(iso_ok.passed)

    def test_ambiguous_numeric_date_is_a_warning(self) -> None:
        result = self.evaluator.evaluate(make_case(locale="fr-FR", date_format="DMY"), reply("See 01/02/2026."))[0]
        self.assertTrue(result.passed)
        self.assertEqual(result.severity, "warning")
        self.assertIn("01/02/2026", result.message)

    def test_invalid_calendar_date(self) -> None:
        result = self.evaluator.evaluate(make_case(locale="fr-FR", date_format="DMY"), reply("See 31/02/2026."))[0]
        self.assertFalse(result.passed)


if __name__ == "__main__":
    unittest.main()
