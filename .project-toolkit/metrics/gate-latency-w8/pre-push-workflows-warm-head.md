# Gate latency: pre-push (workflows)

- Commit: `e1e23f3bf13102c69dcecb0ea9a50a1930254b62`
- Captured at: `2026-12-18T02:12:36.983832+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 18.87, 12.25, 9.65 (1/5/15 min); 0.39 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows-set7 e1e23f3bf13102c69dcecb0ea9a50a1930254b62 refs/heads/w8/head-workflows-set7 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
```

## Change class

- `workflows`: `.github/workflows/pytest.yml`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=5 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 5 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 5 | 87.131 | 86.559 | 83.801 |
| additions-advisory | job | 5 | 0.240 | 0.220 | 0.210 |
| bot-cascade-advisory | job | 5 | 0.800 | 0.630 | 0.630 |
| branch-config-prune-report | job | 5 | 0.220 | 0.210 | 0.190 |
| branch-context-policy | job | 5 | 0.220 | 0.210 | 0.200 |
| dash-prohibition | job | 5 | 1.030 | 0.960 | 0.870 |
| group (4) | group total (sum) | 5 | 0.520 | 0.500 | 0.490 |
| group (5) | group total (sum) | 5 | 26.590 | 25.590 | 25.210 |
| group (7) | group total (sum) | 5 | 70.990 | 66.470 | 64.120 |
| import-boundaries | job | 5 | 0.450 | 0.420 | 0.410 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 5 | 5.520 | 5.040 | 4.970 |
| placeholder-identity | job | 5 | 0.280 | 0.260 | 0.260 |
| planning-artifacts | job | 5 | 0.110 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 59.150 | 58.280 | 56.960 |
| push-ref-staleness | job | 5 | 1.210 | 0.430 | 0.390 |
| python-unreachable-statements | job | 5 | 18.850 | 18.160 | 17.820 |
| python-unused-arguments | job | 5 | 0.830 | 0.790 | 0.780 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.060 |
| repo-health | job | 5 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 5 | 8.360 | 8.120 | 7.740 |
| security-suppression-policy | job | 5 | 0.250 | 0.230 | 0.230 |
| workflow-local-run | job | 5 | 0.370 | 0.350 | 0.320 |
| worktree-gc-report | job | 5 | 11.210 | 6.500 | 5.740 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 87.131 | 87.000 | 23 | False | 0 | 7.90 | 18.87 |
| 1 | 0 | complete | 86.888 | 86.740 | 23 | False | 0 | 14.72 | 9.08 |
| 2 | 0 | complete | 86.559 | 86.410 | 23 | False | 0 | 5.67 | 15.56 |
| 3 | 0 | complete | 83.801 | 83.660 | 23 | False | 0 | 4.58 | 7.99 |
| 4 | 0 | complete | 85.048 | 84.900 | 23 | False | 0 | 4.98 | 7.55 |
