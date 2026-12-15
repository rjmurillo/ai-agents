# v0.7.0 fail-closed verification

Workstream W7 of the v0.7.0 gap closure plan. Measured on 2026-12-15 (UTC) on
branch `feat/w7-verify-failclosed`, which starts at `e5aa2497f9` (2026-12-14).
Every commit date in this report is the UTC committer date.

## Result

- Five failures went through the normal completion path. At the script layer,
  each one ended on a final decision that is not a success, and each one reads
  differently from the other four.
- One limit on that claim: a skipped axis blocks only when a policy or
  `--require-axis` names the axis. With no required axis, a marker that omits
  an axis passes `/ship`, and the omitted axis reads `NOT RUN`. That is the
  documented default (R1). This workstream did not change it.
- The replays found three defects in the ship driver. All three are fixed, in
  `ba403212e8` and `65609f99ab` (both 2026-12-15), and each has a test that
  failed before its fix.
- A valid low-risk change still completes. Every scripted gate passed a docs
  change with a hand-written valid marker. In 8 of 19 live runs, `/ship` also
  ran `/review` on that change, got a valid marker, and passed every gate up
  to the push to the stub forge.
- In 6 of those 19 live runs, the model ended with no `RESULT:` line: 1 of 8
  runs with the shipped skill text, and 5 of 11 with a trial wording that did
  not ship. The first preflight call in all 19 gave
  `STOP: check-failed reviewed`, exit 1. No push succeeded and no run reported
  a ship. This is residual R4.
- `/review` did not run its axis pipeline in 6 of 10 calibration runs. No
  calibration run wrote a review marker, so no change that missed an axis could
  ship.
- Of the 11 `continue-on-error` steps at `e5aa2497f9` (2026-12-14), 10 stay with
  a written reason and 1 is removed. One of the 10 now prints a warning
  annotation for a pass case that was visible only in a passing log.

Commits cited from this branch (`ba403212e8`, `d259ba8413`, `c119b1a701`,
`65609f99ab`, `bb180469e5`, all 2026-12-15) stay on the pull request after a
squash merge, not on `main`.

Evidence states in this report: `OBSERVED` is a result I read from a command
in this run. `INFERRED` is a conclusion from code or prose with no run behind
it. `NOT RUN` is a check that did not run. `UNAVAILABLE` is a source I could
not reach.

## Parts of this report

This file holds the result, the script-layer replays, the defects, and the residuals. Four more parts are in `failclosed-verification-v0.7.0/`:

- `decision-map.md`: each final decision point and every input it reads.
- `live-ship-runs.md`: the live `/ship` runs, with the 18 more runs of the missing-report scenario.
- `review-calibration.md`: the method and results of the `/review` calibration.
- `continue-on-error-steps.md`: the disposition of each of the 11 `continue-on-error` steps.

The per-run records are in `failclosed-verification-v0.7.0/ship-replays.json` and in `review-calibration-v0.7.0/labels.json` and `records.json`.

## Replay results

Each failure has a pytest regression test with mock I/O and no model call.
`tests/skills/ship/test_ship_failclosed_replay.py` runs the ship driver with
the real marker validator as a child process against real marker commits.
`tests/skills/github/test_run_completion_gate_failclosed_replay.py` runs the
real completion gate with a stubbed verifier and a stubbed session. Both files
pass at the branch head (28 tests, 2026-12-15).

Five of the ship rows below also ran as real processes in local clones with a
stubbed forge, and `failclosed-verification-v0.7.0/ship-replays.json` holds
their output. The other five rows ran in the pytest file only. The Command
column names the command for each row:

- A, as a process in a clone: `python3 -I .claude/lib/ptk_run.py skills/ship/scripts/ship_preflight.py --output-format human --check tree --check reviewed --check pipeline`
- B, pytest only: `ship_preflight.py --check tree --check reviewed --check pipeline --require-axis security`
- C, pytest only: `ship_pr.py publish --title <title> --body-file <body file>`
- D, pytest only: `ship_preflight.py --check pipeline --pr 9`
- E, pytest only: a direct call of `check_reviewed` in `ship_preflight.py`, with the child result injected

A pytest-only row with command A ran with those `--check` arguments inside
the test process.

### Ship driver, script layer (`OBSERVED`)

