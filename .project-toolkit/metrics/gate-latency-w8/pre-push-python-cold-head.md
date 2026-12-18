# Gate latency: pre-push (python)

- Commit: `4d815c7226240c9d37f5bb9b0c5cf3b3e4896eab`
- Captured at: `2026-12-18T01:32:33.651807+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 6.17, 4.27, 3.67 (1/5/15 min); 0.13 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set7 4d815c7226240c9d37f5bb9b0c5cf3b3e4896eab refs/heads/w8/head-python-set7 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 59.389 | 56.648 | 55.639 |
| additions-advisory | job | 3 | 0.260 | 0.220 | 0.210 |
| bot-cascade-advisory | job | 3 | 0.710 | 0.680 | 0.650 |
| branch-config-prune-report | job | 3 | 0.220 | 0.190 | 0.190 |
| branch-context-policy | job | 3 | 0.240 | 0.220 | 0.200 |
| dash-prohibition | job | 3 | 0.940 | 0.930 | 0.930 |
| group (4) | group total (sum) | 3 | 0.500 | 0.490 | 0.480 |
| group (5) | group total (sum) | 3 | 26.560 | 24.790 | 24.530 |
| group (7) | group total (sum) | 3 | 39.470 | 37.380 | 36.800 |
| import-boundaries | job | 3 | 0.420 | 0.390 | 0.370 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 3 | 5.050 | 4.870 | 4.730 |
| placeholder-identity | job | 3 | 0.260 | 0.260 | 0.250 |
| planning-artifacts | job | 3 | 0.080 | 0.080 | 0.070 |
| pre-pr-validation | job | 3 | 31.280 | 29.780 | 29.340 |
| push-ref-staleness | job | 3 | 1.140 | 0.460 | 0.390 |
| python-lint-advisory | job | 3 | 0.160 | 0.160 | 0.150 |
| python-type-check | job | 3 | 0.920 | 0.850 | 0.840 |
| python-unreachable-statements | job | 3 | 19.030 | 17.590 | 17.480 |
| python-unused-arguments | job | 3 | 0.810 | 0.730 | 0.730 |
| repair-packed-refs | job | 3 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 7.850 | 7.450 | 7.420 |
| security-suppression-policy | job | 3 | 0.240 | 0.230 | 0.230 |
| worktree-gc-report | job | 3 | 5.980 | 5.970 | 4.900 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 55.639 | 55.510 | 24 | False | 0 | 2.44 | 6.17 |
| 1 | 0 | complete | 59.389 | 59.260 | 24 | False | 0 | 8.38 | 13.80 |
| 2 | 0 | complete | 56.648 | 56.520 | 24 | False | 0 | 3.04 | 6.28 |
