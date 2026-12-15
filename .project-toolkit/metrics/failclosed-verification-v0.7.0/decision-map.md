# v0.7.0 fail-closed verification: decision map

Part of the v0.7.0 fail-closed verification report, `../failclosed-verification-v0.7.0.md`. This part names each final decision point and every input it reads.
Paths that start with `failclosed-verification-v0.7.0/` or `review-calibration-v0.7.0/` are relative to `.project-toolkit/metrics/`. A bare file name names a sibling part of this report or a source file elsewhere in the repository.

The path has three scripted decision points and one model layer. A user reads
the result of each one directly.

## 1. Ship driver (`/ship`)

The final decision is the terminal line of each script: `NEXT: <act>` with
exit 0, or `STOP: <reason> [detail]` with exit 1 to 4. The model then writes
`RESULT: SHIPPED`, `VALIDATED`, or `BLOCKED`. The ship skill says a STOP is
reported as `RESULT: BLOCKED`.

| Input | Read by | What blocks |
|---|---|---|
| `git status` | `check_tree` in `ship_preflight.py` | a changed file gives `CHECK: tree=FAIL` |
| exit code and stdout of the `validate_review_marker.py` child | `check_reviewed` in `ship_preflight.py` | exit 1 gives `reviewed=FAIL`; any other result that is not a named PASS gives `STOP: validator-config` or `validator-missing` |
| `--require-axis` arguments | `check_reviewed`, passed to the validator | a required axis the marker does not declare |
| `gh pr view`, then `get_pr_checks.py --required-only` | `_github_verdict` in `_ship_pipeline.py` | PASS needs exit 0, `RequiredState` `SUCCESS`, and `AllPassing` true; a failed query is `STOP: checks-query-failed` |
| tree and marker, read again before the push | `_review_gate` in `ship_pr.py` | `STOP: tree-dirty` or `STOP: head-not-reviewed` |
| security scan and test results | the model, from the ship skill text | not a script input; the skill says `NOT RUN` is not clear |

## 2. Pre-PR gate (`scripts/validation/pre_pr.py`)

The final decision is the process exit code. `run_validation` records one
typed outcome per gate in `_SEQUENCE`. `aggregate` applies `pre_pr_policy()`,
and `exit_code_for` maps the worst rejected state to the exit code.

| State | Exit code | Source |
|---|---|---|
| PASS | 0 | `TestMainExitCode` |
| FAIL | 1 | `TestMainExitCode` |
| UNKNOWN | 1 | `TestMainExitCode`; `pre_pr_policy` licenses `UNKNOWN` for no validator |
| BLOCKED | 3 | `TestMainExitCode` |
| SKIP for a gate that does not apply | 0, with the skip counted and named | `TestMainExitCode` |
| no gate ran | not 0 | `TestMainWithAnEmptySequence` |

Its inputs are the gate functions in `_SEQUENCE` and the child processes they
start. A child that a signal kills classifies as `process.signaled`
(`classify_subprocess_failure` in `subprocess_runner.py`). Pre-PR reads no
CodeQL result. Its review marker gate is advisory by design: the docstring of
`validate_review_marker` in `checks_coverage.py` says `/ship` is the gate that
blocks.

## 3. Completion gate (`run_completion_gate.py`)

The final decision is the verdict `pass`, `fail`, or `unknown`, with exit 0,
1, or 3. `_evaluate_criterion` runs each verifier command from the criteria
config, and `_settle_verdict` merges the rows.

| Input | What blocks |
|---|---|
| verifier exit code | any code that is not 0 |
| verifier stdout | output that is not a JSON object |
| measured session refusal of the forge | turns a row with exit above 1 into `unknown`, never into `pass` |
| `fail_open` per criterion | all 5 shipped criteria in `pr-review-config.yaml` set `fail_open: false` at `e5aa2497f9` (2026-12-14) |

## 4. `/review` model layer

`/review` has no script that owns its final verdict. The model runs each axis,
reads each verdict with `extract_verdict`, merges with `merge_verdicts`, and
writes the marker commit only on PASS or an acknowledged WARN. The ship driver
is the script that later reads that marker. The CodeQL pre-step
(`codeql_prestep.py`) prints a status line and sets no verdict.
