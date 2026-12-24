# Gate latency: pre-push (python)

- Commit: `8630fb17e9fb82e357fd78c4a6f5b98c7445b2b5`
- Captured at: `2026-12-23T23:55:02.711109+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 13.68, 12.12, 10.24 (1/5/15 min); 0.28 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set9b 8630fb17e9fb82e357fd78c4a6f5b98c7445b2b5 refs/heads/w8/head-python-set9b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 65.688 | 67.481 | 64.523 | 68.368 |
| additions-advisory | job | 20 | 0.250 | 0.300 | 0.210 | 0.330 |
| bot-cascade-advisory | job | 20 | 0.650 | 0.810 | 0.590 | 0.970 |
| branch-config-prune-report | job | 20 | 0.270 | 0.290 | 0.240 | 0.290 |
| branch-context-policy | job | 20 | 0.230 | 0.250 | 0.190 | 0.260 |
| dash-prohibition | job | 20 | 1.270 | 1.410 | 1.230 | 1.420 |
| group (4) | group total (sum) | 20 | 0.530 | 0.540 | 0.520 | 0.540 |
| group (5) | group total (sum) | 20 | 26.640 | 27.490 | 26.290 | 28.160 |
| group (7) | group total (sum) | 20 | 43.520 | 46.320 | 42.520 | 46.820 |
| import-boundaries | job | 20 | 0.460 | 0.480 | 0.420 | 0.480 |
| mutation-safety | job | 20 | 0.080 | 0.090 | 0.080 | 0.110 |
| path-normalization | job | 20 | 5.170 | 5.380 | 5.100 | 5.750 |
| placeholder-identity | job | 20 | 0.270 | 0.270 | 0.260 | 0.270 |
| planning-artifacts | job | 20 | 0.090 | 0.110 | 0.060 | 0.110 |
| pre-pr-validation | job | 20 | 34.160 | 35.950 | 33.550 | 36.160 |
| push-ref-staleness | job | 20 | 0.420 | 0.560 | 0.380 | 1.200 |
| python-lint-advisory | job | 20 | 0.160 | 0.180 | 0.130 | 0.180 |
| python-type-check | job | 20 | 0.370 | 0.410 | 0.330 | 0.450 |
| python-unreachable-statements | job | 20 | 18.570 | 19.290 | 18.270 | 19.380 |
| python-unused-arguments | job | 20 | 0.850 | 0.880 | 0.830 | 0.890 |
| repair-packed-refs | job | 20 | 0.070 | 0.080 | 0.060 | 0.080 |
| repo-health | job | 20 | 0.070 | 0.080 | 0.060 | 0.080 |
| security-scan | job | 20 | 11.330 | 11.480 | 11.180 | 11.870 |
| security-suppression-policy | job | 20 | 0.260 | 0.270 | 0.250 | 0.270 |
| worktree-gc-report | job | 20 | 7.530 | 8.430 | 7.270 | 8.890 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 67.390 | 67.230 | 24 | False | 0 | 14.77 | 13.68 |
| 1 | 0 | complete | 68.368 | 68.200 | 24 | False | 0 | 9.89 | 18.67 |
| 2 | 0 | complete | 65.089 | 64.940 | 24 | False | 0 | 6.59 | 12.53 |
| 3 | 0 | complete | 67.481 | 67.320 | 24 | False | 0 | 6.39 | 7.35 |
| 4 | 0 | complete | 65.778 | 65.610 | 24 | False | 0 | 10.00 | 10.06 |
| 5 | 0 | complete | 66.984 | 66.820 | 24 | False | 0 | 3.60 | 10.81 |
| 6 | 0 | complete | 65.066 | 64.900 | 24 | False | 0 | 3.87 | 7.47 |
| 7 | 0 | complete | 64.833 | 64.680 | 24 | False | 0 | 2.40 | 4.67 |
| 8 | 0 | complete | 65.857 | 65.690 | 24 | False | 0 | 2.30 | 6.97 |
| 9 | 0 | complete | 66.328 | 66.170 | 24 | False | 0 | 6.61 | 9.50 |
| 10 | 0 | complete | 67.348 | 67.190 | 24 | False | 0 | 4.37 | 10.18 |
| 11 | 0 | complete | 64.523 | 64.340 | 24 | False | 0 | 3.04 | 8.62 |
| 12 | 0 | complete | 65.314 | 65.160 | 24 | False | 0 | 3.30 | 6.95 |
| 13 | 0 | complete | 65.688 | 65.520 | 24 | False | 0 | 7.05 | 12.14 |
| 14 | 0 | complete | 64.850 | 64.680 | 24 | False | 0 | 3.89 | 8.03 |
| 15 | 0 | complete | 64.670 | 64.490 | 24 | False | 0 | 3.36 | 5.36 |
| 16 | 0 | complete | 64.828 | 64.670 | 24 | False | 0 | 2.23 | 5.00 |
| 17 | 0 | complete | 65.946 | 65.790 | 24 | False | 0 | 2.32 | 5.61 |
| 18 | 0 | complete | 65.268 | 65.100 | 24 | False | 0 | 3.48 | 7.04 |
| 19 | 0 | complete | 66.203 | 66.040 | 24 | False | 0 | 10.63 | 12.92 |

