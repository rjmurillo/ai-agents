# Gate latency: pre-push (python)

- Commit: `f5a3ecce2d407c198a23ef0f85c18ed051cd4d10`
- Captured at: `2026-12-17T21:41:16.535950+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 2.09, 3.75, 4.39 (1/5/15 min); 0.04 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set6b f5a3ecce2d407c198a23ef0f85c18ed051cd4d10 refs/heads/w8/base-python-set6b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
```

## Change class

- `python`: `scripts/ci/lefthook_budget_model.py`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=3 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 3 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 3 | 167.126 | 164.844 | 163.868 |
| additions-advisory | job | 3 | 0.220 | 0.190 | 0.190 |
| bot-cascade-advisory | job | 3 | 0.730 | 0.680 | 0.610 |
| branch-config-prune-report | job | 3 | 0.220 | 0.190 | 0.190 |
| branch-context-policy | job | 3 | 0.220 | 0.220 | 0.210 |
| dash-prohibition | job | 3 | 0.770 | 0.740 | 0.660 |
| group (4) | group total (sum) | 3 | 0.450 | 0.450 | 0.440 |
| group (5) | group total (sum) | 3 | 24.510 | 24.320 | 24.260 |
| group (7) | group total (sum) | 3 | 151.510 | 149.370 | 148.210 |
| import-boundaries | job | 3 | 0.370 | 0.370 | 0.360 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 3 | 4.840 | 4.760 | 4.730 |
| placeholder-identity | job | 3 | 0.250 | 0.250 | 0.240 |
| planning-artifacts | job | 3 | 0.100 | 0.090 | 0.060 |
| pre-pr-validation | job | 3 | 145.080 | 142.970 | 142.020 |
| push-ref-staleness | job | 3 | 0.460 | 0.450 | 0.390 |
| python-lint-advisory | job | 3 | 0.150 | 0.140 | 0.130 |
| python-type-check | job | 3 | 0.870 | 0.850 | 0.850 |
| python-unreachable-statements | job | 3 | 17.570 | 17.410 | 17.400 |
| python-unused-arguments | job | 3 | 0.760 | 0.730 | 0.730 |
| repair-packed-refs | job | 3 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 3.300 | 3.260 | 3.210 |
| security-suppression-policy | job | 3 | 0.200 | 0.200 | 0.200 |
| worktree-gc-report | job | 3 | 4.330 | 4.320 | 4.160 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 167.126 | 167.000 | 24 | False | 0 | 4.09 | 2.09 |
| 1 | 0 | complete | 163.868 | 163.740 | 24 | False | 0 | 3.85 | 1.42 |
| 2 | 0 | complete | 164.844 | 164.720 | 24 | False | 0 | 10.48 | 2.32 |
