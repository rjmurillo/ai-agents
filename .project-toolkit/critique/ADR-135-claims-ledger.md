# ADR-135 claims ledger

Checked 2027-01-01 against base `c1f25aba8` (2027-01-01) and the branch working tree.

CPU figures are user plus system time of the process and its reaped children. The
measurement scripts and logs are in the gitignored scratch directory of the
worktree, so a reader must measure again and cannot open them.

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| `pre_pr.py` in hook mode used 431 CPU seconds before the change, for 134 gates | Count | Timed each gate of `_SEQUENCE` with the hook marker set, at `c1f25aba8` | Sum 431 over 134 gates, no gate returned a failure. The log does not separate PASS from SKIP. VERIFIED, one run |
| The GC report used 37.1, path normalization 14.6, unused arguments 2.9, unreachable code 1.8 | Count | `os.times()` around each job command | VERIFIED, one run each |
| Import boundaries uses 2.9 CPU seconds | Count | Timed as its gate in the same run as the 431 | 2.86. VERIFIED, one run |
| After the change, hook mode uses 57 CPU seconds and 32.2 s wall with 8 workers | Count | `pre_pr.py --compact --jobs 8` with the marker set and both headroom waits off, load 15 | Exit 0. 89 PASS, 2 ADVISORY, 48 SKIP, 0 FAIL. VERIFIED. A second run at load 45 used 61 CPU seconds and 61.4 s wall. The 48 SKIPs are 42 CI-owned, 4 deferred to the fast stage, and 2 that need a pull request or a review marker (`validate_spec_contradiction`, `validate_review_marker`) |
| With 2 workers it uses 54 CPU seconds and 54.3 s wall | Count | Same command with `--jobs 2` | Exit 0. VERIFIED, one run |
| 139 gates, 42 with `ci_owned_by`, 39 of them owned by `pre-pr-gates`, 4 with `already_run_by` | Count | Imported `_SEQUENCE` and counted | VERIFIED |
| 22 pre-push jobs, 48 pre-commit jobs | Count | Loaded `lefthook.yml` and walked the groups | VERIFIED |
| `Run Python Tests` fails when `pre-pr-gates` fails | Behavior | Read `test-result` in `pytest.yml`: `needs` and `--check PRE_PR_GATES_RESULT success`; `test_pre_pr_ci_owned_gates.py` | VERIFIED by test, no failing CI run observed |
| `--ci-owner` exits 2 on a typed SKIP and on an unknown owner | Behavior | `tests/validation/test_pre_pr_ci_owner.py` | VERIFIED |
| All 39 gates pass in CI inside 10 minutes | Behavior | Needs a pull request run | NOT RUN at the time of this ledger. The pull request holds the CI evidence, and the merge needs it |
| An owner run on the loaded host finishes inside the pool limit | Behavior | `pre_pr.py --ci-owner "pytest.yml pre-pr-gates" --jobs 4`, load 32 | FALSE. 32 PASS, 7 FAIL with `reason=timeout` at 210 s, 0 SKIP. The record states it |
| Each moved gate costs more than 1 CPU second | Count | The per-gate log of the first row | VERIFIED for 39 gates, lowest 1.02 (Correction Eval Cases). Path Normalization ran as its own job (14.6). Count Ratchets and Generated Artifact Staleness were already skipped and moved on 2026-11-27 |
| The load wait was 60 s and is 10 s | Count | `git show c1f25aba8:scripts/validation/pre_pr_headroom.py`; the working tree | VERIFIED |
| `ci_owned_by` arrived in `aa02ac247` (2026-11-27, PR #7874) | Path | `git log -S'ci_owned_by' -- scripts/validation/pre_pr_sequence.py` | VERIFIED |
| The GC report entered the hook in `4dd487a83` (2026-08-02) and stopped blocking in `785921896` (2026-08-03) | Path | `git log -S'worktree-gc-report' -- lefthook.yml` | VERIFIED |
| Issue #4193 recorded 132 worktrees and no caller | Quote | `gh issue view 4193` | VERIFIED |
| The hook prints only failed jobs | Behavior | `lefthook.yml` `output:` holds only `failure` | VERIFIED |
| ADR-104 holds 1000 lines and sends its next amendment to a successor record | Quote | `wc -l`; section "Re-evaluation Triggers (2026-11-27)" | VERIFIED |
