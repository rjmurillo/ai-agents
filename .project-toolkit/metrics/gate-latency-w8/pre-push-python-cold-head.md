# Gate latency: pre-push (python)

- Commit: `910e70986c1799693280d8c6b2e6fa654d403d71`
- Captured at: `2026-12-17T07:10:33.703654+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 5.06, 5.17, 5.02 (1/5/15 min); 0.11 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set3c 910e70986c1799693280d8c6b2e6fa654d403d71 refs/heads/w8/head-python-set3c 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 55.886 | 55.599 | 54.502 |
| additions-advisory | job | 3 | 0.230 | 0.220 | 0.220 |
| bot-cascade-advisory | job | 3 | 0.750 | 0.650 | 0.590 |
| branch-config-prune-report | job | 3 | 0.200 | 0.190 | 0.180 |
| branch-context-policy | job | 3 | 0.230 | 0.220 | 0.210 |
| dash-prohibition | job | 3 | 0.910 | 0.850 | 0.840 |
| group (4) | group total (sum) | 3 | 0.480 | 0.480 | 0.470 |
| group (5) | group total (sum) | 3 | 24.490 | 24.320 | 24.090 |
| group (7) | group total (sum) | 3 | 37.650 | 36.370 | 36.150 |
| import-boundaries | job | 3 | 0.390 | 0.380 | 0.360 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 3 | 4.650 | 4.650 | 4.630 |
| placeholder-identity | job | 3 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 3 | 0.080 | 0.080 | 0.060 |
| pre-pr-validation | job | 3 | 30.110 | 29.540 | 29.200 |
| push-ref-staleness | job | 3 | 0.650 | 0.430 | 0.410 |
| python-lint-advisory | job | 3 | 0.160 | 0.160 | 0.140 |
| python-type-check | job | 3 | 0.860 | 0.840 | 0.820 |
| python-unreachable-statements | job | 3 | 17.510 | 17.410 | 17.210 |
| python-unused-arguments | job | 3 | 0.740 | 0.740 | 0.730 |
| repair-packed-refs | job | 3 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 7.130 | 7.100 | 6.900 |
| security-suppression-policy | job | 3 | 0.230 | 0.220 | 0.220 |
| worktree-gc-report | job | 3 | 5.380 | 4.890 | 4.830 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 55.886 | 55.760 | 24 | False | 0 | 4.13 | 5.06 |
| 1 | 0 | complete | 54.502 | 54.380 | 24 | False | 0 | 1.87 | 4.11 |
| 2 | 0 | complete | 55.599 | 55.480 | 24 | False | 0 | 3.54 | 6.68 |
