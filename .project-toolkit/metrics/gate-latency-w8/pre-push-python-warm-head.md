# Gate latency: pre-push (python)

- Commit: `b7f28162a92206bca69ba89ee3d3d609158bf647`
- Captured at: `2026-12-17T10:02:48.535422+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 8.45, 6.76, 5.17 (1/5/15 min); 0.18 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set4 b7f28162a92206bca69ba89ee3d3d609158bf647 refs/heads/w8/head-python-set4 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 55.727 | 60.148 | 54.761 | 60.963 |
| additions-advisory | job | 20 | 0.230 | 0.260 | 0.210 | 0.330 |
| bot-cascade-advisory | job | 20 | 0.660 | 1.290 | 0.570 | 1.430 |
| branch-config-prune-report | job | 20 | 0.210 | 0.230 | 0.190 | 0.270 |
| branch-context-policy | job | 20 | 0.220 | 0.240 | 0.190 | 0.240 |
| dash-prohibition | job | 20 | 0.910 | 1.060 | 0.840 | 1.140 |
| group (4) | group total (sum) | 20 | 0.480 | 0.480 | 0.470 | 0.490 |
| group (5) | group total (sum) | 20 | 24.650 | 25.350 | 24.140 | 27.170 |
| group (7) | group total (sum) | 20 | 36.360 | 40.110 | 35.480 | 42.260 |
| import-boundaries | job | 20 | 0.390 | 0.420 | 0.350 | 0.430 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.660 | 4.900 | 4.590 | 4.920 |
| placeholder-identity | job | 20 | 0.250 | 0.260 | 0.250 | 0.260 |
| planning-artifacts | job | 20 | 0.080 | 0.100 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 29.650 | 32.590 | 29.130 | 34.110 |
| push-ref-staleness | job | 20 | 0.440 | 0.720 | 0.390 | 1.230 |
| python-lint-advisory | job | 20 | 0.150 | 0.180 | 0.130 | 0.180 |
| python-type-check | job | 20 | 0.320 | 0.390 | 0.310 | 0.430 |
| python-unreachable-statements | job | 20 | 17.590 | 18.120 | 17.260 | 19.890 |
| python-unused-arguments | job | 20 | 0.760 | 0.780 | 0.720 | 0.810 |
| repair-packed-refs | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 7.070 | 8.000 | 6.910 | 8.040 |
| security-suppression-policy | job | 20 | 0.220 | 0.230 | 0.220 | 0.230 |
| worktree-gc-report | job | 20 | 5.090 | 6.320 | 4.630 | 6.510 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 55.875 | 55.750 | 24 | False | 0 | 5.92 | 8.45 |
| 1 | 0 | complete | 58.735 | 58.610 | 24 | False | 0 | 7.93 | 19.85 |
| 2 | 0 | complete | 55.680 | 55.550 | 24 | False | 0 | 9.05 | 10.41 |
| 3 | 0 | complete | 58.798 | 58.670 | 24 | False | 0 | 6.94 | 8.56 |
| 4 | 0 | complete | 55.534 | 55.410 | 24 | False | 0 | 6.85 | 12.15 |
| 5 | 0 | complete | 56.238 | 56.110 | 24 | False | 0 | 7.70 | 14.24 |
| 6 | 0 | complete | 57.659 | 57.530 | 24 | False | 0 | 7.24 | 18.49 |
| 7 | 0 | complete | 56.338 | 56.210 | 24 | False | 0 | 6.83 | 11.57 |
| 8 | 0 | complete | 55.389 | 55.260 | 24 | False | 0 | 8.30 | 10.82 |
| 9 | 0 | complete | 60.963 | 60.840 | 24 | False | 0 | 11.83 | 19.20 |
| 10 | 0 | complete | 60.148 | 60.020 | 24 | False | 0 | 14.41 | 14.03 |
| 11 | 0 | complete | 56.448 | 56.320 | 24 | False | 0 | 9.90 | 7.95 |
| 12 | 0 | complete | 54.847 | 54.720 | 24 | False | 0 | 2.29 | 3.84 |
| 13 | 0 | complete | 54.792 | 54.670 | 24 | False | 0 | 1.92 | 3.71 |
| 14 | 0 | complete | 56.276 | 56.150 | 24 | False | 0 | 1.97 | 3.42 |
| 15 | 0 | complete | 54.761 | 54.640 | 24 | False | 0 | 2.09 | 3.94 |
| 16 | 0 | complete | 54.965 | 54.840 | 24 | False | 0 | 1.44 | 4.88 |
| 17 | 0 | complete | 55.727 | 55.600 | 24 | False | 0 | 4.22 | 5.33 |
| 18 | 0 | complete | 54.778 | 54.660 | 24 | False | 0 | 1.94 | 3.80 |
| 19 | 0 | complete | 54.764 | 54.640 | 24 | False | 0 | 1.98 | 3.43 |
