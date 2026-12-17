# Gate latency: pre-push (python)

- Commit: `67b4f3380e1d062fbb713958e8eaa1446fefbd00`
- Captured at: `2026-12-16T01:59:08.910757+00:00`
- Repetitions: 3
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 8.29, 6.30, 10.77 (1/5/15 min); 0.17 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python 67b4f3380e1d062fbb713958e8eaa1446fefbd00 refs/heads/w8/head-python 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 3 calls merged)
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
| __hook__ | hook wall clock | 3 | 57.102 | 56.112 | 55.076 |
| additions-advisory | job | 3 | 0.230 | 0.210 | 0.210 |
| bot-cascade-advisory | job | 3 | 0.740 | 0.630 | 0.610 |
| branch-config-prune-report | job | 3 | 0.230 | 0.190 | 0.180 |
| branch-context-policy | job | 3 | 0.230 | 0.220 | 0.220 |
| dash-prohibition | job | 3 | 1.070 | 0.920 | 0.860 |
| group (4) | group total (sum) | 3 | 0.500 | 0.490 | 0.480 |
| group (5) | group total (sum) | 3 | 26.130 | 24.930 | 24.640 |
| group (7) | group total (sum) | 3 | 38.710 | 38.410 | 37.010 |
| import-boundaries | job | 3 | 0.420 | 0.390 | 0.380 |
| mutation-safety | job | 3 | 0.080 | 0.080 | 0.070 |
| path-normalization | job | 3 | 5.140 | 4.730 | 4.660 |
| placeholder-identity | job | 3 | 0.270 | 0.260 | 0.260 |
| planning-artifacts | job | 3 | 0.100 | 0.080 | 0.070 |
| pre-pr-validation | job | 3 | 30.670 | 30.260 | 29.610 |
| push-ref-staleness | job | 3 | 0.550 | 0.540 | 0.480 |
| python-lint-advisory | job | 3 | 0.180 | 0.170 | 0.160 |
| python-type-check | job | 3 | 0.930 | 0.860 | 0.840 |
| python-unreachable-statements | job | 3 | 18.360 | 17.770 | 17.620 |
| python-unused-arguments | job | 3 | 0.850 | 0.810 | 0.790 |
| repair-packed-refs | job | 3 | 0.070 | 0.070 | 0.060 |
| repo-health | job | 3 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 3 | 6.680 | 6.680 | 6.550 |
| security-suppression-policy | job | 3 | 0.230 | 0.230 | 0.220 |
| worktree-gc-report | job | 3 | 5.980 | 5.900 | 5.340 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 55.076 | 54.940 | 24 | False | 0 | 1.82 | 8.29 |
| 1 | 0 | complete | 56.112 | 55.970 | 24 | False | 0 | 5.38 | 10.88 |
| 2 | 0 | complete | 57.102 | 56.960 | 24 | False | 0 | 4.24 | 7.38 |

