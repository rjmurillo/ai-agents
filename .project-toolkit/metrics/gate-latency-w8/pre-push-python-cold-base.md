# Gate latency: pre-push (python)

- Commit: `ecea4b4a9d0c3bbe7a0311259aabb92f724a73cf`
- Captured at: `2026-12-17T07:09:37.381004+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 4.32, 5.14, 5.01 (1/5/15 min); 0.09 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set3c ecea4b4a9d0c3bbe7a0311259aabb92f724a73cf refs/heads/w8/base-python-set3c 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 166.708 | 165.959 | 163.628 |
| additions-advisory | job | 3 | 0.220 | 0.220 | 0.190 |
| bot-cascade-advisory | job | 3 | 0.850 | 0.710 | 0.690 |
| branch-config-prune-report | job | 3 | 0.220 | 0.200 | 0.190 |
| branch-context-policy | job | 3 | 0.220 | 0.210 | 0.190 |
| dash-prohibition | job | 3 | 0.670 | 0.670 | 0.660 |
| group (4) | group total (sum) | 3 | 0.450 | 0.450 | 0.450 |
| group (5) | group total (sum) | 3 | 24.970 | 24.150 | 24.140 |
| group (7) | group total (sum) | 3 | 150.860 | 150.660 | 148.100 |
| import-boundaries | job | 3 | 0.400 | 0.400 | 0.390 |
| mutation-safety | job | 3 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 3 | 4.660 | 4.630 | 4.620 |
| placeholder-identity | job | 3 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 3 | 0.100 | 0.090 | 0.070 |
| pre-pr-validation | job | 3 | 144.190 | 143.820 | 141.760 |
| push-ref-staleness | job | 3 | 0.430 | 0.410 | 0.410 |
| python-lint-advisory | job | 3 | 0.170 | 0.150 | 0.150 |
| python-type-check | job | 3 | 0.870 | 0.860 | 0.840 |
| python-unreachable-statements | job | 3 | 18.260 | 17.440 | 17.380 |
| python-unused-arguments | job | 3 | 0.750 | 0.730 | 0.730 |
| repair-packed-refs | job | 3 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 3.440 | 3.220 | 3.210 |
| security-suppression-policy | job | 3 | 0.210 | 0.200 | 0.200 |
| worktree-gc-report | job | 3 | 4.650 | 4.380 | 4.260 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 165.959 | 165.840 | 24 | False | 0 | 7.61 | 4.32 |
| 1 | 0 | complete | 163.628 | 163.510 | 24 | False | 0 | 5.06 | 1.87 |
| 2 | 0 | complete | 166.708 | 166.590 | 24 | False | 0 | 4.11 | 3.54 |
