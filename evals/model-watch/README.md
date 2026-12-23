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
| `corpora[]` | Enrolled corpora. `runner` is a script under `scripts/eval/` that takes `--model`, `--dry-run`, and `--output`. `baseline` is the saved result. `metrics` maps a name to a dotted JSON path that resolves in both the baseline and a new result. |
| `corpora[].prepare_fetch` | Pull request heads the corpus reads that a full-history clone lacks. The workflow fetches them before the dry run. |
| `corpora[].auto_run` | `false` opts the corpus out of automatic re-runs. |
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

## Spend

The workflow runs live only when the repository variable `MODEL_WATCH_LIVE`
is `true`. The runners pick their transport from `EVAL_PROVIDER` (repository
variable `MODEL_WATCH_EVAL_PROVIDER`); the default transport needs the secret
`ANTHROPIC_API_KEY`. Without `MODEL_WATCH_LIVE` each corpus reports NOT RUN.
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
