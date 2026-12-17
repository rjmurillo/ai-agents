# Gate latency: pre-push (python)

- Commit: `b9d5a6fec3cefc7987d3a2885690e97a7022e7b9`
- Captured at: `2026-12-17T11:18:40.139505+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.58, 3.46, 4.67 (1/5/15 min); 0.07 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set4 b9d5a6fec3cefc7987d3a2885690e97a7022e7b9 refs/heads/w8/base-python-set4 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 164.349 | 164.113 | 163.618 |
| additions-advisory | job | 3 | 0.220 | 0.220 | 0.200 |
| bot-cascade-advisory | job | 3 | 0.670 | 0.610 | 0.610 |
| branch-config-prune-report | job | 3 | 0.220 | 0.210 | 0.200 |
| branch-context-policy | job | 3 | 0.220 | 0.200 | 0.200 |
| dash-prohibition | job | 3 | 0.750 | 0.740 | 0.640 |
| group (4) | group total (sum) | 3 | 0.450 | 0.450 | 0.440 |
| group (5) | group total (sum) | 3 | 24.190 | 24.020 | 24.020 |
| group (7) | group total (sum) | 3 | 149.330 | 148.970 | 148.240 |
| import-boundaries | job | 3 | 0.410 | 0.370 | 0.360 |
| mutation-safety | job | 3 | 0.080 | 0.070 | 0.070 |
| path-normalization | job | 3 | 4.660 | 4.650 | 4.600 |
| placeholder-identity | job | 3 | 0.250 | 0.250 | 0.240 |
| planning-artifacts | job | 3 | 0.080 | 0.070 | 0.070 |
| pre-pr-validation | job | 3 | 142.630 | 142.370 | 141.860 |
| push-ref-staleness | job | 3 | 0.510 | 0.420 | 0.400 |
| python-lint-advisory | job | 3 | 0.160 | 0.150 | 0.150 |
| python-type-check | job | 3 | 0.840 | 0.830 | 0.830 |
| python-unreachable-statements | job | 3 | 17.350 | 17.340 | 17.280 |
| python-unused-arguments | job | 3 | 0.750 | 0.750 | 0.740 |
| repair-packed-refs | job | 3 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 3.230 | 3.200 | 3.190 |
| security-suppression-policy | job | 3 | 0.200 | 0.200 | 0.200 |
| worktree-gc-report | job | 3 | 4.660 | 4.520 | 4.350 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 164.113 | 163.990 | 24 | False | 0 | 3.24 | 3.58 |
| 1 | 0 | complete | 164.349 | 164.230 | 24 | False | 0 | 7.10 | 3.01 |
| 2 | 0 | complete | 163.618 | 163.500 | 24 | False | 0 | 8.49 | 1.91 |
