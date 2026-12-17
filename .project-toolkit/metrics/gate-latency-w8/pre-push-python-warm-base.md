# Gate latency: pre-push (python)

- Commit: `b9d5a6fec3cefc7987d3a2885690e97a7022e7b9`
- Captured at: `2026-12-17T10:01:52.215417+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 5.92, 6.13, 4.88 (1/5/15 min); 0.12 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set4 b9d5a6fec3cefc7987d3a2885690e97a7022e7b9 refs/heads/w8/base-python-set4 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 167.383 | 172.895 | 163.397 | 181.134 |
| additions-advisory | job | 20 | 0.210 | 0.240 | 0.180 | 0.260 |
| bot-cascade-advisory | job | 20 | 0.660 | 1.090 | 0.610 | 1.100 |
| branch-config-prune-report | job | 20 | 0.210 | 0.260 | 0.190 | 0.270 |
| branch-context-policy | job | 20 | 0.220 | 0.230 | 0.190 | 0.230 |
| dash-prohibition | job | 20 | 0.680 | 0.800 | 0.610 | 0.800 |
| group (4) | group total (sum) | 20 | 0.450 | 0.460 | 0.440 | 0.460 |
| group (5) | group total (sum) | 20 | 24.360 | 27.150 | 23.880 | 27.380 |
| group (7) | group total (sum) | 20 | 151.180 | 156.190 | 147.610 | 162.570 |
| import-boundaries | job | 20 | 0.380 | 0.420 | 0.360 | 0.430 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.690 | 4.780 | 4.590 | 4.790 |
| placeholder-identity | job | 20 | 0.250 | 0.250 | 0.240 | 0.260 |
| planning-artifacts | job | 20 | 0.080 | 0.100 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 145.160 | 150.250 | 141.680 | 155.830 |
| push-ref-staleness | job | 20 | 0.440 | 0.570 | 0.380 | 1.380 |
| python-lint-advisory | job | 20 | 0.150 | 0.170 | 0.130 | 0.200 |
| python-type-check | job | 20 | 0.310 | 0.340 | 0.290 | 0.400 |
| python-unreachable-statements | job | 20 | 17.500 | 20.290 | 17.180 | 20.370 |
| python-unused-arguments | job | 20 | 0.740 | 0.780 | 0.720 | 0.780 |
| repair-packed-refs | job | 20 | 0.060 | 0.060 | 0.060 | 0.070 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 3.250 | 3.960 | 3.160 | 4.210 |
| security-suppression-policy | job | 20 | 0.200 | 0.210 | 0.200 | 0.210 |
| worktree-gc-report | job | 20 | 4.380 | 4.850 | 4.200 | 4.890 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 167.711 | 167.590 | 24 | False | 0 | 8.31 | 5.92 |
| 1 | 0 | complete | 167.383 | 167.260 | 24 | False | 0 | 8.45 | 7.93 |
| 2 | 0 | complete | 167.864 | 167.740 | 24 | False | 0 | 15.11 | 9.05 |
| 3 | 0 | complete | 171.043 | 170.920 | 24 | False | 0 | 10.41 | 6.94 |
| 4 | 0 | complete | 166.151 | 166.030 | 24 | False | 0 | 8.56 | 6.85 |
| 5 | 0 | complete | 167.509 | 167.380 | 24 | False | 0 | 12.15 | 7.70 |
| 6 | 0 | complete | 172.182 | 172.060 | 24 | False | 0 | 14.24 | 7.24 |
| 7 | 0 | complete | 167.082 | 166.960 | 24 | False | 0 | 15.79 | 6.83 |
| 8 | 0 | complete | 167.306 | 167.180 | 24 | False | 0 | 11.57 | 8.30 |
| 9 | 0 | complete | 169.951 | 169.830 | 24 | False | 0 | 10.82 | 11.83 |
| 10 | 0 | complete | 181.134 | 181.010 | 24 | False | 0 | 15.25 | 26.59 |
| 11 | 0 | complete | 172.895 | 172.770 | 24 | False | 0 | 14.03 | 9.90 |
| 12 | 0 | complete | 164.140 | 164.020 | 24 | False | 0 | 7.95 | 2.29 |
| 13 | 0 | complete | 164.131 | 164.010 | 24 | False | 0 | 3.84 | 2.00 |
| 14 | 0 | complete | 167.778 | 167.660 | 24 | False | 0 | 3.71 | 1.97 |
| 15 | 0 | complete | 168.037 | 167.920 | 24 | False | 0 | 3.42 | 2.09 |
| 16 | 0 | complete | 163.397 | 163.280 | 24 | False | 0 | 3.94 | 1.44 |
| 17 | 0 | complete | 166.504 | 166.380 | 24 | False | 0 | 4.88 | 4.42 |
| 18 | 0 | complete | 163.837 | 163.710 | 24 | False | 0 | 5.33 | 1.94 |
| 19 | 0 | complete | 163.497 | 163.380 | 24 | False | 0 | 3.80 | 1.98 |
