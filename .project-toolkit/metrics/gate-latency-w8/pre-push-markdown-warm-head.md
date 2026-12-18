# Gate latency: pre-push (markdown)

- Commit: `693365debb38e9953ad55e48244b337e1efa108c`
- Captured at: `2026-12-18T01:46:51.305430+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 14.82, 9.00, 6.25 (1/5/15 min); 0.31 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-markdown-set7 693365debb38e9953ad55e48244b337e1efa108c refs/heads/w8/head-markdown-set7 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 56.047 | 54.636 | 54.165 |
| additions-advisory | job | 5 | 0.230 | 0.220 | 0.210 |
| bot-cascade-advisory | job | 5 | 0.710 | 0.630 | 0.600 |
| branch-config-prune-report | job | 5 | 0.200 | 0.190 | 0.190 |
| branch-context-policy | job | 5 | 0.230 | 0.230 | 0.210 |
| dash-prohibition | job | 5 | 1.040 | 0.920 | 0.880 |
| group (4) | group total (sum) | 5 | 0.490 | 0.480 | 0.480 |
| group (5) | group total (sum) | 5 | 25.480 | 24.690 | 24.520 |
| group (7) | group total (sum) | 5 | 35.380 | 34.250 | 34.010 |
| import-boundaries | job | 5 | 0.420 | 0.370 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 5 | 4.900 | 4.770 | 4.740 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 29.490 | 28.220 | 28.050 |
| push-ref-staleness | job | 5 | 0.470 | 0.400 | 0.390 |
| python-unreachable-statements | job | 5 | 17.980 | 17.580 | 17.450 |
| python-unused-arguments | job | 5 | 0.800 | 0.760 | 0.750 |
| repair-packed-refs | job | 5 | 0.070 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 8.770 | 7.440 | 7.260 |
| security-suppression-policy | job | 5 | 0.230 | 0.230 | 0.230 |
| worktree-gc-report | job | 5 | 5.150 | 5.010 | 4.830 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 56.047 | 55.920 | 22 | False | 0 | 11.00 | 14.82 |
| 1 | 0 | complete | 54.465 | 54.340 | 22 | False | 0 | 13.03 | 20.00 |
| 2 | 0 | complete | 54.636 | 54.510 | 22 | False | 0 | 7.75 | 7.88 |
| 3 | 0 | complete | 55.393 | 55.270 | 22 | False | 0 | 3.58 | 13.95 |
| 4 | 0 | complete | 54.165 | 54.040 | 22 | False | 0 | 3.48 | 5.35 |
