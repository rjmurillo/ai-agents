# Gate latency: pre-push (workflows)

- Commit: `13d9db2228666f4f8c0659b4fdc9cebe33c286eb`
- Captured at: `2026-12-25T20:36:21.960847+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.10
- Load average: 26.49, 23.18, 41.78 (1/5/15 min); 0.55 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/head-workflows-set11 13d9db2228666f4f8c0659b4fdc9cebe33c286eb refs/heads/w8/head-workflows-set11 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 99.341 | 95.119 | 92.382 |
| additions-advisory | job | 5 | 0.260 | 0.250 | 0.230 |
| bot-cascade-advisory | job | 5 | 0.680 | 0.640 | 0.580 |
| branch-config-prune-report | job | 5 | 0.290 | 0.250 | 0.230 |
| branch-context-policy | job | 5 | 0.240 | 0.220 | 0.200 |
| dash-prohibition | job | 5 | 1.450 | 1.370 | 1.360 |
| group (4) | group total (sum) | 5 | 0.570 | 0.550 | 0.540 |
| group (5) | group total (sum) | 5 | 28.640 | 27.490 | 27.100 |
| group (7) | group total (sum) | 5 | 80.770 | 74.220 | 72.740 |
| import-boundaries | job | 5 | 0.500 | 0.480 | 0.450 |
| mutation-safety | job | 5 | 0.090 | 0.080 | 0.080 |
| path-normalization | job | 5 | 5.220 | 5.140 | 5.020 |
| placeholder-identity | job | 5 | 0.310 | 0.280 | 0.280 |
| planning-artifacts | job | 5 | 0.100 | 0.100 | 0.060 |
| pre-pr-validation | job | 5 | 64.150 | 60.070 | 58.330 |
| push-ref-staleness | job | 5 | 0.460 | 0.420 | 0.390 |
| python-unreachable-statements | job | 5 | 20.390 | 19.310 | 19.010 |
| python-unused-arguments | job | 5 | 0.870 | 0.850 | 0.820 |
| repair-packed-refs | job | 5 | 0.070 | 0.070 | 0.070 |
| repo-health | job | 5 | 0.070 | 0.070 | 0.060 |
| security-scan | job | 5 | 14.280 | 13.650 | 13.570 |
| security-suppression-policy | job | 5 | 0.280 | 0.270 | 0.270 |
| workflow-local-run | job | 5 | 0.370 | 0.370 | 0.360 |
| worktree-gc-report | job | 5 | 15.230 | 14.190 | 11.140 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 99.341 | 99.190 | 23 | False | 0 | 15.92 | 26.49 |
| 1 | 0 | complete | 94.163 | 94.020 | 23 | False | 0 | 15.78 | 19.80 |
| 2 | 0 | complete | 95.910 | 95.760 | 23 | False | 0 | 15.76 | 15.41 |
| 3 | 0 | complete | 92.382 | 92.240 | 23 | False | 0 | 15.59 | 9.99 |
| 4 | 0 | complete | 95.119 | 94.980 | 23 | False | 0 | 14.81 | 14.77 |

