# Gate latency: pre-push (python)

- Commit: `b7f28162a92206bca69ba89ee3d3d609158bf647`
- Captured at: `2026-12-17T11:19:36.915108+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 7.10, 4.51, 4.96 (1/5/15 min); 0.15 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set4 b7f28162a92206bca69ba89ee3d3d609158bf647 refs/heads/w8/head-python-set4 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
```

## Change class

- `python`: `scripts/ci/lefthook_budget_model.py`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=3 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 3 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 3 | 56.323 | 54.826 | 54.694 |
| additions-advisory | job | 3 | 0.210 | 0.210 | 0.200 |
| bot-cascade-advisory | job | 3 | 0.680 | 0.660 | 0.660 |
| branch-config-prune-report | job | 3 | 0.220 | 0.190 | 0.190 |
| branch-context-policy | job | 3 | 0.270 | 0.210 | 0.190 |
| dash-prohibition | job | 3 | 1.050 | 0.910 | 0.910 |
| group (4) | group total (sum) | 3 | 0.500 | 0.480 | 0.470 |
| group (5) | group total (sum) | 3 | 25.930 | 24.400 | 24.300 |
| group (7) | group total (sum) | 3 | 36.870 | 36.130 | 35.970 |
| import-boundaries | job | 3 | 0.470 | 0.360 | 0.360 |
| mutation-safety | job | 3 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 3 | 4.940 | 4.660 | 4.640 |
| placeholder-identity | job | 3 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 3 | 0.100 | 0.090 | 0.070 |
| pre-pr-validation | job | 3 | 29.770 | 29.170 | 29.040 |
| push-ref-staleness | job | 3 | 0.430 | 0.420 | 0.380 |
| python-lint-advisory | job | 3 | 0.170 | 0.160 | 0.140 |
| python-type-check | job | 3 | 0.860 | 0.850 | 0.820 |
| python-unreachable-statements | job | 3 | 18.230 | 17.420 | 17.320 |
| python-unused-arguments | job | 3 | 0.890 | 0.760 | 0.750 |
| repair-packed-refs | job | 3 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 7.120 | 7.070 | 7.060 |
| security-suppression-policy | job | 3 | 0.230 | 0.220 | 0.220 |
| worktree-gc-report | job | 3 | 5.000 | 4.920 | 4.840 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 56.323 | 56.200 | 24 | False | 0 | 4.02 | 7.10 |
| 1 | 0 | complete | 54.694 | 54.570 | 24 | False | 0 | 3.01 | 8.49 |
| 2 | 0 | complete | 54.826 | 54.700 | 24 | False | 0 | 1.91 | 3.50 |
