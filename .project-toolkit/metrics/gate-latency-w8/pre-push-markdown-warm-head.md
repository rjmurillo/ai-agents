# Gate latency: pre-push (markdown)

- Commit: `f526734a05d150d10157d94e9683affbbe32be3c`
- Captured at: `2026-12-17T21:56:13.730321+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 9.91, 5.41, 4.61 (1/5/15 min); 0.21 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-markdown-set6b f526734a05d150d10157d94e9683affbbe32be3c refs/heads/w8/head-markdown-set6b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 55.180 | 53.762 | 53.643 |
| additions-advisory | job | 5 | 0.220 | 0.220 | 0.200 |
| bot-cascade-advisory | job | 5 | 0.990 | 0.630 | 0.590 |
| branch-config-prune-report | job | 5 | 0.210 | 0.190 | 0.190 |
| branch-context-policy | job | 5 | 0.210 | 0.200 | 0.190 |
| dash-prohibition | job | 5 | 0.970 | 0.930 | 0.880 |
| group (4) | group total (sum) | 5 | 0.480 | 0.480 | 0.470 |
| group (5) | group total (sum) | 5 | 24.480 | 24.390 | 24.340 |
| group (7) | group total (sum) | 5 | 34.730 | 33.870 | 33.420 |
| import-boundaries | job | 5 | 0.390 | 0.380 | 0.350 |
| mutation-safety | job | 5 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 5 | 4.780 | 4.760 | 4.730 |
| placeholder-identity | job | 5 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.080 | 0.070 | 0.070 |
| pre-pr-validation | job | 5 | 28.280 | 27.900 | 27.650 |
| push-ref-staleness | job | 5 | 1.210 | 0.430 | 0.370 |
| python-unreachable-statements | job | 5 | 17.400 | 17.330 | 17.280 |
| python-unused-arguments | job | 5 | 0.760 | 0.760 | 0.740 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 7.560 | 7.360 | 7.180 |
| security-suppression-policy | job | 5 | 0.230 | 0.230 | 0.220 |
| worktree-gc-report | job | 5 | 5.080 | 4.850 | 4.760 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 53.772 | 53.650 | 22 | False | 0 | 2.59 | 9.91 |
| 1 | 0 | complete | 53.699 | 53.570 | 22 | False | 0 | 2.78 | 8.93 |
| 2 | 0 | complete | 55.180 | 55.060 | 22 | False | 0 | 3.33 | 3.91 |
| 3 | 0 | complete | 53.643 | 53.520 | 22 | False | 0 | 1.46 | 5.17 |
| 4 | 0 | complete | 53.762 | 53.640 | 22 | False | 0 | 2.12 | 4.50 |
