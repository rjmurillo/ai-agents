# Model watch

`registry.json` here drives `scripts/eval/model_watch.py` and the daily
`Model Release Benchmarks` workflow (issue #8325). When a pinned provider
ships a new model, the workflow plans every enrolled corpus against it and
files one issue per new model. With live re-runs on, it also runs each corpus
and diffs the headline metrics against the saved baseline.

## Registry fields

| Field | Meaning |
|---|---|
| `catalog_url` | Public model catalog to read (https only). Third-party data: ids must match `model_pattern` and a plain-id pattern before they reach an argv. |
| `providers[]` | Pinned providers. `catalog_key` is the catalog's key; `model_pattern` is the id family to watch. The pattern skips dated snapshot ids. |
| `known_models` | Ids already seen. The seed is every id in the family that the catalog listed with a release date before 2026-12-21, read 2026-12-23. |
| `corpora[]` | Enrolled corpora. `runner` is a script under `scripts/eval/` that takes `--model`, `--dry-run`, and `--output`. `baseline` is the saved result. `metrics` maps a name to a dotted JSON path. Every path must resolve to a number in the baseline, or the corpus row is FAILED. After a live re-run every path must also resolve in the new result, or the row is FAILED with `metric <path> missing in the new result` and the diff still shown. |
| `corpora[].prepare_fetch` | Pull request heads the corpus reads that a full-history clone lacks. The workflow fetches them before the dry run. |
| `corpora[].auto_run` | `false` opts the corpus out of automatic re-runs. |
| `corpora[].error_paths` | Optional. Dotted JSON paths to error counts in the runner's result. After a live re-run the values that resolve are summed; a sum above 0 makes the row FAILED with `<n> errored calls in the new result` (the diff is kept), and if none of the paths resolve the row is FAILED too. The code-review and ADR runners exit 0 unless every call errored, and they drop errored calls from the rates, so a partial failure would otherwise read as a result. Code review lists `aggregate.errors`. ADR lists `table.assisted.<role>.errors` for each of the six roles, the cells its assisted-arm headline metrics are built from. A `--smoke` run covers one role, so the other cells do not resolve and count as 0. The third-party runner exits 3 on any failed call, so it has none. Same path syntax as `metrics`. |
| `corpora[].smoke_args` | A one-entry subset for `--live --smoke`. A smoke row proves the run and diff path, not the score. |

A model with a watch issue (label `model-release-benchmark`, open or closed)
also counts as seen, so the workflow never has to commit to this file.

## Commands

```bash
python3 scripts/eval/model_watch.py auto-runs                      # list corpora and their state
python3 scripts/eval/model_watch.py auto-runs off adr-review-catch-rate
python3 scripts/eval/model_watch.py check --out-dir /tmp/mw        # detect and plan, no model call
python3 scripts/eval/model_watch.py check --model claude-opus-5-6 --live --out-dir /tmp/mw
```

`check --model` re-runs a named id even when it is known or already has an
issue, such as a model first seen while live re-runs were off. It does not
file a second issue.

## Issues and the live cap

Each model's issue is filed as soon as its corpora finish, after the issue list
is read again, so an overlapping run does not file a duplicate. A model with
any FAILED row gets no issue, so the next daily run detects it again and
retries. A model with any DEFERRED or SMOKE row is not filed either.

A model whose row FAILED is retried on every run, and the job stays red until
the cause is fixed or someone files its watch issue by hand. With live on, the
oldest such model keeps the single live slot, so a persistent live failure also
defers every newer model. Fix the cause, or run the failing id by hand with
`check --model <id> --live` and file its issue.

With live re-runs on, one run evaluates at most one detected model (oldest
release first, unknown dates last). The others report DEFERRED with the reason
"live cap of 1 model per run; the next run picks it up", and do not turn the
exit code red. `check --model` ids are not capped, and dry runs are not capped.

Time budget: one live model costs at most 330 min: 3 x (90 + 10) min of live
and dry runs (`LIVE_TIMEOUT_S`, `DRY_RUN_TIMEOUT_S`) plus 2 x 15 min of fetch
(`FETCH_TIMEOUT_S`, two corpora have `prepare_fetch`). The job timeout is 360 min. `tests/eval/test_model_watch_live.py` fails if the
workflow timeout stops covering that sum.

Child output is passed through `scripts/redact_secrets.py` before it reaches a
report, with the values of environment variables named like `*TOKEN*`,
`*KEY*`, `*SECRET*`, or `*PASSWORD*` redacted exactly. The catalog `name` field
is kept in `report.json` only; no rendered report shows it, and a catalog
`release_date` that is not `YYYY-MM-DD` reads as `unknown`.

## Spend

The workflow runs live only when the repository variable `MODEL_WATCH_LIVE`
is `true`. The runners pick their transport from `EVAL_PROVIDER` (repository
variable `MODEL_WATCH_EVAL_PROVIDER`); the default transport needs the secret
`ANTHROPIC_API_KEY`. The workflow runs a bare `python3` with no packages
installed, so only the default Anthropic transport (stdlib `urllib`, read from
`_anthropic_api.py`) works there as shipped. `anthropic-sdk` needs the
`anthropic` package, the OpenAI-compatible providers need `openai`, and the
`*-cli` providers need a signed-in CLI (`_providers.py`). Add a setup step
before using one of those. Without `MODEL_WATCH_LIVE` each corpus reports NOT RUN.
With it but with no credential, the runner fails and the corpus reports
FAILED.

A live result is comparable to its baseline only on the same transport. The
code-review baseline records `claude-cli`. The adr-review baseline records no
transport, and the third-party baseline records "not recorded". A run on
another transport is a different measurement (see `scripts/eval/README.md`,
section "Providers: the harness x billing matrix").

## Enrolled corpora

Census, 2026-12-23 at `f3b07e2ca`: every corpus under `evals/` whose runner
takes `--model` and `--dry-run` and that has a saved result.

| Corpus | Planned calls per model | Headline metrics |
|---|---|---|
| `code-review-catch-rate` | 32 | `caught_top5`, `file_only_top5` |
| `adr-review-catch-rate` | 150 | assisted union `mentioned`, `flagged`, `blocked` |
| `third-party-review-gap-heldout` | 51 | `caught`, `same_file` |
