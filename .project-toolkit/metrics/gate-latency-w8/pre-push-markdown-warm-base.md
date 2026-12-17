# Gate latency: pre-push (markdown)

- Commit: `38587c41b2f19e9441da539b263c7d056511845a`
- Captured at: `2026-12-16T02:17:40.823633+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 10.91, 19.96, 18.20 (1/5/15 min); 0.23 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-markdown 38587c41b2f19e9441da539b263c7d056511845a refs/heads/w8/base-markdown 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 163.238 | 149.886 | 147.019 |
| additions-advisory | job | 5 | 0.200 | 0.190 | 0.190 |
| bot-cascade-advisory | job | 5 | 0.770 | 0.650 | 0.580 |
| branch-config-prune-report | job | 5 | 0.210 | 0.190 | 0.180 |
| branch-context-policy | job | 5 | 0.250 | 0.230 | 0.200 |
| dash-prohibition | job | 5 | 0.800 | 0.700 | 0.660 |
| group (4) | group total (sum) | 5 | 0.460 | 0.450 | 0.450 |
| group (5) | group total (sum) | 5 | 26.130 | 24.880 | 24.450 |
| group (7) | group total (sum) | 5 | 149.400 | 136.090 | 133.480 |
| import-boundaries | job | 5 | 0.460 | 0.420 | 0.390 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 5.270 | 4.740 | 4.660 |
| placeholder-identity | job | 5 | 0.260 | 0.260 | 0.250 |
| planning-artifacts | job | 5 | 0.110 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 142.530 | 130.250 | 127.690 |
| push-ref-staleness | job | 5 | 0.910 | 0.440 | 0.380 |
| python-unreachable-statements | job | 5 | 18.450 | 17.870 | 17.630 |
| python-unused-arguments | job | 5 | 0.820 | 0.810 | 0.780 |
| repair-packed-refs | job | 5 | 0.070 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 0.540 | 0.540 | 0.530 |
| security-suppression-policy | job | 5 | 0.200 | 0.200 | 0.190 |
| worktree-gc-report | job | 5 | 5.720 | 4.970 | 4.770 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 163.238 | 163.100 | 22 | False | 0 | 12.26 | 10.91 |
| 1 | 0 | complete | 149.886 | 149.750 | 22 | False | 0 | 9.69 | 4.59 |
| 2 | 0 | complete | 159.116 | 158.980 | 22 | False | 0 | 5.76 | 13.09 |
| 3 | 0 | complete | 148.901 | 148.760 | 22 | False | 0 | 10.78 | 1.93 |
| 4 | 0 | complete | 147.019 | 146.880 | 22 | False | 0 | 3.88 | 1.55 |

