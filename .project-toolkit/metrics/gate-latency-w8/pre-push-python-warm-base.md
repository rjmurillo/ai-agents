# Gate latency: pre-push (python)

- Commit: `0bb1e6f0cd385093124379c78b5a2c92ce4842d4`
- Captured at: `2026-12-15T20:50:36.718870+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.96, 6.77, 7.94 (1/5/15 min); 0.08 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python 0bb1e6f0cd385093124379c78b5a2c92ce4842d4 refs/heads/w8/base-python 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 170.249 | 179.094 | 167.186 | 185.740 |
| additions-advisory | job | 20 | 0.210 | 0.230 | 0.190 | 0.230 |
| bot-cascade-advisory | job | 20 | 0.660 | 0.710 | 0.580 | 0.750 |
| branch-config-prune-report | job | 20 | 0.200 | 0.230 | 0.180 | 0.260 |
| branch-context-policy | job | 20 | 0.220 | 0.250 | 0.190 | 0.250 |
| dash-prohibition | job | 20 | 0.680 | 0.720 | 0.630 | 0.720 |
| group (4) | group total (sum) | 20 | 0.460 | 0.480 | 0.460 | 0.490 |
| group (5) | group total (sum) | 20 | 24.680 | 25.120 | 24.360 | 33.400 |
| group (7) | group total (sum) | 20 | 154.340 | 162.710 | 151.970 | 163.160 |
| import-boundaries | job | 20 | 0.390 | 0.420 | 0.370 | 0.420 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 20 | 4.720 | 4.880 | 4.670 | 4.960 |
| placeholder-identity | job | 20 | 0.260 | 0.260 | 0.250 | 0.260 |
| planning-artifacts | job | 20 | 0.090 | 0.110 | 0.070 | 0.110 |
| pre-pr-validation | job | 20 | 147.980 | 156.270 | 145.180 | 156.670 |
| push-ref-staleness | job | 20 | 0.420 | 0.600 | 0.360 | 0.750 |
| python-lint-advisory | job | 20 | 0.170 | 0.180 | 0.130 | 0.190 |
| python-type-check | job | 20 | 0.320 | 0.350 | 0.300 | 0.360 |
| python-unreachable-statements | job | 20 | 17.760 | 18.210 | 17.580 | 26.370 |
| python-unused-arguments | job | 20 | 0.790 | 0.810 | 0.760 | 0.850 |
| repair-packed-refs | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 3.250 | 4.900 | 3.170 | 6.490 |
| security-suppression-policy | job | 20 | 0.210 | 0.210 | 0.200 | 0.220 |
| worktree-gc-report | job | 20 | 4.830 | 5.310 | 4.630 | 5.680 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 170.956 | 170.820 | 24 | False | 0 | 11.50 | 3.96 |
| 1 | 0 | complete | 170.011 | 169.870 | 24 | False | 0 | 6.21 | 4.05 |
| 2 | 0 | complete | 168.416 | 168.280 | 24 | False | 0 | 5.58 | 3.80 |
| 3 | 0 | complete | 178.763 | 178.620 | 24 | False | 0 | 4.82 | 13.50 |
| 4 | 0 | complete | 172.596 | 172.460 | 24 | False | 0 | 14.26 | 5.53 |
| 5 | 0 | complete | 185.740 | 185.600 | 24 | False | 0 | 14.71 | 7.45 |
| 6 | 0 | complete | 170.249 | 170.110 | 24 | False | 0 | 8.90 | 3.38 |
| 7 | 0 | complete | 169.889 | 169.750 | 24 | False | 0 | 14.68 | 4.51 |
| 8 | 0 | complete | 172.770 | 172.630 | 24 | False | 0 | 7.61 | 6.96 |
| 9 | 0 | complete | 174.623 | 174.480 | 24 | False | 0 | 12.69 | 15.58 |
| 10 | 0 | complete | 179.094 | 178.960 | 24 | False | 0 | 15.04 | 13.85 |
| 11 | 0 | complete | 169.440 | 169.300 | 24 | False | 0 | 11.36 | 5.87 |
| 12 | 0 | complete | 168.780 | 168.640 | 24 | False | 0 | 6.26 | 5.78 |
| 13 | 0 | complete | 172.124 | 171.980 | 24 | False | 0 | 6.16 | 10.15 |
| 14 | 0 | complete | 174.103 | 173.970 | 24 | False | 0 | 12.17 | 6.52 |
| 15 | 0 | complete | 171.695 | 171.560 | 24 | False | 0 | 6.81 | 5.46 |
| 16 | 0 | complete | 169.789 | 169.650 | 24 | False | 0 | 12.70 | 6.95 |
| 17 | 0 | complete | 169.694 | 169.560 | 24 | False | 0 | 8.66 | 5.56 |
| 18 | 0 | complete | 169.258 | 169.120 | 24 | False | 0 | 14.12 | 4.71 |
| 19 | 0 | complete | 167.186 | 167.050 | 24 | False | 0 | 5.31 | 2.04 |

