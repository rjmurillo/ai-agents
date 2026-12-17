# Gate latency: pre-push (python)

- Commit: `67b4f3380e1d062fbb713958e8eaa1446fefbd00`
- Captured at: `2026-12-16T00:28:00.741424+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 4.73, 4.16, 5.08 (1/5/15 min); 0.10 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python 67b4f3380e1d062fbb713958e8eaa1446fefbd00 refs/heads/w8/head-python 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 55.240 | 61.635 | 54.721 | 62.241 |
| additions-advisory | job | 20 | 0.210 | 0.230 | 0.200 | 0.240 |
| bot-cascade-advisory | job | 20 | 0.640 | 0.810 | 0.590 | 0.850 |
| branch-config-prune-report | job | 20 | 0.210 | 0.220 | 0.180 | 0.230 |
| branch-context-policy | job | 20 | 0.220 | 0.240 | 0.200 | 0.240 |
| dash-prohibition | job | 20 | 0.880 | 0.930 | 0.810 | 0.950 |
| group (4) | group total (sum) | 20 | 0.480 | 0.490 | 0.470 | 0.490 |
| group (5) | group total (sum) | 20 | 24.740 | 26.360 | 24.550 | 29.860 |
| group (7) | group total (sum) | 20 | 36.690 | 38.510 | 36.220 | 46.380 |
| import-boundaries | job | 20 | 0.380 | 0.410 | 0.360 | 0.410 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.730 | 4.800 | 4.680 | 4.870 |
| placeholder-identity | job | 20 | 0.260 | 0.270 | 0.250 | 0.270 |
| planning-artifacts | job | 20 | 0.080 | 0.100 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 29.700 | 31.420 | 29.340 | 34.980 |
| push-ref-staleness | job | 20 | 0.420 | 0.490 | 0.370 | 0.800 |
| python-lint-advisory | job | 20 | 0.160 | 0.170 | 0.130 | 0.180 |
| python-type-check | job | 20 | 0.330 | 0.360 | 0.310 | 0.380 |
| python-unreachable-statements | job | 20 | 17.640 | 19.190 | 17.520 | 22.720 |
| python-unused-arguments | job | 20 | 0.780 | 0.800 | 0.760 | 0.800 |
| repair-packed-refs | job | 20 | 0.060 | 0.060 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| security-scan | job | 20 | 6.640 | 7.030 | 6.550 | 8.490 |
| security-suppression-policy | job | 20 | 0.220 | 0.230 | 0.220 | 0.230 |
| worktree-gc-report | job | 20 | 5.520 | 7.200 | 5.280 | 9.580 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 55.240 | 55.110 | 24 | False | 0 | 3.02 | 4.73 |
| 1 | 0 | complete | 55.170 | 55.030 | 24 | False | 0 | 4.34 | 4.65 |
| 2 | 0 | complete | 55.201 | 55.060 | 24 | False | 0 | 4.74 | 5.49 |
| 3 | 0 | complete | 62.241 | 62.100 | 24 | False | 0 | 2.23 | 16.48 |
| 4 | 0 | complete | 55.395 | 55.260 | 24 | False | 0 | 4.39 | 7.71 |
| 5 | 0 | complete | 55.065 | 54.930 | 24 | False | 0 | 5.22 | 10.76 |
| 6 | 0 | complete | 57.372 | 57.230 | 24 | False | 0 | 9.56 | 14.53 |
| 7 | 0 | complete | 54.761 | 54.620 | 24 | False | 0 | 3.39 | 8.02 |
| 8 | 0 | complete | 54.819 | 54.690 | 24 | False | 0 | 5.28 | 5.26 |
| 9 | 0 | complete | 55.443 | 55.310 | 24 | False | 0 | 2.48 | 4.40 |
| 10 | 0 | complete | 54.721 | 54.590 | 24 | False | 0 | 1.60 | 4.24 |
| 11 | 0 | complete | 55.021 | 54.890 | 24 | False | 0 | 4.24 | 5.34 |
| 12 | 0 | complete | 55.679 | 55.540 | 24 | False | 0 | 3.65 | 6.29 |
| 13 | 0 | complete | 55.110 | 54.970 | 24 | False | 0 | 7.66 | 6.65 |
| 14 | 0 | complete | 61.635 | 61.500 | 24 | False | 0 | 7.34 | 23.46 |
| 15 | 0 | complete | 57.836 | 57.700 | 24 | False | 0 | 3.78 | 8.65 |
| 16 | 0 | complete | 55.285 | 55.150 | 24 | False | 0 | 8.85 | 7.81 |
| 17 | 0 | complete | 55.486 | 55.350 | 24 | False | 0 | 11.14 | 7.91 |
| 18 | 0 | complete | 55.183 | 55.050 | 24 | False | 0 | 3.50 | 5.18 |
| 19 | 0 | complete | 55.351 | 55.210 | 24 | False | 0 | 3.15 | 6.96 |

