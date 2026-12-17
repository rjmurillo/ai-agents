# Gate latency: pre-push (markdown)

- Commit: `f02c7c6878d899830928106f9518ee6efff586e8`
- Captured at: `2026-12-17T07:23:53.251369+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.68, 5.64, 5.45 (1/5/15 min); 0.08 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class markdown --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-markdown-set3c f02c7c6878d899830928106f9518ee6efff586e8 refs/heads/w8/base-markdown-set3c 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 154.293 | 146.307 | 144.732 |
| additions-advisory | job | 5 | 0.200 | 0.190 | 0.180 |
| bot-cascade-advisory | job | 5 | 1.190 | 0.680 | 0.590 |
| branch-config-prune-report | job | 5 | 0.200 | 0.190 | 0.180 |
| branch-context-policy | job | 5 | 0.230 | 0.220 | 0.210 |
| dash-prohibition | job | 5 | 1.060 | 0.730 | 0.660 |
| group (4) | group total (sum) | 5 | 0.450 | 0.440 | 0.430 |
| group (5) | group total (sum) | 5 | 25.050 | 24.240 | 24.040 |
| group (7) | group total (sum) | 5 | 141.500 | 131.920 | 130.970 |
| import-boundaries | job | 5 | 0.400 | 0.390 | 0.350 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 5 | 4.660 | 4.650 | 4.600 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.100 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 135.050 | 126.080 | 125.590 |
| push-ref-staleness | job | 5 | 0.990 | 0.420 | 0.390 |
| python-unreachable-statements | job | 5 | 18.000 | 17.350 | 17.350 |
| python-unused-arguments | job | 5 | 0.780 | 0.730 | 0.720 |
| repair-packed-refs | job | 5 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 0.540 | 0.540 | 0.530 |
| security-suppression-policy | job | 5 | 0.190 | 0.190 | 0.190 |
| worktree-gc-report | job | 5 | 4.860 | 4.310 | 4.210 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 154.293 | 154.170 | 22 | False | 0 | 9.87 | 3.68 |
| 1 | 0 | complete | 146.609 | 146.490 | 22 | False | 0 | 5.84 | 4.68 |
| 2 | 0 | complete | 144.732 | 144.610 | 22 | False | 0 | 5.45 | 2.16 |
| 3 | 0 | complete | 145.100 | 144.980 | 22 | False | 0 | 4.36 | 1.48 |
| 4 | 0 | complete | 146.307 | 146.190 | 22 | False | 0 | 4.27 | 3.14 |
