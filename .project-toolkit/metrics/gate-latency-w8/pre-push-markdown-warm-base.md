# Gate latency: pre-push (markdown)

- Commit: `625b23a848e1cfccc3df13bf907bebb5157a821e`
- Captured at: `2026-12-18T01:45:54.797094+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 11.00, 7.09, 5.48 (1/5/15 min); 0.23 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-markdown-set7 625b23a848e1cfccc3df13bf907bebb5157a821e refs/heads/w8/base-markdown-set7 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 155.140 | 148.721 | 145.625 |
| additions-advisory | job | 5 | 0.220 | 0.190 | 0.190 |
| bot-cascade-advisory | job | 5 | 0.690 | 0.610 | 0.590 |
| branch-config-prune-report | job | 5 | 0.210 | 0.190 | 0.180 |
| branch-context-policy | job | 5 | 0.230 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 0.730 | 0.670 | 0.620 |
| group (4) | group total (sum) | 5 | 0.450 | 0.440 | 0.430 |
| group (5) | group total (sum) | 5 | 24.890 | 24.420 | 24.340 |
| group (7) | group total (sum) | 5 | 141.260 | 134.270 | 131.670 |
| import-boundaries | job | 5 | 0.380 | 0.370 | 0.350 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 4.800 | 4.760 | 4.730 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.080 | 0.080 |
| pre-pr-validation | job | 5 | 135.790 | 128.980 | 126.390 |
| push-ref-staleness | job | 5 | 0.440 | 0.430 | 0.370 |
| python-unreachable-statements | job | 5 | 17.970 | 17.540 | 17.510 |
| python-unused-arguments | job | 5 | 0.770 | 0.750 | 0.740 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 0.550 | 0.540 | 0.540 |
| security-suppression-policy | job | 5 | 0.200 | 0.190 | 0.190 |
| worktree-gc-report | job | 5 | 4.450 | 4.310 | 4.300 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 149.273 | 149.150 | 22 | False | 0 | 4.00 | 11.00 |
| 1 | 0 | complete | 155.140 | 155.020 | 22 | False | 0 | 14.82 | 25.86 |
| 2 | 0 | complete | 148.721 | 148.590 | 22 | False | 0 | 14.83 | 8.25 |
| 3 | 0 | complete | 145.625 | 145.500 | 22 | False | 0 | 7.49 | 3.58 |
| 4 | 0 | complete | 146.026 | 145.900 | 22 | False | 0 | 13.95 | 3.48 |
