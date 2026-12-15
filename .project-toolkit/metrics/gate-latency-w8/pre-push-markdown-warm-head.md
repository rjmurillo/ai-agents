# Gate latency: pre-push (markdown)

- Commit: `f58a18f8b9deb30b1da46a5981a2bef7e5ccab71`
- Captured at: `2026-12-15T22:31:03.581091+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 4.84, 4.75, 5.61 (1/5/15 min); 0.10 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-markdown f58a18f8b9deb30b1da46a5981a2bef7e5ccab71 refs/heads/w8/head-markdown 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
```

## Change class

- `markdown`: `README.md`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=5 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 5 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 5 | 64.030 | 54.644 | 53.105 |
| additions-advisory | job | 5 | 0.220 | 0.200 | 0.200 |
| bot-cascade-advisory | job | 5 | 1.190 | 1.100 | 0.620 |
| branch-config-prune-report | job | 5 | 0.220 | 0.210 | 0.200 |
| branch-context-policy | job | 5 | 0.390 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 1.720 | 0.990 | 0.820 |
| group (4) | group total (sum) | 5 | 0.860 | 0.480 | 0.470 |
| group (5) | group total (sum) | 5 | 35.630 | 25.220 | 24.670 |
| group (7) | group total (sum) | 5 | 40.690 | 36.140 | 34.340 |
| import-boundaries | job | 5 | 1.230 | 0.400 | 0.380 |
| mutation-safety | job | 5 | 0.100 | 0.080 | 0.070 |
| path-normalization | job | 5 | 7.020 | 4.780 | 4.670 |
| placeholder-identity | job | 5 | 0.450 | 0.260 | 0.260 |
| planning-artifacts | job | 5 | 0.190 | 0.090 | 0.060 |
| pre-pr-validation | job | 5 | 31.010 | 28.950 | 27.790 |
| push-ref-staleness | job | 5 | 1.610 | 0.670 | 0.380 |
| python-unreachable-statements | job | 5 | 22.960 | 17.780 | 17.650 |
| python-unused-arguments | job | 5 | 2.120 | 0.790 | 0.780 |
| repair-packed-refs | job | 5 | 0.100 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.080 | 0.060 | 0.060 |
| security-scan | job | 5 | 7.150 | 6.590 | 6.400 |
| security-suppression-policy | job | 5 | 0.410 | 0.220 | 0.220 |
| worktree-gc-report | job | 5 | 8.160 | 5.640 | 5.530 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 54.511 | 54.370 | 22 | False | 0 | 3.35 | 4.84 |
| 1 | 0 | complete | 54.644 | 54.510 | 22 | False | 0 | 2.58 | 7.32 |
| 2 | 0 | complete | 64.030 | 63.870 | 22 | False | 0 | 9.14 | 15.16 |
| 3 | 0 | complete | 58.326 | 58.190 | 22 | False | 0 | 8.79 | 17.60 |
| 4 | 0 | complete | 53.105 | 52.970 | 22 | False | 0 | 3.27 | 5.75 |