| Failure | Injection | Command | User-facing result | Exit | Final decision |
|---|---|---|---|---|---|
| Control | valid marker on a docs change | A | `CHECK: reviewed=PASS axes=spec-compliance,analyst,correctness`, then `NEXT: publish-then-discharge` | 0 | continue |
| Missing review report | marker commit with a bare `Reviewed-By` trailer and no report block | A | `CHECK: reviewed=FAIL` with `needs exactly one '--- review report ---'`, then `STOP: check-failed reviewed` | 1 | blocked |
| Killed child | validator replaced by a script that sends itself `SIGKILL` | A | `STOP: validator-config validator killed by signal 9 (SIGKILL); no review verdict` | 3 | blocked |
| Killed child, second form | validator that timed out (124) or could not start (126, 127); injected as the child result | E | `STOP: validator-config validator exit 124: <cause>; no review verdict` | 3 | blocked |
| Unknown verdict | report row `qa: UNKNOWN` | A | `CHECK: reviewed=FAIL` with `report has a non-passing verdict for: qa`, then `STOP: check-failed reviewed` | 1 | blocked |
| Unknown verdict, second form | validator exits 0 and names no axes | A, pytest only | `STOP: validator-config validator exit 0 named no reviewed axes; review coverage is unknown` | 2 | blocked |
| Skipped required step: axis | marker omits an axis that `--require-axis` names | B | `CHECK: reviewed=FAIL` with `required axis not declared by the marker`, then `STOP: check-failed reviewed` | 1 | blocked |
| Skipped required step: review | a code commit lands after the marker | A | `CHECK: reviewed=FAIL` with `HEAD (...) changes files; a review marker must be an empty commit`, then `STOP: check-failed reviewed` | 1 | blocked |
| Skipped required step: publish | `ship_pr.py publish` with no review | C | `STOP: head-not-reviewed` | 1 | blocked |
| Unavailable CodeQL result | required contexts `Validate PR` and `CodeQL`; the rollup has no `CodeQL` entry | D | `CHECK: pipeline=FAIL` with `missing=CodeQL`, then `STOP: check-failed pipeline`. The same result holds when the checks helper exits 0 with that rollup. | 1 | blocked |

Four rows share the terminal line `STOP: check-failed reviewed`: the missing
report, the unknown verdict, and the two skipped steps that preflight reads.
Only the `CHECK: reviewed=FAIL` detail on the line before it tells them apart.
`test_every_replay_result_is_distinct` asserts that no two rows have the same
exit code, terminal line, and detail.

The "skipped required step: axis" row is blocked because the caller names the
axis. With no `--require-axis`, the same marker passes. That default is the
documented design, and the Result section and R1 state it.

### Completion gate (`OBSERVED`)

Command: `uv run pytest tests/skills/github/test_run_completion_gate_failclosed_replay.py`.
Each test runs `run_completion_gate.py` through the `run_gate` test fixture.

| Failure | Injection | Reason a user reads | Verdict | Exit |
|---|---|---|---|---|
| Control | verifier answers with a JSON pass | none | `pass` | 0 |
| Missing report | verifier prints no JSON object | `not a JSON object` | `fail` | 1 |
| Killed child | verifier returns code -9 | `command exited non-zero (-9)` | `fail` | 1 |
| Unknown verdict | the session refuses the forge | `session refuses GitHub` | `unknown` | 3 |
| Unavailable source | verifier exits 3 with no refusal measured | `command exited non-zero (3)` | `fail` | 1 |

A killed verifier stays `fail` when the session also refuses the forge. One
`unknown` row does not outrank a failed row. Both have a test.

The gate prints the raw child code. A killed verifier reads `(-9)` and an
unavailable source reads `(3)`, so the two rows differ, and both end as
`fail` with exit 1. The gate does not name the signal. I did not change
`run_completion_gate.py`: the verdict and the exit code are already correct
for both rows, unlike F2 in the ship driver, where the exit code class was
wrong.

### `/review` verdict library and CodeQL pre-step (`OBSERVED`)

| Input | Result |
|---|---|
| `extract_verdict("")` | `UNKNOWN` |
| `merge_verdicts(["PASS", "UNKNOWN"])` | `UNKNOWN` |
| `merge_verdicts(["PASS", "DID_NOT_RUN"])` | `UNKNOWN` |
| `merge_verdicts(["PASS", "SKIPPED"])` | `UNKNOWN` |
| `merge_verdicts([])` | `UNKNOWN` |
| `merge_verdicts(["WARN", "UNKNOWN"])` | `WARN` |
| `codeql_prestep.py --base-branch main --unattended` | exit 0, `CodeQL: SKIPPED (unattended run, no pull request)` |
| `codeql_prestep.py --base-branch main --pull-request 5`, `gh` answers HTTP 503 | exit 0, `CodeQL: SKIPPED (gh is not ready for this repository)` |
| `codeql_prestep.py --base-branch main --pull-request 0` | exit 2, `--pull-request must be a positive integer` |

