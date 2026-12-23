# Gate latency: pre-push (python)

- Commit: `e27da35e4aa9f6b54f1a5c9f6daa5b86a3b8684d`
- Captured at: `2026-12-23T09:06:18.847947+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 5.54, 3.92, 2.51 (1/5/15 min); 0.12 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set8 e27da35e4aa9f6b54f1a5c9f6daa5b86a3b8684d refs/heads/w8/head-python-set8 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 62.149 | 63.255 | 61.748 | 64.539 |
| additions-advisory | job | 20 | 0.240 | 0.270 | 0.210 | 0.280 |
| bot-cascade-advisory | job | 20 | 0.690 | 0.790 | 0.600 | 0.860 |
| branch-config-prune-report | job | 20 | 0.260 | 0.290 | 0.230 | 0.290 |
| branch-context-policy | job | 20 | 0.210 | 0.260 | 0.190 | 0.270 |
| dash-prohibition | job | 20 | 1.250 | 1.340 | 1.180 | 1.350 |
| group (4) | group total (sum) | 20 | 0.520 | 0.530 | 0.510 | 0.530 |
| group (5) | group total (sum) | 20 | 26.400 | 26.540 | 26.130 | 26.620 |
| group (7) | group total (sum) | 20 | 40.520 | 41.300 | 40.220 | 41.350 |
| import-boundaries | job | 20 | 0.440 | 0.490 | 0.410 | 0.500 |
| mutation-safety | job | 20 | 0.080 | 0.090 | 0.080 | 0.090 |
| path-normalization | job | 20 | 5.100 | 5.160 | 5.050 | 5.190 |
| placeholder-identity | job | 20 | 0.260 | 0.270 | 0.260 | 0.270 |
| planning-artifacts | job | 20 | 0.080 | 0.100 | 0.060 | 0.110 |
| pre-pr-validation | job | 20 | 31.530 | 32.110 | 31.380 | 32.160 |
| push-ref-staleness | job | 20 | 0.450 | 0.730 | 0.370 | 0.730 |
| python-lint-advisory | job | 20 | 0.160 | 0.190 | 0.130 | 0.190 |
| python-type-check | job | 20 | 0.350 | 0.390 | 0.320 | 0.390 |
| python-unreachable-statements | job | 20 | 18.420 | 18.530 | 18.170 | 18.650 |
| python-unused-arguments | job | 20 | 0.860 | 0.890 | 0.820 | 0.890 |
| repair-packed-refs | job | 20 | 0.070 | 0.080 | 0.060 | 0.090 |
| repo-health | job | 20 | 0.070 | 0.080 | 0.060 | 0.080 |
| security-scan | job | 20 | 10.800 | 11.160 | 10.640 | 13.050 |
| security-suppression-policy | job | 20 | 0.260 | 0.260 | 0.250 | 0.270 |
| worktree-gc-report | job | 20 | 7.240 | 7.480 | 7.050 | 7.500 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 62.290 | 62.140 | 24 | False | 0 | 2.30 | 5.54 |
| 1 | 0 | complete | 62.699 | 62.530 | 24 | False | 0 | 2.53 | 5.29 |
| 2 | 0 | complete | 62.330 | 62.170 | 24 | False | 0 | 2.20 | 6.05 |
| 3 | 0 | complete | 62.206 | 62.050 | 24 | False | 0 | 2.59 | 5.69 |
| 4 | 0 | complete | 62.003 | 61.850 | 24 | False | 0 | 1.93 | 9.03 |
| 5 | 0 | complete | 62.230 | 62.070 | 24 | False | 0 | 2.24 | 5.43 |
| 6 | 0 | complete | 63.255 | 63.090 | 24 | False | 0 | 1.76 | 12.52 |
| 7 | 0 | complete | 61.928 | 61.770 | 24 | False | 0 | 2.49 | 5.70 |
| 8 | 0 | complete | 64.539 | 64.380 | 24 | False | 0 | 1.83 | 9.20 |
| 9 | 0 | complete | 61.748 | 61.590 | 24 | False | 0 | 2.20 | 4.84 |
| 10 | 0 | complete | 62.100 | 61.940 | 24 | False | 0 | 2.24 | 4.36 |
| 11 | 0 | complete | 62.000 | 61.840 | 24 | False | 0 | 4.12 | 6.79 |
| 12 | 0 | complete | 62.054 | 61.900 | 24 | False | 0 | 1.78 | 9.76 |
| 13 | 0 | complete | 61.792 | 61.630 | 24 | False | 0 | 2.37 | 6.58 |
| 14 | 0 | complete | 61.938 | 61.780 | 24 | False | 0 | 1.76 | 5.78 |
| 15 | 0 | complete | 62.434 | 62.270 | 24 | False | 0 | 2.00 | 4.29 |
| 16 | 0 | complete | 62.536 | 62.380 | 24 | False | 0 | 1.68 | 4.36 |
| 17 | 0 | complete | 62.590 | 62.440 | 24 | False | 0 | 2.93 | 7.38 |
| 18 | 0 | complete | 62.149 | 61.990 | 24 | False | 0 | 2.07 | 4.95 |
| 19 | 0 | complete | 62.136 | 61.980 | 24 | False | 0 | 1.52 | 4.37 |

