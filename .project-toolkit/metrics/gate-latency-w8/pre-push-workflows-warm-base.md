# Gate latency: pre-push (workflows)

- Commit: `e7c65d38324fa4a3347cf6d061868cca04cc5e84`
- Captured at: `2026-12-24T01:45:48.786531+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 3.45, 4.39, 5.86 (1/5/15 min); 0.07 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows-set9b e7c65d38324fa4a3347cf6d061868cca04cc5e84 refs/heads/w8/base-workflows-set9b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 226.463 | 210.569 | 207.801 |
| additions-advisory | job | 5 | 0.240 | 0.210 | 0.190 |
| bot-cascade-advisory | job | 5 | 1.420 | 0.660 | 0.620 |
| branch-config-prune-report | job | 5 | 0.280 | 0.250 | 0.250 |
| branch-context-policy | job | 5 | 0.250 | 0.240 | 0.220 |
| dash-prohibition | job | 5 | 0.860 | 0.740 | 0.690 |
| group (4) | group total (sum) | 5 | 0.560 | 0.470 | 0.460 |
| group (5) | group total (sum) | 5 | 28.120 | 26.290 | 25.890 |
| group (7) | group total (sum) | 5 | 211.690 | 195.350 | 193.130 |
| import-boundaries | job | 5 | 0.510 | 0.460 | 0.420 |
| mutation-safety | job | 5 | 0.100 | 0.080 | 0.080 |
| path-normalization | job | 5 | 5.610 | 5.150 | 5.060 |
| placeholder-identity | job | 5 | 0.300 | 0.260 | 0.250 |
| planning-artifacts | job | 5 | 0.120 | 0.110 | 0.060 |
| pre-pr-validation | job | 5 | 202.620 | 187.100 | 184.040 |
| push-ref-staleness | job | 5 | 0.530 | 0.500 | 0.450 |
| python-unreachable-statements | job | 5 | 20.010 | 18.740 | 18.490 |
| python-unused-arguments | job | 5 | 0.890 | 0.860 | 0.840 |
| repair-packed-refs | job | 5 | 0.090 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.080 | 0.070 | 0.060 |
| security-scan | job | 5 | 7.140 | 3.740 | 3.670 |
| security-suppression-policy | job | 5 | 0.260 | 0.210 | 0.210 |
| workflow-local-run | job | 5 | 0.380 | 0.370 | 0.330 |
| worktree-gc-report | job | 5 | 7.570 | 7.350 | 6.830 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 226.463 | 226.300 | 23 | False | 0 | 6.43 | 3.45 |
| 1 | 0 | complete | 210.569 | 210.410 | 23 | False | 0 | 5.38 | 8.04 |
| 2 | 0 | complete | 218.220 | 218.040 | 23 | False | 0 | 8.75 | 10.16 |
| 3 | 0 | complete | 208.440 | 208.290 | 23 | False | 0 | 11.35 | 2.80 |
| 4 | 0 | complete | 207.801 | 207.630 | 23 | False | 0 | 13.43 | 4.81 |

