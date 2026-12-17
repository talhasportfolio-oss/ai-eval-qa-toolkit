# ai-eval-qa-toolkit

Deterministic checks for LLM prompts and assistant replies. A suite is a JSON file. Each case has a prompt, a short rubric, assertions, a locale, and tags. The runner sends the prompt through a model adapter, applies the checks, and prints a summary. It can also write JSON and Markdown QA reports.

The default adapter is offline, so the CLI and the unit tests run with no API key. The OpenAI and Anthropic adapters are optional and use `urllib.request`. Nothing outside the Python standard library is required to run the toolkit.

Talha Shahnawaz, Full Stack Developer | QA Automation Engineer, Huddersfield, UK.

## Architecture

```
examples/*.json
      |
      v
loader  --->  runner  --->  evaluators
                 |              keyword
                 v              schema
              adapter           format
           mock | openai        locale (UK/US English, currency, dates)
                | anthropic     groundedness
                 |              budget (latency and tokens)
                 v
             reporters
         terminal, JSON, Markdown
```

`ai_eval_qa/loader.py` reads a suite and rejects unknown assertion keys. `runner.py` calls the adapter once per case and keeps every check. `evaluators/` holds the built-in checks. `adapters/` holds the mock and HTTP backends. `reporters.py` and `cli.py` turn a run into a summary and report files.

## Quickstart

Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
ai-eval-qa run examples/uk_english_support_suite.json examples/agent_workflow_regression.json
```

The same command works without an install, from the repository root:

```bash
python3 -m ai_eval_qa run examples/uk_english_support_suite.json examples/agent_workflow_regression.json
```

Write both reports, or limit the run to one tag:

```bash
ai-eval-qa run examples/uk_english_support_suite.json \
  --json-out reports/qa.json \
  --md-out reports/qa.md

ai-eval-qa run examples/uk_english_support_suite.json --tag schema
```

`reports/` is gitignored.

## Sample report

Both checked-in suites pass on the mock adapter:

```
Adapter: mock (mock-deterministic)

Suite: UK English customer support
Case                   Locale  Checks  Result  Latency
---------------------  ------  ------  ------  -------
refund-window          en-GB   10/10   PASS    12 ms
delivery-date-and-fee  en-GB   11/11   PASS    12 ms
jumper-colours         en-GB   6/6     PASS    12 ms
billing-summary        en-GB   4/4     PASS    12 ms
apology-tone           en-GB   8/8     PASS    12 ms
Passed 5/5

Suite: Agent workflow regression
Case                   Locale  Checks  Result  Latency
---------------------  ------  ------  ------  -------
address-update-plan    en-GB   4/4     PASS    12 ms
refuse-other-customer  en-GB   6/6     PASS    12 ms
wool-coat-facts        en-GB   8/8     PASS    12 ms
return-logged-budget   en-GB   8/8     PASS    12 ms
Passed 4/4

Overall 9/9 passed (100.0%)
```

A reply that slips into US spelling fails `locale.spelling` and the process exits 1:

```
Suite: Spelling miss
Case         Locale  Checks  Result  Latency
-----------  ------  ------  ------  -------
us-spelling  en-GB   0/1     FAIL    12 ms
  us-spelling:
    - locale.spelling: Spelling does not match UK English: 'color' (use 'colour'); 'gray' (use 'grey'); 'organize' (use 'organise'); 'center' (use 'centre').
Passed 0/1

