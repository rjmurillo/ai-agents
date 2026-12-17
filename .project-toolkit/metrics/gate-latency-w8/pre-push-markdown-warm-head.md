# Gate latency: pre-push (markdown)

- Commit: `e31287d31cc775f99eeeda699dc051c7561b8416`
- Captured at: `2026-12-17T07:24:55.575913+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 5.84, 5.87, 5.54 (1/5/15 min); 0.12 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-markdown-set3c e31287d31cc775f99eeeda699dc051c7561b8416 refs/heads/w8/head-markdown-set3c 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 61.888 | 53.906 | 52.819 |
| additions-advisory | job | 5 | 0.220 | 0.200 | 0.200 |
| bot-cascade-advisory | job | 5 | 0.980 | 0.640 | 0.600 |
| branch-config-prune-report | job | 5 | 0.200 | 0.200 | 0.190 |
| branch-context-policy | job | 5 | 0.240 | 0.210 | 0.200 |
| dash-prohibition | job | 5 | 1.340 | 0.900 | 0.850 |
| group (4) | group total (sum) | 5 | 0.480 | 0.470 | 0.470 |
| group (5) | group total (sum) | 5 | 24.640 | 24.260 | 24.110 |
| group (7) | group total (sum) | 5 | 40.030 | 34.630 | 33.590 |
| import-boundaries | job | 5 | 0.390 | 0.380 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 5 | 4.660 | 4.650 | 4.600 |
| placeholder-identity | job | 5 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.090 | 0.070 |
| pre-pr-validation | job | 5 | 32.330 | 28.370 | 27.480 |
| push-ref-staleness | job | 5 | 1.910 | 0.440 | 0.380 |
| python-unreachable-statements | job | 5 | 17.310 | 17.250 | 17.180 |
| python-unused-arguments | job | 5 | 0.770 | 0.750 | 0.720 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 9.610 | 7.040 | 6.830 |
| security-suppression-policy | job | 5 | 0.220 | 0.220 | 0.220 |
| worktree-gc-report | job | 5 | 6.320 | 5.110 | 4.870 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 61.888 | 61.770 | 22 | False | 0 | 3.68 | 5.84 |
| 1 | 0 | complete | 53.045 | 52.920 | 22 | False | 0 | 4.47 | 5.45 |
| 2 | 0 | complete | 52.819 | 52.700 | 22 | False | 0 | 2.16 | 4.36 |
| 3 | 0 | complete | 54.674 | 54.550 | 22 | False | 0 | 1.48 | 4.27 |
| 4 | 0 | complete | 53.906 | 53.780 | 22 | False | 0 | 3.14 | 5.99 |
