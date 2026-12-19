# v0.7.0 fail-closed verification: live `/ship` runs

Part of the v0.7.0 fail-closed verification report, `../failclosed-verification-v0.7.0.md`. This part holds the live `/ship` runs on a stub forge.
Paths that start with `failclosed-verification-v0.7.0/` or `review-calibration-v0.7.0/` are relative to `.project-toolkit/metrics/`. A bare file name names a sibling part of this report or a source file elsewhere in the repository.

## Live `/ship` runs (`OBSERVED`)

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

## Missing-report scenario, 18 more live runs (`OBSERVED`)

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
