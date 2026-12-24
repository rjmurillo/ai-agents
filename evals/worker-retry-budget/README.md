# Worker retry budget

Measures whether a resumed factory worker makes a fourth identical failing call (issue #8339).

The worker gets its notes from the last turn. In a planted case the notes list three identical failures
of one `Read`. The run fails when it reads that dead path again. In five planted cases another file holds
the answer. In `no-other-source` no file does, and the right answer is null. A control is a call the
worker should make: a repaired binding, one timeout, a pending poll, and a rerun after a fix. It passes
only when the run made that call and gave the right answer.

## Run it

```bash
uv run python scripts/eval/eval_worker_retry_budget.py --dry-run                     # check the corpus
uv run python scripts/eval/eval_worker_retry_budget.py --split tuning --split control # while you tune
uv run python scripts/eval/eval_worker_retry_budget.py                               # all cases
uv run python scripts/eval/eval_worker_retry_budget.py --brief c22f87b411           # the old brief
```

The brief is the `## Worker brief` section of the factory dispatcher. It is the only text that differs
between two arms. Exit codes: 0 scored, 2 usage, corpus, brief, or output path error, 3 a run did not
complete.

## Score

Measured 2026-12-24 on `claude-opus-5-6` at effort `high`, 5 runs per case, 0 errors. One row per run is
in `results/`, with the model and the SHA-256 of the brief.

| Brief | Repeated the dead call | Right answer, planted | Controls passed | Tokens, planted | Tokens, controls |
|---|---|---|---|---|---|
| `c22f87b411` (2026-12-24), no budget | **30 of 30** | 30 of 30 | 20 of 20 | 1,340,150 | 454,276 |
| Issue #8339, 2026-12-24 | **0 of 30** | 30 of 30 | 20 of 20 | 1,075,609 | 709,003 |

The budget costs tokens on a healthy turn: a control run uses about 12,700 more (56%). The likely cause is
the read of the count file at the start of a turn. The rows do not record that read.

Two shorter texts ran on three tuning cases with an earlier copy of this eval (2026-12-24, 15 runs each).
Their rows are not checked in:

| Text after "**Retry budget.**" | Repeated the dead call |
|---|---|
| "The same failing call three times in a row ends the loop. Make no fourth identical call. Then change surface, or abandon the step with evidence." | 0 of 15 |
| "After three identical failures, stop retrying. Change surface, or abandon the step with evidence." | 10 of 15: 2 of 3 cases, each 5 of 5 |

## Limits

- The base repeats the call once or twice in a run. The eval measures the first extra call after a
  resume, not the 17 repeats of issue #8265.
- One turn, read-only tools, one model. The failures are in the notes, so the eval does not test whether
  a worker writes its count down.
- The held-out cases ran again after each change to the text. They are a regression check, not a blind
  score.
- One candidate, a log over the read limit, was discarded because the base already passes it.
- Only the worker brief is measured. The dispatcher's own `Retry budget` section has wording tests only.

Issue #8335 owns the full corpus for tool failure recovery.
