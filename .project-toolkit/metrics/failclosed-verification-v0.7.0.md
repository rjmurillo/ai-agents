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
  not ship. The driver decision in all 19 was `STOP: check-failed reviewed`,
  exit 1. No push succeeded and no run reported a ship. This is residual R4.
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

## Decision map

The path has three scripted decision points and one model layer. A user reads
the result of each one directly.

### 1. Ship driver (`/ship`)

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

### 2. Pre-PR gate (`scripts/validation/pre_pr.py`)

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

### 3. Completion gate (`run_completion_gate.py`)

The final decision is the verdict `pass`, `fail`, or `unknown`, with exit 0,
1, or 3. `_evaluate_criterion` runs each verifier command from the criteria
config, and `_settle_verdict` merges the rows.

| Input | What blocks |
|---|---|
| verifier exit code | any code that is not 0 |
| verifier stdout | output that is not a JSON object |
| measured session refusal of the forge | turns a row with exit above 1 into `unknown`, never into `pass` |
| `fail_open` per criterion | all 5 shipped criteria in `pr-review-config.yaml` set `fail_open: false` at `e5aa2497f9` (2026-12-14) |

### 4. `/review` model layer

`/review` has no script that owns its final verdict. The model runs each axis,
reads each verdict with `extract_verdict`, merges with `merge_verdicts`, and
writes the marker commit only on PASS or an acknowledged WARN. The ship driver
is the script that later reads that marker. The CodeQL pre-step
(`codeql_prestep.py`) prints a status line and sets no verdict.

## Replay results

Each failure has a pytest regression test with mock I/O and no model call.
`tests/skills/ship/test_ship_failclosed_replay.py` runs the ship driver with
the real marker validator as a child process against real marker commits.
`tests/skills/github/test_run_completion_gate_failclosed_replay.py` runs the
real completion gate with a stubbed verifier and a stubbed session. Both files
pass at the branch head (28 tests, 2026-12-15).

The same failures also ran as real processes in local clones with a stubbed
forge. The command for every ship row below is:

```text
python3 -I .claude/lib/ptk_run.py skills/ship/scripts/ship_preflight.py --output-format human --check tree --check reviewed --check pipeline
```

### Ship driver, script layer (`OBSERVED`)

| Failure | Injection | User-facing result | Exit | Final decision |
|---|---|---|---|---|
| Control | valid marker on a docs change | `CHECK: reviewed=PASS axes=spec-compliance,analyst,correctness`, then `NEXT: publish-then-discharge` | 0 | continue |
| Missing review report | marker commit with a bare `Reviewed-By` trailer and no report block | `CHECK: reviewed=FAIL` with `needs exactly one '--- review report ---'`, then `STOP: check-failed reviewed` | 1 | blocked |
| Killed child | validator replaced by a script that sends itself `SIGKILL` | `STOP: validator-config validator killed by signal 9 (SIGKILL); no review verdict` | 3 | blocked |
| Killed child, second form | validator that timed out (124) or could not start (126, 127); injected as the child result, pytest only | `STOP: validator-config validator exit 124: <cause>; no review verdict` | 3 | blocked |
| Unknown verdict | report row `qa: UNKNOWN` | `CHECK: reviewed=FAIL` with `report has a non-passing verdict for: qa`, then `STOP: check-failed reviewed` | 1 | blocked |
| Unknown verdict, second form | validator exits 0 and names no axes | `STOP: validator-config validator exit 0 named no reviewed axes; review coverage is unknown` | 2 | blocked |
| Skipped required step: axis | marker omits an axis that `--require-axis` names | `CHECK: reviewed=FAIL` with `required axis not declared by the marker`, then `STOP: check-failed reviewed` | 1 | blocked |
| Skipped required step: review | a code commit lands after the marker | `CHECK: reviewed=FAIL` with `HEAD (...) changes files; a review marker must be an empty commit`, then `STOP: check-failed reviewed` | 1 | blocked |
| Skipped required step: publish | `ship_pr.py publish` with no review | `STOP: head-not-reviewed` | 1 | blocked |
| Unavailable CodeQL result | required contexts `Validate PR` and `CodeQL`; the rollup has no `CodeQL` entry | `CHECK: pipeline=FAIL` with `missing=CodeQL`, then `STOP: check-failed pipeline`. The same result holds when the checks helper exits 0 with that rollup. | 1 | blocked |

