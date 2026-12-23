# Gate latency: pre-push (workflows)

- Commit: `c40556b0e1b16bfb87aae235be33f954a7473add`
- Captured at: `2026-12-23T10:55:20.813153+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 3.57, 3.83, 4.05 (1/5/15 min); 0.07 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows-set8 c40556b0e1b16bfb87aae235be33f954a7473add refs/heads/w8/head-workflows-set8 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 90.251 | 88.583 | 88.501 |
| additions-advisory | job | 5 | 0.240 | 0.220 | 0.210 |
| bot-cascade-advisory | job | 5 | 0.840 | 0.710 | 0.610 |
| branch-config-prune-report | job | 5 | 0.270 | 0.250 | 0.240 |
| branch-context-policy | job | 5 | 0.250 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 1.280 | 1.250 | 1.240 |
| group (4) | group total (sum) | 5 | 0.530 | 0.530 | 0.520 |
| group (5) | group total (sum) | 5 | 26.750 | 26.530 | 26.470 |
| group (7) | group total (sum) | 5 | 68.440 | 66.480 | 66.350 |
| import-boundaries | job | 5 | 0.480 | 0.460 | 0.430 |
| mutation-safety | job | 5 | 0.100 | 0.090 | 0.080 |
| path-normalization | job | 5 | 5.190 | 5.150 | 5.090 |
| placeholder-identity | job | 5 | 0.270 | 0.260 | 0.260 |
| planning-artifacts | job | 5 | 0.120 | 0.070 | 0.060 |
| pre-pr-validation | job | 5 | 59.120 | 57.590 | 57.520 |
| push-ref-staleness | job | 5 | 0.440 | 0.410 | 0.400 |
| python-unreachable-statements | job | 5 | 18.720 | 18.530 | 18.490 |
| python-unused-arguments | job | 5 | 0.870 | 0.840 | 0.830 |
| repair-packed-refs | job | 5 | 0.080 | 0.070 | 0.060 |
| repo-health | job | 5 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 5 | 11.210 | 11.120 | 11.080 |
| security-suppression-policy | job | 5 | 0.270 | 0.260 | 0.250 |
| workflow-local-run | job | 5 | 0.390 | 0.360 | 0.330 |
| worktree-gc-report | job | 5 | 7.810 | 7.350 | 7.200 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 88.562 | 88.400 | 23 | False | 0 | 2.10 | 3.57 |
| 1 | 0 | complete | 88.501 | 88.340 | 23 | False | 0 | 1.96 | 4.39 |
| 2 | 0 | complete | 88.583 | 88.430 | 23 | False | 0 | 1.55 | 4.23 |
| 3 | 0 | complete | 90.251 | 90.100 | 23 | False | 0 | 1.86 | 5.65 |
| 4 | 0 | complete | 88.782 | 88.630 | 23 | False | 0 | 2.07 | 6.69 |

