# Gate latency: pre-push (python)

- Commit: `2513acf58adf919450e5efabc304b79baa3eb4b6`
- Captured at: `2026-12-24T21:21:21.907222+00:00`
- Repetitions: 20
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 12.48, 14.10, 14.57 (1/5/15 min); 0.26 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class python --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-python-set11 2513acf58adf919450e5efabc304b79baa3eb4b6 refs/heads/w8/base-python-set11 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 20 calls merged)
```

## Change class

- `python`: `scripts/ci/lefthook_budget_model.py`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=19 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

1 of 20 repetitions were excluded from the summaries below because they did not measure the whole hook (1 truncated); see the per-repetition table for which repetition was which (REQ-027 D1).

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 19 | 216.088 | 192.091 | 183.352 |
| additions-advisory | job | 19 | 0.290 | 0.220 | 0.190 |
| bot-cascade-advisory | job | 19 | 0.850 | 0.630 | 0.590 |
| branch-config-prune-report | job | 19 | 0.350 | 0.270 | 0.240 |
| branch-context-policy | job | 19 | 0.270 | 0.240 | 0.200 |
| dash-prohibition | job | 19 | 0.990 | 0.710 | 0.630 |
| group (4) | group total (sum) | 19 | 0.520 | 0.480 | 0.470 |
| group (5) | group total (sum) | 19 | 30.950 | 27.280 | 26.310 |
| group (7) | group total (sum) | 19 | 202.780 | 177.300 | 168.220 |
| import-boundaries | job | 19 | 0.640 | 0.480 | 0.440 |
| mutation-safety | job | 19 | 0.100 | 0.080 | 0.080 |
| path-normalization | job | 19 | 6.330 | 5.370 | 5.110 |
| placeholder-identity | job | 19 | 0.300 | 0.260 | 0.250 |
| planning-artifacts | job | 19 | 0.110 | 0.080 | 0.060 |
| pre-pr-validation | job | 19 | 188.380 | 167.770 | 159.280 |
| push-ref-staleness | job | 19 | 1.080 | 0.420 | 0.330 |
| python-lint-advisory | job | 19 | 0.220 | 0.160 | 0.130 |
| python-type-check | job | 19 | 0.450 | 0.330 | 0.310 |
| python-unreachable-statements | job | 19 | 21.940 | 19.500 | 18.940 |
| python-unused-arguments | job | 19 | 1.250 | 0.870 | 0.830 |
| repair-packed-refs | job | 19 | 0.080 | 0.070 | 0.070 |
| repo-health | job | 19 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 19 | 4.850 | 3.920 | 3.710 |
| security-suppression-policy | job | 19 | 0.230 | 0.220 | 0.210 |
| worktree-gc-report | job | 19 | 12.410 | 8.260 | 7.350 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 1 | truncated | 190.486 | 190.330 | 24 | False | 0 | 9.70 | 12.48 |
| 1 | 0 | complete | 204.014 | 203.850 | 24 | False | 0 | 15.57 | 20.04 |
| 2 | 0 | complete | 206.066 | 205.900 | 24 | False | 0 | 15.95 | 21.16 |
| 3 | 0 | complete | 197.886 | 197.710 | 24 | False | 0 | 13.55 | 17.80 |
| 4 | 0 | complete | 190.827 | 190.670 | 24 | False | 0 | 13.53 | 10.59 |
| 5 | 0 | complete | 191.408 | 191.250 | 24 | False | 0 | 12.30 | 6.77 |
| 6 | 0 | complete | 205.066 | 204.900 | 24 | False | 0 | 14.97 | 20.26 |
| 7 | 0 | complete | 191.438 | 191.280 | 24 | False | 0 | 14.93 | 11.87 |
| 8 | 0 | complete | 196.272 | 196.110 | 24 | False | 0 | 15.59 | 11.46 |
| 9 | 0 | complete | 191.312 | 191.150 | 24 | False | 0 | 14.98 | 13.68 |
| 10 | 0 | complete | 192.091 | 191.920 | 24 | False | 0 | 13.62 | 25.63 |
| 11 | 0 | complete | 187.846 | 187.690 | 24 | False | 0 | 13.56 | 7.97 |
| 12 | 0 | complete | 183.352 | 183.200 | 24 | False | 0 | 8.64 | 4.17 |
| 13 | 0 | complete | 191.754 | 191.590 | 24 | False | 0 | 8.84 | 22.78 |
| 14 | 0 | complete | 195.834 | 195.680 | 24 | False | 0 | 15.49 | 17.83 |
| 15 | 0 | complete | 186.581 | 186.420 | 24 | False | 0 | 12.94 | 4.53 |
| 16 | 0 | complete | 198.138 | 197.970 | 24 | False | 0 | 16.00 | 20.65 |
| 17 | 0 | complete | 216.088 | 215.920 | 24 | False | 0 | 15.87 | 26.78 |
| 18 | 0 | complete | 206.020 | 205.850 | 24 | False | 0 | 15.66 | 13.52 |
| 19 | 0 | complete | 189.527 | 189.360 | 24 | False | 0 | 11.19 | 6.90 |

