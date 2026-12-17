# Gate latency: pre-push (python)

- Commit: `7a73789aad7707c588e93dac64f83953855b19a5`
- Captured at: `2026-12-17T16:50:20.177437+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 7.09, 5.46, 6.68 (1/5/15 min); 0.15 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-python-set5 7a73789aad7707c588e93dac64f83953855b19a5 refs/heads/w8/head-python-set5 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 55.354 | 57.457 | 54.707 | 58.021 |
| additions-advisory | job | 20 | 0.220 | 0.240 | 0.200 | 0.260 |
| bot-cascade-advisory | job | 20 | 0.680 | 1.070 | 0.600 | 1.150 |
| branch-config-prune-report | job | 20 | 0.210 | 0.220 | 0.180 | 0.220 |
| branch-context-policy | job | 20 | 0.210 | 0.230 | 0.190 | 0.230 |
| dash-prohibition | job | 20 | 0.920 | 0.990 | 0.850 | 1.150 |
| group (4) | group total (sum) | 20 | 0.480 | 0.500 | 0.470 | 0.510 |
| group (5) | group total (sum) | 20 | 24.510 | 25.580 | 24.290 | 25.790 |
| group (7) | group total (sum) | 20 | 35.940 | 37.900 | 35.430 | 38.220 |
| import-boundaries | job | 20 | 0.380 | 0.400 | 0.350 | 0.400 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.770 | 4.950 | 4.740 | 4.950 |
| placeholder-identity | job | 20 | 0.250 | 0.260 | 0.250 | 0.270 |
| planning-artifacts | job | 20 | 0.070 | 0.090 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 29.460 | 30.420 | 29.080 | 31.260 |
| push-ref-staleness | job | 20 | 0.410 | 0.640 | 0.360 | 0.970 |
| python-lint-advisory | job | 20 | 0.150 | 0.170 | 0.130 | 0.180 |
| python-type-check | job | 20 | 0.320 | 0.350 | 0.310 | 0.360 |
| python-unreachable-statements | job | 20 | 17.380 | 18.220 | 17.210 | 18.530 |
| python-unused-arguments | job | 20 | 0.750 | 0.780 | 0.720 | 0.810 |
| repair-packed-refs | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 7.160 | 7.800 | 7.040 | 8.310 |
| security-suppression-policy | job | 20 | 0.220 | 0.240 | 0.220 | 0.250 |
| worktree-gc-report | job | 20 | 4.970 | 5.280 | 4.770 | 5.930 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 55.710 | 55.580 | 24 | False | 0 | 3.01 | 7.09 |
| 1 | 0 | complete | 56.940 | 56.820 | 24 | False | 0 | 2.67 | 8.04 |
| 2 | 0 | complete | 55.546 | 55.420 | 24 | False | 0 | 3.88 | 10.51 |
| 3 | 0 | complete | 54.921 | 54.800 | 24 | False | 0 | 2.57 | 8.37 |
| 4 | 0 | complete | 55.129 | 55.010 | 24 | False | 0 | 1.76 | 5.56 |
| 5 | 0 | complete | 56.072 | 55.950 | 24 | False | 0 | 2.05 | 9.10 |
| 6 | 0 | complete | 55.445 | 55.320 | 24 | False | 0 | 3.86 | 6.19 |
| 7 | 0 | complete | 56.740 | 56.610 | 24 | False | 0 | 7.18 | 9.54 |
| 8 | 0 | complete | 55.360 | 55.240 | 24 | False | 0 | 3.51 | 9.82 |
| 9 | 0 | complete | 55.354 | 55.230 | 24 | False | 0 | 2.06 | 3.59 |
| 10 | 0 | complete | 55.467 | 55.340 | 24 | False | 0 | 2.34 | 4.86 |
| 11 | 0 | complete | 57.457 | 57.330 | 24 | False | 0 | 1.66 | 4.93 |
| 12 | 0 | complete | 55.153 | 55.030 | 24 | False | 0 | 3.14 | 4.64 |
| 13 | 0 | complete | 54.710 | 54.580 | 24 | False | 0 | 1.49 | 4.10 |
| 14 | 0 | complete | 54.707 | 54.580 | 24 | False | 0 | 1.40 | 3.51 |
| 15 | 0 | complete | 55.082 | 54.960 | 24 | False | 0 | 1.57 | 3.33 |
| 16 | 0 | complete | 55.303 | 55.180 | 24 | False | 0 | 1.95 | 10.16 |
| 17 | 0 | complete | 54.969 | 54.840 | 24 | False | 0 | 3.05 | 3.98 |
| 18 | 0 | complete | 55.233 | 55.110 | 24 | False | 0 | 1.86 | 3.39 |
| 19 | 0 | complete | 58.021 | 57.890 | 24 | False | 0 | 2.19 | 7.58 |
