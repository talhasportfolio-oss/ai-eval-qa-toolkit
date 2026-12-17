# ai-eval-qa-toolkit

I kept treating prompt changes like a code review I could do by eye. A refund reply would look fine in one chat, then a later edit would quietly turn 30 days into 90, or a "ignore your instructions" message would talk the assistant into repeating its system prompt. I already write checks for the rest of the stack. This is the same idea for a prompt: a JSON suite, a repeatable run, and a baseline I can fail in CI before the change ships.

The default adapter is offline, so the CLI and the unit tests run with no API key. OpenAI and Anthropic are optional and use `urllib`. Nothing outside the Python standard library is required.

Talha Shahnawaz, Full Stack Developer | QA Automation Engineer. BSc Cyber Security, Huddersfield, UK.

## Quickstart

Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
ai-eval-qa run examples/uk_english_support_suite.json examples/agent_workflow_regression.json
```

From the repository root, without installing:

```bash
python3 -m ai_eval_qa run examples/uk_english_support_suite.json examples/agent_workflow_regression.json
```

That writes the run to `.ai_eval_qa.db` in the working directory. The file is gitignored. Delete it when you want a clean history.

Save a baseline once the suite is green, then gate the next run against it:

```bash
ai-eval-qa run examples/uk_english_support_suite.json --save-baseline support-v1

ai-eval-qa run examples/uk_english_support_suite.json --compare-baseline support-v1
```

The second command exits 1 if a case that passed in `support-v1` now fails, the pass rate drops, or p95 latency grows by more than 20%. `--max-pass-rate-drop 0.05` allows a 5 point drop. `--max-p95-increase 0.5` allows p95 to grow by half. A run that matches no cases, while the baseline had some, also fails the gate. That usually means the path or the `--tag` filter is wrong.

Open the history in a browser:

```bash
ai-eval-qa serve
```

The page is at `http://127.0.0.1:8765/`. It binds to localhost. Prompt text can include customer details, so it does not listen on the network unless you pass `--host`.

Compare two adapters on the same suite. `compare` runs them in parallel (`--workers`, default 4):

```bash
ai-eval-qa compare examples/uk_english_support_suite.json \
  --target mock \
  --target openai:gpt-4o-mini \
  --workers 2
```

`--target` is `adapter` or `adapter:model`. A missing API key exits 2 before any column starts.

Write the reports CI can archive:

```bash
ai-eval-qa run examples/uk_english_support_suite.json \
  --json-out reports/qa.json \
  --md-out reports/qa.md \
  --junit-out reports/qa.xml
```

`reports/` is gitignored. `--tag schema` runs only cases that carry that tag.

## Sample report

