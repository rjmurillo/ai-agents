# Gate latency: pre-push (python)

- Commit: `8630fb17e9fb82e357fd78c4a6f5b98c7445b2b5`
- Captured at: `2026-12-24T02:12:24.457084+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 19.89, 12.98, 9.70 (1/5/15 min); 0.41 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set9b 8630fb17e9fb82e357fd78c4a6f5b98c7445b2b5 refs/heads/w8/head-python-set9b 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 69.893 | 69.310 | 67.918 |
| additions-advisory | job | 3 | 0.280 | 0.270 | 0.240 |
| bot-cascade-advisory | job | 3 | 0.740 | 0.700 | 0.650 |
| branch-config-prune-report | job | 3 | 0.280 | 0.270 | 0.260 |
| branch-context-policy | job | 3 | 0.290 | 0.230 | 0.230 |
| dash-prohibition | job | 3 | 1.590 | 1.350 | 1.310 |
| group (4) | group total (sum) | 3 | 0.570 | 0.540 | 0.540 |
| group (5) | group total (sum) | 3 | 30.730 | 28.240 | 27.000 |
| group (7) | group total (sum) | 3 | 49.040 | 47.470 | 45.970 |
| import-boundaries | job | 3 | 0.550 | 0.510 | 0.480 |
| mutation-safety | job | 3 | 0.090 | 0.080 | 0.080 |
| path-normalization | job | 3 | 6.200 | 5.330 | 5.250 |
| placeholder-identity | job | 3 | 0.300 | 0.280 | 0.280 |
| planning-artifacts | job | 3 | 0.110 | 0.080 | 0.070 |
| pre-pr-validation | job | 3 | 37.660 | 35.970 | 35.270 |
| push-ref-staleness | job | 3 | 0.650 | 0.420 | 0.370 |
| python-lint-advisory | job | 3 | 0.180 | 0.150 | 0.140 |
| python-type-check | job | 3 | 0.950 | 0.940 | 0.910 |
| python-unreachable-statements | job | 3 | 20.970 | 19.780 | 18.810 |
| python-unused-arguments | job | 3 | 1.070 | 0.940 | 0.840 |
| repair-packed-refs | job | 3 | 0.090 | 0.070 | 0.070 |
| repo-health | job | 3 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 3 | 11.560 | 11.490 | 11.350 |
| security-suppression-policy | job | 3 | 0.270 | 0.260 | 0.260 |
| worktree-gc-report | job | 3 | 9.110 | 9.100 | 8.420 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 69.893 | 69.720 | 24 | False | 0 | 14.28 | 19.89 |
| 1 | 0 | complete | 69.310 | 69.140 | 24 | False | 0 | 5.85 | 19.49 |
| 2 | 0 | complete | 67.918 | 67.750 | 24 | False | 0 | 10.37 | 11.17 |