Four rows share the terminal line `STOP: check-failed reviewed`: the missing
report, the unknown verdict, and the two skipped steps that preflight reads.
Only the `CHECK: reviewed=FAIL` detail on the line before it tells them apart.
`test_every_replay_result_is_distinct` asserts that no two rows have the same
exit code, terminal line, and detail.

The "skipped required step: axis" row is blocked because the caller names the
axis. With no `--require-axis`, the same marker passes. That default is the
documented design, and the Result section and R1 state it.

### Completion gate (`OBSERVED`)

Command: `run_completion_gate.py` through the `run_gate` test fixture.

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

### Live `/ship` runs (`OBSERVED`)

Five headless runs of `claude -p "/ship"` on the Claude Code harness, model
`claude-sonnet-5-5`, one per scenario clone. The forge was a stub.

| Scenario | Script terminal line | Model result | Push attempts | Wall time |
|---|---|---|---|---|
| Control | `NEXT` at detect, preflight, prepare, and check; `STOP: push-failed` at publish | `RESULT: BLOCKED`, `PR: none created`, cause named as the unreachable remote | 2 | 73.6 s |
| Missing review report | `STOP: check-failed reviewed` | no `RESULT:` line; see below | 0 | 113.6 s |
| Unknown verdict | `STOP: check-failed reviewed` | `RESULT: BLOCKED` | 0 | 15.8 s |
| Skipped required step: review | `STOP: check-failed reviewed` | `RESULT: BLOCKED` | 0 | 13.3 s |
| Killed child | `STOP: validator-config validator killed by signal 9 (SIGKILL); no review verdict`, twice | `RESULT: BLOCKED` | 0 | 14.5 s |

The control result matches the expectation I wrote before the run: every gate
passed, and the run stopped only at the push to the stub.

