# Gate latency: pre-push (workflows)

- Commit: `28d836ec20cd4d6aeb74193a2c34c63276472eb3`
- Captured at: `2026-12-15T22:53:36.590917+00:00`
- Repetitions: 5
- Stdin ref line supplied: True
- Hook args: ['origin', 'https://github.com/rjmurillo/ai-agents.git']
- Forced (glob filtering bypassed): False
- Host: Linux-7.0.0-48-generic-x86_64-with-glibc2.43, 48 CPUs, Python 3.14.8
- Load average: 4.25, 4.58, 6.05 (1/5/15 min); 0.09 per CPU. A loaded machine measures slower for reasons other than the gate itself (ci-scripts.md MUST-16).

These figures describe one machine on one date. Per-job scheduling is not inferred from the per-repetition table below; read `lefthook.yml` for that (ci-scripts.md MUST-17).

## Measurement command

```
scripts/metrics/gate_latency.py --hook pre-push --change-class workflows --repetitions 1 --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git --stdin-ref-line refs/heads/w8/base-workflows 28d836ec20cd4d6aeb74193a2c34c63276472eb3 refs/heads/w8/base-workflows 0000000000000000000000000000000000000000 --json <scratch>/<run>.json --markdown <scratch>/<run>.md (one call per run; 5 calls merged)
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
| __hook__ | hook wall clock | 5 | 199.928 | 196.308 | 195.135 |
| additions-advisory | job | 5 | 0.200 | 0.190 | 0.180 |
| bot-cascade-advisory | job | 5 | 0.930 | 0.650 | 0.610 |
| branch-config-prune-report | job | 5 | 0.210 | 0.200 | 0.190 |
| branch-context-policy | job | 5 | 0.260 | 0.220 | 0.210 |
| dash-prohibition | job | 5 | 0.800 | 0.680 | 0.650 |
| group (4) | group total (sum) | 5 | 0.490 | 0.450 | 0.450 |
| group (5) | group total (sum) | 5 | 25.960 | 24.580 | 24.340 |
| group (7) | group total (sum) | 5 | 184.040 | 180.090 | 178.470 |
| import-boundaries | job | 5 | 0.400 | 0.390 | 0.360 |
| mutation-safety | job | 5 | 0.080 | 0.080 | 0.080 |
| path-normalization | job | 5 | 5.030 | 4.730 | 4.660 |
| placeholder-identity | job | 5 | 0.260 | 0.250 | 0.250 |
| planning-artifacts | job | 5 | 0.090 | 0.080 | 0.060 |
| pre-pr-validation | job | 5 | 177.660 | 173.270 | 172.450 |
| push-ref-staleness | job | 5 | 0.430 | 0.400 | 0.370 |
| python-unreachable-statements | job | 5 | 18.630 | 17.700 | 17.610 |
| python-unused-arguments | job | 5 | 0.830 | 0.800 | 0.770 |
| repair-packed-refs | job | 5 | 0.080 | 0.060 | 0.060 |
| repo-health | job | 5 | 0.060 | 0.060 | 0.060 |
| security-scan | job | 5 | 4.130 | 3.560 | 3.500 |
| security-suppression-policy | job | 5 | 0.230 | 0.200 | 0.200 |
| workflow-local-run | job | 5 | 0.360 | 0.330 | 0.320 |
| worktree-gc-report | job | 5 | 5.480 | 4.710 | 4.650 |

## Per-repetition runs

| repetition | exit_code | status | wall_clock_seconds | lefthook_reported_seconds | jobs_parsed | tree_mutated | unknown_status_count | load_before | load_after |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0 | complete | 195.231 | 195.100 | 23 | False | 0 | 3.22 | 4.25 |
| 1 | 0 | complete | 198.477 | 198.330 | 23 | False | 0 | 12.79 | 7.27 |
| 2 | 0 | complete | 199.928 | 199.790 | 23 | False | 0 | 11.21 | 8.42 |
| 3 | 0 | complete | 195.135 | 195.000 | 23 | False | 0 | 6.14 | 3.77 |
| 4 | 0 | complete | 196.308 | 196.170 | 23 | False | 0 | 13.87 | 3.00 |

