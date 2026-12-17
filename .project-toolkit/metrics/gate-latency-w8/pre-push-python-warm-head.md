# Gate latency: pre-push (python)

- Commit: `910e70986c1799693280d8c6b2e6fa654d403d71`
- Captured at: `2026-12-17T05:56:20.182288+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 5.09, 4.03, 4.25 (1/5/15 min); 0.11 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set3c 910e70986c1799693280d8c6b2e6fa654d403d71 refs/heads/w8/head-python-set3c 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 54.967 | 56.529 | 54.307 | 58.163 |
| additions-advisory | job | 20 | 0.220 | 0.240 | 0.200 | 0.240 |
| bot-cascade-advisory | job | 20 | 0.640 | 0.900 | 0.580 | 0.900 |
| branch-config-prune-report | job | 20 | 0.200 | 0.220 | 0.180 | 0.220 |
| branch-context-policy | job | 20 | 0.220 | 0.230 | 0.190 | 0.230 |
| dash-prohibition | job | 20 | 0.910 | 0.960 | 0.850 | 1.000 |
| group (4) | group total (sum) | 20 | 0.480 | 0.490 | 0.470 | 0.610 |
| group (5) | group total (sum) | 20 | 24.360 | 25.700 | 24.030 | 25.780 |
| group (7) | group total (sum) | 20 | 35.830 | 37.330 | 35.260 | 38.110 |
| import-boundaries | job | 20 | 0.390 | 0.400 | 0.350 | 0.450 |
| mutation-safety | job | 20 | 0.070 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.650 | 4.950 | 4.590 | 5.050 |
| placeholder-identity | job | 20 | 0.250 | 0.260 | 0.250 | 0.310 |
| planning-artifacts | job | 20 | 0.080 | 0.090 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 29.420 | 30.420 | 28.990 | 31.050 |
| push-ref-staleness | job | 20 | 0.420 | 0.660 | 0.350 | 0.730 |
| python-lint-advisory | job | 20 | 0.150 | 0.170 | 0.130 | 0.170 |
| python-type-check | job | 20 | 0.320 | 0.350 | 0.310 | 0.360 |
| python-unreachable-statements | job | 20 | 17.380 | 18.210 | 17.140 | 18.300 |
| python-unused-arguments | job | 20 | 0.760 | 0.860 | 0.720 | 0.880 |
| repair-packed-refs | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 6.970 | 7.240 | 6.870 | 7.360 |
| security-suppression-policy | job | 20 | 0.220 | 0.240 | 0.220 | 0.300 |
| worktree-gc-report | job | 20 | 4.860 | 5.230 | 4.720 | 5.250 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 54.510 | 54.390 | 24 | False | 0 | 2.82 | 5.09 |
| 1 | 0 | complete | 54.523 | 54.400 | 24 | False | 0 | 2.02 | 8.99 |
| 2 | 0 | complete | 55.586 | 55.460 | 24 | False | 0 | 8.09 | 7.78 |
| 3 | 0 | complete | 56.051 | 55.930 | 24 | False | 0 | 3.44 | 6.94 |
| 4 | 0 | complete | 54.967 | 54.840 | 24 | False | 0 | 3.03 | 6.12 |
| 5 | 0 | complete | 54.911 | 54.790 | 24 | False | 0 | 5.98 | 7.63 |
| 6 | 0 | complete | 56.529 | 56.400 | 24 | False | 0 | 3.83 | 16.01 |
| 7 | 0 | complete | 58.163 | 58.040 | 24 | False | 0 | 4.34 | 9.15 |
| 8 | 0 | complete | 55.401 | 55.280 | 24 | False | 0 | 6.82 | 7.31 |
| 9 | 0 | complete | 54.889 | 54.770 | 24 | False | 0 | 6.47 | 6.50 |
| 10 | 0 | complete | 54.314 | 54.190 | 24 | False | 0 | 2.63 | 4.02 |
| 11 | 0 | complete | 55.088 | 54.970 | 24 | False | 0 | 3.19 | 4.63 |
| 12 | 0 | complete | 54.964 | 54.840 | 24 | False | 0 | 9.87 | 9.16 |
| 13 | 0 | complete | 54.649 | 54.530 | 24 | False | 0 | 2.41 | 4.03 |
| 14 | 0 | complete | 54.307 | 54.190 | 24 | False | 0 | 1.69 | 3.82 |
| 15 | 0 | complete | 56.431 | 56.310 | 24 | False | 0 | 4.12 | 8.43 |
| 16 | 0 | complete | 55.155 | 55.030 | 24 | False | 0 | 6.45 | 6.15 |
| 17 | 0 | complete | 54.972 | 54.850 | 24 | False | 0 | 2.39 | 3.95 |
| 18 | 0 | complete | 54.893 | 54.770 | 24 | False | 0 | 3.70 | 5.00 |
| 19 | 0 | complete | 55.048 | 54.920 | 24 | False | 0 | 5.77 | 7.61 |
