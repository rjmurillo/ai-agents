# Gate latency: pre-push (python)

- Commit: `f98ac75f049bcf89b989fb1996ce364b82cfa5eb`
- Captured at: `2026-12-24T21:28:13.196062+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 27.39, 15.77, 14.54 (1/5/15 min); 0.57 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set11 f98ac75f049bcf89b989fb1996ce364b82cfa5eb refs/heads/w8/head-python-set11 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 73.368 | 80.426 | 69.470 | 80.643 |
| additions-advisory | job | 20 | 0.250 | 0.290 | 0.230 | 0.290 |
| bot-cascade-advisory | job | 20 | 0.640 | 0.720 | 0.580 | 0.750 |
| branch-config-prune-report | job | 20 | 0.260 | 0.280 | 0.240 | 0.300 |
| branch-context-policy | job | 20 | 0.240 | 0.260 | 0.200 | 0.260 |
| dash-prohibition | job | 20 | 1.400 | 1.440 | 1.310 | 1.570 |
| group (4) | group total (sum) | 20 | 0.550 | 0.560 | 0.530 | 0.680 |
| group (5) | group total (sum) | 20 | 27.930 | 29.180 | 27.110 | 30.350 |
| group (7) | group total (sum) | 20 | 50.300 | 54.140 | 45.960 | 58.500 |
| import-boundaries | job | 20 | 0.480 | 0.540 | 0.450 | 0.540 |
| mutation-safety | job | 20 | 0.080 | 0.090 | 0.080 | 0.090 |
| path-normalization | job | 20 | 5.300 | 5.810 | 5.190 | 5.900 |
| placeholder-identity | job | 20 | 0.280 | 0.290 | 0.270 | 0.320 |
| planning-artifacts | job | 20 | 0.090 | 0.110 | 0.060 | 0.110 |
| pre-pr-validation | job | 20 | 38.630 | 41.290 | 36.200 | 44.970 |
| push-ref-staleness | job | 20 | 0.400 | 0.500 | 0.330 | 1.170 |
| python-lint-advisory | job | 20 | 0.160 | 0.170 | 0.140 | 0.180 |
| python-type-check | job | 20 | 0.370 | 0.420 | 0.350 | 0.430 |
| python-unreachable-statements | job | 20 | 19.580 | 20.490 | 19.010 | 21.760 |
| python-unused-arguments | job | 20 | 0.860 | 0.920 | 0.830 | 0.930 |
| repair-packed-refs | job | 20 | 0.070 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| security-scan | job | 20 | 13.330 | 13.810 | 12.990 | 18.900 |
| security-suppression-policy | job | 20 | 0.270 | 0.280 | 0.260 | 0.350 |
| worktree-gc-report | job | 20 | 9.870 | 12.290 | 8.160 | 13.010 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 80.426 | 80.260 | 24 | False | 0 | 10.29 | 27.39 |
| 1 | 0 | complete | 74.328 | 74.160 | 24 | False | 0 | 14.87 | 16.68 |
| 2 | 0 | complete | 71.432 | 71.270 | 24 | False | 0 | 15.30 | 13.55 |
| 3 | 0 | complete | 75.582 | 75.420 | 24 | False | 0 | 14.47 | 20.43 |
| 4 | 0 | complete | 71.473 | 71.310 | 24 | False | 0 | 10.59 | 12.30 |
| 5 | 0 | complete | 70.160 | 70.000 | 24 | False | 0 | 6.77 | 15.79 |
| 6 | 0 | complete | 72.947 | 72.780 | 24 | False | 0 | 14.75 | 22.47 |
| 7 | 0 | complete | 74.114 | 73.950 | 24 | False | 0 | 11.87 | 19.58 |
| 8 | 0 | complete | 74.192 | 74.020 | 24 | False | 0 | 11.46 | 14.98 |
| 9 | 0 | complete | 70.960 | 70.800 | 24 | False | 0 | 13.68 | 13.62 |
| 10 | 0 | complete | 74.517 | 74.350 | 24 | False | 0 | 14.79 | 18.97 |
| 11 | 0 | complete | 70.013 | 69.860 | 24 | False | 0 | 7.97 | 9.13 |
| 12 | 0 | complete | 69.470 | 69.310 | 24 | False | 0 | 4.17 | 8.84 |
| 13 | 0 | complete | 80.643 | 80.480 | 24 | False | 0 | 14.50 | 17.46 |
| 14 | 0 | complete | 74.031 | 73.870 | 24 | False | 0 | 15.73 | 12.94 |
| 15 | 0 | complete | 73.639 | 73.480 | 24 | False | 0 | 4.53 | 16.28 |
| 16 | 0 | complete | 71.783 | 71.620 | 24 | False | 0 | 13.95 | 11.67 |
| 17 | 0 | complete | 73.368 | 73.200 | 24 | False | 0 | 14.91 | 15.66 |
| 18 | 0 | complete | 73.436 | 73.270 | 24 | False | 0 | 13.52 | 11.19 |
| 19 | 0 | complete | 72.924 | 72.770 | 24 | False | 0 | 6.90 | 19.31 |