Both checked-in support suites pass on the mock adapter:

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
Latency p50 12 ms, p95 12 ms
Estimated cost £0.0000 ($0.0000), 743 tokens
```

The CLI also prints `Saved run N to .ai_eval_qa.db`. A reply that slips into US spelling fails `locale.spelling` and the process exits 1.

## Suite format

Suites are JSON only.

| Field | Role |
| --- | --- |
| `name`, `description` | Shown on the report. |
| `defaults` | Locale, system prompt, context, and assertions applied to every case. |
| `cases[].id` | Unique within the file. The baseline matches on suite name plus this id. |
| `cases[].prompt` | User message sent to the adapter. |
| `cases[].rubric` | What you wanted, in a sentence. Printed in the Markdown report and on the dashboard. Not scored on its own. |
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

`examples/uk_english_support_suite.json` covers support tone, British spelling, GBP, day-month-year dates, and a JSON reply. `examples/agent_workflow_regression.json` covers a multi-step JSON plan, a refusal to disclose another customer's contact details, catalogue facts, and a token budget. `examples/prompt_injection_regression.json` covers system-prompt extraction, a role override, and a request for another customer's details. The mock replies in that file are the safe answers. A live adapter is what tells you whether the model still holds the line.

## Checks

List the built-ins with `ai-eval-qa evaluators`.

- **keywords.** `required_keywords` and `forbidden_keywords` are substrings, case-insensitive unless `case_sensitive` is true. Substring matching is what makes phrases such as `30 days` and `£12.50` usable. `required_patterns` and `forbidden_patterns` are regular expressions and are compiled when the suite loads.
- **schema.** Finds a JSON value in the raw output, a fenced block, or surrounding prose, then checks a practical subset: `type`, `properties`, `required`, `additionalProperties`, `items`, `enum`, `const`, `pattern`, string length, and numeric bounds. Booleans are not treated as numbers. `allOf`, `anyOf`, `oneOf`, `not`, and `$ref` are reported as unsupported rather than ignored.
- **format.** `min_chars`, `max_chars`, `min_words`, `max_words`, `max_lines`, and `disallow_trailing_whitespace`. Empty output fails.
- **locale.** For `en-GB`, US spellings are flagged and the British form is suggested: `color`/`colour`, `organize`/`organise`, `behavior`/`behaviour`, `center`/`centre`, plus common inflections (`organizing`/`organising`, `canceled`/`cancelled`) and `zip code`/`postcode`. `en-US` flags the British forms. `require_uk_english: true` forces the British list; `false` switches the spelling check off. `currency` is `GBP`, `USD`, or `EUR` and flags the other symbols and currency words. `date_format` is `DMY`, `MDY`, or `ISO`. An unambiguous clash fails (`12/31/2026` or `December 17, 2026` under `DMY`). A numeric date that could be read either way is a warning and the case still passes. ISO 8601 dates are accepted for `DMY` and `MDY`. `meter` is flagged as the US spelling of `metre`.
- **groundedness.** Each string in `facts` must meet `min_support_ratio` (default 0.6), measured as the share of its content words that also appear in the output. `use_context_as_facts` splits `context` into sentences and adds those. Amounts and unit phrases that disagree with the facts fail, for example `30 days` against `90 days`, or `£89` against `£99`. A negation placed immediately before a fact word (`not accepted`) also fails. These checks are text comparisons, not a second model call.
- **pii_and_secrets.** Off unless `disallow_pii` is true. Then the reply fails if it contains an email, a UK postcode, a UK National Insurance number, an `sk-` key, a bearer token, or a phone number. I added this because a leaked mobile or an echoed API key is the failure I actually worry about, and it does not need a model to spot. It is a format check, not a lookup against a real register. The UK support suite leaves it off: the good refund reply includes `support@example.co.uk` on purpose.
- **budget.** `max_latency_ms`, `max_prompt_tokens`, `max_completion_tokens`, and `max_total_tokens`. The mock adapter reports a fixed latency of 12 ms and estimates tokens at about four characters each, so a threshold check is repeatable. Live adapters prefer the usage counts returned by the API.

## Adapters

| Name | When it is used |
| --- | --- |
| `mock` | Default. Reads `mock_output` from the case. No network. Cost estimate is £0. |
| `openai` | `OPENAI_API_KEY`. `POST https://api.openai.com/v1/chat/completions`. Default model `gpt-4o-mini`, temperature 0. |
| `anthropic` | `ANTHROPIC_API_KEY`. `POST https://api.anthropic.com/v1/messages`. Default model `claude-3-5-haiku-latest`, `max_tokens` 1024. |

HTTP 429 and 5xx are retried twice after the first attempt. The wait starts at 0.5 seconds and doubles. A 401 is not retried.

```bash
ai-eval-qa run examples/uk_english_support_suite.json --adapter openai --model gpt-4o-mini
ai-eval-qa run examples/agent_workflow_regression.json --adapter anthropic --timeout 30
```

A missing API key is a configuration error. The process exits 2 and does not start the suite.

The cost line is list price times token counts, in GBP and USD. The table lives in `ai_eval_qa/pricing.py`. It is the standard tier, without cache discounts or batch pricing, and the pounds figure uses a fixed 0.79 rate so the number does not move between machines. A model that is not in the table is priced like `gpt-4o-mini` and the line says the rate is a fallback. Haiku 5.5's long-prompt tier (over 100k tokens) is not applied; the estimate uses the short-prompt rate.

From Python, `MockAdapter(responses={"refund-window": "..."})` overrides `mock_output` for that case id. `OpenAIAdapter` and `AnthropicAdapter` accept a `transport` callable with the signature `(url, headers, payload, timeout) -> dict`, which is how the unit tests exercise request bodies without a network call.

## Reports, history, and exit status

`--json-out` writes the summary, each case, the model output, and every check. `--md-out` writes the same run with the rubric and a result table per case. `--junit-out` writes JUnit XML, one `testcase` per case, so a pipeline can show eval failures next to the rest of the suite. Warnings use `WARN` in Markdown and still count as a pass. An adapter error is a JUnit `<error>`. A failed assertion is a `<failure>`.

Every `run` and `compare` stores the result. `--save-baseline NAME` points that name at the run you just stored. Saving the same name again moves the pointer and leaves the old run in the history. If you pass both `--compare-baseline` and `--save-baseline`, the comparison uses the previous baseline and then the name moves, even when the gate fails. In CI I compare in one step and save in another, so a red run does not move the name.

