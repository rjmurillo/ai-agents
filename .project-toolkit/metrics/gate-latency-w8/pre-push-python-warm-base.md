# Gate latency: pre-push (python)

- Commit: `ded65aa1bae255eadb0580395a7044aa5e71172f`
- Captured at: `2026-12-24T11:00:27.372930+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 9.11, 14.98, 22.14 (1/5/15 min); 0.19 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set10 ded65aa1bae255eadb0580395a7044aa5e71172f refs/heads/w8/base-python-set10 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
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
| __hook__ | hook wall clock | 20 | 188.376 | 198.717 | 182.966 | 212.918 |
| additions-advisory | job | 20 | 0.210 | 0.260 | 0.190 | 0.300 |
| bot-cascade-advisory | job | 20 | 0.660 | 0.740 | 0.610 | 0.750 |
| branch-config-prune-report | job | 20 | 0.260 | 0.290 | 0.240 | 0.380 |
| branch-context-policy | job | 20 | 0.220 | 0.260 | 0.200 | 0.260 |
| dash-prohibition | job | 20 | 0.710 | 0.850 | 0.650 | 0.860 |
| group (4) | group total (sum) | 20 | 0.480 | 0.500 | 0.470 | 0.510 |
| group (5) | group total (sum) | 20 | 26.760 | 29.410 | 26.210 | 29.480 |
| group (7) | group total (sum) | 20 | 172.760 | 187.170 | 167.850 | 196.500 |
| import-boundaries | job | 20 | 0.460 | 0.510 | 0.420 | 0.550 |
| mutation-safety | job | 20 | 0.080 | 0.090 | 0.080 | 0.090 |
| path-normalization | job | 20 | 5.250 | 5.430 | 5.170 | 5.840 |
| placeholder-identity | job | 20 | 0.260 | 0.270 | 0.260 | 0.290 |
| planning-artifacts | job | 20 | 0.090 | 0.110 | 0.060 | 0.110 |
| pre-pr-validation | job | 20 | 163.670 | 174.080 | 159.010 | 185.250 |
| push-ref-staleness | job | 20 | 0.420 | 0.740 | 0.390 | 0.900 |
| python-lint-advisory | job | 20 | 0.160 | 0.180 | 0.140 | 0.180 |
| python-type-check | job | 20 | 0.340 | 0.400 | 0.300 | 0.490 |
| python-unreachable-statements | job | 20 | 19.140 | 21.150 | 18.710 | 21.920 |
| python-unused-arguments | job | 20 | 0.850 | 0.910 | 0.800 | 0.910 |
| repair-packed-refs | job | 20 | 0.070 | 0.070 | 0.070 | 0.080 |
| repo-health | job | 20 | 0.060 | 0.070 | 0.060 | 0.070 |
| security-scan | job | 20 | 3.920 | 4.380 | 3.750 | 4.460 |
| security-suppression-policy | job | 20 | 0.220 | 0.220 | 0.210 | 0.220 |
| worktree-gc-report | job | 20 | 7.630 | 9.170 | 7.210 | 11.430 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 189.427 | 189.260 | 24 | False | 0 | 15.97 | 9.11 |
| 1 | 0 | complete | 188.060 | 187.900 | 24 | False | 0 | 15.67 | 13.56 |
| 2 | 0 | complete | 188.095 | 187.930 | 24 | False | 0 | 14.36 | 8.96 |
| 3 | 0 | complete | 193.226 | 193.070 | 24 | False | 0 | 15.05 | 18.50 |
| 4 | 0 | complete | 185.107 | 184.950 | 24 | False | 0 | 10.60 | 3.36 |
| 5 | 0 | complete | 182.966 | 182.780 | 24 | False | 0 | 11.46 | 4.14 |
| 6 | 0 | complete | 185.067 | 184.910 | 24 | False | 0 | 11.17 | 6.19 |
| 7 | 0 | complete | 188.376 | 188.220 | 24 | False | 0 | 14.26 | 10.52 |
| 8 | 0 | complete | 189.596 | 189.430 | 24 | False | 0 | 15.00 | 14.73 |
| 9 | 0 | complete | 184.247 | 184.090 | 24 | False | 0 | 14.59 | 5.51 |
| 10 | 0 | complete | 184.736 | 184.580 | 24 | False | 0 | 7.55 | 6.35 |
| 11 | 0 | complete | 190.018 | 189.860 | 24 | False | 0 | 11.73 | 15.12 |
| 12 | 0 | complete | 192.975 | 192.820 | 24 | False | 0 | 15.08 | 12.42 |
| 13 | 0 | complete | 185.028 | 184.870 | 24 | False | 0 | 10.37 | 5.52 |
| 14 | 0 | complete | 212.918 | 212.760 | 24 | False | 0 | 10.84 | 28.30 |
| 15 | 0 | complete | 190.910 | 190.750 | 24 | False | 0 | 15.18 | 18.80 |
| 16 | 0 | complete | 190.263 | 190.100 | 24 | False | 0 | 12.62 | 20.89 |
| 17 | 0 | complete | 193.755 | 193.590 | 24 | False | 0 | 14.10 | 14.28 |
| 18 | 0 | complete | 198.717 | 198.560 | 24 | False | 0 | 14.13 | 19.17 |
| 19 | 0 | complete | 186.663 | 186.500 | 24 | False | 0 | 14.78 | 8.92 |