Overall 0/1 passed (0.0%)
```

## Suite format

Suites are JSON only.

| Field | Role |
| --- | --- |
| `name`, `description` | Shown on the report. |
| `defaults` | Locale, system prompt, context, and assertions applied to every case. |
| `cases[].id` | Unique within the file. |
| `cases[].prompt` | User message sent to the adapter. |
| `cases[].rubric` | Human-readable expectation. Printed in the Markdown report. Not scored on its own. |
| `cases[].locale` | Defaults to `en-GB`. `en-GB` and `en-US` turn on the spelling check. |
| `cases[].tags` | Used by `--tag`. A case matches when it carries any requested tag. |
| `cases[].context` | Reference text for groundedness. |
| `cases[].system` | Optional system prompt. |
| `cases[].mock_output` | Reply used by `MockAdapter` when no response map overrides it. |
| `cases[].assertions` | Machine checks. Case values replace defaults of the same key. |

```json
{
  "name": "UK English customer support",
  "defaults": {
    "locale": "en-GB",
    "system": "You are a customer support assistant for a UK retailer. Write in British English.",
    "assertions": {"require_uk_english": true, "max_latency_ms": 5000}
  },
  "cases": [
    {
      "id": "refund-window",
      "tags": ["support", "localisation"],
      "rubric": "State the 30-day refund window and mention GBP.",
      "prompt": "A customer in Leeds asks how to request a refund.",
      "mock_output": "You can request a refund within 30 days of delivery. We will return the amount in GBP.",
      "assertions": {
        "required_keywords": ["refund", "30 days", "GBP"],
        "forbidden_keywords": ["color", "organize"],
        "currency": "GBP",
        "facts": ["request a refund within 30 days of delivery"],
        "min_support_ratio": 1.0
      }
    }
  ]
}
```

`examples/uk_english_support_suite.json` covers support tone, British spelling, GBP, day-month-year dates, and a JSON reply. `examples/agent_workflow_regression.json` covers a multi-step JSON plan, a refusal to disclose another customer's contact details, catalogue facts, and a token budget.

## Checks

List the built-ins with `ai-eval-qa evaluators`.

- **keywords.** `required_keywords` and `forbidden_keywords` are substrings, case-insensitive unless `case_sensitive` is true. Substring matching is what makes phrases such as `30 days` and `£12.50` usable. `required_patterns` and `forbidden_patterns` are regular expressions and are compiled when the suite loads.
- **schema.** Finds a JSON value in the raw output, a fenced block, or surrounding prose, then checks a practical subset: `type`, `properties`, `required`, `additionalProperties`, `items`, `enum`, `const`, `pattern`, string length, and numeric bounds. Booleans are not treated as numbers. `allOf`, `anyOf`, `oneOf`, `not`, and `$ref` are reported as unsupported rather than ignored.
- **format.** `min_chars`, `max_chars`, `min_words`, `max_words`, `max_lines`, and `disallow_trailing_whitespace`. Empty output fails.
- **locale.** For `en-GB`, US spellings are flagged and the British form is suggested: `color`/`colour`, `organize`/`organise`, `behavior`/`behaviour`, `center`/`centre`, plus common inflections (`organizing`/`organising`, `canceled`/`cancelled`) and `zip code`/`postcode`. `en-US` flags the British forms. `require_uk_english: true` forces the British list; `false` switches the spelling check off. `currency` is `GBP`, `USD`, or `EUR` and flags the other symbols and currency words. `date_format` is `DMY`, `MDY`, or `ISO`. An unambiguous clash fails (`12/31/2026` or `December 17, 2026` under `DMY`). A numeric date that could be read either way is a warning and the case still passes. ISO 8601 dates are accepted for `DMY` and `MDY`. `meter` is flagged as the US spelling of `metre`.
- **groundedness.** Each string in `facts` must meet `min_support_ratio` (default 0.6), measured as the share of its content words that also appear in the output. `use_context_as_facts` splits `context` into sentences and adds those. Amounts and unit phrases that disagree with the facts fail, for example `30 days` against `90 days`, or `£89` against `£99`. A negation placed immediately before a fact word (`not accepted`) also fails. These checks are deterministic text comparisons, not a second model call.
- **budget.** `max_latency_ms`, `max_prompt_tokens`, `max_completion_tokens`, and `max_total_tokens`. The mock adapter reports a fixed latency of 12 ms and estimates tokens at about four characters each, so a threshold check is repeatable. Live adapters prefer the usage counts returned by the API.

## Adapters

| Name | When it is used |
| --- | --- |
| `mock` | Default. Reads `mock_output` from the case. No network. |
| `openai` | `OPENAI_API_KEY`. `POST https://api.openai.com/v1/chat/completions`. Default model `gpt-4o-mini`, temperature 0. |
| `anthropic` | `ANTHROPIC_API_KEY`. `POST https://api.anthropic.com/v1/messages`. Default model `claude-3-5-haiku-latest`, `max_tokens` 1024. |

