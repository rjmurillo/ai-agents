# Gate latency: pre-push (python)

- Commit: `d76feb8ccc5a2790b09d2fa2119af22c4f8be0cb`
- Captured at: `2026-12-24T14:23:35.414431+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 20.96, 14.26, 11.30 (1/5/15 min); 0.44 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set10 d76feb8ccc5a2790b09d2fa2119af22c4f8be0cb refs/heads/w8/head-python-set10 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 77.638 | 71.739 | 69.653 |
| additions-advisory | job | 3 | 0.240 | 0.230 | 0.220 |
| bot-cascade-advisory | job | 3 | 0.690 | 0.680 | 0.670 |
| branch-config-prune-report | job | 3 | 0.280 | 0.230 | 0.230 |
| branch-context-policy | job | 3 | 0.270 | 0.230 | 0.230 |
| dash-prohibition | job | 3 | 1.550 | 1.390 | 1.350 |
| group (4) | group total (sum) | 3 | 0.540 | 0.530 | 0.530 |
| group (5) | group total (sum) | 3 | 29.540 | 29.510 | 27.290 |
| group (7) | group total (sum) | 3 | 58.450 | 49.840 | 48.030 |
| import-boundaries | job | 3 | 0.550 | 0.530 | 0.460 |
| mutation-safety | job | 3 | 0.090 | 0.080 | 0.080 |
| path-normalization | job | 3 | 6.070 | 5.540 | 5.200 |
| placeholder-identity | job | 3 | 0.270 | 0.270 | 0.270 |
| planning-artifacts | job | 3 | 0.110 | 0.090 | 0.070 |
| pre-pr-validation | job | 3 | 42.220 | 36.670 | 36.440 |
| push-ref-staleness | job | 3 | 0.440 | 0.420 | 0.340 |
| python-lint-advisory | job | 3 | 0.200 | 0.170 | 0.170 |
| python-type-check | job | 3 | 1.170 | 0.890 | 0.870 |
| python-unreachable-statements | job | 3 | 20.610 | 20.270 | 19.090 |
| python-unused-arguments | job | 3 | 0.970 | 0.900 | 0.860 |
| repair-packed-refs | job | 3 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 13.790 | 13.130 | 12.880 |
| security-suppression-policy | job | 3 | 0.260 | 0.260 | 0.260 |
| worktree-gc-report | job | 3 | 13.660 | 11.200 | 9.170 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 77.638 | 77.480 | 24 | False | 0 | 5.82 | 20.96 |
| 1 | 0 | complete | 69.653 | 69.490 | 24 | False | 0 | 7.34 | 6.99 |
| 2 | 0 | complete | 71.739 | 71.580 | 24 | False | 0 | 13.32 | 12.90 |

