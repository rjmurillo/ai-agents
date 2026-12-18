# Gate latency: pre-push (python)

- Commit: `4d815c7226240c9d37f5bb9b0c5cf3b3e4896eab`
- Captured at: `2026-12-18T00:19:04.581402+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 4.59, 4.06, 5.34 (1/5/15 min); 0.10 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set7 4d815c7226240c9d37f5bb9b0c5cf3b3e4896eab refs/heads/w8/head-python-set7 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 55.072 | 55.645 | 54.699 | 56.252 |
| additions-advisory | job | 20 | 0.220 | 0.240 | 0.200 | 0.240 |
| bot-cascade-advisory | job | 20 | 0.630 | 0.720 | 0.560 | 1.120 |
| branch-config-prune-report | job | 20 | 0.200 | 0.220 | 0.180 | 0.220 |
| branch-context-policy | job | 20 | 0.210 | 0.230 | 0.190 | 0.230 |
| dash-prohibition | job | 20 | 0.880 | 0.920 | 0.840 | 0.960 |
| group (4) | group total (sum) | 20 | 0.480 | 0.480 | 0.470 | 0.480 |
| group (5) | group total (sum) | 20 | 24.370 | 24.480 | 24.260 | 24.500 |
| group (7) | group total (sum) | 20 | 35.470 | 35.840 | 35.110 | 36.020 |
| import-boundaries | job | 20 | 0.370 | 0.390 | 0.350 | 0.400 |
| mutation-safety | job | 20 | 0.070 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.750 | 4.800 | 4.710 | 4.800 |
| placeholder-identity | job | 20 | 0.250 | 0.250 | 0.250 | 0.260 |
| planning-artifacts | job | 20 | 0.080 | 0.100 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 29.120 | 29.290 | 28.830 | 29.710 |
| push-ref-staleness | job | 20 | 0.420 | 0.470 | 0.370 | 0.670 |
| python-lint-advisory | job | 20 | 0.150 | 0.170 | 0.140 | 0.170 |
| python-type-check | job | 20 | 0.330 | 0.340 | 0.310 | 0.350 |
| python-unreachable-statements | job | 20 | 17.350 | 17.400 | 17.240 | 17.420 |
| python-unused-arguments | job | 20 | 0.740 | 0.760 | 0.720 | 0.760 |
| repair-packed-refs | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 7.400 | 7.940 | 7.260 | 8.470 |
| security-suppression-policy | job | 20 | 0.220 | 0.230 | 0.220 | 0.230 |
| worktree-gc-report | job | 20 | 4.780 | 4.890 | 4.710 | 4.930 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 54.699 | 54.580 | 24 | False | 0 | 1.35 | 4.59 |
| 1 | 0 | complete | 55.645 | 55.520 | 24 | False | 0 | 1.38 | 3.83 |
| 2 | 0 | complete | 55.119 | 55.000 | 24 | False | 0 | 1.75 | 3.83 |
| 3 | 0 | complete | 55.056 | 54.930 | 24 | False | 0 | 1.78 | 3.19 |
| 4 | 0 | complete | 55.072 | 54.950 | 24 | False | 0 | 1.32 | 3.20 |
| 5 | 0 | complete | 55.493 | 55.370 | 24 | False | 0 | 1.95 | 3.89 |
| 6 | 0 | complete | 54.972 | 54.850 | 24 | False | 0 | 1.49 | 3.28 |
| 7 | 0 | complete | 54.800 | 54.670 | 24 | False | 0 | 1.26 | 3.60 |
| 8 | 0 | complete | 55.113 | 54.990 | 24 | False | 0 | 1.26 | 3.77 |
| 9 | 0 | complete | 55.308 | 55.180 | 24 | False | 0 | 1.37 | 4.77 |
| 10 | 0 | complete | 55.246 | 55.120 | 24 | False | 0 | 1.42 | 3.48 |
| 11 | 0 | complete | 55.132 | 55.010 | 24 | False | 0 | 2.98 | 6.87 |
| 12 | 0 | complete | 54.989 | 54.860 | 24 | False | 0 | 1.65 | 3.31 |
| 13 | 0 | complete | 54.804 | 54.680 | 24 | False | 0 | 1.65 | 3.90 |
| 14 | 0 | complete | 54.866 | 54.740 | 24 | False | 0 | 1.55 | 9.62 |
| 15 | 0 | complete | 55.063 | 54.940 | 24 | False | 0 | 1.81 | 10.03 |
| 16 | 0 | complete | 54.961 | 54.840 | 24 | False | 0 | 2.24 | 4.08 |
| 17 | 0 | complete | 55.113 | 54.990 | 24 | False | 0 | 2.14 | 4.32 |
| 18 | 0 | complete | 56.252 | 56.130 | 24 | False | 0 | 1.48 | 3.73 |
| 19 | 0 | complete | 55.291 | 55.160 | 24 | False | 0 | 2.81 | 4.54 |
