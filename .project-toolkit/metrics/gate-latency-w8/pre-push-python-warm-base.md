# Gate latency: pre-push (python)

- Commit: `a21812159c9d67c78b995fa019a627d6ca42b7cf`
- Captured at: `2026-12-17T16:49:24.018975+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 3.01, 4.71, 6.54 (1/5/15 min); 0.06 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set5 a21812159c9d67c78b995fa019a627d6ca42b7cf refs/heads/w8/base-python-set5 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 165.379 | 168.563 | 164.234 | 170.267 |
| additions-advisory | job | 20 | 0.200 | 0.220 | 0.180 | 0.220 |
| bot-cascade-advisory | job | 20 | 0.640 | 0.790 | 0.570 | 2.180 |
| branch-config-prune-report | job | 20 | 0.200 | 0.220 | 0.180 | 0.220 |
| branch-context-policy | job | 20 | 0.210 | 0.220 | 0.190 | 0.230 |
| dash-prohibition | job | 20 | 0.680 | 0.910 | 0.640 | 1.100 |
| group (4) | group total (sum) | 20 | 0.450 | 0.460 | 0.440 | 0.460 |
| group (5) | group total (sum) | 20 | 24.280 | 24.810 | 23.980 | 25.400 |
| group (7) | group total (sum) | 20 | 149.430 | 152.280 | 148.300 | 153.440 |
| import-boundaries | job | 20 | 0.380 | 0.400 | 0.350 | 0.420 |
| mutation-safety | job | 20 | 0.080 | 0.080 | 0.070 | 0.080 |
| path-normalization | job | 20 | 4.780 | 4.860 | 4.710 | 4.920 |
| placeholder-identity | job | 20 | 0.250 | 0.250 | 0.250 | 0.250 |
| planning-artifacts | job | 20 | 0.080 | 0.100 | 0.060 | 0.100 |
| pre-pr-validation | job | 20 | 143.530 | 145.840 | 142.490 | 146.340 |
| push-ref-staleness | job | 20 | 0.450 | 1.240 | 0.350 | 2.560 |
| python-lint-advisory | job | 20 | 0.160 | 0.170 | 0.130 | 0.170 |
| python-type-check | job | 20 | 0.300 | 0.330 | 0.290 | 0.330 |
| python-unreachable-statements | job | 20 | 17.410 | 17.740 | 17.190 | 18.120 |
| python-unused-arguments | job | 20 | 0.740 | 0.780 | 0.720 | 0.790 |
| repair-packed-refs | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| repo-health | job | 20 | 0.060 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 20 | 3.200 | 3.470 | 3.160 | 5.520 |
| security-suppression-policy | job | 20 | 0.200 | 0.200 | 0.200 | 0.210 |
| worktree-gc-report | job | 20 | 4.330 | 4.550 | 4.260 | 4.610 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 166.721 | 166.600 | 24 | False | 0 | 8.10 | 3.01 |
| 1 | 0 | complete | 166.196 | 166.070 | 24 | False | 0 | 7.09 | 2.67 |
| 2 | 0 | complete | 165.758 | 165.630 | 24 | False | 0 | 7.80 | 3.88 |
| 3 | 0 | complete | 165.281 | 165.160 | 24 | False | 0 | 10.51 | 2.57 |
| 4 | 0 | complete | 167.110 | 166.980 | 24 | False | 0 | 8.37 | 1.76 |
| 5 | 0 | complete | 165.167 | 165.040 | 24 | False | 0 | 5.56 | 2.05 |
| 6 | 0 | complete | 168.563 | 168.430 | 24 | False | 0 | 9.10 | 3.86 |
| 7 | 0 | complete | 168.207 | 168.080 | 24 | False | 0 | 6.19 | 7.18 |
| 8 | 0 | complete | 167.762 | 167.640 | 24 | False | 0 | 9.54 | 3.51 |
| 9 | 0 | complete | 164.862 | 164.740 | 24 | False | 0 | 9.82 | 2.06 |
| 10 | 0 | complete | 164.277 | 164.150 | 24 | False | 0 | 3.59 | 2.34 |
| 11 | 0 | complete | 164.553 | 164.430 | 24 | False | 0 | 4.86 | 1.66 |
| 12 | 0 | complete | 170.267 | 170.140 | 24 | False | 0 | 4.93 | 3.14 |
| 13 | 0 | complete | 165.067 | 164.940 | 24 | False | 0 | 4.64 | 1.49 |
| 14 | 0 | complete | 164.234 | 164.110 | 24 | False | 0 | 4.10 | 1.40 |
| 15 | 0 | complete | 165.686 | 165.560 | 24 | False | 0 | 3.51 | 1.62 |
| 16 | 0 | complete | 165.379 | 165.250 | 24 | False | 0 | 3.33 | 1.95 |
| 17 | 0 | complete | 167.608 | 167.480 | 24 | False | 0 | 10.16 | 3.05 |
| 18 | 0 | complete | 164.240 | 164.120 | 24 | False | 0 | 3.98 | 1.86 |
| 19 | 0 | complete | 164.532 | 164.410 | 24 | False | 0 | 3.39 | 2.19 |
