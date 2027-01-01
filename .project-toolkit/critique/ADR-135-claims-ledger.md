# ADR-135 claims ledger

Checked 2027-01-01 against base `c1f25aba8` (2027-01-01) and the branch working tree.

CPU figures are user plus system time of the process and its reaped children. The
measurement scripts and logs of the single runs are in the gitignored scratch
directory of the worktree, so a reader must measure again and cannot open them. A
single run locates a cost. Only the paired trials at the end of this file support
the effect that the record states.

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
| All 39 gates pass in CI inside 10 minutes | Behavior | Needs a pull request run | VERIFIED at `8bdad3ab39` (2027-01-01), [job 164753581891](https://github.com/rjmurillo/ai-agents/actions/runs/53202804654/job/164753581891): 39 PASS, 0 SKIP, 0 FAIL, 31.64 s for the gates, 73 s for the job |
| An owner run on the loaded host finishes inside the pool limit | Behavior | `pre_pr.py --ci-owner "pytest.yml pre-pr-gates" --jobs 4`, load 32 | FALSE. 32 PASS, 7 FAIL with `reason=timeout` at 210 s, 0 SKIP. The record states it |
| Each moved gate costs more than 1 CPU second | Count | The per-gate log of the first row | VERIFIED for 39 gates, lowest 1.02 (Correction Eval Cases). Path Normalization ran as its own job (14.6). Count Ratchets and Generated Artifact Staleness were already skipped and moved on 2026-11-27 |
| The load wait was 60 s and is 10 s | Count | `git show c1f25aba8:scripts/validation/pre_pr_headroom.py`; the working tree | VERIFIED |
| `ci_owned_by` arrived in `aa02ac247` (2026-11-27, PR #7874) | Path | `git log -S'ci_owned_by' -- scripts/validation/pre_pr_sequence.py` | VERIFIED |
| The GC report entered the hook in `4dd487a83` (2026-08-02) and stopped blocking in `785921896` (2026-08-03) | Path | `git log -S'worktree-gc-report' -- lefthook.yml` | VERIFIED |
| Issue #4193 recorded 132 worktrees and no caller | Quote | `gh issue view 4193` | VERIFIED |
| The hook prints only failed jobs | Behavior | `lefthook.yml` `output:` holds only `failure` | VERIFIED |
| ADR-104 holds 1000 lines and sends its next amendment to a successor record | Quote | `wc -l`; section "Re-evaluation Triggers (2026-11-27)" | VERIFIED |

## Paired trials of the whole hook (2027-01-01)

```text
Claim: On the 8-CPU factory host, the pre-push hook of this change uses fewer CPU seconds and less wall time than the hook of main for a push of one Markdown change.
Date: 2027-01-01
Command: git push --dry-run origin HEAD:refs/heads/docs/measure-push (the same in both arms, in two clones)
Models: n/a, no model runs in the hook
Harness: lefthook 2.3.3, git 2.56.1, scripts/factory/heavy_turn.py --load-wait 0 around all trials
Benchmarks: one task of our own, a commit that adds 2 lines to one Markdown file. No independent task set, so the claim stops at this task
Trials: 5 pairs, order alternates. CPU s: before 474.8 to 512.0 (SD 14.7), after 82.9 to 91.6 (SD 3.7). Wall s: before 140.6 to 298.0 (SD 57.2), after 24.3 to 49.8 (SD 9.8)
Total bill: CPU s of 5 pushes: before 2444.8, after 439.9. No provider bill
Pass rate: before 5 of 5, after 5 of 5 (exit 0)
Cost per pass: mean CPU s: before 489.0, after 88.0, difference 401.0, 95% interval 385.2 to 416.8
Claimed metric: mean wall s: before 211.1, after 37.1, difference 174.0, 95% interval 107.8 to 240.2
Decomposition: one run per arm without pre-pr-validation used 22.9 CPU s before and 14.1 after, so pre-pr-validation carries most of the difference
Verification spend: 10 pushes, 2884.7 CPU s. A first set of 10 pushes is void, see below
Transcripts: the table below. Each run log holds only the 4 lines of a passing push, because the hook prints failed jobs only
```

Before is `e9d790e35b` (main, 2027-01-01). After is `75f6d23755` (2027-01-01), this
change with that main merged in. Later commits of this change did not add or move a
gate. CPU is the user plus system time that `os.wait4` reports for `git push` and its
reaped children. The interval is a paired t interval with 4 degrees of freedom.

| Pair | Arm | Exit | CPU s | Wall s | Load before |
| --- | --- | --- | --- | --- | --- |
| 1 | before | 0 | 474.8 | 140.6 | 5.0 |
| 1 | after | 0 | 89.2 | 38.2 | 17.9 |
| 2 | after | 0 | 82.9 | 31.4 | 16.2 |
| 2 | before | 0 | 482.2 | 189.2 | 15.5 |
| 3 | before | 0 | 512.0 | 298.0 | 21.5 |
| 3 | after | 0 | 91.6 | 49.8 | 26.2 |
| 4 | after | 0 | 90.9 | 41.9 | 23.5 |
| 4 | before | 0 | 494.5 | 208.6 | 26.4 |
| 5 | before | 0 | 481.3 | 219.1 | 24.0 |
| 5 | after | 0 | 85.3 | 24.3 | 21.3 |

Limits:

- Other work ran on the host. The load before a run was 5.0 to 26.4. This spreads the
  wall times more than the CPU times.
- Each clone had one worktree, and the host had 122. `worktree-gc-report` reads each
  worktree, so the trials show less than its cost on the host.
- `origin` of each clone was a local bare repository behind a GitHub URL, so no fetch
  or push used the network.
- The wall time includes the wait for load: at most 60 s before, and 10 s after.

The first set of 10 pushes exited 1 in both arms. The clones had no `jscpd`, three
missing hook shims, and an `origin` URL without a repository name. Those runs are not
in any figure here.
