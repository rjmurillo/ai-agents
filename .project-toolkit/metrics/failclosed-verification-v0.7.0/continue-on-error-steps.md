# v0.7.0 fail-closed verification: `continue-on-error` steps

Part of the v0.7.0 fail-closed verification report, `../failclosed-verification-v0.7.0.md`. This part gives the disposition of each of the 11 steps.
Paths that start with `failclosed-verification-v0.7.0/` or `review-calibration-v0.7.0/` are relative to `.project-toolkit/metrics/`. A bare file name names a sibling part of this report or a source file elsewhere in the repository.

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
