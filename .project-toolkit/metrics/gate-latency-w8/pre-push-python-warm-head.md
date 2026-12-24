# Gate latency: pre-push (python)

- Commit: `d76feb8ccc5a2790b09d2fa2119af22c4f8be0cb`
- Captured at: `2026-12-24T11:01:41.244798+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 20.28, 16.77, 22.22 (1/5/15 min); 0.42 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set10 d76feb8ccc5a2790b09d2fa2119af22c4f8be0cb refs/heads/w8/head-python-set10 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 70.723 | 76.881 | 68.934 | 77.092 |
| additions-advisory | job | 20 | 0.250 | 0.280 | 0.230 | 0.310 |
| bot-cascade-advisory | job | 20 | 0.660 | 0.770 | 0.620 | 0.820 |
| branch-config-prune-report | job | 20 | 0.270 | 0.310 | 0.230 | 0.320 |
| branch-context-policy | job | 20 | 0.230 | 0.270 | 0.200 | 0.310 |
| dash-prohibition | job | 20 | 1.350 | 1.480 | 1.270 | 1.560 |
| group (4) | group total (sum) | 20 | 0.540 | 0.610 | 0.530 | 0.660 |
| group (5) | group total (sum) | 20 | 27.680 | 31.770 | 26.930 | 32.290 |
| group (7) | group total (sum) | 20 | 47.670 | 51.880 | 45.140 | 54.180 |
| import-boundaries | job | 20 | 0.480 | 0.580 | 0.440 | 0.610 |
| mutation-safety | job | 20 | 0.080 | 0.090 | 0.080 | 0.100 |
| path-normalization | job | 20 | 5.280 | 6.140 | 5.120 | 6.200 |
| placeholder-identity | job | 20 | 0.270 | 0.310 | 0.270 | 0.330 |
| planning-artifacts | job | 20 | 0.100 | 0.120 | 0.070 | 0.120 |
| pre-pr-validation | job | 20 | 36.660 | 39.370 | 35.410 | 39.770 |
| push-ref-staleness | job | 20 | 0.440 | 0.650 | 0.360 | 0.780 |
| python-lint-advisory | job | 20 | 0.160 | 0.200 | 0.140 | 0.200 |
| python-type-check | job | 20 | 0.370 | 0.420 | 0.340 | 0.440 |
| python-unreachable-statements | job | 20 | 19.450 | 22.240 | 18.760 | 22.810 |
| python-unused-arguments | job | 20 | 0.860 | 1.010 | 0.800 | 1.050 |
| repair-packed-refs | job | 20 | 0.070 | 0.070 | 0.070 | 0.080 |
| repo-health | job | 20 | 0.060 | 0.070 | 0.060 | 0.080 |
| security-scan | job | 20 | 13.140 | 14.030 | 12.690 | 14.890 |
| security-suppression-policy | job | 20 | 0.270 | 0.290 | 0.260 | 0.360 |
| worktree-gc-report | job | 20 | 9.080 | 11.290 | 7.980 | 12.620 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 73.151 | 72.990 | 24 | False | 0 | 9.11 | 20.28 |
| 1 | 0 | complete | 71.421 | 71.240 | 24 | False | 0 | 13.56 | 14.36 |
| 2 | 0 | complete | 69.049 | 68.890 | 24 | False | 0 | 8.96 | 15.05 |
| 3 | 0 | complete | 69.862 | 69.680 | 24 | False | 0 | 14.30 | 10.60 |
| 4 | 0 | complete | 71.162 | 71.010 | 24 | False | 0 | 3.36 | 11.46 |
| 5 | 0 | complete | 69.613 | 69.460 | 24 | False | 0 | 4.14 | 11.80 |
| 6 | 0 | complete | 77.092 | 76.870 | 24 | False | 0 | 6.19 | 14.26 |
| 7 | 0 | complete | 74.292 | 74.130 | 24 | False | 0 | 10.52 | 18.11 |
| 8 | 0 | complete | 76.881 | 76.710 | 24 | False | 0 | 14.73 | 24.47 |
| 9 | 0 | complete | 70.516 | 70.350 | 24 | False | 0 | 5.87 | 7.55 |
| 10 | 0 | complete | 70.723 | 70.570 | 24 | False | 0 | 6.35 | 11.73 |
| 11 | 0 | complete | 73.381 | 73.220 | 24 | False | 0 | 15.12 | 15.08 |
| 12 | 0 | complete | 69.058 | 68.900 | 24 | False | 0 | 12.42 | 10.37 |
| 13 | 0 | complete | 69.019 | 68.860 | 24 | False | 0 | 5.52 | 10.84 |
| 14 | 0 | complete | 69.445 | 69.290 | 24 | False | 0 | 15.97 | 16.26 |
| 15 | 0 | complete | 70.400 | 70.240 | 24 | False | 0 | 14.12 | 12.62 |
| 16 | 0 | complete | 73.421 | 73.230 | 24 | False | 0 | 15.84 | 17.14 |
| 17 | 0 | complete | 73.000 | 72.840 | 24 | False | 0 | 14.28 | 22.08 |
| 18 | 0 | complete | 72.775 | 72.610 | 24 | False | 0 | 14.11 | 15.32 |
| 19 | 0 | complete | 68.934 | 68.780 | 24 | False | 0 | 8.92 | 13.25 |

