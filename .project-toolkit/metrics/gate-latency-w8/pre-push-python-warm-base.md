# Gate latency: pre-push (python)

- Commit: `653136c8d32668520f0a6a6d1fad2a2e0d068f99`
- Captured at: `2026-12-23T09:05:15.888004+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 2.30, 3.18, 2.19 (1/5/15 min); 0.05 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set8 653136c8d32668520f0a6a6d1fad2a2e0d068f99 refs/heads/w8/base-python-set8 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
```

## Change class

- `python`: `scripts/ci/lefthook_budget_model.py`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 20 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | p50 | p95 | min | max |
|---|---|---|---|---|---|---|
| __hook__ | hook wall clock | 20 | 178.018 | 179.459 | 176.960 | 181.592 |
| additions-advisory | job | 20 | 0.210 | 0.240 | 0.180 | 0.240 |
| bot-cascade-advisory | job | 20 | 0.660 | 0.750 | 0.570 | 0.760 |
| branch-config-prune-report | job | 20 | 0.260 | 0.280 | 0.240 | 0.300 |
| branch-context-policy | job | 20 | 0.210 | 0.250 | 0.190 | 0.270 |
| dash-prohibition | job | 20 | 0.730 | 0.950 | 0.660 | 2.010 |
| group (4) | group total (sum) | 20 | 0.460 | 0.470 | 0.460 | 0.470 |
| group (5) | group total (sum) | 20 | 25.820 | 26.040 | 25.630 | 26.920 |
| group (7) | group total (sum) | 20 | 162.990 | 164.610 | 161.970 | 166.330 |
| import-boundaries | job | 20 | 0.440 | 0.470 | 0.420 | 0.480 |
| mutation-safety | job | 20 | 0.080 | 0.090 | 0.080 | 0.090 |
| path-normalization | job | 20 | 5.090 | 5.140 | 5.050 | 5.200 |
| placeholder-identity | job | 20 | 0.250 | 0.260 | 0.250 | 0.260 |
| planning-artifacts | job | 20 | 0.080 | 0.100 | 0.060 | 0.110 |
| pre-pr-validation | job | 20 | 154.890 | 156.550 | 154.050 | 157.900 |
| push-ref-staleness | job | 20 | 0.470 | 0.640 | 0.400 | 0.750 |
| python-lint-advisory | job | 20 | 0.160 | 0.190 | 0.130 | 0.200 |
| python-type-check | job | 20 | 0.320 | 0.350 | 0.300 | 0.350 |
| python-unreachable-statements | job | 20 | 18.360 | 18.520 | 18.240 | 18.550 |
| python-unused-arguments | job | 20 | 0.840 | 0.910 | 0.810 | 0.910 |
| repair-packed-refs | job | 20 | 0.070 | 0.070 | 0.060 | 0.090 |
| repo-health | job | 20 | 0.060 | 0.080 | 0.060 | 0.080 |
| security-scan | job | 20 | 3.320 | 3.440 | 3.270 | 3.860 |
| security-suppression-policy | job | 20 | 0.210 | 0.210 | 0.210 | 0.210 |
| worktree-gc-report | job | 20 | 6.420 | 6.590 | 6.300 | 6.640 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 177.950 | 177.770 | 24 | False | 0 | 7.78 | 2.30 |
| 1 | 0 | complete | 178.322 | 178.170 | 24 | False | 0 | 5.54 | 2.58 |
| 2 | 0 | complete | 178.653 | 178.500 | 24 | False | 0 | 5.29 | 2.20 |
| 3 | 0 | complete | 179.003 | 178.850 | 24 | False | 0 | 6.05 | 2.73 |
| 4 | 0 | complete | 177.825 | 177.670 | 24 | False | 0 | 5.69 | 1.93 |
| 5 | 0 | complete | 178.102 | 177.940 | 24 | False | 0 | 9.03 | 2.24 |
| 6 | 0 | complete | 179.459 | 179.310 | 24 | False | 0 | 5.43 | 1.76 |
| 7 | 0 | complete | 177.629 | 177.480 | 24 | False | 0 | 12.52 | 2.49 |
| 8 | 0 | complete | 178.252 | 178.080 | 24 | False | 0 | 5.70 | 1.83 |
| 9 | 0 | complete | 178.607 | 178.450 | 24 | False | 0 | 9.20 | 2.20 |
| 10 | 0 | complete | 177.590 | 177.440 | 24 | False | 0 | 4.84 | 2.24 |
| 11 | 0 | complete | 177.834 | 177.680 | 24 | False | 0 | 4.36 | 4.12 |
| 12 | 0 | complete | 178.018 | 177.850 | 24 | False | 0 | 6.79 | 1.78 |
| 13 | 0 | complete | 177.308 | 177.150 | 24 | False | 0 | 9.06 | 2.37 |
| 14 | 0 | complete | 181.592 | 181.440 | 24 | False | 0 | 6.14 | 1.76 |
| 15 | 0 | complete | 177.929 | 177.770 | 24 | False | 0 | 5.56 | 2.00 |
| 16 | 0 | complete | 178.068 | 177.900 | 24 | False | 0 | 4.29 | 1.65 |
| 17 | 0 | complete | 178.198 | 178.050 | 24 | False | 0 | 4.36 | 2.93 |
| 18 | 0 | complete | 177.893 | 177.720 | 24 | False | 0 | 7.38 | 2.07 |
| 19 | 0 | complete | 176.960 | 176.810 | 24 | False | 0 | 4.95 | 1.52 |

