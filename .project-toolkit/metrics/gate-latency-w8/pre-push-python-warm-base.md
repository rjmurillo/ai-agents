# Gate latency: pre-push (python)

- Commit: `594a34806bae46eb7dcbb4ef8831e12942f851eb`
- Captured at: `2026-12-23T23:53:39.610091+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 17.71, 12.38, 10.16 (1/5/15 min); 0.37 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set9b 594a34806bae46eb7dcbb4ef8831e12942f851eb refs/heads/w8/base-python-set9b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 180.291 | 185.849 | 178.244 | 190.455 |
| additions-advisory | job | 20 | 0.210 | 0.230 | 0.180 | 0.230 |
| bot-cascade-advisory | job | 20 | 0.670 | 1.030 | 0.620 | 1.450 |
| branch-config-prune-report | job | 20 | 0.260 | 0.280 | 0.230 | 0.310 |
| branch-context-policy | job | 20 | 0.230 | 0.250 | 0.190 | 0.260 |
| dash-prohibition | job | 20 | 0.720 | 0.840 | 0.650 | 1.060 |
| group (4) | group total (sum) | 20 | 0.470 | 0.490 | 0.460 | 0.500 |
| group (5) | group total (sum) | 20 | 26.120 | 27.110 | 25.770 | 28.270 |
| group (7) | group total (sum) | 20 | 165.570 | 171.060 | 163.390 | 176.480 |
| import-boundaries | job | 20 | 0.450 | 0.510 | 0.410 | 0.540 |
| mutation-safety | job | 20 | 0.080 | 0.100 | 0.080 | 0.110 |
| path-normalization | job | 20 | 5.160 | 5.320 | 5.080 | 5.470 |
| placeholder-identity | job | 20 | 0.260 | 0.260 | 0.250 | 0.260 |
| planning-artifacts | job | 20 | 0.080 | 0.110 | 0.060 | 0.120 |
| pre-pr-validation | job | 20 | 157.140 | 162.750 | 155.260 | 167.060 |
| push-ref-staleness | job | 20 | 0.440 | 1.100 | 0.370 | 1.610 |
| python-lint-advisory | job | 20 | 0.170 | 0.190 | 0.130 | 0.190 |
| python-type-check | job | 20 | 0.320 | 0.350 | 0.300 | 0.360 |
| python-unreachable-statements | job | 20 | 18.630 | 19.410 | 18.390 | 20.200 |
| python-unused-arguments | job | 20 | 0.850 | 0.910 | 0.810 | 0.940 |
| repair-packed-refs | job | 20 | 0.070 | 0.070 | 0.070 | 0.080 |
| repo-health | job | 20 | 0.070 | 0.080 | 0.060 | 0.080 |
| security-scan | job | 20 | 3.370 | 3.500 | 3.300 | 4.390 |
| security-suppression-policy | job | 20 | 0.210 | 0.230 | 0.210 | 0.240 |
| worktree-gc-report | job | 20 | 6.750 | 7.740 | 6.470 | 8.110 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 190.455 | 190.300 | 24 | False | 0 | 10.18 | 17.71 |
| 1 | 0 | complete | 184.994 | 184.820 | 24 | False | 0 | 13.68 | 9.45 |
| 2 | 0 | complete | 181.802 | 181.650 | 24 | False | 0 | 15.36 | 6.59 |
| 3 | 0 | complete | 181.848 | 181.690 | 24 | False | 0 | 12.53 | 6.39 |
| 4 | 0 | complete | 184.479 | 184.330 | 24 | False | 0 | 7.35 | 10.00 |
| 5 | 0 | complete | 179.945 | 179.790 | 24 | False | 0 | 10.06 | 3.82 |
| 6 | 0 | complete | 180.064 | 179.900 | 24 | False | 0 | 10.81 | 3.87 |
| 7 | 0 | complete | 178.846 | 178.680 | 24 | False | 0 | 7.47 | 2.40 |
| 8 | 0 | complete | 178.396 | 178.240 | 24 | False | 0 | 4.67 | 2.30 |
| 9 | 0 | complete | 183.728 | 183.570 | 24 | False | 0 | 6.97 | 6.61 |
| 10 | 0 | complete | 181.370 | 181.210 | 24 | False | 0 | 9.50 | 4.37 |
| 11 | 0 | complete | 184.028 | 183.870 | 24 | False | 0 | 10.18 | 3.04 |
| 12 | 0 | complete | 178.244 | 178.090 | 24 | False | 0 | 8.62 | 3.15 |
| 13 | 0 | complete | 181.652 | 181.500 | 24 | False | 0 | 6.95 | 7.05 |
| 14 | 0 | complete | 180.188 | 180.020 | 24 | False | 0 | 12.14 | 4.15 |
| 15 | 0 | complete | 178.877 | 178.720 | 24 | False | 0 | 8.03 | 3.57 |
| 16 | 0 | complete | 180.291 | 180.140 | 24 | False | 0 | 5.36 | 2.23 |
| 17 | 0 | complete | 178.652 | 178.500 | 24 | False | 0 | 5.00 | 2.32 |
| 18 | 0 | complete | 179.849 | 179.690 | 24 | False | 0 | 5.61 | 3.48 |
| 19 | 0 | complete | 185.849 | 185.690 | 24 | False | 0 | 7.04 | 10.63 |

