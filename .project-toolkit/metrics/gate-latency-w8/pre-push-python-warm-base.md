# Gate latency: pre-push (python)

- Commit: `ecea4b4a9d0c3bbe7a0311259aabb92f724a73cf`
- Captured at: `2026-12-17T05:55:25.237906+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 2.82, 3.56, 4.13 (1/5/15 min); 0.06 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set3c ecea4b4a9d0c3bbe7a0311259aabb92f724a73cf refs/heads/w8/base-python-set3c 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
```

## Change class

- `python`: `scripts/ci/lefthook_budget_model.py`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 20 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | p50 | p95 | min | max |
|---|---|---|---|---|---|---|
| __hook__ | hook wall clock | 20 | 165.247 | 167.291 | 163.155 | 169.627 |
| additions-advisory | job | 20 | 0.200 | 0.220 | 0.180 | 0.320 |
| bot-cascade-advisory | job | 20 | 0.640 | 0.740 | 0.600 | 0.750 |
| branch-config-prune-report | job | 20 | 0.200 | 0.220 | 0.180 | 0.290 |
| branch-context-policy | job | 20 | 0.220 | 0.230 | 0.190 | 0.230 |
| dash-prohibition | job | 20 | 0.650 | 0.900 | 0.610 | 1.010 |
| group (4) | group total (sum) | 20 | 0.450 | 0.450 | 0.440 | 0.450 |
| group (5) | group total (sum) | 20 | 24.090 | 24.360 | 23.900 | 24.600 |
| group (7) | group total (sum) | 20 | 149.080 | 151.270 | 147.290 | 154.160 |
| import-boundaries | job | 20 | 0.380 | 0.400 | 0.350 | 0.400 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.630 | 4.680 | 4.570 | 4.680 |
| placeholder-identity | job | 20 | 0.250 | 0.250 | 0.240 | 0.250 |
| planning-artifacts | job | 20 | 0.070 | 0.100 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 143.280 | 145.460 | 141.530 | 147.350 |
| push-ref-staleness | job | 20 | 0.420 | 0.460 | 0.360 | 3.470 |
| python-lint-advisory | job | 20 | 0.150 | 0.170 | 0.130 | 0.210 |
| python-type-check | job | 20 | 0.310 | 0.330 | 0.290 | 0.380 |
| python-unreachable-statements | job | 20 | 17.390 | 17.570 | 17.200 | 17.830 |
| python-unused-arguments | job | 20 | 0.750 | 0.770 | 0.720 | 0.770 |
| repair-packed-refs | job | 20 | 0.060 | 0.060 | 0.060 | 0.100 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.070 |
| security-scan | job | 20 | 3.190 | 3.300 | 3.150 | 3.390 |
| security-suppression-policy | job | 20 | 0.200 | 0.200 | 0.200 | 0.210 |
| worktree-gc-report | job | 20 | 4.260 | 4.380 | 4.210 | 4.860 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 166.782 | 166.660 | 24 | False | 0 | 7.41 | 2.82 |
| 1 | 0 | complete | 163.155 | 163.030 | 24 | False | 0 | 5.09 | 2.02 |
| 2 | 0 | complete | 165.210 | 165.090 | 24 | False | 0 | 8.99 | 8.09 |
| 3 | 0 | complete | 165.136 | 165.010 | 24 | False | 0 | 7.78 | 3.44 |
| 4 | 0 | complete | 164.673 | 164.550 | 24 | False | 0 | 6.94 | 3.03 |
| 5 | 0 | complete | 165.909 | 165.790 | 24 | False | 0 | 6.12 | 5.98 |
| 6 | 0 | complete | 166.848 | 166.730 | 24 | False | 0 | 7.63 | 3.83 |
| 7 | 0 | complete | 165.247 | 165.120 | 24 | False | 0 | 12.82 | 4.34 |
| 8 | 0 | complete | 167.203 | 167.080 | 24 | False | 0 | 9.15 | 6.82 |
| 9 | 0 | complete | 169.627 | 169.510 | 24 | False | 0 | 7.05 | 6.77 |
| 10 | 0 | complete | 164.409 | 164.290 | 24 | False | 0 | 6.50 | 2.43 |
| 11 | 0 | complete | 164.797 | 164.680 | 24 | False | 0 | 4.02 | 3.29 |
| 12 | 0 | complete | 167.291 | 167.170 | 24 | False | 0 | 4.63 | 9.87 |
| 13 | 0 | complete | 166.863 | 166.740 | 24 | False | 0 | 9.16 | 2.41 |
| 14 | 0 | complete | 163.792 | 163.670 | 24 | False | 0 | 4.03 | 1.75 |
| 15 | 0 | complete | 166.217 | 166.100 | 24 | False | 0 | 3.59 | 4.12 |
| 16 | 0 | complete | 165.447 | 165.320 | 24 | False | 0 | 8.43 | 6.45 |
| 17 | 0 | complete | 164.491 | 164.370 | 24 | False | 0 | 6.15 | 2.39 |
| 18 | 0 | complete | 164.314 | 164.190 | 24 | False | 0 | 3.71 | 3.70 |
| 19 | 0 | complete | 167.041 | 166.920 | 24 | False | 0 | 5.80 | 5.77 |
