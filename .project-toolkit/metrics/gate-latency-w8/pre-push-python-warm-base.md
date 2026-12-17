# Gate latency: pre-push (python)

- Commit: `c76ad0529d4c592fae11f8867cd5b4938a0294da`
- Captured at: `2026-12-16T00:27:05.014115+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.11, 3.87, 5.06 (1/5/15 min); 0.06 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python c76ad0529d4c592fae11f8867cd5b4938a0294da refs/heads/w8/base-python 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 168.428 | 173.471 | 166.938 | 173.884 |
| additions-advisory | job | 20 | 0.200 | 0.230 | 0.180 | 0.230 |
| bot-cascade-advisory | job | 20 | 0.650 | 0.700 | 0.590 | 0.720 |
| branch-config-prune-report | job | 20 | 0.210 | 0.230 | 0.180 | 0.230 |
| branch-context-policy | job | 20 | 0.220 | 0.230 | 0.190 | 0.240 |
| dash-prohibition | job | 20 | 0.680 | 0.760 | 0.630 | 1.280 |
| group (4) | group total (sum) | 20 | 0.460 | 0.470 | 0.450 | 0.470 |
| group (5) | group total (sum) | 20 | 24.540 | 25.280 | 24.380 | 26.220 |
| group (7) | group total (sum) | 20 | 152.660 | 157.310 | 151.080 | 158.390 |
| import-boundaries | job | 20 | 0.390 | 0.420 | 0.360 | 0.440 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.710 | 5.010 | 4.680 | 5.030 |
| placeholder-identity | job | 20 | 0.250 | 0.260 | 0.250 | 0.260 |
| planning-artifacts | job | 20 | 0.070 | 0.100 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 146.450 | 150.950 | 144.940 | 151.630 |
| push-ref-staleness | job | 20 | 0.410 | 0.480 | 0.350 | 0.580 |
| python-lint-advisory | job | 20 | 0.160 | 0.170 | 0.130 | 0.170 |
| python-type-check | job | 20 | 0.310 | 0.350 | 0.300 | 0.360 |
| python-unreachable-statements | job | 20 | 17.690 | 18.010 | 17.570 | 18.920 |
| python-unused-arguments | job | 20 | 0.790 | 0.800 | 0.760 | 0.800 |
| repair-packed-refs | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| security-scan | job | 20 | 3.220 | 3.290 | 3.170 | 3.490 |
| security-suppression-policy | job | 20 | 0.200 | 0.210 | 0.200 | 0.210 |
| worktree-gc-report | job | 20 | 4.720 | 5.110 | 4.610 | 5.220 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 168.428 | 168.290 | 24 | False | 0 | 4.88 | 3.11 |
| 1 | 0 | complete | 168.135 | 168.000 | 24 | False | 0 | 4.73 | 4.34 |
| 2 | 0 | complete | 170.473 | 170.340 | 24 | False | 0 | 4.65 | 4.74 |
| 3 | 0 | complete | 166.938 | 166.800 | 24 | False | 0 | 5.49 | 2.23 |
| 4 | 0 | complete | 167.987 | 167.850 | 24 | False | 0 | 13.45 | 2.94 |
| 5 | 0 | complete | 170.503 | 170.370 | 24 | False | 0 | 7.71 | 5.22 |
| 6 | 0 | complete | 172.494 | 172.360 | 24 | False | 0 | 10.76 | 10.04 |
| 7 | 0 | complete | 167.742 | 167.610 | 24 | False | 0 | 14.53 | 3.39 |
| 8 | 0 | complete | 168.947 | 168.810 | 24 | False | 0 | 8.02 | 5.28 |
| 9 | 0 | complete | 166.983 | 166.850 | 24 | False | 0 | 5.26 | 2.48 |
| 10 | 0 | complete | 168.014 | 167.870 | 24 | False | 0 | 4.40 | 1.60 |
| 11 | 0 | complete | 172.068 | 171.930 | 24 | False | 0 | 4.24 | 4.24 |
| 12 | 0 | complete | 168.225 | 168.090 | 24 | False | 0 | 5.34 | 3.62 |
| 13 | 0 | complete | 169.431 | 169.300 | 24 | False | 0 | 6.29 | 7.66 |
| 14 | 0 | complete | 169.233 | 169.100 | 24 | False | 0 | 6.65 | 7.34 |
| 15 | 0 | complete | 167.617 | 167.470 | 24 | False | 0 | 15.32 | 3.78 |
| 16 | 0 | complete | 173.471 | 173.330 | 24 | False | 0 | 11.12 | 8.85 |
| 17 | 0 | complete | 173.884 | 173.750 | 24 | False | 0 | 10.08 | 11.14 |
| 18 | 0 | complete | 168.344 | 168.210 | 24 | False | 0 | 7.91 | 3.50 |
| 19 | 0 | complete | 168.999 | 168.860 | 24 | False | 0 | 5.18 | 3.15 |

