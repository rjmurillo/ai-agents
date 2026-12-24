# Gate latency: pre-push (markdown)

- Commit: `3b79b27bb8e5aecac168ff07b87e9b549b567aee`
- Captured at: `2026-12-24T13:05:33.629745+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 22.90, 18.75, 17.60 (1/5/15 min); 0.48 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-markdown-set10 3b79b27bb8e5aecac168ff07b87e9b549b567aee refs/heads/w8/head-markdown-set10 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 88.475 | 74.214 | 72.461 |
| additions-advisory | job | 5 | 0.260 | 0.240 | 0.230 |
| bot-cascade-advisory | job | 5 | 3.930 | 1.760 | 0.660 |
| branch-config-prune-report | job | 5 | 0.270 | 0.250 | 0.240 |
| branch-context-policy | job | 5 | 0.250 | 0.220 | 0.210 |
| dash-prohibition | job | 5 | 2.200 | 1.520 | 1.310 |
| group (4) | group total (sum) | 5 | 0.550 | 0.540 | 0.540 |
| group (5) | group total (sum) | 5 | 30.520 | 28.290 | 27.820 |
| group (7) | group total (sum) | 5 | 56.680 | 50.980 | 48.340 |
| import-boundaries | job | 5 | 0.530 | 0.470 | 0.460 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 5 | 6.270 | 5.310 | 5.190 |
| placeholder-identity | job | 5 | 0.280 | 0.280 | 0.270 |
| planning-artifacts | job | 5 | 0.110 | 0.100 | 0.080 |
| pre-pr-validation | job | 5 | 44.800 | 38.970 | 37.800 |
| push-ref-staleness | job | 5 | 1.250 | 0.570 | 0.390 |
| python-unreachable-statements | job | 5 | 21.150 | 19.670 | 19.050 |
| python-unused-arguments | job | 5 | 0.940 | 0.910 | 0.830 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 22.460 | 13.770 | 13.450 |
| security-suppression-policy | job | 5 | 0.270 | 0.270 | 0.260 |
| worktree-gc-report | job | 5 | 11.740 | 9.600 | 8.690 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 74.088 | 73.930 | 22 | False | 0 | 14.15 | 22.90 |
| 1 | 0 | complete | 74.214 | 74.060 | 22 | False | 0 | 12.83 | 20.76 |
| 2 | 0 | complete | 72.461 | 72.300 | 22 | False | 0 | 14.60 | 16.88 |
| 3 | 0 | complete | 88.475 | 88.320 | 22 | False | 0 | 7.08 | 19.05 |
| 4 | 0 | complete | 77.557 | 77.390 | 22 | False | 0 | 11.38 | 12.53 |

