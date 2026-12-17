# Gate latency: pre-push (python)

- Commit: `f5a3ecce2d407c198a23ef0f85c18ed051cd4d10`
- Captured at: `2026-12-17T20:26:58.245881+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 1.79, 2.77, 2.62 (1/5/15 min); 0.04 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set6b f5a3ecce2d407c198a23ef0f85c18ed051cd4d10 refs/heads/w8/base-python-set6b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 164.732 | 169.058 | 164.091 | 173.658 |
| additions-advisory | job | 20 | 0.190 | 0.220 | 0.180 | 0.220 |
| bot-cascade-advisory | job | 20 | 0.650 | 0.740 | 0.600 | 0.790 |
| branch-config-prune-report | job | 20 | 0.200 | 0.220 | 0.180 | 0.220 |
| branch-context-policy | job | 20 | 0.200 | 0.230 | 0.190 | 0.230 |
| dash-prohibition | job | 20 | 0.690 | 0.780 | 0.650 | 0.810 |
| group (4) | group total (sum) | 20 | 0.450 | 0.480 | 0.440 | 0.480 |
| group (5) | group total (sum) | 20 | 24.250 | 24.620 | 24.100 | 25.500 |
| group (7) | group total (sum) | 20 | 148.760 | 151.610 | 147.830 | 152.900 |
| import-boundaries | job | 20 | 0.380 | 0.410 | 0.350 | 0.420 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.760 | 4.850 | 4.690 | 4.970 |
| placeholder-identity | job | 20 | 0.250 | 0.260 | 0.240 | 0.260 |
| planning-artifacts | job | 20 | 0.080 | 0.090 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 142.990 | 145.750 | 142.120 | 147.070 |
| push-ref-staleness | job | 20 | 0.440 | 0.730 | 0.350 | 1.250 |
| python-lint-advisory | job | 20 | 0.150 | 0.170 | 0.130 | 0.170 |
| python-type-check | job | 20 | 0.300 | 0.320 | 0.290 | 0.340 |
| python-unreachable-statements | job | 20 | 17.420 | 17.580 | 17.290 | 18.330 |
| python-unused-arguments | job | 20 | 0.760 | 0.780 | 0.740 | 0.810 |
| repair-packed-refs | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 3.230 | 3.760 | 3.170 | 11.350 |
| security-suppression-policy | job | 20 | 0.200 | 0.210 | 0.200 | 0.220 |
| worktree-gc-report | job | 20 | 4.270 | 4.400 | 4.190 | 4.630 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 164.511 | 164.390 | 24 | False | 0 | 4.96 | 1.79 |
| 1 | 0 | complete | 164.357 | 164.230 | 24 | False | 0 | 12.31 | 2.51 |
| 2 | 0 | complete | 173.658 | 173.530 | 24 | False | 0 | 12.40 | 2.17 |
| 3 | 0 | complete | 164.554 | 164.430 | 24 | False | 0 | 8.18 | 3.11 |
| 4 | 0 | complete | 169.058 | 168.930 | 24 | False | 0 | 8.62 | 9.95 |
| 5 | 0 | complete | 166.544 | 166.410 | 24 | False | 0 | 13.26 | 4.97 |
| 6 | 0 | complete | 166.277 | 166.150 | 24 | False | 0 | 6.34 | 2.76 |
| 7 | 0 | complete | 166.803 | 166.680 | 24 | False | 0 | 5.54 | 1.99 |
| 8 | 0 | complete | 164.103 | 163.980 | 24 | False | 0 | 3.58 | 1.65 |
| 9 | 0 | complete | 164.732 | 164.610 | 24 | False | 0 | 3.47 | 1.93 |
| 10 | 0 | complete | 164.181 | 164.060 | 24 | False | 0 | 3.97 | 1.50 |
| 11 | 0 | complete | 164.091 | 163.960 | 24 | False | 0 | 4.01 | 1.46 |
| 12 | 0 | complete | 164.404 | 164.280 | 24 | False | 0 | 3.44 | 1.94 |
| 13 | 0 | complete | 164.650 | 164.530 | 24 | False | 0 | 3.77 | 2.47 |
| 14 | 0 | complete | 165.309 | 165.180 | 24 | False | 0 | 10.53 | 2.72 |
| 15 | 0 | complete | 166.178 | 166.050 | 24 | False | 0 | 4.55 | 1.85 |
| 16 | 0 | complete | 166.968 | 166.840 | 24 | False | 0 | 4.03 | 7.94 |
| 17 | 0 | complete | 168.687 | 168.550 | 24 | False | 0 | 9.89 | 5.34 |
| 18 | 0 | complete | 167.383 | 167.260 | 24 | False | 0 | 6.46 | 5.50 |
| 19 | 0 | complete | 164.712 | 164.590 | 24 | False | 0 | 5.17 | 1.87 |