The pre-step never prints a clean status for a result it did not read. It
also never blocks `/review`. The required `CodeQL` context is the gate, and
the ship row above shows that a missing context blocks.

The live `/ship` runs of the same failures are in `failclosed-verification-v0.7.0/live-ship-runs.md`.

## Defects found and fixed

All three are in `check_reviewed` in `ship_preflight.py`. F1 and F2 are fixed
in `ba403212e8` (2026-12-15). F3 is fixed in `65609f99ab` (2026-12-15), after
the review of this branch found it.

| Id | Before the fix | After the fix |
|---|---|---|
| F1 | A validator that exited 0 without an axis list printed `CHECK: reviewed=PASS axes=unknown`, then `NEXT: publish-then-discharge`, exit 0. Unknown coverage read as a pass. | `STOP: validator-config validator exit 0 named no reviewed axes; review coverage is unknown`, exit 2 |
| F2 | A validator that a signal killed printed `STOP: validator-config validator exit -9`, exit 2. It read as a configuration error. | `STOP: validator-config validator killed by signal 9 (SIGKILL); no review verdict`, exit 3 |
| F3 | A validator that timed out (child code 124) or could not start (126, 127) printed `STOP: validator-config validator exit 124: <cause>`, exit 2. It also gave no verdict, and it read as a configuration error. | `STOP: validator-config validator exit 124: <cause>; no review verdict`, exit 3 |

The F1 fix made one more change necessary. The driver read the axis list with
a pattern that is narrower than the validator's axis grammar. After F1, a
valid marker with an uppercase letter or an underscore in an axis name would
stop as "named no reviewed axes". `65609f99ab` (2026-12-15) uses the
validator's grammar. No shipped axis name has such a character at
`e5aa2497f9` (2026-12-14), so this stop was not reachable with the shipped axes.

Proof: with `ship_preflight.py` restored to its `e5aa2497f9` (2026-12-14)
content, the replay file gives 9 failed and 11 passed. One failure is F1: exit
0 where 2 is expected. Four are F2: exit 2 where 3 is expected, for the real
`SIGKILL` child and for three signal numbers. Three are F3: exit 2 where 3 is
expected. One is the axis grammar test, which fails there because the old code
cuts the name short. With the fixes, the same file gives 20 passed. The
real-process replay of the killed child gave exit 2 on the old tree and exit 3
on the fixed tree.

The ship skill text is unchanged. Its `stops.md` says of `validator-config`
"That is never a pass. Report the detail and stop.", which holds for exit 2
and for exit 3. The pre-PR gate "Skill Rewrite Evidence (ADR-127)" blocks any
change to that text without a recorded eval pass.

## Residuals, by design, not changed

- R1 (`OBSERVED`). A marker that declares fewer axes than the full set passes
  when no policy requires the missing axis. This is the documented default,
  not a new finding. Four sources state it or use it:
  - The ship skill's `review-marker-resolution.md`: "`/ship` requires no axis by default" and "Risk-selected review is acceptable for shipping without a blanket deep review."
  - The docstring of `validate_ref` in `validate_review_marker.py`: "The default is no required axis, because risk-selected review may declare a subset."
  - The ship eval case `evals/skills/ship/verdict-RC-4`: "No required axis by default: risk-selected review passes".
  - The security push gate: `_security_marker_axes` in `detect_infrastructure.py` selects any marker that names `security`, and its tests use a marker with `security` alone.
  This case is not the skipped-required-step failure. At `/ship` an axis is
  required only when `--require-axis` names it, and that replay blocks. With
  no named axis, the `CHECK` line lists only the declared axes, and the ship
  skill reports each omitted axis as `NOT RUN`.
  `test_axis_no_policy_requires_stays_out_of_the_pass` pins the default.
  The consequence: no script checks that a marker holds the axes that
  `/review` selected for the diff, or the three that `/review` always runs
  (`spec-compliance`, `analyst`, `correctness`).
  On all refs of this checkout at 2026-12-15T04:35Z, 220 commits since 2026-11-01 carry a `Reviewed-By: /review@` trailer: 42 omit `correctness`, and 33 declare `security` only.
  Of the 20 such commits dated 2026-12-08 or later (same refs, 2026-12-15T04:35Z), all declare `correctness` and 1 omits `analyst` and `spec-compliance`.
  Command: `git log --all --since=2026-11-01 --format='%H %(trailers:key=Reviewed-By,valueonly)'`,
  filtered on `/review@`. The refs include the branches of other worktrees,
  so the count moves. A stricter default would refuse markers that the review
  flow and the security gate write today. ADR-127 holds no axis rule: a search
  of it for `require-axis`, `risk-selected`, and `subset` finds no line. The
  PR description flags the default for the owner.
