# Gate latency: pre-push (markdown)

- Commit: `b6fdb854b5fe8c88d94b8578b9885cead6163eda`
- Captured at: `2026-12-23T10:29:27.275568+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 2.24, 3.74, 3.76 (1/5/15 min); 0.05 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-markdown-set8 b6fdb854b5fe8c88d94b8578b9885cead6163eda refs/heads/w8/base-markdown-set8 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 162.227 | 158.906 | 158.712 |
| additions-advisory | job | 5 | 0.220 | 0.210 | 0.180 |
| bot-cascade-advisory | job | 5 | 1.170 | 0.650 | 0.580 |
| branch-config-prune-report | job | 5 | 0.270 | 0.250 | 0.240 |
| branch-context-policy | job | 5 | 0.270 | 0.240 | 0.190 |
| dash-prohibition | job | 5 | 1.870 | 0.710 | 0.700 |
| group (4) | group total (sum) | 5 | 0.460 | 0.450 | 0.450 |
| group (5) | group total (sum) | 5 | 27.000 | 25.970 | 25.770 |
| group (7) | group total (sum) | 5 | 148.320 | 146.350 | 145.800 |
| import-boundaries | job | 5 | 0.470 | 0.440 | 0.430 |
| mutation-safety | job | 5 | 0.100 | 0.090 | 0.080 |
| path-normalization | job | 5 | 5.190 | 5.110 | 5.080 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.090 | 0.070 |
| pre-pr-validation | job | 5 | 139.760 | 138.700 | 138.280 |
| push-ref-staleness | job | 5 | 2.710 | 0.430 | 0.410 |
| python-unreachable-statements | job | 5 | 18.630 | 18.400 | 18.350 |
| python-unused-arguments | job | 5 | 0.840 | 0.820 | 0.820 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 5 | 0.600 | 0.550 | 0.550 |
| security-suppression-policy | job | 5 | 0.200 | 0.200 | 0.190 |
| worktree-gc-report | job | 5 | 6.910 | 6.670 | 6.410 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 159.278 | 159.110 | 22 | False | 0 | 6.58 | 2.24 |
| 1 | 0 | complete | 162.227 | 162.070 | 22 | False | 0 | 7.20 | 2.27 |
| 2 | 0 | complete | 158.712 | 158.550 | 22 | False | 0 | 4.00 | 2.30 |
| 3 | 0 | complete | 158.712 | 158.560 | 22 | False | 0 | 10.97 | 2.16 |
| 4 | 0 | complete | 158.906 | 158.750 | 22 | False | 0 | 3.89 | 2.37 |

