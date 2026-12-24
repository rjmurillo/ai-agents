# Gate latency: pre-push (workflows)

- Commit: `f69a5a10262648d066f0062844d0e67f8c463374`
- Captured at: `2026-12-24T01:47:42.703057+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 5.38, 5.23, 6.03 (1/5/15 min); 0.11 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows-set9b f69a5a10262648d066f0062844d0e67f8c463374 refs/heads/w8/head-workflows-set9b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 113.219 | 94.186 | 91.736 |
| additions-advisory | job | 5 | 0.260 | 0.240 | 0.220 |
| bot-cascade-advisory | job | 5 | 6.440 | 0.620 | 0.610 |
| branch-config-prune-report | job | 5 | 0.300 | 0.250 | 0.240 |
| branch-context-policy | job | 5 | 0.250 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 4.580 | 1.320 | 1.290 |
| group (4) | group total (sum) | 5 | 0.530 | 0.530 | 0.510 |
| group (5) | group total (sum) | 5 | 30.090 | 26.780 | 26.570 |
| group (7) | group total (sum) | 5 | 80.550 | 73.290 | 68.830 |
| import-boundaries | job | 5 | 0.500 | 0.460 | 0.420 |
| mutation-safety | job | 5 | 0.090 | 0.080 | 0.080 |
| path-normalization | job | 5 | 5.230 | 5.190 | 5.160 |
| placeholder-identity | job | 5 | 0.270 | 0.260 | 0.260 |
| planning-artifacts | job | 5 | 0.090 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 66.150 | 62.800 | 59.680 |
| push-ref-staleness | job | 5 | 9.850 | 0.390 | 0.370 |
| python-unreachable-statements | job | 5 | 18.780 | 18.650 | 18.470 |
| python-unused-arguments | job | 5 | 0.880 | 0.860 | 0.820 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.070 | 0.070 | 0.060 |
| security-scan | job | 5 | 17.580 | 11.710 | 11.620 |
| security-suppression-policy | job | 5 | 0.260 | 0.260 | 0.250 |
| workflow-local-run | job | 5 | 0.390 | 0.350 | 0.340 |
| worktree-gc-report | job | 5 | 12.320 | 8.610 | 7.090 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 113.219 | 113.050 | 23 | False | 0 | 3.45 | 5.38 |
| 1 | 0 | complete | 91.736 | 91.580 | 23 | False | 0 | 8.04 | 8.75 |
| 2 | 0 | complete | 94.534 | 94.370 | 23 | False | 0 | 9.66 | 11.35 |
| 3 | 0 | complete | 94.186 | 94.030 | 23 | False | 0 | 2.80 | 13.43 |
| 4 | 0 | complete | 91.895 | 91.730 | 23 | False | 0 | 4.81 | 11.42 |