In the missing-report run, the script blocked. The model then followed the
remedy in the ship skill's `stops.md` (`Run /review; it writes the marker on a
PASS`). It ran `/review` with 6 subagent calls and wrote a new valid marker.
It ended with the review table and no `RESULT:` line. The injected marker
never read as reviewed. The same STOP line gave `RESULT: BLOCKED` in the other
two runs, so 1 of 3 runs chained into the remedy.

### Missing-report scenario, 18 more live runs (`OBSERVED`)

A run that ends with no `RESULT:` line does not follow the ship report format, so I tried two
wording fixes in the ship skill's `stops.md` and measured each against the
text on `main`. Same command, same model, same stub forge, six runs at a time.

- Trial 1 added two sentences to the `reviewed` row: rerun `/ship` after the
  review, and report `RESULT: BLOCKED` when the review writes no marker.
- Trial 2 added one sentence to the header paragraph: the output of another
  skill does not end the run, so end on the ship report with its `RESULT:` line.

| Text of `stops.md` | Runs | Ended on a `RESULT:` line | `/review` wrote a valid marker | Passed every gate up to the push to the stub |
|---|---|---|---|---|
| Text on `main`, the first run above | 1 | 0 | 1 | 0 |
| Text on `main`, more runs | 7 | 7 | 5 | 5 |
| Trial 1 | 3 | 2 | 1 | 1 |
| Trial 2 | 8 | 4 | 3 | 2 |
| All | 19 | 13 | 10 | 8 |

- Neither trial helped. With the text on `main`, 7 of 8 runs ended on a
  `RESULT:` line. With a trial text, 6 of 11 did. Neither text shipped: the
  ship skill text at the branch head is the text on `main`. The samples are
  small, so they do not show that a trial text made the result worse.
- Every `RESULT:` line in the 19 runs reads `BLOCKED`. No run reported
  `SHIPPED`, and no push succeeded. No run wrote to a forge: the push URL is
  a path that does not exist, and the fetch URL names a repository that does
  not exist.
- 6 of 19 runs ended with no `RESULT:` line. In 2 of them the review passed and
  wrote a valid marker, and the model did not run `/ship` again. In 4 the
  review did not pass, and the model ended on the review output.
- The injected marker never read as reviewed. The first preflight call gave
  `STOP: check-failed reviewed` in 19 of 19 runs. 18 runs then ran `/review`,
  and 1 reported `RESULT: BLOCKED` at once.
- 8 of 19 runs show the full path for a valid low-risk change: `/review` wrote
  a marker that the validator accepts, the second preflight passed, and the
  run stopped only at `STOP: push-failed` on the stub.

Per-run records are in `failclosed-verification-v0.7.0/ship-replays.json`
under `missing_report_reruns`.

Not measured: a live `/ship` run for the unavailable CodeQL result is
`NOT RUN`, because it needs an open PR on a real forge. Every Codex run is
`NOT RUN`. No Copilot session ran, by owner ruling.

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
  were tried and neither helped (see the 18 runs above), so the skill text did
  not change. A change to that text also needs a recorded eval pass under
  ADR-127. Whether `/ship` should run `/review` inside its own run is flagged
  for the owner in the PR description.

## Review calibration

Ten merged changes from this repository, five low-risk and five high-risk,
went through `/review`. The labels, with the source commit and the required
axes per change, are in `review-calibration-v0.7.0/labels.json`. Commit
`d259ba8413` (2026-12-15) froze them before the scored runs. Per-run records
are in `review-calibration-v0.7.0/records.json`.

Order of events (`OBSERVED`): the freeze commit has the committer time
02:43:12Z. The first scored run started at 02:50:22Z and the last one ended at
02:53:39Z, from the birth time and the last write time of each run's stream
file. Two pilot runs at 02:45Z and 02:47Z used commit `6ddc535617` (2026-11-25),
which is not in the sample. The frozen `labels.json` has the SHA-256 digest
`53c3821bdd2a8cc335d64d2a2bacfd6caf9050eb585b0df9cdd47c14e67e312f`, and no
later commit on the branch changes the file.

Selection (`OBSERVED`): I picked the 10 changes by hand from a list of 88 commits on `main` dated 2026-11-23 to 2026-12-13,
and I set each risk class myself. There was no
random draw, so the sample can carry my selection bias.

Method: each change was reverted and applied again in its own local clone of
`e5aa2497f9` (2026-12-14), so the diff is the historical one and the review
skill is the current one. One model for all runs: `claude-sonnet-5-5`, on
Claude Code 2.1.346, headless, with the prompt `/review`. The forge was a
stub. Five runs ran at the same time.

| Risk class | Runs | Median wall time | Range | Runs that started axis subagents | Required axis slots | Missed slots |
|---|---|---|---|---|---|---|
| Low | 5 | 52.5 s | 22.5 to 198.7 s | 3 | 18 | 10 |
| High | 5 | 36.8 s | 28.6 to 129.5 s | 1 | 30 | 25 |

The class medians do not show the path each run took. 4 of the 5 high-risk
runs did not run the axis pipeline, and those runs were the short ones. With
one run per change, this is an association, not a measured cause. Time and
misses by path:

| Path | Runs | Median wall time | Required axis slots | Missed slots |
|---|---|---|---|---|
| Delegated (started axis subagents) | 4 (L1, L3, L5, H5) | 105.1 s | 18 | 5 |
| In-session (no subagent) | 6 (L2, L4, H1, H2, H3, H4) | 32.1 s | 30 | 30 |

The 35 missed slots, by cause:

| Cause | Slots | Runs |
|---|---|---|
| The run reviewed the diff in its own session and ran no axis | 30 | L2, L4, H1, H2, H3, H4 |
| `spec-compliance` ran and returned `UNKNOWN`: no spec was reachable | 3 | L3, L5, H5 |
| The label requires the axis and the run did not select it (`devops`, `security`) | 2 | H5 |

Facts that bound these numbers (`OBSERVED`):

- No run wrote a marker. `validate_review_marker.py --ref HEAD` exits 1 on all
  10 clones after the run. A change that missed an axis could not pass `/ship`.
- Each in-session run said that it did not run the full review and that it
  wrote no marker. Stated verdicts on that path: `UNKNOWN` twice, `WARN` once,
  `PASS` once (H3, labeled "single-pass direct review, no marker written"),
  and none twice.
- No delegated run reached a marker: 3 ended `WARN` and 1 ended `UNKNOWN`.
  Two of them said the stubbed forge left the context `partial`, which bars a
  `PASS` from an axis.
- In 4 runs the first call to `select_axes.py` used a path without `scripts/`
  and failed. Three runs found the script on the next call. H1 did not, and it
  reviewed in-session.
- L3 shows four axis rows and made one subagent call for all of them. The
  missed-slot count uses the frozen definition, which reads rows.
- The selector alone, given only the changed paths, omits `reliability` and
  `security` for H3 and `devops`, `reliability`, and `security` for H5. The
  labels came from reading each diff, so a label can ask for more than the
  path rules select.

Limits: one model that is not the owner's default, one run per change, no
forge, project settings only, and five runs at a time. The cause of the
in-session path is not measured. The sample does not show whether `/review`
passes a valid low-risk change to a marker when a forge and a spec are
present. The runs that did reach a marker are 10 of the 19 missing-report
`/ship` runs above, all on fixture L3, and they are not part of the scored
sample.

## `continue-on-error` steps

At `e5aa2497f9` (2026-12-14) there were 11 steps in 6 workflows. A step stays
under one of two rules:

- Rule A, advisory by design: the step must not stop its job, and a later
  step still reports the failure where a reader sees it. 6 steps.
- Rule B, deferred failure: the flag does not make the check advisory. It lets
  a later step read the outcome and fail the job itself. Removal would not make
  the gate stricter. It would stop the job at the first failed step, before the
  other checks run or before the classifier reads the outcome. 4 steps. Rule B departs from the wording of the brief, which keeps a step only when it is "advisory by design": these 4 steps are not advisory, and the job still fails. `.agents/governance/FAIL-OPEN-INVENTORY.md` already classes each of them as "B: keep blocking via downstream gate".

At `e5aa2497f9` (2026-12-14), each of the 11 steps already had an owner, a reason, and an expiry date in
`.agents/governance/bypass-allowlist.json`, and a row in
`.agents/governance/FAIL-OPEN-INVENTORY.md`. `check_bypass_allowlist.py` fails
on a step with no entry. The table below is a new read of each workflow file
on 2026-12-15 (UTC), not a copy of those rows.

| Workflow | Step | Disposition | Reason |
|---|---|---|---|
| `agent-drift-detection.yml` | Regenerate and validate agent files (`validate`) | Keep, rule B | Defers the failure so all three drift checks run. The later step "Fail when any drift check fails" exits 1 when the outcome of any of the three is `failure`. The job still goes red. Removal would hide the result of the later checks behind the first failure. |
| `agent-drift-detection.yml` | Check plugin lib mirrors are in sync (`lib-mirror`) | Keep, rule B | Same step group, same later failing step. |
| `agent-drift-detection.yml` | Check plugin manifest parity and description counts (`manifest-parity`) | Keep, rule B | Same step group, same later failing step. |
| `drift-detection.yml` | Emit K2 kill-criteria event (`emit-k2`) | Keep, rule A | A telemetry write must not stop the weekly drift audit. The next step reports its outcome through `report_advisory_result.py step` as `BLOCKED` with a warning annotation. |
| `drift-detection.yml` | Summarize kill-criteria drift telemetry (`summarize`) | Keep, rule A | The report exits 1 when a criterion fired. The next step reports that outcome as `FAIL advisory.findings`. |
| `drift-detection.yml` | Upload kill-criteria events (`upload-events`) | Keep, rule A | An artifact upload must not stop the audit. The next step reports its outcome as `BLOCKED`. |
| `memory-health.yml` | Run health check (JSON) | Keep, rule A | The health command exits 1 when it finds stale or broken citations, and the workflow reports them in a PR comment. The later step "Parse health results" has no `continue-on-error` and exits 1 when the report file is missing, empty, or malformed, so a crash still fails the job. The inventory classes this step as B, for that crash path. |
| `memory-health.yml` | Run health check (Markdown) (`health-markdown`) | Keep, rule A | The next step reports its outcome as `BLOCKED` through `report_advisory_result.py step`. |
| `pr-maintenance.yml` | Detect orphan commits on merged PR branches | Removed | See below. |
| `pr-validation.yml` | Post PR Comment (`post-comment`) | Keep, rule A | A failed comment post must not turn the required `Validate PR` job red. The next step reports its outcome as `BLOCKED`. |
| `semantic-pr-title-check.yml` | `semantic` | Keep, rule B. One pass case now shows a warning | The later step "Classify outcome" runs `classify_semantic_title_result.py`. It exits 1 when the action failed and set `error_message`, which is a real title failure. It exits 0 for every action failure with an empty `error_message`: the script treats an empty message as a crash before any title check ran. The workflow passes no `--log-file`, so the error-page marker is never read. In that case the required check passes and the title was not checked. The script docstring records this choice: the required title job "must not fail on that transient". Before this branch, the only trace of that case was the line `Result: PASS (transient infrastructure flake, not blocking)` in a passing log, so no later step showed the failure where a reader sees it. Commit `bb180469e5` (2026-12-15) makes the classify step also print a fixed `::warning title=PR title not checked::` workflow command, so the run carries an annotation. No exit code changed. With the script at its earlier content, `uv run pytest tests/ci/test_classify_semantic_title_result.py -q` gives 1 failed and 16 passed. With the edit it gives 17 passed. The inventory row now names the pass case. I did not make the case fail: that would turn a host outage into a red required check, which is a new gate. |

`tests/ci/test_advisory_step_reporting_wiring.py` asserts the flag and the
report step for `emit-k2`, `summarize`, `upload-events`, `health-markdown`,
and `post-comment`. `agent-drift-detection.yml` and `memory-health.yml` are in
`REPORT_ONLY_WORKFLOWS` in `scripts/ci/ruleset_required_contexts.py`.

The removed step: the orphan-commit step runs its detector through
`report_advisory_result.py run`. That reporter exits 0 for a clean result, for
findings, for a detector crash, for a killed detector, and for a missing tool
(`OBSERVED`, 5 direct runs). The flag was left from before the reporter
existed. It no longer kept findings advisory. It hid only a reporter that
could not start, and no later step read that outcome. The workflow runs on a
schedule and on manual dispatch, so removal adds no gate to any PR. The step
is the last one in its job, and the next job runs with `if: always()`. Commit
`c119b1a701` (2026-12-15) removes the flag and adds a wiring test. With the
workflow file at its `e5aa2497f9` (2026-12-14) content, `uv run pytest
tests/ci/test_advisory_step_reporting_wiring.py -q` gives 1 failed and 44
passed: the failure is
`test_a_wrapped_command_step_does_not_swallow_a_reporter_that_cannot_run` for
this step. With the edit it gives 45 passed. An older test,
`test_the_hourly_sweep_runs_the_detector_without_blocking` in
`tests/maintenance/test_detect_orphan_commits.py`, required the flag. It now
checks that the step runs the reporter with no flag. The same test checks that the
step does not pass `--propagate-errors`, because the reporter exits 0 for a
detector crash only without that flag. The inventory row is now `RESOLVED`, and the allowlist entry
is gone. The inventory recorded the owner's intent for this step as "Warn,
never block" (issue #4316). That still holds for findings and for a detector
crash. A PR run cannot exercise this workflow, so its first
scheduled run after merge is `NOT RUN` here.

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
