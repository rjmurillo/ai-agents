# Gate latency: pre-push (markdown)

- Commit: `cc963d3b7ebf9ee8f532de28d5ceb9716370071c`
- Captured at: `2026-12-25T02:14:37.317564+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 14.91, 15.89, 18.01 (1/5/15 min); 0.31 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-markdown-set11 cc963d3b7ebf9ee8f532de28d5ceb9716370071c refs/heads/w8/base-markdown-set11 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 174.480 | 167.215 | 162.598 |
| additions-advisory | job | 5 | 0.210 | 0.190 | 0.180 |
| bot-cascade-advisory | job | 5 | 0.770 | 0.640 | 0.600 |
| branch-config-prune-report | job | 5 | 0.260 | 0.250 | 0.230 |
| branch-context-policy | job | 5 | 0.240 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 0.770 | 0.710 | 0.640 |
| group (4) | group total (sum) | 5 | 0.460 | 0.450 | 0.450 |
| group (5) | group total (sum) | 5 | 27.070 | 26.450 | 26.040 |
| group (7) | group total (sum) | 5 | 162.370 | 154.630 | 150.640 |
| import-boundaries | job | 5 | 0.520 | 0.450 | 0.430 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 5 | 5.300 | 5.140 | 5.110 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.110 | 0.100 | 0.070 |
| pre-pr-validation | job | 5 | 153.340 | 145.550 | 142.140 |
| push-ref-staleness | job | 5 | 1.530 | 0.460 | 0.420 |
| python-unreachable-statements | job | 5 | 19.350 | 19.040 | 18.650 |
| python-unused-arguments | job | 5 | 0.880 | 0.840 | 0.810 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 0.590 | 0.550 | 0.550 |
| security-suppression-policy | job | 5 | 0.200 | 0.200 | 0.200 |
| worktree-gc-report | job | 5 | 8.410 | 7.860 | 7.470 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 174.480 | 174.320 | 22 | False | 0 | 14.92 | 14.91 |
| 1 | 0 | complete | 167.309 | 167.150 | 22 | False | 0 | 14.99 | 9.68 |
| 2 | 0 | complete | 167.215 | 167.050 | 22 | False | 0 | 9.30 | 3.38 |
| 3 | 0 | complete | 162.598 | 162.440 | 22 | False | 0 | 5.77 | 3.92 |
| 4 | 0 | complete | 163.341 | 163.190 | 22 | False | 0 | 5.45 | 2.44 |

