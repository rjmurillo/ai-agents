# Gate latency: pre-push (python)

- Commit: `d698877d76395dfd5c449b438f7eab8a2549b573`
- Captured at: `2026-12-17T20:27:53.739895+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 12.31, 5.55, 3.57 (1/5/15 min); 0.26 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set6b d698877d76395dfd5c449b438f7eab8a2549b573 refs/heads/w8/head-python-set6b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 55.202 | 57.858 | 54.723 | 59.380 |
| additions-advisory | job | 20 | 0.220 | 0.250 | 0.200 | 0.250 |
| bot-cascade-advisory | job | 20 | 0.640 | 0.790 | 0.580 | 0.810 |
| branch-config-prune-report | job | 20 | 0.200 | 0.220 | 0.180 | 0.230 |
| branch-context-policy | job | 20 | 0.210 | 0.230 | 0.190 | 0.240 |
| dash-prohibition | job | 20 | 0.920 | 1.000 | 0.880 | 1.010 |
| group (4) | group total (sum) | 20 | 0.480 | 0.500 | 0.470 | 0.500 |
| group (5) | group total (sum) | 20 | 24.440 | 24.940 | 24.280 | 25.280 |
| group (7) | group total (sum) | 20 | 35.710 | 38.380 | 35.150 | 39.740 |
| import-boundaries | job | 20 | 0.370 | 0.390 | 0.350 | 0.440 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.750 | 4.830 | 4.720 | 4.920 |
| placeholder-identity | job | 20 | 0.250 | 0.260 | 0.250 | 0.270 |
| planning-artifacts | job | 20 | 0.080 | 0.090 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 29.290 | 31.140 | 28.960 | 31.920 |
| push-ref-staleness | job | 20 | 0.430 | 0.800 | 0.370 | 2.560 |
| python-lint-advisory | job | 20 | 0.150 | 0.170 | 0.130 | 0.180 |
| python-type-check | job | 20 | 0.330 | 0.360 | 0.310 | 0.360 |
| python-unreachable-statements | job | 20 | 17.360 | 17.680 | 17.220 | 17.800 |
| python-unused-arguments | job | 20 | 0.760 | 0.780 | 0.720 | 0.820 |
| repair-packed-refs | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 7.340 | 8.140 | 7.270 | 8.340 |
| security-suppression-policy | job | 20 | 0.230 | 0.230 | 0.220 | 0.240 |
| worktree-gc-report | job | 20 | 4.830 | 5.540 | 4.670 | 5.990 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 55.047 | 54.920 | 24 | False | 0 | 1.79 | 12.31 |
| 1 | 0 | complete | 55.109 | 54.980 | 24 | False | 0 | 2.51 | 12.40 |
| 2 | 0 | complete | 55.054 | 54.930 | 24 | False | 0 | 2.17 | 8.18 |
| 3 | 0 | complete | 55.504 | 55.380 | 24 | False | 0 | 3.11 | 8.62 |
| 4 | 0 | complete | 59.380 | 59.250 | 24 | False | 0 | 9.95 | 13.26 |
| 5 | 0 | complete | 56.195 | 56.070 | 24 | False | 0 | 4.97 | 6.34 |
| 6 | 0 | complete | 55.098 | 54.970 | 24 | False | 0 | 2.76 | 5.54 |
| 7 | 0 | complete | 55.341 | 55.220 | 24 | False | 0 | 1.99 | 3.58 |
| 8 | 0 | complete | 54.723 | 54.600 | 24 | False | 0 | 1.65 | 3.47 |
| 9 | 0 | complete | 57.858 | 57.730 | 24 | False | 0 | 1.93 | 3.97 |
| 10 | 0 | complete | 55.069 | 54.940 | 24 | False | 0 | 1.50 | 4.01 |
| 11 | 0 | complete | 55.035 | 54.910 | 24 | False | 0 | 1.46 | 3.44 |
| 12 | 0 | complete | 56.539 | 56.420 | 24 | False | 0 | 1.94 | 3.77 |
| 13 | 0 | complete | 55.772 | 55.650 | 24 | False | 0 | 2.47 | 10.53 |
| 14 | 0 | complete | 55.056 | 54.930 | 24 | False | 0 | 2.72 | 4.55 |
| 15 | 0 | complete | 55.202 | 55.080 | 24 | False | 0 | 1.78 | 4.03 |
| 16 | 0 | complete | 57.729 | 57.600 | 24 | False | 0 | 7.94 | 9.89 |
| 17 | 0 | complete | 55.670 | 55.540 | 24 | False | 0 | 5.15 | 6.46 |
| 18 | 0 | complete | 55.230 | 55.100 | 24 | False | 0 | 5.50 | 5.17 |
| 19 | 0 | complete | 55.197 | 55.070 | 24 | False | 0 | 1.88 | 4.09 |
