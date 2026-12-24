# Gate latency: pre-push (workflows)

- Commit: `427d8b276721d2b1ea99ad99a378dd38a503c9d8`
- Captured at: `2026-12-24T13:50:17.875677+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 5.27, 8.53, 11.25 (1/5/15 min); 0.11 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows-set10 427d8b276721d2b1ea99ad99a378dd38a503c9d8 refs/heads/w8/head-workflows-set10 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
```

## Change class

- `workflows`: `.github/workflows/pytest.yml`

## Declared vs measured

- Declared budget (`lefthook.yml` `timeout:` sum, imported unmodified from `lefthook_budget_model.declared_budget`): 3330.0 seconds

n=5 is below 20: p95 in this report is an upper-order statistic of the observed samples, not a tail estimate.

## Latency by scope

Hook `piped` flag: true. A non-zero exit is treated as truncation (lefthook's piped semantics: a failed job skips the remainder), even at n=1. This is a deliberate conservative false positive: a piped hook whose LAST job fails ran every job and is still classified `truncated`, because excluding one valid sample costs less than including one invalid one.

The summaries below cover all 5 repetitions.

A `group (N)` row is lefthook's own total for a group, which is the sum of its members rather than wall clock, so a parallel group can report more than the whole hook took (ci-scripts.md MUST-17). Those rows are marked; scheduling comes from `lefthook.yml`, never from this arithmetic.

| scope | kind | n | worst observed of n runs | p50 | min |
|---|---|---|---|---|---|
| __hook__ | hook wall clock | 5 | 100.102 | 94.130 | 92.349 |
| additions-advisory | job | 5 | 0.280 | 0.250 | 0.220 |
| bot-cascade-advisory | job | 5 | 0.840 | 0.680 | 0.620 |
| branch-config-prune-report | job | 5 | 0.270 | 0.260 | 0.240 |
| branch-context-policy | job | 5 | 0.240 | 0.220 | 0.220 |
| dash-prohibition | job | 5 | 1.620 | 1.320 | 1.260 |
| group (4) | group total (sum) | 5 | 0.570 | 0.530 | 0.520 |
| group (5) | group total (sum) | 5 | 29.600 | 27.410 | 26.600 |
| group (7) | group total (sum) | 5 | 77.200 | 70.380 | 68.440 |
| import-boundaries | job | 5 | 0.520 | 0.470 | 0.430 |
| mutation-safety | job | 5 | 0.090 | 0.080 | 0.080 |
| path-normalization | job | 5 | 5.750 | 5.250 | 5.100 |
| placeholder-identity | job | 5 | 0.290 | 0.270 | 0.270 |
| planning-artifacts | job | 5 | 0.100 | 0.090 | 0.070 |
| pre-pr-validation | job | 5 | 65.040 | 61.020 | 59.060 |
| push-ref-staleness | job | 5 | 0.470 | 0.430 | 0.390 |
| python-unreachable-statements | job | 5 | 20.870 | 19.340 | 18.680 |
| python-unused-arguments | job | 5 | 1.020 | 0.870 | 0.800 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.070 | 0.060 | 0.060 |
| security-scan | job | 5 | 14.130 | 13.110 | 13.070 |
| security-suppression-policy | job | 5 | 0.280 | 0.260 | 0.260 |
| workflow-local-run | job | 5 | 0.400 | 0.340 | 0.320 |
| worktree-gc-report | job | 5 | 10.420 | 8.830 | 7.920 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 92.349 | 92.190 | 23 | False | 0 | 2.99 | 5.27 |
| 1 | 0 | complete | 94.130 | 93.980 | 23 | False | 0 | 3.62 | 12.06 |
| 2 | 0 | complete | 93.107 | 92.950 | 23 | False | 0 | 6.22 | 6.79 |
| 3 | 0 | complete | 97.871 | 97.710 | 23 | False | 0 | 13.48 | 15.88 |
| 4 | 0 | complete | 100.102 | 99.940 | 23 | False | 0 | 10.75 | 19.73 |