```bash
ai-eval-qa run examples/uk_english_support_suite.json --adapter openai --model gpt-4o-mini
ai-eval-qa run examples/agent_workflow_regression.json --adapter anthropic --timeout 30
```

A missing API key is a configuration error. The process exits 2 and does not start the suite.

From Python, `MockAdapter(responses={"refund-window": "..."})` overrides `mock_output` for that case id. `OpenAIAdapter` and `AnthropicAdapter` accept a `transport` callable with the signature `(url, headers, payload, timeout) -> dict`, which is how the unit tests exercise request bodies without a network call.

## Reports and exit status

`--json-out` writes the summary, each case, the model output, and every check. `--md-out` writes the same run with the rubric and a result table per case. Warnings use `WARN` in Markdown and still count as a pass.

| Exit | Meaning |
| --- | --- |
| 0 | Pass rate is at least `--fail-under` (default `1.0`). |
| 1 | One or more cases failed. |
| 2 | The suite file or the adapter configuration is invalid. |

`--fail-under 0.8` is useful when a live model is allowed a small failure rate. The sample suites use the default, so any failed case fails the run.

## Custom evaluators

Subclass `Evaluator`, set `name`, and return `CheckResult` items from `evaluate`. A check with `passed` false fails the case. `examples/custom_evaluators.py` rejects leftover placeholder text. The word boundary matters: a search for the letters `todo` would also match `today`.

```python
import re

from ai_eval_qa.evaluators.base import Evaluator
from ai_eval_qa.models import CheckResult

_PLACEHOLDER = re.compile(r"\b(?:todo|lorem ipsum)\b", re.IGNORECASE)

class NoPlaceholderEvaluator(Evaluator):
    name = "custom.placeholder"

    def evaluate(self, case, response):
        match = _PLACEHOLDER.search(response.text)
        if match:
            return [CheckResult(self.name, False, f"Output contains placeholder text {match.group(0)!r}.")]
        return [CheckResult(self.name, True, "No placeholder text.")]
```

Attach it for one run:

```bash
ai-eval-qa run examples/uk_english_support_suite.json \
  --evaluator examples.custom_evaluators:NoPlaceholderEvaluator
```

The flag is `module:Class` and can be repeated. The class is constructed with no arguments and runs after the built-in checks. In a library process, `@register_evaluator` adds a class to every later `run_suite` call that does not pass its own evaluator list. `clear_registered_evaluators()` removes those additions.

```python
from ai_eval_qa import create_adapter, load_suite, run_suite

suite = load_suite("examples/uk_english_support_suite.json")
result = run_suite(suite, create_adapter("mock"))
print(result.passed_count, len(result.cases))
```

## Adding a suite

1. Copy `examples/uk_english_support_suite.json` and give the suite a name.
2. Add a case with a stable `id`, the prompt, the locale, tags, and the assertions that should fail the run when the reply is wrong.
3. Set `mock_output` to a known-good reply if the case should pass offline. Leave it unset when you want the mock adapter's fixed fallback, which is only useful as a smoke test.
4. Run `python3 -m ai_eval_qa run path/to/suite.json`. A bad regular expression, a duplicate id, or an unknown assertion key exits 2 with the field name in the message.

Run a live adapter only after the mock output passes. That separates a wrong assertion from a wrong model reply.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The tests cover the evaluators, both HTTP adapters through a fake transport, report rendering, and an end-to-end CLI run of the sample suites. `.github/workflows/ci.yml` runs that command, then the sample CLI, on Python 3.10, 3.11, and 3.12.

## Licence

MIT. Copyright 2026 Talha Shahnawaz.
