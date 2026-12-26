# Gate latency: pre-push (python)

- Commit: `f98ac75f049bcf89b989fb1996ce364b82cfa5eb`
- Captured at: `2026-12-25T22:48:21.335566+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 21.82, 19.16, 24.37 (1/5/15 min); 0.45 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set11 f98ac75f049bcf89b989fb1996ce364b82cfa5eb refs/heads/w8/head-python-set11 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 77.729 | 72.902 | 71.836 |
| additions-advisory | job | 3 | 0.270 | 0.240 | 0.240 |
| bot-cascade-advisory | job | 3 | 0.680 | 0.670 | 0.560 |
| branch-config-prune-report | job | 3 | 0.260 | 0.260 | 0.260 |
| branch-context-policy | job | 3 | 0.220 | 0.210 | 0.200 |
| dash-prohibition | job | 3 | 1.430 | 1.390 | 1.320 |
| group (4) | group total (sum) | 3 | 0.550 | 0.550 | 0.540 |
| group (5) | group total (sum) | 3 | 27.770 | 27.510 | 27.250 |
| group (7) | group total (sum) | 3 | 56.510 | 54.060 | 51.180 |
| import-boundaries | job | 3 | 0.490 | 0.480 | 0.460 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 3 | 5.280 | 5.120 | 5.030 |
| placeholder-identity | job | 3 | 0.280 | 0.280 | 0.270 |
| planning-artifacts | job | 3 | 0.100 | 0.090 | 0.060 |
| pre-pr-validation | job | 3 | 42.940 | 38.500 | 38.100 |
| push-ref-staleness | job | 3 | 0.500 | 0.330 | 0.330 |
| python-lint-advisory | job | 3 | 0.190 | 0.160 | 0.140 |
| python-type-check | job | 3 | 0.980 | 0.940 | 0.880 |
| python-unreachable-statements | job | 3 | 19.480 | 19.340 | 19.230 |
| python-unused-arguments | job | 3 | 0.930 | 0.860 | 0.810 |
| repair-packed-refs | job | 3 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 3 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 3 | 14.050 | 13.670 | 13.260 |
| security-suppression-policy | job | 3 | 0.280 | 0.270 | 0.270 |
| worktree-gc-report | job | 3 | 13.850 | 11.260 | 10.360 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 77.729 | 77.580 | 24 | False | 0 | 8.75 | 21.82 |
| 1 | 0 | complete | 71.836 | 71.700 | 24 | False | 0 | 11.65 | 14.06 |
| 2 | 0 | complete | 72.902 | 72.760 | 24 | False | 0 | 14.54 | 20.58 |

