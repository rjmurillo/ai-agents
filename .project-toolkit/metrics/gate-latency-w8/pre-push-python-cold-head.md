# Gate latency: pre-push (python)

- Commit: `884c2d7f195af64df18a87ad14026e74948745df`
- Captured at: `2026-12-15T22:16:41.559584+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 9.76, 5.89, 7.15 (1/5/15 min); 0.20 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python 884c2d7f195af64df18a87ad14026e74948745df refs/heads/w8/head-python 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 56.011 | 54.870 | 54.850 |
| additions-advisory | job | 3 | 0.230 | 0.220 | 0.210 |
| bot-cascade-advisory | job | 3 | 0.820 | 0.610 | 0.600 |
| branch-config-prune-report | job | 3 | 0.220 | 0.210 | 0.200 |
| branch-context-policy | job | 3 | 0.230 | 0.210 | 0.190 |
| dash-prohibition | job | 3 | 1.030 | 0.860 | 0.800 |
| group (4) | group total (sum) | 3 | 0.470 | 0.470 | 0.470 |
| group (5) | group total (sum) | 3 | 24.870 | 24.640 | 24.560 |
| group (7) | group total (sum) | 3 | 38.460 | 37.170 | 37.090 |
| import-boundaries | job | 3 | 0.400 | 0.390 | 0.370 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 3 | 4.780 | 4.740 | 4.700 |
| placeholder-identity | job | 3 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 3 | 0.090 | 0.090 | 0.070 |
| pre-pr-validation | job | 3 | 30.160 | 29.600 | 29.560 |
| push-ref-staleness | job | 3 | 0.620 | 0.400 | 0.380 |
| python-lint-advisory | job | 3 | 0.170 | 0.170 | 0.130 |
| python-type-check | job | 3 | 0.850 | 0.850 | 0.820 |
| python-unreachable-statements | job | 3 | 17.660 | 17.610 | 17.510 |
| python-unused-arguments | job | 3 | 0.800 | 0.790 | 0.760 |
| repair-packed-refs | job | 3 | 0.070 | 0.060 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 6.760 | 6.570 | 6.470 |
| security-suppression-policy | job | 3 | 0.220 | 0.220 | 0.220 |
| worktree-gc-report | job | 3 | 6.060 | 5.530 | 5.470 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 54.850 | 54.720 | 24 | False | 0 | 1.50 | 9.76 |
| 1 | 0 | complete | 54.870 | 54.730 | 24 | False | 0 | 2.05 | 11.15 |
| 2 | 0 | complete | 56.011 | 55.870 | 24 | False | 0 | 2.78 | 4.69 |

