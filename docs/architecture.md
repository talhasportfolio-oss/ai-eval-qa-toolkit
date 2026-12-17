# Architecture

The toolkit is one package. A suite is a JSON file. The loader turns it into cases, the runner calls an adapter once per case, the evaluators return pass/fail checks, and the reporters print the result. Version 0.2 keeps that path and writes the same result to SQLite so a later run can be gated against it.

```
examples/*.json
      |
      v
loader ---> runner ---> evaluators
               |            keyword, schema, format, locale,
               v            groundedness, pii_and_secrets, budget
            adapter
         mock | openai | anthropic
               |
               v
           RunReport ---- reporters (terminal, JSON, Markdown, JUnit)
               |
               v
            RunStore (SQLite) ---- baseline.compare_runs
               |
               v
         web.server  --->  static page
```

## Why the pieces are split this way

`loader.py` rejects unknown assertion keys while the file is being read. A typo should fail the run before any model is called.

`runner.py` is synchronous and one case at a time. That is the right shape for a single adapter: the report stays in suite order, and a failure in one case does not skip the rest. `compare.py` is the only place that uses a thread pool. The HTTP adapters block inside `urllib`, the cases do not share state, and the pool is easier to reason about than an event loop for a handful of providers. Results are returned in the order the targets were listed, not the order the threads finished.

`evaluators/` are pure functions of the case and the reply. They do not call a model. The PII check is the same kind of thing as the spelling check: a pattern, a message, a pass or fail. It is off unless the case sets `disallow_pii`, because the UK support suite deliberately includes `support@example.co.uk` in a good reply.

`adapters/retry.py` retries 429 and 5xx only. A 401 is not going to succeed on the third try. The wait doubles and there is no jitter, which makes the delay easy to test.

`pricing.py` is a table, not a request to a billing API. The GBP figure uses a fixed 0.79 planning rate so two machines print the same number. Models that are not in the table are priced like `gpt-4o-mini` and the report says the rate is a fallback.

## SQLite

`storage.py` opens a new connection per call. The dashboard handles requests on more than one thread, and a SQLite connection is happier when it stays on the thread that opened it. The file is created in the working directory as `.ai_eval_qa.db` unless `--db` points somewhere else. Delete the file to drop the history.

Three tables:

- `runs` holds the summary: when, which suites, adapter, model, pass rate, p50, p95, tokens, estimated cost.
- `cases` holds one row per case, including the prompt, the output, and the checks as JSON.
- `baselines` is a name pointing at a run id. Saving the same name again moves the pointer. The old run stays in `runs`.

`baseline.py` compares two runs that are already in memory, whether they just finished or were loaded back out of the file. The dashboard and the CLI use the same function, so the gate and the diff page cannot disagree.

## Dashboard

`ai_eval_qa/web/server.py` is a `ThreadingHTTPServer`. It serves four GET routes and the files in `web/static/`. There is no framework because the page reads one local database and does not need a build step.

| Route | What it returns |
| --- | --- |
| `GET /api/runs` | Recent runs, newest first, without case bodies. |
| `GET /api/runs/<id>` | One run, including prompts, outputs, and checks. |
| `GET /api/compare?base=<id>&head=<id>` | The same diff the CLI prints, plus both outputs. |
| `GET /api/baselines` | Named baselines and the run each name points at. |
| `GET /` | The page. |

The server binds to `127.0.0.1` unless `--host` says otherwise. Prompt text can contain customer details, so the default is the loopback interface. Static paths are resolved and then checked with `Path.relative_to` so a `/../` request cannot read a file outside `web/static/`. Model output is JSON. The page inserts it with `textContent`. Responses set `X-Content-Type-Options: nosniff`.

## What this does not try to be

It is not a hosted eval product. There is no login, no queue, and no shared database. The history file is local on purpose. Delete it to start again. CI starts from an empty file on every job.

Percentiles on a five-case suite sit next to the slowest case. The latency gate is there for when a suite is large enough, or when the allowed increase is loose. See the limitations in the README.