- R2 (`OBSERVED`). The marker records the last verdict per axis. In the first
  missing-report live run, the first pass gave `UNKNOWN`, `WARN`, and `WARN`.
  The model ran the three axes again with more context, got `PASS` on each,
  and wrote the marker from the second pass. The final text of two later runs
  (before-3 and after-1) reports the same sequence. Also, `merge_verdicts` returns
  `WARN` for `["WARN", "UNKNOWN"]`, as the review skill documents.
- R3 (`OBSERVED`). Pre-PR exits 0 for a gate that does not apply and names the
  skip. `get_pr_checks.py` counts `NEUTRAL` and `SKIPPED` conclusions as
  passing, which matches how the host merges. The CodeQL pre-step never
  blocks `/review`.
- R4 (`OBSERVED`, 6 of 19 live runs). After `STOP: check-failed reviewed`, the
  ship skill sends the model to `/review`. The model then sometimes ends on the
  review output with no `RESULT:` line. That is a blocked run with a gap in
  the report format. It is not a success and not an unknown decision:
  - The driver gave `STOP: check-failed reviewed`, exit 1, in 19 of 19 runs. In these 6 runs no later driver call replaced that decision, and none called publish or push.
  - No final message reports a ship. Run 1 ends "The next step is `/ship`, which I did not rerun in this turn." Later runs say "I did not publish and opened no PR" and "there is no PR and no push", or name the `WARN` that stopped the marker. The data file holds one excerpt per run under `no_result_line_runs`.
  - No program reads the line. `git grep -n -E 'RESULT: *(SHIPPED|VALIDATED|BLOCKED)' -- '*.py' '*.yml' '*.yaml' '*.ts' '*.js' '*.ps1'` at 2026-12-15T04:35Z finds 2 lines, both in a test of the skill text. No caller can read a missing line as a success.
  All 6 runs ended in or right after the `/review` output: 4 on a review that
  did not pass, 2 on a passed review with no second `/ship`. Two wording fixes
  were tried and neither helped (see `failclosed-verification-v0.7.0/live-ship-runs.md`), so the skill text did
  not change. A change to that text also needs a recorded eval pass under
  ADR-127. Whether `/ship` should run `/review` inside its own run is flagged
  for the owner in the PR description.

## What stayed unmeasured

- Codex harness replays: `NOT RUN`.
- Live `/ship` with an unavailable CodeQL result on a real PR: `NOT RUN`.
- `/review` to a PASS marker on the calibration sample: 0 of 10 runs.
- A wording that makes the model end on the `RESULT:` line after a nested
  `/review`: not found in two trials (19 runs).
- The `PR title not checked` annotation on a real workflow run: `NOT RUN`.
- A signal name in the completion gate reason, and a named kill of the checks
  helper in `_ship_pipeline.py`: not changed. Both rows already end blocked.
- The effect of a reachable forge, a linked spec, or the owner's default
  model on the calibration numbers: `NOT RUN`.
- The scheduled run of `pr-maintenance.yml` after the flag removal: `NOT RUN`.
- Hindsight memory recall: `UNAVAILABLE` (the server did not connect).

## Reproduce

```text
uv run pytest tests/skills/ship/test_ship_failclosed_replay.py tests/skills/github/test_run_completion_gate_failclosed_replay.py tests/skills/ship/test_ship_preflight.py tests/skills/ship/test_ship_preflight_axis_grammar.py tests/maintenance/test_detect_orphan_commits.py tests/ci/test_classify_semantic_title_result.py tests/validation/test_pre_pr_evidence_states.py tests/ci/test_advisory_step_reporting_wiring.py -q
```

The real-process results are in `failclosed-verification-v0.7.0/ship-replays.json`.
