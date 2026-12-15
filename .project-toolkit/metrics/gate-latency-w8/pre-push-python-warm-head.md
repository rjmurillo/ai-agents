# Gate latency: pre-push (python)

- Commit: `884c2d7f195af64df18a87ad14026e74948745df`
- Captured at: `2026-12-15T20:51:33.107744+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 6.21, 6.85, 7.88 (1/5/15 min); 0.13 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python 884c2d7f195af64df18a87ad14026e74948745df refs/heads/w8/head-python 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 55.699 | 63.807 | 54.735 | 71.900 |
| additions-advisory | job | 20 | 0.220 | 0.240 | 0.200 | 0.380 |
| bot-cascade-advisory | job | 20 | 0.660 | 0.730 | 0.600 | 0.890 |
| branch-config-prune-report | job | 20 | 0.200 | 0.250 | 0.180 | 0.380 |
| branch-context-policy | job | 20 | 0.210 | 0.250 | 0.200 | 0.280 |
| dash-prohibition | job | 20 | 0.860 | 1.040 | 0.790 | 1.070 |
| group (4) | group total (sum) | 20 | 0.480 | 0.500 | 0.470 | 0.560 |
| group (5) | group total (sum) | 20 | 24.760 | 31.590 | 24.560 | 38.480 |
| group (7) | group total (sum) | 20 | 37.360 | 40.800 | 36.260 | 45.090 |
| import-boundaries | job | 20 | 0.400 | 0.450 | 0.360 | 0.570 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 20 | 4.750 | 7.350 | 4.660 | 8.490 |
| placeholder-identity | job | 20 | 0.260 | 0.270 | 0.260 | 0.340 |
| planning-artifacts | job | 20 | 0.090 | 0.100 | 0.070 | 0.100 |
| pre-pr-validation | job | 20 | 30.080 | 33.430 | 29.380 | 37.430 |
| push-ref-staleness | job | 20 | 0.420 | 0.480 | 0.370 | 1.280 |
| python-lint-advisory | job | 20 | 0.160 | 0.180 | 0.130 | 0.320 |
| python-type-check | job | 20 | 0.330 | 0.360 | 0.310 | 0.540 |
| python-unreachable-statements | job | 20 | 17.700 | 21.260 | 17.590 | 26.710 |
| python-unused-arguments | job | 20 | 0.800 | 1.110 | 0.760 | 1.300 |
| repair-packed-refs | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.070 |
| security-scan | job | 20 | 6.520 | 6.680 | 6.400 | 7.740 |
| security-suppression-policy | job | 20 | 0.220 | 0.230 | 0.220 | 0.240 |
| worktree-gc-report | job | 20 | 5.640 | 6.340 | 4.870 | 7.160 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 55.898 | 55.760 | 24 | False | 0 | 3.96 | 6.21 |
| 1 | 0 | complete | 55.355 | 55.220 | 24 | False | 0 | 4.05 | 5.58 |
| 2 | 0 | complete | 55.152 | 55.020 | 24 | False | 0 | 3.80 | 4.82 |
| 3 | 0 | complete | 56.916 | 56.780 | 24 | False | 0 | 13.50 | 20.71 |
| 4 | 0 | complete | 55.795 | 55.650 | 24 | False | 0 | 5.53 | 10.92 |
| 5 | 0 | complete | 55.728 | 55.590 | 24 | False | 0 | 7.45 | 8.90 |
| 6 | 0 | complete | 71.900 | 71.760 | 24 | False | 0 | 3.38 | 30.67 |
| 7 | 0 | complete | 54.735 | 54.600 | 24 | False | 0 | 4.51 | 7.61 |
| 8 | 0 | complete | 55.699 | 55.560 | 24 | False | 0 | 6.96 | 12.69 |
| 9 | 0 | complete | 63.807 | 63.660 | 24 | False | 0 | 15.58 | 23.24 |
| 10 | 0 | complete | 56.263 | 56.120 | 24 | False | 0 | 13.85 | 11.36 |
| 11 | 0 | complete | 55.462 | 55.330 | 24 | False | 0 | 5.87 | 6.26 |
| 12 | 0 | complete | 55.585 | 55.450 | 24 | False | 0 | 5.78 | 6.43 |
| 13 | 0 | complete | 55.893 | 55.750 | 24 | False | 0 | 10.15 | 12.17 |
| 14 | 0 | complete | 55.190 | 55.050 | 24 | False | 0 | 6.52 | 6.81 |
| 15 | 0 | complete | 55.845 | 55.710 | 24 | False | 0 | 5.46 | 12.70 |
| 16 | 0 | complete | 55.563 | 55.420 | 24 | False | 0 | 6.95 | 8.66 |
| 17 | 0 | complete | 58.300 | 58.150 | 24 | False | 0 | 5.56 | 17.47 |
| 18 | 0 | complete | 54.917 | 54.780 | 24 | False | 0 | 4.71 | 7.31 |
| 19 | 0 | complete | 55.011 | 54.880 | 24 | False | 0 | 2.04 | 4.04 |

