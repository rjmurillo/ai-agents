# Gate latency: pre-push (python)

- Commit: `e67a0ac9c2b6e17e895badeb16696bdb1e8e3409`
- Captured at: `2026-12-18T00:18:09.438614+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.35, 3.65, 5.30 (1/5/15 min); 0.03 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set7 e67a0ac9c2b6e17e895badeb16696bdb1e8e3409 refs/heads/w8/base-python-set7 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 163.937 | 165.453 | 163.387 | 167.423 |
| additions-advisory | job | 20 | 0.190 | 0.210 | 0.180 | 0.220 |
| bot-cascade-advisory | job | 20 | 0.630 | 0.680 | 0.590 | 0.710 |
| branch-config-prune-report | job | 20 | 0.200 | 0.220 | 0.190 | 0.220 |
| branch-context-policy | job | 20 | 0.220 | 0.230 | 0.190 | 0.230 |
| dash-prohibition | job | 20 | 0.660 | 0.760 | 0.630 | 0.760 |
| group (4) | group total (sum) | 20 | 0.440 | 0.450 | 0.440 | 0.450 |
| group (5) | group total (sum) | 20 | 24.110 | 24.440 | 23.900 | 25.410 |
| group (7) | group total (sum) | 20 | 147.850 | 148.740 | 147.480 | 149.050 |
| import-boundaries | job | 20 | 0.370 | 0.390 | 0.350 | 0.390 |
| mutation-safety | job | 20 | 0.070 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.720 | 4.780 | 4.700 | 4.780 |
| placeholder-identity | job | 20 | 0.250 | 0.250 | 0.240 | 0.250 |
| planning-artifacts | job | 20 | 0.080 | 0.090 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 142.130 | 142.930 | 141.810 | 143.230 |
| push-ref-staleness | job | 20 | 0.400 | 0.520 | 0.360 | 0.550 |
| python-lint-advisory | job | 20 | 0.140 | 0.170 | 0.140 | 0.170 |
| python-type-check | job | 20 | 0.310 | 0.330 | 0.290 | 0.330 |
| python-unreachable-statements | job | 20 | 17.310 | 17.560 | 17.130 | 18.550 |
| python-unused-arguments | job | 20 | 0.750 | 0.760 | 0.730 | 0.760 |
| repair-packed-refs | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 3.210 | 4.410 | 3.150 | 5.030 |
| security-suppression-policy | job | 20 | 0.200 | 0.200 | 0.190 | 0.200 |
| worktree-gc-report | job | 20 | 4.230 | 4.360 | 4.150 | 4.370 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 164.268 | 164.140 | 24 | False | 0 | 3.59 | 1.35 |
| 1 | 0 | complete | 163.973 | 163.850 | 24 | False | 0 | 4.30 | 1.38 |
| 2 | 0 | complete | 164.871 | 164.750 | 24 | False | 0 | 3.83 | 1.75 |
| 3 | 0 | complete | 163.705 | 163.580 | 24 | False | 0 | 3.83 | 1.78 |
| 4 | 0 | complete | 163.676 | 163.550 | 24 | False | 0 | 3.19 | 1.34 |
| 5 | 0 | complete | 163.595 | 163.470 | 24 | False | 0 | 3.20 | 1.95 |
| 6 | 0 | complete | 163.387 | 163.260 | 24 | False | 0 | 3.89 | 1.49 |
| 7 | 0 | complete | 163.761 | 163.640 | 24 | False | 0 | 3.28 | 1.26 |
| 8 | 0 | complete | 163.945 | 163.820 | 24 | False | 0 | 3.60 | 1.26 |
| 9 | 0 | complete | 163.799 | 163.670 | 24 | False | 0 | 3.77 | 1.37 |
| 10 | 0 | complete | 164.462 | 164.340 | 24 | False | 0 | 4.77 | 1.42 |
| 11 | 0 | complete | 163.653 | 163.530 | 24 | False | 0 | 3.48 | 2.98 |
| 12 | 0 | complete | 163.621 | 163.500 | 24 | False | 0 | 6.87 | 1.65 |
| 13 | 0 | complete | 163.937 | 163.810 | 24 | False | 0 | 3.31 | 1.65 |
| 14 | 0 | complete | 163.581 | 163.460 | 24 | False | 0 | 3.90 | 1.55 |
| 15 | 0 | complete | 164.123 | 164.000 | 24 | False | 0 | 9.62 | 1.81 |
| 16 | 0 | complete | 165.453 | 165.330 | 24 | False | 0 | 10.03 | 2.24 |
| 17 | 0 | complete | 164.333 | 164.210 | 24 | False | 0 | 4.08 | 2.14 |
| 18 | 0 | complete | 164.889 | 164.770 | 24 | False | 0 | 4.32 | 1.48 |
| 19 | 0 | complete | 167.423 | 167.290 | 24 | False | 0 | 3.73 | 2.81 |
