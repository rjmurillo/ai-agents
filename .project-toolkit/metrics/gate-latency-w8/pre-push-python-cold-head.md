# Gate latency: pre-push (python)

- Commit: `e27da35e4aa9f6b54f1a5c9f6daa5b86a3b8684d`
- Captured at: `2026-12-23T11:19:08.187518+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 5.94, 4.86, 4.28 (1/5/15 min); 0.12 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set8 e27da35e4aa9f6b54f1a5c9f6daa5b86a3b8684d refs/heads/w8/head-python-set8 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 63.038 | 62.872 | 62.476 |
| additions-advisory | job | 3 | 0.230 | 0.220 | 0.220 |
| bot-cascade-advisory | job | 3 | 0.680 | 0.670 | 0.660 |
| branch-config-prune-report | job | 3 | 0.270 | 0.250 | 0.250 |
| branch-context-policy | job | 3 | 0.260 | 0.250 | 0.200 |
| dash-prohibition | job | 3 | 1.260 | 1.190 | 1.190 |
| group (4) | group total (sum) | 3 | 0.550 | 0.540 | 0.530 |
| group (5) | group total (sum) | 3 | 26.910 | 26.830 | 26.420 |
| group (7) | group total (sum) | 3 | 41.730 | 41.380 | 41.380 |
| import-boundaries | job | 3 | 0.470 | 0.450 | 0.440 |
| mutation-safety | job | 3 | 0.090 | 0.090 | 0.080 |
| path-normalization | job | 3 | 5.210 | 5.150 | 5.140 |
| placeholder-identity | job | 3 | 0.270 | 0.270 | 0.260 |
| planning-artifacts | job | 3 | 0.110 | 0.100 | 0.090 |
| pre-pr-validation | job | 3 | 32.060 | 31.990 | 31.840 |
| push-ref-staleness | job | 3 | 0.460 | 0.420 | 0.410 |
| python-lint-advisory | job | 3 | 0.180 | 0.140 | 0.130 |
| python-type-check | job | 3 | 0.920 | 0.870 | 0.850 |
| python-unreachable-statements | job | 3 | 18.880 | 18.780 | 18.450 |
| python-unused-arguments | job | 3 | 0.890 | 0.830 | 0.810 |
| repair-packed-refs | job | 3 | 0.080 | 0.070 | 0.070 |
| repo-health | job | 3 | 0.070 | 0.070 | 0.060 |
| security-scan | job | 3 | 10.810 | 10.760 | 10.750 |
| security-suppression-policy | job | 3 | 0.280 | 0.260 | 0.260 |
| worktree-gc-report | job | 3 | 7.480 | 7.370 | 7.220 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 63.038 | 62.870 | 24 | False | 0 | 2.98 | 5.94 |
| 1 | 0 | complete | 62.872 | 62.710 | 24 | False | 0 | 2.31 | 5.55 |
| 2 | 0 | complete | 62.476 | 62.320 | 24 | False | 0 | 1.74 | 9.51 |