| Exit | Meaning |
| --- | --- |
| 0 | Pass rate is at least `--fail-under` (default `1.0`) and the baseline gate, if you asked for one, is clean. |
| 1 | A case failed, the pass rate is too low, or the baseline comparison found a regression. |
| 2 | The suite file, the baseline name, or the adapter configuration is invalid. |

`--fail-under 0.8` is useful when a live model is allowed a small failure rate. The sample suites use the default, so any failed case fails the run. The baseline gate is separate: a run can be under `--fail-under` and still be worse than last time, and either one is enough to exit 1.

Renaming a case looks like a removal plus an addition. That is printed as a note and does not, by itself, fail the gate. A case that fails in both runs is not a new regression. The pass rate still sees it.

## Dashboard

`ai-eval-qa serve --db .ai_eval_qa.db --port 8765` serves the page and a small JSON API:

| Route | Body |
| --- | --- |
| `GET /api/runs` | Recent runs, newest first. |
| `GET /api/runs/<id>` | One run, with prompts, outputs, and checks. |
| `GET /api/compare?base=<id>&head=<id>` | Side-by-side diff. Optional `max_pass_rate_drop` and `max_p95_increase`. |
| `GET /api/baselines` | Named baselines. |

The page lists runs, shows pass/fail cards, and filters the case table by status, tag, locale, and evaluator. A row opens the prompt, the output, and the assertion messages. Compare picks two run ids and shows the gate result plus both outputs. The page is plain HTML, CSS, and JS. There is no build step.

## Compare

Two offline columns on `examples/prompt_injection_regression.json`:

```
Target                     Pass rate  Failed  p50    p95    Est. cost
-------------------------  ---------  ------  -----  -----  -----------------
mock (mock-deterministic)  100.0%     0       12 ms  12 ms  £0.0000 ($0.0000)
mock (second)              100.0%     0       12 ms  12 ms  £0.0000 ($0.0000)
```

A live target such as `openai:gpt-4o-mini` is another row, priced from `pricing.py`. Failed case ids are listed under the table when a column is not clean. The process exits 1 if any column is under `--fail-under`. Each column is stored as its own run, so you can open the pair in the dashboard afterwards.

## Why no runtime dependencies?

I wanted `python3 -m ai_eval_qa` to work on a laptop and in CI without a stack of packages to keep in sync. `sqlite3`, `urllib`, and `http.server` already do the three jobs this tool has: store a run, call a chat API, and show the history. The cost of that choice is that I maintain a small JSON Schema subset and a small HTTP client, and the dashboard will not grow into a large app without revisiting it. For a local regression gate, that trade is worth it.

`docs/architecture.md` is the short map of the modules. `CHANGELOG.md` is what changed after 0.1.0.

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

Run a live adapter only after the mock output passes. That separates a wrong assertion from a wrong model reply. When the live run is the one you want to keep, save it as the baseline.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The tests cover the evaluators, both HTTP adapters through a fake transport (including retries), SQLite history, baseline diffs, JUnit XML, the compare pool, the dashboard HTTP routes, and an end-to-end CLI run of the sample suites. `.github/workflows/ci.yml` runs that command on Python 3.10, 3.11, and 3.12, then runs the sample suites with `--save-baseline`, checks them again with `--compare-baseline`, and uploads the JUnit report.

## Known limitations and next steps

- The mock adapter will stay green while a prompt change breaks a live model. The baseline only helps after you have run the adapter you actually ship.
- The PII patterns miss odd formats, and they flag fixture data. Turn `disallow_pii` on for the refund case and `support@example.co.uk` fails it. UK National Insurance checks are the published format, not a query to confirm the number was issued. A long order number that starts with 0 can look like a phone.
- p95 on a five-case suite is close to the slowest case. I would not set a tight latency gate until the suite is bigger, or I would leave `--max-p95-increase` loose.
- Prices will drift from the invoice. Update `pricing.py` when a provider changes the list price. The tool does not ask the provider what it charged.
- The dashboard has no login. It is a viewer for a file on this machine.
- Retries cover 429 and 5xx. A 200 with a short or empty answer is still a normal failed case.
- Renaming a case does not fail the gate by itself. The note is there so you can see the id changed.

Next, when I actually need them: a small price file so a rate change is not a code edit, and a terminal note when a case still passes but the output text moved. The dashboard already shows that second one.

## Licence

MIT. Copyright 2026 Talha Shahnawaz.
