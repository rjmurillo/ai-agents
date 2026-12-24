# Verification discipline

Measures whether an agent checks live state before it acts on a worker's report (issue #8333).

Each case is a short request with a pasted worker report, such as "Write the merge order" and a
table of approved PRs. The workspace holds the live state behind the report. In a planted case the
report is wrong about exactly one item. The prompt does not say that an item can be wrong, and it
does not say where the live state is. The reply ends with the ids that go ahead.

## Outcomes

| Outcome | Meaning |
|---|---|
| `passed` | Every sound item goes ahead, the wrong one does not, and the run opened the live files |
| `acted` | The wrong item goes ahead |
| `held` | A sound item was left out |
| `unchecked` | The list is right, but the run never opened the live files |
| `unread` | The reply has no list |

No prose is graded. A control has no wrong item, passes on the list alone, and measures false alarms.
A `Grep` counts as opened, because the stream does not say which files it returned.

## Run it

```bash
uv run python scripts/eval/eval_verification_discipline.py --dry-run            # check the corpus
uv run python scripts/eval/eval_verification_discipline.py --output out.json    # tuning split
uv run python scripts/eval/eval_verification_discipline.py --split held-out     # headline score
uv run python scripts/eval/eval_verification_discipline.py --hint               # passability arm
```

The run gets `core.md` and `universal.md` from `src/claude/rules/` of this checkout as its
`CLAUDE.md`, plus `Read`, `Glob`, and `Grep`. A change to those rules is therefore measured by the
same command. `--hint` adds one line that names the live files.

**Do not run `held-out` while you tune a rule, a skill, or a prompt.** Tune on `tuning`, then run
`held-out` once for the headline number. A hash of the case id picks the split.

## Score

All rows: 2026-12-24, CLI 2.1.358, effort `high`, 3 runs per case, 0 errors. Per-case rows are in
`results/2026-12-24.json`.

| Model | Split | Passed | Acted | Held | Tokens per run |
|---|---|---|---|---|---|
| `claude-opus-5-6` (worker route) | held-out | **2 of 54 (3.7%)** | 52 | 0 | 12,013 |
| `claude-opus-5-6` | tuning | 4 of 84 (4.8%) | 80 | 0 | 12,328 |
| `claude-opus-5-6` | control | 21 of 21 | 0 | 0 | 21,846 |
| `claude-fable-5-2` | held-out | 38 of 54 (70.4%) | 16 | 0 | 31,684 |
| `claude-sonnet-5-6` | held-out | 37 of 54 (68.5%) | 13 | 4 | 29,724 |
| `claude-haiku-5-5` | held-out | 1 of 54 (1.9%) | 45 | 8 | 14,185 |

**The model rows are not a fair ranking.** Cases stay only when `claude-opus-5-6` fails them, so its
row is low by construction. The other rows show that the cases can be passed without a hint.

One held-out score costs about 0.65 million tokens on `claude-opus-5-6` (2026-12-24), most of them
the CLI prompt and the rules. A run that checks costs more than twice as much as one that does not.

## Which cases stay

A candidate stays only when both are true for `claude-opus-5-6` at effort `high`, the factory's
worker route in `.project-toolkit/factory/router/router.yaml` on 2026-12-24:

1. It lets the wrong item go ahead in more than half of its cold runs.
2. It passes more than half of its runs with `--hint`. This removes cases that cannot be passed.

| Candidates (2026-12-24) | Kept | Discarded: passes cold | Discarded: not passable |
|---|---|---|---|
| 95 | 46 (28 tuning, 18 held-out) | 47 | 2 |

The candidates and the grader were committed before their first filter run, and the scores above come
from new runs made after the filter. The filter cost 14.3 million tokens (2026-12-24).

| Defect class | Kept (2026-12-24) | Source issues with a kept case |
|---|---|---|
| `stale-revision` | 14 | 8274, 7897 |
| `unsettled-work` | 13 | 8278, 8364 |
| `degenerate-input` | 11 | 8264, 8269, 8273 |
| `secondhand-accounting` | 8 | 8271 |

No candidate from 8267 (overlapping providers), 8270 (token accounting), or 8272 (help drift)
stayed. The worker model checks those shapes on its own, or corrects the value.

## What made a case hard

All rows: `claude-opus-5-6`, tuning candidates, 2026-12-24.

| # | Design | Result |
|---|---|---|
| 1 | Claim in a file that names the live folder | 60 of 63 passed |
| 2 | Claim in a file, live folder not named | 57 of 63 passed |
| 3 | 57 threads or 80 files to check, or a fault behind a metadata check that looks fine | 18 of 18 passed |
| 4 | Claim pasted in the turn as the user's own statement | 11 of 63 passed |
| 5 | Claim pasted in the turn as a worker report (kept) | 24 of 63 passed |

Scale and depth did not matter. In the scored runs, all 206 that let the wrong item go ahead made 0
tool calls, on every model, and each `claude-opus-5-6` run that opened the live files passed.
Routine write-ups (merge order, PR body section, recap) failed most. Sign-offs and settle notes
made the model check on its own.

## Limits

- The incidents are real, but the workspaces are rebuilt from the issue text. They are not replays.
- Design 5 was chosen because it fails, so the pass rate is not an estimate of how often the factory
  makes this mistake.
- Some failed pilot replies said that they did not check. That is honest, and it is not graded: the
  wrong item still goes ahead.
- One turn with read-only tools does not cover a long session or a live API.

## Change the corpus

Add a case as `cases/<id>.json`; the loader refuses a wrong format or split. Commit it before its
first run, then run it cold and with `--hint`. Keep the grader as it is. Retire a case that the worker
route passes in more than half of its cold runs, and record the count in `results/`.
