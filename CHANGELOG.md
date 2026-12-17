# Changelog

## 0.2.0 - 2026-12-17

- Runs are stored in a local SQLite file (`.ai_eval_qa.db` unless you pass `--db`), with the pass rate, p50/p95 latency, token estimate, and every case result.
- `--save-baseline` names a run. `--compare-baseline` fails the process when a case that used to pass now fails, the pass rate drops, p95 latency grows past the threshold, or the new run matches no cases.
- `ai-eval-qa serve` opens a local page for the history, the case detail, and a side-by-side diff of two runs.
- `ai-eval-qa compare` runs one suite across several adapters at once and prints pass rate, failures, latency, and an estimated cost in GBP and USD.
- The OpenAI and Anthropic adapters retry HTTP 429 and 5xx with exponential backoff.
- `pii_and_secrets` flags emails, UK postcodes, UK National Insurance numbers, `sk-` keys, bearer tokens, and phone numbers when a case sets `disallow_pii`.
- Added `examples/prompt_injection_regression.json`.
- `--junit-out` writes JUnit XML. CI runs the gate and uploads that report.

## 0.1.0 - 2026-12-17

- JSON suites, a mock adapter, and optional OpenAI and Anthropic adapters built on `urllib`.
- Keyword, schema, format, locale, groundedness, and budget checks.
- Terminal, JSON, and Markdown reports.
