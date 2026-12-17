"""JSON extraction and schema validation."""

from __future__ import annotations

import unittest

from helpers import make_case, reply

from ai_eval_qa.evaluators.schema import SchemaEvaluator, extract_json, validate_instance


class SchemaEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.evaluator = SchemaEvaluator()
        self.schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["summary", "next_step"],
            "properties": {
                "summary": {"type": "string", "minLength": 10},
                "next_step": {"type": "string", "pattern": "^[A-Z]"},
            },
        }

    def test_object_matches_schema(self) -> None:
        text = '{"summary": "Billed twice in December.", "next_step": "Email the customer."}'
        result = self.evaluator.evaluate(make_case(json_schema=self.schema), reply(text))[0]
        self.assertTrue(result.passed)

    def test_fenced_and_embedded_json(self) -> None:
        fenced = 'Result:\n```json\n{"summary": "Billed twice in December.", "next_step": "Email the customer."}\n```'
        embedded = 'Done. {"summary": "Billed twice in December.", "next_step": "Email the customer."} Thanks.'
        for text in (fenced, embedded):
            with self.subTest(text=text[:12]):
                result = self.evaluator.evaluate(make_case(json_schema=self.schema), reply(text))[0]
                self.assertTrue(result.passed)

    def test_missing_required_and_additional_property(self) -> None:
        text = '{"summary": "Billed twice in December.", "extra": 1}'
        result = self.evaluator.evaluate(make_case(json_schema=self.schema), reply(text))[0]
        self.assertFalse(result.passed)
        self.assertIn("next_step", result.message)
        self.assertIn("extra", result.message)

    def test_boolean_is_not_an_integer(self) -> None:
        schema = {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}
        result = self.evaluator.evaluate(make_case(json_schema=schema), reply('{"id": true}'))[0]
        self.assertFalse(result.passed)
        self.assertIn("integer", result.message)

    def test_enum_min_items_and_pattern(self) -> None:
        schema = {
            "type": "object",
            "required": ["steps"],
            "properties": {
                "steps": {
                    "type": "array",
                    "minItems": 2,
                    "items": {
                        "type": "object",
                        "required": ["action"],
                        "properties": {"action": {"type": "string", "enum": ["confirm", "wait"]}},
                    },
                }
            },
        }
        short = self.evaluator.evaluate(make_case(json_schema=schema), reply('{"steps": [{"action": "confirm"}]}'))[0]
        self.assertFalse(short.passed)
        self.assertIn("minItems", short.message)
        bad_enum = self.evaluator.evaluate(
            make_case(json_schema=schema),
            reply('{"steps": [{"action": "confirm"}, {"action": "drop"}]}'),
        )[0]
        self.assertFalse(bad_enum.passed)
        self.assertIn("confirm", bad_enum.message)

    def test_missing_json_and_unsupported_keyword(self) -> None:
        missing = self.evaluator.evaluate(make_case(json_schema=self.schema), reply("No object here."))[0]
        self.assertFalse(missing.passed)
        self.assertIn("No JSON", missing.message)
        errors = validate_instance({"a": 1}, {"allOf": []})
        self.assertTrue(any("allOf" in error for error in errors))

    def test_extract_json_rejects_empty_output(self) -> None:
        with self.assertRaises(ValueError):
            extract_json("   ")

    def test_number_bounds(self) -> None:
        errors = validate_instance(1, {"type": "number", "minimum": 2, "exclusiveMaximum": 1})
        self.assertGreaterEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
